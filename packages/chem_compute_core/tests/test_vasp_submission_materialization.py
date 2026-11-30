"""Publish original archived submission files through the fixed durable source."""

from __future__ import annotations

import base64
import copy
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from importlib import import_module
from pathlib import Path
from types import SimpleNamespace

import _vasp_submission_parser_cases as parser_cases
import pytest
import test_vasp_submission_archive as archive_cases
import yaml
from _mcp_router_helpers import load_chem_mcp_server
from chem_compute_core.durable_state import DurableStateWriteRequest
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.artifact_local_materialization import (
    ARTIFACT_MATERIALIZATION_PROFILE,
    ArtifactMaterializationPreparation,
    ArtifactMaterializationReceipt,
)
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult

import chem_compute_core as core

original_submission_case = archive_cases.original_submission_case
submission_case = parser_cases.submission_case
outputs_case = archive_cases.outputs_case
archive_case = archive_cases.archive_case
parse_case = parser_cases.parse_case


def _call(case, payload=None, mode="assist"):
    with execution_mode_scope(mode):
        return case.materializer.vasp_submission_materialization(
            payload or case.materialize_payload
        )


def _lease(case, *, operation, profile, filenames):
    original = yaml.safe_load(Path(case.archive_payload["archive_project_lease_path"]).read_text())
    return case.auth.authorization_create_project_lease(
        {
            **original,
            "lease_id": "fixture.original-service." + operation,
            "allowed_operations": [operation],
            "runner_profile_refs": [profile],
            "expected_artifacts": filenames,
        }
    )["lease_path"]


def _change_materialize_lease(case, **updates):
    path = Path(case.materialize_payload["materialization_project_lease_path"])
    value = yaml.safe_load(path.read_text())
    value.update(updates)
    path.write_text(yaml.safe_dump(value, allow_unicode=True, sort_keys=False))


def _inspect_payload(payload, result):
    return {
        key: value
        for key, value in payload.items()
        if key
        not in {
            "destination_directory",
            "materialization_project_lease_path",
            "operator",
            "purpose",
        }
    } | {"operation": "inspect", "materialization_id": result["materialization_id"]}


def _assert_blocked(result):
    assert result["status"] == "BLOCK", json.dumps(result, indent=2)
    assert not result.get("materialization_complete", False)
    assert not result.get("can_promote_to_success", False)
    assert not result.get("can_release_claim", False)


def _assert_no_payload_writes(result):
    assert not result["artifact_read_attempted"]
    assert not result["object_write_attempted"]
    assert not result["materialization_call_attempted"]
    assert not result["local_files_materialized"]


@pytest.fixture
def materialization_case(archive_case, monkeypatch):
    case = archive_case
    case.materializer = import_module("servers.vasp_submission_materialization")
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        case.outputs.build_vasp_submission_output_source,
    )
    archive_cases._respond(case)
    case.archived = archive_cases._call(case.module, case.archive_payload)
    assert case.archived["status"] == "archived", case.archived
    case.directory = case.evidence_root / "parser-inputs"
    case.directory.mkdir()
    lease = _lease(
        case,
        operation="materialize",
        profile=ARTIFACT_MATERIALIZATION_PROFILE,
        filenames=["OUTCAR"],
    )
    case.materialize_payload = {
        key: value
        for key, value in case.archive_payload.items()
        if key not in {"destination", "archive_project_lease_path", "max_total_archive_bytes"}
    } | {
        "operation": "materialize",
        "archive_id": case.archived["archive_id"],
        "expected_archive_checkpoint_sha256": case.archived["checkpoint_sha256"],
        "destination_directory": str(case.directory),
        "materialization_project_lease_path": lease,
        "operator": "fixture operator",
        "purpose": "bounded original service materialization test",
    }
    return case


