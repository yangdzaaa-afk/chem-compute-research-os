"""Tests for MD protocol materialization."""

import json
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    GateStatus,
    TopologyReviewPacket,
)
from chem_compute_core.final_input_approval import (
    FinalInputApprovalDecision,
    FinalInputApprovalRequest,
    evaluate_final_input_approval,
)
from chem_compute_md.protocol_compile import (
    MdBackendRunnerPackage,
    MdProtocolPreviewPackage,
    MdResourceEnvelope,
    MdTrajectoryExpectation,
)
from chem_compute_md.protocol_materialize import (
    MaterializedMdProtocolPackage,
    MaterializeMdProtocolRequest,
    materialize_md_protocol,
)
from chem_compute_md.system_prepare import MdSystemPreparationPreview
from pydantic import ValidationError

import chem_compute_core as core

FINAL_INPUT_APPROVAL_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "final_input_approval_complete_request.json"
)


def _minimal_system_preview() -> MdSystemPreparationPreview:
    """Create minimal system preview for testing."""
    return MdSystemPreparationPreview(
        preview_id="test-system-preview-001",
        request_id="test-system-request-001",
        system_ref="test-system-ref",
        canonical_object_ref="test-canonical-001",
        coordinate_set_ref="test-coord-set-001",
        research_decision_package_ref="test-decision-pkg-001",
        task_graph_ref="test-task-graph-001",
        task_family="MD-equilibration",
        method_profile_ref="test-method-profile-001",
        method_profile_sha256="a" * 64,
        method_profile_engine_family=EngineFamily.MD,
        force_field_ref="test-ff-amber99sb",
        topology_review_ref="test-topology-review-001",
        topology_asset_refs=["test-topology-001.top"],
        coordinate_asset_refs=["test-coord-001.gro"],
        system_asset_refs=["test-system-001.pdb"],
        solvent_model_ref="solvent-model.explicit-water",
        box_spec_ref="box-spec.cubic-periodic",
        constraint_profile_ref="constraint-profile.h-bonds",
        validation_receipt_refs=["receipt.topology-validation.pass"],
        planned_system_roles=["solvent", "solute"],
        topology_review_packet=TopologyReviewPacket(
            topology_review_packet_id="test-topology-review-001",
            system_ref=DomainRef(ref_id="test-system-ref", ref_type="scientific_system"),
            force_field_compatibility_status="compatible",
            force_field_coverage_status="complete",
            charge_balance_status="pass",
            parameterization_status="pass",
            human_review_required=False,
        ),
        system_asset_ready=True,
        blockers=[],
        warnings=[],
        side_effect_level="P0",
        evidence_level=EvidenceLevel.DRY_RUN,
    )


def _minimal_protocol_preview() -> MdProtocolPreviewPackage:
    """Create minimal protocol preview for testing."""
    resource_envelope = MdResourceEnvelope(
        runner_profile_ref="test-runner-profile-001",
        node_count=1,
        task_count=1,
        cpu_cores=4,
        gpu_count=0,
        walltime_minutes=60,
        stop_conditions=["walltime_exceeded", "manual_stop"],
    )

    trajectory_expectation = MdTrajectoryExpectation(
        artifact_role="trajectory",
        format_ref="xtc",
        sampling_ref="test-sampling-ref",
    )

    runner_package = MdBackendRunnerPackage(
        package_id="test-runner-package-001",
        protocol_preview_ref="test-protocol-preview-001",
        selected_backend="GROMACS",
        runner_profile_ref="test-runner-profile-001",
        resource_envelope=resource_envelope,
        trajectory_expectations=[trajectory_expectation],
        expected_artifact_roles=["trajectory", "topology", "coordinates"],
        stop_conditions=["walltime_exceeded", "manual_stop"],
        command_preview=["blocked: test preview"],
    )

    return MdProtocolPreviewPackage(
        protocol_preview_id="test-protocol-preview-001",
        request_id="test-protocol-request-001",
        system_preview_ref="test-system-preview-001",
        backend_preview_ref="test-backend-preview-001",
        research_decision_package_ref="test-decision-pkg-001",
        task_graph_ref="test-task-graph-001",
        task_family="MD-equilibration",
        selected_backend="GROMACS",
        backend_profile_ref="md.backend.gromacs.local.v1",
        force_field_ref="test-ff-amber99sb",
        ensemble="NVT",
        temperature_k=300.0,
        timestep_fs=2.0,
        duration_ps=100.0,
        resource_envelope=resource_envelope,
        trajectory_expectations=[trajectory_expectation],
        runner_package=runner_package,
        materialization_preview_ready=True,
        blockers=[],
    )


