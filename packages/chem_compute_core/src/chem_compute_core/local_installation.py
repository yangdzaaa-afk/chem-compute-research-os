"""Machine-owned installation facts shared by local model and native QC adapters."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def read_local_installation() -> Any:
    explicit = os.environ.get("CHEM_LOCAL_MODELS_CONFIG")
    install = os.environ.get("CHEM_COMPUTE_INSTALL_ROOT")
    installed = Path(install) / "config" / "local-models.json" if install else None
    path = (
        Path(explicit)
        if explicit
        else installed
        if installed and installed.is_file()
        else Path.home() / ".config" / "chem-compute" / "local-models.json"
    )
    config = json.loads(path.read_text(encoding="utf-8"))
    facts = json.loads(Path(config["handoff_path"]).read_text(encoding="utf-8"))
    return path, config, facts
