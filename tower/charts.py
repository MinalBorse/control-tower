"""
charts.py
=========
Every chart of the Control Tower, with ONE shared look (the "werknord" Plotly template).

Colour rules (colour always means something):
    status    green #2E8B57 good, amber #D99A0B watch, red #C0392B act
    copilots  each copilot has its own colour (see COPILOT)
    plan      grey = budget / plan / limit, steel blue = actual
"""

import numpy as np
import plotly.graph_objects as go
import plotly.io as pio

from tower import causal_map
from tower.health import AREA_LABELS, AREAS, DIVISION_LABELS, area_scores, division_scores, trend
from tower.specialists import DEPARTMENTS, ent
from tower.specialists import LABELS, fin

# ---------------------------------------------------------------------------
# Shared style
# ---------------------------------------------------------------------------
INK, MUTED, HAIRLINE = "#1C2429", "#5D6B75", "#D5DCE0"
STEEL, PLAN = "#2F5D7C", "#A9B6BE"
GREEN, AMBER, RED = "#2E8B57", "#D99A0B", "#C0392B"
LIGHT = {"green": GREEN, "amber": AMBER, "red": RED}
COPILOT = {"maintenance": "#5B7FA3", "plan_adherence": "#7A5C99", "otif": "#1D8C74", "sales": "#B07A1A",
           "finance_logistics": "#9B4D5E", "enterprise": "#6B7A2E",
           # Control Tower 4.1: the five newer copilots
           "cyber": "#4C6E91", "scrt": "#3E8E7E", "qse": "#8E6C3E", "o2c": "#B5652B", "procs": "#6B5B95",
           "csr": "#2E86AB", "treasury": "#5D737E", "esg": "#4E8C3A"}
KIND = {"revenue": "#B07A1A", "cost": RED, "cash": "#9B4D5E", "stock": "#5B7FA3", "pallets": "#7A8A96"}
FONT = "Barlow, 'Segoe UI', Arial, sans-serif"
TITLE_FONT = "'Barlow Condensed', 'Arial Narrow', Arial, sans-serif"
SCORE_SCALE = [[0, RED], [0.65, AMBER], [0.85, GREEN], [1, GREEN]]

pio.templates["werknord"] = go.layout.Template(layout={
    "font": {"family": FONT, "color": INK, "size": 13},
    "title": {"font": {"family": TITLE_FONT, "size": 19, "color": INK}, "x": 0, "xanchor": "left"},
    "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
    "colorway": [STEEL, "#B07A1A", "#7A5C99", "#1D8C74", "#9B4D5E", "#7A8A96"],
    "xaxis": {"gridcolor": HAIRLINE, "linecolor": HAIRLINE, "zeroline": False},
    "yaxis": {"gridcolor": HAIRLINE, "linecolor": HAIRLINE, "zeroline": False},
    "legend": {"orientation": "h", "y": -0.18, "font": {"size": 12, "color": MUTED}},
    "margin": {"t": 56, "b": 16, "l": 8, "r": 8},
    "hoverlabel": {"font": {"family": FONT}},
})
pio.templates.default = "werknord"


def _layout(figure: go.Figure, title: str, height: int = 360, **extra) -> go.Figure:
    figure.update_layout(title=title, height=height, **extra)
    return figure


# ===========================================================================
# HEALTH
# ===========================================================================
def health_gauge(score: float) -> go.Figure:
    figure = go.Figure(go.Indicator(
        mode="gauge+number", value=score, number={"font": {"family": TITLE_FONT, "size": 54}},
        gauge={"axis": {"range": [0, 100], "tickcolor": MUTED}, "bar": {"color": INK, "thickness": 0.22},
               "steps": [{"range": [0, 65], "color": "#F2D4D0"}, {"range": [65, 85], "color": "#F6E6C3"},
                         {"range": [85, 100], "color": "#D3EADC"}],
               "threshold": {"line": {"color": INK, "width": 2}, "value": score}}))
    return _layout(figure, "Overall health", height=250, margin={"t": 40, "b": 0, "l": 20, "r": 20})


