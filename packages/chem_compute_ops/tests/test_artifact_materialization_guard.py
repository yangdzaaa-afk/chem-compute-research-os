"""Current application guards bracket the original exclusive publication."""

from pathlib import Path

import pytest
from chem_compute_ops.artifact_local_materialization import (
    ArtifactMaterializationError,
    materialize_archived_artifact,
)

from .test_artifact_local_materialization import _case, _read


def test_current_guard_brackets_publish_and_is_not_used_by_historical_read(tmp_path):
    case = _case(tmp_path)
    request, executor, runner, store = case
    path = Path(request.destination_directory) / request.checkpoint.request.filename
    observed = []

    def revalidate():
        observed.append(path.exists())

    before = len(executor.calls)
    receipt = materialize_archived_artifact(
        request, runner=runner, artifact_store=store, revalidate=revalidate
    )
    assert observed == [False, True]
    assert _read(receipt, case) == receipt
    assert observed == [False, True]
    assert len(executor.calls) == before


@pytest.mark.parametrize("phase", ["before", "after"])
def test_failed_current_guard_retains_truthful_publication_progress(tmp_path, phase):
    request, executor, runner, store = _case(tmp_path)
    path = Path(request.destination_directory) / request.checkpoint.request.filename

    def revalidate():
        if path.exists() == (phase == "after"):
            raise ValueError("synthetic current source or authority changed")

    before = len(executor.calls)
    with pytest.raises(ArtifactMaterializationError) as stopped:
        materialize_archived_artifact(
            request, runner=runner, artifact_store=store, revalidate=revalidate
        )
    assert stopped.value.publication_may_have_occurred == (phase == "after")
    assert stopped.value.authorization_receipt.gate_status == "pass"
    assert path.exists() == (phase == "after")
    if path.exists():
        assert path.read_bytes() == b"original"
    assert len(executor.calls) == before


@pytest.mark.parametrize("reply", [False, True, {}])
def test_guard_requires_explicit_none_success_instead_of_ignoring_a_returned_decision(
    tmp_path, reply
):
    request, _, runner, store = _case(tmp_path)
    with pytest.raises(ArtifactMaterializationError) as stopped:
        materialize_archived_artifact(
            request, runner=runner, artifact_store=store, revalidate=lambda: reply
        )
    assert not stopped.value.publication_may_have_occurred
    assert list(Path(request.destination_directory).iterdir()) == []
