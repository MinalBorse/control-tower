"""
charts.py
=========
Every chart of the Cyber Defense Center, with ONE dark "night shift" theme.

WHY dark? SOC analysts watch screens for long shifts, often at night; dark screens are easier
on the eyes there. Colour always MEANS something:
    severity   critical red, high orange, medium yellow, low blue-grey, ok green
    everything else is calm blue-grey, so the severity colours stand out
"""

import networkx as nx
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from cyber import correlation, detections, governance, risk
from cyber.attack_graph import blast_radius, build_graph, reach_by_account
from cyber.correlation import TACTIC_ORDER
from cyber.data_generator import load
from cyber.detections import RULES

# ---------------------------------------------------------------------------
# Theme
# ---------------------------------------------------------------------------
BG, PANEL, GRID, TEXT, MUTED = "#0E1621", "#152231", "#22303C", "#DCE3EA", "#8FA3B5"
SEVERITY = {"critical": "#FF5A5F", "high": "#FF9F43", "medium": "#FFD166", "low": "#7AA2C4", "ok": "#35C28F"}
LIGHT = {"red": SEVERITY["critical"], "amber": SEVERITY["medium"], "green": SEVERITY["ok"]}
ACCENT = "#4FB3FF"
FONT = "'IBM Plex Sans', 'Segoe UI', Arial, sans-serif"

pio.templates["soc"] = go.layout.Template(layout={
    "font": {"family": FONT, "color": TEXT, "size": 13}, "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
    "title": {"font": {"size": 17, "color": TEXT}, "x": 0, "xanchor": "left"},
    "xaxis": {"gridcolor": GRID, "linecolor": GRID, "zeroline": False}, "yaxis": {"gridcolor": GRID, "linecolor": GRID, "zeroline": False},
    "legend": {"orientation": "h", "y": -0.2, "font": {"color": MUTED}}, "margin": {"t": 50, "b": 20, "l": 10, "r": 10},
    "colorway": [ACCENT, "#B48CFF", "#35C28F", "#FF9F43", "#FF5A5F", "#7AA2C4"],
})
pio.templates.default = "soc"


def _layout(figure, title, height=360, **extra):
    figure.update_layout(title=title, height=height, **extra)
    return figure


# ===========================================================================
# OVERVIEW
# ===========================================================================
def health_gauge(score: float):
    figure = go.Figure(go.Indicator(mode="gauge+number", value=score, number={"font": {"size": 52}},
        gauge={"axis": {"range": [0, 100], "tickcolor": MUTED}, "bar": {"color": TEXT, "thickness": 0.2},
               "steps": [{"range": [0, 65], "color": "#3A1F24"}, {"range": [65, 85], "color": "#3A341F"},
                         {"range": [85, 100], "color": "#1F3A2E"}]}))
    return _layout(figure, "Security health", height=260)


def area_bars():
    data = governance.area_health().sort_values("score")
    figure = go.Figure(go.Bar(x=data["score"], y=data["label"], orientation="h", marker_color=[LIGHT[l] for l in data["light"]],
                              text=[f"{s:.0f}" for s in data["score"]], textposition="outside"))
    return _layout(figure, "Health per security area", height=480, xaxis={"range": [0, 110]}, showlegend=False)


def area_radar():
    data = governance.area_health()
    figure = go.Figure(go.Scatterpolar(r=list(data["score"]) + [data["score"].iloc[0]], theta=list(data["label"]) + [data["label"].iloc[0]],
                                       fill="toself", line_color=ACCENT, fillcolor="rgba(79,179,255,0.2)"))
    return _layout(figure, "Security areas at a glance", height=440,
                   polar={"bgcolor": "rgba(0,0,0,0)", "radialaxis": {"range": [0, 100], "gridcolor": GRID}, "angularaxis": {"gridcolor": GRID}})


def alert_funnel():
    alerts = detections.all_alerts()
    incidents = correlation.incidents()
    stages = [("Raw alerts", len(alerts)), ("Entities with alerts", alerts["entity"].nunique()),
              ("Incidents opened", len(incidents)), ("After the challenger", sum(i["status"] == "open" for i in incidents))]
    figure = go.Figure(go.Funnel(y=[s[0] for s in stages], x=[s[1] for s in stages], marker={"color": [ACCENT, "#7AA2C4", "#FF9F43", "#FF5A5F"]}))
    return _layout(figure, "From alerts to real incidents", height=320)


