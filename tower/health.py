"""
health.py
=========
The COMPANY HEALTH SCORE: seven areas, each 0-100, plus one weighted overall score,
for every week of October. Code only: the AI may explain the score, never compute it.

How a KPI becomes a score (score_kpi):
    at or better than the TARGET        -> 100
    at or worse than the FLOOR          -> 0
    in between                          -> straight line between the two
Example: customer OTIF target 95 %, floor 80 %. 94.75 % -> 98.3 points.

16 departments in 4 divisions (config.DIVISIONS). The 7 core areas below are computed here;
the 9 business functions (Marketing, R&D, Quality, HR, Health & Safety, Energy, Procurement,
Customer Service, IT) come from the Business Functions copilot with the same scoring rule.
Overall = weighted average of the division scores (config.DIVISION_WEIGHTS).

Core areas and their KPIs (target / floor):
    machines    critical machines count fully, warnings half      100 - 100*critical/n - 50*warning/n
    production  volume and schedule compliance                     95 % / 80 %
    deliveries  customer OTIF (x2) and supplier OTIF (x1)          95 % / 80 %  and  95 % / 70 %
    sales       revenue vs budget, forecast WAPE                   0 % / -15 %  and  10 % / 30 % (lower is better)
    finance     DSO, overdue share, EBIT as % of budget            40 / 70 days, 5 / 25 %, 100 / 0 %
    stock       items without a problem (stock-outs count twice)
    pallets     open pallets per carrier                           20 / 80 pallets (lower is better)
Sales and EBIT are monthly numbers, so they are the same in every week of October.

Traffic light: green >= 85, amber >= 65, red below 65.
"""

import threading
from functools import lru_cache

from tower import config
from tower.specialists import DEPARTMENTS, MACHINES, analyze_machine, ent, fin, get_sensors, otif_kpis, plan_kpis, sales_analytics

# The seven areas computed here from the first five copilots ...
CORE_AREAS = ["machines", "production", "deliveries", "sales", "finance", "stock", "pallets"]
# ... plus the nine departments of the Business Functions copilot = 16 departments.
AREAS = [a for division in config.DIVISIONS.values() for a in division]
AREA_LABELS = {"machines": "Maintenance", "production": "Production", "deliveries": "Deliveries", "sales": "Sales",
               "finance": "Finance", "stock": "Stock", "pallets": "Pallets",
               **{d: spec["name"] for d, spec in DEPARTMENTS.items()}}
from tower import specialists_plus as _plus  # noqa: E402  (Control Tower 4.1 and 4.2)
NEW_AREAS = _plus.NEW_AREAS


def new_area_scores():
    return _plus.new_area_scores()

AREA_LABELS.update(NEW_AREAS)
DIVISION_LABELS = {"operations": "Operations", "supply_chain": "Supply chain", "commercial": "Commercial", "corporate": "Corporate"}
WEEK_TO_MAINTENANCE_DAY = {1: 9, 2: 16, 3: 23, 4: 30}   # the maintenance replay day at the end of each week


def score_kpi(value: float, target: float, floor: float, higher_is_better: bool = True) -> float:
    """Turn one KPI into 0-100 points (see the module docstring)."""
    if not higher_is_better:
        value, target, floor = -value, -target, -floor
    if value >= target:
        return 100.0
    if value <= floor:
        return 0.0
    return round((value - floor) / (target - floor) * 100, 1)


def light(score: float) -> str:
    return "green" if score >= 85 else "amber" if score >= 65 else "red"


def _avg(*values) -> float:
    return round(sum(values) / len(values), 1)


_AREA_LOCK = threading.Lock()   # replaces @lru_cache: that cache is not safe when 27 threads miss it at the same moment
_AREA_CACHE: dict[int, dict] = {}


def area_scores(week: int) -> dict:
    """Score and the KPIs behind it, for every area, at the end of one October week (computed ONCE per week).

    WHY the cache and the lock? The company review runs 27 department workers in parallel, and each one asked for
    ALL areas just to read its own. Without the cache that meant 27 full calculations at the same time: one review
    took about 110 seconds (the sales variance alone ran 3,265 times)."""
    with _AREA_LOCK:
        if week not in _AREA_CACHE:
            _AREA_CACHE[week] = _area_scores_uncached(week)
        return {k: dict(v) for k, v in _AREA_CACHE[week].items()}


