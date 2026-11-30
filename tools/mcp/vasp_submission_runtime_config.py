"""Existing signed runtime configuration and append-only profile catalog IO."""

from __future__ import annotations

import base64
import json
import os
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from chem_compute_core.contracts import SecretRef
from chem_compute_ops.structure_review_store import Ed25519SigningIdentity, PrivateKeyProtector
from pydantic import ValidationError

try:
    from tools.mcp.vasp_submission_output_models import VaspSubmissionBootstrapError
    from tools.mcp.vasp_submission_runtime_models import (
        _CATALOG_AUTHORITY_ID,
        _CREDENTIAL_RECORD_VERSION,
        _RUNTIME_PROFILE_INDEX_VERSION,
        _S3_SERVICE_POLICY_ACTIONS,
        RUNTIME_PROFILE_CATALOG_FILENAME,
        RUNTIME_PROFILE_INDEX_FILENAME,
        ProtectedS3ServiceCredentialRecord,
        SignedVaspSubmissionRuntimeConfig,
        SignedVaspSubmissionRuntimeProfileCatalog,
        SignedVaspSubmissionRuntimeProfileIndex,
        SignedVaspSubmissionRuntimeProfileRecord,
        VaspSubmissionRuntimeProfile,
        VaspSubmissionRuntimeSettings,
        _canonical_json_bytes,
        _decode_base64,
        _json_sha256,
        _reject_reparse_components,
        _require_within,
        _settings_bytes,
        _utc,
        _validate_credential_record_bindings,
        _validate_runtime_profile_catalog_candidate,
        _validate_runtime_profile_catalog_path,
        _validate_runtime_profile_index_candidate,
        _validate_runtime_profile_index_path,
    )
except ModuleNotFoundError:  # Portable runtime without a repository package root.
    from vasp_submission_output_models import VaspSubmissionBootstrapError
    from vasp_submission_runtime_models import (
        _CATALOG_AUTHORITY_ID,
        _CREDENTIAL_RECORD_VERSION,
        _RUNTIME_PROFILE_INDEX_VERSION,
        _S3_SERVICE_POLICY_ACTIONS,
        RUNTIME_PROFILE_CATALOG_FILENAME,
        RUNTIME_PROFILE_INDEX_FILENAME,
        ProtectedS3ServiceCredentialRecord,
        SignedVaspSubmissionRuntimeConfig,
        SignedVaspSubmissionRuntimeProfileCatalog,
        SignedVaspSubmissionRuntimeProfileIndex,
        SignedVaspSubmissionRuntimeProfileRecord,
        VaspSubmissionRuntimeProfile,
        VaspSubmissionRuntimeSettings,
        _canonical_json_bytes,
        _decode_base64,
        _json_sha256,
        _reject_reparse_components,
        _require_within,
        _settings_bytes,
        _utc,
        _validate_credential_record_bindings,
        _validate_runtime_profile_catalog_candidate,
        _validate_runtime_profile_catalog_path,
        _validate_runtime_profile_index_candidate,
        _validate_runtime_profile_index_path,
    )

from chem_compute_core import (
    DomainRef,
    MonotonicCheckpointAppendRequest,
    MonotonicCheckpointAppendStatus,
    MonotonicCheckpointStorePort,
    ObjectStoreProfile,
)
from chem_compute_ops import MonotonicCheckpointAuthorityError
from chem_compute_vasp import VaspSubmissionLocatorRequest

_RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS = 10.0


_RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK = threading.Lock()