def _minimal_approval_decision(
    system_preview: MdSystemPreparationPreview,
    protocol_preview: MdProtocolPreviewPackage,
) -> FinalInputApprovalDecision:
    """Create minimal approval decision for testing using fixture."""
    payload = json.loads(FINAL_INPUT_APPROVAL_FIXTURE_PATH.read_text(encoding="utf-8"))
    old_canonical_ref = payload["canonical_object_ref"]["ref_id"]
    payload["engine_family"] = "md"
    payload["input_candidate_ref"] = {
        "ref_id": protocol_preview.protocol_preview_id,
        "ref_type": "md_protocol_preview",
    }
    payload["input_candidate_sha256"] = core.final_input_candidate_sha256(
        system_preview,
        protocol_preview,
    )
    payload["canonical_object_ref"] = {
        "ref_id": system_preview.canonical_object_ref,
        "ref_type": "canonical_structure",
    }
    old_coordinate_ref = payload["coordinate_set_ref"]["ref_id"]
    payload["coordinate_set_ref"] = {
        "ref_id": system_preview.coordinate_set_ref,
        "ref_type": "coordinate_set",
    }
    payload["research_decision_package_ref"]["ref_id"] = (
        protocol_preview.research_decision_package_ref
    )
    payload["method_profile_ref"]["ref_id"] = system_preview.method_profile_ref
    payload["method_profile_engine_family"] = system_preview.method_profile_engine_family.value
    payload["method_profile_sha256"] = system_preview.method_profile_sha256
    for gate in payload["structure_gates"]:
        gate["evidence_refs"] = [
            system_preview.canonical_object_ref
            if ref == old_canonical_ref
            else system_preview.coordinate_set_ref
            if ref == old_coordinate_ref
            else ref
            for ref in gate["evidence_refs"]
        ]
    payload["structure_gates"][-1]["evidence_refs"] = [
        f"method_profile:{system_preview.method_profile_ref}",
        f"method_profile_engine_family:{system_preview.method_profile_engine_family.value}",
        f"method_profile_sha256:{system_preview.method_profile_sha256}",
    ]
    approval_request = FinalInputApprovalRequest.model_validate(payload)
    return evaluate_final_input_approval(approval_request)


def test_materialized_protocol_minimal():
    """Test materialized protocol package with minimal valid data."""
    package = MaterializedMdProtocolPackage(
        materialized_protocol_id="test-materialized-001",
        protocol_preview_ref="test-protocol-preview-001",
        system_preview_ref="test-system-preview-001",
        research_decision_package_ref="test-decision-pkg-001",
        task_graph_ref="test-task-graph-001",
        final_input_approval_ref="test-approval-001",
        topology_ref="test-topology-001.top",
        parameter_ref="test-ff-amber99sb",
        coordinate_ref="test-coord-set-001",
        force_field_ref="test-ff-amber99sb",
        ensemble="NVT",
        temperature_k=300.0,
        timestep_fs=2.0,
        duration_ps=100.0,
        sampling_strategy_ref="uniform-sampling-v1",
        equilibration_steps=5000,
        production_steps=50000,
        output_interval_steps=1000,
        selected_backend="GROMACS",
        runner_profile_ref="test-runner-profile-001",
        resource_envelope=MdResourceEnvelope(
            runner_profile_ref="test-runner-profile-001",
            node_count=1,
            task_count=1,
            cpu_cores=4,
            gpu_count=0,
            walltime_minutes=60,
            stop_conditions=["walltime_exceeded"],
        ),
        trajectory_expectations=(
            MdTrajectoryExpectation(
                artifact_role="trajectory",
                format_ref="xtc",
                sampling_ref="test-sampling-ref",
            ),
        ),
        approval_gate_refs=("final_input_approval.test-approval-001",),
    )

    assert package.materialized_protocol_id == "test-materialized-001"
    assert package.materialization_approved is True
    assert package.execution_gated is True
    assert package.requires_compute_authorization is True
    assert package.runner_bypass_blocked is True


