# Guide: run the tower with real AI agents (live mode)

Everything is tested in demo mode (rules and code). Live mode adds real language models for routing, answers,
briefs and the chat. This is the most valuable next step for the project.

## 1. Get a key
Create an account at OpenRouter (openrouter.ai), add a small credit, and create an API key.

## 2. Add it to `.env` (never commit this file)
```
OPENROUTER_API_KEY=sk-or-...
```
The models are set in `tower/config.py` (a cheap model for routing, a stronger one for answers). Check current prices on OpenRouter.

## 3. Run the evaluation
```bash
uv run python -m tower.evaluation
```
It answers every test question with real agents and compares routing, chains and status with the expected results.

## 4. Record the results in the README
Write down routing accuracy, chains found, the number of wrong numbers removed by the number check, the average time per
question and the total cost (the app shows the cost in the sidebar). Compare them with demo mode.

## 5. What to watch for
- The LLM may pick extra specialists: code only accepts valid names, but check the routing column.
- The number check removes invented numbers: count how often it had to.
- Start with a few questions to keep the cost low.
