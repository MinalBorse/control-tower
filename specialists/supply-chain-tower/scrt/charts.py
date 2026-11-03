"""
charts.py
=========
Every chart of the Supply Chain Risk and Sustainability Tower, in ONE light "atlas" theme.

Design idea: an atlas. The world map is the heart of the app, so the look is calm navy ink on
pale paper with one teal accent. Colour always MEANS something:
    risk   red = act, amber = watch, green = fine
    tiers  tier 1 dark navy, tier 2 teal, tier 3 light slate (the further away, the lighter)
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from scrt import esg, network, optimizer, risk_scores, verification
from scrt.data_generator import load

INK, MUTED, HAIRLINE, PAPER = "#13233A", "#55657A", "#DCE2E8", "#F5F7F9"
TEAL = "#0F7C8C"
RISK = {"red": "#C73E3A", "amber": "#D9902F", "green": "#3A8F5C"}
TIER = {1: "#13233A", 2: "#0F7C8C", 3: "#8EA3B5"}
FONT = "'Source Sans 3', 'Segoe UI', Arial, sans-serif"

pio.templates["atlas"] = go.layout.Template(layout={
    "font": {"family": FONT, "color": INK, "size": 13}, "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
    "title": {"font": {"size": 17}, "x": 0, "xanchor": "left"},
    "xaxis": {"gridcolor": HAIRLINE, "linecolor": HAIRLINE, "zeroline": False},
    "yaxis": {"gridcolor": HAIRLINE, "linecolor": HAIRLINE, "zeroline": False},
    "legend": {"orientation": "h", "y": -0.2, "font": {"color": MUTED}}, "margin": {"t": 50, "b": 20, "l": 10, "r": 10},
    "colorway": [INK, TEAL, "#8EA3B5", RISK["amber"], RISK["red"]]})
pio.templates.default = "atlas"


def _layout(fig, title, height=360, **extra):
    fig.update_layout(title=title, height=height, **extra)
    return fig


def _geo(fig):
    fig.update_geos(showcountries=True, countrycolor="#C9D3DC", landcolor="#E9EEF2", showocean=True, oceancolor="#F5F7F9",
                    bgcolor="rgba(0,0,0,0)", projection_type="natural earth", showframe=False)
    return fig


# ===========================================================================
# OVERVIEW
# ===========================================================================
def health_gauge(score: float):
    fig = go.Figure(go.Indicator(mode="gauge+number", value=score, number={"font": {"size": 50, "color": INK}},
        gauge={"axis": {"range": [0, 100]}, "bar": {"color": INK, "thickness": 0.22},
               "steps": [{"range": [0, 50], "color": "#F2D9D7"}, {"range": [50, 75], "color": "#F6E7CF"}, {"range": [75, 100], "color": "#D7EBDF"}]}))
    return _layout(fig, "Network health", height=250)


def supplier_map():
    """THE map: every supplier (size = revenue at risk, colour = risk), plus active hazards as circles."""
    t = risk_scores.supplier_scores().merge(load("suppliers")[["supplier_id", "lat", "lon", "city"]], on="supplier_id")
    fig = go.Figure()
    for h in load("hazards").itertuples():                       # hazard radius as a circle of points
        angles = np.linspace(0, 2 * np.pi, 60)
        lat = h.lat + (h.radius_km / 111) * np.sin(angles)
        lon = h.lon + (h.radius_km / (111 * np.cos(np.radians(h.lat)))) * np.cos(angles)
        fig.add_trace(go.Scattergeo(lat=lat, lon=lon, mode="lines", fill="toself", fillcolor="rgba(199,62,58,0.15)",
                                    line={"color": RISK["red"], "width": 1}, name=f"{h.type} {h.area}", hoverinfo="name"))
    fig.add_trace(go.Scattergeo(lat=t["lat"], lon=t["lon"], mode="markers", name="suppliers",
                                marker={"size": 8 + t["revenue_at_risk_eur"] / 15000, "color": [RISK[l] for l in t["light"]],
                                        "line": {"width": 1, "color": "white"}},
                                hovertext=t["name"] + " (tier " + t["tier"].astype(str) + ", " + t["city"] + ")<br>risk " + t["overall"].astype(str),
                                hoverinfo="text"))
    fig.add_trace(go.Scattergeo(lat=[52.37], lon=[9.73], mode="markers+text", text=["Werk Nord"], textposition="top center",
                                marker={"size": 14, "color": TEAL, "symbol": "star"}, name="Werk Nord"))
    return _layout(_geo(fig), "Where our supply chain is exposed (size = revenue at risk, red circles = hazards)", height=520, showlegend=False)


def top_risks(n: int = 12):
    t = risk_scores.supplier_scores().head(n).iloc[::-1]
    fig = go.Figure(go.Bar(x=t["overall"], y=t["name"] + " (T" + t["tier"].astype(str) + ")", orientation="h",
                           marker_color=[RISK[l] for l in t["light"]], text=t["main_driver"], textposition="outside"))
    return _layout(fig, "Riskiest suppliers (label = main driver)", height=440, xaxis={"range": [0, 115]})


def risk_dimensions():
    t = risk_scores.supplier_scores().head(10)
    fig = go.Figure(go.Heatmap(z=t[risk_scores.DIMENSIONS].values, x=risk_scores.DIMENSIONS, y=t["name"], zmin=0, zmax=100,
                               colorscale=[[0, "#EEF2F5"], [0.5, "#F2C98A"], [1, RISK["red"]]], text=t[risk_scores.DIMENSIONS].values,
                               texttemplate="%{text:.0f}", showscale=False, xgap=3, ygap=3))
    return _layout(fig, "Risk dimensions of the top 10 suppliers", height=400, yaxis={"autorange": "reversed"})


def kraljic():
    t = risk_scores.supplier_scores()
    fig = go.Figure(go.Scatter(x=t["overall"], y=t["profit_impact"], mode="markers+text", text=t["name"].str.split().str[0],
                               textposition="top center", textfont={"size": 10},
                               marker={"size": 12, "color": [TIER[x] for x in t["tier"]]}))
    for x, y, label in [(75, 90, "STRATEGIC"), (75, 10, "BOTTLENECK"), (20, 90, "LEVERAGE"), (20, 10, "ROUTINE")]:
        fig.add_annotation(x=x, y=y, text=label, showarrow=False, font={"color": MUTED, "size": 12})
    fig.add_vline(x=50, line_dash="dot", line_color=MUTED); fig.add_hline(y=40, line_dash="dot", line_color=MUTED)
    return _layout(fig, "Kraljic matrix: supply risk vs profit impact (colour = tier)", height=440,
                   xaxis={"title": "supply risk", "range": [0, 100]}, yaxis={"title": "profit impact", "range": [-5, 105]})


def risk_by_tier():
    t = risk_scores.supplier_scores()
    counts = t.groupby(["tier", "light"]).size().unstack(fill_value=0)
    fig = go.Figure([go.Bar(name=light, x=[f"Tier {i}" for i in counts.index], y=counts.get(light, 0), marker_color=RISK[light])
                     for light in ("red", "amber", "green")])
    return _layout(fig, "Risk by tier: the deeper tiers hide risks", height=320, barmode="stack")


# ===========================================================================
# NETWORK
# ===========================================================================
def network_graph(highlight: str = "S11"):
    """Tiers as columns (tier 3 left ... products right); the chain from a supplier is highlighted."""
    g = network.graph()
    suppliers = load("suppliers").set_index("supplier_id")
    column = {n: (3 - int(suppliers.loc[n, "tier"])) if n in suppliers.index else (3 if g.nodes[n]["kind"] == "component" else 4) for n in g.nodes}
    positions = {}
    for col in range(5):
        members = sorted(n for n in g.nodes if column[n] == col)
        for i, n in enumerate(members):
            positions[n] = (col, -i * (30 / max(len(members), 1)))
    chain = set(network.nx.descendants(g, highlight)) | {highlight} if highlight in g else set()
    edge_x, edge_y, hot_x, hot_y = [], [], [], []
    for a, b in g.edges():
        xs, ys = [positions[a][0], positions[b][0], None], [positions[a][1], positions[b][1], None]
        if a in chain and b in chain:                       # edges on the highlighted chain are drawn in red
            hot_x += xs; hot_y += ys
        else:
            edge_x += xs; edge_y += ys
    nodes = list(g.nodes)
    colour = [TIER.get(int(suppliers.loc[n, "tier"]), MUTED) if n in suppliers.index else (TEAL if g.nodes[n]["kind"] == "component" else INK) for n in nodes]
    fig = go.Figure([go.Scatter(x=edge_x, y=edge_y, mode="lines", line={"color": HAIRLINE, "width": 1}, hoverinfo="none"),
                     go.Scatter(x=hot_x, y=hot_y, mode="lines", line={"color": RISK["red"], "width": 3}, hoverinfo="none"),
                     go.Scatter(x=[positions[n][0] for n in nodes], y=[positions[n][1] for n in nodes], mode="markers+text",
                                text=[g.nodes[n]["name"][:18] for n in nodes], textposition="middle right", textfont={"size": 9},
                                marker={"size": 11, "color": colour, "line": {"width": [3 if n == highlight else 0 for n in nodes], "color": RISK["red"]}},
                                hoverinfo="text")])
    return _layout(fig, f"Multi-tier network: the chain from {g.nodes[highlight]['name']} to our products", height=640, showlegend=False,
                   xaxis={"tickvals": [0, 1, 2, 3, 4], "ticktext": ["Tier 3", "Tier 2", "Tier 1", "Components", "Products"], "range": [-0.3, 4.9]},
                   yaxis={"visible": False})


def supply_sankey():
    """Spend-free view of dependency: tier 3 -> tier 2 -> tier 1 -> component -> product, width = revenue at risk."""
    g = network.graph()
    table = network.resilience_table().set_index("supplier_id")
    nodes = list(g.nodes)
    index = {n: i for i, n in enumerate(nodes)}
    src, tgt, val = [], [], []
    for a, b in g.edges():
        src.append(index[a]); tgt.append(index[b])
        val.append(max(float(table.loc[a, "revenue_at_risk_eur"]) if a in table.index else 20000.0, 2000.0))
    fig = go.Figure(go.Sankey(node={"label": [g.nodes[n]["name"][:20] for n in nodes], "pad": 8, "thickness": 10,
                                    "color": [TIER.get(g.nodes[n].get("tier"), TEAL) for n in nodes]},
                              link={"source": src, "target": tgt, "value": val, "color": "rgba(19,35,58,0.12)"}))
    return _layout(fig, "How dependency flows to our products (width = revenue at risk)", height=620)


def concentration_bars():
    t = network.concentration()
    fig = go.Figure(go.Bar(x=t["component"], y=t["hhi"], marker_color=[RISK["red"] if h >= 8000 else RISK["amber"] if h >= 5000 else RISK["green"] for h in t["hhi"]],
                           text=t["suppliers"].astype(str) + " supplier(s)", textposition="outside"))
    return _layout(fig, "Concentration per component (HHI: 10,000 = single source)", height=320, yaxis={"range": [0, 11500]})


def bom_heatmap():
    comps = load("components")
    products = list(load("products")["product"])
    z = [[1 if p in c.used_in.split("|") else 0 for p in products] for c in comps.itertuples()]
    fig = go.Figure(go.Heatmap(z=z, x=products, y=comps["component"], colorscale=[[0, "#EEF2F5"], [1, TEAL]], showscale=False, xgap=3, ygap=3))
    return _layout(fig, "Bill of materials: which product uses which component", height=320)


# ===========================================================================
# RESILIENCE
# ===========================================================================
def tts_ttr():
    """The core resilience chart: a dumbbell per supplier from time to survive to time to recover."""
    t = network.resilience_table().head(14).iloc[::-1]
    fig = go.Figure()
    for r in t.itertuples():
        fig.add_trace(go.Scatter(x=[r.tts_days, r.ttr_days], y=[r.name] * 2, mode="lines",
                                 line={"color": RISK["red"] if r.gap_days > 0 else RISK["green"], "width": 4}, hoverinfo="skip"))
    fig.add_trace(go.Scatter(x=t["tts_days"], y=t["name"], mode="markers", name="time to survive", marker={"size": 12, "color": TEAL}))
    fig.add_trace(go.Scatter(x=t["ttr_days"], y=t["name"], mode="markers", name="time to recover", marker={"size": 12, "color": INK}))
    return _layout(fig, "Time to survive vs time to recover (red line = production would stop)", height=520, xaxis={"title": "days"})


def gap_revenue():
    t = network.resilience_table().query("gap_days > 0").head(12)
    fig = go.Figure(go.Bar(x=t["name"], y=t["revenue_at_risk_eur"], marker_color=[TIER[x] for x in t["tier"]],
                           text=t["gap_days"].astype(str) + " d", textposition="outside"))
    return _layout(fig, "Revenue at risk if each supplier stopped today (label = gap)", height=360, yaxis={"tickformat": ",.0f"})


def disruption_histogram():
    scores = risk_scores.supplier_scores().set_index("supplier_id")
    sims = network.simulate_disruptions({sid: float(s) / 400 for sid, s in scores["overall"].items()})
    fig = go.Figure(go.Histogram(x=sims["loss_eur"][sims["loss_eur"] > 0], nbinsx=50, marker_color=TEAL))
    return _layout(fig, "Simulated yearly disruption losses (5,000 years)", height=320, xaxis={"tickformat": ",.0f", "title": "EUR"})


def disruption_exceedance():
    scores = risk_scores.supplier_scores().set_index("supplier_id")
    loss = network.simulate_disruptions({sid: float(s) / 400 for sid, s in scores["overall"].items()})["loss_eur"]
    levels = np.linspace(0, loss.quantile(0.995), 50)
    fig = go.Figure(go.Scatter(x=levels, y=[(loss > l).mean() * 100 for l in levels], mode="lines", fill="tozeroy",
                               line={"color": RISK["red"], "width": 3}, fillcolor="rgba(199,62,58,0.12)"))
    return _layout(fig, "Chance of losing MORE than X in a year", height=320, xaxis={"tickformat": ",.0f", "title": "EUR"}, yaxis={"title": "%"})


# ===========================================================================
# NEWS AND HAZARDS
# ===========================================================================
def verification_funnel():
    news = verification.verified_news()
    stages = [("All news", len(news)), ("Fresh (not stale)", int((news["status"] != "stale").sum())),
              ("About OUR supplier", int(news["status"].isin(["verified", "unconfirmed"]).sum())),
              ("Confirmed by a 2nd source", int((news["status"] == "verified").sum()))]
    fig = go.Figure(go.Funnel(y=[s[0] for s in stages], x=[s[1] for s in stages], marker={"color": [MUTED, "#8EA3B5", TEAL, INK]}))
    return _layout(fig, "News verification funnel", height=300)


def news_timeline():
    news = verification.verified_news()
    news = news[news["status"] != "stale"]
    colours = {"verified": INK, "unconfirmed": RISK["amber"], "not our supplier": "#B5C0CA"}
    fig = go.Figure()
    for status, part in news.groupby("status"):
        fig.add_trace(go.Scatter(x=pd.to_datetime(part["date"]), y=part["topic"], mode="markers", name=status,
                                 marker={"size": 14, "color": colours.get(status, MUTED)}, hovertext=part["title"], hoverinfo="text"))
    return _layout(fig, "News by topic and day (colour = verification)", height=320)


def hazard_distances():
    t = verification.hazard_exposure()
    fig = go.Figure([go.Bar(name="distance to nearest supplier", x=t["area"], y=t["distance_km"], marker_color=[RISK["red"] if e else "#B5C0CA" for e in t["exposed"]]),
                     go.Scatter(name="hazard radius", x=t["area"], y=t["radius_km"], mode="markers", marker={"size": 14, "color": INK, "symbol": "line-ew-open"})])
    return _layout(fig, "Hazards: is any supplier inside the radius? (red = exposed)", height=320, yaxis={"title": "km"})


def port_delays():
    t = load("ports")
    fig = go.Figure(go.Bar(x=t["port"], y=t["delay_days"], marker_color=[RISK["red"] if d >= 3 else TEAL for d in t["delay_days"]], text=t["status"], textposition="outside"))
    return _layout(fig, "Port delays (days)", height=300, yaxis={"range": [0, 8]})


# ===========================================================================
# FINANCIAL AND COMMODITIES
# ===========================================================================
def credit_heatmap():
    credit = load("credit")
    names = load("suppliers").set_index("supplier_id")["name"]
    pivot = credit.pivot(index="supplier_id", columns="month", values="rating")
    z = pivot.map(lambda r: verification.RATING_SCALE.index(r))
    fig = go.Figure(go.Heatmap(z=z.values, x=list(pivot.columns), y=[names[i] for i in pivot.index], text=pivot.values, texttemplate="%{text}",
                               colorscale=[[0, "#D7EBDF"], [0.5, "#F6E7CF"], [1, RISK["red"]]], zmin=0, zmax=6, showscale=False, xgap=2, ygap=2))
    return _layout(fig, "Credit ratings of tier-1 suppliers by month", height=400)


def days_late():
    credit = load("credit")
    names = load("suppliers").set_index("supplier_id")["name"]
    fig = go.Figure()
    for sid, part in credit.groupby("supplier_id"):
        fig.add_trace(go.Scatter(x=part["month"], y=part["days_late"], mode="lines", name=names[sid],
                                 line={"width": 4 if part["days_late"].max() > 10 else 1.5, "color": RISK["red"] if part["days_late"].max() > 10 else "#B5C0CA"}))
    return _layout(fig, "Days late paying their own suppliers (a distress signal)", height=320, showlegend=False)


def commodity_lines():
    t = load("commodities")
    fig = go.Figure([go.Scatter(x=t["month"], y=t[c], mode="lines", name=c, line={"width": 2.5}) for c in ["steel", "copper", "tin", "resin", "energy"]])
    fig.add_hline(y=100, line_dash="dot", line_color=MUTED)
    return _layout(fig, "Commodity price index (January = 100)", height=320)


# ===========================================================================
# ESG
# ===========================================================================
def scope3_treemap():
    """Tier boxes containing their suppliers; box size = t CO2 (the corrected value if the unit looks wrong)."""
    t = esg.scope3()
    labels = ["Tier 1", "Tier 2", "Tier 3"] + list(t["name"])
    parents = ["", "", ""] + ["Tier " + str(x) for x in t["tier"]]
    values = [0, 0, 0] + list(t["tco2_if_mwh"])
    colours = ["#EEF2F5"] * 3 + [RISK["red"] if not ok else TIER[x] for ok, x in zip(t["plausible"], t["tier"])]
    fig = go.Figure(go.Treemap(labels=labels, parents=parents, values=values, marker={"colors": colours}))
    return _layout(fig, "Scope 3 emissions by supplier (t CO2; red = data to be confirmed)", height=420)


def emissions_switch():
    e = esg.energy_switch_effect()
    fig = go.Figure(go.Waterfall(x=["Before (grid mix)", "Switch to coal", "After"], measure=["absolute", "relative", "total"],
                                 y=[e["tco2_before"], e["tco2_after"] - e["tco2_before"], e["tco2_after"]],
                                 text=[f"{e['tco2_before']}", f"+{e['tco2_after'] - e['tco2_before']:.0f}", f"{e['tco2_after']}"],
                                 increasing={"marker": {"color": RISK["red"]}}, totals={"marker": {"color": INK}}, connector={"line": {"color": HAIRLINE}}))
    return _layout(fig, f"Folien KG after its switch to coal: +{e['increase_pct']} % CO2", height=320, showlegend=False)


def energy_mix():
    t = load("emissions")["energy_source"].value_counts()
    colours = {"coal": RISK["red"], "gas": RISK["amber"], "grid mix": "#8EA3B5", "renewable": RISK["green"], "unknown": "#DCE2E8"}
    fig = go.Figure(go.Bar(x=t.index, y=t.values, marker_color=[colours[i] for i in t.index]))
    return _layout(fig, "Suppliers by energy source", height=300)


def lksg_bars():
    t = esg.lksg_assessment().head(12).iloc[::-1]
    colours = {"high": RISK["red"], "medium": RISK["amber"], "low": RISK["green"]}
    fig = go.Figure(go.Bar(x=t["score"], y=t["name"], orientation="h", marker_color=[colours[l] for l in t["level"]], text=t["level"], textposition="outside"))
    return _layout(fig, "LkSG risk analysis (due diligence)", height=420, xaxis={"range": [0, 145]})


def lksg_country_heatmap():
    t = esg.lksg_assessment()
    pivot = t.pivot_table(index="country", columns="tier", values="score", aggfunc="max").fillna(0)
    fig = go.Figure(go.Heatmap(z=pivot.values, x=[f"Tier {c}" for c in pivot.columns], y=pivot.index, colorscale=[[0, "#EEF2F5"], [1, RISK["red"]]],
                               text=pivot.values, texttemplate="%{text:.0f}", showscale=False, xgap=3, ygap=3))
    return _layout(fig, "Highest LkSG risk score by country and tier", height=400)


def abatement_curve():
    """Marginal abatement cost curve: bar WIDTH = tonnes avoided, HEIGHT = cost per tonne."""
    t = esg.abatement_curve()
    left = np.concatenate([[0], np.cumsum(t["tco2_avoided"].values)[:-1]])
    fig = go.Figure(go.Bar(x=left + t["tco2_avoided"].values / 2, y=t["eur_per_tco2"], width=t["tco2_avoided"], marker_color=TEAL,
                           marker_line={"color": "white", "width": 2}, hovertext=t["measure"], hoverinfo="text+y"))
    return _layout(fig, "Decarbonisation: cheapest measures first (width = t CO2 avoided)", height=340,
                   xaxis={"title": "cumulative t CO2 avoided per year"}, yaxis={"title": "EUR per t CO2"})


# ===========================================================================
# MITIGATION
# ===========================================================================
def optimizer_frontier():
    f = optimizer.frontier()
    fig = go.Figure([go.Scatter(x=f["budget"], y=f["risk_removed"], mode="lines+markers", name="optimizer (exact)", line={"color": TEAL, "width": 3}),
                     go.Scatter(x=f["budget"], y=f["greedy"], mode="lines", name="rule of thumb (greedy)", line={"color": MUTED, "dash": "dash"})])
    return _layout(fig, "Risk removed per budget: the optimizer vs a rule of thumb", height=340,
                   xaxis={"tickformat": ",.0f", "title": "budget EUR"}, yaxis={"tickformat": ",.0f", "title": "expected loss removed EUR"})


def chosen_actions(budget: float = 150_000):
    o = optimizer.optimise(budget)["chosen"]
    fig = go.Figure([go.Bar(name="cost", x=o["action"].str[:38], y=o["cost_eur"], marker_color=MUTED),
                     go.Bar(name="risk removed", x=o["action"].str[:38], y=o["risk_reduction_eur"], marker_color=TEAL)])
    return _layout(fig, f"Best set of actions for {budget:,.0f} EUR", height=380, barmode="group", yaxis={"tickformat": ",.0f"})


def handoff_flow(handoffs: list[dict]):
    names = ["start"] + [h["from"] for h in handoffs] + ["challenger"]
    fig = go.Figure(go.Scatter(x=list(range(len(names))), y=[0] * len(names), mode="markers+text+lines", text=names, textposition="top center",
                               marker={"size": 26, "color": [MUTED] + [TEAL] * len(handoffs) + [INK]}, line={"color": HAIRLINE, "width": 2},
                               hovertext=["case opened"] + [h["reason"] for h in handoffs] + ["checks the case is real"], hoverinfo="text"))
    return _layout(fig, "Analyst swarm: who handed the case to whom", height=220, xaxis={"visible": False}, yaxis={"visible": False})


def options_chart(impact: dict, options: list[dict]):
    labels = ["Do nothing (revenue at risk)"] + [o["action"][:45] for o in options]
    values = [impact.get("revenue_at_risk_eur", 0)] + [o["cost_eur"] for o in options]
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", marker_color=[RISK["red"]] + [TEAL] * len(options),
                           text=[f"{v:,.0f} €" for v in values], textposition="outside"))
    return _layout(fig, "Cost of doing nothing vs each action", height=260, yaxis={"autorange": "reversed"})


ALL = [lambda: health_gauge(62), supplier_map, top_risks, risk_dimensions, kraljic, risk_by_tier, network_graph, supply_sankey,
       concentration_bars, bom_heatmap, tts_ttr, gap_revenue, disruption_histogram, disruption_exceedance, verification_funnel,
       news_timeline, hazard_distances, port_delays, credit_heatmap, days_late, commodity_lines, scope3_treemap, emissions_switch,
       energy_mix, lksg_bars, lksg_country_heatmap, abatement_curve, optimizer_frontier, chosen_actions]
