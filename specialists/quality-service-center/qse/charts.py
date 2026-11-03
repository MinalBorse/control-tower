"""
charts.py
=========
Every chart of the Quality and Service Excellence Center, in one "precision lab" theme:
white paper, graphite ink, ONE indigo accent. Red / amber / green only for quality status.
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
from plotly.subplots import make_subplots

from qse import config, release2, reliability, service, spc
from qse.data_generator import CUSTOMERS, load
from qse.traceability import recall_scope, suspect_batches

INK, MUTED, HAIR = "#1E2328", "#5B636B", "#E3E6EA"
ACCENT = "#3A4FB8"
STATUS = {"red": "#C2412D", "amber": "#D08A1E", "green": "#2F8A57"}
FONT = "'Public Sans', 'Segoe UI', Arial, sans-serif"

pio.templates["lab"] = go.layout.Template(layout={
    "font": {"family": FONT, "color": INK, "size": 13}, "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
    "title": {"font": {"size": 17}, "x": 0, "xanchor": "left"},
    "xaxis": {"gridcolor": HAIR, "linecolor": HAIR, "zeroline": False}, "yaxis": {"gridcolor": HAIR, "linecolor": HAIR, "zeroline": False},
    "legend": {"orientation": "h", "y": -0.2, "font": {"color": MUTED}}, "margin": {"t": 50, "b": 20, "l": 10, "r": 10},
    "colorway": [ACCENT, INK, "#8A93C9", STATUS["amber"], STATUS["red"]]})
pio.templates.default = "lab"


def _layout(fig, title, height=360, **extra):
    fig.update_layout(title=title, height=height, **extra)
    return fig


# ===========================================================================
# SPC
# ===========================================================================
def xbar_chart():
    """The classic control chart: subgroup means, control limits (process) AND tolerance (customer)."""
    g, lim = spc.run_rules(), spc.limits()
    fig = go.Figure(go.Scatter(x=g["subgroup"], y=g["xbar"], mode="lines+markers", name="subgroup mean", line={"color": INK, "width": 1},
                               marker={"size": 4, "color": INK}))
    hit = g[g["rules"] != ""]
    fig.add_trace(go.Scatter(x=hit["subgroup"], y=hit["xbar"], mode="markers", name="run rule violated",
                             marker={"size": 9, "color": STATUS["red"]}, hovertext=hit["rules"], hoverinfo="text+y"))
    for y, label, colour, dash in [(lim["ucl"], "UCL", ACCENT, "dash"), (lim["lcl"], "LCL", ACCENT, "dash"), (lim["centre"], "centre", ACCENT, "dot"),
                                   (config.USL_MM, "USL (tolerance)", STATUS["red"], "solid"), (config.LSL_MM, "LSL", STATUS["red"], "solid")]:
        fig.add_hline(y=y, line_dash=dash, line_color=colour, annotation_text=label, annotation_position="right")
    fig.add_vrect(x0=spc.PHASE_ONE_DAYS * 4, x1=spc.PHASE_ONE_DAYS * 4, line_color=MUTED)
    return _layout(fig, "X-bar chart of the L2 bore (red = run rule; red lines = tolerance)", height=420, yaxis={"title": "mm"})


def range_chart():
    g, lim = spc.subgroups(), spc.limits()
    fig = go.Figure(go.Scatter(x=g["subgroup"], y=g["r"], mode="lines", line={"color": INK, "width": 1}))
    fig.add_hline(y=lim["r_ucl"], line_dash="dash", line_color=ACCENT, annotation_text="UCL")
    fig.add_hline(y=lim["rbar"], line_dash="dot", line_color=ACCENT)
    return _layout(fig, "Range chart (spread inside each subgroup)", height=260, showlegend=False)


def capability_histogram(days=(40, 50)):
    m = load("measurements")
    before, worn = m[m["day"] < 30]["bore_mm"], m[(m["day"] >= days[0]) & (m["day"] <= days[1])]["bore_mm"]
    fig = go.Figure([go.Histogram(x=before, name="days 0-29 (stable)", marker_color=ACCENT, opacity=0.6, nbinsx=40),
                     go.Histogram(x=worn, name=f"days {days[0]}-{days[1]} (worn insert)", marker_color=STATUS["red"], opacity=0.6, nbinsx=40)])
    for x, label in [(config.LSL_MM, "LSL"), (config.USL_MM, "USL")]:
        fig.add_vline(x=x, line_color=STATUS["red"], annotation_text=label)
    return _layout(fig, "Capability: the distribution moves towards the upper tolerance", height=340, barmode="overlay", xaxis={"title": "mm"})


def cpk_trend():
    c = spc.capability()
    fig = go.Figure(go.Bar(x=c["days"], y=c["cpk"], marker_color=[STATUS["green"] if ok else STATUS["red"] for ok in c["capable"]],
                           text=c["cpk"], textposition="outside"))
    fig.add_hline(y=config.CPK_MIN, line_dash="dot", line_color=MUTED, annotation_text="1.33 minimum")
    return _layout(fig, "Cpk per 10-day window", height=320, yaxis={"range": [0, 2.3]}, showlegend=False)


def gauge_rr_bars():
    g = spc.gauge_rr()
    fig = go.Figure([go.Bar(name="repeatability (gauge)", x=g["gauge"], y=g["repeatability_pct"], marker_color=ACCENT),
                     go.Bar(name="reproducibility (operators)", x=g["gauge"], y=g["reproducibility_pct"], marker_color="#8A93C9")])
    fig.add_hline(y=config.GRR_OK_PCT, line_dash="dot", line_color=STATUS["green"], annotation_text="10 % good")
    fig.add_hline(y=config.GRR_BAD_PCT, line_dash="dot", line_color=STATUS["red"], annotation_text="30 % not acceptable")
    return _layout(fig, "Gauge R&R: how much of the spread is the measuring system?", height=340, barmode="group", yaxis={"title": "% of total"})


def operator_boxes():
    g = load("gauge_study")
    g = g[g["gauge"] == "L1 shaft gauge"]
    fig = go.Figure([go.Box(y=part["value"], name=f"operator {op}", marker_color=ACCENT) for op, part in g.groupby("operator")])
    return _layout(fig, "L1 shaft gauge: the same parts, measured very differently", height=300, showlegend=False)


# ===========================================================================
# WARRANTY AND RELIABILITY
# ===========================================================================
def weibull_plot():
    """Weibull probability paper: points on a straight line = the Weibull fits; the SLOPE is beta."""
    fig = go.Figure()
    for population, colour in [("worn-tool housings", STATUS["red"]), ("seal batch NS-0917", STATUS["amber"])]:
        w = reliability.weibull_fit(population)
        x, y = np.log(w["ages"]), np.log(-np.log(1 - np.array(w["median_ranks"])))
        fig.add_trace(go.Scatter(x=np.exp(x), y=y, mode="markers", name=f"{population} (data)", marker={"color": colour, "size": 7}))
        line_t = np.linspace(min(w["ages"]), config.WARRANTY_DAYS, 50)
        fig.add_trace(go.Scatter(x=line_t, y=w["beta"] * (np.log(line_t) - np.log(w["eta"])), mode="lines",
                                 name=f"fit: beta {w['beta']}, eta {w['eta']} d", line={"color": colour}))
    return _layout(fig, "Weibull probability plot (steeper = wears out faster)", height=400, xaxis={"type": "log", "title": "days in service"},
                   yaxis={"title": "ln(-ln(1 - F))"})


def failure_forecast():
    fig = go.Figure()
    t = np.linspace(0, config.WARRANTY_DAYS, 80)
    for population, colour in [("worn-tool housings", STATUS["red"]), ("seal batch NS-0917", STATUS["amber"])]:
        w = reliability.weibull_fit(population)
        fig.add_trace(go.Scatter(x=t, y=w["units"] * (1 - np.exp(-(t / w["eta"]) ** w["beta"])), mode="lines", name=population, line={"color": colour, "width": 3}))
    return _layout(fig, "Expected failures over the 365-day warranty", height=340, xaxis={"title": "days in service"}, yaxis={"title": "failed units"})


def claims_heatmap():
    c = reliability.validate_claims()
    c = c[c["verdict"] == "valid"].assign(month=lambda d: d["date"].str[:7])
    pivot = c.pivot_table(index="failure_mode", columns="month", values="claim_id", aggfunc="count").fillna(0)
    fig = go.Figure(go.Heatmap(z=pivot.values, x=list(pivot.columns), y=list(pivot.index), colorscale=[[0, "#F2F3F5"], [1, STATUS["red"]]],
                               text=pivot.values, texttemplate="%{text:.0f}", showscale=False, xgap=3, ygap=3))
    return _layout(fig, "Valid warranty claims by failure mode and month", height=280)


def claim_validation():
    v = reliability.validate_claims()["verdict"].value_counts()
    fig = go.Figure(go.Bar(x=v.index, y=v.values, marker_color=[STATUS["green"] if i == "valid" else STATUS["amber"] for i in v.index], text=v.values, textposition="outside"))
    return _layout(fig, "Claim validation: what may be counted", height=300, showlegend=False)


def pareto():
    c = reliability.validate_claims()
    counts = c[c["verdict"] == "valid"]["failure_mode"].value_counts()
    cum = counts.cumsum() / counts.sum() * 100
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Bar(x=counts.index, y=counts.values, marker_color=ACCENT, name="claims"))
    fig.add_trace(go.Scatter(x=counts.index, y=cum.values, mode="lines+markers", name="cumulative %", line={"color": STATUS["red"]}), secondary_y=True)
    return _layout(fig, "Pareto of failure modes", height=320)


def reserve_bars():
    w = reliability.weibull_all().fillna(0)
    fig = go.Figure(go.Bar(x=w["population"], y=w["reserve_eur"], marker_color=[STATUS["red"], STATUS["amber"], HAIR], text=[f"{v:,.0f} €" for v in w["reserve_eur"]],
                           textposition="outside"))
    return _layout(fig, "Warranty reserve needed (Weibull forecast)", height=300, yaxis={"tickformat": ",.0f"})


# ===========================================================================
# TRACEABILITY
# ===========================================================================
def recall_sankey():
    scope = recall_scope(suspect_batches())
    units = load("units").set_index("serial").loc[scope["serials"]].reset_index()
    flows = units.groupby(["housing_batch", "customer"]).size().reset_index(name="n")
    nodes = list(flows["housing_batch"].unique()) + list(flows["customer"].unique())
    idx = {n: i for i, n in enumerate(nodes)}
    fig = go.Figure(go.Sankey(node={"label": nodes, "pad": 6, "thickness": 10, "color": [STATUS["red"] if n.startswith("B-") else ACCENT for n in nodes]},
                              link={"source": [idx[b] for b in flows["housing_batch"]], "target": [idx[c] for c in flows["customer"]], "value": flows["n"],
                                    "color": "rgba(58,79,184,0.15)"}))
    return _layout(fig, f"Traceability: {scope['units']} affected units from {len(scope['batches'])} suspect batches", height=520)


def recall_map():
    scope = recall_scope(suspect_batches())
    c = scope["customers"]
    fig = go.Figure(go.Scattergeo(lat=[CUSTOMERS[x][1] for x in c["customer"]], lon=[CUSTOMERS[x][2] for x in c["customer"]], mode="markers+text",
                                  text=c["customer"] + " (" + c["units"].astype(str) + ")", textposition="top center",
                                  marker={"size": 8 + c["units"] / 4, "color": STATUS["red"], "line": {"width": 1, "color": "white"}}))
    fig.update_geos(scope="europe", showcountries=True, countrycolor="#D5D9DE", landcolor="#F2F3F5", bgcolor="rgba(0,0,0,0)", showframe=False,
                    lataxis_range=[44, 56], lonaxis_range=[0, 20])
    return _layout(fig, "Where the affected units are", height=440)


def recall_comparison():
    scope = recall_scope(suspect_batches())
    fig = go.Figure(go.Bar(x=["Without traceability (everything)", "With traceability (suspect batches)"],
                           y=[scope["units_without_traceability"] * config.RECALL_VISIT_EUR, scope["cost_eur"]], marker_color=[MUTED, ACCENT],
                           text=[f"{scope['units_without_traceability']} units", f"{scope['units']} units"], textposition="outside"))
    return _layout(fig, "Recall cost: what traceability saves", height=320, yaxis={"tickformat": ",.0f"})


# ===========================================================================
# SERVICE
# ===========================================================================
def route_map():
    plan = service.schedule()["plan"]
    fig = go.Figure()
    palette = [ACCENT, STATUS["amber"], STATUS["green"], STATUS["red"], INK, "#8A93C9", "#7A4E9C", "#1D8C74"]
    for i, (tech, part) in enumerate(plan.groupby("name")):
        base = service.BASES[part["tech_region"].iloc[0]]
        for job in part.itertuples():
            fig.add_trace(go.Scattergeo(lat=[base[0], job.lat], lon=[base[1], job.lon], mode="lines", line={"color": palette[i % 8], "width": 2},
                                        name=tech, showlegend=False, hovertext=f"{tech} -> {job.customer} ({job.job_id})", hoverinfo="text"))
    fig.add_trace(go.Scattergeo(lat=[b[0] for b in service.BASES.values()], lon=[b[1] for b in service.BASES.values()], mode="markers+text",
                                text=list(service.BASES), textposition="bottom center", marker={"size": 12, "color": INK, "symbol": "square"}))
    fig.update_geos(scope="europe", showcountries=True, countrycolor="#D5D9DE", landcolor="#F2F3F5", bgcolor="rgba(0,0,0,0)", showframe=False,
                    lataxis_range=[44, 56], lonaxis_range=[0, 20])
    return _layout(fig, "Optimised technician routes (one colour per technician)", height=460)


def utilisation():
    u = service.schedule()["utilisation_pct"]
    names = load("technicians").set_index("tech_id")["name"]
    fig = go.Figure(go.Bar(x=[names[t] for t in u], y=list(u.values()), marker_color=[STATUS["red"] if v > 95 else ACCENT for v in u.values()],
                           text=[f"{v:.0f} %" for v in u.values()], textposition="outside"))
    return _layout(fig, "Technician utilisation this week", height=300, yaxis={"range": [0, 120]})


def sla_comparison():
    a, b = service.schedule(False), service.schedule(True)
    fig = go.Figure([go.Bar(name="SLA breaches", x=["Each region on its own", "Optimised across regions"], y=[a["sla_breaches"], b["sla_breaches"]],
                            marker_color=[STATUS["red"], STATUS["green"]], text=[a["sla_breaches"], b["sla_breaches"]], textposition="outside")])
    return _layout(fig, "Lending technicians across regions", height=300, showlegend=False)


def spare_forecast():
    f = service.spare_forecast()
    fig = go.Figure([go.Bar(name="simple average", x=f["part"], y=f["average"], marker_color=HAIR),
                     go.Bar(name="Croston", x=f["part"], y=f["croston"], marker_color="#8A93C9"),
                     go.Bar(name="TSB (handles zero months)", x=f["part"], y=f["tsb"], marker_color=ACCENT),
                     go.Bar(name="last 3 months", x=f["part"], y=f["recent_3m"], marker_color=STATUS["amber"])])
    return _layout(fig, "Spare-parts forecast per month", height=320, barmode="group")


# ===========================================================================
# 8D, COST OF POOR QUALITY
# ===========================================================================
def fishbone(causes: dict | None = None):
    """A fishbone (Ishikawa) diagram drawn with lines: the six classic cause categories."""
    causes = causes or {"Machine": "insert worn beyond its life", "Method": "no tool-change interval", "Material": "harder steel batch?",
                        "Man": "operator did not see the drift", "Measurement": "bore gauge OK (GRR 7.8 %)", "Environment": "no effect found"}
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[0, 10], y=[0, 0], mode="lines", line={"color": INK, "width": 3}, hoverinfo="skip"))
    fig.add_annotation(x=10.3, y=0, text="<b>Oil leak at the bore</b>", showarrow=False, xanchor="left")
    for i, (cat, text) in enumerate(causes.items()):
        x, up = 2 + (i % 3) * 3, i < 3
        y = 2 if up else -2
        fig.add_trace(go.Scatter(x=[x - 1, x + 0.6], y=[y, 0], mode="lines", line={"color": ACCENT, "width": 2}, hoverinfo="skip"))
        fig.add_annotation(x=x - 1, y=y * 1.18, text=f"<b>{cat}</b><br>{text}", showarrow=False, font={"size": 11})
    return _layout(fig, "Fishbone: possible causes by category", height=380, showlegend=False, xaxis={"visible": False, "range": [-0.5, 13.5]},
                   yaxis={"visible": False, "range": [-3.2, 3.2]})


def eightd_board(runs: dict):
    """Progress per case and discipline (green = done)."""
    order = ["D1 team", "D2 problem (is / is-not)", "D3 containment", "D4 root cause", "D5 corrective action", "D6 verify", "D7 prevent recurrence",
             "D8 close and recognise the team"]
    cases = list(runs) or ["QC-01"]
    z = [[1 if any(s["discipline"] == d for s in runs.get(c, {}).get("steps", [])) else 0 for d in order] for c in cases]
    fig = go.Figure(go.Heatmap(z=z, x=[d.split(" ")[0] for d in order], y=cases, colorscale=[[0, "#F2F3F5"], [1, STATUS["green"]]], showscale=False, xgap=3, ygap=3))
    return _layout(fig, "8D progress per case", height=260)


def copq_stack():
    c = reliability.copq()
    fig = go.Figure([go.Bar(name=n.replace("_", " "), x=c["month"], y=c[n], marker_color=col) for n, col in
                     [("prevention", STATUS["green"]), ("appraisal", "#8A93C9"), ("internal_failure", STATUS["amber"]), ("external_failure", STATUS["red"])]])
    return _layout(fig, "Cost of poor quality per month (red = failures at the customer)", height=340, barmode="stack", yaxis={"tickformat": ",.0f"})


def copq_pyramid():
    c = reliability.copq()[["prevention", "appraisal", "internal_failure", "external_failure"]].sum()
    fig = go.Figure(go.Funnel(y=[i.replace("_", " ") for i in c.index[::-1]], x=c.values[::-1],
                              marker={"color": [STATUS["red"], STATUS["amber"], "#8A93C9", STATUS["green"]]}))
    return _layout(fig, "Cost of poor quality, July-October", height=300)


# ===========================================================================
# RELEASE 2
# ===========================================================================
def vision_gallery():
    rng = np.random.default_rng(9)
    fig = make_subplots(rows=1, cols=4, subplot_titles=release2.CLASSES)
    for i, kind in enumerate(release2.CLASSES):
        fig.add_trace(go.Heatmap(z=release2.make_image(kind, rng), colorscale="Greys", showscale=False), row=1, col=i + 1)
    fig.update_xaxes(visible=False); fig.update_yaxes(visible=False, autorange="reversed")
    return _layout(fig, "Synthetic inspection images: the four classes", height=260)


def vision_confidence():
    r = release2.inspect_batch()
    fig = go.Figure(go.Histogram(x=r["confidence"], nbinsx=20, marker_color=ACCENT))
    fig.add_vline(x=config.VISION_CONFIDENCE_MIN, line_color=STATUS["red"], annotation_text="below: a person checks")
    return _layout(fig, "Classifier confidence on new parts", height=300)


def voc_clusters():
    c = release2.voice_of_customer()["clusters"]
    fig = go.Figure(go.Bar(x=c["notes"], y=c["top_words"], orientation="h", marker_color=ACCENT, text=c["main_true_topic"], textposition="outside"))
    return _layout(fig, "Voice of the customer: topics found in service notes", height=320, xaxis={"range": [0, max(c["notes"]) * 1.3]})


def fmea_rpn():
    f = release2.fmea_updated()
    fig = go.Figure([go.Bar(name="RPN at design time", x=f["failure_mode"], y=f["rpn_design"], marker_color=HAIR),
                     go.Bar(name="RPN with field data", x=f["failure_mode"], y=f["rpn_field"], marker_color=STATUS["red"])])
    return _layout(fig, "FMEA: field data changes the risk ranking", height=320, barmode="group")


def capa_bars():
    c = release2.capa_effectiveness()
    fig = go.Figure([go.Bar(name="before", x=c["capa_id"], y=c["rate_before_pct"], marker_color=HAIR),
                     go.Bar(name="after", x=c["capa_id"], y=c["rate_after_pct"], marker_color=[STATUS["green"] if e else STATUS["amber"] for e in c["effective"]],
                            text=["proven" if e else "not proven" for e in c["effective"]], textposition="outside")])
    return _layout(fig, "CAPA effectiveness (green = statistically proven)", height=320, barmode="group", yaxis={"title": "defect rate %"})


ALL = [xbar_chart, range_chart, capability_histogram, cpk_trend, gauge_rr_bars, operator_boxes, weibull_plot, failure_forecast, claims_heatmap,
       claim_validation, pareto, reserve_bars, recall_sankey, recall_map, recall_comparison, route_map, utilisation, sla_comparison, spare_forecast,
       fishbone, lambda: eightd_board({}), copq_stack, copq_pyramid, vision_gallery, vision_confidence, voc_clusters, fmea_rpn, capa_bars]
