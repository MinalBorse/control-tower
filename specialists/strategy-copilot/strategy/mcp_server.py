"""mcp_server.py: read-only strategy facts for the Control Tower."""

import os

from mcp.server.fastmcp import FastMCP

from strategy import analytics as a

server = FastMCP(name="strategy-copilot", host="127.0.0.1", port=8000, instructions="Read-only strategy facts.")


@server.tool()
def summary() -> str:
    """The headline findings and the evaluation of the planted stories."""
    return str(a.evaluate())


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
