"""Parse original fixed-database materializations without persistent writes."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from importlib import import_module
from pathlib import Path

import pytest
import test_vasp_submission_archive as archive_cases
import test_vasp_submission_materialization as materialization_cases
import test_vasp_submission_output_parse as parser_cases
import test_vasp_submission_outputs as output_cases
from chem_compute_core.durable_state import (
    DurableStateRecord,
    DurableStateWriteRequest,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.artifact_local_materialization import ARTIFACT_MATERIALIZATION_PROFILE
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

import chem_compute_core as core

original_submission_case = parser_cases.original_submission_case
submission_case = parser_cases.submission_case
outputs_case = parser_cases.outputs_case
parse_case = parser_cases.parse_case
parser_schema_case = parser_cases.parser_schema_case


def _pins():
    return {
        name: {
            "materialization_id": "artifact-materialization." + str(index) * 64,
            "expected_record_sha256": "a" * 64,
        }
        for index, name in enumerate(parser_cases.FILES, 1)
    }


@pytest.fixture
def local_schema_case(parser_schema_case):
    case = parser_schema_case
    case.payload |= {"parse_source": "materialized", "materializations": _pins()}
    return case


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("preview", ["default", "dry_run"])
def test_materialized_parse_preview_does_not_open_source(
    local_schema_case, monkeypatch, mode, preview
):
    case = local_schema_case
    for name in ("build_vasp_submission_output_source", "build_vasp_materialized_output_source"):
        monkeypatch.setattr(
            case.outputs, name, lambda *a, **kw: pytest.fail("preview opened original source")
        )
    payload = case.payload | {"execute": False}
    if preview == "dry_run":
        payload.update(execute=True, dry_run=True)
    with execution_mode_scope(mode):
        result = case.outputs.vasp_submission_outputs(payload)
    assert result["status"] == "planned", result
    assert not result["remote_read_attempted"]
    assert not result.get("parser_package")


@pytest.mark.parametrize("execute", [False, True])
def test_controlled_local_parse_is_refused_before_source(local_schema_case, monkeypatch, execute):
    case = local_schema_case
    for name in ("build_vasp_submission_output_source", "build_vasp_materialized_output_source"):
        monkeypatch.setattr(
            case.outputs,
            name,
            lambda *a, **kw: pytest.fail("controlled local parse opened original source"),
        )
    with execution_mode_scope("controlled"):
        result = case.outputs.vasp_submission_outputs(case.payload | {"execute": execute})
    _blocked(result)


@pytest.mark.parametrize(
    "fault",
    [
        "missing_mapping",
        "missing_file",
        "extra_file",
        "duplicate_id",
        "wrong_id",
        "wrong_record_hash",
        "remote_with_pins",
        "unknown_source",
        "collect_source",
        "pin_path",
        "pin_receipt",
        "pin_preparation",
        "pin_database",
        "caller_path",
        "caller_receipt",
        "caller_database",
        "caller_materialized_hash",
    ],
)
def test_local_parse_rejects_caller_state_and_incomplete_pins_before_source(
    local_schema_case, monkeypatch, fault
):
    case = local_schema_case
    payload = copy.deepcopy(case.payload)
    if fault == "missing_mapping":
        payload.pop("materializations")
    elif fault == "missing_file":
        payload["materializations"].pop("POSCAR")
    elif fault == "extra_file":
        payload["materializations"]["OSZICAR"] = payload["materializations"]["OUTCAR"]
    elif fault == "duplicate_id":
        payload["materializations"]["POSCAR"] = payload["materializations"]["OUTCAR"]
    elif fault == "wrong_id":
        payload["materializations"]["OUTCAR"]["materialization_id"] = "caller-state"
    elif fault == "wrong_record_hash":
        payload["materializations"]["OUTCAR"]["expected_record_sha256"] = "caller-hash"
    elif fault == "remote_with_pins":
        payload["parse_source"] = "remote"
    elif fault == "unknown_source":
        payload["parse_source"] = "directory"
    elif fault == "collect_source":
        payload["operation"] = "collect"
    elif fault.startswith("pin_"):
        payload["materializations"]["OUTCAR"][fault.removeprefix("pin_")] = "/caller/state"
    else:
        payload[fault.removeprefix("caller_")] = "/caller/state"
    for name in ("build_vasp_submission_output_source", "build_vasp_materialized_output_source"):
        monkeypatch.setattr(
            case.outputs,
            name,
            lambda *a, **kw: pytest.fail("invalid local parse request opened original source"),
        )
    _blocked(case.outputs.vasp_submission_outputs(payload))


def _call(case, payload=None, mode="assist"):
    with execution_mode_scope(mode):
        return case.outputs.vasp_submission_outputs(payload or case.local_payload)


def _blocked(result):
    parser_cases._assert_no_parse(result)
    assert not result["remote_read_attempted"]
    assert not result.get("remote_artifact_transfer_executed", False)
    assert not result.get("authorization_receipts")


def _readonly(result):
    assert not result["remote_read_attempted"]
    assert not result.get("remote_artifact_transfer_executed", False)
    assert not result["collection_write_attempted"]
    assert not result["collection_write_confirmed"]
    assert not result["local_files_materialized"]
    assert result["authorization_receipts"] == []
    assert not result["artifact_promotion_performed"]
    assert not result["can_promote_to_success"] and not result["can_release_claim"]
    assert not result["persistent_writes_performed"]
    for field in (
        "database_write_attempted",
        "object_write_attempted",
        "internal_ticket_issue_attempted",
        "artifact_read_attempted",
    ):
        assert not result[field], field


@pytest.fixture
def local_materialization_hook():
    """Optional recovery injection; ordinary parser fixtures publish normally."""
    return None


@pytest.fixture
def local_parse_case(parse_case, monkeypatch, local_materialization_hook):
    """One real original collection, four archives and four durable publications."""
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
        profile_id="artifact.original-local-parse.fixture",
        base_path=str(case.evidence_root / "archive-store"),
        authorization_ref="project.original-local-parse.archive",
        max_storage_mb=1,
    )
    names = list(parser_cases.FILES)
    lease = case.auth.authorization_create_project_lease(
        {
            "project_root": str(case.project),
            "evidence_root": str(case.evidence_root),
            "lease_id": "fixture.original-local-parse.archive",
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
    )["lease_path"]
    case.archive_payload = case.payload | {
        "operation": "archive",
        "expected_source_sha256": case.collected["source_sha256"],
        "expected_collection_sha256": case.collected["collection_sha256"],
        "filename": "OUTCAR",
        "max_bytes": 8192,
        "max_total_archive_bytes": 256 * 1024,
        "archive_project_lease_path": lease,
        "destination": {
            "profile": profile.model_dump(mode="json"),
            "namespace_policy": {
                "namespace_id": "original-local-parse",
                "allowed_prefixes": ["raw/"],
                "max_object_bytes": 128 * 1024,
            },
            "object_key": "raw/OUTCAR",
            "idempotency_key": "fixture.local-parse.OUTCAR",
            "operator": "fixture",
            "purpose": "original four files for read-only local parsing",
        },
    }
    case.archives = {}
    for name in names:
        case.executor.responses = [parser_cases._byte_response(name, case.parser_bytes[name])]
        payload = copy.deepcopy(case.archive_payload)
        payload["filename"] = name
        payload["destination"].update(
            object_key="raw/" + name, idempotency_key="fixture.local-parse." + name
        )
        result = archive_cases._call(case.module, payload)
        assert result["status"] == "archived", result
        case.archives[name] = result
    case.directory = case.evidence_root / "parser-inputs"
    case.directory.mkdir()
    materialize_lease = materialization_cases._lease(
        case, operation="materialize", profile=ARTIFACT_MATERIALIZATION_PROFILE, filenames=names
    )
    case.materialized = {}
    for name in names:
        payload = {
            key: value
            for key, value in case.archive_payload.items()
            if key not in {"destination", "archive_project_lease_path", "max_total_archive_bytes"}
        } | {
            "operation": "materialize",
            "filename": name,
            "archive_id": case.archives[name]["archive_id"],
            "expected_archive_checkpoint_sha256": case.archives[name]["checkpoint_sha256"],
            "destination_directory": str(case.directory),
            "materialization_project_lease_path": materialize_lease,
            "operator": "fixture",
            "purpose": "original four files for read-only local parsing",
        }
        with execution_mode_scope("assist"):
            if local_materialization_hook is None:
                result = case.materializer.vasp_submission_materialization(payload)
                assert result["status"] == "materialized", result
            else:
                result = local_materialization_hook(case, payload)
                assert result["status"] in {"materialized", "reconciled"}, result
        case.materialized[name] = result
    case.records = {
        name: DurableStateRecord.model_validate(result["record"])
        for name, result in case.materialized.items()
    }
    case.local_payload = case.parse_payload | {
        "parse_source": "materialized",
        "materializations": {
            name: {
                "materialization_id": result["materialization_id"],
                "expected_record_sha256": digest(result["record"]),
            }
            for name, result in case.materialized.items()
        },
    }
    Path(materialize_lease).unlink()
    Path(lease).unlink()
    case.local_source = import_module("servers.vasp_submission_materialized_source")
    monkeypatch.setattr(
        case.local_source,
        "build_vasp_materialized_output_source",
        case.outputs.build_vasp_materialized_output_source,
    )
    monkeypatch.setattr(
        import_module("servers.vasp_submission_outputs"),
        "build_vasp_materialized_output_source",
        case.outputs.build_vasp_materialized_output_source,
    )
    # Keep a dedicated test-owned writer solely for explicit latest-state drift
    # injection. Production construction and all production writes are forbidden.
    case.test_writer = SqliteDurableStateStore(database_path=case.output_database, initialize=False)
    case.test_cas = SqliteDurableStateStore.compare_and_set
    return case


def _forbid_persistent_and_remote(case, monkeypatch):
    from chem_compute_core import file_output

    def forbidden(*a, **kw):
        raise AssertionError("local parsing attempted persistent write or remote operation")

    for owner, name in (
        (case.executor, "run"),
        (output_cases.factory, "_load_structure_review_runtime"),
        (output_cases.factory, "_validate_installed_runtime"),
        (case.auth, "issue_project_operation_ticket"),
        (LocalArtifactStoreAdapter, "write"),
        (SqliteDurableStateStore, "compare_and_set"),
        (file_output.os, "link"),
    ):
        monkeypatch.setattr(owner, name, forbidden)
    initialize = SqliteDurableStateStore.__init__

    def readonly(store, *a, **kw):
        assert kw.get("read_only") is True, "local parsing opened writable database"
        return initialize(store, *a, **kw)

    monkeypatch.setattr(SqliteDurableStateStore, "__init__", readonly)


def _change_record(case, name, payload):
    old = case.records[name]
    write = case.test_cas(
        case.test_writer,
        DurableStateWriteRequest(
            key=old.key,
            schema_ref=old.schema_ref,
            expected_revision=old.revision,
            payload=payload,
            recorded_at=datetime.now(UTC),
        ),
    )
    assert write.record is not None
    case.records[name] = write.record
    return write.record


def _new_process(case, result, tmp_path):
    before = parser_cases._files(case.project.parent)
    data = {
        "project": str(case.project),
        "resolved": case.project_authority.resolved.model_dump(mode="json"),
        "resolved_ref": case.project_authority.resolved_ref.model_dump(mode="json"),
        "evidence": case.evidence.model_dump(mode="json"),
        "evidence_ref": case.original.evidence_ref,
        "profile": case.executor.transport_profile.model_dump(mode="json"),
        "request": case.request.model_dump(mode="json"),
        "replay": result["replay_request"],
    }
    payload = tmp_path / "local-parse-restart-input.json"
    payload.write_text(json.dumps(data))
    script = tmp_path / "local-parse-restart.py"
    script.write_text("""import json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,sys.argv[2])
