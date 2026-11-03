"""
app.py
======
The Werk Nord Order-to-Cash Command Center. Run:   uv run streamlit run app.py
13 pages. Sign-in is SIMULATED: pick a role (logistics planner, customs officer, sales manager, treasurer, CFO).
"""

import pandas as pd
import streamlit as st

from o2c import analytics as a
from o2c import charts, config
from o2c.llm import COST_TRACKER

st.set_page_config(page_title="Werk Nord Order-to-Cash", page_icon="💶", layout="wide")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter+Tight:wght@400;600;700&family=IBM+Plex+Mono:wght@500&display=swap');
html, body, [class*="css"], .stMarkdown, button, input { font-family: 'Inter Tight', 'Segoe UI', Arial, sans-serif !important; }
.stApp { background: #FAF8F3; }
section[data-testid="stSidebar"] { background: #1F3A2E; }
section[data-testid="stSidebar"] * { color: #EDEBE4 !important; }
h1, h2, h3 { color: #1F3A2E !important; }
.lg-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin: 4px 0 16px; }
.lg-tile { background: #FFFFFF; border: 1px solid #E4E1D8; border-radius: 6px; padding: 12px 14px; }
.lg-tile .t { color: #5E6B63; font-size: 0.85rem; } .lg-tile .v { font-family: 'IBM Plex Mono', monospace; font-size: 1.6rem; color: #1F3A2E; }
.lg-tile .n { color: #5E6B63; font-size: 0.8rem; }
</style>""", unsafe_allow_html=True)


def show(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def tiles(items):
    html = "".join(f'<div class="lg-tile" style="border-top: 3px solid {c}"><div class="t">{t}</div><div class="v">{v}</div><div class="n">{n}</div></div>'
                   for t, v, n, c in items)
    st.markdown(f'<div class="lg-tiles">{html}</div>', unsafe_allow_html=True)


st.session_state.setdefault("runs", {})
PAGES = ["Overview", "Order margins", "Pricing & leakage", "Warehouse picking", "Truck loading", "Freight audit", "Customs",
         "Currency & hedging", "Cash", "Order cases", "Ask", "Evaluation", "About"]
with st.sidebar:
    st.markdown("### 💶 Werk Nord\n**Order-to-Cash Command Center**")
    page = st.radio("Navigation", PAGES, label_visibility="collapsed")
    st.markdown("---")
    role = st.selectbox("Signed in as (simulated)", list(config.ROLE_RANK))
    st.caption(f"LLM calls {COST_TRACKER.summary()['llm_calls']}")

m = a.margins()
if page == "Overview":
    st.title("Did our orders make money?")
    lk, t, p, f = a.leakage(), a.loading(), a.picking(), a.freight_audit()
    tiles([("True margin, October", f"{m['margin'].sum() / m['list_revenue'].sum() * 100:.1f} %", f"{m['margin'].sum():,} EUR", charts.INK),
           ("Loss-making orders", int((m["margin"] < 0).sum()), "ORD-1077: the rush order", charts.BAD),
           ("Price leakage", f"{lk['leakage_eur'].sum():,.0f} €", f"{len(lk)} orders above policy", charts.BAD),
           ("Trucks saved", int(t["trucks_now"].sum() - t["trucks_optimised"].sum()), "by optimised loading", charts.GOOD),
           ("Freight overcharged", f"{f['overcharge_eur'].clip(lower=0).sum():,.0f} €", "to claim back", charts.WARN)])
    show(charts.order_waterfall())
    left, right = st.columns(2)
    with left:
        show(charts.margin_by_customer())
    with right:
        show(charts.margin_histogram())
        show(charts.leakage_by_rep())
elif page == "Order margins":
    st.title("True margin per order")
    order = st.selectbox("Order", list(m.sort_values("margin")["order_id"]))
    show(charts.order_waterfall(order))
    show(charts.order_timeline("ORD-1077"))
    st.dataframe(m.sort_values("margin"), hide_index=True, width="stretch")
elif page == "Pricing & leakage":
    st.title("Pricing and discount leakage")
    show(charts.discount_scatter())
    left, right = st.columns(2)
    with left:
        show(charts.leakage_by_rep())
        show(charts.elasticity_bars())
    with right:
        show(charts.demand_curve(st.selectbox("Demand curve for", list(a.elasticity()["product"]), index=6)))
    st.dataframe(a.leakage(), hide_index=True, width="stretch")
elif page == "Warehouse picking":
    st.title("Warehouse picking routes")
    st.caption("Nearest neighbour + 2-opt finds a much shorter walk than the order printed on the pick list.")
    p = a.picking()
    tiles([("Walking now", f"{p['current_m'].sum():,.0f} m", "all orders", charts.MUTED), ("Optimised", f"{p['optimised_m'].sum():,.0f} m", f"-{p['saving_pct'].mean():.0f} % on average", charts.GOOD)])
    show(charts.picking_route(st.selectbox("Order", list(p.sort_values("saving_pct", ascending=False)["order_id"]))))
    show(charts.picking_savings())
elif page == "Truck loading":
    st.title("Truck loading")
    st.caption("Bin packing as an exact MILP: the fewest trucks for each shipping day (an order is never split).")
    show(charts.trucks_chart())
    show(charts.fill_rate())
    st.dataframe(a.loading(), hide_index=True, width="stretch")
elif page == "Freight audit":
    st.title("Freight invoice audit")
    show(charts.freight_overcharges())
    st.dataframe(a.freight_audit().query("status == 'overcharged'"), hide_index=True, width="stretch")
elif page == "Customs":
    st.title("Customs: tariff classes")
    st.caption("Tariff classes are synthetic (TC-01 ...). Code checks the declared class against the product master.")
    show(charts.customs_status())
    st.dataframe(a.customs_check(), hide_index=True, width="stretch")
elif page == "Currency & hedging":
    st.title("Currency risk and hedging")
    left, right = st.columns(2)
    with left:
        show(charts.fx_lines())
    with right:
        show(charts.fx_effect())
    ratio = st.slider("Hedge ratio", 0.0, 1.0, 0.7, 0.1)
    h = a.hedge_simulation(hedge_ratio=ratio)
    tiles([("Bad case unhedged (5 %)", f"{h['unhedged'].quantile(0.05):,.0f} €", "on 100,000 EUR", charts.BAD),
           ("Bad case hedged (5 %)", f"{h['hedged'].quantile(0.05):,.0f} €", f"{ratio:.0%} hedged", charts.GOOD)])
    show(charts.hedge_histogram())
elif page == "Cash":
    st.title("Cash received")
    show(charts.cash_by_week())
elif page == "Order cases":
    from o2c.workflow import cases, decide, investigate
    st.title("Order cases")
    all_cases = cases()
    case = st.selectbox("Case", list(all_cases), format_func=lambda c: f"{c}  {all_cases[c]['title']}")
    if st.button("Investigate", type="primary"):
        st.session_state["runs"][case] = investigate(case)
    run = st.session_state["runs"].get(case)
    if run:
        for f in run.get("findings", []):
            st.markdown(f"**{f['analyst']} analyst:** {f['summary']}")
        st.info(f"Challenger: {run['verdict']['reason']}")
        if run.get("waiting"):
            option = st.selectbox("Action", [o["action"] for o in run["options"]])
            needed = next(o["approver"] for o in run["options"] if o["action"] == option)
            st.caption(f"Needs **{needed}**; you are **{role}**.")
            if st.button("Approve", type="primary"):
                st.session_state["runs"][case] = decide(run["thread_id"], "approve", role, option)
                st.rerun()
        else:
            st.success(run["status"])
        with st.expander("Log"):
            for line in run["audit_log"]:
                st.write("•", line)
elif page == "Ask":
    st.title("Ask")
    st.info("The assistant needs OPENROUTER_API_KEY in .env." if config.DEMO_MODE else "Ask about any order, rep or saving.")
elif page == "Evaluation":
    from o2c.evaluation import evaluate
    st.title("Evaluation")
    if st.button("Run", type="primary"):
        st.dataframe(pd.DataFrame([{"check": k, "result": "PASS" if v else "FAIL"} for k, v in evaluate().items()]), hide_index=True, width="stretch")
else:
    st.title("About")
    st.markdown("From the price quote to the money in the bank: margins, leakage, elasticity, picking and truck optimisation, freight and customs audits, FX hedging, contract RAG, an analyst swarm with approvals.")
