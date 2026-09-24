from __future__ import annotations

import fnmatch
import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from chem_compute_core.authorization import (
    AuthorizationEvidenceReceiptModel,
    AuthorizationReceiptJournal,
    build_compute_authorization_evidence_receipt,
)
from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    ComputeAuthorization,
    DomainRef,
    GateResult,
    GateStatus,
    RunHandle,
    RunnerArtifactCollectionRequest,
    RunnerArtifactCollectionResult,
    RunnerCancelRequest,
    RunnerCancelResult,
    RunnerFailure,
    RunnerFailureKind,
    RunnerLogChunk,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerPort,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
    Severity,
)


@dataclass
class _FakeRunRecord:
    handle: RunHandle
    state: RunnerQueueState
    log_lines: list[str]


@dataclass(frozen=True)
class _AuthorizationDecision:
    receipt_ref: DomainRef
    failure: RunnerFailure | None


class LocalFakeRunner(RunnerPort):
    """Deterministic in-memory RunnerPort implementation for local contract tests."""

    def __init__(self, *, profile_id: str = "local.fake") -> None:
        self.profile_id = profile_id
        self._runs: dict[str, _FakeRunRecord] = {}
        self._authorization_receipts = AuthorizationReceiptJournal()

    def get_authorization_receipt(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        return self._authorization_receipts.get(receipt_ref)

    def authorization_receipt_refs(self) -> list[DomainRef]:
        return self._authorization_receipts.refs()

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        run_id = _run_id(request.input_bundle.task_id, self.profile_id)
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.submit",
            authoritative_refs=[
                request.execution_package.execution_package_id,
                request.input_bundle.task_id,
            ],
            command=request.input_bundle.command_preview,
            requested_profile_id=request.runner_profile_id,
            now=request.requested_at,
        )
        if decision.failure is not None:
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=_queue_status(
                    run_id,
                    RunnerQueueState.BLOCKED,
                    decision.failure,
                    decision.receipt_ref,
                ),
                failure=decision.failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        record = self._runs.get(run_id)
        if record is None:
            handle = RunHandle(
                run_id=run_id,
                task_id=request.input_bundle.task_id,
                runner_profile_id=self.profile_id,
                external_id=f"fake-{_slug(request.input_bundle.task_id)}",
                canonical_execution_context=(
                    request.canonical_execution_context.with_run(
                        DomainRef(ref_id=run_id, ref_type="run")
                    )
                    if request.canonical_execution_context is not None
                    else None
                ),
                canonical_execution_chain=(
                    request.canonical_execution_context.bind_run(
                        DomainRef(ref_id=run_id, ref_type="run")
                    )
                    if request.canonical_execution_context is not None
                    else None
                ),
            )
            record = _FakeRunRecord(
                handle=handle,
                state=RunnerQueueState.SUBMITTED,
                log_lines=["submitted\n"],
            )
            self._runs[run_id] = record

        return RunnerSubmitResult(
            request_id=request.request_id,
            run_handle=record.handle,
            queue_status=_queue_status(
                record.handle.run_id,
                record.state,
                authorization_receipt_ref=decision.receipt_ref,
            ),
            authorization_receipt_ref=decision.receipt_ref,
            canonical_execution_context=record.handle.canonical_execution_context,
            canonical_execution_chain=record.handle.canonical_execution_chain,
        )

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus:
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.observe",
            authoritative_refs=[request.run_handle.run_id],
            requested_profile_id=request.run_handle.runner_profile_id,
            now=request.requested_at,
        )
        if decision.failure is not None:
            return _queue_status(
                request.run_handle.run_id,
                RunnerQueueState.BLOCKED,
                decision.failure,
                decision.receipt_ref,
            )

        record = self._runs.get(request.run_handle.run_id)
        if record is None:
            return _queue_status(
                request.run_handle.run_id,
                RunnerQueueState.FAILED,
                _failure(
                    run_id=request.run_handle.run_id,
                    kind=RunnerFailureKind.UNKNOWN,
                    message="The fake runner does not recognize this run handle.",
                    retryable=False,
                ),
                decision.receipt_ref,
            )

        next_state = {
            RunnerQueueState.SUBMITTED: RunnerQueueState.QUEUED,
            RunnerQueueState.QUEUED: RunnerQueueState.RUNNING,
            RunnerQueueState.RUNNING: RunnerQueueState.COMPLETED,
        }.get(record.state)
        if next_state is not None:
            record.state = next_state
            record.log_lines.append(f"{record.state.value}\n")
        return _queue_status(
            record.handle.run_id,
            record.state,
            authorization_receipt_ref=decision.receipt_ref,
        )

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]:
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.logs",
            authoritative_refs=[request.run_handle.run_id],
            requested_profile_id=request.run_handle.runner_profile_id,
        )
        if decision.failure is not None:
            raise ValueError(
                "fake runner log access blocked: "
                f"{decision.failure.kind.value}; "
                f"authorization_receipt_ref={decision.receipt_ref.ref_id}"
            )

        record = self._require_record(request.run_handle)
        cursor = _parse_cursor(request.cursor, len(record.log_lines))
        content = "".join(record.log_lines[cursor:])
        return [
            RunnerLogChunk(
                run_id=record.handle.run_id,
                stream=request.stream,
                content=content,
                cursor=str(len(record.log_lines)),
                end_of_stream=True,
                authorization_receipt_ref=decision.receipt_ref,
            )
        ]

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult:
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.collect",
            authoritative_refs=[request.run_handle.run_id, request.request_id],
            requested_profile_id=request.run_handle.runner_profile_id,
        )
        if decision.failure is not None:
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=request.run_handle.run_id),
                queue_status=_queue_status(
                    request.run_handle.run_id,
                    RunnerQueueState.BLOCKED,
                    decision.failure,
                    decision.receipt_ref,
                ),
                failure=decision.failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        record = self._require_record(request.run_handle)
        content = "".join(record.log_lines)
        encoded = content.encode("utf-8")
        artifact = ArtifactReceipt(
            artifact_id=f"artifact.{record.handle.run_id}.stdout",
            uri=f"memory://{record.handle.run_id}/stdout",
            sha256=hashlib.sha256(encoded).hexdigest(),
            byte_size=len(encoded),
            media_type="text/plain",
            role=ArtifactRole.LOG,
            producing_run_id=record.handle.run_id,
        )
        return RunnerArtifactCollectionResult(
            request_id=request.request_id,
            artifact_bundle=ArtifactBundle(run_id=record.handle.run_id, artifacts=[artifact]),
            queue_status=_queue_status(
                record.handle.run_id,
                record.state,
                authorization_receipt_ref=decision.receipt_ref,
            ),
            authorization_receipt_ref=decision.receipt_ref,
        )

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult:
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.cancel",
            authoritative_refs=[request.run_handle.run_id, request.request_id],
            requested_profile_id=request.run_handle.runner_profile_id,
            now=request.requested_at,
        )
        if decision.failure is not None:
            return RunnerCancelResult(
                request_id=request.request_id,
                run_handle=request.run_handle,
                queue_status=_queue_status(
                    request.run_handle.run_id,
                    RunnerQueueState.BLOCKED,
                    decision.failure,
                    decision.receipt_ref,
                ),
                cancellation_accepted=False,
                failure=decision.failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        record = self._require_record(request.run_handle)
        if not _is_terminal(record.state):
            record.state = RunnerQueueState.CANCELLED
            record.log_lines.append("cancelled\n")
        return RunnerCancelResult(
            request_id=request.request_id,
            run_handle=record.handle,
            queue_status=_queue_status(
                record.handle.run_id,
                record.state,
                authorization_receipt_ref=decision.receipt_ref,
            ),
            cancellation_accepted=record.state == RunnerQueueState.CANCELLED,
            authorization_receipt_ref=decision.receipt_ref,
        )

    def _authorization_decision(
        self,
        *,
        authorization: ComputeAuthorization,
        action: str,
        authoritative_refs: list[str],
        command: list[str] | None = None,
        requested_profile_id: str,
        now: datetime | None = None,
    ) -> _AuthorizationDecision:
        gate = self._authorization_gate(
            authorization=authorization,
            action=action,
            command=command,
            requested_profile_id=requested_profile_id,
            now=now,
        )
        receipt = build_compute_authorization_evidence_receipt(
            authorization,
            gate=gate,
            action=action,
            target_environment="local",
            authoritative_refs=authoritative_refs,
            runner_profile_ref=requested_profile_id,
            command=" ".join(command) if command else None,
            now=now,
        )
        receipt_ref = self._authorization_receipts.record(receipt)
        failure = _authorization_failure_from_gate(gate, receipt_ref)
        return _AuthorizationDecision(receipt_ref=receipt_ref, failure=failure)

    def _authorization_gate(
        self,
        *,
        authorization: ComputeAuthorization,
        action: str,
        command: list[str] | None,
        requested_profile_id: str,
        now: datetime | None,
    ) -> GateResult:
        if requested_profile_id != self.profile_id:
            return _authorization_gate_result(
                authorization,
                blockers=["requested_runner_profile_mismatch"],
            )
        if authorization.authorization_ticket_ref is None:
            return _authorization_gate_result(
                authorization,
                blockers=["missing_authorization_ticket"],
            )
        blockers: list[str] = []
        if action not in authorization.allowed_actions:
            blockers.append("action_not_authorized")
        if authorization.target_environment != "local":
            blockers.append("target_environment_not_authorized")
        effective_now = now or datetime.now(UTC)
        if effective_now.tzinfo is None:
            effective_now = effective_now.replace(tzinfo=UTC)
        else:
            effective_now = effective_now.astimezone(UTC)
        expires_at = authorization.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=UTC)
        else:
            expires_at = expires_at.astimezone(UTC)
        if expires_at <= effective_now:
            blockers.append("compute_authorization_expired")
        if self.profile_id not in authorization.allowed_runner_profiles:
            blockers.append("runner_profile_not_authorized")
        if command is not None and not _commands_are_authorized(
            command,
            authorization.allowed_commands,
        ):
            blockers.append("command_not_authorized")
        if not authorization.stop_conditions:
            blockers.append("missing_stop_conditions")
        return _authorization_gate_result(authorization, blockers=blockers)

    def _require_record(self, handle: RunHandle) -> _FakeRunRecord:
        record = self._runs.get(handle.run_id)
        if record is None:
            raise ValueError("The fake runner does not recognize this run handle.")
        return record


