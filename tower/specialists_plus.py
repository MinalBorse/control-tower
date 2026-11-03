"""
specialists_plus.py
===================
CONTROL TOWER 4.1: the five newer specialists become FULL members of the tower
(routing, facts, health score, warnings, cause map, supervisor, company review).

    cyber   Cyber Defense Center          scrt   Supply Chain Tower
    qse     Quality & Service Center      o2c    Order-to-Cash Command Center
    procs   Process Suite (P2P, S&OP, scheduling, service desk, people analytics)

WHY a separate file? specialists.py was written for the first six. Adding the new ones here keeps both
files readable, and this module REGISTERS itself into the existing dictionaries (FACTS, LABELS) when it is
imported at the bottom of specialists.py.

CALENDAR NOTE (honest): the projects were generated separately, so their stories sit on slightly different
dates (Quality covers July-September, Cyber the last week of October). The cause map therefore only links
events where the CAUSE really leads to the EFFECT, and every event is still verified by its own copilot's code.
"""

import sys

from tower import config

for folder in ["cyber-defense-center", "supply-chain-tower", "quality-service-center", "order-to-cash", "process-suite"]:
    path = str(config.SPECIALISTS_DIR / folder)
    if path not in sys.path:
        sys.path.insert(0, path)

NEW_LABELS = {"cyber": "Cyber Defense Center", "scrt": "Supply Chain Tower", "qse": "Quality & Service Center",
              "o2c": "Order-to-Cash Command Center", "procs": "Process Suite"}


# ---------------------------------------------------------------------------
# Facts per new specialist (each one asks the copilot's OWN code)
# ---------------------------------------------------------------------------
def cyber_facts(partners: list[str]) -> list[str]:
    from cyber.correlation import incidents
    from cyber.impact import business_impact
    facts = []
    for i in incidents():
        if i["status"] == "open":
            facts.append(f"{i['incident_id']} ({i['severity']}): {i['title']}; {business_impact(i['incident_id'])['revenue_at_risk_eur']:,} EUR at risk.")
    return facts or ["No open security incidents."]


def scrt_facts(partners: list[str]) -> list[str]:
    from scrt.network import resilience
    from scrt.risk_scores import supplier_scores
    top = supplier_scores().head(4)
    facts = [f"{r.name} (tier {r.tier}): risk {r.overall}, driver {r.main_driver}." for r in top.itertuples()]
    r = resilience("S11", 6)
    facts.append(f"Typhoon: C-12 stock lasts {r['tts_days']} days, Formosa recovers in {r['ttr_days']} days -> {r['revenue_at_risk_eur']:,} EUR at risk.")
    return facts


def qse_facts(partners: list[str]) -> list[str]:
    from qse import reliability, spc
    from qse.traceability import recall_scope, suspect_batches
    s = spc.first_signal()
    w = reliability.weibull_fit("worn-tool housings")
    scope = recall_scope(suspect_batches())
    return [f"SPC: L2 bore drift from day {s['first_trend_day']}, first bad part day {s['first_out_of_tolerance_day']}; lowest Cpk {spc.capability()['cpk'].min()}.",
            f"Weibull: {w['more_failures_expected']} more failures expected, reserve {w['reserve_eur']:,} EUR.",
            f"Recall scope: {scope['units']} units at {len(scope['customers'])} customers, {scope['cost_eur']:,} EUR."]


def o2c_facts(partners: list[str]) -> list[str]:
    from o2c import analytics as a
    m = a.margins()
    lk = a.leakage()
    return [f"True margin {m['margin'].sum() / m['list_revenue'].sum() * 100:.1f} %; loss orders: {', '.join(m[m['margin'] < 0]['order_id']) or 'none'}.",
            f"Price leakage: {len(lk)} orders above policy without approval, {lk['leakage_eur'].sum():,.0f} EUR.",
            f"Trucks {a.loading()['trucks_now'].sum()} -> {a.loading()['trucks_optimised'].sum()} after optimisation."]


