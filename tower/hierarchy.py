"""
hierarchy.py
============
The COMPANY REVIEW: a HIERARCHICAL multi-agent team (the third multi-agent pattern).

    CEO ─┬─ Operations lead ──── Maintenance, Production, Quality, Health & Safety, Energy
         ├─ Supply chain lead ── Deliveries, Procurement, Stock, Pallets
         ├─ Commercial lead ──── Sales, Marketing, Customer Service
         └─ Corporate lead ───── Finance, HR, IT, R&D

How it is built in LangGraph:
- The CEO graph sends ONE task per division (Send) to a DIVISION SUBGRAPH.
- Each division subgraph sends ONE task per department (Send again, nested) to a
  department worker, then its division lead combines the reports.
- So 16 department workers run in parallel inside 4 parallel division teams.
- Reports flow back up through reducers (operator.add) at both levels.
- The CEO ranks the priorities (code rules), writes a summary (LLM in live mode),
  and pauses for human approval (interrupt) before any action is logged.

Department workers: code facts always; in live mode also the department's OWN agent
(business functions: least-privilege department agents; core areas: the copilot's agent).
"""

import operator
import uuid
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, Send, interrupt

from tower import config, memory
from tower.checkpoints import get_checkpointer
from tower.health import AREA_LABELS, DIVISION_LABELS, area_scores, overall
from tower.llm import get_chat_model
from tower.specialists import DEPARTMENTS, _simulate_latency, ask_specialist_agent
from tower.warnings import all_warnings

CORE_COPILOT = {"machines": "maintenance", "production": "plan_adherence", "deliveries": "otif", "sales": "sales",
                "finance": "finance_logistics", "stock": "finance_logistics", "pallets": "finance_logistics",
                "it_security": "cyber", "supplier_risk": "scrt", "quality_eng": "qse", "order_to_cash": "o2c",
                "p2p": "procs", "sop": "procs", "service_desk": "procs", "people": "procs",
                "service_resolution": "csr", "treasury": "treasury", "esg_reporting": "esg",
                "legal": "legal", "tax": "tax", "engineering": "plm", "energy_cost": "energy", "strategy": "strategy"}
CORE_ACTIONS = {
    "machines": ("Plan repairs for the critical machines before the next production peak", "maintenance manager"),
    "production": ("Route every rush order through production planning", "production planner"),
    "deliveries": ("Daily OTIF review for key customers until back on target", "logistics manager"),
    "sales": ("Sales director calls Fischer this week", "sales director"),
    "finance": ("Settle the Becker dispute to release the blocked cash", "CFO"),
    "stock": ("Reduce P-B and P-G production until coverage is below 6 weeks", "production planner"),
    "pallets": ("Claim Nordlog's open pallets", "logistics manager"),
    "it_security": ("Contain the open incidents and test every backup", "CISO"),
    "supplier_risk": ("Close the time-to-survive gaps of the red suppliers", "head of purchasing"),
    "quality_eng": ("Change the L2 insert and recall the 450 housings", "quality manager"),
    "order_to_cash": ("Enforce the discount approval; rush orders only with a surcharge", "sales director"),
    "p2p": ("Block the duplicate invoice and fix the three-way match exceptions", "accounts payable lead"),
    "sop": ("Add a January shift on L3 or move volume", "production planner"),
    "service_desk": ("Let the agent answer order-status tickets", "customer service lead"),
    "people": ("Cut night-shift overtime on L3 and talk to the team", "HR manager"),
    "service_resolution": ("Approve the waiting credit; let the agent answer routine tickets", "service lead"),
    "treasury": ("Draw on the credit line for week 8 or move the machine purchase", "CFO"),
    "esg_reporting": ("Fix the data-quality issues and withdraw the '100 % green' claim", "sustainability manager"),
    "legal": ("Cancel or renegotiate the Nordlog contract before 15 November", "legal counsel"),
    "tax": ("Correct the VAT on the Vogel and Dupont invoices; file the October return", "tax manager"),
    "engineering": ("Approve ECR-302 and stop building the old housing revision", "engineering lead"),
    "energy_cost": ("Move the furnace, compressor and EV charging to cheaper hours", "energy manager"),
    "strategy": ("Review the off-track key results in the next management meeting", "CEO"),
}
SAFETY_FIRST = "ehs"     # company rule: a red Health & Safety department is always priority number one
MAX_PRIORITIES = 3


