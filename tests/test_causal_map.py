"""The cause map: every event is checked by a specialist's own code."""

import pytest

from tower import causal_map


def test_every_event_is_verified():
    assert all(e.verified for e in causal_map.events().values())
    assert len(causal_map.events()) == 54


@pytest.mark.parametrize("chain_id, impact", [("becker", -15878.88), ("schulz", -19600.0), ("fischer", 5801.77)])
def test_chains_verified_with_revenue_effect(chain_id, impact):
    report = causal_map.chain_report(causal_map.chain(chain_id))
    assert report["verified"] and report["impact_eur"] == impact


def test_lager_check_is_strict_about_the_part():
    # The link to M-05 is only true if the late delivery was the SPINDLE bearing set.
    assert "SB-12-SET" in causal_map.events()["INB-LAGER"].evidence


def test_chains_and_specialists_for_partners():
    assert [c["id"] for c in causal_map.chains_for(["Fischer"])] == ["fischer"]
    assert [c["id"] for c in causal_map.chains_for(["Hartmann"])] == ["fischer"]
    assert [c["id"] for c in causal_map.chains_for(["Weber"])] == ["nordlog"]
    assert causal_map.specialists_for(["Weber"]) == ["finance_logistics", "otif"]
    assert causal_map.specialists_for(["M-05"]) == ["enterprise", "finance_logistics", "maintenance", "otif", "plan_adherence", "sales", "treasury"]


def test_specificity_rule():
    # "the M-05 breakdown on line 2": the specific machine wins, the week-3 scrap chain on L2 is not pulled in
    assert [c["id"] for c in causal_map.chains_for(["M-05", "L2"])] == ["becker"]
    # only the broad line named: both L2 chains are relevant
    assert {c["id"] for c in causal_map.chains_for(["L2"])} == {"becker", "quality"}


def test_departments_join_the_chains():
    fischer = {e["id"] for e in causal_map.chain_report(causal_map.chain("fischer"))["events"]}
    assert {"MKT-CAMPAIGN", "CS-FISCHER", "HR-OVERTIME", "EHS-NEARMISS"} <= fischer


def test_money_effects_of_every_kind():
    becker = causal_map.chain_report(causal_map.chain("becker"))["impacts"]
    assert set(becker) == {"revenue", "cost", "cash"} and becker["cash"] < -100_000
    assert causal_map.chain_report(causal_map.chain("ben"))["impacts"]["stock"] < 0
    assert causal_map.chain_report(causal_map.chain("nordlog"))["impacts"]["pallets"] < 0
