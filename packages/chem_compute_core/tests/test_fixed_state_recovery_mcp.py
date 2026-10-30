"""Local accepted-claim recovery through source tools; fake transport only."""

import copy
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path

import pytest
import yaml
from chem_compute_campaign._runner_adapter_state import RunnerAdapterJournal
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_ops.ssh_slurm_runner import (
    RemoteCommandResult,
    SshSlurmRunner,
    slurm_observation_commands,
)
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import RecordingRemoteExecutor
from test_fixed_state_submission_mcp import _invoke as _submit
from test_fixed_state_submission_mcp import bound_case as bound_case
from test_fixed_state_submission_mcp import lease_context as lease_context
from test_fixed_state_submission_mcp import preparation_case as preparation_case
from test_fixed_state_submission_mcp import project_authority_case as project_authority_case
from test_fixed_state_submission_mcp import publication_case as publication_case
from test_fixed_state_submission_mcp import queued_publication as queued_publication
from test_fixed_state_submission_mcp import submission_case as submission_case
from test_ml_candidate_predictions_mcp import _call
from test_project_fixed_state_lifecycle import _manifest
from test_project_mcp_router import load_chem_mcp_server


def test_fixed_state_recovery_is_a_callable_source_tool():
    load_chem_mcp_server()
    from servers.ml_train import tools

    tool = next((t for t in tools() if t.name == "ml_train_recover_vasp_state"), None)
    assert tool is not None, "accepted unresolved claims have no explicit source tool"
    assert not tool.annotations["readOnlyHint"]
    assert tool.input_schema["additionalProperties"] is False


def test_submission_and_continuation_derive_the_same_application_profile(monkeypatch):
    load_chem_mcp_server()
    import chem_mcp_server
    from chem_compute_ops.ssh_slurm_runner import SshSlurmTransportProfile
    from servers import ml_state_reconciliation, ml_state_submission

    profile = SshSlurmTransportProfile(
        profile_id="synthetic.vasp",
        ssh_target="synthetic.invalid",
        remote_root="/synthetic",
        ssh_executable="/usr/bin/ssh",
        connect_timeout_seconds=1,
        command_timeout_seconds=1,
        allowed_commands=("sbatch", "squeue", "sacct", "tail", "sha256sum", "scancel"),
        source_profile_ref="synthetic.application",
    )
    monkeypatch.setattr(
        chem_mcp_server,
        "remote_cluster_profile",
        lambda: {"status": "ok", "runner_transport_profile": profile.model_dump(mode="json")},
    )
    submitted = ml_state_submission._transport_profile()
    continued = ml_state_reconciliation._transport_profile()
    assert submitted == continued, "submission freezes a profile continuation cannot restore"
    assert "python3" in submitted.allowed_commands


def _change(path, **values):
    raw = yaml.safe_load(Path(path).read_text())
    Path(path).write_text(yaml.safe_dump({**raw, **values}))


