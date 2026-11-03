"""
causal_map.py
=============
The CAUSE MAP: which event in one project caused which event in another.

    supplier late (OTIF inbound) -> line stopped (Plan Adherence)
        -> customer delivery failed (OTIF outbound) -> revenue lost (Sales)

Why a map in code instead of letting the AI connect the dots?
- An LLM is good at EXPLAINING a chain, but it can invent links that do not exist.
- Here every EVENT has a check() that asks the specialist's own code
  "did this really happen?". A chain is only shown as verified when every
  event in it passes its check. The AI may explain, never invent.

Stages (left to right in the Sankey chart):
    0 = supplier, machine or spare part   1 = production   2 = customer delivery
    3 = revenue, cost, cash, stock or pallets (the money effects)

Money effects have a KIND: revenue (sales), cost (controlling), cash (finance),
stock (cash tied up in excess stock) and pallets (pallets not returned).
"""

from dataclasses import dataclass, field
from functools import lru_cache

from tower.specialists import DEPARTMENTS, analyze_machine, ent, fin, get_sensors, otif_kpis, plan_kpis, sales_analytics

OCT = 10   # the sales month in which the delivery problems show up


@dataclass
class Event:
    id: str
    specialist: str          # maintenance | plan_adherence | otif | sales
    stage: int               # 0..3, see above
    week: float              # 1-4 = weeks of October, 4.5 = the October month total (sales)
    partners: list[str]
    title: str
    impact_eur: float = 0.0  # money effect (negative = bad for us)
    impact_kind: str = ""    # revenue | cost | cash | stock | pallets
    evidence: str = ""
    verified: bool = False


@dataclass
class Chain:
    id: str
    title: str
    event_ids: list[str]
    links: list[tuple[str, str, str]]          # (cause, effect, how)
    actions: list[dict] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Checks: each one asks a specialist's own code (returns ok, evidence)
# ---------------------------------------------------------------------------
def _receipt(supplier: str, week: int, weekday: str) -> dict:
    rows = otif_kpis.inbound_scored()
    return rows[(rows["supplier"] == supplier) & (rows["week"] == week) & (rows["weekday"] == weekday)].iloc[0].to_dict()


def _check_lager():
    # Strict: the late line must really be the SPINDLE bearing set, otherwise the link to M-05 is not true.
    r = _receipt("Lager AG", 2, "Wed")
    ok = r["days_late"] > 0 and r["material"] == "SB-12-SET"
    return ok, f"Lager AG {r['material']} due week 2 Wed arrived {r['days_late']} days late (backorder)."


def _check_m05():
    f = analyze_machine(get_sensors(), "M-05", up_to_day=30)
    return f.suspected_fault == "bearing_wear", f"M-05 spindle: {f.suspected_fault.replace('_', ' ')}, vibration |z| = {f.max_abs_z}."


def _check_plan(line: str, week: int, cause: str):
    found, buckets = plan_kpis.rule_based_root_cause(line, week)
    k = plan_kpis.line_week_kpis(line, week)
    return found == cause, (f"{line} week {week}: volume {k['volume_pct']} %, schedule {k['schedule_pct']} %, "
                            f"{buckets[found]} units lost to {found.replace('_', ' ')}.")


def _check_outbound(customer: str, week: int, cause: str):
    found, counts = otif_kpis.rule_based_outbound_cause(customer, week)
    c = otif_kpis.customer_week(customer, week)
    return found == cause, f"{customer} week {week}: OTIF {c['otif_pct']} %, {counts[found]} lines failed by {found.replace('_', ' ')}."


def _check_inbound(supplier: str, cause: str):
    found, counts = otif_kpis.rule_based_inbound_cause(supplier)
    s = otif_kpis.supplier_scorecard(supplier)
    return found == cause, f"{supplier}: OTIF {s['otif_pct']} %, {counts[found]} deliveries failed by {found.replace('_', ' ')}."


def _check_sales(customer: str, driver: str, direction: str):
    found, found_direction, effects = sales_analytics.rule_based_driver(customer, OCT)
    v = sales_analytics.customer_variance(customer, OCT)
    return (found, found_direction) == (driver, direction), (
        f"{customer} Oct: {v['var_eur']:+,.0f} EUR ({v['var_pct']:+.1f} %) vs budget, {driver} effect {effects[driver]:+,.0f} EUR.")


def _check_rep(rep: str, pattern: str):
    a = sales_analytics.rep_accuracy(rep)
    return a["pattern"] == pattern, f"{rep}: forecast bias {a['bias_pct']:+.1f} %, WAPE {a['wape_pct']} %."


