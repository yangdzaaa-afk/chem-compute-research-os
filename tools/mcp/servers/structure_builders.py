"""Interface, defect and candidate structure generation."""

from __future__ import annotations

import json
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import JsonDict

from servers.structure_adsorption_checks import structure_adsorption_preflight
from servers.structure_candidate_identity import (
    structure_builder_candidate_payload,
    structure_candidate_selection_policy,
)
from servers.structure_geometry import slab_vacuum_thickness
from servers.structure_poscar import (
    add_cartesian_atom,
    clone_structure,
    frac_to_cart,
    parse_poscar,
    remove_atom,
    replace_atom,
    write_poscar,
)
from servers.structure_surface_builders import (
    structure_build_adsorption_sites,
    structure_build_slab,
)


def structure_build_interface(arguments: JsonDict) -> JsonDict:
    film = parse_poscar(Path(str(arguments["film_path"])).resolve())
    substrate = parse_poscar(Path(str(arguments["substrate_path"])).resolve())
    output_path = Path(str(arguments["output_path"])).absolute()
    gap = float(arguments.get("gap") or 2.5)
    interface = clone_structure(substrate)
    top_z = max(coord[2] for coord in interface["cartesian"])
    film_min_z = min(coord[2] for coord in film["cartesian"])
    for symbol, coord in zip(film["atom_symbols"], film["cartesian"], strict=True):
        shifted = [coord[0], coord[1], coord[2] - film_min_z + top_z + gap]
        add_cartesian_atom(interface, symbol, shifted)
    interface["lattice"][2][2] = max(
        interface["lattice"][2][2], max(coord[2] for coord in interface["cartesian"]) + gap
    )
    write_poscar(output_path, interface, "interface candidate")
    boundary = structure_builder_candidate_payload(
        output_path=output_path,
        output_structure=interface,
        operation="build_interface_candidate",
        parent_paths=[
            Path(str(arguments["film_path"])).resolve(),
            Path(str(arguments["substrate_path"])).resolve(),
        ],
        parameters={"gap": gap},
        selection_policy=structure_candidate_selection_policy(
            policy="single_interface_candidate_requires_review",
            candidate_rank=0,
            candidate_path=output_path,
        ),
    )
    return {
        "status": "ok",
        "output_path": str(output_path),
        "film_atoms": len(film["cartesian"]),
        "substrate_atoms": len(substrate["cartesian"]),
        "gap": gap,
        "symbols": interface["symbols"],
        **boundary,
    }


def structure_build_defect(arguments: JsonDict) -> JsonDict:
    structure = parse_poscar(Path(str(arguments["structure_path"])).resolve())
    output_path = Path(str(arguments["output_path"])).absolute()
    defect_type = str(arguments["defect_type"]).lower().replace("-", "_")
    if defect_type == "vacancy":
        site_index = int(arguments.get("site_index") or 0)
        remove_atom(structure, site_index)
    elif defect_type in {"dopant", "substitution", "substitutional"}:
        site_index = int(arguments.get("site_index") or 0)
        replace_atom(structure, site_index, str(arguments["dopant_symbol"]))
    elif defect_type == "interstitial":
        symbol = str(arguments.get("interstitial_symbol") or "H")
        frac = [float(value) for value in arguments.get("interstitial_frac") or [0.5, 0.5, 0.5]]
        add_cartesian_atom(structure, symbol, frac_to_cart(frac, structure["lattice"]))
    else:
        raise ValueError(f"unsupported defect_type: {defect_type}")
    write_poscar(output_path, structure, f"{defect_type} defect candidate")
    boundary = structure_builder_candidate_payload(
        output_path=output_path,
        output_structure=structure,
        operation="build_defect_candidate",
        parent_paths=[Path(str(arguments["structure_path"])).resolve()],
        parameters={
            "defect_type": defect_type,
            "site_index": arguments.get("site_index"),
            "dopant_symbol": arguments.get("dopant_symbol"),
            "interstitial_symbol": arguments.get("interstitial_symbol"),
            "interstitial_frac": arguments.get("interstitial_frac"),
        },
        selection_policy=structure_candidate_selection_policy(
            policy="single_defect_candidate_requires_review",
            candidate_rank=0,
            candidate_path=output_path,
        ),
    )
    return {
        "status": "ok",
        "output_path": str(output_path),
        "symbols": structure["symbols"],
        "counts": structure["counts"],
        "defect": {"type": defect_type, "site_index": arguments.get("site_index")},
        **boundary,
    }


def structure_build_dopant(arguments: JsonDict) -> JsonDict:
    return structure_build_defect(
        {
            "structure_path": arguments["structure_path"],
            "output_path": arguments["output_path"],
            "defect_type": "dopant",
            "site_index": arguments["site_index"],
            "dopant_symbol": arguments["dopant_symbol"],
        }
    )


