"""
charts.py
=========
Every chart in the app, in one file. Each function returns a Plotly figure.
Keeping charts here (not inside app.py) makes them easy to read, reuse and test.

Colour rules (colour always MEANS something):
    grey  = budget / plan          steel blue = actual          light blue dashed = last year
    green = good for us (positive)  red = bad for us (negative)  amber = mix effect
"""

import plotly.express as px
import plotly.graph_objects as go

from sales import analytics, config

BUDGET, ACTUAL, LAST_YEAR = "#9AA8B2", "#2F5D7C", "#7FA7C9"
GOOD, BAD, MIX = "#2E7D5B", "#B8322A", "#C98A0B"
REP_COLOURS = {"Anna": "#2F5D7C", "Ben": "#C98A0B", "Clara": "#7A5C99"}
LAYOUT = {"margin": {"t": 50, "b": 10, "l": 10, "r": 10}, "height": 360,
          "legend": {"orientation": "h", "y": -0.15}, "plot_bgcolor": "white"}


def _style(figure: go.Figure, title: str, **extra) -> go.Figure:
    figure.update_layout(title=title, **{**LAYOUT, **extra})
    figure.update_xaxes(showgrid=False)
    figure.update_yaxes(gridcolor="#E3E8EB")
    return figure


def _euro(value: float) -> str:
    return f"{value / 1000:+,.1f}k" if abs(value) >= 1000 else f"{value:+,.0f}"


# ===========================================================================
# SALES VARIANCE CHARTS
# ===========================================================================

def revenue_trend() -> go.Figure:
    """1. Monthly revenue: actual vs budget vs last year."""
    data = analytics.monthly_series()
    figure = go.Figure([
        go.Scatter(x=data["month_name"], y=data["budget_rev"], name="Budget", line={"color": BUDGET, "width": 2}),
        go.Scatter(x=data["month_name"], y=data["actual_rev"], name="Actual", line={"color": ACTUAL, "width": 3}),
        go.Scatter(x=data["month_name"], y=data["ly_rev"], name="Last year", line={"color": LAST_YEAR, "dash": "dash"}),
    ])
    return _style(figure, "Monthly revenue (EUR)", yaxis={"tickformat": ",.0f"})


def cumulative_ytd(month: int) -> go.Figure:
    """2. Year-to-date cumulative revenue up to the selected month."""
    data = analytics.monthly_series()
    data = data[data["month"] <= month]
    figure = go.Figure([
        go.Scatter(x=data["month_name"], y=data["cum_budget_rev"], name="Budget YTD", line={"color": BUDGET}),
        go.Scatter(x=data["month_name"], y=data["cum_actual_rev"], name="Actual YTD", line={"color": ACTUAL, "width": 3},
                   fill="tonexty", fillcolor="rgba(47,93,124,0.08)"),
        go.Scatter(x=data["month_name"], y=data["cum_ly_rev"], name="Last year YTD", line={"color": LAST_YEAR, "dash": "dash"}),
    ])
    return _style(figure, f"Cumulative revenue Jan-{analytics.month_name(month)}", yaxis={"tickformat": ",.0f"})


def pvm_waterfall(p: dict, title: str) -> go.Figure:
    """3. Budget -> price -> volume -> mix -> actual. The classic variance bridge."""
    figure = go.Figure(go.Waterfall(
        x=["Budget", "Price", "Volume", "Mix", "Actual"],
        measure=["absolute", "relative", "relative", "relative", "total"],
        y=[p["budget_rev"], p["price_effect"], p["volume_effect"], p["mix_effect"], p["actual_rev"]],
        text=[f"{p['budget_rev']:,.0f}", _euro(p["price_effect"]), _euro(p["volume_effect"]), _euro(p["mix_effect"]),
              f"{p['actual_rev']:,.0f}"],
        textposition="outside", connector={"line": {"color": "#C5CED4"}},
        increasing={"marker": {"color": GOOD}}, decreasing={"marker": {"color": BAD}},
        totals={"marker": {"color": ACTUAL}},
    ))
    low = min(p["budget_rev"], p["actual_rev"]) * 0.9
    return _style(figure, title, yaxis={"range": [low, max(p["budget_rev"], p["actual_rev"]) * 1.06], "tickformat": ",.0f"},
                  showlegend=False)


