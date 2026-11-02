"""
report.py
=========
The weekly compliance report. Every number comes from kpis.py (code), and every
cause and action comes from investigations a HUMAN approved. The report itself
uses no LLM at all, so it can never contain invented numbers.
"""

import pandas as pd

from adherence import config, kpis, memory
from adherence.data_generator import FIRST_MONDAY

from datetime import timedelta

STATUS_LABEL = {"on_target": "on target", "miss": "missed", "major_miss": "major miss"}


def plant_overview() -> pd.DataFrame:
    """Plan vs produced and both KPIs for the whole plant, one row per week."""
    rows = []
    for week in kpis.weeks():
        t = kpis.plant_week_totals(week)
        rows.append({"week": week, "planned": t["planned"], "produced": t["produced"],
                     "gap": t["produced"] - t["planned"], "volume_pct": t["volume_pct"],
                     "schedule_pct": t["schedule_pct"], "lines_on_target": f"{t['lines_on_target']}/{t['lines_total']}"})
    return pd.DataFrame(rows)


def line_overview() -> pd.DataFrame:
    """Every line in every week (12 rows)."""
    return pd.DataFrame([kpis.line_week_kpis(line, week) for week in kpis.weeks() for line in kpis.lines()])


def build_weekly_report(week: int) -> str:
    """Markdown report for one week."""
    start = FIRST_MONDAY + timedelta(weeks=week - 1)
    total = kpis.plant_week_totals(week)
    plans = {p["line"]: p for p in reversed(memory.get_action_plans(week))}   # latest decision per line wins

    out = [f"# Weekly plan adherence report, week {week}",
           f"{config.PLANT_NAME}, {start:%d %b} to {start + timedelta(days=4):%d %b %Y}. Target: {config.TARGET_PCT:.0f} % on both KPIs.",
           "", "## Plant summary", "",
           "| Planned | Produced | Gap | Volume compliance | Schedule compliance | Lines on target |",
           "|---|---|---|---|---|---|",
           f"| {total['planned']:,} | {total['produced']:,} | {total['produced'] - total['planned']:+,} | "
           f"{total['volume_pct']} % | {total['schedule_pct']} % | {total['lines_on_target']} of {total['lines_total']} |",
           "", "## Lines", "",
           "| Line | Planned | Produced | Volume | Schedule | Status |", "|---|---|---|---|---|---|"]
    items = kpis.week_kpis(week)
    for k in items:
        out.append(f"| {k['line']} {k['line_name']} | {k['planned']:,} | {k['produced']:,} | {k['volume_pct']} % | "
                   f"{k['schedule_pct']} % | {STATUS_LABEL[k['status']]} |")

    misses = [k for k in items if k["status"] != "on_target"]
    out += ["", "## Misses and actions", ""]
    if not misses:
        out.append("All lines reached both targets. No actions needed.")
    for k in misses:
        out.append(f"### {k['line']}: volume {k['volume_pct']} %, schedule {k['schedule_pct']} %")
        if k["volume_pct"] >= config.TARGET_PCT > k["schedule_pct"]:
            out.append("Volume was on target, but the line built products that were not in the plan, so schedule compliance missed.")
        plan = plans.get(k["line"])
        if plan is None:
            cause, _ = kpis.rule_based_root_cause(k["line"], week)
            out.append(f"Not investigated yet. The loss numbers point to: {cause.replace('_', ' ')}.")
        else:
            out.append(f"Root cause ({plan['status']} by planner): {plan['cause'].replace('_', ' ')}. {plan['plan']['summary']}")
            if plan["status"] == "approved":
                for action in plan["plan"]["actions"]:
                    out.append(f"- {action['action']} ({action['owner']}, due in {action['due_in_days']} days)")
            elif plan["reviewer_note"]:
                out.append(f"Planner note: {plan['reviewer_note']}")
        out.append("")

    facts = memory.get_facts()
    if facts:
        out += ["## Known recurring patterns", ""] + [f"- {f['fact']}" for f in facts]
    return "\n".join(out)