def test_materialized_protocol_rejects_missing_topology_ref():
    """Test that materialized protocol rejects missing topology ref."""
    with pytest.raises(ValueError, match="topology_ref"):
        MaterializedMdProtocolPackage(
            materialized_protocol_id="test-materialized-001",
            protocol_preview_ref="test-protocol-preview-001",
            system_preview_ref="test-system-preview-001",
            research_decision_package_ref="test-decision-pkg-001",
            task_graph_ref="test-task-graph-001",
            final_input_approval_ref="test-approval-001",
            topology_ref="",  # Empty topology ref
            parameter_ref="test-ff-amber99sb",
            coordinate_ref="test-coord-set-001",
            force_field_ref="test-ff-amber99sb",
            ensemble="NVT",
            temperature_k=300.0,
            timestep_fs=2.0,
            duration_ps=100.0,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
            selected_backend="GROMACS",
            runner_profile_ref="test-runner-profile-001",
            resource_envelope=MdResourceEnvelope(
                runner_profile_ref="test-runner-profile-001",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=60,
                stop_conditions=["walltime_exceeded"],
            ),
            trajectory_expectations=(
                MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="xtc",
                    sampling_ref="test-sampling-ref",
                ),
            ),
            approval_gate_refs=("final_input_approval.test-approval-001",),
        )


def test_materialized_protocol_rejects_missing_sampling_strategy():
    """Test that materialized protocol rejects missing sampling strategy ref."""
    with pytest.raises(ValueError, match="sampling_strategy_ref"):
        MaterializedMdProtocolPackage(
            materialized_protocol_id="test-materialized-001",
            protocol_preview_ref="test-protocol-preview-001",
            system_preview_ref="test-system-preview-001",
            research_decision_package_ref="test-decision-pkg-001",
            task_graph_ref="test-task-graph-001",
            final_input_approval_ref="test-approval-001",
            topology_ref="test-topology-001.top",
            parameter_ref="test-ff-amber99sb",
            coordinate_ref="test-coord-set-001",
            force_field_ref="test-ff-amber99sb",
            ensemble="NVT",
            temperature_k=300.0,
            timestep_fs=2.0,
            duration_ps=100.0,
            sampling_strategy_ref="",  # Empty sampling strategy ref
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
            selected_backend="GROMACS",
            runner_profile_ref="test-runner-profile-001",
            resource_envelope=MdResourceEnvelope(
                runner_profile_ref="test-runner-profile-001",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=60,
                stop_conditions=["walltime_exceeded"],
            ),
            trajectory_expectations=(
                MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="xtc",
                    sampling_ref="test-sampling-ref",
                ),
            ),
            approval_gate_refs=("final_input_approval.test-approval-001",),
        )


