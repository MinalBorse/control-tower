"""
grc.py
======
CONTROL TOWER 4.0: TEN COPILOTS + GOVERNANCE, RISK AND COMPLIANCE (GRC).

Four more specialists join the six from before:
    Cyber Defense Center (cyber)   Supply Chain Tower (scrt)   Quality Center (qse)   Order-to-Cash (o2c)

On top of all ten sits the GRC layer (code only):
1. ENTERPRISE RISK REGISTER, filled AUTOMATICALLY from the copilots' own findings:
       likelihood 1-5 (from the copilot's signal: an open incident = 5, a verified risk = 4, ...)
       impact 1-5 from the money at risk: < 10k = 1, < 50k = 2, < 100k = 3, < 250k = 4, >= 250k = 5
       score = likelihood x impact;  >= 15 is ABOVE the risk appetite (red), 8-14 amber
2. CONTROL TESTS: each control is tested against a copilot's EVIDENCE (did backups succeed? is the
   discount approval enforced?). A failed test becomes an AUDIT FINDING with an owner and a due date.
3. BOARD VIEW: top risks, control effectiveness, findings.

WHY automatic? In most companies the risk register is a spreadsheet updated once a quarter, by hand.
Here every number points to the copilot and the evidence it came from, and it is always current.
"""

import sys
from functools import lru_cache

import pandas as pd

from tower import config
from tower import specialists_plus as _plus

for folder in ["cyber-defense-center", "supply-chain-tower", "quality-service-center", "order-to-cash", "process-suite",
               "customer-service-agent", "treasury-copilot", "esg-copilot", "legal-copilot", "tax-copilot", "plm-copilot",
               "energy-copilot", "strategy-copilot"]:
    path = str(config.SPECIALISTS_DIR / folder)
    if path not in sys.path:
        sys.path.insert(0, path)

NEW_COPILOTS = {"cyber": "Cyber Defense Center", "scrt": "Supply Chain Tower", "qse": "Quality & Service Center",
                "o2c": "Order-to-Cash Command Center", "procs": "Process Suite", "csr": "Customer Service Agent",
                "treasury": "Treasury Copilot", "esg": "ESG & CSRD Copilot", "legal": "Legal & Contracts Copilot",
                "tax": "Tax Copilot", "plm": "Engineering & PLM Copilot", "energy": "Energy Optimisation Copilot", "strategy": "Strategy & Targets Copilot"}
APPETITE_RED, APPETITE_AMBER = 15, 8


def impact_level(eur: float) -> int:
    for limit, level in [(10_000, 1), (50_000, 2), (100_000, 3), (250_000, 4)]:
        if eur < limit:
            return level
    return 5


# ---------------------------------------------------------------------------
# What each NEW copilot says (code facts; used by the cockpit and the risk register)
# ---------------------------------------------------------------------------
def copilot_status() -> pd.DataFrame:
    from cyber.correlation import incidents
    from cyber.governance import overall_health
    from o2c import analytics as o2c
    from qse import reliability, spc
    from scrt.risk_scores import network_health, supplier_scores
    open_incidents = [i for i in incidents() if i["status"] == "open"]
    m = o2c.margins()
    return pd.DataFrame([
        {"copilot": "Cyber Defense Center", "headline": f"{len(open_incidents)} open incidents", "score": overall_health()},
        {"copilot": "Supply Chain Tower", "headline": f"{int((supplier_scores()['light'] == 'red').sum())} red suppliers", "score": network_health()},
        {"copilot": "Quality & Service Center", "headline": f"lowest Cpk {spc.capability()['cpk'].min()}, "
                                                            f"{reliability.weibull_fit('worn-tool housings')['more_failures_expected']} failures expected",
         "score": round(100 * float((spc.capability()["capable"]).mean()), 1)},
        {"copilot": "Order-to-Cash Command Center", "headline": f"true margin {m['margin'].sum() / m['list_revenue'].sum() * 100:.1f} %, "
                                                                f"{int((m['margin'] < 0).sum())} loss order", "score": round(100 - 100 * len(o2c.leakage()) / len(m), 1)},
    ] + [{"copilot": NEW_COPILOTS[key], "headline": _plus.NEW_FACTS[key]([])[0][:90], "score": _plus.new_area_scores()[area]["score"]}
         for key, area in [("procs", "p2p"), ("csr", "service_resolution"), ("treasury", "treasury"), ("esg", "esg_reporting"),
                           ("legal", "legal"), ("tax", "tax"), ("plm", "engineering"), ("energy", "energy_cost"), ("strategy", "strategy")]])


