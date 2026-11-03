"""Explicit ordinary-submission recovery confirms original publication, never republishes."""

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
import test_vasp_submission_local_parse as local_cases
import test_vasp_submission_materialization as cases
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import file_output

original_submission_case = cases.original_submission_case
outputs_case = cases.outputs_case
archive_case = cases.archive_case
materialization_case = cases.materialization_case
schema_case = cases.schema_case
parse_case = local_cases.parse_case
local_parse_case = local_cases.local_parse_case


@pytest.fixture
def submission_case(request, monkeypatch, ordinary_approval_cache):
    if request.node.originalname == (
        "test_three_complete_files_and_one_reconciled_file_reach_real_parser_and_new_process"
    ):
        return local_cases.submission_case.__wrapped__(request, monkeypatch)
    service_cases = local_cases.parser_cases.service_cases
    original = service_cases._approval_v2

    def approved(**kwargs):
        key = tuple(sorted(kwargs.items()))
        if key not in ordinary_approval_cache:
            ordinary_approval_cache[key] = original(**kwargs)
        return ordinary_approval_cache[key].model_copy(deep=True)

    monkeypatch.setattr(service_cases, "_approval_v2", approved)
    return archive_cases.submission_case.__wrapped__(request)


@pytest.fixture(scope="module")
def ordinary_approval_cache():
    """Cache only immutable synthetic approval; every runtime/database remains independent."""
    return {}


@pytest.fixture
def local_materialization_hook(monkeypatch):
    def recover_last(case, payload):
        if payload["filename"] != "POSCAR":
            return case.materializer.vasp_submission_materialization(payload)
        case.pending_publication = _lose_reply(case, monkeypatch, payload)
        retry = cases._call(case, payload)
        cases._assert_blocked(retry)
        assert retry["record"] == case.pending_publication["record"]
        case.recovery_payload = _reconcile_payload(payload, case.pending_publication)
        recovered = cases._call(case, case.recovery_payload)
        assert recovered["status"] == "reconciled", json.dumps(recovered, indent=2)
        assert recovered["record_sha256"] == digest(recovered["record"])
        return recovered

    return recover_last


def test_three_complete_files_and_one_reconciled_file_reach_real_parser_and_new_process(
    local_parse_case, monkeypatch, tmp_path
):
    case = local_parse_case
    assert [value["status"] for name, value in case.materialized.items() if name != "POSCAR"] == [
        "materialized",
        "materialized",
        "materialized",
    ]
    recovered = case.materialized["POSCAR"]
    assert recovered["status"] == "reconciled"
    assert (
        case.local_payload["materializations"]["POSCAR"]["expected_record_sha256"]
        == (recovered["record_sha256"])
    )
    local_cases._forbid_persistent_and_remote(case, monkeypatch)
    parsed = local_cases._call(case)
    assert parsed["status"] == "parsed", parsed
    package = parsed["parser_package"]
    assert package["parsed_result"]["parser_id"] == "vasp.output.real_directory.v2"
    assert package["parser_quality_gate"]["status"] == "pass"
    local_cases._new_process(case, parsed, tmp_path)
    stale = copy.deepcopy(case.local_payload)
    stale["materializations"]["POSCAR"]["expected_record_sha256"] = digest(
        case.pending_publication["record"]
    )
    blocked = local_cases._call(case, stale)
    assert blocked["status"] == "BLOCK", blocked


def _reconcile_payload(payload, pending):
    return {key: value for key, value in payload.items() if key != "destination_directory"} | {
        "operation": "reconcile",
        "materialization_id": pending["materialization_id"],
        "expected_record_sha256": digest(pending["record"]),
        "max_total_record_bytes": 128000000,
    }


