"""Local integration: only the orchestrator advances the queue lifecycle."""

from pathlib import Path
from typing import Any

import pytest
from chem_compute_campaign.task_graph import CampaignDagNodeState, CampaignDagScheduleStatus

from chem_compute_campaign import (
    CampaignDagNodeSpec,
    CampaignQueueOrchestrator,
    bind_repair_branch_to_queue,
)
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskPriority,
    QueueTaskState,
    RunnerDispatchFailure,
    RunnerDispatchReceipt,
    RunnerQueueState,
)


class LocalResultRunner(MockEngineRunner):
    """Controllable runner returning refs to actual local test artifacts only."""

    def __init__(self, engine: str, artifact: Path) -> None:
        super().__init__(engine, ("default.runner",))
        self.artifact = artifact
        self.submissions: list[str] = []
        self.collections: list[str] = []
        self.empty_result = False

    def submit_task(self, **kwargs: Any) -> str:
        run_id = super().submit_task(**kwargs)
        self.submissions.append(run_id)
        return run_id

    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        self.collections.append(run_id)
        if self.empty_result:
            return ()
        self.artifact.read_bytes()  # Missing output must not become successful evidence.
        return (self.artifact.as_uri(),)


@pytest.fixture
def chain(tmp_path: Path) -> tuple:
    queue = InMemoryQueueConsumer()
    dispatcher = InMemoryRunnerDispatcher()
    runners = tuple(
        LocalResultRunner(engine, tmp_path / f"{engine}.txt") for engine in ("vasp", "gaussian")
    )
    for engine, runner in zip(("vasp", "gaussian"), runners, strict=True):
        dispatcher.register_runner(engine, runner)
    nodes = tuple(
        CampaignDagNodeSpec(
            node_id=node_id,
            engine_family=engine,
            owner_package=f"chem_compute_{engine}",
            node_type="compute_task",
            task_ref_id=f"task.{node_id}",
            task_ref_type="local_test_task",
            depends_on=dependencies,
            evidence_output_refs=(runner.artifact.as_uri(),),
            resource_hints={"cpus": 1},
        )
        for node_id, engine, dependencies, runner in (
            ("A", "vasp", (), runners[0]),
            ("B", "gaussian", ("A",), runners[1]),
        )
    )
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    context = {"campaign_id": "campaign", "graph_id": "graph", "nodes": nodes}
    orchestrator.submit_campaign(
        **context,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="test.auth"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="test.decision"),
    )
    return orchestrator, queue, dispatcher, runners, context


def complete(runner: LocalResultRunner, run_id: str) -> None:
    runner.artifact.write_text("local integration test output; not scientific evidence\n")
    runner.advance_to_completed(run_id)


@pytest.mark.parametrize("engine_family", [None, "vasp"])
def test_campaign_filter_precedes_dispatch_limit(chain: tuple, engine_family: str | None) -> None:
    orchestrator, queue, _, (vasp, gaussian), context = chain
    target_nodes = tuple(
        CampaignDagNodeSpec(
            node_id=f"target-{index}",
            engine_family="vasp",
            owner_package="chem_compute_vasp",
            node_type="compute_task",
            task_ref_id=f"task.target-{index}",
            task_ref_type="local_test_task",
        )
        for index in range(2)
    )
    orchestrator.submit_campaign(
        campaign_id="target",
        graph_id="target-graph",
        nodes=target_nodes,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="test.target.auth"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="test.target.decision"),
    )
    # The older campaign's A stays first in the global queue across both calls.
    for index in range(2):
        (receipt,) = orchestrator.dispatch_ready_tasks(
            campaign_id="target",
            engine_family=engine_family,
            limit=1,
        )
        assert isinstance(receipt, RunnerDispatchReceipt)
        assert receipt.task_id == f"target.target-{index}"
        assert queue.get_task("campaign.A").state == QueueTaskState.READY
    assert len(vasp.submissions) == 2
    assert gaussian.submissions == []
    assert orchestrator.dispatch_ready_tasks(campaign_id="target", limit=1) == ()
    assert orchestrator.get_campaign_status(**context).pending_tasks == 2


def test_campaign_filter_with_no_match_leaves_other_tasks_ready(chain: tuple) -> None:
    orchestrator, queue, _, (vasp, gaussian), _ = chain
    assert orchestrator.dispatch_ready_tasks(campaign_id="missing", limit=1) == ()
    assert queue.get_task("campaign.A").state == QueueTaskState.READY
    assert vasp.submissions == gaussian.submissions == []


