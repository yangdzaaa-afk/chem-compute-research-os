"""Read and validate the existing runtime, authority and original staged submission identities."""

from __future__ import annotations

import os
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

try:
    from tools.mcp import structure_review_factory
    from tools.mcp.servers.authorization import assert_no_reparse_path
    from tools.mcp.vasp_submission_output_models import VaspSubmissionBootstrapError
    from tools.mcp.vasp_submission_runtime_config import (
        _canonical_source_locator,
        load_protected_s3_service_credentials,
    )
    from tools.mcp.vasp_submission_runtime_models import (
        _EVIDENCE_SCHEMA_VERSION,
        VaspSubmissionRuntimeSettings,
        _require_within,
        _utc,
    )
except ModuleNotFoundError:  # Portable runtime without a repository package root.
    import structure_review_factory
    from servers.authorization import assert_no_reparse_path
    from vasp_submission_output_models import VaspSubmissionBootstrapError
    from vasp_submission_runtime_config import (
        _canonical_source_locator,
        load_protected_s3_service_credentials,
    )
    from vasp_submission_runtime_models import (
        _EVIDENCE_SCHEMA_VERSION,
        VaspSubmissionRuntimeSettings,
        _require_within,
        _utc,
    )
from chem_compute_core.contracts import SecretRef
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity, WindowsDpapiProtector
from pydantic import ValidationError

from chem_compute_core import (
    DomainRef,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
    MonotonicCheckpointStorePort,
    ObjectStoreNamespacePolicy,
    SubmissionInputManifest,
)
from chem_compute_ops import (
    Ed25519ProductionIsolationSigningIdentity,
    PostgresqlMonotonicCheckpointStore,
    SignedStructureReviewStore,
)
from chem_compute_vasp import (
    VaspResolvedSubmission,
    VaspSubmissionEvidence,
    VaspSubmissionLocatorRequest,
)


@dataclass(frozen=True)
class _ProjectSubmissionAuthority:
    project_root: Path
    store: SignedStructureReviewStore
    resolver: _SignedStoreVaspSubmissionResolver
    resolved_ref: DomainRef
    resolved: VaspResolvedSubmission


class _SignedStoreVaspSubmissionResolver:
    def __init__(self, *, store: SignedStructureReviewStore, project_root: Path) -> None:
        self.store = store
        self.project_root = project_root.resolve(strict=True)

    def resolve(self, request: VaspSubmissionLocatorRequest) -> VaspResolvedSubmission:
        checked = VaspSubmissionLocatorRequest.model_validate(request.model_dump(mode="python"))
        source = _canonical_source_locator(checked.submission_locator)
        _require_within(source, self.project_root, "VASP submission locator")
        resolved_ref = self.store.resolve_vasp_submission_ref(
            request_locator=str(source),
            request_ref=checked.submission_ref,
        )
        evidence = self.store.resolve(
            resolved_ref,
            "vasp_resolved_submission",
            _EVIDENCE_SCHEMA_VERSION,
        )
        try:
            resolved = VaspResolvedSubmission.model_validate(
                evidence.content.model_dump(mode="python")
            )
        except (AttributeError, TypeError, ValidationError, ValueError) as exc:
            raise EvidenceInvalidError("stored VASP submission resolution is invalid") from exc
        if (
            resolved.request_ref != checked.submission_ref
            or _canonical_source_locator(resolved.request_locator) != source
            or resolved.source_locator.resolve(strict=True) != source
        ):
            raise EvidenceUntrustedError("stored VASP submission request binding mismatch")
        return resolved


class _SignedStoreVaspSubmissionEvidenceWriter:
    def __init__(
        self,
        *,
        store: SignedStructureReviewStore,
        request: VaspSubmissionLocatorRequest,
        resolved_ref: DomainRef,
    ) -> None:
        self.store = store
        self.request = VaspSubmissionLocatorRequest.model_validate(
            request.model_dump(mode="python")
        )
        self.resolved_ref = resolved_ref

    def record(self, evidence: VaspSubmissionEvidence) -> str:
        checked = VaspSubmissionEvidence.model_validate(evidence.model_dump(mode="python"))
        if checked.request_ref != self.request.submission_ref:
            raise EvidenceUntrustedError("VASP submission evidence request ref mismatch")
        evidence_ref = self.store.write(
            content=checked,
            object_type="vasp_submission_evidence",
            schema_id="schema.vasp_submission_evidence",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        self.store.record_vasp_submission_evidence_ref(
            request_locator=str(_canonical_source_locator(self.request.submission_locator)),
            request_ref=self.request.submission_ref,
            resolved_submission_ref=self.resolved_ref,
            evidence_ref=evidence_ref,
        )
        return evidence_ref.ref_id


def _catalog_authority_store(
    settings: VaspSubmissionRuntimeSettings,
) -> MonotonicCheckpointStorePort:
    try:
        return PostgresqlMonotonicCheckpointStore(
            settings.catalog_authority_profile,
            ticket=settings.catalog_authority_ticket,
            operator=settings.operator,
            purpose="VASP runtime profile catalog anti-rollback authority",
        )
    except (TypeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_catalog_authority_profile_invalid"
        ) from exc


def _load_structure_review_runtime() -> tuple[
    structure_review_factory.StructureReviewRuntimeSettings,
    Ed25519SigningIdentity,
]:
    settings, identity = _load_structure_review_runtime_for_read()
    structure_review_factory.validate_installed_runtime(settings)
    return settings, identity


def _load_structure_review_runtime_for_read() -> tuple[
    structure_review_factory.StructureReviewRuntimeSettings,
    Ed25519SigningIdentity,
]:
    config_path = Path(
        os.environ.get(
            structure_review_factory.CONFIG_PATH_ENV,
            str(structure_review_factory.DEFAULT_CONFIG_PATH),
        )
    )
    identity_path = Path(
        os.environ.get(
            structure_review_factory.IDENTITY_PATH_ENV,
            str(structure_review_factory.DEFAULT_IDENTITY_PATH),
        )
    )
    try:
        identity = Ed25519SigningIdentity.load(
            identity_path,
            protector=WindowsDpapiProtector(),
        )
    except Exception as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_configuration_identity_unavailable"
        ) from exc
    document = structure_review_factory.load_signed_runtime_config(config_path, identity)
    return document.settings, identity


