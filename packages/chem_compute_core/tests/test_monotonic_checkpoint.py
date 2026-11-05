from __future__ import annotations

import pytest
from pydantic import ValidationError

from chem_compute_core import (
    MonotonicCheckpointAppendRequest,
    MonotonicCheckpointRecord,
)


def test_monotonic_checkpoint_record_hash_binds_both_sequences() -> None:
    record = MonotonicCheckpointRecord.issue(
        authority_id="vasp.runtime-profile-catalog.v1",
        sequence=4,
        previous_record_sha256="a" * 64,
        partition_key="project-1",
        partition_sequence=2,
        partition_record_sha256="c" * 64,
        previous_partition_record_sha256="b" * 64,
    )

    checked = MonotonicCheckpointRecord.model_validate_json(record.model_dump_json())

    assert checked == record
    with pytest.raises(ValidationError, match="record hash mismatch"):
        MonotonicCheckpointRecord.model_validate(
            record.model_copy(update={"partition_sequence": 3}).model_dump()
        )


@pytest.mark.parametrize(
    "values",
    [
        {"expected_sequence": 0, "expected_record_sha256": "a" * 64},
        {"expected_partition_sequence": 0, "expected_partition_record_sha256": "b" * 64},
    ],
)
def test_monotonic_checkpoint_request_rejects_inconsistent_empty_heads(values) -> None:
    payload = {
        "authority_id": "vasp.runtime-profile-catalog.v1",
        "expected_sequence": 0,
        "expected_record_sha256": None,
        "partition_key": "project-1",
        "expected_partition_sequence": 0,
        "expected_partition_record_sha256": None,
        "next_partition_record_sha256": "c" * 64,
        **values,
    }
    with pytest.raises(ValidationError, match="expected"):
        MonotonicCheckpointAppendRequest(**payload)
