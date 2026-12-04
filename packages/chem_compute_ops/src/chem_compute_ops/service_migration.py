"""Non-destructive backend migration: preview, resume, verify, activate, rollback."""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from chem_compute_core.service_backends import ProjectServices, SearchSnapshot

from chem_compute_ops.service_backends import ServiceRuntime, digest, file_digest
from chem_compute_ops.service_files import project_path, put_file, verify_location
from chem_compute_ops.service_search import (
    install_snapshot,
    source_snapshot,
)


def inventory(source: Path, runtime: ServiceRuntime) -> list[dict[str, Any]]:
    paths = sorted(source.rglob("*")) if source.is_dir() else [source]
    return [
        {
            "source": path.relative_to(runtime.project).as_posix(),
            "sha256": file_digest(path),
            "size": path.stat().st_size,
        }
        for path in paths
        if path.is_file()
        and not path.is_symlink()
        and not any(part in {".git", ".venv", "node_modules"} for part in path.parts)
    ]


def public_migration(state: dict[str, Any]) -> dict[str, Any]:
    return {
        **{
            key: value
            for key, value in state.items()
            if key not in {"snapshot", "inventory", "completed"}
        },
        "inventory": state["inventory"][:100],
        "inventory_count": len(state["inventory"]),
        "completed_count": len(state["completed"]),
        "preview_truncated": len(state["inventory"]) > 100,
    }


