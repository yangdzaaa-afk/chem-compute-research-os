from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalExecutionContext,
    DomainRef,
    GateStatus,
    RunHandle,
)

from chem_compute_vasp import (
    VaspOutputFixtureBundleRequest,
    build_vasp_adsorption_energy_fixture_analysis,
    parse_vasp_output_fixture_bundle,
)

FIXTURE_DIRECTORY = Path(__file__).parent / "fixtures"


def _artifact(name: str) -> ArtifactReceipt:
    path = FIXTURE_DIRECTORY / name
    return ArtifactReceipt(
        artifact_id=f"artifact.vasp.output-fixture.{name}",
        uri=f"fixture://{name}",
        sha256="a" * 64,
        byte_size=path.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.vasp.output-fixture",
    )


def _request() -> VaspOutputFixtureBundleRequest:
    return VaspOutputFixtureBundleRequest(
        task_id="task.vasp.output-fixture",
        outcar_artifact=_artifact("outcar_minimal_converged.txt"),
        outcar_text=(FIXTURE_DIRECTORY / "outcar_minimal_converged.txt").read_text(
            encoding="utf-8"
        ),
        vasprun_artifact=_artifact("vasprun_minimal_converged.xml"),
        vasprun_text=(FIXTURE_DIRECTORY / "vasprun_minimal_converged.xml").read_text(
            encoding="utf-8"
        ),
        contcar_artifact=_artifact("contcar_minimal_converged.txt"),
        contcar_text=(FIXTURE_DIRECTORY / "contcar_minimal_converged.txt").read_text(
            encoding="utf-8"
        ),
    )


def test_vasp_output_fixture_parser_binds_energy_force_convergence_and_evidence() -> None:
    package = parse_vasp_output_fixture_bundle(_request())
    data = package.parsed_result.data

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parsed_result.parser_id == "vasp.output.fixture_replay.v2"
    assert data["schema_version"] == "vasp.output.fixture_replay.v2"
    assert data["energy_summary"]["selected_energy_kind"] == "free_energy"
    assert data["energy_summary"]["selected_total_energy_ev"] == pytest.approx(-12.3456)
    assert data["force_summary"]["selected_max_force_ev_per_ang"] == pytest.approx(0.0374165739)
    assert data["convergence_summary"] == {
        "outcar_completed": True,
        "reached_required_accuracy": True,
        "nelm_reached": False,
        "ionic_converged": True,
    }
    assert data["contcar_summary"]["atom_count"] == 3
    assert data["contcar_summary"]["selective_dynamics"] is True
    assert package.parsed_result.artifact_refs == [
        "artifact.vasp.output-fixture.outcar_minimal_converged.txt",
        "artifact.vasp.output-fixture.vasprun_minimal_converged.xml",
        "artifact.vasp.output-fixture.contcar_minimal_converged.txt",
    ]
    assert package.evidence_record.claim_eligibility.value == "engineering_validation"
    assert package.evidence_record.artifact_refs[0].ref_id == package.parsed_result.artifact_refs[0]
    assert package.parser_receipt.task_ref.ref_id == package.parsed_result.task_id
    assert package.parser_receipt.parsed_result_ref.ref_type == "parsed_result"
    assert package.parser_receipt.evidence_level.value == "parser_replay"
    assert package.canonical_execution_chain is None
    assert "scientific_conclusion" not in package.model_dump(mode="json")


def test_vasp_output_fixture_parser_accepts_six_column_outcar_force_rows() -> None:
    request = _request()
    outcar_text = request.outcar_text.replace(
        "    1      0.00000      0.00000      0.00000      0.01000     -0.02000      0.03000",
        "   0.00000      0.00000      0.00000      0.01000     -0.02000      0.03000",
    ).replace(
        "    2      1.50000      1.50000      1.50000     -0.01000      0.00000      0.02000",
        "   1.50000      1.50000      1.50000     -0.01000      0.00000      0.02000",
    )

    package = parse_vasp_output_fixture_bundle(
        request.model_copy(update={"outcar_text": outcar_text})
    )

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parsed_result.data["outcar_summary"]["force_row_count"] == 2
    assert package.parsed_result.data["outcar_summary"]["max_force_ev_per_ang"] == pytest.approx(
        0.0374165739
    )


def test_vasp_output_fixture_parser_rejects_malformed_vasprun_without_raising() -> None:
    request = _request().model_copy(update={"vasprun_text": "<modeling><calculation>"})

    package = parse_vasp_output_fixture_bundle(request)

    assert package.parser_quality_gate.status == GateStatus.FAIL
    assert "vasprun_xml_malformed" in package.parser_quality_gate.blockers
    assert package.evidence_record.claim_eligibility.value == "engineering_validation"