def test_materialized_protocol_enforces_execution_gated():
    """Test that materialized protocol must keep execution_gated=True."""
    with pytest.raises(ValidationError, match="execution_gated"):
        MaterializedMdProtocolPackage(
            materialized_protocol_id="test-materialized-001",
            protocol_preview_ref="test-protocol-preview-001",
            system_preview_ref="test-system-preview-001",
            research_decision_package_ref="test-decision-pkg-001",
            task_graph_ref="test-task-graph-001",
            final_input_approval_ref="test-approval-001",
            topology_ref="test-topology-001.top",
            parameter_ref="test-ff-amber99sb",
            coordinate_ref="test-coord-set-001",
            force_field_ref="test-ff-amber99sb",
            ensemble="NVT",
            temperature_k=300.0,
            timestep_fs=2.0,
            duration_ps=100.0,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
            selected_backend="GROMACS",
            runner_profile_ref="test-runner-profile-001",
            resource_envelope=MdResourceEnvelope(
                runner_profile_ref="test-runner-profile-001",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=60,
                stop_conditions=["walltime_exceeded"],
            ),
            trajectory_expectations=(
                MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="xtc",
                    sampling_ref="test-sampling-ref",
                ),
            ),
            approval_gate_refs=("final_input_approval.test-approval-001",),
            execution_gated=False,  # Invalid: must be True
        )


def test_materialized_protocol_enforces_runner_bypass_blocked():
    """Test that materialized protocol must block direct runner bypass."""
    with pytest.raises(ValidationError, match="direct runner bypass"):
        MaterializedMdProtocolPackage(
            materialized_protocol_id="test-materialized-001",
            protocol_preview_ref="test-protocol-preview-001",
            system_preview_ref="test-system-preview-001",
            research_decision_package_ref="test-decision-pkg-001",
            task_graph_ref="test-task-graph-001",
            final_input_approval_ref="test-approval-001",
            topology_ref="test-topology-001.top",
            parameter_ref="test-ff-amber99sb",
            coordinate_ref="test-coord-set-001",
            force_field_ref="test-ff-amber99sb",
            ensemble="NVT",
            temperature_k=300.0,
            timestep_fs=2.0,
            duration_ps=100.0,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
            selected_backend="GROMACS",
            runner_profile_ref="test-runner-profile-001",
            resource_envelope=MdResourceEnvelope(
                runner_profile_ref="test-runner-profile-001",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=60,
                stop_conditions=["walltime_exceeded"],
            ),
            trajectory_expectations=(
                MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="xtc",
                    sampling_ref="test-sampling-ref",
                ),
            ),
            approval_gate_refs=("final_input_approval.test-approval-001",),
            runner_bypass_blocked=False,  # Invalid: must be True
        )


def test_materialized_protocol_validates_sampling_parameters():
    """Test that materialized protocol validates sampling parameters."""
    with pytest.raises(ValueError, match="output_interval_steps cannot exceed production_steps"):
        MaterializedMdProtocolPackage(
            materialized_protocol_id="test-materialized-001",
            protocol_preview_ref="test-protocol-preview-001",
            system_preview_ref="test-system-preview-001",
            research_decision_package_ref="test-decision-pkg-001",
            task_graph_ref="test-task-graph-001",
            final_input_approval_ref="test-approval-001",
            topology_ref="test-topology-001.top",
            parameter_ref="test-ff-amber99sb",
            coordinate_ref="test-coord-set-001",
            force_field_ref="test-ff-amber99sb",
            ensemble="NVT",
            temperature_k=300.0,
            timestep_fs=2.0,
            duration_ps=100.0,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=60000,  # Exceeds production_steps
            selected_backend="GROMACS",
            runner_profile_ref="test-runner-profile-001",
            resource_envelope=MdResourceEnvelope(
                runner_profile_ref="test-runner-profile-001",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=60,
                stop_conditions=["walltime_exceeded"],
            ),
            trajectory_expectations=(
                MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="xtc",
                    sampling_ref="test-sampling-ref",
                ),
            ),
            approval_gate_refs=("final_input_approval.test-approval-001",),
        )


def test_materialize_request_minimal():
    """Test materialize request with minimal valid data."""
    system_preview = _minimal_system_preview()
    protocol_preview = _minimal_protocol_preview()
    approval_decision = _minimal_approval_decision(system_preview, protocol_preview)

    request = MaterializeMdProtocolRequest(
        request_id="test-materialize-request-001",
        protocol_preview=protocol_preview,
        system_preview=system_preview,
        final_input_approval_decision=approval_decision,
        sampling_strategy_ref="uniform-sampling-v1",
        equilibration_steps=5000,
        production_steps=50000,
        output_interval_steps=1000,
    )

    assert request.request_id == "test-materialize-request-001"
    assert request.sampling_strategy_ref == "uniform-sampling-v1"
    assert request.equilibration_steps == 5000
    assert request.production_steps == 50000


