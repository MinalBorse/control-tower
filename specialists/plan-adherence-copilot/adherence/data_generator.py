"""
data_generator.py
=================
Creates FAKE but realistic production data for 3 lines over 4 weeks.

Why fake data? Real plant data is secret, and when WE create it we know the
TRUE reason behind every missed target (the "ground truth"). That lets us
measure how often the copilot names the right cause.

What we create (all saved as CSV files in data/):
    production.csv      plan vs actual per line, product and day
    downtime.csv        stops: changeovers, breakdowns, planned maintenance
    scrap.csv           scrapped parts (quality problems)
    materials.csv       material shortages
    demand_changes.csv  late changes from sales (rush orders)
    shift_reports.csv   free text written by shift leaders (searched with RAG)
    ground_truth.csv    the answer key: which line-week missed, and why

Planted stories (the "answer key"):
    Week 2, Line 2: machine M-05 breaks down for 12 hours        -> breakdown (major miss)
    Week 3, Line 1: component C-12 missing for two days           -> material shortage
    Week 3, Line 2: worn tool causes lots of scrap on P-E         -> scrap / quality
    Week 4, Line 3: rush order for P-H replaces planned P-G       -> rush order (schedule only!)
    Every Monday, Line 3: changeover takes 120 min instead of 30  -> recurring, but small

Run it directly:  python -m adherence.data_generator
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from adherence import config

FIRST_MONDAY = date(2026, 10, 5)
WEEKS = 4
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
HOURS_PER_DAY = 16  # two 8-hour shifts

# Each line: name, speed (good units per hour) and the daily plan for Mon..Fri.
LINES = {
    "L1": {
        "name": "Assembly line 1",
        "rate_per_hour": 60,
        "machines": ["M-01", "M-02"],
        "plan": [
            {"P-A": 450, "P-B": 450},
            {"P-B": 450, "P-C": 450},
            {"P-A": 450, "P-B": 450},
            {"P-C": 450, "P-A": 450},
            {"P-B": 450, "P-C": 450},
        ],
    },
    "L2": {
        "name": "Machining line 2",
        "rate_per_hour": 40,
        "machines": ["M-05", "M-06"],
        "plan": [
            {"P-D": 300, "P-E": 300},
            {"P-D": 600},
            {"P-E": 600},
            {"P-D": 300, "P-E": 300},
            {"P-E": 300, "P-D": 300},
        ],
    },
    "L3": {
        "name": "Packaging line 3",
        "rate_per_hour": 80,
        "machines": ["M-08", "M-09"],
        "plan": [
            {"P-F": 600, "P-G": 600},
            {"P-G": 1200},
            {"P-F": 600, "P-G": 600},
            {"P-G": 600, "P-F": 600},
            {"P-G": 600, "P-F": 600},
        ],
    },
}

GROUND_TRUTH = [
    # (week, line, cause, kpi that misses)
    (2, "L2", "breakdown", "both"),
    (3, "L1", "material_shortage", "both"),
    (3, "L2", "scrap", "both"),
    (4, "L3", "rush_order", "schedule"),
]

ROUTINE_NOTES = [
    "Shift ran without major issues.",
    "Normal operation, output close to plan.",
    "Smooth shift, team fully staffed.",
    "Minor adjustments only, no stops worth noting.",
    "Production steady, quality checks all passed.",
]


def _day(week: int, weekday_index: int) -> date:
    return FIRST_MONDAY + timedelta(weeks=week - 1, days=weekday_index)


def generate(seed: int = 7) -> dict[str, pd.DataFrame]:
    """Build every table. Same seed = same data (reproducible tests)."""
    rng = np.random.default_rng(seed)
    production, downtime, scrap, materials, demand, reports = [], [], [], [], [], []

    for week in range(1, WEEKS + 1):
        for weekday_index, weekday in enumerate(WEEKDAYS):
            day = _day(week, weekday_index)
            for line_id, line in LINES.items():
                plan = dict(line["plan"][weekday_index])
                rate = line["rate_per_hour"]
                # Normal performance: 97-100 % of plan for every product.
                actual = {p: int(q * rng.uniform(0.97, 1.0)) for p, q in plan.items()}
                note = str(rng.choice(ROUTINE_NOTES))
                products = list(plan)

                # --- normal stops -------------------------------------------------
                if len(products) == 2:
                    minutes = config.STANDARD_CHANGEOVER_MIN + int(rng.integers(-5, 6))
                    reason_note = f"Changeover {products[0]} to {products[1]}"
                    # Recurring story: Line 3 loses time every Monday.
                    if line_id == "L3" and weekday == "Mon":
                        minutes = 120
                        lost = int((minutes - config.STANDARD_CHANGEOVER_MIN) / 60 * rate)
                        actual["P-G"] -= lost
                        reason_note = "Changeover P-F to P-G, change parts not prepared"
                        note = ("Format change from P-F to P-G took much longer than the SOP. "
                                "Change parts were not ready after the weekend, we searched for them for over an hour.")
                    downtime.append([week, day, weekday, line_id, line["machines"][0], minutes, "changeover", reason_note])
                if weekday == "Fri":
                    downtime.append([week, day, weekday, line_id, line["machines"][1], 20, "planned_maintenance", "Weekly cleaning"])

                # --- planted story 1: breakdown, week 2, line 2 ---------------------
                if week == 2 and line_id == "L2" and weekday == "Wed":
                    minutes = 720
                    actual["P-E"] -= int(minutes / 60 * rate)
                    downtime.append([week, day, weekday, line_id, "M-05", minutes, "breakdown", "Spindle stopped"])
                    note = ("Spindle on M-05 seized at 06:40. Maintenance found a destroyed bearing and had to order "
                            "the bearing set. Line restarted at 18:40, so we lost most of the day on P-E.")

                # --- planted story 2: material shortage, week 3, line 1 -------------
                if week == 3 and line_id == "L1" and weekday in ("Tue", "Wed"):
                    missing = 300 if weekday == "Tue" else 250
                    actual["P-B"] -= missing
                    materials.append([week, day, weekday, line_id, "P-B", "C-12", missing, "Supplier truck delayed"])
                    if weekday == "Wed":
                        # The planner pulled P-C forward to keep the line busy (not in the plan!).
                        actual["P-C"] = actual.get("P-C", 0) + 300
                    note = ("Kanban bin for component C-12 was empty, the supplier truck did not arrive. "
                            "We could only build part of the P-B order." +
                            (" To keep people busy we ran 300 extra P-C from next week." if weekday == "Wed" else ""))

                # --- planted story 3: scrap, week 3, line 2 -------------------------
                extra_scrap = {}
                if week == 3 and line_id == "L2" and weekday in ("Thu", "Fri"):
                    bad = 90 if weekday == "Thu" else 120
                    actual["P-E"] -= bad
                    extra_scrap["P-E"] = bad
                    note = ("Burrs on the P-E housings, the cutting insert was worn. "
                            f"Quality blocked {bad} parts, they had to be scrapped.")

                # --- planted story 4: rush order, week 4, line 3 --------------------
                if week == 4 and line_id == "L3" and weekday in ("Thu", "Fri"):
                    actual["P-G"] -= 300
                    actual["P-H"] = 300
                    if weekday == "Thu":
                        demand.append([week, day, weekday, line_id, "P-H", 600, False,
                                       "Rush order customer Hartmann, needed by Friday"])
                    note = ("Sales called at 07:00: customer Hartmann needs 600 P-H by Friday. "
                            "We ran P-H instead of the planned P-G. The production plan was not updated.")

                # --- harmless noise events (the agent must NOT blame these) ---------
                if week == 1 and line_id == "L1" and weekday == "Tue":
                    demand.append([week, day, weekday, line_id, "P-A", -50, True, "Customer reduced order, plan updated"])
                if week == 2 and line_id == "L3" and weekday == "Thu":
                    materials.append([week, day, weekday, line_id, "P-F", "Film roll F-3", 0, "Arrived 2 h late, no impact"])

                # --- write rows -------------------------------------------------------
                for product in sorted(set(plan) | set(actual)):
                    planned_qty = plan.get(product, 0)
                    good = max(0, actual.get(product, 0))
                    production.append([week, day, weekday, line_id, product, planned_qty, good])
                    if good:
                        normal_scrap = int(good * rng.uniform(0.003, 0.006))
                        scrap.append([week, day, weekday, line_id, product,
                                      normal_scrap + extra_scrap.get(product, 0)])
                reports.append([week, day, weekday, line_id, note])

    tables = {
        "production": pd.DataFrame(production, columns=["week", "date", "weekday", "line", "product", "planned_qty", "produced_qty"]),
        "downtime": pd.DataFrame(downtime, columns=["week", "date", "weekday", "line", "machine", "minutes", "reason", "note"]),
        "scrap": pd.DataFrame(scrap, columns=["week", "date", "weekday", "line", "product", "scrap_qty"]),
        "materials": pd.DataFrame(materials, columns=["week", "date", "weekday", "line", "product", "material", "missing_units", "note"]),
        "demand_changes": pd.DataFrame(demand, columns=["week", "date", "weekday", "line", "product", "change_qty", "plan_updated", "note"]),
        "shift_reports": pd.DataFrame(reports, columns=["week", "date", "weekday", "line", "report"]),
        "ground_truth": pd.DataFrame(GROUND_TRUTH, columns=["week", "line", "cause", "missed_kpi"]),
    }
    return tables


def ensure_data_exists() -> None:
    """Write the CSV files once."""
    if all((config.DATA_DIR / f"{name}.csv").exists() for name in ["production", "ground_truth"]):
        return
    for name, table in generate().items():
        table.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    """Load one table by name, e.g. load('production')."""
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv")


def line_info(line_id: str) -> dict:
    """Name, speed and machines of one line."""
    return LINES[line_id]


if __name__ == "__main__":
    for table_name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{table_name}.csv", index=False)
        print(f"{table_name:15s} {len(frame):4d} rows")
