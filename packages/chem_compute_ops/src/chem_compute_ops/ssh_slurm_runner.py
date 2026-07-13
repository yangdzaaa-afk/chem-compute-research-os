from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Protocol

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


@dataclass(frozen=True)
class RemoteCommandResult:
    return_code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False


class RemoteCommandExecutor(Protocol):
    """Transport owned by deployment code, not by an engine package."""

    def run(
        self,
        *,
        target: str,
        workdir: str,
        command: list[str],
        timeout_seconds: int,
    ) -> RemoteCommandResult: ...


@dataclass
class _RemoteRunRecord:
    handle: RunHandle
    state: RunnerQueueState


class SshSlurmRunner(RunnerPort):
    """Authorized SSH/Slurm RunnerPort adapter with an injected remote transport."""

    def __init__(
        self,
        *,
        profile_id: str,
        target: str,
        remote_workdir: PurePosixPath,
        executor: RemoteCommandExecutor,
        plugin_id: str = "ops.ssh_slurm",
        command_timeout_seconds: int = 120,
    ) -> None:
        self.profile_id = profile_id
        self.target = target
        self.remote_workdir = remote_workdir
        self.executor = executor
        self.plugin_id = plugin_id
        self.command_timeout_seconds = command_timeout_seconds
        self._runs: dict[str, _RemoteRunRecord] = {}

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        run_id = _run_id(request.input_bundle.task_id, self.profile_id)
        command = list(request.input_bundle.command_preview)
        failure = self._authorization_failure(
            authorization=request.authorization,
            action="run.submit",
            command=command,
            requested_profile_id=request.runner_profile_id,
        )
        if failure is not None:
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=_queue_status(run_id, RunnerQueueState.BLOCKED, failure),
                failure=failure,
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(self.remote_workdir),
            command=command,
            timeout_seconds=self.command_timeout_seconds,
        )
        if result.timed_out:
            failure = _failure(
                run_id=run_id,
                kind=RunnerFailureKind.TIMEOUT,
                message="SSH/Slurm submission timed out.",
                retryable=True,
            )
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=_queue_status(run_id, RunnerQueueState.FAILED, failure),
                failure=failure,
            )
        job_id = _submitted_job_id(result.stdout)
        if result.return_code != 0 or job_id is None:
            failure = _failure(
                run_id=run_id,
                kind=RunnerFailureKind.SUBMISSION_REJECTED,
                message=_command_failure_message("SSH/Slurm submission", result),
                retryable=False,
            )
            return RunnerSubmitResult(
                request_id=request.request_id,
                queue_status=_queue_status(run_id, RunnerQueueState.FAILED, failure),
                failure=failure,
            )

        handle = RunHandle(
            run_id=run_id,
            task_id=request.input_bundle.task_id,
            runner_profile_id=self.profile_id,
            external_id=job_id,
        )
        self._runs[run_id] = _RemoteRunRecord(handle=handle, state=RunnerQueueState.SUBMITTED)
        return RunnerSubmitResult(
            request_id=request.request_id,
            run_handle=handle,
            queue_status=_queue_status(run_id, RunnerQueueState.SUBMITTED),
        )

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus:
        record = self._require_record(request.run_handle)
        failure = self._authorization_failure(
            authorization=request.authorization,
            action="run.observe",
            command=["squeue", "-h", "-j", record.handle.external_id or ""],
            requested_profile_id=record.handle.runner_profile_id,
        )
        if failure is not None:
            return _queue_status(record.handle.run_id, RunnerQueueState.BLOCKED, failure)

        result = self.executor.run(
            target=self.target,
            workdir=str(self.remote_workdir),
            command=["squeue", "-h", "-j", record.handle.external_id or "", "-o", "%T"],
            timeout_seconds=self.command_timeout_seconds,
        )
        if result.timed_out:
            return _queue_status(
                record.handle.run_id,
                RunnerQueueState.FAILED,
                _failure(
                    run_id=record.handle.run_id,
                    kind=RunnerFailureKind.TIMEOUT,
                    message="SSH/Slurm queue poll timed out.",
                    retryable=True,
                ),
            )
        if result.return_code != 0:
            return _queue_status(
                record.handle.run_id,
                RunnerQueueState.FAILED,
                _failure(
                    run_id=record.handle.run_id,
                    kind=RunnerFailureKind.SCHEDULER_UNREACHABLE,
                    message=_command_failure_message("SSH/Slurm queue poll", result),
                    retryable=True,
                ),
            )

        scheduler_output = result.stdout.strip()
        if not scheduler_output:
            sacct_command = [
                "sacct",
                "-n",
                "-X",
                "-j",
                record.handle.external_id or "",
                "--format=State",
            ]
            failure = self._authorization_failure(
                authorization=request.authorization,
                action="run.observe",
                command=sacct_command,
                requested_profile_id=record.handle.runner_profile_id,
            )
            if failure is not None:
                return _queue_status(record.handle.run_id, RunnerQueueState.BLOCKED, failure)
            result = self.executor.run(
                target=self.target,
                workdir=str(self.remote_workdir),
                command=sacct_command,
                timeout_seconds=self.command_timeout_seconds,
            )
            if result.timed_out:
                return _queue_status(
                    record.handle.run_id,
                    RunnerQueueState.FAILED,
                    _failure(
                        run_id=record.handle.run_id,
                        kind=RunnerFailureKind.TIMEOUT,
                        message="SSH/Slurm accounting poll timed out.",
                        retryable=True,
                    ),
                )
            if result.return_code != 0:
                return _queue_status(
                    record.handle.run_id,
                    RunnerQueueState.FAILED,
                    _failure(
                        run_id=record.handle.run_id,
                        kind=RunnerFailureKind.SCHEDULER_UNREACHABLE,
                        message=_command_failure_message("SSH/Slurm accounting poll", result),
                        retryable=True,
                    ),
                )
            scheduler_output = result.stdout.strip()
            if not scheduler_output:
                return _queue_status(
                    record.handle.run_id,
                    RunnerQueueState.FAILED,
                    _failure(
                        run_id=record.handle.run_id,
                        kind=RunnerFailureKind.UNKNOWN,
                        message="Slurm did not return an accounting state for the submitted job.",
                        retryable=True,
                    ),
                )

        state = _scheduler_state(scheduler_output)
        record.state = state
        return _queue_status(record.handle.run_id, state, _scheduler_failure(record.handle.run_id, scheduler_output))

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]:
        record = self._require_record(request.run_handle)
        filename = _log_filename(record.handle, request.stream.value)
        failure = self._authorization_failure(
            authorization=request.authorization,
            action="run.logs",
            command=["tail", "-c", str(request.max_bytes), str(self.remote_workdir / filename)],
            requested_profile_id=record.handle.runner_profile_id,
        )
        if failure is not None:
            raise ValueError(f"SSH/Slurm log access blocked: {failure.kind.value}")

        result = self.executor.run(
            target=self.target,
            workdir=str(self.remote_workdir),
            command=["tail", "-c", str(request.max_bytes), str(self.remote_workdir / filename)],
            timeout_seconds=self.command_timeout_seconds,
        )
        if result.timed_out or result.return_code != 0:
            raise ValueError(_command_failure_message("SSH/Slurm log read", result))
        return [
            RunnerLogChunk(
                run_id=record.handle.run_id,
                stream=request.stream,
                content=result.stdout,
                cursor=str(len(result.stdout.encode("utf-8"))),
                end_of_stream=record.state in _TERMINAL_STATES,
            )
        ]

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult:
        record = self._require_record(request.run_handle)
        expected_files = request.collection_package.expected_required_files
        command = ["sha256sum", *expected_files]
        failure = self._authorization_failure(
            authorization=request.authorization,
            action="run.collect",
            command=command,
            requested_profile_id=record.handle.runner_profile_id,
        )
        if failure is not None:
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=record.handle.run_id),
                queue_status=_queue_status(record.handle.run_id, RunnerQueueState.BLOCKED, failure),
                failure=failure,
            )
        if not expected_files or any(not _is_filename(name) for name in expected_files):
            failure = _failure(
                run_id=record.handle.run_id,
                kind=RunnerFailureKind.COLLECTION_FAILED,
                message="SSH/Slurm collection requires safe declared filenames.",
                retryable=False,
            )
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=record.handle.run_id),
                queue_status=_queue_status(record.handle.run_id, RunnerQueueState.FAILED, failure),
                failure=failure,
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(self.remote_workdir),
            command=command,
            timeout_seconds=self.command_timeout_seconds,
        )
        if result.timed_out or result.return_code != 0:
            failure = _failure(
                run_id=record.handle.run_id,
                kind=RunnerFailureKind.COLLECTION_FAILED,
                message=_command_failure_message("SSH/Slurm artifact collection", result),
                retryable=True,
            )
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=record.handle.run_id),
                queue_status=_queue_status(record.handle.run_id, RunnerQueueState.FAILED, failure),
                failure=failure,
            )

        checksums = _parse_checksums(result.stdout)
        artifacts = [
            ArtifactReceipt(
                artifact_id=f"artifact.{record.handle.run_id}.{filename}",
                uri=f"ssh://{self.target}{self.remote_workdir / filename}",
                sha256=checksums[filename],
                byte_size=0,
                media_type="application/octet-stream",
                role=request.collection_package.artifact_role_plan.get(filename, ArtifactRole.LOG),
                producing_run_id=record.handle.run_id,
            )
            for filename in expected_files
            if filename in checksums
        ]
        if len(artifacts) != len(expected_files):
            failure = _failure(
                run_id=record.handle.run_id,
                kind=RunnerFailureKind.COLLECTION_FAILED,
                message="SSH/Slurm checksum output did not cover every declared artifact.",
                retryable=True,
            )
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=record.handle.run_id, artifacts=artifacts),
                queue_status=_queue_status(record.handle.run_id, RunnerQueueState.FAILED, failure),
                failure=failure,
            )
        return RunnerArtifactCollectionResult(
            request_id=request.request_id,
            artifact_bundle=ArtifactBundle(run_id=record.handle.run_id, artifacts=artifacts),
            queue_status=_queue_status(record.handle.run_id, record.state),
        )

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult:
        record = self._require_record(request.run_handle)
        failure = self._authorization_failure(
            authorization=request.authorization,
            action="run.cancel",
            command=["scancel", record.handle.external_id or ""],
            requested_profile_id=record.handle.runner_profile_id,
        )
        if failure is not None:
            return RunnerCancelResult(
                request_id=request.request_id,
                run_handle=record.handle,
                queue_status=_queue_status(record.handle.run_id, RunnerQueueState.BLOCKED, failure),
                cancellation_accepted=False,
                failure=failure,
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(self.remote_workdir),
            command=["scancel", record.handle.external_id or ""],
            timeout_seconds=self.command_timeout_seconds,
        )
        if result.timed_out or result.return_code != 0:
            failure = _failure(
                run_id=record.handle.run_id,
                kind=RunnerFailureKind.CANCELLATION_FAILED,
                message=_command_failure_message("SSH/Slurm cancellation", result),
                retryable=True,
            )
            return RunnerCancelResult(
                request_id=request.request_id,
                run_handle=record.handle,
                queue_status=_queue_status(record.handle.run_id, record.state, failure),
                cancellation_accepted=False,
                failure=failure,
            )

        record.state = RunnerQueueState.CANCELLED
        return RunnerCancelResult(
            request_id=request.request_id,
            run_handle=record.handle,
            queue_status=_queue_status(record.handle.run_id, record.state),
            cancellation_accepted=True,
        )

    def _authorization_failure(
        self,
        *,
        authorization: ComputeAuthorization,
        action: str,
        command: list[str],
        requested_profile_id: str,
    ) -> RunnerFailure | None:
        if authorization.authorization_ticket_ref is None:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm runner requires ticket-backed authorization.",
                retryable=False,
            )
        if action not in authorization.allowed_actions:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message=f"Action {action} is not authorized by the ticket projection.",
                retryable=False,
            )
        if authorization.target_environment != f"cluster:{self.target}":
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm runner target environment is not authorized.",
                retryable=False,
            )
        if authorization.expires_at <= datetime.now(UTC):
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_EXPIRED,
                message="SSH/Slurm runner authorization is expired.",
                retryable=False,
            )
        if requested_profile_id != self.profile_id:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="Requested runner profile does not match the SSH/Slurm runner profile.",
                retryable=False,
            )
        if self.profile_id not in authorization.allowed_runner_profiles:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm runner profile is not authorized.",
                retryable=False,
            )
        if self.plugin_id not in authorization.allowed_plugins:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm runner plugin is not authorized.",
                retryable=False,
            )
        if (
            authorization.max_walltime_minutes < 1
            or authorization.max_nodes < 1
            or authorization.max_cpus < 1
        ):
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm runner requires a positive walltime and node budget.",
                retryable=False,
            )
        if not _command_is_authorized(command, authorization.allowed_commands):
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm command is outside the authorization allowlist.",
                retryable=False,
            )
        if not authorization.stop_conditions:
            return _failure(
                run_id="authorization",
                kind=RunnerFailureKind.AUTHORIZATION_DENIED,
                message="SSH/Slurm runner requires explicit stop conditions.",
                retryable=False,
            )
        return None

    def _require_record(self, handle: RunHandle) -> _RemoteRunRecord:
        record = self._runs.get(handle.run_id)
        if record is None or record.handle.external_id != handle.external_id:
            raise ValueError("SSH/Slurm runner does not recognize this run handle.")
        return record


