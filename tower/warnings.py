"""
warnings.py
===========
EARLY WARNINGS: rules that look at TRENDS, so problems show up before they hit the KPIs.
Each rule is code (no AI) and reports WHEN it would first have fired ("first signal"),
so you can see how much warning it would have given.

    W-MACHINE   a machine is in warning and its trend reaches critical within days
    W-SPARE     a critical spare part is below its minimum stock
    W-CUSTOMER  a customer is at least 2 % below budget 3 months in a row, even if no month crosses the 5 % rule
    W-PAYER     a customer pays later every month
    W-DSO       DSO rises 3 weeks in a row
    W-SUPPLIER  a supplier fails on the same weekday 3+ weeks in a row
    W-STOCK     stock coverage rises every week and is already above 6 weeks
    W-PALLETS   open pallets of a carrier grow by 20+ in one week
    W-FORECAST  a sales rep's forecast is on the same side of actual 8+ months in a row
    W-DEPT      a business-function KPI is in the red, or falling two weeks in a row (9 departments)
"""

import threading
from dataclasses import asdict, dataclass

from tower.specialists import MACHINES, analyze_machine, ent, fin, get_sensors, otif_kpis, sales_analytics

SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}


@dataclass
class Warning:
    rule: str
    area: str
    severity: str          # high | medium | low
    subject: str
    title: str
    evidence: str
    first_signal: str      # when the rule would first have fired
    action: str
    owner: str


def _machine_warnings() -> list[Warning]:
    """Replay the maintenance data day by day; report the first warning day and the failure day."""
    result = []
    sensors = get_sensors()
    for machine in MACHINES:
        days = {d: analyze_machine(sensors, machine, up_to_day=d) for d in range(8, 31)}
        first_warning = next((d for d, f in days.items() if f.severity != "normal"), None)
        first_critical = next((d for d, f in days.items() if f.severity == "critical"), None)
        if first_warning is None:
            continue
        f = days[30]
        lead = f"{first_critical - first_warning} days before it turned critical" if first_critical else "not critical yet"
        result.append(Warning("W-MACHINE", "machines", "high" if f.severity == "critical" else "medium", machine,
                              f"{machine} heading for failure ({f.suspected_fault.replace('_', ' ')})",
                              f"{f.main_sensor} |z| = {f.max_abs_z}, trend {next(r.trend_per_day for r in f.readings if r.sensor == f.main_sensor):+.3f} per day",
                              f"day {first_warning} ({lead})", "Plan the repair before the next production peak", "maintenance"))
    return result


def _spare_warnings() -> list[Warning]:
    result = []
    for week in fin.config.WEEKS:
        stock = fin.stock_status(week)
        for row in stock[stock["status"] == "below_minimum"].to_dict("records"):
            if not any(w.subject == row["item"] for w in result):
                result.append(Warning("W-SPARE", "stock", "high", row["item"], f"No spare {row['item']} in stock",
                                      f"{row['on_hand']} on hand, minimum {row['min_stock']}, lead time {row['lead_time_weeks']} weeks",
                                      f"week {week}", "Order the spare part now and keep the minimum stock", "maintenance"))
    return result


def _customer_warnings() -> list[Warning]:
    result = []
    months = sales_analytics.months()
    for customer in sales_analytics.customers():
        values = [sales_analytics.customer_variance(customer, m)["var_pct"] for m in months]
        for end in range(3, len(values) + 1):
            # -2 %, not 0 %: tiny random dips (like -0.2 %) are noise, not a trend
            if all(v <= -2.0 for v in values[end - 3:end]) and all(
                    sales_analytics.customer_variance(customer, m)["status"] == "on_budget" for m in months[end - 3:end]):
                result.append(Warning("W-CUSTOMER", "sales", "medium", customer, f"{customer} slowly slipping below budget",
                                      "monthly variance " + ", ".join(f"{v:+.1f} %" for v in values[end - 3:]),
                                      f"{sales_analytics.month_name(months[end - 1])} (before any month crossed the 5 % rule)",
                                      "Sales director call to understand the trend", "sales director"))
                break
    return result


def _payer_warnings() -> list[Warning]:
    result = []
    for payer in fin.late_payers():
        if payer["rising"]:
            months = list(payer["days_late_by_month"])
            result.append(Warning("W-PAYER", "finance", "medium", payer["customer"], f"{payer['customer']} pays later every month",
                                  "days late: " + ", ".join(f"{m} {v:+.0f}" for m, v in payer["days_late_by_month"].items()),
                                  f"{months[2]} (third month in a row)", "Credit check and a payment reminder call", "finance"))
    return result


