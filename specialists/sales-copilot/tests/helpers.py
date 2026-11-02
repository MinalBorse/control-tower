"""Shared helpers: a scripted fake LLM and a throwaway checkpointer."""

import sqlite3
import tempfile

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langgraph.checkpoint.sqlite import SqliteSaver


class FakeToolModel(GenericFakeChatModel):
    """Returns pre-written messages one by one. bind_tools() just returns itself."""

    def bind_tools(self, tools, **kwargs):
        return self


def temp_checkpointer() -> SqliteSaver:
    return SqliteSaver(sqlite3.connect(tempfile.mktemp(suffix=".db"), check_same_thread=False))