@pytest.fixture
def recovery_case(submission_case, monkeypatch, request):
    from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal
    from chem_compute_core.sqlite_queue_consumer import SqliteQueueConsumer
    from chem_compute_ops.remote_artifact_manifest import artifact_manifest_command
    from servers import ml_state_recovery as module
    from servers.ml_state_dispatch import _COLLECT_FILES

    c = submission_case
    interrupt = getattr(request, "param", "dispatcher")

    def fail(*_args, **_kwargs):
        raise OSError("synthetic crash after acceptance")

    with monkeypatch.context() as patch:
        if interrupt == "dispatcher":
            patch.setattr(RunnerDispatchJournal, "complete", fail)
        else:
            patch.setattr(SqliteQueueConsumer, "mark_dispatched", fail)
        first = _submit(c)
    assert first["result_status"] != "ok", first
    held = c["base"]["queue"].get_task(c["base"]["spec"].task_id)
    assert held.dispatch_claim_id and held.run_id is None
    runtime = copy.deepcopy(c["request"]["runtime"])
    runtime.pop("ticket_path")
    journal = RunnerAdapterJournal(
        state_store=SqliteDurableStateStore(database_path=Path(runtime["adapter_database_path"])),
        state_namespace=runtime["adapter_state_namespace"],
        engine_family="vasp",
        supported_profiles=(c["profile"].profile_id,),
        max_concurrent=runtime["max_concurrent"],
    )
    entry = journal.read()[1].entries[held.spec.task_id]
    assert entry.result and entry.result.run_handle
    handle = entry.result.run_handle
    args = {
        **c["base"]["args"],
        "lease_id": "synthetic.local-recovery",
        "allowed_operations": ["observe", "collect"],
    }
    created = c["base"]["authorization"].authorization_create_project_lease(args)
    args["project_lease_path"] = created["lease_path"]
    paths = {}
    for action, commands in {
        "run.observe": [" ".join(v) for v in slurm_observation_commands(handle)],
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
            remote_paths=[handle.remote_execution_binding.remote_workdir],
            expected_artifacts=list(_COLLECT_FILES) if action == "run.collect" else [],
            command_candidates=commands,
        )
        assert issued["status"] == "authorized", issued
        paths[action] = issued["ticket_path"]
    runtime["observe_ticket_path"] = paths["run.observe"]
    payload = {
        **copy.deepcopy(c["request"]),
        "runtime": runtime,
        "expected_runtime_sha256": sha(runtime),
    }
    _change(c["base"]["lease"], revoked_at="2026-01-01T00:00:00Z")
    executors = []

    def runner(profile, store, namespace):
        fake = RecordingRemoteExecutor([], profile)
        executors.append(fake)
        return SshSlurmRunner(
            transport_profile=profile, executor=fake, state_store=store, state_namespace=namespace
        )

    monkeypatch.setattr(module, "_transport_profile", lambda: c["profile"])
    monkeypatch.setattr(module, "_runner", runner)
    return dict(
        base=c,
        request=payload,
        module=module,
        held=held,
        entry=entry,
        paths=paths,
        lease=Path(created["lease_path"]),
        executors=executors,
        interrupt=interrupt,
    )


def _invoke(c, mode=None):
    return _call(
        Path(c["base"]["base"]["config"].project_root),
        "ml_train_recover_vasp_state",
        c["request"],
        mode or c["base"]["base"]["mode"],
    )


def _snapshot(c):
    return {
        n: Path(c["request"]["runtime"][n + "_database_path"]).read_bytes()
        for n in ("runner", "adapter", "dispatcher")
    }


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
@pytest.mark.parametrize("recovery_case", ["dispatcher", "queue"], indirect=True)
def test_source_recovery_repairs_only_original_claim_and_replay_is_read_only(recovery_case):
    c = recovery_case
    result = _invoke(c)
    assert result["result_status"] == "ok", result
    row = result["result"]["task_record"]
    assert row["spec"] == c["held"].spec.model_dump(mode="json")
    assert row["run_id"] == c["entry"].result.run_handle.run_id
    assert row["dispatch_claim_id"] is None and row["state"] == "dispatched"
    assert result["result"]["queue_mutation_performed"]
    assert result["result"]["dispatch_route_mutation_performed"] == (c["interrupt"] == "dispatcher")
    assert not result["result"]["remote_operation_executed"]
    before = _snapshot(c)
    again = _invoke(c)
    assert again["result_status"] == "ok", again
    assert not again["result"]["recovery_attempted"]
    assert not again["result"]["queue_mutation_performed"]
    assert _snapshot(c) == before
    assert all(not e.calls for e in c["executors"])
    assert [call[2][0] for e in c["base"]["executors"] for call in e.calls] == ["sbatch"]


def test_recovery_does_not_need_expired_original_submit_authority(recovery_case):
    c = recovery_case
    raw = yaml.safe_load(c["base"]["base"]["lease"].read_text())
    raw.pop("revoked_at", None)
    raw["expires_at"] = "2020-01-01T00:00:00Z"
    c["base"]["base"]["lease"].write_text(yaml.safe_dump(raw))
    assert _invoke(c)["result_status"] == "ok"
    assert all(not e.calls for e in c["executors"])


