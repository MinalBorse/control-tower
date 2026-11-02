"""
kpis.py
=======
The OTIF engine. 100 % Python, NO AI. ("Numbers come from code.")

A delivery LINE is:
    ON TIME  if it arrives on the promised day, or up to 2 business days early
    IN FULL  if at least 98 % of the ordered quantity arrives (and, inbound, is accepted)
    OTIF     if it is BOTH.  OTIF % = OTIF lines / all lines * 100

We measure per ORDER LINE (not per whole order). One short line in a 5-line order
counts as 80 %, not 0 %. Change `line_level` thinking here if your company measures per order.

Every failed line also gets a CAUSE, decided by simple stage rules:

OUTBOUND (follow the goods: production -> warehouse -> carrier)
    not in full + no stock on the shelf     -> stock_out
    not in full + stock was there           -> picking_error
    late + goods were ready too late        -> late_production
    late + ready on time but shipped late   -> warehouse_delay
    late + shipped on time, arrived late    -> carrier_delay

INBOUND (follow the goods: supplier dispatch -> transport -> goods receipt)
    late + supplier shipped late            -> late_dispatch
    late + shipped on time, arrived late    -> transport_delay
    not in full + parts rejected by quality -> quality_rejection
    not in full otherwise                   -> supplier_shortage
"""

from functools import lru_cache

import pandas as pd

from otif import config
from otif.data_generator import CUSTOMERS, WEEKDAYS, load

# ===========================================================================
# Shared helpers
# ===========================================================================


@lru_cache(maxsize=None)
def table(name: str) -> pd.DataFrame:
    return load(name)


def weeks() -> list[int]:
    return [1, 2, 3, 4]


def _on_time(delivered: pd.Series, promised: pd.Series) -> pd.Series:
    return (delivered <= promised) & (delivered >= promised - config.EARLY_DAYS_ALLOWED)


def _pct(part: int, whole: int) -> float:
    return round(part / whole * 100, 1) if whole else 100.0


# ===========================================================================
# OUTBOUND
# ===========================================================================


@lru_cache(maxsize=1)
def outbound_scored() -> pd.DataFrame:
    """Every customer order line with on_time, in_full, otif, days_late and cause."""
    lines = table("outbound_lines").copy()
    lines["on_time"] = _on_time(lines["delivered_day"], lines["promised_day"])
    lines["in_full"] = lines["delivered_qty"] >= lines["order_qty"] * config.IN_FULL_TOLERANCE
    lines["otif"] = lines["on_time"] & lines["in_full"]
    lines["days_late"] = (lines["delivered_day"] - lines["promised_day"]).clip(lower=0)

    def cause(row) -> str:
        if row["otif"]:
            return ""
        if not row["in_full"]:
            return "stock_out" if not row["stock_available"] else "picking_error"
        if row["ready_day"] > row["promised_day"] - 2:
            return "late_production"
        if row["shipped_day"] > row["promised_day"] - 1:
            return "warehouse_delay"
        return "carrier_delay"

    lines["cause"] = lines.apply(cause, axis=1)
    return lines


def customers() -> list[str]:
    return list(CUSTOMERS)


def is_key_customer(customer: str) -> bool:
    return CUSTOMERS[customer]["key"]


def customer_week(customer: str, week: int) -> dict:
    """OTIF for one customer in one week, plus the status the rules give it."""
    rows = outbound_scored()
    rows = rows[(rows["customer"] == customer) & (rows["week"] == week)]
    total = len(rows)
    otif_pct = _pct(int(rows["otif"].sum()), total)
    key = is_key_customer(customer)

    if otif_pct >= config.CUSTOMER_TARGET_PCT:
        status = "on_target"
    elif key and otif_pct < config.KEY_CUSTOMER_ESCALATION_PCT:
        status = "escalate"            # key customer far below target
    else:
        status = "miss"

    return {
        "customer": customer, "week": week, "key_customer": key, "lines": total,
        "otif_lines": int(rows["otif"].sum()), "failed_lines": int((~rows["otif"]).sum()),
        "otif_pct": otif_pct, "on_time_pct": _pct(int(rows["on_time"].sum()), total),
        "in_full_pct": _pct(int(rows["in_full"].sum()), total),
        "units_ordered": int(rows["order_qty"].sum()), "units_delivered": int(rows["delivered_qty"].sum()),
        "status": status,
    }


