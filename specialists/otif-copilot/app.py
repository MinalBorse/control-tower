"""
app.py
======
Streamlit UI. Run:   uv run streamlit run app.py

Tabs:
    Customers (outbound)  -> OTIF per customer and week, heat table, failed lines
    Suppliers (inbound)   -> monthly scorecards, penalties, failed deliveries
    Investigate           -> run the outbound or inbound LangGraph investigation
    Approvals             -> approve or reject plans, customer messages, supplier e-mails, patterns
    Ask                   -> chat with the ReAct agent (needs an API key)
    Reports               -> customer report (per week) and supplier report (month), downloadable
    Memory and outbox     -> remembered patterns, approved messages, audit log
    Evaluation            -> all evaluations against the planted ground truth
"""

import uuid

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from otif import config, kpis, memory
from otif.llm import COST_TRACKER
from otif.report import (build_customer_report, build_supplier_report, customer_matrix, outbound_overview,
                         supplier_overview)

st.set_page_config(page_title="OTIF Copilot", page_icon="🚚", layout="wide")
STATUS = {"on_target": "🟢 on target", "miss": "🟠 missed", "escalate": "🔴 escalated",
          "improvement_request": "🟠 improvement request", "formal_warning": "🔴 formal warning"}


@st.cache_resource
def warm_up():
    from otif.knowledge_base import get_knowledge_base
    return get_knowledge_base()


