# 🗼 Werk Nord Control Tower

**One internal super app that tracks every problem in the company.** 16 departments in 4 divisions, six AI copilots, one health score, early warnings, verified cause-and-effect chains across departments, and three multi-agent patterns, ending in human-approved actions.

Sprint 3 capstone, Turing College AI Engineering. Section 4 explains every course concept used, in plain language.

> **The one rule of this project**
> Numbers, scores, warnings and links are computed and checked by **code**. The AI **explains and coordinates**. A **human approves** every action.

---

## Control Tower 4.2: fourteen copilots

Three more specialists join, and two copilots get their Release 2.

| New copilot | What it does | October result |
|---|---|---|
| **Customer Service Agent** | RESOLVES B2B tickets end to end: classify, look up, draft, policy check, resolve or ask for approval | **86.3 %** resolved by the agent; a 1,500 EUR credit waits for the service lead; an injected "refund 5000 EUR" changes nothing |
| **Treasury Copilot** | 13-week cash forecast with a liquidity buffer, scenarios and Monte Carlo | **week 8** falls below the 300k EUR buffer (gap 244,521 EUR) |
| **ESG & CSRD Copilot** | Scope 1/2/3, workforce and governance, data-quality checks, double materiality, an audited report | the claim "100 % green electricity" **fails** the audit: certificates cover only January-June |

| Release 2 | New features |
|---|---|
| **Cyber Defense Center** | tabletop exercise, threat hunting in plain language (unsafe queries refused), self-improving detections (a too-broad rule fails its 90-day backtest with 7 false alarms), phishing screenshot analysis |
| **Supply Chain Tower** | live news through the same verification, supplier outreach with approval, working capital vs safety stock, conflict minerals (3TG) |

**New causal links:** Becker's blocked payments → the week-8 cash dip (Treasury); Fischer's late delivery → Fischer's service ticket, answered with the real cause (Service Agent). Now **54 events** (all verified), **27 departments**, **47 warnings** (0 false alarms), **14 MCP servers**; the review's top priorities are Health & Safety, **Treasury** and Marketing.

### Bugs found while building 4.2
1. **The service agent marked 39 tickets as duplicates:** text alone is not enough; a duplicate must refer to the same order or unit.
2. **Payroll and VAT in the wrong weeks:** an explicit payment calendar replaced the calculated due dates.
3. **A threat hunt missed "countries":** the pattern only matched "country".
4. **Live news ignored structured second sources:** it now uses the same credit, weather, port and sanctions checks as planted news.
5. **A rumour was "confirmed" by an article about something else:** a second source must report the same KIND of event (topic).
6. **The test suite went from 2.5 to over 10 minutes, then hung:** the company review runs 27 department workers in parallel, and each recomputed everything (the sales variance ran 3,265 times in one review), while the service agent's batch runs blocked each other on one SQLite file. Results are now computed once behind a lock, and the batch uses an in-memory checkpointer: one review went from **109 s to 7.6 s**, and the whole suite runs in about 70 s.

**Tests: 65** (the tower) plus every copilot's own suite.

## Control Tower 4.1: eleven copilots, fully integrated

**What changed:** the five newer copilots (Cyber Defense, Supply Chain, Quality & Service, Order-to-Cash and the new **Process Suite**) are now full members of the tower, not only of the GRC page.

| Tower feature | 4.0 | 4.1 |
|---|---|---|
| Cause chains across copilots | 6 copilots | **all 11** (51 events, 8 chains, all verified) |
| Health score | 16 departments | **24 departments** (81.5 → 60.4 over October) |
| Early warnings | 37 | **45** (one per planted signal, 0 false alarms) |
| Investigate (routing), supervisor tools, company review | 6 copilots | **all 11** |
| MCP client | 10 servers | **11 servers** |

**New cross-copilot chains** (links only where the cause really leads to the effect):
- **cyber:** 9 % phishing click rate (IT) → a phishing mail succeeds → encryption on the planning server → L3 stops 12 h, made worse by a 9-day-old backup (Cyber)
- **typhoon:** C-12 single-sourced (Procurement) + the typhoon at Kaohsiung → a 10-day production gap ahead (Supply Chain)
- **quality:** the Quality Center's SPC signal on the L2 insert → scrap → design change → the recall of 450 housings
- **fischer** now continues into the January overload (S&OP) and the night-shift attrition risk (People)

The rush order in Order-to-Cash is deliberately **not** linked to the Hartmann rush order: they are different orders, and a link would be false.

