"""A damaged final force table cannot inherit a usable earlier ionic step."""

from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import GateStatus

from chem_compute_vasp import (
    VaspRealOutputDirectoryRequest,
    analyze_vasp_real_adsorption_outputs,
    parse_vasp_output_fixture_bundle,
    parse_vasp_real_output_directory,
)

from .test_output_fixture_parse import _request
from .test_real_adsorption_outputs import _analysis_request, _write_run

_BLOCKER = "outcar_latest_force_block_incomplete"
_HEADER = "\n NIONS = 2\n TOTAL-FORCE (eV/Angst)\n ----------------\n"
_FIRST_ROW = " 0 0 0 0.01 0 0\n"
_SEPARATOR = " ----------------\n"


def _last_force_block(outcar: str, fault: str | None = None) -> str:
    if fault == "truncated_eof":
        return outcar + _HEADER + _FIRST_ROW
    second = {
        None: " 1 1 1 0 0.02 0\n",
        "malformed": " 1 1 1 invalid 0 0\n",
        "nonfinite": " 1 1 1 NaN 0 0\n",
    }[fault]
    block = _HEADER + _FIRST_ROW + second + _SEPARATOR
    # Keep the final energy and normal completion after the damaged table.
    return outcar.replace(" free  energy", block + " free  energy", 1)


def _package(tmp_path: Path, source: str, fault: str | None = None):
    if source == "fixture":
        request = _request()
        return parse_vasp_output_fixture_bundle(
            request.model_copy(
                update={"outcar_text": _last_force_block(request.outcar_text, fault)}
            )
        )
    directory = _write_run(tmp_path, "clean_slab", -10.0)
    outcar = directory / "OUTCAR"
    outcar.write_text(_last_force_block(outcar.read_text(), fault))
    return parse_vasp_real_output_directory(
        VaspRealOutputDirectoryRequest(
            task_id="task.vasp.final-force",
            run_label="clean_slab",
            output_directory=str(directory),
            expected_contcar_sha256=sha256((directory / "CONTCAR").read_bytes()).hexdigest(),
            expected_poscar_sha256=sha256((directory / "POSCAR").read_bytes()).hexdigest(),
            expected_atom_count=3,
            execution_evidence_ref="execution.final-force",
        )
    )


@pytest.mark.parametrize("source", ["fixture", "real"])
@pytest.mark.parametrize("fault", ["truncated_eof", "malformed", "nonfinite"])
def test_latest_damaged_force_block_blocks_quality_but_preserves_history(tmp_path, source, fault):
    package = _package(tmp_path, source, fault)
    outcar = package.parsed_result.data["outcar_summary"]

    assert outcar["latest_force_block_complete"] is False
    assert outcar["complete_force_blocks"] == 1
    assert outcar["max_force_ev_per_ang"] == pytest.approx(0.0374165739)
    assert outcar["historical_max_force_ev_per_ang"] == outcar["max_force_ev_per_ang"]
    assert len(outcar["force_history"]) == 1
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False
    assert package.parser_quality_gate.status == (
        GateStatus.FAIL if source == "fixture" else GateStatus.BLOCKED
    )
    assert _BLOCKER in package.parser_quality_gate.blockers
    assert package.parser_receipt.status == package.parser_quality_gate.status


@pytest.mark.parametrize("source", ["fixture", "real"])
def test_complete_final_force_block_selects_latest_step_and_keeps_history(tmp_path, source):
    package = _package(tmp_path, source)
    outcar = package.parsed_result.data["outcar_summary"]

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert outcar["latest_force_block_complete"] is True
    assert outcar["complete_force_blocks"] == 2
    assert outcar["max_force_ev_per_ang"] == pytest.approx(0.02)
    assert outcar["historical_max_force_ev_per_ang"] == pytest.approx(0.0374165739)
    assert len(outcar["force_history"]) == 2
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is True


@pytest.mark.parametrize("fault", ["truncated_eof", "malformed", "nonfinite"])
def test_adsorption_cannot_qualify_using_old_small_force_after_damaged_final_block(tmp_path, fault):
    original = tmp_path / "original"
    original.mkdir()
    request = _analysis_request(original)
    assert (
        analyze_vasp_real_adsorption_outputs(request).qualification_gate.status == GateStatus.PASS
    )
    damaged = tmp_path / "damaged"
    damaged.mkdir()
    package = _package(damaged, "real", fault)
    assert package.parsed_result.data["force_summary"]["selected_max_force_ev_per_ang"] < (
        request.force_threshold_ev_per_ang
    )

    result = analyze_vasp_real_adsorption_outputs(
        request.model_copy(update={"clean_slab": package})
    )

    assert result.qualification_gate.status == GateStatus.BLOCKED
    assert "clean_slab:" + _BLOCKER in result.qualification_gate.blockers