def customer_variance_bars(month: int) -> go.Figure:
    """4. Variance vs budget per customer, sorted, green/red."""
    items = sorted(analytics.month_customers(month), key=lambda c: c["var_eur"])
    figure = go.Figure(go.Bar(
        x=[c["var_eur"] for c in items], y=[c["customer"] for c in items], orientation="h",
        marker_color=[GOOD if c["var_eur"] >= 0 else BAD for c in items],
        text=[f"{c['var_pct']:+.1f} %" for c in items], textposition="outside"))
    return _style(figure, f"Variance vs budget by customer, {analytics.month_name(month)} (EUR)",
                  xaxis={"tickformat": ",.0f"}, showlegend=False)


def customer_pvm_stacked(month: int) -> go.Figure:
    """5. Price, volume and mix effect per customer, stacked."""
    items = analytics.month_customers(month)
    names = [c["customer"] for c in items]
    figure = go.Figure([
        go.Bar(name="Price", x=names, y=[c["price_effect"] for c in items], marker_color="#5B7FA3"),
        go.Bar(name="Volume", x=names, y=[c["volume_effect"] for c in items], marker_color=ACTUAL),
        go.Bar(name="Mix", x=names, y=[c["mix_effect"] for c in items], marker_color=MIX),
    ])
    return _style(figure, f"Price, volume and mix effect by customer, {analytics.month_name(month)} (EUR)",
                  barmode="relative", yaxis={"tickformat": ",.0f"})


def actual_budget_ly_bars(month: int) -> go.Figure:
    """6. Budget, actual and last year side by side per customer."""
    items = analytics.month_customers(month)
    names = [c["customer"] for c in items]
    figure = go.Figure([
        go.Bar(name="Budget", x=names, y=[c["budget_rev"] for c in items], marker_color=BUDGET),
        go.Bar(name="Actual", x=names, y=[c["actual_rev"] for c in items], marker_color=ACTUAL),
        go.Bar(name="Last year", x=names, y=[c["ly_rev"] for c in items], marker_color=LAST_YEAR),
    ])
    return _style(figure, f"Budget vs actual vs last year, {analytics.month_name(month)} (EUR)",
                  barmode="group", yaxis={"tickformat": ",.0f"})


def variance_heatmap(group: str = "customer") -> go.Figure:
    """7. Variance % vs budget, rows = customers (or regions), columns = months."""
    matrix = analytics.variance_matrix(group)
    figure = go.Figure(go.Heatmap(
        z=matrix.values, x=matrix.columns, y=matrix.index, zmid=0, zmin=-30, zmax=30,
        colorscale=[[0, BAD], [0.5, "#F3F5F6"], [1, GOOD]], text=matrix.values,
        texttemplate="%{text:+.1f}", colorbar={"title": "%"}))
    return _style(figure, f"Variance vs budget (%) by {group} and month", height=380 if group == "customer" else 260)


def region_bars(month: int) -> go.Figure:
    """8. Actual vs budget per region."""
    rows = analytics.lines()[analytics.lines()["month"] == month]
    regions = {name: analytics.pvm(part) for name, part in rows.groupby("region")}
    names = list(regions)
    figure = go.Figure([
        go.Bar(name="Budget", x=names, y=[regions[n]["budget_rev"] for n in names], marker_color=BUDGET),
        go.Bar(name="Actual", x=names, y=[regions[n]["actual_rev"] for n in names], marker_color=ACTUAL,
               text=[f"{regions[n]['var_pct']:+.1f} %" for n in names], textposition="outside"),
    ])
    return _style(figure, f"Regions, {analytics.month_name(month)} (EUR)", barmode="group", yaxis={"tickformat": ",.0f"})


def product_mix(month: int) -> go.Figure:
    """9. Revenue share per product: budget vs actual (100 % stacked)."""
    rows = analytics.lines()[analytics.lines()["month"] == month].groupby("product")[["budget_rev", "actual_rev"]].sum()
    shares = rows / rows.sum() * 100
    figure = go.Figure([go.Bar(name=product, x=["Budget", "Actual"], y=shares.loc[product].values,
                               text=[f"{v:.0f} %" for v in shares.loc[product].values], textposition="inside")
                        for product in shares.index])
    return _style(figure, f"Product mix (share of revenue), {analytics.month_name(month)}", barmode="stack",
                  yaxis={"ticksuffix": " %"}, colorway=px.colors.qualitative.Safe)


