"""
workflow.py
===========
LangGraph workflows (Sprint 3 Parts 3 and 4).

    "The LLM decides where JUDGEMENT is needed. LangGraph ENFORCES where RULES decide."

GRAPH 1  MONTHLY REVIEW (parallel): 8 customers + 3 reps checked at once (Send + reducer).

GRAPH 2  VARIANCE (one customer, one month)
    load_rows -> check_data -> compute_kpis -> [route_by_rule]
        on_budget -> record_ok -> END
        investigate/escalate -> analyse (SUBGRAPH: find -> verify) -> draft_commentary
            -> [route_by_size]  escalate -> flag_for_management -> approval
                                else     ->                        approval
            -> [route_by_decision] approve -> save_to_report -> check_recurring -> END
                                   reject  -> record_rejection -> check_recurring -> END

GRAPH 3  FORECAST (one sales rep, all months)
    load_rows -> check_data -> compute_kpis -> [route_by_rule]
        accurate -> record_ok -> END
        biased/volatile -> analyse (SAME SUBGRAPH) -> calculate_correction (code) -> draft_coaching
            -> approval -> [route_by_decision] -> save_to_report / record_rejection -> check_recurring -> END

Only APPROVED commentaries and coaching notes appear in the monthly sales report.
"""

import operator
import re
import uuid
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from sales import analytics, config, memory
from sales.knowledge_base import format_hits_for_llm, get_knowledge_base
from sales.llm import get_chat_model
from sales.prompts import COACHING_PROMPT, COMMENTARY_PROMPT
from sales.schemas import Action, CoachingNote, Commentary, ForecastDiagnosis, VarianceDriver
from sales.security import looks_like_injection

# ===========================================================================
# GRAPH 1: MONTHLY REVIEW
# ===========================================================================


class ReviewState(TypedDict):
    month: int
    results: Annotated[list[dict], operator.add]
    summary: dict


def fan_out(state: ReviewState) -> list[Send]:
    return ([Send("check_customer", {"customer": c, "month": state["month"]}) for c in analytics.customers()]
            + [Send("check_rep", {"rep": r}) for r in analytics.reps()])


def check_customer(task: dict) -> dict:
    v = analytics.customer_variance(task["customer"], task["month"])
    return {"results": [{"mode": "variance", "partner": v["customer"], "value": v["var_pct"], "status": v["status"]}]}


def check_rep(task: dict) -> dict:
    a = analytics.rep_accuracy(task["rep"])
    return {"results": [{"mode": "forecast", "partner": a["rep"], "value": a["bias_pct"], "status": a["pattern"]}]}


def summarize(state: ReviewState) -> dict:
    ok = {"on_budget", "accurate"}
    return {"summary": {"needs_attention": [r["partner"] for r in state["results"] if r["status"] not in ok]}}


def build_review_graph():
    builder = StateGraph(ReviewState)
    builder.add_node("start_review", lambda state: {})
    builder.add_node("check_customer", check_customer)
    builder.add_node("check_rep", check_rep)
    builder.add_node("summarize", summarize)
    builder.add_edge(START, "start_review")
    builder.add_conditional_edges("start_review", fan_out, ["check_customer", "check_rep"])
    builder.add_edge("check_customer", "summarize")
    builder.add_edge("check_rep", "summarize")
    builder.add_edge("summarize", END)
    return builder.compile()


REVIEW_GRAPH = build_review_graph()


def run_monthly_review(month: int) -> dict:
    result = REVIEW_GRAPH.invoke({"month": month, "results": []})
    result["results"] = sorted(result["results"], key=lambda r: (r["mode"], r["partner"]))
    return result


# ===========================================================================
# Shared state
# ===========================================================================


class GraphInput(TypedDict):
    mode: str          # "variance" or "forecast"
    partner: str       # customer or rep
    month: int         # 0 for forecast (all months)


class GraphOutput(TypedDict):
    mode: str
    partner: str
    month: int
    kpis: dict
    status: str
    finding: dict
    text: dict
    audit_log: list[str]


class GraphState(TypedDict):
    mode: str
    partner: str
    month: int
    kpis: dict
    finding: dict
    rule_answer: str
    evidence: list[dict]
    steps: list[dict]
    text: dict          # commentary (variance) or coaching note (forecast)
    decision: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


class PrivateRows(TypedDict):
    """PRIVATE: raw sales lines, only for the data check; never returned, never sent to the LLM."""

    raw_rows: list[dict]


