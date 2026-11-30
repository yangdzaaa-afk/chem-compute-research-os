"""Explicit VASP task recommendations and scientific setting defaults."""

from __future__ import annotations

import math
from pathlib import Path

from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.magnetic_seeds import (
    element_table_magmom,
    inherit_collinear_moments,
    propagate_bulk_afm_candidate,
    wyckoff_magnetic_candidates,
)
from chem_compute_vasp.modeling.adsorbate_vibration import adsorbate_vibration_policy
from chem_mcp_shared import JsonDict, normalize_remote_target, optional_string

from servers.vasp_incar_profiles import INCAR_PROFILE_DEFAULTS, VASP_TASK_FAMILY_MATRIX


def vasp_task_family_matrix(arguments: JsonDict) -> JsonDict:
    requested = optional_string(arguments.get("task_family"))
    if requested:
        family = normalize_task_family(requested)
        if family not in VASP_TASK_FAMILY_MATRIX:
            raise ValueError(f"unsupported VASP task family: {family}")
        families = {family: VASP_TASK_FAMILY_MATRIX[family]}
    else:
        families = VASP_TASK_FAMILY_MATRIX
    return {
        "status": "ok",
        "family_count": len(families),
        "families": families,
    }


def vasp_recommend_task_settings(arguments: JsonDict) -> JsonDict:
    from servers.vasp_campaign_paths import snapshot_remote_single_vasp_workdir
    from servers.vasp_compute_audit import parse_vasp_audit_poscar
    from servers.vasp_incar_profiles import normalize_profile
    from servers.vasp_values import is_remote_backend, resolve_vasp_backend

    backend = resolve_vasp_backend(arguments)
    source_workdir = str(arguments["workdir"])
    if is_remote_backend(backend):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_recommend_",
        )
        if snapshot.get("status") != "ok" or not snapshot.get("local_workdir"):
            return {
                "status": "BLOCK",
                "tool": "vasp_recommend_task_settings",
                "backend": "remote",
                "target": target,
                "workdir": source_workdir,
                "source_workdir": source_workdir,
                "blockers": ["remote_snapshot_failed"],
                "warnings": [],
                "side_effect_level": "P0_readonly",
                "can_apply_automatically": False,
                "can_promote_to_success": False,
                "remote": {
                    "status": snapshot.get("status"),
                    "files": snapshot.get("files", []),
                    "execution": snapshot.get("execution", {}),
                },
            }
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments.pop("structure_path", None)
        bare_snapshot = None
        if normalize_task_family(str(arguments.get("task_family") or "relax")) == "phonon" and (
            bare_workdir := optional_string(arguments.get("bare_slab_workdir"))
        ):
            bare_snapshot = snapshot_remote_single_vasp_workdir(
                source_workdir=bare_workdir,
                target=target,
                fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
                max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
                prefix="chem_compute_vasp_bare_slab_",
            )
            local_arguments["bare_slab_workdir"] = (
                bare_snapshot.get("local_workdir") if bare_snapshot.get("status") == "ok" else None
            )
        result = vasp_recommend_task_settings(local_arguments)
        if bare_snapshot is not None and not local_arguments["bare_slab_workdir"]:
            result.setdefault("recommendation", {})["adsorbate_vibration"] = {
                "status": "unavailable",
                "reason": "remote_bare_slab_snapshot_failed",
            }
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

    workdir = Path(source_workdir).resolve()
    family = normalize_task_family(str(arguments.get("task_family") or "relax"))
    if family not in VASP_TASK_FAMILY_MATRIX:
        return {
            "status": "BLOCK",
            "tool": "vasp_recommend_task_settings",
            "backend": "local",
            "workdir": str(workdir),
            "blockers": [f"unsupported_task_family:{family}"],
            "warnings": [],
            "side_effect_level": "P0_readonly",
            "can_apply_automatically": False,
            "can_promote_to_success": False,
        }
    structure_path = Path(str(arguments.get("structure_path") or workdir / "POSCAR")).resolve()
    poscar = parse_vasp_audit_poscar(structure_path)
    blockers: list[str] = []
    warnings: list[str] = []
    assumptions = ["recommendation_is_review_only_not_input_generation"]
    if not poscar.get("parseable"):
        blockers.append("structure_not_parseable")
    surface_axis = (optional_string(arguments.get("surface_axis")) or "z").lower()
    if surface_axis not in {"x", "y", "z"}:
        warnings.append(f"unsupported_surface_axis:{surface_axis}")
        surface_axis = "z"
    assumptions.append("structure_axis_inferred_from_poscar")
    system_type = optional_string(arguments.get("system_type")) or infer_vasp_recommend_system_type(
        family
    )
    method_profile = optional_string(arguments.get("method_profile")) or normalize_profile(family)
    structure_summary = vasp_recommend_structure_summary(poscar, surface_axis)
    atom_indices_index_base = arguments.get("atom_indices_index_base")
    selective = vasp_recommend_selective_dynamics(
        poscar,
        family=family,
        system_type=system_type,
        surface_axis=surface_axis,
        adsorbate_indices=[int(value) for value in arguments.get("adsorbate_indices") or []],
        slab_indices=[int(value) for value in arguments.get("slab_indices") or []],
        atom_indices_index_base=(
            1 if atom_indices_index_base is None else int(atom_indices_index_base)
        ),
        fixed_layer_count=int(arguments.get("fixed_layer_count") or 1),
    )
    warnings.extend(selective["warnings"])
    assumptions.extend(selective["assumptions"])
    recommendation = {
        "selective_dynamics": selective["recommendation"],
        "incar": vasp_recommend_incar_settings(family, method_profile, system_type),
        "kpoints": vasp_recommend_kpoints_settings(family, system_type),
    }
    if arguments.get("include_element_magmom") is True and poscar.get("parseable"):
        seed = element_table_magmom(structure_summary["symbols"], structure_summary["counts"])
        if seed["status"] == "candidate" and family != "soc_magnetism":
            recommendation["incar"]["MAGMOM"] = seed
        else:
            if family == "soc_magnetism" and seed["status"] == "candidate":
                seed = {**seed, "status": "collinear_candidate_only"}
            recommendation["element_magmom"] = seed
    if isinstance(magnetic_order := arguments.get("magnetic_order"), dict):
        recommendation["magnetic_order"] = _recommend_magnetic_order(structure_path, magnetic_order)
    if schedule := arguments.get("aimd_temperature_schedule"):
        if family != "aimd":
            raise ValueError("aimd_temperature_schedule_requires_aimd_task_family")
        recommendation["aimd_temperature_schedule"] = recommend_aimd_temperature_schedule(schedule)
    if family == "phonon" and (bare_workdir := optional_string(arguments.get("bare_slab_workdir"))):
        recommendation["adsorbate_vibration"] = _recommend_adsorbate_vibration(
            structure_path,
            Path(bare_workdir).resolve() / "POSCAR",
            max_distance=float(arguments.get("slab_match_distance_angstrom") or 0.5),
        )
    status = "BLOCK" if blockers else "REVIEW"
    return {
        "status": status,
        "tool": "vasp_recommend_task_settings",
        "backend": "local",
        "workdir": str(workdir),
        "task_family": family,
        "system_type": system_type,
        "method_profile": method_profile,
        "structure_path": str(structure_path),
        "structure_summary": structure_summary,
        "recommendation": recommendation,
        "evidence_mode": optional_string(arguments.get("evidence_mode"))
        or "official_docs_and_internal_profiles",
        "evidence_refs": vasp_recommendation_evidence_refs(family, system_type),
        "assumptions": sorted(set(assumptions)),
        "warnings": sorted(set(warnings)),
        "blockers": blockers,
        "application_plan": {
            "writes_files": False,
            "apply_tool": "future_vasp_apply_recommended_settings",
            "requires_explicit_user_confirmation": True,
            "provenance_required": True,
        },
        "side_effect_level": "P0_readonly",
        "requires_user_review": True,
        "can_apply_automatically": False,
        "can_promote_to_success": False,
    }


