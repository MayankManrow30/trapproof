# © 2026 Mayank Manrow. All rights reserved. Proprietary — unauthorized copying, modification, or redistribution prohibited.
"""Isolate pytest runs from the live production SQLite database and artifacts."""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TMP_DATA_DIR = tempfile.TemporaryDirectory(prefix="trapproof_pytest_")
# Compute a relative path from repo root because Settings.data_dir joins BASE_DIR / env
_REPO_ROOT = Path(__file__).resolve().parents[1]
_REL_TMP = os.path.relpath(_TMP_DATA_DIR.name, _REPO_ROOT)
os.environ["TRAPPROOF_DATA_DIR"] = _REL_TMP
