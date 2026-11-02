# 💶 Finance & Logistics Copilot

The fifth Werk Nord copilot, built for the Control Tower. It covers four areas, all computed in code:

| Area | Measures | Rule |
|---|---|---|
| Finance | open receivables, overdue %, **DSO**, late payers | DSO target 40 days, overdue ≤ 5 % |
| Controlling | cost centres vs budget, simple P&L, **EBIT** | cost centre > 5 % over budget = explain |
| Stock | coverage in weeks, value, excess value | stock-out, risk (< lead time), excess (> 8 weeks), spare below minimum |
| Pallets | exchange pallets owed by each carrier | more than 40 open = claim |

## October 2026 in numbers

- **DSO** rose every week: 34.0 → 37.5 → 38.1 → 39.5 days. Overdue share 4.2 % → **17.6 %**.
- **Becker** blocked about 146,000 EUR of invoices (dispute about the short P-E deliveries). **Fischer** pays later every month: +2, +8, +15, +22 days.
- **EBIT** 29,845 EUR vs budget 86,783 EUR (**−65.6 %**): revenue −38,306 EUR and cost centres +35,870 EUR (maintenance +38 %, logistics +14 %, L3 +9 %).
- **Stock:** P-E stock-out (week 2), no spare SB-12-SET (weeks 1-2), C-12 almost gone (week 3), excess P-B (9.1 weeks) and P-G (8.5 weeks) in week 4.
- **Pallets:** Nordlog owes 58 pallets (limit 40) after the A7 closure.

The rules find all 11 planted stories and nothing else (`tests/test_analytics.py`).

## Simplifications

Material cost is a flat 45 % of revenue; October revenue is taken from the Sales copilot. The pallet value is a setting (`PALLET_VALUE_EUR`, default 15), so set it to your real exchange value. This copilot has no RAG and no own LangGraph workflow: the Control Tower orchestrates it.

## Commands

`uv run pytest -q` (9 tests) · `uv run python -m fincon.mcp_server` · `uv run python -m fincon.data_generator`
