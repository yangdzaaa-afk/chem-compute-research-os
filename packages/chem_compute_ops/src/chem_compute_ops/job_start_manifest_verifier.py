"""Remote scheduler and manifest verification immediately after submission."""

from __future__ import annotations

import fnmatch
import json
import re
from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Protocol

from chem_compute_core.contracts import ComputeAuthorization, DomainRef, RemoteExecutionBindingV1
from chem_compute_core.job_start_verification import (
    JobStartManifestVerificationBlockerCode,
    JobStartManifestVerificationRequestV1,
    JobStartManifestVerificationStatus,
    JobStartManifestVerificationV1,
)
from chem_compute_core.submission_gate import SubmissionInputManifest

from chem_compute_ops.ssh_slurm_runner import (
    RemoteCommandExecutor,
    RemoteCommandResult,
    SshSlurmTransportProfile,
)


class StagedSubmissionManifestResolverPort(Protocol):
    def resolve_manifest(
        self,
        binding: RemoteExecutionBindingV1,
    ) -> SubmissionInputManifest: ...


class RemoteJobStartManifestVerifier:
    def __init__(
        self,
        *,
        verifier_ref: DomainRef,
        transport_profile: SshSlurmTransportProfile,
        executor: RemoteCommandExecutor,
        authorization: ComputeAuthorization,
        manifest_resolver: StagedSubmissionManifestResolverPort,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if verifier_ref.ref_type != "job_start_manifest_verifier":
            raise ValueError("job-start verifier ref type mismatch")
        profile = SshSlurmTransportProfile.model_validate(
            transport_profile.model_dump(mode="python")
        )
        executor_profile = SshSlurmTransportProfile.model_validate(
            executor.transport_profile.model_dump(mode="python")
        )
        if executor_profile != profile:
            raise ValueError("job-start verifier executor profile mismatch")
        self.verifier_ref = verifier_ref
        self.transport_profile = profile
        self._executor = executor
        self._authorization = ComputeAuthorization.model_validate(
            authorization.model_dump(mode="python")
        )
        self._manifest_resolver = manifest_resolver
        self._clock = clock or (lambda: datetime.now(UTC))

    def verify(
        self,
        request: JobStartManifestVerificationRequestV1,
    ) -> JobStartManifestVerificationV1:
        checked = JobStartManifestVerificationRequestV1.model_validate(
            request.model_dump(mode="python")
        )
        binding = checked.expected_binding
        observed_at = _utc(self._clock())
        if observed_at < checked.requested_at:
            raise ValueError("job-start verifier clock predates the request")
        blockers: list[JobStartManifestVerificationBlockerCode] = []

        if self.verifier_ref != binding.job_start_verifier_ref:
            blockers.append(JobStartManifestVerificationBlockerCode.VERIFIER_MISMATCH)
        if (
            binding.runner_profile_ref != self.transport_profile.profile_id
            or binding.transport_target != self.transport_profile.ssh_target
            or checked.run_handle.runner_profile_id != self.transport_profile.profile_id
        ):
            blockers.append(JobStartManifestVerificationBlockerCode.JOB_BINDING_MISMATCH)
        if not _workdir_is_bound(
            self.transport_profile.remote_root,
            binding.remote_workdir,
            binding.namespace,
        ):
            blockers.append(JobStartManifestVerificationBlockerCode.REMOTE_WORKDIR_MISMATCH)
        if (
            binding.authorization_ref != self._authorization.authorization_id
            or not _authorization_is_current(
                self._authorization,
                profile=self.transport_profile,
                now=observed_at,
            )
        ):
            blockers.append(JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED)

        expected_manifest: SubmissionInputManifest | None = None
        try:
            expected_manifest = SubmissionInputManifest.model_validate(
                self._manifest_resolver.resolve_manifest(binding).model_dump(mode="python")
            )
        except Exception:
            blockers.append(JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED)
        if (
            expected_manifest is not None
            and expected_manifest.content_sha256 != binding.staged_manifest_sha256
        ):
            blockers.append(JobStartManifestVerificationBlockerCode.MANIFEST_DRIFT)

        scheduler_job_id = checked.run_handle.external_id or ""
        if re.fullmatch(r"[0-9]+", scheduler_job_id) is None:
            blockers.append(JobStartManifestVerificationBlockerCode.JOB_BINDING_MISMATCH)

        observed_manifest_sha256 = binding.staged_manifest_sha256
        if not blockers and expected_manifest is not None:
            scheduler_blocker = self._verify_scheduler_job(
                scheduler_job_id=scheduler_job_id,
                remote_workdir=binding.remote_workdir,
            )
            if scheduler_blocker is not None:
                blockers.append(scheduler_blocker)
            else:
                labels = [item.label for item in expected_manifest.files]
                command = ["sha256sum", *labels]
                if not _command_is_authorized(self._authorization, command):
                    blockers.append(JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED)
                else:
                    result = self._executor.run(
                        target=self.transport_profile.ssh_target,
                        workdir=binding.remote_workdir,
                        command=command,
                        timeout_seconds=self.transport_profile.command_timeout_seconds,
                    )
                    if result.timed_out or result.return_code != 0:
                        blockers.append(
                            JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED
                        )
                    else:
                        try:
                            observed = _parse_hashes(result.stdout)
                        except ValueError:
                            blockers.append(
                                JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED
                            )
                        else:
                            expected = {item.label: item.sha256 for item in expected_manifest.files}
                            if observed != expected:
                                blockers.append(
                                    JobStartManifestVerificationBlockerCode.MANIFEST_DRIFT
                                )
                                observed_manifest_sha256 = _observed_manifest_sha256(
                                    namespace=expected_manifest.namespace,
                                    observed=observed,
                                )

        normalized = tuple(dict.fromkeys(blockers))
        status = (
            JobStartManifestVerificationStatus.VERIFIED
            if not normalized
            else JobStartManifestVerificationStatus.REJECTED
        )
        result_verifier_ref = binding.job_start_verifier_ref
        return JobStartManifestVerificationV1.issue(
            request=checked,
            verifier_ref=result_verifier_ref,
            observed_manifest_sha256=observed_manifest_sha256,
            observed_at=observed_at,
            status=status,
            blockers=normalized,
        )

    def _verify_scheduler_job(
        self,
        *,
        scheduler_job_id: str,
        remote_workdir: str,
    ) -> JobStartManifestVerificationBlockerCode | None:
        command = ["squeue", "-h", "-j", scheduler_job_id, "-o", "%i"]
        if not _command_is_authorized(self._authorization, command):
            return JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED
        result = self._executor.run(
            target=self.transport_profile.ssh_target,
            workdir=remote_workdir,
            command=command,
            timeout_seconds=self.transport_profile.command_timeout_seconds,
        )
        if result.timed_out or result.return_code != 0:
            return JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED
        observed_ids = _scheduler_job_ids(result)
        if not observed_ids:
            command = [
                "sacct",
                "-n",
                "-X",
                "-j",
                scheduler_job_id,
                "--format=JobIDRaw",
            ]
            if not _command_is_authorized(self._authorization, command):
                return JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED
            result = self._executor.run(
                target=self.transport_profile.ssh_target,
                workdir=remote_workdir,
                command=command,
                timeout_seconds=self.transport_profile.command_timeout_seconds,
            )
            if result.timed_out or result.return_code != 0:
                return JobStartManifestVerificationBlockerCode.OBSERVATION_UNTRUSTED
            observed_ids = _scheduler_job_ids(result)
        if observed_ids != {scheduler_job_id}:
            return JobStartManifestVerificationBlockerCode.JOB_BINDING_MISMATCH
        return None


def _authorization_is_current(
    authorization: ComputeAuthorization,
    *,
    profile: SshSlurmTransportProfile,
    now: datetime,
) -> bool:
    return (
        authorization.authorization_ticket_ref is not None
        and "run.observe" in authorization.allowed_actions
        and authorization.target_environment == f"cluster:{profile.ssh_target}"
        and profile.profile_id in authorization.allowed_runner_profiles
        and profile.plugin_id in authorization.allowed_plugins
        and bool(authorization.stop_conditions)
        and _utc(authorization.expires_at) > now
    )


def _command_is_authorized(
    authorization: ComputeAuthorization,
    command: list[str],
) -> bool:
    text = " ".join(command)
    return bool(text) and any(
        fnmatch.fnmatchcase(text, pattern) for pattern in authorization.allowed_commands
    )


def _workdir_is_bound(remote_root: str, workdir: str, namespace: str) -> bool:
    root = PurePosixPath(remote_root)
    candidate = PurePosixPath(workdir)
    bound_namespace = PurePosixPath(namespace)
    try:
        relative = candidate.relative_to(root)
    except ValueError:
        return False
    return (
        candidate.is_absolute()
        and not bound_namespace.is_absolute()
        and "\\" not in workdir
        and "\\" not in namespace
        and relative == bound_namespace
        and all(part not in {"", ".", ".."} for part in relative.parts)
    )


def _scheduler_job_ids(result: RemoteCommandResult) -> set[str]:
    return {line.strip().split()[0] for line in result.stdout.splitlines() if line.strip()}


def _parse_hashes(stdout: str) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for line in stdout.splitlines():
        match = re.fullmatch(r"([0-9a-fA-F]{64})\s+\*?(.+)", line.strip())
        if match is None:
            raise ValueError("remote job-start hash output is malformed")
        label = match.group(2)
        path = PurePosixPath(label)
        if (
            not label
            or path.is_absolute()
            or "\\" in label
            or any(part in {"", ".", ".."} for part in path.parts)
            or label in hashes
        ):
            raise ValueError("remote job-start hash label is unsafe")
        hashes[label] = match.group(1).lower()
    if not hashes:
        raise ValueError("remote job-start hash output is empty")
    return hashes


def _observed_manifest_sha256(
    *,
    namespace: str,
    observed: dict[str, str],
) -> str:
    return sha256(
        json.dumps(
            {"namespace": namespace, "files": observed},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("job-start verifier timestamps must be timezone-aware")
    return value.astimezone(UTC)


__all__ = [
    "RemoteJobStartManifestVerifier",
    "StagedSubmissionManifestResolverPort",
]