@pytest.fixture
def schema_case():
    server = load_chem_mcp_server()
    return SimpleNamespace(
        server=server,
        materializer=import_module("servers.vasp_submission_materialization"),
        materialize_payload={
            "submission": {
                "request_id": "materialization.preview",
                "submission_locator": "/not-opened/input",
                "submission_ref": {
                    "ref_id": "input.preview",
                    "ref_type": "materialized_input_bundle",
                },
            },
            "operation": "materialize",
            "artifact_names": ["OUTCAR"],
            "max_transfer_bytes": 4096,
            "expected_source_sha256": "a" * 64,
            "expected_collection_sha256": "b" * 64,
            "archive_id": "artifact-archive." + "c" * 64,
            "expected_archive_checkpoint_sha256": "d" * 64,
            "filename": "OUTCAR",
            "max_bytes": 4096,
            "destination_directory": "/not-opened/parser-inputs",
            "materialization_project_lease_path": "/not-opened/materialize.lease.yaml",
            "operator": "preview",
            "purpose": "preview",
            "execute": True,
        },
    )


def _never_publish(monkeypatch):
    from chem_compute_core import file_output

    def forbidden(*args, **kwargs):
        raise AssertionError("read-only recovery attempted payload publication")

    monkeypatch.setattr(file_output.os, "link", forbidden)
    monkeypatch.setattr(LocalArtifactStoreAdapter, "write", forbidden)
    monkeypatch.setattr(
        import_module("servers.authorization"), "issue_project_operation_ticket", forbidden
    )
    initialize = SqliteDurableStateStore.__init__

    def readonly_only(store, *args, **kwargs):
        assert kwargs.get("read_only") is True, "recovery opened a writable database"
        return initialize(store, *args, **kwargs)

    monkeypatch.setattr(SqliteDurableStateStore, "__init__", readonly_only)


def test_original_service_materialization_tool_is_discoverable():
    server = load_chem_mcp_server()
    module = import_module("servers.vasp_submission_materialization")
    found = {tool.name: tool for tool in module.tools()}
    assert "vasp_submission_materialization" in found
    assert "vasp_submission_materialization" in server.build_tools("vasp")


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_original_archive_publishes_one_original_file_and_completed_recovery_is_readonly(
    materialization_case, monkeypatch, mode
):
    case = materialization_case
    (case.directory / "keep.txt").write_bytes(b"unrelated user content")
    calls = len(case.executor.calls)
    result = _call(case, mode=mode)
    assert result["status"] == "materialized", json.dumps(result, indent=2)
    assert result["materialization_complete"]
    assert not result["materialization_active"] and not result["publication_pending"]
    assert result["local_file_verified"] and result["local_files_materialized"]
    receipt = ArtifactMaterializationReceipt.model_validate(result["materialization_receipt"])
    preparation = ArtifactMaterializationPreparation.model_validate(
        result["materialization_preparation"]
    )
    assert receipt.original_artifact.model_dump(mode="json") == case.archived["original_artifact"]
    assert receipt.archived_artifact.model_dump(mode="json") == case.archived["archived_artifact"]
    assert receipt.archive_checkpoint_sha256 == case.archived["checkpoint_sha256"]
    assert receipt.original_artifact == preparation.original_artifact
    assert receipt.directory_identity == preparation.directory_identity
    assert receipt.path == case.directory / "OUTCAR"
    assert receipt.path.read_bytes() == case.content
    assert (case.directory / "keep.txt").read_bytes() == b"unrelated user content"
    assert not list(case.directory.glob(".chem-publish-*"))
    assert receipt.authorization_receipt.action == "artifact.materialize"
    assert receipt.request.authorization_ticket.runner_profile_refs == [
        ARTIFACT_MATERIALIZATION_PROFILE
    ]
    assert len(case.executor.calls) == calls
    assert not result["artifact_read_attempted"] and not result["object_write_attempted"]
    assert result["database_write_attempted"] and result["internal_ticket_issue_attempted"]
    assert result["materialization_call_attempted"]
    assert not result["can_promote_to_success"] and not result["can_release_claim"]

    Path(case.materialize_payload["materialization_project_lease_path"]).unlink()
    Path(case.archive_payload["archive_project_lease_path"]).unlink()
    _never_publish(monkeypatch)
    before = archive_cases._files(case.project.parent)
    for payload, status in (
        (_inspect_payload(case.materialize_payload, result), "inspected"),
        (case.materialize_payload, "materialized"),
    ):
        recovered = _call(case, payload, mode)
        assert recovered["status"] == status, json.dumps(recovered, indent=2)
        assert recovered["record"] == result["record"]
        assert recovered["materialization_receipt"] == result["materialization_receipt"]
        assert recovered["materialization_preparation"] == result["materialization_preparation"]
        assert recovered["local_file_verified"] and recovered["materialization_complete"]
        _assert_no_payload_writes(recovered)
        assert not recovered["database_write_attempted"]
        assert not recovered["internal_ticket_issue_attempted"]
        assert recovered["side_effects_executed"] is False
    assert len(case.executor.calls) == calls
    assert archive_cases._files(case.project.parent) == before

    inspection = _inspect_payload(case.materialize_payload, result)
    for payload in (case.materialize_payload, inspection):
        blocked = _call(case, payload | {"max_bytes": len(case.content) - 1}, mode)
        assert blocked["status"] == "BLOCK", blocked
        assert not blocked["local_file_verified"]
        _assert_no_payload_writes(blocked)
        assert not blocked["database_write_attempted"]
        assert not blocked["internal_ticket_issue_attempted"]
        assert not blocked["side_effects_executed"]
    assert archive_cases._files(case.project.parent) == before

    for replacement_content in (b"changed after completed publication", case.content):
        replacement = case.directory / "replacement"
        replacement.write_bytes(replacement_content)
        assert replacement.stat().st_ino != receipt.path.stat().st_ino
        replacement.replace(receipt.path)
        changed = archive_cases._files(case.project.parent)
        blocked = _call(case, inspection, mode)
        assert blocked["status"] == "BLOCK", blocked
        assert not blocked["local_file_verified"]
        _assert_no_payload_writes(blocked)
        assert not blocked["database_write_attempted"]
        assert not blocked["internal_ticket_issue_attempted"]
        assert not blocked["side_effects_executed"]
        assert archive_cases._files(case.project.parent) == changed
    assert len(case.executor.calls) == calls


