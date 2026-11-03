"""
analytics.py
============
LEGAL AND CONTRACTS: every contract of Werk Nord, with the deadlines and clauses that create risk. Code only;
in live mode an LLM may summarise a clause, but the deadlines and checks are code, and a lawyer approves every flag.

CHECKS
    notice deadline   end date minus notice period: after this day an AUTO-RENEWING contract renews automatically
                      (a deadline missed in the last 30 days is reported too: the contract has already renewed)
    liability          no cap, or "unlimited" liability for Werk Nord
    penalty            a late-delivery penalty without a maximum
    governing law      not German law (needs a specialist lawyer)
    NDA                expired, while information is still being shared

PLANTED STORIES
    L1 the Nordlog carrier contract auto-renews for 2 years unless cancelled within 12 days (the pallet problem!)
    L2 the Kontakt GmbH supply contract has UNLIMITED liability for Werk Nord
    L3 a penalty clause without a cap (Becker)
    L4 the NDA with Formosa Microparts expired, but drawings are still being shared
TRAPS
    T1 the Elbe Steel contract ends soon, but it does NOT auto-renew and a successor is signed: no action
    T2 Atlanta's contract is under US law but was already reviewed by a US lawyer
"""

import pandas as pd

from legal import config

CONTRACTS = pd.DataFrame([
    ("C-101", "Nordlog", "carrier", "2024-01-15", "2027-01-14", 60, True, "2 years", "capped", "", "DE", "", ""),
    ("C-102", "Kontakt GmbH", "supply", "2025-01-01", "2027-12-31", 90, True, "1 year", "unlimited", "", "DE", "", ""),
    ("C-103", "Becker", "customer", "2025-06-01", "2027-05-31", 90, True, "1 year", "capped", "no cap", "DE", "", ""),
    ("C-104", "Formosa Microparts", "NDA", "2023-11-01", "2026-10-31", 0, False, "", "capped", "", "TW", "", "drawings shared in October"),
    ("C-105", "Elbe Steel", "supply", "2024-01-01", "2026-12-31", 60, False, "", "capped", "", "DE", "successor C-110 signed", ""),
    ("C-106", "Atlanta Tools Inc", "customer", "2025-03-01", "2027-02-28", 60, True, "1 year", "capped", "5 % cap", "US", "reviewed by US counsel", ""),
    ("C-107", "Hartmann", "customer", "2025-01-01", "2027-12-31", 90, True, "1 year", "capped", "5 % cap", "DE", "", ""),
], columns=["contract", "counterparty", "type", "start", "end", "notice_days", "auto_renew", "renews_for", "liability",
            "penalty", "law", "note", "activity"])


def review() -> pd.DataFrame:
    today = pd.Timestamp(config.TODAY)
    rows = []
    for c in CONTRACTS.itertuples():
        end = pd.Timestamp(c.end)
        notice_by = end - pd.Timedelta(days=c.notice_days)
        flags = []
        days_left = (notice_by - today).days
        if c.auto_renew and 0 <= days_left <= 30:
            flags.append(f"cancel by {notice_by:%Y-%m-%d} ({days_left} days) or it renews for {c.renews_for}")
        elif c.auto_renew and -30 <= days_left < 0:
            flags.append(f"notice deadline MISSED on {notice_by:%Y-%m-%d}: it has renewed for {c.renews_for}")
        if c.liability == "unlimited":
            flags.append("unlimited liability for Werk Nord")
        if c.penalty == "no cap":
            flags.append("penalty clause without a maximum")
        if c.law != "DE" and "reviewed" not in c.note:
            flags.append(f"governed by {c.law} law: needs a specialist review")
        if c.type == "NDA" and end < today and c.activity:
            flags.append(f"NDA expired on {c.end}, but {c.activity}")
        rows.append({"contract": c.contract, "counterparty": c.counterparty, "type": c.type, "end": c.end,
                     "flags": "; ".join(flags), "risk": "high" if any("unlimited" in f or "NDA" in f or "renews" in f for f in flags)
                     else "medium" if flags else "ok", "approver": "legal counsel"})
    return pd.DataFrame(rows)


def evaluate() -> dict:
    r = review().set_index("counterparty")
    return {"L1 Nordlog notice deadline in 12 days": "12 days" in r.loc["Nordlog", "flags"],
            "L2 unlimited liability (Kontakt)": "unlimited" in r.loc["Kontakt GmbH", "flags"],
            "L3 uncapped penalty (Becker)": "without a maximum" in r.loc["Becker", "flags"],
            "L4 expired NDA still in use (Formosa)": "NDA expired" in r.loc["Formosa Microparts", "flags"],
            "T1 Elbe Steel ending without auto-renewal: ok": r.loc["Elbe Steel", "risk"] == "ok",
            "T2 Atlanta under US law, already reviewed: ok": r.loc["Atlanta Tools Inc", "risk"] == "ok"}
