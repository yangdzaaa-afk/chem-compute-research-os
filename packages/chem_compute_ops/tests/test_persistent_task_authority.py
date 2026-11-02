from __future__ import annotations

import json
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_campaign.research_decision import (
    ResearchDecisionPackageModel,
    compile_campaign_spec_from_research_decision,
    compile_task_graph_from_research_decision,
)
from chem_compute_core.contracts import ArtifactRole
from chem_compute_core.durable_state import (
    DurableStateKey,
    DurableStateWriteRequest,
    durable_state_payload_sha256,
)
from chem_compute_core.execution_lifecycle import CollectedArtifactIdentity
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

from chem_compute_core import (
    CanonicalExecutionChain,
    DomainRef,
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
    SideEffectLevel,
)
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
            current_state="persistence_pending",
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


def _admission_request(package, campaign, task_graph, admission) -> TaskCenterAdmissionRequest:
    domain_node = campaign.domain_nodes[0]
    return TaskCenterAdmissionRequest(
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
        artifact_expectation_refs=domain_node["artifact_expectation_refs"],
        provenance_expectation_refs=admission.provenance_expectation_refs,
        evidence_expectation_refs=admission.evidence_expectation_refs,
        requested_side_effect_level=admission.requested_side_effect_level,
        qualification_ceiling=admission.qualification_ceiling,
        operator=admission.operator,
    )


def test_task_center_authority_chain_persists_and_rebuilds_across_instances(tmp_path) -> None:
    database_path = tmp_path / "authority-chain.sqlite3"
    authority = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    package, campaign, task_graph, admission, _, _ = _bundle()
    authority.write_research_decision_package(package)
    result = authority.write_task_center_authority_chain(
        _admission_request(package, campaign, task_graph, admission)
    )
    assert result.admission.admission_id == admission.admission_id
    assert result.transition.current_state == "persistence_pending"
    assert result.explanation.current_state == "persistence_pending"
    assert result.snapshot_receipt.record is not None
    restored = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=database_path)
    ).read_authority_snapshot(
        admission.admission_id,
        package_model_type=ResearchDecisionPackageModel,
        campaign_model_type=type(campaign),
        task_graph_model_type=type(task_graph),
    )
    assert restored is not None
    assert restored.admission == result.admission
    assert restored.transition == result.transition
    assert restored.explanation == result.explanation


def test_task_center_authority_chain_requires_durable_package(tmp_path) -> None:
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority-chain.sqlite3")
    )
    package, campaign, task_graph, admission, _, _ = _bundle()
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError, match="persisted ResearchDecisionPackage"
    ):
        authority.write_task_center_authority_chain(
            _admission_request(package, campaign, task_graph, admission)
        )


def test_task_center_authority_chain_fails_closed_on_intermediate_write(tmp_path) -> None:
    class FailingAuthority(PersistentTaskAuthority):
        def write_state_transition(self, *args, **kwargs):
            raise RuntimeError("injected transition failure")

    database_path = tmp_path / "authority-chain.sqlite3"
    authority = FailingAuthority(store=SqliteDurableStateStore(database_path=database_path))
    package, campaign, task_graph, admission, _, _ = _bundle()
    authority.write_research_decision_package(package)
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError,
        match="StateCenter transition write failed",
    ):
        authority.write_task_center_authority_chain(
            _admission_request(package, campaign, task_graph, admission)
        )
    assert authority.read_task_center_admission(admission.admission_id) is not None
    assert authority.read_state_transition(f"state.transition.{admission.admission_id}") is None


def test_task_center_authority_chain_rejects_revision_conflict(tmp_path) -> None:
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority-chain.sqlite3")
    )
    package, campaign, task_graph, admission, _, _ = _bundle()
    authority.write_research_decision_package(package)
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError,
        match="TaskCenter admission write conflicted",
    ):
        authority.write_task_center_authority_chain(
            _admission_request(package, campaign, task_graph, admission),
            expected_admission_revision=1,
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
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="TaskCenter admission"):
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