def _lose_reply(case, monkeypatch, payload=None):
    original = file_output.os.link
    links = []

    def lost(*args, **kwargs):
        links.append(args)
        original(*args, **kwargs)
        raise OSError("PRIVATE_LOST_PUBLICATION_REPLY")

    with monkeypatch.context() as interrupted:
        interrupted.setattr(file_output.os, "link", lost)
        pending = cases._call(case, payload)
    cases._assert_blocked(pending)
    assert pending["publication_pending"]
    assert pending["materialization_receipt"] is None
    assert len(links) == 1
    assert "PRIVATE_LOST_PUBLICATION_REPLY" not in json.dumps(pending)
    return pending


def _forbid_publication(case, monkeypatch):
    def forbidden(*a, **kw):
        raise AssertionError("reconciliation attempted publication or remote transport")

    monkeypatch.setattr(file_output.os, "link", forbidden)
    monkeypatch.setattr(LocalArtifactStoreAdapter, "write", forbidden)
    monkeypatch.setattr(case.executor, "run", forbidden)


def _new_process_replay(case, payload, tmp_path):
    data = {
        "project": str(case.project),
        "resolved": case.project_authority.resolved.model_dump(mode="json"),
        "resolved_ref": case.project_authority.resolved_ref.model_dump(mode="json"),
        "evidence": case.evidence.model_dump(mode="json"),
        "evidence_ref": case.original.evidence_ref,
        "profile": case.executor.transport_profile.model_dump(mode="json"),
        "request": case.request.model_dump(mode="json"),
        "replay": payload,
    }
    source = tmp_path / "reconciliation-restart.json"
    source.write_text(json.dumps(data))
    script = tmp_path / "reconciliation-restart.py"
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
factory._select_project_submission_runtime=select
class ForbiddenExecutor:
    transport_profile=profile
    def run(self,**kw):
        raise AssertionError('reconciliation replay attempted transport')
def forbidden(*a,**kw):
    raise AssertionError('reconciliation replay attempted persistent write')
factory.OpenSshRemoteCommandExecutor=lambda *a:ForbiddenExecutor()
materialization.build_vasp_submission_output_source=factory.build_vasp_submission_output_source
LocalArtifactStoreAdapter.write=forbidden
authorization.issue_project_operation_ticket=forbidden
file_output.os.link=forbidden
file_output.os.unlink=forbidden
initialize=SqliteDurableStateStore.__init__
def readonly(self,*a,**kw):
    assert kw.get('read_only') is True
    return initialize(self,*a,**kw)
SqliteDurableStateStore.__init__=readonly
SqliteDurableStateStore.compare_and_set=forbidden
with execution_mode_scope('assist'):
    result=materialization.vasp_submission_materialization(data['replay'])
