"""
report.py
=========
The Control Tower brief: one page across all 16 departments. Code only, no LLM.
"""

from tower import causal_map, memory
from tower.health import AREA_LABELS, AREAS, DIVISION_LABELS, biggest_movers, overall, trend
from tower.specialists import LABELS, fin, kpi_snapshot
from tower.warnings import all_warnings

LIGHT = {"green": "🟢", "amber": "🟠", "red": "🔴"}
KIND_LABEL = {"revenue": "revenue", "cost": "extra cost", "cash": "cash blocked", "stock": "cash tied in stock", "pallets": "pallets open"}


def build_brief() -> str:
    s, h = kpi_snapshot(), overall(4)
    out = ["# Werk Nord Control Tower brief, October 2026", "",
           f"## Company health: {LIGHT[h['light']]} {h['score']} / 100", "",
           "Overall by week: " + " → ".join(f"W{t['week']} {t['overall']}" for t in trend()), "",
           "Divisions: " + "; ".join(f"{DIVISION_LABELS[d]} {LIGHT[v['light']]} {v['score']}" for d, v in h["divisions"].items()), "",
           "| Department | Score | Detail |", "|---|---|---|"]
    out += [f"| {AREA_LABELS[a]} | {LIGHT[h['areas'][a]['light']]} {h['areas'][a]['score']} | {h['areas'][a]['detail']} |" for a in AREAS]
    falls = [m for m in biggest_movers() if m["change"] < 0][:3]
    out += ["", "Biggest falls since week 1: " + "; ".join(f"{AREA_LABELS[m['area']]} {m['from']} → {m['to']}" for m in falls), ""]

    warnings = all_warnings()
    out += ["## Early warnings", "", "| Severity | Warning | Evidence | First signal | Action |", "|---|---|---|---|---|"]
    out += [f"| {w['severity']} | {w['title']} | {w['evidence']} | {w['first_signal']} | {w['action']} ({w['owner']}) |" for w in warnings]

    p = fin.pnl()
    out += ["", "## Finance and controlling", "",
            f"- EBIT October **{p['ebit_actual']:,.0f} EUR** vs budget {p['ebit_budget']:,.0f} EUR ({p['ebit_vs_budget_pct']:+.1f} %), "
            f"margin {p['ebit_margin_actual_pct']} % vs {p['ebit_margin_budget_pct']} %",
            f"- Receivables {s['finance']['open_eur']:,.0f} EUR open, {s['finance']['overdue_eur']:,.0f} EUR overdue "
            f"({s['finance']['overdue_pct']} %), DSO {s['finance']['dso_days']} days"]
    out += [f"- {row['cost_center']}: {row['var_pct']:+.1f} % vs budget ({row['reason']})"
            for row in fin.cost_centers().to_dict("records") if row["status"] == "over_budget"]
    out += [f"- Stock: {s['stock']['ok']} of {s['stock']['items']} items ok, excess stock worth {s['stock']['excess_value_eur']:,.0f} EUR",
            f"- Pallets: {s['pallets']['open_total']} open, {s['pallets']['over_limit']} carrier over the limit", ""]

    out += ["## Verified cause chains", ""]
    for c in causal_map.CHAINS:
        r = causal_map.chain_report(c)
        money = ", ".join(f"{KIND_LABEL[k]} {v:+,.0f} EUR" for k, v in r["impacts"].items())
        out.append(f"### {r['title']}  ({'✅ verified' if r['verified'] else '⚠️ not verified'}; {money})")
        out += [f"{n}. **{e['title']}** ({LABELS[e['specialist']]}): {e['evidence']}" for n, e in enumerate(r["events"], start=1)]
        out.append("")
    in_chains = {e for c in causal_map.CHAINS for e in c.event_ids}
    out += ["## Separate issues (no cross-copilot effect found)", ""]
    out += [f"- {e.title} ({LABELS[e.specialist]}): {e.evidence}" for e in causal_map.events().values() if e.id not in in_chains]
    actions = memory.get_outbox()
    out += ["", "## Approved actions", ""]
    out += [f"- {a['subject']} (owner: {a['partner']}, area: {LABELS.get(a['direction'], a['direction'])})" for a in actions] or \
        ["None yet. Ask a question on the Investigate page and approve the proposed actions."]
    return "\n".join(out)
