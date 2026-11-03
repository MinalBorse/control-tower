"""
data_generator.py
=================
FAKE but realistic order-to-cash data for Werk Nord, October 2026: every step from the price quote to
the money in the bank. We know the true story behind every number, so the command center can be measured.

TABLES (CSV in data/):
    customers, products     master data (currency, key customer, payment terms; price, cost, pallets, tariff class)
    price_history           24 months of price and quantity per product (for price elasticity)
    orders                  120 orders in October (list price, discount, rush flag)
    picks                   warehouse pick locations per order (x, y in metres) in the CURRENT order
    shipments               pallets per order and the truck they went on (current: first come, first loaded)
    freight_invoices        carrier invoices vs the agreed rate
    customs                 export declarations: declared vs correct tariff class
    payments                invoice, due date, paid date, currency, exchange rate at invoice and at payment
    fx                      daily exchange rates (USD, CHF, GBP per EUR)
    ground_truth            the answer key

Tariff classes are SYNTHETIC ("TC-01" ...) on purpose: we must not pretend to know real customs codes.

PLANTED STORIES
    O1  Atlanta Tools rush order ORD-1077: 12 % discount (policy 5 %), picked late, missed the truck,
        express freight, WRONG tariff class -> customs hold, late -> penalty, paid 20 days late in USD
        while the dollar fell  ->  an order that looked profitable LOST money
    O2  sales rep "Ben" gives discounts above policy without approval (price leakage)
    O3  carrier SpeedTrans bills a fuel surcharge that is not in the contract
    O4  picking: the current pick order walks far more than needed
    O5  truck loading: first-come-first-loaded uses more trucks than needed
TRAPS
    T1  Hartmann (key customer) gets 9 %: inside the 10 % key-customer policy
    T2  Zurich Precision pays in CHF and the franc ROSE: an FX GAIN, not a problem
    T3  a vague product description on a declaration whose tariff class is CORRECT
"""

import numpy as np
import pandas as pd

from o2c import config

CUSTOMERS = [   # name, country, currency, key customer?, payment days, sales rep
    ("Hartmann", "DE", "EUR", True, 45, "Anna"), ("Becker", "DE", "EUR", True, 45, "Anna"), ("Krüger", "DE", "EUR", False, 30, "Anna"),
    ("Schulz", "DE", "EUR", False, 30, "Ben"), ("Lenz", "DE", "EUR", False, 30, "Ben"), ("Vogel", "AT", "EUR", False, 30, "Ben"),
    ("Weber", "DE", "EUR", False, 30, "Clara"), ("Fischer", "DE", "EUR", False, 30, "Clara"),
    ("Atlanta Tools Inc", "US", "USD", False, 30, "Clara"), ("Zurich Precision AG", "CH", "CHF", False, 30, "Anna"),
    ("Midlands Engineering Ltd", "GB", "GBP", False, 30, "Ben"), ("Istanbul Makina", "TR", "EUR", False, 30, "Clara"),
]
PRODUCTS = [   # product, list price EUR, unit cost EUR, units per pallet, correct tariff class, elasticity
    ("P-A", 40, 24, 40, "TC-01", -1.3), ("P-B", 65, 38, 30, "TC-02", -1.2), ("P-C", 30, 19, 50, "TC-01", -1.5),
    ("P-D", 90, 55, 20, "TC-03", -1.1), ("P-E", 120, 70, 15, "TC-05", -0.9), ("P-F", 25, 16, 60, "TC-04", -1.6),
    ("P-G", 55, 33, 35, "TC-02", -2.0), ("P-H", 70, 41, 25, "TC-03", -1.0),
]
FX_START = {"USD": 1.10, "CHF": 0.95, "GBP": 0.86}       # units of foreign currency per 1 EUR


