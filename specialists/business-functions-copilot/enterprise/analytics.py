"""
analytics.py
============
Generic maths for EVERY department (code only, no AI). Works for any department
described in departments.py, so new departments need no new code.

    KPI score   = 100 at target, 0 at floor, straight line in between
    light       = green >= 85, amber >= 65, red below 65
    department  = average of its KPI scores
    warnings    = R1 "in the red": first week the KPI score drops below 65
                  R2 "falling": the score fell two weeks in a row and is now below 85
"""

from enterprise import config
from enterprise.departments import DEPARTMENTS, DIVISIONS, STORIES


def score_kpi(value: float, target: float, floor: float, higher: bool = True) -> float:
    if not higher:
        value, target, floor = -value, -target, -floor
    if value >= target:
        return 100.0
    if value <= floor:
        return 0.0
    return round((value - floor) / (target - floor) * 100, 1)


def light(score: float) -> str:
    return "green" if score >= config.GREEN_FROM else "amber" if score >= config.AMBER_FROM else "red"


def departments() -> list[str]:
    return list(DEPARTMENTS)


def kpi_scores(dept: str, kpi: str) -> list[float]:
    k = DEPARTMENTS[dept]["kpis"][kpi]
    return [score_kpi(v, k["target"], k["floor"], k["higher"]) for v in k["values"]]


def kpi_table(dept: str, week: int) -> list[dict]:
    rows = []
    for key, k in DEPARTMENTS[dept]["kpis"].items():
        score = kpi_scores(dept, key)[week - 1]
        rows.append({"kpi": key, "label": k["label"], "value": k["values"][week - 1], "unit": k["unit"], "target": k["target"],
                     "floor": k["floor"], "higher_is_better": k["higher"], "score": score, "light": light(score)})
    return rows


def department_score(dept: str, week: int) -> dict:
    rows = kpi_table(dept, week)
    score = round(sum(r["score"] for r in rows) / len(rows), 1)
    red = [r["label"] for r in rows if r["light"] == "red"]
    detail = f"{len(red)} KPI(s) in the red: {', '.join(red)}" if red else "all KPIs green or amber"
    return {"department": dept, "name": DEPARTMENTS[dept]["name"], "division": DEPARTMENTS[dept]["division"],
            "score": score, "light": light(score), "detail": detail}


def warnings() -> list[dict]:
    """One warning per KPI at most, with the EARLIEST week either rule fires."""
    result = []
    for dept, spec in DEPARTMENTS.items():
        for key, k in spec["kpis"].items():
            scores = kpi_scores(dept, key)
            first_red = next((w for w, s in zip(config.WEEKS, scores) if s < config.AMBER_FROM), None)
            first_fall = next((w for w in config.WEEKS[2:] if scores[w - 3] > scores[w - 2] > scores[w - 1]
                               and scores[w - 1] < config.GREEN_FROM), None)
            firsts = [w for w in (first_red, first_fall) if w]
            if not firsts:
                continue
            values = " → ".join(f"{v}{k['unit'] and ' ' + k['unit']}" for v in k["values"])
            result.append({"department": dept, "name": spec["name"], "kpi": key, "label": k["label"],
                           "severity": "high" if scores[-1] < config.AMBER_FROM else "medium",
                           "first_signal_week": min(firsts), "rule": "in the red" if min(firsts) == first_red else "falling",
                           "values": values, "target": k["target"], "owner": spec["owner"],
                           "action": spec["playbook"][0]})
    return sorted(result, key=lambda w: (w["severity"] != "high", w["first_signal_week"], w["name"]))


def notes(dept: str, week: int | None = None) -> list[str]:
    items = DEPARTMENTS[dept]["notes"]
    return [f"Week {w}: {text}" for w, text in sorted(items.items()) if week is None or w == week]


def note_mentions(dept: str, week: int, word: str) -> bool:
    return word.lower() in DEPARTMENTS[dept]["notes"].get(week, "").lower()


def division_of(dept: str) -> str:
    return DEPARTMENTS[dept]["division"]


def evaluate() -> dict:
    found = {(w["department"], w["kpi"]) for w in warnings()}
    return {"expected": len(STORIES), "found": len(found), "recall": round(len(found & STORIES) / len(STORIES), 2),
            "precision": round(len(found & STORIES) / len(found), 2) if found else 0.0,
            "missed": sorted(STORIES - found), "extra": sorted(found - STORIES)}


__all__ = ["DIVISIONS", "departments", "department_score", "kpi_table", "kpi_scores", "warnings", "notes", "evaluate"]
