"""
specialists.py
==============
The bridge between the Control Tower and the four specialist projects.

Each project lives unchanged in specialists/<name>/ and is imported as a normal
Python package:  copilot (maintenance), adherence (plan), otif, sales.

For each specialist this file offers two ways to ask:
1. FACTS (code, always works, free): the specialist's own functions compute the
   numbers, e.g. otif.kpis.customer_week("Becker", 2). Nothing is recomputed here.
2. AGENT (live mode only): the specialist's own ReAct chat agent answers a question
   with its own tools. This is the "agents as tools" multi-agent pattern.
"""

import re
import sys
import time
import uuid

from tower import config

# ---------------------------------------------------------------------------
# Make the four projects importable (each one keeps its own data and storage)
# ---------------------------------------------------------------------------
for folder in ["maintenance-copilot", "plan-adherence-copilot", "otif-copilot", "sales-copilot",
               "finance-logistics-copilot", "business-functions-copilot"]:
    path = str(config.SPECIALISTS_DIR / folder)
    if path not in sys.path:
        sys.path.insert(0, path)

from adherence import kpis as plan_kpis           # noqa: E402  (import after the path setup)
from copilot.analysis import analyze_machine, list_machines  # noqa: E402
from copilot.tools import get_sensors              # noqa: E402
from fincon import analytics as fin                # noqa: E402
from enterprise import analytics as ent            # noqa: E402
from enterprise.departments import DEPARTMENTS     # noqa: E402
from enterprise.tools import ALIASES as DEPT_ALIASES  # noqa: E402
from otif import kpis as otif_kpis                 # noqa: E402
from sales import analytics as sales_analytics     # noqa: E402

LABELS = {"maintenance": "Maintenance Copilot", "plan_adherence": "Plan Adherence Copilot",
          "otif": "OTIF Copilot", "sales": "Sales Performance Copilot",
          "finance_logistics": "Finance & Logistics Copilot", "enterprise": "Business Functions Copilot"}

# ---------------------------------------------------------------------------
# Who is who (used to understand questions)
# ---------------------------------------------------------------------------
CUSTOMERS = sorted(set(otif_kpis.customers()) | set(sales_analytics.customers()))
SUPPLIERS = otif_kpis.suppliers()
REPS = sales_analytics.reps()
LINES = plan_kpis.lines()
MACHINES = list_machines(get_sensors())
CARRIERS = ["Nordlog", "SpeedTrans"]
ITEMS = sorted(fin.table("stock")["item"].unique().tolist())
COST_CENTERS = fin.cost_centers()["cost_center"].tolist()


def extract_partners(text: str) -> list[str]:
    """Find customers, suppliers, reps, lines and machines named in a question."""
    found = []
    lowered = text.lower().replace("ü", "u")
    for name in CUSTOMERS + SUPPLIERS + REPS + CARRIERS:
        key = name.lower().replace("ü", "u").split()[0]
        if re.search(rf"\b{re.escape(key)}", lowered):
            found.append(name)
    for word, dept in DEPT_ALIASES.items():      # departments: "marketing", "R&D", "safety", ...
        name = DEPARTMENTS[dept]["name"]
        pattern = r"\bit\b(?= department| team| systems)|\bphishing\b" if word == "it" else rf"\b{re.escape(word)}\b"
        if word not in ("service", "health") and re.search(pattern, lowered) and name not in found:
            found.append(name)
    for item in ITEMS:      # stock items like P-B, SB-12-SET, C-12
        if re.search(rf"\b{re.escape(item.lower())}\b", lowered) and item not in found:
            found.append(item)
    for match in re.findall(r"\bm-?0?(\d)\b", lowered):
        machine = f"M-{int(match):02d}"
        if machine in MACHINES and machine not in found:
            found.append(machine)
    for match in re.findall(r"\b(?:l|line\s*)(\d)\b", lowered):
        line = f"L{match}"
        if line in LINES and line not in found:
            found.append(line)
    return found