def issue_signed_runtime_config(
    settings: VaspSubmissionRuntimeSettings,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeConfig:
    values = {
        "settings": settings,
        "settings_sha256": sha256(_settings_bytes(settings)).hexdigest(),
        "key_id": identity.key_id,
        "issuer_authority_ref": identity.authority_ref,
        "identity_record_sha256": identity.identity_record_sha256,
    }
    unsigned = SignedVaspSubmissionRuntimeConfig(**values, signature_b64="pending")
    return unsigned.model_copy(update={"signature_b64": identity.sign(unsigned.signing_bytes())})


def issue_protected_s3_service_credentials(
    *,
    profile: ObjectStoreProfile,
    access_key: str,
    secret_key: str,
    policy_sha256: str,
    protector: PrivateKeyProtector,
    created_at: datetime,
    session_token: str | None = None,
) -> ProtectedS3ServiceCredentialRecord:
    access_ref = profile.access_key_secret_ref
    secret_ref = profile.secret_key_secret_ref
    session_ref = profile.session_token_secret_ref
    if access_ref is None or secret_ref is None:
        raise ValueError("S3 service credential profile is missing secret refs")
    if not access_key or not secret_key:
        raise ValueError("S3 service credentials must not be empty")
    if (session_ref is None) != (session_token is None):
        raise ValueError("S3 service session-token binding mismatch")
    values = {
        "access_key": access_key,
        "secret_key": secret_key,
        "session_token": session_token,
    }
    protected = protector.protect(_canonical_json_bytes(values))
    record_values = {
        "profile_sha256": _json_sha256(profile.model_dump(mode="json")),
        "access_key_secret_id": access_ref.secret_id,
        "access_key_env_var": access_ref.env_var,
        "secret_key_secret_id": secret_ref.secret_id,
        "secret_key_env_var": secret_ref.env_var,
        "session_token_secret_id": session_ref.secret_id if session_ref else None,
        "session_token_env_var": session_ref.env_var if session_ref else None,
        "protected_credentials_b64": base64.b64encode(protected).decode("ascii"),
        "policy_sha256": policy_sha256.lower(),
        "allowed_actions": _S3_SERVICE_POLICY_ACTIONS,
        "created_at": _utc(created_at),
    }
    provisional = ProtectedS3ServiceCredentialRecord.model_construct(
        schema_version=_CREDENTIAL_RECORD_VERSION,
        **record_values,
        record_sha256="0" * 64,
    )
    payload = provisional.model_dump(mode="json", exclude={"record_sha256"})
    return ProtectedS3ServiceCredentialRecord(
        **record_values,
        record_sha256=_json_sha256(payload),
    )


def write_protected_s3_service_credentials(
    path: Path,
    record: ProtectedS3ServiceCredentialRecord,
) -> None:
    target = path.resolve(strict=False)
    data = _canonical_json_bytes(record.model_dump(mode="json")) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except Exception:
        target.unlink(missing_ok=True)
        raise


def load_protected_s3_service_credentials(
    path: Path,
    *,
    profile: ObjectStoreProfile,
    expected_file_sha256: str,
    expected_policy_sha256: str,
    protector: PrivateKeyProtector,
) -> Callable[[SecretRef], str | None]:
    try:
        raw = path.read_bytes()
        if sha256(raw).hexdigest() != expected_file_sha256.lower():
            raise ValueError("S3 credential file hash mismatch")
        record = ProtectedS3ServiceCredentialRecord.model_validate_json(raw)
        if raw != _canonical_json_bytes(record.model_dump(mode="json")) + b"\n":
            raise ValueError("S3 credential record is not canonical")
        _validate_credential_record_bindings(
            record,
            profile=profile,
            expected_policy_sha256=expected_policy_sha256,
        )
        protected = _decode_base64(record.protected_credentials_b64, "protected credentials")
        values = json.loads(protector.unprotect(protected))
        if set(values) != {"access_key", "secret_key", "session_token"}:
            raise ValueError("S3 credential payload shape mismatch")
        if not isinstance(values["access_key"], str) or not values["access_key"]:
            raise ValueError("S3 access key is invalid")
        if not isinstance(values["secret_key"], str) or not values["secret_key"]:
            raise ValueError("S3 secret key is invalid")
        session_token = values["session_token"]
        if session_token is not None and (not isinstance(session_token, str) or not session_token):
            raise ValueError("S3 session token is invalid")
    except (
        OSError,
        TypeError,
        UnicodeDecodeError,
        json.JSONDecodeError,
        ValidationError,
        ValueError,
    ) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_object_store_credentials_invalid"
        ) from exc

    resolved = {
        record.access_key_secret_id: (record.access_key_env_var, values["access_key"]),
        record.secret_key_secret_id: (record.secret_key_env_var, values["secret_key"]),
    }
    if record.session_token_secret_id is not None:
        resolved[record.session_token_secret_id] = (
            record.session_token_env_var or "",
            values["session_token"],
        )

    def resolve(ref: SecretRef) -> str | None:
        binding = resolved.get(ref.secret_id)
        if binding is None or binding[0] != ref.env_var:
            return None
        value = binding[1]
        return value if isinstance(value, str) else None

    return resolve