def _dso_warnings() -> list[Warning]:
    dso = fin.dso_series()["dso_days"].tolist()
    for end in range(3, len(dso) + 1):
        if dso[end - 3] < dso[end - 2] < dso[end - 1]:
            return [Warning("W-DSO", "finance", "medium", "DSO", "DSO rising week after week",
                            " → ".join(f"{d}" for d in dso) + " days", f"week {end}",
                            "Review the overdue list and disputed invoices", "finance")]
    return []


def _supplier_warnings() -> list[Warning]:
    result = []
    for supplier, fact in otif_kpis.detect_recurring_patterns():
        if supplier in otif_kpis.suppliers():
            result.append(Warning("W-SUPPLIER", "deliveries", "medium", supplier, f"{supplier}: recurring failures",
                                  fact, "week 3 (third failure on the same weekday)", "Ask for a root-cause analysis", "buyer"))
    return result


def _stock_trend_warnings() -> list[Warning]:
    result = []
    cover = fin.coverage_matrix()
    types = fin.stock_status(1).set_index("item")["type"]
    for item, row in cover.iterrows():
        if types[item] == "spare part":
            continue
        values = row.tolist()
        for end in range(2, len(values) + 1):
            if values[end - 2] < values[end - 1] and values[end - 1] > 6 and all(b >= a for a, b in zip(values, values[1:end])):
                result.append(Warning("W-STOCK", "stock", "medium", item, f"{item} stock building up",
                                      "coverage " + " → ".join(f"{v}" for v in values) + " weeks",
                                      f"week {end}", "Slow down production of this item", "production planner"))
                break
    return result


def _pallet_warnings() -> list[Warning]:
    result = []
    series = fin.pallet_series()
    for carrier, part in series.groupby("partner"):
        balances = part.sort_values("week")["balance"].tolist()
        for i in range(1, len(balances)):
            if balances[i] - balances[i - 1] >= 20:
                result.append(Warning("W-PALLETS", "pallets", "medium", carrier, f"{carrier} not returning empty pallets",
                                      "open pallets " + " → ".join(map(str, balances)), f"week {i + 1}",
                                      "Ask the carrier for the empties on the next tour", "logistics"))
                break
    return result


def _forecast_warnings() -> list[Warning]:
    result = []
    for rep, fact in sales_analytics.detect_recurring_patterns():
        if rep in sales_analytics.reps():
            result.append(Warning("W-FORECAST", "sales", "low", rep, f"{rep}'s forecasts are systematically off",
                                  fact, "after 8 months", "Apply the correction factor and coach", "sales director"))
    return result


def _department_warnings() -> list[Warning]:
    """The 9 business functions: KPI in the red, or falling two weeks in a row (Business Functions copilot)."""
    return [Warning("W-DEPT", w["department"], w["severity"], f"{w['department']}:{w['kpi']}", f"{w['name']}: {w['label']}",
                    w["values"] + f" (target {w['target']})", f"week {w['first_signal_week']} ({w['rule']})", w["action"], w["owner"])
            for w in ent.warnings()]


