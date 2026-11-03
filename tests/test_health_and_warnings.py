"""Health score and early warnings."""

import pytest

from tower import evaluation
from tower.health import AREAS, light, overall, score_kpi, trend


@pytest.mark.parametrize("value, target, floor, higher, expected", [
    (96, 95, 80, True, 100.0), (80, 95, 80, True, 0.0), (87.5, 95, 80, True, 50.0),
    (39.5, 40, 70, False, 100.0), (55, 40, 70, False, 50.0)])
def test_score_kpi(value, target, floor, higher, expected):
    assert score_kpi(value, target, floor, higher) == expected


def test_lights():
    assert (light(90), light(70), light(50)) == ("green", "amber", "red")


def test_overall_falls_every_week_as_problems_pile_up():
    values = [t["overall"] for t in trend()]
    assert values == sorted(values, reverse=True) and values[0] > 80 > 65 > values[-1]      # 81.5 -> 60.4 over October


def test_every_area_scored():
    assert set(overall(4)["areas"]) == set(AREAS)


def test_warnings_find_every_planted_trend_and_nothing_else():
    result = evaluation.evaluate_warnings()
    assert result["recall"] == 1.0 and result["precision"] == 1.0


def test_spare_part_warning_comes_before_the_breakdown():
    from tower.warnings import all_warnings
    spare = next(w for w in all_warnings() if w["subject"] == "SB-12-SET")
    assert spare["first_signal"] == "week 1"          # the breakdown happened in week 2
