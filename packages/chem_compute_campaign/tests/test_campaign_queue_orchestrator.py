"""Tests for campaign queue orchestrator integration.

This module tests the integration between the campaign DAG scheduler,
queue consumer, and runner dispatcher.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

# Add core tests to path for shared utilities
core_tests_path = Path(__file__).parent.parent.parent / "chem_compute_core" / "tests"
if str(core_tests_path) not in sys.path:
    sys.path.insert(0, str(core_tests_path))

from queue_test_utils import (
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
)

from chem_compute_core import (
    DomainRef,
    QueueTaskPriority,
    QueueTaskState,
    RunnerQueueState,
)
from chem_compute_campaign import (
    CampaignDagNodeSpec,
    CampaignQueueOrchestrator,
    bind_repair_branch_to_queue,
)


def test_campaign_queue_orchestrator_submits_and_dispatches_nodes() -> None:
    """Test that orchestrator submits campaign and dispatches ready tasks."""
    # Setup
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    
    # Register mock runners
    vasp_runner = MockEngineRunner("vasp", ("local.mock",))
    gaussian_runner = MockEngineRunner("gaussian", ("local.mock",))
    dispatcher.register_runner("vasp", vasp_runner)
    dispatcher.register_runner("gaussian", gaussian_runner)
    
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=queue,
        runner_dispatcher=dispatcher,
    )
    
    # Create simple two-node campaign
    nodes = (
        CampaignDagNodeSpec(
            node_id="vasp_relax",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="compute_task",
            task_ref_id="task.vasp.relax.001",
            task_ref_type="vasp_relax_task",
            depends_on=(),
            resource_hints={"cpus": 4},
        ),
        CampaignDagNodeSpec(
            node_id="gaussian_opt",
            engine_family="gaussian",
            owner_package="chem_compute_gaussian",
            node_type="compute_task",
            task_ref_id="task.gaussian.opt.001",
            task_ref_type="gaussian_opt_task",
            depends_on=("vasp_relax",),
            resource_hints={"cpus": 8},
        ),
    )
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
    
    # Submit campaign
    binding = orchestrator.submit_campaign(
        campaign_id="test-campaign-001",
        graph_id="test-graph-001",
        nodes=nodes,
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
        priority=QueueTaskPriority.NORMAL,
    )
    
    assert binding.campaign_id == "test-campaign-001"
    assert binding.graph_id == "test-graph-001"
    
    # Check queue state - only vasp_relax should be ready
    metrics = queue.get_metrics()
    assert metrics.ready_count == 1
    assert metrics.pending_count == 1  # gaussian_opt waiting on vasp_relax
    
    # Dispatch ready tasks
    dispatch_results = orchestrator.dispatch_ready_tasks(limit=10)
    assert len(dispatch_results) == 1
    
    # First result should be vasp dispatch receipt
    vasp_dispatch = dispatch_results[0]
    assert hasattr(vasp_dispatch, "run_id")  # It's a receipt, not failure
    assert vasp_dispatch.engine_family == "vasp"
    
    # Check queue updated
    vasp_task = queue.get_task("test-campaign-001.vasp_relax")
    assert vasp_task is not None
    assert vasp_task.state == QueueTaskState.DISPATCHED
    assert vasp_task.run_id == vasp_dispatch.run_id
    
    # Advance VASP run to running
    vasp_runner.advance_to_running(vasp_dispatch.run_id)
    
    # Update queue with runner state
    queue.update_runner_state(
        task_id="test-campaign-001.vasp_relax",
        runner_state=RunnerQueueState.RUNNING,
    )
    
    vasp_task_running = queue.get_task("test-campaign-001.vasp_relax")
    assert vasp_task_running.state == QueueTaskState.RUNNING
    
    # Complete VASP run
    vasp_runner.advance_to_completed(vasp_dispatch.run_id)
    
    # Collect artifacts
    vasp_artifacts = dispatcher.collect_artifacts(run_id=vasp_dispatch.run_id)
    assert len(vasp_artifacts) > 0
    
    # Mark task completed
    vasp_task_completed = queue.mark_completed(
        task_id="test-campaign-001.vasp_relax",
        evidence_refs=vasp_artifacts,
    )
    assert vasp_task_completed.state == QueueTaskState.COMPLETED
    
    # Check gaussian_opt is now ready (dependency completed)
    gaussian_task = queue.get_task("test-campaign-001.gaussian_opt")
    assert gaussian_task.state == QueueTaskState.READY
    
    # Dispatch gaussian task
    gaussian_dispatch_results = orchestrator.dispatch_ready_tasks(limit=10)
    assert len(gaussian_dispatch_results) == 1
    
    gaussian_dispatch = gaussian_dispatch_results[0]
    assert gaussian_dispatch.engine_family == "gaussian"


def test_campaign_queue_orchestrator_handles_task_failure() -> None:
    """Test that orchestrator handles task failures and retries."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    
    # Register runner
    vasp_runner = MockEngineRunner("vasp", ("local.mock",))
    dispatcher.register_runner("vasp", vasp_runner)
    
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=queue,
        runner_dispatcher=dispatcher,
    )
    
    # Single-node campaign
    nodes = (
        CampaignDagNodeSpec(
            node_id="vasp_relax",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"input": "relax_config"},
            consumed_evidence_refs=(),
            runnable_after=(),
            resource_hints={},
        ),
    )
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.002")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.002")
    
    # Submit campaign
    orchestrator.submit_campaign(
        campaign_id="test-campaign-002",
        graph_id="test-graph-002",
        nodes=nodes,
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    
    # Dispatch task
    dispatch_results = orchestrator.dispatch_ready_tasks(limit=10)
    assert len(dispatch_results) == 1
    vasp_dispatch = dispatch_results[0]
    
    # Simulate failure
    vasp_runner.advance_to_failed(vasp_dispatch.run_id, "Test failure")
    
    # Update queue
    queue.update_runner_state(
        task_id="test-campaign-002.vasp_relax",
        runner_state=RunnerQueueState.FAILED,
        failure_message="Test failure",
    )
    
    # Mark as failed (with retry)
    failed_task = queue.mark_failed(
        task_id="test-campaign-002.vasp_relax",
        failure_message="Test failure",
        retryable=True,
    )
    
    # Task should be back to READY for retry
    assert failed_task.state == QueueTaskState.READY
    assert failed_task.retry_count == 1
    
    # Can dispatch again
    retry_dispatch = orchestrator.dispatch_ready_tasks(limit=10)
    assert len(retry_dispatch) == 1


def test_bind_repair_branch_to_queue() -> None:
    """Test binding repair branch nodes to queue."""
    queue = InMemoryQueueConsumer()
    
    # Create repair node
    repair_node = CampaignDagNodeSpec(
        node_id="repaired_vasp_relax",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"input": "repaired_config", "repair": True},
        consumed_evidence_refs=("evidence.original.failure",),
        runnable_after=(),
        resource_hints={"cpus": 4},
    )
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.repair.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.repair.001")
    
    # Bind repair to queue
    repair_task = bind_repair_branch_to_queue(
        campaign_id="test-campaign-003",
        graph_id="test-graph-003",
        repair_node=repair_node,
        queue_consumer=queue,
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
        priority=QueueTaskPriority.HIGH,
    )
    
    assert repair_task.spec.task_id == "test-campaign-003.repair.repaired_vasp_relax"
    assert repair_task.spec.priority == QueueTaskPriority.HIGH
    assert repair_task.state == QueueTaskState.READY  # No dependencies
    assert "repair" in repair_task.spec.task_payload
    
    # Verify it's in the queue
    retrieved = queue.get_task(repair_task.spec.task_id)
    assert retrieved is not None
    assert retrieved.spec.node_id == "repaired_vasp_relax"