def test_existing_names_are_never_adopted_or_overwritten(materialization_case):
    case = materialization_case
    path = case.directory / "OUTCAR"
    source = case.directory / "source"
    source.write_bytes(b"unrelated source")
    calls = len(case.executor.calls)
    for kind in ("same_bytes", "different_bytes", "directory", "symlink", "broken_symlink"):
        if kind == "directory":
            path.mkdir()
        elif kind in {"symlink", "broken_symlink"}:
            path.symlink_to(source if kind == "symlink" else case.directory / "missing")
        else:
            path.write_bytes(case.content if kind == "same_bytes" else b"different content")
        before = path.lstat()
        result = _call(case)
        _assert_blocked(result)
        _assert_no_payload_writes(result)
        assert not result["database_write_attempted"]
        after = path.lstat()
        for field in ("st_dev", "st_ino", "st_mode", "st_size", "st_mtime_ns", "st_ctime_ns"):
            assert getattr(after, field) == getattr(before, field), (kind, field)
        if kind in {"same_bytes", "different_bytes"}:
            assert path.read_bytes() == (
                case.content if kind == "same_bytes" else b"different content"
            )
        if kind in {"symlink", "broken_symlink"}:
            assert path.readlink() == (source if kind == "symlink" else case.directory / "missing")
        assert source.read_bytes() == b"unrelated source"
        path.rmdir() if kind == "directory" else path.unlink()
    assert len(case.executor.calls) == calls


