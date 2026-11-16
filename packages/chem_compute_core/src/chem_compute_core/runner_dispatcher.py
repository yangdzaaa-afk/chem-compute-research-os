"""Runner dispatcher contract for routing tasks to engine-specific runners.

This module defines the protocol for dispatching tasks from the queue to
appropriate runners based on engine family and runner profile.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Protocol, TypeVar, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_core.contracts import (
    CollectionPackage,
    DomainRef,
    RunHandle,
    RunnerArtifactCollectionResult,
    RunnerCancelResult,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from chem_compute_core.durable_state import durable_state_payload_sha256
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding

RUNNER_DISPATCHER_CONTRACT_VERSION = "chem_compute_core.runner_dispatcher.v1"


class RunnerSubmissionRejectedError(ValueError):
    """The runner guarantees that no task was submitted.

    Only raise this before crossing a submission side-effect boundary. Ordinary
    exceptions, including ValueError, do not prove that nothing was submitted.
    """


class RunnerResponseBindingError(ValueError):
    """A response cannot be bound to the requested execution."""


_RunnerResponse = TypeVar("_RunnerResponse", bound=BaseModel)


def _checked_runner_response(
    response: object, response_type: type[_RunnerResponse], *, blocker: str
) -> _RunnerResponse:
    if not isinstance(response, response_type):
        raise RunnerResponseBindingError(blocker)
    try:
        return response_type.model_validate(response.model_dump(mode="python", warnings=False))
    except (TypeError, ValueError):
        raise RunnerResponseBindingError(blocker) from None


def validate_runner_queue_status(status: object, *, run_id: str) -> RunnerQueueStatus:
    """Reconstruct an untrusted status and check its declared execution identity."""
    checked = _checked_runner_response(status, RunnerQueueStatus, blocker="runner_status_invalid")
    if checked.run_id != run_id:
        raise RunnerResponseBindingError("runner_status_identity_mismatch")
    return checked


def validate_runner_submit_result(
    result: object, *, request: RunnerSubmitRequest
) -> RunnerSubmitResult:
    """Bind a successful reply to a pre-submit snapshot of the original request.

    The caller must capture the request before calling the runner: the runner
    may mutate its input. Rejection here cannot prove that no submission occurred.
    Ordinary submissions need no controlled research context; when supplied,
    that context must survive unchanged through both reply and handle.
    """
    expected = _checked_runner_response(
        request, RunnerSubmitRequest, blocker="runner_submit_request_invalid"
    )
    checked = _checked_runner_response(result, RunnerSubmitResult, blocker="runner_submit_invalid")
    if checked.request_id != expected.request_id:
        raise RunnerResponseBindingError("runner_submit_identity_mismatch")
    if checked.failure is not None or checked.queue_status.failure is not None:
        raise RunnerResponseBindingError("runner_submit_failed")
    handle = checked.run_handle
    if handle is None or not handle.run_id.strip():
        raise RunnerResponseBindingError("runner_submit_missing_handle")
    if (
        handle.task_id != expected.input_bundle.task_id
        or handle.runner_profile_id != expected.runner_profile_id
        or handle.remote_execution_binding != expected.remote_execution_binding
    ):
        raise RunnerResponseBindingError("runner_submit_identity_mismatch")

    context = expected.canonical_execution_context
    expected_context = None
    expected_chain = None
    if context is not None:
        # Preserve the contract's run/run_handle reference aliases.
        reply_context = checked.canonical_execution_context
        if reply_context is None or reply_context.run_ref is None:
            raise RunnerResponseBindingError("runner_submit_identity_mismatch")
        expected_context = context.with_run(reply_context.run_ref)
        expected_chain = context.bind_run(reply_context.run_ref)
    if (
        checked.canonical_execution_context != expected_context
        or handle.canonical_execution_context != expected_context
        or checked.canonical_execution_chain != expected_chain
        or handle.canonical_execution_chain != expected_chain
    ):
        raise RunnerResponseBindingError("runner_submit_identity_mismatch")
    return checked


def validate_runner_cancel_result(
    result: object, *, request_id: str, run_handle: RunHandle
) -> RunnerCancelResult:
    """Bind a cancellation reply to the request and complete original handle."""
    checked = _checked_runner_response(result, RunnerCancelResult, blocker="runner_cancel_invalid")
    if checked.request_id != request_id or checked.run_handle != run_handle:
        raise RunnerResponseBindingError("runner_cancel_identity_mismatch")
    if checked.failure is not None or checked.queue_status.failure is not None:
        raise RunnerResponseBindingError("runner_cancel_failed")
    return checked


def validate_runner_artifact_collection_result(
    result: object, *, request_id: str, run_id: str
) -> RunnerArtifactCollectionResult:
    """Bind successful queue-completion evidence; never attest artifact bytes.

    Failure diagnostics remain available through the underlying rich RunnerPort
    result. This check governs evidence returned for campaign completion.
    """
    checked = _checked_runner_response(
        result, RunnerArtifactCollectionResult, blocker="runner_collection_invalid"
    )
    if checked.request_id != request_id or checked.artifact_bundle.run_id != run_id:
        raise RunnerResponseBindingError("runner_collection_identity_mismatch")
    if checked.failure is not None or checked.queue_status.failure is not None:
        raise RunnerResponseBindingError("runner_collection_failed")
    if checked.queue_status.state != RunnerQueueState.COMPLETED:
        raise RunnerResponseBindingError("runner_collection_not_completed")
    if not checked.artifact_bundle.artifacts:
        raise RunnerResponseBindingError("runner_collection_empty")
    for artifact in checked.artifact_bundle.artifacts:
        if artifact.producing_run_id != run_id:
            raise RunnerResponseBindingError("runner_collection_identity_mismatch")
        if not artifact.artifact_id.strip():
            raise RunnerResponseBindingError("runner_collection_invalid")
    return checked


def _checked_submission_run_id(run_id: object) -> str:
    if not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("submission_run_id_invalid")
    return run_id


def _initial_runner_observation(
    runner: EngineRunnerPort, run_id: str
) -> tuple[RunnerQueueState, dict[str, Any]]:
    """A status outage after acceptance cannot turn a submission into rejection."""
    try:
        raw_status = runner.get_status(run_id)
    except Exception:
        blocker = "runner_status_unavailable"
    else:
        try:
            status = validate_runner_queue_status(raw_status, run_id=run_id)
        except RunnerResponseBindingError as exc:
            blocker = str(exc)
        else:
            return status.state, {}
    return RunnerQueueState.SUBMITTED, {
        "initial_status_verified": False,
        "initial_status_blocker": blocker,
    }


def _submission_uncertain(request: RunnerDispatchRequest) -> RunnerDispatchFailure:
    return RunnerDispatchFailure(
        task_id=request.task_id,
        engine_family=request.engine_family,
        runner_profile_ref=request.runner_profile_ref,
        failure_kind="submission_uncertain",
        failure_message="Submission outcome is uncertain; reconcile before retrying.",
        retryable=False,
    )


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
    authorization_ref: DomainRef | None = None
    decision_package_ref: DomainRef | None = None
    evidence_refs: tuple[str, ...] = Field(default_factory=tuple)
    resource_hints: dict[str, Any] = Field(default_factory=dict)
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    dispatch_claim_id: str | None = Field(default=None, min_length=1)
    queue_task_spec_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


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
    dispatch_claim_id: str | None = Field(default=None, min_length=1)
    queue_task_spec_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")


class RunnerDispatchFailure(_FrozenModel):
    """Dispatch failure, which may include an uncertain external submission.

    submission_uncertain must retain any queue claim even if retryable is true
    in an untrusted response. It never proves that no external execution exists.
    """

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
class RunnerDispatchRecoveryPort(Protocol):
    """Optional read-only lookup of one exact claimed dispatch; never submits."""

    def recover_dispatch(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure | None:
        """Read its saved outcome, requiring the original non-empty claim identity.

        None means no confirmed outcome. A returned historical receipt grants
        no new dispatch or lifecycle authority. Storage/scope conflicts fail.
        """
        ...


def _checked_recovery_dispatch_request(request: RunnerDispatchRequest) -> RunnerDispatchRequest:
    checked = RunnerDispatchRequest.model_validate_json(request.model_dump_json())
    if (
        checked.contract_version != RUNNER_DISPATCHER_CONTRACT_VERSION
        or checked.dispatch_claim_id is None
        or not checked.dispatch_claim_id.strip()
        or checked.queue_task_spec_sha256 is None
    ):
        raise ValueError("dispatch recovery requires original claim and queue spec identity")
    return checked


@runtime_checkable
class EngineDispatchRecoveryPort(Protocol):
    """Optional capture and read-only lookup of a full original dispatch context."""

    def submit_dispatch(self, request: RunnerDispatchRequest) -> str:
        """Persist the full original context before delegating ordinary submit."""
        ...

    def recover_accepted_submission(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | None:
        """Read only an accepted exact original dispatch; never submit, poll or write."""
        ...


def runner_dispatch_request_sha256(request: RunnerDispatchRequest) -> str:
    """Bind a materialization to the entire original claim, excluding only call time."""
    checked = _checked_recovery_dispatch_request(request)
    return durable_state_payload_sha256(checked.model_dump(mode="json", exclude={"requested_at"}))


class RunnerDispatchMaterialization(BaseModel):
    """Trusted application output; does not itself grant execution authority.

    authorization_binding explicitly preserves a distinct current ticket and
    the exact unchanged queue source. None retains the original same-ID rule.
    Persisting this snapshot never substitutes for a live operation resolver.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    dispatch_request_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    submit_request: RunnerSubmitRequest
    collection_package: CollectionPackage
    authorization_binding: QueueTaskAuthorizationBinding | None = None


@runtime_checkable
class RunnerDispatchMaterializerPort(Protocol):
    """Application-owned source/input/policy validation and runnable preparation.

    Must not submit or perform runner, remote or queue mutations. The application
    explicitly configures this dependency; never load code from task payloads.
    """

    def materialize_dispatch(self, request: RunnerDispatchRequest) -> RunnerDispatchMaterialization:
        """Validate the complete original source and return its frozen runnable context."""
        ...


@runtime_checkable
class RunnerDispatchReconciliationPort(Protocol):
    """Optional explicit local repair using saved engine acceptance and current authority."""

    def reconcile_dispatch(
        self, request: RunnerDispatchRequest
    ) -> RunnerDispatchReceipt | RunnerDispatchFailure | None:
        """Complete an existing original intent; never create intent or submit.

        Unlike read-only recover_dispatch, this may write local durable state
        and requires current runner.dispatch authority. Unknown results stay pending.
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
            RunnerSubmissionRejectedError: Guaranteed rejection before submission.
            Exception: Outcome is uncertain; callers must not automatically retry.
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
