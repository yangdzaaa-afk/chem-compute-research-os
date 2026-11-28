"""Original service submissions are the only source of native output identity."""

from __future__ import annotations

import base64
import json
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime
from hashlib import sha256
from types import SimpleNamespace

import pytest
import test_submission_lifecycle_identity as submission_fixtures
from chem_compute_core.contracts import DomainRef
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
from chem_compute_vasp.submission_service import VaspSubmissionService, read_vasp_submission_result
from tools.mcp import vasp_submission_factory as factory

original_submission_case = submission_fixtures.submission_case


@pytest.fixture
def submission_case(request):
    return request.getfixturevalue("original_submission_case")


def test_original_terminal_submission_is_read_without_replay(submission_case):
    case = submission_case
    original = case.service.submit(case.request)
    before = case.database.read_bytes()
    recovered = read_vasp_submission_result(
        state_store=SqliteDurableStateStore(database_path=case.database, read_only=True),
        request=case.request.model_copy(update={"request_id": "read-new-request"}),
        resolved=case.service._resolver.resolve(case.request),
    )
    assert recovered == original
    assert case.database.read_bytes() == before
    assert len(case.executor.calls) == 1


def test_read_only_store_never_creates_missing_database(tmp_path):
    path = tmp_path / "missing" / "state.sqlite3"
    with pytest.raises(ValueError, match=r"read.only"):
        SqliteDurableStateStore(database_path=path, read_only=True)
    assert not path.parent.exists()


@pytest.fixture
def outputs_case(submission_case, monkeypatch, tmp_path):
    case = submission_case
    case.outputs = case.server.load_server_module("vasp_submission_outputs")
    monkeypatch.setitem(sys.modules, "servers.vasp_submission_outputs", case.outputs)
    case.project = tmp_path / "original-project"
    case.output_database = case.project / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    resolved = case.service._resolver.resolve(case.request)
    resolved = resolved.model_copy(
        update={"remote_namespace": case.service._staging.expected_staged_manifest.namespace}
    )
    resolved = resolved.model_copy(
        update={
            "authorization": resolved.authorization.model_copy(
                update={
                    "allowed_actions": ["run.submit", "run.observe", "run.collect"],
                    "allowed_commands": ["sbatch submit.sh", "squeue *", "sacct *", "python3 *"],
                }
            )
        }
    )
    case.service._resolver.resolved = resolved
    state = SqliteDurableStateStore(database_path=case.output_database)
    runner = SshSlurmRunner(
        transport_profile=case.runner.transport_profile,
        executor=case.executor,
        state_store=state,
        state_namespace="vasp_submission",
    )
    original_service = case.service
    case.service = VaspSubmissionService(
        resolver=original_service._resolver,
        staging=original_service._staging,
        runner=runner,
        evidence_writer=original_service._evidence_writer,
        production_isolation_verifier=original_service._production_isolation_verifier,
        state_store=state,
        job_start_verifier=original_service._job_start_verifier,
        clock=original_service._clock,
    )
    evidence_writer = case.service._evidence_writer.record
    captured = []

    def record(evidence):
        captured.append(evidence)
        return evidence_writer(evidence)

    monkeypatch.setattr(case.service._evidence_writer, "record", record)
    case.original = case.service.submit(case.request)
    assert case.original.runner_result.run_handle is not None
    case.evidence = captured[0]
    evidence_ref = DomainRef(ref_id=case.original.evidence_ref, ref_type="vasp_submission_evidence")
    case.signed_store = SimpleNamespace(
        read_vasp_submission_evidence_ref=lambda **kwargs: evidence_ref,
        resolve=lambda *args: SimpleNamespace(content=case.evidence),
    )
    case.project_authority = SimpleNamespace(
        project_root=case.project,
        resolved=resolved,
        resolved_ref=DomainRef(
            ref_id="signed.resolved.fixture", ref_type="vasp_resolved_submission"
        ),
        store=case.signed_store,
    )
    document = SimpleNamespace(
        settings=SimpleNamespace(transport_profile=runner.transport_profile),
        model_dump=lambda **kwargs: {"signed_config": "fixture"},
    )
    monkeypatch.setattr(factory, "_load_structure_review_runtime", lambda: (object(), object()))
    monkeypatch.setattr(
        factory, "_load_structure_review_runtime_for_read", lambda: (object(), object())
    )
    monkeypatch.setattr(factory, "load_signed_runtime_config", lambda *a: document)
    monkeypatch.setattr(factory, "_validate_installed_runtime", lambda *a, **kw: None)
    monkeypatch.setattr(factory, "_validate_materialized_runtime", lambda *a, **kw: None)
    monkeypatch.setattr(
        factory, "_resolve_project_submission_authority", lambda *a, **kw: case.project_authority
    )
    selected = []

    def select(**kwargs):
        selected.append(kwargs["checked_request"])
        assert kwargs["checked_request"] == case.request

    monkeypatch.setattr(factory, "_select_project_submission_runtime", select)
    monkeypatch.setattr(factory, "_catalog_authority_store", lambda _settings: object())
    monkeypatch.setattr(factory, "OpenSshRemoteCommandExecutor", lambda *a: case.executor)
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_submission_output_source",
        factory.build_vasp_submission_output_source,
    )
    monkeypatch.setattr(
        case.outputs,
        "build_vasp_materialized_output_source",
        factory.build_vasp_materialized_output_source,
    )
    case.selected = selected
    case.payload = {
        "submission": case.request.model_dump(mode="json") | {"request_id": "read.outputs"},
        "artifact_names": ["OUTCAR"],
        "max_transfer_bytes": 4096,
        "execute": True,
    }
    case.content = b"original OUTCAR bytes\n"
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
    return case


