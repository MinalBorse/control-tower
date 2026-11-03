"""mcp_server.py: read-only service KPIs for the Control Tower."""

import os

from mcp.server.fastmcp import FastMCP

from csr.agent import kpis

server = FastMCP(name="customer-service-agent", host="127.0.0.1", port=8000, instructions="Read-only service resolution KPIs.")


@server.tool()
def service_kpis() -> str:
    """Resolution rate, approvals waiting, handovers and cost."""
    return str(kpis())


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
