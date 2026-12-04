"""Explicit standalone candidate serialization with loss and readback checks."""

from __future__ import annotations

import copy
import io
from collections.abc import Mapping, Sequence
from hashlib import sha256
from typing import Any, cast

from chem_compute_core.project_constraints import apply_geometry_constraints, constraints_from_ase
from chem_compute_core.project_scientific import (
    ProjectScientificAdapter,
    ScientificEditError,
    checked_geometry,
    same_geometry,
    source_site_ids,
    structure_capabilities,
    structure_dto,
)
from chem_compute_core.project_structure_candidates import _check_source, geometry_from_source


def serialize_structure_candidate(
    source: Mapping[str, Any],
    geometry: Mapping[str, Any],
    target_format: str,
    *,
    acknowledged_losses: Sequence[str] = (),
    source_content: bytes | None = None,
    engine: str | None = None,
    require_ack: bool = True,
    adapter: ProjectScientificAdapter | None = None,
) -> dict[str, Any]:
    import numpy as np
    from ase import Atoms
    from ase.io import write

    format = {"poscar": "vasp", "gjf": "gaussian-input", "com": "gaussian-input"}.get(
        target_format.lower(), target_format.lower()
    )
    # A native GRO edit keeps the original atom-name/residue container and
    # source sites. It needs no chemical inference; generic conversion does.
    _check_source(source, allow_unverified_gro_coordinates=format == "gro")
    proposed = checked_geometry(geometry)
    original = geometry_from_source(source)
    proposed.setdefault(
        "constraints",
        [
            copy.deepcopy(item)
            for item in original["constraints"]
            if item["site_id"] in proposed["site_ids"]
        ],
    )
    if "site_properties" not in proposed:
        if proposed["site_ids"] != original["site_ids"] and original["site_properties"]:
            raise ScientificEditError("candidate_site_properties_require_explicit_mapping")
        proposed["site_properties"] = copy.deepcopy(original["site_properties"])
    if format not in {"xyz", "extxyz", "vasp", "cif", "gaussian-input", "gro"}:
        raise ScientificEditError("candidate_target_format_not_supported")
    if source_content is not None and sha256(source_content).hexdigest() != source["source_sha256"]:
        raise ScientificEditError("candidate_source_hash_mismatch")
    if format in {"gaussian-input", "gro"}:
        if source["format"] != format or source_content is None or adapter is None:
            raise ScientificEditError("candidate_original_container_adapter_required")
        content = adapter.write_structure(source["path"], source_content, proposed)
        dto = adapter.read_structure(source["path"], content)
        return {
            "content": content,
            "structure": dto,
            "conversion_losses": [],
            "requires_regeneration": ["input_bundle_check"]
            + (["tpr_recompile"] if format == "gro" else []),
            "losses_acknowledged": True,
            "source_sha256": source["source_sha256"],
        }

    losses, regeneration = _source_losses(source, proposed)
    expected = copy.deepcopy(proposed)
    if format == "xyz":
        if np.any(expected["cell"]) or any(expected["pbc"]):
            losses.append("cell_and_periodic_boundary_metadata_removed")
        expected["cell"] = [[0.0] * 3 for _ in range(3)]
        expected["pbc"] = [False] * 3
    elif format in {"vasp", "cif"}:
        if abs(float(np.linalg.det(expected["cell"]))) < 1e-12:
            raise ScientificEditError("candidate_target_requires_explicit_full_rank_cell")
        if expected["pbc"] != [True, True, True]:
            losses.append("target_imposes_three_periodic_directions")
            expected["pbc"] = [True, True, True]
    expected["constraints"], constraint_losses = _target_constraints(expected, format)
    losses.extend(constraint_losses)
    properties = copy.deepcopy(expected.get("site_properties", {}))
    if properties and format != "extxyz":
        losses.append("site_properties_not_representable_in_target")
        expected["site_properties"] = {}
    elif format == "extxyz":
        unsupported = [
            key
            for key, values in properties.items()
            if key
            in {
                "species",
                "pos",
                "positions",
                "numbers",
                "move_mask",
                "forces",
                "stress",
                "energy",
                "free_energy",
            }
            or not _array_representable(values)
        ]
        if unsupported:
            losses.append("unsupported_or_stale_site_properties_removed")
            expected["site_properties"] = {
                key: values for key, values in properties.items() if key not in unsupported
            }
    try:
        atoms = Atoms(
            expected["symbols"],
            positions=expected["positions"],
            cell=expected["cell"],
            pbc=expected["pbc"],
        )
        apply_geometry_constraints(atoms, expected["constraints"], expected["site_ids"])
        for key, values in expected["site_properties"].items():
            cast(Any, atoms.new_array)(key, np.asarray(values))
        if format == "cif":
            content, dto, cif_losses = _serialize_cif(engine or source["engine"], atoms, expected)
            losses.extend(cif_losses)
        else:
            buffer = io.StringIO()
            if format == "vasp":
                from ase.io.vasp import write_vasp

                write_vasp(buffer, atoms, direct=True, sort=False, vasp5=True)
            else:
                write(buffer, atoms, format=format)
            content = buffer.getvalue().encode("utf-8")
            dto = _read_candidate(engine or source["engine"], format, content)
    except ScientificEditError:
        raise
    except (ValueError, TypeError, RuntimeError, KeyError, OSError) as exc:
        raise ScientificEditError("candidate_cannot_be_serialized_losslessly") from exc
    if format != "cif":
        comparison = _source_ids_for_comparison(dto, expected["site_ids"])
        if not same_geometry(comparison, expected, atol=1e-8):
            raise ScientificEditError("candidate_geometry_round_trip_mismatch")
        if dto.get("metadata", {}).get("site_properties", {}) != expected["site_properties"]:
            raise ScientificEditError("candidate_site_properties_round_trip_mismatch")
    losses = list(dict.fromkeys(losses))
    regeneration = list(dict.fromkeys([*regeneration, "input_bundle_check"]))
    missing = [loss for loss in losses if loss not in acknowledged_losses]
    if require_ack and missing:
        raise ScientificEditError(
            "candidate_conversion_loss_acknowledgement_required", blockers=missing
        )
    dto.setdefault("metadata", {})["site_id_mapping"] = dict(
        zip(proposed["site_ids"], dto["site_ids"], strict=True)
    )
    dto["metadata"]["candidate_source_sha256"] = source["source_sha256"]
    return {
        "content": content,
        "structure": dto,
        "conversion_losses": losses,
        "requires_regeneration": regeneration,
        "losses_acknowledged": not missing,
        "source_sha256": source["source_sha256"],
        "target_format": format,
        "lineage": {
            "source_sha256": source["source_sha256"],
            "operation": "explicit_format_conversion",
            "target_format": format,
            "source_path": source.get("path"),
            "site_mapping": dto["metadata"]["site_id_mapping"],
        },
    }


