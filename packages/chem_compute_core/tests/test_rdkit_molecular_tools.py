from __future__ import annotations

import importlib
import json
from pathlib import Path

import pytest
from _mcp_test_helpers import import_structure_server


def worker():
    import_structure_server()
    return importlib.import_module("servers.rdkit_molecules")


def ethanol():
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = Chem.AddHs(Chem.MolFromSmiles("CCO"))
    params = AllChem.ETKDGv3()
    params.randomSeed = 20261027
    assert AllChem.EmbedMolecule(mol, params) == 0
    return mol


@pytest.mark.parametrize("fmt", ["mol", "sdf"])
def test_smiles_honors_format_and_disabled_optimization(tmp_path: Path, fmt: str) -> None:
    from rdkit import Chem

    output = tmp_path / f"ethanol.{fmt}"
    result = import_structure_server().structure_from_smiles(
        {"smiles": "CCO", "output_path": str(output), "output_format": fmt, "optimize": False}
    )
    assert result["status"] == "ok", result
    mol = Chem.MolFromMolFile(str(output), removeHs=False)
    assert mol is not None
    assert mol.GetNumBonds() == 8
    assert result["energy"] is None
    assert result["optimization_status"] == "not_requested"


def test_xyz_optimization_requires_topology(tmp_path: Path) -> None:
    source = tmp_path / "water.xyz"
    source.write_text("3\nwater\nO 0 0 0\nH .96 0 0\nH -.24 .93 0\n")
    output = tmp_path / "optimized.xyz"
    result = import_structure_server().structure_mmff_optimize(
        {"input_path": str(source), "output_path": str(output)}
    )
    assert result["status"] == "BLOCK", result
    assert "xyz_topology_required" in result["blockers"]
    assert not output.exists()


def test_bridge_process_failure_is_explicit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    server = import_structure_server()
    monkeypatch.setattr(importlib.import_module("servers.structure_molecules"), "MAIN_PYTHON", str(tmp_path / "missing-python"))
    result = server.structure_from_smiles({"smiles": "O", "output_path": str(tmp_path / "w.xyz")})
    assert result["status"] == "BLOCK", json.dumps(result)
    assert result["execution"]["failure_class"] == "launch_error"


def test_two_dimensional_layout_is_explicit(tmp_path: Path) -> None:
    from rdkit import Chem

    output = tmp_path / "layout.sdf"
    result = worker().run_request(
        "from_smiles", {"smiles": "CCO", "output_path": str(output), "embed_3d": False}
    )
    assert result["status"] == "ok", result
    assert result["coordinate_dimension"] == 2
    assert result["optimization_status"] == "not_requested"
    assert not Chem.MolFromMolFile(str(output)).GetConformer().Is3D()


@pytest.mark.parametrize("suffix", ["mol", "sdf", "xyz"])
def test_optimize_preserves_input_geometry_and_topology(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, suffix: str
) -> None:
    from rdkit import Chem
    from rdkit.Chem import AllChem

    mol = ethanol()
    # A large translation exposes accidental re-embedding around the origin.
    conf = mol.GetConformer()
    for i, point in enumerate(conf.GetPositions()):
        conf.SetAtomPosition(
            i, tuple(float(x) + shift for x, shift in zip(point, (20, 30, 40), strict=True))
        )
    source = tmp_path / f"input.{suffix}"
    text = Chem.MolToXYZBlock(mol) if suffix == "xyz" else Chem.MolToMolBlock(mol)
    source.write_text(text + ("$$$$\n" if suffix == "sdf" else ""))
    args = {"input_path": str(source), "output_path": str(tmp_path / "out.sdf")}
    if suffix == "xyz":
        args["smiles"] = "CCO"
    module = worker()
    oracle = module.load_molecule(args)
    assert AllChem.MMFFOptimizeMolecule(oracle, maxIters=500) == 0
    oracle_energy = AllChem.MMFFGetMoleculeForceField(
        oracle, AllChem.MMFFGetMoleculeProperties(oracle)
    ).CalcEnergy()

    def unexpected_embedding(*a, **kw):
        raise AssertionError("input optimization must not embed")

    monkeypatch.setattr(AllChem, "EmbedMultipleConfs", unexpected_embedding)
    result = module.run_request("mmff_optimize", args)
    assert result["status"] == "ok", result
    actual = Chem.MolFromMolFile(args["output_path"], removeHs=False)
    assert Chem.MolToSmiles(actual) == Chem.MolToSmiles(oracle)
    assert actual.GetConformer().GetPositions() == pytest.approx(
        oracle.GetConformer().GetPositions(), abs=6e-5
    )
    assert result["energy"] == pytest.approx(oracle_energy, abs=1e-7)
    assert result["geometry_source"] == "input_coordinates"
    assert source.read_text() == text + ("$$$$\n" if suffix == "sdf" else "")


@pytest.mark.parametrize("failure", ["exception", "unconverged", "nan"])
def test_failed_optimization_never_fabricates_success_or_zero(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, failure: str
) -> None:
    from rdkit.Chem import AllChem

    class ForceField:
        def Minimize(self, **kw):
            if failure == "exception":
                raise RuntimeError("force field failed")
            return 1 if failure == "unconverged" else 0

        def CalcEnergy(self):
            return float("nan") if failure == "nan" else -12.0

    monkeypatch.setattr(AllChem, "MMFFGetMoleculeForceField", lambda *a, **kw: ForceField())
    output = tmp_path / "result.xyz"
    result = worker().run_request("from_smiles", {"smiles": "CCO", "output_path": str(output)})
    assert result["status"] == "BLOCK", result
    assert result["blockers"] == ["no_converged_conformer"]
    assert not result["conformers"][0]["converged"]
    assert (
        result["conformers"][0]["energy"] is None
        if failure != "unconverged"
        else result["conformers"][0]["energy"] == -12
    )
    assert not output.exists()
    json.dumps(result, allow_nan=False)