def recommend_aimd_temperature_schedule(settings: JsonDict) -> JsonDict:
    """Translate the pure-DFT branches of the site's AIMD-calculation menu."""
    mode = settings["mode"]
    first = settings["initial_k"]
    last = settings.get("final_k", first if mode == "equilibrium" else None)
    if last is None or (mode == "equilibrium" and last != first):
        raise ValueError(
            "annealing_needs_final_temperature_and_equilibrium_needs_equal_temperatures"
        )
    values = (first, last, settings["time_step_fs"])
    if not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("positive_finite_aimd_temperatures_and_step_required")
    overrides = {
        "IBRION": 0,
        "ISYM": 0,
        "NSW": settings["steps"],
        "POTIM": settings["time_step_fs"],
        "NBLOCK": settings["output_interval"],
        "TEBEG": first,
        "TEEND": last,
        "ML_LMLFF": ".FALSE.",
        "SMASS": -1 if mode == "annealing" else 0,
        "MDALGO": 0 if mode == "annealing" else 2,
    }
    return {
        "status": "candidate",
        "method": f"AIMD-calculation.pure_dft.{mode}.v1",
        "incar_overrides": overrides,
        "requires_review": True,
    }


def _recommend_magnetic_order(structure_path: Path, settings: JsonDict) -> JsonDict:
    try:
        if settings["mode"] == "wyckoff":
            return wyckoff_magnetic_candidates(
                structure_path,
                settings.get("group_moments", {}),
                symprec=settings.get("symprec_angstrom", 0.01),
            )
        if settings["mode"] == "inherit_bulk":
            return inherit_collinear_moments(
                structure_path,
                Path(settings["bulk_workdir"]).resolve(),
                settings["bulk_site_map"],
                scale=settings.get("scale", 1.2),
                unmapped_moments=settings.get("unmapped_moments"),
            )
        if settings["mode"] == "distance_afm":
            return propagate_bulk_afm_candidate(
                structure_path,
                Path(settings["bulk_workdir"]).resolve(),
                settings["anchors"],
                tolerance=settings.get("pair_tolerance_angstrom", 0.25),
                scale=settings.get("scale", 1.2),
                excluded_indices=settings.get("excluded_indices", ()),
            )
        raise ValueError("unsupported_magnetic_order_mode")
    except (ImportError, OSError, TypeError, ValueError, KeyError) as exc:
        return {"status": "unavailable", "reason": str(exc)}


