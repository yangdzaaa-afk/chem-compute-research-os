from __future__ import annotations

import copy
from pathlib import Path

import pytest
from _mcp_router_cases import (
    _fake_original_project_source,
    _fake_project_task_record,
    _original_project_collection_request,
    _signed_collection_source_attestation_fixture,
)
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_core.execution_mode import execution_mode_scope


def test_compute_router_collection_attestation_schema_is_strict_and_resolved() -> None:
    from jsonschema import Draft202012Validator

    mcp_server = load_chem_mcp_server()
    specs = mcp_server.build_tools("compute")
    real_collect = next(
        tool for tool in specs.values() if tool.name == "chem_compute_real_run_collect"
    )
    project_collect = next(
        tool for tool in specs.values() if tool.name == "chem_compute_project_collect"
    )
    schema = real_collect.input_schema
    Draft202012Validator.check_schema(schema)
    attestation = schema["properties"]["source_attestation"]
    assert attestation["additionalProperties"] is False
    assert "RemoteCollectionSourceAttestationV1" in attestation["title"]
    assert schema["$defs"]["DomainRef"]["additionalProperties"] is False
    Draft202012Validator.check_schema(project_collect.input_schema)
    assert "source_attestation" in project_collect.input_schema["properties"]
    assert "VaspSubmissionLocatorRequest" in project_collect.input_schema["$defs"]
    Draft202012Validator(project_collect.input_schema).validate(
        {
            "task_id": "attested-task",
            "source_attestation": _signed_collection_source_attestation_fixture(),
        }
    )
    Draft202012Validator(project_collect.input_schema).validate(
        {
            "task_id": "native-task",
            "collector": "vasp_submission",
            "submission_output": {
                "submission": {
                    "request_id": "submission.native-task",
                    "submission_locator": "/tmp/project/native-task",
                    "submission_ref": {
                        "ref_id": "input.native-task",
                        "ref_type": "materialized_input_bundle",
                    },
                },
                "operation": "collect",
                "artifact_names": ["OUTCAR"],
                "max_transfer_bytes": 1024,
            },
        }
    )


def test_compute_router_real_run_collect_rejects_malformed_source_attestation(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("malformed source attestation must stop before transfer"),
    )

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(tmp_path / "collected"),
            "source_attestation": {"unexpected": True},
            "execute": True,
        }
    )

    assert result == {
        "status": "BLOCK",
        "blockers": ["source_attestation_invalid"],
        "source_issuance_authenticated": False,
    }


def test_compute_router_real_run_collect_blocks_valid_attestation_without_trusted_verifier(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    attestation = _signed_collection_source_attestation_fixture()
    specs = mcp_server.build_tools("compute")
    collect_schema = next(
        tool.input_schema for tool in specs.values() if tool.name == "chem_compute_real_run_collect"
    )
    from jsonschema import Draft202012Validator, ValidationError

    Draft202012Validator(collect_schema).validate(
        {
            "engine": "vasp",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(tmp_path / "schema-collected"),
            "source_attestation": attestation,
        }
    )
    tampered = copy.deepcopy(attestation)
    tampered["claims"]["issuer_authority_ref"]["unexpected"] = "ignored by DomainRef model"
    with pytest.raises(ValidationError):
        Draft202012Validator(collect_schema).validate(
            {
                "engine": "vasp",
                "remote_workdir": "/scratch/project/outputs",
                "local_dir": str(tmp_path / "schema-collected"),
                "source_attestation": tampered,
            }
        )
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("authenticated generic collection must stop before transfer"),
    )

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(tmp_path / "collected"),
            "source_attestation": attestation,
            "require_authenticated_source": True,
            "execute": True,
        }
    )

    assert result["status"] == "BLOCK"
    assert result["blockers"] == ["source_attestation_verifier_unavailable"]
    assert result["source_issuance_authenticated"] is False


