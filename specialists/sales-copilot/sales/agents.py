"""
agents.py
=========
Three ReAct agents built with LangChain's `create_agent`:

1. VARIANCE INVESTIGATOR -> finds the driver (price, volume, mix) and the business reason
   behind one customer's monthly variance. Returns VarianceDriver.
2. FORECAST INVESTIGATOR -> finds why a rep's forecasts are biased or volatile. Returns ForecastDiagnosis.
3. CHAT AGENT            -> answers questions about sales and forecasts, with memory.

The investigators run INSIDE the LangGraph graphs (workflow.py), choose their own tools
(ReAct) and must answer in a fixed Pydantic shape (response_format).
"""

from langchain.agents import create_agent
from langchain.agents.middleware import dynamic_prompt

from sales import config
from sales.checkpoints import get_checkpointer
from sales.llm import get_chat_model
from sales.middleware import build_middleware
from sales.prompts import CHAT_PROMPT, FORECAST_INVESTIGATOR_PROMPT, VARIANCE_INVESTIGATOR_PROMPT
from sales.schemas import ForecastDiagnosis, VarianceDriver
from sales.tools import CHAT_TOOLS, FORECAST_TOOLS, VARIANCE_TOOLS, SalesContext, SalesState

SETUP = {
    "variance": (VARIANCE_TOOLS, VARIANCE_INVESTIGATOR_PROMPT, VarianceDriver),
    "forecast": (FORECAST_TOOLS, FORECAST_INVESTIGATOR_PROMPT, ForecastDiagnosis),
}


def _prompt(template: str):
    @dynamic_prompt
    def prompt(request) -> str:
        context = request.runtime.context
        return template.format(plant_name=context.company if context else config.PLANT_NAME)
    return prompt


def build_investigator(mode: str, model=None):
    """mode = 'variance' or 'forecast'. None in demo mode."""
    model = model or get_chat_model("strong")
    if model is None:
        return None
    tools, template, schema = SETUP[mode]
    return create_agent(model=model, tools=tools, middleware=[_prompt(template), *build_middleware()],
                        state_schema=SalesState, context_schema=SalesContext, response_format=schema,
                        name=f"{mode}_investigator")


def investigate_with_agent(agent, mode: str, partner: str, month: int = 0):
    task = (f"Customer {partner} has a budget variance in {config.MONTH_NAMES[month - 1]} 2026. Find the driver and reason."
            if mode == "variance" else f"Check the forecast quality of sales rep {partner} and explain any pattern.")
    result = agent.invoke({"messages": [{"role": "user", "content": task}]}, context=SalesContext())
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in result["messages"]
             for c in (getattr(m, "tool_calls", None) or []) if c["name"] not in ("VarianceDriver", "ForecastDiagnosis")]
    return result["structured_response"], steps


def build_chat_agent(model=None, checkpointer=None):
    model = model or get_chat_model("cheap")
    if model is None:
        return None
    return create_agent(model=model, tools=CHAT_TOOLS, middleware=[_prompt(CHAT_PROMPT), *build_middleware()],
                        state_schema=SalesState, context_schema=SalesContext,
                        checkpointer=checkpointer or get_checkpointer(), name="sales_chat")


def ask(agent, question: str, thread_id: str) -> dict:
    result = agent.invoke({"messages": [{"role": "user", "content": question}]},
                          config={"configurable": {"thread_id": thread_id}}, context=SalesContext())
    messages = result["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in messages[start:]
             for c in (getattr(m, "tool_calls", None) or [])]
    return {"answer": str(messages[-1].content), "tool_steps": steps, "topics": result.get("topics_discussed", [])}