def alert_calendar():
    alerts = detections.all_alerts()
    alerts["day"] = alerts["time"].dt.strftime("%a %d")
    alerts["hour"] = alerts["time"].dt.hour
    pivot = alerts.pivot_table(index="day", columns="hour", values="points", aggfunc="sum").reindex(columns=range(24)).fillna(0)
    order = sorted(pivot.index, key=lambda d: int(d.split()[1]))
    figure = go.Figure(go.Heatmap(z=pivot.loc[order].values, x=list(range(24)), y=order, colorscale=[[0, PANEL], [0.3, "#3A341F"], [1, SEVERITY["critical"]]],
                                  showscale=False, xgap=2, ygap=2, hovertemplate="%{y} %{x}:00 — %{z} risk points<extra></extra>"))
    return _layout(figure, "Risk points by day and hour (attacks love the night)", height=300, xaxis={"title": "hour"})


def incidents_by_severity():
    rows = pd.DataFrame(correlation.incidents())
    figure = go.Figure()
    for status, label in [("open", "Open"), ("false_positive", "Closed as false positive")]:
        part = rows[rows["status"] == status]
        figure.add_trace(go.Bar(name=label, x=part["severity"].value_counts().index, y=part["severity"].value_counts().values,
                                marker_color=SEVERITY["critical"] if status == "open" else SEVERITY["ok"]))
    return _layout(figure, "Incidents by severity", height=300, barmode="stack")


def mttd_mttr():
    data = governance.mttd_mttr()
    figure = go.Figure([go.Bar(name="Time to detect (min)", x=data["incident"], y=data["mttd_min"], marker_color=ACCENT),
                        go.Bar(name="Time to respond (min)", x=data["incident"], y=data["mttr_min"], marker_color="#B48CFF")])
    return _layout(figure, "Mean time to detect and respond", height=300, barmode="group")


# ===========================================================================
# ALERTS
# ===========================================================================
def alert_timeline():
    alerts = detections.all_alerts()
    figure = go.Figure()
    for area, part in alerts.groupby("area"):
        figure.add_trace(go.Scatter(x=part["time"], y=[area] * len(part), mode="markers", name=area,
                                    marker={"size": part["points"] / 4 + 6, "line": {"width": 1, "color": BG}},
                                    hovertext=part["rule"] + " " + part["title"], hoverinfo="text+x"))
    return _layout(figure, "Every alert of the week (size = risk points)", height=380, showlegend=False)


def alerts_treemap():
    alerts = detections.all_alerts()
    counts = alerts.groupby(["area", "rule", "title"]).size().reset_index(name="n")
    labels, parents, values = [], [], []
    for area in counts["area"].unique():
        labels.append(area); parents.append(""); values.append(int(counts[counts["area"] == area]["n"].sum()))
    for row in counts.itertuples():
        labels.append(f"{row.rule}"); parents.append(row.area); values.append(int(row.n))
    figure = go.Figure(go.Treemap(labels=labels, parents=parents, values=values, branchvalues="total",
                                  marker={"colorscale": [[0, PANEL], [1, ACCENT]]}))
    return _layout(figure, "Alerts by area and rule", height=380)


def risk_points():
    data = detections.risk_by_entity().head(12)
    figure = go.Figure(go.Bar(x=data["points"], y=data["entity"], orientation="h",
                              marker_color=[SEVERITY["critical"] if o else "#7AA2C4" for o in data["over_threshold"]],
                              text=data["points"], textposition="outside"))
    figure.add_vline(x=100, line_dash="dot", line_color=MUTED, annotation_text="incident threshold")
    return _layout(figure, "Risk-based alerting: points per user or device", height=380, yaxis={"autorange": "reversed"})


def ml_scores():
    from sklearn.ensemble import IsolationForest   # same features as detections.ml_login_alerts, for the chart
    logins = load("logins").sort_values("time").reset_index(drop=True)
    seen, first = set(), []
    for row in logins.itertuples():
        first.append(int((row.user, row.city) not in seen)); seen.add((row.user, row.city))
    features = pd.DataFrame({"hour": logins["time"].dt.hour, "foreign": (logins["country"] != "DE").astype(int), "first_city": first,
                             "failed": (logins["result"] == "fail").astype(int), "mfa_denied": (logins["mfa"] == "push_denied").astype(int),
                             "cloud": (logins["source"] == "cloud").astype(int)})
    model = IsolationForest(contamination=0.12, random_state=7).fit(features)
    logins["score"] = -model.score_samples(features)
    logins["flag"] = model.predict(features) == -1
    figure = go.Figure(go.Scatter(x=logins["time"], y=logins["score"], mode="markers",
                                  marker={"size": 9, "color": [SEVERITY["critical"] if f else "#7AA2C4" for f in logins["flag"]]},
                                  hovertext=logins["user"] + " from " + logins["city"], hoverinfo="text+y"))
    return _layout(figure, "Machine learning: how unusual is each login? (red = flagged)", height=340, yaxis={"title": "anomaly score"})