def area_bars(week: int = 4) -> go.Figure:
    scores = area_scores(week)
    names = list(reversed(AREAS))
    figure = go.Figure(go.Bar(
        x=[scores[a]["score"] for a in names], y=[AREA_LABELS[a] for a in names], orientation="h",
        marker_color=[LIGHT[scores[a]["light"]] for a in names], text=[f"{scores[a]['score']:.0f}" for a in names],
        textposition="outside", hovertext=[scores[a]["detail"] for a in names], hoverinfo="text"))
    figure.add_vline(x=85, line_dash="dot", line_color=MUTED)
    return _layout(figure, f"Health by department, week {week}", height=560, xaxis={"range": [0, 110]}, showlegend=False)


def health_trend() -> go.Figure:
    """Overall score (thick) and the four divisions."""
    data = trend()
    weeks = [f"W{d['week']}" for d in data]
    figure = go.Figure()
    for division, label in DIVISION_LABELS.items():
        figure.add_trace(go.Scatter(x=weeks, y=[d[division] for d in data], name=label, mode="lines", line={"width": 2}))
    figure.add_trace(go.Scatter(x=weeks, y=[d["overall"] for d in data], name="Overall", mode="lines+markers+text",
                                line={"width": 4, "color": INK}, text=[f"{d['overall']:.0f}" for d in data],
                                textposition="top center"))
    figure.add_hrect(y0=85, y1=100, fillcolor=GREEN, opacity=0.06, line_width=0)
    figure.add_hrect(y0=0, y1=65, fillcolor=RED, opacity=0.05, line_width=0)
    return _layout(figure, "Health over October: company and divisions", height=380, yaxis={"range": [0, 105]})


def health_heatmap() -> go.Figure:
    data = trend()
    z = [[d[a] for d in data] for a in AREAS]
    figure = go.Figure(go.Heatmap(z=z, x=[f"W{d['week']}" for d in data], y=[AREA_LABELS[a] for a in AREAS], zmin=0, zmax=100,
                                  colorscale=SCORE_SCALE, text=z, texttemplate="%{text:.0f}", showscale=False, xgap=3, ygap=3))
    return _layout(figure, "All 16 departments by week", height=600, yaxis={"autorange": "reversed"})


def warnings_by_area(warnings: list[dict]) -> go.Figure:
    areas = sorted({w["area"] for w in warnings})
    figure = go.Figure()
    for severity, colour in [("high", RED), ("medium", AMBER), ("low", PLAN)]:
        figure.add_trace(go.Bar(name=severity, x=[AREA_LABELS.get(a, a) for a in areas],
                                y=[sum(1 for w in warnings if w["area"] == a and w["severity"] == severity) for a in areas],
                                marker_color=colour))
    return _layout(figure, "Early warnings by area", height=300, barmode="stack")


# ===========================================================================
# CAUSE MAP
# ===========================================================================
def _flow_value(event_id: str, links) -> float:
    """Money affected from this event onwards (its own effect + everything it leads to)."""
    event = causal_map.events()[event_id]
    return abs(event.impact_eur) + sum(_flow_value(effect, links) for cause, effect, _ in links if cause == event_id)


def cause_sankey() -> go.Figure:
    events = causal_map.events()
    ids = sorted({e for c in causal_map.CHAINS for e in c.event_ids}, key=lambda i: (events[i].stage, i))
    index = {event_id: n for n, event_id in enumerate(ids)}
    src, tgt, val, how = [], [], [], []
    for c in causal_map.CHAINS:
        for cause, effect, text in c.links:
            src.append(index[cause])
            tgt.append(index[effect])
            val.append(max(_flow_value(effect, c.links), 300.0))
            how.append(text)
    labels = [events[i].title + (f"  {events[i].impact_eur:+,.0f} €" if events[i].impact_eur else "") for i in ids]
    figure = go.Figure(go.Sankey(
        arrangement="snap", node={"label": labels, "color": [COPILOT[events[i].specialist] for i in ids], "pad": 14, "thickness": 12,
                                  "line": {"width": 0}},
        link={"source": src, "target": tgt, "value": val, "customdata": how, "color": "rgba(93,107,117,0.18)",
              "hovertemplate": "%{customdata}<br>%{value:,.0f} € affected downstream<extra></extra>"}))
    return _layout(figure, "How problems travelled between the copilots (width = money affected)", height=560)


