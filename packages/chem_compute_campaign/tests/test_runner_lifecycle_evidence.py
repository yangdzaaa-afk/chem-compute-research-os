"""Synthetic adapter replies cannot complete a queue with another run's evidence."""

from __future__ import annotations

import pytest
from chem_compute_core.contracts import RunnerFailure, RunnerFailureKind

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryQueueConsumer,
    InMemoryRunnerDispatcher,
    QueueTaskSpec,
    QueueTaskState,
    RunnerQueueState,
    RunnerQueueStatus,
    SqliteQueueConsumer,
)

from .test_ssh_slurm_runner_adapter import RecordingRunner, _adapter, _authorization, _payload


def _active_adapter(tmp_path):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    run_id = adapter.submit_task(
        task_id="task.adapter.001",
        runner_profile_ref="cluster.vasp",
        task_payload=_payload(tmp_path, _authorization()),
        authorization_ref=DomainRef(ref_id="ticket.adapter.001", ref_type="authorization"),
        resource_hints={},
    )
    return runner, adapter, run_id


@pytest.mark.parametrize("operation", ["observe", "cancel"])
@pytest.mark.parametrize("invalid", ["wrong-run", "dict", "none", "state"])
def test_invalid_status_does_not_replace_adapter_last_observation(
    tmp_path, monkeypatch, operation, invalid
):
    runner, adapter, run_id = _active_adapter(tmp_path)
    before = adapter._active_runs[run_id].last_status.model_dump()
    status = RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.CANCELLED)
    raw = {
        "wrong-run": status.model_copy(update={"run_id": "other"}),
        "dict": {**status.model_dump(), "state": "bad-state"},
        "none": None,
        "state": status.model_copy(update={"state": "bad-state"}),
    }[invalid]
    if operation == "observe":
        monkeypatch.setattr(runner, "poll", lambda _req: raw)
    else:
        original = runner.cancel
        monkeypatch.setattr(
            runner, "cancel", lambda req: original(req).model_copy(update={"queue_status": raw})
        )
    with pytest.raises(ValueError):
        (adapter.get_status if operation == "observe" else adapter.cancel)(run_id)
    assert adapter._active_runs[run_id].last_status.model_dump() == before
    assert adapter.get_capabilities().current_load == 1


def test_valid_nested_mapping_in_typed_cancel_response_is_reconstructed(tmp_path, monkeypatch):
    runner, adapter, run_id = _active_adapter(tmp_path)
    original = runner.cancel
    raw_status = RunnerQueueStatus(run_id=run_id, state=RunnerQueueState.CANCELLED).model_dump()
    monkeypatch.setattr(
        runner, "cancel", lambda req: original(req).model_copy(update={"queue_status": raw_status})
    )
    status = adapter.cancel(run_id)
    assert isinstance(status, RunnerQueueStatus)
    assert status.state == RunnerQueueState.CANCELLED
    raw_status["run_id"] = "mutated.afterwards"
    assert adapter._active_runs[run_id].last_status.run_id == run_id


@pytest.mark.parametrize("kind", ["dict", "none", "failure", "status-failure"])
def test_invalid_or_failed_cancellation_envelope_keeps_observation(tmp_path, monkeypatch, kind):
    runner, adapter, run_id = _active_adapter(tmp_path)
    before = adapter._active_runs[run_id].last_status.model_dump()
    original = runner.cancel

    def response(req):
        result = original(req)
        if kind in {"dict", "none"}:
            return result.model_dump() if kind == "dict" else None
        failure = RunnerFailure(
            failure_id="failure.synthetic",
            kind=RunnerFailureKind.CANCELLATION_FAILED,
            message="private cancellation detail",
            retryable=True,
        )
        return (
            result.model_copy(update={"failure": failure})
            if kind == "failure"
            else result.model_copy(
                update={"queue_status": result.queue_status.model_copy(update={"failure": failure})}
            )
        )

    monkeypatch.setattr(runner, "cancel", response)
    with pytest.raises(ValueError) as exc:
        adapter.cancel(run_id)
    assert "private" not in str(exc.value)
    assert adapter._active_runs[run_id].last_status.model_dump() == before


