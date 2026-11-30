"""VASP submission preflight with existing chain and scientific contracts."""

from __future__ import annotations

from pathlib import Path

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string


def preflight_vasp_submission_strategy(arguments: JsonDict) -> JsonDict:
    """Return a stable preflight blocker instead of leaking handler exceptions."""
    try:
        return _preflight_vasp_submission_strategy(arguments)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        message = str(exc).strip()
        lowered = message.lower()
        if "decision" in lowered or "ref" in lowered:
            blocker = "preflight_decision_refs_invalid"
            fix = "provide the current decision/reference chain required by the submission profile"
        elif "bundle" in lowered:
            blocker = "preflight_input_bundle_invalid"
            fix = "rebuild and pass the current project-local input bundle references"
        elif "canonical" in lowered or "directory" in lowered:
            blocker = "preflight_canonical_directory_invalid"
            fix = "use the project-local canonical task directory and rerun preflight"
        else:
            blocker = "preflight_input_invalid"
            fix = "inspect the reported field, correct the request, and rerun preflight"
        return {
            "status": "blocked",
            "backend": optional_string(arguments.get("backend")) or "local",
            "workdir": optional_string(arguments.get("workdir")),
            "can_submit": False,
            "blockers": [blocker],
            "blocking_reasons": [blocker],
            "suggested_fix": fix,
            "error": {
                "code": blocker,
                "exception_type": type(exc).__name__,
                "message": message or blocker,
            },
            "can_promote_to_success": False,
        }


def _preflight_vasp_submission_strategy(arguments: JsonDict) -> JsonDict:
    from servers.vasp_compute_audit import read_vasp_metadata
    from servers.vasp_submission_nodes import select_vasp_submit_node, vasp_active_submit_conflict
    from servers.vasp_values import is_remote_backend, path_display, path_name, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    remote_backend = is_remote_backend(backend)
    workdir_raw = str(arguments["workdir"])
    local_workdir = None if remote_backend else Path(workdir_raw).resolve()
    metadata = read_vasp_metadata(local_workdir, None) if local_workdir else {}
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "relax")
    )
    logical_task_id = (
        optional_string(arguments.get("logical_task_id"))
        or optional_string(metadata.get("logical_task_id"))
        or path_name(workdir_raw)
    )
    preflight = build_vasp_submit_preflight(
        arguments,
        backend=backend,
        workdir=workdir_raw,
        local_workdir=local_workdir,
        family=family,
        logical_task_id=str(logical_task_id),
    )
    target = (
        normalize_remote_target(optional_string(arguments.get("target")))
        if remote_backend
        else None
    )
    node_strategy = select_vasp_submit_node(
        arguments, backend=backend, target=target, family=family
    )
    active_conflict = vasp_active_submit_conflict(
        arguments,
        backend=backend,
        target=target,
        workdir=workdir_raw,
        logical_task_id=str(logical_task_id),
    )
    blocking_reasons = []
    if preflight["status"] != "PASS":
        blocking_reasons.extend(preflight.get("blockers", []))
    if node_strategy["status"] != "ok":
        blocking_reasons.extend(node_strategy.get("blockers", []))
    if active_conflict["status"] != "PASS":
        blocking_reasons.extend(active_conflict.get("blockers", []))
    return {
        "status": "ok",
        "backend": backend,
        "workdir": path_display(workdir_raw, local_workdir),
        "task_family": family,
        "can_submit": not blocking_reasons,
        "blocking_reasons": blocking_reasons,
        "warnings": preflight.get("input_set", {}).get("warnings", []),
        "selected_node": node_strategy.get("node"),
        "selected_partition": node_strategy.get("partition"),
        "node_strategy": node_strategy,
        "active_job_conflict": active_conflict,
        "script_edits_needed": ["write_or_update_slurm_script", "write_provenance"],
        "validation_evidence": {
            "input_set": preflight.get("input_set"),
            "input_staging": preflight.get("input_staging"),
            "dependency_dag": preflight.get("dependency_dag"),
            "family_check": preflight.get("family_check"),
            "canonical_directory": preflight.get("canonical_directory"),
        },
        "can_promote_to_success": False,
    }


