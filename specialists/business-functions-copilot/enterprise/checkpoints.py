"""
checkpoints.py
==============
SHORT-TERM memory: LangGraph's checkpointer.

Course links:
- Sprint 2 Part 4: "Think of a checkpointer as a simple database for conversation
  state. Each thread_id is like a separate chat window."
- Sprint 3 Part 3: InMemorySaver loses everything on restart, SqliteSaver keeps it.

We need the checkpointer for TWO things:
1. Chat threads of the assistant (assistant.py)
2. Paused investigations waiting for human approval (workflow.py).
   Without a checkpointer, `interrupt()` could not pause and resume a graph!
"""

import sqlite3

from langgraph.checkpoint.sqlite import SqliteSaver

from enterprise import config

_CHECKPOINTER: SqliteSaver | None = None


def get_checkpointer() -> SqliteSaver:
    """One shared SqliteSaver. check_same_thread=False because Streamlit uses threads."""
    global _CHECKPOINTER
    if _CHECKPOINTER is None:
        connection = sqlite3.connect(config.CHECKPOINT_DB, check_same_thread=False)
        _CHECKPOINTER = SqliteSaver(connection)
    return _CHECKPOINTER