def _validate_materialized_runtime(
    settings: VaspSubmissionRuntimeSettings,
    *,
    review_settings: structure_review_factory.StructureReviewRuntimeSettings,
    recorded_at: datetime,
) -> None:
    """Validate retained signed configuration at the signed evidence time."""
    original_time = _utc(recorded_at)
    if original_time > datetime.now(UTC):
        raise VaspSubmissionBootstrapError("vasp_materialized_source_time_in_future")
    if any(
        original_time < _utc(config.issued_at) or original_time > _utc(config.valid_until)
        for config in (settings, review_settings)
    ):
        raise VaspSubmissionBootstrapError("vasp_materialized_source_config_time_mismatch")
    ticket = review_settings.authorization_ticket
    if original_time >= _utc(ticket.expires_at):
        raise VaspSubmissionBootstrapError("vasp_materialized_source_review_time_mismatch")
    config_path = settings.structure_review_runtime_config_path
    configured_path = Path(
        os.environ.get(
            structure_review_factory.CONFIG_PATH_ENV,
            str(structure_review_factory.DEFAULT_CONFIG_PATH),
        )
    )
    assert_no_reparse_path(Path(config_path.anchor), config_path)
    if config_path.resolve(strict=True) != configured_path.resolve(strict=True):
        raise VaspSubmissionBootstrapError("vasp_submission_structure_runtime_mismatch")
    if (
        sha256(config_path.read_bytes()).hexdigest()
        != settings.structure_review_runtime_config_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_dependency_drift")
    if settings.installation_root != review_settings.installation_root:
        raise VaspSubmissionBootstrapError("vasp_submission_installation_root_mismatch")


def _resolve_project_submission_authority(
    request: VaspSubmissionLocatorRequest,
    *,
    review_settings: structure_review_factory.StructureReviewRuntimeSettings,
    review_identity: Ed25519SigningIdentity,
) -> _ProjectSubmissionAuthority:
    source = _canonical_source_locator(request.submission_locator)
    candidates = tuple(
        candidate
        for candidate in (source, *source.parents)
        if (
            candidate / ".chem-compute" / "structure-review" / "metadata" / "authority.sqlite3"
        ).is_file()
    )
    if not candidates:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_missing")
    matches: list[_ProjectSubmissionAuthority] = []
    invalid_authority = False
    for project_root in candidates:
        store = structure_review_factory.build_structure_review_store(
            review_settings,
            review_identity,
            project_root=project_root,
        )
        resolver = _SignedStoreVaspSubmissionResolver(
            store=store,
            project_root=project_root,
        )
        try:
            resolved = resolver.resolve(request)
            resolved_ref = store.resolve_vasp_submission_ref(
                request_locator=str(source),
                request_ref=request.submission_ref,
            )
        except EvidenceNotFoundError:
            continue
        except (EvidenceInvalidError, EvidenceUntrustedError, sqlite3.Error, ValueError):
            invalid_authority = True
            continue
        matches.append(
            _ProjectSubmissionAuthority(
                project_root=project_root,
                store=store,
                resolver=resolver,
                resolved_ref=resolved_ref,
                resolved=resolved,
            )
        )
    if len(matches) > 1:
        raise VaspSubmissionBootstrapError("vasp_submission_project_authority_ambiguous")
    if not matches:
        blocker = (
            "vasp_submission_project_authority_invalid"
            if invalid_authority
            else "vasp_submission_record_missing"
        )
        raise VaspSubmissionBootstrapError(blocker)
    return matches[0]


def _load_production_identity(
    settings: VaspSubmissionRuntimeSettings,
) -> Ed25519ProductionIsolationSigningIdentity:
    try:
        identity = Ed25519ProductionIsolationSigningIdentity.load(
            settings.production_identity_path,
            expected_authority_ref=settings.production_isolation_authority_ref,
            protector=WindowsDpapiProtector(
                description="Chem Compute VASP production isolation identity"
            ),
        )
    except Exception as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_production_identity_unavailable"
        ) from exc
    if identity.identity_record_sha256 != settings.production_identity_record_sha256:
        raise VaspSubmissionBootstrapError("vasp_submission_production_identity_drift")
    return identity


