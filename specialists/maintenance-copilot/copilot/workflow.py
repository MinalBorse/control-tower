"""
workflow.py
===========
The LangGraph part. Course link: Sprint 3 Part 3 (LangGraph) and Part 4 (HITL).

Main idea of this project:
    "The LLM decides where JUDGEMENT is needed. LangGraph ENFORCES where RULES decide."

Safety rules must NEVER depend on the mood of an LLM. For example
"a critical machine always raises a safety alert" is a fixed rule, so it is a
CONDITIONAL EDGE written in Python. The LLM is only used inside nodes where
judgement helps (diagnosis, writing the work order).

This file contains TWO graphs:

1) FLEET SCAN graph (parallel "fan-out")
       START -> plan_scan -> scan_machine x 8 (in parallel) -> summarize -> END
   - `Send` starts one scan_machine node PER machine.
   - The `findings` list uses the reducer `operator.add`, so the 8 parallel
     results are ADDED together. Without a reducer they would overwrite each
     other (the course: "the default overwrite breaks lists and parallel branches").

2) INVESTIGATION graph (one machine, with a human in the loop)
       START -> load_data -> check_data_quality -> analyze
             -> [conditional edge on severity]
                   normal           -> no_action -> END
                   warning/critical -> diagnose (SUBGRAPH) -> draft_work_order
                                       -> [conditional edge on severity]
                                             critical -> safety_alert -> human_approval
                                             warning  ->                 human_approval
                                       -> [conditional edge on decision]
                                             approve -> save_work_order -> END
                                             reject  -> record_rejection -> END

   - `diagnose` is a SUBGRAPH: retrieve_manual -> load_history -> reason
   - `human_approval` uses `interrupt()`: the graph PAUSES and is saved by the
     checkpointer. Later the UI resumes it with `Command(resume=...)`.
   - PRIVATE state: `raw_rows` is used inside the graph but never returned
     to the caller (OUTPUT schema) and never sent to the LLM.
"""

import operator
import re
import time
import uuid
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from copilot import config, memory
from copilot.analysis import analyze_machine, list_machines
from copilot.checkpoints import get_checkpointer
from copilot.knowledge_base import format_hits_for_llm, get_knowledge_base
from copilot.llm import get_chat_model
from copilot.prompts import DEFAULT_DIAGNOSIS_VARIANT, DIAGNOSIS_VARIANTS, WORK_ORDER_PROMPT
from copilot.schemas import Diagnosis, SensorFinding, WorkOrder
from copilot.security import looks_like_injection
from copilot.tools import get_sensors

# ===========================================================================
# GRAPH 1: FLEET SCAN (parallel fan-out with a reducer)
# ===========================================================================


class FleetState(TypedDict):
    day: int
    machine_ids: list[str]
    # Annotated[list, operator.add] = "when two nodes write here, ADD the lists".
    findings: Annotated[list[dict], operator.add]
    summary: dict


class ScanTask(TypedDict):
    """The small piece of state each parallel scan_machine node receives."""

    machine_id: str
    day: int


def plan_scan(state: FleetState) -> dict:
    """Decide which machines to scan (all of them, if none were given)."""
    machine_ids = state.get("machine_ids") or list_machines(get_sensors())
    return {"machine_ids": machine_ids}


def fan_out_to_machines(state: FleetState) -> list[Send]:
    """Conditional edge that returns MANY `Send`s = start one node per machine."""
    return [Send("scan_machine", {"machine_id": m, "day": state["day"]}) for m in state["machine_ids"]]


def scan_machine(task: ScanTask) -> dict:
    """Analyse ONE machine (code only). Runs in parallel with the others."""
    finding = analyze_machine(get_sensors(), task["machine_id"], up_to_day=task["day"])
    return {"findings": [finding.model_dump()]}   # a LIST, so operator.add can join them


def summarize_fleet(state: FleetState) -> dict:
    """Count how many machines are normal / warning / critical."""
    counts = {"normal": 0, "warning": 0, "critical": 0}
    for finding in state["findings"]:
        counts[finding["severity"]] += 1
    return {"summary": counts}


