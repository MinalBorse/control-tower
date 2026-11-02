"""Shared test helpers."""

import sqlite3
import tempfile

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langgraph.checkpoint.sqlite import SqliteSaver


class FakeToolModel(GenericFakeChatModel):
    """
    A fake LLM that returns pre-written messages, one per call.
    `create_agent` calls `bind_tools()`, which the normal fake model does not support,
    so we simply return the same model.
    """

    def bind_tools(self, tools, **kwargs):
        return self


def temp_checkpointer() -> SqliteSaver:
    """A fresh, empty checkpointer in a temporary file."""
    return SqliteSaver(sqlite3.connect(tempfile.mktemp(suffix=".db"), check_same_thread=False))
