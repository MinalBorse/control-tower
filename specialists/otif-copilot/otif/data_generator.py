"""
data_generator.py
=================
Creates FAKE but realistic delivery data for 4 weeks (Mon 5 Oct to Fri 30 Oct 2026).

Why fake data? Because then we KNOW the true cause of every failed delivery
(the "ground truth"), so we can measure how often the copilot is right.

OUTBOUND (our deliveries to 5 customers): 4 order lines per customer per day = 400 lines.
INBOUND  (deliveries from 4 suppliers to us): 1 delivery per supplier per day = 80 receipts.

Dates are stored as "business day numbers" (day 0 = Mon 5 Oct, day 19 = Fri 30 Oct),
so "2 days late" simply means delivered_day - promised_day = 2. Weekends are skipped.

Planted stories (the answer key):
OUTBOUND
  W2 Becker  (key)  P-E delivered half  -> stock_out       (M-05 breakdown stopped P-E production)
  W3 Schulz         P-B 2 days late     -> late_production (component C-12 from Kontakt GmbH missing)
  W3 Weber          Friday 1 day late   -> carrier_delay   (A7 motorway closed)
  W4 Fischer        P-G 2 days late     -> late_production (Hartmann rush order took the line)
  W4 Weber          10 % short, 2 lines -> picking_error   (stock was there, wrong pallet)
  traps: W2 Hartmann moved a date ITSELF (not a failure); W1 Schulz one single late line.
INBOUND
  Kontakt GmbH  W3 truck breakdown      -> transport_delay
  Lager AG      W2 backorder + 2 short  -> supplier_shortage
  Folien KG     EVERY Monday 1 day late -> late_dispatch (recurring!) + one quality rejection
  Stahl Nord    perfect; trap: 1 % rejected, within tolerance
"""

from datetime import date, timedelta

import numpy as np
import pandas as pd

from otif import config

FIRST_MONDAY = date(2026, 10, 5)
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri"]
WEEKS = 4


