"""
intelligence.py
===============
CONTROL TOWER 4.3: the tower gets smarter, and easier to use. All code, no LLM needed.

SMARTER ANALYSIS
1. LINK DISCOVERY      the tower PROPOSES new cause links between verified events that are not linked yet:
                       same specific partner (a machine, a customer, a supplier), cause before effect, and a
                       plausible direction between the two copilots (e.g. maintenance -> production). A proposal
                       is never shown as fact: a person must confirm it.
2. ROOT-CAUSE RANKING  every root cause of every chain, ranked by the money a fix would have avoided
                       (uses the what-if, so AND causes and partial effects count correctly).
3. HEALTH FORECAST     a DAMPED trend per department over the four October weeks, projected four weeks ahead:
                       which departments are about to turn red?
4. ANOMALIES           the week in which the most departments in DIFFERENT divisions dropped sharply together: a
                       pattern no single rule describes (e.g. overtime, safety and production falling together).
5. SCENARIOS           "what if the typhoon lasts 3 weeks?", "what if Hartmann orders 20 % more?",
                       "what if Becker never pays?": computed by the copilots' own code.

EASIER TO USE
6. EXPLAIN A SCORE     how one department's score is calculated, step by step.
7. ROLE VIEWS          the CFO sees money first, the plant manager operations, the CISO security, ...
8. NOTIFICATIONS       the morning briefing to Teams (webhook) or email (SMTP); without settings a DRY RUN shows
                       exactly what would be sent.
9. MEETING MODE        the weekly management review as a PowerPoint file, in one click.
"""

import json
import os
from pathlib import Path

import networkx as nx
import numpy as np
import pandas as pd

from tower import causal_map, config, health

# ===========================================================================
# 1. Link discovery
# ===========================================================================
# Which copilot's events can plausibly cause which other copilot's events (upstream -> downstream).
PLAUSIBLE = {
    "otif": {"plan_adherence", "sales", "csr", "finance_logistics"},
    "maintenance": {"plan_adherence", "otif"},
    "plan_adherence": {"otif", "sales", "enterprise", "procs"},
    "sales": {"finance_logistics", "treasury"},
    "finance_logistics": {"treasury", "sales"},
    "enterprise": {"plan_adherence", "otif", "cyber", "procs", "qse"},
    "scrt": {"plan_adherence", "otif", "sales"},
    "qse": {"plan_adherence", "otif", "csr", "sales"},
    "cyber": {"plan_adherence", "otif"},
    "procs": {"plan_adherence", "treasury"},
    "o2c": {"treasury"},
}


def _existing_links() -> set:
    return {(a, b) for c in causal_map.CHAINS for a, b, _ in c.links}


def discover_links() -> pd.DataFrame:
    ev = {k: e for k, e in causal_map.events().items() if e.verified}
    known = _existing_links()
    # All existing links as one graph: if an effect is already REACHABLE from the cause, a direct link adds nothing.
    # (The first version proposed shortcuts such as "campaign -> January overload", already explained via the rush order.)
    existing = nx.DiGraph(list(known))
    rows = []
    for a in ev.values():
        for b in ev.values():
            if a.id == b.id or a.specialist == b.specialist or (a.id, b.id) in known or (b.id, a.id) in known:
                continue
            shared = (set(a.partners) & set(b.partners)) - causal_map.BROAD          # only SPECIFIC partners count
            if not shared or a.stage >= b.stage or a.week > b.week:
                continue
            if b.specialist not in PLAUSIBLE.get(a.specialist, set()):
                continue
            if a.id in existing and b.id in existing and nx.has_path(existing, a.id, b.id):
                continue                                                              # already explained by a chain
            score = len(shared) * 2 + (1 if a.week == b.week else 0) + (b.stage - a.stage)
            rows.append({"cause": a.id, "cause_title": a.title, "effect": b.id, "effect_title": b.title,
                         "shared": ", ".join(sorted(shared)), "score": score,
                         "reason": f"same {', '.join(sorted(shared))}; {a.specialist} -> {b.specialist}; week {a.week:g} -> {b.week:g}",
                         "status": "proposed: a person must confirm"})
    if not rows:
        return pd.DataFrame(columns=["cause", "cause_title", "effect", "effect_title", "shared", "score", "reason", "status"])
    return pd.DataFrame(rows).sort_values("score", ascending=False).reset_index(drop=True)


