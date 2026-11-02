"""
mcp_server.py
=============
Read-only KPI tools as an MCP server (Sprint 2, Model Context Protocol).
Any MCP client (Claude Desktop, Cursor, another LangChain app) can ask for KPIs.
No write tools are exposed, so an outside AI cannot become a "confused deputy".

Run:  python -m adherence.mcp_server     ->  http://127.0.0.1:8000/mcp
(Pinned to mcp<2 because the course uses FastMCP, renamed in MCP 2.)
"""

from mcp.server.fastmcp import FastMCP

from adherence import kpis
from adherence.knowledge_base import format_hits_for_llm, get_knowledge_base
from adherence.report import build_weekly_report
from adherence.tools import normalize_line, normalize_week

server = FastMCP(name="plan-adherence-copilot", host="127.0.0.1", port=8000,
                 instructions="Read-only plan vs actual KPIs, weekly reports and plant procedures.")


@server.tool()
def line_kpis(line: str, week: int) -> str:
    """Plan, produced, volume and schedule compliance for one line (L1-L3) and week (1-4)."""
    line, week = normalize_line(line), normalize_week(week)
    if line is None or week is None:
        return "Unknown line or week. Lines: L1, L2, L3. Weeks: 1-4."
    return str(kpis.line_week_kpis(line, week))


@server.tool()
def weekly_report(week: int) -> str:
    """The weekly compliance report in markdown."""
    week = normalize_week(week)
    return build_weekly_report(week) if week else "Unknown week. Weeks: 1-4."


@server.tool()
def search_procedures(query: str) -> str:
    """Search plant procedures (KPI rules, SOPs, corrective actions)."""
    return format_hits_for_llm(get_knowledge_base().search(query[:300], kind="procedure"))


if __name__ == "__main__":
    import os
    # stdio when started by the Control Tower (MCP client), HTTP otherwise
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