def _area_scores_uncached(week: int) -> dict:
    """Score and the KPIs behind it, for every area, at the end of one October week."""
    day = WEEK_TO_MAINTENANCE_DAY[week]
    severities = [analyze_machine(get_sensors(), m, up_to_day=day).severity for m in MACHINES]
    critical, warning = severities.count("critical"), severities.count("warning")

    plan = plan_kpis.plant_week_totals(week)
    outbound = otif_kpis.outbound_week_totals(week)
    receipts = otif_kpis.inbound_scored()
    supplier_otif = round(float(receipts[receipts["week"] == week]["otif"].mean()) * 100, 1)

    month = sales_analytics.months()[-1]
    sales_var = sales_analytics.month_total(month)["var_pct"]
    wape = sales_analytics.accuracy(sales_analytics.lines())["wape_pct"]

    r, p = fin.receivables(week), fin.pnl()
    ebit_pct_of_budget = p["ebit_actual"] / p["ebit_budget"] * 100
    stock = fin.stock_status(week)
    problems = int((stock["status"] != "ok").sum()) + int((stock["status"] == "stock_out").sum())
    balances = fin.table("pallets")
    balances = balances[balances["week"] == week]["balance"].tolist()

    areas = {
        "machines": (max(0.0, 100 - 100 * critical / len(MACHINES) - 50 * warning / len(MACHINES)),
                     f"{critical} critical, {warning} warning of {len(MACHINES)} machines (day {day})"),
        "production": (_avg(score_kpi(plan["volume_pct"], 95, 80), score_kpi(plan["schedule_pct"], 95, 80)),
                       f"volume {plan['volume_pct']} %, schedule {plan['schedule_pct']} %"),
        "deliveries": (round((2 * score_kpi(outbound["otif_pct"], 95, 80) + score_kpi(supplier_otif, 95, 70)) / 3, 1),
                       f"customer OTIF {outbound['otif_pct']} %, supplier OTIF {supplier_otif} %"),
        "sales": (_avg(score_kpi(sales_var, 0, -15), score_kpi(wape, 10, 30, higher_is_better=False)),
                  f"{sales_var:+.1f} % vs budget ({sales_analytics.month_name(month)}), forecast WAPE {wape} %"),
        "finance": (_avg(score_kpi(r["dso_days"], 40, 70, False), score_kpi(r["overdue_pct"], 5, 25, False),
                         score_kpi(ebit_pct_of_budget, 100, 0)),
                    f"DSO {r['dso_days']} days, overdue {r['overdue_pct']} %, EBIT {ebit_pct_of_budget:.0f} % of budget"),
        "stock": (max(0.0, round(100 - 100 * problems / len(stock), 1)),
                  f"{int((stock['status'] == 'ok').sum())} of {len(stock)} items ok"),
        "pallets": (_avg(*[score_kpi(b, 20, 80, higher_is_better=False) for b in balances]),
                    f"open pallets per carrier: {', '.join(map(str, balances))}"),
    }
    result = {name: {"score": round(score, 1), "light": light(score), "detail": detail} for name, (score, detail) in areas.items()}
    for dept in ent.departments():                       # the nine business functions
        d = ent.department_score(dept, week)
        result[dept] = {"score": d["score"], "light": d["light"], "detail": d["detail"]}
    result.update(new_area_scores())                     # 4.1: eight areas from the five newer copilots (same every week)
    return result


def division_scores(week: int) -> dict:
    scores = area_scores(week)
    result = {}
    for division, members in config.DIVISIONS.items():
        value = round(sum(scores[m]["score"] for m in members) / len(members), 1)
        worst = min(members, key=lambda m: scores[m]["score"])
        result[division] = {"score": value, "light": light(value),
                            "detail": f"weakest: {AREA_LABELS[worst]} ({scores[worst]['score']:.0f})"}
    return result


def overall(week: int) -> dict:
    """Weighted average of the four division scores (weights in config.DIVISION_WEIGHTS)."""
    divisions = division_scores(week)
    total = sum(divisions[d]["score"] * w for d, w in config.DIVISION_WEIGHTS.items()) / sum(config.DIVISION_WEIGHTS.values())
    return {"week": week, "score": round(total, 1), "light": light(total), "areas": area_scores(week), "divisions": divisions}


def trend() -> list[dict]:
    """Overall, division and department scores for weeks 1-4."""
    return [{"week": w, "overall": overall(w)["score"], **{d: v["score"] for d, v in division_scores(w).items()},
             **{a: area_scores(w)[a]["score"] for a in AREAS}} for w in fin.config.WEEKS]


def biggest_movers(week: int = 4) -> list[dict]:
    """Areas that changed most since week 1 (for the explanation under the score)."""
    first, last = area_scores(1), area_scores(week)
    moves = [{"area": a, "from": first[a]["score"], "to": last[a]["score"], "change": round(last[a]["score"] - first[a]["score"], 1)}
             for a in AREAS]
    return sorted(moves, key=lambda m: m["change"])
