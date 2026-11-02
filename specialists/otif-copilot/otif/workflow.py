"""
workflow.py
===========
LangGraph workflows (Sprint 3 Parts 3 and 4).

    "The LLM decides where JUDGEMENT is needed. LangGraph ENFORCES where RULES decide."

GRAPH 1  WEEKLY REVIEW (parallel): checks 5 customers + 4 suppliers at once with Send + reducer.

GRAPH 2  OUTBOUND INVESTIGATION (one customer, one week)
    load_lines -> check_data -> compute_otif -> [route_by_otif]
        on_target -> record_on_target -> END
        miss/escalate -> investigate (SUBGRAPH: find_cause -> verify_cause) -> draft_customer_plan
            -> [route_by_customer_status]  escalate -> escalate_to_sales -> approval
                                           miss     ->                      approval
            -> [route_by_decision] approve -> save_and_send -> check_recurring -> END
                                   reject  -> record_rejection -> check_recurring -> END

GRAPH 3  INBOUND INVESTIGATION (one supplier, the whole month)
    load_receipts -> check_data -> compute_scorecard -> [route_by_otif]
        on_target -> record_on_target -> END
        below target -> investigate (SAME SUBGRAPH) -> calculate_penalty (code)
            -> [route_by_level]  formal_warning      -> draft_formal_warning      -> approval
                                 improvement_request -> draft_improvement_request -> approval
            -> [route_by_decision] approve -> save_and_send -> check_recurring -> END
                                   reject  -> record_rejection -> check_recurring -> END

Nothing is really e-mailed: approved messages go to the OUTBOX table.
"""

import operator
import re
import uuid
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from otif import config, kpis, memory
from otif.knowledge_base import format_hits_for_llm, get_knowledge_base
from otif.llm import get_chat_model
from otif.prompts import OUTBOUND_PLAN_PROMPT, SUPPLIER_EMAIL_PROMPT
from otif.schemas import Action, InboundRootCause, OutboundPlan, OutboundRootCause, SupplierEscalation
from otif.security import looks_like_injection

# ===========================================================================
# GRAPH 1: WEEKLY REVIEW
# ===========================================================================


class ReviewState(TypedDict):
    week: int
    results: Annotated[list[dict], operator.add]     # reducer: parallel results are ADDED
    summary: dict


def fan_out(state: ReviewState) -> list[Send]:
    sends = [Send("check_customer", {"customer": c, "week": state["week"]}) for c in kpis.customers()]
    return sends + [Send("check_supplier", {"supplier": s, "week": state["week"]}) for s in kpis.suppliers()]


def check_customer(task: dict) -> dict:
    c = kpis.customer_week(task["customer"], task["week"])
    return {"results": [{"direction": "outbound", "partner": c["customer"], "otif_pct": c["otif_pct"], "status": c["status"]}]}


def check_supplier(task: dict) -> dict:
    s = kpis.supplier_scorecard(task["supplier"], task["week"])
    return {"results": [{"direction": "inbound", "partner": s["supplier"], "otif_pct": s["otif_pct"], "status": s["level"]}]}


def summarize(state: ReviewState) -> dict:
    return {"summary": {"needs_attention": [r["partner"] for r in state["results"] if r["status"] != "on_target"]}}


def build_review_graph():
    builder = StateGraph(ReviewState)
    builder.add_node("start_review", lambda state: {})
    builder.add_node("check_customer", check_customer)
    builder.add_node("check_supplier", check_supplier)
    builder.add_node("summarize", summarize)
    builder.add_edge(START, "start_review")
    builder.add_conditional_edges("start_review", fan_out, ["check_customer", "check_supplier"])
    builder.add_edge("check_customer", "summarize")
    builder.add_edge("check_supplier", "summarize")
    builder.add_edge("summarize", END)
    return builder.compile()


REVIEW_GRAPH = build_review_graph()


def run_weekly_review(week: int) -> dict:
    result = REVIEW_GRAPH.invoke({"week": week, "results": []})
    result["results"] = sorted(result["results"], key=lambda r: (r["direction"] != "outbound", r["partner"]))
    return result


# ===========================================================================
# Shared state for both investigation graphs
# ===========================================================================


class InvestigationInput(TypedDict):
    direction: str
    partner: str
    week: int          # 0 for inbound (the whole month)