@pytest.mark.parametrize("field", ["request_id", "task_id", "runner_profile_id", "external_id"])
def test_cancellation_envelope_must_match_original_request_and_handle(tmp_path, monkeypatch, field):
    runner, adapter, run_id = _active_adapter(tmp_path)
    before = adapter._active_runs[run_id].last_status.model_dump()
    original = runner.cancel

    def mismatch(req):
        result = original(req)
        return (
            result.model_copy(update={"request_id": "other.request"})
            if field == "request_id"
            else result.model_copy(
                update={"run_handle": result.run_handle.model_copy(update={field: "other"})}
            )
        )

    monkeypatch.setattr(runner, "cancel", mismatch)
    with pytest.raises(ValueError, match="runner_cancel_identity_mismatch"):
        adapter.cancel(run_id)
    assert adapter._active_runs[run_id].last_status.model_dump() == before


def _alter_collection(result, kind):
    if kind == "wrong-request":
        return result.model_copy(update={"request_id": "other.request"})
    if kind == "wrong-run":
        return result.model_copy(
            update={
                "queue_status": result.queue_status.model_copy(update={"run_id": "other.run"}),
                "artifact_bundle": result.artifact_bundle.model_copy(
                    update={
                        "run_id": "other.run",
                        "artifacts": [
                            a.model_copy(update={"producing_run_id": "other.run"})
                            for a in result.artifact_bundle.artifacts
                        ],
                    }
                ),
            }
        )
    if kind == "wrong-producer" or kind == "missing-producer":
        return result.model_copy(
            update={
                "artifact_bundle": result.artifact_bundle.model_copy(
                    update={
                        "artifacts": [
                            a.model_copy(
                                update={
                                    "producing_run_id": "other.run"
                                    if kind == "wrong-producer"
                                    else None
                                }
                            )
                            for a in result.artifact_bundle.artifacts
                        ]
                    }
                )
            }
        )
    if kind == "bundle-mismatch":
        return result.model_copy(
            update={
                "artifact_bundle": result.artifact_bundle.model_copy(update={"run_id": "other.run"})
            }
        )
    if kind in {"dict", "none"}:
        return result.model_dump() if kind == "dict" else None
    if kind == "bad-state":
        return result.model_copy(
            update={"queue_status": result.queue_status.model_copy(update={"state": "bad-state"})}
        )
    if kind == "failed":
        return result.model_copy(
            update={
                "failure": RunnerFailure(
                    failure_id="synthetic.failure",
                    kind=RunnerFailureKind.COLLECTION_FAILED,
                    message="private backend detail",
                    retryable=True,
                )
            }
        )
    if kind == "status-failed":
        failure = RunnerFailure(
            failure_id="synthetic.status.failure",
            kind=RunnerFailureKind.COLLECTION_FAILED,
            message="private status failure detail",
            retryable=True,
        )
        return result.model_copy(
            update={"queue_status": result.queue_status.model_copy(update={"failure": failure})}
        )
    if kind == "empty":
        return result.model_copy(
            update={"artifact_bundle": result.artifact_bundle.model_copy(update={"artifacts": []})}
        )
    if kind == "blank-ref":
        return result.model_copy(
            update={
                "artifact_bundle": result.artifact_bundle.model_copy(
                    update={
                        "artifacts": [
                            a.model_copy(update={"artifact_id": " "})
                            for a in result.artifact_bundle.artifacts
                        ]
                    }
                )
            }
        )
    if kind in RunnerQueueState.__members__:
        return result.model_copy(
            update={
                "queue_status": result.queue_status.model_copy(
                    update={"state": RunnerQueueState[kind]}
                )
            }
        )
    return result


COLLECTION_REJECTIONS = [
    ("wrong-request", "runner_collection_identity_mismatch"),
    ("wrong-run", "runner_collection_identity_mismatch"),
    ("wrong-producer", "runner_collection_identity_mismatch"),
    ("missing-producer", "runner_collection_identity_mismatch"),
    ("bundle-mismatch", "runner_collection_invalid"),
    ("dict", "runner_collection_invalid"),
    ("none", "runner_collection_invalid"),
    ("bad-state", "runner_collection_invalid"),
    ("failed", "runner_collection_failed"),
    ("status-failed", "runner_collection_failed"),
    ("empty", "runner_collection_empty"),
    ("blank-ref", "runner_collection_invalid"),
    *[
        (s.name, "runner_collection_not_completed")
        for s in RunnerQueueState
        if s != RunnerQueueState.COMPLETED
    ],
]


