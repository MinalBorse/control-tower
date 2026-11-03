"""
spc.py
======
STATISTICAL PROCESS CONTROL: is the process stable, and is it capable? (code only)

1. X-BAR / R CHART. Every subgroup = 5 parts measured together. We plot the subgroup mean (X-bar)
   and range (R). The control limits come from a STABLE reference period (Phase I, first 30 days):
       centre = mean of the X-bars,  UCL / LCL = centre +/- A2 x mean range   (A2 = 0.577 for n = 5)
   Control limits describe what the PROCESS does; tolerance limits describe what the CUSTOMER needs.
   They are different things, and mixing them up is a classic mistake.

2. RUN RULES (Western Electric / Nelson style). They catch a process that is drifting BEFORE parts
   are out of tolerance:
       R1  one point beyond 3 sigma               (a big, sudden change - or one bad measurement)
       R2  7 points in a row on the same side      (the mean has shifted)
       R3  6 points in a row steadily rising/falling (a trend, e.g. tool wear)
       R5  2 of 3 points beyond 2 sigma, same side (an early shift)

3. CAPABILITY.  Cpk = min(USL - mean, mean - LSL) / (3 x sigma).  Below 1.33 the process cannot
   reliably stay inside the tolerance.

4. GAUGE R&R: how much of the variation we see comes from the MEASURING device itself?
       repeatability    = the same operator measuring the same part again (the gauge)
       reproducibility  = different operators (the people)
       %GRR             = measurement spread / total spread x 100
   Above 30 % the gauge is not good enough: a "process problem" may just be a bad gauge.
"""

import numpy as np
import pandas as pd

from qse import config
from qse.data_generator import load

A2, D3, D4 = 0.577, 0.0, 2.114          # control-chart constants for subgroups of 5
PHASE_ONE_DAYS = 30                       # the stable reference period


def subgroups() -> pd.DataFrame:
    m = load("measurements")
    g = m.groupby("subgroup").agg(day=("day", "first"), date=("date", "first"), xbar=("bore_mm", "mean"),
                                  r=("bore_mm", lambda v: v.max() - v.min())).reset_index()
    return g


def limits() -> dict:
    """Control limits from Phase I. sigma of the X-bar = (UCL - centre) / 3."""
    g = subgroups()
    ref = g[g["day"] < PHASE_ONE_DAYS]
    centre, rbar = ref["xbar"].mean(), ref["r"].mean()
    ucl, lcl = centre + A2 * rbar, centre - A2 * rbar
    return {"centre": float(centre), "ucl": float(ucl), "lcl": float(lcl), "sigma": float((ucl - centre) / 3),
            "rbar": float(rbar), "r_ucl": float(D4 * rbar), "r_lcl": float(D3 * rbar)}


def run_rules() -> pd.DataFrame:
    """Every subgroup with the rules it violates (empty string = in control)."""
    g, lim = subgroups(), limits()
    z = ((g["xbar"] - lim["centre"]) / lim["sigma"]).to_numpy()
    flags = [[] for _ in range(len(g))]
    for i in range(len(z)):
        if abs(z[i]) > 3:
            flags[i].append("R1")
        if i >= 6 and (np.all(z[i - 6:i + 1] > 0) or np.all(z[i - 6:i + 1] < 0)):
            flags[i].append("R2")
        if i >= 5:
            steps = np.diff(z[i - 5:i + 1])
            if np.all(steps > 0) or np.all(steps < 0):
                flags[i].append("R3")
        if i >= 2:
            window = z[i - 2:i + 1]
            if (window > 2).sum() >= 2 or (window < -2).sum() >= 2:
                flags[i].append("R5")
    g["z"] = z.round(2)
    g["rules"] = [",".join(f) for f in flags]
    g["out_of_tolerance"] = (g["xbar"] > config.USL_MM) | (g["xbar"] < config.LSL_MM)
    return g


def first_signal() -> dict:
    """When did a TREND rule (R2/R3/R5) first fire, and when was the first part out of tolerance?"""
    g = run_rules()
    trend = g[g["rules"].str.contains("R2|R3|R5") & (g["day"] >= PHASE_ONE_DAYS)]
    parts = load("measurements")
    out = parts[(parts["bore_mm"] > config.USL_MM) | (parts["bore_mm"] < config.LSL_MM)]
    out = out[out["day"] >= PHASE_ONE_DAYS]
    first_trend = int(trend["day"].min()) if len(trend) else None
    first_out = int(out["day"].min()) if len(out) else None
    return {"first_trend_day": first_trend, "first_out_of_tolerance_day": first_out,
            "days_of_warning": (first_out - first_trend) if first_trend is not None and first_out is not None else None}


def outliers() -> pd.DataFrame:
    """Single R1 points WITHOUT a trend around them: special causes, not drift (trap O1)."""
    g = run_rules()
    single = g[g["rules"].str.contains("R1")]
    rows = []
    for row in single.itertuples():
        around = g[(g["subgroup"] >= row.subgroup - 3) & (g["subgroup"] <= row.subgroup + 3) & (g["subgroup"] != row.subgroup)]
        if not around["rules"].str.contains("R2|R3|R5").any():
            rows.append({"day": row.day, "subgroup": row.subgroup, "z": row.z, "verdict": "single special cause (check the part / measurement)"})
    return pd.DataFrame(rows)


def capability(window_days: int = 10) -> pd.DataFrame:
    """Cpk per window of days (individual parts, overall standard deviation)."""
    m = load("measurements")
    rows = []
    for start in range(0, m["day"].max() + 1, window_days):
        part = m[(m["day"] >= start) & (m["day"] < start + window_days)]["bore_mm"]
        mean, sd = part.mean(), part.std()
        cp = (config.USL_MM - config.LSL_MM) / (6 * sd)
        cpk = min(config.USL_MM - mean, mean - config.LSL_MM) / (3 * sd)
        rows.append({"days": f"{start}-{start + window_days - 1}", "mean": round(float(mean), 4), "sd": round(float(sd), 4),
                     "cp": round(float(cp), 2), "cpk": round(float(cpk), 2), "capable": bool(cpk >= config.CPK_MIN)})
    return pd.DataFrame(rows)


def gauge_rr() -> pd.DataFrame:
    """%GRR per gauge from the variance components (a simplified crossed study)."""
    data = load("gauge_study")
    rows = []
    for gauge, g in data.groupby("gauge"):
        repeat_var = g.groupby(["part", "operator"])["value"].var().mean()          # spread when nothing changes
        trials = g["trial"].nunique()
        op_means = g.groupby("operator")["value"].mean()
        reprod_var = max(0.0, op_means.var() - repeat_var / (g["part"].nunique() * trials))
        part_var = max(0.0, g.groupby("part")["value"].mean().var() - repeat_var / (g["operator"].nunique() * trials))
        grr_sd, total_sd = np.sqrt(repeat_var + reprod_var), np.sqrt(repeat_var + reprod_var + part_var)
        pct = 100 * grr_sd / total_sd
        verdict = "acceptable" if pct < config.GRR_OK_PCT else "marginal" if pct < config.GRR_BAD_PCT else "measurement system NOT acceptable"
        rows.append({"gauge": gauge, "repeatability_pct": round(float(100 * np.sqrt(repeat_var) / total_sd), 1),
                     "reproducibility_pct": round(float(100 * np.sqrt(reprod_var) / total_sd), 1), "grr_pct": round(float(pct), 1),
                     "verdict": verdict})
    return pd.DataFrame(rows)
