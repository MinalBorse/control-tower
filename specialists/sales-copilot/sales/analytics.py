"""
analytics.py
============
All the maths. 100 % Python, NO AI. ("Numbers come from code.")

PART 1: SALES VARIANCE with PRICE-VOLUME-MIX (PVM)
    Revenue = quantity x price.  The gap  actual - budget  is split into 3 effects:

    PRICE  effect = sum over products of (actual price - budget price) x actual qty
                    "did we sell at different prices?"
    VOLUME effect = (total actual qty - total budget qty) x average budget price
                    "did we sell more or fewer units in total?"
    MIX    effect = sum(actual qty x budget price) - total actual qty x average budget price
                    "did we sell a different COMBINATION of products (cheaper or dearer ones)?"

    average budget price = total budget revenue / total budget qty
    CHECK: price + volume + mix = actual revenue - budget revenue  (always, tested)

PART 2: FORECAST ACCURACY
    WAPE     = sum |actual - forecast| / sum actual x 100       (weighted error, main KPI)
    MAPE     = average of |actual - forecast| / actual x 100     (every line counts the same)
    BIAS     = sum (forecast - actual) / sum actual x 100        (+ = too optimistic, - = too low)
    ACCURACY = 100 - WAPE
    Correction factor = sum actual / sum forecast over the last 3 months
"""

from functools import lru_cache

import pandas as pd

from sales import config
from sales.data_generator import CUSTOMERS, REPS, load


@lru_cache(maxsize=None)
def table(name: str) -> pd.DataFrame:
    return load(name)


def lines() -> pd.DataFrame:
    return table("sales_lines")


def months() -> list[int]:
    return sorted(lines()["month"].unique().tolist())


def month_name(month: int) -> str:
    return config.MONTH_NAMES[month - 1]


def customers() -> list[str]:
    return list(CUSTOMERS)


def reps() -> list[str]:
    return list(REPS)


def products() -> list[str]:
    return sorted(lines()["product"].unique().tolist())


def _pct(part: float, whole: float) -> float:
    return round(part / whole * 100, 1) if whole else 0.0


# ===========================================================================
# PART 1: variance and PVM
# ===========================================================================

def pvm(rows: pd.DataFrame) -> dict:
    """Price-volume-mix for any group of rows (one customer, a region, the whole company, ...)."""
    budget_rev, actual_rev, ly_rev = rows["budget_rev"].sum(), rows["actual_rev"].sum(), rows["ly_rev"].sum()
    budget_qty, actual_qty = rows["budget_qty"].sum(), rows["actual_qty"].sum()
    avg_budget_price = budget_rev / budget_qty if budget_qty else 0.0

    price = ((rows["actual_price"] - rows["budget_price"]) * rows["actual_qty"]).sum()
    volume = (actual_qty - budget_qty) * avg_budget_price
    mix = (rows["actual_qty"] * rows["budget_price"]).sum() - actual_qty * avg_budget_price
    variance = actual_rev - budget_rev

    return {
        "budget_rev": round(float(budget_rev), 2), "actual_rev": round(float(actual_rev), 2), "ly_rev": round(float(ly_rev), 2),
        "var_eur": round(float(variance), 2), "var_pct": float(_pct(variance, budget_rev)),
        "var_ly_eur": round(float(actual_rev - ly_rev), 2), "var_ly_pct": float(_pct(actual_rev - ly_rev, ly_rev)),
        "budget_qty": int(budget_qty), "actual_qty": int(actual_qty),
        "price_effect": round(float(price), 2), "volume_effect": round(float(volume), 2), "mix_effect": round(float(mix), 2),
    }


def _status(var_pct: float, var_eur: float) -> str:
    """The variance RULE: both % and EUR must be big enough; very big ones are escalated."""
    if abs(var_pct) >= config.ESCALATE_PCT and abs(var_eur) >= config.VARIANCE_EUR:
        return "escalate"
    if abs(var_pct) >= config.VARIANCE_PCT and abs(var_eur) >= config.VARIANCE_EUR:
        return "investigate"
    return "on_budget"


def customer_variance(customer: str, month: int) -> dict:
    rows = lines()[(lines()["customer"] == customer) & (lines()["month"] == month)]
    result = pvm(rows)
    region, rep, key, _ = CUSTOMERS[customer]
    result.update(customer=customer, month=month, month_name=month_name(month), region=region, rep=rep,
                  key_customer=key, status=_status(result["var_pct"], result["var_eur"]),
                  direction="positive" if result["var_eur"] >= 0 else "negative")
    return result


def month_customers(month: int) -> list[dict]:
    return [customer_variance(c, month) for c in customers()]


def month_total(month: int) -> dict:
    result = pvm(lines()[lines()["month"] == month])
    items = month_customers(month)
    result.update(month=month, month_name=month_name(month),
                  customers_flagged=sum(1 for i in items if i["status"] != "on_budget"), customers_total=len(items))
    return result


def ytd_total(up_to_month: int) -> dict:
    return pvm(lines()[lines()["month"] <= up_to_month])


def monthly_series() -> pd.DataFrame:
    """Budget, actual and last-year revenue per month (for line charts)."""
    grouped = lines().groupby("month")[["budget_rev", "actual_rev", "ly_rev"]].sum().reset_index()
    grouped["month_name"] = grouped["month"].map(month_name)
    for col in ["budget_rev", "actual_rev", "ly_rev"]:
        grouped[f"cum_{col}"] = grouped[col].cumsum()
    return grouped


