from __future__ import annotations

import fnmatch
import re
import shlex
import subprocess
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import PurePosixPath
from typing import Protocol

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
from pydantic import BaseModel, ConfigDict, Field, model_validator

SSH_SLURM_TRANSPORT_PROFILE_VERSION = "chem_compute_ops.ssh_slurm_transport_profile.v1"
_REQUIRED_LIFECYCLE_COMMANDS = frozenset(
    {"sbatch", "squeue", "sacct", "tail", "sha256sum", "scancel"}
)
_SAFE_SSH_TARGET = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.@-]*")
_SAFE_COMMAND_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.+-]*")


@dataclass(frozen=True)
class RemoteCommandResult:
    return_code: int
    stdout: str = ""
    stderr: str = ""
    timed_out: bool = False


class SshSlurmTransportProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = SSH_SLURM_TRANSPORT_PROFILE_VERSION
    profile_id: str = Field(min_length=1)
    transport_kind: str = "openssh"
    ssh_target: str = Field(min_length=1)
    remote_root: str = Field(min_length=1)
    ssh_executable: str = Field(min_length=1)
    allowed_commands: tuple[str, ...] = Field(min_length=1)
    connect_timeout_seconds: int = Field(ge=1, le=300)
    command_timeout_seconds: int = Field(ge=1, le=86400)
    plugin_id: str = "ops.ssh_slurm"
    source_profile_ref: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_transport_profile(self) -> SshSlurmTransportProfile:
        if self.contract_version != SSH_SLURM_TRANSPORT_PROFILE_VERSION:
            raise ValueError("SSH/Slurm transport profile contract version mismatch")
        if self.transport_kind != "openssh":
            raise ValueError("SSH/Slurm transport profile must use openssh")
        if _SAFE_SSH_TARGET.fullmatch(self.ssh_target) is None:
            raise ValueError("SSH/Slurm transport profile requires a safe SSH target")
        remote_root = PurePosixPath(self.remote_root)
        if (
            not remote_root.is_absolute()
            or remote_root == PurePosixPath("/")
            or ".." in remote_root.parts
        ):
            raise ValueError("SSH/Slurm transport profile requires a bounded absolute remote root")
        if any(character in self.ssh_executable for character in "\r\n\0"):
            raise ValueError("SSH/Slurm transport profile has an invalid SSH executable")
        executable_name = re.split(r"[\\/]", self.ssh_executable)[-1].lower()
        if executable_name not in {"ssh", "ssh.exe"}:
            raise ValueError("SSH/Slurm transport profile requires the OpenSSH executable")
        if not self.plugin_id.strip() or not self.source_profile_ref.strip():
            raise ValueError("SSH/Slurm transport profile refs must be non-empty")
        if len(self.allowed_commands) != len(set(self.allowed_commands)):
            raise ValueError("SSH/Slurm transport profile commands must be unique")
        if any(_SAFE_COMMAND_NAME.fullmatch(command) is None for command in self.allowed_commands):
            raise ValueError("SSH/Slurm transport profile command names are invalid")
        missing = sorted(_REQUIRED_LIFECYCLE_COMMANDS.difference(self.allowed_commands))
        if missing:
            raise ValueError(
                "SSH/Slurm transport profile is missing required lifecycle commands: "
                + ", ".join(missing)
            )
        if self.connect_timeout_seconds > self.command_timeout_seconds:
            raise ValueError("SSH connect timeout cannot exceed the command timeout ceiling")
        return self


class RemoteCommandExecutor(Protocol):
    """Transport owned by deployment code, not by an engine package."""

    transport_profile: SshSlurmTransportProfile

    def run(
        self,
        *,
        target: str,
        workdir: str,
        command: list[str],
        timeout_seconds: int,
    ) -> RemoteCommandResult: ...


