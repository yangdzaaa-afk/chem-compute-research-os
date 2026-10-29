"""Observe a committed state group using the existing queue and input recovery.

Observations describe queue declarations, not live runner or scientific results.
No mutable queue consumer, authorization issuer or executor is used here.
"""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import MlCandidateStatePlan
from chem_compute_core import QueueTaskState, read_sqlite_queue_tasks
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_project_root,
)
from servers.ml_queue_admission import _queue_path
from servers.ml_state_admission import _admitted_specs
from servers.ml_state_admission import _schema as admission_schema
from servers.ml_state_collection import _revalidate_inputs


def _schema() -> JsonDict:
    admission = admission_schema(artifact_scope=True)
    definitions = admission.pop("$defs")
    admission["properties"].pop("project_root")
    admission["required"].remove("project_root")
    return {
        "type": "object",
        "properties": {
            "project_root": {"type": "string", "minLength": 1},
            "admission_request": admission,
            "admission_request_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
        },
        "required": ["project_root", "admission_request", "admission_request_sha256"],
        "additionalProperties": False,
        "$defs": definitions,
    }


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_inspect_vasp_states",
            description=(
                "Inspect all tasks of a pinned state admission_request and its SHA-256; omit "
                "the inner project_root. Revalidate original ranking/data/model and prepared "
                "inputs, then read exact current group specs and their direct dependencies in "
                "one existing queue snapshot. Return states, declared run/failure/claim details, "
                "existing queue retry eligibility and next-action hints. Accept normal progress "
                "since admission; incomplete/missing groups or sources fail closed. Read-only: "
                "never initialize/repair a queue, enqueue, claim, retry, publish or dispatch. "
                "Completed states still require original output collection and scientific review. "
                "Queue status does not verify a live runner, input publication or actual execution. "
                "Original sources must remain available; no cross-source atomicity. Daily modes only."
                " The nested preparation_request may explicitly redeclare artifact_read_root for "
                "external historical model/prediction files; CSV/pool/queue remain project-local. "
                "Normalized scope binds the original admission and observation identities. "
                "Saved tasks or plans never grant read or execution permission."
            ),
            input_schema=_schema(),
            handler=ml_train_inspect_vasp_states,
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _observation(record, records):
    dependencies = [records[task_id] for task_id in record.spec.depends_on_task_ids]
    satisfied = all(dep.state is QueueTaskState.COMPLETED for dep in dependencies)
    failed = [
        dep.spec.task_id
        for dep in dependencies
        if dep.state in {QueueTaskState.FAILED, QueueTaskState.CANCELLED}
    ]
    collection_candidate = bool(
        record.state is QueueTaskState.COMPLETED and record.run_id and record.produced_evidence_refs
    )
    if record.state is QueueTaskState.COMPLETED:
        action = (
            "collect_and_review_outputs"
            if collection_candidate
            else "inspect_incomplete_completion"
        )
    elif record.state is QueueTaskState.FAILED:
        action = (
            "review_failure_before_authorized_retry"
            if record.is_retryable
            else "review_nonretryable_failure"
        )
    elif record.state is QueueTaskState.CANCELLED:
        action = "review_cancelled_task"
    elif record.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING}:
        action = "monitor_declared_run" if record.run_id else "inspect_missing_run_identity"
    elif record.dispatch_claim_id is not None:
        action = "inspect_existing_dispatch_claim"
    elif failed:
        action = "resolve_failed_dependencies"
    elif not satisfied:
        action = "wait_for_dependencies"
    elif record.state is QueueTaskState.BLOCKED:
        action = "inspect_queue_block"
    else:
        action = "verify_inputs_and_execution_authority"
    return {
        "state_ref": record.spec.task_payload["state_ref"],
        "structure_identity_ref": record.spec.task_payload["structure_identity_ref"],
        "record": record.model_dump(mode="json"),
        "dependency_states": {dep.spec.task_id: dep.state.value for dep in dependencies},
        "dependencies_satisfied": satisfied,
        "failed_dependency_ids": failed,
        "retryable_by_queue_policy": record.is_retryable,
        "retry_permitted": False,
        "collection_candidate": collection_candidate,
        "next_action": action,
    }


