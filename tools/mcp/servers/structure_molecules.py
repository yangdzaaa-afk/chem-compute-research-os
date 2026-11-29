"""Optional molecular tools and isolated RDKit bridge."""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import JsonDict

from servers.structure_io import MAIN_PYTHON
from servers.structure_surface_builders import (
    read_adsorbate_atoms,
    structure_build_adsorption_sites,
)
from servers.structure_values import read_xyz_frames, safe_name, structure_boundary, write_xyz_frame


def structure_from_smiles(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("from_smiles", arguments, process_executor=process_executor)


def structure_from_pubchem(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("from_pubchem", arguments, process_executor=process_executor)


def structure_conformer_search(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("conformer_search", arguments, process_executor=process_executor)


def structure_mmff_optimize(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("mmff_optimize", arguments, process_executor=process_executor)


def structure_check_bond_lengths(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("check_bond_lengths", arguments, process_executor=process_executor)


def structure_check_clashes(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("check_clashes", arguments, process_executor=process_executor)


def structure_check_connectivity(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("check_connectivity", arguments, process_executor=process_executor)


def structure_align_atom_order(arguments: JsonDict, *, process_executor) -> JsonDict:
    return run_rdkit_bridge("align_atom_order", arguments, process_executor=process_executor)


def structure_align_qst_endpoints(arguments: JsonDict, *, process_executor) -> JsonDict:
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for key, name, mapping_key in [
        ("reactant_path", "reactant.xyz", None),
        ("product_path", "product.xyz", "product_atom_mapping"),
        ("ts_guess_path", "ts_guess.xyz", "ts_guess_atom_mapping"),
    ]:
        if arguments.get(key):
            target = output_dir / name
            bridge_arguments = {
                "reference_path": arguments["reactant_path"],
                "target_path": arguments[key],
                "output_path": str(target),
            }
            if key == "reactant_path":
                bridge_arguments["atom_mapping"] = list(
                    range(len(read_xyz_frames(Path(arguments[key]))[0]))
                )
            elif mapping_key and arguments.get(mapping_key) is not None:
                bridge_arguments["atom_mapping"] = arguments[mapping_key]
            payload = run_rdkit_bridge(
                "align_atom_order", bridge_arguments, process_executor=process_executor
            )
            if key == "reactant_path":
                payload["mapping_basis"] = "same_reference_source_identity"
            outputs.append(payload)
    blockers = [item for item in outputs if item.get("status") == "BLOCK"]
    return structure_boundary(
        {"output_dir": str(output_dir), "outputs": outputs},
        status="BLOCK" if blockers else "ok",
        side_effect_level="P2_local_file_write",
    )


def structure_extract_scan_endpoint(arguments: JsonDict) -> JsonDict:
    trajectory = Path(str(arguments["trajectory_path"])).resolve()
    output = Path(str(arguments["output_path"])).absolute()
    frames = read_xyz_frames(trajectory)
    frame_index = int(arguments.get("frame_index") or -1)
    frame = frames[frame_index]
    write_xyz_frame(output, frame)
    return structure_boundary(
        {
            "trajectory_path": str(trajectory),
            "output_path": str(output),
            "frame_index": frame_index,
        },
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def structure_displace_along_imaginary_mode(arguments: JsonDict) -> JsonDict:
    structure_path = Path(str(arguments["structure_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    frames = read_xyz_frames(structure_path)
    atoms = frames[0]
    vectors = arguments.get("mode_vectors") or []
    amplitude = float(arguments.get("amplitude") or 0.1)
    if len(vectors) != len(atoms):
        return structure_boundary(
            {
                "blockers": ["mode_vector_count_mismatch"],
                "atom_count": len(atoms),
                "vector_count": len(vectors),
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    displaced = []
    for (symbol, coord), vector in zip(atoms, vectors, strict=True):
        displaced.append(
            (
                symbol,
                [
                    coord[0] + amplitude * float(vector[0]),
                    coord[1] + amplitude * float(vector[1]),
                    coord[2] + amplitude * float(vector[2]),
                ],
            )
        )
    write_xyz_frame(output_path, displaced)
    return structure_boundary(
        {"output_path": str(output_path), "atom_count": len(displaced)},
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def structure_build_reaction_complex(arguments: JsonDict) -> JsonDict:
    fragments = [Path(str(path)).resolve() for path in arguments.get("fragment_paths") or []]
    if len(fragments) < 2:
        return structure_boundary(
            {"blockers": ["at_least_two_fragments_required"]},
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    separation = float(arguments.get("separation") or 3.0)
    output_path = Path(str(arguments["output_path"])).absolute()
    combined = []
    offset = 0.0
    for fragment in fragments:
        atoms = read_xyz_frames(fragment)[0]
        for symbol, coord in atoms:
            combined.append((symbol, [coord[0] + offset, coord[1], coord[2]]))
        offset += separation
    write_xyz_frame(output_path, combined)
    return structure_boundary(
        {
            "output_path": str(output_path),
            "atom_count": len(combined),
            "fragment_count": len(fragments),
        },
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def structure_build_surface_adsorbate(arguments: JsonDict) -> JsonDict:
    slab_path = Path(str(arguments["slab_path"])).resolve()
    adsorbate_path = Path(str(arguments["adsorbate_path"])).resolve()
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if slab_path.suffix.lower() != ".xyz":
        return structure_build_adsorption_sites(arguments)

    slab_atoms = read_xyz_frames(slab_path)[0]
    adsorbate_atoms = read_adsorbate_atoms(adsorbate_path)
    site_types = [str(site) for site in arguments.get("site_types") or ["top"]]
    height = float(arguments.get("height") or 1.8)
    top_z = max((coord[2] for _symbol, coord in slab_atoms), default=0.0)
    anchors = {
        "top": slab_atoms[0][1] if slab_atoms else [0.0, 0.0, 0.0],
        "ontop": slab_atoms[0][1] if slab_atoms else [0.0, 0.0, 0.0],
        "bridge": [
            sum(coord[0] for _symbol, coord in slab_atoms[:2]) / max(1, min(2, len(slab_atoms))),
            sum(coord[1] for _symbol, coord in slab_atoms[:2]) / max(1, min(2, len(slab_atoms))),
            top_z,
        ],
        "hollow": [
            sum(coord[0] for _symbol, coord in slab_atoms[:3]) / max(1, min(3, len(slab_atoms))),
            sum(coord[1] for _symbol, coord in slab_atoms[:3]) / max(1, min(3, len(slab_atoms))),
            top_z,
        ],
    }
    candidates = []
    for index, site in enumerate(site_types):
        anchor = anchors.get(site.lower(), anchors["top"])
        combined = [(symbol, list(coord)) for symbol, coord in slab_atoms]
        for symbol, coord in adsorbate_atoms:
            combined.append(
                (symbol, [anchor[0] + coord[0], anchor[1] + coord[1], top_z + height + coord[2]])
            )
        path = output_dir / f"surface_adsorbate_{index:02d}_{safe_name(site)}.xyz"
        write_xyz_frame(path, combined)
        candidates.append(
            {
                "site_type": site,
                "path": str(path),
                "format": "xyz",
                "adsorbate_indices": list(range(len(slab_atoms), len(combined))),
            }
        )
    manifest = output_dir / "surface_adsorbate_candidates.json"
    write_new_text(manifest, json.dumps({"candidates": candidates}, indent=2), encoding="utf-8")
    return structure_boundary(
        {
            "slab_path": str(slab_path),
            "adsorbate_path": str(adsorbate_path),
            "output_dir": str(output_dir),
            "candidates": candidates,
            "manifest_path": str(manifest),
            "output_refs": [str(manifest), *[item["path"] for item in candidates]],
        },
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def run_rdkit_bridge(action: str, arguments: JsonDict, *, process_executor) -> JsonDict:
    payload = json.dumps({"action": action, "arguments": arguments}, ensure_ascii=False)
    code = r"""
import json
import math
import sys
from pathlib import Path

def boundary(payload, status="ok", side_effect_level="P2_local_file_write"):
    return {
        "status": status,
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "side_effect_level": side_effect_level,
        "publication_ready": False,
        "can_promote_to_success": False,
        "provenance": {"engine": "rdkit", "boundary": "structure helper result only"},
        **payload,
    }

def write_xyz(path, atoms):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [str(len(atoms)), "generated by Chem Compute RDKit bridge"]
    for symbol, coord in atoms:
        lines.append(f"{symbol} {coord[0]:.10f} {coord[1]:.10f} {coord[2]:.10f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

def read_xyz(path):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    count = int(lines[0].strip())
    atoms = []
    for line in lines[2:2 + count]:
        parts = line.split()
        atoms.append((parts[0], [float(parts[1]), float(parts[2]), float(parts[3])]))
    if len(atoms) != count:
        raise ValueError("xyz_atom_count_mismatch")
    return atoms, {"input_format": "xyz", "periodic": False, "lattice": None}

def read_poscar(path):
    lines = [line.strip() for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()]
    if len(lines) < 8:
        raise ValueError("poscar_too_short")
    scale = float(lines[1].split()[0])
    lattice = [[float(value) * scale for value in lines[index].split()[:3]] for index in range(2, 5)]
    symbols = lines[5].split()
    counts_line = lines[6].split()
    try:
        counts = [int(float(value)) for value in counts_line]
    except ValueError as exc:
        raise ValueError("poscar_symbol_count_line_invalid") from exc
    if len(symbols) != len(counts) or not symbols or sum(counts) < 1:
        raise ValueError("poscar_symbol_count_mismatch")
    cursor = 7
    if lines[cursor].lower().startswith("s"):
        cursor += 1
    coordinate_mode = lines[cursor].lower()
    cursor += 1
    atom_count = sum(counts)
    if len(lines) < cursor + atom_count:
        raise ValueError("poscar_coordinates_missing")
    fractional = []
    for index in range(atom_count):
        parts = lines[cursor + index].split()
        if len(parts) < 3:
            raise ValueError("poscar_coordinate_invalid")
        fractional.append([float(value) for value in parts[:3]])
    if coordinate_mode.startswith("d"):
        cartesian = [
            [
                frac[0] * lattice[0][axis]
                + frac[1] * lattice[1][axis]
                + frac[2] * lattice[2][axis]
                for axis in range(3)
            ]
            for frac in fractional
        ]
    elif coordinate_mode.startswith(("c", "k")):
        cartesian = [[value * scale for value in coord] for coord in fractional]
    else:
        raise ValueError("poscar_coordinate_mode_invalid")
    atom_symbols = [symbol for symbol, count in zip(symbols, counts) for _ in range(count)]
    return list(zip(atom_symbols, cartesian)), {
        "input_format": "poscar",
        "periodic": True,
        "lattice": lattice,
    }

def read_structure(path, input_format=None):
    requested = str(input_format or "").strip().lower()
    name = Path(path).name.lower()
    if requested and requested not in {"xyz", "poscar", "vasp", "contcar"}:
        raise ValueError(f"unsupported_structure_format:{requested}")
    if requested == "xyz":
        return read_xyz(path)
    if requested in {"poscar", "vasp", "contcar"} or (
        not requested and name in {"poscar", "contcar"}
    ):
        return read_poscar(path)
    return read_xyz(path)

request = json.loads(sys.argv[1])
action = request["action"]
args = request["arguments"]
try:
    from rdkit import Chem
    if action in {"check_bond_lengths", "check_clashes", "check_connectivity"}:
        atoms, structure_info = read_structure(
            args["structure_path"], args.get("input_format")
        )
        periodic_atoms = None
        if structure_info["periodic"]:
            from ase import Atoms as ASEAtoms

            periodic_atoms = ASEAtoms(
                symbols=[symbol for symbol, _coord in atoms],
                positions=[coord for _symbol, coord in atoms],
                cell=structure_info["lattice"],
                pbc=True,
            )
        distances = []
        for i, (_si, ci) in enumerate(atoms):
            for j, (_sj, cj) in enumerate(atoms):
                if j <= i:
                    continue
                d = (
                    float(periodic_atoms.get_distance(i, j, mic=True))
                    if periodic_atoms is not None
                    else math.dist(ci, cj)
                )
                distances.append((i, j, d))
        min_distance = min((d for _i, _j, d in distances), default=None)
        max_distance = max((d for _i, _j, d in distances), default=None)
        periodic_table = Chem.GetPeriodicTable()
        covalent_radii = []
        for symbol, _coord in atoms:
            atomic_number = periodic_table.GetAtomicNumber(symbol)
            if not atomic_number:
                raise ValueError(f"unknown_element:{symbol}")
            radius = float(periodic_table.GetRcovalent(atomic_number))
            covalent_radii.append(radius if radius > 0 else 0.8)
        bond_pairs = [
            (i, j, d)
            for i, j, d in distances
            if d <= covalent_radii[i] + covalent_radii[j] + 0.45
        ]
        adjacency = {index: set() for index in range(len(atoms))}
        for i, j, _d in bond_pairs:
            adjacency[i].add(j)
            adjacency[j].add(i)
        component_indices = []
        unseen = set(adjacency)
        while unseen:
            root = min(unseen)
            pending = [root]
            component = []
            unseen.remove(root)
            while pending:
                current = pending.pop()
                component.append(current)
                for neighbor in adjacency[current] & unseen:
                    unseen.remove(neighbor)
                    pending.append(neighbor)
            component_indices.append(sorted(component))
        component_indices.sort(key=lambda item: (item[0], len(item)))
        component_by_index = {
            source_index: component_id
            for component_id, indices in enumerate(component_indices)
            for source_index in indices
        }
        component_records = []
        for component_id, indices in enumerate(component_indices):
            element_counts = {}
            for source_index in indices:
                symbol = atoms[source_index][0]
                element_counts[symbol] = element_counts.get(symbol, 0) + 1
            component_records.append(
                {
                    "component_id": component_id,
                    "source_indices": indices,
                    "element_counts": dict(sorted(element_counts.items())),
                }
            )
        source_atom_mapping = [
            {
                "source_index": source_index,
                "element": symbol,
                "coordinates_angstrom": coord,
                "component_id": component_by_index[source_index],
            }
            for source_index, (symbol, coord) in enumerate(atoms)
        ]
        blockers = []
        warnings = []
        if structure_info["periodic"]:
            warnings.extend(
                [
                    "periodic_minimum_image_used",
                    "periodic_cell_slab_or_bulk_morphology_not_inferred",
                ]
            )
        if action == "check_clashes":
            threshold = float(args.get("min_distance") or 0.55)
            if min_distance is not None and min_distance < threshold:
                blockers.append("short_contact_clash")
        if action == "check_bond_lengths":
            low = float(args.get("min_bond_length") or 0.5)
            high = float(args.get("max_bond_length") or 2.5)
            if any(d < low or d > high for _i, _j, d in bond_pairs):
                blockers.append("bond_length_outlier")
        print(json.dumps(boundary({
            "structure_path": args["structure_path"],
            "input_format": structure_info["input_format"],
            "periodic": structure_info["periodic"],
            "input_refs": [args["structure_path"]],
            "atom_count": len(atoms),
            "pair_count": len(distances),
            "bond_count": len(bond_pairs),
            "min_distance": min_distance,
            "max_distance": max_distance,
            "component_count": len(component_indices),
            "identity_record": {
                "record_version": "chem.structure.connectivity_identity.v1",
                "scope": "all_input_atoms_distance_derived_connectivity_only",
                "structure_kind": (
                    "unclassified_periodic_cell"
                    if structure_info["periodic"]
                    else "finite_coordinate_structure"
                ),
                "chemical_identity_status": (
                    "not_assessed_for_periodic_cell"
                    if structure_info["periodic"]
                    else "connectivity_candidate_only"
                ),
                "source_atom_order": "input_record_order_zero_based",
                "source_atom_mapping": source_atom_mapping,
                "components": component_records,
                "adsorbate_scope": {
                    "status": "not_separated",
                    "reason": "this_tool_has_no_explicit_adsorbate_atom_map",
                },
                "candidate_bonds": [
                    {
                        "source_index_i": i,
                        "source_index_j": j,
                        "distance_angstrom": round(distance, 8),
                    }
                    for i, j, distance in bond_pairs
                ],
                "periodic_boundary": {
                    "periodic": structure_info["periodic"],
                    "minimum_image_applied": structure_info["periodic"],
                    "cell_angstrom": structure_info.get("lattice"),
                },
                "charge": {"value": None, "presence": "not_parsed_by_this_path"},
                "spin_multiplicity": {
                    "value": None,
                    "presence": "not_parsed_by_this_path",
                },
                "chemical_name": "not_assessed",
                "protonation_state": "not_assessed",
                "tautomer": "not_assessed",
                "confidence": {
                    "level": "low",
                    "basis": "element labels and distance-derived covalent-radius graph",
                },
                "human_review_required": True,
                "review_ceiling": "connectivity_candidate_only_manual_chemical_review_required",
            },
            "warnings": warnings,
            "blockers": blockers,
        }, status="ok" if not blockers else "REVIEW", side_effect_level="P0_readonly")))
        sys.exit(0)
    if action == "align_atom_order":
        reference, _reference_info = read_structure(
            args["reference_path"], args.get("input_format")
        )
        target, _target_info = read_structure(args["target_path"], args.get("input_format"))
        ref_symbols = [symbol for symbol, _coord in reference]
        if len(target) != len(reference):
            print(json.dumps(boundary({"blockers": ["atom_count_mismatch"]}, status="BLOCK", side_effect_level="P0_readonly")))
            sys.exit(0)
        explicit_mapping = args.get("atom_mapping")
        if explicit_mapping is None:
            target_indices_by_element = {}
            for source_index, (symbol, _coord) in enumerate(target):
                target_indices_by_element.setdefault(symbol, []).append(source_index)
            if any(len(indices) != 1 for indices in target_indices_by_element.values()):
                print(json.dumps(boundary({"blockers": ["same_element_mapping_ambiguous_requires_explicit_atom_mapping"], "mapping_status": "unresolved"}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            if set(ref_symbols) != set(target_indices_by_element):
                print(json.dumps(boundary({"blockers": ["element_sequence_mismatch"]}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            mapping = [target_indices_by_element[symbol][0] for symbol in ref_symbols]
            mapping_basis = "unique_element_labels"
        else:
            if (
                not isinstance(explicit_mapping, list)
                or len(explicit_mapping) != len(reference)
                or any(type(index) is not int for index in explicit_mapping)
                or sorted(explicit_mapping) != list(range(len(target)))
            ):
                print(json.dumps(boundary({"blockers": ["explicit_atom_mapping_invalid"]}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            mapping = explicit_mapping
            if any(
                target[target_index][0] != ref_symbols[reference_index]
                for reference_index, target_index in enumerate(mapping)
            ):
                print(json.dumps(boundary({"blockers": ["explicit_atom_mapping_element_mismatch"]}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            mapping_basis = "caller_supplied_zero_based_atom_mapping"
        aligned = [target[target_index] for target_index in mapping]
        write_xyz(args["output_path"], aligned)
        print(json.dumps(boundary({
            "output_path": args["output_path"],
            "atom_count": len(aligned),
            "output_refs": [args["output_path"]],
            "mapping_status": "mapped_for_ordering_only",
            "mapping_basis": mapping_basis,
            "atom_mapping": [
                {
                    "reference_index": reference_index,
                    "source_index": target_index,
                    "element": ref_symbols[reference_index],
                }
                for reference_index, target_index in enumerate(mapping)
            ],
            "identity_confidence": "low_requires_human_review",
            "review_ceiling": "atom_ordering_only_no_chemical_identity_claim",
        })))
        sys.exit(0)
    print(json.dumps(boundary({"blockers": ["unsupported_action"], "action": action}, status="BLOCK", side_effect_level="P0_readonly")))
except Exception as exc:
    print(json.dumps(boundary({"blockers": ["rdkit_bridge_exception"], "error": type(exc).__name__ + ": " + str(exc)}, status="BLOCK", side_effect_level="P0_readonly")))
"""
    molecular_actions = {
        "from_smiles",
        "from_pubchem",
        "conformer_search",
        "mmff_optimize",
        "inspect_xyz",
    }
    command = (
        [MAIN_PYTHON, str(Path(__file__).with_name("rdkit_molecules.py")), payload]
        if action in molecular_actions
        else [MAIN_PYTHON, "-c", code, payload]
    )
    result = process_executor(
        command=command,
        workdir=str(
            Path(
                str(
                    arguments.get("output_path")
                    or arguments.get("target_path")
                    or arguments.get("input_path")
                    or tempfile.gettempdir()
                )
            )
            .resolve()
            .parent
        ),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])] if arguments.get("output_path") else [],
        tool_id=f"rdkit-{action}",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="RDKit structure helper result only",
    )
    stdout = str(result.get("stdout") or "").strip()
    try:
        payload_out = json.loads(stdout.splitlines()[-1]) if stdout else {}
    except json.JSONDecodeError:
        payload_out = {
            "status": "BLOCK",
            "blockers": ["rdkit_bridge_invalid_json"],
            "stdout": stdout,
        }
    if result.get("status") != "completed" or not payload_out:
        payload_out = structure_boundary(
            {
                "blockers": ["rdkit_bridge_process_failed"],
                "failure_class": result.get("failure_class"),
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    payload_out["execution"] = result
    return payload_out
