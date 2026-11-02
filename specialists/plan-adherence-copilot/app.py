"""
app.py
======
Streamlit UI. Run:   uv run streamlit run app.py

Tabs:
    Weekly KPIs  -> plan vs produced, volume and schedule compliance, daily drill-down
    Investigate  -> run the LangGraph investigation for one line and week
    Approvals    -> human-in-the-loop: approve or reject action plans and memories
    Ask          -> chat with the ReAct agent (needs an API key)
    Report       -> the weekly compliance report (download as markdown)
    Memory       -> recurring patterns, action plans, audit log
    Evaluation   -> every evaluation against the planted ground truth

Streamlit reruns this file on every click; st.session_state keeps values between reruns.
"""

import uuid

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from adherence import config, kpis, memory
from adherence.llm import COST_TRACKER
from adherence.report import build_weekly_report, line_overview, plant_overview

st.set_page_config(page_title="Plan Adherence Copilot", page_icon="📋", layout="wide")

STATUS_ICON = {"on_target": "🟢 on target", "miss": "🟠 missed", "major_miss": "🔴 major miss"}
PLAN_COLOUR, ACTUAL_COLOUR = "#B8C4CC", "#2F5D7C"   # grey = plan, steel blue = actual


@st.cache_resource
def warm_up():
    from adherence.knowledge_base import get_knowledge_base
    return get_knowledge_base()


