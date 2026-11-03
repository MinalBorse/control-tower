"""
app.py
======
The Werk Nord Control Tower. Run:   uv run streamlit run app.py

Pages (left navigation):
    Overview              health score, andon towers, trend, top warnings, cause map
    Early warnings        every trend rule, with the day it would first have fired
    Cause chains          Sankey, timeline, money effects, every chain with evidence
    Investigate           ask a cross-copilot question (orchestrator graph, parallel copilots)
    Approvals             approve or reject proposed actions
    Finance & controlling DSO, receivables, payment behaviour, EBIT bridge, cost centres
    Stock & pallets       coverage, stock value, excess, pallet balances
    Operations            machines, production, deliveries and sales from the four original copilots
    Ask the supervisor    chat with the supervisor agent (needs an API key)
    Brief                 one-page brief (download)
    Action log            approved actions and audit log
    Evaluation            routing, chains, warnings, health, parallel speed
    About                 how it works, MCP tools of all five copilots
"""

import uuid

import pandas as pd
import streamlit as st

from tower import causal_map, charts, config, memory, ui
from tower.health import AREA_LABELS, AREAS, DIVISION_LABELS, biggest_movers, overall, trend
from tower.llm import COST_TRACKER
from tower.report import KIND_LABEL, build_brief
from tower.specialists import FACTS, LABELS, fin, kpi_snapshot
from tower.warnings import all_warnings

st.set_page_config(page_title="Werk Nord Control Tower", page_icon="🗼", layout="wide")
ui.inject_css()


def show(figure):
    st.plotly_chart(figure, width="stretch", config={"displayModeBar": False})


@st.cache_data
def cached_snapshot() -> dict:
    return kpi_snapshot()


@st.cache_data
def cached_warnings() -> list[dict]:
    return all_warnings()


st.session_state.setdefault("chat_thread", f"chat-{uuid.uuid4().hex[:8]}")
st.session_state.setdefault("chat_history", [])
st.session_state.setdefault("last_run", None)

PAGES = ["Overview", "My view", "Intelligence", "Scenarios", "Meeting mode", "Morning briefing", "Departments", "Company review", "Specialist copilots", "Governance (GRC)", "Processes", "What-if",
         "Action follow-up", "Early warnings", "Cause chains", "Investigate", "Approvals",
         "Finance & controlling", "Stock & pallets", "Operations", "Ask the supervisor", "Brief", "Action log",
         "Shared calendar", "Lessons learned", "Ask by voice", "Evaluation", "About"]
EXAMPLES = ["What did the M-05 breakdown on line 2 cost us?", "Why did we lose part of Fischer's business?",
            "Why was there a near miss in safety on line 3?", "Is the marketing campaign paying off?",
            "Why was Schulz below budget in October?", "Is Ben's sales forecast reliable?",
            "How many pallets does Nordlog owe us?", "Why is our DSO rising?", "How are the machines doing?"]

with st.sidebar:
    st.markdown('<div class="wn-brand">Werk Nord<br>Control Tower</div>'
                '<div class="wn-sub">32 departments, nineteen copilots, one governed view</div>', unsafe_allow_html=True)
    from tower.i18n import t
    st.selectbox("Language / Sprache", ["English", "Deutsch"], key="language")
    # key="nav_page": keeps the selected page when the language (and so the labels) change
    page = st.radio("Navigation", PAGES, label_visibility="collapsed", format_func=t, key="nav_page")
    # REAL sign-in (optional): switches on only when .streamlit/secrets.toml has an [auth] section (see docs/SIGN_IN.md).
    try:
        auth_configured = "auth" in st.secrets
    except Exception:
        auth_configured = False
    if auth_configured:
        if not st.user.is_logged_in:
            st.button("Log in", on_click=st.login)
        else:
            st.caption(f"Signed in: {st.user.get('email', '')}")
            st.button("Log out", on_click=st.logout)
    st.markdown("---")
    if config.DEMO_MODE:
        st.caption("Demo mode: no API key. Everything works with rules and the verified cause map; "
                   "add OPENROUTER_API_KEY to .env for the AI agents.")
    else:
        st.caption(f"Live mode. Models: {config.CHEAP_MODEL} and {config.STRONG_MODEL}.")
    cost = COST_TRACKER.summary()
    st.caption(f"LLM calls {cost['llm_calls']}, cost {cost['cost_usd']:.4f} USD")