import vasp_submission_factory as factory
from servers import vasp_submission_outputs as outputs,authorization
from servers import vasp_submission_materialized_source as local_source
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
factory._load_structure_review_runtime_for_read=lambda:(None,None)
factory.load_signed_runtime_config=lambda *a:document
factory._validate_installed_runtime=lambda *a,**kw:None
factory._validate_materialized_runtime=lambda *a,**kw:None
factory._resolve_project_submission_authority=lambda *a,**kw:authority
def select(**kw):
    assert kw['checked_request'].model_dump(mode='json')==data['request']
factory._select_project_submission_runtime=select
class ForbiddenExecutor:
    transport_profile=profile
    def run(self,**kw):
        raise AssertionError('local parsing used remote transport')
def forbidden(*a,**kw):
    raise AssertionError('local parsing attempted persistent write')
factory._load_structure_review_runtime=forbidden
factory._validate_installed_runtime=forbidden
factory.OpenSshRemoteCommandExecutor=lambda *a:ForbiddenExecutor()
outputs.build_vasp_submission_output_source=factory.build_vasp_submission_output_source
outputs.build_vasp_materialized_output_source=factory.build_vasp_materialized_output_source
local_source.build_vasp_materialized_output_source=factory.build_vasp_materialized_output_source
authorization.issue_project_operation_ticket=forbidden
LocalArtifactStoreAdapter.write=forbidden
file_output.os.link=forbidden
initialize=SqliteDurableStateStore.__init__
def readonly(self,*a,**kw):
    assert kw.get('read_only') is True
    return initialize(self,*a,**kw)
