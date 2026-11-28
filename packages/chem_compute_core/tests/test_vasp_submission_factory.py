from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import ComputeAuthorization, SecretRef, SecretScope
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity
from pydantic import ValidationError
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
    staged_manifest = SimpleNamespace(content_sha256="c" * 64)
    authorization = ComputeAuthorization(
        authorization_id="authorization.task-0206.fixture",
        operator="fixture",
        purpose="fixture",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[settings.transport_profile.profile_id],
        max_walltime_minutes=60,
        expires_at=_NOW + timedelta(days=1),
        max_cpus=4,
        target_environment="fixture",
    )
    resolved = SimpleNamespace(
        campaign_id="campaign.task-0206.fixture",
        task_key="task.neb.fixture",
        source_locator=source,
        source_ref=request.submission_ref,
        expected_local_manifest=expected_local_manifest,
        remote_namespace="campaign-fixture/task-neb-fixture",
        authorization=authorization,
        runner_profile_ref=settings.transport_profile.profile_id,
        ticket_runner_profile_ref=settings.transport_profile.profile_id,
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
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    catalog_path.write_bytes(b"catalog fixture\n")
    catalog_source = object()
    real_catalog_loader = factory.load_signed_runtime_profile_catalog
    monkeypatch.setattr(
        factory,
        "load_signed_runtime_profile_catalog",
        lambda path, identity: catalog_source,
    )
    monkeypatch.setattr(factory, "_verify_runtime_profile_catalog_authority", lambda *_args: None)
    monkeypatch.setattr(
        factory,
        "select_vasp_submission_runtime_profile",
        lambda index, **kwargs: object(),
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
    runner_kwargs = captured["SshSlurmRunner"][1]
    assert runner_kwargs["state_store"] is service_kwargs["state_store"]
    assert runner_kwargs["state_namespace"] == "vasp_submission"
    assert service_kwargs["job_start_verifier"] is captured["RemoteJobStartManifestVerifier"][2]
    assert service_kwargs["evidence_writer"].store is store
    assert captured["S3ArtifactStoreAdapter"][1]["secret_resolver"] is secret_resolver
    retained_store_kwargs = captured["S3RetainedSubmissionObjectStore"][1]
    assert retained_store_kwargs["namespace_policy"].namespace_id == "vasp-" + "b" * 64

    selected_sources: list[object] = []
    monkeypatch.setattr(
        factory,
        "load_signed_runtime_profile_catalog",
        lambda path, identity: catalog_source,
    )
    monkeypatch.setattr(
        factory,
        "select_vasp_submission_runtime_profile",
        lambda source, **kwargs: selected_sources.append(source),
    )
    captured.clear()
    assert factory.build_vasp_submission_service(request) is service
    assert selected_sources == [catalog_source]
    catalog_path.unlink()

    index_loader_calls: list[Path] = []
    monkeypatch.setattr(factory, "load_signed_runtime_profile_catalog", real_catalog_loader)
    monkeypatch.setattr(
        factory,
        "load_signed_runtime_profile_index",
        lambda path, identity: index_loader_calls.append(path),
    )
    captured.clear()
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_missing",
    ):
        factory.build_vasp_submission_service(request)
    assert index_loader_calls == []
    assert captured == {}

    # A present-but-invalid catalog must also block before constructing providers.
    catalog_path.mkdir(parents=True, exist_ok=True)
    captured.clear()
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_invalid",
    ):
        factory.build_vasp_submission_service(request)
    assert captured == {}
    catalog_path.rmdir()

    catalog_path.write_bytes(b"catalog fixture\n")
    captured.clear()

    def invalid_profile_selection(index: object, **kwargs: object) -> object:
        raise factory.VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_campaign_mismatch"
        )

    monkeypatch.setattr(
        factory,
        "load_signed_runtime_profile_catalog",
        lambda path, identity: catalog_source,
    )
    monkeypatch.setattr(
        factory,
        "select_vasp_submission_runtime_profile",
        invalid_profile_selection,
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_campaign_mismatch",
    ):
        factory.build_vasp_submission_service(request)
    assert captured == {}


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


def test_factory_native_runner_retains_submission_after_service_reconstruction(
    tmp_path, monkeypatch
):
    from chem_compute_core.contracts import RunnerPollRequest, RunnerQueueState
    from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
    from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
    from packages.chem_compute_ops.tests.test_ssh_slurm_runner import (
        RecordingRemoteExecutor,
        _authorization,
        _request,
    )

    settings = _native_runner_settings(tmp_path)
    project_root = tmp_path / "calculation-project"
    submitted_executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 123\n")], settings.transport_profile
    )
    first = _build_native_runner_service(monkeypatch, settings, project_root, submitted_executor)
    assert type(first._runner) is SshSlurmRunner
    assert type(first._state_store) is SqliteDurableStateStore
    authorization = _authorization()
    request = _request(project_root, authorization)
    submitted = first._runner.submit(request)
    assert submitted.run_handle is not None, submitted
    restarted_executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "RUNNING\n")], settings.transport_profile
    )
    restarted = _build_native_runner_service(
        monkeypatch, settings, project_root, restarted_executor
    )
    observed = restarted._runner.poll(
        RunnerPollRequest(run_handle=submitted.run_handle, authorization=authorization)
    )
    assert observed.state is RunnerQueueState.RUNNING
    assert restarted._runner._state_store is restarted._state_store
    assert len(submitted_executor.calls) == len(restarted_executor.calls) == 1
    assert restarted_executor.calls[0][2][0] == "squeue"