@pytest.mark.parametrize(("engine", "nested"), [("vasp", False), ("md", True)])
def test_project_collect_blocks_source_attestation_before_specialized_collection_paths(
    monkeypatch, tmp_path: Path, engine: str, nested: bool
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    attestation = _signed_collection_source_attestation_fixture()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("attestation must block before the lower collect facade"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_collection'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("attestation must block before VASP read-only collection"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("attestation must block before VASP read-only collection"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("attestation must block before VASP read-only collection"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "_project_facade_engine_call",
        lambda **kwargs: pytest.fail("attestation must block before MD collection"),
    )
    arguments: dict[str, object] = {
        "project_root": str(project_root),
        "task_id": "attested-collect",
        "engine": engine,
        "backend": "remote",
        "target": "yzw-cluster",
        "remote_workdir": "/scratch/project/outputs",
        "local_dir": str(project_root / "04_分析" / "collected"),
        "artifact_names": ["OUTCAR"],
        "execute": True,
    }
    if nested:
        arguments["collect_arguments"] = {"source_attestation": attestation}
    else:
        arguments["source_attestation"] = attestation

    result = mcp_server.chem_compute_project_collect(arguments)

    assert result["status"] == "blocked"
    assert "source_attestation_verifier_unavailable" in result["blockers"]


def test_project_collect_blocks_deeply_nested_source_attestation_before_collection(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    attestation = _signed_collection_source_attestation_fixture()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail(
            "deep source attestation must block before generic collection"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_collection'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("deep source attestation must block before VASP collection"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("deep source attestation must block before VASP collection"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **kwargs: pytest.fail("deep source attestation must block before VASP collection"),
    )
    nested_arguments: object = {"source_attestation": attestation}
    nested_arguments = {"collect_arguments": [nested_arguments]}
    for _ in range(2):
        nested_arguments = {"collect_arguments": nested_arguments}

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "attested-collect",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "collect_arguments": nested_arguments,
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "source_attestation_verifier_unavailable" in result["blockers"]


def test_project_collect_rejects_conflicting_nested_source_attestations(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    attestation = _signed_collection_source_attestation_fixture()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail(
            "conflicting source attestations must block before collection"
        ),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "attested-collect",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "source_attestation": attestation,
            "collect_arguments": {"metadata": {"source_attestation": {"conflicting": True}}},
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert "source_attestation_conflict" in result["blockers"]


def test_compute_router_project_submit_and_collect_hide_internal_fields(
    monkeypatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    submit = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "execute": False,
        }
    )
    assert submit["contract_version"] == "chem.mcp.project-facade.v1"
    assert submit["action"] == "submit"
    assert submit["status"] == "planned", submit.get("blockers")
    assert submit["execution_allowed"] is True
    assert submit["execute_requested"] is False
    assert submit["side_effects_executed"] is False
    assert "execution_binding" not in submit
    assert "authorization_ref" not in submit

    collect = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp-relax-01",
            "local_dir": "04_分析/vasp-relax-01",
            "dry_run": True,
        }
    )
    assert collect["contract_version"] == "chem.mcp.project-facade.v1"
    assert collect["action"] == "collect"
    assert collect["status"] in {"ok", "planned", "blocked"}
    assert collect["execute_requested"] is False
    assert collect["side_effects_executed"] is False
    assert collect["mutating_side_effects_executed"] is False
    assert "execution_binding" not in collect


def test_compute_router_project_vasp_collect_execute_does_not_default_to_dry_run(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {
            "status": "ok",
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
        }

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-collect-execute",
            "engine": "vasp",
            "backend": "local",
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert result["execute_requested"] is True
    assert delegated[0]["dry_run"] is False

    explicit_preview = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "vasp-collect-preview",
            "engine": "vasp",
            "backend": "local",
            "dry_run": True,
            "execute": True,
        }
    )

    assert explicit_preview["status"] == "ok"
    assert delegated[1]["dry_run"] is True


