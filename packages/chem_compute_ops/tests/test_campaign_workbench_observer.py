"""Fail-closed validation for campaign queue workbench observations."""

from __future__ import annotations

import pytest

from chem_compute_ops import build_campaign_workbench_observer


def test_observer_rejects_unknown_state(tmp_path) -> None:
    observer = build_campaign_workbench_observer(tmp_path)
    with pytest.raises(ValueError, match="queue_observation_state_invalid"):
        observer(
            {
                "schema_version": "chem_compute.campaign_queue_observation.v1",
                "campaign_id": "campaign",
                "graph_id": "graph",
                "tasks": [{"task_id": "campaign.A", "state": "mystery"}],
            }
        )


def test_observer_rejects_missing_identity_and_does_not_write(tmp_path) -> None:
    observer = build_campaign_workbench_observer(tmp_path)
    with pytest.raises(ValueError, match="queue_observation_identity_invalid"):
        observer(
            {
                "schema_version": "chem_compute.campaign_queue_observation.v1",
                "campaign_id": "campaign",
                "graph_id": "",
                "tasks": [],
            }
        )
    assert not (tmp_path / ".chem-compute").exists()


def test_observer_rejects_secret_like_and_path_refs(tmp_path) -> None:
    observer = build_campaign_workbench_observer(tmp_path)
    with pytest.raises(ValueError, match="queue_observation_reference_invalid"):
        observer(
            {
                "schema_version": "chem_compute.campaign_queue_observation.v1",
                "campaign_id": "campaign",
                "graph_id": "graph",
                "tasks": [
                    {
                        "task_id": "campaign.A",
                        "node_id": "A",
                        "campaign_id": "campaign",
                        "graph_id": "graph",
                        "engine_family": "vasp",
                        "state": "completed",
                        "produced_evidence_refs": ["/tmp/secret.txt"],
                    }
                ],
            }
        )
