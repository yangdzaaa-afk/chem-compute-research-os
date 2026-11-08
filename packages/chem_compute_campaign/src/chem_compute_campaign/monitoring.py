"""Monitoring and metrics collection for Campaign queue orchestration.

This module provides comprehensive monitoring capabilities including:
- Queue depth and latency metrics
- Runner health and capacity metrics
- Campaign progress tracking
- Performance bottleneck detection
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from chem_compute_core.queue_consumer import (
    QueueConsumerPort,
)
from chem_compute_core.runner_dispatcher import (
    RunnerDispatcherPort,
)
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_campaign.task_graph import CampaignDagSchedule


class QueueMetricsSnapshot(BaseModel):
    """Snapshot of queue metrics at a point in time."""

    model_config = ConfigDict(frozen=True)

    # Queue depth
    pending_count: int = Field(ge=0)
    ready_count: int = Field(ge=0)
    dispatched_count: int = Field(ge=0)
    running_count: int = Field(ge=0)
    completed_count: int = Field(ge=0)
    failed_count: int = Field(ge=0)
    blocked_count: int = Field(ge=0)

    # Latency
    oldest_pending_age_seconds: float | None = Field(ge=0)
    average_dispatch_latency_seconds: float | None = Field(ge=0)
    average_execution_time_seconds: float | None = Field(ge=0)

    # Throughput
    tasks_completed_per_minute: float = Field(ge=0)
    tasks_failed_per_minute: float = Field(ge=0)

    # Timestamp
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RunnerHealthSnapshot(BaseModel):
    """Snapshot of runner health metrics."""

    model_config = ConfigDict(frozen=True)

    # Runner counts
    total_runners: int = Field(ge=0)
    healthy_runners: int = Field(ge=0)
    unhealthy_runners: int = Field(ge=0)

    # Capacity
    total_capacity: int = Field(ge=0)
    available_capacity: int = Field(ge=0)
    current_load: int = Field(ge=0)
    utilization_percent: float = Field(ge=0, le=100)

    # Heartbeat
    stale_runners: int = Field(ge=0)
    average_heartbeat_age_seconds: float | None = Field(ge=0)

    # By engine family
    by_engine_family: dict[str, dict[str, Any]] = Field(default_factory=dict)

    # Timestamp
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class CampaignProgressSnapshot(BaseModel):
    """Snapshot of campaign execution progress."""

    model_config = ConfigDict(frozen=True)

    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)

    # Task progress
    total_tasks: int = Field(ge=0)
    completed_tasks: int = Field(ge=0)
    running_tasks: int = Field(ge=0)
    failed_tasks: int = Field(ge=0)
    pending_tasks: int = Field(ge=0)
    completion_percent: float = Field(ge=0, le=100)

    # Duration
    started_at: datetime | None = None
    elapsed_seconds: float | None = Field(ge=0)
    estimated_remaining_seconds: float | None = Field(ge=0)
    estimated_completion_at: datetime | None = None

    # Status
    schedule_status: str

    # Bottlenecks
    bottlenecks: tuple[dict[str, Any], ...] = Field(default_factory=tuple)

    # Timestamp
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class PerformanceBottleneck(BaseModel):
    """Detected performance bottleneck."""

    model_config = ConfigDict(frozen=True)

    bottleneck_type: str  # "dependency_blocked", "runner_capacity", "long_running_task"
    severity: str  # "low", "medium", "high", "critical"
    description: str
    affected_tasks: tuple[str, ...] = Field(default_factory=tuple)
    suggested_action: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class MetricsCollector:
    """Collects and aggregates monitoring metrics.

    This collector provides:
    - Real-time queue metrics
    - Runner health monitoring
    - Campaign progress tracking
    - Performance bottleneck detection
    - Historical metric snapshots
    """

    def __init__(
        self,
        *,
        queue_consumer: QueueConsumerPort,
        runner_dispatcher: RunnerDispatcherPort,
        history_retention_seconds: int = 3600,
        runner_stale_threshold_seconds: int = 300,
    ) -> None:
        """Initialize metrics collector.

        Args:
            queue_consumer: Queue consumer to monitor
            runner_dispatcher: Runner dispatcher to monitor
            history_retention_seconds: How long to keep historical snapshots
        """
        self._queue = queue_consumer
        self._dispatcher = runner_dispatcher
        self._retention = history_retention_seconds
        if runner_stale_threshold_seconds <= 0:
            raise ValueError("runner_stale_threshold_seconds_must_be_positive")
        self._runner_stale_threshold_seconds = runner_stale_threshold_seconds

        # Historical snapshots
        self._queue_history: list[QueueMetricsSnapshot] = []
        self._runner_history: list[RunnerHealthSnapshot] = []
        self._campaign_history: dict[str, list[CampaignProgressSnapshot]] = {}

    def collect_queue_metrics(self) -> QueueMetricsSnapshot:
        """Collect current queue metrics.

        Returns:
            Queue metrics snapshot
        """
        raw_metrics = self._queue.get_metrics()

        completed_rate = failed_rate = 0.0
        if self._queue_history:
            previous = self._queue_history[-1]
            elapsed = (raw_metrics.observed_at - previous.observed_at).total_seconds()
            # First samples, counter resets and non-increasing timestamps cannot
            # establish a rate. Never infer throughput from a historical total.
            if elapsed > 0 and (
                raw_metrics.completed_count >= previous.completed_count
                and raw_metrics.failed_count >= previous.failed_count
            ):
                completed_rate = (
                    (raw_metrics.completed_count - previous.completed_count) * 60 / elapsed
                )
                failed_rate = (raw_metrics.failed_count - previous.failed_count) * 60 / elapsed

        snapshot = QueueMetricsSnapshot(
            pending_count=raw_metrics.pending_count,
            ready_count=raw_metrics.ready_count,
            dispatched_count=raw_metrics.dispatched_count,
            running_count=raw_metrics.running_count,
            completed_count=raw_metrics.completed_count,
            failed_count=raw_metrics.failed_count,
            blocked_count=raw_metrics.blocked_count,
            oldest_pending_age_seconds=raw_metrics.oldest_pending_age_seconds,
            average_dispatch_latency_seconds=raw_metrics.average_dispatch_latency_seconds,
            average_execution_time_seconds=None,  # Would need historical data
            tasks_completed_per_minute=completed_rate,
            tasks_failed_per_minute=failed_rate,
            observed_at=raw_metrics.observed_at,
        )

        # Store in history
        self._queue_history.append(snapshot)
        self._cleanup_old_snapshots()

        return snapshot

    def collect_runner_health(
        self,
        *,
        engine_families: tuple[str, ...] | None = None,
    ) -> RunnerHealthSnapshot:
        """Collect current runner health metrics.

        Args:
            engine_families: Optional list of engine families to query

        Returns:
            Runner health snapshot
        """
        # Query capabilities for each engine family
        engine_families = engine_families or ("vasp", "gaussian", "md", "ml")

        total_runners = 0
        healthy_runners = 0
        total_capacity = 0
        available_capacity = 0
        current_load = 0
        heartbeat_ages: list[float] = []
        stale_runners = 0
        now = datetime.now(UTC)
        by_engine: dict[str, dict[str, Any]] = {}

        for engine_family in engine_families:
            try:
                capabilities = self._dispatcher.get_capabilities(engine_family=engine_family)

                family_total = len(capabilities)
                family_ages: list[float] = []
                for capability in capabilities:
                    observed_at = capability.observed_at
                    if observed_at.tzinfo is None:
                        observed_at = observed_at.replace(tzinfo=UTC)
                    age = max(0.0, (now - observed_at.astimezone(UTC)).total_seconds())
                    family_ages.append(age)
                    heartbeat_ages.append(age)
                    if age > self._runner_stale_threshold_seconds:
                        stale_runners += 1
                family_healthy = sum(
                    1
                    for cap, age in zip(capabilities, family_ages, strict=True)
                    if cap.healthy and age <= self._runner_stale_threshold_seconds
                )
                family_capacity = sum(cap.max_concurrent_runs for cap in capabilities)
                family_available = sum(cap.available_capacity for cap in capabilities)
                family_load = sum(cap.current_load for cap in capabilities)

                total_runners += family_total
                healthy_runners += family_healthy
                total_capacity += family_capacity
                available_capacity += family_available
                current_load += family_load

                by_engine[engine_family] = {
                    "total_runners": family_total,
                    "healthy_runners": family_healthy,
                    "total_capacity": family_capacity,
                    "available_capacity": family_available,
                    "current_load": family_load,
                    "utilization_percent": (
                        (family_load / family_capacity * 100) if family_capacity > 0 else 0.0
                    ),
                }
            except Exception:
                # Engine family not registered or error querying
                by_engine[engine_family] = {
                    "total_runners": 0,
                    "healthy_runners": 0,
                    "total_capacity": 0,
                    "available_capacity": 0,
                    "current_load": 0,
                    "utilization_percent": 0.0,
                }

        utilization = (current_load / total_capacity * 100) if total_capacity > 0 else 0.0

        snapshot = RunnerHealthSnapshot(
            total_runners=total_runners,
            healthy_runners=healthy_runners,
            unhealthy_runners=total_runners - healthy_runners,
            total_capacity=total_capacity,
            available_capacity=available_capacity,
            current_load=current_load,
            utilization_percent=utilization,
            stale_runners=stale_runners,
            average_heartbeat_age_seconds=(
                sum(heartbeat_ages) / len(heartbeat_ages) if heartbeat_ages else None
            ),
            by_engine_family=by_engine,
        )

        # Store in history
        self._runner_history.append(snapshot)
        self._cleanup_old_snapshots()

        return snapshot

    def collect_campaign_progress(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        schedule: CampaignDagSchedule,
    ) -> CampaignProgressSnapshot:
        """Collect campaign execution progress.

        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            schedule: Current DAG schedule

        Returns:
            Campaign progress snapshot
        """
        # Count tasks by state
        total_tasks = len(schedule.nodes)
        completed_tasks = sum(1 for node in schedule.nodes if node.state.value in ("completed",))
        running_tasks = sum(1 for node in schedule.nodes if node.state.value == "running")
        failed_tasks = sum(1 for node in schedule.nodes if node.state.value == "failed")
        pending_tasks = sum(1 for node in schedule.nodes if node.state.value == "pending")

        completion_percent = (completed_tasks / total_tasks * 100) if total_tasks > 0 else 0.0

        # Calculate duration (no scheduled_at field, use current time as estimate)
        now = datetime.now(UTC)
        started_at = None
        elapsed_seconds = None

        # Estimate remaining time (simple linear projection)
        estimated_remaining = None
        estimated_completion = None
        if elapsed_seconds and completed_tasks > 0 and pending_tasks > 0:
            avg_time_per_task = elapsed_seconds / completed_tasks
            estimated_remaining = avg_time_per_task * pending_tasks
            estimated_completion = now.timestamp() + estimated_remaining
            estimated_completion = datetime.fromtimestamp(estimated_completion, tz=UTC)

        # Detect bottlenecks
        bottlenecks = self._detect_bottlenecks(schedule)

        snapshot = CampaignProgressSnapshot(
            campaign_id=campaign_id,
            graph_id=graph_id,
            total_tasks=total_tasks,
            completed_tasks=completed_tasks,
            running_tasks=running_tasks,
            failed_tasks=failed_tasks,
            pending_tasks=pending_tasks,
            completion_percent=completion_percent,
            started_at=started_at,
            elapsed_seconds=elapsed_seconds,
            estimated_remaining_seconds=estimated_remaining,
            estimated_completion_at=estimated_completion,
            schedule_status=schedule.status.value,
            bottlenecks=bottlenecks,
        )

        # Store in history
        if campaign_id not in self._campaign_history:
            self._campaign_history[campaign_id] = []
        self._campaign_history[campaign_id].append(snapshot)
        self._cleanup_old_snapshots()

        return snapshot

    def detect_bottlenecks(
        self,
        *,
        schedule: CampaignDagSchedule,
    ) -> tuple[dict[str, Any], ...]:
        """Detect performance bottlenecks in campaign execution.

        Args:
            schedule: Current DAG schedule

        Returns:
            Tuple of detected bottlenecks
        """
        return self._detect_bottlenecks(schedule)

    def _detect_bottlenecks(
        self,
        schedule: CampaignDagSchedule,
    ) -> tuple[dict[str, Any], ...]:
        """Internal bottleneck detection."""
        bottlenecks: list[dict[str, Any]] = []

        # Check for dependency-blocked tasks
        blocked_count = sum(1 for node in schedule.nodes if node.state.value == "pending")
        if blocked_count > len(schedule.nodes) * 0.5:
            bottlenecks.append(
                {
                    "type": "dependency_blocked",
                    "severity": "high",
                    "description": f"{blocked_count} tasks blocked by dependencies",
                    "affected_count": blocked_count,
                }
            )

        # Check for long-running tasks (would need started_at timestamps)
        # Skipped for now since CampaignDagScheduledNode doesn't have started_at

        return tuple(bottlenecks)

    def get_metrics_summary(self) -> dict[str, Any]:
        """Get comprehensive metrics summary.

        Returns:
            Dictionary with all current metrics
        """
        queue_metrics = self.collect_queue_metrics()
        runner_health = self.collect_runner_health()

        return {
            "queue": {
                "depth": {
                    "pending": queue_metrics.pending_count,
                    "ready": queue_metrics.ready_count,
                    "running": queue_metrics.running_count,
                    "completed": queue_metrics.completed_count,
                    "failed": queue_metrics.failed_count,
                },
                "latency": {
                    "oldest_pending_age_seconds": queue_metrics.oldest_pending_age_seconds,
                },
                "throughput": {
                    "completed_per_minute": queue_metrics.tasks_completed_per_minute,
                    "failed_per_minute": queue_metrics.tasks_failed_per_minute,
                },
            },
            "runners": {
                "health": {
                    "total": runner_health.total_runners,
                    "healthy": runner_health.healthy_runners,
                    "unhealthy": runner_health.unhealthy_runners,
                },
                "capacity": {
                    "total": runner_health.total_capacity,
                    "available": runner_health.available_capacity,
                    "utilization_percent": runner_health.utilization_percent,
                },
                "by_engine_family": runner_health.by_engine_family,
            },
            "timestamp": datetime.now(UTC).isoformat(),
        }

    def _cleanup_old_snapshots(self) -> None:
        """Remove snapshots older than retention period."""
        cutoff = datetime.now(UTC).timestamp() - self._retention

        # Clean queue history
        self._queue_history = [s for s in self._queue_history if s.observed_at.timestamp() > cutoff]

        # Clean runner history
        self._runner_history = [
            s for s in self._runner_history if s.observed_at.timestamp() > cutoff
        ]

        # Clean campaign history
        for campaign_id in list(self._campaign_history.keys()):
            self._campaign_history[campaign_id] = [
                s for s in self._campaign_history[campaign_id] if s.observed_at.timestamp() > cutoff
            ]
            # Remove empty campaign histories
            if not self._campaign_history[campaign_id]:
                del self._campaign_history[campaign_id]


def create_metrics_collector(
    *,
    queue_consumer: QueueConsumerPort,
    runner_dispatcher: RunnerDispatcherPort,
    history_retention_seconds: int = 3600,
    runner_stale_threshold_seconds: int = 300,
) -> MetricsCollector:
    """Factory function to create a metrics collector.

    Args:
        queue_consumer: Queue consumer to monitor
        runner_dispatcher: Runner dispatcher to monitor
        history_retention_seconds: How long to keep historical snapshots (default 1 hour)

    Returns:
        Configured metrics collector

    Example:
        >>> from chem_compute_core import PostgresqlQueueConsumer, PostgresqlRunnerRegistry
        >>>
        >>> queue = PostgresqlQueueConsumer(profile=queue_profile)
        >>> registry = PostgresqlRunnerRegistry(profile=runner_profile)
        >>>
        >>> # Create metrics collector
        >>> metrics = create_metrics_collector(
        ...     queue_consumer=queue,
        ...     runner_dispatcher=registry,
        ...     history_retention_seconds=7200,  # 2 hours
        ... )
        >>>
        >>> # Collect metrics
        >>> queue_snapshot = metrics.collect_queue_metrics()
        >>> runner_snapshot = metrics.collect_runner_health()
        >>> summary = metrics.get_metrics_summary()
        >>>
        >>> print(f"Queue depth: {queue_snapshot.ready_count} ready tasks")
        >>> print(f"Runner utilization: {runner_snapshot.utilization_percent:.1f}%")
    """
    return MetricsCollector(
        queue_consumer=queue_consumer,
        runner_dispatcher=runner_dispatcher,
        history_retention_seconds=history_retention_seconds,
        runner_stale_threshold_seconds=runner_stale_threshold_seconds,
    )