def day_to_date(day: int) -> date:
    """Business day number -> calendar date (skips weekends)."""
    return FIRST_MONDAY + timedelta(weeks=day // 5, days=day % 5)


def week_of(day: int) -> int:
    return day // 5 + 1


# ---------------------------------------------------------------------------
# Outbound master data
# ---------------------------------------------------------------------------
CUSTOMERS = {
    "Hartmann": {"key": True, "carrier": "SpeedTrans", "products": ["P-G", "P-H"]},
    "Becker": {"key": True, "carrier": "Nordlog", "products": ["P-E", "P-D"]},
    "Schulz": {"key": False, "carrier": "SpeedTrans", "products": ["P-A", "P-B"]},
    "Weber": {"key": False, "carrier": "Nordlog", "products": ["P-C", "P-A"]},
    "Fischer": {"key": False, "carrier": "Nordlog", "products": ["P-G", "P-F"]},
}

# ---------------------------------------------------------------------------
# Inbound master data (also written to supplier_terms.csv; contracts are in data/docs)
# ---------------------------------------------------------------------------
SUPPLIERS = {
    "Kontakt GmbH": {"materials": [("C-12", 2.50, 2000)], "transit_days": 1, "penalty_pct_per_day": 1.0},
    "Lager AG": {"materials": [("SB-12-SET", 480.0, 2), ("BRG-6205", 35.0, 40)], "transit_days": 2, "penalty_pct_per_day": 1.0},
    "Folien KG": {"materials": [("F-3 film roll", 85.0, 60)], "transit_days": 1, "penalty_pct_per_day": 2.0},
    "Stahl Nord": {"materials": [("Steel blank S-40", 12.0, 500)], "transit_days": 1, "penalty_pct_per_day": 1.0},
}
PENALTY_CAP_PCT = 5.0          # max penalty per delivery, % of its value
SHORTFALL_PENALTY_PCT = 5.0    # % of the value that was missing

GROUND_TRUTH_OUTBOUND = [
    ("Becker", 2, "stock_out", "in_full"),
    ("Schulz", 3, "late_production", "on_time"),
    ("Weber", 3, "carrier_delay", "on_time"),
    ("Fischer", 4, "late_production", "on_time"),
    ("Weber", 4, "picking_error", "in_full"),
]
GROUND_TRUTH_INBOUND = [
    ("Kontakt GmbH", "transport_delay", "improvement_request"),
    ("Lager AG", "supplier_shortage", "improvement_request"),
    ("Folien KG", "late_dispatch", "formal_warning"),
    ("Stahl Nord", "none", "on_target"),
]

PRODUCTION_EVENTS = [
    (2, "P-E", "breakdown", "Machine M-05 on line L2 broke down on Wednesday for 12 hours, P-E output was lost."),
    (3, "P-B", "material_shortage", "Component C-12 from Kontakt GmbH was missing on Tue and Wed, P-B could not be built."),
    (4, "P-G", "rush_order", "A rush order for Hartmann (P-H) took over line L3 on Thu and Fri, planned P-G was moved."),
]


def _outbound(rng) -> tuple[pd.DataFrame, list]:
    rows, notes = [], []
    line_no = 0
    for day in range(WEEKS * 5):
        week, weekday = week_of(day), WEEKDAYS[day % 5]
        for customer, info in CUSTOMERS.items():
            for slot in range(4):
                line_no += 1
                product = info["products"][slot % 2]
                qty = int(rng.choice([100, 150, 200, 250, 300]))
                row = {
                    "line_id": f"SO-{line_no:04d}", "week": week, "weekday": weekday, "customer": customer,
                    "key_customer": info["key"], "product": product, "order_qty": qty, "carrier": info["carrier"],
                    "original_promised_day": day, "promised_day": day,
                    "ready_day": day - 2, "shipped_day": day - 1, "delivered_day": day,
                    "stock_available": True, "delivered_qty": qty,
                }
                # 1) Becker W2 Thu/Fri: no P-E in stock (M-05 breakdown) -> half quantity
                if customer == "Becker" and week == 2 and weekday in ("Thu", "Fri") and product == "P-E":
                    row["stock_available"] = False
                    row["delivered_qty"] = qty // 2
                # 2) Schulz W3 Wed-Fri: P-B produced late (C-12 shortage) -> 2 days late
                if customer == "Schulz" and week == 3 and weekday in ("Wed", "Thu", "Fri") and product == "P-B":
                    row.update(ready_day=day + 1, shipped_day=day + 1, delivered_day=day + 2)
                # 3) Weber W3 Fri: carrier delay -> shipped on time, delivered 1 day late
                if customer == "Weber" and week == 3 and weekday == "Fri":
                    row["delivered_day"] = day + 1
                # 4) Fischer W4 Thu/Fri: P-G displaced by the rush order -> 2 days late
                if customer == "Fischer" and week == 4 and weekday in ("Thu", "Fri") and product == "P-G":
                    row.update(ready_day=day + 1, shipped_day=day + 1, delivered_day=day + 2)
                # 5) Weber W4 Mon: picking error on 2 lines, stock WAS available
                if customer == "Weber" and week == 4 and weekday == "Mon" and slot < 2:
                    row["delivered_qty"] = int(qty * 0.9)
                # TRAP: Hartmann W2 Tue asked to move 2 lines to Thursday -> revised promise is met
                if customer == "Hartmann" and week == 2 and weekday == "Tue" and slot < 2:
                    row.update(promised_day=day + 2, ready_day=day, shipped_day=day + 1, delivered_day=day + 2)
                # TRAP: Schulz W1 Wed one line 1 day late -> 95 %, still on target
                if customer == "Schulz" and week == 1 and weekday == "Wed" and slot == 0:
                    row["delivered_day"] = day + 1
                rows.append(row)

    def note(day, source, customer, text):
        notes.append([f"N-{len(notes) + 1:03d}", week_of(day), WEEKDAYS[day % 5], source, customer, text])

    note(7, "warehouse", "Becker", "The P-E shelf was empty, only half of Becker's order could be picked. "
                                   "P-E production stopped after the M-05 breakdown on Wednesday.")
    note(9, "customer", "Becker", "Becker purchasing: we received only half of the P-E quantity two days in a row. "
                                  "Our assembly line is waiting for parts.")
    note(12, "planning", "Schulz", "P-B is not ready for the Schulz shipments. Component C-12 is missing at line L1, "
                                   "expected delay about two days.")
    note(14, "carrier", "Weber", "Nordlog: the A7 motorway was fully closed after an accident. All tours to the north, "
                                 "including Weber, arrive one day later.")
    note(18, "planning", "Fischer", "A rush order for Hartmann P-H took over line L3. P-G for Fischer moves to next week.")
    note(19, "customer", "Fischer", "Fischer purchasing: our P-G deliveries are late, please confirm new dates.")
    note(15, "warehouse", "Weber", "A picker took the wrong pallet size for Weber, two lines were 10 percent short. "
                                   "Enough stock was on the shelf.")
    note(6, "customer", "Hartmann", "Hartmann asked to move Tuesday's delivery to Thursday because their goods "
                                    "receipt is closed for stock-taking.")
    note(2, "carrier", "Schulz", "SpeedTrans: one pallet for Schulz missed the evening truck and arrived the next morning.")
    for day in (0, 5, 10, 16):
        note(day, "warehouse", "", "Routine shift: all picks completed, trucks loaded on time.")
    return pd.DataFrame(rows), notes


def _inbound(rng) -> tuple[pd.DataFrame, list]:
    rows, notes = [], []
    receipt_no = 0
    for day in range(WEEKS * 5):
        week, weekday = week_of(day), WEEKDAYS[day % 5]
        for supplier, info in SUPPLIERS.items():
            material, price, qty = info["materials"][day % len(info["materials"])]
            if supplier == "Lager AG" and week == 2 and weekday == "Wed":
                material, price, qty = info["materials"][0]   # the spindle bearing set SB-12-SET (see the supplier note)
            receipt_no += 1
            row = {
                "receipt_id": f"GR-{receipt_no:04d}", "week": week, "weekday": weekday, "supplier": supplier,
                "material": material, "unit_price": price, "ordered_qty": qty, "due_day": day,
                "shipped_day": day - info["transit_days"], "received_day": day, "received_qty": qty, "rejected_qty": 0,
            }
            if supplier == "Kontakt GmbH" and week == 3 and weekday in ("Tue", "Wed", "Thu"):
                row["received_day"] = day + (2 if weekday in ("Tue", "Wed") else 1)     # shipped on time, truck broke down
                if weekday == "Wed":
                    row["received_qty"] = int(qty * 0.7)
            if supplier == "Lager AG" and week == 2 and weekday == "Wed":
                row.update(shipped_day=day, received_day=day + 2)                       # backorder, shipped late
            if supplier == "Lager AG" and week == 2 and weekday in ("Thu", "Fri"):
                row["received_qty"] = qty // 2                                           # not enough stock
            if supplier == "Folien KG" and weekday == "Mon":
                row.update(shipped_day=day, received_day=day + 1)                       # recurring late dispatch
            if supplier == "Folien KG" and week == 4 and weekday == "Thu":
                row["rejected_qty"] = int(qty * 0.05)                                    # quality rejection
            if supplier == "Stahl Nord" and week == 2 and weekday == "Fri":
                row["rejected_qty"] = int(qty * 0.01)                                    # TRAP: within tolerance
            rows.append(row)

    def note(day, supplier, text):
        notes.append([f"S-{len(notes) + 1:03d}", week_of(day), WEEKDAYS[day % 5], "supplier", supplier, text])

    note(11, "Kontakt GmbH", "Kontakt GmbH: our truck broke down near Kassel. The C-12 delivery will arrive on Thursday.")
    note(12, "Kontakt GmbH", "Kontakt GmbH: only 70 percent of the C-12 quantity fitted on the replacement truck.")
    note(7, "Lager AG", "Lager AG: SB-12-SET is on backorder from our bearing manufacturer, delivery on Friday.")
    note(8, "Lager AG", "Lager AG: our stock is too low, we can only deliver half of the quantity this week.")
    for day in (0, 5, 10, 15):
        note(day, "Folien KG", "Folien KG: dispatch planning only starts on Monday morning, so the truck left one day later than planned.")
    note(18, "Folien KG", "Goods receipt: 5 percent of the F-3 film rolls were rejected, wrinkled film and damaged edges.")
    note(9, "Stahl Nord", "Goods receipt: 1 percent of the steel blanks rejected for surface rust, within the agreed tolerance.")
    return pd.DataFrame(rows), notes


def generate(seed: int = 11) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    outbound, out_notes = _outbound(rng)
    inbound, in_notes = _inbound(rng)
    note_columns = ["note_id", "week", "weekday", "source", "partner", "text"]
    terms = pd.DataFrame([
        {"supplier": s, "transit_days": i["transit_days"], "penalty_pct_per_day": i["penalty_pct_per_day"],
         "penalty_cap_pct": PENALTY_CAP_PCT, "shortfall_penalty_pct": SHORTFALL_PENALTY_PCT,
         "otif_target_pct": config.SUPPLIER_TARGET_PCT} for s, i in SUPPLIERS.items()])
    return {
        "outbound_lines": outbound,
        "inbound_receipts": inbound,
        "notes": pd.DataFrame(out_notes + in_notes, columns=note_columns),
        "production_events": pd.DataFrame(PRODUCTION_EVENTS, columns=["week", "product", "event", "note"]),
        "supplier_terms": terms,
        "truth_outbound": pd.DataFrame(GROUND_TRUTH_OUTBOUND, columns=["customer", "week", "cause", "failed_part"]),
        "truth_inbound": pd.DataFrame(GROUND_TRUTH_INBOUND, columns=["supplier", "cause", "level"]),
    }


def ensure_data_exists() -> None:
    if (config.DATA_DIR / "outbound_lines.csv").exists():
        return
    for name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv")


if __name__ == "__main__":
    for table_name, frame in generate().items():
        frame.to_csv(config.DATA_DIR / f"{table_name}.csv", index=False)
        print(f"{table_name:18s} {len(frame):4d} rows")