def write_signed_runtime_config(
    path: Path,
    document: SignedVaspSubmissionRuntimeConfig,
    *,
    replace: bool = False,
) -> None:
    target = path.resolve(strict=False)
    data = _canonical_json_bytes(document.model_dump(mode="json")) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    if not replace:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        return
    temporary = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def load_signed_runtime_config(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeConfig:
    try:
        raw = path.read_bytes()
        document = SignedVaspSubmissionRuntimeConfig.model_validate_json(raw)
    except FileNotFoundError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_missing") from exc
    except (OSError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_invalid") from exc
    if (
        document.key_id != identity.key_id
        or document.issuer_authority_ref != identity.authority_ref
        or document.identity_record_sha256 != identity.identity_record_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_identity_mismatch")
    if not identity.verify(document.signing_bytes(), document.signature_b64):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_signature_invalid")
    if _canonical_json_bytes(document.model_dump(mode="json")) + b"\n" != raw:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_config_noncanonical")
    return document


def issue_signed_runtime_profile_index(
    *,
    project_root: Path,
    profiles: tuple[VaspSubmissionRuntimeProfile, ...],
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileIndex:
    """Issue one signed index covering all request-specific runtime profiles."""

    root_input = Path(project_root)
    _reject_reparse_components(root_input, "runtime profile index root")
    root = root_input.resolve(strict=False)
    checked_profiles = tuple(
        VaspSubmissionRuntimeProfile.model_validate(
            profile.model_dump(mode="python")
            if isinstance(profile, VaspSubmissionRuntimeProfile)
            else profile
        )
        for profile in profiles
    )
    if not checked_profiles:
        raise ValueError("VASP submission runtime profile index must not be empty")
    if any(profile.project_root.resolve(strict=False) != root for profile in checked_profiles):
        raise ValueError("runtime profile project roots must match index root")
    profiles_sha256 = _json_sha256(
        [profile.model_dump(mode="json") for profile in checked_profiles]
    )
    values = {
        "schema_version": _RUNTIME_PROFILE_INDEX_VERSION,
        "project_root": root,
        "profiles": checked_profiles,
        "profiles_sha256": profiles_sha256,
        "key_id": identity.key_id,
        "issuer_authority_ref": identity.authority_ref,
        "identity_record_sha256": identity.identity_record_sha256,
    }
    unsigned = SignedVaspSubmissionRuntimeProfileIndex.model_construct(
        **values,
        signature_b64="pending",
    )
    return SignedVaspSubmissionRuntimeProfileIndex.model_validate(
        {
            **values,
            "signature_b64": identity.sign(unsigned.signing_bytes()),
        }
    )


def write_signed_runtime_profile_index(
    path: Path,
    document: SignedVaspSubmissionRuntimeProfileIndex,
) -> None:
    try:
        checked = SignedVaspSubmissionRuntimeProfileIndex.model_validate(
            document.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_invalid") from exc
    try:
        target = _runtime_profile_index_path(checked.project_root)
        _validate_runtime_profile_index_path(path, expected=target)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_path_invalid"
        ) from exc
    data = _canonical_json_bytes(checked.model_dump(mode="json")) + b"\n"
    target.parent.mkdir(parents=True, exist_ok=True)
    _reject_reparse_components(target, "runtime profile index")
    descriptor: int | None = None
    created = False
    try:
        descriptor = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        created = True
        with os.fdopen(descriptor, "wb") as stream:
            descriptor = None
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
    except FileExistsError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_immutable"
        ) from exc
    except Exception:
        if descriptor is not None:
            os.close(descriptor)
        if created:
            target.unlink(missing_ok=True)
        raise


def issue_signed_runtime_profile_record(
    *,
    profile: VaspSubmissionRuntimeProfile,
    identity: Ed25519SigningIdentity,
    sequence: int,
    previous_record_sha256: str | None,
) -> SignedVaspSubmissionRuntimeProfileRecord:
    """Issue one individually signed record for the append-only catalog."""

    return SignedVaspSubmissionRuntimeProfileRecord.issue(
        profile=profile,
        identity=identity,
        sequence=sequence,
        previous_record_sha256=previous_record_sha256,
    )


def append_signed_runtime_profile(
    path: Path,
    *,
    profile: VaspSubmissionRuntimeProfile,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileRecord:
    """Append one signed profile without replacing existing catalog bytes."""

    checked_profile = VaspSubmissionRuntimeProfile.model_validate(profile.model_dump(mode="python"))
    try:
        target = _runtime_profile_catalog_path(checked_profile.project_root)
        _validate_runtime_profile_catalog_path(path, expected=target)
        target.parent.mkdir(parents=True, exist_ok=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_path_invalid"
        ) from exc

    _reject_reparse_components(target, "runtime profile catalog")
    with _runtime_profile_catalog_lock(target):
        existing: SignedVaspSubmissionRuntimeProfileCatalog | None = None
        if target.exists():
            existing = load_signed_runtime_profile_catalog(target, identity)
            for record in existing.records:
                if record.profile.profile_sha256 == checked_profile.profile_sha256:
                    return record
                if (
                    record.profile.request_id == checked_profile.request_id
                    or record.profile.submission_ref == checked_profile.submission_ref
                    or record.profile.resolved_submission_ref
                    == checked_profile.resolved_submission_ref
                    or (record.profile.campaign_id, record.profile.task_key)
                    == (checked_profile.campaign_id, checked_profile.task_key)
                    or record.profile.remote_namespace == checked_profile.remote_namespace
                    or record.profile.object_namespace == checked_profile.object_namespace
                ):
                    raise VaspSubmissionBootstrapError(
                        "vasp_submission_runtime_profile_catalog_duplicate"
                    )

        sequence = (existing.records[-1].sequence + 1) if existing else 1
        previous = existing.records[-1].record_sha256 if existing else None
        record = issue_signed_runtime_profile_record(
            profile=checked_profile,
            identity=identity,
            sequence=sequence,
            previous_record_sha256=previous,
        )
        data = _canonical_json_bytes(record.model_dump(mode="json")) + b"\n"
        target_existed = target.exists()
        descriptor: int | None = None
        stream = None
        original_size = 0
        try:
            descriptor = os.open(
                target,
                os.O_WRONLY | os.O_CREAT | os.O_APPEND,
                0o600,
            )
            original_size = os.fstat(descriptor).st_size
            stream = os.fdopen(descriptor, "ab")
            descriptor = None
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        except Exception:
            try:
                if stream is not None:
                    if target_existed:
                        os.ftruncate(stream.fileno(), original_size)
                    stream.close()
                    stream = None
                elif descriptor is not None:
                    os.close(descriptor)
                    descriptor = None
                if not target_existed:
                    target.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        finally:
            if stream is not None:
                stream.close()
            if descriptor is not None:
                os.close(descriptor)

        return record


def load_signed_runtime_profile_catalog(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileCatalog:
    """Load and verify every record in the append-only profile catalog."""

    try:
        candidate = Path(path)
        _validate_runtime_profile_catalog_candidate(candidate)
        _reject_reparse_components(candidate, "runtime profile catalog")
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_path_invalid"
        ) from exc
    try:
        raw = candidate.read_bytes()
    except FileNotFoundError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_missing"
        ) from exc
    except OSError as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_invalid"
        ) from exc
    if not raw:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_catalog_invalid")

    records: list[SignedVaspSubmissionRuntimeProfileRecord] = []
    for line in raw.splitlines(keepends=True):
        if not line.endswith(b"\n") or not line.strip():
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_noncanonical"
            )
        try:
            record = SignedVaspSubmissionRuntimeProfileRecord.model_validate_json(line)
        except (TypeError, ValidationError, ValueError) as exc:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_invalid"
            ) from exc
        if _canonical_json_bytes(record.model_dump(mode="json")) + b"\n" != line:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_noncanonical"
            )
        if (
            record.key_id != identity.key_id
            or record.issuer_authority_ref != identity.authority_ref
            or record.identity_record_sha256 != identity.identity_record_sha256
        ):
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_identity_mismatch"
            )
        try:
            verified = identity.verify(record.signing_bytes(), record.signature_b64)
        except (AttributeError, TypeError, ValueError):
            verified = False
        if not verified:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_signature_invalid"
            )
        records.append(record)

    try:
        project_root = records[0].profile.project_root.resolve(strict=False)
        expected = _runtime_profile_catalog_path(project_root)
        _validate_runtime_profile_catalog_path(candidate, expected=expected)
        return SignedVaspSubmissionRuntimeProfileCatalog(
            project_root=project_root,
            records=tuple(records),
        )
    except (IndexError, OSError, RuntimeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_catalog_invalid"
        ) from exc