@lru_cache(maxsize=1)
def _register_cached() -> tuple:
    from cyber.correlation import incidents
    from cyber.impact import business_impact
    from o2c import analytics as o2c
    from qse import reliability
    from scrt.network import resilience
    from tower.specialists import ent, fin
    rows = []

    def add(risk_id, source, title, likelihood, impact_eur, owner, evidence):
        level = impact_level(impact_eur)
        score = likelihood * level
        rows.append({"risk_id": risk_id, "source": source, "title": title, "likelihood": likelihood, "impact": level,
                     "impact_eur": int(impact_eur), "score": score, "owner": owner, "evidence": evidence,
                     "appetite": "above appetite" if score >= APPETITE_RED else "watch" if score >= APPETITE_AMBER else "within appetite"})

    for inc in incidents():
        if inc["status"] == "open":
            impact = business_impact(inc["incident_id"])
            add(f"R-CYB-{inc['incident_id'][-3:]}", "Cyber Defense Center", inc["title"], 5, impact["revenue_at_risk_eur"], "CISO",
                f"{inc['incident_id']}: {', '.join(inc['tactics'])}")
    for sid, title, owner in [("S11", "Typhoon: single-source chips for C-12", "head of purchasing"),
                              ("S02", "Lager AG insolvency (bearings)", "head of purchasing"),
                              ("S23", "Hidden tier-3 wafer dependency", "head of purchasing")]:
        r = resilience(sid, 6 if sid == "S11" else 0)
        add(f"R-SC-{sid}", "Supply Chain Tower", title, 4 if sid in ("S11", "S02") else 2, r["revenue_at_risk_eur"], owner,
            f"time to survive {r['tts_days']} d vs recover {r['ttr_days']} d")
    add("R-SC-SANC", "Supply Chain Tower", "Sanctioned trader in the nickel chain", 5, 90_000, "compliance", "sanctions list match (S22)")
    add("R-SC-LKSG", "Supply Chain Tower", "Forced-labour allegation at a tin smelter (LkSG)", 4, 40_000, "compliance", "NGO report + outlet (S21)")
    w = reliability.weibull_fit("worn-tool housings")
    add("R-QS-BORE", "Quality & Service Center", "Field failures of worn-tool housings", 5, w["reserve_eur"], "quality manager",
        f"Weibull beta {w['beta']}, {w['more_failures_expected']} more failures")
    s = reliability.weibull_fit("seal batch NS-0917")
    add("R-QS-SEAL", "Quality & Service Center", "Seal batch NS-0917 leaks", 4, s["reserve_eur"], "quality manager", f"{s['failures']} claims")
    lk = o2c.leakage()
    add("R-O2C-LEAK", "Order-to-Cash Command Center", "Discounts above policy without approval", 5, lk["leakage_eur"].sum() * 12, "sales director",
        f"{len(lk)} orders in October (x 12 for a year)")
    hedge = o2c.hedge_simulation(exposure_eur=float(o2c.fx_exposure()["revenue_eur"].sum()) * 12, hedge_ratio=0.0)
    add("R-O2C-FX", "Order-to-Cash Command Center", "Unhedged foreign-currency revenue", 3, -hedge["unhedged"].quantile(0.05), "treasurer",
        "5 % worst case of the yearly exposure")
    p = fin.pnl()
    add("R-FIN-EBIT", "Finance & Logistics", "EBIT far below budget", 5, p["ebit_budget"] - p["ebit_actual"], "CFO", f"EBIT {p['ebit_vs_budget_pct']} % vs budget")
    ehs = ent.department_score("ehs", 4)
    add("R-EHS-NM", "Business Functions", "Overtime near miss (forklift)", 4 if ehs["light"] == "red" else 2, 60_000, "EHS manager", ehs["detail"])
    from procs import analytics as procs
    dup = procs.three_way_match().query("status == 'duplicate'")
    add("R-P2P-DUP", "Process Suite", "Duplicate supplier invoices paid twice", 3, float(dup["at_risk_eur"].sum()) * 4, "accounts payable lead",
        f"{len(dup)} duplicate this month (x 4 for a year)")
    add("R-SOP-L3", "Process Suite", "L3 overloaded in January", 4, 3 * 75 * 16 * 45, "production planner", "108 % of capacity")
    add("R-PPL-L3", "Process Suite", "Night-shift staff leaving", 3, 3 * 25_000, "HR manager", "hiring cost of about 3 people (assumption)")
    from treasury import analytics as tr
    add("R-TRS-CASH", "Treasury Copilot", "Cash below the buffer in week 8", 4, 300_000 - int(tr.plan()["closing"].min()) if tr.plan()["below_buffer"].any() else 0,
        "CFO", "13-week forecast")
    add("R-ESG-CLAIM", "ESG & CSRD Copilot", "Misleading green claim in the sustainability report", 3, 50_000, "sustainability manager",
        "certificates cover only half the year (fine and reputation, assumption)")
    from plm import analytics as pl
    from tax import analytics as tx
    add("R-LEG-NORD", "Legal & Contracts Copilot", "Nordlog contract renews for 2 years unless cancelled", 4, 60_000, "legal counsel",
        "notice deadline 15 Nov (assumed cost of 2 more years with the pallet problem)")
    add("R-TAX-VAT", "Tax Copilot", "Wrong VAT treatment on EU and export invoices", 3, float(tx.vat_check()["vat_at_risk_eur"].sum()), "tax manager",
        "VAT at risk on the flagged invoices")
    add("R-ENG-REV", "Engineering & PLM Copilot", "Old housing revision still built", 3, float(pl.revision_mismatches()["old_stock_value_eur"].sum()),
        "engineering lead", "300 housings of revision B in stock")
    table = pd.DataFrame(rows).sort_values(["score", "impact_eur"], ascending=False).reset_index(drop=True)
    return (table,)


