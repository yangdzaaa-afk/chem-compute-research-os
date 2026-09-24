from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from chem_compute_campaign.research_decision import (
    MethodDecisionModel,
    ModelingDecisionModel,
    ParameterDecisionSetModel,
    ResearchDecisionPackageModel,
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
from chem_compute_core.contracts import DomainRef, WorkflowGraph, WorkflowNode
from chem_compute_ops.task_center import (
    TaskCenterAdmissionRequest,
    TaskCenterAdmissionState,
    admit_task_graph_to_task_center,
    build_local_execution_readiness_package,
    explain_task_center_admission_state,
)

from chem_compute_lit import (
    SourceQualityGateRequest,
    build_source_route_package,
    evaluate_source_quality_gate,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "ops" / "task_center_admission_minimal.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "final_domain_input",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}

READINESS_FORBIDDEN_OUTPUT_FIELDS = FORBIDDEN_OUTPUT_FIELDS | {
    "artifact_store_write",
    "capability_promotion",
    "claim_release",
    "evidence_ledger_write",
    "provenance_store_write",
    "runner_handle",
}


def _load_fixture() -> dict[str, Any]:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def _explicit_vasp_scientific_decisions(
    *,
    context: Any,
    selected_candidate: Any,
) -> dict[str, object]:
    method_source_refs = [
        str(record["source_ref"])
        for record in context.method_evidence
        if record.get("source_ref")
    ]
    parameter_source_ref = str(context.parameter_evidence[0]["source_ref"])
    method_profile_ref = selected_candidate.method_profile_candidates[0]
    parameter_values: dict[str, object] = {
        parameter_ref: f"explicit-value:{parameter_ref}"
        for parameter_ref in selected_candidate.parameter_decision_candidates
    }
    parameter_sources: dict[str, dict[str, object]] = {
        parameter_ref: {
            "source_ref": parameter_source_ref,
            "human_decision_ref": f"decision:test-suite.{parameter_ref}.v1",
        }
        for parameter_ref in selected_candidate.parameter_decision_candidates
    }
    return {
        "method_decision": MethodDecisionModel(
            method_decision_id=f"method-decision.{selected_candidate.workflow_id}",
            selected_workflow_ref=selected_candidate.workflow_id,
            selected_workflow_type=selected_candidate.workflow_type,
            method_profile_ref=method_profile_ref,
            method_family="vasp",
            method_source_refs=method_source_refs,
            decision_basis=["selected_workflow_decision", "explicit_method_decision"],
            rejected_method_profiles=selected_candidate.method_profile_candidates[1:],
            approval_required=False,
            forbidden_outputs=selected_candidate.forbidden_outputs,
        ),
        "modeling_decision": ModelingDecisionModel(
            modeling_decision_id=f"modeling-decision.{selected_candidate.workflow_id}",
            selected_workflow_ref=selected_candidate.workflow_id,
            selected_workflow_type=selected_candidate.workflow_type,
            system_model_type="slab",
            structure_refs=["structure:fixture.explicit-system.v1"],
            surface_model={"slab_ref": "structure:fixture.explicit-system.v1"},
            modeling_assumptions=selected_candidate.modeling_assumptions,
            modeling_basis_refs=[*method_source_refs, method_profile_ref],
            forbidden_outputs=selected_candidate.forbidden_outputs,
        ),
        "parameter_decision_set": ParameterDecisionSetModel(
            parameter_decision_set_id=(
                f"parameter-decisions.{selected_candidate.workflow_id}"
            ),
            selected_workflow_ref=selected_candidate.workflow_id,
            selected_workflow_type=selected_candidate.workflow_type,
            domain="vasp",
            parameter_values=parameter_values,
            parameter_sources=parameter_sources,
            confidence="medium",
            requires_preflight=True,
            requires_approval=False,
            forbidden_auto_upgrade=[
                "final_input_compilation",
                "execution_approval",
                "scientific_claim",
            ],
            forbidden_outputs=selected_candidate.forbidden_outputs,
        ),
    }


def _compiled_adsorption_package(
    *,
    recovery_ref: str = "recovery-plan.taskcenter.adsorption.v1",
) -> ResearchDecisionPackageModel:
    question = build_research_question_from_mission(
        {
            "mission_id": "mission.adsorption.co2.ni111",
            "user_goal_text": "Calculate CO2 adsorption energy on Ni(111) and report adsorption sites.",
            "source_refs": ["source:user-goal.mission.adsorption.co2.ni111"],
            "operator_ref": "operator:test-suite",
            "method_refs": ["method:research-question-normalization.v1"],
            "evidence_refs": ["evidence:intake.mission.adsorption.co2.ni111"],
        }
    )
    route_package = build_source_route_package(
        {
            "route_id": "source-route.taskcenter-admission",
            "research_question_ref": question.research_question_id,
            "query_intent": "Find method and parameter evidence for TaskCenter admission fixture.",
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
                    "source_ref": "docs:vasp-incar",
                    "source_type": "official-documentation",
                    "evidence_role": "parameter",
                },
            ],
            "tool_capability_refs": ["tool-audit:vasp", "tool-audit:crossref"],
        }
    )
    context = build_research_context_package(
        {
            "research_question": question,
            "source_needs": infer_source_needs_for_research_question(question),
            "source_quality_gate": evaluate_source_quality_gate(
                SourceQualityGateRequest(route_package=route_package)
            ),
            "tool_capability_refs": ["tool-audit:vasp", "tool-audit:crossref"],
        }
    )
    workflow_set = generate_candidate_workflows(
        {
            "research_question": question,
            "research_context_package": context,
            "candidate_route_types": ["vasp_surface_adsorption"],
            "manual_reproduction_mode": True,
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
    selected_candidate = workflow_set.candidates[0]
    method_parameter_decision = select_method_and_parameters(
        {
            "research_context_package": context,
            "candidate_workflow_set": workflow_set,
            "selected_workflow_decision": selected_workflow,
            **_explicit_vasp_scientific_decisions(
                context=context,
                selected_candidate=selected_candidate,
            ),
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
    return bind_research_decision_evidence(
        {
            "research_decision_package": package,
            "research_context_package": context,
            "method_modeling_parameter_decision": method_parameter_decision,
            "source_route_packages": [route_package],
            "evidence_package_refs": ["evidence-package.taskcenter.adsorption"],
            "evidence_record_refs": ["evidence-record.taskcenter.adsorption"],
            "claim_qualification_ref": "claim.qualification.taskcenter.adsorption",
            "recovery_refs": [recovery_ref],
            "provenance_refs": ["provenance-graph.taskcenter.adsorption.v1"],
        }
    )


def _admission_request_for_package(
    package: ResearchDecisionPackageModel,
    node_payloads: list[dict[str, Any]] | None = None,
) -> tuple[Any, Any, TaskCenterAdmissionRequest]:
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    task_graph = compile_task_graph_from_research_decision({"research_decision_package": package})
    payload = _load_fixture()["admission_request"]
    request = TaskCenterAdmissionRequest(
        **(
            payload
            | {
                "research_decision_package_ref": package.research_decision_package_id,
                "campaign_ref": campaign_spec.campaign_id,
                "task_graph_ref": task_graph.task_graph_id,
                "research_decision_package": package,
                "campaign_spec": campaign_spec,
                "task_graph": task_graph,
                "task_node_refs": [
                    node.node_id for node in task_graph.nodes if node.is_executable
                ],
                "node_payloads": node_payloads or campaign_spec.domain_nodes,
                "artifact_expectation_refs": campaign_spec.domain_nodes[0][
                    "artifact_expectation_refs"
                ],
                "provenance_expectation_refs": package.provenance_refs,
                "evidence_expectation_refs": campaign_spec.domain_nodes[0][
                    "evidence_expectation_refs"
                ],
            }
        )
    )
    return campaign_spec, task_graph, request


def test_fixture_admits_decision_gated_task_graph_without_forbidden_outputs() -> None:
    package = _compiled_adsorption_package()
    _campaign_spec, task_graph, request = _admission_request_for_package(package)

    admission = admit_task_graph_to_task_center(request)

    assert admission.admission_state == TaskCenterAdmissionState.ADMITTED
    assert admission.research_decision_package_ref == package.research_decision_package_id
    assert admission.task_graph_ref == task_graph.task_graph_id
    assert request.task_node_refs == ["domain_task_plan"]
    assert (
        admission.task_graph_contract_version
        == "chem_compute_campaign.research_decision_task_graph.v2"
    )
    assert admission.source_package_sha256 == task_graph.source_package_sha256
    assert admission.task_graph_sha256 == task_graph.graph_sha256
    assert admission.node_readiness["domain_task_plan"] == "admitted"
    assert admission.next_actions == ["await_taskcenter_persistence_slice"]
    assert admission.blockers == []
    assert admission.qualification_ceiling == "engineering_validation_only"
    assert admission.task_center_state_ref.startswith("taskcenter.state.")
    assert admission.forbidden_outputs == sorted(FORBIDDEN_OUTPUT_FIELDS)

    dumped = admission.model_dump()
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(dumped)


def test_task_center_admission_builds_state_explanation() -> None:
    package = _compiled_adsorption_package()
    _campaign_spec, task_graph, request = _admission_request_for_package(package)
    admission = admit_task_graph_to_task_center(request)

    explanation = explain_task_center_admission_state(admission)

    assert explanation.authoritative_ref == task_graph.task_graph_id
    assert explanation.state_family == "task_graph"
    assert explanation.previous_state == "validated"
    assert explanation.current_state == "ready_to_dispatch"
    assert explanation.actor == "assistant.fixture"
    assert explanation.blockers == []
    assert explanation.next_actions == ["await_taskcenter_persistence_slice"]
    assert explanation.evidence_refs == [
        "evidence.expectation.research-decision.rq.mission.adsorption.co2.ni111"
    ]
    assert explanation.qualification_ceiling == "engineering_validation"
    assert explanation.participant_status == {"taskcenter": "participating"}
    assert explanation.metadata["admission_id"] == "taskcenter.admission.adsorption.001"
    assert explanation.metadata["task_center_state_ref"].startswith("taskcenter.state.")
    assert explanation.metadata["node_readiness"]["domain_task_plan"] == "admitted"
    assert "research_decision_package" not in explanation.metadata["node_readiness"]
    dumped = explanation.model_dump()
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(dumped)


def test_task_center_admission_requires_research_decision_package_ref() -> None:
    package = _compiled_adsorption_package()
    campaign_spec, task_graph, _request = _admission_request_for_package(package)
    payload = _load_fixture()["admission_request"] | {
        "research_decision_package": package,
        "campaign_spec": campaign_spec,
        "task_graph": task_graph,
        "task_node_refs": [
            node.node_id for node in task_graph.nodes if node.is_executable
        ],
        "node_payloads": campaign_spec.domain_nodes,
        "artifact_expectation_refs": campaign_spec.domain_nodes[0][
            "artifact_expectation_refs"
        ],
        "provenance_expectation_refs": package.provenance_refs,
        "evidence_expectation_refs": campaign_spec.domain_nodes[0][
            "evidence_expectation_refs"
        ],
    }

    with pytest.raises(ValueError, match="research_decision_package_ref"):
        TaskCenterAdmissionRequest(**(payload | {"research_decision_package_ref": ""}))


def test_task_center_admission_rejects_handwritten_request_without_typed_inputs() -> None:
    payload = _load_fixture()["admission_request"]

    with pytest.raises(ValueError, match="research_decision_package"):
        TaskCenterAdmissionRequest(**payload)


def test_task_center_admission_rejects_metadata_losing_workflow_graph() -> None:
    package = _compiled_adsorption_package()
    _campaign_spec, task_graph, request = _admission_request_for_package(package)
    generic_graph = WorkflowGraph(
        graph_id=task_graph.task_graph_id,
        nodes=[
            WorkflowNode(
                node_id=node.node_id,
                task_ref=DomainRef(
                    ref_id=node.task_ref_id,
                    ref_type=node.task_ref_type,
                ),
                depends_on=node.depends_on,
            )
            for node in task_graph.nodes
        ],
        edges=[],
    )
    payload = dict(request.__dict__)
    payload["task_graph"] = generic_graph

    with pytest.raises(ValueError, match="ResearchDecisionTaskGraphModel"):
        TaskCenterAdmissionRequest(**payload)


def test_task_center_admission_revalidates_task_graph_hash() -> None:
    package = _compiled_adsorption_package()
    _campaign_spec, task_graph, request = _admission_request_for_package(package)
    payload = dict(request.__dict__)
    payload["task_graph"] = task_graph.model_copy(update={"graph_sha256": "0" * 64})

    with pytest.raises(ValueError, match="graph_sha256"):
        TaskCenterAdmissionRequest(**payload)


def test_task_center_admission_rejects_a_different_valid_source_package() -> None:
    package = _compiled_adsorption_package()
    replacement_package = _compiled_adsorption_package(
        recovery_ref="recovery-plan.taskcenter.adsorption.v2"
    )
    _campaign_spec, _task_graph, request = _admission_request_for_package(package)
    payload = dict(request.__dict__)
    payload["research_decision_package"] = replacement_package

    with pytest.raises(ValueError, match="source_package_sha256"):
        TaskCenterAdmissionRequest(**payload)


def test_task_center_admission_revalidates_a_copied_request_at_execution_boundary() -> None:
    package = _compiled_adsorption_package()
    replacement_package = _compiled_adsorption_package(
        recovery_ref="recovery-plan.taskcenter.adsorption.v2"
    )
    _campaign_spec, _task_graph, request = _admission_request_for_package(package)
    copied_request = request.model_copy(
        update={"research_decision_package": replacement_package}
    )

    with pytest.raises(ValueError, match="source_package_sha256"):
        admit_task_graph_to_task_center(copied_request)


def test_task_center_admission_blocks_nodes_missing_decision_refs() -> None:
    package = _compiled_adsorption_package()
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    node_payload = dict(campaign_spec.domain_nodes[0])
    node_payload.pop("parameter_decision_set_refs")
    _campaign_spec, _task_graph, request = _admission_request_for_package(
        package,
        node_payloads=[node_payload],
    )
    admission = admit_task_graph_to_task_center(request)

    assert admission.admission_state == TaskCenterAdmissionState.BLOCKED
    assert (
        f"missing_parameter_decision_set_ref:{node_payload['node_id']}"
        in admission.blockers
    )
    assert "node_payloads_not_campaign_bound" in admission.blockers
    assert admission.next_actions == ["return_to_research_decision_or_parameter_gate"]
    dumped = admission.model_dump()
    assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(dumped)

    explanation = explain_task_center_admission_state(admission)

    assert explanation.previous_state == "validated"
    assert explanation.current_state == "blocked"
    assert (
        f"missing_parameter_decision_set_ref:{node_payload['node_id']}"
        in explanation.blockers
    )
    assert explanation.next_actions == ["return_to_research_decision_or_parameter_gate"]
    assert explanation.participant_status == {"taskcenter": "failed"}
    assert explanation.metadata["admission_state"] == "blocked"


def test_local_execution_readiness_package_preserves_admitted_chain_refs() -> None:
    package = _compiled_adsorption_package()
    campaign_spec, task_graph, request = _admission_request_for_package(package)
    admission = admit_task_graph_to_task_center(request)
    explanation = explain_task_center_admission_state(admission)

    readiness = build_local_execution_readiness_package(
        research_decision_package=package,
        campaign_spec=campaign_spec,
        task_graph=task_graph,
        admission=admission,
        state_explanation=explanation,
    )

    assert (
        readiness.readiness_package_id
        == "local.execution_readiness.taskcenter.admission.adsorption.001"
    )
    assert readiness.closure_level == "L3_fixture_local_execution_readiness"
    assert readiness.admission_state == TaskCenterAdmissionState.ADMITTED
    assert readiness.dispatch_approval_state == "not_dispatch_approved"
    assert readiness.research_decision_package_ref == package.research_decision_package_id
    assert readiness.campaign_ref == campaign_spec.campaign_id
    assert readiness.task_graph_ref == task_graph.task_graph_id
    assert readiness.task_center_admission_ref == admission.admission_id
    assert readiness.task_center_state_ref == admission.task_center_state_ref
    assert (
        readiness.state_explanation_ref
        == "state.explanation.taskcenter.admission.adsorption.001"
    )
    assert readiness.state_explanation_current_state == "ready_to_dispatch"
    assert readiness.authorization_ticket_refs == request.authorization_ticket_refs
    assert readiness.artifact_expectation_refs == request.artifact_expectation_refs
    assert readiness.provenance_expectation_refs == request.provenance_expectation_refs
    assert readiness.evidence_expectation_refs == request.evidence_expectation_refs
    assert readiness.qualification_ceiling == "engineering_validation_only"
    assert readiness.next_actions == ["await_taskcenter_persistence_slice"]
    assert readiness.blockers == []
    assert readiness.node_readiness["domain_task_plan"] == "admitted"


def test_local_execution_readiness_package_preserves_blockers_and_next_actions() -> None:
    package = _compiled_adsorption_package()
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    blocked_node_payload = dict(campaign_spec.domain_nodes[0])
    blocked_node_payload.pop("parameter_decision_set_refs")
    blocked_node_id = blocked_node_payload["node_id"]
    campaign_spec, task_graph, request = _admission_request_for_package(
        package,
        node_payloads=[blocked_node_payload],
    )
    admission = admit_task_graph_to_task_center(request)
    explanation = explain_task_center_admission_state(admission)

    readiness = build_local_execution_readiness_package(
        research_decision_package=package,
        campaign_spec=campaign_spec,
        task_graph=task_graph,
        admission=admission,
        state_explanation=explanation,
    )

    assert readiness.admission_state == TaskCenterAdmissionState.BLOCKED
    assert readiness.state_explanation_current_state == "blocked"
    assert readiness.blockers == [
        f"missing_parameter_decision_set_ref:{blocked_node_id}",
        "node_payloads_not_campaign_bound",
    ]
    assert readiness.next_actions == ["return_to_research_decision_or_parameter_gate"]
    assert readiness.node_readiness[blocked_node_id] == "blocked"


def test_local_execution_readiness_package_omits_execution_outputs() -> None:
    package = _compiled_adsorption_package()
    campaign_spec, task_graph, request = _admission_request_for_package(package)
    admission = admit_task_graph_to_task_center(request)
    explanation = explain_task_center_admission_state(admission)

    readiness = build_local_execution_readiness_package(
        research_decision_package=package,
        campaign_spec=campaign_spec,
        task_graph=task_graph,
        admission=admission,
        state_explanation=explanation,
    )

    assert set(readiness.forbidden_outputs) == READINESS_FORBIDDEN_OUTPUT_FIELDS
    dumped = readiness.model_dump()
    assert READINESS_FORBIDDEN_OUTPUT_FIELDS.isdisjoint(dumped)


def test_task_center_admission_blocks_execution_ready_payloads() -> None:
    package = _compiled_adsorption_package()
    campaign_spec = compile_campaign_spec_from_research_decision(
        {"research_decision_package": package}
    )
    node_payload = campaign_spec.domain_nodes[0] | {
        "execution_approved": True,
        "final_domain_input_ready": True,
    }
    _campaign_spec, _task_graph, request = _admission_request_for_package(
        package,
        node_payloads=[node_payload],
    )
    admission = admit_task_graph_to_task_center(request)

    assert admission.admission_state == TaskCenterAdmissionState.BLOCKED
    assert (
        f"execution_approved_before_taskcenter_gate:{node_payload['node_id']}"
        in admission.blockers
    )
    assert (
        f"final_domain_input_ready_before_taskcenter_gate:{node_payload['node_id']}"
        in admission.blockers
    )
    assert "node_payloads_not_campaign_bound" in admission.blockers
    assert admission.next_actions == ["return_to_research_decision_or_parameter_gate"]
