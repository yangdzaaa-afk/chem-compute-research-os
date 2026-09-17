"""Integration tests for PostgreSQL-backed queue consumer and runner registry.

These tests verify that the persistent implementations satisfy the queue consumer
and runner dispatcher protocols, and can be used in place of in-memory implementations.

NOTE: These tests require PostgreSQL to be available. They are skipped if psycopg2
is not installed or if the test database is not configured.
"""

from __future__ import annotations

import pytest

from chem_compute_core.contracts import DomainRef, RunnerQueueState
from chem_compute_core.queue_consumer import (
    QueueTaskPriority,
    QueueTaskSpec,
    QueueTaskState,
)
from chem_compute_core.runner_dispatcher import RunnerDispatchRequest
from chem_compute_core.test_authorization_helpers import setup_test_authorization

# Try to import PostgreSQL implementations
try:
    from chem_compute_core.postgresql_queue_consumer import (
        PostgresqlQueueConsumer,
        PSYCOPG2_AVAILABLE,
    )
    from chem_compute_core.postgresql_runner_registry import PostgresqlRunnerRegistry
    from chem_compute_core.metadata_store import (
        MetadataStoreProfile,
        MetadataStoreBackend,
    )
    from chem_compute_core.contracts import SecretRef
    POSTGRESQL_AVAILABLE = PSYCOPG2_AVAILABLE
except ImportError:
    POSTGRESQL_AVAILABLE = False

from chem_compute_core.in_memory_queue_consumer import InMemoryQueueConsumer
from chem_compute_core.in_memory_runner_dispatcher import (
    InMemoryRunnerDispatcher,
    MockEngineRunner,
)


@pytest.mark.skipif(
    not POSTGRESQL_AVAILABLE,
    reason="PostgreSQL implementation requires psycopg2 and test database"
)
class TestPostgresqlQueueConsumerIntegration:
    """Integration tests for PostgreSQL queue consumer.
    
    These tests verify that PostgresqlQueueConsumer implements the QueueConsumerPort
    protocol correctly and can be used as a drop-in replacement for InMemoryQueueConsumer.
    
    NOTE: These tests are currently skipped because they require:
    1. PostgreSQL server running and accessible
    2. Test database configured with proper credentials
    3. Authorization to create schemas and tables
    
    To enable these tests in the future:
    - Set up a test PostgreSQL instance (e.g., via Docker)
    - Configure test database credentials via environment variables
    - Create a test metadata store profile fixture
    """

    @pytest.fixture
    def test_profile(self) -> MetadataStoreProfile:
        """Create a test metadata store profile for PostgreSQL.
        
        This fixture would need to be implemented with actual test database
        credentials from environment variables or test configuration.
        """
        pytest.skip("Test database profile not configured")
        
        # Example profile structure (would need real credentials):
        return MetadataStoreProfile(
            profile_id="test.postgresql.queue",
            backend=MetadataStoreBackend.POSTGRESQL,
            database_uri="postgresql://localhost:5432/chem_compute_test",
            authorization_ref="auth.test.postgresql",
            target_environment="test",
            local_only=False,
            shared_infrastructure_allowed=False,
            persistent_write_scope="postgresql_schema_only",
            schema_name="test_queue",
            username_secret_ref=SecretRef(env_var="CHEM_COMPUTE_TEST_DB_USER"),
            password_secret_ref=SecretRef(env_var="CHEM_COMPUTE_TEST_DB_PASSWORD"),
            ssl_mode="disable",
        )

    def test_postgresql_queue_consumer_protocol_compliance(
        self,
        test_profile: MetadataStoreProfile,
    ) -> None:
        """Test that PostgresqlQueueConsumer implements QueueConsumerPort."""
        queue = PostgresqlQueueConsumer(profile=test_profile)
        
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
        decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
        
        # Test enqueue
        spec = QueueTaskSpec(
            task_id="test-task-001",
            campaign_id="campaign-001",
            graph_id="graph-001",
            node_id="node-001",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"input": "test"},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
        
        record = queue.enqueue_task(spec)
        assert record.spec.task_id == "test-task-001"
        assert record.state == QueueTaskState.READY
        
        # Test get_ready_tasks
        ready_tasks = queue.get_ready_tasks(limit=10)
        assert len(ready_tasks) >= 1
        assert ready_tasks[0].spec.task_id == "test-task-001"
        
        # Test metrics
        metrics = queue.get_metrics()
        assert metrics.ready_count >= 1


