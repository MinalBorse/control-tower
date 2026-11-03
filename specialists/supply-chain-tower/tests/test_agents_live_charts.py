"""Chat assistant (fake model), live-data fallback, charts and the MCP server."""

import asyncio

from langchain_core.messages import AIMessage

from scrt import charts
from scrt.agents import ask, build_chat_agent
from scrt.live_data import fetch_news, fetch_weather
from scrt.mcp_server import server
from tests.helpers import FakeToolModel, temp_checkpointer


def test_assistant_uses_tools_and_trims():
    agent = build_chat_agent(model=FakeToolModel(messages=iter(
        [AIMessage(content="", tool_calls=[{"name": "top_risks", "args": {"n": 3}, "id": "a"}])] + [AIMessage(content="ok")] * 12)),
        checkpointer=temp_checkpointer())
    assert ask(agent, "Top risks?", "t1")["tool_steps"][0]["tool"] == "top_risks"
    question = "Explain the time to survive and recover for every supplier in detail. " * 20
    for _ in range(11):
        reply = ask(agent, question, "t2")
    assert reply["history_length"] < 22


def test_live_data_falls_back_when_offline():
    assert fetch_news("Lager AG", url="http://127.0.0.1:9/") is None
    assert fetch_weather(52.0, 9.0, url="http://127.0.0.1:9/") is None


def test_every_chart_builds():
    for make in charts.ALL:
        assert len(make().data) > 0


def test_mcp_is_read_only():
    assert {t.name for t in asyncio.run(server.list_tools())} == {"top_supplier_risks", "resilience_gaps", "news_status"}
