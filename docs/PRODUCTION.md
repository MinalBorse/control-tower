# Guide: production readiness

Step-by-step guides: [LIVE_MODE.md](LIVE_MODE.md) · [SIGN_IN.md](SIGN_IN.md) · [DEPLOYMENT.md](DEPLOYMENT.md) · [VOICE.md](VOICE.md) · [SHARED_CORE.md](SHARED_CORE.md)

## 1. Live mode (most important next step)
Put `OPENROUTER_API_KEY=...` in `.env`, then run each evaluation, for example
`uv run python -m tower.evaluation`. Compare demo (rules) with live (agents) and note accuracy, speed and cost in the README.

## 2. Tracing with LangSmith
Add to `.env`:
```
LANGSMITH_TRACING=true
LANGSMITH_API_KEY=...
LANGSMITH_PROJECT=werk-nord-control-tower
```
LangChain and LangGraph send every agent step, tool call and token count automatically; no code change is needed.

## 3. Real sign-in
The role picker is SIMULATED. For real use, put the app behind the company's single sign-on (for example an identity
provider via OpenID Connect in a reverse proxy) and map the user's group to the roles in `config.ROLE_RANK`.
Never trust a role chosen in the browser.

## 4. Deployment
- Demo mode needs no key, so a public demo costs nothing in AI calls.
- Docker: `docker build -t tower . && docker run -p 8501:8501 tower` (pass keys with `-e`, never bake them into the image).
- Streamlit Community Cloud works for the smaller copilots; check its current limits for the full tower (11 projects).

## 5. Data and storage
Replace the generated CSV files with real exports one copilot at a time (each `data_generator.load()` is the single
place to change), and move SQLite and the in-memory Store to a persistent database for several users.
