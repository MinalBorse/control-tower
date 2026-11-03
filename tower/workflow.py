"""
workflow.py
===========
The ORCHESTRATOR graph (multi-agent pattern "orchestrator-workers", Sprint 3 Part 3).

    START -> guard -> [route_after_guard]  blocked -> blocked -> END
                                           ok      -> route
          -> [route_after_routing]  nothing to ask -> out_of_scope -> END
                                    specialists    -> consult x N  (Send = in PARALLEL)
          -> link_causes (code: verified chains) -> synthesize -> verify_answer
          -> [route_after_answer]  actions -> approval (interrupt) -> save / reject -> END
                                   none    -> END

What the LLM does: route (live), synthesize.  What code does: everything else,
including checking the LLM's routing and its claimed chains.
"""

import operator
import uuid
from typing import Annotated, TypedDict

from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from tower import causal_map, config, memory
from tower.checkpoints import get_checkpointer
from tower.llm import get_chat_model
from tower.prompts import ROUTER_PROMPT, SYNTHESIS_PROMPT
from tower.schemas import Action, RouteDecision, TowerAnswer
from tower.security import looks_like_injection, validate_user_input
from tower.specialists import LABELS, consult, extract_partners

# Keyword routing for demo mode (and as a safety net in live mode).
KEYWORDS = {
    "maintenance": ["machine", "sensor", "breakdown", "bearing", "vibration", "repair", "maintenance", "spindle"],
    "plan_adherence": ["production", "plan", "line", "schedule", "volume compliance", "produced", "rush order"],
    "otif": ["deliver", "otif", "late", "supplier", "on time", "in full", "penalty", "shipment"],
    "sales": ["sales", "revenue", "budget", "discount", "price", "mix", "forecast", "lost", "business", "cost", "euro", "eur"],
    "finance_logistics": ["invoice", "cash", "payment", "dso", "overdue", "receivable", "cost", "controlling", "ebit",
                          "margin", "profit", "stock", "inventory", "coverage", "excess", "pallet", "empties", "spare"],
    "enterprise": ["marketing", "campaign", "lead", "r&d", "research", "engineering", "milestone", "quality", "scrap",
                   "complaint", "overtime", "absence", "training", "safety", "near miss", "accident", "energy", "co2",
                   "kwh", "procurement", "purchasing", "single source", "customer service", "ticket", "satisfaction",
                   "phishing", "cyber", "erp", "department", "employee", "staff"],
    "cyber": ["cyber", "ransomware", "phishing", "attack", "hacker", "malware", "security incident"],
    "scrt": ["typhoon", "supplier risk", "tier", "lksg", "scope 3", "sanction", "resilience"],
    "qse": ["spc", "cpk", "gauge", "warranty", "weibull", "recall", "8d", "defect"],
    "o2c": ["margin", "order-to-cash", "picking", "truck", "customs", "tariff", "currency", "hedg"],
    "legal": ["contract", "legal", "liability", "nda", "notice period"],
    "tax": ["vat", "tax", "reverse charge", "filing"],
    "plm": ["ecr", "engineering change", "design change", "revision", "bill of materials"],
    "energy": ["energy cost", "electricity", "peak load", "tariff", "load shift"],
    "strategy": ["okr", "strategy", "objective", "key result"],
    "csr": ["ticket", "complain", "customer asks", "resolution", "refund", "credit note"],
    "treasury": ["cash", "liquidity", "bank", "credit line", "13-week"],
    "esg": ["csrd", "esg", "emission", "scope 1", "scope 2", "materiality", "sustainab"],
    "procs": ["three-way", "duplicate invoice", "s&op", "capacity", "schedul", "changeover", "ticket", "service desk", "attrition", "turnover"],
}


class TowerInput(TypedDict):
    question: str


class TowerOutput(TypedDict):
    question: str
    partners: list[str]
    specialists: list[str]
    findings: list[dict]
    chains: list[dict]
    answer: dict
    status: str
    audit_log: list[str]


class TowerState(TypedDict):
    question: str
    partners: list[str]
    specialists: list[str]
    findings: Annotated[list[dict], operator.add]      # reducer: parallel specialists ADD their findings
    chains: list[dict]
    standalone: list[dict]
    answer: dict
    decision: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


# --- 1. guard -------------------------------------------------------------------
def guard(state: TowerState) -> dict:
    ok, reason = validate_user_input(state["question"])
    if ok:
        return {"status": "ok", "audit_log": ["input check passed"]}
    memory.log_event("blocked_input", state["question"])
    return {"status": "blocked", "answer": {"headline": reason}, "audit_log": [f"blocked: {reason}"]}


def route_after_guard(state: TowerState) -> str:
    return "blocked_end" if state["status"] == "blocked" else "route"


def blocked_end(state: TowerState) -> dict:
    return {}


