"""
workflow.py
===========
ORDER-TO-CASH INVESTIGATION as a LangGraph SWARM (the pattern used in all Werk Nord projects).

    start -> pricing -> warehouse -> transport -> customs -> finance analysts (only where there is a signal)
          -> challenger: a real problem, or inside policy / a gain / correct?
          -> real: options + approval by ROLE (sales manager, logistics planner, customs officer, treasurer, CFO)
          -> record + remember the lesson

Analysts look at their own slice of the margin waterfall (code numbers) and hand off with Command(goto=...).
Traps are cases too, so the challenger is tested: T1 a discount inside the key-customer policy, T2 an FX GAIN,
T3 a vague description on a CORRECT customs declaration.
"""

import operator
import uuid
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.types import Command, interrupt

from o2c import config, memory
from o2c.analytics import customs_check, freight_audit, leakage, margins
from o2c.checkpoints import get_checkpointer
from o2c.knowledge_base import search
from o2c.memory_store import get_store, remember, similar

ANALYSTS = ["pricing", "warehouse", "transport", "customs", "finance"]


def _zurich_order() -> str:
    m = margins()
    return m[m["customer"] == "Zurich Precision AG"].sort_values("fx", ascending=False)["order_id"].iloc[0]


def _midlands_order() -> str:
    c = customs_check()
    return c[c["description_note"] != ""]["order_id"].iloc[0]


def cases() -> dict:
    return {"OC-01": {"title": "Rush order ORD-1077 for Atlanta Tools lost money", "order": "ORD-1077"},
            "OC-02": {"title": "Hartmann got 9 % discount on ORD-1091", "order": "ORD-1091"},
            "OC-03": {"title": f"Exchange-rate effect on Zurich order {_zurich_order()}", "order": _zurich_order()},
            "OC-04": {"title": f"Vague customs description on {_midlands_order()}", "order": _midlands_order()}}


class State(TypedDict):
    case_id: str
    visited: Annotated[list[str], operator.add]
    findings: Annotated[list[dict], operator.add]
    handoffs: Annotated[list[dict], operator.add]
    similar_cases: list[dict]
    verdict: dict
    options: list[dict]
    recommended: dict
    decision: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


def _signals(order_id: str) -> dict:
    """Which analyst has something to look at for this order (from the margin waterfall)."""
    m = margins().set_index("order_id").loc[order_id]
    customs = customs_check().set_index("order_id")
    return {"pricing": m["discount"] > 0, "warehouse": False, "transport": m["freight"] > 0.2 * m["list_revenue"] * 0.1,
            "customs": order_id in customs.index, "finance": m["fx"] != 0 or m["financing"] > 0 or m["penalty"] > 0}


def _queue(state: State) -> list[str]:
    order = cases()[state["case_id"]]["order"]
    signals = _signals(order)
    return [a for a in ANALYSTS if signals[a] and a not in state.get("visited", [])]


def _evidence(name: str, order_id: str) -> str:
    m = margins().set_index("order_id").loc[order_id]
    if name == "pricing":
        over = leakage().set_index("order_id")
        status = f"ABOVE policy without approval (leakage {over.loc[order_id, 'leakage_eur']:,.0f} EUR)" if order_id in over.index else "inside the policy"
        return f"Discount {m['discount']:,} EUR on {m['list_revenue']:,} EUR list: {status}."
    if name == "transport":
        return f"Freight {m['freight']:,} EUR ({m['freight'] / m['list_revenue'] * 100:.1f} % of list revenue)."
    if name == "customs":
        c = customs_check().set_index("order_id").loc[order_id]
        return f"Declared {c['declared_class']}, correct {c['correct_class']}: {c['status']}; fees {c['fees_eur']:,.0f} EUR. {c['description_note']}"
    if name == "finance":
        return f"Penalty {m['penalty']:,} EUR, financing of late payment {m['financing']:,} EUR, currency effect {m['fx']:+,} EUR."
    return ""


def start(state: State, *, store: BaseStore) -> Command:
    queue = _queue(state)
    return Command(goto=f"{queue[0]}_analyst" if queue else "challenger", update={
        "similar_cases": similar(cases()[state["case_id"]]["title"], k=2, store=store),
        "audit_log": [f"case {state['case_id']}: {cases()[state['case_id']]['title']}"]})


def make_analyst(name: str):
    def analyst(state: State) -> Command:
        order = cases()[state["case_id"]]["order"]
        remaining = [a for a in _queue(state) if a != name]
        target = remaining[0] if remaining else "challenger"
        return Command(goto=f"{target}_analyst" if remaining else "challenger", update={
            "visited": [name], "findings": [{"analyst": name, "summary": _evidence(name, order)}],
            "handoffs": [{"from": name, "to": target.replace("_analyst", ""), "reason": "signal in this area" if remaining else "all areas reviewed"}],
            "audit_log": [f"{name} analyst -> {target}"]})
    analyst.__name__ = f"{name}_analyst"
    return analyst