LANES = {"esg": 13, "treasury": 12, "csr": 11, "procs": 10, "o2c": 9, "qse": 8, "scrt": 7, "cyber": 6, "enterprise": 5, "finance_logistics": 4, "maintenance": 3, "otif": 2,
         "plan_adherence": 1, "sales": 0}


def event_timeline() -> go.Figure:
    events = causal_map.events()
    figure = go.Figure()
    for c in causal_map.CHAINS:
        for cause, effect, text in c.links:
            a, b = events[cause], events[effect]
            figure.add_trace(go.Scatter(x=[a.week, b.week], y=[LANES[a.specialist], LANES[b.specialist]], mode="lines",
                                        line={"color": HAIRLINE, "width": 1.2}, hovertext=text, hoverinfo="text", showlegend=False))
    for specialist, lane in LANES.items():
        evs = [e for e in events.values() if e.specialist == specialist]
        figure.add_trace(go.Scatter(
            x=[e.week for e in evs], y=[lane] * len(evs), mode="markers", name=LABELS[specialist],
            marker={"size": 13, "color": COPILOT[specialist], "line": {"width": 1.5, "color": "white"},
                    "symbol": ["circle" if e.verified else "x" for e in evs]},
            hovertext=[f"<b>{e.title}</b><br>{e.evidence}" for e in evs], hoverinfo="text"))
    return _layout(figure, "When it happened (hover a dot for the evidence)", height=380,
                   xaxis={"tickvals": [1, 2, 3, 4, 4.5], "ticktext": ["Week 1", "Week 2", "Week 3", "Week 4", "Month"], "range": [0.6, 4.9]},
                   yaxis={"tickvals": list(LANES.values()), "ticktext": [LABELS[s].replace(" Copilot", "") for s in LANES]})


def chain_money() -> go.Figure:
    figure = go.Figure()
    reports = [causal_map.chain_report(c) for c in causal_map.CHAINS]
    for kind, label in [("revenue", "Revenue"), ("cost", "Extra cost"), ("cash", "Cash blocked"), ("stock", "Cash in excess stock"),
                        ("pallets", "Pallets open")]:
        figure.add_trace(go.Bar(name=label, x=[r["id"].capitalize() for r in reports],
                                y=[r["impacts"].get(kind, 0) for r in reports], marker_color=KIND[kind]))
    figure.add_hline(y=0, line_color=MUTED)
    return _layout(figure, "Money effects per chain (EUR)", height=380, barmode="relative", yaxis={"tickformat": ",.0f"})


def routing_matrix(table) -> go.Figure:
    names = list(LABELS)
    z = [[1 if n in row["routed"] else 0 for n in names] for row in table.to_dict("records")]
    figure = go.Figure(go.Heatmap(z=z, x=[LABELS[n].replace(" Copilot", "") for n in names], y=[q[:48] for q in table["question"]],
                                  colorscale=[[0, "#F3F5F6"], [1, STEEL]], showscale=False, xgap=2, ygap=2))
    return _layout(figure, "Which copilots were asked, per test question", height=480, yaxis={"autorange": "reversed"})


