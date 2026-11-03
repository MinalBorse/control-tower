# ⚙️ Werk Nord Process Suite

The eleventh Werk Nord copilot: five processes no other copilot covered. All maths is code; the Control Tower's agents explain.

| Process | Method | October result |
|---|---|---|
| **Procure-to-pay** | three-way match: PO vs goods receipt vs invoice, duplicates, e-invoice format | 5 invoices blocked: a **duplicate** Lager AG invoice (15,360 EUR), Folien KG +6 %, Kontakt billed 500 C-12 too many, 2 PDFs; a +1.5 % price inside the tolerance passes (trap) |
| **S&OP** | demand vs capacity per line and month (overload above 95 %) | L3 overloaded in **January only** (108 %) |
| **Production scheduling** | group jobs by product family in order of the earliest due day | changeovers **13 → 3** (20 hours saved), late jobs 8 → 6 |
| **Service desk** | which tickets an agent can resolve from data, which need approval, which need a person | **48 %** by the agent; cost 2,800 → 1,600 EUR |
| **People analytics** | logistic regression on last year's leavers | the **L3 night shift** has by far the highest attrition risk (0.28 vs 0.03) |

People analytics is a conversation starter for managers, never a decision about a person (GDPR; employment AI is high-risk under the EU AI Act). The MCP server only shares team averages, never individuals (tested).

`uv run pytest -q` (3 tests) · `uv run python -m procs.mcp_server`
