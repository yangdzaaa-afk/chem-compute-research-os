from __future__ import annotations

import sys
from pathlib import Path

import pytest

TESTS_DIR = Path(__file__).resolve().parent
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))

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