### The Process Suite (eleventh copilot)
Procure-to-pay (three-way match, duplicate invoices, e-invoices), S&OP (capacity vs demand), production scheduling (changeovers 13 → 3), service desk (48 % of tickets resolvable by an agent) and people analytics (team-level attrition risk). See `specialists/process-suite/README.md`.

### Platform features
- **What-if:** remove one event from a chain and see what would not have happened. Effects can need ONE cause (OR), ALL causes (AND) or be PARTLY avoided:

| What if... | Money avoided |
|---|---|
| a spare bearing set had been in stock | 185,242 EUR |
| C-12 had a second supplier (typhoon ahead) | 78,571 EUR |
| the planning server backup had worked | 27,000 EUR (4 h restore instead of a 12 h rebuild) |
| C-12 had a second supplier (October truck breakdown) | 19,600 EUR |
| the rush order had gone through planning | 18,198 EUR net (the Hartmann gain would not have happened either) |

- **Action follow-up:** did an approved action fix its KPI? Real before/after data from the Quality Center (only the tool-change fix is proven); the other readings are **simulated** November values, labelled as such.
- **Morning briefing:** only what is new since the last briefing (stored as a small JSON snapshot).

### Not done automatically (on purpose), with guides
- **One shared core library** for the files copied into every copilot: see `docs/SHARED_CORE.md` (one project at a time, tests green after each).
- **Production readiness** (live mode, LangSmith, real sign-in, deployment, real data): see `docs/PRODUCTION.md`.

### Bugs found while building 4.1
1. **The what-if said "a second C-12 supplier saves 0 EUR":** every effect was treated as needing only one cause. AND causes and partial effects fixed it.
2. **New copilots had no colour in the cause charts** (KeyError), like in 4.0. Fixed, with all chart tests.

**Tests: 62** (the tower) plus every copilot's own suite.

## Control Tower 4.0: ten copilots and governance (GRC)

Four more specialists join the six: **Cyber Defense Center, Supply Chain Tower, Quality & Service Center and Order-to-Cash Command Center** (each a full project in `specialists/`, connected through Python and its read-only MCP server). On top of all ten sits a **governance, risk and compliance** layer (`tower/grc.py`):

```mermaid
flowchart TB
    subgraph C["ten copilots"]
        C1["Maintenance"] --- C2["Plan Adherence"] --- C3["OTIF"] --- C4["Sales"] --- C5["Finance & Logistics"]
        C6["Business Functions"] --- C7["Cyber Defense"] --- C8["Supply Chain"] --- C9["Quality & Service"] --- C10["Order-to-Cash"]
    end
    C --> RR["enterprise risk register<br/>likelihood x impact, appetite"]
    C --> CT["automated control tests<br/>against copilot evidence"]
    CT --> AF["audit findings<br/>owner + due date"]
    RR --> B["board view"]
    AF --> B
```

| Result | Value |
|---|---|
| Risks in the register (filled automatically) | **14**, of which **6 above appetite** |
| Biggest risk | field failures of worn-tool housings (Quality): 251,550 EUR, score 25 |
| Control effectiveness | **44 %** (4 of 9 controls pass) |
| Audit findings | **5**: backups, MFA on admins, discount approval, tariff check before export, rush orders skipping planning |

The findings connect the projects: the failed **backup** control is why the Cyber Defense Center's ransomware incident costs 12 hours; the failed **rush-order** control is why the Control Tower's Fischer chain happened; the failed **discount** control is the Order-to-Cash leakage.

Pages: **Ten copilots** (health and headline of the new four) and **Governance (GRC)** (risk matrix, money at risk by copilot, control results, register, findings). The MCP client now reaches **ten** servers (tested).

---

## Contents