def procs_facts(partners: list[str]) -> list[str]:
    from procs import analytics as a
    m = a.three_way_match()
    blocked = m[m["status"] != "ok to pay"]
    sop = a.sop_plan().query("overload")
    sch = a.schedule()
    team = a.attrition_by_team().iloc[0]
    return [f"Three-way match: {len(blocked)} invoices blocked ({blocked['at_risk_eur'].sum():,.0f} EUR at risk), incl. a duplicate.",
            "S&OP overload: " + (", ".join(f"{r.line} {r.month} ({r.utilisation_pct} %)" for r in sop.itertuples()) or "none") + ".",
            f"L3 schedule: changeovers {sch['entered']['changeovers']} -> {sch['optimised']['changeovers']}.",
            f"Service desk: {a.service_desk()['auto_rate_pct']} % of tickets resolvable by the agent.",
            f"Highest attrition risk: {team['team']} (average {team['avg_risk']})."]


NEW_FACTS = {"cyber": cyber_facts, "scrt": scrt_facts, "qse": qse_facts, "o2c": o2c_facts, "procs": procs_facts}


def ask_new_agent(name: str, question: str) -> str | None:
    """Live mode: the new copilot's own chat agent answers (procs has none: facts only)."""
    import uuid
    if name == "procs":
        return None
    module = __import__(f"{name}.agents", fromlist=["build_chat_agent", "ask"])
    agent = module.build_chat_agent()
    return None if agent is None else module.ask(agent, question, f"tower-{uuid.uuid4().hex[:8]}")["answer"]


# ---------------------------------------------------------------------------
# Health areas (0-100 per area; these copilots have no weekly series, so the score is the same each week)
# ---------------------------------------------------------------------------
NEW_AREAS = {"it_security": "IT Security", "supplier_risk": "Supplier Risk", "quality_eng": "Quality Engineering",
             "order_to_cash": "Order-to-Cash", "p2p": "Procure-to-Pay", "sop": "S&OP", "service_desk": "Service Desk", "people": "People"}


def new_area_scores() -> dict:
    from cyber.governance import overall_health
    from o2c import analytics as o2c
    from procs import analytics as procs
    from qse import spc
    from scrt.risk_scores import network_health
    from tower.health import light, score_kpi
    m = o2c.margins()
    margin_pct = m["margin"].sum() / m["list_revenue"].sum() * 100
    ok_share = (procs.three_way_match()["status"] == "ok to pay").mean() * 100
    raw = {
        "it_security": (overall_health(), "average health of 14 security areas"),
        "supplier_risk": (network_health(), "100 minus the average supplier risk"),
        "quality_eng": (score_kpi(spc.capability()["cpk"].min(), 1.33, 0.67), f"lowest Cpk {spc.capability()['cpk'].min()} (target 1.33)"),
        "order_to_cash": ((score_kpi(margin_pct, 32, 20) + score_kpi(len(o2c.leakage()), 0, 20, False)) / 2,
                          f"true margin {margin_pct:.1f} %, {len(o2c.leakage())} leakage orders"),
        "p2p": (score_kpi(ok_share, 98, 80), f"{ok_share:.0f} % of invoices pass the three-way match"),
        "sop": (score_kpi(procs.sop_plan()["utilisation_pct"].max(), 95, 115, False), f"peak utilisation {procs.sop_plan()['utilisation_pct'].max()} %"),
        "service_desk": (score_kpi(procs.service_desk()["auto_rate_pct"], 60, 20), f"{procs.service_desk()['auto_rate_pct']} % resolvable by the agent"),
        "people": (score_kpi(procs.attrition_by_team()["avg_risk"].max(), 0.10, 0.40, False),
                   f"highest team attrition risk {procs.attrition_by_team()['avg_risk'].max()}"),
    }
    return {k: {"score": round(float(v), 1), "light": light(float(v)), "detail": d} for k, (v, d) in raw.items()}


# ---------------------------------------------------------------------------
# Words that point to a new area even when no company name is in the question
# ---------------------------------------------------------------------------
TOPIC_PARTNERS = {"ransomware": "IT Security", "cyber": "IT Security", "hacker": "IT Security", "typhoon": "Supplier Risk",
                  "kaohsiung": "Supplier Risk", "recall": "Quality Engineering", "warranty": "Quality Engineering", "spc": "Quality Engineering",
                  "duplicate invoice": "Procure-to-Pay", "three-way": "Procure-to-Pay", "capacity": "S&OP", "january": "S&OP",
                  "attrition": "People", "turnover": "People", "leaving": "People"}


