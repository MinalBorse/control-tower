"""
mcp_server.py
=============
Read-only OTIF tools as an MCP server (Sprint 2). No write tools, so an outside
AI app can never approve, send or change anything ("confused deputy" protection).
Run: python -m otif.mcp_server  ->  http://127.0.0.1:8000/mcp   (pinned to mcp<2 for FastMCP)
"""

from mcp.server.fastmcp import FastMCP

from otif import kpis
from otif.report import build_customer_report, build_supplier_report
from otif.tools import normalize_customer, normalize_supplier, normalize_week

server = FastMCP(name="otif-copilot", host="127.0.0.1", port=8000,
                 instructions="Read-only customer and supplier OTIF numbers and reports.")


@server.tool()
def customer_otif(customer: str, week: int) -> str:
    """OTIF of one customer (Hartmann, Becker, Schulz, Weber, Fischer) in one week (1-4)."""
    name, wk = normalize_customer(customer), normalize_week(week)
    return str(kpis.customer_week(name, wk)) if name and wk else "Unknown customer or week."


@server.tool()
def supplier_scorecard(supplier: str) -> str:
    """Monthly OTIF scorecard and penalty of one supplier."""
    name = normalize_supplier(supplier)
    return str(kpis.supplier_scorecard(name)) if name else "Unknown supplier."


@server.tool()
def customer_report(week: int) -> str:
    """Customer OTIF report for one week (markdown)."""
    wk = normalize_week(week)
    return build_customer_report(wk) if wk else "Unknown week."


@server.tool()
def supplier_report() -> str:
    """Supplier OTIF report for the month (markdown)."""
    return build_supplier_report()


if __name__ == "__main__":
    import os
    # stdio when started by the Control Tower (MCP client), HTTP otherwise
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
