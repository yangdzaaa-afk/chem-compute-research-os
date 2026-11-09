from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    FailureRecord,
    GateStatus,
    RunHandle,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    ScientificSystem,
    SystemKind,
    TopologyReviewPacket,
    scientific_decision_content_sha256,
)
from chem_compute_core.file_output import PinnedOutputDirectory

import chem_compute_core as core
import chem_compute_md as md

BACKEND_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "md"
    / "diffusion_backend_preview_request.json"
)
METRICS_FIXTURE_PATH = Path(__file__).parent / "fixtures" / "md_diffusion_metrics.json"
FINAL_INPUT_APPROVAL_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "final_input_approval_complete_request.json"
)


def _backend_fixture_payload() -> dict[str, Any]:
    return json.loads(BACKEND_FIXTURE_PATH.read_text(encoding="utf-8"))


def _metrics_fixture_payload() -> dict[str, Any]:
    return json.loads(METRICS_FIXTURE_PATH.read_text(encoding="utf-8"))


def _backend_preview() -> md.MdBackendPreview:
    return md.preview_md_backend(
        md.MdBackendPreviewRequest.model_validate(_backend_fixture_payload())
    )


def _scientific_system() -> ScientificSystem:
    return ScientificSystem(
        system_id="system.md.li-electrolyte.fixture",
        kind=SystemKind.OTHER,
        composition="LiPF6 in EC/DMC",
        structure_ref=DomainRef(
            ref_id="canonical-structure.md.li-electrolyte.fixture",
            ref_type="canonical_structure",
        ),
        metadata={
            "components": ["Li+", "PF6-", "EC", "DMC"],
            "box": "periodic_solution_fixture",
        },
    )


def _topology_review() -> TopologyReviewPacket:
    return TopologyReviewPacket(
        topology_review_packet_id="topology-review.md.diffusion.fixture",
        system_ref=_scientific_system().ref(),
        charge_balance_status=GateStatus.PASS,
        parameterization_status=GateStatus.PASS,
        human_review_required=False,
        metadata={
            "force_field_ref": "forcefield.md.opls.fixture",
            "compatible_force_field_refs": ["forcefield.md.opls.fixture"],
            "water_model": "none",
        },
    )


def _system_preparation_request(**overrides: Any) -> md.MdSystemPreparationRequest:
    backend_preview = _backend_preview()
    payload: dict[str, Any] = {
        "request_id": "md-system.diffusion.fixture",
        "research_decision_package_ref": backend_preview.research_decision_package_ref,
        "task_graph_ref": backend_preview.task_graph_ref,
        "task_node_ref": "node.md.system.fixture",
        "task_family_decision": "diffusion",
        "method_profile_ref": "md.method.profile.v1",
        "method_profile_sha256": "a" * 64,
        "scientific_system": _scientific_system(),
        "coordinate_set_ref": DomainRef(
            ref_id="coordinates.md.li-electrolyte.fixture",
            ref_type="coordinate_set",
        ),
        "topology_review_packet": _topology_review(),
        "force_field_ref": "forcefield.md.opls.fixture",
        "topology_asset_refs": ["artifact.fixture.md.system.top"],
        "coordinate_asset_refs": ["artifact.fixture.md.system.pdb"],
        "system_asset_refs": [
            "artifact.fixture.md.system.pdb",
            "artifact.fixture.md.system.top",
        ],
        "solvent_model_ref": "solvent-model.md.none.fixture",
        "box_spec_ref": "box-spec.md.periodic-solution.fixture",
        "constraint_profile_ref": "constraint-profile.md.h-bonds.fixture",
        "validation_receipt_refs": ["receipt.fixture.md.topology-review.pass"],
        "analysis_target": "Li+",
        "source_refs": ["DESIGN-DOC-0065", "PLAN-B010"],
    }
    payload.update(overrides)
    return md.MdSystemPreparationRequest(**payload)


def _system_preview() -> md.MdSystemPreparationPreview:
    return md.prepare_md_system_preview(_system_preparation_request())


def _resolved_decision_binding(**fields: Any) -> ScientificDecisionBinding:
    fields["content_sha256"] = scientific_decision_content_sha256(
        fields["decision_kind"],
        fields["decision_ref"],
        fields["version"],
        fields["payload"],
    )
    return ScientificDecisionBinding(**fields)


def _decision_context(
    *,
    force_field_ref: str = "forcefield.md.opls.fixture",
    method_profile_ref: str = "md.method.profile.v1",
    modeling_force_field_ref: str = "forcefield.md.opls.fixture",
    modeling_topology_ref: str = "artifact.fixture.md.system.top",
    modeling_ensemble: str = "NVT",
    parameter_values_overrides: dict[str, object] | None = None,
) -> ScientificDecisionContext:
    parameter_values: dict[str, object] = {
        "parameter.md.force_field": force_field_ref,
        "parameter.md.backend": "md.backend.openmm.local.v1",
        "parameter.md.temperature": {"value": 298.15, "unit": "K"},
        "parameter.md.timestep": {"value": 2.0, "unit": "fs"},
        "parameter.md.thermostat": "md.thermostat.langevin.v1",
        "parameter.md.equilibration_length": {"value": 10.0, "unit": "ps"},
        "parameter.md.production_length": {"value": 50.0, "unit": "ps"},
        "parameter.md.trajectory_stride_steps": 100,
    }
    parameter_values.update(parameter_values_overrides or {})
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=_resolved_decision_binding(
            decision_kind="research_decision_package",
            decision_ref="research-decision.md.fixture",
            version=1,
            content_sha256="a" * 64,
            payload={
                "research_decision_package_id": "research-decision.md.fixture",
                "method_decision_ref": "method-decision.md.fixture",
                "modeling_decision_ref": "modeling-decision.md.fixture",
                "parameter_decision_set_refs": ["parameter-decision-set.md.fixture"],
            },
        ),
        method_decision=_resolved_decision_binding(
            decision_kind="method_decision",
            decision_ref="method-decision.md.fixture",
            version=1,
            content_sha256="b" * 64,
            payload={
                "method_decision_id": "method-decision.md.fixture",
                "selected_workflow_ref": "workflow.md.diffusion.fixture",
                "method_profile_ref": method_profile_ref,
            },
        ),
        modeling_decision=_resolved_decision_binding(
            decision_kind="modeling_decision",
            decision_ref="modeling-decision.md.fixture",
            version=1,
            content_sha256="c" * 64,
            payload={
                "modeling_decision_id": "modeling-decision.md.fixture",
                "selected_workflow_ref": "workflow.md.diffusion.fixture",
                "md_system_model": {
                    "topology_ref": modeling_topology_ref,
                    "force_field_ref": modeling_force_field_ref,
                    "ensemble": modeling_ensemble,
                },
            },
        ),
        parameter_decision_sets=(
            _resolved_decision_binding(
                decision_kind="parameter_decision_set",
                decision_ref="parameter-decision-set.md.fixture",
                version=1,
                content_sha256="d" * 64,
                payload={
                    "parameter_decision_set_id": "parameter-decision-set.md.fixture",
                    "selected_workflow_ref": "workflow.md.diffusion.fixture",
                    "domain": "md",
                    "parameter_values": parameter_values,
                },
            ),
        ),
    )
    return ScientificDecisionContext(
        research_decision_package_ref="research-decision.md.fixture",
        research_decision_package_version=1,
        research_decision_package_sha256=consumption.research_decision_package.content_sha256,
        method_decision_ref="method-decision.md.fixture",
        method_decision_version=1,
        method_decision_sha256=consumption.method_decision.content_sha256,
        modeling_decision_ref="modeling-decision.md.fixture",
        modeling_decision_version=1,
        modeling_decision_sha256=consumption.modeling_decision.content_sha256,
        parameter_decision_set_refs=("parameter-decision-set.md.fixture",),
        parameter_decision_set_versions=(1,),
        parameter_decision_set_sha256=tuple(
            item.content_sha256 for item in consumption.parameter_decision_sets
        ),
        task_graph_ref="task-graph.md.fixture",
        task_center_admission_ref="admission.md.fixture",
        state_center_snapshot_ref="research_task_authority:admission.md.fixture:r1",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
    )


