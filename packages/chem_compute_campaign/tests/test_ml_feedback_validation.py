"""Campaign delegates dataset semantics and refuses absent or rewriting validation."""

from __future__ import annotations

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256

from chem_compute_campaign import plan_ml_campaign_next_round


class NoQueueRead:
    def get_task(self, _task_id):
        pytest.fail("queue must not be read before dataset validation")


def _receipt():
    payload = {
        "contract_version": "chem_compute_ml.dataset_update.v1",
        "base_snapshot": {},
        "updated_snapshot": {},
        "added_label_input_sha256": [],
    }
    return {**payload, "update_sha256": durable_state_payload_sha256(payload)}


def _plan(receipt, **kwargs):
    return plan_ml_campaign_next_round(
        round_id="round.fixture",
        campaign_id="campaign.fixture",
        graph_id="graph.fixture",
        queue_consumer=NoQueueRead(),
        dataset_update=receipt,
        label_task_bindings={},
        **kwargs,
    )


def test_feedback_requires_explicit_domain_validator_before_queue_or_source_read():
    with pytest.raises(ValueError, match="explicit dataset_update_validator"):
        _plan(_receipt())


@pytest.mark.parametrize("outcome", ["rewrite", "none", "reject"])
def test_feedback_requires_exact_validated_content_and_preserves_original(outcome):
    receipt = _receipt()
    original_hash = durable_state_payload_sha256(receipt)
    calls = []

    def validate(payload):
        calls.append(True)
        assert payload is not receipt
        assert payload["base_snapshot"] is not receipt["base_snapshot"]
        if outcome == "reject":
            raise ValueError("dataset provenance drift")
        if outcome == "none":
            return None
        payload["base_snapshot"]["dataset_id"] = "silently.repaired"
        return payload

    with pytest.raises(ValueError, match="drift"):
        _plan(receipt, dataset_update_validator=validate)
    assert calls == [True]
    assert durable_state_payload_sha256(receipt) == original_hash