@pytest.mark.parametrize("kind,blocker", COLLECTION_REJECTIONS)
def test_collection_response_must_bind_successful_current_run(tmp_path, monkeypatch, kind, blocker):
    runner, adapter, run_id = _active_adapter(tmp_path)
    runner.poll_states = [RunnerQueueState.COMPLETED]
    original = runner.collect_artifacts
    monkeypatch.setattr(
        runner, "collect_artifacts", lambda req: _alter_collection(original(req), kind)
    )
    with pytest.raises(ValueError, match=blocker) as exc:
        adapter.collect_artifacts(run_id)
    assert "private" not in str(exc.value)


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
@pytest.mark.parametrize("kind,blocker", COLLECTION_REJECTIONS)
def test_bad_collection_cannot_complete_queue_and_valid_reply_can_resume(
    tmp_path, monkeypatch, storage, kind, blocker
):
    runner = RecordingRunner()
    adapter = _adapter(runner)
    runner.poll_states = [RunnerQueueState.COMPLETED] * 8
    dispatcher = InMemoryRunnerDispatcher()
    dispatcher.register_runner("vasp", adapter)
    database = tmp_path / "queue.sqlite3"
    queue = (
        InMemoryQueueConsumer()
        if storage == "memory"
        else SqliteQueueConsumer(database_path=database)
    )
    payload = _payload(tmp_path, _authorization())
    payload["input_bundle"] = payload["input_bundle"].model_copy(update={"task_id": "campaign.A"})
    payload = {
        k: v.model_dump(mode="json") if hasattr(v, "model_dump") else v for k, v in payload.items()
    }
    nodes = []
    for name in ["A", "B"]:
        nodes.append(
            CampaignDagNodeSpec(
                node_id=name,
                engine_family="vasp",
                owner_package="chem_compute_vasp",
                node_type="compute_task",
                task_ref_id=f"task.{name}",
                task_ref_type="synthetic",
                depends_on=() if name == "A" else ("A",),
                evidence_output_refs=("artifact.remote.real.outcar",),
            )
        )
        queue.enqueue_task(
            QueueTaskSpec(
                task_id=f"campaign.{name}",
                campaign_id="campaign",
                graph_id="graph",
                node_id=name,
                engine_family="vasp",
                runner_profile_ref="cluster.vasp",
                task_payload=payload,
                authorization_ref=DomainRef(ref_id="ticket.adapter.001", ref_type="authorization"),
                decision_package_ref=DomainRef(
                    ref_id="request.synthetic", ref_type="operation_request"
                ),
                depends_on_task_ids=() if name == "A" else ("campaign.A",),
            )
        )
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    orchestrator.dispatch_ready_tasks(campaign_id="campaign")
    if storage == "sqlite":
        queue = SqliteQueueConsumer(database_path=database)
        orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    original = runner.collect_artifacts
    monkeypatch.setattr(
        runner, "collect_artifacts", lambda req: _alter_collection(original(req), kind)
    )
    before = queue.get_task("campaign.A").model_dump()
    context = {"campaign_id": "campaign", "graph_id": "graph", "nodes": tuple(nodes)}
    (report,) = orchestrator.reconcile_active_tasks(**context)
    assert report.blockers == (blocker,)
    assert queue.get_task("campaign.A").model_dump() == before
    assert queue.get_task("campaign.B").state == QueueTaskState.PENDING
    monkeypatch.setattr(runner, "collect_artifacts", original)
    (report,) = orchestrator.reconcile_active_tasks(**context)
    assert report.disposition == "reconciled_completed"
    assert queue.get_task("campaign.A").state == QueueTaskState.COMPLETED
    assert queue.get_task("campaign.B").state == QueueTaskState.READY
    assert len(runner.submit_requests) == 1
