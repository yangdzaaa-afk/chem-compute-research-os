"""Real project files, conditional saves and recoverable file revisions.

File bytes remain in the user's project.  Revision metadata uses the injected
task authority backend; recovery bytes and write intents live in its external
evidence directory.  The shared project lock serializes cooperating processes.
Raw external editors do not honor that lock, so observations and recovery bytes
are retained rather than claiming an operating-system compare-and-swap.
"""

from __future__ import annotations

import base64
import binascii
import builtins
import errno
import hashlib
import json
import mimetypes
import os
import stat
import tempfile
import uuid
from collections.abc import Callable, Iterable, Iterator, Mapping
from contextlib import contextmanager, suppress
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, cast

from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateStorePort,
    DurableStateWriteRequest,
    DurableStateWriteStatus,
)
from chem_compute_core.project_scientific import (
    ProjectScientificAdapter,
    ProjectScientificRegistry,
    ScientificEditError,
    same_geometry,
)

from chem_compute_ops._file_lock import project_file_lock
from chem_compute_ops.project_identity import directory_identity, directory_identity_matches

_SCHEMA = "chem_compute.ops.project_file_revisions.v1"
_MAX_FILE_BYTES = 16 * 1024 * 1024
_DIRECTORY_FLAGS = os.O_RDONLY | getattr(os, "O_DIRECTORY", 0) | getattr(os, "O_NOFOLLOW", 0)


class ProjectFileError(ValueError):
    def __init__(
        self,
        code: str,
        message: str | None = None,
        *,
        status_code: int = 400,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message or code)
        self.code = code
        self.status_code = status_code
        self.details = dict(details or {})