# --- 2. route ----------------------------------------------------------------------
def route(state: TowerState) -> dict:
    question = state["question"]
    partners = extract_partners(question)
    by_map = causal_map.specialists_for(partners)                      # code: cause map
    lowered = question.lower()
    by_keywords = [name for name, words in KEYWORDS.items() if any(w in lowered for w in words)]

    llm = get_chat_model("cheap")
    if llm is None:
        chosen = sorted(set(by_map) | set(by_keywords))
        who = "rules (cause map + keywords)"
    else:
        decision = llm.with_structured_output(RouteDecision).invoke(ROUTER_PROMPT.format(
            plant_name=config.PLANT_NAME, partners=partners or "none", suggested=by_map or "none", question=question))
        # Safety net: the LLM may add specialists, but may not DROP ones the cause map requires.
        chosen = sorted(set(decision.specialists) | set(by_map)) if decision.in_scope or by_map else []
        who = f"{config.CHEAP_MODEL} + cause map"
    return {"partners": partners, "specialists": chosen,
            "audit_log": [f"routing by {who}: names {partners or 'none'} -> {chosen or 'no specialist'}"]}


def route_after_routing(state: TowerState) -> list[Send] | str:
    """CONDITIONAL EDGE with fan-out: one Send per specialist = they run in parallel."""
    if not state["specialists"]:
        return "out_of_scope"
    return [Send("consult_specialist", {"name": n, "question": state["question"], "partners": state["partners"]})
            for n in state["specialists"]]


def out_of_scope(state: TowerState) -> dict:
    return {"status": "out_of_scope",
            "answer": {"headline": "This question is not about the plant's machines, production, deliveries or sales.",
                       "answer": "", "chain_ids": [], "actions": [], "confidence": "high"},
            "audit_log": ["out of scope: no specialist asked"]}


# --- 3. consult (runs once per specialist, in parallel) ----------------------------
def consult_specialist(task: dict) -> dict:
    result = consult(task["name"], task["question"], task["partners"])
    return {"findings": [result], "audit_log": [f"{result['label']}: {len(result['facts'])} facts"
                                                 + (" + agent answer" if result["agent_answer"] else "")]}


# --- 4. link causes (code) -----------------------------------------------------------
def link_causes(state: TowerState) -> dict:
    chains = causal_map.chains_for(state["partners"])
    standalone = [e.__dict__ for e in causal_map.standalone_events_for(state["partners"])]
    return {"chains": chains, "standalone": standalone,
            "audit_log": [f"cause map: {len(chains)} chain(s) "
                          f"{[c['id'] + (' verified' if c['verified'] else ' NOT verified') for c in chains]}, "
                          f"{len(standalone)} standalone event(s)"]}


# --- 5. synthesize -----------------------------------------------------------------------
def _demo_answer(state: TowerState) -> TowerAnswer:
    chains = [c for c in state["chains"] if c["verified"]]
    if not chains:
        facts = [f for finding in state["findings"] for f in finding["facts"]][:4]
        events = [e["title"] for e in state["standalone"]]
        return TowerAnswer(headline=("Separate issues, no cross-project chain found" if events else "No cross-project chain found"),
                           answer=" ".join(([f"Related events: {'; '.join(events)}."] if events else []) + facts),
                           chain_ids=[], actions=[], confidence="medium")
    parts = []
    for c in chains:
        story = " → ".join(e["title"] for e in c["events"])
        money = [e for e in c["events"] if e["impact_eur"]]
        impact = "; ".join(f"{e['title']} ({e['impact_kind']}): {e['impact_eur']:+,.0f} EUR" for e in money)
        parts.append(f"[Demo mode, from the verified cause map] {story}. Money effects: {impact}.")
    actions = [Action(**a) for c in chains for a in c["actions"]]
    return TowerAnswer(headline=chains[0]["title"], answer=" ".join(parts), chain_ids=[c["id"] for c in chains],
                       actions=actions[:5], confidence="high")


def synthesize(state: TowerState) -> dict:
    llm = get_chat_model("strong")
    if llm is None:
        answer, who = _demo_answer(state), "demo template"
    else:
        chains_text = "\n".join(f"{c['id']} ({'verified' if c['verified'] else 'NOT verified'}): " +
                                " | ".join(f"{e['title']}: {e['evidence']}" for e in c["events"]) +
                                f" | actions: {[a['action'] for a in c['actions']]}" for c in state["chains"]) or "none"
        findings_text = "\n".join(f"{f['label']}: {f['facts']} {f['agent_answer'] or ''}" for f in state["findings"])
        answer = llm.with_structured_output(TowerAnswer).invoke(SYNTHESIS_PROMPT.format(
            plant_name=config.PLANT_NAME, question=state["question"], chains=chains_text, findings=findings_text))
        who = config.STRONG_MODEL
    return {"answer": answer.model_dump(), "audit_log": [f"answer written by {who}"]}


