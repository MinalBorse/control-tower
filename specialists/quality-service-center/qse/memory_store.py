"""
incident_memory.py
==================
SEMANTIC LONG-TERM MEMORY of past quality cases, with the LangGraph Store (Sprint 3, Part 4).

WHY a Store and not just a database table?
    A table finds exact matches. The Store keeps an EMBEDDING of every memory, so it can answer
    "have we seen something LIKE this before?" even when the words differ.
    ("fake invoice mail, then logins from abroad" finds "phishing led to a stolen password").

NAMESPACES keep different memories apart (like folders):
    ("quality_cases", "werknord")       lessons learned from closed incidents, shared by everyone
    ("analysts", <name>)            one analyst's own preferences (e.g. "show me timelines first")

The Store is in memory (InMemoryStore). It starts with a few past incidents so the demo has
something to remember. A real deployment would use a persistent store (e.g. Postgres).
"""

from functools import lru_cache

from langgraph.store.memory import InMemoryStore

from qse.llm import get_embeddings

INCIDENTS = ("quality_cases", "werknord")

PAST_INCIDENTS = [   # lessons from earlier (fictional) quality cases, so similarity search has history
    ("2025-06", "Bore diameter drifted after a cutting insert wore out; warranty claims rose four months later. "
                "Lesson: a fixed tool-change interval and SPC run rules on the bore."),
    ("2025-10", "A supplier's seal batch hardened too early and leaked in the field. Lesson: incoming inspection per batch "
                "and supplier recovery for the warranty cost."),
    ("2026-01", "A process looked unstable, but the gauge was worn. Lesson: run a gauge R&R before blaming the process."),
    ("2026-03", "A single out-of-limit point was a part dropped on the floor. Lesson: check single points before opening an 8D."),
]


@lru_cache(maxsize=1)
def get_store() -> InMemoryStore:
    embeddings = get_embeddings()
    dims = len(embeddings.embed_query("dimension check"))     # the Store must know the vector size
    store = InMemoryStore(index={"embed": embeddings, "dims": dims, "fields": ["text"]})
    for key, text in PAST_INCIDENTS:
        store.put(INCIDENTS, f"past-{key}", {"text": text, "kind": "lesson", "when": key})
    return store


def remember(key: str, text: str, kind: str = "lesson", store=None) -> None:
    (store or get_store()).put(INCIDENTS, key, {"text": text, "kind": kind})


def similar(text: str, k: int = 3, store=None) -> list[dict]:
    """The k most similar memories, with their similarity score."""
    items = (store or get_store()).search(INCIDENTS, query=text, limit=k)
    return [{"key": i.key, "text": i.value["text"], "score": round(float(i.score or 0), 3)} for i in items]


def set_preference(analyst: str, key: str, value: str, store=None) -> None:
    (store or get_store()).put(("analysts", analyst), key, {"text": value})


def get_preferences(analyst: str, store=None) -> dict:
    return {i.key: i.value["text"] for i in (store or get_store()).search(("analysts", analyst), limit=20)}
