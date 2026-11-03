"""
lessons.py
==========
A PERSISTENT MEMORY of lessons: what was decided, and why, kept across restarts (LangGraph SqliteStore,
the database file storage/lessons.db). The copilots' semantic memory is still in memory; this is the tower's
long-term memory, and the model for moving the copilots to a persistent store too.

Namespace ("werknord", "lessons"); each lesson is a small JSON document. search() finds lessons that share words
with a question (simple and transparent; switching on embeddings would make it semantic).
"""

import sqlite3
import uuid
from pathlib import Path

from langgraph.store.sqlite import SqliteStore

from tower import config

NAMESPACE = ("werknord", "lessons")


def _store(path: Path | None = None) -> SqliteStore:
    conn = sqlite3.connect(str(path or config.STORAGE_DIR / "lessons.db"), check_same_thread=False, isolation_level=None)
    store = SqliteStore(conn)
    store.setup()
    return store


def remember(text: str, source: str, path: Path | None = None) -> str:
    key = uuid.uuid4().hex[:10]
    _store(path).put(NAMESPACE, key, {"text": text, "source": source})
    return key


def all_lessons(path: Path | None = None) -> list[dict]:
    return [{"key": item.key, **item.value} for item in _store(path).search(NAMESPACE, limit=500)]


def search(question: str, path: Path | None = None, k: int = 3) -> list[dict]:
    words = {w for w in question.lower().split() if len(w) > 3}
    scored = [(len(words & set(l["text"].lower().split())), l) for l in all_lessons(path)]
    return [l for score, l in sorted(scored, key=lambda x: -x[0]) if score > 0][:k]
