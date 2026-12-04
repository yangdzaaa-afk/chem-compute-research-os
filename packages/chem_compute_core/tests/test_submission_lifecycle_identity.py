"""Project original typed submission identities into durable execution history."""

from __future__ import annotations

import copy
import json

import pytest
from _mcp_router_helpers import load_mcp_module
from _submission_lifecycle_cases import (
    _assert_rejected_without_history_write as _assert_rejected_without_history_write,
)
from _submission_lifecycle_cases import (
    _handler_submit as _handler_submit,
)
from _submission_lifecycle_cases import (
    _invoke as _invoke,
)
from _submission_lifecycle_cases import (
    _lifecycle_state as _lifecycle_state,
)
from _submission_lifecycle_cases import (
    submission_case as submission_case,
)
from chem_compute_core.execution_lifecycle import (
    ExecutionLifecycleStage,
)
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
from chem_compute_vasp.submission_service import VaspSubmissionResult

from chem_compute_core import DomainRef
from chem_compute_ops import PersistentTaskAuthority, SqliteDurableStateStore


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
    load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(_lifecycle_state(case), payload=payload)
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
    load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(_lifecycle_state(case), payload=replay)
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
    load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(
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
    load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(_lifecycle_state(case), payload=replay)
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.run_ref == persisted.run_ref
    assert current.scheduler_job_ref == persisted.scheduler_job_ref
    assert case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == history
    assert len(case.executor.calls) == 1


def test_original_persisted_run_and_job_cannot_drift_after_reconstruction(submission_case):
    case = submission_case
    original = _handler_submit(case)
    load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(_lifecycle_state(case), payload=original)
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
    load_mcp_module("mcp_lifecycle_binding")._record_execution_lifecycle(_lifecycle_state(case), payload=payload)
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    assert current.stage is ExecutionLifecycleStage.FAILED
    assert current.run_ref is None
    assert current.scheduler_job_ref is None
