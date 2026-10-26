from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS_MCP = Path(__file__).resolve().parents[3] / "tools" / "mcp"
if str(TOOLS_MCP) not in sys.path:
    sys.path.insert(0, str(TOOLS_MCP))

from daily_execution import record_daily_execution  # noqa: E402
from servers.authorization import AuthorizationTicketRootPolicyError  # noqa: E402


def _arguments(project_root: Path, evidence_root: Path) -> dict[str, str]:
    return {
        "project_root": str(project_root),
        "evidence_root": str(evidence_root),
    }


def test_daily_execution_receipt_is_external_and_redacted(tmp_path, monkeypatch) -> None:
    project_root = tmp_path / "project"
    evidence_root = tmp_path / "evidence"
    project_root.mkdir()
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")

    result = record_daily_execution(
        _arguments(project_root, evidence_root),
        run_id="md-gromacs-run-1",
        command="md_engine_gromacs_run",
        target="cluster-a",
        status="submitted",
        job_id="12345",
        execution_mode="assist",
    )

    assert result["status"] == "ok"
    path = Path(result["record_path"])
    assert path.is_file()
    assert path.is_relative_to(evidence_root)
    assert not path.is_relative_to(project_root)
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert set(payload) == {
        "schema_version",
        "run_id",
        "command",
        "target",
        "status",
        "job_id",
        "execution_mode",
        "recorded_at_ns",
    }
    serialized = json.dumps(payload, ensure_ascii=False)
    for forbidden in ("remote_workdir", "authorization_ticket_path", "token", "secret"):
        assert forbidden not in serialized
    assert "sbatch" not in serialized


def test_daily_execution_requires_external_evidence_root(tmp_path, monkeypatch) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT", raising=False)
    with pytest.raises(AuthorizationTicketRootPolicyError, match="evidence_root_not_configured"):
        record_daily_execution(
            {"project_root": str(project_root)},
            run_id="run-1",
            command="md_engine_gromacs_run",
            target="cluster-a",
            status="started",
        )


@pytest.mark.parametrize(
    ("field", "value", "error"),
    [
        ("run_id", "../escape", "daily_execution_run_id_invalid"),
        ("target", "cluster/a", "daily_execution_target_invalid"),
        ("job_id", "job-1", "daily_execution_job_id_invalid"),
    ],
)
def test_daily_execution_rejects_unsafe_identifiers(
    tmp_path, monkeypatch, field, value, error
) -> None:
    project_root = tmp_path / "project"
    evidence_root = tmp_path / "evidence"
    project_root.mkdir()
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    values = {
        "run_id": "run-1",
        "command": "md_engine_gromacs_run",
        "target": "cluster-a",
        "status": "started",
        "job_id": None,
    }
    values[field] = value
    with pytest.raises(ValueError, match=error):
        record_daily_execution(
            _arguments(project_root, evidence_root),
            **values,
        )


def test_daily_execution_rejects_symlinked_evidence_root(tmp_path, monkeypatch) -> None:
    project_root = tmp_path / "project"
    evidence_root = tmp_path / "evidence"
    evidence_link = tmp_path / "evidence-link"
    project_root.mkdir()
    evidence_root.mkdir()
    try:
        evidence_link.symlink_to(evidence_root, target_is_directory=True)
    except OSError:
        pytest.skip("symlink creation is unavailable on this platform")
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")

    with pytest.raises(
        AuthorizationTicketRootPolicyError,
        match="evidence_root_reparse_forbidden",
    ):
        record_daily_execution(
            _arguments(project_root, evidence_link),
            run_id="run-1",
            command="md_engine_gromacs_run",
            target="cluster-a",
            status="started",
        )