def _recommend_adsorbate_vibration(
    structure_path: Path, bare_path: Path, *, max_distance: float
) -> JsonDict:
    from servers.structure import parse_poscar

    try:
        return adsorbate_vibration_policy(
            parse_poscar(bare_path),
            parse_poscar(structure_path),
            max_match_distance_angstrom=max_distance,
        )
    except ImportError:
        return {"status": "unavailable", "reason": "ase_distance_backend_unavailable"}
    except (OSError, ValueError, IndexError) as exc:
        return {"status": "unavailable", "reason": str(exc)}


def infer_vasp_recommend_system_type(family: str) -> str:
    if family in {"slab", "adsorption"}:
        return "slab_adsorbate" if family == "adsorption" else "slab"
    return "bulk_or_molecule"


def vasp_recommend_structure_summary(poscar: JsonDict, surface_axis: str) -> JsonDict:
    coordinates = poscar.get("cartesian") if isinstance(poscar.get("cartesian"), list) else []
    axis_index = {"x": 0, "y": 1, "z": 2}[surface_axis]
    axis_values = [
        float(coord[axis_index])
        for coord in coordinates
        if isinstance(coord, list) and len(coord) >= 3
    ]
    return {
        "parseable": bool(poscar.get("parseable")),
        "atom_count": poscar.get("atom_count"),
        "symbols": poscar.get("symbols") or [],
        "counts": poscar.get("counts") or [],
        "coordinate_mode": poscar.get("coordinate_mode"),
        "selective_dynamics_present": bool(poscar.get("selective_dynamics")),
        "surface_axis": surface_axis,
        "axis_min": min(axis_values) if axis_values else None,
        "axis_max": max(axis_values) if axis_values else None,
        "axis_span": (max(axis_values) - min(axis_values)) if axis_values else None,
        "vacuum_thickness": poscar.get("vacuum_thickness"),
    }


