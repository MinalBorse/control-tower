"""
memory.py
=========
LONG-TERM memory = things the copilot remembers across sessions and restarts.
Course link: Sprint 3 Part 4 (Long-Term Memory), "ABCs of long-term memory":
    A - Acquire:  the agent proposes a fact ("M-07 bearings fail every ~6 months")
    B - Build:    after a human approves it, we store it in SQLite
    C - Connect:  later investigations read the facts + repair history

SHORT-TERM memory is different: that is the conversation / graph state of ONE
thread, saved by LangGraph's checkpointer in storage/checkpoints.db.
We keep the two in separate databases on purpose, exactly like the course's
memory exercise (threads.db vs memories.db).

We use plain SQL (sqlite3 from the Python standard library). No magic.
Each function opens a short connection and closes it again, which is safe
when Streamlit runs code in different threads.
"""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from copilot import config

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS repair_history (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id  TEXT NOT NULL,
    repair_date TEXT NOT NULL,
    fault       TEXT NOT NULL,
    action      TEXT NOT NULL,
    notes       TEXT
);

CREATE TABLE IF NOT EXISTS facts (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    machine_id  TEXT,                 -- NULL = fact about the whole plant
    fact        TEXT NOT NULL,
    status      TEXT NOT NULL,        -- 'pending' (waiting for a human) or 'approved'
    created_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS investigations (
    thread_id   TEXT PRIMARY KEY,     -- the LangGraph thread id
    machine_id  TEXT NOT NULL,
    day         INTEGER NOT NULL,
    severity    TEXT,
    status      TEXT NOT NULL,        -- running / waiting_approval / approved / rejected / no_action
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_orders (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id     TEXT NOT NULL,
    machine_id    TEXT NOT NULL,
    day           INTEGER NOT NULL,
    title         TEXT NOT NULL,
    priority      TEXT NOT NULL,
    content_json  TEXT NOT NULL,      -- the full work order as JSON
    status        TEXT NOT NULL,      -- approved / rejected
    reviewer_note TEXT,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    kind       TEXT NOT NULL,         -- e.g. tool_call, blocked, loop_detected
    detail     TEXT NOT NULL
);
"""

# A few repairs from "before" the data starts, so the agent has history to connect.
SEED_REPAIRS = [
    ("M-07", "2026-04-14", "bearing_wear", "Replaced bearings BRG-6205 and BRG-6206", "Vibration had risen for about 10 days."),
    ("M-07", "2025-10-02", "bearing_wear", "Replaced bearings BRG-6205 and BRG-6206", "Grinding noise reported by operator."),
    ("M-02", "2025-12-08", "seal_leak", "Replaced mechanical seal MS-200-K", "Wet floor below the pump."),
    ("M-03", "2026-07-21", "overheating", "Cleaned oil cooler OC-75", "Room is dusty, cooler clogs often."),
    ("M-05", "2025-09-30", "bearing_wear", "Replaced spindle bearing set SB-12-SET", "Spindle crashed into a fixture before."),
]


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(config.MEMORY_DB)
    connection.row_factory = sqlite3.Row   # lets us read rows like dictionaries
    return connection


def init_memory() -> None:
    """Create the tables (if missing) and add the seed repairs once."""
    with closing(_connect()) as db:
        db.executescript(SCHEMA)
        count = db.execute("SELECT COUNT(*) FROM repair_history").fetchone()[0]
        if count == 0:
            db.executemany(
                "INSERT INTO repair_history (machine_id, repair_date, fault, action, notes) VALUES (?, ?, ?, ?, ?)",
                SEED_REPAIRS,
            )
        db.commit()


# ---------------------------------------------------------------------------
# Repair history
# ---------------------------------------------------------------------------


def get_repair_history(machine_id: str) -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute(
            "SELECT repair_date, fault, action, notes FROM repair_history WHERE machine_id = ? ORDER BY repair_date DESC",
            (machine_id,),
        ).fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Facts (long-term memory with human approval)
# ---------------------------------------------------------------------------


def propose_fact(fact: str, machine_id: str | None = None) -> int:
    """The agent can only PROPOSE a fact. It starts as 'pending'."""
    with closing(_connect()) as db:
        cursor = db.execute(
            "INSERT INTO facts (machine_id, fact, status, created_at) VALUES (?, ?, 'pending', ?)",
            (machine_id, fact, _now()),
        )
        db.commit()
        return cursor.lastrowid


def set_fact_status(fact_id: int, approved: bool) -> None:
    """A human approves (keep) or rejects (delete) a pending fact."""
    with closing(_connect()) as db:
        if approved:
            db.execute("UPDATE facts SET status = 'approved' WHERE id = ?", (fact_id,))
        else:
            db.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
        db.commit()


def get_facts(machine_id: str | None = None, status: str = "approved") -> list[dict]:
    """Approved facts for one machine (plus plant-wide facts), or all facts."""
    with closing(_connect()) as db:
        if machine_id:
            rows = db.execute(
                "SELECT id, machine_id, fact, status, created_at FROM facts "
                "WHERE status = ? AND (machine_id = ? OR machine_id IS NULL) ORDER BY id",
                (status, machine_id),
            ).fetchall()
        else:
            rows = db.execute(
                "SELECT id, machine_id, fact, status, created_at FROM facts WHERE status = ? ORDER BY id",
                (status,),
            ).fetchall()
    return [dict(row) for row in rows]


def delete_fact(fact_id: int) -> None:
    """The "forget" button (a stretch goal from the course memory exercise)."""
    with closing(_connect()) as db:
        db.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
        db.commit()


# ---------------------------------------------------------------------------
# Investigations (which LangGraph threads exist, and their status)
# ---------------------------------------------------------------------------


def upsert_investigation(thread_id: str, machine_id: str, day: int, severity: str | None, status: str) -> None:
    with closing(_connect()) as db:
        db.execute(
            "INSERT INTO investigations (thread_id, machine_id, day, severity, status, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(thread_id) DO UPDATE SET severity = excluded.severity, "
            "status = excluded.status, updated_at = excluded.updated_at",
            (thread_id, machine_id, day, severity, status, _now()),
        )
        db.commit()


def get_investigations(status: str | None = None) -> list[dict]:
    with closing(_connect()) as db:
        if status:
            rows = db.execute(
                "SELECT * FROM investigations WHERE status = ? ORDER BY updated_at DESC", (status,)
            ).fetchall()
        else:
            rows = db.execute("SELECT * FROM investigations ORDER BY updated_at DESC").fetchall()
    return [dict(row) for row in rows]


# ---------------------------------------------------------------------------
# Work orders
# ---------------------------------------------------------------------------


def save_work_order(thread_id: str, day: int, work_order: dict, status: str, reviewer_note: str = "") -> None:
    with closing(_connect()) as db:
        db.execute(
            "INSERT INTO work_orders (thread_id, machine_id, day, title, priority, content_json, status, reviewer_note, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                thread_id,
                work_order["machine_id"],
                day,
                work_order["title"],
                work_order["priority"],
                json.dumps(work_order),
                status,
                reviewer_note,
                _now(),
            ),
        )
        db.commit()


def get_work_orders() -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute("SELECT * FROM work_orders ORDER BY id DESC").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["content"] = json.loads(item.pop("content_json"))
        result.append(item)
    return result


# ---------------------------------------------------------------------------
# Audit log (every tool call and every block is written here)
# ---------------------------------------------------------------------------


def log_event(kind: str, detail: str) -> None:
    with closing(_connect()) as db:
        db.execute("INSERT INTO audit_log (created_at, kind, detail) VALUES (?, ?, ?)", (_now(), kind, detail[:500]))
        db.commit()


def get_audit_log(limit: int = 50) -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(row) for row in rows]


# Create tables as soon as this module is imported.
init_memory()
