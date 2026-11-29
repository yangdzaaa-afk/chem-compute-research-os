from __future__ import annotations

import hashlib
import json
import subprocess

import pytest
from ase import Atoms
from ase.io import write

from chem_compute_gaussian import conformers


@pytest.fixture
def native_installation(tmp_path, monkeypatch):
    executable = tmp_path / "native"
    executable.write_bytes(b"fixture executable")
    handoff = tmp_path / "handoff.json"
    handoff.write_text(json.dumps({"native_tools": [
        {"name": name, "launcher": str(executable), "binary_path": str(executable),
         "binary_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(), "version": "fixture"}
        for name in ("xtb", "crest")
    ]}))
    config = tmp_path / "config.json"
    config.write_text(json.dumps({"handoff_path": str(handoff)}))
    monkeypatch.setenv("CHEM_LOCAL_MODELS_CONFIG", str(config))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path))
    source = tmp_path / "input.xyz"
    atoms = Atoms("OH2", positions=[[0, 0, 0], [0.8, 0, 0.6], [-0.8, 0, 0.6]])
    write(source, atoms)
    return {"structure": str(source), "project_root": str(tmp_path),
            "workdir": str(tmp_path / "prepared"), "charge": 0, "multiplicity": 1}, atoms


def test_native_search_deduplicates_rotations_and_preserves_gaussian_state(native_installation, monkeypatch):
    request, atoms = native_installation
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        directory = kwargs["cwd"]
        if "--opt" in command:
            write(directory / "xtbopt.xyz", atoms)
            stdout = "GEOMETRY OPTIMIZATION CONVERGED"
        else:
            translated = atoms.copy()
            translated.translate([1.2, 0.1, 0.8])
            write(directory / "crest_conformers.xyz", [atoms, translated])
            stdout = "CREST terminated normally."
        return subprocess.CompletedProcess(command, 0, stdout, "")

    monkeypatch.setattr(conformers, "run_local_process", run)
    result = conformers.prepare_conformers({**request, "dry_run": False, "gaussian_route": "#p HF/3-21G Opt"})
    assert result["status"] == "ok"
    assert result["generated_count"] == 2 and result["retained_count"] == 1
    assert len(result["stages"]) == 2
    from pathlib import Path

    assert "\n0 1\n" in Path(result["gaussian_inputs"][0]["path"]).read_text()
    assert "--uhf" in calls[0] and calls[0][calls[0].index("--uhf") + 1] == "0"
    assert conformers.prepare_conformers(request)["status"] == "failed"
    assert len(calls) == 2


def test_native_zero_exit_without_convergence_is_failed(native_installation, monkeypatch):
    request, atoms = native_installation

    def run(command, **kwargs):
        write(kwargs["cwd"] / "xtbopt.xyz", atoms)
        return subprocess.CompletedProcess(command, 0, "optimization reached step limit", "")

    monkeypatch.setattr(conformers, "run_local_process", run)
    result = conformers.prepare_conformers({**request, "dry_run": False})
    assert result["status"] == "failed"
    assert result["blockers"] == ["xtb_optimization_not_converged"]
