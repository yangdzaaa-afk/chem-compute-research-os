"""RDKit molecular preparation worker, run with the configured chemistry Python.

These are initial molecular geometries, not quantum-chemical acceptance checks.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path
from typing import Any

# This worker runs as a subprocess under the chemistry Python, which need not
# have the project packages installed. Resolve them from this file's location
# (same layout in the source tree and in the portable install).
_ROOT = Path(__file__).resolve().parents[3]
for _src in sorted((_ROOT / "packages").glob("*/src")):
    if str(_src) not in sys.path:
        sys.path.append(str(_src))


class PreparationError(ValueError):
    pass


def boundary(payload: dict[str, Any], *, status: str = "ok") -> dict[str, Any]:
    return {
        "status": status,
        "warnings": [],
        "blockers": [],
        "input_refs": [],
        "output_refs": [],
        "side_effect_level": "P2_local_file_write" if status == "ok" else "P0_readonly",
        "publication_ready": False,
        "can_promote_to_success": False,
        "provenance": {"engine": "rdkit", "boundary": "initial molecular geometry only"},
        **payload,
    }


def load_molecule(args: dict[str, Any]) -> Any:
    from rdkit import Chem

    source = args.get("input_path")
    if not source:
        mol = Chem.MolFromSmiles(args.get("smiles") or "")
        if mol is None or not mol.GetNumAtoms():
            raise PreparationError("invalid_smiles")
        return Chem.AddHs(mol)
    path = Path(source)
    if path.suffix.lower() == ".xyz":
        if not args.get("smiles"):
            raise PreparationError("xyz_topology_required")
        mol = load_molecule({"smiles": args["smiles"]})
        xyz = Chem.MolFromXYZFile(str(path))
        if xyz is None:
            raise PreparationError("invalid_xyz")
        if [a.GetSymbol() for a in xyz.GetAtoms()] != [a.GetSymbol() for a in mol.GetAtoms()]:
            raise PreparationError("xyz_smiles_atom_sequence_mismatch")
        mol.AddConformer(xyz.GetConformer(), assignId=True)
        return mol
    if args.get("smiles"):
        raise PreparationError("ambiguous_input_and_smiles")
    if path.suffix.lower() == ".mol":
        mol = Chem.MolFromMolFile(str(path), removeHs=False)
    elif path.suffix.lower() == ".sdf":
        records = iter(Chem.SDMolSupplier(str(path), removeHs=False))
        mol = next(records, None)
        end = object()
        if next(records, end) is not end:
            raise PreparationError("single_molecule_input_required")
    else:
        raise PreparationError("unsupported_molecular_input_format")
    if mol is None or not mol.GetNumAtoms() or not mol.GetNumConformers():
        raise PreparationError("invalid_molecular_geometry")
    return Chem.AddHs(mol, addCoords=True)


def optimize_conformers(mol: Any, conf_ids: list[int]) -> tuple[str, list[dict[str, Any]]]:
    from rdkit.Chem import AllChem

    props = (
        AllChem.MMFFGetMoleculeProperties(mol) if AllChem.MMFFHasAllMoleculeParams(mol) else None
    )
    if props is not None:
        force_field = "MMFF94"
    elif AllChem.UFFHasAllMoleculeParams(mol):
        force_field = "UFF"
    else:
        raise PreparationError("force_field_parameters_unavailable")
    results = []
    for conf_id in conf_ids:
        row: dict[str, Any] = {"conformer_id": conf_id, "energy": None, "converged": False}
        try:
            ff = (
                AllChem.MMFFGetMoleculeForceField(mol, props, confId=conf_id)
                if force_field == "MMFF94"
                else AllChem.UFFGetMoleculeForceField(mol, confId=conf_id)
            )
            if ff is None:
                raise PreparationError("force_field_setup_failed")
            status = int(ff.Minimize(maxIts=500))
            energy = float(ff.CalcEnergy())
            row["optimization_code"] = status
            if not math.isfinite(energy):
                raise PreparationError("nonfinite_force_field_energy")
            row.update(energy=energy, converged=status == 0)
            if status != 0:
                row["error"] = "optimization_not_converged"
        except Exception as exc:
            row["error"] = f"{type(exc).__name__}: {exc}"
        results.append(row)
    return force_field, results


def prepare_molecule(action: str, args: dict[str, Any]) -> dict[str, Any]:
    from rdkit import Chem, rdBase
    from rdkit.Chem import AllChem

    output = Path(args["output_path"])
    if output.exists() or output.is_symlink():
        raise PreparationError("output_already_exists")
    fmt = str(args.get("output_format") or output.suffix.lstrip(".") or "xyz").lower()
    if fmt not in {"xyz", "mol", "sdf"}:
        raise PreparationError("unsupported_molecular_output_format")
    args = dict(args)
    if action == "from_pubchem":
        import pubchempy as pcp

        compounds = pcp.get_compounds(args["query"], "name", record_type="3d") or pcp.get_compounds(
            args["query"], "name"
        )
        if not compounds:
            raise PreparationError("pubchem_not_found")
        args["smiles"] = compounds[0].canonical_smiles
    embed = args.get("embed_3d", True)
    optimize = args.get("optimize", embed)
    if not embed and optimize:
        raise PreparationError("three_dimensional_embedding_required_for_optimization")
    mol = load_molecule(args)
    if args.get("input_path") and action == "mmff_optimize":
        if not mol.GetConformer().Is3D():
            raise PreparationError("three_dimensional_input_required")
        conf_ids = [mol.GetConformer().GetId()]
        geometry_source = "input_coordinates"
    elif embed:
        count = args.get("num_conformers", 1)
        if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 200:
            raise PreparationError("invalid_num_conformers")
        params = AllChem.ETKDGv3()
        conf_ids = list(AllChem.EmbedMultipleConfs(mol, numConfs=count, params=params))
        if not conf_ids:
            raise PreparationError("conformer_embedding_failed")
        geometry_source = "ETKDGv3"
    else:
        conf_ids = [AllChem.Compute2DCoords(mol)]
        geometry_source = "two_dimensional_layout"
    if not all(
        math.isfinite(value)
        for conf_id in conf_ids
        for point in mol.GetConformer(conf_id).GetPositions()
        for value in point
    ):
        raise PreparationError("nonfinite_coordinates")
    force_field = None
    energy = None
    results: list[dict[str, Any]] = []
    selected = conf_ids[0]
    if optimize:
        force_field, results = optimize_conformers(mol, conf_ids)
        converged = [row for row in results if row["converged"]]
        if not converged:
            return boundary(
                {
                    "blockers": ["no_converged_conformer"],
                    "conformers": results,
                    "force_field": force_field,
                },
                status="BLOCK",
            )
        best = min(converged, key=lambda row: row["energy"])
        energy, selected = best["energy"], best["conformer_id"]
    if not all(
        math.isfinite(v) for point in mol.GetConformer(selected).GetPositions() for v in point
    ):
        raise PreparationError("nonfinite_coordinates")
    text = (
        Chem.MolToXYZBlock(mol, confId=selected)
        if fmt == "xyz"
        else Chem.MolToMolBlock(mol, confId=selected)
    )
    if fmt == "sdf":
        text += "$$$$\n"
    # Serialize completely before attempting an exclusive creation.
    from chem_compute_core.file_output import write_new_text

    write_new_text(output, text)
    warnings = ["some_conformers_failed"] if any(not r["converged"] for r in results) else []
    components = len(Chem.GetMolFrags(mol))
    if components > 1:
        warnings.append("fragment_relative_placement_not_qualified")
    return boundary(
        {
            "output_path": str(output),
            "output_refs": [str(output)],
            "input_refs": [args["input_path"]] if args.get("input_path") else [],
            "atom_count": mol.GetNumAtoms(),
            "bond_count": mol.GetNumBonds(),
            "component_count": components,
            "formal_charge": Chem.GetFormalCharge(mol),
            "output_format": fmt,
            "coordinate_dimension": 3 if mol.GetConformer(selected).Is3D() else 2,
            "geometry_source": geometry_source,
            "conformer_count": len(conf_ids),
            "selected_conformer_id": selected,
            "conformers": results,
            "energy": energy,
            "energy_unit": "kcal/mol" if energy is not None else None,
            "force_field": force_field,
            "optimization_status": "converged" if optimize else "not_requested",
            "warnings": warnings,
            "method_profile": {
                "profile_id": "rdkit-initial-geometry.v1",
                "rdkit_version": rdBase.rdkitVersion,
                "embedding": geometry_source,
                "force_field": force_field,
                "max_iterations": 500 if optimize else None,
                "acceptance": "initial_geometry_only",
            },
        }
    )


def inspect_xyz(args: dict[str, Any]) -> dict[str, Any]:
    from rdkit import Chem

    path = Path(args["input_path"])
    if path.is_symlink() or not 0 < path.stat().st_size <= 2_000_000:
        raise PreparationError("molecular_geometry_missing_or_unsafe")
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    try:
        count = int(lines[0])
    except (ValueError, IndexError) as exc:
        raise PreparationError("invalid_xyz") from exc
    if len(lines) > 1 and any(
        key in lines[1].lower() for key in ("lattice=", "pbc=", "properties=")
    ):
        raise PreparationError("plain_nonperiodic_xyz_required")
    if count < 1 or len(lines) < count + 2 or any(line.strip() for line in lines[count + 2 :]):
        raise PreparationError("single_xyz_geometry_required")
    if any(len(line.split()) != 4 for line in lines[2 : count + 2]):
        raise PreparationError("explicit_cartesian_xyz_required")
    mol = Chem.MolFromXYZBlock(text)
    if mol is None or mol.GetNumAtoms() != count:
        raise PreparationError("invalid_xyz")
    coordinates = mol.GetConformer().GetPositions()
    if not all(math.isfinite(float(value)) for row in coordinates for value in row):
        raise PreparationError("nonfinite_coordinates")
    if any(atom.GetAtomicNum() < 1 for atom in mol.GetAtoms()):
        raise PreparationError("dummy_atoms_require_specialized_path")
    return boundary(
        {
            "atom_count": count,
            "nuclear_charge": sum(atom.GetAtomicNum() for atom in mol.GetAtoms()),
            "coordinates": "\n".join(
                f"{atom.GetSymbol()} " + " ".join(f"{float(value):.12f}" for value in row)
                for atom, row in zip(mol.GetAtoms(), coordinates, strict=True)
            ),
            "coordinate_unit": "angstrom",
            "side_effect_level": "P0_readonly",
        }
    )


def run_request(action: str, args: dict[str, Any]) -> dict[str, Any]:
    try:
        return inspect_xyz(args) if action == "inspect_xyz" else prepare_molecule(action, args)
    except Exception as exc:
        blocker = str(exc) if isinstance(exc, PreparationError) else "rdkit_bridge_exception"
        return boundary(
            {"blockers": [blocker], "error": f"{type(exc).__name__}: {exc}"}, status="BLOCK"
        )


if __name__ == "__main__":
    request = json.loads(sys.argv[1])
    print(json.dumps(run_request(request["action"], request["arguments"]), allow_nan=False))
