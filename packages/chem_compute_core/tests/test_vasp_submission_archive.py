"""Archive original service output bytes into an external local ArtifactStore."""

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
from urllib.parse import unquote, urlsplit

import pytest
import test_vasp_submission_outputs as output_cases
import yaml
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
from test_project_mcp_router import load_chem_mcp_server

import chem_compute_core as core

original_submission_case = output_cases.original_submission_case
submission_case = output_cases.submission_case
outputs_case = output_cases.outputs_case


def _call(module, payload, mode="assist"):
    with execution_mode_scope(mode):
        return module.vasp_submission_archive(payload)


def _files(root):
    return {
        str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()
    }


def _uri_path(uri):
    return Path(unquote(urlsplit(uri).path))


def _change_lease(case, **updates):
    path = Path(case.archive_payload["archive_project_lease_path"])
    current = yaml.safe_load(path.read_text())
    current.update(updates)
    path.write_text(yaml.safe_dump(current, allow_unicode=True, sort_keys=False))


def _assert_blocked(result):
    assert result["status"] == "BLOCK", json.dumps(result, indent=2)
    assert not result.get("complete", False)
    assert not result.get("can_promote_to_success", False)
    assert not result.get("can_release_claim", False)


@pytest.fixture
def archive_case(outputs_case, monkeypatch):
    case = outputs_case
    case.module = import_module("servers.vasp_submission_archive")
    monkeypatch.setattr(
        case.module,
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
    case.content = b"\x00\xfforiginal service output bytes\n"
    case.manifest = json.dumps(
        {
            "schema_version": "chem.compute.remote-artifact-manifest.v1",
            "artifacts": [
                {
                    "filename": "OUTCAR",
                    "sha256": sha256(case.content).hexdigest(),
                    "byte_size": len(case.content),
                }
            ],
        }
    )
    case.collected = output_cases._collect(case)
    case.profile = core.build_local_object_store_profile(
        profile_id="artifact.original-service.fixture",
        base_path=str(case.evidence_root / "archive-store"),
        authorization_ref="project.original-service.archive",
        max_storage_mb=1,
    )
    case.policy = core.ObjectStoreNamespacePolicy(
        namespace_id="original-service",
        allowed_prefixes=("raw/",),
        max_object_bytes=128 * 1024,
    )
    args = {
        "project_root": str(case.project),
        "evidence_root": str(case.evidence_root),
        "lease_id": "fixture.original-service.archive",
        "target": "local",
        "engines": ["vasp"],
        "allowed_operations": ["archive"],
        "runner_profile_refs": [case.profile.profile_id],
        "resource_budget": "storage<=1MiB",
        "walltime_budget": "00:01:00",
        "resource_limits": {
            "max_nodes": 1,
            "max_cpus": 1,
            "max_gpus": 0,
            "max_walltime_minutes": 1,
            "max_storage_gb": 1 / 1024,
        },
        "expected_artifacts": ["OUTCAR", "OUTCAR.archive.json"],
        "stop_condition": "stop on archive source, scope, budget or overwrite drift",
        "operator": "fixture operator",
        "purpose": "bounded original service archive test",
        "ttl_seconds": 600,
    }
    lease = case.auth.authorization_create_project_lease(args)
    assert lease["status"] == "ok", lease
    case.archive_payload = case.payload | {
        "operation": "archive",
        "expected_source_sha256": case.collected["source_sha256"],
        "expected_collection_sha256": case.collected["collection_sha256"],
        "filename": "OUTCAR",
        "max_bytes": 4096,
        "max_total_archive_bytes": 256 * 1024,
        "archive_project_lease_path": lease["lease_path"],
        "destination": {
            "profile": case.profile.model_dump(mode="json"),
            "namespace_policy": case.policy.model_dump(mode="json"),
            "object_key": "raw/service-output",
            "idempotency_key": "fixture.original-service.output",
            "operator": "fixture operator",
            "purpose": "bounded original service archive test",
        },
    }
    return case


@pytest.fixture
def schema_case():
    server = load_chem_mcp_server()
    profile = core.build_local_object_store_profile(
        profile_id="archive.preview",
        base_path="/not-opened/archive-store",
        authorization_ref="archive.preview",
        max_storage_mb=1,
    )
    return SimpleNamespace(
        server=server,
        module=import_module("servers.vasp_submission_archive"),
        payload={
            "submission": {
                "request_id": "archive.preview",
                "submission_locator": "/not-opened/original-input",
                "submission_ref": {
                    "ref_id": "input.preview",
                    "ref_type": "materialized_input_bundle",
                },
            },
            "artifact_names": ["OUTCAR"],
            "max_transfer_bytes": 4096,
            "operation": "archive",
            "expected_source_sha256": "a" * 64,
            "expected_collection_sha256": "b" * 64,
            "filename": "OUTCAR",
            "max_bytes": 4096,
            "max_total_archive_bytes": 65536,
            "archive_project_lease_path": "/not-opened/archive.lease.yaml",
            "destination": {
                "profile": profile.model_dump(mode="json"),
                "namespace_policy": {
                    "namespace_id": "preview",
                    "allowed_prefixes": ["raw/"],
                    "max_object_bytes": 65536,
                },
                "object_key": "raw/OUTCAR",
                "idempotency_key": "archive.preview",
                "operator": "preview",
                "purpose": "preview",
            },
            "execute": True,
        },
    )


def _respond(case):
    case.executor.responses = [
        RemoteCommandResult(
            0,
            json.dumps(
                {
                    "schema_version": "chem.compute.remote-artifact-bytes.v1",
                    "filename": "OUTCAR",
                    "sha256": sha256(case.content).hexdigest(),
                    "byte_size": len(case.content),
                    "content_base64": base64.b64encode(case.content).decode("ascii"),
                }
            ),
        )
    ]


def _inspect_payload(case, result):
    return {
        key: value
        for key, value in case.archive_payload.items()
        if key not in {"destination", "archive_project_lease_path", "max_total_archive_bytes"}
    } | {"operation": "inspect", "archive_id": result["archive_id"]}


def _checkpoint(result):
    from chem_compute_ops.ssh_slurm_artifact_archive import SshSlurmArtifactArchiveCheckpoint

    return SshSlurmArtifactArchiveCheckpoint.model_validate(
        result["record"]["payload"]["checkpoint"]
    )


def test_original_service_archive_tool_is_discoverable():
    server = load_chem_mcp_server()
    module = import_module("servers.vasp_submission_archive")
    found = {tool.name: tool for tool in module.tools()}
    assert "vasp_submission_archive" in found
    assert not found["vasp_submission_archive"].annotations["readOnlyHint"]
    assert "vasp_submission_archive" in server.build_tools("vasp")


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_original_service_archive_writes_actual_objects_and_recovers_readonly(
    archive_case, monkeypatch, mode
):
    case = archive_case
    _respond(case)
    original_files = _files(case.project.parent)
    writes = []
    actual_write = LocalArtifactStoreAdapter.write

    def write(store, request):
        writes.append(request.model_copy(deep=True))
        return actual_write(store, request)

    monkeypatch.setattr(LocalArtifactStoreAdapter, "write", write)
    before_calls = len(case.executor.calls)
    result = _call(case.module, case.archive_payload, mode)
    assert result["status"] == "archived", json.dumps(result, indent=2)
    assert result["complete"] and result["pending_write"] is None
    assert (
        result["original_artifact"]
        == case.collected["collection"]["artifact_bundle"]["artifacts"][0]
    )
    assert result["source_sha256"] == case.collected["source_sha256"]
    assert result["collection_sha256"] == case.collected["collection_sha256"]
    assert result["archived_artifact"]["sha256"] == sha256(case.content).hexdigest()
    assert result["archived_artifact"]["artifact_id"] != result["original_artifact"]["artifact_id"]
    assert result["archived_artifact"]["role"] == result["original_artifact"]["role"]
    assert _uri_path(result["archived_artifact"]["uri"]).read_bytes() == case.content
    assert len(writes) == 2
    assert writes[0].content == case.content
    assert writes[1].object_key == writes[0].object_key + ".archive.json"
    assert writes[0].authorization_ticket.allowed_actions == ["object_store.write"]
    assert writes[0].authorization_ticket.allowed_commands == [writes[0].authorization_command]
    checkpoint = _checkpoint(result)
    assert checkpoint.complete
    assert result["checkpoint_sha256"] == durable_state_payload_sha256(
        checkpoint.model_dump(mode="json")
    )
    assert (
        json.loads(writes[1].content)["source"]["collection_result"] == case.collected["collection"]
    )
    for receipt in (checkpoint.raw_write_receipt, checkpoint.descriptor_write_receipt):
        assert _uri_path(receipt.object_uri).is_file()
        assert _uri_path(receipt.manifest_uri).is_file()
    assert len(case.executor.calls) == before_calls + 1
    assert result["artifact_read_attempted"] and result["object_write_attempted"]
    assert result["database_write_attempted"] and result["internal_ticket_issue_attempted"]
    assert not result.get("local_files_materialized", False)
    assert not result.get("queue_mutation_performed", False)
    assert not result.get("can_promote_to_success", False)
    for path, content in original_files.items():
        if path != str(case.output_database.relative_to(case.project.parent)):
            assert (case.project.parent / path).read_bytes() == content

    _change_lease(case, expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat())
    before = _files(case.project.parent)
    calls, stored = len(case.executor.calls), len(writes)
    inspected = _call(case.module, _inspect_payload(case, result), mode)
    replayed = _call(case.module, case.archive_payload, mode)
    for recovered, status in ((inspected, "inspected"), (replayed, "archived")):
        assert recovered["status"] == status, json.dumps(recovered, indent=2)
        assert recovered["complete"]
        assert recovered["archive_id"] == result["archive_id"]
        assert recovered["checkpoint_sha256"] == result["checkpoint_sha256"]
        assert recovered["record"] == result["record"]
        assert recovered["original_artifact"] == result["original_artifact"]
        assert recovered["archived_artifact"] == result["archived_artifact"]
        assert not recovered["artifact_read_attempted"]
        assert not recovered["object_write_attempted"]
        assert not recovered["database_write_attempted"]
        assert not recovered["internal_ticket_issue_attempted"]
    assert len(case.executor.calls) == calls and len(writes) == stored
    assert _files(case.project.parent) == before

    Path(case.archive_payload["archive_project_lease_path"]).unlink()
    initialize = SqliteDurableStateStore.__init__

    def readonly_only(store, *args, **kwargs):
        assert kwargs.get("read_only") is True, "completed recovery opened writable SQLite"
        return initialize(store, *args, **kwargs)

    monkeypatch.setattr(SqliteDurableStateStore, "__init__", readonly_only)
    before = _files(case.project.parent)
    for payload, status in (
        (_inspect_payload(case, result), "inspected"),
        (case.archive_payload, "archived"),
    ):
        recovered = _call(case.module, payload, mode)
        assert recovered["status"] == status, json.dumps(recovered, indent=2)
        assert recovered["record"] == result["record"]
        assert not recovered["database_write_attempted"]
        assert not recovered["internal_ticket_issue_attempted"]
    assert len(case.executor.calls) == calls and len(writes) == stored
    assert _files(case.project.parent) == before


def test_complete_archive_inspection_recovers_in_new_source_process_without_writes(
    archive_case, tmp_path
):
    case = archive_case
    _respond(case)
    archived = _call(case.module, case.archive_payload)
    assert archived["status"] == "archived", json.dumps(archived, indent=2)
    payload = {
        "project": str(case.project),
        "resolved": case.project_authority.resolved.model_dump(mode="json"),
        "resolved_ref": case.project_authority.resolved_ref.model_dump(mode="json"),
        "evidence": case.evidence.model_dump(mode="json"),
        "evidence_ref": case.original.evidence_ref,
        "profile": case.executor.transport_profile.model_dump(mode="json"),
        "request": case.request.model_dump(mode="json"),
        "inspection": _inspect_payload(case, archived),
    }
    payload_path = tmp_path / "archive-inspection-input.json"
    payload_path.write_text(json.dumps(payload))
    script = tmp_path / "archive-inspection-restart.py"
    script.write_text("""import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,sys.argv[2])
import vasp_submission_factory as factory
from servers import vasp_submission_archive as archive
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
factory._select_project_submission_runtime=select
class ForbiddenExecutor:
    transport_profile=profile
    def run(self,**kw):
        raise AssertionError('archive inspection used remote transport')
def forbidden(*a,**kw):
    raise AssertionError('archive inspection attempted persistent write')
factory.OpenSshRemoteCommandExecutor=lambda *a:ForbiddenExecutor()
archive.build_vasp_submission_output_source=factory.build_vasp_submission_output_source
LocalArtifactStoreAdapter.write=forbidden
SqliteDurableStateStore.compare_and_set=forbidden
with execution_mode_scope('assist'):
    result=archive.vasp_submission_archive(data['inspection'])
print(json.dumps(result))
""")
    before = _files(case.project.parent)
    completed = subprocess.run(
        [
            sys.executable,
            str(script),
            str(payload_path),
            str(Path(output_cases.factory.__file__).parent),
        ],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=45,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr
    inspected = json.loads(completed.stdout)
    assert inspected["status"] == "inspected", inspected
    for name in (
        "archive_id",
        "checkpoint_sha256",
        "record",
        "original_artifact",
        "archived_artifact",
    ):
        assert inspected[name] == archived[name]
    assert not inspected["artifact_read_attempted"]
    assert not inspected["object_write_attempted"]
    assert not inspected["database_write_attempted"]
    assert not inspected["internal_ticket_issue_attempted"]
    assert _files(case.project.parent) == before


def test_machine_evidence_base_resolves_to_original_project_archive_scope(
    archive_case, monkeypatch
):
    case = archive_case
    assert case.evidence_root.parent.name == "projects"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.evidence_root.parents[1]))
    _respond(case)
    result = _call(case.module, case.archive_payload)
    assert result["status"] == "archived", json.dumps(result, indent=2)
    assert result["complete"]
    assert _uri_path(result["archived_artifact"]["uri"]).is_relative_to(case.evidence_root)
    assert _uri_path(result["archived_artifact"]["uri"]).read_bytes() == case.content