warm_up()
st.session_state.setdefault("chat_thread", f"chat-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("last_run", None)

# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("📋 Plan Adherence Copilot")
    st.caption(f"Plant: {config.PLANT_NAME}")
    week = st.selectbox("Week", kpis.weeks(), index=2, format_func=lambda w: f"Week {w}")
    if config.DEMO_MODE:
        st.warning("Demo mode: no API key. KPIs, graphs, search, approvals and reports work. "
                   "Root causes use the rule-based pipeline. Add OPENROUTER_API_KEY to .env for the AI agent.")
    else:
        st.success(f"Live mode\n\nCheap: `{config.CHEAP_MODEL}`\n\nStrong: `{config.STRONG_MODEL}`")
    cost = COST_TRACKER.summary()
    st.metric("LLM calls", cost["llm_calls"])
    st.metric("Cost (USD)", f"{cost['cost_usd']:.4f}")
    st.caption(f"Targets: {config.TARGET_PCT:.0f} % on both KPIs, major miss below {config.MAJOR_MISS_PCT:.0f} %.")

tabs = st.tabs(["Weekly KPIs", "Investigate", "Approvals", "Ask", "Report", "Memory", "Evaluation"])

# ===========================================================================
# 1. Weekly KPIs
# ===========================================================================
with tabs[0]:
    total = kpis.plant_week_totals(week)
    st.subheader(f"Plant, week {week}")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Planned", f"{total['planned']:,}")
    c2.metric("Produced", f"{total['produced']:,}", f"{total['produced'] - total['planned']:+,}")
    c3.metric("Volume compliance", f"{total['volume_pct']} %")
    c4.metric("Schedule compliance", f"{total['schedule_pct']} %")

    items = kpis.week_kpis(week)
    st.dataframe(pd.DataFrame([{
        "Line": f"{k['line']} {k['line_name']}", "Planned": k["planned"], "Produced": k["produced"],
        "Made off plan": k["produced_off_plan"], "Volume %": k["volume_pct"],
        "Schedule %": k["schedule_pct"], "Status": STATUS_ICON[k["status"]]} for k in items]),
        hide_index=True, width="stretch")
    st.caption("Volume = did we make the planned amount? Schedule = right product, right amount, right day. "
               "'Made off plan' counts units built that the plan did not ask for on that day.")

    left, right = st.columns(2)
    with left:
        figure = go.Figure([
            go.Bar(name="Planned", x=[k["line"] for k in items], y=[k["planned"] for k in items], marker_color=PLAN_COLOUR),
            go.Bar(name="Produced", x=[k["line"] for k in items], y=[k["produced"] for k in items], marker_color=ACTUAL_COLOUR),
        ])
        figure.update_layout(title="Planned vs produced", barmode="group", height=320, margin={"t": 40, "b": 10})
        st.plotly_chart(figure, width="stretch")
    with right:
        overview = line_overview()
        trend = go.Figure()
        for line in kpis.lines():
            rows = overview[overview["line"] == line]
            trend.add_trace(go.Scatter(x=rows["week"], y=rows["schedule_pct"], mode="lines+markers", name=line))
        trend.add_hline(y=config.TARGET_PCT, line_dash="dash", annotation_text="target 95 %")
        trend.update_layout(title="Schedule compliance by week", height=320, margin={"t": 40, "b": 10},
                            xaxis={"dtick": 1, "title": "week"}, yaxis={"title": "%"})
        st.plotly_chart(trend, width="stretch")

    st.subheader("Daily drill-down")
    drill_line = st.selectbox("Line", kpis.lines(), key="drill_line")
    daily = kpis.daily_breakdown(drill_line, week)
    st.dataframe(daily, hide_index=True, width="stretch")
    st.caption("Negative gap = units missing against the plan. Positive gap on a product with plan 0 = built off plan.")

# ===========================================================================
# 2. Investigate
# ===========================================================================
with tabs[1]:
    from adherence.workflow import get_audit_log, start_investigation

    st.subheader("Investigate a line")
    st.caption("Runs the LangGraph workflow: KPIs → (if missed) find and verify the root cause → "
               "draft corrective actions → pause for the planner's approval.")
    misses = [k["line"] for k in kpis.week_kpis(week) if k["status"] != "on_target"]
    target_line = st.selectbox("Line", kpis.lines(), index=kpis.lines().index(misses[0]) if misses else 0, key="inv_line")
    if st.button(f"Investigate {target_line}, week {week}", type="primary"):
        with st.spinner("Running the investigation graph..."):
            st.session_state["last_run"] = start_investigation(target_line, week)

    run = st.session_state["last_run"]
    if run:
        st.markdown(f"Thread `{run['thread_id']}`, status: **{run['status']}**")
        with st.expander("Step-by-step log", expanded=True):
            for line in get_audit_log(run["thread_id"]):
                st.write("•", line)
        if run["pending"]:
            pending = run["pending"]
            root = pending["root_cause"]
            st.markdown(f"**Root cause:** {root['cause'].replace('_', ' ')} ({root['confidence']} confidence)")
            st.write(root["explanation"])
            for fact in root["key_facts"]:
                st.write("-", fact)
            with st.expander("Evidence from shift reports"):
                for hit in pending["evidence"]:
                    st.markdown(f"`{hit['source_id']}`  {hit['text']}")
            with st.expander("Tools the investigator used"):
                st.json(pending["investigation_steps"])
            st.info("The graph is paused at interrupt(). Open the Approvals tab to approve or reject the action plan.")
        elif run["status"] == "on_target":
            st.success("Both KPIs are on target. The graph ended without calling the AI.")

# ===========================================================================
# 3. Approvals
# ===========================================================================
with tabs[2]:
    from adherence.workflow import get_pending_approval, resume_investigation

    st.subheader("Action plans waiting for approval")
    waiting = memory.get_investigations(status="waiting_approval")
    if not waiting:
        st.write("Nothing to approve. Investigate a line that missed its target first.")
    for item in waiting:
        pending = get_pending_approval(item["thread_id"])
        if pending is None:
            continue
        plan, k = pending["action_plan"], pending["kpis"]
        with st.expander(f"{item['line']} week {item['week']}: {pending['root_cause']['cause'].replace('_', ' ')} "
                         f"(volume {k['volume_pct']} %, schedule {k['schedule_pct']} %)", expanded=True):
            st.write(plan["summary"])
            for number, action in enumerate(plan["actions"], start=1):
                st.markdown(f"{number}. {action['action']}  \n   *{action['owner']}, due in {action['due_in_days']} days, "
                            f"source `{action['source_id']}`*")
            note = st.text_input("Note (optional)", key=f"note-{item['thread_id']}")
            ok, no = st.columns(2)
            if ok.button("Approve plan", key=f"ok-{item['thread_id']}", type="primary"):
                resume_investigation(item["thread_id"], "approve", note)
                st.rerun()
            if no.button("Reject plan", key=f"no-{item['thread_id']}"):
                resume_investigation(item["thread_id"], "reject", note)
                st.rerun()

    st.divider()
    st.subheader("Patterns waiting for approval")
    st.caption("Recurring causes are only remembered after you keep them.")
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
# 4. Ask
# ===========================================================================
with tabs[3]:
    st.subheader("Ask the copilot")
    if config.DEMO_MODE:
        st.info("The chat needs a language model. Add OPENROUTER_API_KEY to .env and restart.")
    else:
        from adherence.agents import ask, build_chat_agent

        @st.cache_resource
        def get_agent():
            return build_chat_agent()

        for turn in st.session_state["chat_history"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
                if turn.get("tool_steps"):
                    with st.expander("Tools used"):
                        st.json(turn["tool_steps"])
        question = st.chat_input("Why did L1 miss schedule compliance in week 3?")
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
# 5. Report
# ===========================================================================
with tabs[4]:
    st.subheader("All weeks at a glance")
    st.dataframe(plant_overview(), hide_index=True, width="stretch")
    report = build_weekly_report(week)
    st.download_button("Download this report", report, file_name=f"plan_adherence_week_{week}.md")
    st.markdown(report)

# ===========================================================================
# 6. Memory
# ===========================================================================
with tabs[5]:
    st.subheader("Known recurring patterns")
    facts = memory.get_facts()
    if not facts:
        st.write("None yet. Investigate L3 in week 4 to discover one, then keep it on the Approvals tab.")
    for fact in facts:
        text_col, forget_col = st.columns([7, 1])
        text_col.write(fact["fact"])
        if forget_col.button("Forget", key=f"forget-{fact['id']}"):
            memory.delete_fact(fact["id"])
            st.rerun()
    st.subheader("Action plans")
    plans = memory.get_action_plans()
    if plans:
        st.dataframe(pd.DataFrame([{"Line": p["line"], "Week": p["week"], "Cause": p["cause"], "Status": p["status"],
                                    "Actions": len(p["plan"]["actions"]), "Note": p["reviewer_note"]} for p in plans]),
                     hide_index=True, width="stretch")
    else:
        st.write("No decisions yet.")
    st.subheader("Audit log")
    log = memory.get_audit_log(30)
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, width="stretch")
    else:
        st.write("Empty.")

# ===========================================================================
# 7. Evaluation
# ===========================================================================
with tabs[6]:
    from adherence import evaluation

    st.subheader("Evaluation against the planted ground truth")
    if st.button("Run free evaluations"):
        detection = evaluation.evaluate_miss_detection()
        m = detection["metrics"]
        a, b, c, d = st.columns(4)
        a.metric("Recall", m["recall"])
        b.metric("Precision", m["precision"])
        c.metric("False alarms", m["false_alarms"])
        d.metric("Right KPI type", m["kpi_type_correct"])
        causes = evaluation.evaluate_root_causes(use_agent=False)
        st.markdown(f"**Root cause, rule-based pipeline:** accuracy {causes['metrics']['pipeline_accuracy']}")
        st.dataframe(causes["table"], hide_index=True, width="stretch")
        retrieval = evaluation.evaluate_retrieval()
        st.markdown(f"**Retrieval** (embeddings: {retrieval['embeddings']})")
        st.dataframe(retrieval["table"], hide_index=True)
        st.markdown("**Parallel review graph vs plain loop**")
        st.json(evaluation.compare_parallel_vs_loop())
    if config.DEMO_MODE:
        st.info("Agent root-cause accuracy, tool-calling accuracy and LLM-as-a-judge need an API key.")
    elif st.button("Run AI evaluations (costs a few cents)"):
        with st.spinner("The investigator agent works through all 4 planted misses..."):
            causes = evaluation.evaluate_root_causes(use_agent=True)
        st.markdown("**Root cause: agent vs pipeline**")
        st.json(causes["metrics"])
        st.dataframe(causes["table"], hide_index=True, width="stretch")
        with st.spinner("Running tool-calling tests..."):
            tools_result = evaluation.evaluate_tool_calling()
        st.markdown("**Tool calling**")
        st.json(tools_result["metrics"])
        st.dataframe(tools_result["table"], hide_index=True, width="stretch")
        for plan in memory.get_action_plans()[:3]:
            score = evaluation.judge_action_plan(plan["plan"], plan["plan"]["summary"])
            st.write(f"Judge, {plan['line']} week {plan['week']}:", score.model_dump() if score else "n/a")