def _simulate_latency() -> None:
    """Only for the parallel-vs-sequential evaluation (see config.SIMULATED_LATENCY)."""
    if config.SIMULATED_LATENCY > 0:
        time.sleep(config.SIMULATED_LATENCY)


# ===========================================================================
# FACTS per specialist (code only)
# ===========================================================================

def maintenance_facts(partners: list[str]) -> list[str]:
    sensors = get_sensors()
    findings = [analyze_machine(sensors, m, up_to_day=30) for m in MACHINES]
    machines = [m for m in partners if m in MACHINES] or [f.machine_id for f in findings if f.severity != "normal"]
    counts = {s: sum(1 for f in findings if f.severity == s) for s in ("normal", "warning", "critical")}
    facts = [f"Fleet on the latest day: {counts['normal']} normal, {counts['warning']} warning, {counts['critical']} critical."]
    for f in findings:
        if f.machine_id in machines:
            facts.append(f"{f.machine_id} ({f.machine_type}): {f.severity}, main sensor {f.main_sensor} "
                         f"(|z| = {f.max_abs_z}), rule-based fault: {f.suspected_fault.replace('_', ' ')}, code {f.error_code}.")
    return facts


def plan_facts(partners: list[str]) -> list[str]:
    lines = [p for p in partners if p in LINES]
    facts = []
    for week in plan_kpis.weeks():
        for k in plan_kpis.week_kpis(week):
            if k["status"] == "on_target" or (lines and k["line"] not in lines):
                continue
            cause, buckets = plan_kpis.rule_based_root_cause(k["line"], week)
            facts.append(f"{k['line']} week {week}: volume {k['volume_pct']} %, schedule {k['schedule_pct']} % "
                         f"({k['status']}), biggest loss: {cause.replace('_', ' ')} ({buckets[cause]} units).")
    return facts or ["All selected lines reached both KPIs in every week."]


def otif_facts(partners: list[str]) -> list[str]:
    customers = [p for p in partners if p in otif_kpis.customers()]
    suppliers = [p for p in partners if p in SUPPLIERS]
    facts = []
    for week in otif_kpis.weeks():
        for c in otif_kpis.outbound_week(week):
            if c["status"] == "on_target" or (customers and c["customer"] not in customers) or (suppliers and not customers):
                continue
            cause, _ = otif_kpis.rule_based_outbound_cause(c["customer"], week)
            facts.append(f"Customer {c['customer']} week {week}: OTIF {c['otif_pct']} % (on time {c['on_time_pct']} %, "
                         f"in full {c['in_full_pct']} %), cause: {cause.replace('_', ' ')}.")
    for supplier in (suppliers or ([] if customers else SUPPLIERS)):
        s = otif_kpis.supplier_scorecard(supplier)
        if s["level"] != "on_target":
            cause, _ = otif_kpis.rule_based_inbound_cause(supplier)
            facts.append(f"Supplier {supplier}: OTIF {s['otif_pct']} %, {s['level'].replace('_', ' ')}, "
                         f"cause: {cause.replace('_', ' ')}, penalty {s['penalty_eur']:.2f} EUR.")
    return facts or ["The selected customers and suppliers were on target."]


def sales_facts(partners: list[str]) -> list[str]:
    customers = [p for p in partners if p in sales_analytics.customers()]
    reps = [p for p in partners if p in REPS]
    month = sales_analytics.months()[-1]
    facts = []
    for c in sales_analytics.month_customers(month):
        if (customers and c["customer"] not in customers) or (not customers and (reps or c["status"] == "on_budget")):
            continue
        driver, direction, _ = sales_analytics.rule_based_driver(c["customer"], month)
        facts.append(f"{c['customer']} {c['month_name']}: {c['var_eur']:+,.0f} EUR ({c['var_pct']:+.1f} %) vs budget; "
                     f"price {c['price_effect']:+,.0f}, volume {c['volume_effect']:+,.0f}, mix {c['mix_effect']:+,.0f}; "
                     f"main driver {driver} ({direction}).")
    for rep in reps:
        a = sales_analytics.rep_accuracy(rep)
        facts.append(f"Rep {rep}: forecast bias {a['bias_pct']:+.1f} %, WAPE {a['wape_pct']} %, {a['pattern'].replace('_', ' ')}.")
    return facts or ["The selected customers were on budget."]


