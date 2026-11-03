"""Business impact, risk in euros, health, deadlines and NIST CSF coverage."""

from cyber import charts, governance, risk
from cyber.correlation import incidents
from cyber.impact import business_impact, containment_options


def _phishing():
    return next(i["incident_id"] for i in incidents() if "Impact" in i["tactics"])


def test_impact_uses_the_old_backup():
    impact = business_impact(_phishing())
    assert impact["production_hours"] == 12 and impact["revenue_at_risk_eur"] == 40_500


def test_isolating_a_server_needs_a_senior():
    options = {o["action"]: o for o in containment_options(_phishing())}
    assert options["Isolate the planning server SRV-PLAN01"]["approver"] == "senior analyst"
    assert options["Isolate the whole office network"]["approver"] == "CISO"


def test_risk_curve_falls():
    curve = risk.exceedance_curve()["chance_pct"].tolist()
    assert curve == sorted(curve, reverse=True) and risk.summary()["expected_loss_eur"].sum() > 0


def test_health_and_deadlines():
    assert governance.area_health()["score"].between(0, 100).all()
    reports = {d["report"] for d in governance.deadlines()}
    assert {"NIS2 early warning", "GDPR notification"} <= reports


def test_csf_covers_all_six_functions():
    assert set(governance.csf_coverage()["function"]) == {"Govern", "Identify", "Protect", "Detect", "Respond", "Recover"}


def test_every_chart_builds():
    for make in charts.ALL:
        assert len(make().data) > 0
