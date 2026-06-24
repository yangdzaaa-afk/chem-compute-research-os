from __future__ import annotations

import json
from pathlib import Path

import pytest
from chem_compute_core.models_state import (
    CampaignSeedRequest,
    MissionCreateRequest,
    MissionState,
    NodeExecutionState,
    TaskGraphSeedRequest,
    TaskGraphState,
    TaskNodeCreateRequest,
    build_campaign_seed,
    build_mission_model_from_request,
    build_task_graph_seed,
    build_task_node,
)
from pydantic import ValidationError

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "core"
    / "mission_campaign_taskgraph_minimal.json"
)

FORBIDDEN_OUTPUT_FIELDS = {
    "run_handle",
    "remote_submit_receipt",
    "accepted_claim",
    "scientific_conclusion",
    "capability_promoted",
    "final_success",
}


def _fixture() -> dict:
    return json.loads(FIXTURE_PATH.read_text(encoding="utf-8"))


def test_fixture_constructs_authoritative_state_models_without_forbidden_outputs() -> None:
    payload = _fixture()

    mission = build_mission_model_from_request(MissionCreateRequest(**payload["mission"]))
    campaign = build_campaign_seed(CampaignSeedRequest(**payload["campaign"]))
    task_graph = build_task_graph_seed(TaskGraphSeedRequest(**payload["task_graph"]))
    nodes = [
        build_task_node(TaskNodeCreateRequest(**node_payload))
        for node_payload in payload["nodes"]
    ]

    campaign_with_graph = campaign.model_copy(
        update={"task_graph_ref": task_graph.task_graph_id}
    )

    assert mission.mission_id == payload["mission"]["mission_id"]
    assert mission.mission_state == MissionState.DRAFTED
    assert mission.qualification_ceiling == "engineering_validation"
    assert campaign_with_graph.mission_ref == mission.mission_id
    assert campaign_with_graph.campaign_state == MissionState.PLANNED
    assert campaign_with_graph.task_graph_ref == task_graph.task_graph_id
    assert task_graph.graph_state == TaskGraphState.DRAFTED
    assert task_graph.node_refs == [node.node_id for node in nodes]
    assert task_graph.replan_count == 0
    assert all(node.node_state == NodeExecutionState.PREPARED for node in nodes)
    assert nodes[0].capability_ref == "capability.vasp.input_preview_compile"
    assert nodes[0].qualification_ceiling == "dry_run"

    model_payloads = [
        mission.model_dump(),
        campaign_with_graph.model_dump(),
        task_graph.model_dump(),
        *(node.model_dump() for node in nodes),
    ]
    for model_payload in model_payloads:
        assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(model_payload)


def test_state_models_reject_unknown_state_values() -> None:
    payload = _fixture()

    mission_payload = payload["mission"] | {"mission_state": "finished"}
    graph_payload = payload["task_graph"] | {"graph_state": "executable"}
    node_payload = payload["nodes"][0] | {"node_state": "running"}

    with pytest.raises(ValidationError):
        MissionCreateRequest(**mission_payload)
    with pytest.raises(ValidationError):
        TaskGraphSeedRequest(**graph_payload)
    with pytest.raises(ValidationError):
        TaskNodeCreateRequest(**node_payload)


def test_task_graph_rejects_negative_replan_count() -> None:
    payload = _fixture()

    with pytest.raises(ValidationError, match="replan_count"):
        TaskGraphSeedRequest(**(payload["task_graph"] | {"replan_count": -1}))


def test_task_graph_edges_must_reference_declared_nodes() -> None:
    payload = _fixture()
    graph_payload = payload["task_graph"] | {
        "edge_refs": [
            {
                "source_node_id": "node.vasp.relax.adsorbate",
                "target_node_id": "node.missing",
                "relation": "depends_on",
            }
        ]
    }

    with pytest.raises(ValidationError, match="edge_refs"):
        build_task_graph_seed(TaskGraphSeedRequest(**graph_payload))