def _stock_row(item: str, week: int) -> dict:
    rows = fin.stock_status(week)
    return rows[rows["item"] == item].iloc[0].to_dict()


def _check_stock(item: str, week: int, status: str):
    r = _stock_row(item, week)
    return r["status"] == status, (f"{item} week {week}: {r['status'].replace('_', ' ')}, {r['on_hand']} on hand, "
                                   f"{r['coverage_weeks']} weeks cover, excess value {r['excess_value_eur']:,.0f} EUR.")


def _check_cost(center: str):
    rows = fin.cost_centers()
    r = rows[rows["cost_center"] == center].iloc[0]
    return r["status"] == "over_budget", f"{center} Oct: {r['var_eur']:+,.0f} EUR ({r['var_pct']:+.1f} %) vs budget: {r['reason']}."


def _check_disputed(customer: str):
    c = next(c for c in fin.receivables(4)["customers"] if c["customer"] == customer)
    return c["disputed_eur"] > 0, f"{customer}: {c['disputed_eur']:,.0f} EUR of invoices blocked (dispute), DSO effect."


def _check_pallets(carrier: str):
    rows = fin.pallet_accounts(4)
    r = rows[rows["partner"] == carrier].iloc[0]
    return r["status"] == "over_limit", f"{carrier}: {r['balance']} pallets open (limit {fin.config.PALLET_LIMIT}). {r['note']}"


def _check_kpi(dept: str, kpi: str, week: int, word: str = ""):
    """A department KPI is in the red that week (and, optionally, the week's note mentions a word)."""
    score = ent.kpi_scores(dept, kpi)[week - 1]
    k = DEPARTMENTS[dept]["kpis"][kpi]
    ok = score < 65 and (not word or ent.note_mentions(dept, week, word))
    note = DEPARTMENTS[dept]["notes"].get(week, "")
    return ok, f"{DEPARTMENTS[dept]['name']} week {week}: {k['label']} {k['values'][week - 1]} {k['unit']} (score {score}). {note}"


def _check_campaign():
    leads = DEPARTMENTS["marketing"]["kpis"]["leads"]["values"][0]
    ok = ent.note_mentions("marketing", 1, "Hartmann") and ent.note_mentions("marketing", 4, "Hartmann")
    return ok, f"Marketing week 1: {leads} leads from the P-H campaign. {DEPARTMENTS['marketing']['notes'][4]}"


def _check_cyber(kind: str):
    from cyber.correlation import incidents
    from cyber.data_generator import load as cyber_load
    from cyber.detections import all_alerts
    from cyber.impact import business_impact
    ransom = next((i for i in incidents() if i["status"] == "open" and "Impact" in i["tactics"]), None)
    if kind == "phish":
        hit = all_alerts().query("rule == 'EMAIL-02'")
        return len(hit) > 0, f"phishing link clicked by {hit['entity'].iloc[0] if len(hit) else '-'}"
    if kind == "ransom":
        return ransom is not None, f"{ransom['incident_id']}: {', '.join(ransom['tactics'])}" if ransom else "no incident"
    if kind == "backup":
        b = cyber_load("backups").set_index("asset").loc["SRV-PLAN01", "last_success_days"]
        return int(b) > 2, f"last good backup of SRV-PLAN01 {b} days ago"
    impact = business_impact(ransom["incident_id"]) if ransom else {"production_hours": 0, "revenue_at_risk_eur": 0}
    return impact["production_hours"] > 0, f"L3 stops {impact['production_hours']} h, {impact['revenue_at_risk_eur']:,} EUR at risk"


def _cyber_revenue() -> float:
    from cyber.correlation import incidents
    from cyber.impact import business_impact
    ransom = next(i for i in incidents() if i["status"] == "open" and "Impact" in i["tactics"])
    return -float(business_impact(ransom["incident_id"])["revenue_at_risk_eur"])


def _check_scrt(kind: str):
    from scrt.network import resilience
    from scrt.verification import verified_news
    if kind == "typhoon":
        n = verified_news().set_index("news_id").loc["N01"]
        return n["status"] == "verified", f"typhoon at Kaohsiung: {n['evidence']}"
    r = resilience("S11", 6)
    return r["gap_days"] > 0, f"C-12 lasts {r['tts_days']} d, Formosa recovers in {r['ttr_days']} d: gap {r['gap_days']} d"


