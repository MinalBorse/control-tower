"""The 8D swarm, approvals by role, memory, the assistant, charts and MCP."""

import asyncio

from langchain_core.messages import AIMessage

from qse import charts
from qse.agents import ask, build_chat_agent
from qse.mcp_server import server
from qse.memory_store import similar
from qse.workflow import decide, start
from tests.helpers import FakeToolModel, temp_checkpointer


def test_traps_close_without_an_8d():
    assert start("QC-03")["status"] == "closed: not a process problem"           # bad gauge
    assert start("QC-04")["status"] == "closed: not a process problem"           # dropped part


def test_full_8d_with_three_approval_stops():
    run = start("QC-01")
    assert run["needed_role"] == "plant manager"                                 # recall
    run = decide(run["thread_id"], "approve", "quality engineer")
    assert run["needed_role"] == "plant manager"                                 # too junior: waits again
    run = decide(run["thread_id"], "approve", "plant manager")
    assert run["needed_role"] == "quality manager"                               # root cause
    run = decide(run["thread_id"], "approve", "quality manager")
    assert run["needed_role"] == "engineering lead"                              # design change
    run = decide(run["thread_id"], "approve", "engineering lead")
    assert run["status"] == "closed: 8D complete" and len(run["steps"]) == 8


def test_rejection_stops_the_8d():
    run = start("QC-02")
    assert decide(run["thread_id"], "reject", "quality engineer")["status"] == "rejected at containment"


def test_memory_remembers_similar_cases():
    assert "gauge" in similar("measurements look unstable but maybe the instrument", k=1)[0]["text"]


def test_assistant_and_trimming():
    agent = build_chat_agent(model=FakeToolModel(messages=iter([AIMessage(content="", tool_calls=[{"name": "recall_list", "args": {}, "id": "a"}])]
                                                                  + [AIMessage(content="ok")] * 12)), checkpointer=temp_checkpointer())
    assert ask(agent, "Recall?", "t1")["tool_steps"][0]["tool"] == "recall_list"
    question = "Explain the capability and the warranty forecast in detail please. " * 20
    for _ in range(11):
        reply = ask(agent, question, "t2")
    assert reply["history_length"] < 22


def test_every_chart_builds():
    for make in charts.ALL:
        assert len(make().data) > 0


def test_mcp_is_read_only():
    assert {t.name for t in asyncio.run(server.list_tools())} == {"process_capability", "warranty_outlook", "recall_summary"}