class InvestigationOutput(TypedDict):
    direction: str
    partner: str
    week: int
    kpis: dict
    status: str
    root_cause: dict
    message: dict
    audit_log: list[str]


class InvestigationState(TypedDict):
    direction: str
    partner: str
    week: int
    kpis: dict
    root_cause: dict
    rule_cause: str
    cause_counts: dict
    evidence: list[dict]
    steps: list[dict]
    message: dict          # outbound: plan + customer message; inbound: supplier e-mail
    decision: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


class PrivateRows(TypedDict):
    """PRIVATE: raw rows for the data check only; never returned, never sent to the LLM."""

    raw_rows: list[dict]


def load_rows(state: InvestigationState) -> PrivateRows:
    if state["direction"] == "outbound":
        rows = kpis.table("outbound_lines")
        rows = rows[(rows["customer"] == state["partner"]) & (rows["week"] == state["week"])]
    else:
        rows = kpis.table("inbound_receipts")
        rows = rows[rows["supplier"] == state["partner"]]
    return {"raw_rows": rows.to_dict("records")}


def check_data(state: PrivateRows) -> dict:
    rows = state["raw_rows"]
    qty_key = "order_qty" if rows and "order_qty" in rows[0] else "ordered_qty"
    bad = sum(1 for r in rows if r[qty_key] <= 0)
    return {"audit_log": [f"data check: {len(rows)} rows, {bad} with invalid quantities"]}


def compute_kpis(state: InvestigationState) -> dict:
    if state["direction"] == "outbound":
        k = kpis.customer_week(state["partner"], state["week"])
        line = (f"OTIF {k['otif_pct']} % (on time {k['on_time_pct']} %, in full {k['in_full_pct']} %), "
                f"{k['failed_lines']} of {k['lines']} lines failed, status {k['status']}")
    else:
        k = kpis.supplier_scorecard(state["partner"])
        k["status"] = k["level"]
        line = (f"OTIF {k['otif_pct']} % (on time {k['on_time_pct']} %, in full {k['in_full_pct']} %), "
                f"{k['failed_deliveries']} of {k['deliveries']} deliveries failed, level {k['level']}")
    return {"kpis": k, "audit_log": [f"KPIs: {line}"]}


def route_by_otif(state: InvestigationState) -> str:
    """CONDITIONAL EDGE: the 95 % target decides, not the LLM."""
    return "record_on_target" if state["kpis"]["status"] == "on_target" else "investigate"


def record_on_target(state: InvestigationState, config: RunnableConfig) -> dict:
    memory.upsert_investigation(config["configurable"]["thread_id"], state["direction"], state["partner"],
                                state["week"], "on_target", otif_pct=state["kpis"]["otif_pct"])
    return {"status": "on_target", "audit_log": ["OTIF at or above target: no investigation needed"]}


# ===========================================================================
# SUBGRAPH: investigate = find_cause -> verify_cause (used by BOTH graphs)
# Own input/output schemas so the parent's audit_log is not added twice.
# ===========================================================================


class SubInput(TypedDict):
    direction: str
    partner: str
    week: int
    kpis: dict


class SubOutput(TypedDict):
    root_cause: dict
    rule_cause: str
    cause_counts: dict
    evidence: list[dict]
    steps: list[dict]
    audit_log: list[str]


class SubState(TypedDict):
    direction: str
    partner: str
    week: int
    kpis: dict
    root_cause: dict
    rule_cause: str
    cause_counts: dict
    evidence: list[dict]
    steps: list[dict]
    audit_log: Annotated[list[str], operator.add]


NOTE_QUERY = {
    "late_production": "not ready production missing component rush order", "warehouse_delay": "not shipped warehouse",
    "carrier_delay": "carrier late truck road closed", "stock_out": "shelf empty only half stock",
    "picking_error": "picker wrong pallet short", "late_dispatch": "dispatch truck left later planning",
    "transport_delay": "truck broke down delivery arrive", "supplier_shortage": "stock too low backorder half",
    "quality_rejection": "rejected damaged quality", "unknown": "problem delay", "none": "delivery",
}
UPSTREAM = {2: "M-05 breakdown on line L2 stopped P-E production",
            3: "component C-12 from Kontakt GmbH was missing at line L1",
            4: "a rush order for Hartmann took over line L3"}

_AGENTS: dict = {}


