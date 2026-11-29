"""Compatibility launcher for the ML engine's shared isolated inference worker."""

import runpy
from pathlib import Path

WORKER = (
    Path(__file__).resolve().parents[2]
    / "packages"
    / "chem_compute_ml"
    / "src"
    / "chem_compute_ml"
    / "local_worker.py"
)

if __name__ == "__main__":
    runpy.run_path(str(WORKER), run_name="__main__")