def _execution_attempt_common(task_graph, package, admission, node, snapshot_receipt):
    assert snapshot_receipt.record is not None
    return {
        "attempt_ref": DomainRef(ref_id="attempt.r03.fixture", ref_type="execution_attempt"),
        "action_name": "chem_compute_real_run",
        "attempt_number": 1,
        "task_graph_ref": DomainRef(ref_id=task_graph.task_graph_id, ref_type="task_graph"),
        "task_node_ref": DomainRef(ref_id=node.node_id, ref_type="task_node"),
        "task_ref": DomainRef(ref_id=node.task_ref_id, ref_type=node.task_ref_type),
        "decision_package_ref": DomainRef(
            ref_id=package.research_decision_package_id,
            ref_type="research_decision_package",
        ),
        "authority_snapshot_ref": authority_snapshot_ref(
            admission.admission_id, snapshot_receipt.current_revision
        ),
        "authority_snapshot_sha256": snapshot_receipt.record.payload_sha256,
        "authorization_ref": DomainRef(
            ref_id=admission.authorization_ticket_refs[0], ref_type="authorization_ticket"
        ),
        "input_refs": (DomainRef(ref_id="artifact.input.r03", ref_type="artifact"),),
        "input_sha256": "1" * 64,
    }


def test_execution_attempt_lifecycle_is_bound_and_reconstructed_across_instances(tmp_path) -> None:
    database_path = tmp_path / "authority.sqlite3"
    authority = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)
    snapshot_receipt = _write_snapshot(
        authority, package, campaign, task_graph, admission, transition, explanation
    )
    node = next(node for node in task_graph.nodes if node.is_executable)
    common = _execution_attempt_common(task_graph, package, admission, node, snapshot_receipt)

    prepare = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.PREPARE,
        action_id="action.r03.fixture.prepare",
        idempotency_key="action.r03.fixture.prepare",
        stage=ExecutionLifecycleStage.PREPARED,
    )
    first = authority.write_execution_attempt(prepare)
    assert first.current_revision == 1
    assert authority.write_execution_attempt(prepare).status.value == "idempotent_replay"

    run_ref = DomainRef(ref_id="run.r03.fixture", ref_type="run")
    job_ref = DomainRef(ref_id="job.r03.fixture", ref_type="scheduler_job")
    submit = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.SUBMIT,
        action_id="action.r03.fixture.submit",
        idempotency_key="action.r03.fixture.submit",
        previous_stage=ExecutionLifecycleStage.PREPARED,
        stage=ExecutionLifecycleStage.SUBMITTED,
        run_ref=run_ref,
        scheduler_job_ref=job_ref,
    )
    authority.write_execution_attempt(submit, expected_revision=1)
    second_common = common | {
        "attempt_ref": DomainRef(ref_id="attempt.r03.other", ref_type="execution_attempt")
    }
    second_prepare = ExecutionAttemptRecord.issue(
        **second_common,
        action_kind=ExecutionActionKind.PREPARE,
        action_id="action.r03.other.prepare",
        idempotency_key="action.r03.other.prepare",
        stage=ExecutionLifecycleStage.PREPARED,
    )
    authority.write_execution_attempt(second_prepare)
    second_submit = ExecutionAttemptRecord.issue(
        **second_common,
        action_kind=ExecutionActionKind.SUBMIT,
        action_id="action.r03.other.submit",
        idempotency_key="action.r03.other.submit",
        previous_stage=ExecutionLifecycleStage.PREPARED,
        stage=ExecutionLifecycleStage.SUBMITTED,
        run_ref=DomainRef(ref_id="run.r03.other", ref_type="run"),
        scheduler_job_ref=job_ref,
    )
    with pytest.raises(
        PersistentTaskAuthorityIntegrityError,
        match="scheduler job is already bound",
    ):
        authority.write_execution_attempt(second_submit, expected_revision=1)
    observe = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.OBSERVE,
        action_id="action.r03.fixture.observe",
        idempotency_key="action.r03.fixture.observe",
        previous_stage=ExecutionLifecycleStage.SUBMITTED,
        stage=ExecutionLifecycleStage.OBSERVED,
        run_ref=run_ref,
        scheduler_job_ref=job_ref,
    )
    authority.write_execution_attempt(observe, expected_revision=2)
    artifact_ref = DomainRef(ref_id="artifact.output.r03", ref_type="artifact")
    collect = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.COLLECT,
        action_id="action.r03.fixture.collect",
        idempotency_key="action.r03.fixture.collect",
        previous_stage=ExecutionLifecycleStage.OBSERVED,
        stage=ExecutionLifecycleStage.COLLECTED,
        run_ref=run_ref,
        scheduler_job_ref=job_ref,
        artifact_refs=(artifact_ref,),
    )
    authority.write_execution_attempt(collect, expected_revision=3)
    parser_ref = DomainRef(ref_id="parser.r03.fixture", ref_type="parser_receipt")
    parse = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.PARSE,
        action_id="action.r03.fixture.parse",
        idempotency_key="action.r03.fixture.parse",
        previous_stage=ExecutionLifecycleStage.COLLECTED,
        stage=ExecutionLifecycleStage.PARSED,
        run_ref=run_ref,
        scheduler_job_ref=job_ref,
        artifact_refs=(artifact_ref,),
        parser_receipt_ref=parser_ref,
    )
    authority.write_execution_attempt(parse, expected_revision=4)
    qualify = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.QUALIFY,
        action_id="action.r03.fixture.qualify",
        idempotency_key="action.r03.fixture.qualify",
        previous_stage=ExecutionLifecycleStage.PARSED,
        stage=ExecutionLifecycleStage.QUALIFIED,
        run_ref=run_ref,
        scheduler_job_ref=job_ref,
        artifact_refs=(artifact_ref,),
        parser_receipt_ref=parser_ref,
        qualification_result_ref=DomainRef(
            ref_id="qualification.r03.fixture", ref_type="qualification_result"
        ),
    )
    authority.write_execution_attempt(qualify, expected_revision=5)

    restored = PersistentTaskAuthority(store=SqliteDurableStateStore(database_path=database_path))
    history = restored.read_execution_attempt_history("attempt.r03.fixture")
    assert [item.stage for item in history] == [
        ExecutionLifecycleStage.PREPARED,
        ExecutionLifecycleStage.SUBMITTED,
        ExecutionLifecycleStage.OBSERVED,
        ExecutionLifecycleStage.COLLECTED,
        ExecutionLifecycleStage.PARSED,
        ExecutionLifecycleStage.QUALIFIED,
    ]
    current = restored.read_execution_attempt("attempt.r03.fixture")
    assert current is not None
    assert current.qualification_result_ref == qualify.qualification_result_ref


