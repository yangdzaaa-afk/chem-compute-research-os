from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from chem_compute_core.artifact_provenance import (
    DryRunEvidencePacket,
    build_dry_run_evidence_packet,
)
from chem_compute_core.authorization import AuthorizationTicketModel
from chem_compute_core.contracts import (
    ArtifactReceipt,
    ArtifactRole,
    CalculationTask,
    Claim,
    ClaimEligibility,
    ClaimReleasePolicy,
    ClaimReleaseState,
    ComputeAuthorization,
    DomainRef,
    EvidenceLevel,
    EvidenceRecord,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    ParsedResult,
    Severity,
    WorkflowEdge,
    WorkflowGraph,
    WorkflowNode,
)
from chem_compute_core.noop_runner import (
    NoOpRunner,
    NoOpRunReceipt,
    execute_authorized_no_op_run,
    execute_authorized_no_op_run_from_ticket,
)
from chem_compute_core.plugin import PluginRegistry
from chem_compute_vasp.fixture_replay import ParserFixtureReplay, replay_oszicar_fixture
from chem_compute_vasp.input_compile import (
    build_vasp_final_input_materialization_preflight,
    build_vasp_preview_materialized_input_bundle,
)

from chem_compute_campaign.vasp_preview_bridge import (
    VaspPreviewReadinessGateRequest,
    compile_vasp_preview_from_task_center_readiness,
)

_DRAFT_CLAIM_POLICY_ID = "chem_compute.default_claim_release_policy"
_DRAFT_CLAIM_POLICY_VERSION = "0.1"


@dataclass(frozen=True)
class CampaignDryRunSpec:
    campaign_id: str
    hypothesis_id: str
    hypothesis_text: str
    task: CalculationTask
    engine_id: str
    claim_text: str
    task_center_readiness: Any | None = None
    vasp_input_preview: Any | None = None
    vasp_materialization_authorization_preview: Any | None = None
    vasp_materialization_authorization: ComputeAuthorization | None = None
    vasp_preview_readiness_gate: VaspPreviewReadinessGateRequest | None = None
    runner_authorization_ticket: AuthorizationTicketModel | None = None
    runner_authorization_operator: str | None = None
    runner_authorization_purpose: str | None = None


@dataclass(frozen=True)
class CampaignDryRunReceipt:
    campaign_id: str
    hypothesis_ref: DomainRef
    workflow_graph: WorkflowGraph
    task: CalculationTask
    validation_gate: GateResult
    input_bundle: MaterializedInputBundle
    run_receipt: NoOpRunReceipt
    parsed_result: ParsedResult | None
    evidence_record: EvidenceRecord
    local_evidence_package: DryRunEvidencePacket
    claim_release_policy: ClaimReleasePolicy
    draft_claim: Claim
    task_center_readiness: Any | None = None
    vasp_input_preview: Any | None = None
    vasp_input_bundle_preview: MaterializedInputBundle | None = None
    vasp_materialization_authorization_preview: Any | None = None
    vasp_final_input_materialization_preflight: Any | None = None


