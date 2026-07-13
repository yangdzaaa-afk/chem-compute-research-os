from __future__ import annotations

import fnmatch
import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    ComputeAuthorization,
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
)


@dataclass
class _FakeRunRecord:
    handle: RunHandle
    state: RunnerQueueState
    log_lines: list[str]


class LocalFakeRunner(RunnerPort):
    """Deterministic in-memory RunnerPort implementation for local contract tests."""

    def __init__(self, *, profile_id: str = "local.fake") -> None:
        self.profile_id = profile_id
        self._runs: dict[str, _FakeRunRecord] = {}

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        run_id = _run_id(request.input_bundle.task_id, self.profile_id)
        if request.runner_profile_id != self.profile_id:
            failure = _failure(
                run_id=run_id,
                kind=RunnerFailureKind.SUBMISSION_REJECTED,
                message=(
                    f"Runner profile {request.runner_profile_id} does not match "
                    f"fake runner profile {self.profile_id}."
                ),
                retryable=False,
            )
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=_queue_status(run_id, RunnerQueueState.BLOCKED, failure),
                failure=failure,
            )
        failure = self._authorization_failure(
            request.authorization,
            action="run.submit",
            command=request.input_bundle.command_preview,
        )
        if failure is not None:
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=_queue_status(run_id, RunnerQueueState.BLOCKED, failure),
                failure=failure,
            )

        record = self._runs.get(run_id)
        if record is None:
            handle = RunHandle(
                run_id=run_id,
                task_id=request.input_bundle.task_id,
                runner_profile_id=self.profile_id,
                external_id=f"fake-{_slug(request.input_bundle.task_id)}",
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
            queue_status=_queue_status(record.handle.run_id, record.state),
        )

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus:
        failure = self._authorization_failure(
            request.authorization,
            action="run.observe",
        )
        if failure is not None:
            return _queue_status(request.run_handle.run_id, RunnerQueueState.BLOCKED, failure)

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
            )

        next_state = {
            RunnerQueueState.SUBMITTED: RunnerQueueState.QUEUED,
            RunnerQueueState.QUEUED: RunnerQueueState.RUNNING,
            RunnerQueueState.RUNNING: RunnerQueueState.COMPLETED,
        }.get(record.state)
        if next_state is not None:
            record.state = next_state
            record.log_lines.append(f"{record.state.value}\n")
        return _queue_status(record.handle.run_id, record.state)

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]:
        failure = self._authorization_failure(
            request.authorization,
            action="run.logs",
        )
        if failure is not None:
            raise ValueError(f"fake runner log access blocked: {failure.kind.value}")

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
            )
        ]

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult:
        failure = self._authorization_failure(
            request.authorization,
            action="run.collect",
        )
        if failure is not None:
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=request.run_handle.run_id),
                queue_status=_queue_status(
                    request.run_handle.run_id,
                    RunnerQueueState.BLOCKED,
                    failure,
                ),
                failure=failure,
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
            queue_status=_queue_status(record.handle.run_id, record.state),
        )

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult:
        failure = self._authorization_failure(
            request.authorization,
            action="run.cancel",
        )
        if failure is not None:
            return RunnerCancelResult(
                request_id=request.request_id,
                run_handle=request.run_handle,
                queue_status=_queue_status(
                    request.run_handle.run_id,
                    RunnerQueueState.BLOCKED,
                    failure,
                ),
                cancellation_accepted=False,
                failure=failure,
            )

        record = self._require_record(request.run_handle)
        if not _is_terminal(record.state):
            record.state = RunnerQueueState.CANCELLED
            record.log_lines.append("cancelled\n")
        return RunnerCancelResult(
            request_id=request.request_id,
            run_handle=record.handle,
            queue_status=_queue_status(record.handle.run_id, record.state),
            cancellation_accepted=record.state == RunnerQueueState.CANCELLED,
        )

    def _authorization_failure(
        self,
        authorization: ComputeAuthorization,
        *,
        action: str,
        command: list[str] | None = None,
    ) -> RunnerFailure | None:
        if authorization.authorization_ticket_ref is None:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="The fake runner requires ticket-backed authorization.",
                retryable=False,
            )
        if action not in authorization.allowed_actions:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message=f"Action {action} is not authorized by the ticket projection.",
                retryable=False,
            )
        if authorization.target_environment != "local":
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="The fake runner requires a local target environment.",
                retryable=False,
            )
        if authorization.expires_at <= datetime.now(UTC):
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_EXPIRED,
                message="The fake runner authorization is expired.",
                retryable=False,
            )
        if self.profile_id not in authorization.allowed_runner_profiles:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message=f"Runner profile {self.profile_id} is not authorized.",
                retryable=False,
            )
        if command is not None and not _commands_are_authorized(
            command,
            authorization.allowed_commands,
        ):
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="The fake runner command is outside the authorization allowlist.",
                retryable=False,
            )
        return None

    def _require_record(self, handle: RunHandle) -> _FakeRunRecord:
        record = self._runs.get(handle.run_id)
        if record is None:
            raise ValueError("The fake runner does not recognize this run handle.")
        return record


def _queue_status(
    run_id: str,
    state: RunnerQueueState,
    failure: RunnerFailure | None = None,
) -> RunnerQueueStatus:
    return RunnerQueueStatus(
        run_id=run_id,
        state=state,
        queue_position=1 if state == RunnerQueueState.QUEUED else None,
        scheduler_state=f"FAKE_{state.value.upper()}",
        failure=failure,
    )


def _failure(
    *,
    run_id: str,
    kind: RunnerFailureKind,
    message: str,
    retryable: bool,
) -> RunnerFailure:
    return RunnerFailure(
        failure_id=f"runner-failure.{_slug(run_id)}.{kind.value}",
        kind=kind,
        message=message,
        retryable=retryable,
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
