from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path, PurePosixPath

from chem_compute_core.contracts import ArtifactReceipt, GateResult
from pydantic import ValidationError

from chem_compute_core import (
    ARTIFACT_STORE_CONTRACT_VERSION,
    ArtifactStoreIntegrityError,
    ArtifactStoreNotFoundError,
    ObjectStoreArtifactMetadata,
    ObjectStoreBackend,
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
    ObjectStoreWriteReceipt,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    build_denied_object_store_write_receipt,
    evaluate_object_store_write_admission,
)


class LocalArtifactStoreAdapter:
    contract_version = ARTIFACT_STORE_CONTRACT_VERSION

    def __init__(self, profile: ObjectStoreProfile) -> None:
        if profile.backend != ObjectStoreBackend.LOCAL_FILE:
            raise ValueError("local artifact-store adapter requires a local_file profile")
        if not profile.local_only or profile.shared_infrastructure_allowed:
            raise ValueError("local artifact-store adapter cannot use shared infrastructure")
        self.profile = profile
        self.profile_id = profile.profile_id

    def write(self, request: ObjectStoreWriteRequest) -> ObjectStoreWriteReceipt:
        admission = evaluate_object_store_write_admission(
            request,
            adapter_profile=self.profile,
        )
        if not admission.allowed:
            return build_denied_object_store_write_receipt(request, admission)

        object_path, manifest_path = self._object_paths(
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=admission.content_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
        )
        object_uri = _file_uri(object_path)
        existing_metadata = _load_existing_metadata_for_write(
            object_path=object_path,
            manifest_path=manifest_path,
            request=request,
            content_sha256=admission.content_sha256,
        )
        if existing_metadata is not None:
            return _stored_write_receipt(
                metadata=existing_metadata,
                manifest_path=manifest_path,
                authorization_gate=admission.authorization_gate,
            )

        metadata = ObjectStoreArtifactMetadata(
            profile_id=self.profile_id,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            object_uri=object_uri,
            content_sha256=admission.content_sha256,
            byte_size=len(request.content),
            media_type=request.media_type,
            role=request.role,
            producer_ref=request.producer_ref,
            producing_run_id=request.producing_run_id,
            authorization_receipt_ref=admission.authorization_receipt_ref,
            idempotency_key=request.idempotency_key,
        )
        manifest_bytes = _canonical_manifest_bytes(metadata)
        manifest_sha256 = sha256(manifest_bytes).hexdigest()

        _verify_existing_pair(
            object_path=object_path,
            manifest_path=manifest_path,
            expected_content=request.content,
            expected_manifest=manifest_bytes,
        )
        if not object_path.exists():
            object_path.parent.mkdir(parents=True, exist_ok=True)
            object_created = _install_immutable_file(object_path, request.content)
            try:
                _install_immutable_file(manifest_path, manifest_bytes)
            except Exception:
                if object_created:
                    object_path.unlink(missing_ok=True)
                raise
            _verify_existing_pair(
                object_path=object_path,
                manifest_path=manifest_path,
                expected_content=request.content,
                expected_manifest=manifest_bytes,
            )

        return _stored_write_receipt(
            metadata=metadata,
            manifest_path=manifest_path,
            authorization_gate=admission.authorization_gate,
            manifest_sha256=manifest_sha256,
        )

    def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt:
        if request.profile != self.profile:
            raise ArtifactStoreIntegrityError("artifact-store adapter profile mismatch")
        object_path, manifest_path = self._object_paths(
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=request.expected_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
        )
        if not object_path.is_file() or not manifest_path.is_file():
            raise ArtifactStoreNotFoundError(f"artifact object is missing: {request.object_key}")

        content = object_path.read_bytes()
        actual_content_sha256 = sha256(content).hexdigest()
        if actual_content_sha256 != request.expected_sha256:
            raise ArtifactStoreIntegrityError("artifact content hash mismatch")

        manifest_bytes = manifest_path.read_bytes()
        actual_manifest_sha256 = sha256(manifest_bytes).hexdigest()
        if actual_manifest_sha256 != request.expected_manifest_sha256:
            raise ArtifactStoreIntegrityError("artifact manifest hash mismatch")
        try:
            metadata = ObjectStoreArtifactMetadata.model_validate_json(manifest_bytes)
        except (ValidationError, ValueError, json.JSONDecodeError) as exc:
            raise ArtifactStoreIntegrityError("artifact metadata manifest is invalid") from exc
        _validate_metadata(
            metadata,
            request=request,
            object_path=object_path,
            content_size=len(content),
        )

        artifact_receipt = _artifact_receipt(metadata)
        return ObjectStoreReadReceipt(
            profile_id=self.profile_id,
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            object_uri=metadata.object_uri,
            manifest_uri=_file_uri(manifest_path),
            content_sha256=actual_content_sha256,
            manifest_sha256=actual_manifest_sha256,
            content=content,
            media_type=metadata.media_type,
            role=metadata.role,
            producer_ref=metadata.producer_ref,
            producing_run_id=metadata.producing_run_id,
            authorization_receipt_ref=metadata.authorization_receipt_ref,
            artifact_receipt=artifact_receipt,
        )

    def _object_paths(
        self,
        *,
        namespace_id: str,
        object_key: str,
        content_sha256: str,
        allowed_prefixes: tuple[str, ...],
        denied_prefixes: tuple[str, ...],
        path_validator: Callable[[Path], object] | None = None,
    ) -> tuple[Path, Path]:
        if object_key.startswith("/") or "\\" in object_key or _has_unsafe_path_parts(object_key):
            raise ArtifactStoreIntegrityError("unsafe artifact object key")
        if not any(object_key.startswith(prefix) for prefix in allowed_prefixes):
            raise ArtifactStoreIntegrityError("artifact object key prefix is not allowed")
        if any(object_key.startswith(prefix) for prefix in denied_prefixes):
            raise ArtifactStoreIntegrityError("artifact object key prefix is denied")

        declared_base = Path(self.profile.base_uri.removeprefix("file://"))
        base_path = declared_base.resolve(strict=False)
        relative_path = (
            Path(namespace_id)
            / "sha256"
            / content_sha256[:2]
            / content_sha256
            / Path(*PurePosixPath(object_key).parts)
        )
        if path_validator is not None:
            declared_object = declared_base / relative_path
            for path in (
                declared_base,
                declared_object,
                declared_object.with_name(f"{declared_object.name}.metadata.json"),
            ):
                path_validator(path)
        object_path = (base_path / relative_path).resolve(strict=False)
        try:
            object_path.relative_to(base_path)
        except ValueError as exc:
            raise ArtifactStoreIntegrityError("artifact object path escapes profile root") from exc
        manifest_path = object_path.with_name(f"{object_path.name}.metadata.json")
        return object_path, manifest_path


