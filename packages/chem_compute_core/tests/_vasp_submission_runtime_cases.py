from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from tools.mcp import vasp_submission_factory as factory

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    MonotonicCheckpointAppendReceipt,
    MonotonicCheckpointAppendStatus,
    MonotonicCheckpointRecord,
    ObjectStoreNamespacePolicy,
    SideEffectLevel,
    build_postgresql_metadata_store_profile,
    build_s3_object_store_profile,
)
from chem_compute_ops import (
    Ed25519ProductionIsolationSigningIdentity,
    Ed25519ProductionIsolationTrustProfile,
    SshSlurmTransportProfile,
)
from chem_compute_vasp import VaspSubmissionLocatorRequest

_NOW = datetime(2026, 7, 28, 12, 0, tzinfo=UTC)


class _Protector:
    prefix = b"vasp-submission-factory-test:"

    def protect(self, plaintext: bytes) -> bytes:
        return self.prefix + bytes(value ^ 0x4D for value in plaintext)

    def unprotect(self, protected: bytes) -> bytes:
        if not protected.startswith(self.prefix):
            raise ValueError("invalid protected test identity")
        return bytes(value ^ 0x4D for value in protected.removeprefix(self.prefix))


class _InMemoryCheckpointStore:
    def __init__(self) -> None:
        self.records = []
        self.fail_next_append = False

    def read_latest(self, authority_id: str):
        matches = [record for record in self.records if record.authority_id == authority_id]
        return max(matches, key=lambda record: record.sequence, default=None)

    def read_latest_for_partition(self, authority_id: str, partition_key: str):
        matches = [
            record
            for record in self.records
            if record.authority_id == authority_id and record.partition_key == partition_key
        ]
        return max(matches, key=lambda record: record.partition_sequence, default=None)

    def append(self, request):
        if self.fail_next_append:
            self.fail_next_append = False
            raise factory.MonotonicCheckpointAuthorityError("fake authority interruption")
        latest = self.read_latest(request.authority_id)
        partition = self.read_latest_for_partition(request.authority_id, request.partition_key)
        expected_global = (
            0 if latest is None else latest.sequence,
            None if latest is None else latest.record_sha256,
        )
        expected_partition = (
            0 if partition is None else partition.partition_sequence,
            None if partition is None else partition.partition_record_sha256,
        )
        if expected_global != (request.expected_sequence, request.expected_record_sha256):
            return MonotonicCheckpointAppendReceipt(
                status=MonotonicCheckpointAppendStatus.CONFLICT,
                latest=latest,
                blockers=("authority_sequence_conflict",),
            )
        if expected_partition != (
            request.expected_partition_sequence,
            request.expected_partition_record_sha256,
        ):
            return MonotonicCheckpointAppendReceipt(
                status=MonotonicCheckpointAppendStatus.CONFLICT,
                latest=partition,
                blockers=("partition_sequence_conflict",),
            )
        record = MonotonicCheckpointRecord.issue(
            authority_id=request.authority_id,
            sequence=request.expected_sequence + 1,
            previous_record_sha256=request.expected_record_sha256,
            partition_key=request.partition_key,
            partition_sequence=request.expected_partition_sequence + 1,
            partition_record_sha256=request.next_partition_record_sha256,
            previous_partition_record_sha256=request.expected_partition_record_sha256,
        )
        self.records.append(record)
        return MonotonicCheckpointAppendReceipt(
            status=MonotonicCheckpointAppendStatus.APPENDED,
            latest=record,
        )


