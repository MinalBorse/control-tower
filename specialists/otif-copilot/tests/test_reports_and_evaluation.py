"""Reports and free evaluations."""

from otif import evaluation
from otif.report import build_customer_report, build_supplier_report, customer_matrix, outbound_overview


def test_overview_and_matrix():
    assert list(outbound_overview()["otif_pct"]) == [99.0, 96.0, 90.0, 94.0]
    assert customer_matrix().loc["Schulz", "W3"] == 70.0


def test_reports_contain_the_key_numbers():
    assert "90.0 % OTIF" in build_customer_report(3)
    assert "420.75 EUR" in build_supplier_report()


def test_evaluations_are_perfect_on_planted_data():
    assert evaluation.evaluate_outbound()["metrics"]["pipeline_cause_accuracy"] == 1.0
    assert evaluation.evaluate_inbound()["metrics"]["level_accuracy"] == 1.0
    assert all(evaluation.evaluate_traps().values())


def test_ai_evaluations_skip_in_demo_mode():
    assert evaluation.evaluate_tool_calling() is None