def finance_facts(partners: list[str]) -> list[str]:
    """Finance, controlling, stock and pallets (from the Finance & Logistics copilot's own code)."""
    r = fin.receivables(4)
    facts = [f"Receivables 30 Oct: open {r['open_eur']:,.0f} EUR, overdue {r['overdue_eur']:,.0f} EUR "
             f"({r['overdue_pct']} %), DSO {r['dso_days']} days."]
    for c in r["customers"]:
        if c["customer"] in partners or (not partners and c["overdue_eur"] > 20_000):
            facts.append(f"{c['customer']}: open {c['open_eur']:,.0f} EUR, overdue {c['overdue_eur']:,.0f} EUR"
                         + (f", disputed {c['disputed_eur']:,.0f} EUR" if c["disputed_eur"] else "") + ".")
    p = fin.pnl()
    facts.append(f"October EBIT {p['ebit_actual']:,.0f} EUR vs budget {p['ebit_budget']:,.0f} EUR ({p['ebit_vs_budget_pct']:+.1f} %).")
    for row in fin.cost_centers().to_dict("records"):
        if row["status"] == "over_budget":
            facts.append(f"Cost centre {row['cost_center']}: {row['var_pct']:+.1f} % over budget ({row['reason']}).")
    for w in fin.config.WEEKS:
        for row in fin.stock_status(w).to_dict("records"):
            if row["status"] != "ok" and (not partners or row["item"] in partners or w == 4):
                facts.append(f"Stock {row['item']} week {w}: {row['status'].replace('_', ' ')} "
                             f"({row['coverage_weeks']} weeks cover, {row['on_hand']} on hand).")
    for row in fin.pallet_accounts(4).to_dict("records"):
        if row["status"] == "over_limit" or row["partner"] in partners:
            facts.append(f"Pallets {row['partner']}: {row['balance']} open ({row['status'].replace('_', ' ')}). {row['note']}")
    return facts


def enterprise_facts(partners: list[str]) -> list[str]:
    """Marketing, R&D, Quality, HR, Safety, Energy, Procurement, Customer Service, IT."""
    named = [d for d, spec in DEPARTMENTS.items() if spec["name"] in partners]
    facts = []
    for dept in named or ent.departments():
        s = ent.department_score(dept, 4)
        if named or s["light"] == "red":
            facts.append(f"{s['name']}: score {s['score']} ({s['light']}), {s['detail']}.")
            if named:
                facts += [f"  {n}" for n in ent.notes(dept)]
    return facts or ["All business functions are green or amber."]


FACTS = {"maintenance": maintenance_facts, "plan_adherence": plan_facts, "otif": otif_facts, "sales": sales_facts,
         "finance_logistics": finance_facts, "enterprise": enterprise_facts}


# ===========================================================================
# AGENTS per specialist (live mode)
# ===========================================================================
_AGENTS: dict = {}


def _specialist_agent(name: str):
    """Build each specialist's own chat agent once (None in demo mode)."""
    if name not in _AGENTS:
        if name == "maintenance":
            from copilot.assistant import build_assistant
            _AGENTS[name] = build_assistant()
        elif name == "plan_adherence":
            from adherence.agents import build_chat_agent
            _AGENTS[name] = build_chat_agent()
        elif name == "otif":
            from otif.agents import build_chat_agent
            _AGENTS[name] = build_chat_agent()
        elif name == "finance_logistics":
            from fincon.agents import build_chat_agent
            _AGENTS[name] = build_chat_agent()
        elif name == "enterprise":
            from enterprise.agents import build_chat_agent
            _AGENTS[name] = build_chat_agent()
        else:
            from sales.agents import build_chat_agent
            _AGENTS[name] = build_chat_agent()
    return _AGENTS[name]


