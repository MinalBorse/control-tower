"""
optimizer.py
============
WHICH MITIGATIONS SHOULD WE BUY? An exact optimisation, not a guess (scipy's MILP solver).

    choose x_i in {0, 1} for every action i
    maximise   sum(risk_reduction_i * x_i)         (expected loss we remove)
    subject to sum(cost_i * x_i) <= budget          (we cannot spend more than the budget)
               x_i = 1 for MANDATORY actions        (sanctions and LkSG duties are not optional)

WHY a solver? With 8 actions there are 256 combinations; with 40 there are a trillion. "AI proposes,
math proves": the agent may suggest actions, but the solver finds the best affordable SET.
We also compare with a simple greedy rule (best ratio first) to show the difference.
"""

import numpy as np
import pandas as pd
from scipy.optimize import Bounds, LinearConstraint, milp

from scrt import config
from scrt.data_generator import load

MANDATORY = {"M05", "M06"}        # LkSG audit and the sanctions stop


def approver(cost: float) -> str:
    return next(role for limit, role in config.APPROVER_BY_COST if cost <= limit)


def optimise(budget: float = 150_000) -> dict:
    options = load("mitigations")
    cost = options["cost_eur"].to_numpy(dtype=float)
    value = options["risk_reduction_eur"].to_numpy(dtype=float)
    lower = np.array([1.0 if m in MANDATORY else 0.0 for m in options["mitigation_id"]])
    result = milp(c=-value,                                       # milp MINIMISES, so we minimise minus the value
                  constraints=[LinearConstraint(cost.reshape(1, -1), -np.inf, budget)],
                  integrality=np.ones(len(options)), bounds=Bounds(lower, np.ones(len(options))))
    chosen = options[np.round(result.x).astype(bool)] if result.success else options.iloc[0:0]
    return {"budget": budget, "feasible": bool(result.success), "chosen": chosen.assign(approver=chosen["cost_eur"].map(approver)),
            "total_cost": int(chosen["cost_eur"].sum()), "risk_removed": int(chosen["risk_reduction_eur"].sum())}


def greedy(budget: float = 150_000) -> dict:
    """The simple rule a person might use: mandatory first, then the best value-per-euro."""
    options = load("mitigations").copy()
    options["ratio"] = options["risk_reduction_eur"] / options["cost_eur"]
    chosen, spent = [], 0
    for row in pd.concat([options[options["mitigation_id"].isin(MANDATORY)],
                          options[~options["mitigation_id"].isin(MANDATORY)].sort_values("ratio", ascending=False)]).itertuples():
        if spent + row.cost_eur <= budget:
            chosen.append(row.mitigation_id); spent += row.cost_eur
    picked = options[options["mitigation_id"].isin(chosen)]
    return {"chosen": picked, "total_cost": int(picked["cost_eur"].sum()), "risk_removed": int(picked["risk_reduction_eur"].sum())}


def frontier(budgets=range(20_000, 400_001, 20_000)) -> pd.DataFrame:
    """Risk removed for every budget level (the efficient frontier chart)."""
    return pd.DataFrame([{"budget": b, "risk_removed": optimise(b)["risk_removed"], "greedy": greedy(b)["risk_removed"]} for b in budgets])
