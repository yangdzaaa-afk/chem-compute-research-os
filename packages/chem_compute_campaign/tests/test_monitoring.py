"""Tests for Campaign queue monitoring and metrics collection."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from chem_compute_campaign.monitoring import (
    MetricsCollector,
    QueueMetricsSnapshot,
    create_metrics_collector,
)
from chem_compute_campaign.task_graph import (
    CampaignDagNodeState,
    CampaignDagSchedule,
    CampaignDagScheduledNode,
    CampaignDagScheduleStatus,
)
from pydantic import ValidationError

from chem_compute_core import (
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueConsumerMetrics,
    QueueTaskSpec,
)


@pytest.fixture
def mock_queue_consumer() -> InMemoryQueueConsumer:
    """Create a mock queue consumer."""
    return InMemoryQueueConsumer()


@pytest.fixture
def mock_runner_dispatcher() -> InMemoryRunnerDispatcher:
    """Create a mock runner dispatcher."""
    return InMemoryRunnerDispatcher()


@pytest.fixture
def metrics_collector(
    mock_queue_consumer: InMemoryQueueConsumer,
    mock_runner_dispatcher: InMemoryRunnerDispatcher,
) -> MetricsCollector:
    """Create a metrics collector."""
    return create_metrics_collector(
        queue_consumer=mock_queue_consumer,
        runner_dispatcher=mock_runner_dispatcher,
        history_retention_seconds=3600,
    )


def test_queue_metrics_snapshot_immutable() -> None:
    """Test that queue metrics snapshot is immutable."""
    snapshot = QueueMetricsSnapshot(
        pending_count=5,
        ready_count=3,
        dispatched_count=2,
        running_count=1,
        completed_count=10,
        failed_count=2,
        blocked_count=0,
        tasks_completed_per_minute=1.5,
        tasks_failed_per_minute=0.1,
        oldest_pending_age_seconds=None,
        average_dispatch_latency_seconds=None,
        average_execution_time_seconds=None,
    )

    with pytest.raises(ValidationError, match="frozen_instance"):
        snapshot.pending_count = 10  # type: ignore


def test_collect_queue_metrics_empty_queue(
    metrics_collector: MetricsCollector,
) -> None:
    """Test collecting metrics from empty queue."""
    snapshot = metrics_collector.collect_queue_metrics()

    assert snapshot.pending_count == 0
    assert snapshot.ready_count == 0
    assert snapshot.dispatched_count == 0
    assert snapshot.running_count == 0
    assert snapshot.completed_count == 0
    assert snapshot.failed_count == 0
    assert snapshot.blocked_count == 0
    assert snapshot.oldest_pending_age_seconds is None


def test_queue_throughput_uses_observed_count_changes(metrics_collector):
    def metrics(completed, failed, observed_at):
        return QueueConsumerMetrics(
            pending_count=0,
            ready_count=0,
            dispatched_count=0,
            running_count=0,
            completed_count=completed,
            failed_count=failed,
            blocked_count=0,
            observed_at=observed_at,
        )

    now = datetime.now(UTC)
    values = iter(
        [
            metrics(10, 2, now),
            metrics(14, 4, now + timedelta(minutes=2)),
            metrics(0, 0, now + timedelta(minutes=3)),
        ]
    )
    metrics_collector._queue = SimpleNamespace(get_metrics=lambda: next(values))
    first = metrics_collector.collect_queue_metrics()
    assert first.tasks_completed_per_minute == 0
    assert first.tasks_failed_per_minute == 0
    second = metrics_collector.collect_queue_metrics()
    assert second.tasks_completed_per_minute == 2
    assert second.tasks_failed_per_minute == 1
    reset = metrics_collector.collect_queue_metrics()
    assert reset.tasks_completed_per_minute == 0
    assert reset.tasks_failed_per_minute == 0


def test_collect_queue_metrics_with_tasks(
    mock_queue_consumer: InMemoryQueueConsumer,
    metrics_collector: MetricsCollector,
) -> None:
    """Test collecting metrics from queue with tasks."""
    # Enqueue some tasks
    for i in range(5):
        mock_queue_consumer.enqueue_task(
            QueueTaskSpec(
                task_id=f"task_{i}",
                campaign_id="campaign_001",
                graph_id="graph_001",
                node_id=f"node_{i}",
                engine_family="vasp",
                runner_profile_ref="local.mock",
                task_payload={"index": i},
                depends_on_task_ids=(),
                authorization_ref={"ref_id": "auth_001", "ref_type": "test.authorization"},
                decision_package_ref={"ref_id": "decision_001", "ref_type": "test.decision"},
            )
        )

    snapshot = metrics_collector.collect_queue_metrics()

    assert snapshot.ready_count == 5  # All tasks ready (no dependencies)
    assert snapshot.pending_count == 0
    assert snapshot.completed_count == 0


def test_collect_runner_health_no_runners(
    metrics_collector: MetricsCollector,
) -> None:
    """Test collecting runner health when no runners registered."""
    snapshot = metrics_collector.collect_runner_health()

    assert snapshot.total_runners == 0
    assert snapshot.healthy_runners == 0
    assert snapshot.total_capacity == 0
    assert snapshot.utilization_percent == 0.0


def test_collect_runner_health_with_runners(
    mock_runner_dispatcher: InMemoryRunnerDispatcher,
    metrics_collector: MetricsCollector,
) -> None:
    """Test collecting runner health with registered runners."""
    # Register some runners
    mock_runner = MockEngineRunner(engine_family="vasp", max_concurrent=5)
    mock_runner_dispatcher.register_runner(
        runner=mock_runner,
        engine_family="vasp",
    )

    mock_runner_2 = MockEngineRunner(engine_family="gaussian", max_concurrent=3)
    mock_runner_dispatcher.register_runner(
        runner=mock_runner_2,
        engine_family="gaussian",
    )

    snapshot = metrics_collector.collect_runner_health()

    assert snapshot.total_runners == 2
    assert snapshot.healthy_runners == 2
    assert snapshot.total_capacity == 8  # 5 + 3
    assert snapshot.available_capacity == 8
    assert snapshot.utilization_percent == 0.0


def test_collect_runner_health_by_engine_family(
    metrics_collector: MetricsCollector,
) -> None:
    """Test collecting runner health broken down by engine family."""
    # The real in-memory dispatcher has one runner per family. Use a protocol
    # fixture to exercise aggregation of multiple advertised remote runners.
    capabilities = {
        "vasp": tuple(
            MockEngineRunner("vasp", max_concurrent=5).get_capabilities() for _ in range(3)
        ),
        "gaussian": tuple(
            MockEngineRunner("gaussian", max_concurrent=3).get_capabilities() for _ in range(2)
        ),
    }
    metrics_collector._dispatcher = SimpleNamespace(
        get_capabilities=lambda *, engine_family: capabilities.get(engine_family, ())
    )

    snapshot = metrics_collector.collect_runner_health()

    assert snapshot.total_runners == 5
    assert snapshot.total_capacity == 21  # 3*5 + 2*3

    # Check by_engine_family
    assert "vasp" in snapshot.by_engine_family
    assert snapshot.by_engine_family["vasp"]["total_runners"] == 3
    assert snapshot.by_engine_family["vasp"]["total_capacity"] == 15

    assert "gaussian" in snapshot.by_engine_family
    assert snapshot.by_engine_family["gaussian"]["total_runners"] == 2
    assert snapshot.by_engine_family["gaussian"]["total_capacity"] == 6


def test_collect_campaign_progress_empty_schedule() -> None:
    """Test collecting campaign progress for empty schedule."""
    from pydantic import ValidationError

    with pytest.raises(ValidationError, match="at least 1 item"):
        CampaignDagSchedule(
            schedule_id="schedule_001",
            graph_id="graph_001",
            nodes=(),
            execution_order=(),
            status=CampaignDagScheduleStatus.PENDING,
        )


def test_collect_campaign_progress_with_tasks() -> None:
    """Test collecting campaign progress with tasks."""
    # Create schedule with tasks
    nodes = (
        CampaignDagScheduledNode(
            node_id="task_001",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_001",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.COMPLETED,
        ),
        CampaignDagScheduledNode(
            node_id="task_002",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_002",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.RUNNING,
        ),
        CampaignDagScheduledNode(
            node_id="task_003",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_003",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.PENDING,
        ),
        CampaignDagScheduledNode(
            node_id="task_004",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_004",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.FAILED,
        ),
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_001",
        graph_id="graph_001",
        nodes=nodes,
        execution_order=("task_001", "task_002", "task_003", "task_004"),
        status=CampaignDagScheduleStatus.RUNNING,
    )

    collector = create_metrics_collector(
        queue_consumer=InMemoryQueueConsumer(),
        runner_dispatcher=InMemoryRunnerDispatcher(),
    )

    snapshot = collector.collect_campaign_progress(
        campaign_id="campaign_001",
        graph_id="graph_001",
        schedule=schedule,
    )

    assert snapshot.total_tasks == 4
    assert snapshot.completed_tasks == 1
    assert snapshot.running_tasks == 1
    assert snapshot.failed_tasks == 1
    assert snapshot.pending_tasks == 1
    assert snapshot.completion_percent == 25.0
    assert snapshot.schedule_status == "running"


def test_detect_bottlenecks_dependency_blocked() -> None:
    """Test detecting dependency-blocked bottleneck."""
    # Create schedule where most tasks are blocked
    nodes = tuple(
        CampaignDagScheduledNode(
            node_id=f"task_{i:03d}",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id=f"task_{i:03d}",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.PENDING,
        )
        for i in range(10)
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_001",
        graph_id="graph_001",
        nodes=nodes,
        execution_order=tuple(f"task_{i:03d}" for i in range(10)),
        status=CampaignDagScheduleStatus.RUNNING,
    )

    collector = create_metrics_collector(
        queue_consumer=InMemoryQueueConsumer(),
        runner_dispatcher=InMemoryRunnerDispatcher(),
    )

    bottlenecks = collector.detect_bottlenecks(schedule=schedule)

    assert len(bottlenecks) > 0
    # Should detect dependency_blocked bottleneck
    assert any(b["type"] == "dependency_blocked" for b in bottlenecks)


def test_get_metrics_summary(
    mock_queue_consumer: InMemoryQueueConsumer,
    mock_runner_dispatcher: InMemoryRunnerDispatcher,
    metrics_collector: MetricsCollector,
) -> None:
    """Test getting comprehensive metrics summary."""
    # Add some tasks
    mock_queue_consumer.enqueue_task(
        QueueTaskSpec(
            task_id="task_001",
            campaign_id="campaign_001",
            graph_id="graph_001",
            node_id="node_001",
            engine_family="vasp",
            runner_profile_ref="local.mock",
            task_payload={"test": "data"},
            depends_on_task_ids=(),
            authorization_ref={"ref_id": "auth_001", "ref_type": "test.authorization"},
            decision_package_ref={"ref_id": "decision_001", "ref_type": "test.decision"},
        )
    )

    # Register a runner
    runner = MockEngineRunner(engine_family="vasp", max_concurrent=5)
    mock_runner_dispatcher.register_runner(
        runner=runner,
        engine_family="vasp",
    )

    summary = metrics_collector.get_metrics_summary()

    assert "queue" in summary
    assert "runners" in summary
    assert "timestamp" in summary

    # Check queue metrics
    assert summary["queue"]["depth"]["ready"] == 1
    assert summary["queue"]["depth"]["completed"] == 0

    # Check runner metrics
    assert summary["runners"]["health"]["total"] == 1
    assert summary["runners"]["health"]["healthy"] == 1
    assert summary["runners"]["capacity"]["total"] == 5


def test_metrics_history_retention(
    metrics_collector: MetricsCollector,
) -> None:
    """Test that metrics history is retained and cleaned up."""
    # Collect multiple snapshots
    for _ in range(5):
        metrics_collector.collect_queue_metrics()
        metrics_collector.collect_runner_health()

    # Check history exists
    assert len(metrics_collector._queue_history) == 5
    assert len(metrics_collector._runner_history) == 5

    # Cleanup should preserve recent snapshots
    metrics_collector._cleanup_old_snapshots()
    assert len(metrics_collector._queue_history) == 5
    assert len(metrics_collector._runner_history) == 5


def test_runner_health_utilization_calculation(
    mock_runner_dispatcher: InMemoryRunnerDispatcher,
    metrics_collector: MetricsCollector,
) -> None:
    """Test runner utilization percentage calculation."""
    # Register runner with capacity 10
    runner = MockEngineRunner(engine_family="vasp", max_concurrent=10)
    mock_runner_dispatcher.register_runner(
        runner=runner,
        engine_family="vasp",
    )

    snapshot = metrics_collector.collect_runner_health()

    # With no load, utilization should be 0
    assert snapshot.utilization_percent == 0.0
    assert snapshot.available_capacity == 10
    assert snapshot.current_load == 0


def test_campaign_progress_estimation() -> None:
    """Test campaign progress time estimation."""
    nodes = []
    # 3 completed tasks
    for i in range(3):
        nodes.append(
            CampaignDagScheduledNode(
                node_id=f"completed_{i}",
                engine_family="vasp",
                owner_package="chem_compute_vasp",
                node_type="single_point",
                task_ref_id=f"completed_{i}",
                task_ref_type="vasp.single_point",
                state=CampaignDagNodeState.COMPLETED,
            )
        )
    # 6 pending tasks
    for i in range(6):
        nodes.append(
            CampaignDagScheduledNode(
                node_id=f"pending_{i}",
                engine_family="vasp",
                owner_package="chem_compute_vasp",
                node_type="single_point",
                task_ref_id=f"pending_{i}",
                task_ref_type="vasp.single_point",
                state=CampaignDagNodeState.PENDING,
            )
        )

    execution_order = tuple(f"completed_{i}" for i in range(3)) + tuple(
        f"pending_{i}" for i in range(6)
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_001",
        graph_id="graph_001",
        nodes=tuple(nodes),
        execution_order=execution_order,
        status=CampaignDagScheduleStatus.RUNNING,
    )

    collector = create_metrics_collector(
        queue_consumer=InMemoryQueueConsumer(),
        runner_dispatcher=InMemoryRunnerDispatcher(),
    )

    snapshot = collector.collect_campaign_progress(
        campaign_id="campaign_001",
        graph_id="graph_001",
        schedule=schedule,
    )

    # Should have basic progress metrics
    assert snapshot.completion_percent > 0
    assert snapshot.completed_tasks == 3
    assert snapshot.pending_tasks == 6
