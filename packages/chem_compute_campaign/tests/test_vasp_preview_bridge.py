from __future__ import annotations

import importlib
import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest
from chem_compute_campaign.research_decision import (
    MethodDecisionModel,
    MethodModelingParameterDecisionModel,
    ModelingDecisionModel,
    ParameterDecisionSetModel,
    ResearchContextPackageModel,
    ResearchDecisionPackageModel,
    ResearchQuestionModel,
    bind_research_decision_evidence,
    build_research_context_package,
    build_research_question_from_mission,
    compile_campaign_spec_from_research_decision,
    compile_research_decision_package,
    compile_task_graph_from_research_decision,
    generate_candidate_workflows,
    infer_source_needs_for_research_question,
    score_candidate_workflows,
    select_candidate_workflow,
    select_method_and_parameters,
)
from chem_compute_campaign.vasp_preview_bridge import (
    VaspPreviewBridgeRequest,
    VaspPreviewReadinessGateRequest,
    build_vasp_structure_review_task_context_from_task_center_readiness,
    compile_vasp_preview_from_research_decision,
    compile_vasp_preview_from_task_center_readiness,
    deliver_vasp_candidate_from_task_center_readiness,
    derive_vasp_structure_review_decision_from_research_decision,
)
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import CalculationTask, ComputeAuthorization, EngineFamily
from chem_compute_core.noop_runner import NoOpRunner
from chem_compute_core.plugin import PluginRegistry

from chem_compute_campaign import (
    CampaignDryRunSpec,
    build_campaign_dry_run_cli_payload,
    orchestrate_campaign_dry_run,
)
from chem_compute_core import StructureReviewImageSource, canonical_model_sha256
from chem_compute_lit import (
    SourceQualityGateRequest,
    build_source_route_package,
    evaluate_source_quality_gate,
)
from chem_compute_ops import (
    TaskCenterAdmissionRequest,
    admit_task_graph_to_task_center,
    build_local_execution_readiness_package,
    explain_task_center_admission_state,
)
from chem_compute_vasp import (
    VASP_DRY_RUN_METHOD_PROFILE,
    VaspInputPreviewReceipt,
    VaspTaskFamily,
    VaspTaskFamilyIntakeRequest,
    classify_vasp_task_family,
    create_vasp_engine,
)

FORBIDDEN_OUTPUTS = {
    "RunHandle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def _explicit_adsorption_scientific_decisions() -> dict[str, object]:
    fixture_path = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "campaign"
        / "method_modeling_parameter_adsorption.json"
    )
    payload = json.loads(fixture_path.read_text(encoding="utf-8"))["payload"]
    return {
        "method_decision": MethodDecisionModel.model_validate(payload["method_decision"]),
        "modeling_decision": ModelingDecisionModel.model_validate(payload["modeling_decision"]),
        "parameter_decision_set": ParameterDecisionSetModel.model_validate(
            payload["parameter_decision_set"]
        ),
    }


FORBIDDEN_SIDE_EFFECTS = {
    "network_call",
    "remote_scheduler_submit",
    "filesystem_write_outside_declared_temp_fixture",
    "ledger_mutation_without_authorization",
    "claim_release",
    "capability_registry_promotion",
}


def _adsorption_question() -> ResearchQuestionModel:
    return build_research_question_from_mission(
        {
            "mission_id": "mission.adsorption.co2.ni111",
            "user_goal_text": "Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
            "source_refs": ["source:user-goal.mission.adsorption.co2.ni111"],
            "operator_ref": "operator:test-suite",
            "method_refs": ["method:research-question-normalization.v1"],
            "evidence_refs": ["evidence:intake.mission.adsorption.co2.ni111"],
        }
    )


def _source_route_package_for_question(question: ResearchQuestionModel) -> object:
    return build_source_route_package(
        {
            "route_id": f"source-route.{question.research_question_id}",
            "research_question_ref": question.research_question_id,
            "query_intent": "Find method and parameter evidence.",
            "provider_candidates": ["provider.crossref", "provider.openalex"],
            "source_candidates": [
                {
                    "source_ref": question.source_refs[0],
                    "source_type": "journal-article",
                    "evidence_role": "intake_source",
                },
                {
                    "source_ref": "doi:10.1038/s41929-023-01008-0",
                    "source_type": "journal-article",
                    "evidence_role": "method",
                },
                {
                    "source_ref": "docs:engine-method-parameters",
                    "source_type": "official-documentation",
                    "evidence_role": "parameter",
                },
            ],
            "tool_capability_refs": [
                "tool-audit:vasp",
                "tool-audit:gaussian",
                "tool-audit:md",
                "tool-audit:ml",
            ],
            "old_project_refs": ["legacy.route.reference"],
        }
    )