def _check_qse(kind: str):
    from qse import spc
    from qse.traceability import recall_scope, suspect_batches
    if kind == "drift":
        s = spc.first_signal()
        return s["days_of_warning"] is not None, f"SPC trend from day {s['first_trend_day']}, {s['days_of_warning']} days before the first bad part"
    scope = recall_scope(suspect_batches())
    return scope["units"] > 0, f"recall {scope['units']} units, {scope['cost_eur']:,} EUR"


def _check_procs(kind: str):
    from procs import analytics as procs
    if kind == "sop":
        o = procs.sop_plan().query("overload")
        return list(o["line"]) == ["L3"], f"L3 at {o['utilisation_pct'].iloc[0] if len(o) else 0} % of capacity in January"
    if kind == "people":
        t = procs.attrition_by_team().iloc[0]
        return t["team"] == "L3 night shift", f"{t['team']}: average attrition risk {t['avg_risk']}, overtime {t['overtime']} h/month"
    d = procs.three_way_match().query("status == 'duplicate'")
    return len(d) == 1, f"duplicate {d['invoice'].iloc[0] if len(d) else '-'} ({d['at_risk_eur'].sum():,.0f} EUR)"


def _check_o2c():
    from o2c import analytics as o2c
    m = o2c.margins().set_index("order_id").loc["ORD-1077"]
    return m["margin"] < 0, f"rush order ORD-1077: true margin {m['margin']:+,} EUR"


def _energy_cost_week2() -> float:
    spec = DEPARTMENTS["energy"]
    return -(spec["kpis"]["energy_cost_vs_budget"]["values"][1] - 100) / 100 * spec["weekly_energy_budget_eur"]


def _cost(center: str) -> float:
    rows = fin.cost_centers()
    return -float(rows[rows["cost_center"] == center]["var_eur"].iloc[0])


def _sales_effect(customer: str, driver: str) -> float:
    return sales_analytics.rule_based_driver(customer, OCT)[2][driver]


