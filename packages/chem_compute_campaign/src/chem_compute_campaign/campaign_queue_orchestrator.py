"""Campaign queue orchestrator - binds scheduler and repair branches to durable queue.

This module provides the integration layer between the campaign DAG scheduler,
repair branch orchestration, and the durable queue consumer + runner dispatcher.
"""

from __future__ import annotations

import hashlib
import math
import re
import sys
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.runner_dispatcher import (
    RunnerResponseBindingError as _RunnerResponseBindingError,
)
from chem_compute_core.runner_dispatcher import (
    validate_runner_queue_status as _checked_runner_status,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from chem_compute_campaign.task_graph import (
    CampaignDagNodeResult,
    CampaignDagNodeSpec,
    CampaignDagNodeState,
    CampaignDagSchedule,
    CampaignDagScheduledNode,
    CampaignDagScheduleStatus,
    schedule_multi_engine_campaign_dag,
)
from chem_compute_core import (
    QUEUE_CONSUMER_CONTRACT_VERSION,
    RUNNER_DISPATCHER_CONTRACT_VERSION,
    DomainRef,
    QueueConsumerPort,
    QueueDispatchRecoveryPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    QueueTaskState,
    RunnerDispatcherPort,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchReconciliationPort,
    RunnerDispatchRecoveryPort,
    RunnerDispatchRequest,
    RunnerQueueState,
)

CAMPAIGN_QUEUE_ORCHESTRATOR_VERSION = "chem_compute_campaign.queue_orchestrator.v1"
CAMPAIGN_QUEUE_OBSERVATION_VERSION = "chem_compute.campaign_queue_observation.v1"
ML_PROPOSAL_QUEUE_BINDING_VERSION = "chem_compute_campaign.ml_proposal_queue_binding.v1"


def _claimed_dispatch_request(task: QueueTaskRecord, claim_id: str) -> RunnerDispatchRequest:
    return RunnerDispatchRequest(
        task_id=task.spec.task_id,
        campaign_id=task.spec.campaign_id,
        engine_family=task.spec.engine_family,
        runner_profile_ref=task.spec.runner_profile_ref,
        task_payload=task.spec.task_payload,
        authorization_ref=task.spec.authorization_ref,
        decision_package_ref=task.spec.decision_package_ref,
        evidence_refs=task.spec.evidence_refs,
        resource_hints=task.spec.resource_hints,
        dispatch_claim_id=claim_id,
        queue_task_spec_sha256=durable_state_payload_sha256(task.spec.model_dump(mode="json")),
    )


def _evidence_covers_node(evidence_refs: tuple[str, ...], node: CampaignDagNodeSpec) -> bool:
    return (
        bool(evidence_refs)
        and all(ref.strip() for ref in evidence_refs)
        and set(node.evidence_output_refs).issubset(evidence_refs)
    )


def _checked_dispatch_response(
    result: object, task: QueueTaskRecord
) -> RunnerDispatchReceipt | RunnerDispatchFailure:
    response_type: type[RunnerDispatchReceipt] | type[RunnerDispatchFailure]
    if isinstance(result, RunnerDispatchReceipt):
        response_type = RunnerDispatchReceipt
    elif isinstance(result, RunnerDispatchFailure):
        response_type = RunnerDispatchFailure
    else:
        raise _RunnerResponseBindingError("dispatch_result_invalid")
    try:
        checked = response_type.model_validate(result.model_dump(mode="python", warnings=False))
    except (ValidationError, TypeError, ValueError):
        raise _RunnerResponseBindingError("dispatch_result_invalid") from None
    if checked.contract_version != RUNNER_DISPATCHER_CONTRACT_VERSION:
        raise _RunnerResponseBindingError("dispatch_result_invalid")
    if any(
        getattr(checked, field) != getattr(task.spec, field)
        for field in ("task_id", "engine_family", "runner_profile_ref")
    ):
        raise _RunnerResponseBindingError("dispatch_identity_mismatch")
    return checked


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _MlCampaignTaskProposal(_FrozenModel):
    proposal_id: str = Field(min_length=1)
    proposal_kind: str = "campaign_task_candidate"
    campaign_task_ref: str = Field(min_length=1)
    candidate_ref: str = Field(min_length=1)
    rank: int = Field(gt=0)
    selection_score: float = Field(allow_inf_nan=False)
    uncertainty: float = Field(ge=0, allow_inf_nan=False)
    selection_criterion_ref: str = Field(min_length=1)
    selection_rationale: str = Field(min_length=1)
    evidence_refs: tuple[str, ...] = Field(min_length=1)
    required_next_actions: tuple[str, ...] = ()
    side_effect_performed: bool = False
    prediction_provenance: dict[str, Any] | None = None
    prediction_provenance_sha256: str | None = None

    @field_validator("evidence_refs", "required_next_actions", mode="before")
    @classmethod
    def coerce_refs(cls, value: object) -> object:
        return tuple(value) if isinstance(value, list) else value

    @field_validator("evidence_refs")
    @classmethod
    def require_non_empty_evidence(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not ref.strip() for ref in value):
            raise ValueError("evidence_refs must contain non-empty references")
        return value


class CampaignQueueBinding(_FrozenModel):
    """Binding between a campaign and its queue orchestration."""

    contract_version: str = CAMPAIGN_QUEUE_ORCHESTRATOR_VERSION
    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)
    authorization_ref: DomainRef
    decision_package_ref: DomainRef
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CampaignExecutionStatus(_FrozenModel):
    """Status of campaign execution through the queue."""

    contract_version: str = CAMPAIGN_QUEUE_ORCHESTRATOR_VERSION
    campaign_id: str
    graph_id: str
    schedule_status: CampaignDagScheduleStatus
    pending_tasks: int = Field(ge=0)
    running_tasks: int = Field(ge=0)
    completed_tasks: int = Field(ge=0)
    failed_tasks: int = Field(ge=0)
    total_tasks: int = Field(ge=0)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CampaignTaskReconciliation(_FrozenModel):
    """Safe, redacted result of reconciling one active queue task after restart."""

    contract_version: str = CAMPAIGN_QUEUE_ORCHESTRATOR_VERSION
    task_id: str
    campaign_id: str
    graph_id: str
    before_state: QueueTaskState
    after_state: QueueTaskState
    runner_state: RunnerQueueState | None = None
    disposition: str
    evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    blockers: tuple[str, ...] = Field(default_factory=tuple)
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def bind_ml_campaign_proposal_to_queue(
    *,
    proposal: Mapping[str, Any] | BaseModel,
    campaign_id: str,
    graph_id: str,
    queue_consumer: QueueConsumerPort,
    authorization_ref: DomainRef,
    decision_package_ref: DomainRef,
    engine_family: str,
    runner_profile_ref: str,
    priority: QueueTaskPriority = QueueTaskPriority.NORMAL,
    depends_on_task_ids: tuple[str, ...] = (),
    resource_hints: Mapping[str, Any] | None = None,
) -> QueueTaskRecord:
    """Bind one ML ranking proposal to the durable campaign queue.

    The adapter consumes a structural proposal contract rather than importing
    the ML package, so campaign orchestration remains the owner of the
    cross-engine queue boundary. Rebinding the same proposal is idempotent;
    changing its task identity or payload fails closed.
    """

    payload_data = (
        proposal.model_dump(mode="python") if isinstance(proposal, BaseModel) else dict(proposal)
    )
    checked = _MlCampaignTaskProposal.model_validate(payload_data)
    if checked.proposal_kind != "campaign_task_candidate":
        raise ValueError("ML proposal kind is not queue-bindable")
    if checked.side_effect_performed:
        raise ValueError("ML proposal with a performed side effect cannot be rebound")
    if checked.prediction_provenance is not None:
        _validate_ml_prediction_provenance(checked.prediction_provenance)
        if (
            checked.prediction_provenance.get("contract_version")
            != "chem_compute_ml.prediction_provenance.v1"
            or checked.prediction_provenance_sha256
            != durable_state_payload_sha256(checked.prediction_provenance)
        ):
            raise ValueError("ML prediction provenance contract or hash mismatch")
        if "candidate_prediction_binding" in checked.prediction_provenance:
            _validate_ml_candidate_prediction_summary(
                payload_data, checked.prediction_provenance["candidate_prediction_binding"]
            )
    elif checked.prediction_provenance_sha256 is not None:
        raise ValueError("ML prediction provenance content required")
    evidence_refs = checked.evidence_refs
    proposal_id = checked.proposal_id
    candidate_ref = checked.candidate_ref
    campaign_task_ref = checked.campaign_task_ref
    task_id = f"{campaign_id}.ml-proposal.{proposal_id}"
    task_payload = {
        "proposal_contract_version": ML_PROPOSAL_QUEUE_BINDING_VERSION,
        "proposal_id": proposal_id,
        "campaign_task_ref": campaign_task_ref,
        "candidate_ref": candidate_ref,
        "rank": checked.rank,
        "selection_score": checked.selection_score,
        "uncertainty": checked.uncertainty,
        "selection_criterion_ref": checked.selection_criterion_ref,
        "selection_rationale": checked.selection_rationale,
        "required_next_actions": list(checked.required_next_actions),
    }
    if resource_hints:
        task_payload["resource_hints"] = dict(resource_hints)
    if checked.prediction_provenance is not None:
        task_payload["prediction_provenance"] = checked.model_dump(mode="json")[
            "prediction_provenance"
        ]
        task_payload["prediction_provenance_sha256"] = checked.prediction_provenance_sha256
    spec = QueueTaskSpec(
        task_id=task_id,
        campaign_id=campaign_id,
        graph_id=graph_id,
        node_id=f"ml-proposal.{proposal_id}",
        engine_family=engine_family,
        runner_profile_ref=runner_profile_ref,
        priority=priority,
        task_payload=task_payload,
        authorization_ref=authorization_ref,
        decision_package_ref=decision_package_ref,
        evidence_refs=evidence_refs,
        depends_on_task_ids=tuple(depends_on_task_ids),
        resource_hints=dict(resource_hints or {}),
    )
    # Isolate caller-owned nested data before lookup; the same source is later
    # passed to enqueue even if lookup callbacks mutate the caller's objects.
    spec = spec.model_copy(deep=True)
    # Capture identity before any external port can mutate its input or reply.
    expected_spec_sha256 = durable_state_payload_sha256(
        spec.model_dump(mode="json", exclude={"enqueued_at"})
    )
    existing = queue_consumer.get_task(task_id)
    if existing is not None:
        return _checked_ml_proposal_queue_record(existing, expected_spec_sha256)
    try:
        created = queue_consumer.enqueue_task(spec)
    except ValueError:
        existing = queue_consumer.get_task(task_id)
        if existing is None:
            raise
        return _checked_ml_proposal_queue_record(existing, expected_spec_sha256)
    # Keep response validation outside the enqueue exception handler: a bad
    # success reply must not be concealed by a later, matching lookup.
    return _checked_ml_proposal_queue_record(created, expected_spec_sha256)


