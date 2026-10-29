"""Proposal-to-queue integration stays local, typed and restart-safe."""

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel

from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskState,
    SqliteQueueConsumer,
)


def _proposal() -> dict[str, object]:
    return {
        "proposal_id": "proposal.screen.001",
        "proposal_kind": "campaign_task_candidate",
        "campaign_task_ref": "candidate-task.screen.001",
        "candidate_ref": "candidate.structure.001",
        "rank": 1,
        "selection_score": 0.91,
        "uncertainty": 0.22,
        "selection_criterion_ref": "criterion.expected-improvement.v1",
        "selection_rationale": "ranked by configured acquisition score",
        "evidence_refs": ["evidence.ml.prediction.001"],
        "required_next_actions": ["review candidate structure before calculation"],
        "side_effect_performed": False,
    }


def _bind(queue: object, proposal: dict[str, object] | None = None) -> object:
    return bind_ml_campaign_proposal_to_queue(
        proposal=proposal or _proposal(),
        campaign_id="campaign.screen",
        graph_id="graph.screen",
        queue_consumer=queue,  # type: ignore[arg-type]
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.screen"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.screen"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture.vasp",
        resource_hints={"cpus": 1, "walltime_minutes": 5},
    )


def test_ml_proposal_binding_is_idempotent_and_preserves_evidence() -> None:
    queue = InMemoryQueueConsumer()

    first = _bind(queue)
    second = _bind(queue)

    assert first == second
    assert first.state == QueueTaskState.READY
    assert first.spec.task_id == "campaign.screen.ml-proposal.proposal.screen.001"
    assert first.spec.task_payload["candidate_ref"] == "candidate.structure.001"
    assert first.spec.evidence_refs == ("evidence.ml.prediction.001",)
    assert first.spec.task_payload["required_next_actions"] == [
        "review candidate structure before calculation"
    ]


def test_ml_proposal_binding_rejects_identity_drift() -> None:
    queue = InMemoryQueueConsumer()
    _bind(queue)
    changed = _proposal()
    changed["selection_score"] = 0.12

    with pytest.raises(ValueError, match="identity or payload drift"):
        bind_ml_campaign_proposal_to_queue(
            proposal=changed,
            campaign_id="campaign.screen",
            graph_id="graph.screen",
            queue_consumer=queue,
            authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.screen"),
            decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.screen"),
            engine_family="vasp",
            runner_profile_ref="runner.fixture.vasp",
        )


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("evidence_refs", [], "evidence_refs"),
        ("uncertainty", -0.1, "uncertainty"),
        ("selection_score", float("nan"), "selection_score"),
        ("proposal_kind", "external_evaluation_request", "proposal kind"),
        ("side_effect_performed", True, "performed side effect"),
    ],
)
def test_ml_proposal_binding_rejects_invalid_proposals(
    field: str, value: object, message: str
) -> None:
    proposal = _proposal()
    proposal[field] = value

    with pytest.raises(ValueError, match=message):
        _bind(InMemoryQueueConsumer(), proposal)


def test_ml_proposal_binding_survives_sqlite_restart(tmp_path: Path) -> None:
    database_path = tmp_path / "campaign-queue.sqlite"
    first_queue = SqliteQueueConsumer(database_path=database_path, skip_authorization=True)
    first = _bind(first_queue)

    restarted_queue = SqliteQueueConsumer(database_path=database_path, skip_authorization=True)
    second = _bind(restarted_queue)

    assert second.spec == first.spec
    assert second.state == QueueTaskState.READY
    assert restarted_queue.get_task(first.spec.task_id) == second


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_ml_proposal_consumes_existing_queue_authorization(tmp_path: Path, storage: str) -> None:
    current = AuthorizationTicketModel(
        authorization_ticket_id="auth.screen",
        approval_decision_ref="decision.screen",
        side_effect_level="P1",
        allowed_actions=["queue.enqueue", "queue.dispatch"],
        runner_profile_refs=["runner.fixture.vasp"],
        resource_limits={"max_cpus": 1, "max_walltime_minutes": 5},
        target_environment="development",
        stop_conditions=["Synthetic queue only; no runner execution"],
        expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
    kwargs = {"skip_authorization": False, "authorization_ticket_resolver": lambda ref: current}
    queue = (
        InMemoryQueueConsumer(**kwargs)
        if storage == "memory"
        else SqliteQueueConsumer(database_path=tmp_path / "authorized.sqlite3", **kwargs)
    )
    record = _bind(queue)
    assert _bind(queue) == record
    assert queue.get_ready_tasks() == (record,)
    current = None
    # Idempotent lookup is still read-only; it cannot turn revoked work executable.
    assert _bind(queue) == record
    assert queue.get_ready_tasks() == ()
    with pytest.raises(ValueError, match="missing_authorization_ticket"):
        queue.claim_ready_task(task_id=record.spec.task_id, claim_id="claim.fixture")
    assert queue.get_task(record.spec.task_id) == record
    proposal = _proposal()
    proposal["proposal_id"] = "proposal.another"
    with pytest.raises(ValueError, match="missing_authorization_ticket"):
        _bind(queue, proposal)
    assert queue.get_task("campaign.screen.ml-proposal.proposal.another") is None