# ---------------------------------------------------------------------------
# The events
# ---------------------------------------------------------------------------
EVENT_SPECS = [
    # id, specialist, stage, week, partners, title, check, impact (function returning EUR, kind)
    ("INB-LAGER", "otif", 0, 2, ["Lager AG", "M-05"], "Spare bearing set on backorder at Lager AG", _check_lager, None),
    ("MNT-M05", "maintenance", 0, 2, ["M-05"], "M-05 spindle bearing worn", _check_m05, None),
    ("PLN-L2-W2", "plan_adherence", 1, 2, ["L2", "M-05"], "Line L2 down 12 h (M-05 breakdown)",
     lambda: _check_plan("L2", 2, "breakdown"), None),
    ("OUT-BECKER-W2", "otif", 2, 2, ["Becker"], "Becker P-E delivered half (stock-out)",
     lambda: _check_outbound("Becker", 2, "stock_out"), None),
    ("SAL-BECKER", "sales", 3, 4.5, ["Becker"], "Becker 12 % compensation discount",
     lambda: _check_sales("Becker", "price", "negative"), (lambda: _sales_effect("Becker", "price"), "revenue")),

    ("INB-KONTAKT", "otif", 0, 3, ["Kontakt GmbH"], "Kontakt GmbH truck breakdown (C-12 late)",
     lambda: _check_inbound("Kontakt GmbH", "transport_delay"), None),
    ("PLN-L1-W3", "plan_adherence", 1, 3, ["L1"], "Line L1 short of C-12",
     lambda: _check_plan("L1", 3, "material_shortage"), None),
    ("OUT-SCHULZ-W3", "otif", 2, 3, ["Schulz"], "Schulz P-B 2 days late",
     lambda: _check_outbound("Schulz", 3, "late_production"), None),
    ("SAL-SCHULZ", "sales", 3, 4.5, ["Schulz"], "Schulz switched to cheaper P-A (mix)",
     lambda: _check_sales("Schulz", "mix", "negative"), (lambda: _sales_effect("Schulz", "mix"), "revenue")),

    ("PLN-L3-W4", "plan_adherence", 1, 4, ["L3", "Hartmann"], "Hartmann rush order took line L3",
     lambda: _check_plan("L3", 4, "rush_order"), None),
    ("OUT-FISCHER-W4", "otif", 2, 4, ["Fischer"], "Fischer P-G 2 days late",
     lambda: _check_outbound("Fischer", 4, "late_production"), None),
    ("SAL-FISCHER", "sales", 3, 4.5, ["Fischer"], "Fischer moved P-G to a competitor",
     lambda: _check_sales("Fischer", "volume", "negative"), (lambda: _sales_effect("Fischer", "volume"), "revenue")),
    ("SAL-HARTMANN", "sales", 3, 4.5, ["Hartmann"], "Hartmann rush order revenue",
     lambda: _check_sales("Hartmann", "volume", "positive"), (lambda: _sales_effect("Hartmann", "volume"), "revenue")),

    # standalone events (no cross-project effect found)
    ("OUT-WEBER-W3", "otif", 2, 3, ["Weber"], "Weber late: A7 closed (carrier)",
     lambda: _check_outbound("Weber", 3, "carrier_delay"), None),
    ("OUT-WEBER-W4", "otif", 2, 4, ["Weber"], "Weber short: picking error",
     lambda: _check_outbound("Weber", 4, "picking_error"), None),
    ("INB-FOLIEN", "otif", 0, 1, ["Folien KG"], "Folien KG late every Monday",
     lambda: _check_inbound("Folien KG", "late_dispatch"), None),
    ("PLN-L2-W3", "plan_adherence", 1, 3, ["L2"], "Line L2 scrap (worn insert)",
     lambda: _check_plan("L2", 3, "scrap"), None),
    ("SAL-BEN", "sales", 2, 4.5, ["Ben"], "Ben over-forecasts by ~18 %",
     lambda: _check_rep("Ben", "over_forecasting"), None),

    # --- Finance & Logistics copilot events ---
    ("STK-SB12", "finance_logistics", 0, 1, ["SB-12-SET", "M-05"], "No spare SB-12-SET in stock",
     lambda: _check_stock("SB-12-SET", 1, "below_minimum"), None),
    ("STK-PE", "finance_logistics", 1, 2, ["P-E", "Becker"], "P-E out of stock",
     lambda: _check_stock("P-E", 2, "stock_out"), None),
    ("CTL-MAINT", "finance_logistics", 3, 4.5, ["Maintenance", "M-05"], "Maintenance costs +38 % (express repair)",
     lambda: _check_cost("Maintenance"), (lambda: _cost("Maintenance"), "cost")),
    ("CTL-LOG", "finance_logistics", 3, 4.5, ["Logistics", "Becker"], "Logistics costs +14 % (express freight)",
     lambda: _check_cost("Logistics"), (lambda: _cost("Logistics"), "cost")),
    ("FIN-BECKER", "finance_logistics", 3, 4.5, ["Becker"], "Becker blocks invoice payments",
     lambda: _check_disputed("Becker"), (lambda: -next(c["disputed_eur"] for c in fin.receivables(4)["customers"]
                                                       if c["customer"] == "Becker"), "cash")),
    ("STK-C12", "finance_logistics", 1, 3, ["C-12", "Kontakt GmbH"], "C-12 stock almost gone",
     lambda: _check_stock("C-12", 3, "risk"), None),
    ("CTL-L3", "finance_logistics", 3, 4.5, ["L3 Packaging", "L3"], "L3 costs +9 % (rush order overtime)",
     lambda: _check_cost("L3 Packaging"), (lambda: _cost("L3 Packaging"), "cost")),
    ("STK-PG", "finance_logistics", 3, 4.5, ["P-G", "Fischer"], "P-G piling up in stock",
     lambda: _check_stock("P-G", 4, "excess"), (lambda: -_stock_row("P-G", 4)["excess_value_eur"], "stock")),
    ("STK-PB", "finance_logistics", 3, 4.5, ["P-B", "Ben"], "Excess P-B stock",
     lambda: _check_stock("P-B", 4, "excess"), (lambda: -_stock_row("P-B", 4)["excess_value_eur"], "stock")),
    # --- Business Functions copilot events ---
    ("MKT-CAMPAIGN", "enterprise", 0, 1, ["Marketing", "Hartmann", "P-H"], "P-H campaign wins Hartmann's project",
     _check_campaign, None),
    ("CS-FISCHER", "enterprise", 2, 4, ["Customer Service", "Fischer"], "Fischer complaint open 6 days",
     lambda: _check_kpi("customer_service", "first_response_hours", 4, "Fischer"), None),
    ("HR-OVERTIME", "enterprise", 2, 4, ["HR", "L3"], "Night-shift overtime on L3",
     lambda: _check_kpi("hr", "overtime_hours", 4, "rush order"), None),
    ("EHS-NEARMISS", "enterprise", 3, 4.5, ["Health & Safety", "L3"], "Forklift near miss in overtime",
     lambda: _check_kpi("ehs", "near_misses", 4, "overtime"), None),
    ("PRC-C12", "enterprise", 0, 1, ["Procurement", "C-12", "Kontakt GmbH"], "C-12 has only one supplier",
     lambda: _check_kpi("procurement", "single_source_items", 1, "C-12"), None),
    ("RND-SLIP", "enterprise", 3, 4.5, ["R&D", "M-05"], "R&D milestone slips (engineers on M-05)",
     lambda: _check_kpi("rd", "milestones_on_time", 3, "slipped"), None),
    ("ENE-L2", "enterprise", 3, 4.5, ["Energy", "L2", "M-05"], "Energy per unit +17 % at L2 restart",
     lambda: _check_kpi("energy", "kwh_per_unit", 2, "restart"), (_energy_cost_week2, "cost")),
    ("QLT-SCRAP", "enterprise", 2, 3, ["Quality", "L2"], "Scrap rate 1.9 % (worn insert)",
     lambda: _check_kpi("quality", "scrap_rate", 3, "insert"), None),
    ("RND-ECR", "enterprise", 3, 4.5, ["R&D", "Quality"], "R&D design change for the insert",
     lambda: _check_kpi("rd", "open_ecr", 4, "insert"), None),
    ("IT-PHISHING", "enterprise", 3, 4.5, ["IT"], "Phishing click rate 9 %",
     lambda: _check_kpi("it", "phishing_click_rate", 4), None),
    ("MKT-SPEND", "enterprise", 3, 4.5, ["Marketing"], "Campaign spend 26 % over budget",
     lambda: _check_kpi("marketing", "spend_vs_budget", 4), None),
    # --- Control Tower 4.1: the five newer copilots ---
    ("CYB-PHISH", "cyber", 1, 4, ["IT Security", "j.wagner"], "Phishing link clicked", lambda: _check_cyber("phish"), None),
    ("CYB-RANSOM", "cyber", 2, 4, ["IT Security", "SRV-PLAN01"], "Encryption on the planning server", lambda: _check_cyber("ransom"), None),
    ("CYB-BACKUP", "cyber", 0, 1, ["IT Security", "SRV-PLAN01"], "Planning server backup 9 days old", lambda: _check_cyber("backup"), None),
    ("CYB-L3STOP", "cyber", 3, 4.5, ["IT Security", "SRV-PLAN01"], "L3 stops 12 h (no plan)", lambda: _check_cyber("stop"), (_cyber_revenue, "revenue")),
    ("SCR-TYPHOON", "scrt", 0, 4.5, ["Supplier Risk", "Formosa Microparts"], "Typhoon stops Formosa Microparts", lambda: _check_scrt("typhoon"), None),
    ("SCR-GAP", "scrt", 3, 4.5, ["Supplier Risk", "C-12"], "C-12 gap: production would stop 10 days",
     lambda: _check_scrt("gap"), (lambda: -78_571.0, "revenue")),
    ("QSE-DRIFT", "qse", 0, 1, ["Quality Engineering", "L2"], "SPC: L2 cutting insert wearing", lambda: _check_qse("drift"), None),
    ("QSE-RECALL", "qse", 3, 4.5, ["Quality Engineering", "P-E"], "Recall of 450 housings", lambda: _check_qse("recall"), (lambda: -99_000.0, "cost")),
    ("SOP-L3JAN", "procs", 3, 4.5, ["S&OP", "L3", "Hartmann"], "L3 overloaded in January", lambda: _check_procs("sop"), None),
    ("PPL-L3NIGHT", "procs", 3, 4.5, ["People", "L3"], "L3 night shift: highest attrition risk", lambda: _check_procs("people"), None),
    ("P2P-DUP", "procs", 3, 4.5, ["Procure-to-Pay", "Lager AG"], "Duplicate Lager AG invoice caught", lambda: _check_procs("dup"), None),
    ("TRS-WEEK8", "treasury", 3, 4.5, ["Treasury", "Becker"], "Cash below the buffer in week 8",
     lambda: (lambda p: (bool(p.loc[p["week"] == 8, "below_buffer"].iloc[0]), f"week 8 closing {int(p.loc[p['week'] == 8, 'closing'].iloc[0]):,} EUR (buffer 300k)"))(
         __import__("treasury.analytics", fromlist=["plan"]).plan()), None),
    ("CSR-FISCHER", "csr", 3, 4.5, ["Service Resolution", "Fischer"], "Fischer asks why P-G is late again",
     lambda: (lambda h: ("rush order" in h["reply"], h["reply"][:90]))(__import__("csr.agent", fromlist=["handle"]).handle("CS-9201")), None),
    ("ESG-CLAIM", "esg", 3, 4.5, ["ESG Reporting"], "'100 % green' claim fails the audit",
     lambda: (lambda r: (not r[-1]["ok"], r[-1]["problem"]))(__import__("esg.analytics", fromlist=["audit"]).audit(
         __import__("esg.analytics", fromlist=["draft_report"]).draft_report())), None),
    ("O2C-LOSS", "o2c", 3, 4.5, ["Order-to-Cash"], "Rush order ORD-1077 lost money", _check_o2c, None),
    ("PAL-NORDLOG", "finance_logistics", 3, 4.5, ["Nordlog", "Weber"], "Nordlog keeps empty pallets",
     lambda: _check_pallets("Nordlog"), (lambda: -float(fin.pallet_accounts(4).set_index("partner").loc["Nordlog", "value_eur"]), "pallets")),
]

