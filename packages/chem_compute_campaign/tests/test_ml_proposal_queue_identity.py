"""Candidate queue binding checks its complete validated JSON source on every path."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from chem_compute_campaign import bind_ml_campaign_proposal_to_queue
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    QueueTaskRecord,
    QueueTaskState,
    SqliteQueueConsumer,
)


def _bind(queue, hints=None):
    return bind_ml_campaign_proposal_to_queue(
        proposal={
            "proposal_id": "proposal.fixture",
            "campaign_task_ref": "candidate-task.fixture",
            "candidate_ref": "candidate.structure.fixture",
            "rank": 1,
            "selection_score": 0.91,
            "uncertainty": 0.22,
            "selection_criterion_ref": "criterion.fixture",
            "selection_rationale": "Synthetic candidate; no computation",
            "evidence_refs": ["evidence.fixture"],
        },
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=queue,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.fixture"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.fixture"),
        engine_family="vasp",
        runner_profile_ref="runner.fixture",
        resource_hints=hints if hints is not None else {"cpus": 1},
    )


@pytest.fixture(params=["memory", "sqlite"])
def queue(request, tmp_path):
    if request.param == "memory":
        return InMemoryQueueConsumer()
    return SqliteQueueConsumer(database_path=tmp_path / "queue.sqlite", skip_authorization=True)


TYPE_CHANGES = [(1, True), (True, 1), (0, False), (False, 0), (1, 1.0), (1.0, 1)]


@pytest.mark.parametrize(("before", "after"), TYPE_CHANGES)
def test_existing_candidate_rejects_nested_resource_type_drift(queue, before, after):
    first = _bind(queue, {"allocation": {"values": [before]}})
    original = queue.get_task(first.spec.task_id).model_dump_json()
    with pytest.raises(ValueError, match="identity or payload drift"):
        _bind(queue, {"allocation": {"values": [after]}})
    assert queue.get_task(first.spec.task_id).model_dump_json() == original


class _ReplyQueue:
    """Exercise the binding's port boundary; never starts a runner."""

    def __init__(self, path, transform):
        self.path, self.transform = path, transform
        self.reads = self.writes = 0
        self.record = _bind(InMemoryQueueConsumer(), {"allocation": {"values": [1]}})

    def get_task(self, task_id):
        self.reads += 1
        if self.path != "existing" and self.reads == 1:
            return None
        return self.transform(self.record.model_copy(deep=True))

    def enqueue_task(self, spec):
        self.writes += 1
        if self.path == "race":
            raise ValueError("synthetic concurrent insert")
        self.record = QueueTaskRecord(spec=spec, state=QueueTaskState.READY)
        return self.transform(self.record.model_copy(deep=True))


@pytest.mark.parametrize("path", ["existing", "race", "created"])
@pytest.mark.parametrize(("before", "after"), TYPE_CHANGES)
def test_candidate_port_response_rejects_json_type_drift(path, before, after):
    def transform(record):
        record.spec.resource_hints["allocation"]["values"][0] = after
        record.spec.task_payload["resource_hints"]["allocation"]["values"][0] = after
        return record

    port = _ReplyQueue(path, transform)
    port.record.spec.resource_hints["allocation"]["values"][0] = before
    port.record.spec.task_payload["resource_hints"]["allocation"]["values"][0] = before
    with pytest.raises(ValueError):
        _bind(port, {"allocation": {"values": [before]}})
    assert port.writes == (0 if path == "existing" else 1)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("task_id", "different.task"),
        ("campaign_id", "different.campaign"),
        ("graph_id", "different.graph"),
        ("node_id", "different.node"),
        ("engine_family", "gaussian"),
        ("runner_profile_ref", "different.runner"),
        ("evidence_refs", ("different.evidence",)),
        ("depends_on_task_ids", ("different.parent",)),
        ("authorization_ref", DomainRef(ref_type="authorization", ref_id="different.auth")),
        (
            "decision_package_ref",
            DomainRef(ref_type="research_decision", ref_id="different.decision"),
        ),
    ],
)
def test_successful_enqueue_must_return_the_original_candidate_spec(field, value):
    port = _ReplyQueue(
        "created",
        lambda record: record.model_copy(
            update={"spec": record.spec.model_copy(update={field: value})}
        ),
    )
    with pytest.raises(ValueError, match="identity or payload drift"):
        _bind(port, {"allocation": {"values": [1]}})
    assert port.reads == 1 and port.writes == 1


@pytest.mark.parametrize("path", ["existing", "race", "created"])
def test_candidate_queue_keeps_original_timestamp_exception_and_key_order(path):
    def transform(record):
        hints = {"allocation": {"values": [1]}}
        payload = dict(reversed(list(record.spec.task_payload.items())))
        return record.model_copy(
            update={
                "spec": record.spec.model_copy(
                    update={
                        "enqueued_at": datetime.now(UTC) - timedelta(days=1),
                        "resource_hints": hints,
                        "task_payload": payload,
                    }
                )
            }
        )

    port = _ReplyQueue(path, transform)
    actual = _bind(port, {"allocation": {"values": [1]}})
    assert actual.spec.task_id == port.record.spec.task_id
    assert port.writes == (0 if path == "existing" else 1)


