"""
mcp_server.py
=============
Our tools as an MCP server. Course link: Sprint 2 Part 4 (Model Context Protocol).

Why? "Write once, use everywhere": any MCP client (Claude Desktop, Cursor,
another LangChain app) can now use our maintenance tools without custom code.

SECURITY (course: "confused deputy" problem):
We only expose READ-ONLY tools. Nothing here can change data, approve work
orders or write memories. An outside AI app should never be able to change
our maintenance records just because an LLM asked for it.

Run it (Streamable HTTP, the course's recommended transport):
    python -m copilot.mcp_server
Then connect any MCP client to:  http://127.0.0.1:8000/mcp
"""

from mcp.server.fastmcp import FastMCP

from copilot import memory
from copilot.analysis import analyze_machine, list_machines
from copilot.knowledge_base import format_hits_for_llm, get_knowledge_base
from copilot.tools import get_sensors, normalize_machine_id

server = FastMCP(
    name="maintenance-copilot",
    instructions="Read-only tools for machine condition, service manuals and repair history.",
    host="127.0.0.1",   # only reachable from this computer
    port=8000,
)


@server.tool()
def machine_status(machine_id: str, day: int = 30) -> str:
    """Sensor analysis of one machine (severity, unusual sensors, z-scores) on a replay day 8-30."""
    fixed_id = normalize_machine_id(machine_id)
    if fixed_id is None:
        return f"Unknown machine. Valid ids: {', '.join(list_machines(get_sensors()))}"
    day = max(8, min(30, int(day)))                      # input validation
    finding = analyze_machine(get_sensors(), fixed_id, up_to_day=day)
    return finding.model_dump_json(indent=2)


@server.tool()
def search_manuals(query: str) -> str:
    """Hybrid search in the service manuals and safety rules. Returns sections with source ids."""
    return format_hits_for_llm(get_knowledge_base().search(query[:300]))


@server.tool()
def repair_history(machine_id: str) -> str:
    """Past repairs of one machine."""
    fixed_id = normalize_machine_id(machine_id)
    if fixed_id is None:
        return "Unknown machine."
    rows = memory.get_repair_history(fixed_id)
    return "\n".join(f"{r['repair_date']}: {r['fault']}, {r['action']}" for r in rows) or "No repairs recorded."


if __name__ == "__main__":
    import os
    # stdio when started by the Control Tower (MCP client), HTTP otherwise
    server.run(transport=os.getenv("MCP_TRANSPORT", "streamable-http"))
