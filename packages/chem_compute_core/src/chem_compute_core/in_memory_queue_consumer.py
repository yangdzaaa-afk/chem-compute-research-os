"""In-memory implementation of queue consumer for testing and local development.

This implementation provides a thread-safe, in-memory queue consumer that can be
used for testing campaign orchestration without requiring durable storage.
"""

from __future__ import annotations

import threading
from datetime import UTC, datetime

from chem_compute_core._queue_authorization import (
    AuthorizationTicketResolver,
    LocalOperationAuthorization,
)
from chem_compute_core.contracts import RunnerQueueState
from chem_compute_core.queue_consumer import (
    QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION,
    QueueConsumerMetrics,
    QueueConsumerPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    QueueTaskState,
    _checked_recovery_claim,
    _require_current_attempt,
    _require_recovery_claim_match,
)
from chem_compute_core.recovery_receipts import (
    CompletionOutputReceipt,
    checked_completion_output_receipt,
    completion_receipt_blockers,
    new_queue_attempt_id,
)


class InMemoryQueueConsumer(QueueConsumerPort):
    """Thread-safe in-memory queue consumer implementation.

    This implementation stores all tasks in memory and provides full queue
    consumer functionality for testing and local development.
    """

    def __init__(
        self,
        *,
        skip_authorization: bool = True,
        authorization_ticket_resolver: AuthorizationTicketResolver | None = None,
        target_environment: str = "development",
    ) -> None:
        """Initialize in-memory queue consumer.

        Args:
            skip_authorization: If True, skip authorization validation (default for testing)
            authorization_ticket_resolver: Trusted application lookup, never task JSON.
            target_environment: Trusted queue scope, matched to the resolved ticket.
        """
        self._tasks: dict[str, QueueTaskRecord] = {}
        self._lock = threading.RLock()
        self._authorization = LocalOperationAuthorization(
            skip_authorization=skip_authorization,
            authorization_ticket_resolver=authorization_ticket_resolver,
            target_environment=target_environment,
        )

    def enqueue_task(self, spec: QueueTaskSpec) -> QueueTaskRecord:
        """Add a task to the queue.

        Validates authorization before enqueueing (unless skip_authorization is True).
        """
        spec = QueueTaskSpec.model_validate(spec.model_dump(mode="python"))
        with self._lock:
            self._authorization.authorize(spec, action="queue.enqueue")
            if spec.task_id in self._tasks:
                raise ValueError(f"Task {spec.task_id} already exists")

            # Determine initial state based on dependencies
            state = QueueTaskState.READY if not spec.depends_on_task_ids else QueueTaskState.PENDING

            record = QueueTaskRecord(
                spec=spec,
                state=state,
                state_updated_at=datetime.now(UTC),
            )
            self._tasks[spec.task_id] = record
            return record

    def get_ready_tasks(
        self,
        *,
        engine_family: str | None = None,
        limit: int = 10,
    ) -> tuple[QueueTaskRecord, ...]:
        """Get tasks that are ready to dispatch."""
        with self._lock:
            ready_tasks: list[QueueTaskRecord] = []

            for task in self._tasks.values():
                # Skip if not in READY state
                if task.state != QueueTaskState.READY:
                    continue
                if task.dispatch_claim_id is not None:
                    continue

                # Filter by engine family if specified
                if engine_family is not None and task.spec.engine_family != engine_family:
                    continue

                # Check if all dependencies are completed
                deps_completed = all(
                    dep_id in self._tasks and self._tasks[dep_id].state == QueueTaskState.COMPLETED
                    for dep_id in task.spec.depends_on_task_ids
                )

                if (
                    deps_completed
                    and self._authorization.can_dispatch(task.spec)
                    and all(
                        not completion_receipt_blockers(
                            dependency.model_dump(mode="python"), dependency_task_id=dep_id
                        )
                        for dep_id in task.spec.depends_on_task_ids
                        for dependency in (self._tasks.get(dep_id),)
                        if dependency is not None
                    )
                ):
                    ready_tasks.append(task)

            # Sort by priority (critical first) then enqueued_at (FIFO)
            priority_order = {
                QueueTaskPriority.CRITICAL: 0,
                QueueTaskPriority.HIGH: 1,
                QueueTaskPriority.NORMAL: 2,
                QueueTaskPriority.LOW: 3,
            }

            ready_tasks.sort(
                key=lambda t: (
                    priority_order.get(t.spec.priority, 999),
                    t.spec.enqueued_at,
                )
            )

            return tuple(ready_tasks[:limit])

    def mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
        claim_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as dispatched to a runner."""
        return self._mark_dispatched(
            task_id=task_id,
            run_id=run_id,
            runner_profile_ref=runner_profile_ref,
            claim_id=claim_id,
        )

    def bind_recovered_dispatch(self, *, expected: QueueTaskRecord, run_id: str) -> QueueTaskRecord:
        expected = _checked_recovery_claim(expected, run_id)
        return self._mark_dispatched(
            task_id=expected.spec.task_id,
            run_id=run_id,
            runner_profile_ref=expected.spec.runner_profile_ref,
            claim_id=expected.dispatch_claim_id,
            expected=expected,
        )

    def _mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
        claim_id: str | None,
        expected: QueueTaskRecord | None = None,
    ) -> QueueTaskRecord:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")

            if task.state != QueueTaskState.READY:
                raise ValueError(f"Task {task_id} is not in READY state (current: {task.state})")
            if task.dispatch_claim_id is not None and task.dispatch_claim_id != claim_id:
                raise ValueError("dispatch_claim_conflict")
            if claim_id is not None and task.dispatch_claim_id != claim_id:
                raise ValueError("dispatch_claim_conflict")

            if runner_profile_ref != task.spec.runner_profile_ref:
                raise ValueError("dispatch_runner_profile_mismatch")
            if expected is not None:
                _require_recovery_claim_match(task, expected)
            self._authorization.authorize(task.spec, action="queue.dispatch")
            if expected is not None:
                _require_recovery_claim_match(self._tasks.get(task_id), expected)

            updated = QueueTaskRecord(
                spec=task.spec,
                state=QueueTaskState.DISPATCHED,
                runner_state=RunnerQueueState.SUBMITTED,
                run_id=run_id,
                attempt_id=new_queue_attempt_id(),
                dispatched_at=datetime.now(UTC),
                retry_count=task.retry_count,
                max_retries=task.max_retries,
                state_updated_at=datetime.now(UTC),
                dispatch_claim_contract_version=None,
                dispatch_claim_id=None,
                dispatch_claimed_at=None,
            )
            self._tasks[task_id] = updated
            return updated

    def claim_ready_task(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        if not task_id.strip() or not claim_id.strip():
            raise ValueError("dispatch_claim_identity_required")
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            if task.state != QueueTaskState.READY or task.dispatch_claim_id is not None:
                raise ValueError("dispatch_claim_conflict")
            self._authorization.authorize(task.spec, action="queue.dispatch")
            now = datetime.now(UTC)
            updated = task.model_copy(
                update={
                    "dispatch_claim_contract_version": QUEUE_DISPATCH_CLAIM_CONTRACT_VERSION,
                    "dispatch_claim_id": claim_id,
                    "dispatch_claimed_at": now,
                    "state_updated_at": now,
                }
            )
            self._tasks[task_id] = updated
            return updated

    def release_dispatch_claim(self, *, task_id: str, claim_id: str) -> QueueTaskRecord:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            if task.state != QueueTaskState.READY or task.dispatch_claim_id != claim_id:
                raise ValueError("dispatch_claim_conflict")
            updated = task.model_copy(
                update={
                    "dispatch_claim_contract_version": None,
                    "dispatch_claim_id": None,
                    "dispatch_claimed_at": None,
                    "state_updated_at": datetime.now(UTC),
                }
            )
            self._tasks[task_id] = updated
            return updated

    def get_dispatch_claims(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        if type(limit) is not int or not 1 <= limit <= 10_000:
            raise ValueError("dispatch_claim_limit_invalid")
        with self._lock:
            claimed = [
                task
                for task in self._tasks.values()
                if task.state == QueueTaskState.READY and task.dispatch_claim_id is not None
            ]
            claimed.sort(key=lambda task: task.dispatch_claimed_at or task.state_updated_at)
            return tuple(claimed[:limit])

    def update_runner_state(
        self,
        *,
        task_id: str,
        runner_state: RunnerQueueState,
        failure_message: str | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Update task state based on runner feedback."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )

            # Map runner state to task state
            if runner_state == RunnerQueueState.RUNNING:
                new_state = QueueTaskState.RUNNING
                started_at: datetime | None = task.started_at or datetime.now(UTC)
            elif runner_state == RunnerQueueState.COMPLETED:
                new_state = task.state
                started_at = task.started_at
            elif runner_state == RunnerQueueState.FAILED:
                new_state = QueueTaskState.FAILED
                started_at = task.started_at
            elif runner_state == RunnerQueueState.CANCELLED:
                new_state = QueueTaskState.CANCELLED
                started_at = task.started_at
            elif runner_state == RunnerQueueState.BLOCKED:
                new_state = QueueTaskState.BLOCKED
                started_at = task.started_at
            else:
                # Keep current state for intermediate runner states
                new_state = task.state
                started_at = task.started_at

            updated = QueueTaskRecord(
                spec=task.spec,
                state=new_state,
                runner_state=runner_state,
                run_id=task.run_id,
                attempt_id=task.attempt_id,
                dispatched_at=task.dispatched_at,
                started_at=started_at,
                completed_at=datetime.now(UTC)
                if new_state
                in {QueueTaskState.COMPLETED, QueueTaskState.FAILED, QueueTaskState.CANCELLED}
                else task.completed_at,
                failure_message=failure_message or task.failure_message,
                retry_count=task.retry_count,
                max_retries=task.max_retries,
                state_updated_at=datetime.now(UTC),
                produced_evidence_refs=task.produced_evidence_refs,
                completion_receipt=task.completion_receipt,
            )
            self._tasks[task_id] = updated

            # Update dependent tasks if this task completed
            if new_state == QueueTaskState.COMPLETED:
                self._check_and_update_dependents(task_id)

            return updated

    def mark_completed(
        self,
        *,
        task_id: str,
        evidence_refs: tuple[str, ...],
        completion_receipt: CompletionOutputReceipt | None = None,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as successfully completed."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")

            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )
            if task.state not in {
                QueueTaskState.DISPATCHED,
                QueueTaskState.RUNNING,
                QueueTaskState.COMPLETED,
            } or task.completion_receipt:
                raise ValueError(f"Task {task_id} is not awaiting completion collection (current: {task.state})")
            run_id = task.run_id
            attempt_id = task.attempt_id or run_id
            receipt = checked_completion_output_receipt(
                task_id=task.spec.task_id,
                run_id=run_id,
                attempt_id=attempt_id,
                output_refs=evidence_refs,
                receipt=completion_receipt,
            )

            updated = QueueTaskRecord(
                spec=task.spec,
                state=QueueTaskState.COMPLETED,
                runner_state=RunnerQueueState.COMPLETED,
                run_id=task.run_id,
                attempt_id=attempt_id,
                dispatched_at=task.dispatched_at,
                started_at=task.started_at,
                completed_at=datetime.now(UTC),
                retry_count=task.retry_count,
                max_retries=task.max_retries,
                state_updated_at=datetime.now(UTC),
                produced_evidence_refs=evidence_refs,
                completion_receipt=receipt,
            )
            self._tasks[task_id] = updated

            # Update dependent tasks
            self._check_and_update_dependents(task_id)

            return updated

    def mark_failed(
        self,
        *,
        task_id: str,
        failure_message: str,
        retryable: bool = True,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Mark a task as failed."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )

            # Check if task can be retried
            can_retry = retryable and task.retry_count < task.max_retries

            if can_retry:
                # Retry: reset to READY state
                updated = QueueTaskRecord(
                    spec=task.spec,
                    state=QueueTaskState.READY,
                    runner_state=None,
                    run_id=None,
                    dispatched_at=None,
                    started_at=None,
                    failure_message=failure_message,
                    retry_count=task.retry_count + 1,
                    max_retries=task.max_retries,
                    state_updated_at=datetime.now(UTC),
                )
            else:
                # Final failure
                updated = QueueTaskRecord(
                    spec=task.spec,
                    state=QueueTaskState.FAILED,
                    runner_state=RunnerQueueState.FAILED,
                    run_id=task.run_id,
                    attempt_id=task.attempt_id,
                    dispatched_at=task.dispatched_at,
                    started_at=task.started_at,
                    completed_at=datetime.now(UTC),
                    failure_message=failure_message,
                    retry_count=task.retry_count,
                    max_retries=task.max_retries,
                    state_updated_at=datetime.now(UTC),
                )

            self._tasks[task_id] = updated
            return updated

    def get_active_tasks(self, *, limit: int = 1000) -> tuple[QueueTaskRecord, ...]:
        if not 1 <= limit <= 10000:
            raise ValueError("active_task_limit_invalid")
        with self._lock:
            records = (
                task
                for task in self._tasks.values()
                if task.state in {QueueTaskState.DISPATCHED, QueueTaskState.RUNNING}
            )
            return tuple(sorted(records, key=lambda task: task.state_updated_at)[:limit])

    def get_task(self, task_id: str) -> QueueTaskRecord | None:
        """Get task record by ID."""
        with self._lock:
            return self._tasks.get(task_id)

    def get_metrics(self) -> QueueConsumerMetrics:
        """Get current queue consumer metrics."""
        with self._lock:
            state_counts: dict[QueueTaskState, int] = {state: 0 for state in QueueTaskState}

            pending_ages: list[float] = []
            now = datetime.now(UTC)

            for task in self._tasks.values():
                state_counts[task.state] += 1

                if task.state == QueueTaskState.PENDING:
                    age = (now - task.spec.enqueued_at).total_seconds()
                    pending_ages.append(age)

            oldest_pending = max(pending_ages) if pending_ages else None

            return QueueConsumerMetrics(
                pending_count=state_counts[QueueTaskState.PENDING],
                ready_count=state_counts[QueueTaskState.READY],
                dispatched_count=state_counts[QueueTaskState.DISPATCHED],
                running_count=state_counts[QueueTaskState.RUNNING],
                completed_count=state_counts[QueueTaskState.COMPLETED],
                failed_count=state_counts[QueueTaskState.FAILED],
                blocked_count=state_counts[QueueTaskState.BLOCKED],
                oldest_pending_age_seconds=oldest_pending,
                observed_at=now,
            )

    def cancel_task(
        self,
        task_id: str,
        *,
        expected_run_id: str | None = None,
        expected_attempt_id: str | None = None,
    ) -> QueueTaskRecord:
        """Cancel a pending or running task."""
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                raise ValueError(f"Task {task_id} not found")
            _require_current_attempt(
                task,
                expected_run_id=expected_run_id,
                expected_attempt_id=expected_attempt_id,
            )

            if task.is_terminal:
                raise ValueError(f"Task {task_id} is already terminal (state: {task.state})")

            updated = QueueTaskRecord(
                spec=task.spec,
                state=QueueTaskState.CANCELLED,
                runner_state=RunnerQueueState.CANCELLED if task.runner_state else None,
                run_id=task.run_id,
                attempt_id=task.attempt_id,
                dispatched_at=task.dispatched_at,
                started_at=task.started_at,
                completed_at=datetime.now(UTC),
                failure_message="Cancelled by user",
                retry_count=task.retry_count,
                max_retries=task.max_retries,
                state_updated_at=datetime.now(UTC),
            )
            self._tasks[task_id] = updated
            return updated

    def _check_and_update_dependents(self, completed_task_id: str) -> None:
        """Check if any pending tasks can now become ready."""
        for task in self._tasks.values():
            if (
                task.state == QueueTaskState.PENDING
                and completed_task_id in task.spec.depends_on_task_ids
            ):
                # Check if all dependencies are now completed
                all_deps_completed = all(
                    dep_id in self._tasks
                    and not completion_receipt_blockers(
                        self._tasks[dep_id].model_dump(mode="python"),
                        dependency_task_id=dep_id,
                    )
                    for dep_id in task.spec.depends_on_task_ids
                )

                if all_deps_completed:
                    # Transition to READY
                    updated = QueueTaskRecord(
                        spec=task.spec,
                        state=QueueTaskState.READY,
                        retry_count=task.retry_count,
                        max_retries=task.max_retries,
                        state_updated_at=datetime.now(UTC),
                    )
                    self._tasks[task.spec.task_id] = updated