def _protocol_preview() -> md.MdProtocolPreviewPackage:
    return md.compile_md_protocol_preview(
        md.MdProtocolPreviewRequest(
            request_id="md-protocol.diffusion.fixture",
            system_preparation_preview=_system_preview(),
            backend_preview=_backend_preview(),
            force_field_ref="forcefield.md.opls.fixture",
            ensemble="NVT",
            temperature_k=298.15,
            timestep_fs=2.0,
            duration_ps=50.0,
            resource_envelope=md.MdResourceEnvelope(
                runner_profile_ref="runner.md.openmm.local.v1",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=30,
                stop_conditions=[
                    "walltime_limit",
                    "nan_energy",
                    "trajectory_write_failure",
                ],
            ),
            trajectory_expectations=[
                md.MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="dcd",
                    sampling_ref="sampling.md.diffusion.fixture",
                ),
                md.MdTrajectoryExpectation(
                    artifact_role="energy_log",
                    format_ref="state-data",
                    sampling_ref="sampling.md.energy.fixture",
                ),
            ],
            analysis_targets=["msd_li"],
            source_refs=["DESIGN-DOC-0066", "PLAN-B010"],
        )
    )


def _protocol_preview_with_manifest(
    *,
    context: ScientificDecisionContext | None = None,
    backend_preview: md.MdBackendPreview | None = None,
    ensemble: str = "NVT",
    temperature_k: float = 298.15,
    pressure_bar: float | None = None,
    timestep_fs: float = 2.0,
    duration_ps: float = 50.0,
    thermostat_profile_ref: str | None = "md.thermostat.langevin.v1",
    barostat_profile_ref: str | None = None,
    equilibration_duration_ps: float | None = 10.0,
    trajectory_stride_steps: int | None = 100,
) -> tuple[md.MdSystemPreparationPreview, md.MdProtocolPreviewPackage]:
    context = context or _decision_context()
    system = md.prepare_md_system_preview(
        _system_preparation_request(
            method_decision_ref=context.method_decision_ref,
            modeling_decision_ref=context.modeling_decision_ref,
            parameter_decision_set_refs=list(context.parameter_decision_set_refs),
            decision_context=context,
        )
    )
    protocol = md.compile_md_protocol_preview(
        md.MdProtocolPreviewRequest(
            request_id="md-protocol.manifest.fixture",
            system_preparation_preview=system,
            backend_preview=backend_preview or _backend_preview(),
            force_field_ref="forcefield.md.opls.fixture",
            ensemble=ensemble,
            temperature_k=temperature_k,
            pressure_bar=pressure_bar,
            timestep_fs=timestep_fs,
            duration_ps=duration_ps,
            thermostat_profile_ref=thermostat_profile_ref,
            barostat_profile_ref=barostat_profile_ref,
            equilibration_duration_ps=equilibration_duration_ps,
            trajectory_stride_steps=trajectory_stride_steps,
            resource_envelope=md.MdResourceEnvelope(
                runner_profile_ref="runner.md.openmm.local.v1",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=30,
                stop_conditions=["walltime_limit"],
            ),
            trajectory_expectations=[
                md.MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="dcd",
                    sampling_ref="sampling.md.diffusion.fixture",
                )
            ],
            decision_context=context,
        )
    )
    return system, protocol


def _final_input_approval(
    system_preview: md.MdSystemPreparationPreview,
    protocol_preview: md.MdProtocolPreviewPackage,
) -> core.FinalInputApprovalDecision:
    payload = json.loads(FINAL_INPUT_APPROVAL_FIXTURE_PATH.read_text(encoding="utf-8"))
    old_canonical_ref = payload["canonical_object_ref"]["ref_id"]
    payload["engine_family"] = "md"
    payload["input_candidate_ref"] = {
        "ref_id": protocol_preview.protocol_preview_id,
        "ref_type": "md_protocol_preview",
    }
    if protocol_preview.decision_bound_input_manifest is not None:
        payload["input_candidate_sha256"] = (
            protocol_preview.decision_bound_input_manifest.candidate_sha256
        )
        payload["compiled_input_manifest"] = (
            protocol_preview.decision_bound_input_manifest.model_dump(mode="json")
        )
    else:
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
    payload["method_decision_ref"] = {
        "ref_id": "method-decision.md.fixture",
        "ref_type": "method_decision",
    }
    payload["modeling_decision_ref"] = {
        "ref_id": "modeling-decision.md.fixture",
        "ref_type": "modeling_decision",
    }
    payload["parameter_decision_set_refs"] = [
        {
            "ref_id": "parameter-decision-set.md.fixture",
            "ref_type": "parameter_decision_set",
        }
    ]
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
    request = core.FinalInputApprovalRequest.model_validate(payload)
    return core.evaluate_final_input_approval(request)


def test_md_system_preparation_preview_keeps_system_local_and_not_simulation_ready() -> None:
    preview = _system_preview()
    dumped = preview.model_dump(mode="json")

    assert isinstance(preview, md.MdSystemPreparationPreview)
    assert preview.preview_id == "md-system.diffusion.fixture.preview"
    assert preview.system_ref == "system.md.li-electrolyte.fixture"
    assert preview.task_family == "diffusion"
    assert preview.method_profile_ref == "md.method.profile.v1"
    assert preview.topology_asset_refs == ["artifact.fixture.md.system.top"]
    assert preview.coordinate_asset_refs == ["artifact.fixture.md.system.pdb"]
    assert preview.solvent_model_ref == "solvent-model.md.none.fixture"
    assert preview.box_spec_ref == "box-spec.md.periodic-solution.fixture"
    assert preview.constraint_profile_ref == "constraint-profile.md.h-bonds.fixture"
    assert preview.validation_receipt_refs == ["receipt.fixture.md.topology-review.pass"]
    assert preview.planned_system_roles == [
        "solution_system",
        "force_field_bound",
        "diffusion_analysis_target",
    ]
    assert preview.topology_complete is True
    assert preview.system_asset_ready is True
    assert preview.simulation_ready is False
    assert preview.writes_files is False
    assert preview.creates_run_directory is False
    assert preview.final_system_approved is False
    assert preview.rejected_remote_execution is True
    assert preview.evidence_level == "dry_run"
    assert preview.qualification_ceiling == "fixture_validated_only"
    assert "run_handle" not in dumped
    assert "scientific_conclusion" not in dumped
    assert "accepted_claim" not in dumped


