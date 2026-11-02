"""
mcp_server.py
=============
Read-only department tools as an MCP server (stdio for the Control Tower, HTTP otherwise).
"""

import os

from mcp.server.fastmcp import FastMCP

from enterprise import analytics
from enterprise.tools import normalize_department

server = FastMCP(name="business-functions-copilot", host="127.0.0.1", port=8000,
                 instructions="Read-only KPIs, notes and warnings of nine departments.")


@server.tool()
def department_kpis(department: str, week: int = 4) -> str:
    """KPIs and scores of one department in an October week."""
    dept = normalize_department(department)
    return str(analytics.kpi_table(dept, max(1, min(4, int(week))))) if dept else "Unknown department."


@server.tool()
def department_warnings() -> str:
    """Early warnings of all departments."""
    return str(analytics.warnings())


@server.tool()
def department_notes(department: str) -> str:
    """Weekly notes of one department."""
    dept = normalize_department(department)
    return "\n".join(analytics.notes(dept)) if dept else "Unknown department."


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