def vasp_recommend_selective_dynamics(
    poscar: JsonDict,
    *,
    family: str,
    system_type: str,
    surface_axis: str,
    adsorbate_indices: list[int],
    slab_indices: list[int],
    atom_indices_index_base: int,
    fixed_layer_count: int,
) -> JsonDict:
    warnings: list[str] = []
    assumptions: list[str] = []
    atom_count = int(poscar.get("atom_count") or 0)
    all_indices = list(range(1, atom_count + 1))
    coordinates = poscar.get("cartesian") if isinstance(poscar.get("cartesian"), list) else []
    axis_index = {"x": 0, "y": 1, "z": 2}[surface_axis]
    if family not in {"relax", "slab", "adsorption"}:
        return {
            "recommendation": {
                "strategy": "not_applicable",
                "fixed_atom_indices": [],
                "mobile_atom_indices": all_indices,
                "requires_user_review": True,
                "confidence": "low",
                "reason": f"Selective dynamics generation is not recommended for {family}.",
            },
            "warnings": [f"selective_dynamics_not_recommended_for:{family}"],
            "assumptions": [],
        }
    if not atom_count or not coordinates:
        return {
            "recommendation": {
                "strategy": "review_required",
                "fixed_atom_indices": [],
                "mobile_atom_indices": [],
                "requires_user_review": True,
                "confidence": "low",
                "reason": "POSCAR coordinates are not parseable.",
            },
            "warnings": ["cannot_recommend_selective_dynamics_without_parseable_structure"],
            "assumptions": [],
        }
    if atom_indices_index_base not in {0, 1}:
        return {
            "recommendation": {
                "strategy": "review_required",
                "fixed_atom_indices": [],
                "mobile_atom_indices": all_indices,
                "requires_user_review": True,
                "confidence": "low",
                "reason": "Atom index base must be explicitly 0 or 1.",
            },
            "warnings": ["atom_indices_index_base_invalid"],
            "assumptions": [],
        }

    def normalize_indices(values: list[int]) -> list[int]:
        return [value + 1 for value in values] if atom_indices_index_base == 0 else list(values)

    normalized_adsorbate_indices = normalize_indices(adsorbate_indices)
    normalized_slab_indices = normalize_indices(slab_indices)
    valid_adsorbate = sorted(
        {idx for idx in normalized_adsorbate_indices if 1 <= idx <= atom_count}
    )
    if normalized_adsorbate_indices and len(valid_adsorbate) != len(
        set(normalized_adsorbate_indices)
    ):
        warnings.append("adsorbate_indices_out_of_range_ignored")
    if not valid_adsorbate and system_type == "slab_adsorbate":
        warnings.append("adsorbate_indices_missing_selective_dynamics_requires_review")
        assumptions.append("adsorbate_identity_not_inferred")
    slab_candidates = sorted(
        {
            idx
            for idx in (normalized_slab_indices or all_indices)
            if 1 <= idx <= atom_count and idx not in set(valid_adsorbate)
        }
    )
    axis_rows = []
    for idx in slab_candidates:
        coord = coordinates[idx - 1]
        if isinstance(coord, list) and len(coord) >= 3:
            axis_rows.append((idx, float(coord[axis_index])))
    axis_rows.sort(key=lambda item: item[1])
    unique_levels: list[float] = []
    for _idx, value in axis_rows:
        if not unique_levels or abs(value - unique_levels[-1]) > 0.35:
            unique_levels.append(value)
        if len(unique_levels) >= fixed_layer_count:
            break
    if not unique_levels and axis_rows:
        unique_levels = [axis_rows[0][1]]
    fixed = [
        idx
        for idx, value in axis_rows
        if any(abs(value - level) <= 0.35 for level in unique_levels)
    ]
    if not fixed and slab_candidates:
        fixed = [slab_candidates[0]]
        warnings.append("fixed_layer_fallback_used")
    mobile = [idx for idx in all_indices if idx not in set(fixed)]
    assumptions.extend(
        [
            "bottom_slab_layer_selected_by_lowest_surface_axis_coordinate",
            (
                "input_atom_indices_are_zero_based_and_converted_to_one_based"
                if atom_indices_index_base == 0
                else "input_atom_indices_are_one_based"
            ),
        ]
    )
    confidence = "medium" if fixed and valid_adsorbate else "low"
    return {
        "recommendation": {
            "strategy": "fix_bottom_slab_layers",
            "surface_axis": surface_axis,
            "fixed_layer_count": fixed_layer_count,
            "fixed_atom_indices": fixed,
            "mobile_atom_indices": mobile,
            "adsorbate_indices": valid_adsorbate,
            "input_atom_indices_index_base": atom_indices_index_base,
            "slab_indices_considered": slab_candidates,
            "selective_flags_preview": {
                str(idx): ("F F F" if idx in set(fixed) else "T T T") for idx in all_indices
            },
            "requires_user_review": True,
            "confidence": confidence,
            "reason": "For slab/adsorbate relaxations, keep the bottom slab layer fixed and relax adsorbate plus exposed slab atoms.",
        },
        "warnings": warnings,
        "assumptions": assumptions,
    }