def _source_quality_gate_for_question(question: ResearchQuestionModel) -> object:
    return evaluate_source_quality_gate(
        SourceQualityGateRequest(route_package=_source_route_package_for_question(question))
    )


def _context_for_question(question: ResearchQuestionModel) -> ResearchContextPackageModel:
    return build_research_context_package(
        {
            "research_question": question,
            "source_needs": infer_source_needs_for_research_question(question),
            "source_quality_gate": _source_quality_gate_for_question(question),
            "tool_capability_refs": [
                "tool-audit:vasp",
                "tool-audit:gaussian",
                "tool-audit:md",
                "tool-audit:ml",
            ],
            "old_project_refs": ["legacy.route.reference"],
        }
    )


def _research_decision_chain_for_adsorption() -> tuple[
    ResearchDecisionPackageModel,
    MethodModelingParameterDecisionModel,
]:
    question = _adsorption_question()
    context = _context_for_question(question)
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
        }
    )
    score_matrix = score_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
        }
    )
    selected_workflow = select_candidate_workflow({"workflow_score_matrix": score_matrix})
    method_parameter_decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **_explicit_adsorption_scientific_decisions(),
        }
    )
    package = compile_research_decision_package(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "workflow_score_matrix": score_matrix,
            "selected_workflow_decision": selected_workflow,
            "method_modeling_parameter_decision": method_parameter_decision,
        }
    )
    package = bind_research_decision_evidence(
        {
            "research_decision_package": package,
            "research_context_package": context,
            "method_modeling_parameter_decision": method_parameter_decision,
            "source_route_packages": [_source_route_package_for_question(question)],
            "evidence_package_refs": ["evidence-package.vasp-preview.adsorption"],
            "evidence_record_refs": ["evidence-record.vasp-preview.adsorption"],
            "claim_qualification_ref": "claim.qualification.vasp-preview.adsorption",
            "recovery_refs": ["recovery-plan.vasp-preview.adsorption.v1"],
            "provenance_refs": ["provenance-graph.vasp-preview.adsorption.v1"],
        }
    )
    return package, method_parameter_decision


