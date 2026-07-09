from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from chem_compute_campaign import (
    CampaignModel,
    MissionDraft,
    MissionDraftRequest,
    MissionSeedReceipt,
    MissionSeedRequest,
    TaskGraphModel,
    build_mission_draft,
    build_mission_seed,
)

FIXTURE_PATH = (
    Path(__file__).resolve().parents[3] / "fixtures" / "campaign" / "minimal_mission_seed.json"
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


def test_build_mission_seed_returns_local_receipt_without_forbidden_outputs() -> None:
    payload = _fixture()

    draft = build_mission_draft(MissionDraftRequest(**payload["draft_request"]))
    receipt = build_mission_seed(MissionSeedRequest(**payload["seed_request"]))

    assert isinstance(draft, MissionDraft)
    assert isinstance(receipt, MissionSeedReceipt)
    assert isinstance(receipt.campaign, CampaignModel)
    assert isinstance(receipt.task_graph, TaskGraphModel)
    assert draft.normalized_goal_summary == "Plan a VASP adsorption preview for CO on Cu(111)."
    assert draft.requires_clarification is False
    assert receipt.mission.mission_id == "mission.adsorption.fixture"
    assert receipt.campaign.mission_ref == receipt.mission.mission_id
    assert receipt.task_graph.campaign_ref == receipt.campaign.campaign_id
    assert receipt.task_graph.node_refs == ["task-node.vasp.preview.fixture"]
    assert receipt.qualification_ceiling == "engineering_validation"
    assert receipt.side_effect_level == "P0"

    for model_payload in [
        draft.model_dump(),
        receipt.model_dump(),
        receipt.mission.model_dump(),
        receipt.campaign.model_dump(),
        receipt.task_graph.model_dump(),
    ]:
        assert FORBIDDEN_OUTPUT_FIELDS.isdisjoint(model_payload)


def test_mission_draft_requires_goal_text() -> None:
    payload = _fixture()["draft_request"] | {"user_goal_text": " "}

    with pytest.raises(ValidationError, match="user_goal_text"):
        MissionDraftRequest(**payload)


def test_mission_seed_requires_node_refs() -> None:
    payload = _fixture()["seed_request"] | {"node_refs": []}

    with pytest.raises(ValidationError, match="node_refs"):
        MissionSeedRequest(**payload)