def test_vasp_output_fixture_parser_preserves_zero_e0_energy() -> None:
    request = _request()
    request = request.model_copy(
        update={
            "vasprun_text": request.vasprun_text.replace(
                '<i name="e_0_energy">-12.34560000</i>',
                '<i name="e_0_energy">0.00000000</i>',
            )
        }
    )

    package = parse_vasp_output_fixture_bundle(request)

    assert package.parser_quality_gate.status == GateStatus.PASS
    assert package.parsed_result.data["vasprun_summary"]["energy_sigma0_ev"] == 0.0
    assert package.parsed_result.data["energy_summary"]["vasprun_e0_energy_ev"] == 0.0
    assert package.parsed_result.data["energy_summary"]["vasprun_free_energy_ev"] == -12.3456
    assert package.parsed_result.data["energy_summary"]["selected_total_energy_ev"] == -12.3456


def test_vasp_output_fixture_parser_inherits_run_handle_context() -> None:
    request = _request().model_copy(update={"task_id": "task.vasp.run-handle"})
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp.vasp.run-handle", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph.vasp.run-handle", ref_type="task_graph"),
        task_ref=DomainRef(ref_id=request.task_id, ref_type="calculation_task"),
        submission_request_ref=DomainRef(
            ref_id="submit.vasp.run-handle", ref_type="submission_request"
        ),
        run_ref=DomainRef(ref_id="run.vasp.run-handle", ref_type="run"),
    )
    package = parse_vasp_output_fixture_bundle(
        request,
        run_handle=RunHandle(
            run_id="run.vasp.run-handle",
            task_id=request.task_id,
            runner_profile_id="local.fake",
            canonical_execution_chain=context.bind_run(context.run_ref),
        ),
    )

    assert package.parser_receipt.canonical_execution_context == context
    assert package.qualification_result.canonical_execution_context == context
    assert package.canonical_execution_chain.parser_receipt_ref == package.parser_receipt.ref()
    assert (
        package.canonical_execution_chain.qualification_result_ref
        == package.qualification_result.ref()
    )


def test_vasp_fixture_analysis_retains_qualification_boundary_for_adsorption_energy() -> None:
    package = parse_vasp_output_fixture_bundle(_request())
    slab_result = package.parsed_result.model_copy(
        update={
            "task_id": "task.vasp.slab-fixture",
            "data": {
                **package.parsed_result.data,
                "energy_summary": {"selected_total_energy_ev": -10.0},
            },
        }
    )
    adsorbate_result = package.parsed_result.model_copy(
        update={
            "task_id": "task.vasp.adsorbate-fixture",
            "data": {
                **package.parsed_result.data,
                "energy_summary": {"selected_total_energy_ev": -1.5},
            },
        }
    )

    analysis = build_vasp_adsorption_energy_fixture_analysis(
        adsorbed_system_result=package.parsed_result,
        slab_result=slab_result,
        adsorbate_reference_result=adsorbate_result,
        reference_state_ref="reference-state.vasp.fixture",
        method_profile_ref="vasp.fixture.explicit.v1@1.0.0",
    )

    assert analysis.summary["adsorption_energy_ev"] == pytest.approx(-0.8456)
    assert analysis.summary["qualification_ceiling"] == "fixture_validated_only"
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "fixture_evidence_not_scientific" in analysis.gate_results[0].blockers
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers


@pytest.mark.parametrize("task_ref_type", ["calculation_task", "task", "domain_task_plan"])
def test_vasp_parser_qualification_binds_canonical_execution_chain(task_ref_type: str) -> None:
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp.vasp.fixture", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph.vasp.fixture", ref_type="task_graph"),
        task_ref=DomainRef(ref_id="task.vasp.output-fixture", ref_type=task_ref_type),
        submission_request_ref=DomainRef(
            ref_id="submit.vasp.fixture", ref_type="submission_request"
        ),
        run_ref=DomainRef(ref_id="run.vasp.fixture", ref_type="run"),
    )
    package = parse_vasp_output_fixture_bundle(_request(), canonical_execution_context=context)
    assert package.parser_receipt.task_ref == context.task_ref
    assert package.qualification_result.task_ref == context.task_ref
    assert package.canonical_execution_chain is not None
    assert package.canonical_execution_chain.parser_receipt_ref == package.parser_receipt.ref()
    assert (
        package.canonical_execution_chain.qualification_result_ref
        == package.qualification_result.ref()
    )
    assert package.qualification_result.scientific_claims_permitted is False