def _rehashed_bound_package(
    package: ResearchDecisionPackageModel,
    **updates: object,
) -> ResearchDecisionPackageModel:
    payload = package.model_dump(mode="json") | updates
    payload.pop("evidence_binding_sha256")
    canonical = json.dumps(
        payload,
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    payload["evidence_binding_sha256"] = sha256(canonical).hexdigest()
    return ResearchDecisionPackageModel.model_validate(payload)


def _bridge_request(**overrides: Any) -> VaspPreviewBridgeRequest:
    package, method_parameter_decision = _research_decision_chain_for_adsorption()
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    task_graph = compile_task_graph_from_research_decision({"research_decision_package": package})
    task_family_decision = classify_vasp_task_family(
        VaspTaskFamilyIntakeRequest(
            request_id="vasp-task-family.adsorption.bridge",
            mission_ref=package.research_question_ref,
            goal_summary="Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
        )
    )
    payload = {
        "request_id": "vasp-input-preview.adsorption.bridge",
        "research_decision_package": package,
        "campaign_spec": campaign_spec,
        "task_graph": task_graph,
        "method_modeling_parameter_decision": method_parameter_decision,
        "task_family_decision": task_family_decision,
        "authorization_ticket_ref": "authorization.ticket.fixture",
        "periodic_structure_ref": "structure.ni111.co2.fixture",
        "operator_ref": "operator.codex.fixture",
    }
    payload.update(overrides)
    return VaspPreviewBridgeRequest(**payload)


def _readiness_for_bridge_request(
    request: VaspPreviewBridgeRequest,
    *,
    authorization_ticket_refs: list[str] | None = None,
) -> Any:
    admission_request = TaskCenterAdmissionRequest(
        admission_id="taskcenter.admission.vasp-preview.bridge",
        research_decision_package_ref=(
            request.research_decision_package.research_decision_package_id
        ),
        research_decision_package=request.research_decision_package,
        campaign_spec=request.campaign_spec,
        task_graph=request.task_graph,
        campaign_ref=request.campaign_spec.campaign_id,
        task_graph_ref=request.task_graph.task_graph_id,
        task_node_refs=[node.node_id for node in request.task_graph.nodes if node.is_executable],
        node_payloads=request.campaign_spec.domain_nodes,
        authorization_ticket_refs=(
            authorization_ticket_refs
            if authorization_ticket_refs is not None
            else [request.authorization_ticket_ref]
        ),
        artifact_expectation_refs=request.campaign_spec.domain_nodes[0][
            "artifact_expectation_refs"
        ],
        provenance_expectation_refs=request.research_decision_package.provenance_refs,
        evidence_expectation_refs=request.campaign_spec.domain_nodes[0][
            "evidence_expectation_refs"
        ],
        operator=request.operator_ref or "operator.codex.fixture",
    )
    admission = admit_task_graph_to_task_center(admission_request)
    explanation = explain_task_center_admission_state(admission)
    return build_local_execution_readiness_package(
        research_decision_package=request.research_decision_package,
        campaign_spec=request.campaign_spec,
        task_graph=request.task_graph,
        admission=admission,
        state_explanation=explanation,
    )


def _vasp_dry_run_authorization() -> ComputeAuthorization:
    purpose = "Validate readiness-gated VASP preview dry-run binding without external compute."
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="auth.ticket.campaign.vasp.preview.bridge",
            approval_decision_ref="approval.decision.campaign.vasp.preview.bridge",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=["noop_runner_admission"],
            runner_profile_refs=["local.noop"],
            allowed_commands=[
                "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
                "required-input: POSCAR",
                "required-input: INCAR",
                "required-input: KPOINTS",
                "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
            ],
            resource_limits={
                "plugins": ["vasp.default"],
                "max_walltime_minutes": 5,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0,
            },
            target_environment="local",
            stop_conditions=["any external command requested"],
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
    )
    return build_compute_authorization_from_ticket(
        ticket,
        operator="assistant",
        purpose=purpose,
    )


def _vasp_materialization_authorization() -> ComputeAuthorization:
    purpose = "Validate VASP materialization preflight boundary without file writes."
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id=("auth.ticket.campaign.vasp.materialization.preview.bridge"),
            approval_decision_ref=(
                "approval.decision.campaign.vasp.materialization.preview.bridge"
            ),
            side_effect_level=SideEffectLevel.P3,
            allowed_actions=["vasp.input.materialize"],
            runner_profile_refs=["local.noop"],
            allowed_commands=["vasp.input.materialize"],
            resource_limits={
                "plugins": ["vasp.default"],
                "max_walltime_minutes": 5,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0,
            },
            target_environment="local",
            stop_conditions=["stop before filesystem materialization"],
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
    )
    return build_compute_authorization_from_ticket(
        ticket,
        operator="assistant",
        purpose=purpose,
    )


def _assert_forbidden_keys_absent(payload: Any) -> None:
    if isinstance(payload, dict):
        assert not (set(payload) & FORBIDDEN_OUTPUTS)
        assert not (set(payload) & FORBIDDEN_SIDE_EFFECTS)
        for value in payload.values():
            _assert_forbidden_keys_absent(value)
    elif isinstance(payload, list):
        for item in payload:
            _assert_forbidden_keys_absent(item)


