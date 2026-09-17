"""Runner dispatcher contract for routing tasks to engine-specific runners.

This module defines the protocol for dispatching tasks from the queue to
appropriate runners based on engine family and runner profile.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_core.contracts import DomainRef, RunnerQueueState, RunnerQueueStatus

RUNNER_DISPATCHER_CONTRACT_VERSION = "chem_compute_core.runner_dispatcher.v1"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class RunnerDispatchRequest(_FrozenModel):
    """Request to dispatch a task to a runner."""

    contract_version: str = RUNNER_DISPATCHER_CONTRACT_VERSION
    task_id: str = Field(min_length=1)
    campaign_id: str = Field(min_length=1)
    engine_family: str = Field(min_length=1)  # vasp, gaussian, md, ml
    runner_profile_ref: str = Field(min_length=1)
    task_payload: dict[str, Any]
    authorization_ref: DomainRef
    decision_package_ref: DomainRef
    evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    resource_hints: dict[str, Any] = Field(default_factory=dict)
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RunnerDispatchReceipt(_FrozenModel):
    """Receipt from successful task dispatch."""

    contract_version: str = RUNNER_DISPATCHER_CONTRACT_VERSION
    task_id: str
    run_id: str = Field(min_length=1)
    engine_family: str
    runner_profile_ref: str
    initial_state: RunnerQueueState
    dispatched_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    runner_metadata: dict[str, Any] = Field(default_factory=dict)


class RunnerDispatchFailure(_FrozenModel):
    """Failure from unsuccessful task dispatch."""

    contract_version: str = RUNNER_DISPATCHER_CONTRACT_VERSION
    task_id: str
    engine_family: str
    runner_profile_ref: str
    failure_kind: str  # authorization_denied, runner_unavailable, invalid_payload, etc.
    failure_message: str = Field(min_length=1)
    retryable: bool
    failed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RunnerCapabilities(_FrozenModel):
    """Capabilities advertised by a runner."""

    contract_version: str = RUNNER_DISPATCHER_CONTRACT_VERSION
    engine_family: str
    supported_profiles: tuple[str, ...]
    max_concurrent_runs: int = Field(ge=1)
    current_load: int = Field(ge=0)
    available_capacity: int = Field(ge=0)
    resource_limits: dict[str, Any] = Field(default_factory=dict)
    healthy: bool = True
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


@runtime_checkable
class RunnerDispatcherPort(Protocol):
    """Protocol for dispatching tasks to engine-specific runners.

    Implementations must route tasks to the correct runner based on engine_family
    and runner_profile_ref, respecting authorization and resource constraints.
    """

    def dispatch_task(
        self,
        request: RunnerDispatchRequest,
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure:
        """Dispatch a task to the appropriate runner.

        Args:
            request: Dispatch request with task details

        Returns:
            Receipt if successful, failure if not

        Raises:
            ValueError: If request is invalid or malformed
        """
        ...

    def get_runner_status(
        self,
        *,
        run_id: str,
    ) -> RunnerQueueStatus:
        """Get current status of a dispatched run.

        Args:
            run_id: Runner execution identifier

        Returns:
            Current runner queue status

        Raises:
            ValueError: If run_id not found
        """
        ...

    def cancel_run(
        self,
        *,
        run_id: str,
    ) -> RunnerQueueStatus:
        """Cancel a running task.

        Args:
            run_id: Runner execution identifier

        Returns:
            Final runner queue status

        Raises:
            ValueError: If run_id not found or already terminal
        """
        ...

    def get_capabilities(
        self,
        *,
        engine_family: str,
    ) -> tuple[RunnerCapabilities, ...]:
        """Get capabilities of runners for the given engine family.

        Args:
            engine_family: Engine family (vasp, gaussian, md, ml)

        Returns:
            Tuple of runner capabilities, empty if no runners available
        """
        ...

    def collect_artifacts(
        self,
        *,
        run_id: str,
    ) -> tuple[str, ...]:
        """Collect evidence artifacts from a completed run.

        Args:
            run_id: Runner execution identifier

        Returns:
            Tuple of evidence reference identifiers

        Raises:
            ValueError: If run_id not found or not in terminal state
        """
        ...


@runtime_checkable
class EngineRunnerPort(Protocol):
    """Protocol that engine-specific runners must implement.

    Each engine package (vasp, gaussian, md, ml) provides a runner
    implementation that the dispatcher routes tasks to.
    """

    def submit_task(
        self,
        *,
        task_id: str,
        runner_profile_ref: str,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef,
        resource_hints: dict[str, Any],
    ) -> str:
        """Submit a task for execution.

        Args:
            task_id: Task identifier for tracking
            runner_profile_ref: Runner profile to use
            task_payload: Engine-specific task payload
            authorization_ref: Authorization for this execution
            resource_hints: Resource requirements and hints

        Returns:
            run_id: Unique identifier for this execution

        Raises:
            ValueError: If submission rejected
        """
        ...

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        """Get execution status.

        Args:
            run_id: Execution identifier

        Returns:
            Current execution status

        Raises:
            ValueError: If run_id not found
        """
        ...

    def cancel(self, run_id: str) -> RunnerQueueStatus:
        """Cancel execution.

        Args:
            run_id: Execution identifier

        Returns:
            Final execution status

        Raises:
            ValueError: If run_id not found
        """
        ...

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        """Collect artifacts from completed execution.

        Args:
            run_id: Execution identifier

        Returns:
            Evidence reference identifiers

        Raises:
            ValueError: If run_id not found or not complete
        """
        ...

    def get_capabilities(self) -> RunnerCapabilities:
        """Get runner capabilities.

        Returns:
            Capabilities including supported profiles and capacity
        """
        ...
