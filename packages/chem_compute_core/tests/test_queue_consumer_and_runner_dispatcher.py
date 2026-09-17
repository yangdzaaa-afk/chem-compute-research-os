"""Tests for queue consumer and runner dispatcher core contracts.

This module tests the queue consumer and runner dispatcher protocols
using simple in-memory mock implementations.
"""

from __future__ import annotations

import pytest

from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.queue_consumer import (
    QueueTaskPriority,
    QueueTaskSpec,
    QueueTaskState,
)
from chem_compute_core.runner_dispatcher import (
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
)

from .queue_test_utils import (
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
)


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
