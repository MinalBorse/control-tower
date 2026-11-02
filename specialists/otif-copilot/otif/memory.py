"""
memory.py
=========
LONG-TERM memory in SQLite, plain SQL (Sprint 3 Part 4: Acquire -> Build -> Connect).
SHORT-TERM memory (chats, paused graphs) lives in checkpoints.db (see checkpoints.py).

The OUTBOX stores approved customer messages and supplier emails. Nothing is really
sent: in a real company this table would feed the e-mail system after approval.
"""

import json
import sqlite3
from contextlib import closing
from datetime import datetime

from otif import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS facts (id INTEGER PRIMARY KEY AUTOINCREMENT, partner TEXT, fact TEXT NOT NULL,
    status TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS investigations (thread_id TEXT PRIMARY KEY, direction TEXT NOT NULL, partner TEXT NOT NULL,
    week INTEGER, status TEXT NOT NULL, cause TEXT, otif_pct REAL, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS decisions (id INTEGER PRIMARY KEY AUTOINCREMENT, thread_id TEXT NOT NULL, direction TEXT NOT NULL,
    partner TEXT NOT NULL, week INTEGER, cause TEXT, content_json TEXT NOT NULL, status TEXT NOT NULL,
    reviewer_note TEXT, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS outbox (id INTEGER PRIMARY KEY AUTOINCREMENT, direction TEXT NOT NULL, partner TEXT NOT NULL,
    subject TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit_log (id INTEGER PRIMARY KEY AUTOINCREMENT, created_at TEXT NOT NULL,
    kind TEXT NOT NULL, detail TEXT NOT NULL);
"""


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(config.MEMORY_DB)
    connection.row_factory = sqlite3.Row
    return connection


def _rows(sql: str, params: tuple = ()) -> list[dict]:
    with closing(_connect()) as db:
        return [dict(r) for r in db.execute(sql, params).fetchall()]


def _write(sql: str, params: tuple = ()) -> int:
    with closing(_connect()) as db:
        cursor = db.execute(sql, params)
        db.commit()
        return cursor.lastrowid


def init_memory() -> None:
    with closing(_connect()) as db:
        db.executescript(SCHEMA)
        db.commit()


# --- facts --------------------------------------------------------------------
def propose_fact(fact: str, partner: str | None = None) -> int | None:
    """PENDING fact; None if it already exists."""
    if _rows("SELECT 1 FROM facts WHERE fact = ?", (fact,)):
        return None
    return _write("INSERT INTO facts (partner, fact, status, created_at) VALUES (?, ?, 'pending', ?)", (partner, fact, _now()))


def set_fact_status(fact_id: int, approved: bool) -> None:
    if approved:
        _write("UPDATE facts SET status = 'approved' WHERE id = ?", (fact_id,))
    else:
        _write("DELETE FROM facts WHERE id = ?", (fact_id,))


def get_facts(partner: str | None = None, status: str = "approved") -> list[dict]:
    if partner:
        return _rows("SELECT * FROM facts WHERE status = ? AND (partner = ? OR partner IS NULL) ORDER BY id", (status, partner))
    return _rows("SELECT * FROM facts WHERE status = ? ORDER BY id", (status,))


def delete_fact(fact_id: int) -> None:
    _write("DELETE FROM facts WHERE id = ?", (fact_id,))


# --- investigations -------------------------------------------------------------
def upsert_investigation(thread_id, direction, partner, week, status, cause=None, otif_pct=None) -> None:
    _write("INSERT INTO investigations VALUES (?, ?, ?, ?, ?, ?, ?, ?) ON CONFLICT(thread_id) DO UPDATE SET "
           "status = excluded.status, cause = COALESCE(excluded.cause, investigations.cause), "
           "otif_pct = COALESCE(excluded.otif_pct, investigations.otif_pct), updated_at = excluded.updated_at",
           (thread_id, direction, partner, week, status, cause, otif_pct, _now()))


def get_investigations(status: str | None = None) -> list[dict]:
    if status:
        return _rows("SELECT * FROM investigations WHERE status = ? ORDER BY updated_at DESC", (status,))
    return _rows("SELECT * FROM investigations ORDER BY updated_at DESC")


# --- decisions and outbox -------------------------------------------------------
def save_decision(thread_id, direction, partner, week, cause, content: dict, status, note="") -> None:
    _write("INSERT INTO decisions (thread_id, direction, partner, week, cause, content_json, status, reviewer_note, created_at) "
           "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (thread_id, direction, partner, week, cause, json.dumps(content), status, note, _now()))


def get_decisions(direction: str | None = None) -> list[dict]:
    rows = (_rows("SELECT * FROM decisions WHERE direction = ? ORDER BY id DESC", (direction,)) if direction
            else _rows("SELECT * FROM decisions ORDER BY id DESC"))
    for row in rows:
        row["content"] = json.loads(row.pop("content_json"))
    return rows


def add_to_outbox(direction: str, partner: str, subject: str, body: str) -> None:
    _write("INSERT INTO outbox (direction, partner, subject, body, created_at) VALUES (?, ?, ?, ?, ?)",
           (direction, partner, subject, body, _now()))


def get_outbox() -> list[dict]:
    return _rows("SELECT * FROM outbox ORDER BY id DESC")


# --- audit log --------------------------------------------------------------------
def log_event(kind: str, detail: str) -> None:
    _write("INSERT INTO audit_log (created_at, kind, detail) VALUES (?, ?, ?)", (_now(), kind, detail[:500]))


def get_audit_log(limit: int = 50) -> list[dict]:
    return _rows("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))


init_memory()
