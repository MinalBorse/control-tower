"""
config.py
=========
All settings for the Sales Performance Copilot in ONE place.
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
STORAGE_DIR = Path(os.getenv("SALES_STORAGE_DIR", str(PROJECT_ROOT / "storage")))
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
# 3. Business rules (used by CODE and LangGraph conditional edges, never by the LLM)
# ---------------------------------------------------------------------------
# VARIANCE: a customer-month is investigated when BOTH are true
VARIANCE_PCT = 5.0            # |actual - budget| / budget >= 5 %
VARIANCE_EUR = 5_000          # |actual - budget| >= 5,000 EUR
ESCALATE_PCT = 15.0           # >= 15 % -> highlighted in the management summary

# FORECAST ACCURACY: per sales rep over all months
BIAS_PCT = 10.0               # |bias| > 10 % -> over- or under-forecasting
WAPE_PCT = 20.0               # WAPE > 20 % (without bias) -> volatile forecasts
CORRECTION_MONTHS = 3         # correction factor uses the last 3 months

ANALYSIS_YEAR = 2026
MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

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
