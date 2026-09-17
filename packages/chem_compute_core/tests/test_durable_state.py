from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

import chem_compute_core as core

NOW = datetime(2026, 7, 27, 12, 0, tzinfo=UTC)


def test_durable_state_record_exact_binds_canonical_payload() -> None:
    record_type = getattr(core, "DurableStateRecord", None)
    key_type = getattr(core, "DurableStateKey", None)
    assert record_type is not None
    assert key_type is not None
    key = key_type(scope="vasp_submission", entity_id="a" * 64)
    record = record_type.issue(
        key=key,
        schema_ref="chem_compute_vasp.submission_checkpoint.v1",
        revision=1,
        payload={"state": "submitting", "task_key": "task.vasp.fixture"},
        recorded_at=NOW,
    )

    assert record.payload_sha256 == core.durable_state_payload_sha256(record.payload)
    assert record.revision == 1

    with pytest.raises(ValidationError, match="payload hash"):
        record_type.model_validate(
            record.model_dump(mode="python")
            | {"payload": {"state": "submitted", "task_key": "task.vasp.fixture"}}
        )


def test_durable_state_write_receipt_rejects_success_without_record() -> None:
    status_type = getattr(core, "DurableStateWriteStatus", None)
    receipt_type = getattr(core, "DurableStateWriteReceipt", None)
    assert status_type is not None
    assert receipt_type is not None

    with pytest.raises(ValidationError, match="record"):
        receipt_type(
            status=status_type.CREATED,
            current_revision=1,
        )
