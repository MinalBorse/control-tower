"""
charts.py
=========
Every Order-to-Cash chart, in one "ledger" theme: warm off-white paper, deep green ink like a
finance ledger, copper as the single accent. Red = money lost, green = money kept.
"""

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from o2c import analytics as a
from o2c.data_generator import load

INK, MUTED, HAIR = "#1F3A2E", "#5E6B63", "#E4E1D8"
COPPER = "#B5652B"
GOOD, BAD, WARN = "#2E7D4F", "#B3362C", "#C98A1E"
FONT = "'Inter Tight', 'Segoe UI', Arial, sans-serif"
pio.templates["ledger"] = go.layout.Template(layout={
    "font": {"family": FONT, "color": INK, "size": 13}, "paper_bgcolor": "rgba(0,0,0,0)", "plot_bgcolor": "rgba(0,0,0,0)",
    "title": {"font": {"size": 17}, "x": 0, "xanchor": "left"},
    "xaxis": {"gridcolor": HAIR, "linecolor": HAIR, "zeroline": False}, "yaxis": {"gridcolor": HAIR, "linecolor": HAIR, "zeroline": False},
    "legend": {"orientation": "h", "y": -0.2, "font": {"color": MUTED}}, "margin": {"t": 50, "b": 20, "l": 10, "r": 10},
    "colorway": [INK, COPPER, "#7FA08D", WARN, BAD]})
pio.templates.default = "ledger"


def _layout(fig, title, height=360, **extra):
    fig.update_layout(title=title, height=height, **extra)
    return fig


def order_waterfall(order_id: str = "ORD-1077"):
    """From list price to the TRUE margin: every cost of the chain in one bridge."""
    m = a.margins().set_index("order_id").loc[order_id]
    steps = [("List revenue", m["list_revenue"]), ("Discount", -m["discount"]), ("Material", -m["material"]), ("Picking", -m["picking"]),
             ("Freight", -m["freight"]), ("Customs", -m["customs"]), ("Penalty", -m["penalty"]), ("Late payment", -m["financing"]), ("Currency", m["fx"])]
    fig = go.Figure(go.Waterfall(x=[s[0] for s in steps] + ["True margin"], measure=["absolute"] + ["relative"] * (len(steps) - 1) + ["total"],
                                 y=[s[1] for s in steps] + [m["margin"]], text=[f"{v:+,.0f}" for _, v in steps] + [f"{m['margin']:+,.0f}"],
                                 textposition="outside", increasing={"marker": {"color": GOOD}}, decreasing={"marker": {"color": BAD}},
                                 totals={"marker": {"color": INK}}, connector={"line": {"color": HAIR}}))
    return _layout(fig, f"{order_id}: from list price to the true margin (EUR)", height=420, showlegend=False, yaxis={"tickformat": ",.0f"})


def margin_histogram():
    m = a.margins()
    fig = go.Figure(go.Histogram(x=m["margin_pct"], nbinsx=30, marker_color=INK))
    fig.add_vline(x=0, line_color=BAD, annotation_text="loss")
    return _layout(fig, "True margin per order (%)", height=320)


def margin_by_customer():
    m = a.margins().groupby("customer")[["list_revenue", "margin"]].sum().assign(pct=lambda d: d["margin"] / d["list_revenue"] * 100).sort_values("pct")
    fig = go.Figure(go.Bar(x=m["pct"], y=m.index, orientation="h", marker_color=[BAD if p < 15 else INK for p in m["pct"]], text=[f"{p:.1f} %" for p in m["pct"]],
                           textposition="outside"))
    return _layout(fig, "True margin by customer", height=420, xaxis={"title": "%"})


def leakage_by_rep():
    l = a.leakage().groupby("rep")["leakage_eur"].agg(["sum", "count"]).reset_index()
    fig = go.Figure(go.Bar(x=l["rep"], y=l["sum"], marker_color=BAD, text=[f"{c} orders" for c in l["count"]], textposition="outside"))
    return _layout(fig, "Price leakage: discount above policy without approval (EUR)", height=320, yaxis={"tickformat": ",.0f"})


