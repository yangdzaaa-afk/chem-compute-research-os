"""Persist a rederived state plan through the existing strict local queue.

Each insertion uses core's transaction and operation authorization. Group
admission is resumable, not atomic: failures may leave a verified prefix and
immutable evidence. No task is claimed, materialized or dispatched here.
"""

from __future__ import annotations

import hashlib
import inspect
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    evaluate_authorization_ticket_for_side_effect,
)
from chem_compute_core.contracts import GateStatus
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_mcp_shared import JsonDict, ToolSpec
from jsonschema import Draft202012Validator

from chem_compute_campaign import MlCandidateStatePlan, compile_ml_candidate_state_plan
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskRecord,
    QueueTaskSpec,
    SqliteQueueConsumer,
    read_sqlite_queue_tasks,
)
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    configured_authorization_context,
    resolve_project_root,
)
from servers.ml_queue_admission import _existing_record, _publish, _queue_path
from servers.ml_vasp_preparation import _state_plan_schema, ml_train_plan_vasp_states


def _schema(*, artifact_scope: bool = False) -> JsonDict:
    # Publication/inspection/collection must opt in at their own boundaries.
    plan = _state_plan_schema(artifact_scope=artifact_scope)
    definitions = plan.pop("$defs")
    plan["properties"].pop("project_root")
    plan["required"].remove("project_root")
    plan["required"].extend(["expected_plan", "expected_plan_sha256"])
    return {
        "type": "object",
        "properties": {
            "project_root": {"type": "string", "minLength": 1},
            "plan_request": plan,
        },
        "required": ["project_root", "plan_request"],
        "additionalProperties": False,
        "$defs": definitions,
    }


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="ml_train_enqueue_vasp_states",
            description=(
                "Revalidate a complete pinned ml_train_plan_vasp_states replay_request (omit "
                "its project_root inside plan_request). Persist all state specs in the same "
                "existing project-local queue, preserving fixed inputs and candidate lineage. "
                "Check every existing spec for conflicts before writes; identical tasks retain "
                "their current state. Automatically record intent, aggregate-budget enqueue-only "
                "authority and full readback under external CHEM_COMPUTE_EVIDENCE_ROOT. Replay "
                "revalidates sources and fills missing tasks after partial failure; no overwrite, "
                "claim, dispatch, model or scientific execution. Group writes are not atomic. "
                "Daily modes only. A failed write attempt may leave tasks/evidence; reuse replay_request."
                " Optional plan_request.preparation_request.artifact_read_root admits external "
                "model/prediction reads only. Its normalized value binds operation/intent/authority; "
                "sources are revalidated after authority recording and before missing "
                "state insertions. CSV/pool/queue and shared schema defaults remain project-local."
                " Exact durable intent permits recovery after parent/existing-state progress; "
                "without that intent first-time planning is still required. Read-only context "
                "lookup creates no directories and grants no authority. Recheck intent, current "
                "context, all sources and group specs at queue and success boundaries; retain "
                "current enqueue-only authorization and existing task progress."
            ),
            input_schema=_schema(artifact_scope=True),
            handler=ml_train_enqueue_vasp_states,
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        )
    ]


def _current(database: Path, expected: QueueTaskRecord) -> QueueTaskRecord | None:
    record = _existing_record(database, expected)
    # State plans pin the enqueue timestamp too. Only the mutable task state
    # may have advanced; retry must not reset, repair or overwrite that state.
    if record is not None and record.spec != expected.spec:
        raise ValueError("prepared state task spec conflict")
    return record


def _admitted_specs(plan: JsonDict, operation_id: str) -> tuple[QueueTaskSpec, ...]:
    """Use the same fixed specs for strict admission and later read-only binding."""
    specs = []
    for raw in plan["task_specs"]:
        spec = dict(raw)
        spec["authorization_ref"] = DomainRef(
            ref_type="authorization", ref_id="auth.local." + operation_id
        ).model_dump(mode="json")
        spec["evidence_refs"] = list(dict.fromkeys([*raw["evidence_refs"], operation_id]))
        specs.append(QueueTaskSpec.model_validate_json(json.dumps(spec)))
    return tuple(specs)


def _implementation_sha256() -> str:
    from servers.ml_state_collection import _revalidate_inputs

    return sha(
        {
            name: hashlib.sha256(Path(inspect.getfile(value)).read_bytes()).hexdigest()
            for name, value in {
                "adapter": ml_train_enqueue_vasp_states,
                "plan_adapter": ml_train_plan_vasp_states,
                "compiler": compile_ml_candidate_state_plan,
                "queue_helpers": _existing_record,
                "queue": SqliteQueueConsumer,
                "authorization": evaluate_authorization_ticket_for_side_effect,
                "authorization_context": configured_authorization_context,
                "source_recovery": _revalidate_inputs,
            }.items()
        }
    )


