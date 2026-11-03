"""Control Tower 4.3: smarter analysis and the usability features."""

from tower import intelligence as it


def test_link_discovery_only_proposes_new_unexplained_links():
    proposals = it.discover_links()
    known = it._existing_links()
    assert len(proposals) >= 1
    assert not any((r.cause, r.effect) in known for r in proposals.itertuples())
    assert (proposals["status"] == "proposed: a person must confirm").all()
    assert "O2C-LOSS" not in set(proposals["cause"]) | set(proposals["effect"])     # broad partners only: never linked


def test_root_causes_ranked_by_money():
    r = it.rank_root_causes()
    assert r["money_avoided_eur"].is_monotonic_decreasing and r.iloc[0]["chain"] == "becker"


def test_damped_forecast_stays_realistic():
    f = it.forecast()
    assert f["in_4_weeks"].min() > 0                      # a straight line sent six departments to 0
    assert 40 < it.company_forecast()["forecast"] < 61.1


def test_one_anomaly_week_across_divisions():
    a = it.anomalies()
    assert len(a) == 1 and len(a[0]["divisions"]) >= 3


def test_scenarios_use_the_copilots():
    s = it.scenarios()
    assert len(s) == 4 and it.scenario_typhoon(3)["revenue_at_risk_eur"] > it.scenario_typhoon(1)["revenue_at_risk_eur"]


def test_explain_role_view_notify_and_deck(tmp_path):
    assert it.explain("treasury")["light"] == "red"
    assert all(d["department"] for d in it.role_view("CFO")["departments"])
    assert it.notify("teams")["dry_run"] and it.notify("email")["dry_run"]              # nothing sent without settings
    from pptx import Presentation
    assert len(Presentation(str(it.meeting_deck(tmp_path / "review.pptx"))).slides) == 7      # title + 6 content slides