def test_unknown_archive_id_does_not_adopt_objects_or_write(archive_case):
    case = archive_case
    _respond(case)
    archived = _call(case.module, case.archive_payload)
    assert archived["status"] == "archived", archived
    before, calls = _files(case.project.parent), len(case.executor.calls)
    result = _call(
        case.module,
        _inspect_payload(case, archived) | {"archive_id": "artifact-archive." + "0" * 64},
    )
    _assert_blocked(result)
    assert not result["object_write_attempted"]
    assert not result["database_write_attempted"]
    assert len(case.executor.calls) == calls
    assert _files(case.project.parent) == before


@pytest.mark.parametrize("fault", ["filename", "artifact_names", "max_transfer_bytes"])
def test_inspection_rejects_different_original_file_or_plan_without_writes(archive_case, fault):
    case = archive_case
    _respond(case)
    archived = _call(case.module, case.archive_payload)
    assert archived["status"] == "archived", archived
    payload = _inspect_payload(case, archived)
    if fault == "filename":
        payload["filename"] = "CONTCAR"
    elif fault == "artifact_names":
        payload["artifact_names"] = ["OUTCAR", "CONTCAR"]
    else:
        payload["max_transfer_bytes"] += 1
    before, calls = _files(case.project.parent), len(case.executor.calls)
    result = _call(case.module, payload)
    _assert_blocked(result)
    assert not result["object_write_attempted"]
    assert not result["database_write_attempted"]
    assert not result["internal_ticket_issue_attempted"]
    assert len(case.executor.calls) == calls
    assert _files(case.project.parent) == before


