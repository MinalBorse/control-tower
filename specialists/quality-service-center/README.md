# 🎯 Werk Nord Quality and Service Excellence Center

**What it does:** it follows a defect from the machine that made it, to the customer who suffers it, to the design change that removes it, and shows what it costs at every step. Release 1 and Release 2 in one project.

**Who uses it, and how:**

| Who | Uses it to |
|---|---|
| **Quality engineer** | watch control charts and Cpk, check gauges, start 8D investigations, approve containment |
| **Quality manager** | sign off root causes, track CAPA effectiveness and the cost of poor quality |
| **Engineering lead** | assess the impact of design changes and approve them |
| **Plant manager** | approve recalls and warranty reserves |
| **Service manager** | plan technicians, forecast spare parts, hear the voice of the customer |

> **The one rule of this project**
> Statistics are code: control limits, run rules, Cpk, gauge R&R, Weibull, significance tests. Agents walk the 8D and write the text. A person with the right role approves every decision.

---

## Contents

1. [Quick start](#1-quick-start)
2. [The defect journey (the planted story)](#2-the-defect-journey-the-planted-story)
3. [Architecture](#3-architecture)
4. [SPC, run rules and Cpk](#4-spc-run-rules-and-cpk)
5. [Gauge R&R](#5-gauge-rr)
6. [Warranty and Weibull](#6-warranty-and-weibull)
7. [Traceability and recall scope](#7-traceability-and-recall-scope)
8. [The 8D swarm](#8-the-8d-swarm)
9. [Service: technician optimisation and spare parts](#9-service-technician-optimisation-and-spare-parts)
10. [Release 2 features](#10-release-2-features)
11. [Cost of poor quality](#11-cost-of-poor-quality)
12. [The dashboard](#12-the-dashboard)
13. [Course concepts and design decisions](#13-course-concepts-and-design-decisions)
14. [Evaluation, tests and bugs found](#14-evaluation-tests-and-bugs-found)
15. [Honest limitations](#15-honest-limitations)

---

## 1. Quick start

```bash
uv sync
cp .env.example .env            # optional: OPENROUTER_API_KEY for AI-written 8D text and the chat
uv run streamlit run app.py
```

Use a folder path without spaces on Windows (`D:\AIapp\quality-service-center`).

| Command | What it does |
|---|---|
| `uv run streamlit run app.py` | Start the app (17 pages) |
| `uv run pytest -q` | 24 tests, demo mode, no cost |
| `uv run python -m qse.evaluation` | 14 checks against the planted stories |
| `uv run python -m qse.mcp_server` | Read-only MCP server (the link to the Control Tower) |
| `docker build -t qse . && docker run -p 8501:8501 qse` | Run in Docker |

**Demo:** SPC (see the drift on day 36) → Traceability (450 units, not 1,800) → 8D investigations (QC-01: approve as quality engineer, get refused, then plant manager, quality manager, engineering lead) → Service planning (the route map) → Evaluation.

---

## 2. The defect journey (the planted story)

```mermaid
flowchart LR
    A["Day 35: cutting insert<br/>on L2 starts to wear"] --> B["Day 36: SPC run rule<br/>fires (14 days early)"]
    B --> C["Day 40-49: Cpk 0.95<br/>(minimum 1.33)"]
    C --> D["Day 50: first part<br/>out of tolerance"]
    D --> E["Months later:<br/>oil leaks in the field"]
    E --> F["Weibull: 387 more<br/>failures expected"]
    F --> G["Traceability: 450 units<br/>at 10 customers"]
    G --> H["8D: root cause proven,<br/>tool-change interval"]
    H --> I["Design change +<br/>technician visits"]
```

| Story | What happens |
|---|---|
| **Q1** | worn insert on line L2 (the same insert as in the Plan Adherence project) → drift → field leaks |
| **Q2** | seal batch NS-0917 from Nordic Seals leaks → supplier recovery |
| **Q3** | the North service region is overloaded → SLA breaches |
| **G1 trap** | the L1 shaft gauge is bad (80 % GRR): it *looks* like a process problem |
| **O1 trap** | one dropped part on day 12: a single special cause, not a trend |
| **W1–W3 traps** | a claim outside warranty, a misuse claim, a duplicate claim |

---

## 3. Architecture

```mermaid
flowchart TB
    DG["data_generator.py<br/>measurements, gauges, batches,<br/>units, claims, jobs, notes"] --> SPC["spc.py<br/>X-bar/R, run rules, Cpk, GRR"]
    DG --> REL["reliability.py<br/>claim validation, Weibull, CoPQ"]
    DG --> TR["traceability.py<br/>genealogy graph, recall, change impact"]
    DG --> SV["service.py<br/>MILP scheduling, Croston, TSB"]
    DG --> R2["release2.py<br/>vision, VoC, FMEA, CAPA, audit"]
    SPC --> WF["workflow.py<br/>8D swarm + challenger + 3 approvals"]
    REL --> WF
    TR --> WF
    R2 --> WF
    WF <--> MEM["memory_store.py<br/>LangGraph Store"]
    WF --> UI["app.py<br/>17 pages, 30 charts"]
    SPC --> UI
    SV --> UI
    AG["agents.py<br/>assistant, trim_messages"] --> UI
    MCP["mcp_server.py<br/>to the Control Tower"] --> SPC
```

```
quality-service-center/
├── app.py
├── qse/
│   ├── spc.py            # control charts, run rules, outliers, capability, gauge R&R
│   ├── reliability.py    # claim validation, Weibull fit and forecast, cost of poor quality
│   ├── traceability.py   # batch -> serial -> customer graph, recall scope, supplier recovery, change impact
│   ├── service.py        # technician scheduling (MILP), Croston and TSB spare-parts forecasts
│   ├── release2.py       # vision inspection, voice of the customer, FMEA auto-update, CAPA test, audit
│   ├── workflow.py       # the 8D swarm with the challenger and three approval stops
│   ├── agents.py, memory_store.py, charts.py, evaluation.py, mcp_server.py, data_generator.py
│   └── llm.py, middleware.py, security.py, memory.py, checkpoints.py, config.py
└── tests/                # 24 tests
```

---

## 4. SPC, run rules and Cpk

**X-bar / R chart.** Every subgroup is 5 parts measured together. Control limits come from a stable reference period (days 0–29):

$$\text{UCL / LCL} = \bar{\bar{x}} \pm A_2 \bar{R}, \qquad A_2 = 0.577 \text{ for } n = 5$$

**Control limits describe the process; tolerance limits describe what the customer needs.** The chart shows both, because mixing them up is a classic mistake.

| Run rule | Catches |
|---|---|
| R1: 1 point beyond 3σ | a sudden change, or one bad measurement |
| R2: 7 points in a row on one side | a shifted mean |
| R3: 6 points steadily rising or falling | a trend such as tool wear |
| R5: 2 of 3 points beyond 2σ | an early shift |

**Result:** the first trend signal on **day 36**, the first part out of tolerance on **day 50**: **14 days of warning**.

$$C_{pk} = \frac{\min(USL - \mu,\; \mu - LSL)}{3\sigma}$$

| Days | 0–9 | 10–19 | 20–29 | 30–39 | **40–49** | 50–59 |
|---|---|---|---|---|---|---|
| Cpk | 2.11 | 1.55 | 2.00 | 1.70 | **0.95** | 1.27 |

---

## 5. Gauge R&R

Is the variation in the **parts** or in the **measuring**? Variance components from a 10 parts × 3 operators × 3 trials study:

$$\%GRR = \frac{\sigma_{\text{measurement}}}{\sigma_{\text{total}}} \times 100 \qquad (< 10\% \text{ good},\; > 30\% \text{ not acceptable})$$

| Gauge | Repeatability | Reproducibility | %GRR | Verdict |
|---|---|---|---|---|
| L2 bore gauge | 7.7 % | 1.5 % | **7.8 %** | acceptable |
| L1 shaft gauge | 70.5 % | 37.7 % | **80.0 %** | **not acceptable**: trap G1 |

**Design decision:** the 8D graph checks the gauge *before* starting an 8D, so a bad gauge never leads to a "process fix".

---

## 6. Warranty and Weibull

**Claim validation first:** 66 valid claims; 3 rejected (out of warranty, misuse, duplicate).

$$F(t) = 1 - e^{-(t/\eta)^\beta} \qquad \beta > 1 = \text{wear-out}$$

Fitted with **median rank regression** (Benard's ranks, N = all units incl. survivors).

| Population | Units | Failures | β | η (days) | Failed by day 365 | More failures | Reserve |
|---|---|---|---|---|---|---|---|
| Worn-tool housings | 480 | 40 | **2.10** | 250 | 89 % | **387** | **251,550 €** |
| Seal batch NS-0917 | 240 | 21 | 1.28 | 673 | 37 % | 67 | 43,550 € |
| Other units | 1,080 | 5 | – | – | – | – | *too few failures for a reliable fit* |

---

## 7. Traceability and recall scope

```mermaid
flowchart LR
    S["SPC: trend from day 36"] --> B["suspect batches<br/>B-L2-036 ... B-L2-050"]
    B --> U["450 serial numbers"]
    U --> C["10 customers"]
    C --> R["recall: 99,000 €<br/>instead of 396,000 €"]
```

- **Recall:** 450 units instead of all 1,800 (220 € per visit, an assumption).
- **Supplier recovery:** 21 seal claims from batch NS-0917 → **13,650 €** claimable from Nordic Seals.
- **Engineering change impact:** which units, open service jobs and suppliers a design change touches.

---

## 8. The 8D swarm

```mermaid
flowchart TD
    S((START)) --> D1["D1 team"]
    D1 --> D2["D2 problem (is / is-not)"]
    D2 -->|"bad gauge / single point"| CH
    D2 -->|"real problem"| D3["D3 containment / recall"]
    D3 --> AP1["⏸ approval<br/>plant manager (recall)"]
    AP1 --> D4["D4 root cause<br/>rate test + 5 whys + fishbone"]
    D4 --> CH{"challenger:<br/>proven?"}
    CH -->|"not a process problem"| NP["close, remember"] --> E1((END))
    CH -->|"not proven"| D2
    CH -->|proven| AP2["⏸ approval<br/>quality manager (root cause)"]
    AP2 --> D5["D5 corrective action"] --> D6["D6 verify (CAPA test)"] --> D7["D7 prevent<br/>FMEA + design change + Weibull"]
    D7 --> AP3["⏸ approval<br/>engineering lead"]
    AP3 --> D8["D8 close, lesson to memory"] --> E2((END))
    style AP1 fill:#FFF3D6,stroke:#C98A0B
    style AP2 fill:#FFF3D6,stroke:#C98A0B
    style AP3 fill:#FFF3D6,stroke:#C98A0B
```

- **The swarm:** each discipline hands off to the next with `Command(goto=...)`. D2 can send a case straight to the challenger when the data says it isn't a process problem.
- **The challenger:** a root cause counts as **proven** only if the failure rate in the suspect group is ≥ 5× higher **and** a two-proportion test gives p < 0.05. For QC-01: 40 of 480 vs 0 elsewhere.
- **Three approval stops in one run**, each checked against the role; a too-junior approval waits again.
- **Results:** QC-03 (bad gauge) and QC-04 (dropped part) close without an 8D. QC-01 completes all eight disciplines.

---

## 9. Service: technician optimisation and spare parts

**Technician scheduling (MILP):** assign 25 jobs to 8 technicians, respecting skills and weekly hours, minimising travel cost with a big penalty for each job left undone.

| Plan | SLA breaches | Travel cost |
|---|---|---|
| Each region on its own | 3 | 7,362 € |
| **Optimised across regions** | **1** | 9,300 € |

The optimiser lends technicians to the overloaded North region: 1,938 € more travel prevents 2 SLA breaches.

**Spare parts:** intermittent demand needs special methods.

| Part | Zero months | Average | Croston | **TSB** | Last 3 months |
|---|---|---|---|---|---|
| DISPLAY-UNIT | 10 | 0.33 | 1.54 ❌ | **0.23** | 0.00 |
| HOUSING-PE | 4 | 7.67 | 11.95 | **12.23** | 20.00 |

Croston ignores a long run of zero months at the end; TSB updates the chance of demand every month.

---

## 10. Release 2 features

| Feature | How | Result |
|---|---|---|
| **Vision inspection** | synthetic 24×24 images (ok, scratch, burr, crack); logistic regression; below 80 % confidence → a person | 100 % right on 60 new parts, 2 sent to a person; with noisier images more go to a person (tested) |
| **Voice of the customer** | TF-IDF + K-means on 70 service notes, filler words removed | cluster purity **1.0** against the true topics |
| **FMEA auto-update** | occurrence rating recalculated from the real field failure rate | bore leak RPN **64 → 192**, now the top risk |
| **CAPA effectiveness** | two-proportion z-test, before vs after | only the tool-change interval is proven (9.2 % → 0.6 %, p < 0.0001) |
| **Engineering change management** | impact analysis on the traceability graph, approval by the engineering lead | ECR-301, ECR-302 |
| **Audit readiness** | ISO 9001 requirements (our own short summaries) mapped to the evidence produced | 7 clauses |
| **Spare-parts forecasting** | Croston and TSB | see section 9 |
| **Control Tower link** | read-only MCP server (`MCP_TRANSPORT=stdio`), like the other specialists | 3 tools |

---

## 11. Cost of poor quality

$$\text{CoPQ} = \text{prevention} + \text{appraisal} + \text{internal failure} + \text{external failure}$$

| Month | Total | Share at the customer |
|---|---|---|
| July | 22,000 € | 13.6 % |
| October | **45,900 €** | **45.8 %** |

Failures moved from inside the plant to the customer: the most expensive place to find them.

---

## 12. The dashboard

**Design: a precision lab.** White paper, graphite ink, one indigo accent, a monospace font for measurements. Red, amber and green are reserved for quality status.

| Page | Main charts |
|---|---|
| Overview | X-bar chart, Cpk trend, CoPQ, Weibull plot, Pareto |
| SPC | **X-bar chart with run rules and tolerance**, range chart, capability histogram, Cpk |
| Gauge R&R | repeatability vs reproducibility, operator boxes |
| Warranty | **Weibull probability plot**, failure forecast, reserve, claims heatmap, validation |
| Traceability | **batch → customer Sankey**, map of affected customers, recall cost comparison |
| 8D | progress board, every discipline's result, **fishbone diagram** |
| Service | **technician route map**, utilisation, SLA comparison |
| Spare parts | average vs Croston vs TSB |
| Cost of poor quality | monthly stack, pyramid |
| Vision | image gallery, confidence histogram |
| Voice of the customer | topic clusters |
| FMEA & CAPA | RPN design vs field, before / after |

**30 charts** (28 in `charts.py` plus the board and fishbone views). Sign-in is simulated with a role picker.

---

## 13. Course concepts and design decisions

| Concept | Where | Why |
|---|---|---|
| **Swarm / handoffs** | 8D disciplines return `Command(goto=...)` | D2 can route a case straight to the challenger |
| **Challenger** | proven = rate ratio ≥ 5 and p < 0.05 | "plausible" is not "proven" |
| **`interrupt()` with roles, several stops** | one `approval` node, the stage decides the role | containment, root cause and design change need different people |
| **Checkpointer** | `SqliteSaver` | an 8D can wait days between approvals |
| **LangGraph Store** | past quality cases, searched by meaning | "measurements look unstable, maybe the instrument" finds the gauge lesson |
| **Reducers** | each discipline adds its step | a complete, ordered 8D record |
| **`create_agent`, middleware, `trim_messages`** | the assistant | safe, affordable chat |
| **Structured output, prompts** | live-mode D2 rewrite and D4 fishbone | the facts stay from code |
| **MCP** | read-only server for the Control Tower | share without giving write access |
| **Beyond the course** | SPC, gauge R&R, Weibull, MILP, TSB, logistic regression, TF-IDF + K-means, z-tests | real quality-engineering methods |

| Decision | Why |
|---|---|
| Check the gauge before an 8D | a bad gauge looks exactly like a bad process |
| Minimum 10 failures for Weibull | a fit on 5 failures predicted 301 more: meaningless |
| Validate claims before counting | misuse and duplicates would inflate the reserve |
| An exact optimiser for technicians | it found the cross-region lending a region-by-region plan misses |
| TSB instead of only Croston | spare parts that become obsolete must not be overstocked |

---

## 14. Evaluation, tests and bugs found

**14 of 14** evaluation checks pass (`python -m qse.evaluation`), and **24 tests** pass.

**Bugs and weak spots the checks found while building:**

1. **The planted tool wear was too gentle:** Cpk only fell to 1.29 and no part left the tolerance. The drift was made realistic.
2. **Chance 3-sigma alarms:** a 3σ rule fires by chance about 0.27 % of the time, so other subgroups looked like outliers. The measurements got their own seed, and the planted outlier was made realistic (one deformed part only moves a 5-part average a little).
3. **A Weibull fit on 5 failures** predicted 301 more. Now at least 10 failures are required.
4. **The vision model was right 92 % of the time but rarely confident,** so most parts went to a person. More training images fixed it.
5. **Voice-of-the-customer clusters were muddled** (purity 0.57) because filler words appeared in every topic. Removing them: purity 1.0.
6. **Croston overforecast an obsolete part** (1.54 a month after 10 zero months). TSB added, with a regression test.

---

## 15. Honest limitations

- **Synthetic data:** one characteristic, one line, 1,800 units, 60 days. Real SPC watches hundreds of characteristics.
- **Simplified methods:** gauge R&R uses simplified variance components (not the full ANOVA method), and Weibull ignores the exact censoring of each surviving unit.
- **Vision on synthetic images:** real photos need a convolutional network and a labelled dataset.
- **ISO 9001 and IATF 16949:** our own short summaries; check the standards themselves for audits.
- **All money figures are assumptions** in `config.py`.
- **Live LLM mode was only tested with scripted fake models.** Run the evaluation with your key.
