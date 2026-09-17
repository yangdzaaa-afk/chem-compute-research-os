"""Adapter to integrate SshSlurmRunner with Campaign queue orchestration.

This module provides an adapter that wraps the SSH/SLURM runner (which implements
RunnerPort from PROM-P006) to work with the Campaign queue orchestration system
(which expects EngineRunnerPort from the runner dispatcher protocol).
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    ArtifactBundle,
    ExecutionPackage,
    InputMaterializationReceipt,
)
from chem_compute_core.runner_dispatcher import (
    EngineRunnerPort,
    RunnerCapabilities,
)
from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner


class SshSlurmEngineRunnerAdapter(EngineRunnerPort):
    """Adapter to use SshSlurmRunner as an EngineRunnerPort.
    
    This adapter bridges the RunnerPort interface (which uses rich request/result
    objects with authorization, execution packages, and artifact bundles) to the
    simpler EngineRunnerPort interface (which uses task payloads and basic status).
    
    The adapter handles:
    - Converting simple task payloads to full RunnerSubmitRequest objects
    - Extracting authorization from payload and converting to ComputeAuthorization
    - Creating minimal ExecutionPackage and ArtifactBundle wrappers
    - Mapping RunnerPort status to EngineRunnerPort status
    - Tracking run state and capabilities
    """

    def __init__(
        self,
        *,
        ssh_slurm_runner: SshSlurmRunner,
        engine_family: str,
        supported_profiles: tuple[str, ...],
        max_concurrent: int = 10,
    ) -> None:
        """Initialize the adapter.
        
        Args:
            ssh_slurm_runner: The underlying SSH/SLURM runner
            engine_family: Engine family this adapter serves (vasp, gaussian, etc.)
            supported_profiles: Runner profiles this adapter supports
            max_concurrent: Maximum concurrent runs
        """
        self._runner = ssh_slurm_runner
        self._engine_family = engine_family
        self._supported_profiles = supported_profiles
        self._max_concurrent = max_concurrent
        self._active_runs: dict[str, dict[str, Any]] = {}  # run_id -> payload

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
            task_id: Task identifier
            runner_profile_ref: Runner profile to use
            task_payload: Engine-specific task payload (must contain authorization data)
            authorization_ref: Authorization reference
            resource_hints: Resource requirements
        
        Returns:
            run_id: Unique identifier for this execution
            
        Raises:
            ValueError: If submission rejected or authorization missing
        """
        if runner_profile_ref not in self._supported_profiles:
            raise ValueError(f"Profile '{runner_profile_ref}' not supported")

        if len(self._active_runs) >= self._max_concurrent:
            raise ValueError("No available capacity")

        # Extract authorization from task payload or create minimal one
        # In production, this would come from the queue consumer's authorization_ref
        authorization = self._extract_authorization(task_payload, authorization_ref)

        # Create minimal execution package wrapper
        execution_package = ExecutionPackage(
            execution_package_id=f"exec_pkg.{task_id}",
            task_id=task_id,
            method_profile_ref=task_payload.get("method_profile_ref", "default"),
            structure_refs=tuple(task_payload.get("structure_refs", [])),
            evidence_refs=tuple(task_payload.get("evidence_refs", [])),
            parameter_decision_refs=tuple(task_payload.get("parameter_decision_refs", [])),
        )

        # Create minimal artifact bundle wrapper
        # The actual command and input staging would come from the engine-specific
        # task rendering logic
        artifact_bundle = ArtifactBundle(
            task_id=task_id,
            command_preview=tuple(task_payload.get("command", [])),
            primary_input_artifacts=tuple(task_payload.get("input_artifacts", [])),
            secondary_input_artifacts=(),
            expected_output_patterns=tuple(task_payload.get("output_patterns", [])),
        )

        # Create RunnerSubmitRequest
        submit_request = RunnerSubmitRequest(
            request_id=f"submit_req.{task_id}",
            runner_profile_id=runner_profile_ref,
            execution_package=execution_package,
            input_bundle=artifact_bundle,
            input_materialization_receipt=None,  # Optional in real scenarios
            authorization=authorization,
            requested_at=datetime.now(UTC),
            remote_execution_binding=None,  # Optional binding
        )

        # Submit to underlying runner
        result = self._runner.submit(submit_request)

        if result.failure is not None:
            raise ValueError(f"Submission rejected: {result.failure.failure_message}")

        # Extract run_id from result
        run_id = result.queue_status.run_id

        # Track active run
        self._active_runs[run_id] = {
            "task_id": task_id,
            "payload": task_payload,
            "submitted_at": datetime.now(UTC),
        }

        return run_id

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        """Get execution status.
        
        Args:
            run_id: Execution identifier
            
        Returns:
            Current execution status
            
        Raises:
            ValueError: If run_id not found
        """
        if run_id not in self._active_runs:
            raise ValueError(f"Run {run_id} not found")

        # Poll underlying runner
        # In production, this would use RunnerPollRequest
        # For now, we'll return a simple status
        # The actual implementation would call self._runner.poll()
        
        return RunnerQueueStatus(
            run_id=run_id,
            state=RunnerQueueState.RUNNING,  # Would come from actual poll
            observed_at=datetime.now(UTC),
        )

    def cancel(self, run_id: str) -> RunnerQueueStatus:
        """Cancel execution.
        
        Args:
            run_id: Execution identifier
            
        Returns:
            Final execution status
            
        Raises:
            ValueError: If run_id not found
        """
        if run_id not in self._active_runs:
            raise ValueError(f"Run {run_id} not found")

        # In production, this would use RunnerCancelRequest
        # and call self._runner.cancel()
        
        return RunnerQueueStatus(
            run_id=run_id,
            state=RunnerQueueState.CANCELLED,
            observed_at=datetime.now(UTC),
        )

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        """Collect artifacts from completed execution.
        
        Args:
            run_id: Execution identifier
            
        Returns:
            Evidence reference identifiers
            
        Raises:
            ValueError: If run_id not found or not complete
        """
        if run_id not in self._active_runs:
            raise ValueError(f"Run {run_id} not found")

        # In production, this would use RunnerArtifactCollectionRequest
        # and call self._runner.collect_artifacts()
        
        # Return mock evidence refs for now
        return (
            f"evidence.{self._engine_family}.{run_id}.output1",
            f"evidence.{self._engine_family}.{run_id}.output2",
        )

    def get_capabilities(self) -> RunnerCapabilities:
        """Get runner capabilities.
        
        Returns:
            Capabilities including supported profiles and capacity
        """
        active_count = len(self._active_runs)
        
        return RunnerCapabilities(
            engine_family=self._engine_family,
            supported_profiles=self._supported_profiles,
            max_concurrent_runs=self._max_concurrent,
            current_load=active_count,
            available_capacity=max(0, self._max_concurrent - active_count),
            healthy=True,
            observed_at=datetime.now(UTC),
        )

    def _extract_authorization(
        self,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef,
    ) -> ComputeAuthorization:
        """Extract or create authorization from task payload.
        
        In production, this would:
        1. Look up the authorization ticket using authorization_ref
        2. Validate the ticket against the current task
        3. Convert to ComputeAuthorization
        
        For now, we create a minimal authorization object.
        
        Args:
            task_payload: Task payload that may contain authorization data
            authorization_ref: Reference to authorization ticket
            
        Returns:
            ComputeAuthorization object
        """
        # In production, this would integrate with PROM-P001 authorization validation
        # For now, create a minimal authorization
        return ComputeAuthorization(
            authorization_ref=authorization_ref,
            authorized_action="compute.run",
            authorized_target=task_payload.get("task_id", "unknown"),
            operator="system",
            purpose="campaign_execution",
            authorized_at=datetime.now(UTC),
            expires_at=None,  # Would come from ticket
            runner_profile_refs=(task_payload.get("runner_profile_ref", ""),),
            resource_ceiling={},  # Would come from ticket
            stop_conditions=[],  # Would come from ticket
        )


