from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalMolecule,
    DomainRef,
    FailureRecord,
    GateStatus,
)

import chem_compute_gaussian as gaussian

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "gaussian"
    / "opt_freq_minimal_request.json"
)
LOG_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "gaussian_opt_freq_minimal.txt"


def _fixture_payload() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _route_preview() -> gaussian.GaussianRoutePreview:
    return gaussian.compile_gaussian_route_preview(
        gaussian.GaussianRoutePreviewRequest.model_validate(_fixture_payload())
    )


def _canonical_molecule() -> CanonicalMolecule:
    return CanonicalMolecule(
        canonical_object_id="canonical-molecule.water.fixture",
        source_artifact_ref=DomainRef(
            ref_id="artifact.molecule.water.fixture",
            ref_type="artifact",
        ),
        representation_kind="molecule",
        element_symbols=["O", "H", "H"],
        coordinate_ref=DomainRef(
            ref_id="coordinates.water.fixture",
            ref_type="coordinate_set",
        ),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[
            DomainRef(
                ref_id="provenance.gaussian-molecule.fixture",
                ref_type="provenance_event",
            )
        ],
    )


def _molecule_preview() -> gaussian.GaussianMoleculePreview:
    route_preview = _route_preview()
    return gaussian.build_gaussian_molecule_preview(
        gaussian.GaussianMoleculePreviewRequest(
            request_id="gaussian-molecule.opt-freq.fixture",
            research_decision_package_ref=route_preview.research_decision_package_ref,
            modeling_decision_ref="modeling-decision.gaussian.water.fixture",
            parameter_decision_set_refs=["parameter-decision.gaussian.opt-freq.fixture"],
            route_preview=route_preview,
            canonical_molecule=_canonical_molecule(),
            source_refs=["DESIGN-DOC-0056", "PLAN-B009"],
        )
    )


def _input_preview() -> gaussian.GaussianInputPreviewPackage:
    return gaussian.build_gaussian_input_preview(_molecule_preview())


def test_gaussian_molecule_and_input_previews_stay_local_without_final_gjf() -> None:
    molecule_preview = _molecule_preview()
    input_preview = gaussian.build_gaussian_input_preview(molecule_preview)
    dumped = input_preview.model_dump(mode="json")

    assert isinstance(molecule_preview, gaussian.GaussianMoleculePreview)
    assert molecule_preview.preview_id == "gaussian-molecule.opt-freq.fixture.preview"
    assert molecule_preview.canonical_molecule_ref == "canonical-molecule.water.fixture"
    assert molecule_preview.charge == 0
    assert molecule_preview.spin_multiplicity == 1
    assert molecule_preview.planned_molecule_roles == [
        "molecule",
        "charge_spin_resolved",
        "opt_freq_route_preview",
    ]
    assert molecule_preview.molecule_preview_ready is True
    assert molecule_preview.geometry_materialized is False
    assert molecule_preview.final_molecule_approved is False
    assert molecule_preview.rejected_remote_execution is True
    assert molecule_preview.evidence_level == "dry_run"
    assert molecule_preview.qualification_ceiling == "fixture_validated_only"

    assert isinstance(input_preview, gaussian.GaussianInputPreviewPackage)
    assert input_preview.gjf_preview_ready is True
    assert input_preview.writes_files is False
    assert input_preview.creates_run_directory is False
    assert input_preview.final_input_approved is False
    assert input_preview.task_graph_ref == "task-graph.gaussian.fixture"
    assert input_preview.route_lines == [
        "# method.gaussian.b3lyp.fixture/basis.6-31g-star.fixture opt freq"
    ]
    assert input_preview.charge_multiplicity_line == "0 1"
    assert input_preview.input_sections == [
        "link0",
        "route",
        "title",
        "charge_multiplicity",
        "molecule_geometry_ref",
    ]
    assert "RunHandle" not in dumped
    assert "scientific_conclusion" not in dumped
    assert "accepted_claim" not in dumped


def test_gaussian_preflight_and_execution_preview_block_submit() -> None:
    preflight = gaussian.evaluate_gaussian_local_preflight(_input_preview())
    execution_preview = gaussian.build_gaussian_execution_preview(preflight)
    dumped = execution_preview.model_dump(mode="json")

    assert isinstance(preflight, gaussian.GaussianLocalPreflightPackage)
    assert preflight.preflight_passed is False
    assert preflight.ready_for_authorization is False
    assert preflight.runner_dispatch_permitted is False
    assert preflight.filesystem_materialized is False
    assert preflight.final_input_approved is False
    assert [gate.status for gate in preflight.gates] == [
        GateStatus.PASS,
        GateStatus.PASS,
        GateStatus.BLOCKED,
        GateStatus.BLOCKED,
    ]
    assert "final_input_approval_required_before_materialization" in preflight.blockers
    assert "real_compute_authorization_required_before_submit" in preflight.blockers

    assert isinstance(execution_preview, gaussian.GaussianExecutionPreview)
    assert execution_preview.scheduler_submit_permitted is False
    assert execution_preview.remote_mutation_permitted is False
    assert execution_preview.runner_dispatch_permitted is False
    assert execution_preview.rejected_remote_execution is True
    assert execution_preview.expected_artifact_roles == [
        "gjf_input",
        "gaussian_log",
        "checkpoint",
        "formatted_checkpoint",
        "stdout_log",
        "stderr_log",
    ]
    assert any("blocked" in item for item in execution_preview.command_preview)
    assert "external_id" not in dumped
    assert "run_handle" not in dumped


def test_gaussian_parse_thermochemistry_and_recovery_stay_fixture_bound() -> None:
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.gaussian-log.opt-freq",
        uri=f"fixture://{LOG_FIXTURE_PATH.name}",
        sha256="c" * 64,
        byte_size=LOG_FIXTURE_PATH.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.gaussian.opt-freq",
    )

    parsed_package = gaussian.parse_gaussian_log_fixture(
        task_id="task.gaussian.opt-freq.fixture",
        artifact=artifact,
        text=LOG_FIXTURE_PATH.read_text(encoding="utf-8"),
    )
    analysis = gaussian.analyze_gaussian_thermochemistry(
        parsed_package.parsed_result,
    )
    recovery = gaussian.classify_gaussian_failure(
        FailureRecord(
            run_id="run.fixture.gaussian.opt-freq",
            failure_type="scf_convergence",
            message="SCF convergence was not proven by fixture replay.",
            evidence_refs=[parsed_package.parser_quality_gate.gate_id],
        )
    )

    assert isinstance(parsed_package, gaussian.GaussianParsedOutputPackage)
    assert parsed_package.parser_quality_gate.status == GateStatus.PASS
    assert parsed_package.parsed_result.data["last_scf_energy_hartree"] == -76.4
    assert parsed_package.parsed_result.data["imaginary_frequency_count"] == 0
    assert parsed_package.evidence_record.level == "parser_replay"
    assert parsed_package.claim_eligibility_ceiling == "engineering_validation"
    assert parsed_package.rejected_scientific_claims == [
        "thermochemistry_final",
        "reaction_profile_final",
        "published_scientific_conclusion",
    ]

    assert analysis.summary["claim_eligibility_ceiling"] == "engineering_validation"
    assert analysis.summary["normal_termination"] is True
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers
    assert "reference_state_required" in analysis.gate_results[0].blockers
    assert "citation_gate_required" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "gaussian_recovery_review_required"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "add_scf_xqc" in recovery.actions