def orchestrate_campaign_dry_run(
    spec: CampaignDryRunSpec,
    *,
    plugin_registry: PluginRegistry,
    runner: NoOpRunner,
    authorization: ComputeAuthorization | None = None,
    workdir: Path,
) -> CampaignDryRunReceipt:
    engine = plugin_registry.get(spec.engine_id)
    if runner.plugin_id != engine.engine_id:
        raise ValueError(
            f"no-op runner plugin_id {runner.plugin_id!r} does not match engine {engine.engine_id!r}"
        )

    validation_gate = engine.validate_task(spec.task)
    if validation_gate.status != GateStatus.PASS:
        raise ValueError(f"campaign dry-run validation blocked: {validation_gate.message}")

    task_center_readiness, vasp_input_preview = _resolve_vasp_preview_binding(spec)
    vasp_final_input_materialization_preflight = (
        _resolve_vasp_final_input_materialization_preflight(
            spec,
            vasp_input_preview,
            workdir,
        )
    )
    if vasp_final_input_materialization_preflight is None:
        vasp_input_bundle_preview = _build_vasp_input_bundle_preview(
            vasp_input_preview,
            workdir,
        )
        vasp_materialization_authorization_preview = (
            spec.vasp_materialization_authorization_preview
        )
    else:
        vasp_input_bundle_preview = (
            vasp_final_input_materialization_preflight.input_bundle_preview
        )
        vasp_materialization_authorization_preview = (
            vasp_final_input_materialization_preflight.materialization_authorization_preview
        )
    input_bundle = engine.render_inputs(spec.task, workdir)
    run_receipt = _execute_campaign_no_op_run(
        spec=spec,
        input_bundle=input_bundle,
        authorization=authorization,
        runner=runner,
    )
    parser_replay = _build_parser_replay(spec, engine.engine_id)
    hypothesis_ref = DomainRef(ref_id=spec.hypothesis_id, ref_type="hypothesis")
    workflow_graph = _build_workflow_graph(spec, hypothesis_ref)
    evidence_record = _build_evidence_record(
        spec,
        run_receipt,
        validation_gate,
        parser_replay=parser_replay,
        task_center_readiness=task_center_readiness,
        vasp_input_preview=vasp_input_preview,
        vasp_input_bundle_preview=vasp_input_bundle_preview,
        vasp_materialization_authorization_preview=(
            vasp_materialization_authorization_preview
        ),
        vasp_final_input_materialization_preflight=(
            vasp_final_input_materialization_preflight
        ),
    )
    local_evidence_package = _build_local_evidence_package(
        spec,
        run_receipt,
        parser_replay=parser_replay,
        task_center_readiness=task_center_readiness,
        vasp_input_preview=vasp_input_preview,
        vasp_input_bundle_preview=vasp_input_bundle_preview,
        vasp_materialization_authorization_preview=(
            vasp_materialization_authorization_preview
        ),
        vasp_final_input_materialization_preflight=(
            vasp_final_input_materialization_preflight
        ),
    )
    claim_release_policy = _build_claim_release_policy()
    draft_claim = _build_draft_claim(spec, evidence_record, claim_release_policy)
    return CampaignDryRunReceipt(
        campaign_id=spec.campaign_id,
        hypothesis_ref=hypothesis_ref,
        workflow_graph=workflow_graph,
        task=spec.task,
        validation_gate=validation_gate,
        input_bundle=input_bundle,
        run_receipt=run_receipt,
        parsed_result=parser_replay.parsed_result if parser_replay is not None else None,
        evidence_record=evidence_record,
        local_evidence_package=local_evidence_package,
        claim_release_policy=claim_release_policy,
        draft_claim=draft_claim,
        task_center_readiness=task_center_readiness,
        vasp_input_preview=vasp_input_preview,
        vasp_input_bundle_preview=vasp_input_bundle_preview,
        vasp_materialization_authorization_preview=(
            vasp_materialization_authorization_preview
        ),
        vasp_final_input_materialization_preflight=(
            vasp_final_input_materialization_preflight
        ),
    )


def _execute_campaign_no_op_run(
    *,
    spec: CampaignDryRunSpec,
    input_bundle: MaterializedInputBundle,
    authorization: ComputeAuthorization | None,
    runner: NoOpRunner,
) -> NoOpRunReceipt:
    if authorization is not None and spec.runner_authorization_ticket is not None:
        raise ValueError(
            "provide either authorization or runner_authorization_ticket, not both"
        )
    if authorization is not None:
        return execute_authorized_no_op_run(
            bundle=input_bundle,
            authorization=authorization,
            runner=runner,
        )
    if spec.runner_authorization_ticket is None:
        raise ValueError(
            "campaign dry-run requires authorization or runner_authorization_ticket"
        )
    if not spec.runner_authorization_operator:
        raise ValueError("runner_authorization_operator is required")
    if not spec.runner_authorization_purpose:
        raise ValueError("runner_authorization_purpose is required")
    return execute_authorized_no_op_run_from_ticket(
        bundle=input_bundle,
        authorization_ticket=spec.runner_authorization_ticket,
        runner=runner,
        operator=spec.runner_authorization_operator,
        purpose=spec.runner_authorization_purpose,
    )


