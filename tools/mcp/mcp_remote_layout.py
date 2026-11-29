"""Existing remote task layout plans and isolated directory materialization."""

from __future__ import annotations

import re
from pathlib import Path

from chem_mcp_shared import (
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    remote_project_root_for_target,
)
from mcp_operation_values import (
    normalize_remote_path_text,
    normalize_remote_target,
    optional_string,
    quote_linux,
    quote_linux_args,
)
from mcp_remote_admission import admit_remote_mutation, canonical_remote_mutation_command


def remote_task_layout_profile(arguments: JsonDict) -> JsonDict:
    engine = normalize_task_layout_engine(optional_string(arguments.get("engine")) or "all")
    target = optional_string(arguments.get("target"))
    explicit_root = optional_string(arguments.get("remote_root"))
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    remote_root = explicit_root or configured_root or ""
    if root_error and not explicit_root:
        return {
            "status": "needs_configuration",
            "target": target or REMOTE_DEFAULT_TARGET or None,
            "remote_root": None,
            "blockers": [root_error],
            "can_promote_to_success": False,
        }
    profiles = remote_task_engine_profiles()
    selected = profiles if engine == "all" else {engine: profiles[engine]}
    return {
        "status": "ok",
        "target": normalize_remote_target(target),
        "remote_root": remote_root,
        "shared_layout": shared_remote_task_layout(remote_root),
        "engine_profiles": selected,
        "boundary": "layout policy only; does not create directories or validate scientific readiness",
        "can_promote_to_success": False,
    }


def remote_task_path_plan(arguments: JsonDict) -> JsonDict:
    engine = normalize_task_layout_engine(str(arguments["engine"]))
    target = optional_string(arguments.get("target"))
    explicit_root = optional_string(arguments.get("remote_root"))
    configured_root, root_error = remote_project_root_for_target(
        target, fallback_root=REMOTE_PROJECT_ROOT
    )
    remote_root = explicit_root or configured_root or ""
    if root_error and not explicit_root:
        return {
            "status": "needs_configuration",
            "target": target or REMOTE_DEFAULT_TARGET or None,
            "remote_root": None,
            "blockers": [root_error],
            "can_promote_to_success": False,
        }
    project_id = optional_string(arguments.get("project_id")) or "default_project"
    campaign_id = optional_string(arguments.get("campaign_id")) or "default_campaign"
    logical_task_id = str(arguments["logical_task_id"])
    stage_id = optional_string(arguments.get("stage_id")) or ""
    run_id = optional_string(arguments.get("run_id")) or "run_current"
    naming_policy = optional_string(arguments.get("naming_policy")) or "snake_case"
    plan = build_remote_task_layout_plan(
        engine=engine,
        remote_root=remote_root,
        project_id=project_id,
        campaign_id=campaign_id,
        logical_task_id=logical_task_id,
        stage_id=stage_id,
        run_id=run_id,
        naming_policy=naming_policy,
    )
    return {"status": "ok", **plan}


