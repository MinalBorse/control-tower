"""Charts, brief and the MCP client."""

from tower import charts
from tower.mcp_client import call_specialist_tool, list_specialist_tools
from tower.report import build_brief
from tower.warnings import all_warnings


def test_every_chart_builds():
    for make in charts.ALL:
        assert len(make().data) > 0
    assert len(charts.warnings_by_area(all_warnings()).data) > 0


def test_brief_has_all_sections():
    brief = build_brief()
    for section in ["## Company health", "## Early warnings", "## Finance and controlling", "## Verified cause chains",
                    "## Separate issues", "## Approved actions"]:
        assert section in brief


def test_mcp_client_reaches_all_nineteen_servers():
    tools = list_specialist_tools()
    assert set(tools) == {"maintenance", "plan_adherence", "otif", "sales", "finance_logistics", "enterprise", "cyber", "scrt", "qse", "o2c", "procs",
                          "csr", "treasury", "esg", "legal", "tax", "plm", "energy", "strategy"}
    assert "invoices_blocked" in tools["procs"]
    assert "loss_orders" in tools["o2c"] and "recall_summary" in tools["qse"]
    assert "department_kpis" in tools["enterprise"]
    assert "pallet_accounts" in tools["finance_logistics"]
    assert "Lager AG" in call_specialist_tool("otif", "supplier_scorecard", {"supplier": "lager"})
