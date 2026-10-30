"""Source tools read one original completed artifact under current project authority."""

import base64
import copy
import json
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
from test_fixed_state_reconciliation_mcp import _invoke as reconcile
from test_fixed_state_reconciliation_mcp import reconciliation_case as reconciliation_case
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import accepted_case as accepted_case
from test_project_fixed_state_lifecycle import bound_case as bound_case
from test_project_fixed_state_lifecycle import lease_context as lease_context
from test_project_fixed_state_lifecycle import preparation_case as preparation_case
from test_project_fixed_state_lifecycle import project_authority_case as project_authority_case
from test_project_fixed_state_lifecycle import publication_case as publication_case
from test_project_fixed_state_lifecycle import queued_publication as queued_publication
from test_project_mcp_router import load_chem_mcp_server


def test_original_artifact_byte_read_is_a_callable_source_tool():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == "ml_train_read_vasp_state_artifact"), None)
    assert tool is not None, "completed-state original bytes have no source tool"
    assert not tool.annotations["readOnlyHint"]  # Internal current-operation ticket may be written.
    assert tool.input_schema["additionalProperties"] is False


@pytest.fixture
def byte_case(request, reconciliation_case):
    c = reconciliation_case
    content = getattr(request, "param", b"OUTCAR")
    manifest = json.loads(c["responses"][-1].stdout)
    for item in manifest["artifacts"]:
        if item["filename"] == "OUTCAR":
            item.update(sha256=sha256(content).hexdigest(), byte_size=len(content))
    c["responses"][-1] = RemoteCommandResult(0, json.dumps(manifest))
    completed = reconcile(c)
    assert completed["result_status"] == "ok", completed
    runtime = copy.deepcopy(c["request"]["runtime"])
    runtime.pop("ticket_paths")
    payload = {
        **copy.deepcopy(c["request"]),
        "runtime": runtime,
        "expected_runtime_sha256": sha(runtime),
        "filename": "OUTCAR",
        "max_bytes": 4096,
        "expected_collection_sha256": completed["result"]["collection_result_sha256"],
        "project_lease_path": str(c["base"]["lease"]),
    }
    c["read_payload"] = payload
    c["collection"] = completed["result"]["collection_result"]
    c["content"] = content
    c["responses"][:] = [
        RemoteCommandResult(
            0,
            json.dumps(
                {
                    "schema_version": "chem.compute.remote-artifact-bytes.v1",
                    "filename": "OUTCAR",
                    "sha256": sha256(content).hexdigest(),
                    "byte_size": len(content),
                    "content_base64": base64.b64encode(content).decode("ascii"),
                }
            ),
        )
    ]
    return c