def remote_task_path_audit(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    plan_payload = remote_task_path_plan(arguments)
    if plan_payload.get("status") != "ok":
        return plan_payload
    plan = plan_payload["plan"]
    workdir = str(arguments["workdir"]).rstrip("/")
    expected = str(plan["workdir"]).rstrip("/")
    findings = []
    from project_layout import directory_path

    try:
        directory_path(plan["project_root"], workdir, role="calculations", remote=True)
    except ValueError as exc:
        findings.append({"code": str(exc), "severity": "BLOCK", "actual": workdir})
    if workdir != expected:
        findings.append(
            {
                "code": "layout.workdir_mismatch",
                "severity": "BLOCK",
                "expected": expected,
                "actual": workdir,
            }
        )
    if backend == "local":
        inventory = local_layout_inventory(Path(plan["project_root"]), plan["required_directories"])
        for path in Path(workdir).rglob("*"):
            if path.is_dir() and len(path.relative_to(Path(plan["project_root"])).parts) > 3:
                findings.append(
                    {
                        "code": "layout_directory_depth_exceeded",
                        "severity": "BLOCK",
                        "path": str(path),
                    }
                )
        execution = {"status": "local"}
    else:
        inventory, execution = remote_layout_inventory(
            arguments,
            plan["project_root"],
            plan["required_directories"],
            process_executor=process_executor,
            remote_executor=remote_executor,
        )
    observed_roles = {item["role"] for item in inventory}
    for role in set(plan["required_directories"]) - observed_roles:
        inventory.append(
            {"role": role, "exists": False, "path": plan["directories"][role], "type": "dir"}
        )
    for item in inventory:
        if item["role"] == "depth_violation":
            findings.append(
                {
                    "code": "layout_directory_depth_exceeded",
                    "severity": "BLOCK",
                    "path": item["path"],
                }
            )
        if (
            item["role"] in plan["directories"]
            and item["path"] != plan["directories"][item["role"]]
        ):
            findings.append(
                {
                    "code": "layout.directory_mapping_mismatch",
                    "severity": "BLOCK",
                    "path": item["path"],
                }
            )
        if item["role"] in plan["required_directories"] and not item["exists"]:
            findings.append(
                {
                    "code": "layout.required_directory_missing",
                    "severity": "BLOCK",
                    "role": item["role"],
                    "path": item["path"],
                }
            )
    status = "PASS" if not any(item["severity"] == "BLOCK" for item in findings) else "BLOCK"
    return {
        "status": status,
        "backend": backend,
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "engine": plan["engine"],
        "workdir": workdir,
        "expected_workdir": expected,
        "plan": plan,
        "inventory": inventory,
        "findings": findings,
        "execution": execution,
        "boundary": "layout and file-role audit only; engine-specific scientific checks stay in engine MCPs",
        "can_promote_to_success": False,
    }


def remote_task_materialize_dirs(
    arguments: JsonDict, *, process_executor, remote_executor
) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    if backend not in {"local", "remote"}:
        return {
            "status": "BLOCK",
            "failure_class": "backend_invalid",
            "blockers": ["backend_must_be_local_or_remote"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    target = normalize_remote_target(optional_string(arguments.get("target")))
    configured_root, root_error = (
        remote_project_root_for_target(
            target,
            fallback_root=REMOTE_PROJECT_ROOT,
        )
        if backend == "remote"
        else (None, None)
    )
    remote_root = optional_string(arguments.get("remote_root")) or configured_root
    if backend == "remote" and not remote_root:
        return {
            "status": "BLOCK",
            "failure_class": "remote_namespace_required",
            "blockers": [root_error or "remote_root_required_for_remote_materialization"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    layout = remote_task_path_plan(arguments)
    if layout.get("status") != "ok":
        return layout
    plan = layout["plan"]
    directories = [*plan["directories"].values(), plan["workdir"]]
    remote_root = str(remote_root or "")
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    resources = dict(arguments.get("resources") or {})
    expected_artifacts = []
    candidate = canonical_remote_mutation_command(
        "remote_task_materialize_dirs",
        backend=backend,
        target=target,
        engine=str(arguments["engine"]),
        directories=directories,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_artifacts,
    )
    block, authorization = admit_remote_mutation(
        arguments,
        action="remote_task_materialize_dirs",
        command_candidate=candidate,
        target=target,
        remote_paths=directories,
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_artifacts,
        side_effect_level="P3_remote_file_write",
    )
    if block:
        return block
    if backend == "local":
        for path in directories:
            Path(str(path)).mkdir(parents=True, exist_ok=True)
        execution = {"status": "completed", "mode": "local"}
    else:
        script = "\n".join(
            [
                "set -euo pipefail",
                'materialize_block() { printf \'remote_materialize_block|%s\\n\' "$1" >&2; exit "$2"; }',
                'resolved_configured_root=$(readlink -f -- "$1") || materialize_block configured_root_unresolved 64',
                'resolved_workdir=$(readlink -f -- "$2") || materialize_block workdir_unresolved 65',
                'expected_workdir="$3"',
                '[ "$resolved_workdir" = "$expected_workdir" ] || materialize_block workdir_canonical_mismatch 66',
                'case "$resolved_workdir" in',
                '  "$resolved_configured_root"|"$resolved_configured_root"/*) ;;',
                "  *) materialize_block workdir_outside_configured_root 67 ;;",
                "esac",
                'cd -- "$resolved_workdir"',
                '[ "$(pwd -P)" = "$expected_workdir" ] || materialize_block workdir_changed 68',
                "shift 3",
                'for requested_dir in "$@"; do',
                '  canonical_dir=$(readlink -m -- "$requested_dir") || materialize_block directory_unresolved 69',
                '  case "$canonical_dir" in',
                '    "$resolved_workdir"|"$resolved_workdir"/*) ;;',
                "    *) materialize_block directory_outside_workdir 70 ;;",
                "  esac",
                '  mkdir -p -- "$canonical_dir"',
                '  [ "$(readlink -f -- "$canonical_dir")" = "$canonical_dir" ] || materialize_block directory_canonical_mismatch 71',
                "done",
            ]
        )
        command = (
            "bash -lc "
            + quote_linux(script)
            + " -- "
            + quote_linux_args(
                [
                    remote_root,
                    remote_root,
                    normalize_remote_path_text(remote_root),
                    *directories,
                ]
            )
        )
        execution = remote_executor(
            target=target,
            remote_command=command,
            timeout_seconds=timeout_seconds,
            expected_outputs=[],
            tool_id="remote-task-layout-materialize",
            side_effect_level="P3_remote_file_write",
        )
    return {
        "status": "ok" if execution.get("status") == "completed" else "BLOCK",
        "backend": backend,
        "target": normalize_remote_target(optional_string(arguments.get("target"))),
        "plan": layout,
        "execution": execution,
        "authorization": authorization,
        "side_effect_level": "P3_remote_file_write",
        "can_promote_to_success": False,
    }


def shared_remote_task_layout(remote_root: str) -> JsonDict:
    from project_layout import REMOTE_DIRECTORIES

    return {
        "remote_root": remote_root,
        "observed_top_level": {
            name: f"{remote_root.rstrip('/')}/{name}" for name in REMOTE_DIRECTORIES
        },
        "identity_layers": ["calculations", "readable_run_name"],
        "required_run_directories": [],
        "max_directory_depth": 3,
        "native_files_in_run": True,
    }


def remote_task_engine_profiles() -> dict[str, JsonDict]:
    return {
        "vasp": {
            "input_roles": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
            "output_roles": ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml", "vasp.err"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.vasp", "*.sh"],
            "preferred_submit_tool": "submit_canonical_vasp_task",
            "notes": "POTCAR is licensed material; provenance must record source and order.",
        },
        "gaussian": {
            "input_roles": ["*.gjf", "*.com", "*.chk", "*.fchk"],
            "output_roles": ["*.log", "*.out", "*.chk", "*.fchk", "*.cube"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.sh"],
            "preferred_submit_tool": "remote_submit_canonical_gaussian_task",
            "notes": "Execution must go through scheduler compute nodes; login-node g16 execution is not an acceptance path.",
        },
        "md": {
            "input_roles": ["topology", "coordinates", "mdp/in/control", "forcefield"],
            "output_roles": ["trajectory", "energy", "log", "checkpoint", "final_structure"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.sh"],
            "preferred_submit_tool": "md_engine_*_remote_smoke / future canonical MD submit",
            "notes": "Engine-specific profiles differ for GROMACS, LAMMPS, OpenMM, and CP2K.",
        },
        "ml": {
            "input_roles": ["dataset", "features", "split_manifest", "training_config"],
            "output_roles": ["checkpoint", "metrics", "predictions", "model_registry_record"],
            "submit_roles": ["*.sbatch", "*.pbs", "*.sh"],
            "preferred_submit_tool": "future canonical ML train submit",
            "notes": "Dataset/model lineage must stay explicit; large artifacts should be collected by manifest.",
        },
    }


def normalize_task_layout_engine(value: str) -> str:
    engine = value.strip().lower().replace("-", "_")
    aliases = {
        "g16": "gaussian",
        "gauss": "gaussian",
        "lammps": "md",
        "gromacs": "md",
        "openmm": "md",
        "cp2k": "md",
        "machine_learning": "ml",
        "ml_train": "ml",
    }
    engine = aliases.get(engine, engine)
    if engine == "all":
        return engine
    profiles = remote_task_engine_profiles()
    if engine not in profiles:
        raise ValueError(f"unsupported layout engine: {value}")
    return engine


def build_remote_task_layout_plan(
    *,
    engine: str,
    remote_root: str,
    project_id: str,
    campaign_id: str,
    logical_task_id: str,
    stage_id: str,
    run_id: str,
    naming_policy: str,
) -> JsonDict:
    from project_layout import REMOTE_DIRECTORIES, directory_path, readable_base

    profile = remote_task_engine_profiles()[engine]
    task_slug = readable_base(normalize_layout_slug(logical_task_id, policy=naming_policy))
    stage_slug = normalize_layout_slug(stage_id, policy=naming_policy) if stage_id else ""
    if stage_slug and stage_slug not in task_slug:
        task_slug += "_" + stage_slug
    sequence = re.search(r"(?:^|[_ -])(\d{1,3})$", run_id)
    number = int(sequence[1]) if sequence else 1
    base = str(
        directory_path(
            remote_root, f"calculations/{task_slug}_{number:02d}", role="calculations", remote=True
        )
    )
    directories = {role: f"{remote_root.rstrip('/')}/{role}" for role in REMOTE_DIRECTORIES}
    return {
        "engine": engine,
        "engine_profile": profile,
        "remote_root": remote_root,
        "naming_policy": naming_policy,
        "project_id": project_id,
        "campaign_id": campaign_id,
        "logical_task_id": logical_task_id,
        "stage_id": stage_id,
        "run_id": run_id,
        "slugs": {
            "task": task_slug,
            "stage": stage_slug,
            "run": f"{number:02d}",
        },
        "plan": {
            "workdir": base,
            "project_root": remote_root,
            "run_root": base,
            "directories": directories,
            "required_directories": list(directories),
            "engine": engine,
            "engine_profile": profile,
        },
        "boundary": "path plan only; does not create directories",
        "can_promote_to_success": False,
    }


def normalize_layout_slug(value: str, *, policy: str = "snake_case") -> str:
    text = re.sub(r"[^A-Za-z0-9_-]+", "_", str(value).strip()).strip("_-")
    if not text:
        return "default"
    if policy == "kebab_case":
        return re.sub(r"[_-]+", "-", text).lower()
    if policy == "preserve":
        return text
    return re.sub(r"[_-]+", "_", text).lower()


def local_layout_inventory(workdir: Path, roles: list[str]) -> list[JsonDict]:
    return [
        {
            "role": role,
            "path": str(workdir / role),
            "exists": (workdir / role).is_dir(),
            "type": "dir",
        }
        for role in roles
    ]


def remote_layout_inventory(
    arguments: JsonDict, workdir: str, roles: list[str], *, process_executor, remote_executor
) -> tuple[list[JsonDict], JsonDict]:
    if arguments.get("fixture_stdout") is not None:
        stdout = str(arguments.get("fixture_stdout") or "")
        execution = {"status": "fixture"}
    else:
        script = "\n".join(
            [
                "set -e",
                f"workdir={quote_linux(workdir)}",
                "for role in " + " ".join(quote_linux(role) for role in roles) + "; do",
                '  path="$workdir/$role"',
                '  if [ -d "$path" ] && [ ! -L "$path" ] && [ "$(readlink -f -- "$path")" = "$path" ]; then printf "%s|dir|1|%s\\n" "$role" "$path"; else printf "%s|dir|0|%s\\n" "$role" "$path"; fi',
                "done",
                'find "$workdir" -mindepth 4 -maxdepth 4 -type d -exec printf "depth_violation|dir|1|%s\\n" {} \\;',
            ]
        )
        execution = remote_executor(
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_command="bash -lc " + quote_linux(script),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-task-layout-audit",
            side_effect_level="P3_remote_read",
        )
        stdout = str(execution.get("stdout") or "")
    inventory = []
    for line in stdout.splitlines():
        parts = line.split("|", 3)
        if len(parts) != 4:
            continue
        role, kind, exists, path = parts
        inventory.append({"role": role, "type": kind, "exists": exists == "1", "path": path})
    return inventory, execution
