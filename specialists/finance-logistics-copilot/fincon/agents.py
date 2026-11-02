"""
agents.py
=========
The Finance & Logistics chat agent (create_agent + tools + shared middleware).
Unlike the other four copilots, this one has no RAG and no own LangGraph workflow:
its questions are about numbers, and the Control Tower does the orchestration.
"""

from langchain.agents import create_agent

from fincon.checkpoints import get_checkpointer
from fincon.llm import get_chat_model
from fincon.middleware import build_middleware
from fincon.tools import ALL_TOOLS

PROMPT = """You are the Finance & Logistics Copilot of the Werk Nord plant.
You answer questions about receivables and DSO, cost centres and EBIT, stock coverage and pallet balances.
Every number must come from a tool result. Answer in max 6 sentences. Greetings: answer without tools."""


def build_chat_agent(model=None, checkpointer=None):
    model = model or get_chat_model("cheap")
    if model is None:
        return None
    return create_agent(model=model, tools=ALL_TOOLS, system_prompt=PROMPT, middleware=build_middleware(),
                        checkpointer=checkpointer or get_checkpointer(), name="finance_logistics_chat")


def ask(agent, question: str, thread_id: str) -> dict:
    result = agent.invoke({"messages": [{"role": "user", "content": question}]}, config={"configurable": {"thread_id": thread_id}})
    messages = result["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in messages[start:] for c in (getattr(m, "tool_calls", None) or [])]
    return {"answer": str(messages[-1].content), "tool_steps": steps}
