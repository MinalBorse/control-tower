"""Input repair, every chart, and search filters."""

import pytest

from sales import analytics, charts
from sales.knowledge_base import get_knowledge_base
from sales.tools import get_product_lines, normalize_customer, normalize_month, normalize_rep


@pytest.mark.parametrize("raw, expected", [("fischer", "Fischer"), ("kruger", "Krüger"), ("krueger", "Krüger"), ("Krüger", "Krüger")])
def test_customer_repair(raw, expected):
    assert normalize_customer(raw) == expected


@pytest.mark.parametrize("raw", ["Oct", "october", "10", "M10"])
def test_month_repair(raw):
    assert normalize_month(raw) == 10


def test_unknowns_and_bad_tool_input():
    assert normalize_month("Dec") is None and normalize_rep("Zoe") is None
    assert get_product_lines.invoke({"customer": "Nobody", "month": "Oct"}) == "Unknown customer or month."


ARGS = {"cumulative_ytd": (10,), "pvm_waterfall": (None, "t"), "customer_variance_bars": (10,), "customer_pvm_stacked": (10,),
        "actual_budget_ly_bars": (10,), "region_bars": (10,), "product_mix": (10,), "price_volume_map": (10,),
        "revenue_treemap": (10,), "customer_trend": ("Fischer",), "wape_by": ("product",)}


@pytest.mark.parametrize("chart", charts.ALL_CHARTS, ids=lambda f: f.__name__)
def test_every_chart_builds(chart):
    args = ARGS.get(chart.__name__, ())
    if chart.__name__ == "pvm_waterfall":
        args = (analytics.month_total(10), "t")
    assert len(chart(*args).data) > 0


def test_note_filters():
    hits = get_knowledge_base().search("competitor", kind="note", partner="Fischer", month=10)
    assert hits[0]["source_id"] == "CRM-001"