def discount_scatter():
    o = load("orders").merge(load("customers")[["customer", "key", "rep"]], on="customer")
    limit = np.where(o["key"], 10, 5)
    fig = go.Figure(go.Scatter(x=o["list_price"] * o["qty"], y=o["discount_pct"], mode="markers", text=o["order_id"] + " " + o["rep"],
                               marker={"size": 9, "color": [BAD if d > l and not ap else INK for d, l, ap in zip(o["discount_pct"], limit, o["discount_approved"])]}))
    fig.add_hline(y=5, line_dash="dot", line_color=MUTED, annotation_text="standard limit 5 %")
    fig.add_hline(y=10, line_dash="dot", line_color=MUTED, annotation_text="key limit 10 %")
    return _layout(fig, "Discount per order (red = above policy, not approved)", height=360, xaxis={"title": "order value EUR", "tickformat": ",.0f"})


def elasticity_bars():
    e = a.elasticity()
    fig = go.Figure(go.Bar(x=e["product"], y=e["elasticity"], marker_color=[BAD if v < -1.4 else COPPER if v < -1 else INK for v in e["elasticity"]],
                           text=e["meaning"], textposition="outside"))
    return _layout(fig, "Price elasticity (1 % cheaper -> how many % more sold)", height=340)


def demand_curve(product: str = "P-G"):
    h = load("price_history").query("product == @product")
    fig = go.Figure(go.Scatter(x=h["price"], y=h["qty"], mode="markers", marker={"color": INK, "size": 9}))
    slope, intercept = np.polyfit(np.log(h["price"]), np.log(h["qty"]), 1)
    xs = np.linspace(h["price"].min(), h["price"].max(), 40)
    fig.add_trace(go.Scatter(x=xs, y=np.exp(intercept) * xs ** slope, mode="lines", line={"color": COPPER, "width": 3}, name=f"elasticity {slope:.2f}"))
    return _layout(fig, f"Demand curve for {product}", height=320, xaxis={"title": "price EUR"}, yaxis={"title": "units"})


def picking_route(order_id: str = "ORD-1077"):
    p = load("picks").query("order_id == @order_id").sort_values("seq")
    points = list(zip(p["x"], p["y"]))
    best = a.best_route(points)
    fig = go.Figure()
    for path, name, colour, dash in [([a.DOCK] + points + [a.DOCK], f"pick list order ({a._route_length(points):.0f} m)", MUTED, "dot"),
                                     ([a.DOCK] + best + [a.DOCK], f"optimised ({a._route_length(best):.0f} m)", COPPER, "solid")]:
        fig.add_trace(go.Scatter(x=[q[0] for q in path], y=[q[1] for q in path], mode="lines+markers", name=name, line={"color": colour, "dash": dash, "width": 3}))
    fig.add_trace(go.Scatter(x=[0], y=[0], mode="markers+text", text=["dock"], textposition="top right", marker={"size": 14, "color": INK, "symbol": "square"}, showlegend=False))
    return _layout(fig, f"Picking route for {order_id} in the warehouse (metres)", height=380, xaxis={"range": [-3, 63]}, yaxis={"range": [-3, 43]})


def picking_savings():
    p = a.picking()
    fig = go.Figure(go.Histogram(x=p["saving_pct"], nbinsx=25, marker_color=COPPER))
    return _layout(fig, f"Walking saved per order (average {p['saving_pct'].mean():.0f} %)", height=300, xaxis={"title": "%"})


def trucks_chart():
    t = a.loading()
    fig = go.Figure([go.Bar(name="first come, first loaded", x=t["date"], y=t["trucks_now"], marker_color=HAIR),
                     go.Bar(name="optimised (bin packing)", x=t["date"], y=t["trucks_optimised"], marker_color=INK)])
    return _layout(fig, f"Trucks per shipping day: {t['trucks_now'].sum()} -> {t['trucks_optimised'].sum()}", height=320, barmode="group")


def fill_rate():
    t = a.loading()
    now = t["pallets"] / (t["trucks_now"] * 33) * 100
    opt = t["pallets"] / (t["trucks_optimised"] * 33) * 100
    fig = go.Figure([go.Scatter(x=t["date"], y=now, mode="lines+markers", name="now", line={"color": MUTED}),
                     go.Scatter(x=t["date"], y=opt, mode="lines+markers", name="optimised", line={"color": COPPER, "width": 3})])
    return _layout(fig, "Truck fill rate (%)", height=300, yaxis={"range": [0, 105]})


