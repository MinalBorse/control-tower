"""
data_generator.py
=================
Fake but realistic data for four areas, October 2026 (weeks 1-4, same calendar as
the other Werk Nord copilots). We know the true story behind every problem, so the
copilot can be measured.

FINANCE      weekly invoices Jul-Oct, payments, terms        -> receivables, DSO, overdue
CONTROLLING  cost centres actual vs budget (Sep, Oct)          -> cost variances, EBIT
STOCK        weekly stock of 12 items                          -> coverage, stock-outs, excess
PALLETS      weekly exchange pallets with the two carriers     -> open pallet balances

Planted stories:
  Becker blocks payment of invoices due in October (dispute about the short P-E deliveries)
  Fischer pays a little later every month (+2, +8, +15, +22 days) -> early warning
  Maintenance costs +38 % in October (express spare part + overtime for the M-05 repair)
  Logistics costs +14 % (express freight to replace late deliveries)
  L3 costs +9 % (overtime for the Hartmann rush order)
  No spare SB-12-SET in stock in weeks 1-2 (the M-05 repair had to wait for Lager AG)
  P-E stock-out in week 2 (M-05 breakdown) and C-12 almost gone in week 3 (Kontakt truck)
  P-B stock keeps growing (production follows Ben's ~18 % too high forecasts)
  P-G stock piles up in week 4 (Fischer moved volume to a competitor)
  Nordlog stops returning empty pallets on the delayed A7 tours (weeks 3-4)
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from fincon import config

OCT_WEEK_END = {1: date(2026, 10, 9), 2: date(2026, 10, 16), 3: date(2026, 10, 23), 4: date(2026, 10, 30)}

# ---------------------------------------------------------------------------
# Finance master data (monthly revenue roughly matches the Sales copilot)
# ---------------------------------------------------------------------------
CUSTOMERS = {   # customer: (payment terms in days, monthly revenue EUR)
    "Hartmann": (45, 140_000), "Becker": (45, 213_000), "Krüger": (30, 72_000), "Schulz": (30, 158_000),
    "Lenz": (30, 98_000), "Vogel": (30, 88_000), "Weber": (30, 77_000), "Fischer": (30, 128_000),
}
FISCHER_DAYS_LATE = {7: 2, 8: 8, 9: 15, 10: 22}       # by invoice month: Fischer pays later and later

# The October revenue figures come from the Sales copilot (actual and budget).
REVENUE = {"Sep": (1_012_163, 1_016_410), "Oct": (937_663, 975_969)}
COGS_RATE = 0.45     # material cost share of revenue (a simplification, see README)

COST_CENTERS = {     # cost centre: (monthly budget EUR, October actual factor)
    "L1 Assembly": (110_000, 1.01), "L2 Machining": (90_000, 1.04), "L3 Packaging": (105_000, 1.09),
    "Maintenance": (38_000, 1.38), "Logistics": (52_000, 1.14), "Sales & admin": (55_000, 1.00),
}
COST_REASONS = {
    "L2 Machining": "rework and scrap after the worn cutting insert (week 3)",
    "L3 Packaging": "overtime for the Hartmann rush order (week 4)",
    "Maintenance": "express delivery of the SB-12-SET bearing set and 12 hours of overtime for the M-05 repair",
    "Logistics": "express freight to replace short and late deliveries (Becker, Schulz)",
}

# ---------------------------------------------------------------------------
# Stock master data
# ---------------------------------------------------------------------------
ITEMS = {   # item: (type, unit cost EUR, weekly demand, lead time weeks, minimum stock units)
    "P-A": ("finished", 22, 800, 1, 0), "P-B": ("finished", 36, 600, 1, 0), "P-C": ("finished", 16, 950, 1, 0),
    "P-D": ("finished", 50, 370, 1, 0), "P-E": ("finished", 66, 280, 1, 0), "P-F": ("finished", 14, 810, 1, 0),
    "P-G": ("finished", 30, 970, 1, 0), "P-H": ("finished", 38, 70, 1, 0),
    "SB-12-SET": ("spare part", 480, 0.1, 2, 1), "BRG-6205": ("spare part", 35, 0.5, 2, 2),
    "C-12": ("raw material", 2.5, 9000, 1, 0), "F-3 film roll": ("raw material", 85, 60, 1, 0),
}
COVERAGE = {   # weeks of demand on hand per October week (None = use normal 2.5-3.5 weeks)
    "P-B": [6.0, 7.0, 8.2, 9.1],        # production follows Ben's too-high forecasts
    "P-G": [3.0, 3.1, 3.4, 8.5],        # Fischer moved volume away in week 4
    "P-E": [2.6, 0.0, 1.5, 2.8],        # stock-out after the M-05 breakdown
    "C-12": [1.2, 1.1, 0.2, 1.0],       # Kontakt truck breakdown
}
SPARE_UNITS = {"SB-12-SET": [0, 0, 1, 1], "BRG-6205": [4, 4, 3, 4]}

# ---------------------------------------------------------------------------
# Pallet master data
# ---------------------------------------------------------------------------
CARRIERS = {"SpeedTrans": 4, "Nordlog": 6}   # open balance at the start of October
PALLETS_SENT = {"SpeedTrans": 70, "Nordlog": 95}  # full pallets per week

TRUTH = [
    # area, partner/item, story
    ("finance", "Becker", "blocked_payment"), ("finance", "Fischer", "paying_later"),
    ("controlling", "Maintenance", "over_budget"), ("controlling", "Logistics", "over_budget"),
    ("controlling", "L3 Packaging", "over_budget"),
    ("stock", "P-B", "excess"), ("stock", "P-G", "excess"), ("stock", "P-E", "stock_out"),
    ("stock", "SB-12-SET", "below_minimum"), ("stock", "C-12", "risk"),
    ("pallets", "Nordlog", "over_limit"),
]


def generate(seed: int = 5) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)

    # --- invoices: one per customer per week, Mondays from 6 July to 26 October -----------
    invoices = []
    monday = date(2026, 7, 6)
    number = 0
    while monday <= date(2026, 10, 26):
        for customer, (terms, monthly) in CUSTOMERS.items():
            number += 1
            amount = round(monthly / 4.33 * rng.uniform(0.95, 1.05), 2)
            due = monday + timedelta(days=terms)
            paid = due + timedelta(days=int(rng.integers(-3, 4)))
            status = "paid"
            if customer == "Fischer":
                paid = due + timedelta(days=FISCHER_DAYS_LATE[monday.month] + int(rng.integers(-1, 2)))
            if customer == "Becker" and date(2026, 10, 14) <= due <= date(2026, 10, 30):
                paid, status = None, "disputed"       # blocked after the short deliveries
            invoices.append({"invoice_id": f"INV-{number:04d}", "customer": customer, "issued": monday, "due": due,
                             "amount": amount, "paid_on": paid, "status": status})
        monday += timedelta(days=7)

    # --- cost centres: September on budget, October with the planted overruns -------------
    costs = []
    for center, (budget, factor) in COST_CENTERS.items():
        costs.append({"month": "Sep", "cost_center": center, "budget": budget,
                      "actual": round(budget * rng.uniform(0.98, 1.02)), "reason": ""})
        costs.append({"month": "Oct", "cost_center": center, "budget": budget, "actual": round(budget * factor),
                      "reason": COST_REASONS.get(center, "")})

    # --- stock: weekly snapshot per item -----------------------------------------------------
    stock = []
    for item, (kind, cost, demand, lead, minimum) in ITEMS.items():
        for week in config.WEEKS:
            if item in SPARE_UNITS:
                on_hand = SPARE_UNITS[item][week - 1]
            else:
                planned = COVERAGE.get(item, [None] * 4)[week - 1]
                # "is None", not "or": 0.0 (a planned stock-out) must stay 0.0, it is not "missing"
                weeks_cover = planned if planned is not None else rng.uniform(2.5, 3.5)
                on_hand = int(round(demand * weeks_cover))
            stock.append({"week": week, "item": item, "type": kind, "unit_cost": cost, "weekly_demand": demand,
                          "lead_time_weeks": lead, "min_stock": minimum, "on_hand": on_hand})

    # --- pallets: sent full, returned empty, per carrier per week ------------------------------
    pallets = []
    for carrier, opening in CARRIERS.items():
        balance = opening
        for week in config.WEEKS:
            sent = PALLETS_SENT[carrier] + int(rng.integers(-5, 6))
            returned = sent + int(rng.integers(-2, 3))
            note = ""
            if carrier == "Nordlog" and week in (3, 4):
                returned = sent - (25 if week == 3 else 27)
                note = "A7 closed: delayed tours, drivers did not take empty pallets back"
            balance += sent - returned
            pallets.append({"week": week, "partner": carrier, "sent": sent, "returned": returned,
                            "balance": balance, "note": note})

    return {"invoices": pd.DataFrame(invoices), "cost_centers": pd.DataFrame(costs), "stock": pd.DataFrame(stock),
            "pallets": pd.DataFrame(pallets), "truth": pd.DataFrame(TRUTH, columns=["area", "subject", "story"])}


def ensure_data_exists() -> None:
    if (config.DATA_DIR / "invoices.csv").exists():
        return
    for name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    ensure_data_exists()
    frame = pd.read_csv(config.DATA_DIR / f"{name}.csv")
    for column in ("issued", "due", "paid_on"):
        if column in frame:
            frame[column] = pd.to_datetime(frame[column])
    return frame


if __name__ == "__main__":
    for table_name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{table_name}.csv", index=False)
        print(f"{table_name:13s} {len(frame):4d} rows")