def test_vasp_preview_bridge_compiles_receipt_from_research_decision_objects() -> None:
    request = _bridge_request()

    receipt = compile_vasp_preview_from_research_decision(request)
    dumped = receipt.model_dump(mode="json")
    roles = {item.relative_path: item for item in receipt.input_role_previews}

    assert isinstance(receipt, VaspInputPreviewReceipt)
    assert receipt.preview_receipt_id == "vasp-input-preview.adsorption.bridge.receipt"
    assert receipt.task_family == VaspTaskFamily.ADSORPTION
    assert (
        receipt.research_decision_package_ref
        == request.research_decision_package.research_decision_package_id
    )
    assert receipt.task_graph_ref == request.task_graph.task_graph_id
    assert (
        receipt.method_decision_ref
        == request.method_modeling_parameter_decision.method_decision.method_decision_id
    )
    assert (
        receipt.modeling_decision_ref
        == request.method_modeling_parameter_decision.modeling_decision.modeling_decision_id
    )
    assert receipt.parameter_decision_set_refs == [
        request.method_modeling_parameter_decision.parameter_decision_set.parameter_decision_set_id
    ]
    assert (
        receipt.method_profile_ref
        == request.method_modeling_parameter_decision.method_decision.method_profile_ref
    )
    assert receipt.authorization_ticket_ref == "authorization.ticket.fixture"
    assert receipt.periodic_structure_ref == "structure.ni111.co2.fixture"
    assert receipt.source_refs == (
        request.method_modeling_parameter_decision.method_decision.method_source_refs
    )
    assert set(roles) == {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    assert all(item.would_write is False for item in receipt.input_role_previews)
    assert receipt.writes_files is False
    assert receipt.creates_run_directory is False
    assert receipt.final_input_approved is False
    assert receipt.rejected_remote_execution is True
    assert "run_directory" not in dumped
    assert "workdir" not in dumped
    _assert_forbidden_keys_absent(dumped)


def test_vasp_structure_review_decision_is_projected_from_verified_campaign_objects() -> None:
    request = _bridge_request()

    decision = derive_vasp_structure_review_decision_from_research_decision(request)
    modeling_decision = request.method_modeling_parameter_decision.modeling_decision

    assert decision.computational_task_family == VaspTaskFamily.ADSORPTION
    assert decision.geometry_review_profile.value == "adsorption"
    assert decision.task_graph_ref.ref_id == request.task_graph.task_graph_id
    assert decision.task_graph_ref.ref_type == "task_graph"
    assert decision.modeling_decision_ref.ref_id == modeling_decision.modeling_decision_id
    assert decision.modeling_decision_ref.ref_type == "modeling_decision"
    assert decision.task_family_decision_ref.ref_id == request.task_family_decision.decision_id
    assert decision.parent_structure_ref is not None
    assert decision.parent_structure_ref.ref_id == modeling_decision.surface_model["slab_ref"]
    assert decision.parent_structure_ref.ref_type == "canonical_structure"


def test_vasp_structure_review_projection_is_a_public_campaign_export() -> None:
    campaign = importlib.import_module("chem_compute_campaign")

    assert "derive_vasp_structure_review_decision_from_research_decision" in campaign.__all__
    assert (
        campaign.derive_vasp_structure_review_decision_from_research_decision
        is derive_vasp_structure_review_decision_from_research_decision
    )
    assert "build_vasp_structure_review_task_context_from_task_center_readiness" in campaign.__all__
    assert (
        campaign.build_vasp_structure_review_task_context_from_task_center_readiness
        is build_vasp_structure_review_task_context_from_task_center_readiness
    )
    assert "deliver_vasp_candidate_from_task_center_readiness" in campaign.__all__
    assert (
        campaign.deliver_vasp_candidate_from_task_center_readiness
        is deliver_vasp_candidate_from_task_center_readiness
    )


def test_candidate_delivery_registers_authority_context_then_triggers_by_task_ref(
    tmp_path: Path,
) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)
    candidate = tmp_path / "POSCAR"
    candidate.write_text(
        "Si\n1\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n",
        encoding="utf-8",
    )

    class RecordingRuntime:
        def __init__(self) -> None:
            self.registered_contexts: list[Any] = []
            self.candidate_calls: list[dict[str, Any]] = []

        def register_task_context(self, context: Any) -> Any:
            self.registered_contexts.append(context)
            return context

        def candidate_ready(self, **kwargs: Any) -> str:
            self.candidate_calls.append(kwargs)
            return "prepared"

    runtime = RecordingRuntime()
    gate_request = VaspPreviewReadinessGateRequest(
        bridge_request=request,
        task_center_readiness=readiness,
    )
    result = deliver_vasp_candidate_from_task_center_readiness(
        gate_request,
        candidate_locator=candidate,
        review_runtime=runtime,
    )

    expected_context = build_vasp_structure_review_task_context_from_task_center_readiness(
        gate_request
    )
    assert result == "prepared"
    assert runtime.registered_contexts == [expected_context]
    assert len(runtime.candidate_calls) == 1
    assert runtime.candidate_calls[0] == {
        "task_ref": expected_context.task_ref,
        "candidate_locator": candidate.resolve(),
    }
    assert expected_context.decision.geometry_review_profile.value == "adsorption"
    assert expected_context.decision.computational_task_family == VaspTaskFamily.ADSORPTION
    assert expected_context.task_center_readiness_ref.ref_id == (readiness.readiness_package_id)
    assert expected_context.task_center_readiness_sha256 == canonical_model_sha256(readiness)