def test_compute_router_project_local_collect_rejects_source_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("local source outside project must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "local-collect-boundary",
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(outside),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["remote_workdir_outside_project"]


def test_compute_router_project_local_collect_rejects_destination_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("local destination outside project must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "local-collect-destination-boundary",
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(project_root / "remote-source"),
            "local_dir": str(outside),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["local_dir_outside_project"]


def test_compute_router_project_remote_collect_preserves_posix_source_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "remote-collect-posix",
            "execution_mode": "controlled",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/scratch/project/remote-collect-posix",
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["remote_workdir"] == "/scratch/project/remote-collect-posix"


def test_compute_router_project_remote_collect_rejects_noncanonical_source_path(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("noncanonical remote source must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "remote-collect-invalid-source",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/scratch/project/../outside",
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["remote_workdir_parent_traversal_forbidden"]


def test_compute_router_project_local_collect_rejects_source_symlink_escape(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    source_link = project_root / "source-link"
    try:
        source_link.symlink_to(outside, target_is_directory=True)
    except OSError as exc:
        pytest.skip(f"directory symlinks unavailable: {exc}")

    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("local source symlink escape must be rejected"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "local-collect-symlink",
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(source_link),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["remote_workdir_outside_project"]


def test_project_collect_uses_verified_original_vasp_source_and_current_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    import vasp_submission_factory

    project_root = tmp_path / "project"
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    source = _fake_original_project_source(project_root, workdir, "materialized-bundle-task")
    monkeypatch.setattr(
        __import__("mcp_project_collection"),
        "latest_task",
        lambda arguments: _fake_project_task_record(project_root, workdir, task_id),
    )
    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: source,
    )
    lease_calls: list[dict[str, object]] = []

    def check_lease(arguments, **kwargs):
        lease_calls.append({"arguments": arguments, **kwargs})
        return None

    monkeypatch.setattr(__import__("mcp_project_collection"), "_project_facade_remote_lease_block", check_lease)
    collect_calls: list[dict[str, object]] = []

    def collect(arguments):
        collect_calls.append(arguments)
        return {
            "status": "collected",
            "result": {
                "status": "collected",
                "collection_origin": "original_signed_submission",
                "source_issuance_authenticated": True,
                "collection_write_confirmed": True,
                "remote_read_attempted": True,
            },
        }

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "chem_compute_real_run_collect", collect)
    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": task_id,
            "workdir": str(workdir),
            "engine": "vasp",
            "backend": "remote",
            "collector": "vasp_submission",
            "submission_output": _original_project_collection_request(workdir, task_id),
            "execute": True,
        }
    )

    assert result["status"] == "collected", (result.get("blockers"), result)
    assert result["source_issuance_authenticated"] is True
    assert result["collection_origin"] == "original_signed_submission"
    assert result["details"]["collection"]["status"] == "collected"
    assert collect_calls[0]["collector"] == "vasp_submission"
    assert collect_calls[0]["require_authenticated_source"] is True
    assert lease_calls[0]["arguments"]["target"] == "fixture-cluster"
    assert lease_calls[0]["engine"] == "vasp"
    assert lease_calls[0]["operation"] == "collect"
    assert lease_calls[0]["remote_paths"] == ["/scratch/fixture/run"]


def test_project_collect_rejects_verified_original_source_without_current_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    import vasp_submission_factory

    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    monkeypatch.setattr(
        __import__("mcp_project_collection"),
        "latest_task",
        lambda arguments: _fake_project_task_record(project_root, workdir, task_id),
    )
    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: _fake_original_project_source(
            project_root, workdir, "materialized-bundle-task"
        ),
    )
    lease_calls: list[dict[str, object]] = []

    def reject_lease(arguments, **kwargs):
        lease_calls.append({"arguments": arguments, **kwargs})
        return {"status": "blocked", "blockers": ["project_lease_required"]}

    monkeypatch.setattr(__import__("mcp_project_collection"), "_project_facade_remote_lease_block", reject_lease)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("collection must stop without a current project lease"),
    )

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": task_id,
            "workdir": str(workdir),
            "engine": "vasp",
            "backend": "remote",
            "collector": "vasp_submission",
            "submission_output": _original_project_collection_request(workdir, task_id),
            "execute": True,
        }
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["project_lease_required"]
    assert result["source_issuance_authenticated"] is False
    assert lease_calls[0]["arguments"]["target"] == "fixture-cluster"
    assert lease_calls[0]["remote_paths"] == ["/scratch/fixture/run"]