def _build_local_evidence_package(
    spec: CampaignDryRunSpec,
    run_receipt: NoOpRunReceipt,
    *,
    parser_replay: ParserFixtureReplay | None = None,
    task_center_readiness: Any | None = None,
    vasp_input_preview: Any | None = None,
    vasp_input_bundle_preview: MaterializedInputBundle | None = None,
    vasp_materialization_authorization_preview: Any | None = None,
    vasp_final_input_materialization_preflight: Any | None = None,
) -> DryRunEvidencePacket:
    vasp_preflight_runner_gate = _build_vasp_preflight_runner_admission_gate(
        vasp_final_input_materialization_preflight,
        run_receipt,
    )
    context_refs = [
        DomainRef(
            ref_id=run_receipt.admission_preview.admission_id,
            ref_type="runner_admission",
        ),
        run_receipt.authorization_receipt.ref(),
    ]
    context_metadata: dict[str, Any] = {
        "authorization_receipt": run_receipt.authorization_receipt.model_dump(mode="json"),
        "runner_admission": {
            "admission_id": run_receipt.admission_preview.admission_id,
            "admission_state": run_receipt.admission_preview.admission_state,
            "dispatch_permitted": run_receipt.admission_preview.dispatch_permitted,
            "external_compute": run_receipt.admission_preview.external_compute,
            "runner_submit_performed": run_receipt.admission_preview.runner_submit_performed,
            "qualification_ceiling": run_receipt.admission_preview.qualification_ceiling,
            "blockers": list(run_receipt.admission_preview.blockers),
        },
        "boundary_flags": {
            "external_compute": False,
            "persistent_writes": False,
            "runner_submit_performed": run_receipt.admission_preview.runner_submit_performed,
            "dispatch_permitted": run_receipt.admission_preview.dispatch_permitted,
            "claim_release": "draft_only",
            "evidence_level": EvidenceLevel.DRY_RUN.value,
            "claim_eligibility": ClaimEligibility.ENGINEERING_VALIDATION.value,
        },
    }

    if task_center_readiness is not None:
        readiness_metadata = _task_center_readiness_metadata(task_center_readiness)
        readiness_ref = readiness_metadata.get("readiness_package_id")
        if readiness_ref is not None:
            context_refs.append(
                DomainRef(ref_id=str(readiness_ref), ref_type="task_center_readiness")
            )
        context_metadata["task_center_readiness"] = readiness_metadata

    if vasp_input_preview is not None:
        preview_metadata = _vasp_input_preview_metadata(vasp_input_preview)
        preview_ref = preview_metadata.get("preview_receipt_id")
        if preview_ref is not None:
            context_refs.append(
                DomainRef(ref_id=str(preview_ref), ref_type="vasp_input_preview")
            )
        context_metadata["vasp_input_preview"] = preview_metadata

    if vasp_input_bundle_preview is not None:
        bundle_metadata = _vasp_input_bundle_preview_metadata(
            vasp_input_bundle_preview
        )
        context_refs.append(
            DomainRef(
                ref_id=vasp_input_bundle_preview.task_id,
                ref_type="vasp_input_bundle_preview",
            )
        )
        context_metadata["vasp_input_bundle_preview"] = bundle_metadata

    if vasp_materialization_authorization_preview is not None:
        materialization_metadata = (
            _vasp_materialization_authorization_preview_metadata(
                vasp_materialization_authorization_preview
            )
        )
        materialization_ref = materialization_metadata.get("authorization_preview_id")
        if materialization_ref is not None:
            context_refs.append(
                DomainRef(
                    ref_id=str(materialization_ref),
                    ref_type="vasp_materialization_authorization_preview",
                )
            )
        context_metadata["vasp_materialization_authorization_preview"] = (
            materialization_metadata
        )

    if vasp_final_input_materialization_preflight is not None:
        preflight_metadata = _vasp_final_input_materialization_preflight_metadata(
            vasp_final_input_materialization_preflight
        )
        preflight_ref = preflight_metadata.get("preflight_id")
        if preflight_ref is not None:
            context_refs.append(
                DomainRef(
                    ref_id=str(preflight_ref),
                    ref_type="vasp_final_input_materialization_preflight",
                )
            )
        context_metadata["vasp_final_input_materialization_preflight"] = (
            preflight_metadata
        )

    if vasp_preflight_runner_gate is not None:
        context_refs.append(
            DomainRef(
                ref_id=vasp_preflight_runner_gate.gate_id,
                ref_type="vasp_preflight_runner_admission_gate",
            )
        )
        context_metadata["vasp_preflight_runner_admission_gate"] = (
            _vasp_preflight_runner_admission_gate_metadata(
                vasp_preflight_runner_gate,
                vasp_final_input_materialization_preflight,
                run_receipt,
            )
        )

    if parser_replay is not None:
        context_refs.append(
            DomainRef(
                ref_id=parser_replay.provenance_event.event_id,
                ref_type="provenance_event",
            )
        )
        context_metadata["parser_replay"] = {
            "parser_id": parser_replay.parsed_result.parser_id,
            "artifact_id": parser_replay.evidence_record.artifact_refs[0].ref_id,
            "provenance_event_id": parser_replay.provenance_event.event_id,
        }

    return build_dry_run_evidence_packet(
        packet_id=f"packet.{_slug(spec.campaign_id)}.{_slug(spec.task.task_id)}.local_execution",
        artifact_receipts=list(run_receipt.artifact_receipts),
        provenance_events=list(run_receipt.provenance_events),
        summary=(
            f"Local execution evidence package preview for campaign {spec.campaign_id} "
            f"task {spec.task.task_id}."
        ),
        context_refs=context_refs,
        context_metadata=context_metadata,
    )