def _checked_ml_proposal_queue_record(
    record: QueueTaskRecord, expected_spec_sha256: str
) -> QueueTaskRecord:
    if not isinstance(record, QueueTaskRecord):
        raise ValueError("ML proposal queue record invalid")
    checked = QueueTaskRecord.model_validate_json(record.model_dump_json(warnings=False))
    if (
        checked.contract_version != QUEUE_CONSUMER_CONTRACT_VERSION
        or durable_state_payload_sha256(
            checked.spec.model_dump(mode="json", exclude={"enqueued_at"})
        )
        != expected_spec_sha256
    ):
        raise ValueError("ML proposal task identity or payload drift")
    return checked


def _validate_ml_prediction_provenance(payload: Mapping[str, Any]) -> None:
    """Consume the versioned ML structural contract without importing an engine."""
    references = (
        "model_family",
        "model_output_contract_ref",
        "training_profile_ref",
        "dataset_ref",
        "feature_recipe_ref",
        "split_strategy_ref",
        "model_artifact_ref",
        "training_preview_ref",
        "training_evidence_ref",
        "benchmark_id",
        "candidate_pool_ref",
    )
    hashes = (
        "dataset_content_hash",
        "dataset_validation_sha256",
        "training_determinism_key",
        "benchmark_payload_sha256",
    )
    if payload.get("contract_version") != "chem_compute_ml.prediction_provenance.v1":
        raise ValueError("ML prediction provenance contract mismatch")
    for name in references:
        if not isinstance(payload.get(name), str) or not payload[name].strip():
            raise ValueError(f"ML prediction provenance requires {name}")
    for name in hashes:
        if (
            not isinstance(payload.get(name), str)
            or re.fullmatch(r"[0-9a-f]{64}", payload[name]) is None
        ):
            raise ValueError(f"ML prediction provenance requires valid {name}")
    evaluation_receipt_sha256 = payload.get("evaluation_receipt_sha256")
    if (
        evaluation_receipt_sha256 is not None
        and re.fullmatch(r"[0-9a-f]{64}", evaluation_receipt_sha256) is None
    ):
        raise ValueError("ML prediction provenance evaluation receipt digest invalid")
    binding = payload.get("candidate_prediction_binding")
    binding_required = payload.get("candidate_prediction_binding_required")
    if binding_required is not None and type(binding_required) is not bool:
        raise ValueError("ML prediction provenance candidate binding requirement invalid")
    if binding_required is True and binding is None:
        raise ValueError("ML prediction provenance candidate binding required")
    if binding_required is False and binding is not None:
        raise ValueError("ML prediction provenance candidate binding requirement mismatch")
    if binding is not None and (
        not isinstance(binding, Mapping)
        or not isinstance(evaluation_receipt_sha256, str)
        or evaluation_receipt_sha256 != binding.get("evaluation_receipt_sha256")
    ):
        raise ValueError("ML prediction provenance evaluation receipt binding mismatch")
    if binding_required is True:
        binding_hashes = (
            "feature_recipe_sha256",
            "model_artifact_sha256",
        )
        if any(
            not isinstance(payload.get(name), str)
            or re.fullmatch(r"[0-9a-f]{64}", payload[name]) is None
            for name in binding_hashes
        ):
            raise ValueError("ML prediction provenance model or feature digest missing")
        if not isinstance(binding, Mapping):
            raise ValueError("ML prediction provenance candidate binding required")
        binding_references = (
            "feature_recipe_ref",
            "model_artifact_ref",
        )
        if any(
            not isinstance(binding.get(name), str) or not binding[name].strip()
            for name in binding_references
        ):
            raise ValueError("ML candidate prediction binding references missing")
        if any(
            not isinstance(binding.get(name), str)
            or re.fullmatch(r"[0-9a-f]{64}", binding[name]) is None
            for name in binding_hashes
        ):
            raise ValueError("ML candidate prediction binding digest invalid")
        if any(
            payload.get(name) != binding.get(name)
            for name in (*binding_references, *binding_hashes)
        ):
            raise ValueError("ML prediction provenance model or feature binding mismatch")
    for name in ("source_refs", "group_columns"):
        values = payload.get(name)
        if not isinstance(values, (list, tuple)) or any(
            not isinstance(v, str) or not v.strip() for v in values
        ):
            raise ValueError(f"ML prediction provenance requires valid {name}")
        if name == "source_refs" and not values:
            raise ValueError("ML prediction provenance requires non-empty source_refs")