def test_md_system_preparation_blocks_missing_topology_evidence() -> None:
    topology = TopologyReviewPacket(
        topology_review_packet_id="topology-review.md.missing-atoms.fixture",
        system_ref=_scientific_system().ref(),
        missing_atoms=["Li+"],
        charge_balance_status=GateStatus.PASS,
        parameterization_status=GateStatus.PASS,
        human_review_required=True,
        metadata={
            "force_field_ref": "forcefield.md.opls.fixture",
            "compatible_force_field_refs": ["forcefield.md.opls.fixture"],
        },
    )

    preview = md.prepare_md_system_preview(
        _system_preparation_request(topology_review_packet=topology)
    )

    assert preview.topology_complete is False
    assert preview.system_asset_ready is False
    assert "topology_missing_atoms" in preview.blockers
    assert "return_to_md_system_or_topology_review" in preview.next_actions


def test_md_system_preparation_rejects_force_field_mismatch() -> None:
    with pytest.raises(ValueError, match="force field"):
        _system_preparation_request(force_field_ref="forcefield.md.amber.fixture")


def test_md_system_preparation_rejects_unsafe_scientific_defaults() -> None:
    with pytest.raises(ValueError, match="solvent_model_ref"):
        _system_preparation_request(solvent_model_ref="auto")


def test_md_protocol_preflight_and_execution_preview_block_materialization_and_submit() -> None:
    protocol = _protocol_preview()
    preflight = md.evaluate_md_local_preflight(protocol)
    execution_preview = md.build_md_execution_preview(preflight)
    dumped = execution_preview.model_dump(mode="json")

    assert isinstance(protocol, md.MdProtocolPreviewPackage)
    assert protocol.protocol_preview_id == "md-protocol.diffusion.fixture.preview"
    assert protocol.selected_backend == "openmm"
    assert protocol.materialization_preview_ready is True
    assert protocol.authorized_materialization_ready is False
    assert protocol.execution_blocked is True
    assert protocol.writes_files is False
    assert protocol.creates_run_directory is False
    assert protocol.final_protocol_approved is False
    assert protocol.command_manifest == [
        "blocked: MD protocol preview for md-protocol.diffusion.fixture",
        "blocked: no materialization without final protocol approval",
        "blocked: no runner dispatch without real compute authorization",
    ]
    assert protocol.runner_package is not None
    assert protocol.runner_package.package_id == ("md-runner-package.md-protocol.diffusion.fixture")
    assert protocol.runner_package.selected_backend == "openmm"
    assert protocol.runner_package.resource_envelope.runner_profile_ref == (
        "runner.md.openmm.local.v1"
    )
    assert protocol.runner_package.resource_envelope.stop_conditions == [
        "walltime_limit",
        "nan_energy",
        "trajectory_write_failure",
    ]
    assert protocol.runner_package.trajectory_expectations[0].artifact_role == "trajectory"
    assert protocol.runner_package.trajectory_expectations[0].format_ref == "dcd"
    assert protocol.runner_package.expected_artifact_roles == [
        "topology",
        "coordinates",
        "protocol_manifest",
        "trajectory",
        "energy_log",
        "checkpoint",
        "metrics_summary",
    ]
    assert protocol.runner_package.runner_dispatch_permitted is False
    assert protocol.runner_package.scheduler_submit_permitted is False
    assert "selected openmm from candidate_backends" in protocol.backend_decision_reasons

    assert isinstance(preflight, md.MdLocalPreflightPackage)
    assert preflight.preflight_passed is False
    assert preflight.ready_for_authorization is False
    assert preflight.runner_dispatch_permitted is False
    assert preflight.filesystem_materialized is False
    assert preflight.final_protocol_approved is False
    assert [gate.status for gate in preflight.gates] == [
        GateStatus.PASS,
        GateStatus.PASS,
        GateStatus.BLOCKED,
        GateStatus.BLOCKED,
    ]
    assert "final_protocol_approval_required_before_materialization" in preflight.blockers
    assert "real_compute_authorization_required_before_submit" in preflight.blockers

    assert isinstance(execution_preview, md.MdExecutionPreview)
    assert execution_preview.scheduler_submit_permitted is False
    assert execution_preview.remote_mutation_permitted is False
    assert execution_preview.runner_dispatch_permitted is False
    assert execution_preview.rejected_remote_execution is True
    assert execution_preview.expected_artifact_roles == [
        "topology",
        "trajectory",
        "energy_log",
        "checkpoint",
        "metrics_summary",
    ]
    assert any("blocked" in item for item in execution_preview.command_preview)
    assert "external_id" not in dumped
    assert "run_handle" not in dumped


def test_md_protocol_preview_rejects_unsupported_backend_combination() -> None:
    unsupported_backend = md.preview_md_backend(
        md.MdBackendPreviewRequest(
            request_id="md-backend.unsupported.fixture",
            research_decision_package_ref="research-decision.md.fixture",
            task_graph_ref="task-graph.md.fixture",
            protocol_ref="protocol.diffusion.fixture",
            candidate_backends=["lammps"],
            required_features=["diffusion_analysis"],
        )
    )

    protocol = md.compile_md_protocol_preview(
        md.MdProtocolPreviewRequest(
            request_id="md-protocol.unsupported.fixture",
            system_preparation_preview=_system_preview(),
            backend_preview=unsupported_backend,
            force_field_ref="forcefield.md.opls.fixture",
            ensemble="NVT",
            temperature_k=298.15,
            timestep_fs=2.0,
            duration_ps=50.0,
            resource_envelope=md.MdResourceEnvelope(
                runner_profile_ref="runner.md.lammps.local.v1",
                node_count=1,
                task_count=1,
                cpu_cores=8,
                gpu_count=0,
                walltime_minutes=30,
                stop_conditions=["walltime_limit"],
            ),
            trajectory_expectations=[
                md.MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="dcd",
                    sampling_ref="sampling.md.diffusion.fixture",
                )
            ],
        )
    )

    assert protocol.materialization_preview_ready is False
    assert protocol.runner_package is None
    assert "required_features_not_supported:diffusion_analysis" in protocol.blockers
    assert "supported_backend_required" in protocol.blockers