def test_factory_native_runner_collects_and_replays_in_fresh_source_processes(
    tmp_path, monkeypatch
):
    from chem_compute_core.contracts import (
        ArtifactRole,
        CollectionPackage,
        RunnerArtifactCollectionRequest,
    )
    from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
    from packages.chem_compute_ops.tests.test_ssh_slurm_runner import (
        RecordingRemoteExecutor,
        _authorization,
        _request,
    )

    settings = _native_runner_settings(tmp_path)
    project_root = tmp_path / "calculation-project"
    executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 123\n")], settings.transport_profile
    )
    service = _build_native_runner_service(monkeypatch, settings, project_root, executor)
    authorization = _authorization()
    request = _request(project_root, authorization)
    submitted = service._runner.submit(request)
    assert submitted.run_handle is not None, submitted
    names = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR", "INCAR", "KPOINTS", "POTCAR")
    roles = {
        name: ArtifactRole.RAW_OUTPUT if name in names[:3] else ArtifactRole.RENDERED_INPUT
        for name in names
    }
    collection_request = RunnerArtifactCollectionRequest(
        request_id="collection.native-factory-restart",
        run_handle=submitted.run_handle,
        authorization=authorization,
        collection_package=CollectionPackage(
            collection_package_id="collection-package.native-factory-restart",
            execution_attempt_ref=DomainRef(ref_id=submitted.run_handle.run_id, ref_type="run"),
            source_locations=[
                f"ssh://{settings.transport_profile.ssh_target}"
                f"{request.remote_execution_binding.remote_workdir}"
            ],
            artifact_role_plan=roles,
            sensitive_scan_required=True,
            max_transfer_bytes=4096,
            expected_required_files=list(names),
            missing_file_policy="block collection",
        ),
    )
    payload_path = tmp_path / "native-restart.json"
    payload_path.write_text(
        json.dumps(
            {
                "settings": settings.model_dump(mode="json"),
                "project_root": str(project_root),
                "submit": request.model_dump(mode="json"),
                "collection": collection_request.model_dump(mode="json"),
                "submitted": submitted.model_dump(mode="json"),
                "manifest": json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-manifest.v1",
                        "artifacts": [
                            {
                                "filename": name,
                                "sha256": sha256(name.encode()).hexdigest(),
                                "byte_size": len(name),
                            }
                            for name in names
                        ],
                    }
                ),
            }
        )
    )
    script = tmp_path / "native-restart.py"
    script.write_text("""import json,sys,subprocess
from pathlib import Path
sys.path.insert(0,sys.argv[2])
sys.path.insert(0,str(Path(sys.argv[2]).parents[2]))
import pytest
from test_vasp_submission_factory import _build_native_runner_service,factory
from chem_compute_core.contracts import RunnerArtifactCollectionRequest,RunnerSubmitRequest,RunnerPollRequest
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import RecordingRemoteExecutor
def forbidden(*a,**kw): raise AssertionError('factory recovery invoked a process or SSH')
subprocess.run=forbidden
payload=json.loads(Path(sys.argv[1]).read_text())
settings=factory.VaspSubmissionRuntimeSettings.model_validate(payload['settings'])
project=Path(payload['project_root']);operation=sys.argv[3]
request=RunnerSubmitRequest.model_validate(payload['submit'])
collection=RunnerArtifactCollectionRequest.model_validate(payload['collection'])
responses=[RemoteCommandResult(0,'COMPLETED\\n'),RemoteCommandResult(0,payload['manifest'])] if operation=='collect' else []
executor=RecordingRemoteExecutor(responses,settings.transport_profile)
service=_build_native_runner_service(pytest.MonkeyPatch(),settings,project,executor)
runner=service._runner
assert runner._state_store is service._state_store
assert runner._state_namespace=='vasp_submission'
database=project/'.chem-compute/vasp-submission/state.sqlite3'
before=database.read_bytes()
if operation=='collect':
    observed=runner.poll(RunnerPollRequest(run_handle=collection.run_handle,authorization=request.authorization))
    result=runner.collect_artifacts(collection)
    output={'collection':result.model_dump(mode='json'),'state':observed.state.value}
elif operation=='read':
    result=runner.read_artifact_collection(collection)
    assert runner.submit(request).model_dump(mode='json')==payload['submitted']
    assert before==database.read_bytes()
    output={'collection':result.model_dump(mode='json')}
else:
    try:
        runner.read_artifact_collection(collection)
    except ValueError as error:
        assert 'accepted submission not found' in str(error)
    else:
        raise AssertionError('missing runner history was reconstructed')
    assert before==database.read_bytes()
    output={'missing_history_refused':True}
print(json.dumps({**output,'calls':[c[2][0] for c in executor.calls]}))
""")

    def child(operation):
        completed = subprocess.run(
            [sys.executable, str(script), str(payload_path), str(Path(__file__).parent), operation],
            capture_output=True,
            text=True,
            timeout=30,
            env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        )
        assert completed.returncode == 0, completed.stderr
        return json.loads(completed.stdout)

    collected = child("collect")
    assert collected["state"] == "completed"
    assert collected["calls"] == ["squeue", "python3"]
    artifacts = collected["collection"]["artifact_bundle"]["artifacts"]
    assert collected["collection"]["artifact_bundle"]["run_id"] == submitted.run_handle.run_id
    assert len(artifacts) == len(names)
    for name, artifact in zip(names, artifacts, strict=True):
        assert artifact["artifact_id"] == f"artifact.{submitted.run_handle.run_id}.{name}"
        assert (
            artifact["uri"] == f"ssh://{settings.transport_profile.ssh_target}"
            f"{request.remote_execution_binding.remote_workdir}/{name}"
        )
        assert artifact["sha256"] == sha256(name.encode()).hexdigest()
        assert artifact["byte_size"] == len(name)
        assert artifact["producing_run_id"] == submitted.run_handle.run_id
        assert artifact["role"] == roles[name].value
    historical = child("read")
    assert historical["collection"] == collected["collection"]
    assert historical["calls"] == []
    database = project_root / ".chem-compute" / "vasp-submission" / "state.sqlite3"
    with sqlite3.connect(database) as connection:
        connection.execute(
            "DELETE FROM durable_state_records WHERE scope LIKE 'ops.ssh_slurm_runs.%'"
        )
        connection.execute(
            "DELETE FROM durable_state_record_history WHERE scope LIKE 'ops.ssh_slurm_runs.%'"
        )
    missing = child("missing")
    assert missing == {"missing_history_refused": True, "calls": []}
    assert len(executor.calls) == 1 and executor.calls[0][2][0] == "sbatch"