def test_invalid_source_collection_and_archive_pins_never_publish(materialization_case):
    case = materialization_case
    cases = [
        {"expected_source_sha256": "0" * 64},
        {"expected_collection_sha256": "0" * 64},
        {"expected_archive_checkpoint_sha256": "0" * 64},
        {"archive_id": "artifact-archive." + "0" * 64},
        {"max_bytes": len(case.content) - 1},
        {"filename": "CONTCAR"},
        {"artifact_names": ["OUTCAR", "CONTCAR"]},
        {"max_transfer_bytes": case.materialize_payload["max_transfer_bytes"] + 1},
    ]
    calls, before = len(case.executor.calls), archive_cases._files(case.project.parent)
    for changes in cases:
        result = _call(case, case.materialize_payload | changes)
        _assert_blocked(result)
        _assert_no_payload_writes(result)
        assert not result["database_write_attempted"]
        assert not result["internal_ticket_issue_attempted"]
        assert list(case.directory.iterdir()) == []
        assert archive_cases._files(case.project.parent) == before
    assert len(case.executor.calls) == calls


def test_independent_materialization_scope_cannot_be_replaced_by_archive_scope(
    materialization_case,
):
    case = materialization_case
    path = Path(case.materialize_payload["materialization_project_lease_path"])
    original = yaml.safe_load(path.read_text())
    variants = [
        {"expires_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
        {"revoked_at": datetime.now(UTC).isoformat()},
        {"allowed_operations": ["archive"]},
        {"runner_profile_refs": [case.profile.profile_id]},
        {"expected_artifacts": ["CONTCAR"]},
        {"resource_limits": {**original["resource_limits"], "max_storage_gb": 0}},
    ]
    before_db, calls = case.output_database.read_bytes(), len(case.executor.calls)
    for updates in variants:
        path.write_text(
            yaml.safe_dump({**original, **updates}, allow_unicode=True, sort_keys=False)
        )
        result = _call(case)
        _assert_blocked(result)
        _assert_no_payload_writes(result)
        assert not result["database_write_attempted"]
        assert list(case.directory.iterdir()) == []
        assert case.output_database.read_bytes() == before_db
    path.write_text(yaml.safe_dump(original, allow_unicode=True, sort_keys=False))
    for lease in (
        str(case.directory / "missing.lease.yaml"),
        case.archive_payload["archive_project_lease_path"],
    ):
        result = _call(
            case, case.materialize_payload | {"materialization_project_lease_path": lease}
        )
        _assert_blocked(result)
        _assert_no_payload_writes(result)
        assert not result["database_write_attempted"]
        assert case.output_database.read_bytes() == before_db
    assert len(case.executor.calls) == calls


def test_destination_must_be_an_existing_separate_physical_evidence_child(materialization_case):
    case = materialization_case
    linked = case.evidence_root / "linked-directory"
    linked.symlink_to(case.directory, target_is_directory=True)
    missing = case.evidence_root / "missing-directory"
    store_root = case.evidence_root / "archive-store"
    (store_root / "child").mkdir()
    values = [
        str(case.project),
        str(case.evidence_root),
        str(missing),
        str(case.directory / ".." / "parser-inputs"),
        str(linked),
        str(store_root),
        str(store_root / "child"),
    ]
    before, calls = archive_cases._files(case.project.parent), len(case.executor.calls)
    for value in values:
        result = _call(case, case.materialize_payload | {"destination_directory": value})
        _assert_blocked(result)
        _assert_no_payload_writes(result)
        assert not result["database_write_attempted"]
        assert not result["internal_ticket_issue_attempted"]
        assert not missing.exists()
        assert archive_cases._files(case.project.parent) == before
    assert len(case.executor.calls) == calls


def test_active_original_archive_cannot_authorize_materialization(materialization_case):
    case = materialization_case
    record = case.archived["record"]
    store = SqliteDurableStateStore(database_path=case.output_database, initialize=False)
    changed = store.compare_and_set(
        DurableStateWriteRequest(
            key=record["key"],
            schema_ref=record["schema_ref"],
            expected_revision=record["revision"],
            payload=record["payload"] | {"active": True},
            recorded_at=datetime.now(UTC),
        )
    )
    assert changed.record.payload["active"] is True
    before, calls = archive_cases._files(case.project.parent), len(case.executor.calls)
    result = _call(case)
    _assert_blocked(result)
    _assert_no_payload_writes(result)
    assert not result["database_write_attempted"]
    assert not result["internal_ticket_issue_attempted"]
    assert len(case.executor.calls) == calls
    assert archive_cases._files(case.project.parent) == before


def test_four_original_archives_share_one_directory_and_reach_actual_parser(
    parse_case, monkeypatch
):
    case = parse_case
    case.module = import_module("servers.vasp_submission_archive")
    case.materializer = import_module("servers.vasp_submission_materialization")
    for module in (case.module, case.materializer):
        monkeypatch.setattr(
            module,
            "build_vasp_submission_output_source",
            case.outputs.build_vasp_submission_output_source,
        )
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(case.project))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    case.auth = import_module("servers.authorization")
    case.evidence_root = case.auth.configured_authorization_context(
        {"project_root": str(case.project)}
    )["evidence_root"]
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.evidence_root))
    case.collected = parser_cases._collect(case)
    profile = core.build_local_object_store_profile(
        profile_id="artifact.original-four.fixture",
        base_path=str(case.evidence_root / "archive-store"),
        authorization_ref="project.original-four.archive",
        max_storage_mb=1,
    )
    names = list(parser_cases.FILES)
    archive_lease = case.auth.authorization_create_project_lease(
        {
            "project_root": str(case.project),
            "evidence_root": str(case.evidence_root),
            "lease_id": "fixture.original-four.archive",
            "target": "local",
            "engines": ["vasp"],
            "allowed_operations": ["archive"],
            "runner_profile_refs": [profile.profile_id],
            "resource_budget": "storage<=1MiB",
            "walltime_budget": "00:01:00",
            "resource_limits": {
                "max_nodes": 1,
                "max_cpus": 1,
                "max_gpus": 0,
                "max_walltime_minutes": 1,
                "max_storage_gb": 1 / 1024,
            },
            "expected_artifacts": names + [name + ".archive.json" for name in names],
            "stop_condition": "stop on original source, identity or budget mismatch",
            "ttl_seconds": 600,
        }
    )
    case.archive_payload = case.payload | {
        "operation": "archive",
        "expected_source_sha256": case.collected["source_sha256"],
        "expected_collection_sha256": case.collected["collection_sha256"],
        "filename": "OUTCAR",
        "max_bytes": 8192,
        "max_total_archive_bytes": 256 * 1024,
        "archive_project_lease_path": archive_lease["lease_path"],
        "destination": {
            "profile": profile.model_dump(mode="json"),
            "namespace_policy": {
                "namespace_id": "original-four",
                "allowed_prefixes": ["raw/"],
                "max_object_bytes": 128 * 1024,
            },
            "object_key": "raw/OUTCAR",
            "idempotency_key": "fixture.four.OUTCAR",
            "operator": "fixture",
            "purpose": "original four files for actual parsing",
        },
    }
    archived = {}
    for name in names:
        content = case.parser_bytes[name]
        case.executor.responses = [
            RemoteCommandResult(
                0,
                json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-bytes.v1",
                        "filename": name,
                        "sha256": sha256(content).hexdigest(),
                        "byte_size": len(content),
                        "content_base64": base64.b64encode(content).decode("ascii"),
                    }
                ),
            )
        ]
        payload = copy.deepcopy(case.archive_payload)
        payload["filename"] = name
        payload["destination"].update(
            object_key="raw/" + name, idempotency_key="fixture.four." + name
        )
        archived[name] = archive_cases._call(case.module, payload)
        assert archived[name]["status"] == "archived", archived[name]
    case.directory = case.evidence_root / "parser-inputs"
    case.directory.mkdir()
    materialize_lease = _lease(
        case, operation="materialize", profile=ARTIFACT_MATERIALIZATION_PROFILE, filenames=names
    )
    calls, objects = (
        len(case.executor.calls),
        archive_cases._files(case.evidence_root / "archive-store"),
    )
    receipts = {}
    for name in names:
        case.materialize_payload = {
            key: value
            for key, value in case.archive_payload.items()
            if key not in {"destination", "archive_project_lease_path", "max_total_archive_bytes"}
        } | {
            "operation": "materialize",
            "filename": name,
            "archive_id": archived[name]["archive_id"],
            "expected_archive_checkpoint_sha256": archived[name]["checkpoint_sha256"],
            "destination_directory": str(case.directory),
            "materialization_project_lease_path": materialize_lease,
            "operator": "fixture",
            "purpose": "original four files for actual parsing",
        }
        materialized = _call(case)
        assert materialized["status"] == "materialized", materialized
        receipts[name] = ArtifactMaterializationReceipt.model_validate(
            materialized["materialization_receipt"]
        )
        assert (
            receipts[name].original_artifact.model_dump(mode="json")
            == archived[name]["original_artifact"]
        )
    assert {path.name: path.read_bytes() for path in case.directory.iterdir()} == case.parser_bytes
    assert len({receipt.directory_identity for receipt in receipts.values()}) == 1
    originals = {name: receipt.original_artifact for name, receipt in receipts.items()}
    handle = case.original.runner_result.run_handle
    package = case.outputs.parse_vasp_real_output_directory(
        case.outputs.VaspRealOutputDirectoryRequest(
            task_id=handle.task_id,
            run_label=handle.run_id,
            output_directory=str(case.directory),
            expected_atom_count=3,
            expected_poscar_sha256=originals["POSCAR"].sha256,
            expected_contcar_sha256=originals["CONTCAR"].sha256,
            execution_evidence_ref="fixture.original.acceptance",
        ),
        collected_artifacts=originals,
    )
    assert package.parser_quality_gate.status.value == "pass", package
    assert package.parsed_result.parser_id == "vasp.output.real_directory.v2"
    assert [item.model_dump(mode="json") for item in package.artifact_receipts] == [
        item.model_dump(mode="json") for item in originals.values()
    ]
    assert len(case.executor.calls) == calls
    assert archive_cases._files(case.evidence_root / "archive-store") == objects


