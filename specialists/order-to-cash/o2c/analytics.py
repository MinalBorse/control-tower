"""
analytics.py
============
All the maths of the order-to-cash chain. Code only; the AI explains, never computes.

1. ORDER MARGIN WATERFALL: list price -> discount -> material -> picking -> freight -> customs
   -> late-delivery penalty -> financing cost of late payment -> currency effect = TRUE margin.
2. DISCOUNT POLICY: discounts above the policy without approval = price leakage (per sales rep).
3. PRICE ELASTICITY: fit  ln(qty) = a + e * ln(price)  on 24 months; e = % change in quantity
   for a 1 % change in price (e = -1.5: 1 % cheaper -> 1.5 % more sold).
4. PICKING ROUTE: the shortest walk through an order's 5 locations (start and end at the dock):
   nearest-neighbour + 2-opt improvement, vs the order printed on the pick list.
5. TRUCK LOADING: bin packing as an exact MILP (scipy): the fewest trucks for each day's pallets.
6. FREIGHT AUDIT: billed vs agreed rate per truck.
7. CUSTOMS CHECK: declared tariff class vs the product master (code verifies; the AI may suggest).
8. FX: the currency effect between invoice and payment, and a HEDGING SIMULATION (Monte Carlo of the
   exchange rate with and without a forward contract for a share of the exposure).
"""

from functools import lru_cache

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from o2c import config
from o2c.data_generator import load

PICK_SECONDS_PER_METRE = 1.2          # walking speed incl. stops (assumption)
PICK_COST_PER_HOUR = 38               # warehouse labour cost (assumption)
DOCK = (0.0, 0.0)


def _fx_rate(currency: str, date: str) -> float:
    if currency == "EUR":
        return 1.0
    fx = load("fx").set_index("date")
    return float(fx.loc[date, currency])


# ===========================================================================
# 4. Picking routes
# ===========================================================================
def _route_length(points: list[tuple]) -> float:
    path = [DOCK] + points + [DOCK]
    return float(sum(np.hypot(a[0] - b[0], a[1] - b[1]) for a, b in zip(path, path[1:])))


def best_route(points: list[tuple]) -> list[tuple]:
    """Nearest neighbour from the dock, then 2-opt: reverse any segment that makes the walk shorter."""
    remaining, route, here = list(points), [], DOCK
    while remaining:
        nxt = min(remaining, key=lambda p: np.hypot(p[0] - here[0], p[1] - here[1]))
        route.append(nxt); remaining.remove(nxt); here = nxt
    improved = True
    while improved:
        improved = False
        for i in range(len(route) - 1):
            for j in range(i + 1, len(route)):
                candidate = route[:i] + route[i:j + 1][::-1] + route[j + 1:]
                if _route_length(candidate) < _route_length(route) - 1e-9:
                    route, improved = candidate, True
    return route


@lru_cache(maxsize=1)
def _picking_cached() -> tuple:
    rows = []
    for order_id, part in load("picks").groupby("order_id"):
        points = list(zip(part.sort_values("seq")["x"], part.sort_values("seq")["y"]))
        current, best = _route_length(points), _route_length(best_route(points))
        rows.append({"order_id": order_id, "current_m": round(current, 1), "optimised_m": round(best, 1),
                     "saving_pct": round((1 - best / current) * 100, 1),
                     "pick_cost_eur": round(best * PICK_SECONDS_PER_METRE / 3600 * PICK_COST_PER_HOUR, 2)})
    return (pd.DataFrame(rows),)


def picking() -> pd.DataFrame:
    return _picking_cached()[0].copy()


# ===========================================================================
# 5. Truck loading (bin packing)
# ===========================================================================
def pack_day(pallets: list[int], capacity: int = config.TRUCK_CAPACITY_PALLETS) -> int:
    """Fewest trucks for a list of order sizes (exact MILP; an order is not split across trucks)."""
    n, trucks = len(pallets), len(pallets)                 # never more trucks than orders
    # variables: x[i, t] (order i on truck t) then y[t] (truck t used)
    c = np.concatenate([np.zeros(n * trucks), np.ones(trucks)])
    rows, lower, upper = [], [], []
    for i in range(n):                                      # every order on exactly one truck
        row = np.zeros(n * trucks + trucks); row[i * trucks:(i + 1) * trucks] = 1
        rows.append(row); lower.append(1); upper.append(1)
    for t in range(trucks):                                 # capacity, only if the truck is used
        row = np.zeros(n * trucks + trucks)
        row[[i * trucks + t for i in range(n)]] = pallets
        row[n * trucks + t] = -capacity
        rows.append(row); lower.append(-np.inf); upper.append(0)
    res = milp(c=c, constraints=LinearConstraint(np.array(rows), lower, upper), integrality=np.ones(len(c)), bounds=Bounds(0, 1))
    return int(round(res.x[n * trucks:].sum())) if res.success else trucks


@lru_cache(maxsize=1)
def _loading_cached() -> tuple:
    s = load("shipments")
    rows = []
    for day, part in s.groupby("date"):
        rows.append({"date": day, "pallets": int(part["pallets"].sum()), "trucks_now": part["truck"].nunique(),
                     "trucks_optimised": pack_day(part["pallets"].tolist())})
    return (pd.DataFrame(rows),)


def loading() -> pd.DataFrame:
    return _loading_cached()[0].copy()


