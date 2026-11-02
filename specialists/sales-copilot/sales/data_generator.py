"""
data_generator.py
=================
Creates FAKE but realistic sales data for January to October 2026.

One row = one customer + one product + one month, with:
    budget_qty, budget_price      the plan for the year
    actual_qty, actual_price      what really happened
    ly_qty, ly_price              last year (2025), same month
    forecast_qty                  what the sales rep predicted at the start of the month

Why fake data? We KNOW the true story behind every variance and every forecast
error (the ground truth), so we can measure how often the copilot is right.

Planted variance stories (October 2026):
    Fischer   P-G volume -40 %   -> VOLUME down  (moved to a competitor after late deliveries)
    Becker    P-E price  -12 %   -> PRICE down   (compensation discount for short deliveries)
    Schulz    P-B -> P-A switch  -> MIX down     (P-B delayed by the C-12 shortage)
    Hartmann  P-H +600 units     -> VOLUME up    (rush order)
    TRAP      Vogel is -28 % vs LAST YEAR, but on budget (last year had a one-off order)
    PATTERN   Fischer slightly below budget Jul-Sep too (each month too small to flag)

Planted forecast stories (all months):
    Anna  (North) accurate            Ben (South) over-forecasts ~18 %
    Clara (West)  under-forecasts ~12 % and is volatile      Product P-H is hard to forecast
"""

import math

import numpy as np
import pandas as pd

from sales import config

LIST_PRICE = {"P-A": 40, "P-B": 65, "P-C": 30, "P-D": 90, "P-E": 120, "P-F": 25, "P-G": 55, "P-H": 70}

REPS = {"Anna": "North", "Ben": "South", "Clara": "West"}
CUSTOMERS = {
    # customer: (region, rep, key customer?, {product: base monthly quantity})
    "Hartmann": ("North", "Anna", True, {"P-G": 2400, "P-H": 300}),
    "Becker": ("North", "Anna", True, {"P-E": 1200, "P-D": 1000}),
    "Krüger": ("North", "Anna", False, {"P-C": 1500, "P-A": 800}),
    "Schulz": ("South", "Ben", False, {"P-A": 1600, "P-B": 1600}),
    "Lenz": ("South", "Ben", False, {"P-D": 600, "P-F": 2000}),
    "Vogel": ("South", "Ben", False, {"P-B": 900, "P-C": 1200}),
    "Weber": ("West", "Clara", False, {"P-C": 1400, "P-A": 1000}),
    "Fischer": ("West", "Clara", False, {"P-G": 1800, "P-F": 1500}),
}
REP_STYLE = {"Anna": (1.00, 0.06), "Ben": (1.18, 0.06), "Clara": (0.88, 0.12)}   # (bias factor, noise)
MONTHS = list(range(1, 11))   # Jan..Oct 2026

TRUTH_VARIANCE = [("Fischer", 10, "volume", "negative"), ("Becker", 10, "price", "negative"),
                  ("Schulz", 10, "mix", "negative"), ("Hartmann", 10, "volume", "positive")]
TRUTH_FORECAST = [("Anna", "accurate"), ("Ben", "over_forecasting"), ("Clara", "under_forecasting")]


def _season(month: int) -> float:
    """Small seasonal wave: a bit more in spring, a bit less in autumn."""
    return 1 + 0.08 * math.sin(2 * math.pi * (month - 3) / 12)