def _agent(direction: str):
    if direction not in _AGENTS:
        from otif.agents import build_investigator
        _AGENTS[direction] = build_investigator(direction)
    return _AGENTS[direction]


def find_cause(state: SubState) -> dict:
    """LIVE: the ReAct investigator decides what to check. DEMO: rule-based pipeline (most failed lines wins)."""
    direction, partner, week = state["direction"], state["partner"], state["week"]
    if direction == "outbound":
        rule_cause, counts = kpis.rule_based_outbound_cause(partner, week)
    else:
        rule_cause, counts = kpis.rule_based_inbound_cause(partner)
    agent = _agent(direction)

    if agent is None:
        failed = sum(counts.values())
        facts = [f"{c.replace('_', ' ')}: {n} of {failed} failed lines" for c, n in counts.items() if n]
        explanation = (f"[Demo mode, rule-based] {counts[rule_cause]} of {failed} failed "
                       f"{'lines' if direction == 'outbound' else 'deliveries'} were caused by {rule_cause.replace('_', ' ')}. "
                       f"OTIF was {state['kpis']['otif_pct']} %.")
        if direction == "outbound":
            upstream = UPSTREAM.get(week, "") if rule_cause in ("late_production", "stock_out") else ""
            root = OutboundRootCause(cause=rule_cause, confidence="high", upstream_reason=upstream,
                                     explanation=explanation, key_facts=facts, evidence_sources=[])
        else:
            root = InboundRootCause(cause=rule_cause, confidence="high", explanation=explanation,
                                    key_facts=facts, evidence_sources=[])
        steps, who = [{"tool": "rule_based_pipeline", "input": {"partner": partner}}], "demo rules"
    else:
        from otif.agents import investigate_with_agent
        root, steps = investigate_with_agent(agent, direction, partner, week or None)
        who = f"ReAct agent ({len(steps)} tool calls)"

    hits = get_knowledge_base().search(NOTE_QUERY.get(root.cause, "delay"), k=2, kind="note",
                                       partner=partner, week=week or None)
    root_dict = root.model_dump()
    root_dict["evidence_sources"] = root_dict["evidence_sources"] or [h["source_id"] for h in hits]
    return {"root_cause": root_dict, "rule_cause": rule_cause, "cause_counts": counts, "evidence": hits,
            "steps": steps, "audit_log": [f"root cause by {who}: {root.cause} ({root.confidence} confidence)"]}


def verify_cause(state: SubState) -> dict:
    """TRUST, BUT VERIFY: the agent's cause must explain a real share of the failed lines."""
    root = dict(state["root_cause"])
    claimed = state["cause_counts"].get(root["cause"], 0)
    biggest = max(state["cause_counts"].values()) if state["cause_counts"] else 0
    if root["cause"] != "unknown" and claimed < 0.5 * biggest:
        root["confidence"] = "low"
        root["key_facts"] = root["key_facts"] + [
            f"Check: only {claimed} failed lines show {root['cause']}, but {biggest} show {state['rule_cause']}."]
        return {"root_cause": root, "audit_log": [f"verification WARNING: numbers point to {state['rule_cause']}"]}
    return {"root_cause": root, "audit_log": [f"verification passed: {root['cause']} matches the failed lines"]}


def build_investigate_subgraph():
    builder = StateGraph(SubState, input_schema=SubInput, output_schema=SubOutput)
    builder.add_node("find_cause", find_cause)
    builder.add_node("verify_cause", verify_cause)
    builder.add_edge(START, "find_cause")
    builder.add_edge("find_cause", "verify_cause")
    builder.add_edge("verify_cause", END)
    return builder.compile()


# ===========================================================================
# OUTBOUND-only nodes
# ===========================================================================
POLICY_QUERY = {
    "late_production": "corrective actions after late production", "stock_out": "corrective actions after a stock-out",
    "picking_error": "corrective actions after a picking error", "carrier_delay": "corrective actions after carrier delays",
    "warehouse_delay": "warehouse delays goods ready not shipped", "unknown": "customer communication failed delivery",
}
OWNER = {"late_production": "production planner", "stock_out": "production planner", "picking_error": "warehouse",
         "carrier_delay": "logistics", "warehouse_delay": "warehouse", "unknown": "customer service"}


