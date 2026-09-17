from __future__ import annotations

from datetime import UTC, datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from chem_compute_core import (
    CampaignLedgerAction,
    CampaignLedgerParentLineage,
    CampaignLedgerReference,
    CampaignLedgerReferences,
    CampaignLedgerState,
    CampaignLedgerTransitionRequest,
    CampaignLedgerTransitionResult,
    allowed_campaign_ledger_actions,
    apply_campaign_ledger_transition,
    campaign_ledger_event_sha256,
    campaign_ledger_request_sha256,
    rebuild_campaign_ledger_projection,
)

NOW = datetime(2026, 7, 21, 8, 0, tzinfo=UTC)


def _ref(ref_id: str, digest: str = "a" * 64) -> CampaignLedgerReference:
    return CampaignLedgerReference(ref_id=ref_id, sha256=digest)


def _request(
    action: CampaignLedgerAction,
    *,
    expected_version: int,
    refs: CampaignLedgerReferences | None = None,
    parent_lineage: CampaignLedgerParentLineage | None = None,
) -> CampaignLedgerTransitionRequest:
    default_refs = {
        CampaignLedgerAction.REGISTER: CampaignLedgerReferences(
            lineage_refs=(_ref("campaign.plan"),)
        ),
        CampaignLedgerAction.AUTHORIZE: CampaignLedgerReferences(
            authorization_refs=(_ref("authorization.001"),)
        ),
        CampaignLedgerAction.SUBMIT: CampaignLedgerReferences(
            input_refs=(_ref("input.incar"),),
            runner_receipt_refs=(_ref("runner.receipt.001"),),
            submission_receipt_refs=(_ref("submission.001"),),
            scheduler_job_refs=(_ref("scheduler.job.001"),),
        ),
        CampaignLedgerAction.START: CampaignLedgerReferences(
            evidence_refs=(_ref("evidence.running"),)
        ),
        CampaignLedgerAction.COMPLETE_SCHEDULER: CampaignLedgerReferences(
            evidence_refs=(_ref("evidence.scheduler_completed"),)
        ),
        CampaignLedgerAction.COLLECT: CampaignLedgerReferences(
            output_refs=(_ref("output.outcar"),)
        ),
        CampaignLedgerAction.PARSE: CampaignLedgerReferences(
            evidence_refs=(_ref("evidence.parser"),)
        ),
        CampaignLedgerAction.FAIL: CampaignLedgerReferences(),
        CampaignLedgerAction.CANCEL: CampaignLedgerReferences(),
    }
    return CampaignLedgerTransitionRequest(
        campaign_id="campaign.alpha",
        task_key="relaxation.001",
        expected_version=expected_version,
        action=action,
        actor="test.operator",
        reason=f"test {action.value}",
        occurred_at=NOW,
        idempotency_key=f"campaign.alpha:relaxation.001:{action.value}:{expected_version}",
        refs=default_refs[action] if refs is None else refs,
        parent_lineage=parent_lineage,
    )


def _advance(
    previous: CampaignLedgerTransitionResult,
    action: CampaignLedgerAction,
) -> CampaignLedgerTransitionResult:
    return apply_campaign_ledger_transition(
        previous.projection,
        _request(action, expected_version=previous.projection.aggregate_version),
        prior_event=previous.event,
    )


