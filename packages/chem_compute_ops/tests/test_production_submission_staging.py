from __future__ import annotations

import base64
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ComputeAuthorization
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import chem_compute_core as core
import chem_compute_ops as ops

NOW = datetime(2026, 7, 27, 13, 0, tzinfo=UTC)


class _SigningIdentity:
    def __init__(self) -> None:
        self.private_key = Ed25519PrivateKey.generate()
        public = self.private_key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw,
        )
        self.public_key_b64 = base64.b64encode(public).decode("ascii")
        self.public_key_sha256 = sha256(public).hexdigest()
        self.key_id = f"ed25519.{self.public_key_sha256}"

    def sign(self, payload: bytes) -> str:
        return base64.b64encode(self.private_key.sign(payload)).decode("ascii")

    def verify(self, payload: bytes, signature_b64: str) -> bool:
        try:
            self.private_key.public_key().verify(
                base64.b64decode(signature_b64.encode("ascii"), validate=True),
                payload,
            )
        except (ValueError, TypeError):
            return False
        return True


class _Protector:
    def protect(self, plaintext: bytes) -> bytes:
        return b"protected:" + plaintext

    def unprotect(self, protected: bytes) -> bytes:
        prefix = b"protected:"
        if not protected.startswith(prefix):
            raise ValueError("invalid protected fixture")
        return protected.removeprefix(prefix)


class _RetainedStore:
    def __init__(self) -> None:
        self.bindings: dict[str, ops.RetainedSubmissionObjectBindingV1] = {}
        self.content: dict[str, bytes] = {}
        self.retain_calls: list[str] = []
        self.read_calls: list[str] = []
        self.fail_once_label: str | None = None

    def retain(
        self,
        *,
        label: str,
        content: bytes,
        expected_sha256: str,
        retain_until: datetime,
    ) -> ops.RetainedSubmissionObjectBindingV1:
        assert sha256(content).hexdigest() == expected_sha256
        self.retain_calls.append(label)
        if self.fail_once_label == label:
            self.fail_once_label = None
            raise ValueError("fixture retained write interrupted")
        if label in self.bindings:
            raise ValueError("fixture retained write requires the prior binding")
        binding = ops.RetainedSubmissionObjectBindingV1(
            label=label,
            object_key=f"inputs/{label}",
            content_sha256=expected_sha256,
            object_uri=f"s3://fixture/{label}?versionId=object-{len(self.bindings)}",
            manifest_uri=f"s3://fixture/{label}.manifest?versionId=manifest-{len(self.bindings)}",
            manifest_sha256=sha256(f"manifest:{label}".encode()).hexdigest(),
            object_version_id=f"object-{len(self.bindings)}",
            manifest_version_id=f"manifest-{len(self.bindings)}",
            retain_until=retain_until,
        )
        self.bindings[label] = binding
        self.content[label] = content
        return binding

    def read_exact(self, binding: ops.RetainedSubmissionObjectBindingV1) -> bytes:
        self.read_calls.append(binding.label)
        return self.content[binding.label]


class _RemoteExecutor:
    def __init__(
        self,
        profile: ops.SshSlurmTransportProfile,
        remote_content: dict[str, bytes],
    ) -> None:
        self.transport_profile = profile
        self.remote_content = remote_content
        self.calls: list[tuple[str, tuple[str, ...]]] = []
        self.scheduler_job_id = "4242"

    def run(
        self,
        *,
        target: str,
        workdir: str,
        command: list[str],
        timeout_seconds: int,
    ) -> ops.RemoteCommandResult:
        assert target == self.transport_profile.ssh_target
        assert timeout_seconds == self.transport_profile.command_timeout_seconds
        self.calls.append((workdir, tuple(command)))
        if command[0] == "squeue":
            return ops.RemoteCommandResult(
                return_code=0,
                stdout=f"{self.scheduler_job_id}\n",
            )
        if command[0] == "sha256sum":
            lines = [
                f"{sha256(self.remote_content[label]).hexdigest()}  {label}"
                for label in command[1:]
            ]
            return ops.RemoteCommandResult(return_code=0, stdout="\n".join(lines) + "\n")
        return ops.RemoteCommandResult(return_code=0)