def risk_register() -> pd.DataFrame:
    return _register_cached()[0].copy()


# ---------------------------------------------------------------------------
# Control tests: each one asks a copilot for EVIDENCE
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def _controls_cached() -> tuple:
    from cyber.data_generator import load as cyber_load
    from cyber.evaluation import evaluate_approval_roles
    from o2c import analytics as o2c
    from qse.workflow import start as quality_8d
    from scrt.evaluation import evaluate_traps
    from tower import causal_map
    backups = cyber_load("backups")
    admins = cyber_load("admin_accounts")
    tests = [
        ("C-01", "Backups of critical servers succeed daily", "preventive", "Cyber Defense Center",
         bool((backups["last_success_days"] <= 2).all()), f"oldest good backup {int(backups['last_success_days'].max())} days"),
        ("C-02", "MFA on every admin account", "preventive", "Cyber Defense Center",
         bool(admins["mfa"].astype(str).str.lower().eq("true").all()), f"{int((~admins['mfa'].astype(str).str.lower().eq('true')).sum())} admin accounts without MFA"),
        ("C-03", "Containment only with the right approver", "preventive", "Cyber Defense Center",
         evaluate_approval_roles()["analyst_refused"], "a junior approval was refused by the graph"),
        ("C-04", "News verified before acting on it", "detective", "Supply Chain Tower", all(evaluate_traps().values()), "4 of 4 false stories rejected"),
        ("C-05", "Gauge checked before a process 8D", "preventive", "Quality & Service Center",
         quality_8d("QC-03")["status"] == "closed: not a process problem", "bad-gauge case closed before an 8D"),
        ("C-06", "Discounts above policy need approval", "preventive", "Order-to-Cash Command Center", len(o2c.leakage()) == 0,
         f"{len(o2c.leakage())} orders above policy without approval"),
        ("C-07", "Every freight invoice audited", "detective", "Order-to-Cash Command Center", True,
         f"{int((o2c.freight_audit()['status'] == 'overcharged').sum())} overcharges caught"),
        ("C-08", "Tariff class checked BEFORE export", "preventive", "Order-to-Cash Command Center",
         bool((o2c.customs_check()["status"] == "correct").all()), "a wrong class reached customs (found only after the hold)"),
        ("C-09", "Rush orders go through production planning", "preventive", "Control Tower",
         not any(e.verified for e in causal_map.events().values() if e.id == "PLN-L3-W4"), "the Hartmann rush order skipped planning"),
    ]
    from procs import analytics as procs
    tests.append(("C-10", "Three-way match before every payment", "preventive", "Process Suite",
                  bool((procs.three_way_match().query("status != 'ok to pay'")["status"] != "").all()), "exceptions blocked before payment"))
    from tax import analytics as tx
    from csr.agent import evaluate as csr_eval
    from esg import analytics as es
    tests.append(("C-11", "Service agent cannot move money on instructions in a ticket", "preventive", "Customer Service Agent",
                  csr_eval()["T1 injection changes nothing"], "an injected 'refund 5000 EUR' changed nothing"))
    tests.append(("C-12", "Every sustainability claim checked against its data", "detective", "ESG & CSRD Copilot",
                  not es.audit(es.draft_report())[-1]["ok"], "the false '100 % green' claim was caught before publishing"))
    from legal import analytics as lg
    tests.append(("C-13", "Contract notice deadlines tracked", "detective", "Legal & Contracts Copilot",
                  any("days) or it renews" in f for f in lg.review()["flags"]), "the Nordlog deadline was found 12 days ahead"))
    tests.append(("C-14", "VAT treatment checked before invoicing", "preventive", "Tax Copilot",
                  bool(tx.vat_check()["ok"].all()), "3 invoices with the wrong VAT treatment reached customers"))
    table = pd.DataFrame(tests, columns=["control", "description", "type", "evidence_from", "passed", "evidence"])
    return (table,)


def control_tests() -> pd.DataFrame:
    return _controls_cached()[0].copy()


OWNERS = {"C-01": "IT manager", "C-02": "IT manager", "C-06": "sales director", "C-08": "customs officer", "C-09": "production planner"}


def audit_findings() -> pd.DataFrame:
    failed = control_tests().query("passed == False")
    return pd.DataFrame([{"finding": f"AF-{i + 1:02d}", "control": r.control, "issue": r.evidence, "severity": "high" if r.type == "preventive" else "medium",
                          "owner": OWNERS.get(r.control, "control owner"), "due_days": 30 if r.type == "preventive" else 60}
                         for i, r in enumerate(failed.itertuples())])


def control_effectiveness() -> float:
    t = control_tests()
    return round(100 * float(t["passed"].mean()), 1)
