"""
risk_scores.py
==============
A RISK SCORE per supplier (0 = no risk, 100 = act now), in six dimensions. Code only.

    disruption   a verified hazard or port closure at the supplier (or a verified disruption upstream)
    financial    credit rating and how fast it is falling (tier-1 suppliers are monitored)
    geopolitical sanctions (100) and a base risk per country
    esg          verified human-rights / environment allegations, coal power, missing audits
    concentration single source and the size of the time-to-recover gap
    cyber        placeholder for the Cyber Defense Center (release 2 links the two projects)

OVERALL = 60 % of the worst dimension + 40 % of the average.
WHY not just the average? One very bad dimension (e.g. sanctions) must not be hidden by five good ones.

KRALJIC MATRIX (procurement's classic 2x2): profit impact (how much revenue depends on the supplier)
vs supply risk (the overall score) -> strategic / bottleneck / leverage / routine.
"""

from functools import lru_cache

import pandas as pd

from scrt.data_generator import load
from scrt.network import resilience_table
from scrt.verification import RATING_SCALE, verified_events

COUNTRY_BASE = {"DE": 5, "NL": 5, "BE": 5, "SE": 5, "AT": 5, "IT": 10, "CZ": 10, "PL": 10, "CL": 20, "BR": 25,
                "TW": 30, "CN": 35, "ID": 35, "AE": 40}
DIMENSIONS = ["disruption", "financial", "geopolitical", "esg", "concentration", "cyber"]


def light(score: float) -> str:
    return "red" if score >= 65 else "amber" if score >= 35 else "green"


@lru_cache(maxsize=1)
def _scores_cached() -> tuple:
    suppliers = load("suppliers")
    events = verified_events()
    credit = load("credit")
    sanctions = set(load("sanctions")["name"])
    resilience = resilience_table().set_index("supplier_id")
    emissions = load("emissions").set_index("supplier_id")
    rows = []
    for s in suppliers.itertuples():
        mine = events[events["supplier_id"] == s.supplier_id]
        disruption = 90 if (mine["topic"] == "weather").any() else 0
        history = credit[credit["supplier_id"] == s.supplier_id].sort_values("month")
        if len(history):
            now = RATING_SCALE.index(history["rating"].iloc[-1])
            fall = now - RATING_SCALE.index(history["rating"].iloc[0])
            financial = min(100, now * 12 + fall * 8)
        else:
            financial = 15                                         # deeper tiers: unknown, small base risk
        geopolitical = 100 if s.name in sanctions else COUNTRY_BASE.get(s.country, 20)
        esg = 90 if (mine["topic"] == "esg").any() else 0
        coal = emissions.loc[s.supplier_id, "energy_source"] == "coal"
        # A RECENT switch to coal is a change for the worse (our Scope 3 jumps): more risk than an old coal supply.
        recent_switch = coal and emissions.loc[s.supplier_id, "source_changed"] != ""
        esg = max(esg, 50 if recent_switch else 30 if coal else 5)
        gap = resilience.loc[s.supplier_id, "gap_days"]
        concentration = min(100, (40 if s.single_source else 10) + gap * 2)
        values = {"disruption": disruption, "financial": financial, "geopolitical": geopolitical, "esg": esg,
                  "concentration": concentration, "cyber": 10}
        overall = round(0.6 * max(values.values()) + 0.4 * sum(values.values()) / len(values), 1)
        revenue = resilience.loc[s.supplier_id, "revenue_at_risk_eur"]
        rows.append({"supplier_id": s.supplier_id, "name": s.name, "tier": s.tier, "country": s.country, **values,
                     "overall": overall, "light": light(overall), "revenue_at_risk_eur": revenue,
                     "main_driver": max(values, key=values.get)})
    table = pd.DataFrame(rows)
    impact = table["revenue_at_risk_eur"] / max(table["revenue_at_risk_eur"].max(), 1) * 100
    table["profit_impact"] = impact.round(1)
    table["kraljic"] = [("strategic" if i >= 40 else "bottleneck") if r >= 50 else ("leverage" if i >= 40 else "routine")
                        for i, r in zip(table["profit_impact"], table["overall"])]
    return (table.sort_values("overall", ascending=False).reset_index(drop=True),)


def supplier_scores() -> pd.DataFrame:
    return _scores_cached()[0].copy()


def network_health() -> float:
    """One number for the whole network: 100 minus the spend-weighted... kept simple: 100 - average risk."""
    return round(100 - float(supplier_scores()["overall"].mean()), 1)
