"""Fault recovery and checkpoint mechanisms for Campaign queue orchestration.

This module provides fault recovery capabilities for the queue consumer and
runner registry, including:
- Stale task observation and confirmed failure/cancellation recovery
- Stale runner detection and cleanup
- Campaign execution checkpoints
- State recovery from checkpoints
"""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from chem_compute_core.contracts import RunnerQueueState
from chem_compute_core.file_output import write_new_text
from chem_compute_core.queue_consumer import (
    QueueConsumerPort,
    QueueTaskRecord,
)
from chem_compute_core.runner_dispatcher import RunnerDispatcherPort
from chem_compute_core.runner_dispatcher import (
    RunnerResponseBindingError as _RunnerResponseBindingError,
)
from chem_compute_core.runner_dispatcher import (
    validate_runner_queue_status as _checked_runner_status,
)
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from chem_compute_campaign.campaign_queue_orchestrator import (
    CampaignQueueBinding,
    CampaignTaskReconciliation,
)
from chem_compute_campaign.task_graph import (
    CampaignDagSchedule,
)


class CampaignCheckpoint(BaseModel):
    """Campaign execution checkpoint for fault recovery."""

    model_config = ConfigDict(frozen=True)

    checkpoint_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    graph_id: str = Field(min_length=1)
    binding: CampaignQueueBinding | None = None
    schedule: CampaignDagSchedule
    task_states: dict[str, str]  # task_id -> state
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)

    @property
    def schedule_id(self) -> str:
        return self.schedule.schedule_id