def ask_specialist_agent(name: str, question: str) -> str | None:
    """Ask the specialist's own agent. Each call gets a fresh thread."""
    agent = _specialist_agent(name)
    if agent is None:
        return None
    thread = f"tower-{uuid.uuid4().hex[:8]}"
    if name == "maintenance":
        from copilot.assistant import ask
        return ask(agent, question, thread, day=30)["answer"]
    module = {"plan_adherence": "adherence", "otif": "otif", "sales": "sales", "finance_logistics": "fincon", "enterprise": "enterprise"}[name]
    ask = __import__(f"{module}.agents", fromlist=["ask"]).ask
    return ask(agent, question, thread)["answer"]


def consult(name: str, question: str, partners: list[str]) -> dict:
    """One specialist's contribution: code facts always, plus its agent's answer in live mode."""
    _simulate_latency()
    facts = FACTS[name](partners)
    answer = None if config.DEMO_MODE else ask_specialist_agent(name, question)
    return {"specialist": name, "label": LABELS[name], "facts": facts, "agent_answer": answer}


# ===========================================================================
# The cockpit: one number set for all four areas
# ===========================================================================
def kpi_snapshot() -> dict:
    sensors = get_sensors()
    severities = [analyze_machine(sensors, m, up_to_day=30).severity for m in MACHINES]
    plan_weeks = [plan_kpis.plant_week_totals(w) for w in plan_kpis.weeks()]
    lines = otif_kpis.outbound_scored()
    receipts = otif_kpis.inbound_scored()
    month = sales_analytics.months()[-1]
    sales_month, sales_ytd = sales_analytics.month_total(month), sales_analytics.ytd_total(month)
    return {
        "maintenance": {"machines": len(MACHINES), "critical": severities.count("critical"),
                        "warning": severities.count("warning"), "normal": severities.count("normal")},
        "plan_adherence": {"volume_pct": round(sum(w["produced"] for w in plan_weeks) / sum(w["planned"] for w in plan_weeks) * 100, 1),
                           "schedule_pct_by_week": [w["schedule_pct"] for w in plan_weeks],
                           "line_weeks_on_target": sum(w["lines_on_target"] for w in plan_weeks),
                           "line_weeks_total": sum(w["lines_total"] for w in plan_weeks)},
        "otif": {"customer_otif_pct": round(float(lines["otif"].mean()) * 100, 2),
                 "supplier_otif_pct": round(float(receipts["otif"].mean()) * 100, 2),
                 "penalties_eur": round(float(receipts["penalty_eur"].sum()), 2)},
        "sales": {"month": sales_month["month_name"], "var_pct": sales_month["var_pct"], "var_eur": sales_month["var_eur"],
                  "ytd_var_pct": sales_ytd["var_pct"], "ytd_vs_ly_pct": sales_ytd["var_ly_pct"]},
        "finance": {**{k: fin.receivables(4)[k] for k in ("open_eur", "overdue_eur", "overdue_pct", "dso_days")},
                    **{k: fin.pnl()[k] for k in ("ebit_actual", "ebit_budget", "ebit_vs_budget_pct")}},
        "stock": {k: fin.stock_summary(4)[k] for k in ("items", "ok", "value_eur", "excess_value_eur")},
        "enterprise": {d: ent.department_score(d, 4)["score"] for d in ent.departments()},
        "pallets": {"open_total": int(fin.pallet_accounts(4)["balance"].sum()),
                    "over_limit": int((fin.pallet_accounts(4)["status"] == "over_limit").sum())},
    }


# Control Tower 4.1: register the five newer specialists (see specialists_plus.py)
from tower import specialists_plus  # noqa: E402

specialists_plus.register()
