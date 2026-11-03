"""The read-only MCP server lists its tools and has no write tool."""

import asyncio

from cyber.mcp_server import server


def test_tools_are_read_only():
    names = {t.name for t in asyncio.run(server.list_tools())}
    assert names == {"list_incidents", "incident_timeline", "attack_reach", "health"}
