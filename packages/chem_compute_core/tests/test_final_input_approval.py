from __future__ import annotations

from typing import Any

import pytest
from chem_compute_core.contracts import (
    DomainRef,
    EngineFamily,
    GateResult,
    GateStatus,
    ScientificDecisionContext,
    Severity,
)
from chem_compute_core.input_manifest import (
    compiled_input_file_binding,
    issue_decision_bound_input_manifest,
)

import chem_compute_core as core

METHOD_PROFILE_SHA256 = "a" * 64
INPUT_CANDIDATE_SHA256 = "c" * 64


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _gate(gate_id: str, evidence_refs: list[str]) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message=f"{gate_id} passed",
        evidence_refs=evidence_refs,
    )


def _request(
    *,
    engine_family: EngineFamily = EngineFamily.GAUSSIAN,
    input_candidate_ref: DomainRef | None = None,
) -> Any:
    canonical_object_ref = _ref("canonical.molecule.water.001", "canonical_molecule")
    coordinate_set_ref = _ref("coordinates.water.001", "coordinate_set")
    topology_descriptor_ref = _ref("topology.water.001", "topology_descriptor")
    topology_review_packet_ref = _ref(
        "topology.review.water.001",
        "topology_review_packet",
    )
    condition_set_ref = _ref("condition.water.001", "condition_set")
    reference_state_ref = _ref("reference.water.energy.001", "reference_state")
    method_profile_ref = _ref(
        f"{engine_family.value}.fixture.explicit.v1@1.0.0",
        "method_profile",
    )
    candidate_types = {
        EngineFamily.VASP: "vasp_rendered_input",
        EngineFamily.GAUSSIAN: "gaussian_input_preview",
        EngineFamily.MD: "md_protocol_preview",
        EngineFamily.ML: "ml_input_object_preview",
    }
    candidate_ref = input_candidate_ref or _ref(
        f"input.{engine_family.value}.fixture",
        candidate_types[engine_family],
    )
    return core.FinalInputApprovalRequest(
        request_id=f"final-input-approval-request.{engine_family.value}.fixture",
        engine_family=engine_family,
        input_candidate_ref=candidate_ref,
        input_candidate_sha256=INPUT_CANDIDATE_SHA256,
        canonical_object_ref=canonical_object_ref,
        coordinate_set_ref=coordinate_set_ref,
        conversion_receipt_refs=[
            _ref("conversion.water.sdf-to-canonical.001", "conversion_receipt")
        ],
        unit_conversion_refs=[
            _ref("unit.water.angstrom-to-nm.001", "unit_transformation")
        ],
        topology_descriptor_ref=topology_descriptor_ref,
        topology_review_packet_ref=topology_review_packet_ref,
        condition_set_ref=condition_set_ref,
        reference_state_ref=reference_state_ref,
        consistency_check_refs=[
            _ref("consistency.water.reference.001", "consistency_check")
        ],
        method_profile_ref=method_profile_ref,
        method_profile_engine_family=engine_family,
        method_profile_sha256=METHOD_PROFILE_SHA256,
        calibrated_reference_evidence_ref=_ref(
            "calibration.gaussian.h2.41472.v1",
            "reference_state_calibration",
        ),
        research_decision_package_ref=_ref(
            "research-decision.water.001",
            "research_decision_package",
        ),
        method_decision_ref=_ref("method-decision.water.001", "method_decision"),
        modeling_decision_ref=_ref(
            "modeling-decision.water.001",
            "modeling_decision",
        ),
        parameter_decision_set_refs=[
            _ref("parameter-decision-set.water.001", "parameter_decision_set")
        ],
        structure_gates=[
            _gate(
                "core.structure.topology.v1",
                [
                    canonical_object_ref.ref_id,
                    coordinate_set_ref.ref_id,
                    topology_descriptor_ref.ref_id,
                    topology_review_packet_ref.ref_id,
                ],
            ),
            _gate(
                "core.structure.units.v1",
                [
                    canonical_object_ref.ref_id,
                    coordinate_set_ref.ref_id,
                    "unit.water.angstrom-to-nm.001",
                ],
            ),
            _gate(
                "core.structure.reference_state.v1",
                [
                    canonical_object_ref.ref_id,
                    reference_state_ref.ref_id,
                    condition_set_ref.ref_id,
                ],
            ),
            _gate(
                "core.structure.method_profile.v1",
                [
                    f"method_profile:{method_profile_ref.ref_id}",
                    f"method_profile_engine_family:{engine_family.value}",
                    f"method_profile_sha256:{METHOD_PROFILE_SHA256}",
                ],
            ),
        ],
        source_refs=["PROM-T0018", "PROM-T0019", "PROM-T0016"],
    )


