"""Prepare/replay a label update and publish only a fully rederived dataset."""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
import textwrap
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256

from chem_compute_ml import (
    MlDatasetUpdatePlan,
    MlDatasetUpdateRequest,
    freeze_dataset_snapshot,
    materialize_ml_dataset_update,
    prepare_ml_dataset_update,
    validate_ml_dataset_update_receipt,
)

_helpers = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_dataset.py")))
_request, _row = _helpers["_request"], _helpers["_row"]


@pytest.fixture
def update_request(tmp_path):
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    return MlDatasetUpdateRequest(
        base_snapshot=base,
        new_rows=(_row("edge.2"),),
        dataset_id="dataset.next.fixture",
        destination=str(tmp_path / "new" / "labels.csv"),
        source_refs=("artifact.edge.2.reactant", "artifact.edge.2.product"),
    )


def _apply(plan):
    return materialize_ml_dataset_update(plan, expected_plan_sha256=plan.plan_sha256)


def test_prepare_does_not_create_destination_or_directories_and_json_replay_is_exact(
    update_request,
):
    destination = Path(update_request.destination)
    before = Path(update_request.base_snapshot.source_hashes[0].source_path).read_bytes()
    plan = prepare_ml_dataset_update(update_request)
    assert not destination.parent.exists()
    assert plan.request == update_request
    assert plan.receipt.updated_snapshot.row_count == 2
    assert plan.plan_sha256 == durable_state_payload_sha256(
        plan.model_dump(mode="json", exclude={"plan_sha256"})
    )
    restored = MlDatasetUpdatePlan.model_validate_json(plan.model_dump_json())
    assert prepare_ml_dataset_update(restored.request) == plan
    receipt = _apply(restored)
    assert receipt == plan.receipt
    assert validate_ml_dataset_update_receipt(receipt) == receipt
    content, mtime = destination.read_bytes(), destination.stat().st_mtime_ns
    assert _apply(restored) == receipt
    assert destination.read_bytes() == content
    assert destination.stat().st_mtime_ns == mtime
    assert list(destination.parent.iterdir()) == [destination]
    assert Path(update_request.base_snapshot.source_hashes[0].source_path).read_bytes() == before


def test_expected_plan_hash_required_before_reading_parent(update_request, monkeypatch):
    import chem_compute_ml.dataset_update as module

    plan = prepare_ml_dataset_update(update_request)
    monkeypatch.setattr(
        module,
        "validate_frozen_dataset_snapshot",
        lambda *a: pytest.fail("parent read before hash check"),
    )
    with pytest.raises(ValueError, match="hash"):
        materialize_ml_dataset_update(plan, expected_plan_sha256="0" * 64)
    assert not Path(update_request.destination).exists()


@pytest.mark.parametrize("drift", ["plan_hash", "request", "receipt", "row", "parent"])
def test_recomputed_or_copied_plan_drift_cannot_publish(update_request, drift):
    plan = prepare_ml_dataset_update(update_request)
    payload = plan.model_dump(mode="json")
    if drift == "plan_hash":
        payload["plan_sha256"] = "0" * 64
    elif drift == "request":
        payload["request"]["dataset_id"] = "forged.dataset"
    elif drift == "row":
        payload["request"]["new_rows"][0]["evidence_refs"] = []
    elif drift == "receipt":
        receipt = payload["receipt"]
        receipt["updated_snapshot"]["split_refs"][0]["row_count"] = 99
        receipt["update_sha256"] = durable_state_payload_sha256(
            {k: v for k, v in receipt.items() if k != "update_sha256"}
        )
    else:
        source = Path(update_request.base_snapshot.source_hashes[0].source_path)
        source.write_bytes(source.read_bytes() + b"\n")
    if drift != "plan_hash":
        payload["plan_sha256"] = durable_state_payload_sha256(
            {k: v for k, v in payload.items() if k != "plan_sha256"}
        )
    # model_copy is intentionally unvalidated; the apply boundary must rebuild.
    copied = plan.model_copy(update=payload)
    with (
        pytest.warns(UserWarning, match="Pydantic serializer warnings"),
        pytest.raises(ValueError),
    ):
        materialize_ml_dataset_update(copied, expected_plan_sha256=payload["plan_sha256"])
    assert not Path(update_request.destination).exists()


@pytest.mark.parametrize(
    "kind", ["partial", "other_content", "symlink", "broken_symlink", "directory"]
)
def test_existing_destination_must_be_same_complete_regular_file(update_request, kind, tmp_path):
    plan = prepare_ml_dataset_update(update_request)
    destination = Path(update_request.destination)
    destination.parent.mkdir()
    if kind == "directory":
        destination.mkdir()
    elif kind in {"symlink", "broken_symlink"}:
        target = tmp_path / "other.csv"
        if kind == "symlink":
            other = update_request.model_copy(update={"destination": str(target)})
            _apply(prepare_ml_dataset_update(other))
        destination.symlink_to(target)
    else:
        destination.write_bytes(b"partial" if kind == "partial" else b"other complete content")
    names = sorted(p.name for p in destination.parent.iterdir())
    with pytest.raises((FileExistsError, ValueError)):
        _apply(plan)
    assert sorted(p.name for p in destination.parent.iterdir()) == names
    if kind in {"partial", "other_content"}:
        assert destination.read_bytes() == (
            b"partial" if kind == "partial" else b"other complete content"
        )
    elif kind in {"symlink", "broken_symlink"}:
        assert destination.is_symlink()