# ===========================================================================
# INCIDENT WAR ROOM
# ===========================================================================
def attack_timeline(incident_id: str):
    alerts = correlation.incident_alerts(incident_id)
    figure = go.Figure(go.Scatter(x=alerts["time"], y=alerts["tactic"], mode="markers+lines+text", text=alerts["rule"],
                                  textposition="top center", line={"color": GRID, "width": 1},
                                  marker={"size": 16, "color": [SEVERITY["critical"] if p >= 80 else SEVERITY["high"] if p >= 40 else SEVERITY["medium"]
                                                                 for p in alerts["points"]]},
                                  hovertext=alerts["title"] + "<br>" + alerts["evidence"].str[:90], hoverinfo="text+x"))
    order = [t for t in TACTIC_ORDER if t in set(alerts["tactic"])]
    return _layout(figure, "Attack timeline: step by step through the ATT&CK stages", height=380,
                   yaxis={"categoryorder": "array", "categoryarray": order})


def attack_replay(incident_id: str):
    """The same timeline as an ANIMATION: press play and watch the attack unfold."""
    alerts = correlation.incident_alerts(incident_id)
    frames = [go.Frame(data=[go.Scatter(x=alerts["time"][:n], y=alerts["tactic"][:n], mode="markers+text", text=alerts["rule"][:n],
                                        textposition="top center", marker={"size": 16, "color": SEVERITY["high"]})], name=str(n))
              for n in range(1, len(alerts) + 1)]
    figure = go.Figure(data=frames[0].data, frames=frames)
    figure.update_layout(updatemenus=[{"type": "buttons", "x": 0, "y": 1.18, "buttons": [
        {"label": "Play the attack", "method": "animate", "args": [None, {"frame": {"duration": 700}, "fromcurrent": True}]}]}],
        xaxis={"range": [alerts["time"].min() - pd.Timedelta(minutes=10), alerts["time"].max() + pd.Timedelta(minutes=10)]},
        yaxis={"categoryorder": "array", "categoryarray": [t for t in TACTIC_ORDER if t in set(alerts["tactic"])]})
    return _layout(figure, "Replay", height=360)


def kill_chain_sankey(incident_id: str):
    alerts = correlation.incident_alerts(incident_id)
    steps = list(dict.fromkeys(alerts["tactic"]))
    figure = go.Figure(go.Sankey(node={"label": steps, "color": ACCENT, "pad": 20},
                                 link={"source": list(range(len(steps) - 1)), "target": list(range(1, len(steps))),
                                       "value": [int(alerts[alerts["tactic"] == t]["points"].sum()) for t in steps[1:]],
                                       "color": "rgba(79,179,255,0.25)"}))
    return _layout(figure, "Kill chain (width = risk points of the next stage)", height=300)


def handoff_flow(handoffs: list[dict]):
    names = ["start"] + [h["from"] for h in handoffs] + ["challenger"]
    figure = go.Figure(go.Scatter(x=list(range(len(names))), y=[0] * len(names), mode="markers+text+lines", text=names,
                                  textposition="top center", marker={"size": 26, "color": [MUTED] + ["#B48CFF"] * len(handoffs) + [SEVERITY["high"]]},
                                  line={"color": GRID, "width": 2},
                                  hovertext=["case opened"] + [h["reason"] for h in handoffs] + ["tries to disprove the incident"], hoverinfo="text"))
    return _layout(figure, "Swarm: who handed the case to whom", height=220, xaxis={"visible": False}, yaxis={"visible": False})


def impact_vs_options(impact: dict, options: list[dict]):
    labels = ["Do nothing (attack impact)"] + [o["action"] for o in options]
    values = [impact["revenue_at_risk_eur"]] + [o["cost_eur"] for o in options]
    colours = [SEVERITY["critical"]] + [SEVERITY["ok"] if o["residual_risk"] == "low" else SEVERITY["medium"] if o["residual_risk"] == "medium"
                                        else SEVERITY["high"] for o in options]
    figure = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=colours, text=[f"{v:,.0f} €" for v in values], textposition="outside"))
    return _layout(figure, "Containment what-if: cost of the attack vs each response (colour = risk left over)", height=300,
                   yaxis={"autorange": "reversed"}, xaxis={"tickformat": ",.0f"})