def register() -> None:
    """Called once from the bottom of specialists.py: add the new copilots to the shared dictionaries."""
    from tower import specialists as sp
    sp.LABELS.update(NEW_LABELS)
    sp.FACTS.update(NEW_FACTS)
    original_ask, original_extract = sp.ask_specialist_agent, sp.extract_partners

    def ask(name: str, question: str):
        return ask_new_agent(name, question) if name in NEW_LABELS else original_ask(name, question)

    def extract(text: str) -> list[str]:
        found = original_extract(text)
        lowered = text.lower()
        for word, partner in TOPIC_PARTNERS.items():
            if word in lowered and partner not in found:
                found.append(partner)
        return found

    sp.ask_specialist_agent, sp.extract_partners = ask, extract


# ===========================================================================
# CONTROL TOWER 4.2: three more specialists (service resolution, treasury, ESG / CSRD)
# ===========================================================================
for _folder in ["customer-service-agent", "treasury-copilot", "esg-copilot"]:
    _path = str(config.SPECIALISTS_DIR / _folder)
    if _path not in sys.path:
        sys.path.insert(0, _path)

NEW_LABELS.update({"csr": "Customer Service Agent", "treasury": "Treasury Copilot", "esg": "ESG & CSRD Copilot"})


def csr_facts(partners: list[str]) -> list[str]:
    from csr.agent import kpis
    k = kpis()
    return [f"{k['resolved_by_agent_pct']} % of {k['tickets']} tickets resolved by the agent; {k['waiting_for_approval']} credit waiting for approval; "
            f"{k['handed_over']} handed over. Cost {k['cost_eur']:,.0f} EUR instead of {k['cost_all_human_eur']:,.0f} EUR."]


def treasury_facts(partners: list[str]) -> list[str]:
    from treasury import analytics as tr
    p = tr.plan()
    first = p[p["below_buffer"]]
    return [f"13-week cash forecast: lowest balance {int(p['closing'].min()):,} EUR; first week below the 300k buffer: "
            f"{int(first['week'].min()) if len(first) else 'none'} (payroll + VAT + the new machine + Becker's blocked invoices)."]


def esg_facts(partners: list[str]) -> list[str]:
    from esg import analytics as es
    e = es.emissions()
    return [f"Scope 1 {e['scope1_t']:,} t, Scope 2 location {e['scope2_location_t']:,} t / market {e['scope2_market_t']:,} t, Scope 3 {e['scope3_t']:,} t.",
            f"Data quality: {len(es.data_quality())} issues (a unit error, a missing month, expired green certificates); "
            "the claim '100 % green electricity' fails the audit."]


NEW_FACTS.update({"csr": csr_facts, "treasury": treasury_facts, "esg": esg_facts})
NEW_AREAS.update({"service_resolution": "Service Resolution", "treasury": "Treasury", "esg_reporting": "ESG Reporting"})
TOPIC_PARTNERS.update({"cash": "Treasury", "liquidity": "Treasury", "csrd": "ESG Reporting", "emission": "ESG Reporting", "ticket": "Service Resolution"})

_base_new_area_scores = new_area_scores


def new_area_scores() -> dict:   # noqa: F811  (extends the 4.1 version)
    from csr.agent import kpis
    from esg import analytics as es
    from tower.health import light, score_kpi
    from treasury import analytics as tr
    result = _base_new_area_scores()
    raw = {"service_resolution": (score_kpi(kpis()["resolved_by_agent_pct"], 80, 40), f"{kpis()['resolved_by_agent_pct']} % resolved by the agent"),
           "treasury": (score_kpi(float(tr.plan()["closing"].min()), 300_000, 0), f"lowest balance {int(tr.plan()['closing'].min()):,} EUR (buffer 300k)"),
           "esg_reporting": (score_kpi(len(es.data_quality()), 0, 6, False), f"{len(es.data_quality())} data-quality issues before the report")}
    result.update({k: {"score": round(float(v), 1), "light": light(float(v)), "detail": d} for k, (v, d) in raw.items()})
    return result


# ---------------------------------------------------------------------------
# Compute the new area scores ONCE, even when many threads ask at the same moment.
# The company review runs its department workers in parallel; without this lock every worker did the first
# 12-second calculation at the same time, and one review took about 100 seconds.
# ---------------------------------------------------------------------------
import threading as _threading  # noqa: E402

_SCORES_LOCK = _threading.Lock()
_SCORES_CACHE: dict = {}
_uncached_new_area_scores = new_area_scores