def _source_losses(
    source: Mapping[str, Any], geometry: Mapping[str, Any]
) -> tuple[list[str], list[str]]:
    metadata = source.get("metadata") or {}
    losses, regeneration = [], ["input_bundle_check"]
    format = source.get("format")
    if format == "gaussian-input":
        losses.append("gaussian_input_container_removed")
        regeneration.append("gaussian_route_charge_spin_connectivity_basis")
    if format == "gro":
        losses.append("gro_residue_topology_and_velocity_container_removed")
        regeneration.extend(["md_topology_and_atom_mapping", "tpr_recompile"])
    if format == "vasp":
        if any(value.strip() for value in metadata.get("site_suffixes", [])):
            losses.append("poscar_original_site_annotations_replaced")
        if metadata.get("extra_blocks_bytes", 0):
            losses.append("poscar_velocity_and_extra_state_removed")
        regeneration.append("restart_files")
    if format == "cif":
        losses.append("cif_source_symmetry_refinement_container_replaced_by_expanded_p1")
        if any(
            any(not name.isalpha() for name in item)
            for item in metadata.get("species_occupancies", [])
        ):
            losses.append("cif_species_oxidation_states_removed")
    if metadata.get("has_calculation_labels"):
        losses.append("source_calculation_labels_removed")
        regeneration.append("reference_calculation_labels")
    if metadata.get("info"):
        losses.append("source_non_geometric_header_properties_removed")
    if geometry["symbols"] != source.get("symbols") or geometry["site_ids"] != source.get(
        "site_ids"
    ):
        regeneration.extend(
            ["per_atom_parameters", "species_potentials_and_basis", "stoichiometry_charge_spin"]
        )
    return losses, regeneration


def _target_constraints(
    geometry: Mapping[str, Any], format: str
) -> tuple[list[dict[str, Any]], list[str]]:
    import numpy as np

    constraints = copy.deepcopy(geometry["constraints"])
    if not constraints:
        return [], []
    if format in {"xyz", "cif"}:
        return [], ["constraints_not_representable_in_target"]
    desired_basis = "fractional" if format == "vasp" else "cartesian"
    cell = np.asarray(geometry["cell"])
    aligned = np.allclose(cell - np.diag(np.diag(cell)), 0, atol=1e-12)
    if (
        any(item["basis"] != desired_basis and not all(item["mask"]) for item in constraints)
        and not aligned
    ):
        return [], ["constraint_basis_not_representable_in_target"]
    for item in constraints:
        item["basis"] = desired_basis
    return constraints, []