def build_vasp_submit_preflight(
    arguments: JsonDict,
    *,
    backend: str,
    workdir: str,
    local_workdir: Path | None,
    family: str,
    logical_task_id: str,
) -> JsonDict:
    from servers.vasp_compute_audit import build_provenance_summary, read_vasp_metadata
    from servers.vasp_family_checks import vasp_task_family_check
    from servers.vasp_input_checks import vasp_validate_input_set
    from servers.vasp_recovery import vasp_task_dependency_dag_check
    from servers.vasp_submission_nodes import vasp_canonical_directory_check
    from servers.vasp_submit_input_gates import (
        build_vasp_submit_chain_consistency_gate,
        build_vasp_submit_decision_source_gate,
        build_vasp_submit_input_bundle_gate,
        build_vasp_submit_parameter_reason_gate,
        build_vasp_submit_structure_package_gate,
        build_vasp_submit_structure_preflight_gate,
    )
    from servers.vasp_values import is_remote_backend, path_display, path_parent

    remote_backend = is_remote_backend(backend)
    input_summary = vasp_validate_input_set(
        {
            "backend": backend,
            "target": arguments.get("target"),
            "workdir": workdir,
            "remote_fixture_mode": arguments.get("remote_fixture_mode"),
            "remote_max_file_bytes": arguments.get("remote_max_file_bytes"),
        }
    )
    required_input_names = {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    remote_file_metadata = (input_summary.get("remote") or {}).get("files")
    missing_remote_inputs = (
        sorted(
            str(item.get("name"))
            for item in remote_file_metadata
            if isinstance(item, dict)
            and item.get("name") in required_input_names
            and not item.get("exists")
        )
        if remote_backend
        and (input_summary.get("remote") or {}).get("status") == "ok"
        and isinstance(remote_file_metadata, list)
        else []
    )
    if missing_remote_inputs:
        return {
            "status": "BLOCK",
            "backend": backend,
            "workdir": workdir,
            "blockers": ["input_staging_required"],
            "categories": {
                "missing_metadata": False,
                "missing_provenance": False,
                "scientific_blocker": False,
            },
            "input_set": {
                "status": input_summary["status"],
                "problems": input_summary.get("problems", []),
                "warnings": input_summary.get("warnings", []),
            },
            "input_staging": {
                "required": True,
                "status": "required",
                "missing": missing_remote_inputs,
                "next_step": (
                    "先把已生成的输入文件物化到该远端目录, 逐文件核对读回结果, 再重新运行本预检。"
                ),
                "execution_order": [
                    "local_input_generation",
                    "remote_input_staging",
                    "remote_readback_verification",
                    "submission_preflight",
                    "scheduler_submit",
                ],
            },
            "can_promote_to_success": False,
        }
    dag = vasp_task_dependency_dag_check(
        {
            **arguments,
            "backend": backend,
            "workdir": workdir,
            "task_family": family,
            "stage": family,
        }
    )
    canonical = vasp_canonical_directory_check(
        {
            "backend": backend,
            "workdir": workdir,
            "campaign_root": arguments.get("campaign_root") or path_parent(workdir),
            "logical_task_id": logical_task_id,
            "task_family": family,
            "naming_policy": arguments.get("naming_policy"),
        }
    )
    family_workdir = local_workdir
    if family_workdir is None and input_summary.get("snapshot_workdir"):
        family_workdir = Path(str(input_summary["snapshot_workdir"]))
    family_check_arguments = {
        "backend": "local",
        "workdir": str(family_workdir) if family_workdir is not None else workdir,
        "task_family": family,
        "mode": "preflight",
    }
    remote_files = (input_summary.get("remote") or {}).get("files")
    if isinstance(remote_files, list):
        family_check_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in remote_files
            if isinstance(item, dict) and item.get("name")
        }
    family_check = (
        vasp_task_family_check(family_check_arguments)
        if family_workdir is not None
        else {
            "status": "needs_attention",
            "mode": "preflight",
            "task_family": family,
            "blockers": ["family_preflight_snapshot_missing"],
            "warnings": [],
            "details": {},
        }
    )
    blockers: list[str] = []
    categories = {
        "missing_metadata": False,
        "missing_provenance": False,
        "scientific_blocker": False,
    }
    if input_summary["status"] != "ok":
        blockers.append("input_set_invalid")
        categories["scientific_blocker"] = True
    if dag["status"] in {"BLOCK", "FAIL"}:
        blockers.append("dependency_dag_failed")
        categories["scientific_blocker"] = True
    if canonical["status"] in {"BLOCK", "FAIL"} or not canonical.get("is_canonical", True):
        blockers.append("canonical_directory_invalid")
    if family_check["status"] != "ok":
        blockers.append("family_preflight_failed")
        categories["scientific_blocker"] = True
    structure_preflight = build_vasp_submit_structure_preflight_gate(
        arguments, family=family, family_workdir=family_workdir
    )
    if structure_preflight["status"] != "PASS":
        structure_preflight_status = str(structure_preflight.get("status") or "").upper()
        optional_warning_only = (
            structure_preflight.get("required_for_task_family") is False
            and structure_preflight_status == "REVIEW"
            and not structure_preflight.get("problems")
        )
        if not optional_warning_only:
            blockers.append("structure_preflight_failed")
            categories["scientific_blocker"] = True
    structure_package = build_vasp_submit_structure_package_gate(arguments, family=family)
    if structure_package["status"] != "PASS":
        blockers.append("structure_package_missing")
        categories["scientific_blocker"] = True
    input_bundle = build_vasp_submit_input_bundle_gate(arguments)
    if input_bundle["status"] != "PASS":
        blockers.append("input_bundle_gate_missing")
        categories["scientific_blocker"] = True
    decision_source = build_vasp_submit_decision_source_gate(arguments)
    if decision_source["status"] != "PASS":
        blockers.append("decision_source_missing")
        categories["scientific_blocker"] = True
    parameter_reason_coverage = build_vasp_submit_parameter_reason_gate(
        arguments,
        family=family,
        family_workdir=family_workdir,
    )
    if parameter_reason_coverage["gate_status"] != "PASS":
        blockers.append("parameter_reason_coverage_failed")
        categories["scientific_blocker"] = True
    submit_chain_consistency = build_vasp_submit_chain_consistency_gate(
        structure_package=structure_package,
        input_bundle=input_bundle,
        decision_source=decision_source,
    )
    if submit_chain_consistency["status"] != "PASS":
        blockers.append("submit_chain_consistency_failed")
        categories["scientific_blocker"] = True
    if not remote_backend and local_workdir is not None:
        metadata = read_vasp_metadata(local_workdir, arguments.get("metadata_path"))
        categories["missing_metadata"] = not bool(metadata)
        provenance = build_provenance_summary(local_workdir, metadata, {"findings": []})
        categories["missing_provenance"] = bool(provenance.get("missing_refs"))
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "backend": backend,
        "workdir": path_display(workdir, local_workdir),
        "blockers": blockers,
        "categories": categories,
        "input_set": {
            "status": input_summary["status"],
            "problems": input_summary.get("problems", []),
            "warnings": input_summary.get("warnings", []),
        },
        "input_staging": {
            "required": bool(missing_remote_inputs),
            "status": "required" if missing_remote_inputs else "ready",
            "missing": sorted(set(missing_remote_inputs)),
            "next_step": (
                "materialize the approved input bundle, verify remote readback, then rerun "
                "this preflight"
                if missing_remote_inputs
                else None
            ),
            "execution_order": [
                "local_input_generation",
                "remote_input_staging",
                "remote_readback_verification",
                "submission_preflight",
                "scheduler_submit",
            ],
        },
        "dependency_dag": {
            "status": dag["status"],
            "findings": dag.get("findings", []),
            "dependencies": dag.get("dependencies", []),
        },
        "family_check": {
            "status": family_check["status"],
            "mode": family_check["mode"],
            "task_family": family_check["task_family"],
            "blockers": family_check.get("blockers", []),
            "warnings": family_check.get("warnings", []),
            "details": family_check.get("details", {}),
        },
        "structure_preflight": structure_preflight,
        "structure_package": structure_package,
        "input_bundle": input_bundle,
        "decision_source": decision_source,
        "parameter_reason_coverage": parameter_reason_coverage,
        "submit_chain_consistency": submit_chain_consistency,
        "canonical_directory": {
            "status": canonical["status"],
            "is_canonical": canonical.get("is_canonical"),
            "canonical_workdir": canonical.get("canonical_workdir"),
            "duplicate_dirs": canonical.get("duplicate_dirs", []),
            "findings": canonical.get("findings", []),
        },
        "can_promote_to_success": False,
    }