def test_md_protocol_preview_rejects_unsupported_ensemble_for_backend() -> None:
    protocol = md.compile_md_protocol_preview(
        md.MdProtocolPreviewRequest(
            request_id="md-protocol.bad-ensemble.fixture",
            system_preparation_preview=_system_preview(),
            backend_preview=_backend_preview(),
            force_field_ref="forcefield.md.opls.fixture",
            ensemble="NPH",
            temperature_k=298.15,
            timestep_fs=2.0,
            duration_ps=50.0,
            resource_envelope=md.MdResourceEnvelope(
                runner_profile_ref="runner.md.openmm.local.v1",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=30,
                stop_conditions=["walltime_limit"],
            ),
            trajectory_expectations=[
                md.MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="dcd",
                    sampling_ref="sampling.md.diffusion.fixture",
                )
            ],
        )
    )

    assert protocol.materialization_preview_ready is False
    assert protocol.runner_package is None
    assert "unsupported_backend_ensemble" in protocol.blockers


def test_md_trajectory_analysis_and_recovery_stay_fixture_bound() -> None:
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.md.metrics.diffusion",
        uri=f"fixture://{METRICS_FIXTURE_PATH.name}",
        sha256="d" * 64,
        byte_size=METRICS_FIXTURE_PATH.stat().st_size,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.md.diffusion",
    )

    indexed = md.index_md_trajectory_fixture(
        task_id="task.md.diffusion.fixture",
        artifact=artifact,
        metrics_payload=_metrics_fixture_payload(),
    )
    analysis = md.analyze_md_diffusion_metrics(indexed.parsed_result)
    recovery = md.classify_md_failure(
        FailureRecord(
            run_id="run.fixture.md.diffusion",
            failure_type="sampling_insufficient",
            message="Fixture trajectory is too short for statistical diffusion claims.",
            evidence_refs=[indexed.trajectory_quality_gate.gate_id],
        )
    )

    assert isinstance(indexed, md.MdTrajectoryIndexPackage)
    assert indexed.trajectory_quality_gate.status == GateStatus.PASS
    assert indexed.parsed_result.data["frame_count"] == 120
    assert indexed.parsed_result.data["analysis_target"] == "Li+"
    assert indexed.parsed_result.data["unit_system"] == "md_fixture_units"
    assert indexed.parsed_result.data["unit_bindings"] == {
        "time_window_ps": "ps",
        "sampling_interval_ps": "ps",
        "msd_slope_nm2_per_ps": "nm^2/ps",
        "diffusion_coefficient_candidate_cm2_s": "cm^2/s",
        "energy_drift_kj_per_mol_per_ns": "kJ mol^-1 ns^-1",
        "frame_count": "count",
        "replicate_count": "count",
    }
    assert indexed.parsed_result.data["metric_evidence_refs"][
        "diffusion_coefficient_candidate_cm2_s"
    ] == ["artifact.fixture.md.metrics.diffusion"]
    assert indexed.parser_receipt.task_ref.ref_id == indexed.parsed_result.task_id
    assert indexed.canonical_execution_chain is None
    assert indexed.parser_receipt.parsed_result_ref.ref_type == "parsed_result"
    assert indexed.parser_receipt.claim_eligibility_ceiling.value == "engineering_validation"
    assert indexed.evidence_record.level == "parser_replay"
    assert indexed.evidence_record.metadata["unit_system"] == "md_fixture_units"
    assert (
        indexed.evidence_record.metadata["metric_unit_bindings"][
            "diffusion_coefficient_candidate_cm2_s"
        ]
        == "cm^2/s"
    )
    assert indexed.evidence_record.metadata["metric_evidence_refs"][
        "energy_drift_kj_per_mol_per_ns"
    ] == ["artifact.fixture.md.metrics.diffusion"]
    assert indexed.provenance_event.metadata["metric_keys"] == [
        "diffusion_coefficient_candidate_cm2_s",
        "energy_drift_kj_per_mol_per_ns",
        "frame_count",
        "msd_slope_nm2_per_ps",
        "replicate_count",
        "sampling_interval_ps",
        "time_window_ps",
    ]
    assert indexed.claim_eligibility_ceiling == "engineering_validation"
    assert indexed.rejected_scientific_claims == [
        "final_diffusion_coefficient",
        "transport_property_publication",
        "published_scientific_conclusion",
    ]

    assert analysis.summary["claim_eligibility_ceiling"] == "engineering_validation"
    assert analysis.summary["diffusion_coefficient_candidate_cm2_s"] == 2.1e-06
    assert analysis.summary["unit_bindings"]["diffusion_coefficient_candidate_cm2_s"] == "cm^2/s"
    assert analysis.summary["metric_evidence_refs"]["diffusion_coefficient_candidate_cm2_s"] == [
        "artifact.fixture.md.metrics.diffusion"
    ]
    assert analysis.gate_results[0].status == GateStatus.BLOCKED
    assert "authorized_real_compute_required" in analysis.gate_results[0].blockers
    assert "statistical_sampling_required" in analysis.gate_results[0].blockers
    assert "reference_state_required" in analysis.gate_results[0].blockers

    assert recovery.recoverable is True
    assert recovery.strategy == "md_recovery_review_required"
    assert recovery.gate_result is not None
    assert recovery.gate_result.status == GateStatus.BLOCKED
    assert "increase_sampling_or_replicates_after_authorization" in recovery.actions


@pytest.mark.parametrize("identity_source", ["run_handle", "context"])
@pytest.mark.parametrize("task_ref_type", ["calculation_task", "task", "domain_task_plan"])
def test_md_parser_qualification_preserves_canonical_execution_context(
    identity_source: str,
    task_ref_type: str,
) -> None:
    from chem_compute_core.contracts import CanonicalExecutionContext

    task_id = "task.md.diffusion.canonical-chain"
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=DomainRef(
            ref_id="rdp.md.diffusion.fixture", ref_type="research_decision_package"
        ),
        task_graph_ref=DomainRef(ref_id="graph.md.diffusion.fixture", ref_type="task_graph"),
        task_ref=DomainRef(ref_id=task_id, ref_type=task_ref_type),
        submission_request_ref=DomainRef(
            ref_id="submit.md.diffusion.fixture", ref_type="submission_request"
        ),
        run_ref=DomainRef(ref_id="run.md.diffusion.fixture", ref_type="run"),
    )
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.md.canonical-chain",
        uri=f"fixture://{METRICS_FIXTURE_PATH.name}",
        sha256="f" * 64,
        byte_size=METRICS_FIXTURE_PATH.stat().st_size,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.md.diffusion.fixture",
    )

    identity = (
        {
            "run_handle": RunHandle(
                run_id="run.md.diffusion.fixture",
                task_id=task_id,
                runner_profile_id="local.fake",
                canonical_execution_chain=context.bind_run(context.run_ref),
            )
        }
        if identity_source == "run_handle"
        else {"canonical_execution_context": context}
    )
    indexed = md.index_md_trajectory_fixture(
        task_id=task_id,
        artifact=artifact,
        metrics_payload=_metrics_fixture_payload(),
        **identity,
    )
    assert indexed.parser_receipt.canonical_execution_context == context
    assert indexed.qualification_result.canonical_execution_context == context
    assert indexed.parser_receipt.task_ref == context.task_ref
    assert indexed.qualification_result.task_ref == context.task_ref
    assert indexed.canonical_execution_chain is not None
    assert indexed.canonical_execution_chain.parser_receipt_ref == indexed.parser_receipt.ref()
    assert (
        indexed.canonical_execution_chain.qualification_result_ref
        == indexed.qualification_result.ref()
    )
    assert indexed.qualification_result.scientific_claims_permitted is False


