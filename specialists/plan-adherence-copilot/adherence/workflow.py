"""
workflow.py
===========
The LangGraph part (Sprint 3 Part 3 + Part 4).

    "The LLM decides where JUDGEMENT is needed. LangGraph ENFORCES where RULES decide."

KPI thresholds are business rules, so they are CONDITIONAL EDGES in Python.
Finding the root cause needs judgement, so a ReAct AGENT does it inside one node.
And because we do not blindly trust the agent, a CODE node verifies its answer.

GRAPH 1: WEEKLY REVIEW (parallel fan-out)
    START -> plan_review -> line_kpis x 3 (Send, parallel) -> summarize -> END

GRAPH 2: INVESTIGATION (one line, one week)
    START -> load_production -> check_data -> compute_kpis
          -> [route_by_kpi]  on_target  -> record_on_target -> END
                              miss       -> investigate (SUBGRAPH: find_root_cause -> verify_root_cause)
                                            -> draft_action_plan
                                            -> [route_by_severity] major_miss -> escalate -> human_approval
                                                                   miss       ->             human_approval
                                            -> [route_by_decision] approve -> save_plan        -> check_recurring -> END
                                                                   reject  -> record_rejection -> check_recurring -> END
"""

import operator
import re
import uuid
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from adherence import config, kpis, memory
from adherence.knowledge_base import format_hits_for_llm, get_knowledge_base
from adherence.llm import get_chat_model
from adherence.prompts import ACTION_PLAN_PROMPT
from adherence.schemas import ActionPlan, CorrectiveAction, RootCause
from adherence.security import looks_like_injection

# ===========================================================================
# GRAPH 1: WEEKLY REVIEW
# ===========================================================================


class ReviewState(TypedDict):
    week: int
    # Reducer: the 3 parallel results are ADDED together instead of overwriting.
    line_results: Annotated[list[dict], operator.add]
    summary: dict


def plan_review(state: ReviewState) -> dict:
    return {}


def fan_out_lines(state: ReviewState) -> list[Send]:
    """One Send per line = the lines are checked in parallel."""
    return [Send("line_kpis", {"line": line, "week": state["week"]}) for line in kpis.lines()]


def line_kpis(task: dict) -> dict:
    return {"line_results": [kpis.line_week_kpis(task["line"], task["week"])]}


def summarize_review(state: ReviewState) -> dict:
    results = sorted(state["line_results"], key=lambda r: r["line"])
    return {"line_results": [], "summary": {
        "plant": kpis.plant_week_totals(state["week"]),
        "to_investigate": [r["line"] for r in results if r["status"] != "on_target"],
    }}


def build_review_graph():
    builder = StateGraph(ReviewState)
    builder.add_node("plan_review", plan_review)
    builder.add_node("line_kpis", line_kpis)
    builder.add_node("summarize", summarize_review)
    builder.add_edge(START, "plan_review")
    builder.add_conditional_edges("plan_review", fan_out_lines, ["line_kpis"])
    builder.add_edge("line_kpis", "summarize")
    builder.add_edge("summarize", END)
    return builder.compile()


REVIEW_GRAPH = build_review_graph()


def run_weekly_review(week: int) -> dict:
    result = REVIEW_GRAPH.invoke({"week": week, "line_results": []})
    result["line_results"] = sorted(result["line_results"], key=lambda r: r["line"])
    return result


# ===========================================================================
# GRAPH 2: INVESTIGATION
# ===========================================================================


class InvestigationInput(TypedDict):
    line: str
    week: int


class InvestigationOutput(TypedDict):
    line: str
    week: int
    kpis: dict
    status: str
    root_cause: dict
    action_plan: dict
    audit_log: list[str]


class InvestigationState(TypedDict):
    line: str
    week: int
    kpis: dict
    root_cause: dict
    rule_based_cause: str
    loss_buckets: dict
    evidence: list[dict]
    investigation_steps: list[dict]
    action_plan: dict
    decision: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


class PrivateProduction(TypedDict):
    """PRIVATE: raw rows used by check_data only, never returned, never sent to the LLM."""

    raw_rows: list[dict]


# --- before the decision ------------------------------------------------------
def load_production(state: InvestigationState) -> PrivateProduction:
    rows = kpis.table("production")
    rows = rows[(rows["line"] == state["line"]) & (rows["week"] == state["week"])]
    return {"raw_rows": rows.to_dict("records")}


def check_data(state: PrivateProduction) -> dict:
    """Bad data -> bad conclusions. Check every working day is present and quantities are valid."""
    days = {row["weekday"] for row in state["raw_rows"]}
    negative = sum(1 for row in state["raw_rows"] if row["produced_qty"] < 0 or row["planned_qty"] < 0)
    return {"audit_log": [f"data check: {len(state['raw_rows'])} rows, {len(days)} of 5 days present, {negative} invalid values"]}