def _build_workflow_graph(
    spec: CampaignDryRunSpec,
    hypothesis_ref: DomainRef,
) -> WorkflowGraph:
    task_ref = DomainRef(ref_id=spec.task.task_id, ref_type="calculation_task")
    campaign_ref = DomainRef(ref_id=spec.campaign_id, ref_type="campaign")
    draft_claim_ref = DomainRef(
        ref_id=f"claim.{_slug(spec.campaign_id)}.{_slug(spec.hypothesis_id)}.draft",
        ref_type="claim",
    )
    nodes = [
        WorkflowNode(node_id="hypothesis_refine", task_ref=hypothesis_ref),
        WorkflowNode(
            node_id="render_engine_inputs",
            task_ref=task_ref,
            depends_on=["hypothesis_refine"],
        ),
        WorkflowNode(node_id="compute_run", task_ref=task_ref, depends_on=["render_engine_inputs"]),
        WorkflowNode(node_id="update_knowledge", task_ref=campaign_ref, depends_on=["compute_run"]),
        WorkflowNode(
            node_id="claim_review", task_ref=draft_claim_ref, depends_on=["update_knowledge"]
        ),
    ]
    edges = [
        WorkflowEdge(
            source_node_id="hypothesis_refine",
            target_node_id="render_engine_inputs",
            relation="hypothesis_to_inputs",
        ),
        WorkflowEdge(
            source_node_id="render_engine_inputs",
            target_node_id="compute_run",
            relation="inputs_to_noop_run",
        ),
        WorkflowEdge(
            source_node_id="compute_run",
            target_node_id="update_knowledge",
            relation="run_receipt_to_evidence",
        ),
        WorkflowEdge(
            source_node_id="update_knowledge",
            target_node_id="claim_review",
            relation="evidence_to_draft_claim",
        ),
    ]
    return WorkflowGraph(graph_id=f"{spec.campaign_id}.dry_run.workflow", nodes=nodes, edges=edges)


