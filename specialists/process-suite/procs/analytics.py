"""
analytics.py
============
Five processes, all calculated in code (the Control Tower's agents explain the results).

1. PROCURE-TO-PAY: the THREE-WAY MATCH. An invoice is only paid if purchase order (what we ordered),
   goods receipt (what arrived) and invoice (what is billed) agree:
       price within PRICE_TOLERANCE_PCT of the PO, quantity not above what was received,
       not a duplicate (same supplier, PO and amount), and a structured e-invoice (not a PDF).
2. S&OP: demand vs capacity per line and month; above CAPACITY_UTIL_MAX_PCT = overload, with the gap in units.
3. PRODUCTION SCHEDULING: a family switch costs CHANGEOVER_HOURS. We compare the entered job order with a
   grouped sequence (families in order of their earliest due day) on changeovers AND late jobs.
4. SERVICE DESK: which tickets an agent can resolve from data alone (order status, invoice copy with an order
   number), which need a person's approval (returns), and which need a person (technical, complaints).
5. PEOPLE ANALYTICS: a logistic regression learns from LAST year who left (overtime, tenure, training, pay)
   and scores everyone's attrition risk now. It is a conversation starter for managers, never a decision about
   a person (personal data: GDPR, and the EU AI Act treats employment AI as high-risk).
"""

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression

from procs import config
from procs.data_generator import load


def three_way_match() -> pd.DataFrame:
    inv = load("invoices").merge(load("purchase_orders")[["po", "qty", "unit_price"]].rename(columns={"qty": "po_qty", "unit_price": "po_price"}), on="po")
    inv = inv.merge(load("receipts"), on="po")
    inv["price_var_pct"] = ((inv["unit_price"] / inv["po_price"] - 1) * 100).round(2)
    inv["duplicate"] = inv.duplicated(subset=["supplier", "po", "amount"], keep="first")
    status = []
    for r in inv.itertuples():
        if r.duplicate:
            status.append("duplicate")
        elif r.qty > r.received_qty:
            status.append("quantity above receipt")
        elif abs(r.price_var_pct) > config.PRICE_TOLERANCE_PCT:
            status.append("price variance")
        elif r.format != "XRechnung":
            status.append("not an e-invoice")
        else:
            status.append("ok to pay")
    inv["status"] = status
    inv["at_risk_eur"] = np.where(inv["status"] == "duplicate", inv["amount"],
                         np.where(inv["status"] == "quantity above receipt", (inv["qty"] - inv["received_qty"]) * inv["unit_price"],
                         np.where(inv["status"] == "price variance", (inv["unit_price"] - inv["po_price"]) * inv["qty"], 0.0))).round(2)
    return inv


def sop_plan() -> pd.DataFrame:
    s = load("sop").copy()
    s["utilisation_pct"] = (s["demand"] / s["capacity"] * 100).round(1)
    s["overload"] = s["utilisation_pct"] > config.CAPACITY_UTIL_MAX_PCT
    s["gap_units"] = (s["demand"] - s["capacity"] * config.CAPACITY_UTIL_MAX_PCT / 100).clip(lower=0).round()
    return s


def _evaluate_sequence(jobs: pd.DataFrame) -> dict:
    t, changeovers, late, previous = 0.0, 0, 0, None
    for j in jobs.itertuples():
        if previous is not None and j.family != previous:
            t += config.CHANGEOVER_HOURS
            changeovers += 1
        t += j.hours
        late += int(t > j.due_day * 16)                     # two 8-hour shifts per day
        previous = j.family
    return {"changeovers": changeovers, "changeover_hours": changeovers * config.CHANGEOVER_HOURS, "late_jobs": late, "total_hours": t}


def schedule() -> dict:
    jobs = load("schedule")
    first_due = jobs.groupby("family")["due_day"].min().sort_values()
    grouped = pd.concat([jobs[jobs["family"] == f].sort_values("due_day") for f in first_due.index])
    return {"entered": _evaluate_sequence(jobs), "optimised": _evaluate_sequence(grouped), "sequence": list(grouped["job"])}


def service_desk() -> dict:
    t = load("tickets").copy()
    auto = t["intent"].isin(["order status", "invoice copy"]) & t["has_order_id"]
    approval = t["intent"].eq("return / warranty")
    t["route"] = np.where(auto, "resolved by the agent", np.where(approval, "agent drafts, a person approves", "a person"))
    cost_now = len(t) * config.TICKET_COST_HUMAN_EUR
    cost_new = auto.sum() * config.TICKET_COST_AUTO_EUR + (~auto).sum() * config.TICKET_COST_HUMAN_EUR
    return {"tickets": t, "auto_rate_pct": round(float(auto.mean() * 100), 1), "cost_now_eur": float(cost_now), "cost_with_agent_eur": float(cost_new)}


def attrition() -> pd.DataFrame:
    p = load("people")
    features = ["overtime_h_month", "tenure_years", "training_h_year", "pay_vs_market_pct"]
    model = LogisticRegression(max_iter=2000).fit(p[features], p["left_last_year"].astype(str).eq("True"))
    p = p.assign(risk=model.predict_proba(p[features])[:, 1].round(2))
    p["talk_to"] = p["risk"] > config.ATTRITION_ALERT
    return p


def attrition_by_team() -> pd.DataFrame:
    p = attrition()
    return p.groupby("team").agg(people=("employee", "count"), avg_risk=("risk", "mean"), high_risk=("talk_to", "sum"),
                                 overtime=("overtime_h_month", "mean"), training=("training_h_year", "mean")).round(2).sort_values("avg_risk", ascending=False).reset_index()


def evaluate() -> dict:
    m = three_way_match().set_index("po")
    statuses = three_way_match()
    sch = schedule()
    return {"P1 duplicate found": int((statuses["status"] == "duplicate").sum()) == 1,
            "P2 price variance (Folien KG)": m.loc["PO-5003", "status"] == "price variance",
            "P3 quantity above receipt (Kontakt)": m.loc["PO-5007", "status"] == "quantity above receipt",
            "P4 PDFs flagged": int((statuses["status"] == "not an e-invoice").sum()) == 2,
            "Trap: 1.5 % inside tolerance is ok": m.loc["PO-5013", "status"] == "ok to pay",
            "S1 L3 overloaded in January only": list(sop_plan().query("overload")[["line", "month"]].itertuples(index=False, name=None)) == [("L3", "2027-01")],
            "J1 fewer changeovers, no more late jobs": sch["optimised"]["changeovers"] < sch["entered"]["changeovers"] and sch["optimised"]["late_jobs"] <= sch["entered"]["late_jobs"],
            "C1 most tickets resolved by the agent": service_desk()["auto_rate_pct"] > 40,
            "H1 L3 night shift has the highest risk": attrition_by_team().iloc[0]["team"] == "L3 night shift"}
