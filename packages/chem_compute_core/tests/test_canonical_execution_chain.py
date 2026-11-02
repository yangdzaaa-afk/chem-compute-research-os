from __future__ import annotations

import pytest
from chem_compute_core.contracts import (
    ComputeAuthorization,
    EngineFamily,
    EvidenceLevel,
    ExecutionPackage,
    GateStatus,
    MaterializedInputBundle,
    ParsedResult,
    RunHandle,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
    resolve_parser_execution_context,
)
from pydantic import ValidationError

from chem_compute_core import (
    CanonicalExecutionChain,
    CanonicalExecutionContext,
    ClaimEligibility,
    DomainRef,
    ParserReceipt,
    QualificationResult,
    bind_parser_execution_chain,
)


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _chain() -> CanonicalExecutionChain:
    return CanonicalExecutionChain.issue(
        research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
        task_graph_ref=_ref("graph-1", "task_graph"),
        task_ref=_ref("task-1", "calculation_task"),
        submission_request_ref=_ref("submit-1", "submission_request"),
        run_ref=_ref("run-1", "run"),
    )


def _parser_receipt() -> ParserReceipt:
    return ParserReceipt.issue(
        engine=EngineFamily.VASP,
        task_ref=_ref("task-1", "calculation_task"),
        canonical_execution_context=CanonicalExecutionContext.issue(
            research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
            task_graph_ref=_ref("graph-1", "task_graph"),
            task_ref=_ref("task-1", "calculation_task"),
            submission_request_ref=_ref("submit-1", "submission_request"),
            run_ref=_ref("run-1", "run"),
        ),
        parsed_result_ref=_ref("parsed-1", "parsed_result"),
        artifact_refs=[_ref("artifact-1", "artifact")],
        evidence_ref=_ref("evidence-1", "evidence_record"),
        gate_ref=_ref("gate-1", "gate_result"),
        provenance_ref=_ref("provenance-1", "provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["fixture replay only"],
    )


def test_canonical_execution_chain_is_content_addressed_and_stageable() -> None:
    chain = _chain()
    assert chain.chain_id.startswith("execution-chain.")
    assert chain.parser_receipt_ref is None

    parsed = chain.with_stage(
        parser_receipt_ref=_ref("parser-1", "parser_receipt"),
    )
    qualified = parsed.with_stage(
        qualification_result_ref=_ref("qualification-1", "qualification_result"),
    )
    assert qualified.chain_id != chain.chain_id
    assert qualified.parser_receipt_ref == _ref("parser-1", "parser_receipt")
    assert qualified.qualification_result_ref == _ref("qualification-1", "qualification_result")
    assert CanonicalExecutionChain.model_validate(qualified.model_dump()) == qualified


@pytest.mark.parametrize(
    ("field_name", "ref_type"),
    (
        ("task_graph_ref", "run"),
        ("task_ref", "artifact"),
        ("submission_request_ref", "task_graph"),
        ("run_ref", "task_graph"),
    ),
)
def test_canonical_execution_chain_rejects_misbound_stage(field_name: str, ref_type: str) -> None:
    payload = _chain().model_dump(mode="python")
    payload[field_name] = {"ref_id": "wrong", "ref_type": ref_type}
    with pytest.raises(ValidationError, match="must use one of"):
        CanonicalExecutionChain.model_validate(payload)


def test_canonical_execution_chain_rejects_tampered_id() -> None:
    payload = _chain().model_dump(mode="python")
    payload["chain_id"] = "execution-chain.tampered"
    with pytest.raises(ValidationError, match="id mismatch"):
        CanonicalExecutionChain.model_validate(payload)


def test_canonical_execution_context_binds_runner_submission_identity() -> None:
    from datetime import UTC, datetime, timedelta

    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
        task_graph_ref=_ref("graph-1", "task_graph"),
        task_ref=_ref("task-1", "calculation_task"),
        submission_request_ref=_ref("submit-1", "submission_request"),
    )
    package = ExecutionPackage(
        execution_package_id="execution-package-1",
        mission_ref=_ref("mission-1", "mission"),
        task_graph_ref=_ref("graph-1", "task_graph"),
        node_ref=_ref("task-1", "task_node"),
        capability_ref=_ref("capability-1", "capability"),
        engine_or_provider_ref=_ref("engine.vasp.default", "engine"),
        authorization_ticket_ref=_ref("ticket-1", "authorization_ticket"),
        materialized_input_refs=[_ref("input-1", "artifact")],
        runner_profile_ref="local.fake",
        command_or_submission_descriptor="fake-run",
        expected_artifact_roles=["log"],
        collect_policy="collect declared artifacts",
        failure_policy="fail closed",
    )
    authorization = ComputeAuthorization(
        authorization_id="auth-1",
        operator="operator.test",
        purpose="local contract test",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.fake"],
        max_walltime_minutes=1,
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
    )
    request = RunnerSubmitRequest(
        request_id="submit-1",
        execution_package=package,
        input_bundle=MaterializedInputBundle(task_id="task-1", workdir="C:/tmp/task"),
        authorization=authorization,
        runner_profile_id="local.fake",
        canonical_execution_context=context,
    )
    assert request.canonical_execution_context == context

    with pytest.raises(ValidationError, match="task must match input bundle"):
        RunnerSubmitRequest.model_validate(
            request.model_dump(mode="python")
            | {
                "canonical_execution_context": context.model_copy(
                    update={"task_ref": _ref("task-other", "calculation_task")}
                )
            }
        )

    chain = CanonicalExecutionChain.issue(
        research_decision_package_ref=context.research_decision_package_ref,
        task_graph_ref=context.task_graph_ref,
        task_ref=context.task_ref,
        submission_request_ref=context.submission_request_ref,
        run_ref=_ref("run-1", "run"),
    )
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_chain=chain,
    )
    assert handle.canonical_execution_chain == chain
    with pytest.raises(ValidationError, match="run_id must match"):
        RunHandle.model_validate(handle.model_dump(mode="python") | {"run_id": "run-other"})


