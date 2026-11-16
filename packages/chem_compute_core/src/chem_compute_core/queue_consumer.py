"""Durable queue consumer contract for campaign task execution.

This module defines the protocol for consuming tasks from a durable queue,
routing them to appropriate runners, and tracking their execution lifecycle.
"""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.recovery_receipts import CompletionOutputReceipt

QUEUE_CONSUMER_CONTRACT_VERSION = "chem_compute_core.queue_consumer.v1"
QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION = "chem_compute_core.queue_dispatch_claim.v1"


class QueueTaskState(StrEnum):
    """Task state in the durable queue."""

    PENDING = "pending"
    READY = "ready"
    DISPATCHED = "dispatched"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


class QueueTaskPriority(StrEnum):
    """Task priority for queue ordering."""

    CRITICAL = "critical"
    HIGH = "high"
    NORMAL = "normal"
    LOW = "low"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class QueueTaskSpec(_FrozenModel):
    """Specification for a task to be enqueued."""

    contract_version: str = QUEUE_CONSUMER_CONTRACT_VERSION
    task_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)
    node_id: str = Field(min_length=1)
    engine_family: str = Field(min_length=1)  # vasp, gaussian, md, ml
    runner_profile_ref: str = Field(min_length=1)
    priority: QueueTaskPriority = QueueTaskPriority.NORMAL
    task_payload: dict[str, Any]
    authorization_ref: DomainRef | None = None
    decision_package_ref: DomainRef | None = None
    evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    depends_on_task_ids: tuple[str, ...] = Field(default_factory=tuple)
    resource_hints: dict[str, Any] = Field(default_factory=dict)
    enqueued_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class QueueTaskRecord(_FrozenModel):
    """Immutable record of a task in the queue with execution state."""

    contract_version: str = QUEUE_CONSUMER_CONTRACT_VERSION
    spec: QueueTaskSpec
    state: QueueTaskState
    runner_state: RunnerQueueState | None = None
    run_id: str | None = None
    attempt_id: str | None = None
    dispatched_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    failure_message: str | None = None
    retry_count: int = Field(default=0, ge=0)
    max_retries: int = Field(default=3, ge=0)
    state_updated_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    produced_evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    completion_receipt: CompletionOutputReceipt | None = None
    dispatch_claim_contract_version: str | None = None
    dispatch_claim_id: str | None = None
    dispatch_claimed_at: datetime | None = None

    @property
    def is_terminal(self) -> bool:
        """Check if task is in a terminal state."""
        return self.state in {
            QueueTaskState.COMPLETED,
            QueueTaskState.FAILED,
            QueueTaskState.CANCELLED,
        }

    @property
    def is_retryable(self) -> bool:
        """Check if task can be retried."""
        return (
            self.state == QueueTaskState.FAILED
            and self.retry_count < self.max_retries
            and self.failure_message is not None
            and "authorization_denied" not in self.failure_message.lower()
        )


class QueueConsumerMetrics(_FrozenModel):
    """Metrics for queue consumer health monitoring."""

    pending_count: int = Field(ge=0)
    ready_count: int = Field(ge=0)
    dispatched_count: int = Field(ge=0)
    running_count: int = Field(ge=0)
    completed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)
    oldest_pending_age_seconds: float | None = None
    average_dispatch_latency_seconds: float | None = None
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def _checked_recovery_claim(expected: QueueTaskRecord, run_id: str) -> QueueTaskRecord:
    from chem_compute_core.runner_dispatcher import _checked_submission_run_id

    _checked_submission_run_id(run_id)
    checked = QueueTaskRecord.model_validate_json(expected.model_dump_json(warnings=False))
    if (
        checked.contract_version != QUEUE_CONSUMER_CONTRACT_VERSION
        or checked.spec.contract_version != QUEUE_CONSUMER_CONTRACT_VERSION
        or checked.state != QueueTaskState.READY
        or not checked.dispatch_claim_id
        or not checked.dispatch_claim_id.strip()
        or checked.dispatch_claimed_at is None
        or checked.dispatch_claim_contract_version != QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION
        or checked.run_id is not None
    ):
        raise ValueError("recovery_claim_invalid")
    return checked


def _require_recovery_claim_match(
    current: QueueTaskRecord | None, expected: QueueTaskRecord
) -> None:
    # This is the complete observed claim, including its original timestamps.
    # Python equality conflates nested booleans, integers and floating values.
    if current is None or durable_state_payload_sha256(current.model_dump(mode="json")) != (
        durable_state_payload_sha256(expected.model_dump(mode="json"))
    ):
        raise ValueError("recovery_claim_snapshot_changed")