def test_execution_attempt_rejects_node_drift_and_out_of_order_stage(tmp_path) -> None:
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "authority.sqlite3")
    )
    package, campaign, task_graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)
    snapshot_receipt = _write_snapshot(
        authority, package, campaign, task_graph, admission, transition, explanation
    )
    node = next(node for node in task_graph.nodes if node.is_executable)
    common = _execution_attempt_common(task_graph, package, admission, node, snapshot_receipt)
    authority.write_execution_attempt(
        ExecutionAttemptRecord.issue(
            **common,
            action_kind=ExecutionActionKind.PREPARE,
            action_id="action.r03.fixture.prepare",
            idempotency_key="action.r03.fixture.prepare",
            stage=ExecutionLifecycleStage.PREPARED,
        )
    )
    with pytest.raises(ValueError, match="stage transition"):
        ExecutionAttemptRecord.issue(
            **(
                common
                | {
                    "action_kind": ExecutionActionKind.PARSE,
                    "action_id": "action.r03.fixture.bad-parse",
                    "idempotency_key": "action.r03.fixture.bad-parse",
                    "previous_stage": ExecutionLifecycleStage.PREPARED,
                    "stage": ExecutionLifecycleStage.PARSED,
                    "run_ref": DomainRef(ref_id="run.r03.bad", ref_type="run"),
                    "artifact_refs": (
                        DomainRef(ref_id="artifact.output.r03", ref_type="artifact"),
                    ),
                    "parser_receipt_ref": DomainRef(
                        ref_id="parser.r03.bad", ref_type="parser_receipt"
                    ),
                }
            )
        )
    run_ref = DomainRef(ref_id="run.r03.bound", ref_type="run")
    parser_ref = DomainRef(ref_id="parser.r03.bound", ref_type="parser_receipt")
    base_chain = CanonicalExecutionChain.issue(
        research_decision_package_ref=common["decision_package_ref"],
        task_graph_ref=common["task_graph_ref"],
        task_ref=common["task_ref"],
        submission_request_ref=DomainRef(ref_id="submit.r03.bound", ref_type="submission_request"),
        run_ref=run_ref,
    )
    early_parse_chain = base_chain.with_stage(parser_receipt_ref=parser_ref)
    for previous_stage in (
        ExecutionLifecycleStage.PREPARED,
        ExecutionLifecycleStage.SUBMITTED,
        ExecutionLifecycleStage.OBSERVED,
    ):
        for action_kind, stage in (
            (ExecutionActionKind.FAIL, ExecutionLifecycleStage.FAILED),
            (ExecutionActionKind.BLOCK, ExecutionLifecycleStage.BLOCKED),
        ):
            with pytest.raises(ValueError, match="cannot be bound before the parsed stage"):
                ExecutionAttemptRecord.issue(
                    **common,
                    action_kind=action_kind,
                    action_id="action.r03.fixture.early-terminal-parser",
                    idempotency_key="action.r03.fixture.early-terminal-parser",
                    previous_stage=previous_stage,
                    stage=stage,
                    run_ref=run_ref,
                    parser_receipt_ref=parser_ref,
                    canonical_execution_chain=early_parse_chain,
                    failure_reason="failed before output collection",
                )
    for previous_stage in (ExecutionLifecycleStage.COLLECTED, ExecutionLifecycleStage.PARSED):
        for action_kind, stage in (
            (ExecutionActionKind.FAIL, ExecutionLifecycleStage.FAILED),
            (ExecutionActionKind.BLOCK, ExecutionLifecycleStage.BLOCKED),
        ):
            failed = ExecutionAttemptRecord.issue(
                **common,
                action_kind=action_kind,
                action_id="action.r03.fixture.terminal-parser",
                idempotency_key="action.r03.fixture.terminal-parser",
                previous_stage=previous_stage,
                stage=stage,
                run_ref=run_ref,
                artifact_refs=(DomainRef(ref_id="artifact.r03.bound", ref_type="artifact"),),
                parser_receipt_ref=parser_ref,
                canonical_execution_chain=early_parse_chain,
                failure_reason="output parsing or qualification blocked",
            )
            assert failed.parser_receipt_ref == parser_ref
    with pytest.raises(ValueError, match="cannot be bound before the parsed stage"):
        ExecutionAttemptRecord.issue(
            **common,
            action_kind=ExecutionActionKind.SUBMIT,
            action_id="action.r03.fixture.early-parser",
            idempotency_key="action.r03.fixture.early-parser",
            previous_stage=ExecutionLifecycleStage.PREPARED,
            stage=ExecutionLifecycleStage.SUBMITTED,
            run_ref=run_ref,
            parser_receipt_ref=parser_ref,
            canonical_execution_chain=early_parse_chain,
        )
    early_qualification_chain = early_parse_chain.with_stage(
        qualification_result_ref=DomainRef(
            ref_id="qualification.r03.early", ref_type="qualification_result"
        )
    )
    with pytest.raises(ValueError, match="only be bound at the qualified stage"):
        ExecutionAttemptRecord.issue(
            **common,
            action_kind=ExecutionActionKind.PARSE,
            action_id="action.r03.fixture.early-qualification",
            idempotency_key="action.r03.fixture.early-qualification",
            previous_stage=ExecutionLifecycleStage.COLLECTED,
            stage=ExecutionLifecycleStage.PARSED,
            run_ref=run_ref,
            artifact_refs=(DomainRef(ref_id="artifact.r03.bound", ref_type="artifact"),),
            parser_receipt_ref=parser_ref,
            qualification_result_ref=early_qualification_chain.qualification_result_ref,
            canonical_execution_chain=early_qualification_chain,
        )
    forged = common | {
        "task_node_ref": DomainRef(ref_id="qualification_boundary", ref_type="task_node"),
    }
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="not admitted"):
        authority.write_execution_attempt(
            ExecutionAttemptRecord.issue(
                **forged,
                action_kind=ExecutionActionKind.PREPARE,
                action_id="action.r03.fixture.forged",
                idempotency_key="action.r03.fixture.forged",
                stage=ExecutionLifecycleStage.PREPARED,
            )
        )


