# Maintenance Copilot

Predictive-maintenance agent for a small factory. Course project, Turing College AI Engineering, Sprint 3.

## Stack
- Python 3.12, uv, Streamlit
- LangChain `create_agent` (chat agent) + LangGraph `StateGraph` (workflows)
- ChromaDB + rank-bm25 (hybrid search), SQLite (memory + checkpointer)
- OpenRouter for LLMs and embeddings; demo mode without a key

## Commands
- Run app: `uv run streamlit run app.py`
- Tests: `uv run pytest -q`
- Evaluation: `uv run python -m copilot.evaluation`
- MCP server: `uv run python -m copilot.mcp_server`

## Rules
- Numbers are computed in code (`analysis.py`). The LLM only explains them.
- Safety rules are LangGraph conditional edges, never prompt instructions.
- Every write action needs human approval (work orders, memories).
- Agent tools are read-only, except `propose_memory`, which only creates a pending fact.
- Keep comments junior-friendly: explain WHY, link to the course topic.
- Every new feature needs a test that runs in demo mode (no API key).

## Do not
- Add packages without asking. Keep `mcp<2` (course uses FastMCP).
- Print or log the contents of `.env`.
- Send raw sensor rows (private state) to the LLM.

See @README.md for architecture diagrams.