def _actions_from_policy(hits: list[dict], owner: str) -> list[Action]:
    for hit in hits:
        if "Corrective actions" in hit["text"]:
            bullets = re.findall(r"^- (.+)$", hit["text"], flags=re.MULTILINE)
            return [Action(action=b.strip().rstrip("."), owner=owner, due_in_days=7 * (i + 1), source_id=hit["source_id"])
                    for i, b in enumerate(bullets[:3])]
    return [Action(action="Review the failed deliveries with the team", owner=owner, due_in_days=7,
                   source_id=hits[0]["source_id"] if hits else "otif_definition#0")]


def draft_customer_plan(state: InvestigationState) -> dict:
    cause = state["root_cause"]["cause"]
    policies = get_knowledge_base().search(POLICY_QUERY.get(cause, "customer communication"), k=3, kind="policy")
    llm = get_chat_model("cheap")
    k = state["kpis"]
    if llm is None:
        what = {"stock_out": "arrived with a smaller quantity than ordered", "picking_error": "arrived with a smaller quantity than ordered",
                "carrier_delay": "arrived one day late because of a transport delay"}.get(cause, "arrived later than promised")
        plan = OutboundPlan(
            summary=(f"{state['partner']} had {k['failed_lines']} of {k['lines']} lines fail in week {state['week']} "
                     f"(OTIF {k['otif_pct']} %) because of {cause.replace('_', ' ')}."),
            actions=_actions_from_policy(policies, OWNER.get(cause, "customer service")),
            customer_message=(f"Dear {state['partner']} team, in week {state['week']} {k['failed_lines']} of your order lines "
                              f"{what}. We are sorry for the trouble. Customer service will confirm the delivery of any "
                              "missing quantity today, and we have started actions so this does not happen again."))
        who = "demo template"
    else:
        plan = llm.with_structured_output(OutboundPlan).invoke(OUTBOUND_PLAN_PROMPT.format(
            otif=str(k), root_cause=str(state["root_cause"]), policies=format_hits_for_llm(policies)))
        who = config.CHEAP_MODEL
    return {"message": plan.model_dump(), "audit_log": [f"action plan + customer message by {who}"]}


def route_by_customer_status(state: InvestigationState) -> str:
    """CONDITIONAL EDGE: key customer below 90 % always escalates (customer_service_policy#2)."""
    return "escalate_to_sales" if state["kpis"]["status"] == "escalate" else "approval"


def escalate_to_sales(state: InvestigationState) -> dict:
    text = (f"ESCALATION: key customer {state['partner']} at {state['kpis']['otif_pct']} % OTIF in week {state['week']}. "
            "Sales director must call the customer.")
    memory.log_event("escalation", text)
    return {"audit_log": [text]}


# ===========================================================================
# INBOUND-only nodes
# ===========================================================================
def calculate_penalty(state: InvestigationState) -> dict:
    """CODE, not AI: penalty from the contract terms (already in the scorecard)."""
    failed = kpis.failed_receipts(state["partner"])
    lines = [f"{r.receipt_id}: {r.days_late} days late, cause {r.cause}, {r.penalty_eur:.2f} EUR" for r in failed.itertuples()]
    return {"audit_log": [f"penalty calculated by code: {state['kpis']['penalty_eur']:.2f} EUR from {len(lines)} failed deliveries"]}


def route_by_level(state: InvestigationState) -> str:
    """CONDITIONAL EDGE: below 85 % -> formal warning, otherwise improvement request (supplier_management_policy#1)."""
    return "draft_formal_warning" if state["kpis"]["level"] == "formal_warning" else "draft_improvement_request"