def load_signed_runtime_profile_index(
    path: Path,
    identity: Ed25519SigningIdentity,
) -> SignedVaspSubmissionRuntimeProfileIndex:
    try:
        candidate = Path(path)
        _validate_runtime_profile_index_candidate(candidate)
        _reject_reparse_components(candidate, "runtime profile index")
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_path_invalid"
        ) from exc
    try:
        raw = candidate.read_bytes()
        document = SignedVaspSubmissionRuntimeProfileIndex.model_validate_json(raw)
    except FileNotFoundError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_missing") from exc
    except (OSError, TypeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_invalid") from exc
    try:
        expected = _runtime_profile_index_path(document.project_root)
        _validate_runtime_profile_index_path(candidate, expected=expected)
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_path_invalid"
        ) from exc
    if (
        document.key_id != identity.key_id
        or document.issuer_authority_ref != identity.authority_ref
        or document.identity_record_sha256 != identity.identity_record_sha256
    ):
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_identity_mismatch"
        )
    if not identity.verify(document.signing_bytes(), document.signature_b64):
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_signature_invalid"
        )
    if _canonical_json_bytes(document.model_dump(mode="json")) + b"\n" != raw:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_index_noncanonical")
    return document


def _verify_runtime_profile_catalog_identity(
    catalog: SignedVaspSubmissionRuntimeProfileCatalog,
    identity: Ed25519SigningIdentity,
) -> None:
    for record in catalog.records:
        if (
            record.key_id != identity.key_id
            or record.issuer_authority_ref != identity.authority_ref
            or record.identity_record_sha256 != identity.identity_record_sha256
        ):
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_identity_mismatch"
            )
        try:
            verified = identity.verify(record.signing_bytes(), record.signature_b64)
        except (AttributeError, TypeError, ValueError):
            verified = False
        if not verified:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_runtime_profile_catalog_signature_invalid"
            )


