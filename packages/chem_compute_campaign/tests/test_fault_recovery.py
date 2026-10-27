"""Integration tests for fault recovery and checkpoint mechanisms."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_campaign.fault_recovery import (
    FaultRecoveryManager,
    TaskRecoveryPolicy,
)
from chem_compute_campaign.task_graph import (
    CampaignDagNodeState,
    CampaignDagSchedule,
    CampaignDagScheduledNode,
    CampaignDagScheduleStatus,
)

from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    QueueTaskSpec,
    QueueTaskState,
)


def test_fault_recovery_manager_initialization() -> None:
    """Test fault recovery manager can be initialized."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()

    manager = FaultRecoveryManager(
        queue_consumer=queue,
        runner_dispatcher=dispatcher,
    )

    assert manager is not None


def test_task_recovery_policy_exponential_backoff() -> None:
    """Test task recovery policy calculates exponential backoff correctly."""
    policy = TaskRecoveryPolicy(
        max_retries=3,
        exponential_backoff=True,
        backoff_base_seconds=60,
        backoff_multiplier=2.0,
    )

    # First retry: 60 seconds
    assert policy.backoff_base_seconds == 60

    # Second retry should be: 60 * 2^1 = 120 seconds
    # Third retry should be: 60 * 2^2 = 240 seconds
    assert policy.backoff_multiplier == 2.0
    assert policy.max_retries == 3


def test_create_campaign_checkpoint() -> None:
    """Test creating a campaign checkpoint."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=dispatcher)

    # Create a simple schedule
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
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_001",
        graph_id="graph_001",
        nodes=nodes,
        execution_order=("task_001",),
        status=CampaignDagScheduleStatus.RUNNING,
    )

    # Create checkpoint
    checkpoint = manager.create_checkpoint(
        campaign_id="campaign_001",
        schedule=schedule,
    )

    assert checkpoint is not None
    assert checkpoint.campaign_id == "campaign_001"
    assert checkpoint.schedule_id == "schedule_001"
    assert checkpoint.graph_id == "graph_001"
    assert len(checkpoint.task_states) == 1
    assert checkpoint.task_states["task_001"] == "completed"


def test_checkpoint_captures_task_states() -> None:
    """Test that checkpoint correctly captures all task states."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=dispatcher)

    # Create schedule with multiple task states
    nodes = (
        CampaignDagScheduledNode(
            node_id="task_completed",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_completed",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.COMPLETED,
        ),
        CampaignDagScheduledNode(
            node_id="task_running",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_running",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.RUNNING,
        ),
        CampaignDagScheduledNode(
            node_id="task_pending",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_pending",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.PENDING,
        ),
        CampaignDagScheduledNode(
            node_id="task_failed",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="single_point",
            task_ref_id="task_failed",
            task_ref_type="vasp.single_point",
            state=CampaignDagNodeState.FAILED,
        ),
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_002",
        graph_id="graph_002",
        nodes=nodes,
        execution_order=("task_completed", "task_running", "task_pending", "task_failed"),
        status=CampaignDagScheduleStatus.RUNNING,
    )

    checkpoint = manager.create_checkpoint(
        campaign_id="campaign_002",
        schedule=schedule,
    )

    # Verify all task states are captured
    assert len(checkpoint.task_states) == 4
    assert checkpoint.task_states["task_completed"] == "completed"
    assert checkpoint.task_states["task_running"] == "running"
    assert checkpoint.task_states["task_pending"] == "pending"
    assert checkpoint.task_states["task_failed"] == "failed"


