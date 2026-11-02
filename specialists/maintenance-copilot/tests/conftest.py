"""
conftest.py
===========
pytest loads this file FIRST, before any test.

We do two things here:
1. Force DEMO MODE (empty API key), so tests never call a paid LLM.
2. Point storage to a TEMPORARY folder, so tests never touch your real data.

Both must happen BEFORE `copilot` is imported, because config.py reads them at import time.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ["OPENROUTER_API_KEY"] = ""
os.environ["COPILOT_STORAGE_DIR"] = tempfile.mkdtemp(prefix="copilot-test-")

# Make `import copilot` work when pytest is started from the project root.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