def test_campaign_ledger_legal_path_fast_completion_and_replay() -> None:
    registered = apply_campaign_ledger_transition(
        None,
        _request(
            CampaignLedgerAction.REGISTER,
            expected_version=0,
            refs=CampaignLedgerReferences(lineage_refs=(_ref("campaign.plan"),)),
        ),
    )
    authorized = apply_campaign_ledger_transition(
        registered.projection,
        _request(
            CampaignLedgerAction.AUTHORIZE,
            expected_version=1,
            refs=CampaignLedgerReferences(authorization_refs=(_ref("authorization.001"),)),
        ),
        prior_event=registered.event,
    )
    submitted = apply_campaign_ledger_transition(
        authorized.projection,
        _request(
            CampaignLedgerAction.SUBMIT,
            expected_version=2,
            refs=CampaignLedgerReferences(
                input_refs=(_ref("input.incar"),),
                runner_receipt_refs=(_ref("runner.receipt.001"),),
                submission_receipt_refs=(_ref("submission.001"),),
                scheduler_job_refs=(_ref("slurm.123"),),
            ),
        ),
        prior_event=authorized.event,
    )
    completed = apply_campaign_ledger_transition(
        submitted.projection,
        _request(
            CampaignLedgerAction.COMPLETE_SCHEDULER,
            expected_version=3,
            refs=CampaignLedgerReferences(evidence_refs=(_ref("evidence.scheduler_completed"),)),
        ),
        prior_event=submitted.event,
    )
    collected = apply_campaign_ledger_transition(
        completed.projection,
        _request(
            CampaignLedgerAction.COLLECT,
            expected_version=4,
            refs=CampaignLedgerReferences(output_refs=(_ref("output.outcar"),)),
        ),
        prior_event=completed.event,
    )
    parsed = apply_campaign_ledger_transition(
        collected.projection,
        _request(
            CampaignLedgerAction.PARSE,
            expected_version=5,
            refs=CampaignLedgerReferences(evidence_refs=(_ref("evidence.parser"),)),
        ),
        prior_event=collected.event,
    )

    assert completed.projection.state is CampaignLedgerState.SCHEDULER_COMPLETED
    assert parsed.projection.state is CampaignLedgerState.PARSED
    assert parsed.projection.allowed_actions == ()
    assert parsed.event.previous_event_sha256 == collected.event.event_sha256
    assert parsed.event.event_sha256 == campaign_ledger_event_sha256(parsed.event)

    rebuilt = rebuild_campaign_ledger_projection(
        [
            registered.event,
            authorized.event,
            submitted.event,
            completed.event,
            collected.event,
            parsed.event,
        ]
    )
    assert rebuilt == parsed.projection


def test_campaign_ledger_legal_running_path_reaches_scheduler_completion() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    authorized = _advance(registered, CampaignLedgerAction.AUTHORIZE)
    submitted = _advance(authorized, CampaignLedgerAction.SUBMIT)
    running = _advance(submitted, CampaignLedgerAction.START)
    completed = _advance(running, CampaignLedgerAction.COMPLETE_SCHEDULER)

    assert running.projection.state is CampaignLedgerState.RUNNING
    assert completed.event.previous_state is CampaignLedgerState.RUNNING
    assert completed.projection.state is CampaignLedgerState.SCHEDULER_COMPLETED
    assert (
        rebuild_campaign_ledger_projection(
            [registered.event, authorized.event, submitted.event, running.event, completed.event]
        )
        == completed.projection
    )


@pytest.mark.parametrize(
    ("action", "expected_version"),
    [
        (CampaignLedgerAction.SUBMIT, 1),
        (CampaignLedgerAction.PARSE, 0),
    ],
)
def test_campaign_ledger_rejects_illegal_transitions(
    action: CampaignLedgerAction, expected_version: int
) -> None:
    projection = None
    prior_event = None
    if expected_version:
        registered = apply_campaign_ledger_transition(
            None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
        )
        projection = registered.projection
        prior_event = registered.event

    with pytest.raises(ValueError, match="not allowed"):
        apply_campaign_ledger_transition(
            projection,
            _request(action, expected_version=expected_version),
            prior_event=prior_event,
        )


@pytest.mark.parametrize(
    "terminal_action", [CampaignLedgerAction.FAIL, CampaignLedgerAction.CANCEL]
)
def test_campaign_ledger_terminal_states_cannot_reopen(
    terminal_action: CampaignLedgerAction,
) -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    terminal = apply_campaign_ledger_transition(
        registered.projection,
        _request(terminal_action, expected_version=1),
        prior_event=registered.event,
    )

    assert terminal.projection.allowed_actions == ()
    with pytest.raises(ValueError, match="not allowed"):
        apply_campaign_ledger_transition(
            terminal.projection,
            _request(CampaignLedgerAction.AUTHORIZE, expected_version=2),
            prior_event=terminal.event,
        )


def test_campaign_ledger_freezes_inputs_and_preserves_append_only_refs() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    authorized = apply_campaign_ledger_transition(
        registered.projection,
        _request(CampaignLedgerAction.AUTHORIZE, expected_version=1),
        prior_event=registered.event,
    )
    submitted = apply_campaign_ledger_transition(
        authorized.projection,
        _request(
            CampaignLedgerAction.SUBMIT,
            expected_version=2,
            refs=CampaignLedgerReferences(
                input_refs=(_ref("input.poscar"),),
                runner_receipt_refs=(_ref("runner.receipt.001"),),
                submission_receipt_refs=(_ref("submission.001"),),
                scheduler_job_refs=(_ref("scheduler.job.001"),),
            ),
        ),
        prior_event=authorized.event,
    )

    with pytest.raises(ValueError, match="input refs are frozen"):
        apply_campaign_ledger_transition(
            submitted.projection,
            _request(
                CampaignLedgerAction.COMPLETE_SCHEDULER,
                expected_version=3,
                refs=CampaignLedgerReferences(input_refs=(_ref("input.incar"),)),
            ),
            prior_event=submitted.event,
        )
    with pytest.raises(ValueError, match="cannot be rebound"):
        apply_campaign_ledger_transition(
            submitted.projection,
            _request(
                CampaignLedgerAction.COMPLETE_SCHEDULER,
                expected_version=3,
                refs=CampaignLedgerReferences(input_refs=(_ref("input.poscar", "b" * 64),)),
            ),
            prior_event=submitted.event,
        )


