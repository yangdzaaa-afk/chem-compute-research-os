"""Slab and adsorption site construction using existing scientific policies."""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import JsonDict

from servers.structure_candidate_identity import (
    structure_builder_candidate_payload,
    structure_candidate_selection_policy,
)
from servers.structure_io import _ASE_EXCLUSIVE_WRITE, MAIN_PYTHON
from servers.structure_poscar import (
    add_cartesian_atom,
    clone_structure,
    normalize_structure_order,
    parse_poscar,
    write_poscar,
)
from servers.structure_source_artifacts import file_sha256_ref, stable_json_hash
from servers.structure_surface_identity import (
    adsorption_poscar_identity_map,
    infer_slab_layers,
    normalize_adsorption_freeze_policy,
    verify_adsorption_poscar_roundtrip,
)
from servers.structure_values import safe_name


def structure_build_slab(arguments: JsonDict, *, process_executor) -> JsonDict:
    input_path = Path(str(arguments["input_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    miller = [int(value) for value in arguments.get("miller_index") or [1, 1, 1]]
    layers = int(arguments.get("layers") or 3)
    vacuum = float(arguments.get("vacuum") or 15.0)
    code = (
        _ASE_EXCLUSIVE_WRITE
        + """
from ase.io import read
from ase.build import surface
import sys
inp, out, miller_text, layers_text, vacuum_text = sys.argv[1:6]
miller = tuple(int(part) for part in miller_text.split(","))
atoms = read(inp)
slab = surface(atoms, miller, int(layers_text), vacuum=float(vacuum_text))
write(out, slab, format="vasp", direct=True, sort=False)
print(f"slab atoms={len(slab)} miller={miller}")
"""
    )
    result = process_executor(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(input_path),
            str(output_path),
            ",".join(str(v) for v in miller),
            str(layers),
            str(vacuum),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(output_path)],
        workdir=str(output_path.parent),
        tool_id="ase-surface",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="slab candidate generation result only",
    )
    if result["status"] == "completed":
        result.update(
            {
                "output_path": str(output_path),
                "miller_index": miller,
                "layers": layers,
                "vacuum": vacuum,
            }
        )
        return result
    return {
        "status": "BLOCK",
        "output_path": str(output_path),
        "miller_index": miller,
        "layers": layers,
        "vacuum": vacuum,
        "blockers": ["slab_generation_failed", "fallback_slab_disabled"],
        "output_written": False,
        "failure_reason": result.get("stderr") or result.get("failure_class"),
        "next_actions": [
            "retry with a verified pymatgen SlabGenerator or ASE surface configuration",
            "review Miller index, termination, layer count, and input cell before engine handoff",
        ],
        "qualification_boundary": "slab construction failed closed; no fallback slab candidate was written",
        "can_promote_to_success": False,
    }


def structure_build_adsorption_sites(arguments: JsonDict) -> JsonDict:
    slab_path = Path(str(arguments["slab_path"])).resolve()
    adsorbate_path = Path(str(arguments["adsorbate_path"])).resolve()
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    slab = parse_poscar(slab_path)
    adsorbates = read_adsorbate_atoms(adsorbate_path)
    if not adsorbates:
        raise ValueError("adsorbate input must contain at least one atom")
    freeze_policy = normalize_adsorption_freeze_policy(arguments.get("freeze_policy"))
    slab_source_ref = file_sha256_ref(slab_path)
    adsorbate_source_ref = file_sha256_ref(adsorbate_path)
    site_types = [str(site) for site in arguments.get("site_types") or ["top", "bridge", "hollow"]]
    height = float(arguments.get("height") or 1.8)
    slab_source_indices = list(range(len(slab["atom_symbols"])))
    surface = None
    fixed_source_indices: set[int] = set()
    if freeze_policy["mode"] == "bottom_layers":
        surface = infer_slab_layers(
            slab,
            slab_source_indices,
            tolerance_angstrom=float(freeze_policy["layer_tolerance_angstrom"]),
        )
        layer_count = int(freeze_policy["layer_count"])
        if layer_count > len(surface["layers"]):
            raise ValueError(
                f"freeze_policy.layer_count={layer_count} exceeds detected slab layers "
                f"({len(surface['layers'])})"
            )
        fixed_source_indices = {
            atom_index
            for layer in surface["layers"][:layer_count]
            for atom_index in layer["source_atom_indices"]
        }
    candidates = []
    for index, site in enumerate(site_types):
        candidate = clone_structure(slab)
        candidate["atom_identity"] = [
            {
                "role": "substrate",
                "source_name": "slab",
                "source_sha256": slab_source_ref,
                "source_atom_index": source_index,
                "source_atom_count": len(slab_source_indices),
                "source_element": slab["atom_symbols"][source_index],
            }
            for source_index in slab_source_indices
        ]
        if surface is not None:
            for identity in candidate["atom_identity"]:
                source_index = int(identity["source_atom_index"])
                layer_id = surface["layer_by_source_index"][source_index]
                identity["layer_id"] = layer_id
                if source_index in fixed_source_indices:
                    identity["freeze_policy_layer"] = layer_id
        if surface is None:
            anchor = adsorption_site_anchor(candidate, site)
            z = max(coord[2] for coord in candidate["cartesian"]) + height
            shifted_adsorbates = [
                [anchor[0] + coord[0], anchor[1] + coord[1], z + coord[2]]
                for _symbol, coord in adsorbates
            ]
        else:
            top_indices = surface["layers"][-1]["source_atom_indices"]
            normal = surface["surface_normal"]
            anchor = adsorption_site_anchor(
                candidate,
                site,
                top_indices=top_indices,
                surface_normal=normal,
            )
            projection_origin = float(surface["slab_projection_origin_angstrom"])
            top_projection = projection_origin + max(surface["projection_by_source_index"].values())
            anchor_projection = projection_origin + sum(
                surface["projection_by_source_index"][atom_index] for atom_index in top_indices
            ) / len(top_indices)
            anchor_branch_shift = anchor_projection - sum(
                anchor[axis] * normal[axis] for axis in range(3)
            )
            unwrapped_anchor = [
                anchor[axis] + anchor_branch_shift * normal[axis] for axis in range(3)
            ]
            unshifted = [
                [unwrapped_anchor[axis] + coord[axis] for axis in range(3)]
                for _symbol, coord in adsorbates
            ]
            lowest_adsorbate_projection = min(
                sum(coord[axis] * normal[axis] for axis in range(3)) for coord in unshifted
            )
            normal_shift = top_projection + height - lowest_adsorbate_projection
            shifted_adsorbates = [
                [coord[axis] + normal_shift * normal[axis] for axis in range(3)]
                for coord in unshifted
            ]
        for adsorbate_index, ((symbol, _coord), shifted) in enumerate(
            zip(adsorbates, shifted_adsorbates, strict=True)
        ):
            add_cartesian_atom(candidate, symbol, shifted)
            candidate["atom_identity"].append(
                {
                    "role": "adsorbate",
                    "source_name": "adsorbate",
                    "source_sha256": adsorbate_source_ref,
                    "source_atom_index": adsorbate_index,
                    "source_atom_count": len(adsorbates),
                    "source_element": symbol,
                }
            )
        if surface is not None:
            candidate["selective_dynamics"] = True
            existing_flags = candidate.get("selective_flags") or []
            if existing_flags and len(existing_flags) != len(slab_source_indices) + len(adsorbates):
                raise ValueError(
                    "selective dynamics flags must match substrate and adsorbate atom count"
                )
            existing_flags = (
                [list(flags) for flags in existing_flags[: len(slab_source_indices)]]
                if existing_flags
                else [[True, True, True] for _ in slab_source_indices]
            )
            candidate["selective_flags"] = [list(flags) for flags in existing_flags]
            candidate["selective_flags"].extend([[True, True, True] for _ in adsorbates])
            for source_index in fixed_source_indices:
                candidate["selective_flags"][source_index] = [False, False, False]
        path = output_dir / f"POSCAR.ads_{index:02d}_{safe_name(site)}"
        path_preexisted = path.exists() or path.is_symlink()
        write_poscar(path, candidate, f"adsorption candidate {site}")
        normalized = normalize_structure_order(candidate)
        parsed_output = parse_poscar(path)
        identity_map, output_adsorbate_indices, output_fixed_indices = (
            adsorption_poscar_identity_map(normalized)
        )
        verification = verify_adsorption_poscar_roundtrip(
            normalized=normalized,
            parsed=parsed_output,
            poscar_path=path,
            identity_map=identity_map,
            freeze_policy=freeze_policy,
            fixed_source_indices=fixed_source_indices,
            layer_by_source_index=(surface["layer_by_source_index"] if surface else {}),
        )
        if verification["status"] != "verified":
            if not path_preexisted and not path.is_symlink():
                path.unlink(missing_ok=True)
            raise ValueError(
                "generated adsorption POSCAR failed identity/constraint verification: "
                + ", ".join(verification["blockers"])
            )
        identity_map_sha256 = stable_json_hash(
            {"poscar_sha256": file_sha256_ref(path), "atom_identity_map": identity_map}
        )
        surface_summary = (
            {
                key: value
                for key, value in surface.items()
                if key not in {"projection_by_source_index", "layer_by_source_index"}
            }
            if surface
            else None
        )
        selection_policy = structure_candidate_selection_policy(
            policy="enumerate_requested_adsorption_sites",
            candidate_rank=index,
            candidate_path=path,
        )
        candidates.append(
            structure_builder_candidate_payload(
                output_path=path,
                output_structure=candidate,
                operation="build_adsorption_candidate",
                parent_paths=[slab_path, adsorbate_path],
                parameters={
                    "site_type": site,
                    "height": height,
                    "freeze_policy": freeze_policy,
                },
                selection_policy=selection_policy,
                extra={
                    "site_type": site,
                    "path": str(path),
                    "adsorbate_indices": output_adsorbate_indices,
                    "adsorbate_indices_index_base": 0,
                    "substrate_indices": [
                        entry["poscar_index"]
                        for entry in identity_map
                        if entry["role"] == "substrate"
                    ],
                    "substrate_indices_index_base": 0,
                    "fixed_atom_indices": output_fixed_indices,
                    "fixed_atom_indices_index_base": 0,
                    "freeze_policy": freeze_policy,
                    "surface_layer_analysis": surface_summary,
                    "atom_identity_map": identity_map,
                    "atom_identity_map_sha256": identity_map_sha256,
                    "constraint_verification": {
                        **verification,
                        "poscar_sha256": file_sha256_ref(path),
                        "atom_identity_map_sha256": identity_map_sha256,
                    },
                },
            )
        )
    manifest = output_dir / "adsorption_candidates.json"
    write_new_text(
        manifest,
        json.dumps(
            {
                "selection_policy": {
                    "policy": "enumerate_requested_adsorption_sites",
                    "dedupe_policy": "content_hash_and_operation_parameters",
                },
                "identity_schema": "chem_compute.atom_identity_map.v1",
                "candidates": candidates,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "status": "ok",
        "slab_path": str(slab_path),
        "adsorbate_path": str(adsorbate_path),
        "output_dir": str(output_dir),
        "candidates": candidates,
        "manifest_path": str(manifest),
        "selection_policy": {
            "policy": "enumerate_requested_adsorption_sites",
            "dedupe_policy": "content_hash_and_operation_parameters",
            "candidate_count": len(candidates),
        },
        "identity_schema": "chem_compute.atom_identity_map.v1",
        "freeze_policy": freeze_policy,
        "evidence_ceiling": "developer_tool_structure_builder_candidate_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def read_adsorbate_atoms(path: Path) -> list[tuple[str, list[float]]]:
    if path.suffix.lower() == ".xyz":
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        atoms = []
        for line in lines[2:]:
            parts = line.split()
            if len(parts) >= 4:
                atoms.append((parts[0], [float(parts[1]), float(parts[2]), float(parts[3])]))
        if atoms:
            return atoms
    structure = parse_poscar(path)
    return list(zip(structure["atom_symbols"], structure["cartesian"], strict=True))


def adsorption_site_anchor(
    structure: JsonDict,
    site: str,
    *,
    top_indices: list[int] | None = None,
    surface_normal: list[float] | None = None,
) -> list[float]:
    cartesian = structure["cartesian"]
    site = site.lower()
    if not cartesian:
        return [0.0, 0.0, 0.0]
    if top_indices:
        normal = surface_normal or [0.0, 0.0, 1.0]
        top_atoms = sorted(
            (cartesian[index] for index in top_indices),
            key=lambda coord: sum(coord[axis] * normal[axis] for axis in range(3)),
            reverse=True,
        )
        if site == "top":
            return list(top_atoms[0])
        if site == "bridge" and len(top_atoms) >= 2:
            return [(top_atoms[0][axis] + top_atoms[1][axis]) / 2 for axis in range(3)]
        return [sum(coord[axis] for coord in top_atoms) / len(top_atoms) for axis in range(3)]
    top_atom = max(cartesian, key=lambda coord: coord[2])
    if site == "top":
        return [top_atom[0], top_atom[1], 0.0]
    if site == "bridge" and len(cartesian) >= 2:
        second = sorted(cartesian, key=lambda coord: coord[2], reverse=True)[1]
        return [(top_atom[0] + second[0]) / 2, (top_atom[1] + second[1]) / 2, 0.0]
    x_center = sum(coord[0] for coord in cartesian) / len(cartesian)
    y_center = sum(coord[1] for coord in cartesian) / len(cartesian)
    return [x_center, y_center, 0.0]
