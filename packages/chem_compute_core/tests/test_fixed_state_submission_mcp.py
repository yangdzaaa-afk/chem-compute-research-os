"""Explicit first submission through current source; fake transport only."""

import copy
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

import pytest
import yaml
from _mcp_router_helpers import load_chem_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_ops.remote_artifact_manifest import artifact_manifest_command
from chem_compute_ops.ssh_slurm_runner import (
    RemoteCommandResult,
    SshSlurmRunner,
    SshSlurmTransportProfile,
)
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import RecordingRemoteExecutor
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_authority import bound_case as bound_case
from test_project_fixed_state_authority import lease_context as lease_context
from test_project_fixed_state_authority import preparation_case as preparation_case
from test_project_fixed_state_authority import project_authority_case as project_authority_case
from test_project_fixed_state_authority import publication_case as publication_case
from test_project_fixed_state_authority import queued_publication as queued_publication


def test_fixed_state_submission_is_a_callable_source_tool():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == "ml_train_submit_vasp_state"), None)
    assert tool is not None, "fixed states still have no explicit first-submission source tool"
    assert not tool.annotations["readOnlyHint"]
    assert tool.input_schema["additionalProperties"] is False


@pytest.fixture
def submission_case(project_authority_case, monkeypatch):
    from servers import ml_state_submission as module
    from servers.authorization import configured_authorization_context

    c = project_authority_case
    context = c["options"]["authorization_context"]
    evidence = configured_authorization_context(context, create_directories=False)["evidence_root"]
    runtime = {
        **{
            n + "_database_path": str(evidence / (n + ".sqlite3"))
            for n in ("runner", "adapter", "dispatcher")
        },
        "runner_state_namespace": "synthetic.fixed",
        "adapter_state_namespace": "test.adapter",
        "dispatcher_state_namespace": "synthetic.project.fixed-state",
        "max_concurrent": 10,
        "configuration": c["config"].model_dump(mode="json"),
        "authorization_context": context,
        "ticket_path": str(c["ticket"]),
    }
    admission = copy.deepcopy(c["request"]["admission_request"])
    request = {
        "project_root": c["config"].project_root,
        "task_id": c["spec"].task_id,
        "admission_request": admission,
        "admission_request_sha256": sha(admission),
        "runtime": runtime,
        "expected_runtime_sha256": sha(runtime),
    }
    profile = SshSlurmTransportProfile(
        profile_id=c["spec"].runner_profile_ref,
        ssh_target="synthetic.invalid",
        remote_root="/synthetic",
        ssh_executable="/usr/bin/ssh",
        connect_timeout_seconds=1,
        command_timeout_seconds=1,
        allowed_commands=("sbatch", "squeue", "sacct", "tail", "sha256sum", "scancel", "python3"),
        source_profile_ref="synthetic.profile",
    )
    executors = []
    responses = [RemoteCommandResult(0, "Submitted batch job 4242\n")]

    def runner(profile, store, namespace):
        fake = RecordingRemoteExecutor(list(responses), profile)
        executors.append(fake)
        return SshSlurmRunner(
            transport_profile=profile, executor=fake, state_store=store, state_namespace=namespace
        )

    monkeypatch.setattr(module, "_transport_profile", lambda: profile)
    monkeypatch.setattr(module, "_runner", runner)
    return dict(
        base=c,
        request=request,
        module=module,
        profile=profile,
        executors=executors,
        responses=responses,
    )


def _invoke(c, mode=None):
    return _call(
        Path(c["base"]["config"].project_root),
        "ml_train_submit_vasp_state",
        c["request"],
        mode or c["base"]["mode"],
    )


def _repin(c):
    c["request"]["expected_runtime_sha256"] = sha(c["request"]["runtime"])


def _stores(c):
    return [
        Path(c["request"]["runtime"][n + "_database_path"])
        for n in ("runner", "adapter", "dispatcher")
    ]


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_source_tool_submits_exact_original_state_and_replay_never_submits(submission_case):
    c = submission_case
    spec = c["base"]["spec"]
    assert not any(p.exists() for p in _stores(c))
    result = _invoke(c)
    assert result["result_status"] == "ok", result
    assert result["result"]["task_record"]["state"] == "dispatched"
    assert result["result"]["task_record"]["spec"] == spec.model_dump(mode="json")
    assert all(p.is_file() for p in _stores(c))
    assert [call[2][0] for e in c["executors"] for call in e.calls] == ["sbatch"]
    before = [p.read_bytes() for p in _stores(c)]
    again = _invoke(c)
    assert again["result_status"] != "ok", again
    assert again["result"]["next_tool"] == "ml_train_reconcile_vasp_state"
    assert not again["result"]["dispatch_attempted"]
    assert before == [p.read_bytes() for p in _stores(c)]
    assert len(c["executors"]) == 1
    assert c["base"]["runner"].submit_requests == []


