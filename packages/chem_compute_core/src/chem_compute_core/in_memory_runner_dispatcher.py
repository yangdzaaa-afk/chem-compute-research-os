"""Local runner dispatcher with optional explicit durable dispatch context.

This implementation provides a thread-safe, in-memory runner dispatcher that
routes tasks to registered engine runners.
"""

from __future__ import annotations

import threading
import uuid
from datetime import UTC, datetime
from typing import Any

from chem_compute_core._queue_authorization import (
    AuthorizationTicketResolver,
    LocalOperationAuthorization,
    OperationAuthorizer,
)
from chem_compute_core._runner_dispatch_state import RunnerDispatchJournal, _json_identity
from chem_compute_core.contracts import RunnerQueueState, RunnerQueueStatus
from chem_compute_core.durable_state import DurableStateStorePort
from chem_compute_core.runner_dispatcher import (
    EngineDispatchRecoveryPort,
    EngineRunnerPort,
    RunnerCapabilities,
    RunnerDispatcherPort,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerDispatchRequest,
    RunnerSubmissionRejectedError,
    _checked_recovery_dispatch_request,
    _checked_submission_run_id,
    _initial_runner_observation,
    _submission_uncertain,
    validate_runner_queue_status,
)


class InMemoryRunnerDispatcher(RunnerDispatcherPort):
    """Thread-safe in-memory runner dispatcher implementation.

    This implementation routes tasks to registered engine-specific runners
    and tracks their execution status.
    """

    def __init__(
        self,
        *,
        skip_authorization: bool = True,
        authorization_ticket_resolver: AuthorizationTicketResolver | None = None,
        target_environment: str = "development",
        state_store: DurableStateStorePort | None = None,
        state_namespace: str | None = None,
        operation_authorizer: OperationAuthorizer | None = None,
    ) -> None:
        """Initialize in-memory runner dispatcher.

        Args:
            skip_authorization: If True, skip authorization validation (default for testing)
            authorization_ticket_resolver: Trusted application lookup, never task JSON.
            target_environment: Trusted operation scope matched to the current ticket.
            state_store: Optional shared durable-state port for intent and routes.
            state_namespace: Stable identity, required together with state_store.

        Durable mode requires strict current dispatch authorization. Applications
        re-register trusted runners on restart; those runners independently own
        their recovery and current lifecycle authority. Unresolved intents never
        automatically resubmit. Without store/namespace, behavior stays in memory.
        """
        if (state_store is None) != (state_namespace is None):
            raise ValueError("durable dispatcher requires store and namespace together")
        if state_store is not None and skip_authorization:
            raise ValueError("durable dispatcher requires strict dispatch authorization")
        self._runners: dict[str, EngineRunnerPort] = {}
        self._runner_heartbeats: dict[str, datetime] = {}
        self._unhealthy_runners: set[str] = set()
        self._dispatches: dict[str, tuple[str, str]] = {}  # run_id -> (task_id, engine_family)
        self._lock = threading.RLock()
        self._authorization = LocalOperationAuthorization(
            skip_authorization=skip_authorization,
            authorization_ticket_resolver=authorization_ticket_resolver,
            target_environment=target_environment,
            operation_authorizer=operation_authorizer,
        )
        self._journal = (
            RunnerDispatchJournal(
                store=state_store,
                namespace=state_namespace,
                target_environment=target_environment,
            )
            if state_store is not None and state_namespace is not None
            else None
        )

    def register_runner(self, engine_family: str, runner: EngineRunnerPort) -> None:
        """Register an engine-specific runner.

        Args:
            engine_family: Engine family identifier (vasp, gaussian, md, ml)
            runner: Runner implementation for this engine
        """
        with self._lock:
            self._runners[engine_family] = runner
            self._runner_heartbeats[engine_family] = datetime.now(UTC)
            self._unhealthy_runners.discard(engine_family)

    def update_runner_heartbeat(self, *, engine_family: str) -> None:
        with self._lock:
            if engine_family not in self._runners:
                raise ValueError("runner_not_registered")
            self._runner_heartbeats[engine_family] = datetime.now(UTC)
            self._unhealthy_runners.discard(engine_family)

    def cleanup_stale_runners(self, *, stale_threshold_seconds: int = 300) -> int:
        if stale_threshold_seconds <= 0:
            raise ValueError("stale_threshold_must_be_positive")
        with self._lock:
            now = datetime.now(UTC)
            stale = {
                engine
                for engine, heartbeat in self._runner_heartbeats.items()
                if (now - heartbeat).total_seconds() > stale_threshold_seconds
            }
            count = len(stale - self._unhealthy_runners)
            self._unhealthy_runners.update(stale)
            return count

    def dispatch_task(
        self,
        request: RunnerDispatchRequest,
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure:
        """Dispatch a task to the appropriate runner.

        Revalidates runner.dispatch independently before capability checks and
        immediately before submission. The resolver and runner are not one
        transaction, and engine commands retain their own authorization gate.
        Strict requests require explicit positive CPU and walltime budgets;
        existing queue budget aliases are accepted without adding defaults.
        """
        authorized = self._authorized_dispatch_request(request)
        if isinstance(authorized, RunnerDispatchFailure):
            return authorized
        request = authorized

        if self._journal is not None:
            try:
                request = RunnerDispatchRequest.model_validate_json(request.model_dump_json())
            except (TypeError, ValueError):
                return RunnerDispatchFailure(
                    task_id=request.task_id,
                    engine_family=request.engine_family,
                    runner_profile_ref=request.runner_profile_ref,
                    failure_kind="invalid_payload",
                    failure_message="Durable dispatch requires a serializable request.",
                    retryable=False,
                )

        with self._lock:
            if self._journal is not None:
                replay = self._durable_replay(request)
                if replay is not None:
                    return replay

            # Find runner for this engine family
            runner = self._runners.get(request.engine_family)
            if request.engine_family in self._unhealthy_runners:
                raise ValueError("runner_heartbeat_stale")
            if runner is None:
                return RunnerDispatchFailure(
                    task_id=request.task_id,
                    engine_family=request.engine_family,
                    runner_profile_ref=request.runner_profile_ref,
                    failure_kind="runner_unavailable",
                    failure_message=f"No runner registered for engine family '{request.engine_family}'",
                    retryable=False,
                )

            # Check runner capabilities
            try:
                capabilities = runner.get_capabilities()
                if not capabilities.healthy:
                    return RunnerDispatchFailure(
                        task_id=request.task_id,
                        engine_family=request.engine_family,
                        runner_profile_ref=request.runner_profile_ref,
                        failure_kind="runner_unavailable",
                        failure_message=f"Runner for '{request.engine_family}' is unhealthy",
                        retryable=True,
                    )

                if capabilities.available_capacity <= 0:
                    return RunnerDispatchFailure(
                        task_id=request.task_id,
                        engine_family=request.engine_family,
                        runner_profile_ref=request.runner_profile_ref,
                        failure_kind="runner_unavailable",
                        failure_message=f"Runner for '{request.engine_family}' has no available capacity",
                        retryable=True,
                    )

                if request.runner_profile_ref not in capabilities.supported_profiles:
                    return RunnerDispatchFailure(
                        task_id=request.task_id,
                        engine_family=request.engine_family,
                        runner_profile_ref=request.runner_profile_ref,
                        failure_kind="invalid_profile",
                        failure_message=f"Profile '{request.runner_profile_ref}' not supported by runner",
                        retryable=False,
                    )

            except Exception as e:
                return RunnerDispatchFailure(
                    task_id=request.task_id,
                    engine_family=request.engine_family,
                    runner_profile_ref=request.runner_profile_ref,
                    failure_kind="runner_error",
                    failure_message=f"Failed to check runner capabilities: {e}",
                    retryable=True,
                )

            # Capability queries may take time or observe revocation. Resolve
            # again before submission and use the validated request snapshot.
            authorized = self._authorized_dispatch_request(request)
            if isinstance(authorized, RunnerDispatchFailure):
                return authorized
            request = authorized

            if self._journal is not None:
                try:
                    if not self._journal.reserve(request):
                        return self._durable_replay(request) or _submission_uncertain(request)
                    # Storage can involve I/O; revalidate authority and original
                    # intent immediately before giving the runner a copied payload.
                    authorized = self._authorized_dispatch_request(request)
                    if isinstance(authorized, RunnerDispatchFailure):
                        return authorized
                    existing = self._journal.existing(request)
                    if existing is None or existing.outcome is not None:
                        return _submission_uncertain(request)
                except Exception:
                    return _submission_uncertain(request)

            expected_request = request
            if self._journal is not None:
                expected_request = request.model_copy(deep=True)
                request = request.model_copy(deep=True)

            # Submit task to runner
            try:
                run_id = (
                    runner.submit_dispatch(request)
                    if self._journal is not None
                    and request.dispatch_claim_id is not None
                    and request.queue_task_spec_sha256 is not None
                    and isinstance(runner, EngineDispatchRecoveryPort)
                    else runner.submit_task(
                        task_id=request.task_id,
                        runner_profile_ref=request.runner_profile_ref,
                        task_payload=request.task_payload,
                        authorization_ref=request.authorization_ref,
                        resource_hints=request.resource_hints,
                    )
                )

            except RunnerSubmissionRejectedError:
                rejected = RunnerDispatchFailure(
                    task_id=expected_request.task_id,
                    engine_family=expected_request.engine_family,
                    runner_profile_ref=expected_request.runner_profile_ref,
                    failure_kind="submission_rejected",
                    failure_message="Runner rejected the task before submission.",
                    retryable=False,
                )
                if self._journal is not None:
                    try:
                        self._journal.complete(expected_request, rejected)
                    except Exception:
                        return _submission_uncertain(expected_request)
                return rejected
            except Exception:
                return _submission_uncertain(expected_request)

            request = expected_request

            # A returned identifier is only usable when it cannot overwrite a
            # previously tracked execution, including one from another engine.
            try:
                run_id = _checked_submission_run_id(run_id)
                if run_id in self._dispatches:
                    return _submission_uncertain(request)
            except ValueError:
                return _submission_uncertain(request)
            if self._journal is None:
                self._dispatches[run_id] = (request.task_id, request.engine_family)
            initial_state, metadata = _initial_runner_observation(runner, run_id)
            receipt = RunnerDispatchReceipt(
                task_id=request.task_id,
                run_id=run_id,
                engine_family=request.engine_family,
                runner_profile_ref=request.runner_profile_ref,
                initial_state=initial_state,
                dispatched_at=datetime.now(UTC),
                runner_metadata=metadata,
                dispatch_claim_id=request.dispatch_claim_id,
                queue_task_spec_sha256=request.queue_task_spec_sha256,
            )
            if self._journal is not None:
                try:
                    self._journal.complete(request, receipt)
                except Exception:
                    return _submission_uncertain(request)
            self._dispatches[run_id] = (request.task_id, request.engine_family)
            return receipt

    def _authorized_dispatch_request(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchRequest | RunnerDispatchFailure:
        try:
            return self._authorization.authorize(request, action="runner.dispatch")
        except ValueError as exc:
            return RunnerDispatchFailure(
                task_id=request.task_id,
                engine_family=request.engine_family,
                runner_profile_ref=request.runner_profile_ref,
                failure_kind="authorization_denied",
                failure_message=str(exc),
                retryable=False,
            )

    def get_runner_status(
        self,
        *,
        run_id: str,
    ) -> RunnerQueueStatus:
        """Get current status of a dispatched run."""
        with self._lock:
            if self._journal is not None:
                runner = self._restored_runner(run_id)
                return validate_runner_queue_status(runner.get_status(run_id), run_id=run_id)
            dispatch_info = self._dispatches.get(run_id)
            if dispatch_info is None:
                raise ValueError(f"Run {run_id} not found")

            _task_id, engine_family = dispatch_info
            registered = self._runners.get(engine_family)
            if registered is None:
                raise ValueError(f"Runner for engine '{engine_family}' no longer available")

            return validate_runner_queue_status(registered.get_status(run_id), run_id=run_id)

    def cancel_run(
        self,
        *,
        run_id: str,
    ) -> RunnerQueueStatus:
        """Cancel a running task."""
        with self._lock:
            if self._journal is not None:
                runner = self._restored_runner(run_id)
                return validate_runner_queue_status(runner.cancel(run_id), run_id=run_id)
            dispatch_info = self._dispatches.get(run_id)
            if dispatch_info is None:
                raise ValueError(f"Run {run_id} not found")

            _task_id, engine_family = dispatch_info
            registered = self._runners.get(engine_family)
            if registered is None:
                raise ValueError(f"Runner for engine '{engine_family}' no longer available")

            return validate_runner_queue_status(registered.cancel(run_id), run_id=run_id)

    def get_capabilities(
        self,
        *,
        engine_family: str,
    ) -> tuple[RunnerCapabilities, ...]:
        """Get capabilities of runners for the given engine family."""
        with self._lock:
            runner = self._runners.get(engine_family)
            if runner is None:
                return ()

            try:
                capabilities = runner.get_capabilities()
                return (
                    capabilities.model_copy(update={"healthy": False})
                    if engine_family in self._unhealthy_runners
                    else capabilities,
                )
            except Exception:
                return ()

    def collect_artifacts(
        self,
        *,
        run_id: str,
    ) -> tuple[str, ...]:
        """Collect evidence artifacts from a completed run."""
        with self._lock:
            if self._journal is not None:
                return self._restored_runner(run_id).collect_artifacts(run_id)
            dispatch_info = self._dispatches.get(run_id)
            if dispatch_info is None:
                raise ValueError(f"Run {run_id} not found")

            _task_id, engine_family = dispatch_info
            runner = self._runners.get(engine_family)
            if runner is None:
                raise ValueError(f"Runner for engine '{engine_family}' no longer available")

            return runner.collect_artifacts(run_id)

    def _restored_runner(self, run_id: str) -> EngineRunnerPort:
        assert self._journal is not None
        entry = self._journal.route(run_id)
        runner = self._runners.get(entry.request.engine_family)
        if runner is None:
            raise ValueError(
                f"Runner for engine '{entry.request.engine_family}' no longer available"
            )
        capabilities = RunnerCapabilities.model_validate_json(
            runner.get_capabilities().model_dump_json()
        )
        if (
            capabilities.engine_family != entry.request.engine_family
            or entry.request.runner_profile_ref not in capabilities.supported_profiles
        ):
            raise ValueError("restored runner does not support saved engine/profile")
        if _json_identity(self._journal.route(run_id)) != _json_identity(entry):
            raise ValueError("dispatch route changed during runner resolution")
        return runner

    def recover_dispatch(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure | None:
        """Read an exact original claim without submitting or resolving new authority.

        Queue mutation still requires its current queue.dispatch authorization;
        later runner actions independently require current lifecycle authority.
        """
        checked = _checked_recovery_dispatch_request(request)
        if self._journal is None:
            return None
        with self._lock:
            entry = self._journal.existing(checked)
            return entry.outcome.model_copy(deep=True) if entry and entry.outcome else None

    def reconcile_dispatch(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure | None:
        """Repair only a reserved original intent from an exact saved acceptance."""
        checked = _checked_recovery_dispatch_request(request)
        if self._journal is None:
            return None
        with self._lock:
            self._authorization.authorize(checked, action="runner.dispatch")
            entry = self._journal.existing(checked)
            if entry is None:
                return None
            if entry.outcome is not None:
                return entry.outcome.model_copy(deep=True)
            runner = self._runners.get(checked.engine_family)
            if not isinstance(runner, EngineDispatchRecoveryPort):
                return None
            raw = runner.recover_accepted_submission(checked.model_copy(deep=True))
            if raw is None:
                return None
            if not isinstance(raw, RunnerDispatchReceipt):
                raise ValueError("reconciled acceptance invalid")
            receipt = RunnerDispatchReceipt.model_validate_json(raw.model_dump_json())
            if receipt.contract_version != checked.contract_version or any(
                getattr(receipt, key) != getattr(checked, key)
                for key in (
                    "task_id",
                    "engine_family",
                    "runner_profile_ref",
                    "dispatch_claim_id",
                    "queue_task_spec_sha256",
                )
            ):
                raise ValueError("reconciled acceptance binding mismatch")
            _checked_submission_run_id(receipt.run_id)
            # Reader and authorization callbacks may involve I/O. Revalidate
            # both current authority and the complete original intent first.
            self._authorization.authorize(checked, action="runner.dispatch")
            confirmed = runner.recover_accepted_submission(checked.model_copy(deep=True))
            if not isinstance(confirmed, RunnerDispatchReceipt):
                raise ValueError("reconciled acceptance changed during resolution")
            confirmed = RunnerDispatchReceipt.model_validate_json(confirmed.model_dump_json())
            if _json_identity(confirmed) != _json_identity(receipt):
                raise ValueError("reconciled acceptance changed during resolution")
            current = self._journal.existing(checked)
            if current is None or _json_identity(current.request) != _json_identity(entry.request):
                raise ValueError("reconciled original intent changed")
            if self._runners.get(checked.engine_family) is not runner:
                raise ValueError("reconciled runner registration changed")
            try:
                self._journal.complete(entry.request, receipt)
                saved = self._journal.existing(checked)
            except Exception as exc:
                raise ValueError("reconciled acceptance write unconfirmed") from exc
            if saved is None or _json_identity(saved.outcome) != _json_identity(receipt):
                raise ValueError("reconciled acceptance readback mismatch")
            return receipt.model_copy(deep=True)

    def _durable_replay(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure | None:
        assert self._journal is not None
        try:
            existing = self._journal.existing(request)
            if existing is None:
                return None
            authorized = self._authorized_dispatch_request(request)
            if isinstance(authorized, RunnerDispatchFailure):
                return authorized
            if _json_identity(self._journal.existing(request)) != _json_identity(existing):
                return _submission_uncertain(request)
            return (
                existing.outcome.model_copy(deep=True)
                if existing.outcome is not None
                else _submission_uncertain(request)
            )
        except Exception:
            return _submission_uncertain(request)


class MockEngineRunner(EngineRunnerPort):
    """Mock engine runner for testing.

    This implementation simulates engine execution without actually running
    any computation. Useful for testing campaign orchestration logic.
    """

    def __init__(
        self,
        engine_family: str,
        supported_profiles: tuple[str, ...] = ("local.mock",),
        max_concurrent: int = 10,
    ) -> None:
        self._engine_family = engine_family
        self._supported_profiles = supported_profiles
        self._max_concurrent = max_concurrent
        self._runs: dict[str, RunnerQueueStatus] = {}
        self._artifacts: dict[str, tuple[str, ...]] = {}
        self._lock = threading.RLock()

    def submit_task(
        self,
        *,
        task_id: str,
        runner_profile_ref: str,
        task_payload: dict[str, Any],
        authorization_ref: Any,
        resource_hints: dict[str, Any],
    ) -> str:
        """Submit a task for mock execution."""
        with self._lock:
            if runner_profile_ref not in self._supported_profiles:
                raise RunnerSubmissionRejectedError(f"Profile '{runner_profile_ref}' not supported")

            if len([s for s in self._runs.values() if not s.is_terminal]) >= self._max_concurrent:
                raise RunnerSubmissionRejectedError("No available capacity")

            run_id = f"run.{self._engine_family}.{uuid.uuid4().hex[:8]}"

            status = RunnerQueueStatus(
                run_id=run_id,
                state=RunnerQueueState.SUBMITTED,
                observed_at=datetime.now(UTC),
            )
            self._runs[run_id] = status

            return run_id

    def get_status(self, run_id: str) -> RunnerQueueStatus:
        """Get execution status."""
        with self._lock:
            status = self._runs.get(run_id)
            if status is None:
                raise ValueError(f"Run {run_id} not found")
            return status

    def cancel(self, run_id: str) -> RunnerQueueStatus:
        """Cancel execution."""
        with self._lock:
            status = self._runs.get(run_id)
            if status is None:
                raise ValueError(f"Run {run_id} not found")

            if status.is_terminal:
                raise ValueError(f"Run {run_id} is already terminal")

            cancelled = RunnerQueueStatus(
                run_id=run_id,
                state=RunnerQueueState.CANCELLED,
                observed_at=datetime.now(UTC),
            )
            self._runs[run_id] = cancelled
            return cancelled

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        """Collect artifacts from completed execution."""
        with self._lock:
            status = self._runs.get(run_id)
            if status is None:
                raise ValueError(f"Run {run_id} not found")

            if not status.is_terminal:
                raise ValueError(f"Run {run_id} is not complete")

            # Return cached artifacts or generate mock ones
            if run_id not in self._artifacts:
                self._artifacts[run_id] = (
                    f"evidence.{self._engine_family}.{run_id}.artifact1",
                    f"evidence.{self._engine_family}.{run_id}.artifact2",
                )

            return self._artifacts[run_id]

    def get_capabilities(self) -> RunnerCapabilities:
        """Get runner capabilities."""
        with self._lock:
            current_load = len([s for s in self._runs.values() if not s.is_terminal])

            return RunnerCapabilities(
                engine_family=self._engine_family,
                supported_profiles=self._supported_profiles,
                max_concurrent_runs=self._max_concurrent,
                current_load=current_load,
                available_capacity=max(0, self._max_concurrent - current_load),
                healthy=True,
                observed_at=datetime.now(UTC),
            )

    def advance_to_running(self, run_id: str) -> None:
        """Test helper: advance run to RUNNING state."""
        with self._lock:
            status = self._runs.get(run_id)
            if status is None:
                raise ValueError(f"Run {run_id} not found")

            self._runs[run_id] = RunnerQueueStatus(
                run_id=run_id,
                state=RunnerQueueState.RUNNING,
                observed_at=datetime.now(UTC),
            )

    def advance_to_completed(self, run_id: str) -> None:
        """Test helper: advance run to COMPLETED state."""
        with self._lock:
            status = self._runs.get(run_id)
            if status is None:
                raise ValueError(f"Run {run_id} not found")

            self._runs[run_id] = RunnerQueueStatus(
                run_id=run_id,
                state=RunnerQueueState.COMPLETED,
                observed_at=datetime.now(UTC),
            )

    def advance_to_failed(self, run_id: str, message: str = "Mock failure") -> None:
        """Test helper: advance run to FAILED state."""
        with self._lock:
            status = self._runs.get(run_id)
            if status is None:
                raise ValueError(f"Run {run_id} not found")

            self._runs[run_id] = RunnerQueueStatus(
                run_id=run_id,
                state=RunnerQueueState.FAILED,
                observed_at=datetime.now(UTC),
            )