def build_fleet_scan_graph():
    builder = StateGraph(FleetState)
    builder.add_node("plan_scan", plan_scan)
    builder.add_node("scan_machine", scan_machine)
    builder.add_node("summarize", summarize_fleet)

    builder.add_edge(START, "plan_scan")
    builder.add_conditional_edges("plan_scan", fan_out_to_machines, ["scan_machine"])
    builder.add_edge("scan_machine", "summarize")
    builder.add_edge("summarize", END)
    return builder.compile()


FLEET_SCAN_GRAPH = build_fleet_scan_graph()


def run_fleet_scan(day: int) -> dict:
    """Scan every machine for the given replay day. Findings are sorted M-01..M-08."""
    result = FLEET_SCAN_GRAPH.invoke({"day": day, "machine_ids": [], "findings": []})
    result["findings"] = sorted(result["findings"], key=lambda f: f["machine_id"])
    return result


def run_fleet_scan_sequential(day: int) -> list[dict]:
    """The SAME work with a plain for-loop. Used to compare 'parallel vs single'."""
    return [analyze_machine(get_sensors(), m, up_to_day=day).model_dump() for m in list_machines(get_sensors())]


# ===========================================================================
# GRAPH 2: INVESTIGATION (conditional edges, subgraph, private state, interrupt)
# ===========================================================================


class InvestigationInput(TypedDict):
    """What the caller must give us. (INPUT schema)"""

    machine_id: str
    day: int


class InvestigationOutput(TypedDict):
    """What the caller gets back. Internal details stay hidden. (OUTPUT schema)"""

    machine_id: str
    day: int
    severity: str
    status: str
    diagnosis: dict
    work_order: dict
    audit_log: list[str]


class InvestigationState(TypedDict):
    """The full shared state used inside the graph."""

    machine_id: str
    day: int
    prompt_variant: str
    finding: dict
    severity: str
    manual_hits: list[dict]
    history: dict
    diagnosis: dict
    work_order: dict
    decision: dict
    status: str
    # Every node adds one line. operator.add keeps all lines (a reducer again).
    audit_log: Annotated[list[str], operator.add]


class PrivateRawData(TypedDict):
    """
    PRIVATE state: only `load_data` writes it and only `check_data_quality` reads it.
    It is NOT in InvestigationState or InvestigationOutput, so it never leaks out.
    """

    raw_rows: list[dict]
    machine_id: str


# ---------------------------------------------------------------------------
# Nodes before the first decision
# ---------------------------------------------------------------------------


def load_data(state: InvestigationState) -> PrivateRawData:
    """Load the raw sensor rows of this machine (private data)."""
    sensors = get_sensors()
    rows = sensors[(sensors["machine_id"] == state["machine_id"]) & (sensors["day"] <= state["day"])]
    return {"raw_rows": rows.to_dict("records"), "machine_id": state["machine_id"]}


def check_data_quality(state: PrivateRawData) -> dict:
    """
    Reads the PRIVATE raw rows and checks that no hours are missing.
    Real factories often have gaps (network problems). Bad data -> bad diagnosis.
    """
    hours = [row["hour"] for row in state["raw_rows"]]
    expected = (max(hours) + 1) if hours else 0
    missing = expected - len(set(hours))
    message = f"data quality: {len(hours)} hourly rows, {missing} missing"
    return {"audit_log": [message]}


def analyze(state: InvestigationState) -> dict:
    """Code-only analysis (z-scores, trends, severity). No LLM involved."""
    finding = analyze_machine(get_sensors(), state["machine_id"], up_to_day=state["day"])
    return {
        "finding": finding.model_dump(),
        "severity": finding.severity,
        "audit_log": [f"analysis: severity={finding.severity}, main sensor={finding.main_sensor}, max |z|={finding.max_abs_z}"],
    }


def route_by_severity(state: InvestigationState) -> str:
    """CONDITIONAL EDGE (a fixed rule, written in code): healthy machines stop here."""
    return "no_action" if state["severity"] == "normal" else "diagnose"


def no_action(state: InvestigationState) -> dict:
    return {"status": "no_action", "audit_log": ["no action needed: all sensors in normal range"]}