def test_campaign_ledger_requires_parent_lineage_only_for_new_aggregate() -> None:
    parent = CampaignLedgerParentLineage(
        campaign_id="campaign.parent",
        task_key="relaxation.000",
        event_sha256="c" * 64,
    )
    registered = apply_campaign_ledger_transition(
        None,
        _request(
            CampaignLedgerAction.REGISTER,
            expected_version=0,
            parent_lineage=parent,
        ),
    )
    assert registered.projection.parent_lineage == parent

    with pytest.raises(ValueError, match="only be bound when registering"):
        apply_campaign_ledger_transition(
            registered.projection,
            _request(
                CampaignLedgerAction.AUTHORIZE,
                expected_version=1,
                parent_lineage=parent,
            ),
            prior_event=registered.event,
        )


def test_campaign_ledger_hashes_are_canonical_and_hash_chain_tampering_fails() -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0)
    reordered = CampaignLedgerTransitionRequest(**request.model_dump())
    assert campaign_ledger_request_sha256(request) == campaign_ledger_request_sha256(reordered)

    first = apply_campaign_ledger_transition(None, request)
    second = apply_campaign_ledger_transition(
        first.projection,
        _request(CampaignLedgerAction.AUTHORIZE, expected_version=1),
        prior_event=first.event,
    )
    tampered_without_hash = second.event.model_copy(update={"previous_event_sha256": "d" * 64})
    tampered = tampered_without_hash.model_copy(
        update={"event_sha256": campaign_ledger_event_sha256(tampered_without_hash)}
    )
    with pytest.raises(ValueError, match="previous event hash"):
        rebuild_campaign_ledger_projection([first.event, tampered])


def test_campaign_ledger_forbids_science_claim_submit_and_promotion_authority() -> None:
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CampaignLedgerTransitionRequest(
            **_request(CampaignLedgerAction.REGISTER, expected_version=0).model_dump(),
            qualified=True,
        )
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CampaignLedgerReferences(claim_released=(_ref("claim.001"),))
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CampaignLedgerReferences(submit_permission=(_ref("permission.001"),))


def test_campaign_ledger_revalidates_model_copy_inputs_before_transition() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    valid_request = _request(CampaignLedgerAction.AUTHORIZE, expected_version=1)

    with pytest.raises(ValidationError):
        apply_campaign_ledger_transition(
            registered.projection.model_copy(update={"contract_version": "v0"}),
            valid_request,
            prior_event=registered.event,
        )
    with pytest.raises(ValidationError):
        apply_campaign_ledger_transition(
            registered.projection,
            valid_request.model_copy(update={"expected_version": -1}),
            prior_event=registered.event,
        )
    with pytest.raises(ValueError, match="projection does not match prior event"):
        apply_campaign_ledger_transition(
            registered.projection.model_copy(update={"allowed_actions": ()}),
            valid_request,
            prior_event=registered.event,
        )
    with pytest.raises(ValidationError):
        invalid_refs = CampaignLedgerReferences.model_construct(
            input_refs=(_ref("input"), _ref("input"))
        )
        apply_campaign_ledger_transition(
            registered.projection,
            valid_request.model_copy(update={"refs": invalid_refs}),
            prior_event=registered.event,
        )


def test_campaign_ledger_rebuild_revalidates_events_and_contract_version() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )

    with pytest.raises(ValidationError):
        rebuild_campaign_ledger_projection(
            [registered.event.model_copy(update={"contract_version": "v0"})]
        )
    invalid_actions = registered.event.model_copy(update={"allowed_actions": ()})
    invalid_actions = invalid_actions.model_copy(
        update={"event_sha256": campaign_ledger_event_sha256(invalid_actions)}
    )
    with pytest.raises(ValueError, match="allowed actions"):
        rebuild_campaign_ledger_projection([invalid_actions])