def test_final_input_approval_contract_is_versioned_exported_and_side_effect_free() -> None:
    request = _request()

    decision = core.evaluate_final_input_approval(request)

    assert core.FINAL_INPUT_APPROVAL_CONTRACT_VERSION == (
        "chem_compute_core.final_input_approval.v1"
    )
    assert isinstance(decision, core.FinalInputApprovalDecision)
    assert decision.approved is True
    assert decision.blockers == []
    assert decision.approval_id.startswith("final-input-approval.")
    assert decision.ref().ref_type == "final_input_approval"
    assert decision.execution_authorized is False
    assert decision.materialization_permitted is False
    assert decision.runner_dispatch_permitted is False
    assert decision.scientific_success is False
    assert decision.claim_release_performed is False
    assert decision.capability_promotion_performed is False
    assert decision.side_effect_level == "P0"
    assert core.evaluate_final_input_approval(request).approval_id == decision.approval_id


@pytest.mark.parametrize(
    ("field_name", "missing_value", "expected_blocker"),
    [
        (
            "research_decision_package_ref",
            None,
            "compiled_input_manifest_research_decision_package_ref_required",
        ),
        (
            "method_decision_ref",
            None,
            "compiled_input_manifest_method_decision_ref_required",
        ),
        (
            "modeling_decision_ref",
            None,
            "compiled_input_manifest_modeling_decision_ref_required",
        ),
        (
            "parameter_decision_set_refs",
            [],
            "missing_parameter_decision_set_refs",
        ),
    ],
)
def test_decision_bound_approval_requires_complete_decision_ref_group(
    field_name: str,
    missing_value: object,
    expected_blocker: str,
) -> None:
    request = _request(engine_family=EngineFamily.MD)
    context = ScientificDecisionContext(
        research_decision_package_ref=request.research_decision_package_ref.ref_id,
        research_decision_package_version=1,
        research_decision_package_sha256="1" * 64,
        method_decision_ref=request.method_decision_ref.ref_id,
        method_decision_version=1,
        method_decision_sha256="2" * 64,
        modeling_decision_ref=request.modeling_decision_ref.ref_id,
        modeling_decision_version=1,
        modeling_decision_sha256="3" * 64,
        parameter_decision_set_refs=tuple(
            ref.ref_id for ref in request.parameter_decision_set_refs
        ),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=("4" * 64,),
        task_graph_ref="task-graph.fixture",
        task_center_admission_ref="admission.fixture",
        state_center_snapshot_ref="snapshot.fixture",
        state_center_snapshot_sha256="5" * 64,
    )
    manifest = issue_decision_bound_input_manifest(
        engine_family=EngineFamily.MD,
        candidate_ref=request.input_candidate_ref.ref_id,
        decision_context=context,
        files=[
            compiled_input_file_binding(
                relative_path="md-protocol.json",
                role="md_compiled_protocol",
                content=b"{}",
            )
        ],
    )
    bound_request = request.model_copy(
        update={
            "input_candidate_sha256": manifest.candidate_sha256,
            "compiled_input_manifest": manifest,
            field_name: missing_value,
        }
    )

    decision = core.evaluate_final_input_approval(bound_request)

    assert decision.approved is False
    assert expected_blocker in decision.blockers