def _collect(case):
    case.executor.responses = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, case.manifest),
    ]
    result = case.outputs.vasp_submission_outputs(case.payload)
    assert result["status"] == "collected", result
    assert result["collection_origin"] == "original_signed_submission"
    assert result["source_issuance_authenticated"] is True
    return result


def _read_payload(case, collected):
    return case.payload | {
        "operation": "read_bytes",
        "filename": "OUTCAR",
        "max_bytes": 4096,
        "expected_collection_sha256": collected["collection_sha256"],
    }


def test_original_submit_rebuild_collect_rebuild_read_bytes(outputs_case):
    case = outputs_case
    collected = _collect(case)
    artifact = collected["collection"]["artifact_bundle"]["artifacts"][0]
    handle = case.original.runner_result.run_handle
    assert artifact["artifact_id"] == f"artifact.{handle.run_id}.OUTCAR"
    assert (
        artifact["uri"]
        == f"ssh://cluster.fixture{handle.remote_execution_binding.remote_workdir}/OUTCAR"
    )
    assert artifact["producing_run_id"] == handle.run_id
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
    before = case.output_database.read_bytes()
    read = case.outputs.vasp_submission_outputs(_read_payload(case, collected))
    assert read["status"] == "ok", read
    assert read["artifact"] == artifact
    assert base64.b64decode(read["content_base64"]) == case.content
    assert read["collection"] == collected["collection"]
    assert case.output_database.read_bytes() == before
    assert len(case.executor.calls) == 4
    for target, workdir, _, _ in case.executor.calls:
        assert target == "cluster.fixture"
        assert workdir == handle.remote_execution_binding.remote_workdir
    assert case.selected and all(item == case.request for item in case.selected)


def test_rebuilt_collection_reuses_original_manifest_without_transport(outputs_case):
    case = outputs_case
    original = _collect(case)
    before = case.output_database.read_bytes()
    replay = case.outputs.vasp_submission_outputs(case.payload)
    assert replay["status"] == "collected", replay
    assert replay["collection"] == original["collection"]
    assert len(case.executor.calls) == 3
    assert case.output_database.read_bytes() == before


@pytest.mark.parametrize(
    "field", ["run_id", "remote_workdir", "target", "database_path", "run_handle"]
)
def test_caller_cannot_supply_source_identity(outputs_case, field):
    case = outputs_case
    result = case.outputs.vasp_submission_outputs(case.payload | {field: "other"})
    assert result["status"] == "BLOCK"
    assert len(case.executor.calls) == 1