def test_campaign_ledger_normalizes_aware_occurrence_time_for_hashing() -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0)
    equivalent_offset = request.model_copy(
        update={"occurred_at": datetime(2026, 7, 21, 16, 0, tzinfo=timezone(timedelta(hours=8)))}
    )
    assert request.occurred_at == equivalent_offset.occurred_at
    assert campaign_ledger_request_sha256(request) == campaign_ledger_request_sha256(
        equivalent_offset
    )

    with pytest.raises(ValidationError, match="timezone-aware"):
        naive_payload = request.model_dump()
        naive_payload["occurred_at"] = datetime(2026, 7, 21, 8, 0)
        CampaignLedgerTransitionRequest(**naive_payload)


def test_campaign_ledger_rejects_duplicate_reference_ids_even_with_same_hash() -> None:
    duplicated = _ref("input.incar")
    with pytest.raises(ValidationError, match="duplicate"):
        CampaignLedgerReferences(input_refs=(duplicated, duplicated))

    registered = apply_campaign_ledger_transition(
        None,
        _request(
            CampaignLedgerAction.REGISTER,
            expected_version=0,
            refs=CampaignLedgerReferences(lineage_refs=(_ref("campaign.plan"),)),
        ),
    )
    replay = apply_campaign_ledger_transition(
        registered.projection,
        _request(
            CampaignLedgerAction.AUTHORIZE,
            expected_version=1,
            refs=CampaignLedgerReferences(
                lineage_refs=(_ref("campaign.plan"),),
                authorization_refs=(_ref("authorization.001"),),
            ),
        ),
        prior_event=registered.event,
    )
    assert replay.projection.refs.lineage_refs == registered.projection.refs.lineage_refs


def test_campaign_ledger_requires_prior_event_and_rejects_projection_tampering() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    authorize = _request(CampaignLedgerAction.AUTHORIZE, expected_version=1)

    with pytest.raises(ValueError, match="prior event is required"):
        apply_campaign_ledger_transition(registered.projection, authorize)
    with pytest.raises(ValueError, match="prior event must be absent"):
        apply_campaign_ledger_transition(
            None,
            _request(CampaignLedgerAction.REGISTER, expected_version=0),
            prior_event=registered.event,
        )

    tampered = registered.projection.model_copy(
        update={
            "state": CampaignLedgerState.AUTHORIZED,
            "allowed_actions": (
                CampaignLedgerAction.SUBMIT,
                CampaignLedgerAction.FAIL,
                CampaignLedgerAction.CANCEL,
            ),
        }
    )
    with pytest.raises(ValueError, match="projection does not match prior event"):
        apply_campaign_ledger_transition(
            tampered,
            authorize,
            prior_event=registered.event,
        )

    tampered_prior = registered.event.model_copy(update={"reason": "tampered"})
    with pytest.raises(ValueError, match="prior event hash"):
        apply_campaign_ledger_transition(
            registered.projection,
            authorize,
            prior_event=tampered_prior,
        )


def test_campaign_ledger_replay_rejects_aggregate_swap() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    authorized = _advance(registered, CampaignLedgerAction.AUTHORIZE)
    swapped = authorized.event.model_copy(update={"campaign_id": "campaign.beta"})
    swapped = swapped.model_copy(update={"event_sha256": campaign_ledger_event_sha256(swapped)})

    with pytest.raises(ValueError, match="aggregate key"):
        rebuild_campaign_ledger_projection([registered.event, swapped])


def test_campaign_ledger_replay_rejects_duplicate_and_conflicting_idempotency() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    authorized = _advance(registered, CampaignLedgerAction.AUTHORIZE)

    duplicate = authorized.event.model_copy(
        update={
            "idempotency_key": registered.event.idempotency_key,
            "request_sha256": registered.event.request_sha256,
        }
    )
    duplicate = duplicate.model_copy(
        update={"event_sha256": campaign_ledger_event_sha256(duplicate)}
    )
    with pytest.raises(ValueError, match="duplicate idempotency key"):
        rebuild_campaign_ledger_projection([registered.event, duplicate])

    conflict = authorized.event.model_copy(
        update={"idempotency_key": registered.event.idempotency_key}
    )
    conflict = conflict.model_copy(update={"event_sha256": campaign_ledger_event_sha256(conflict)})
    with pytest.raises(ValueError, match="idempotency key conflict"):
        rebuild_campaign_ledger_projection([registered.event, conflict])