def _canonical_manifest_bytes(metadata: ObjectStoreArtifactMetadata) -> bytes:
    payload = json.dumps(
        metadata.model_dump(mode="json", exclude_none=True),
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )
    return f"{payload}\n".encode()


def _load_existing_metadata_for_write(
    *,
    object_path: Path,
    manifest_path: Path,
    request: ObjectStoreWriteRequest,
    content_sha256: str,
) -> ObjectStoreArtifactMetadata | None:
    object_exists = object_path.exists()
    manifest_exists = manifest_path.exists()
    if object_exists != manifest_exists:
        raise ArtifactStoreIntegrityError("artifact object and manifest are incomplete")
    if not object_exists:
        return None
    content = object_path.read_bytes()
    if content != request.content or sha256(content).hexdigest() != content_sha256:
        raise ArtifactStoreIntegrityError("immutable object content mismatch")
    manifest_bytes = manifest_path.read_bytes()
    if request.expected_existing_manifest_sha256 is None:
        raise ArtifactStoreIntegrityError(
            "existing artifact retry requires the prior manifest hash"
        )
    if sha256(manifest_bytes).hexdigest() != request.expected_existing_manifest_sha256:
        raise ArtifactStoreIntegrityError("existing artifact manifest hash mismatch")
    try:
        metadata = ObjectStoreArtifactMetadata.model_validate_json(manifest_bytes)
    except (ValidationError, ValueError, json.JSONDecodeError) as exc:
        raise ArtifactStoreIntegrityError("artifact metadata manifest is invalid") from exc
    if manifest_bytes != _canonical_manifest_bytes(metadata):
        raise ArtifactStoreIntegrityError("artifact metadata manifest is not canonical")
    expected = {
        "contract_version": ARTIFACT_STORE_CONTRACT_VERSION,
        "profile_id": request.profile.profile_id,
        "namespace_id": request.namespace_policy.namespace_id,
        "object_key": request.object_key,
        "content_sha256": content_sha256,
        "byte_size": len(request.content),
        "media_type": request.media_type,
        "role": str(request.role),
        "producer_ref": request.producer_ref,
        "producing_run_id": request.producing_run_id,
        "idempotency_key": request.idempotency_key,
    }
    actual = {
        "contract_version": metadata.contract_version,
        "profile_id": metadata.profile_id,
        "namespace_id": metadata.namespace_id,
        "object_key": metadata.object_key,
        "content_sha256": metadata.content_sha256,
        "byte_size": metadata.byte_size,
        "media_type": metadata.media_type,
        "role": str(metadata.role),
        "producer_ref": metadata.producer_ref,
        "producing_run_id": metadata.producing_run_id,
        "idempotency_key": metadata.idempotency_key,
    }
    if actual != expected or not _metadata_uri_matches(metadata.object_uri, object_path):
        raise ArtifactStoreIntegrityError("immutable manifest mismatch")
    return metadata


