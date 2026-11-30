"""Existing VASP restart planning, dependency checks and continuation."""

from __future__ import annotations

import re
from pathlib import Path

from chem_compute_core.text_hygiene import write_text_lf
from chem_compute_vasp.daily_inputs import existing_names as existing_names
from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_mcp_shared import (
    JsonDict,
    normalize_remote_target,
    optional_string,
    quote_linux,
    run_remote_process,
)

from servers import vasp_remote_audit
from servers.vasp_remote_audit import remote_path_name, safe_snapshot_dir_name


def vasp_restart_plan(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    raw_workdir = str(arguments["workdir"])
    if is_remote_backend(backend):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=raw_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_restart_",
        )
        result = vasp_restart_plan(
            {
                **arguments,
                "backend": "local",
                "workdir": str(snapshot["local_workdir"]),
                "remote_file_metadata": {
                    str(item["name"]): item for item in snapshot.get("files", [])
                },
            }
        )
        result["backend"] = "remote"
        result["target"] = target
        result["workdir"] = raw_workdir
        result["source_workdir"] = raw_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "target": target,
            "source_workdir": raw_workdir,
            "snapshot_workdir": str(snapshot["local_workdir"]),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result

    workdir = Path(raw_workdir).resolve()
    target_workdir = optional_string(arguments.get("target_workdir"))
    family = normalize_task_family(str(arguments.get("task_family") or "restart"))
    remote_file_metadata = arguments.get("remote_file_metadata")
    advice = vasp_recovery_advice(workdir, remote_file_metadata=remote_file_metadata)
    files = vasp_restart_observed_files(workdir, remote_file_metadata=remote_file_metadata)
    copy_files = [
        name
        for name in ["CONTCAR", "WAVECAR", "CHGCAR", "POTCAR", "KPOINTS", "INCAR"]
        if name in files
    ]
    incar_edits = []
    if "CHGCAR" in files:
        incar_edits.append("set ICHARG = 1 when reusing charge density")
    if "WAVECAR" in files:
        incar_edits.append("set ISTART = 1 when reusing wavefunction")
    if advice["failure_class"] == "electronic_nonconvergence":
        incar_edits.extend(["increase NELM", "review ALGO/AMIX/BMIX"])
    if "zbrent_fatal_error" in advice["markers"]:
        incar_edits.extend(["reduce POTIM", "review IBRION and starting geometry"])
    return {
        "status": "ok" if advice["restart_eligible"] else "blocked",
        "backend": "local",
        "workdir": str(workdir),
        "target_workdir": target_workdir,
        "task_family": family,
        "restart_mode": advice["restart_mode"],
        "restart_eligible": advice["restart_eligible"],
        "copy_files": copy_files,
        "missing_restart_artifacts": advice["missing_restart_artifacts"],
        "incar_edits": incar_edits,
        "recommendations": advice["recommendations"],
    }