def deadline_bars():
    rows = pd.DataFrame(governance.deadlines())
    if rows.empty:
        return _layout(go.Figure(), "No reporting deadlines", height=200)
    figure = go.Figure(go.Bar(x=rows["hours_left"], y=rows["incident"] + " " + rows["report"], orientation="h",
                              marker_color=[SEVERITY["critical"] if s == "overdue" else SEVERITY["medium"] if s == "due soon" else SEVERITY["ok"] for s in rows["status"]],
                              text=rows["status"], textposition="outside"))
    figure.add_vline(x=0, line_color=MUTED)
    return _layout(figure, "Reporting deadlines (hours left; below 0 = overdue)", height=300)


# ===========================================================================
# ATTACK PATHS
# ===========================================================================
def attack_graph(start: str = "j.wagner"):
    graph = build_graph()
    radius = blast_radius(start)
    positions = nx.spring_layout(graph, seed=4, k=0.9)
    on_path = {n for path in radius["paths"].values() for n in path}
    edge_x, edge_y = [], []
    for a, b in graph.edges():
        edge_x += [positions[a][0], positions[b][0], None]; edge_y += [positions[a][1], positions[b][1], None]
    nodes = list(graph.nodes())
    colour = [SEVERITY["critical"] if n in radius["critical"] else SEVERITY["high"] if n in on_path else
              SEVERITY["medium"] if n in radius["reachable"] else "#3B4B5A" for n in nodes]
    colour = [ACCENT if n == start else c for n, c in zip(nodes, colour)]
    figure = go.Figure([go.Scatter(x=edge_x, y=edge_y, mode="lines", line={"color": GRID, "width": 1}, hoverinfo="none"),
                        go.Scatter(x=[positions[n][0] for n in nodes], y=[positions[n][1] for n in nodes], mode="markers+text",
                                   text=nodes, textposition="top center", textfont={"size": 10, "color": MUTED},
                                   marker={"size": [10 + 3 * graph.nodes[n].get("criticality", 1) for n in nodes], "color": colour},
                                   hovertext=[f"{n} ({graph.nodes[n].get('kind')})" for n in nodes], hoverinfo="text")])
    return _layout(figure, f"Blast radius from {start}: blue = start, red = critical assets reachable", height=560,
                   showlegend=False, xaxis={"visible": False}, yaxis={"visible": False})


def reach_bars():
    data = pd.DataFrame(reach_by_account())
    figure = go.Figure(go.Bar(x=data["account"], y=data["critical"], marker_color=[SEVERITY["high"] if c >= 4 else ACCENT for c in data["critical"]]))
    return _layout(figure, "Critical assets each account can reach", height=320)


# ===========================================================================
# MITRE ATT&CK
# ===========================================================================
def attack_heatmap():
    seen = set(detections.all_alerts()["technique_id"])
    rows = sorted({(v[2], v[4], v[3]) for v in RULES.values()}, key=lambda r: TACTIC_ORDER.index(r[0]))
    tactics = [t for t in TACTIC_ORDER if t in {r[0] for r in rows}]
    columns = {t: [r for r in rows if r[0] == t] for t in tactics}
    depth = max(len(v) for v in columns.values())
    z = [[(2 if columns[t][i][1] in seen else 1) if i < len(columns[t]) else 0 for t in tactics] for i in range(depth)]
    text = [[f"{columns[t][i][1]}<br>{columns[t][i][2]}" if i < len(columns[t]) else "" for t in tactics] for i in range(depth)]
    figure = go.Figure(go.Heatmap(z=z, x=tactics, text=text, texttemplate="%{text}", showscale=False, xgap=4, ygap=4,
                                  colorscale=[[0, BG], [0.5, "#1F3A4E"], [1, SEVERITY["high"]]], hoverinfo="text"))
    return _layout(figure, "ATT&CK coverage: blue = we can detect it, orange = seen this week", height=380,
                   yaxis={"visible": False}, xaxis={"side": "top"})


