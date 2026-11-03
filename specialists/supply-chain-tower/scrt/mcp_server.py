"""mcp_server.py: read-only supply chain tools for other apps (e.g. the Werk Nord Control Tower)."""

import os

from mcp.server.fastmcp import FastMCP

from scrt.network import resilience_table
from scrt.risk_scores import supplier_scores
from scrt.verification import verified_news

server = FastMCP(name="supply-chain-tower", host="127.0.0.1", port=8000, instructions="Read-only supplier risk, resilience and news.")


@server.tool()
def top_supplier_risks(n: int = 10) -> str:
    """The riskiest suppliers."""
    return supplier_scores().head(n)[["name", "tier", "overall", "main_driver"]].to_string(index=False)


@server.tool()
def resilience_gaps() -> str:
    """Time to survive vs time to recover per supplier."""
    return resilience_table()[["name", "component", "tts_days", "ttr_days", "gap_days", "revenue_at_risk_eur"]].to_string(index=False)


@server.tool()
def news_status() -> str:
    """News with verification status."""
    return verified_news()[["news_id", "status", "title"]].to_string(index=False)


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
