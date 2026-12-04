"""Adsorption preflight and existing geometry evidence checks."""

from __future__ import annotations

import hashlib
import re
import tempfile
from pathlib import Path

from chem_compute_core.file_output import write_new_bytes
from chem_mcp_shared import (
    JsonDict,
    fetch_remote_file_snapshot,
    is_remote_sensitive_content_name,
    is_safe_remote_snapshot_basename,
    normalize_remote_target,
)

from servers.structure_geometry import (
    adsorption_height_summary,
    adsorption_key_bond_lengths,
    adsorption_periodic_representation,
    adsorption_vertical_layout,
    min_lateral_image_distance,
    nearest_adsorbate_slab_distance,
    selective_dynamics_summary,
    slab_vacuum_thickness,
)
from servers.structure_poscar import _parse_poscar_bytes, parse_poscar, parse_potcar_symbols
from servers.structure_selective import (
    audit_selective_dynamics_policy,
    normalize_selective_dynamics_policy,
)


def structure_adsorption_preflight(arguments: JsonDict) -> JsonDict:
    structure_path = Path(str(arguments["structure_path"])).resolve()
    source = None
    try:
        source = structure_path.read_bytes()
        structure = _parse_poscar_bytes(source)
    except (OSError, ValueError) as exc:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "source_poscar_sha256": hashlib.sha256(source).hexdigest()
            if source is not None
            else None,
            "problems": [str(exc)],
            "warnings": [],
            "can_promote_to_success": False,
        }
    atom_count = len(structure["cartesian"])
    scientific_policy = arguments.get("adsorption_scientific_policy")
    if isinstance(scientific_policy, dict):
        arguments = dict(arguments)
        for field in ("adsorbate_indices", "slab_indices", "fixed_layer_indices"):
            arguments.setdefault(field, scientific_policy.get(field))
        arguments.setdefault("adsorbate_bond_pairs", scientific_policy.get("bond_pairs"))
    selective_policy = arguments.get("selective_dynamics_policy")
    normalized_policy = None
    if selective_policy is not None:
        normalized_policy, _policy_errors = normalize_selective_dynamics_policy(
            selective_policy, atom_count
        )
    policy_groups = (normalized_policy or {}).get("groups") or []
    policy_adsorbate_indices = [
        index
        for group in policy_groups
        if group["role"] == "adsorbate"
        for index in group["indices"]
    ]
    policy_slab_indices = [
        index
        for group in policy_groups
        if group["role"] != "adsorbate"
        for index in group["indices"]
    ]
    adsorbate_indices = [
        int(index) for index in (arguments.get("adsorbate_indices") or policy_adsorbate_indices)
    ]
    slab_indices = [int(index) for index in (arguments.get("slab_indices") or policy_slab_indices)]
    min_height = float(arguments.get("min_adsorbate_height") or 0.8)
    min_adsorbate_slab = float(arguments.get("min_adsorbate_slab_distance") or 0.8)
    min_lateral = float(arguments.get("min_lateral_image_distance") or 6.0)
    min_vacuum = float(arguments.get("min_vacuum_thickness") or 12.0)
    require_selective = bool(arguments.get("require_selective_dynamics") or False)
    fixed_layer_indices = [int(index) for index in arguments.get("fixed_layer_indices") or []]
    problems: list[str] = []
    warnings: list[str] = []
    review_reasons: list[str] = []
    if len(adsorbate_indices) != len(set(adsorbate_indices)):
        problems.append("adsorbate_indices_duplicate")
    if len(slab_indices) != len(set(slab_indices)):
        problems.append("slab_indices_duplicate")
    if len(fixed_layer_indices) != len(set(fixed_layer_indices)):
        problems.append("fixed_layer_indices_duplicate")
    bad_indices = [
        index
        for index in adsorbate_indices + slab_indices + fixed_layer_indices
        if index < 0 or index >= atom_count
    ]
    if bad_indices:
        problems.append("atom_index_out_of_range")
    adsorbate_set = set(adsorbate_indices)
    slab_set = set(slab_indices)
    if adsorbate_set & slab_set:
        problems.append("adsorbate_slab_index_overlap")
    if not adsorbate_indices:
        review_reasons.append("adsorbate_indices_required_for_geometry_diagnostics")
    if not slab_indices:
        review_reasons.append("slab_indices_required_for_geometry_diagnostics")
    if problems:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "source_poscar_sha256": structure["source_poscar_sha256"],
            "problems": problems,
            "warnings": warnings,
            "atom_count": atom_count,
        }
    groups_available = bool(adsorbate_indices and slab_indices)
    unassigned_indices = (
        sorted(set(range(atom_count)) - adsorbate_set - slab_set) if groups_available else []
    )
    if groups_available and unassigned_indices:
        problems.append("atom_group_partition_incomplete")
    fixed_layer_set = set(fixed_layer_indices)
    if fixed_layer_set and groups_available and not fixed_layer_set.issubset(slab_set):
        problems.append("fixed_layer_indices_outside_slab")
    height_summary = (
        adsorption_height_summary(structure, adsorbate_indices, slab_indices)
        if groups_available
        else {"min_height_above_slab": None, "max_slab_z": None, "min_adsorbate_z": None}
    )
    if (
        height_summary["min_height_above_slab"] is not None
        and height_summary["min_height_above_slab"] < min_height
    ):
        problems.append("adsorbate_too_close_to_slab")
    nearest_distance = (
        nearest_adsorbate_slab_distance(structure, adsorbate_indices, slab_indices)
        if groups_available
        else None
    )
    if nearest_distance is not None and nearest_distance < min_adsorbate_slab:
        problems.append("adsorbate_slab_distance_too_short")
    lateral_distance = (
        min_lateral_image_distance(structure, adsorbate_indices) if adsorbate_indices else None
    )
    if lateral_distance is not None and lateral_distance < min_lateral:
        problems.append("adsorbate_periodic_image_too_close")
    vacuum = slab_vacuum_thickness(structure) if groups_available else None
    if vacuum is not None and vacuum < min_vacuum:
        problems.append("slab_vacuum_too_thin")
    selective_summary = selective_dynamics_summary(structure, fixed_layer_indices)
    constraint_policy = arguments.get("selective_dynamics_policy")
    constraint_audit = None
    if constraint_policy is not None:
        constraint_audit = audit_selective_dynamics_policy(structure, constraint_policy)
        if constraint_audit["status"] != "PASS":
            problems.extend(constraint_audit["blockers"])
        selective_summary["constraint_policy"] = constraint_audit
    if require_selective and not selective_summary["selective_dynamics"]:
        problems.append("selective_dynamics_missing")
    if fixed_layer_indices and selective_summary["unfixed_requested_indices"]:
        problems.append("fixed_layer_indices_not_fixed")
    if (
        fixed_layer_indices
        and not selective_summary["exact_fixed_mask"]
        and constraint_audit is None
    ):
        problems.append("fixed_layer_mask_mismatch")
    periodic_representation = (
        adsorption_periodic_representation(structure, adsorbate_indices)
        if adsorbate_indices
        else {"status": "unavailable", "reason": "explicit_adsorbate_indices_required"}
    )
    if periodic_representation.get("status") == "review":
        review_reasons.append("adsorbate_xy_coordinates_cross_periodic_boundary")
    layout = (
        adsorption_vertical_layout(structure, adsorbate_indices, slab_indices)
        if groups_available
        else {"status": "unavailable", "reason": "explicit_adsorbate_and_slab_indices_required"}
    )
    if layout.get("status") == "review":
        review_reasons.extend(str(item) for item in layout.get("review_reasons") or [])
    key_bond_lengths, bond_problems = adsorption_key_bond_lengths(
        structure,
        adsorbate_indices,
        arguments.get("adsorbate_bond_pairs"),
    )
    problems.extend(bond_problems)
    if adsorbate_indices and arguments.get("adsorbate_bond_pairs") is None:
        review_reasons.append("adsorbate_bond_pairs_not_provided")
    potcar_summary = None
    if arguments.get("potcar_path"):
        potcar_path = Path(str(arguments["potcar_path"])).resolve()
        potcar_summary = parse_potcar_symbols(potcar_path)
        if potcar_summary["symbols"] != structure["symbols"]:
            problems.append("potcar_symbol_order_mismatch")
    result = {
        "status": "invalid" if problems else "review" if review_reasons else "ok",
        "structure_path": str(structure_path),
        "source_poscar_sha256": structure["source_poscar_sha256"],
        "atom_count": atom_count,
        "symbols": structure["symbols"],
        "counts": structure["counts"],
        "adsorbate_indices": adsorbate_indices,
        "slab_indices": slab_indices,
        "unassigned_indices": unassigned_indices,
        "height_summary": height_summary,
        "nearest_adsorbate_slab_distance": nearest_distance,
        "min_lateral_image_distance": lateral_distance,
        "vacuum_thickness": vacuum,
        "periodic_representation": periodic_representation,
        "vertical_layout": layout,
        "key_bond_lengths": key_bond_lengths,
        "selective_dynamics": selective_summary,
        "constraint_policy_audit": constraint_audit,
        "potcar_summary": potcar_summary,
        "problems": problems,
        "warnings": warnings,
        "review_reasons": list(dict.fromkeys(review_reasons)),
    }
    centering_policy = arguments.get("xy_centering_policy", "boundary_only")
    if centering_policy not in {"off", "boundary_only", "always"}:
        result["problems"].append("xy_centering_policy_invalid")
        result["status"] = "invalid"
        return result
    if (
        not problems and arguments.get("_adsorption_centering") is not False
        and centering_policy != "off"
        and (centering_policy == "always" or "adsorbate_xy_coordinates_cross_periodic_boundary" in review_reasons)
    ):
        from servers.vasp_adsorption_centering import centered_adsorption_preflight

        return centered_adsorption_preflight(arguments, result)
    if scientific_policy is not None:
        from chem_compute_vasp.adsorption_policy import assess_adsorption_policy

        try:
            parent_path = scientific_policy.get("parent_structure_path") if isinstance(scientific_policy, dict) else None
            admission = assess_adsorption_policy(
                source.decode(), scientific_policy,
                parent_poscar=Path(parent_path).read_bytes().decode() if parent_path else None,
                review=arguments.get("adsorption_scientific_review"),
            )
            result["adsorption_scientific_review"] = admission
            result["problems"].extend(admission["blockers"])
            for field in ("adsorbate_indices", "slab_indices", "fixed_layer_indices"):
                if set(arguments.get(field) or []) != set(scientific_policy.get(field) or []):
                    result["problems"].append("adsorption_policy_role_mismatch:" + field)
        except (ValueError, TypeError, OSError) as exc:
            result["problems"].append("adsorption_scientific_policy_invalid:" + str(exc))
        if result["problems"]:
            result["status"] = "invalid"
    elif arguments.get("adsorption_scientific_review") is not None:
        result["problems"].append("adsorption_scientific_policy_required")
        result["status"] = "invalid"
    return result