@pytest.mark.parametrize("state", [QueueTaskState.RUNNING, QueueTaskState.COMPLETED])
def test_existing_candidate_preserves_current_execution_state_without_enqueue(state):
    port = _ReplyQueue(
        "existing",
        lambda record: record.model_copy(
            update={
                "state": state,
                "run_id": "run.fixture",
                "produced_evidence_refs": ("collected.fixture",),
            }
        ),
    )
    actual = _bind(port, {"allocation": {"values": [1]}})
    assert actual.state == state and actual.run_id == "run.fixture"
    assert actual.produced_evidence_refs == ("collected.fixture",)
    assert port.writes == 0


@pytest.mark.parametrize("path", ["existing", "race", "created"])
def test_candidate_response_is_detached_from_queue_port(path):
    handed_out = []

    def transform(record):
        handed_out.append(record)
        return record

    port = _ReplyQueue(path, transform)
    actual = _bind(port, {"allocation": {"values": [1]}})
    expected = actual.model_dump_json()
    handed_out[0].spec.resource_hints["allocation"]["values"].append(2)
    assert actual.model_dump_json() == expected


@pytest.mark.parametrize("path", ["existing", "created"])
def test_original_candidate_identity_is_frozen_before_port_io(path):
    hints = {"allocation": {"values": [1]}}

    def transform(record):
        hints["allocation"]["values"][0] = True
        record.spec.resource_hints["allocation"]["values"][0] = True
        record.spec.task_payload["resource_hints"]["allocation"]["values"][0] = True
        return record

    port = _ReplyQueue(path, transform)
    with pytest.raises(ValueError, match="identity or payload drift"):
        _bind(port, hints)


@pytest.mark.parametrize("path", ["existing", "race", "created"])
def test_unvalidated_candidate_response_cannot_bypass_models(path):
    port = _ReplyQueue(path, lambda record: record.model_copy(update={"state": "invented"}))
    with pytest.raises(ValueError):
        _bind(port, {"allocation": {"values": [1]}})


@pytest.mark.parametrize("path", ["existing", "race", "created"])
@pytest.mark.parametrize("invalid", ["record_contract", "spec_contract", "not_a_record"])
def test_candidate_reply_requires_original_queue_contract(path, invalid):
    def transform(record):
        if invalid == "not_a_record":
            return record.model_dump(mode="json")
        if invalid == "record_contract":
            return record.model_copy(update={"contract_version": "invented"})
        return record.model_copy(
            update={"spec": record.spec.model_copy(update={"contract_version": "invented"})}
        )

    with pytest.raises(ValueError):
        _bind(_ReplyQueue(path, transform), {"allocation": {"values": [1]}})


@pytest.mark.parametrize("changed", [False, True])
def test_lost_enqueue_acknowledgment_rechecks_persisted_source_without_rewrite(tmp_path, changed):
    database = tmp_path / "lost-ack.sqlite"

    class LostAckQueue(SqliteQueueConsumer):
        writes = 0

        def enqueue_task(self, spec):
            self.writes += 1
            if changed:
                spec.resource_hints["allocation"]["values"][0] = True
                spec.task_payload["resource_hints"]["allocation"]["values"][0] = True
            super().enqueue_task(spec)
            raise ValueError("synthetic lost acknowledgment after local commit")

    queue = LostAckQueue(database_path=database, skip_authorization=True)
    hints = {"allocation": {"values": [1]}}
    if changed:
        with pytest.raises(ValueError, match="identity or payload drift"):
            _bind(queue, hints)
    else:
        first = _bind(queue, hints)
        assert first.state == QueueTaskState.READY
    assert queue.writes == 1
    before = database.read_bytes()
    restored = SqliteQueueConsumer(database_path=database, skip_authorization=True)
    if changed:
        with pytest.raises(ValueError, match="identity or payload drift"):
            _bind(restored, {"allocation": {"values": [1]}})
    actual = _bind(restored, {"allocation": {"values": [True if changed else 1]}})
    assert actual.state == QueueTaskState.READY and actual.run_id is None
    assert database.read_bytes() == before


def test_nested_enqueue_time_remains_part_of_identity(queue):
    first = _bind(queue, {"allocation": {"enqueued_at": "old"}})
    original = deepcopy(first.model_dump(mode="json"))
    with pytest.raises(ValueError, match="identity or payload drift"):
        _bind(queue, {"allocation": {"enqueued_at": "new"}})
    assert queue.get_task(first.spec.task_id).model_dump(mode="json") == original


def test_lookup_callback_cannot_change_the_source_later_enqueued():
    hints = {"allocation": {"values": [1]}}
    observed = []

    class MutatingLookupQueue(InMemoryQueueConsumer):
        def get_task(self, task_id):
            hints["allocation"]["values"][0] = True
            return super().get_task(task_id)

        def enqueue_task(self, spec):
            observed.append(deepcopy(spec.resource_hints))
            return super().enqueue_task(spec)

    actual = _bind(MutatingLookupQueue(), hints)
    assert type(observed[0]["allocation"]["values"][0]) is int
    assert type(actual.spec.resource_hints["allocation"]["values"][0]) is int
    assert type(actual.spec.task_payload["resource_hints"]["allocation"]["values"][0]) is int