def test_signed_runtime_profile_index_keeps_heterogeneous_requests_isolated(
    tmp_path: Path,
) -> None:
    signing_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    project_root = (tmp_path / "calculation-project").resolve()
    source_roots = []
    profiles = []
    for index in range(28):
        source = project_root / f"request-{index:02d}"
        source.mkdir(parents=True)
        source_roots.append(source)
        profiles.append(
            factory.VaspSubmissionRuntimeProfile.issue(
                project_root=project_root,
                request_id=f"request.task-0206.{index:02d}",
                request_locator=source,
                submission_ref=DomainRef(
                    ref_id=f"submission.task-0206.{index:02d}",
                    ref_type="vasp_submission_request",
                ),
                resolved_submission_ref=DomainRef(
                    ref_id=f"resolved.task-0206.{index:02d}",
                    ref_type="vasp_resolved_submission",
                ),
                campaign_id=f"campaign.task-0206.{index:02d}",
                task_key=f"task.neb.{index:02d}",
                source_manifest_sha256=f"{index + 1:064x}",
                staged_manifest_sha256=f"{index + 101:064x}",
                remote_namespace=f"campaign-0206/task-{index:02d}",
                object_namespace=f"vasp-{index + 1:064x}",
                authorization_ref=DomainRef(
                    ref_id=f"authorization.task-0206.{index:02d}",
                    ref_type="compute_authorization",
                ),
                authorization_sha256=f"{index + 201:064x}",
                authorization_expires_at=_NOW + timedelta(days=1),
                runner_profile_ref=f"runner.vasp.task-0206.{index:02d}",
                ticket_runner_profile_ref=f"runner.vasp.task-0206.{index:02d}",
                production_isolation_authority_ref=DomainRef(
                    ref_id=f"isolation-authority.task-0206.{index:02d}",
                    ref_type="staging_isolation_authority",
                ),
                production_isolation_verifier_ref=DomainRef(
                    ref_id=f"isolation-verifier.task-0206.{index:02d}",
                    ref_type="production_isolation_verifier",
                ),
                production_isolation_enforcement_profile_ref=DomainRef(
                    ref_id=f"enforcement.task-0206.{index:02d}",
                    ref_type="production_isolation_enforcement_profile",
                ),
                runtime_config_id="vasp-submission-runtime.fixture",
                runtime_fingerprint_sha256="d" * 64,
                source_commit="a" * 40,
                install_manifest_sha256="e" * 64,
                issued_at=_NOW,
                valid_until=_NOW + timedelta(hours=4),
            )
        )

    index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=tuple(profiles),
        identity=signing_identity,
    )
    index_path = project_root / factory.RUNTIME_PROFILE_INDEX_FILENAME
    factory.write_signed_runtime_profile_index(index_path, index)

    loaded = factory.load_signed_runtime_profile_index(index_path, signing_identity)

    assert len(loaded.profiles) == 28
    selected = factory.select_vasp_submission_runtime_profile(
        loaded,
        request=factory.VaspSubmissionLocatorRequest(
            request_id="request.task-0206.17",
            submission_locator=str(source_roots[17]),
            submission_ref=profiles[17].submission_ref,
        ),
        project_root=project_root,
        resolved_submission_ref=profiles[17].resolved_submission_ref,
        source_manifest_sha256=profiles[17].source_manifest_sha256,
        staged_manifest_sha256=profiles[17].staged_manifest_sha256,
        remote_namespace=profiles[17].remote_namespace,
        object_namespace=profiles[17].object_namespace,
        authorization_ref=profiles[17].authorization_ref,
        authorization_sha256=profiles[17].authorization_sha256,
        runner_profile_ref=profiles[17].runner_profile_ref,
        ticket_runner_profile_ref=profiles[17].ticket_runner_profile_ref,
        campaign_id=profiles[17].campaign_id,
        task_key=profiles[17].task_key,
        authorization_expires_at=profiles[17].authorization_expires_at,
        production_isolation_authority_ref=profiles[17].production_isolation_authority_ref,
        production_isolation_verifier_ref=profiles[17].production_isolation_verifier_ref,
        production_isolation_enforcement_profile_ref=(
            profiles[17].production_isolation_enforcement_profile_ref
        ),
        runtime_config_id=profiles[17].runtime_config_id,
        runtime_fingerprint_sha256=profiles[17].runtime_fingerprint_sha256,
        source_commit=profiles[17].source_commit,
        install_manifest_sha256=profiles[17].install_manifest_sha256,
        identity=signing_identity,
        now=_NOW + timedelta(minutes=1),
    )

    assert selected == profiles[17]

    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_immutable",
    ):
        factory.write_signed_runtime_profile_index(index_path, index)

    payload = json.loads(index_path.read_text(encoding="utf-8"))
    signature = payload["signature_b64"]
    payload["signature_b64"] = ("A" if signature[0] != "A" else "B") + signature[1:]
    index_path.write_text(
        json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_signature_invalid",
    ):
        factory.load_signed_runtime_profile_index(index_path, signing_identity)

    index_path.unlink()
    clean_index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(profiles[0],),
        identity=signing_identity,
    )
    factory.write_signed_runtime_profile_index(index_path, clean_index)
    nested_payload = json.loads(index_path.read_text(encoding="utf-8"))
    nested_payload["profiles"][0]["campaign_id"] = "tampered-campaign"
    index_path.write_text(
        json.dumps(nested_payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_invalid",
    ):
        factory.load_signed_runtime_profile_index(index_path, signing_identity)

    index_path.unlink()
    clean_index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(profiles[0],),
        identity=signing_identity,
    )
    factory.write_signed_runtime_profile_index(index_path, clean_index)
    identity_payload = json.loads(index_path.read_text(encoding="utf-8"))
    identity_payload["key_id"] = "ed25519." + "f" * 64
    index_path.write_text(
        json.dumps(identity_payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True)
        + "\n",
        encoding="utf-8",
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_identity_mismatch",
    ):
        factory.load_signed_runtime_profile_index(index_path, signing_identity)


def test_signed_runtime_profile_catalog_appends_without_replacing_prior_records(
    tmp_path: Path,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME

    first = factory.append_signed_runtime_profile(
        catalog_path,
        profile=profile,
        identity=signing_identity,
    )
    first_line = catalog_path.read_bytes().splitlines(keepends=True)[0]

    second_source = project_root / "request-2"
    second_source.mkdir()
    second = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **profile.model_dump(mode="json"),
            "request_id": "request.task-0206.second",
            "request_locator": second_source,
            "submission_ref": DomainRef(
                ref_id="submission.second",
                ref_type="materialized_input_bundle",
            ),
            "resolved_submission_ref": DomainRef(
                ref_id="resolved.second",
                ref_type="vasp_resolved_submission",
            ),
            "campaign_id": "campaign.second",
            "task_key": "task.second",
            "source_manifest_sha256": "6" * 64,
            "staged_manifest_sha256": "7" * 64,
            "remote_namespace": "campaign/second",
            "object_namespace": "vasp-" + "6" * 64,
        }
    )
    second_record = factory.append_signed_runtime_profile(
        catalog_path,
        profile=second,
        identity=signing_identity,
    )

    loaded = factory.load_signed_runtime_profile_catalog(catalog_path, signing_identity)
    assert loaded.project_root == project_root
    assert loaded.profiles == (profile, second)
    assert first.sequence == 1
    assert second_record.sequence == 2
    assert second_record.previous_record_sha256 == first.record_sha256
    assert catalog_path.read_bytes().splitlines(keepends=True)[0] == first_line

    selected = factory.select_vasp_submission_runtime_profile(
        loaded,
        request=VaspSubmissionLocatorRequest(
            request_id=second.request_id,
            submission_locator=str(second_source),
            submission_ref=second.submission_ref,
        ),
        identity=signing_identity,
        **_selector_bindings(second, project_root=project_root, now=_NOW + timedelta(minutes=1)),
    )
    assert selected == second

    # Retrying the exact profile is idempotent and does not append a duplicate.
    assert (
        factory.append_signed_runtime_profile(
            catalog_path,
            profile=profile,
            identity=signing_identity,
        )
        == first
    )
    assert len(catalog_path.read_bytes().splitlines()) == 2

    conflicting = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **profile.model_dump(mode="json"),
            "valid_until": profile.valid_until + timedelta(minutes=1),
        }
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_duplicate",
    ):
        factory.append_signed_runtime_profile(
            catalog_path,
            profile=conflicting,
            identity=signing_identity,
        )