def vasp_task_dependency_dag_check(arguments: JsonDict) -> JsonDict:
    from servers.vasp_compute_audit import (
        add_audit_finding,
        collect_task_dependencies,
        compact_dependency,
        dependency_accepted,
        dependency_status,
        highest_audit_risk,
        read_vasp_metadata,
    )
    from servers.vasp_values import is_remote_backend, path_display, path_name

    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_workdir = str(arguments["workdir"])
    workdir = Path(raw_workdir).resolve() if not remote_backend else None
    metadata = {} if remote_backend else read_vasp_metadata(workdir, arguments.get("metadata_path"))
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "generic")
    )
    stage = str(arguments.get("stage") or metadata.get("stage") or family).lower()
    dependencies = collect_task_dependencies(arguments, metadata)
    findings: list[JsonDict] = []

    for dependency in dependencies:
        if str(
            dependency.get("required_status") or ""
        ).strip().lower() == "accepted" and not dependency_accepted(dependency):
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.required_parent_not_accepted",
                "BLOCK",
                dependency.get("workdir") or path_display(raw_workdir, workdir),
                compact_dependency(dependency),
                "dependency with required_status=accepted must be proven accepted",
                "Downstream VASP work cannot advance from an unknown or unaccepted parent.",
            )

    if family == "static":
        relax_parents = [
            dependency
            for dependency in dependencies
            if normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "")
            )
            in {"relax", "slab", "adsorption"}
        ]
        accepted_relax = [
            dependency for dependency in relax_parents if dependency_accepted(dependency)
        ]
        if not accepted_relax:
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.static_relax_parent_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                "static tasks must reference an accepted relax/slab/adsorption parent",
                "Static energy cannot be treated as downstream-ready without a relaxed source.",
            )
    if family in {"dos_band", "charge_post", "soc_magnetism", "hybrid"}:
        static_parents = [
            dependency
            for dependency in dependencies
            if normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "")
            )
            in {"static", "dos_band"}
        ]
        if not any(dependency_accepted(dependency) for dependency in static_parents):
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.postprocess_static_parent_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                "postprocess/electronic tasks must reference an accepted static parent",
                "Postprocess artifacts may be detached from the formal electronic source.",
            )
    if family in {"phonon", "aimd", "defect", "elastic_eos", "restart"}:
        source_families = {
            "phonon": {"relax", "slab", "adsorption", "static"},
            "aimd": {"relax", "slab", "adsorption", "static"},
            "defect": {"relax", "slab", "adsorption", "static"},
            "elastic_eos": {"relax", "static"},
            "restart": {"relax", "slab", "adsorption", "static", "restart"},
        }[family]
        source_parents = [
            dependency
            for dependency in dependencies
            if normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "")
            )
            in source_families
        ]
        same_workdir_restart = family == "restart" and has_same_workdir_restart_evidence(
            raw_workdir,
            workdir,
            remote_backend=remote_backend,
            arguments=arguments,
        )
        if not same_workdir_restart and not any(
            dependency_accepted(dependency) for dependency in source_parents
        ):
            add_audit_finding(
                findings,
                "dependency_dag",
                f"dag.{family}_source_parent_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                f"{family} tasks must reference an accepted source parent",
                "Submitted work would not be traceable to a validated upstream structure or run.",
            )
    if family == "neb":
        endpoint_count = len(
            [dependency for dependency in dependencies if dependency_accepted(dependency)]
        )
        if endpoint_count < 2:
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.neb_endpoints_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                "NEB tasks must reference at least two accepted endpoint parents",
                "Reaction path endpoints are not traceable.",
            )

    child = metadata.get("task_id") or metadata.get("logical_task_id") or path_name(raw_workdir)
    edges = [
        {
            "parent": dependency.get("task_id")
            or dependency.get("logical_task_id")
            or dependency.get("workdir"),
            "child": child,
            "parent_family": normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "unknown")
            ),
            "status": dependency_status(dependency),
        }
        for dependency in dependencies
    ]
    status = highest_audit_risk([finding["risk"] for finding in findings])
    return {
        "status": status,
        "workdir": path_display(raw_workdir, workdir),
        "backend": "remote" if remote_backend else "local",
        "task_family": family,
        "stage": stage,
        "dependencies": [compact_dependency(dependency) for dependency in dependencies],
        "edges": edges,
        "parent_count": len(dependencies),
        "findings": findings,
        "can_promote_to_success": False,
    }


def has_same_workdir_restart_evidence(
    raw_workdir: str,
    workdir: Path | None,
    *,
    remote_backend: bool,
    arguments: JsonDict,
) -> bool:
    from servers.vasp_values import path_name

    if arguments.get("parent_workdir"):
        return False
    if remote_backend:
        metadata = arguments.get("remote_file_metadata")
        if isinstance(metadata, dict):
            return any(
                bool((metadata.get(name) or {}).get("exists"))
                for name in ["CONTCAR", "STOPCAR", "WAVECAR", "CHGCAR", "OUTCAR", "OSZICAR"]
            )
        return path_name(raw_workdir) not in {"", ".", "/"}
    if workdir is None:
        return False
    return any((workdir / name).exists() for name in ["CONTCAR", "OUTCAR", "OSZICAR"])


def explicit_kpoints_mesh(arguments: JsonDict) -> object:
    for key in ["kpoints", "kpoints_mesh", "kpoint_mesh"]:
        value = arguments.get(key)
        if value is not None:
            return value
    return None


def normalize_vasp_resource_hints(arguments: JsonDict) -> JsonDict:
    raw = (
        arguments.get("resources")
        or arguments.get("resource_assumption")
        or arguments.get("resource_hints")
        or {}
    )
    if not isinstance(raw, dict):
        return {}
    resources = dict(raw)
    if "cores_per_node_assumption" not in resources and "cores_per_node" in resources:
        resources["cores_per_node_assumption"] = resources["cores_per_node"]
    return resources


def prepare_vasp_restart(arguments: JsonDict) -> JsonDict:
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    if is_remote_backend(backend):
        return prepare_vasp_restart_remote(arguments)
    return prepare_vasp_restart_local(arguments)