# ---------------------------------------------------------------------------
# SUBGRAPH: diagnose = retrieve_manual -> load_history -> reason
# ---------------------------------------------------------------------------
# The subgraph has its OWN input and output schemas. Why?
# The parent's `audit_log` uses the operator.add reducer. If the subgraph
# received the parent's full log and returned it, the parent would ADD it
# again, and every line would appear twice. So the subgraph starts with an
# EMPTY log and only returns its own new lines.

MANUAL_FOR_TYPE = {"pump": "pump_manual", "compressor": "compressor_manual", "cnc_spindle": "cnc_spindle_manual"}


class DiagnosisInput(TypedDict):
    machine_id: str
    finding: dict
    prompt_variant: str


class DiagnosisOutput(TypedDict):
    manual_hits: list[dict]
    history: dict
    diagnosis: dict
    audit_log: list[str]


class DiagnosisState(TypedDict):
    machine_id: str
    finding: dict
    prompt_variant: str
    manual_hits: list[dict]
    history: dict
    diagnosis: dict
    audit_log: Annotated[list[str], operator.add]



def retrieve_manual(state: DiagnosisState) -> dict:
    """
    Classic RAG step with a FIXED query built from the finding.
    (This is a PIPELINE step: it always runs, exactly once. Compare with the chat
    assistant, where the agent decides itself when and what to search = agentic RAG.)

    METADATA FILTER (Sprint 2, "context precision"): a pump problem should only use
    the pump manual, so we drop chunks from other machines' manuals.
    """
    f = state["finding"]
    query = f"{f['error_code']} {f['machine_type']} {f['main_sensor'].split('_')[0]} {f['suspected_fault'].replace('_', ' ')}"
    kb = get_knowledge_base()
    wanted_manual = MANUAL_FOR_TYPE.get(f["machine_type"], "")

    candidates = kb.search(query, k=config.TOP_K * 3, mode="hybrid")
    hits = [h for h in candidates if h["source_id"].startswith(wanted_manual)][: config.TOP_K]

    # Always add the lockout/tagout rule, because every repair needs it.
    hits += kb.search("lockout tagout before repair", k=1, mode="keyword")
    return {"manual_hits": hits, "audit_log": [f"retrieved manual: {[h['source_id'] for h in hits]} (query: {query})"]}


def load_history(state: DiagnosisState) -> dict:
    """Connect LONG-TERM memory: past repairs + facts a human approved earlier."""
    history = {
        "repairs": memory.get_repair_history(state["machine_id"]),
        "facts": [f["fact"] for f in memory.get_facts(state["machine_id"])],
    }
    return {"history": history, "audit_log": [f"history: {len(history['repairs'])} repairs, {len(history['facts'])} facts"]}


def _format_finding(finding: dict) -> str:
    lines = [
        f"machine: {finding['machine_id']} ({finding['machine_type']}), day {finding['day']}",
        f"severity: {finding['severity']}, error code: {finding['error_code']}, "
        f"rule-based guess: {finding['suspected_fault']}",
        "evidence:",
    ]
    lines += [f"- {e}" for e in finding["evidence"]]
    return "\n".join(lines)


def _format_history(history: dict) -> str:
    lines = [f"- {r['repair_date']}: {r['fault']}, {r['action']}" for r in history.get("repairs", [])]
    lines += [f"- remembered fact: {fact}" for fact in history.get("facts", [])]
    return "\n".join(lines) or "No earlier repairs."


def _manual_text_in_order(hits: list[dict]) -> str:
    """Join the machine manual chunks in their original order (#0, #1, ...)."""
    machine_hits = [h for h in hits if not h["source_id"].startswith("safety_rules")]
    ordered = sorted(machine_hits, key=lambda h: int(h["source_id"].split("#")[1]))
    return "\n".join(h["text"] for h in ordered)


def _checks_from_manual(hits: list[dict]) -> list[str]:
    """Pull the numbered 'Recommended checks' lines (1. ..., 2. ...) out of the manual text."""
    text = _manual_text_in_order(hits)
    if "Recommended checks" not in text:
        return ["Inspect the machine and compare readings with the normal ranges in the manual."]
    after = text.split("Recommended checks", 1)[1]
    checks = []
    for line in re.findall(r"^\d\.\s+(.+)$", after, flags=re.MULTILINE):
        line = line.strip()
        if line not in checks:             # chunk overlap can repeat a line
            checks.append(line)
    return checks[:4] or ["Inspect the machine and compare readings with the normal ranges in the manual."]