def test_signed_runtime_profile_catalog_cleans_new_file_after_fsync_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME

    def fail_fsync(_descriptor: int) -> None:
        raise OSError("fixture catalog fsync failure")

    monkeypatch.setattr(factory.os, "fsync", fail_fsync)
    with pytest.raises(OSError, match="fixture catalog fsync failure"):
        factory.append_signed_runtime_profile(
            catalog_path,
            profile=profile,
            identity=signing_identity,
        )
    assert not catalog_path.exists()


def test_signed_runtime_profile_catalog_rejects_reparse_path_before_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    catalog_path.parent.mkdir(parents=True, exist_ok=True)
    original_lstat = factory.os.lstat

    def fake_lstat(path: Path) -> object:
        metadata = original_lstat(path)
        if Path(path) == catalog_path.parent:
            return SimpleNamespace(st_mode=metadata.st_mode, st_file_attributes=0x0400)
        return metadata

    monkeypatch.setattr(factory.os, "lstat", fake_lstat)
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_path_invalid",
    ):
        factory.append_signed_runtime_profile(
            catalog_path,
            profile=profile,
            identity=signing_identity,
        )
    assert not catalog_path.exists()


def test_signed_runtime_profile_catalog_restores_bytes_after_append_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    first = factory.append_signed_runtime_profile(
        catalog_path,
        profile=profile,
        identity=signing_identity,
    )
    original = catalog_path.read_bytes()
    second_source = project_root / "request-2"
    second_source.mkdir()
    second = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **profile.model_dump(mode="json"),
            "request_id": "request.task-0206.second",
            "request_locator": second_source,
            "submission_ref": {
                "ref_id": "submission.second",
                "ref_type": "materialized_input_bundle",
            },
            "resolved_submission_ref": {
                "ref_id": "resolved.second",
                "ref_type": "vasp_resolved_submission",
            },
            "campaign_id": "campaign.second",
            "task_key": "task.second",
            "source_manifest_sha256": "6" * 64,
            "staged_manifest_sha256": "7" * 64,
            "remote_namespace": "campaign/second",
            "object_namespace": "vasp-" + "6" * 64,
        }
    )

    def fail_fsync(_descriptor: int) -> None:
        raise OSError("fixture catalog fsync failure")

    monkeypatch.setattr(factory.os, "fsync", fail_fsync)
    with pytest.raises(OSError, match="fixture catalog fsync failure"):
        factory.append_signed_runtime_profile(
            catalog_path,
            profile=second,
            identity=signing_identity,
        )
    assert catalog_path.read_bytes() == original
    loaded = factory.load_signed_runtime_profile_catalog(catalog_path, signing_identity)
    assert loaded.records == (first,)


def test_signed_runtime_profile_catalog_serializes_concurrent_appends(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    profiles = []
    for index in range(2):
        source = project_root / f"request-{index}"
        source.mkdir()
        profiles.append(
            factory.VaspSubmissionRuntimeProfile.issue(
                **{
                    **profile.model_dump(mode="json"),
                    "request_id": f"request.task-0206.concurrent-{index}",
                    "request_locator": source,
                    "submission_ref": {
                        "ref_id": f"submission.concurrent.{index}",
                        "ref_type": "materialized_input_bundle",
                    },
                    "resolved_submission_ref": {
                        "ref_id": f"resolved.concurrent.{index}",
                        "ref_type": "vasp_resolved_submission",
                    },
                    "campaign_id": f"campaign.concurrent.{index}",
                    "task_key": f"task.concurrent.{index}",
                    "source_manifest_sha256": f"{index + 6:064x}",
                    "staged_manifest_sha256": f"{index + 7:064x}",
                    "remote_namespace": f"campaign/concurrent/{index}",
                    "object_namespace": f"vasp-{index + 6:064x}",
                }
            )
        )

    original_issue = factory.issue_signed_runtime_profile_record

    def slow_issue(**kwargs: object) -> factory.SignedVaspSubmissionRuntimeProfileRecord:
        time.sleep(0.05)
        return original_issue(**kwargs)

    monkeypatch.setattr(factory, "issue_signed_runtime_profile_record", slow_issue)
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(
                factory.append_signed_runtime_profile,
                catalog_path,
                profile=item,
                identity=signing_identity,
            )
            for item in profiles
        ]
        records = [future.result() for future in futures]

    loaded = factory.load_signed_runtime_profile_catalog(catalog_path, signing_identity)
    assert [record.sequence for record in loaded.records] == [1, 2]
    assert {record.profile.request_id for record in records} == {
        profile.request_id for profile in profiles
    }


