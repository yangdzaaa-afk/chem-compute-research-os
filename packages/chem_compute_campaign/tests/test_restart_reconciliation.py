"""Restart reconciliation tests for the local Campaign queue path."""

from __future__ import annotations

from pathlib import Path

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryRunnerDispatcher,
    MockEngineRunner,
    QueueTaskState,
    SqliteQueueConsumer,
)


def _node(node_id: str = "A", *, evidence_output_refs: tuple[str, ...] = ()) -> CampaignDagNodeSpec:
    return CampaignDagNodeSpec(
        node_id=node_id,
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="compute_task",
        task_ref_id=f"task.{node_id}",
        task_ref_type="local_test_task",
        resource_hints={"cpus": 1},
        evidence_output_refs=evidence_output_refs,
    )


def _orchestrator(
    database: Path, dispatcher: InMemoryRunnerDispatcher
) -> CampaignQueueOrchestrator:
    return CampaignQueueOrchestrator(
        queue_consumer=SqliteQueueConsumer(database_path=database),
        runner_dispatcher=dispatcher,
    )


def _submit_and_dispatch(
    database: Path, dispatcher: InMemoryRunnerDispatcher, *, campaign_id: str = "campaign"
) -> tuple[CampaignQueueOrchestrator, str]:
    orchestrator = _orchestrator(database, dispatcher)
    orchestrator.submit_campaign(
        campaign_id=campaign_id,
        graph_id=f"{campaign_id}.graph",
        nodes=(_node(),),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.test"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.test"),
    )
    (receipt,) = orchestrator.dispatch_ready_tasks(campaign_id=campaign_id)
    return orchestrator, receipt.run_id


def test_reconcile_completed_run_after_sqlite_restart_collects_once(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    dispatcher = InMemoryRunnerDispatcher()
    runner = MockEngineRunner("vasp", ("default.runner",))
    dispatcher.register_runner(engine_family="vasp", runner=runner)
    _, run_id = _submit_and_dispatch(database, dispatcher)
    runner.advance_to_completed(run_id)

    restarted = _orchestrator(database, dispatcher)
    reports = restarted.reconcile_active_tasks(
        campaign_id="campaign", graph_id="campaign.graph", nodes=(_node(),)
    )

    assert len(reports) == 1
    assert reports[0].disposition == "reconciled_completed"
    assert reports[0].before_state == QueueTaskState.DISPATCHED
    assert reports[0].after_state == QueueTaskState.COMPLETED
    assert reports[0].evidence_refs
    assert (
        restarted.reconcile_active_tasks(
            campaign_id="campaign", graph_id="campaign.graph", nodes=(_node(),)
        )
        == ()
    )


def test_reconcile_running_run_keeps_active_without_resubmission(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    dispatcher = InMemoryRunnerDispatcher()
    runner = MockEngineRunner("vasp", ("default.runner",))
    dispatcher.register_runner(engine_family="vasp", runner=runner)
    _, run_id = _submit_and_dispatch(database, dispatcher)
    runner.advance_to_running(run_id)

    restarted = _orchestrator(database, dispatcher)
    report = restarted.reconcile_active_tasks(
        campaign_id="campaign", graph_id="campaign.graph", nodes=(_node(),)
    )[0]

    assert report.disposition == "observed_active"
    assert report.after_state == QueueTaskState.RUNNING
    assert restarted._queue.get_task("campaign.A").run_id == run_id


def test_unknown_run_is_actionable_and_leaves_queue_unchanged(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    original_dispatcher = InMemoryRunnerDispatcher()
    runner = MockEngineRunner("vasp", ("default.runner",))
    original_dispatcher.register_runner(engine_family="vasp", runner=runner)
    _, run_id = _submit_and_dispatch(database, original_dispatcher)

    restarted = _orchestrator(database, InMemoryRunnerDispatcher())
    report = restarted.reconcile_active_tasks(
        campaign_id="campaign", graph_id="campaign.graph", nodes=(_node(),)
    )[0]

    assert report.disposition == "needs_attention"
    assert report.blockers == ("runner_status_unavailable",)
    assert report.after_state == QueueTaskState.DISPATCHED
    assert restarted._queue.get_task("campaign.A").run_id == run_id


def test_unresolved_dispatch_claim_is_actionable_without_resubmission(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    dispatcher = InMemoryRunnerDispatcher()
    runner = MockEngineRunner("vasp", ("default.runner",))
    dispatcher.register_runner(engine_family="vasp", runner=runner)
    orchestrator = _orchestrator(database, dispatcher)
    orchestrator.submit_campaign(
        campaign_id="campaign",
        graph_id="campaign.graph",
        nodes=(_node(),),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth.test"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision.test"),
    )
    orchestrator._queue.claim_ready_task(task_id="campaign.A", claim_id="crashed-process")

    restarted = _orchestrator(database, dispatcher)
    report = restarted.reconcile_active_tasks(
        campaign_id="campaign", graph_id="campaign.graph", nodes=(_node(),)
    )[0]

    assert report.disposition == "needs_attention"
    assert report.blockers == ("dispatch_claim_unresolved",)
    assert restarted._queue.get_task("campaign.A").dispatch_claim_id == "crashed-process"
    assert runner._runs == {}


def test_missing_node_binding_is_actionable_without_mutation(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    dispatcher = InMemoryRunnerDispatcher()
    runner = MockEngineRunner("vasp", ("default.runner",))
    dispatcher.register_runner(engine_family="vasp", runner=runner)
    _submit_and_dispatch(database, dispatcher)

    restarted = _orchestrator(database, dispatcher)
    report = restarted.reconcile_active_tasks(
        campaign_id="campaign", graph_id="campaign.graph", nodes=(_node("other"),)
    )[0]

    assert report.disposition == "needs_attention"
    assert report.blockers == ("campaign_node_binding_missing",)
    assert report.after_state == QueueTaskState.DISPATCHED


class EmptyEvidenceRunner(MockEngineRunner):
    def collect_artifacts(self, run_id: str) -> tuple[str, ...]:
        super().collect_artifacts(run_id)
        return ()


def test_completed_run_with_incomplete_evidence_is_failed_closed(tmp_path) -> None:
    database = tmp_path / "queue.sqlite3"
    dispatcher = InMemoryRunnerDispatcher()
    runner = EmptyEvidenceRunner("vasp", ("default.runner",))
    dispatcher.register_runner(engine_family="vasp", runner=runner)
    _, run_id = _submit_and_dispatch(database, dispatcher)
    runner.advance_to_completed(run_id)

    restarted = _orchestrator(database, dispatcher)
    report = restarted.reconcile_active_tasks(
        campaign_id="campaign",
        graph_id="campaign.graph",
        nodes=(_node(evidence_output_refs=("expected-evidence",)),),
    )[0]

    assert report.disposition == "reconciled_failed"
    assert report.after_state == QueueTaskState.FAILED
    assert report.blockers == ("evidence_collection_incomplete",)
    assert report.evidence_refs == ()