health = overall(4)
warnings = cached_warnings()

# ===========================================================================
if page == "Overview":
    change = health["score"] - overall(1)["score"]
    ui.hero(health["score"], health["light"], change, health["divisions"], DIVISION_LABELS)
    ui.department_grid(health["divisions"], health["areas"], config.DIVISIONS, DIVISION_LABELS, AREA_LABELS)
    falls = [m for m in biggest_movers() if m["change"] < 0][:3]
    st.markdown("**Biggest falls since week 1:** " + "; ".join(
        f"{AREA_LABELS[m['area']]} {m['from']:.0f} → {m['to']:.0f}" for m in falls))
    left, right = st.columns([1.15, 1])
    with left:
        show(charts.health_trend())
        show(charts.division_bars())
    with right:
        show(charts.health_heatmap())
    st.subheader("Most urgent early warnings")
    ui.warning_rows([w for w in warnings if w["severity"] == "high"][:5])
    show(charts.cause_sankey())

# ===========================================================================
elif page == "Departments":
    from tower.specialists import DEPARTMENTS, ent

    ui.page_header("Departments", "Every department of the company, from the six copilots.")
    dept = st.selectbox("Department", AREAS, format_func=lambda a: AREA_LABELS[a])
    area = health["areas"][dept]
    division = next(d for d, members in config.DIVISIONS.items() if dept in members)
    own = [w for w in warnings if w["area"] == dept]
    ui.tiles([("Score, week 4", f"{area['score']:.0f}", area["detail"], area["light"]),
              ("Division", DIVISION_LABELS[division], f"division score {health['divisions'][division]['score']:.0f}", None),
              ("Early warnings", len(own), "trend rules in code", "red" if any(w["severity"] == "high" for w in own) else None)])
    if dept in DEPARTMENTS:
        left, right = st.columns([1.2, 1])
        with left:
            show(charts.department_kpis(dept))
        with right:
            st.markdown("**What happened**")
            for note in ent.notes(dept):
                st.write("-", note)
            st.markdown("**Playbook**")
            for step in DEPARTMENTS[dept]["playbook"]:
                st.write("-", step)
        st.dataframe(pd.DataFrame(ent.kpi_table(dept, 4)).drop(columns=["kpi"]), hide_index=True, width="stretch")
    else:
        st.write(f"{AREA_LABELS[dept]} comes from the {LABELS[{'machines': 'maintenance', 'production': 'plan_adherence', 'deliveries': 'otif', 'sales': 'sales'}.get(dept, 'finance_logistics')]}. "
                 "See the Operations, Finance & controlling and Stock & pallets pages for its charts.")
        show(charts.area_bars())
    if own:
        st.markdown("**Early warnings**")
        ui.warning_rows(own)

# ===========================================================================
elif page == "Company review":
    from tower.hierarchy import resume_review, run_review

    ui.page_header("Company review", "A hierarchical team of agents: the CEO asks 4 division leads, each lead asks its "
                   "departments in parallel, and the CEO ranks the priorities. Health & Safety always comes first.")
    if st.button("Run the company review", type="primary"):
        with st.spinner("16 departments reporting to 4 division leads..."):
            st.session_state["review"] = run_review(4)
    review = st.session_state.get("review")
    if review:
        show(charts.org_chart(review))
        st.markdown("**CEO summary**")
        ui.answer_box({"headline": "Priorities for this week", "answer": review["summary"]})
        st.dataframe(pd.DataFrame(review["priorities"])[["label", "score", "why", "action", "owner"]].rename(
            columns={"label": "Department", "score": "Score", "why": "Why", "action": "Action", "owner": "Owner"}),
            hide_index=True, width="stretch")
        ok, no = st.columns(2)
        if ok.button("Approve priorities", type="primary"):
            resume_review(review["thread_id"], "approve")
            st.session_state["review"] = None
            st.success("Approved: the priority actions are in the action log.")
        if no.button("Reject priorities"):
            resume_review(review["thread_id"], "reject")
            st.session_state["review"] = None
        st.markdown("**Division reports**")
        columns = st.columns(len(review["divisions"]))
        for column, r in zip(columns, review["divisions"]):
            with column:
                st.markdown(f"**{r['label']}: {r['score']:.0f}**")
                st.caption(r["summary"])
        with st.expander("Step-by-step log"):
            for line in review["audit_log"]:
                st.write("•", line)

