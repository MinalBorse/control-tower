"""
analytics.py
============
ENGINEERING AND PRODUCT LIFECYCLE: design changes (engineering change requests, ECRs), product versions and the
bill of materials. Code only.

CHECKS
    stuck changes       an ECR waiting longer than CHANGE_SLA_DAYS in one stage
    impact              which products, open orders and stock a change touches (from the bill of materials)
    revision mismatch   production still builds an OLD revision after a new one was released
    cost of the change  scrap or rework of old-revision stock

PLANTED STORIES
    E1 ECR-302 (tool-change interval for the L2 insert, from the Quality Center's 8D) waits 21 days for approval,
       while the drift keeps producing scrap
    E2 P-E housing revision C is released, but production still builds revision B: 300 old housings in stock
    E3 ECR-301 (harder bore coating) touches 2 products and 3 open orders
TRAP
    T1 ECR-298 was closed properly in September: no action
"""

import pandas as pd

from plm import config

CHANGE_SLA_DAYS = 10
CHANGES = pd.DataFrame([
    ("ECR-298", "New label layout", "P-A", "closed", "2026-09-02", "2026-09-10"),
    ("ECR-301", "Harder coating for the P-E housing bore", "HOUSING-PE", "in review", "2026-10-27", ""),
    ("ECR-302", "Tool-change interval 600 parts for L2 inserts", "L2 process", "waiting for approval", "2026-10-13", ""),
], columns=["ecr", "title", "item", "stage", "stage_since", "closed_on"])
BOM = pd.DataFrame([("P-E", "HOUSING-PE"), ("P-G", "HOUSING-PE"), ("P-E", "SEAL-KIT"), ("P-A", "W-4")], columns=["product", "item"])
OPEN_ORDERS = pd.DataFrame([("SO-7104", "P-E"), ("SO-7111", "P-G"), ("SO-7120", "P-E")], columns=["order", "product"])
REVISIONS = pd.DataFrame([("HOUSING-PE", "C", "2026-10-20", "B", 300, 180.0)],
                         columns=["item", "released", "released_on", "in_production", "old_stock", "unit_cost_eur"])


def changes() -> pd.DataFrame:
    today = pd.Timestamp(config.TODAY)
    c = CHANGES.copy()
    c["days_in_stage"] = [0 if r.stage == "closed" else (today - pd.Timestamp(r.stage_since)).days for r in c.itertuples()]
    c["stuck"] = c["days_in_stage"] > CHANGE_SLA_DAYS
    return c


def impact(ecr: str) -> dict:
    item = CHANGES.set_index("ecr").loc[ecr, "item"]
    products = sorted(BOM[BOM["item"] == item]["product"].unique())
    orders = OPEN_ORDERS[OPEN_ORDERS["product"].isin(products)]["order"].tolist()
    return {"ecr": ecr, "item": item, "products": products, "open_orders": orders}


def revision_mismatches() -> pd.DataFrame:
    r = REVISIONS.copy()
    r["mismatch"] = r["released"] != r["in_production"]
    r["old_stock_value_eur"] = r["old_stock"] * r["unit_cost_eur"]
    return r


def evaluate() -> dict:
    c = changes().set_index("ecr")
    r = revision_mismatches().set_index("item")
    i = impact("ECR-301")
    return {"E1 ECR-302 stuck 21 days": bool(c.loc["ECR-302", "stuck"]) and c.loc["ECR-302", "days_in_stage"] == 21,
            "E2 housing built in an old revision": bool(r.loc["HOUSING-PE", "mismatch"]) and r.loc["HOUSING-PE", "old_stock_value_eur"] == 54_000,
            "E3 ECR-301 touches 2 products and 3 orders": i["products"] == ["P-E", "P-G"] and len(i["open_orders"]) == 3,
            "T1 closed ECR-298 is not stuck": not bool(c.loc["ECR-298", "stuck"])}