def test_source_submission_can_continue_through_existing_reconciliation_tool(
    submission_case, monkeypatch
):
    c = submission_case
    assert _invoke(c)["result_status"] == "ok"
    from servers import ml_state_reconciliation as reconciliation
    from servers.ml_state_dispatch import _COLLECT_FILES

    args = {
        **c["base"]["args"],
        "lease_id": "synthetic.lifecycle",
        "allowed_operations": ["observe", "collect"],
    }
    created = c["base"]["authorization"].authorization_create_project_lease(args)
    args["project_lease_path"] = created["lease_path"]
    workdir = c["base"]["config"].remote_execution_binding.remote_workdir
    paths = {}
    for action, commands in {
        "run.observe": ["squeue -h -j 4242 -o %T", "sacct -n -X -j 4242 --format=State"],
        "run.collect": [
            " ".join(
                artifact_manifest_command(
                    list(_COLLECT_FILES), c["base"]["config"].max_transfer_bytes
                )
            )
        ],
    }.items():
        issued = c["base"]["authorization"].issue_project_operation_ticket(
            args,
            action=action,
            engine="vasp",
            operation=action.split(".")[1],
            target=c["profile"].ssh_target,
            remote_paths=[workdir],
            expected_artifacts=list(_COLLECT_FILES) if action == "run.collect" else [],
            command_candidates=commands,
        )
        assert issued["status"] == "authorized", issued
        paths[action] = issued["ticket_path"]
    manifest = json.dumps(
        {
            "schema_version": "chem.compute.remote-artifact-manifest.v1",
            "artifacts": [
                {
                    "filename": n,
                    "sha256": hashlib.sha256(n.encode()).hexdigest(),
                    "byte_size": len(n),
                }
                for n in _COLLECT_FILES
            ],
        }
    )
    observed = []

    def runner(profile, store, namespace):
        fake = RecordingRemoteExecutor(
            [
                RemoteCommandResult(0, "COMPLETED\n"),
                RemoteCommandResult(0, "COMPLETED\n"),
                RemoteCommandResult(0, manifest),
            ],
            profile,
        )
        observed.append(fake)
        return SshSlurmRunner(
            transport_profile=profile, executor=fake, state_store=store, state_namespace=namespace
        )

    monkeypatch.setattr(reconciliation, "_transport_profile", lambda: c["profile"])
    monkeypatch.setattr(reconciliation, "_runner", runner)
    request = copy.deepcopy(c["request"])
    request["runtime"].pop("ticket_path")
    request["runtime"]["ticket_paths"] = paths
    request["expected_runtime_sha256"] = sha(request["runtime"])
    result = _call(
        Path(c["base"]["config"].project_root),
        "ml_train_reconcile_vasp_state",
        request,
        c["base"]["mode"],
    )
    assert result["result_status"] == "ok", result
    assert result["result"]["task_record"]["state"] == "completed"
    assert len(result["result"]["task_record"]["produced_evidence_refs"]) == 7
    assert not result["result"]["files_downloaded"]
    assert [call[2][0] for e in c["executors"] + observed for call in e.calls] == [
        "sbatch",
        "squeue",
        "squeue",
        "python3",
    ]