def _demo_diagnosis(state: DiagnosisState) -> Diagnosis:
    """Rule-based fallback when there is no API key (demo mode). Still grounded in the manual."""
    f = state["finding"]
    hits = state["manual_hits"]
    return Diagnosis(
        likely_cause=f["suspected_fault"] if f["suspected_fault"] != "none" else "unknown",
        confidence="high" if f["severity"] == "critical" else "medium",
        reasoning=(
            f"[Demo mode, rule-based] The main unusual sensor is {f['main_sensor']} "
            f"(max |z| = {f['max_abs_z']}), which matches error code {f['error_code']}. "
            f"The slow change over several days fits {f['suspected_fault'].replace('_', ' ')}."
        ),
        manual_sources=[h["source_id"] for h in hits[:2]],
        recommended_checks=_checks_from_manual(hits),
    )


def reason(state: DiagnosisState) -> dict:
    """
    The JUDGEMENT step: the strong LLM reads finding + manual + history and
    returns a structured Diagnosis (Pydantic schema, Sprint 1 structured output).
    """
    llm = get_chat_model("strong")
    if llm is None:
        diagnosis = _demo_diagnosis(state)
        used = "demo rules"
    else:
        variant = state.get("prompt_variant") or DEFAULT_DIAGNOSIS_VARIANT
        prompt = DIAGNOSIS_VARIANTS[variant].format(
            finding=_format_finding(state["finding"]),
            manual=format_hits_for_llm(state["manual_hits"]),
            history=_format_history(state["history"]),
        )
        diagnosis = llm.with_structured_output(Diagnosis).invoke(prompt)
        used = f"{config.STRONG_MODEL} ({variant})"
    return {
        "diagnosis": diagnosis.model_dump(),
        "audit_log": [f"diagnosis by {used}: {diagnosis.likely_cause}, confidence {diagnosis.confidence}"],
    }


def build_diagnosis_subgraph():
    """A graph inside a graph. It talks to the parent through the shared keys in its schemas."""
    builder = StateGraph(DiagnosisState, input_schema=DiagnosisInput, output_schema=DiagnosisOutput)
    builder.add_node("retrieve_manual", retrieve_manual)
    builder.add_node("load_history", load_history)
    builder.add_node("reason", reason)
    builder.add_edge(START, "retrieve_manual")
    builder.add_edge("retrieve_manual", "load_history")
    builder.add_edge("load_history", "reason")
    builder.add_edge("reason", END)
    return builder.compile()


# ---------------------------------------------------------------------------
# Nodes after the diagnosis
# ---------------------------------------------------------------------------


def _demo_work_order(state: InvestigationState) -> WorkOrder:
    """Template fallback for demo mode. Part numbers and hours come from the manual text."""
    f = state["finding"]
    d = state["diagnosis"]
    manual_text = _manual_text_in_order(state["manual_hits"])

    repair = re.search(r"\*\*Repair:\*\*\s*(.+)", manual_text)
    hours = re.search(r"Typical repair time:\s*([\d.]+)\s*hours", manual_text)
    repair_line = repair.group(1).strip() if repair else "repair according to the manual."
    repair_line = repair_line[0].upper() + repair_line[1:]      # "replace ..." -> "Replace ..."
    parts = re.findall(r"\b[A-Z]{2,3}-[0-9A-Z]+(?:-[A-Z]+)?\b", repair_line)

    safety = ["Lockout/tagout before opening the machine (safety_rules#1)."]
    if f["machine_type"] in ("pump", "compressor"):
        safety.append("Release stored pressure until the gauge shows 0 bar.")
    if d["likely_cause"] == "overheating":
        safety.append("Hot surfaces: wait 30 minutes or wear heat-resistant gloves.")

    return WorkOrder(
        machine_id=f["machine_id"],
        title=f"{d['likely_cause'].replace('_', ' ').capitalize()} on {f['machine_id']}",
        priority="urgent" if f["severity"] == "critical" else "high",
        problem=f"{f['error_code']}: {f['evidence'][0]}",
        actions=["Lockout/tagout the machine."] + d["recommended_checks"][:3] + [repair_line],
        parts_needed=sorted(set(parts)),
        safety_notes=safety,
        estimated_hours=float(hours.group(1)) if hours else 2.0,
    )