def _build_native_runner_service(monkeypatch, settings, project_root, executor):
    """Keep the factory, service, runner and SQLite real; replace external bootstrap ports."""
    source = project_root / "materialized-input"
    source.mkdir(parents=True, exist_ok=True)
    request = VaspSubmissionLocatorRequest(
        request_id="request.native-runner-restart",
        submission_locator=str(source),
        submission_ref=DomainRef(ref_id="submission.native-runner-restart", ref_type="submission"),
    )
    from packages.chem_compute_ops.tests.test_ssh_slurm_runner import _authorization

    profile = settings.transport_profile
    resolved = SimpleNamespace(
        campaign_id="campaign.native-runner-restart",
        task_key="task.native-runner-restart",
        source_locator=source,
        source_ref=request.submission_ref,
        expected_local_manifest=SimpleNamespace(content_sha256="b" * 64),
        remote_namespace="native-runner-restart",
        authorization=_authorization(runner_profile=profile.profile_id),
        runner_profile_ref=profile.profile_id,
        ticket_runner_profile_ref=profile.profile_id,
        production_isolation_requirement=object(),
    )
    authority = SimpleNamespace(
        project_root=project_root,
        store=object(),
        resolver=object(),
        resolved_ref=DomainRef(ref_id="resolved.native-runner-restart", ref_type="resolved"),
        resolved=resolved,
    )
    monkeypatch.setattr(factory, "_load_structure_review_runtime", lambda: (object(), object()))
    monkeypatch.setattr(
        factory, "load_signed_runtime_config", lambda *a, **kw: SimpleNamespace(settings=settings)
    )
    monkeypatch.setattr(factory, "_validate_installed_runtime", lambda *a, **kw: None)
    monkeypatch.setattr(
        factory, "_resolve_project_submission_authority", lambda *a, **kw: authority
    )
    monkeypatch.setattr(factory, "_load_production_identity", lambda *a, **kw: object())
    monkeypatch.setattr(factory, "_load_object_store_secret_resolver", lambda *a, **kw: object())
    monkeypatch.setattr(
        factory, "_staged_manifest", lambda *a, **kw: SimpleNamespace(content_sha256="c" * 64)
    )
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_bytes(b"catalog fixture\n")
    monkeypatch.setattr(factory, "load_signed_runtime_profile_catalog", lambda *a, **kw: object())
    monkeypatch.setattr(factory, "_verify_runtime_profile_catalog_authority", lambda *a: None)
    monkeypatch.setattr(factory, "select_vasp_submission_runtime_profile", lambda *a, **kw: None)
    monkeypatch.setattr(factory, "_validate_submission_bindings", lambda *a, **kw: None)
    monkeypatch.setattr(factory, "OpenSshRemoteCommandExecutor", lambda *a, **kw: executor)
    monkeypatch.setattr(
        factory, "ProductionSubmissionStagingContextV1", lambda **kw: SimpleNamespace(**kw)
    )
    for name in (
        "OpenSshScpUploader",
        "S3ArtifactStoreAdapter",
        "S3RetainedSubmissionObjectStore",
        "ProductionSubmissionStagingSession",
        "Ed25519ProductionIsolationVerifier",
    ):
        monkeypatch.setattr(factory, name, lambda *a, **kw: SimpleNamespace())
    monkeypatch.setattr(
        factory,
        "RemoteJobStartManifestVerifier",
        lambda *a, **kw: SimpleNamespace(
            verifier_ref=settings.job_start_verifier_ref,
            verify=lambda *a, **kw: pytest.fail("job start invoked"),
        ),
    )
    return factory.build_vasp_submission_service(request)


def _native_runner_settings(tmp_path):
    from packages.chem_compute_ops.tests.test_ssh_slurm_runner import _transport_profile

    settings = _settings(tmp_path)
    values = {
        name: getattr(settings, name)
        for name in type(settings).model_fields
        if name not in {"schema_version", "config_id", "runtime_fingerprint_sha256"}
    }
    values["transport_profile"] = _transport_profile(
        ssh_executable=settings.transport_profile.ssh_executable
    )
    return factory.VaspSubmissionRuntimeSettings.issue(**values)