@pytest.mark.parametrize(
    "fault",
    [
        "runtime_hash",
        "admission_hash",
        "task",
        "mode",
        "project",
        "profile",
        "target",
        "remote_root",
        "outside_store",
        "missing_parent",
        "symlink_store",
        "extra_executable",
        "publication",
        "script",
        "manifest",
        "storage",
        "revoked",
        "expired",
        "command",
    ],
)
def test_invalid_first_submission_never_executes_remote_commands(
    submission_case, fault, monkeypatch, tmp_path
):
    c = submission_case
    runtime = c["request"]["runtime"]
    if fault == "runtime_hash":
        c["request"]["expected_runtime_sha256"] = "0" * 64
    elif fault == "admission_hash":
        c["request"]["admission_request_sha256"] = "0" * 64
    elif fault == "task":
        c["request"]["task_id"] = "other.task"
    elif fault == "mode":
        runtime["configuration"]["execution_mode"] = "reproducible"
    elif fault == "project":
        runtime["authorization_context"]["project_root"] = str(tmp_path / "other")
    elif fault in {"profile", "target", "remote_root"}:
        key, value = {
            "profile": ("profile_id", "other"),
            "target": ("ssh_target", "other.invalid"),
            "remote_root": ("remote_root", "/outside"),
        }[fault]
        monkeypatch.setattr(
            c["module"], "_transport_profile", lambda: c["profile"].model_copy(update={key: value})
        )
    elif fault == "outside_store":
        runtime["runner_database_path"] = str(tmp_path / "outside.sqlite3")
    elif fault == "missing_parent":
        runtime["runner_database_path"] = str(_stores(c)[0].parent / "missing" / "runner.sqlite3")
    elif fault == "symlink_store":
        saved = tmp_path / "saved.sqlite3"
        saved.write_bytes(b"synthetic preserve")
        _stores(c)[0].symlink_to(saved)
    elif fault == "extra_executable":
        runtime["ssh_executable"] = "/arbitrary/ssh"
    elif fault in {"publication", "script"}:
        key = "publication_binding_path" if fault == "publication" else "submission_script_path"
        Path(runtime["configuration"][key]).write_bytes(b"changed synthetic input")
    elif fault == "manifest":
        runtime["configuration"]["staged_manifest"]["script_sha256"] = "0" * 64
    elif fault == "storage":
        runtime["configuration"]["max_transfer_bytes"] = 10**15
    else:
        path = c["base"]["lease"] if fault in {"revoked", "expired"} else c["base"]["ticket"]
        raw = yaml.safe_load(path.read_text())
        raw.update(
            {"revoked_at": "2026-01-01T00:00:00Z"}
            if fault == "revoked"
            else {"expires_at": "2020-01-01T00:00:00Z"}
            if fault == "expired"
            else {"allowed_commands": ["*"]}
        )
        path.write_text(yaml.safe_dump(raw))
    if fault != "runtime_hash":
        _repin(c)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert not any(e.calls for e in c["executors"])
    assert c["base"]["queue"].get_task(c["base"]["spec"].task_id).run_id is None
    if fault not in {"manifest", "symlink_store"}:
        assert not any(p.exists() for p in _stores(c))


@pytest.mark.parametrize("fault", ["unrelated", "missing_history", "wrong_adapter_capacity"])
def test_existing_runtime_store_is_not_repaired_or_repurposed(submission_case, fault):
    c = submission_case
    path = _stores(c)[1]
    if fault == "wrong_adapter_capacity":
        from chem_compute_campaign._runner_adapter_state import (
            RUNNER_ADAPTER_STATE_VERSION,
            RunnerAdapterJournal,
        )
        from chem_compute_core.durable_state import DurableStateWriteRequest
        from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

        store = SqliteDurableStateStore(database_path=path)
        journal = RunnerAdapterJournal(
            state_store=store,
            state_namespace="test.adapter",
            engine_family="vasp",
            supported_profiles=(c["profile"].profile_id,),
            max_concurrent=9,
        )
        receipt = store.compare_and_set(
            DurableStateWriteRequest(
                key=journal.key,
                schema_ref=RUNNER_ADAPTER_STATE_VERSION,
                expected_revision=0,
                payload=journal.empty.model_dump(mode="json"),
                recorded_at=datetime.now(UTC),
            )
        )
        assert receipt.current_revision == 1
    else:
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("create table user_data (value text)")
            if fault == "missing_history":
                connection.execute(
                    "create table durable_state_records (scope text, entity_id text, revision integer)"
                )
            connection.commit()
    before = path.read_bytes()
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert path.read_bytes() == before
    assert not any(e.calls for e in c["executors"])


def test_unknown_submission_remains_claimed_and_is_never_repeated(submission_case):
    c = submission_case
    c["responses"][:] = [RemoteCommandResult(124, "", "synthetic response lost", timed_out=True)]
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    held = c["base"]["queue"].get_task(c["base"]["spec"].task_id)
    assert held.dispatch_claim_id
    again = _invoke(c)
    assert again["result_status"] != "ok", again
    assert c["base"]["queue"].get_task(held.spec.task_id) == held
    assert [call[2][0] for e in c["executors"] for call in e.calls] == ["sbatch"]


def test_controlled_mode_cannot_open_stores(submission_case):
    c = submission_case
    assert _invoke(c, "controlled")["result_status"] != "ok"
    assert not any(p.exists() for p in _stores(c))
    assert not c["executors"]


@pytest.mark.parametrize("progress", ["claim", "failed", "retry"])
def test_existing_progress_is_not_dispatched_or_opened(submission_case, progress):
    c = submission_case
    queue, task = c["base"]["queue"], c["base"]["spec"].task_id
    if progress == "claim":
        queue.claim_ready_task(task_id=task, claim_id="synthetic.previous.dispatch")
    else:
        queue.mark_failed(task_id=task, failure_message="synthetic", retryable=progress == "retry")
    before = queue.get_task(task)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["dispatch_attempted"]
    assert queue.get_task(task) == before
    assert not any(p.exists() for p in _stores(c))
    assert not c["executors"]


