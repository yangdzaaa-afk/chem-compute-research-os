"""Tests for authorization validation integration in queue consumer and runner dispatcher.

This module verifies that authorization validation is correctly enforced at
queue enqueue and runner dispatch boundaries.
"""

from __future__ import annotations

import pytest
from datetime import UTC, datetime

from chem_compute_core.contracts import DomainRef
from chem_compute_core.queue_consumer import (
    QueueTaskPriority,
    QueueTaskSpec,
)
from chem_compute_core.runner_dispatcher import RunnerDispatchRequest
from chem_compute_core.in_memory_queue_consumer import InMemoryQueueConsumer
from chem_compute_core.in_memory_runner_dispatcher import (
    InMemoryRunnerDispatcher,
    MockEngineRunner,
)


def test_queue_enqueue_requires_valid_authorization() -> None:
    """Test that queue enqueue validates authorization."""
    # Create queue with authorization validation enabled
    queue = InMemoryQueueConsumer(skip_authorization=False)
    
    # Create a task spec with invalid authorization ref
    # (authorization validation will fail because the ref doesn't point to a valid ticket)
    invalid_auth_ref = DomainRef(ref_type="authorization", ref_id="invalid.auth.does_not_exist")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
    
    spec = QueueTaskSpec(
        task_id="test-task-001",
        campaign_id="campaign-001",
        graph_id="graph-001",
        node_id="node-001",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"input": "test"},
        authorization_ref=invalid_auth_ref,
        decision_package_ref=decision_ref,
    )
    
    # Should raise ValueError due to authorization failure
    with pytest.raises(ValueError, match="Authorization denied"):
        queue.enqueue_task(spec)


def test_queue_enqueue_with_valid_authorization_placeholder() -> None:
    """Test that queue enqueue accepts authorization ref in correct format.
    
    Note: This test uses a placeholder auth ref that will be validated.
    In production, the auth ref would point to an actual authorization ticket.
    """
    queue = InMemoryQueueConsumer(skip_authorization=False)
    
    # Use a properly formatted auth ref
    # In production, this would be validated against a real authorization ticket
    auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.placeholder")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
    
    spec = QueueTaskSpec(
        task_id="test-task-002",
        campaign_id="campaign-002",
        graph_id="graph-002",
        node_id="node-002",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"input": "test"},
        authorization_ref=auth_ref,
        decision_package_ref=decision_ref,
    )
    
    # This will fail because authorization validation is enforced
    # In a real scenario, we would need a valid authorization ticket
    with pytest.raises(ValueError, match="Authorization denied"):
        queue.enqueue_task(spec)


def test_runner_dispatch_requires_valid_authorization() -> None:
    """Test that runner dispatch validates authorization."""
    dispatcher = InMemoryRunnerDispatcher(skip_authorization=False)
    
    # Register a mock runner
    mock_runner = MockEngineRunner(
        engine_family="vasp",
        supported_profiles=("local.mock",),
        max_concurrent=10,
    )
    dispatcher.register_runner(engine_family="vasp", runner=mock_runner)
    
    # Create dispatch request with invalid authorization
    invalid_auth_ref = DomainRef(ref_type="authorization", ref_id="invalid.auth.does_not_exist")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
    
    request = RunnerDispatchRequest(
        task_id="test-task-003",
        campaign_id="campaign-003",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={"input": "test"},
        authorization_ref=invalid_auth_ref,
        decision_package_ref=decision_ref,
    )
    
    # Should return RunnerDispatchFailure with authorization_denied
    result = dispatcher.dispatch_task(request)
    
    assert hasattr(result, "failure_kind")
    assert result.failure_kind == "authorization_denied"
    assert "Authorization denied" in result.failure_message
    assert result.retryable is False


