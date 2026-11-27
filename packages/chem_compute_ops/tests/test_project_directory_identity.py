from __future__ import annotations

import pytest
from chem_compute_ops.project_application import ProjectApplication


def test_restart_never_attaches_old_authority_to_replacement_directory(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    first = ProjectApplication(root)
    assert ProjectApplication(root).directory_identity == first.directory_identity
    root.rename(tmp_path / "previous-project")
    root.mkdir()
    with pytest.raises(ValueError, match="project_directory_identity_changed"):
        first.call("tasks", {})
    with pytest.raises(ValueError, match="project_directory_identity_changed"):
        ProjectApplication(root)