def _runtime_profile_fixture(
    tmp_path: Path,
) -> tuple[
    Ed25519SigningIdentity,
    Path,
    Path,
    factory.VaspSubmissionRuntimeProfile,
]:
    signing_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    project_root = (tmp_path / "calculation-project").resolve()
    source = project_root / "request"
    source.mkdir(parents=True)
    profile = factory.VaspSubmissionRuntimeProfile.issue(
        project_root=project_root,
        request_id="request.task-0206.fixture",
        request_locator=source,
        submission_ref=DomainRef(
            ref_id="submission.fixture",
            ref_type="vasp_submission_request",
        ),
        resolved_submission_ref=DomainRef(
            ref_id="resolved.fixture",
            ref_type="vasp_resolved_submission",
        ),
        campaign_id="campaign.fixture",
        task_key="task.fixture",
        source_manifest_sha256="1" * 64,
        staged_manifest_sha256="2" * 64,
        remote_namespace="campaign/task",
        object_namespace="vasp-" + "1" * 64,
        authorization_ref=DomainRef(
            ref_id="authorization.fixture",
            ref_type="compute_authorization",
        ),
        authorization_sha256="3" * 64,
        authorization_expires_at=_NOW + timedelta(days=1),
        runner_profile_ref="runner.fixture",
        ticket_runner_profile_ref="runner.fixture",
        production_isolation_authority_ref=DomainRef(
            ref_id="isolation-authority.fixture",
            ref_type="staging_isolation_authority",
        ),
        production_isolation_verifier_ref=DomainRef(
            ref_id="isolation-verifier.fixture",
            ref_type="production_isolation_verifier",
        ),
        production_isolation_enforcement_profile_ref=DomainRef(
            ref_id="enforcement.fixture",
            ref_type="production_isolation_enforcement_profile",
        ),
        runtime_config_id="vasp-submission-runtime.fixture",
        runtime_fingerprint_sha256="4" * 64,
        source_commit="a" * 40,
        install_manifest_sha256="5" * 64,
        issued_at=_NOW,
        valid_until=_NOW + timedelta(hours=4),
    )
    return signing_identity, project_root, source, profile


def _selector_bindings(
    profile: factory.VaspSubmissionRuntimeProfile,
    *,
    project_root: Path,
    now: datetime,
) -> dict[str, object]:
    return {
        "project_root": project_root,
        "resolved_submission_ref": profile.resolved_submission_ref,
        "source_manifest_sha256": profile.source_manifest_sha256,
        "staged_manifest_sha256": profile.staged_manifest_sha256,
        "remote_namespace": profile.remote_namespace,
        "object_namespace": profile.object_namespace,
        "authorization_ref": profile.authorization_ref,
        "authorization_sha256": profile.authorization_sha256,
        "runner_profile_ref": profile.runner_profile_ref,
        "ticket_runner_profile_ref": profile.ticket_runner_profile_ref,
        "campaign_id": profile.campaign_id,
        "task_key": profile.task_key,
        "authorization_expires_at": profile.authorization_expires_at,
        "production_isolation_authority_ref": profile.production_isolation_authority_ref,
        "production_isolation_verifier_ref": profile.production_isolation_verifier_ref,
        "production_isolation_enforcement_profile_ref": (
            profile.production_isolation_enforcement_profile_ref
        ),
        "runtime_config_id": profile.runtime_config_id,
        "runtime_fingerprint_sha256": profile.runtime_fingerprint_sha256,
        "source_commit": profile.source_commit,
        "install_manifest_sha256": profile.install_manifest_sha256,
        "now": now,
    }


