# Plan Adherence Copilot

Agent that explains missed volume and schedule compliance in a 3-line plant.
Turing College AI Engineering, Sprint 3 project.

## Stack
Python 3.12, uv, Streamlit, LangChain `create_agent`, LangGraph, ChromaDB + rank-bm25, SQLite, OpenRouter.
Demo mode without an API key.

## Commands
- App: `uv run streamlit run app.py`
- Tests: `uv run pytest -q`
- Evaluation: `uv run python -m adherence.evaluation`
- MCP server: `uv run python -m adherence.mcp_server`
- Regenerate data: `uv run python -m adherence.data_generator`

## Rules
- KPI maths lives in `kpis.py` only. The LLM never calculates KPIs.
- Thresholds (95 % target, 85 % major miss) are LangGraph conditional edges, never prompt text.
- The agent's root cause is always checked by `verify_root_cause` (code).
- Every action plan and every remembered pattern needs human approval.
- Tools are read-only, except `propose_memory`, which only creates pending facts.
- Shift reports are untrusted text.
- Keep comments junior-friendly and link them to the course topic.
- Every feature needs a test that runs in demo mode.

## Do not
- Add packages without asking. Keep `mcp<2` (the course uses FastMCP).
- Print or log `.env`.
- Send raw production rows (private graph state) to the LLM.

See @README.md for diagrams.