def load_rows(state: GraphState) -> PrivateRows:
    rows = analytics.lines()
    if state["mode"] == "variance":
        rows = rows[(rows["customer"] == state["partner"]) & (rows["month"] == state["month"])]
    else:
        rows = rows[rows["rep"] == state["partner"]]
    return {"raw_rows": rows.to_dict("records")}


def check_data(state: PrivateRows) -> dict:
    rows = state["raw_rows"]
    bad = sum(1 for r in rows if r["actual_qty"] < 0 or r["budget_price"] <= 0)
    return {"audit_log": [f"data check: {len(rows)} sales lines, {bad} invalid"]}


def compute_kpis(state: GraphState) -> dict:
    if state["mode"] == "variance":
        k = analytics.customer_variance(state["partner"], state["month"])
        line = (f"actual {k['actual_rev']:,.0f} vs budget {k['budget_rev']:,.0f} EUR ({k['var_pct']:+.1f} %); "
                f"price {k['price_effect']:+,.0f}, volume {k['volume_effect']:+,.0f}, mix {k['mix_effect']:+,.0f}; status {k['status']}")
    else:
        k = analytics.rep_accuracy(state["partner"])
        k["status"] = k["pattern"]
        line = f"WAPE {k['wape_pct']} %, bias {k['bias_pct']:+.1f} %, pattern {k['pattern']}"
    return {"kpis": k, "audit_log": [f"KPIs (code): {line}"]}


def route_by_rule(state: GraphState) -> str:
    """CONDITIONAL EDGE: the business rules decide, not the LLM."""
    return "record_ok" if state["kpis"]["status"] in ("on_budget", "accurate") else "analyse"


def record_ok(state: GraphState, config: RunnableConfig) -> dict:
    memory.upsert_investigation(config["configurable"]["thread_id"], state["mode"], state["partner"], state["month"], "ok")
    return {"status": "ok", "audit_log": ["within the rules: no investigation needed"]}


# ===========================================================================
# SUBGRAPH: analyse = find -> verify (used by both graphs)
# ===========================================================================


class SubInput(TypedDict):
    mode: str
    partner: str
    month: int
    kpis: dict


class SubOutput(TypedDict):
    finding: dict
    rule_answer: str
    evidence: list[dict]
    steps: list[dict]
    audit_log: list[str]


class SubState(TypedDict):
    mode: str
    partner: str
    month: int
    kpis: dict
    finding: dict
    rule_answer: str
    evidence: list[dict]
    steps: list[dict]
    audit_log: Annotated[list[str], operator.add]


_AGENTS: dict = {}


def _agent(mode: str):
    if mode not in _AGENTS:
        from sales.agents import build_investigator
        _AGENTS[mode] = build_investigator(mode)
    return _AGENTS[mode]


def _first_sentence(text: str) -> str:
    return re.split(r"(?<=\.)\s", text.split("]\n", 1)[-1].strip())[0]


def find(state: SubState) -> dict:
    """LIVE: the ReAct investigator. DEMO: rule-based pipeline + the most relevant CRM note."""
    mode, partner, month, k = state["mode"], state["partner"], state["month"], state["kpis"]
    kb = get_knowledge_base()
    agent = _agent(mode)

    if mode == "variance":
        rule_driver, direction, effects = analytics.rule_based_driver(partner, month)
        rule_answer = rule_driver
        hits = kb.search(f"{partner} {rule_driver} order price volume", k=2, kind="note", partner=partner, month=month)
        if agent is None:
            trend = analytics.customer_trend(partner)
            earlier = trend[trend["month"] < month].tail(3)["var_pct"]
            finding = VarianceDriver(
                driver=rule_driver, direction=direction, confidence="high",
                business_reason=_first_sentence(hits[0]["text"]) if hits else "No CRM note found.",
                explanation=(f"[Demo mode, rule-based] {partner} was {k['var_eur']:+,.0f} EUR ({k['var_pct']:+.1f} %) vs budget "
                             f"in {k['month_name']}. The biggest effect is {rule_driver} ({effects[rule_driver]:+,.0f} EUR)."),
                one_time=not bool((earlier < 0).all() and direction == "negative"),
                key_facts=[f"{name} effect {value:+,.0f} EUR" for name, value in effects.items()],
                evidence_sources=[h["source_id"] for h in hits])
            steps, who = [{"tool": "rule_based_pipeline", "input": {"customer": partner, "month": month}}], "demo rules"
    else:
        rule_answer = analytics.rule_based_forecast_pattern(partner)
        hits = kb.search(f"{partner} forecast", k=2, kind="note", partner=partner)
        if agent is None:
            finding = ForecastDiagnosis(
                pattern=rule_answer, confidence="high",
                likely_reason=_first_sentence(hits[0]["text"]) if hits else "No CRM note found.",
                explanation=(f"[Demo mode, rule-based] {partner}'s bias is {k['bias_pct']:+.1f} % and WAPE {k['wape_pct']} % "
                             f"over Jan-Oct, so the rules say {rule_answer.replace('_', ' ')}."),
                key_facts=[f"bias {k['bias_pct']:+.1f} %", f"WAPE {k['wape_pct']} %", f"correction factor {k['correction_factor']}"],
                evidence_sources=[h["source_id"] for h in hits])
            steps, who = [{"tool": "rule_based_pipeline", "input": {"rep": partner}}], "demo rules"

    if agent is not None:
        from sales.agents import investigate_with_agent
        finding, steps = investigate_with_agent(agent, mode, partner, month)
        who = f"ReAct agent ({len(steps)} tool calls)"
    result = finding.model_dump()
    label = result.get("driver") or result.get("pattern")
    return {"finding": result, "rule_answer": rule_answer, "evidence": hits, "steps": steps,
            "audit_log": [f"finding by {who}: {label} ({result['confidence']} confidence)"]}