def price_volume_map(month: int) -> go.Figure:
    """10. Each customer-product: quantity gap % (x) vs price gap % (y). Bubble size = actual revenue."""
    rows = analytics.lines()[analytics.lines()["month"] == month].copy()
    rows["qty_gap_pct"] = (rows["actual_qty"] / rows["budget_qty"] - 1) * 100
    rows["price_gap_pct"] = (rows["actual_price"] / rows["budget_price"] - 1) * 100
    rows["label"] = rows["customer"] + " " + rows["product"]
    figure = px.scatter(rows, x="qty_gap_pct", y="price_gap_pct", size="actual_rev", color="region", hover_name="label",
                        text="label", size_max=40, color_discrete_sequence=["#2F5D7C", "#C98A0B", "#7A5C99"])
    figure.update_traces(textposition="top center", textfont_size=9)
    figure.add_hline(y=0, line_color="#C5CED4")
    figure.add_vline(x=0, line_color="#C5CED4")
    return _style(figure, f"Where did quantity and price move? {analytics.month_name(month)}",
                  xaxis={"title": "quantity vs budget (%)", "ticksuffix": " %"},
                  yaxis={"title": "price vs budget (%)", "ticksuffix": " %"}, height=420)


def revenue_treemap(month: int) -> go.Figure:
    """11. Region -> customer -> product, size = actual revenue, colour = variance %."""
    rows = analytics.lines()[analytics.lines()["month"] == month].copy()
    rows["var_pct"] = (rows["actual_rev"] / rows["budget_rev"] - 1) * 100
    figure = px.treemap(rows, path=["region", "customer", "product"], values="actual_rev", color="var_pct",
                        color_continuous_scale=[BAD, "#F3F5F6", GOOD], color_continuous_midpoint=0,
                        range_color=[-30, 30])
    return _style(figure, f"Revenue structure and variance, {analytics.month_name(month)}", height=420)


def customer_trend(customer: str) -> go.Figure:
    """12. One customer's variance % per month, with the 5 % rule lines."""
    trend = analytics.customer_trend(customer)
    figure = go.Figure(go.Bar(x=trend["month_name"], y=trend["var_pct"],
                              marker_color=[GOOD if v >= 0 else BAD for v in trend["var_pct"]],
                              text=[f"{v:+.1f}" for v in trend["var_pct"]], textposition="outside"))
    for level in (config.VARIANCE_PCT, -config.VARIANCE_PCT):
        figure.add_hline(y=level, line_dash="dot", line_color="#7A8A96")
    return _style(figure, f"{customer}: variance vs budget by month (%)", yaxis={"ticksuffix": " %"}, showlegend=False)


# ===========================================================================
# FORECAST ACCURACY CHARTS
# ===========================================================================

def forecast_vs_actual(rep: str | None = None) -> go.Figure:
    """13. Forecast vs actual units by month, per rep (or one rep)."""
    rows = analytics.lines()
    figure = go.Figure()
    for name, part in rows.groupby("rep"):
        if rep and name != rep:
            continue
        monthly = part.groupby("month")[["actual_qty", "forecast_qty"]].sum().reset_index()
        labels = monthly["month"].map(analytics.month_name)
        figure.add_trace(go.Scatter(x=labels, y=monthly["actual_qty"], name=f"{name} actual",
                                    line={"color": REP_COLOURS[name], "width": 3}))
        figure.add_trace(go.Scatter(x=labels, y=monthly["forecast_qty"], name=f"{name} forecast",
                                    line={"color": REP_COLOURS[name], "dash": "dash"}))
    return _style(figure, "Forecast (dashed) vs actual (solid), units", yaxis={"tickformat": ",.0f"})


def bias_bars() -> go.Figure:
    """14. Bias per rep with the +/-10 % rule band."""
    data = analytics.accuracy_by("rep")
    figure = go.Figure(go.Bar(x=data["rep"], y=data["bias_pct"], marker_color=[REP_COLOURS[r] for r in data["rep"]],
                              text=[f"{v:+.1f} %" for v in data["bias_pct"]], textposition="outside"))
    figure.add_hrect(y0=-config.BIAS_PCT, y1=config.BIAS_PCT, fillcolor=GOOD, opacity=0.08, line_width=0)
    return _style(figure, "Forecast bias by rep (+ = too optimistic, green band = OK)",
                  yaxis={"ticksuffix": " %", "range": [-25, 25]}, showlegend=False)


