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
