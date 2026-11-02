"""Project original typed submission identities into durable execution history."""

from __future__ import annotations

import copy
import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from chem_compute_core.execution_lifecycle import (
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
from chem_compute_vasp.submission_service import VaspSubmissionResult
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import (
    RecordingRemoteExecutor,
    _transport_profile,
)
from packages.chem_compute_vasp.tests.test_submission_service import (
    _EvidenceWriter,
    _request,
    _resolved,
    _service,
    _Staging,
)
from test_canonical_parser_mcp import _persist_case
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_core import DomainRef
from chem_compute_ops import PersistentTaskAuthority, SqliteDurableStateStore


@pytest.fixture
def submission_case(monkeypatch, tmp_path):
    seed = _persist_case(tmp_path / "authority", "vasp", canonical_identity=False)
    fields = (
        "attempt_number",
        "task_graph_ref",
        "task_node_ref",
        "task_ref",
        "decision_package_ref",
        "authority_snapshot_ref",
        "authority_snapshot_sha256",
        "authorization_ref",
        "input_refs",
        "input_sha256",
    )
    attempt = ExecutionAttemptRecord.issue(
        **{name: getattr(seed.attempt, name) for name in fields},
        attempt_ref=DomainRef(ref_id="attempt.typed-submission", ref_type="execution_attempt"),
        idempotency_key="attempt.typed-submission",
        action_id="fixture:prepare-typed-submission",
        action_kind=ExecutionActionKind.PREPARE,
        action_name="fixture:prepare-typed-submission",
        stage=ExecutionLifecycleStage.PREPARED,
    )
    seed.authority.write_execution_attempt(attempt, expected_revision=0)
    assert attempt.run_ref is None
    assert attempt.canonical_execution_context is None
    assert attempt.canonical_execution_chain is None
    server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORITY_DB", str(seed.database))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(seed.directory))
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(seed.directory))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    server.configure_decision_authority_resolver(None)
    server.configure_task_authority_resolver(None)
    server._configure_persistent_authority_from_environment()

    source = tmp_path / "materialized-input"
    source.mkdir()
    resolved = _resolved(source)
    resolved = resolved.model_copy(
        update={
            "authorization": resolved.authorization.model_copy(
                update={
                    "allowed_plugins": ["vasp.default", "ops.ssh_slurm"],
                    "target_environment": "cluster:cluster.fixture",
                    "expires_at": datetime.now(UTC) + timedelta(hours=1),
                }
            ),
            "input_bundle": resolved.input_bundle.model_copy(
                update={"command_preview": ["sbatch", "submit.sh"]}
            ),
        }
    )
    profile = _transport_profile(
        profile_id="runner.vasp.fixture",
        ssh_target="cluster.fixture",
        remote_root="/remote/vasp",
    )
    executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 123\n")], profile
    )
    store = SqliteDurableStateStore(database_path=seed.database)
    runner = SshSlurmRunner(
        transport_profile=profile,
        executor=executor,
        state_store=store,
        state_namespace="typed_submission",
    )
    order = []
    service = _service(
        source,
        staging=_Staging(order),
        runner=runner,
        evidence_writer=_EvidenceWriter(order),
        state_store=store,
        resolved=resolved,
    )
    # Keep one source-backed domain module so reloads do not erase the injected port.
    load_server_module = server.load_server_module
    vasp = load_server_module("vasp")
    monkeypatch.setattr(
        server,
        "load_server_module",
        lambda name: vasp if name == "vasp" else load_server_module(name),
    )
    vasp.configure_vasp_submission_service(service)
    delegated_results = []
    delegate = server.lifecycle_delegate_tool

    def record_delegation(**kwargs):
        result = delegate(**kwargs)
        delegated_results.append(result)
        return result

    monkeypatch.setattr(server, "lifecycle_delegate_tool", record_delegation)
    case = SimpleNamespace(
        server=server,
        authority=seed.authority,
        database=seed.database,
        context=seed.context,
        attempt=attempt,
        binding=seed.binding | {"attempt_ref": attempt.attempt_ref.model_dump(mode="json")},
        request=_request(source),
        executor=executor,
        runner=runner,
        service=service,
        vasp=vasp,
        delegated_results=delegated_results,
    )
    try:
        yield case
    finally:
        vasp.configure_vasp_submission_service(None)
        server.configure_decision_authority_resolver(None)
        server.configure_task_authority_resolver(None)


def _invoke(case, *, binding=None):
    return case.server.invoke_mcp_tool(
        server="compute",
        requested_tool="chem_compute_real_run_submit",
        tools={item.name: item for item in case.server.compute_router_tools()},
        arguments={
            "engine": "vasp",
            "execute": True,
            "submit_arguments": case.request.model_dump(mode="json"),
            "decision_context": case.context,
        },
        execution_mode="controlled",
        execution_binding=(case.binding if binding is None else binding)
        | {"action_kind": "submit"},
    )


