"""Compute audit coordination using the existing dedicated readiness audit implementation."""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.text_output import (
    parse_poscar_summary,
    parse_vasp_stderr,
    stream_outcar_summary,
)
from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string

from servers import vasp_remote_audit
from servers.vasp_input_contracts import STRUCTURE_PACKAGE_REQUIRED_FAMILIES


def load_vasp_audit_module() -> ModuleType:
    module_path = Path(__file__).with_name("vasp_audit.py")
    spec = importlib.util.spec_from_file_location("chem_compute_mcp_vasp_audit", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load VASP audit module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def vasp_rule_catalog(arguments: JsonDict) -> JsonDict:
    return load_vasp_audit_module().rule_catalog(arguments)


def vasp_task_readiness_audit(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    if not is_remote_backend(backend):
        return load_vasp_audit_module().build_task_readiness_audit(arguments)
    target = normalize_remote_target(optional_string(arguments.get("target")))
    source_workdir = str(arguments["workdir"])
    snapshot = snapshot_remote_single_vasp_workdir(
        source_workdir=source_workdir,
        target=target,
        fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
        max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
        prefix="chem_compute_vasp_readiness_",
        remote_root=optional_string(arguments.get("remote_root")),
    )
    if snapshot.get("status") != "ok":
        return {
            "status": "BLOCK",
            "risk_level": "BLOCK",
            "backend": "remote",
            "target": target,
            "workdir": source_workdir,
            "source_workdir": source_workdir,
            "snapshot_workdir": str(snapshot.get("local_workdir") or ""),
            "findings": [
                {
                    "section": "directory_integrity",
                    "check_id": "remote.snapshot_failed",
                    "risk": "BLOCK",
                    "evidence_file": source_workdir,
                    "actual_value": snapshot.get("status"),
                    "expected_rule": "remote snapshot readable",
                    "impact": "Readiness audit cannot inspect remote task evidence.",
                }
            ],
            "remote": {
                "status": snapshot.get("status"),
                "files": snapshot.get("files", []),
                "execution": snapshot.get("execution", {}),
            },
            "can_promote_to_success": False,
        }
    local_arguments = dict(arguments)
    local_arguments["backend"] = "local"
    local_arguments["workdir"] = str(snapshot["local_workdir"])
    result = load_vasp_audit_module().build_task_readiness_audit(local_arguments)
    result["backend"] = "remote"
    result["target"] = target
    result["workdir"] = source_workdir
    result["source_workdir"] = source_workdir
    result["snapshot_workdir"] = str(snapshot["local_workdir"])
    result["remote"] = {
        "status": snapshot.get("status"),
        "files": snapshot.get("files", []),
        "execution": snapshot.get("execution", {}),
    }
    return result


def vasp_compute_task_audit(arguments: JsonDict) -> JsonDict:
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    if directories := arguments.get("task_directories"):
        if is_remote_backend(resolve_vasp_backend(arguments)):
            return {
                "status": "BLOCK",
                "blockers": ["batch_audit_requires_local_or_collected_directories"],
            }
        return vasp_compute_task_audit_batch(arguments, directories)
    if is_remote_backend(resolve_vasp_backend(arguments)):
        return vasp_compute_task_audit_remote(arguments)
    return vasp_compute_task_audit_local(arguments)


def vasp_compute_task_audit_batch(arguments: JsonDict, directories: list[str]) -> JsonDict:
    root = Path(arguments["workdir"]).resolve()
    rows = []
    for name in directories:
        try:
            directory = (root / name).resolve()
            if not directory.is_relative_to(root) or not directory.is_dir():
                raise ValueError("audit_task_directory_required_under_workdir")
            result = vasp_compute_task_audit_local({**arguments, "workdir": str(directory)})
            rows.append(
                {
                    "requested_directory": name,
                    "workdir": str(directory),
                    "status": result["status"],
                    "task_family": result["task_family"],
                    "findings": result["findings"],
                    "vibration": result["sections"].get("vibration"),
                }
            )
        except (OSError, ValueError) as exc:
            rows.append({"requested_directory": name, "status": "unavailable", "reason": str(exc)})
    return {"status": "observed", "workdir": str(root), "tasks": rows}


def vasp_compute_task_audit_local(arguments: JsonDict) -> JsonDict:
    from servers.vasp_family_checks import vasp_task_family_check
    from servers.vasp_incar_profiles import infer_profile_from_runbook_argument
    from servers.vasp_output_routes import build_postprocess_route
    from servers.vasp_qualification import vasp_acceptance_by_family
    from servers.vasp_recovery import (
        explicit_kpoints_mesh,
        normalize_vasp_resource_hints,
        vasp_task_dependency_dag_check,
    )
    from servers.vasp_submission_nodes import (
        vasp_canonical_directory_check,
        vasp_cost_queue_strategy,
    )

    workdir = Path(str(arguments["workdir"])).resolve()
    metadata = read_vasp_metadata(workdir, arguments.get("metadata_path"))
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "static")
    )
    stage = str(arguments.get("stage") or metadata.get("stage") or "acceptance")
    preflight_mode = (
        stage.lower() == "preflight" or str(arguments.get("mode") or "").lower() == "preflight"
    )
    profile = (
        optional_string(arguments.get("profile"))
        or optional_string(metadata.get("profile") or metadata.get("method_profile"))
        or infer_profile_from_runbook_argument(arguments.get("runbook"), workdir)
    )
    monitor_state = vasp_audit_is_monitor_state(arguments, workdir, stage)
    readiness = vasp_task_readiness_audit(
        {
            "workdir": str(workdir),
            "task_family": family,
            "stage": stage,
            "runbook": arguments.get("runbook"),
            "metadata_path": arguments.get("metadata_path"),
            "site_spec": arguments.get("site_spec") or {},
        }
    )
    if preflight_mode:
        readiness = filter_preflight_acceptance_only_findings(readiness)
    if monitor_state:
        readiness = downgrade_running_readiness_findings(readiness)
        family_acceptance = vasp_running_family_status(workdir, family, readiness)
    elif preflight_mode:
        family_check = vasp_task_family_check(
            {
                "workdir": str(workdir),
                "task_family": family,
                "mode": "preflight",
                "remote_file_metadata": arguments.get("remote_file_metadata"),
            }
        )
        family_acceptance = {
            "status": family_check["status"],
            "workdir": str(workdir),
            "task_family": family,
            "mode": "preflight",
            "family_check": family_check,
            "task_readiness_audit": readiness,
            "blockers": list(family_check.get("blockers") or []),
            "warnings": list(family_check.get("warnings") or []),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
        if readiness.get("status") in {"BLOCK", "FAIL"}:
            family_acceptance["blockers"].append("task_readiness_audit_blocked")
    else:
        family_acceptance = vasp_acceptance_by_family(
            {
                "workdir": str(workdir),
                "task_family": family,
                "runbook": arguments.get("runbook"),
                "profile": profile,
                "remote_file_metadata": arguments.get("remote_file_metadata"),
            }
        )
    vibration = None if preflight_mode else observed_vibration_subdirectory(workdir)
    if (
        not preflight_mode
        and vibration is None
        and (snapshot := arguments.get("vibration_snapshot"))
    ):
        metadata = snapshot.get("file_metadata", {})
        if any(item.get("exists") for item in metadata.values()):
            vibration = {
                "status": "REVIEW",
                "observation": "insufficient_evidence",
                "reason": "vib_outcar_not_materialized",
            }
        elif snapshot.get("status") not in {"completed", "fixture"} and (
            snapshot.get("failure_class") != "remote_required_workdir_missing"
        ):
            vibration = {
                "status": "REVIEW",
                "observation": "insufficient_evidence",
                "reason": snapshot.get("failure_class") or "vib_snapshot_failed",
            }
    postprocess = build_postprocess_route(workdir, family)
    dag = vasp_task_dependency_dag_check(
        {**arguments, "workdir": str(workdir), "task_family": family, "stage": stage}
    )
    cost = vasp_cost_queue_strategy(
        {
            "workdir": str(workdir),
            "task_family": family,
            "resources": normalize_vasp_resource_hints(arguments),
            "atom_count": arguments.get("atom_count"),
            "kpoints": explicit_kpoints_mesh(arguments),
        }
    )
    canonical = vasp_canonical_directory_check(
        {
            "workdir": str(workdir),
            "campaign_root": arguments.get("campaign_root") or str(workdir.parent),
            "logical_task_id": arguments.get("logical_task_id")
            or metadata.get("logical_task_id")
            or metadata.get("task_id")
            or workdir.name,
            "metadata_path": arguments.get("metadata_path"),
            "naming_policy": arguments.get("naming_policy"),
        }
    )
    structure_preflight = build_structure_preflight_section(workdir, arguments)
    provenance = build_provenance_summary(workdir, metadata, readiness)
    sections = {
        "structure": readiness_section_status(readiness, "structure_format"),
        "vasp": {
            "status": family_acceptance_to_risk(family_acceptance),
            "blockers": family_acceptance.get("blockers", []),
            "parser": family_acceptance.get("parser_result", {}).get("status"),
        },
        "remote": readiness_section_status(readiness, "slurm_submit"),
        "postprocess": {
            "status": postprocess_status_to_risk(postprocess),
            "steps": postprocess.get("steps", []),
        },
        "provenance": provenance,
        "dependency_dag": {"status": dag["status"], "findings": dag["findings"]},
        "cost_queue": {
            "status": "REVIEW"
            if cost["queue_strategy"]["requires_manual_budget_review"]
            else "PASS",
            "priority_class": cost["queue_strategy"]["priority_class"],
            "cost_score": cost["cost_score"],
        },
        "canonical_directory": {
            "status": canonical["status"],
            "findings": canonical["findings"],
        },
    }
    if structure_preflight is not None:
        structure_preflight_status = structure_preflight_audit_status(structure_preflight)
        sections["structure_preflight"] = {
            "status": structure_preflight_status,
            "problems": structure_preflight.get("problems", []),
            "warnings": structure_preflight.get("warnings", []),
        }
    if vibration is not None:
        sections["vibration"] = vibration
    findings = collect_compute_audit_findings(readiness, dag, canonical, provenance)
    if structure_preflight and structure_preflight.get("status") != "ok":
        structure_preflight_risk = structure_preflight_audit_status(structure_preflight)
        for problem in structure_preflight.get("problems", []):
            findings.append(
                {
                    "category": "structure_preflight",
                    "code": f"structure_preflight.{problem}",
                    "risk": structure_preflight_risk,
                    "actual": problem,
                    "expected": "adsorption structure passes preflight constraints",
                    "impact": "VASP task acceptance cannot rely on a failed structure preflight.",
                }
            )
    if monitor_state:
        findings = downgrade_running_compute_audit_findings(findings)
    findings = normalize_compute_audit_findings(findings)
    status = highest_audit_risk([section.get("status", "PASS") for section in sections.values()])
    return {
        "status": status,
        "risk_level": status,
        "workdir": str(workdir),
        "task_family": family,
        "stage": stage,
        "profile": profile,
        "sections": sections,
        "findings": findings,
        "structure": {
            "readiness_section": sections["structure"],
            "preflight": structure_preflight,
        },
        "vasp": family_acceptance,
        "remote": sections["remote"],
        "postprocess": postprocess,
        "provenance_summary": provenance,
        "dependency_dag": dag,
        "cost_queue": cost,
        "canonical_directory": canonical,
        "recommended_actions": recommended_compute_audit_actions(
            sections, findings, stage="running" if monitor_state else stage, family=family
        ),
        "can_promote_to_success": False,
    }


def vasp_compute_task_audit_remote(arguments: JsonDict) -> JsonDict:
    from servers.vasp_values import slugify_logical_task_id

    preflight = any(
        str(arguments.get(key) or "").lower() == "preflight" for key in ("stage", "mode")
    )
    return vasp_remote_audit.run_remote_compute_task_audit(
        {**arguments, "include_vibration_snapshot": not preflight},
        local_audit=vasp_compute_task_audit_local,
        read_metadata=read_vasp_metadata,
        collect_dependencies=collect_task_dependencies,
        slugify=slugify_logical_task_id,
    )


def observed_vibration_subdirectory(workdir: Path) -> JsonDict | None:
    directory = workdir / "vib"
    if not directory.is_dir() or not directory.resolve().is_relative_to(workdir):
        return None
    outcar = find_frequency_outcar(
        workdir,
        ("vib/OUTCAR", "vib/OUTCAR-", "vib/OUTCAR.tail", "vib/OUTCAR-.tail"),
    )
    if outcar is None:
        return {
            "status": "REVIEW",
            "observation": "insufficient_evidence",
            "reason": "vib_outcar_missing",
        }
    return observe_frequency_outcar(outcar)


def find_frequency_outcar(workdir: Path, names: tuple[str, ...]) -> Path | None:
    for name in names:
        path = (workdir / name).resolve()
        if path.is_relative_to(workdir) and path.is_file() and path.stat().st_size:
            return path
    return None


def observe_frequency_outcar(outcar: Path) -> JsonDict:
    summary = stream_outcar_summary(outcar, 2_000_000)
    count = summary.get("frequency_mode_count", 0)
    imaginary = summary.get("frequency_imaginary_mode_count", 0)
    tail_only = outcar.name.endswith(".tail")
    complete = bool(summary.get("completed") and not summary.get("truncated") and not tail_only)
    return {
        "status": "REVIEW" if imaginary or not count or not complete else "PASS",
        "observation": (
            "imaginary_modes_observed"
            if imaginary
            else "no_imaginary_modes_observed"
            if count
            else "insufficient_evidence"
        ),
        "source": str(outcar),
        "source_name": outcar.name.removesuffix(".tail"),
        "tail_only": tail_only,
        "observed_mode_count": count,
        "completed": complete,
        "imaginary_mode_count": imaginary,
        "imaginary_modes_cm1": summary.get("frequency_imaginary_modes_cm1", []),
    }


def vasp_audit_is_monitor_state(arguments: JsonDict, workdir: Path, stage: str) -> bool:
    scheduler_state = str(arguments.get("scheduler_state") or arguments.get("job_state") or "")
    if scheduler_state.upper() in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}:
        return True
    if stage.lower() in {"running", "pending", "monitor"}:
        return True
    if stage.lower() == "relax":
        return vasp_relax_has_incomplete_progress(workdir)
    return False


