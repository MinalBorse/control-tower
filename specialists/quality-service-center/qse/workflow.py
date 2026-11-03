"""
workflow.py
===========
THE 8D INVESTIGATION as a LangGraph SWARM with a challenger and THREE approval stops.

8D is the standard problem-solving method in manufacturing: eight "disciplines" D1-D8.
Each discipline is an agent (a node). When it is done, it HANDS OFF to the next one with
Command(goto=...). The D2 agent can also hand a case straight to the challenger when the data
says it is not a real process problem (a bad gauge, a single dropped part): that is the swarm deciding.

    D1 team -> D2 problem (is / is-not) -> D3 containment  ⏸ approval (quality engineer, or plant manager for a recall)
            -> D4 root cause -> CHALLENGER (proven?) ⏸ approval (quality manager)
            -> D5 corrective action -> D6 verify (CAPA test) -> D7 prevent (FMEA + design change) ⏸ approval (engineering lead)
            -> D8 close (lesson into the semantic memory) -> END
    traps:  D2 -> challenger -> close as "not a process problem" -> END

Code decides every fact (rates, tests, scope); the LLM (live mode) only writes the D2 description and
the D4 fishbone / 5 whys text. Approvals are checked against ROLE_RANK: a too-junior approval makes the
graph wait again.
"""

import operator
import uuid
from typing import Annotated, TypedDict

import numpy as np
from langgraph.graph import END, START, StateGraph
from langgraph.store.base import BaseStore
from langgraph.types import Command, interrupt
from scipy.stats import norm

from qse import config, memory
from qse.checkpoints import get_checkpointer
from qse.data_generator import WEAR_END_DAY, WEAR_START_DAY, load
from qse.llm import get_chat_model
from qse.memory_store import get_store, remember, similar
from qse.release2 import capa_effectiveness, fmea_updated
from qse.reliability import validate_claims, weibull_fit
from qse.spc import capability, first_signal, gauge_rr, outliers
from qse.traceability import change_impact, recall_scope, suspect_batches, supplier_recovery

CASES = {
    "QC-01": {"title": "Bore diameter drifting up on line L2, warranty leaks rising", "kind": "drift"},
    "QC-02": {"title": "Seal leaks on P-E machines in the field", "kind": "supplier"},
    "QC-03": {"title": "Shaft length varies a lot on line L1", "kind": "gauge"},
    "QC-04": {"title": "One bore point far above the limit on day 12", "kind": "outlier"},
}


class State(TypedDict):
    case_id: str
    steps: Annotated[list[dict], operator.add]          # every discipline ADDS its result (reducer)
    similar_cases: list[dict]
    stage: str                                          # which approval we are waiting for
    approvals: Annotated[list[dict], operator.add]
    decision: dict
    verdict: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


def _step(name: str, text: str) -> dict:
    return {"discipline": name, "text": text}


def _rate_test(fail_a: int, n_a: int, fail_b: int, n_b: int) -> tuple[float, float]:
    """Failure-rate ratio and one-sided p-value (two-proportion z-test): is group A really worse?"""
    p1, p2 = fail_a / n_a, fail_b / max(n_b, 1)
    pooled = (fail_a + fail_b) / (n_a + n_b)
    se = np.sqrt(pooled * (1 - pooled) * (1 / n_a + 1 / n_b))
    return (p1 / p2 if p2 else float("inf")), float(1 - norm.cdf((p1 - p2) / se)) if se else 1.0


def d1_team(state: State, *, store: BaseStore) -> Command:
    case = CASES[state["case_id"]]
    team = {"drift": "quality engineer, L2 production lead, tooling expert", "supplier": "quality engineer, buyer, supplier quality",
            "gauge": "quality engineer, metrology", "outlier": "quality engineer, L2 operator"}[case["kind"]]
    return Command(goto="d2_problem", update={"similar_cases": similar(case["title"], k=2, store=store),
                                              "steps": [_step("D1 team", team)], "audit_log": [f"D1: team = {team}"]})