@pytest.mark.parametrize(
    ("field_name", "replacement", "expected_blocker"),
    [
        ("input_candidate_ref", None, "missing_input_candidate_ref"),
        ("input_candidate_sha256", None, "missing_input_candidate_sha256"),
        ("canonical_object_ref", None, "missing_canonical_object_ref"),
        ("coordinate_set_ref", None, "missing_coordinate_set_ref"),
        ("conversion_receipt_refs", [], "missing_conversion_receipt_refs"),
        ("unit_conversion_refs", [], "missing_unit_conversion_refs"),
        ("topology_descriptor_ref", None, "missing_topology_descriptor_ref"),
        ("topology_review_packet_ref", None, "missing_topology_review_packet_ref"),
        ("condition_set_ref", None, "missing_condition_set_ref"),
        ("reference_state_ref", None, "missing_reference_state_ref"),
        ("consistency_check_refs", [], "missing_consistency_check_refs"),
        ("method_profile_ref", None, "missing_method_profile_ref"),
        (
            "method_profile_engine_family",
            None,
            "missing_method_profile_engine_family",
        ),
        ("method_profile_sha256", None, "missing_method_profile_sha256"),
        (
            "calibrated_reference_evidence_ref",
            None,
            "missing_calibrated_reference_evidence_ref",
        ),
        (
            "research_decision_package_ref",
            None,
            "missing_research_decision_package_ref",
        ),
        ("method_decision_ref", None, "missing_method_decision_ref"),
        ("modeling_decision_ref", None, "missing_modeling_decision_ref"),
        (
            "parameter_decision_set_refs",
            [],
            "missing_parameter_decision_set_refs",
        ),
        ("structure_gates", [], "missing_structure_gates"),
    ],
)
def test_final_input_approval_blocks_each_missing_evidence_class(
    field_name: str,
    replacement: object,
    expected_blocker: str,
) -> None:
    request = _request().model_copy(update={field_name: replacement})

    decision = core.evaluate_final_input_approval(request)

    assert decision.approved is False
    assert expected_blocker in decision.blockers
    with pytest.raises(ValueError, match="not approved"):
        decision.ref()


def test_final_input_approval_rejects_wrong_ref_types_duplicate_refs_and_gate_failures() -> None:
    request = _request()
    wrong_type = request.model_copy(
        update={
            "canonical_object_ref": _ref(
                request.canonical_object_ref.ref_id,
                "artifact",
            )
        }
    )
    duplicate_parameter_ref = request.model_copy(
        update={
            "parameter_decision_set_refs": [
                request.parameter_decision_set_refs[0],
                request.parameter_decision_set_refs[0],
            ]
        }
    )
    blocked_gate = request.structure_gates[0].model_copy(
        update={
            "status": GateStatus.BLOCKED,
            "blockers": ["topology_review_required"],
        }
    )
    non_passing = request.model_copy(
        update={"structure_gates": [blocked_gate, *request.structure_gates[1:]]}
    )
    wrong_method_engine = request.model_copy(
        update={"method_profile_engine_family": EngineFamily.VASP}
    )

    wrong_type_decision = core.evaluate_final_input_approval(wrong_type)
    duplicate_decision = core.evaluate_final_input_approval(duplicate_parameter_ref)
    non_passing_decision = core.evaluate_final_input_approval(non_passing)
    wrong_method_engine_decision = core.evaluate_final_input_approval(
        wrong_method_engine
    )

    assert "canonical_object_ref_type_mismatch" in wrong_type_decision.blockers
    assert "duplicate_parameter_decision_set_refs" in duplicate_decision.blockers
    assert "structure_gate_not_passed:core.structure.topology.v1" in (
        non_passing_decision.blockers
    )
    assert "method_profile_engine_family_mismatch" in (
        wrong_method_engine_decision.blockers
    )


