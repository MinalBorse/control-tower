"""
config.py
=========
All settings for the Maintenance Copilot live in ONE place.

Why one file?
- If you want to change a model name or a threshold, you only look here.
- Other files import from here, so nothing is "hard-coded" in many places.

Values can come from the `.env` file (see `.env.example`).
If a value is missing in `.env`, we use the default written below.
"""

import os
from pathlib import Path

from dotenv import load_dotenv

# Read the .env file (if it exists) and put its values into os.environ.
# The API key lives in .env and .env is in .gitignore, so it never goes to GitHub.
load_dotenv()

# ---------------------------------------------------------------------------
# 1. Folders and files
# ---------------------------------------------------------------------------

# The project root is the folder ABOVE this "copilot" package folder.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATA_DIR = PROJECT_ROOT / "data"              # sensor data + machine manuals
MANUALS_DIR = DATA_DIR / "manuals"            # markdown manuals (our RAG knowledge base)
# databases created at runtime (tests point this to a temporary folder)
STORAGE_DIR = Path(os.getenv("COPILOT_STORAGE_DIR", str(PROJECT_ROOT / "storage")))

SENSOR_CSV = DATA_DIR / "sensors.csv"         # generated sensor readings
GROUND_TRUTH_CSV = DATA_DIR / "ground_truth.csv"  # the "answer key" for evaluation

MEMORY_DB = STORAGE_DIR / "memory.db"         # long-term memory (our own SQL tables)
CHECKPOINT_DB = STORAGE_DIR / "checkpoints.db"  # LangGraph checkpointer (short-term memory)
CHROMA_DIR = STORAGE_DIR / "chroma"           # vector database files

# Make sure the storage folder exists before anyone tries to write into it.
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------------------
# 2. LLM settings (OpenRouter, like in the course)
# ---------------------------------------------------------------------------

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

# Two models = "dynamic model choice" (Sprint 3, Current Technologies):
# - a CHEAP model for simple, routine steps
# - a STRONG model for hard reasoning (diagnosis)
# Copy exact slugs from https://openrouter.ai/models, model names change often.
CHEAP_MODEL = os.getenv("CHEAP_MODEL", "openai/gpt-6-luna")
STRONG_MODEL = os.getenv("STRONG_MODEL", "anthropic/claude-sonnet-5.5")

# Embedding model for the vector database (Sprint 2, RAG).
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "qwen/qwen3-embedding-8b")

# Reasoning effort (Sprint 1, LLM settings): how hard the model "thinks".
# OpenRouter accepts: minimal / low / medium / high / xhigh
CHEAP_REASONING_EFFORT = os.getenv("CHEAP_REASONING_EFFORT", "low")
STRONG_REASONING_EFFORT = os.getenv("STRONG_REASONING_EFFORT", "medium")

# Temperature (Sprint 1). Low = more consistent answers.
# Note: some newer models ignore temperature. OpenRouter then silently drops it.
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.2"))

# ---------------------------------------------------------------------------
# 3. Demo mode
# ---------------------------------------------------------------------------
# If there is NO API key, the app still works in "demo mode":
# - all code-based parts run normally (analysis, graph, search, evaluation)
# - the LLM parts use simple rule-based fallbacks instead
# This makes the project easy to try and easy to test.
DEMO_MODE = OPENROUTER_API_KEY.strip() == ""

# ---------------------------------------------------------------------------
# 4. Sensor analysis thresholds (used by CODE, never by the LLM)
# ---------------------------------------------------------------------------

BASELINE_DAYS = 7          # the first 7 days are "normal behaviour" for each machine
RECENT_HOURS = 24          # we compare the last 24 hours against the baseline
TREND_HOURS = 72           # the trend (slope) is calculated over the last 72 hours

WARNING_Z = 3.0            # z-score at or above this -> "warning"
CRITICAL_Z = 6.0           # z-score at or above this -> "critical"

# ---------------------------------------------------------------------------
# 5. Agent safety limits (Sprint 3, "runaway loops")
# ---------------------------------------------------------------------------

MAX_TOOL_CALLS_PER_RUN = 8      # stop the agent after this many tool calls in one answer
MAX_MODEL_CALLS_PER_RUN = 10    # stop after this many LLM calls in one answer
LOOP_REPEAT_LIMIT = 3           # the same tool + same input 3 times = "doom loop"
MAX_USER_INPUT_CHARS = 2000     # input validation (Sprint 1 security guard)

# ---------------------------------------------------------------------------
# 6. Retrieval settings (Sprint 2, RAG)
# ---------------------------------------------------------------------------

CHUNK_SIZE = 600           # characters per chunk
CHUNK_OVERLAP = 100        # characters shared between neighbouring chunks
TOP_K = 4                  # how many chunks we return per search

# ---------------------------------------------------------------------------
# 7. LangSmith (Sprint 3 Part 1, tracing)
# ---------------------------------------------------------------------------
# LangSmith tracing turns on automatically when these env variables are set:
#   LANGSMITH_TRACING=true
#   LANGSMITH_API_KEY=...
# We only READ the flag here so the app can show whether tracing is on.
LANGSMITH_ENABLED = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"

# Name of our "plant" (factory). Used as immutable CONTEXT in the agent (Sprint 3 Part 2).
PLANT_NAME = os.getenv("PLANT_NAME", "Werk Nord")