def structure_adsorption_batch_preflight(arguments: JsonDict) -> JsonDict:
    results = []
    for raw_path in arguments["structure_paths"]:
        item_args = dict(arguments)
        item_args["structure_path"] = str(raw_path)
        item_args.pop("structure_paths", None)
        results.append(structure_adsorption_preflight(item_args))
    consistency_summary = adsorption_batch_consistency_summary(results)
    return {
        "status": (
            "invalid"
            if any(result["status"] == "invalid" for result in results)
            else "review"
            if any(result["status"] == "review" for result in results)
            else "ok"
        ),
        "count": len(results),
        "invalid_paths": [
            result["structure_path"] for result in results if result["status"] == "invalid"
        ],
        "review_paths": [
            result["structure_path"] for result in results if result["status"] == "review"
        ],
        "consistency_summary": consistency_summary,
        "results": results,
    }


def structure_remote_adsorption_batch_preflight(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(str(arguments.get("target") or "default"))
    structure_filename = str(arguments.get("structure_filename") or "CONTCAR")
    workdirs = [str(workdir) for workdir in arguments.get("workdirs") or []]
    if not workdirs:
        raise ValueError("workdirs cannot be empty")
    max_file_bytes = int(arguments.get("remote_max_file_bytes") or 2_000_000)
    results: list[JsonDict] = []
    snapshot_root = Path(tempfile.mkdtemp(prefix="chem_compute_structure_remote_"))
    for index, remote_workdir in enumerate(workdirs):
        snapshot_dir = snapshot_root / f"{index:04d}_{safe_snapshot_name(remote_workdir)}"
        execution = snapshot_structure_remote_workdir(
            remote_workdir=remote_workdir,
            target=target,
            destination=snapshot_dir,
            filenames=[structure_filename, "POSCAR", "CONTCAR", "POTCAR"],
            max_file_bytes=max_file_bytes,
            fixture_mode=str(arguments.get("remote_fixture_mode") or ""),
        )
        structure_path = snapshot_dir / structure_filename
        if not structure_path.exists():
            structure_path = snapshot_dir / "CONTCAR"
        if not structure_path.exists():
            structure_path = snapshot_dir / "POSCAR"
        if not structure_path.exists():
            results.append(
                {
                    "status": "invalid",
                    "remote_workdir": remote_workdir,
                    "snapshot_workdir": str(snapshot_dir),
                    "execution": execution,
                    "problems": ["structure_file_missing"],
                    "evidence_paths": {
                        "remote_structure_path": join_remote_path(
                            remote_workdir, structure_filename
                        ),
                        "snapshot_structure_path": str(structure_path),
                    },
                }
            )
            continue
        model_type = normalize_structure_model_type(arguments, structure_path)
        if model_type in {"parent", "interface", "bulk"}:
            structure = parse_poscar(structure_path)
            potcar_path = snapshot_dir / "POTCAR"
            results.append(
                {
                    "status": "review",
                    "backend": "remote",
                    "target": target,
                    "model_type": model_type,
                    "adsorption_rules_applied": False,
                    "remote_workdir": remote_workdir,
                    "snapshot_workdir": str(snapshot_dir),
                    "execution": execution,
                    "structure_path": str(structure_path),
                    "source_poscar_sha256": structure["source_poscar_sha256"],
                    "atom_count": len(structure["cartesian"]),
                    "symbols": structure["symbols"],
                    "counts": structure["counts"],
                    "adsorbate_indices": [],
                    "slab_indices": [],
                    "problems": [],
                    "warnings": [
                        "adsorption_rules_skipped_for_non_adsorption_model",
                    ],
                    "evidence_paths": {
                        "remote_structure_path": join_remote_path(
                            remote_workdir, structure_path.name
                        ),
                        "snapshot_structure_path": str(structure_path),
                        "remote_potcar_path": join_remote_path(remote_workdir, "POTCAR"),
                        "snapshot_potcar_path": str(potcar_path) if potcar_path.exists() else None,
                    },
                }
            )
            continue
        atom_sets = explicit_adsorption_atom_sets(arguments)
        item_args = dict(arguments)
        item_args["structure_path"] = str(structure_path)
        item_args["adsorbate_indices"] = atom_sets["adsorbate_indices"]
        item_args["slab_indices"] = atom_sets["slab_indices"]
        item_args.pop("workdirs", None)
        item_args.pop("target", None)
        item_args.pop("remote_fixture_mode", None)
        item_args.pop("remote_max_file_bytes", None)
        item_args.pop("structure_filename", None)
        potcar_path = snapshot_dir / "POTCAR"
        if potcar_path.exists():
            item_args["potcar_path"] = str(potcar_path)
        preflight = structure_adsorption_preflight(item_args)
        preflight["backend"] = "remote"
        preflight["target"] = target
        preflight["model_type"] = model_type
        preflight["adsorption_rules_applied"] = True
        preflight["remote_workdir"] = remote_workdir
        preflight["snapshot_workdir"] = str(snapshot_dir)
        preflight["execution"] = execution
        preflight["adsorbate_indices"] = atom_sets["adsorbate_indices"]
        preflight["slab_indices"] = atom_sets["slab_indices"]
        preflight["evidence_paths"] = {
            "remote_structure_path": join_remote_path(remote_workdir, structure_path.name),
            "snapshot_structure_path": str(structure_path),
            "remote_potcar_path": join_remote_path(remote_workdir, "POTCAR"),
            "snapshot_potcar_path": str(potcar_path) if potcar_path.exists() else None,
        }
        results.append(preflight)
    consistency_summary = adsorption_batch_consistency_summary(results)
    return {
        "status": "ok"
        if all(result["status"] in {"ok", "review"} for result in results)
        else "invalid",
        "backend": "remote",
        "target": target,
        "count": len(results),
        "invalid_workdirs": [
            result["remote_workdir"]
            for result in results
            if result["status"] != "ok" and result["status"] != "review"
        ],
        "consistency_summary": consistency_summary,
        "results": results,
    }


def snapshot_structure_remote_workdir(
    *,
    remote_workdir: str,
    target: str,
    destination: Path,
    filenames: list[str],
    max_file_bytes: int,
    fixture_mode: str,
) -> JsonDict:
    # The preferred name can also be a fallback; snapshot each file only once.
    filenames = list(dict.fromkeys(filenames))
    if fixture_mode == "local_snapshot":
        source = Path(remote_workdir).resolve()
        destination.mkdir(parents=True, exist_ok=True)
        copied = []
        for name in filenames:
            src = source / name
            if not is_safe_remote_snapshot_basename(name) or is_remote_sensitive_content_name(name):
                continue
            if src.exists() and src.is_file():
                write_new_bytes(destination / name, src.read_bytes())
                copied.append(name)
        return {"status": "fixture", "mode": fixture_mode, "copied_files": copied}
    return fetch_remote_file_snapshot(
        source_workdir=remote_workdir,
        filenames=filenames,
        target=target,
        destination=destination,
        max_file_bytes=max_file_bytes,
        timeout_seconds=120,
        tool_id="remote-structure-snapshot",
    )


def normalize_structure_model_type(arguments: JsonDict, structure_path: Path) -> str:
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
    path_text = str(structure_path).lower()
    if any(token in path_text for token in ["ads", "adsorption", "slab"]):
        return "adsorption"
    if any(token in path_text for token in ["parent", "bulk", "interface"]):
        return "parent"
    return "unknown"


def explicit_adsorption_atom_sets(arguments: JsonDict) -> JsonDict:
    adsorbate_indices = [int(index) for index in arguments.get("adsorbate_indices") or []]
    slab_indices = [int(index) for index in arguments.get("slab_indices") or []]
    return {"adsorbate_indices": adsorbate_indices, "slab_indices": slab_indices}


def safe_snapshot_name(remote_workdir: str) -> str:
    name = re.split(r"[\\/]", remote_workdir.rstrip("/\\"))[-1]
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name) or "task"


