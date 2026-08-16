from __future__ import annotations

import json
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import SecretRef, SecretScope
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from pydantic import ValidationError
from tools.mcp import vasp_submission_factory as factory

from chem_compute_core import (
    AuthorizationTicketModel,
    DomainRef,
    ObjectStoreNamespacePolicy,
    SideEffectLevel,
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


def test_signed_vasp_submission_runtime_config_round_trip_and_tamper(
    tmp_path: Path,
) -> None:
    signing_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    settings = _settings(tmp_path)
    document = factory.issue_signed_runtime_config(settings, signing_identity)
    config_path = tmp_path / "vasp-submission-runtime.json"

    factory.write_signed_runtime_config(config_path, document)

    assert factory.load_signed_runtime_config(config_path, signing_identity) == document
    payload = json.loads(config_path.read_text(encoding="utf-8"))
    payload["settings"]["purpose"] = "tampered purpose"
    config_path.write_text(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_config_invalid",
    ):
        factory.load_signed_runtime_config(config_path, signing_identity)


def test_signed_vasp_submission_runtime_config_rejects_signature_drift(
    tmp_path: Path,
) -> None:
    signing_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    document = factory.issue_signed_runtime_config(_settings(tmp_path), signing_identity)
    config_path = tmp_path / "vasp-submission-runtime.json"
    factory.write_signed_runtime_config(config_path, document)

    payload = json.loads(config_path.read_text(encoding="utf-8"))
    signature = payload["signature_b64"]
    payload["signature_b64"] = ("A" if signature[0] != "A" else "B") + signature[1:]
    config_path.write_text(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )

    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_signature_invalid",
    ):
        factory.load_signed_runtime_config(config_path, signing_identity)


