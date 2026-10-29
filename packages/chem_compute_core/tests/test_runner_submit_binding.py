"""Submit reply binding is engineering evidence, never execution attestation."""

from __future__ import annotations

import pytest
from chem_compute_core.contracts import (
    DomainRef,
    RemoteExecutionBindingV1,
    RunHandle,
    RunnerFailure,
    RunnerFailureKind,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from chem_compute_core.runner_dispatcher import (
    RunnerResponseBindingError,
    validate_runner_submit_result,
)

from .test_runner_port_contracts import _bound_submit_request, _submit_request


def _reply(request, *, ref_type="run", state=RunnerQueueState.SUBMITTED):
    run_ref = DomainRef(ref_id="run.synthetic", ref_type=ref_type)
    context = request.canonical_execution_context
    bound_context = context.with_run(run_ref) if context else None
    chain = context.bind_run(run_ref) if context else None
    return RunnerSubmitResult(
        request_id=request.request_id,
        queue_status=RunnerQueueStatus(run_id=run_ref.ref_id, state=state),
        run_handle=RunHandle(
            run_id=run_ref.ref_id,
            task_id=request.input_bundle.task_id,
            runner_profile_id=request.runner_profile_id,
            remote_execution_binding=request.remote_execution_binding,
            canonical_execution_context=bound_context,
            canonical_execution_chain=chain,
        ),
        canonical_execution_context=bound_context,
        canonical_execution_chain=chain,
    )


@pytest.mark.parametrize("controlled", [False, True])
@pytest.mark.parametrize("ref_type", ["run", "run_handle"])
@pytest.mark.parametrize("state", list(RunnerQueueState))
def test_original_identity_survives_reconstruction(controlled, ref_type, state):
    request = _bound_submit_request() if controlled else _submit_request()
    raw = _reply(request, ref_type=ref_type, state=state)
    # Typed envelopes may contain valid nested mappings from a transport.
    raw = raw.model_copy(update={"run_handle": raw.run_handle.model_dump()})
    actual = validate_runner_submit_result(raw, request=request)
    assert actual.model_dump() == raw.model_dump(warnings=False)
    assert isinstance(actual.run_handle, RunHandle)
    raw.run_handle["task_id"] = "mutated.afterwards"
    raw.queue_status.run_id = "mutated.afterwards"
    assert actual.run_handle.task_id == request.input_bundle.task_id
    assert actual.queue_status.run_id == "run.synthetic"


@pytest.mark.parametrize(
    "kind,blocker",
    [
        ("dict", "runner_submit_invalid"),
        ("none", "runner_submit_invalid"),
        ("bad-state", "runner_submit_invalid"),
        ("bad-handle", "runner_submit_invalid"),
        ("wrong-status-run", "runner_submit_invalid"),
        ("request", "runner_submit_identity_mismatch"),
        ("task_id", "runner_submit_identity_mismatch"),
        ("runner_profile_id", "runner_submit_identity_mismatch"),
        ("empty-handle", "runner_submit_missing_handle"),
        ("blank-run", "runner_submit_missing_handle"),
        ("failure", "runner_submit_failed"),
        ("status-failure", "runner_submit_failed"),
    ],
)
def test_invalid_or_foreign_submit_response_is_rejected_without_private_detail(kind, blocker):
    request = _submit_request()
    raw = _reply(request)
    if kind == "dict":
        raw = raw.model_dump()
    elif kind == "none":
        raw = None
    elif kind == "bad-state":
        raw.queue_status.state = "invalid"
    elif kind == "bad-handle":
        raw.run_handle = {"run_id": "run.synthetic"}
    elif kind == "wrong-status-run":
        raw.queue_status.run_id = "other.run"
    elif kind == "request":
        raw.request_id = "other.request"
    elif kind in {"task_id", "runner_profile_id"}:
        setattr(raw.run_handle, kind, "other")
    elif kind == "empty-handle":
        raw.run_handle = None
    elif kind == "blank-run":
        raw.run_handle.run_id = raw.queue_status.run_id = " "
    else:
        failure = RunnerFailure(
            failure_id="synthetic.failure",
            kind=RunnerFailureKind.SUBMISSION_REJECTED,
            message="private backend detail",
            retryable=True,
        )
        if kind == "failure":
            raw.failure = failure
        else:
            raw.queue_status.failure = failure
    with pytest.raises(RunnerResponseBindingError, match=blocker) as exc:
        validate_runner_submit_result(raw, request=request)
    assert "private" not in str(exc.value)


@pytest.mark.parametrize(
    "field",
    ["research_decision_package_ref", "task_graph_ref", "task_ref", "submission_request_ref"],
)
def test_self_consistent_foreign_context_cannot_replace_original_request(field):
    request = _bound_submit_request()
    foreign = RunnerSubmitRequest.model_validate(request.model_dump())
    context = foreign.canonical_execution_context
    old_ref = getattr(context, field)
    context = context.model_copy(
        update={field: old_ref.model_copy(update={"ref_id": "other.identity"})}
    )
    # A self-consistent envelope can pass DTO validators while describing
    # another decision or graph. Compare against the actual original request.
    foreign.canonical_execution_context = context
    if field == "task_ref":
        foreign.input_bundle.task_id = "other.identity"
    if field == "submission_request_ref":
        foreign.request_id = "other.identity"
    raw = _reply(foreign)
    with pytest.raises(RunnerResponseBindingError, match="runner_submit_identity_mismatch"):
        validate_runner_submit_result(raw, request=request)


@pytest.mark.parametrize(
    "location,field",
    [
        ("envelope", "canonical_execution_context"),
        ("envelope", "canonical_execution_chain"),
        ("handle", "canonical_execution_context"),
        ("handle", "canonical_execution_chain"),
    ],
)
def test_declared_context_cannot_be_silently_stripped(location, field):
    request = _bound_submit_request()
    raw = _reply(request)
    setattr(raw if location == "envelope" else raw.run_handle, field, None)
    with pytest.raises(RunnerResponseBindingError):
        validate_runner_submit_result(raw, request=request)


def test_unrequested_controlled_context_cannot_be_injected():
    request = _submit_request()
    raw = _reply(_bound_submit_request())
    with pytest.raises(RunnerResponseBindingError, match="runner_submit_identity_mismatch"):
        validate_runner_submit_result(raw, request=request)
    assert validate_runner_submit_result(_reply(request), request=request).run_handle


def test_submit_reply_cannot_claim_a_future_parser_stage():
    request = _bound_submit_request()
    raw = _reply(request)
    chain = raw.canonical_execution_chain.with_stage(
        parser_receipt_ref=DomainRef(ref_id="unverified.parser", ref_type="parser_receipt")
    )
    raw.canonical_execution_chain = raw.run_handle.canonical_execution_chain = chain
    with pytest.raises(RunnerResponseBindingError, match="runner_submit_identity_mismatch"):
        validate_runner_submit_result(raw, request=request)


def _remote_request():
    request = _submit_request()
    request.execution_package.materialized_input_refs = [
        DomainRef(ref_id="synthetic.staging", ref_type="immutable_vasp_staging")
    ]
    request.remote_execution_binding = RemoteExecutionBindingV1.issue(
        runner_profile_ref=request.runner_profile_id,
        transport_target="synthetic.transport",
        namespace="synthetic.namespace",
        remote_workdir="/synthetic/synthetic.namespace",
        staged_ref=request.execution_package.materialized_input_refs[0],
        staged_manifest_sha256="a" * 64,
        staged_readback_receipt_id="synthetic.readback",
        authorization_ref=request.authorization.authorization_id,
        service_identity="synthetic.service",
        scheduler_identity="synthetic.scheduler",
        job_start_verifier_ref=DomainRef(
            ref_id="synthetic.verifier", ref_type="job_start_manifest_verifier"
        ),
    )
    return RunnerSubmitRequest.model_validate(request.model_dump())


@pytest.mark.parametrize("kind", ["valid", "removed", "injected", "replaced"])
def test_remote_binding_must_be_exactly_the_requested_namespace(kind):
    bound = _remote_request()
    request = _submit_request() if kind == "injected" else bound
    raw = _reply(bound)
    if kind == "removed":
        raw.run_handle.remote_execution_binding = None
    elif kind == "replaced":
        payload = bound.remote_execution_binding.model_dump(
            exclude={"binding_id", "contract_version"}
        )
        payload["namespace"] = "other.namespace"
        payload["remote_workdir"] = "/synthetic/other.namespace"
        payload["staged_ref"] = bound.remote_execution_binding.staged_ref
        payload["job_start_verifier_ref"] = bound.remote_execution_binding.job_start_verifier_ref
        raw.run_handle.remote_execution_binding = RemoteExecutionBindingV1.issue(**payload)
    if kind == "valid":
        assert validate_runner_submit_result(
            raw, request=request
        ).run_handle.remote_execution_binding
    else:
        with pytest.raises(RunnerResponseBindingError, match="runner_submit_identity_mismatch"):
            validate_runner_submit_result(raw, request=request)


def test_copied_invalid_request_is_rejected_even_if_reply_matches():
    request = _submit_request()
    request.runner_profile_id = "other.profile"
    with pytest.raises(RunnerResponseBindingError, match="runner_submit_request_invalid"):
        validate_runner_submit_result(_reply(request), request=request)