def _load_object_store_secret_resolver(
    settings: VaspSubmissionRuntimeSettings,
) -> Callable[[SecretRef], str | None]:
    return load_protected_s3_service_credentials(
        settings.object_store_credentials_path,
        profile=settings.object_store_profile,
        expected_file_sha256=settings.object_store_credentials_file_sha256,
        expected_policy_sha256=settings.object_store_service_policy_sha256,
        protector=WindowsDpapiProtector(
            description="Chem Compute VASP object store service credentials"
        ),
    )


def _validate_installed_runtime(
    settings: VaspSubmissionRuntimeSettings,
    *,
    review_settings: structure_review_factory.StructureReviewRuntimeSettings,
) -> None:
    now = datetime.now(UTC)
    if now < _utc(settings.issued_at) or now > _utc(settings.valid_until):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_stale")
    required_files = (
        settings.install_manifest_path,
        settings.main_python_executable,
        settings.structure_review_runtime_config_path,
        settings.production_identity_path,
        settings.object_store_credentials_path,
        Path(settings.transport_profile.ssh_executable),
        settings.scp_executable,
    )
    if not settings.installation_root.is_dir() or any(
        not path.is_file() for path in required_files
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_dependency_missing")
    hashes = (
        (settings.install_manifest_path, settings.install_manifest_sha256),
        (
            settings.structure_review_runtime_config_path,
            settings.structure_review_runtime_config_sha256,
        ),
        (
            settings.object_store_credentials_path,
            settings.object_store_credentials_file_sha256,
        ),
    )
    if any(sha256(path.read_bytes()).hexdigest() != expected for path, expected in hashes):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_dependency_drift")
    if settings.structure_review_runtime_config_path.resolve(strict=True) != Path(
        os.environ.get(
            structure_review_factory.CONFIG_PATH_ENV,
            str(structure_review_factory.DEFAULT_CONFIG_PATH),
        )
    ).resolve(strict=True):
        raise VaspSubmissionBootstrapError("vasp_submission_structure_runtime_mismatch")
    if settings.installation_root != review_settings.installation_root:
        raise VaspSubmissionBootstrapError("vasp_submission_installation_root_mismatch")


def _validate_submission_bindings(
    *,
    settings: VaspSubmissionRuntimeSettings,
    resolved: VaspResolvedSubmission,
    staged_manifest: SubmissionInputManifest,
    production_identity: Ed25519ProductionIsolationSigningIdentity,
) -> None:
    requirement = resolved.production_isolation_requirement
    trust = settings.production_isolation_trust_profile
    bindings = (
        settings.transport_profile.profile_id == resolved.runner_profile_ref,
        _request_object_store_namespace_policy(settings, resolved).namespace_id
        == f"vasp-{resolved.expected_local_manifest.content_sha256}",
        requirement is not None,
        requirement is not None
        and requirement.verifier_ref == settings.production_isolation_verifier_ref,
        requirement is not None
        and requirement.authority_ref == settings.production_isolation_authority_ref,
        requirement is not None
        and requirement.enforcement_profile_ref == trust.enforcement_profile_ref,
        trust.authority_ref == production_identity.authority_ref,
        trust.key_id == production_identity.key_id,
        trust.public_key_sha256 == production_identity.public_key_sha256,
        settings.job_start_verifier_ref.ref_type == "job_start_manifest_verifier",
        staged_manifest.namespace == resolved.remote_namespace,
    )
    if not all(bindings):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_binding_mismatch")


def _request_object_store_namespace_policy(
    settings: VaspSubmissionRuntimeSettings,
    resolved: VaspResolvedSubmission,
) -> ObjectStoreNamespacePolicy:
    template = settings.object_store_namespace_policy
    return ObjectStoreNamespacePolicy(
        namespace_id=f"vasp-{resolved.expected_local_manifest.content_sha256}",
        allowed_prefixes=template.allowed_prefixes,
        max_object_bytes=template.max_object_bytes,
        overwrite_allowed=template.overwrite_allowed,
    )


def _staged_manifest(
    local_manifest: SubmissionInputManifest,
    *,
    namespace: str,
) -> SubmissionInputManifest:
    return SubmissionInputManifest.issue(
        namespace=namespace,
        files=local_manifest.files,
        structure_sha256=local_manifest.structure_sha256,
        script_sha256=local_manifest.script_sha256,
        restart_sha256=local_manifest.restart_sha256,
    )
