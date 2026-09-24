from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest
from chem_compute_campaign.research_decision import (
    ResearchDecisionPackageModel,
    compile_campaign_spec_from_research_decision,
    compile_task_graph_from_research_decision,
)
from chem_compute_core.state_center import (
    StateTransitionRecordModel,
    StateTransitionRequest,
    build_state_explanation,
    record_state_transition,
)
from chem_compute_ops.task_center import (
    TaskCenterAdmissionRequest,
    admit_task_graph_to_task_center,
)

from chem_compute_core import SideEffectLevel
from chem_compute_ops import (
    DurableStateIntegrityError,
    PersistentTaskAuthority,
    PersistentTaskAuthorityIntegrityError,
    SqliteDurableStateStore,
    TaskCenterAdmissionRecordModel,
    authority_snapshot_ref,
)


def _package() -> ResearchDecisionPackageModel:
    fixture = (
        Path(__file__).resolve().parents[3]
        / "fixtures"
        / "campaign"
        / "research_decision_package_adsorption.json"
    )
    return ResearchDecisionPackageModel.model_validate(
        json.loads(fixture.read_text(encoding="utf-8"))["payload"]
    )


def _bundle() -> tuple[
    ResearchDecisionPackageModel, object, object, TaskCenterAdmissionRecordModel, object, object
]:
    package = _package()
    campaign = compile_campaign_spec_from_research_decision({"research_decision_package": package})
    task_graph = compile_task_graph_from_research_decision({"research_decision_package": package})
    domain_node = campaign.domain_nodes[0]
    request = TaskCenterAdmissionRequest(
        admission_id="admission.persisted.fixture",
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=task_graph,
        research_decision_package_ref=package.research_decision_package_id,
        campaign_ref=campaign.campaign_id,
        task_graph_ref=task_graph.task_graph_id,
        task_node_refs=[node.node_id for node in task_graph.nodes if node.is_executable],
        node_payloads=campaign.domain_nodes,
        authorization_ticket_refs=["authorization-ticket.persisted.fixture"],
        artifact_expectation_refs=domain_node["artifact_expectation_refs"],
        provenance_expectation_refs=package.provenance_refs,
        evidence_expectation_refs=domain_node["evidence_expectation_refs"],
        requested_side_effect_level=SideEffectLevel.P0,
        qualification_ceiling="engineering_validation_only",
        operator="operator.test",
    )
    admission = admit_task_graph_to_task_center(request)
    transition = record_state_transition(
        StateTransitionRequest(
            transition_id="transition.persisted.fixture",
            authoritative_ref=task_graph.task_graph_id,
            state_family="task_graph",
            previous_state="validated",
            current_state="ready_to_dispatch",
            actor="operator.test",
            next_actions=admission.next_actions,
            evidence_refs=admission.evidence_expectation_refs,
            metadata={"admission_id": admission.admission_id},
        )
    )
    return package, campaign, task_graph, admission, transition, build_state_explanation(transition)


def _write_snapshot(
    authority,
    package,
    campaign,
    task_graph,
    admission,
    transition,
    explanation,
    *,
    expected_revision=0,
):
    authority.write_task_center_admission(
        TaskCenterAdmissionRequest(
            admission_id=admission.admission_id,
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=task_graph,
            research_decision_package_ref=admission.research_decision_package_ref,
            campaign_ref=admission.campaign_ref,
            task_graph_ref=admission.task_graph_ref,
            task_node_refs=admission.task_node_refs,
            node_payloads=campaign.domain_nodes,
            authorization_ticket_refs=admission.authorization_ticket_refs,
            artifact_expectation_refs=admission.artifact_expectation_refs,
            provenance_expectation_refs=admission.provenance_expectation_refs,
            evidence_expectation_refs=admission.evidence_expectation_refs,
            requested_side_effect_level=admission.requested_side_effect_level,
            qualification_ceiling=admission.qualification_ceiling,
            operator=admission.operator,
        ),
        expected_revision=expected_revision,
        admission_entered_at=admission.entered_at,
    )
    authority.write_state_transition(transition)
    authority.write_state_explanation(explanation)
    return authority.write_authority_snapshot(
        research_decision_package=package,
        campaign_spec=campaign,
        task_graph=task_graph,
        admission=admission,
        transition=transition,
        explanation=explanation,
        expected_revision=expected_revision,
    )


def test_persistent_authority_reconstructs_atomic_snapshot_across_instances(tmp_path) -> None:
    database_path = tmp_path / "authority.sqlite3"
    authority = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)
    assert _write_snapshot(
        authority, package, campaign, task_graph, admission, transition, explanation
    ).record
    restored = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    snapshot = restored.read_authority_snapshot(
        admission.admission_id,
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(task_graph),
    )
    assert snapshot is not None
    assert snapshot.research_decision_package == package
    assert snapshot.campaign_spec == campaign
    assert snapshot.task_graph == task_graph
    assert snapshot.admission == admission
    assert snapshot.transition == transition
    assert snapshot.explanation == explanation


