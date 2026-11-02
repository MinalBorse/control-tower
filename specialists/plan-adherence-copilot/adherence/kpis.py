"""
kpis.py
=======
The KPI maths. 100 % Python, NO AI.  ("Numbers come from code.")

VOLUME COMPLIANCE  = did we make the planned AMOUNT?
    volume % = min(total produced, total planned) / total planned * 100
    (capped at 100 %, so overproduction cannot hide a miss somewhere else)

SCHEDULE COMPLIANCE = did we make the right PRODUCT, right AMOUNT, right DAY?
    schedule % = sum over every (product, day) of min(produced, planned) / total planned * 100
    Making 300 extra P-C on Wednesday does NOT make up for missing P-B on Tuesday.

Example: plan 100 x A on Monday and 100 x B on Tuesday, but make 200 x A on Monday.
    volume   = min(200, 200) / 200 = 100 %
    schedule = (min(200,100) + min(0,100)) / 200 = 50 %

Rules (from config.py):
    both KPIs >= 95 %          -> on_target
    any KPI < 95 %             -> miss        -> investigate
    any KPI < 85 %             -> major_miss  -> investigate + escalate
"""

from functools import lru_cache

import pandas as pd

from adherence import config
from adherence.data_generator import WEEKDAYS, line_info, load


@lru_cache(maxsize=None)
def table(name: str) -> pd.DataFrame:
    """Load a CSV table once and keep it in memory."""
    return load(name)


def lines() -> list[str]:
    return sorted(table("production")["line"].unique().tolist())


def weeks() -> list[int]:
    return sorted(table("production")["week"].unique().tolist())


def _status(volume_pct: float, schedule_pct: float) -> str:
    worst = min(volume_pct, schedule_pct)
    if worst < config.MAJOR_MISS_PCT:
        return "major_miss"
    if worst < config.TARGET_PCT:
        return "miss"
    return "on_target"


def line_week_kpis(line: str, week: int) -> dict:
    """Both KPIs for one line in one week, plus the numbers behind them."""
    rows = table("production")
    rows = rows[(rows["line"] == line) & (rows["week"] == week)]

    planned = int(rows["planned_qty"].sum())
    produced = int(rows["produced_qty"].sum())
    on_plan = int(rows[["planned_qty", "produced_qty"]].min(axis=1).sum())   # per product AND day
    unplanned = int((rows["produced_qty"] - rows["planned_qty"]).clip(lower=0).sum())

    volume_pct = round(min(produced, planned) / planned * 100, 1) if planned else 100.0
    schedule_pct = round(on_plan / planned * 100, 1) if planned else 100.0

    return {
        "line": line,
        "line_name": line_info(line)["name"],
        "week": week,
        "planned": planned,
        "produced": produced,
        "produced_on_plan": on_plan,
        "produced_off_plan": unplanned,       # made, but not what/when the plan said
        "attainment_pct": round(produced / planned * 100, 1) if planned else 100.0,  # uncapped
        "volume_pct": volume_pct,
        "schedule_pct": schedule_pct,
        "status": _status(volume_pct, schedule_pct),
    }


def week_kpis(week: int) -> list[dict]:
    """KPIs for every line in one week."""
    return [line_week_kpis(line, week) for line in lines()]


def plant_week_totals(week: int) -> dict:
    """The whole plant in one week (all lines added up)."""
    items = week_kpis(week)
    planned = sum(i["planned"] for i in items)
    produced = sum(i["produced"] for i in items)
    on_plan = sum(i["produced_on_plan"] for i in items)
    capped = sum(min(i["produced"], i["planned"]) for i in items)
    return {
        "week": week,
        "planned": planned,
        "produced": produced,
        "volume_pct": round(capped / planned * 100, 1),
        "schedule_pct": round(on_plan / planned * 100, 1),
        "lines_on_target": sum(1 for i in items if i["status"] == "on_target"),
        "lines_total": len(items),
    }