def test_runner_submit_result_retains_one_canonical_submission_chain() -> None:
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
        task_graph_ref=_ref("graph-1", "task_graph"),
        task_ref=_ref("task-1", "calculation_task"),
        submission_request_ref=_ref("submit-1", "submission_request"),
    )
    run_ref = _ref("run-1", "run")
    bound_context = context.with_run(run_ref)
    chain = context.bind_run(run_ref)
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_context=bound_context,
        canonical_execution_chain=chain,
    )
    result = RunnerSubmitResult(
        request_id="submit-1",
        queue_status=RunnerQueueStatus(run_id="run-1", state=RunnerQueueState.SUBMITTED),
        run_handle=handle,
        canonical_execution_context=bound_context,
        canonical_execution_chain=chain,
    )

    assert result.canonical_execution_context == bound_context
    assert result.canonical_execution_chain == chain

    drifted_chain = CanonicalExecutionChain.issue(
        research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
        task_graph_ref=_ref("graph-other", "task_graph"),
        task_ref=_ref("task-1", "calculation_task"),
        submission_request_ref=_ref("submit-1", "submission_request"),
        run_ref=run_ref,
    )
    with pytest.raises(ValidationError, match="context and chain do not match"):
        RunnerSubmitResult.model_validate(
            result.model_dump(mode="python") | {"canonical_execution_chain": drifted_chain}
        )


def test_canonical_execution_chain_rejects_qualification_without_parser() -> None:
    with pytest.raises(ValueError, match="requires parser_receipt_ref"):
        CanonicalExecutionChain.issue(
            research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
            task_graph_ref=_ref("graph-1", "task_graph"),
            task_ref=_ref("task-1", "calculation_task"),
            submission_request_ref=_ref("submit-1", "submission_request"),
            run_ref=_ref("run-1", "run"),
            qualification_result_ref=_ref("qualification-1", "qualification_result"),
        )


def test_canonical_execution_chain_rejects_stage_rebinding() -> None:
    parsed = _chain().with_stage(
        parser_receipt_ref=_ref("parser-1", "parser_receipt"),
    )
    qualified = parsed.with_stage(
        qualification_result_ref=_ref("qualification-1", "qualification_result"),
    )

    with pytest.raises(ValueError, match="parser_receipt_ref is already bound"):
        parsed.with_stage(parser_receipt_ref=_ref("parser-2", "parser_receipt"))
    with pytest.raises(ValueError, match="qualification_result_ref is already bound"):
        qualified.with_stage(
            qualification_result_ref=_ref("qualification-2", "qualification_result")
        )


