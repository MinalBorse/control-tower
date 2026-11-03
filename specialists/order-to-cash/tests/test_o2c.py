"""Order-to-cash: every planted story, both optimisers, the swarm and approvals."""

import asyncio

from o2c import analytics as a
from o2c import charts
from o2c.evaluation import evaluate
from o2c.mcp_server import server
from o2c.workflow import cases, decide, investigate


def test_every_planted_story_passes():
    assert [k for k, v in evaluate().items() if not v] == []


def test_waterfall_adds_up():
    r = a.margins().set_index("order_id").loc["ORD-1077"]
    parts = r["list_revenue"] - r["discount"] - r["material"] - r["picking"] - r["freight"] - r["customs"] - r["penalty"] - r["financing"] + r["fx"]
    assert abs(parts - r["margin"]) <= 3                      # rounding of each step


def test_two_opt_never_longer():
    p = a.picking()
    assert (p["optimised_m"] <= p["current_m"] + 1e-6).all()


def test_bin_packing_exact_small_case():
    assert a.pack_day([20, 20, 13, 13]) == 2 and a.pack_day([34]) == 1   # 20+13 and 20+13 fit in two trucks of 33


def test_traps_closed_and_real_case_waits():
    status = {c: investigate(c)["status"] for c in cases()}
    assert status == {"OC-01": "waiting_approval", "OC-02": "closed", "OC-03": "closed", "OC-04": "closed"}


def test_approval_by_role():
    run = investigate("OC-01")
    assert run["recommended"]["approver"] == "sales manager"
    assert decide(run["thread_id"], "approve", "logistics planner")["waiting"]
    assert decide(run["thread_id"], "approve", "sales manager")["status"] == "approved"


def test_every_chart_builds():
    for make in charts.ALL:
        assert len(make().data) > 0


def test_mcp_read_only():
    assert {t.name for t in asyncio.run(server.list_tools())} == {"loss_orders", "price_leakage", "fx_exposure"}
