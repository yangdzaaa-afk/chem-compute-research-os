"""Archive publication uses synthetic bytes and original temporary local storage."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest

import chem_compute_ml as ml
from chem_compute_core import ArtifactStoreIntegrityError
from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_validation.py")))


@pytest.fixture
def publication_case(tmp_path, monkeypatch, request):
    archive, _, template, old_store, calls, spec = HELPERS["validation_case"].__wrapped__(
        tmp_path, monkeypatch, request
    )
    return _publication_case(archive, template, old_store, calls, spec, tmp_path)


def _publication_case(archive, template, old_store, calls, spec, tmp_path):
    content = old_store.read(archive).content
    write = template.model_copy(
        update={
            "profile": template.profile.model_copy(
                update={"base_uri": f"file://{tmp_path / 'publication-store'}"}
            ),
            "object_key": f"ml/training-archives/{sha256(content).hexdigest()}.json",
            "content": content,
            "media_type": "application/vnd.chem-compute.ml-training-archive+json",
            "role": "ml_training_archive",
            "idempotency_key": "fixture.publication.1",
        }
    )
    request = ml.MlRandomForestPublicationRequest(
        contract_version="chem_compute_ml.random_forest_publication.v1",
        request_id="publication.synthetic",
        archive_write_request=write,
        max_archive_bytes=1_000_000,
        max_model_bytes=100_000,
        max_prediction_bytes=100_000,
        max_dataset_bytes=1_000_000,
        max_rows=4,
        max_total_payload_bytes=2_000_000,
    )
    return request, LocalArtifactStoreAdapter(write.profile), calls, spec


class ObservedStore:
    def __init__(self, store, *, fail_at=None, after_write=False, read_only=False):
        self.store = store
        self.profile_id = store.profile_id
        self.writes = []
        self.fail_at = fail_at
        self.after_write = after_write
        self.read_only = read_only

    def read(self, request):
        return self.store.read(request)

    def write(self, request):
        assert not self.read_only, "replay must never write"
        self.writes.append(request)
        if len(self.writes) == self.fail_at and not self.after_write:
            raise OSError("synthetic before-write failure")
        receipt = self.store.write(request)
        if len(self.writes) == self.fail_at:
            raise OSError("synthetic lost write response")
        return receipt


def test_archive_publication_entrypoint_exists():
    assert callable(getattr(ml, "publish_ml_random_forest_validation", None)), (
        "archive to validation and model handoff still requires manual store writes"
    )


def test_checkpoint_callback_observes_verified_prefixes_and_replayed_reads(publication_case):
    request, store, _, _ = publication_case
    observed = ObservedStore(store)
    checkpoints = []

    def save(receipts):
        assert len(receipts) == len(observed.writes)
        assert receipts[-1].artifact_receipt.uri
        checkpoints.append(receipts)

    receipt = ml.publish_ml_random_forest_validation(
        request, artifact_store=observed, on_checkpoint=save
    )
    assert checkpoints == [receipt.write_receipts[:i] for i in range(1, 4)]
    replayed = []
    assert (
        ml.publish_ml_random_forest_validation(
            request,
            artifact_store=ObservedStore(store, read_only=True),
            completed_writes=receipt.write_receipts,
            on_checkpoint=replayed.append,
        )
        == receipt
    )
    assert replayed == checkpoints


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_checkpoint_callback_failure_preserves_confirmed_progress(publication_case, fail_at):
    request, store, _, _ = publication_case
    observed = ObservedStore(store)

    def fail(receipts):
        if len(receipts) == fail_at:
            raise OSError("synthetic checkpoint persistence failure")

    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=observed, on_checkpoint=fail)
    assert len(info.value.completed_writes) == len(observed.writes) == fail_at
    assert info.value.last_write_receipt == info.value.completed_writes[-1]
    assert isinstance(info.value.__cause__, OSError)
    receipt = ml.publish_ml_random_forest_validation(
        request,
        artifact_store=store,
        completed_writes=info.value.completed_writes,
    )
    assert len(receipt.write_receipts) == 3


@pytest.mark.parametrize("flavor", ["plain", "electrochemical"])
def test_publication_handoff_feeds_original_fake_candidate_inference_and_ranking(
    tmp_path, monkeypatch, flavor
):
    from types import SimpleNamespace

    helpers = runpy.run_path(
        str(Path(__file__).with_name("test_random_forest_candidate_inference.py"))
    )
    restored = helpers["restoration_case"].__wrapped__(
        tmp_path, monkeypatch, SimpleNamespace(param=flavor)
    )
    inference, original, fake = helpers["inference_case"].__wrapped__(
        restored, tmp_path, monkeypatch
    )
    archive, _, template, old_store, calls, spec = original
    request, store, _, _ = _publication_case(archive, template, old_store, calls, spec, tmp_path)
    before = list(calls)
    published = ml.publish_ml_random_forest_validation(request, artifact_store=store)
    assert fake.calls == [] and fake.predict_calls == []
    inference = inference.model_copy(
        update={
            "restoration_request": inference.restoration_request.model_copy(
                update={"handoff_receipt": published.handoff}
            )
        }
    )
    output = ml.infer_ml_random_forest_candidates(inference, artifact_store=store)
    write = request.archive_write_request.model_copy(
        update={
            "object_key": f"ml/candidates/{sha256(output.prediction_bytes).hexdigest()}.json",
            "content": output.prediction_bytes,
            "media_type": "application/json",
            "role": "raw_output",
            "producing_run_id": inference.inference_run_id,
            "idempotency_key": "fixture.candidate.publication.1",
        }
    )
    artifact = store.write(write).artifact_receipt
    imported = ml.import_ml_random_forest_candidate_inference(
        output, artifact, artifact_store=store
    )
    ranked = ml.build_ml_active_learning_bridge(
        helpers["HANDOFF"]["_ranking"](published.handoff, imported)
    )
    assert ranked.campaign_task_proposals[0].candidate_ref == output.predictions[1].candidate_ref
    assert calls == before  # no fit/validation predict/serialization after fixture setup
    assert len(fake.predict_calls) == output.restoration_receipt.tree_count
    assert output.uncertainty_calibrated is False


@pytest.mark.parametrize("publication_case", ["plain", "electrochemical"], indirect=True)
def test_published_archive_flows_through_original_evaluator_and_handoff(publication_case):
    request, store, calls, spec = publication_case
    before = list(calls)
    observed = ObservedStore(store)
    receipt = ml.publish_ml_random_forest_validation(request, artifact_store=observed)
    assert [item.role for item in observed.writes] == ["ml_training_archive", "model", "raw_output"]
    for item in observed.writes:
        original = request.archive_write_request
        for field in (
            "profile",
            "namespace_policy",
            "authorization_ticket",
            "operator",
            "purpose",
            "authorization_command",
            "retain_until",
            "producer_ref",
        ):
            assert getattr(item, field) == getattr(original, field)
    handoff = receipt.handoff
    metrics = handoff.request.validation_receipt.evaluation.metric_results
    target = spec.training_request.manifest.request.training_preparation.input_preview.dataset_snapshot.feature_recipe.target_column
    expected = 1.75 if target == "reaction_free_energy_ev" else 0.25
    assert metrics == {"mae": expected, "rmse": expected}
    assert (
        handoff.model_binding.actual_model_artifact_ref
        == receipt.write_receipts[1].artifact_receipt.artifact_id
    )
    assert (
        handoff.model_binding.planned_model_artifact_ref
        != handoff.model_binding.actual_model_artifact_ref
    )
    assert handoff.model_execution_verified is False
    assert handoff.registry_write_performed is False
    assert calls == before
    restored = ml.MlRandomForestPublicationReceipt.model_validate_json(receipt.model_dump_json())
    assert (
        ml.validate_ml_random_forest_publication_receipt(
            restored, artifact_store=ObservedStore(store, read_only=True)
        )
        == receipt
    )
    snapshot = (
        spec.training_request.manifest.request.training_preparation.input_preview.dataset_snapshot
    )
    assert handoff.request.validation_receipt.evaluation.request.dataset_snapshot == snapshot


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_explicit_checkpoint_resumes_only_after_verified_prefix(publication_case, fail_at):
    request, store, calls, _ = publication_case
    broken = ObservedStore(store, fail_at=fail_at)
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=broken)
    error = info.value
    assert len(error.completed_writes) == fail_at - 1
    assert error.attempted_write == broken.writes[-1]
    assert error.last_write_receipt is None
    progress = tuple(
        type(item).model_validate_json(item.model_dump_json()) for item in error.completed_writes
    )
    fresh = ObservedStore(LocalArtifactStoreAdapter(request.archive_write_request.profile))
    result = ml.publish_ml_random_forest_validation(
        request, artifact_store=fresh, completed_writes=progress
    )
    assert len(fresh.writes) == 4 - fail_at
    assert result.write_receipts[: fail_at - 1] == progress
    assert [call[0] for call in calls].count("fit") == 2  # fixture only


@pytest.mark.parametrize("fail_at", [1, 2, 3])
def test_lost_write_response_preserves_uncertainty_and_never_blindly_adopts(
    publication_case, fail_at
):
    request, store, _, _ = publication_case
    broken = ObservedStore(store, fail_at=fail_at, after_write=True)
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=broken)
    error = info.value
    assert len(error.completed_writes) == fail_at - 1
    assert error.last_write_receipt is None
    with pytest.raises(ml.MlRandomForestPublicationError) as retry:
        ml.publish_ml_random_forest_validation(
            request, artifact_store=ObservedStore(store), completed_writes=error.completed_writes
        )
    assert isinstance(retry.value.__cause__, ArtifactStoreIntegrityError)
    assert "prior manifest hash" in str(retry.value.__cause__)
    # Explicit reconciliation using the exact preserved request and real
    # adapter metadata is intentionally outside this API's automatic behavior.


@pytest.mark.parametrize(
    "fault",
    [
        "ticket",
        "namespace",
        "expired",
        "model_bytes",
        "total_bytes",
        "dataset_bytes",
        "rows",
        "producer",
        "run",
        "key",
        "source",
    ],
)
def test_invalid_inputs_write_nothing(publication_case, fault):
    request, store, _, _ = publication_case
    write = request.archive_write_request
    if fault == "ticket":
        write = write.model_copy(update={"authorization_ticket": None})
    elif fault == "expired":
        write = write.model_copy(
            update={
                "authorization_ticket": write.authorization_ticket.model_copy(
                    update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
                )
            }
        )
    elif fault == "namespace":
        write = write.model_copy(
            update={
                "namespace_policy": write.namespace_policy.model_copy(
                    update={"allowed_prefixes": ("ml/training-archives/",)}
                )
            }
        )
    elif fault in {"producer", "run", "key"}:
        field = {"producer": "producer_ref", "run": "producing_run_id", "key": "object_key"}[fault]
        write = write.model_copy(update={field: "drift"})
    elif fault in {"model_bytes", "total_bytes", "dataset_bytes", "rows"}:
        field = {
            "model_bytes": "max_model_bytes",
            "total_bytes": "max_total_payload_bytes",
            "dataset_bytes": "max_dataset_bytes",
            "rows": "max_rows",
        }[fault]
        request = request.model_copy(update={field: 1})
    else:
        raw = json.loads(write.content)
        snapshot = raw["spec"]["training_request"]["manifest"]["request"]["training_preparation"][
            "input_preview"
        ]["dataset_snapshot"]
        path = Path(snapshot["source_hashes"][0]["source_path"].removeprefix("file://"))
        path.write_bytes(path.read_bytes() + b"\n")
    request = request.model_copy(update={"archive_write_request": write})
    observed = ObservedStore(store)
    with pytest.raises((ValueError, OSError)):
        ml.publish_ml_random_forest_validation(request, artifact_store=observed)
    assert not observed.writes
    assert not Path(write.profile.base_uri.removeprefix("file://")).exists()


def test_completed_receipt_replay_does_not_need_current_write_authority(publication_case):
    request, store, _, _ = publication_case
    receipt = ml.publish_ml_random_forest_validation(request, artifact_store=store)
    readonly = ObservedStore(store, read_only=True)
    # A fully complete checkpoint only reads, even with an expired ticket.
    expired_write = request.archive_write_request.model_copy(
        update={
            "authorization_ticket": request.archive_write_request.authorization_ticket.model_copy(
                update={"expires_at": datetime.now(UTC) - timedelta(seconds=1)}
            )
        }
    )
    replay = ml.publish_ml_random_forest_validation(
        request.model_copy(update={"archive_write_request": expired_write}),
        artifact_store=readonly,
        completed_writes=receipt.write_receipts,
    )
    assert replay.handoff == receipt.handoff


@pytest.mark.parametrize(
    "field",
    [
        "authorization_receipt_ref",
        "manifest_uri",
        "persistent_write_scope",
        "byte_size",
        "producer_ref",
        "object_uri",
        "content_sha256",
    ],
)
def test_port_receipt_drift_keeps_last_response_and_stops_before_next_write(
    publication_case, field
):
    request, store, _, _ = publication_case

    class DriftingStore(ObservedStore):
        def write(self, write):
            receipt = super().write(write)
            if len(self.writes) != 2:
                return receipt
            value = {
                "authorization_receipt_ref": receipt.authorization_receipt_ref.model_copy(
                    update={"ref_id": "authorization.receipt.v1." + "0" * 64}
                ),
                "manifest_uri": "file:///wrong/manifest.json",
                "persistent_write_scope": "other_scope",
                "byte_size": receipt.byte_size + 1,
                "producer_ref": "wrong.producer",
                "object_uri": "file:///wrong/object",
                "content_sha256": "0" * 64,
            }[field]
            return receipt.model_copy(update={field: value})

    drifting = DriftingStore(store)
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=drifting)
    assert info.value.stage == "model"
    assert len(info.value.completed_writes) == 1
    assert len(drifting.writes) == 2
    assert info.value.last_write_receipt is not None
    assert info.value.attempted_write == drifting.writes[1]


def test_model_readback_failure_does_not_mark_write_as_confirmed(publication_case):
    request, store, _, _ = publication_case

    class UnreadableStore(ObservedStore):
        def read(self, read):
            if len(self.writes) == 2:
                raise OSError("synthetic model readback unavailable")
            return super().read(read)

    broken = UnreadableStore(store)
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=broken)
    assert len(info.value.completed_writes) == 1
    assert info.value.last_write_receipt is not None
    assert info.value.stage == "model"
    # The last raw receipt can be reconciled by a caller, but the publisher
    # does not assert it is confirmed when original readback has failed.
    recovered = ml.publish_ml_random_forest_validation(
        request,
        artifact_store=store,
        completed_writes=(*info.value.completed_writes, info.value.last_write_receipt),
    )
    assert len(recovered.write_receipts) == 3


def test_duplicate_without_checkpoint_refuses_existing_archive(publication_case):
    request, store, _, _ = publication_case
    original = ml.publish_ml_random_forest_validation(request, artifact_store=store)
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=store)
    assert info.value.stage == "archive"
    assert info.value.completed_writes == ()
    assert "prior manifest hash" in str(info.value.__cause__)
    assert (
        ml.validate_ml_random_forest_publication_receipt(original, artifact_store=store) == original
    )


@pytest.mark.parametrize("fault", ["prediction_namespace", "prediction_budget"])
def test_late_preflight_failure_preserves_model_without_prediction_write(publication_case, fault):
    request, store, _, _ = publication_case
    if fault == "prediction_namespace":
        write = request.archive_write_request
        policy = write.namespace_policy.model_copy(
            update={"allowed_prefixes": ("ml/training-archives/", "ml/models/")}
        )
        request = request.model_copy(
            update={"archive_write_request": write.model_copy(update={"namespace_policy": policy})}
        )
    else:
        request = request.model_copy(update={"max_prediction_bytes": 1})
    observed = ObservedStore(store)
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(request, artifact_store=observed)
    assert info.value.stage == "predictions"
    assert len(info.value.completed_writes) == len(observed.writes) == 2
    assert info.value.attempted_write is info.value.last_write_receipt is None


def test_exact_prediction_key_scope_is_checked_against_actual_content(publication_case):
    request, store, _, _ = publication_case
    with pytest.raises(ml.MlRandomForestPublicationError) as info:
        ml.publish_ml_random_forest_validation(
            request, artifact_store=ObservedStore(store, fail_at=3)
        )
    completed = info.value.completed_writes
    remaining = info.value.attempted_write
    # Replaying two confirmed writes can authorize exactly the remaining key;
    # no fictitious prediction hash or widened namespace is needed.
    write = request.archive_write_request
    policy = write.namespace_policy.model_copy(
        update={
            "allowed_prefixes": (*[item.object_key for item in completed], remaining.object_key)
        }
    )
    narrowed = request.model_copy(
        update={"archive_write_request": write.model_copy(update={"namespace_policy": policy})}
    )
    observed = ObservedStore(store)
    replay = ml.publish_ml_random_forest_validation(
        narrowed,
        artifact_store=observed,
        completed_writes=completed,
    )
    assert replay.write_receipts[:2] == completed
    assert len(observed.writes) == 1
    assert observed.writes[0].object_key == remaining.object_key


@pytest.mark.parametrize(
    "fault", ["order", "digest", "role", "manifest", "handoff", "receipt_hash", "content"]
)
def test_recovery_rejects_drift_without_writes(publication_case, fault):
    request, store, _, _ = publication_case
    receipt = ml.publish_ml_random_forest_validation(request, artifact_store=store)
    if fault in {"order", "digest", "role", "manifest"}:
        writes = list(receipt.write_receipts)
        if fault == "order":
            writes.reverse()
        elif fault == "role":
            writes[1] = writes[1].model_copy(
                update={
                    "artifact_receipt": writes[1].artifact_receipt.model_copy(
                        update={"role": "raw_output"}
                    )
                }
            )
        else:
            field = "content_sha256" if fault == "digest" else "manifest_sha256"
            writes[1] = writes[1].model_copy(update={field: "0" * 64})
        receipt = receipt.model_copy(update={"write_receipts": tuple(writes)})
    elif fault == "handoff":
        receipt = receipt.model_copy(
            update={"handoff": receipt.handoff.model_copy(update={"receipt_sha256": "0" * 64})}
        )
    elif fault == "receipt_hash":
        receipt = receipt.model_copy(update={"receipt_sha256": "0" * 64})
    else:
        artifact = receipt.write_receipts[1].artifact_receipt
        from chem_compute_core.local_engine_files import local_reference_path

        local_reference_path(artifact.uri).write_bytes(b"tampered")
    with pytest.raises((ValueError, ml.MlRandomForestPublicationError)):
        ml.validate_ml_random_forest_publication_receipt(
            receipt, artifact_store=ObservedStore(store, read_only=True)
        )


@pytest.mark.parametrize("publication_case", ["plain", "electrochemical"], indirect=True)
def test_new_source_process_replays_without_model_libraries(publication_case, tmp_path):
    request, store, _, _ = publication_case
    receipt = ml.publish_ml_random_forest_validation(request, artifact_store=store)
    source = tmp_path / "publication.json"
    source.write_text(receipt.model_dump_json())
    script = tmp_path / "replay.py"
    script.write_text("""import sys,json
from pathlib import Path
class NoModels:
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sklearn','skops'}:
            raise AssertionError('model library imported during publication replay')
sys.meta_path.insert(0,NoModels())
import chem_compute_ml as ml
from chem_compute_ops import LocalArtifactStoreAdapter
receipt=ml.MlRandomForestPublicationReceipt.model_validate_json(Path(sys.argv[1]).read_text())
store=LocalArtifactStoreAdapter(receipt.request.archive_write_request.profile)
def forbidden(request):raise AssertionError('write during replay')
store.write=forbidden
restored=ml.validate_ml_random_forest_publication_receipt(receipt,artifact_store=store)
assert restored==receipt
print(json.dumps({'receipt_sha256':restored.receipt_sha256,'execution_verified':restored.handoff.model_execution_verified}))
""")
    result = subprocess.run(
        [sys.executable, str(script), str(source)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout) == {
        "receipt_sha256": receipt.receipt_sha256,
        "execution_verified": False,
    }