def _build_evidence_record(
    spec: CampaignDryRunSpec,
    run_receipt: NoOpRunReceipt,
    validation_gate: GateResult,
    *,
    parser_replay: ParserFixtureReplay | None = None,
    task_center_readiness: Any | None = None,
    vasp_input_preview: Any | None = None,
    vasp_input_bundle_preview: MaterializedInputBundle | None = None,
    vasp_materialization_authorization_preview: Any | None = None,
    vasp_final_input_materialization_preflight: Any | None = None,
) -> EvidenceRecord:
    vasp_preflight_runner_gate = _build_vasp_preflight_runner_admission_gate(
        vasp_final_input_materialization_preflight,
        run_receipt,
    )
    gate_refs = [
        DomainRef(ref_id=validation_gate.gate_id, ref_type="gate_result"),
        DomainRef(ref_id=run_receipt.authorization_gate.gate_id, ref_type="gate_result"),
        DomainRef(ref_id=run_receipt.resource_budget_gate.gate_id, ref_type="gate_result"),
    ]
    gate_statuses = [
        validation_gate.status,
        run_receipt.authorization_gate.status,
        run_receipt.resource_budget_gate.status,
    ]
    provenance_event_refs = [
        DomainRef(ref_id=event.event_id, ref_type="provenance_event")
        for event in run_receipt.provenance_events
    ]
    metadata: dict[str, object] = {
        "campaign_id": spec.campaign_id,
        "hypothesis_id": spec.hypothesis_id,
        "hypothesis_text": spec.hypothesis_text,
        "task_id": spec.task.task_id,
        "engine_id": spec.engine_id,
        "run_id": run_receipt.handle.run_id,
    }
    if task_center_readiness is not None:
        metadata["task_center_readiness"] = _task_center_readiness_metadata(
            task_center_readiness
        )
    if vasp_input_preview is not None:
        metadata["vasp_input_preview"] = _vasp_input_preview_metadata(
            vasp_input_preview
        )
    if vasp_input_bundle_preview is not None:
        metadata["vasp_input_bundle_preview"] = (
            _vasp_input_bundle_preview_metadata(vasp_input_bundle_preview)
        )
    if vasp_materialization_authorization_preview is not None:
        metadata["vasp_materialization_authorization_preview"] = (
            _vasp_materialization_authorization_preview_metadata(
                vasp_materialization_authorization_preview
            )
        )
    if vasp_final_input_materialization_preflight is not None:
        metadata["vasp_final_input_materialization_preflight"] = (
            _vasp_final_input_materialization_preflight_metadata(
                vasp_final_input_materialization_preflight
            )
        )
    if vasp_preflight_runner_gate is not None:
        gate_refs.append(
            DomainRef(
                ref_id=vasp_preflight_runner_gate.gate_id,
                ref_type="gate_result",
            )
        )
        gate_statuses.append(vasp_preflight_runner_gate.status)
        metadata["vasp_preflight_runner_admission_gate"] = (
            _vasp_preflight_runner_admission_gate_metadata(
                vasp_preflight_runner_gate,
                vasp_final_input_materialization_preflight,
                run_receipt,
            )
        )
    if parser_replay is not None:
        gate_refs.append(
            DomainRef(ref_id=parser_replay.gate_result.gate_id, ref_type="gate_result")
        )
        gate_statuses.append(parser_replay.gate_result.status)
        provenance_event_refs.append(
            DomainRef(ref_id=parser_replay.provenance_event.event_id, ref_type="provenance_event")
        )
        metadata["parser_replay"] = {
            "parser_id": parser_replay.parsed_result.parser_id,
            "artifact_id": parser_replay.evidence_record.artifact_refs[0].ref_id,
            "convergence_summary": parser_replay.parsed_result.data["convergence_summary"],
        }
    return EvidenceRecord(
        evidence_id=f"evidence.{_slug(spec.campaign_id)}.{_slug(spec.task.task_id)}.dry_run",
        level=EvidenceLevel.DRY_RUN,
        claim_eligibility=ClaimEligibility.ENGINEERING_VALIDATION,
        artifact_refs=[
            DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")
            for artifact in run_receipt.artifact_receipts
        ],
        artifact_roles=[ArtifactRole(artifact.role) for artifact in run_receipt.artifact_receipts],
        gate_refs=gate_refs,
        gate_statuses=gate_statuses,
        provenance_event_refs=provenance_event_refs,
        extraction_method="chem_compute_campaign.dry_run_orchestration.v1",
        confidence="engineering_validation_only",
        summary=(
            f"Campaign {spec.campaign_id} dry-run orchestrated task {spec.task.task_id} "
            f"through engine {spec.engine_id} and the local no-op runner."
        ),
        limitations=[
            "No real compute was executed.",
            "No network provider, database, object-store, queue, or knowledge-store write was performed.",
            "Dry-run evidence cannot support accepted or externally released scientific claims.",
        ],
        metadata=metadata,
    )


def _resolve_vasp_preview_binding(spec: CampaignDryRunSpec) -> tuple[Any | None, Any | None]:
    task_center_readiness = spec.task_center_readiness
    vasp_input_preview = spec.vasp_input_preview
    if spec.vasp_preview_readiness_gate is None:
        return task_center_readiness, vasp_input_preview

    gate_request = spec.vasp_preview_readiness_gate
    gate_campaign_id = gate_request.bridge_request.campaign_spec.campaign_id
    if gate_campaign_id != spec.campaign_id:
        raise ValueError("campaign_id must match VASP preview readiness gate")
    if task_center_readiness is not None and task_center_readiness != gate_request.task_center_readiness:
        raise ValueError("task_center_readiness must match VASP preview readiness gate")
    if vasp_input_preview is not None:
        raise ValueError("vasp_input_preview must not be supplied with VASP preview readiness gate")

    return (
        gate_request.task_center_readiness,
        compile_vasp_preview_from_task_center_readiness(gate_request),
    )


def _build_vasp_input_bundle_preview(
    vasp_input_preview: Any | None,
    workdir: Path,
) -> MaterializedInputBundle | None:
    if vasp_input_preview is None:
        return None
    return build_vasp_preview_materialized_input_bundle(
        vasp_input_preview,
        workdir / "vasp_input_preview_bundle",
    )


def _build_vasp_preflight_runner_admission_gate(
    vasp_final_input_materialization_preflight: Any | None,
    run_receipt: NoOpRunReceipt,
) -> GateResult | None:
    if vasp_final_input_materialization_preflight is None:
        return None

    preflight_task_id = vasp_final_input_materialization_preflight.task_id
    runner_task_id = run_receipt.admission_preview.task_id
    blockers = []
    if preflight_task_id != runner_task_id:
        blockers.append("preflight_task_mismatch")

    return GateResult(
        gate_id=(
            "campaign.vasp_preflight_runner_admission."
            f"{_slug(preflight_task_id)}.{_slug(runner_task_id)}"
        ),
        status=GateStatus.PASS if not blockers else GateStatus.BLOCKED,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "VASP final-input preflight matches local runner admission."
            if not blockers
            else (
                "VASP final-input preflight does not match the local runner "
                "admission task."
            )
        ),
        evidence_refs=[
            vasp_final_input_materialization_preflight.preflight_id,
            run_receipt.admission_preview.admission_id,
        ],
        blockers=blockers,
        recommendations=(
            [
                "Build runner admission from the same task selected by the VASP preflight before any dispatch path.",
            ]
            if blockers
            else [
                "Keep this gate as no-write local evidence only; it is not dispatch approval.",
            ]
        ),
    )