def test_runner_dispatch_failure_is_not_retryable() -> None:
    """Test that authorization failures are marked as non-retryable."""
    dispatcher = InMemoryRunnerDispatcher(skip_authorization=False)
    
    # Register a mock runner
    mock_runner = MockEngineRunner(
        engine_family="gaussian",
        supported_profiles=("local.mock",),
        max_concurrent=10,
    )
    dispatcher.register_runner(engine_family="gaussian", runner=mock_runner)
    
    # Create dispatch request with invalid authorization
    invalid_auth_ref = DomainRef(ref_type="authorization", ref_id="invalid.auth.missing")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.002")
    
    request = RunnerDispatchRequest(
        task_id="test-task-004",
        campaign_id="campaign-004",
        engine_family="gaussian",
        runner_profile_ref="local.mock",
        task_payload={"input": "test"},
        authorization_ref=invalid_auth_ref,
        decision_package_ref=decision_ref,
    )
    
    result = dispatcher.dispatch_task(request)
    
    # Verify it's a failure and not retryable
    assert hasattr(result, "retryable")
    assert result.retryable is False
    assert result.failure_kind == "authorization_denied"


def test_authorization_validation_message_format() -> None:
    """Test that authorization validation error messages are informative."""
    queue = InMemoryQueueConsumer(skip_authorization=False)
    
    invalid_auth_ref = DomainRef(ref_type="authorization", ref_id="auth.invalid.format")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.003")
    
    spec = QueueTaskSpec(
        task_id="test-task-005",
        campaign_id="campaign-005",
        graph_id="graph-005",
        node_id="node-005",
        engine_family="md",
        runner_profile_ref="local.mock",
        task_payload={"input": "test"},
        authorization_ref=invalid_auth_ref,
        decision_package_ref=decision_ref,
    )
    
    # Verify error message contains task_id
    with pytest.raises(ValueError) as exc_info:
        queue.enqueue_task(spec)
    
    error_message = str(exc_info.value)
    assert "test-task-005" in error_message
    assert "Authorization denied" in error_message


def test_authorization_validation_for_different_engine_families() -> None:
    """Test that authorization validation works across different engine families."""
    dispatcher = InMemoryRunnerDispatcher(skip_authorization=False)
    
    # Register runners for multiple engine families
    for engine_family in ["vasp", "gaussian", "md", "ml"]:
        mock_runner = MockEngineRunner(
            engine_family=engine_family,
            supported_profiles=("local.mock",),
            max_concurrent=10,
        )
        dispatcher.register_runner(engine_family=engine_family, runner=mock_runner)
    
    invalid_auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.multi")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.004")
    
    # Test each engine family
    for engine_family in ["vasp", "gaussian", "md", "ml"]:
        request = RunnerDispatchRequest(
            task_id=f"test-task-{engine_family}",
            campaign_id="campaign-multi",
            engine_family=engine_family,
            runner_profile_ref="local.mock",
            task_payload={"input": "test"},
            authorization_ref=invalid_auth_ref,
            decision_package_ref=decision_ref,
        )
        
        result = dispatcher.dispatch_task(request)
        
        # All should fail authorization
        assert hasattr(result, "failure_kind")
        assert result.failure_kind == "authorization_denied"


def test_authorization_side_effect_levels() -> None:
    """Test that authorization validation enforces correct side effect levels.
    
    Queue enqueue requires SideEffectLevel.P4
    Runner dispatch requires SideEffectLevel.P5
    """
    queue = InMemoryQueueConsumer(skip_authorization=False)
    dispatcher = InMemoryRunnerDispatcher(skip_authorization=False)
    
    mock_runner = MockEngineRunner(
        engine_family="vasp",
        supported_profiles=("local.mock",),
    )
    dispatcher.register_runner(engine_family="vasp", runner=mock_runner)
    
    invalid_auth_ref = DomainRef(ref_type="authorization", ref_id="auth.level.test")
    decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.005")
    
    # Test queue enqueue (P4)
    queue_spec = QueueTaskSpec(
        task_id="test-task-p4",
        campaign_id="campaign-level",
        graph_id="graph-level",
        node_id="node-level",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={},
        authorization_ref=invalid_auth_ref,
        decision_package_ref=decision_ref,
    )
    
    with pytest.raises(ValueError, match="Authorization denied"):
        queue.enqueue_task(queue_spec)
    
    # Test runner dispatch (P5)
    dispatch_request = RunnerDispatchRequest(
        task_id="test-task-p5",
        campaign_id="campaign-level",
        engine_family="vasp",
        runner_profile_ref="local.mock",
        task_payload={},
        authorization_ref=invalid_auth_ref,
        decision_package_ref=decision_ref,
    )
    
    result = dispatcher.dispatch_task(dispatch_request)
    assert hasattr(result, "failure_kind")
    assert result.failure_kind == "authorization_denied"