# ===========================================================================
# IDENTITY, NETWORK, OT
# ===========================================================================
def login_map():
    logins = load("logins")
    figure = go.Figure(go.Scattergeo(lon=logins["lon"], lat=logins["lat"], mode="markers",
                                     marker={"size": 8, "color": [SEVERITY["critical"] if c != "DE" else ACCENT for c in logins["country"]]},
                                     hovertext=logins["user"] + " from " + logins["city"], hoverinfo="text"))
    for alert in detections.all_alerts().query("rule == 'ID-01'").itertuples():
        user_logins = logins[(logins["user"] == alert.entity) & (logins["result"] == "success")].sort_values("time")
        before = user_logins[user_logins["time"] < alert.time].iloc[-1]
        after = user_logins[user_logins["time"] == alert.time].iloc[0]
        figure.add_trace(go.Scattergeo(lon=[before["lon"], after["lon"]], lat=[before["lat"], after["lat"]], mode="lines",
                                       line={"width": 2, "color": SEVERITY["high"]}, hovertext=f"Impossible travel: {alert.entity}", hoverinfo="text"))
    figure.update_geos(bgcolor="rgba(0,0,0,0)", landcolor="#1B2A39", showocean=True, oceancolor=BG, countrycolor=GRID, showcountries=True)
    return _layout(figure, "Where logins came from (orange lines = impossible travel)", height=420, showlegend=False)