# ===========================================================================
# FINANCE AND CONTROLLING
# ===========================================================================
def dso_trend() -> go.Figure:
    data = fin.dso_series()
    weeks = [f"W{w}" for w in data["week"]]
    figure = go.Figure([
        go.Bar(x=weeks, y=data["overdue_pct"], name="Overdue share (%)", marker_color="#E7C9C4", yaxis="y2"),
        go.Scatter(x=weeks, y=data["dso_days"], name="DSO (days)", mode="lines+markers+text", line={"color": "#9B4D5E", "width": 3},
                   text=[f"{v:.1f}" for v in data["dso_days"]], textposition="top center"),
    ])
    figure.add_hline(y=fin.config.DSO_TARGET_DAYS, line_dash="dot", line_color=MUTED, annotation_text="DSO target")
    return _layout(figure, "DSO and overdue share", height=340, yaxis={"title": "days", "range": [0, 50]},
                   yaxis2={"overlaying": "y", "side": "right", "title": "%", "range": [0, 40], "showgrid": False})


def receivables_by_customer(week: int = 4) -> go.Figure:
    rows = fin.receivables(week)["customers"]
    names = [r["customer"] for r in rows]
    figure = go.Figure([go.Bar(name="Not yet due", x=names, y=[r["open_eur"] - r["overdue_eur"] for r in rows], marker_color=PLAN),
                        go.Bar(name="Overdue", x=names, y=[r["overdue_eur"] - r["disputed_eur"] for r in rows], marker_color=AMBER),
                        go.Bar(name="Disputed", x=names, y=[r["disputed_eur"] for r in rows], marker_color=RED)])
    return _layout(figure, "Open receivables by customer (EUR)", height=340, barmode="stack", yaxis={"tickformat": ",.0f"})


def payment_heatmap() -> go.Figure:
    data = fin.payment_behaviour()
    figure = go.Figure(go.Heatmap(z=data.values, x=list(data.columns), y=list(data.index), zmid=0, zmin=-10, zmax=25,
                                  colorscale=[[0, "#D3EADC"], [0.3, "#F3F5F6"], [1, RED]], text=data.values,
                                  texttemplate="%{text:+.0f}", showscale=False, xgap=3, ygap=3))
    return _layout(figure, "Days paid after the due date (by invoice month)", height=340)


def ebit_bridge() -> go.Figure:
    p = fin.pnl()
    values = [p["ebit_budget"], p["revenue_actual"] - p["revenue_budget"], p["material_budget"] - p["material_actual"],
              p["costs_budget"] - p["costs_actual"], p["ebit_actual"]]
    figure = go.Figure(go.Waterfall(
        x=["EBIT budget", "Revenue gap", "Lower material cost", "Cost centres", "EBIT actual"],
        measure=["absolute", "relative", "relative", "relative", "total"], y=values,
        text=[f"{v:,.0f}" if i in (0, 4) else f"{v:+,.0f}" for i, v in enumerate(values)],
        textposition="outside", connector={"line": {"color": HAIRLINE}},
        increasing={"marker": {"color": GREEN}}, decreasing={"marker": {"color": RED}}, totals={"marker": {"color": STEEL}}))
    return _layout(figure, f"October EBIT bridge (EUR): {p['ebit_vs_budget_pct']:+.1f} % vs budget", height=380,
                   yaxis={"tickformat": ",.0f"}, showlegend=False)


def cost_center_bars() -> go.Figure:
    rows = fin.cost_centers().sort_values("var_pct")
    figure = go.Figure(go.Bar(x=rows["var_pct"], y=rows["cost_center"], orientation="h",
                              marker_color=[RED if s == "over_budget" else PLAN for s in rows["status"]],
                              text=[f"{v:+.1f} %" for v in rows["var_pct"]], textposition="outside",
                              hovertext=rows["reason"], hoverinfo="text"))
    figure.add_vline(x=fin.config.COST_CENTER_TOLERANCE_PCT, line_dash="dot", line_color=MUTED)
    return _layout(figure, "Cost centres vs budget, October", height=320, showlegend=False,
                   xaxis={"ticksuffix": " %", "range": [-5, 48]})