def _resolve_vasp_final_input_materialization_preflight(
    spec: CampaignDryRunSpec,
    vasp_input_preview: Any | None,
    workdir: Path,
) -> Any | None:
    if spec.vasp_materialization_authorization is None:
        return None
    if spec.vasp_materialization_authorization_preview is not None:
        raise ValueError(
            "vasp_materialization_authorization_preview must not be supplied "
            "with vasp_materialization_authorization"
        )
    if vasp_input_preview is None:
        raise ValueError(
            "vasp_input_preview or vasp_preview_readiness_gate is required "
            "with vasp_materialization_authorization"
        )

    return build_vasp_final_input_materialization_preflight(
        vasp_input_preview,
        workdir / "vasp_input_preview_bundle",
        spec.vasp_materialization_authorization,
    )


_TASK_CENTER_READINESS_METADATA_KEYS = (
    "readiness_package_id",
    "closure_level",
    "admission_state",
    "dispatch_approval_state",
    "research_decision_package_ref",
    "campaign_ref",
    "task_graph_ref",
    "task_graph_contract_version",
    "source_package_sha256",
    "task_graph_sha256",
    "task_center_admission_ref",
    "task_center_state_ref",
    "state_explanation_ref",
    "state_explanation_current_state",
    "node_readiness",
    "blockers",
    "warnings",
    "next_actions",
    "authorization_ticket_refs",
    "artifact_expectation_refs",
    "provenance_expectation_refs",
    "evidence_expectation_refs",
    "requested_side_effect_level",
    "qualification_ceiling",
    "operator",
)

_VASP_INPUT_PREVIEW_METADATA_KEYS = (
    "preview_receipt_id",
    "request_id",
    "task_family",
    "task_family_decision_ref",
    "research_decision_package_ref",
    "task_graph_ref",
    "method_decision_ref",
    "modeling_decision_ref",
    "parameter_decision_set_refs",
    "authorization_ticket_ref",
    "periodic_structure_ref",
    "method_profile_ref",
    "blockers",
    "next_actions",
    "writes_files",
    "creates_run_directory",
    "final_input_approved",
    "rejected_remote_execution",
    "qualification_ceiling",
    "side_effect_level",
    "evidence_level",
)

_VASP_INPUT_ROLE_METADATA_KEYS = (
    "relative_path",
    "role",
    "write_mode",
    "would_write",
)

_VASP_MATERIALIZATION_AUTHORIZATION_METADATA_KEYS = (
    "authorization_preview_id",
    "task_id",
    "readiness_id",
    "authorization_id",
    "workdir",
    "required_authorization_command",
    "required_inputs",
    "blockers",
    "next_actions",
    "filesystem_authorized",
    "materialization_permitted",
    "filesystem_materialized",
    "writes_files",
    "creates_run_directory",
    "final_input_approved",
    "potcar_content_rendered",
    "runner_dispatch_permitted",
    "qualification_ceiling",
    "side_effect_level",
    "evidence_level",
)

_VASP_MATERIALIZATION_AUTHORIZATION_GATE_KEYS = (
    "final_input_gate",
    "potcar_policy_gate",
    "filesystem_authorization_gate",
)

_VASP_FINAL_INPUT_PREFLIGHT_METADATA_KEYS = (
    "preflight_id",
    "task_id",
    "preview_receipt_id",
    "research_decision_package_ref",
    "task_graph_ref",
    "method_decision_ref",
    "modeling_decision_ref",
    "parameter_decision_set_refs",
    "authorization_ticket_ref",
    "workdir",
    "required_inputs",
    "blockers",
    "next_actions",
    "filesystem_authorized",
    "final_input_compiler_permitted",
    "materialization_permitted",
    "filesystem_materialized",
    "writes_files",
    "creates_run_directory",
    "final_input_approved",
    "potcar_content_rendered",
    "runner_dispatch_permitted",
    "qualification_ceiling",
    "side_effect_level",
    "evidence_level",
    "forbidden_outputs",
    "forbidden_side_effects",
)