# ===========================================================================
elif page == "Specialist copilots":
    from tower.grc import copilot_status

    ui.page_header("Specialist copilots", "Control Tower 4.4: nineteen copilots. Here are the thirteen newer ones; the six originals are on the Overview.")
    show(charts.copilot_scores())
    st.dataframe(copilot_status(), hide_index=True, width="stretch")
    st.caption("Each copilot is a full project in specialists/, with its own data, agents, tests and read-only MCP server.")

# ===========================================================================
elif page == "Governance (GRC)":
    from tower.grc import audit_findings, control_effectiveness, control_tests, risk_register

    ui.page_header("Governance, risk and compliance", "The risk register fills itself from the ten copilots; controls are tested against their evidence.")
    register = risk_register()
    ui.tiles([("Risks above appetite", int((register["appetite"] == "above appetite").sum()), f"of {len(register)} risks", "red"),
              ("Money at risk", f"{register['impact_eur'].sum():,.0f} €", "sum of all risks", "amber"),
              ("Control effectiveness", f"{control_effectiveness():.0f} %", "controls passing their test", "red" if control_effectiveness() < 65 else "amber"),
              ("Audit findings", len(audit_findings()), "failed controls with an owner", "red")])
    left, right = st.columns([1.1, 1])
    with left:
        show(charts.risk_heatmap())
    with right:
        show(charts.risk_by_source())
        show(charts.control_results())
    st.markdown("**Risk register**")
    st.dataframe(register, hide_index=True, width="stretch")
    st.markdown("**Control tests**")
    st.dataframe(control_tests(), hide_index=True, width="stretch")
    st.markdown("**Audit findings**")
    st.dataframe(audit_findings(), hide_index=True, width="stretch")

# ===========================================================================
elif page == "My view":
    from tower import intelligence as it

    ui.page_header("My view", "The departments and warnings that matter most for one role.")
    who = st.selectbox("Show the view for", list(it.ROLE_VIEWS))
    view = it.role_view(who)
    ui.tiles([(d["department"], f"{d['score']:.0f}", d["detail"][:60], d["light"]) for d in view["departments"]])
    explain_area = st.selectbox("Explain a score", it.ROLE_VIEWS[who], format_func=lambda a: AREA_LABELS.get(a, a))
    st.json(it.explain(explain_area))
    st.markdown(f"**Warnings for this role ({len(view['warnings'])})**")
    st.dataframe(pd.DataFrame(view["warnings"]), hide_index=True, width="stretch")

# ===========================================================================
elif page == "Intelligence":
    from tower import intelligence as it

    ui.page_header("Intelligence", "New links to confirm, root causes worth fixing first, the health forecast and unusual patterns.")
    st.subheader("Proposed new cause links")
    st.caption("Same specific partner, cause before effect, a plausible direction, and NOT already explained by a chain. A person confirms or rejects.")
    st.dataframe(it.discover_links(), hide_index=True, width="stretch")
    st.subheader("Root causes ranked by the money a fix would have avoided")
    st.dataframe(it.rank_root_causes(), hide_index=True, width="stretch")
    st.subheader("Health forecast (4 weeks, damped trend)")
    cf = it.company_forecast()
    st.metric("Company health in 4 weeks if nothing changes", cf["forecast"], round(cf["forecast"] - cf["now"], 1))
    st.dataframe(it.forecast(), hide_index=True, width="stretch")
    st.subheader("Unusual pattern across divisions")
    for a in it.anomalies():
        st.warning(f"Week {a['week']}: {len(a['departments'])} departments in {len(a['divisions'])} divisions dropped 15+ points together: "
                   + ", ".join(f"{k} (-{v})" for k, v in a["departments"].items()))