def vasp_relax_has_incomplete_progress(workdir: Path) -> bool:
    outcar_candidates = [workdir / "OUTCAR", workdir / "OUTCAR.tail"]
    oszicar_candidates = [workdir / "OSZICAR", workdir / "OSZICAR.tail"]
    has_progress = any(path.exists() and path.stat().st_size > 0 for path in oszicar_candidates)
    has_outcar = any(path.exists() and path.stat().st_size > 0 for path in outcar_candidates)
    if not has_progress and not has_outcar:
        return False
    tail_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in outcar_candidates
        if path.exists()
    ).lower()
    if "general timing and accounting informations for this job" in tail_text:
        return False
    if "reached required accuracy" in tail_text:
        return False
    err_path = workdir / "vasp.err"
    return not (err_path.exists() and parse_vasp_stderr(err_path).get("markers"))


def downgrade_running_readiness_findings(readiness: JsonDict) -> JsonDict:
    adjusted = dict(readiness)
    findings = []
    for finding in readiness.get("findings", []):
        row = dict(finding)
        check_id = str(row.get("check_id") or "")
        if check_id in {
            "structure.contcar.missing",
            "structure.contcar.unparseable",
            "relax.outcar_not_completed",
            "relax.required_accuracy_missing",
            "relax.contcar_unusable",
        } and row.get("risk") in {"BLOCK", "FAIL"}:
            row["risk"] = "RUNNING"
            row["finding_class"] = "running_incomplete_artifact"
            row["impact"] = (
                "Artifact is incomplete while scheduler/run evidence indicates monitoring state."
            )
        findings.append(row)
    adjusted["findings"] = findings
    sections = {}
    for section_id, section in (readiness.get("sections") or {}).items():
        section_copy = dict(section)
        section_findings = [
            finding for finding in findings if str(finding.get("section") or "") == section_id
        ]
        if section_findings:
            section_copy["status"] = highest_audit_risk(
                [str(finding.get("risk") or "PASS") for finding in section_findings]
            )
            section_copy["finding_count"] = len(section_findings)
            section_copy["check_ids"] = [
                str(finding.get("check_id") or "") for finding in section_findings
            ]
        elif (
            section_id in {"relax_acceptance", "static_acceptance"}
            and str(section_copy.get("status") or "PASS") == "PASS"
        ):
            section_copy["status"] = "RUNNING"
        sections[section_id] = section_copy
    adjusted["sections"] = sections
    adjusted["status"] = highest_audit_risk(
        [str(section.get("status") or "PASS") for section in sections.values()]
    )
    adjusted["risk_level"] = adjusted["status"]
    return adjusted


