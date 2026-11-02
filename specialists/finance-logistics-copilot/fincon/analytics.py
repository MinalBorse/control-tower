"""
analytics.py
============
All the maths of the Finance & Logistics copilot. Code only, no AI.

FINANCE
    open receivables = invoices issued but not yet paid on the reporting day
    overdue          = open invoices whose due date has passed
    DSO (days sales outstanding) = open receivables / revenue of the last 90 days x 90
        "how many days of sales are still waiting to be paid"
CONTROLLING
    cost variance    = actual - budget per cost centre;  over budget if > 5 %
    EBIT             = revenue - material cost (45 % of revenue) - cost centres
STOCK
    coverage (weeks) = on hand / weekly demand
    stock_out (0 on hand) | risk (coverage < lead time) | excess (> 8 weeks) | below_minimum (spare parts)
    excess value     = (on hand - 8 weeks of demand) x unit cost
PALLETS
    open balance     = pallets sent full - empty pallets returned (owed to us); over limit above 40
"""

from datetime import timedelta
from functools import lru_cache

import pandas as pd

from fincon import config
from fincon.data_generator import COGS_RATE, OCT_WEEK_END, REVENUE, load


@lru_cache(maxsize=None)
def table(name: str) -> pd.DataFrame:
    return load(name)


def _pct(part: float, whole: float) -> float:
    return round(float(part) / float(whole) * 100, 1) if whole else 0.0


# ===========================================================================
# FINANCE
# ===========================================================================
def receivables(week: int) -> dict:
    """Open and overdue receivables per customer, and DSO, at the end of an October week."""
    day = pd.Timestamp(OCT_WEEK_END[week])
    inv = table("invoices")
    issued = inv[inv["issued"] <= day]
    open_ = issued[issued["paid_on"].isna() | (issued["paid_on"] > day)]
    overdue = open_[open_["due"] < day]
    revenue_90 = issued[issued["issued"] > day - timedelta(days=90)]["amount"].sum()

    per_customer = []
    for customer, part in open_.groupby("customer"):
        late = overdue[overdue["customer"] == customer]
        per_customer.append({"customer": customer, "open_eur": round(float(part["amount"].sum()), 2),
                             "overdue_eur": round(float(late["amount"].sum()), 2),
                             "disputed_eur": round(float(part[part["status"] == "disputed"]["amount"].sum()), 2),
                             "oldest_overdue_days": int((day - late["due"].min()).days) if len(late) else 0})
    total_open, total_overdue = open_["amount"].sum(), overdue["amount"].sum()
    return {"week": week, "as_of": str(day.date()), "open_eur": round(float(total_open), 2),
            "overdue_eur": round(float(total_overdue), 2), "overdue_pct": _pct(total_overdue, total_open),
            "dso_days": round(float(total_open / revenue_90 * 90), 1) if revenue_90 else 0.0,
            "customers": sorted(per_customer, key=lambda c: -c["overdue_eur"])}


def dso_series() -> pd.DataFrame:
    return pd.DataFrame([{k: v for k, v in receivables(w).items() if k != "customers"} for w in config.WEEKS])


def payment_behaviour() -> pd.DataFrame:
    """Average days paid after the due date, per customer and invoice month (Jul-Oct)."""
    inv = table("invoices").copy()
    paid = inv[inv["paid_on"].notna()].copy()
    paid["days_late"] = (paid["paid_on"] - paid["due"]).dt.days
    paid["month"] = paid["issued"].dt.strftime("%b")
    pivot = paid.pivot_table(index="customer", columns="month", values="days_late", aggfunc="mean").round(1)
    return pivot[[m for m in ["Jul", "Aug", "Sep", "Oct"] if m in pivot.columns]]


def late_payers() -> list[dict]:
    """Customers paying LATE_PAYER_DAYS+ late in their latest month, or getting later every month."""
    behaviour = payment_behaviour()
    result = []
    for customer, row in behaviour.iterrows():
        values = row.dropna().tolist()
        rising = len(values) >= 3 and all(b > a for a, b in zip(values, values[1:]))
        if (values and values[-1] >= config.LATE_PAYER_DAYS) or rising:
            result.append({"customer": customer, "days_late_by_month": dict(row.dropna()), "rising": rising})
    return result


# ===========================================================================
# CONTROLLING
# ===========================================================================
def cost_centers(month: str = "Oct") -> pd.DataFrame:
    rows = table("cost_centers")
    rows = rows[rows["month"] == month].copy()
    rows["var_eur"] = rows["actual"] - rows["budget"]
    rows["var_pct"] = (rows["var_eur"] / rows["budget"] * 100).round(1)
    rows["status"] = rows["var_pct"].apply(lambda v: "over_budget" if v > config.COST_CENTER_TOLERANCE_PCT else "ok")
    rows["reason"] = rows["reason"].fillna("")
    return rows[["cost_center", "budget", "actual", "var_eur", "var_pct", "status", "reason"]]