def wape_by(group: str) -> go.Figure:
    """15. WAPE by product (or customer), with the 20 % rule line."""
    data = analytics.accuracy_by(group).sort_values("wape_pct", ascending=False)
    figure = go.Figure(go.Bar(x=data[group], y=data["wape_pct"],
                              marker_color=[BAD if v > config.WAPE_PCT else ACTUAL for v in data["wape_pct"]],
                              text=[f"{v:.1f}" for v in data["wape_pct"]], textposition="outside"))
    figure.add_hline(y=config.WAPE_PCT, line_dash="dot", annotation_text=f"{config.WAPE_PCT:.0f} % rule")
    return _style(figure, f"Forecast error (WAPE %) by {group}", yaxis={"ticksuffix": " %"}, showlegend=False)


def forecast_scatter() -> go.Figure:
    """16. Every customer-product-month: forecast vs actual. Points above the line = over-forecast."""
    rows = analytics.lines()
    figure = px.scatter(rows, x="actual_qty", y="forecast_qty", color="rep", hover_data=["customer", "product", "month_name"],
                        color_discrete_map=REP_COLOURS, opacity=0.75)
    top = max(rows["actual_qty"].max(), rows["forecast_qty"].max()) * 1.05
    figure.add_trace(go.Scatter(x=[0, top], y=[0, top], mode="lines", name="perfect forecast",
                                line={"color": "#7A8A96", "dash": "dot"}))
    return _style(figure, "Forecast vs actual per line (above the line = too optimistic)",
                  xaxis={"title": "actual units"}, yaxis={"title": "forecast units"}, height=420)


def bias_heatmap() -> go.Figure:
    """17. Bias % per rep and month."""
    matrix = analytics.rep_month_bias()
    figure = go.Figure(go.Heatmap(z=matrix.values, x=matrix.columns, y=matrix.index, zmid=0, zmin=-30, zmax=30,
                                  colorscale=[[0, "#7A5C99"], [0.5, "#F3F5F6"], [1, MIX]], text=matrix.values,
                                  texttemplate="%{text:+.0f}", colorbar={"title": "bias %"}))
    return _style(figure, "Bias by rep and month (amber = too high, purple = too low)", height=260)


def accuracy_trend() -> go.Figure:
    """18. Monthly forecast accuracy (100 - WAPE) per rep."""
    figure = go.Figure()
    for rep, part in analytics.lines().groupby("rep"):
        monthly = [(analytics.month_name(m), analytics.accuracy(p)["accuracy_pct"]) for m, p in part.groupby("month")]
        figure.add_trace(go.Scatter(x=[m for m, _ in monthly], y=[a for _, a in monthly], name=rep, mode="lines+markers",
                                    line={"color": REP_COLOURS[rep]}))
    figure.add_hline(y=100 - config.WAPE_PCT, line_dash="dot", annotation_text="80 % (WAPE rule)")
    return _style(figure, "Forecast accuracy by month (100 - WAPE)", yaxis={"ticksuffix": " %", "range": [50, 102]})


def error_distribution() -> go.Figure:
    """19. Spread of % errors per rep (box plot): centre = bias, width = volatility."""
    rows = analytics.lines().copy()
    rows["error_pct"] = (rows["forecast_qty"] / rows["actual_qty"] - 1) * 100
    figure = px.box(rows, x="rep", y="error_pct", color="rep", color_discrete_map=REP_COLOURS, points="all")
    figure.add_hline(y=0, line_color="#7A8A96")
    return _style(figure, "Forecast error per line (%): centre = bias, spread = volatility",
                  yaxis={"ticksuffix": " %"}, showlegend=False)


ALL_CHARTS = [revenue_trend, cumulative_ytd, pvm_waterfall, customer_variance_bars, customer_pvm_stacked,
              actual_budget_ly_bars, variance_heatmap, region_bars, product_mix, price_volume_map, revenue_treemap,
              customer_trend, forecast_vs_actual, bias_bars, wape_by, forecast_scatter, bias_heatmap,
              accuracy_trend, error_distribution]