def downgrade_running_compute_audit_findings(findings: list[JsonDict]) -> list[JsonDict]:
    allowed_running_check_ids = {
        "directory.missing_input.OUTCAR",
        "directory.missing_input.OSZICAR",
        "directory.missing_input.CONTCAR",
        "structure.contcar.missing",
        "structure.contcar.unparseable",
        "relax.outcar_not_completed",
        "relax.required_accuracy_missing",
        "relax.contcar_unusable",
        "static.outcar_not_completed",
        "static.toten_missing",
        "structure.contcar_symbol_order_changed",
        "incar.relax_nsw_not_positive",
    }
    adjusted: list[JsonDict] = []
    for finding in findings:
        row = dict(finding)
        check_id = str(row.get("check_id") or row.get("code") or "")
        if row.get("risk") in {"BLOCK", "FAIL"} and check_id in allowed_running_check_ids:
            row["risk"] = "REVIEW"
            row["finding_class"] = "running_incomplete_artifact"
            row["impact"] = (
                "Artifact is incomplete while scheduler/run evidence indicates monitoring state."
            )
        adjusted.append(row)
    return adjusted


def vasp_running_family_status(workdir: Path, family: str, readiness: JsonDict) -> JsonDict:
    from servers.vasp_convergence import vasp_diagnose_convergence
    from servers.vasp_output_routes import build_postprocess_route

    diagnosis = vasp_diagnose_convergence({"workdir": str(workdir)})
    blockers = running_readiness_blockers(readiness)
    status = "running"
    if diagnosis.get("failure_class") in {"stderr_runtime_error", "runtime_error_marker"}:
        status = "failed"
        blockers.append(diagnosis.get("failure_class"))
    elif blockers:
        status = "blocked"
    return {
        "status": status,
        "workdir": str(workdir),
        "task_family": family,
        "family_check": {"status": status, "blockers": blockers, "warnings": []},
        "parser_result": diagnosis,
        "postprocess_route": build_postprocess_route(workdir, family),
        "task_readiness_audit": readiness,
        "blockers": sorted(set(str(blocker) for blocker in blockers if blocker)),
    }


