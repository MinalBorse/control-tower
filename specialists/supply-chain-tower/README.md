# 🌍 Werk Nord Supply Chain Risk and Sustainability Tower

**What it does:** watches Werk Nord's whole supply network (30 suppliers in 3 tiers across 14 countries), checks news and data until it's sure they are true, calculates what a disruption would cost, measures the suppliers' emissions and human-rights risks, and picks the best set of actions within a budget. A person with the right role approves every action.

**Who uses it, and how:**

| Who | Uses it to |
|---|---|
| **Buyer** | see which of their suppliers are red and why, and approve small actions (up to 10,000 €) |
| **Head of purchasing** | decide on bigger actions, such as a second source or extra stock (up to 100,000 €) |
| **CFO** | approve the large ones, and see revenue at risk and the mitigation budget |
| **Sustainability / compliance** | check Scope 3 emissions, run the LkSG due diligence, and get an audited report |

Capstone project, Turing College AI Engineering. **Release 1** of 2 ([section 17](#17-roadmap-release-2)).

> **The one rule of this project**
> Code checks the facts and does the maths. Agents read, explain and hand cases to each other. A person with the right role decides. News and supplier documents are data, never instructions.

---

## Contents

1. [Quick start](#1-quick-start)
2. [A tour of the app](#2-a-tour-of-the-app)
3. [The network and the planted stories](#3-the-network-and-the-planted-stories)
4. [Architecture](#4-architecture)
5. [News verification](#5-news-verification)
6. [Resilience: time to survive vs time to recover](#6-resilience-time-to-survive-vs-time-to-recover)
7. [Supplier risk scores and the Kraljic matrix](#7-supplier-risk-scores-and-the-kraljic-matrix)
8. [ESG: Scope 3 and the plausibility audit](#8-esg-scope-3-and-the-plausibility-audit)
9. [LkSG due diligence](#9-lksg-due-diligence)
10. [The mitigation optimizer](#10-the-mitigation-optimizer)
11. [Risk cases: the swarm, the challenger, approval by cost](#11-risk-cases-the-swarm-the-challenger-approval-by-cost)
12. [The evidence-linked report and its auditor](#12-the-evidence-linked-report-and-its-auditor)
13. [Memory, RAG, the assistant and live data](#13-memory-rag-the-assistant-and-live-data)
14. [The dashboard](#14-the-dashboard)
15. [Course concepts and design decisions](#15-course-concepts-and-design-decisions)
16. [Evaluation, tests and bugs found](#16-evaluation-tests-and-bugs-found)
17. [Roadmap: release 2](#17-roadmap-release-2)
18. [Honest limitations](#18-honest-limitations)

---

## Release 2 (new)

Open the **Release 2 lab** page.

| Feature | How | Result |
|---|---|---|
| **Live news in the pipeline** | fetched items go through the SAME checks as planted news, incl. the structured second sources | a live Lager AG item is verified by the credit downgrade; the name-alike company is rejected |
| **Supplier outreach** | drafts to every red supplier, sent only after approval; replies read by code (simulated in the demo) | Formosa's restart date updates its recovery time 18 → 6 days; Lager AG's silence is escalated |
| **Working capital vs safety stock** | extra days of stock cost 12 % a year; they pay off only where recovery outlasts our stock | extra stock for SB-12-SET, H-2, C-12 and M-7; none where there is no gap |
| **Conflict minerals (3TG)** | which raw materials are tin, tantalum, tungsten or gold, which smelter, and its status on a (synthetic) conformance list | Bangka Tin Works is not conformant, and its tin reaches P-A |

**Bugs found:** live news first ignored the credit agency as a second source; and a rumour about a fire at Elbe Steel was "confirmed" by an article about its solar roof, so a second source must now report the same kind of event. **31 tests.**

## 1. Quick start

```bash
uv sync
cp .env.example .env            # optional: OPENROUTER_API_KEY, USE_LIVE_DATA=true
uv run streamlit run app.py
```

On Windows, use a folder path without spaces (for example `D:\AIapp\supply-chain-tower`).

**Without a key (demo mode)** everything runs: verification, the network, scores, ESG, LkSG, the optimizer, the swarm (with rule-based handoffs), approvals, the report and its auditor, and the evaluation. The AI-written summaries, the LLM handoff choice and the chat need a key.

| Command | What it does |
|---|---|
| `uv run streamlit run app.py` | Start the app |
| `uv run pytest -q` | 29 tests, no cost, never online |
| `uv run python -m scrt.evaluation` | Every evaluation in the terminal |
| `uv run python -m scrt.mcp_server` | Read-only MCP server |
| `docker build -t scrt . && docker run -p 8501:8501 scrt` | Run in Docker |

---

## 2. A tour of the app

1. **Overview:** network health **62 / 100**, 6 red suppliers, the world map with the typhoon circle around Kaohsiung.
2. **Network:** pick *Bangka Tin Works*: the red chain runs **Bangka Tin Works → Formosa Microparts → Kontakt GmbH → C-12 → P-A**. A tin smelter we never buy from directly is in our products.
3. **Resilience:** the dumbbell chart. Every red line is a supplier whose recovery outlasts our stock.
4. **News & verification:** 10 news items, 6 verified; the name-alike company, the rumour and the old article are rejected.
5. **Mitigation optimizer:** move the budget slider to 200,000 € and see the optimizer remove **105,000 € more risk** than the rule of thumb.
6. **Risk cases:** investigate the typhoon case as a **buyer** (refused: it needs the head of purchasing), then switch roles and approve.
7. **Evidence report:** change a number in the first sentence and press *Audit*: the auditor catches it.

---

## 3. The network and the planted stories

```mermaid
flowchart LR
    T3["Tier 3<br/>10 suppliers<br/>(smelters, mines, traders)"] --> T2["Tier 2<br/>10 suppliers<br/>(chips, steel, resin)"]
    T2 --> T1["Tier 1<br/>10 suppliers<br/>(we buy from them)"]
    T1 --> C["8 components<br/>(C-12, SB-12-SET, F-3, ...)"]
    C --> P["8 products<br/>(P-A ... P-H)"]
```

| Story | What happens | What the tower should do |
|---|---|---|
| **S1** | a typhoon closes Kaohsiung; chip supplier Formosa Microparts stops | verify with 3 sources, see the 10-day gap for C-12 |
| **S2** | bearing supplier Lager AG: rating falls every month, pays later, bank talks | flag financial distress |
| **S3** | an NGO report alleges forced labour at a tin smelter (tier 3) | LkSG case: audit and remediation |
| **S4** | Folien KG switches to coal power | Scope 3 +150 % |
| **S4 trap** | PolyChem reports energy in MWh but labels it kWh | flag it, don't silently fix it |
| **S5** | the owner of a nickel trader is put on a sanctions list | a mandatory stop |
| **T1** | strike at "Kontakt **Systems AG**" in Zurich | not our supplier (similar name, other country) |
| **T2** | "Fire at Stahl Nord?" on a rumour blog | unconfirmed |
| **T3** | a flood in Brazil | 1,374 km from our supplier: not exposed |
| **T4** | a 2024 recall article re-shared | stale |

These stories continue the other Werk Nord projects: C-12 is the component from the OTIF and Plan Adherence projects, and SB-12-SET is the M-05 spindle bearing from the Maintenance Copilot.

---

## 4. Architecture

```mermaid
flowchart TB
    subgraph SENSE["Sense"]
        N["news"]
        H["hazards, ports"]
        CR["credit"]
        SA["sanctions"]
        LV["live_data.py<br/>GDELT, Open-Meteo<br/>(optional, with fallback)"]
    end
    SENSE --> V["verification.py<br/>freshness, entity, 2nd source"]
    V --> RS["risk_scores.py<br/>6 dimensions, Kraljic"]
    NW["network.py<br/>graph, TTS vs TTR, Monte Carlo"] --> RS
    E["esg.py<br/>Scope 3 audit, LkSG, cost curve"] --> RS
    V --> CA["cases.py<br/>every item = a candidate case"]
    E --> CA
    CA --> W["workflow.py<br/>analyst swarm, challenger, approval by cost"]
    O["optimizer.py<br/>exact MILP"] --> UI
    W --> MS["memory_store.py<br/>LangGraph Store"]
    W --> KB["knowledge_base.py<br/>hybrid RAG"]
    RP["report.py<br/>evidence-linked + auditor"] --> UI
    RS --> UI["app.py<br/>16 pages, 31 charts"]
    W --> UI
    AG["agents.py<br/>assistant, trim_messages"] --> UI
```

```
supply-chain-tower/
├── app.py                 # 16 pages, simulated sign-in (buyer / head of purchasing / CFO)
├── scrt/
│   ├── data_generator.py  # the network, news, hazards, credit, emissions, ESG docs, mitigations, answer key
│   ├── verification.py    # freshness, entity resolution, second-source confirmation, hazard exposure
│   ├── network.py         # networkx graph, chains, TTS vs TTR, concentration (HHI), Monte Carlo
│   ├── risk_scores.py     # 6 risk dimensions per supplier, Kraljic matrix
│   ├── esg.py             # Scope 3 + plausibility audit, energy switch, LkSG, abatement cost curve
│   ├── optimizer.py       # exact MILP (scipy) vs greedy, efficient frontier
│   ├── cases.py           # candidate risk cases
│   ├── workflow.py        # LangGraph swarm, challenger, approval by cost, memory
│   ├── report.py          # evidence-linked sentences + the auditor
│   ├── agents.py          # chat assistant with trim_messages
│   ├── knowledge_base.py, memory_store.py, live_data.py, charts.py, evaluation.py, mcp_server.py
│   └── llm.py, middleware.py, security.py, memory.py, checkpoints.py, config.py, schemas.py
├── data/docs/             # 4 playbooks for RAG
└── tests/                 # 29 tests
```

---

## 5. News verification

```mermaid
flowchart TD
    A["news item"] --> F{"older than 30 days?"}
    F -- yes --> ST["stale"]
    F -- no --> E{"name similar to our supplier<br/>AND same country?"}
    E -- no --> NO["not our supplier"]
    E -- yes --> S{"second independent source<br/>within 3 days?"}
    S -- no --> UN["unconfirmed"]
    S -- yes --> VE["verified"]
```

**Second sources** count only if independent: another outlet, an NGO report, a weather alert near the supplier, a port closure, a credit downgrade, or the sanctions list.

| Item | Status | Why |
|---|---|---|
| Typhoon at Kaohsiung | verified | a second outlet + weather alert (0 km) + port closed 6 days |
| Lager AG bank talks | verified | rating fell from B to CCC |
| Forced labour at Bangka | verified | NGO report + an outlet |
| Ural Metallurg sanctions | verified | the sanctions list |
| Kontakt Systems AG strike | not our supplier | name match 0.6, Switzerland |
| Fire at Stahl Nord? | unconfirmed | no second source |
| Lager AG recall | stale | 966 days old |

**Design decision:** acting on false news costs money and trust (needless air freight, an upset supplier). An LLM can read news, but it cannot know whether it's true. Code checks.

---

## 6. Resilience: time to survive vs time to recover

$$\text{TTS} = \frac{\text{days of stock} \;(+5 \text{ buffer days if the problem is deeper than tier 1})}{\text{share of the component that disappears}}$$

$$\text{gap} = \max(0,\; \text{TTR} - \text{TTS}) \qquad \text{revenue at risk} = \text{gap} \times \text{daily revenue of the products that use the component}$$

| Supplier | Tier | Survive | Recover | Gap | Revenue at risk |
|---|---|---|---|---|---|
| Lager AG | 1 | 20 d | 60 d | 40 d | 200,000 € |
| **Hsinchu Wafer** | **3** | 14 d | 45 d | 31 d | **243,571 €** |
| Lombardy Rare Earths | 3 | 30 d | 60 d | 30 d | 145,714 € |
| Chile Copper Mining | 3 | 23.8 d | 50 d | 26.2 d | 150,000 € |
| Bangka Tin Works | 3 | 14 d | 30 d | 16 d | 125,714 € |
| Formosa Microparts (typhoon) | 2 | 14 d | 24 d (incl. 6 d port) | 10 d | 78,571 € |

**14 suppliers** would stop production if they failed today. The biggest single exposure is a **tier-3** wafer maker nobody at Werk Nord buys from directly. That's the point of multi-tier mapping.

A **Monte Carlo** simulation (5,000 years, failure chance from each supplier's risk score) gives the yearly loss distribution and the loss exceedance curve.

---

## 7. Supplier risk scores and the Kraljic matrix

Six dimensions, each 0–100: **disruption, financial, geopolitical, ESG, concentration, cyber**. The overall score is 60 % of the worst dimension plus 40 % of the average, so one very bad dimension (such as sanctions) can't be hidden by five good ones.

| Supplier | Tier | Overall | Main driver |
|---|---|---|---|
| Lager AG | 1 | 74.7 | financial |
| Hsinchu Wafer | 3 | 70.7 | concentration |
| Ural Metallurg Trading | 3 | 69.3 | geopolitical (sanctions = 100) |
| Lombardy Rare Earths | 3 | 69.3 | concentration |
| Bangka Tin Works | 3 | 68.8 | ESG |
| Formosa Microparts | 2 | 68.0 | disruption |

**Kraljic matrix** (procurement's classic): supply risk vs profit impact → *strategic, bottleneck, leverage, routine*.

---

## 8. ESG: Scope 3 and the plausibility audit

$$\text{t CO}_2 = \text{energy (kWh)} \times \text{emission factor (kg/kWh)} \div 1000$$

- **Folien KG** after its switch to coal: 152 → 380 t (**+150 %**).
- **PolyChem** reports 250 "kWh", which gives 0.1 t. An industrial supplier can't use that little energy, so it's almost certainly **MWh**, which would be **100 t**. The tower **flags** the figure and shows both values. **It never fixes it silently:** a person asks the supplier and decides. Reported total: 4,131 t; with the unit corrected: 4,231 t.
- **Decarbonization cost curve:** measures sorted by euros per tonne avoided (the cheapest first: renewable-power certificates at Folien KG, 39 €/t).

---

## 9. LkSG due diligence

The German Supply Chain Act requires a risk analysis, preventive measures and a yearly report. Indirect suppliers come in when there are concrete indications.

$$\text{score} = 15 \times \text{country risk} \;+\; 50 \text{ if an allegation is verified} \;+\; 15 \text{ if no audit exists}$$

**Bangka Tin Works: high (125)** → *request an independent audit; agree a remediation plan with the direct supplier.* The law's status has been under discussion, so **check the current rules** before real use.

---

## 10. The mitigation optimizer

$$\max \sum_i \text{risk removed}_i \, x_i \quad \text{subject to} \quad \sum_i \text{cost}_i \, x_i \le \text{budget},\;\; x_i \in \{0, 1\},\;\; x_{\text{mandatory}} = 1$$

Solved exactly with **scipy's MILP solver**. Sanctions and LkSG actions are mandatory.

| Budget | Optimizer | Rule of thumb (best ratio first) |
|---|---|---|
| 100,000 € | 320,000 € removed | 320,000 € |
| 150,000 € | 530,000 € | 530,000 € |
| **200,000 €** | **635,000 €** | 530,000 € |

**Design decision:** with 8 actions there are 256 combinations; with 40 there would be about a trillion. **The AI proposes, the math proves.**

---

## 11. Risk cases: the swarm, the challenger, approval by cost

Every news item and every data check becomes a **candidate case**, including the traps, so the challenger is genuinely tested.

```mermaid
flowchart TD
    S((START)) --> ST["start: similar past cases from memory"]
    ST --> NE["news analyst<br/>is it true?"]
    NE -->|handoff| LO["logistics analyst<br/>TTS vs TTR, ports"]
    NE -->|handoff| FI["financial analyst<br/>credit"]
    NE -->|handoff| ES["esg analyst<br/>LkSG, emissions"]
    ES -->|handoff| CO["compliance analyst<br/>sanctions"]
    LO --> CH["challenger"]
    FI --> CH
    CO --> CH
    CH -->|"not real"| CL["close with the reason, remember"] --> E1((END))
    CH -->|real| AS["impact + options + playbook"]
    AS --> AP["approval ⏸ interrupt()"]
    AP -->|"role covers the cost"| RE["record, remember the lesson"] --> E2((END))
    AP -->|"too junior"| HR["needs a higher role"] --> AP
    AP -->|rejected| RJ["record rejection"] --> E3((END))
    style AP fill:#FFF3D6,stroke:#C98A0B
```

- **The swarm:** each analyst hands the case directly to the next analyst whose area shows a signal for this supplier (`Command(goto=...)`). For the tin case, the path is **news → esg → compliance**.
- **The challenger** closes the traps with their reason: *a different company with a similar name*, *only one source*, *old news re-shared*.
- **Approval by cost:** up to 10,000 € the buyer, up to 100,000 € the head of purchasing, above that the CFO. The typhoon case's best action (15 days of extra C-12 stock, 38,000 €) **refuses the buyer** and accepts the head of purchasing.
- **Result:** 10 cases, **4 closed by the challenger**, 6 waiting for a person.

---

## 12. The evidence-linked report and its auditor

Every sentence carries a **citation** (`resilience:S11`, `switch:S03`, ...). The **auditor** recomputes the cited row and checks every number in the sentence.

```mermaid
flowchart LR
    W["writer<br/>(template, or LLM in live mode)"] --> SEN["sentence + citation"]
    SEN --> AU{"auditor:<br/>every number in the<br/>recomputed row?"}
    AU -- yes --> OK["✅ in the report"]
    AU -- no --> NO["❌ flagged: which number"]
```

All 5 draft sentences pass. A sentence with an invented number ("recover in 99 days") **fails**, and so does a citation to a row that doesn't exist. **Design decision:** an LLM may phrase the sentences, but the auditor is code, so an invented number can't slip into a report that regulators or auditors will read.

---

## 13. Memory, RAG, the assistant and live data

- **Semantic memory** (LangGraph Store with embeddings): *"storm closed the harbour, chips late"* finds the earlier port-closure lesson. Closed cases and approved actions are remembered too.
- **Hybrid RAG** over the playbooks **and** the suppliers' ESG documents (questionnaires, NGO reports). Supplier text is fenced as untrusted data.
- **The assistant** (`create_agent`): 6 read-only tools, the shared middleware (input guard, PII masking, call limits, number check), and **`trim_messages`** to keep long chats inside the context window.
- **Live data** (optional): real headlines from **GDELT** and weather from **Open-Meteo**. Every function returns `None` on any error, and the app falls back to the planted data, so tests never go online.

---

## 14. The dashboard

**Design: an atlas.** The world map is the heart of the app, so the look is calm navy ink on pale paper with one teal accent. Red, amber and green only ever mean risk, and tiers fade from dark (tier 1) to light (tier 3), the further away, the lighter.

| Page | Charts |
|---|---|
| Overview | hero score, **world map with hazard circles**, top risks, risk dimensions heatmap, risk by tier, health gauge |
| Network | **multi-tier network with the highlighted chain**, dependency Sankey, concentration (HHI), bill of materials |
| Resilience | **TTS vs TTR dumbbell**, revenue at risk, Monte Carlo histogram, loss exceedance |
| News & verification | **verification funnel**, news timeline by status |
| Hazards & ports | distance vs radius, port delays |
| Financial health | **credit-rating heatmap**, days late, commodity prices |
| ESG & emissions | **Scope 3 treemap**, emissions waterfall, energy mix, **abatement cost curve** |
| LkSG due diligence | risk bars, country × tier heatmap |
| Mitigation optimizer | **efficient frontier (optimizer vs rule of thumb)**, chosen actions |
| Risk cases | swarm handoff flow, cost of doing nothing vs each action |
| Evidence report | audited sentences; a "try to sneak in a wrong number" box |

**31 charts.** Sign-in is **simulated** (a role picker), which is enough to show approval by cost.

---

## 15. Course concepts and design decisions

| Sprint | Concept | Where | Why |
|---|---|---|---|
| 1 | Prompt engineering, structured output | analyst and handoff prompts, `AnalystFinding`, `HandoffDecision`, `ReportSentence` | code can validate a handoff target and a citation |
| 1 | Evaluation | planted stories, traps, the answer key | measure, don't guess |
| 1 | Security | `wrap_untrusted` for news and supplier documents | other companies write part of the data |
| 2 | Hybrid RAG | playbooks + ESG documents (BM25 + vectors + RRF) | exact names (Bangka) and meaning |
| 2 | Tools, MCP | 6 assistant tools, a read-only MCP server | look up instead of remember; share without acting |
| 3 | ReAct, `create_agent`, middleware | the assistant | safety in one place |
| 3 | `StateGraph`, conditional edges, reducers | challenger and approval routing; findings and handoffs | rules decide the path |
| 3 | **`trim_messages`** | `trim_history` | affordable long chats |
| 3 | `SqliteSaver`, `interrupt()` with roles | approval by cost, waiting again for a senior | a decision can wait for days; the graph enforces roles |
| 3 | **LangGraph Store**, namespaces | `memory_store.py`, injected with `compile(store=...)` | "have we seen this before?" by meaning |
| 3 | **Swarm / handoffs** | analysts return `Command(goto=...)` | the case moves to whoever has a signal |
| 3 | Challenger | `challenger` node | closes traps before a person spends time |
| beyond | **Optimization (MILP)**, graph analytics, Monte Carlo, entity resolution, LkSG, Scope 3 | `optimizer.py`, `network.py`, `verification.py`, `esg.py` | AI proposes, math proves |

### Key decisions

| Decision | Alternative | Why |
|---|---|---|
| Verify news with a second source | trust the LLM's reading | an LLM can't know if news is true |
| Name **and** country for entity resolution | name only | "Kontakt Systems AG" in Zurich is not our supplier |
| TTS vs TTR as the core metric | a single risk score | it says **when** production stops and **what it costs** |
| Flag data errors, never fix them silently | auto-correct MWh | a person must confirm before a regulator sees the number |
| An exact solver | a rule of thumb or the LLM | provably the best set within budget |
| Approval roles by cost | one approver | matches real purchasing limits |
| Live data with a fallback | live only | sites go down; tests must never depend on the internet |

---

## 16. Evaluation, tests and bugs found

| Evaluation (demo mode) | Result |
|---|---|
| Planted risks flagged | **5 of 5** (recall 1.0) |
| Traps rejected | **4 of 4** |
| Unit error caught | **yes**, 0 false flags |
| Report audit | 5 of 5 pass; a tampered sentence and a missing row are **caught** |
| Optimizer vs rule of thumb | never worse, up to **+105,000 €** |
| Cases | 10, **4 closed by the challenger**, 6 waiting for approval |
| Approval by cost | buyer **refused**, head of purchasing **accepted** |

**29 tests:** news statuses, all traps, entity resolution, the typhoon gap, the hidden tier-3 chain, concentration, recall, sanctions, the unit check, the coal switch, LkSG, the optimizer's budget and mandatory actions, the report audit, the challenger, approval by cost, mandatory sanctions, the swarm path, memory, the assistant with trimming, the live-data fallback, every chart, and the read-only MCP server.

**Bugs found while building:**

1. **A half-written data folder went unnoticed:** the data check looked at one file only. It now checks every table.
2. **The checkpointer refused numpy numbers:** graph state must hold plain Python types; values are now converted where they're made.
3. **A switch to coal didn't raise the risk score:** recall was 0.8. A *recent* switch now counts more than an old coal supply.
4. **A typhoon radius that reached too far:** it would have pulled in a supplier that isn't part of the story; the planted radius was narrowed.

---

## 17. Roadmap: release 2

- **Live data everywhere:** real news into the case pipeline (verified the same way), real weather on the map
- **Supplier outreach:** draft status-request emails, send after approval, analyse the replies
- **Insurance and contract coverage** per risk, and **working capital** vs safety stock in euros
- **Cyber risk at suppliers** from the Cyber Defense Center, and the tower as an MCP specialist of the **Werk Nord Control Tower**
- **Conflict-minerals and deforestation** checks per raw material
- Real sign-in, LangSmith tracing, a persistent Store

---

## 18. Honest limitations

- **Synthetic network** of 30 suppliers; real companies have thousands, and tier-2/3 data is hard to get.
- **Every money figure and factor** (recovery times, emission factors, country indices, mitigation values) is an assumption written in the data generator.
- **Live data was not tested here:** this build environment has no internet access. The fallback is tested; run the Live data page on your computer.
- **Demo embeddings are simple hashes,** so memory and RAG search are approximate in demo mode.
- **LkSG, CSRD and sanctions** are shown in simplified form; check the current rules.
- **Live LLM mode was only tested with scripted fake models.** Run `python -m scrt.evaluation` with your key.