def read(c, mode=None):
    return _call(
        Path(c["base"]["config"].project_root),
        "ml_train_read_vasp_state_artifact",
        c["read_payload"],
        mode or c["base"]["base"]["mode"],
    )


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize(
    "byte_case", [b"OUTCAR", b"", b"\0\xffbinary"], ids=["text", "empty", "binary"], indirect=True
)
def test_current_project_tool_reads_original_bytes_without_queue_or_runtime_writes(byte_case):
    c = byte_case
    runtime = c["read_payload"]["runtime"]
    paths = [Path(runtime[n + "_database_path"]) for n in ("runner", "adapter", "dispatcher")]
    before = {p: p.read_bytes() for p in paths}
    result = read(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert base64.b64decode(value["content_base64"], validate=True) == c["content"]
    original = next(
        a for a in c["collection"]["artifact_bundle"]["artifacts"] if a["uri"].endswith("/OUTCAR")
    )
    assert value["original_artifact"] == original
    assert value["collection_result_sha256"] == sha(c["collection"])
    assert value["authorization_receipt"]["action"] == "run.collect"
    assert value["authorization_receipt"]["gate_status"] == "pass"
    assert [call[2][0] for call in c["executors"][-1].calls] == ["python3"]
    assert not value["queue_mutation_performed"]
    assert not value["local_files_materialized"]
    assert not value["artifacts_archived"]
    assert before == {p: p.read_bytes() for p in paths}
    ticket = Path(value["authorization_ticket_path"])
    original_ticket = ticket.read_bytes()
    assert read(c)["result_status"] == "ok"
    assert ticket.read_bytes() == original_ticket


def _transport_calls(c):
    return sum(len(e.calls) for e in c["executors"])


def _repin(c):
    c["read_payload"]["expected_runtime_sha256"] = sha(c["read_payload"]["runtime"])


@pytest.mark.parametrize(
    "filename", ["POSCAR", "INCAR", "KPOINTS", "POTCAR", "vasprun.xml", "CONTCAR"]
)
def test_each_other_original_file_retains_its_identity_and_role(byte_case, filename):
    c = byte_case
    c["read_payload"]["filename"] = filename
    content = filename.encode()
    response = json.loads(c["responses"][0].stdout)
    response.update(
        filename=filename,
        sha256=sha256(content).hexdigest(),
        byte_size=len(content),
        content_base64=base64.b64encode(content).decode("ascii"),
    )
    c["responses"][:] = [RemoteCommandResult(0, json.dumps(response))]
    result = read(c)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert base64.b64decode(value["content_base64"], validate=True) == content
    assert value["original_artifact"] == next(
        a
        for a in c["collection"]["artifact_bundle"]["artifacts"]
        if a["uri"].endswith("/" + filename)
    )


@pytest.mark.parametrize(
    "fault",
    [
        "runtime_hash",
        "admission_hash",
        "filename",
        "boolean_budget",
        "response_cap",
        "extra",
        "task",
        "context",
        "configuration_mode",
        "namespace",
        "collection_hash",
        "byte_budget",
        "missing_store",
        "store_symlink",
    ],
)
def test_invalid_source_or_request_is_refused_before_byte_transport(byte_case, tmp_path, fault):
    c = byte_case
    payload = c["read_payload"]
    runtime = payload["runtime"]
    if fault == "runtime_hash":
        payload["expected_runtime_sha256"] = "0" * 64
    elif fault == "admission_hash":
        payload["admission_request_sha256"] = "0" * 64
    elif fault == "filename":
        payload["filename"] = "../OUTCAR"
    elif fault == "boolean_budget":
        payload["max_bytes"] = True
    elif fault == "response_cap":
        payload["max_bytes"] = 8 * 1024**2 + 1
    elif fault == "extra":
        payload["command"] = ["untrusted", "program"]
    elif fault == "task":
        payload["task_id"] = "unrelated.task"
    elif fault == "context":
        other_project = tmp_path / "other-project"
        other_project.mkdir()
        runtime["authorization_context"]["project_root"] = str(other_project)
        _repin(c)
    elif fault == "configuration_mode":
        runtime["configuration"]["execution_mode"] = "reproducible"
        _repin(c)
    elif fault == "namespace":
        runtime["runner_state_namespace"] = "unrelated.namespace"
        _repin(c)
    elif fault == "collection_hash":
        payload["expected_collection_sha256"] = "0" * 64
    elif fault == "byte_budget":
        payload["max_bytes"] = 5
    else:
        path = Path(runtime["runner_database_path"])
        if fault == "store_symlink":
            moved = path.with_name("moved.sqlite3")
            path.rename(moved)
            path.symlink_to(moved)
        else:
            runtime["runner_database_path"] = str(path.with_name("missing.sqlite3"))
            _repin(c)
    before = _transport_calls(c)
    result = read(c)
    assert result["result_status"] != "ok", result
    assert "content_base64" not in (result.get("result") or {})
    assert _transport_calls(c) == before
    if result.get("result") is not None:
        assert not result["result"]["artifact_read_attempted"]


def test_controlled_mode_cannot_invoke_byte_transport(byte_case):
    before = _transport_calls(byte_case)
    result = read(byte_case, "controlled")
    assert result["result_status"] != "ok", result
    assert _transport_calls(byte_case) == before


@pytest.mark.parametrize(
    "fault", ["missing_collection", "outside_lease", "linked_lease", "application_target"]
)
def test_missing_original_history_or_current_scope_never_falls_back_to_transport(
    byte_case, tmp_path, monkeypatch, fault
):
    import sqlite3
    from contextlib import closing

    c = byte_case
    if fault == "missing_collection":
        with closing(sqlite3.connect(c["read_payload"]["runtime"]["runner_database_path"])) as db:
            db.execute(
                "delete from durable_state_records where scope like 'ops.ssh_slurm_collections.%'"
            )
            db.commit()
    elif fault in {"outside_lease", "linked_lease"}:
        original = Path(c["read_payload"]["project_lease_path"])
        path = tmp_path / "outside-lease.yaml"
        if fault == "outside_lease":
            path.write_bytes(original.read_bytes())
        else:
            path.symlink_to(original)
        c["read_payload"]["project_lease_path"] = str(path)
    else:
        profile = c["module"]._transport_profile()
        monkeypatch.setattr(
            c["module"],
            "_transport_profile",
            lambda: profile.model_copy(update={"ssh_target": "other.invalid"}),
        )
    before = _transport_calls(c)
    result = read(c)
    assert result["result_status"] != "ok", result
    assert "content_base64" not in result["result"]
    assert not result["result"]["artifact_read_attempted"]
    assert _transport_calls(c) == before


@pytest.mark.parametrize(
    "fault",
    [
        "expired",
        "revoked",
        "target",
        "operation",
        "profile",
        "storage",
        "artifacts",
        "artifact_glob",
        "malformed_artifacts",
        "future_created",
        "nonfinite_storage",
    ],
)
def test_current_parent_limits_are_enforced_after_automatic_ticket_derivation(byte_case, fault):
    from datetime import UTC, datetime, timedelta

    from test_project_fixed_state_lifecycle import _change

    c = byte_case
    base = c["base"]
    limits = dict(base["args"]["resource_limits"])
    changes = {
        "expired": {"expires_at": (datetime.now(UTC) - timedelta(days=1)).isoformat()},
        "revoked": {"revoked_at": datetime.now(UTC).isoformat()},
        "target": {"target": "unrelated.invalid"},
        "operation": {"allowed_operations": ["observe"]},
        "profile": {"runner_profile_refs": ["other.profile"]},
        "storage": {"resource_limits": {**limits, "max_storage_gb": 1 / 1024**3}},
        "artifacts": {"expected_artifacts": ["vasprun.xml"]},
        "artifact_glob": {"expected_artifacts": ["*.xml"]},
        "malformed_artifacts": {"expected_artifacts": ["*", {"wrong": "type"}]},
        "future_created": {"created_at": (datetime.now(UTC) + timedelta(days=1)).isoformat()},
        "nonfinite_storage": {"resource_limits": {**limits, "max_storage_gb": "nan"}},
    }[fault]
    _change(base["lease"], **changes)
    before = _transport_calls(c)
    result = read(c)
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert value["internal_ticket_issue_attempted"]
    assert not value["artifact_read_attempted"]
    assert "content_base64" not in value
    assert _transport_calls(c) == before


def test_manifest_ticket_is_not_byte_permission_and_new_byte_ticket_is_not_manifest_permission(
    byte_case,
):
    from chem_compute_core.contracts import ArtifactReceipt
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    c = byte_case
    base = c["base"]
    artifact = ArtifactReceipt.model_validate(
        next(
            a
            for a in c["collection"]["artifact_bundle"]["artifacts"]
            if a["uri"].endswith("/OUTCAR")
        )
    )
    with pytest.raises(ValueError, match="exact run commands"):
        base["resolver"].for_artifact_bytes(base["handle"], filename="OUTCAR", artifact=artifact)
    manifest_path = Path(base["paths"]["run.collect"])
    old_manifest = manifest_path.read_bytes()
    result = read(c)
    assert result["result_status"] == "ok", result
    ticket_path = result["result"]["authorization_ticket_path"]
    assert ticket_path != str(manifest_path)
    assert manifest_path.read_bytes() == old_manifest
    resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
        **{**base["options"], "ticket_paths": {"run.collect": ticket_path}}
    )
    assert resolver.for_artifact_bytes(
        base["handle"], filename="OUTCAR", artifact=artifact
    ).allowed_actions == ["run.collect"]
    with pytest.raises(ValueError, match="exact run commands"):
        resolver(base["handle"], "run.collect")
    with pytest.raises(ValueError):
        resolver.for_artifact_bytes(
            base["handle"],
            filename="OUTCAR",
            artifact=artifact.model_copy(update={"sha256": "0" * 64}),
        )


