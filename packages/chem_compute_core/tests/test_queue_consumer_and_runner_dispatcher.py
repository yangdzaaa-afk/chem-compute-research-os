"""Tests for queue consumer and runner dispatcher core contracts.

This module tests the queue consumer and runner dispatcher protocols
using simple in-memory mock implementations.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from chem_compute_core.contracts import DomainRef, RunnerQueueState, RunnerQueueStatus
from chem_compute_core.queue_consumer import (
    QueueConsumerMetrics,
    QueueConsumerPort,
    QueueTaskPriority,
    QueueTaskRecord,
    QueueTaskSpec,
    QueueTaskState,
)
from chem_compute_core.runner_dispatcher import (
    EngineRunnerPort,
    RunnerCapabilities,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    RunnerDispatcherPort,
)


class InMemoryQueueConsumer:
    """Simple in-memory queue consumer for testing."""

    def __init__(self) -> None:
        self._tasks: dict[str, QueueTaskRecord] = {}

    def enqueue_task(self, spec: QueueTaskSpec) -> QueueTaskRecord:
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
        ready = [
            task for task in self._tasks.values()
            if task.state == QueueTaskState.READY
            and (engine_family is None or task.spec.engine_family == engine_family)
            and self._dependencies_satisfied(task)
        ]
        # Sort by priority then enqueued_at
        priority_order = {
            QueueTaskPriority.CRITICAL: 0,
            QueueTaskPriority.HIGH: 1,
            QueueTaskPriority.NORMAL: 2,
            QueueTaskPriority.LOW: 3,
        }
        ready.sort(key=lambda t: (priority_order.get(t.spec.priority, 99), t.spec.enqueued_at))
        return tuple(ready[:limit])

    def _dependencies_satisfied(self, task: QueueTaskRecord) -> bool:
        """Check if all dependencies are completed."""
        for dep_id in task.spec.depends_on_task_ids:
            dep = self._tasks.get(dep_id)
            if dep is None or dep.state != QueueTaskState.COMPLETED:
                return False
        return True

    def mark_dispatched(
        self,
        *,
        task_id: str,
        run_id: str,
        runner_profile_ref: str,
    ) -> QueueTaskRecord:
        task = self._tasks.get(task_id)
        if task is None:
            raise ValueError(f"Task {task_id} not found")
        if task.state != QueueTaskState.READY:
            raise ValueError(f"Task {task_id} not in READY state")
        
        updated = QueueTaskRecord(
            spec=task.spec,
            state=QueueTaskState.DISPATCHED,
            run_id=run_id,
            dispatched_at=datetime.now(UTC),
            state_updated_at=datetime.now(UTC),
            retry_count=task.retry_count,
            max_retries=task.max_retries,
        )
        self._tasks[task_id] = updated
        return updated

    def update_runner_state(
        self,
        *,
        task_id: str,
        runner_state: RunnerQueueState,
        failure_message: str | None = None,
    ) -> QueueTaskRecord:
        task = self._tasks.get(task_id)
        if task is None:
            raise ValueError(f"Task {task_id} not found")
        
        # Map runner state to task state
        state_mapping = {
            RunnerQueueState.SUBMITTED: QueueTaskState.DISPATCHED,
            RunnerQueueState.RUNNING: QueueTaskState.RUNNING,
            RunnerQueueState.COMPLETED: QueueTaskState.COMPLETED,
            RunnerQueueState.FAILED: QueueTaskState.FAILED,
            RunnerQueueState.CANCELLED: QueueTaskState.CANCELLED,
        }
        new_state = state_mapping.get(runner_state, task.state)
        
        updated = QueueTaskRecord(
            spec=task.spec,
            state=new_state,
            runner_state=runner_state,
            run_id=task.run_id,
            dispatched_at=task.dispatched_at,
            started_at=datetime.now(UTC) if runner_state == RunnerQueueState.RUNNING and task.started_at is None else task.started_at,
            state_updated_at=datetime.now(UTC),
            failure_message=failure_message,
            retry_count=task.retry_count,
            max_retries=task.max_retries,
        )
        self._tasks[task_id] = updated
        return updated

    def mark_completed(
        self,
        *,
        task_id: str,
        evidence_refs: tuple[str, ...],
    ) -> QueueTaskRecord:
        task = self._tasks.get(task_id)
        if task is None:
            raise ValueError(f"Task {task_id} not found")
        
        updated = QueueTaskRecord(
            spec=task.spec,
            state=QueueTaskState.COMPLETED,
            runner_state=task.runner_state,
            run_id=task.run_id,
            dispatched_at=task.dispatched_at,
            started_at=task.started_at,
            completed_at=datetime.now(UTC),
            state_updated_at=datetime.now(UTC),
            produced_evidence_refs=evidence_refs,
            retry_count=task.retry_count,
            max_retries=task.max_retries,
        )
        self._tasks[task_id] = updated
        
        # Check if any dependent tasks can now be ready
        self._update_dependent_tasks(task_id)
        
        return updated

    def _update_dependent_tasks(self, completed_task_id: str) -> None:
        """Update tasks that depend on the completed task."""
        for task in self._tasks.values():
            if (
                task.state == QueueTaskState.PENDING
                and completed_task_id in task.spec.depends_on_task_ids
                and self._dependencies_satisfied(task)
            ):
                updated = QueueTaskRecord(
                    spec=task.spec,
                    state=QueueTaskState.READY,
                    runner_state=task.runner_state,
                    run_id=task.run_id,
                    dispatched_at=task.dispatched_at,
                    started_at=task.started_at,
                    completed_at=task.completed_at,
                    state_updated_at=datetime.now(UTC),
                    retry_count=task.retry_count,
                    max_retries=task.max_retries,
                )
                self._tasks[task.spec.task_id] = updated

    def mark_failed(
        self,
        *,
        task_id: str,
        failure_message: str,
        retryable: bool = True,
    ) -> QueueTaskRecord:
        task = self._tasks.get(task_id)
        if task is None:
            raise ValueError(f"Task {task_id} not found")
        
        # Decide whether to retry
        can_retry = retryable and task.retry_count < task.max_retries
        new_state = QueueTaskState.READY if can_retry else QueueTaskState.FAILED
        
        updated = QueueTaskRecord(
            spec=task.spec,
            state=new_state,
            runner_state=task.runner_state,
            run_id=task.run_id,
            dispatched_at=task.dispatched_at,
            started_at=task.started_at,
            state_updated_at=datetime.now(UTC),
            failure_message=failure_message,
            retry_count=task.retry_count + 1 if can_retry else task.retry_count,
            max_retries=task.max_retries,
        )
        self._tasks[task_id] = updated
        return updated

    def get_task(self, task_id: str) -> QueueTaskRecord | None:
        return self._tasks.get(task_id)

    def get_metrics(self) -> QueueConsumerMetrics:
        state_counts = {state: 0 for state in QueueTaskState}
        for task in self._tasks.values():
            state_counts[task.state] += 1
        
        return QueueConsumerMetrics(
            pending_count=state_counts[QueueTaskState.PENDING],
            ready_count=state_counts[QueueTaskState.READY],
            dispatched_count=state_counts[QueueTaskState.DISPATCHED],
            running_count=state_counts[QueueTaskState.RUNNING],
            completed_count=state_counts[QueueTaskState.COMPLETED],
            failed_count=state_counts[QueueTaskState.FAILED],
            blocked_count=state_counts[QueueTaskState.BLOCKED],
        )

    def cancel_task(self, task_id: str) -> QueueTaskRecord:
        task = self._tasks.get(task_id)
        if task is None:
            raise ValueError(f"Task {task_id} not found")
        if task.is_terminal:
            raise ValueError(f"Task {task_id} is already terminal")
        
        updated = QueueTaskRecord(
            spec=task.spec,
            state=QueueTaskState.CANCELLED,
            runner_state=task.runner_state,
            run_id=task.run_id,
            dispatched_at=task.dispatched_at,
            started_at=task.started_at,
            state_updated_at=datetime.now(UTC),
            retry_count=task.retry_count,
            max_retries=task.max_retries,
        )
        self._tasks[task_id] = updated
        return updated


class MockEngineRunner:
    """Mock engine runner for testing."""

    def __init__(
        self,
        engine_family: str,
        supported_profiles: tuple[str, ...],
        max_concurrent: int = 10,
    ) -> None:
        self._engine_family = engine_family
        self._supported_profiles = supported_profiles
        self._max_concurrent = max_concurrent
        self._runs: dict[str, RunnerQueueStatus] = {}
        self._run_counter = 0

    def submit_task(
        self,
        *,
        task_id: str,
        runner_profile_ref: str,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef,
        resource_hints: dict[str, Any],
    ) -> str:
        if runner_profile_ref not in self._supported_profiles:
            raise ValueError(f"Unsupported profile: {runner_profile_ref}")
        
        if len([r for r in self._runs.values() if not r.is_terminal]) >= self._max_concurrent:
            raise ValueError("Runner at capacity")
        
        self._run_counter += 1
        run_id = f"run.{self._engine_family}.{self._run_counter:04d}"
        
        status = RunnerQueueStatus(
            run_id=run_id,
            state=RunnerQueueState.SUBMITTED,
            observed_at=datetime.now(UTC),
        )
        self._runs[run_id] = status
        return run_id

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        status = self._runs.get(run_id)
        if status is None:
            raise ValueError(f"Run {run_id} not found")
        return status

    def cancel(self, run_id: str) -> RunnerQueueStatus:
        status = self._runs.get(run_id)
        if status is None:
            raise ValueError(f"Run {run_id} not found")
        if status.is_terminal:
            raise ValueError(f"Run {run_id} is already terminal")
        
        updated = RunnerQueueStatus(
            run_id=run_id,
            state=RunnerQueueState.CANCELLED,
            observed_at=datetime.now(UTC),
        )
        self._runs[run_id] = updated
        return updated

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        status = self._runs.get(run_id)
        if status is None:
            raise ValueError(f"Run {run_id} not found")
        if not status.is_terminal:
            raise ValueError(f"Run {run_id} not terminal")
        
        return (f"evidence.{self._engine_family}.{run_id}",)

    def get_capabilities(self) -> RunnerCapabilities:
        current_load = len([r for r in self._runs.values() if not r.is_terminal])
        return RunnerCapabilities(
            engine_family=self._engine_family,
            supported_profiles=self._supported_profiles,
            max_concurrent_runs=self._max_concurrent,
            current_load=current_load,
            available_capacity=max(0, self._max_concurrent - current_load),
        )

    def advance_to_running(self, run_id: str) -> None:
        """Test helper: advance run to running state."""
        status = self._runs.get(run_id)
        if status is None:
            raise ValueError(f"Run {run_id} not found")
        
        updated = RunnerQueueStatus(
            run_id=run_id,
            state=RunnerQueueState.RUNNING,
            observed_at=datetime.now(UTC),
        )
        self._runs[run_id] = updated

    def advance_to_completed(self, run_id: str) -> None:
        """Test helper: advance run to completed state."""
        status = self._runs.get(run_id)
        if status is None:
            raise ValueError(f"Run {run_id} not found")
        
        updated = RunnerQueueStatus(
            run_id=run_id,
            state=RunnerQueueState.COMPLETED,
            observed_at=datetime.now(UTC),
        )
        self._runs[run_id] = updated


class InMemoryRunnerDispatcher:
    """Simple in-memory runner dispatcher for testing."""

    def __init__(self) -> None:
        self._runners: dict[str, MockEngineRunner] = {}

    def register_runner(self, engine_family: str, runner: MockEngineRunner) -> None:
        """Register a runner for an engine family."""
        self._runners[engine_family] = runner

    def dispatch_task(
        self,
        request: RunnerDispatchRequest,
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure:
        runner = self._runners.get(request.engine_family)
        
        if runner is None:
            return RunnerDispatchFailure(
                task_id=request.task_id,
                engine_family=request.engine_family,
                runner_profile_ref=request.runner_profile_ref,
                failure_kind="runner_unavailable",
                failure_message=f"No runner registered for {request.engine_family}",
                retryable=False,
            )
        
        # Check capacity
        capabilities = runner.get_capabilities()
        if capabilities.available_capacity <= 0:
            return RunnerDispatchFailure(
                task_id=request.task_id,
                engine_family=request.engine_family,
                runner_profile_ref=request.runner_profile_ref,
                failure_kind="runner_unavailable",
                failure_message=f"Runner at capacity ({capabilities.current_load}/{capabilities.max_concurrent_runs})",
                retryable=True,
            )
        
        try:
            run_id = runner.submit_task(
                task_id=request.task_id,
                runner_profile_ref=request.runner_profile_ref,
                task_payload=request.task_payload,
                authorization_ref=request.authorization_ref,
                resource_hints=request.resource_hints,
            )
            
            return RunnerDispatchReceipt(
                task_id=request.task_id,
                run_id=run_id,
                engine_family=request.engine_family,
                runner_profile_ref=request.runner_profile_ref,
                initial_state=RunnerQueueState.SUBMITTED,
            )
        
        except Exception as e:
            return RunnerDispatchFailure(
                task_id=request.task_id,
                engine_family=request.engine_family,
                runner_profile_ref=request.runner_profile_ref,
                failure_kind="submission_failed",
                failure_message=str(e),
                retryable=False,
            )

    def get_runner_status(self, *, run_id: str) -> RunnerQueueStatus:
        # Extract engine family from run_id (format: run.{engine}.{number})
        parts = run_id.split(".")
        if len(parts) < 2:
            raise ValueError(f"Invalid run_id format: {run_id}")
        
        engine_family = parts[1]
        runner = self._runners.get(engine_family)
        if runner is None:
            raise ValueError(f"Runner for {engine_family} not found")
        
        return runner.get_status(run_id)

    def cancel_run(self, *, run_id: str) -> RunnerQueueStatus:
        parts = run_id.split(".")
        if len(parts) < 2:
            raise ValueError(f"Invalid run_id format: {run_id}")
        
        engine_family = parts[1]
        runner = self._runners.get(engine_family)
        if runner is None:
            raise ValueError(f"Runner for {engine_family} not found")
        
        return runner.cancel(run_id)

    def get_capabilities(
        self,
        *,
        engine_family: str,
    ) -> tuple[RunnerCapabilities, ...]:
        runner = self._runners.get(engine_family)
        if runner is None:
            return ()
        return (runner.get_capabilities(),)

    def collect_artifacts(self, *, run_id: str) -> tuple[str, ...]:
        parts = run_id.split(".")
        if len(parts) < 2:
            raise ValueError(f"Invalid run_id format: {run_id}")
        
        engine_family = parts[1]
        runner = self._runners.get(engine_family)
        if runner is None:
            raise ValueError(f"Runner for {engine_family} not found")
        
        return runner.collect_artifacts(run_id)


# Tests

def test_queue_consumer_enqueue_and_get_ready_tasks() -> None:
    """Test basic queue consumer enqueue and ready task retrieval."""
    queue = InMemoryQueueConsumer()
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
    
    # Enqueue task with no dependencies
    task_spec = QueueTaskSpec(
        task_id="task-001",
        campaign_id="campaign-001",
        graph_id="graph-001",
        node_id="node-001",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        priority=QueueTaskPriority.NORMAL,
        task_payload={"input": "test"},
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    
    record = queue.enqueue_task(task_spec)
    
    assert record.spec.task_id == "task-001"
    assert record.state == QueueTaskState.READY
    
    # Get ready tasks
    ready_tasks = queue.get_ready_tasks(limit=10)
    assert len(ready_tasks) == 1
    assert ready_tasks[0].spec.task_id == "task-001"


def test_queue_consumer_dependency_management() -> None:
    """Test that queue consumer correctly manages task dependencies."""
    queue = InMemoryQueueConsumer()
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.002")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.002")
    
    # Enqueue task A (no dependencies)
    task_a = queue.enqueue_task(
        QueueTaskSpec(
            task_id="task-a",
            campaign_id="campaign-dep",
            graph_id="graph-dep",
            node_id="node-a",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
            depends_on_task_ids=(),
        )
    )
    
    # Enqueue task B (depends on A)
    task_b = queue.enqueue_task(
        QueueTaskSpec(
            task_id="task-b",
            campaign_id="campaign-dep",
            graph_id="graph-dep",
            node_id="node-b",
            engine_family="gaussian",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
            depends_on_task_ids=("task-a",),
        )
    )
    
    # Initial state: A is READY, B is PENDING
    assert task_a.state == QueueTaskState.READY
    assert task_b.state == QueueTaskState.PENDING
    
    # Only A should be ready
    ready = queue.get_ready_tasks(limit=10)
    assert len(ready) == 1
    assert ready[0].spec.task_id == "task-a"
    
    # Complete task A
    queue.mark_dispatched(task_id="task-a", run_id="run-a", runner_profile_ref="local.mock")
    queue.update_runner_state(task_id="task-a", runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(task_id="task-a", evidence_refs=("evidence-a",))
    
    # Now B should be READY
    task_b_updated = queue.get_task("task-b")
    assert task_b_updated is not None
    assert task_b_updated.state == QueueTaskState.READY


def test_queue_consumer_retry_on_failure() -> None:
    """Test that failed tasks can be retried."""
    queue = InMemoryQueueConsumer()
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.003")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.003")
    
    task = queue.enqueue_task(
        QueueTaskSpec(
            task_id="task-retry",
            campaign_id="campaign-retry",
            graph_id="graph-retry",
            node_id="node-retry",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
    )
    
    # Dispatch and fail
    queue.mark_dispatched(task_id="task-retry", run_id="run-1", runner_profile_ref="local.mock")
    queue.update_runner_state(task_id="task-retry", runner_state=RunnerQueueState.RUNNING)
    
    failed = queue.mark_failed(
        task_id="task-retry",
        failure_message="Test failure",
        retryable=True,
    )
    
    # Should be back to READY with incremented retry count
    assert failed.state == QueueTaskState.READY
    assert failed.retry_count == 1
    assert failed.max_retries == 3


def test_runner_dispatcher_routes_to_correct_engine() -> None:
    """Test that dispatcher routes tasks to correct engine runners."""
    dispatcher = InMemoryRunnerDispatcher()
    
    # Register runners
    vasp_runner = MockEngineRunner("vasp", ("local.mock",))
    gaussian_runner = MockEngineRunner("gaussian", ("local.mock",))
    
    dispatcher.register_runner("vasp", vasp_runner)
    dispatcher.register_runner("gaussian", gaussian_runner)
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.dispatch.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.dispatch.001")
    
    # Dispatch to VASP
    vasp_request = RunnerDispatchRequest(
        task_id="vasp-task-1",
        campaign_id="campaign-1",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"type": "relax"},
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    
    vasp_result = dispatcher.dispatch_task(vasp_request)
    assert isinstance(vasp_result, RunnerDispatchReceipt)
    assert vasp_result.engine_family == "vasp"
    
    # Dispatch to Gaussian
    gaussian_request = RunnerDispatchRequest(
        task_id="gaussian-task-1",
        campaign_id="campaign-1",
        engine_family="gaussian",
        runner_profile_ref="local.mock",
        task_payload={"type": "opt"},
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    
    gaussian_result = dispatcher.dispatch_task(gaussian_request)
    assert isinstance(gaussian_result, RunnerDispatchReceipt)
    assert gaussian_result.engine_family == "gaussian"
    
    # Verify different run IDs
    assert vasp_result.run_id != gaussian_result.run_id


def test_runner_dispatcher_fails_when_no_runner_available() -> None:
    """Test that dispatcher returns failure when no runner is registered."""
    dispatcher = InMemoryRunnerDispatcher()
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.norunner.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.norunner.001")
    
    request = RunnerDispatchRequest(
        task_id="task-no-runner",
        campaign_id="campaign-no-runner",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={},
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    
    result = dispatcher.dispatch_task(request)
    
    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "runner_unavailable"
    assert not result.retryable


def test_queue_consumer_metrics() -> None:
    """Test that queue consumer provides metrics."""
    queue = InMemoryQueueConsumer()
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.metrics.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.metrics.001")
    
    # Enqueue multiple tasks
    for i in range(5):
        queue.enqueue_task(
            QueueTaskSpec(
                task_id=f"task-{i}",
                campaign_id="campaign-metrics",
                graph_id="graph-metrics",
                node_id=f"node-{i}",
                engine_family="vasp",
                runner_profile_ref="local.mock",
                task_payload={},
                authorization_ref=auth_ref,
                decision_package_ref=decision_ref,
            )
        )
    
    metrics = queue.get_metrics()
    assert metrics.ready_count == 5
    assert metrics.pending_count == 0
    assert metrics.running_count == 0
    assert metrics.completed_count == 0
    assert metrics.failed_count == 0


def test_mock_engine_runner_lifecycle() -> None:
    """Test mock engine runner through full lifecycle."""
    runner = MockEngineRunner("vasp", ("local.mock",))
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.runner.001")
    
    # Submit task
    run_id = runner.submit_task(
        task_id="test-task",
        runner_profile_ref="local.mock",
        task_payload={"input": "test"},
        authorization_ref=auth_ref,
        resource_hints={},
    )
    
    assert run_id.startswith("run.vasp.")
    
    # Check initial status
    status = runner.get_status(run_id)
    assert status.state == RunnerQueueState.SUBMITTED
    
    # Advance to running
    runner.advance_to_running(run_id)
    status = runner.get_status(run_id)
    assert status.state == RunnerQueueState.RUNNING
    
    # Complete
    runner.advance_to_completed(run_id)
    status = runner.get_status(run_id)
    assert status.state == RunnerQueueState.COMPLETED
    assert status.is_terminal
    
    # Collect artifacts
    artifacts = runner.collect_artifacts(run_id)
    assert len(artifacts) > 0
    assert all("evidence.vasp." in a for a in artifacts)


def test_runner_dispatcher_checks_capacity() -> None:
    """Test that dispatcher respects runner capacity limits."""
    dispatcher = InMemoryRunnerDispatcher()
    
    # Register runner with limited capacity
    runner = MockEngineRunner("vasp", ("local.mock",), max_concurrent=2)
    dispatcher.register_runner("vasp", runner)
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.capacity.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.capacity.001")
    
    # Dispatch 2 tasks (fill capacity)
    for i in range(2):
        request = RunnerDispatchRequest(
            task_id=f"task-{i}",
            campaign_id="campaign-capacity",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
        result = dispatcher.dispatch_task(request)
        assert isinstance(result, RunnerDispatchReceipt)
    
    # Third dispatch should fail (no capacity)
    request3 = RunnerDispatchRequest(
        task_id="task-3",
        campaign_id="campaign-capacity",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={},
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    result3 = dispatcher.dispatch_task(request3)
    assert isinstance(result3, RunnerDispatchFailure)
    assert result3.failure_kind == "runner_unavailable"
    assert result3.retryable  # Can retry when capacity frees up