CHAINS = [
    Chain("becker", "Spare part backorder → M-05 breakdown → Becker stock-out → discount",
          ["INB-LAGER", "STK-SB12", "MNT-M05", "PLN-L2-W2", "STK-PE", "OUT-BECKER-W2", "SAL-BECKER", "FIN-BECKER", "TRS-WEEK8",
           "CTL-MAINT", "CTL-LOG", "RND-SLIP", "ENE-L2"],
          [("FIN-BECKER", "TRS-WEEK8", "146k EUR blocked by Becker pushes the cash forecast below the buffer in week 8"),
           ("INB-LAGER", "PLN-L2-W2", "the spare bearing set was on backorder, so the repair took 12 hours"),
           ("STK-SB12", "PLN-L2-W2", "no spare bearing set was kept in stock"),
           ("MNT-M05", "PLN-L2-W2", "the worn spindle bearing failed"),
           ("PLN-L2-W2", "STK-PE", "no P-E was produced, so P-E ran out"),
           ("STK-PE", "OUT-BECKER-W2", "Becker's orders were picked short"),
           ("OUT-BECKER-W2", "SAL-BECKER", "a 12 % compensation discount was granted"),
           ("OUT-BECKER-W2", "FIN-BECKER", "Becker blocked payments until the short deliveries are settled"),
           ("PLN-L2-W2", "CTL-MAINT", "express spare part and overtime for the repair"),
           ("OUT-BECKER-W2", "CTL-LOG", "express freight for the missing quantities"),
           ("PLN-L2-W2", "RND-SLIP", "two R&D engineers were pulled into the root-cause analysis"),
           ("PLN-L2-W2", "ENE-L2", "machines idled and ran hot during the restart")],
          [{"action": "Keep one spare spindle bearing set SB-12-SET for M-05 in stock", "owner": "maintenance", "project": "maintenance"},
           {"action": "Ask Lager AG for a corrective plan for SB-12-SET availability", "owner": "buyer", "project": "otif"},
           {"action": "Allocate available stock to key customers first during shortages", "owner": "customer service", "project": "otif"},
           {"action": "Confirm with Becker that the 12 % discount is one-time", "owner": "sales director", "project": "sales"}]),
    Chain("schulz", "Supplier truck breakdown → C-12 shortage → Schulz late → cheaper product mix",
          ["PRC-C12", "INB-KONTAKT", "STK-C12", "PLN-L1-W3", "OUT-SCHULZ-W3", "SAL-SCHULZ"],
          [("PRC-C12", "STK-C12", "with only one supplier there was no other source for C-12"),
           ("INB-KONTAKT", "STK-C12", "C-12 arrived 1-2 days late"),
           ("STK-C12", "PLN-L1-W3", "C-12 stock ran out at line L1"),
           ("PLN-L1-W3", "OUT-SCHULZ-W3", "P-B was produced late"),
           ("OUT-SCHULZ-W3", "SAL-SCHULZ", "Schulz switched part of P-B to the cheaper P-A")],
          [{"action": "Qualify a second supplier for C-12", "owner": "head of purchasing", "project": "enterprise"},
           {"action": "Raise C-12 safety stock from 1 to 2 days of demand", "owner": "logistics", "project": "plan_adherence"},
           {"action": "Agree a second delivery slot with Kontakt GmbH", "owner": "buyer", "project": "otif"},
           {"action": "Offer P-B to Schulz again now that it is available", "owner": "sales rep", "project": "sales"}]),
    Chain("fischer", "Campaign → rush order → line L3 busy → Fischer lost, overtime and a near miss",
          ["MKT-CAMPAIGN", "PLN-L3-W4", "OUT-FISCHER-W4", "CS-FISCHER", "SAL-FISCHER", "SAL-HARTMANN", "CTL-L3", "STK-PG",
           "HR-OVERTIME", "EHS-NEARMISS", "SOP-L3JAN", "PPL-L3NIGHT", "CSR-FISCHER"],
          [("MKT-CAMPAIGN", "PLN-L3-W4", "the campaign lead became a rush order that skipped planning"),
           ("PLN-L3-W4", "OUT-FISCHER-W4", "the rush order displaced Fischer's P-G"),
           ("OUT-FISCHER-W4", "CS-FISCHER", "Fischer complained, nobody called back for 6 days"),
           ("CS-FISCHER", "SAL-FISCHER", "Fischer moved P-G volume to a competitor"),
           ("PLN-L3-W4", "HR-OVERTIME", "night-shift overtime to squeeze in the rush order"),
           ("HR-OVERTIME", "EHS-NEARMISS", "a tired forklift driver nearly hit a colleague"),
           ("SAL-HARTMANN", "SOP-L3JAN", "the Hartmann project keeps L3 overloaded in January"),
           ("HR-OVERTIME", "PPL-L3NIGHT", "months of night-shift overtime raise the risk that people leave"),
           ("OUT-FISCHER-W4", "CSR-FISCHER", "the late delivery makes Fischer ask again; the agent explains the real cause"),
           ("PLN-L3-W4", "SAL-HARTMANN", "the rush order added P-H revenue"),
           ("PLN-L3-W4", "CTL-L3", "overtime to squeeze in the rush order"),
           ("SAL-FISCHER", "STK-PG", "P-G made for Fischer now sits in stock")],
          [{"action": "Route every rush order through production planning before the line changes", "owner": "production planner", "project": "plan_adherence"},
           {"action": "No forklift work after 10 hours on shift; cap overtime per person", "owner": "EHS manager", "project": "enterprise"},
           {"action": "Call back key-customer complaints within 24 hours", "owner": "customer service lead", "project": "enterprise"},
           {"action": "Reserve a 5 % daily capacity buffer for urgent orders", "owner": "production planner", "project": "plan_adherence"},
           {"action": "Sales director calls Fischer within one week", "owner": "sales director", "project": "sales"},
           {"action": "Do not plan future months with Hartmann's one-time rush revenue", "owner": "sales controller", "project": "sales"}]),
    Chain("quality", "Worn cutting insert → scrap on L2 → design change in R&D",
          ["QSE-DRIFT", "PLN-L2-W3", "QLT-SCRAP", "RND-ECR", "QSE-RECALL"],
          [("QSE-DRIFT", "PLN-L2-W3", "SPC showed the cutting insert wearing 14 days before bad parts"),
           ("QSE-DRIFT", "QSE-RECALL", "housings from the worn period fail in the field"),
           ("PLN-L2-W3", "QLT-SCRAP", "burrs on P-E housings, 210 parts scrapped"),
           ("QLT-SCRAP", "RND-ECR", "R&D opened a change request for a longer-life insert")],
          [{"action": "Fixed tool-change interval for cutting inserts", "owner": "quality manager", "project": "enterprise"},
           {"action": "Prioritise the insert design change", "owner": "head of R&D", "project": "enterprise"}]),
    Chain("cyber", "Phishing clicks -> ransomware on the planning server -> L3 stops (no recent backup)",
          ["IT-PHISHING", "CYB-PHISH", "CYB-RANSOM", "CYB-BACKUP", "CYB-L3STOP"],
          [("IT-PHISHING", "CYB-PHISH", "9 % of staff click phishing tests: one real phishing mail succeeded"),
           ("CYB-PHISH", "CYB-RANSOM", "the stolen login reached the planning server"),
           ("CYB-RANSOM", "CYB-L3STOP", "line L3 cannot run without its plan"),
           ("CYB-BACKUP", "CYB-L3STOP", "no recent backup: rebuild (12 h) instead of restore (4 h)")],
          [{"action": "Test the backup of every critical server daily", "owner": "IT manager", "project": "cyber"},
           {"action": "MFA on every admin account", "owner": "IT manager", "project": "cyber"},
           {"action": "Repeat the phishing training for all shifts", "owner": "IT manager", "project": "enterprise"}]),
    Chain("typhoon", "Single-source C-12 + typhoon at Kaohsiung -> a 10-day production gap ahead",
          ["PRC-C12", "SCR-TYPHOON", "SCR-GAP"],
          [("PRC-C12", "SCR-GAP", "with one supplier only, nobody else can deliver C-12"),
           ("SCR-TYPHOON", "SCR-GAP", "Formosa Microparts stopped production after the typhoon")],
          [{"action": "Buy 15 days of extra C-12 stock now", "owner": "head of purchasing", "project": "scrt"},
           {"action": "Qualify a second chip source", "owner": "head of purchasing", "project": "scrt"}]),
    Chain("ben", "Over-optimistic forecasts → too much P-B produced → cash tied up in stock",
          ["SAL-BEN", "STK-PB"],
          [("SAL-BEN", "STK-PB", "production followed the ~18 % too high forecasts")],
          [{"action": "Apply Ben's correction factor (×0.84) to the P-B production plan", "owner": "production planner", "project": "plan_adherence"},
           {"action": "Coach Ben to forecast only signed orders", "owner": "sales director", "project": "sales"},
           {"action": "Reduce P-B production until coverage is below 6 weeks", "owner": "production planner", "project": "finance_logistics"}]),
    Chain("nordlog", "A7 closure → Weber tours delayed → Nordlog keeps the empty pallets",
          ["OUT-WEBER-W3", "PAL-NORDLOG"],
          [("OUT-WEBER-W3", "PAL-NORDLOG", "on the delayed tours drivers did not take empty pallets back")],
          [{"action": "Send Nordlog a pallet balance confirmation and claim the open pallets", "owner": "logistics", "project": "finance_logistics"},
           {"action": "Check empty-pallet return on every delayed tour", "owner": "logistics", "project": "otif"}]),
]


