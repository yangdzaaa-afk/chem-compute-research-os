from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import ArtifactReceipt, ArtifactRole, GateStatus
from chem_compute_vasp.analyze import analyze_vasp_parsed_result

from chem_compute_vasp import (
    VaspOutputFixtureBundleRequest,
    VaspRealAdsorptionAnalysisRequest,
    VaspRealOutputDirectoryRequest,
    analyze_vasp_real_adsorption_outputs,
    parse_vasp_output_fixture_bundle,
    parse_vasp_real_output_directory,
)

FIXTURES = Path(__file__).parent / "fixtures"
IONIC_MARKER = " reached required accuracy - stopping structural energy minimisation\n"
FINAL_CYCLE = (
    " Iteration      1(   1)\n Iteration      1(   2)\n aborting loop because EDIFF is reached\n"
)


def _static_texts(*, ionic_marker: bool = False) -> tuple[str, str, str]:
    outcar = (FIXTURES / "outcar_minimal_converged.txt").read_text()
    outcar = outcar.replace(IONIC_MARKER, IONIC_MARKER if ionic_marker else "")
    outcar = outcar.replace(
        " TOTAL-FORCE", " NSW = 0\n IBRION = -1\n" + FINAL_CYCLE + " TOTAL-FORCE"
    )
    xml = (
        (FIXTURES / "vasprun_minimal_converged.xml")
        .read_text()
        .replace(
            "<modeling>",
            '<modeling><parameters><separator name="ionic">'
            '<i name="NSW" type="int">0</i>'
            '<i name="IBRION" type="int">-1</i>'
            "</separator></parameters>",
        )
    )
    return outcar, xml, (FIXTURES / "contcar_minimal_converged.txt").read_text()


@pytest.fixture(params=["fixture", "directory"])
def parse_output(request, tmp_path):
    """Exercise public entry points against the actual package, with bound bytes."""

    def parse(outcar, xml, contcar, *, label="static"):
        contents = {"OUTCAR": outcar, "vasprun.xml": xml, "CONTCAR": contcar}
        if request.param == "fixture":
            artifacts = {
                name: ArtifactReceipt(
                    artifact_id=f"artifact.static.{label}.{name}",
                    uri=f"fixture://{name}",
                    sha256=sha256(text.encode()).hexdigest(),
                    byte_size=len(text.encode()),
                    media_type="text/plain",
                    role=ArtifactRole.RAW_OUTPUT,
                    producing_run_id=label,
                )
                for name, text in contents.items()
            }
            return parse_vasp_output_fixture_bundle(
                VaspOutputFixtureBundleRequest(
                    task_id=f"task.static.{label}",
                    outcar_artifact=artifacts["OUTCAR"],
                    outcar_text=outcar,
                    vasprun_artifact=artifacts["vasprun.xml"],
                    vasprun_text=xml,
                    contcar_artifact=artifacts["CONTCAR"],
                    contcar_text=contcar,
                )
            )
        directory = tmp_path / label
        directory.mkdir()
        for name, text in {**contents, "POSCAR": contcar}.items():
            (directory / name).write_text(text)
        # An unbound input must not override the mode in the parsed output bytes.
        (directory / "INCAR").write_text("NSW = 100\nIBRION = 2\n")
        digest = sha256(contcar.encode()).hexdigest()
        return parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest(
                task_id=f"task.static.{label}",
                run_label=label,
                output_directory=str(directory),
                expected_contcar_sha256=digest,
                expected_poscar_sha256=digest,
                expected_atom_count=3,
                execution_evidence_ref=f"execution.static.{label}",
            )
        )

    return parse


@pytest.mark.parametrize("ionic_marker", [False, True])
def test_explicit_static_accepts_final_scf_without_claiming_ionic_convergence(
    parse_output, ionic_marker
):
    package = parse_output(*_static_texts(ionic_marker=ionic_marker))

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parser_quality_gate.blockers == []
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False
    assert package.parsed_result.data["energy_summary"]["selected_total_energy_ev"] == -12.3456
    assert package.parsed_result.data["outcar_summary"]["latest_force_block_complete"] is True