def draft_work_order(state: InvestigationState) -> dict:
    """Writing the work order is a FORMAT task, so the cheap model + few-shot prompt is enough."""
    llm = get_chat_model("cheap")
    if llm is None:
        work_order = _demo_work_order(state)
        used = "demo template"
    else:
        prompt = WORK_ORDER_PROMPT.format(
            finding=_format_finding(state["finding"]),
            diagnosis=str(state["diagnosis"]),
            manual=format_hits_for_llm(state["manual_hits"]),
        )
        work_order = llm.with_structured_output(WorkOrder).invoke(prompt)
        used = config.CHEAP_MODEL

    # RULE in code, not in the prompt: critical must always be "urgent".
    if state["severity"] == "critical" and work_order.priority != "urgent":
        work_order.priority = "urgent"
    work_order.machine_id = state["machine_id"]

    return {"work_order": work_order.model_dump(), "audit_log": [f"work order drafted by {used}"]}


def route_after_work_order(state: InvestigationState) -> str:
    """CONDITIONAL EDGE: critical machines ALWAYS trigger a safety alert first."""
    return "safety_alert" if state["severity"] == "critical" else "human_approval"


def safety_alert(state: InvestigationState) -> dict:
    """Plant rule (safety_rules#3): inform the shift leader immediately for critical alarms."""
    message = f"SAFETY ALERT: {state['machine_id']} is CRITICAL. Shift leader must be informed now."
    memory.log_event("safety_alert", message)
    return {"audit_log": [message]}


def human_approval(state: InvestigationState) -> dict:
    """
    HUMAN-IN-THE-LOOP (Sprint 3 Part 4).
    `interrupt()` PAUSES the graph here. The state is saved by the checkpointer.
    The value we pass to interrupt() is shown to the human in the UI.
    When the human decides, the UI calls `resume_investigation()`, and
    `interrupt()` RETURNS that decision right here.
    """
    decision = interrupt(
        {
            "question": "Approve this work order?",
            "machine_id": state["machine_id"],
            "severity": state["severity"],
            "work_order": state["work_order"],
            "diagnosis": state["diagnosis"],
        }
    )
    return {"decision": decision, "audit_log": [f"human decision: {decision.get('action')}"]}


def route_by_decision(state: InvestigationState) -> str:
    """CONDITIONAL EDGE on the human's answer."""
    return "save_work_order" if state["decision"].get("action") == "approve" else "record_rejection"


def _clean_note(note: str) -> str:
    """Notes are untrusted text. If a note looks like an injection, we do not store it as-is."""
    note = (note or "").strip()[:500]
    if looks_like_injection(note):
        memory.log_event("blocked_note", note)
        return "[note removed: it looked like an instruction to the AI]"
    return note


def save_work_order(state: InvestigationState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]
    note = _clean_note(state["decision"].get("note", ""))
    memory.save_work_order(thread_id, state["day"], state["work_order"], "approved", note)
    memory.upsert_investigation(thread_id, state["machine_id"], state["day"], state["severity"], "approved")
    return {"status": "approved", "audit_log": ["work order approved and saved"]}


def record_rejection(state: InvestigationState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]
    note = _clean_note(state["decision"].get("note", ""))
    memory.save_work_order(thread_id, state["day"], state["work_order"], "rejected", note)
    memory.upsert_investigation(thread_id, state["machine_id"], state["day"], state["severity"], "rejected")
    return {"status": "rejected", "audit_log": [f"work order rejected: {note or 'no reason given'}"]}


# ---------------------------------------------------------------------------
# Build the investigation graph
# ---------------------------------------------------------------------------