def _handler_submit(case):
    with execution_mode_scope("assist"):
        return case.server.chem_compute_real_run_submit(
            {
                "engine": "vasp",
                "execute": True,
                "submit_arguments": case.request.model_dump(mode="json"),
            }
        )


def _lifecycle_state(case, *, binding=None):
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    fields = (
        "attempt_ref",
        "attempt_number",
        "task_graph_ref",
        "task_node_ref",
        "task_ref",
        "decision_package_ref",
        "authority_snapshot_ref",
        "authority_snapshot_sha256",
        "authorization_ref",
        "input_refs",
        "input_sha256",
        "idempotency_key",
    )
    return {
        "current": current,
        "base": {name: getattr(current, name) for name in fields}
        | {"action_id": "typed-submission:submit"},
        "binding": case.binding if binding is None else binding,
        "history_revision": len(
            case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
        ),
        "action_kind": ExecutionActionKind.SUBMIT,
        "canonical_tool": "chem_compute_real_run_submit",
        "task_authority": case.authority,
    }


def test_native_submission_identity_reaches_sqlite_and_survives_authority_rebuild(submission_case):
    case = submission_case
    payload = _handler_submit(case)
    assert len(case.executor.calls) == 1, str(payload.get("result", {}).get("runner_result"))
    assert payload["status"] == "submitted", payload
    submitted = VaspSubmissionResult.model_validate(
        {key: value for key, value in payload["result"].items() if key != "side_effect_level"}
    )
    handle = submitted.runner_result.run_handle
    assert handle is not None
    assert handle.canonical_execution_context is None
    assert submitted.scheduler_job_id == handle.external_id == "123"
    case.server._record_execution_lifecycle(_lifecycle_state(case), payload=payload)
    persisted = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert persisted.stage is ExecutionLifecycleStage.SUBMITTED
    assert persisted.run_ref == DomainRef(ref_id=handle.run_id, ref_type="run")
    assert persisted.scheduler_job_ref == DomainRef(ref_id="123", ref_type="scheduler_job")
    assert persisted.canonical_execution_context is None
    assert persisted.canonical_execution_chain is None

    case.server.configure_decision_authority_resolver(None)
    case.server.configure_task_authority_resolver(None)
    case.server._configure_persistent_authority_from_environment()
    rebuilt = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=case.database))
    assert rebuilt.read_execution_attempt(case.attempt.attempt_ref.ref_id) == persisted
    history = rebuilt.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
    replay = _handler_submit(case)
    assert replay["status"] == "submitted", replay
    case.server._record_execution_lifecycle(_lifecycle_state(case), payload=replay)
    assert len(case.executor.calls) == 1
    assert (
        rebuilt.read_execution_attempt(case.attempt.attempt_ref.ref_id).run_ref == persisted.run_ref
    )
    assert rebuilt.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history


def test_typed_submission_traverses_real_controlled_router_without_schema_or_identity_loss(
    submission_case,
):
    case = submission_case
    result = _invoke(case)
    assert len(case.executor.calls) == 1, json.dumps(case.delegated_results, indent=2)
    assert result["call_status"] == "ok", json.dumps(result, indent=2)
    assert result["payload"]["execution_lifecycle"]["stage"] == "submitted"
    handle = result["payload"]["result"]["runner_result"]["run_handle"]
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.run_ref.ref_id == handle["run_id"]
    assert current.scheduler_job_ref.ref_id == handle["external_id"]


def _assert_rejected_without_history_write(case, payload, *, binding=None):
    before = case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
    with pytest.raises(ValueError):
        case.server._record_execution_lifecycle(
            _lifecycle_state(case, binding=binding), payload=payload
        )
    assert case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == before
    assert len(case.executor.calls) == 1


def test_submission_aliases_cannot_override_original_handle_or_scheduler(submission_case):
    case = submission_case
    original = _handler_submit(case)
    assert original["status"] == "submitted"
    for location in ("outer", "result", "binding"):
        for field in ("run_ref", "run_id", "scheduler_job_ref", "job_id", "scheduler_job_id"):
            payload = copy.deepcopy(original)
            binding = copy.deepcopy(case.binding)
            source = binding if location == "binding" else payload
            if location == "result":
                source = payload["result"]
            source[field] = (
                {"ref_id": "unrelated", "ref_type": "run" if field == "run_ref" else "job"}
                if field.endswith("_ref")
                else "unrelated"
            )
            _assert_rejected_without_history_write(case, payload, binding=binding)


def test_empty_malformed_and_wrong_type_aliases_fail_before_history_write(submission_case):
    case = submission_case
    original = _handler_submit(case)
    handle = original["result"]["runner_result"]["run_handle"]
    for location in ("outer", "result", "binding"):
        for field in ("run_ref", "run_id", "scheduler_job_ref", "job_id", "scheduler_job_id"):
            kind = "run" if field in {"run_ref", "run_id"} else "scheduler_job"
            for malformed in (
                "",
                {},
                [],
                1,
                {"ref_id": handle["run_id"], "ref_type": "artifact"},
                DomainRef(ref_id="", ref_type=kind),
                {"ref_id": 123, "ref_type": kind},
            ):
                payload = copy.deepcopy(original)
                binding = copy.deepcopy(case.binding)
                source = binding if location == "binding" else payload
                if location == "result":
                    source = payload["result"]
                source[field] = malformed
                _assert_rejected_without_history_write(case, payload, binding=binding)