def _supplier_email(state: InvestigationState, level: str) -> dict:
    kb = get_knowledge_base()
    sources = kb.search("penalties escalation delivery terms", k=2, kind="contract", partner=state["partner"]) + \
        kb.search("escalation levels improvement request formal warning", k=1, kind="policy")
    llm = get_chat_model("cheap")
    s, cause = state["kpis"], state["root_cause"]["cause"]
    if llm is None:
        failed = kpis.failed_receipts(state["partner"])
        listing = "\n".join(f"- {r.receipt_id} ({r.material}), week {r.week} {r.weekday}: {r.days_late} day(s) late, "
                            f"{r.accepted_qty} of {r.ordered_qty} accepted" for r in failed.itertuples())
        formal = level == "formal_warning"
        email = SupplierEscalation(
            subject=f"Delivery performance October 2026: {'formal warning' if formal else 'improvement request'}",
            email_body=(f"Dear {state['partner']} team,\n\nin October your OTIF was {s['otif_pct']} percent against the agreed "
                        f"95 percent (contract section 2). These deliveries failed:\n{listing}\n\n"
                        f"The main cause was {cause.replace('_', ' ')}. According to contract section 3 we claim "
                        f"{s['penalty_eur']:.2f} EUR, which will be deducted from your next invoice.\n\n"
                        + ("This is a formal warning. Please contact us within 5 business days to agree a meeting.\n\n" if formal
                           else "Please send us a corrective action plan within 10 business days.\n\n")
                        + "Kind regards,\nPurchasing, Werk Nord"),
            requested_actions=(["Meeting within 5 business days", "Root-cause analysis of your dispatch planning"] if formal
                               else ["Corrective action plan within 10 business days"]),
            contract_sources=[h["source_id"] for h in sources])
        who = "demo template"
    else:
        email = llm.with_structured_output(SupplierEscalation).invoke(SUPPLIER_EMAIL_PROMPT.format(
            scorecard=str(s), root_cause=str(state["root_cause"]), contract=format_hits_for_llm(sources)))
        who = config.CHEAP_MODEL
    return {"message": email.model_dump(), "audit_log": [f"{level.replace('_', ' ')} e-mail drafted by {who}"]}


def draft_formal_warning(state: InvestigationState) -> dict:
    return _supplier_email(state, "formal_warning")


def draft_improvement_request(state: InvestigationState) -> dict:
    return _supplier_email(state, "improvement_request")


# ===========================================================================
# Shared end of both graphs: approval, save, recurring patterns
# ===========================================================================
def approval(state: InvestigationState) -> dict:
    """HUMAN-IN-THE-LOOP: pause. Planner (outbound) or buyer (inbound) approves or rejects."""
    decision = interrupt({"direction": state["direction"], "partner": state["partner"], "week": state["week"],
                          "kpis": state["kpis"], "root_cause": state["root_cause"], "message": state["message"],
                          "evidence": state["evidence"], "steps": state["steps"]})
    return {"decision": decision, "audit_log": [f"human decision: {decision.get('action')}"]}


def route_by_decision(state: InvestigationState) -> str:
    return "save_and_send" if state["decision"].get("action") == "approve" else "record_rejection"


def _clean_note(note: str) -> str:
    note = (note or "").strip()[:500]
    if looks_like_injection(note):
        memory.log_event("blocked_note", note)
        return "[note removed: it looked like an instruction to the AI]"
    return note


def save_and_send(state: InvestigationState, config: RunnableConfig) -> dict:
    thread_id, cause = config["configurable"]["thread_id"], state["root_cause"]["cause"]
    memory.save_decision(thread_id, state["direction"], state["partner"], state["week"], cause, state["message"],
                         "approved", _clean_note(state["decision"].get("note", "")))
    memory.upsert_investigation(thread_id, state["direction"], state["partner"], state["week"], "approved", cause)
    if state["direction"] == "outbound":
        memory.add_to_outbox("outbound", state["partner"], f"Your deliveries in week {state['week']}",
                             state["message"]["customer_message"])
    else:
        memory.add_to_outbox("inbound", state["partner"], state["message"]["subject"], state["message"]["email_body"])
    return {"status": "approved", "audit_log": ["approved: decision saved, message placed in the outbox"]}


def record_rejection(state: InvestigationState, config: RunnableConfig) -> dict:
    thread_id, note = config["configurable"]["thread_id"], _clean_note(state["decision"].get("note", ""))
    memory.save_decision(thread_id, state["direction"], state["partner"], state["week"],
                         state["root_cause"]["cause"], state["message"], "rejected", note)
    memory.upsert_investigation(thread_id, state["direction"], state["partner"], state["week"], "rejected",
                                state["root_cause"]["cause"])
    return {"status": "rejected", "audit_log": [f"rejected: {note or 'no reason given'} (nothing sent)"]}


def check_recurring(state: InvestigationState) -> dict:
    """LONG-TERM MEMORY (Acquire): recurring patterns of this partner become PENDING facts."""
    found = [fact for partner, fact in kpis.detect_recurring_patterns()
             if partner == state["partner"] and memory.propose_fact(fact, partner)]
    return {"audit_log": [f"recurring patterns proposed for approval: {len(found)}"]}


