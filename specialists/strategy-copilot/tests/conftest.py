"""
pytest loads this first. We force DEMO MODE (no paid LLM calls) and a TEMPORARY
storage folder (tests never touch your real data). Both must be set BEFORE
`strategy` is imported, because config.py reads them at import time.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ["OPENROUTER_API_KEY"] = ""
os.environ["STRATEGY_STORAGE_DIR"] = tempfile.mkdtemp(prefix="strategy-test-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