class _Uploader:
    def __init__(
        self,
        profile: ops.SshSlurmTransportProfile,
        remote_content: dict[str, bytes],
    ) -> None:
        self.transport_profile = profile
        self.remote_content = remote_content
        self.calls: list[tuple[str, str]] = []
        self.fail_once_label: str | None = None

    def upload_bytes(
        self,
        *,
        target: str,
        remote_workdir: str,
        relative_path: str,
        content: bytes,
        timeout_seconds: int,
    ) -> ops.RemoteCommandResult:
        assert target == self.transport_profile.ssh_target
        assert timeout_seconds == self.transport_profile.command_timeout_seconds
        self.calls.append((remote_workdir, relative_path))
        if self.fail_once_label == relative_path:
            self.fail_once_label = None
            return ops.RemoteCommandResult(
                return_code=1,
                stderr="fixture upload interrupted",
            )
        self.remote_content[relative_path] = content
        return ops.RemoteCommandResult(return_code=0)


def _transport_profile() -> ops.SshSlurmTransportProfile:
    return ops.SshSlurmTransportProfile(
        profile_id="runner.vasp.fixture",
        ssh_target="vasp-fixture",
        remote_root="/srv/chem-compute",
        ssh_executable="ssh.exe",
        allowed_commands=(
            "sbatch",
            "squeue",
            "sacct",
            "tail",
            "sha256sum",
            "scancel",
            "mkdir",
        ),
        connect_timeout_seconds=5,
        command_timeout_seconds=30,
        source_profile_ref="profile.vasp.fixture",
    )


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization.fixture",
        operator="Codex",
        purpose="Stage one exact NEB input set.",
        allowed_plugins=["ops.ssh_slurm"],
        allowed_runner_profiles=["runner.vasp.fixture"],
        max_walltime_minutes=30,
        expires_at=NOW + timedelta(hours=1),
        allowed_commands=[
            "mkdir *",
            "scp *",
            "sha256sum *",
            "squeue *",
            "sacct *",
            "sbatch *",
        ],
        max_nodes=1,
        max_cpus=8,
        max_storage_gb=1.0,
        stop_conditions=["stop on any staging or hash mismatch"],
        authorization_ticket_ref="authorization-ticket.fixture",
        approval_decision_ref="approval.fixture",
        side_effect_level="P4",
        allowed_actions=["run.stage", "run.submit", "run.observe"],
        target_environment="cluster:vasp-fixture",
    )


def _requirement() -> core.ProductionIsolationRequirementV1:
    return core.ProductionIsolationRequirementV1(
        verifier_ref=core.DomainRef(
            ref_id="production-isolation-verifier.fixture",
            ref_type="production_isolation_verifier",
        ),
        authority_ref=core.DomainRef(
            ref_id="staging-isolation-authority.fixture",
            ref_type="staging_isolation_authority",
        ),
        enforcement_profile_ref=core.DomainRef(
            ref_id="s3-object-lock.fixture",
            ref_type="production_isolation_enforcement_profile",
        ),
        service_identity="service.vasp-staging.fixture",
        caller_identity="caller.codex.fixture",
        scheduler_identity="scheduler.slurm.fixture",
    )


def _write_inputs(source: Path) -> core.SubmissionInputManifest:
    files = {
        "00/POSCAR": b"POSCAR-00\n",
        "POTCAR": b"POTCAR-SECRET-FIXTURE\n",
        "submit.sh": b"#!/bin/sh\nvasp_std\n",
    }
    for label, content in files.items():
        path = source / Path(*label.split("/"))
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    bindings = tuple(
        core.SubmissionHashBinding(label=label, sha256=sha256(content).hexdigest())
        for label, content in files.items()
    )
    return core.SubmissionInputManifest.issue(
        namespace="local/neb.fixture",
        files=bindings,
        structure_sha256=sha256(files["00/POSCAR"]).hexdigest(),
        script_sha256=sha256(files["submit.sh"]).hexdigest(),
    )


def _context(
    *,
    source: Path,
    local_manifest: core.SubmissionInputManifest,
) -> ops.ProductionSubmissionStagingContextV1:
    staged_manifest = core.SubmissionInputManifest.issue(
        namespace="neb/authorization.fixture",
        files=local_manifest.files,
        structure_sha256=local_manifest.structure_sha256,
        script_sha256=local_manifest.script_sha256,
        restart_sha256=local_manifest.restart_sha256,
    )
    return ops.ProductionSubmissionStagingContextV1(
        request_id="staging.fixture",
        campaign_id="campaign.fixture",
        task_key="task.neb.fixture",
        source_locator=source,
        source_ref=core.DomainRef(
            ref_id="materialized-input.fixture",
            ref_type="materialized_input_bundle",
        ),
        expected_local_manifest=local_manifest,
        expected_staged_manifest=staged_manifest,
        authorization=_authorization(),
        runner_profile_ref="runner.vasp.fixture",
        production_isolation_requirement=_requirement(),
        job_start_verifier_ref=core.DomainRef(
            ref_id="job-start-manifest-verifier.fixture",
            ref_type="job_start_manifest_verifier",
        ),
        remote_workdir="/srv/chem-compute/neb/authorization.fixture",
    )