@pytest.mark.parametrize("fault", ["timeout", "exit", "wrong_bytes", "wrong_filename"])
def test_failed_byte_read_returns_no_content_and_retains_actual_authority(byte_case, fault):
    c = byte_case
    if fault == "timeout":
        response = RemoteCommandResult(0, "", timed_out=True)
    elif fault == "exit":
        response = RemoteCommandResult(1, "", stderr="synthetic read failed")
    else:
        payload = json.loads(c["responses"][0].stdout)
        payload["content_base64" if fault == "wrong_bytes" else "filename"] = (
            "eHh4eHh4" if fault == "wrong_bytes" else "INCAR"
        )
        response = RemoteCommandResult(0, json.dumps(payload))
    c["responses"][:] = [response]
    before = _transport_calls(c)
    result = read(c)
    assert result["result_status"] != "ok", result
    value = result["result"]
    assert value["artifact_read_attempted"]
    assert "content_base64" not in value
    assert _transport_calls(c) == before + 1
    if fault in {"timeout", "exit"}:
        assert value["authorization_receipt"]["gate_status"] == "pass"
    assert value["side_effects_executed"] is None


@pytest.mark.parametrize("stream", ["stdout", "stderr"])
def test_failed_transport_output_does_not_release_unverified_payload_in_error(byte_case, stream):
    c = byte_case
    unverified = "UNVERIFIED_REMOTE_PAYLOAD"
    c["responses"][:] = [RemoteCommandResult(1, **{stream: unverified})]
    result = read(c)
    assert result["result_status"] != "ok", result
    assert unverified not in json.dumps(result)
    assert result["result"]["authorization_receipt"]["gate_status"] == "pass"
    assert result["result"]["artifact_read_attempted"]


