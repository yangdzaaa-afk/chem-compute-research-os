"""Deterministic, side-effect-free ASE candidates from an authoritative DTO.

These are geometry candidates, not prepared calculation inputs or accepted
scientific models.  Parent bytes, task history and files are never mutated.
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Mapping
from hashlib import sha256
from typing import Any, TypedDict, cast

from chem_compute_core.project_scientific import (
    ScientificEditError,
    candidate_operation_capabilities,
    checked_constraints,
    checked_geometry,
)

PROTOCOL_VERSION = "chem_compute.structure.candidate.v1"
_MAX_ATOMS = 20000
class _AdsorbateContactProfile(TypedDict):
    protocol_version: str
    default_minimum_distance: float
    default_screening_cutoff: float
    maximum_screening_cutoff: float
    output_limit: int
    max_nbins: int


_ADSORBATE_CONTACT_PROFILE: _AdsorbateContactProfile = {
    "protocol_version": "chem_compute.structure.adsorbate_contacts.v1",
    "default_minimum_distance": 0.5,
    "default_screening_cutoff": 3.0,
    "maximum_screening_cutoff": 5.0,
    "output_limit": 100,
    "max_nbins": 20000,
}


def geometry_from_source(source: Mapping[str, Any]) -> dict[str, Any]:
    geometry = checked_geometry(source)
    geometry.setdefault("constraints", [])
    if "site_properties" not in geometry:
        geometry["site_properties"] = copy.deepcopy(
            (source.get("metadata") or {}).get("site_properties") or {}
        )
    return geometry


def serialize_structure_candidate(
    source: Mapping[str, Any],
    geometry: Mapping[str, Any],
    target_format: str,
    *,
    acknowledged_losses: Any=(),
    source_content: bytes | None = None,
    engine: str | None = None,
    require_ack: bool = True,
    adapter: Any=None,
) -> dict[str, Any]:
    from chem_compute_core.project_structure_conversion import (
        serialize_structure_candidate as serialize,
    )

    return serialize(
        source,
        geometry,
        target_format,
        acknowledged_losses=acknowledged_losses,
        source_content=source_content,
        engine=engine,
        require_ack=require_ack,
        adapter=adapter,
    )


def preview_structure_candidate(
    source: Mapping[str, Any],
    geometry: Mapping[str, Any] | None,
    operation: str,
    parameters: Mapping[str, Any],
) -> dict[str, Any]:
    import numpy as np
    from ase import Atoms
    from ase.build import make_supercell, surface
    from ase.data import atomic_numbers

    _check_source(source)
    if not isinstance(parameters, Mapping):
        raise ScientificEditError("candidate_parameters_object_required")
    parameters = copy.deepcopy(dict(parameters))
    proposed = geometry_from_source(source) if geometry is None else checked_geometry(geometry)
    if "constraints" not in proposed:
        proposed["constraints"] = _inherited_constraints(source, proposed["site_ids"])
    if "site_properties" not in proposed:
        proposed["site_properties"] = _inherited_properties(source, proposed["site_ids"])
    if len(proposed["symbols"]) > _MAX_ATOMS:
        raise ScientificEditError("candidate_atom_budget_exceeded")
    try:
        atoms = Atoms(
            proposed["symbols"],
            positions=proposed["positions"],
            cell=proposed["cell"],
            pbc=proposed["pbc"],
        )
    except (ValueError, KeyError) as exc:
        raise ScientificEditError("candidate_elements_invalid") from exc
    if any(atoms.pbc) and atoms.cell.rank != 3:
        raise ScientificEditError("periodic_candidate_requires_full_rank_cell")
    cast(Any, atoms.new_array)("candidate_parent_index", np.arange(len(atoms), dtype=int))
    warnings = []
    regeneration = ["input_bundle_check"]
    constraints = copy.deepcopy(proposed["constraints"])
    properties = copy.deepcopy(proposed["site_properties"])
    effective: dict[str, Any] = copy.deepcopy(dict(parameters))
    new_adsorbate = None

    if operation == "supercell":
        _require_periodic(atoms)
        matrix = parameters.get("matrix")
        if matrix is None:
            repeat = _integers(parameters.get("repeat"), 3, "supercell_repeat", minimum=1)
            matrix = np.diag(repeat).tolist()
        if not isinstance(matrix, list) or len(matrix) != 3:
            raise ScientificEditError("supercell_integer_matrix_required")
        matrix = np.asarray([_integers(row, 3, "supercell_matrix") for row in matrix], dtype=int)
        determinant = round(float(np.linalg.det(matrix)))
        if determinant <= 0 or determinant * len(atoms) > _MAX_ATOMS:
            raise ScientificEditError("supercell_positive_determinant_and_atom_budget_required")
        if np.any(matrix - np.diag(np.diag(matrix))) and any(
            item["basis"] == "fractional" and not all(item["mask"]) for item in constraints
        ):
            raise ScientificEditError(
                "sheared_supercell_partial_fractional_constraints_require_explicit_remapping"
            )
        atoms = cast(Any, make_supercell)(atoms, matrix, wrap=False, order="cell-major")
        effective = {"matrix": matrix.tolist(), "wrap": False, "order": "cell-major"}
        regeneration.extend(["kpoints", "per_atom_parameters", "restart_files"])
    elif operation == "center":
        vacuum = _number(parameters.get("vacuum"), "vacuum", positive=True)
        axes = _integers(parameters.get("axis"), None, "center_axis", minimum=0, maximum=2)
        if not axes or len(set(axes)) != len(axes):
            raise ScientificEditError("center_unique_axes_required")
        cast(Any, atoms.center)(vacuum=vacuum, axis=axes)
        effective = {"vacuum": vacuum, "axis": axes, "vacuum_definition": "angstrom_on_each_side"}
        regeneration.extend(["cell_dependent_parameters", "kpoints", "restart_files"])
    elif operation == "surface":
        _require_periodic(atoms)
        miller = _integers(parameters.get("miller"), 3, "surface_miller")
        layers = _integer(parameters.get("layers"), "surface_layers", minimum=1)
        vacuum = _number(parameters.get("vacuum"), "surface_vacuum", positive=True)
        termination = parameters.get("termination")
        if termination != 0 or type(termination) is not int:
            raise ScientificEditError("only_ase_standard_termination_zero_is_supported")
        if parameters.get("conventional_cell") is not True:
            raise ScientificEditError("surface_requires_explicit_conventional_cell_confirmation")
        if not any(miller) or layers * len(atoms) > _MAX_ATOMS:
            raise ScientificEditError("surface_indices_or_atom_budget_invalid")
        if any(not all(item["mask"]) for item in constraints):
            raise ScientificEditError(
                "surface_partial_constraints_require_explicit_orientation_mapping"
            )
        periodic = parameters.get("periodic", True)
        if type(periodic) is not bool:
            raise ScientificEditError("surface_periodic_boolean_required")
        atoms = cast(Any, surface)(atoms, miller, layers, vacuum=vacuum, periodic=periodic)
        effective = {
            "miller": miller,
            "layers": layers,
            "vacuum": vacuum,
            "periodic": periodic,
            "conventional_cell": True,
            "termination": 0,
            "termination_policy": "ase_standard_cut_only",
        }
        warnings.extend(
            [
                "surface_termination_and_stoichiometry_require_review",
                "slab_and_vacuum_convergence_not_established",
            ]
        )
        regeneration.extend(
            ["kpoints", "per_atom_parameters", "slab_dipole_and_boundary_settings", "restart_files"]
        )
    elif operation in {"vacancy", "substitute", "translate", "rotate", "constraints"}:
        selected = _selection(parameters.get("site_ids"), proposed["site_ids"])
        if operation == "vacancy":
            if len(selected) == len(atoms):
                raise ScientificEditError("candidate_cannot_remove_all_atoms")
            cast(Any, atoms).__delitem__(selected)
            regeneration.extend(
                ["stoichiometry_charge_spin", "per_atom_parameters", "restart_files"]
            )
        elif operation == "substitute":
            symbol = parameters.get("symbol")
            if not isinstance(symbol, str) or symbol not in atomic_numbers or symbol == "X":
                raise ScientificEditError("substitution_real_element_symbol_required")
            for index in selected:
                atoms[index].symbol = symbol
            regeneration.extend(
                [
                    "species_potentials_and_basis",
                    "stoichiometry_charge_spin",
                    "per_atom_parameters",
                    "restart_files",
                ]
            )
        elif operation == "translate":
            vector = _vector(parameters.get("vector"), "translation_vector")
            atoms.positions[selected] += vector
            effective = {"site_ids": parameters["site_ids"], "vector": vector, "unit": "angstrom"}
        elif operation == "rotate":
            axis = _vector(parameters.get("axis"), "rotation_axis")
            center = _vector(parameters.get("center"), "rotation_center")
            angle = _number(parameters.get("angle_degrees"), "rotation_angle")
            if np.linalg.norm(axis) <= 1e-14:
                raise ScientificEditError("rotation_axis_nonzero_required")
            group = atoms[selected]
            cast(Any, group.rotate)(angle, axis, center=center, rotate_cell=False)
            atoms.positions[selected] = group.positions
            effective = {
                "site_ids": parameters["site_ids"],
                "axis": axis,
                "center": center,
                "angle_degrees": angle,
                "cell_rotation": False,
            }
        else:
            mode = parameters.get("mode", "set")
            if mode not in {"set", "remove"}:
                raise ScientificEditError("constraint_mode_not_supported")
            selected_ids = {proposed["site_ids"][index] for index in selected}
            constraints = [item for item in constraints if item["site_id"] not in selected_ids]
            if mode == "set":
                mask, basis = parameters.get("mask"), parameters.get("basis")
                constraints.extend(
                    {"site_id": identifier, "mask": mask, "basis": basis}
                    for identifier in selected_ids
                )
                constraints = checked_constraints(constraints, proposed["site_ids"])
                if basis == "fractional" and atoms.cell.rank != 3:
                    raise ScientificEditError("fractional_constraints_require_full_rank_cell")
            effective["mode"] = mode
            regeneration.append("constraint_dependent_checks")
        if operation in {"translate", "rotate"} and any(
            item["site_id"] in parameters["site_ids"] for item in constraints
        ):
            warnings.append("manually_moved_constrained_sites_keep_their_component_constraints")
    elif operation == "adsorbate":
        effective, new_adsorbate = _place_adsorbate_candidate(
            atoms, parameters, proposed, warnings=warnings, regeneration=regeneration)
    else:
        raise ScientificEditError("candidate_operation_not_supported")

    return cast(dict[str, Any], _finish_candidate_preview(source, proposed, operation, effective, atoms=atoms,
        constraints=constraints, properties=properties, new_adsorbate=new_adsorbate,
        warnings=warnings, regeneration=regeneration))


def _place_adsorbate_candidate(atoms: Any, parameters: Any, proposed: Any, *, warnings: Any, regeneration: Any) -> Any:
    import numpy as np
    from ase import Atoms
    from ase.build import add_adsorbate

    if atoms.cell.rank != 3 or not np.allclose(atoms.cell.array[:2, 2], 0, atol=1e-10):
        raise ScientificEditError("adsorbate_requires_xy_surface_with_cartesian_z_normal")
    new_adsorbate = checked_geometry(parameters.get("adsorbate_geometry", {}))
    if any(new_adsorbate["pbc"]) or any(
        value for row in new_adsorbate["cell"] for value in row
    ):
        raise ScientificEditError("adsorbate_must_be_nonperiodic_molecule")
    index = _integer(
        parameters.get("molecule_index"),
        "adsorbate_molecule_index",
        minimum=0,
        maximum=len(new_adsorbate["symbols"]) - 1,
    )
    height = _number(parameters.get("height"), "adsorbate_height", positive=True)
    if parameters.get("height_reference", "surface_top") != "surface_top":
        raise ScientificEditError("adsorbate_height_reference_not_supported")
    if parameters.get("binding_site_id") is not None:
        selected = _selection([parameters["binding_site_id"]], proposed["site_ids"])
        position = atoms.positions[selected[0], :2].tolist()
    else:
        position = _vector(parameters.get("position_xy"), "adsorbate_position_xy", length=2)
    adsorbate = Atoms(new_adsorbate["symbols"], positions=new_adsorbate["positions"])
    molecule_axis, direction = parameters.get("molecule_axis"), parameters.get("direction")
    if (molecule_axis is None) != (direction is None):
        raise ScientificEditError(
            "adsorbate_orientation_requires_both_molecule_axis_and_direction"
        )
    orientation: dict[str, Any] = {"mode": "preserve_supplied_geometry"}
    if molecule_axis is not None:
        molecule_axis = _vector(molecule_axis, "adsorbate_molecule_axis")
        direction = _vector(direction, "adsorbate_direction")
        if np.linalg.norm(molecule_axis) <= 1e-14 or np.linalg.norm(direction) <= 1e-14:
            raise ScientificEditError("adsorbate_orientation_vectors_must_be_nonzero")
        cast(Any, adsorbate.rotate)(
            molecule_axis,
            direction,
            center=adsorbate.positions[index].copy(),
            rotate_cell=False,
        )
        orientation = {
            "mode": "align_molecule_axis_to_direction",
            "molecule_axis": molecule_axis,
            "direction": direction,
            "center": "binding_atom",
            "molecule_index": index,
        }
        if any(not all(item["mask"]) for item in new_adsorbate.get("constraints", [])):
            warnings.append("rotated_adsorbate_retains_declared_global_constraint_components")
    minimum_distance = _number(
        parameters.get(
            "minimum_distance", _ADSORBATE_CONTACT_PROFILE["default_minimum_distance"]
        ),
        "adsorbate_minimum_distance",
        positive=True,
    )
    if minimum_distance > _ADSORBATE_CONTACT_PROFILE["maximum_screening_cutoff"]:
        raise ScientificEditError("adsorbate_contact_threshold_exceeds_local_screening_limit")
    if len(atoms) + len(adsorbate) > _MAX_ATOMS:
        raise ScientificEditError("candidate_atom_budget_exceeded")
    cast(Any, adsorbate.new_array)("candidate_parent_index", -np.arange(1, len(adsorbate) + 1, dtype=int))
    cast(Any, add_adsorbate)(atoms, adsorbate, height, position=position, mol_index=index)
    effective = {
        **parameters,
        "position_xy": position,
        "height": height,
        "molecule_index": index,
        "height_reference": "surface_top",
        "orientation": orientation,
        "minimum_distance": minimum_distance,
        "contact_screening_profile": _ADSORBATE_CONTACT_PROFILE["protocol_version"],
        "minimum_distance_source": "explicit"
        if "minimum_distance" in parameters
        else "default_v1",
    }
    regeneration.extend(
        [
            "species_potentials_and_basis",
            "stoichiometry_charge_spin",
            "per_atom_parameters",
            "restart_files",
        ]
    )
    warnings.append("adsorbate_placement_is_unrelaxed_candidate")
    return effective, new_adsorbate


def _finish_candidate_preview(source: Any, proposed: Any, operation: Any, effective: Any, *, atoms: Any,
                              constraints: Any, properties: Any, new_adsorbate: Any, warnings: Any, regeneration: Any) -> Any:
    parents = atoms.get_array("candidate_parent_index").tolist()
    digest = _digest(
        {
            "source": source["source_sha256"],
            "geometry": proposed,
            "operation": operation,
            "parameters": effective,
        }
    )
    identifiers = _mapped_identifiers(proposed["site_ids"], parents, digest)
    mapped_constraints = []
    by_parent = {item["site_id"]: item for item in constraints}
    for identifier, parent in zip(identifiers, parents, strict=True):
        inherited = (
            by_parent.get(proposed["site_ids"][parent])
            if parent >= 0
            else next(
                (
                    item
                    for item in (new_adsorbate or {}).get("constraints", [])
                    if item["site_id"] == new_adsorbate["site_ids"][-parent - 1]
                ),
                None,
            )
        )
        if inherited:
            mapped_constraints.append({**inherited, "site_id": identifier})
    mapped_properties = _mapped_properties(properties, parents, new_adsorbate)
    result_geometry = {
        "symbols": atoms.get_chemical_symbols(),
        "positions": atoms.positions.tolist(),
        "cell": atoms.cell.array.tolist(),
        "pbc": atoms.pbc.tolist(),
        "site_ids": identifiers,
        "constraints": checked_constraints(mapped_constraints, identifiers),
        "site_properties": mapped_properties,
    }
    result_geometry = checked_geometry(result_geometry)
    contact_report = None
    if operation == "adsorbate":
        contact_report = _adsorbate_contacts(
            atoms,
            identifiers,
            len(proposed["symbols"]),
            effective["minimum_distance"],
            effective["minimum_distance_source"],
        )
        if contact_report["too_close_count"]:
            warnings.append("adsorbate_substrate_contacts_below_display_screening_threshold")
    if (source.get("metadata") or {}).get("has_calculation_labels"):
        warnings.append("source_calculation_labels_are_invalid_for_candidate")
        regeneration.append("reference_calculation_labels")
    if source.get("format") == "gro":
        regeneration.extend(["md_topology_and_atom_mapping", "tpr_recompile"])
    if source.get("format") == "gaussian-input" and operation in {
        "supercell",
        "surface",
        "vacancy",
        "substitute",
        "adsorbate",
    }:
        regeneration.append("gaussian_route_charge_spin_connectivity_basis")
    lineage = {
        "protocol_version": PROTOCOL_VERSION,
        "source_sha256": source["source_sha256"],
        "operation": operation,
        "parameters": effective,
        "site_mapping": [
            {
                "source_site_id": identifier,
                "target_site_ids": [
                    identifiers[index]
                    for index, parent in enumerate(parents)
                    if parent == source_index
                ],
            }
            for source_index, identifier in enumerate(proposed["site_ids"])
        ],
        "candidate_sha256": _digest(result_geometry),
        "scientific_qualification": "unassessed_candidate",
    }
    return {
        "geometry": result_geometry,
        "lineage": lineage,
        "warnings": list(dict.fromkeys(warnings)),
        "requires_regeneration": list(dict.fromkeys(regeneration)),
        "candidate_only": True,
        **({"contact_report": contact_report} if contact_report is not None else {}),
    }



def _adsorbate_contacts(
    atoms: Any,
    identifiers: list[str],
    substrate_count: int,
    minimum_distance: float,
    threshold_source: str,
) -> dict[str, Any]:
    import numpy as np
    from ase.neighborlist import neighbor_list

    profile = _ADSORBATE_CONTACT_PROFILE
    cutoff = max(profile["default_screening_cutoff"], minimum_distance)
    i, j, distances, shifts = cast(Any, neighbor_list)(
        "ijdS", atoms, cutoff=cutoff, self_interaction=False, max_nbins=profile["max_nbins"]
    )
    cross = (i < substrate_count) & (j >= substrate_count)
    selected = np.flatnonzero(cross)
    close = selected[distances[selected] < minimum_distance]

    def pair(index: int) -> dict[str, Any]:
        return {
            "distance": float(distances[index]),
            "source_site_id": identifiers[int(i[index])],
            "adsorbate_site_id": identifiers[int(j[index])],
            "periodic_shift": shifts[index].astype(int).tolist(),
        }

    nearest = int(selected[np.argmin(distances[selected])]) if len(selected) else None
    # Bound serialized contacts while retaining the full observed/close count.
    order = sorted(
        close.tolist(),
        key=lambda index: (
            float(distances[index]),
            int(i[index]),
            int(j[index]),
            tuple(shifts[index]),
        ),
    )
    contacts = [pair(index) for index in order[: profile["output_limit"]]]
    return {
        "protocol_version": profile["protocol_version"],
        "unit": "angstrom",
        "screening_purpose": "display_proximity_screen_only",
        "screening_scope": "substrate_to_new_adsorbate_pairs_within_cutoff",
        "minimum_distance": minimum_distance,
        "threshold_source": threshold_source,
        "screening_cutoff": cutoff,
        "minimum_observed_distance": float(distances[nearest]) if nearest is not None else None,
        "nearest_pair": pair(nearest) if nearest is not None else None,
        "observed_pair_count": len(selected),
        "too_close_count": len(close),
        "reported_too_close_count": len(contacts),
        "output_limit": profile["output_limit"],
        "truncated": len(close) > len(contacts),
        "too_close_contacts": contacts,
        "scientific_qualification_passed": False,
    }


def _check_source(
    source: Mapping[str, Any], *, allow_unverified_gro_coordinates: bool = False
) -> None:
    digest = source.get("source_sha256")
    if (
        not isinstance(digest, str)
        or len(digest) != 64
        or any(c not in "0123456789abcdef" for c in digest)
    ):
        raise ScientificEditError("authoritative_source_hash_required")
    capabilities = candidate_operation_capabilities(source)
    unsupported = next((item for item in capabilities if not item["supported"]), None)
    common = source.get("metadata") or {}
    if common.get("is_ordered") is False or common.get("partial_occupancy"):
        raise ScientificEditError("ordered_full_occupancy_structure_required")
    if common.get("frames", 1) != 1:
        raise ScientificEditError("explicit_single_frame_required")
    if (
        common.get("element_identity_trusted") is False
        or "gro_element_inference_requires_explicit_topology_mapping" in source.get("blockers", [])
    ) and not (allow_unverified_gro_coordinates and source.get("format") == "gro"):
        raise ScientificEditError("explicit_topology_element_mapping_required")
    if not source.get("symbols"):
        raise ScientificEditError(
            unsupported["reason"] if unsupported else "explicit_cartesian_geometry_required"
        )


def _inherited_constraints(
    source: Mapping[str, Any], identifiers: list[str]
) -> list[dict[str, Any]]:
    return copy.deepcopy(
        [item for item in source.get("constraints", []) if item["site_id"] in identifiers]
    )


def _inherited_properties(source: Mapping[str, Any], identifiers: list[str]) -> dict[str, Any]:
    original_ids = source["site_ids"]
    properties = (source.get("metadata") or {}).get("site_properties") or {}
    if properties and any(identifier not in original_ids for identifier in identifiers):
        raise ScientificEditError("new_site_properties_require_explicit_values")
    return {
        key: [copy.deepcopy(values[original_ids.index(identifier)]) for identifier in identifiers]
        for key, values in properties.items()
    }


def _mapped_properties(
    properties: dict[str, Any], parents: list[int], adsorbate: Mapping[str, Any] | None
) -> dict[str, Any]:
    ads_properties = (adsorbate or {}).get("site_properties", {})
    keys = set(properties) | set(ads_properties)
    if adsorbate and set(properties) != set(ads_properties):
        raise ScientificEditError("adsorbate_site_properties_require_explicit_values")
    return {
        key: [
            copy.deepcopy(
                properties[key][parent] if parent >= 0 else ads_properties[key][-parent - 1]
            )
            for parent in parents
        ]
        for key in sorted(keys)
    }


def _mapped_identifiers(original: list[str], parents: list[int], digest: str) -> list[str]:
    seen = set()
    result = []
    for index, parent in enumerate(parents):
        if parent >= 0 and parent not in seen:
            result.append(original[parent])
            seen.add(parent)
        else:
            result.append(f"new:{digest}:{index}")
    return result


def _selection(value: Any, identifiers: list[str]) -> list[int]:
    if (
        not isinstance(value, list)
        or not value
        or not all(isinstance(item, str) for item in value)
        or len(set(value)) != len(value)
        or any(identifier not in identifiers for identifier in value)
    ):
        raise ScientificEditError("candidate_selected_site_ids_invalid")
    return [identifiers.index(identifier) for identifier in value]


def _integer(
    value: Any, field: str, *, minimum: int | None = None, maximum: int | None = None
) -> int:
    if (
        type(value) is not int
        or (minimum is not None and value < minimum)
        or (maximum is not None and value > maximum)
    ):
        raise ScientificEditError(field + "_invalid")
    return value


def _integers(
    value: Any,
    length: int | None,
    field: str,
    *,
    minimum: int | None = None,
    maximum: int | None = None,
) -> list[int]:
    if not isinstance(value, list) or (length is not None and len(value) != length):
        raise ScientificEditError(field + "_invalid")
    return [_integer(item, field, minimum=minimum, maximum=maximum) for item in value]


def _number(value: Any, field: str, *, positive: bool = False) -> float:
    if type(value) not in {int, float} or not math.isfinite(value) or (positive and value <= 0):
        raise ScientificEditError(field + "_invalid")
    return float(value)


def _vector(value: Any, field: str, *, length: int = 3) -> list[float]:
    if not isinstance(value, list) or len(value) != length:
        raise ScientificEditError(field + "_invalid")
    return [_number(item, field) for item in value]


def _require_periodic(atoms: Any) -> None:
    if not all(atoms.pbc) or atoms.cell.rank != 3:
        raise ScientificEditError("three_periodic_axes_required")


def _digest(value: Any) -> str:
    try:
        return sha256(
            json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
        ).hexdigest()
    except (TypeError, ValueError) as exc:
        raise ScientificEditError("candidate_parameters_must_be_finite_json") from exc