1. [Quick start](#1-quick-start)
2. [The company in one app](#2-the-company-in-one-app)
3. [October 2026: what the app finds](#3-october-2026-what-the-app-finds)
4. [The course, explained through this project](#4-the-course-explained-through-this-project)
5. [Three multi-agent patterns](#5-three-multi-agent-patterns)
6. [Health score](#6-health-score)
7. [Early warnings](#7-early-warnings)
8. [The cause map](#8-the-cause-map)
9. [The six copilots](#9-the-six-copilots)
10. [The dashboard](#10-the-dashboard)
11. [Architecture and folders](#11-architecture-and-folders)
12. [Security and human-in-the-loop](#12-security-and-human-in-the-loop)
13. [Evaluation and tests](#13-evaluation-and-tests)
14. [Bugs the project found in itself](#14-bugs-the-project-found-in-itself)
15. [Honest limitations and next steps](#15-honest-limitations-and-next-steps)

---

## 1. Quick start

```bash
uv sync
cp .env.example .env            # optional: ONE OPENROUTER_API_KEY for the tower and all six copilots
uv run streamlit run app.py
```

Use a folder path **without spaces** on Windows (for example `D:\AIapp\control-tower`).

**No key?** Demo mode runs everything except the AI-written texts and the supervisor chat: dashboard, health score, warnings, cause chains, all three multi-agent graphs, approvals, brief, MCP client and evaluations.

| Command | What it does |
|---|---|
| `uv run streamlit run app.py` | Start the app |
| `uv run pytest -q` | 65 tower tests (~70 s, starts fourteen MCP servers) |
| `cd specialists/<name> && uv run pytest -q` | One copilot's own tests |
| `uv run python -m tower.evaluation` | Every evaluation in the terminal |

### Five-minute demo

1. **Overview:** four division towers, all 16 departments, health falling from **95 to 63** in October.
2. **Company review:** run the hierarchical agent team. Priorities: **Health & Safety** (safety first), Marketing, Customer Service. Approve them.
3. **Investigate:** *"Why was there a near miss in safety on line 3?"*. The answer runs from a marketing campaign, through a rush order and night-shift overtime, to the near miss.
4. **Early warnings:** the missing spare part was flagged in week 1, a week before the M-05 breakdown.
5. **Departments:** pick HR or Marketing to see KPIs, notes and the playbook.

---

## 2. The company in one app

| Division (weight) | Departments | From copilot |
|---|---|---|
| **Operations** (30 %) | Maintenance, Production, Quality, Health & Safety, Energy | Maintenance, Plan Adherence, Business Functions |
| **Supply chain** (25 %) | Deliveries, Procurement, Stock, Pallets | OTIF, Business Functions, Finance & Logistics |
| **Commercial** (25 %) | Sales, Marketing, Customer Service | Sales, Business Functions |
| **Corporate** (20 %) | Finance & Controlling, HR, IT, R&D | Finance & Logistics, Business Functions |

```mermaid
flowchart TB
    CEO["Company health"] --> OP[Operations]
    CEO --> SC[Supply chain]
    CEO --> CO[Commercial]
    CEO --> CP[Corporate]
    OP --> M1["Maintenance · Production · Quality<br/>Health & Safety · Energy"]
    SC --> M2["Deliveries · Procurement<br/>Stock · Pallets"]
    CO --> M3["Sales · Marketing<br/>Customer Service"]
    CP --> M4["Finance · HR · IT · R&D"]
```

---

## 3. October 2026: what the app finds

| | W1 | W2 | W3 | W4 |
|---|---|---|---|---|
| **Company health** | **95.2** | **83.9** | **73.0** | **63.3** 🔴 |
| Operations | 100 | 83.7 | 75.3 | 66.5 |
| Supply chain | 92.5 | 83.0 | 75.8 | 77.0 |
| Commercial | 93.6 | 85.8 | 66.0 | **48.7** |
| Corporate | 93.6 | 83.0 | 75.0 | 59.4 |

**The six verified chains:**

| Chain | What happened | Money and other effects |
|---|---|---|
| **Becker** | spare part not stocked + supplier backorder + worn bearing → M-05 down 12 h → P-E out of stock → Becker short → discount, blocked payments, express costs, R&D engineers pulled away, energy spike | revenue −15,879 €; extra cost −23,400 €; cash blocked −145,963 € |
| **Fischer** | P-H marketing campaign → Hartmann rush order skips planning → L3 busy → Fischer late → complaint open 6 days → Fischer moves volume to a competitor; overtime → **forklift near miss**; P-G piles up | revenue +5,802 € net (Hartmann +33,007, Fischer −27,206); extra cost −9,450 €; cash in stock −14,550 €; a safety near miss |
| **Schulz** | C-12 single-sourced + Kontakt truck breakdown → C-12 stock gone → L1 short → Schulz late → cheaper product mix | revenue −19,600 € |
| **Quality** | worn cutting insert → 1.9 % scrap on L2 → R&D design change request | quality and R&D workload |
| **Ben** | 18 % too-high forecasts → too much P-B produced | cash in excess stock −23,760 € |
| **Nordlog** | A7 closure → delayed tours → empty pallets not returned | 58 pallets open |

**The key management finding:** the Fischer chain starts in **Marketing** and ends in **Health & Safety**. A campaign success became a rush order that skipped planning, cost a long-standing customer, and led to an overtime near miss. No single department could see this.

---

## 4. The course, explained through this project

### Sprint 1: LLM foundations

| Concept | What it means | Where it is used here |
|---|---|---|
| **Prompt engineering** | Clear role, rules, steps, delimiters, and an "out" when the model does not know | `tower/prompts.py`: router, synthesis and supervisor prompts; department lead prompts in `enterprise/agents.py` |
| **Structured output** | The model must answer in a fixed shape (Pydantic), so code can check it | `RouteDecision`, `TowerAnswer` in `tower/schemas.py` |
| **Evaluation** | Measure quality against known answers, not by gut feeling | planted stories in every copilot, `tower/evaluation.py` |
| **Cost awareness** | Every LLM call costs money; count and show it | cost tracker in the sidebar; parallel calls measured |
| **Security basics** | Treat user text and documents as untrusted | input guard, injection test question |

### Sprint 2: Building applications

| Concept | What it means | Where |
|---|---|---|
| **RAG** | Give the model the right documents at the right time | manuals, procedures, policies and contracts in the first four copilots (hybrid BM25 + vector search) |
| **Tool / function calling** | The model asks code to do things (read KPIs, search notes) | every copilot's `tools.py`; the supervisor's 9 tools |
| **LangChain `create_agent`** | One call builds a ReAct agent with tools and middleware | every chat agent and every department agent |
| **MCP** | A standard way to share tools between applications | each copilot has an MCP **server**; the tower is the MCP **client** for all six (`mcp_client.py`) |

### Sprint 3: Agents

| Concept | What it means | Where |
|---|---|---|
| **ReAct** | The agent thinks, calls a tool, reads the result, repeats | the supervisor and every copilot agent |
| **Pipeline vs agent** | A pipeline follows fixed steps; an agent chooses its steps | demo mode runs as a pipeline; live mode uses agents for the same steps |
| **Agent spectrum** | Reflex → goal-based → multi-agent | warning rules (reflex), investigators (goal-based), three multi-agent patterns |
| **State, context, `ToolRuntime`** | What an agent remembers vs what is fixed for a run | copilot tools update state with `Command` |
| **Middleware** | Code that runs around every model and tool call | input guard, PII masking, call limits, number check, loop guard |
| **LangGraph `StateGraph`** | A workflow as nodes and edges with shared state | `workflow.py`, `hierarchy.py` |
| **Conditional edges** | Code decides the next step | blocked / out of scope / approval routes |
| **`Send` and reducers** | Start many branches in parallel and merge their results | copilots in parallel; **nested** `Send` in the company review |
| **Subgraphs and schemas** | A graph inside a graph, with its own input and output | each division team is a subgraph |
| **Checkpointer and `interrupt()`** | Pause for a human, resume later, even after a restart | approvals in both graphs |
| **Long-term memory** | Facts that survive sessions, approved by a human | action log; recurring patterns in the copilots |
| **Multi-agent systems** | Several agents with different roles and permissions | Section 5 |

---

## 5. Three multi-agent patterns

```mermaid
flowchart LR
    subgraph A["1 · Orchestrator-workers<br/>(Investigate)"]
        A1[route] --> A2["6 copilots<br/>in parallel"] --> A3["link causes<br/>+ verify"]
    end
    subgraph B["2 · Supervisor, agents as tools<br/>(Ask the supervisor)"]
        B1[supervisor] <--> B2["ask_* copilots<br/>get_health"]
    end
    subgraph C["3 · Hierarchical teams<br/>(Company review)"]
        C1[CEO] --> C2["4 division leads"] --> C3["16 department<br/>workers"]
    end
```

| | 1. Orchestrator-workers | 2. Supervisor | 3. Hierarchical teams |
|---|---|---|---|
| Question | one specific question | open conversation | "how is the whole company?" |
| Who decides the steps | the graph | the LLM | the graph, at two levels |
| Parallel | 6 copilots | no | 4 divisions × 16 departments |
| Works without a key | yes | no | yes |
| File | `workflow.py` | `agents.py` | `hierarchy.py` |

### The hierarchical company review

```mermaid
flowchart TD
    S((START)) --> CA["CEO assigns"]
    CA -- "Send x 4" --> DT
    subgraph DT["division team (subgraph, one per division)"]
        LA["lead assigns"] -- "Send x 3-5" --> DW["department worker<br/>code facts + own agent"]
        DW --> DL["division lead<br/>combines reports"]
    end
    DT --> CEO["CEO ranks priorities<br/>(safety first)"]
    CEO --> AP["approval ⏸ interrupt()"]
    AP --> SV[save actions] --> E((END))
    style AP fill:#FFF3D6,stroke:#C98A0B
```

- **Least privilege:** each business-function department agent only has tools for its **own** department (the HR agent cannot read marketing data).
- **Priorities are a code rule:** red departments, lowest score first, but **a red Health & Safety always comes first**. Result: Health & Safety, Marketing, Customer Service.
- **Reports flow up through reducers** (`operator.add`) at both levels.

---

## 6. Health score

Every KPI becomes a score from 0 to 100: **100 at the target, 0 at the floor**, a straight line in between. A department score is the average of its KPI scores, a division score the average of its departments, and company health the weighted average of the divisions. **Green ≥ 85, amber ≥ 65, red < 65.**

$$\text{score} = \begin{cases}100 & \text{at or better than target}\\ 0 & \text{at or worse than floor}\\ \dfrac{\text{value} - \text{floor}}{\text{target} - \text{floor}} \times 100 & \text{in between}\end{cases}$$

---

## 7. Early warnings

Ten trend rules, each reporting when it would **first** have fired. **37 of 37 planted trends found, 0 false alarms.**

| Rule | Example in October |
|---|---|
| W-MACHINE | M-05 in warning on day 25, critical on day 27 |
| W-SPARE | no spare SB-12-SET in **week 1**, a week before the breakdown |
| W-CUSTOMER | Fischer ≥ 2 % below budget three months in a row, flagged in **September** |
| W-PAYER, W-DSO | Fischer pays later every month; DSO rising three weeks |
| W-SUPPLIER | Folien KG fails every Monday |
| W-STOCK, W-PALLETS | P-B stock building up from week 2; Nordlog not returning pallets |
| W-FORECAST | Ben and Clara systematically off |
| **W-DEPT** (new) | any business-function KPI in the red, or falling two weeks in a row: 23 warnings across 9 departments, quiet on 7 healthy controls |

---

## 8. The cause map

**39 events and 6 chains**, every event checked against a copilot's own data. A chain is shown as verified only if every event passes.

**Specificity rule:** a question that names something specific (a machine, customer, supplier or item) only pulls in chains that match it. *"The M-05 breakdown on line 2"* does not pull in the week-3 scrap chain just because that was also on line 2. Lines and departments count as broad names.

---

## 9. The six copilots

| Copilot | Package | Highlights | Tests |
|---|---|---|---|
| Maintenance | `copilot` | sensor z-scores, RAG over manuals, investigation graph | 41 |
| Plan Adherence | `adherence` | volume and schedule compliance, root causes | 47 |
| OTIF | `otif` | customer and supplier OTIF, contract penalties | 50 |
| Sales Performance | `sales` | price-volume-mix, forecast accuracy | 60 |
| Finance & Logistics | `fincon` | DSO, EBIT, cost centres, stock, pallets | 9 |
| **Business Functions** (new) | `enterprise` | **department framework**: 9 departments as data, generic scores and warnings, one least-privilege agent per department | 18 |

**The department framework:** a department is described once (KPIs with target, floor and weekly values, notes, owner, playbook). Adding Legal or Sustainability Reporting means adding one entry, with no new code.

---

## 10. The dashboard

**Design idea: the andon signal tower** (the green / amber / red stack light on factory machines). The header shows company health and one tower per division; below it, every department with its status lamp. Green, amber and red are only used for status. Fonts are Barlow (industrial signage style, with system fallbacks).

| Page | What you see |
|---|---|
| Overview | andon header, department grid, health and division trend, 16 × 4 heatmap, urgent warnings, cause Sankey |
| **Departments** | any of the 16: score, KPI chart, notes, playbook, warnings |
| **Company review** | hierarchical review: org sunburst, CEO summary, priorities, approval, division reports |
| Early warnings | by area and severity, filter by division |
| Cause chains | chain cards with money effects, Sankey, timeline, evidence |
| Investigate / Approvals | ask a question, approve the proposed actions |
| Finance & controlling | EBIT bridge, cost centres, DSO, receivables, payment heatmap |
| Stock & pallets | coverage heatmap, stock value, pallet trend |
| Operations | machines, production, deliveries, sales |
| Ask the supervisor | chat (live mode) |
| Brief / Action log / Evaluation / About | one-page brief, approved actions, test results, MCP tools |

---

## 11. Architecture and folders

```mermaid
flowchart TB
    UI["app.py · 15 pages"] --> T
    subgraph T["tower/"]
        H["health.py"]
        W["warnings.py"]
        HI["hierarchy.py"]
        WF["workflow.py"]
        AG["agents.py"]
        CM["causal_map.py"]
        SP["specialists.py"]
        MC["mcp_client.py"]
    end
    SP --> S["specialists/: six copilots"]
    MC -. stdio .-> S
```

```
control-tower/
├── app.py                    # dashboard, 15 pages
├── tower/
│   ├── hierarchy.py          # company review: CEO → divisions → departments (NEW)
│   ├── workflow.py           # orchestrator graph
│   ├── agents.py             # supervisor with 9 tools
│   ├── health.py             # 16 departments, 4 divisions
│   ├── warnings.py           # 10 trend rules
│   ├── causal_map.py         # 39 events, 6 chains, specificity rule
│   ├── specialists.py        # bridge to the six copilots
│   ├── mcp_client.py         # MCP client for six servers
│   ├── charts.py, ui.py      # 17 charts, andon design
│   └── report.py, evaluation.py, schemas.py, prompts.py, ...
├── specialists/              # six copilots, each with data, agents, tests, MCP server
└── tests/                    # 47 tower tests
```

---

## 12. Security and human-in-the-loop

| Layer | Protects against |
|---|---|
| Input guard and middleware | prompt injection, runaway loops, invented numbers |
| Least-privilege tools | a department agent reading other departments |
| Code-verified cause map, specificity rule, `verify_answer` | invented or irrelevant links |
| Rule-based health, warnings and priorities | the AI deciding what is "red" |
| Read-only MCP servers | changes through other applications |
| `interrupt()` before every action | anything happening without a human |

---

## 13. Evaluation and tests

| Evaluation (demo mode) | Result |
|---|---|
| Routing, 15 questions | **15 of 15** |
| Right chain (or correctly none) | **15 of 15** |
| Status (answered, approval, out of scope, blocked) | **15 of 15** |
| Events verified | **39 of 39** |
| Early warnings | **37 of 37**, 0 false alarms |
| Health score | 95.2 → 83.9 → 73.0 → 63.3 |
| Company review | 4 divisions, 16 departments each once, safety first, only red priorities |
| Parallel vs sequential | **3.1×** faster (6 copilots, 0.3 s simulated per call) |

| Tests | |
|---|---|
| Control Tower | 47 |
| Maintenance / Plan Adherence / OTIF / Sales | 41 / 47 / 50 / 60 |
| Finance & Logistics / Business Functions | 9 / 18 |
| **Total** | **272** |

---

## 14. Bugs the project found in itself

1. **Wrong part in the OTIF data:** the strict cause-map check found a pump bearing where the spindle bearing set should be. Fixed; Lager AG's penalty changed from 87.00 € to 78.20 €.
2. **A planned stock-out that disappeared:** `planned or random()` replaced `0.0` with a random number. Fixed with `is None`, plus a regression test.
3. **A noisy warning rule:** fired on −0.2 % dips. Tightened to −2 %.
4. **Healthy controls that were not healthy:** two "quiet" KPIs in the new department data broke their own targets. Fixed the data, not the rules.
5. **Over-broad linking:** "M-05 on line 2" also pulled in the scrap chain. Fixed with the specificity rule.

Each was caught by verification or evaluation, which is the point of building them.

---

## 15. Honest limitations and next steps

- **Weights, targets and rules are settings.** They must be agreed with management before real use.
- **The cause map is hand-written.** Links are verified, but a person decides which links can exist. Next: propose new links automatically and verify them by code.
- **Synthetic data, one month.** Real use needs connections to ERP, MES, CRM and HR systems (MCP servers are the natural way).
- **Department data is weekly and hand-set.** The framework makes real feeds easy to add, one department at a time.
- **Live mode was only tested here with scripted fake models.** Run the AI evaluations once with your key; nested agents (CEO → leads → 16 departments) make many calls, so watch the cost display.
- **Next:** role-based access (each manager sees their division), daily automatic runs with alerts, what-if replays, and more departments (Legal, Sustainability Reporting) through the framework.
