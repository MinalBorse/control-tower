# Sales Performance Copilot

Sales variance (price-volume-mix) and sales forecast accuracy. Turing College AI Engineering, Sprint 3.

## Stack
Python 3.12, uv, Streamlit + Plotly, LangChain `create_agent`, LangGraph, ChromaDB + rank-bm25, SQLite, OpenRouter.
Demo mode without a key.

## Commands
- App: `uv run streamlit run app.py`
- Tests: `uv run pytest -q`
- Evaluation: `uv run python -m sales.evaluation`
- MCP server: `uv run python -m sales.mcp_server`

## Rules
- All maths (PVM, WAPE, bias, correction factor) lives in `analytics.py`. The LLM never calculates.
- Price + volume + mix must always equal actual − budget (tested).
- Thresholds (5 % and 5,000 EUR, 15 %, ±10 % bias, 20 % WAPE) are LangGraph conditional edges.
- `verify` (code) always checks the agent's finding.
- Commentaries and coaching notes enter the report ONLY after human approval.
- All charts live in `charts.py`; every chart has a test.
- Junior-friendly comments; every feature needs a demo-mode test.

## Do not
- Add packages without asking. Keep `mcp<2`. Print or log `.env`.

See @README.md for diagrams.
