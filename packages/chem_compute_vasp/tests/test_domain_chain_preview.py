import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CanonicalStructure,
    ComputeAuthorization,
    DomainRef,
    FailureRecord,
    GateStatus,
)

import chem_compute_vasp as vasp
from chem_compute_vasp import VaspInputPreviewRequest, compile_vasp_input_preview

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "vasp"
    / "adsorption_minimal_request.json"
)
OSZICAR_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "oszicar_minimal_converged.txt"


def _fixture_payload() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _canonical_structure() -> CanonicalStructure:
    return CanonicalStructure(
        canonical_object_id="canonical-structure.pt111-co.fixture",
        source_artifact_ref=DomainRef(
            ref_id="artifact.structure.pt111-co.fixture",
            ref_type="artifact",
        ),
        representation_kind="periodic_structure",
        element_symbols=["Pt", "C", "O"],
        coordinate_ref=DomainRef(
            ref_id="coordinates.pt111-co.fixture",
            ref_type="coordinate_set",
        ),
        cell_ref=DomainRef(ref_id="cell.pt111.fixture", ref_type="periodic_cell"),
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[
            DomainRef(
                ref_id="provenance.structure-preview.fixture",
                ref_type="provenance_event",
            )
        ],
    )


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization-ticket.vasp-domain.fixture",
        operator="assistant",
        purpose="Preview VASP local domain chain boundaries",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.noop"],
        max_walltime_minutes=0,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["vasp.input.materialize"],
        stop_conditions=["stop before final input or runner submission"],
    )


def _input_preflight(tmp_path):
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    receipt = compile_vasp_input_preview(request)
    return vasp.build_vasp_final_input_materialization_preflight(
        receipt,
        tmp_path / "vasp-domain-preview",
        _authorization(),
    )


def test_vasp_structure_preview_plans_periodic_adsorption_roles_without_outputs() -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())

    structure_preview = vasp.build_vasp_structure_preview(
        vasp.VaspStructurePreviewRequest(
            request_id="vasp-structure-preview.adsorption.fixture",
            research_decision_package_ref=request.research_decision_package_ref,
            modeling_decision_ref=request.modeling_decision_ref,
            parameter_decision_set_refs=request.parameter_decision_set_refs,
            task_family_decision=request.task_family_decision,
            canonical_structure=_canonical_structure(),
            source_refs=["DESIGN-DOC-0086", "PLAN-B008"],
        )
    )
    dumped = structure_preview.model_dump(mode="json")

    assert isinstance(structure_preview, vasp.VaspStructurePreview)
    assert structure_preview.preview_id == (
        "vasp-structure-preview.adsorption.fixture.preview"
    )
    assert structure_preview.canonical_structure_ref == (
        "canonical-structure.pt111-co.fixture"
    )
    assert structure_preview.task_family == "adsorption"
    assert structure_preview.planned_structure_roles == [
        "periodic_structure",
        "surface_or_adsorbate_spec",
    ]
    assert structure_preview.structure_preview_ready is True
    assert structure_preview.structure_materialized is False
    assert structure_preview.writes_files is False
    assert structure_preview.creates_run_directory is False
    assert structure_preview.final_structure_approved is False
    assert structure_preview.rejected_remote_execution is True
    assert structure_preview.evidence_level == "dry_run"
    assert structure_preview.qualification_ceiling == "fixture_validated_only"
    assert "RunHandle" not in dumped
    assert "scientific_conclusion" not in dumped


