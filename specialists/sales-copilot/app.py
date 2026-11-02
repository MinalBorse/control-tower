"""
app.py
======
Streamlit UI. Run:   uv run streamlit run app.py

Tabs:
    Overview        company KPIs, revenue trend, YTD, variance bridge, regions
    Customers       variance by customer, PVM effects, heatmaps, treemap, price-volume map, product mix
    Customer detail one customer: bridge, trend, product lines
    Forecast        rep accuracy, bias, forecast vs actual, heatmap, scatter, error spread, WAPE by product
    Investigate     run the variance or forecast LangGraph investigation
    Approvals       approve or reject commentaries, coaching notes and patterns
    Ask             chat with the ReAct agent (needs an API key)
    Report          the monthly sales report (download)
    Memory          patterns, approved report items, audit log
    Evaluation      all evaluations against the planted ground truth

All charts come from sales/charts.py. All numbers come from sales/analytics.py.
"""

import uuid

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from sales import analytics, charts, config, memory
from sales.llm import COST_TRACKER
from sales.report import STATUS, build_monthly_report, monthly_overview

st.set_page_config(page_title="Sales Performance Copilot", page_icon="📈", layout="wide")


@st.cache_resource
def warm_up():
    from sales.knowledge_base import get_knowledge_base
    return get_knowledge_base()


def show(figure):
    """Small helper so every chart is drawn the same way."""
    st.plotly_chart(figure, width="stretch")