def verify_answer(state: TowerState) -> dict:
    """TRUST, BUT VERIFY: the answer may only claim chains that code verified."""
    answer = dict(state["answer"])
    allowed = {c["id"] for c in state["chains"] if c["verified"]}
    claimed = set(answer["chain_ids"])
    if claimed <= allowed:
        return {"answer": answer, "audit_log": [f"verification passed: chains {sorted(claimed) or 'none'}"]}
    answer["chain_ids"] = sorted(claimed & allowed)
    answer["confidence"] = "low"
    answer["answer"] += f" (Note: removed unverified chain(s) {sorted(claimed - allowed)}.)"
    return {"answer": answer, "audit_log": [f"verification WARNING: removed {sorted(claimed - allowed)}"]}


def route_after_answer(state: TowerState) -> str:
    return "approval" if state["answer"]["actions"] else "done"


def done(state: TowerState) -> dict:
    return {"status": "answered", "audit_log": ["answered, no actions to approve"]}


# --- 6. approval and save --------------------------------------------------------------
def approval(state: TowerState) -> dict:
    decision = interrupt({"question": state["question"], "answer": state["answer"], "chains": state["chains"]})
    return {"decision": decision, "audit_log": [f"human decision: {decision.get('action')}"]}


def route_by_decision(state: TowerState) -> str:
    return "save_actions" if state["decision"].get("action") == "approve" else "record_rejection"


def _clean(note: str) -> str:
    note = (note or "").strip()[:500]
    return "[note removed: it looked like an instruction to the AI]" if looks_like_injection(note) else note


def save_actions(state: TowerState, config: RunnableConfig) -> dict:
    thread_id = config["configurable"]["thread_id"]
    chain_ids = ",".join(state["answer"]["chain_ids"]) or "none"
    memory.save_decision(thread_id, "tower", chain_ids, 0, state["answer"]["headline"], state["answer"], "approved",
                         _clean(state["decision"].get("note", "")))
    for a in state["answer"]["actions"]:
        memory.add_to_outbox(a["project"], a["owner"], a["action"], f"From: {state['question']}")
    return {"status": "approved", "audit_log": [f"approved: {len(state['answer']['actions'])} actions added to the action log"]}


def record_rejection(state: TowerState, config: RunnableConfig) -> dict:
    memory.save_decision(config["configurable"]["thread_id"], "tower", ",".join(state["answer"]["chain_ids"]) or "none",
                         0, state["answer"]["headline"], state["answer"], "rejected", _clean(state["decision"].get("note", "")))
    return {"status": "rejected", "audit_log": ["rejected: no actions created"]}


# --- build ------------------------------------------------------------------------------
def build_tower_graph(checkpointer=None):
    builder = StateGraph(TowerState, input_schema=TowerInput, output_schema=TowerOutput)
    for name, node in [("guard", guard), ("blocked_end", blocked_end), ("route", route), ("out_of_scope", out_of_scope),
                       ("consult_specialist", consult_specialist), ("link_causes", link_causes), ("synthesize", synthesize),
                       ("verify_answer", verify_answer), ("done", done), ("approval", approval),
                       ("save_actions", save_actions), ("record_rejection", record_rejection)]:
        builder.add_node(name, node)
    builder.add_edge(START, "guard")
    builder.add_conditional_edges("guard", route_after_guard, ["blocked_end", "route"])
    builder.add_edge("blocked_end", END)
    builder.add_conditional_edges("route", route_after_routing, ["out_of_scope", "consult_specialist"])
    builder.add_edge("out_of_scope", END)
    builder.add_edge("consult_specialist", "link_causes")
    builder.add_edge("link_causes", "synthesize")
    builder.add_edge("synthesize", "verify_answer")
    builder.add_conditional_edges("verify_answer", route_after_answer, ["approval", "done"])
    builder.add_edge("done", END)
    builder.add_conditional_edges("approval", route_by_decision, ["save_actions", "record_rejection"])
    builder.add_edge("save_actions", END)
    builder.add_edge("record_rejection", END)
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_tower_graph()
    return _GRAPH


def run(question: str) -> dict:
    graph = get_graph()
    thread_id = f"tower-{uuid.uuid4().hex[:8]}"
    result = graph.invoke({"question": question}, {"configurable": {"thread_id": thread_id}})
    snapshot = graph.get_state({"configurable": {"thread_id": thread_id}})
    pending = snapshot.interrupts[0].value if snapshot.interrupts else None
    values = snapshot.values
    return {"thread_id": thread_id, "status": "waiting_approval" if pending else result.get("status"),
            "pending": pending, "answer": values.get("answer", {}), "chains": values.get("chains", []),
            "findings": values.get("findings", []), "specialists": values.get("specialists", []),
            "partners": values.get("partners", []), "audit_log": values.get("audit_log", [])}


def resume(thread_id: str, action: str, note: str = "") -> dict:
    return get_graph().invoke(Command(resume={"action": action, "note": note}), {"configurable": {"thread_id": thread_id}})