def test_candidate_delivery_preserves_ordered_neb_image_sources(
    tmp_path: Path,
) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)
    sources = []
    for image_id, role in (("00", "initial"), ("01", "internal"), ("02", "final")):
        candidate = tmp_path / image_id / "POSCAR"
        candidate.parent.mkdir()
        candidate.write_text(
            "Si\n1\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n",
            encoding="utf-8",
        )
        sources.append(
            StructureReviewImageSource(
                image_id=image_id,
                role=role,
                raw_source_locator=str(candidate),
            )
        )

    class RecordingRuntime:
        def __init__(self) -> None:
            self.candidate_calls: list[dict[str, Any]] = []

        def register_task_context(self, context: Any) -> Any:
            return context

        def candidate_ready(self, **kwargs: Any) -> str:
            self.candidate_calls.append(kwargs)
            return "prepared"

    runtime = RecordingRuntime()
    gate_request = VaspPreviewReadinessGateRequest(
        bridge_request=request,
        task_center_readiness=readiness,
    )
    image_sources = tuple(sources)

    result = deliver_vasp_candidate_from_task_center_readiness(
        gate_request,
        candidate_locator=image_sources,
        review_runtime=runtime,
    )

    expected_context = build_vasp_structure_review_task_context_from_task_center_readiness(
        gate_request
    )
    assert result == "prepared"
    assert runtime.candidate_calls == [
        {
            "task_ref": expected_context.task_ref,
            "candidate_locator": image_sources,
        }
    ]


def test_readiness_gated_vasp_preview_bridge_compiles_from_admitted_readiness() -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)

    receipt = compile_vasp_preview_from_task_center_readiness(
        VaspPreviewReadinessGateRequest(
            bridge_request=request,
            task_center_readiness=readiness,
        )
    )

    assert isinstance(receipt, VaspInputPreviewReceipt)
    assert receipt.request_id == "domain_task_plan"
    assert receipt.preview_receipt_id == "domain_task_plan.receipt"
    assert receipt.research_decision_package_ref == readiness.research_decision_package_ref
    assert receipt.task_graph_ref == readiness.task_graph_ref
    assert receipt.authorization_ticket_ref == request.authorization_ticket_ref
    assert receipt.rejected_remote_execution is True
    assert receipt.final_input_approved is False
    assert receipt.writes_files is False
    assert receipt.creates_run_directory is False