_TERMINAL_STATES = {
    RunnerQueueState.COMPLETED,
    RunnerQueueState.FAILED,
    RunnerQueueState.CANCELLED,
    RunnerQueueState.BLOCKED,
}


def _queue_status(
    run_id: str,
    state: RunnerQueueState,
    failure: RunnerFailure | None = None,
) -> RunnerQueueStatus:
    return RunnerQueueStatus(
        run_id=run_id,
        state=state,
        queue_position=1 if state == RunnerQueueState.QUEUED else None,
        scheduler_state=f"SLURM_{state.value.upper()}",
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


def _run_id(task_id: str, profile_id: str) -> str:
    return f"run.ssh-slurm.{_slug(task_id)}.{_slug(profile_id)}"


def _slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value).strip("-") or "unknown"


def _submitted_job_id(stdout: str) -> str | None:
    match = re.search(r"Submitted batch job\s+(\d+)", stdout)
    return match.group(1) if match else None


def _scheduler_state(stdout: str) -> RunnerQueueState:
    value = stdout.strip().upper().splitlines()[0].split()[0].split("+")[0]
    if value in {"PENDING", "CONFIGURING"}:
        return RunnerQueueState.QUEUED
    if value in {"RUNNING", "COMPLETING"}:
        return RunnerQueueState.RUNNING
    if value == "COMPLETED":
        return RunnerQueueState.COMPLETED
    if value in {"CANCELLED", "PREEMPTED"}:
        return RunnerQueueState.CANCELLED
    return RunnerQueueState.FAILED


