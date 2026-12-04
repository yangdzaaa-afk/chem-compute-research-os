"""Adapter to integrate SshSlurmRunner with Campaign queue orchestration.

This module provides an adapter that wraps the SSH/SLURM runner (which implements
RunnerPort from PROM-P006) to work with the Campaign queue orchestration system
(which expects EngineRunnerPort from the runner dispatcher protocol).
"""

from __future__ import annotations

from collections.abc import Callable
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
    RunnerSubmitResult,
)
from chem_compute_core.durable_state import DurableStateStorePort, durable_state_payload_sha256
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
from chem_compute_core.runner_dispatcher import (
    EngineRunnerPort,
    RunnerCapabilities,
    RunnerDispatchMaterialization,
    RunnerDispatchMaterializerPort,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    RunnerResponseBindingError,
    RunnerSubmissionRejectedError,
    _checked_recovery_dispatch_request,
    runner_dispatch_request_sha256,
    validate_runner_artifact_collection_result,
    validate_runner_cancel_result,
    validate_runner_queue_status,
    validate_runner_submit_result,
)

from chem_compute_campaign._runner_adapter_state import (
    RUNNER_ADAPTER_STATE_VERSION,
    AdapterRunEntry,
    AdapterSnapshot,
    RunnerAdapterJournal,
    _context_identity,
)

LifecycleAuthorizationResolver = Callable[[RunHandle, str], ComputeAuthorization]


def _submitted_handle(result: RunnerSubmitResult) -> RunHandle:
    """Return the handle of a submit result already checked by validate_runner_submit_result."""
    handle = result.run_handle
    if handle is None:
        raise RunnerResponseBindingError("runner_submit_missing_handle")
    return handle


@dataclass
class _ActiveRun:
    """State required to delegate later lifecycle calls to the real runner."""

    task_id: str
    authorization: ComputeAuthorization
    run_handle: RunHandle
    collection_package: CollectionPackage
    last_status: RunnerQueueStatus
    submit_request: RunnerSubmitRequest
    dispatch_request: RunnerDispatchRequest | None = None
    materialized_dispatch_sha256: str | None = None
    authorization_binding: QueueTaskAuthorizationBinding | None = None