def prepare_vasp_restart_local(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_classification import classify_vasp_task_dir
    from servers.vasp_submit_authorization import validate_vasp_mutation_authorization

    workdir = Path(str(arguments["workdir"])).resolve()
    mode = str(arguments.get("mode") or "auto").lower()
    dry_run = bool(arguments.get("dry_run", not arguments.get("write")))
    write = bool(arguments.get("write")) and not dry_run
    classification = classify_vasp_task_dir(workdir, {})
    restart_action, blockers = choose_restart_action(workdir, mode, classification)
    authorization = (
        validate_vasp_mutation_authorization(
            arguments,
            action="prepare_vasp_restart",
            expected_artifacts=["POSCAR", "INCAR"],
        )
        if write
        else {"status": "not_required"}
    )
    if write and authorization["status"] != "authorized":
        blockers.append("authorization_ticket_required")
    planned_file_ops: list[JsonDict] = []
    planned_incar_updates = {
        str(key).upper(): str(value)
        for key, value in (arguments.get("incar_overrides") or {}).items()
    }
    if restart_action == "continue_from_contcar":
        planned_file_ops.append(
            {
                "op": "copy",
                "source": str(workdir / "CONTCAR"),
                "destination": str(workdir / "POSCAR"),
            }
        )
    elif restart_action == "clean_failed_start":
        for name in ["OUTCAR", "OSZICAR", "vasp.err", "vasprun.xml"]:
            path = workdir / name
            if path.exists():
                planned_file_ops.append({"op": "remove", "path": str(path)})
    if write and not blockers:
        apply_vasp_restart_ops(planned_file_ops)
        if planned_incar_updates:
            update_incar_settings(workdir / "INCAR", planned_incar_updates)
    return {
        "status": "blocked" if blockers else "applied" if write else "ready",
        "workdir": str(workdir),
        "mode": mode,
        "dry_run": dry_run,
        "write": write,
        "authorization": authorization,
        "side_effect_level": "P2_local_file_write" if write else "P0_readonly",
        "restart_action": restart_action,
        "blockers": blockers,
        "classification": classification,
        "planned_file_ops": planned_file_ops,
        "planned_incar_updates": planned_incar_updates,
        "scheduler_target": optional_string(arguments.get("scheduler_target")),
    }


def prepare_vasp_restart_remote(arguments: JsonDict) -> JsonDict:
    import tempfile

    from servers.vasp_compute_audit import collect_task_dependencies, read_vasp_metadata
    from servers.vasp_submit_authorization import validate_vasp_mutation_authorization

    target = normalize_remote_target(optional_string(arguments.get("target")))
    source_workdir = str(arguments["workdir"])
    temp_dir = tempfile.mkdtemp(prefix="chem_compute_vasp_restart_")
    snapshot = vasp_remote_audit.snapshot_remote_vasp_workdir(
        source_workdir=source_workdir,
        snapshot_root=Path(temp_dir) / safe_snapshot_dir_name(remote_path_name(source_workdir)),
        target=target,
        fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
        max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
        read_metadata=read_vasp_metadata,
        collect_dependencies=collect_task_dependencies,
        arguments={},
    )
    local_arguments = dict(arguments)
    local_arguments["backend"] = "local"
    local_arguments["workdir"] = str(snapshot["local_workdir"])
    local_arguments["write"] = False
    local_arguments["dry_run"] = True
    result = prepare_vasp_restart_local(local_arguments)
    result["backend"] = "remote"
    result["target"] = target
    result["source_workdir"] = source_workdir
    result["snapshot_workdir"] = str(snapshot["local_workdir"])
    result["remote"] = {
        "status": snapshot["status"],
        "files": snapshot.get("files", []),
        "execution": snapshot.get("execution", {}),
    }
    for op in result.get("planned_file_ops", []):
        if op.get("source"):
            op["source"] = replace_snapshot_prefix(
                str(op["source"]), str(snapshot["local_workdir"]), source_workdir
            )
        if op.get("destination"):
            op["destination"] = replace_snapshot_prefix(
                str(op["destination"]), str(snapshot["local_workdir"]), source_workdir
            )
        if op.get("path"):
            op["path"] = replace_snapshot_prefix(
                str(op["path"]), str(snapshot["local_workdir"]), source_workdir
            )
    result["write_supported"] = True
    if arguments.get("write") and not result.get("blockers"):
        authorization = validate_vasp_mutation_authorization(
            arguments,
            action="prepare_vasp_restart",
            expected_artifacts=["POSCAR", "INCAR"],
        )
        if authorization["status"] != "authorized":
            result["authorization"] = authorization
            result["blockers"] = sorted(
                set([*(result.get("blockers") or []), "authorization_ticket_required"])
            )
            result["side_effect_level"] = "P4_remote_write"
            result["status"] = "blocked"
            return result
        result["authorization"] = authorization
        result["side_effect_level"] = "P4_remote_write"
        execution = execute_remote_restart_plan(
            source_workdir=source_workdir,
            target=target,
            planned_file_ops=result.get("planned_file_ops", []),
            planned_incar_updates=result.get("planned_incar_updates", {}),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        )
        result["execution"] = execution
        result["status"] = "applied" if execution.get("status") == "completed" else "failed"
    elif arguments.get("write"):
        result["status"] = "blocked"
    return result


def replace_snapshot_prefix(path: str, snapshot_workdir: str, source_workdir: str) -> str:
    if path.startswith(snapshot_workdir):
        return source_workdir.rstrip("/\\") + path[len(snapshot_workdir) :].replace("\\", "/")
    return path


def execute_remote_restart_plan(
    *,
    source_workdir: str,
    target: str,
    planned_file_ops: list[JsonDict],
    planned_incar_updates: JsonDict,
    timeout_seconds: int,
) -> JsonDict:
    script = build_remote_restart_script(source_workdir, planned_file_ops, planned_incar_updates)
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        tool_id="vasp-restart-prepare",
        side_effect_level="P4_remote_write",
    )