def test_md_trajectory_index_blocks_unknown_unit_system() -> None:
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.md.metrics.bad-units",
        uri=f"fixture://{METRICS_FIXTURE_PATH.name}",
        sha256="e" * 64,
        byte_size=METRICS_FIXTURE_PATH.stat().st_size,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.md.diffusion",
    )
    payload = _metrics_fixture_payload() | {"unit_system": "unknown_units"}

    indexed = md.index_md_trajectory_fixture(
        task_id="task.md.diffusion.bad-units",
        artifact=artifact,
        metrics_payload=payload,
    )
    analysis = md.analyze_md_diffusion_metrics(indexed.parsed_result)

    assert indexed.trajectory_quality_gate.status == GateStatus.BLOCKED
    assert "unit_system_not_supported" in indexed.trajectory_quality_gate.blockers
    assert indexed.evidence_record.gate_statuses == [GateStatus.BLOCKED]
    assert "unit_validation_required" in analysis.gate_results[0].blockers


@pytest.mark.parametrize(
    "overrides,blocker",
    [
        ({"msd_slope_nm2_per_ps": float("nan")}, "metric_msd_slope_nm2_per_ps_invalid_or_nonfinite"),
        ({"diffusion_coefficient_candidate_cm2_s": float("inf")}, "metric_diffusion_coefficient_candidate_cm2_s_invalid_or_nonfinite"),
        ({"sampling_interval_ps": 0}, "metric_sampling_interval_ps_must_be_positive"),
        ({"sampling_interval_ps": -1.0}, "metric_sampling_interval_ps_must_be_positive"),
        ({"msd_slope_nm2_per_ps": -1.0}, "metric_msd_slope_nm2_per_ps_must_be_nonnegative"),
        ({"diffusion_coefficient_candidate_cm2_s": -1.0}, "metric_diffusion_coefficient_candidate_cm2_s_must_be_nonnegative"),
        ({"sampling_interval_ps": 10**1000}, "metric_sampling_interval_ps_invalid_or_nonfinite"),
        ({"frame_count": 2.5}, "trajectory_frames_missing"),
        ({"replicate_count": 1.5}, "trajectory_replicate_count_invalid"),
        ({"time_window_ps": [10.0, 5.0]}, "trajectory_time_window_not_increasing"),
        ({"time_window_ps": [0.0, float("nan")]}, "trajectory_time_window_invalid"),
    ],
)
def test_md_trajectory_index_blocks_invalid_frame_window_and_metric_values(overrides, blocker):
    payload = _metrics_fixture_payload() | overrides
    artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.md.metrics.invalid-values",
        uri=f"fixture://{METRICS_FIXTURE_PATH.name}",
        sha256="e" * 64,
        byte_size=METRICS_FIXTURE_PATH.stat().st_size,
        media_type="application/json",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="run.fixture.md.diffusion",
    )

    indexed = md.index_md_trajectory_fixture(
        task_id="task.md.diffusion.invalid-values",
        artifact=artifact,
        metrics_payload=payload,
    )

    assert indexed.trajectory_quality_gate.status == GateStatus.BLOCKED
    assert blocker in indexed.trajectory_quality_gate.blockers
    assert indexed.parser_receipt.status == GateStatus.BLOCKED
    assert indexed.qualification_result.scientific_claims_permitted is False
    metric_key = next(iter(overrides))
    assert metric_key not in indexed.parsed_result.data["unit_bindings"]
    assert metric_key not in indexed.parsed_result.data["metric_evidence_refs"]


def test_md_final_input_approval_consumes_only_bound_core_decisions() -> None:
    system_preview, protocol_preview = _protocol_preview_with_manifest()
    approval = _final_input_approval(system_preview, protocol_preview)

    accepted = md.validate_md_final_input_approval(
        system_preview,
        protocol_preview,
        approval,
    )
    missing_topology_gate = core.evaluate_final_input_approval(
        approval.request.model_copy(
            update={"structure_gates": approval.request.structure_gates[1:]}
        )
    )
    blocked = md.validate_md_final_input_approval(
        system_preview,
        protocol_preview,
        missing_topology_gate,
    )
    mismatched = md.validate_md_final_input_approval(
        system_preview,
        protocol_preview.model_copy(update={"protocol_preview_id": "md-protocol.other"}),
        approval,
    )
    changed_content = md.validate_md_final_input_approval(
        system_preview,
        protocol_preview.model_copy(update={"duration_ps": 100.0}),
        approval,
    )
    changed_system = md.validate_md_final_input_approval(
        system_preview.model_copy(update={"force_field_ref": "forcefield.md.other"}),
        protocol_preview,
        approval,
    )

    assert accepted.blockers == []
    assert accepted.status == GateStatus.PASS, accepted.blockers
    assert blocked.status == GateStatus.BLOCKED
    assert "missing_structure_gate:core.structure.topology.v1" in blocked.blockers
    assert mismatched.status == GateStatus.FAIL
    assert "invalid_md_input_candidate" in mismatched.blockers
    assert changed_content.status == GateStatus.FAIL
    assert "md_compiled_input_manifest_content_mismatch" in changed_content.blockers
    assert changed_system.status == GateStatus.FAIL
    assert "md_compiled_input_manifest_content_mismatch" in changed_system.blockers

    unbound_system = _system_preview()
    unbound_protocol = _protocol_preview()
    unbound_approval = _final_input_approval(unbound_system, unbound_protocol)
    unbound = md.validate_md_final_input_approval(
        unbound_system,
        unbound_protocol,
        unbound_approval,
    )
    assert unbound.status == GateStatus.FAIL
    assert "md_compiled_input_manifest_required" in unbound.blockers