def test_canonical_execution_chain_binds_typed_receipts_and_qualification() -> None:
    parser_receipt = _parser_receipt()
    qualification = QualificationResult.issue(
        parser_receipt=parser_receipt,
        qualification_gate_refs=[_ref("qualification-gate-1", "gate_result")],
        evidence_ref=_ref("evidence-1", "evidence_record"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.BLOCKED,
        limitations=["authorized real compute required"],
    )
    chain = _chain().bind_parser_receipt(parser_receipt).bind_qualification_result(qualification)

    assert chain.parser_receipt_ref == parser_receipt.ref()
    assert chain.qualification_result_ref == qualification.ref()
    assert qualification.scientific_claims_permitted is False


@pytest.mark.parametrize("task_ref_type", ["calculation_task", "task", "domain_task_plan"])
def test_canonical_execution_context_and_chain_preserve_parser_task_refs(task_ref_type) -> None:
    run_ref = _ref("run-1", "run")
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
        task_graph_ref=_ref("graph-1", "task_graph"),
        task_ref=_ref("task-plan-1", task_ref_type),
        submission_request_ref=_ref("submit-1", "submission_request"),
        run_ref=run_ref,
    )

    chain = context.bind_run(run_ref)

    assert chain.task_ref == context.task_ref
    assert chain.run_ref == context.run_ref
    template = _parser_receipt()
    result = ParsedResult(task_id="task-plan-1", parser_id="fixture-parser", data={})
    receipt_arguments = {
        "engine": template.engine,
        "canonical_execution_context": context,
        "artifact_refs": template.artifact_refs,
        "evidence_ref": template.evidence_ref,
        "gate_ref": template.gate_ref,
        "provenance_ref": template.provenance_ref,
        "evidence_level": template.evidence_level,
        "claim_eligibility_ceiling": template.claim_eligibility_ceiling,
        "status": template.status,
        "limitations": template.limitations,
    }
    receipt = ParserReceipt.from_parsed_result(parsed_result=result, **receipt_arguments)
    qualification = _qualification_result(receipt)
    bound = bind_parser_execution_chain(
        task_id=result.task_id,
        parser_receipt=receipt,
        qualification_result=qualification,
        canonical_execution_context=context,
    )
    assert receipt.task_ref == qualification.task_ref == context.task_ref
    assert bound == chain.bind_parser_receipt(receipt).bind_qualification_result(qualification)
    assert ParserReceipt.model_validate_json(receipt.model_dump_json()) == receipt
    assert QualificationResult.model_validate_json(qualification.model_dump_json()) == qualification
    with pytest.raises(ValueError, match="task must match canonical execution context"):
        ParserReceipt.from_parsed_result(
            parsed_result=result.model_copy(update={"task_id": "other-task"}),
            **receipt_arguments,
        )


def _qualification_result(parser_receipt: ParserReceipt) -> QualificationResult:
    return QualificationResult.issue(
        parser_receipt=parser_receipt,
        qualification_gate_refs=[_ref("qualification-gate-1", "gate_result")],
        evidence_ref=_ref("evidence-1", "evidence_record"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.BLOCKED,
        limitations=["authorized real compute required"],
    )


def test_bind_parser_execution_chain_appends_both_stages_to_run_handle() -> None:
    parser_receipt = _parser_receipt()
    qualification = _qualification_result(parser_receipt)
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_context=parser_receipt.canonical_execution_context,
        canonical_execution_chain=_chain(),
    )

    chain = bind_parser_execution_chain(
        task_id="task-1",
        parser_receipt=parser_receipt,
        qualification_result=qualification,
        run_handle=handle,
    )

    assert chain is not None
    assert chain.parser_receipt_ref == parser_receipt.ref()
    assert chain.qualification_result_ref == qualification.ref()