def _settings(
    tmp_path: Path,
    *,
    namespace_id: str | None = None,
) -> factory.VaspSubmissionRuntimeSettings:
    installation_root = (tmp_path / "installation").resolve()
    installation_root.mkdir()
    manifest_path = installation_root / "install-manifest.json"
    manifest_path.write_text('{"fixture":true}\n', encoding="utf-8")
    structure_config_path = installation_root / "config" / "structure-review-runtime.json"
    structure_config_path.parent.mkdir()
    structure_config_path.write_text('{"signed":"fixture"}\n', encoding="utf-8")
    ssh_executable = installation_root / "bin" / "ssh.exe"
    scp_executable = installation_root / "bin" / "scp.exe"
    ssh_executable.parent.mkdir()
    ssh_executable.write_bytes(b"fixture ssh executable")
    scp_executable.write_bytes(b"fixture scp executable")
    production_identity_path = installation_root / "identity" / "vasp-isolation.json"
    production_identity = Ed25519ProductionIsolationSigningIdentity.create(
        production_identity_path,
        authority_ref=DomainRef(
            ref_id="staging-isolation.task-0206.fixture",
            ref_type="staging_isolation_authority",
        ),
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    object_profile_id = "vasp-staging-object-store.fixture"
    object_authorization_id = "authorization.task-0206.object-store.fixture"
    namespace_id = namespace_id or "vasp-" + "a" * 64
    object_profile = build_s3_object_store_profile(
        profile_id=object_profile_id,
        base_uri="s3://chem-compute-task-0206/vasp-staging",
        endpoint_url="http://127.0.0.1:59026",
        region_name="us-east-1",
        authorization_ref=object_authorization_id,
        target_environment="object-store:task-0206-fixture",
        access_key_secret_ref=SecretRef(
            secret_id="secret.task-0206.s3.access",
            env_var="CHEM_COMPUTE_TASK_0206_S3_ACCESS_KEY",
            scope=SecretScope.PRODUCTION,
        ),
        secret_key_secret_ref=SecretRef(
            secret_id="secret.task-0206.s3.secret",
            env_var="CHEM_COMPUTE_TASK_0206_S3_SECRET_KEY",
            scope=SecretScope.PRODUCTION,
        ),
        verify_tls=False,
        max_storage_mb=32,
    )
    object_store_service_policy_sha256 = "c" * 64
    object_store_credentials_path = (
        installation_root / "identity" / "vasp-object-store-credentials.json"
    )
    credential_record = factory.issue_protected_s3_service_credentials(
        profile=object_profile,
        access_key="protected-access-value",
        secret_key="protected-secret-value",
        policy_sha256=object_store_service_policy_sha256,
        protector=_Protector(),
        created_at=_NOW,
    )
    factory.write_protected_s3_service_credentials(
        object_store_credentials_path,
        credential_record,
    )
    object_ticket = AuthorizationTicketModel(
        authorization_ticket_id=object_authorization_id,
        approval_decision_ref="approval.task-0206.object-store.fixture",
        side_effect_level=SideEffectLevel.P4,
        allowed_actions=["object_store.write", "object_store.read"],
        runner_profile_refs=[object_profile_id],
        allowed_commands=[
            f"object.write:{object_profile_id}:{namespace_id}:*",
            f"object.read:{object_profile_id}:{namespace_id}:*",
        ],
        resource_limits={"storage_bytes": 32 * 1024 * 1024},
        target_environment=object_profile.target_environment,
        stop_conditions=["stop on retention, version, signature, or readback mismatch"],
        expires_at=_NOW + timedelta(days=2),
    )
    catalog_authority_profile_id = "vasp-catalog-authority.task-0206.fixture"
    catalog_authority_id = "authorization.task-0206.catalog-authority.fixture"
    catalog_authority_profile = build_postgresql_metadata_store_profile(
        profile_id=catalog_authority_profile_id,
        database_uri="postgresql://catalog-authority.example.test:5432/chem_compute",
        authorization_ref=catalog_authority_id,
        target_environment="postgresql:task-0206-fixture",
        schema_name="task_0206_fixture",
        username_secret_ref=SecretRef(
            secret_id="secret.task-0206.catalog-authority.user",
            env_var="CHEM_COMPUTE_TASK_0206_CATALOG_DB_USER",
            scope=SecretScope.PRODUCTION,
        ),
        password_secret_ref=SecretRef(
            secret_id="secret.task-0206.catalog-authority.password",
            env_var="CHEM_COMPUTE_TASK_0206_CATALOG_DB_PASSWORD",
            scope=SecretScope.PRODUCTION,
        ),
        shared_infrastructure_allowed=True,
        ssl_mode="verify-full",
        max_storage_mb=16,
    )
    catalog_authority_ticket = AuthorizationTicketModel(
        authorization_ticket_id=catalog_authority_id,
        approval_decision_ref="approval.task-0206.catalog-authority.fixture",
        side_effect_level=SideEffectLevel.P4,
        allowed_actions=[
            "storage.monotonic_checkpoint.read",
            "storage.monotonic_checkpoint.append",
        ],
        runner_profile_refs=[catalog_authority_profile_id],
        allowed_commands=[
            f"monotonic.read:{catalog_authority_profile_id}",
            f"monotonic.append:{catalog_authority_profile_id}",
        ],
        resource_limits={"max_storage_mb": 16},
        target_environment=catalog_authority_profile.target_environment,
        stop_conditions=["stop on catalog checkpoint conflict or authority failure"],
        expires_at=_NOW + timedelta(days=2),
    )
    transport_profile = SshSlurmTransportProfile(
        profile_id="runner.vasp.task-0206.fixture",
        ssh_target="fixture-cluster",
        remote_root="/srv/chem-compute/task-0206",
        ssh_executable=str(ssh_executable),
        allowed_commands=(
            "mkdir",
            "scp",
            "sbatch",
            "squeue",
            "sacct",
            "tail",
            "sha256sum",
            "scancel",
        ),
        connect_timeout_seconds=10,
        command_timeout_seconds=120,
        source_profile_ref="profile.fixture-cluster.v1",
    )
    trust_profile = Ed25519ProductionIsolationTrustProfile(
        profile_ref=DomainRef(
            ref_id="trust-profile.task-0206.fixture",
            ref_type="production_isolation_trust_profile",
        ),
        authority_ref=production_identity.authority_ref,
        enforcement_profile_ref=DomainRef(
            ref_id="s3-object-lock.task-0206.fixture",
            ref_type="production_isolation_enforcement_profile",
        ),
        key_id=production_identity.key_id,
        public_key_b64=production_identity.public_key_b64,
        public_key_sha256=production_identity.public_key_sha256,
        max_validity_seconds=300,
    )
    return factory.VaspSubmissionRuntimeSettings.issue(
        source_commit="a" * 40,
        source_dirty_tree_sha256="b" * 64,
        installation_root=installation_root,
        install_manifest_path=manifest_path,
        install_manifest_sha256=sha256(manifest_path.read_bytes()).hexdigest(),
        main_python_executable=Path(sys.executable),
        structure_review_runtime_config_path=structure_config_path,
        structure_review_runtime_config_sha256=sha256(
            structure_config_path.read_bytes()
        ).hexdigest(),
        production_identity_path=production_identity_path,
        production_identity_record_sha256=production_identity.identity_record_sha256,
        production_isolation_authority_ref=production_identity.authority_ref,
        production_isolation_verifier_ref=DomainRef(
            ref_id="production-isolation-verifier.task-0206.fixture",
            ref_type="production_isolation_verifier",
        ),
        production_isolation_trust_profile=trust_profile,
        job_start_verifier_ref=DomainRef(
            ref_id="job-start-verifier.task-0206.fixture",
            ref_type="job_start_manifest_verifier",
        ),
        transport_profile=transport_profile,
        scp_executable=scp_executable,
        object_store_profile=object_profile,
        object_store_credentials_path=object_store_credentials_path,
        object_store_credentials_file_sha256=sha256(
            object_store_credentials_path.read_bytes()
        ).hexdigest(),
        object_store_service_policy_sha256=object_store_service_policy_sha256,
        object_store_namespace_policy=ObjectStoreNamespacePolicy(
            namespace_id=namespace_id,
            allowed_prefixes=("inputs/",),
            max_object_bytes=20_000_000,
        ),
        object_store_authorization_ticket=object_ticket,
        catalog_authority_profile=catalog_authority_profile,
        catalog_authority_ticket=catalog_authority_ticket,
        retention_days=365,
        attestation_validity_seconds=300,
        operator="Codex test",
        purpose="TASK-0206 signed production submission factory preflight",
        issued_at=_NOW - timedelta(minutes=1),
        valid_until=_NOW + timedelta(days=1),
    )