def _require_current_attempt(
    current: QueueTaskRecord,
    *,
    expected_run_id: str | None,
    expected_attempt_id: str | None,
) -> None:
    if expected_run_id is None and expected_attempt_id is None:
        return
    if not expected_run_id or not expected_attempt_id:
        raise ValueError("queue_attempt_identity_required")
    current_attempt_id = current.attempt_id or current.run_id
    if current.run_id != expected_run_id or current_attempt_id != expected_attempt_id:
        raise ValueError("queue_attempt_identity_mismatch")


@runtime_checkable
class QueueDispatchRecoveryPort(Protocol):
    """Optional atomic binding of an accepted run to a complete original claim."""

    def bind_recovered_dispatch(self, *, expected: QueueTaskRecord, run_id: str) -> QueueTaskRecord:
        """Check the full snapshot and current queue.dispatch authority under lock.

        The dispatcher caller must independently establish the exact accepted
        result. This operation neither submits nor releases an unresolved claim.
        """
        ...


@runtime_checkable
class QueueTaskReaderPort(Protocol):
    """Read existing task observations without requiring queue mutation methods."""

    def get_task(self, task_id: str) -> QueueTaskRecord | None:
        """Get an observed task by ID, or None if it was not observed."""
        ...


@runtime_checkable
class QueueConsumerPort(QueueTaskReaderPort, Protocol):
    """Protocol for consuming tasks from a durable queue.

    Implementations must be thread-safe if accessed concurrently.
    """

    def enqueue_task(self, spec: QueueTaskSpec) -> QueueTaskRecord:
        """Add a task to the queue.

        Args:
            spec: Task specification to enqueue

        Returns:
            Initial task record with PENDING state

        Raises:
            ValueError: If task_id already exists or spec is invalid
        """
        ...

    def get_ready_tasks(
        self,
        *,
        engine_family: str | None = None,
        limit: int = 10,
    ) -> tuple[QueueTaskRecord, ...]:
        """Get tasks that are ready to dispatch.

        A task is ready if:
        - state is READY
        - all dependencies are completed
        - authorization is still valid

        Args:
            engine_family: Optional filter by engine family
            limit: Maximum number of tasks to return

        Returns:
            Tuple of ready task records, ordered by priority and enqueued_at
        """
        ...

    def mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
        claim_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as dispatched to a runner.

        Args:
            task_id: Task identifier
            run_id: Runner execution identifier
            runner_profile_ref: Runner profile used

        Returns:
            Updated task record with DISPATCHED state

        Raises:
            ValueError: If task not found or not in READY state
        """
        ...

    def claim_ready_task(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        """Atomically reserve one READY task before invoking a runner.

        The claim is durable and must be supplied to ``mark_dispatched`` or
        ``release_dispatch_claim``. A claimed task is no longer returned by
        ``get_ready_tasks``.
        """
        ...

    def release_dispatch_claim(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        """Release a matching claim without changing the task's READY state."""
        ...

    def get_dispatch_claims(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        """Return bounded claims that have no bound runner run id."""
        ...

    def update_runner_state(
        self,
        *,
        task_id: str,
        runner_state: RunnerQueueState,
        failure_message: str | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Update task state based on runner feedback.

        Args:
            task_id: Task identifier
            runner_state: Current runner state
            failure_message: Optional failure description

        Returns:
            Updated task record

        Raises:
            ValueError: If task not found or state transition invalid
        """
        ...

    def mark_completed(
        self,
        *,
        task_id: str,
        evidence_refs: tuple[str, ...],
        completion_receipt: CompletionOutputReceipt | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as successfully completed.

        Args:
            task_id: Task identifier
            evidence_refs: Evidence produced by execution

        Returns:
            Updated task record with COMPLETED state

        Raises:
            ValueError: If task not found or not in RUNNING state
        """
        ...

    def mark_failed(
        self,
        *,
        task_id: str,
        failure_message: str,
        retryable: bool = True,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as failed.

        Args:
            task_id: Task identifier
            failure_message: Failure description
            retryable: Whether task can be retried

        Returns:
            Updated task record with FAILED state or READY if retrying

        Raises:
            ValueError: If task not found
        """
        ...

    def get_active_tasks(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        """Return oldest dispatched/running records for bounded reconciliation."""
        ...

    def get_metrics(self) -> QueueConsumerMetrics:
        """Get current queue consumer metrics.

        Returns:
            Metrics snapshot
        """
        ...

    def cancel_task(
        self,
        task_id: str,
        *,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Cancel a pending or running task.

        Args:
            task_id: Task identifier

        Returns:
            Updated task record with CANCELLED state

        Raises:
            ValueError: If task not found or already terminal
        """
        ...