def build_investigation_graph(checkpointer=None):
    builder = StateGraph(
        InvestigationState,
        input_schema=InvestigationInput,
        output_schema=InvestigationOutput,
    )

    builder.add_node("load_data", load_data)
    builder.add_node("check_data_quality", check_data_quality)
    builder.add_node("analyze", analyze)
    builder.add_node("no_action", no_action)
    builder.add_node("diagnose", build_diagnosis_subgraph())     # <- a whole graph as one node
    builder.add_node("draft_work_order", draft_work_order)
    builder.add_node("safety_alert", safety_alert)
    builder.add_node("human_approval", human_approval)
    builder.add_node("save_work_order", save_work_order)
    builder.add_node("record_rejection", record_rejection)

    builder.add_edge(START, "load_data")
    builder.add_edge("load_data", "check_data_quality")
    builder.add_edge("check_data_quality", "analyze")
    builder.add_conditional_edges("analyze", route_by_severity, ["no_action", "diagnose"])
    builder.add_edge("no_action", END)
    builder.add_edge("diagnose", "draft_work_order")
    builder.add_conditional_edges("draft_work_order", route_after_work_order, ["safety_alert", "human_approval"])
    builder.add_edge("safety_alert", "human_approval")
    builder.add_conditional_edges("human_approval", route_by_decision, ["save_work_order", "record_rejection"])
    builder.add_edge("save_work_order", END)
    builder.add_edge("record_rejection", END)

    # The checkpointer is REQUIRED for interrupt() to pause and resume.
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


_INVESTIGATION_GRAPH = None


def get_investigation_graph():
    global _INVESTIGATION_GRAPH
    if _INVESTIGATION_GRAPH is None:
        _INVESTIGATION_GRAPH = build_investigation_graph()
    return _INVESTIGATION_GRAPH


# ---------------------------------------------------------------------------
# Simple functions the UI calls
# ---------------------------------------------------------------------------


def start_investigation(machine_id: str, day: int, graph=None) -> dict:
    """
    Run the investigation until it finishes OR pauses for approval.
    Returns {"thread_id", "status", "result", "pending"}.
    """
    graph = graph or get_investigation_graph()
    thread_id = f"inv-{machine_id}-d{day}-{uuid.uuid4().hex[:6]}"
    run_config = {"configurable": {"thread_id": thread_id}}

    memory.upsert_investigation(thread_id, machine_id, day, None, "running")
    result = graph.invoke({"machine_id": machine_id, "day": day}, run_config)

    pending = get_pending_approval(thread_id, graph)
    if pending:
        status = "waiting_approval"
        memory.upsert_investigation(thread_id, machine_id, day, pending["severity"], status)
    else:
        status = result.get("status", "no_action")
        memory.upsert_investigation(thread_id, machine_id, day, result.get("severity"), status)

    return {"thread_id": thread_id, "status": status, "result": result, "pending": pending}


def get_pending_approval(thread_id: str, graph=None) -> dict | None:
    """If this thread is paused at interrupt(), return what the human must review."""
    graph = graph or get_investigation_graph()
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    if snapshot.interrupts:
        return snapshot.interrupts[0].value
    return None


def get_audit_log(thread_id: str, graph=None) -> list[str]:
    """Read the step-by-step log from the saved state (also works while paused)."""
    graph = graph or get_investigation_graph()
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    return snapshot.values.get("audit_log", [])


def resume_investigation(thread_id: str, action: str, note: str = "", graph=None) -> dict:
    """Continue a paused graph with the human decision: action = 'approve' or 'reject'."""
    graph = graph or get_investigation_graph()
    return graph.invoke(
        Command(resume={"action": action, "note": note}),
        {"configurable": {"thread_id": thread_id}},
    )


def compare_parallel_vs_sequential(day: int, repeats: int = 3) -> dict:
    """
    Course (Current Technologies): "compare a parallel approach with a simpler
    single-agent workflow on the same task". We time both and check they agree.
    """
    start = time.perf_counter()
    for _ in range(repeats):
        parallel = run_fleet_scan(day)["findings"]
    parallel_seconds = (time.perf_counter() - start) / repeats

    start = time.perf_counter()
    for _ in range(repeats):
        sequential = run_fleet_scan_sequential(day)
    sequential_seconds = (time.perf_counter() - start) / repeats

    same = [p["severity"] for p in parallel] == [s["severity"] for s in sequential]
    return {
        "parallel_seconds": round(parallel_seconds, 4),
        "sequential_seconds": round(sequential_seconds, 4),
        "same_results": same,
    }


def finding_from_dict(data: dict) -> SensorFinding:
    """Small helper for the UI: dict -> Pydantic object."""
    return SensorFinding(**data)