def test_md_decision_bound_manifest_is_required_when_protocol_is_decision_bound() -> None:
    system_preview, protocol_preview = _protocol_preview_with_manifest()
    manifest = protocol_preview.decision_bound_input_manifest
    assert manifest is not None
    assert manifest.engine_family is EngineFamily.MD
    assert [item.relative_path for item in manifest.files] == ["md-protocol-preview.json"]

    approval = _final_input_approval(system_preview, protocol_preview)
    accepted = md.validate_md_final_input_approval(system_preview, protocol_preview, approval)
    assert accepted.status == GateStatus.PASS, accepted.blockers

    without_manifest = core.evaluate_final_input_approval(
        approval.request.model_copy(update={"compiled_input_manifest": None})
    )
    blocked = md.validate_md_final_input_approval(
        system_preview,
        protocol_preview,
        without_manifest,
    )
    assert blocked.status == GateStatus.FAIL
    assert "md_compiled_input_manifest_required" in blocked.blockers

    drifted_protocol = protocol_preview.model_copy(
        update={
            "decision_bound_input_manifest": manifest.model_copy(
                update={"candidate_ref": "md-protocol.other"}
            )
        }
    )
    drifted = md.validate_md_final_input_approval(system_preview, drifted_protocol, approval)
    assert drifted.status == GateStatus.FAIL
    assert "invalid_md_input_candidate" in drifted.blockers


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("selected_backend", "GROMACS"),
        ("backend_profile_ref", "md.backend.gromacs.local.v1"),
        ("ensemble", "NPT"),
        ("temperature_k", 300.0),
        ("pressure_bar", 2.0),
        ("timestep_fs", 1.0),
        ("duration_ps", 100.0),
        ("thermostat_profile_ref", "md.thermostat.other.v1"),
        ("barostat_profile_ref", "md.barostat.other.v1"),
        ("equilibration_duration_ps", 20.0),
        ("trajectory_stride_steps", 200),
    ],
)
def test_md_decision_bound_manifest_binds_protocol_parameter_bytes(
    field: str, value: object
) -> None:
    system_preview, protocol_preview = _protocol_preview_with_manifest()
    approval = _final_input_approval(system_preview, protocol_preview)
    tampered_protocol = protocol_preview.model_copy(update={field: value})

    receipt = md.validate_md_final_input_approval(
        system_preview,
        tampered_protocol,
        approval,
    )

    assert receipt.status == GateStatus.FAIL
    assert "md_compiled_input_manifest_content_mismatch" in receipt.blockers


def test_md_input_consumes_authoritative_force_field_parameter() -> None:
    with pytest.raises(ValueError, match="force_field_ref does not match authoritative"):
        _system_preparation_request(
            decision_context=_decision_context(force_field_ref="forcefield.md.other"),
            research_decision_package_ref="research-decision.md.fixture",
            task_graph_ref="task-graph.md.fixture",
            method_decision_ref="method-decision.md.fixture",
            modeling_decision_ref="modeling-decision.md.fixture",
            parameter_decision_set_refs=["parameter-decision-set.md.fixture"],
        )

    context = _decision_context()
    system = md.prepare_md_system_preview(
        _system_preparation_request(
            method_decision_ref=context.method_decision_ref,
            modeling_decision_ref=context.modeling_decision_ref,
            parameter_decision_set_refs=list(context.parameter_decision_set_refs),
            decision_context=context,
        )
    )
    with pytest.raises(ValueError, match="force_field_ref does not match the authoritative"):
        md.MdProtocolPreviewRequest(
            request_id="md-protocol.authority-drift.fixture",
            system_preparation_preview=system,
            backend_preview=_backend_preview(),
            force_field_ref="forcefield.md.other",
            ensemble="NVT",
            temperature_k=298.15,
            timestep_fs=2.0,
            duration_ps=50.0,
            thermostat_profile_ref="md.thermostat.langevin.v1",
            equilibration_duration_ps=10.0,
            trajectory_stride_steps=100,
            resource_envelope=md.MdResourceEnvelope(
                runner_profile_ref="runner.md.openmm.local.v1",
                node_count=1,
                task_count=1,
                cpu_cores=4,
                gpu_count=0,
                walltime_minutes=30,
                stop_conditions=["walltime_limit"],
            ),
            trajectory_expectations=[
                md.MdTrajectoryExpectation(
                    artifact_role="trajectory",
                    format_ref="dcd",
                    sampling_ref="sampling.md.diffusion.fixture",
                )
            ],
            decision_context=context,
        )