# ===========================================================================
# Level 3: department worker
# ===========================================================================
class DepartmentTask(TypedDict):
    department: str
    week: int


def department_worker(task: DepartmentTask) -> dict:
    _simulate_latency()
    dept, week = task["department"], task["week"]
    s = area_scores(week)[dept]
    warns = [w["title"] for w in all_warnings() if w["area"] == dept]
    answer = None
    if not config.DEMO_MODE:
        if dept in DEPARTMENTS:
            from enterprise.agents import ask, build_department_agent
            answer = ask(build_department_agent(dept), f"Report on your department for week {week}.")["answer"]
        else:
            answer = ask_specialist_agent(CORE_COPILOT[dept], f"Give a 4-sentence status of {AREA_LABELS[dept]} for October.")
    report = {"department": dept, "label": AREA_LABELS[dept], "score": s["score"], "light": s["light"],
              "detail": s["detail"], "warnings": warns, "agent_answer": answer}
    return {"department_reports": [report], "audit_log": [f"{AREA_LABELS[dept]}: {s['score']:.0f} ({s['light']}), {len(warns)} warning(s)"]}


# ===========================================================================
# Level 2: division team (a SUBGRAPH with its own fan-out)
# ===========================================================================
class DivisionInput(TypedDict):
    division: str
    week: int


class DivisionOutput(TypedDict):
    division_reports: list[dict]
    audit_log: list[str]


class DivisionState(TypedDict):
    division: str
    week: int
    department_reports: Annotated[list[dict], operator.add]
    division_reports: Annotated[list[dict], operator.add]
    audit_log: Annotated[list[str], operator.add]


def assign_departments(state: DivisionState) -> list[Send]:
    return [Send("department_worker", {"department": d, "week": state["week"]}) for d in config.DIVISIONS[state["division"]]]


def division_lead(state: DivisionState) -> dict:
    reports = sorted(state["department_reports"], key=lambda r: r["score"])
    score = round(sum(r["score"] for r in reports) / len(reports), 1)
    red = [r["label"] for r in reports if r["light"] == "red"]
    llm = get_chat_model("cheap")
    if llm is None:
        summary = (f"{DIVISION_LABELS[state['division']]} scores {score:.0f}. "
                   + (f"In the red: {', '.join(red)}. " if red else "No department in the red. ")
                   + f"Weakest: {reports[0]['label']} ({reports[0]['detail']}).")
    else:
        summary = str(llm.invoke(f"You lead the {DIVISION_LABELS[state['division']]} division. Summarise for the CEO in 3 "
                                 f"sentences, using only these numbers:\n{reports}").content)
    report = {"division": state["division"], "label": DIVISION_LABELS[state["division"]], "score": score,
              "departments": reports, "red": red, "summary": summary}
    return {"division_reports": [report], "audit_log": [f"{DIVISION_LABELS[state['division']]} lead: {score:.0f}, red: {red or 'none'}"]}


def build_division_team():
    builder = StateGraph(DivisionState, input_schema=DivisionInput, output_schema=DivisionOutput)
    builder.add_node("lead_assigns", lambda state: {})
    builder.add_node("department_worker", department_worker)
    builder.add_node("division_lead", division_lead)
    builder.add_edge(START, "lead_assigns")
    builder.add_conditional_edges("lead_assigns", assign_departments, ["department_worker"])
    builder.add_edge("department_worker", "division_lead")
    builder.add_edge("division_lead", END)
    return builder.compile()


# ===========================================================================
# Level 1: CEO
# ===========================================================================
class ReviewInput(TypedDict):
    week: int


class ReviewState(TypedDict):
    week: int
    division_reports: Annotated[list[dict], operator.add]
    priorities: list[dict]
    summary: str
    decision: dict
    status: str
    audit_log: Annotated[list[str], operator.add]


def assign_divisions(state: ReviewState) -> list[Send]:
    return [Send("division_team", {"division": d, "week": state["week"]}) for d in config.DIVISIONS]