def challenger(state: State) -> dict:
    order = cases()[state["case_id"]]["order"]
    m = margins().set_index("order_id").loc[order]
    over = order in set(leakage()["order_id"])
    wrong = order in set(customs_check().query("status != 'correct'")["order_id"])
    if m["margin"] < 0 or over or wrong:
        verdict = {"real": True, "reason": f"margin {m['margin']:+,} EUR; discount above policy: {over}; wrong customs class: {wrong}"}
    elif m["fx"] > 0:
        verdict = {"real": False, "reason": f"a currency GAIN of {m['fx']:+,} EUR, not a problem"}
    elif order in set(customs_check().query("description_note != ''")["order_id"]):
        verdict = {"real": False, "reason": "the tariff class is correct; only the description is short"}
    else:
        verdict = {"real": False, "reason": "inside the discount policy and profitable"}
    return {"verdict": verdict, "audit_log": [f"challenger: {'real' if verdict['real'] else 'not real'} ({verdict['reason']})"]}


def route_challenge(state: State) -> str:
    return "assess" if state["verdict"]["real"] else "close"


def close(state: State, *, store: BaseStore) -> dict:
    remember(f"closed-{state['case_id']}-{uuid.uuid4().hex[:4]}", f"Not a problem: {state['verdict']['reason']}", store=store)
    return {"status": "closed", "audit_log": ["closed without action"]}


def assess(state: State) -> dict:
    order = cases()[state["case_id"]]["order"]
    m = margins().set_index("order_id").loc[order]
    options = [
        {"area": "price", "action": "Rush orders only with a surcharge; claw back the unapproved discount in the next quote", "saves_eur": int(m["discount"]),
         "approver": config.APPROVER["price"]},
        {"area": "customs", "action": "Correct the declaration and add a tariff-class check against the product master", "saves_eur": int(m["customs"]),
         "approver": config.APPROVER["customs"]},
        {"area": "logistics", "action": "Earlier picking cut-off for rush orders so they make the truck", "saves_eur": int(m["freight"] * 0.7),
         "approver": config.APPROVER["logistics"]},
        {"area": "hedge", "action": "Forward contract for 70 % of USD receivables", "saves_eur": int(abs(min(0, m["fx"])) * 0.7),
         "approver": config.APPROVER["hedge"]},
    ]
    recommended = max(options, key=lambda o: o["saves_eur"])
    clause = search("rush order discount surcharge", k=1)
    return {"options": options, "recommended": recommended,
            "audit_log": [f"recommended: {recommended['action'][:50]} (approver {recommended['approver']})",
                          f"contract / policy: {clause[0]['source_id'] if clause else '-'}"]}


def approval(state: State) -> dict:
    decision = interrupt({"case": state["case_id"], "options": state["options"], "recommended": state["recommended"]})
    return {"decision": decision, "audit_log": [f"decision by {decision.get('role')}: {decision.get('action')}"]}


def route_approval(state: State) -> str:
    d = state["decision"]
    if d.get("action") != "approve":
        return "reject"
    chosen = next((o for o in state["options"] if o["action"] == d.get("option")), state["recommended"])
    return "record" if config.ROLE_RANK.get(d.get("role"), 0) >= config.ROLE_RANK[chosen["approver"]] else "higher_role"


def higher_role(state: State) -> dict:
    return {"audit_log": ["needs a more senior approver; waiting again"]}


def record(state: State, *, store: BaseStore) -> dict:
    option = state["decision"].get("option") or state["recommended"]["action"]
    memory.save_decision(str(uuid.uuid4()), "o2c", state["case_id"], 0, option, {"options": state["options"]}, "approved")
    remember(f"lesson-{state['case_id']}-{uuid.uuid4().hex[:4]}", f"{cases()[state['case_id']]['title']}. Action: {option}.", store=store)
    return {"status": "approved", "audit_log": [f"approved: {option}"]}


def reject(state: State) -> dict:
    return {"status": "rejected", "audit_log": ["rejected"]}


def build_graph(checkpointer=None, store=None):
    b = StateGraph(State)
    nodes = [f"{a}_analyst" for a in ANALYSTS]
    b.add_node("start", start, destinations=tuple(nodes + ["challenger"]))
    for a in ANALYSTS:
        b.add_node(f"{a}_analyst", make_analyst(a), destinations=tuple(nodes + ["challenger"]))
    for name, fn in [("challenger", challenger), ("close", close), ("assess", assess), ("approval", approval),
                     ("higher_role", higher_role), ("record", record), ("reject", reject)]:
        b.add_node(name, fn)
    b.add_edge(START, "start")
    b.add_conditional_edges("challenger", route_challenge, ["close", "assess"])
    b.add_edge("close", END)
    b.add_edge("assess", "approval")
    b.add_conditional_edges("approval", route_approval, ["record", "higher_role", "reject"])
    b.add_edge("higher_role", "approval")
    b.add_edge("record", END)
    b.add_edge("reject", END)
    return b.compile(checkpointer=checkpointer or get_checkpointer(), store=store or get_store())


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_graph()
    return _GRAPH


def snapshot(thread_id: str) -> dict:
    s = get_graph().get_state({"configurable": {"thread_id": thread_id}})
    values = dict(s.values)
    values.update(thread_id=thread_id, waiting=bool(s.interrupts))
    values.setdefault("status", "waiting_approval" if s.interrupts else "")
    return values


def investigate(case_id: str) -> dict:
    thread_id = f"{case_id}-{uuid.uuid4().hex[:6]}"
    get_graph().invoke({"case_id": case_id}, {"configurable": {"thread_id": thread_id}})
    return snapshot(thread_id)


def decide(thread_id: str, action: str, role: str, option: str = "") -> dict:
    get_graph().invoke(Command(resume={"action": action, "role": role, "option": option}), {"configurable": {"thread_id": thread_id}})
    return snapshot(thread_id)