def verify(state: SubState) -> dict:
    """TRUST, BUT VERIFY: code checks the agent's answer against the numbers."""
    finding = dict(state["finding"])
    if state["mode"] == "variance":
        effects = {"price": state["kpis"]["price_effect"], "volume": state["kpis"]["volume_effect"], "mix": state["kpis"]["mix_effect"]}
        claimed = abs(effects.get(finding["driver"], 0))
        ok = finding["driver"] == "unknown" or claimed >= 0.5 * max(abs(v) for v in effects.values())
    else:
        ok = finding["pattern"] in (state["rule_answer"], "unknown")
    if ok:
        return {"finding": finding, "audit_log": ["verification passed: the finding matches the numbers"]}
    finding["confidence"] = "low"
    finding["key_facts"] = finding["key_facts"] + [f"Check: the numbers point to '{state['rule_answer']}'."]
    return {"finding": finding, "audit_log": [f"verification WARNING: numbers point to {state['rule_answer']}"]}


def build_analyse_subgraph():
    builder = StateGraph(SubState, input_schema=SubInput, output_schema=SubOutput)
    builder.add_node("find", find)
    builder.add_node("verify", verify)
    builder.add_edge(START, "find")
    builder.add_edge("find", "verify")
    builder.add_edge("verify", END)
    return builder.compile()


# ===========================================================================
# VARIANCE-only nodes
# ===========================================================================
POLICY_QUERY = {
    ("volume", "negative"): "corrective actions after a volume loss",
    ("mix", "negative"): "corrective actions after an unfavourable product mix",
    ("price", "negative"): "corrective actions after unplanned price erosion",
}


def _actions_from_policy(hits: list[dict], owner: str) -> list[Action]:
    for hit in hits:
        if "Corrective actions" in hit["text"] or "Coaching actions" in hit["text"]:
            bullets = re.findall(r"^- (.+)$", hit["text"], flags=re.MULTILINE)
            if bullets:
                return [Action(action=b.strip().rstrip("."), owner=owner, due_in_days=14 * (i + 1),
                               source_id=hit["source_id"]) for i, b in enumerate(bullets[:3])]
    return [Action(action="Monitor next month's orders and confirm the variance does not repeat", owner=owner,
                   due_in_days=30, source_id=hits[0]["source_id"] if hits else "commentary_guideline#4")]


def draft_commentary(state: GraphState) -> dict:
    k, f = state["kpis"], state["finding"]
    query = POLICY_QUERY.get((f["driver"], f["direction"]), "positive variances one-time commentary")
    policies = get_knowledge_base().search(query, k=3, kind="policy")
    llm = get_chat_model("cheap")
    if llm is None:
        sign = "above" if k["var_eur"] >= 0 else "below"
        text = Commentary(
            headline=f"{state['partner']} {abs(k['var_pct']):.1f} % {sign} budget in {k['month_name']}, driven by {f['driver']}",
            commentary=(f"{state['partner']} was {abs(k['var_eur']):,.0f} EUR ({abs(k['var_pct']):.1f} %) {sign} budget in "
                        f"{k['month_name']}. The main driver was {f['driver']} ({k[f['driver'] + '_effect']:+,.0f} EUR). "
                        f"{f['business_reason']} "
                        + ("This looks one-time." if f["one_time"] else "This is part of a trend and needs action.")),
            actions=_actions_from_policy(policies, "sales director" if k["status"] == "escalate" else "sales rep"))
        who = "demo template"
    else:
        text = llm.with_structured_output(Commentary).invoke(COMMENTARY_PROMPT.format(
            variance=str(k), driver=str(f), policies=format_hits_for_llm(policies)))
        who = config.CHEAP_MODEL
    return {"text": text.model_dump(), "audit_log": [f"commentary drafted by {who}"]}


