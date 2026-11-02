"""The bridge to the four projects."""

import pytest

from tower.specialists import FACTS, consult, extract_partners, kpi_snapshot


@pytest.mark.parametrize("text, expected", [
    ("Why did we lose part of Fischer's business?", ["Fischer"]),
    ("What did the m5 breakdown on line 2 cost?", ["M-05", "L2"]),
    ("How is Kontakt GmbH affecting us?", ["Kontakt GmbH"]),
    ("Is Ben's forecast reliable?", ["Ben"]),
    ("What is the capital of France?", []),
])
def test_extract_partners(text, expected):
    assert extract_partners(text) == expected


@pytest.mark.parametrize("name", list(FACTS))
def test_every_specialist_gives_facts(name):
    result = consult(name, "overview", [])
    assert result["facts"] and result["agent_answer"] is None      # no agent in demo mode


def test_snapshot_matches_the_specialist_projects():
    s = kpi_snapshot()
    assert s["otif"]["customer_otif_pct"] == 94.75
    assert s["otif"]["supplier_otif_pct"] == 86.25
    assert s["otif"]["penalties_eur"] == 823.95
    assert s["sales"]["var_pct"] == -3.9
    assert s["plan_adherence"]["line_weeks_on_target"] == 8
