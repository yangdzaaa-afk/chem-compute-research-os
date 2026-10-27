"""Queue observation snapshots for the local workbench bridge."""

from __future__ import annotations

from pathlib import Path

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import DomainRef, InMemoryQueueConsumer, InMemoryRunnerDispatcher


def _node(node_id: str = "A") -> CampaignDagNodeSpec:
    return CampaignDagNodeSpec(
        node_id=node_id,
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="compute_task",
        task_ref_id=f"task.{node_id}",
        task_ref_type="local_test_task",
    )


def test_submit_emits_versioned_pending_snapshot() -> None:
    observations: list[dict] = []
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=InMemoryQueueConsumer(),
        runner_dispatcher=InMemoryRunnerDispatcher(),
        observation_sink=observations.append,
    )

    orchestrator.submit_campaign(
        campaign_id="campaign",
        graph_id="graph",
        nodes=(_node(),),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision"),
    )

    assert observations[-1]["schema_version"] == "chem_compute.campaign_queue_observation.v1"
    assert observations[-1]["campaign_id"] == "campaign"
    assert observations[-1]["tasks"][0]["state"] == "ready"
    assert observations[-1]["tasks"][0]["qualification_ceiling"] == "engineering_validation"


def test_observation_sink_failure_does_not_change_queue_state() -> None:
    def fail(_: object) -> None:
        raise OSError("sink unavailable")

    queue = InMemoryQueueConsumer()
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=queue,
        runner_dispatcher=InMemoryRunnerDispatcher(),
        observation_sink=fail,
    )

    orchestrator.submit_campaign(
        campaign_id="campaign",
        graph_id="graph",
        nodes=(_node(),),
        authorization_ref=DomainRef(ref_type="authorization", ref_id="auth"),
        decision_package_ref=DomainRef(ref_type="research_decision", ref_id="decision"),
    )

    assert queue.get_task("campaign.A").state.value == "ready"
    assert orchestrator.last_observation_error == "sink unavailable"


def test_observer_rebuilds_all_tasks_and_keeps_evidence(tmp_path: Path) -> None:
    from chem_compute_ops import build_campaign_workbench_observer

    observer = build_campaign_workbench_observer(tmp_path)
    payload = {
        "schema_version": "chem_compute.campaign_queue_observation.v1",
        "campaign_id": "campaign",
        "graph_id": "graph",
        "observed_at": "2026-10-27T00:00:00Z",
        "tasks": [
            {
                "task_id": "campaign.A",
                "node_id": "A",
                "campaign_id": "campaign",
                "graph_id": "graph",
                "engine_family": "vasp",
                "state": "completed",
                "runner_state": "completed",
                "run_id": "run.A",
                "produced_evidence_refs": ["evidence.A"],
                "failure_message": None,
                "state_updated_at": "2026-10-27T00:00:00Z",
                "blockers": [],
                "next_actions": ["核对 evidence refs"],
                "qualification_ceiling": "engineering_validation",
            },
            {
                "task_id": "campaign.B",
                "node_id": "B",
                "campaign_id": "campaign",
                "graph_id": "graph",
                "engine_family": "gaussian",
                "state": "failed",
                "runner_state": "failed",
                "run_id": "run.B",
                "produced_evidence_refs": [],
                "failure_message": None,
                "state_updated_at": "2026-10-27T00:00:00Z",
                "blockers": ["runner_failed"],
                "next_actions": ["检查固定失败原因"],
                "qualification_ceiling": "engineering_validation",
            },
        ],
    }
    result = observer(payload)

    assert result["status"] == "written"
    projection = (tmp_path / ".chem-compute" / "workbench" / "projection.json").read_text()
    assert "evidence.A" in projection
    assert "vasp:campaign.A" in projection
    assert "gaussian:campaign.B" in projection
    assert "engineering_validation" in projection