def route_by_size(state: GraphState) -> str:
    """CONDITIONAL EDGE: 15 % or more goes to the management summary."""
    return "flag_for_management" if state["kpis"]["status"] == "escalate" else "approval"


def flag_for_management(state: GraphState) -> dict:
    text = f"MANAGEMENT SUMMARY: {state['partner']} {state['kpis']['var_pct']:+.1f} % vs budget in {state['kpis']['month_name']}"
    memory.log_event("escalation", text)
    return {"audit_log": [text]}


# ===========================================================================
# FORECAST-only nodes
# ===========================================================================
def calculate_correction(state: GraphState) -> dict:
    """CODE: correction factor = actual / forecast of the last 3 months."""
    factor = state["kpis"]["correction_factor"]
    return {"audit_log": [f"correction factor calculated by code: {factor} (multiply next forecasts by this)"]}


def draft_coaching(state: GraphState) -> dict:
    k, f = state["kpis"], state["finding"]
    section = "coaching actions for over-forecasting" if f["pattern"] == "over_forecasting" else "coaching actions for under-forecasting"
    guideline = get_knowledge_base().search(section, k=3, kind="policy")
    llm = get_chat_model("cheap")
    if llm is None:
        points = [a.action for a in _actions_from_policy(guideline, "sales rep")]
        text = CoachingNote(
            summary=(f"{state['partner']}'s forecasts were {abs(k['bias_pct']):.1f} % "
                     f"{'too high' if k['bias_pct'] > 0 else 'too low'} over Jan-Oct (WAPE {k['wape_pct']} %)."),
            coaching_points=points,
            correction=f"Multiply the next forecasts by {k['correction_factor']} until the bias is below 10 %.",
            sources=[g["source_id"] for g in guideline])
        who = "demo template"
    else:
        text = llm.with_structured_output(CoachingNote).invoke(COACHING_PROMPT.format(
            accuracy=str(k), diagnosis=str(f), guideline=format_hits_for_llm(guideline)))
        who = config.CHEAP_MODEL
    return {"text": text.model_dump(), "audit_log": [f"coaching note drafted by {who}"]}


# ===========================================================================
# Shared end: approval, save, recurring patterns
# ===========================================================================
def approval(state: GraphState) -> dict:
    """HUMAN-IN-THE-LOOP: the sales controller approves or rejects the text."""
    decision = interrupt({"mode": state["mode"], "partner": state["partner"], "month": state["month"],
                          "kpis": state["kpis"], "finding": state["finding"], "text": state["text"],
                          "evidence": state["evidence"], "steps": state["steps"]})
    return {"decision": decision, "audit_log": [f"human decision: {decision.get('action')}"]}


def route_by_decision(state: GraphState) -> str:
    return "save_to_report" if state["decision"].get("action") == "approve" else "record_rejection"


def _clean_note(note: str) -> str:
    note = (note or "").strip()[:500]
    if looks_like_injection(note):
        memory.log_event("blocked_note", note)
        return "[note removed: it looked like an instruction to the AI]"
    return note


def _label(state) -> str:
    return state["finding"].get("driver") or state["finding"].get("pattern")


def save_to_report(state: GraphState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]
    memory.save_decision(thread_id, state["mode"], state["partner"], state["month"], _label(state), state["text"],
                         "approved", _clean_note(state["decision"].get("note", "")))
    memory.upsert_investigation(thread_id, state["mode"], state["partner"], state["month"], "approved", _label(state))
    subject = state["text"].get("headline") or state["text"].get("summary")
    body = state["text"].get("commentary") or (state["text"]["summary"] + " " + state["text"]["correction"])
    memory.add_to_outbox(state["mode"], state["partner"], subject, body)
    return {"status": "approved", "audit_log": ["approved: added to the monthly sales report"]}