@pytest.mark.parametrize(
    "cycles",
    [
        " Iteration 1( 1)\n",
        " EDIFF is reached\n Iteration 1( 1)\n",
        FINAL_CYCLE + " Iteration 2( 1)\n Iteration 2( 2)\n",
    ],
    ids=["no-ediff", "ediff-before-cycle", "historical-ediff-only"],
)
def test_static_requires_positive_ediff_in_final_electronic_cycle(parse_output, cycles):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    package = parse_output(outcar.replace(FINAL_CYCLE, cycles), xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS


def test_static_rejects_multiple_cycles_even_if_final_cycle_converged(parse_output):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    cycles = " Iteration 1( 1)\n Iteration 1( 2)\n" + FINAL_CYCLE.replace("1(", "2(")
    package = parse_output(outcar.replace(FINAL_CYCLE, cycles), xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


def test_static_rejects_multiple_xml_calculations(parse_output):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    xml = xml.replace("  <calculation>", "  <calculation></calculation><calculation>")
    package = parse_output(outcar, xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


def test_repeated_consistent_outcar_static_parameters_are_accepted(parse_output):
    outcar, xml, contcar = _static_texts()
    package = parse_output(outcar.replace(" NSW = 0\n", " NSW = 0\n NSW = 0\n"), xml, contcar)

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


def test_static_rejects_appended_run_header_before_any_new_iteration(parse_output):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    outcar += " vasp.6.4.0 20Jan24 (build Jan 20 2024 12:00:00) complex\n"
    package = parse_output(outcar, xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


def test_consistent_semicolon_terminated_static_parameter_echo_is_accepted(parse_output):
    outcar, xml, contcar = _static_texts()
    outcar = outcar.replace(" NSW = 0\n", " NSW = 0;\n NSW = 0\n")
    outcar = outcar.replace(" IBRION = -1\n", " IBRION = -1;\n IBRION = -1\n")
    package = parse_output(outcar, xml, contcar)

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


def test_xml_incar_values_do_not_replace_missing_effective_parameters(parse_output):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    xml = xml.replace("<parameters>", "<incar>").replace("</parameters>", "</incar>")
    package = parse_output(outcar, xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


@pytest.mark.parametrize(
    "warning",
    [
        " NELM reached\n",
        " The electronic self-consistency was not achieved in the given\n"
        " number of steps (NELM).\n",
    ],
    ids=["same-line", "real-multiline-warning"],
)
def test_static_still_rejects_nelm_warning(parse_output, warning):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    package = parse_output(outcar + warning, xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert package.parsed_result.data["outcar_summary"]["nelm_reached"] is True
    assert "outcar_nelm_reached" in package.parser_quality_gate.blockers


@pytest.mark.parametrize("fatal", ["ERROR EDDDAV", "ZBRENT: fatal error", "MPI_ABORT"])
def test_static_still_rejects_outcar_fatal_markers(parse_output, fatal):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    package = parse_output(outcar + fatal + "\n", xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS


@pytest.mark.parametrize(
    ("source", "old", "new"),
    [
        ("outcar", " NSW = 0\n", ""),
        ("outcar", " IBRION = -1\n", ""),
        ("outcar", " NSW = 0\n", " NSW = invalid\n"),
        ("outcar", " NSW = 0\n", " NSW = 0junk\n"),
        ("outcar", " NSW = 0\n", " NSW = 0.0\n"),
        ("outcar", " IBRION = -1\n", " IBRION = -1.0\n"),
        ("outcar", " NSW = 0\n", " NSW = 1\n"),
        ("outcar", " IBRION = -1\n", " IBRION = 2\n"),
        ("outcar", " NSW = 0\n", " NSW = 0\n NSW = 10\n"),
        ("xml", '<i name="NSW" type="int">0</i>', ""),
        ("xml", '<i name="IBRION" type="int">-1</i>', ""),
        ("xml", '<i name="NSW" type="int">0</i>', '<i name="NSW">nan</i>'),
        ("xml", '<i name="IBRION" type="int">-1</i>', '<i name="IBRION">2</i>'),
        ("xml", '<i name="NSW" type="int">0</i>', '<i name="NSW">10</i>'),
        (
            "xml",
            '<i name="NSW" type="int">0</i>',
            '<i name="NSW">0</i><i name="NSW">10</i>',
        ),
    ],
)
@pytest.mark.parametrize("ionic_marker", [False, True])
def test_unknown_invalid_or_conflicting_modes_do_not_waive_ionic_marker(
    parse_output, source, old, new, ionic_marker
):
    outcar, xml, contcar = _static_texts(ionic_marker=ionic_marker)
    if source == "outcar":
        outcar = outcar.replace(old, new)
    else:
        xml = xml.replace(old, new)
    package = parse_output(outcar, xml, contcar)

    assert package.parser_quality_gate.status != GateStatus.PASS
    assert package.parsed_result.data["convergence_summary"]["ionic_converged"] is False


@pytest.mark.parametrize(
    ("source", "old", "new", "blocker"),
    [
        (
            "outcar",
            " General timing and accounting informations for this job:",
            "",
            "outcar_not_completed",
        ),
        ("outcar", "-12.34560000 eV", "nan eV", "outcar_energy_nonfinite"),
        (
            "xml",
            '<i name="e_fr_energy">-12.34560000</i>',
            '<i name="e_fr_energy">nan</i>',
            "vasprun_nonfinite_e_fr_energy",
        ),
        ("xml", "</modeling>", "", "vasprun_xml_malformed"),
        (
            "xml",
            '<varray name="forces">\n'
            "      <v>0.01000 -0.02000 0.03000</v>\n"
            "      <v>-0.01000 0.00000 0.02000</v>\n"
            "      <v>0.00000 0.00000 0.00000</v>\n"
            "    </varray>",
            "",
            "vasprun_force_missing",
        ),
        ("contcar", None, "not a structure\n", "contcar_structure_incomplete"),
        (
            "outcar",
            None,
            " TOTAL-FORCE (eV/Angst)\n ------------------\n 0 0 0 0.1 0.2 0.3\n",
            "outcar_latest_force_block_incomplete",
        ),
    ],
)
def test_static_keeps_termination_energy_xml_structure_and_final_force_guards(
    parse_output, source, old, new, blocker
):
    outcar, xml, contcar = _static_texts(ionic_marker=True)
    texts = {"outcar": outcar, "xml": xml, "contcar": contcar}
    texts[source] = (
        texts[source].replace(old, new)
        if old is not None
        else new
        if source == "contcar"
        else texts[source] + new
    )
    package = parse_output(texts["outcar"], texts["xml"], texts["contcar"])

    assert package.parser_quality_gate.status != GateStatus.PASS
    if blocker is not None:
        assert blocker in package.parser_quality_gate.blockers


def test_static_result_cannot_satisfy_existing_adsorption_relaxation_gate(parse_output):
    package = parse_output(*_static_texts(ionic_marker=True), label="clean_slab")
    fixture_analysis = analyze_vasp_parsed_result(package.parsed_result)
    assert "ionic_convergence_not_proven" in fixture_analysis.gate_results[0].blockers
    if not hasattr(package, "run_label"):
        return
    analysis = analyze_vasp_real_adsorption_outputs(
        VaspRealAdsorptionAnalysisRequest(
            task_id="task.static.adsorption-boundary",
            clean_slab=package,
            isolated_adsorbate=package.model_copy(update={"run_label": "isolated_adsorbate"}),
            slab_adsorbate=package.model_copy(update={"run_label": "slab_adsorbate"}),
            reference_state_ref="reference.static",
            method_profile_ref="method.static",
            structure_package_ref="structure.static",
            vacuum_angstrom=15,
            vacuum_minimum_angstrom=12,
            coverage_known=True,
            kpoint_density_ok=True,
        )
    )
    assert analysis.qualification_gate.status == GateStatus.BLOCKED
    assert "clean_slab:ionic_convergence_not_proven" in analysis.qualification_gate.blockers