def _queue_status(
    run_id: str,
    state: RunnerQueueState,
    failure: RunnerFailure | None = None,
    authorization_receipt_ref: DomainRef | None = None,
) -> RunnerQueueStatus:
    return RunnerQueueStatus(
        run_id=run_id,
        state=state,
        queue_position=1 if state == RunnerQueueState.QUEUED else None,
        scheduler_state=f"FAKE_{state.value.upper()}",
        failure=failure,
        authorization_receipt_ref=authorization_receipt_ref,
    )


def _authorization_gate_result(
    authorization: ComputeAuthorization,
    *,
    blockers: list[str],
) -> GateResult:
    return GateResult(
        gate_id="ops.local_fake_runner.authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "Local fake runner authorization passed."
            if not blockers
            else "Local fake runner authorization failed."
        ),
        evidence_refs=[
            authorization.authorization_ticket_ref or authorization.authorization_id
        ],
        blockers=blockers,
    )


def _authorization_failure_from_gate(
    gate: GateResult,
    receipt_ref: DomainRef,
) -> RunnerFailure | None:
    if gate.status == GateStatus.PASS:
        return None
    blocker = gate.blockers[0]
    if blocker == "requested_runner_profile_mismatch":
        kind = RunnerFailureKind.SUBMISSION_REJECTED
        message = "Requested runner profile does not match the fake runner profile."
    elif blocker == "compute_authorization_expired":
        kind = RunnerFailureKind.AUTHORIZATION_EXPIRED
        message = "The fake runner authorization is expired."
    elif blocker == "missing_authorization_ticket":
        kind = RunnerFailureKind.AUTHORIZATION_DENIED
        message = "The fake runner requires ticket-backed authorization."
    else:
        kind = RunnerFailureKind.AUTHORIZATION_DENIED
        message = f"The fake runner authorization was denied: {blocker}."
    return _failure(
        run_id="authorization",
        kind=kind,
        message=message,
        retryable=False,
        details={
            "blockers": list(gate.blockers),
            "authorization_receipt_ref": receipt_ref.model_dump(mode="json"),
        },
    )