def test_materialize_request_rejects_unready_preview():
    """Test that materialize request rejects unready preview."""
    system_preview = _minimal_system_preview()
    protocol_preview = _minimal_protocol_preview()
    protocol_preview.materialization_preview_ready = False
    approval_decision = _minimal_approval_decision(system_preview, protocol_preview)

    with pytest.raises(
        ValidationError,
        match="materialization_preview_ready",
    ):
        MaterializeMdProtocolRequest(
            request_id="test-materialize-request-001",
            protocol_preview=protocol_preview,
            system_preview=system_preview,
            final_input_approval_decision=approval_decision,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
        )


def test_materialize_request_rejects_blocked_preview():
    """Test that materialize request rejects blocked preview."""
    system_preview = _minimal_system_preview()
    protocol_preview = _minimal_protocol_preview()
    protocol_preview.blockers = ["test_blocker"]
    approval_decision = _minimal_approval_decision(system_preview, protocol_preview)

    with pytest.raises(
        ValidationError,
        match="blocked MD protocols cannot be marked materialization preview ready",
    ):
        MaterializeMdProtocolRequest(
            request_id="test-materialize-request-001",
            protocol_preview=protocol_preview,
            system_preview=system_preview,
            final_input_approval_decision=approval_decision,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
        )


def test_materialize_request_rejects_unapproved_decision():
    """Test that materialize request rejects unapproved decision."""
    from chem_compute_core.contracts import GateResult, Severity

    system_preview = _minimal_system_preview()
    protocol_preview = _minimal_protocol_preview()

    # Create an unapproved decision by omitting required source_refs
    approval_request = FinalInputApprovalRequest(
        request_id="test-approval-request-blocked-001",
        engine_family=EngineFamily.MD,
        input_candidate_ref=DomainRef(
            ref_id="test-protocol-preview-001",
            ref_type="md_protocol_preview",
        ),
        input_candidate_sha256="b" * 64,
        research_decision_package_ref=DomainRef(
            ref_id="test-decision-pkg-001",
            ref_type="research_decision_package",
        ),
        canonical_object_ref=DomainRef(
            ref_id="test-canonical-001",
            ref_type="canonical_structure",
        ),
        coordinate_set_ref=DomainRef(
            ref_id="test-coord-set-001",
            ref_type="coordinate_set",
        ),
        method_profile_ref=DomainRef(
            ref_id="test-method-profile-001",
            ref_type="method_profile",
        ),
        method_profile_sha256="a" * 64,
        method_profile_engine_family=EngineFamily.MD,
        structure_gates=[
            GateResult(
                gate_id="core.structure.topology.v1",
                status=GateStatus.PASS,
                severity=Severity.INFO,
                message="Structure topology validation passed.",
                evidence_refs=["test-topology-001"],
                blockers=[],
                recommendations=[],
                metrics={},
            ),
            GateResult(
                gate_id="core.structure.units.v1",
                status=GateStatus.PASS,
                severity=Severity.INFO,
                message="Structure coordinate units validation passed.",
                evidence_refs=["test-coord-set-001"],
                blockers=[],
                recommendations=[],
                metrics={},
            ),
            GateResult(
                gate_id="core.structure.reference_state.v1",
                status=GateStatus.PASS,
                severity=Severity.INFO,
                message="Reference state validation passed.",
                evidence_refs=["test-reference-001"],
                blockers=[],
                recommendations=[],
                metrics={},
            ),
            GateResult(
                gate_id="core.structure.method_profile.v1",
                status=GateStatus.PASS,
                severity=Severity.INFO,
                message="Method profile integrity validation passed.",
                evidence_refs=["test-method-profile-001"],
                blockers=[],
                recommendations=[],
                metrics={},
            ),
        ],
        source_refs=[],  # Empty source_refs will cause approval to fail
    )
    # This will create a decision with approved=False due to missing source_refs
    unapproved_decision = evaluate_final_input_approval(approval_request)

    with pytest.raises(
        ValidationError,
        match="approved",
    ):
        MaterializeMdProtocolRequest(
            request_id="test-materialize-request-001",
            protocol_preview=protocol_preview,
            system_preview=system_preview,
            final_input_approval_decision=unapproved_decision,
            sampling_strategy_ref="uniform-sampling-v1",
            equilibration_steps=5000,
            production_steps=50000,
            output_interval_steps=1000,
        )


