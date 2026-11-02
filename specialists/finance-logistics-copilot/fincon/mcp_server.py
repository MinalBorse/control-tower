"""
mcp_server.py
=============
Read-only Finance & Logistics tools as an MCP server (stdio for the Control Tower, HTTP otherwise).
"""

import os

from mcp.server.fastmcp import FastMCP

from fincon import analytics

server = FastMCP(name="finance-logistics-copilot", host="127.0.0.1", port=8000,
                 instructions="Read-only receivables, cost centres, EBIT, stock and pallet balances.")


@server.tool()
def finance_overview(week: int = 4) -> str:
    """Receivables, overdue and DSO at the end of an October week (1-4)."""
    return str({k: v for k, v in analytics.receivables(max(1, min(4, int(week)))).items()})


@server.tool()
def stock_status(week: int = 4) -> str:
    """Stock coverage and status of 12 items in an October week."""
    return analytics.stock_status(max(1, min(4, int(week)))).to_string(index=False)


@server.tool()
def pallet_accounts(week: int = 4) -> str:
    """Open exchange pallets per carrier."""
    return analytics.pallet_accounts(max(1, min(4, int(week)))).to_string(index=False)


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