def test_bind_parser_execution_chain_accepts_context_without_run_handle() -> None:
    parser_receipt = _parser_receipt()

    parser_only = bind_parser_execution_chain(
        task_id="task-1",
        parser_receipt=parser_receipt,
        canonical_execution_context=parser_receipt.canonical_execution_context,
    )
    assert parser_only is not None
    assert parser_only.parser_receipt_ref == parser_receipt.ref()
    assert parser_only.qualification_result_ref is None

    chain = bind_parser_execution_chain(
        task_id="task-1",
        parser_receipt=parser_receipt,
        qualification_result=_qualification_result(parser_receipt),
        canonical_execution_context=parser_receipt.canonical_execution_context,
    )

    assert chain is not None
    assert chain.parser_receipt_ref == parser_receipt.ref()
    assert chain.qualification_result_ref is not None


def test_bind_parser_execution_chain_preserves_context_free_fixture_replay() -> None:
    parser_receipt = ParserReceipt.issue(
        engine=EngineFamily.VASP,
        task_ref=_ref("task-1", "calculation_task"),
        parsed_result_ref=_ref("parsed-1", "parsed_result"),
        artifact_refs=[_ref("artifact-1", "artifact")],
        evidence_ref=_ref("evidence-1", "evidence_record"),
        gate_ref=_ref("gate-1", "gate_result"),
        provenance_ref=_ref("provenance-1", "provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["fixture replay only"],
    )
    qualification = _qualification_result(parser_receipt)

    assert (
        bind_parser_execution_chain(
            task_id="task-1",
            parser_receipt=parser_receipt,
            qualification_result=qualification,
        )
        is None
    )


def test_bind_parser_execution_chain_retains_base_chain_without_parser_receipt() -> None:
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_chain=_chain(),
    )

    chain = bind_parser_execution_chain(task_id="task-1", parser_receipt=None, run_handle=handle)

    assert chain == _chain()
    assert chain.parser_receipt_ref is None
    assert chain.qualification_result_ref is None
    with pytest.raises(ValueError, match="requires a parser receipt"):
        bind_parser_execution_chain(
            task_id="task-1",
            parser_receipt=None,
            qualification_result=_qualification_result(_parser_receipt()),
            run_handle=handle,
        )


def test_bind_parser_execution_chain_rejects_task_or_context_drift() -> None:
    parser_receipt = _parser_receipt()
    wrong_task = ParserReceipt.issue(
        engine=EngineFamily.VASP,
        task_ref=_ref("task-other", "calculation_task"),
        canonical_execution_context=CanonicalExecutionContext.issue(
            research_decision_package_ref=_ref("rdp-1", "research_decision_package"),
            task_graph_ref=_ref("graph-1", "task_graph"),
            task_ref=_ref("task-other", "calculation_task"),
            submission_request_ref=_ref("submit-1", "submission_request"),
            run_ref=_ref("run-1", "run"),
        ),
        parsed_result_ref=_ref("parsed-other", "parsed_result"),
        artifact_refs=[_ref("artifact-1", "artifact")],
        evidence_ref=_ref("evidence-1", "evidence_record"),
        gate_ref=_ref("gate-1", "gate_result"),
        provenance_ref=_ref("provenance-1", "provenance_event"),
        evidence_level=EvidenceLevel.PARSER_REPLAY,
        claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
        status=GateStatus.PASS,
        limitations=["fixture replay only"],
    )
    drifted_context = parser_receipt.canonical_execution_context.model_copy(
        update={"task_graph_ref": _ref("graph-other", "task_graph")}
    )

    with pytest.raises(ValueError, match="mismatch"):
        bind_parser_execution_chain(task_id="task-1", parser_receipt=wrong_task)
    with pytest.raises(ValueError, match="does not match"):
        bind_parser_execution_chain(
            task_id="task-1",
            parser_receipt=parser_receipt,
            canonical_execution_context=drifted_context,
        )