@pytest.mark.parametrize(
    "fault",
    [
        "publication",
        "revocation",
        "original_collection",
        "output_artifact",
        "output_collection",
        "output_bytes",
        "actual_authority",
    ],
)
def test_drift_during_byte_transport_does_not_release_content(byte_case, monkeypatch, fault):
    import sqlite3
    from contextlib import closing
    from dataclasses import replace
    from datetime import UTC, datetime

    from test_project_fixed_state_lifecycle import _change

    c = byte_case
    factory = c["module"]._runner

    def runner(*args):
        bottom = factory(*args)
        original = bottom.read_artifact_bytes

        def changed(*args, **kwargs):
            result = original(*args, **kwargs)
            if fault == "publication":
                path = Path(c["base"]["config"].publication_binding_path)
                path.write_bytes(path.read_bytes() + b" ")
            elif fault == "revocation":
                _change(c["base"]["lease"], revoked_at=datetime.now(UTC).isoformat())
            elif fault == "original_collection":
                with closing(
                    sqlite3.connect(c["read_payload"]["runtime"]["runner_database_path"])
                ) as db:
                    db.execute(
                        "delete from durable_state_records where scope like 'ops.ssh_slurm_collections.%'"
                    )
                    db.commit()
            elif fault == "output_artifact":
                result = replace(
                    result,
                    artifact=result.artifact.model_copy(update={"artifact_id": "artifact.spoofed"}),
                )
            elif fault == "output_collection":
                result = replace(result, collection_result_sha256="0" * 64)
            elif fault == "output_bytes":
                result = replace(result, content=b"XXXXXX")
            else:
                read_receipt = bottom.get_authorization_receipt
                bottom.get_authorization_receipt = lambda ref: read_receipt(ref).model_copy(
                    update={"command": "unrelated command"}
                )
            return result

        bottom.read_artifact_bytes = changed
        return bottom

    monkeypatch.setattr(c["module"], "_runner", runner)
    before = _transport_calls(c)
    result = read(c)
    assert result["result_status"] != "ok", result
    assert "content_base64" not in result["result"]
    assert result["result"]["artifact_read_attempted"]
    assert result["result"]["authorization_receipt"]["gate_status"] == "pass"
    assert _transport_calls(c) == before + 1