def _session(tmp_path: Path):
    project_root = (tmp_path / "project").absolute()
    source = project_root / "inputs" / "neb"
    source.mkdir(parents=True)
    local_manifest = _write_inputs(source)
    context = _context(source=source, local_manifest=local_manifest)
    profile = _transport_profile()
    store = _RetainedStore()
    remote_content: dict[str, bytes] = {}
    executor = _RemoteExecutor(profile, remote_content)
    uploader = _Uploader(profile, remote_content)
    identity = _SigningIdentity()
    session = ops.ProductionSubmissionStagingSession(
        project_root=project_root,
        descriptor_root=project_root / ".chem-compute" / "submission-staging",
        context=context,
        retained_store=store,
        transport_profile=profile,
        executor=executor,
        uploader=uploader,
        signing_identity=identity,
        retention_days=365,
        attestation_validity_seconds=300,
        clock=lambda: NOW,
    )
    return session, context, store, executor, uploader, identity


def test_production_staging_starts_remote_directory_creation_from_child_anchor(
    tmp_path: Path,
) -> None:
    session, _, _, _, _, _ = _session(tmp_path)

    commands = session._remote_workdir_commands()

    assert commands == [
        (
            "/srv/chem-compute/neb",
            ["mkdir", "--", "authorization.fixture"],
        )
    ]


def test_production_staging_retains_uploads_hashes_and_signs_descriptor(
    tmp_path: Path,
) -> None:
    session, context, store, executor, uploader, identity = _session(tmp_path)

    local_readback = session.read_local(
        source_locator=context.source_locator,
        source_ref=context.source_ref,
    )
    staged = session.stage(
        source_locator=context.source_locator,
        source_ref=context.source_ref,
    )
    staged_readback = session.readback(staged_locator=staged.staged_locator)

    labels = tuple(item.label for item in context.expected_staged_manifest.files)
    assert local_readback.manifest == context.expected_local_manifest
    assert staged.manifest == context.expected_staged_manifest
    assert staged_readback.manifest == context.expected_staged_manifest
    assert staged_readback.immutable is True
    assert staged_readback.overwrite_allowed is False
    assert staged_readback.production_isolation_verified is True
    assert tuple(store.retain_calls) == labels
    assert tuple(store.read_calls) == labels + labels
    assert tuple(label for _, label in uploader.calls) == labels
    assert executor.calls[-1] == (
        context.remote_workdir,
        ("sha256sum", *labels),
    )
    assert staged.remote_execution_binding.remote_workdir == context.remote_workdir
    assert staged.remote_execution_binding.staged_readback_receipt_id == staged_readback.receipt_id
    assert staged.production_isolation_attestation.claims.authority_key_id == identity.key_id

    trust = ops.Ed25519ProductionIsolationTrustProfile(
        profile_ref=core.DomainRef(
            ref_id="production-isolation-trust.fixture",
            ref_type="production_isolation_trust_profile",
        ),
        authority_ref=_requirement().authority_ref,
        enforcement_profile_ref=_requirement().enforcement_profile_ref,
        key_id=identity.key_id,
        public_key_b64=identity.public_key_b64,
        public_key_sha256=identity.public_key_sha256,
        max_validity_seconds=300,
    )
    verification = ops.Ed25519ProductionIsolationVerifier(
        verifier_ref=_requirement().verifier_ref,
        trust_profiles=(trust,),
    ).verify(
        core.ProductionIsolationVerificationRequestV1(
            request_id="verify.fixture",
            expected_binding=staged.production_isolation_attestation.claims.binding,
            attestation=staged.production_isolation_attestation,
            verified_at=NOW,
        )
    )
    assert verification.status is core.ProductionIsolationVerificationStatus.VERIFIED

    descriptor_bytes = staged.staged_locator.read_bytes()
    assert b"POTCAR-SECRET-FIXTURE" not in descriptor_bytes
    assert staged.staged_locator.is_relative_to(context.source_locator.parents[1])


