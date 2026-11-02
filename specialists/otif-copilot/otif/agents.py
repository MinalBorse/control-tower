"""
agents.py
=========
Three ReAct agents built with LangChain's `create_agent`:

1. OUTBOUND INVESTIGATOR -> follows a failed customer delivery back through
   carrier, warehouse, production and suppliers. Returns OutboundRootCause.
2. INBOUND INVESTIGATOR  -> finds why a supplier failed. Returns InboundRootCause.
3. CHAT AGENT            -> answers questions about both directions, with memory.

The investigators run INSIDE the LangGraph graphs (workflow.py). They choose their
own tools (ReAct), and must answer in a fixed Pydantic shape (response_format).
"""

from langchain.agents import create_agent
from langchain.agents.middleware import dynamic_prompt

from otif import config
from otif.checkpoints import get_checkpointer
from otif.llm import get_chat_model
from otif.middleware import build_middleware
from otif.prompts import CHAT_PROMPT, INBOUND_INVESTIGATOR_PROMPT, OUTBOUND_INVESTIGATOR_PROMPT
from otif.schemas import InboundRootCause, OutboundRootCause
from otif.tools import CHAT_TOOLS, INBOUND_TOOLS, OUTBOUND_TOOLS, OtifContext, OtifState

SETUP = {
    "outbound": (OUTBOUND_TOOLS, OUTBOUND_INVESTIGATOR_PROMPT, OutboundRootCause),
    "inbound": (INBOUND_TOOLS, INBOUND_INVESTIGATOR_PROMPT, InboundRootCause),
}


def _prompt(template: str):
    @dynamic_prompt
    def prompt(request) -> str:
        context = request.runtime.context
        return template.format(plant_name=context.plant_name if context else config.PLANT_NAME)
    return prompt


def build_investigator(direction: str, model=None):
    """direction = 'outbound' or 'inbound'. None in demo mode."""
    model = model or get_chat_model("strong")
    if model is None:
        return None
    tools, template, schema = SETUP[direction]
    return create_agent(model=model, tools=tools, middleware=[_prompt(template), *build_middleware()],
                        state_schema=OtifState, context_schema=OtifContext, response_format=schema,
                        name=f"{direction}_investigator")


def investigate_with_agent(agent, direction: str, partner: str, week: int | None = None):
    """Run one investigation. Returns (root cause object, list of tool steps)."""
    task = (f"Customer {partner} missed the OTIF target in week {week}. Find the root cause."
            if direction == "outbound" else f"Supplier {partner} missed the monthly OTIF target. Find the root cause.")
    result = agent.invoke({"messages": [{"role": "user", "content": task}]}, context=OtifContext())
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in result["messages"]
             for c in (getattr(m, "tool_calls", None) or []) if not c["name"].endswith("RootCause")]
    return result["structured_response"], steps


def build_chat_agent(model=None, checkpointer=None):
    model = model or get_chat_model("cheap")
    if model is None:
        return None
    return create_agent(model=model, tools=CHAT_TOOLS, middleware=[_prompt(CHAT_PROMPT), *build_middleware()],
                        state_schema=OtifState, context_schema=OtifContext,
                        checkpointer=checkpointer or get_checkpointer(), name="otif_chat")


def ask(agent, question: str, thread_id: str) -> dict:
    result = agent.invoke({"messages": [{"role": "user", "content": question}]},
                          config={"configurable": {"thread_id": thread_id}}, context=OtifContext())
    messages = result["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in messages[start:]
             for c in (getattr(m, "tool_calls", None) or [])]
    return {"answer": str(messages[-1].content), "tool_steps": steps,
            "partners_discussed": result.get("partners_discussed", [])}