def test_campaign_ledger_enforces_action_evidence_requirements() -> None:
    with pytest.raises(ValueError, match="register requires"):
        apply_campaign_ledger_transition(
            None,
            _request(
                CampaignLedgerAction.REGISTER,
                expected_version=0,
                refs=CampaignLedgerReferences(),
            ),
        )

    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    with pytest.raises(ValueError, match="authorize requires"):
        apply_campaign_ledger_transition(
            registered.projection,
            _request(
                CampaignLedgerAction.AUTHORIZE,
                expected_version=1,
                refs=CampaignLedgerReferences(),
            ),
            prior_event=registered.event,
        )

    authorized = _advance(registered, CampaignLedgerAction.AUTHORIZE)
    with pytest.raises(ValueError, match="submit requires"):
        apply_campaign_ledger_transition(
            authorized.projection,
            _request(
                CampaignLedgerAction.SUBMIT,
                expected_version=2,
                refs=CampaignLedgerReferences(),
            ),
            prior_event=authorized.event,
        )

    complete_submit_refs = CampaignLedgerReferences(
        input_refs=(_ref("input.incar"),),
        runner_receipt_refs=(_ref("runner.receipt.001"),),
        submission_receipt_refs=(_ref("submission.001"),),
        scheduler_job_refs=(_ref("scheduler.job.001"),),
    )
    for missing_field in (
        "runner_receipt_refs",
        "submission_receipt_refs",
        "scheduler_job_refs",
    ):
        with pytest.raises(ValueError, match="submit requires new"):
            apply_campaign_ledger_transition(
                authorized.projection,
                _request(
                    CampaignLedgerAction.SUBMIT,
                    expected_version=2,
                    refs=complete_submit_refs.model_copy(update={missing_field: ()}),
                ),
                prior_event=authorized.event,
            )

    submitted = _advance(authorized, CampaignLedgerAction.SUBMIT)
    for action in (CampaignLedgerAction.START, CampaignLedgerAction.COMPLETE_SCHEDULER):
        with pytest.raises(ValueError, match="new evidence"):
            apply_campaign_ledger_transition(
                submitted.projection,
                _request(action, expected_version=3, refs=CampaignLedgerReferences()),
                prior_event=submitted.event,
            )

    refs_without_runner = submitted.event.refs.model_copy(update={"runner_receipt_refs": ()})
    prior_without_runner = submitted.event.model_copy(update={"refs": refs_without_runner})
    prior_without_runner = prior_without_runner.model_copy(
        update={"event_sha256": campaign_ledger_event_sha256(prior_without_runner)}
    )
    projection_without_runner = submitted.projection.model_copy(
        update={
            "refs": refs_without_runner,
            "last_event_sha256": prior_without_runner.event_sha256,
        }
    )
    with pytest.raises(ValueError, match="cumulative submission evidence"):
        apply_campaign_ledger_transition(
            projection_without_runner,
            _request(CampaignLedgerAction.START, expected_version=3),
            prior_event=prior_without_runner,
        )

    completed = _advance(submitted, CampaignLedgerAction.COMPLETE_SCHEDULER)
    with pytest.raises(ValueError, match="collect requires"):
        apply_campaign_ledger_transition(
            completed.projection,
            _request(
                CampaignLedgerAction.COLLECT,
                expected_version=4,
                refs=CampaignLedgerReferences(),
            ),
            prior_event=completed.event,
        )

    collected = _advance(completed, CampaignLedgerAction.COLLECT)
    with pytest.raises(ValueError, match="parse requires"):
        apply_campaign_ledger_transition(
            collected.projection,
            _request(
                CampaignLedgerAction.PARSE,
                expected_version=5,
                refs=CampaignLedgerReferences(),
            ),
            prior_event=collected.event,
        )


def test_campaign_ledger_rejects_cross_group_reference_rebinding() -> None:
    shared = _ref("shared.ref")
    same_hash = CampaignLedgerReferences(
        lineage_refs=(shared,),
        evidence_refs=(shared,),
    )
    assert same_hash.lineage_refs[0] == same_hash.evidence_refs[0]

    with pytest.raises(ValidationError, match="across groups"):
        CampaignLedgerReferences(
            lineage_refs=(shared,),
            evidence_refs=(_ref("shared.ref", "b" * 64),),
        )

    registered = apply_campaign_ledger_transition(
        None,
        _request(
            CampaignLedgerAction.REGISTER,
            expected_version=0,
            refs=CampaignLedgerReferences(lineage_refs=(shared,)),
        ),
    )
    with pytest.raises(ValidationError, match="across groups"):
        apply_campaign_ledger_transition(
            registered.projection,
            _request(
                CampaignLedgerAction.AUTHORIZE,
                expected_version=1,
                refs=CampaignLedgerReferences(authorization_refs=(_ref("shared.ref", "b" * 64),)),
            ),
            prior_event=registered.event,
        )