def join_remote_path(remote_workdir: str, filename: str) -> str:
    return remote_workdir.rstrip("/\\") + "/" + filename


def adsorption_batch_consistency_summary(results: list[JsonDict]) -> JsonDict:
    valid = [result for result in results if result["status"] == "ok"]
    review = [result for result in results if result["status"] == "review"]
    invalid = [result for result in results if result["status"] == "invalid"]
    element_orders = unique_lists(result["symbols"] for result in results)
    potcar_orders = unique_lists(
        result["potcar_summary"]["symbols"] for result in results if result.get("potcar_summary")
    )
    atom_counts = sorted({int(result["atom_count"]) for result in results})
    adsorbate_index_sets = unique_lists(result["adsorbate_indices"] for result in results)
    slab_index_sets = unique_lists(result["slab_indices"] for result in results)
    problem_counts: dict[str, int] = {}
    for result in results:
        for problem in result["problems"]:
            problem_counts[problem] = problem_counts.get(problem, 0) + 1
    return {
        "valid_count": len(valid),
        "review_count": len(review),
        "invalid_count": len(invalid),
        "element_orders": element_orders,
        "potcar_orders": potcar_orders,
        "atom_counts": atom_counts,
        "adsorbate_index_sets": adsorbate_index_sets,
        "slab_index_sets": slab_index_sets,
        "problem_counts": dict(sorted(problem_counts.items())),
        "consistent_element_order": len(element_orders) <= 1,
        "consistent_potcar_order": len(potcar_orders) <= 1,
        "consistent_atom_count": len(atom_counts) <= 1,
    }


def unique_lists(values: object) -> list[list[object]]:
    unique = []
    seen = set()
    for value in values:
        item = list(value)
        key = tuple(item)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique
