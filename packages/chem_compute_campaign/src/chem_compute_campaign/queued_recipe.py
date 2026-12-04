"""Bind finite registered recipes to the existing queue and dispatcher.

The runner executes existing recipe adapters. Its records use the application's
existing durable-state store; they are observations, never execution authority.
An interrupted operation stays unknown. Only a saved waiting monitor can be
observed again, with the same attempt and continuation identity.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateStorePort,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
    durable_state_payload_sha256,
)
from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError
from chem_compute_core.workflow_envelope import NextStageHandoff, StageReceipt

from chem_compute_campaign.autonomous_orchestration import (
    AutonomousStepResult,
    _invoke_registered_recipe_stage,
    _recipe_attempt_id,
    _recipe_steps,
)
from chem_compute_campaign.campaign_queue_orchestrator import CampaignQueueOrchestrator
from chem_compute_campaign.task_graph import CampaignDagNodeSpec
from chem_compute_campaign.workflow_recipe_registry import (
    ToolInvoker,
    WorkflowRecipeRegistry,
    validate_recipe_inputs,
)
from chem_compute_core import (
    InMemoryRunnerDispatcher,
    QueueTaskSpec,
    QueueTaskState,
    RunnerCapabilities,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    RunnerQueueState,
    RunnerQueueStatus,
)

PROFILE = "registered-recipe.v1"
SCHEMA = "chem_compute_campaign.queued_recipe_stage.v1"


def registered_recipe_engine(recipe_id: str) -> str:
    if recipe_id.startswith("vasp."):
        return "vasp"
    if recipe_id == "gaussian.lifecycle.v1":
        return "gaussian"
    if recipe_id == "md.gromacs-lifecycle.v1":
        return "md"
    if recipe_id == "ml.random-forest-compute.v1":
        return "ml"
    raise ValueError("workflow_queue_engine_not_supported")


def diagnostic_exception_message(message: str) -> str:
    """Retain diagnostic text while removing credential values from persisted failures."""
    text = re.sub(r"[\x00-\x1f\x7f]", " ", message)
    text = re.sub(
        r"(?i)\b(?:password|secret(?:[-_ ]token)?|token|api[-_ ]?key|authorization)"
        r"\s*[:=]\s*(?:\"[^\"]*\"|'[^']*'|[^,;\s]+)",
        "[redacted credential]", text,
    )
    text = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [redacted]", text)
    text = re.sub(
        r"(?i)\b([a-z][a-z0-9+.-]*://)[^/@\s:]+:[^/@\s]+@",
        r"\1[redacted]@", text,
    )
    return text[:4096]


def restore_recipe_context(plan: Mapping[str, Any], store: DurableStateStorePort) -> dict[str, Any]:
    """Retain operational paths in existing adapter state, apart from plan views."""
    key = DurableStateKey(scope="campaign.recipe_context", entity_id=plan["plan_id"])
    schema = "chem_compute_campaign.queued_recipe_context.v1"
    record = store.read(key)
    if record is None:
        payload = {
            "plan_content_sha256": plan["plan_content_sha256"],
            "recipe_inputs": plan["recipe_inputs"],
            "resource_scope": {"project_root": plan["resource_scope"].get("project_root")},
        }

        def redacted(value: Any) -> Any:
            if isinstance(value, Mapping):
                if any(
                    any(
                        part in str(key).lower()
                        for part in ("secret", "token", "password", "credential", "ticket")
                    )
                    for key in value
                ):
                    raise ValueError("workflow_queue_secret_input_not_persistable")
                return any(redacted(item) for item in value.values())
            if isinstance(value, list):
                return any(redacted(item) for item in value)
            return isinstance(value, str) and "[redacted]" in value

        if redacted(payload):
            raise ValueError("workflow_queue_execution_context_unavailable")
        receipt = store.compare_and_set(
            DurableStateWriteRequest(
                key=key,
                schema_ref=schema,
                expected_revision=0,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        record = receipt.record
    if (
        record is None
        or record.schema_ref != schema
        or (record.payload.get("plan_content_sha256") != plan["plan_content_sha256"])
    ):
        raise ValueError("workflow_queue_execution_context_mismatch")
    return {**plan, **record.payload}


class RegisteredRecipeRunner:
    """Engine runner adapter for the finite application-owned recipe registry."""

    def __init__(
        self,
        *,
        plan: Mapping[str, Any],
        registry: WorkflowRecipeRegistry,
        queue: Any,
        state_store: DurableStateStorePort,
        invoke_tool: ToolInvoker,
    ) -> None:
        self.plan = plan
        self.registry = registry
        self.recipe = registry.recipe(str(plan["recipe_id"]), mode="execute", inputs=plan.get("recipe_inputs") or {})
        self.inputs = validate_recipe_inputs(self.recipe, plan.get("recipe_inputs") or {})
        self.queue = queue
        self.store = state_store
        self.invoke_tool = invoke_tool
        self.stages = {stage.stage_id: stage for stage in self.recipe.stages}
        self.steps = {step.step_id: step for step in _recipe_steps(self.recipe)}

    def _key(self, run_id: str) -> DurableStateKey:
        return DurableStateKey(scope="campaign.recipe_stage", entity_id=run_id)

    def _read(self, run_id: str) -> Any:
        record = self.store.read(self._key(run_id))
        if record is None or record.schema_ref != SCHEMA:
            raise ValueError("workflow_queue_run_missing")
        return record

    def _save(self, run_id: str, revision: int, payload: dict[str, Any]) -> None:
        receipt = self.store.compare_and_set(
            DurableStateWriteRequest(
                key=self._key(run_id),
                schema_ref=SCHEMA,
                expected_revision=revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        if receipt.status == DurableStateWriteStatus.CONFLICT:
            raise ValueError("workflow_queue_stage_conflict")

    def result(self, run_id: str) -> dict[str, Any] | None:
        record = self._read(run_id)
        value = record.payload.get("result")
        if isinstance(value, dict):
            return dict(value)
        failure = record.payload.get("failure_observation")
        if not isinstance(failure, dict):
            return None
        return {
            "status": "unknown",
            "blockers": [
                f"workflow_queue_handler_exception:{failure['exception_type']}: "
                f"{failure['exception_message']}"
            ],
            "failure_observation": dict(failure),
        }

    def bind_queue_attempt(self, run_id: str, attempt_id: str | None) -> None:
        if not attempt_id:
            return
        record = self._read(run_id)
        failure = record.payload.get("failure_observation")
        if not isinstance(failure, dict) or failure.get("queue_attempt_id") is not None:
            return
        self._save(
            run_id,
            record.revision,
            {
                **record.payload,
                "failure_observation": {**failure, "queue_attempt_id": attempt_id},
            },
        )

    def _execute(self, run_id: str, revision: int, payload: dict[str, Any], *, resumed: Any=None) -> Any:
        stage = self.stages[payload["stage_id"]]
        completed = {}
        for parent in stage.depends_on:
            task = self.queue.get_task(f"{self.plan['plan_id']}.{parent}")
            if task is None or task.state != QueueTaskState.COMPLETED or not task.run_id:
                raise ValueError("workflow_queue_predecessor_unavailable")
            result = self.result(task.run_id)
            if result is None:
                raise ValueError("workflow_queue_predecessor_receipt_missing")
            completed[parent] = AutonomousStepResult(
                step_id=parent,
                tool_name=self.stages[parent].tool_name,
                status="completed",
                result=result,
            )
        payload = {key: value for key, value in payload.items() if key != "result"}
        self._save(run_id, revision, {**payload, "state": "executing"})
        tool_invoked = False

        def invoke_tracked(tool_name: str, arguments: dict[str, Any]) -> Any:
            nonlocal tool_invoked
            tool_invoked = True
            return self.invoke_tool(tool_name, arguments)

        try:
            result = dict(
                _invoke_registered_recipe_stage(
                    step=self.steps[stage.stage_id],
                    stage=stage,
                    recipe=self.recipe,
                    inputs=self.inputs,
                    registry=self.registry,
                    invoke_tool=invoke_tracked,
                    completed=completed,
                    resume_stage_receipts={stage.stage_id: resumed} if resumed else {},
                    workflow_id=self.plan["plan_id"],
                    resume_token=None,
                    project_root=self.plan["resource_scope"].get("project_root"),
                )
            )
        except Exception as exc:
            # An exception after crossing the adapter boundary cannot prove
            # that submit did not happen. Never replay this stage automatically.
            details = getattr(exc, "details", {})
            details = details if isinstance(details, Mapping) else {}
            crossed = (
                tool_invoked
                and details.get("handler_executed") is not False
                and stage.side_effect_level in {"local_write", "remote_write", "process_execution"}
            )
            stage_attempt_id = (
                resumed.attempt_id
                if resumed
                else _recipe_attempt_id(self.plan["plan_id"], stage.stage_id)
            )
            failure = {
                "exception_type": str(details.get("exception_type") or type(exc).__name__),
                "exception_message": diagnostic_exception_message(
                    str(details.get("exception_message") or str(exc))
                ),
                "error_code": details.get("error_code"),
                "stage_id": stage.stage_id,
                "task_id": payload["request"]["task_id"],
                "run_id": run_id,
                "attempt_id": stage_attempt_id,
                "stage_attempt_id": stage_attempt_id,
                "queue_attempt_id": None,
                "side_effect_boundary_crossed": crossed,
                "file_side_effect_possible": crossed
                and stage.side_effect_level in {"local_write", "remote_write"},
                "scheduler_side_effect_possible": crossed and stage.stage_kind == "submit",
                "retryable": False,
                "continuation_allowed": False,
                "manual_reconciliation_required": crossed,
                "recovery_action": (
                    "reconcile_side_effects_before_new_plan"
                    if crossed
                    else "correct_cause_and_create_new_plan"
                ),
            }
            self._save(
                run_id,
                revision + 1,
                {
                    **payload,
                    "state": "unknown",
                    "blocker": type(exc).__name__,
                    "failure_observation": failure,
                },
            )
            return
        self._save(run_id, revision + 1, {**payload, "state": "observed", "result": result})

    def submit_dispatch(self, request: RunnerDispatchRequest) -> str:
        stage_id = request.task_payload.get("stage_id")
        if stage_id not in self.stages:
            raise RunnerSubmissionRejectedError("workflow_queue_stage_not_registered")
        run_id = "recipe-run." + durable_state_payload_sha256({"task": request.task_id})[:32]
        if self.store.read(self._key(run_id)) is not None:
            raise ValueError("workflow_queue_stage_already_reserved")
        payload = {"stage_id": stage_id, "request": request.model_dump(mode="json")}
        self._execute(run_id, 0, payload)
        return run_id

    def submit_task(self, **kwargs: Any) -> Any:
        raise RunnerSubmissionRejectedError("workflow_queue_requires_dispatch_context")

    def recover_accepted_submission(self, request: RunnerDispatchRequest) -> Any:
        run_id = "recipe-run." + durable_state_payload_sha256({"task": request.task_id})[:32]
        record = self.store.read(self._key(run_id))
        if record is None:
            return None
        saved = RunnerDispatchRequest.model_validate(record.payload["request"])
        if saved.model_dump(exclude={"requested_at"}) != request.model_dump(
            exclude={"requested_at"}
        ):
            raise ValueError("workflow_queue_dispatch_identity_mismatch")
        return RunnerDispatchReceipt(
            task_id=request.task_id,
            run_id=run_id,
            engine_family=request.engine_family,
            runner_profile_ref=request.runner_profile_ref,
            initial_state=self.get_status(run_id).state,
            dispatch_claim_id=request.dispatch_claim_id,
            queue_task_spec_sha256=request.queue_task_spec_sha256,
        )

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        record = self._read(run_id)
        result = record.payload.get("result") or {}
        state = {
            "completed": RunnerQueueState.COMPLETED,
            "failed": RunnerQueueState.FAILED,
            "blocked": RunnerQueueState.FAILED,
            "cancelled": RunnerQueueState.CANCELLED,
            "waiting": RunnerQueueState.RUNNING,
        }.get(str(result.get("status") or ""), RunnerQueueState.OBSERVED)
        return RunnerQueueStatus(run_id=run_id, state=state)

    def observe_waiting(self, run_id: str) -> None:
        record = self._read(run_id)
        result = record.payload.get("result") or {}
        if result.get("status") != "waiting":
            return
        stage = self.stages[record.payload["stage_id"]]
        if stage.stage_kind != "monitor":
            raise ValueError("workflow_queue_waiting_operation_not_observable")
        previous = StageReceipt.model_validate(result["stage_receipt"])
        self._execute(run_id, record.revision, record.payload, resumed=previous)

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        result = self.result(run_id)
        if result is None or result.get("status") != "completed":
            raise ValueError("workflow_queue_output_unavailable")
        receipt = StageReceipt.model_validate(result["stage_receipt"])
        if not receipt.output_refs:
            raise ValueError("workflow_queue_output_refs_missing")
        return (receipt.receipt_ref, *(ref.ref_id for ref in receipt.output_refs))

    def cancel(self, run_id: str) -> Any:
        raise ValueError("workflow_queue_cancel_not_supported")

    def get_capabilities(self) -> RunnerCapabilities:
        return RunnerCapabilities(
            engine_family=registered_recipe_engine(self.recipe.recipe_id),
            supported_profiles=(PROFILE,),
            max_concurrent_runs=1,
            current_load=0,
            available_capacity=1,
        )


def advance_queued_recipe(
    *,
    plan: Any,
    registry: Any,
    queue: Any,
    state_store: Any,
    invoke_tool: Any,
    operation_authorizer: Any,
    limit: int = 1,
    reconcile_only: bool = False,
) -> dict[str, Any]:
    """Enqueue idempotently and advance at most ``limit`` registered stages."""
    if type(limit) is not int or not 0 <= limit <= 20:
        raise ValueError("workflow_queue_dispatch_limit_invalid")
    runner = RegisteredRecipeRunner(
        plan=plan, registry=registry, queue=queue, state_store=state_store, invoke_tool=invoke_tool
    )
    plan_id = plan["plan_id"]
    recipe = runner.recipe
    engine_family = registered_recipe_engine(recipe.recipe_id)
    nodes = tuple(
        CampaignDagNodeSpec(
            node_id=stage.stage_id,
            engine_family=engine_family,
            owner_package="chem_compute_campaign",
            node_type="registered_recipe_stage",
            task_ref_id=f"{plan_id}.{stage.stage_id}",
            task_ref_type="workflow_stage",
            depends_on=stage.depends_on,
        )
        for stage in recipe.stages
    )
    for stage in recipe.stages:
        spec = QueueTaskSpec(
            task_id=f"{plan_id}.{stage.stage_id}",
            campaign_id=plan_id,
            graph_id=plan_id,
            node_id=stage.stage_id,
            engine_family=engine_family,
            runner_profile_ref=PROFILE,
            task_payload={
                "plan_id": plan_id,
                "recipe_id": recipe.recipe_id,
                "stage_id": stage.stage_id,
                "plan_sha256": plan["plan_content_sha256"],
                "recipe_sha256": durable_state_payload_sha256(recipe.model_dump(mode="json")),
            },
            depends_on_task_ids=tuple(f"{plan_id}.{parent}" for parent in stage.depends_on),
        )
        existing = queue.get_task(spec.task_id)
        if existing is None:
            queue.enqueue_task(spec)
        elif existing.spec.model_dump(exclude={"enqueued_at"}) != spec.model_dump(
            exclude={"enqueued_at"}
        ):
            raise ValueError("workflow_queue_task_conflict")
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        operation_authorizer=operation_authorizer,
        state_store=state_store,
        state_namespace=plan_id,
    )
    dispatcher.register_runner(engine_family, runner)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    for stage in recipe.stages:
        task = queue.get_task(f"{plan_id}.{stage.stage_id}")
        if (
            not reconcile_only
            and limit > 0
            and task.run_id
            and task.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING}
        ):
            runner.observe_waiting(task.run_id)
    reconciliation = orchestrator.reconcile_active_tasks(
        campaign_id=plan_id,
        graph_id=plan_id,
        nodes=nodes,
    )
    dispatched = (
        ()
        if reconcile_only or limit == 0
        else orchestrator.dispatch_ready_tasks(campaign_id=plan_id, limit=limit)
    )
    schedule = orchestrator.poll_and_update(campaign_id=plan_id, graph_id=plan_id, nodes=nodes)
    records = [queue.get_task(f"{plan_id}.{stage.stage_id}") for stage in recipe.stages]
    for task in records:
        if task.run_id:
            runner.bind_queue_attempt(task.run_id, task.attempt_id)
    bindings = []
    for task in records:
        result = runner.result(task.run_id) if task.run_id else None
        receipt = (
            StageReceipt.model_validate(result["stage_receipt"])
            if result and isinstance(result.get("stage_receipt"), dict)
            else None
        )
        bindings.append(
            {
                "node_id": task.spec.node_id,
                "task_id": task.spec.task_id,
                "dispatch_claim_id": task.dispatch_claim_id,
                "run_id": task.run_id,
                "queue_attempt_id": task.attempt_id,
                "stage_attempt_id": receipt.attempt_id if receipt else None,
                "stage_receipt_ref": receipt.receipt_ref if receipt else None,
                "completion_receipt": task.completion_receipt.model_dump(mode="json")
                if task.completion_receipt
                else None,
                "output_refs": [ref.model_dump(mode="json") for ref in receipt.output_refs]
                if receipt
                else [],
                "failure_observation": result.get("failure_observation") if result else None,
            }
        )
    possible_results = [runner.result(task.run_id) for task in records if task.run_id]
    results = [result for result in possible_results if result is not None]
    finished = all(task.state == QueueTaskState.COMPLETED for task in records)
    failed = any(
        task.state in {QueueTaskState.FAILED, QueueTaskState.CANCELLED, QueueTaskState.BLOCKED}
        for task in records
    )
    unknown = any(
        task.dispatch_claim_id
        or (task.run_id and runner.get_status(task.run_id).state == RunnerQueueState.OBSERVED)
        for task in records
        if task.state != QueueTaskState.COMPLETED
    )
    status = "completed" if finished else "blocked" if failed or unknown else "waiting"
    stage_receipts = [
        StageReceipt.model_validate(result["stage_receipt"])
        for result in results
        if isinstance(result.get("stage_receipt"), dict)
    ]
    resume_token = (
        f"queue:{plan_id}:"
        + durable_state_payload_sha256(
            {
                "tasks": [task.model_dump(mode="json") for task in records],
                "runner_revisions": [
                    runner._read(task.run_id).revision for task in records if task.run_id
                ],
            }
        )[:20]
        if status == "waiting"
        else None
    )
    next_action_handoffs = _build_next_action_handoffs(
        plan=plan, recipe=recipe, receipts=stage_receipts, resume_token=resume_token
    )
    legacy_next_action = (
        "Use the listed next_action_handoffs with the existing public tool; missing prerequisites "
        "remain blocked."
        if next_action_handoffs
        else "Continue the saved queue plan; unknown submissions require reconciliation."
    )
    return {
        "status": status,
        "plan_id": plan_id,
        "execution_backend": "queue",
        "resume_token": resume_token,
        "needs_continuation": status == "waiting",
        "needs_user_intervention": status == "blocked",
        "blockers": list(
            dict.fromkeys(
                [blocker for result in results for blocker in result.get("blockers", [])]
                + [blocker for report in reconciliation for blocker in report.blockers]
                + (["workflow_queue_submission_outcome_unknown"] if unknown else [])
            )
        ),
        "next_action": legacy_next_action,
        "qualification_ceiling": "not_qualified",
        "publication_ready": False,
        "can_promote_to_success": False,
        "queue_tasks": [task.model_dump(mode="json") for task in records],
        "stage_bindings": bindings,
        "dispatch_results": [item.model_dump(mode="json") for item in dispatched],
        "reconciliation": [item.model_dump(mode="json") for item in reconciliation],
        "schedule": schedule.model_dump(mode="json"),
        "stage_receipts": [receipt.model_dump(mode="json") for receipt in stage_receipts],
        "failure_observations": [
            result["failure_observation"]
            for result in results
            if isinstance(result.get("failure_observation"), dict)
        ],
        "next_stage_handoffs": [
            handoff for result in results for handoff in result.get("handoffs", [])
        ],
        "next_action_handoffs": next_action_handoffs,
        "side_effects_executed": bool(dispatched),
    }


def _build_next_action_handoffs(
    *, plan: Any, recipe: Any, receipts: list[StageReceipt], resume_token: str | None
) -> list[dict[str, Any]]:
    """Project callable follow-ups from real receipts without granting authority.

    Recipe inputs and producer refs are the same values the registered adapter
    would resolve on continuation.  A candidate record is emitted only when a
    parsed, integrity-checked output exists; it remains bounded by the receipt
    state and never becomes a scientific claim or publication record.
    """

    by_stage = {receipt.stage_id: receipt for receipt in receipts}
    actions: list[dict[str, Any]] = []
    project_root = (plan.get("resource_scope") or {}).get("project_root")
    for stage in recipe.stages:
        receipt = by_stage.get(stage.stage_id)
        if receipt is None:
            continue
        successors = [candidate for candidate in recipe.stages if stage.stage_id in candidate.depends_on]
        for successor in successors:
            next_receipt = by_stage.get(successor.stage_id)
            if next_receipt is not None:
                continue
            if receipt.state != "completed" and not resume_token:
                continue
            arguments = {"plan_id": plan["plan_id"], "resume_token": resume_token, "execute": True}
            sources = {
                "plan_id": "research_plan:plan_id",
                "resume_token": "queue_snapshot:current_resume_token",
                "execute": "explicit_current_call",
            }
            missing: list[str] = []
            if isinstance(project_root, str) and project_root.strip():
                arguments["project_root"] = project_root
                sources["project_root"] = "research_plan:resource_scope.project_root"
            else:
                missing.append("project_root:active_project_context_required")
            if receipt.state != "completed":
                missing.append(f"predecessor_state:{receipt.stage_id}={receipt.state}")
            if not receipt.output_refs:
                missing.append(f"predecessor_output_refs:{receipt.stage_id}")
            sources["recipe_stage"] = f"recipe:{recipe.recipe_id}:stage:{successor.stage_id}"
            sources["stage_inputs"] = ";".join(
                f"{name}<-{binding.source}:{binding.predecessor_stage or binding.input_name or binding.receipt_field}"
                for name, binding in successor.argument_sources.items()
            )
            action_payload = {
                "workflow_id": receipt.workflow_id,
                "recipe_id": receipt.recipe_id,
                "predecessor_refs": [receipt.receipt_ref],
                "input_refs": [ref.model_dump(mode="json") for ref in receipt.output_refs],
                "input_hash": _output_hash(receipt.output_refs) if receipt.output_refs else None,
                "next_stage": successor.stage_id,
                "next_tool": "chem_compute_research_continue",
                "router_server": "chem-compute",
                "side_effect_level": successor.side_effect_level,
                "parameter_sources": sources,
                "tool_arguments": arguments,
                "preconditions": list(dict.fromkeys(missing)),
                "requires_execution_authorization": successor.side_effect_level
                in {"remote_write", "process_execution"},
                "recipe_stage_tool": successor.tool_name,
                "evidence_candidate": _evidence_candidate(receipt),
            }
            if receipt.output_refs:
                action_payload = NextStageHandoff.model_validate(action_payload).model_dump(mode="json")
            actions.append(action_payload)

        if receipt.output_parsed or receipt.scientific_qualification_passed:
            engine = (
                "gaussian" if recipe.recipe_id.startswith("gaussian.")
                else "md" if recipe.recipe_id.startswith("md.")
                else "vasp" if recipe.recipe_id.startswith("vasp.")
                else "ml"
            )
            record_args = {
                "engine": engine,
                "run_id": receipt.legacy_run_id or receipt.attempt_id,
                "status": receipt.state,
                "artifact_ids": [ref.ref_id for ref in receipt.output_refs],
                "qualification_status": (
                    "passed" if receipt.scientific_qualification_passed else "parsed_only"
                ),
            }
            candidate = _evidence_candidate(receipt)
            missing = list(candidate["blockers"])
            missing.extend(["ticket_path", "command"])
            actions.append(
                {
                    "workflow_id": receipt.workflow_id,
                    "recipe_id": receipt.recipe_id,
                    "predecessor_refs": [receipt.receipt_ref],
                    "input_refs": [ref.model_dump(mode="json") for ref in receipt.output_refs],
                    "input_hash": _output_hash(receipt.output_refs),
                    "next_stage": "evidence-record",
                    "next_tool": "chem_compute_real_run_record",
                    "router_server": "chem-compute",
                    "side_effect_level": "local_write",
                    "parameter_sources": {
                        "run_id": f"receipt_field:{receipt.stage_id}.legacy_run_id|attempt_id",
                        "artifact_ids": f"output_ref:{receipt.stage_id}[*].ref_id",
                        "qualification_status": f"receipt_field:{receipt.stage_id}.qualification_ceiling",
                    },
                    "tool_arguments": record_args,
                    "preconditions": list(dict.fromkeys(missing)),
                    "requires_execution_authorization": True,
                    "evidence_candidate": candidate,
                }
            )
    return actions


def _output_hash(refs: Any) -> str:
    from chem_compute_core.workflow_envelope import output_refs_sha256

    return output_refs_sha256(refs)


def _evidence_candidate(receipt: StageReceipt) -> dict[str, Any]:
    blockers = list(receipt.blockers)
    if receipt.state != "completed":
        blockers.append(f"stage_state:{receipt.state}")
    if not receipt.output_refs:
        blockers.append("output_refs_missing")
    if not receipt.output_parsed:
        blockers.append("output_not_parsed")
    if not receipt.integrity_passed:
        blockers.append("output_integrity_not_passed")
    if receipt.preview or receipt.source_mode in {"preview", "fixture", "mock"}:
        blockers.append("preview_or_fixture_output")
    candidate_ready = (
        receipt.state == "completed"
        and bool(receipt.output_refs)
        and receipt.output_parsed
        and receipt.integrity_passed
        and not receipt.preview
        and receipt.source_mode not in {"fixture", "mock", "preview", "dry_run", "unknown"}
    )
    return {
        "status": "candidate" if candidate_ready else "blocked",
        "evidence_level": "parsed_output_candidate" if candidate_ready else "not_eligible",
        "receipt_ref": receipt.receipt_ref,
        "attempt_id": receipt.attempt_id,
        "output_refs": [ref.model_dump(mode="json") for ref in receipt.output_refs],
        "input_refs": [ref.model_dump(mode="json") for ref in receipt.input_refs],
        "qualification_ceiling": receipt.qualification_ceiling,
        "scientific_qualification_passed": receipt.scientific_qualification_passed,
        "claim_release_allowed": receipt.claim_release_allowed,
        "blockers": list(dict.fromkeys(blockers)),
    }