def test_queue_consumer_dependency_management() -> None:
    """Test that queue consumer correctly manages task dependencies."""
    queue = InMemoryQueueConsumer()
    
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.003")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.003")
    
    # Enqueue three tasks: A -> B -> C (linear dependency chain)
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
    
    task_c = queue.enqueue_task(
        QueueTaskSpec(
            task_id="task-c",
            campaign_id="campaign-dep",
            graph_id="graph-dep",
            node_id="node-c",
            engine_family="md",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
            depends_on_task_ids=("task-b",),
        )
    )
    
    # Initial state: A is READY, B and C are PENDING
    assert task_a.state == QueueTaskState.READY
    assert task_b.state == QueueTaskState.PENDING
    assert task_c.state == QueueTaskState.PENDING
    
    # Get ready tasks - should only return A
    ready = queue.get_ready_tasks(limit=10)
    assert len(ready) == 1
    assert ready[0].spec.task_id == "task-a"
    
    # Complete task A
    queue.mark_dispatched(task_id="task-a", run_id="run-a", runner_profile_ref="local.mock")
    queue.update_runner_state(task_id="task-a", runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(task_id="task-a", evidence_refs=("evidence-a",))
    
    # Now B should be READY, C still PENDING
    task_b_updated = queue.get_task("task-b")
    task_c_updated = queue.get_task("task-c")
    assert task_b_updated.state == QueueTaskState.READY
    assert task_c_updated.state == QueueTaskState.PENDING
    
    # Complete task B
    queue.mark_dispatched(task_id="task-b", run_id="run-b", runner_profile_ref="local.mock")
    queue.update_runner_state(task_id="task-b", runner_state=RunnerQueueState.RUNNING)
    queue.mark_completed(task_id="task-b", evidence_refs=("evidence-b",))
    
    # Now C should be READY
    task_c_final = queue.get_task("task-c")
    assert task_c_final.state == QueueTaskState.READY


def test_runner_dispatcher_routes_to_correct_engine() -> None:
    """Test that dispatcher routes tasks to correct engine runners."""
    dispatcher = InMemoryRunnerDispatcher()
    
    # Register runners for different engines
    vasp_runner = MockEngineRunner("vasp", ("local.mock", "cluster.standard"))
    gaussian_runner = MockEngineRunner("gaussian", ("local.mock",))
    md_runner = MockEngineRunner("md", ("local.mock",))
    
    dispatcher.register_runner("vasp", vasp_runner)
    dispatcher.register_runner("gaussian", gaussian_runner)
    dispatcher.register_runner("md", md_runner)
    
    # Test dispatch to each engine
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.dispatch.001")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.dispatch.001")
    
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
    assert hasattr(vasp_result, "run_id")
    assert vasp_result.engine_family == "vasp"
    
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
    assert hasattr(gaussian_result, "run_id")
    assert gaussian_result.engine_family == "gaussian"
    
    # Get status from each runner
    vasp_status = dispatcher.get_runner_status(run_id=vasp_result.run_id)
    assert vasp_status.state == RunnerQueueState.SUBMITTED
    
    gaussian_status = dispatcher.get_runner_status(run_id=gaussian_result.run_id)
    assert gaussian_status.state == RunnerQueueState.SUBMITTED


def test_dispatcher_fails_when_no_runner_available() -> None:
    """Test that dispatcher returns failure when no runner is registered."""
    dispatcher = InMemoryRunnerDispatcher()
    
    # Don't register any runners
    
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
    
    # Should be a failure
    assert hasattr(result, "failure_kind")
    assert result.failure_kind == "runner_unavailable"
    assert not result.retryable