class FaultRecoveryManager:
    """Manages fault recovery for Campaign queue orchestration.

    This manager provides:
    - Stale task detection and confirmed failure/cancellation recovery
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
        checkpoint_root: Path | None = None,
        recovery_policy: TaskRecoveryPolicy | None = None,
    ) -> None:
        """Initialize fault recovery manager.

        Args:
            queue_consumer: Queue consumer to monitor
            runner_dispatcher: Runner dispatcher to monitor
            stale_task_threshold_seconds: Timeout for stuck tasks (default 1 hour)
            stale_runner_threshold_seconds: Timeout for runner heartbeat (default 5 min)
        """
        if recovery_policy is not None:
            stale_task_threshold_seconds = recovery_policy.stale_threshold_seconds
        if stale_task_threshold_seconds <= 0 or stale_runner_threshold_seconds <= 0:
            raise ValueError("stale_thresholds_must_be_positive")
        self._checkpoint_root = checkpoint_root
        if checkpoint_root is not None:
            evidence = os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")
            if not evidence or not checkpoint_root.resolve().is_relative_to(
                Path(evidence).resolve()
            ):
                raise ValueError("checkpoint_root_must_be_in_external_evidence_root")
            if any(
                (parent / "docs" / "ARCHITECTURE_MAP.md").exists()
                for parent in [checkpoint_root.resolve(), *checkpoint_root.resolve().parents]
            ):
                raise ValueError("checkpoint_root_inside_source_repository")
            checkpoint_root.mkdir(parents=True, exist_ok=True)
        self._queue = queue_consumer
        self._dispatcher = runner_dispatcher
        self._stale_task_threshold = stale_task_threshold_seconds
        self._stale_runner_threshold = stale_runner_threshold_seconds
        self._checkpoints: dict[str, CampaignCheckpoint] = {}
        self._total_recoveries = 0
        self._last_task_reconciliations: tuple[CampaignTaskReconciliation, ...] = ()

    @property
    def last_task_reconciliations(self) -> tuple[CampaignTaskReconciliation, ...]:
        """Reports from the most recent stale scan, not durable execution authority."""
        return self._last_task_reconciliations

    def recover_stale_tasks(
        self,
        *,
        max_retries: int = 3,
    ) -> tuple[QueueTaskRecord, ...]:
        """Observe stale tasks without retrying or bypassing completion evidence.

        Confirmed failures and cancellations are recorded only for the exact
        requested run. Completed runs require campaign/node evidence context
        and must use ``CampaignQueueOrchestrator.reconcile_active_tasks``.
        This scan leaves them active and reports that required continuation.

        Args:
            max_retries: Non-negative policy bound; this method never retries.

        Returns:
            Confirmed failed/cancelled records. Per-task observations and
            unresolved reasons are available in ``last_task_reconciliations``.
        """
        if max_retries < 0:
            raise ValueError("max_retries_must_be_nonnegative")
        recovered_tasks = []
        reports: list[CampaignTaskReconciliation] = []
        self._last_task_reconciliations = ()
        now = datetime.now(UTC)
        for task in self._queue.get_active_tasks(limit=1000):
            if (now - task.state_updated_at).total_seconds() < self._stale_task_threshold:
                continue
            updated = task
            disposition = "observed_active"
            blockers: tuple[str, ...] = ()
            if not task.run_id:
                disposition = "needs_attention"
                blockers = ("runner_run_id_missing",)
            else:
                try:
                    status = _checked_runner_status(
                        self._dispatcher.get_runner_status(run_id=task.run_id), run_id=task.run_id
                    )
                except _RunnerResponseBindingError as exc:
                    disposition = "needs_attention"
                    blockers = (str(exc),)
                except (ValueError, OSError):
                    disposition = "needs_attention"
                    blockers = ("runner_status_unavailable",)
                else:
                    if status.state == RunnerQueueState.FAILED:
                        try:
                            updated = self._queue.mark_failed(
                                task_id=task.spec.task_id,
                                failure_message="Confirmed runner failure; prepare recovery in a new directory",
                                retryable=False,
                                expected_run_id=task.run_id,
                                expected_attempt_id=task.attempt_id or task.run_id,
                            )
                        except ValueError as exc:
                            if str(exc) != "queue_attempt_identity_mismatch":
                                raise
                            updated = self._queue.get_task(task.spec.task_id) or task
                            disposition = "superseded"
                            blockers = ("queue_attempt_identity_mismatch",)
                        else:
                            recovered_tasks.append(updated)
                            disposition = "reconciled_failed"
                    elif status.state == RunnerQueueState.CANCELLED:
                        try:
                            updated = self._queue.cancel_task(
                                task.spec.task_id,
                                expected_run_id=task.run_id,
                                expected_attempt_id=task.attempt_id or task.run_id,
                            )
                        except ValueError as exc:
                            if str(exc) != "queue_attempt_identity_mismatch":
                                raise
                            updated = self._queue.get_task(task.spec.task_id) or task
                            disposition = "superseded"
                            blockers = ("queue_attempt_identity_mismatch",)
                        else:
                            recovered_tasks.append(updated)
                            disposition = "reconciled_cancelled"
                    elif status.state == RunnerQueueState.COMPLETED:
                        # Queue spec evidence_refs may describe input provenance,
                        # not expected outputs. Only the scoped orchestrator has
                        # the node context needed to accept collected evidence.
                        disposition = "needs_attention"
                        blockers = ("campaign_completion_context_required",)
            reports.append(
                CampaignTaskReconciliation(
                    task_id=task.spec.task_id,
                    campaign_id=task.spec.campaign_id,
                    graph_id=task.spec.graph_id,
                    before_state=task.state,
                    after_state=updated.state,
                    runner_state=updated.runner_state,
                    disposition=disposition,
                    blockers=blockers,
                )
            )
        self._last_task_reconciliations = tuple(reports)
        self._total_recoveries += len(recovered_tasks)
        return tuple(recovered_tasks)

    def cleanup_stale_runners(self) -> int:
        """Delegate heartbeat cleanup; never pretend an unsupported backend was cleaned."""
        cleanup = getattr(self._dispatcher, "cleanup_stale_runners", None)
        if not callable(cleanup):
            raise NotImplementedError("dispatcher_does_not_track_heartbeats")
        return cast(int, cleanup(stale_threshold_seconds=self._stale_runner_threshold))

    def create_checkpoint(
        self,
        *,
        campaign_id: str,
        graph_id: str | None = None,
        binding: CampaignQueueBinding | None = None,
        schedule: CampaignDagSchedule,
        task_states: dict[str, str] | None = None,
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
            graph_id=graph_id or schedule.graph_id,
            binding=binding,
            schedule=schedule,
            task_states=task_states
            if task_states is not None
            else {node.node_id: node.state.value for node in schedule.nodes},
            metadata={
                "schedule_status": schedule.status.value,
                "node_count": len(schedule.nodes),
                **(metadata or {}),
            },
        )

        if self._checkpoint_root is not None:
            payload = checkpoint.model_dump_json()
            envelope = {"payload": payload, "sha256": hashlib.sha256(payload.encode()).hexdigest()}
            name = hashlib.sha256(checkpoint_id.encode()).hexdigest() + ".json"
            write_new_text(self._checkpoint_root / name, json.dumps(envelope))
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
        if checkpoint is None and self._checkpoint_root is not None:
            path = self._checkpoint_root / (
                hashlib.sha256(checkpoint_id.encode()).hexdigest() + ".json"
            )
            if path.exists():
                checkpoint = self._read_checkpoint_file(path, checkpoint_id=checkpoint_id)
                self._checkpoints[checkpoint_id] = checkpoint
        if checkpoint is None:
            raise ValueError(f"Checkpoint {checkpoint_id} not found")
        # Restore durable context only. Queue/scheduler current states stay authoritative.
        return checkpoint

    @staticmethod
    def _read_checkpoint_file(
        path: Path,
        *,
        checkpoint_id: str | None = None,
    ) -> CampaignCheckpoint:
        """Read and validate one durable checkpoint before exposing it."""
        try:
            if path.is_symlink() or path.stat().st_size > 10_000_000:
                raise ValueError("checkpoint_file_invalid")
        except OSError as exc:
            raise ValueError("checkpoint_file_invalid") from exc
        try:
            envelope = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError, TypeError) as exc:
            raise ValueError("checkpoint_envelope_invalid") from exc

        if not isinstance(envelope, dict):
            raise ValueError("checkpoint_envelope_invalid")
        payload = envelope.get("payload")
        digest = envelope.get("sha256")
        if (
            not isinstance(payload, str)
            or not isinstance(digest, str)
            or len(digest) != 64
            or any(character not in "0123456789abcdef" for character in digest)
        ):
            raise ValueError("checkpoint_envelope_invalid")
        if hashlib.sha256(payload.encode()).hexdigest() != digest:
            raise ValueError("checkpoint_hash_mismatch")
        try:
            checkpoint = CampaignCheckpoint.model_validate_json(payload)
        except (ValidationError, ValueError, TypeError) as exc:
            raise ValueError("checkpoint_payload_invalid") from exc
        if checkpoint_id is not None and checkpoint.checkpoint_id != checkpoint_id:
            raise ValueError("checkpoint_identity_mismatch")
        expected_name = hashlib.sha256(checkpoint.checkpoint_id.encode()).hexdigest() + ".json"
        if path.name != expected_name:
            raise ValueError("checkpoint_identity_mismatch")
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
        if self._checkpoint_root is not None:
            files = list(self._checkpoint_root.glob("*.json"))
            if len(files) > 1000:
                raise ValueError("checkpoint_list_limit_exceeded")
            for path in files:
                checkpoint = self._read_checkpoint_file(path)
                self._checkpoints[checkpoint.checkpoint_id] = checkpoint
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

        if self._checkpoint_root is not None:
            path = self._checkpoint_root / (
                hashlib.sha256(checkpoint_id.encode()).hexdigest() + ".json"
            )
            path.unlink(missing_ok=True)
        del self._checkpoints[checkpoint_id]

    def get_recovery_statistics(self) -> dict[str, Any]:
        """Get fault recovery statistics.

        Returns:
            Dictionary with recovery statistics
        """
        metrics = self._queue.get_metrics()

        return {
            "total_recoveries": self._total_recoveries,
            "recovered_tasks": self._total_recoveries,
            "failed_recoveries": {
                "count": None,
                "status": "not_observed",
                "reason": "recovery failures are retained in task reconciliation records",
            },
            "stale_tasks": {
                "threshold_seconds": self._stale_task_threshold,
                "dispatched_count": metrics.dispatched_count,
                "running_count": metrics.running_count,
                "oldest_pending_age_seconds": metrics.oldest_pending_age_seconds,
            },
            "stale_runners": {
                "threshold_seconds": self._stale_runner_threshold,
                "count": None,
                "status": "not_observed",
                "reason": "runner heartbeat counts require a dispatcher health snapshot",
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

        delay = self.backoff_base_seconds * (self.backoff_multiplier**retry_count)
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
        return state_age_seconds >= self.stale_threshold_seconds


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
