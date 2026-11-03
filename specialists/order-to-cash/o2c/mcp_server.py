"""mcp_server.py: read-only order-to-cash tools (the Control Tower's link). Run with MCP_TRANSPORT=stdio from a client."""

import os

from mcp.server.fastmcp import FastMCP

from o2c import analytics as a

server = FastMCP(name="order-to-cash", host="127.0.0.1", port=8000, instructions="Read-only order margins, leakage, logistics and FX.")


@server.tool()
def loss_orders() -> str:
    """Orders with a negative true margin."""
    m = a.margins()
    return m[m["margin"] < 0][["order_id", "customer", "margin", "margin_pct"]].to_string(index=False)


@server.tool()
def price_leakage() -> str:
    """Discounts above policy without approval, per rep."""
    return a.leakage().groupby("rep")["leakage_eur"].sum().to_string()


@server.tool()
def fx_exposure() -> str:
    """Foreign-currency revenue and the currency effect."""
    return a.fx_exposure().to_string(index=False)


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