def product_lines(customer: str, month: int) -> pd.DataFrame:
    """Per product: quantity and price, actual vs budget, and the price effect."""
    rows = lines()[(lines()["customer"] == customer) & (lines()["month"] == month)].copy()
    rows["qty_gap"] = rows["actual_qty"] - rows["budget_qty"]
    rows["price_gap_pct"] = ((rows["actual_price"] / rows["budget_price"] - 1) * 100).round(1)
    rows["price_effect"] = ((rows["actual_price"] - rows["budget_price"]) * rows["actual_qty"]).round(2)
    return rows[["product", "budget_qty", "actual_qty", "qty_gap", "budget_price", "actual_price",
                 "price_gap_pct", "price_effect", "budget_rev", "actual_rev"]]


def customer_trend(customer: str) -> pd.DataFrame:
    return pd.DataFrame([{k: v for k, v in customer_variance(customer, m).items()
                          if k in ("month", "month_name", "var_pct", "var_eur", "status")} for m in months()])


def variance_matrix(group: str = "customer") -> pd.DataFrame:
    """Rows = customers (or regions), columns = months, cells = variance % vs budget."""
    data = {}
    for month in months():
        rows = lines()[lines()["month"] == month]
        for name, part in rows.groupby(group):
            data.setdefault(name, {})[month_name(month)] = pvm(part)["var_pct"]
    return pd.DataFrame(data).T


def rule_based_driver(customer: str, month: int) -> tuple[str, str, dict]:
    """PIPELINE answer: the effect with the biggest absolute size is the main driver."""
    v = customer_variance(customer, month)
    effects = {"price": v["price_effect"], "volume": v["volume_effect"], "mix": v["mix_effect"]}
    driver = max(effects, key=lambda k: abs(effects[k]))
    return driver, ("positive" if effects[driver] >= 0 else "negative"), effects


# ===========================================================================
# PART 2: forecast accuracy
# ===========================================================================

def accuracy(rows: pd.DataFrame) -> dict:
    actual, forecast = rows["actual_qty"], rows["forecast_qty"]
    total_actual = actual.sum()
    errors = (actual - forecast).abs()
    wape = errors.sum() / total_actual * 100 if total_actual else 0.0
    mape = (errors[actual > 0] / actual[actual > 0]).mean() * 100
    bias = (forecast.sum() - total_actual) / total_actual * 100 if total_actual else 0.0
    return {"actual_units": int(total_actual), "forecast_units": int(forecast.sum()),
            "wape_pct": round(float(wape), 1), "mape_pct": round(float(mape), 1), "bias_pct": round(float(bias), 1),
            "accuracy_pct": round(float(100 - wape), 1)}


def forecast_pattern(bias_pct: float, wape_pct: float) -> str:
    """The forecast RULE."""
    if bias_pct > config.BIAS_PCT:
        return "over_forecasting"
    if bias_pct < -config.BIAS_PCT:
        return "under_forecasting"
    if wape_pct > config.WAPE_PCT:
        return "volatile"
    return "accurate"


def rep_accuracy(rep: str) -> dict:
    result = accuracy(lines()[lines()["rep"] == rep])
    result.update(rep=rep, region=REPS[rep], pattern=forecast_pattern(result["bias_pct"], result["wape_pct"]),
                  correction_factor=correction_factor(rep))
    return result


def accuracy_by(group: str) -> pd.DataFrame:
    """Accuracy per rep, product, customer or month."""
    rows = [{group: name, **accuracy(part)} for name, part in lines().groupby(group)]
    frame = pd.DataFrame(rows)
    if group == "month":
        frame["month_name"] = frame["month"].map(month_name)
    return frame


def rep_month_bias() -> pd.DataFrame:
    """Rows = reps, columns = months, cells = bias % (for the heatmap)."""
    data = {}
    for (rep, month), part in lines().groupby(["rep", "month"]):
        data.setdefault(rep, {})[month_name(month)] = accuracy(part)["bias_pct"]
    return pd.DataFrame(data).T


def rep_errors_by_customer(rep: str) -> pd.DataFrame:
    rows = lines()[lines()["rep"] == rep]
    return pd.DataFrame([{"customer": c, **accuracy(part)} for c, part in rows.groupby("customer")])


def correction_factor(rep: str) -> float:
    """How much to multiply the rep's next forecast by: sum actual / sum forecast, last 3 months."""
    last = months()[-config.CORRECTION_MONTHS:]
    rows = lines()[(lines()["rep"] == rep) & (lines()["month"].isin(last))]
    return round(float(rows["actual_qty"].sum() / rows["forecast_qty"].sum()), 2)


def rule_based_forecast_pattern(rep: str) -> str:
    return rep_accuracy(rep)["pattern"]


# ===========================================================================
# Recurring patterns (for long-term memory)
# ===========================================================================

def detect_recurring_patterns() -> list[tuple[str, str]]:
    """
    - A customer BELOW budget in every one of the last 4 months (even if each month is small).
    - A rep whose bias has the SAME sign in at least 8 of 10 months.
    """
    patterns = []
    last4 = months()[-4:]
    for customer in customers():
        values = [customer_variance(customer, m)["var_pct"] for m in last4]
        if all(v < 0 for v in values):
            patterns.append((customer, f"{customer} was below budget in each of the last 4 months "
                                       f"({', '.join(f'{v:+.1f} %' for v in values)}): possible loss of business."))
    bias = rep_month_bias()
    for rep in bias.index:
        positive, negative = int((bias.loc[rep] > 0).sum()), int((bias.loc[rep] < 0).sum())
        if max(positive, negative) >= 8:
            side = "above" if positive > negative else "below"
            patterns.append((rep, f"{rep}'s forecast was {side} actual in {max(positive, negative)} of "
                                  f"{len(bias.columns)} months: systematic bias."))
    return patterns