def _validate_ml_candidate_prediction_summary(
    task_payload: Mapping[str, Any], binding: object
) -> dict[str, Any]:
    """Compare a proposal's declared summary at both queue and feedback boundaries.

    This consumes the existing structural contract. It neither imports an engine
    nor authenticates prediction files, inference or the supplied digest values.
    """
    if not isinstance(binding, dict) or binding.get("contract_version") != (
        "chem_compute_ml.candidate_prediction_binding.v1"
    ):
        raise ValueError("candidate prediction binding contract mismatch")
    record = binding.get("candidate")
    if not isinstance(record, dict) or record.get("candidate_ref") != task_payload.get(
        "candidate_ref"
    ):
        raise ValueError("candidate prediction identity mismatch")
    for task_field, record_field in (("selection_score", "score"), ("uncertainty", "uncertainty")):
        values = (task_payload.get(task_field), record.get(record_field))
        if (
            any(
                isinstance(v, bool)
                or not isinstance(v, (int, float))
                or abs(v) > sys.float_info.max
                or not math.isfinite(v)
                for v in values
            )
            or values[0] != values[1]
        ):
            raise ValueError("candidate prediction score/uncertainty mismatch")
    if record["uncertainty"] < 0:
        raise ValueError("candidate prediction uncertainty must be nonnegative")
    for digest in (binding.get("receipt_sha256"), record.get("candidate_row_sha256")):
        if not isinstance(digest, str) or re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("candidate prediction receipt/row digest invalid")
    return record


