"""Source-bound derived field cache, separate from text Contents and task authority."""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from chem_compute_core.project_scientific import ScientificEditError

from ._file_lock import project_file_lock
from .project_file_store import ProjectFileError, ProjectFileStore, _safe_mkdir

_OPTIONS = {"engine", "component", "max_points", "resolution"}


class ProjectFieldStore:
    def __init__(self, files: ProjectFileStore, registry: Any) -> None:
        self.files = files
        self.registry = registry
        self.directory = files.evidence_root / "project-fields" / files.project_identity
        _safe_mkdir(self.directory)

    def read(self, path: str, request: Mapping[str, Any]) -> dict[str, Any]:
        # Cache keys include the complete source stat identity and selected
        # sampling options. Grid values are never written inside the project.
        options = {key: value for key, value in request.items() if key in _OPTIONS}
        expected = request.get("expected_source_sha256")
        with self.files.open_binary(path) as stream:
            info = os.fstat(stream.fileno())
            signature = [info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns]
            key = hashlib.sha256(
                json.dumps([path, signature, options], sort_keys=True).encode()
            ).hexdigest()
            cached = self.directory / (key + ".json")
            with project_file_lock(self.directory / key):
                if cached.is_symlink():
                    raise ProjectFileError("field_cache_symlink")
                if cached.is_file():
                    result = json.loads(cached.read_text(encoding="utf-8"))
                    hit = True
                else:
                    try:
                        result = self.registry.read_field(path, stream, **options)
                    except ScientificEditError as exc:
                        raise ProjectFileError(
                            exc.code, status_code=422,
                            details={"blockers": exc.blockers, **getattr(exc, "details", {})},
                        ) from exc
                    # Verify the source before making its derived cache visible.
                    after = os.fstat(stream.fileno())
                    if signature != [after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns]:
                        raise ProjectFileError("external_file_changed_during_read", status_code=409)
                    if expected and result["source_sha256"] != expected:
                        raise ProjectFileError("field_source_revision_conflict", status_code=409)
                    self._write_cache(cached, result)
                    hit = False
                if expected and result["source_sha256"] != expected:
                    raise ProjectFileError("field_source_revision_conflict", status_code=409)
        return {**result, "source_path": path, "cache": {"hit": hit, "key": key}}

    @staticmethod
    def _write_cache(path: Path, result: Mapping[str, Any]) -> None:
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w", dir=path.parent, prefix=".field-", encoding="utf-8", delete=False
            ) as handle:
                temporary = Path(handle.name)
                json.dump(result, handle, allow_nan=False, separators=(",", ":"))
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(temporary, path)
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
