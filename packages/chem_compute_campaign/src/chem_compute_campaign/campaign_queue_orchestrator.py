"""Campaign queue orchestrator - binds scheduler and repair branches to durable queue.

This module provides the integration layer between the campaign DAG scheduler,
repair branch orchestration, and the durable queue consumer + runner dispatcher.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable, Mapping
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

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
    DomainRef,
    QueueConsumerPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    QueueTaskState,
    RunnerDispatcherPort,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    RunnerQueueState,
)

CAMPAIGN_QUEUE_ORCHESTRATOR_VERSION = "chem_compute_campaign.queue_orchestrator.v1"
CAMPAIGN_QUEUE_OBSERVATION_VERSION = "chem_compute.campaign_queue_observation.v1"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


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
    ) -> tuple[RunnerDispatchReceipt | RunnerDispatchFailure, ...]:
        """Dispatch ready tasks from queue to runners.

        Args:
            campaign_id: Optional filter by campaign
            engine_family: Optional filter by engine family
            limit: Maximum tasks to dispatch

        Returns:
            Tuple of dispatch receipts or failures
        """
        # The existing queue port cannot filter by campaign. Read the current
        # ready set before applying the campaign filter, or unrelated tasks at
        # the head of the queue can indefinitely starve the requested campaign.
        fetch_limit = limit
        if campaign_id is not None:
            fetch_limit = max(limit, self._queue.get_metrics().ready_count)
        ready_tasks = self._queue.get_ready_tasks(
            engine_family=engine_family,
            limit=fetch_limit,
        )

        # Filter by campaign if specified
        if campaign_id is not None:
            ready_tasks = tuple(t for t in ready_tasks if t.spec.campaign_id == campaign_id)[:limit]

        # Claimed READY tasks are intentionally hidden from the ordinary ready
        # set. Surface a bounded, actionable conflict for this campaign so a
        # second process can explain why it skipped runner submission.
        claimed_tasks = self._queue.get_dispatch_claims(limit=fetch_limit)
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
            request = RunnerDispatchRequest(
                task_id=task.spec.task_id,
                campaign_id=task.spec.campaign_id,
                engine_family=task.spec.engine_family,
                runner_profile_ref=task.spec.runner_profile_ref,
                task_payload=task.spec.task_payload,
                authorization_ref=task.spec.authorization_ref,
                decision_package_ref=task.spec.decision_package_ref,
                evidence_refs=task.spec.evidence_refs,
                resource_hints=task.spec.resource_hints,
            )

            # Dispatch to runner
            result = self._dispatcher.dispatch_task(request)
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
        status = self._dispatcher.get_runner_status(run_id=task.run_id)
        if status.state == RunnerQueueState.COMPLETED:
            # Never send COMPLETED through update_runner_state: that releases
            # dependents before their parent's evidence has been collected.
            evidence_refs = self._dispatcher.collect_artifacts(run_id=task.run_id)
            if (
                not evidence_refs
                or any(not ref.strip() for ref in evidence_refs)
                or not set(node.evidence_output_refs).issubset(evidence_refs)
            ):
                return self._queue.mark_failed(
                    task_id=task.spec.task_id,
                    failure_message="Collected evidence is empty or missing expected output refs",
                    retryable=False,
                )
            # A fast run can complete between polls. Satisfy the existing queue
            # transition contract only after collection has succeeded.
            if task.state == QueueTaskState.DISPATCHED:
                self._queue.update_runner_state(
                    task_id=task.spec.task_id,
                    runner_state=RunnerQueueState.RUNNING,
                )
            return self._queue.mark_completed(
                task_id=task.spec.task_id,
                evidence_refs=evidence_refs,
            )
        return self._queue.update_runner_state(
            task_id=task.spec.task_id,
            runner_state=status.state,
        )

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
        for task in self._queue.get_dispatch_claims(limit=limit):
            if task.spec.campaign_id != campaign_id or task.spec.graph_id != graph_id:
                continue
            node = node_by_id.get(task.spec.node_id)
            blocker = (
                "campaign_node_binding_missing" if node is None else "dispatch_claim_unresolved"
            )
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
        for task in self._queue.get_active_tasks(limit=limit):
            if task.spec.campaign_id != campaign_id:
                continue
            if task.spec.graph_id != graph_id:
                continue
            node = node_by_id.get(task.spec.node_id)
            before = task.state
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
                updated = self._poll_task(task, node)
            except (ValueError, OSError):
                reports.append(
                    CampaignTaskReconciliation(
                        task_id=task.spec.task_id,
                        campaign_id=task.spec.campaign_id,
                        graph_id=task.spec.graph_id,
                        before_state=before,
                        after_state=before,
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