SqliteDurableStateStore.__init__=readonly
SqliteDurableStateStore.compare_and_set=forbidden
import chem_mcp_server as server
with execution_mode_scope('assist'):
    result=server.chem_compute_real_run_parse({'engine':'vasp','parser':'vasp_submission',
        'submission_output':data['replay'],'execute':True})
print(json.dumps(result))
""")
    run = subprocess.run(
        [
            sys.executable,
            str(script),
            str(payload),
            str(Path(output_cases.factory.__file__).parent),
        ],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=120,
    )
    payload.unlink(missing_ok=True)
    script.unlink(missing_ok=True)
    assert run.returncode == 0, run.stdout + run.stderr
    replay = json.loads(run.stdout)
    assert replay["status"] == "parsed", replay
    for field in (
        "parser_receipt",
        "parse_sha256",
        "materialized_source_sha256",
        "materialization_refs",
    ):
        assert replay[field] == result[field], field
    _readonly(replay)
    assert replay["temporary_snapshot_removed"]
    assert parser_cases._files(case.project.parent) == before


def test_original_local_materializations_parse_replay_and_fail_closed_without_any_write(
    local_parse_case, monkeypatch, tmp_path
):
    case = local_parse_case
    _forbid_persistent_and_remote(case, monkeypatch)
    actual = case.outputs.parse_vasp_real_output_directory
    snapshots = []

    def actual_parser(request, **kwargs):
        directory = Path(request.output_directory)
        assert directory != case.directory
        assert {path.name: path.read_bytes() for path in directory.iterdir()} == case.parser_bytes
        snapshots.append(directory)
        return actual(request, **kwargs)

    router_outputs = import_module("servers.vasp_submission_outputs")
    monkeypatch.setattr(case.outputs, "parse_vasp_real_output_directory", actual_parser)
    monkeypatch.setattr(router_outputs, "parse_vasp_real_output_directory", actual_parser)
    before, remote_calls = parser_cases._files(case.project.parent), len(case.executor.calls)
    results = []
    for mode in ("assist", "reproducible"):
        result = _call(case, mode=mode)
        assert result["status"] == "parsed", result
        package = result["parser_package"]
        assert package["parser_quality_gate"]["status"] == "pass", package
        assert package["parsed_result"]["parser_id"] == "vasp.output.real_directory.v2"
        assert (
            package["artifact_receipts"]
            == case.collected["collection"]["artifact_bundle"]["artifacts"]
        )
        assert result["parser_input_source"] == "materialized"
        assert len(result["materialized_source_sha256"]) == 64
        assert result["materialization_refs"]
        assert "output_directory" not in package
        assert result["temporary_snapshot_removed"]
        assert result["parsed_source_files"] == list(parser_cases.FILES)
        _readonly(result)
        results.append(result)
        routed = case.server.invoke_mcp_tool(
            "compute",
            "chem_compute_real_run_parse",
            case.server.build_tools("compute"),
            {
                "engine": "vasp",
                "parser": "vasp_submission",
                "submission_output": result["replay_request"],
                "execute": True,
            },
            execution_mode=mode,
        )
        assert routed["call_status"] == "ok" and routed["result_status"] == "ok", routed
        assert routed["payload"]["status"] == "parsed", routed
        assert routed["payload"]["parse_sha256"] == result["parse_sha256"]
        assert routed["payload"]["parser_receipt"] == result["parser_receipt"]
        _readonly(routed["payload"])
    assert results[0]["parse_sha256"] == results[1]["parse_sha256"]
    assert snapshots and all(not path.exists() for path in snapshots)
    assert parser_cases._files(case.project.parent) == before
    assert len(case.executor.calls) == remote_calls
    _new_process(case, results[0], tmp_path)

    from servers.vasp_submission_parser_checkpoint import inspect_vasp_parser_checkpoint

    checkpoint = inspect_vasp_parser_checkpoint(results[0]["parser_checkpoint"])
    assert checkpoint.parse_sha256 == results[0]["parse_sha256"]
    assert checkpoint.materialized_source_sha256 == results[0]["materialized_source_sha256"]
    assert set(checkpoint.materialization_refs) == set(parser_cases.FILES)
    for field in ("checkpoint_sha256", "parse_sha256"):
        tampered = copy.deepcopy(results[0]["parser_checkpoint"])
        tampered[field] = "0" * 64
        with pytest.raises(ValueError):
            inspect_vasp_parser_checkpoint(tampered)
    tampered = copy.deepcopy(results[0]["parser_checkpoint"])
    tampered["parser_package"]["parsed_result"]["data"]["output_source"] = "caller"
    with pytest.raises(ValueError):
        inspect_vasp_parser_checkpoint(tampered)

    # Every preflight failure remains local and cannot enter the actual parser.
    patches = [
        {"expected_source_sha256": "0" * 64},
        {"expected_collection_sha256": "0" * 64},
        {"max_bytes": max(map(len, case.parser_bytes.values())) - 1},
        {"max_total_parser_bytes": sum(map(len, case.parser_bytes.values())) - 1},
        {"max_transfer_bytes": case.local_payload["max_transfer_bytes"] + 1},
        {"artifact_names": list(parser_cases.FILES[:-1])},
    ]
    for field, value in (
        ("expected_record_sha256", "0" * 64),
        ("materialization_id", "artifact-materialization." + "0" * 64),
    ):
        pins = copy.deepcopy(case.local_payload["materializations"])
        pins["OUTCAR"][field] = value
        patches.append({"materializations": pins})
    count = len(snapshots)
    for patch in patches:
        blocked = _call(case, case.local_payload | patch)
        _blocked(blocked)
        assert len(snapshots) == count
        assert parser_cases._files(case.project.parent) == before

    marker = "UNVERIFIED_LOCAL_PARSER_123"
    with monkeypatch.context() as changed:
        changed.setattr(
            output_cases.factory,
            "load_signed_runtime_config",
            lambda *a, **kw: (_ for _ in ()).throw(ValueError(marker)),
        )
        blocked = _call(case)
        _blocked(blocked)
        assert marker not in json.dumps(blocked)
    blocked = _call(case, case.local_payload | {"expected_parse_sha256": "0" * 64})
    _blocked(blocked)
    assert blocked["temporary_snapshot_removed"]

    # Parsing exceptions and latest-state drift discard the complete package.
    for fault in ("parser_exception",):
        record = case.records["OUTCAR"]
        invoked = []

        with monkeypatch.context() as changed:

            def parse_then_change(
                request,
                *,
                fault=fault,
                record=record,
                invoked=invoked,
                changed=changed,
                **kwargs,
            ):
                invoked.append(Path(request.output_directory))
                if fault == "parser_exception":
                    raise ValueError(marker)
                package = actual_parser(request, **kwargs)
                _change_record(case, "OUTCAR", record.payload)
                return package

            # The direct source module and the MCP server import the parser
            # through separate module aliases; patch both call sites so this
            # branch exercises the parser-exception cleanup contract.
            changed.setattr(case.outputs, "parse_vasp_real_output_directory", parse_then_change)
            changed.setattr(router_outputs, "parse_vasp_real_output_directory", parse_then_change)

            blocked = _call(case)
        _blocked(blocked)
        assert invoked
        assert all(not path.exists() for path in invoked)
        if fault != "materialization":
            assert blocked["temporary_snapshot_removed"]
        assert marker not in json.dumps(blocked)

    # Terminal corruptions cannot be repaired by ordinary parsing. Same bytes
    # in a fresh inode still do not satisfy the original publication receipt.
    path = case.directory / "OUTCAR"
    for content, replace in (
        (b"different local bytes", False),
        (case.parser_bytes["OUTCAR"], True),
    ):
        if replace:
            replacement = case.directory / "replacement"
            replacement.write_bytes(content)
            assert replacement.stat().st_ino != path.stat().st_ino
            replacement.replace(path)
        else:
            path.write_bytes(content)
        changed_files = parser_cases._files(case.project.parent)
        blocked = _call(case)
        _blocked(blocked)
        assert parser_cases._files(case.project.parent) == changed_files
    assert all(not path.exists() for path in snapshots)
    assert len(case.executor.calls) == remote_calls
