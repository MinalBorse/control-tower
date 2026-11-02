"""
mcp_server.py
=============
Read-only sales tools as an MCP server (Sprint 2). No write tools ("confused deputy" protection).
Run: python -m sales.mcp_server  ->  http://127.0.0.1:8000/mcp   (pinned to mcp<2 for FastMCP)
"""

from mcp.server.fastmcp import FastMCP

from sales import analytics
from sales.report import build_monthly_report
from sales.tools import normalize_customer, normalize_month, normalize_rep

server = FastMCP(name="sales-copilot", host="127.0.0.1", port=8000,
                 instructions="Read-only sales variance, price-volume-mix and forecast accuracy.")


@server.tool()
def customer_variance(customer: str, month: str) -> str:
    """Actual vs budget with price, volume and mix effects for one customer and month (Jan-Oct 2026)."""
    name, m = normalize_customer(customer), normalize_month(month)
    return str(analytics.customer_variance(name, m)) if name and m else "Unknown customer or month."


@server.tool()
def rep_accuracy(rep: str) -> str:
    """Forecast WAPE, bias and pattern of one sales rep (Anna, Ben, Clara)."""
    name = normalize_rep(rep)
    return str(analytics.rep_accuracy(name)) if name else "Unknown rep."


@server.tool()
def monthly_report(month: str) -> str:
    """The monthly sales report in markdown."""
    m = normalize_month(month)
    return build_monthly_report(m) if m else "Unknown month."


if __name__ == "__main__":
    import os
    # stdio when started by the Control Tower (MCP client), HTTP otherwise
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
