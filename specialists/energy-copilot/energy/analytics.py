"""
analytics.py
============
ENERGY OPTIMISATION: move FLEXIBLE electricity loads to cheaper hours, without touching production. Code only.

    cost per month = energy (kWh x hourly price, per working day x 22) + demand charge (the month's highest kW x 120 EUR
                     per kW and YEAR / 12). The first version used 120 EUR per kW and MONTH, about 12 times too high,
                     and claimed a saving of 76k EUR a month. Check your own grid tariff: these rates are assumptions.

Prices (assumptions): night 22-6 h 0.14 EUR/kWh, day 0.22, evening peak 17-20 h 0.32.
The search is EXACT: every allowed start hour of every flexible load is tried (a few thousand combinations), and
the cheapest plan wins. Production (the base load) is never moved.

PLANTED STORY: the heat-treatment furnace runs in the evening peak, on top of production: the most expensive hours
and the highest demand peak of the day.
TRAP: the production lines are NOT flexible and must not be moved.
"""

from itertools import product

import pandas as pd

DEMAND_CHARGE_EUR_PER_KW_YEAR = 120
WORKING_DAYS = 22


def price(hour: int) -> float:
    return 0.32 if 17 <= hour < 20 else 0.14 if (hour >= 22 or hour < 6) else 0.22


def base_load(hour: int) -> int:
    return 1200 if 6 <= hour < 22 else 400                       # production: NOT flexible


FLEXIBLE = [   # name, kW, hours, allowed start hours, start today
    ("heat-treatment furnace", 600, 3, list(range(0, 22)), 17),
    ("compressed-air storage", 200, 4, list(range(0, 21)), 8),
    ("forklift and EV charging", 150, 4, [18, 19, 20, 21, 22, 23, 0, 1, 2], 18),
]


def profile(starts: list[int]) -> list[float]:
    load = [float(base_load(h)) for h in range(24)]
    for (name, kw, hours, _, _), s in zip(FLEXIBLE, starts):
        for k in range(hours):
            load[(s + k) % 24] += kw
    return load


def month_cost(load: list[float]) -> dict:
    """One typical working day's profile, scaled to a month."""
    energy = sum(kw * price(h) for h, kw in enumerate(load)) * WORKING_DAYS
    demand = max(load) * DEMAND_CHARGE_EUR_PER_KW_YEAR / 12
    return {"energy_eur": round(energy), "demand_eur": round(demand), "total_eur": round(energy + demand), "peak_kw": max(load)}


def optimise() -> dict:
    today = [f[4] for f in FLEXIBLE]
    best, best_cost = today, month_cost(profile(today))["total_eur"]
    for starts in product(*[f[3] for f in FLEXIBLE]):
        c = month_cost(profile(list(starts)))["total_eur"]
        if c < best_cost:
            best, best_cost = list(starts), c
    now, new = month_cost(profile(today)), month_cost(profile(best))
    return {"today": now, "optimised": new, "starts_today": dict(zip([f[0] for f in FLEXIBLE], today)),
            "starts_optimised": dict(zip([f[0] for f in FLEXIBLE], best)),
            "saving_per_month_eur": now["total_eur"] - new["total_eur"],
            "saving_pct": round((1 - new["total_eur"] / now["total_eur"]) * 100, 1)}


def hourly_table() -> pd.DataFrame:
    o = optimise()
    return pd.DataFrame({"hour": range(24), "price": [price(h) for h in range(24)], "production_kw": [base_load(h) for h in range(24)],
                         "today_kw": profile(list(o["starts_today"].values())), "optimised_kw": profile(list(o["starts_optimised"].values()))})


def evaluate() -> dict:
    o = optimise()
    furnace = o["starts_optimised"]["heat-treatment furnace"]
    t = hourly_table()
    return {"Optimisation saves money": o["saving_per_month_eur"] > 0,
            "Furnace moved out of the evening peak": not any(17 <= (furnace + k) % 24 < 20 for k in range(3)),
            "Demand peak lower": o["optimised"]["peak_kw"] < o["today"]["peak_kw"],
            "Trap: production load unchanged": t["production_kw"].tolist() == [base_load(h) for h in range(24)]}