def test_snapshot_requires_durable_package_and_has_replay_conflict(tmp_path) -> None:
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority.sqlite3")
    )
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError, match="persisted ResearchDecisionPackage"
    ):
        _write_snapshot(
            authority, package, campaign, task_graph, admission, transition, explanation
        )
    authority.write_research_decision_package(package)
    first = _write_snapshot(
        authority, package, campaign, task_graph, admission, transition, explanation
    )
    replay = _write_snapshot(
        authority, package, campaign, task_graph, admission, transition, explanation
    )
    assert first.record == replay.record
    assert replay.status.value == "idempotent_replay"
    conflict = _write_snapshot(
        authority,
        package,
        campaign,
        task_graph,
        admission.model_copy(update={"entered_at": admission.entered_at + timedelta(seconds=1)}),
        transition,
        explanation,
    )
    assert conflict.status.value == "conflict"


def test_snapshot_requires_independent_task_and_state_records(tmp_path) -> None:
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority.sqlite3")
    )
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError, match="TaskCenter admission"
    ):
        authority.write_authority_snapshot(
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=task_graph,
            admission=admission,
            transition=transition,
            explanation=explanation,
        )


def test_forbidden_state_and_tamper_are_rejected(tmp_path) -> None:
    database_path = tmp_path / "authority.sqlite3"
    store = SqliteDurableStateStore(database_path=database_path)
    authority = PersistentTaskAuthority(store=store)
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    forbidden_payload = transition.model_dump()
    forbidden_payload["current_state"] = "final_success"
    forbidden = StateTransitionRecordModel.model_construct(**forbidden_payload)
    with pytest.raises(PersistentTaskAuthorityIntegrityError):
        authority.write_state_transition(forbidden)
    authority.write_research_decision_package(package)
    _write_snapshot(authority, package, campaign, task_graph, admission, transition, explanation)
    with sqlite3.connect(database_path) as connection, connection:
        connection.execute(
            "update durable_state_records set payload_json = ? where scope = ?",
            (
                '{"contract_version":"chem_compute_ops.persistent_task_authority.v1","object_type":"PersistentTaskAuthoritySnapshot","object":{},"object_sha256":"'
                + "0" * 64
                + '"}',
                "research_task_authority",
            ),
        )
    with pytest.raises(DurableStateIntegrityError, match="integrity"):
        authority.read_authority_snapshot(
            admission.admission_id,
            package_model_type=ResearchDecisionPackageModel,
            campaign_model_type=type(campaign),
            task_graph_model_type=type(task_graph),
        )


def test_snapshot_revalidates_admission_state_transition_and_source_binding(tmp_path) -> None:
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority.sqlite3")
    )
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)

    forged_admission = admission.model_copy(update={"authorization_ticket_refs": []})
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="admission"):
        authority.write_authority_snapshot(
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=task_graph,
            admission=forged_admission,
            transition=transition,
            explanation=explanation,
        )

    forbidden_payload = transition.model_dump()
    forbidden_payload["current_state"] = "final_success"
    forbidden_transition = StateTransitionRecordModel.model_construct(**forbidden_payload)
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="state"):
        authority.write_authority_snapshot(
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=task_graph,
            admission=admission,
            transition=forbidden_transition,
            explanation=explanation,
        )

    forged_graph = task_graph.model_copy(update={"source_package_sha256": "0" * 64})
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError, match="model failed canonical revalidation"
    ):
        authority.write_authority_snapshot(
            research_decision_package=package,
            campaign_spec=campaign,
            task_graph=forged_graph,
            admission=admission,
            transition=transition,
            explanation=explanation,
        )


def test_authority_snapshot_ref_restores_immutable_revision_history(tmp_path) -> None:
    database_path = tmp_path / "authority-history.sqlite3"
    authority = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)
    first = _write_snapshot(
        authority, package, campaign, task_graph, admission, transition, explanation
    )
    updated_admission = admission.model_copy(
        update={"entered_at": admission.entered_at + timedelta(seconds=1)}
    )
    second = _write_snapshot(
        authority,
        package,
        campaign,
        task_graph,
        updated_admission,
        transition,
        explanation,
        expected_revision=1,
    )
    assert first.record is not None and second.record is not None
    restored = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    revision_one = restored.read_authority_snapshot(
        authority_snapshot_ref(admission.admission_id, 1),
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(task_graph),
    )
    revision_two = restored.read_authority_snapshot(
        authority_snapshot_ref(admission.admission_id, 2),
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(task_graph),
    )
    assert revision_one is not None and revision_two is not None
    assert revision_one.revision == 1
    assert revision_two.revision == 2
    assert revision_one.admission.entered_at != revision_two.admission.entered_at
