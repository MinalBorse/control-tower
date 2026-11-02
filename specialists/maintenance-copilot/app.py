"""
app.py
======
The Streamlit user interface. This is the ONLY file you run:

    uv run streamlit run app.py        (or: streamlit run app.py)

Pages (tabs):
    Fleet          -> all machines at a glance + sensor charts
    Investigate    -> run the LangGraph investigation for one machine
    Approvals      -> human-in-the-loop: approve or reject work orders and memories
    Ask            -> chat with the ReAct agent (needs an API key)
    Memory         -> long-term memory, work orders, audit log
    Evaluation     -> run every evaluation from the course
    How it works   -> short explanation, see README.md for the diagrams

Streamlit basics used here (for juniors):
- Streamlit runs this whole file from top to bottom on EVERY click.
- `st.session_state` keeps values between those reruns (like a small dictionary).
- `@st.cache_data` remembers results of slow functions, so they do not re-run.
"""

import uuid

import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from copilot import config, memory
from copilot.analysis import SENSORS
from copilot.data_generator import load_sensor_data
from copilot.llm import COST_TRACKER

# ---------------------------------------------------------------------------
# Page setup
# ---------------------------------------------------------------------------
st.set_page_config(page_title="Maintenance Copilot", page_icon="🛠️", layout="wide")

# Status colours: the ONLY place colour carries meaning in this app.
STATUS_COLOURS = {"normal": "#2E7D5B", "warning": "#C98A0B", "critical": "#B8322A"}
STATUS_ICONS = {"normal": "🟢", "warning": "🟠", "critical": "🔴"}

# A little CSS for the status labels.
st.markdown(
    """
    <style>
    .status-pill { display:inline-block; padding:0.15rem 0.6rem; border-radius:0.4rem;
                   color:white; font-weight:600; font-size:0.85rem; }
    .muted { color:#5B6872; font-size:0.9rem; }
    </style>
    """,
    unsafe_allow_html=True,
)


def status_pill(severity: str) -> str:
    """HTML for a small coloured status label."""
    return f'<span class="status-pill" style="background:{STATUS_COLOURS[severity]}">{severity}</span>'


# ---------------------------------------------------------------------------
# Cached data loading
# ---------------------------------------------------------------------------
@st.cache_data
def get_sensor_table() -> pd.DataFrame:
    return load_sensor_data()


@st.cache_resource
def warm_up_knowledge_base():
    """Build the vector database once per app start (it can take a moment with real embeddings)."""
    from copilot.knowledge_base import get_knowledge_base

    return get_knowledge_base()


@st.cache_data
def fleet_scan(day: int) -> dict:
    """The parallel LangGraph fleet scan, cached per day."""
    from copilot.workflow import run_fleet_scan

    return run_fleet_scan(day)


warm_up_knowledge_base()