def d2_problem(state: State) -> Command:
    """IS / IS-NOT: what, where, when, how many. Decides whether this is a real process problem at all."""
    kind = CASES[state["case_id"]]["kind"]
    if kind == "gauge":
        g = gauge_rr().set_index("gauge").loc["L1 shaft gauge"]
        text = f"The variation IS in the measurement: gauge R&R {g['grr_pct']} % ({g['verdict']}). It IS NOT shown to be the process."
        target = "challenger"
    elif kind == "outlier":
        o = outliers()
        text = f"ONE subgroup on day {int(o['day'].iloc[0])} (z = {o['z'].iloc[0]}); IS NOT a trend: no run rule fires around it."
        target = "challenger"
    elif kind == "drift":
        s = first_signal()
        cpk = capability()
        text = (f"IS: P-E housing bore on L2 drifting up from day {s['first_trend_day']}, first part out of tolerance on day "
                f"{s['first_out_of_tolerance_day']}, Cpk down to {cpk['cpk'].min()}. IS NOT: other lines, other characteristics.")
        target = "d3_containment"
    else:
        r = supplier_recovery()
        text = f"IS: seal leaks on units with seal batch {r['batch']} ({r['claims']} valid claims). IS NOT: other seal batches."
        target = "d3_containment"
    llm = get_chat_model("cheap")
    if llm is not None:                                   # live: the LLM rewrites the description, the facts stay
        text = str(llm.invoke(f"Rewrite as a clear 8D D2 problem statement, keep every number: {text}").content)
    return Command(goto=target, update={"steps": [_step("D2 problem (is / is-not)", text)],
                                        "audit_log": [f"D2 -> {target.replace('_', ' ')}"]})


def d3_containment(state: State) -> dict:
    kind = CASES[state["case_id"]]["kind"]
    if kind == "drift":
        scope = recall_scope(suspect_batches())
        text = (f"Stop shipping housings from {scope['batches'][0]}..{scope['batches'][-1]}; recall {scope['units']} units "
                f"(not all {scope['units_without_traceability']}) at {len(scope['customers'])} customers, {scope['cost_eur']:,} EUR.")
        stage = "recall"
    else:
        text = "Quarantine all seal kits from batch NS-0917 in stock and at service vans."
        stage = "containment"
    return {"steps": [_step("D3 containment", text)], "stage": stage, "audit_log": [f"D3: {text[:70]}..."]}


def approval(state: State) -> dict:
    """HUMAN-IN-THE-LOOP: one node, used for every approval stop; the stage says which role is needed."""
    needed = config.APPROVER[state["stage"]]
    decision = interrupt({"case": state["case_id"], "stage": state["stage"], "needed_role": needed, "steps": state["steps"]})
    return {"decision": decision, "audit_log": [f"approval '{state['stage']}' by {decision.get('role')}: {decision.get('action')}"]}


def route_approval(state: State) -> str:
    d, needed = state["decision"], config.APPROVER[state["stage"]]
    if d.get("action") != "approve":
        return "rejected"
    if config.ROLE_RANK.get(d.get("role"), 0) < config.ROLE_RANK[needed]:
        return "wait_again"
    return {"recall": "d4_root_cause", "containment": "d4_root_cause", "root cause": "d5_action", "design change": "d8_close"}[state["stage"]]


def wait_again(state: State) -> dict:
    return {"audit_log": [f"'{state['stage']}' needs {config.APPROVER[state['stage']]}; waiting again"]}


def approved(state: State) -> dict:
    return {"approvals": [{"stage": state["stage"], "role": state["decision"]["role"]}]}