def daily_breakdown(line: str, week: int) -> pd.DataFrame:
    """Plan vs actual per day and product (for drill-down and charts)."""
    rows = table("production")
    rows = rows[(rows["line"] == line) & (rows["week"] == week)].copy()
    rows["gap"] = rows["produced_qty"] - rows["planned_qty"]
    rows["weekday"] = pd.Categorical(rows["weekday"], WEEKDAYS, ordered=True)
    return rows.sort_values(["weekday", "product"])[["weekday", "product", "planned_qty", "produced_qty", "gap"]]


# ---------------------------------------------------------------------------
# Loss attribution: how many units did each cause cost?
# ---------------------------------------------------------------------------

def _week_rows(name: str, line: str, week: int) -> pd.DataFrame:
    rows = table(name)
    return rows[(rows["line"] == line) & (rows["week"] == week)]


def loss_buckets(line: str, week: int) -> dict[str, int]:
    """
    Convert every event of the week into LOST UNITS, so causes are comparable.
    - breakdown:         breakdown minutes x line speed
    - changeover:        minutes ABOVE the 30-minute standard x line speed
    - scrap:             scrap ABOVE the normal 0.6 % rate
    - material_shortage: units that could not be built
    - rush_order:        units of late demand changes that were NOT re-planned
    """
    rate = line_info(line)["rate_per_hour"]
    downtime = _week_rows("downtime", line, week)

    breakdown_min = downtime.loc[downtime["reason"] == "breakdown", "minutes"].sum()
    overrun_min = (downtime.loc[downtime["reason"] == "changeover", "minutes"] - config.STANDARD_CHANGEOVER_MIN).clip(lower=0).sum()

    production = _week_rows("production", line, week)
    scrap_total = _week_rows("scrap", line, week)["scrap_qty"].sum()
    normal_scrap = production["produced_qty"].sum() * config.NORMAL_SCRAP_RATE

    demand = _week_rows("demand_changes", line, week)
    rush = demand.loc[(demand["change_qty"] > 0) & (~demand["plan_updated"].astype(bool)), "change_qty"].sum()

    return {
        "breakdown": int(breakdown_min / 60 * rate),
        "changeover": int(overrun_min / 60 * rate),
        "scrap": int(max(0, scrap_total - normal_scrap)),
        "material_shortage": int(_week_rows("materials", line, week)["missing_units"].sum()),
        "rush_order": int(rush),
    }


def rule_based_root_cause(line: str, week: int) -> tuple[str, dict[str, int]]:
    """The simple PIPELINE answer: the bucket with the most lost units wins."""
    buckets = loss_buckets(line, week)
    cause = max(buckets, key=buckets.get)
    return (cause if buckets[cause] > 0 else "unknown"), buckets


# ---------------------------------------------------------------------------
# Recurring patterns (for long-term memory)
# ---------------------------------------------------------------------------

def detect_recurring_patterns(line: str, min_weeks: int = 3) -> list[str]:
    """
    Find causes that come back on the SAME weekday in many weeks.
    Example result: "L3 loses about 120 units every Mon to changeover overruns (4 of 4 weeks)."
    """
    rate = line_info(line)["rate_per_hour"]
    downtime = table("downtime")
    overruns = downtime[(downtime["line"] == line) & (downtime["reason"] == "changeover")].copy()
    overruns["over_min"] = (overruns["minutes"] - config.STANDARD_CHANGEOVER_MIN).clip(lower=0)
    overruns = overruns[overruns["over_min"] >= 30]   # ignore small differences

    patterns = []
    total_weeks = len(weeks())
    for weekday, group in overruns.groupby("weekday"):
        if group["week"].nunique() >= min_weeks:
            lost = int(group["over_min"].mean() / 60 * rate)
            patterns.append(
                f"{line} loses about {lost} units every {weekday} to changeover overruns "
                f"({group['week'].nunique()} of {total_weeks} weeks)."
            )
    return patterns
