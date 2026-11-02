"""Weekly report and the free evaluations."""

from adherence import evaluation
from adherence.report import build_weekly_report, plant_overview


def test_overview_has_four_weeks():
    table = plant_overview()
    assert list(table["week"]) == [1, 2, 3, 4]
    assert list(table["lines_on_target"]) == ["3/3", "2/3", "1/3", "2/3"]


def test_report_explains_schedule_only_miss():
    assert "schedule compliance missed" in build_weekly_report(4)


def test_miss_detection_is_perfect():
    metrics = evaluation.evaluate_miss_detection()["metrics"]
    assert metrics == {"recall": 1.0, "precision": 1.0, "false_alarms": 0, "kpi_type_correct": 1.0}


def test_pipeline_root_causes_are_all_correct():
    assert evaluation.evaluate_root_causes()["metrics"]["pipeline_accuracy"] == 1.0


def test_ai_evaluations_skip_in_demo_mode():
    assert evaluation.evaluate_tool_calling() is None