def test_native_queue_run_and_handle_external_id_must_agree_with_other_facts(submission_case):
    case = submission_case
    original = _handler_submit(case)
    for field in ("queue_run", "handle_job", "duplicate_result"):
        payload = copy.deepcopy(original)
        if field == "queue_run":
            payload["result"]["runner_result"]["queue_status"]["run_id"] = "unrelated.run"
        elif field == "handle_job":
            payload["result"]["runner_result"]["run_handle"]["external_id"] = "999"
        else:
            payload["runner_result"] = copy.deepcopy(payload["result"]["runner_result"])
            payload["runner_result"]["run_handle"]["run_id"] = "unrelated.run"
            payload["runner_result"]["queue_status"]["run_id"] = "unrelated.run"
        _assert_rejected_without_history_write(case, payload)


def test_equivalent_alias_types_and_nulls_preserve_the_first_persisted_refs(submission_case):
    case = submission_case
    payload = _handler_submit(case)
    handle = payload["result"]["runner_result"]["run_handle"]
    run = {"ref_id": handle["run_id"], "ref_type": "run_handle"}
    job = {"ref_id": handle["external_id"], "ref_type": "job"}
    payload.update(run_ref=run, scheduler_job_ref=job, run_id=None, job_id=None)
    binding = case.binding | {"run_ref": run, "scheduler_job_ref": job}
    case.server._record_execution_lifecycle(
        _lifecycle_state(case, binding=binding), payload=payload
    )
    persisted = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert persisted.run_ref == DomainRef.model_validate(run)
    assert persisted.scheduler_job_ref == DomainRef.model_validate(job)
    history = case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
    replay = _handler_submit(case)
    replay.update(
        run_ref={"ref_id": handle["run_id"], "ref_type": "run"},
        scheduler_job_ref={"ref_id": handle["external_id"], "ref_type": "scheduler_job"},
    )
    case.server._record_execution_lifecycle(_lifecycle_state(case), payload=replay)
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.run_ref == persisted.run_ref
    assert current.scheduler_job_ref == persisted.scheduler_job_ref
    assert case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history
    assert len(case.executor.calls) == 1


def test_original_persisted_run_and_job_cannot_drift_after_reconstruction(submission_case):
    case = submission_case
    original = _handler_submit(case)
    case.server._record_execution_lifecycle(_lifecycle_state(case), payload=original)
    case.authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=case.database)
    )
    for changed in ("run", "job"):
        payload = copy.deepcopy(original)
        nested = payload["result"]
        if changed == "run":
            nested["runner_result"]["run_handle"]["run_id"] = "unrelated.run"
            nested["runner_result"]["queue_status"]["run_id"] = "unrelated.run"
        else:
            nested["runner_result"]["run_handle"]["external_id"] = "999"
            nested["scheduler_job_id"] = "999"
        _assert_rejected_without_history_write(case, payload)


@pytest.mark.parametrize("outcome", ["rejected", "timed_out"])
def test_unconfirmed_native_submission_does_not_turn_queue_or_caller_ids_into_a_run(
    submission_case, outcome
):
    case = submission_case
    case.executor.responses[:] = [
        RemoteCommandResult(1, "", stderr="rejected", timed_out=outcome == "timed_out")
    ]
    payload = _handler_submit(case)
    result = payload["result"]
    assert result["status"] == "submission_result_unknown"
    assert result["runner_result"]["queue_status"]["run_id"]
    assert result["runner_result"]["run_handle"] is None
    for additions in (
        {},
        {"run_ref": {"ref_id": "caller.run", "ref_type": "run"}},
        {"scheduler_job_ref": {"ref_id": "999", "ref_type": "job"}},
    ):
        _assert_rejected_without_history_write(case, payload, binding=case.binding | additions)
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.stage is ExecutionLifecycleStage.PREPARED
    assert current.run_ref is None and current.scheduler_job_ref is None


def test_failed_result_without_a_handle_records_failure_without_inventing_a_run(submission_case):
    case = submission_case
    case.executor.responses[:] = [RemoteCommandResult(1, "", stderr="rejected")]
    payload = _handler_submit(case)
    payload["status"] = "failed"
    for additions in (
        {"run_id": "caller.run"},
        {"scheduler_job_id": "999"},
    ):
        _assert_rejected_without_history_write(case, payload, binding=case.binding | additions)
    case.server._record_execution_lifecycle(_lifecycle_state(case), payload=payload)
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.stage is ExecutionLifecycleStage.FAILED
    assert current.run_ref is None
    assert current.scheduler_job_ref is None
