"""
agents.py
=========
The SUPERVISOR agent (multi-agent pattern "agents as tools", Sprint 3).

The supervisor has no data of its own. Its tools ARE the four specialists:
each ask_* tool returns that specialist's code facts and (in live mode) the answer
of the specialist's own ReAct agent. The supervisor decides whom to ask, in which
order, and connects the answers. get_cause_chains keeps it honest: only links that
code verified may be claimed.

Compare with workflow.py, the ORCHESTRATOR graph: there, routing and the parallel
fan-out are fixed graph steps, and only the final synthesis uses the LLM.
"""

import json

from langchain.agents import create_agent
from langchain.agents.middleware import dynamic_prompt
from langchain.tools import tool

from tower import causal_map, config
from tower.checkpoints import get_checkpointer
from tower.llm import get_chat_model
from tower.middleware import build_middleware
from tower.prompts import SUPERVISOR_PROMPT
from tower.specialists import consult, extract_partners, kpi_snapshot


def _ask(name: str, question: str) -> str:
    result = consult(name, question, extract_partners(question))
    text = "Facts (code):\n- " + "\n- ".join(result["facts"])
    if result["agent_answer"]:
        text += f"\n\n{result['label']} agent says:\n{result['agent_answer']}"
    return text


@tool
def ask_maintenance(question: str) -> str:
    """Ask the Maintenance Copilot about machine health, sensors, breakdowns and repairs (M-01..M-09)."""
    return _ask("maintenance", question)


@tool
def ask_plan_adherence(question: str) -> str:
    """Ask the Plan Adherence Copilot about production plan vs actual, volume and schedule compliance (L1-L3)."""
    return _ask("plan_adherence", question)


@tool
def ask_otif(question: str) -> str:
    """Ask the OTIF Copilot about deliveries to customers and from suppliers, OTIF and supplier penalties."""
    return _ask("otif", question)


@tool
def ask_sales(question: str) -> str:
    """Ask the Sales Copilot about revenue vs budget, price-volume-mix and sales forecasts."""
    return _ask("sales", question)


@tool
def ask_finance_logistics(question: str) -> str:
    """Ask the Finance & Logistics Copilot about receivables, DSO, cost centres, EBIT, stock and pallets."""
    return _ask("finance_logistics", question)


@tool
def ask_business_functions(question: str) -> str:
    """Ask the Business Functions Copilot about Marketing, R&D, Quality, HR, Health & Safety, Energy,
    Procurement, Customer Service or IT."""
    return _ask("enterprise", question)


@tool
def ask_cyber(question: str) -> str:
    """Ask the Cyber Defense Center about security incidents, attacks and backups."""
    return _ask("cyber", question)


@tool
def ask_supply_chain(question: str) -> str:
    """Ask the Supply Chain Tower about supplier risk, resilience, LkSG and Scope 3."""
    return _ask("scrt", question)


@tool
def ask_quality(question: str) -> str:
    """Ask the Quality & Service Center about SPC, gauges, warranty and recalls."""
    return _ask("qse", question)


@tool
def ask_order_to_cash(question: str) -> str:
    """Ask the Order-to-Cash Command Center about order margins, discounts, logistics, customs and currency."""
    return _ask("o2c", question)


@tool
def ask_processes(question: str) -> str:
    """Ask the Process Suite about invoices, capacity (S&OP), scheduling, service tickets and attrition."""
    return _ask("procs", question)


@tool
def ask_service_agent(question: str) -> str:
    """Ask the Customer Service Agent about ticket resolution and credits."""
    return _ask("csr", question)


@tool
def ask_treasury(question: str) -> str:
    """Ask the Treasury Copilot about the 13-week cash forecast."""
    return _ask("treasury", question)


@tool
def ask_esg(question: str) -> str:
    """Ask the ESG & CSRD Copilot about emissions, data quality and materiality."""
    return _ask("esg", question)


@tool
def ask_legal(question: str) -> str:
    """Ask the Legal & Contracts Copilot about contracts, deadlines and risky clauses."""
    return _ask("legal", question)


@tool
def ask_tax(question: str) -> str:
    """Ask the Tax Copilot about VAT treatment and filing deadlines."""
    return _ask("tax", question)


@tool
def ask_engineering(question: str) -> str:
    """Ask the Engineering & PLM Copilot about design changes and product revisions."""
    return _ask("plm", question)


@tool
def ask_energy(question: str) -> str:
    """Ask the Energy Optimisation Copilot about electricity cost and moving flexible loads."""
    return _ask("energy", question)


@tool
def ask_strategy(question: str) -> str:
    """Ask the Strategy & Targets Copilot about objectives and key results."""
    return _ask("strategy", question)


@tool
def get_health() -> str:
    """Company health score (0-100) per area and overall, its weekly trend, and the early warnings."""
    from tower.health import overall, trend
    from tower.warnings import all_warnings
    return json.dumps({"week_4": overall(4), "trend": trend(),
                       "warnings": [{k: w[k] for k in ("severity", "title", "first_signal")} for w in all_warnings()]}, indent=1)


@tool
def get_cause_chains(question: str) -> str:
    """Verified cross-project cause chains for the names in the question (customers, suppliers, lines, machines)."""
    partners = extract_partners(question)
    chains = causal_map.chains_for(partners)
    if not chains:
        return f"No verified cross-project chain for {partners or 'this question'}."
    return json.dumps([{k: c[k] for k in ("id", "title", "verified", "impact_eur", "links")} |
                       {"events": [f"{e['id']}: {e['evidence']}" for e in c["events"]]} for c in chains], indent=1)


@tool
def get_cockpit() -> str:
    """Headline KPIs of all four areas: machines, plan adherence, OTIF, sales."""
    return json.dumps(kpi_snapshot(), indent=1)


SUPERVISOR_TOOLS = [get_cause_chains, ask_maintenance, ask_plan_adherence, ask_otif, ask_sales, ask_finance_logistics,
                    ask_business_functions, ask_cyber, ask_supply_chain, ask_quality, ask_order_to_cash, ask_processes, ask_service_agent, ask_treasury, ask_esg, ask_legal, ask_tax, ask_engineering, ask_energy, ask_strategy,
                    get_cockpit, get_health]


@dynamic_prompt
def _prompt(request) -> str:
    return SUPERVISOR_PROMPT.format(plant_name=config.PLANT_NAME)


def build_supervisor(model=None, checkpointer=None):
    model = model or get_chat_model("strong")
    if model is None:
        return None
    return create_agent(model=model, tools=SUPERVISOR_TOOLS, middleware=[_prompt, *build_middleware()],
                        checkpointer=checkpointer or get_checkpointer(), name="control_tower_supervisor")


def ask(agent, question: str, thread_id: str) -> dict:
    result = agent.invoke({"messages": [{"role": "user", "content": question}]}, config={"configurable": {"thread_id": thread_id}})
    messages = result["messages"]
    start = max(i for i, m in enumerate(messages) if m.type == "human")
    steps = [{"tool": c["name"], "input": c.get("args", {})} for m in messages[start:] for c in (getattr(m, "tool_calls", None) or [])]
    return {"answer": str(messages[-1].content), "tool_steps": steps}