def test_production_staging_rejects_source_hash_drift_before_side_effect(
    tmp_path: Path,
) -> None:
    session, context, store, executor, uploader, _ = _session(tmp_path)
    (context.source_locator / "POTCAR").write_bytes(b"tampered\n")

    with pytest.raises(ValueError, match="source manifest hash mismatch"):
        session.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )

    assert store.retain_calls == []
    assert executor.calls == []
    assert uploader.calls == []


def test_production_staging_recovers_retained_objects_from_signed_attempt(
    tmp_path: Path,
) -> None:
    session, context, store, executor, uploader, identity = _session(tmp_path)
    store.fail_once_label = "POTCAR"

    with pytest.raises(ValueError, match="retained write interrupted"):
        session.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )

    descriptor_root = context.source_locator.parents[1] / ".chem-compute" / "submission-staging"
    attempt_paths = tuple(descriptor_root.glob("*.attempt.json"))
    assert len(attempt_paths) == 1
    assert b"POTCAR-SECRET-FIXTURE" not in attempt_paths[0].read_bytes()

    reconstructed = ops.ProductionSubmissionStagingSession(
        project_root=context.source_locator.parents[1],
        descriptor_root=descriptor_root,
        context=context,
        retained_store=store,
        transport_profile=executor.transport_profile,
        executor=executor,
        uploader=uploader,
        signing_identity=identity,
        retention_days=365,
        attestation_validity_seconds=300,
        clock=lambda: NOW + timedelta(minutes=1),
    )
    staged = reconstructed.stage(
        source_locator=context.source_locator,
        source_ref=context.source_ref,
    )

    assert staged.manifest == context.expected_staged_manifest
    assert store.retain_calls.count("00/POSCAR") == 1
    assert store.read_calls.count("00/POSCAR") >= 2


def test_production_staging_recovers_remote_uploads_from_signed_attempt(
    tmp_path: Path,
) -> None:
    session, context, store, executor, uploader, identity = _session(tmp_path)
    uploader.fail_once_label = "POTCAR"

    with pytest.raises(ValueError, match="SCP upload POTCAR failed"):
        session.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )

    reconstructed = ops.ProductionSubmissionStagingSession(
        project_root=context.source_locator.parents[1],
        descriptor_root=context.source_locator.parents[1] / ".chem-compute" / "submission-staging",
        context=context,
        retained_store=store,
        transport_profile=executor.transport_profile,
        executor=executor,
        uploader=uploader,
        signing_identity=identity,
        retention_days=365,
        attestation_validity_seconds=300,
        clock=lambda: NOW + timedelta(minutes=1),
    )
    staged = reconstructed.stage(
        source_locator=context.source_locator,
        source_ref=context.source_ref,
    )

    assert staged.manifest == context.expected_staged_manifest
    uploaded_labels = [label for _, label in uploader.calls]
    assert uploaded_labels.count("00/POSCAR") == 1
    assert uploaded_labels.count("POTCAR") == 2


def test_production_staging_recovery_rejects_attempt_tampering(
    tmp_path: Path,
) -> None:
    session, context, store, executor, uploader, identity = _session(tmp_path)
    store.fail_once_label = "POTCAR"
    with pytest.raises(ValueError, match="retained write interrupted"):
        session.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )
    calls_before_retry = tuple(store.retain_calls)
    descriptor_root = context.source_locator.parents[1] / ".chem-compute" / "submission-staging"
    attempt_path = next(descriptor_root.glob("*.attempt.json"))
    attempt_path.write_bytes(
        attempt_path.read_bytes().replace(
            b'"remote_workdir_created":false',
            b'"remote_workdir_created":true',
        )
    )
    reconstructed = ops.ProductionSubmissionStagingSession(
        project_root=context.source_locator.parents[1],
        descriptor_root=descriptor_root,
        context=context,
        retained_store=store,
        transport_profile=executor.transport_profile,
        executor=executor,
        uploader=uploader,
        signing_identity=identity,
        retention_days=365,
        attestation_validity_seconds=300,
        clock=lambda: NOW + timedelta(minutes=1),
    )

    with pytest.raises(ValueError, match="attempt payload hash mismatch"):
        reconstructed.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )

    assert tuple(store.retain_calls) == calls_before_retry
    assert uploader.calls == []