def generate(seed: int = 21) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    rows = []
    for month in MONTHS:
        for customer, (region, rep, key, products) in CUSTOMERS.items():
            discount = 0.05 if key else 0.02
            for product, base in products.items():
                budget_qty = int(round(base * _season(month), -1))
                budget_price = round(LIST_PRICE[product] * (1 - discount), 2)
                actual_qty = int(budget_qty * rng.uniform(0.97, 1.03))
                actual_price = round(budget_price * rng.uniform(0.995, 1.005), 2)
                ly_qty = int(budget_qty / 1.05 * rng.uniform(0.96, 1.04))
                ly_price = round(budget_price * 0.97, 2)
                expected = actual_qty                       # what a perfect forecaster would predict

                # --- planted stories ---------------------------------------------------
                if customer == "Fischer" and product == "P-G" and month in (7, 8, 9):
                    actual_qty = int(actual_qty * 0.95)     # slow decline, too small to flag
                    expected = actual_qty
                if month == 10:
                    if customer == "Fischer" and product == "P-G":
                        actual_qty = int(budget_qty * 0.60)     # 40 % moved to a competitor
                        expected = budget_qty                   # the rep did not see it coming
                    if customer == "Becker" and product == "P-E":
                        actual_price = round(budget_price * 0.88, 2)   # 12 % compensation discount
                    if customer == "Schulz":
                        shift = 800                             # P-B -> P-A, same number of units
                        actual_qty = budget_qty + shift if product == "P-A" else budget_qty - shift
                        expected = budget_qty
                    if customer == "Hartmann" and product == "P-H":
                        actual_qty = budget_qty + 600           # rush order
                        expected = budget_qty
                    if customer == "Vogel" and product == "P-B":
                        ly_qty = int(ly_qty * 1.6)              # TRAP: one-off order last year

                # --- the rep's forecast --------------------------------------------------
                factor, noise = REP_STYLE[rep]
                if product == "P-H":
                    noise = 0.30                                # rush-order product, hard to predict
                forecast_qty = int(expected * factor * rng.uniform(1 - noise, 1 + noise))

                rows.append({
                    "month": month, "month_name": config.MONTH_NAMES[month - 1], "region": region, "rep": rep,
                    "customer": customer, "key_customer": key, "product": product,
                    "budget_qty": budget_qty, "budget_price": budget_price,
                    "actual_qty": actual_qty, "actual_price": actual_price,
                    "ly_qty": ly_qty, "ly_price": ly_price, "forecast_qty": forecast_qty,
                })

    lines = pd.DataFrame(rows)
    for prefix, qty, price in [("budget", "budget_qty", "budget_price"), ("actual", "actual_qty", "actual_price"),
                               ("ly", "ly_qty", "ly_price")]:
        lines[f"{prefix}_rev"] = (lines[qty] * lines[price]).round(2)

    notes = [
        (10, "Fischer", "Fischer purchasing told us they moved about 40 percent of their P-G volume to a competitor "
                        "after our late deliveries in October."),
        (10, "Becker", "Approved a one-time 12 percent discount on P-E for Becker as compensation for the short "
                       "deliveries in October. Approved by the sales director."),
        (10, "Schulz", "Schulz switched part of their P-B demand to the cheaper P-A because P-B was delayed "
                       "by the C-12 component shortage."),
        (10, "Hartmann", "Hartmann placed a rush order for 600 P-H for a new customer project."),
        (10, "Vogel", "Vogel: last October included a one-time project order. This year is normal business, in line with plan."),
        (9, "Fischer", "Fischer asked for shorter lead times on P-G and mentioned they are talking to other suppliers."),
        (8, "Ben", "Ben's forecast again includes pipeline deals that are not signed yet (Lenz expansion, Vogel new line)."),
        (5, "Ben", "Ben added 20 percent upside to the Schulz forecast because the customer 'sounded positive'."),
        (9, "Clara", "Clara keeps her forecasts low to be safe. Weber and Fischer usually order more than she enters."),
        (6, "Clara", "Clara's forecasts swing a lot from month to month, she updates them only once per quarter."),
        (7, "Anna", "Anna updates her forecasts every week from the customers' delivery schedules."),
        (3, "Hartmann", "Hartmann P-H orders come in project bursts, very hard to predict."),
        (4, "Krüger", "Routine call with Krüger, business stable."),
        (6, "Lenz", "Lenz visit: volumes as planned."),
    ]
    note_frame = pd.DataFrame([{"note_id": f"CRM-{i + 1:03d}", "month": m, "partner": p, "text": t}
                               for i, (m, p, t) in enumerate(notes)])
    return {
        "sales_lines": lines,
        "crm_notes": note_frame,
        "truth_variance": pd.DataFrame(TRUTH_VARIANCE, columns=["customer", "month", "driver", "direction"]),
        "truth_forecast": pd.DataFrame(TRUTH_FORECAST, columns=["rep", "pattern"]),
    }


def ensure_data_exists() -> None:
    if (config.DATA_DIR / "sales_lines.csv").exists():
        return
    for name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv")


if __name__ == "__main__":
    for table_name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{table_name}.csv", index=False)
        print(f"{table_name:15s} {len(frame):4d} rows")
