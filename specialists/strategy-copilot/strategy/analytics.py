"""
analytics.py
============
STRATEGY AND TARGETS: Werk Nord's 2026 objectives and key results (OKRs), linked to the Control Tower's KPIs.

    progress = (current - start) / (target - start)                   (works for "lower is better" too)
    expected = share of the year gone (end of October = 10 / 12 = 83 %)
    on track  if progress >= 90 % of expected; at risk if >= 60 %; otherwise off track

The current values come from the copilots' October results (copied here so this copilot runs on its own;
in the tower they are the same numbers).
PLANTED: delivery reliability and EBIT are off track; CO2 is on track.
TRAP: attrition is "lower is better": a falling number is GOOD, and the formula must handle that.
"""

import pandas as pd

YEAR_GONE = 10 / 12
OKRS = pd.DataFrame([
    ("O1 Reliable deliveries", "Customer OTIF (%)", 88.0, 95.0, 86.5, "deliveries"),
    ("O1 Reliable deliveries", "Supplier OTIF (%)", 85.0, 92.0, 90.0, "deliveries"),
    ("O2 Profitable growth", "EBIT margin (%)", 6.0, 9.0, 5.1, "finance"),
    ("O2 Profitable growth", "True order margin (%)", 28.0, 32.0, 30.3, "order_to_cash"),
    ("O3 Lower emissions", "Scope 1+2 CO2 (t)", 2600.0, 2340.0, 2049.0, "esg_reporting"),
    ("O4 Safe, secure, attractive", "Security health score", 70.0, 85.0, 62.0, "it_security"),
    ("O4 Safe, secure, attractive", "Attrition (%)", 11.0, 8.0, 8.6, "people"),
], columns=["objective", "key_result", "start", "target", "current", "tower_area"])


def progress() -> pd.DataFrame:
    o = OKRS.copy()
    o["progress_pct"] = ((o["current"] - o["start"]) / (o["target"] - o["start"]) * 100).round(1)
    expected = YEAR_GONE * 100
    o["status"] = ["on track" if p >= 0.9 * expected else "at risk" if p >= 0.6 * expected else "off track" for p in o["progress_pct"]]
    return o


def evaluate() -> dict:
    p = progress().set_index("key_result")
    return {"Customer OTIF off track": p.loc["Customer OTIF (%)", "status"] == "off track",
            "EBIT margin off track": p.loc["EBIT margin (%)", "status"] == "off track",
            "CO2 on track": p.loc["Scope 1+2 CO2 (t)", "status"] == "on track",
            "Trap: falling attrition counts as progress": p.loc["Attrition (%)", "progress_pct"] > 0}
