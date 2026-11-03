"""
platform.py
===========
Three platform features of Control Tower 4.1 (code only).

1. WHAT-IF: "what if this event had never happened?" We remove one event from a verified chain and walk the
   links from causes to effects. Most effects need ONE cause (OR); some need ALL of them (AND, e.g. a gap needs
   a single source AND a typhoon); a few are only PARTLY avoided (a working backup turns a 12 h rebuild into a 4 h
   restore). Money avoided = the money effects that would not have happened. Gains count too: if the rush
   order had gone through planning, the Hartmann revenue would also have been different.
2. ACTION FOLLOW-UP: did an approved action really fix its KPI? We compare the KPI before and after.
   Where a copilot has real before/after data (the CAPA tests of the Quality Center) we use it; otherwise the
   November readings below are SIMULATED for the demo and labelled as such.
3. MORNING BRIEFING: only what is NEW since the last briefing: warnings, risks above appetite, findings,
   decisions waiting. The last briefing is stored as a small JSON file, so the next one can compare.
"""

import json
from datetime import date

import networkx as nx
import pandas as pd

from tower import causal_map, config

SNAPSHOT = config.STORAGE_DIR / "briefing_snapshot.json"


# ---------------------------------------------------------------------------
# 1. What-if
# ---------------------------------------------------------------------------
# Effects that need ALL their causes at once (AND). Without this rule, an effect would still happen if ANY cause
# remained (OR), and the first version said "a second C-12 supplier saves 0 EUR", which is wrong.
NEEDS_ALL_CAUSES = {
    "SCR-GAP": "the gap needs the single source AND the typhoon",
    "PLN-L2-W2": "the 12-hour stop needed the worn bearing AND no spare available",
    "STK-C12": "the C-12 shortage needed the late truck AND no second source to fall back on",
}
# Effects that are only PARTLY avoided: (effect, removed cause) -> share of the money avoided.
PARTIAL = {("CYB-L3STOP", "CYB-BACKUP"): (8 / 12, "with a working backup L3 restores in 4 h instead of rebuilding for 12 h")}


def what_if(chain_id: str, removed: str) -> dict:
    """Remove one event and walk the chain: which effects would not have happened, and what money is avoided?"""
    c = causal_map.chain(chain_id)
    events = causal_map.events()
    g = nx.DiGraph([(a, b) for a, b, _ in c.links])
    g.add_nodes_from(c.event_ids)
    happens = {}
    for node in nx.topological_sort(g):                       # causes before effects
        parents = list(g.predecessors(node))
        if node == removed:
            happens[node] = False
        elif not parents:
            happens[node] = True                               # a root cause that was not removed
        elif node in NEEDS_ALL_CAUSES:
            happens[node] = all(happens[p] for p in parents)   # AND: every cause is needed
        else:
            happens[node] = any(happens[p] for p in parents)   # OR: one cause is enough
    avoided = [e for e in c.event_ids if not happens[e]]
    money = -sum(events[e].impact_eur for e in avoided)
    notes = [NEEDS_ALL_CAUSES[e] for e in avoided if e in NEEDS_ALL_CAUSES]
    for (effect, cause), (share, note) in PARTIAL.items():
        if cause == removed and effect in c.event_ids and happens[effect]:
            money += -events[effect].impact_eur * share        # partly avoided
            notes.append(note)
    return {"chain": chain_id, "removed": events[removed].title, "avoided": [events[e].title for e in avoided],
            "still_happens": [events[e].title for e in c.event_ids if happens[e]], "money_avoided_eur": round(money, 2), "notes": notes}


WHAT_IF_EXAMPLES = [("fischer", "PLN-L3-W4", "the rush order had gone through planning"),
                    ("becker", "STK-SB12", "a spare bearing set had been in stock"),
                    ("cyber", "CYB-BACKUP", "the planning server backup had worked"),
                    ("schulz", "PRC-C12", "C-12 had a second supplier (the October truck breakdown)"),
                    ("typhoon", "PRC-C12", "C-12 had a second supplier (the typhoon ahead)")]


# ---------------------------------------------------------------------------
# 2. Action follow-up
# ---------------------------------------------------------------------------
SIMULATED_NOVEMBER = [   # action, KPI, before (October, from the copilots), after (November, SIMULATED), lower is better
    ("Enforce the discount approval", "orders above policy without approval", None, 2, True),
    ("Route every rush order through production planning", "rush orders that skipped planning", 1, 0, True),
    ("Test the backup of every critical server daily", "oldest good backup (days)", None, 1, True),
    ("Block the duplicate invoice and fix the three-way match exceptions", "invoices failing the match", None, 1, True),
]


def follow_up() -> pd.DataFrame:
    from cyber.data_generator import load as cyber_load
    from o2c import analytics as o2c
    from procs import analytics as procs
    from qse.release2 import capa_effectiveness
    rows = []
    for c in capa_effectiveness().itertuples():                        # REAL before/after data from the Quality Center
        rows.append({"action": c.action, "kpi": "defect rate %", "before": c.rate_before_pct, "after": c.rate_after_pct,
                     "source": "Quality Center CAPA data", "effective": c.effective})
    october = {"orders above policy without approval": len(o2c.leakage()),
               "oldest good backup (days)": int(cyber_load("backups")["last_success_days"].max()),
               "invoices failing the match": int((procs.three_way_match()["status"] != "ok to pay").sum())}
    for action, kpi, before, after, lower in SIMULATED_NOVEMBER:
        before = october.get(kpi, before)
        better = after < before if lower else after > before
        rows.append({"action": action, "kpi": kpi, "before": before, "after": after, "source": "SIMULATED November reading",
                     "effective": bool(better and abs(after - before) >= 0.5 * abs(before))})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# 3. Morning briefing
# ---------------------------------------------------------------------------
def _current() -> dict:
    from tower.grc import audit_findings, risk_register
    from tower.health import overall
    from tower.warnings import all_warnings
    return {"health": overall(4)["score"],
            "warnings": sorted(f"{w['rule']}:{w['subject']}" for w in all_warnings() if w["severity"] == "high"),
            "risks": sorted(risk_register().query("appetite == 'above appetite'")["risk_id"]),
            "findings": sorted(audit_findings()["control"]) if len(audit_findings()) else []}


def briefing(save: bool = True) -> dict:
    now = _current()
    before = json.loads(SNAPSHOT.read_text()) if SNAPSHOT.exists() else {"health": None, "warnings": [], "risks": [], "findings": []}
    result = {"date": date.today().isoformat(), "health": now["health"],
              "health_change": None if before["health"] is None else round(now["health"] - before["health"], 1),
              "new_warnings": [w for w in now["warnings"] if w not in before["warnings"]],
              "new_risks": [r for r in now["risks"] if r not in before["risks"]],
              "new_findings": [f for f in now["findings"] if f not in before["findings"]],
              "first_briefing": before["health"] is None}
    if save:
        SNAPSHOT.write_text(json.dumps(now))
    return result


def briefing_markdown(b: dict) -> str:
    change = "first briefing" if b["first_briefing"] else f"{b['health_change']:+.1f} since the last briefing"
    lines = [f"# Werk Nord morning briefing, {b['date']}", "", f"**Company health {b['health']:.0f} / 100** ({change})", ""]
    for title, items in [("New high warnings", b["new_warnings"]), ("New risks above appetite", b["new_risks"]), ("New audit findings", b["new_findings"])]:
        lines += [f"## {title}", ""] + ([f"- {i}" for i in items] or ["- nothing new"]) + [""]
    return "\n".join(lines)