def test_local_recovery_does_not_renew_the_original_compute_allocation(recovery_case):
    c = recovery_case
    base = c["base"]["base"]
    args = {
        **base["args"],
        "lease_id": "synthetic.observe-only-no-allocation",
        "allowed_operations": ["observe"],
        "resource_limits": {
            "max_nodes": 1,
            "max_cpus": 1,
            "max_gpus": 0,
            "max_walltime_minutes": 1,
            "max_storage_gb": 0.0,
        },
    }
    created = base["authorization"].authorization_create_project_lease(args)
    args["project_lease_path"] = created["lease_path"]
    handle = c["entry"].result.run_handle
    issued = base["authorization"].issue_project_operation_ticket(
        args,
        action="run.observe",
        engine="vasp",
        operation="observe",
        target=handle.remote_execution_binding.transport_target,
        remote_paths=[handle.remote_execution_binding.remote_workdir],
        expected_artifacts=[],
        command_candidates=[" ".join(v) for v in slurm_observation_commands(handle)],
    )
    assert issued["status"] == "authorized", issued
    assert c["held"].spec.resource_hints["max_storage_gb"] > 0
    c["request"]["runtime"]["observe_ticket_path"] = issued["ticket_path"]
    c["request"]["expected_runtime_sha256"] = sha(c["request"]["runtime"])
    result = _invoke(c)
    assert result["result_status"] == "ok", result
    assert all(not e.calls for e in c["executors"])


def test_repaired_run_continues_through_original_seven_file_evidence_gate(
    recovery_case, monkeypatch
):
    c = recovery_case
    assert _invoke(c)["result_status"] == "ok"
    from servers import ml_state_reconciliation as module

    executors = []

    def runner(profile, store, namespace):
        fake = RecordingRemoteExecutor(
            [
                RemoteCommandResult(0, "COMPLETED\n"),
                RemoteCommandResult(0, "COMPLETED\n"),
                RemoteCommandResult(0, _manifest(c)),
            ],
            profile,
        )
        executors.append(fake)
        return SshSlurmRunner(
            transport_profile=profile, executor=fake, state_store=store, state_namespace=namespace
        )

    monkeypatch.setattr(module, "_transport_profile", lambda: c["base"]["profile"])
    monkeypatch.setattr(module, "_runner", runner)
    payload = copy.deepcopy(c["request"])
    payload["runtime"].pop("observe_ticket_path")
    payload["runtime"]["ticket_paths"] = c["paths"]
    payload["expected_runtime_sha256"] = sha(payload["runtime"])
    result = _call(
        Path(payload["project_root"]),
        "ml_train_reconcile_vasp_state",
        payload,
        c["base"]["base"]["mode"],
    )
    assert result["result_status"] == "ok", result
    assert result["result"]["task_record"]["state"] == "completed"
    assert len(result["result"]["task_record"]["produced_evidence_refs"]) == 7
    assert [call[2][0] for e in executors for call in e.calls] == ["squeue", "squeue", "python3"]


@pytest.mark.parametrize(
    "fault",
    [
        "runtime_hash",
        "admission_hash",
        "task",
        "mode",
        "publication",
        "script",
        "target",
        "missing_store",
        "outside_store",
        "symlink",
        "capacity",
        "namespace",
        "revoked",
        "expired",
        "command",
        "path",
        "current_profile",
    ],
)
def test_invalid_recovery_preserves_claim_and_never_executes(
    recovery_case, fault, monkeypatch, tmp_path
):
    c = recovery_case
    runtime = c["request"]["runtime"]
    if fault == "runtime_hash":
        c["request"]["expected_runtime_sha256"] = "0" * 64
    elif fault == "admission_hash":
        c["request"]["admission_request_sha256"] = "0" * 64
    elif fault == "task":
        c["request"]["task_id"] = "other.task"
    elif fault == "mode":
        runtime["configuration"]["execution_mode"] = "reproducible"
    elif fault in {"script", "publication"}:
        key = "submission_script_path" if fault == "script" else "publication_binding_path"
        Path(runtime["configuration"][key]).write_bytes(b"changed synthetic source")
    elif fault == "target":
        monkeypatch.setattr(
            c["module"],
            "_transport_profile",
            lambda: c["base"]["profile"].model_copy(update={"ssh_target": "other.invalid"}),
        )
    elif fault in {"missing_store", "outside_store"}:
        parent = (
            Path(runtime["runner_database_path"]).parent if fault == "missing_store" else tmp_path
        )
        runtime["runner_database_path"] = str(parent / "missing.sqlite3")
    elif fault == "symlink":
        source = Path(runtime["runner_database_path"])
        saved = source.with_suffix(".saved")
        source.rename(saved)
        source.symlink_to(saved)
    elif fault == "capacity":
        runtime["max_concurrent"] = 9
    elif fault == "namespace":
        runtime["adapter_state_namespace"] = "other.namespace"
    elif fault == "revoked":
        _change(c["lease"], revoked_at="2026-01-01T00:00:00Z")
    elif fault == "expired":
        _change(c["paths"]["run.observe"], expires_at="2020-01-01T00:00:00Z")
    elif fault == "command":
        _change(c["paths"]["run.observe"], allowed_commands=["*"])
    elif fault == "path":
        _change(c["paths"]["run.observe"], remote_paths=["/outside"])
    else:
        _change(c["lease"], runner_profile_refs=["other"])
    if fault != "runtime_hash":
        c["request"]["expected_runtime_sha256"] = sha(runtime)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert c["base"]["base"]["queue"].get_task(c["held"].spec.task_id) == c["held"]
    assert all(not e.calls for e in c["executors"])


