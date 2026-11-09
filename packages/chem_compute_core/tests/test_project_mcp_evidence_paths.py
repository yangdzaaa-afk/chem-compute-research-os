from pathlib import Path

import pytest
from tools.mcp.servers import authorization


def test_missing_evidence_configuration_never_creates_project_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.chdir(project)
    monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)

    with pytest.raises(authorization.AuthorizationTicketRootPolicyError) as error:
        authorization.configured_authorization_context()

    assert error.value.code == "evidence_root_not_configured"
    assert list(project.iterdir()) == []


def test_machine_evidence_root_is_partitioned_for_each_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = tmp_path / "external-evidence"
    evidence.mkdir()
    first = tmp_path / "first"
    second = tmp_path / "second"
    first.mkdir()
    second.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)

    first_context = authorization.configured_authorization_context({"project_root": str(first)})
    second_context = authorization.configured_authorization_context({"project_root": str(second)})

    assert first_context["evidence_root"] != second_context["evidence_root"]
    assert first_context["evidence_root"].is_relative_to(evidence)
    assert second_context["evidence_root"].is_relative_to(evidence)
    assert first_context["ticket_root"].is_relative_to(first_context["evidence_root"])
    assert second_context["ticket_root"].is_relative_to(second_context["evidence_root"])
    assert list(first.iterdir()) == []
    assert list(second.iterdir()) == []
    assert (
        authorization.configured_authorization_context({"project_root": str(first)})[
            "evidence_root"
        ]
        == first_context["evidence_root"]
    )


def test_configured_missing_evidence_root_is_created_on_first_write_scope(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = tmp_path / "external-evidence" / "created-on-use"
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))

    lease = authorization.authorization_create_project_lease(
        {
            "project_root": str(project),
            "target": "cluster-test",
            "remote_root": "/users/test/project",
            "resource_budget": "1 CPU",
            "walltime_budget": "00:01:00",
            "ttl_seconds": 3600,
        }
    )

    assert evidence.is_dir()
    assert lease["status"] == "ok", lease
    assert Path(lease["lease_path"]).is_file()
    assert Path(lease["lease_path"]).is_relative_to(evidence)


def test_read_only_context_does_not_create_missing_evidence_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence = tmp_path / "external-evidence" / "read-only"
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))

    with pytest.raises(authorization.AuthorizationTicketRootPolicyError) as error:
        authorization.configured_authorization_context(
            {"project_root": str(project)}, create_directories=False
        )

    assert error.value.code == "evidence_root_missing"
    assert not evidence.exists()


def test_evidence_inside_development_source_is_rejected_before_creation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    development = tmp_path / "development"
    development.mkdir()
    monkeypatch.setattr(authorization, "PROJECT_ROOT", development)

    with pytest.raises(authorization.AuthorizationTicketRootPolicyError) as error:
        authorization.configured_authorization_context(
            {"project_root": str(tmp_path), "evidence_root": str(development / "evidence")}
        )

    assert error.value.code == "evidence_root_inside_source_repository"
    assert list(development.iterdir()) == []