# ===========================================================================
elif page == "Scenarios":
    from tower import intelligence as it

    ui.page_header("Scenarios", "What happens if...? Computed by the copilots' own code.")
    weeks = st.slider("Typhoon closes Kaohsiung for (weeks)", 1, 6, 1)
    st.json(it.scenario_typhoon(weeks))
    extra = st.slider("Hartmann orders more (%)", 0, 50, 20, step=5)
    st.json(it.scenario_hartmann(extra))
    st.json(it.scenario_becker_never_pays())

# ===========================================================================
elif page == "Meeting mode":
    from tower import intelligence as it

    ui.page_header("Meeting mode", "The weekly management review as slides, and the briefing as a notification.")
    if st.button("Create the weekly review slides", type="primary"):
        path = it.meeting_deck()
        st.download_button("Download weekly_review.pptx", path.read_bytes(), file_name="weekly_review.pptx")
    channel = st.radio("Send the morning briefing to", ["teams", "email"], horizontal=True)
    if st.button("Send the briefing"):
        result = it.notify(channel)
        (st.info if result["dry_run"] else st.success)("Dry run: nothing was sent (set TEAMS_WEBHOOK_URL or SMTP settings in .env)." if result["dry_run"] else "Sent.")
        st.json(result)

# ===========================================================================
elif page == "Morning briefing":
    from tower.platform import briefing, briefing_markdown

    ui.page_header("Morning briefing", "Only what is new since the last briefing.")
    if st.button("Make today's briefing", type="primary"):
        st.markdown(briefing_markdown(briefing(save=True)))

# ===========================================================================
elif page == "Processes":
    from procs import analytics as procs

    ui.page_header("Processes", "Procure-to-pay, S&OP, scheduling, service desk and people analytics (the Process Suite).")
    m, desk, sch = procs.three_way_match(), procs.service_desk(), procs.schedule()
    ui.tiles([("Invoices blocked", int((m["status"] != "ok to pay").sum()), f"{m['at_risk_eur'].sum():,.0f} € at risk", "red"),
              ("Changeovers", f"{sch['entered']['changeovers']} → {sch['optimised']['changeovers']}", "L3 next week", "green"),
              ("Tickets by the agent", f"{desk['auto_rate_pct']} %", f"{desk['cost_now_eur']:,.0f} → {desk['cost_with_agent_eur']:,.0f} €", "green"),
              ("Overloaded months", int(procs.sop_plan()["overload"].sum()), "above 95 % of capacity", "amber")])
    left, right = st.columns(2)
    with left:
        show(charts.p2p_status())
        show(charts.changeover_bars())
        show(charts.attrition_bars())
    with right:
        show(charts.sop_heatmap())
        show(charts.service_routes())
    st.dataframe(m[m["status"] != "ok to pay"][["invoice", "supplier", "po", "status", "at_risk_eur", "format"]], hide_index=True, width="stretch")

# ===========================================================================
elif page == "What-if":
    from tower.platform import WHAT_IF_EXAMPLES, what_if

    ui.page_header("What if...?", "Remove one event from a verified chain and see what would not have happened.")
    results = [dict(what_if(c, e), label=f"if {label}") for c, e, label in WHAT_IF_EXAMPLES]
    show(charts.what_if_bars(results))
    for r in results:
        with st.expander(f"{r['label'].capitalize()}: {r['money_avoided_eur']:+,.0f} €"):
            st.write("Avoided:", "; ".join(r["avoided"]))
            st.write("Still happens:", "; ".join(r["still_happens"]) or "nothing")
            for note in r["notes"]:
                st.caption(note)

