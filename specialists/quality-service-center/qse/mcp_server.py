"""
mcp_server.py
=============
Read-only quality tools over MCP. THIS IS THE LINK TO THE WERK NORD CONTROL TOWER: the tower's MCP client
can start this server (MCP_TRANSPORT=stdio) like its other specialists. No write tools: decisions stay
in the 8D graph with approvals.
"""

import os

from mcp.server.fastmcp import FastMCP

from qse import reliability, spc
from qse.traceability import recall_scope, suspect_batches

server = FastMCP(name="quality-service-center", host="127.0.0.1", port=8000, instructions="Read-only process, warranty and recall facts.")


@server.tool()
def process_capability() -> str:
    """Cpk per period and the first SPC signal."""
    return f"{spc.first_signal()}\n{spc.capability().to_string(index=False)}"


@server.tool()
def warranty_outlook() -> str:
    """Weibull forecast and warranty reserve per population."""
    return reliability.weibull_all().to_string(index=False)


@server.tool()
def recall_summary() -> str:
    """Units and customers affected by the suspect batches."""
    scope = recall_scope(suspect_batches())
    return f"{scope['units']} units, {scope['cost_eur']} EUR, customers: {', '.join(scope['customers']['customer'])}"


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