def build_remote_restart_script(
    source_workdir: str, planned_file_ops: list[JsonDict], planned_incar_updates: JsonDict
) -> str:
    from servers.vasp_values import path_name

    lines = ["set -euo pipefail", f"cd {quote_linux(source_workdir)}"]
    for op in planned_file_ops:
        if op.get("op") == "copy":
            source = path_name(str(op["source"]))
            destination = path_name(str(op["destination"]))
            lines.append(f"test -s {quote_linux(source)}")
            lines.append(f"cp {quote_linux(source)} {quote_linux(destination)}")
        elif op.get("op") == "remove":
            lines.append(f"rm -f {quote_linux(path_name(str(op['path'])))}")
    if planned_incar_updates:
        lines.extend(remote_incar_update_lines(planned_incar_updates))
    return "\n".join(lines)


def remote_incar_update_lines(updates: JsonDict) -> list[str]:
    lines = ["test -f INCAR"]
    for key, value in updates.items():
        key_text = str(key).upper()
        value_text = str(value)
        lines.extend(
            [
                f"if grep -qiE '^[[:space:]]*{re.escape(key_text)}[[:space:]]*=' INCAR; then",
                "  awk "
                + quote_linux(
                    "BEGIN{IGNORECASE=1} "
                    f"$0 ~ /^[[:space:]]*{re.escape(key_text)}[[:space:]]*=/ "
                    f'{{$0="{key_text} = {value_text}"}} {{print}}'
                )
                + " INCAR > INCAR.tmp",
                "  mv INCAR.tmp INCAR",
                "else",
                f"  printf '\\n%s = %s\\n' {quote_linux(key_text)} {quote_linux(value_text)} >> INCAR",
                "fi",
            ]
        )
    return lines


def choose_restart_action(
    workdir: Path, mode: str, classification: JsonDict
) -> tuple[str, list[str]]:
    state = str(classification.get("state"))
    stderr_markers = classification.get("stderr_markers") or []
    if stderr_markers:
        return "blocked_for_stderr", ["vasp_err_has_fatal_markers"]
    if (
        mode in {"continue", "auto"}
        and (workdir / "CONTCAR").exists()
        and (workdir / "CONTCAR").stat().st_size > 0
    ):
        return "continue_from_contcar", []
    if (
        mode in {"clean_failed_start", "auto"}
        and state == "not_started"
        and (workdir / "POSCAR").exists()
        and (workdir / "POTCAR").exists()
    ):
        return "clean_failed_start", []
    return "blocked_for_manual_review", ["no_safe_restart_action"]


def apply_vasp_restart_ops(ops: list[JsonDict]) -> None:
    for op in ops:
        if op.get("op") == "copy":
            write_text_lf(
                Path(str(op["destination"])),
                Path(str(op["source"])).read_text(encoding="utf-8", errors="replace"),
            )
        elif op.get("op") == "remove":
            path = Path(str(op["path"]))
            if path.exists():
                path.unlink()


def update_incar_settings(path: Path, updates: dict[str, str]) -> None:
    from servers.vasp_family_checks import parse_incar
    from servers.vasp_input_checks import render_incar

    existing = parse_incar(path)
    existing.update(updates)
    write_text_lf(path, render_incar(existing))


