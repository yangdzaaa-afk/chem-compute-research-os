"""Daily file copy/read operations for local, MinIO and mirrored projects."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Any

from chem_compute_core.service_backends import ProjectServices

from chem_compute_ops.s3_artifact_store import S3FileTransfer
from chem_compute_ops.service_backends import ServiceRuntime, file_digest


def project_path(runtime: ServiceRuntime, value: str, *, existing: bool = True) -> Path:
    candidate = Path(value)
    candidate = candidate if candidate.is_absolute() else runtime.project / candidate
    resolved = candidate.resolve(strict=existing)
    if not resolved.is_relative_to(runtime.project):
        raise ValueError("file_path_outside_project")
    if any(part.is_symlink() for part in (candidate, *candidate.parents)):
        raise ValueError("project_file_symlink_not_supported")
    return resolved


def copy_file(source: Path, destination: Path, expected: str) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if file_digest(destination) != expected:
            raise ValueError("local_object_hash_mismatch")
        return
    descriptor, name = tempfile.mkstemp(dir=destination.parent, prefix=".copy-")
    temporary = Path(name)
    try:
        with os.fdopen(descriptor, "wb") as target, source.open("rb") as content:
            shutil.copyfileobj(content, target)
        if file_digest(temporary) != expected:
            raise ValueError("source_changed_during_copy")
        os.replace(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)


def put_file(runtime: ServiceRuntime, source: Path, settings: ProjectServices) -> dict[str, Any]:
    runtime.store(write=True)
    sha = file_digest(source)
    artifact_id = "file." + sha
    old = runtime.read("service_file", artifact_id)
    receipt: dict[str, Any] = (
        old.payload
        if old
        else {
            "artifact_id": artifact_id,
            "sha256": sha,
            "size": source.stat().st_size,
            "locations": [],
            "sources": [],
        }
    )
    relative = source.relative_to(runtime.project).as_posix()
    if relative not in receipt["sources"]:
        receipt["sources"].append(relative)
    failures: list[dict[str, str]] = []
    for backend in ["local", "minio"] if settings.artifacts == "mirror" else [settings.artifacts]:
        try:
            if backend == "local":
                directory = runtime.directory
                if directory is None:
                    raise ValueError("CHEM_COMPUTE_EVIDENCE_ROOT_required")
                path = directory / "objects" / sha[:2] / sha
                copy_file(source, path, sha)
                location = {"backend": "local", "path": str(path)}
            else:
                connection = runtime.connection("minio", settings.minio_profile)
                key = f"projects/{runtime.project_id}/objects/{sha[:2]}/{sha}"
                client = runtime.s3(settings.minio_profile)
                try:
                    S3FileTransfer(client, connection.bucket).put_file(
                        source, key=key, expected_sha256=sha
                    )
                finally:
                    client.close()
                location = {
                    "backend": "minio",
                    "profile": settings.minio_profile,
                    "endpoint": connection.endpoint,
                    "bucket": connection.bucket,
                    "key": key,
                }
                runtime.verified_use(
                    "minio", settings.minio_profile, "file_put_readback_sha256", artifact_id
                )
            if location not in receipt["locations"]:
                receipt["locations"].append(location)
            runtime.save("service_file", artifact_id, receipt)
        except Exception as exc:
            failures.append({"backend": backend, "error_type": type(exc).__name__})
    return {
        "status": "partial" if receipt["locations"] and failures else "error" if failures else "ok",
        "receipt": receipt,
        "failures": failures,
        "source_preserved": True,
    }


def verify_location(runtime: ServiceRuntime, location: dict[str, Any], sha: str) -> None:
    if location["backend"] == "local":
        if file_digest(Path(location["path"])) != sha:
            raise ValueError("local_object_hash_mismatch")
    else:
        connection = runtime.connection("minio", location["profile"])
        if connection.endpoint != location["endpoint"]:
            raise ValueError("stored_service_endpoint_changed")
        client = runtime.s3(location["profile"])
        try:
            S3FileTransfer(client, location["bucket"]).verify(location["key"], sha)
        finally:
            client.close()


def file_action(runtime: ServiceRuntime, action: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if action == "put":
        source = project_path(runtime, arguments["source"])
        if not source.is_file():
            raise ValueError("source_requires_file")
        return put_file(runtime, source, runtime.settings())
    if action == "list":
        store = runtime.store()
        rows = store.read_scope("service_file", limit=10000) if store else []
        return {"status": "ok", "files": [row.payload for row in rows]}
    record = runtime.read("service_file", arguments["artifact_id"])
    if record is None:
        raise ValueError("file_receipt_not_found")
    if action == "inspect":
        return {"status": "ok", "receipt": record.payload}
    if action != "get":
        raise ValueError("unknown_file_action")
    destination = project_path(runtime, arguments["destination"], existing=False)
    if destination.exists():
        raise ValueError("download_destination_already_exists")
    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, name = tempfile.mkstemp(dir=destination.parent, prefix=".download-")
    os.close(descriptor)
    temporary = Path(name)
    failures: list[dict[str, str]] = []
    try:
        for location in record.payload["locations"]:
            try:
                if location["backend"] == "local":
                    verify_location(runtime, location, record.payload["sha256"])
                    shutil.copyfile(location["path"], temporary)
                else:
                    connection = runtime.connection("minio", location["profile"])
                    if connection.endpoint != location["endpoint"]:
                        raise ValueError("stored_service_endpoint_changed")
                    client = runtime.s3(location["profile"])
                    try:
                        S3FileTransfer(client, location["bucket"]).download(
                            location["key"], temporary, record.payload["sha256"]
                        )
                    finally:
                        client.close()
                if file_digest(temporary) != record.payload["sha256"]:
                    raise ValueError("download_hash_mismatch")
                # Exclusive creation preserves a file created during the download.
                with destination.open("xb") as output, temporary.open("rb") as content:
                    shutil.copyfileobj(content, output)
                return {
                    "status": "ok",
                    "destination": str(destination),
                    "sha256": record.payload["sha256"],
                    "backend": location["backend"],
                    "fallback_failures": failures,
                }
            except FileExistsError:
                raise ValueError("download_destination_already_exists") from None
            except Exception as exc:
                failures.append({"backend": location["backend"], "error_type": type(exc).__name__})
        return {"status": "error", "error": "no_verified_file_copy", "failures": failures}
    finally:
        temporary.unlink(missing_ok=True)