def test_bind_parser_execution_chain_is_idempotent_and_rejects_stage_rebinding() -> None:
    parser_receipt = _parser_receipt()
    qualification = _qualification_result(parser_receipt)
    qualified_chain = (
        _chain().bind_parser_receipt(parser_receipt).bind_qualification_result(qualification)
    )
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_context=parser_receipt.canonical_execution_context,
        canonical_execution_chain=qualified_chain,
    )

    assert (
        bind_parser_execution_chain(
            task_id="task-1",
            parser_receipt=parser_receipt,
            qualification_result=qualification,
            run_handle=handle,
        )
        == qualified_chain
    )

    other_receipt = ParserReceipt.issue(
        engine=EngineFamily.VASP,
        task_ref=parser_receipt.task_ref,
        canonical_execution_context=parser_receipt.canonical_execution_context,
        parsed_result_ref=_ref("parsed-other", "parsed_result"),
        artifact_refs=list(parser_receipt.artifact_refs),
        evidence_ref=parser_receipt.evidence_ref,
        gate_ref=parser_receipt.gate_ref,
        provenance_ref=parser_receipt.provenance_ref,
        evidence_level=parser_receipt.evidence_level,
        claim_eligibility_ceiling=parser_receipt.claim_eligibility_ceiling,
        status=parser_receipt.status,
        limitations=list(parser_receipt.limitations),
    )
    with pytest.raises(ValueError, match="already bound"):
        bind_parser_execution_chain(
            task_id="task-1", parser_receipt=other_receipt, run_handle=handle
        )

    other_qualification = qualification.model_copy(
        update={"result_id": "qualification-result.other"}
    )
    with pytest.raises(ValueError, match="already bound"):
        bind_parser_execution_chain(
            task_id="task-1",
            parser_receipt=parser_receipt,
            qualification_result=other_qualification,
            run_handle=handle,
        )


def test_qualification_result_rejects_ceiling_above_parser_receipt() -> None:
    with pytest.raises(ValueError, match="exceeds parser receipt ceiling"):
        QualificationResult.issue(
            parser_receipt=_parser_receipt(),
            qualification_gate_refs=[_ref("qualification-gate-1", "gate_result")],
            evidence_ref=_ref("evidence-1", "evidence_record"),
            evidence_level=EvidenceLevel.PARSER_REPLAY,
            claim_eligibility_ceiling=ClaimEligibility.INTERNAL_REVIEW,
            status=GateStatus.PASS,
            limitations=["fixture replay only"],
        )


def test_parser_receipt_rejects_tampered_id() -> None:
    payload = _parser_receipt().model_dump(mode="python")
    payload["receipt_id"] = "parser-receipt.tampered"
    with pytest.raises(ValidationError, match="id mismatch"):
        ParserReceipt.model_validate(payload)


def test_parser_execution_context_allows_fixture_replay_without_identity() -> None:
    assert resolve_parser_execution_context(task_id="task-1") is None


def test_parser_execution_context_inherits_run_handle_context() -> None:
    chain = _chain()
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_chain=chain,
    )

    resolved = resolve_parser_execution_context(task_id="task-1", run_handle=handle)

    assert resolved is not None
    assert resolved.task_ref == chain.task_ref
    assert resolved.run_ref == chain.run_ref


def test_parser_execution_context_accepts_matching_explicit_context_and_handle() -> None:
    chain = _chain()
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=chain.research_decision_package_ref,
        task_graph_ref=chain.task_graph_ref,
        task_ref=chain.task_ref,
        submission_request_ref=chain.submission_request_ref,
        run_ref=chain.run_ref,
    )
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_context=context,
        canonical_execution_chain=chain,
    )

    assert (
        resolve_parser_execution_context(
            task_id="task-1",
            run_handle=handle,
            canonical_execution_context=context,
        )
        == context
    )


def test_parser_execution_context_rejects_task_and_context_drift() -> None:
    chain = _chain()
    handle = RunHandle(
        run_id="run-1",
        task_id="task-1",
        runner_profile_id="local.fake",
        canonical_execution_chain=chain,
    )
    with pytest.raises(ValueError, match="parser execution chain mismatch"):
        resolve_parser_execution_context(task_id="task-other", run_handle=handle)

    mismatched = CanonicalExecutionContext.issue(
        research_decision_package_ref=chain.research_decision_package_ref,
        task_graph_ref=chain.task_graph_ref,
        task_ref=chain.task_ref,
        submission_request_ref=_ref("submit-other", "submission_request"),
        run_ref=chain.run_ref,
    )
    with pytest.raises(ValueError, match="parser execution chain mismatch"):
        resolve_parser_execution_context(
            task_id="task-1", run_handle=handle, canonical_execution_context=mismatched
        )