def test_materialize_md_protocol():
    """Test materialize_md_protocol function."""
    system_preview = _minimal_system_preview()
    protocol_preview = _minimal_protocol_preview()
    approval_decision = _minimal_approval_decision(system_preview, protocol_preview)

    request = MaterializeMdProtocolRequest(
        request_id="test-materialize-request-001",
        protocol_preview=protocol_preview,
        system_preview=system_preview,
        final_input_approval_decision=approval_decision,
        sampling_strategy_ref="uniform-sampling-v1",
        equilibration_steps=5000,
        production_steps=50000,
        output_interval_steps=1000,
        analysis_targets=["rmsd", "rg"],
        source_refs=["source-ref-001"],
    )

    materialized = materialize_md_protocol(request)

    assert materialized.materialized_protocol_id == "test-materialize-request-001.materialized"
    assert materialized.protocol_preview_ref == "test-protocol-preview-001"
    assert materialized.system_preview_ref == "test-system-preview-001"
    assert materialized.final_input_approval_ref == approval_decision.approval_id
    assert materialized.topology_ref == "test-topology-001.top"
    assert materialized.parameter_ref == "test-ff-amber99sb"
    assert materialized.coordinate_ref == "test-coord-set-001"
    assert materialized.force_field_ref == "test-ff-amber99sb"
    assert materialized.ensemble == "NVT"
    assert materialized.temperature_k == 300.0
    assert materialized.timestep_fs == 2.0
    assert materialized.duration_ps == 100.0
    assert materialized.sampling_strategy_ref == "uniform-sampling-v1"
    assert materialized.equilibration_steps == 5000
    assert materialized.production_steps == 50000
    assert materialized.output_interval_steps == 1000
    assert materialized.selected_backend == "GROMACS"
    assert materialized.analysis_targets == ("rmsd", "rg")
    assert materialized.source_refs == ("source-ref-001",)
    assert len(materialized.approval_gate_refs) > 0
    assert materialized.materialization_approved is True
    assert materialized.execution_gated is True
    assert materialized.requires_compute_authorization is True
    assert materialized.runner_bypass_blocked is True


def test_materialize_md_protocol_round_trip():
    """Test round-trip serialization of materialized protocol."""
    system_preview = _minimal_system_preview()
    protocol_preview = _minimal_protocol_preview()
    approval_decision = _minimal_approval_decision(system_preview, protocol_preview)

    request = MaterializeMdProtocolRequest(
        request_id="test-materialize-request-001",
        protocol_preview=protocol_preview,
        system_preview=system_preview,
        final_input_approval_decision=approval_decision,
        sampling_strategy_ref="uniform-sampling-v1",
        equilibration_steps=5000,
        production_steps=50000,
        output_interval_steps=1000,
    )

    materialized = materialize_md_protocol(request)

    # Round-trip through dict
    materialized_dict = materialized.model_dump(mode="python")
    materialized_restored = MaterializedMdProtocolPackage.model_validate(materialized_dict)

    assert materialized_restored.materialized_protocol_id == materialized.materialized_protocol_id
    assert materialized_restored.topology_ref == materialized.topology_ref
    assert materialized_restored.sampling_strategy_ref == materialized.sampling_strategy_ref
    assert materialized_restored.execution_gated is True
    assert materialized_restored.runner_bypass_blocked is True