def ml_train_inspect_vasp_states(arguments: JsonDict) -> JsonDict:
    mode = active_execution_mode() or configured_execution_mode()
    attempted = False

    def result(**values):
        return {
            "schema_version": "chem.compute.ml.state-inspection.v1",
            "status": "BLOCK",
            "execution_mode": mode.value,
            "side_effect_level": "P0",
            "side_effects_executed": False,
            "queue_read_attempted": attempted,
            "queue_records_verified": False,
            "queue_mutation_performed": False,
            "runner_dispatch_permitted": False,
            "execution_permitted": False,
            "training_executed": False,
            "model_execution_verified": False,
            "scientific_qualification_verified": False,
            "qualification_ceiling": "engineering_validation",
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(blockers=["ml_state_inspection_daily_mode_required"])
    try:
        from servers.ml_queued_candidate_check import _admit_ranking_paths
        from servers.ml_train import _artifact_read_scope, _artifact_scope_result

        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema()).is_valid(payload):
            raise ValueError("state inspection request schema is invalid")
        if sha(payload["admission_request"]) != payload["admission_request_sha256"]:
            raise ValueError("pinned admission request hash mismatch")
        lexical = Path(payload["project_root"])
        if lexical.is_absolute():
            assert_no_reparse_path(Path(lexical.anchor), lexical)
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        raw_preparation = payload["admission_request"]["plan_request"]["preparation_request"]
        scope = _artifact_read_scope(raw_preparation)
        scope_result = _artifact_scope_result(scope)
        raw_preparation.pop("artifact_read_root", None)
        raw_preparation.update(scope_result)
        # Pin the caller's bytes above, then retain the same canonical admission
        # identity used by enqueue. Null is the original project-only contract.
        payload["admission_request_sha256"] = sha(payload["admission_request"])
        admission = {"project_root": str(project), **payload["admission_request"]}
        request = admission["plan_request"]
        preparation = {"project_root": str(project), **request["preparation_request"]}
        database = _queue_path(project, preparation["queue_database_path"])
        _admit_ranking_paths(project, preparation, artifact_read_root=scope)
        plan = MlCandidateStatePlan.model_validate_json(
            json.dumps(request["expected_plan"])
        ).model_dump(mode="json")
        if plan != request["expected_plan"] or sha(plan) != request["expected_plan_sha256"]:
            raise ValueError("historical plan content commitment mismatch")
        operation = "state-queue.operation." + sha(admission)
        expected = _admitted_specs(plan, operation)
        ids = [spec.task_id for spec in expected]
        if len(set(ids)) != len(ids):
            raise ValueError("committed state tasks must be unique")
        # The existing recovery checks every ranking source path before its
        # first domain read, and rederives inputs without replaying admission.
        _revalidate_inputs(project, preparation, plan, mode, artifact_scope=True)
        selected = list(
            dict.fromkeys([*ids, *(d for s in expected for d in s.depends_on_task_ids)])
        )
        if len(selected) > 1000:
            raise ValueError("state inspection explicit task budget exceeded")
        _queue_path(project, str(database))
        attempted = True
        records = read_sqlite_queue_tasks(database_path=database, task_ids=selected)
        by_id = {record.spec.task_id: record for record in records}
        if [by_id[task_id].spec for task_id in ids] != list(expected):
            raise ValueError("committed state group differs from current queue specs")
        observations = [_observation(by_id[task_id], by_id) for task_id in ids]
        digest = sha([record.model_dump(mode="json") for record in records])
        return result(
            status="ok",
            **scope_result,
            inspection_id="ml-state-inspection."
            + sha({"admission": sha(admission), "queue": digest}),
            operation_id=operation,
            plan_id=plan["plan_id"],
            candidate_ref=plan["candidate_ref"],
            reaction_edge_ref=plan["reaction_edge_ref"],
            queue_observation_sha256=digest,
            task_observations=observations,
            state_counts={
                state.value: sum(by_id[t].state is state for t in ids) for state in QueueTaskState
            },
            all_states_completed=all(by_id[t].state is QueueTaskState.COMPLETED for t in ids),
            all_states_terminal=all(by_id[t].is_terminal for t in ids),
            has_failed_or_cancelled_states=any(
                by_id[t].state in {QueueTaskState.FAILED, QueueTaskState.CANCELLED} for t in ids
            ),
            queue_records_verified=True,
            candidate_inputs_revalidated=True,
            validation_scope="current_queue_declarations_and_committed_inputs; not_runner_or_science_verification",
            replay_request=payload,
            limitations=[
                "Completed queue states require original collected outputs and scientific review.",
                "Retry eligibility and next actions do not grant execution or retry permission.",
                "Input publication, live runner state and actual execution are not verified.",
                "One queue read snapshot; original file sources are not an atomic shared snapshot.",
                "SQLite read-only connections may coordinate WAL shared-memory sidecars.",
            ],
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(blockers=[exc.code])
    except (OSError, KeyError, ValueError, TypeError, OverflowError, StopIteration) as exc:
        return result(
            blockers=["ml_state_inspection_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