def test_project_vasp_submission_event_binds_original_signed_collection_source(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    import vasp_submission_factory

    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setattr(load_mcp_module('mcp_gaussian_analysis'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(load_mcp_module('mcp_project_collection'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(load_mcp_module('mcp_project_submission'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_staging'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(__import__("mcp_project_collection"), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'),
        "chem_compute_real_run_submit",
        lambda arguments: {
            "status": "submitted",
            "result": {
                "status": "evidence_recorded",
                "scheduler_job_id": "job-123",
                "submission_attempted": True,
                "submission_performed": True,
            },
        },
    )

    with execution_mode_scope("controlled"):
        submitted = mcp_server.chem_compute_project_submit(
            {
                "project_root": str(project_root),
                "task_id": task_id,
                "engine": "vasp",
                "backend": "remote",
                "target": "fixture-cluster",
                "remote_workdir": "/scratch/fixture/run",
                "workdir": str(workdir),
                "execute": True,
                "background_monitor": False,
            }
        )
    assert submitted["job_id"] == "job-123"
    task_record = load_mcp_module('chem_compute_ops.project_task_store').latest_task({"project_root": str(project_root), "task_id": task_id})
    assert task_record is not None
    assert task_record["job_ids"] == ["job-123"]

    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: _fake_original_project_source(
            project_root, workdir, "materialized-bundle-task"
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: {
            "status": "collected",
            "result": {
                "status": "collected",
                "collection_origin": "original_signed_submission",
                "source_issuance_authenticated": True,
            },
        },
    )
    collected = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": task_id,
            "engine": "vasp",
            "backend": "remote",
            "target": "fixture-cluster",
            "remote_workdir": "/scratch/fixture/run",
            "workdir": str(workdir),
            "collector": "vasp_submission",
            "submission_output": _original_project_collection_request(workdir, task_id),
            "execute": True,
        }
    )

    assert collected["status"] == "collected", collected
    assert collected["source_issuance_authenticated"] is True


@pytest.mark.parametrize(
    "mismatch",
    [
        "project",
        "task",
        "target",
        "remote_workdir",
        "workdir",
        "job",
        "missing_task_record",
        "submission_uncertain",
    ],
)
def test_project_collect_rejects_original_vasp_source_binding_drift_before_collection(
    monkeypatch,
    tmp_path: Path,
    mismatch: str,
) -> None:
    import vasp_submission_factory

    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    workdir = project_root / "03_计算" / "task-a_01"
    workdir.mkdir(parents=True)
    task_id = "task-a"
    source_project = tmp_path / "other-project" if mismatch == "project" else project_root
    source_task = "materialized-bundle-task"
    source_target = "other-cluster" if mismatch == "target" else "fixture-cluster"
    source_remote_workdir = (
        "/scratch/other/run" if mismatch == "remote_workdir" else "/scratch/fixture/run"
    )
    source = _fake_original_project_source(
        source_project,
        workdir,
        source_task,
        target=source_target,
        remote_workdir=source_remote_workdir,
    )
    monkeypatch.setattr(
        vasp_submission_factory,
        "build_vasp_submission_output_source",
        lambda request: source,
    )
    task_record_id = "other-task" if mismatch == "task" else task_id
    task_job_ids = ["job-other"] if mismatch == "job" else ["job-123"]
    monkeypatch.setattr(
        __import__("mcp_project_collection"),
        "latest_task",
        lambda arguments: (
            None
            if mismatch == "missing_task_record"
            else _fake_project_task_record(
                project_root,
                workdir,
                task_record_id,
                job_ids=task_job_ids,
                submission_uncertain=mismatch == "submission_uncertain",
            )
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("mismatched signed source must block before collect"),
    )
    arguments: dict[str, object] = {
        "project_root": str(project_root),
        "task_id": task_id,
        "workdir": str(workdir),
        "engine": "vasp",
        "backend": "remote",
        "collector": "vasp_submission",
        "submission_output": _original_project_collection_request(workdir, task_id),
        "execute": True,
    }
    if mismatch == "target":
        arguments["target"] = "different-cluster"
    elif mismatch == "remote_workdir":
        arguments["remote_workdir"] = "/scratch/different/run"
    elif mismatch == "workdir":
        other_workdir = project_root / "03_计算" / "other-task_01"
        other_workdir.mkdir(parents=True)
        arguments["workdir"] = str(other_workdir)

    result = mcp_server.chem_compute_project_collect(arguments)

    assert result["status"] == "blocked"
    assert "original_vasp_submission_project_binding_invalid" in result["blockers"]
    assert result["source_issuance_authenticated"] is False
    assert result["details"]["collection"]["source_issuance_authenticated"] is False


def test_compute_router_project_analyze_authenticated_source_requirement_blocks_vasp_facade(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "_project_facade_vasp_analyze",
        lambda *args, **kwargs: pytest.fail(
            "authenticated project analysis must stop before parser/transfer delegate"
        ),
    )
    result = mcp_server.chem_compute_project_analyze(
        {
            "project_root": str(project_root),
            "task_id": "authenticated-project-analyze",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs",
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "require_authenticated_source": True,
            "execute": True,
        }
    )
    assert result["status"] == "blocked"
    assert "authenticated_source_required_for_project_collection" in result["blockers"]
    assert result["details"]["collection"]["collection_origin"] == "generic_remote_transfer"