@pytest.mark.parametrize(
    "fault", ["missing", "expired", "operation", "profile", "artifact", "budget"]
)
def test_independent_current_archive_scope_is_required_before_object_write(archive_case, fault):
    case = archive_case
    if fault == "missing":
        case.archive_payload["archive_project_lease_path"] = str(
            case.evidence_root / "missing.lease.yaml"
        )
    elif fault == "expired":
        _change_lease(case, expires_at=(datetime.now(UTC) - timedelta(days=1)).isoformat())
    elif fault == "operation":
        _change_lease(case, allowed_operations=["collect"])
    elif fault == "profile":
        _change_lease(case, runner_profile_refs=["unrelated.archive"])
    elif fault == "artifact":
        _change_lease(case, expected_artifacts=["OUTCAR"])
    else:
        lease = yaml.safe_load(Path(case.archive_payload["archive_project_lease_path"]).read_text())
        _change_lease(case, resource_limits={**lease["resource_limits"], "max_storage_gb": 0})
    before, calls = _files(case.project.parent), len(case.executor.calls)
    case.executor.responses = []
    result = _call(case.module, case.archive_payload)
    _assert_blocked(result)
    assert not (case.evidence_root / "archive-store").exists()
    assert len(case.executor.calls) == calls
    assert not result["object_write_attempted"]
    assert not result["database_write_attempted"]
    assert result["internal_ticket_issue_attempted"]
    if fault in {"missing", "expired", "operation"}:
        assert _files(case.project.parent) == before
    else:
        for path, content in before.items():
            assert (case.project.parent / path).read_bytes() == content


