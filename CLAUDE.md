# Werk Nord Control Tower

Multi-agent control tower over four copilots (Maintenance, Plan Adherence, OTIF, Sales).
Turing College AI Engineering, Sprint 3 capstone.

## Layout
- `tower/`: the control tower (orchestrator graph, supervisor agent, cause map, MCP client)
- `specialists/<name>/`: the four projects, used UNCHANGED as packages (copilot, adherence, otif, sales)

## Commands
- App: `uv run streamlit run app.py`
- Tower tests: `uv run pytest -q`
- One specialist's tests: `cd specialists/otif-copilot && uv run pytest -q`
- Evaluation: `uv run python -m tower.evaluation`

## Rules
- The tower never recomputes a specialist's numbers: it calls the specialist's own functions.
- A cross-project link is only shown if every event passes its check in `causal_map.py`.
- `route` may ADD specialists via the LLM, but never drop ones the cause map requires.
- `verify_answer` removes any chain id the code did not verify.
- Actions are only logged after human approval.
- Do not change specialist code from the tower; fix it in the specialist and rerun its tests.

## Do not
- Add packages without asking. Keep `mcp<2` (course uses FastMCP).
- Print or log `.env`.

See @README.md for diagrams.