@pytest.mark.parametrize("byte_case", [b""], ids=["empty"], indirect=True)
def test_single_empty_file_uses_current_zero_storage_budget(byte_case):
    from test_project_fixed_state_lifecycle import _change

    c = byte_case
    limits = dict(c["base"]["args"]["resource_limits"])
    _change(c["base"]["lease"], resource_limits={**limits, "max_storage_gb": 0})
    c["read_payload"]["max_bytes"] = 0
    result = read(c)
    assert result["result_status"] == "ok", result
    assert result["result"]["content_base64"] == ""
    assert result["result"]["original_artifact"]["byte_size"] == 0


def test_completed_sources_are_readable_in_a_new_source_router_process(byte_case, tmp_path):
    import os
    import subprocess
    import sys

    c = byte_case
    config = {
        "arguments": c["read_payload"],
        "profile": c["executors"][-1].transport_profile.model_dump(mode="json"),
        "response": c["responses"][0].stdout,
    }
    source = tmp_path / "restart-request.json"
    source.write_text(json.dumps(config))
    script = tmp_path / "read_after_restart.py"
    script.write_text("""import json
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[2])
from test_project_mcp_router import load_chem_mcp_server
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner, SshSlurmTransportProfile, RemoteCommandResult
router = load_chem_mcp_server()
from servers import ml_state_reconciliation as runtime
c = json.loads(Path(sys.argv[1]).read_text())
profile = SshSlurmTransportProfile.model_validate(c['profile'])
calls = []
class Fake:
    transport_profile = profile
    def run(self, **kwargs):
        calls.append(kwargs)
        if kwargs['command'][0] != 'python3':
            raise AssertionError('unexpected submit/observe command')
        return RemoteCommandResult(0, c['response'])
runtime._transport_profile = lambda: profile
runtime._runner = lambda p, store, namespace: SshSlurmRunner(transport_profile=p, executor=Fake(), state_store=store, state_namespace=namespace)
result = router.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_read_vasp_state_artifact','execution_mode':'assist','arguments':c['arguments']})
print(json.dumps({'result':result,'calls':len(calls)}))
""")
    runtime = c["read_payload"]["runtime"]
    paths = [Path(runtime[n + "_database_path"]) for n in ("runner", "adapter", "dispatcher")]
    snapshots = {p: p.read_bytes() for p in paths}
    completed = subprocess.run(
        [sys.executable, str(script), str(source), str(Path(__file__).resolve().parent)],
        capture_output=True,
        text=True,
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        timeout=45,
    )
    assert completed.returncode == 0, completed.stderr
    result = json.loads(completed.stdout)
    assert result["result"]["result_status"] == "ok", result
    assert result["calls"] == 1
    value = result["result"]["result"]
    assert base64.b64decode(value["content_base64"]) == c["content"]
    assert value["collection_result_sha256"] == sha(c["collection"])
    assert snapshots == {p: p.read_bytes() for p in paths}