_VASP_FINAL_INPUT_PREFLIGHT_GATE_KEYS = (
    "final_input_gate",
    "potcar_policy_gate",
    "filesystem_authorization_gate",
)


def _task_center_readiness_metadata(readiness: Any) -> dict[str, object]:
    if hasattr(readiness, "model_dump"):
        raw_payload = readiness.model_dump(mode="json")
    elif isinstance(readiness, dict):
        raw_payload = dict(readiness)
    else:
        raw_payload = {
            key: getattr(readiness, key)
            for key in _TASK_CENTER_READINESS_METADATA_KEYS
            if hasattr(readiness, key)
        }
    return {
        key: raw_payload[key]
        for key in _TASK_CENTER_READINESS_METADATA_KEYS
        if key in raw_payload
    }


def _vasp_input_preview_metadata(preview: Any) -> dict[str, object]:
    if hasattr(preview, "model_dump"):
        raw_payload = preview.model_dump(mode="json")
    elif isinstance(preview, dict):
        raw_payload = dict(preview)
    else:
        raw_payload = {
            key: getattr(preview, key)
            for key in _VASP_INPUT_PREVIEW_METADATA_KEYS
            if hasattr(preview, key)
        }
    metadata = {
        key: raw_payload[key]
        for key in _VASP_INPUT_PREVIEW_METADATA_KEYS
        if key in raw_payload
    }
    metadata["input_roles"] = [
        _vasp_input_role_metadata(input_role)
        for input_role in raw_payload.get("input_role_previews", [])
    ]
    return metadata


def _vasp_input_role_metadata(input_role: Any) -> dict[str, object]:
    if hasattr(input_role, "model_dump"):
        raw_payload = input_role.model_dump(mode="json")
    elif isinstance(input_role, dict):
        raw_payload = dict(input_role)
    else:
        raw_payload = {
            key: getattr(input_role, key)
            for key in _VASP_INPUT_ROLE_METADATA_KEYS
            if hasattr(input_role, key)
        }
    return {
        key: raw_payload[key]
        for key in _VASP_INPUT_ROLE_METADATA_KEYS
        if key in raw_payload
    }


def _gate_metadata(gate: Any) -> dict[str, object]:
    if hasattr(gate, "model_dump"):
        return cast(dict[str, object], gate.model_dump(mode="json"))
    if isinstance(gate, dict):
        return dict(gate)
    status = gate.status
    severity = gate.severity
    return {
        "gate_id": gate.gate_id,
        "status": getattr(status, "value", status),
        "severity": getattr(severity, "value", severity),
        "message": gate.message,
        "evidence_refs": list(getattr(gate, "evidence_refs", [])),
        "blockers": list(getattr(gate, "blockers", [])),
        "recommendations": list(getattr(gate, "recommendations", [])),
    }


def _vasp_materialization_authorization_preview_metadata(
    preview: Any,
) -> dict[str, object]:
    if hasattr(preview, "model_dump"):
        raw_payload = preview.model_dump(mode="json")
    elif isinstance(preview, dict):
        raw_payload = dict(preview)
    else:
        raw_payload = {
            key: getattr(preview, key)
            for key in (
                _VASP_MATERIALIZATION_AUTHORIZATION_METADATA_KEYS
                + _VASP_MATERIALIZATION_AUTHORIZATION_GATE_KEYS
                + ("file_manifest",)
            )
            if hasattr(preview, key)
        }
    metadata = {
        key: raw_payload[key]
        for key in _VASP_MATERIALIZATION_AUTHORIZATION_METADATA_KEYS
        if key in raw_payload
    }
    metadata["file_manifest"] = [
        _vasp_input_role_metadata(input_file)
        for input_file in raw_payload.get("file_manifest", [])
    ]
    for gate_key in _VASP_MATERIALIZATION_AUTHORIZATION_GATE_KEYS:
        if gate_key in raw_payload:
            metadata[gate_key] = _gate_metadata(raw_payload[gate_key])
    return metadata