def test_completed_materialization_recovers_in_new_source_process_without_any_write(
    materialization_case, tmp_path
):
    case = materialization_case
    result = _call(case)
    assert result["status"] == "materialized", result
    Path(case.materialize_payload["materialization_project_lease_path"]).unlink()
    Path(case.archive_payload["archive_project_lease_path"]).unlink()
    data = {
        "project": str(case.project),
        "resolved": case.project_authority.resolved.model_dump(mode="json"),
        "resolved_ref": case.project_authority.resolved_ref.model_dump(mode="json"),
        "evidence": case.evidence.model_dump(mode="json"),
        "evidence_ref": case.original.evidence_ref,
        "profile": case.executor.transport_profile.model_dump(mode="json"),
        "request": case.request.model_dump(mode="json"),
        "inspection": _inspect_payload(case.materialize_payload, result),
    }
    payload = tmp_path / "materialization-restart-input.json"
    payload.write_text(json.dumps(data))
    script = tmp_path / "materialization-restart.py"
    script.write_text("""import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,sys.argv[2])
import vasp_submission_factory as factory
from servers import vasp_submission_materialization as materialization,authorization
from chem_compute_core import file_output
from chem_compute_core.contracts import DomainRef
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_vasp.submission_service import VaspResolvedSubmission,VaspSubmissionEvidence
from chem_compute_ops.ssh_slurm_runner import SshSlurmTransportProfile
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
data=json.loads(Path(sys.argv[1]).read_text())
resolved=VaspResolvedSubmission.model_validate(data['resolved'])
evidence=VaspSubmissionEvidence.model_validate(data['evidence'])
profile=SshSlurmTransportProfile.model_validate(data['profile'])
evidence_ref=DomainRef(ref_id=data['evidence_ref'],ref_type='vasp_submission_evidence')
store=SimpleNamespace(read_vasp_submission_evidence_ref=lambda **kw:evidence_ref,
    resolve=lambda *a:SimpleNamespace(content=evidence))
authority=SimpleNamespace(project_root=Path(data['project']),resolved=resolved,
    resolved_ref=DomainRef.model_validate(data['resolved_ref']),store=store)
document=SimpleNamespace(settings=SimpleNamespace(transport_profile=profile),
    model_dump=lambda **kw:{'signed_config':'fixture'})
factory._load_structure_review_runtime=lambda:(None,None)
factory.load_signed_runtime_config=lambda *a:document
factory._validate_installed_runtime=lambda *a,**kw:None
factory._resolve_project_submission_authority=lambda *a,**kw:authority
def select(**kw):
    assert kw['checked_request'].model_dump(mode='json')==data['request']
factory._select_output_source_runtime=select
class ForbiddenExecutor:
    transport_profile=profile
    def run(self,**kw):
        raise AssertionError('materialization inspection used remote transport')
def forbidden(*a,**kw):
    raise AssertionError('materialization inspection attempted persistent write')
factory.OpenSshRemoteCommandExecutor=lambda *a:ForbiddenExecutor()
materialization.build_vasp_submission_output_source=factory.build_vasp_submission_output_source
LocalArtifactStoreAdapter.write=forbidden
authorization.issue_project_operation_ticket=forbidden
materialization.auth.issue_project_operation_ticket=forbidden
file_output.os.link=forbidden
initialize=SqliteDurableStateStore.__init__
def readonly(self,*a,**kw):
    assert kw.get('read_only') is True
    return initialize(self,*a,**kw)
SqliteDurableStateStore.__init__=readonly
SqliteDurableStateStore.compare_and_set=forbidden
with execution_mode_scope('assist'):
    result=materialization.vasp_submission_materialization(data['inspection'])
print(json.dumps(result))
""")
    before = archive_cases._files(case.project.parent)
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            str(payload),
            str(Path(archive_cases.output_cases.factory.__file__).parent),
        ],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=60,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    inspected = json.loads(completed.stdout)
    assert inspected["status"] == "inspected", json.dumps(inspected, indent=2)
    assert inspected["record"] == result["record"]
    assert inspected["materialization_receipt"] == result["materialization_receipt"]
    assert inspected["local_file_verified"] and inspected["materialization_complete"]
    _assert_no_payload_writes(inspected)
    assert (
        not inspected["database_write_attempted"]
        and not inspected["internal_ticket_issue_attempted"]
    )
    assert archive_cases._files(case.project.parent) == before


