"""
detections.py
=============
Turns raw logs into ALERTS, and posture tables into EXPOSURES. Code only, no AI.

WHY code and not the LLM?
    Detection must be fast, cheap, repeatable and testable on millions of log lines.
    An LLM is slow and costs money per call, and it can miss or invent things.
    So code detects; the agents later EXPLAIN and INVESTIGATE (see agents.py).

Every rule is written like a SIGMA rule (the open standard SOCs use to share detections):
    an id, a title, a security area, a MITRE ATT&CK mapping, and risk points.

Three kinds of checks:
    1. RULES       -> alerts about something that HAPPENED (a login, a command, a download)
    2. ML          -> an Isolation Forest flags logins that look unusual compared with all others
    3. POSTURE     -> exposures: weaknesses that COULD be used (no MFA, public share, old backup)
"""

from functools import lru_cache

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest     # unsupervised anomaly detection (no labels needed)

from cyber import config
from cyber.data_generator import HONEYTOKEN, USERS, load

# ---------------------------------------------------------------------------
# The rule catalogue (what each rule means). Detection logic is in the functions below.
# tactic / technique follow MITRE ATT&CK (Enterprise), OT-01 the ATT&CK for ICS matrix.
# "always_open": the rule is serious enough to open an incident on its own.
# ---------------------------------------------------------------------------
RULES = {
    "EMAIL-01": ("email", "Mail from a lookalike domain", "Initial Access", "Phishing", "T1566", 30, False),
    "EMAIL-02": ("email", "Link clicked in a suspicious mail", "Execution", "User Execution", "T1204", 30, False),
    "ID-01": ("identity", "Impossible travel between two logins", "Initial Access", "Valid Accounts", "T1078", 40, True),
    "ID-02": ("identity", "MFA fatigue: many denied pushes, then approved", "Credential Access",
              "Multi-Factor Authentication Request Generation", "T1621", 40, False),
    "ID-03": ("identity", "Honeytoken account used", "Credential Access", "Valid Accounts", "T1078", 100, True),
    "ID-04": ("third_party", "Supplier login outside the agreed hours", "Initial Access", "External Remote Services",
              "T1133", 40, False),
    "ID-05": ("identity", "Failed login with an unknown user name", "Credential Access", "Brute Force", "T1110", 10, False),
    "END-01": ("endpoint", "Mail program started a hidden script", "Execution", "PowerShell", "T1059.001", 50, False),
    "END-02": ("endpoint", "Thousands of files changed in minutes", "Impact", "Data Encrypted for Impact", "T1486", 100, True),
    "NET-01": ("network", "Laptop opened a server's admin share", "Lateral Movement", "SMB/Windows Admin Shares",
               "T1021.002", 40, False),
    "NET-02": ("data_protection", "Large upload to the internet", "Exfiltration", "Exfiltration Over Web Service",
               "T1567", 50, True),
    "OT-01": ("ot", "Write command to a machine controller outside the maintenance window", "Impair Process Control",
              "Unauthorized Command Message", "T0855", 80, True),
    "DATA-01": ("data_protection", "Large export of personal data", "Collection", "Data from Information Repositories",
                "T1213", 60, False),
    "PRIV-02": ("privileged_access", "Privilege change outside working hours", "Persistence", "Account Manipulation",
                "T1098", 40, True),
    "ML-01": ("identity", "Machine learning: unusual login", "Initial Access", "Valid Accounts", "T1078", 20, False),
}

# Synthetic threat-intelligence feed: indicators seen in other attacks (public feeds look like this).
THREAT_INTEL = {"werknord-billing.com": "Lookalike domain reported in an invoice-phishing campaign (synthetic feed)",
                "personal-cloud.example": "Consumer file-sharing service, often used for data theft (synthetic feed)"}

DEVICE_OWNER = {laptop: user for user, (dept, laptop) in USERS.items()}   # LT-117 -> j.wagner


def _alert(rule: str, time, entity: str, evidence: str, device: str = "", extra_points: int = 0) -> dict:
    """Build one alert row in ONE shape, so every later step can rely on the same columns."""
    area, title, tactic, technique, technique_id, points, always_open = RULES[rule]
    return {"rule": rule, "area": area, "title": title, "time": pd.Timestamp(time), "entity": entity,
            "device": device, "points": points + extra_points, "always_open": always_open, "tactic": tactic,
            "technique": technique, "technique_id": technique_id, "evidence": evidence}


