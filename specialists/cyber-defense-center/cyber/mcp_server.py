"""
mcp_server.py
=============
Read-only SOC tools as an MCP server (Sprint 2), so other applications (Claude Desktop, the
Werk Nord Control Tower, another SOC tool) can ask about incidents. There are NO write tools:
containment must go through the approval graph, never through another app.
Run: python -m cyber.mcp_server  (HTTP)  or MCP_TRANSPORT=stdio for a client that starts it.
"""

import os

from mcp.server.fastmcp import FastMCP

from cyber.attack_graph import blast_radius
from cyber.correlation import incident_alerts, incidents
from cyber.governance import area_health

server = FastMCP(name="cyber-defense-center", host="127.0.0.1", port=8000,
                 instructions="Read-only: incidents, their alerts, blast radius, security health.")


@server.tool()
def list_incidents() -> str:
    """All incidents with status and severity."""
    return "\n".join(f"{i['incident_id']} [{i['status']}, {i['severity']}] {i['title']}" for i in incidents())


@server.tool()
def incident_timeline(incident_id: str) -> str:
    """The alerts of one incident in attack order."""
    return incident_alerts(incident_id).astype(str)[["step", "time", "rule", "technique_id", "title"]].to_string(index=False)


@server.tool()
def attack_reach(account_or_device: str) -> str:
    """Critical assets reachable from an account or device."""
    return str(blast_radius(account_or_device)["critical"])


@server.tool()
def health() -> str:
    """Security health per area."""
    return area_health().to_string(index=False)


if __name__ == "__main__":
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
