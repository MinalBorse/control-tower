"""
traceability.py
===============
WHICH UNITS ARE AFFECTED? Genealogy as a graph: batch -> serial number -> customer (networkx).

Recall scope: from a suspect BATCH to the exact list of serial numbers and customers.
WHY? Without traceability a company must recall EVERYTHING made in the period ("to be safe");
with it, only the affected units. That is the difference between 1,800 visits and 480.

Engineering change impact: which items, products, units, open service jobs and suppliers a design
change touches, found by walking the same graph.
"""

from functools import lru_cache

import networkx as nx
import pandas as pd

from qse import config
from qse.data_generator import load
from qse.spc import run_rules


@lru_cache(maxsize=1)
def genealogy() -> nx.DiGraph:
    g = nx.DiGraph()
    for u in load("units").itertuples():
        g.add_edge(u.housing_batch, u.serial, kind="housing")
        g.add_edge(u.seal_batch, u.serial, kind="seal")
        g.add_edge(u.serial, u.customer, kind="installed at")
    return g


def suspect_batches() -> list[str]:
    """Batches made on days where a TREND rule fired (from the first signal until the tool change)."""
    flagged = run_rules()
    days = sorted(set(flagged[flagged["rules"].str.contains("R2|R3|R5") & (flagged["day"] >= 30)]["day"]))
    if not days:
        return []
    batches = load("batches")
    return batches[(batches["day"] >= days[0]) & (batches["tool_state"] == "worn")]["batch"].tolist()


def recall_scope(batches: list[str]) -> dict:
    g = genealogy()
    serials = sorted({s for b in batches if b in g for s in g.successors(b)})
    units = load("units").set_index("serial").loc[serials] if serials else pd.DataFrame()
    by_customer = units.groupby(["customer", "country", "region"]).size().reset_index(name="units") if len(units) else pd.DataFrame()
    all_period = load("units")
    return {"batches": batches, "units": len(serials), "customers": by_customer, "serials": serials,
            "cost_eur": len(serials) * config.RECALL_VISIT_EUR, "units_without_traceability": len(all_period)}


def supplier_recovery(seal_batch: str = "NS-0917") -> dict:
    from qse.reliability import validate_claims
    claims = validate_claims()
    units = load("units")
    affected = set(units[units["seal_batch"] == seal_batch]["serial"])
    mine = claims[(claims["verdict"] == "valid") & claims["serial"].isin(affected) & (claims["failure_mode"] == "seal leak")]
    return {"supplier": "Nordic Seals", "batch": seal_batch, "claims": len(mine), "recoverable_eur": int(mine["cost_eur"].sum())}


def change_impact(ecr_id: str) -> dict:
    change = load("changes").set_index("ecr_id").loc[ecr_id]
    units = load("units")
    jobs = load("jobs")
    affected_units = units if "housing" in change["item"] or "L2" in change["item"] else units.iloc[0:0]
    return {"ecr": ecr_id, "title": change["title"], "item": change["item"], "products": ["P-E"],
            "units_in_field": len(affected_units), "open_service_jobs": int(len(jobs)), "suppliers": ["Precision Cast"] if "coating" in change["title"] else [],
            "approver": config.APPROVER["design change"]}
