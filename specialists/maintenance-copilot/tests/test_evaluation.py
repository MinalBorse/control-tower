"""Tests for the free evaluations."""

from copilot import evaluation


def test_detection_is_perfect_on_planted_data():
    metrics = evaluation.evaluate_detection()["metrics"]
    assert metrics["recall"] == 1.0
    assert metrics["precision"] == 1.0
    assert metrics["false_alarms"] == 0
    assert metrics["avg_lead_time_days"] > 0


def test_retrieval_eval_has_three_modes():
    table = evaluation.evaluate_retrieval()["table"]
    assert list(table["mode"]) == ["keyword", "vector", "hybrid"]


def test_llm_evaluations_skip_in_demo_mode():
    assert evaluation.evaluate_tool_calling() is None
    assert evaluation.compare_prompt_variants() is None
