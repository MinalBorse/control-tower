"""PVM, variance rules, forecast metrics and patterns (code only)."""

import pandas as pd
import pytest

from sales import analytics


def test_pvm_on_a_tiny_example():
    # Budget: 10 x A at 10 EUR + 10 x B at 20 EUR = 300. Actual: 15 x A at 9 EUR + 5 x B at 20 EUR = 235.
    rows = pd.DataFrame({
        "budget_qty": [10, 10], "budget_price": [10.0, 20.0], "actual_qty": [15, 5], "actual_price": [9.0, 20.0],
        "ly_qty": [0, 0], "ly_price": [0.0, 0.0]})
    for p in ("budget", "actual", "ly"):
        rows[f"{p}_rev"] = rows[f"{p}_qty"] * rows[f"{p}_price"]
    result = analytics.pvm(rows)
    assert result["price_effect"] == -15.0      # (9 - 10) x 15
    assert result["volume_effect"] == 0.0       # same 20 units in total
    assert result["mix_effect"] == -50.0        # more cheap A, fewer dear B
    assert result["price_effect"] + result["volume_effect"] + result["mix_effect"] == result["var_eur"] == -65.0


def test_pvm_always_reconciles():
    for month in analytics.months():
        for c in analytics.month_customers(month):
            assert abs(c["price_effect"] + c["volume_effect"] + c["mix_effect"] - c["var_eur"]) < 0.01


@pytest.mark.parametrize("customer, driver, direction, status", [
    ("Fischer", "volume", "negative", "escalate"), ("Becker", "price", "negative", "investigate"),
    ("Schulz", "mix", "negative", "investigate"), ("Hartmann", "volume", "positive", "escalate")])
def test_october_stories(customer, driver, direction, status):
    assert analytics.rule_based_driver(customer, 10)[:2] == (driver, direction)
    assert analytics.customer_variance(customer, 10)["status"] == status


def test_only_october_stories_are_flagged():
    flagged = {(c["customer"], m) for m in analytics.months() for c in analytics.month_customers(m) if c["status"] != "on_budget"}
    assert flagged == {("Fischer", 10), ("Becker", 10), ("Schulz", 10), ("Hartmann", 10)}


def test_last_year_trap():
    vogel = analytics.customer_variance("Vogel", 10)
    assert vogel["var_ly_pct"] < -15 and vogel["status"] == "on_budget"


@pytest.mark.parametrize("rep, pattern", [("Anna", "accurate"), ("Ben", "over_forecasting"), ("Clara", "under_forecasting")])
def test_rep_patterns(rep, pattern):
    assert analytics.rep_accuracy(rep)["pattern"] == pattern


def test_correction_factors_point_the_right_way():
    assert analytics.correction_factor("Ben") < 1 < analytics.correction_factor("Clara")


def test_hardest_product_is_p_h():
    assert analytics.accuracy_by("product").sort_values("wape_pct").iloc[-1]["product"] == "P-H"


def test_recurring_patterns():
    assert [p for p, _ in analytics.detect_recurring_patterns()] == ["Fischer", "Ben", "Clara"]
