from hashlib import sha256
from pathlib import Path

import pytest

from chem_compute_vasp import (
    VaspRealAdsorptionAnalysisRequest,
    VaspRealOutputDirectoryRequest,
    analyze_vasp_real_adsorption_outputs,
    parse_vasp_real_output_directory,
)

FIXTURE_DIRECTORY = Path(__file__).parent / "fixtures"


def _write_run(root: Path, label: str, energy: float, *, converged: bool = True) -> Path:
    run_dir = root / label
    run_dir.mkdir()
    outcar = (FIXTURE_DIRECTORY / "outcar_minimal_converged.txt").read_text(encoding="utf-8")
    vasprun = (FIXTURE_DIRECTORY / "vasprun_minimal_converged.xml").read_text(
        encoding="utf-8"
    )
    poscar = (FIXTURE_DIRECTORY / "contcar_minimal_converged.txt").read_bytes()
    contcar = (FIXTURE_DIRECTORY / "contcar_minimal_converged.txt").read_bytes()
    outcar = outcar.replace("-12.34560000", f"{energy:.8f}")
    vasprun = vasprun.replace("-12.34560000", f"{energy:.8f}")
    if not converged:
        outcar = outcar.replace(
            " reached required accuracy - stopping structural energy minimisation", ""
        )
    (run_dir / "OUTCAR").write_text(outcar, encoding="utf-8")
    (run_dir / "vasprun.xml").write_text(vasprun, encoding="utf-8")
    (run_dir / "POSCAR").write_bytes(poscar)
    (run_dir / "CONTCAR").write_bytes(contcar)
    return run_dir


def _parse_run(root: Path, label: str, energy: float, *, converged: bool = True):
    run_dir = _write_run(root, label, energy, converged=converged)
    contcar_hash = sha256((run_dir / "CONTCAR").read_bytes()).hexdigest()
    poscar_hash = sha256((run_dir / "POSCAR").read_bytes()).hexdigest()
    return parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id=f"task.vasp.real.{label}",
            run_label=label,
            output_directory=str(run_dir),
            expected_contcar_sha256=contcar_hash,
            expected_poscar_sha256=poscar_hash,
            expected_atom_count=3,
            execution_evidence_ref=f"execution.{label}",
        )
    )


def _analysis_request(root: Path):
    return VaspRealAdsorptionAnalysisRequest(
        task_id="task.vasp.adsorption.real",
        clean_slab=_parse_run(root, "clean_slab", -10.0),
        isolated_adsorbate=_parse_run(root, "isolated_adsorbate", -1.5),
        slab_adsorbate=_parse_run(root, "slab_adsorbate", -12.3456),
        reference_state_ref="reference.vasp.adsorbate",
        method_profile_ref="vasp.pbe-slab.v1",
        structure_package_ref="structure.package.slab-adsorption",
        vacuum_angstrom=15.0,
        vacuum_minimum_angstrom=12.0,
        coverage_known=True,
        kpoint_density_ok=True,
    )


def test_real_output_parser_and_adsorption_analysis_pass(tmp_path: Path) -> None:
    request = _analysis_request(tmp_path)

    for package in (request.clean_slab, request.isolated_adsorbate, request.slab_adsorbate):
        assert package.parser_quality_gate.status.value == "pass"
        assert package.parser_receipt is not None
        assert package.evidence_record is not None

    result = analyze_vasp_real_adsorption_outputs(request)

    assert result.qualification_gate.status.value == "pass"
    assert result.report["adsorption_energy_ev"] == pytest.approx(-0.8456)
    assert result.report["evidence_level"] == "remote_receipt"
    assert result.report["claim_eligibility_ceiling"] == "engineering_validation"
    assert result.publication_ready is False
    assert result.evidence_record is not None


def test_real_output_parser_blocks_missing_required_file(tmp_path: Path) -> None:
    package = _parse_run(tmp_path, "clean_slab", -10.0)
    (Path(package.output_directory) / "vasprun.xml").unlink()
    reparsed = parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id="task.vasp.real.missing",
            run_label="clean_slab",
            output_directory=package.output_directory,
            expected_contcar_sha256=package.parsed_result.data["structure_hashes"]["contcar_sha256"],
            expected_poscar_sha256=package.parsed_result.data["structure_hashes"]["poscar_sha256"],
            expected_atom_count=3,
            execution_evidence_ref="execution.missing",
        )
    )

    assert reparsed.parser_quality_gate.status.value == "blocked"
    assert "missing_vasprun_xml" in reparsed.parser_quality_gate.blockers


def test_real_output_parser_blocks_structure_hash_mismatch(tmp_path: Path) -> None:
    run_dir = _write_run(tmp_path, "clean_slab", -10.0)
    package = parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id="task.vasp.real.hash-mismatch",
            run_label="clean_slab",
            output_directory=str(run_dir),
            expected_contcar_sha256="0" * 64,
            expected_poscar_sha256=sha256((run_dir / "POSCAR").read_bytes()).hexdigest(),
            expected_atom_count=3,
            execution_evidence_ref="execution.hash-mismatch",
        )
    )

    assert package.parser_quality_gate.status.value == "blocked"
    assert "contcar_hash_mismatch" in package.parser_quality_gate.blockers


def test_real_output_analysis_blocks_unconverged_run(tmp_path: Path) -> None:
    request = _analysis_request(tmp_path)
    request = request.model_copy(
        update={
            "clean_slab": _parse_run(tmp_path, "clean_slab_unconverged", -10.0, converged=False),
        }
    )

    result = analyze_vasp_real_adsorption_outputs(request)

    assert result.qualification_gate.status.value == "blocked"
    assert "clean_slab:outcar_required_accuracy_missing" in result.qualification_gate.blockers
    assert "clean_slab:ionic_convergence_not_proven" in result.qualification_gate.blockers