def test_signed_runtime_profile_catalog_rejects_signature_and_chain_drift(
    tmp_path: Path,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    factory.append_signed_runtime_profile(
        catalog_path,
        profile=profile,
        identity=signing_identity,
    )
    payload = json.loads(catalog_path.read_text(encoding="utf-8"))
    signature = payload["signature_b64"]
    payload["signature_b64"] = ("A" if signature[0] != "A" else "B") + signature[1:]
    catalog_path.write_bytes(
        (
            json.dumps(payload, ensure_ascii=True, separators=(",", ":"), sort_keys=True) + "\n"
        ).encode("utf-8")
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_signature_invalid",
    ):
        factory.load_signed_runtime_profile_catalog(catalog_path, signing_identity)

    catalog_path.unlink()
    record = factory.issue_signed_runtime_profile_record(
        profile=profile,
        identity=signing_identity,
        sequence=2,
        previous_record_sha256="1" * 64,
    )
    catalog_path.write_bytes(
        json.dumps(
            record.model_dump(mode="json"), ensure_ascii=True, separators=(",", ":"), sort_keys=True
        ).encode("utf-8")
        + b"\n"
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_invalid",
    ):
        factory.load_signed_runtime_profile_catalog(catalog_path, signing_identity)


def test_issue_vasp_submission_runtime_profile_binds_project_authority_and_catalog(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path)
    project_root = (tmp_path / "calculation-project").resolve()
    source = project_root / "continuation"
    source.mkdir(parents=True)
    request = VaspSubmissionLocatorRequest(
        request_id="request.continuation.fixture",
        submission_locator=str(source),
        submission_ref=DomainRef(
            ref_id="materialized.continuation.fixture",
            ref_type="materialized_input_bundle",
        ),
    )
    authorization = ComputeAuthorization(
        authorization_id="authorization.continuation.fixture",
        operator="fixture",
        purpose="fixture",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[settings.transport_profile.profile_id],
        max_walltime_minutes=60,
        expires_at=_NOW + timedelta(days=1),
        max_cpus=4,
        target_environment="fixture",
    )
    resolved = SimpleNamespace(
        campaign_id="campaign.continuation.fixture",
        task_key="task.continuation.fixture",
        source_locator=source,
        source_ref=request.submission_ref,
        expected_local_manifest=SimpleNamespace(content_sha256="b" * 64),
        remote_namespace="campaign/continuation-fixture",
        authorization=authorization,
        runner_profile_ref=settings.transport_profile.profile_id,
        ticket_runner_profile_ref=settings.transport_profile.profile_id,
        production_isolation_requirement=object(),
    )
    authority = SimpleNamespace(
        project_root=project_root,
        resolved_ref=DomainRef(
            ref_id="resolved.continuation.fixture",
            ref_type="vasp_resolved_submission",
        ),
        resolved=resolved,
    )
    review_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    monkeypatch.setattr(
        factory,
        "_load_structure_review_runtime",
        lambda: (SimpleNamespace(), review_identity),
    )
    monkeypatch.setattr(
        factory,
        "load_signed_runtime_config",
        lambda *_args: SimpleNamespace(settings=settings),
    )
    monkeypatch.setattr(
        factory,
        "_validate_installed_runtime",
        lambda *_args, **_kwargs: None,
    )
    monkeypatch.setattr(
        factory,
        "_resolve_project_submission_authority",
        lambda *_args, **_kwargs: authority,
    )
    monkeypatch.setattr(
        factory,
        "_load_production_identity",
        lambda _settings: object(),
    )
    monkeypatch.setattr(
        factory,
        "_staged_manifest",
        lambda _manifest, namespace: SimpleNamespace(content_sha256="c" * 64),
    )
    monkeypatch.setattr(factory, "_validate_submission_bindings", lambda **_kwargs: None)

    checkpoint_store = _InMemoryCheckpointStore()
    monkeypatch.setattr(factory, "_catalog_authority_store", lambda _settings: checkpoint_store)

    record = factory.issue_vasp_submission_runtime_profile(request, now=_NOW)

    assert record.profile.submission_ref == request.submission_ref
    assert record.profile.resolved_submission_ref == authority.resolved_ref
    assert factory.issue_vasp_submission_runtime_profile(request, now=_NOW) == record
    loaded = factory.load_signed_runtime_profile_catalog(
        project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME,
        review_identity,
    )
    assert loaded.profiles == (record.profile,)


def test_issue_vasp_submission_runtime_profile_recovers_pending_authority_advance(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings = _settings(tmp_path)
    project_root = (tmp_path / "calculation-project").resolve()
    source = project_root / "continuation"
    source.mkdir(parents=True)
    request = VaspSubmissionLocatorRequest(
        request_id="request.continuation.recovery",
        submission_locator=str(source),
        submission_ref=DomainRef(
            ref_id="materialized.continuation.recovery",
            ref_type="materialized_input_bundle",
        ),
    )
    authorization = ComputeAuthorization(
        authorization_id="authorization.continuation.recovery",
        operator="fixture",
        purpose="fixture",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[settings.transport_profile.profile_id],
        max_walltime_minutes=60,
        expires_at=_NOW + timedelta(days=1),
        max_cpus=4,
        target_environment="fixture",
    )
    resolved = SimpleNamespace(
        campaign_id="campaign.continuation.recovery",
        task_key="task.continuation.recovery",
        source_locator=source,
        source_ref=request.submission_ref,
        expected_local_manifest=SimpleNamespace(content_sha256="b" * 64),
        remote_namespace="campaign/continuation-recovery",
        authorization=authorization,
        runner_profile_ref=settings.transport_profile.profile_id,
        ticket_runner_profile_ref=settings.transport_profile.profile_id,
        production_isolation_requirement=object(),
    )
    authority = SimpleNamespace(
        project_root=project_root,
        resolved_ref=DomainRef(
            ref_id="resolved.continuation.recovery",
            ref_type="vasp_resolved_submission",
        ),
        resolved=resolved,
    )
    review_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    monkeypatch.setattr(
        factory,
        "_load_structure_review_runtime",
        lambda: (SimpleNamespace(), review_identity),
    )
    monkeypatch.setattr(
        factory,
        "load_signed_runtime_config",
        lambda *_args: SimpleNamespace(settings=settings),
    )
    monkeypatch.setattr(factory, "_validate_installed_runtime", lambda *_args, **_kwargs: None)
    monkeypatch.setattr(factory, "_resolve_project_submission_authority", lambda *_args, **_kwargs: authority)
    monkeypatch.setattr(factory, "_load_production_identity", lambda _settings: object())
    monkeypatch.setattr(
        factory,
        "_staged_manifest",
        lambda _manifest, namespace: SimpleNamespace(content_sha256="c" * 64),
    )
    monkeypatch.setattr(factory, "_validate_submission_bindings", lambda **_kwargs: None)
    checkpoint_store = _InMemoryCheckpointStore()
    checkpoint_store.fail_next_append = True
    monkeypatch.setattr(factory, "_catalog_authority_store", lambda _settings: checkpoint_store)

    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_catalog_authority_unavailable",
    ):
        factory.issue_vasp_submission_runtime_profile(request, now=_NOW)

    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    pending = factory.load_signed_runtime_profile_catalog(catalog_path, review_identity)
    assert checkpoint_store.read_latest_for_partition(
        factory._CATALOG_AUTHORITY_ID,
        factory._runtime_profile_catalog_partition_key(project_root),
    ) is None

    factory.issue_vasp_submission_runtime_profile(request, now=_NOW + timedelta(seconds=1))

    recovered = checkpoint_store.read_latest_for_partition(
        factory._CATALOG_AUTHORITY_ID,
        factory._runtime_profile_catalog_partition_key(project_root),
    )
    assert recovered is not None
    assert recovered.partition_sequence == pending.records[-1].sequence
    assert recovered.partition_record_sha256 == pending.records[-1].record_sha256


@pytest.mark.parametrize(
    ("field", "value", "blocker"),
    [
        ("project_root", "other-project", "project"),
        ("source_manifest_sha256", "f" * 64, "manifest"),
        ("object_namespace", "vasp-" + "2" * 64, "object_namespace"),
        (
            "resolved_submission_ref",
            DomainRef(ref_id="other", ref_type="vasp_resolved_submission"),
            "ref",
        ),
        ("remote_namespace", "other/namespace", "namespace"),
        (
            "authorization_ref",
            DomainRef(ref_id="other", ref_type="compute_authorization"),
            "authorization",
        ),
        ("runner_profile_ref", "other-runner", "runner"),
        ("ticket_runner_profile_ref", "other-ticket-runner", "ticket_runner"),
        ("campaign_id", "other-campaign", "campaign"),
        ("task_key", "other-task", "task"),
        (
            "authorization_expires_at",
            _NOW + timedelta(days=2),
            "authorization_expiry",
        ),
    ],
)
def test_runtime_profile_selector_rejects_cross_binding(
    tmp_path: Path,
    field: str,
    value: object,
    blocker: str,
) -> None:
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
        submission_ref=DomainRef(ref_id="submission.fixture", ref_type="vasp_submission_request"),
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
            ref_id="authorization.fixture", ref_type="compute_authorization"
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
    index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(profile,),
        identity=signing_identity,
    )
    request = factory.VaspSubmissionLocatorRequest(
        request_id=profile.request_id,
        submission_locator=str(source),
        submission_ref=profile.submission_ref,
    )
    bindings = {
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
        "production_isolation_enforcement_profile_ref": profile.production_isolation_enforcement_profile_ref,
        "runtime_config_id": profile.runtime_config_id,
        "runtime_fingerprint_sha256": profile.runtime_fingerprint_sha256,
        "source_commit": profile.source_commit,
        "install_manifest_sha256": profile.install_manifest_sha256,
        "now": _NOW + timedelta(minutes=1),
    }
    bindings[field] = value if field != "project_root" else tmp_path / value

    with pytest.raises(factory.VaspSubmissionBootstrapError, match=blocker):
        factory.select_vasp_submission_runtime_profile(
            index,
            request=request,
            identity=signing_identity,
            **bindings,
        )