def test_only_converged_comparable_conformers_are_ranked(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from rdkit.Chem import AllChem

    class ForceField:
        def __init__(self, index):
            self.index = index

        def Minimize(self, **kw):
            return [1, 0, 0][self.index]

        def CalcEnergy(self):
            return [-100, 4, 2][self.index]

    monkeypatch.setattr(
        AllChem, "MMFFGetMoleculeForceField", lambda *a, **kw: ForceField(kw["confId"])
    )
    output = tmp_path / "best.mol"
    result = worker().run_request(
        "conformer_search", {"smiles": "CCCC", "output_path": str(output), "num_conformers": 3}
    )
    assert result["status"] == "ok", result
    assert result["selected_conformer_id"] == 2
    assert result["energy"] == 2
    assert result["force_field"] == "MMFF94"
    assert result["energy_unit"] == "kcal/mol"
    assert result["warnings"] == ["some_conformers_failed"]


def test_uff_fallback_and_missing_parameters(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from rdkit.Chem import AllChem

    monkeypatch.setattr(AllChem, "MMFFHasAllMoleculeParams", lambda m: False)
    output = tmp_path / "uff.mol"
    result = worker().run_request("from_smiles", {"smiles": "CCO", "output_path": str(output)})
    assert result["status"] == "ok", result
    assert result["force_field"] == "UFF"
    monkeypatch.setattr(AllChem, "UFFHasAllMoleculeParams", lambda m: False)
    output = tmp_path / "unsupported.xyz"
    result = worker().run_request("from_smiles", {"smiles": "CCO", "output_path": str(output)})
    assert result["blockers"] == ["force_field_parameters_unavailable"]
    assert not output.exists()


@pytest.mark.parametrize(
    "args, blocker",
    [
        ({"smiles": "??"}, "invalid_smiles"),
        ({"smiles": ""}, "invalid_smiles"),
        ({"smiles": "O", "output_format": "pdb"}, "unsupported_molecular_output_format"),
        (
            {"smiles": "O", "embed_3d": False, "optimize": True},
            "three_dimensional_embedding_required_for_optimization",
        ),
        ({"smiles": "O", "num_conformers": 0}, "invalid_num_conformers"),
    ],
)
def test_invalid_requests_write_nothing(tmp_path: Path, args: dict, blocker: str) -> None:
    output = tmp_path / "no.xyz"
    result = worker().run_request("from_smiles", {**args, "output_path": str(output)})
    assert result["blockers"] == [blocker]
    assert not output.exists()


def test_existing_output_and_symlink_are_preserved(tmp_path: Path) -> None:
    server = import_structure_server()
    original = tmp_path / "original.xyz"
    original.write_text("original")
    link = tmp_path / "link.xyz"
    link.symlink_to(original)
    for output in (original, link):
        result = server.structure_from_smiles({"smiles": "O", "output_path": str(output)})
        assert result["status"] == "BLOCK", result
        assert result["blockers"] == ["output_already_exists"]
    assert original.read_text() == "original"


def test_xyz_mapping_and_multiple_sdf_molecules_block(tmp_path: Path) -> None:
    from rdkit import Chem

    source = tmp_path / "mismatch.xyz"
    source.write_text("3\nwater\nO 0 0 0\nH .96 0 0\nH -.24 .93 0\n")
    output = tmp_path / "bad.xyz"
    result = worker().run_request(
        "mmff_optimize", {"smiles": "CCO", "input_path": str(source), "output_path": str(output)}
    )
    assert result["blockers"] == ["xyz_smiles_atom_sequence_mismatch"]
    source = tmp_path / "multiple.sdf"
    source.write_text((Chem.MolToMolBlock(ethanol()) + "$$$$\n") * 2)
    result = worker().run_request(
        "mmff_optimize", {"input_path": str(source), "output_path": str(output)}
    )
    assert result["blockers"] == ["single_molecule_input_required"]
    assert not output.exists()


def test_source_mcp_formats_conformers_and_optimization(tmp_path: Path) -> None:
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
    from rdkit import Chem

    process = start_mcp_server(
        "structure", env_overrides={"CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path)}
    )
    try:
        initialize_mcp(process)
        first = tmp_path / "initial.mol"
        args = {"smiles": "CCO", "output_path": str(first), "optimize": False}
        initial = call_mcp_tool(process, "structure_from_smiles", args, 1)
        assert initial["status"] == "ok", initial
        assert initial["energy"] is None
        optimized = call_mcp_tool(
            process,
            "structure_mmff_optimize",
            {"input_path": str(first), "output_path": str(tmp_path / "optimized.sdf")},
            2,
        )
        assert optimized["status"] == "ok", optimized
        assert optimized["geometry_source"] == "input_coordinates"
        best = call_mcp_tool(
            process,
            "structure_conformer_search",
            {"smiles": "CCCC", "output_path": str(tmp_path / "best.xyz"), "num_conformers": 4},
            3,
        )
        assert best["status"] == "ok", best
        assert best["conformer_count"] == 4
        assert Chem.MolFromMolFile(str(first), removeHs=False).GetNumBonds() == 8
        repeated = call_mcp_tool(process, "structure_from_smiles", args, 4)
        assert repeated["status"] == "BLOCK"
        assert repeated["blockers"] == ["local_output_exists"]
    finally:
        process.kill()
        process.wait(timeout=10)