@pytest.mark.parametrize(
    "fault", ["source_pin", "collection_pin", "per_file_budget", "total_budget"]
)
def test_archive_preflight_rejects_original_pin_or_payload_budget(archive_case, fault):
    case = archive_case
    if fault == "source_pin":
        case.archive_payload["expected_source_sha256"] = "0" * 64
    elif fault == "collection_pin":
        case.archive_payload["expected_collection_sha256"] = "0" * 64
    else:
        field = "max_bytes" if fault == "per_file_budget" else "max_total_archive_bytes"
        case.archive_payload[field] = len(case.content) - 1
    before, calls = _files(case.project.parent), len(case.executor.calls)
    case.executor.responses = []
    _assert_blocked(_call(case.module, case.archive_payload))
    assert not (case.evidence_root / "archive-store").exists()
    assert len(case.executor.calls) == calls
    assert _files(case.project.parent) == before


def test_total_archive_budget_counts_source_descriptor(archive_case):
    case = archive_case
    case.archive_payload["max_total_archive_bytes"] = len(case.content)
    _respond(case)
    result = _call(case.module, case.archive_payload)
    _assert_blocked(result)
    assert result["artifact_read_attempted"] and result["object_write_attempted"]
    checkpoint = _checkpoint(result)
    assert checkpoint.raw_write_receipt is not None
    assert checkpoint.descriptor_write_receipt is None
    assert _uri_path(checkpoint.raw_write_receipt.object_uri).read_bytes() == case.content
    assert len(list((case.evidence_root / "archive-store").rglob("*.metadata.json"))) == 1


