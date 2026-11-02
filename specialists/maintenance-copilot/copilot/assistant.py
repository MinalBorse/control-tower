"""
assistant.py
============
The chat assistant: a ReAct agent built with LangChain's `create_agent`.

Course links:
- Sprint 2 Part 4: `create_agent` = tools + memory (checkpointer) in a few lines.
- Sprint 3 Part 1: ReAct loop. The LLM thinks -> calls a tool -> reads the result
  -> decides again, until it can answer. Nobody hard-codes the order of tools.
  That is what makes it an AGENT and not a pipeline.
- Sprint 3 Part 1: AGENTIC RAG. Searching the manual is a TOOL here. The agent
  decides IF it needs the manual, WHAT to search, and whether to search AGAIN.
  (Compare with workflow.py, where retrieval is a fixed step = classic RAG pipeline.)
- Sprint 3 Part 2: custom state, context, middleware.
- Sprint 2 / Part 3: checkpointer + thread_id = short-term memory per chat.
"""

from langchain.agents import create_agent
from langchain.agents.middleware import dynamic_prompt

from copilot import config
from copilot.checkpoints import get_checkpointer
from copilot.llm import get_chat_model
from copilot.middleware import build_middleware
from copilot.prompts import ASSISTANT_SYSTEM_PROMPT
from copilot.tools import ALL_TOOLS, CopilotContext, CopilotState


@dynamic_prompt
def system_prompt_from_context(request) -> str:
    """
    Build the system prompt from the runtime CONTEXT, so the plant name is
    filled in per conversation (instead of being fixed in the code).
    """
    context = request.runtime.context
    plant = context.plant_name if context else config.PLANT_NAME
    return ASSISTANT_SYSTEM_PROMPT.format(plant_name=plant)


def build_assistant(model=None, checkpointer=None):
    """
    Create the agent. Returns None in demo mode (no API key and no model given).

    `model` can be passed in by tests (a fake model), so we can test the
    agent wiring without paying for real LLM calls.
    """
    model = model or get_chat_model("cheap")
    if model is None:
        return None

    return create_agent(
        model=model,
        tools=ALL_TOOLS,
        middleware=[system_prompt_from_context, *build_middleware()],
        state_schema=CopilotState,          # our extra state field: machines_discussed
        context_schema=CopilotContext,      # fixed settings: day, plant, role
        checkpointer=checkpointer or get_checkpointer(),
        name="maintenance_assistant",
    )


def ask(agent, question: str, thread_id: str, day: int) -> dict:
    """
    Send one question to the agent and collect what the UI needs:
    the answer, which tools were used (for transparency), and the state.
    """
    result = agent.invoke(
        {"messages": [{"role": "user", "content": question}]},
        config={"configurable": {"thread_id": thread_id}},
        context=CopilotContext(day=day),
    )

    messages = result["messages"]

    # Find where THIS question starts, so we only show tools used for it.
    start = 0
    for index in range(len(messages) - 1, -1, -1):
        if messages[index].type == "human":
            start = index
            break

    tool_steps = []
    for message in messages[start:]:
        for call in getattr(message, "tool_calls", None) or []:
            tool_steps.append({"tool": call["name"], "input": call.get("args", {})})

    return {
        "answer": str(messages[-1].content),
        "tool_steps": tool_steps,
        "machines_discussed": result.get("machines_discussed", []),
    }