def test_campaign_ledger_canonical_hashes_match_golden_values() -> None:
    request = _request(CampaignLedgerAction.REGISTER, expected_version=0)
    registered = apply_campaign_ledger_transition(None, request)

    assert campaign_ledger_request_sha256(request) == (
        "c462e1a4215684420c3e1764946ac7e9ff7a0202ccf7be5856037fd413e3b06a"
    )
    assert registered.event.event_sha256 == (
        "cbbf7d62abab0049e6e9ddee08be396929edc1f2e20e3ad16044c1f5de6c9ae5"
    )


def test_allowed_campaign_ledger_actions_are_exact_for_every_state() -> None:
    assert allowed_campaign_ledger_actions(None) == (CampaignLedgerAction.REGISTER,)
    assert allowed_campaign_ledger_actions(CampaignLedgerState.REGISTERED) == (
        CampaignLedgerAction.AUTHORIZE,
        CampaignLedgerAction.FAIL,
        CampaignLedgerAction.CANCEL,
    )
    assert allowed_campaign_ledger_actions(CampaignLedgerState.AUTHORIZED) == (
        CampaignLedgerAction.SUBMIT,
        CampaignLedgerAction.FAIL,
        CampaignLedgerAction.CANCEL,
    )
    assert allowed_campaign_ledger_actions(CampaignLedgerState.SUBMITTED) == (
        CampaignLedgerAction.START,
        CampaignLedgerAction.COMPLETE_SCHEDULER,
        CampaignLedgerAction.FAIL,
        CampaignLedgerAction.CANCEL,
    )
    assert allowed_campaign_ledger_actions(CampaignLedgerState.RUNNING) == (
        CampaignLedgerAction.COMPLETE_SCHEDULER,
        CampaignLedgerAction.FAIL,
        CampaignLedgerAction.CANCEL,
    )
    assert allowed_campaign_ledger_actions(CampaignLedgerState.SCHEDULER_COMPLETED) == (
        CampaignLedgerAction.COLLECT,
        CampaignLedgerAction.FAIL,
        CampaignLedgerAction.CANCEL,
    )
    assert allowed_campaign_ledger_actions(CampaignLedgerState.COLLECTED) == (
        CampaignLedgerAction.PARSE,
        CampaignLedgerAction.FAIL,
        CampaignLedgerAction.CANCEL,
    )
    for terminal_state in (
        CampaignLedgerState.PARSED,
        CampaignLedgerState.FAILED,
        CampaignLedgerState.CANCELLED,
    ):
        assert allowed_campaign_ledger_actions(terminal_state) == ()


def test_campaign_ledger_first_replay_rejects_register_output_refs() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )
    invalid_refs = registered.event.refs.model_copy(
        update={"output_refs": (_ref("output.forbidden"),)}
    )
    invalid_event = registered.event.model_copy(update={"refs": invalid_refs})
    invalid_event = invalid_event.model_copy(
        update={"event_sha256": campaign_ledger_event_sha256(invalid_event)}
    )

    with pytest.raises(ValueError, match="output refs"):
        rebuild_campaign_ledger_projection([invalid_event])


def test_campaign_ledger_rejects_self_parent_lineage() -> None:
    with pytest.raises(ValueError, match="own parent"):
        apply_campaign_ledger_transition(
            None,
            _request(
                CampaignLedgerAction.REGISTER,
                expected_version=0,
                parent_lineage=CampaignLedgerParentLineage(
                    campaign_id="campaign.alpha",
                    task_key="relaxation.001",
                    event_sha256="c" * 64,
                ),
            ),
        )


def test_campaign_ledger_transition_result_rejects_tampered_components() -> None:
    registered = apply_campaign_ledger_transition(
        None, _request(CampaignLedgerAction.REGISTER, expected_version=0)
    )

    with pytest.raises(ValidationError, match="event hash"):
        CampaignLedgerTransitionResult(
            event=registered.event.model_copy(update={"reason": "tampered"}),
            projection=registered.projection,
        )

    with pytest.raises(ValidationError, match="projection does not match event"):
        CampaignLedgerTransitionResult(
            event=registered.event,
            projection=registered.projection.model_copy(update={"aggregate_version": 2}),
        )