class ProjectFileStore:
    def __init__(
        self,
        root: str | Path,
        evidence_root: str | Path,
        *,
        durable_store: DurableStateStorePort,
        is_protected: Callable[[str], bool] | None = None,
        protection_snapshot: Callable[[], Callable[[str], bool]] | None = None,
        on_change: Callable[[dict[str, Any]], None] | None = None,
        adapters: Iterable[ProjectScientificAdapter] | ProjectScientificRegistry = (),
        max_file_bytes: int = _MAX_FILE_BYTES,
    ) -> None:
        declared = Path(root).expanduser().absolute()
        if declared.is_symlink() or not declared.is_dir():
            raise ProjectFileError("project_root_invalid")
        self.root = declared.resolve()
        self.evidence_root = Path(evidence_root).expanduser().resolve()
        if self.evidence_root == self.root or self.evidence_root.is_relative_to(self.root):
            raise ProjectFileError("file_revision_root_must_be_external")
        if max_file_bytes < 1:
            raise ValueError("max_file_bytes must be positive")
        self.max_file_bytes = max_file_bytes
        identity = self.root.stat()
        self._root_identity = (identity.st_dev, identity.st_ino)
        self._root_directory_identity = directory_identity(self.root)
        self.project_identity = hashlib.sha256(str(self.root).encode()).hexdigest()
        self.durable_store = durable_store
        self.is_protected = is_protected or (lambda path: False)
        self.protection_snapshot = protection_snapshot
        self.on_change = on_change
        self.registry = (
            adapters
            if isinstance(adapters, ProjectScientificRegistry)
            else (ProjectScientificRegistry(adapters))
        )
        self.directory = self.evidence_root / "project-file-revisions" / self.project_identity
        for directory in (
            self.evidence_root,
            self.directory,
            self.directory / "blobs",
            self.directory / "intents",
        ):
            _safe_mkdir(directory)
        self._lock_path = self.directory / "project-files"
        self._fingerprint_cache: dict[str, tuple[tuple[int, int, int, int, int] | None, str]] = {}
        # A directory's Contents writable flag controls new/upload actions.
        # Query a hypothetical direct child to distinguish an ancestor of a
        # sealed bundle from the sealed bundle itself, without creating a file.
        self._child_write_probe = ".chem-compute-child-write-probe-" + uuid.uuid4().hex

    def get(
        self,
        path: str = "",
        *,
        content: bool = True,
        type: str | None = None,
        format: str | None = None,
    ) -> dict[str, Any]:
        relative = self._relative(path)
        # A normal Contents listing must stay responsive for projects that
        # contain large calculation trees.  ``content=False`` remains the
        # explicit exact-directory path used by CAS/mutation operations; the
        # browser-facing ``content=True`` form only needs direct-child metadata
        # and must not read/hash every descendant.
        protection_checker = self.is_protected
        if content and self.protection_snapshot is not None:
            protection_checker = self.protection_snapshot()
        model = self._model(
            relative,
            content=content,
            requested_format=format,
            protection_checker=protection_checker,
        )
        warnings = getattr(protection_checker, "protection_warnings", [])
        if content and warnings:
            model["protection_warnings"] = list(warnings)
        if model["type"] == "directory":
            if not content:
                manifest = self._directory_manifest(relative)
                model["hash"] = self._manifest_hash(manifest)
                model["sha256"] = model["hash"]
            else:
                # A shallow listing has no content hash.  Callers that need
                # compare-and-swap must request ``content=False`` explicitly.
                model["hash"] = None
                model["sha256"] = None
        if type is not None and type != model["type"]:
            raise ProjectFileError("contents_type_mismatch")
        return model

    def list(self, path: str = "") -> list[dict[str, Any]]:
        model = self.get(path, type="directory")
        return cast(builtins.list[dict[str, Any]], model["content"])

    @contextmanager
    def lock(self) -> Iterator[None]:
        """Share the save lock while materializing a fixed multi-file bundle.

        The context is intentionally not reentrant across file-store methods;
        callers inside it use read APIs and their own snapshot materialization.
        """
        with self._locked():
            yield

    def save(self, path: str, model: Mapping[str, Any]) -> dict[str, Any]:
        relative = self._relative(path, allow_root=False)
        if model.get("type", "file") == "directory":
            with self._locked():
                self._assert_writable(relative)
                with self._parent(relative) as (parent, leaf):
                    try:
                        os.mkdir(leaf, mode=0o755, dir_fd=parent)
                    except FileExistsError as exc:
                        raise ProjectFileError("destination_exists", status_code=409) from exc
            result = self.get(relative)
            self._notify(result, "new")
            return result
        if model.get("type", "file") != "file":
            raise ProjectFileError("contents_type_not_supported")
        data = self._decode(model)
        with self._locked():
            result = self._save_locked(relative, data, model.get("base_sha256"))
        self._notify(result, "save")
        return result

    def new_untitled(self, path: str = "", *, type: str = "file", ext: str = "") -> dict[str, Any]:
        directory = self._relative(path)
        if type not in {"file", "directory"} or any(x in ext for x in ("/", "\\", "\0")):
            raise ProjectFileError("new_untitled_options_invalid")
        if type == "file" and ext and not ext.startswith("."):
            ext = "." + ext
        with self._locked():
            stem = "Untitled Folder" if type == "directory" else "untitled"
            relative = self._unused_name(directory, stem, ext if type == "file" else "")
            self._assert_writable(relative)
            if type == "directory":
                with self._parent(relative) as (parent, leaf):
                    os.mkdir(leaf, mode=0o755, dir_fd=parent)
                result = self.get(relative)
            else:
                result = self._save_locked(relative, b"", None)
        self._notify(result, "new")
        return result

    def copy(self, from_path: str, to_dir: str = "") -> dict[str, Any]:
        source = self._relative(from_path, allow_root=False)
        directory = self._relative(to_dir)
        with self._locked():
            if self.get(source, content=False)["type"] == "directory":
                raise ProjectFileError("directory_copy_not_supported")
            self._assert_readable_content(source)
            data, _ = self._read(source)
            source_name = PurePosixPath(source)
            destination = self._unused_name(
                directory, source_name.stem + "-Copy", source_name.suffix
            )
            result = self._save_locked(destination, data, None)
            result["source_path"] = source
        self._notify(result, "copy")
        return result

    def rename(
        self, old_path: str, new_path: str, *, base_sha256: str | None = None
    ) -> dict[str, Any]:
        source = self._relative(old_path, allow_root=False)
        destination = self._relative(new_path, allow_root=False)
        with self._locked():
            self._assert_writable(source)
            self._assert_writable(destination)
            if source == destination:
                return self.get(source, content=False)
            source_model = self.get(source, content=False)
            if source_model["type"] == "directory":
                self._assert_tree_writable(source)
                if destination.startswith(source + "/"):
                    raise ProjectFileError("directory_rename_into_itself")
                manifest = self._directory_manifest(source, reject_symlinks=True)
                source_digest = self._manifest_hash(manifest)
                self._expect_hash(source, source_digest, base_sha256)
                moves = []
                for item in manifest:
                    old = source + "/" + item["path"]
                    self._assert_not_protected(old)
                    if item["type"] == "directory":
                        continue
                    state = self._state(old)[0]
                    if item["hash"]:
                        content, _ = self._read(old)
                        if self._put_blob(content) != item["hash"]:
                            raise self._conflict(
                                old,
                                item["hash"],
                                _sha(content),
                                "external_directory_modified_before_rename",
                            )
                    moves.append(
                        {
                            "source": old,
                            "destination": destination + "/" + item["path"],
                            "sha256": item["hash"],
                            "node_type": "file",
                            "inherited_revisions": state["revisions"],
                            "inherited_checkpoints": state["checkpoints"],
                        }
                    )
            else:
                data, _ = self._read(source)
                self._expect(source, data, base_sha256)
                self._put_blob(data)
            operation = None
            with (
                self._parent(source) as (src_parent, src_leaf),
                self._parent(destination) as (dst_parent, dst_leaf),
            ):
                if self._stat_at(dst_parent, dst_leaf) is not None:
                    raise ProjectFileError("destination_exists", status_code=409)
                if source_model["type"] == "file":
                    self._expect(source, self._read(source)[0], base_sha256)
                    source_state = self._state(source)[0]
                    operation = self._intent(
                        source,
                        data,
                        data,
                        "rename",
                        destination=destination,
                        inherited_revisions=source_state["revisions"],
                        inherited_checkpoints=source_state["checkpoints"],
                    )
                else:
                    source_state = self._state(source)[0]
                    operation = {
                        "id": uuid.uuid4().hex,
                        "path": source,
                        "destination": destination,
                        "project_identity": self.project_identity,
                        "action": "rename",
                        "node_type": "directory",
                        "base_sha256": source_digest,
                        "new_sha256": source_digest,
                        "root_identity": list(self._root_identity),
                        "root_directory_identity": self._root_directory_identity,
                        "moves": moves,
                        "inherited_revisions": source_state["revisions"],
                        "inherited_checkpoints": source_state["checkpoints"],
                        "created": _now(),
                        "phase": "prepared",
                    }
                    self._journal(operation)
                    refreshed = self._directory_manifest(source, reject_symlinks=True)
                    if self._manifest_hash(refreshed) != self._manifest_hash(manifest):
                        self._abort_intent(operation)
                        raise self._conflict(
                            source,
                            base_sha256,
                            self._manifest_hash(refreshed),
                            "external_directory_modified_before_rename",
                        )
                try:
                    os.rename(src_leaf, dst_leaf, src_dir_fd=src_parent, dst_dir_fd=dst_parent)
                except OSError:
                    if operation is not None:
                        self._abort_intent(operation)
                    raise
            try:
                result = self.get(destination, content=False)
            except (ProjectFileError, OSError):
                result = {"path": destination, "type": source_model["type"], "hash": None}
            result.update({"old_path": source, "saved": True})
            if operation is not None:
                result.update(self._finish_intent(operation, written=True))
                result["written_sha256"] = operation["new_sha256"]
                if result["hash"] != operation["new_sha256"]:
                    result["external_change_detected"] = True
                    result.setdefault("blockers", []).append(
                        "external_file_modified_after_save_requires_recheck"
                    )
        self._notify(result, "rename")
        return result

    def delete(self, path: str, *, base_sha256: str | None = None) -> dict[str, Any]:
        relative = self._relative(path, allow_root=False)
        with self._locked():
            self._assert_writable(relative)
            model = self.get(relative, content=False)
            operation: dict[str, Any] | None = None
            if model["type"] == "directory":
                self._assert_tree_writable(relative)
                if self.list(relative):
                    raise ProjectFileError("directory_not_empty", status_code=409)
            else:
                data, _ = self._read(relative)
                self._expect(relative, data, base_sha256)
                operation = self._intent(relative, data, None, "delete")
            with self._parent(relative) as (parent, leaf):
                if model["type"] == "directory":
                    try:
                        os.rmdir(leaf, dir_fd=parent)
                    except OSError as exc:
                        if exc.errno in {errno.ENOTEMPTY, errno.EEXIST}:
                            raise ProjectFileError("directory_not_empty", status_code=409) from exc
                        raise
                else:
                    self._expect(relative, self._read(relative)[0], base_sha256)
                    os.unlink(leaf, dir_fd=parent)
            result = {"path": relative, "deleted": True, "saved": True}
            if operation is not None:
                result.update(self._finish_intent(operation, written=True))
        self._notify(result, "delete")
        return result

    def download(self, path: str) -> tuple[bytes, str, str]:
        relative = self._relative(path, allow_root=False)
        self._assert_readable_content(relative)
        content, _ = self._read(relative)
        return (
            content,
            mimetypes.guess_type(relative)[0] or "application/octet-stream",
            PurePosixPath(relative).name,
        )

    def list_revisions(self, path: str) -> builtins.list[dict[str, Any]]:
        relative = self._relative(path, allow_root=False)
        self._assert_readable_content(relative)
        return list(self._state(relative)[0].get("revisions", []))

    def read_revision(self, path: str, revision_id: str) -> bytes:
        for revision in self.list_revisions(path):
            if revision["id"] == revision_id and revision.get("sha256"):
                return self._read_blob(revision["sha256"])
        raise ProjectFileError("revision_not_found", status_code=404)

    def restore_revision(
        self, path: str, revision_id: str, *, base_sha256: str | None
    ) -> dict[str, Any]:
        data = self.read_revision(path, revision_id)
        relative = self._relative(path, allow_root=False)
        with self._locked():
            result = self._save_locked(relative, data, base_sha256, action="restore")
        self._notify(result, "restore")
        return result

    def list_checkpoints(self, path: str) -> builtins.list[dict[str, Any]]:
        relative = self._relative(path, allow_root=False)
        self._assert_readable_content(relative)
        return list(self._state(relative)[0].get("checkpoints", {}).values())

    def create_checkpoint(self, path: str) -> dict[str, Any]:
        relative = self._relative(path, allow_root=False)
        with self._locked():
            self._assert_writable(relative)
            data, _ = self._read(relative)
            digest = self._put_blob(data)
            state, revision = self._state(relative)
            baseline = self._baseline(digest)
            if not any(item["sha256"] == digest for item in state["revisions"]):
                state["revisions"].append(baseline)
            checkpoint = {
                "id": uuid.uuid4().hex,
                "last_modified": _now(),
                "sha256": digest,
                "revision_id": next(
                    item["id"] for item in reversed(state["revisions"]) if item["sha256"] == digest
                ),
            }
            state["checkpoints"][checkpoint["id"]] = checkpoint
            self._write_state(relative, state, revision)
            return checkpoint

    def restore_checkpoint(
        self, path: str, checkpoint_id: str, *, base_sha256: str | None
    ) -> dict[str, Any]:
        for checkpoint in self.list_checkpoints(path):
            if checkpoint["id"] == checkpoint_id:
                return self.restore_revision(
                    path, checkpoint["revision_id"], base_sha256=base_sha256
                )
        raise ProjectFileError("checkpoint_not_found", status_code=404)

    def delete_checkpoint(self, path: str, checkpoint_id: str) -> None:
        relative = self._relative(path, allow_root=False)
        with self._locked():
            self._assert_writable(relative)
            state, revision = self._state(relative)
            if checkpoint_id not in state["checkpoints"]:
                raise ProjectFileError("checkpoint_not_found", status_code=404)
            del state["checkpoints"][checkpoint_id]
            self._write_state(relative, state, revision)

    def fingerprint(self, path: str) -> dict[str, Any]:
        model = self.get(path, content=False)
        relative = self._relative(path)
        with self._parent(relative) as (parent, leaf):
            info = os.stat(leaf, dir_fd=parent, follow_symlinks=False)
        return {
            "hash": model["hash"],
            "sha256": model["hash"],
            "size": info.st_size,
            "mtime_ns": info.st_mtime_ns,
            "type": model["type"],
        }

    def snapshot(self, *, max_entries: int = 10000) -> dict[str, dict[str, Any]]:
        """Bounded watcher input, never following links or reading large bodies."""
        return {
            item["path"]: {key: value for key, value in item.items() if key != "path"}
            for item in self._directory_manifest("", max_entries=max_entries, use_cached_hash=True)
        }

    def get_structure(self, path: str, *, engine: str | None = None) -> dict[str, Any]:
        return self._scientific_get(path, kind="structure", engine=engine)

    def get_parameters(self, path: str, *, engine: str | None = None) -> dict[str, Any]:
        return self._scientific_get(path, kind="parameters", engine=engine)

    def save_structure(
        self, path: str, request: Mapping[str, Any], *, engine: str | None = None
    ) -> dict[str, Any]:
        return self._scientific_save(path, request, kind="structure", engine=engine)

    def preview_structure(
        self, path: str, request: Mapping[str, Any], *, engine: str | None = None
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._structure_preview(path, request, engine=engine, conversion=False))

    def preview_conversion(
        self, path: str, request: Mapping[str, Any], *, engine: str | None = None
    ) -> dict[str, Any]:
        return cast(dict[str, Any], self._structure_preview(path, request, engine=engine, conversion=True))

    def _structure_preview(self, path: Any, request: Any, *, engine: Any, conversion: Any) -> Any:
        from .project_structure_operations import conversion as convert
        from .project_structure_operations import preview_operation

        relative = self._relative(path, allow_root=False)
        with self._locked():
            try:
                return (
                    convert(self, relative, request, engine, preview=True)
                    if conversion
                    else preview_operation(self, relative, request, engine)
                )
            except ScientificEditError as exc:
                raise ProjectFileError(
                    exc.code, status_code=422, details={"blockers": exc.blockers}
                ) from exc

    def save_parameters(
        self, path: str, request: Mapping[str, Any], *, engine: str | None = None
    ) -> dict[str, Any]:
        return self._scientific_save(path, request, kind="parameters", engine=engine)

    def reconcile(self) -> builtins.list[dict[str, Any]]:
        """Complete file records after a crash or DB outage, without rollback."""
        results = []
        with self._locked():
            for path in sorted((self.directory / "intents").glob("*.json")):
                if path.is_symlink():
                    raise ProjectFileError("revision_intent_symlink")
                operation = json.loads(path.read_text(encoding="utf-8"))
                if operation.get("phase") not in {"prepared", "written"}:
                    continue
                if (
                    operation.get("project_identity") != self.project_identity
                    or not self._matches_root_identity(operation, operation.get("created"))
                ):
                    raise ProjectFileError(
                        "file_revision_project_root_identity_changed", status_code=409
                    )
                operation["root_identity"] = list(self._root_identity)
                operation["root_directory_identity"] = self._root_directory_identity
                target = operation.get("destination") or operation["path"]
                try:
                    actual = self.fingerprint(target)["hash"]
                except ProjectFileError as exc:
                    if exc.status_code != 404:
                        raise
                    actual = None
                expected = operation["new_sha256"]
                rename_source_exists = (
                    operation["phase"] == "prepared"
                    and operation["action"] == "rename"
                    and self._exists(operation["path"])
                )
                if operation["phase"] == "prepared" and (
                    actual != expected or rename_source_exists
                ):
                    results.append(
                        {
                            "operation_id": operation["id"],
                            "status": "uncertain",
                            "blockers": ["interrupted_file_write_requires_recheck"],
                        }
                    )
                    continue
                result = {
                    "operation_id": operation["id"],
                    **self._finish_intent(operation, written=True),
                }
                if actual != expected:
                    result["external_change_detected"] = True
                    result.setdefault("blockers", []).append(
                        "external_file_modified_after_save_requires_recheck"
                    )
                results.append(result)
        return results

    def _scientific_get(self, path: str, *, kind: str, engine: str | None) -> dict[str, Any]:
        relative = self._relative(path, allow_root=False)
        self._assert_readable_content(relative)
        data, _ = self._read(relative)
        try:
            adapter = self.registry.resolve(relative, data, kind=kind, engine=engine)
            result = (
                adapter.read_structure(relative, data)
                if kind == "structure"
                else adapter.read_parameters(relative, data)
            )
            writable = not self.is_protected(relative)
            result["writable"] = writable
            if kind == "structure":
                result.setdefault("capabilities", {})["save_in_place"] = {
                    "supported": writable and result["editable"],
                    "reason": None if writable else "immutable_run_input",
                }
            return result
        except ScientificEditError as exc:
            raise ProjectFileError(
                exc.code, status_code=422, details={"blockers": exc.blockers}
            ) from exc
        except ImportError as exc:
            raise ProjectFileError(
                "scientific_adapter_dependency_unavailable",
                status_code=503,
                details={"dependency": exc.name, "engine": engine},
            ) from exc

    def _scientific_save(
        self, path: str, request: Mapping[str, Any], *, kind: str, engine: str | None
    ) -> dict[str, Any]:
        relative = self._relative(path, allow_root=False)
        with self._locked():
            self._assert_readable_content(relative)
            destination = self._relative(request.get("save_as") or relative, allow_root=False)
            self._assert_writable(destination)
            data, _ = self._read(relative)
            self._expect(relative, data, request.get("base_sha256"))
            try:
                adapter = self.registry.resolve(relative, data, kind=kind, engine=engine)
                revision_metadata = {}
                if kind == "structure" and (request.get("target_format") or request.get("candidate")):
                    from .project_structure_operations import candidate_geometry, conversion

                    source = adapter.read_structure(relative, data)
                    geometry, lineage = candidate_geometry(source, request)
                    changed_sites = (
                        geometry.get("symbols") != source["symbols"]
                        or geometry.get("site_ids") != source["site_ids"]
                    )
                    constructed = any(
                        step.get("operation") in {"supercell", "surface", "vacancy", "substitute", "adsorbate"}
                        for step in (request.get("candidate") or {}).get("steps", [])
                    )
                    if (changed_sites or constructed) and destination == relative:
                        raise ScientificEditError("structure_construction_requires_new_candidate_path")
                    if request.get("target_format"):
                        if destination == relative and request["target_format"] != source["format"]:
                            raise ScientificEditError("structure_conversion_requires_new_path")
                        converted = conversion(self, relative, request, engine, preview=False)
                        output = converted["content"]
                        target_adapter = self.registry.resolve(destination, output, kind="structure")
                        projection = target_adapter.read_structure(destination, output)
                        if not same_geometry(projection, converted["structure"], atol=1e-7):
                            raise ScientificEditError("structure_target_format_path_mismatch")
                        revision_metadata = {
                            "scientific_lineage": converted["lineage"],
                            "conversion_losses": converted.get("conversion_losses", []),
                            "requires_regeneration": converted.get("requires_regeneration", []),
                            "scientific_warnings": converted.get("warnings", []),
                        }
                    else:
                        output = adapter.write_structure(relative, data, geometry)
                        if not adapter.supports_structure(destination, output):
                            raise ScientificEditError("structure_target_format_not_supported")
                        projection = adapter.read_structure(destination, output)
                        revision_metadata = {
                            "scientific_lineage": lineage,
                            "requires_regeneration": (lineage or {}).get("requires_regeneration", []),
                            "scientific_warnings": (lineage or {}).get("warnings", []),
                        }
                else:
                    output = (
                        adapter.write_structure(relative, data, request.get("geometry", {}))
                        if kind == "structure"
                        else adapter.write_parameters(relative, data, request)
                    )
                    supported = (
                        adapter.supports_structure
                        if kind == "structure"
                        else adapter.supports_parameters
                    )
                    if not supported(destination, output):
                        raise ScientificEditError(f"{kind}_target_format_not_supported")
                    reader = adapter.read_structure if kind == "structure" else adapter.read_parameters
                    projection = reader(destination, output)
            except ScientificEditError as exc:
                raise ProjectFileError(
                    exc.code, status_code=422, details={"blockers": exc.blockers}
                ) from exc
            except ImportError as exc:
                raise ProjectFileError(
                    "scientific_adapter_dependency_unavailable",
                    status_code=503,
                    details={"dependency": exc.name, "engine": engine},
                ) from exc
            result = self._save_locked(
                destination, output, request.get("base_sha256") if destination == relative else None,
                revision_metadata=revision_metadata,
            )
            result[kind] = projection
            result.update(revision_metadata)
            if kind == "structure" and kind in result:
                submitted_ids = request.get("geometry", {}).get("site_ids", [])
                returned_ids = result[kind].get("site_ids", [])
                if len(submitted_ids) == len(returned_ids):
                    result[kind].setdefault("metadata", {})["site_id_mapping"] = dict(
                        zip(submitted_ids, returned_ids, strict=True)
                    )
        self._notify(result, "save")
        return result

    def _save_locked(
        self, path: str, data: bytes, base: Any, *, action: str = "save",
        revision_metadata: Mapping[str, Any] | None = None,
    ) -> dict[str, Any]:
        self._assert_writable(path)
        if len(data) > self.max_file_bytes:
            raise ProjectFileError("file_size_limit_exceeded", status_code=413)
        try:
            old, old_stat = self._read(path)
        except ProjectFileError as exc:
            if exc.code != "file_not_found":
                raise
            old, old_stat = None, None
        try:
            self._expect(path, old, base)
        except ProjectFileError as exc:
            # The browser retains its dirty buffer; the server also retains
            # proposed/current bytes for explicit recovery after a conflict.
            exc.details["proposed_sha256"] = self._put_blob(data)
            if old is not None:
                self._put_blob(old)
            raise
        if old == data:
            operation = self._intent(path, old, data, "no_op", revision_metadata=revision_metadata)
            result = self.get(path, content=False)
            result.update(
                {"saved": True, "unchanged": True, **self._finish_intent(operation, written=True)}
            )
            return result
        operation = self._intent(path, old, data, action, revision_metadata=revision_metadata)
        temporary = ".chem-compute-save-" + uuid.uuid4().hex + ".tmp"
        try:
            with self._parent(path) as (parent, leaf):
                try:
                    fd = os.open(
                        temporary,
                        os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                        stat.S_IMODE(old_stat.st_mode) if old_stat else 0o644,
                        dir_fd=parent,
                    )
                    with os.fdopen(fd, "wb") as handle:
                        handle.write(data)
                        handle.flush()
                        os.fsync(handle.fileno())
                    current = self._stat_at(parent, leaf)
                    if _stat_identity(current) != _stat_identity(old_stat):
                        raise self._conflict(
                            path,
                            base,
                            self._current_hash(path),
                            "external_file_changed_before_replace",
                        )
                    # A same-size, same-mtime raw write is still detected by bytes.
                    if current is not None and self._read(path)[0] != old:
                        raise self._conflict(
                            path,
                            base,
                            self._current_hash(path),
                            "external_file_changed_before_replace",
                        )
                    if old_stat is None:
                        try:
                            os.link(
                                temporary,
                                leaf,
                                src_dir_fd=parent,
                                dst_dir_fd=parent,
                                follow_symlinks=False,
                            )
                        except FileExistsError as exc:
                            raise self._conflict(path, base, self._current_hash(path)) from exc
                        except OSError as exc:
                            if exc.errno not in {
                                errno.EPERM,
                                errno.ENOTSUP,
                                errno.EXDEV,
                                errno.ENOSYS,
                            }:
                                raise
                            # exFAT has no hard links. Cooperating writers are
                            # locked; raw-editor races retain the same bounded
                            # guarantee as replacement of existing files.
                            if self._stat_at(parent, leaf) is not None:
                                raise self._conflict(path, base, self._current_hash(path)) from exc
                            os.replace(temporary, leaf, src_dir_fd=parent, dst_dir_fd=parent)
                    else:
                        os.replace(temporary, leaf, src_dir_fd=parent, dst_dir_fd=parent)
                    with suppress(OSError):
                        os.fsync(parent)
                finally:
                    with suppress(OSError):
                        os.unlink(temporary, dir_fd=parent)
        except Exception:
            self._abort_intent(operation)
            raise
        operation["phase"] = "written"
        try:
            result = self.get(path, content=False)
        except (ProjectFileError, OSError):
            result = {"path": path, "type": "file", "hash": None}
        result.update(
            {
                "saved": True,
                "written_sha256": _sha(data),
                **self._finish_intent(operation, written=True),
            }
        )
        if result["hash"] != _sha(data):
            result["external_change_detected"] = True
            result.setdefault("blockers", []).append(
                "external_file_modified_after_save_requires_recheck"
            )
        return result

    def _intent(
        self, path: str, old: bytes | None, new: bytes | None, action: str, **extra: Any
    ) -> dict[str, Any]:
        operation = {
            "id": uuid.uuid4().hex,
            "path": path,
            "project_identity": self.project_identity,
            "root_identity": list(self._root_identity),
            "root_directory_identity": self._root_directory_identity,
            "action": action,
            "base_sha256": self._put_blob(old) if old is not None else None,
            "new_sha256": self._put_blob(new) if new is not None else None,
            "created": _now(),
            "phase": "prepared",
            **extra,
        }
        self._journal(operation)
        return operation

    def _finish_intent(self, operation: dict[str, Any], *, written: bool) -> dict[str, Any]:
        if not written:
            raise ValueError("only confirmed file effects may be recorded")
        operation["phase"] = "written"
        try:
            self._journal(operation)
            effects = [operation]
            for move in operation.get("moves", []):
                effects.append(
                    {
                        **operation,
                        **move,
                        "path": move["source"],
                        "new_sha256": move["sha256"],
                        "base_sha256": move["sha256"],
                    }
                )
            targets = [
                (effect, target)
                for effect in effects
                for target in (
                    [effect["path"], effect["destination"]]
                    if effect.get("destination")
                    else [effect["path"]]
                )
            ]
            for effect, target in targets:
                state, revision = self._state(target)
                if any(item["id"] == operation["id"] for item in state["revisions"]):
                    continue
                file_effect = effect.get("node_type", "file") == "file"
                if not state["revisions"] and effect["base_sha256"] is not None and file_effect:
                    state["revisions"].append(self._baseline(effect["base_sha256"]))
                if target == effect.get("destination"):
                    existing_ids = {item["id"] for item in state["revisions"]}
                    state["revisions"] = [
                        item
                        for item in effect.get("inherited_revisions", [])
                        if item["id"] not in existing_ids
                    ] + state["revisions"]
                    state["checkpoints"].update(effect.get("inherited_checkpoints", {}))
                state["revisions"].append(
                    {
                        "id": operation["id"],
                        "sha256": effect["new_sha256"] if file_effect else None,
                        "base_sha256": effect["base_sha256"],
                        "created": operation["created"],
                        "action": operation["action"],
                        **({"metadata": effect["revision_metadata"]} if effect.get("revision_metadata") else {}),
                        **(
                            {
                                "node_type": "directory",
                                "directory_fingerprint": effect["new_sha256"],
                            }
                            if not file_effect
                            else {}
                        ),
                    }
                )
                self._write_state(target, state, revision)
            operation["phase"] = "recorded"
            self._journal(operation)
        except Exception as exc:
            return {
                "revision_id": operation["id"],
                "recording_status": "pending",
                "blockers": ["file_saved_revision_record_pending"],
                "recording_error": type(exc).__name__,
            }
        return {"revision_id": operation["id"], "recording_status": "recorded", "blockers": []}

    def _abort_intent(self, operation: dict[str, Any]) -> None:
        operation["phase"] = "aborted"
        with suppress(OSError):
            self._journal(operation)

    def _state(self, path: str) -> tuple[dict[str, Any], int]:
        record = self.durable_store.read(self._key(path))
        if record is None:
            return {
                "project_identity": self.project_identity,
                "root_identity": list(self._root_identity),
                "root_directory_identity": self._root_directory_identity,
                "path": path,
                "revisions": [],
                "checkpoints": {},
            }, 0
        payload = record.payload
        if (
            payload.get("project_identity") != self.project_identity
            or payload.get("path") != path
            or not self._matches_root_identity(payload, record.recorded_at)
        ):
            raise ProjectFileError("file_revision_identity_mismatch", status_code=409)
        state = json.loads(json.dumps(payload))
        state["root_identity"] = list(self._root_identity)
        state["root_directory_identity"] = self._root_directory_identity
        return state, record.revision

    def _matches_root_identity(
        self, payload: Mapping[str, Any], recorded_at: datetime | str | None
    ) -> bool:
        expected = payload.get("root_directory_identity")
        if expected is not None:
            return directory_identity_matches(self._root_directory_identity, expected, recorded_at)
        if "root_identity" in payload:
            pair = payload["root_identity"]
            if not isinstance(pair, list) or len(pair) != 2:
                return False
            return directory_identity_matches(
                self._root_directory_identity,
                {"project_root": str(self.root), "device": pair[0], "inode": pair[1]},
                recorded_at,
            )
        # Early v1 records omitted root_identity. Preserve their history only
        # when the authority already bound this same directory at that time.
        # A binding first created during upgrade cannot identify older files.
        # Reads do not migrate the DB; the next conditional write adds the field.
        if isinstance(recorded_at, str):
            try:
                recorded_at = datetime.fromisoformat(recorded_at)
            except ValueError:
                return False
        if recorded_at is None or recorded_at.tzinfo is None:
            return False
        binding = self.durable_store.read(
            DurableStateKey(scope="project_directory_identity", entity_id=self.project_identity)
        )
        return (
            binding is not None
            and binding.recorded_at <= recorded_at
            and directory_identity_matches(
                self._root_directory_identity, binding.payload, binding.recorded_at
            )
        )

    def _write_state(self, path: str, payload: dict[str, Any], expected_revision: int) -> None:
        receipt = self.durable_store.compare_and_set(
            DurableStateWriteRequest(
                key=self._key(path),
                schema_ref=_SCHEMA,
                expected_revision=expected_revision,
                payload=payload,
                recorded_at=datetime.now(UTC),
            )
        )
        if receipt.status == DurableStateWriteStatus.CONFLICT:
            raise ProjectFileError("file_revision_record_conflict", status_code=409)

    def _key(self, path: str) -> DurableStateKey:
        return DurableStateKey(
            scope="project_file_revisions:" + self.project_identity,
            entity_id=hashlib.sha256(path.encode()).hexdigest(),
        )

    @staticmethod
    def _baseline(digest: str) -> dict[str, Any]:
        return {"id": "sha256." + digest, "sha256": digest, "created": _now(), "action": "original"}

    def _put_blob(self, data: bytes) -> str:
        digest = _sha(data)
        destination = self.directory / "blobs" / digest
        if destination.is_symlink():
            raise ProjectFileError("revision_blob_symlink")
        try:
            fd = os.open(
                destination,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0),
                0o600,
            )
        except FileExistsError:
            if _sha(destination.read_bytes()) != digest:
                raise ProjectFileError("revision_blob_integrity_error") from None
        else:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
                handle.flush()
                os.fsync(handle.fileno())
        return digest

    def _read_blob(self, digest: str) -> bytes:
        if len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest):
            raise ProjectFileError("revision_blob_invalid")
        path = self.directory / "blobs" / digest
        if path.is_symlink():
            raise ProjectFileError("revision_blob_symlink")
        data = path.read_bytes()
        if _sha(data) != digest:
            raise ProjectFileError("revision_blob_integrity_error")
        return data

    def _journal(self, operation: Mapping[str, Any]) -> None:
        destination = self.directory / "intents" / (operation["id"] + ".json")
        fd, name = tempfile.mkstemp(prefix=".intent-", dir=destination.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(operation, handle, ensure_ascii=False, allow_nan=False)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(name, destination)
        finally:
            with suppress(FileNotFoundError):
                os.unlink(name)

    def _model(
        self,
        path: str,
        *,
        content: bool,
        requested_format: str | None,
        include_file_hash: bool = True,
        protection_checker: Callable[[str], bool] | None = None,
    ) -> dict[str, Any]:
        protection_checker = protection_checker or self.is_protected
        with self._parent(path) as (parent, leaf):
            info = self._stat_at(parent, leaf)
            if info is None:
                raise ProjectFileError("file_not_found", status_code=404)
            if stat.S_ISLNK(info.st_mode):
                raise ProjectFileError("project_symlink_not_supported")
            is_directory = stat.S_ISDIR(info.st_mode)
            if not is_directory and not stat.S_ISREG(info.st_mode):
                raise ProjectFileError("project_file_not_regular")
            protection_path = (
                ((path + "/" if path else "") + self._child_write_probe) if is_directory else path
            )
            model: dict[str, Any] = {
                "name": PurePosixPath(path).name if path else self.root.name,
                "path": path,
                "type": "directory" if is_directory else "file",
                "writable": not _sensitive(path)
                and not protection_checker(protection_path)
                and os.access(self.root / path, os.W_OK),
                "created": _timestamp(getattr(info, "st_birthtime", info.st_ctime)),
                "last_modified": _timestamp(info.st_mtime),
                "mimetype": None,
                "content": None,
                "format": None,
                "size": info.st_size,
                "hash": None,
                "hash_algorithm": "sha256",
            }
            if is_directory:
                if content:
                    fd = os.open(leaf, _DIRECTORY_FLAGS, dir_fd=parent)
                    try:
                        children = sorted(os.listdir(fd), key=str.casefold)
                    finally:
                        os.close(fd)
                    model["content"] = []
                    model["format"] = "json"
                    for child in children:
                        if child == ".git" or child.startswith(("._", ".chem-compute-save-")):
                            continue
                        relative = f"{path}/{child}" if path else child
                        try:
                            model["content"].append(
                                self._model(
                                    relative,
                                    content=False,
                                    requested_format=None,
                                    # Directory listings are metadata only;
                                    # never hash direct children while browsing.
                                    include_file_hash=False,
                                    protection_checker=protection_checker,
                                )
                            )
                        except ProjectFileError as exc:
                            if exc.code not in {
                                "file_not_found",
                                "project_symlink_not_supported",
                                "project_file_not_regular",
                            }:
                                raise
                return model
        if info.st_size > self.max_file_bytes:
            if content:
                raise ProjectFileError("file_size_limit_exceeded", status_code=413)
            model["blockers"] = ["file_size_limit_exceeded"]
            return model
        if not include_file_hash:
            return model
        data, _ = self._read(path)
        model["hash"] = _sha(data)
        model["sha256"] = model["hash"]
        model["mimetype"] = mimetypes.guess_type(path)[0] or "text/plain"
        if _sensitive(path):
            model.update(
                {
                    "content": None,
                    "redacted": True,
                    "blockers": ["sensitive_file_content_not_available"],
                }
            )
            return model
        if content:
            if requested_format not in {None, "text", "base64", "json"}:
                raise ProjectFileError("contents_format_not_supported")
            if requested_format == "base64":
                model.update(
                    {"content": base64.b64encode(data).decode("ascii"), "format": "base64"}
                )
            else:
                try:
                    text = data.decode("utf-8")
                except UnicodeDecodeError:
                    if requested_format in {"text", "json"}:
                        raise ProjectFileError("file_not_utf8") from None
                    model.update(
                        {"content": base64.b64encode(data).decode("ascii"), "format": "base64"}
                    )
                else:
                    try:
                        parsed = json.loads(text) if requested_format == "json" else text
                    except ValueError as exc:
                        raise ProjectFileError("file_not_json") from exc
                    model.update({"content": parsed, "format": requested_format or "text"})
        return model

    def _read(self, path: str) -> tuple[bytes, os.stat_result]:
        with self._parent(path) as (parent, leaf):
            try:
                fd = os.open(
                    leaf,
                    os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
                    dir_fd=parent,
                )
            except FileNotFoundError as exc:
                raise ProjectFileError("file_not_found", status_code=404) from exc
            except OSError as exc:
                raise ProjectFileError("project_file_open_failed") from exc
            with os.fdopen(fd, "rb") as handle:
                before = os.fstat(handle.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise ProjectFileError("project_file_not_regular")
                if before.st_size > self.max_file_bytes:
                    raise ProjectFileError("file_size_limit_exceeded", status_code=413)
                data = handle.read(self.max_file_bytes + 1)
                after = os.fstat(handle.fileno())
                if len(data) > self.max_file_bytes:
                    raise ProjectFileError("file_size_limit_exceeded", status_code=413)
                if _stat_identity(before) != _stat_identity(after):
                    raise ProjectFileError("external_file_changed_during_read", status_code=409)
                return data, after

    @contextmanager
    def open_binary(self, path: str) -> Iterator[BinaryIO]:
        """Read large derived-data sources without using the text Contents limit."""
        relative = self._relative(path, allow_root=False)
        self._assert_readable_content(relative)
        with self._parent(relative) as (parent, leaf):
            try:
                descriptor = os.open(
                    leaf, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0),
                    dir_fd=parent,
                )
            except FileNotFoundError as exc:
                raise ProjectFileError("file_not_found", status_code=404) from exc
            except OSError as exc:
                raise ProjectFileError("project_file_open_failed") from exc
            with os.fdopen(descriptor, "rb") as stream:
                before = os.fstat(stream.fileno())
                if not stat.S_ISREG(before.st_mode):
                    raise ProjectFileError("project_file_not_regular")
                yield stream
                after = os.fstat(stream.fileno())
                try:
                    # Reopen the whole path from the project root: an external
                    # editor can replace a parent directory while its old fd
                    # and leaf still point to the unchanged previous file.
                    with self._parent(relative) as (current_parent, current_leaf):
                        current = os.stat(current_leaf, dir_fd=current_parent, follow_symlinks=False)
                except (OSError, ProjectFileError) as exc:
                    raise ProjectFileError("external_file_changed_during_read", status_code=409) from exc
                if _stat_identity(before) != _stat_identity(after) or _stat_identity(after) != _stat_identity(current):
                    raise ProjectFileError("external_file_changed_during_read", status_code=409)

    @contextmanager
    def _parent(self, path: str) -> Iterator[tuple[int, str]]:
        info = self.root.stat(follow_symlinks=False)
        if (info.st_dev, info.st_ino) != self._root_identity or not stat.S_ISDIR(info.st_mode):
            raise ProjectFileError("project_root_identity_changed", status_code=409)
        parts = path.split("/") if path else ["."]
        descriptors = [os.open(self.root, _DIRECTORY_FLAGS)]
        try:
            for part in parts[:-1]:
                try:
                    descriptors.append(os.open(part, _DIRECTORY_FLAGS, dir_fd=descriptors[-1]))
                except FileNotFoundError as exc:
                    raise ProjectFileError("parent_directory_not_found", status_code=404) from exc
                except OSError as exc:
                    raise ProjectFileError("project_path_not_safe") from exc
            yield descriptors[-1], parts[-1]
        finally:
            for descriptor in reversed(descriptors):
                os.close(descriptor)

    def _directory_manifest(
        self,
        path: str,
        *,
        max_entries: int = 10000,
        reject_symlinks: bool = False,
        use_cached_hash: bool = False,
    ) -> builtins.list[dict[str, Any]]:
        """Hash one bounded directory tree using the same no-follow reads."""
        manifest: builtins.list[dict[str, Any]] = []
        pending = [(path, "")]
        while pending:
            current, relative_prefix = pending.pop()
            with self._parent(current) as (parent, leaf):
                try:
                    descriptor = os.open(leaf, _DIRECTORY_FLAGS, dir_fd=parent)
                except FileNotFoundError as exc:
                    raise ProjectFileError("file_not_found", status_code=404) from exc
                except OSError as exc:
                    raise ProjectFileError("project_directory_not_safe") from exc
                try:
                    before = os.fstat(descriptor)
                    for name in sorted(os.listdir(descriptor)):
                        if name == ".git" or name.startswith(("._", ".chem-compute-save-")):
                            continue
                        if len(manifest) >= max_entries:
                            raise ProjectFileError(
                                "project_snapshot_limit_exceeded", status_code=413
                            )
                        info = self._stat_at(descriptor, name)
                        if info is None:
                            raise ProjectFileError(
                                "external_directory_modified_during_read", status_code=409
                            )
                        if stat.S_ISLNK(info.st_mode) or not (
                            stat.S_ISREG(info.st_mode) or stat.S_ISDIR(info.st_mode)
                        ):
                            if reject_symlinks:
                                raise ProjectFileError(
                                    "directory_contains_unsupported_link_or_special_file"
                                )
                            continue
                        child = current + "/" + name if current else name
                        relative = relative_prefix + name
                        directory = stat.S_ISDIR(info.st_mode)
                        digest = None
                        if directory:
                            pending.append((child, relative + "/"))
                        elif info.st_size <= self.max_file_bytes:
                            signature = _stat_identity(info)
                            cached = self._fingerprint_cache.get(child) if use_cached_hash else None
                            if cached and cached[0] == signature:
                                digest = cached[1]
                            else:
                                data, observed = self._read(child)
                                if signature != _stat_identity(observed):
                                    raise ProjectFileError(
                                        "external_directory_modified_during_read", status_code=409
                                    )
                                digest = _sha(data)
                                if use_cached_hash:
                                    self._fingerprint_cache[child] = (signature, digest)
                        manifest.append(
                            {
                                "path": relative,
                                "type": "directory" if directory else "file",
                                "hash": digest,
                                "sha256": digest,
                                "size": info.st_size,
                                "mtime_ns": info.st_mtime_ns,
                                "ctime_ns": info.st_ctime_ns,
                                "device": info.st_dev,
                                "inode": info.st_ino,
                            }
                        )
                    if _stat_identity(before) != _stat_identity(os.fstat(descriptor)):
                        raise ProjectFileError(
                            "external_directory_modified_during_read", status_code=409
                        )
                finally:
                    os.close(descriptor)
        if use_cached_hash:
            observed_paths = {
                path + "/" + item["path"] if path else item["path"] for item in manifest
            }
            self._fingerprint_cache = {
                key: cached
                for key, cached in self._fingerprint_cache.items()
                if key in observed_paths
            }
        return sorted(manifest, key=lambda item: item["path"])

    @staticmethod
    def _manifest_hash(manifest: builtins.list[dict[str, Any]]) -> str:
        return _sha(json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode())

    def _expect_hash(self, path: str, actual: str, base: Any) -> None:
        if actual != base:
            raise self._conflict(path, base, actual)

    def _exists(self, path: str) -> bool:
        with self._parent(path) as (parent, leaf):
            return self._stat_at(parent, leaf) is not None

    @contextmanager
    def _locked(self) -> Iterator[None]:
        with project_file_lock(self._lock_path):
            yield

    @staticmethod
    def _stat_at(parent: int, leaf: str) -> os.stat_result | None:
        try:
            return os.stat(leaf, dir_fd=parent, follow_symlinks=False)
        except FileNotFoundError:
            return None

    @staticmethod
    def _relative(path: Any, *, allow_root: bool = True) -> str:
        if (
            not isinstance(path, str)
            or "\0" in path
            or "\\" in path
            or PurePosixPath(path).is_absolute()
            or ".." in path.split("/")
        ):
            raise ProjectFileError("project_relative_path_required")
        relative = str(PurePosixPath(path))
        relative = "" if relative == "." else relative
        if not allow_root and not relative:
            raise ProjectFileError("project_root_write_forbidden")
        if ".git" in relative.split("/"):
            raise ProjectFileError("project_internal_path_not_available")
        return relative

    def _assert_writable(self, path: str) -> None:
        if _sensitive(path):
            raise ProjectFileError("sensitive_file_read_only", status_code=403)
        self._assert_not_protected(path)

    def _assert_not_protected(self, path: str) -> None:
        if self.is_protected(path):
            raise ProjectFileError(
                "immutable_run_input",
                status_code=409,
                details={"path": path, "blockers": ["copy_to_next_run_required"]},
            )

    def _assert_tree_writable(self, path: str) -> None:
        pending = [path]
        while pending:
            for model in self.list(pending.pop()):
                self._assert_not_protected(model["path"])
                if model["type"] == "directory":
                    pending.append(model["path"])

    @staticmethod
    def _assert_readable_content(path: str) -> None:
        if _sensitive(path):
            raise ProjectFileError("sensitive_file_content_not_available", status_code=403)

    def _unused_name(self, directory: str, stem: str, extension: str) -> str:
        self.get(directory, content=False, type="directory")
        for number in range(10000):
            name = stem + (str(number) if number else "") + extension
            path = f"{directory}/{name}" if directory else name
            with self._parent(path) as (parent, leaf):
                if self._stat_at(parent, leaf) is None:
                    return path
        raise ProjectFileError("unused_filename_not_available", status_code=409)

    def _expect(self, path: str, data: bytes | None, base: Any) -> None:
        actual = _sha(data) if data is not None else None
        if base != actual:
            raise self._conflict(path, base, actual)

    @staticmethod
    def _conflict(
        path: str, expected: Any, actual: str | None, code: str = "file_revision_conflict"
    ) -> ProjectFileError:
        return ProjectFileError(
            code,
            status_code=409,
            details={
                "path": path,
                "expected_sha256": expected,
                "current_sha256": actual,
                "dirty_buffer_preserved": True,
            },
        )

    def _current_hash(self, path: str) -> str | None:
        try:
            return _sha(self._read(path)[0])
        except ProjectFileError as exc:
            if exc.code != "file_not_found":
                raise
            return None

    def _decode(self, model: Mapping[str, Any]) -> bytes:
        format = model.get("format", "text")
        content = model.get("content")
        if format == "text" and isinstance(content, str):
            data = content.encode("utf-8")
        elif format == "base64" and isinstance(content, str):
            try:
                data = base64.b64decode(content, validate=True)
            except (ValueError, binascii.Error) as exc:
                raise ProjectFileError("contents_base64_invalid") from exc
        elif format == "json":
            try:
                data = (
                    json.dumps(content, ensure_ascii=False, indent=1, allow_nan=False) + "\n"
                ).encode("utf-8")
            except (TypeError, ValueError) as exc:
                raise ProjectFileError("contents_json_invalid") from exc
        else:
            raise ProjectFileError("contents_model_invalid")
        if len(data) > self.max_file_bytes:
            raise ProjectFileError("file_size_limit_exceeded", status_code=413)
        return data

    def _notify(self, result: dict[str, Any], action: str) -> None:
        if self.on_change is not None:
            try:
                self.on_change(
                    {"action": action, "path": result["path"], "hash": result.get("hash"), **result}
                )
            except Exception as exc:
                result.setdefault("blockers", []).append("file_saved_change_notification_pending")
                result["notification_error"] = type(exc).__name__


def _safe_mkdir(path: Path) -> None:
    for ancestor in [path, *path.parents]:
        if ancestor.is_symlink():
            raise ProjectFileError("file_revision_path_symlink")
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not path.is_dir():
        raise ProjectFileError("file_revision_path_not_directory")


def _sensitive(path: str) -> bool:
    name = PurePosixPath(path).name.upper()
    return (
        name.startswith("POTCAR")
        or name in {"ID_RSA", "ID_ED25519", "ID_ECDSA"}
        or name.endswith((".PEM", ".KEY"))
    )


def _stat_identity(info: os.stat_result | None) -> tuple[int, int, int, int, int] | None:
    return (
        (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        if info
        else None
    )


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat()


def _timestamp(value: float) -> str:
    return datetime.fromtimestamp(value, UTC).isoformat()