@pytest.mark.parametrize("mutation", ["digest", "budget", "file", "command", "expired"])
def test_original_read_rejects_changed_plan_or_current_authority(outputs_case, mutation):
    case = outputs_case
    collected = _collect(case)
    payload = _read_payload(case, collected)
    if mutation == "digest":
        payload["expected_collection_sha256"] = "0" * 64
    elif mutation == "budget":
        payload["max_transfer_bytes"] += 1
    elif mutation == "file":
        payload["artifact_names"] += ["OSZICAR"]
    else:
        authorization = case.project_authority.resolved.authorization
        updates = (
            {"allowed_commands": ["squeue *", "sacct *"]}
            if mutation == "command"
            else {"expires_at": datetime(2000, 1, 1, tzinfo=UTC)}
        )
        case.project_authority.resolved = case.project_authority.resolved.model_copy(
            update={"authorization": authorization.model_copy(update=updates)}
        )
    result = case.outputs.vasp_submission_outputs(payload)
    assert result["status"] == "BLOCK", result
    assert len(case.executor.calls) == 3
    assert "content_base64" not in result


@pytest.mark.parametrize("mutation", ["checkpoint", "native", "evidence", "profile"])
def test_missing_or_changed_original_history_blocks_before_transport(outputs_case, mutation):
    case = outputs_case
    if mutation in {"checkpoint", "native"}:
        with sqlite3.connect(case.output_database) as db:
            scope = (
                "vasp_submission"
                if mutation == "checkpoint"
                else "ops.ssh_slurm_runs.vasp_submission"
            )
            db.execute("delete from durable_state_records where scope=?", (scope,))
    elif mutation == "evidence":
        case.evidence = case.evidence.model_copy(update={"scheduler_job_id": "999"})
    else:
        original = factory.OpenSshRemoteCommandExecutor
        profile = case.executor.transport_profile.model_copy(
            update={"ssh_target": "different.fixture"}
        )
        case.executor.transport_profile = profile
        assert original
    result = case.outputs.vasp_submission_outputs(case.payload)
    assert result["status"] == "BLOCK", result
    assert len(case.executor.calls) == 1


def test_outer_preview_cannot_be_overridden_by_nested_execute(outputs_case):
    case = outputs_case
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "submission_output": case.payload,
            "dry_run": True,
            "execute": True,
        }
    )
    assert response["status"] == "planned"
    assert not case.selected
    assert len(case.executor.calls) == 1


def test_authenticated_collection_requirement_accepts_original_signed_source(outputs_case):
    case = outputs_case
    _collect(case)
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "submission_output": case.payload,
            "execute": True,
            "require_authenticated_source": True,
        }
    )
    assert response["status"] == "collected", response
    assert response["collection_origin"] == "original_signed_submission"
    assert response["source_issuance_authenticated"] is True


def test_authenticated_collection_preview_does_not_claim_issued_source(outputs_case):
    case = outputs_case
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "submission_output": case.payload,
            "dry_run": True,
            "execute": True,
            "require_authenticated_source": True,
        }
    )
    assert response["status"] == "planned"
    assert response["source_issuance_authenticated"] is False
    assert len(case.executor.calls) == 1


def test_authenticated_collection_requirement_rejects_generic_remote_source(
    outputs_case, monkeypatch
):
    case = outputs_case
    delegated = []
    original_delegate = case.server.lifecycle_delegate_tool

    def record_delegate(**kwargs):
        delegated.append(kwargs)
        return original_delegate(**kwargs)

    monkeypatch.setattr(case.server, "lifecycle_delegate_tool", record_delegate)
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/validation/generic",
            "local_dir": "results/generic",
            "require_authenticated_source": True,
            "execute": True,
        }
    )
    assert response["status"] == "BLOCK", response
    assert response["blockers"] == ["authenticated_source_required_for_generic_collection"]
    assert response["collection_origin"] == "generic_remote_transfer"
    assert response["source_issuance_authenticated"] is False
    assert len(case.executor.calls) == 1
    assert delegated == []