def generate(seed: int = 12) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    customers = pd.DataFrame(CUSTOMERS, columns=["customer", "country", "currency", "key", "payment_days", "rep"])
    products = pd.DataFrame(PRODUCTS, columns=["product", "list_price", "unit_cost", "units_per_pallet", "tariff_class", "elasticity"])

    # ---- price history: quantity follows the price with each product's elasticity (log-log model) ----
    history = []
    for p in PRODUCTS:
        for m in range(24):
            price = p[1] * rng.uniform(0.85, 1.10)
            qty = 1000 * (price / p[1]) ** p[5] * rng.lognormal(0, 0.05)
            history.append({"product": p[0], "month": m, "price": round(price, 2), "qty": int(qty)})

    # ---- daily FX: the dollar FALLS in October (more dollars per euro), the franc RISES ----
    days = pd.date_range("2026-09-01", "2026-12-15", freq="D")
    fx = pd.DataFrame({"date": days.strftime("%Y-%m-%d"),
                       "USD": FX_START["USD"] * (1 + np.linspace(0, 0.045, len(days))) + rng.normal(0, 0.002, len(days)),
                       "CHF": FX_START["CHF"] * (1 - np.linspace(0, 0.03, len(days))) + rng.normal(0, 0.001, len(days)),
                       "GBP": FX_START["GBP"] + rng.normal(0, 0.002, len(days))}).round(4)

    # ---- orders ----
    orders = []
    for i in range(120):
        c = CUSTOMERS[int(rng.integers(0, len(CUSTOMERS)))]
        p = PRODUCTS[int(rng.integers(0, len(PRODUCTS)))]
        limit = config.MAX_DISCOUNT_PCT["key" if c[3] else "standard"]
        discount = round(float(rng.uniform(0, limit)), 1)
        if c[5] == "Ben" and i % 4 == 0:
            discount = round(float(rng.uniform(limit + 3, limit + 8)), 1)            # O2: above policy, no approval
        day = 1 + i % 28
        orders.append({"order_id": f"ORD-{1001 + i}", "date": f"2026-10-{day:02d}", "customer": c[0], "product": p[0],
                       # 2-12 pallets per order: realistic sizes create a real truck-packing problem
                       "qty": int(rng.integers(20, 120)) * p[3] // 10, "list_price": p[1], "discount_pct": discount, "rush": False,
                       "discount_approved": discount <= limit})
    # O1 and T1 (fixed orders, so the story is always the same)
    orders[76] = {"order_id": "ORD-1077", "date": "2026-10-12", "customer": "Atlanta Tools Inc", "product": "P-E", "qty": 300,
                  "list_price": 120, "discount_pct": 15.0, "rush": True, "discount_approved": False}
    orders[90] = {"order_id": "ORD-1091", "date": "2026-10-15", "customer": "Hartmann", "product": "P-G", "qty": 420,
                  "list_price": 55, "discount_pct": 9.0, "rush": False, "discount_approved": True}
    orders = pd.DataFrame(orders)
    orders["net_price"] = (orders["list_price"] * (1 - orders["discount_pct"] / 100)).round(2)

    # ---- picks: 5 locations per order on a 60 m x 40 m warehouse grid, in the order printed on the list ----
    picks = []
    for o in orders.itertuples():
        for n in range(5):
            picks.append({"order_id": o.order_id, "seq": n, "x": round(float(rng.uniform(0, 60)), 1), "y": round(float(rng.uniform(0, 40)), 1)})
    picks = pd.DataFrame(picks)

    # ---- shipments: Werk Nord consolidates and ships on TUESDAYS and THURSDAYS ----
    # current loading = first come, first loaded (a new truck when the next order does not fit)
    unit_pallet = products.set_index("product")["units_per_pallet"]

    def ship_day(order_date: str) -> str:
        d = pd.Timestamp(order_date) + pd.Timedelta(days=1)
        while d.weekday() not in (1, 3):                    # 1 = Tuesday, 3 = Thursday
            d += pd.Timedelta(days=1)
        return d.strftime("%Y-%m-%d")

    orders["ship_date"] = orders["date"].map(ship_day)
    shipments = []
    for day, part in orders.groupby("ship_date"):
        truck, used = 1, 0
        for o in part.itertuples():
            pallets = max(1, int(np.ceil(o.qty / unit_pallet[o.product])))
            if used + pallets > config.TRUCK_CAPACITY_PALLETS:
                truck, used = truck + 1, 0
            used += pallets
            shipments.append({"order_id": o.order_id, "date": day, "pallets": pallets, "truck": f"{day}-T{truck}",
                              "carrier": "SpeedTrans" if truck % 2 else "Nordlog", "express": o.order_id == "ORD-1077"})
    shipments = pd.DataFrame(shipments)

    # ---- freight invoices: agreed 2.10 EUR per pallet-km zone unit; SpeedTrans adds an unagreed surcharge ----
    invoices = []
    for truck, part in shipments.groupby("truck"):
        carrier = part["carrier"].iloc[0]
        pallets = int(part["pallets"].sum())
        agreed = round(pallets * 2.10 * 40, 2)                                     # 40 = average zone distance
        day_of_month = int(truck[8:10])
        # O3: on three Thursdays (8th, 15th, 22nd) SpeedTrans adds a 12 % fuel surcharge that is NOT in the contract
        billed = agreed * (1.12 if carrier == "SpeedTrans" and truck.endswith("T1") and day_of_month in (8, 15, 22) else 1.0)
        invoices.append({"truck": truck, "carrier": carrier, "pallets": pallets, "agreed_eur": agreed, "billed_eur": round(billed, 2),
                         "line": "fuel surcharge 12 %" if billed > agreed else ""})
    # O1: the rush order missed its truck and went by AIR to make the promised date
    invoices.append({"truck": "2026-10-12-EXPRESS", "carrier": "Nordlog", "pallets": 20, "agreed_eur": 4200.0, "billed_eur": 4200.0,
                     "line": "air freight for ORD-1077"})
    freight = pd.DataFrame(invoices)

    # ---- customs for non-EU orders ----
    tariff = products.set_index("product")["tariff_class"]
    customs = []
    for o in orders[orders["customer"].isin(["Atlanta Tools Inc", "Zurich Precision AG", "Midlands Engineering Ltd", "Istanbul Makina"])].itertuples():
        declared = "TC-03" if o.order_id == "ORD-1077" else tariff[o.product]           # O1: wrong class
        description = "machine part" if o.customer == "Midlands Engineering Ltd" else f"{o.product} precision component"   # T3: vague but correct
        customs.append({"order_id": o.order_id, "customer": o.customer, "product": o.product, "declared_class": declared,
                        "correct_class": tariff[o.product], "description": description,
                        # wrong class: 650 EUR handling + 2,400 EUR back-duty and fine after re-classification
                        "hold_days": 3 if declared != tariff[o.product] else 0, "fees_eur": 3050.0 if declared != tariff[o.product] else 0.0})
    customs = pd.DataFrame(customs)

    # ---- payments ----
    terms = customers.set_index("customer")
    payments = []
    for o in orders.itertuples():
        c = terms.loc[o.customer]
        invoice = pd.Timestamp(o.date) + pd.Timedelta(days=4 if o.order_id == "ORD-1077" else 1)
        due = invoice + pd.Timedelta(days=int(c["payment_days"]))
        late = 20 if o.order_id == "ORD-1077" else int(rng.integers(-2, 4))
        paid = due + pd.Timedelta(days=late)
        payments.append({"order_id": o.order_id, "currency": c["currency"], "invoice_date": invoice.strftime("%Y-%m-%d"),
                         "due_date": due.strftime("%Y-%m-%d"), "paid_date": paid.strftime("%Y-%m-%d"),
                         "delivery_late_days": 4 if o.order_id == "ORD-1077" else 0})
    payments = pd.DataFrame(payments)

    ground_truth = pd.DataFrame([("O1", "loss_order", "ORD-1077"), ("O2", "leakage_rep", "Ben"), ("O3", "overcharge", "SpeedTrans"),
                                 ("T1", "ok_discount", "ORD-1091"), ("T2", "fx_gain", "Zurich Precision AG"), ("T3", "ok_customs", "Midlands Engineering Ltd")],
                                columns=["story", "kind", "subject"])
    return {"customers": customers, "products": products, "price_history": pd.DataFrame(history), "orders": orders, "picks": picks,
            "shipments": shipments, "freight_invoices": freight, "customs": customs, "payments": payments, "fx": fx, "ground_truth": ground_truth}


TABLES = ["customers", "products", "price_history", "orders", "picks", "shipments", "freight_invoices", "customs", "payments", "fx", "ground_truth"]


def ensure_data_exists() -> None:
    if all((config.DATA_DIR / f"{t}.csv").exists() for t in TABLES):
        return
    for name, table in generate().items():
        table.to_csv(config.DATA_DIR / f"{name}.csv", index=False)


def load(name: str) -> pd.DataFrame:
    ensure_data_exists()
    return pd.read_csv(config.DATA_DIR / f"{name}.csv", keep_default_na=False)