def _stored_write_receipt(
    *,
    metadata: ObjectStoreArtifactMetadata,
    manifest_path: Path,
    authorization_gate: GateResult,
    manifest_sha256: str | None = None,
) -> ObjectStoreWriteReceipt:
    verified_manifest_sha256 = manifest_sha256 or sha256(manifest_path.read_bytes()).hexdigest()
    return ObjectStoreWriteReceipt(
        status=ObjectStoreWriteStatus.STORED,
        profile_id=metadata.profile_id,
        namespace_id=metadata.namespace_id,
        object_key=metadata.object_key,
        object_uri=metadata.object_uri,
        manifest_uri=_file_uri(manifest_path),
        manifest_sha256=verified_manifest_sha256,
        content_sha256=metadata.content_sha256,
        byte_size=metadata.byte_size,
        producer_ref=metadata.producer_ref,
        artifact_receipt=_artifact_receipt(metadata),
        authorization_gate=authorization_gate,
        authorization_receipt_ref=metadata.authorization_receipt_ref,
    )


def _verify_existing_pair(
    *,
    object_path: Path,
    manifest_path: Path,
    expected_content: bytes,
    expected_manifest: bytes,
) -> None:
    object_exists = object_path.exists()
    manifest_exists = manifest_path.exists()
    if object_exists != manifest_exists:
        raise ArtifactStoreIntegrityError("artifact object and manifest are incomplete")
    if not object_exists:
        return
    if object_path.read_bytes() != expected_content:
        raise ArtifactStoreIntegrityError("immutable object content mismatch")
    if manifest_path.read_bytes() != expected_manifest:
        raise ArtifactStoreIntegrityError("immutable manifest mismatch")


def _install_immutable_file(path: Path, content: bytes) -> bool:
    file_descriptor, temporary_name = tempfile.mkstemp(
        dir=path.parent,
        prefix=f".{path.name}.",
        suffix=".tmp",
    )
    temporary_path = Path(temporary_name)
    try:
        with os.fdopen(file_descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        try:
            if os.name == "nt":
                os.rename(temporary_path, path)
            else:
                os.link(temporary_path, path)
        except FileExistsError:
            return False
        return True
    finally:
        temporary_path.unlink(missing_ok=True)


def _validate_metadata(
    metadata: ObjectStoreArtifactMetadata,
    *,
    request: ObjectStoreReadRequest,
    object_path: Path,
    content_size: int,
) -> None:
    expected = {
        "contract_version": ARTIFACT_STORE_CONTRACT_VERSION,
        "profile_id": request.profile.profile_id,
        "namespace_id": request.namespace_policy.namespace_id,
        "object_key": request.object_key,
        "content_sha256": request.expected_sha256,
        "byte_size": content_size,
    }
    actual = {
        "contract_version": metadata.contract_version,
        "profile_id": metadata.profile_id,
        "namespace_id": metadata.namespace_id,
        "object_key": metadata.object_key,
        "content_sha256": metadata.content_sha256,
        "byte_size": metadata.byte_size,
    }
    if actual != expected or not _metadata_uri_matches(metadata.object_uri, object_path):
        raise ArtifactStoreIntegrityError("artifact metadata does not match object")


def _artifact_receipt(metadata: ObjectStoreArtifactMetadata) -> ArtifactReceipt:
    return ArtifactReceipt(
        artifact_id=f"artifact.sha256.{metadata.content_sha256}",
        uri=metadata.object_uri,
        sha256=metadata.content_sha256,
        byte_size=metadata.byte_size,
        media_type=metadata.media_type,
        role=metadata.role,
        producer_ref=metadata.producer_ref,
        producing_run_id=metadata.producing_run_id,
    )


def _file_uri(path: Path) -> str:
    return path.as_uri()


def _metadata_uri_matches(reference: str, path: Path) -> bool:
    # Historical v1 manifests stored the literal path after file://. Only the
    # exact original spelling for this hash-bound object may survive recovery;
    # never decode another URI, rewrite the manifest, or change its identity.
    return reference in {_file_uri(path), f"file://{path}"}


def _has_unsafe_path_parts(path: str) -> bool:
    return any(part in {"", ".", ".."} for part in PurePosixPath(path).parts)