# Values that must survive reruns.
st.session_state.setdefault("chat_thread", f"chat-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("last_investigation", None)

# ---------------------------------------------------------------------------
# Sidebar: replay day, mode, cost
# ---------------------------------------------------------------------------
with st.sidebar:
    st.header("🛠️ Maintenance Copilot")
    st.caption(f"Plant: {config.PLANT_NAME}")

    day = st.slider(
        "Replay day",
        min_value=config.BASELINE_DAYS + 1,
        max_value=30,
        value=26,
        help="The data covers 30 days. Move the slider to 'travel in time' and see what the copilot knew on that day.",
    )

    if config.DEMO_MODE:
        st.warning(
            "Demo mode: no API key found. Analysis, search, graphs and evaluations work. "
            "AI text uses simple rules instead. Add OPENROUTER_API_KEY to .env for the real AI."
        )
    else:
        st.success(f"Live mode\n\nCheap model: `{config.CHEAP_MODEL}`\n\nStrong model: `{config.STRONG_MODEL}`")

    st.subheader("Cost so far")
    cost = COST_TRACKER.summary()
    st.metric("LLM calls", cost["llm_calls"])
    st.metric("Cost (USD)", f"{cost['cost_usd']:.4f}")
    st.caption(f"Tokens in/out: {cost['input_tokens']} / {cost['output_tokens']}")
    st.caption("LangSmith tracing: " + ("on" if config.LANGSMITH_ENABLED else "off (see README)"))

tabs = st.tabs(["Fleet", "Investigate", "Approvals", "Ask", "Memory", "Evaluation", "How it works"])

# ===========================================================================
# TAB 1: Fleet overview
# ===========================================================================
with tabs[0]:
    scan = fleet_scan(day)
    summary = scan["summary"]

    st.subheader(f"Fleet on day {day}")
    col1, col2, col3 = st.columns(3)
    col1.metric("🟢 Normal", summary["normal"])
    col2.metric("🟠 Warning", summary["warning"])
    col3.metric("🔴 Critical", summary["critical"])

    table = pd.DataFrame(
        [
            {
                "Machine": f["machine_id"],
                "Type": f["machine_type"],
                "Status": f"{STATUS_ICONS[f['severity']]} {f['severity']}",
                "Main sensor": f["main_sensor"],
                "Max |z|": f["max_abs_z"],
                "Error code": f["error_code"],
                "First guess (code)": f["suspected_fault"],
            }
            for f in scan["findings"]
        ]
    )
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption(
        "All numbers on this page are calculated by code (z-score of the last 24 hours vs the first 7 days). "
        f"Warning at |z| ≥ {config.WARNING_Z}, critical at |z| ≥ {config.CRITICAL_Z}."
    )

    # Sensor chart for one machine
    st.subheader("Sensor history")
    machine_ids = [f["machine_id"] for f in scan["findings"]]
    flagged = [f["machine_id"] for f in scan["findings"] if f["severity"] != "normal"]
    chosen = st.selectbox("Machine", machine_ids, index=machine_ids.index(flagged[0]) if flagged else 0)

    sensors = get_sensor_table()
    machine_data = sensors[(sensors["machine_id"] == chosen) & (sensors["day"] <= day)]
    baseline = machine_data[machine_data["day"] <= config.BASELINE_DAYS]

    figure = make_subplots(rows=2, cols=2, subplot_titles=SENSORS, vertical_spacing=0.14)
    for index, sensor in enumerate(SENSORS):
        row, col = index // 2 + 1, index % 2 + 1
        mean, std = baseline[sensor].mean(), baseline[sensor].std()
        # Shaded band = normal range (baseline mean ± warning threshold).
        figure.add_hrect(
            y0=mean - config.WARNING_Z * std, y1=mean + config.WARNING_Z * std,
            fillcolor="#2E7D5B", opacity=0.08, line_width=0, row=row, col=col,
        )
        figure.add_trace(
            go.Scatter(x=machine_data["hour"] / 24, y=machine_data[sensor], mode="lines",
                       line={"width": 1, "color": "#2F5D7C"}, name=sensor, showlegend=False),
            row=row, col=col,
        )
    figure.update_layout(height=520, margin={"l": 10, "r": 10, "t": 40, "b": 10},
                         paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="white")
    figure.update_xaxes(title_text="day")
    st.plotly_chart(figure, width="stretch")
    st.caption("Green band = normal range learned from the first 7 days. A single spike (like on M-08) is not an alarm.")

# ===========================================================================
# TAB 2: Investigate one machine (LangGraph investigation graph)
# ===========================================================================
with tabs[1]:
    from copilot.workflow import get_audit_log, start_investigation

    st.subheader("Investigate a machine")
    st.markdown(
        '<p class="muted">Runs the LangGraph workflow: analyse → (if unhealthy) diagnose with the manual → '
        "write a work order → pause for human approval.</p>",
        unsafe_allow_html=True,
    )

    default_index = machine_ids.index(flagged[0]) if flagged else 0
    target = st.selectbox("Machine to investigate", machine_ids, index=default_index, key="investigate_machine")

    if st.button("Start investigation", type="primary"):
        with st.spinner("Running the investigation graph..."):
            st.session_state["last_investigation"] = start_investigation(target, day)

    run = st.session_state["last_investigation"]
    if run:
        st.markdown(f"**Thread** `{run['thread_id']}` · status: **{run['status']}**")

        with st.expander("Step-by-step log (every graph node writes one line)", expanded=True):
            for line in get_audit_log(run["thread_id"]):
                st.write("•", line)

        if run["pending"]:
            pending = run["pending"]
            st.markdown(f"Severity: {status_pill(pending['severity'])}", unsafe_allow_html=True)
            left, right = st.columns(2)
            with left:
                st.markdown("**Diagnosis**")
                st.json(pending["diagnosis"])
            with right:
                st.markdown("**Draft work order**")
                st.json(pending["work_order"])
            st.info("The graph is paused at `interrupt()`. Open the Approvals tab to approve or reject.")
        elif run["status"] == "no_action":
            st.success("This machine is healthy. The graph ended without calling the AI.")

# ===========================================================================
# TAB 3: Approvals (human-in-the-loop)
# ===========================================================================
with tabs[2]:
    from copilot.workflow import get_pending_approval, resume_investigation

    st.subheader("Work orders waiting for approval")
    waiting = memory.get_investigations(status="waiting_approval")
    if not waiting:
        st.write("Nothing to approve. Start an investigation on a machine with a warning or critical status.")

    for item in waiting:
        pending = get_pending_approval(item["thread_id"])
        if pending is None:
            continue
        work_order = pending["work_order"]
        with st.expander(f"{STATUS_ICONS[pending['severity']]} {work_order['title']}  ·  day {item['day']}", expanded=True):
            st.markdown(f"**Priority:** {work_order['priority']}  ·  **Estimated:** {work_order['estimated_hours']} h")
            st.markdown(f"**Problem:** {work_order['problem']}")
            st.markdown("**Actions**")
            for number, action in enumerate(work_order["actions"], start=1):
                st.markdown(f"{number}. {action}")
            st.markdown("**Parts:** " + (", ".join(work_order["parts_needed"]) or "none"))
            st.markdown("**Safety:** " + " ".join(work_order["safety_notes"]))
            st.caption("Manual sources: " + ", ".join(pending["diagnosis"].get("manual_sources", [])))

            note = st.text_input("Note (optional)", key=f"note-{item['thread_id']}")
            approve_col, reject_col = st.columns(2)
            if approve_col.button("Approve work order", key=f"ok-{item['thread_id']}", type="primary"):
                resume_investigation(item["thread_id"], "approve", note)
                st.rerun()
            if reject_col.button("Reject work order", key=f"no-{item['thread_id']}"):
                resume_investigation(item["thread_id"], "reject", note)
                st.rerun()

    st.divider()
    st.subheader("Memories waiting for approval")
    st.caption("The assistant can only PROPOSE memories. Nothing is remembered until you approve it.")
    pending_facts = memory.get_facts(status="pending")
    if not pending_facts:
        st.write("No proposed memories.")
    for fact in pending_facts:
        text_col, ok_col, no_col = st.columns([6, 1, 1])
        text_col.write(f"{fact['machine_id'] or 'plant'}: {fact['fact']}")
        if ok_col.button("Keep", key=f"fact-ok-{fact['id']}"):
            memory.set_fact_status(fact["id"], approved=True)
            st.rerun()
        if no_col.button("Discard", key=f"fact-no-{fact['id']}"):
            memory.set_fact_status(fact["id"], approved=False)
            st.rerun()

# ===========================================================================
# TAB 4: Ask the copilot (ReAct agent)
# ===========================================================================
with tabs[3]:
    st.subheader("Ask the copilot")
    st.markdown(
        '<p class="muted">A ReAct agent: it decides itself which tools to use '
        "(machine status, manual search, repair history, propose a memory).</p>",
        unsafe_allow_html=True,
    )

    if config.DEMO_MODE:
        st.info(
            "The chat needs a real language model. Add OPENROUTER_API_KEY to your .env file and restart. "
            "Everything else in the app works without a key."
        )
    else:
        from copilot.assistant import ask, build_assistant

        @st.cache_resource
        def get_agent():
            return build_assistant()

        agent = get_agent()

        # Show the conversation so far.
        for turn in st.session_state["chat_history"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
                if turn.get("tool_steps"):
                    with st.expander("Tools used"):
                        st.json(turn["tool_steps"])

        question = st.chat_input("e.g. Why is M-05 flagged, and what should we check first?")
        if question:
            st.session_state["chat_history"].append({"role": "user", "content": question})
            with st.spinner("Thinking..."):
                try:
                    reply = ask(agent, question, st.session_state["chat_thread"], day)
                    st.session_state["chat_history"].append(
                        {"role": "assistant", "content": reply["answer"], "tool_steps": reply["tool_steps"]}
                    )
                except Exception as error:  # noqa: BLE001
                    st.session_state["chat_history"].append(
                        {"role": "assistant", "content": f"Something went wrong: {error}. Please try again."}
                    )
            st.rerun()

        if st.button("Start a new chat"):
            st.session_state["chat_thread"] = f"chat-{uuid.uuid4().hex[:8]}"
            st.session_state["chat_history"] = []
            st.rerun()

# ===========================================================================
# TAB 5: Memory
# ===========================================================================
with tabs[4]:
    st.subheader("Remembered facts (long-term memory)")
    facts = memory.get_facts()
    if not facts:
        st.write("No approved facts yet. Ask the copilot to remember something, then approve it.")
    for fact in facts:
        text_col, forget_col = st.columns([7, 1])
        text_col.write(f"{fact['machine_id'] or 'plant'}: {fact['fact']}")
        if forget_col.button("Forget", key=f"forget-{fact['id']}"):
            memory.delete_fact(fact["id"])
            st.rerun()

    st.subheader("Work orders")
    orders = memory.get_work_orders()
    if orders:
        st.dataframe(
            pd.DataFrame([
                {"Machine": o["machine_id"], "Day": o["day"], "Title": o["title"], "Priority": o["priority"],
                 "Status": o["status"], "Note": o["reviewer_note"]}
                for o in orders
            ]),
            hide_index=True, width="stretch",
        )
    else:
        st.write("No work orders yet.")

    st.subheader("Repair history")
    history_machine = st.selectbox("Machine", machine_ids, key="history_machine")
    history = memory.get_repair_history(history_machine)
    if history:
        st.dataframe(pd.DataFrame(history), hide_index=True, width="stretch")
    else:
        st.write("No repairs recorded.")

    st.subheader("Audit log")
    st.caption("Every tool call, blocked input, detected loop and safety alert.")
    log = memory.get_audit_log(30)
    if log:
        st.dataframe(pd.DataFrame(log), hide_index=True, width="stretch")
    else:
        st.write("Empty.")

# ===========================================================================
# TAB 6: Evaluation
# ===========================================================================
with tabs[5]:
    from copilot import evaluation
    from copilot.workflow import compare_parallel_vs_sequential

    st.subheader("Evaluation")
    st.caption("Free checks run on code only. AI checks need an API key and cost a few cents.")

    if st.button("Run free evaluations"):
        detection = evaluation.evaluate_detection()
        st.markdown("**1. Detection vs ground truth** (replays every day from 8 to 30)")
        metrics = detection["metrics"]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Recall", metrics["recall"])
        c2.metric("Precision", metrics["precision"])
        c3.metric("False alarms", metrics["false_alarms"])
        c4.metric("Avg. warning before failure", f"{metrics['avg_lead_time_days']} days")
        st.dataframe(detection["table"], hide_index=True, width="stretch")

        retrieval = evaluation.evaluate_retrieval()
        st.markdown(f"**2. Retrieval quality** (embeddings: {retrieval['embeddings']})")
        st.dataframe(retrieval["table"], hide_index=True)

        st.markdown("**3. Parallel vs sequential fleet scan**")
        st.json(compare_parallel_vs_sequential(day))

    st.divider()
    if config.DEMO_MODE:
        st.info("AI evaluations (tool calling, LLM-as-a-judge, faithfulness, prompt variants) need an API key.")
    else:
        if st.button("Run AI evaluations (costs a few cents)"):
            with st.spinner("Running tool-calling tests..."):
                tool_result = evaluation.evaluate_tool_calling()
            st.markdown("**4. Tool calling**")
            st.json(tool_result["metrics"])
            st.dataframe(tool_result["table"], hide_index=True, width="stretch")

            orders = memory.get_work_orders()[:3]
            if orders:
                st.markdown("**5. LLM-as-a-judge on the latest work orders**")
                for order in orders:
                    score = evaluation.judge_work_order(order["content"], [order["content"]["problem"]])
                    st.write(order["title"], score.model_dump() if score else "n/a")

            with st.spinner("Comparing prompt variants..."):
                st.markdown("**6 + 7. Prompt variants with faithfulness**")
                st.dataframe(evaluation.compare_prompt_variants(day), hide_index=True)

# ===========================================================================
# TAB 7: How it works
# ===========================================================================
with tabs[6]:
    st.subheader("How it works")
    st.markdown(
        """
**One rule runs through the whole project:**
numbers come from code, the AI only explains them, and a human approves every action.

| Part | What it does | Course topic |
|---|---|---|
| `analysis.py` | z-scores and trends, severity rules | Code before AI |
| `knowledge_base.py` | manuals → chunks → ChromaDB + BM25, hybrid search | Sprint 2 RAG |
| `workflow.py` | fleet scan (parallel) and investigation graph | Sprint 3 LangGraph |
| `assistant.py` | ReAct chat agent with tools | Sprint 3 agents |
| `middleware.py` | security, loop guard, model choice, number check | Sprint 3 middleware |
| `memory.py` | facts, repairs, work orders in SQLite | Sprint 3 long-term memory |
| `evaluation.py` | detection, retrieval, tool calling, judge, faithfulness | Sprint 1 and 2 evaluation |
| `mcp_server.py` | read-only tools for other AI apps | Sprint 2 MCP |

The README contains diagrams for every concept.
        """
    )