print(json.dumps(result))
""")
    run = subprocess.run(
        [
            sys.executable,
            str(script),
            str(source),
            str(Path(archive_cases.output_cases.factory.__file__).parent),
        ],
        capture_output=True,
        text=True,
        timeout=60,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
    )
    assert run.returncode == 0, run.stdout + run.stderr
    return json.loads(run.stdout)


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_lost_reply_requires_explicit_reconcile_and_exact_new_pin_readonly_replay(
    materialization_case, monkeypatch, mode, tmp_path
):
    case = materialization_case
    pending = _lose_reply(case, monkeypatch)
    payload = _reconcile_payload(case.materialize_payload, pending)
    before = archive_cases._files(case.directory)
    identity = (case.directory / "OUTCAR").stat()
    _forbid_publication(case, monkeypatch)
    retry = cases._call(case, mode=mode)
    cases._assert_blocked(retry)
    assert retry["record"] == pending["record"]
    recovered = cases._call(case, payload, mode)
    assert recovered["status"] == "reconciled", recovered
    assert recovered["reconciliation_confirmed"]
    assert recovered["local_file_verified"]
    assert not recovered["local_files_materialized"]
    assert recovered["database_write_attempted"]
    assert recovered["publication_confirmation_attempted"]
    assert not recovered["materialization_call_attempted"]
    assert recovered["internal_ticket_issue_attempted"]
    assert recovered["record_sha256"] == digest(recovered["record"])
    assert recovered["record_sha256"] != payload["expected_record_sha256"]
    assert recovered["materialization_complete"]
    assert not recovered["publication_pending"]
    assert not recovered["can_release_claim"]
    assert not recovered["can_promote_to_success"]
    assert archive_cases._files(case.directory) == before
    assert (case.directory / "OUTCAR").stat() == identity
    # The old preparation pin may never silently select a newer durable record.
    stale = cases._call(case, payload, mode)
    assert stale["status"] == "BLOCK", stale
    assert not stale["local_file_verified"]
    assert not stale["database_write_attempted"]
    exact = payload | {"expected_record_sha256": recovered["record_sha256"]}
    Path(payload["materialization_project_lease_path"]).unlink()
    cases._never_publish(monkeypatch)
    for budget in ("max_total_record_bytes", "max_bytes"):
        bounded = cases._call(case, exact | {budget: 0}, mode)
        assert bounded["status"] == "BLOCK", bounded
        assert not bounded["local_file_verified"]
        assert not bounded["database_write_attempted"]
        assert not bounded["internal_ticket_issue_attempted"]
        assert not bounded["materialization_call_attempted"]
    # Reconstruct the module consumer; retained state is only in the fixed SQLite database.
    case.materializer = import_module("servers.vasp_submission_materialization")
    replay = cases._call(case, exact, mode)
    assert replay["status"] == "reconciled", replay
    assert replay["record"] == recovered["record"]
    assert replay["record_sha256"] == recovered["record_sha256"]
    assert replay["reconciliation_confirmed"] and replay["local_file_verified"]
    for field in (
        "database_write_attempted",
        "internal_ticket_issue_attempted",
        "publication_confirmation_attempted",
        "materialization_call_attempted",
        "local_files_materialized",
    ):
        assert not replay[field], field
    restarted = _new_process_replay(case, exact, tmp_path)
    assert restarted["status"] == "reconciled", restarted
    assert restarted["record"] == recovered["record"]
    assert restarted["record_sha256"] == recovered["record_sha256"]
    assert restarted["reconciliation_confirmed"]
    assert restarted["local_file_verified"]
    assert not restarted["database_write_attempted"]
    assert not restarted["internal_ticket_issue_attempted"]


@pytest.mark.parametrize(
    "fault",
    [
        "source",
        "collection",
        "archive",
        "record",
        "materialization_id",
        "budget",
        "same_bytes_new_inode",
        "missing_file",
        "revoked_lease",
        "wrong_operation",
        "wrong_profile",
        "wrong_target",
        "evidence_env",
    ],
)
def test_reconcile_rejects_wrong_pins_identity_budget_or_current_scope(
    materialization_case, monkeypatch, fault
):
    case = materialization_case
    pending = _lose_reply(case, monkeypatch)
    payload = _reconcile_payload(case.materialize_payload, pending)
    fields = {
        "source": "expected_source_sha256",
        "collection": "expected_collection_sha256",
        "archive": "expected_archive_checkpoint_sha256",
        "record": "expected_record_sha256",
    }
    if fault in fields:
        payload[fields[fault]] = "0" * 64
    elif fault == "materialization_id":
        payload["materialization_id"] = "artifact-materialization." + "0" * 64
    elif fault == "budget":
        payload["max_total_record_bytes"] = 0
    elif fault == "same_bytes_new_inode":
        target = case.directory / "OUTCAR"
        replacement = case.directory / "replacement"
        replacement.write_bytes(target.read_bytes())
        replacement.replace(target)
    elif fault == "missing_file":
        (case.directory / "OUTCAR").unlink()
    elif fault == "revoked_lease":
        cases._change_materialize_lease(case, revoked_at=datetime.now(UTC).isoformat())
    elif fault == "wrong_operation":
        cases._change_materialize_lease(case, allowed_operations=["archive"])
    elif fault == "wrong_profile":
        cases._change_materialize_lease(case, runner_profile_refs=["caller.profile"])
    elif fault == "wrong_target":
        cases._change_materialize_lease(case, target="ssh")
    elif fault == "evidence_env":
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(case.project))
    before = archive_cases._files(case.directory)
    _forbid_publication(case, monkeypatch)
    result = cases._call(case, payload)
    cases._assert_blocked(result)
    assert not result["local_files_materialized"]
    assert not result["materialization_call_attempted"]
    assert not result.get("reconciliation_confirmed", False)
    assert archive_cases._files(case.directory) == before


def _schema_payload(case):
    return _reconcile_payload(
        case.materialize_payload,
        {
            "materialization_id": "artifact-materialization." + "e" * 64,
            "record": {},
        },
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("preview", ["default", "dry_run"])
@pytest.mark.parametrize("budget", [0, 128000000])
def test_public_reconcile_preview_never_opens_source(
    schema_case, monkeypatch, mode, preview, budget
):
    case = schema_case
    payload = _schema_payload(case)
    payload["max_total_record_bytes"] = budget
    payload["execute"] = preview == "dry_run"
    payload["dry_run"] = preview == "dry_run"
    tools = case.server.build_tools("vasp")

    def forbidden(*a, **kw):
        raise AssertionError("preview opened original source or durable database")

    monkeypatch.setattr(case.materializer, "build_vasp_submission_output_source", forbidden)
    monkeypatch.setattr(SqliteDurableStateStore, "__init__", forbidden)
    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    result = case.server.invoke_mcp_tool(
        "vasp",
        "vasp_submission_materialization",
        tools,
        payload,
        execution_mode=mode,
    )
    assert result["call_status"] == "ok", result
    assert result["payload"]["status"] == "planned", result
    for field in (
        "database_write_attempted",
        "internal_ticket_issue_attempted",
        "publication_confirmation_attempted",
        "materialization_call_attempted",
        "local_files_materialized",
        "artifact_read_attempted",
    ):
        assert not result["payload"][field], field


@pytest.mark.parametrize("value", [True, 1.0, "1024", -1, 128000001])
def test_reconcile_record_budget_is_strict_before_io(schema_case, monkeypatch, value):
    case = schema_case
    payload = _schema_payload(case) | {"max_total_record_bytes": value}
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("invalid budget opened source"),
    )
    cases._assert_blocked(cases._call(case, payload))
    result = case.server.invoke_mcp_tool(
        "vasp",
        "vasp_submission_materialization",
        case.server.build_tools("vasp"),
        payload,
    )
    if result["call_status"] == "ok":
        # JSON Schema treats 1.0 as an integer; strict runtime validation rejects it.
        assert value == 1.0 and not isinstance(value, bool)
        cases._assert_blocked(result["payload"])


@pytest.mark.parametrize(
    "field",
    [
        "destination_directory",
        "state_database",
        "preparation",
        "authorization_ticket",
        "authorization_command",
        "project_root",
        "evidence_root",
    ],
)
def test_reconcile_cannot_accept_caller_paths_preparation_or_ticket(
    schema_case, monkeypatch, field
):
    case = schema_case
    payload = _schema_payload(case) | {field: "/caller/forged"}
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("forged recovery opened source"),
    )
    cases._assert_blocked(cases._call(case, payload))
    result = case.server.invoke_mcp_tool(
        "vasp",
        "vasp_submission_materialization",
        case.server.build_tools("vasp"),
        payload,
    )
    if result["call_status"] == "ok":
        # The operation-specific prohibition is enforced by the model validator.
        assert field == "destination_directory"
        cases._assert_blocked(result["payload"])


@pytest.mark.parametrize(
    "field",
    [
        "materialization_id",
        "expected_record_sha256",
        "materialization_project_lease_path",
        "operator",
        "purpose",
        "max_total_record_bytes",
    ],
)
def test_reconcile_requires_explicit_original_pin_and_current_scope_before_io(
    schema_case, monkeypatch, field
):
    case = schema_case
    payload = _schema_payload(case)
    payload.pop(field)
    monkeypatch.setattr(
        case.materializer,
        "build_vasp_submission_output_source",
        lambda *a, **kw: pytest.fail("missing recovery field opened source"),
    )
    cases._assert_blocked(cases._call(case, payload))
