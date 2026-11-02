"""
agents.py
=========
Agents of the Business Functions copilot:

- build_department_agent(dept): one agent PER department, with tools that only see
  that department (least privilege). The Control Tower's hierarchical review uses
  these as the "workers" under each division lead.
- build_chat_agent(): one agent that can read every department.
"""

from langchain.agents import create_agent

from enterprise.checkpoints import get_checkpointer
from enterprise.departments import DEPARTMENTS
from enterprise.llm import get_chat_model
from enterprise.middleware import build_middleware
from enterprise.tools import COMPANY_TOOLS, make_department_tools

DEPARTMENT_PROMPT = """You are the {name} lead at the Werk Nord plant. You only see your own department.
Report in max 4 sentences: the score, what is in the red, why (from your notes), and your first action.
Every number must come from a tool result."""

CHAT_PROMPT = """You are the Business Functions Copilot of the Werk Nord plant: Marketing, R&D, Quality, HR,
Health & Safety, Energy, Procurement, Customer Service and IT. Every number must come from a tool result.
Answer in max 6 sentences. Greetings: answer without tools."""


def build_department_agent(dept: str, model=None):
    model = model or get_chat_model("cheap")
    if model is None:
        return None
    return create_agent(model=model, tools=make_department_tools(dept),
                        system_prompt=DEPARTMENT_PROMPT.format(name=DEPARTMENTS[dept]["name"]),
                        middleware=build_middleware(), name=f"{dept}_lead")


def build_chat_agent(model=None, checkpointer=None):
    model = model or get_chat_model("cheap")
    if model is None:
        return None
    return create_agent(model=model, tools=COMPANY_TOOLS, system_prompt=CHAT_PROMPT, middleware=build_middleware(),
                        checkpointer=checkpointer or get_checkpointer(), name="business_functions_chat")


def ask(agent, question: str, thread_id: str | None = None) -> dict:
    config = {"configurable": {"thread_id": thread_id}} if thread_id else {}
    result = agent.invoke({"messages": [{"role": "user", "content": question}]}, config=config)
    messages = result["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in messages[start:] for c in (getattr(m, "tool_calls", None) or [])]
    return {"answer": str(messages[-1].content), "tool_steps": steps}
