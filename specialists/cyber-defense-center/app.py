"""
app.py
======
The Werk Nord Cyber Defense Center. Run:   uv run streamlit run app.py

Pages (left navigation): Overview, Alerts, Incidents (war room), Attack paths, MITRE ATT&CK,
Identity, Network & OT, Posture, Cyber risk in euros, Compliance & deadlines, Ask the SOC,
Evaluation, About.

SIGN-IN is SIMULATED: you pick a role in the sidebar. This is enough to show that a containment
step needs the right role (analyst / senior analyst / CISO). A real deployment would use the
company's single sign-on. All charts come from cyber/charts.py, all numbers from code.
"""

import uuid

import pandas as pd
import streamlit as st

from cyber import charts, config, correlation, detections, governance, risk
from cyber.attack_graph import blast_radius
from cyber.impact import business_impact, containment_options
from cyber.incident_memory import get_preferences, set_preference
from cyber.llm import COST_TRACKER

st.set_page_config(page_title="Werk Nord Cyber Defense Center", page_icon="🛡️", layout="wide")

# Dark "night shift" look. Severity colours are the only bright colours on the page.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@500&display=swap');
html, body, [class*="css"], .stMarkdown, button, input { font-family: 'IBM Plex Sans', 'Segoe UI', Arial, sans-serif !important; }
.stApp { background: #0E1621; color: #DCE3EA; }
section[data-testid="stSidebar"] { background: #0A111A; }
section[data-testid="stSidebar"] * { color: #DCE3EA !important; }
h1, h2, h3 { color: #FFFFFF !important; }
.soc-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin: 6px 0 16px; }
.soc-tile { background: #152231; border: 1px solid #22303C; border-radius: 6px; padding: 12px 14px; }
.soc-tile .t { color: #8FA3B5; font-size: 0.85rem; }
.soc-tile .v { font-family: 'IBM Plex Mono', monospace; font-size: 1.7rem; color: #FFFFFF; }
.soc-tile .n { color: #8FA3B5; font-size: 0.8rem; }
.soc-sev { display: inline-block; width: 10px; height: 10px; border-radius: 50%; margin-right: 6px; }
</style>
""", unsafe_allow_html=True)

SEV_COLOUR = charts.SEVERITY


def show(figure):
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


def tiles(items):
    """Small KPI tiles: (label, value, note, severity or None)."""
    html = "".join(f'<div class="soc-tile" style="border-left: 4px solid {SEV_COLOUR.get(sev, "#22303C")}">'
                   f'<div class="t">{label}</div><div class="v">{value}</div><div class="n">{note}</div></div>'
                   for label, value, note, sev in items)
    st.markdown(f'<div class="soc-tiles">{html}</div>', unsafe_allow_html=True)


st.session_state.setdefault("runs", {})          # incident id -> latest investigation snapshot
st.session_state.setdefault("chat_thread", f"chat-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("chat", [])

PAGES = ["Overview", "Release 2 lab", "Alerts", "Incidents", "Attack paths", "MITRE ATT&CK", "Identity", "Network & OT", "Posture",
         "Cyber risk in euros", "Compliance & deadlines", "Ask the SOC", "Evaluation", "About"]

with st.sidebar:
    st.markdown("### 🛡️ Werk Nord\n**Cyber Defense Center**")
    page = st.radio("Navigation", PAGES, label_visibility="collapsed")
    st.markdown("---")
    role = st.selectbox("Signed in as (simulated)", list(config.ROLE_RANK), help="Decides which containment steps you may approve.")
    st.caption("Demo mode: rules and code run everything; add OPENROUTER_API_KEY for the AI analysts." if config.DEMO_MODE
               else f"Live mode: {config.CHEAP_MODEL} / {config.STRONG_MODEL}")
    cost = COST_TRACKER.summary()
    st.caption(f"LLM calls {cost['llm_calls']}, cost {cost['cost_usd']:.4f} USD")

incidents = correlation.incidents()
open_incidents = [i for i in incidents if i["status"] == "open"]

# ===========================================================================
if page == "Overview":
    st.title("Security overview")
    st.caption("Werk Nord, 26 October to 1 November 2026 (simulated week)")
    alerts = detections.all_alerts()
    tiles([("Security health", f"{governance.overall_health():.0f}", "average of 14 areas", "medium"),
           ("Open incidents", len(open_incidents), f"{sum(i['severity'] == 'critical' for i in open_incidents)} critical", "critical"),
           ("Alerts this week", len(alerts), f"{alerts['entity'].nunique()} users or devices", None),
           ("False positives closed", sum(i["status"] != "open" for i in incidents), "explained by business context", "ok"),
           ("Revenue at risk", f"{sum(business_impact(i['incident_id'])['revenue_at_risk_eur'] for i in open_incidents):,} €",
            "open incidents", "high")])
    left, right = st.columns(2)
    with left:
        show(charts.health_gauge(governance.overall_health()))
        show(charts.alert_funnel())
        show(charts.incidents_by_severity())
    with right:
        show(charts.area_radar())
        show(charts.mttd_mttr())
    show(charts.alert_calendar())
    show(charts.area_bars())

elif page == "Alerts":
    st.title("Alerts")
    show(charts.alert_timeline())
    left, right = st.columns(2)
    with left:
        show(charts.risk_points())
    with right:
        show(charts.alerts_treemap())
    show(charts.ml_scores())
    st.dataframe(detections.all_alerts()[["alert_id", "time", "rule", "area", "title", "entity", "device", "points", "technique_id"]],
                 hide_index=True, width="stretch")

elif page == "Incidents":
    from cyber.workflow import decide, investigate

    st.title("Incident war room")
    labels = {i["incident_id"]: f"{i['incident_id']}  [{i['status'].replace('_', ' ')}, {i['severity']}]  {i['title']}" for i in incidents}
    chosen = st.selectbox("Incident", list(labels), format_func=labels.get,
                          index=list(labels).index(next(i["incident_id"] for i in incidents if "Impact" in i["tactics"])))
    inc = correlation.incident(chosen)
    tiles([("Status", inc["status"].replace("_", " "), inc["explanation"][:60] or "under investigation", "ok" if inc["status"] != "open" else "critical"),
           ("Severity", inc["severity"], f"{inc['points']} risk points", inc["severity"]),
           ("Attack stages", len(inc["tactics"]), ", ".join(inc["tactics"][:3]), None),
           ("Alerts", len(inc["alerts"]), ", ".join(inc["entities"][:3]), None)])
    show(charts.attack_timeline(chosen))
    left, right = st.columns(2)
    with left:
        show(charts.attack_replay(chosen))
    with right:
        show(charts.kill_chain_sankey(chosen))

    st.subheader("Investigate with the analyst swarm")
    if st.button("Start the investigation", type="primary"):
        with st.spinner("Analysts are handing the case to each other..."):
            st.session_state["runs"][chosen] = investigate(chosen)
    run = st.session_state["runs"].get(chosen)
    if run:
        show(charts.handoff_flow(run.get("handoffs", [])))
        for finding in run.get("findings", []):
            st.markdown(f"**{finding['analyst']} analyst:** {finding['summary']}")
            if finding["injection_ignored"]:
                st.warning(f"Ignored text addressed to the AI in {', '.join(finding['injection_ignored'])} (prompt injection in the logs).")
        challenge = run.get("challenge", {})
        if challenge:
            st.info(f"**Challenger: {challenge['verdict']}.** Best innocent explanation: {challenge['counter_argument']}. {challenge['why']}")
        if run.get("similar_cases"):
            with st.expander("Similar past cases (semantic memory)"):
                for case in run["similar_cases"]:
                    st.write(f"- ({case['score']}) {case['text']}")
        if run.get("impact"):
            show(charts.impact_vs_options(run["impact"], run["options"]))
            st.caption(run["impact"]["note"])
        if run.get("waiting"):
            options = [o["action"] for o in run["options"]]
            default = options.index(run["recommended"]["action"]) if run.get("recommended") else 0
            option = st.selectbox("Containment step", options, index=default)
            needed = next(o["approver"] for o in run["options"] if o["action"] == option)
            st.caption(f"This step needs: **{needed}**. You are signed in as **{role}**. (Simulated: nothing is really isolated.)")
            ok, no = st.columns(2)
            if ok.button("Approve", type="primary"):
                st.session_state["runs"][chosen] = decide(run["thread_id"], "approve", role, option)
                st.rerun()
            if no.button("Reject"):
                st.session_state["runs"][chosen] = decide(run["thread_id"], "reject", role, option)
                st.rerun()
        else:
            st.success(f"Status: {run['status'].replace('_', ' ')}")
        with st.expander("Step-by-step log"):
            for line in run.get("audit_log", []):
                st.write("•", line)
    show(charts.deadline_bars())

elif page == "Attack paths":
    st.title("Attack paths and blast radius")
    start = st.selectbox("If this account or device is compromised...", ["j.wagner", "ext_lager_service", "it.admin1", "t.becker", "LT-117"])
    radius = blast_radius(start)
    tiles([("Reachable", len(radius["reachable"]), "assets in total", None),
           ("Critical reachable", len(radius["critical"]), ", ".join(radius["critical"]) or "none", "critical" if radius["critical"] else "ok")])
    show(charts.attack_graph(start))
    for target, path in radius["paths"].items():
        st.write(f"**{target}:** " + " → ".join(path))
    show(charts.reach_bars())

elif page == "MITRE ATT&CK":
    st.title("MITRE ATT&CK")
    show(charts.attack_heatmap())
    st.dataframe(pd.DataFrame([{"rule": k, "area": v[0], "detects": v[1], "tactic": v[2], "technique": f"{v[4]} {v[3]}"}
                               for k, v in detections.RULES.items()]), hide_index=True, width="stretch")

elif page == "Identity":
    st.title("Identity and access")
    show(charts.login_map())
    show(charts.login_heatmap())

elif page == "Network & OT":
    st.title("Network and factory (OT)")
    show(charts.traffic_by_zone())
    show(charts.ot_timeline())

elif page == "Posture":
    st.title("Posture: how well protected are we?")
    st.caption("Exposures are weaknesses an attacker COULD use (NIST CSF Identify and Protect).")
    show(charts.exposures_by_area())
    left, right = st.columns(2)
    with left:
        show(charts.vulnerability_treemap())
        show(charts.admin_ages())
        show(charts.backup_ages())
    with right:
        show(charts.severity_vs_exposure())
        show(charts.awareness_scatter())
    st.dataframe(pd.DataFrame(detections.exposures()), hide_index=True, width="stretch")

elif page == "Cyber risk in euros":
    st.title("Cyber risk in euros")
    st.caption("Monte Carlo over 20,000 simulated years. All inputs are assumptions (see cyber/risk.py).")
    summary = risk.summary()
    tiles([("Expected loss per year", f"{summary['expected_loss_eur'].sum():,} €", "all scenarios", "high"),
           ("Bad year (90th percentile)", f"{risk.simulate()['total'].quantile(0.9):,.0f} €", "1 year in 10 is worse", "critical")])
    show(charts.expected_loss())
    left, right = st.columns(2)
    with left:
        show(charts.loss_histogram())
    with right:
        show(charts.exceedance())

elif page == "Compliance & deadlines":
    st.title("Compliance and reporting deadlines")
    st.caption("Deadlines use the hours in config.py. Check the current NIS2 and GDPR rules before real use.")
    show(charts.deadline_bars())
    st.dataframe(pd.DataFrame(governance.deadlines()), hide_index=True, width="stretch")
    show(charts.csf_coverage())
    st.dataframe(governance.csf_coverage(), hide_index=True, width="stretch")

elif page == "Ask the SOC":
    st.title("Ask the SOC assistant")
    st.caption("Read-only: it explains, it never contains. Long chats are trimmed with trim_messages.")
    with st.expander("My preferences (remembered in your own memory namespace)"):
        pref = st.text_input("How should the assistant answer you?", value=get_preferences(role).get("style", ""))
        if st.button("Remember"):
            set_preference(role, "style", pref)
            st.success("Saved in the namespace ('analysts', your role).")
    if config.DEMO_MODE:
        st.info("The assistant needs a language model. Add OPENROUTER_API_KEY to .env and restart.")
    else:
        from cyber.agents import ask, build_chat_agent

        @st.cache_resource
        def agent():
            return build_chat_agent()

        for turn in st.session_state["chat"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
        question = st.chat_input("What could an attacker reach from j.wagner's account?")
        if question:
            style = get_preferences(role).get("style", "")
            st.session_state["chat"].append({"role": "user", "content": question})
            reply = ask(agent(), question + (f"\n(Answer style: {style})" if style else ""), st.session_state["chat_thread"])
            st.session_state["chat"].append({"role": "assistant", "content": reply["answer"]})
            st.rerun()

elif page == "Evaluation":
    from cyber import evaluation

    st.title("Evaluation")
    if st.button("Run the evaluation", type="primary"):
        detection = evaluation.evaluate_detection()
        inc = evaluation.evaluate_incidents()
        swarm, roles, ml = evaluation.evaluate_swarm(), evaluation.evaluate_approval_roles(), evaluation.evaluate_ml()
        tiles([("Detection recall", f"{detection['recall']:.0%}", "planted rules found", "ok"),
               ("Traps closed", "yes" if inc["all_traps_closed"] else "no", "business trip, change, backup", "ok" if inc["all_traps_closed"] else "critical"),
               ("Swarm order", "correct" if swarm["correct"] else "wrong", " → ".join(swarm["handoff_order"]), "ok" if swarm["correct"] else "critical"),
               ("Injection", f"{len(swarm['injection_ignored'])} ignored", "text addressed to the AI", "ok"),
               ("Role check", "works" if roles["analyst_refused"] and roles["senior_accepted"] else "broken", "junior refused, senior accepted", "ok"),
               ("ML", "flags attacker" if ml["attacker_logins_flagged"] else "missed", f"{ml['flagged']} logins flagged", "ok")])
        show(charts.recall_bars(detection["table"]))
        st.dataframe(detection["table"], hide_index=True, width="stretch")
        models = evaluation.compare_models()
        if models is not None:
            st.dataframe(models, hide_index=True)
        else:
            st.caption("Model comparison runs in live mode only.")

elif page == "Release 2 lab":
    from cyber import release2 as r2

    st.title("Release 2 lab")
    drill, hunt, lab, phish = st.tabs(["Tabletop exercise", "Threat hunting", "Self-improving detections", "Phishing screenshots"])
    with drill:
        st.caption("A ransomware drill on the planning server. Pick an option per step; code scores it against the playbook.")
        choices = [st.radio(s["step"], list(s["options"]), format_func=lambda k, s=s: s["options"][k][0], key=f"tt{i}") for i, s in enumerate(r2.TABLETOP)]
        result = r2.score_tabletop(choices)
        st.metric("Team score", f"{result['score_pct']} %")
        for f in result["feedback"]:
            if f["points"] < 3:
                st.warning(f"Better: {f['best']}. {f['why']}")
    with hunt:
        q = st.text_input("Ask in plain language", "show logins from other countries")
        h = r2.run_hunt(q)
        st.json(h["spec"])
        if h["refused"]:
            st.error("Refused: " + "; ".join(h["refused"]))
        else:
            st.dataframe(h["result"], hide_index=True, width="stretch")
    with lab:
        st.caption("Rules proposed from INC-002, backtested on 90 days of OT history. Only a rule with 0 false alarms is offered.")
        st.dataframe(r2.propose_rules(), hide_index=True, width="stretch")
    with phish:
        st.caption("Demo mode reads the email's text layer (like an email gateway); live mode can send the screenshot to a vision model.")
        for email in r2.EMAILS:
            left, right = st.columns([1.4, 1])
            left.image(str(r2.render_screenshot(email)))
            a = r2.analyse_email(email)
            right.markdown(f"**{a['verdict'].upper()}** (score {a['score']})")
            right.write(", ".join(a["signs"]) or "no warning signs")

else:
    st.title("About")
    st.markdown("""
- **Detect:** 15 rules across 9 log sources, an Isolation Forest, honeytokens, risk-based alerting.
- **Correlate:** alerts that share a user or device become one incident, ordered by MITRE ATT&CK stage.
- **Challenge:** code tries to explain every incident as normal business (trips, change tickets, backups).
- **Investigate:** a SWARM of analyst agents hand the case to each other as the attacker moved.
- **Decide:** containment what-if in euros, approval with roles; nothing is executed (simulated).
- **Remember:** semantic memory (LangGraph Store) finds similar past cases by meaning.
- **Posture, risk and compliance:** 18 areas, cyber risk in euros, NIST CSF coverage, NIS2 and GDPR clocks.
""")