@pytest.mark.parametrize("fault", ["source", "lease", "archive"])
def test_change_after_preparation_stops_before_final_publication(
    materialization_case, monkeypatch, fault
):
    case = materialization_case
    from chem_compute_ops import artifact_local_materialization as runtime

    actual = runtime.materialize_archived_artifact

    def changing(request, **kwargs):
        persist = kwargs["on_prepared"]

        def prepared(value):
            persist(value)
            if fault == "source":
                case.evidence = case.evidence.model_copy(update={"scheduler_job_id": "999"})
            elif fault == "lease":
                _change_materialize_lease(case, revoked_at=datetime.now(UTC).isoformat())
            else:
                record = case.archived["record"]
                SqliteDurableStateStore(
                    database_path=case.output_database, initialize=False
                ).compare_and_set(
                    DurableStateWriteRequest(
                        key=record["key"],
                        schema_ref=record["schema_ref"],
                        expected_revision=record["revision"],
                        payload=record["payload"] | {"active": True},
                        recorded_at=datetime.now(UTC),
                    )
                )

        return actual(request, **{**kwargs, "on_prepared": prepared})

    from chem_compute_ops import durable_artifact_materialization as durable

    monkeypatch.setattr(durable, "materialize_archived_artifact", changing)
    result = _call(case)
    _assert_blocked(result)
    assert result["materialization_preparation"] is not None
    assert not (case.directory / "OUTCAR").exists()
    assert not result["object_write_attempted"] and not result["artifact_read_attempted"]
    assert not list(case.directory.glob(".chem-publish-*"))


