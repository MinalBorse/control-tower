"""
pytest loads this first: DEMO MODE (no paid LLM calls) and TEMPORARY storage for the
tower AND all four specialists, so tests never touch real data. Must run before imports.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ["OPENROUTER_API_KEY"] = ""
for name in ["TOWER", "COPILOT", "ADHERENCE", "OTIF", "SALES", "FINCON", "ENTERPRISE", "CYBER", "SCRT", "QSE", "O2C", "PROCS", "CSR", "TREASURY", "ESG", "LEGAL", "TAX", "PLM", "ENERGY", "STRATEGY"]:
    os.environ[f"{name}_STORAGE_DIR"] = tempfile.mkdtemp(prefix=f"{name.lower()}-test-")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