def outbound_week(week: int) -> list[dict]:
    return [customer_week(c, week) for c in customers()]


def outbound_week_totals(week: int) -> dict:
    """All customers together in one week."""
    rows = outbound_scored()
    rows = rows[rows["week"] == week]
    items = outbound_week(week)
    return {
        "week": week, "lines": len(rows), "otif_lines": int(rows["otif"].sum()),
        "otif_pct": _pct(int(rows["otif"].sum()), len(rows)),
        "on_time_pct": _pct(int(rows["on_time"].sum()), len(rows)),
        "in_full_pct": _pct(int(rows["in_full"].sum()), len(rows)),
        "units_ordered": int(rows["order_qty"].sum()), "units_delivered": int(rows["delivered_qty"].sum()),
        "customers_on_target": sum(1 for i in items if i["status"] == "on_target"),
        "customers_total": len(items),
    }


def failed_outbound_lines(customer: str, week: int) -> pd.DataFrame:
    rows = outbound_scored()
    rows = rows[(rows["customer"] == customer) & (rows["week"] == week) & (~rows["otif"])]
    return rows[["line_id", "weekday", "product", "order_qty", "delivered_qty", "promised_day",
                 "delivered_day", "days_late", "on_time", "in_full", "cause"]]


def outbound_cause_counts(customer: str, week: int) -> dict[str, int]:
    counts = failed_outbound_lines(customer, week)["cause"].value_counts().to_dict()
    return {c: int(counts.get(c, 0)) for c in
            ["late_production", "warehouse_delay", "carrier_delay", "stock_out", "picking_error"]}


def rule_based_outbound_cause(customer: str, week: int) -> tuple[str, dict[str, int]]:
    """PIPELINE answer: the cause with the most failed lines wins."""
    counts = outbound_cause_counts(customer, week)
    best = max(counts, key=counts.get)
    return (best if counts[best] else "unknown"), counts


def order_timeline(line_id: str) -> dict | None:
    """The full journey of one order line: ready, shipped, delivered, quantities."""
    rows = outbound_scored()
    rows = rows[rows["line_id"] == line_id]
    return None if rows.empty else rows.iloc[0].to_dict()


# ===========================================================================
# INBOUND
# ===========================================================================


@lru_cache(maxsize=1)
def inbound_scored() -> pd.DataFrame:
    """Every supplier receipt with on_time, in_full, otif, days_late, cause and penalty."""
    receipts = table("inbound_receipts").merge(table("supplier_terms"), on="supplier")
    receipts["accepted_qty"] = receipts["received_qty"] - receipts["rejected_qty"]
    receipts["on_time"] = _on_time(receipts["received_day"], receipts["due_day"])
    receipts["in_full"] = receipts["accepted_qty"] >= receipts["ordered_qty"] * config.IN_FULL_TOLERANCE
    receipts["otif"] = receipts["on_time"] & receipts["in_full"]
    receipts["days_late"] = (receipts["received_day"] - receipts["due_day"]).clip(lower=0)
    receipts["value_eur"] = receipts["ordered_qty"] * receipts["unit_price"]

    def cause(row) -> str:
        if row["otif"]:
            return ""
        if not row["on_time"]:
            return "late_dispatch" if row["shipped_day"] > row["due_day"] - row["transit_days"] else "transport_delay"
        return "quality_rejection" if row["rejected_qty"] > 0 else "supplier_shortage"

    def penalty(row) -> float:
        """Contract rule: % per late day (capped) + a % of the value that was missing."""
        late = min(row["penalty_cap_pct"], row["days_late"] * row["penalty_pct_per_day"]) / 100 * row["value_eur"]
        missing_value = max(0, row["ordered_qty"] - row["accepted_qty"]) * row["unit_price"]
        short = 0.0 if row["in_full"] else missing_value * row["shortfall_penalty_pct"] / 100
        return round(late + short, 2)

    receipts["cause"] = receipts.apply(cause, axis=1)
    receipts["penalty_eur"] = receipts.apply(penalty, axis=1)
    return receipts