def compute_kpis(state: InvestigationState) -> dict:
    k = kpis.line_week_kpis(state["line"], state["week"])
    return {"kpis": k, "audit_log": [
        f"KPIs: planned {k['planned']}, produced {k['produced']}, volume {k['volume_pct']} %, "
        f"schedule {k['schedule_pct']} %, status {k['status']}"]}


def route_by_kpi(state: InvestigationState) -> str:
    """CONDITIONAL EDGE: the 95 % rule decides, not the LLM."""
    return "record_on_target" if state["kpis"]["status"] == "on_target" else "investigate"


def record_on_target(state: InvestigationState, config: RunnableConfig) -> dict:
    memory.upsert_investigation(config["configurable"]["thread_id"], state["line"], state["week"], "on_target",
                                volume_pct=state["kpis"]["volume_pct"], schedule_pct=state["kpis"]["schedule_pct"])
    return {"status": "on_target", "audit_log": ["both KPIs at or above 95 %: no investigation needed"]}


# --- SUBGRAPH: investigate = find_root_cause -> verify_root_cause --------------
# Own input/output schemas, so the parent's audit_log is not added twice (reducer trap).

class SubInput(TypedDict):
    line: str
    week: int
    kpis: dict


class SubOutput(TypedDict):
    root_cause: dict
    rule_based_cause: str
    loss_buckets: dict
    evidence: list[dict]
    investigation_steps: list[dict]
    audit_log: list[str]


class SubState(TypedDict):
    line: str
    week: int
    kpis: dict
    root_cause: dict
    rule_based_cause: str
    loss_buckets: dict
    evidence: list[dict]
    investigation_steps: list[dict]
    audit_log: Annotated[list[str], operator.add]


EVIDENCE_QUERY = {
    "breakdown": "machine stopped broken bearing maintenance",
    "changeover": "changeover format change took longer parts",
    "scrap": "scrap quality blocked parts worn",
    "material_shortage": "material missing supplier empty bin",
    "rush_order": "sales rush order customer instead of planned",
    "unknown": "problem lost production",
}

_INVESTIGATOR = None


def _get_investigator():
    global _INVESTIGATOR
    if _INVESTIGATOR is None:
        from adherence.agents import build_investigator
        _INVESTIGATOR = build_investigator()
    return _INVESTIGATOR


def find_root_cause(state: SubState) -> dict:
    """
    LIVE MODE: the ReAct investigator agent decides which logs to read (judgement).
    DEMO MODE: the rule-based pipeline picks the biggest loss bucket.
    """
    line, week = state["line"], state["week"]
    rule_cause, buckets = kpis.rule_based_root_cause(line, week)
    agent = _get_investigator()

    if agent is None:
        hits = get_knowledge_base().search(EVIDENCE_QUERY[rule_cause], k=2, kind="shift_report", line=line, week=week)
        top = sorted(buckets.items(), key=lambda p: -p[1])
        root = RootCause(
            cause=rule_cause,
            confidence="high" if top[0][1] >= 2 * max(top[1][1], 1) else "medium",
            explanation=(f"[Demo mode, rule-based] The biggest loss in week {week} on {line} was {rule_cause.replace('_', ' ')} "
                         f"with about {buckets[rule_cause]} units. Volume compliance was {state['kpis']['volume_pct']} % "
                         f"and schedule compliance {state['kpis']['schedule_pct']} %."),
            lost_units_estimate=buckets[rule_cause],
            key_facts=[f"{cause.replace('_', ' ')}: {units} units lost" for cause, units in top if units > 0][:4],
            evidence_sources=[h["source_id"] for h in hits],
        )
        steps, who = [{"tool": "rule_based_pipeline", "input": {"line": line, "week": week}}], "demo rules"
    else:
        from adherence.agents import investigate_with_agent
        root, steps = investigate_with_agent(agent, line, week)
        hits = get_knowledge_base().search(EVIDENCE_QUERY[root.cause], k=2, kind="shift_report", line=line, week=week)
        who = f"ReAct agent ({len(steps)} tool calls)"

    return {"root_cause": root.model_dump(), "rule_based_cause": rule_cause, "loss_buckets": buckets,
            "evidence": hits, "investigation_steps": steps,
            "audit_log": [f"root cause by {who}: {root.cause} ({root.confidence} confidence)"]}