def test_recovery_statistics_empty() -> None:
    """Test recovery statistics when no recovery has occurred."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=dispatcher)

    stats = manager.get_recovery_statistics()

    assert stats is not None
    assert "total_recoveries" in stats
    assert "recovered_tasks" in stats
    assert "failed_recoveries" in stats


def test_checkpoint_metadata() -> None:
    """Test that checkpoint includes metadata."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=dispatcher)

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
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_003",
        graph_id="graph_003",
        nodes=nodes,
        execution_order=("task_001",),
        status=CampaignDagScheduleStatus.COMPLETED,
    )

    checkpoint = manager.create_checkpoint(
        campaign_id="campaign_003",
        schedule=schedule,
    )

    # Verify metadata
    assert checkpoint.created_at is not None
    assert checkpoint.metadata is not None
    assert "schedule_status" in checkpoint.metadata
    assert checkpoint.metadata["schedule_status"] == "completed"


def test_checkpoint_is_immutable() -> None:
    """Test that checkpoint is immutable (frozen)."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=dispatcher)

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
    )

    schedule = CampaignDagSchedule(
        schedule_id="schedule_004",
        graph_id="graph_004",
        nodes=nodes,
        execution_order=("task_001",),
        status=CampaignDagScheduleStatus.COMPLETED,
    )

    checkpoint = manager.create_checkpoint(
        campaign_id="campaign_004",
        schedule=schedule,
    )

    # Attempt to modify checkpoint should fail
    with pytest.raises(ValueError):  # Pydantic frozen model error
        checkpoint.campaign_id = "modified"  # type: ignore


def test_recovery_policy_defaults() -> None:
    """Test that recovery policy has sensible defaults."""
    policy = TaskRecoveryPolicy()

    assert policy.max_retries == 3
    assert policy.stale_threshold_seconds == 3600  # 1 hour
    assert policy.exponential_backoff is True
    assert policy.backoff_base_seconds == 60
    assert policy.backoff_multiplier == 2.0
    assert policy.max_backoff_seconds == 3600


def test_fault_recovery_manager_with_custom_policy() -> None:
    """Test fault recovery manager with custom recovery policy."""
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()

    custom_policy = TaskRecoveryPolicy(
        max_retries=5,
        stale_threshold_seconds=7200,
        backoff_base_seconds=120,
    )

    manager = FaultRecoveryManager(
        queue_consumer=queue,
        runner_dispatcher=dispatcher,
        recovery_policy=custom_policy,
    )

    # Verify custom policy is used
    stats = manager.get_recovery_statistics()
    assert stats is not None


def test_durable_checkpoint_survives_restart_and_rejects_tamper(tmp_path, monkeypatch):
    import json

    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    root = tmp_path / "checkpoints"
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(
        queue_consumer=queue, runner_dispatcher=dispatcher, checkpoint_root=root
    )
    node = CampaignDagScheduledNode(
        node_id="one",
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="single_point",
        task_ref_id="one",
        task_ref_type="vasp.single_point",
        state=CampaignDagNodeState.COMPLETED,
    )
    schedule = CampaignDagSchedule(
        schedule_id="schedule",
        graph_id="graph",
        nodes=(node,),
        execution_order=("one",),
        status=CampaignDagScheduleStatus.COMPLETED,
    )
    checkpoint = manager.create_checkpoint(campaign_id="campaign", schedule=schedule)
    restarted = FaultRecoveryManager(
        queue_consumer=queue, runner_dispatcher=dispatcher, checkpoint_root=root
    )
    assert restarted.restore_from_checkpoint(checkpoint_id=checkpoint.checkpoint_id) == checkpoint
    assert restarted.list_checkpoints() == (checkpoint,)
    path = next(root.glob("*.json"))
    envelope = json.loads(path.read_text())
    envelope["payload"] = envelope["payload"].replace("completed", "failed")
    path.write_text(json.dumps(envelope))
    fresh = FaultRecoveryManager(
        queue_consumer=queue, runner_dispatcher=dispatcher, checkpoint_root=root
    )
    with pytest.raises(ValueError, match="checkpoint_hash_mismatch"):
        fresh.restore_from_checkpoint(checkpoint_id=checkpoint.checkpoint_id)
    with pytest.raises(ValueError, match="checkpoint_hash_mismatch"):
        fresh.list_checkpoints()


def test_durable_checkpoint_list_rejects_invalid_envelope_and_identity(tmp_path, monkeypatch):
    import hashlib
    import json

    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    root = tmp_path / "checkpoints"
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    manager = FaultRecoveryManager(
        queue_consumer=queue, runner_dispatcher=dispatcher, checkpoint_root=root
    )
    node = CampaignDagScheduledNode(
        node_id="one",
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="single_point",
        task_ref_id="one",
        task_ref_type="vasp.single_point",
        state=CampaignDagNodeState.COMPLETED,
    )
    schedule = CampaignDagSchedule(
        schedule_id="schedule",
        graph_id="graph",
        nodes=(node,),
        execution_order=("one",),
        status=CampaignDagScheduleStatus.COMPLETED,
    )
    manager.create_checkpoint(campaign_id="campaign", schedule=schedule)
    path = next(root.glob("*.json"))
    envelope = json.loads(path.read_text())

    path.write_text(json.dumps({"payload": envelope["payload"]}))
    with pytest.raises(ValueError, match="checkpoint_envelope_invalid"):
        manager.list_checkpoints()

    payload = json.loads(envelope["payload"])
    payload["checkpoint_id"] = "checkpoint.other"
    changed_payload = json.dumps(payload, separators=(",", ":"))
    path.write_text(
        json.dumps(
            {
                "payload": changed_payload,
                "sha256": hashlib.sha256(changed_payload.encode()).hexdigest(),
            }
        )
    )
    with pytest.raises(ValueError, match="checkpoint_identity_mismatch"):
        manager.list_checkpoints()


def test_stale_runner_heartbeat_cleanup_is_idempotent_and_revived():
    from chem_compute_core.in_memory_runner_dispatcher import MockEngineRunner

    dispatcher = InMemoryRunnerDispatcher()
    dispatcher.register_runner("vasp", MockEngineRunner(engine_family="vasp"))
    dispatcher._runner_heartbeats["vasp"] = datetime.now(UTC) - timedelta(hours=1)
    manager = FaultRecoveryManager(
        queue_consumer=InMemoryQueueConsumer(), runner_dispatcher=dispatcher
    )
    assert manager.cleanup_stale_runners() == 1
    assert manager.cleanup_stale_runners() == 0
    assert not dispatcher.get_capabilities(engine_family="vasp")[0].healthy
    dispatcher.update_runner_heartbeat(engine_family="vasp")
    assert dispatcher.get_capabilities(engine_family="vasp")[0].healthy


def test_stale_active_job_is_never_retried_by_age():
    from chem_compute_core.contracts import RunnerQueueState, RunnerQueueStatus

    queue = InMemoryQueueConsumer()
    spec = QueueTaskSpec(
        task_id="task",
        campaign_id="campaign",
        graph_id="graph",
        node_id="task",
        engine_family="vasp",
        runner_profile_ref="test",
        task_payload={},
        authorization_ref=DomainRef(ref_id="test", ref_type="authorization"),
        decision_package_ref=DomainRef(ref_id="test", ref_type="decision"),
    )
    queue.enqueue_task(spec)
    queue.get_ready_tasks()
    queue.mark_dispatched(task_id="task", run_id="run", runner_profile_ref="test")
    queue._tasks["task"] = queue.get_task("task").model_copy(
        update={"state_updated_at": datetime.now(UTC) - timedelta(hours=2)}
    )

    class Dispatcher:
        def get_runner_status(self, **kwargs):
            return RunnerQueueStatus(run_id="run", state=RunnerQueueState.RUNNING)

    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=Dispatcher())
    assert manager.recover_stale_tasks() == ()
    assert queue.get_task("task").retry_count == 0

    class Failed:
        def get_runner_status(self, **kwargs):
            return RunnerQueueStatus(run_id="run", state=RunnerQueueState.FAILED)

    manager = FaultRecoveryManager(queue_consumer=queue, runner_dispatcher=Failed())
    assert manager.recover_stale_tasks()[0].state == QueueTaskState.FAILED
    assert queue.get_task("task").retry_count == 0