def rank_priorities(reports: list[dict]) -> list[dict]:
    """CODE rule: red departments, lowest score first, but a red Health & Safety always comes first."""
    departments = [d for r in reports for d in r["departments"] if d["light"] == "red"]
    departments.sort(key=lambda d: (d["department"] != SAFETY_FIRST, d["score"]))
    priorities = []
    for d in departments[:MAX_PRIORITIES]:
        if d["department"] in DEPARTMENTS:
            spec = DEPARTMENTS[d["department"]]
            action, owner = spec["playbook"][0], spec["owner"]
        else:
            action, owner = CORE_ACTIONS[d["department"]]
        priorities.append({"department": d["department"], "label": d["label"], "score": d["score"], "why": d["detail"],
                           "warnings": d["warnings"][:3], "action": action, "owner": owner})
    return priorities


def ceo(state: ReviewState) -> dict:
    reports = sorted(state["division_reports"], key=lambda r: r["score"])
    priorities = rank_priorities(reports)
    health = overall(state["week"])
    llm = get_chat_model("strong")
    if llm is None:
        summary = (f"Company health {health['score']:.0f} ({health['light']}). Weakest division: {reports[0]['label']} "
                   f"({reports[0]['score']:.0f}). Priorities: " + "; ".join(f"{p['label']}: {p['action']}" for p in priorities) + ".")
    else:
        summary = str(llm.invoke("You are the CEO. In 4 sentences, using only these numbers, tell the management team "
                                 f"what matters most.\nHealth: {health['score']}\nDivisions: "
                                 f"{[(r['label'], r['score'], r['summary']) for r in reports]}\nPriorities: {priorities}").content)
    return {"priorities": priorities, "summary": summary,
            "audit_log": [f"CEO: health {health['score']:.0f}, {len(priorities)} priorities "
                          f"({', '.join(p['label'] for p in priorities)})"]}


def approval(state: ReviewState) -> dict:
    decision = interrupt({"priorities": state["priorities"], "summary": state["summary"]})
    return {"decision": decision, "audit_log": [f"management decision: {decision.get('action')}"]}


def save(state: ReviewState) -> dict:
    if state["decision"].get("action") == "approve":
        for p in state["priorities"]:
            memory.add_to_outbox("review", p["owner"], p["action"], f"From: company review ({p['label']}, score {p['score']:.0f})")
        return {"status": "approved", "audit_log": [f"{len(state['priorities'])} priority actions added to the action log"]}
    return {"status": "rejected", "audit_log": ["priorities rejected: nothing logged"]}


def build_review_graph(checkpointer=None):
    builder = StateGraph(ReviewState, input_schema=ReviewInput)
    builder.add_node("ceo_assigns", lambda state: {})
    builder.add_node("division_team", build_division_team())
    builder.add_node("ceo", ceo)
    builder.add_node("approval", approval)
    builder.add_node("save", save)
    builder.add_edge(START, "ceo_assigns")
    builder.add_conditional_edges("ceo_assigns", assign_divisions, ["division_team"])
    builder.add_edge("division_team", "ceo")
    builder.add_edge("ceo", "approval")
    builder.add_edge("approval", "save")
    builder.add_edge("save", END)
    return builder.compile(checkpointer=checkpointer or get_checkpointer())


_GRAPH = None


def get_graph():
    global _GRAPH
    if _GRAPH is None:
        _GRAPH = build_review_graph()
    return _GRAPH


def run_review(week: int = 4) -> dict:
    thread_id = f"review-{uuid.uuid4().hex[:8]}"
    graph = get_graph()
    graph.invoke({"week": week}, {"configurable": {"thread_id": thread_id}})
    values = graph.get_state({"configurable": {"thread_id": thread_id}}).values
    return {"thread_id": thread_id, "divisions": sorted(values["division_reports"], key=lambda r: r["score"]),
            "priorities": values["priorities"], "summary": values["summary"], "audit_log": values["audit_log"]}


def resume_review(thread_id: str, action: str) -> dict:
    return get_graph().invoke(Command(resume={"action": action}), {"configurable": {"thread_id": thread_id}})
