"""
service.py
==========
AFTER-SALES SERVICE (code only).

1. TECHNICIAN SCHEDULING as an exact optimisation (scipy MILP):
       x[j, t] = 1 if technician t does job j
       each job at most once; a technician only gets jobs that match a skill; hours <= weekly capacity
       minimise  travel cost  +  a big penalty for every job left unassigned (= an SLA breach)
   WHY a solver? It finds the best plan across ALL technicians at once, incl. lending a technician
   from a quieter region, which a region-by-region plan misses.
2. SPARE-PARTS FORECAST for INTERMITTENT demand (many months with zero):
   CROSTON smooths the demand SIZE and the INTERVAL between demands; forecast = size / interval.
   Its weakness: it only updates WHEN demand happens, so it ignores a long run of zero months at the
   end (a part becoming obsolete). Our first version forecast 1.54 display units a month after 10 zero
   months! TSB (Teunter-Syntetos-Babai) fixes it: it updates the PROBABILITY of demand EVERY month,
   so zero months pull the forecast down.  forecast = probability x size.
"""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from qse import config
from qse.data_generator import load

BASES = {"North": (53.55, 9.99), "South": (48.14, 11.58), "West": (51.23, 6.78)}   # technicians start from their region
UNASSIGNED_PENALTY = 5_000


def _km(a, b):
    lat1, lon1, lat2, lon2 = map(np.radians, (*a, *b))
    h = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return float(6371 * 2 * np.arcsin(np.sqrt(h)))


def schedule(lend_across_regions: bool = True) -> dict:
    techs, jobs = load("technicians"), load("jobs")
    pairs, cost = [], []
    for j in jobs.itertuples():
        for t in techs.itertuples():
            if j.skill in t.skills.split("|") and (lend_across_regions or j.region == t.region):
                travel_h = 2 * _km(BASES[t.region], (j.lat, j.lon)) / 80          # there and back at 80 km/h
                pairs.append((j.job_id, t.tech_id, j.hours + travel_h, travel_h))
                cost.append(travel_h * config.TECHNICIAN_HOUR_EUR)
    n = len(pairs)
    job_ids, tech_ids = list(jobs["job_id"]), list(techs["tech_id"])
    a_jobs = np.array([[1.0 if p[0] == j else 0.0 for p in pairs] for j in job_ids])             # each job at most once
    a_hours = np.array([[p[2] if p[1] == t else 0.0 for p in pairs] for t in tech_ids])          # capacity per technician
    # maximise assignments (via a negative penalty) while minimising travel cost
    c = np.array(cost) - UNASSIGNED_PENALTY
    res = milp(c=c, constraints=[LinearConstraint(a_jobs, 0, 1), LinearConstraint(a_hours, 0, techs["hours"].to_numpy(dtype=float))],
               integrality=np.ones(n), bounds=Bounds(0, 1))
    chosen = [pairs[i] for i in range(n) if res.x[i] > 0.5]
    plan = pd.DataFrame(chosen, columns=["job_id", "tech_id", "hours_incl_travel", "travel_h"]).merge(jobs, on="job_id")
    plan = plan.merge(techs[["tech_id", "name", "region"]].rename(columns={"region": "tech_region"}), on="tech_id")
    unassigned = jobs[~jobs["job_id"].isin(plan["job_id"])]
    load_per_tech = plan.groupby("tech_id")["hours_incl_travel"].sum().reindex(tech_ids, fill_value=0)
    return {"plan": plan, "unassigned": unassigned, "sla_breaches": len(unassigned),
            "travel_cost_eur": int(plan["travel_h"].sum() * config.TECHNICIAN_HOUR_EUR),
            "utilisation_pct": (load_per_tech / techs.set_index("tech_id")["hours"] * 100).round(0).to_dict()}


def croston(demand: list[int], alpha: float = 0.3) -> float:
    """Croston's forecast per month for intermittent demand."""
    size = interval = None
    gap = 1
    for d in demand:
        if d > 0:
            size = d if size is None else alpha * d + (1 - alpha) * size
            interval = gap if interval is None else alpha * gap + (1 - alpha) * interval
            gap = 1
        else:
            gap += 1
    return round(size / interval, 2) if size and interval else 0.0


def tsb(demand: list[int], alpha: float = 0.3, beta: float = 0.2) -> float:
    """TSB forecast per month: smoothed probability of demand x smoothed demand size."""
    first = next((d for d in demand if d > 0), 0)
    if not first:
        return 0.0
    probability, size = 1 / max(1, demand.index(first) + 1), float(first)
    for d in demand[demand.index(first) + 1:]:
        probability += beta * ((1 if d > 0 else 0) - probability)       # updated EVERY month
        if d > 0:
            size += alpha * (d - size)                                   # updated only when there is demand
    return round(probability * size, 2)


def spare_forecast() -> pd.DataFrame:
    data = load("spare_demand")
    rows = []
    for part, g in data.groupby("part"):
        d = g.sort_values("month")["demand"].tolist()
        rows.append({"part": part, "zero_months": sum(x == 0 for x in d), "average": round(float(np.mean(d)), 2),
                     "croston": croston(d), "tsb": tsb(d), "recent_3m": round(float(np.mean(d[-3:])), 2)})
    return pd.DataFrame(rows)