def running_readiness_blockers(readiness: JsonDict) -> list[str]:
    blockers: list[str] = []
    allowed_running_check_ids = {
        "directory.missing_output.OUTCAR",
        "directory.missing_output.OSZICAR",
        "directory.missing_output.CONTCAR",
        "structure.contcar.missing",
        "structure.contcar.unparseable",
        "relax.outcar_not_completed",
        "relax.required_accuracy_missing",
        "relax.contcar_unusable",
        "static.outcar_not_completed",
        "static.toten_missing",
    }
    for finding in readiness.get("findings", []):
        if finding.get("risk") not in {"BLOCK", "FAIL"}:
            continue
        check_id = str(finding.get("check_id") or "")
        if check_id in allowed_running_check_ids:
            continue
        blockers.append(check_id)
    return blockers


def build_structure_preflight_section(workdir: Path, arguments: JsonDict) -> JsonDict | None:
    from servers.vasp_submit_input_gates import summary_dict

    family = normalize_task_family(
        str(arguments.get("task_family") or arguments.get("stage") or "")
    )
    force_structure_preflight = family in STRUCTURE_PACKAGE_REQUIRED_FAMILIES
    if not arguments.get("structure_preflight") and not force_structure_preflight:
        return None
    model_type = normalize_vasp_structure_model_type(arguments, workdir)
    if arguments.get("_structure_input_only") is True:
        structure_path = workdir / "POSCAR" if (workdir / "POSCAR").is_file() else None
        structure_source, warnings = "POSCAR", []
    else:
        structure_path, structure_source, warnings = select_structure_preflight_path(workdir)
    if structure_path is None:
        return {
            "status": "invalid",
            "structure_path": str(workdir / "CONTCAR"),
            "problems": ["structure_file_missing"],
            "warnings": warnings,
        }
    if family not in STRUCTURE_PACKAGE_REQUIRED_FAMILIES and model_type in {
        "parent",
        "interface",
        "bulk",
    }:
        return {
            "status": "review",
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "model_type": model_type,
            "adsorption_rules_applied": False,
            "problems": [],
            "warnings": [*warnings, "adsorption_preflight_skipped_for_non_adsorption_model"],
        }
    structure_module = importlib.import_module("servers.structure")
    if family != "adsorption":
        potcar_path = workdir / "POTCAR"
        task_family_args: JsonDict = {
            "task_family": family,
            "structure_path": str(structure_path),
        }
        if potcar_path.exists():
            task_family_args["potcar_path"] = str(potcar_path)
        result = structure_module.structure_scientific_preflight_by_task_family(task_family_args)
        preflight = summary_dict(result.get("preflight"))
        return {
            "status": result.get("status") or preflight.get("status") or "invalid",
            "task_family": family,
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "adsorption_rules_applied": False,
            "problems": list(preflight.get("problems") or []),
            "warnings": [*warnings, *list(preflight.get("warnings") or [])],
            "preflight": preflight,
        }
    scientific_policy = arguments.get("adsorption_scientific_policy") or {}
    adsorbate_indices = arguments.get("adsorbate_indices") or scientific_policy.get("adsorbate_indices")
    if not adsorbate_indices:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "problems": ["adsorbate_indices_required"],
            "warnings": warnings,
        }
    preflight_args: JsonDict = {
        "structure_path": str(structure_path),
        "adsorbate_indices": adsorbate_indices,
        "slab_indices": arguments.get("slab_indices") or scientific_policy.get("slab_indices") or [],
        "min_adsorbate_height": arguments.get("min_adsorbate_height"),
        "min_adsorbate_slab_distance": arguments.get("min_adsorbate_slab_distance"),
        "min_lateral_image_distance": arguments.get("min_lateral_image_distance"),
        "min_vacuum_thickness": arguments.get("min_vacuum_thickness"),
        "require_selective_dynamics": arguments.get("require_selective_dynamics"),
        "fixed_layer_indices": arguments.get("fixed_layer_indices") or scientific_policy.get("fixed_layer_indices") or [],
        "adsorbate_bond_pairs": arguments.get("adsorbate_bond_pairs", scientific_policy.get("bond_pairs")),
        **{field: arguments[field] for field in (
            "adsorption_scientific_policy", "adsorption_scientific_review",
            "xy_centering_policy", "xy_centering_reference", "xy_centering_anchor_indices",
        ) if field in arguments},
    }
    potcar_path = workdir / "POTCAR"
    if potcar_path.exists():
        preflight_args["potcar_path"] = str(potcar_path)
    try:
        result = structure_module.structure_adsorption_preflight(preflight_args)
    except ValueError as exc:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "problems": ["structure_parse_failed"],
            "warnings": [*warnings, str(exc)],
        }
    result["structure_source"] = structure_source
    result["warnings"] = [*warnings, *result.get("warnings", [])]
    return result