def verify_root_cause(state: SubState) -> dict:
    """
    TRUST, BUT VERIFY: code checks the agent's answer against the loss numbers.
    If the agent names a cause that cost (almost) nothing, we lower its confidence
    and tell the human reviewer.
    """
    root = dict(state["root_cause"])
    claimed = root["cause"]
    claimed_units = state["loss_buckets"].get(claimed, 0)
    biggest = max(state["loss_buckets"].values()) if state["loss_buckets"] else 0

    if claimed != "unknown" and claimed_units < 0.5 * biggest:
        root["confidence"] = "low"
        root["key_facts"] = root["key_facts"] + [
            f"Check: the logs show only {claimed_units} units lost to {claimed}, but {biggest} units "
            f"to {state['rule_based_cause']}. Please review."]
        message = f"verification WARNING: agent said {claimed}, the numbers point to {state['rule_based_cause']}"
    else:
        message = f"verification passed: {claimed} matches the loss numbers"
    return {"root_cause": root, "audit_log": [message]}


def build_investigate_subgraph():
    builder = StateGraph(SubState, input_schema=SubInput, output_schema=SubOutput)
    builder.add_node("find_root_cause", find_root_cause)
    builder.add_node("verify_root_cause", verify_root_cause)
    builder.add_edge(START, "find_root_cause")
    builder.add_edge("find_root_cause", "verify_root_cause")
    builder.add_edge("verify_root_cause", END)
    return builder.compile()


# --- after the root cause ------------------------------------------------------
PROCEDURE_QUERY = {
    "breakdown": "corrective actions after a breakdown",
    "changeover": "corrective actions for repeated changeover overruns",
    "scrap": "corrective actions for high scrap",
    "material_shortage": "corrective actions after a material shortage",
    "rush_order": "corrective actions after an unplanned rush order",
    "unknown": "review rules root cause corrective actions",
}
OWNER = {"breakdown": "maintenance", "changeover": "shift leader", "scrap": "quality",
         "material_shortage": "logistics", "rush_order": "production planner", "unknown": "production planner"}


def _demo_action_plan(state: InvestigationState, procedures: list[dict]) -> ActionPlan:
    """Template plan for demo mode: actions are copied from the procedure's 'Corrective actions' list."""
    cause = state["root_cause"]["cause"]
    actions = []
    for hit in procedures:
        if "Corrective actions" in hit["text"]:
            for line in re.findall(r"^- (.+)$", hit["text"], flags=re.MULTILINE):
                actions.append(CorrectiveAction(action=line.strip().rstrip("."), owner=OWNER[cause],
                                                due_in_days=7 * (len(actions) + 1), source_id=hit["source_id"]))
            break
    if not actions:
        actions.append(CorrectiveAction(action="Review the miss with the line team", owner="production planner",
                                        due_in_days=7, source_id=procedures[0]["source_id"] if procedures else "none"))
    k = state["kpis"]
    return ActionPlan(summary=(f"{state['line']} missed its target in week {state['week']} (volume {k['volume_pct']} %, "
                               f"schedule {k['schedule_pct']} %) because of {cause.replace('_', ' ')}."),
                      actions=actions[:4])


def draft_action_plan(state: InvestigationState) -> dict:
    """Classic RAG: fixed query per cause -> procedures -> plan (cheap model, few-shot)."""
    cause = state["root_cause"]["cause"]
    procedures = get_knowledge_base().search(PROCEDURE_QUERY[cause], k=3, kind="procedure")
    llm = get_chat_model("cheap")
    if llm is None:
        plan, who = _demo_action_plan(state, procedures), "demo template"
    else:
        plan = llm.with_structured_output(ActionPlan).invoke(ACTION_PLAN_PROMPT.format(
            kpis=str(state["kpis"]), root_cause=str(state["root_cause"]), procedures=format_hits_for_llm(procedures)))
        who = config.CHEAP_MODEL
        valid = {p["source_id"] for p in procedures}
        plan.actions = [a for a in plan.actions if a.source_id in valid] or plan.actions   # keep cited actions
    return {"action_plan": plan.model_dump(), "audit_log": [f"action plan with {len(plan.actions)} actions by {who}"]}


def route_by_severity(state: InvestigationState) -> str:
    """CONDITIONAL EDGE: below 85 % always escalates (plant rule, kpi_definitions#3)."""
    return "escalate" if state["kpis"]["status"] == "major_miss" else "human_approval"


def escalate(state: InvestigationState) -> dict:
    message = (f"ESCALATION: {state['line']} week {state['week']} is a major miss "
               f"(below {config.MAJOR_MISS_PCT} %). Plant manager informed.")
    memory.log_event("escalation", message)
    return {"audit_log": [message]}


def human_approval(state: InvestigationState) -> dict:
    """HUMAN-IN-THE-LOOP: pause here; the planner approves or rejects the plan."""
    decision = interrupt({
        "question": "Approve this root cause and action plan?",
        "line": state["line"], "week": state["week"], "kpis": state["kpis"],
        "root_cause": state["root_cause"], "action_plan": state["action_plan"],
        "evidence": state["evidence"], "investigation_steps": state["investigation_steps"],
    })
    return {"decision": decision, "audit_log": [f"planner decision: {decision.get('action')}"]}