def test_campaign_dry_run_resolves_readiness_gated_vasp_preview(tmp_path) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)
    engine = create_vasp_engine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id=engine.engine_id)
    task = CalculationTask(
        task_id="task.campaign.vasp.preview.bridge",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        campaign_id=request.campaign_spec.campaign_id,
        requested_properties=["dry_run_input_wiring"],
    )

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id=request.campaign_spec.campaign_id,
            hypothesis_id="hypothesis.vasp.preview.bridge",
            hypothesis_text="Readiness-gated VASP preview should enter dry-run evidence.",
            task=task,
            engine_id=engine.engine_id,
            claim_text="Readiness-gated VASP preview metadata is inspectable.",
            vasp_preview_readiness_gate=VaspPreviewReadinessGateRequest(
                bridge_request=request,
                task_center_readiness=readiness,
            ),
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_vasp_dry_run_authorization(),
        workdir=tmp_path,
    )

    assert receipt.task_center_readiness == readiness
    assert isinstance(receipt.vasp_input_preview, VaspInputPreviewReceipt)
    assert (
        receipt.evidence_record.metadata["task_center_readiness"]["readiness_package_id"]
        == readiness.readiness_package_id
    )
    assert (
        receipt.evidence_record.metadata["vasp_input_preview"]["research_decision_package_ref"]
        == request.research_decision_package.research_decision_package_id
    )
    assert (
        receipt.evidence_record.metadata["vasp_input_preview"]["authorization_ticket_ref"]
        == request.authorization_ticket_ref
    )
    assert receipt.evidence_record.metadata["vasp_input_preview"]["writes_files"] is False
    assert receipt.evidence_record.metadata["vasp_input_preview"]["final_input_approved"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_readiness_gated_preflight_matches_runner_admission(
    tmp_path,
) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)
    engine = create_vasp_engine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id=engine.engine_id)
    task = CalculationTask(
        task_id="domain_task_plan",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        campaign_id=request.campaign_spec.campaign_id,
        requested_properties=["dry_run_input_wiring"],
    )

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id=request.campaign_spec.campaign_id,
            hypothesis_id="hypothesis.vasp.preview.bridge.preflight",
            hypothesis_text=("Readiness-gated VASP preflight should align with runner admission."),
            task=task,
            engine_id=engine.engine_id,
            claim_text="Aligned VASP preflight remains preview-only.",
            vasp_preview_readiness_gate=VaspPreviewReadinessGateRequest(
                bridge_request=request,
                task_center_readiness=readiness,
            ),
            vasp_materialization_authorization=_vasp_materialization_authorization(),
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_vasp_dry_run_authorization(),
        workdir=tmp_path,
    )

    gate = receipt.evidence_record.metadata["vasp_preflight_runner_admission_gate"]
    assert gate["status"] == "pass"
    assert gate["preflight_task_id"] == task.task_id
    assert gate["runner_admission_task_id"] == task.task_id
    assert gate["runner_dispatch_permitted"] is False
    assert gate["final_input_compiler_permitted"] is False
    assert gate["materialization_permitted"] is False
    assert gate["blockers"] == []
    assert (
        receipt.local_evidence_package.context_metadata["vasp_preflight_runner_admission_gate"]
        == gate
    )
    assert list(tmp_path.iterdir()) == []


def test_campaign_cli_payload_resolves_readiness_gated_vasp_preview(tmp_path) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)

    payload = build_campaign_dry_run_cli_payload(
        campaign_id=request.campaign_spec.campaign_id,
        hypothesis_id="hypothesis.cli.vasp.preview.bridge",
        hypothesis_text="Readiness-gated VASP preview should enter CLI dry-run output.",
        claim_text="Readiness-gated VASP preview metadata is serialized.",
        literature_query="dry run oxide catalysis",
        task_id="task.cli.vasp.preview.bridge",
        workdir=tmp_path,
        vasp_preview_readiness_gate=VaspPreviewReadinessGateRequest(
            bridge_request=request,
            task_center_readiness=readiness,
        ),
    )

    assert (
        payload["task_center_readiness"]["readiness_package_id"] == readiness.readiness_package_id
    )
    assert (
        payload["vasp_input_preview"]["research_decision_package_ref"]
        == request.research_decision_package.research_decision_package_id
    )
    assert (
        payload["vasp_input_preview"]["authorization_ticket_ref"]
        == request.authorization_ticket_ref
    )
    assert payload["vasp_input_preview"]["writes_files"] is False
    assert payload["vasp_input_preview"]["final_input_approved"] is False
    assert (
        payload["evidence"]["metadata"]["vasp_input_preview"]["authorization_ticket_ref"]
        == request.authorization_ticket_ref
    )
    assert payload["safety"]["external_compute"] is False
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_rejects_readiness_gate_campaign_mismatch(
    tmp_path,
) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)
    engine = create_vasp_engine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id=engine.engine_id)
    task = CalculationTask(
        task_id="task.campaign.vasp.preview.bridge",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        campaign_id="campaign.other",
        requested_properties=["dry_run_input_wiring"],
    )

    with pytest.raises(ValueError, match="campaign_id"):
        orchestrate_campaign_dry_run(
            CampaignDryRunSpec(
                campaign_id="campaign.other",
                hypothesis_id="hypothesis.vasp.preview.bridge",
                hypothesis_text="Mismatched preview gate should be rejected.",
                task=task,
                engine_id=engine.engine_id,
                claim_text="Mismatched readiness-gated preview must not bind.",
                vasp_preview_readiness_gate=VaspPreviewReadinessGateRequest(
                    bridge_request=request,
                    task_center_readiness=readiness,
                ),
            ),
            plugin_registry=registry,
            runner=runner,
            authorization=_vasp_dry_run_authorization(),
            workdir=tmp_path,
        )


