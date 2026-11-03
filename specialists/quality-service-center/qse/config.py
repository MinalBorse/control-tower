"""
config.py
=========
All settings for the Werk Nord Quality and Service Excellence Center in ONE place.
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
STORAGE_DIR = Path(os.getenv("QSE_STORAGE_DIR", str(PROJECT_ROOT / "storage")))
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
# 3. Quality and service rules (code and LangGraph edges decide, never the LLM)
# ---------------------------------------------------------------------------
TODAY = "2026-11-03"

# The characteristic we watch most closely: the bore diameter of the P-E housing, machined on line L2
# (the same line and worn cutting insert as in the Plan Adherence and Business Functions copilots).
NOMINAL_MM, LSL_MM, USL_MM = 20.000, 19.950, 20.050
CPK_MIN = 1.33                       # common industry minimum for a capable process
GRR_OK_PCT, GRR_BAD_PCT = 10, 30     # gauge R&R: < 10 % fine, 10-30 % marginal, > 30 % measurement unacceptable

WARRANTY_DAYS = 365
CLAIM_COST_EUR = 650                 # assumption: average cost of one warranty repair
RECALL_VISIT_EUR = 220               # assumption: one technician visit to replace the housing
SCRAP_COST_EUR, REWORK_COST_EUR = 18, 6
TECHNICIAN_HOUR_EUR = 85

# Approval roles, from the least to the most senior
ROLE_RANK = {"quality engineer": 1, "quality manager": 2, "engineering lead": 2, "plant manager": 3}
APPROVER = {"containment": "quality engineer", "root cause": "quality manager", "design change": "engineering lead",
            "recall": "plant manager", "warranty reserve": "plant manager"}
VISION_CONFIDENCE_MIN = 0.80         # image classifier: below this a person must look at the part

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
