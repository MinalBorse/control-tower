"""mcp_server.py: read-only Process Suite tools for the Control Tower."""

import os

from mcp.server.fastmcp import FastMCP

from procs import analytics as a

server = FastMCP(name="process-suite", host="127.0.0.1", port=8000, instructions="Read-only P2P, S&OP, scheduling, service desk and people facts.")


@server.tool()
def invoices_blocked() -> str:
    """Invoices that fail the three-way match."""
    m = a.three_way_match()
    return m[m["status"] != "ok to pay"][["invoice", "supplier", "status", "at_risk_eur"]].to_string(index=False)


@server.tool()
def capacity_overloads() -> str:
    """Lines and months above 95 % utilisation."""
    return a.sop_plan().query("overload").to_string(index=False)


@server.tool()
def team_attrition() -> str:
    """Average attrition risk per team (no individual names)."""
    return a.attrition_by_team().to_string(index=False)


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
