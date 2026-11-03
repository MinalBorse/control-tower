"""Control Tower 4.1: the platform features and the new chains."""

from tower import causal_map
from tower.platform import briefing, follow_up, what_if


def test_what_if_respects_and_causes_and_partial_effects():
    assert round(what_if("fischer", "PLN-L3-W4")["money_avoided_eur"]) == 18198          # net: Fischer loss gone, Hartmann gain gone too
    assert round(what_if("becker", "STK-SB12")["money_avoided_eur"]) == 185242          # AND: no 12-hour stop without the missing spare
    assert what_if("cyber", "CYB-BACKUP")["money_avoided_eur"] == 27000.0               # PARTIAL: 8 of 12 hours
    assert what_if("typhoon", "PRC-C12")["money_avoided_eur"] == 78571.0                # AND: no gap with a second source


def test_follow_up_marks_simulated_readings():
    f = follow_up()
    assert f[f["source"] == "Quality Center CAPA data"]["effective"].tolist() == [True, False, False]
    assert (f["source"] == "SIMULATED November reading").sum() == 4


def test_briefing_only_reports_what_is_new():
    first = briefing(save=True)
    second = briefing(save=True)
    assert first["new_warnings"] and second["new_warnings"] == [] and second["health_change"] == 0.0


def test_new_chains_cross_copilots():
    specialists = {c.id: {causal_map.events()[e].specialist for e in c.event_ids} for c in causal_map.CHAINS}
    assert {"cyber", "enterprise"} <= specialists["cyber"]
    assert {"scrt", "enterprise"} <= specialists["typhoon"]
    assert {"qse", "plan_adherence"} <= specialists["quality"]
    assert "procs" in specialists["fischer"]
