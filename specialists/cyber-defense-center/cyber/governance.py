"""
governance.py
=============
The management view: security health per area, NIST CSF coverage, and reporting deadlines.

1. HEALTH SCORE per security area (0-100, same traffic lights as the Werk Nord Control Tower):
       start at 100, subtract for every OPEN incident and every exposure that touches the area.
2. NIST CSF 2.0 COVERAGE: which of the 6 functions (Govern, Identify, Protect, Detect, Respond,
   Recover) this project covers, honestly including what is planned or out of scope.
3. DEADLINES: NIS2 and GDPR start a clock when an incident is detected. We show the countdown.
   The hours are in config.py and must be checked against the CURRENT rules before real use.
"""

import pandas as pd

from cyber import config
from cyber.correlation import incident_alerts, incidents
from cyber.detections import exposures
from cyber.data_generator import load

AREAS = {   # area key: (label, NIST CSF function it mainly belongs to)
    "email": ("Email and phishing", "Detect"), "identity": ("Identity and access", "Detect"),
    "endpoint": ("Endpoints", "Detect"), "network": ("Network", "Detect"), "ot": ("Factory / OT", "Detect"),
    "data_protection": ("Data protection", "Detect"), "third_party": ("Third parties", "Govern"),
    "privileged_access": ("Privileged access", "Protect"), "cloud": ("Cloud and SaaS", "Protect"),
    "email_auth": ("Email authentication", "Protect"), "awareness": ("People and awareness", "Protect"),
    "asset_inventory": ("Asset inventory", "Identify"), "supply_chain": ("Software supply chain", "Identify"),
    "backup": ("Backup and recovery", "Recover"),
}
INCIDENT_PENALTY = {"critical": 35, "high": 25, "medium": 15}
EXPOSURE_PENALTY = {"high": 20, "medium": 10}
DEMO_NOW = pd.Timestamp("2026-10-31 09:00")     # "now" in the demo story: Saturday morning after the attacks


def light(score: float) -> str:
    return "green" if score >= 85 else "amber" if score >= 65 else "red"


def area_health() -> pd.DataFrame:
    scores = {area: 100.0 for area in AREAS}
    for inc in incidents():
        if inc["status"] == "open":
            for area in inc["areas"]:
                if area in scores:
                    scores[area] -= INCIDENT_PENALTY[inc["severity"]]
    for exp in exposures():
        if exp["area"] in scores:
            scores[exp["area"]] -= EXPOSURE_PENALTY[exp["severity"]]
    rows = [{"area": a, "label": AREAS[a][0], "csf": AREAS[a][1], "score": max(0.0, s), "light": light(max(0.0, s))}
            for a, s in scores.items()]
    return pd.DataFrame(rows)


def overall_health() -> float:
    return round(float(area_health()["score"].mean()), 1)


# ---------------------------------------------------------------------------
# NIST CSF 2.0 coverage (honest: implemented, planned for release 2, or out of scope)
# ---------------------------------------------------------------------------
CAPABILITIES = [
    ("Govern", "Cyber risk in euros (Monte Carlo)", "implemented"), ("Govern", "Approval roles", "implemented"),
    ("Govern", "Third-party access rules", "implemented"), ("Govern", "Security policies", "out of scope"),
    ("Identify", "Asset inventory and shadow IT", "implemented"), ("Identify", "Software supply chain (SBOM)", "implemented"),
    ("Identify", "Attack paths and blast radius", "implemented"), ("Identify", "Data classification", "planned"),
    ("Protect", "Privileged access", "implemented"), ("Protect", "Cloud and SaaS settings", "implemented"),
    ("Protect", "Email authentication", "implemented"), ("Protect", "Awareness", "implemented"),
    ("Protect", "Physical security", "out of scope"),
    ("Detect", "Rules for 9 log sources", "implemented"), ("Detect", "ML anomaly detection", "implemented"),
    ("Detect", "Honeytokens", "implemented"), ("Detect", "Risk-based alerting", "implemented"),
    ("Detect", "Natural-language threat hunting", "planned"), ("Detect", "DDoS detection", "out of scope"),
    ("Respond", "Incident correlation and ATT&CK", "implemented"), ("Respond", "Swarm investigation", "implemented"),
    ("Respond", "Containment what-if with approval", "implemented"), ("Respond", "NIS2 and GDPR deadlines", "implemented"),
    ("Respond", "Tabletop exercises", "planned"),
    ("Recover", "Backup status and restore time", "implemented"), ("Recover", "Lessons learned memory", "implemented"),
    ("Recover", "Self-improving detections", "planned"),
]


def csf_coverage() -> pd.DataFrame:
    return pd.DataFrame(CAPABILITIES, columns=["function", "capability", "status"])


# ---------------------------------------------------------------------------
# Reporting deadlines
# ---------------------------------------------------------------------------
def deadlines(now: pd.Timestamp = DEMO_NOW) -> list[dict]:
    rows = []
    for inc in incidents():
        if inc["status"] != "open":
            continue
        detected = inc["start"]
        personal = "data_protection" in inc["areas"] and bool(load("data_access").query("action == 'export'")["personal_data"].any())
        clocks = []
        if inc["severity"] == "critical":                    # disrupts operations: treated as a significant incident
            clocks += [("NIS2 early warning", config.NIS2_EARLY_WARNING_HOURS), ("NIS2 notification", config.NIS2_NOTIFICATION_HOURS)]
        if personal:
            clocks.append(("GDPR notification", config.GDPR_NOTIFICATION_HOURS))
        for name, hours in clocks:
            due = detected + pd.Timedelta(hours=hours)
            left = (due - now).total_seconds() / 3600
            rows.append({"incident": inc["incident_id"], "report": name, "due": due, "hours_left": round(left, 1),
                         "status": "overdue" if left < 0 else "due soon" if left < 12 else "on track"})
    return rows


def mttd_mttr() -> pd.DataFrame:
    """Mean time to detect (first alert after the first malicious event) and a simulated time to respond."""
    rows = []
    for inc in incidents():
        if inc["status"] != "open":
            continue
        alerts = incident_alerts(inc["incident_id"])
        detect_minutes = max(1, int((alerts["time"].iloc[min(1, len(alerts) - 1)] - alerts["time"].iloc[0]).total_seconds() / 60))
        rows.append({"incident": inc["incident_id"], "mttd_min": detect_minutes,
                     "mttr_min": detect_minutes + 45 + 15 * len(alerts)})   # simulated response effort per alert
    return pd.DataFrame(rows)