# ===========================================================================
# 2. Root-cause ranking
# ===========================================================================
def rank_root_causes() -> pd.DataFrame:
    from tower.platform import what_if
    ev = causal_map.events()
    rows = []
    for c in causal_map.CHAINS:
        g = nx.DiGraph([(a, b) for a, b, _ in c.links])
        g.add_nodes_from(c.event_ids)
        for root in [n for n in g.nodes if g.in_degree(n) == 0]:
            r = what_if(c.id, root)
            rows.append({"chain": c.id, "root_cause": ev[root].title, "owner": ev[root].specialist,
                         "money_avoided_eur": r["money_avoided_eur"], "effects_avoided": len(r["avoided"]) - 1})
    return pd.DataFrame(rows).sort_values("money_avoided_eur", ascending=False).reset_index(drop=True)


# ===========================================================================
# 3. Health forecast
# ===========================================================================
DAMPING = 0.5     # each week the trend keeps half of its strength (crises usually level off)


def _damped_steps(weeks_ahead: int) -> float:
    """Sum of DAMPING^k for k = 1..weeks_ahead. A straight line (the first version) sent six departments
    to 0 within four weeks, because it extended a crisis month forever."""
    return sum(DAMPING ** k for k in range(1, weeks_ahead + 1))


def forecast(weeks_ahead: int = 4) -> pd.DataFrame:
    rows = []
    history = {w: health.area_scores(w) for w in (1, 2, 3, 4)}
    for area in history[4]:
        y = np.array([history[w][area]["score"] for w in (1, 2, 3, 4)], dtype=float)
        slope, _ = np.polyfit([1, 2, 3, 4], y, 1)
        now = float(y[-1])
        future = float(np.clip(now + slope * _damped_steps(weeks_ahead), 0, 100))
        outlook = ("turns red" if now >= 65 > future else "stays red" if now < 65 and future < 65
                   else "recovers" if now < 65 <= future else "falling" if slope < -1 else "stable")
        rows.append({"area": area, "department": health.AREA_LABELS.get(area, area), "now": round(now, 1),
                     "trend_per_week": round(float(slope), 1), f"in_{weeks_ahead}_weeks": round(future, 1), "outlook": outlook})
    return pd.DataFrame(rows).sort_values("trend_per_week").reset_index(drop=True)


def company_forecast(weeks_ahead: int = 4) -> dict:
    values = [t["overall"] for t in health.trend()]
    slope, _ = np.polyfit([1, 2, 3, 4], values, 1)
    return {"now": values[-1], "trend_per_week": round(float(slope), 1), "method": f"damped trend (damping {DAMPING})",
            "forecast": round(float(np.clip(values[-1] + slope * _damped_steps(weeks_ahead), 0, 100)), 1)}


# ===========================================================================
# 4. Anomalies across copilots
# ===========================================================================
DROP_POINTS = 15           # a "sharp" weekly drop


def anomalies() -> list[dict]:
    """The ONE week in which the most departments, in at least 3 divisions, dropped sharply together.
    (The first version used 10 points and flagged every week of a crisis month, which says nothing.)"""
    division_of = {a: d for d, areas in config.DIVISIONS.items() for a in areas}
    weeks = []
    for w in (2, 3, 4):
        before, now = health.area_scores(w - 1), health.area_scores(w)
        drops = {a: round(before[a]["score"] - now[a]["score"], 1) for a in now if before[a]["score"] - now[a]["score"] >= DROP_POINTS}
        divisions = sorted({division_of[a] for a in drops if a in division_of})
        if len(drops) >= 3 and len(divisions) >= 3:
            weeks.append({"week": w, "departments": {health.AREA_LABELS.get(a, a): d for a, d in sorted(drops.items(), key=lambda x: -x[1])},
                          "divisions": divisions})
    return [max(weeks, key=lambda x: len(x["departments"]))] if weeks else []


