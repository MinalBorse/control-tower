"""Tools and the chat agent wiring (scripted fake model)."""

from langchain_core.messages import AIMessage

from fincon.agents import ask, build_chat_agent
from fincon.tools import get_finance_overview, normalize_customer, normalize_week
from tests.helpers import FakeToolModel, temp_checkpointer


def test_input_repair():
    assert normalize_week("W2") == 2 and normalize_week("week 9") == 4
    assert normalize_customer("krueger") == "Krüger"


def test_overview_tool():
    assert "DSO" in get_finance_overview.invoke({"week": "4"})


def test_agent_calls_tool_then_answers():
    model = FakeToolModel(messages=iter([
        AIMessage(content="", tool_calls=[{"name": "get_pallet_accounts", "args": {"week": "W4"}, "id": "a"}]),
        AIMessage(content="Nordlog is over the limit.")]))
    reply = ask(build_chat_agent(model=model, checkpointer=temp_checkpointer()), "pallets?", "t1")
    assert reply["tool_steps"][0]["tool"] == "get_pallet_accounts"