def test_controlled_recovery_is_refused_before_open(recovery_case):
    before = _snapshot(recovery_case)
    result = _invoke(recovery_case, "controlled")
    assert result["result_status"] != "ok"
    # The router may refuse controlled admission before invoking this handler.
    if result["result"] is not None:
        assert not result["result"]["runtime_store_open_attempted"]
    assert _snapshot(recovery_case) == before
    assert not recovery_case["executors"]


def test_local_projection_cannot_grant_new_computation_or_remote_commands(recovery_case):
    c = recovery_case
    from servers.ml_state_lifecycle import ProjectLeaseFixedStateLifecycleAuthorizationResolver

    resolver = ProjectLeaseFixedStateLifecycleAuthorizationResolver(
        task_specs=(c["held"].spec,),
        configurations={c["held"].spec.task_id: c["base"]["base"]["config"]},
        accepted_context_reader=lambda handle: c["entry"],
        authorization_context=c["request"]["runtime"]["authorization_context"],
        ticket_paths={"run.observe": c["paths"]["run.observe"]},
    )
    bound = c["module"]._local_recovery_binding(
        c["held"].spec, c["entry"].result.run_handle, resolver
    )
    assert bound.ticket.allowed_actions == ["queue.dispatch", "runner.dispatch"]
    assert bound.ticket.allowed_commands == []
    assert bound.ticket.resource_limits == c["held"].spec.resource_hints
    assert bound.ticket.authorization_ticket_id != c["entry"].request.authorization.authorization_id
    from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    provider = PublishedVaspStateMaterializer(
        configurations={c["held"].spec.task_id: c["base"]["base"]["config"]},
        authorization_resolver=lambda ref: bound,
    )
    with pytest.raises(RunnerSubmissionRejectedError):
        provider.materialize_dispatch(c["entry"].dispatch_request)


def test_recovery_survives_lost_queue_binding_acknowledgment(recovery_case, monkeypatch):
    from chem_compute_core.sqlite_queue_consumer import SqliteQueueConsumer

    original = SqliteQueueConsumer.bind_recovered_dispatch

    def bind(self, **kwargs):
        original(self, **kwargs)
        raise OSError("synthetic response lost after commit")

    monkeypatch.setattr(SqliteQueueConsumer, "bind_recovered_dispatch", bind)
    result = _invoke(recovery_case)
    assert result["result_status"] == "ok", result
    assert result["result"]["task_record"]["dispatch_claim_id"] is None


def _edit(path, mutate):
    with closing(sqlite3.connect(path)) as connection:
        rows = connection.execute(
            "select scope,entity_id,revision,payload_json from durable_state_records"
        ).fetchall()
        assert len(rows) == 1
        scope, entity, revision, raw = rows[0]
        payload = json.loads(raw)
        mutate(payload)
        values = (json.dumps(payload), sha(payload), scope, entity, revision)
        for table in ("durable_state_records", "durable_state_record_history"):
            connection.execute(
                "update "
                + table
                + " set payload_json=?,payload_sha256=? where scope=? and entity_id=? and revision=?",
                values,
            )
        connection.commit()