# ===========================================================================
# 5. Scenario planning
# ===========================================================================
def scenario_typhoon(weeks: int) -> dict:
    from scrt.network import resilience
    r = resilience("S11", extra_delay_days=6 + 7 * (weeks - 1))
    return {"scenario": f"typhoon closes Kaohsiung for {weeks} week(s)", "gap_days": r["gap_days"], "revenue_at_risk_eur": r["revenue_at_risk_eur"]}


def scenario_hartmann(extra_pct: float) -> dict:
    from procs import analytics as procs
    s = procs.sop_plan()
    row = s[(s["line"] == "L3") & (s["month"] == "2027-01")].iloc[0]
    hartmann_share = 0.35                                  # assumption: Hartmann's share of L3 January demand
    demand = row["demand"] * (1 + hartmann_share * extra_pct / 100)
    util = demand / row["capacity"] * 100
    return {"scenario": f"Hartmann orders {extra_pct:.0f} % more", "l3_january_utilisation_pct": round(float(util), 1),
            "extra_shift_needed": bool(util > 95)}


def scenario_becker_never_pays() -> dict:
    from treasury import analytics as tr
    p = tr.plan()
    closing = p["closing"].to_numpy(dtype=float).copy()
    for i, w in enumerate(p["week"]):
        if w >= 9:                                         # Becker also blocks weeks 9-13 (49k EUR a week)
            closing[i:] -= 49_000
    weeks_below = int((closing < tr.config.MIN_LIQUIDITY_EUR).sum())
    return {"scenario": "Becker never pays", "lowest_balance_eur": int(closing.min()), "weeks_below_buffer": weeks_below}


def scenarios() -> pd.DataFrame:
    rows = [scenario_typhoon(1), scenario_typhoon(3), scenario_hartmann(20), scenario_becker_never_pays()]
    return pd.DataFrame([{"scenario": r.pop("scenario"), "result": ", ".join(f"{k.replace('_', ' ')}: {v:,}" if isinstance(v, (int, float)) and not isinstance(v, bool) else f"{k.replace('_', ' ')}: {v}"
                                                                                for k, v in r.items())} for r in rows])


# ===========================================================================
# 6. Explain a score
# ===========================================================================
def explain(area: str, week: int = 4) -> dict:
    a = health.area_scores(week)[area]
    division = next(d for d, areas in config.DIVISIONS.items() if area in areas)
    return {"department": health.AREA_LABELS.get(area, area), "score": a["score"], "light": a["light"], "kpis": a["detail"],
            "rule": "each KPI scores 100 at or better than its target, 0 at or worse than its floor, and a straight line in between; "
                    "the department score is the average of its KPI scores",
            "lights": "green at 85 or more, amber at 65 or more, red below 65",
            "division": division, "division_weight_pct": config.DIVISION_WEIGHTS[division]}


# ===========================================================================
# 7. Role views
# ===========================================================================
ROLE_VIEWS = {
    "CEO": ["ehs", "treasury", "finance", "sales", "production", "deliveries"],
    "CFO": ["treasury", "finance", "order_to_cash", "p2p", "stock", "esg_reporting"],
    "plant manager": ["machines", "production", "quality", "quality_eng", "ehs", "sop", "energy"],
    "head of purchasing": ["procurement", "supplier_risk", "p2p", "deliveries", "stock"],
    "sales director": ["sales", "order_to_cash", "customer_service", "service_resolution", "marketing"],
    "CISO": ["it_security", "it"],
    "HR manager": ["hr", "people", "ehs"],
}