def test_lost_publication_reply_retains_original_preparation_and_never_republishes(
    materialization_case, monkeypatch
):
    case = materialization_case
    from chem_compute_core import file_output

    actual = file_output.os.link
    links = []

    def lost(*args, **kwargs):
        links.append((args, kwargs))
        actual(*args, **kwargs)
        raise OSError("UNVERIFIED_PUBLICATION_REPLY_123")

    with monkeypatch.context() as changed:
        changed.setattr(file_output.os, "link", lost)
        result = _call(case)
    _assert_blocked(result)
    assert len(links) == 1
    assert result["publication_pending"] and result["materialization_active"]
    assert result["materialization_preparation"] is not None
    assert result["materialization_receipt"] is None
    assert "UNVERIFIED_PUBLICATION_REPLY_123" not in json.dumps(result)
    target = case.directory / "OUTCAR"
    assert target.read_bytes() == case.content
    before = archive_cases._files(case.project.parent)
    identity, calls = target.stat(), len(case.executor.calls)
    _never_publish(monkeypatch)
    for payload, status in (
        (case.materialize_payload, "BLOCK"),
        (_inspect_payload(case.materialize_payload, result), "inspected"),
    ):
        recovered = _call(case, payload)
        assert recovered["status"] == status, recovered
        assert recovered["record"] == result["record"]
        assert recovered["publication_pending"]
        assert not recovered["materialization_complete"]
        assert recovered["materialization_receipt"] is None
        _assert_no_payload_writes(recovered)
        assert not recovered["database_write_attempted"]
        assert not recovered["internal_ticket_issue_attempted"]
    assert target.stat() == identity
    assert archive_cases._files(case.project.parent) == before
    assert len(case.executor.calls) == calls


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("operation", ["materialize", "inspect"])
def test_complete_router_preview_never_opens_source(schema_case, monkeypatch, mode, operation):
    case = schema_case
    payload = copy.deepcopy(case.materialize_payload)
    if operation == "inspect":
        payload = _inspect_payload(
            payload, {"materialization_id": "artifact-materialization." + "e" * 64}
        )
    payload.pop("execute")
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("preview opened original source"),
    )
    result = case.server.invoke_mcp_tool(
        "vasp",
        "vasp_submission_materialization",
        case.server.build_tools("vasp"),
        payload,
        execution_mode=mode,
    )
    assert result["call_status"] == "ok", result
    assert result["payload"]["status"] == "planned", result
    _assert_no_payload_writes(result["payload"])
    assert not result["payload"]["database_write_attempted"]
    assert not result["payload"]["internal_ticket_issue_attempted"]


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_dry_run_and_controlled_refusal_never_open_source(schema_case, monkeypatch, mode):
    case = schema_case
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("nonexecuting request opened original source"),
    )
    result = _call(case, case.materialize_payload | {"dry_run": True}, mode)
    assert result["status"] == "planned", result
    result = _call(case, mode="controlled")
    _assert_blocked(result)
    _assert_no_payload_writes(result)