_LEGACY_ATTEMPT_SCHEMA = "chem_compute_core.execution_attempt.v1"
_CURRENT_ATTEMPT_SCHEMA = "chem_compute_core.execution_attempt.v2"
_COMPATIBILITY_TIME = datetime(2026, 11, 3, 12, tzinfo=UTC)


def _collection_authority(tmp_path):
    authority = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=tmp_path / "collection-authority.sqlite3")
    )
    package, campaign, graph, admission, transition, explanation = _bundle()
    authority.write_research_decision_package(package)
    receipt = _write_snapshot(
        authority, package, campaign, graph, admission, transition, explanation
    )
    node = next(node for node in graph.nodes if node.is_executable)
    return authority, _execution_attempt_common(graph, package, admission, node, receipt)


def _seed_legacy_execution(authority, common, *, through="observed"):
    """Write the original v1 shape and hashes without using the new serializer."""
    common = json.loads(json.dumps(common, default=lambda value: value.model_dump(mode="json")))
    stages = ("prepared", "submitted", "observed", "collected", "parsed", "qualified")
    actions = ("prepare", "submit", "observe", "collect", "parse", "qualification")
    for index, (stage, action) in enumerate(zip(stages, actions, strict=True)):
        old_object = {
            **common,
            "contract_version": _LEGACY_ATTEMPT_SCHEMA,
            "action_id": f"action.compatibility.{action}",
            "action_kind": action,
            "previous_stage": None if index == 0 else stages[index - 1],
            "stage": stage,
            "run_ref": None if index == 0 else {"ref_id": "run.compatibility", "ref_type": "run"},
            "scheduler_job_ref": None,
            "artifact_refs": []
            if index < 3
            else [{"ref_id": "artifact.compatibility.a", "ref_type": "artifact"}],
            "parser_receipt_ref": None
            if index < 4
            else {"ref_id": "parser.compatibility", "ref_type": "parser_receipt"},
            "qualification_result_ref": None
            if index < 5
            else {"ref_id": "qualification.compatibility", "ref_type": "qualification_result"},
            "failure_ref": None,
            "failure_reason": None,
            "canonical_execution_context": None,
            "canonical_execution_chain": None,
            "idempotency_key": f"action.compatibility.{action}",
            "recorded_at": "2026-11-03T12:00:00Z",
        }
        old_object["payload_sha256"] = durable_state_payload_sha256(old_object)
        envelope = {
            "contract_version": "chem_compute_ops.persistent_task_authority.v1",
            "object_type": "ExecutionAttemptRecord",
            "object": old_object,
            "object_sha256": durable_state_payload_sha256(old_object),
        }
        authority.store.compare_and_set(
            DurableStateWriteRequest(
                key=DurableStateKey(
                    scope="execution_attempt", entity_id=common["attempt_ref"]["ref_id"]
                ),
                schema_ref=_LEGACY_ATTEMPT_SCHEMA,
                expected_revision=index,
                payload=envelope,
                recorded_at=_COMPATIBILITY_TIME,
            )
        )
        if stage == through:
            return ExecutionAttemptRecord.model_validate(old_object)
    raise AssertionError("unknown legacy stage")