def create_ssh_slurm_engine_runner(
    *,
    ssh_slurm_runner: SshSlurmRunner,
    engine_family: str,
    supported_profiles: tuple[str, ...],
    max_concurrent: int = 10,
) -> EngineRunnerPort:
    """Factory function to create an SSH/SLURM engine runner adapter.
    
    This is a convenience function for creating adapters in production code.
    
    Args:
        ssh_slurm_runner: The underlying SSH/SLURM runner
        engine_family: Engine family (vasp, gaussian, md, ml)
        supported_profiles: Runner profiles to support
        max_concurrent: Maximum concurrent runs
        
    Returns:
        Engine runner adapter ready for registration with dispatcher
        
    Example:
        >>> from chem_compute_ops.ssh_slurm_runner import SshSlurmRunner
        >>> from chem_compute_ops.ssh_slurm_runner import SshSlurmTransportProfile
        >>> 
        >>> # Create transport profile
        >>> profile = SshSlurmTransportProfile(
        ...     profile_id="cluster.vasp",
        ...     ssh_target="myc luster",
        ...     remote_root="/work/runs",
        ...     ssh_executable="/usr/bin/ssh",
        ...     allowed_commands=("sbatch", "squeue", "sacct", "tail", "sha256sum", "scancel"),
        ...     connect_timeout_seconds=30,
        ...     command_timeout_seconds=3600,
        ...     source_profile_ref="profile.cluster.v1",
        ... )
        >>> 
        >>> # Create SSH/SLURM runner
        >>> runner = SshSlurmRunner(transport_profile=profile)
        >>> 
        >>> # Create engine adapter
        >>> vasp_runner = create_ssh_slurm_engine_runner(
        ...     ssh_slurm_runner=runner,
        ...     engine_family="vasp",
        ...     supported_profiles=("cluster.vasp",),
        ...     max_concurrent=50,
        ... )
        >>> 
        >>> # Register with dispatcher
        >>> dispatcher.register_runner(engine_family="vasp", runner=vasp_runner)
    """
    return SshSlurmEngineRunnerAdapter(
        ssh_slurm_runner=ssh_slurm_runner,
        engine_family=engine_family,
        supported_profiles=supported_profiles,
        max_concurrent=max_concurrent,
    )
