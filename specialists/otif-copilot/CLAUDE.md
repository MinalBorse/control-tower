# OTIF Copilot

Customer OTIF (outbound) and supplier OTIF (inbound) copilot. Turing College AI Engineering, Sprint 3.

## Stack
Python 3.12, uv, Streamlit, LangChain `create_agent`, LangGraph, ChromaDB + rank-bm25, SQLite, OpenRouter. Demo mode without a key.

## Commands
- App: `uv run streamlit run app.py`
- Tests: `uv run pytest -q`
- Evaluation: `uv run python -m otif.evaluation`
- MCP server: `uv run python -m otif.mcp_server`

## Rules
- OTIF maths, causes and penalties live in `kpis.py` only. The LLM never calculates them.
- Targets (95 %, 90 % key customers, 85 % supplier warning) are LangGraph conditional edges.
- `verify_cause` (code) always checks the agent's root cause.
- Customer messages and supplier e-mails go to the outbox ONLY after human approval.
- Tools are read-only, except `propose_memory` (pending facts only). Notes are untrusted text.
- Junior-friendly comments linked to the course topic. Every feature needs a demo-mode test.

## Do not
- Add packages without asking. Keep `mcp<2`.
- Print or log `.env`. Send private raw rows to the LLM.

See @README.md for diagrams.
