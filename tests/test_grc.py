"""Control Tower 4.0: the four new copilots and the GRC layer."""

from tower import grc


def test_every_newer_copilot_reports():
    assert set(grc.copilot_status()["copilot"]) == set(grc.NEW_COPILOTS.values())


def test_register_is_filled_from_every_new_copilot():
    sources = set(grc.risk_register()["source"])
    assert {"Cyber Defense Center", "Supply Chain Tower", "Quality & Service Center", "Order-to-Cash Command Center"} <= sources


def test_scores_and_appetite():
    r = grc.risk_register()
    assert (r["score"] == r["likelihood"] * r["impact"]).all()
    assert (r[r["score"] >= 15]["appetite"] == "above appetite").all()
    assert r.iloc[0]["risk_id"] == "R-QS-BORE"                       # the biggest: field failures of worn-tool housings


def test_impact_scale():
    assert [grc.impact_level(v) for v in (5_000, 20_000, 60_000, 200_000, 300_000)] == [1, 2, 3, 4, 5]


def test_control_tests_use_copilot_evidence():
    t = grc.control_tests().set_index("control")
    assert not t.loc["C-01", "passed"] and "9 days" in t.loc["C-01", "evidence"]      # the planning server backup (Cyber)
    assert t.loc["C-04", "passed"] and t.loc["C-05", "passed"]                        # supply-chain verification, quality gauge check
    assert not t.loc["C-06", "passed"]                                                # discount leakage (Order-to-Cash)


def test_every_failed_control_becomes_a_finding():
    assert len(grc.audit_findings()) == int((~grc.control_tests()["passed"]).sum())
