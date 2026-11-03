"""
config.py
=========
All settings for the Werk Nord Supply Chain Risk and Sustainability Tower in ONE place.
Values can be overridden in the `.env` file (see `.env.example`).
"""

import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()  # reads .env (the API key lives there and never goes to GitHub)

# ---------------------------------------------------------------------------
# 1. Folders and files
# ---------------------------------------------------------------------------
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
DOCS_DIR = DATA_DIR / "docs"                  # plant procedures (markdown) for RAG

# Runtime databases. Tests point this to a temporary folder.
STORAGE_DIR = Path(os.getenv("SCRT_STORAGE_DIR", str(PROJECT_ROOT / "storage")))
STORAGE_DIR.mkdir(parents=True, exist_ok=True)

MEMORY_DB = STORAGE_DIR / "memory.db"          # long-term memory (our own SQL tables)
CHECKPOINT_DB = STORAGE_DIR / "checkpoints.db"  # LangGraph checkpointer (short-term memory)
CHROMA_DIR = STORAGE_DIR / "chroma"             # vector database

# ---------------------------------------------------------------------------
# 2. LLM settings (OpenRouter, like in the course)
# ---------------------------------------------------------------------------
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"

CHEAP_MODEL = os.getenv("CHEAP_MODEL", "openai/gpt-6-luna")              # routine steps
STRONG_MODEL = os.getenv("STRONG_MODEL", "anthropic/claude-sonnet-5.5")  # root-cause reasoning
EMBEDDING_MODEL = os.getenv("EMBEDDING_MODEL", "qwen/qwen3-embedding-8b")

CHEAP_REASONING_EFFORT = os.getenv("CHEAP_REASONING_EFFORT", "low")
STRONG_REASONING_EFFORT = os.getenv("STRONG_REASONING_EFFORT", "medium")
TEMPERATURE = float(os.getenv("TEMPERATURE", "0.2"))

# No key = demo mode: everything works, AI steps use simple rules instead.
DEMO_MODE = OPENROUTER_API_KEY.strip() == ""

# ---------------------------------------------------------------------------
# 3. Supply chain rules (used by CODE and LangGraph edges, never decided by the LLM)
# ---------------------------------------------------------------------------
TODAY = "2026-11-03"                  # "today" in the demo story

# NEWS VERIFICATION: a news event only counts when it is CONFIRMED.
#   confirmed = 2 independent outlets, OR 1 outlet + 1 structured source (weather alert,
#   port status, sanctions list, credit agency), within this many days of each other.
CONFIRM_WINDOW_DAYS = 3
NAME_MATCH_MIN = 0.85                 # entity resolution: how similar a name must be to count as our supplier
NEWS_MAX_AGE_DAYS = 30                # older articles are "stale" (old news re-shared)

# RESILIENCE: time to survive (TTS) vs time to recover (TTR), in days.
#   TTS = how long Werk Nord can keep producing if this supplier stops (stock + other suppliers)
#   TTR = how long the supplier needs to deliver again
#   TTR > TTS  ->  a GAP: production stops for (TTR - TTS) days. That is a priority.
HAZARD_RADIUS_KM = 300                # a supplier within this distance of a hazard is exposed

# Approval roles for mitigation actions (by cost)
APPROVER_BY_COST = [(10_000, "buyer"), (100_000, "head of purchasing"), (float("inf"), "CFO")]
ROLE_RANK = {"buyer": 1, "head of purchasing": 2, "CFO": 3}

# Live data (optional): the app can fetch real news and weather when online, and falls back to
# the planted offline data when a site does not answer (and always in tests).
USE_LIVE_DATA = os.getenv("USE_LIVE_DATA", "false").lower() == "true"
GDELT_URL = "https://api.gdeltproject.org/api/v2/doc/doc"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"

# ---------------------------------------------------------------------------
# 4. Agent safety limits
# ---------------------------------------------------------------------------
MAX_TOOL_CALLS_PER_RUN = 10
MAX_MODEL_CALLS_PER_RUN = 12
LOOP_REPEAT_LIMIT = 3
MAX_USER_INPUT_CHARS = 2000

# ---------------------------------------------------------------------------
# 5. Retrieval
# ---------------------------------------------------------------------------
CHUNK_SIZE = 700
CHUNK_OVERLAP = 100
TOP_K = 4

# ---------------------------------------------------------------------------
# 6. Other
# ---------------------------------------------------------------------------
LANGSMITH_ENABLED = os.getenv("LANGSMITH_TRACING", "false").lower() == "true"
PLANT_NAME = os.getenv("PLANT_NAME", "Werk Nord")