def select_vasp_submission_runtime_profile(
    index: SignedVaspSubmissionRuntimeProfileIndex | SignedVaspSubmissionRuntimeProfileCatalog,
    *,
    identity: Ed25519SigningIdentity,
    request: VaspSubmissionLocatorRequest,
    project_root: Path,
    resolved_submission_ref: DomainRef,
    source_manifest_sha256: str,
    staged_manifest_sha256: str,
    remote_namespace: str,
    object_namespace: str,
    authorization_ref: DomainRef,
    authorization_sha256: str,
    runner_profile_ref: str,
    ticket_runner_profile_ref: str,
    campaign_id: str,
    task_key: str,
    authorization_expires_at: datetime,
    production_isolation_authority_ref: DomainRef,
    production_isolation_verifier_ref: DomainRef,
    production_isolation_enforcement_profile_ref: DomainRef,
    runtime_config_id: str,
    runtime_fingerprint_sha256: str,
    source_commit: str,
    install_manifest_sha256: str,
    now: datetime | None = None,
) -> VaspSubmissionRuntimeProfile:
    """Select one signed profile and verify every request/runtime binding."""

    try:
        checked_index: SignedVaspSubmissionRuntimeProfileIndex | None = None
        checked_catalog: SignedVaspSubmissionRuntimeProfileCatalog | None = None
        if isinstance(index, SignedVaspSubmissionRuntimeProfileCatalog):
            checked_catalog = SignedVaspSubmissionRuntimeProfileCatalog.model_validate(
                index.model_dump(mode="python")
            )
        else:
            checked_index = SignedVaspSubmissionRuntimeProfileIndex.model_validate(
                index.model_dump(mode="python")
            )
        checked_request = VaspSubmissionLocatorRequest.model_validate(
            request.model_dump(mode="python")
        )
    except (AttributeError, TypeError, ValidationError, ValueError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_invalid") from exc

    try:
        if checked_catalog is not None:
            _verify_runtime_profile_catalog_identity(checked_catalog, identity)
        else:
            assert checked_index is not None
            identity_matches = (
                checked_index.key_id == identity.key_id
                and checked_index.issuer_authority_ref == identity.authority_ref
                and checked_index.identity_record_sha256 == identity.identity_record_sha256
            )
            if not identity_matches:
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_runtime_profile_index_identity_mismatch"
                )
            if not identity.verify(checked_index.signing_bytes(), checked_index.signature_b64):
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_runtime_profile_index_signature_invalid"
                )
    except VaspSubmissionBootstrapError:
        raise
    except (AttributeError, TypeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_index_signature_invalid"
        ) from exc

    expected_root = Path(project_root).resolve(strict=False)
    profile_root = (
        checked_catalog.project_root if checked_catalog is not None else checked_index.project_root  # type: ignore[union-attr]
    )
    profiles = checked_catalog.profiles if checked_catalog is not None else checked_index.profiles  # type: ignore[union-attr]
    if profile_root.resolve(strict=False) != expected_root:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_project_binding_mismatch"
        )
    try:
        source = _canonical_source_locator(checked_request.submission_locator)
        _require_within(source, expected_root, "runtime profile request locator")
    except (OSError, RuntimeError, ValueError) as exc:
        raise VaspSubmissionBootstrapError(
            "vasp_submission_runtime_profile_project_binding_mismatch"
        ) from exc

    matches = tuple(
        profile for profile in profiles if profile.request_id == checked_request.request_id
    )
    if not matches:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_request_missing")
    if len(matches) != 1:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_duplicate_request")
    profile = matches[0]

    def require(condition: bool, blocker: str) -> None:
        if not condition:
            raise VaspSubmissionBootstrapError(
                f"vasp_submission_runtime_profile_{blocker}_mismatch"
            )

    require(profile.project_root.resolve(strict=False) == expected_root, "project")
    require(profile.request_locator.resolve(strict=False) == source, "locator")
    require(profile.submission_ref == checked_request.submission_ref, "ref")
    require(profile.resolved_submission_ref == resolved_submission_ref, "resolved_ref")
    require(profile.source_manifest_sha256 == source_manifest_sha256.lower(), "manifest")
    require(profile.staged_manifest_sha256 == staged_manifest_sha256.lower(), "staged_manifest")
    require(profile.remote_namespace == remote_namespace, "namespace")
    require(profile.object_namespace == object_namespace, "object_namespace")
    require(profile.authorization_ref == authorization_ref, "authorization")
    require(profile.authorization_sha256 == authorization_sha256.lower(), "authorization_hash")
    require(profile.runner_profile_ref == runner_profile_ref, "runner")
    require(profile.ticket_runner_profile_ref == ticket_runner_profile_ref, "ticket_runner")
    require(profile.campaign_id == campaign_id, "campaign")
    require(profile.task_key == task_key, "task")
    require(
        _utc(profile.authorization_expires_at) == _utc(authorization_expires_at),
        "authorization_expiry",
    )
    require(
        profile.production_isolation_authority_ref == production_isolation_authority_ref,
        "production_isolation_authority",
    )
    require(
        profile.production_isolation_verifier_ref == production_isolation_verifier_ref,
        "production_isolation_verifier",
    )
    require(
        profile.production_isolation_enforcement_profile_ref
        == production_isolation_enforcement_profile_ref,
        "production_isolation_enforcement",
    )
    require(profile.runtime_config_id == runtime_config_id, "runtime_config")
    require(
        profile.runtime_fingerprint_sha256 == runtime_fingerprint_sha256.lower(),
        "runtime_fingerprint",
    )
    require(profile.source_commit == source_commit.lower(), "source_commit")
    require(
        profile.install_manifest_sha256 == install_manifest_sha256.lower(),
        "install_manifest",
    )
    try:
        current = _utc(now or datetime.now(UTC))
    except ValueError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_time_invalid") from exc
    if current < _utc(profile.issued_at):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_not_yet_valid")
    if current >= _utc(profile.valid_until) or current >= _utc(profile.authorization_expires_at):
        raise VaspSubmissionBootstrapError("vasp_submission_runtime_profile_expired")
    return profile