def structure_preflight_audit_status(preflight: JsonDict) -> str:
    status = str(preflight.get("status") or "").lower()
    if status == "ok":
        return "PASS"
    if status == "review":
        return "REVIEW"
    return "BLOCK"


def normalize_vasp_structure_model_type(arguments: JsonDict, workdir: Path) -> str:
    raw = str(arguments.get("model_type") or arguments.get("task_family") or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    aliases = {
        "relax": "parent",
        "parent_relax": "parent",
        "interface_parent": "parent",
        "parent_interface": "parent",
        "bulk_relax": "bulk",
        "heterostructure": "interface",
        "ads": "adsorption",
    }
    if normalized:
        return aliases.get(normalized, normalized)
    path_text = str(workdir).lower()
    if any(token in path_text for token in ["ads", "adsorption", "slab"]):
        return "adsorption"
    if any(token in path_text for token in ["parent", "bulk", "interface"]):
        return "parent"
    return "unknown"


def select_structure_preflight_path(workdir: Path) -> tuple[Path | None, str | None, list[str]]:
    warnings: list[str] = []
    contcar = workdir / "CONTCAR"
    poscar = workdir / "POSCAR"
    if is_parseable_poscar_file(contcar):
        return contcar, "CONTCAR", warnings
    if contcar.exists():
        warnings.append("contcar_unusable_fell_back_to_poscar")
    if is_parseable_poscar_file(poscar):
        return poscar, "POSCAR", warnings
    return None, None, warnings


def is_parseable_poscar_file(path: Path) -> bool:
    if not path.exists() or not path.is_file() or path.stat().st_size <= 0:
        return False
    try:
        parse_poscar_summary(path)
    except (ValueError, OSError):
        return False
    return True


AUDIT_RISK_PRIORITY = {
    "PASS": 0,
    "WARN": 1,
    "RUNNING": 2,
    "PENDING": 3,
    "REVIEW": 4,
    "BLOCK": 5,
    "FAIL": 6,
}


def load_vasp_audit_utils_module() -> ModuleType:
    module_path = Path(__file__).with_name("vasp_audit_utils.py")
    spec = importlib.util.spec_from_file_location("chem_compute_mcp_vasp_audit_utils", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load VASP audit utils from {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_vasp_audit_poscar(path: Path) -> JsonDict:
    return load_vasp_audit_utils_module().parse_poscar(path)


def parse_vasp_audit_kpoints(path: Path) -> JsonDict:
    return load_vasp_audit_utils_module().parse_kpoints(path)


def highest_audit_risk(risks: list[str]) -> str:
    return max(risks or ["PASS"], key=lambda risk: AUDIT_RISK_PRIORITY.get(risk, 0))


def add_audit_finding(
    findings: list[JsonDict],
    section: str,
    check_id: str,
    risk: str,
    evidence_file: object,
    actual_value: object,
    expected_rule: object,
    impact: str,
) -> None:
    findings.append(
        {
            "section": section,
            "check_id": check_id,
            "risk": risk,
            "evidence_file": str(evidence_file),
            "actual_value": actual_value,
            "expected_rule": expected_rule,
            "impact": impact,
        }
    )


def read_vasp_metadata(workdir: Path, raw_path: object | None) -> JsonDict:
    candidates: list[Path] = []
    if raw_path:
        candidate = Path(str(raw_path))
        candidates.append(candidate if candidate.is_absolute() else workdir / candidate)
    candidates.extend([workdir / "metadata.json", workdir / "run_metadata.json"])
    for path in candidates:
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            return {"_metadata_parse_error": str(path)}
        return data if isinstance(data, dict) else {"_metadata_type": type(data).__name__}
    return {}


def collect_task_dependencies(arguments: JsonDict, metadata: JsonDict) -> list[JsonDict]:
    from servers.vasp_values import is_remote_backend

    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_dependencies = arguments.get("dependencies") or metadata.get("dependencies") or []
    if isinstance(raw_dependencies, dict):
        raw_dependencies = list(raw_dependencies.values())
    dependencies: list[JsonDict] = []
    for raw_dependency in raw_dependencies:
        if isinstance(raw_dependency, dict):
            dependencies.append(
                enrich_dependency_record(dict(raw_dependency), remote_backend=remote_backend)
            )
    parent_workdir = arguments.get("parent_workdir") or metadata.get("parent_workdir")
    if (
        parent_workdir
        and not any(str(parent_workdir) == str(dep.get("workdir")) for dep in dependencies)
        and not has_explicit_accepted_parent_dependency(dependencies)
    ):
        accepted = arguments.get("parent_accepted")
        parent_record: JsonDict = {
            "task_id": metadata.get("parent_task_id") or "parent",
            "task_family": metadata.get("parent_task_family") or "relax",
            "stage": metadata.get("parent_stage") or "relax",
            "workdir": str(parent_workdir),
            "status": "accepted"
            if accepted is True
            else metadata.get("parent_status") or "unknown",
        }
        if accepted is True:
            parent_record["accepted"] = True
        dependencies.append(
            enrich_dependency_record(
                parent_record,
                remote_backend=remote_backend,
            )
        )
    parent_acceptance = arguments.get("parent_acceptance_json")
    if isinstance(parent_acceptance, dict) and dependencies:
        dependencies[0]["status"] = parent_acceptance.get("status") or dependency_status(
            dependencies[0]
        )
        dependencies[0]["accepted"] = parent_acceptance.get("status") in {
            "PASS",
            "ok",
            "accepted",
            "verified",
        }
    return dependencies


def has_explicit_accepted_parent_dependency(dependencies: list[JsonDict]) -> bool:
    for dependency in dependencies:
        family = normalize_task_family(
            str(dependency.get("task_family") or dependency.get("stage") or "")
        )
        if family in {"relax", "slab", "adsorption"} and dependency_accepted(dependency):
            return True
    return False


def enrich_dependency_record(record: JsonDict, *, remote_backend: bool = False) -> JsonDict:
    raw_workdir = record.get("workdir") or record.get("path")
    if raw_workdir:
        if remote_backend:
            record["workdir"] = str(raw_workdir)
            record["workdir_exists"] = None
            return record
        dependency_dir = Path(str(raw_workdir)).resolve()
        record["workdir"] = str(dependency_dir)
        metadata = read_vasp_metadata(dependency_dir, None)
        for key in [
            "task_id",
            "logical_task_id",
            "task_family",
            "stage",
            "status",
            "acceptance_status",
            "accepted",
        ]:
            if key not in record and key in metadata:
                record[key] = metadata[key]
        record["workdir_exists"] = dependency_dir.exists()
    return record


def dependency_status(dependency: JsonDict) -> str:
    for key in ["status", "acceptance_status"]:
        value = optional_string(dependency.get(key))
        if value:
            return value.lower()
    if dependency.get("accepted") is True:
        return "accepted"
    if dependency.get("workdir_exists") is False:
        return "missing"
    return "unknown"


def dependency_accepted(dependency: JsonDict) -> bool:
    if dependency.get("accepted") is True:
        return True
    return dependency_status(dependency) in {"accepted", "verified", "pass", "passed", "ok"}


def compact_dependency(dependency: JsonDict) -> JsonDict:
    return {
        "task_id": dependency.get("task_id"),
        "logical_task_id": dependency.get("logical_task_id"),
        "task_family": normalize_task_family(
            str(dependency.get("task_family") or dependency.get("stage") or "unknown")
        ),
        "workdir": dependency.get("workdir"),
        "status": dependency_status(dependency),
        "accepted": dependency_accepted(dependency),
    }


def resolve_naming_policy(arguments: JsonDict, metadata: JsonDict, current_name: str) -> str:
    raw = optional_string(arguments.get("naming_policy")) or optional_string(
        metadata.get("naming_policy")
    )
    policy = (raw or "auto").lower().replace("-", "_")
    if policy == "auto":
        if "_" in current_name and "-" not in current_name:
            return "snake_case"
        if "-" in current_name and "_" not in current_name:
            return "kebab_case"
        return "preserve"
    if policy not in {"snake_case", "kebab_case", "preserve"}:
        raise ValueError("naming_policy must be one of auto, snake_case, kebab_case, preserve")
    return policy


def canonical_task_name(logical_task_id: str, naming_policy: str) -> str:
    from servers.vasp_values import slugify_logical_task_id

    text = logical_task_id.strip().lower()
    if naming_policy == "snake_case":
        return re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "task"
    if naming_policy == "preserve":
        return logical_task_id.strip() or "task"
    return slugify_logical_task_id(logical_task_id)


def find_duplicate_logical_task_dirs(
    *,
    campaign_root: Path,
    workdir: Path,
    logical_task_id: str,
    canonical_name: str,
    naming_policy: str = "kebab_case",
) -> list[str]:
    if not campaign_root.exists():
        return []
    current = workdir.resolve()
    expected_slug = canonical_task_name(logical_task_id, naming_policy)
    duplicates: list[str] = []
    scanned = 0
    for metadata_path in campaign_root.rglob("metadata.json"):
        scanned += 1
        if scanned > 2000:
            break
        candidate_dir = metadata_path.parent.resolve()
        if candidate_dir == current:
            continue
        metadata = read_vasp_metadata(candidate_dir, metadata_path)
        candidate_logical = (
            optional_string(metadata.get("logical_task_id"))
            or optional_string(metadata.get("task_id"))
            or candidate_dir.name
        )
        candidate_slug = canonical_task_name(str(candidate_logical), naming_policy)
        if candidate_slug == expected_slug or candidate_dir.name == canonical_name:
            duplicates.append(str(candidate_dir))
    return sorted(set(duplicates))


def readiness_section_status(readiness: JsonDict, section_id: str) -> JsonDict:
    section = dict((readiness.get("sections") or {}).get(section_id) or {})
    return {
        "status": section.get("status", "PASS"),
        "finding_count": section.get("finding_count", 0),
        "check_ids": section.get("check_ids", []),
    }


def family_acceptance_to_risk(payload: JsonDict) -> str:
    status = str(payload.get("status") or "").lower()
    if status == "accepted":
        return "PASS"
    if status == "running":
        return "RUNNING"
    if status == "pending":
        return "PENDING"
    if status == "failed":
        return "FAIL"
    blockers = payload.get("blockers") or []
    return "BLOCK" if blockers else "REVIEW"


def postprocess_status_to_risk(payload: JsonDict) -> str:
    for step in payload.get("steps", []):
        if step.get("missing_inputs"):
            return "BLOCK"
    return "PASS"


def build_provenance_summary(workdir: Path, metadata: JsonDict, readiness: JsonDict) -> JsonDict:
    section = readiness_section_status(readiness, "provenance")
    required_refs = {
        "logical_task_id": bool(metadata.get("logical_task_id") or metadata.get("task_id")),
        "task_family": bool(metadata.get("task_family")),
        "stage": bool(metadata.get("stage")),
        "parent_or_dependencies": bool(
            metadata.get("parent_workdir") or metadata.get("dependencies")
        ),
        "runbook": (workdir / "runbook.md").exists(),
    }
    missing = [key for key, present in required_refs.items() if not present]
    status = highest_audit_risk([str(section["status"]), "REVIEW" if missing else "PASS"])
    return {
        "status": status,
        "metadata_keys": sorted(str(key) for key in metadata),
        "required_refs": required_refs,
        "missing_refs": missing,
        "categories": {
            "missing_metadata": not bool(metadata),
            "missing_provenance": bool(missing),
            "scientific_blocker": False,
        },
    }


def preflight_acceptance_only_finding(finding: JsonDict) -> bool:
    check_id = str(finding.get("check_id") or finding.get("code") or "")
    section = str(finding.get("section") or "")
    if check_id.startswith("directory.missing_output."):
        return True
    if section in {"relax_acceptance", "static_acceptance"}:
        return True
    return check_id.startswith(
        (
            "relax.outcar_",
            "relax.required_accuracy",
            "relax.contcar_",
            "static.outcar_",
            "static.oszicar_",
            "static.required_output",
        )
    )


def filter_preflight_acceptance_only_findings(readiness: JsonDict) -> JsonDict:
    filtered = dict(readiness)
    findings = [
        finding
        for finding in readiness.get("findings") or []
        if isinstance(finding, dict) and not preflight_acceptance_only_finding(finding)
    ]
    filtered["findings"] = findings
    filtered["status"] = highest_audit_risk(
        [str(finding.get("risk") or "PASS") for finding in findings]
    )
    filtered["risk_level"] = filtered["status"]
    sections = {
        str(key): dict(value)
        for key, value in (readiness.get("sections") or {}).items()
        if isinstance(value, dict)
    }
    for section_id in ["relax_acceptance", "static_acceptance"]:
        if section_id in sections:
            sections[section_id] = {
                **sections[section_id],
                "status": "PASS",
                "finding_count": 0,
                "check_ids": [],
            }
    filtered["sections"] = sections
    return filtered


def collect_compute_audit_findings(
    readiness: JsonDict,
    dag: JsonDict,
    canonical: JsonDict,
    provenance: JsonDict,
) -> list[JsonDict]:
    findings = list(readiness.get("findings") or [])
    findings.extend(dag.get("findings") or [])
    findings.extend(canonical.get("findings") or [])
    if provenance["missing_refs"]:
        add_audit_finding(
            findings,
            "provenance",
            "missing_provenance.audit_missing_refs",
            "REVIEW",
            "metadata.json/runbook.md",
            provenance["missing_refs"],
            "logical task, family, stage, parent/dependencies, and runbook are recorded",
            "Compute task audit cannot fully explain lineage.",
        )
    for finding in findings:
        risk = str(finding.get("risk") or "")
        check_id = str(finding.get("check_id") or finding.get("code") or "")
        if risk in {"BLOCK", "FAIL"} and not check_id.startswith("missing_provenance."):
            finding["finding_class"] = "scientific_blocker"
        elif check_id.startswith("missing_provenance.") or "metadata" in check_id:
            finding["finding_class"] = (
                "missing_metadata" if "metadata" in check_id else "missing_provenance"
            )
    return findings


def normalize_compute_audit_findings(findings: list[JsonDict]) -> list[JsonDict]:
    normalized: list[JsonDict] = []
    for index, finding in enumerate(findings, start=1):
        row = dict(finding)
        category = str(row.get("category") or "compute_audit")
        fallback_code = f"{category}.finding_{index}"
        row["check_id"] = str(row.get("check_id") or row.get("code") or fallback_code)
        row["expected_rule"] = str(
            row.get("expected_rule") or row.get("expected") or "check passes"
        )
        row["actual_value"] = row.get("actual_value", row.get("actual", row.get("status")))
        row["evidence_file"] = str(
            row.get("evidence_file") or row.get("evidence") or "compute_audit"
        )
        row["impact"] = str(row.get("impact") or "Compute task audit requires review.")
        normalized.append(row)
    return normalized


def recommended_compute_audit_actions(
    sections: dict[str, JsonDict], findings: list[JsonDict], *, stage: str, family: str
) -> list[str]:
    actions = []
    for finding in findings:
        if finding.get("risk") in {"FAIL", "BLOCK"}:
            actions.append(f"{finding['check_id']}: {finding['expected_rule']}")
    if not actions and stage == "running":
        actions.append("monitor")
    if sections["cost_queue"].get("status") == "REVIEW":
        actions.append("cost_queue: review walltime/queue budget before submission")
    if not actions:
        actions.append("no blocking action from compute task audit")
    return actions[:8]