def _execution_sql_rows(authority):
    with sqlite3.connect(authority.store.database_path) as connection:
        return tuple(
            tuple(
                connection.execute(
                    f"select schema_ref, revision, payload_json, payload_sha256 from {table} "
                    "where scope = 'execution_attempt' order by entity_id, revision"
                )
            )
            for table in ("durable_state_records", "durable_state_record_history")
        )


def _collected_identities():
    return tuple(
        CollectedArtifactIdentity(
            artifact_ref=DomainRef(ref_id=f"artifact.compatibility.{name}", ref_type="artifact"),
            run_ref=DomainRef(ref_id="run.compatibility", ref_type="run"),
            sha256=digest * 64,
            byte_size=size,
            role="raw_output",
        )
        for name, digest, size in (("a", "a", 10), ("b", "b", 20))
    )


def _advance_execution(current, *, action, stage, **updates):
    values = {
        name: getattr(current, name)
        for name in ExecutionAttemptRecord.model_fields
        if name != "payload_sha256"
    }
    values.update(
        contract_version=_CURRENT_ATTEMPT_SCHEMA,
        action_kind=ExecutionActionKind(action),
        action_id=f"action.compatibility.next.{stage}",
        idempotency_key=f"action.compatibility.next.{stage}",
        previous_stage=current.stage,
        stage=ExecutionLifecycleStage(stage),
    )
    values.update(updates)
    return ExecutionAttemptRecord.issue(**values)