def _runtime_profile_catalog_partition_key(project_root: Path) -> str:
    root = Path(project_root).resolve(strict=False)
    return sha256(_canonical_json_bytes({"project_root": str(root)})).hexdigest()


def _verify_runtime_profile_catalog_authority(
    catalog: SignedVaspSubmissionRuntimeProfileCatalog,
    store: MonotonicCheckpointStorePort,
) -> None:
    partition_key = _runtime_profile_catalog_partition_key(catalog.project_root)
    try:
        latest = store.read_latest_for_partition(_CATALOG_AUTHORITY_ID, partition_key)
        authority_head = store.read_latest(_CATALOG_AUTHORITY_ID)
    except MonotonicCheckpointAuthorityError as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_unavailable") from exc
    last_record = catalog.records[-1]
    if (
        latest is None
        or authority_head is None
        or latest.partition_sequence != last_record.sequence
        or latest.partition_record_sha256 != last_record.record_sha256
        or latest.sequence > authority_head.sequence
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_mismatch")


def _advance_runtime_profile_catalog_authority(
    store: MonotonicCheckpointStorePort,
    *,
    partition_head: object | None,
    partition_key: str,
    record: SignedVaspSubmissionRuntimeProfileRecord,
) -> None:
    expected_partition_sequence = 0 if partition_head is None else partition_head.partition_sequence
    expected_partition_sha256 = (
        None if partition_head is None else partition_head.partition_record_sha256
    )
    if (
        record.sequence != expected_partition_sequence + 1
        or record.previous_record_sha256 != expected_partition_sha256
    ):
        raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_mismatch")

    for _attempt in range(3):
        try:
            latest = store.read_latest(_CATALOG_AUTHORITY_ID)
            current_partition = store.read_latest_for_partition(
                _CATALOG_AUTHORITY_ID,
                partition_key,
            )
            if current_partition is not None and (
                current_partition.partition_sequence == record.sequence
                and current_partition.partition_record_sha256 == record.record_sha256
            ):
                return
            if not _partition_head_matches(
                current_partition,
                expected_partition_sequence,
                expected_partition_sha256,
            ):
                raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_conflict")
            request = MonotonicCheckpointAppendRequest(
                authority_id=_CATALOG_AUTHORITY_ID,
                expected_sequence=0 if latest is None else latest.sequence,
                expected_record_sha256=None if latest is None else latest.record_sha256,
                partition_key=partition_key,
                expected_partition_sequence=expected_partition_sequence,
                expected_partition_record_sha256=expected_partition_sha256,
                next_partition_record_sha256=record.record_sha256,
            )
            receipt = store.append(request)
        except MonotonicCheckpointAuthorityError as exc:
            raise VaspSubmissionBootstrapError(
                "vasp_submission_catalog_authority_unavailable"
            ) from exc
        if receipt.status is MonotonicCheckpointAppendStatus.CONFLICT:
            if "authority_sequence_conflict" in receipt.blockers:
                continue
            raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_conflict")
        if (
            receipt.latest is None
            or receipt.latest.partition_key != partition_key
            or receipt.latest.partition_sequence != record.sequence
            or receipt.latest.partition_record_sha256 != record.record_sha256
        ):
            raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_mismatch")
        return
    raise VaspSubmissionBootstrapError("vasp_submission_catalog_authority_conflict")


def _partition_head_matches(
    current: object | None,
    sequence: int,
    record_sha256: str | None,
) -> bool:
    current_sequence = 0 if current is None else current.partition_sequence
    current_sha256 = None if current is None else current.partition_record_sha256
    return (current_sequence, current_sha256) == (sequence, record_sha256)


def _canonical_source_locator(value: str) -> Path:
    path = Path(value)
    if not path.is_absolute() or path.is_symlink():
        raise VaspSubmissionBootstrapError("vasp_submission_locator_invalid")
    try:
        resolved = path.resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise VaspSubmissionBootstrapError("vasp_submission_locator_invalid") from exc
    if not resolved.is_dir():
        raise VaspSubmissionBootstrapError("vasp_submission_locator_invalid")
    return resolved


def _runtime_profile_index_path(project_root: Path) -> Path:
    root = Path(project_root)
    if not root.is_absolute():
        raise ValueError("runtime profile project root must be absolute")
    _reject_reparse_components(root, "runtime profile project root")
    canonical_root = root.resolve(strict=False)
    _reject_reparse_components(canonical_root, "runtime profile project root")
    target = canonical_root / RUNTIME_PROFILE_INDEX_FILENAME
    _validate_runtime_profile_index_candidate(target)
    return target


def _runtime_profile_catalog_path(project_root: Path) -> Path:
    root = Path(project_root)
    if not root.is_absolute():
        raise ValueError("runtime profile project root must be absolute")
    _reject_reparse_components(root, "runtime profile project root")
    canonical_root = root.resolve(strict=False)
    _reject_reparse_components(canonical_root, "runtime profile project root")
    target = canonical_root / RUNTIME_PROFILE_CATALOG_FILENAME
    _validate_runtime_profile_catalog_candidate(target)
    return target


@contextmanager
def _runtime_profile_catalog_lock(path: Path) -> Iterator[None]:
    lock_path = Path(path).with_name(f".{Path(path).name}.lock")
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    _reject_reparse_components(lock_path, "runtime profile catalog lock")
    deadline = time.monotonic() + _RUNTIME_PROFILE_CATALOG_LOCK_TIMEOUT_SECONDS
    _ensure_runtime_profile_catalog_lock_file(lock_path, deadline=deadline)
    while True:
        try:
            descriptor = os.open(lock_path, os.O_RDWR)
            break
        except PermissionError as exc:
            if time.monotonic() >= deadline:
                raise VaspSubmissionBootstrapError(
                    "vasp_submission_runtime_profile_catalog_lock_timeout"
                ) from exc
            time.sleep(0.01)
    acquired = False
    try:
        os.lseek(descriptor, 0, os.SEEK_SET)
        if os.name == "nt":
            import msvcrt

            while True:
                try:
                    msvcrt.locking(descriptor, msvcrt.LK_NBLCK, 1)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise VaspSubmissionBootstrapError(
                            "vasp_submission_runtime_profile_catalog_lock_timeout"
                        ) from exc
                    time.sleep(0.01)
        else:
            import fcntl

            while True:
                try:
                    fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError as exc:
                    if time.monotonic() >= deadline:
                        raise VaspSubmissionBootstrapError(
                            "vasp_submission_runtime_profile_catalog_lock_timeout"
                        ) from exc
                    time.sleep(0.01)
        acquired = True
        yield
    finally:
        if acquired:
            try:
                if os.name == "nt":
                    import msvcrt

                    os.lseek(descriptor, 0, os.SEEK_SET)
                    msvcrt.locking(descriptor, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(descriptor, fcntl.LOCK_UN)
            finally:
                os.close(descriptor)
        else:
            os.close(descriptor)


def _ensure_runtime_profile_catalog_lock_file(lock_path: Path, *, deadline: float) -> None:
    """Publish a one-byte lock file before any process attempts to lock it."""

    with _RUNTIME_PROFILE_CATALOG_INITIALIZATION_LOCK:
        while True:
            try:
                descriptor = os.open(
                    lock_path,
                    os.O_RDWR | os.O_CREAT | os.O_EXCL,
                    0o600,
                )
            except FileExistsError:
                try:
                    descriptor = os.open(lock_path, os.O_RDWR)
                except PermissionError as exc:
                    if time.monotonic() >= deadline:
                        raise VaspSubmissionBootstrapError(
                            "vasp_submission_runtime_profile_catalog_lock_timeout"
                        ) from exc
                    time.sleep(0.01)
                    continue
                try:
                    if os.fstat(descriptor).st_size > 0:
                        return
                finally:
                    os.close(descriptor)
                if time.monotonic() >= deadline:
                    raise VaspSubmissionBootstrapError(
                        "vasp_submission_runtime_profile_catalog_lock_timeout"
                    ) from None
                time.sleep(0.01)
                continue
            try:
                os.write(descriptor, b"\0")
                os.fsync(descriptor)
                return
            except Exception:
                os.close(descriptor)
                descriptor = -1
                lock_path.unlink(missing_ok=True)
                raise
            finally:
                if descriptor >= 0:
                    os.close(descriptor)
