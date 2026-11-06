"""Real PostgreSQL integration tests for Campaign Queue.

This test module runs against a real PostgreSQL instance to verify that
PostgreSQL-backed queue consumer and runner registry implementations work correctly.

Prerequisites:
- PostgreSQL running on localhost:5432
- Database 'chem_compute' exists
- User 'postgres' with trust authentication
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any

import psycopg2
import pytest

from chem_compute_core.authorization import (
    AuthorizationDecisionEvaluationModel,
    SideEffectLevel,
    _build_authorization_evidence_receipt_from_gate,
)
from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, RunnerQueueState, SecretRef, SecretScope
from chem_compute_core.metadata_store import (
    MetadataStoreBackend,
    MetadataStoreProfile,
    StoragePlane,
)
from chem_compute_core.postgresql_queue_consumer import PostgresqlQueueConsumer
from chem_compute_core.postgresql_runner_registry import PostgresqlRunnerRegistry
from chem_compute_core.queue_consumer import (
    QueueTaskPriority,
    QueueTaskSpec,
    QueueTaskState,
)
from chem_compute_core.runner_dispatcher import RunnerDispatchRequest
from chem_compute_core.test_authorization_helpers import (
    create_test_authorization_ticket,
    setup_test_authorization,
)

# Check PostgreSQL availability
try:
    conn = psycopg2.connect(
        host="localhost",
        port=5432,
        user=os.environ.get("CHEM_COMPUTE_TEST_DB_USER", "postgres"),
        password=os.environ.get("CHEM_COMPUTE_TEST_DB_PASSWORD", ""),
        database="chem_compute",
        connect_timeout=3,
    )
    conn.close()
    POSTGRESQL_AVAILABLE = True
except Exception:
    POSTGRESQL_AVAILABLE = False


def _mock_authorization_evaluation(*args: Any, **kwargs: Any) -> AuthorizationDecisionEvaluationModel:
    """Mock authorization evaluation that always passes for tests."""
    gate = GateResult(
        gate_id="test.gate.001",
        status=GateStatus.PASS,
        message="Test authorization passed",
        blockers=[],
    )
    
    # Use the proper receipt building function to ensure correct SHA256
    receipt = _build_authorization_evidence_receipt_from_gate(
        authorization_ticket_ref=None,
        approval_decision_ref=None,
        side_effect_level=None,
        action=kwargs.get("action", "queue.enqueue"),
        target_environment=kwargs.get("target_environment", "test"),
        operator=kwargs.get("operator", "test_operator"),
        purpose=kwargs.get("purpose", "test purpose"),
        authoritative_refs=kwargs.get("authoritative_refs", []),
        runner_profile_ref=kwargs.get("runner_profile_ref"),
        command=kwargs.get("command"),
        requested_resources=kwargs.get("requested_resources"),
        gate=gate,
        created_at=datetime.now(UTC),
    )
    
    return AuthorizationDecisionEvaluationModel(gate=gate, receipt=receipt)


@pytest.mark.skipif(
    not POSTGRESQL_AVAILABLE,
    reason="PostgreSQL not available on localhost:5432",
)
class TestRealPostgresqlIntegration:
    """Real PostgreSQL integration tests for queue and runner."""

    @pytest.fixture(autouse=True)
    def mock_authorization(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Mock authorization evaluation to always pass for tests."""
        monkeypatch.setattr(
            "chem_compute_core.postgresql_queue_consumer.evaluate_authorization_ticket_for_side_effect",
            _mock_authorization_evaluation,
        )

    @pytest.fixture
    def test_schema(self) -> str:
        """Generate unique test schema name."""
        timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S_%f")
        return f"test_campaign_queue_{timestamp}"

    @pytest.fixture
    def test_profile(self, test_schema: str) -> MetadataStoreProfile:
        """Create test metadata store profile for PostgreSQL."""
        # Set environment variables for SecretRef
        os.environ.setdefault("CHEM_COMPUTE_TEST_DB_USER", "postgres")
        os.environ.setdefault("CHEM_COMPUTE_TEST_DB_PASSWORD", "")

        return MetadataStoreProfile(
            profile_id="test.postgresql.queue.real",
            backend=MetadataStoreBackend.POSTGRESQL,
            database_uri="postgresql://localhost:5432/chem_compute",
            authorization_ref="auth.test.postgresql.real",
            target_environment="test",
            storage_plane=StoragePlane.POSTGRESQL,
            local_only=False,
            shared_infrastructure_allowed=False,
            persistent_write_scope="postgresql_schema_only",
            requested_side_effect_level=SideEffectLevel.P4,
            schema_name=test_schema,
            username_secret_ref=SecretRef(
                secret_id="test.postgres.user",
                env_var="CHEM_COMPUTE_TEST_DB_USER",
                scope=SecretScope.LOCAL_DEV,
                description="Test PostgreSQL username",
            ),
            password_secret_ref=SecretRef(
                secret_id="test.postgres.password",
                env_var="CHEM_COMPUTE_TEST_DB_PASSWORD",
                scope=SecretScope.LOCAL_DEV,
                description="Test PostgreSQL password",
            ),
            ssl_mode="disable",
        )

    @pytest.fixture
    def queue(self, test_profile: MetadataStoreProfile) -> PostgresqlQueueConsumer:
        """Create PostgreSQL queue consumer with test profile."""
        queue = PostgresqlQueueConsumer(profile=test_profile)
        yield queue
        # Cleanup: drop test schema after test
        # (PostgresqlQueueConsumer should handle schema creation)

    def test_postgresql_queue_enqueue_and_fetch(
        self,
        queue: PostgresqlQueueConsumer,
    ) -> None:
        """Test basic enqueue and fetch operations."""
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.001")
        decision_ref = DomainRef(
            ref_type="research_decision", ref_id="decision.test.001"
        )

        # Enqueue a task
        spec = QueueTaskSpec(
            task_id="pg-test-task-001",
            campaign_id="pg-campaign-001",
            graph_id="pg-graph-001",
            node_id="pg-node-001",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"input": "test_data"},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
            priority=QueueTaskPriority.NORMAL,
        )

        record = queue.enqueue_task(spec)

        # Verify record
        assert record.spec.task_id == "pg-test-task-001"
        assert record.state == QueueTaskState.READY
        assert record.spec.campaign_id == "pg-campaign-001"

        # Fetch ready tasks
        ready_tasks = queue.get_ready_tasks(limit=10)
        assert len(ready_tasks) == 1
        assert ready_tasks[0].spec.task_id == "pg-test-task-001"

    def test_postgresql_queue_state_transitions(
        self,
        queue: PostgresqlQueueConsumer,
    ) -> None:
        """Test task state transitions: READY -> DISPATCHED -> RUNNING -> COMPLETED."""
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.002")
        decision_ref = DomainRef(
            ref_type="research_decision", ref_id="decision.test.002"
        )

        # Enqueue task
        spec = QueueTaskSpec(
            task_id="pg-test-task-002",
            campaign_id="pg-campaign-002",
            graph_id="pg-graph-002",
            node_id="pg-node-002",
            engine_family="gaussian",
            runner_profile_ref="local.mock",
            task_payload={"calculation": "opt"},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )

        queue.enqueue_task(spec)

        # Mark as dispatched
        queue.mark_dispatched(
            task_id="pg-test-task-002",
            run_id="run-002",
            runner_profile_ref="local.mock",
        )

        # Update runner state to RUNNING
        queue.update_runner_state(
            task_id="pg-test-task-002",
            runner_state=RunnerQueueState.RUNNING,
        )

        # Mark as completed
        queue.mark_completed(
            task_id="pg-test-task-002",
            evidence_refs=("evidence.001", "evidence.002"),
        )

        # Verify final state (get_ready_tasks should not return completed tasks)
        ready_tasks = queue.get_ready_tasks(limit=10)
        completed_ids = [t.spec.task_id for t in ready_tasks]
        assert "pg-test-task-002" not in completed_ids

    def test_postgresql_queue_dependency_resolution(
        self,
        queue: PostgresqlQueueConsumer,
    ) -> None:
        """Test dependency resolution: dependent task waits for prerequisite."""
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.003")
        decision_ref = DomainRef(
            ref_type="research_decision", ref_id="decision.test.003"
        )

        # Enqueue prerequisite task
        prereq_spec = QueueTaskSpec(
            task_id="pg-test-task-prereq",
            campaign_id="pg-campaign-003",
            graph_id="pg-graph-003",
            node_id="pg-node-prereq",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
        )
        queue.enqueue_task(prereq_spec)

        # Enqueue dependent task
        dependent_spec = QueueTaskSpec(
            task_id="pg-test-task-dependent",
            campaign_id="pg-campaign-003",
            graph_id="pg-graph-003",
            node_id="pg-node-dependent",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={},
            authorization_ref=auth_ref,
            decision_package_ref=decision_ref,
            depends_on_task_ids=("pg-test-task-prereq",),
        )
        queue.enqueue_task(dependent_spec)

        # Get ready tasks - should only return prerequisite
        ready_tasks = queue.get_ready_tasks(limit=10)
        ready_ids = [t.spec.task_id for t in ready_tasks]
        assert "pg-test-task-prereq" in ready_ids
        assert "pg-test-task-dependent" not in ready_ids

        # Complete prerequisite
        queue.mark_dispatched(
            task_id="pg-test-task-prereq",
            run_id="run-prereq",
            runner_profile_ref="local.mock",
        )
        queue.update_runner_state(
            task_id="pg-test-task-prereq",
            runner_state=RunnerQueueState.RUNNING,
        )
        queue.mark_completed(
            task_id="pg-test-task-prereq",
            evidence_refs=("evidence.prereq",),
        )

        # Now dependent task should be ready
        ready_tasks = queue.get_ready_tasks(limit=10)
        ready_ids = [t.spec.task_id for t in ready_tasks]
        assert "pg-test-task-dependent" in ready_ids

    def test_postgresql_queue_metrics(
        self,
        queue: PostgresqlQueueConsumer,
    ) -> None:
        """Test queue metrics reporting."""
        auth_ref = DomainRef(ref_type="authorization", ref_id="auth.test.004")
        decision_ref = DomainRef(
            ref_type="research_decision", ref_id="decision.test.004"
        )

        # Enqueue multiple tasks
        for i in range(5):
            spec = QueueTaskSpec(
                task_id=f"pg-test-task-metrics-{i:03d}",
                campaign_id="pg-campaign-metrics",
                graph_id="pg-graph-metrics",
                node_id=f"pg-node-{i:03d}",
                engine_family="vasp",
                runner_profile_ref="local.mock",
                task_payload={},
                authorization_ref=auth_ref,
                decision_package_ref=decision_ref,
            )
            queue.enqueue_task(spec)

        # Get metrics
        metrics = queue.get_metrics()
        total_tasks = (
            metrics.pending_count
            + metrics.ready_count
            + metrics.dispatched_count
            + metrics.running_count
            + metrics.completed_count
            + metrics.failed_count
            + metrics.blocked_count
        )
        assert total_tasks >= 5
        assert metrics.ready_count >= 5


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