def migration_action(runtime: ServiceRuntime, action: str, arguments: dict[str, Any]) -> dict[str, Any]:
    if action == "plan":
        source = project_path(runtime, arguments["source"])
        kind = arguments.get("kind", "files")
        if kind not in {"files", "search"}:
            raise ValueError("unsupported_migration_kind")
        current = runtime.read("service_settings", "current")
        previous = runtime.settings()
        target = ProjectServices.model_validate({**previous.model_dump(), **arguments["settings"]})
        items = inventory(source, runtime)
        if not items:
            raise ValueError("migration_source_empty")
        state: dict[str, Any] = {
            "migration_id": "migration." + uuid.uuid4().hex,
            "phase": "planned",
            "kind": kind,
            "source": str(source),
            "format": arguments.get("format", "documents"),
            "inventory": items,
            "source_fingerprint": digest(items),
            "previous_settings": previous.model_dump(mode="json"),
            "previous_revision": current.revision if current else 0,
            "target_settings": target.model_dump(mode="json"),
            "completed": [],
            "source_preserved": True,
            "automatic_deletion": False,
        }
        if kind == "search" and state["format"] in {"sqlite", "jsonl"}:
            # Validate reusable vectors before any target write or API request.
            snapshot = source_snapshot(
                runtime, source, state["format"], target.model_dump()["embedding"]
            )
            state["snapshot"] = snapshot.model_dump(mode="json")
        runtime.save("service_migration", state["migration_id"], state)
        return {"status": "ok", **public_migration(state), "target_writes_performed": False}
    record = runtime.read("service_migration", arguments["migration_id"])
    if not record:
        raise ValueError("migration_not_found")
    state = record.payload
    target = ProjectServices.model_validate(state["target_settings"])
    if action == "status":
        return {"status": "ok", **public_migration(state)}
    if action == "apply":
        if state["phase"] in {"active", "activating", "rolling_back", "rolled_back"}:
            raise ValueError("migration_already_activated_or_rolled_back")
        if digest(inventory(Path(state["source"]), runtime)) != state["source_fingerprint"]:
            raise ValueError("migration_source_changed_replan_required")
        state["phase"] = "copying"
        runtime.save("service_migration", state["migration_id"], state)
        if state["kind"] == "files":
            for item in state["inventory"]:
                source = project_path(runtime, item["source"])
                if file_digest(source) != item["sha256"]:
                    raise ValueError("migration_source_changed_replan_required")
                # Repeating a completed item verifies/repairs the copy after interruption.
                result = put_file(runtime, source, target)
                if result["status"] != "ok":
                    state.update(phase="partial", failures=result["failures"])
                    runtime.save("service_migration", state["migration_id"], state)
                    return {"status": "partial", **public_migration(state)}
                if item["source"] not in state["completed"]:
                    state["completed"].append(item["source"])
                runtime.save("service_migration", state["migration_id"], state)
        else:
            snapshot = (
                SearchSnapshot.model_validate(state["snapshot"])
                if state.get("snapshot")
                else source_snapshot(
                    runtime,
                    Path(state["source"]),
                    state["format"],
                    target.model_dump()["embedding"],
                )
            )
            state["snapshot"] = snapshot.model_dump(mode="json")
            result = install_snapshot(runtime, snapshot, target)
            target = target.model_copy(update={"index_id": result["index_id"]})
            state["target_settings"] = target.model_dump(mode="json")
            state["completed"] = [row.vector_id for row in snapshot.records]
        state["phase"] = "copied"
        runtime.save("service_migration", state["migration_id"], state)
        return {"status": "ok", **public_migration(state), "activated": False}
    if action in {"verify", "activate"}:
        if state["phase"] not in {"copied", "verified", "activating", "active"}:
            raise ValueError("migration_not_ready_for_verification")
        verify_migration(runtime, state, target)
        if action == "activate":
            if state["phase"] == "active":
                return {"status": "ok", **public_migration(state)}
            current = runtime.read("service_settings", "current")
            already_switched = (
                state["phase"] == "activating"
                and current is not None
                and current.revision == state["previous_revision"] + 1
                and current.payload == target.model_dump(mode="json")
            )
            state["phase"] = "activating"
            runtime.save("service_migration", state["migration_id"], state)
            result = (
                {"revision": current.revision}
                if already_switched and current is not None
                else runtime.configure(
                    target.model_dump(mode="json"), expected_revision=state["previous_revision"]
                )
            )
            state["active_revision"] = result["revision"]
            state["phase"] = "active"
        elif state["phase"] not in {"active", "activating"}:
            state["phase"] = "verified"
        runtime.save("service_migration", state["migration_id"], state)
        return {"status": "ok", **public_migration(state)}
    if action == "rollback":
        if state["phase"] == "rolled_back":
            return {"status": "ok", **public_migration(state)}
        if state["phase"] not in {"active", "rolling_back"}:
            raise ValueError("only_active_migration_can_rollback")
        current = runtime.read("service_settings", "current")
        already_switched = (
            state["phase"] == "rolling_back"
            and current is not None
            and current.revision == state["active_revision"] + 1
            and current.payload == state["previous_settings"]
        )
        state["phase"] = "rolling_back"
        runtime.save("service_migration", state["migration_id"], state)
        if not already_switched:
            runtime.configure(
                state["previous_settings"], expected_revision=state["active_revision"]
            )
        state["phase"] = "rolled_back"
        runtime.save("service_migration", state["migration_id"], state)
        return {"status": "ok", **public_migration(state), "target_copies_retained": True}
    raise ValueError("unknown_migration_action")


def verify_migration(runtime: ServiceRuntime, state: dict[str, Any], target: ProjectServices) -> None:
    if state["kind"] == "files":
        expected = {"local", "minio"} if target.artifacts == "mirror" else {target.artifacts}
        for item in state["inventory"]:
            record = runtime.read("service_file", "file." + item["sha256"])
            if record is None:
                raise ValueError("migration_file_receipt_missing")
            locations = [
                location
                for location in record.payload["locations"]
                if location["backend"] in expected
                and (location["backend"] == "local" or location["profile"] == target.minio_profile)
            ]
            if {location["backend"] for location in locations} != expected:
                raise ValueError("migration_target_copy_missing")
            for location in locations:
                verify_location(runtime, location, item["sha256"])
    else:
        record = runtime.read("service_index", target.index_id) if target.index_id else None
        if record is None or "index." + digest(record.payload["snapshot"]) != target.index_id:
            raise ValueError("migration_index_hash_mismatch")
        if target.retrieval != "local":
            from chem_compute_ops.service_search import verify_qdrant_snapshot

            verify_qdrant_snapshot(runtime, record.payload)
