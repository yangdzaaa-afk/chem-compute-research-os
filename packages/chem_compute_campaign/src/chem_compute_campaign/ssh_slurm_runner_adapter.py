"""Adapter to integrate SshSlurmRunner with Campaign queue orchestration.

This module provides an adapter that wraps the SSH/SLURM runner (which implements
RunnerPort from PROM-P006) to work with the Campaign queue orchestration system
(which expects EngineRunnerPort from the runner dispatcher protocol).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from chem_compute_core.contracts import (
    CollectionPackage,
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    MaterializedInputBundle,
    RemoteExecutionBindingV1,
    RunHandle,
    RunnerArtifactCollectionRequest,
    RunnerCancelRequest,
    RunnerLogChunk,
    RunnerLogStreamKind,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerPort,
    RunnerQueueStatus,
    RunnerSubmitRequest,
)
from chem_compute_core.runner_dispatcher import (
    EngineRunnerPort,
    RunnerCapabilities,
    RunnerResponseBindingError,
    RunnerSubmissionRejectedError,
    validate_runner_artifact_collection_result,
    validate_runner_cancel_result,
    validate_runner_queue_status,
    validate_runner_submit_result,
)


@dataclass
class _ActiveRun:
    """State required to delegate later lifecycle calls to the real runner."""

    task_id: str
    authorization: ComputeAuthorization
    run_handle: RunHandle
    collection_package: CollectionPackage
    last_status: RunnerQueueStatus
    submit_request: RunnerSubmitRequest


class SshSlurmEngineRunnerAdapter(EngineRunnerPort):
    """Adapter to use SshSlurmRunner as an EngineRunnerPort.

    This adapter bridges the RunnerPort interface (which uses rich request/result
    objects with authorization, execution packages, and artifact bundles) to the
    simpler EngineRunnerPort interface (which uses task payloads and basic status).

    The adapter only accepts a fully materialized execution payload.  It does not
    invent authorization, execution packages, input bundles, status, or evidence.
    Every lifecycle call is delegated to the underlying ``RunnerPort``.
    """

    def __init__(
        self,
        *,
        ssh_slurm_runner: RunnerPort,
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
        self._active_runs: dict[str, _ActiveRun] = {}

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
            RunnerSubmissionRejectedError: Local preflight rejected before submit.
            Exception: Underlying submission outcome may be uncertain.
        """
        try:
            if runner_profile_ref not in self._supported_profiles:
                raise ValueError(f"Profile '{runner_profile_ref}' not supported")

            if len(self._active_runs) >= self._max_concurrent:
                raise ValueError("No available capacity")

            authorization = self._resolve_authorization(task_payload, authorization_ref)
            execution_package = self._payload_model(
                task_payload,
                "execution_package",
                ExecutionPackage,
            )
            input_bundle = self._payload_model(
                task_payload,
                "input_bundle",
                MaterializedInputBundle,
            )
            collection_package = self._payload_model(
                task_payload,
                "collection_package",
                CollectionPackage,
            )
            if input_bundle.task_id != task_id:
                raise ValueError("input_bundle.task_id must match task_id")
            if execution_package.runner_profile_ref != runner_profile_ref:
                raise ValueError(
                    "execution_package.runner_profile_ref must match runner_profile_ref"
                )
            if execution_package.authorization_ticket_ref.ref_id != authorization_ref.ref_id:
                raise ValueError(
                    "execution_package.authorization_ticket_ref must match authorization_ref"
                )

            remote_execution_binding = self._optional_payload_model(
                task_payload,
                "remote_execution_binding",
                RemoteExecutionBindingV1,
            )

            # Create RunnerSubmitRequest
            submit_request = RunnerSubmitRequest(
                request_id=f"submit_req.{task_id}",
                runner_profile_id=runner_profile_ref,
                execution_package=execution_package,
                input_bundle=input_bundle,
                authorization=authorization,
                requested_at=task_payload.get("requested_at", datetime.now(UTC)),
                remote_execution_binding=remote_execution_binding,
                canonical_execution_context=self._optional_payload_model(
                    task_payload,
                    "canonical_execution_context",
                    self._canonical_execution_context_type(),
                ),
            )
            # Keep an independent validated snapshot before the runner can
            # mutate either this request or its nested authorization/inputs.
            expected_request = RunnerSubmitRequest.model_validate(
                submit_request.model_dump(mode="python", warnings=False)
            )
        except ValueError as exc:
            # No underlying submission has been called in this preflight block.
            raise RunnerSubmissionRejectedError(str(exc)) from None

        # Submit to underlying runner
        result = validate_runner_submit_result(
            self._runner.submit(submit_request), request=expected_request
        )
        run_id = result.run_handle.run_id
        existing = self._active_runs.get(run_id)
        if existing is not None:
            if (
                existing.run_handle != result.run_handle
                or existing.collection_package != collection_package
                or existing.submit_request.model_dump(exclude={"requested_at"})
                != expected_request.model_dump(exclude={"requested_at"})
            ):
                raise RunnerResponseBindingError("runner_submit_run_conflict")
            # An identical idempotent reply cannot regress an observed state.
            return run_id

        # Track the real handle and the declared collection plan for later calls.
        self._active_runs[run_id] = _ActiveRun(
            task_id=task_id,
            authorization=expected_request.authorization,
            run_handle=result.run_handle,
            collection_package=collection_package,
            last_status=result.queue_status,
            submit_request=expected_request,
        )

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

        record = self._active_runs[run_id]
        status = self._runner.poll(
            RunnerPollRequest(
                run_handle=record.run_handle,
                authorization=record.authorization,
                requested_at=datetime.now(UTC),
            )
        )
        status = validate_runner_queue_status(status, run_id=run_id)
        record.last_status = status
        return status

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

        record = self._active_runs[run_id]
        result = self._runner.cancel(
            RunnerCancelRequest(
                request_id=f"cancel_req.{run_id}",
                run_handle=record.run_handle,
                authorization=record.authorization,
                reason="campaign dispatcher cancellation",
                requested_at=datetime.now(UTC),
            )
        )
        result = validate_runner_cancel_result(
            result, request_id=f"cancel_req.{run_id}", run_handle=record.run_handle
        )
        record.last_status = result.queue_status
        return result.queue_status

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

        record = self._active_runs[run_id]
        status = self.get_status(run_id)
        if not status.is_terminal:
            raise ValueError(f"Run {run_id} is not in a terminal state")
        collection_package = record.collection_package.model_copy(
            update={"execution_attempt_ref": DomainRef(ref_id=run_id, ref_type="run")}
        )
        result = self._runner.collect_artifacts(
            RunnerArtifactCollectionRequest(
                request_id=f"collect_req.{run_id}",
                run_handle=record.run_handle,
                authorization=record.authorization,
                collection_package=collection_package,
            )
        )
        result = validate_runner_artifact_collection_result(
            result, request_id=f"collect_req.{run_id}", run_id=run_id
        )
        return tuple(artifact.artifact_id for artifact in result.artifact_bundle.artifacts)

    def stream_logs(
        self,
        run_id: str,
        *,
        stream: RunnerLogStreamKind = RunnerLogStreamKind.COMBINED,
        max_bytes: int = 65536,
    ) -> tuple[RunnerLogChunk, ...]:
        """Read logs through the underlying runner; no synthetic log is returned."""
        record = self._active_run(run_id)
        return tuple(
            self._runner.stream_logs(
                RunnerLogStreamRequest(
                    run_handle=record.run_handle,
                    authorization=record.authorization,
                    stream=stream,
                    max_bytes=max_bytes,
                )
            )
        )

    def get_capabilities(self) -> RunnerCapabilities:
        """Get runner capabilities.

        Returns:
            Capabilities including supported profiles and capacity
        """
        active_count = sum(
            not record.last_status.is_terminal for record in self._active_runs.values()
        )

        return RunnerCapabilities(
            engine_family=self._engine_family,
            supported_profiles=self._supported_profiles,
            max_concurrent_runs=self._max_concurrent,
            current_load=active_count,
            available_capacity=max(0, self._max_concurrent - active_count),
            healthy=True,
            observed_at=datetime.now(UTC),
        )

    def _resolve_authorization(
        self,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef,
    ) -> ComputeAuthorization:
        """Require the authorization already resolved by the dispatch authority."""
        raw_authorization = task_payload.get("authorization")
        if raw_authorization is None:
            raise ValueError(
                "task payload requires an authority-resolved 'authorization' before dispatch"
            )
        try:
            authorization = (
                ComputeAuthorization.model_validate(
                    raw_authorization.model_dump(mode="python", warnings=False)
                )
                if isinstance(raw_authorization, ComputeAuthorization)
                else ComputeAuthorization.model_validate(raw_authorization)
            )
        except (TypeError, ValueError) as exc:
            raise ValueError("task payload contains an invalid resolved authorization") from exc
        if authorization.authorization_id != authorization_ref.ref_id:
            raise ValueError("resolved authorization does not match authorization_ref")
        if authorization.authorization_ticket_ref != authorization_ref.ref_id:
            raise ValueError("resolved authorization is not backed by authorization_ref")
        return authorization

    @staticmethod
    def _payload_model(task_payload: dict[str, Any], key: str, model_type: Any) -> Any:
        value = task_payload.get(key)
        if value is None:
            raise ValueError(f"task payload requires '{key}' for real runner dispatch")
        try:
            if isinstance(value, model_type):
                value = value.model_dump(mode="python", warnings=False)
            return model_type.model_validate(value)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"task payload contains an invalid '{key}'") from exc

    @classmethod
    def _optional_payload_model(
        cls,
        task_payload: dict[str, Any],
        key: str,
        model_type: Any,
    ) -> Any:
        value = task_payload.get(key)
        if value is None:
            return None
        return cls._payload_model(task_payload, key, model_type)

    @staticmethod
    def _canonical_execution_context_type() -> Any:
        from chem_compute_core.contracts import CanonicalExecutionContext

        return CanonicalExecutionContext

    def _active_run(self, run_id: str) -> _ActiveRun:
        try:
            return self._active_runs[run_id]
        except KeyError as exc:
            raise ValueError(f"Run {run_id} not found") from exc


def create_ssh_slurm_engine_runner(
    *,
    ssh_slurm_runner: RunnerPort,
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