@lru_cache(maxsize=1)
def events() -> dict[str, Event]:
    """Build every event and run its check once."""
    result = {}
    for event_id, specialist, stage, week, partners, title, check, impact in EVENT_SPECS:
        ok, evidence = check()
        amount, kind = (round(float(impact[0]()), 2), impact[1]) if impact else (0.0, "")
        result[event_id] = Event(event_id, specialist, stage, week, partners, title, amount, kind, evidence, bool(ok))
    return result


def chain(chain_id: str) -> Chain:
    return next(c for c in CHAINS if c.id == chain_id)


def chain_report(c: Chain) -> dict:
    """Everything about one chain, ready for the UI or a prompt."""
    evs = [events()[e] for e in c.event_ids]
    return {"id": c.id, "title": c.title, "verified": all(e.verified for e in evs),
            "events": [e.__dict__ for e in sorted(evs, key=lambda e: (e.stage, e.week))],
            "links": [{"cause": a, "effect": b, "how": how} for a, b, how in c.links],
            # impact_eur = revenue effect (as before); impacts = every money effect by kind
            "impact_eur": round(sum(e.impact_eur for e in evs if e.impact_kind == "revenue"), 2),
            "impacts": {kind: round(sum(e.impact_eur for e in evs if e.impact_kind == kind), 2)
                        for kind in ("revenue", "cost", "cash", "stock", "pallets") if any(e.impact_kind == kind for e in evs)},
            "actions": c.actions}