# ===========================================================================
# 6. Freight audit, 7. customs
# ===========================================================================
def freight_audit() -> pd.DataFrame:
    f = load("freight_invoices").copy()
    f["overcharge_eur"] = (f["billed_eur"] - f["agreed_eur"]).round(2)
    f["status"] = np.where(f["overcharge_eur"] > 0.5, "overcharged", "ok")
    return f


def customs_check() -> pd.DataFrame:
    c = load("customs").copy()
    c["status"] = np.where(c["declared_class"] == c["correct_class"], "correct", "WRONG class")
    c["description_note"] = np.where(c["description"].str.split().str.len() <= 2, "description vague (class is what counts)", "")
    return c


# ===========================================================================
# 1-2. Margins and discounts
# ===========================================================================
@lru_cache(maxsize=1)
def _margins_cached() -> tuple:
    orders = load("orders").merge(load("products")[["product", "unit_cost"]], on="product").merge(load("payments"), on="order_id")
    pick = picking().set_index("order_id")["pick_cost_eur"]
    ship = load("shipments").set_index("order_id")
    trucks = freight_audit().set_index("truck")
    customs = customs_check().set_index("order_id")
    rows = []
    for o in orders.itertuples():
        revenue_list = o.list_price * o.qty
        discount = revenue_list * o.discount_pct / 100
        material = o.unit_cost * o.qty
        truck = ship.loc[o.order_id, "truck"]
        share = ship.loc[o.order_id, "pallets"] / trucks.loc[truck, "pallets"]
        freight = trucks.loc[truck, "billed_eur"] * share + (trucks.loc["2026-10-12-EXPRESS", "billed_eur"] if o.order_id == "ORD-1077" else 0)
        duty = customs.loc[o.order_id, "fees_eur"] if o.order_id in customs.index else 0.0
        net = revenue_list - discount
        penalty = net * min(5.0, config.LATE_PENALTY_PCT_PER_DAY * o.delivery_late_days) / 100
        late_days = max(0, (pd.Timestamp(o.paid_date) - pd.Timestamp(o.due_date)).days)
        financing = net * config.COST_OF_CAPITAL_PCT / 100 * late_days / 365
        # Currency effect: invoiced in foreign currency at the invoice-day rate, received at the payment-day rate.
        fx_effect = net * (_fx_rate(o.currency, o.invoice_date) / _fx_rate(o.currency, o.paid_date) - 1) if o.currency != "EUR" else 0.0
        margin = net - material - pick.get(o.order_id, 0) - freight - duty - penalty - financing + fx_effect
        rows.append({"order_id": o.order_id, "customer": o.customer, "product": o.product, "rush": o.rush, "list_revenue": round(revenue_list),
                     "discount": round(discount), "material": round(material), "picking": round(pick.get(o.order_id, 0), 2),
                     "freight": round(float(freight)), "customs": round(float(duty)), "penalty": round(penalty), "financing": round(financing),
                     "fx": round(fx_effect), "margin": round(margin), "margin_pct": round(margin / revenue_list * 100, 1)})
    return (pd.DataFrame(rows),)


def margins() -> pd.DataFrame:
    return _margins_cached()[0].copy()


def leakage() -> pd.DataFrame:
    """Discount above policy WITHOUT approval = money given away, per sales rep."""
    orders = load("orders").merge(load("customers")[["customer", "key", "rep"]], on="customer")
    orders["limit"] = np.where(orders["key"], config.MAX_DISCOUNT_PCT["key"], config.MAX_DISCOUNT_PCT["standard"])
    over = orders[(orders["discount_pct"] > orders["limit"]) & ~orders["discount_approved"]].copy()
    over["leakage_eur"] = (over["list_price"] * over["qty"] * (over["discount_pct"] - over["limit"]) / 100).round()
    return over[["order_id", "customer", "rep", "discount_pct", "limit", "leakage_eur"]]


def elasticity() -> pd.DataFrame:
    h = load("price_history")
    rows = []
    for product, part in h.groupby("product"):
        slope, _ = np.polyfit(np.log(part["price"]), np.log(part["qty"]), 1)
        rows.append({"product": product, "elasticity": round(float(slope), 2),
                     "meaning": "price-sensitive" if slope < -1.4 else "normal" if slope < -1.0 else "not price-sensitive"})
    return pd.DataFrame(rows)


# ===========================================================================
# 8. FX exposure and hedging simulation
# ===========================================================================
def fx_exposure() -> pd.DataFrame:
    m = margins().merge(load("payments")[["order_id", "currency"]], on="order_id")
    m = m[m["currency"] != "EUR"]
    return m.groupby("currency").agg(orders=("order_id", "count"), revenue_eur=("list_revenue", "sum"), fx_effect_eur=("fx", "sum")).reset_index()


def hedge_simulation(exposure_eur: float = 100_000, months: int = 2, volatility_pct: float = 9.0, hedge_ratio: float = 0.7,
                     years: int = 10_000, seed: int = 5) -> pd.DataFrame:
    """
    Monte Carlo: the exchange rate moves randomly (log-normal, yearly volatility) until payment.
    Unhedged: the whole exposure takes the move. Hedged: a forward contract fixes hedge_ratio of it.
    Result: the distribution of the currency result in EUR for both strategies.
    """
    rng = np.random.default_rng(seed)
    move = np.exp(rng.normal(0, volatility_pct / 100 * np.sqrt(months / 12), years)) - 1
    return pd.DataFrame({"unhedged": -exposure_eur * move, "hedged": -exposure_eur * (1 - hedge_ratio) * move})