def test_production_staging_recovery_rejects_remote_hash_drift(
    tmp_path: Path,
) -> None:
    session, context, store, executor, uploader, identity = _session(tmp_path)
    uploader.fail_once_label = "POTCAR"
    with pytest.raises(ValueError, match="SCP upload POTCAR failed"):
        session.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )
    executor.remote_content["00/POSCAR"] = b"remote drift\n"
    calls_before_retry = tuple(uploader.calls)
    reconstructed = ops.ProductionSubmissionStagingSession(
        project_root=context.source_locator.parents[1],
        descriptor_root=context.source_locator.parents[1] / ".chem-compute" / "submission-staging",
        context=context,
        retained_store=store,
        transport_profile=executor.transport_profile,
        executor=executor,
        uploader=uploader,
        signing_identity=identity,
        retention_days=365,
        attestation_validity_seconds=300,
        clock=lambda: NOW + timedelta(minutes=1),
    )

    with pytest.raises(ValueError, match="recovery manifest hash mismatch"):
        reconstructed.stage(
            source_locator=context.source_locator,
            source_ref=context.source_ref,
        )

    assert tuple(uploader.calls) == calls_before_retry


def test_remote_job_start_verifier_rehashes_exact_signed_manifest(
    tmp_path: Path,
) -> None:
    session, context, _, executor, _, _ = _session(tmp_path)
    staged = session.stage(
        source_locator=context.source_locator,
        source_ref=context.source_ref,
    )
    binding = staged.remote_execution_binding
    handle = core.RunHandle(
        run_id="run.fixture",
        task_id="task.neb.fixture",
        runner_profile_id=context.runner_profile_ref,
        external_id="4242",
        remote_execution_binding=binding,
    )
    verifier = ops.RemoteJobStartManifestVerifier(
        verifier_ref=context.job_start_verifier_ref,
        transport_profile=executor.transport_profile,
        executor=executor,
        authorization=context.authorization,
        manifest_resolver=session,
        clock=lambda: NOW,
    )

    verified = verifier.verify(
        core.JobStartManifestVerificationRequestV1(
            request_id="job-start.fixture",
            run_handle=handle,
            expected_binding=binding,
            requested_at=NOW,
        )
    )

    assert verified.status is core.JobStartManifestVerificationStatus.VERIFIED
    assert verified.observed_manifest_sha256 == staged.manifest.content_sha256
    labels = tuple(item.label for item in staged.manifest.files)
    assert executor.calls[-2:] == [
        (
            context.remote_workdir,
            ("squeue", "-h", "-j", "4242", "-o", "%i"),
        ),
        (context.remote_workdir, ("sha256sum", *labels)),
    ]


def test_remote_job_start_verifier_rejects_remote_manifest_drift(
    tmp_path: Path,
) -> None:
    session, context, _, executor, _, _ = _session(tmp_path)
    staged = session.stage(
        source_locator=context.source_locator,
        source_ref=context.source_ref,
    )
    executor.remote_content["POTCAR"] = b"remote drift\n"
    binding = staged.remote_execution_binding
    handle = core.RunHandle(
        run_id="run.fixture",
        task_id="task.neb.fixture",
        runner_profile_id=context.runner_profile_ref,
        external_id="4242",
        remote_execution_binding=binding,
    )
    verifier = ops.RemoteJobStartManifestVerifier(
        verifier_ref=context.job_start_verifier_ref,
        transport_profile=executor.transport_profile,
        executor=executor,
        authorization=context.authorization,
        manifest_resolver=session,
        clock=lambda: NOW,
    )

    rejected = verifier.verify(
        core.JobStartManifestVerificationRequestV1(
            request_id="job-start.drift.fixture",
            run_handle=handle,
            expected_binding=binding,
            requested_at=NOW,
        )
    )

    assert rejected.status is core.JobStartManifestVerificationStatus.REJECTED
    assert rejected.blockers == (core.JobStartManifestVerificationBlockerCode.MANIFEST_DRIFT,)


def test_production_isolation_identity_is_dedicated_protected_and_reloadable(
    tmp_path: Path,
) -> None:
    path = tmp_path / "identity" / "vasp-submission-ed25519.json"
    authority_ref = _requirement().authority_ref
    identity = ops.Ed25519ProductionIsolationSigningIdentity.create(
        path,
        authority_ref=authority_ref,
        protector=_Protector(),
        clock=lambda: NOW,
    )
    payload = b"production isolation payload"
    signature = identity.sign(payload)

    loaded = ops.Ed25519ProductionIsolationSigningIdentity.load(
        path,
        expected_authority_ref=authority_ref,
        protector=_Protector(),
    )

    assert loaded.key_id == identity.key_id
    assert loaded.authority_ref == authority_ref
    assert loaded.verify(payload, signature) is True
    assert b"production isolation payload" not in path.read_bytes()
    assert b"protected_private_key_b64" in path.read_bytes()