class CampaignQueueOrchestrator:
    """Orchestrates campaign execution through queue and runner dispatcher.

    This class binds the campaign DAG scheduler to the durable queue consumer
    and runner dispatcher, enabling:
    - Dependency-bound task enqueuing
    - Runner dispatch for ready tasks
    - Result collection and schedule updates
    - Repair branch orchestration integration

    Polling and dispatch are sequential operations for a single consumer. The
    dispatcher owns artifact verification; this layer checks nonempty refs and
    declared output coverage, not scientific qualification or execution approval.
    """

    def __init__(
        self,
        *,
        queue_consumer: QueueConsumerPort,
        runner_dispatcher: RunnerDispatcherPort,
        observation_sink: Callable[[Mapping[str, Any]], Mapping[str, Any] | None] | None = None,
    ) -> None:
        """Initialize orchestrator with queue and dispatcher.

        Args:
            queue_consumer: Queue consumer for task management
            runner_dispatcher: Dispatcher for routing tasks to runners
        """
        self._queue = queue_consumer
        self._dispatcher = runner_dispatcher
        self._observation_sink = observation_sink
        self.last_observation_error: str | None = None

    def submit_campaign(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        nodes: tuple[CampaignDagNodeSpec, ...],
        authorization_ref: DomainRef,
        decision_package_ref: DomainRef,
        priority: QueueTaskPriority = QueueTaskPriority.NORMAL,
    ) -> CampaignQueueBinding:
        """Submit a campaign for execution through the queue.

        Enqueue every node; the queue holds dependent nodes until completion.

        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            nodes: Campaign DAG node specifications
            authorization_ref: Authorization for execution
            decision_package_ref: Research decision package
            priority: Task priority for queue ordering

        Returns:
            Binding record for this campaign

        Raises:
            ValueError: If submission fails
        """
        # Get initial schedule
        schedule = schedule_multi_engine_campaign_dag(nodes, graph_id=graph_id)

        # Dependencies must exist before their parents complete so the queue can
        # release them only after successful artifact collection.
        for node in schedule.nodes:
            self._enqueue_node(
                campaign_id=campaign_id,
                graph_id=graph_id,
                node=node,
                authorization_ref=authorization_ref,
                decision_package_ref=decision_package_ref,
                priority=priority,
                runner_profile_ref="default.runner",  # Use default runner profile
            )

        self._emit_observation(campaign_id=campaign_id, graph_id=graph_id, nodes=nodes)

        return CampaignQueueBinding(
            campaign_id=campaign_id,
            graph_id=graph_id,
            authorization_ref=authorization_ref,
            decision_package_ref=decision_package_ref,
        )

    def dispatch_ready_tasks(
        self,
        *,
        campaign_id: str | None = None,
        engine_family: str | None = None,
        limit: int = 10,
        task_id: str | None = None,
    ) -> tuple[RunnerDispatchReceipt | RunnerDispatchFailure, ...]:
        """Dispatch ready tasks from queue to runners.

        Args:
            campaign_id: Optional filter by campaign
            engine_family: Optional filter by engine family
            limit: Maximum tasks to dispatch
            task_id: Optional exact task identity, intersected with both filters

        Returns:
            Tuple of dispatch receipts or failures
        """
        if task_id is not None and (not isinstance(task_id, str) or not task_id.strip()):
            raise ValueError("dispatch_task_id_must_be_a_nonempty_string")
        # The existing queue port cannot filter by campaign/task. Read the current
        # ready set before applying the campaign filter, or unrelated tasks at
        # the head of the queue can indefinitely starve the requested campaign.
        fetch_limit = limit
        if campaign_id is not None or task_id is not None:
            fetch_limit = max(limit, self._queue.get_metrics().ready_count)
        ready_tasks = self._queue.get_ready_tasks(
            engine_family=engine_family,
            limit=fetch_limit,
        )

        # Apply all explicit scopes before the dispatch limit. An exact request
        # must never fall back to a higher-priority or older unrelated task.
        if campaign_id is not None:
            ready_tasks = tuple(t for t in ready_tasks if t.spec.campaign_id == campaign_id)
        if task_id is not None:
            ready_tasks = tuple(t for t in ready_tasks if t.spec.task_id == task_id)
        ready_tasks = ready_tasks[:limit]

        # Claimed READY tasks are intentionally hidden from the ordinary ready
        # set. Surface a bounded, actionable conflict for this campaign so a
        # second process can explain why it skipped runner submission.
        if task_id is None:
            claimed_tasks = self._queue.get_dispatch_claims(limit=fetch_limit)
        else:
            # Do not truncate a lookup of this exact existing claim behind
            # unrelated claims. It remains read-only; recovery is a separate step.
            selected = self._queue.get_task(task_id)
            claimed_tasks = (
                (selected,)
                if selected is not None
                and selected.state == QueueTaskState.READY
                and selected.dispatch_claim_id is not None
                and (engine_family is None or selected.spec.engine_family == engine_family)
                and all(t.spec.task_id != task_id for t in ready_tasks)
                else ()
            )
        if campaign_id is not None:
            claimed_tasks = tuple(t for t in claimed_tasks if t.spec.campaign_id == campaign_id)
        if claimed_tasks:
            ready_tasks = tuple(ready_tasks) + tuple(
                claimed_tasks[: max(0, limit - len(ready_tasks))]
            )

        results: list[RunnerDispatchReceipt | RunnerDispatchFailure] = []

        for task in ready_tasks:
            if task.dispatch_claim_id is not None:
                results.append(
                    RunnerDispatchFailure(
                        task_id=task.spec.task_id,
                        engine_family=task.spec.engine_family,
                        runner_profile_ref=task.spec.runner_profile_ref,
                        failure_kind="dispatch_conflict",
                        failure_message=(
                            "Task is already claimed by another dispatcher; "
                            "runner submission was skipped"
                        ),
                        retryable=True,
                    )
                )
                continue
            claim_id = f"{task.spec.task_id}:{uuid4().hex}"
            try:
                self._queue.claim_ready_task(
                    task_id=task.spec.task_id,
                    claim_id=claim_id,
                )
            except ValueError as exc:
                if str(exc) != "dispatch_claim_conflict":
                    raise
                results.append(
                    RunnerDispatchFailure(
                        task_id=task.spec.task_id,
                        engine_family=task.spec.engine_family,
                        runner_profile_ref=task.spec.runner_profile_ref,
                        failure_kind="dispatch_conflict",
                        failure_message=(
                            "Task is already claimed by another dispatcher; "
                            "runner submission was skipped"
                        ),
                        retryable=True,
                    )
                )
                continue

            # Create dispatch request
            request = _claimed_dispatch_request(task, claim_id)

            # Dispatch to runner
            result = self._dispatcher.dispatch_task(request)
            try:
                result = _checked_dispatch_response(result, task)
            except _RunnerResponseBindingError as exc:
                # A wrong or malformed response cannot prove whether our task
                # was submitted. Keep the durable claim to prevent a second
                # submission, and never bind the returned run to this task.
                results.append(
                    RunnerDispatchFailure(
                        task_id=task.spec.task_id,
                        engine_family=task.spec.engine_family,
                        runner_profile_ref=task.spec.runner_profile_ref,
                        failure_kind=str(exc),
                        failure_message=(
                            "Dispatcher response could not be bound to this task; "
                            "submission outcome is unknown. Dispatch claim retained; "
                            "reconcile before retrying."
                        ),
                        retryable=False,
                    )
                )
                continue
            results.append(result)

            # Update queue based on dispatch result
            if isinstance(result, RunnerDispatchReceipt):
                self._queue.mark_dispatched(
                    task_id=task.spec.task_id,
                    run_id=result.run_id,
                    runner_profile_ref=result.runner_profile_ref,
                    claim_id=claim_id,
                )
            elif isinstance(result, RunnerDispatchFailure):
                if result.failure_kind == "submission_uncertain":
                    # No receipt can safely bind a run, and a failed transaction
                    # cannot undo external submission. Keep the original claim.
                    continue
                self._queue.release_dispatch_claim(
                    task_id=task.spec.task_id,
                    claim_id=claim_id,
                )
                self._queue.mark_failed(
                    task_id=task.spec.task_id,
                    failure_message=result.failure_message,
                    retryable=result.retryable,
                )

        return tuple(results)

    def poll_and_update(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        nodes: tuple[CampaignDagNodeSpec, ...],
    ) -> CampaignDagSchedule:
        """Poll runner status and update campaign schedule.

        This checks all dispatched/running tasks for the campaign,
        collects completed outputs before releasing dependent queued nodes,
        and reconstructs the schedule from queue records.

        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            nodes: Campaign DAG node specifications

        Returns:
            Updated campaign schedule
        """
        results: list[CampaignDagNodeResult] = []
        for node in nodes:
            task = self._queue.get_task(f"{campaign_id}.{node.node_id}")
            if task is None or task.spec.graph_id != graph_id:
                raise ValueError(f"Campaign task missing or graph mismatch: {node.node_id}")
            if task.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING}:
                task = self._poll_task(task, node)
            if task.state == QueueTaskState.COMPLETED:
                results.append(
                    CampaignDagNodeResult(
                        node_id=node.node_id,
                        state=CampaignDagNodeState.COMPLETED,
                        evidence_refs=task.produced_evidence_refs,
                        task_id=task.spec.task_id,
                        run_id=task.run_id,
                        attempt_id=task.attempt_id,
                        completion_receipt=task.completion_receipt,
                    )
                )
            elif task.state in {
                QueueTaskState.FAILED,
                QueueTaskState.CANCELLED,
                QueueTaskState.BLOCKED,
            }:
                results.append(
                    CampaignDagNodeResult(
                        node_id=node.node_id,
                        state=CampaignDagNodeState.FAILED,
                        failure_class=task.state.value,
                        failure_message=task.failure_message,
                    )
                )
            elif task.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING}:
                results.append(
                    CampaignDagNodeResult(
                        node_id=node.node_id,
                        state=CampaignDagNodeState.RUNNING,
                    )
                )
        schedule = schedule_multi_engine_campaign_dag(
            nodes, graph_id=graph_id, results=tuple(results)
        )
        self._emit_observation(campaign_id=campaign_id, graph_id=graph_id, nodes=nodes)
        return schedule

    def _poll_task(
        self,
        task: QueueTaskRecord,
        node: CampaignDagNodeSpec,
    ) -> QueueTaskRecord:
        if task.run_id is None:
            raise ValueError(f"Dispatched task has no run_id: {task.spec.task_id}")
        expected_run_id = task.run_id
        expected_attempt_id = task.attempt_id or expected_run_id
        status = _checked_runner_status(
            self._dispatcher.get_runner_status(run_id=expected_run_id), run_id=expected_run_id
        )
        if status.state == RunnerQueueState.COMPLETED:
            # Never send COMPLETED through update_runner_state: that releases
            # dependents before their parent's evidence has been collected.
            evidence_refs = self._dispatcher.collect_artifacts(run_id=expected_run_id)
            if not _evidence_covers_node(evidence_refs, node):
                try:
                    return self._queue.mark_failed(
                        task_id=task.spec.task_id,
                        failure_message="Collected evidence is empty or missing expected output refs",
                        retryable=False,
                        expected_run_id=expected_run_id,
                        expected_attempt_id=expected_attempt_id,
                    )
                except ValueError as exc:
                    if str(exc) != "queue_attempt_identity_mismatch":
                        raise
                    return self._queue.get_task(task.spec.task_id) or task
            try:
                return self._queue.mark_completed(
                    task_id=task.spec.task_id,
                    evidence_refs=evidence_refs,
                    expected_run_id=expected_run_id,
                    expected_attempt_id=expected_attempt_id,
                )
            except ValueError as exc:
                if str(exc) != "queue_attempt_identity_mismatch":
                    raise
                return self._queue.get_task(task.spec.task_id) or task
        try:
            return self._queue.update_runner_state(
                task_id=task.spec.task_id,
                runner_state=status.state,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )
        except ValueError as exc:
            if str(exc) != "queue_attempt_identity_mismatch":
                raise
            return self._queue.get_task(task.spec.task_id) or task

    def get_campaign_status(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        nodes: tuple[CampaignDagNodeSpec, ...],
    ) -> CampaignExecutionStatus:
        """Get current execution status for a campaign.

        Blocked dependents count as pending; submitted tasks count as running.

        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            nodes: Campaign DAG node specifications

        Returns:
            Campaign execution status
        """
        # Get current schedule
        schedule = self.poll_and_update(
            campaign_id=campaign_id,
            graph_id=graph_id,
            nodes=nodes,
        )

        states = [node.state for node in schedule.nodes]

        return CampaignExecutionStatus(
            campaign_id=campaign_id,
            graph_id=graph_id,
            schedule_status=schedule.status,
            pending_tasks=sum(
                state
                in {
                    CampaignDagNodeState.PENDING,
                    CampaignDagNodeState.RUNNABLE,
                    CampaignDagNodeState.BLOCKED,
                }
                for state in states
            ),
            running_tasks=states.count(CampaignDagNodeState.RUNNING),
            completed_tasks=states.count(CampaignDagNodeState.COMPLETED),
            failed_tasks=states.count(CampaignDagNodeState.FAILED),
            total_tasks=len(schedule.nodes),
        )

    def reconcile_active_tasks(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        nodes: tuple[CampaignDagNodeSpec, ...],
        limit: int = 1000,
    ) -> tuple[CampaignTaskReconciliation, ...]:
        """Reconcile recovered active tasks against current runner facts.

        This is an explicit, bounded continuation step for a new process. It
        never retries by age and never turns an unknown runner into a failure.
        Terminal success is accepted only through the existing evidence-coverage
        guard in ``_poll_task``.
        """
        if not campaign_id.strip() or not graph_id.strip():
            raise ValueError("reconciliation_scope_required")
        if type(limit) is not int or not 1 <= limit <= 10_000:
            raise ValueError("reconciliation_limit_invalid")
        node_by_id = {node.node_id: node for node in nodes}
        reports: list[CampaignTaskReconciliation] = []
        recovered: list[QueueTaskRecord] = []
        claimed_ids: set[str] = set()
        before_states: dict[str, QueueTaskState] = {}
        for task in self._queue.get_dispatch_claims(limit=limit):
            if task.spec.campaign_id != campaign_id or task.spec.graph_id != graph_id:
                continue
            node = node_by_id.get(task.spec.node_id)
            claimed_ids.add(task.spec.task_id)
            blocker = (
                "campaign_node_binding_missing" if node is None else "dispatch_claim_unresolved"
            )
            if node is not None:
                try:
                    if node.engine_family != task.spec.engine_family:
                        raise ValueError("campaign node engine mismatch")
                    adopted = self._recover_dispatch_claim(task)
                except (ValueError, OSError):
                    adopted = None
                    blocker = "dispatch_claim_recovery_unavailable"
                if adopted is not None:
                    before_states[task.spec.task_id] = task.state
                    recovered.append(adopted)
                    continue
            reports.append(
                CampaignTaskReconciliation(
                    task_id=task.spec.task_id,
                    campaign_id=task.spec.campaign_id,
                    graph_id=task.spec.graph_id,
                    before_state=task.state,
                    after_state=task.state,
                    runner_state=task.runner_state,
                    disposition="needs_attention",
                    blockers=(blocker,),
                )
            )
        active = tuple(
            task
            for task in self._queue.get_active_tasks(limit=limit)
            if task.spec.task_id not in claimed_ids
        )
        for task in (*recovered, *active):
            if task.spec.campaign_id != campaign_id:
                continue
            if task.spec.graph_id != graph_id:
                continue
            node = node_by_id.get(task.spec.node_id)
            before = before_states.get(task.spec.task_id, task.state)
            if node is None:
                reports.append(
                    CampaignTaskReconciliation(
                        task_id=task.spec.task_id,
                        campaign_id=task.spec.campaign_id,
                        graph_id=task.spec.graph_id,
                        before_state=before,
                        after_state=before,
                        runner_state=task.runner_state,
                        disposition="needs_attention",
                        blockers=("campaign_node_binding_missing",),
                    )
                )
                continue
            if task.run_id is None:
                reports.append(
                    CampaignTaskReconciliation(
                        task_id=task.spec.task_id,
                        campaign_id=task.spec.campaign_id,
                        graph_id=task.spec.graph_id,
                        before_state=before,
                        after_state=before,
                        runner_state=task.runner_state,
                        disposition="needs_attention",
                        blockers=("runner_run_id_missing",),
                    )
                )
                continue
            try:
                if task.state == QueueTaskState.COMPLETED and not _evidence_covers_node(
                    task.produced_evidence_refs, node
                ):
                    raise _RunnerResponseBindingError("evidence_collection_incomplete")
                updated = task if task.is_terminal else self._poll_task(task, node)
            except _RunnerResponseBindingError as exc:
                reports.append(
                    CampaignTaskReconciliation(
                        task_id=task.spec.task_id,
                        campaign_id=task.spec.campaign_id,
                        graph_id=task.spec.graph_id,
                        before_state=before,
                        after_state=task.state,
                        runner_state=task.runner_state,
                        disposition="needs_attention",
                        blockers=(str(exc),),
                    )
                )
                continue
            except (ValueError, OSError):
                reports.append(
                    CampaignTaskReconciliation(
                        task_id=task.spec.task_id,
                        campaign_id=task.spec.campaign_id,
                        graph_id=task.spec.graph_id,
                        before_state=before,
                        after_state=task.state,
                        runner_state=task.runner_state,
                        disposition="needs_attention",
                        blockers=("runner_status_unavailable",),
                    )
                )
                continue
            disposition = (
                "reconciled_completed"
                if updated.state == QueueTaskState.COMPLETED
                else "reconciled_failed"
                if updated.state == QueueTaskState.FAILED
                else "reconciled_cancelled"
                if updated.state == QueueTaskState.CANCELLED
                else "observed_active"
            )
            blockers = (
                ("evidence_collection_incomplete",)
                if updated.state == QueueTaskState.FAILED
                and updated.failure_message
                == "Collected evidence is empty or missing expected output refs"
                else ()
            )
            reports.append(
                CampaignTaskReconciliation(
                    task_id=updated.spec.task_id,
                    campaign_id=updated.spec.campaign_id,
                    graph_id=updated.spec.graph_id,
                    before_state=before,
                    after_state=updated.state,
                    runner_state=updated.runner_state,
                    disposition=disposition,
                    evidence_refs=updated.produced_evidence_refs,
                    blockers=blockers,
                )
            )
        self._emit_observation(campaign_id=campaign_id, graph_id=graph_id, nodes=nodes)
        return tuple(reports)

    def _recover_dispatch_claim(self, task: QueueTaskRecord) -> QueueTaskRecord | None:
        """Reconnect only a saved accepted result; never calls dispatch or submit."""
        if not isinstance(self._dispatcher, RunnerDispatchRecoveryPort) or not isinstance(
            self._queue, QueueDispatchRecoveryPort
        ):
            return None
        task = QueueTaskRecord.model_validate_json(task.model_dump_json(warnings=False))
        if not task.dispatch_claim_id:
            raise ValueError("dispatch claim missing")
        request = _claimed_dispatch_request(task, task.dispatch_claim_id)
        # Each lookup receives its own nested data; callbacks cannot replace
        # our original claim or alter the source passed to the next lookup.
        raw = self._dispatcher.recover_dispatch(request.model_copy(deep=True))
        if raw is None and isinstance(self._dispatcher, RunnerDispatchReconciliationPort):
            raw = self._dispatcher.reconcile_dispatch(request.model_copy(deep=True))
        if raw is None:
            return None
        result = _checked_dispatch_response(raw, task)
        if not isinstance(result, RunnerDispatchReceipt):
            return None
        if (
            result.dispatch_claim_id != task.dispatch_claim_id
            or result.queue_task_spec_sha256 != request.queue_task_spec_sha256
        ):
            raise ValueError("recovered dispatch claim or queue spec mismatch")
        # Both the lookup and ticket resolution can involve I/O. The queue
        # implementation compares this entire original snapshot under its own
        # lock/transaction and rechecks queue.dispatch before the write.
        try:
            self._queue.bind_recovered_dispatch(
                expected=task.model_copy(deep=True), run_id=result.run_id
            )
        except (ValueError, OSError):
            # A competing reconciler or lost write acknowledgment may already
            # have established exactly this binding. Independently read it back.
            current = self._queue.get_task(task.spec.task_id)
            if current is None or current.dispatch_claim_id is not None:
                raise ValueError("dispatch claim could not be bound") from None
        current = self._queue.get_task(task.spec.task_id)
        if current is None:
            raise ValueError("recovered queue record missing")
        current = QueueTaskRecord.model_validate_json(current.model_dump_json(warnings=False))
        if (
            durable_state_payload_sha256(current.spec.model_dump(mode="json"))
            != durable_state_payload_sha256(task.spec.model_dump(mode="json"))
            or current.run_id != result.run_id
            or current.dispatch_claim_id is not None
            or current.dispatch_claimed_at is not None
            or current.dispatch_claim_contract_version is not None
            or current.state
            not in {
                QueueTaskState.DISPATCHED,
                QueueTaskState.RUNNING,
                QueueTaskState.COMPLETED,
                QueueTaskState.FAILED,
                QueueTaskState.CANCELLED,
            }
        ):
            raise ValueError("recovered queue binding mismatch")
        return current

    def _emit_observation(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        nodes: tuple[CampaignDagNodeSpec, ...],
    ) -> None:
        """Send a bounded queue snapshot to an optional derived-state sink."""

        if self._observation_sink is None:
            return
        tasks: list[dict[str, Any]] = []
        for node in nodes:
            task = self._queue.get_task(f"{campaign_id}.{node.node_id}")
            if task is None or task.spec.graph_id != graph_id:
                continue
            state = task.state.value
            blockers = (
                ["queue_task_failed"]
                if state == QueueTaskState.FAILED.value
                else ["queue_task_cancelled"]
                if state == QueueTaskState.CANCELLED.value
                else ["queue_task_blocked"]
                if state == QueueTaskState.BLOCKED.value
                else []
            )
            if (
                task.failure_message
                == "Collected evidence is empty or missing expected output refs"
            ):
                blockers = ["evidence_collection_incomplete"]
            tasks.append(
                {
                    "task_id": task.spec.task_id,
                    "node_id": task.spec.node_id,
                    "campaign_id": task.spec.campaign_id,
                    "graph_id": task.spec.graph_id,
                    "engine_family": task.spec.engine_family,
                    "state": state,
                    "runner_state": task.runner_state.value if task.runner_state else None,
                    "run_id": task.run_id,
                    "failure_message": (
                        task.failure_message
                        if task.failure_message
                        == "Collected evidence is empty or missing expected output refs"
                        else None
                    ),
                    "produced_evidence_refs": [
                        self._observation_evidence_ref(ref) for ref in task.produced_evidence_refs
                    ],
                    "state_updated_at": task.state_updated_at.isoformat(),
                    "blockers": blockers,
                    "next_actions": self._observation_next_actions(state),
                    "qualification_ceiling": "engineering_validation",
                }
            )
        payload = {
            "schema_version": CAMPAIGN_QUEUE_OBSERVATION_VERSION,
            "campaign_id": campaign_id,
            "graph_id": graph_id,
            "observed_at": datetime.now(UTC).isoformat(),
            "tasks": tasks,
        }
        try:
            self._observation_sink(payload)
            self.last_observation_error = None
        except Exception as exc:  # pragma: no cover - defensive boundary
            self.last_observation_error = str(exc)[:160] or type(exc).__name__

    @staticmethod
    def _observation_next_actions(state: str) -> list[str]:
        if state in {"failed", "cancelled", "blocked"}:
            return ["检查固定失败、取消或阻塞原因并决定是否建立受控恢复分支"]
        if state in {"pending", "ready"}:
            return ["等待依赖或调度"]
        if state in {"dispatched", "running"}:
            return ["继续观察 runner 状态"]
        if state == "completed":
            return ["核对 evidence refs 和后续科学解析"]
        return ["检查任务状态来源"]

    @staticmethod
    def _observation_evidence_ref(value: str) -> str:
        if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,159}", value):
            return value
        return "evidence.sha256." + hashlib.sha256(value.encode("utf-8")).hexdigest()

    def _enqueue_node(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        node: CampaignDagScheduledNode,
        authorization_ref: DomainRef,
        decision_package_ref: DomainRef,
        priority: QueueTaskPriority = QueueTaskPriority.NORMAL,
        runner_profile_ref: str = "default.runner",
        task_payload: dict[str, Any] | None = None,
    ) -> QueueTaskRecord:
        """Enqueue a scheduled node as a queue task.

        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            node: Scheduled node to enqueue
            authorization_ref: Authorization for execution
            decision_package_ref: Research decision package
            priority: Task priority for queue ordering
            runner_profile_ref: Runner profile to use (defaults to "default.runner")
            task_payload: Task-specific payload (defaults to resource_hints)

        Returns:
            Queue task record

        Raises:
            ValueError: If enqueue fails
        """
        # Use resource_hints as task payload if not provided
        if task_payload is None:
            task_payload = node.resource_hints

        # Build task spec from node
        task_spec = QueueTaskSpec(
            task_id=f"{campaign_id}.{node.node_id}",
            campaign_id=campaign_id,
            graph_id=graph_id,
            node_id=node.node_id,
            engine_family=node.engine_family,
            runner_profile_ref=runner_profile_ref,
            priority=priority,
            task_payload=task_payload,
            authorization_ref=authorization_ref,
            decision_package_ref=decision_package_ref,
            evidence_refs=node.produced_evidence_refs,
            depends_on_task_ids=tuple(f"{campaign_id}.{dep}" for dep in node.depends_on),
            resource_hints=node.resource_hints,
        )

        return self._queue.enqueue_task(task_spec)