def test_campaign_cli_payload_rejects_ambiguous_supplied_preview_with_gate(
    tmp_path,
) -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request)
    gate_request = VaspPreviewReadinessGateRequest(
        bridge_request=request,
        task_center_readiness=readiness,
    )
    preview = compile_vasp_preview_from_task_center_readiness(gate_request)

    with pytest.raises(ValueError, match="vasp_input_preview"):
        build_campaign_dry_run_cli_payload(
            campaign_id=request.campaign_spec.campaign_id,
            hypothesis_id="hypothesis.cli.vasp.preview.bridge",
            hypothesis_text="Ambiguous VASP preview inputs should be rejected.",
            claim_text="Ambiguous VASP preview metadata must not bind.",
            literature_query="dry run oxide catalysis",
            task_id="task.cli.vasp.preview.bridge",
            workdir=tmp_path,
            vasp_input_preview=preview,
            vasp_preview_readiness_gate=gate_request,
        )


def test_readiness_gated_vasp_preview_bridge_rejects_blocked_readiness() -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(request, authorization_ticket_refs=[])

    with pytest.raises(ValueError, match="TaskCenter readiness must be admitted"):
        compile_vasp_preview_from_task_center_readiness(
            VaspPreviewReadinessGateRequest(
                bridge_request=request,
                task_center_readiness=readiness,
            )
        )


def test_readiness_gated_vasp_preview_bridge_rejects_authorization_mismatch() -> None:
    request = _bridge_request()
    readiness = _readiness_for_bridge_request(
        request,
        authorization_ticket_refs=["authorization.ticket.other"],
    )

    with pytest.raises(ValueError, match="authorization_ticket_ref"):
        compile_vasp_preview_from_task_center_readiness(
            VaspPreviewReadinessGateRequest(
                bridge_request=request,
                task_center_readiness=readiness,
            )
        )


def test_vasp_preview_bridge_rejects_mismatched_task_graph_ref() -> None:
    request = _bridge_request()
    mismatched_campaign_spec = request.campaign_spec.model_copy(
        update={"task_graph_ref": "task-graph.other"}
    )

    with pytest.raises(ValueError, match="task_graph_ref"):
        VaspPreviewBridgeRequest(
            **request.model_dump(exclude={"campaign_spec"}),
            campaign_spec=mismatched_campaign_spec,
        )


def test_vasp_preview_bridge_rejects_different_valid_bound_package() -> None:
    request = _bridge_request()
    other_package = _rehashed_bound_package(
        request.research_decision_package,
        recovery_refs=["recovery-plan.vasp-preview.other.v1"],
    )

    with pytest.raises(ValueError, match="source_package_sha256"):
        VaspPreviewBridgeRequest(
            **request.model_dump(exclude={"research_decision_package"}),
            research_decision_package=other_package,
        )


def test_vasp_preview_bridge_revalidates_a_copied_request_at_compile_boundary() -> None:
    request = _bridge_request()
    other_package = _rehashed_bound_package(
        request.research_decision_package,
        recovery_refs=["recovery-plan.vasp-preview.other.v1"],
    )
    copied_request = request.model_copy(update={"research_decision_package": other_package})

    with pytest.raises(ValueError, match="source_package_sha256"):
        compile_vasp_preview_from_research_decision(copied_request)


def test_vasp_preview_bridge_rejects_unapproved_research_decision_package() -> None:
    request = _bridge_request()
    blocked_package = _rehashed_bound_package(
        request.research_decision_package,
        decision_approved_for_taskgraph=False,
    )

    with pytest.raises(ValueError, match="approved for TaskGraph"):
        VaspPreviewBridgeRequest(
            **request.model_dump(exclude={"research_decision_package"}),
            research_decision_package=blocked_package,
        )


def test_vasp_preview_bridge_rejects_method_ref_mismatch() -> None:
    request = _bridge_request()
    mismatched_method = request.method_modeling_parameter_decision.method_decision.model_copy(
        update={"method_decision_id": "method-decision.other"}
    )
    mismatched_decision = request.method_modeling_parameter_decision.model_copy(
        update={"method_decision": mismatched_method}
    )

    with pytest.raises(ValueError, match="method_decision_ref"):
        VaspPreviewBridgeRequest(
            **request.model_dump(exclude={"method_modeling_parameter_decision"}),
            method_modeling_parameter_decision=mismatched_decision,
        )