class OpenSshRemoteCommandExecutor:
    """Profile-bound OpenSSH transport for the shared runner port."""

    def __init__(self, transport_profile: SshSlurmTransportProfile) -> None:
        self.transport_profile = SshSlurmTransportProfile.model_validate(
            transport_profile.model_dump(mode="python")
        )

    def run(
        self,
        *,
        target: str,
        workdir: str,
        command: list[str],
        timeout_seconds: int,
    ) -> RemoteCommandResult:
        profile = self.transport_profile
        if target != profile.ssh_target:
            raise ValueError("SSH target does not match the bound transport profile")
        checked_workdir = _validate_remote_workdir(profile.remote_root, workdir)
        if not command or command[0] not in profile.allowed_commands:
            raise ValueError("Remote command is not allowed by the transport profile")
        if timeout_seconds < 1 or timeout_seconds > profile.command_timeout_seconds:
            raise ValueError("Remote command timeout exceeds the transport profile")
        if any(
            not argument or any(character in argument for character in "\r\n\0")
            for argument in command
        ):
            raise ValueError("Remote command contains an invalid argument")

        remote_command = f"cd -- {shlex.quote(str(checked_workdir))} && {shlex.join(command)}"
        local_command = [
            profile.ssh_executable,
            "-n",
            "-T",
            "-o",
            "BatchMode=yes",
            "-o",
            "ClearAllForwardings=yes",
            "-o",
            "PermitLocalCommand=no",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"ConnectTimeout={profile.connect_timeout_seconds}",
            profile.ssh_target,
            remote_command,
        ]
        try:
            result = subprocess.run(
                local_command,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=timeout_seconds,
                check=False,
                shell=False,
            )
        except subprocess.TimeoutExpired as exc:
            return RemoteCommandResult(
                return_code=124,
                stdout=_subprocess_output_text(exc.stdout),
                stderr=_subprocess_output_text(exc.stderr),
                timed_out=True,
            )
        except OSError as exc:
            return RemoteCommandResult(
                return_code=127,
                stderr=f"OpenSSH transport unavailable: {exc}",
            )
        return RemoteCommandResult(
            return_code=result.returncode,
            stdout=result.stdout,
            stderr=result.stderr,
        )


@dataclass
class _RemoteRunRecord:
    handle: RunHandle
    state: RunnerQueueState
    remote_workdir: PurePosixPath


@dataclass(frozen=True)
class _AuthorizationDecision:
    receipt_ref: DomainRef
    failure: RunnerFailure | None