def _byte_materialization_request(
    tmp_path: Path,
    *,
    authorization: ComputeAuthorization | None = None,
    protocol_preview: md.MdProtocolPreviewPackage | None = None,
    authorized_workdir: Path | None = None,
) -> md.MdProtocolByteMaterializationRequest:
    system_preview, compiled_protocol = _protocol_preview_with_manifest()
    protocol_preview = protocol_preview or compiled_protocol
    workdir = tmp_path / "approved-md-input"
    workdir.mkdir()
    authorization = authorization or ComputeAuthorization(
        authorization_id="ticket.md.materialization.fixture",
        authorization_ticket_ref="ticket.md.materialization.fixture",
        approval_decision_ref="approval.md.materialization.fixture",
        operator="fixture-operator",
        purpose="write one approved MD protocol fixture",
        allowed_plugins=["md.default"],
        allowed_runner_profiles=[protocol_preview.resource_envelope.runner_profile_ref],
        max_walltime_minutes=60,
        max_nodes=1,
        max_cpus=4,
        max_gpus=0,
        max_storage_gb=1.0,
        allowed_commands=["md.input.materialize"],
        allowed_actions=["md.input.materialize"],
        side_effect_level="P1",
        target_environment="local",
        stop_conditions=["temporary pytest directory only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    return md.MdProtocolByteMaterializationRequest(
        materialization_id="md-materialization.fixture",
        protocol_preview=protocol_preview,
        system_preview=system_preview,
        final_input_approval_decision=_final_input_approval(
            system_preview,
            protocol_preview,
        ),
        authorization=authorization,
        workdir=workdir,
        authorized_workdir=authorized_workdir or workdir,
    )


def test_md_protocol_bytes_materialize_and_read_back_exactly(tmp_path: Path) -> None:
    request = _byte_materialization_request(tmp_path)

    receipt = md.materialize_md_protocol_bytes(request)
    payload = (request.workdir / "md-protocol-preview.json").read_bytes()

    assert payload == md.compiled_md_protocol_bytes(
        request.system_preview,
        request.protocol_preview,
    )
    assert receipt.byte_size == len(payload)
    assert receipt.content_sha256 == sha256(payload).hexdigest()
    assert receipt.readback_gate.status == GateStatus.PASS
    assert receipt.authorization_receipt_ref.ref_type == "authorization_receipt"
    assert receipt.runner_dispatch_permitted is False


def test_md_protocol_bytes_rechecks_authorization_at_publication_time(tmp_path: Path) -> None:
    request = _byte_materialization_request(tmp_path)
    expiry = request.authorization.expires_at
    start = expiry - timedelta(seconds=30)
    samples = iter((start, start + timedelta(seconds=1), start + timedelta(seconds=2)))
    receipt = md.materialize_md_protocol_bytes(request, clock=lambda: next(samples))

    assert receipt.authorized_at == start + timedelta(seconds=2)
    assert receipt.authorization_gate.status == GateStatus.PASS
    assert (request.workdir / receipt.relative_path).read_bytes() == md.compiled_md_protocol_bytes(
        request.system_preview, request.protocol_preview
    )


@pytest.mark.parametrize("expired_at", ["before_staging", "before_publish"])
def test_md_protocol_bytes_rejects_ticket_expiring_during_publication(
    tmp_path: Path, expired_at: str
) -> None:
    request = _byte_materialization_request(tmp_path)
    expires_at = request.authorization.expires_at
    start = expires_at - timedelta(seconds=1)
    if expired_at == "before_staging":
        samples = (start, expires_at)
    else:
        samples = (start, start + timedelta(milliseconds=500), expires_at)
    clock_values = iter(samples)

    with pytest.raises(md.MdQualificationBoundaryError, match="expired"):
        md.materialize_md_protocol_bytes(request, clock=lambda: next(clock_values))

    assert not (request.workdir / "md-protocol-preview.json").exists()
    assert not any(path.name.startswith(".chem-publish-") for path in request.workdir.iterdir())


@pytest.mark.parametrize("invalid_sample", ["before_staging", "before_publish"])
@pytest.mark.parametrize("violation", ["naive", "backwards"])
def test_md_protocol_bytes_requires_monotonic_aware_clock(
    tmp_path: Path, invalid_sample: str, violation: str
) -> None:
    request = _byte_materialization_request(tmp_path)
    base = request.authorization.expires_at - timedelta(minutes=1)
    bad_index = 1 if invalid_sample == "before_staging" else 2
    values = [base, base + timedelta(seconds=1), base + timedelta(seconds=2)]
    values[bad_index] = (
        values[bad_index].replace(tzinfo=None)
        if violation == "naive"
        else base - timedelta(seconds=1)
    )
    samples = iter(values)

    with pytest.raises(md.MdQualificationBoundaryError, match=r"aware|backwards"):
        md.materialize_md_protocol_bytes(request, clock=lambda: next(samples))

    assert not (request.workdir / "md-protocol-preview.json").exists()
    assert not any(path.name.startswith(".chem-publish-") for path in request.workdir.iterdir())


def test_md_protocol_bytes_rejects_same_content_replaced_file_identity(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = _byte_materialization_request(tmp_path)
    expected = md.compiled_md_protocol_bytes(request.system_preview, request.protocol_preview)
    retained = request.workdir / "retained-original.json"
    original_read = PinnedOutputDirectory.read_bytes

    def replace_before_read(self, filename: str, *, max_bytes: int):
        path = self.path / filename
        path.rename(retained)
        path.write_bytes(expected)
        assert path.stat().st_ino != retained.stat().st_ino
        return original_read(self, filename, max_bytes=max_bytes)

    monkeypatch.setattr(PinnedOutputDirectory, "read_bytes", replace_before_read)
    with pytest.raises(md.MdQualificationBoundaryError, match="readback"):
        md.materialize_md_protocol_bytes(request)

    assert (request.workdir / "md-protocol-preview.json").read_bytes() == expected
    assert retained.read_bytes() == expected


def test_md_protocol_bytes_rejects_replaced_directory_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import chem_compute_md.protocol_materialize as materialization

    request = _byte_materialization_request(tmp_path)
    pinned_path = tmp_path / "renamed-approved-directory"
    original_publish = materialization.publish_new_bytes

    def replace_directory(path, data, **kwargs):
        request.workdir.rename(pinned_path)
        request.workdir.mkdir()
        (request.workdir / "user-file.txt").write_text("preserve replacement directory")
        return original_publish(path, data, **kwargs)

    monkeypatch.setattr(materialization, "publish_new_bytes", replace_directory)
    with pytest.raises(md.MdQualificationBoundaryError, match="directory"):
        md.materialize_md_protocol_bytes(request)

    assert not (request.workdir / "md-protocol-preview.json").exists()
    assert not (pinned_path / "md-protocol-preview.json").exists()
    assert (request.workdir / "user-file.txt").read_text() == "preserve replacement directory"


def test_md_protocol_bytes_reject_approval_content_drift_without_writing(
    tmp_path: Path,
) -> None:
    request = _byte_materialization_request(tmp_path)
    tampered = request.protocol_preview.model_copy(update={"duration_ps": 51.0})
    request = request.model_copy(update={"protocol_preview": tampered})

    with pytest.raises(md.MdQualificationBoundaryError, match="content_mismatch"):
        md.materialize_md_protocol_bytes(request)
    assert not (request.workdir / "md-protocol-preview.json").exists()


def test_md_protocol_bytes_reject_expired_authorization_without_writing(tmp_path: Path) -> None:
    request = _byte_materialization_request(
        tmp_path,
        authorization=ComputeAuthorization(
            authorization_id="ticket.md.materialization.expired",
            authorization_ticket_ref="ticket.md.materialization.expired",
            approval_decision_ref="approval.md.materialization.fixture",
            operator="fixture-operator",
            purpose="expired fixture authorization",
            allowed_plugins=["md.default"],
            allowed_runner_profiles=["runner.md.openmm.local.v1"],
            max_walltime_minutes=60,
            allowed_commands=["md.input.materialize"],
            allowed_actions=["md.input.materialize"],
            side_effect_level="P1",
            target_environment="local",
            stop_conditions=["temporary pytest directory only"],
            expires_at=datetime.now(UTC) - timedelta(minutes=1),
        ),
    )

    with pytest.raises(md.MdQualificationBoundaryError, match="expired"):
        md.materialize_md_protocol_bytes(request)
    assert not (request.workdir / "md-protocol-preview.json").exists()


def test_md_protocol_bytes_reject_wrong_authorized_command(tmp_path: Path) -> None:
    authorization = ComputeAuthorization(
        authorization_id="ticket.md.materialization.wrong-command",
        authorization_ticket_ref="ticket.md.materialization.wrong-command",
        approval_decision_ref="approval.md.materialization.fixture",
        operator="fixture-operator",
        purpose="wrong-scope fixture authorization",
        allowed_plugins=["md.default"],
        allowed_runner_profiles=["runner.md.openmm.local.v1"],
        max_walltime_minutes=60,
        allowed_commands=["md.input.preview"],
        allowed_actions=["md.input.materialize"],
        side_effect_level="P1",
        target_environment="local",
        stop_conditions=["temporary pytest directory only"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    request = _byte_materialization_request(tmp_path, authorization=authorization)

    with pytest.raises(md.MdQualificationBoundaryError, match="command_not_authorized"):
        md.materialize_md_protocol_bytes(request)
    assert not (request.workdir / "md-protocol-preview.json").exists()


def test_md_protocol_bytes_reject_directory_mismatch(tmp_path: Path) -> None:
    other = tmp_path / "other-authorized-directory"
    other.mkdir()
    request = _byte_materialization_request(tmp_path, authorized_workdir=other)

    with pytest.raises(md.MdQualificationBoundaryError, match="workdir_not_authorized"):
        md.materialize_md_protocol_bytes(request)


def test_md_protocol_bytes_never_overwrites_existing_file(tmp_path: Path) -> None:
    request = _byte_materialization_request(tmp_path)
    target = request.workdir / "md-protocol-preview.json"
    target.write_bytes(b"existing")

    with pytest.raises(md.MdQualificationBoundaryError, match="target_exists"):
        md.materialize_md_protocol_bytes(request)
    assert target.read_bytes() == b"existing"


@pytest.mark.parametrize(
    ("parameter_overrides", "message"),
    [
        (
            {"parameter.md.backend": "md.backend.gromacs.local.v1"},
            "backend profile does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.temperature": {"value": 300.0, "unit": "K"}},
            "temperature does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.temperature": {"value": 298.15, "unit": "C"}},
            "must use a finite numeric value in K",
        ),
        (
            {"parameter.md.timestep": {"value": 1.0, "unit": "fs"}},
            "timestep does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.timestep": {"value": 2.0, "unit": "ps"}},
            "must use a finite numeric value in fs",
        ),
        (
            {"parameter.md.thermostat": "md.thermostat.other.v1"},
            "thermostat does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.equilibration_length": {"value": 20.0, "unit": "ps"}},
            "equilibration duration does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.production_length": {"value": 100.0, "unit": "ps"}},
            "duration does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.trajectory_stride_steps": 200},
            "trajectory stride does not match authoritative parameter decisions",
        ),
    ],
)
def test_md_protocol_rejects_authoritative_parameter_drift(
    parameter_overrides: dict[str, object], message: str
) -> None:
    context = _decision_context(parameter_values_overrides=parameter_overrides)
    with pytest.raises(ValueError, match=message):
        _protocol_preview_with_manifest(context=context)