def pnl(month: str = "Oct") -> dict:
    """A simple monthly P&L: revenue, material cost, cost centres, EBIT (actual vs budget)."""
    actual_rev, budget_rev = REVENUE[month]
    centers = cost_centers(month)
    actual_costs, budget_costs = float(centers["actual"].sum()), float(centers["budget"].sum())
    actual_ebit = actual_rev - actual_rev * COGS_RATE - actual_costs
    budget_ebit = budget_rev - budget_rev * COGS_RATE - budget_costs
    return {"month": month, "revenue_actual": actual_rev, "revenue_budget": budget_rev,
            "material_actual": round(actual_rev * COGS_RATE), "material_budget": round(budget_rev * COGS_RATE),
            "costs_actual": actual_costs, "costs_budget": budget_costs,
            "ebit_actual": round(actual_ebit), "ebit_budget": round(budget_ebit),
            "ebit_margin_actual_pct": _pct(actual_ebit, actual_rev), "ebit_margin_budget_pct": _pct(budget_ebit, budget_rev),
            "ebit_vs_budget_pct": _pct(actual_ebit - budget_ebit, budget_ebit)}


# ===========================================================================
# STOCK
# ===========================================================================
def _stock_status(row) -> str:
    if row["type"] == "spare part":
        return "below_minimum" if row["on_hand"] < row["min_stock"] else "ok"
    if row["on_hand"] == 0:
        return "stock_out"
    if row["coverage_weeks"] < row["lead_time_weeks"]:
        return "risk"
    if row["coverage_weeks"] > config.EXCESS_WEEKS:
        return "excess"
    return "ok"


def stock_status(week: int) -> pd.DataFrame:
    rows = table("stock")
    rows = rows[rows["week"] == week].copy()
    rows["coverage_weeks"] = (rows["on_hand"] / rows["weekly_demand"]).round(1)
    rows["value_eur"] = (rows["on_hand"] * rows["unit_cost"]).round(0)
    rows["status"] = rows.apply(_stock_status, axis=1)
    rows["excess_value_eur"] = ((rows["on_hand"] - config.EXCESS_WEEKS * rows["weekly_demand"]).clip(lower=0)
                                * rows["unit_cost"]).where(rows["status"] == "excess", 0).round(0)
    return rows[["item", "type", "on_hand", "weekly_demand", "coverage_weeks", "lead_time_weeks", "min_stock",
                 "unit_cost", "value_eur", "excess_value_eur", "status"]]


def stock_summary(week: int) -> dict:
    s = stock_status(week)
    return {"week": week, "items": len(s), "ok": int((s["status"] == "ok").sum()),
            "problems": s[s["status"] != "ok"][["item", "status", "coverage_weeks"]].to_dict("records"),
            "value_eur": float(s["value_eur"].sum()), "excess_value_eur": float(s["excess_value_eur"].sum())}


def coverage_matrix() -> pd.DataFrame:
    """Rows = items, columns = weeks, cells = weeks of coverage (spare parts: units on hand)."""
    data = {}
    for week in config.WEEKS:
        for row in stock_status(week).to_dict("records"):
            value = row["on_hand"] if row["type"] == "spare part" else row["coverage_weeks"]
            data.setdefault(row["item"], {})[f"W{week}"] = value
    return pd.DataFrame(data).T


# ===========================================================================
# PALLETS
# ===========================================================================
def pallet_accounts(week: int) -> pd.DataFrame:
    rows = table("pallets")
    rows = rows[rows["week"] == week].copy()
    rows["value_eur"] = rows["balance"] * config.PALLET_VALUE_EUR
    rows["status"] = rows["balance"].apply(lambda b: "over_limit" if b > config.PALLET_LIMIT else "ok")
    rows["note"] = rows["note"].fillna("")
    return rows[["partner", "sent", "returned", "balance", "value_eur", "status", "note"]]


def pallet_series() -> pd.DataFrame:
    return table("pallets")[["week", "partner", "balance"]]


# ===========================================================================
# What is wrong right now? (used by the tower and the evaluation)
# ===========================================================================
def findings(week: int = 4) -> list[tuple[str, str, str]]:
    """(area, subject, story) for every problem the rules see. Stock: any problem week."""
    result = []
    r = receivables(week)
    for c in r["customers"]:
        if c["disputed_eur"] > 0:
            result.append(("finance", c["customer"], "blocked_payment"))
    for p in late_payers():
        if p["rising"]:
            result.append(("finance", p["customer"], "paying_later"))
    for row in cost_centers().to_dict("records"):
        if row["status"] == "over_budget":
            result.append(("controlling", row["cost_center"], "over_budget"))
    seen = set()
    for w in config.WEEKS:
        for row in stock_status(w).to_dict("records"):
            if row["status"] != "ok" and row["item"] not in seen:
                seen.add(row["item"])
                result.append(("stock", row["item"], row["status"]))
    for row in pallet_accounts(week).to_dict("records"):
        if row["status"] == "over_limit":
            result.append(("pallets", row["partner"], "over_limit"))
    return result
