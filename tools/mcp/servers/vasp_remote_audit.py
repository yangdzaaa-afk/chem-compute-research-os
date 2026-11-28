from __future__ import annotations

import hashlib
import json
import re
import shutil
import tempfile
from collections.abc import Callable
from pathlib import Path
from posixpath import join as remote_join

from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
)
from chem_mcp_shared import (
    MAX_REMOTE_SNAPSHOT_DECODE_BYTES,
    MAX_REMOTE_SNAPSHOT_FILE_BYTES,
    PROJECT_ROOT,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    RemotePathProbeMarker,
    RemoteSnapshotDecodeError,
    decode_remote_snapshot_stdout,
    extract_remote_path_probe_marker,
    fetch_remote_file_snapshot,
    is_remote_sensitive_content_name,
    normalize_remote_target,
    optional_string,
    project_remote_snapshot_transport,
    project_transport_receipt,
    quote_linux,
    quote_linux_args,
    remote_project_root_for_target,
    remote_read_path_blocker,
)
from chem_mcp_shared import run_remote_snapshot_process as shared_run_remote_snapshot_process

REMOTE_VASP_AUDIT_FILES = [
    "INCAR",
    "KPOINTS",
    "POSCAR",
    "POTCAR",
    "candidate-source.json",
    "OUTCAR",
    "OSZICAR",
    "CONTCAR",
    "WAVECAR",
    "CHGCAR",
    "AECCAR0",
    "AECCAR1",
    "AECCAR2",
    "LOCPOT",
    "vasp.err",
    "sub.vasp",
    "vasprun.xml",
    "metadata.json",
    "run_metadata.json",
    "runbook.md",
]


ReadMetadata = Callable[[Path, object | None], JsonDict]
CollectDependencies = Callable[[JsonDict, JsonDict], list[JsonDict]]
Slugify = Callable[[str], str]
LocalAudit = Callable[[JsonDict], JsonDict]


def run_remote_compute_task_audit(
    arguments: JsonDict,
    *,
    local_audit: LocalAudit,
    read_metadata: ReadMetadata,
    collect_dependencies: CollectDependencies,
    slugify: Slugify,
) -> JsonDict:
    source_workdir = str(arguments["workdir"])
    target = normalize_remote_target(optional_string(arguments.get("target")))
    with tempfile.TemporaryDirectory(prefix="chem_compute_vasp_remote_audit_") as temp_dir:
        snapshot_root = Path(temp_dir).resolve() / safe_snapshot_dir_name(
            remote_path_name(source_workdir)
        )
        snapshot = snapshot_remote_vasp_workdir(
            source_workdir=source_workdir,
            snapshot_root=snapshot_root,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            arguments=arguments,
            read_metadata=read_metadata,
            collect_dependencies=collect_dependencies,
            remote_root=optional_string(arguments.get("remote_root")),
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if isinstance(item, dict) and item.get("name")
        }
        if vibration := snapshot["execution"].get("vibration_snapshot"):
            local_arguments["vibration_snapshot"] = vibration
        if arguments.get("campaign_root"):
            local_arguments["campaign_root"] = str(snapshot["local_campaign_root"])
        if local_arguments.get("metadata_path"):
            local_arguments["metadata_path"] = Path(str(local_arguments["metadata_path"])).name
        rewrite_remote_dependency_paths(local_arguments, snapshot)
        result = local_audit(local_arguments)
        result["backend"] = "remote"
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote_audit_section"] = result["remote"]
        result["remote"] = {
            "status": snapshot["status"],
            "target": target,
            "source_workdir": source_workdir,
            "snapshot_workdir": str(snapshot["local_workdir"]),
            "files": snapshot["files"],
            "execution": snapshot["execution"],
        }
        if (section := (result.get("sections") or {}).get("vibration")) and (name := section.get("source_name")):
            section["source"] = remote_join(source_workdir, "vib", name)
        return result


def remote_path_name(path: str) -> str:
    normalized = path.rstrip("/\\")
    if not normalized:
        return "task"
    return re.split(r"[\\/]", normalized)[-1] or "task"


