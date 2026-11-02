"""The department framework against the planted stories."""

import pytest

from enterprise import analytics
from enterprise.departments import DEPARTMENTS
from enterprise.tools import get_department_kpis, make_department_tools, normalize_department


def test_warnings_find_every_story_and_nothing_else():
    result = analytics.evaluate()
    assert result["recall"] == 1.0 and result["precision"] == 1.0


@pytest.mark.parametrize("dept", list(DEPARTMENTS))
def test_every_department_has_a_score_every_week(dept):
    for week in (1, 2, 3, 4):
        assert 0 <= analytics.department_score(dept, week)["score"] <= 100


def test_healthy_controls_stay_quiet():
    quiet = {("ehs", "lost_time_incidents"), ("it", "erp_uptime"), ("it", "open_tickets"), ("hr", "open_positions"),
             ("procurement", "contract_coverage"), ("rd", "spend_vs_budget"), ("rd", "prototype_pass")}
    assert not quiet & {(w["department"], w["kpi"]) for w in analytics.warnings()}


@pytest.mark.parametrize("raw, expected", [("Marketing", "marketing"), ("R&D", "rd"), ("safety", "ehs"),
                                           ("customer service", "customer_service"), ("purchasing", "procurement")])
def test_department_names(raw, expected):
    assert normalize_department(raw) == expected


def test_department_tools_only_see_their_department():
    tools = {t.name: t for t in make_department_tools("hr")}
    assert set(tools) == {"my_kpis", "my_notes", "my_warnings"}
    assert "HR" in tools["my_kpis"].invoke({"week": 4}) and "Marketing" not in tools["my_kpis"].invoke({"week": 4})


def test_company_tool():
    assert "Near misses" in get_department_kpis.invoke({"department": "safety", "week": 4})