def route_by_decision(state: InvestigationState) -> str:
    return "save_plan" if state["decision"].get("action") == "approve" else "record_rejection"


def _clean_note(note: str) -> str:
    note = (note or "").strip()[:500]
    if looks_like_injection(note):
        memory.log_event("blocked_note", note)
        return "[note removed: it looked like an instruction to the AI]"
    return note


def save_plan(state: InvestigationState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]
    cause = state["root_cause"]["cause"]
    memory.save_action_plan(thread_id, state["line"], state["week"], cause, state["action_plan"], "approved",
                            _clean_note(state["decision"].get("note", "")))
    memory.upsert_investigation(thread_id, state["line"], state["week"], "approved", cause)
    return {"status": "approved", "audit_log": ["action plan approved and saved"]}


def record_rejection(state: InvestigationState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]
    note = _clean_note(state["decision"].get("note", ""))
    memory.save_action_plan(thread_id, state["line"], state["week"], state["root_cause"]["cause"],
                            state["action_plan"], "rejected", note)
    memory.upsert_investigation(thread_id, state["line"], state["week"], "rejected", state["root_cause"]["cause"])
    return {"status": "rejected", "audit_log": [f"action plan rejected: {note or 'no reason given'}"]}


def check_recurring(state: InvestigationState) -> dict:
    """LONG-TERM MEMORY (Acquire): propose recurring patterns as PENDING facts for a human to approve."""
    proposed = [p for p in kpis.detect_recurring_patterns(state["line"]) if memory.propose_fact(p, state["line"])]
    return {"audit_log": [f"recurring patterns proposed for approval: {len(proposed)}"]}


def build_investigation_graph(checkpointer=None):
    from adherence.checkpoints import get_checkpointer

    builder = StateGraph(InvestigationState, input_schema=InvestigationInput, output_schema=InvestigationOutput)
    for name, node in [("load_production", load_production), ("check_data", check_data), ("compute_kpis", compute_kpis),
                       ("record_on_target", record_on_target), ("investigate", build_investigate_subgraph()),
                       ("draft_action_plan", draft_action_plan), ("escalate", escalate),
                       ("human_approval", human_approval), ("save_plan", save_plan),
                       ("record_rejection", record_rejection), ("check_recurring", check_recurring)]:
        builder.add_node(name, node)

    builder.add_edge(START, "load_production")
    builder.add_edge("load_production", "check_data")
    builder.add_edge("check_data", "compute_kpis")
    builder.add_conditional_edges("compute_kpis", route_by_kpi, ["record_on_target", "investigate"])
    builder.add_edge("record_on_target", END)
    builder.add_edge("investigate", "draft_action_plan")
    builder.add_conditional_edges("draft_action_plan", route_by_severity, ["escalate", "human_approval"])
    builder.add_edge("escalate", "human_approval")
    builder.add_conditional_edges("human_approval", route_by_decision, ["save_plan", "record_rejection"])
    builder.add_edge("save_plan", "check_recurring")
    builder.add_edge("record_rejection", "check_recurring")
    builder.add_edge("check_recurring", END)
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


_GRAPH = None


def get_investigation_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_investigation_graph()
    return _GRAPH


# --- simple functions for the UI ------------------------------------------------
def start_investigation(line: str, week: int, graph=None) -> dict:
    graph = graph or get_investigation_graph()
    thread_id = f"inv-{line}-W{week}-{uuid.uuid4().hex[:6]}"
    memory.upsert_investigation(thread_id, line, week, "running")
    result = graph.invoke({"line": line, "week": week}, {"configurable": {"thread_id": thread_id}})
    pending = get_pending_approval(thread_id, graph)
    if pending:
        memory.upsert_investigation(thread_id, line, week, "waiting_approval", pending["root_cause"]["cause"],
                                    pending["kpis"]["volume_pct"], pending["kpis"]["schedule_pct"])
    return {"thread_id": thread_id, "status": "waiting_approval" if pending else result.get("status"),
            "result": result, "pending": pending}


def get_pending_approval(thread_id: str, graph=None) -> dict | None:
    graph = graph or get_investigation_graph()
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    return snapshot.interrupts[0].value if snapshot.interrupts else None


def get_audit_log(thread_id: str, graph=None) -> list[str]:
    graph = graph or get_investigation_graph()
    return graph.get_state({"configurable": {"thread_id": thread_id}}).values.get("audit_log", [])


def resume_investigation(thread_id: str, action: str, note: str = "", graph=None) -> dict:
    graph = graph or get_investigation_graph()
    return graph.invoke(Command(resume={"action": action, "note": note}), {"configurable": {"thread_id": thread_id}})