def suppliers() -> list[str]:
    return table("supplier_terms")["supplier"].tolist()


def _level(otif_pct: float) -> str:
    if otif_pct >= config.SUPPLIER_TARGET_PCT:
        return "on_target"
    if otif_pct >= config.SUPPLIER_WARNING_PCT:
        return "improvement_request"
    return "formal_warning"


def supplier_scorecard(supplier: str, week: int | None = None) -> dict:
    """Supplier OTIF for the whole month (default) or one week, with penalty and escalation level."""
    rows = inbound_scored()
    rows = rows[rows["supplier"] == supplier]
    if week:
        rows = rows[rows["week"] == week]
    total, late = len(rows), rows[rows["days_late"] > 0]
    otif_pct = _pct(int(rows["otif"].sum()), total)
    return {
        "supplier": supplier, "period": f"week {week}" if week else "month (weeks 1-4)", "deliveries": total,
        "otif_deliveries": int(rows["otif"].sum()), "failed_deliveries": int((~rows["otif"]).sum()),
        "otif_pct": otif_pct, "on_time_pct": _pct(int(rows["on_time"].sum()), total),
        "in_full_pct": _pct(int(rows["in_full"].sum()), total),
        "avg_days_late": round(float(late["days_late"].mean()), 1) if len(late) else 0.0,
        "penalty_eur": round(float(rows["penalty_eur"].sum()), 2),
        "level": _level(otif_pct),
    }


def failed_receipts(supplier: str) -> pd.DataFrame:
    rows = inbound_scored()
    rows = rows[(rows["supplier"] == supplier) & (~rows["otif"])]
    return rows[["receipt_id", "week", "weekday", "material", "ordered_qty", "accepted_qty", "rejected_qty",
                 "due_day", "shipped_day", "received_day", "days_late", "cause", "penalty_eur"]]


def inbound_cause_counts(supplier: str) -> dict[str, int]:
    counts = failed_receipts(supplier)["cause"].value_counts().to_dict()
    return {c: int(counts.get(c, 0)) for c in ["late_dispatch", "transport_delay", "supplier_shortage", "quality_rejection"]}


def rule_based_inbound_cause(supplier: str) -> tuple[str, dict[str, int]]:
    counts = inbound_cause_counts(supplier)
    best = max(counts, key=counts.get)
    return (best if counts[best] else "none"), counts


def supplier_terms(supplier: str) -> dict:
    terms = table("supplier_terms")
    return terms[terms["supplier"] == supplier].iloc[0].to_dict()


# ===========================================================================
# Recurring patterns (for long-term memory)
# ===========================================================================


def detect_recurring_patterns() -> list[tuple[str, str]]:
    """
    Returns (partner, fact) pairs.
    - Inbound: a supplier fails on the SAME weekday in 3+ weeks.
    - Outbound: a customer misses its OTIF target in 2+ weeks.
    """
    patterns = []
    failed = inbound_scored()
    failed = failed[~failed["otif"]]
    for (supplier, weekday), group in failed.groupby(["supplier", "weekday"]):
        if group["week"].nunique() >= 3:
            patterns.append((supplier, f"{supplier} fails deliveries every {weekday} "
                                       f"({group['week'].nunique()} of 4 weeks, cause: {group['cause'].mode()[0]})."))
    for customer in customers():
        missed = [w for w in weeks() if customer_week(customer, w)["status"] != "on_target"]
        if len(missed) >= 2:
            patterns.append((customer, f"{customer} missed the OTIF target in {len(missed)} of 4 weeks "
                                       f"(weeks {', '.join(map(str, missed))})."))
    return patterns


def weekday_order() -> list[str]:
    return WEEKDAYS