def test_authenticated_collection_requirement_rejects_local_import(outputs_case):
    case = outputs_case
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "collector": "canonical_local",
            "require_authenticated_source": True,
            "execute": True,
        }
    )
    assert response == {
        "status": "BLOCK",
        "blockers": ["authenticated_source_required_for_generic_collection"],
        "collection_origin": "local_import",
        "source_issuance_authenticated": False,
    }


def test_nested_preview_also_prevents_outer_execution(outputs_case):
    case = outputs_case
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "execute": True,
            "submission_output": case.payload | {"dry_run": True},
        }
    )
    assert response["status"] == "planned"
    assert not case.selected
    assert len(case.executor.calls) == 1


def test_facade_refuses_remote_identity_overrides(outputs_case):
    case = outputs_case
    response = case.server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "execute": True,
            "submission_output": case.payload,
            "remote_workdir": "/other/run",
        }
    )
    assert response["status"] == "BLOCK"
    assert not case.selected
    assert len(case.executor.calls) == 1


@pytest.mark.parametrize("stage", ["poll", "collect", "bytes"])
def test_remote_failure_text_never_escapes_output_response(outputs_case, stage):
    case = outputs_case
    marker = "UNVERIFIED_REMOTE_PAYLOAD_123"
    payload = case.payload
    if stage == "bytes":
        collected = _collect(case)
        payload = _read_payload(case, collected)
        case.executor.responses = [RemoteCommandResult(1, marker, marker)]
    elif stage == "collect":
        case.executor.responses = [
            RemoteCommandResult(0, "COMPLETED\n"),
            RemoteCommandResult(1, marker, marker),
        ]
    else:
        case.executor.responses = [RemoteCommandResult(1, marker, marker)]
    result = case.outputs.vasp_submission_outputs(payload)
    assert result["status"] == "BLOCK", result
    assert marker not in json.dumps(result)
    assert "content_base64" not in result


def test_source_drift_after_collection_preserves_actual_write_facts(outputs_case, monkeypatch):
    case = outputs_case
    original = factory.build_vasp_submission_output_source

    def load(request, **kwargs):
        result = original(request, **kwargs)
        if not kwargs.get("writable"):
            return factory.VaspSubmissionOutputSource(
                submission=result.submission,
                authorization=result.authorization,
                runner=result.runner,
                source_sha256="0" * 64,
            )
        return result

    monkeypatch.setattr(case.outputs, "build_vasp_submission_output_source", load)
    case.executor.responses = [
        RemoteCommandResult(0, "COMPLETED\n"),
        RemoteCommandResult(0, case.manifest),
    ]
    result = case.outputs.vasp_submission_outputs(case.payload)
    assert result["status"] == "BLOCK", result
    assert result["collection_write_attempted"] is True
    assert result["collection_write_confirmed"] is True
    assert result["local_files_materialized"] is False
    assert "content_base64" not in result


def test_current_completed_state_required_before_first_collection(outputs_case):
    case = outputs_case
    case.executor.responses = [RemoteCommandResult(0, "RUNNING\n")]
    result = case.outputs.vasp_submission_outputs(case.payload)
    assert result["status"] == "BLOCK", result
    assert result["blockers"] == ["original_run_not_completed"]
    assert len(case.executor.calls) == 2


@pytest.mark.parametrize(
    "mutation",
    ["original_request", "intent", "namespace", "input_manifest", "missing_evidence_root"],
)
def test_source_binding_refuses_other_or_incomplete_originals(outputs_case, monkeypatch, mutation):
    from chem_compute_core.durable_state import durable_state_payload_sha256

    case = outputs_case
    if mutation in {"original_request", "intent"}:
        with sqlite3.connect(case.output_database) as db:
            row = db.execute(
                "select payload_json from durable_state_records where scope='vasp_submission'"
            ).fetchone()
            payload = json.loads(row[0])
            if mutation == "original_request":
                payload["request"]["request_id"] = "different-original-request"
                payload["terminal_result"]["request"]["request_id"] = "different-original-request"
            else:
                payload["terminal_result"] = None
                payload["saga"]["state"] = "submitting"
            db.execute(
                "update durable_state_records set payload_json=?,payload_sha256=? where scope='vasp_submission'",
                (json.dumps(payload), durable_state_payload_sha256(payload)),
            )
    elif mutation == "missing_evidence_root":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    elif mutation == "namespace":
        case.project_authority.resolved = case.project_authority.resolved.model_copy(
            update={"remote_namespace": "different/task"}
        )
    else:
        manifest = case.project_authority.resolved.expected_local_manifest
        changed = manifest.model_copy(update={"namespace": "different/source"})
        case.project_authority.resolved = case.project_authority.resolved.model_copy(
            update={"expected_local_manifest": changed}
        )
    result = case.outputs.vasp_submission_outputs(case.payload)
    assert result["status"] == "BLOCK", result
    assert len(case.executor.calls) == 1