def structure_build_vacancy_interstitial(arguments: JsonDict) -> JsonDict:
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    vacancy_indices = [int(index) for index in arguments.get("vacancy_indices") or [0]]
    vacancy_path = output_dir / "POSCAR.vacancy"
    interstitial_path = output_dir / "POSCAR.interstitial"
    vacancy = parse_poscar(Path(str(arguments["structure_path"])).resolve())
    for index in sorted(vacancy_indices, reverse=True):
        remove_atom(vacancy, index)
    write_poscar(vacancy_path, vacancy, "vacancy candidate")
    interstitial = parse_poscar(Path(str(arguments["structure_path"])).resolve())
    symbol = str(arguments.get("interstitial_symbol") or "H")
    frac = [float(value) for value in arguments.get("interstitial_frac") or [0.5, 0.5, 0.5]]
    add_cartesian_atom(interstitial, symbol, frac_to_cart(frac, interstitial["lattice"]))
    write_poscar(interstitial_path, interstitial, "interstitial candidate")
    return {
        "status": "ok",
        "output_dir": str(output_dir),
        "vacancy_path": str(vacancy_path),
        "interstitial_path": str(interstitial_path),
        "vacancy_indices": vacancy_indices,
        "interstitial_symbol": symbol,
    }


def structure_batch_generate_candidates(arguments: JsonDict, *, process_executor) -> JsonDict:
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    family = str(arguments["task_family"]).lower().replace("-", "_")
    candidates: list[JsonDict] = []
    if family == "adsorption":
        if not arguments.get("adsorbate_path"):
            raise ValueError("adsorbate_path is required for adsorption candidate generation")
        sites = structure_build_adsorption_sites(
            {
                "slab_path": arguments["structure_path"],
                "adsorbate_path": arguments["adsorbate_path"],
                "output_dir": str(output_dir),
                "site_types": ["top", "bridge", "hollow"],
                "height": 1.8,
            }
        )
        candidates.extend(sites["candidates"])
    elif family in {"defect", "vacancy"}:
        result = structure_build_defect(
            {
                "structure_path": arguments["structure_path"],
                "output_path": str(output_dir / "POSCAR.vacancy_0"),
                "defect_type": "vacancy",
                "site_index": 0,
            }
        )
        candidates.append({"path": result["output_path"], "candidate_type": "vacancy"})
    elif family == "slab":
        result = structure_build_slab(
            {
                "input_path": arguments["structure_path"],
                "output_path": str(output_dir / "POSCAR.slab"),
            },
            process_executor=process_executor,
        )
        candidates.append({"path": result["output_path"], "candidate_type": "slab"})
    else:
        source = Path(str(arguments["structure_path"])).resolve()
        target = output_dir / source.name
        write_new_text(
            target, source.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
        )
        candidates.append({"path": str(target), "candidate_type": family})
    manifest = output_dir / "structure_candidate_manifest.json"
    write_new_text(
        manifest,
        json.dumps({"task_family": family, "candidates": candidates}, indent=2),
        encoding="utf-8",
    )
    return {
        "status": "ok",
        "task_family": family,
        "output_dir": str(output_dir),
        "candidates": candidates,
        "manifest_path": str(manifest),
    }


def structure_scientific_preflight_by_task_family(arguments: JsonDict) -> JsonDict:
    family = str(arguments["task_family"]).lower().replace("-", "_")
    structure_path = Path(str(arguments["structure_path"])).resolve()
    if family == "adsorption":
        preflight_args = {
            "structure_path": str(structure_path),
            "potcar_path": arguments.get("potcar_path"),
            "adsorbate_indices": arguments.get("adsorbate_indices") or [],
            "slab_indices": arguments.get("slab_indices") or [],
            "fixed_layer_indices": arguments.get("fixed_layer_indices") or [],
            "selective_dynamics_policy": arguments.get("selective_dynamics_policy"),
            "require_selective_dynamics": arguments.get("require_selective_dynamics"),
            "adsorbate_bond_pairs": arguments.get("adsorbate_bond_pairs"),
            "min_adsorbate_height": arguments.get("min_adsorbate_height") or 0.8,
            "min_adsorbate_slab_distance": arguments.get("min_adsorbate_slab_distance") or 0.8,
            "min_lateral_image_distance": arguments.get("min_lateral_image_distance") or 6.0,
            "min_vacuum_thickness": arguments.get("min_vacuum_thickness") or 10.0,
        }
        preflight = structure_adsorption_preflight(preflight_args)
    else:
        structure = parse_poscar(structure_path)
        problems = []
        if sum(structure["counts"]) != len(structure["cartesian"]):
            problems.append("atom_count_mismatch")
        if slab_vacuum_thickness(structure) is not None and family in {"slab", "interface"}:
            pass
        preflight = {
            "status": "ok" if not problems else "invalid",
            "structure_path": str(structure_path),
            "atom_count": len(structure["cartesian"]),
            "symbols": structure["symbols"],
            "counts": structure["counts"],
            "vacuum_thickness": slab_vacuum_thickness(structure),
            "problems": problems,
        }
    return {"status": preflight["status"], "task_family": family, "preflight": preflight}