@pytest.mark.parametrize(
    "fault",
    [
        "adapter_pending",
        "lower_pending",
        "missing_intent",
        "dispatcher_type",
        "claim",
        "source",
        "collection",
        "unrelated",
        "missing_history",
    ],
)
def test_missing_or_changed_saved_acceptance_never_repairs_or_queries(recovery_case, fault):
    c = recovery_case
    runtime = c["request"]["runtime"]
    task = c["held"].spec.task_id
    if fault == "adapter_pending":
        _edit(runtime["adapter_database_path"], lambda p: p["entries"][task].update(result=None))
    elif fault == "lower_pending":
        _edit(runtime["runner_database_path"], lambda p: p.update(result=None))
    elif fault == "missing_intent":
        _edit(runtime["dispatcher_database_path"], lambda p: p["entries"].pop(task))
    elif fault == "dispatcher_type":
        assert c["held"].spec.resource_hints["max_nodes"] == 1
        _edit(
            runtime["dispatcher_database_path"],
            lambda p: p["entries"][task]["request"]["resource_hints"].update(max_nodes=True),
        )
    elif fault == "claim":
        _edit(
            runtime["dispatcher_database_path"],
            lambda p: p["entries"][task]["request"].update(dispatch_claim_id="other.claim"),
        )
    elif fault == "source":
        _edit(
            runtime["adapter_database_path"],
            lambda p: p["entries"][task]["authorization_binding"]["task_specs"][0][
                "task_payload"
            ].update(tampered=True),
        )
    elif fault == "collection":
        _edit(
            runtime["adapter_database_path"],
            lambda p: p["entries"][task]["collection_package"].update(max_transfer_bytes=1),
        )
    elif fault == "unrelated":
        path = Path(runtime["runner_database_path"]).with_name("unrelated.sqlite3")
        with closing(sqlite3.connect(path)) as connection:
            connection.execute("create table user_data (content text)")
            connection.commit()
        runtime["runner_database_path"] = str(path)
    else:
        with closing(sqlite3.connect(runtime["runner_database_path"])) as connection:
            connection.execute("delete from durable_state_record_history")
            connection.commit()
    c["request"]["expected_runtime_sha256"] = sha(runtime)
    before = _snapshot(c)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert _snapshot(c) == before
    assert c["base"]["base"]["queue"].get_task(task) == c["held"]
    assert all(not e.calls for e in c["executors"])


def test_unknown_remote_response_retains_the_original_claim(submission_case, monkeypatch):
    c = submission_case
    c["responses"][:] = [RemoteCommandResult(124, "", "synthetic response lost", timed_out=True)]
    assert _submit(c)["result_status"] != "ok"
    held = c["base"]["queue"].get_task(c["base"]["spec"].task_id)
    assert held.dispatch_claim_id and held.run_id is None
    from servers import ml_state_recovery as module

    monkeypatch.setattr(module, "_transport_profile", lambda: c["profile"])
    monkeypatch.setattr(module, "_runner", c["module"]._runner)
    payload = copy.deepcopy(c["request"])
    payload["runtime"]["observe_ticket_path"] = payload["runtime"].pop("ticket_path")
    payload["expected_runtime_sha256"] = sha(payload["runtime"])
    result = _call(
        Path(payload["project_root"]), "ml_train_recover_vasp_state", payload, c["base"]["mode"]
    )
    assert result["result_status"] != "ok", result
    assert "saved adapter acceptance unavailable" in result["result"]["message"]
    assert c["base"]["queue"].get_task(held.spec.task_id) == held
    assert [call[2][0] for e in c["executors"] for call in e.calls] == ["sbatch"]