def _failure(
    *,
    run_id: str,
    kind: RunnerFailureKind,
    message: str,
    retryable: bool,
    details: dict[str, object] | None = None,
) -> RunnerFailure:
    return RunnerFailure(
        failure_id=f"runner-failure.{_slug(run_id)}.{kind.value}",
        kind=kind,
        message=message,
        retryable=retryable,
        details=details or {},
    )


def _is_terminal(state: RunnerQueueState) -> bool:
    return state in {
        RunnerQueueState.COMPLETED,
        RunnerQueueState.FAILED,
        RunnerQueueState.CANCELLED,
        RunnerQueueState.BLOCKED,
    }


def _parse_cursor(cursor: str | None, line_count: int) -> int:
    if cursor is None:
        return 0
    try:
        value = int(cursor)
    except ValueError as exc:
        raise ValueError("fake runner log cursor must be an integer") from exc
    if value < 0 or value > line_count:
        raise ValueError("fake runner log cursor is outside the available log range")
    return value


def _commands_are_authorized(command: list[str], allowed_commands: list[str]) -> bool:
    command_text = " ".join(command)
    return bool(command_text) and any(
        fnmatch.fnmatchcase(command_text, pattern) for pattern in allowed_commands
    )


def _run_id(task_id: str, profile_id: str) -> str:
    return f"run.fake.{_slug(task_id)}.{_slug(profile_id)}"


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-") or "unknown"
