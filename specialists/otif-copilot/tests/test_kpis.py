"""OTIF formulas, causes, traps, penalties and recurring patterns (code only)."""

import pytest

from otif import kpis


def test_data_size():
    assert len(kpis.outbound_scored()) == 400       # 5 customers x 4 lines x 20 days
    assert len(kpis.inbound_scored()) == 80         # 4 suppliers x 20 days


@pytest.mark.parametrize("customer, week, otif, status", [
    ("Becker", 2, 80.0, "escalate"),     # key customer below 90 %
    ("Schulz", 3, 70.0, "miss"),
    ("Weber", 3, 80.0, "miss"),
    ("Fischer", 4, 80.0, "miss"),
    ("Weber", 4, 90.0, "miss"),          # not a key customer, so no escalation
    ("Hartmann", 4, 100.0, "on_target"),
])
def test_customer_status(customer, week, otif, status):
    c = kpis.customer_week(customer, week)
    assert (c["otif_pct"], c["status"]) == (otif, status)


def test_stock_out_is_an_in_full_problem_not_on_time():
    c = kpis.customer_week("Becker", 2)
    assert c["on_time_pct"] == 100.0 and c["in_full_pct"] == 80.0


@pytest.mark.parametrize("customer, week, cause", [
    ("Becker", 2, "stock_out"), ("Schulz", 3, "late_production"), ("Weber", 3, "carrier_delay"),
    ("Fischer", 4, "late_production"), ("Weber", 4, "picking_error")])
def test_outbound_causes(customer, week, cause):
    assert kpis.rule_based_outbound_cause(customer, week)[0] == cause


def test_customer_date_change_is_not_a_failure():
    assert kpis.customer_week("Hartmann", 2)["otif_pct"] == 100.0


def test_single_late_line_stays_on_target():
    assert kpis.customer_week("Schulz", 1)["status"] == "on_target"


@pytest.mark.parametrize("supplier, otif, level, cause", [
    ("Kontakt GmbH", 85.0, "improvement_request", "transport_delay"),
    ("Lager AG", 85.0, "improvement_request", "supplier_shortage"),
    ("Folien KG", 75.0, "formal_warning", "late_dispatch"),
    ("Stahl Nord", 100.0, "on_target", "none")])
def test_supplier_scorecards(supplier, otif, level, cause):
    s = kpis.supplier_scorecard(supplier)
    assert (s["otif_pct"], s["level"], kpis.rule_based_inbound_cause(supplier)[0]) == (otif, level, cause)


def test_folien_penalty_follows_the_contract():
    # 4 Mondays: 60 rolls x 85 EUR = 5,100 EUR, 1 day late x 2 % = 102 EUR each -> 408 EUR
    # Thursday: 3 rolls rejected -> 3 x 85 EUR x 5 % shortfall = 12.75 EUR
    assert kpis.supplier_scorecard("Folien KG")["penalty_eur"] == 420.75


def test_recurring_patterns():
    partners = [p for p, _ in kpis.detect_recurring_patterns()]
    assert partners == ["Folien KG", "Weber"]
