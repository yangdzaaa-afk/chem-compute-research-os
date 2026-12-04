from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
for src in sorted((ROOT / "packages").glob("*/src")):
    sys.path.insert(0, str(src))

# Configure historical transport fixtures before any workspace package is imported.
# Production deliberately has no personal cluster defaults.
for key, value in {
    "CHEM_REMOTE_PROFILE_ID": "yzw-cluster",
    "CHEM_REMOTE_SSH_TARGET": "yzw-cluster",
    "CHEM_REMOTE_PROJECT_ROOT": "/home/gengzi/yzw",
    "CHEM_MLIP_RUNTIME_ROOT": "/home/gengzi/apps/mlip_runtime",
}.items():
    os.environ.setdefault(key, value)