@pytest.mark.skipif(
    not POSTGRESQL_AVAILABLE,
    reason="PostgreSQL implementation requires psycopg2 and test database"
)
class TestPostgresqlRunnerRegistryIntegration:
    """Integration tests for PostgreSQL runner registry.
    
    These tests verify that PostgresqlRunnerRegistry implements the RunnerDispatcherPort
    protocol correctly and can be used as a drop-in replacement for InMemoryRunnerDispatcher.
    """

    @pytest.fixture
    def test_profile(self) -> MetadataStoreProfile:
        """Create a test metadata store profile for PostgreSQL."""
        pytest.skip("Test database profile not configured")
        
        return MetadataStoreProfile(
            profile_id="test.postgresql.runner",
            backend=MetadataStoreBackend.POSTGRESQL,
            database_uri="postgresql://localhost:5432/chem_compute_test",
            authorization_ref="auth.test.postgresql",
            target_environment="test",
            local_only=False,
            shared_infrastructure_allowed=False,
            persistent_write_scope="postgresql_schema_only",
            schema_name="test_runner",
            username_secret_ref=SecretRef(env_var="CHEM_COMPUTE_TEST_DB_USER"),
            password_secret_ref=SecretRef(env_var="CHEM_COMPUTE_TEST_DB_PASSWORD"),
            ssl_mode="disable",
        )

    def test_postgresql_runner_registry_protocol_compliance(
        self,
        test_profile: MetadataStoreProfile,
    ) -> None:
        """Test that PostgresqlRunnerRegistry implements RunnerDispatcherPort."""
        registry = PostgresqlRunnerRegistry(profile=test_profile)
        
        # Register a mock runner
        mock_runner = MockEngineRunner(
            engine_family="vasp",
            supported_profiles=("local.mock",),
            max_concurrent=10,
        )
        registry.register_runner(
            runner_id="runner-001",
            engine_family="vasp",
            runner=mock_runner,
        )
        
        # Test get_capabilities
        capabilities = registry.get_capabilities(engine_family="vasp")
        assert len(capabilities) >= 1
        assert capabilities[0].engine_family == "vasp"
        
        # Test dispatch_task
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
        decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
        
        request = RunnerDispatchRequest(
            task_id="test-task-001",
            campaign_id="campaign-001",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"input": "test"},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
        
        result = registry.dispatch_task(request)
        # Result should be either receipt or failure
        assert hasattr(result, "task_id")
        assert result.task_id == "test-task-001"


class TestInMemoryImplementationsBaseline:
    """Baseline tests using in-memory implementations.
    
    These tests verify the in-memory implementations work correctly and serve
    as a reference for the expected behavior of persistent implementations.
    """

    def test_in_memory_queue_consumer_basic_workflow(self) -> None:
        """Test basic queue consumer workflow with in-memory implementation."""
        # Set up test authorization ticket
        setup_test_authorization("auth.test.001")
        
        queue = InMemoryQueueConsumer()
        
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
        decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
        
        # Enqueue task
        spec = QueueTaskSpec(
            task_id="test-task-001",
            campaign_id="campaign-001",
            graph_id="graph-001",
            node_id="node-001",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"input": "test"},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
        
        record = queue.enqueue_task(spec)
        assert record.spec.task_id == "test-task-001"
        assert record.state == QueueTaskState.READY
        
        # Get ready tasks
        ready_tasks = queue.get_ready_tasks(limit=10)
        assert len(ready_tasks) == 1
        assert ready_tasks[0].spec.task_id == "test-task-001"
        
        # Mark dispatched
        dispatched = queue.mark_dispatched(
            task_id="test-task-001",
            run_id="run-001",
            runner_profile_ref="local.mock",
        )
        assert dispatched.state == QueueTaskState.DISPATCHED
        
        # Update to running
        running = queue.update_runner_state(
            task_id="test-task-001",
            runner_state=RunnerQueueState.RUNNING,
        )
        assert running.state == QueueTaskState.RUNNING
        
        # Mark completed
        completed = queue.mark_completed(
            task_id="test-task-001",
            evidence_refs=("evidence-001",),
        )
        assert completed.state == QueueTaskState.COMPLETED
        assert completed.produced_evidence_refs == ("evidence-001",)
        
        # Get metrics
        metrics = queue.get_metrics()
        assert metrics.completed_count == 1

    def test_in_memory_runner_dispatcher_basic_workflow(self) -> None:
        """Test basic runner dispatcher workflow with in-memory implementation."""
        dispatcher = InMemoryRunnerDispatcher()
        
        # Register mock runner
        mock_runner = MockEngineRunner(
            engine_family="vasp",
            supported_profiles=("local.mock",),
            max_concurrent=10,
        )
        dispatcher.register_runner(engine_family="vasp", runner=mock_runner)
        
        # Get capabilities
        capabilities = dispatcher.get_capabilities(engine_family="vasp")
        assert len(capabilities) == 1
        assert capabilities[0].engine_family == "vasp"
        assert capabilities[0].available_capacity > 0
        
        # Dispatch task
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
        decision_ref = DomainRef(ref_type="research_decision", ref_id="decision.test.001")
        
        request = RunnerDispatchRequest(
            task_id="test-task-001",
            campaign_id="campaign-001",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"input": "test"},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
        
        result = dispatcher.dispatch_task(request)
        
        # Should get receipt (not failure)
        assert hasattr(result, "run_id")
        assert result.task_id == "test-task-001"
        
        # Advance runner state
        mock_runner.advance_to_running(result.run_id)
        mock_runner.advance_to_completed(result.run_id)
        
        # Get status
        status = dispatcher.get_runner_status(run_id=result.run_id)
        assert status.state == RunnerQueueState.COMPLETED
        
        # Collect artifacts
        artifacts = dispatcher.collect_artifacts(run_id=result.run_id)
        assert len(artifacts) > 0


class TestQueueConsumerDependencyManagement:
    """Test dependency management across both implementations."""

    def test_dependency_resolution_in_memory(self) -> None:
        """Test that dependent tasks become ready when dependencies complete."""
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
        
        # B should appear in ready tasks
        ready_after = queue.get_ready_tasks(limit=10)
        assert len(ready_after) == 1
        assert ready_after[0].spec.task_id == "task-b"
