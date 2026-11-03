"""
risk.py
=======
CYBER RISK IN EUROS (in the style of FAIR, the risk-quantification method risk teams use).

    expected yearly loss = how often an event happens x how much it costs when it does

Neither number is certain, so we SIMULATE many possible years (Monte Carlo):
    - how many events happen in a year:  Poisson distribution with the yearly frequency
    - how much each event costs:          PERT distribution between a minimum, most likely and maximum
Out come: the average yearly loss, the 90th percentile, and the LOSS EXCEEDANCE CURVE
("there is an X % chance that we lose more than Y EUR in a year"), the standard chart in a risk committee.

All inputs are ASSUMPTIONS for the demo. In a real company they come from workshops with the business.
"""

import numpy as np
import pandas as pd

SCENARIOS = {
    # name: (events per year, minimum, most likely, maximum loss per event in EUR)
    "Ransomware stops production": (0.30, 40_000, 180_000, 900_000),
    "Machine controller manipulated": (0.10, 10_000, 60_000, 400_000),
    "Customer data stolen by an insider": (0.20, 15_000, 50_000, 250_000),
    "Fake invoice paid (business email compromise)": (0.50, 5_000, 25_000, 120_000),
}
YEARS = 20_000          # number of simulated years: more years = smoother, more stable results


def _pert(rng, low, mode, high, size):
    """PERT = a beta distribution shaped by min / most likely / max (common in risk models)."""
    alpha = 1 + 4 * (mode - low) / (high - low)
    beta = 1 + 4 * (high - mode) / (high - low)
    return low + rng.beta(alpha, beta, size) * (high - low)


def simulate(seed: int = 11) -> pd.DataFrame:
    """One row per simulated year, one column per scenario, plus the total."""
    rng = np.random.default_rng(seed)
    result = {}
    for name, (frequency, low, mode, high) in SCENARIOS.items():
        events = rng.poisson(frequency, YEARS)                         # how many events in each year
        losses = np.zeros(YEARS)
        for year in np.nonzero(events)[0]:                              # only years with at least one event
            losses[year] = _pert(rng, low, mode, high, events[year]).sum()
        result[name] = losses
    table = pd.DataFrame(result)
    table["total"] = table.sum(axis=1)
    return table


def summary() -> pd.DataFrame:
    years = simulate()
    rows = [{"scenario": name, "expected_loss_eur": round(years[name].mean()),
             "p90_eur": round(years[name].quantile(0.9)), "chance_of_any_loss_pct": round((years[name] > 0).mean() * 100, 1)}
            for name in SCENARIOS]
    return pd.DataFrame(rows).sort_values("expected_loss_eur", ascending=False)


def exceedance_curve(points: int = 60) -> pd.DataFrame:
    """For each loss level: the chance that the yearly total loss is higher."""
    total = simulate()["total"]
    levels = np.linspace(0, total.quantile(0.995), points)
    return pd.DataFrame({"loss_eur": levels, "chance_pct": [(total > level).mean() * 100 for level in levels]})
