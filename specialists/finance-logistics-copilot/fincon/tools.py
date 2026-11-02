"""
tools.py
========
Read-only tools for the Finance & Logistics agent. All numbers come from analytics.py.
Input repair: "W4", "week 4", "4" -> 4;  "becker" -> "Becker".
"""

import re

from langchain.tools import tool

from fincon import analytics, config
from fincon.data_generator import CUSTOMERS


def normalize_week(raw) -> int:
    found = re.search(r"(\d+)", str(raw or ""))
    week = int(found.group(1)) if found else 4
    return week if week in config.WEEKS else 4          # default: the latest week


def normalize_customer(raw) -> str | None:
    text = str(raw or "").strip().lower().replace("ü", "u").replace("ue", "u")
    return next((c for c in CUSTOMERS if c.lower().replace("ü", "u").startswith(text[:4]) and text), None)


def _text(frame) -> str:
    return "No rows." if frame.empty else frame.to_string(index=False)


@tool
def get_finance_overview(week: str = "4") -> str:
    """Open receivables, overdue amount and %, DSO and the biggest overdue customers at the end of an October week (1-4)."""
    r = analytics.receivables(normalize_week(week))
    top = "\n".join(f"- {c['customer']}: open {c['open_eur']:,.0f} EUR, overdue {c['overdue_eur']:,.0f} EUR"
                    f"{', disputed ' + format(c['disputed_eur'], ',.0f') + ' EUR' if c['disputed_eur'] else ''}"
                    for c in r["customers"][:4])
    return (f"As of {r['as_of']}: open receivables {r['open_eur']:,.0f} EUR, overdue {r['overdue_eur']:,.0f} EUR "
            f"({r['overdue_pct']} %), DSO {r['dso_days']} days (target {config.DSO_TARGET_DAYS}).\n{top}")


@tool
def get_payment_behaviour() -> str:
    """Average days each customer paid after the due date, by invoice month (Jul-Oct). Positive = late."""
    return _text(analytics.payment_behaviour().reset_index())


@tool
def get_cost_centers(month: str = "Oct") -> str:
    """Cost centres actual vs budget (Sep or Oct) with variance and the reason for big overruns."""
    return _text(analytics.cost_centers("Sep" if "sep" in str(month).lower() else "Oct"))


@tool
def get_pnl(month: str = "Oct") -> str:
    """Simple P&L (revenue, material, cost centres, EBIT) actual vs budget for Sep or Oct."""
    return str(analytics.pnl("Sep" if "sep" in str(month).lower() else "Oct"))


@tool
def get_stock_status(week: str = "4") -> str:
    """Stock of 12 items in an October week: coverage in weeks, value, status (ok, risk, stock_out, excess, below_minimum)."""
    return _text(analytics.stock_status(normalize_week(week)))


@tool
def get_pallet_accounts(week: str = "4") -> str:
    """Exchange pallet balances with the carriers (pallets owed to us) in an October week."""
    return _text(analytics.pallet_accounts(normalize_week(week)))


ALL_TOOLS = [get_finance_overview, get_payment_behaviour, get_cost_centers, get_pnl, get_stock_status, get_pallet_accounts]
