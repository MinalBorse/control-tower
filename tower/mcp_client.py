"""
mcp_client.py
=============
The Control Tower as an MCP CLIENT (Sprint 2, MCP). Earlier projects only built MCP
SERVERS; here we use them. Each specialist's read-only MCP server is started as a
subprocess and spoken to over stdio, using langchain-mcp-adapters.

Why bother, when we can also import the specialists in Python? Because MCP is how
tools are shared between DIFFERENT applications. The same four servers could be used
by Claude Desktop or by a tower written in another language, with zero code changes.
"""

import asyncio
import os
import sys

from langchain_mcp_adapters.client import MultiServerMCPClient

from tower import config

SERVERS = {
    "maintenance": ("maintenance-copilot", "copilot"),
    "plan_adherence": ("plan-adherence-copilot", "adherence"),
    "otif": ("otif-copilot", "otif"),
    "sales": ("sales-copilot", "sales"),
    "finance_logistics": ("finance-logistics-copilot", "fincon"),
    "enterprise": ("business-functions-copilot", "enterprise"),
    # Control Tower 4.0: four more specialists
    "cyber": ("cyber-defense-center", "cyber"),
    "scrt": ("supply-chain-tower", "scrt"),
    "qse": ("quality-service-center", "qse"),
    "o2c": ("order-to-cash", "o2c"),
    "procs": ("process-suite", "procs"),
    "csr": ("customer-service-agent", "csr"),
    "treasury": ("treasury-copilot", "treasury"),
    "esg": ("esg-copilot", "esg"),
    "legal": ("legal-copilot", "legal"),
    "tax": ("tax-copilot", "tax"),
    "plm": ("plm-copilot", "plm"),
    "energy": ("energy-copilot", "energy"),
    "strategy": ("strategy-copilot", "strategy"),
}


def connections() -> dict:
    result = {}
    for name, (folder, package) in SERVERS.items():
        root = str(config.SPECIALISTS_DIR / folder)
        result[name] = {"transport": "stdio", "command": sys.executable, "args": ["-m", f"{package}.mcp_server"],
                        "cwd": root, "env": {**os.environ, "MCP_TRANSPORT": "stdio", "PYTHONPATH": root}}
    return result


async def _list_tools() -> dict[str, list[str]]:
    client = MultiServerMCPClient(connections())
    return {name: [t.name for t in await client.get_tools(server_name=name)] for name in SERVERS}


def list_specialist_tools() -> dict[str, list[str]]:
    """Start all four MCP servers and list their tools. Example: {'otif': ['customer_otif', ...], ...}"""
    return asyncio.run(_list_tools())


async def _call(server: str, tool_name: str, arguments: dict) -> str:
    client = MultiServerMCPClient({server: connections()[server]})
    tools = {t.name: t for t in await client.get_tools(server_name=server)}
    result = await tools[tool_name].ainvoke(arguments)
    return str(result)


def call_specialist_tool(server: str, tool_name: str, arguments: dict) -> str:
    """Call one tool on one specialist's MCP server, e.g. ('otif', 'supplier_scorecard', {'supplier': 'Lager AG'})."""
    return asyncio.run(_call(server, tool_name, arguments))