def test_md_protocol_requires_and_consumes_authoritative_ensemble() -> None:
    context = _decision_context(modeling_ensemble="NPT")
    with pytest.raises(ValueError, match="ensemble does not match the authoritative"):
        _protocol_preview_with_manifest(context=context)


def test_md_npt_protocol_consumes_authoritative_pressure_and_barostat() -> None:
    context = _decision_context(
        modeling_ensemble="NPT",
        parameter_values_overrides={
            "parameter.md.pressure": {"value": 1.0, "unit": "bar"},
            "parameter.md.barostat": "md.barostat.mtk.v1",
        },
    )
    _, protocol = _protocol_preview_with_manifest(
        context=context,
        ensemble="NPT",
        pressure_bar=1.0,
        barostat_profile_ref="md.barostat.mtk.v1",
    )
    assert protocol.pressure_bar == 1.0
    assert protocol.barostat_profile_ref == "md.barostat.mtk.v1"


def test_md_non_npt_decision_bound_protocol_rejects_pressure_controls() -> None:
    context = _decision_context(
        parameter_values_overrides={
            "parameter.md.pressure": {"value": 1.0, "unit": "bar"},
        }
    )
    with pytest.raises(ValueError, match="pressure and barostat require an NPT ensemble"):
        _protocol_preview_with_manifest(context=context, pressure_bar=1.0)


@pytest.mark.parametrize(
    "parameter_overrides",
    [
        {"parameter.md.pressure": {"value": 1.0, "unit": "bar"}},
        {"parameter.md.barostat": "md.barostat.mtk.v1"},
    ],
)
def test_md_non_npt_protocol_rejects_unconsumed_authoritative_pressure_controls(
    parameter_overrides: dict[str, object],
) -> None:
    context = _decision_context(parameter_values_overrides=parameter_overrides)
    with pytest.raises(ValueError, match="pressure and barostat decisions require an NPT ensemble"):
        _protocol_preview_with_manifest(context=context)


@pytest.mark.parametrize(
    ("parameter_overrides", "message"),
    [
        (
            {"parameter.md.pressure": {"value": 2.0, "unit": "bar"}},
            "pressure does not match authoritative parameter decisions",
        ),
        (
            {"parameter.md.barostat": "md.barostat.other.v1"},
            "barostat does not match authoritative parameter decisions",
        ),
    ],
)
def test_md_npt_rejects_authoritative_pressure_or_barostat_drift(
    parameter_overrides: dict[str, object], message: str
) -> None:
    context = _decision_context(
        modeling_ensemble="NPT",
        parameter_values_overrides={
            "parameter.md.pressure": {"value": 1.0, "unit": "bar"},
            "parameter.md.barostat": "md.barostat.mtk.v1",
            **parameter_overrides,
        },
    )
    with pytest.raises(ValueError, match=message):
        _protocol_preview_with_manifest(
            context=context,
            ensemble="NPT",
            pressure_bar=1.0,
            barostat_profile_ref="md.barostat.mtk.v1",
        )


@pytest.mark.parametrize(
    ("field", "message"),
    [
        ("thermostat_profile_ref", "requires a thermostat profile"),
        ("equilibration_duration_ps", "requires an equilibration duration"),
        ("trajectory_stride_steps", "requires a trajectory stride"),
    ],
)
def test_md_decision_bound_protocol_requires_complete_sampling_parameters(
    field: str, message: str
) -> None:
    with pytest.raises(ValueError, match=message):
        _protocol_preview_with_manifest(**{field: None})


def test_md_input_rejects_authoritative_method_or_modeling_drift() -> None:
    context = _decision_context(method_profile_ref="md.method.profile.other.v1")
    with pytest.raises(ValueError, match="does not match the authoritative method decision"):
        _system_preparation_request(
            decision_context=context,
            research_decision_package_ref=context.research_decision_package_ref,
            task_graph_ref=context.task_graph_ref,
            method_decision_ref=context.method_decision_ref,
            modeling_decision_ref=context.modeling_decision_ref,
            parameter_decision_set_refs=list(context.parameter_decision_set_refs),
        )

    context = _decision_context(modeling_force_field_ref="forcefield.md.other")
    with pytest.raises(ValueError, match="does not match the authoritative modeling decision"):
        _system_preparation_request(
            decision_context=context,
            research_decision_package_ref=context.research_decision_package_ref,
            task_graph_ref=context.task_graph_ref,
            method_decision_ref=context.method_decision_ref,
            modeling_decision_ref=context.modeling_decision_ref,
            parameter_decision_set_refs=list(context.parameter_decision_set_refs),
        )

    context = _decision_context(modeling_topology_ref="artifact.fixture.md.system.other")
    with pytest.raises(ValueError, match="topology assets do not match the authoritative"):
        _system_preparation_request(
            decision_context=context,
            research_decision_package_ref=context.research_decision_package_ref,
            task_graph_ref=context.task_graph_ref,
            method_decision_ref=context.method_decision_ref,
            modeling_decision_ref=context.modeling_decision_ref,
            parameter_decision_set_refs=list(context.parameter_decision_set_refs),
        )