def new_area_scores() -> dict:   # noqa: F811
    with _SCORES_LOCK:
        if "scores" not in _SCORES_CACHE:
            _SCORES_CACHE["scores"] = _uncached_new_area_scores()
        return {k: dict(v) for k, v in _SCORES_CACHE["scores"].items()}



# ===========================================================================
# CONTROL TOWER 4.4: five more specialists (legal, tax, engineering, energy optimisation, strategy)
# ===========================================================================
for _folder in ["legal-copilot", "tax-copilot", "plm-copilot", "energy-copilot", "strategy-copilot"]:
    _path = str(config.SPECIALISTS_DIR / _folder)
    if _path not in sys.path:
        sys.path.insert(0, _path)

NEW_LABELS.update({"legal": "Legal & Contracts Copilot", "tax": "Tax Copilot", "plm": "Engineering & PLM Copilot",
                   "energy": "Energy Optimisation Copilot", "strategy": "Strategy & Targets Copilot"})


def legal_facts(partners):
    from legal import analytics as lg
    r = lg.review().query("risk != 'ok'")
    return [f"{x.counterparty} ({x.contract}): {x.flags}" for x in r.itertuples()]


def tax_facts(partners):
    from tax import analytics as tx
    v = tx.vat_check().query("not ok")
    d = tx.deadlines().query("not filed")
    return [f"{x.customer} {x.invoice}: {x.problem} (charged {x.charged})" for x in v.itertuples()] + \
           [f"{x.filing}: {x.status}" for x in d.itertuples()]


def plm_facts(partners):
    from plm import analytics as pl
    c = pl.changes().query("stuck")
    r = pl.revision_mismatches().query("mismatch")
    return [f"{x.ecr} '{x.title}' stuck {x.days_in_stage} days in '{x.stage}'" for x in c.itertuples()] + \
           [f"{x.item}: revision {x.released} released, {x.in_production} still built ({x.old_stock_value_eur:,.0f} EUR old stock)" for x in r.itertuples()]


def energy_facts(partners):
    from energy import analytics as en
    o = en.optimise()
    return [f"Moving flexible loads saves {o['saving_per_month_eur']:,} EUR a month ({o['saving_pct']} %); peak {o['today']['peak_kw']:.0f} -> {o['optimised']['peak_kw']:.0f} kW."]


def strategy_facts(partners):
    from strategy import analytics as sg
    p = sg.progress()
    return [f"{x.key_result}: {x.progress_pct} % of the way ({x.status})" for x in p.itertuples() if x.status != "on track"]


NEW_FACTS.update({"legal": legal_facts, "tax": tax_facts, "plm": plm_facts, "energy": energy_facts, "strategy": strategy_facts})
NEW_AREAS.update({"legal": "Legal", "tax": "Tax", "engineering": "Engineering", "energy_cost": "Energy Cost", "strategy": "Strategy"})
TOPIC_PARTNERS.update({"contract": "Legal", "vat": "Tax", "design change": "Engineering", "okr": "Strategy"})

_scores_before_44 = _uncached_new_area_scores


def _uncached_new_area_scores() -> dict:   # noqa: F811  (the lock-cached new_area_scores() calls this name)
    from energy import analytics as en
    from legal import analytics as lg
    from plm import analytics as pl
    from strategy import analytics as sg
    from tax import analytics as tx
    from tower.health import light, score_kpi
    result = _scores_before_44()
    high = int((lg.review()["risk"] == "high").sum())
    wrong = int((~tx.vat_check()["ok"]).sum())
    stuck = int(pl.changes()["stuck"].sum() + pl.revision_mismatches()["mismatch"].sum())
    untapped = en.optimise()["saving_pct"]
    on_track = float((sg.progress()["status"] == "on track").mean() * 100)
    raw = {"legal": (score_kpi(high, 0, 4, False), f"{high} high-risk contracts"),
           "tax": (score_kpi(wrong, 0, 4, False), f"{wrong} invoices with the wrong VAT treatment"),
           "engineering": (score_kpi(stuck, 0, 3, False), f"{stuck} stuck changes or revision mismatches"),
           "energy_cost": (score_kpi(untapped, 0, 20, False), f"{untapped} % of the energy bill still avoidable"),
           "strategy": (score_kpi(on_track, 80, 20), f"{on_track:.0f} % of key results on track")}
    result.update({k: {"score": round(float(v), 1), "light": light(float(v)), "detail": d} for k, (v, d) in raw.items()})
    return result
