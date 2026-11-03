# Werk Nord Supply Chain Risk and Sustainability Tower

## Commands
- App: `uv run streamlit run app.py`  ·  Tests: `uv run pytest -q`  ·  Evaluation: `uv run python -m scrt.evaluation`

## Rules
- News only counts when fresh, resolved to OUR supplier (name AND country) and confirmed by a 2nd source.
- Scores, TTS/TTR, emissions, LkSG levels and the optimizer are CODE; the LLM only writes and chooses handoffs.
- Data errors are FLAGGED, never silently fixed (see the PolyChem unit check).
- Every report sentence needs a citation that the auditor can re-compute.
- Graph state must hold plain Python types (no numpy) because of the checkpointer.
- Mandatory actions (sanctions, LkSG) are always in the optimizer's solution.
- Comment like a junior developer: say WHY.