def safe_snapshot_dir_name(name: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._-")
    return safe or "task"


def snapshot_remote_vasp_workdir(
    *,
    source_workdir: str,
    snapshot_root: Path,
    target: str | None,
    fixture_mode: str | None,
    max_file_bytes: int,
    read_metadata: ReadMetadata,
    collect_dependencies: CollectDependencies,
    arguments: JsonDict | None = None,
    remote_root: str | None = None,
) -> JsonDict:
    local_workdir = snapshot_root
    local_workdir.mkdir(parents=True, exist_ok=True)
    execution: JsonDict
    if fixture_mode == "local_snapshot":
        source = Path(source_workdir).resolve()
        dependency_fetches = local_fixture_dependency_fetches(
            source=source,
            destination_parent=local_workdir.parent,
            arguments=arguments or {},
            read_metadata=read_metadata,
            collect_dependencies=collect_dependencies,
        )
        file_metadata = copy_vasp_snapshot_tree(
            source,
            local_workdir,
            arguments=arguments or {},
            read_metadata=read_metadata,
            collect_dependencies=collect_dependencies,
            max_file_bytes=max_file_bytes,
        )
        write_snapshot_sidecar(local_workdir, file_metadata)
        local_campaign_root = local_workdir.parent
        execution = {
            "status": "fixture",
            "mode": fixture_mode,
            "dependency_fetches": dependency_fetches,
            "file_metadata": file_metadata,
        }
        execution = project_transport_receipt(
            execution,
            operation=TransportOperation.SNAPSHOT,
            execution_location=TransportExecutionLocation.LOCAL_SNAPSHOT,
            transport=TransportKind.SNAPSHOT_REPLAY,
            target=None,
            client_workdir=str(PROJECT_ROOT),
            observations=(
                TransportPathObservation(
                    logical_name="vasp_snapshot_workdir",
                    path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                    requested_path=source_workdir,
                    resolved_path=str(source),
                    local_materialization_path=str(local_workdir.resolve()),
                    missing_policy=TransportMissingPolicy.REQUIRED,
                    status=TransportPathStatus.OBSERVED,
                    exists=True,
                ),
            ),
        )
    else:
        execution = fetch_remote_vasp_files(
            source_workdir=source_workdir,
            target=target,
            destination=local_workdir,
            max_file_bytes=max_file_bytes,
            remote_root=remote_root,
        )
        local_campaign_root = local_workdir.parent
        execution["dependency_fetches"] = fetch_remote_declared_dependency_dirs(
            local_workdir=local_workdir,
            source_workdir=source_workdir,
            target=target,
            max_file_bytes=max_file_bytes,
            read_metadata=read_metadata,
            arguments=arguments or {},
        )
    if arguments and arguments.get("include_vibration_snapshot") and execution.get("status") in {
        "fixture", "completed",
    }:
        destination = local_workdir / "vib"
        names = ("OUTCAR", "OUTCAR-")
        if fixture_mode == "local_snapshot":
            source_vib = source / "vib"
            metadata = {}
            for name in names:
                path = (source_vib / name).resolve()
                if not path.is_relative_to(source) or not path.is_file():
                    continue
                size = path.stat().st_size
                metadata[name] = {"exists": True, "fetched": size <= max_file_bytes}
                if size <= max_file_bytes:
                    destination.mkdir(exist_ok=True)
                    shutil.copy2(path, destination / name)
                else:
                    destination.mkdir(exist_ok=True)
                    with path.open("rb") as stream:
                        stream.seek(-min(size, 200_000), 2)
                        (destination / f"{name}.tail").write_bytes(stream.read(200_000))
            vibration = {"status": "fixture", "file_metadata": metadata}
        else:
            vibration = fetch_remote_file_snapshot(
                source_workdir=remote_join(source_workdir, "vib"),
                filenames=list(names),
                target=target,
                destination=destination,
                max_file_bytes=max_file_bytes,
                remote_root=remote_root,
                tool_id="remote-vasp-audit-vibration-snapshot",
            )
        execution["vibration_snapshot"] = {
            key: vibration[key] for key in ("status", "failure_class", "file_metadata")
            if key in vibration
        }
    rewrite_snapshot_metadata(local_workdir, source_workdir)
    result: JsonDict = {
        "status": "ok" if execution.get("status") in {"fixture", "completed"} else "failed",
        "source_workdir": source_workdir,
        "local_workdir": local_workdir,
        "local_campaign_root": local_campaign_root,
        "files": snapshot_file_manifest(local_workdir, execution.get("file_metadata", {})),
        "execution": execution,
    }
    if isinstance(execution.get("transport_receipt"), dict):
        for key in ("execution_location", "transport", "target", "client_workdir"):
            result[key] = execution.get(key)
        result["transport_receipt"] = execution["transport_receipt"]
    return result


def copy_vasp_snapshot_tree(
    source: Path,
    destination: Path,
    *,
    arguments: JsonDict,
    read_metadata: ReadMetadata,
    collect_dependencies: CollectDependencies,
    max_file_bytes: int = 2_000_000,
) -> JsonDict:
    destination_parent = destination.parent
    primary_metadata: JsonDict = {}
    for task_dir in [
        source,
        *local_parent_dependency_dirs(
            source,
            read_metadata=read_metadata,
            collect_dependencies=collect_dependencies,
            arguments=arguments,
        ),
    ]:
        target_dir = destination_parent / task_dir.name
        target_dir.mkdir(parents=True, exist_ok=True)
        file_metadata: JsonDict = {}
        for name in REMOTE_VASP_AUDIT_FILES:
            src = task_dir / name
            if src.exists() and src.is_file():
                size = src.stat().st_size
                sha256 = hashlib.sha256(src.read_bytes()).hexdigest()
                if is_remote_sensitive_content_name(name):
                    file_metadata[name] = {
                        "exists": True,
                        "size": size,
                        "sha256": sha256,
                        "fetched": False,
                        "reason": "metadata_only",
                    }
                    if name == "POTCAR":
                        file_metadata[name]["dataset_end_count"] = len(
                            re.findall(
                                r"(?im)^\s*End of Dataset\s*$",
                                src.read_bytes().decode("latin-1"),
                            )
                        )
                        file_metadata[name]["summary"] = [
                            line
                            for line in src.read_text(
                                encoding="utf-8", errors="replace"
                            ).splitlines()
                            if re.match(r"^\s*(?:VRHFIN|TITEL)\s*=", line)
                        ]
                    continue
                if size > max_file_bytes:
                    file_metadata[name] = {"exists": True, "size": size, "sha256": sha256}
                    if name in {"POSCAR", "CONTCAR", "KPOINTS", "INCAR"}:
                        shutil.copy2(src, target_dir / name)
                        file_metadata[name]["fetched"] = True
                        file_metadata[name]["reason"] = "fetched"
                    else:
                        tail_bytes = src.read_bytes()[-max_file_bytes:]
                        file_metadata[name]["fetched"] = False
                        file_metadata[name]["reason"] = "oversized"
                        file_metadata[name]["tail"] = tail_bytes.decode("utf-8", errors="replace")
                else:
                    shutil.copy2(src, target_dir / name)
                    file_metadata[name] = {
                        "exists": True,
                        "size": size,
                        "sha256": sha256,
                        "fetched": True,
                    }
            else:
                file_metadata[name] = {"exists": False, "size": None, "fetched": False}
        write_snapshot_sidecar(target_dir, file_metadata)
        if task_dir.resolve() == source.resolve():
            primary_metadata = file_metadata
    return primary_metadata


def local_fixture_dependency_fetches(
    *,
    source: Path,
    destination_parent: Path,
    arguments: JsonDict,
    read_metadata: ReadMetadata,
    collect_dependencies: CollectDependencies,
) -> list[JsonDict]:
    fetches = []
    for dependency_dir in local_parent_dependency_dirs(
        source,
        read_metadata=read_metadata,
        collect_dependencies=collect_dependencies,
        arguments=arguments,
    ):
        fetches.append(
            {
                "source_workdir": str(dependency_dir),
                "snapshot_workdir": str(destination_parent / dependency_dir.name),
                "status": "fixture",
                "failure_class": None,
            }
        )
    return fetches


def local_parent_dependency_dirs(
    workdir: Path,
    *,
    read_metadata: ReadMetadata,
    collect_dependencies: CollectDependencies,
    arguments: JsonDict | None = None,
) -> list[Path]:
    metadata = read_metadata(workdir, None)
    parent_dirs: list[Path] = []
    for dependency in collect_dependencies(arguments or {}, metadata):
        raw_workdir = dependency.get("workdir")
        if raw_workdir:
            path = Path(str(raw_workdir))
            if path.exists() and path.is_dir():
                parent_dirs.append(path.resolve())
    return parent_dirs


def fetch_remote_declared_dependency_dirs(
    *,
    local_workdir: Path,
    source_workdir: str,
    target: str | None,
    max_file_bytes: int,
    read_metadata: ReadMetadata,
    arguments: JsonDict,
) -> list[JsonDict]:
    metadata = read_metadata(local_workdir, None)
    fetches: list[JsonDict] = []
    seen: set[str] = {source_workdir}
    for remote_dependency in declared_remote_dependency_workdirs(metadata, arguments):
        if remote_dependency in seen:
            continue
        seen.add(remote_dependency)
        destination = local_workdir.parent / Path(remote_dependency).name
        result = fetch_remote_vasp_files(
            source_workdir=remote_dependency,
            target=target,
            destination=destination,
            max_file_bytes=max_file_bytes,
        )
        fetches.append(
            {
                "source_workdir": remote_dependency,
                "snapshot_workdir": str(destination),
                "status": result.get("status"),
                "failure_class": result.get("failure_class"),
            }
        )
    return fetches


def declared_remote_dependency_workdirs(
    metadata: JsonDict, arguments: JsonDict | None = None
) -> list[str]:
    workdirs: list[str] = []
    arguments = arguments or {}
    argument_parent = optional_string(arguments.get("parent_workdir"))
    if argument_parent:
        workdirs.append(argument_parent)
    parent_workdir = optional_string(metadata.get("parent_workdir"))
    if parent_workdir:
        workdirs.append(parent_workdir)
    raw_dependencies = list(argument_dependency_workdirs(arguments))
    metadata_dependencies = metadata.get("dependencies") or []
    if isinstance(metadata_dependencies, dict):
        metadata_dependencies = list(metadata_dependencies.values())
    if isinstance(metadata_dependencies, list):
        raw_dependencies.extend(metadata_dependencies)
    if isinstance(raw_dependencies, dict):
        raw_dependencies = list(raw_dependencies.values())
    if isinstance(raw_dependencies, list):
        for dependency in raw_dependencies:
            if not isinstance(dependency, dict):
                continue
            raw_workdir = optional_string(dependency.get("workdir") or dependency.get("path"))
            if raw_workdir:
                workdirs.append(raw_workdir)
    return list(dict.fromkeys(workdirs))


def argument_dependency_workdirs(arguments: JsonDict) -> list[JsonDict]:
    raw_dependencies = arguments.get("dependencies") or []
    if isinstance(raw_dependencies, dict):
        raw_dependencies = list(raw_dependencies.values())
    if not isinstance(raw_dependencies, list):
        return []
    return [dependency for dependency in raw_dependencies if isinstance(dependency, dict)]


def fetch_remote_vasp_files(
    *,
    source_workdir: str,
    target: str | None,
    destination: Path,
    max_file_bytes: int,
    decode_total_limit_bytes: int = MAX_REMOTE_SNAPSHOT_DECODE_BYTES,
    decode_file_limit_bytes: int = MAX_REMOTE_SNAPSHOT_FILE_BYTES,
    remote_root: str | None = None,
) -> JsonDict:
    # Prefer the caller's project root; fall back to the global configuration.
    configured_root, root_error = remote_project_root_for_target(target, fallback_root=REMOTE_PROJECT_ROOT)
    effective_root = (remote_root or "").strip() or configured_root
    if not effective_root:
        return project_remote_snapshot_transport(
            {
                "status": "BLOCK",
                "failure_class": "remote_read_policy",
                "blockers": [root_error or "remote_root_not_configured"],
                "source_workdir": source_workdir,
                "configuration_hint": "Set CHEM_REMOTE_PROJECT_ROOTS for this target or pass remote_root.",
            },
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=RemotePathProbeMarker(
                status=TransportPathStatus.FAILED,
                resolved_path=None,
                failure_class=root_error or "remote_root_not_configured",
            ),
            materialized=False,
            logical_name="vasp_snapshot_workdir",
            limitations=("target_root_not_configured",),
        )
    blocker = remote_read_path_blocker(source_workdir, remote_root=effective_root)
    if blocker:
        return project_remote_snapshot_transport(
            {
                "status": "BLOCK",
                "failure_class": "remote_read_policy",
                "blockers": [blocker],
                "source_workdir": source_workdir,
            },
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=RemotePathProbeMarker(
                status=TransportPathStatus.FAILED,
                resolved_path=None,
                failure_class=blocker,
            ),
            materialized=False,
            logical_name="vasp_snapshot_workdir",
            limitations=("transport_not_invoked_local_policy_block",),
        )
    script = build_remote_vasp_snapshot_script(source_workdir, max_file_bytes)
    result = run_remote_snapshot_process(
        target=target,
        remote_command="bash -lc "
        + quote_linux(script)
        + " -- "
        + quote_linux_args([effective_root, source_workdir]),
        timeout_seconds=120,
        tool_id="remote-vasp-audit-snapshot",
        side_effect_level="P3_remote_read",
    )
    marker, cleaned_stderr = extract_remote_path_probe_marker(str(result.get("stderr") or ""))
    result = {**result, "stderr": cleaned_stderr}
    if result.get("status") != "completed":
        payload: JsonDict = {
            "status": result.get("status"),
            "failure_class": result.get("failure_class"),
            "stderr": cleaned_stderr,
            "exit_code": result.get("exit_code"),
        }
        if marker is not None and marker.status == TransportPathStatus.MISSING:
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_required_workdir_missing"
            payload["blockers"] = ["remote_required_workdir_missing"]
        elif marker is not None and marker.failure_class == "remote_path_root_escape":
            payload["status"] = "BLOCK"
            payload["failure_class"] = "remote_read_policy"
            payload["blockers"] = ["remote_path_root_escape"]
        return project_remote_snapshot_transport(
            payload,
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=marker,
            materialized=False,
            logical_name="vasp_snapshot_workdir",
        )
    if marker is None or marker.status != TransportPathStatus.OBSERVED:
        payload = {
            "status": "BLOCK"
            if marker is not None and marker.status == TransportPathStatus.MISSING
            else "failed",
            "failure_class": "remote_required_workdir_missing"
            if marker is not None and marker.status == TransportPathStatus.MISSING
            else marker.failure_class
            if marker is not None and marker.failure_class
            else "remote_path_probe_protocol_error",
            "stderr": cleaned_stderr,
            "exit_code": result.get("exit_code"),
        }
        if payload["status"] == "BLOCK":
            payload["blockers"] = [payload["failure_class"]]
        return project_remote_snapshot_transport(
            payload,
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=marker,
            materialized=False,
            logical_name="vasp_snapshot_workdir",
        )
    try:
        file_metadata = decode_remote_snapshot_stdout(
            str(result.get("stdout") or ""),
            destination,
            max_total_bytes=decode_total_limit_bytes,
            max_file_bytes=decode_file_limit_bytes,
        )
    except RemoteSnapshotDecodeError as exc:
        return project_remote_snapshot_transport(
            {
                "status": "BLOCK",
                "failure_class": "remote_snapshot_protocol",
                "blockers": [exc.blocker],
                "stderr": cleaned_stderr,
            },
            source_workdir=source_workdir,
            target=target,
            destination=destination,
            marker=marker,
            materialized=False,
            logical_name="vasp_snapshot_workdir",
        )
    write_snapshot_sidecar(destination, file_metadata)
    return project_remote_snapshot_transport(
        {
            "status": "completed",
            "tool_id": result.get("tool_id"),
            "env_id": result.get("env_id"),
            "duration_seconds": result.get("duration_seconds"),
            "file_metadata": file_metadata,
            "stderr": cleaned_stderr,
            "client_workdir": result.get("client_workdir"),
        },
        source_workdir=source_workdir,
        target=target,
        destination=destination,
        marker=marker,
        materialized=True,
        logical_name="vasp_snapshot_workdir",
    )


def write_snapshot_sidecar(destination: Path, file_metadata: JsonDict) -> None:
    if not file_metadata:
        return
    destination.mkdir(parents=True, exist_ok=True)
    write_remote_tail_proxy_files(destination, file_metadata)
    write_potcar_symbol_proxy_file(destination, file_metadata)
    (destination / ".chem_remote_snapshot_manifest.json").write_text(
        json.dumps({"files": file_metadata}, ensure_ascii=False, sort_keys=True),
        encoding="utf-8",
    )


def write_remote_tail_proxy_files(destination: Path, file_metadata: JsonDict) -> None:
    for name, metadata in file_metadata.items():
        if not isinstance(metadata, dict):
            continue
        if not metadata.get("exists") or metadata.get("fetched"):
            continue
        tail_text = metadata.get("tail")
        if not isinstance(tail_text, str) or not tail_text:
            continue
        (destination / f"{name}.tail").write_text(tail_text, encoding="utf-8", errors="replace")


def write_potcar_symbol_proxy_file(destination: Path, file_metadata: JsonDict) -> None:
    metadata = file_metadata.get("POTCAR")
    if not isinstance(metadata, dict):
        return
    summary = metadata.get("summary")
    if not isinstance(summary, list):
        return
    safe_lines = [
        line
        for line in summary
        if isinstance(line, str) and re.fullmatch(r"\s*(?:VRHFIN|TITEL)\s*=\s*[^\r\n]*", line)
    ]
    if safe_lines:
        (destination / "POTCAR.symbols").write_text("\n".join(safe_lines) + "\n", encoding="utf-8")


def run_remote_snapshot_process(
    *,
    target: str | None,
    remote_command: str,
    timeout_seconds: int,
    tool_id: str,
    side_effect_level: str,
) -> JsonDict:
    return shared_run_remote_snapshot_process(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        tool_id=tool_id,
        side_effect_level=side_effect_level,
    )


def build_remote_vasp_snapshot_script(source_workdir: str, max_file_bytes: int) -> str:
    from chem_mcp_shared import build_remote_file_snapshot_script

    return build_remote_file_snapshot_script(
        source_workdir, REMOTE_VASP_AUDIT_FILES, max_file_bytes
    )


def snapshot_file_manifest(workdir: Path, file_metadata: JsonDict | None = None) -> list[JsonDict]:
    file_metadata = file_metadata or {}
    files: list[JsonDict] = []
    for name in REMOTE_VASP_AUDIT_FILES:
        path = workdir / name
        raw_metadata = file_metadata.get(name)
        metadata: JsonDict = raw_metadata if isinstance(raw_metadata, dict) else {}
        exists = path.exists() or bool(metadata.get("exists"))
        files.append(
            {
                "name": name,
                "exists": exists,
                "size": path.stat().st_size
                if path.exists() and path.is_file()
                else metadata.get("size"),
                "fetched": path.exists() if exists else False,
                "remote_reason": metadata.get("reason"),
                "sha256": metadata.get("sha256"),
                "summary": metadata.get("summary"),
                "dataset_end_count": metadata.get("dataset_end_count"),
            }
        )
    return files


def rewrite_snapshot_metadata(local_workdir: Path, source_workdir: str) -> None:
    metadata_path = local_workdir / "metadata.json"
    if not metadata_path.exists():
        return
    try:
        metadata = json.loads(metadata_path.read_text(encoding="utf-8", errors="replace"))
    except json.JSONDecodeError:
        return
    if not isinstance(metadata, dict):
        return
    source_parent = Path(source_workdir).parent
    rewrite_metadata_dependency_paths(metadata, source_parent, local_workdir.parent)
    metadata_path.write_text(json.dumps(metadata), encoding="utf-8")


def rewrite_metadata_dependency_paths(
    metadata: JsonDict, source_parent: Path, local_parent: Path
) -> None:
    if metadata.get("parent_workdir"):
        metadata["parent_workdir"] = rewrite_dependency_workdir(
            str(metadata["parent_workdir"]), source_parent, local_parent
        )
    dependencies = metadata.get("dependencies")
    if isinstance(dependencies, list):
        for dependency in dependencies:
            if isinstance(dependency, dict) and dependency.get("workdir"):
                dependency["workdir"] = rewrite_dependency_workdir(
                    str(dependency["workdir"]), source_parent, local_parent
                )


def rewrite_dependency_workdir(raw_workdir: str, source_parent: Path, local_parent: Path) -> str:
    dependency_name = Path(raw_workdir).name
    source_name = source_parent.name
    if dependency_name and source_name:
        return str(local_parent / dependency_name)
    return raw_workdir


def rewrite_remote_dependency_paths(arguments: JsonDict, snapshot: JsonDict) -> None:
    source_parent = Path(str(snapshot["source_workdir"])).parent
    local_parent = Path(str(snapshot["local_workdir"])).parent
    if arguments.get("parent_workdir"):
        arguments["parent_workdir"] = rewrite_dependency_workdir(
            str(arguments["parent_workdir"]), source_parent, local_parent
        )
    dependencies = arguments.get("dependencies")
    if isinstance(dependencies, list):
        rewritten = []
        for dependency in dependencies:
            if isinstance(dependency, dict):
                copy = dict(dependency)
                if copy.get("workdir"):
                    copy["workdir"] = rewrite_dependency_workdir(
                        str(copy["workdir"]), source_parent, local_parent
                    )
                rewritten.append(copy)
        arguments["dependencies"] = rewritten
