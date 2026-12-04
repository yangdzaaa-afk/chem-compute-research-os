"""Request-scoped read-only delegation to the original local artifact store."""

from __future__ import annotations

from pathlib import Path
from typing import NoReturn

from chem_compute_core.engine_worker import worker_local_directory, worker_local_input
from chem_compute_core.object_store import (
    ObjectStoreProfile,
    ObjectStoreReadReceipt,
    ObjectStoreReadRequest,
)

from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter


class LocalWorkerArtifactReader:
    """Worker port with no write authority, CAS, manifest or lookup implementation."""

    def __init__(
        self,
        profile: ObjectStoreProfile,
        *,
        project_root: Path,
        artifact_read_root: Path | None = None,
    ) -> None:
        profile = ObjectStoreProfile.model_validate(profile.model_dump())
        self._delegate = LocalArtifactStoreAdapter(profile)
        self.profile_id = self._delegate.profile_id
        self.contract_version = self._delegate.contract_version
        self._project_root = project_root
        self._artifact_read_root = artifact_read_root
        # base_uri uses the existing profile's raw path convention, not object URI decoding.
        self._base_path = Path(profile.base_uri.removeprefix("file://"))
        worker_local_directory(
            self._base_path, project_root=project_root, artifact_read_root=artifact_read_root
        )

    def _validate_path(self, path: Path) -> None:
        if path == self._base_path:
            worker_local_directory(
                path,
                project_root=self._project_root,
                artifact_read_root=self._artifact_read_root,
            )
        else:
            worker_local_input(
                str(path),
                project_root=self._project_root,
                artifact_read_root=self._artifact_read_root,
            )

    def read(self, request: ObjectStoreReadRequest) -> ObjectStoreReadReceipt:
        request = ObjectStoreReadRequest.model_validate(request.model_dump())
        if request.profile != self._delegate.profile:
            raise ValueError("worker_artifact_profile_mismatch")
        self._delegate._object_paths(
            namespace_id=request.namespace_policy.namespace_id,
            object_key=request.object_key,
            content_sha256=request.expected_sha256,
            allowed_prefixes=request.namespace_policy.allowed_prefixes,
            denied_prefixes=request.namespace_policy.denied_prefixes,
            path_validator=self._validate_path,
        )
        return self._delegate.read(request)

    def write(self, request: object) -> NoReturn:
        raise ValueError("worker_artifact_read_only")
