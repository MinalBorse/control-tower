"""
app.py
======
The Werk Nord Quality and Service Excellence Center. Run:   uv run streamlit run app.py

17 pages. Sign-in is SIMULATED: pick a role in the sidebar (quality engineer, quality manager,
engineering lead, plant manager). The 8D graph checks it at every approval stop.
"""

import pandas as pd
import streamlit as st

from qse import charts, config, release2, reliability, service, spc
from qse.llm import COST_TRACKER
from qse.traceability import change_impact, recall_scope, supplier_recovery, suspect_batches

st.set_page_config(page_title="Werk Nord Quality & Service", page_icon="🎯", layout="wide")

# "Precision lab" look: white paper, graphite ink, one indigo accent, a monospace font for measurements.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Public+Sans:wght@400;600;700&family=JetBrains+Mono:wght@500&display=swap');
html, body, [class*="css"], .stMarkdown, button, input { font-family: 'Public Sans', 'Segoe UI', Arial, sans-serif !important; }
.stApp { background: #FFFFFF; }
section[data-testid="stSidebar"] { background: #1E2328; }
section[data-testid="stSidebar"] * { color: #E8EAED !important; }
h1, h2, h3 { color: #1E2328 !important; font-weight: 700 !important; }
.lab-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin: 4px 0 16px; }
.lab-tile { border: 1px solid #E3E6EA; border-radius: 6px; padding: 12px 14px; background: #FAFBFC; }
.lab-tile .t { color: #5B636B; font-size: 0.85rem; }
.lab-tile .v { font-family: 'JetBrains Mono', monospace; font-size: 1.6rem; color: #1E2328; }
.lab-tile .n { color: #5B636B; font-size: 0.8rem; }
.lab-dot { display: inline-block; width: 9px; height: 9px; border-radius: 50%; margin-right: 6px; }
</style>
""", unsafe_allow_html=True)


def show(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def tiles(items):
    html = "".join(f'<div class="lab-tile"><div class="t"><span class="lab-dot" style="background:{charts.STATUS.get(c, "#8A93C9")}"></span>{t}</div>'
                   f'<div class="v">{v}</div><div class="n">{n}</div></div>' for t, v, n, c in items)
    st.markdown(f'<div class="lab-tiles">{html}</div>', unsafe_allow_html=True)


st.session_state.setdefault("runs", {})
st.session_state.setdefault("chat", [])

PAGES = ["Overview", "SPC", "Gauge R&R", "Warranty & reliability", "Traceability & recall", "8D investigations", "Service planning",
         "Spare parts", "Cost of poor quality", "Vision inspection", "Voice of the customer", "FMEA & CAPA", "Engineering changes",
         "Audit readiness", "Ask the center", "Evaluation", "About"]

with st.sidebar:
    st.markdown("### 🎯 Werk Nord\n**Quality & Service Excellence Center**")
    page = st.radio("Navigation", PAGES, label_visibility="collapsed")
    st.markdown("---")
    role = st.selectbox("Signed in as (simulated)", list(config.ROLE_RANK))
    st.caption("Demo mode: planted data, rules and code." if config.DEMO_MODE else f"Live mode: {config.CHEAP_MODEL}")
    st.caption(f"LLM calls {COST_TRACKER.summary()['llm_calls']}, cost {COST_TRACKER.summary()['cost_usd']:.4f} USD")

# ===========================================================================
if page == "Overview":
    st.title("Quality and service at a glance")
    signal, cap = spc.first_signal(), spc.capability()
    scope = recall_scope(suspect_batches())
    worn = reliability.weibull_fit("worn-tool housings")
    plan = service.schedule()
    tiles([("SPC warning", f"{signal['days_of_warning']} days", "before the first part out of tolerance", "amber"),
           ("Lowest Cpk", f"{cap['cpk'].min()}", "minimum 1.33", "red"),
           ("Recall scope", f"{scope['units']} units", f"instead of {scope['units_without_traceability']}", "amber"),
           ("Warranty reserve", f"{worn['reserve_eur']:,} €", f"{worn['more_failures_expected']} more failures expected", "red"),
           ("SLA breaches", plan["sla_breaches"], "after optimising across regions", "green" if plan["sla_breaches"] <= 1 else "amber")])
    show(charts.xbar_chart())
    left, right = st.columns(2)
    with left:
        show(charts.cpk_trend())
        show(charts.copq_stack())
    with right:
        show(charts.weibull_plot())
        show(charts.pareto())

elif page == "SPC":
    st.title("Statistical process control: L2 bore diameter")
    st.caption("Control limits from a stable reference period (days 0-29). Run rules catch the drift before parts leave the tolerance.")
    signal = spc.first_signal()
    tiles([("First trend signal", f"day {signal['first_trend_day']}", "run rule R2/R3/R5", "amber"),
           ("First part out of tolerance", f"day {signal['first_out_of_tolerance_day']}", "", "red"),
           ("Warning time", f"{signal['days_of_warning']} days", "to act before bad parts", "green")])
    show(charts.xbar_chart())
    show(charts.range_chart())
    left, right = st.columns(2)
    with left:
        show(charts.capability_histogram())
    with right:
        show(charts.cpk_trend())
    st.markdown("**Single outliers (not trends)**")
    st.dataframe(spc.outliers(), hide_index=True, width="stretch")

elif page == "Gauge R&R":
    st.title("Measurement system analysis (gauge R&R)")
    st.caption("Before blaming the process: is the measuring device good enough?")
    show(charts.gauge_rr_bars())
    show(charts.operator_boxes())
    st.dataframe(spc.gauge_rr(), hide_index=True, width="stretch")

elif page == "Warranty & reliability":
    st.title("Warranty and reliability")
    show(charts.weibull_plot())
    left, right = st.columns(2)
    with left:
        show(charts.failure_forecast())
        show(charts.claim_validation())
    with right:
        show(charts.reserve_bars())
        show(charts.claims_heatmap())
    st.dataframe(reliability.weibull_all(), hide_index=True, width="stretch")
    st.dataframe(reliability.validate_claims().query("verdict != 'valid'"), hide_index=True, width="stretch")

elif page == "Traceability & recall":
    st.title("Traceability and recall scope")
    scope, recovery = recall_scope(suspect_batches()), supplier_recovery()
    tiles([("Suspect batches", len(scope["batches"]), f"{scope['batches'][0]} to {scope['batches'][-1]}", "amber"),
           ("Units to recall", scope["units"], f"at {len(scope['customers'])} customers", "red"),
           ("Recall cost", f"{scope['cost_eur']:,} €", f"vs {scope['units_without_traceability'] * config.RECALL_VISIT_EUR:,} € without traceability", "green"),
           ("Supplier recovery", f"{recovery['recoverable_eur']:,} €", f"{recovery['claims']} seal claims, {recovery['supplier']}", "green")])
    show(charts.recall_sankey())
    left, right = st.columns(2)
    with left:
        show(charts.recall_map())
    with right:
        show(charts.recall_comparison())
    st.dataframe(scope["customers"], hide_index=True, width="stretch")

elif page == "8D investigations":
    from qse.workflow import CASES, decide, start

    st.title("8D investigations")
    st.caption("A swarm of agents, one per discipline. The challenger stops cases that are not process problems. Three approval stops.")
    case = st.selectbox("Case", list(CASES), format_func=lambda c: f"{c}  {CASES[c]['title']}")
    if st.button("Start the 8D", type="primary"):
        st.session_state["runs"][case] = start(case)
    run = st.session_state["runs"].get(case)
    show(charts.eightd_board({c: r for c, r in st.session_state["runs"].items()}))
    if run:
        for step in run.get("steps", []):
            st.markdown(f"**{step['discipline']}:** {step['text']}")
        if run.get("verdict", {}).get("reason"):
            st.info(f"Challenger: {run['verdict']['reason']}")
        if CASES[case]["kind"] == "drift" and any(s["discipline"].startswith("D4") for s in run.get("steps", [])):
            show(charts.fishbone())
        if run.get("waiting"):
            st.warning(f"Waiting for approval: **{run['stage']}**, needs **{run['needed_role']}**. You are **{role}**.")
            ok, no = st.columns(2)
            if ok.button("Approve", type="primary"):
                st.session_state["runs"][case] = decide(run["thread_id"], "approve", role)
                st.rerun()
            if no.button("Reject"):
                st.session_state["runs"][case] = decide(run["thread_id"], "reject", role)
                st.rerun()
        else:
            st.success(run["status"])
        with st.expander("Step-by-step log"):
            for line in run.get("audit_log", []):
                st.write("•", line)

elif page == "Service planning":
    st.title("Field service planning")
    st.caption("An exact optimiser (MILP) assigns jobs by skill and capacity, and may lend technicians to an overloaded region.")
    plan = service.schedule()
    tiles([("Jobs planned", len(plan["plan"]), f"of {len(plan['plan']) + plan['sla_breaches']}", "green"),
           ("SLA breaches", plan["sla_breaches"], "jobs nobody can do this week", "amber"),
           ("Travel cost", f"{plan['travel_cost_eur']:,} €", "", None)])
    show(charts.route_map())
    left, right = st.columns(2)
    with left:
        show(charts.utilisation())
    with right:
        show(charts.sla_comparison())
    st.dataframe(plan["plan"][["job_id", "customer", "region", "name", "tech_region", "skill", "hours", "travel_h"]], hide_index=True, width="stretch")

elif page == "Spare parts":
    st.title("Spare-parts forecast")
    st.caption("For intermittent demand. Croston ignores a long run of zero months at the end; TSB updates the chance of demand every month.")
    show(charts.spare_forecast())
    st.dataframe(service.spare_forecast(), hide_index=True, width="stretch")

elif page == "Cost of poor quality":
    st.title("Cost of poor quality")
    c = reliability.copq()
    tiles([("October total", f"{c['total'].iloc[-1]:,} €", f"July {c['total'].iloc[0]:,} €", "red"),
           ("At the customer", f"{c['external_share_pct'].iloc[-1]} %", "external failure share in October", "red")])
    left, right = st.columns(2)
    with left:
        show(charts.copq_stack())
    with right:
        show(charts.copq_pyramid())

elif page == "Vision inspection":
    st.title("Image-based defect detection")
    st.caption("Synthetic images (real photos are confidential). Below 80 % confidence a person checks the part.")
    show(charts.vision_gallery())
    result = release2.inspect_batch()
    tiles([("Accuracy", f"{(result['true'] == result['predicted']).mean():.0%}", f"{len(result)} new parts", "green"),
           ("Sent to a person", int(result["to_person"].sum()), "low confidence", "amber")])
    show(charts.vision_confidence())
    st.dataframe(result[result["to_person"]], hide_index=True, width="stretch")

elif page == "Voice of the customer":
    st.title("Voice of the customer")
    voc = release2.voice_of_customer()
    tiles([("Service notes", len(voc["notes"]), "clustered by topic", None), ("Cluster purity", voc["purity"], "vs the true topics", "green")])
    show(charts.voc_clusters())
    st.dataframe(voc["clusters"], hide_index=True, width="stretch")

elif page == "FMEA & CAPA":
    st.title("FMEA and CAPA effectiveness")
    show(charts.fmea_rpn())
    st.dataframe(release2.fmea_updated(), hide_index=True, width="stretch")
    show(charts.capa_bars())
    st.dataframe(release2.capa_effectiveness(), hide_index=True, width="stretch")

elif page == "Engineering changes":
    st.title("Engineering change impact")
    from qse.data_generator import load
    ecr = st.selectbox("Change request", list(load("changes")["ecr_id"]))
    impact = change_impact(ecr)
    tiles([("Units in the field", impact["units_in_field"], "carry the old design", "amber"), ("Open service jobs", impact["open_service_jobs"], "", None),
           ("Approver", impact["approver"], "", None)])
    st.json(impact)

elif page == "Audit readiness":
    st.title("Audit readiness (ISO 9001)")
    st.caption("Our own short summaries of the requirements (the standard's text is copyrighted), mapped to the evidence this system produces.")
    st.dataframe(release2.audit_readiness(), hide_index=True, width="stretch")

elif page == "Ask the center":
    st.title("Ask the center")
    if config.DEMO_MODE:
        st.info("The assistant needs a language model. Add OPENROUTER_API_KEY to .env and restart.")
    else:
        from qse.agents import ask, build_chat_agent

        @st.cache_resource
        def agent():
            return build_chat_agent()

        for turn in st.session_state["chat"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
        q = st.chat_input("How many more housing failures should we expect?")
        if q:
            st.session_state["chat"].append({"role": "user", "content": q})
            st.session_state["chat"].append({"role": "assistant", "content": ask(agent(), q, "chat-1")["answer"]})
            st.rerun()

elif page == "Evaluation":
    from qse.evaluation import evaluate

    st.title("Evaluation against the planted stories")
    if st.button("Run the evaluation", type="primary"):
        results = evaluate()
        tiles([("Checks passed", f"{sum(results.values())} / {len(results)}", "", "green" if all(results.values()) else "red")])
        st.dataframe(pd.DataFrame([{"check": k, "result": "PASS" if v else "FAIL"} for k, v in results.items()]), hide_index=True, width="stretch")

else:
    st.title("About")
    st.markdown("""
- **Production quality:** X-bar/R charts with run rules, Cpk, gauge R&R, image-based defect detection.
- **Problem solving:** 8D as a swarm of agents with a challenger and three approval stops; fishbone; FMEA from field data; CAPA tests.
- **Warranty:** claim validation, Weibull forecast and reserve, supplier recovery.
- **Traceability:** batch -> serial -> customer, an exact recall list, engineering change impact.
- **Service:** optimised technician routes, spare-parts forecast (Croston), voice of the customer.
- **Management:** cost of poor quality, audit readiness. Link to the Werk Nord Control Tower via the MCP server.
""")
