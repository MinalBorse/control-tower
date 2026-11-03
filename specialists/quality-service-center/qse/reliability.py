"""
reliability.py
==============
WARRANTY AND RELIABILITY (code only).

1. CLAIM VALIDATION before anything is counted: out of warranty, misuse, duplicate -> not valid.
2. WEIBULL ANALYSIS, the standard method of reliability engineering:
       F(t) = 1 - exp(-(t / eta) ^ beta)      the share of units failed after t days in service
       beta  = shape: < 1 early failures, ~1 random, > 1 WEAR-OUT (failures speed up with age)
       eta   = scale: the age at which 63.2 % have failed
   We fit it with MEDIAN RANK REGRESSION: sort the failure ages, give each the estimated share failed
   (Benard: (i - 0.3) / (N + 0.4), N = all units of that population incl. survivors), and fit a straight
   line on the Weibull scale:  ln(-ln(1 - F)) = beta * ln(t) - beta * ln(eta)
3. FORECAST: expected failures within the warranty = N x F(365) - failures already seen.
4. COST OF POOR QUALITY: prevention + appraisal + internal failure + external failure.
"""

import numpy as np
import pandas as pd

from qse import config
from qse.data_generator import WEAR_END_DAY, WEAR_START_DAY, load


def validate_claims() -> pd.DataFrame:
    claims = load("claims").copy()
    serials = set(load("units")["serial"])
    seen, verdicts = set(), []
    for c in claims.itertuples():
        key = (c.serial, c.date, c.failure_mode)
        if c.serial not in serials or c.days_in_service > config.WARRANTY_DAYS:
            verdicts.append("invalid: outside warranty or unknown unit")
        elif any(w in c.text.lower() for w in ["dropped", "wrong oil", "overloaded"]):
            verdicts.append("invalid: misuse")
        elif key in seen:
            verdicts.append("invalid: duplicate")
        else:
            verdicts.append("valid")
        seen.add(key)
    claims["verdict"] = verdicts
    return claims


def populations() -> dict[str, pd.DataFrame]:
    """Units split by their story: housings from the worn-tool batches, the bad seal batch, the rest."""
    units = load("units")
    day = units["housing_batch"].str[-3:].astype(int)
    worn = units[(day >= WEAR_START_DAY) & (day <= WEAR_END_DAY)]
    seal = units[(units["seal_batch"] == "NS-0917") & ~units.index.isin(worn.index)]
    rest = units[~units.index.isin(worn.index) & ~units.index.isin(seal.index)]
    return {"worn-tool housings": worn, "seal batch NS-0917": seal, "other units": rest}


MIN_FAILURES_FOR_FIT = 10


def weibull_fit(population: str) -> dict:
    units = populations()[population]
    claims = validate_claims()
    fails = claims[(claims["verdict"] == "valid") & claims["serial"].isin(units["serial"])]["days_in_service"].sort_values().to_numpy()
    n_total = len(units)
    if len(fails) < MIN_FAILURES_FOR_FIT:
        # A fit on a handful of failures is unreliable (the first version predicted 301 failures from 6!).
        return {"population": population, "units": n_total, "failures": int(len(fails)), "beta": None, "eta": None,
                "failed_by_warranty_end_pct": None, "more_failures_expected": 0, "reserve_eur": 0,
                "note": f"too few failures for a reliable fit (need {MIN_FAILURES_FOR_FIT})", "ages": [], "median_ranks": []}
    ranks = np.arange(1, len(fails) + 1)
    f = (ranks - 0.3) / (n_total + 0.4)                                  # Benard's median rank
    x, y = np.log(fails), np.log(-np.log(1 - f))
    beta, intercept = np.polyfit(x, y, 1)
    eta = float(np.exp(-intercept / beta))
    within = 1 - np.exp(-(config.WARRANTY_DAYS / eta) ** beta)
    expected = n_total * within
    return {"population": population, "units": n_total, "failures": int(len(fails)), "beta": round(float(beta), 2),
            "eta": round(eta), "failed_by_warranty_end_pct": round(float(within * 100), 1),
            "more_failures_expected": int(max(0, round(expected - len(fails)))),
            "reserve_eur": int(max(0, round(expected - len(fails))) * config.CLAIM_COST_EUR), "note": "",
            "ages": fails.tolist(), "median_ranks": f.round(4).tolist()}


def weibull_all() -> pd.DataFrame:
    return pd.DataFrame([{k: v for k, v in weibull_fit(p).items() if k not in ("ages", "median_ranks")} for p in populations()])


def copq() -> pd.DataFrame:
    table = load("copq").copy()
    table["total"] = table[["prevention", "appraisal", "internal_failure", "external_failure"]].sum(axis=1)
    table["external_share_pct"] = (table["external_failure"] / table["total"] * 100).round(1)
    return table