warm_up()
st.session_state.setdefault("chat_thread", f"chat-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("last_run", None)

with st.sidebar:
    st.header("📈 Sales Performance Copilot")
    month = st.selectbox("Month", analytics.months(), index=len(analytics.months()) - 1, format_func=analytics.month_name)
    st.caption(f"Rules: explain a customer at ±{config.VARIANCE_PCT:.0f} % and ±{config.VARIANCE_EUR:,} EUR; "
               f"management summary at ±{config.ESCALATE_PCT:.0f} %. Forecast bias limit ±{config.BIAS_PCT:.0f} %.")
    if config.DEMO_MODE:
        st.warning("Demo mode: no API key. All numbers, charts, graphs and reports work. Findings come from the "
                   "rule-based pipeline, texts from templates. Add OPENROUTER_API_KEY to .env for the AI agents.")
    else:
        st.success(f"Live mode\n\nCheap: `{config.CHEAP_MODEL}`\n\nStrong: `{config.STRONG_MODEL}`")
    cost = COST_TRACKER.summary()
    st.metric("LLM calls", cost["llm_calls"])
    st.metric("Cost (USD)", f"{cost['cost_usd']:.4f}")

tabs = st.tabs(["Overview", "Customers", "Customer detail", "Forecast", "Investigate", "Approvals", "Ask", "Report",
                "Memory", "Evaluation"])

# ===========================================================================
# 1. Overview
# ===========================================================================
with tabs[0]:
    t, ytd = analytics.month_total(month), analytics.ytd_total(month)
    st.subheader(f"{analytics.month_name(month)} {config.ANALYSIS_YEAR}")
    a, b, c, d = st.columns(4)
    a.metric("Actual revenue", f"{t['actual_rev']:,.0f} €", f"{t['var_pct']:+.1f} % vs budget")
    b.metric("Budget", f"{t['budget_rev']:,.0f} €")
    c.metric("vs last year", f"{t['var_ly_pct']:+.1f} %", f"{t['var_ly_eur']:+,.0f} €")
    d.metric("Customers to explain", f"{t['customers_flagged']} of {t['customers_total']}")
    e, f, g, h = st.columns(4)
    e.metric("YTD actual", f"{ytd['actual_rev']:,.0f} €", f"{ytd['var_pct']:+.1f} % vs budget")
    f.metric("Price effect", f"{t['price_effect']:+,.0f} €")
    g.metric("Volume effect", f"{t['volume_effect']:+,.0f} €")
    h.metric("Mix effect", f"{t['mix_effect']:+,.0f} €")

    left, right = st.columns(2)
    with left:
        show(charts.revenue_trend())
    with right:
        show(charts.pvm_waterfall(t, f"Variance bridge, {analytics.month_name(month)}: budget → actual"))
    left, right = st.columns(2)
    with left:
        show(charts.cumulative_ytd(month))
    with right:
        show(charts.region_bars(month))
    st.caption("Price + volume + mix always adds up exactly to actual − budget (checked in the evaluation).")

# ===========================================================================
# 2. Customers
# ===========================================================================
with tabs[1]:
    st.subheader(f"Customers, {analytics.month_name(month)}")
    st.dataframe(pd.DataFrame([{
        "Customer": c["customer"], "Region": c["region"], "Rep": c["rep"], "Budget €": round(c["budget_rev"]),
        "Actual €": round(c["actual_rev"]), "Var €": round(c["var_eur"]), "Var %": c["var_pct"], "vs LY %": c["var_ly_pct"],
        "Price €": round(c["price_effect"]), "Volume €": round(c["volume_effect"]), "Mix €": round(c["mix_effect"]),
        "Status": STATUS[c["status"]]} for c in analytics.month_customers(month)]), hide_index=True, width="stretch")
    left, right = st.columns(2)
    with left:
        show(charts.customer_variance_bars(month))
    with right:
        show(charts.customer_pvm_stacked(month))
    show(charts.actual_budget_ly_bars(month))
    group = st.radio("Heatmap rows", ["customer", "region"], horizontal=True)
    show(charts.variance_heatmap(group))
    left, right = st.columns(2)
    with left:
        show(charts.revenue_treemap(month))
    with right:
        show(charts.price_volume_map(month))
    show(charts.product_mix(month))

# ===========================================================================
# 3. Customer detail
# ===========================================================================
with tabs[2]:
    customer = st.selectbox("Customer", analytics.customers(), key="detail_customer")
    v = analytics.customer_variance(customer, month)
    st.subheader(f"{customer} ({v['region']}, rep {v['rep']}{', key customer' if v['key_customer'] else ''})")
    a, b, c = st.columns(3)
    a.metric("Actual", f"{v['actual_rev']:,.0f} €", f"{v['var_pct']:+.1f} % vs budget")
    b.metric("Budget", f"{v['budget_rev']:,.0f} €")
    c.metric("vs last year", f"{v['var_ly_pct']:+.1f} %")
    left, right = st.columns(2)
    with left:
        show(charts.pvm_waterfall(v, f"{customer}: budget → actual, {v['month_name']}"))
    with right:
        show(charts.customer_trend(customer))
    st.markdown("**Products**")
    st.dataframe(analytics.product_lines(customer, month), hide_index=True, width="stretch")

# ===========================================================================
# 4. Forecast
# ===========================================================================
with tabs[3]:
    st.subheader("Forecast accuracy, Jan-Oct")
    columns = st.columns(len(analytics.reps()))
    for column, rep in zip(columns, analytics.reps()):
        acc = analytics.rep_accuracy(rep)
        column.metric(f"{rep} ({acc['region']})", f"{acc['accuracy_pct']} % accuracy", f"bias {acc['bias_pct']:+.1f} %",
                      delta_color="off")
        column.caption(f"{STATUS[acc['pattern']]} · WAPE {acc['wape_pct']} % · correction ×{acc['correction_factor']}")
    show(charts.forecast_vs_actual())
    left, right = st.columns(2)
    with left:
        show(charts.bias_bars())
    with right:
        show(charts.accuracy_trend())
    show(charts.bias_heatmap())
    left, right = st.columns(2)
    with left:
        show(charts.forecast_scatter())
    with right:
        show(charts.error_distribution())
    by = st.radio("Error by", ["product", "customer"], horizontal=True)
    show(charts.wape_by(by))
    st.caption("WAPE = Σ|actual − forecast| ÷ Σ actual. Bias = Σ(forecast − actual) ÷ Σ actual. "
               "Correction factor = actual ÷ forecast over the last 3 months.")

# ===========================================================================
# 5. Investigate
# ===========================================================================
with tabs[4]:
    from sales.workflow import get_audit_log, start

    st.subheader("Investigate")
    mode = st.radio("What", ["variance", "forecast"], horizontal=True,
                    format_func=lambda m: "Customer variance" if m == "variance" else "Rep forecast")
    if mode == "variance":
        flagged = [c["customer"] for c in analytics.month_customers(month) if c["status"] != "on_budget"]
        partner = st.selectbox("Customer", analytics.customers(), key="inv_customer",
                               index=analytics.customers().index(flagged[0]) if flagged else 0)
        label, inv_month = f"Investigate {partner}, {analytics.month_name(month)}", month
    else:
        partner = st.selectbox("Rep", analytics.reps(), key="inv_rep", index=1)
        label, inv_month = f"Investigate {partner}'s forecasts", 0
    if st.button(label, type="primary"):
        with st.spinner("Running the investigation graph..."):
            st.session_state["last_run"] = {"mode": mode, **start(mode, partner, inv_month)}

    run = st.session_state["last_run"]
    if run:
        st.markdown(f"Thread `{run['thread_id']}`, status: **{run['status']}**")
        with st.expander("Step-by-step log", expanded=True):
            for line in get_audit_log(run["mode"], run["thread_id"]):
                st.write("•", line)
        if run["pending"]:
            f = run["pending"]["finding"]
            label = f.get("driver") or f.get("pattern")
            direction = f" ({f['direction']})" if "direction" in f else ""
            st.markdown(f"**Finding:** {label.replace('_', ' ')}{direction}, {f['confidence']} confidence")
            st.markdown(f"**Reason:** {f.get('business_reason') or f.get('likely_reason')}")
            st.write(f["explanation"])
            if run["mode"] == "variance":
                show(charts.pvm_waterfall(run["pending"]["kpis"], "Variance bridge"))
            with st.expander("Evidence"):
                for hit in run["pending"]["evidence"]:
                    st.markdown(f"`{hit['source_id']}` {hit['text']}")
            st.info("Paused at interrupt(). Approve or reject on the Approvals tab.")
        elif run["status"] == "ok":
            st.success("Within the rules. The graph ended without calling the AI.")

# ===========================================================================
# 6. Approvals
# ===========================================================================
with tabs[5]:
    from sales.workflow import get_pending, resume

    st.subheader("Waiting for approval")
    waiting = memory.get_investigations(status="waiting_approval")
    if not waiting:
        st.write("Nothing to approve. Investigate a flagged customer or a biased rep first.")
    for item in waiting:
        pending = get_pending(item["direction"], item["thread_id"])
        if pending is None:
            continue
        text = pending["text"]
        title = (f"{item['partner']}, {analytics.month_name(item['week'])}" if item["direction"] == "variance"
                 else f"{item['partner']} forecast coaching")
        with st.expander(title, expanded=True):
            if item["direction"] == "variance":
                st.markdown(f"**{text['headline']}**")
                st.write(text["commentary"])
                for n, action in enumerate(text["actions"], start=1):
                    st.markdown(f"{n}. {action['action']}  \n   *{action['owner']}, {action['due_in_days']} days, `{action['source_id']}`*")
            else:
                st.write(text["summary"])
                for point in text["coaching_points"]:
                    st.write("-", point)
                st.markdown(f"**Correction:** {text['correction']}")
            note = st.text_input("Note (optional)", key=f"note-{item['thread_id']}")
            ok, no = st.columns(2)
            if ok.button("Approve for the report", key=f"ok-{item['thread_id']}", type="primary"):
                resume(item["direction"], item["thread_id"], "approve", note)
                st.rerun()
            if no.button("Reject", key=f"no-{item['thread_id']}"):
                resume(item["direction"], item["thread_id"], "reject", note)
                st.rerun()
    st.divider()
    st.subheader("Patterns waiting for approval")
    pending_facts = memory.get_facts(status="pending")
    if not pending_facts:
        st.write("No proposed patterns.")
    for fact in pending_facts:
        text_col, keep_col, drop_col = st.columns([6, 1, 1])
        text_col.write(fact["fact"])
        if keep_col.button("Keep", key=f"keep-{fact['id']}"):
            memory.set_fact_status(fact["id"], True)
            st.rerun()
        if drop_col.button("Discard", key=f"drop-{fact['id']}"):
            memory.set_fact_status(fact["id"], False)
            st.rerun()

# ===========================================================================
# 7. Ask
# ===========================================================================
with tabs[6]:
    st.subheader("Ask the copilot")
    if config.DEMO_MODE:
        st.info("The chat needs a language model. Add OPENROUTER_API_KEY to .env and restart.")
    else:
        from sales.agents import ask, build_chat_agent

        @st.cache_resource
        def get_agent():
            return build_chat_agent()

        for turn in st.session_state["chat_history"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
                if turn.get("tool_steps"):
                    with st.expander("Tools used"):
                        st.json(turn["tool_steps"])
        question = st.chat_input("Why was Schulz below budget in October?")
        if question:
            st.session_state["chat_history"].append({"role": "user", "content": question})
            try:
                reply = ask(get_agent(), question, st.session_state["chat_thread"])
                st.session_state["chat_history"].append({"role": "assistant", "content": reply["answer"],
                                                         "tool_steps": reply["tool_steps"]})
            except Exception as error:  # noqa: BLE001
                st.session_state["chat_history"].append({"role": "assistant", "content": f"Something went wrong: {error}"})
            st.rerun()
        if st.button("Start a new chat"):
            st.session_state["chat_thread"] = f"chat-{uuid.uuid4().hex[:8]}"
            st.session_state["chat_history"] = []
            st.rerun()

# ===========================================================================
# 8. Report
# ===========================================================================
with tabs[7]:
    st.subheader("All months")
    st.dataframe(monthly_overview().round(1), hide_index=True, width="stretch")
    report = build_monthly_report(month)
    st.download_button("Download this report", report, file_name=f"sales_report_{analytics.month_name(month).lower()}.md")
    st.markdown(report)

# ===========================================================================
# 9. Memory
# ===========================================================================
with tabs[8]:
    st.subheader("Known recurring patterns")
    facts = memory.get_facts()
    if not facts:
        st.write("None yet. Investigate Fischer, Ben or Clara, then keep the proposed pattern.")
    for fact in facts:
        text_col, forget_col = st.columns([7, 1])
        text_col.write(fact["fact"])
        if forget_col.button("Forget", key=f"forget-{fact['id']}"):
            memory.delete_fact(fact["id"])
            st.rerun()
    st.subheader("Approved report items")
    items = memory.get_outbox()
    if not items:
        st.write("None yet.")
    for item in items:
        with st.expander(f"{item['partner']} ({item['direction']}): {item['subject']}"):
            st.write(item["body"])
    st.subheader("Audit log")
    log = memory.get_audit_log(30)
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, width="stretch")
    else:
        st.write("Empty.")

# ===========================================================================
# 10. Evaluation
# ===========================================================================
with tabs[9]:
    from sales import evaluation

    st.subheader("Evaluation against the planted ground truth")
    if st.button("Run free evaluations"):
        variance, forecast = evaluation.evaluate_variance(), evaluation.evaluate_forecast()
        scores = {"Variance recall": variance["metrics"]["recall"], "Variance precision": variance["metrics"]["precision"],
                  "Driver accuracy": variance["metrics"]["pipeline_accuracy"],
                  "Forecast pattern accuracy": forecast["metrics"]["pipeline_accuracy"]}
        show(go.Figure(go.Bar(x=list(scores), y=list(scores.values()), marker_color="#2F5D7C",
                              text=list(scores.values()), textposition="outside")).update_layout(
            title="Scores (1.0 = perfect)", yaxis={"range": [0, 1.15]}, height=320, plot_bgcolor="white"))
        st.dataframe(variance["table"], hide_index=True, width="stretch")
        st.dataframe(forecast["table"], hide_index=True, width="stretch")
        st.markdown("**Traps (must NOT be flagged)**")
        st.json(evaluation.evaluate_traps())
        st.markdown("**Price + volume + mix = actual − budget**")
        st.json(evaluation.evaluate_pvm_reconciliation())
        retrieval = evaluation.evaluate_retrieval()
        st.markdown(f"**Retrieval** (embeddings: {retrieval['embeddings']})")
        st.dataframe(retrieval["table"], hide_index=True)
    if config.DEMO_MODE:
        st.info("Agent, tool-calling and judge evaluations need an API key.")
    elif st.button("Run AI evaluations (costs a few cents)"):
        with st.spinner("The agents investigate every planted case..."):
            st.json(evaluation.evaluate_variance(use_agent=True)["metrics"])
            st.json(evaluation.evaluate_forecast(use_agent=True)["metrics"])
        tools_result = evaluation.evaluate_tool_calling()
        st.json(tools_result["metrics"])
        st.dataframe(tools_result["table"], hide_index=True, width="stretch")
        for item in memory.get_outbox()[:3]:
            score = evaluation.judge_text(item["body"], item["subject"])
            st.write(f"Judge, {item['partner']}:", score.model_dump() if score else "n/a")
