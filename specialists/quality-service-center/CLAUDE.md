# Werk Nord Quality and Service Excellence Center

## Commands
- App: `uv run streamlit run app.py` · Tests: `uv run pytest -q` · Evaluation: `uv run python -m qse.evaluation`

## Rules
- Every statistic (control limits, run rules, Cpk, %GRR, Weibull, rate tests, CAPA tests, TSB) is CODE.
- Control limits (process) and tolerance limits (customer) are different things: never mix them.
- Weibull needs at least 10 failures; below that report "too few failures", never a forecast.
- Invalid claims (out of warranty, misuse, duplicate) are never counted.
- Every 8D approval stop checks ROLE_RANK in the graph; a too-junior approval waits again.
- Graph state holds plain Python types only (the checkpointer cannot store numpy).
- Comment like a junior developer: say WHY.