# ===========================================================================
# STOCK AND PALLETS
# ===========================================================================
def stock_heatmap() -> go.Figure:
    data = fin.coverage_matrix()
    types = fin.stock_status(1).set_index("item")["type"]
    labels = [f"{item} ({'units' if types[item] == 'spare part' else 'weeks'})" for item in data.index]
    figure = go.Figure(go.Heatmap(z=data.values, x=list(data.columns), y=labels, zmin=0, zmax=10,
                                  colorscale=[[0, RED], [0.12, AMBER], [0.25, "#D3EADC"], [0.6, "#D3EADC"], [0.8, AMBER], [1, RED]],
                                  text=data.values, texttemplate="%{text}", showscale=False, xgap=3, ygap=3))
    return _layout(figure, "Stock coverage by week (red = too little or far too much)", height=460, yaxis={"autorange": "reversed"})


def stock_value(week: int = 4) -> go.Figure:
    rows = fin.stock_status(week).sort_values("value_eur", ascending=False)
    figure = go.Figure([go.Bar(name="Needed stock", x=rows["item"], y=rows["value_eur"] - rows["excess_value_eur"], marker_color=PLAN),
                        go.Bar(name="Excess", x=rows["item"], y=rows["excess_value_eur"], marker_color=RED)])
    return _layout(figure, f"Stock value, week {week} (EUR)", height=340, barmode="stack", yaxis={"tickformat": ",.0f"})


def pallet_trend() -> go.Figure:
    data = fin.pallet_series()
    figure = go.Figure()
    for carrier, part in data.groupby("partner"):
        figure.add_trace(go.Scatter(x=[f"W{w}" for w in part["week"]], y=part["balance"], name=carrier, mode="lines+markers+text",
                                    text=part["balance"], textposition="top center", line={"width": 3}))
    figure.add_hline(y=fin.config.PALLET_LIMIT, line_dash="dot", line_color=RED, annotation_text="claim limit")
    return _layout(figure, "Open exchange pallets per carrier", height=320, yaxis={"range": [0, 70]})


# ===========================================================================
# DEPARTMENTS AND THE COMPANY REVIEW
# ===========================================================================
def department_kpis(dept: str) -> go.Figure:
    """KPI scores of one business-function department, week by week, with the traffic-light bands."""
    weeks = ["W1", "W2", "W3", "W4"]
    figure = go.Figure()
    for key, k in DEPARTMENTS[dept]["kpis"].items():
        scores = ent.kpi_scores(dept, key)
        figure.add_trace(go.Scatter(x=weeks, y=scores, name=k["label"], mode="lines+markers", line={"width": 2.5},
                                    hovertext=[f"{v} {k['unit']} (target {k['target']})" for v in k["values"]], hoverinfo="text+name"))
    figure.add_hrect(y0=85, y1=105, fillcolor=GREEN, opacity=0.07, line_width=0)
    figure.add_hrect(y0=-5, y1=65, fillcolor=RED, opacity=0.06, line_width=0)
    return _layout(figure, f"{DEPARTMENTS[dept]['name']}: KPI scores (hover for the real values)", height=360, yaxis={"range": [-5, 105]})


def division_bars(week: int = 4) -> go.Figure:
    data = division_scores(week)
    names = sorted(data, key=lambda d: data[d]["score"])
    figure = go.Figure(go.Bar(x=[DIVISION_LABELS[d] for d in names], y=[data[d]["score"] for d in names],
                              marker_color=[LIGHT[data[d]["light"]] for d in names], text=[f"{data[d]['score']:.0f}" for d in names],
                              textposition="outside", hovertext=[data[d]["detail"] for d in names], hoverinfo="text"))
    return _layout(figure, f"Divisions, week {week}", height=320, yaxis={"range": [0, 110]}, showlegend=False)


