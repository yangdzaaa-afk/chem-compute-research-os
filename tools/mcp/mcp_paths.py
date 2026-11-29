"""Filesystem roots of the source or portable MCP deployment."""
from __future__ import annotations

import os
from pathlib import Path

RUNTIME_ROOT = Path(__file__).resolve().parent


PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[2]
).resolve()