def test_runtime_profile_selector_rejects_duplicate_request_and_expiry(
    tmp_path: Path,
) -> None:
    signing_identity = Ed25519SigningIdentity.create(
        tmp_path / "review-identity.json",
        protector=_Protector(),
        clock=lambda: _NOW,
    )
    project_root = (tmp_path / "calculation-project").resolve()
    source = project_root / "request"
    source.mkdir(parents=True)
    base = dict(
        project_root=project_root,
        request_id="request.task-0206.fixture",
        request_locator=source,
        submission_ref=DomainRef(ref_id="submission.fixture", ref_type="vasp_submission_request"),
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
            ref_id="authorization.fixture", ref_type="compute_authorization"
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
    duplicate = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **base,
            "resolved_submission_ref": DomainRef(
                ref_id="resolved.other", ref_type="vasp_resolved_submission"
            ),
        }
    )
    with pytest.raises(ValueError, match="request IDs must be unique"):
        factory.issue_signed_runtime_profile_index(
            project_root=project_root,
            profiles=(factory.VaspSubmissionRuntimeProfile.issue(**base), duplicate),
            identity=signing_identity,
        )

    base_profile = factory.VaspSubmissionRuntimeProfile.issue(**base)
    unique_variant = {
        **base,
        "request_id": "request.task-0206.variant",
        "submission_ref": DomainRef(
            ref_id="submission.variant",
            ref_type="vasp_submission_request",
        ),
        "resolved_submission_ref": DomainRef(
            ref_id="resolved.variant",
            ref_type="vasp_resolved_submission",
        ),
        "campaign_id": "campaign.variant",
        "task_key": "task.variant",
        "source_manifest_sha256": "6" * 64,
        "staged_manifest_sha256": "7" * 64,
        "remote_namespace": "campaign/variant",
        "object_namespace": "vasp-" + "6" * 64,
    }
    duplicate_binding_cases = (
        (
            {**unique_variant, "submission_ref": base_profile.submission_ref},
            "submission refs must be unique",
        ),
        (
            {**unique_variant, "resolved_submission_ref": base_profile.resolved_submission_ref},
            "resolved submission refs must be unique",
        ),
        (
            {
                **unique_variant,
                "campaign_id": base_profile.campaign_id,
                "task_key": base_profile.task_key,
            },
            "campaign/task bindings must be unique",
        ),
        (
            {**unique_variant, "remote_namespace": base_profile.remote_namespace},
            "remote namespaces must be unique",
        ),
    )
    for values, blocker in duplicate_binding_cases:
        with pytest.raises(ValueError, match=blocker):
            factory.issue_signed_runtime_profile_index(
                project_root=project_root,
                profiles=(base_profile, factory.VaspSubmissionRuntimeProfile.issue(**values)),
                identity=signing_identity,
            )

    expired = factory.VaspSubmissionRuntimeProfile.issue(
        **{**base, "valid_until": _NOW + timedelta(minutes=1)}
    )
    expired_index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(expired,),
        identity=signing_identity,
    )
    request = factory.VaspSubmissionLocatorRequest(
        request_id=expired.request_id,
        submission_locator=str(source),
        submission_ref=expired.submission_ref,
    )
    bindings = {
        "project_root": project_root,
        "resolved_submission_ref": expired.resolved_submission_ref,
        "source_manifest_sha256": expired.source_manifest_sha256,
        "staged_manifest_sha256": expired.staged_manifest_sha256,
        "remote_namespace": expired.remote_namespace,
        "object_namespace": expired.object_namespace,
        "authorization_ref": expired.authorization_ref,
        "authorization_sha256": expired.authorization_sha256,
        "runner_profile_ref": expired.runner_profile_ref,
        "ticket_runner_profile_ref": expired.ticket_runner_profile_ref,
        "campaign_id": expired.campaign_id,
        "task_key": expired.task_key,
        "authorization_expires_at": expired.authorization_expires_at,
        "production_isolation_authority_ref": expired.production_isolation_authority_ref,
        "production_isolation_verifier_ref": expired.production_isolation_verifier_ref,
        "production_isolation_enforcement_profile_ref": expired.production_isolation_enforcement_profile_ref,
        "runtime_config_id": expired.runtime_config_id,
        "runtime_fingerprint_sha256": expired.runtime_fingerprint_sha256,
        "source_commit": expired.source_commit,
        "install_manifest_sha256": expired.install_manifest_sha256,
        "now": _NOW + timedelta(minutes=2),
    }
    with pytest.raises(factory.VaspSubmissionBootstrapError, match="expired"):
        factory.select_vasp_submission_runtime_profile(
            expired_index,
            request=request,
            identity=signing_identity,
            **bindings,
        )

    future = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **base,
            "request_id": "request.task-0206.future",
            "submission_ref": DomainRef(
                ref_id="submission.future",
                ref_type="vasp_submission_request",
            ),
            "resolved_submission_ref": DomainRef(
                ref_id="resolved.future",
                ref_type="vasp_resolved_submission",
            ),
            "source_manifest_sha256": "6" * 64,
            "staged_manifest_sha256": "7" * 64,
            "object_namespace": "vasp-" + "6" * 64,
            "issued_at": _NOW + timedelta(hours=1),
            "valid_until": _NOW + timedelta(hours=5),
        }
    )
    future_index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(future,),
        identity=signing_identity,
    )
    future_request = factory.VaspSubmissionLocatorRequest(
        request_id=future.request_id,
        submission_locator=str(source),
        submission_ref=future.submission_ref,
    )
    future_bindings = {
        **bindings,
        "resolved_submission_ref": future.resolved_submission_ref,
        "source_manifest_sha256": future.source_manifest_sha256,
        "staged_manifest_sha256": future.staged_manifest_sha256,
        "object_namespace": future.object_namespace,
        "authorization_ref": future.authorization_ref,
        "authorization_sha256": future.authorization_sha256,
        "runner_profile_ref": future.runner_profile_ref,
        "ticket_runner_profile_ref": future.ticket_runner_profile_ref,
        "campaign_id": future.campaign_id,
        "task_key": future.task_key,
        "authorization_expires_at": future.authorization_expires_at,
        "production_isolation_authority_ref": future.production_isolation_authority_ref,
        "production_isolation_verifier_ref": future.production_isolation_verifier_ref,
        "production_isolation_enforcement_profile_ref": future.production_isolation_enforcement_profile_ref,
        "runtime_config_id": future.runtime_config_id,
        "runtime_fingerprint_sha256": future.runtime_fingerprint_sha256,
        "source_commit": future.source_commit,
        "install_manifest_sha256": future.install_manifest_sha256,
        "now": _NOW,
    }
    with pytest.raises(factory.VaspSubmissionBootstrapError, match="not_yet_valid"):
        factory.select_vasp_submission_runtime_profile(
            future_index,
            request=future_request,
            identity=signing_identity,
            **future_bindings,
        )


