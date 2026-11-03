"""
analytics.py
============
TAX: is the VAT treatment of every invoice right, and are the filing deadlines met? Code only.
These are SIMPLIFIED German / EU rules for the demo; real tax questions need a tax adviser.

RULES (simplified)
    domestic (DE)          19 % VAT
    EU business customer   0 % with REVERSE CHARGE, needs the customer's VAT ID
    export (outside EU)    0 %, needs a PROOF OF EXPORT (customs exit document)
    deadline               the monthly VAT return is due on the 10th of the following month

PLANTED STORIES
    X1 an invoice to Vogel (Austria, EU) charged 19 % German VAT instead of reverse charge
    X2 an export to Atlanta Tools (US) without a proof of export (the customs hold!)
    X3 an EU invoice to Dupont (France) without the customer's VAT ID
    X4 the October VAT return is due in 7 days and is not filed yet
TRAPS
    T1 Zurich Precision (CH): export at 0 % WITH a proof of export: correct
    T2 Hartmann (DE): 19 %: correct
"""

import pandas as pd

from tax import config

EU = {"AT", "FR", "NL", "BE", "IT", "CZ", "PL", "SE"}
INVOICES = pd.DataFrame([
    ("INV-9001", "Hartmann", "DE", 19, "", False, 42_000),
    ("INV-9002", "Vogel", "AT", 19, "ATU12345678", False, 18_500),
    ("INV-9003", "Atlanta Tools Inc", "US", 0, "", False, 30_600),
    ("INV-9004", "Dupont", "FR", 0, "", False, 9_800),
    ("INV-9005", "Zurich Precision AG", "CH", 0, "", True, 22_400),
    ("INV-9006", "Becker", "DE", 19, "", False, 26_000),
], columns=["invoice", "customer", "country", "vat_pct", "vat_id", "proof_of_export", "net_eur"])
FILINGS = pd.DataFrame([("VAT return September", "2026-10-10", True), ("VAT return October", "2026-11-10", False)],
                       columns=["filing", "due", "filed"])


def vat_check() -> pd.DataFrame:
    rows = []
    for i in INVOICES.itertuples():
        if i.country == "DE":
            ok, expected = i.vat_pct == 19, "19 % domestic VAT"
        elif i.country in EU:
            ok, expected = i.vat_pct == 0 and bool(i.vat_id), "0 %, reverse charge, customer VAT ID required"
        else:
            ok, expected = i.vat_pct == 0 and bool(i.proof_of_export), "0 % export, proof of export required"
        problem = "" if ok else ("wrong rate" if (i.country in EU and i.vat_pct != 0) else
                                 "missing VAT ID" if i.country in EU else "missing proof of export" if i.country not in EU | {"DE"} else "wrong rate")
        rows.append({"invoice": i.invoice, "customer": i.customer, "country": i.country, "charged": f"{i.vat_pct} %",
                     "expected": expected, "ok": ok, "problem": problem,
                     "vat_at_risk_eur": round(i.net_eur * 0.19) if not ok else 0})
    return pd.DataFrame(rows)


def deadlines() -> pd.DataFrame:
    today = pd.Timestamp(config.TODAY)
    f = FILINGS.copy()
    f["days_left"] = (pd.to_datetime(f["due"]) - today).dt.days
    f["status"] = ["filed" if r.filed else "OVERDUE" if r.days_left < 0 else f"due in {r.days_left} days" for r in f.itertuples()]
    return f


def evaluate() -> dict:
    v = vat_check().set_index("customer")
    d = deadlines().set_index("filing")
    return {"X1 Vogel (AT) charged German VAT": v.loc["Vogel", "problem"] == "wrong rate",
            "X2 Atlanta export without proof": v.loc["Atlanta Tools Inc", "problem"] == "missing proof of export",
            "X3 Dupont without VAT ID": v.loc["Dupont", "problem"] == "missing VAT ID",
            "X4 October return due in 7 days": d.loc["VAT return October", "status"] == "due in 7 days",
            "T1 Zurich export with proof: ok": bool(v.loc["Zurich Precision AG", "ok"]),
            "T2 Hartmann domestic 19 %: ok": bool(v.loc["Hartmann", "ok"])}
