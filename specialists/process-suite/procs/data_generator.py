"""
data_generator.py
=================
FAKE data for five Werk Nord processes that no other copilot covers yet (October 2026).

P2P       purchase orders, goods receipts and supplier invoices (incl. e-invoice format)
SOP       monthly demand forecast vs production capacity per line (Nov 2026 - Mar 2027)
SCHEDULE  next week's 14 jobs on line L3, in the order they were entered
TICKETS   customer service tickets with their intent and data needed
PEOPLE    150 employees: tenure, overtime, absence, training, pay position, left or stayed (history)

PLANTED STORIES
    P1 the same Lager AG invoice arrives twice (a duplicate, different invoice number format)
    P2 Folien KG invoices 6 % above the agreed PO price (price variance)
    P3 Kontakt GmbH bills 500 C-12 more than were received (quantity mismatch)
    P4 two invoices are PDFs, not structured e-invoices (XRechnung / ZUGFeRD style)
    S1 line L3 is overloaded in January (Hartmann project + winter demand)
    J1 the L3 job order switches product family 9 times; a better sequence needs far fewer changeovers
    C1 most tickets are "where is my order?" and can be resolved automatically from data
    H1 attrition risk is high where overtime is high (L3 night shift, from the rush orders)
TRAPS
    a big invoice that matches perfectly; a small price difference inside the 2 % tolerance
"""

import numpy as np
import pandas as pd

from procs import config


def generate(seed: int = 21) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    suppliers = ["Kontakt GmbH", "Lager AG", "Folien KG", "Stahl Nord", "Elbe Steel", "Moto Drives"]
    prices = {"Kontakt GmbH": 2.5, "Lager AG": 480.0, "Folien KG": 85.0, "Stahl Nord": 1.2, "Elbe Steel": 1.25, "Moto Drives": 310.0}
    pos, receipts, invoices = [], [], []
    for i in range(40):
        s = suppliers[i % len(suppliers)]
        qty = int(rng.integers(5, 40)) * (100 if prices[s] < 5 else 1)
        po = f"PO-{5001 + i}"
        pos.append({"po": po, "supplier": s, "qty": qty, "unit_price": prices[s]})
        receipts.append({"po": po, "received_qty": qty})
        inv_qty, inv_price, fmt = qty, prices[s], "XRechnung"
        if po == "PO-5003":
            inv_price = round(prices[s] * 1.06, 2)                   # P2: Folien KG +6 %
        if po == "PO-5013":
            inv_price = round(prices[s] * 1.015, 2)                  # trap: +1.5 %, inside tolerance
        if po == "PO-5007":
            inv_qty = qty + 500                                      # P3: billed more than received
        if po in ("PO-5010", "PO-5022"):
            fmt = "PDF"                                              # P4: not a structured e-invoice
        invoices.append({"invoice": f"INV-{s[:3].upper()}-{8100 + i}", "po": po, "supplier": s, "qty": inv_qty,
                         "unit_price": inv_price, "amount": round(inv_qty * inv_price, 2), "format": fmt})
    dup = dict(invoices[1]); dup["invoice"] = dup["invoice"].replace("-", "/")    # P1: same Lager AG invoice, other number format
    invoices.append(dup)

    months = ["2026-11", "2026-12", "2027-01", "2027-02", "2027-03"]
    sop = []
    for line, cap in [("L1", 19000), ("L2", 13000), ("L3", 25000)]:
        for k, m in enumerate(months):
            base = cap * rng.uniform(0.78, 0.88)
            if line == "L3" and m == "2027-01":
                base = cap * 1.08                                    # S1: Hartmann project + winter demand
            sop.append({"line": line, "month": m, "capacity": cap, "demand": int(base)})

    families = ["P-C", "P-G", "P-F", "P-H"]
    order = ["P-C", "P-G", "P-C", "P-F", "P-G", "P-H", "P-C", "P-F", "P-G", "P-H", "P-C", "P-G", "P-F", "P-C"]   # J1
    schedule = pd.DataFrame([{"job": f"J{i + 1:02d}", "family": f, "hours": float(rng.choice([4, 6, 8])),
                              "due_day": int(rng.integers(2, 6))} for i, f in enumerate(order)])

    intents = [("order status", 0.46), ("return / warranty", 0.18), ("invoice copy", 0.14), ("technical problem", 0.14), ("complaint", 0.08)]
    tickets = []
    for i in range(200):
        intent = rng.choice([x[0] for x in intents], p=[x[1] for x in intents])
        tickets.append({"ticket": f"T-{3001 + i}", "intent": intent, "customer": rng.choice(["Hartmann", "Becker", "Schulz", "Fischer", "Weber"]),
                        "has_order_id": bool(rng.random() < 0.85) if intent == "order status" else bool(rng.random() < 0.6)})

    people = []
    for i in range(150):
        night_l3 = i < 22
        overtime = rng.normal(14, 4) if night_l3 else rng.normal(5, 3)
        tenure = rng.uniform(0.5, 15)
        training = rng.uniform(0, 10) if night_l3 else rng.uniform(5, 30)
        pay = rng.normal(-6 if night_l3 else 0, 5)                   # % vs market
        logit = -3 + 0.18 * overtime - 0.12 * tenure - 0.05 * training - 0.08 * pay
        left = bool(rng.random() < 1 / (1 + np.exp(-logit)))
        people.append({"employee": f"E{i + 1:03d}", "team": "L3 night shift" if night_l3 else rng.choice(["L1", "L2", "L3 day shift", "Office", "Maintenance"]),
                       "overtime_h_month": round(max(0, overtime), 1), "tenure_years": round(tenure, 1), "training_h_year": round(training, 1),
                       "pay_vs_market_pct": round(pay, 1), "left_last_year": left})
    return {"purchase_orders": pd.DataFrame(pos), "receipts": pd.DataFrame(receipts), "invoices": pd.DataFrame(invoices),
            "sop": pd.DataFrame(sop), "schedule": schedule, "tickets": pd.DataFrame(tickets), "people": pd.DataFrame(people)}


TABLES = ["purchase_orders", "receipts", "invoices", "sop", "schedule", "tickets", "people"]


def ensure_data_exists() -> None:
    if all((config.DATA_DIR / f"{t}.csv").exists() for t in TABLES):
        return
    for name, table in generate().items():
        table.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv", keep_default_na=False)