class SshSlurmRunner(RunnerPort):
    """Authorized RunnerPort bound to one deployment transport profile."""

    def __init__(
        self,
        *,
        transport_profile: SshSlurmTransportProfile,
        executor: RemoteCommandExecutor | None = None,
    ) -> None:
        profile = SshSlurmTransportProfile.model_validate(
            transport_profile.model_dump(mode="python")
        )
        bound_executor = executor or OpenSshRemoteCommandExecutor(profile)
        try:
            executor_profile = SshSlurmTransportProfile.model_validate(
                bound_executor.transport_profile.model_dump(mode="python")
            )
        except (AttributeError, TypeError, ValueError) as exc:
            raise ValueError("SSH/Slurm executor must expose its transport profile") from exc
        if executor_profile != profile:
            raise ValueError("SSH/Slurm executor transport profile does not match the runner")
        self.transport_profile = profile
        self.profile_id = profile.profile_id
        self.target = profile.ssh_target
        self.executor = bound_executor
        self.plugin_id = profile.plugin_id
        self.command_timeout_seconds = profile.command_timeout_seconds
        self._runs: dict[str, _RemoteRunRecord] = {}
        self._authorization_receipts = AuthorizationReceiptJournal()

    def get_authorization_receipt(
        self,
        receipt_ref: DomainRef | str,
    ) -> AuthorizationEvidenceReceiptModel:
        return self._authorization_receipts.get(receipt_ref)

    def authorization_receipt_refs(self) -> list[DomainRef]:
        return self._authorization_receipts.refs()

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        remote_workdir, binding_blockers = _request_remote_workdir(
            request,
            transport_profile=self.transport_profile,
        )
        binding_id = (
            request.remote_execution_binding.binding_id
            if request.remote_execution_binding is not None
            else "unbound"
        )
        run_id = _run_id(request.input_bundle.task_id, self.profile_id, binding_id)
        command = list(request.input_bundle.command_preview)
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.submit",
            authoritative_refs=[
                request.execution_package.execution_package_id,
                request.input_bundle.task_id,
                binding_id,
            ],
            command=command,
            requested_profile_id=request.runner_profile_id,
            now=request.requested_at,
            additional_blockers=binding_blockers,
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
        if remote_workdir is None:
            raise ValueError("remote execution binding admitted without a workdir")

        result = self.executor.run(
            target=self.target,
            workdir=str(remote_workdir),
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
                queue_status=_queue_status(
                    run_id,
                    RunnerQueueState.FAILED,
                    failure,
                    decision.receipt_ref,
                ),
                failure=failure,
                authorization_receipt_ref=decision.receipt_ref,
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
                queue_status=_queue_status(
                    run_id,
                    RunnerQueueState.FAILED,
                    failure,
                    decision.receipt_ref,
                ),
                failure=failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        handle = RunHandle(
            run_id=run_id,
            task_id=request.input_bundle.task_id,
            runner_profile_id=self.profile_id,
            external_id=job_id,
            remote_execution_binding=request.remote_execution_binding,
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
        self._runs[run_id] = _RemoteRunRecord(
            handle=handle,
            state=RunnerQueueState.SUBMITTED,
            remote_workdir=remote_workdir,
        )
        return RunnerSubmitResult(
            request_id=request.request_id,
            run_handle=handle,
            queue_status=_queue_status(
                run_id,
                RunnerQueueState.SUBMITTED,
                authorization_receipt_ref=decision.receipt_ref,
            ),
            authorization_receipt_ref=decision.receipt_ref,
            canonical_execution_context=handle.canonical_execution_context,
            canonical_execution_chain=handle.canonical_execution_chain,
        )

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus:
        record = self._require_record(request.run_handle)
        queue_command = [
            "squeue",
            "-h",
            "-j",
            record.handle.external_id or "",
            "-o",
            "%T",
        ]
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.observe",
            authoritative_refs=[record.handle.run_id],
            command=queue_command,
            requested_profile_id=record.handle.runner_profile_id,
            now=request.requested_at,
        )
        if decision.failure is not None:
            return _queue_status(
                record.handle.run_id,
                RunnerQueueState.BLOCKED,
                decision.failure,
                decision.receipt_ref,
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(record.remote_workdir),
            command=queue_command,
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
                decision.receipt_ref,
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
                decision.receipt_ref,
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
            accounting_decision = self._authorization_decision(
                authorization=request.authorization,
                action="run.observe",
                authoritative_refs=[record.handle.run_id],
                command=sacct_command,
                requested_profile_id=record.handle.runner_profile_id,
                now=request.requested_at,
            )
            if accounting_decision.failure is not None:
                return _queue_status(
                    record.handle.run_id,
                    RunnerQueueState.BLOCKED,
                    accounting_decision.failure,
                    accounting_decision.receipt_ref,
                )
            decision = accounting_decision
            result = self.executor.run(
                target=self.target,
                workdir=str(record.remote_workdir),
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
                    decision.receipt_ref,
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
                    decision.receipt_ref,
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
                    decision.receipt_ref,
                )

        state = _scheduler_state(scheduler_output)
        record.state = state
        return _queue_status(
            record.handle.run_id,
            state,
            _scheduler_failure(record.handle.run_id, scheduler_output),
            decision.receipt_ref,
        )

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]:
        record = self._require_record(request.run_handle)
        filename = _log_filename(record.handle, request.stream.value)
        command = ["tail", "-c", str(request.max_bytes), str(record.remote_workdir / filename)]
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.logs",
            authoritative_refs=[record.handle.run_id],
            command=command,
            requested_profile_id=record.handle.runner_profile_id,
        )
        if decision.failure is not None:
            raise ValueError(
                "SSH/Slurm log access blocked: "
                f"{decision.failure.kind.value}; "
                f"authorization_receipt_ref={decision.receipt_ref.ref_id}"
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(record.remote_workdir),
            command=command,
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
                authorization_receipt_ref=decision.receipt_ref,
            )
        ]

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult:
        record = self._require_record(request.run_handle)
        expected_files = request.collection_package.expected_required_files
        command = ["sha256sum", *expected_files]
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.collect",
            authoritative_refs=[record.handle.run_id, request.request_id],
            command=command,
            requested_profile_id=record.handle.runner_profile_id,
        )
        if decision.failure is not None:
            return RunnerArtifactCollectionResult(
                request_id=request.request_id,
                artifact_bundle=ArtifactBundle(run_id=record.handle.run_id),
                queue_status=_queue_status(
                    record.handle.run_id,
                    RunnerQueueState.BLOCKED,
                    decision.failure,
                    decision.receipt_ref,
                ),
                failure=decision.failure,
                authorization_receipt_ref=decision.receipt_ref,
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
                queue_status=_queue_status(
                    record.handle.run_id,
                    RunnerQueueState.FAILED,
                    failure,
                    decision.receipt_ref,
                ),
                failure=failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(record.remote_workdir),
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
                queue_status=_queue_status(
                    record.handle.run_id,
                    RunnerQueueState.FAILED,
                    failure,
                    decision.receipt_ref,
                ),
                failure=failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        checksums = _parse_checksums(result.stdout)
        artifacts = [
            ArtifactReceipt(
                artifact_id=f"artifact.{record.handle.run_id}.{filename}",
                uri=f"ssh://{self.target}{record.remote_workdir / filename}",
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
                queue_status=_queue_status(
                    record.handle.run_id,
                    RunnerQueueState.FAILED,
                    failure,
                    decision.receipt_ref,
                ),
                failure=failure,
                authorization_receipt_ref=decision.receipt_ref,
            )
        return RunnerArtifactCollectionResult(
            request_id=request.request_id,
            artifact_bundle=ArtifactBundle(run_id=record.handle.run_id, artifacts=artifacts),
            queue_status=_queue_status(
                record.handle.run_id,
                record.state,
                authorization_receipt_ref=decision.receipt_ref,
            ),
            authorization_receipt_ref=decision.receipt_ref,
        )

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult:
        record = self._require_record(request.run_handle)
        command = ["scancel", record.handle.external_id or ""]
        decision = self._authorization_decision(
            authorization=request.authorization,
            action="run.cancel",
            authoritative_refs=[record.handle.run_id, request.request_id],
            command=command,
            requested_profile_id=record.handle.runner_profile_id,
            now=request.requested_at,
        )
        if decision.failure is not None:
            return RunnerCancelResult(
                request_id=request.request_id,
                run_handle=record.handle,
                queue_status=_queue_status(
                    record.handle.run_id,
                    RunnerQueueState.BLOCKED,
                    decision.failure,
                    decision.receipt_ref,
                ),
                cancellation_accepted=False,
                failure=decision.failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        result = self.executor.run(
            target=self.target,
            workdir=str(record.remote_workdir),
            command=command,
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
                queue_status=_queue_status(
                    record.handle.run_id,
                    record.state,
                    failure,
                    decision.receipt_ref,
                ),
                cancellation_accepted=False,
                failure=failure,
                authorization_receipt_ref=decision.receipt_ref,
            )

        record.state = RunnerQueueState.CANCELLED
        return RunnerCancelResult(
            request_id=request.request_id,
            run_handle=record.handle,
            queue_status=_queue_status(
                record.handle.run_id,
                record.state,
                authorization_receipt_ref=decision.receipt_ref,
            ),
            cancellation_accepted=True,
            authorization_receipt_ref=decision.receipt_ref,
        )

    def _authorization_decision(
        self,
        *,
        authorization: ComputeAuthorization,
        action: str,
        authoritative_refs: list[str],
        command: list[str],
        requested_profile_id: str,
        now: datetime | None = None,
        additional_blockers: list[str] | None = None,
    ) -> _AuthorizationDecision:
        gate = self._authorization_gate(
            authorization=authorization,
            action=action,
            command=command,
            requested_profile_id=requested_profile_id,
            now=now,
            additional_blockers=additional_blockers,
        )
        receipt = build_compute_authorization_evidence_receipt(
            authorization,
            gate=gate,
            action=action,
            target_environment=f"cluster:{self.target}",
            authoritative_refs=authoritative_refs,
            runner_profile_ref=requested_profile_id,
            command=" ".join(command),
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
        command: list[str],
        requested_profile_id: str,
        now: datetime | None,
        additional_blockers: list[str] | None = None,
    ) -> GateResult:
        if authorization.authorization_ticket_ref is None:
            return _authorization_gate_result(
                authorization,
                blockers=["missing_authorization_ticket"],
            )
        blockers: list[str] = list(additional_blockers or ())
        if action not in authorization.allowed_actions:
            blockers.append("action_not_authorized")
        if authorization.target_environment != f"cluster:{self.target}":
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
        if requested_profile_id != self.profile_id:
            blockers.append("requested_runner_profile_mismatch")
        if self.profile_id not in authorization.allowed_runner_profiles:
            blockers.append("runner_profile_not_authorized")
        if self.plugin_id not in authorization.allowed_plugins:
            blockers.append("plugin_not_authorized")
        if (
            authorization.max_walltime_minutes < 1
            or authorization.max_nodes < 1
            or authorization.max_cpus < 1
        ):
            blockers.append("invalid_resource_budget")
        if not command or command[0] not in self.transport_profile.allowed_commands:
            blockers.append("transport_command_not_allowed")
        if action == "run.submit" and (not command or command[0] != "sbatch"):
            blockers.append("slurm_submit_command_required")
        if not _command_is_authorized(command, authorization.allowed_commands):
            blockers.append("command_not_authorized")
        if not authorization.stop_conditions:
            blockers.append("missing_stop_conditions")
        return _authorization_gate_result(authorization, blockers=blockers)

    def _require_record(self, handle: RunHandle) -> _RemoteRunRecord:
        record = self._runs.get(handle.run_id)
        checked_handle = RunHandle.model_validate(handle.model_dump(mode="python"))
        if record is None or record.handle != checked_handle:
            raise ValueError("SSH/Slurm runner does not recognize this run handle.")
        return record


_TERMINAL_STATES = {
    RunnerQueueState.COMPLETED,
    RunnerQueueState.FAILED,
    RunnerQueueState.CANCELLED,
    RunnerQueueState.BLOCKED,
}


def _validate_remote_workdir(
    remote_root: str,
    workdir: str,
) -> PurePosixPath:
    root = PurePosixPath(remote_root)
    candidate = PurePosixPath(workdir)
    if not candidate.is_absolute() or ".." in candidate.parts or candidate == root:
        raise ValueError("SSH/Slurm remote workdir must be a child of the configured remote root")
    try:
        candidate.relative_to(root)
    except ValueError as exc:
        raise ValueError("SSH/Slurm remote workdir is outside the configured remote root") from exc
    return candidate


def _request_remote_workdir(
    request: RunnerSubmitRequest,
    *,
    transport_profile: SshSlurmTransportProfile,
) -> tuple[PurePosixPath | None, list[str]]:
    binding = request.remote_execution_binding
    if binding is None:
        return None, ["remote_execution_binding_required"]
    blockers: list[str] = []
    if binding.runner_profile_ref != transport_profile.profile_id:
        blockers.append("remote_execution_runner_profile_mismatch")
    if binding.transport_target != transport_profile.ssh_target:
        blockers.append("remote_execution_target_mismatch")
    if binding.authorization_ref != request.authorization.authorization_id:
        blockers.append("remote_execution_authorization_mismatch")
    try:
        workdir = _validate_remote_workdir(
            transport_profile.remote_root,
            binding.remote_workdir,
        )
    except ValueError:
        blockers.append("remote_execution_workdir_out_of_scope")
        workdir = None
    chdir_values = _sbatch_chdir_values(request.input_bundle.command_preview)
    if workdir is not None and any(value != str(workdir) for value in chdir_values):
        blockers.append("remote_execution_command_workdir_mismatch")
    return workdir, blockers


def _sbatch_chdir_values(command: list[str]) -> tuple[str, ...]:
    values: list[str] = []
    index = 0
    while index < len(command):
        argument = command[index]
        if argument.startswith("--chdir="):
            values.append(argument.removeprefix("--chdir="))
        elif argument == "--chdir":
            if index + 1 >= len(command):
                values.append("")
            else:
                index += 1
                values.append(command[index])
        index += 1
    return tuple(values)


def _subprocess_output_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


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
        scheduler_state=f"SLURM_{state.value.upper()}",
        failure=failure,
        authorization_receipt_ref=authorization_receipt_ref,
    )


def _authorization_gate_result(
    authorization: ComputeAuthorization,
    *,
    blockers: list[str],
) -> GateResult:
    return GateResult(
        gate_id="ops.ssh_slurm_runner.authorization",
        status=GateStatus.PASS if not blockers else GateStatus.FAIL,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "SSH/Slurm runner authorization passed."
            if not blockers
            else "SSH/Slurm runner authorization failed."
        ),
        evidence_refs=[authorization.authorization_ticket_ref or authorization.authorization_id],
        blockers=blockers,
    )


def _authorization_failure_from_gate(
    gate: GateResult,
    receipt_ref: DomainRef,
) -> RunnerFailure | None:
    if gate.status == GateStatus.PASS:
        return None
    blocker = gate.blockers[0]
    if blocker == "compute_authorization_expired":
        kind = RunnerFailureKind.AUTHORIZATION_EXPIRED
        message = "SSH/Slurm runner authorization is expired."
    elif blocker == "missing_authorization_ticket":
        kind = RunnerFailureKind.AUTHORIZATION_DENIED
        message = "SSH/Slurm runner requires ticket-backed authorization."
    else:
        kind = RunnerFailureKind.AUTHORIZATION_DENIED
        message = f"SSH/Slurm runner authorization was denied: {blocker}."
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


def _run_id(task_id: str, profile_id: str, binding_id: str) -> str:
    binding_suffix = binding_id.removeprefix("remote-execution.")[:16]
    return f"run.ssh-slurm.{_slug(task_id)}.{_slug(profile_id)}.{_slug(binding_suffix)}"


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
