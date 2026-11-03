"""The Process Suite against its planted stories."""

import asyncio

from procs import analytics as a
from procs.mcp_server import server


def test_every_planted_story():
    assert [k for k, v in a.evaluate().items() if not v] == []


def test_blocked_money():
    m = a.three_way_match()
    assert m[m["status"] != "ok to pay"]["at_risk_eur"].sum() > 0


def test_people_model_is_team_level_in_mcp():
    out = asyncio.run(server.call_tool("team_attrition", {}))
    assert "E001" not in str(out)                     # no individual employees leave through MCP