def role_view(role: str, week: int = 4) -> dict:
    from tower.warnings import all_warnings
    areas = ROLE_VIEWS[role]
    scores = health.area_scores(week)
    warnings = [w for w in all_warnings() if w["area"] in areas]
    return {"role": role, "departments": [{"department": health.AREA_LABELS.get(a, a), **scores[a]} for a in areas],
            "warnings": warnings}


# ===========================================================================
# 8. Notifications
# ===========================================================================
def _message() -> str:
    from tower.platform import briefing, briefing_markdown
    return briefing_markdown(briefing(save=False))


def notify(channel: str = "teams") -> dict:
    """Send the morning briefing. Without TEAMS_WEBHOOK_URL / SMTP settings it is a DRY RUN (nothing is sent)."""
    text = _message()
    if channel == "teams":
        url = os.getenv("TEAMS_WEBHOOK_URL", "")
        payload = {"text": text}
        if not url:
            return {"sent": False, "dry_run": True, "channel": "teams", "payload": payload}
        import requests
        r = requests.post(url, json=payload, timeout=10)
        return {"sent": r.ok, "dry_run": False, "channel": "teams", "status": r.status_code}
    host, to = os.getenv("SMTP_HOST", ""), os.getenv("BRIEFING_TO", "")
    if not host or not to:
        return {"sent": False, "dry_run": True, "channel": "email", "payload": {"to": to or "(BRIEFING_TO not set)", "subject": "Werk Nord morning briefing", "body": text}}
    import smtplib
    from email.message import EmailMessage
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = "Werk Nord morning briefing", os.getenv("SMTP_FROM", "tower@werknord.example"), to
    msg.set_content(text)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587"))) as s:
        s.starttls()
        if os.getenv("SMTP_USER"):
            s.login(os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD", ""))
        s.send_message(msg)
    return {"sent": True, "dry_run": False, "channel": "email"}


# ===========================================================================
# 9. Meeting mode: the weekly review as slides
# ===========================================================================
def meeting_deck(path: Path | None = None) -> Path:
    from pptx import Presentation
    from pptx.util import Inches, Pt

    from tower.grc import control_effectiveness, risk_register
    path = path or (config.STORAGE_DIR / "weekly_review.pptx")
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)

    def slide(title: str, lines: list[str]):
        s = prs.slides.add_slide(prs.slide_layouts[1])
        s.shapes.title.text = title
        body = s.placeholders[1].text_frame
        body.clear()
        for i, line in enumerate(lines):
            p = body.paragraphs[0] if i == 0 else body.add_paragraph()
            p.text = line
            p.font.size = Pt(20)

    title = prs.slides.add_slide(prs.slide_layouts[0])
    title.shapes.title.text = "Werk Nord weekly review"
    title.placeholders[1].text = "Control Tower, October 2026 (week 4)"
    trend = health.trend()
    slide("Company health", [f"Week {t['week']}: {t['overall']}" for t in trend] +
          [f"Forecast in 4 weeks: {company_forecast()['forecast']} if nothing changes"])
    divisions = health.division_scores(4)
    slide("Divisions", [f"{d.replace('_', ' ').title()}: {v['score']} ({v['light']}), {v['detail']}" for d, v in divisions.items()])
    roots = rank_root_causes().head(4)
    slide("Root causes worth fixing first", [f"{r.root_cause}: {r.money_avoided_eur:,.0f} EUR avoidable ({r.chain})" for r in roots.itertuples()])
    reg = risk_register().head(4)
    slide("Top risks", [f"{r.risk_id}: {r.title} ({r.impact_eur:,} EUR, score {r.score})" for r in reg.itertuples()] +
          [f"Control effectiveness: {control_effectiveness()} %"])
    turning = forecast().query("outlook == 'turns red'")
    slide("Watch list (forecast)", [f"{r.department}: {r.now} now, {r.in_4_weeks} in 4 weeks" for r in turning.itertuples()] or ["No department is forecast to turn red."])
    slide("Decisions needed", ["Approve the company review priorities", "Confirm or reject the proposed new cause links",
                               "Decide how to close the week-8 cash gap"])
    prs.save(path)
    return path
