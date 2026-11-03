"""
config.py
=========
All settings for the Werk Nord Cyber Defense Center in ONE place.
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
STORAGE_DIR = Path(os.getenv("CYBER_STORAGE_DIR", str(PROJECT_ROOT / "storage")))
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
# 3. Security rules (used by CODE and by LangGraph edges, never decided by the LLM)
# ---------------------------------------------------------------------------
# The simulated week we analyse (just before "today" in the demo story).
PERIOD_START = "2026-10-26 00:00"       # Monday
PERIOD_END = "2026-11-01 23:59"         # Sunday

# Risk-based alerting: every alert gives risk points to a user or device.
# Many small alerts on the SAME entity add up; we only open an incident when the
# total crosses this line. This is how modern SOCs reduce "alert fatigue".
INCIDENT_RISK_POINTS = 100

# Severity levels decide who may approve a containment step.
#   analyst         -> can approve LOW and MEDIUM impact steps
#   senior analyst  -> needed for HIGH impact steps (e.g. isolating a server)
#   CISO            -> needed for CRITICAL steps (e.g. isolating the factory network)
APPROVER_BY_IMPACT = {"low": "analyst", "medium": "analyst", "high": "senior analyst", "critical": "CISO"}
ROLE_RANK = {"analyst": 1, "senior analyst": 2, "CISO": 3}

# Business impact assumptions (taken from the Werk Nord Plan Adherence and Sales copilots).
# Line L3 makes about 1,200 units per day over 16 production hours.
L3_UNITS_PER_HOUR = 75
AVERAGE_REVENUE_PER_UNIT_EUR = 45       # a rounded average of Werk Nord's product prices

# Reporting deadlines (check the CURRENT rules before relying on them; they are a demo).
NIS2_EARLY_WARNING_HOURS = 24
NIS2_NOTIFICATION_HOURS = 72
GDPR_NOTIFICATION_HOURS = 72

# Optional local model for sensitive data (for example Ollama with an OpenAI-compatible API).
# Empty = no local model: sensitive tasks then fall back to rules (demo mode).
LOCAL_MODEL_URL = os.getenv("LOCAL_MODEL_URL", "")
LOCAL_MODEL = os.getenv("LOCAL_MODEL", "llama3.1")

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