class SshSlurmEngineRunnerAdapter(EngineRunnerPort):
    """Adapter to use SshSlurmRunner as an EngineRunnerPort.

    This adapter bridges the RunnerPort interface (which uses rich request/result
    objects with authorization, execution packages, and artifact bundles) to the
    simpler EngineRunnerPort interface (which uses task payloads and basic status).

    The adapter accepts an embedded materialized payload or an explicitly
    configured application materializer for a durable claim-bound dispatch.
    It does not invent authorization, execution packages, inputs or evidence.
    Every lifecycle call delegates the saved context to the underlying runner.
    """

    def __init__(
        self,
        *,
        ssh_slurm_runner: RunnerPort,
        engine_family: str,
        supported_profiles: tuple[str, ...],
        max_concurrent: int = 10,
        state_store: DurableStateStorePort | None = None,
        state_namespace: str | None = None,
        lifecycle_authorization_resolver: LifecycleAuthorizationResolver | None = None,
        dispatch_materializer: RunnerDispatchMaterializerPort | None = None,
    ) -> None:
        """Initialize the adapter.

        Args:
            ssh_slurm_runner: The underlying SSH/SLURM runner
            engine_family: Engine family this adapter serves (vasp, gaussian, etc.)
            supported_profiles: Runner profiles this adapter supports
            max_concurrent: Maximum concurrent runs
            state_store: Optional shared durable-state port for adapter context
            state_namespace: Explicit stable adapter identity in that store
            lifecycle_authorization_resolver: Application callback resolving current
                authority for a copied handle and action on every lifecycle call
            dispatch_materializer: Optional trusted application port validating
                fixed task sources and producing the full runnable context. It
                requires durable mode and must never execute or mutate remotely.

        All three persistence arguments must be supplied together. The underlying
        runner must independently support durable recovery. Pending submissions
        never retry automatically; restored runs occupy capacity until freshly
        observed terminal without an error. Dispatcher routing is separate.
        """
        supplied = (
            state_store is not None,
            state_namespace is not None,
            lifecycle_authorization_resolver is not None,
        )
        if any(supplied) and not all(supplied):
            raise ValueError(
                "durable adapter requires store, namespace and lifecycle authorization resolver"
            )
        if lifecycle_authorization_resolver is not None and not callable(
            lifecycle_authorization_resolver
        ):
            raise ValueError("lifecycle authorization resolver must be callable")
        self._journal = (
            RunnerAdapterJournal(
                state_store=state_store,
                state_namespace=state_namespace,
                engine_family=engine_family,
                supported_profiles=supported_profiles,
                max_concurrent=max_concurrent,
            )
            if state_store is not None and state_namespace is not None
            else None
        )
        self._lifecycle_authorization_resolver = lifecycle_authorization_resolver
        if dispatch_materializer is not None and (
            self._journal is None
            or not isinstance(dispatch_materializer, RunnerDispatchMaterializerPort)
            or not callable(dispatch_materializer.materialize_dispatch)
        ):
            raise ValueError("dispatch materializer requires durable adapter and explicit port")
        self._dispatch_materializer = dispatch_materializer
        self._runner = ssh_slurm_runner
        self._engine_family = engine_family
        self._supported_profiles = supported_profiles
        self._max_concurrent = max_concurrent
        self._active_runs: dict[str, _ActiveRun] = {}
        self._observed_runs: set[str] = set()

    def submit_task(
        self,
        *,
        task_id: str,
        runner_profile_ref: str,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef | None,
        resource_hints: dict[str, Any],
        dispatch_request: RunnerDispatchRequest | None = None,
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
            if self._journal is None and len(self._active_runs) >= self._max_concurrent:
                raise ValueError("No available capacity")
            expected_request, collection_package = self._submission_context(
                task_id=task_id,
                runner_profile_ref=runner_profile_ref,
                task_payload=task_payload,
                authorization_ref=authorization_ref,
            )
            if dispatch_request is not None:
                dispatch_request = _checked_recovery_dispatch_request(dispatch_request)
                if (
                    dispatch_request.engine_family != self._engine_family
                    or dispatch_request.task_id != task_id
                    or dispatch_request.runner_profile_ref != runner_profile_ref
                    or dispatch_request.authorization_ref != authorization_ref
                    or _context_identity(dispatch_request)
                    != _context_identity(
                        dispatch_request.model_copy(
                            update={"task_payload": task_payload, "resource_hints": resource_hints}
                        )
                    )
                ):
                    raise ValueError("dispatch context does not match submitted arguments")
        except ValueError as exc:
            # No underlying submission has been called in this preflight block.
            raise RunnerSubmissionRejectedError(str(exc)) from None

        return self._submit_context(expected_request, collection_package, dispatch_request)

    def _submit_context(
        self,
        expected_request: RunnerSubmitRequest,
        collection_package: CollectionPackage,
        dispatch_request: RunnerDispatchRequest | None,
        materialized_dispatch_sha256: str | None = None,
        authorization_binding: QueueTaskAuthorizationBinding | None = None,
    ) -> str:
        submit_request = expected_request.model_copy(deep=True)
        task_id = expected_request.input_bundle.task_id
        if self._journal is not None:
            replay = self._reserve_submission(
                expected_request,
                collection_package,
                dispatch_request,
                materialized_dispatch_sha256,
                authorization_binding,
            )
            if replay is not None:
                return replay

        # Submit to underlying runner
        result = validate_runner_submit_result(
            self._runner.submit(submit_request), request=expected_request
        )
        run_id = _submitted_handle(result).run_id
        if self._journal is not None:
            self._persist_submission(
                expected_request,
                collection_package,
                result,
                dispatch_request,
                materialized_dispatch_sha256,
                authorization_binding,
            )
        existing = self._active_runs.get(run_id)
        if existing is not None:
            if (
                _context_identity(existing.run_handle) != _context_identity(result.run_handle)
                or _context_identity(existing.collection_package)
                != _context_identity(collection_package)
                or _context_identity(existing.dispatch_request)
                != _context_identity(dispatch_request)
                or existing.materialized_dispatch_sha256 != materialized_dispatch_sha256
                or _context_identity(existing.authorization_binding)
                != _context_identity(authorization_binding)
                or _context_identity(existing.submit_request, exclude={"requested_at"})
                != _context_identity(expected_request, exclude={"requested_at"})
            ):
                raise RunnerResponseBindingError("runner_submit_run_conflict")
            # An identical idempotent reply cannot regress an observed state.
            return run_id

        # Track the real handle and the declared collection plan for later calls.
        self._active_runs[run_id] = _ActiveRun(
            task_id=task_id,
            authorization=expected_request.authorization,
            run_handle=_submitted_handle(result),
            collection_package=collection_package,
            last_status=result.queue_status,
            submit_request=expected_request,
            dispatch_request=dispatch_request,
            materialized_dispatch_sha256=materialized_dispatch_sha256,
            authorization_binding=authorization_binding,
        )

        return run_id

    def submit_dispatch(self, request: RunnerDispatchRequest) -> str:
        """Freeze original source and runnable context before the ordinary submit."""
        checked = _checked_recovery_dispatch_request(request)
        if (
            checked.engine_family != self._engine_family
            or checked.runner_profile_ref not in self._supported_profiles
        ):
            raise RunnerSubmissionRejectedError("materialization engine or profile mismatch")
        if self._journal is not None:
            _, snapshot = self._refresh_runs()
            existing = snapshot.entries.get(checked.task_id)
            if existing is not None and existing.materialized_dispatch_sha256 is not None:
                if existing.dispatch_request is None or runner_dispatch_request_sha256(
                    existing.dispatch_request
                ) != runner_dispatch_request_sha256(checked):
                    raise ValueError("runner adapter original dispatch conflict")
                # Replaying an accepted or uncertain source never invokes a
                # potentially changed application materializer a second time.
                self._check_current_authorization(
                    existing.request.authorization, existing.request, "run.submit"
                )
                if existing.result is None:
                    raise RuntimeError(
                        "runner adapter submission pending; do not rematerialize or resubmit"
                    )
                return _submitted_handle(existing.result).run_id
            if existing is not None and self._dispatch_materializer is not None:
                raise ValueError("existing submission does not belong to materialization path")
        if self._dispatch_materializer is not None:
            raw = self._dispatch_materializer.materialize_dispatch(checked.model_copy(deep=True))
            try:
                if not isinstance(raw, RunnerDispatchMaterialization):
                    raise ValueError("materialization result type invalid")
                resolved = RunnerDispatchMaterialization.model_validate_json(raw.model_dump_json())
                digest = runner_dispatch_request_sha256(checked)
                if resolved.dispatch_request_sha256 != digest:
                    raise ValueError("materialization original dispatch mismatch")
                # Reuse the durable entry's request/authority/collection binding
                # gates before reserving anything or calling the lower runner.
                entry = AdapterRunEntry(
                    request=resolved.submit_request,
                    collection_package=resolved.collection_package,
                    dispatch_request=checked,
                    materialized_dispatch_sha256=digest,
                    authorization_binding=resolved.authorization_binding,
                )
            except (ValueError, TypeError) as exc:
                raise RunnerSubmissionRejectedError("invalid dispatch materialization") from exc
            return self._submit_context(
                entry.request,
                entry.collection_package,
                checked,
                digest,
                entry.authorization_binding,
            )
        return self.submit_task(
            task_id=checked.task_id,
            runner_profile_ref=checked.runner_profile_ref,
            task_payload=checked.task_payload,
            authorization_ref=checked.authorization_ref,
            resource_hints=checked.resource_hints,
            dispatch_request=checked,
        )

    def recover_accepted_submission(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | None:
        """Read a saved exact claim and materialized context; no runner or authority calls."""
        checked = _checked_recovery_dispatch_request(request)
        if checked.engine_family != self._engine_family:
            raise ValueError("recovery engine mismatch")
        if self._journal is None:
            return None
        _, snapshot = self._refresh_runs()
        entry = snapshot.entries.get(checked.task_id)
        if entry is None or entry.result is None or entry.dispatch_request is None:
            return None
        if _context_identity(entry.dispatch_request, exclude={"requested_at"}) != _context_identity(
            checked, exclude={"requested_at"}
        ):
            raise ValueError("accepted dispatch context conflict")
        if entry.materialized_dispatch_sha256 is None:
            expected, collection = self._submission_context(
                task_id=checked.task_id,
                runner_profile_ref=checked.runner_profile_ref,
                task_payload=checked.task_payload,
                authorization_ref=checked.authorization_ref,
            )
            if _context_identity(expected, exclude={"requested_at"}) != _context_identity(
                entry.request, exclude={"requested_at"}
            ) or _context_identity(collection) != _context_identity(entry.collection_package):
                raise ValueError("accepted materialized or collection context conflict")
        result = validate_runner_submit_result(entry.result, request=entry.request)
        return RunnerDispatchReceipt(
            task_id=checked.task_id,
            run_id=_submitted_handle(result).run_id,
            engine_family=checked.engine_family,
            runner_profile_ref=checked.runner_profile_ref,
            initial_state=result.queue_status.state,
            dispatched_at=result.queue_status.observed_at,
            dispatch_claim_id=checked.dispatch_claim_id,
            queue_task_spec_sha256=checked.queue_task_spec_sha256,
            runner_metadata={
                "acceptance_source": RUNNER_ADAPTER_STATE_VERSION,
                "acceptance_sha256": durable_state_payload_sha256(result.model_dump(mode="json")),
                "initial_status_verified": False,
                "acceptance_observation": "historical",
            },
        )

    def _submission_context(
        self,
        *,
        task_id: str,
        runner_profile_ref: str,
        task_payload: dict[str, Any],
        authorization_ref: DomainRef | None,
    ) -> tuple[RunnerSubmitRequest, CollectionPackage]:
        """Reconstruct the original materialized context without checking new authority."""
        if runner_profile_ref not in self._supported_profiles:
            raise ValueError(f"Profile '{runner_profile_ref}' not supported")

        authorization = self._resolve_authorization(task_payload, authorization_ref)
        if authorization_ref is None:
            raise ValueError("authorization_reference_invalid")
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
            raise ValueError("execution_package.runner_profile_ref must match runner_profile_ref")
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
        return expected_request, collection_package

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        """Get execution status.

        Args:
            run_id: Execution identifier

        Returns:
            Current execution status

        Raises:
            ValueError: If run_id not found
        """
        record = self._active_run(run_id)
        status = self._runner.poll(
            RunnerPollRequest(
                run_handle=record.run_handle.model_copy(deep=True),
                authorization=self._current_authorization(record, "run.observe"),
                requested_at=datetime.now(UTC),
            )
        )
        status = validate_runner_queue_status(status, run_id=run_id)
        record.last_status = status.model_copy(deep=True)
        self._observed_runs.add(run_id)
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
        record = self._active_run(run_id)
        result = self._runner.cancel(
            RunnerCancelRequest(
                request_id=f"cancel_req.{run_id}",
                run_handle=record.run_handle.model_copy(deep=True),
                authorization=self._current_authorization(record, "run.cancel"),
                reason="campaign dispatcher cancellation",
                requested_at=datetime.now(UTC),
            )
        )
        result = validate_runner_cancel_result(
            result, request_id=f"cancel_req.{run_id}", run_handle=record.run_handle
        )
        record.last_status = result.queue_status.model_copy(deep=True)
        self._observed_runs.add(run_id)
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
        record = self._active_run(run_id)
        status = self.get_status(run_id)
        if self._journal is not None and status.failure is not None:
            raise ValueError(f"Run {run_id} observation requires reconciliation")
        if not status.is_terminal:
            raise ValueError(f"Run {run_id} is not in a terminal state")
        collection_package = record.collection_package.model_copy(
            update={"execution_attempt_ref": DomainRef(ref_id=run_id, ref_type="run")},
            deep=True,
        )
        result = self._runner.collect_artifacts(
            RunnerArtifactCollectionRequest(
                request_id=f"collect_req.{run_id}",
                run_handle=record.run_handle.model_copy(deep=True),
                authorization=self._current_authorization(record, "run.collect"),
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
                    run_handle=record.run_handle.model_copy(deep=True),
                    authorization=self._current_authorization(record, "run.logs"),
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
        pending_count = 0
        if self._journal is not None:
            _, snapshot = self._refresh_runs()
            pending_count = sum(entry.result is None for entry in snapshot.entries.values())
        active_count = pending_count + self._active_count()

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
        authorization_ref: DomainRef | None,
    ) -> ComputeAuthorization:
        """Require the authorization already resolved by the dispatch authority."""
        if authorization_ref is None:
            raise ValueError("authorization_reference_invalid")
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
        if self._journal is not None:
            self._refresh_runs()
        try:
            return self._active_runs[run_id]
        except KeyError as exc:
            raise ValueError(f"Run {run_id} not found") from exc

    def _refresh_runs(self) -> tuple[int, AdapterSnapshot]:
        assert self._journal is not None
        revision, snapshot = self._journal.read()
        restored = {}
        for entry in snapshot.entries.values():
            if entry.result is None:
                continue
            handle = _submitted_handle(entry.result)
            existing = self._active_runs.get(handle.run_id)
            if existing is not None:
                if (
                    _context_identity(existing.run_handle) != _context_identity(handle)
                    or _context_identity(existing.submit_request)
                    != _context_identity(entry.request)
                    or _context_identity(existing.collection_package)
                    != _context_identity(entry.collection_package)
                    or _context_identity(existing.dispatch_request)
                    != _context_identity(entry.dispatch_request)
                    or existing.materialized_dispatch_sha256 != entry.materialized_dispatch_sha256
                    or _context_identity(existing.authorization_binding)
                    != _context_identity(entry.authorization_binding)
                ):
                    raise ValueError("runner adapter cached context conflict")
                restored[handle.run_id] = existing
            else:
                restored[handle.run_id] = _ActiveRun(
                    task_id=entry.request.input_bundle.task_id,
                    authorization=entry.request.authorization.model_copy(deep=True),
                    run_handle=handle.model_copy(deep=True),
                    collection_package=entry.collection_package.model_copy(deep=True),
                    last_status=entry.result.queue_status.model_copy(deep=True),
                    submit_request=entry.request.model_copy(deep=True),
                    dispatch_request=(
                        entry.dispatch_request.model_copy(deep=True)
                        if entry.dispatch_request is not None
                        else None
                    ),
                    materialized_dispatch_sha256=entry.materialized_dispatch_sha256,
                    authorization_binding=(
                        entry.authorization_binding.model_copy(deep=True)
                        if entry.authorization_binding is not None
                        else None
                    ),
                )
        if set(self._active_runs) - set(restored):
            raise ValueError("runner adapter accepted context disappeared")
        self._active_runs = restored
        return revision, snapshot

    def _reserve_submission(
        self,
        request: RunnerSubmitRequest,
        collection: CollectionPackage,
        dispatch_request: RunnerDispatchRequest | None = None,
        materialized_dispatch_sha256: str | None = None,
        authorization_binding: QueueTaskAuthorizationBinding | None = None,
    ) -> str | None:
        assert self._journal is not None
        self._check_current_authorization(request.authorization, request, "run.submit")
        task_id = request.input_bundle.task_id
        for _ in range(4):
            revision, snapshot = self._refresh_runs()
            existing = snapshot.entries.get(task_id)
            if existing is not None:
                if (
                    _context_identity(existing.request, exclude={"requested_at"})
                    != _context_identity(request, exclude={"requested_at"})
                    or _context_identity(existing.collection_package)
                    != _context_identity(collection)
                    or existing.materialized_dispatch_sha256 != materialized_dispatch_sha256
                    or _context_identity(existing.authorization_binding)
                    != _context_identity(authorization_binding)
                    or _context_identity(existing.dispatch_request, exclude={"requested_at"})
                    != _context_identity(dispatch_request, exclude={"requested_at"})
                ):
                    raise ValueError("runner adapter submission context conflict")
                if existing.result is None:
                    raise RuntimeError("runner adapter submission unresolved; do not resubmit")
                return _submitted_handle(existing.result).run_id
            pending = sum(entry.result is None for entry in snapshot.entries.values())
            active = self._active_count()
            if pending + active >= self._max_concurrent:
                raise RunnerSubmissionRejectedError("No available capacity")
            entries = {
                **snapshot.entries,
                task_id: AdapterRunEntry(
                    request=request,
                    collection_package=collection,
                    dispatch_request=dispatch_request,
                    materialized_dispatch_sha256=materialized_dispatch_sha256,
                    authorization_binding=authorization_binding,
                ),
            }
            if self._journal.write(
                revision,
                snapshot.model_copy(update={"entries": entries}),
                task_id=task_id,
                exclusive=True,
            ):
                return None
        raise RuntimeError("runner adapter intent contention; do not resubmit")

    def _persist_submission(
        self,
        request: RunnerSubmitRequest,
        collection: CollectionPackage,
        result: RunnerSubmitResult,
        dispatch_request: RunnerDispatchRequest | None = None,
        materialized_dispatch_sha256: str | None = None,
        authorization_binding: QueueTaskAuthorizationBinding | None = None,
    ) -> None:
        assert self._journal is not None
        task_id = request.input_bundle.task_id
        for _ in range(4):
            revision, snapshot = self._journal.read()
            entry = snapshot.entries.get(task_id)
            if (
                entry is None
                or _context_identity(entry.request) != _context_identity(request)
                or _context_identity(entry.collection_package) != _context_identity(collection)
                or _context_identity(entry.dispatch_request) != _context_identity(dispatch_request)
                or entry.materialized_dispatch_sha256 != materialized_dispatch_sha256
                or _context_identity(entry.authorization_binding)
                != _context_identity(authorization_binding)
            ):
                raise RuntimeError(
                    "runner adapter original intent missing or changed; do not resubmit"
                )
            if entry.result is not None:
                if _context_identity(entry.result) != _context_identity(result):
                    raise RunnerResponseBindingError("runner_submit_run_conflict")
                return
            accepted = entry.model_copy(update={"result": result})
            entries = {**snapshot.entries, task_id: accepted}
            if self._journal.write(
                revision,
                snapshot.model_copy(update={"entries": entries}),
                task_id=task_id,
                exclusive=False,
            ):
                return
        raise RuntimeError("runner adapter result contention; do not resubmit")

    def _current_authorization(self, record: _ActiveRun, action: str) -> ComputeAuthorization:
        resolver = self._lifecycle_authorization_resolver
        if resolver is None:
            return record.authorization.model_copy(deep=True)
        raw = resolver(record.run_handle.model_copy(deep=True), action)
        if not isinstance(raw, ComputeAuthorization):
            raise ValueError("current lifecycle authorization unavailable")
        current = ComputeAuthorization.model_validate_json(raw.model_dump_json(warnings=False))
        self._check_current_authorization(current, record.submit_request, action)
        # Resolving authority may involve application I/O. Recheck the saved
        # context before issuing the corresponding lifecycle request.
        self._refresh_runs()
        return current

    def _active_count(self) -> int:
        return sum(
            not record.last_status.is_terminal
            or (
                self._journal is not None
                and (run_id not in self._observed_runs or record.last_status.failure is not None)
            )
            for run_id, record in self._active_runs.items()
        )

    @staticmethod
    def _check_current_authorization(
        current: ComputeAuthorization, request: RunnerSubmitRequest, action: str
    ) -> None:
        expires = current.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=UTC)
        if (
            not current.authorization_ticket_ref
            or action not in current.allowed_actions
            or request.runner_profile_id not in current.allowed_runner_profiles
            or current.target_environment != request.authorization.target_environment
            or expires <= datetime.now(UTC)
        ):
            raise ValueError("current lifecycle authorization denied")


def create_ssh_slurm_engine_runner(
    *,
    ssh_slurm_runner: RunnerPort,
    engine_family: str,
    supported_profiles: tuple[str, ...],
    max_concurrent: int = 10,
    state_store: DurableStateStorePort | None = None,
    state_namespace: str | None = None,
    lifecycle_authorization_resolver: LifecycleAuthorizationResolver | None = None,
    dispatch_materializer: RunnerDispatchMaterializerPort | None = None,
) -> EngineRunnerPort:
    """Factory function to create an SSH/SLURM engine runner adapter.

    This is a convenience function for creating adapters in production code.

    Args:
        ssh_slurm_runner: The underlying SSH/SLURM runner
        engine_family: Engine family (vasp, gaussian, md, ml)
        supported_profiles: Runner profiles to support
        max_concurrent: Maximum concurrent runs
        state_store: Optional durable-state port, paired with namespace and resolver
        state_namespace: Stable adapter identity for restoring the same context
        lifecycle_authorization_resolver: Current authority callback for each action
        dispatch_materializer: Optional application-owned source validation and
            materialization port; requires durable mode, never loaded from tasks

    Durable recovery requires all three optional arguments and a separately
    durable underlying runner. Historical tickets do not authorize new actions.
    The dispatcher must also restore its route to this adapter independently.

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
        state_store=state_store,
        state_namespace=state_namespace,
        lifecycle_authorization_resolver=lifecycle_authorization_resolver,
        dispatch_materializer=dispatch_materializer,
    )
