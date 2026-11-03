"""
app.py
======
The Werk Nord Supply Chain Risk and Sustainability Tower. Run:   uv run streamlit run app.py

16 pages in the left navigation. Sign-in is SIMULATED: pick a role in the sidebar (buyer, head of
purchasing, CFO); it decides which mitigation actions you may approve (by their cost).
Every number comes from code (scrt/*.py); every chart from scrt/charts.py.
"""

import uuid

import pandas as pd
import streamlit as st

from scrt import charts, config, esg, network, optimizer, risk_scores, verification
from scrt.cases import cases
from scrt.data_generator import load
from scrt.llm import COST_TRACKER

st.set_page_config(page_title="Werk Nord Supply Chain Tower", page_icon="🌍", layout="wide")

# A calm "atlas" look: navy ink, pale paper, one teal accent; red/amber/green only for risk.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Source+Sans+3:wght@400;600;700&family=Source+Code+Pro:wght@500&display=swap');
html, body, [class*="css"], .stMarkdown, button, input { font-family: 'Source Sans 3', 'Segoe UI', Arial, sans-serif !important; }
.stApp { background: #F5F7F9; }
section[data-testid="stSidebar"] { background: #13233A; }
section[data-testid="stSidebar"] * { color: #E6ECF1 !important; }
h1, h2, h3 { color: #13233A !important; font-weight: 700 !important; }
.at-hero { background: #13233A; color: #FFFFFF; border-radius: 8px; padding: 22px 26px; margin-bottom: 14px; }
.at-hero .k { color: #9FB2C4; font-size: 0.95rem; }
.at-hero .v { font-family: 'Source Code Pro', monospace; font-size: 3rem; line-height: 1.05; }
.at-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; margin: 4px 0 16px; }
.at-tile { background: #FFFFFF; border: 1px solid #DCE2E8; border-top: 3px solid #8EA3B5; border-radius: 4px; padding: 12px 14px; }
.at-tile .t { color: #55657A; font-size: 0.85rem; }
.at-tile .v { font-family: 'Source Code Pro', monospace; font-size: 1.6rem; color: #13233A; }
.at-tile .n { color: #55657A; font-size: 0.8rem; }
</style>
""", unsafe_allow_html=True)


def show(fig):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def tiles(items):
    colour = {"red": charts.RISK["red"], "amber": charts.RISK["amber"], "green": charts.RISK["green"]}
    html = "".join(f'<div class="at-tile" style="border-top-color:{colour.get(c, "#8EA3B5")}"><div class="t">{t}</div>'
                   f'<div class="v">{v}</div><div class="n">{n}</div></div>' for t, v, n, c in items)
    st.markdown(f'<div class="at-tiles">{html}</div>', unsafe_allow_html=True)


st.session_state.setdefault("runs", {})
st.session_state.setdefault("chat", [])
st.session_state.setdefault("thread", f"chat-{uuid.uuid4().hex[:8]}")

PAGES = ["Overview", "Release 2 lab", "World map", "Network", "Resilience", "News & verification", "Hazards & ports", "Financial health",
         "ESG & emissions", "LkSG due diligence", "Mitigation optimizer", "Risk cases", "Evidence report", "Ask the tower",
         "Live data", "Evaluation", "About"]

with st.sidebar:
    st.markdown("### 🌍 Werk Nord\n**Supply Chain Risk & Sustainability Tower**")
    page = st.radio("Navigation", PAGES, label_visibility="collapsed")
    st.markdown("---")
    role = st.selectbox("Signed in as (simulated)", list(config.ROLE_RANK))
    st.caption("Demo mode: planted data, rules and code." if config.DEMO_MODE else f"Live mode: {config.CHEAP_MODEL}")
    st.caption(f"LLM calls {COST_TRACKER.summary()['llm_calls']}, cost {COST_TRACKER.summary()['cost_usd']:.4f} USD")

scores = risk_scores.supplier_scores()
resilience = network.resilience_table()

# ===========================================================================
if page == "Overview":
    health = risk_scores.network_health()
    st.markdown(f'<div class="at-hero"><div class="k">Supply network health, {config.TODAY}</div><div class="v">{health:.0f} / 100</div>'
                f'<div class="k">30 suppliers in 3 tiers, {int((scores["light"] == "red").sum())} need action now</div></div>', unsafe_allow_html=True)
    news = verification.verified_news()
    tiles([("Red suppliers", int((scores["light"] == "red").sum()), "act now", "red"),
           ("Verified events", int((news["status"] == "verified").sum()), f"{len(news)} news checked", "amber"),
           ("Production gaps", int((resilience["gap_days"] > 0).sum()), "suppliers whose recovery outlasts our stock", "red"),
           ("Revenue at risk", f"{resilience['revenue_at_risk_eur'].max():,} €", "worst single supplier", "red"),
           ("Scope 3 (t CO2)", f"{esg.scope3()['tco2_if_mwh'].sum():,.0f}", "incl. a figure to be confirmed", "amber")])
    show(charts.supplier_map())
    left, right = st.columns(2)
    with left:
        show(charts.top_risks())
        show(charts.risk_by_tier())
    with right:
        show(charts.risk_dimensions())
        show(charts.health_gauge(health))

elif page == "World map":
    st.title("World map")
    show(charts.supplier_map())
    st.dataframe(scores[["name", "tier", "country", "overall", "light", "main_driver", "revenue_at_risk_eur"]], hide_index=True, width="stretch")

elif page == "Network":
    st.title("Multi-tier network")
    names = load("suppliers").set_index("supplier_id")["name"]
    pick = st.selectbox("Highlight the chain from", list(names.index), format_func=lambda s: f"{names[s]} ({s})", index=list(names.index).index("S21"))
    show(charts.network_graph(pick))
    st.write("Chain:", " → ".join(network.path_to_products(pick)))
    show(charts.supply_sankey())
    left, right = st.columns(2)
    with left:
        show(charts.concentration_bars())
    with right:
        show(charts.bom_heatmap())

elif page == "Resilience":
    st.title("Resilience: time to survive vs time to recover")
    st.caption("If a supplier stopped today: how long our stock lasts (survive) vs how long it needs to deliver again (recover).")
    show(charts.tts_ttr())
    show(charts.gap_revenue())
    left, right = st.columns(2)
    with left:
        show(charts.disruption_histogram())
    with right:
        show(charts.disruption_exceedance())
    st.dataframe(resilience, hide_index=True, width="stretch")

elif page == "News & verification":
    st.title("News and verification")
    st.caption("A news item only counts if it is fresh, about OUR supplier (name AND country), and confirmed by a second independent source.")
    left, right = st.columns(2)
    with left:
        show(charts.verification_funnel())
    with right:
        show(charts.news_timeline())
    st.dataframe(verification.verified_news(), hide_index=True, width="stretch")

elif page == "Hazards & ports":
    st.title("Hazards and ports")
    show(charts.hazard_distances())
    show(charts.port_delays())
    st.dataframe(verification.hazard_exposure(), hide_index=True, width="stretch")

elif page == "Financial health":
    st.title("Financial health of suppliers")
    show(charts.credit_heatmap())
    left, right = st.columns(2)
    with left:
        show(charts.days_late())
    with right:
        show(charts.commodity_lines())

elif page == "ESG & emissions":
    st.title("ESG and Scope 3 emissions")
    table = esg.scope3()
    tiles([("Scope 3 reported", f"{table['tco2_reported'].sum():,.0f} t", "as delivered by suppliers", None),
           ("Scope 3 if units fixed", f"{table['tco2_if_mwh'].sum():,.0f} t", "PolyChem to be confirmed", "amber"),
           ("Folien KG", f"+{esg.energy_switch_effect()['increase_pct']} %", "after switching to coal", "red")])
    show(charts.scope3_treemap())
    left, right = st.columns(2)
    with left:
        show(charts.emissions_switch())
        show(charts.energy_mix())
    with right:
        show(charts.abatement_curve())
    st.dataframe(table[["name", "energy_reported", "unit_reported", "energy_source", "tco2_reported", "tco2_if_mwh", "audit_note"]],
                 hide_index=True, width="stretch")

elif page == "LkSG due diligence":
    st.title("LkSG due diligence (German Supply Chain Act)")
    st.caption("A risk analysis per supplier; indirect suppliers are included when there are concrete indications. Check the law's current status.")
    show(charts.lksg_bars())
    show(charts.lksg_country_heatmap())
    st.dataframe(esg.lksg_assessment(), hide_index=True, width="stretch")

elif page == "Mitigation optimizer":
    st.title("Mitigation optimizer")
    st.caption("An exact MILP solver picks the best set of actions within the budget; sanctions and LkSG actions are mandatory.")
    budget = st.slider("Budget (EUR)", 20_000, 400_000, 150_000, step=10_000)
    result, simple = optimizer.optimise(budget), optimizer.greedy(budget)
    tiles([("Risk removed", f"{result['risk_removed']:,} €", f"for {result['total_cost']:,} € spent", "green"),
           ("Rule of thumb", f"{simple['risk_removed']:,} €", "best ratio first", None),
           ("Optimizer advantage", f"{result['risk_removed'] - simple['risk_removed']:,} €", "same budget", "green")])
    show(charts.optimizer_frontier())
    show(charts.chosen_actions(budget))
    st.dataframe(result["chosen"], hide_index=True, width="stretch")

elif page == "Risk cases":
    from scrt.workflow import decide, investigate

    st.title("Risk cases")
    st.caption("Every news item and data check becomes a case. A swarm of analysts investigates; the challenger closes the ones that are not real.")
    all_cases = cases()
    labels = {c["case_id"]: f"{c['case_id']}  [{c['verification']}]  {c['title']}" for c in all_cases}
    chosen = st.selectbox("Case", list(labels), format_func=labels.get)
    if st.button("Investigate", type="primary"):
        with st.spinner("Analysts are handing the case to each other..."):
            st.session_state["runs"][chosen] = investigate(chosen)
    run = st.session_state["runs"].get(chosen)
    if run:
        show(charts.handoff_flow(run.get("handoffs", [])))
        for f in run.get("findings", []):
            st.markdown(f"**{f['analyst']} analyst:** {f['summary']}")
        verdict = run.get("verdict", {})
        (st.info if verdict.get("real") else st.success)(f"Challenger: {'real' if verdict.get('real') else 'not real'} ({verdict.get('reason', '')})")
        if run.get("options"):
            show(charts.options_chart(run["impact"], run["options"]))
        if run.get("waiting"):
            option = st.selectbox("Action", [o["action"] for o in run["options"]])
            needed = next(o["approver"] for o in run["options"] if o["action"] == option)
            st.caption(f"This action needs: **{needed}**. You are signed in as **{role}**.")
            ok, no = st.columns(2)
            if ok.button("Approve", type="primary"):
                st.session_state["runs"][chosen] = decide(run["thread_id"], "approve", role, option)
                st.rerun()
            if no.button("Reject"):
                st.session_state["runs"][chosen] = decide(run["thread_id"], "reject", role, option)
                st.rerun()
        else:
            st.success(f"Status: {run['status']}")
        with st.expander("Step-by-step log"):
            for line in run.get("audit_log", []):
                st.write("•", line)

elif page == "Evidence report":
    from scrt.report import audit, draft_report

    st.title("Evidence-linked report")
    st.caption("Every sentence cites the data row it comes from; the auditor re-computes the row and checks every number.")
    results = audit(draft_report())
    tiles([("Sentences", len(results), "in the draft report", None), ("Passed the audit", sum(r["ok"] for r in results), "numbers match their source", "green")])
    for r in results:
        st.markdown(f"{'✅' if r['ok'] else '❌'} {r['text']}  \n<span style='color:#55657A'>source: <code>{r['citation']}</code> {r['problem']}</span>",
                    unsafe_allow_html=True)
    st.subheader("Try to sneak in a wrong number")
    tampered = st.text_area("Edit the first sentence and press Audit", value=results[0]["text"])
    if st.button("Audit"):
        check = audit([{"text": tampered, "citation": results[0]["citation"]}])[0]
        (st.success if check["ok"] else st.error)("Passed" if check["ok"] else f"Failed: {check['problem']}")

elif page == "Ask the tower":
    st.title("Ask the tower")
    if config.DEMO_MODE:
        st.info("The assistant needs a language model. Add OPENROUTER_API_KEY to .env and restart.")
    else:
        from scrt.agents import ask, build_chat_agent

        @st.cache_resource
        def agent():
            return build_chat_agent()

        for turn in st.session_state["chat"]:
            with st.chat_message(turn["role"]):
                st.markdown(turn["content"])
        question = st.chat_input("Which products are at risk from the typhoon?")
        if question:
            st.session_state["chat"].append({"role": "user", "content": question})
            st.session_state["chat"].append({"role": "assistant", "content": ask(agent(), question, st.session_state["thread"])["answer"]})
            st.rerun()

elif page == "Live data":
    from scrt.live_data import fetch_news, fetch_weather

    st.title("Live data (optional)")
    st.caption("Real headlines (GDELT) and weather (Open-Meteo). If a site does not answer, the app keeps using the planted data.")
    names = load("suppliers").set_index("supplier_id")
    pick = st.selectbox("Supplier", list(names.index), format_func=lambda s: names.loc[s, "name"])
    if st.button("Fetch live news and weather"):
        news = fetch_news(f'"{names.loc[pick, "name"]}"')
        weather = fetch_weather(names.loc[pick, "lat"], names.loc[pick, "lon"])
        st.write("News:", news if news is not None else "not reachable: using the offline data")
        st.write("Weather:", weather if weather is not None else "not reachable: using the offline data")

elif page == "Evaluation":
    from scrt import evaluation

    st.title("Evaluation")
    if st.button("Run the evaluation", type="primary"):
        r, t, d, rep, opt = (evaluation.evaluate_risks(), evaluation.evaluate_traps(), evaluation.evaluate_data_audit(),
                             evaluation.evaluate_report(), evaluation.evaluate_optimizer())
        swarm = evaluation.evaluate_swarm()
        tiles([("Risk recall", f"{r['recall']:.0%}", "planted risks flagged", "green" if r["recall"] == 1 else "red"),
               ("Traps rejected", f"{sum(t.values())} / {len(t)}", "name-alike, rumour, far flood, old news", "green"),
               ("Unit error", "caught" if d["unit_error_caught"] else "missed", f"{d['false_flags']} false flags", "green"),
               ("Report audit", "all pass" if rep["all_ok"] else "fail", "tampered sentence caught" if rep["tampered_caught"] else "", "green"),
               ("Optimizer", f"+{opt['best_gain_eur']:,} €", "best gain over the rule of thumb", "green"),
               ("Cases", f"{swarm['closed']} closed", f"{swarm['waiting']} waiting for approval", None)])
        st.dataframe(pd.DataFrame(swarm["rows"]), hide_index=True, width="stretch")

elif page == "Release 2 lab":
    from scrt import release2 as r2

    st.title("Release 2 lab")
    live, outreach, stock, minerals = st.tabs(["Live news pipeline", "Supplier outreach", "Working capital", "Conflict minerals"])
    with live:
        st.caption("Live items go through the same checks as planted news. Example items below; with USE_LIVE_DATA=true real headlines are added.")
        items = [{"title": "Lager AG misses bank deadline", "outlet": "Live Wire", "date": "2026-11-01", "mentioned_name": "Lager AG", "country": "DE", "topic": "financial"},
                 {"title": "Kontakt Systems AG expands", "outlet": "Live Wire", "date": "2026-11-02", "mentioned_name": "Kontakt Systems AG", "country": "CH", "topic": "financial"},
                 {"title": "Rumour: fire at Elbe Steel", "outlet": "Blog", "date": "2026-11-02", "mentioned_name": "Elbe Steel", "country": "DE", "topic": "fire"}]
        st.dataframe(r2.verify_external(items), hide_index=True, width="stretch")
    with outreach:
        st.caption("Drafts for every red supplier; nothing is sent without approval. Replies are SIMULATED in the demo.")
        st.dataframe(r2.outreach_drafts(), hide_index=True, width="stretch")
        st.dataframe(r2.read_replies(), hide_index=True, width="stretch")
    with stock:
        st.caption("Extra safety stock costs 12 % a year; it pays off only where recovery outlasts our stock.")
        show(charts.go.Figure(charts.go.Bar(x=r2.safety_stock()["component"], y=r2.safety_stock()["net_value_eur_per_year"], marker_color=charts.TEAL)).update_layout(
            title="Net value of the best extra safety stock (EUR per year)", height=320))
        st.dataframe(r2.safety_stock(), hide_index=True, width="stretch")
    with minerals:
        st.caption("3TG minerals in the chain and their smelter status (synthetic conformance list).")
        st.dataframe(r2.conflict_minerals(), hide_index=True, width="stretch")

else:
    st.title("About")
    st.markdown("""
- **Sense:** news with entity resolution and two-source verification, hazards, ports, credit, sanctions.
- **Model:** a multi-tier network graph; time to survive vs time to recover; concentration; Monte Carlo.
- **Score:** six risk dimensions per supplier, the Kraljic matrix.
- **Sustain:** Scope 3 with a plausibility audit, LkSG due diligence, a decarbonisation cost curve.
- **Decide:** an exact optimizer for mitigations; a swarm of analysts; a challenger; approval by cost.
- **Report:** evidence-linked sentences, checked by an auditor.
""")
