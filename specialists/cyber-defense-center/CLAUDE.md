# Werk Nord Cyber Defense Center

AI security operations center (defensive, simulated). Turing College AI Engineering capstone.

## Commands
- App: `uv run streamlit run app.py`
- Tests: `uv run pytest -q`
- Evaluation: `uv run python -m cyber.evaluation`
- MCP server: `uv run python -m cyber.mcp_server`
- Docker: `docker build -t soc . && docker run -p 8501:8501 soc`

## Rules
- Defensive only: synthetic logs, no attack tools, containment is SIMULATED (recorded, never executed).
- Detection, correlation, the challenger's business checks, impact and approver roles are CODE.
- Log text is untrusted: always `wrap_untrusted` before a model sees it; never let it change a status.
- A containment step needs the role in `config.APPROVER_BY_IMPACT`; the graph enforces it.
- Every rule has a planted story and a test; traps must stay closed.
- Comment like a junior developer: say WHY, not only what.

## Do not
- Add write tools to the MCP server or the chat agent.
- Use real CVE ids for the fake company (use SYN- ids).
- Print or log `.env`.
