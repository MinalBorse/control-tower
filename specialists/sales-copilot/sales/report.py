"""
report.py
=========
The monthly sales report, built by CODE only (no LLM, so no invented numbers).
Commentaries and coaching notes appear ONLY after a human approved them.
"""

import pandas as pd

from sales import analytics, config, memory

STATUS = {"on_budget": "🟢 on budget", "investigate": "🟠 explain", "escalate": "🔴 management summary",
          "accurate": "🟢 accurate", "over_forecasting": "🟠 too high", "under_forecasting": "🟠 too low",
          "volatile": "🟠 volatile"}


def monthly_overview() -> pd.DataFrame:
    rows = []
    for m in analytics.months():
        t = analytics.month_total(m)
        rows.append({"month": t["month_name"], "budget": t["budget_rev"], "actual": t["actual_rev"], "last_year": t["ly_rev"],
                     "var_eur": t["var_eur"], "var_pct": t["var_pct"], "var_ly_pct": t["var_ly_pct"],
                     "customers_to_explain": t["customers_flagged"]})
    return pd.DataFrame(rows)


def build_monthly_report(month: int) -> str:
    t, ytd = analytics.month_total(month), analytics.ytd_total(month)
    approved = {(d["partner"], d["week"]): d for d in reversed(memory.get_decisions()) if d["status"] == "approved"}
    out = [f"# Sales report, {t['month_name']} {config.ANALYSIS_YEAR}", "",
           "## Summary", "",
           "| | Budget | Actual | Variance | Last year | vs last year |", "|---|---|---|---|---|---|",
           f"| {t['month_name']} | {t['budget_rev']:,.0f} | {t['actual_rev']:,.0f} | {t['var_eur']:+,.0f} ({t['var_pct']:+.1f} %) | "
           f"{t['ly_rev']:,.0f} | {t['var_ly_pct']:+.1f} % |",
           f"| Year to date | {ytd['budget_rev']:,.0f} | {ytd['actual_rev']:,.0f} | {ytd['var_eur']:+,.0f} ({ytd['var_pct']:+.1f} %) | "
           f"{ytd['ly_rev']:,.0f} | {ytd['var_ly_pct']:+.1f} % |", "",
           f"**Variance bridge {t['month_name']}:** price {t['price_effect']:+,.0f} EUR, volume {t['volume_effect']:+,.0f} EUR, "
           f"mix {t['mix_effect']:+,.0f} EUR.", "",
           "## Customers", "", "| Customer | Budget | Actual | Variance | Price | Volume | Mix | Status |", "|---|---|---|---|---|---|---|---|"]
    flagged = []
    for c in analytics.month_customers(month):
        out.append(f"| {c['customer']} | {c['budget_rev']:,.0f} | {c['actual_rev']:,.0f} | {c['var_pct']:+.1f} % | "
                   f"{c['price_effect']:+,.0f} | {c['volume_effect']:+,.0f} | {c['mix_effect']:+,.0f} | {STATUS[c['status']]} |")
        if c["status"] != "on_budget":
            flagged.append(c)
    out += ["", "## Commentary", ""]
    for c in sorted(flagged, key=lambda c: -abs(c["var_eur"])):
        decision = approved.get((c["customer"], month))
        out.append(f"### {c['customer']} ({c['var_pct']:+.1f} %)")
        if decision:
            out.append(decision["content"]["commentary"])
            out += [f"- {a['action']} ({a['owner']}, {a['due_in_days']} days)" for a in decision["content"]["actions"]]
        else:
            driver, direction, _ = analytics.rule_based_driver(c["customer"], month)
            out.append(f"*Commentary not approved yet. Main effect by the numbers: {driver} ({direction}).*")
        out.append("")
    out += ["## Forecast accuracy (Jan-Oct)", "", "| Rep | WAPE | Bias | Pattern | Correction factor |", "|---|---|---|---|---|"]
    for rep in analytics.reps():
        a = analytics.rep_accuracy(rep)
        out.append(f"| {rep} ({a['region']}) | {a['wape_pct']} % | {a['bias_pct']:+.1f} % | {STATUS[a['pattern']]} | {a['correction_factor']} |")
        note = approved.get((rep, 0))
        if note:
            out.append(f"| | *{note['content']['summary']} {note['content']['correction']}* | | | |")
    facts = memory.get_facts()
    if facts:
        out += ["", "## Known recurring patterns", ""] + [f"- {f['fact']}" for f in facts]
    return "\n".join(out)