@pytest.mark.parametrize("fault", ["source", "authority"])
def test_source_or_current_archive_authority_drift_after_bytes_prevents_writes(
    archive_case, monkeypatch, fault
):
    case = archive_case
    _respond(case)
    run = case.executor.run

    def changed(**kwargs):
        result = run(**kwargs)
        if fault == "source":
            case.evidence = case.evidence.model_copy(update={"scheduler_job_id": "999"})
        else:
            _change_lease(case, revoked_at=datetime.now(UTC).isoformat())
        return result

    monkeypatch.setattr(case.executor, "run", changed)
    count = len(case.executor.calls)
    result = _call(case.module, case.archive_payload)
    _assert_blocked(result)
    assert len(case.executor.calls) == count + 1
    assert not (case.evidence_root / "archive-store").exists()
    assert not result["object_write_attempted"]


@pytest.mark.parametrize("stage", ["raw", "descriptor"])
def test_unknown_actual_object_write_is_retained_and_never_reissued(
    archive_case, monkeypatch, stage
):
    case = archive_case
    _respond(case)
    actual = LocalArtifactStoreAdapter.write
    writes = []

    def uncertain(store, request):
        writes.append(request.object_key)
        result = actual(store, request)
        if request.object_key.endswith(".archive.json") == (stage == "descriptor"):
            raise OSError("UNVERIFIED_ARCHIVE_WRITE_123")
        return result

    monkeypatch.setattr(LocalArtifactStoreAdapter, "write", uncertain)
    result = _call(case.module, case.archive_payload)
    _assert_blocked(result)
    assert "UNVERIFIED_ARCHIVE_WRITE_123" not in json.dumps(result)
    assert result["pending_write"] == stage
    assert result["record"] and result["archive_id"]
    checkpoint = _checkpoint(result)
    assert checkpoint.pending_write == stage
    assert (checkpoint.raw_write_receipt is not None) == (stage == "descriptor")
    assert len(writes) == (1 if stage == "raw" else 2)
    assert len(list((case.evidence_root / "archive-store").rglob("*.metadata.json"))) == len(writes)
    calls, attempted = len(case.executor.calls), list(writes)
    before = _files(case.project.parent)
    recovered = _call(case.module, case.archive_payload)
    _assert_blocked(recovered)
    assert recovered["archive_id"] == result["archive_id"]
    assert recovered["record"] == result["record"]
    assert recovered["pending_write"] == stage
    assert len(case.executor.calls) == calls and writes == attempted
    assert _files(case.project.parent) == before


