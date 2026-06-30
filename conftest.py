"""Pytest configuration: ensure the repo root is importable.

Lets the test suite run from any working directory or IDE without requiring
the package to be installed, so `pytest`, `pytest tests/`, and IDE runners all
resolve `import store`, `import transform`, etc. identically.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