def _bound_collection(authority, common):
    observed = _seed_legacy_execution(authority, common)
    identities = _collected_identities()
    collected = _advance_execution(
        observed,
        action="collect",
        stage="collected",
        artifact_refs=tuple(identity.artifact_ref for identity in identities),
        collected_artifacts=identities,
    )
    authority.write_execution_attempt(collected, expected_revision=3)
    return collected


def test_original_v1_sqlite_history_reads_without_rewriting_json_or_hashes(tmp_path):
    authority, common = _collection_authority(tmp_path)
    expected = _seed_legacy_execution(authority, common, through="qualified")
    before = _execution_sql_rows(authority)
    restored = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=authority.store.database_path)
    )

    assert restored.read_execution_attempt(expected.attempt_ref.ref_id) == expected
    history = restored.read_execution_attempt_history(expected.attempt_ref.ref_id)
    assert len(history) == 6
    assert all(record.contract_version == _LEGACY_ATTEMPT_SCHEMA for record in history)
    assert all("collected_artifacts" not in record.model_dump() for record in history)
    assert (
        restored.write_execution_attempt(expected, expected_revision=6).status.value
        == "idempotent_replay"
    )
    assert _execution_sql_rows(restored) == before


def test_v1_observation_upgrades_to_bound_v2_and_reconstructs_mixed_history(tmp_path):
    authority, common = _collection_authority(tmp_path)
    observed = _seed_legacy_execution(authority, common)
    legacy_rows = _execution_sql_rows(authority)[1]
    identities = _collected_identities()
    collected = _advance_execution(
        observed,
        action="collect",
        stage="collected",
        artifact_refs=tuple(identity.artifact_ref for identity in identities),
        collected_artifacts=identities,
    )
    authority.write_execution_attempt(collected, expected_revision=3)
    parsed = _advance_execution(
        collected,
        action="parse",
        stage="parsed",
        parser_receipt_ref=DomainRef(ref_id="parser.compatibility", ref_type="parser_receipt"),
    )
    authority.write_execution_attempt(parsed, expected_revision=4)
    qualified = _advance_execution(
        parsed,
        action="qualification",
        stage="qualified",
        qualification_result_ref=DomainRef(
            ref_id="qualification.compatibility", ref_type="qualification_result"
        ),
    )
    authority.write_execution_attempt(qualified, expected_revision=5)
    before = _execution_sql_rows(authority)
    restored = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=authority.store.database_path)
    )
    history = restored.read_execution_attempt_history(collected.attempt_ref.ref_id)

    assert [record.contract_version for record in history] == [
        *([_LEGACY_ATTEMPT_SCHEMA] * 3),
        *([_CURRENT_ATTEMPT_SCHEMA] * 3),
    ]
    assert all(
        record.collected_artifacts == collected.collected_artifacts for record in history[3:]
    )
    assert restored.read_execution_attempt(collected.attempt_ref.ref_id) == qualified
    assert restored.read_execution_attempt(collected.attempt_ref.ref_id, revision=3) == history[2]
    assert _execution_sql_rows(restored) == before
    assert before[1][:3] == legacy_rows
    assert [row[0] for row in before[1]] == [record.contract_version for record in history]