def _new_copilot_warnings() -> list[Warning]:
    """Control Tower 4.1: one warning per serious signal from the five newer copilots."""
    from cyber.correlation import incidents
    from o2c import analytics as o2c
    from procs import analytics as procs
    from qse import spc
    from scrt.risk_scores import supplier_scores
    found = []
    for i in incidents():
        if i["status"] == "open" and i["severity"] == "critical":
            found.append(Warning("W-CYBER", "it_security", "high", i["incident_id"], f"Open critical incident: {i['title']}",
                                 ", ".join(i["tactics"]), f"{i['start']:%a %d %b}", "Contain with the right approver", "CISO"))
    red = supplier_scores().query("light == 'red'")
    found.append(Warning("W-SUPPLIER-RISK", "supplier_risk", "medium", "network", f"{len(red)} suppliers in the red",
                         ", ".join(red["name"].head(4)), "today", "Review time to survive vs time to recover", "head of purchasing"))
    s = spc.first_signal()
    found.append(Warning("W-SPC", "quality_eng", "medium", "L2 bore", "SPC run rule: L2 bore drifting",
                         f"trend from day {s['first_trend_day']}, first bad part day {s['first_out_of_tolerance_day']}",
                         f"day {s['first_trend_day']} ({s['days_of_warning']} days early)", "Change the cutting insert", "quality engineer"))
    if len(o2c.leakage()):
        found.append(Warning("W-LEAKAGE", "order_to_cash", "medium", "discounts", f"{len(o2c.leakage())} discounts above policy without approval",
                             f"{o2c.leakage()['leakage_eur'].sum():,.0f} EUR", "October", "Enforce the discount approval", "sales director"))
    blocked = procs.three_way_match().query("status == 'duplicate'")
    if len(blocked):
        found.append(Warning("W-P2P", "p2p", "high", "duplicate invoice", "Duplicate supplier invoice in the payment run",
                             f"{blocked['invoice'].iloc[0]} ({blocked['at_risk_eur'].sum():,.0f} EUR)", "before payment", "Block the duplicate", "accounts payable"))
    for r in procs.sop_plan().query("overload").itertuples():
        found.append(Warning("W-SOP", "sop", "medium", f"{r.line} {r.month}", f"{r.line} overloaded in {r.month}",
                             f"{r.utilisation_pct} % of capacity", "3 months ahead", "Add a shift or move volume", "production planner"))
    from esg import analytics as es
    from treasury import analytics as tr
    p = tr.plan()
    if p["below_buffer"].any():
        week = int(p[p["below_buffer"]]["week"].min())
        found.append(Warning("W-CASH", "treasury", "high", f"week {week}", f"Cash below the buffer in week {week}",
                             f"closing {int(p.loc[p['week'] == week, 'closing'].iloc[0]):,} EUR (buffer 300k)", f"{week} weeks ahead",
                             "Draw on the credit line or move the machine", "CFO"))
    if not es.audit(es.draft_report())[-1]["ok"]:
        found.append(Warning("W-ESG", "esg_reporting", "medium", "green claim", "A sustainability claim fails the audit",
                             "certificates cover only January-June", "before publishing", "Withdraw the claim", "sustainability manager"))
    from legal import analytics as lg
    from plm import analytics as pl
    from strategy import analytics as sg
    from tax import analytics as tx
    for r in lg.review().itertuples():
        if "days) or it renews" in r.flags:
            found.append(Warning("W-LEGAL", "legal", "high", r.counterparty, f"Contract with {r.counterparty} renews automatically soon",
                                 r.flags, "before the notice deadline", "Cancel or renegotiate", "legal counsel"))
    wrong = tx.vat_check().query("not ok")
    if len(wrong):
        found.append(Warning("W-TAX", "tax", "high", "VAT", f"{len(wrong)} invoices with the wrong VAT treatment",
                             ", ".join(wrong["customer"]), "before the October return", "Correct the invoices", "tax manager"))
    for r in pl.changes().query("stuck").itertuples():
        found.append(Warning("W-ECR", "engineering", "medium", r.ecr, f"Design change {r.ecr} stuck for {r.days_in_stage} days",
                             r.title, f"since {r.stage_since}", "Decide on the change", "engineering lead"))
    off = sg.progress().query("status == 'off track'")
    if len(off):
        found.append(Warning("W-OKR", "strategy", "medium", "OKRs", f"{len(off)} key results off track",
                             ", ".join(off["key_result"]), "end of October", "Review in the management meeting", "CEO"))
    team = procs.attrition_by_team().iloc[0]
    found.append(Warning("W-PEOPLE", "people", "medium", team["team"], f"Attrition risk highest in {team['team']}",
                         f"average risk {team['avg_risk']}, overtime {team['overtime']} h/month", "today", "Reduce overtime, talk to the team", "HR manager"))
    return found


RULES = [_new_copilot_warnings, _department_warnings, _machine_warnings, _spare_warnings, _customer_warnings, _payer_warnings, _dso_warnings,
         _supplier_warnings, _stock_trend_warnings, _pallet_warnings, _forecast_warnings]


_WARNINGS_LOCK = threading.Lock()
_WARNINGS_CACHE: list = []


def all_warnings() -> list[dict]:
    """Every warning, computed ONCE. The company review's 27 parallel department workers each asked for all warnings;
    without the cache and lock that was 27 full runs of every rule at the same time."""
    with _WARNINGS_LOCK:
        if not _WARNINGS_CACHE:
            warnings = [w for rule in RULES for w in rule()]
            _WARNINGS_CACHE.extend(asdict(w) for w in sorted(warnings, key=lambda w: (SEVERITY_ORDER[w.severity], w.area, w.subject)))
        return [dict(w) for w in _WARNINGS_CACHE]