# ===========================================================================
elif page == "Action follow-up":
    from tower.platform import follow_up

    ui.page_header("Action follow-up", "Did the approved actions fix their KPI? Real before/after data where it exists, simulated November readings otherwise.")
    show(charts.follow_up_bars())
    st.dataframe(follow_up(), hide_index=True, width="stretch")

# ===========================================================================
elif page == "Early warnings":
    ui.page_header("Early warnings", "Trend rules that fire before a problem reaches the KPIs. "
                   "'First signal' shows when each rule would first have fired.")
    counts = {s: sum(1 for w in warnings if w["severity"] == s) for s in ("high", "medium", "low")}
    ui.tiles([("High", counts["high"], "act now", "red"), ("Medium", counts["medium"], "watch closely", "amber"),
              ("Low", counts["low"], "habits to fix", None), ("Rules", 10, "all written in code", None)])
    show(charts.warnings_by_area(warnings))
    division = st.selectbox("Division", ["All"] + list(DIVISION_LABELS), format_func=lambda d: DIVISION_LABELS.get(d, "All divisions"))
    shown = warnings if division == "All" else [w for w in warnings if w["area"] in config.DIVISIONS[division]]
    for severity in ("high", "medium", "low"):
        group = [w for w in shown if w["severity"] == severity]
        if group:
            st.markdown(f"**{severity.capitalize()}**")
            ui.warning_rows(group)

# ===========================================================================
elif page == "Cause chains":
    ui.page_header("Cause chains", "Every link is checked against the copilots' own data before it is shown.")
    reports = [causal_map.chain_report(c) for c in causal_map.CHAINS]
    for r in reports:
        ui.chain_card(r, KIND_LABEL)
    show(charts.cause_sankey())
    left, right = st.columns(2)
    with left:
        show(charts.event_timeline())
    with right:
        show(charts.chain_money())
    for r in reports:
        with st.expander(f"Evidence: {r['title']}"):
            st.dataframe(pd.DataFrame([{"Step": n, "Event": e["title"], "Copilot": LABELS[e["specialist"]],
                                        "Verified": "yes" if e["verified"] else "no", "Evidence": e["evidence"]}
                                       for n, e in enumerate(r["events"], start=1)]), hide_index=True, width="stretch")
            for link in r["links"]:
                st.write(f"{link['cause']} → {link['effect']}: {link['how']}")

# ===========================================================================
elif page == "Investigate":
    from tower.workflow import run

    ui.page_header("Investigate", "The orchestrator routes your question, asks the copilots in parallel, "
                   "links the causes and proposes actions.")
    example = st.selectbox("Start from an example", ["Write your own question"] + EXAMPLES)
    question = st.text_input("Question", value="" if example.startswith("Write") else example)
    if st.button("Investigate", type="primary"):
        if not question.strip():
            st.error("Type a question first.")
        else:
            with st.spinner("Routing, asking the copilots in parallel, linking causes..."):
                st.session_state["last_run"] = run(question)
    result = st.session_state["last_run"]
    if result:
        ui.answer_box(result["answer"] or {})
        st.caption(f"Status: {result['status']}. Copilots asked: "
                   f"{', '.join(LABELS[s] for s in result['specialists']) or 'none'}.")
        left, right = st.columns([1, 1])
        with left:
            st.markdown("**Step by step**")
            for line in result["audit_log"]:
                st.write("•", line)
        with right:
            st.markdown("**What each copilot said**")
            for finding in result["findings"]:
                with st.expander(finding["label"]):
                    for fact in finding["facts"]:
                        st.write("-", fact)
                    if finding["agent_answer"]:
                        st.info(finding["agent_answer"])
        if result["status"] == "waiting_approval":
            st.info("Proposed actions are waiting on the Approvals page.")