@pytest.mark.parametrize("drift", ["hash", "size", "role", "remove", "add", "reorder"])
def test_resigned_collected_identity_drift_is_rejected_without_store_mutation(tmp_path, drift):
    authority, common = _collection_authority(tmp_path)
    collected = _bound_collection(authority, common)
    identities = collected.collected_artifacts
    if drift in {"hash", "size", "role"}:
        field, value = {
            "hash": ("sha256", "c" * 64),
            "size": ("byte_size", 11),
            "role": ("role", ArtifactRole.LOG),
        }[drift]
        identities = (identities[0].model_copy(update={field: value}), identities[1])
    elif drift == "remove":
        identities = ()
    elif drift == "add":
        identities += (
            identities[0].model_copy(
                update={
                    "artifact_ref": DomainRef(
                        ref_id="artifact.compatibility.c", ref_type="artifact"
                    )
                }
            ),
        )
    else:
        identities = tuple(reversed(identities))
    candidate = _advance_execution(
        collected,
        action="parse",
        stage="parsed",
        parser_receipt_ref=DomainRef(ref_id="parser.compatibility", ref_type="parser_receipt"),
        collected_artifacts=identities,
        artifact_refs=tuple(identity.artifact_ref for identity in identities)
        if drift == "add"
        else collected.artifact_refs,
    )
    before = _execution_sql_rows(authority)
    assert candidate.payload_sha256 != collected.payload_sha256

    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="collected artifact"):
        authority.write_execution_attempt(candidate, expected_revision=4)
    assert _execution_sql_rows(authority) == before


@pytest.mark.parametrize("stage", ["collected", "parsed"])
def test_legacy_postcollection_cannot_backfill_collected_identities(tmp_path, stage):
    authority, common = _collection_authority(tmp_path)
    current = _seed_legacy_execution(authority, common, through=stage)
    identity = _collected_identities()[0]
    candidate = _advance_execution(
        current,
        action="parse" if stage == "collected" else "qualification",
        stage="parsed" if stage == "collected" else "qualified",
        parser_receipt_ref=DomainRef(ref_id="parser.compatibility", ref_type="parser_receipt"),
        qualification_result_ref=None
        if stage == "collected"
        else DomainRef(ref_id="qualification.compatibility", ref_type="qualification_result"),
        collected_artifacts=(identity,),
    )
    before = _execution_sql_rows(authority)
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="collected artifact"):
        authority.write_execution_attempt(candidate, expected_revision=len(before[1]))
    assert _execution_sql_rows(authority) == before


def test_collected_identity_cannot_be_written_without_a_durable_observation(tmp_path):
    authority, common = _collection_authority(tmp_path)
    identity = _collected_identities()[0]
    candidate = ExecutionAttemptRecord.issue(
        **common,
        action_kind=ExecutionActionKind.COLLECT,
        action_id="action.collection.without-history",
        idempotency_key="action.collection.without-history",
        previous_stage=ExecutionLifecycleStage.OBSERVED,
        stage=ExecutionLifecycleStage.COLLECTED,
        run_ref=identity.run_ref,
        artifact_refs=(identity.artifact_ref,),
        collected_artifacts=(identity,),
    )
    before = _execution_sql_rows(authority)
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="collected artifact"):
        authority.write_execution_attempt(candidate)
    assert _execution_sql_rows(authority) == before


def test_execution_attempt_cannot_downgrade_from_v2_to_v1(tmp_path):
    authority, common = _collection_authority(tmp_path)
    submitted = _seed_legacy_execution(authority, common, through="submitted")
    observed = _advance_execution(submitted, action="observe", stage="observed")
    authority.write_execution_attempt(observed, expected_revision=2)
    downgraded = _advance_execution(
        observed, action="observe", stage="observed", contract_version=_LEGACY_ATTEMPT_SCHEMA
    )
    before = _execution_sql_rows(authority)
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match=r"version.*downgrade"):
        authority.write_execution_attempt(downgraded, expected_revision=3)
    assert _execution_sql_rows(authority) == before


