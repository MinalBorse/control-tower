"""
correlation.py
==============
Joins single alerts into INCIDENTS, orders them as an attack chain, and lets CODE challenge them.

WHY correlate?
    An analyst cannot read 100 alerts one by one. An attack leaves traces in several places
    (mail, login, laptop, server). If those traces share a user or a device, they belong together.
    Correlating them turns many alerts into one story = one incident.

HOW (a graph, like the Werk Nord cause map):
    every alert connects its ENTITY (user) and its DEVICE. Laptops are linked to their owners.
    Alerts that end up in the same connected group, close in time, form one incident.
    Shared gateways (the VPN) are NOT used for linking: everybody passes through them,
    so linking through them would glue unrelated incidents together.

WHEN does a group become an incident?
    total risk points >= INCIDENT_RISK_POINTS, or any rule that is serious on its own ("always_open").

THE CHALLENGER (code part): before a human sees an incident, we try to explain it as NORMAL:
    impossible travel  -> is the user on a business trip to that city?
    privilege change   -> is there an approved change ticket for that time?
    big upload         -> is it the scheduled backup job?
    If EVERY alert is explained, the incident is closed as a false positive, with the reason.
"""

from functools import lru_cache

import networkx as nx
import pandas as pd

from cyber import config
from cyber.data_generator import USERS, load
from cyber.detections import all_alerts

GATEWAYS = {"VPN-GW", "unknown", ""}       # never link alerts through these
TACTIC_ORDER = ["Initial Access", "Execution", "Persistence", "Privilege Escalation", "Defense Evasion",
                "Credential Access", "Discovery", "Lateral Movement", "Collection", "Exfiltration",
                "Impair Process Control", "Impact"]          # the order of an attack, from first step to damage
LINK_WINDOW = pd.Timedelta(hours=48)                         # alerts further apart than this are separate stories


def _groups(alerts: pd.DataFrame) -> list[list[int]]:
    """Connected groups of alerts that share a user or a device (and are close in time)."""
    graph = nx.Graph()
    owner = {laptop: user for user, (dept, laptop) in USERS.items()}
    for i, row in alerts.iterrows():
        graph.add_node(("alert", i))
        graph.add_edge(("alert", i), ("entity", row["entity"]))       # alert -> the user it is about
        if row["device"] not in GATEWAYS:
            graph.add_edge(("alert", i), ("entity", row["device"]))   # alert -> the device it happened on
            if row["device"] in owner:                                # a laptop belongs to its owner
                graph.add_edge(("entity", row["device"]), ("entity", owner[row["device"]]))
    groups = []
    for component in nx.connected_components(graph):
        ids = sorted(n[1] for n in component if n[0] == "alert")
        # Split a component where there is a long gap in time (e.g. the backup every night stays ONE story,
        # but an alert on Monday and one on Saturday for the same user would be two).
        times = alerts.loc[ids, "time"].sort_values()
        current = [times.index[0]]
        for previous, index in zip(times.index, times.index[1:]):
            if times[index] - times[previous] > LINK_WINDOW:
                groups.append(current)
                current = []
            current.append(index)
        groups.append(current)
    return groups


# ---------------------------------------------------------------------------
# The challenger's code checks: can this alert be explained as normal business?
# ---------------------------------------------------------------------------
def explain_as_normal(alert: dict) -> str | None:
    """Return a reason if the alert is explained by business context, else None."""
    if alert["rule"] in ("ID-01", "ML-01"):
        city = alert["evidence"].split("-> ")[-1].split(":")[0] if "->" in alert["evidence"] else ""
        for trip in load("travel").itertuples():
            on_trip = pd.Timestamp(trip.start) <= alert["time"].normalize() <= pd.Timestamp(trip.end)
            if trip.user == alert["entity"] and on_trip and (not city or city == trip.city or trip.city in alert["evidence"]):
                return f"{trip.user} is on a business trip to {trip.city} ({trip.start} to {trip.end})"
    if alert["rule"] in ("PRIV-02", "ML-01"):            # an unusual login during an approved change is expected
        for ticket in load("change_tickets").itertuples():
            if ticket.user == alert["entity"] and pd.Timestamp(ticket.start) <= alert["time"] <= pd.Timestamp(ticket.end):
                return f"Approved change {ticket.ticket}: {ticket.description}"
    if alert["rule"] == "NET-02":
        for job in load("backup_jobs").itertuples():
            if job.src in alert["evidence"] and job.dst in alert["evidence"] and alert["time"].hour == job.hour:
                return f"Scheduled backup job '{job.job}' ({job.src} -> {job.dst} at {job.hour:02d}:00)"
    return None


@lru_cache(maxsize=1)
def _incidents_cached() -> tuple:
    alerts = all_alerts()
    incidents = []
    for ids in _groups(alerts):
        part = alerts.loc[ids].sort_values("time")
        points = int(part["points"].sum())
        if points < config.INCIDENT_RISK_POINTS and not part["always_open"].any():
            continue                                         # too little risk: stays a plain alert
        explanations = {row["alert_id"]: explain_as_normal(row) for row in part.to_dict("records")}
        benign = all(explanations.values())                  # every single alert explained = false positive
        tactics = sorted(set(part["tactic"]), key=TACTIC_ORDER.index)
        entities = sorted(set(part["entity"]) | {d for d in part["device"] if d not in GATEWAYS})
        incidents.append({
            "alerts": part["alert_id"].tolist(), "start": part["time"].min(), "end": part["time"].max(),
            "points": points, "areas": sorted(set(part["area"])), "tactics": tactics, "entities": entities,
            "techniques": sorted(set(part["technique_id"] + " " + part["technique"])),
            "status": "false_positive" if benign else "open",
            "explanation": "; ".join(sorted({e for e in explanations.values() if e})) if benign else "",
            # critical = damage to operations; high = big risk or personal data involved; else medium
            "severity": "critical" if "Impact" in tactics or "Impair Process Control" in tactics
                        else "high" if points >= 150 or "Collection" in tactics else "medium",
        })
    incidents.sort(key=lambda i: i["start"])
    for n, incident in enumerate(incidents, start=1):
        incident["incident_id"] = f"INC-{n:03d}"
        incident["title"] = _title(incident)
    return (incidents,)


def _title(incident: dict) -> str:
    """A short human title from what the incident contains."""
    areas = set(incident["areas"])
    if incident["status"] == "false_positive":
        return "Explained by business context: " + incident["explanation"].split(":")[0].split("(")[0].strip()
    if "Impact" in incident["tactics"]:
        return "Phishing to encryption on the planning server"
    if "ot" in areas:
        return "Supplier account sent an unexpected command to a machine controller"
    if "data_protection" in areas:
        return "Customer data exported and uploaded by a leaving employee"
    return "Suspicious activity on " + ", ".join(incident["entities"][:2])


def incidents() -> list[dict]:
    return [dict(i) for i in _incidents_cached()[0]]


def incident(incident_id: str) -> dict:
    return next(i for i in incidents() if i["incident_id"] == incident_id)


def incident_alerts(incident_id: str) -> pd.DataFrame:
    """The alerts of one incident in time order, with their attack-chain step number."""
    inc = incident(incident_id)
    table = all_alerts().set_index("alert_id").loc[inc["alerts"]].reset_index().sort_values("time")
    table["step"] = range(1, len(table) + 1)
    return table
