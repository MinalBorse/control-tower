"""
memory.py
=========
LONG-TERM memory in SQLite with plain SQL (Sprint 3 Part 4).
    A - Acquire:  code detects a recurring pattern, or the chat agent proposes a fact
    B - Build:    a human approves it -> status 'approved'
    C - Connect:  the investigator reads approved facts with get_known_patterns

SHORT-TERM memory (conversation and paused graphs) lives separately in
checkpoints.db, saved by LangGraph's SqliteSaver (see checkpoints.py).
"""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from adherence import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    line TEXT,                       -- NULL = whole plant
    fact TEXT NOT NULL,
    status TEXT NOT NULL,            -- pending / approved
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS investigations (
    thread_id TEXT PRIMARY KEY,
    line TEXT NOT NULL,
    week INTEGER NOT NULL,
    status TEXT NOT NULL,            -- running / waiting_approval / approved / rejected / on_target
    cause TEXT,
    volume_pct REAL,
    schedule_pct REAL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS action_plans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    thread_id TEXT NOT NULL,
    line TEXT NOT NULL,
    week INTEGER NOT NULL,
    cause TEXT,
    plan_json TEXT NOT NULL,
    status TEXT NOT NULL,            -- approved / rejected
    reviewer_note TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    kind TEXT NOT NULL,
    detail TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(config.MEMORY_DB)
    connection.row_factory = sqlite3.Row
    return connection


def init_memory() -> None:
    with closing(_connect()) as db:
        db.executescript(SCHEMA)
        db.commit()


# --- facts ------------------------------------------------------------------
def propose_fact(fact: str, line: str | None = None) -> int | None:
    """Create a PENDING fact. Returns None if the same fact already exists (no duplicates)."""
    with closing(_connect()) as db:
        if db.execute("SELECT 1 FROM facts WHERE fact = ?", (fact,)).fetchone():
            return None
        cursor = db.execute("INSERT INTO facts (line, fact, status, created_at) VALUES (?, ?, 'pending', ?)",
                            (line, fact, _now()))
        db.commit()
        return cursor.lastrowid


def set_fact_status(fact_id: int, approved: bool) -> None:
    with closing(_connect()) as db:
        if approved:
            db.execute("UPDATE facts SET status = 'approved' WHERE id = ?", (fact_id,))
        else:
            db.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
        db.commit()


def get_facts(line: str | None = None, status: str = "approved") -> list[dict]:
    with closing(_connect()) as db:
        if line:
            rows = db.execute("SELECT * FROM facts WHERE status = ? AND (line = ? OR line IS NULL) ORDER BY id",
                              (status, line)).fetchall()
        else:
            rows = db.execute("SELECT * FROM facts WHERE status = ? ORDER BY id", (status,)).fetchall()
    return [dict(r) for r in rows]


def delete_fact(fact_id: int) -> None:
    with closing(_connect()) as db:
        db.execute("DELETE FROM facts WHERE id = ?", (fact_id,))
        db.commit()


# --- investigations ---------------------------------------------------------
def upsert_investigation(thread_id: str, line: str, week: int, status: str, cause: str | None = None,
                         volume_pct: float | None = None, schedule_pct: float | None = None) -> None:
    with closing(_connect()) as db:
        db.execute(
            "INSERT INTO investigations VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
            "ON CONFLICT(thread_id) DO UPDATE SET status = excluded.status, "
            "cause = COALESCE(excluded.cause, investigations.cause), "
            "volume_pct = COALESCE(excluded.volume_pct, investigations.volume_pct), "
            "schedule_pct = COALESCE(excluded.schedule_pct, investigations.schedule_pct), "
            "updated_at = excluded.updated_at",
            (thread_id, line, week, status, cause, volume_pct, schedule_pct, _now()),
        )
        db.commit()


def get_investigations(status: str | None = None) -> list[dict]:
    with closing(_connect()) as db:
        sql = "SELECT * FROM investigations" + (" WHERE status = ?" if status else "") + " ORDER BY updated_at DESC"
        rows = db.execute(sql, (status,) if status else ()).fetchall()
    return [dict(r) for r in rows]


# --- action plans -------------------------------------------------------------
def save_action_plan(thread_id: str, line: str, week: int, cause: str, plan: dict, status: str, note: str = "") -> None:
    with closing(_connect()) as db:
        db.execute("INSERT INTO action_plans (thread_id, line, week, cause, plan_json, status, reviewer_note, created_at) "
                   "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                   (thread_id, line, week, cause, json.dumps(plan), status, note, _now()))
        db.commit()


def get_action_plans(week: int | None = None) -> list[dict]:
    with closing(_connect()) as db:
        if week:
            rows = db.execute("SELECT * FROM action_plans WHERE week = ? ORDER BY id DESC", (week,)).fetchall()
        else:
            rows = db.execute("SELECT * FROM action_plans ORDER BY id DESC").fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["plan"] = json.loads(item.pop("plan_json"))
        result.append(item)
    return result


# --- audit log ----------------------------------------------------------------
def log_event(kind: str, detail: str) -> None:
    with closing(_connect()) as db:
        db.execute("INSERT INTO audit_log (created_at, kind, detail) VALUES (?, ?, ?)", (_now(), kind, detail[:500]))
        db.commit()


def get_audit_log(limit: int = 50) -> list[dict]:
    with closing(_connect()) as db:
        rows = db.execute("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


init_memory()
