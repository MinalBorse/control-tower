"""
network.py
==========
THE SUPPLY NETWORK as a graph, and RESILIENCE: what happens to Werk Nord if a supplier stops?

Graph edges point DOWNSTREAM:  tier 3 -> tier 2 -> tier 1 -> component -> product
(e.g. Bangka Tin Works -> Formosa Microparts -> Kontakt GmbH -> C-12 -> P-A, P-B)

TIME TO SURVIVE (TTS) vs TIME TO RECOVER (TTR), the core resilience metric:
    TTS  = days Werk Nord can keep producing:  our stock of the component
           (+ a 5-day buffer at the tier-1 supplier if the problem is deeper in the chain);
           if other suppliers share the component, the stock lasts longer (divided by the lost share)
    TTR  = the supplier's recovery time (+ port delay if its port is closed)
    GAP  = TTR - TTS  ->  production days lost  ->  revenue at risk
"""

from functools import lru_cache

import networkx as nx
import numpy as np
import pandas as pd

from scrt.data_generator import load

TIER1_BUFFER_DAYS = 5          # assumption: a tier-1 supplier holds about 5 days of its own inputs


@lru_cache(maxsize=1)
def graph() -> nx.DiGraph:
    g = nx.DiGraph()
    suppliers = load("suppliers")
    for s in suppliers.itertuples():
        g.add_node(s.supplier_id, kind="supplier", name=s.name, tier=s.tier, country=s.country)
    for s in suppliers.itertuples():
        if s.sells_to == "WERK-NORD":
            g.add_edge(s.supplier_id, s.supplies, share=s.share_pct)        # tier 1 -> component
        else:
            g.add_edge(s.supplier_id, s.sells_to, share=s.share_pct)        # deeper tier -> its customer
    for c in load("components").itertuples():
        g.add_node(c.component, kind="component", name=c.description)
        for product in c.used_in.split("|"):
            g.add_node(product, kind="product", name=product)
            g.add_edge(c.component, product)
    return g


def components_of(supplier_id: str) -> list[str]:
    """Which of OUR components depend on this supplier (anywhere in the chain)?"""
    g = graph()
    return sorted(n for n in nx.descendants(g, supplier_id) if g.nodes[n]["kind"] == "component")


def products_of(supplier_id: str) -> list[str]:
    g = graph()
    return sorted(n for n in nx.descendants(g, supplier_id) if g.nodes[n]["kind"] == "product")


def path_to_products(supplier_id: str) -> list[str]:
    """The chain from a supplier to the first product, as names (for explanations)."""
    g = graph()
    products = products_of(supplier_id)
    if not products:
        return []
    return [g.nodes[n]["name"] for n in nx.shortest_path(g, supplier_id, products[0])]


def _tier1_of(supplier_id: str) -> pd.Series:
    """Walk downstream until we reach the tier-1 supplier."""
    suppliers = load("suppliers").set_index("supplier_id")
    current = supplier_id
    while suppliers.loc[current, "tier"] > 1:
        current = suppliers.loc[current, "sells_to"]
    return suppliers.loc[current]


def resilience(supplier_id: str, extra_delay_days: int = 0) -> dict:
    """TTS, TTR, gap and revenue at risk if this supplier stopped today."""
    suppliers = load("suppliers").set_index("supplier_id")
    me = suppliers.loc[supplier_id]
    tier1 = _tier1_of(supplier_id)
    component = tier1["supplies"]
    comp = load("components").set_index("component").loc[component]
    lost_share = tier1["share_pct"] / 100                                   # how much of the component disappears
    deeper = me["tier"] > 1
    # A deeper supplier only stops the tier-1 supplier if it is that supplier's only source.
    if deeper and me["share_pct"] < 100:
        lost_share *= me["share_pct"] / 100
    tts = (comp["stock_days"] + (TIER1_BUFFER_DAYS if deeper else 0)) / max(lost_share, 0.01)
    ttr = int(me["recovery_days"]) + extra_delay_days
    gap = max(0.0, ttr - tts)
    weekly = load("products").set_index("product")["weekly_revenue_eur"]
    revenue_per_day = sum(weekly[p] for p in comp["used_in"].split("|")) / 7
    # float() / int(): plain Python numbers, because LangGraph's checkpointer cannot store numpy types
    return {"supplier_id": supplier_id, "name": str(me["name"]), "tier": int(me["tier"]), "component": str(component),
            "tts_days": round(float(tts), 1), "ttr_days": int(ttr), "gap_days": round(float(gap), 1),
            "revenue_at_risk_eur": int(round(float(gap * revenue_per_day * min(1.0, lost_share)))),
            "products": comp["used_in"].split("|")}


def resilience_table() -> pd.DataFrame:
    """TTS vs TTR for every supplier (port delays included where the port is closed)."""
    suppliers = load("suppliers")
    ports = load("ports").set_index("port")["delay_days"]
    rows = [resilience(s.supplier_id, int(ports.get(s.city, 0)) if ports.get(s.city, 0) >= 3 else 0) for s in suppliers.itertuples()]
    return pd.DataFrame(rows).sort_values("gap_days", ascending=False)


def concentration() -> pd.DataFrame:
    """HHI per component (sum of squared supplier shares): 10,000 = one single supplier."""
    suppliers = load("suppliers")
    tier1 = suppliers[suppliers["tier"] == 1]
    rows = []
    for component, part in tier1.groupby("supplies"):
        rows.append({"component": component, "suppliers": len(part), "hhi": int((part["share_pct"] ** 2).sum()),
                     "countries": part["country"].nunique()})
    return pd.DataFrame(rows).sort_values("hhi", ascending=False)


def simulate_disruptions(probabilities: dict[str, float], years: int = 5000, seed: int = 3) -> pd.DataFrame:
    """
    MONTE CARLO: each year, each supplier fails with its probability; a failure costs its revenue at risk
    (scaled by a random severity between 50 % and 150 %). Result: one row per simulated year.
    """
    rng = np.random.default_rng(seed)
    table = resilience_table().set_index("supplier_id")
    losses = np.zeros(years)
    for sid, p in probabilities.items():
        fails = rng.random(years) < p
        losses += fails * table.loc[sid, "revenue_at_risk_eur"] * rng.uniform(0.5, 1.5, years)
    return pd.DataFrame({"year": range(years), "loss_eur": losses})
