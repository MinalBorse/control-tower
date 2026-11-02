"""Report and free evaluations."""

from sales import evaluation
from sales.report import build_monthly_report, monthly_overview


def test_overview_only_october_has_customers_to_explain():
    table = monthly_overview()
    assert list(table["customers_to_explain"]) == [0] * 9 + [4]


def test_report_contains_bridge_and_forecast_table():
    report = build_monthly_report(10)
    assert "Variance bridge Oct" in report and "Forecast accuracy" in report


def test_evaluations():
    assert evaluation.evaluate_variance()["metrics"]["pipeline_accuracy"] == 1.0
    assert evaluation.evaluate_forecast()["metrics"]["hardest_product"] == "P-H"
    assert all(evaluation.evaluate_traps().values())
    assert evaluation.evaluate_pvm_reconciliation()["max_difference_eur"] == 0.0
    assert evaluation.evaluate_tool_calling() is None
