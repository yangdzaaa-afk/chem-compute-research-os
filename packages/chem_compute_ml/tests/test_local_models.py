from __future__ import annotations

import hashlib
import json
import subprocess

import pytest
from chem_compute_ml.local_catalog import read_catalog, select_local_model
from chem_compute_ml.local_runtime import local_inference


@pytest.fixture
def local_models(tmp_path, monkeypatch):
    weight = tmp_path / "weight"
    weight.write_bytes(b"local checkpoint")
    entries = []
    for name, family, subfamily in [
        ("aimnet2-0", "aimnet", "generic"),
        ("aimnet2-nse-0", "aimnet", "generic"),
        ("aimnet2-rxn-0", "aimnet", "generic"),
        ("aimnet2-pd-0", "aimnet", "generic"),
        ("orbmol-v2", "orb", "generic"),
        ("mace/mh-1", "mace", "mp"),
        ("mace/matpes-pbe", "mace", "mp"),
        ("mace/matpes-r2scan", "mace", "mp"),
        ("chgnet-0.3.0", "chgnet", "generic"),
        ("chgnet-r2scan", "chgnet", "generic"),
        ("pet-mad-m-v1.6.0", "upet", "generic"),
    ]:
        entries.append(
            {
                "id": name,
                "family": family,
                "subfamily": subfamily,
                "environment": "test",
                "weight_path": str(weight),
                "weight_sha256": hashlib.sha256(weight.read_bytes()).hexdigest(),
                "installation_receipt": "fixture",
                "model_heads": [["omat_pbe", "omol"]] if name == "mace/mh-1" else [],
                "artifact_metadata": {
                    "implemented_species": [1, 6, 7, 8, 46],
                    "supports_charged_systems": name != "aimnet2-rxn-0",
                },
            }
        )
    handoff = tmp_path / "handoff.json"
    handoff.write_text(
        json.dumps(
            {
                "environments": [{"id": "test", "python": "/fixture/python"}],
                "models": entries,
                "native_tools": [],
            }
        )
    )
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"handoff_path": str(handoff)}))
    monkeypatch.setenv("CHEM_LOCAL_MODELS_CONFIG", str(config))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    return tmp_path


@pytest.mark.parametrize(
    "arguments,symbols,pbc,expected",
    [
        ({"charge": 0, "multiplicity": 1}, ["H", "O", "H"], [False] * 3, "aimnet2-0"),
        ({"charge": 0, "multiplicity": 2}, ["O", "H"], [False] * 3, "aimnet2-nse-0"),
        (
            {"charge": 0, "multiplicity": 1, "purpose": "reaction"},
            ["C", "H"],
            [False] * 3,
            "aimnet2-rxn-0",
        ),
        ({"charge": 0, "multiplicity": 1}, ["Li", "H"], [False] * 3, "orbmol-v2"),
        ({"reference_level": "pbe"}, ["Si"], [True] * 3, "mace/matpes-pbe"),
        ({"reference_level": "r2scan"}, ["Si"], [True] * 3, "mace/matpes-r2scan"),
        ({"model": "chgnet", "reference_level": "pbe"}, ["Cu"], [True] * 3, "chgnet-0.3.0"),
        ({"model": "chgnet", "reference_level": "r2scan"}, ["Cu"], [True] * 3, "chgnet-r2scan"),
        ({"purpose": "surface"}, ["Pt"], [True] * 3, "pet-mad-m-v1.6.0"),
    ],
)
def test_route_uses_composition_state_and_reference(
    local_models, arguments, symbols, pbc, expected
):
    assert select_local_model(arguments, symbols=symbols, pbc=pbc)["weight_ref"] == expected


def test_specialized_routes_require_matching_state_and_actual_heads(local_models):
    with pytest.raises(ValueError, match="cpcm_thf"):
        select_local_model(
            {"charge": 0, "multiplicity": 1}, symbols=["Pd", "H", "H"], pbc=[False] * 3
        )
    with pytest.raises(ValueError, match="neutral"):
        select_local_model({"weight_ref": "aimnet2-rxn-0", "charge": 1, "multiplicity": 1})
    with pytest.raises(ValueError, match="not_in_local_checkpoint"):
        select_local_model({"weight_ref": "mace/mh-1", "head": "rgd1_b3lyp"})
    assert read_catalog()["models"]["mace/mh-1"]["head"] == "omat_pbe"


def test_explicit_chgnet_reference_never_falls_back_to_the_family_default(local_models):
    with pytest.raises(ValueError, match="reference_level_not_supported_by_selected_model"):
        select_local_model(
            {"model": "chgnet", "reference_level": "b97-3c"},
            symbols=["Cu"],
            pbc=[True] * 3,
        )


def test_local_relaxation_binds_geometry_state_and_protects_output(local_models, monkeypatch):
    import chem_compute_ml.local_runtime as runtime
    from ase import Atoms
    from ase.io import read, write

    source = local_models / "water.xyz"
    write(source, Atoms("OH2", positions=[[0, 0, 0], [0.8, 0, 0.6], [-0.8, 0, 0.6]]))
    output = local_models / "optimized.extxyz"
    calls = []

    def worker(command, **kwargs):
        payload = json.loads(kwargs["input_text"])
        calls.append(payload)
        row = {
            "candidate_id": "frame-0",
            "energy_ev": -5.0,
            "forces_ev_per_angstrom": [[0.01, 0.0, 0.0]] * 3,
            "geometry": {
                "species": ["O", "H", "H"],
                "positions_angstrom": [[0, 0, 0], [0.76, 0, 0.6], [-0.76, 0, 0.6]],
                "cell_angstrom": [[0, 0, 0]] * 3,
                "pbc": [False] * 3,
            },
            "optimizer_steps": 3,
            "optimizer_converged": False,
        }
        return subprocess.CompletedProcess(
            command,
            0,
            json.dumps({"status": "ok", "records": [row], "package_version": "fixture"}),
            "",
        )

    monkeypatch.setattr(runtime, "run_local_process", worker)
    request = {
        "structure": str(source),
        "project_root": str(local_models),
        "output": str(output),
        "charge": 0,
        "multiplicity": 1,
        "dry_run": False,
        "steps": 3,
    }
    result = local_inference(request, relax=True)
    assert result["status"] == "ok"
    assert result["records"][0]["optimizer_converged"] is False
    assert read(output).positions[1, 0] == pytest.approx(0.76)
    assert calls[0]["charge"] == 0 and calls[0]["multiplicity"] == 1
    assert local_inference(request, relax=True)["blockers"] == ["local_output_exists"]
    assert len(calls) == 1


def test_preview_checks_state_and_never_starts_worker(local_models, monkeypatch):
    import chem_compute_ml.local_runtime as runtime
    from ase import Atoms
    from ase.io import write

    source = local_models / "radical.xyz"
    write(source, Atoms("OH", positions=[[0, 0, 0], [1, 0, 0]]))
    monkeypatch.setattr(
        runtime, "run_local_process", lambda *a, **k: pytest.fail("preview loaded a model")
    )
    request = {"structure": str(source), "charge": 0, "multiplicity": 2}
    assert local_inference(request)["status"] == "preview"
    request["multiplicity"] = 1
    assert "parity" in local_inference(request)["blockers"][0]
