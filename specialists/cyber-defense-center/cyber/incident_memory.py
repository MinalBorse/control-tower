"""
incident_memory.py
==================
SEMANTIC LONG-TERM MEMORY with the LangGraph Store (Sprint 3, Part 4).

WHY a Store and not just a database table?
    A table finds exact matches. The Store keeps an EMBEDDING of every memory, so it can answer
    "have we seen something LIKE this before?" even when the words differ.
    ("fake invoice mail, then logins from abroad" finds "phishing led to a stolen password").

NAMESPACES keep different memories apart (like folders):
    ("incidents", "werknord")       lessons learned from closed incidents, shared by everyone
    ("analysts", <name>)            one analyst's own preferences (e.g. "show me timelines first")

The Store is in memory (InMemoryStore). It starts with a few past incidents so the demo has
something to remember. A real deployment would use a persistent store (e.g. Postgres).
"""

from functools import lru_cache

from langgraph.store.memory import InMemoryStore

from cyber.llm import get_embeddings

INCIDENTS = ("incidents", "werknord")

PAST_INCIDENTS = [   # lessons from earlier (fictional) incidents, so similarity search has history
    ("2026-03", "A fake parcel-delivery mail led to a stolen password; the attacker logged in from abroad the same "
                "morning. Lesson: reset passwords and end sessions within the first hour."),
    ("2026-05", "A supplier's remote-access account was shared between several technicians and used outside the "
                "contract hours. Lesson: personal accounts and MFA for every supplier."),
    ("2026-07", "Nightly backup traffic was reported as data theft. Lesson: keep the backup schedule in the SOC's "
                "context so it is recognised automatically."),
    ("2026-09", "A laptop started an encoded script from an email attachment; it was isolated before it reached a "
                "server. Lesson: isolate the laptop first, then hunt for lateral movement."),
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