@pytest.mark.parametrize("operation", ["archive", "inspect"])
@pytest.mark.parametrize("preview", ["default", "dry_run"])
def test_archive_preview_does_not_open_source_issue_tickets_or_write(
    schema_case, monkeypatch, operation, preview
):
    case = schema_case
    payload = copy.deepcopy(case.payload)
    if operation == "inspect":
        for name in ("destination", "archive_project_lease_path", "max_total_archive_bytes"):
            payload.pop(name)
        payload.update(operation="inspect", archive_id="artifact-archive." + "c" * 64)
    payload.pop("execute")
    if preview == "dry_run":
        payload.update(execute=True, dry_run=True)
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("preview opened original service source"),
    )
    result = _call(case.module, payload)
    assert result["status"] == "planned", result
    for field in (
        "artifact_read_attempted",
        "object_write_attempted",
        "database_write_attempted",
        "internal_ticket_issue_attempted",
    ):
        assert not result[field]


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_complete_router_preview_does_not_open_original_source(schema_case, monkeypatch, mode):
    case = schema_case
    payload = copy.deepcopy(case.payload)
    payload.pop("execute")
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("router preview opened original service source"),
    )
    response = case.server.invoke_mcp_tool(
        "vasp",
        "vasp_submission_archive",
        case.server.build_tools("vasp"),
        payload,
        execution_mode=mode,
    )
    assert response["call_status"] == "ok", response
    result = response["payload"]
    assert result["status"] == "planned", result
    for field in (
        "artifact_read_attempted",
        "object_write_attempted",
        "database_write_attempted",
        "internal_ticket_issue_attempted",
    ):
        assert not result[field]


@pytest.mark.parametrize(
    "field",
    [
        "project_root",
        "state_database",
        "evidence_root",
        "checkpoint",
        "resume_from",
        "operation_dir",
        "runner",
        "authorization_ticket",
    ],
)
def test_caller_cannot_supply_trusted_identity_or_checkpoint(schema_case, monkeypatch, field):
    case = schema_case
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("identity override opened source"),
    )
    _assert_blocked(_call(case.module, case.payload | {field: {"forged": True}}))


@pytest.mark.parametrize("field", ["authorization_ticket", "authorization_command"])
def test_destination_cannot_supply_its_own_write_authority(schema_case, monkeypatch, field):
    case = schema_case
    payload = copy.deepcopy(case.payload)
    payload["destination"][field] = "caller-forged"
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("caller write authority opened source"),
    )
    _assert_blocked(_call(case.module, payload))


@pytest.mark.parametrize("field", ["max_bytes", "max_total_archive_bytes"])
@pytest.mark.parametrize("value", [True, 1.0, "1024", -1])
def test_archive_budgets_require_strict_json_integers(schema_case, monkeypatch, field, value):
    case = schema_case
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("invalid archive budget opened source"),
    )
    _assert_blocked(_call(case.module, case.payload | {field: value}))


@pytest.mark.parametrize(
    ("field", "cap"), [("max_bytes", 8 * 1024**2), ("max_total_archive_bytes", 16 * 1024**2)]
)
def test_archive_budgets_reject_above_protocol_caps(schema_case, monkeypatch, field, cap):
    case = schema_case
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("oversized archive budget opened source"),
    )
    _assert_blocked(_call(case.module, case.payload | {field: cap + 1}))


@pytest.mark.parametrize(
    "field",
    [
        "expected_source_sha256",
        "expected_collection_sha256",
        "filename",
        "max_bytes",
        "max_total_archive_bytes",
        "archive_project_lease_path",
        "destination",
    ],
)
def test_archive_requires_pins_scope_and_both_budgets(schema_case, monkeypatch, field):
    case = schema_case
    payload = copy.deepcopy(case.payload)
    payload.pop(field)
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("incomplete archive request opened source"),
    )
    _assert_blocked(_call(case.module, payload))


@pytest.mark.parametrize("field", ["object_key", "idempotency_key"])
def test_destination_requires_explicit_object_identity(schema_case, monkeypatch, field):
    case = schema_case
    payload = copy.deepcopy(case.payload)
    payload["destination"].pop(field)
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("implicit destination identity opened source"),
    )
    _assert_blocked(_call(case.module, payload))


@pytest.mark.parametrize(
    "field", ["destination", "archive_project_lease_path", "max_total_archive_bytes"]
)
def test_inspection_cannot_add_new_write_parameters(schema_case, monkeypatch, field):
    case = schema_case
    payload = {
        key: value
        for key, value in case.payload.items()
        if key not in {"destination", "archive_project_lease_path", "max_total_archive_bytes"}
    } | {
        "operation": "inspect",
        "archive_id": "artifact-archive." + "c" * 64,
        field: case.payload[field],
    }
    monkeypatch.setattr(
        case.module,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("inspection write parameters opened source"),
    )
    _assert_blocked(_call(case.module, payload))
