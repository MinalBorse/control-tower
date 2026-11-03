"""
impact.py
=========
WHAT DOES AN INCIDENT COST, AND WHAT DOES THE RESPONSE COST?

WHY in euros?
    "Severity: critical" means little to a plant manager. "Line L3 stops for 12 hours, about
    40,500 EUR of production" is something they can weigh against the cost of a response.

Two calculations, both code only:
    business_impact(incident)   -> production hours, units and revenue at risk
    containment_options(...)    -> each possible response: its own cost, the risk left over,
                                   and the role allowed to approve it (the "containment what-if")

The production figures come from the Werk Nord Plan Adherence and Sales copilots (see config).
Every other money figure is an ASSUMPTION written next to it, so a reviewer can change it.
"""

from cyber import config
from cyber.correlation import incident
from cyber.data_generator import load

OFFICE_HOURLY_COST_EUR = 60          # assumption: cost of one office worker unable to work for an hour
RECORD_HANDLING_COST_EUR = 2         # assumption: legal review, notification and support per affected record
L2_UNITS_PER_HOUR = 40               # line L2 (M-05 is on L2): about 3,000 units per 75-hour week


def _restore_hours(server: str) -> int:
    """A clean restore takes 4 hours; without a recent backup the server must be rebuilt (+8 hours)."""
    backups = load("backups").set_index("asset")["last_success_days"]
    return 4 + (8 if backups.get(server, 0) > 2 else 0)


def business_impact(incident_id: str) -> dict:
    inc = incident(incident_id)
    areas, entities = set(inc["areas"]), set(inc["entities"])
    if "SRV-PLAN01" in entities and "Impact" in inc["tactics"]:
        hours = _restore_hours("SRV-PLAN01")                   # line L3 cannot run without its plan
        units = hours * config.L3_UNITS_PER_HOUR
        return {"what": "Line L3 stops while the planning server is restored", "production_hours": hours,
                "units": units, "revenue_at_risk_eur": units * config.AVERAGE_REVENUE_PER_UNIT_EUR,
                "note": f"Restore {hours} h: the last good backup of SRV-PLAN01 is too old, so it must be rebuilt"}
    if "ot" in areas:
        hours = 3                                              # M-05 must be stopped and every setpoint checked
        units = hours * L2_UNITS_PER_HOUR
        return {"what": "M-05 stopped for an inspection of its controller", "production_hours": hours, "units": units,
                "revenue_at_risk_eur": units * config.AVERAGE_REVENUE_PER_UNIT_EUR,
                "note": "Parts made after the changed setpoint must be checked for quality"}
    if "data_protection" in areas:
        records = int(load("data_access").query("action == 'export'")["records"].sum())
        return {"what": "Customer personal data left the company", "production_hours": 0, "units": 0,
                "revenue_at_risk_eur": records * RECORD_HANDLING_COST_EUR,
                "note": f"{records:,} records x {RECORD_HANDLING_COST_EUR} EUR handling cost (assumption); "
                        "possible GDPR consequences are not included"}
    return {"what": "No business impact", "production_hours": 0, "units": 0, "revenue_at_risk_eur": 0, "note": ""}


OPTIONS = {
    # incident kind: [(action, impact level, cost function, risk left over)]
    "planning": [
        ("Isolate laptop LT-117 and reset j.wagner's password", "low", lambda: 8 * OFFICE_HOURLY_COST_EUR, "high"),
        ("Isolate the planning server SRV-PLAN01", "high",
         lambda: 4 * config.L3_UNITS_PER_HOUR * config.AVERAGE_REVENUE_PER_UNIT_EUR, "low"),
        # The whole office also loses ERP and CRM: assumption 2,000 EUR per hour of stopped order handling.
        ("Isolate the whole office network", "critical", lambda: 13 * 8 * OFFICE_HOURLY_COST_EUR + 8 * 2000, "low"),
    ],
    "ot": [
        ("Disable the supplier account ext_lager_service", "low", lambda: 0, "medium"),
        ("Disconnect engineering workstation EWS-02", "medium", lambda: 4 * OFFICE_HOURLY_COST_EUR, "low"),
        ("Stop M-05 and inspect the controller", "high", lambda: 3 * L2_UNITS_PER_HOUR * config.AVERAGE_REVENUE_PER_UNIT_EUR, "low"),
    ],
    "data": [
        ("Disable t.becker's account and revoke cloud sessions", "medium", lambda: 0, "low"),
        ("Ask the personal-cloud provider to remove the files (legal)", "low", lambda: 500, "medium"),
    ],
}


def containment_options(incident_id: str) -> list[dict]:
    """Every response option with its cost, the risk left over and who may approve it."""
    inc = incident(incident_id)
    kind = ("planning" if "SRV-PLAN01" in inc["entities"] else "ot" if "ot" in inc["areas"]
            else "data" if "data_protection" in inc["areas"] else None)
    return [{"action": action, "impact": level, "cost_eur": round(cost()), "residual_risk": residual,
             "approver": config.APPROVER_BY_IMPACT[level]} for action, level, cost, residual in OPTIONS.get(kind, [])]