def _vasp_final_input_materialization_preflight_metadata(
    preflight: Any,
) -> dict[str, object]:
    if hasattr(preflight, "model_dump"):
        raw_payload = preflight.model_dump(mode="json")
    elif isinstance(preflight, dict):
        raw_payload = dict(preflight)
    else:
        raw_payload = {
            key: getattr(preflight, key)
            for key in (
                _VASP_FINAL_INPUT_PREFLIGHT_METADATA_KEYS
                + _VASP_FINAL_INPUT_PREFLIGHT_GATE_KEYS
                + ("file_manifest", "materialization_authorization_preview")
            )
            if hasattr(preflight, key)
        }
    metadata = {
        key: raw_payload[key]
        for key in _VASP_FINAL_INPUT_PREFLIGHT_METADATA_KEYS
        if key in raw_payload
    }
    metadata["file_manifest"] = [
        _vasp_input_role_metadata(input_file)
        for input_file in raw_payload.get("file_manifest", [])
    ]
    if "materialization_authorization_preview" in raw_payload:
        metadata["materialization_authorization_preview"] = (
            _vasp_materialization_authorization_preview_metadata(
                raw_payload["materialization_authorization_preview"]
            )
        )
    for gate_key in _VASP_FINAL_INPUT_PREFLIGHT_GATE_KEYS:
        if gate_key in raw_payload:
            metadata[gate_key] = _gate_metadata(raw_payload[gate_key])
    return metadata


def _vasp_preflight_runner_admission_gate_metadata(
    gate: GateResult,
    preflight: Any,
    run_receipt: NoOpRunReceipt,
) -> dict[str, object]:
    metadata = _gate_metadata(gate)
    metadata.update(
        {
            "preflight_task_id": preflight.task_id,
            "preflight_id": preflight.preflight_id,
            "runner_admission_task_id": run_receipt.admission_preview.task_id,
            "runner_admission_id": run_receipt.admission_preview.admission_id,
            "runner_dispatch_permitted": run_receipt.admission_preview.dispatch_permitted,
            "final_input_compiler_permitted": preflight.final_input_compiler_permitted,
            "materialization_permitted": preflight.materialization_permitted,
            "filesystem_materialized": preflight.filesystem_materialized,
            "writes_files": preflight.writes_files,
            "creates_run_directory": preflight.creates_run_directory,
            "forbidden_outputs": [
                "final_domain_input",
                "runner_dispatch",
                "filesystem_materialization",
                "accepted_claim",
                "scientific_conclusion",
                "capability_promoted",
            ],
        }
    )
    return metadata


def _vasp_input_bundle_preview_metadata(
    bundle: MaterializedInputBundle,
) -> dict[str, object]:
    return {
        "task_id": bundle.task_id,
        "workdir": str(bundle.workdir),
        "command_preview": list(bundle.command_preview),
        "file_manifest": [
            file.model_dump(mode="json") for file in bundle.file_manifest
        ],
        "artifact_count": len(bundle.artifact_refs),
        "boundary_flags": {
            "writes_files": any(file.would_write for file in bundle.file_manifest),
            "creates_run_directory": False,
            "filesystem_materialized": False,
            "final_input_status": "not_approved",
            "potcar_content_rendered": False,
            "runner_dispatch_permitted": False,
        },
    }


def _build_claim_release_policy() -> ClaimReleasePolicy:
    return ClaimReleasePolicy.default(
        policy_id=_DRAFT_CLAIM_POLICY_ID,
        version=_DRAFT_CLAIM_POLICY_VERSION,
    )


def _build_draft_claim(
    spec: CampaignDryRunSpec,
    evidence_record: EvidenceRecord,
    policy: ClaimReleasePolicy,
) -> Claim:
    return Claim(
        claim_id=f"claim.{_slug(spec.campaign_id)}.{_slug(spec.hypothesis_id)}.draft",
        version="0.1",
        text=spec.claim_text,
        state=ClaimReleaseState.DRAFT,
        evidence_refs=[evidence_record.ref()],
        release_policy_ref=policy.ref(),
        limitations=[
            "Draft claim is bound only to dry-run engineering evidence.",
            "Claim is not eligible for accepted or external release without stronger evidence and review gates.",
        ],
    )


def _slug(value: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", ".", value).strip(".").lower()
    return slug or "unknown"


def _build_parser_replay(
    spec: CampaignDryRunSpec, engine_id: str
) -> ParserFixtureReplay | None:
    if engine_id != "vasp.default":
        return None
    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "chem_compute_vasp"
        / "tests"
        / "fixtures"
        / "oszicar_minimal_converged.txt"
    )
    fixture_artifact = ArtifactReceipt(
        artifact_id="artifact.fixture.oszicar.minimal",
        uri=f"fixture://{fixture_path.name}",
        sha256="a" * 64,
        byte_size=fixture_path.stat().st_size,
        media_type="text/plain",
        role=ArtifactRole.RAW_OUTPUT,
        producing_run_id="fixture-run.oszicar",
    )
    return replay_oszicar_fixture(
        task_id=spec.task.task_id,
        artifact=fixture_artifact,
        text=fixture_path.read_text(encoding="utf-8"),
    )