def test_final_input_approval_binds_gate_evidence_to_structure_and_method_digest() -> None:
    request = _request()
    topology_gate = request.structure_gates[0].model_copy(
        update={"evidence_refs": ["canonical.molecule.other"]}
    )
    method_gate = request.structure_gates[-1].model_copy(
        update={
            "evidence_refs": [
                f"method_profile:{request.method_profile_ref.ref_id}",
                f"method_profile_sha256:{'b' * 64}",
            ]
        }
    )
    mismatched = request.model_copy(
        update={
            "structure_gates": [
                topology_gate,
                *request.structure_gates[1:-1],
                method_gate,
            ]
        }
    )

    decision = core.evaluate_final_input_approval(mismatched)

    assert decision.approved is False
    assert "topology_gate_canonical_object_ref_mismatch" in decision.blockers
    assert "method_profile_gate_digest_mismatch" in decision.blockers


def test_final_input_approval_binds_method_gate_to_actual_engine_evidence() -> None:
    request = _request(engine_family=EngineFamily.VASP)
    method_gate = request.structure_gates[-1].model_copy(
        update={
            "evidence_refs": [
                f"method_profile:{request.method_profile_ref.ref_id}",
                "method_profile_engine_family:gaussian",
                f"method_profile_sha256:{request.method_profile_sha256}",
            ]
        }
    )
    relabeled = request.model_copy(
        update={"structure_gates": [*request.structure_gates[:-1], method_gate]}
    )

    decision = core.evaluate_final_input_approval(relabeled)

    assert decision.approved is False
    assert "method_profile_gate_engine_mismatch" in decision.blockers


def test_final_input_candidate_sha256_binds_ordered_related_models() -> None:
    candidate = _ref("candidate.md.protocol", "md_protocol_preview")
    system = _ref("candidate.md.system", "md_system_preview")

    digest = core.final_input_candidate_sha256(system, candidate)

    assert digest == core.final_input_candidate_sha256(system, candidate)
    assert digest != core.final_input_candidate_sha256(
        system.model_copy(update={"ref_id": "candidate.md.system.changed"}),
        candidate,
    )


def test_final_input_approval_ref_revalidates_nested_request_content() -> None:
    decision = core.evaluate_final_input_approval(_request())
    decision.request.structure_gates[0].evidence_refs.clear()

    with pytest.raises(ValueError):
        decision.ref()


def test_final_input_approval_consumer_revalidates_copies_and_candidate_identity() -> None:
    request = _request()
    decision = core.evaluate_final_input_approval(request)

    matching_gate = core.validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.GAUSSIAN,
        input_candidate_ref=request.input_candidate_ref,
        input_candidate_sha256=request.input_candidate_sha256,
    )
    wrong_engine_gate = core.validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.VASP,
        input_candidate_ref=request.input_candidate_ref,
        input_candidate_sha256=request.input_candidate_sha256,
    )
    wrong_candidate_gate = core.validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.GAUSSIAN,
        input_candidate_ref=_ref(
            "input.gaussian.other",
            "gaussian_input_preview",
        ),
        input_candidate_sha256=request.input_candidate_sha256,
    )
    wrong_content_gate = core.validate_final_input_approval_for_candidate(
        decision=decision,
        engine_family=EngineFamily.GAUSSIAN,
        input_candidate_ref=request.input_candidate_ref,
        input_candidate_sha256="d" * 64,
    )
    tampered = decision.model_copy(update={"execution_authorized": True})
    tampered_gate = core.validate_final_input_approval_for_candidate(
        decision=tampered,
        engine_family=EngineFamily.GAUSSIAN,
        input_candidate_ref=request.input_candidate_ref,
        input_candidate_sha256=request.input_candidate_sha256,
    )

    assert matching_gate.status == GateStatus.PASS
    assert wrong_engine_gate.status == GateStatus.FAIL
    assert "final_input_approval_engine_mismatch" in wrong_engine_gate.blockers
    assert wrong_candidate_gate.status == GateStatus.FAIL
    assert "final_input_approval_candidate_mismatch" in wrong_candidate_gate.blockers
    assert wrong_content_gate.status == GateStatus.FAIL
    assert "final_input_approval_candidate_content_mismatch" in (
        wrong_content_gate.blockers
    )
    assert tampered_gate.status == GateStatus.FAIL
    assert tampered_gate.blockers == ["invalid_final_input_approval_decision"]
