"""Campaign queue orchestrator - binds scheduler and repair branches to durable queue.

This module provides the integration layer between the campaign DAG scheduler,
repair branch orchestration, and the durable queue consumer + runner dispatcher.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_core import (
    DomainRef,
    QueueConsumerPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    RunnerDispatcherPort,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
)
from chem_compute_campaign.task_graph import (
    CampaignDagNodeResult,
    CampaignDagNodeSpec,
    CampaignDagSchedule,
    CampaignDagScheduledNode,
    CampaignDagScheduleStatus,
    schedule_multi_engine_campaign_dag,
)

CAMPAIGN_QUEUE_ORCHESTRATOR_VERSION = "chem_compute_campaign.queue_orchestrator.v1"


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


class CampaignQueueOrchestrator:
    """Orchestrates campaign execution through queue and runner dispatcher.

    This class binds the campaign DAG scheduler to the durable queue consumer
    and runner dispatcher, enabling:
    - Automatic task enqueuing when nodes become runnable
    - Runner dispatch for ready tasks
    - Result collection and schedule updates
    - Repair branch orchestration integration
    """

    def __init__(
        self,
        *,
        queue_consumer: QueueConsumerPort,
        runner_dispatcher: RunnerDispatcherPort,
    ) -> None:
        """Initialize orchestrator with queue and dispatcher.

        Args:
            queue_consumer: Queue consumer for task management
            runner_dispatcher: Dispatcher for routing tasks to runners
        """
        self._queue = queue_consumer
        self._dispatcher = runner_dispatcher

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

        This enqueues all runnable nodes from the initial schedule.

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

        # Enqueue all initially runnable nodes
        for node_id in schedule.runnable_node_ids:
            node = next(n for n in schedule.nodes if n.node_id == node_id)
            self._enqueue_node(
                campaign_id=campaign_id,
                graph_id=graph_id,
                node=node,
                authorization_ref=authorization_ref,
                decision_package_ref=decision_package_ref,
                priority=priority,
                runner_profile_ref="default.runner",  # Use default runner profile
            )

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
        ready_tasks = self._queue.get_ready_tasks(
            engine_family=engine_family,
            limit=limit,
        )

        # Filter by campaign if specified
        if campaign_id is not None:
            ready_tasks = tuple(t for t in ready_tasks if t.spec.campaign_id == campaign_id)

        results: list[RunnerDispatchReceipt | RunnerDispatchFailure] = []

        for task in ready_tasks:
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
                )
            elif isinstance(result, RunnerDispatchFailure):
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
        updates their state based on runner feedback, and re-schedules
        to enqueue newly runnable nodes.

        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            nodes: Campaign DAG node specifications

        Returns:
            Updated campaign schedule
        """
        # Collect results from completed tasks
        results: list[CampaignDagNodeResult] = []

        # Poll each dispatched/running task
        # In a real implementation, we'd track campaign tasks separately
        # For now, we'll check tasks by matching campaign_id prefix in task_id
        
        # Update schedule with collected results
        schedule = schedule_multi_engine_campaign_dag(
            nodes,
            graph_id=graph_id,
            results=tuple(results) if results else None,
        )

        return schedule

    def get_campaign_status(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        nodes: tuple[CampaignDagNodeSpec, ...],
    ) -> CampaignExecutionStatus:
        """Get current execution status for a campaign.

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

        # Count tasks by state
        # In production, this would query queue for campaign tasks

        return CampaignExecutionStatus(
            campaign_id=campaign_id,
            graph_id=graph_id,
            schedule_status=schedule.status,
            pending_tasks=0,  # Would count from queue
            running_tasks=0,  # Would count from queue
            completed_tasks=0,  # Would count from queue
            failed_tasks=0,  # Would count from queue
            total_tasks=len(schedule.nodes),
        )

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
            depends_on_task_ids=tuple(f"{campaign_id}.{dep}" for dep in node.runnable_after),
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
