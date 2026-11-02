"""
report.py
=========
Two reports, built by CODE only (no LLM, so no invented numbers):
    build_customer_report(week)  -> outbound OTIF for one week
    build_supplier_report()      -> inbound supplier scorecards for the month
Causes and actions come from decisions a human approved.
"""

import pandas as pd

from otif import config, kpis, memory

STATUS = {"on_target": "🟢 on target", "miss": "🟠 missed", "escalate": "🔴 escalated",
          "improvement_request": "🟠 improvement request", "formal_warning": "🔴 formal warning"}


def outbound_overview() -> pd.DataFrame:
    return pd.DataFrame([{k: v for k, v in kpis.outbound_week_totals(w).items()} for w in kpis.weeks()])


def customer_matrix() -> pd.DataFrame:
    """Customers as rows, weeks as columns, OTIF % in the cells."""
    return pd.DataFrame({f"W{w}": {c: kpis.customer_week(c, w)["otif_pct"] for c in kpis.customers()} for w in kpis.weeks()})


def supplier_overview() -> pd.DataFrame:
    return pd.DataFrame([kpis.supplier_scorecard(s) for s in kpis.suppliers()])


def _latest(direction: str) -> dict:
    latest = {}
    for d in reversed(memory.get_decisions(direction)):
        latest[(d["partner"], d["week"])] = d
    return latest


def build_customer_report(week: int) -> str:
    t = kpis.outbound_week_totals(week)
    decisions = _latest("outbound")
    out = [f"# Customer OTIF report, week {week}", "",
           f"All customers: **{t['otif_pct']} % OTIF** ({t['otif_lines']} of {t['lines']} lines), on time {t['on_time_pct']} %, "
           f"in full {t['in_full_pct']} %. Units ordered {t['units_ordered']:,}, delivered {t['units_delivered']:,}. "
           f"{t['customers_on_target']} of {t['customers_total']} customers reached the {config.CUSTOMER_TARGET_PCT:.0f} % target.",
           "", "| Customer | Lines | Failed | OTIF | On time | In full | Status |", "|---|---|---|---|---|---|---|"]
    misses = []
    for c in kpis.outbound_week(week):
        out.append(f"| {c['customer']}{' (key)' if c['key_customer'] else ''} | {c['lines']} | {c['failed_lines']} | "
                   f"{c['otif_pct']} % | {c['on_time_pct']} % | {c['in_full_pct']} % | {STATUS[c['status']]} |")
        if c["status"] != "on_target":
            misses.append(c)
    out += ["", "## Misses and actions", ""]
    if not misses:
        out.append("Every customer reached the target.")
    for c in misses:
        decision = decisions.get((c["customer"], week))
        out.append(f"### {c['customer']}: {c['otif_pct']} % OTIF")
        if decision is None:
            out.append(f"Not investigated yet. The failed lines point to: {kpis.rule_based_outbound_cause(c['customer'], week)[0].replace('_', ' ')}.")
        else:
            out.append(f"Cause ({decision['status']}): {decision['cause'].replace('_', ' ')}. {decision['content']['summary']}")
            if decision["status"] == "approved":
                out += [f"- {a['action']} ({a['owner']}, {a['due_in_days']} days)" for a in decision["content"]["actions"]]
        out.append("")
    return "\n".join(out)


def build_supplier_report() -> str:
    decisions = _latest("inbound")
    out = ["# Supplier OTIF report, October 2026 (weeks 1-4)", "",
           "| Supplier | Deliveries | Failed | OTIF | On time | In full | Avg days late | Penalty | Level |",
           "|---|---|---|---|---|---|---|---|---|"]
    for s in kpis.suppliers():
        sc = kpis.supplier_scorecard(s)
        out.append(f"| {s} | {sc['deliveries']} | {sc['failed_deliveries']} | {sc['otif_pct']} % | {sc['on_time_pct']} % | "
                   f"{sc['in_full_pct']} % | {sc['avg_days_late']} | {sc['penalty_eur']:.2f} EUR | {STATUS[sc['level']]} |")
    out += ["", "## Escalations", ""]
    for s in kpis.suppliers():
        sc = kpis.supplier_scorecard(s)
        if sc["level"] == "on_target":
            continue
        decision = decisions.get((s, 0))
        state = "not sent yet" if decision is None else f"{decision['status']}: \"{decision['content']['subject']}\""
        out.append(f"- **{s}**: {kpis.rule_based_inbound_cause(s)[0].replace('_', ' ')}, {state}")
    facts = memory.get_facts()
    if facts:
        out += ["", "## Known recurring patterns", ""] + [f"- {f['fact']}" for f in facts]
    return "\n".join(out)