def org_chart(review: dict) -> go.Figure:
    """The hierarchical review as a sunburst: company -> divisions -> departments, coloured by score."""
    ids, labels, parents, values, colours = ["company"], ["Werk Nord"], [""], [0], [0]
    for r in review["divisions"]:
        ids.append(r["division"]); labels.append(f"{r['label']} {r['score']:.0f}"); parents.append("company")
        values.append(0); colours.append(r["score"])
        for d in r["departments"]:
            ids.append(d["department"]); labels.append(f"{d['label']} {d['score']:.0f}"); parents.append(r["division"])
            values.append(1); colours.append(d["score"])
    colours[0] = sum(r["score"] for r in review["divisions"]) / len(review["divisions"])
    figure = go.Figure(go.Sunburst(ids=ids, labels=labels, parents=parents, values=values, branchvalues="remainder",
                                   marker={"colors": colours, "colorscale": SCORE_SCALE, "cmin": 0, "cmax": 100},
                                   insidetextorientation="radial"))
    return _layout(figure, "The review team: CEO → 4 division leads → 16 departments", height=520)



# ===========================================================================
# CONTROL TOWER 4.0: governance, risk and compliance
# ===========================================================================
def risk_heatmap():
    """The classic risk matrix: likelihood x impact, each risk a dot, red zone = above appetite."""
    from tower.grc import risk_register
    r = risk_register()
    fig = go.Figure()
    for l in range(1, 6):
        for i in range(1, 6):
            colour = "#F2D4D0" if l * i >= 15 else "#F6E6C3" if l * i >= 8 else "#D3EADC"
            fig.add_shape(type="rect", x0=i - 0.5, x1=i + 0.5, y0=l - 0.5, y1=l + 0.5, fillcolor=colour, line={"color": "white", "width": 2}, layer="below")
    jitter = np.linspace(-0.3, 0.3, len(r))
    fig.add_trace(go.Scatter(x=r["impact"] + jitter, y=r["likelihood"] + jitter[::-1] * 0.6, mode="markers+text", text=r["risk_id"],
                             textposition="top center", textfont={"size": 9}, marker={"size": 12, "color": INK},
                             hovertext=r["title"] + "<br>" + r["impact_eur"].map("{:,} EUR".format), hoverinfo="text"))
    return _layout(fig, "Enterprise risk matrix (red zone = above the risk appetite)", height=520, showlegend=False,
                   xaxis={"title": "impact (1 = < 10k EUR ... 5 = >= 250k EUR)", "tickvals": [1, 2, 3, 4, 5], "range": [0.4, 5.6]},
                   yaxis={"title": "likelihood", "tickvals": [1, 2, 3, 4, 5], "range": [0.4, 5.6]})


def risk_by_source():
    from tower.grc import risk_register
    r = risk_register().groupby("source")["impact_eur"].sum().sort_values()
    fig = go.Figure(go.Bar(x=r.values, y=r.index, orientation="h", marker_color=STEEL, text=[f"{v:,.0f} €" for v in r.values], textposition="outside"))
    return _layout(fig, "Money at risk by copilot", height=360, xaxis={"tickformat": ",.0f"})


def control_results():
    from tower.grc import control_tests
    t = control_tests()
    fig = go.Figure(go.Bar(x=t["control"], y=[1] * len(t), marker_color=[GREEN if p else RED for p in t["passed"]],
                           text=["pass" if p else "FAIL" for p in t["passed"]], textposition="inside",
                           hovertext=t["description"] + "<br>" + t["evidence"], hoverinfo="text"))
    return _layout(fig, "Automated control tests (hover for the evidence)", height=260, yaxis={"visible": False}, showlegend=False)


def copilot_scores():
    from tower.grc import copilot_status
    s = copilot_status()
    colours = [LIGHT["green"] if v >= 85 else LIGHT["amber"] if v >= 65 else LIGHT["red"] for v in s["score"]]
    fig = go.Figure(go.Bar(x=s["copilot"], y=s["score"], marker_color=colours, text=s["headline"], textposition="outside"))
    fig.update_traces(textposition="inside", insidetextanchor="start", textfont={"size": 10})
    return _layout(fig, "The thirteen newer copilots: health score (hover for the headline)", height=420, yaxis={"range": [0, 110]})