def test_runtime_profile_selector_rechecks_index_signature_and_profile_hash(
    tmp_path: Path,
) -> None:
    signing_identity, project_root, source, profile = _runtime_profile_fixture(tmp_path)
    index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(profile,),
        identity=signing_identity,
    )
    request = factory.VaspSubmissionLocatorRequest(
        request_id=profile.request_id,
        submission_locator=str(source),
        submission_ref=profile.submission_ref,
    )
    bindings = _selector_bindings(
        profile, project_root=project_root, now=_NOW + timedelta(minutes=1)
    )

    signature = index.signature_b64
    forged = index.model_copy(
        update={"signature_b64": ("A" if signature[0] != "A" else "B") + signature[1:]}
    )
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_signature_invalid",
    ):
        factory.select_vasp_submission_runtime_profile(
            forged,
            request=request,
            identity=signing_identity,
            **bindings,
        )

    tampered = profile.model_copy(update={"campaign_id": "tampered-campaign"})
    with pytest.raises(ValidationError, match="profile hash mismatch"):
        factory.issue_signed_runtime_profile_index(
            project_root=project_root,
            profiles=(tampered,),
            identity=signing_identity,
        )


def test_runtime_profile_index_uses_fixed_project_path_and_cleans_failed_write(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    signing_identity, project_root, _source, profile = _runtime_profile_fixture(tmp_path)
    index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(profile,),
        identity=signing_identity,
    )
    fixed_path = project_root / factory.RUNTIME_PROFILE_INDEX_FILENAME
    wrong_path = project_root / "other" / factory.RUNTIME_PROFILE_INDEX_FILENAME
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_path_invalid",
    ):
        factory.write_signed_runtime_profile_index(wrong_path, index)
    assert not wrong_path.parent.exists()

    noncanonical_path = fixed_path.parent / ".." / "vasp-submission" / fixed_path.name
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_index_path_invalid",
    ):
        factory.write_signed_runtime_profile_index(noncanonical_path, index)

    def fail_fsync(_descriptor: int) -> None:
        raise OSError("fixture fsync failure")

    monkeypatch.setattr(factory.os, "fsync", fail_fsync)
    with pytest.raises(OSError, match="fixture fsync failure"):
        factory.write_signed_runtime_profile_index(fixed_path, index)
    assert not fixed_path.exists()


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


