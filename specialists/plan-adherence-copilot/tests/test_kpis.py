"""KPI formulas, statuses, loss attribution and recurring patterns."""

import pytest

from adherence import kpis


def test_four_weeks_three_lines():
    assert kpis.weeks() == [1, 2, 3, 4]
    assert kpis.lines() == ["L1", "L2", "L3"]


def test_weekly_plan_is_constant():
    # 4,500 + 3,000 + 6,000 planned units every week
    assert all(kpis.plant_week_totals(w)["planned"] == 13_500 for w in kpis.weeks())


def test_rush_order_hurts_schedule_but_not_volume():
    k = kpis.line_week_kpis("L3", 4)
    assert k["volume_pct"] >= 95.0            # enough units in total...
    assert k["schedule_pct"] < 95.0           # ...but not the planned products
    assert k["produced_off_plan"] == 600      # the 600 P-H rush units


def test_pulling_products_forward_counts_for_volume_only():
    k = kpis.line_week_kpis("L1", 3)
    assert k["volume_pct"] > k["schedule_pct"]


def test_volume_is_capped_at_100_percent():
    for week in kpis.weeks():
        for k in kpis.week_kpis(week):
            assert k["volume_pct"] <= 100.0


@pytest.mark.parametrize("line, week, status", [
    ("L1", 1, "on_target"), ("L2", 2, "major_miss"), ("L1", 3, "miss"), ("L2", 3, "miss"), ("L3", 4, "miss")])
def test_status_rules(line, week, status):
    assert kpis.line_week_kpis(line, week)["status"] == status


@pytest.mark.parametrize("line, week, cause", [
    ("L2", 2, "breakdown"), ("L1", 3, "material_shortage"), ("L2", 3, "scrap"), ("L3", 4, "rush_order")])
def test_rule_based_root_cause(line, week, cause):
    assert kpis.rule_based_root_cause(line, week)[0] == cause


def test_harmless_events_cost_nothing():
    # W1 L1 demand change was re-planned, W2 L3 late film roll had no impact.
    assert kpis.loss_buckets("L1", 1)["rush_order"] == 0
    assert kpis.loss_buckets("L3", 2)["material_shortage"] == 0


def test_recurring_monday_changeover_found_only_on_l3():
    assert "every Mon" in kpis.detect_recurring_patterns("L3")[0]
    assert kpis.detect_recurring_patterns("L1") == []