def test_dispatch_claim_conflict_skips_runner_submission(chain: tuple) -> None:
    orchestrator, queue, _, (vasp, gaussian), _ = chain
    queue.claim_ready_task(task_id="campaign.A", claim_id="other-process-claim")

    (result,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")

    assert isinstance(result, RunnerDispatchFailure)
    assert result.failure_kind == "dispatch_conflict"
    assert result.retryable is True
    assert vasp.submissions == gaussian.submissions == []
    assert queue.get_task("campaign.A").dispatch_claim_id == "other-process-claim"


def test_two_engines_progress_only_through_orchestrator(chain: tuple) -> None:
    orchestrator, queue, _, (vasp, gaussian), context = chain
    status = orchestrator.get_campaign_status(**context)
    assert (status.pending_tasks, status.running_tasks, status.completed_tasks) == (2, 0, 0)
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING
    (first,) = orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    assert isinstance(first, RunnerDispatchReceipt)
    assert first.engine_family == "vasp"
    assert gaussian.submissions == []
    vasp.advance_to_running(first.run_id)
    schedule = orchestrator.poll_and_update(**context)
    assert schedule.status == CampaignDagScheduleStatus.RUNNING
    assert orchestrator.dispatch_ready_tasks() == ()
    status = orchestrator.get_campaign_status(**context)
    assert (status.pending_tasks, status.running_tasks, status.completed_tasks) == (1, 1, 0)

    complete(vasp, first.run_id)
    schedule = orchestrator.poll_and_update(**context)
    assert schedule.runnable_node_ids == ("B",)
    assert not schedule.real_compute_approved
    assert not schedule.dispatch_approved
    assert schedule.qualification_ceiling == "engineering_validation_only"
    assert schedule.nodes[0].produced_evidence_refs == (vasp.artifact.as_uri(),)
    assert queue.get_task("campaign.A").produced_evidence_refs == (vasp.artifact.as_uri(),)
    (second,) = orchestrator.dispatch_ready_tasks()
    assert isinstance(second, RunnerDispatchReceipt)
    assert second.engine_family == "gaussian"
    # A short task may finish before any RUNNING observation.
    complete(gaussian, second.run_id)
    status = orchestrator.get_campaign_status(**context)
    assert status.schedule_status == CampaignDagScheduleStatus.COMPLETED
    assert (
        status.pending_tasks,
        status.running_tasks,
        status.completed_tasks,
        status.failed_tasks,
        status.total_tasks,
    ) == (0, 0, 2, 0, 2)
    assert gaussian.collections == [second.run_id]


def test_old_run_collection_cannot_complete_new_queue_attempt(chain: tuple, monkeypatch) -> None:
    orchestrator, queue, dispatcher, (vasp, _), context = chain
    (old_dispatch,) = orchestrator.dispatch_ready_tasks()
    assert isinstance(old_dispatch, RunnerDispatchReceipt)
    complete(vasp, old_dispatch.run_id)

    collect = dispatcher.collect_artifacts

    def collect_after_retry(*, run_id: str) -> tuple[str, ...]:
        output_refs = collect(run_id=run_id)
        assert run_id == old_dispatch.run_id
        current = queue.get_task("campaign.A")
        retried = queue.mark_failed(
            task_id="campaign.A",
            failure_message="retry after old run completed",
            retryable=True,
            expected_run_id=current.run_id,
            expected_attempt_id=current.attempt_id,
        )
        assert retried.state == QueueTaskState.READY
        new_dispatch = queue.mark_dispatched(
            task_id="campaign.A",
            run_id="run.new.attempt",
            runner_profile_ref=current.spec.runner_profile_ref,
        )
        queue.update_runner_state(
            task_id="campaign.A",
            runner_state=RunnerQueueState.RUNNING,
            expected_run_id=new_dispatch.run_id,
            expected_attempt_id=new_dispatch.attempt_id,
        )
        return output_refs

    monkeypatch.setattr(dispatcher, "collect_artifacts", collect_after_retry)

    schedule = orchestrator.poll_and_update(**context)

    parent = queue.get_task("campaign.A")
    child = queue.get_task("campaign.B")
    assert parent.state == QueueTaskState.RUNNING
    assert parent.run_id == "run.new.attempt"
    assert parent.completion_receipt is None
    assert child.state == QueueTaskState.PENDING
    assert schedule.runnable_node_ids == ()


def test_repeated_poll_and_dispatch_do_not_repeat_work(chain: tuple) -> None:
    orchestrator, queue, _, (vasp, gaussian), context = chain
    (first,) = orchestrator.dispatch_ready_tasks()
    for _ in range(3):
        orchestrator.poll_and_update(**context)
        assert orchestrator.dispatch_ready_tasks() == ()
    complete(vasp, first.run_id)
    for _ in range(3):
        orchestrator.poll_and_update(**context)
    (second,) = orchestrator.dispatch_ready_tasks()
    complete(gaussian, second.run_id)
    for _ in range(3):
        assert orchestrator.poll_and_update(**context).status == CampaignDagScheduleStatus.COMPLETED
        assert orchestrator.dispatch_ready_tasks() == ()
    assert vasp.submissions == [first.run_id]
    assert gaussian.submissions == [second.run_id]
    assert vasp.collections == [first.run_id]
    assert gaussian.collections == [second.run_id]
    assert queue.get_metrics().completed_count == 2


@pytest.mark.parametrize("outcome", ["failed", "cancelled", "empty", "unexpected"])
def test_unsuccessful_or_unqualified_parent_blocks_child(chain: tuple, outcome: str) -> None:
    orchestrator, queue, _, (vasp, gaussian), context = chain
    (first,) = orchestrator.dispatch_ready_tasks()
    if outcome == "failed":
        vasp.advance_to_failed(first.run_id)
    elif outcome == "cancelled":
        vasp.cancel(first.run_id)
    else:
        if outcome == "empty":
            vasp.empty_result = True
        else:
            vasp.artifact = vasp.artifact.with_name("unexpected.txt")
        complete(vasp, first.run_id)
    for _ in range(2):
        schedule = orchestrator.poll_and_update(**context)
        assert schedule.status == CampaignDagScheduleStatus.BLOCKED
        assert schedule.nodes[1].state == CampaignDagNodeState.BLOCKED
        assert orchestrator.dispatch_ready_tasks() == ()
    status = orchestrator.get_campaign_status(**context)
    assert (status.completed_tasks, status.failed_tasks, status.pending_tasks) == (0, 1, 1)
    assert gaussian.submissions == []
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING


def test_collection_failure_never_unlocks_child_and_can_be_polled_again(chain: tuple) -> None:
    orchestrator, queue, _, (vasp, gaussian), context = chain
    (first,) = orchestrator.dispatch_ready_tasks()
    vasp.advance_to_completed(first.run_id)
    with pytest.raises(FileNotFoundError):
        orchestrator.poll_and_update(**context)
    assert queue.get_task("campaign.A").state != QueueTaskState.COMPLETED
    assert orchestrator.dispatch_ready_tasks() == ()
    assert gaussian.submissions == []
    complete(vasp, first.run_id)
    assert orchestrator.poll_and_update(**context).runnable_node_ids == ("B",)
    assert vasp.submissions == [first.run_id]


def test_missing_runner_failure_blocks_dependents(chain: tuple) -> None:
    _, queue, _, _, context = chain
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=queue, runner_dispatcher=InMemoryRunnerDispatcher()
    )
    (failure,) = orchestrator.dispatch_ready_tasks()
    assert isinstance(failure, RunnerDispatchFailure)
    assert failure.failure_kind == "runner_unavailable"
    assert not failure.retryable
    assert orchestrator.poll_and_update(**context).status == CampaignDagScheduleStatus.BLOCKED
    assert orchestrator.dispatch_ready_tasks() == ()


def test_bind_repair_branch_to_queue(chain: tuple) -> None:
    _, queue, _, _, context = chain
    repair_node = CampaignDagNodeSpec(
        node_id="repair",
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="repair",
        task_ref_id="repair.input",
        task_ref_type="local_test_task",
        resource_hints={"repair": True},
    )
    task = bind_repair_branch_to_queue(
        campaign_id=context["campaign_id"],
        graph_id=context["graph_id"],
        repair_node=repair_node,
        queue_consumer=queue,
        authorization_ref=DomainRef(ref_type="authorization", ref_id="test.repair.auth"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="test.repair.decision"),
    )
    assert task.spec.task_id == "campaign.repair.repair"
    assert task.spec.priority == QueueTaskPriority.HIGH
    assert task.state == QueueTaskState.READY
    assert task.spec.task_payload["repair"] is True