def vasp_recommend_incar_settings(family: str, method_profile: str, system_type: str) -> JsonDict:
    from servers.vasp_incar_profiles import normalize_profile

    profile = "relax" if "relax" in method_profile.lower() else normalize_profile(family)
    defaults = dict(INCAR_PROFILE_DEFAULTS.get(profile, INCAR_PROFILE_DEFAULTS["relax"]))
    if family in {"slab", "adsorption"} or system_type.startswith("slab"):
        defaults.setdefault("LDIPOL", ".TRUE.")
        defaults.setdefault("IDIPOL", "3")
        defaults.setdefault("ISIF", "2")
    ordered_keys = [
        "ENCUT",
        "EDIFF",
        "EDIFFG",
        "IBRION",
        "NSW",
        "ISIF",
        "ISMEAR",
        "SIGMA",
        "LDIPOL",
        "IDIPOL",
    ]
    return {
        key: {
            "recommended": defaults[key],
            "source": "method_profile_defaults",
            "requires_review": True,
        }
        for key in ordered_keys
        if key in defaults
    }


def vasp_recommend_kpoints_settings(family: str, system_type: str) -> JsonDict:
    matrix = VASP_TASK_FAMILY_MATRIX.get(family, {})
    mesh = list(matrix.get("default_kpoints") or [1, 1, 1])
    strategy = str(matrix.get("kpoints_strategy") or "gamma")
    if family in {"slab", "adsorption"} or system_type.startswith("slab"):
        strategy = "slab-2d"
        if len(mesh) >= 3:
            mesh[2] = 1
    return {
        "strategy": strategy,
        "mesh": mesh,
        "reason": "Use one k-point along the slab/vacuum direction for 2D slab models.",
        "requires_review": True,
    }


def vasp_recommendation_evidence_refs(family: str, system_type: str) -> list[JsonDict]:
    refs: list[JsonDict] = [
        {
            "id": "vasp-wiki-poscar-selective-dynamics",
            "source_type": "official_documentation",
            "title": "VASP Wiki POSCAR",
            "url": "https://www.vasp.at/wiki/index.php/POSCAR",
            "supports": ["selective_dynamics_flags", "coordinate_interpretation"],
        },
        {
            "id": "vasp-wiki-structure-optimization",
            "source_type": "official_documentation",
            "title": "VASP Wiki structure optimization / INCAR relaxation tags",
            "url": "https://www.vasp.at/wiki/index.php/Structure_optimization",
            "supports": ["NSW", "IBRION", "EDIFFG", "ISIF"],
        },
        {
            "id": "vasp-wiki-kpoints",
            "source_type": "official_documentation",
            "title": "VASP Wiki KPOINTS",
            "url": "https://www.vasp.at/wiki/index.php/KPOINTS",
            "supports": ["kpoint_mesh_strategy"],
        },
        {
            "id": "chem-compute-internal-vasp-task-family-matrix",
            "source_type": "internal_method_profile",
            "title": "Chem Compute VASP task-family matrix and INCAR defaults",
            "url": "repo://tools/mcp/servers/vasp.py",
            "supports": [family, system_type],
        },
    ]
    if system_type.startswith("slab"):
        refs.append(
            {
                "id": "vasp-wiki-low-dimensional-systems",
                "source_type": "official_documentation",
                "title": "VASP Wiki low-dimensional systems and slab/vacuum modeling",
                "url": "https://www.vasp.at/wiki/index.php/Category:Low-dimensional_systems",
                "supports": ["slab_vacuum_axis", "two_dimensional_kpoints"],
            }
        )
    return refs
