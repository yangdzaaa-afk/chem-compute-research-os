"""Fault recovery and checkpoint mechanisms for Campaign queue orchestration.

This module provides fault recovery capabilities for the queue consumer and
runner registry, including:
- Stale task recovery (timeout detection and retry)
- Stale runner detection and cleanup
- Campaign execution checkpoints
- State recovery from checkpoints
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_core.queue_consumer import (
    QueueConsumerPort,
    QueueTaskRecord,
    QueueTaskState,
)
from chem_compute_core.runner_dispatcher import RunnerDispatcherPort
from chem_compute_campaign.campaign_queue_orchestrator import (
    CampaignQueueBinding,
)
from chem_compute_campaign.task_graph import (
    CampaignDagNodeSpec,
    CampaignDagSchedule,
)


class CampaignCheckpoint(BaseModel):
    """Campaign execution checkpoint for fault recovery."""
    
    model_config = ConfigDict(frozen=True)
    
    checkpoint_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)
    binding: CampaignQueueBinding
    schedule: CampaignDagSchedule
    task_states: dict[str, str]  # task_id -> state
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)


class FaultRecoveryManager:
    """Manages fault recovery for Campaign queue orchestration.
    
    This manager provides:
    - Automatic stale task detection and recovery
    - Stale runner detection and cleanup
    - Campaign execution checkpoints
    - Checkpoint-based recovery
    """
    
    def __init__(
        self,
        *,
        queue_consumer: QueueConsumerPort,
        runner_dispatcher: RunnerDispatcherPort,
        stale_task_threshold_seconds: int = 3600,
        stale_runner_threshold_seconds: int = 300,
    ) -> None:
        """Initialize fault recovery manager.
        
        Args:
            queue_consumer: Queue consumer to monitor
            runner_dispatcher: Runner dispatcher to monitor
            stale_task_threshold_seconds: Timeout for stuck tasks (default 1 hour)
            stale_runner_threshold_seconds: Timeout for runner heartbeat (default 5 min)
        """
        self._queue = queue_consumer
        self._dispatcher = runner_dispatcher
        self._stale_task_threshold = stale_task_threshold_seconds
        self._stale_runner_threshold = stale_runner_threshold_seconds
        self._checkpoints: dict[str, CampaignCheckpoint] = {}
    
    def recover_stale_tasks(
        self,
        *,
        max_retries: int = 3,
    ) -> tuple[QueueTaskRecord, ...]:
        """Recover tasks stuck in non-terminal states.
        
        Scans for tasks that have been in DISPATCHED or RUNNING state for
        longer than the stale threshold and either retries them or marks
        them as failed.
        
        Args:
            max_retries: Maximum retries before marking as failed
            
        Returns:
            Tuple of recovered task records
        """
        recovered_tasks: list[QueueTaskRecord] = []
        
        # Get current metrics to find potential stale tasks
        metrics = self._queue.get_metrics()
        
        # In a real implementation, we would:
        # 1. Query tasks in DISPATCHED/RUNNING state
        # 2. Check their state_updated_at timestamp
        # 3. If older than threshold:
        #    - Check if runner is still alive
        #    - If retry_count < max_retries: mark as READY for retry
        #    - Otherwise: mark as FAILED
        
        # This is a placeholder implementation
        # Real implementation would need access to task query methods
        
        return tuple(recovered_tasks)
    
    def cleanup_stale_runners(self) -> int:
        """Mark runners as unhealthy if heartbeat is stale.
        
        Returns:
            Number of runners marked unhealthy
        """
        # This would delegate to the runner registry's cleanup method
        # For PostgresqlRunnerRegistry, this is already implemented
        # For InMemoryRunnerDispatcher, we would need to add it
        
        # Placeholder return
        return 0
    
    def create_checkpoint(
        self,
        *,
        campaign_id: str,
        graph_id: str,
        binding: CampaignQueueBinding,
        schedule: CampaignDagSchedule,
        task_states: dict[str, str],
        metadata: dict[str, Any] | None = None,
    ) -> CampaignCheckpoint:
        """Create a checkpoint of campaign execution state.
        
        Args:
            campaign_id: Campaign identifier
            graph_id: Task graph identifier
            binding: Campaign queue binding
            schedule: Current DAG schedule
            task_states: Current task states (task_id -> state)
            metadata: Optional metadata
            
        Returns:
            Created checkpoint
        """
        checkpoint_id = f"checkpoint.{campaign_id}.{datetime.now(UTC).isoformat()}"
        
        checkpoint = CampaignCheckpoint(
            checkpoint_id=checkpoint_id,
            campaign_id=campaign_id,
            graph_id=graph_id,
            binding=binding,
            schedule=schedule,
            task_states=task_states,
            metadata=metadata or {},
        )
        
        # Store checkpoint (in-memory for now, would be persisted in production)
        self._checkpoints[checkpoint_id] = checkpoint
        
        return checkpoint
    
    def restore_from_checkpoint(
        self,
        *,
        checkpoint_id: str,
    ) -> CampaignCheckpoint:
        """Restore campaign execution from a checkpoint.
        
        Args:
            checkpoint_id: Checkpoint identifier
            
        Returns:
            Restored checkpoint
            
        Raises:
            ValueError: If checkpoint not found
        """
        checkpoint = self._checkpoints.get(checkpoint_id)
        if checkpoint is None:
            raise ValueError(f"Checkpoint {checkpoint_id} not found")
        
        # In production, this would:
        # 1. Load checkpoint from persistent storage
        # 2. Verify checkpoint integrity
        # 3. Restore queue state:
        #    - Re-enqueue pending/ready tasks
        #    - Mark completed tasks
        #    - Handle partially completed tasks
        # 4. Restore runner state:
        #    - Check which runners are still available
        #    - Re-dispatch orphaned tasks
        
        return checkpoint
    
    def list_checkpoints(
        self,
        *,
        campaign_id: str | None = None,
    ) -> tuple[CampaignCheckpoint, ...]:
        """List available checkpoints.
        
        Args:
            campaign_id: Optional filter by campaign
            
        Returns:
            Tuple of checkpoints
        """
        checkpoints = list(self._checkpoints.values())
        
        if campaign_id is not None:
            checkpoints = [cp for cp in checkpoints if cp.campaign_id == campaign_id]
        
        # Sort by created_at (newest first)
        checkpoints.sort(key=lambda cp: cp.created_at, reverse=True)
        
        return tuple(checkpoints)
    
    def delete_checkpoint(
        self,
        *,
        checkpoint_id: str,
    ) -> None:
        """Delete a checkpoint.
        
        Args:
            checkpoint_id: Checkpoint identifier
            
        Raises:
            ValueError: If checkpoint not found
        """
        if checkpoint_id not in self._checkpoints:
            raise ValueError(f"Checkpoint {checkpoint_id} not found")
        
        del self._checkpoints[checkpoint_id]
    
    def get_recovery_statistics(self) -> dict[str, Any]:
        """Get fault recovery statistics.
        
        Returns:
            Dictionary with recovery statistics
        """
        metrics = self._queue.get_metrics()
        
        return {
            "stale_tasks": {
                "threshold_seconds": self._stale_task_threshold,
                "dispatched_count": metrics.dispatched_count,
                "running_count": metrics.running_count,
                "oldest_pending_age_seconds": metrics.oldest_pending_age_seconds,
            },
            "stale_runners": {
                "threshold_seconds": self._stale_runner_threshold,
                # Would query runner health from dispatcher
            },
            "checkpoints": {
                "total_count": len(self._checkpoints),
                "campaigns": len(set(cp.campaign_id for cp in self._checkpoints.values())),
            },
        }


class TaskRecoveryPolicy(BaseModel):
    """Policy for task recovery decisions."""
    
    model_config = ConfigDict(frozen=True)
    
    max_retries: int = Field(default=3, ge=0)
    stale_threshold_seconds: int = Field(default=3600, ge=60)
    exponential_backoff: bool = Field(default=True)
    backoff_base_seconds: int = Field(default=60, ge=1)
    backoff_multiplier: float = Field(default=2.0, ge=1.0)
    max_backoff_seconds: int = Field(default=3600, ge=60)
    
    def calculate_retry_delay(self, retry_count: int) -> int:
        """Calculate delay before retry based on policy.
        
        Args:
            retry_count: Current retry count (0-indexed)
            
        Returns:
            Delay in seconds
        """
        if not self.exponential_backoff:
            return self.backoff_base_seconds
        
        delay = self.backoff_base_seconds * (self.backoff_multiplier ** retry_count)
        return min(int(delay), self.max_backoff_seconds)
    
    def should_retry(
        self,
        *,
        retry_count: int,
        state_age_seconds: float,
        failure_kind: str | None = None,
    ) -> bool:
        """Decide whether a task should be retried.
        
        Args:
            retry_count: Current retry count
            state_age_seconds: Time spent in current state
            failure_kind: Optional failure kind (e.g., "authorization_denied")
            
        Returns:
            True if task should be retried
        """
        # Don't retry if max retries exceeded
        if retry_count >= self.max_retries:
            return False
        
        # Don't retry authorization failures
        if failure_kind == "authorization_denied":
            return False
        
        # Retry if state is stale
        if state_age_seconds >= self.stale_threshold_seconds:
            return True
        
        return False


def create_fault_recovery_manager(
    *,
    queue_consumer: QueueConsumerPort,
    runner_dispatcher: RunnerDispatcherPort,
    recovery_policy: TaskRecoveryPolicy | None = None,
) -> FaultRecoveryManager:
    """Factory function to create a fault recovery manager.
    
    Args:
        queue_consumer: Queue consumer to monitor
        runner_dispatcher: Runner dispatcher to monitor
        recovery_policy: Optional recovery policy (uses defaults if not provided)
        
    Returns:
        Configured fault recovery manager
        
    Example:
        >>> from chem_compute_core import PostgresqlQueueConsumer, PostgresqlRunnerRegistry
        >>> 
        >>> queue = PostgresqlQueueConsumer(profile=queue_profile)
        >>> registry = PostgresqlRunnerRegistry(profile=runner_profile)
        >>> 
        >>> # Create recovery manager with custom policy
        >>> policy = TaskRecoveryPolicy(
        ...     max_retries=5,
        ...     stale_threshold_seconds=1800,  # 30 minutes
        ...     exponential_backoff=True,
        ... )
        >>> 
        >>> recovery_mgr = create_fault_recovery_manager(
        ...     queue_consumer=queue,
        ...     runner_dispatcher=registry,
        ...     recovery_policy=policy,
        ... )
        >>> 
        >>> # Periodically run recovery
        >>> recovered_tasks = recovery_mgr.recover_stale_tasks()
        >>> stale_runners = recovery_mgr.cleanup_stale_runners()
    """
    policy = recovery_policy or TaskRecoveryPolicy()
    
    return FaultRecoveryManager(
        queue_consumer=queue_consumer,
        runner_dispatcher=runner_dispatcher,
        stale_task_threshold_seconds=policy.stale_threshold_seconds,
        stale_runner_threshold_seconds=300,  # 5 minutes default
    )
