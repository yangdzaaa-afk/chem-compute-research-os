from __future__ import annotations

import ast
import json
import subprocess
import sys

from chem_compute_vasp.monitor_convergence import (
    _read_convergence,
    assess_monitor_convergence,
    remote_convergence_program,
)

POSCAR = """H2 fixed-atom fixture
1.0
10 0 0
0 10 0
0 0 10
H
2
Selective dynamics
Cartesian
0 0 0 F F F
0 0 1 T T T
"""
OUTCAR = """Iteration 1( 1)
aborting loop because EDIFF is reached
POSITION                                       TOTAL-FORCE (eV/Angst)
--------------------------------------------------------------
0 0 0 3 0 0
0 0 1 0.01 0 0
--------------------------------------------------------------
reached required accuracy - stopping structural energy minimisation
General timing and accounting informations for this job:
"""


def write_run(tmp_path):
    (tmp_path / "INCAR").write_text("EDIFF=1e-5\nEDIFFG=-0.03\nIBRION=2\nNSW=100\nISIF=2\n")
    (tmp_path / "POSCAR").write_text(POSCAR)
    (tmp_path / "CONTCAR").write_text(POSCAR)
    (tmp_path / "OUTCAR").write_text(OUTCAR)


def test_remote_stdlib_scanner_reuses_active_force_and_electronic_parsers(tmp_path):
    write_run(tmp_path)
    execution = subprocess.run(
        [sys.executable, "-S", "-c", remote_convergence_program(), str(tmp_path)],
        check=True, capture_output=True, text=True, timeout=30,
    )
    evidence = json.loads(execution.stdout)
    result = assess_monitor_convergence(evidence)
    assert result["status"] == "converged"
    assert result["active_max_force_ev_per_ang"] == 0.01
    assert evidence["forces"]["max_force_ev_per_ang"] == 3
    assert len(evidence["outcar_sha256"]) == 64
    assert len(execution.stdout) < 4096
    assert {p.name for p in tmp_path.iterdir()} == {"INCAR", "POSCAR", "CONTCAR", "OUTCAR"}


def test_remote_scanner_supports_cluster_python36_syntax_and_stdlib(tmp_path):
    write_run(tmp_path)
    program = remote_convergence_program()
    tree = ast.parse(program, feature_version=(3, 6))
    assert not any(isinstance(node, (ast.AnnAssign, ast.arg)) and getattr(node, "annotation", None)
                   for node in ast.walk(tree))
    assert "from __future__ import annotations" not in program
    # Model the older runtime APIs as well as its grammar. The real cluster
    # readback validates the same program with its actual Python 3.6 interpreter.
    legacy_runtime = """
import builtins, math
original_zip, original_hypot = builtins.zip, math.hypot
def legacy_zip(*values):
    return original_zip(*values)
def legacy_hypot(x, y):
    return original_hypot(x, y)
builtins.zip, math.hypot = legacy_zip, legacy_hypot
"""
    execution = subprocess.run(
        [sys.executable, "-S", "-c", legacy_runtime + program, str(tmp_path)],
        check=True, capture_output=True, text=True, timeout=30,
    )
    evidence = json.loads(execution.stdout)
    assert assess_monitor_convergence(evidence)["status"] == "converged"
    assert evidence["forces"]["active_max_force_ev_per_ang"] == 0.01
    assert evidence["forces"]["max_force_ev_per_ang"] == 3


def test_prior_unconverged_cycle_and_final_force_failure_are_not_convergence(tmp_path):
    write_run(tmp_path)
    (tmp_path / "OUTCAR").write_text("Iteration 1( 1)\nIteration 2( 1)\n" + OUTCAR.replace("Iteration 1( 1)\n", ""))
    evidence = _read_convergence(str(tmp_path), [])
    assert assess_monitor_convergence(evidence)["status"] == "not_converged"
    (tmp_path / "OUTCAR").write_text(OUTCAR.replace("0.01", "0.05"))
    evidence = _read_convergence(str(tmp_path), [])
    assert "active_force_not_converged" in assess_monitor_convergence(evidence)["blockers"]


def test_frozen_atom_drift_or_identity_failure_blocks_convergence(tmp_path):
    write_run(tmp_path)
    evidence = _read_convergence(str(tmp_path), [])
    result = assess_monitor_convergence(evidence, require_identity=True, identity={"status": "criterion_violated"})
    assert "scientific_identity_not_confirmed" in result["blockers"]
    (tmp_path / "CONTCAR").write_text(POSCAR.replace("0 0 0 F", "0.1 0 0 F"))
    evidence = _read_convergence(str(tmp_path), [])
    assert "frozen_parent_coordinates_changed" in assess_monitor_convergence(evidence)["blockers"]


def test_ordinary_progress_skips_scan_and_missing_python_evidence_is_unknown(tmp_path):
    write_run(tmp_path)
    (tmp_path / "OUTCAR").write_text("Iteration 1( 2)\nDAV: 2\n")
    evidence = _read_convergence(str(tmp_path), [])
    assert evidence["status"] == "not_ready"
    assert "outcar_sha256" not in evidence
    assert assess_monitor_convergence(evidence)["status"] == "unknown"


def test_neb_and_md_need_their_own_qualification(tmp_path):
    write_run(tmp_path)
    (tmp_path / "INCAR").write_text("EDIFF=1e-5\nIBRION=0\nNSW=100\n")
    result = assess_monitor_convergence(_read_convergence(str(tmp_path), []))
    assert result["status"] == "unknown"
    assert "task_family_requires_separate_qualification" in result["blockers"]