def d4_root_cause(state: State) -> Command:
    kind = CASES[state["case_id"]]["kind"]
    claims = validate_claims()
    valid = claims[claims["verdict"] == "valid"]
    units = load("units")
    if kind == "drift":
        day = units["housing_batch"].str[-3:].astype(int)
        group = units[(day >= WEAR_START_DAY) & (day <= WEAR_END_DAY)]
        mode, cause = "bore leak / noise", "worn cutting insert on L2 (tool used beyond its life)"
    else:
        group = units[units["seal_batch"] == "NS-0917"]
        mode, cause = "seal leak", "seal batch NS-0917 from Nordic Seals hardens early"
    rest = units[~units.index.isin(group.index)]
    fail_g = int(valid[valid["serial"].isin(group["serial"]) & (valid["failure_mode"] == mode)].shape[0])
    fail_r = int(valid[valid["serial"].isin(rest["serial"]) & (valid["failure_mode"] == mode)].shape[0])
    ratio, p = _rate_test(fail_g, len(group), fail_r, len(rest))
    text = (f"Root cause: {cause}. Failure rate {fail_g}/{len(group)} in the suspect group vs {fail_r}/{len(rest)} elsewhere "
            f"(ratio {'inf' if ratio == float('inf') else round(ratio, 1)}, p = {p:.4f}). 5 whys: leak <- bore oversize <- tool wore <- no change interval.")
    llm = get_chat_model("strong")
    if llm is not None:
        text += " " + str(llm.invoke(f"Draft a short fishbone (man, machine, method, material, measurement, environment) for: {cause}").content)
    return Command(goto="challenger", update={"steps": [_step("D4 root cause", text)],
                                              "verdict": {"ratio": ratio, "p": p}, "audit_log": ["D4 -> challenger"]})


def challenger(state: State) -> dict:
    """Is the root cause PROVEN, or is this not a process problem at all? Code decides."""
    kind = CASES[state["case_id"]]["kind"]
    if kind == "gauge":
        verdict = {"real": False, "reason": "measurement system not acceptable: fix the gauge, then measure again"}
    elif kind == "outlier":
        verdict = {"real": False, "reason": "a single special cause (dropped part), no trend"}
    else:
        v = state["verdict"]
        proven = v["p"] < 0.05 and v["ratio"] >= 5
        verdict = {"real": True, "proven": proven, "reason": f"rate ratio {v['ratio'] if v['ratio'] == float('inf') else round(v['ratio'], 1)}, "
                                                              f"p = {v['p']:.4f} -> {'proven' if proven else 'NOT proven'}"}
    return {"verdict": verdict, "stage": "root cause", "audit_log": [f"challenger: {verdict['reason']}"]}


def route_challenger(state: State) -> str:
    v = state["verdict"]
    if not v["real"]:
        return "close_not_process"
    return "approval" if v.get("proven") else "d2_problem"         # not proven: back to the problem description


def close_not_process(state: State, *, store: BaseStore) -> dict:
    remember(f"np-{state['case_id']}-{uuid.uuid4().hex[:4]}", f"{CASES[state['case_id']]['title']}: {state['verdict']['reason']}", store=store)
    return {"status": "closed: not a process problem", "audit_log": ["closed without an 8D; lesson remembered"]}


def d5_action(state: State) -> Command:
    kind = CASES[state["case_id"]]["kind"]
    text = ("Fixed tool-change interval of 600 parts for L2 inserts (CA-01)" if kind == "drift"
            else "Incoming inspection of every seal batch (CA-02); claim the warranty cost from Nordic Seals")
    return Command(goto="d6_verify", update={"steps": [_step("D5 corrective action", text)], "audit_log": ["D5 -> D6"]})


def d6_verify(state: State) -> Command:
    capa = capa_effectiveness().set_index("capa_id").loc["CA-01" if CASES[state["case_id"]]["kind"] == "drift" else "CA-02"]
    text = (f"Defect rate {capa['rate_before_pct']} % -> {capa['rate_after_pct']} % (p = {capa['p_value']}): "
            f"{'EFFECTIVE' if capa['effective'] else 'NOT yet proven effective, keep monitoring'}")
    return Command(goto="d7_prevent", update={"steps": [_step("D6 verify", text)], "audit_log": [f"D6: {'effective' if capa['effective'] else 'not proven'}"]})