def login_heatmap():
    logins = load("logins")
    logins["weekday"] = logins["time"].dt.day_name().str[:3]
    pivot = logins.pivot_table(index="weekday", columns=logins["time"].dt.hour, values="user", aggfunc="count").fillna(0)
    order = [d for d in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"] if d in pivot.index]
    figure = go.Figure(go.Heatmap(z=pivot.loc[order].values, x=list(pivot.columns), y=order, colorscale=[[0, PANEL], [1, ACCENT]], showscale=False, xgap=2, ygap=2))
    return _layout(figure, "Logins by weekday and hour", height=280)


def traffic_by_zone():
    network = load("network")
    data = network.groupby(["dst_zone", "service"])["mb"].sum().reset_index()
    figure = go.Figure(go.Bar(x=data["dst_zone"] + " / " + data["service"], y=data["mb"], marker_color=ACCENT))
    return _layout(figure, "Traffic by destination zone and service (MB, log scale)", height=320, yaxis={"type": "log"})


def ot_timeline():
    ot = load("ot_commands")
    figure = go.Figure(go.Scatter(x=ot["time"], y=ot["controller"], mode="markers+text", text=ot["command"], textposition="top center",
                                  marker={"size": 14, "color": [SEVERITY["ok"] if w else SEVERITY["critical"] for w in ot["in_window"]]}))
    return _layout(figure, "Commands to machine controllers (red = outside the maintenance window)", height=280)


# ===========================================================================
# POSTURE (Identify + Protect)
# ===========================================================================
def exposures_by_area():
    data = pd.DataFrame(detections.exposures())
    figure = go.Figure()
    for severity in ("high", "medium"):
        part = data[data["severity"] == severity].groupby("area").size()
        figure.add_trace(go.Bar(name=severity, x=part.index, y=part.values, marker_color=SEVERITY[severity]))
    return _layout(figure, "Exposures by area", height=320, barmode="stack")


def vulnerability_treemap():
    data = detections.vulnerability_table()
    data = data[data["vulnerable"]]
    figure = go.Figure(go.Treemap(labels=data["asset"] + " / " + data["component"], parents=[""] * len(data), values=data["criticality"],
                                  marker={"colors": data["risk_score"], "colorscale": [[0, "#3A341F"], [1, SEVERITY["critical"]]]},
                                  hovertext=data["vuln_id"] + " risk " + data["risk_score"].astype(str), hoverinfo="text+label"))
    return _layout(figure, "Vulnerable components (size = criticality, colour = risk score)", height=320)


def severity_vs_exposure():
    data = detections.vulnerability_table()
    data = data[data["vulnerable"]]
    figure = go.Figure(go.Scatter(x=data["exposure"], y=data["severity"], mode="markers+text", text=data["asset"], textposition="top center",
                                  marker={"size": data["criticality"] * 9, "color": data["risk_score"], "colorscale": [[0, SEVERITY["medium"]], [1, SEVERITY["critical"]]]}))
    return _layout(figure, "Severity vs exposure (bubble = business criticality)", height=340, xaxis={"title": "exposure"}, yaxis={"title": "severity"})


def admin_ages():
    data = load("admin_accounts").sort_values("last_used_days")
    figure = go.Figure(go.Bar(x=data["account"], y=data["last_used_days"], marker_color=[SEVERITY["high"] if d > 90 else ACCENT for d in data["last_used_days"]],
                              text=["no MFA" if not m else "" for m in data["mfa"]], textposition="outside"))
    figure.add_hline(y=90, line_dash="dot", line_color=MUTED, annotation_text="dormant after 90 days")
    return _layout(figure, "Admin accounts: days since last use", height=300)


def awareness_scatter():
    data = load("awareness")
    figure = go.Figure(go.Scatter(x=data["training_done_pct"], y=data["click_rate_pct"], mode="markers+text", text=data["department"], textposition="top center",
                                  marker={"size": 16, "color": [SEVERITY["high"] if c > 10 else ACCENT for c in data["click_rate_pct"]]}))
    return _layout(figure, "Training done vs phishing-test click rate", height=320, xaxis={"title": "training done (%)"}, yaxis={"title": "click rate (%)"})


def backup_ages():
    data = load("backups")
    figure = go.Figure(go.Bar(x=data["asset"], y=data["last_success_days"], marker_color=[SEVERITY["critical"] if d > 2 else SEVERITY["ok"] for d in data["last_success_days"]]))
    figure.add_hline(y=2, line_dash="dot", line_color=MUTED, annotation_text="max 2 days")
    return _layout(figure, "Days since the last good backup", height=280)


# ===========================================================================
# RISK IN EUROS, GOVERNANCE, EVALUATION
# ===========================================================================
def loss_histogram():
    total = risk.simulate()["total"]
    figure = go.Figure(go.Histogram(x=total[total > 0], nbinsx=60, marker_color=ACCENT))
    return _layout(figure, "Simulated yearly cyber losses (years with any loss)", height=320, xaxis={"tickformat": ",.0f", "title": "EUR"})


def exceedance():
    data = risk.exceedance_curve()
    figure = go.Figure(go.Scatter(x=data["loss_eur"], y=data["chance_pct"], mode="lines", line={"color": SEVERITY["high"], "width": 3}, fill="tozeroy",
                                  fillcolor="rgba(255,159,67,0.15)"))
    return _layout(figure, "Loss exceedance: chance of losing MORE than X in a year", height=320,
                   xaxis={"tickformat": ",.0f", "title": "EUR"}, yaxis={"title": "chance (%)"})


def expected_loss():
    data = risk.summary()
    figure = go.Figure([go.Bar(name="Expected per year", x=data["scenario"], y=data["expected_loss_eur"], marker_color=ACCENT),
                        go.Bar(name="Bad year (90th percentile)", x=data["scenario"], y=data["p90_eur"], marker_color=SEVERITY["high"])])
    return _layout(figure, "Cyber risk in euros per scenario", height=340, barmode="group", yaxis={"tickformat": ",.0f"})


def csf_coverage():
    data = governance.csf_coverage()
    counts = data.groupby(["function", "status"]).size().unstack(fill_value=0)
    order = ["Govern", "Identify", "Protect", "Detect", "Respond", "Recover"]
    figure = go.Figure()
    for status, colour in [("implemented", SEVERITY["ok"]), ("planned", SEVERITY["medium"]), ("out of scope", "#3B4B5A")]:
        figure.add_trace(go.Bar(name=status, x=order, y=[counts.loc[f, status] if status in counts.columns else 0 for f in order], marker_color=colour))
    return _layout(figure, "NIST CSF 2.0 coverage (honest: implemented, planned, out of scope)", height=340, barmode="stack")


def recall_bars(table):
    figure = go.Figure(go.Bar(x=table["story"], y=table["recall"], marker_color=[SEVERITY["ok"] if r == 1 else SEVERITY["high"] for r in table["recall"]],
                              text=table["recall"], textposition="outside"))
    return _layout(figure, "Detection recall per planted story", height=300, yaxis={"range": [0, 1.15]})


ALL = [lambda: health_gauge(60), area_bars, area_radar, alert_funnel, alert_calendar, incidents_by_severity, mttd_mttr, alert_timeline,
       alerts_treemap, risk_points, ml_scores, lambda: attack_timeline("INC-004"), lambda: attack_replay("INC-004"),
       lambda: kill_chain_sankey("INC-004"), deadline_bars, attack_graph, reach_bars, attack_heatmap, login_map, login_heatmap,
       traffic_by_zone, ot_timeline, exposures_by_area, vulnerability_treemap, severity_vs_exposure, admin_ages, awareness_scatter,
       backup_ages, loss_histogram, exceedance, expected_loss, csf_coverage]