BROAD = {"L1", "L2", "L3"} | {spec["name"] for spec in DEPARTMENTS.values()} | {"IT Security", "Supplier Risk", "Quality Engineering",
         "Order-to-Cash", "Procure-to-Pay", "S&OP", "Service Desk", "People"}   # lines and departments


def chains_for(partners: list[str]) -> list[dict]:
    """
    Chains with an event about one of these partners.

    SPECIFICITY rule: machines, customers, suppliers and items are SPECIFIC; lines and
    departments are BROAD. If the question names something specific, chains that match
    only on a broad name are dropped. Example: "the M-05 breakdown on line 2" must not
    pull in the week-3 scrap chain just because that also happened on line 2.
    """
    wanted = set(partners)
    matches = {c.id: wanted & {p for e in c.event_ids for p in events()[e].partners} for c in CHAINS}
    specific = wanted - BROAD
    keep = [c for c in CHAINS if matches[c.id] and (not specific or matches[c.id] & specific)]
    return [chain_report(c) for c in keep]


def standalone_events_for(partners: list[str]) -> list[Event]:
    """Events about these partners that are NOT part of any chain."""
    in_chains = {e for c in CHAINS for e in c.event_ids}
    return [e for e in events().values() if e.id not in in_chains and set(partners) & set(e.partners)]


def specialists_for(partners: list[str]) -> list[str]:
    """Which specialists hold evidence about these partners (through chains and events)."""
    names = set()
    for c in chains_for(partners):
        names |= {e["specialist"] for e in c["events"]}
    names |= {e.specialist for e in standalone_events_for(partners)}
    return sorted(names)