def test_router_and_domain_schemas_validate_without_calling_source(outputs_case):
    from jsonschema import Draft202012Validator

    case = outputs_case
    direct = case.outputs.tools()[0]
    Draft202012Validator.check_schema(direct.input_schema)
    Draft202012Validator(direct.input_schema).validate(case.payload)
    tool = next(
        item
        for item in case.server.compute_router_tools()
        if item.name == "chem_compute_real_run_collect"
    )
    Draft202012Validator.check_schema(tool.input_schema)
    Draft202012Validator(tool.input_schema).validate(
        {
            "engine": "vasp",
            "collector": "vasp_submission",
            "submission_output": case.payload,
        }
    )
    assert not case.selected


def test_new_source_process_reads_original_collection_and_bytes(outputs_case, tmp_path):
    case = outputs_case
    collected = _collect(case)
    payload = {
        "project": str(case.project),
        "resolved": case.project_authority.resolved.model_dump(mode="json"),
        "resolved_ref": case.project_authority.resolved_ref.model_dump(mode="json"),
        "evidence": case.evidence.model_dump(mode="json"),
        "evidence_ref": case.original.evidence_ref,
        "profile": case.executor.transport_profile.model_dump(mode="json"),
        "request": case.request.model_dump(mode="json"),
        "output_request": _read_payload(case, collected),
        "content": base64.b64encode(case.content).decode("ascii"),
    }
    payload_path = tmp_path / "new-process-input.json"
    payload_path.write_text(json.dumps(payload))
    script = tmp_path / "new-process-read.py"
    script.write_text("""import base64,json,sys
from pathlib import Path
from types import SimpleNamespace
sys.path.insert(0,sys.argv[2])
import vasp_submission_factory as factory
from servers import vasp_submission_outputs as outputs
from chem_compute_core.contracts import DomainRef
from chem_compute_vasp.submission_service import VaspResolvedSubmission,VaspSubmissionEvidence
from chem_compute_ops.ssh_slurm_runner import SshSlurmTransportProfile,RemoteCommandResult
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
factory._catalog_authority_store=lambda _settings:object()
class Executor:
    transport_profile=profile
    calls=[]
    def run(self,**kw):
        assert kw['target']==profile.ssh_target
        assert kw['command'][0]=='python3'
        self.calls.append(kw)
        content=base64.b64decode(data['content'])
        from hashlib import sha256
        return RemoteCommandResult(0,json.dumps({
            'schema_version':'chem.compute.remote-artifact-bytes.v1','filename':'OUTCAR',
            'sha256':sha256(content).hexdigest(),'byte_size':len(content),
            'content_base64':data['content']}))
executor=Executor()
factory.OpenSshRemoteCommandExecutor=lambda *a:executor
outputs.build_vasp_submission_output_source=factory.build_vasp_submission_output_source
result=outputs.vasp_submission_outputs(data['output_request'])
assert result['status']=='ok',result
assert len(executor.calls)==1
print(json.dumps(result))
""")
    before = case.output_database.read_bytes()
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            str(payload_path),
            str(factory.Path(factory.__file__).parent),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    output = json.loads(result.stdout)
    assert output["collection"] == collected["collection"]
    assert base64.b64decode(output["content_base64"]) == case.content
    assert case.output_database.read_bytes() == before