def test_new_legacy_revision_is_written_with_its_own_schema(tmp_path):
    authority, common = _collection_authority(tmp_path)
    submitted = _seed_legacy_execution(authority, common, through="submitted")
    observed = _advance_execution(
        submitted,
        action="observe",
        stage="observed",
        contract_version=_LEGACY_ATTEMPT_SCHEMA,
    )
    receipt = authority.write_execution_attempt(observed, expected_revision=2)

    assert receipt.record is not None
    assert receipt.record.schema_ref == _LEGACY_ATTEMPT_SCHEMA
    assert "collected_artifacts" not in receipt.record.payload["object"]
    assert authority.read_execution_attempt(observed.attempt_ref.ref_id) == observed


@pytest.mark.parametrize("terminal", [None, "failed", "blocked"])
def test_unbound_v2_collection_cannot_acquire_identities_later(tmp_path, terminal):
    authority, common = _collection_authority(tmp_path)
    observed = _seed_legacy_execution(authority, common)
    identity = _collected_identities()[0]
    unbound = _advance_execution(
        observed,
        action="collect",
        stage="collected",
        artifact_refs=(identity.artifact_ref,),
    )
    authority.write_execution_attempt(unbound, expected_revision=3)
    candidate = _advance_execution(
        unbound,
        action="parse" if terminal is None else "fail" if terminal == "failed" else "block",
        stage="parsed" if terminal is None else terminal,
        parser_receipt_ref=DomainRef(ref_id="parser.compatibility", ref_type="parser_receipt")
        if terminal is None
        else None,
        failure_reason=None if terminal is None else "parser failed before issuing a receipt",
        collected_artifacts=(identity,),
    )
    before = _execution_sql_rows(authority)
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match="collected artifact"):
        authority.write_execution_attempt(candidate, expected_revision=4)
    assert _execution_sql_rows(authority) == before


@pytest.mark.parametrize("terminal", ["failed", "blocked"])
def test_bound_collection_survives_legitimate_failure_and_reconstruction(tmp_path, terminal):
    authority, common = _collection_authority(tmp_path)
    collected = _bound_collection(authority, common)
    failed = _advance_execution(
        collected,
        action="fail" if terminal == "failed" else "block",
        stage=terminal,
        failure_reason="native parser quality rejected the collected output",
    )
    authority.write_execution_attempt(failed, expected_revision=4)
    restored = PersistentTaskAuthority(
        store=SqliteDurableStateStore(database_path=authority.store.database_path)
    )
    assert restored.read_execution_attempt(failed.attempt_ref.ref_id) == failed
    assert (
        restored.read_execution_attempt_history(failed.attempt_ref.ref_id)[-1].collected_artifacts
        == collected.collected_artifacts
    )


@pytest.mark.parametrize("read_history", [False, True])
def test_execution_attempt_envelope_schema_must_match_payload_version(tmp_path, read_history):
    authority, common = _collection_authority(tmp_path)
    legacy = _seed_legacy_execution(authority, common)
    before = _execution_sql_rows(authority)
    with sqlite3.connect(authority.store.database_path) as connection:
        for table in ("durable_state_records", "durable_state_record_history"):
            connection.execute(
                f"update {table} set schema_ref = ? where scope = 'execution_attempt' and revision = 3",
                (_CURRENT_ATTEMPT_SCHEMA,),
            )
    tampered = _execution_sql_rows(authority)
    assert tampered != before
    with pytest.raises(PersistentTaskAuthorityIntegrityError, match=r"schema.*version"):
        if read_history:
            authority.read_execution_attempt_history(legacy.attempt_ref.ref_id)
        else:
            authority.read_execution_attempt(legacy.attempt_ref.ref_id)
    assert _execution_sql_rows(authority) == tampered