# ===========================================================================
elif page == "Approvals":
    from tower.workflow import resume

    ui.page_header("Approvals", "Nothing is logged without your decision.")
    run_ = st.session_state["last_run"]
    if not run_ or run_["status"] != "waiting_approval":
        st.write("Nothing is waiting. Investigate a question that leads to a verified cause chain first.")
    else:
        ui.answer_box(run_["answer"])
        st.dataframe(pd.DataFrame(run_["answer"]["actions"]).rename(columns={"action": "Action", "owner": "Owner", "project": "Area"}),
                     hide_index=True, width="stretch")
        note = st.text_input("Note (optional)")
        ok, no = st.columns(2)
        if ok.button("Approve actions", type="primary"):
            resume(run_["thread_id"], "approve", note)
            st.session_state["last_run"] = {**run_, "status": "approved"}
            st.rerun()
        if no.button("Reject"):
            resume(run_["thread_id"], "reject", note)
            st.session_state["last_run"] = {**run_, "status": "rejected"}
            st.rerun()

# ===========================================================================
elif page == "Finance & controlling":
    s, p = cached_snapshot(), fin.pnl()
    ui.page_header("Finance & controlling", "October 2026. From the Finance & Logistics copilot.")
    ui.tiles([("EBIT October", f"{p['ebit_actual']:,.0f} €", f"budget {p['ebit_budget']:,.0f} € ({p['ebit_vs_budget_pct']:+.1f} %)", "red"),
              ("EBIT margin", f"{p['ebit_margin_actual_pct']} %", f"budget {p['ebit_margin_budget_pct']} %", "red"),
              ("DSO", f"{s['finance']['dso_days']} days", f"target {fin.config.DSO_TARGET_DAYS} days, rising", "amber"),
              ("Overdue", f"{s['finance']['overdue_eur']:,.0f} €", f"{s['finance']['overdue_pct']} % of open receivables", "red")])
    left, right = st.columns(2)
    with left:
        show(charts.ebit_bridge())
    with right:
        show(charts.cost_center_bars())
    left, right = st.columns(2)
    with left:
        show(charts.dso_trend())
    with right:
        show(charts.receivables_by_customer())
    show(charts.payment_heatmap())
    st.markdown("**Cost centres**")
    st.dataframe(fin.cost_centers(), hide_index=True, width="stretch")

# ===========================================================================
elif page == "Stock & pallets":
    s = cached_snapshot()
    ui.page_header("Stock & pallets", "Coverage of 12 items and exchange pallets with the carriers.")
    stock4 = fin.stock_status(4)
    ui.tiles([("Items without a problem", f"{s['stock']['ok']} of {s['stock']['items']}", "week 4", "amber"),
              ("Stock value", f"{s['stock']['value_eur']:,.0f} €", "week 4", None),
              ("Excess stock", f"{s['stock']['excess_value_eur']:,.0f} €", "more than 8 weeks of demand", "red"),
              ("Open pallets", s["pallets"]["open_total"], f"{s['pallets']['over_limit']} carrier over the limit", "amber")])
    left, right = st.columns([1.1, 1])
    with left:
        show(charts.stock_heatmap())
    with right:
        show(charts.stock_value())
        show(charts.pallet_trend())
    st.markdown("**Stock, week 4**")
    st.dataframe(stock4, hide_index=True, width="stretch")
    st.markdown("**Pallet accounts, week 4**")
    st.dataframe(fin.pallet_accounts(4), hide_index=True, width="stretch")

# ===========================================================================
elif page == "Operations":
    s = cached_snapshot()
    ui.page_header("Operations", "Machines, production, deliveries and sales from the first four copilots.")
    ui.tiles([("Machines", f"{s['maintenance']['critical']} critical", f"of {s['maintenance']['machines']} machines", "red"),
              ("Plan adherence", f"{s['plan_adherence']['line_weeks_on_target']} / {s['plan_adherence']['line_weeks_total']}",
               "line-weeks on target", "amber"),
              ("Customer OTIF", f"{s['otif']['customer_otif_pct']} %", "target 95 %", "amber"),
              ("Supplier OTIF", f"{s['otif']['supplier_otif_pct']} %", f"penalties {s['otif']['penalties_eur']:,.2f} €", "red"),
              ("Sales October", f"{s['sales']['var_pct']:+.1f} %", f"vs budget; YTD {s['sales']['ytd_var_pct']:+.1f} %", "amber")])
    show(charts.area_bars())
    for name in ["maintenance", "plan_adherence", "otif", "sales"]:
        with st.expander(LABELS[name]):
            for fact in FACTS[name]([]):
                st.write("-", fact)