def test_vasp_local_preflight_keeps_final_input_and_execution_blocked(tmp_path) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    structure_preview = vasp.build_vasp_structure_preview(
        vasp.VaspStructurePreviewRequest(
            request_id="vasp-structure-preview.adsorption.fixture",
            research_decision_package_ref=request.research_decision_package_ref,
            modeling_decision_ref=request.modeling_decision_ref,
            parameter_decision_set_refs=request.parameter_decision_set_refs,
            task_family_decision=request.task_family_decision,
            canonical_structure=_canonical_structure(),
        )
    )
    input_preflight = _input_preflight(tmp_path)

    preflight = vasp.evaluate_vasp_local_preflight(
        structure_preview=structure_preview,
        input_preflight=input_preflight,
    )
    dumped = preflight.model_dump(mode="json")

    assert isinstance(preflight, vasp.VaspLocalPreflightPackage)
    assert preflight.preflight_passed is False
    assert preflight.ready_for_authorization is False
    assert preflight.runner_dispatch_permitted is False
    assert preflight.filesystem_materialized is False
    assert preflight.final_input_approved is False
    assert "final_input_approval_required_before_materialization" in preflight.blockers
    assert "potcar_policy_selection_required_before_materialization" in preflight.blockers
    assert [gate.status for gate in preflight.gates] == [
        GateStatus.PASS,
        GateStatus.BLOCKED,
        GateStatus.BLOCKED,
        GateStatus.PASS,
    ]
    assert (tmp_path / "vasp-domain-preview").exists() is False
    assert "external_id" not in dumped
    assert "job_id" not in dumped


def test_vasp_execution_preview_builds_submission_descriptor_without_submit(
    tmp_path,
) -> None:
    request = VaspInputPreviewRequest.model_validate(_fixture_payload())
    structure_preview = vasp.build_vasp_structure_preview(
        vasp.VaspStructurePreviewRequest(
            request_id="vasp-structure-preview.adsorption.fixture",
            research_decision_package_ref=request.research_decision_package_ref,
            modeling_decision_ref=request.modeling_decision_ref,
            parameter_decision_set_refs=request.parameter_decision_set_refs,
            task_family_decision=request.task_family_decision,
            canonical_structure=_canonical_structure(),
        )
    )
    preflight = vasp.evaluate_vasp_local_preflight(
        structure_preview=structure_preview,
        input_preflight=_input_preflight(tmp_path),
    )

    execution_preview = vasp.build_vasp_execution_preview(preflight)
    dumped = execution_preview.model_dump(mode="json")

    assert isinstance(execution_preview, vasp.VaspExecutionPreview)
    assert execution_preview.scheduler_submit_permitted is False
    assert execution_preview.remote_mutation_permitted is False
    assert execution_preview.runner_dispatch_permitted is False
    assert execution_preview.rejected_remote_execution is True
    assert execution_preview.expected_artifact_roles == [
        "INCAR",
        "KPOINTS",
        "POSCAR",
        "POTCAR",
        "stdout_log",
        "stderr_log",
        "OSZICAR",
        "OUTCAR",
    ]
    assert "real_compute_authorization_required_before_submit" in execution_preview.blockers
    assert any("blocked" in item for item in execution_preview.command_preview)
    assert "RunHandle" not in dumped
    assert "external_id" not in dumped


def test_vasp_parse_analyze_and_recovery_stay_fixture_bound() -> None:
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.oszicar.domain-chain",
        uri=f"fixture://{OSZICAR_FIXTURE_PATH.name}",
        sha256="b" * 64,
        byte_size=OSZICAR_FIXTURE_PATH.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.oszicar.domain-chain",
    )

    parsed_package = vasp.parse_vasp_oszicar_fixture(
        task_id="task.vasp.domain-chain.fixture",
        artifact=artifact,
        text=OSZICAR_FIXTURE_PATH.read_text(encoding="utf-8"),
    )
    analysis = vasp.analyze_vasp_parsed_result(parsed_package.parsed_result)
    recovery = vasp.classify_vasp_failure(
        FailureRecord(
            run_id="run.fixture.oszicar.domain-chain",
            failure_type="scf_nonconverged",
            message="SCF convergence was not proven by fixture replay.",
            evidence_refs=[parsed_package.parser_quality_gate.gate_id],
        )
    )

    assert isinstance(parsed_package, vasp.VaspParsedOutputPackage)
    assert parsed_package.parser_quality_gate.status == GateStatus.PASS
    assert parsed_package.evidence_record.level == "parser_replay"
    assert parsed_package.claim_eligibility_ceiling == "engineering_validation"
    assert parsed_package.rejected_scientific_claims == [
        "adsorption_energy",
        "relaxed_structure_final",
        "published_scientific_conclusion",
    ]

    assert analysis.summary["claim_eligibility_ceiling"] == "engineering_validation"
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers
    assert "reference_state_required" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "vasp_recovery_review_required"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "review_method_profile_before_retry" in recovery.actions
