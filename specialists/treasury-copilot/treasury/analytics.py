"""
analytics.py
============
TREASURY: will we have enough cash in the next 13 weeks? (code only)

    closing balance(week) = opening balance + receipts - payments
    receipts  = customer invoices by due week, shifted by each customer's typical payment delay
    payments  = supplier invoices, payroll (month end), VAT (around the 10th), loan instalment, capex

Below MIN_LIQUIDITY_EUR = a liquidity warning. A MONTE CARLO varies every customer's payment delay
(they do not all pay on time) and gives the P10 balance: "in 1 of 10 cases the balance is below this".
Scenarios: Becker keeps blocking its invoices; the dollar falls 5 %; the new machine is bought 2 weeks later.

PLANTED STORY: week 8 = payroll + VAT + the 350k EUR machine + Becker's blocked 146k EUR -> below the buffer.
"""

import numpy as np
import pandas as pd

from treasury import config

START = pd.Timestamp("2026-11-02")          # Monday of week 1
PAYROLL_WEEKS = (4, 8, 13)                  # last Friday before month end; December is paid early, before Christmas
VAT_WEEKS = (2, 6, 11)                      # around the 10th of each month
CUSTOMERS = {"Hartmann": 2, "Becker": 0, "Krüger": 1, "Schulz": 3, "Lenz": 1, "Vogel": 1, "Weber": 2, "Fischer": 15,
             "Atlanta Tools Inc": 10, "Zurich Precision AG": 2}     # typical days late (from the copilots' payment data)


def plan(becker_blocked: bool = True, usd_drop_pct: float = 0.0, machine_week: int = 8) -> pd.DataFrame:
    rng = np.random.default_rng(3)
    rows = []
    for w in range(1, config.WEEKS + 1):
        receipts = 0.0
        for customer, delay in CUSTOMERS.items():
            amount = {"Becker": 49_000, "Hartmann": 32_000, "Schulz": 36_000, "Fischer": 21_000}.get(customer, 18_000)
            if customer == "Becker" and becker_blocked and w <= 9:
                amount = 0.0 if w in (6, 7, 8) else amount              # 146k EUR blocked in weeks 6-8 (the dispute)
            if customer == "Atlanta Tools Inc":
                amount *= 1 - usd_drop_pct / 100
            receipts += amount * (1 if delay < 7 else 0.6)              # very late payers bring in less in the same week
        week_start = START + pd.Timedelta(weeks=w - 1)
        # An explicit payment calendar, like a real treasury plan (the first version computed due dates
        # from the calendar and put payroll and VAT in the wrong weeks):
        payroll = 420_000 if w in PAYROLL_WEEKS else 0
        vat = 95_000 if w in VAT_WEEKS else 0
        suppliers = 150_000 + rng.normal(0, 8_000)
        loan = 60_000 if w == 9 else 0
        capex = 350_000 if w == machine_week else 0
        rows.append({"week": w, "week_start": week_start.strftime("%Y-%m-%d"), "receipts": round(receipts), "suppliers": round(suppliers),
                     "payroll": payroll, "vat": vat, "loan": loan, "capex": capex})
    t = pd.DataFrame(rows)
    t["payments"] = t[["suppliers", "payroll", "vat", "loan", "capex"]].sum(axis=1)
    t["net"] = t["receipts"] - t["payments"]
    t["closing"] = config.OPENING_BALANCE_EUR + t["net"].cumsum()
    t["below_buffer"] = t["closing"] < config.MIN_LIQUIDITY_EUR
    return t


def monte_carlo(runs: int = 3000, seed: int = 9) -> pd.DataFrame:
    """Each run: every week's receipts vary +/- (customers pay a few days earlier or later)."""
    rng = np.random.default_rng(seed)
    base = plan()
    closings = []
    for _ in range(runs):
        receipts = base["receipts"] * rng.normal(1.0, 0.12, len(base))
        closings.append(config.OPENING_BALANCE_EUR + (receipts - base["payments"]).cumsum())
    arr = np.array(closings)
    return pd.DataFrame({"week": base["week"], "p10": np.percentile(arr, 10, axis=0).round(), "p50": np.percentile(arr, 50, axis=0).round(),
                         "p90": np.percentile(arr, 90, axis=0).round(), "chance_below_buffer_pct": ((arr < config.MIN_LIQUIDITY_EUR).mean(axis=0) * 100).round(1)})


def scenarios() -> pd.DataFrame:
    cases = {"base (Becker blocks, machine in week 8)": plan(), "Becker pays normally": plan(becker_blocked=False),
             "machine bought 2 weeks later": plan(machine_week=10), "dollar falls 5 %": plan(usd_drop_pct=5)}
    return pd.DataFrame([{"scenario": k, "lowest_balance": int(v["closing"].min()), "lowest_week": int(v.loc[v["closing"].idxmin(), "week"]),
                          "weeks_below_buffer": int(v["below_buffer"].sum())} for k, v in cases.items()])


def actions() -> pd.DataFrame:
    """Options to close the gap, with who approves (code: amount decides)."""
    gap = max(0, config.MIN_LIQUIDITY_EUR - int(plan()["closing"].min()))
    return pd.DataFrame([("Draw on the credit line", min(gap, config.CREDIT_LINE_EUR), "CFO"),
                         ("Buy the new machine 2 weeks later", 350_000, "plant manager"),
                         ("Settle the Becker dispute (releases 146k EUR)", 146_000, "sales director")],
                        columns=["action", "covers_eur", "approver"]).assign(gap_eur=gap)


def evaluate() -> dict:
    p, s = plan(), scenarios().set_index("scenario")
    return {"Week 8 is below the buffer": bool(p.loc[p["week"] == 8, "below_buffer"].iloc[0]),
            "The first week below the buffer is week 8": int(p[p["below_buffer"]]["week"].min()) == 8 if p["below_buffer"].any() else False,
            "Moving the machine shortens the dip": s.loc["machine bought 2 weeks later", "weeks_below_buffer"] < s.loc["base (Becker blocks, machine in week 8)", "weeks_below_buffer"],
            "Becker paying lifts the low point": s.loc["Becker pays normally", "lowest_balance"] > s.loc["base (Becker blocks, machine in week 8)", "lowest_balance"],
            "Monte Carlo: the risk starts in week 8": int(monte_carlo().query("chance_below_buffer_pct > 50")["week"].min()) == 8}