def vasp_restart_observed_files(
    workdir: Path, *, remote_file_metadata: object | None = None
) -> dict[str, Path]:
    """Observe source availability without downloading or qualifying checkpoints."""
    from servers.vasp_campaign_classification import vasp_snapshot_input_present

    files = (
        {
            path.name: path
            for path in workdir.iterdir()
            if path.is_file() and path.stat().st_size > 0
        }
        if workdir.exists()
        else {}
    )
    metadata = remote_file_metadata if isinstance(remote_file_metadata, dict) else {}
    for name in ("POTCAR", "WAVECAR", "CHGCAR"):
        if vasp_snapshot_input_present(workdir, metadata, name):
            files[name] = workdir / name
    return files


def vasp_recovery_advice(workdir: Path, *, remote_file_metadata: object | None = None) -> JsonDict:
    from servers.vasp_convergence import vasp_diagnose_convergence

    diagnosis = vasp_diagnose_convergence({"workdir": str(workdir)})
    files = vasp_restart_observed_files(workdir, remote_file_metadata=remote_file_metadata)
    failure_class = str(diagnosis.get("failure_class"))
    markers = set((diagnosis.get("outcar_summary") or {}).get("error_markers") or [])
    markers.update((diagnosis.get("stderr_summary") or {}).get("markers") or [])
    recommendations = []
    if failure_class == "electronic_nonconvergence" or (diagnosis.get("outcar_summary") or {}).get(
        "nelm_reached"
    ):
        recommendations.extend(
            [
                "increase NELM and verify EDIFF is not unrealistically strict",
                "try ALGO = Normal or All after Fast/RMM-DIIS instability",
                "tune AMIX/BMIX or use smaller mixing for difficult metallic/slab systems",
                "restart from CHGCAR with ICHARG = 1 when charge density is trustworthy",
            ]
        )
    if "zbrent_fatal_error" in markers:
        recommendations.extend(
            [
                "inspect geometry for close contacts or bad adsorbate placement",
                "reduce POTIM or switch optimizer IBRION",
                "relax in stages with looser EDIFFG before final optimization",
            ]
        )
    if "walltime_stop" in markers or "slurm_cancelled" in markers:
        recommendations.extend(
            [
                "check whether CONTCAR is newer than POSCAR before restart",
                "restart with WAVECAR/CHGCAR if present and compatible",
                "increase walltime or reduce KPOINTS/ENCUT only through method-profile change",
            ]
        )
    if failure_class == "converged_missing_contcar" or "CONTCAR" not in files:
        recommendations.append(
            "do not restart from final geometry until CONTCAR exists and is parseable"
        )
    if "WAVECAR" not in files and "CHGCAR" not in files:
        recommendations.append("restart will be geometry-only because WAVECAR/CHGCAR are missing")
    if "WAVECAR" in files and "CHGCAR" not in files:
        recommendations.append(
            "CHGCAR missing; wavefunction-only restart is possible but charge-density restart is not"
        )
    if "CHGCAR" in files and "WAVECAR" not in files:
        recommendations.append(
            "WAVECAR missing; charge-density restart with ICHARG = 1 may be possible"
        )
    if "WAVECAR" in files or "CHGCAR" in files:
        recommendations.append(
            "Checkpoint presence does not verify compatibility; validate checkpoint headers "
            "and the requested method before electronic restart."
        )
    restart_mode = classify_restart_mode(files)
    missing_restart_artifacts = [
        name for name in ["CONTCAR", "WAVECAR", "CHGCAR"] if name not in files
    ]
    stderr_markers = set((diagnosis.get("stderr_summary") or {}).get("markers") or [])
    restart_blocking_markers = stderr_markers - {"walltime_stop", "slurm_cancelled"}
    restart_eligible = "CONTCAR" in files and not restart_blocking_markers
    return {
        "status": "ok",
        "workdir": str(workdir),
        "failure_class": failure_class,
        "markers": sorted(markers),
        "restart_eligible": restart_eligible,
        "restart_mode": restart_mode,
        "restart_artifacts": existing_names(files, ["CONTCAR", "WAVECAR", "CHGCAR", "STOPCAR"]),
        "missing_restart_artifacts": missing_restart_artifacts,
        "recommendations": recommendations
        or ["inspect OUTCAR/OSZICAR/vasp.err manually; no specific recovery rule matched"],
        "diagnosis": diagnosis,
    }


def classify_restart_mode(files: dict[str, Path]) -> str:
    if "CONTCAR" not in files:
        return "not_restartable"
    has_wave = "WAVECAR" in files
    has_charge = "CHGCAR" in files
    if has_wave and has_charge:
        return "wavefunction_and_charge"
    if has_wave:
        return "wavefunction_only"
    if has_charge:
        return "charge_density_only"
    return "geometry_only"