def record_rejection(state: GraphState, config: RunnableConfig) -> dict:
    thread_id, note = config["configurable"]["thread_id"], _clean_note(state["decision"].get("note", ""))
    memory.save_decision(thread_id, state["mode"], state["partner"], state["month"], _label(state), state["text"], "rejected", note)
    memory.upsert_investigation(thread_id, state["mode"], state["partner"], state["month"], "rejected", _label(state))
    return {"status": "rejected", "audit_log": [f"rejected: {note or 'no reason given'} (not in the report)"]}


def check_recurring(state: GraphState) -> dict:
    found = [fact for partner, fact in analytics.detect_recurring_patterns()
             if partner == state["partner"] and memory.propose_fact(fact, partner)]
    return {"audit_log": [f"recurring patterns proposed for approval: {len(found)}"]}


# ===========================================================================
# Build the graphs
# ===========================================================================
def _common(builder: StateGraph) -> None:
    for name, node in [("load_rows", load_rows), ("check_data", check_data), ("compute_kpis", compute_kpis),
                       ("record_ok", record_ok), ("analyse", build_analyse_subgraph()), ("approval", approval),
                       ("save_to_report", save_to_report), ("record_rejection", record_rejection),
                       ("check_recurring", check_recurring)]:
        builder.add_node(name, node)
    builder.add_edge(START, "load_rows")
    builder.add_edge("load_rows", "check_data")
    builder.add_edge("check_data", "compute_kpis")
    builder.add_conditional_edges("compute_kpis", route_by_rule, ["record_ok", "analyse"])
    builder.add_edge("record_ok", END)
    builder.add_conditional_edges("approval", route_by_decision, ["save_to_report", "record_rejection"])
    builder.add_edge("save_to_report", "check_recurring")
    builder.add_edge("record_rejection", "check_recurring")
    builder.add_edge("check_recurring", END)


def build_variance_graph(checkpointer=None):
    from sales.checkpoints import get_checkpointer
    builder = StateGraph(GraphState, input_schema=GraphInput, output_schema=GraphOutput)
    _common(builder)
    builder.add_node("draft_commentary", draft_commentary)
    builder.add_node("flag_for_management", flag_for_management)
    builder.add_edge("analyse", "draft_commentary")
    builder.add_conditional_edges("draft_commentary", route_by_size, ["flag_for_management", "approval"])
    builder.add_edge("flag_for_management", "approval")
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


def build_forecast_graph(checkpointer=None):
    from sales.checkpoints import get_checkpointer
    builder = StateGraph(GraphState, input_schema=GraphInput, output_schema=GraphOutput)
    _common(builder)
    builder.add_node("calculate_correction", calculate_correction)
    builder.add_node("draft_coaching", draft_coaching)
    builder.add_edge("analyse", "calculate_correction")
    builder.add_edge("calculate_correction", "draft_coaching")
    builder.add_edge("draft_coaching", "approval")
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


_GRAPHS: dict = {}


def get_graph(mode: str):
    if mode not in _GRAPHS:
        _GRAPHS[mode] = build_variance_graph() if mode == "variance" else build_forecast_graph()
    return _GRAPHS[mode]


def start(mode: str, partner: str, month: int = 0) -> dict:
    graph = get_graph(mode)
    thread_id = f"{mode[:3]}-{partner}-M{month}-{uuid.uuid4().hex[:6]}"
    memory.upsert_investigation(thread_id, mode, partner, month, "running")
    result = graph.invoke({"mode": mode, "partner": partner, "month": month}, {"configurable": {"thread_id": thread_id}})
    pending = get_pending(mode, thread_id)
    if pending:
        memory.upsert_investigation(thread_id, mode, partner, month, "waiting_approval",
                                    pending["finding"].get("driver") or pending["finding"].get("pattern"))
    return {"thread_id": thread_id, "status": "waiting_approval" if pending else result.get("status"),
            "result": result, "pending": pending}


def get_pending(mode: str, thread_id: str) -> dict | None:
    snapshot = get_graph(mode).get_state({"configurable": {"thread_id": thread_id}})
    return snapshot.interrupts[0].value if snapshot.interrupts else None


def get_audit_log(mode: str, thread_id: str) -> list[str]:
    return get_graph(mode).get_state({"configurable": {"thread_id": thread_id}}).values.get("audit_log", [])


def resume(mode: str, thread_id: str, action: str, note: str = "") -> dict:
    return get_graph(mode).invoke(Command(resume={"action": action, "note": note}), {"configurable": {"thread_id": thread_id}})