def _scheduler_failure(run_id: str, stdout: str) -> RunnerFailure | None:
    value = stdout.strip().upper().splitlines()[0].split()[0].split("+")[0]
    if value == "TIMEOUT":
        return _failure(
            run_id=run_id,
            kind=RunnerFailureKind.TIMEOUT,
            message="Slurm reported a timeout state.",
            retryable=True,
        )
    if value in {"FAILED", "NODE_FAIL", "OUT_OF_MEMORY", "BOOT_FAIL"}:
        return _failure(
            run_id=run_id,
            kind=RunnerFailureKind.UNKNOWN,
            message=f"Slurm reported terminal state {value}.",
            retryable=False,
        )
    return None


def _log_filename(handle: RunHandle, stream: str) -> str:
    job_id = handle.external_id or "unknown"
    suffix = "err" if stream == "stderr" else "out"
    return f"slurm-{job_id}.{suffix}"


def _is_filename(value: str) -> bool:
    path = PurePosixPath(value)
    return bool(value) and path.name == value and value not in {".", ".."}


def _parse_checksums(stdout: str) -> dict[str, str]:
    checksums: dict[str, str] = {}
    for line in stdout.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line.strip())
        if match and _is_filename(match.group(2)):
            checksums[match.group(2)] = match.group(1).lower()
    return checksums


def _command_is_authorized(command: list[str], allowed_commands: list[str]) -> bool:
    command_text = " ".join(command)
    return bool(command_text) and any(
        fnmatch.fnmatchcase(command_text, pattern) for pattern in allowed_commands
    )


def _command_failure_message(label: str, result: RemoteCommandResult) -> str:
    if result.timed_out:
        return f"{label} timed out."
    detail = result.stderr.strip() or result.stdout.strip() or "no remote output"
    return f"{label} failed with exit code {result.return_code}: {detail}"