def ml_train_enqueue_vasp_states(arguments: JsonDict) -> JsonDict:
    from servers.ml_queued_candidate_check import _admit_ranking_paths
    from servers.ml_state_collection import _revalidate_inputs
    from servers.ml_train import _artifact_read_scope, _artifact_scope_result

    mode = active_execution_mode() or configured_execution_mode()
    persistence_attempted = False
    queue_write_attempted = False
    observed_ids: list[str] = []
    progress: JsonDict = {}

    def result(**values: object) -> JsonDict:
        return {
            "schema_version": "chem.compute.ml.state-queue-admission.v1",
            "status": "ok",
            "execution_mode": mode.value,
            "side_effect_level": "P1_local_queue_write",
            "side_effects_executed": None if persistence_attempted else False,
            "side_effects_may_have_occurred": persistence_attempted,
            "persistence_attempted": persistence_attempted,
            "queue_write_attempted": queue_write_attempted,
            "observed_task_ids": list(observed_ids),
            "admission_complete": False,
            "queue_records_verified": False,
            "runner_dispatch_permitted": False,
            "training_executed": False,
            "model_execution_verified": False,
            "uncertainty_calibrated": False,
            "qualification_ceiling": "engineering_validation",
            **progress,
            **values,
        }

    if mode not in {ExecutionMode.ASSIST, ExecutionMode.REPRODUCIBLE}:
        return result(status="BLOCK", blockers=["ml_state_queue_daily_mode_required"])
    try:
        payload = json.loads(json.dumps(arguments, allow_nan=False))
        if not Draft202012Validator(_schema(artifact_scope=True)).is_valid(payload):
            raise ValueError("state queue admission request schema is invalid")
        project = resolve_project_root(payload["project_root"])
        payload["project_root"] = str(project)
        request = payload["plan_request"]
        preparation = request["preparation_request"]
        scope = _artifact_read_scope(preparation)
        preparation.pop("artifact_read_root", None)
        preparation.update(_artifact_scope_result(scope))
        database = _queue_path(project, preparation["queue_database_path"])
        _admit_ranking_paths(project, preparation, artifact_read_root=scope)
        plan = MlCandidateStatePlan.model_validate_json(
            json.dumps(request["expected_plan"])
        ).model_dump(mode="json")
        plan_sha256 = sha(plan)
        if plan != request["expected_plan"] or plan_sha256 != request["expected_plan_sha256"]:
            raise ValueError("historical plan content commitment mismatch")
        operation_id = "state-queue.operation." + sha(payload)
        specs = _admitted_specs(plan, operation_id)
        intent = {
            "schema_version": "chem.compute.ml.state-queue-intent.v1",
            "operation_id": operation_id,
            "replay_request": payload,
            "plan_sha256": plan_sha256,
            "admitted_task_specs": [s.model_dump(mode="json") for s in specs],
        }
        intent_raw = (
            json.dumps(intent, sort_keys=True, separators=(",", ":"), allow_nan=False) + "\n"
        ).encode()
        context = configured_authorization_context(
            {"project_root": str(project)}, create_directories=False
        )
        evidence = Path(context["evidence_root"])
        directory = evidence / "state-queue-operations" / operation_id
        intent_path = directory / "intent.json"

        def revalidate_intent():
            current = configured_authorization_context(
                {"project_root": str(project)}, create_directories=False
            )
            if current != context:
                raise ValueError("state admission evidence context changed")
            assert_no_reparse_path(evidence, intent_path)
            if not intent_path.is_file() or intent_path.stat().st_size != len(intent_raw):
                raise ValueError("original state admission intent content conflict or missing")
            with intent_path.open("rb") as handle:
                if handle.read(len(intent_raw) + 1) != intent_raw:
                    raise ValueError("original state admission intent content conflict or missing")

        assert_no_reparse_path(evidence, intent_path)
        fixed_preparation = {"project_root": str(project), **preparation}
        if intent_path.exists():
            # Only an exact durable intent can bypass first-time parent checks.
            # Current call authorization still controls every missing insertion.
            revalidate_intent()
            _revalidate_inputs(project, fixed_preparation, plan, mode, artifact_scope=True)
        else:
            planned = ml_train_plan_vasp_states({"project_root": str(project), **request})
            if planned["status"] != "ok":
                return result(status="BLOCK", blockers=planned["blockers"])
            if planned["plan"] != plan or planned["plan_sha256"] != plan_sha256:
                raise ValueError("initial state plan differs from pinned commitment")

        progress.update(operation_id=operation_id, replay_request=payload)
        now = datetime.now(UTC)
        ticket = AuthorizationTicketModel(
            authorization_ticket_id="auth.local." + operation_id,
            approval_decision_ref="local-tool-call:" + operation_id,
            side_effect_level="P1",
            allowed_actions=["queue.enqueue"],
            runner_profile_refs=sorted({s["runner_profile_ref"] for s in plan["task_specs"]}),
            resource_limits=plan["resource_budget"],
            target_environment="local",
            expires_at=now + timedelta(minutes=5),
            stop_conditions=["Local fixed-state enqueue only; no dispatch or command execution."],
        )

        def resolve(ref):
            return ticket if ref.ref_id == ticket.authorization_ticket_id else None

        options = {
            "skip_authorization": False,
            "authorization_ticket_resolver": resolve,
            "target_environment": "local",
        }
        preview = InMemoryQueueConsumer(**options)
        # The original plan retains parent provenance, while these fixed specs
        # use this operation's independent enqueue-only authority.
        expected = [preview.enqueue_task(spec) for spec in specs]

        def revalidate_committed_plan():
            revalidate_intent()
            _queue_path(project, str(database))
            _admit_ranking_paths(project, fixed_preparation, artifact_read_root=scope)
            _revalidate_inputs(project, fixed_preparation, plan, mode, artifact_scope=True)
            for item in expected:
                _current(database, item)

        # Check the whole group before the first persistent write. A later race
        # can still cause a partial result, so every insertion checks again.
        for item in expected:
            _current(database, item)
        evaluation = evaluate_authorization_ticket_for_side_effect(
            ticket,
            action="queue.enqueue",
            target_environment="local",
            operator="local_tool_call",
            purpose="Persist exactly the pinned local state group; no execution permission.",
            authoritative_refs=[operation_id, str(project), sha(intent), plan["plan_id"]],
            requested_resources=plan["resource_totals"],
            now=now,
        )
        if evaluation.gate.status != GateStatus.PASS:
            raise ValueError("local state enqueue authorization denied")
        code_sha256 = _implementation_sha256()
        persistence_attempted = True
        writable_context = configured_authorization_context({"project_root": str(project)})
        if writable_context != context:
            raise ValueError("state admission evidence context changed before persistence")
        attempt = uuid4().hex
        auth_path = directory / (attempt + ".authorized.json")
        outcome_path = directory / (attempt + ".outcome.json")
        for path in (intent_path, auth_path, outcome_path):
            assert_no_reparse_path(evidence, path)
        _publish(evidence, intent_path, intent)
        authorization = {
            "schema_version": "chem.compute.ml.state-queue-authorization.v1",
            "operation_id": operation_id,
            "intent_sha256": sha(intent),
            "created_at": now.isoformat(),
            "implementation_sha256": code_sha256,
            "ticket": ticket.model_dump(mode="json"),
            "evaluation": evaluation.model_dump(mode="json"),
        }
        _publish(evidence, auth_path, authorization)
        progress.update(
            intent_path=str(intent_path),
            authorization_record_path=str(auth_path),
            authorization_record_sha256=sha(authorization),
        )
        revalidate_committed_plan()
        # Recheck the entire group after recording authority, before inserting
        # the first task, so newly visible known conflicts do not add a prefix.
        for item in expected:
            _current(database, item)
        queue_write_attempted = True
        queue = SqliteQueueConsumer(database_path=database, **options)
        for item in expected:
            _queue_path(project, str(database))
            if _current(database, item) is None:
                revalidate_committed_plan()
                try:
                    queue.enqueue_task(item.spec)
                except ValueError as exc:
                    if str(exc) != f"Task {item.spec.task_id} already exists":
                        raise
                    if _current(database, item) is None:
                        raise
            observed_ids.append(item.spec.task_id)
        revalidate_committed_plan()
        records = read_sqlite_queue_tasks(database_path=database, task_ids=observed_ids)
        if [r.spec for r in records] != [r.spec for r in expected]:
            raise ValueError("state group queue readback mismatch")
        exported = [r.model_dump(mode="json") for r in records]
        outcome = {
            "schema_version": "chem.compute.ml.state-queue-outcome.v1",
            "operation_id": operation_id,
            "authorization_record_sha256": sha(authorization),
            "tasks": exported,
            "tasks_sha256": sha(exported),
            "recorded_at": datetime.now(UTC).isoformat(),
        }
        _publish(evidence, outcome_path, outcome)
        revalidate_committed_plan()
        return result(
            side_effects_executed=True,
            admission_complete=True,
            queue_records_verified=True,
            tasks=exported,
            tasks_sha256=sha(exported),
            plan_sha256=plan_sha256,
            outcome_record_path=str(outcome_path),
            outcome_record_sha256=sha(outcome),
            candidate_inputs_revalidated=True,
            group_transaction_atomic=False,
        )
    except AuthorizationTicketRootPolicyError as exc:
        return result(status="BLOCK", blockers=[exc.code])
    except (OSError, KeyError, ValueError, TypeError, OverflowError) as exc:
        return result(
            status="BLOCK",
            blockers=["ml_state_queue_admission_failed"],
            exception_type=type(exc).__name__,
            message=str(exc)[:500],
        )