warm_up()
st.session_state.setdefault("chat_thread", f"chat-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("last_run", None)

with st.sidebar:
    st.header("🚚 OTIF Copilot")
    st.caption(f"Plant: {config.PLANT_NAME}")
    week = st.selectbox("Week (customers)", kpis.weeks(), index=2, format_func=lambda w: f"Week {w}")
    st.caption("Suppliers are measured over the whole month (weeks 1-4).")
    if config.DEMO_MODE:
        st.warning("Demo mode: no API key. Everything works; causes come from the rule-based pipeline "
                   "and messages from templates. Add OPENROUTER_API_KEY to .env for the AI agents.")
    else:
        st.success(f"Live mode\n\nCheap: `{config.CHEAP_MODEL}`\n\nStrong: `{config.STRONG_MODEL}`")
    cost = COST_TRACKER.summary()
    st.metric("LLM calls", cost["llm_calls"])
    st.metric("Cost (USD)", f"{cost['cost_usd']:.4f}")

tabs = st.tabs(["Customers", "Suppliers", "Investigate", "Approvals", "Ask", "Reports", "Memory and outbox", "Evaluation"])

# ===========================================================================
# Customers (outbound)
# ===========================================================================
with tabs[0]:
    t = kpis.outbound_week_totals(week)
    st.subheader(f"Deliveries to customers, week {week}")
    a, b, c, d = st.columns(4)
    a.metric("OTIF", f"{t['otif_pct']} %")
    b.metric("On time", f"{t['on_time_pct']} %")
    c.metric("In full", f"{t['in_full_pct']} %")
    d.metric("Customers on target", f"{t['customers_on_target']} of {t['customers_total']}")
    st.dataframe(pd.DataFrame([{"Customer": f"{x['customer']}{' (key)' if x['key_customer'] else ''}", "Lines": x["lines"],
                                "Failed": x["failed_lines"], "OTIF %": x["otif_pct"], "On time %": x["on_time_pct"],
                                "In full %": x["in_full_pct"], "Status": STATUS[x["status"]]} for x in kpis.outbound_week(week)]),
                 hide_index=True, width="stretch")

    left, right = st.columns(2)
    with left:
        overview = outbound_overview()
        figure = go.Figure([go.Scatter(x=overview["week"], y=overview[col], mode="lines+markers", name=label)
                            for col, label in [("otif_pct", "OTIF"), ("on_time_pct", "On time"), ("in_full_pct", "In full")]])
        figure.add_hline(y=config.CUSTOMER_TARGET_PCT, line_dash="dash", annotation_text="target 95 %")
        figure.update_layout(title="All customers by week", height=320, margin={"t": 40, "b": 10}, xaxis={"dtick": 1})
        st.plotly_chart(figure, width="stretch")
    with right:
        matrix = customer_matrix()
        heat = go.Figure(go.Heatmap(z=matrix.values, x=matrix.columns, y=matrix.index, zmin=60, zmax=100,
                                    colorscale=[[0, "#B8322A"], [0.85, "#C98A0B"], [0.875, "#E9EEF1"], [1, "#2E7D5B"]],
                                    text=matrix.values, texttemplate="%{text}", showscale=False))
        heat.update_layout(title="OTIF % per customer and week", height=320, margin={"t": 40, "b": 10})
        st.plotly_chart(heat, width="stretch")

    st.subheader("Failed lines")
    pick = st.selectbox("Customer", kpis.customers(), key="cust_pick")
    failed = kpis.failed_outbound_lines(pick, week)
    if failed.empty:
        st.write(f"No failed lines for {pick} in week {week}.")
    else:
        st.dataframe(failed, hide_index=True, width="stretch")
    st.caption("Days are business days (0 = Mon 5 Oct). Cause is decided by code from the order timeline.")

# ===========================================================================
# Suppliers (inbound)
# ===========================================================================
with tabs[1]:
    st.subheader("Deliveries from suppliers, October 2026")
    scorecards = supplier_overview()
    st.dataframe(pd.DataFrame([{"Supplier": s["supplier"], "Deliveries": s["deliveries"], "Failed": s["failed_deliveries"],
                                "OTIF %": s["otif_pct"], "On time %": s["on_time_pct"], "In full %": s["in_full_pct"],
                                "Avg days late": s["avg_days_late"], "Penalty (EUR)": s["penalty_eur"],
                                "Level": STATUS[s["level"]]} for s in scorecards.to_dict("records")]),
                 hide_index=True, width="stretch")
    st.caption(f"Target {config.SUPPLIER_TARGET_PCT:.0f} %. Below it: improvement request. "
               f"Below {config.SUPPLIER_WARNING_PCT:.0f} %: formal warning. Penalties follow each supplier contract.")
    bars = go.Figure(go.Bar(x=scorecards["supplier"], y=scorecards["otif_pct"], marker_color="#2F5D7C"))
    bars.add_hline(y=config.SUPPLIER_TARGET_PCT, line_dash="dash", annotation_text="target 95 %")
    bars.add_hline(y=config.SUPPLIER_WARNING_PCT, line_dash="dot", annotation_text="warning 85 %")
    bars.update_layout(title="Supplier OTIF %", height=300, margin={"t": 40, "b": 10}, yaxis={"range": [60, 102]})
    st.plotly_chart(bars, width="stretch")
    supplier_pick = st.selectbox("Supplier", kpis.suppliers(), key="sup_pick")
    failed = kpis.failed_receipts(supplier_pick)
    if failed.empty:
        st.write(f"No failed deliveries from {supplier_pick}.")
    else:
        st.dataframe(failed, hide_index=True, width="stretch")

# ===========================================================================
# Investigate
# ===========================================================================
with tabs[2]:
    from otif.workflow import get_audit_log, start_investigation

    st.subheader("Investigate")
    direction = st.radio("Direction", ["outbound", "inbound"], horizontal=True,
                         format_func=lambda d: "Customer (outbound)" if d == "outbound" else "Supplier (inbound)")
    if direction == "outbound":
        misses = [c["customer"] for c in kpis.outbound_week(week) if c["status"] != "on_target"]
        partner = st.selectbox("Customer", kpis.customers(), key="inv_cust",
                               index=kpis.customers().index(misses[0]) if misses else 0)
        label, inv_week = f"Investigate {partner}, week {week}", week
    else:
        partner = st.selectbox("Supplier", kpis.suppliers(), key="inv_sup")
        label, inv_week = f"Investigate {partner}, October", 0
    if st.button(label, type="primary"):
        with st.spinner("Running the investigation graph..."):
            st.session_state["last_run"] = {"direction": direction, **start_investigation(direction, partner, inv_week)}

    run = st.session_state["last_run"]
    if run:
        st.markdown(f"Thread `{run['thread_id']}`, status: **{run['status']}**")
        with st.expander("Step-by-step log", expanded=True):
            for line in get_audit_log(run["direction"], run["thread_id"]):
                st.write("•", line)
        if run["pending"]:
            root = run["pending"]["root_cause"]
            st.markdown(f"**Root cause:** {root['cause'].replace('_', ' ')} ({root['confidence']} confidence)")
            if root.get("upstream_reason"):
                st.markdown(f"**Further back in the chain:** {root['upstream_reason']}")
            st.write(root["explanation"])
            for fact in root["key_facts"]:
                st.write("-", fact)
            with st.expander("Evidence"):
                for hit in run["pending"]["evidence"]:
                    st.markdown(f"`{hit['source_id']}` {hit['text']}")
            st.info("Paused at interrupt(). Approve or reject on the Approvals tab.")
        elif run["status"] == "on_target":
            st.success("On target. The graph ended without calling the AI.")

# ===========================================================================
# Approvals
# ===========================================================================
with tabs[3]:
    from otif.workflow import get_pending, resume

    st.subheader("Waiting for approval")
    waiting = memory.get_investigations(status="waiting_approval")
    if not waiting:
        st.write("Nothing to approve. Investigate a customer or supplier below target first.")
    for item in waiting:
        pending = get_pending(item["direction"], item["thread_id"])
        if pending is None:
            continue
        msg = pending["message"]
        title = (f"Customer {item['partner']}, week {item['week']}" if item["direction"] == "outbound"
                 else f"Supplier {item['partner']}")
        with st.expander(f"{title}: {pending['root_cause']['cause'].replace('_', ' ')} "
                         f"({pending['kpis']['otif_pct']} % OTIF)", expanded=True):
            if item["direction"] == "outbound":
                st.write(msg["summary"])
                for n, action in enumerate(msg["actions"], start=1):
                    st.markdown(f"{n}. {action['action']}  \n   *{action['owner']}, {action['due_in_days']} days, `{action['source_id']}`*")
                st.markdown("**Message to the customer**")
                st.text(msg["customer_message"])
            else:
                st.markdown(f"**Subject:** {msg['subject']}")
                st.text(msg["email_body"])
                st.caption("Sources: " + ", ".join(msg["contract_sources"]))
            note = st.text_input("Note (optional)", key=f"note-{item['thread_id']}")
            ok, no = st.columns(2)
            if ok.button("Approve and send", key=f"ok-{item['thread_id']}", type="primary"):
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
# Ask
# ===========================================================================
with tabs[4]:
    st.subheader("Ask the copilot")
    if config.DEMO_MODE:
        st.info("The chat needs a language model. Add OPENROUTER_API_KEY to .env and restart.")
    else:
        from otif.agents import ask, build_chat_agent

        @st.cache_resource
        def get_agent():
            return build_chat_agent()

        for turn in st.session_state["chat_history"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
                if turn.get("tool_steps"):
                    with st.expander("Tools used"):
                        st.json(turn["tool_steps"])
        question = st.chat_input("Why did Fischer's OTIF drop in week 4?")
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
# Reports
# ===========================================================================
with tabs[5]:
    customer_report, supplier_report = build_customer_report(week), build_supplier_report()
    left, right = st.columns(2)
    left.download_button("Download customer report", customer_report, file_name=f"customer_otif_week_{week}.md")
    right.download_button("Download supplier report", supplier_report, file_name="supplier_otif_october.md")
    st.markdown(customer_report)
    st.divider()
    st.markdown(supplier_report)

# ===========================================================================
# Memory and outbox
# ===========================================================================
with tabs[6]:
    st.subheader("Known recurring patterns")
    facts = memory.get_facts()
    if not facts:
        st.write("None yet. Investigate Folien KG or Weber, then keep the proposed pattern.")
    for fact in facts:
        text_col, forget_col = st.columns([7, 1])
        text_col.write(fact["fact"])
        if forget_col.button("Forget", key=f"forget-{fact['id']}"):
            memory.delete_fact(fact["id"])
            st.rerun()
    st.subheader("Outbox (approved messages)")
    st.caption("Nothing is really e-mailed. In a company, this table would feed the e-mail system.")
    outbox = memory.get_outbox()
    if not outbox:
        st.write("Empty.")
    for message in outbox:
        with st.expander(f"To {message['partner']} ({message['direction']}): {message['subject']}"):
            st.text(message["body"])
    st.subheader("Audit log")
    log = memory.get_audit_log(30)
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, width="stretch")
    else:
        st.write("Empty.")

# ===========================================================================
# Evaluation
# ===========================================================================
with tabs[7]:
    from otif import evaluation

    st.subheader("Evaluation against the planted ground truth")
    if st.button("Run free evaluations"):
        outbound = evaluation.evaluate_outbound()
        st.markdown("**Outbound**")
        st.json(outbound["metrics"])
        st.dataframe(outbound["table"], hide_index=True, width="stretch")
        inbound = evaluation.evaluate_inbound()
        st.markdown("**Inbound**")
        st.json(inbound["metrics"])
        st.dataframe(inbound["table"], hide_index=True, width="stretch")
        st.markdown("**Traps (must NOT count as failures)**")
        st.json(evaluation.evaluate_traps())
        retrieval = evaluation.evaluate_retrieval()
        st.markdown(f"**Retrieval** (embeddings: {retrieval['embeddings']})")
        st.dataframe(retrieval["table"], hide_index=True)
    if config.DEMO_MODE:
        st.info("Agent, tool-calling and judge evaluations need an API key.")
    elif st.button("Run AI evaluations (costs a few cents)"):
        with st.spinner("Agents investigate every planted case..."):
            st.json(evaluation.evaluate_outbound(use_agent=True)["metrics"])
            st.json(evaluation.evaluate_inbound(use_agent=True)["metrics"])
        tools_result = evaluation.evaluate_tool_calling()
        st.json(tools_result["metrics"])
        st.dataframe(tools_result["table"], hide_index=True, width="stretch")
        for message in memory.get_outbox()[:3]:
            score = evaluation.judge_text(message["body"], message["subject"])
            st.write(f"Judge, {message['partner']}:", score.model_dump() if score else "n/a")