def d7_prevent(state: State) -> dict:
    kind = CASES[state["case_id"]]["kind"]
    fmea = fmea_updated().set_index("fmea_id").loc["FM-01" if kind == "drift" else "FM-02"]
    impact = change_impact("ECR-302" if kind == "drift" else "ECR-301")
    w = weibull_fit("worn-tool housings" if kind == "drift" else "seal batch NS-0917")
    text = (f"FMEA occurrence {fmea['occurrence']} -> {fmea['occurrence_field']} (RPN {fmea['rpn_design']} -> {fmea['rpn_field']}). "
            f"Design change {impact['ecr']}: {impact['title']}. Weibull: {w['more_failures_expected']} more failures expected "
            f"in warranty, reserve {w['reserve_eur']:,} EUR.")
    return {"steps": [_step("D7 prevent recurrence", text)], "stage": "design change", "audit_log": ["D7: FMEA updated, design change proposed"]}


def d8_close(state: State, *, store: BaseStore) -> dict:
    lesson = f"{CASES[state['case_id']]['title']}. " + next(s["text"] for s in state["steps"] if s["discipline"] == "D4 root cause")[:160]
    remember(f"8d-{state['case_id']}-{uuid.uuid4().hex[:4]}", lesson, store=store)
    memory.save_decision(str(uuid.uuid4()), "8D", state["case_id"], 0, "closed", {"steps": state["steps"]}, "approved")
    return {"steps": [_step("D8 close and recognise the team", "Lesson stored in the semantic memory.")], "status": "closed: 8D complete",
            "audit_log": ["D8: closed, lesson remembered"]}


def rejected(state: State) -> dict:
    return {"status": f"rejected at {state['stage']}", "audit_log": [f"rejected at {state['stage']}"]}


def build_graph(checkpointer=None, store=None):
    b = StateGraph(State)
    b.add_node("d1_team", d1_team, destinations=("d2_problem",))
    b.add_node("d2_problem", d2_problem, destinations=("d3_containment", "challenger"))
    b.add_node("d4_root_cause", d4_root_cause, destinations=("challenger",))
    b.add_node("d5_action", d5_action, destinations=("d6_verify",))
    b.add_node("d6_verify", d6_verify, destinations=("d7_prevent",))
    for name, fn in [("d3_containment", d3_containment), ("approval", approval), ("wait_again", wait_again), ("approved", approved),
                     ("challenger", challenger), ("close_not_process", close_not_process), ("d7_prevent", d7_prevent),
                     ("d8_close", d8_close), ("rejected", rejected)]:
        b.add_node(name, fn)
    b.add_edge(START, "d1_team")
    b.add_edge("d3_containment", "approval")
    b.add_conditional_edges("approval", route_approval, ["d4_root_cause", "d5_action", "d8_close", "wait_again", "rejected"])
    b.add_edge("wait_again", "approval")
    b.add_conditional_edges("challenger", route_challenger, ["close_not_process", "approval", "d2_problem"])
    b.add_edge("close_not_process", END)
    b.add_edge("d7_prevent", "approval")
    b.add_edge("d8_close", END)
    b.add_edge("rejected", END)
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
    values.update(thread_id=thread_id, waiting=bool(s.interrupts),
                  needed_role=s.interrupts[0].value["needed_role"] if s.interrupts else None)
    values.setdefault("status", "")
    if s.interrupts:
        values["status"] = f"waiting: {values.get('stage')}"
    return values


def start(case_id: str) -> dict:
    thread_id = f"{case_id}-{uuid.uuid4().hex[:6]}"
    get_graph().invoke({"case_id": case_id}, {"configurable": {"thread_id": thread_id}})
    return snapshot(thread_id)


def decide(thread_id: str, action: str, role: str) -> dict:
    get_graph().invoke(Command(resume={"action": action, "role": role}), {"configurable": {"thread_id": thread_id}})
    return snapshot(thread_id)