def freight_overcharges():
    f = a.freight_audit().query("status == 'overcharged'")
    fig = go.Figure(go.Bar(x=f["truck"], y=f["overcharge_eur"], marker_color=BAD, text=f["line"], textposition="outside"))
    return _layout(fig, "Freight invoices billed above the contract", height=300)


def customs_status():
    c = a.customs_check()
    counts = c.groupby(["customer", "status"]).size().unstack(fill_value=0)
    fig = go.Figure([go.Bar(name=s, x=counts.index, y=counts[s], marker_color=GOOD if s == "correct" else BAD) for s in counts.columns])
    return _layout(fig, "Export declarations by customer", height=320, barmode="stack")


def fx_lines():
    fx = load("fx")
    fig = go.Figure([go.Scatter(x=fx["date"], y=fx[c] / fx[c].iloc[0] * 100, mode="lines", name=f"{c} per EUR", line={"width": 2.5}) for c in ["USD", "CHF", "GBP"]])
    fig.add_vrect(x0="2026-10-01", x1="2026-10-31", fillcolor=COPPER, opacity=0.07, line_width=0)
    return _layout(fig, "Exchange rates (1 Sep = 100; up = foreign currency weaker)", height=320)


def fx_effect():
    e = a.fx_exposure()
    fig = go.Figure(go.Bar(x=e["currency"], y=e["fx_effect_eur"], marker_color=[GOOD if v > 0 else BAD for v in e["fx_effect_eur"]], text=[f"{v:+,.0f} €" for v in e["fx_effect_eur"]],
                           textposition="outside"))
    return _layout(fig, "Currency effect between invoice and payment", height=300)


def hedge_histogram():
    h = a.hedge_simulation()
    fig = go.Figure([go.Histogram(x=h["unhedged"], name="unhedged", marker_color=BAD, opacity=0.5, nbinsx=60),
                     go.Histogram(x=h["hedged"], name="70 % hedged", marker_color=INK, opacity=0.6, nbinsx=60)])
    return _layout(fig, "Hedging simulation: currency result on 100,000 EUR (narrower = safer)", height=340, barmode="overlay", xaxis={"tickformat": ",.0f"})


def order_timeline(order_id: str = "ORD-1077"):
    o = load("orders").set_index("order_id").loc[order_id]
    p = load("payments").set_index("order_id").loc[order_id]
    d0 = pd.Timestamp(o["date"])
    steps = [("Quote and order", d0, d0 + pd.Timedelta(days=1)), ("Picking (late)", d0 + pd.Timedelta(days=1), d0 + pd.Timedelta(days=2)),
             ("Air freight", d0 + pd.Timedelta(days=2), d0 + pd.Timedelta(days=3)), ("Customs hold", d0 + pd.Timedelta(days=3), d0 + pd.Timedelta(days=6)),
             ("Delivered late", d0 + pd.Timedelta(days=6), d0 + pd.Timedelta(days=7)),
             ("Payment terms", pd.Timestamp(p["invoice_date"]), pd.Timestamp(p["due_date"])), ("Paid late", pd.Timestamp(p["due_date"]), pd.Timestamp(p["paid_date"]))]
    fig = go.Figure()
    for i, (name, s, e) in enumerate(steps):
        fig.add_trace(go.Bar(x=[(e - s).days or 1], y=[name], base=[s], orientation="h", marker_color=BAD if "late" in name or "hold" in name else INK, showlegend=False))
    return _layout(fig, f"{order_id}: what happened when", height=340, yaxis={"autorange": "reversed"}, xaxis={"type": "date"})


def cash_by_week():
    p = load("payments").merge(a.margins()[["order_id", "list_revenue", "discount"]], on="order_id")
    p["week"] = pd.to_datetime(p["paid_date"]).dt.to_period("W").astype(str)
    w = (p.assign(cash=p["list_revenue"] - p["discount"]).groupby("week")["cash"].sum()).reset_index()
    fig = go.Figure(go.Bar(x=w["week"], y=w["cash"], marker_color=INK))
    return _layout(fig, "Cash received per week (EUR)", height=300, yaxis={"tickformat": ",.0f"})


ALL = [order_waterfall, margin_histogram, margin_by_customer, leakage_by_rep, discount_scatter, elasticity_bars, demand_curve, picking_route,
       picking_savings, trucks_chart, fill_rate, freight_overcharges, customs_status, fx_lines, fx_effect, hedge_histogram, order_timeline, cash_by_week]