def test_revocation_after_route_repair_reports_partial_progress(recovery_case, monkeypatch):
    from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal

    c = recovery_case
    original = RunnerDispatchJournal.complete

    def complete(self, request, outcome):
        original(self, request, outcome)
        _change(c["lease"], revoked_at="2026-01-01T00:00:00Z")

    monkeypatch.setattr(RunnerDispatchJournal, "complete", complete)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert result["result"]["dispatch_route_mutation_performed"]
    assert not result["result"]["queue_mutation_performed"]
    assert result["result"]["task_record"] == c["held"].model_dump(mode="json")
    assert result["result"]["side_effects_executed"] is not False
    assert all(not e.calls for e in c["executors"])


def test_intent_type_drift_during_authority_read_is_refused(recovery_case, monkeypatch):
    from servers import authorization

    c = recovery_case
    original = authorization.read_current_project_operation_ticket
    observed = []

    def read(*args, **kwargs):
        result = original(*args, **kwargs)
        observed.append(1)
        if len(observed) == 2:
            _edit(
                c["request"]["runtime"]["dispatcher_database_path"],
                lambda p: p["entries"][c["held"].spec.task_id]["request"]["resource_hints"].update(
                    max_nodes=True
                ),
            )
        return result

    monkeypatch.setattr(authorization, "read_current_project_operation_ticket", read)
    result = _invoke(c)
    assert len(observed) >= 2
    assert result["result_status"] != "ok", result
    assert c["base"]["base"]["queue"].get_task(c["held"].spec.task_id) == c["held"]
    assert all(not e.calls for e in c["executors"])


def test_source_drift_after_binding_reports_the_accepted_queue(recovery_case, monkeypatch):
    c = recovery_case
    original = c["module"].ml_train_inspect_vasp_states

    def inspect(*args, **kwargs):
        observed = original(*args, **kwargs)
        if any(o["record"]["run_id"] for o in observed.get("task_observations", [])):
            Path(c["base"]["base"]["config"].submission_script_path).write_bytes(
                b"synthetic drift after binding"
            )
        return observed

    monkeypatch.setattr(c["module"], "ml_train_inspect_vasp_states", inspect)
    result = _invoke(c)
    assert result["result_status"] != "ok", result
    assert result["result"]["queue_mutation_performed"]
    assert result["result"]["task_record"]["run_id"] == c["entry"].result.run_handle.run_id
    assert not result["result"]["remote_operation_executed"]


def test_new_source_process_recovers_without_any_remote_executor_call(recovery_case, tmp_path):
    c = recovery_case
    root = Path(__file__).resolve().parents[3]
    payload = tmp_path / "recovery.json"
    payload.write_text(
        json.dumps(
            {
                "request": c["request"],
                "profile": c["base"]["profile"].model_dump(mode="json"),
                "mode": c["base"]["base"]["mode"],
            }
        )
    )
    script = tmp_path / "recovery.py"
    script.write_text("""import json,sys
from pathlib import Path
root=Path(sys.argv[1]);sys.path.insert(0,str(root/'packages/chem_compute_core/tests'))
from test_project_mcp_router import load_chem_mcp_server
server=load_chem_mcp_server()
from servers import ml_state_recovery as module
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner,SshSlurmTransportProfile
payload=json.loads(Path(sys.argv[2]).read_text());calls=[]
profile=SshSlurmTransportProfile.model_validate(payload['profile'])
class Fake:
    def __init__(self):self.transport_profile=profile
    def run(self,**kw):
        calls.append(kw['command']);raise AssertionError('recovery must never execute remotely')
module._transport_profile=lambda:profile
module._runner=lambda profile,store,namespace:SshSlurmRunner(transport_profile=profile,executor=Fake(),state_store=store,state_namespace=namespace)
result=server.chem_compute_call_tool({'server':'ml-train','tool':'ml_train_recover_vasp_state','execution_mode':payload['mode'],'arguments':payload['request']})
print(json.dumps({'result':result,'calls':calls}))
""")
    completed = subprocess.run(
        [sys.executable, str(script), str(root), str(payload)],
        capture_output=True,
        text=True,
        timeout=60,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )
    assert completed.returncode == 0, completed.stderr
    child = json.loads(completed.stdout)
    assert child["result"]["result_status"] == "ok", child
    assert child["calls"] == []
    before = _snapshot(c)
    assert _invoke(c)["result_status"] == "ok"
    assert _snapshot(c) == before