def test_failure_before_publication_can_retry_without_partial_target(update_request, monkeypatch):
    from chem_compute_core import file_output

    plan = prepare_ml_dataset_update(update_request)
    destination = Path(update_request.destination)
    with monkeypatch.context() as patch:

        def fail(fd):
            raise OSError("sync failed")

        patch.setattr(file_output.os, "fsync", fail)
        with pytest.raises(OSError, match="sync failed"):
            _apply(plan)
    assert not destination.exists()
    assert list(destination.parent.iterdir()) == []
    assert _apply(plan) == plan.receipt


def test_failure_after_publication_resumes_by_content_without_overwrite(
    update_request, monkeypatch
):
    plan = prepare_ml_dataset_update(update_request)
    destination = Path(update_request.destination)
    with monkeypatch.context() as patch:

        def fail(path, **kwargs):
            raise OSError("cleanup failed")

        patch.setattr(Path, "unlink", fail)
        with pytest.raises(OSError, match="cleanup failed"):
            _apply(plan)
    content, mtime = destination.read_bytes(), destination.stat().st_mtime_ns
    staging = list(destination.parent.glob(".chem-publish-*.tmp"))
    assert len(staging) == 1
    assert _apply(MlDatasetUpdatePlan.model_validate_json(plan.model_dump_json())) == plan.receipt
    assert destination.read_bytes() == content
    assert destination.stat().st_mtime_ns == mtime
    assert staging[0].exists()  # no cleanup scan of unknown/orphan staging


def test_concurrent_same_plan_is_idempotent(update_request):
    plan = prepare_ml_dataset_update(update_request)
    with ThreadPoolExecutor(max_workers=4) as pool:
        receipts = list(pool.map(lambda _: _apply(plan), range(4)))
    assert all(receipt == plan.receipt for receipt in receipts)
    assert list(Path(update_request.destination).parent.iterdir()) == [
        Path(update_request.destination)
    ]


def test_concurrent_different_plans_never_overwrite(update_request):
    first = prepare_ml_dataset_update(update_request)
    second = prepare_ml_dataset_update(
        update_request.model_copy(
            update={
                "dataset_id": "dataset.other",
                "new_rows": (_row("edge.3"),),
                "source_refs": ("artifact.edge.3.reactant", "artifact.edge.3.product"),
            }
        )
    )

    def apply(plan):
        try:
            return _apply(plan)
        except FileExistsError:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(apply, [first, second]))
    winners = [receipt for receipt in results if receipt is not None]
    assert len(winners) == 1
    assert validate_ml_dataset_update_receipt(winners[0]) == winners[0]
    assert list(Path(update_request.destination).parent.iterdir()) == [
        Path(update_request.destination)
    ]


def test_parent_second_read_drift_is_detected_before_writing(update_request, monkeypatch):
    import chem_compute_ml.dataset_update as module

    original = module.validate_frozen_dataset_snapshot

    def mutate_after_validation(snapshot):
        checked = original(snapshot)
        source = Path(snapshot.source_hashes[0].source_path)
        source.write_bytes(source.read_bytes() + b"\n")
        return checked

    monkeypatch.setattr(module, "validate_frozen_dataset_snapshot", mutate_after_validation)
    with pytest.raises(ValueError, match="drift"):
        prepare_ml_dataset_update(update_request)
    assert not Path(update_request.destination).exists()


def test_fresh_source_process_applies_saved_json_and_repeats_without_rewriting(
    update_request, tmp_path
):
    plan = prepare_ml_dataset_update(update_request)
    plan_path = tmp_path / "plan.json"
    plan_path.write_text(plan.model_dump_json())
    script = tmp_path / "resume.py"
    source = textwrap.dedent("""
        import json
        import sys
        from pathlib import Path
        from chem_compute_ml import materialize_ml_dataset_update
        payload = json.loads(Path(sys.argv[1]).read_text())
        result = materialize_ml_dataset_update(payload, expected_plan_sha256=sys.argv[2])
        print(result.model_dump_json())
    """)
    compile(source, str(script), "exec")
    script.write_text(source)
    command = [sys.executable, str(script), str(plan_path), plan.plan_sha256]
    first = subprocess.run(
        command, cwd=tmp_path, capture_output=True, text=True, check=True, timeout=15
    )
    destination = Path(update_request.destination)
    mtime, content = destination.stat().st_mtime_ns, destination.read_bytes()
    repeated = subprocess.run(
        command, cwd=tmp_path, capture_output=True, text=True, check=True, timeout=15
    )
    assert json.loads(first.stdout) == plan.receipt.model_dump(mode="json")
    assert repeated.stdout == first.stdout
    assert destination.stat().st_mtime_ns == mtime
    assert destination.read_bytes() == content


@pytest.mark.parametrize("destination", ["relative.csv", "parent", "same_parent"])
def test_destination_scope_shape_rejected_during_preparation(update_request, destination):
    base_path = Path(update_request.base_snapshot.source_hashes[0].source_path)
    value = {
        "relative.csv": "relative.csv",
        "parent": str(base_path.parent / ".." / base_path.parent.name / "next.csv"),
        "same_parent": str(base_path),
    }[destination]
    with pytest.raises(ValueError):
        prepare_ml_dataset_update(update_request.model_copy(update={"destination": value}))
    assert not Path(update_request.destination).parent.exists()