def test_runtime_profile_catalog_deletion_does_not_restore_legacy_index_profile(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity, project_root, source, legacy_profile = _runtime_profile_fixture(tmp_path)
    next_source = project_root / "request-next"
    next_source.mkdir()
    next_profile = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **legacy_profile.model_dump(mode="python", exclude={"profile_sha256"}),
            "request_id": "request.task-0206.next.fixture",
            "request_locator": next_source,
            "submission_ref": DomainRef(
                ref_id="submission.next.fixture",
                ref_type="vasp_submission_request",
            ),
            "resolved_submission_ref": DomainRef(
                ref_id="resolved.next.fixture",
                ref_type="vasp_resolved_submission",
            ),
            "campaign_id": "campaign.next.fixture",
            "task_key": "task.next.fixture",
            "source_manifest_sha256": "6" * 64,
            "staged_manifest_sha256": "7" * 64,
            "remote_namespace": "campaign/task-next",
            "object_namespace": "vasp-" + "6" * 64,
        }
    )
    legacy_index = factory.issue_signed_runtime_profile_index(
        project_root=project_root,
        profiles=(legacy_profile,),
        identity=identity,
    )
    factory.write_signed_runtime_profile_index(
        project_root / factory.RUNTIME_PROFILE_INDEX_FILENAME,
        legacy_index,
    )
    catalog_path = project_root / factory.RUNTIME_PROFILE_CATALOG_FILENAME
    factory.append_signed_runtime_profile(
        catalog_path,
        profile=next_profile,
        identity=identity,
    )

    request = VaspSubmissionLocatorRequest(
        request_id=legacy_profile.request_id,
        submission_locator=str(source),
        submission_ref=legacy_profile.submission_ref,
    )
    authorization = SimpleNamespace(
        ref=lambda: legacy_profile.authorization_ref,
        expires_at=legacy_profile.authorization_expires_at,
    )
    resolved = SimpleNamespace(
        expected_local_manifest=SimpleNamespace(
            content_sha256=legacy_profile.source_manifest_sha256
        ),
        remote_namespace=legacy_profile.remote_namespace,
        authorization=authorization,
        runner_profile_ref=legacy_profile.runner_profile_ref,
        ticket_runner_profile_ref=legacy_profile.ticket_runner_profile_ref,
        campaign_id=legacy_profile.campaign_id,
        task_key=legacy_profile.task_key,
    )
    authority = SimpleNamespace(
        project_root=project_root,
        resolved_ref=legacy_profile.resolved_submission_ref,
        resolved=resolved,
    )
    settings = SimpleNamespace(
        production_isolation_authority_ref=legacy_profile.production_isolation_authority_ref,
        production_isolation_verifier_ref=legacy_profile.production_isolation_verifier_ref,
        production_isolation_trust_profile=SimpleNamespace(
            enforcement_profile_ref=legacy_profile.production_isolation_enforcement_profile_ref
        ),
        config_id=legacy_profile.runtime_config_id,
        runtime_fingerprint_sha256=legacy_profile.runtime_fingerprint_sha256,
        source_commit=legacy_profile.source_commit,
        install_manifest_sha256=legacy_profile.install_manifest_sha256,
    )
    monkeypatch.setattr(
        factory,
        "_staged_manifest",
        lambda *_args, **_kwargs: SimpleNamespace(
            content_sha256=legacy_profile.staged_manifest_sha256
        ),
    )
    monkeypatch.setattr(
        factory,
        "_request_object_store_namespace_policy",
        lambda *_args, **_kwargs: SimpleNamespace(namespace_id=legacy_profile.object_namespace),
    )
    monkeypatch.setattr(
        factory,
        "_authorization_sha256",
        lambda _authorization: legacy_profile.authorization_sha256,
    )

    def select_profile() -> None:
        factory._select_project_submission_runtime(
            checked_request=request,
            settings=settings,
            authority=authority,
            review_identity=identity,
            catalog_authority=None,
            verify_catalog_authority=False,
            now=_NOW + timedelta(minutes=1),
        )

    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_request_missing",
    ):
        select_profile()

    catalog_path.unlink()
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_missing",
    ):
        select_profile()

    try:
        catalog_path.symlink_to(tmp_path / "missing-runtime-profile-catalog.jsonl")
    except OSError as exc:
        pytest.skip(f"symlink creation is unavailable: {exc}")
    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_runtime_profile_catalog_path_invalid",
    ):
        select_profile()


def test_runtime_profile_catalog_authority_rejects_a_signed_old_prefix(
    tmp_path: Path,
) -> None:
    identity, project_root, _source, first_profile = _runtime_profile_fixture(tmp_path)
    first_record = factory.SignedVaspSubmissionRuntimeProfileRecord.issue(
        profile=first_profile,
        identity=identity,
        sequence=1,
        previous_record_sha256=None,
    )
    next_source = project_root / "request-next"
    next_source.mkdir()
    next_profile = factory.VaspSubmissionRuntimeProfile.issue(
        **{
            **first_profile.model_dump(mode="python", exclude={"profile_sha256"}),
            "request_id": "request.task-0206.next.fixture",
            "request_locator": next_source,
            "submission_ref": DomainRef(
                ref_id="submission.next.fixture",
                ref_type="vasp_submission_request",
            ),
            "resolved_submission_ref": DomainRef(
                ref_id="resolved.next.fixture",
                ref_type="vasp_resolved_submission",
            ),
            "campaign_id": "campaign.next.fixture",
            "task_key": "task.next.fixture",
            "source_manifest_sha256": "6" * 64,
            "staged_manifest_sha256": "7" * 64,
            "remote_namespace": "campaign/task-next",
            "object_namespace": "vasp-" + "6" * 64,
        }
    )
    second_record = factory.SignedVaspSubmissionRuntimeProfileRecord.issue(
        profile=next_profile,
        identity=identity,
        sequence=2,
        previous_record_sha256=first_record.record_sha256,
    )
    current_catalog = factory.SignedVaspSubmissionRuntimeProfileCatalog(
        project_root=project_root,
        records=(first_record, second_record),
    )
    replayed_prefix = factory.SignedVaspSubmissionRuntimeProfileCatalog(
        project_root=project_root,
        records=(first_record,),
    )
    partition_key = factory._runtime_profile_catalog_partition_key(project_root)
    checkpoint = MonotonicCheckpointRecord.issue(
        authority_id=factory._CATALOG_AUTHORITY_ID,
        sequence=5,
        previous_record_sha256="d" * 64,
        partition_key=partition_key,
        partition_sequence=2,
        partition_record_sha256=second_record.record_sha256,
        previous_partition_record_sha256=first_record.record_sha256,
    )
    authority = SimpleNamespace(
        read_latest=lambda _authority_id: checkpoint,
        read_latest_for_partition=lambda _authority_id, _partition_key: checkpoint,
    )

    factory._verify_runtime_profile_catalog_authority(current_catalog, authority)

    with pytest.raises(
        factory.VaspSubmissionBootstrapError,
        match="vasp_submission_catalog_authority_mismatch",
    ):
        factory._verify_runtime_profile_catalog_authority(replayed_prefix, authority)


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