def _km(lat1, lon1, lat2, lon2) -> float:
    """Distance between two points on Earth (haversine formula). Needed for impossible travel."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return float(6371 * 2 * np.arcsin(np.sqrt(a)))     # 6371 km = Earth's radius


# ===========================================================================
# 1. RULES
# ===========================================================================
def email_rules() -> list[dict]:
    alerts = []
    for row in load("emails").itertuples():
        # A domain that CONTAINS our name but is not our domain = lookalike (e.g. werknord-billing.com).
        if "werknord" in row.sender_domain and row.sender_domain != "werknord.de":
            intel = THREAT_INTEL.get(row.sender_domain, "")
            alerts.append(_alert("EMAIL-01", row.time, row.recipient, f"From {row.sender}. {intel}"))
            if row.link_clicked:
                alerts.append(_alert("EMAIL-02", row.time + pd.Timedelta(minutes=2), row.recipient,
                                     # The FULL subject is kept: shortening it could cut an injection in half
                                     # and hide it from the guard. It is fenced as untrusted data later.
                                     f"Clicked the link in '{row.subject}' (attachment {row.attachment})"))
    return alerts


def identity_rules() -> list[dict]:
    logins = load("logins")
    alerts = []
    # --- ID-01 impossible travel: two SUCCESSFUL logins too far apart for the time between them.
    ok = logins[logins["result"] == "success"]
    for user, rows in ok.groupby("user"):
        rows = rows.sort_values("time").to_dict("records")
        for a, b in zip(rows, rows[1:]):
            hours = (b["time"] - a["time"]).total_seconds() / 3600
            km = _km(a["lat"], a["lon"], b["lat"], b["lon"])
            if km > 500 and hours > 0 and km / hours > 900:          # faster than a plane = impossible
                alerts.append(_alert("ID-01", b["time"], user, f"{a['city']} -> {b['city']}: {km:,.0f} km in "
                                     f"{hours * 60:.0f} minutes ({km / hours:,.0f} km/h)", device=b["device"]))
    # --- ID-02 MFA fatigue: 5+ denied pushes within 10 minutes, then an approved one.
    for user, rows in logins.groupby("user"):
        denied = rows[rows["mfa"] == "push_denied"]["time"].sort_values().tolist()
        for i in range(len(denied) - 4):
            if denied[i + 4] - denied[i] <= pd.Timedelta(minutes=10):
                later = rows[(rows["mfa"] == "push_approved") & (rows["time"] > denied[i + 4])
                             & (rows["time"] <= denied[i + 4] + pd.Timedelta(minutes=10))]
                if len(later):
                    alerts.append(_alert("ID-02", later["time"].iloc[0], user,
                                         f"{len([d for d in denied if d >= denied[i]])} denied pushes, approved at "
                                         f"{later['time'].iloc[0]:%H:%M} from {later['city'].iloc[0]}"))
                break
    for row in logins.itertuples():
        # --- ID-03 honeytoken: this account exists only as bait. ANY use = an attacker.
        if row.user == HONEYTOKEN:
            alerts.append(_alert("ID-03", row.time, DEVICE_OWNER.get(row.device, row.device),
                                 f"Bait account '{HONEYTOKEN}' tried from {row.device}", device=row.device))
        # --- ID-04 supplier account outside the agreed window (weekdays 08:00-17:00).
        if row.user.startswith("ext_") and (row.time.hour < 8 or row.time.hour >= 17 or row.time.weekday() >= 5):
            alerts.append(_alert("ID-04", row.time, row.user, f"{row.source} login at {row.time:%a %H:%M} from "
                                 f"{row.city}" + (", no MFA" if row.mfa == "none" else ""), device=row.device))
        # --- ID-05 failed login with a user name we do not know (guessing, or garbage like an injection).
        if row.result == "fail" and row.user not in USERS and row.user != HONEYTOKEN:
            alerts.append(_alert("ID-05", row.time, "unknown user", f"Unknown user name tried via {row.source}",
                                 device=row.device))
        # --- PRIV-02 privilege change at night or at the weekend.
        if row.privilege_change and (row.time.weekday() >= 5 or not 7 <= row.time.hour < 19):
            alerts.append(_alert("PRIV-02", row.time, row.user, f"Privilege change on {row.time:%a %H:%M}",
                                 device=row.device))
    return alerts


def endpoint_rules() -> list[dict]:
    alerts = []
    for row in load("endpoint").itertuples():
        # A mail program should never start a script interpreter with a hidden (encoded) command.
        if row.parent_process == "outlook.exe" and row.process == "powershell.exe" and row.encoded:
            alerts.append(_alert("END-01", row.time, row.user, f"{row.parent_process} -> {row.process} (encoded)",
                                 device=row.device))
        # Thousands of changed files in one burst = encryption-like behaviour.
        if row.files_changed >= 1000:
            alerts.append(_alert("END-02", row.time, row.user, f"{row.files_changed:,} files changed on {row.device}",
                                 device=row.device))
    return alerts


def network_rules() -> list[dict]:
    alerts = []
    for row in load("network").itertuples():
        # Laptops have no reason to open a server's ADMIN share: classic lateral movement.
        if row.service == "admin share" and row.src.startswith("LT-"):
            alerts.append(_alert("NET-01", row.time, DEVICE_OWNER.get(row.src, row.src),
                                 f"{row.src} -> {row.dst} ({row.service})", device=row.dst))
        # More than 1 GB to the internet in one go: could be data theft (or a backup: the challenger checks).
        if row.dst_zone == "internet" and row.mb > 1000:
            intel = THREAT_INTEL.get(row.dst, "")
            alerts.append(_alert("NET-02", row.time, DEVICE_OWNER.get(row.src, row.src),
                                 f"{row.mb:,.0f} MB from {row.src} to {row.dst}. {intel}", device=row.src))
    return alerts


def ot_rules() -> list[dict]:
    alerts = []
    for row in load("ot_commands").itertuples():
        # Reading a controller is harmless; WRITING to it outside the window can change how a machine runs.
        if row.command.startswith("write") and not row.in_window:
            alerts.append(_alert("OT-01", row.time, row.user, f"'{row.command}' to {row.controller} from {row.src} "
                                 f"at {row.time:%a %H:%M}", device=row.controller))
    return alerts


def data_rules() -> list[dict]:
    alerts = []
    leavers = set(load("hr_notices")["user"])                 # people who have resigned
    for row in load("data_access").itertuples():
        if row.action == "export" and row.personal_data and row.records > 5000:
            leaving = row.user in leavers
            alerts.append(_alert("DATA-01", row.time, row.user, f"Exported {row.records:,} customer records "
                                 f"({row.mb:,.0f} MB) from {row.system}" + (". User has resigned." if leaving else ""),
                                 extra_points=30 if leaving else 0))   # resigned = more risk points
    return alerts


# ===========================================================================
# 2. MACHINE LEARNING: unusual logins (Isolation Forest)
# ===========================================================================
def ml_login_alerts(contamination: float = 0.12) -> list[dict]:
    """
    WHY ML next to rules? Rules only find what we thought of. An anomaly model learns what
    "normal" looks like and flags what is different, even without a rule for it.
    WHY Isolation Forest? It needs no labelled attacks (we rarely have them) and is fast.

    contamination = the share of logins we expect to be unusual. The first version used 3 % and
    MISSED the attacker: six almost identical denied MFA pushes look "normal" to each other
    (called MASKING). 12 % plus a "first time in this city" feature fixes it (see the README).
    """
    logins = load("logins").sort_values("time").reset_index(drop=True)
    seen = set()
    first_city = []
    for row in logins.itertuples():                                      # has this user been in this city before?
        first_city.append(int((row.user, row.city) not in seen))
        seen.add((row.user, row.city))
    features = pd.DataFrame({
        "hour": logins["time"].dt.hour + logins["time"].dt.minute / 60,   # time of day
        "foreign": (logins["country"] != "DE").astype(int),               # outside Germany?
        "first_city": first_city,                                         # new place for this user
        "failed": (logins["result"] == "fail").astype(int),
        "mfa_denied": (logins["mfa"] == "push_denied").astype(int),
        "cloud": (logins["source"] == "cloud").astype(int),
    })
    model = IsolationForest(contamination=contamination, random_state=7).fit(features)
    logins["score"] = -model.score_samples(features)                     # higher = more unusual
    flagged = logins[model.predict(features) == -1]
    alerts, done = [], set()
    for row in flagged.sort_values("score", ascending=False).itertuples():
        key = (row.user, row.time.date())
        if row.user in USERS and key not in done:                         # one ML alert per user per day
            done.add(key)
            alerts.append(_alert("ML-01", row.time, row.user, f"Unusual login from {row.city} -> {row.city}: "
                                 f"anomaly score {row.score:.2f}", device=row.device))
    return alerts


# ===========================================================================
# 3. POSTURE: exposures that make attacks possible (Identify + Protect in NIST CSF)
# ===========================================================================
ZONE_EXPOSURE = {"dmz": 1.0, "factory": 0.8, "server": 0.7, "office": 0.5}   # how reachable a zone is from outside


def exposures() -> list[dict]:
    rows = []

    def add(check, area, title, subject, severity, detail, csf):
        rows.append({"check": check, "area": area, "title": title, "subject": subject, "severity": severity,
                     "detail": detail, "csf": csf})

    assets = load("assets").set_index("asset")
    for row in assets[~assets["known"]].reset_index().itertuples():
        add("ASSET-01", "asset_inventory", "Unknown device on the network", row.asset, "high",
            f"Seen in the {row.zone} zone but not in the inventory (shadow IT)", "Identify")
    for row in load("cloud_config").itertuples():
        if row.risky:
            check = {"file share": "CLOUD-01", "admin account": "CLOUD-02", "app permission": "CLOUD-03"}[row.type]
            add(check, "cloud", f"Risky cloud setting: {row.type}", row.item, "high" if check != "CLOUD-01" else "medium",
                row.setting, "Protect")
    for row in load("admin_accounts").itertuples():
        if row.last_used_days > 90:
            add("PRIV-01", "privileged_access", "Dormant admin account", row.account, "high",
                f"Unused for {row.last_used_days} days" + ("" if row.mfa else ", no MFA"), "Protect")
    dmarc = load("email_auth").set_index("record")["value"]["DMARC"]
    if dmarc == "p=none":
        add("MAIL-01", "email_auth", "DMARC does not block spoofed mail", "werknord.de", "medium",
            "DMARC policy is p=none: mails pretending to be from werknord.de are delivered", "Protect")
    sbom = load("sbom").merge(assets.reset_index()[["asset", "criticality", "zone"]], on="asset")
    for row in sbom[sbom["vulnerable"]].itertuples():
        # Risk score = how bad the weakness is x how reachable the asset is x how important it is.
        risk = round(row.severity * ZONE_EXPOSURE[row.zone] * row.criticality / 5, 1)
        add("SBOM-01", "supply_chain", "Vulnerable software component", row.asset,
            "high" if risk >= 6 else "medium", f"{row.component} {row.version} ({row.vuln_id}, severity {row.severity}, "
            f"risk score {risk})", "Identify")
    for row in load("backups").merge(assets.reset_index()[["asset", "criticality"]], on="asset").itertuples():
        if row.last_success_days > 2 and row.criticality >= 4:
            add("BKP-01", "backup", "Backup missing on a critical server", row.asset, "high",
                f"Last good backup {row.last_success_days} days ago", "Recover")
    for row in load("awareness").itertuples():
        if row.click_rate_pct > 10:
            add("AWARE-01", "awareness", "High phishing-test click rate", row.department, "medium",
                f"{row.click_rate_pct} % clicked, {row.training_done_pct} % trained", "Protect")
    return rows


def vulnerability_table() -> pd.DataFrame:
    """Every SBOM component with its risk score (for the vulnerability charts)."""
    assets = load("assets")[["asset", "criticality", "zone"]]
    table = load("sbom").merge(assets, on="asset")
    table["exposure"] = table["zone"].map(ZONE_EXPOSURE)
    table["risk_score"] = (table["severity"] * table["exposure"] * table["criticality"] / 5).round(1)
    return table


# ===========================================================================
# All alerts, and risk-based alerting
# ===========================================================================
@lru_cache(maxsize=1)
def _all_alerts_cached() -> tuple:
    alerts = (email_rules() + identity_rules() + endpoint_rules() + network_rules() + ot_rules() + data_rules()
              + ml_login_alerts())
    table = pd.DataFrame(alerts).sort_values("time").reset_index(drop=True)
    table.insert(0, "alert_id", [f"AL-{i + 1:03d}" for i in range(len(table))])
    return (table,)


def all_alerts() -> pd.DataFrame:
    """Every alert of the week, oldest first, each with an id (AL-001, AL-002, ...)."""
    return _all_alerts_cached()[0].copy()


def risk_by_entity() -> pd.DataFrame:
    """
    RISK-BASED ALERTING: add up the risk points per user or device.
    A single small alert means little; many on the same entity mean a lot.
    """
    table = all_alerts()
    summary = table.groupby("entity").agg(points=("points", "sum"), alerts=("alert_id", "count"),
                                          areas=("area", lambda a: ", ".join(sorted(set(a))))).reset_index()
    summary["over_threshold"] = summary["points"] >= config.INCIDENT_RISK_POINTS
    return summary.sort_values("points", ascending=False).reset_index(drop=True)