def test_protected_s3_service_credentials_round_trip_without_plaintext(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    profile = settings.object_store_profile
    credential_path = settings.object_store_credentials_path

    raw = credential_path.read_bytes()
    assert b"protected-access-value" not in raw
    assert b"protected-secret-value" not in raw
    record = factory.ProtectedS3ServiceCredentialRecord.model_validate_json(raw)
    assert record.allowed_actions == (
        "s3:GetBucketLocation",
        "s3:GetBucketObjectLockConfiguration",
        "s3:GetObject",
        "s3:GetObjectRetention",
        "s3:GetObjectVersion",
        "s3:ListBucket",
        "s3:PutObject",
        "s3:PutObjectRetention",
    )
    assert "s3:DeleteObject" not in record.allowed_actions
    assert "s3:BypassGovernanceRetention" not in record.allowed_actions

    resolver = factory.load_protected_s3_service_credentials(
        credential_path,
        profile=profile,
        expected_file_sha256=settings.object_store_credentials_file_sha256,
        expected_policy_sha256=settings.object_store_service_policy_sha256,
        protector=_Protector(),
    )

    assert resolver(profile.access_key_secret_ref) == "protected-access-value"
    assert resolver(profile.secret_key_secret_ref) == "protected-secret-value"

    payload = json.loads(raw)
    payload["policy_sha256"] = "f" * 64
    credential_path.write_text(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_object_store_credentials_invalid",
    ):
        factory.load_protected_s3_service_credentials(
            credential_path,
            profile=profile,
            expected_file_sha256=settings.object_store_credentials_file_sha256,
            expected_policy_sha256=settings.object_store_service_policy_sha256,
            protector=_Protector(),
        )


def test_vasp_submission_runtime_config_contains_no_calculation_project_root(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    payload = settings.model_dump(mode="json")

    assert {
        "project_root",
        "submission_locator",
        "state_database_path",
        "descriptor_root",
        "evidence_root",
    }.isdisjoint(payload)
    with pytest.raises(ValidationError):
        factory.VaspSubmissionRuntimeSettings.model_validate(
            {**payload, "project_root": str(tmp_path / "calculation-project")}
        )


def test_vasp_submission_runtime_config_rejects_non_digest_object_namespace(
    tmp_path: Path,
) -> None:
    with pytest.raises(ValidationError, match="authority binding mismatch"):
        _settings(tmp_path, namespace_id="vasp-not-a-sha256")


def test_request_object_namespace_is_derived_from_each_immutable_manifest(
    tmp_path: Path,
) -> None:
    settings = _settings(tmp_path)
    manifests = tuple(f"{index:064x}" for index in range(1, 29))
    policies = tuple(
        factory._request_object_store_namespace_policy(
            settings,
            SimpleNamespace(
                expected_local_manifest=SimpleNamespace(content_sha256=manifest_sha256)
            ),
        )
        for manifest_sha256 in manifests
    )

    assert {policy.namespace_id for policy in policies} == {
        f"vasp-{manifest_sha256}" for manifest_sha256 in manifests
    }
    assert len({policy.namespace_id for policy in policies}) == 28
    assert all(
        policy.allowed_prefixes == settings.object_store_namespace_policy.allowed_prefixes
        and policy.max_object_bytes == settings.object_store_namespace_policy.max_object_bytes
        for policy in policies
    )


def test_build_vasp_submission_service_composes_project_local_runtime(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path)
    project_root = tmp_path / "calculation-project"
    source = project_root / "materialized-neb"
    source.mkdir(parents=True)
    request = VaspSubmissionLocatorRequest(
        request_id="request.task-0206.fixture",
        submission_locator=str(source),
        submission_ref=DomainRef(
            ref_id="submission.task-0206.fixture",
            ref_type="vasp_submission_request",
        ),
    )
    resolver = object()
    store = object()
    resolved_ref = DomainRef(
        ref_id="resolved.task-0206.fixture",
        ref_type="vasp_resolved_submission",
    )
    expected_local_manifest = SimpleNamespace(content_sha256="b" * 64)
    staged_manifest = object()
    authorization = object()
    resolved = SimpleNamespace(
        campaign_id="campaign.task-0206.fixture",
        task_key="task.neb.fixture",
        source_locator=source,
        source_ref=request.submission_ref,
        expected_local_manifest=expected_local_manifest,
        remote_namespace="campaign-fixture/task-neb-fixture",
        authorization=authorization,
        runner_profile_ref=settings.transport_profile.profile_id,
        production_isolation_requirement=object(),
    )
    authority = SimpleNamespace(
        project_root=project_root,
        store=store,
        resolver=resolver,
        resolved_ref=resolved_ref,
        resolved=resolved,
    )
    review_settings = object()
    review_identity = object()
    production_identity = object()
    secret_resolver = object()
    captured: dict[str, tuple[tuple[object, ...], dict[str, object], object]] = {}

    def record_constructor(name: str):
        def construct(*args: object, **kwargs: object) -> object:
            value = SimpleNamespace(component=name)
            captured[name] = (args, kwargs, value)
            return value

        return construct

    monkeypatch.setattr(
        factory,
        "_load_structure_review_runtime",
        lambda: (review_settings, review_identity),
    )
    monkeypatch.setattr(
        factory,
        "load_signed_runtime_config",
        lambda path, identity: SimpleNamespace(settings=settings),
    )
    monkeypatch.setattr(factory, "_validate_installed_runtime", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        factory,
        "_resolve_project_submission_authority",
        lambda *args, **kwargs: authority,
    )
    monkeypatch.setattr(
        factory,
        "_load_production_identity",
        lambda runtime_settings: production_identity,
    )
    monkeypatch.setattr(
        factory,
        "_load_object_store_secret_resolver",
        lambda runtime_settings: secret_resolver,
    )
    monkeypatch.setattr(
        factory,
        "_staged_manifest",
        lambda local_manifest, namespace: staged_manifest,
    )
    monkeypatch.setattr(factory, "_validate_submission_bindings", lambda **kwargs: None)
    for name in (
        "OpenSshRemoteCommandExecutor",
        "OpenSshScpUploader",
        "S3ArtifactStoreAdapter",
        "S3RetainedSubmissionObjectStore",
        "ProductionSubmissionStagingSession",
        "SshSlurmRunner",
        "Ed25519ProductionIsolationVerifier",
        "RemoteJobStartManifestVerifier",
        "SqliteDurableStateStore",
    ):
        monkeypatch.setattr(factory, name, record_constructor(name))
    monkeypatch.setattr(
        factory,
        "ProductionSubmissionStagingContextV1",
        lambda **kwargs: SimpleNamespace(**kwargs),
    )
    service = object()

    def build_service(**kwargs: object) -> object:
        captured["build_service"] = ((), kwargs, service)
        return service

    monkeypatch.setattr(factory, "build_production_vasp_submission_service", build_service)

    assert factory.build_vasp_submission_service(request) is service

    state_root = project_root / ".chem-compute" / "vasp-submission"
    staging_kwargs = captured["ProductionSubmissionStagingSession"][1]
    assert staging_kwargs["project_root"] == project_root
    assert staging_kwargs["descriptor_root"] == state_root / "staging"
    context = staging_kwargs["context"]
    assert context.remote_workdir == (
        "/srv/chem-compute/task-0206/campaign-fixture/task-neb-fixture"
    )
    state_kwargs = captured["SqliteDurableStateStore"][1]
    assert state_kwargs["database_path"] == state_root / "state.sqlite3"
    service_kwargs = captured["build_service"][1]
    assert service_kwargs["resolver"] is resolver
    assert service_kwargs["staging"] is captured["ProductionSubmissionStagingSession"][2]
    assert service_kwargs["state_store"] is captured["SqliteDurableStateStore"][2]
    assert service_kwargs["job_start_verifier"] is captured["RemoteJobStartManifestVerifier"][2]
    assert service_kwargs["evidence_writer"].store is store
    assert captured["S3ArtifactStoreAdapter"][1]["secret_resolver"] is secret_resolver
    retained_store_kwargs = captured["S3RetainedSubmissionObjectStore"][1]
    assert retained_store_kwargs["namespace_policy"].namespace_id == "vasp-" + "b" * 64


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
        retention_days=365,
        attestation_validity_seconds=300,
        operator="Codex test",
        purpose="TASK-0206 signed production submission factory preflight",
        issued_at=_NOW - timedelta(minutes=1),
        valid_until=_NOW + timedelta(days=1),
    )