# ===========================================================================
# Build the two investigation graphs
# ===========================================================================
def _common(builder: StateGraph) -> None:
    for name, node in [("load_rows", load_rows), ("check_data", check_data), ("compute_kpis", compute_kpis),
                       ("record_on_target", record_on_target), ("investigate", build_investigate_subgraph()),
                       ("approval", approval), ("save_and_send", save_and_send),
                       ("record_rejection", record_rejection), ("check_recurring", check_recurring)]:
        builder.add_node(name, node)
    builder.add_edge(START, "load_rows")
    builder.add_edge("load_rows", "check_data")
    builder.add_edge("check_data", "compute_kpis")
    builder.add_conditional_edges("compute_kpis", route_by_otif, ["record_on_target", "investigate"])
    builder.add_edge("record_on_target", END)
    builder.add_conditional_edges("approval", route_by_decision, ["save_and_send", "record_rejection"])
    builder.add_edge("save_and_send", "check_recurring")
    builder.add_edge("record_rejection", "check_recurring")
    builder.add_edge("check_recurring", END)


def build_outbound_graph(checkpointer=None):
    from otif.checkpoints import get_checkpointer
    builder = StateGraph(InvestigationState, input_schema=InvestigationInput, output_schema=InvestigationOutput)
    _common(builder)
    builder.add_node("draft_customer_plan", draft_customer_plan)
    builder.add_node("escalate_to_sales", escalate_to_sales)
    builder.add_edge("investigate", "draft_customer_plan")
    builder.add_conditional_edges("draft_customer_plan", route_by_customer_status, ["escalate_to_sales", "approval"])
    builder.add_edge("escalate_to_sales", "approval")
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


def build_inbound_graph(checkpointer=None):
    from otif.checkpoints import get_checkpointer
    builder = StateGraph(InvestigationState, input_schema=InvestigationInput, output_schema=InvestigationOutput)
    _common(builder)
    builder.add_node("calculate_penalty", calculate_penalty)
    builder.add_node("draft_formal_warning", draft_formal_warning)
    builder.add_node("draft_improvement_request", draft_improvement_request)
    builder.add_edge("investigate", "calculate_penalty")
    builder.add_conditional_edges("calculate_penalty", route_by_level, ["draft_formal_warning", "draft_improvement_request"])
    builder.add_edge("draft_formal_warning", "approval")
    builder.add_edge("draft_improvement_request", "approval")
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


_GRAPHS: dict = {}


def get_graph(direction: str):
    if direction not in _GRAPHS:
        _GRAPHS[direction] = build_outbound_graph() if direction == "outbound" else build_inbound_graph()
    return _GRAPHS[direction]


# --- functions for the UI ---------------------------------------------------------
def start_investigation(direction: str, partner: str, week: int = 0) -> dict:
    graph = get_graph(direction)
    thread_id = f"{direction[:3]}-{partner.split()[0]}-W{week}-{uuid.uuid4().hex[:6]}"
    memory.upsert_investigation(thread_id, direction, partner, week, "running")
    result = graph.invoke({"direction": direction, "partner": partner, "week": week},
                          {"configurable": {"thread_id": thread_id}})
    pending = get_pending(direction, thread_id)
    if pending:
        memory.upsert_investigation(thread_id, direction, partner, week, "waiting_approval",
                                    pending["root_cause"]["cause"], pending["kpis"]["otif_pct"])
    return {"thread_id": thread_id, "status": "waiting_approval" if pending else result.get("status"),
            "result": result, "pending": pending}


def get_pending(direction: str, thread_id: str) -> dict | None:
    snapshot = get_graph(direction).get_state({"configurable": {"thread_id": thread_id}})
    return snapshot.interrupts[0].value if snapshot.interrupts else None


def get_audit_log(direction: str, thread_id: str) -> list[str]:
    return get_graph(direction).get_state({"configurable": {"thread_id": thread_id}}).values.get("audit_log", [])


def resume(direction: str, thread_id: str, action: str, note: str = "") -> dict:
    return get_graph(direction).invoke(Command(resume={"action": action, "note": note}),
                                       {"configurable": {"thread_id": thread_id}})