@pytest.mark.parametrize("changed", ["script", "store", "authority"])
def test_drift_during_preflight_cannot_submit_or_create_stores(
    submission_case, monkeypatch, tmp_path, changed
):
    c = submission_case
    original = c["module"].ml_train_inspect_vasp_states
    saved = tmp_path / "synthetic-preserve"
    saved.write_bytes(b"untouched synthetic bytes")

    def inspect(*args, **kwargs):
        observed = original(*args, **kwargs)
        if changed == "script":
            Path(c["base"]["config"].submission_script_path).write_bytes(b"changed")
        elif changed == "store" and not _stores(c)[0].is_symlink():
            _stores(c)[0].symlink_to(saved)
        elif changed == "authority":
            raw = yaml.safe_load(c["base"]["lease"].read_text())
            raw["revoked_at"] = "2026-01-01T00:00:00Z"
            c["base"]["lease"].write_text(yaml.safe_dump(raw))
        return observed

    monkeypatch.setattr(c["module"], "ml_train_inspect_vasp_states", inspect)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert not result["result"]["runtime_store_open_attempted"]
    assert not c["executors"]
    assert not any(p.exists() for p in _stores(c)[1:])
    assert saved.read_bytes() == b"untouched synthetic bytes"


def test_post_acceptance_source_drift_reports_the_accepted_queue_state(
    submission_case, monkeypatch
):
    c = submission_case
    original = c["module"].ml_train_inspect_vasp_states

    def inspect(*args, **kwargs):
        observed = original(*args, **kwargs)
        if any(o["record"]["run_id"] for o in observed.get("task_observations", [])):
            Path(c["base"]["config"].submission_script_path).write_bytes(
                b"changed after acceptance"
            )
        return observed

    monkeypatch.setattr(c["module"], "ml_train_inspect_vasp_states", inspect)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert result["result"]["dispatch_attempted"]
    assert result["result"]["queue_mutation_performed"]
    assert result["result"]["task_record"]["run_id"]
    assert result["result"]["task_record"]["state"] == "dispatched"
    assert result["result"]["side_effects_executed"] is not False
    assert [call[2][0] for e in c["executors"] for call in e.calls] == ["sbatch"]


def test_current_application_profile_is_the_only_executable_source(submission_case, monkeypatch):
    import mcp_remote_profile

    c = submission_case
    profile = c["profile"].model_copy(
        update={
            "allowed_commands": tuple(n for n in c["profile"].allowed_commands if n != "python3")
        }
    )
    monkeypatch.setattr(
        mcp_remote_profile,
        "remote_cluster_profile",
        lambda: {"status": "ok", "runner_transport_profile": profile.model_dump(mode="json")},
    )
    assert c["module"]._application_profile(include_manifest=False) == profile
    monkeypatch.setattr(mcp_remote_profile, "remote_cluster_profile", lambda: {"status": "BLOCK"})
    with pytest.raises(ValueError, match="unavailable"):
        c["module"]._application_profile(include_manifest=False)


def test_first_submission_and_duplicate_run_in_separate_python_processes(submission_case, tmp_path):
    c = submission_case
    root = Path(__file__).resolve().parents[3]
    payload_path = tmp_path / "child-submission.json"
    payload_path.write_text(
        json.dumps(
            {
                "request": c["request"],
                "profile": c["profile"].model_dump(mode="json"),
                "mode": c["base"]["mode"],
            }
        )
    )
    script = tmp_path / "child-submission.py"
    script.write_text("""import json,sys
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root/'packages/chem_compute_core/tests'))
from _mcp_router_helpers import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_submission as module
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile,RemoteCommandResult
payload=json.loads(Path(sys.argv[2]).read_text());calls=[]
profile=SshSlurmTransportProfile.model_validate(payload['profile'])
class Fake:
    def __init__(self):self.transport_profile=profile
    def run(self,**kw):
        calls.append(kw['command'][0]);return RemoteCommandResult(0,'Submitted batch job 4242\\n')
module._transport_profile=lambda:profile
module._runner=lambda profile,store,namespace:SshSlurmRunner(transport_profile=profile,executor=Fake(),state_store=store,state_namespace=namespace)
result=server.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_submit_vasp_state','execution_mode':payload['mode'],'arguments':payload['request']})
print(json.dumps({'result':result,'calls':calls}))
""")
    for first in (True, False):
        completed = subprocess.run(
            [sys.executable, str(script), str(root), str(payload_path)],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert completed.returncode == 0, completed.stderr
        child = json.loads(completed.stdout)
        if first:
            assert child["result"]["result_status"] == "ok", child
            assert child["calls"] == ["sbatch"]
        else:
            assert child["result"]["result_status"] != "ok", child
            assert child["result"]["result"]["next_tool"] == "ml_train_reconcile_vasp_state"
            assert child["calls"] == []
    assert not c["executors"]
