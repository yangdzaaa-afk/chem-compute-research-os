"""A second VASP run cannot inherit completion from earlier output bytes."""

from hashlib import sha256

import pytest
from chem_compute_core.contracts import GateStatus
from chem_compute_vasp.analyze import analyze_vasp_parsed_result

from chem_compute_vasp import (
    VaspRealOutputDirectoryRequest,
    analyze_vasp_real_adsorption_outputs,
    parse_vasp_output_fixture_bundle,
    parse_vasp_real_output_directory,
)

from .test_output_fixture_parse import _request
from .test_real_adsorption_outputs import _analysis_request, _write_run

BLOCKER = "outcar_multiple_run_headers"
NEW_HEADER = "\n vasp.6.4.3 19Mar24 (build Mar 19 2024) complex\n"


def _package(tmp_path, source, suffix):
    if source == "fixture":
        request = _request()
        text = request.outcar_text + suffix
        artifact = request.outcar_artifact.model_copy(
            update={"sha256": sha256(text.encode()).hexdigest(), "byte_size": len(text.encode())}
        )
        return parse_vasp_output_fixture_bundle(
            request.model_copy(update={"outcar_text": text, "outcar_artifact": artifact})
        )
    directory = _write_run(tmp_path, "clean_slab", -10.0)
    outcar = directory / "OUTCAR"
    outcar.write_text(outcar.read_text() + suffix)
    return parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id="task.vasp.concatenated-output",
            run_label="clean_slab",
            output_directory=str(directory),
            expected_contcar_sha256=sha256((directory / "CONTCAR").read_bytes()).hexdigest(),
            expected_poscar_sha256=sha256((directory / "POSCAR").read_bytes()).hexdigest(),
            expected_atom_count=3,
            execution_evidence_ref="execution.concatenated-output",
        )
    )


@pytest.mark.parametrize("source", ["fixture", "real"])
@pytest.mark.parametrize(
    "suffix",
    [
        NEW_HEADER,
        NEW_HEADER + " Iteration 1( 1)\n",
        NEW_HEADER + " General timing and accounting informations for this job:\n",
    ],
    ids=["new-run-only", "new-run-unconverged", "new-run-footer-only"],
)
def test_concatenated_relaxation_cannot_inherit_old_completion(tmp_path, source, suffix):
    package = _package(tmp_path, source, suffix)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert BLOCKER in package.parser_quality_gate.blockers
    assert package.parser_receipt.status == package.parser_quality_gate.status
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


@pytest.mark.parametrize("source", ["fixture", "real"])
def test_single_run_with_version_mentioned_in_prose_remains_valid(tmp_path, source):
    package = _package(tmp_path, source, " Executable used: vasp.6.4.3\n")

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is True
    assert "run_header_count" not in package.parsed_result.data["outcar_summary"]


@pytest.mark.parametrize("source", ["fixture", "real"])
def test_concatenated_relaxation_cannot_qualify_adsorption(tmp_path, source):
    package = _package(tmp_path, source, NEW_HEADER)
    if source == "fixture":
        analysis = analyze_vasp_parsed_result(package.parsed_result)
        assert "ionic_convergence_not_proven" in analysis.gate_results[0].blockers
        return
    original = tmp_path / "original"
    original.mkdir()
    request = _analysis_request(original)
    assert (
        analyze_vasp_real_adsorption_outputs(request).qualification_gate.status == GateStatus.PASS
    )
    analysis = analyze_vasp_real_adsorption_outputs(
        request.model_copy(update={"clean_slab": package})
    )
    assert analysis.qualification_gate.status == GateStatus.BLOCKED
    assert f"clean_slab:{BLOCKER}" in analysis.qualification_gate.blockers