# ===========================================================================
# CONTROL TOWER 4.1: processes and platform
# ===========================================================================
def p2p_status():
    from procs import analytics as procs
    m = procs.three_way_match()["status"].value_counts()
    fig = go.Figure(go.Bar(x=m.index, y=m.values, marker_color=[GREEN if i == "ok to pay" else RED for i in m.index], text=m.values, textposition="outside"))
    return _layout(fig, "Three-way match: invoices by result", height=320, showlegend=False)


def sop_heatmap():
    from procs import analytics as procs
    s = procs.sop_plan().pivot(index="line", columns="month", values="utilisation_pct")
    fig = go.Figure(go.Heatmap(z=s.values, x=list(s.columns), y=list(s.index), zmin=70, zmax=110, text=s.values, texttemplate="%{text:.0f} %",
                               colorscale=[[0, "#D3EADC"], [0.6, "#F6E6C3"], [1, RED]], showscale=False, xgap=3, ygap=3))
    return _layout(fig, "S&OP: demand as % of capacity (red = overload)", height=260)


def changeover_bars():
    from procs import analytics as procs
    s = procs.schedule()
    fig = go.Figure([go.Bar(name="changeovers", x=["as entered", "optimised"], y=[s["entered"]["changeovers"], s["optimised"]["changeovers"]], marker_color=STEEL),
                     go.Bar(name="late jobs", x=["as entered", "optimised"], y=[s["entered"]["late_jobs"], s["optimised"]["late_jobs"]], marker_color=AMBER)])
    return _layout(fig, "L3 schedule next week", height=300, barmode="group")


def service_routes():
    from procs import analytics as procs
    t = procs.service_desk()["tickets"]["route"].value_counts()
    fig = go.Figure(go.Bar(x=t.values, y=t.index, orientation="h", marker_color=[GREEN, AMBER, STEEL][:len(t)], text=t.values, textposition="outside"))
    return _layout(fig, "Service desk: who resolves the tickets", height=260, showlegend=False)


def attrition_bars():
    from procs import analytics as procs
    t = procs.attrition_by_team()
    fig = go.Figure(go.Bar(x=t["team"], y=t["avg_risk"], marker_color=[RED if r > 0.15 else STEEL for r in t["avg_risk"]], text=t["avg_risk"], textposition="outside"))
    return _layout(fig, "Average attrition risk by team (teams, never individuals)", height=300, yaxis={"range": [0, 0.4]})


def what_if_bars(results: list[dict]):
    fig = go.Figure(go.Bar(x=[r["label"] for r in results], y=[r["money_avoided_eur"] for r in results],
                           marker_color=[GREEN if v > 0 else RED for v in [r["money_avoided_eur"] for r in results]],
                           text=[f"{r['money_avoided_eur']:+,.0f} €" for r in results], textposition="outside"))
    return _layout(fig, "What if...? Money avoided (net, incl. gains that would not have happened)", height=360, yaxis={"tickformat": ",.0f"})


def follow_up_bars():
    from tower.platform import follow_up
    f = follow_up()
    fig = go.Figure([go.Bar(name="before", x=f["action"].str[:30], y=f["before"], marker_color=PLAN),
                     go.Bar(name="after", x=f["action"].str[:30], y=f["after"], marker_color=[GREEN if e else AMBER for e in f["effective"]])])
    return _layout(fig, "Action follow-up: KPI before and after (green = effective)", height=380, barmode="group")


# Every chart, for the tests (defined last, after all chart functions)
ALL = [p2p_status, sop_heatmap, changeover_bars, service_routes, attrition_bars, follow_up_bars, risk_heatmap, risk_by_source, control_results, copilot_scores, lambda: health_gauge(75), area_bars, division_bars, lambda: department_kpis("marketing"), health_trend, health_heatmap, cause_sankey, event_timeline, chain_money,
       dso_trend, receivables_by_customer, payment_heatmap, ebit_bridge, cost_center_bars, stock_heatmap, stock_value, pallet_trend]