def bind_repair_branch_to_queue(
    *,
    campaign_id: str,
    graph_id: str,
    repair_node: CampaignDagNodeSpec,
    queue_consumer: QueueConsumerPort,
    authorization_ref: DomainRef,
    decision_package_ref: DomainRef,
    priority: QueueTaskPriority = QueueTaskPriority.HIGH,
) -> QueueTaskRecord:
    """Bind a repair branch node to the queue for re-entry.

    This function integrates repair branch orchestration with the queue,
    allowing failed or blocked campaigns to resume through repair tasks.

    Args:
        campaign_id: Campaign identifier
        graph_id: Task graph identifier
        repair_node: Repair node specification
        queue_consumer: Queue consumer
        authorization_ref: Authorization for repair
        decision_package_ref: Decision package with repair context
        priority: Task priority (defaults to HIGH for repairs)

    Returns:
        Queue task record for repair node

    Raises:
        ValueError: If repair binding fails
    """
    task_spec = QueueTaskSpec(
        task_id=f"{campaign_id}.repair.{repair_node.node_id}",
        campaign_id=campaign_id,
        graph_id=graph_id,
        node_id=repair_node.node_id,
        engine_family=repair_node.engine_family,
        runner_profile_ref="default.runner",  # Use default runner profile for repairs
        priority=priority,
        task_payload=repair_node.resource_hints,  # Use resource_hints as task_payload
        authorization_ref=authorization_ref,
        decision_package_ref=decision_package_ref,
        evidence_refs=repair_node.evidence_output_refs,  # Use evidence_output_refs
        depends_on_task_ids=(),  # Repairs typically have no dependencies
        resource_hints=repair_node.resource_hints,
    )

    return queue_consumer.enqueue_task(task_spec)
