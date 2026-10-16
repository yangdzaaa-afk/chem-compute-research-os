from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

# Historical fixtures use this namespace explicitly; production has no personal defaults.
for key, value in {
    "CHEM_REMOTE_PROFILE_ID": "yzw-cluster",
    "CHEM_REMOTE_SSH_TARGET": "yzw-cluster",
    "CHEM_REMOTE_PROJECT_ROOT": "/home/gengzi/yzw",
    "CHEM_MLIP_RUNTIME_ROOT": "/home/gengzi/apps/mlip_runtime",
}.items():
    os.environ.setdefault(key, value)


@pytest.fixture(autouse=True)
def isolate_machine_project_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "CHEM_COMPUTE_PROJECT_ROOT",
        "CHEM_COMPUTE_EVIDENCE_ROOT",
        "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT",
        "CHEM_COMPUTE_INSTALL_ROOT",
        "CHEM_COMPUTE_AUTHORITY_DB",
        "CHEM_COMPUTE_EXECUTION_MODE",
    ):
        monkeypatch.delenv(key, raising=False)
