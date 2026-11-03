"""
config.py
=========
All settings for the Werk Nord Control Tower in ONE place.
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
STORAGE_DIR = Path(os.getenv("TOWER_STORAGE_DIR", str(PROJECT_ROOT / "storage")))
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
# 3. Control Tower settings
# ---------------------------------------------------------------------------
SPECIALISTS_DIR = PROJECT_ROOT / "specialists"
SPECIALISTS = ["maintenance", "plan_adherence", "otif", "sales", "finance_logistics", "enterprise", "cyber", "scrt", "qse", "o2c", "procs", "csr", "treasury", "esg", "legal", "tax", "plm", "energy", "strategy"]

# The company in four divisions. Overall health = weighted average of the division scores,
# a division score = average of its departments (so every department counts equally inside its division).
DIVISIONS = {
    "operations": ["machines", "production", "quality", "ehs", "energy", "quality_eng", "sop", "engineering", "energy_cost"],
    "supply_chain": ["deliveries", "procurement", "stock", "pallets", "supplier_risk", "p2p"],
    "commercial": ["sales", "marketing", "customer_service", "order_to_cash", "service_desk", "service_resolution"],
    "corporate": ["finance", "hr", "it", "rd", "it_security", "people", "treasury", "esg_reporting", "legal", "tax", "strategy"],
}
DIVISION_WEIGHTS = {"operations": 30, "supply_chain": 25, "commercial": 25, "corporate": 20}

# Pretend each specialist call takes this many seconds (0 = off). Only used by the
# parallel-vs-sequential evaluation, to show what happens when every call is a slow LLM call.
SIMULATED_LATENCY = float(os.getenv("TOWER_SIMULATED_LATENCY", "0"))

# Give the supervisor the specialists' MCP tools too (needs the MCP servers over stdio).
USE_MCP = os.getenv("TOWER_USE_MCP", "false").lower() == "true"

# ---------------------------------------------------------------------------
# 4. Agent safety limits
# ---------------------------------------------------------------------------
MAX_TOOL_CALLS_PER_RUN = 12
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