# ===========================================================================
elif page == "Ask the supervisor":
    ui.page_header("Ask the supervisor", "The supervisor has no data itself: its tools are the five copilots, "
                   "the verified cause map and the health score.")
    if config.DEMO_MODE:
        st.info("The supervisor needs a language model. Add OPENROUTER_API_KEY to .env and restart. "
                "The Investigate page works without a key.")
    else:
        from tower.agents import ask, build_supervisor

        @st.cache_resource
        def get_supervisor():
            return build_supervisor()

        for turn in st.session_state["chat_history"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
                if turn.get("tool_steps"):
                    with st.expander("Who was asked"):
                        st.json(turn["tool_steps"])
        prompt = st.chat_input("What did the M-05 breakdown cost us?")
        if prompt:
            st.session_state["chat_history"].append({"role": "user", "content": prompt})
            try:
                reply = ask(get_supervisor(), prompt, st.session_state["chat_thread"])
                st.session_state["chat_history"].append({"role": "assistant", "content": reply["answer"], "tool_steps": reply["tool_steps"]})
            except Exception as error:  # noqa: BLE001
                st.session_state["chat_history"].append({"role": "assistant", "content": f"Something went wrong: {error}"})
            st.rerun()

# ===========================================================================
elif page == "Brief":
    ui.page_header("Brief", "One page for the management meeting. Built by code, no AI.")
    brief = build_brief()
    st.download_button("Download the brief", brief, file_name="werk_nord_brief_october.md")
    st.markdown(brief)

# ===========================================================================
elif page == "Action log":
    ui.page_header("Action log", "Actions approved on the Approvals page, and the audit trail.")
    actions = memory.get_outbox()
    if actions:
        st.dataframe(pd.DataFrame([{"Action": a["subject"], "Owner": a["partner"], "Area": LABELS.get(a["direction"], a["direction"]),
                                    "From question": a["body"].replace("From: ", ""), "Approved": a["created_at"]} for a in actions]),
                     hide_index=True, width="stretch")
    else:
        st.write("No approved actions yet.")
    log = memory.get_audit_log(30)
    if log:
        st.markdown("**Audit log**")
        st.dataframe(pd.DataFrame(log), hide_index=True, width="stretch")

# ===========================================================================
elif page == "Shared calendar":
    from tower.calendar_map import WEEKS, shared_calendar

    ui.page_header("Shared calendar", "Every copilot's story on the tower's October 2026 calendar.")
    st.dataframe(pd.DataFrame([{"week": w, "from": a, "to": b} for w, (a, b) in WEEKS.items()]), hide_index=True, width="stretch")
    st.dataframe(shared_calendar(), hide_index=True, width="stretch")
    st.caption("The copilots keep their own data dates; the tower maps them onto weeks 1-4, and says when a story lies before October or ahead.")

# ===========================================================================
elif page == "Lessons learned":
    from tower import lessons

    ui.page_header("Lessons learned", "Kept across restarts in a persistent store (storage/lessons.db).")
    if st.button("Save the approved actions as lessons"):
        added = 0
        known = {l["text"] for l in lessons.all_lessons()}
        for item in memory.get_outbox():
            text = str(item.get("action") or item.get("text") or item)
            if text not in known:
                lessons.remember(text, "action log"); added += 1
        st.success(f"{added} new lessons saved.")
    new = st.text_input("Add a lesson")
    if st.button("Save lesson") and new.strip():
        lessons.remember(new.strip(), "added by hand")
        st.success("Lesson saved.")
    q = st.text_input("Find lessons about", "spare bearing")
    st.dataframe(pd.DataFrame(lessons.search(q) or lessons.all_lessons()[:20]), hide_index=True, width="stretch")

# ===========================================================================
elif page == "Ask by voice":
    from tower import voice

    ui.page_header("Ask by voice", "Record a question; it is turned into text and goes through the same checks as a typed question.")
    which = voice.backend()
    if which is None:
        st.info("Speech-to-text needs a speech model: install faster-whisper (uv add faster-whisper) for local transcription, "
                "or add OPENAI_API_KEY to .env. See docs/VOICE.md.")
    else:
        st.caption(f"Speech model: {which}")
    audio = st.audio_input("Record your question")
    if audio is not None and which is not None:
        text = voice.transcribe(audio.getvalue())
        st.write("You asked:", text)
        if text:
            from tower.workflow import run
            result = run(text)
            st.json({k: result.get(k) for k in ("status", "chains") if k in result})
            st.markdown(str(result.get("answer", {}).get("summary", "")) if isinstance(result.get("answer"), dict) else str(result.get("answer", "")))

# ===========================================================================
elif page == "Evaluation":
    from tower import evaluation

    ui.page_header("Evaluation", "Every test has a known answer from the planted stories.")
    if st.button("Run the evaluations", type="primary"):
        with st.spinner("Running 15 questions and all checks..."):
            questions = evaluation.evaluate_questions()
            cause_map, warn, hlth = evaluation.evaluate_cause_map(), evaluation.evaluate_warnings(), evaluation.evaluate_health()
            hierarchy, speed = evaluation.evaluate_hierarchy(), evaluation.compare_parallel_vs_sequential()
        m = questions["metrics"]
        ui.tiles([("Routing", f"{m['routing_accuracy']:.0%}", "right copilots asked", "green" if m["routing_accuracy"] == 1 else "amber"),
                  ("Chains", f"{m['chain_accuracy']:.0%}", "right story found", "green" if m["chain_accuracy"] == 1 else "amber"),
                  ("Events verified", f"{cause_map['verified']} / {cause_map['events']}", "by the copilots' own code", "green"),
                  ("Warnings", f"{warn['recall']:.0%} recall", f"{warn['precision']:.0%} precision", "green"),
                  ("Parallel", f"{speed['speedup']}x faster", f"{speed['specialists']} copilots, simulated latency", "green")])
        show(charts.routing_matrix(questions["table"]))
        st.dataframe(questions["table"], hide_index=True, width="stretch")
        st.json({"health": hlth, "warnings": warn, "company_review": hierarchy, "parallel_vs_sequential": speed})
    if not config.DEMO_MODE and st.button("Run the supervisor evaluation (costs a few cents)"):
        result = evaluation.evaluate_supervisor()
        st.json(result["metrics"])
        st.dataframe(result["table"], hide_index=True, width="stretch")

# ===========================================================================
elif page == "About":
    ui.page_header("About", "How the Control Tower works.")
    st.markdown(
        "- **Six copilots** in `specialists/` keep their own data, agents, tests and MCP servers.\n"
        "- **16 departments in 4 divisions:** each scored 0 to 100 by code, rolled up into one health score.\n"
        "- **Early warnings:** ten trend rules, each showing when it would first have fired.\n"
        "- **Company review:** a hierarchical team of agents (CEO, division leads, departments).\n"
        "- **Cause map:** links between copilots, each event verified against the copilots' own data.\n"
        "- **Orchestrator graph** (Investigate) and **supervisor agent** (Ask): two multi-agent patterns.\n"
        "- **Human approval** before any action is logged.")
    if st.button("List the MCP tools of all six copilots"):
        from tower.mcp_client import list_specialist_tools
        with st.spinner("Starting six MCP servers..."):
            try:
                st.json(list_specialist_tools())
            except Exception as error:  # noqa: BLE001
                st.error(f"Could not start the MCP servers: {error}")
