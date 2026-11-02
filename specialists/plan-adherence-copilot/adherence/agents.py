"""
agents.py
=========
Two ReAct agents built with LangChain's `create_agent` (Sprint 2 Part 4 + Sprint 3).

1. INVESTIGATOR  - runs INSIDE the LangGraph investigation (workflow.py).
   It decides by itself which logs to check and in which order (ReAct), and
   must return a structured `RootCause` (response_format = Pydantic schema).
   No checkpointer: each investigation is a fresh, one-off run.

2. CHAT AGENT    - the "Ask" tab. Same tools plus plant KPIs and propose_memory.
   It has a checkpointer, so each chat thread remembers the conversation.

Both get the same middleware (security, model choice, loop guard, number check).
"""

from langchain.agents import create_agent
from langchain.agents.middleware import dynamic_prompt

from adherence import config
from adherence.checkpoints import get_checkpointer
from adherence.llm import get_chat_model
from adherence.middleware import build_middleware
from adherence.prompts import CHAT_PROMPT, INVESTIGATOR_PROMPT
from adherence.schemas import RootCause
from adherence.tools import CHAT_TOOLS, INVESTIGATION_TOOLS, PlantContext, PlantState


def _prompt_from_context(template: str):
    """Fill the plant name from the runtime CONTEXT into the system prompt."""

    @dynamic_prompt
    def prompt(request) -> str:
        context = request.runtime.context
        return template.format(plant_name=context.plant_name if context else config.PLANT_NAME)

    return prompt


def build_investigator(model=None):
    """ReAct agent that must answer with a RootCause. None in demo mode."""
    model = model or get_chat_model("strong")       # root-cause reasoning deserves the strong model
    if model is None:
        return None
    return create_agent(
        model=model,
        tools=INVESTIGATION_TOOLS,
        middleware=[_prompt_from_context(INVESTIGATOR_PROMPT), *build_middleware()],
        state_schema=PlantState,
        context_schema=PlantContext,
        response_format=RootCause,                   # structured output (Sprint 1)
        name="root_cause_investigator",
    )


def investigate_with_agent(agent, line: str, week: int) -> tuple[RootCause, list[dict]]:
    """Run the investigator for one line-week. Returns the RootCause and the tool steps used."""
    result = agent.invoke(
        {"messages": [{"role": "user", "content": f"Line {line} missed its target in week {week}. Find the root cause."}]},
        context=PlantContext(),
    )
    steps = [{"tool": c["name"], "input": c.get("args", {})}
             for m in result["messages"] for c in (getattr(m, "tool_calls", None) or [])
             if c["name"] != "RootCause"]
    return result["structured_response"], steps


def build_chat_agent(model=None, checkpointer=None):
    model = model or get_chat_model("cheap")
    if model is None:
        return None
    return create_agent(
        model=model,
        tools=CHAT_TOOLS,
        middleware=[_prompt_from_context(CHAT_PROMPT), *build_middleware()],
        state_schema=PlantState,
        context_schema=PlantContext,
        checkpointer=checkpointer or get_checkpointer(),
        name="plan_adherence_chat",
    )


def ask(agent, question: str, thread_id: str) -> dict:
    """One chat turn: answer + tools used for THIS question + lines discussed so far."""
    result = agent.invoke({"messages": [{"role": "user", "content": question}]},
                          config={"configurable": {"thread_id": thread_id}}, context=PlantContext())
    messages = result["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")
    steps = [{"tool": c["name"], "input": c.get("args", {})}
             for m in messages[start:] for c in (getattr(m, "tool_calls", None) or [])]
    return {"answer": str(messages[-1].content), "tool_steps": steps,
            "lines_discussed": result.get("lines_discussed", [])}
