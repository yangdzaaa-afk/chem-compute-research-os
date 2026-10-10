from __future__ import annotations

import pytest
from chem_compute_core.execution_mode import (
    ExecutionMode,
    configured_execution_mode,
    normalize_execution_mode,
)


def test_execution_mode_defaults_to_assist(monkeypatch) -> None:
    monkeypatch.delenv("CHEM_COMPUTE_EXECUTION_MODE", raising=False)

    assert configured_execution_mode() is ExecutionMode.ASSIST
    assert normalize_execution_mode(None) is ExecutionMode.ASSIST


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("assist", ExecutionMode.ASSIST),
        ("exploration", ExecutionMode.ASSIST),
        ("repro", ExecutionMode.REPRODUCIBLE),
        ("strict", ExecutionMode.CONTROLLED),
        ("controlled", ExecutionMode.CONTROLLED),
    ],
)
def test_execution_mode_aliases(raw: str, expected: ExecutionMode) -> None:
    assert normalize_execution_mode(raw) is expected


def test_invalid_execution_mode_is_rejected() -> None:
    with pytest.raises(ValueError, match="unknown execution mode"):
        normalize_execution_mode("publication")


def test_invalid_process_mode_fails_safe_to_controlled(monkeypatch) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "publication")

    assert configured_execution_mode() is ExecutionMode.CONTROLLED
