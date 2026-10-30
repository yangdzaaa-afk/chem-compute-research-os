"""Exact existing task selection through the original queue and dispatcher."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Event

import pytest
from chem_compute_core.authorization import AuthorizationTicketModel

from chem_compute_campaign import CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskPriority,
    QueueTaskSpec,
    QueueTaskState,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    SqliteQueueConsumer,
)


class RecordingRunner(MockEngineRunner):
    def __init__(self, engine):
        super().__init__(engine, ("synthetic.runner",))
        self.calls = []

    def submit_task(self, **kwargs):
        self.calls.append(kwargs["task_id"])
        return super().submit_task(**kwargs)


@pytest.fixture(params=["memory", "sqlite"])
def selection_case(request, tmp_path):
    policy = {"allow": True}

    def authority(_ref):
        return AuthorizationTicketModel(
            authorization_ticket_id="synthetic.authority",
            approval_decision_ref="synthetic.approval",
            side_effect_level="P2",
            allowed_actions=["queue.enqueue", "queue.dispatch", "runner.dispatch"]
            if policy["allow"]
            else ["queue.enqueue"],
            runner_profile_refs=["synthetic.runner"],
            resource_limits={"max_cpus": 1, "max_walltime_minutes": 5},
            target_environment="development",
            stop_conditions=["stop on fixture failure"],
            expires_at=datetime.now(UTC) + timedelta(minutes=5),
        )

    options = dict(skip_authorization=False, authorization_ticket_resolver=authority)
    database = tmp_path / "synthetic-queue.sqlite3"

    def reopen():
        return SqliteQueueConsumer(database_path=database, **options)

    queue = InMemoryQueueConsumer(**options) if request.param == "memory" else reopen()
    specs = {}
    for index, (name, campaign, engine, priority, dependencies) in enumerate(
        [
            ("older", "campaign.selected", "vasp", QueueTaskPriority.CRITICAL, ()),
            ("other", "campaign.other", "vasp", QueueTaskPriority.CRITICAL, ()),
            ("gaussian", "campaign.selected", "gaussian", QueueTaskPriority.HIGH, ()),
            ("selected", "campaign.selected", "vasp", QueueTaskPriority.LOW, ()),
            ("child", "campaign.selected", "vasp", QueueTaskPriority.NORMAL, ("task.older",)),
        ]
    ):
        spec = QueueTaskSpec(
            task_id="task." + name,
            campaign_id=campaign,
            graph_id="graph." + campaign,
            node_id=name,
            engine_family=engine,
            runner_profile_ref="synthetic.runner",
            priority=priority,
            task_payload={"source": "synthetic.original." + name},
            authorization_ref=DomainRef(ref_type="authorization", ref_id="synthetic.authority"),
            decision_package_ref=DomainRef(ref_type="operation_request", ref_id="synthetic.daily"),
            depends_on_task_ids=dependencies,
            resource_hints={"max_cpus": 1, "max_walltime_minutes": 5},
            enqueued_at=datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=index),
        )
        queue.enqueue_task(spec)
        specs[spec.task_id] = spec
    dispatcher = InMemoryRunnerDispatcher(**options)
    runners = [RecordingRunner(engine) for engine in ("vasp", "gaussian")]
    for engine, runner in zip(("vasp", "gaussian"), runners, strict=True):
        dispatcher.register_runner(engine, runner)
    return dict(
        queue=queue,
        reopen=reopen if request.param == "sqlite" else lambda: queue,
        dispatcher=dispatcher,
        runners=runners,
        orchestrator=CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher),
        policy=policy,
        specs=specs,
    )


def _snapshot(c):
    return {task_id: c["queue"].get_task(task_id).model_dump(mode="json") for task_id in c["specs"]}


def _assert_others_unchanged(c, before):
    after = _snapshot(c)
    assert {k: v for k, v in after.items() if k != "task.selected"} == {
        k: v for k, v in before.items() if k != "task.selected"
    }


@pytest.mark.parametrize("campaign_id", [None, "campaign.selected"])
@pytest.mark.parametrize("engine_family", [None, "vasp"])
def test_exact_task_is_selected_before_priority_order_and_limit(
    selection_case, campaign_id, engine_family
):
    c = selection_case
    before = _snapshot(c)
    (receipt,) = c["orchestrator"].dispatch_ready_tasks(
        task_id="task.selected", campaign_id=campaign_id, engine_family=engine_family, limit=1
    )
    assert isinstance(receipt, RunnerDispatchReceipt)
    assert receipt.task_id == "task.selected"
    assert c["runners"][0].calls == ["task.selected"]
    assert c["runners"][1].calls == []
    assert c["queue"].get_task("task.selected").spec == c["specs"]["task.selected"]
    _assert_others_unchanged(c, before)
    restored = CampaignQueueOrchestrator(
        queue_consumer=c["reopen"](), runner_dispatcher=c["dispatcher"]
    )
    assert restored.dispatch_ready_tasks(task_id="task.selected", limit=1) == ()
    assert c["runners"][0].calls == ["task.selected"]
    _assert_others_unchanged(c, before)


@pytest.mark.parametrize(
    "options",
    [
        {"task_id": "task.missing"},
        {"task_id": "task.child"},
        {"task_id": "task.selected", "campaign_id": "campaign.other"},
        {"task_id": "task.selected", "engine_family": "gaussian"},
        {"task_id": " task.selected "},
    ],
)
def test_missing_unready_or_out_of_scope_selection_never_falls_back(selection_case, options):
    c = selection_case
    before = _snapshot(c)
    assert c["orchestrator"].dispatch_ready_tasks(**options, limit=1) == ()
    assert _snapshot(c) == before
    assert all(not r.calls for r in c["runners"])


@pytest.mark.parametrize("value", ["", "  ", 1, True, [], {}])
def test_invalid_task_selector_is_rejected_before_queue_observation(
    selection_case, monkeypatch, value
):
    c = selection_case
    before = _snapshot(c)

    def forbidden(**_kwargs):
        pytest.fail("invalid task selector reached queue discovery")

    monkeypatch.setattr(c["queue"], "get_ready_tasks", forbidden)
    with pytest.raises(ValueError, match="task_id"):
        c["orchestrator"].dispatch_ready_tasks(task_id=value, limit=1)
    assert _snapshot(c) == before


def test_selected_claim_is_found_beyond_limit_without_releasing_other_claims(selection_case):
    c = selection_case
    for task_id in ("task.older", "task.other", "task.gaussian", "task.selected"):
        c["queue"].claim_ready_task(task_id=task_id, claim_id="synthetic.claim." + task_id)
    before = _snapshot(c)
    restored = CampaignQueueOrchestrator(
        queue_consumer=c["reopen"](), runner_dispatcher=c["dispatcher"]
    )
    (failure,) = restored.dispatch_ready_tasks(task_id="task.selected", limit=1)
    assert isinstance(failure, RunnerDispatchFailure)
    assert failure.failure_kind == "dispatch_conflict"
    assert failure.task_id == "task.selected"
    assert _snapshot(c) == before
    assert all(not r.calls for r in c["runners"])


def test_other_claims_do_not_steal_selected_ready_task(selection_case):
    c = selection_case
    c["queue"].claim_ready_task(task_id="task.older", claim_id="synthetic.other.claim")
    before = _snapshot(c)
    (receipt,) = c["orchestrator"].dispatch_ready_tasks(task_id="task.selected", limit=1)
    assert receipt.task_id == "task.selected"
    _assert_others_unchanged(c, before)


def test_selection_does_not_grant_current_dispatch_authority(selection_case):
    c = selection_case
    before = _snapshot(c)
    c["policy"]["allow"] = False
    assert c["orchestrator"].dispatch_ready_tasks(task_id="task.selected", limit=1) == ()
    assert _snapshot(c) == before
    assert all(not r.calls for r in c["runners"])


def test_current_authority_is_rechecked_after_selection(selection_case, monkeypatch):
    c = selection_case
    before = _snapshot(c)
    read = c["queue"].get_ready_tasks

    def revoke(**kwargs):
        records = read(**kwargs)
        c["policy"]["allow"] = False
        return records

    monkeypatch.setattr(c["queue"], "get_ready_tasks", revoke)
    with pytest.raises(ValueError, match="Authorization denied"):
        c["orchestrator"].dispatch_ready_tasks(task_id="task.selected", limit=1)
    assert _snapshot(c) == before
    assert all(not r.calls for r in c["runners"])


def test_two_controllers_submit_selected_task_once(selection_case, monkeypatch):
    c = selection_case
    before = _snapshot(c)
    entered, release = Event(), Event()
    original = c["runners"][0].submit_task

    def block(**kwargs):
        entered.set()
        assert release.wait(10), "synthetic submit was not released"
        return original(**kwargs)

    monkeypatch.setattr(c["runners"][0], "submit_task", block)
    second = CampaignQueueOrchestrator(
        queue_consumer=c["reopen"](), runner_dispatcher=c["dispatcher"]
    )
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(
            c["orchestrator"].dispatch_ready_tasks, task_id="task.selected", limit=1
        )
        try:
            assert entered.wait(10), "synthetic submit not entered"
            (conflict,) = second.dispatch_ready_tasks(task_id="task.selected", limit=1)
            assert conflict.task_id == "task.selected"
            assert conflict.failure_kind == "dispatch_conflict"
        finally:
            release.set()
        (accepted,) = first.result(timeout=10)
    assert isinstance(accepted, RunnerDispatchReceipt)
    assert c["runners"][0].calls == ["task.selected"]
    assert c["queue"].get_task("task.selected").state == QueueTaskState.DISPATCHED
    _assert_others_unchanged(c, before)


def test_uncertain_selected_submission_retains_claim_without_resubmitting(
    selection_case, monkeypatch
):
    c = selection_case
    calls = []

    def uncertain(**kwargs):
        calls.append(kwargs["task_id"])
        raise OSError("synthetic accepted response lost")

    monkeypatch.setattr(c["runners"][0], "submit_task", uncertain)
    before = _snapshot(c)
    (uncertain_result,) = c["orchestrator"].dispatch_ready_tasks(task_id="task.selected", limit=1)
    assert uncertain_result.failure_kind == "submission_uncertain"
    held = c["queue"].get_task("task.selected")
    assert held.dispatch_claim_id
    restored = CampaignQueueOrchestrator(
        queue_consumer=c["reopen"](), runner_dispatcher=c["dispatcher"]
    )
    (conflict,) = restored.dispatch_ready_tasks(task_id="task.selected", limit=1)
    assert conflict.failure_kind == "dispatch_conflict"
    assert c["queue"].get_task("task.selected") == held
    assert calls == ["task.selected"]
    _assert_others_unchanged(c, before)