@pytest.mark.parametrize("value", [True, 1.0, "1024", -1, 8 * 1024**2 + 1])
def test_byte_budget_rejects_coercion_or_protocol_overflow(schema_case, monkeypatch, value):
    case = schema_case
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("invalid budget opened original source"),
    )
    _assert_blocked(_call(case, case.materialize_payload | {"max_bytes": value}))


@pytest.mark.parametrize(
    "field",
    [
        "checkpoint",
        "receipt",
        "preparation",
        "resume_from",
        "operation_dir",
        "project_root",
        "evidence_root",
        "state_database",
        "authorization_ticket",
        "authorization_command",
    ],
)
def test_caller_cannot_replace_fixed_state_or_authority(schema_case, monkeypatch, field):
    case = schema_case
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("forged fixed state opened original source"),
    )
    _assert_blocked(_call(case, case.materialize_payload | {field: {"forged": True}}))


@pytest.mark.parametrize(
    "field", ["destination_directory", "materialization_project_lease_path", "operator", "purpose"]
)
def test_inspection_cannot_add_publication_parameters(schema_case, monkeypatch, field):
    case = schema_case
    payload = _inspect_payload(
        case.materialize_payload, {"materialization_id": "artifact-materialization." + "e" * 64}
    )
    payload[field] = case.materialize_payload[field]
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("inspection publication parameter opened original source"),
    )
    _assert_blocked(_call(case, payload))