def _read_candidate(engine: str, format: str, content: bytes) -> dict[str, Any]:
    if format in {"xyz", "extxyz"}:
        from chem_compute_core.project_structure_io import read_xyz_structure

        return read_xyz_structure(engine, "candidate." + format, content)
    from ase.io.vasp import read_vasp_configuration

    atoms = cast(Any, read_vasp_configuration)(io.StringIO(content.decode()))
    constraints = constraints_from_ase(atoms, source_site_ids(content, len(atoms)))
    for item in constraints:
        item["basis"] = "fractional"
    return structure_dto(
        engine=engine,
        path="candidate.vasp",
        content=content,
        format="vasp",
        symbols=atoms.get_chemical_symbols(),
        positions=atoms.positions.tolist(),
        cell=atoms.cell.array.tolist(),
        pbc=atoms.pbc.tolist(),
        constraints=constraints,
        metadata={"adapter_version": "ase-candidate-vasp-v1"},
        capabilities=structure_capabilities(
            {"coordinates": True, "cell": True, "constraints": True},
            save_formats=("vasp", "extxyz", "xyz", "cif"),
        ),
    )


def _serialize_cif(
    engine: str, atoms: Any, geometry: Mapping[str, Any]
) -> tuple[bytes, dict[str, Any], list[str]]:
    import numpy as np
    from pymatgen.core.structure import Structure
    from pymatgen.io.cif import CifWriter

    from chem_compute_core.project_cif_io import read_cif_structure

    labels = [f"ccsite{index}" for index in range(len(atoms))]
    structure = Structure(
        atoms.cell.array,
        atoms.get_chemical_symbols(),
        atoms.positions,
        coords_are_cartesian=True,
        to_unit_cell=False,
        labels=labels,
    )
    content = str(
        CifWriter(structure, symprec=None, significant_figures=12, refine_struct=False)
    ).encode()
    dto = read_cif_structure(engine, "candidate.cif", content)
    read_labels = dto["metadata"]["expanded_site_labels"]
    if len(read_labels) != len(labels) or set(read_labels) != set(labels):
        raise ScientificEditError("cif_candidate_site_mapping_not_unique")
    order = [read_labels.index(label) for label in labels]
    if order != list(range(len(labels))):
        for key in ("symbols", "positions", "site_ids"):
            dto[key] = [dto[key][index] for index in order]
    before_fractional = atoms.get_scaled_positions(wrap=False)
    after_fractional = np.asarray(dto["positions"]) @ np.linalg.inv(dto["cell"])
    delta = after_fractional - before_fractional
    if (
        dto["symbols"] != geometry["symbols"]
        or not np.allclose(
            np.asarray(dto["cell"]) @ np.asarray(dto["cell"]).T,
            atoms.cell.array @ atoms.cell.array.T,
            atol=1e-8,
            rtol=0,
        )
        or not np.allclose(delta - np.round(delta), 0, atol=1e-8, rtol=0)
    ):
        raise ScientificEditError("cif_candidate_geometry_round_trip_mismatch")
    losses = []
    if not np.allclose(dto["cell"], geometry["cell"], atol=1e-8, rtol=0):
        losses.append("cif_cartesian_frame_reexpressed_with_same_lattice_metric")
    if not np.allclose(delta, 0, atol=1e-8, rtol=0):
        losses.append("cif_periodic_images_wrapped_into_cell")
    return content, dto, losses


def _source_ids_for_comparison(dto: Mapping[str, Any], identifiers: list[str]) -> dict[str, Any]:
    if len(dto["site_ids"]) != len(identifiers):
        raise ScientificEditError("candidate_atom_count_round_trip_mismatch")
    return {
        **dto,
        "constraints": [
            {**item, "site_id": identifiers[dto["site_ids"].index(item["site_id"])]}
            for item in dto.get("constraints", [])
        ],
    }


def _array_representable(values: list[Any]) -> bool:
    import numpy as np

    try:
        array = np.asarray(values)
    except (TypeError, ValueError):
        return False
    return (
        array.dtype.kind in "biufUS"
        and array.ndim in {1, 2}
        and (array.dtype.kind not in "f" or bool(np.isfinite(array).all()))
    )
