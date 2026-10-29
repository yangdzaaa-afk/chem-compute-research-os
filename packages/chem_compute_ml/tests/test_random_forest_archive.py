"""Fake training/serialization and temporary local storage; no model loading."""

from __future__ import annotations

import importlib
import json
import os
import runpy
import subprocess
import sys
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from types import ModuleType

import pytest

import chem_compute_ml as ml
from chem_compute_core import (
    ArtifactStoreIntegrityError,
    AuthorizationTicketModel,
    ObjectStoreNamespacePolicy,
    ObjectStoreReadRequest,
    ObjectStoreWriteRequest,
    ObjectStoreWriteStatus,
    SideEffectLevel,
    build_local_object_store_profile,
)
from chem_compute_ops import LocalArtifactStoreAdapter

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_training.py")))
SERIALIZE = importlib.import_module("chem_compute_ml.random_forest_archive")._serialize_model


@pytest.fixture
def archive_case(tmp_path, monkeypatch):
    archive = importlib.import_module("chem_compute_ml.random_forest_archive")
    training = importlib.import_module("chem_compute_ml.random_forest_training")
    manifest = HELPERS["training_manifest"].__wrapped__(tmp_path)
    prep = manifest.request.training_preparation
    prep = prep.model_copy(
        update={
            "model_output_contract": prep.model_output_contract.model_copy(
                update={"serialization_format": "skops"}
            )
        }
    )
    manifest = ml.compile_ml_training_manifest(
        manifest.request.model_copy(update={"training_preparation": prep})
    )
    calls = []

    class FakeForest:
        def __init__(self, **kwargs):
            self.parameters = kwargs

        def get_params(self, *, deep):
            assert deep is False
            return self.parameters

        def fit(self, x, y, *, sample_weight):
            calls.append(("fit", x, y, sample_weight))
            self.n_features_in_ = len(x[0])
            self.n_outputs_ = 1
            self.estimators_ = [object() for _ in range(self.parameters["n_estimators"])]
            return self

        def predict(self, x):
            calls.append(("predict", x))
            return [3.75 for _ in x]

    monkeypatch.setattr(training, "_load_random_forest", lambda expected: FakeForest)
    request = ml.MlRandomForestTrainingRequest(
        contract_version="chem_compute_ml.random_forest_training.v1",
        manifest=manifest,
        expected_sklearn_version="1.9.1",
    )
    result = ml.fit_ml_random_forest(request)

    def serialize(estimator, spec):
        calls.append(("serialize", estimator, spec.expected_skops_version))
        return b"synthetic serialized forest; never deserialize"

    monkeypatch.setattr(archive, "_serialize_model", serialize)
    spec = archive.MlRandomForestArchiveSpec(
        training_request=request,
        expected_skops_version="0.16.0",
        producer_ref="task.synthetic.train",
        training_run_id="run.synthetic.train",
        validation_run_id="run.synthetic.validation",
        evaluation_profile_ref="evaluation.synthetic.v1",
        max_model_bytes=100_000,
        max_archive_bytes=1_000_000,
    )
    return archive, result, spec, calls


def _write_request(tmp_path, content, *, ticket=True):
    profile = build_local_object_store_profile(
        profile_id="store.synthetic",
        base_path=str(tmp_path / "store"),
        authorization_ref="TEST-AUTH-0399",
        max_storage_mb=4,
    )
    policy = ObjectStoreNamespacePolicy(
        namespace_id="fixture",
        allowed_prefixes=("ml/training-archives/",),
        max_object_bytes=1_000_000,
    )
    authorization = (
        AuthorizationTicketModel(
            authorization_ticket_id="TEST-AUTH-0399",
            approval_decision_ref="approval.synthetic",
            side_effect_level=SideEffectLevel.P3,
            allowed_actions=["object_store.write"],
            runner_profile_refs=[profile.profile_id],
            resource_limits={"storage_bytes": 1_000_000},
            target_environment="local",
            stop_conditions=["synthetic local temporary storage only"],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
        if ticket
        else None
    )
    return ObjectStoreWriteRequest(
        profile=profile,
        namespace_policy=policy,
        object_key=f"ml/training-archives/{sha256(content).hexdigest()}.json",
        content=content,
        media_type="application/vnd.chem-compute.ml-training-archive+json",
        role="ml_training_archive",
        producer_ref="task.synthetic.train",
        producing_run_id="run.synthetic.train",
        authorization_ticket=authorization,
        operator="synthetic developer validation",
        purpose="temporary archive fixture only",
        idempotency_key="fixture.archive.1",
    )


def test_archive_round_trip_uses_existing_store_and_never_retrains(tmp_path, archive_case):
    archive, result, spec, calls = archive_case
    document = archive.compile_ml_random_forest_archive(result, spec)
    content = archive.canonical_ml_random_forest_archive_bytes(document)
    request = _write_request(tmp_path, content)
    store = LocalArtifactStoreAdapter(request.profile)
    written = archive.write_ml_random_forest_archive(request, artifact_store=store)
    read_request = ObjectStoreReadRequest(
        profile=request.profile,
        namespace_policy=request.namespace_policy,
        object_key=request.object_key,
        expected_sha256=written.content_sha256,
        expected_manifest_sha256=written.manifest_sha256,
    )
    restored_request = ObjectStoreReadRequest.model_validate_json(read_request.model_dump_json())
    restored = archive.read_ml_random_forest_archive(
        restored_request,
        artifact_store=LocalArtifactStoreAdapter(request.profile),
        max_archive_bytes=1_000_000,
    )
    assert restored.document == document
    assert restored.model_bytes == b"synthetic serialized forest; never deserialize"
    assert restored.data == result.data
    assert [row.model_dump() for row in restored.document.validation_rows] == list(
        result.validation_rows
    )
    assert [call[0] for call in calls] == ["fit", "predict", "serialize"]
    assert not hasattr(restored, "estimator")
    assert json.loads(content)["model_execution_verified"] is False


def test_wrong_validation_row_rejected_before_serialization(archive_case):
    archive, result, spec, calls = archive_case

    class WrongRows(type(result)):
        @property
        def validation_rows(self):
            return ({"row_sha256": "0" * 64, "prediction": 3.75},)

    copied = WrongRows(**vars(result))
    with pytest.raises(ValueError, match="row identity"):
        archive.compile_ml_random_forest_archive(copied, spec)
    assert [call[0] for call in calls] == ["fit", "predict"]


def test_execution_flag_cannot_be_integer_zero(archive_case):
    archive, result, spec, _ = archive_case
    document = archive.compile_ml_random_forest_archive(result, spec)
    copied = document.model_copy(update={"model_execution_verified": 0})
    with pytest.raises(ValueError, match="execution"):
        archive.canonical_ml_random_forest_archive_bytes(copied)


def _saved(tmp_path, archive_case):
    archive, result, spec, _ = archive_case
    document = archive.compile_ml_random_forest_archive(result, spec)
    content = archive.canonical_ml_random_forest_archive_bytes(document)
    request = _write_request(tmp_path, content)
    store = LocalArtifactStoreAdapter(request.profile)
    receipt = archive.write_ml_random_forest_archive(request, artifact_store=store)
    read = ObjectStoreReadRequest(
        profile=request.profile,
        namespace_policy=request.namespace_policy,
        object_key=request.object_key,
        expected_sha256=receipt.content_sha256,
        expected_manifest_sha256=receipt.manifest_sha256,
    )
    return archive, document, request, store, receipt, read


class ObservedStore:
    """A port probe that can also return deliberately copied invalid receipts."""

    def __init__(self, store, *, transform=lambda receipt: receipt, failure=None):
        self.store = store
        self.profile_id = store.profile_id
        self.transform = transform
        self.failure = failure
        self.calls = []

    def write(self, request):
        self.calls.append("write")
        if self.failure:
            raise self.failure
        return self.transform(self.store.write(request))

    def read(self, request):
        self.calls.append("read")
        if self.failure:
            raise self.failure
        return self.transform(self.store.read(request))


@pytest.mark.parametrize("mutation", ["missing", "expired", "action", "profile", "budget"])
def test_original_authorization_denial_never_calls_store(tmp_path, archive_case, mutation):
    archive, _, _, calls = archive_case
    # Authorization must win even over an invalid payload: no parsing or I/O.
    request = _write_request(tmp_path, b"invalid archive")
    ticket = request.authorization_ticket
    if mutation == "missing":
        ticket = None
    else:
        update = {
            "expired": {"expires_at": datetime.now(UTC) - timedelta(seconds=1)},
            "action": {"allowed_actions": ["other.action"]},
            "profile": {"runner_profile_refs": ["other.store"]},
            "budget": {"resource_limits": {"storage_bytes": 1}},
        }[mutation]
        ticket = ticket.model_copy(update=update)
    request = request.model_copy(update={"authorization_ticket": ticket})
    store = ObservedStore(LocalArtifactStoreAdapter(request.profile))
    denied = archive.write_ml_random_forest_archive(request, artifact_store=store)
    assert denied.status == ObjectStoreWriteStatus.DENIED
    assert denied.blockers
    assert store.calls == []
    assert [call[0] for call in calls] == ["fit", "predict"]
    assert not (tmp_path / "store").exists()


@pytest.mark.parametrize(
    "field", ["object_key", "role", "media_type", "producer_ref", "producing_run_id"]
)
def test_write_metadata_mismatch_precedes_storage(tmp_path, archive_case, field):
    archive, result, spec, _ = archive_case
    content = archive.canonical_ml_random_forest_archive_bytes(
        archive.compile_ml_random_forest_archive(result, spec)
    )
    request = _write_request(tmp_path, content).model_copy(
        update={field: "ml/training-archives/wrong.json" if field == "object_key" else "other"}
    )
    store = ObservedStore(LocalArtifactStoreAdapter(request.profile))
    with pytest.raises(ValueError, match="metadata binding"):
        archive.write_ml_random_forest_archive(request, artifact_store=store)
    assert store.calls == []


def test_immutable_retry_requires_original_manifest_and_never_overwrites(tmp_path, archive_case):
    archive, _, request, store, receipt, _ = _saved(tmp_path, archive_case)
    manifest = Path(receipt.manifest_uri.removeprefix("file://"))
    before = manifest.read_bytes()
    with pytest.raises(ArtifactStoreIntegrityError, match="prior manifest hash"):
        archive.write_ml_random_forest_archive(request, artifact_store=store)
    retry = request.model_copy(
        update={"expected_existing_manifest_sha256": receipt.manifest_sha256}
    )
    repeated = archive.write_ml_random_forest_archive(retry, artifact_store=store)
    assert repeated.manifest_sha256 == receipt.manifest_sha256
    assert manifest.read_bytes() == before
    with pytest.raises(ArtifactStoreIntegrityError, match="manifest"):
        archive.write_ml_random_forest_archive(
            retry.model_copy(update={"idempotency_key": "other"}), artifact_store=store
        )
    assert manifest.read_bytes() == before


@pytest.mark.parametrize(
    "kind", ["manifest", "data", "version", "parameters", "features", "outputs", "trees"]
)
def test_copied_result_drift_rejected_before_serializer(archive_case, kind):
    archive, result, spec, calls = archive_case
    if kind == "manifest":
        result = replace(
            result, manifest=result.manifest.model_copy(update={"training_data_sha256": "0" * 64})
        )
    elif kind == "data":
        result = replace(result, data=replace(result.data, feature_columns=("other",)))
    elif kind == "version":
        result = replace(result, sklearn_version="1.9.0")
    elif kind == "parameters":
        result.estimator.parameters["n_estimators"] += 1
    elif kind == "features":
        result.estimator.n_features_in_ = True
    elif kind == "outputs":
        result.estimator.n_outputs_ = 2
    else:
        result.estimator.estimators_.pop()
    with pytest.raises(ValueError):
        archive.compile_ml_random_forest_archive(result, spec)
    assert [call[0] for call in calls] == ["fit", "predict"]


@pytest.mark.parametrize("predictions", [(), (1.0, 2.0), (True,), (float("nan"),), (float("inf"),)])
def test_invalid_predictions_rejected_before_serialization(archive_case, predictions):
    archive, result, spec, calls = archive_case
    with pytest.raises(ValueError):
        archive.compile_ml_random_forest_archive(
            replace(result, validation_predictions=predictions), spec
        )
    assert [call[0] for call in calls] == ["fit", "predict"]


@pytest.mark.parametrize("kind", ["format", "version", "nonfinite", "budget", "whitespace"])
def test_invalid_copied_spec_is_revalidated_before_serializer(archive_case, kind):
    archive, result, spec, calls = archive_case
    if kind == "format":
        manifest = spec.training_request.manifest
        prep = manifest.request.training_preparation
        prep = prep.model_copy(
            update={
                "model_output_contract": prep.model_output_contract.model_copy(
                    update={"serialization_format": "pickle"}
                )
            }
        )
        manifest = ml.compile_ml_training_manifest(
            manifest.request.model_copy(update={"training_preparation": prep})
        )
        result = replace(result, manifest=manifest, data=ml.load_ml_training_manifest(manifest))
        spec = spec.model_copy(
            update={
                "training_request": spec.training_request.model_copy(update={"manifest": manifest})
            }
        )
    elif kind == "version":
        spec = spec.model_copy(update={"expected_skops_version": "0.15.0"})
    elif kind == "nonfinite":
        manifest = spec.training_request.manifest
        request = manifest.request.model_copy(
            update={"parameters": {**manifest.request.parameters, "ccp_alpha": float("nan")}}
        )
        spec = spec.model_copy(
            update={
                "training_request": spec.training_request.model_copy(
                    update={"manifest": manifest.model_copy(update={"request": request})}
                )
            }
        )
    elif kind == "budget":
        spec = spec.model_copy(update={"max_archive_bytes": True})
    else:
        spec = spec.model_copy(update={"producer_ref": " padded "})
    with pytest.raises(ValueError):
        archive.compile_ml_random_forest_archive(result, spec)
    assert [call[0] for call in calls] == ["fit", "predict"]


@pytest.mark.parametrize("raw", [b"", b"x" * 100_001, "not bytes", bytearray(b"bytes")])
def test_invalid_serializer_output_has_no_document(archive_case, monkeypatch, raw):
    archive, result, spec, _ = archive_case
    monkeypatch.setattr(archive, "_serialize_model", lambda *args: raw)
    with pytest.raises(ValueError, match="model byte budget"):
        archive.compile_ml_random_forest_archive(result, spec)


def test_serializer_failure_is_propagated_once(archive_case, monkeypatch):
    archive, result, spec, _ = archive_case
    calls = []

    def fail(*args):
        calls.append("serialize")
        raise RuntimeError("synthetic serialization failure")

    monkeypatch.setattr(archive, "_serialize_model", fail)
    with pytest.raises(RuntimeError, match="synthetic serialization"):
        archive.compile_ml_random_forest_archive(result, spec)
    assert calls == ["serialize"]


@pytest.mark.parametrize(
    "kind",
    [
        "base64",
        "padding",
        "digest",
        "rows",
        "nan",
        "flag",
        "version",
        "encoding",
        "extra",
        "model_budget",
        "archive_budget",
    ],
)
def test_corrupt_archive_rejected_before_store_write(tmp_path, archive_case, kind):
    archive, result, spec, _ = archive_case
    raw = json.loads(
        archive.canonical_ml_random_forest_archive_bytes(
            archive.compile_ml_random_forest_archive(result, spec)
        )
    )
    if kind == "base64":
        raw["model_base64"] = "!invalid!"
    elif kind == "padding":
        raw["model_base64"] += "="
    elif kind == "digest":
        raw["model_sha256"] = "0" * 64
    elif kind == "rows":
        raw["validation_rows"][0]["row_sha256"] = "0" * 64
    elif kind == "nan":
        raw["validation_rows"][0]["prediction"] = float("nan")
    elif kind == "flag":
        raw["model_execution_verified"] = True
    elif kind == "version":
        raw["contract_version"] = "other.v1"
    elif kind == "encoding":
        raw["model_encoding"] = "pickle"
    elif kind == "extra":
        raw["trusted_types"] = ["arbitrary.object"]
    elif kind == "model_budget":
        raw["spec"]["max_model_bytes"] = 1
    else:
        raw["spec"]["max_archive_bytes"] = 1
    content = json.dumps(raw, sort_keys=True, separators=(",", ":")).encode()
    request = _write_request(tmp_path, content)
    store = ObservedStore(LocalArtifactStoreAdapter(request.profile))
    with pytest.raises(ValueError):
        archive.write_ml_random_forest_archive(request, artifact_store=store)
    assert store.calls == []


@pytest.mark.parametrize("kind", ["duplicate", "noncanonical", "namespace_budget"])
def test_json_and_total_byte_checks_precede_store(tmp_path, archive_case, kind):
    archive, result, spec, _ = archive_case
    content = archive.canonical_ml_random_forest_archive_bytes(
        archive.compile_ml_random_forest_archive(result, spec)
    )
    if kind == "duplicate":
        content = b'{"model_sha256":"bad",' + content[1:]
    if kind == "noncanonical":
        content += b"\n"
    request = _write_request(tmp_path, content)
    if kind == "namespace_budget":
        request = request.model_copy(
            update={
                "namespace_policy": request.namespace_policy.model_copy(
                    update={"max_object_bytes": len(content) - 1}
                )
            }
        )
    store = ObservedStore(LocalArtifactStoreAdapter(request.profile))
    if kind == "namespace_budget":
        assert (
            archive.write_ml_random_forest_archive(request, artifact_store=store).status
            == ObjectStoreWriteStatus.DENIED
        )
    else:
        with pytest.raises(ValueError):
            archive.write_ml_random_forest_archive(request, artifact_store=store)
    assert store.calls == []


def test_real_serializer_api_with_fake_modules_never_loads_or_trains(archive_case, monkeypatch):
    archive, result, spec, _ = archive_case
    io = ModuleType("skops.io")
    calls = []

    def dumps(model, *, compression, compresslevel):
        calls.append((model, compression, compresslevel))
        return b"synthetic"

    io.dumps = dumps
    monkeypatch.setitem(sys.modules, "skops.io", io)
    monkeypatch.setattr(archive, "version", lambda name: "0.16.0")
    monkeypatch.setattr(archive, "_load_random_forest", lambda expected: type(result.estimator))
    assert SERIALIZE(result.estimator, spec) == b"synthetic"
    assert calls == [(result.estimator, 0, None)]
    with pytest.raises(ValueError, match="version mismatch"):
        SERIALIZE(result.estimator, spec.model_copy(update={"expected_skops_version": "0.16.1"}))
    with pytest.raises(ValueError, match="exact supported"):
        SERIALIZE(object(), spec)
    assert len(calls) == 1


@pytest.mark.parametrize(
    "field",
    [
        "profile_id",
        "namespace_id",
        "object_key",
        "content_sha256",
        "byte_size",
        "producer_ref",
        "manifest_sha256",
        "object_uri",
        "manifest_uri",
        "artifact_receipt",
        "blockers",
    ],
)
def test_write_receipt_mismatch_never_reports_success(tmp_path, archive_case, field):
    archive, result, spec, _ = archive_case
    content = archive.canonical_ml_random_forest_archive_bytes(
        archive.compile_ml_random_forest_archive(result, spec)
    )
    request = _write_request(tmp_path, content)
    changes = {
        "profile_id": "other",
        "namespace_id": "other",
        "object_key": "other",
        "content_sha256": "0" * 64,
        "byte_size": 0,
        "producer_ref": "other",
        "manifest_sha256": None,
        "object_uri": None,
        "manifest_uri": None,
        "artifact_receipt": None,
        "blockers": ("not successful",),
    }
    store = ObservedStore(
        LocalArtifactStoreAdapter(request.profile),
        transform=lambda receipt: receipt.model_copy(update={field: changes[field]}),
    )
    with pytest.raises(ArtifactStoreIntegrityError):
        archive.write_ml_random_forest_archive(request, artifact_store=store)
    # A stored object can exist despite the bad acknowledgement. No retry/delete.
    assert store.calls == ["write"]


@pytest.mark.parametrize(
    "field",
    [
        "sha256",
        "byte_size",
        "uri",
        "media_type",
        "role",
        "producer_ref",
        "producing_run_id",
        "artifact_id",
    ],
)
@pytest.mark.parametrize("operation", ["read", "write"])
def test_nested_artifact_receipt_binding_is_checked(tmp_path, archive_case, field, operation):
    archive, _, request, real_store, written, read = _saved(tmp_path, archive_case)
    change = {
        "sha256": "0" * 64,
        "byte_size": 0,
        "uri": "file:///other",
        "media_type": "other",
        "role": "other",
        "producer_ref": "other",
        "producing_run_id": "other",
        "artifact_id": " ",
    }[field]

    def transform(receipt):
        return receipt.model_copy(
            update={"artifact_receipt": receipt.artifact_receipt.model_copy(update={field: change})}
        )

    store = ObservedStore(real_store, transform=transform)
    with pytest.raises(ArtifactStoreIntegrityError, match="artifact receipt binding"):
        if operation == "read":
            archive.read_ml_random_forest_archive(
                read, artifact_store=store, max_archive_bytes=1_000_000
            )
        else:
            archive.write_ml_random_forest_archive(
                request.model_copy(
                    update={"expected_existing_manifest_sha256": written.manifest_sha256}
                ),
                artifact_store=store,
            )
    assert store.calls == [operation]


@pytest.mark.parametrize(
    "field",
    [
        "profile_id",
        "namespace_id",
        "object_key",
        "content_sha256",
        "manifest_sha256",
        "integrity_verified",
        "content",
        "media_type",
        "role",
        "producer_ref",
        "producing_run_id",
    ],
)
def test_read_receipt_corruption_is_rejected(tmp_path, archive_case, field):
    archive, _, _, real_store, _, read = _saved(tmp_path, archive_case)
    value = {
        "content_sha256": "0" * 64,
        "manifest_sha256": "0" * 64,
        "integrity_verified": False,
        "content": b"changed",
    }.get(field, "other")
    store = ObservedStore(
        real_store, transform=lambda receipt: receipt.model_copy(update={field: value})
    )
    with pytest.raises(ArtifactStoreIntegrityError):
        archive.read_ml_random_forest_archive(
            read, artifact_store=store, max_archive_bytes=1_000_000
        )
    assert store.calls == ["read"]


@pytest.mark.parametrize("budget", [True, 0, -1, 64_000_001, 1.0])
def test_invalid_read_budget_is_rejected_before_io(tmp_path, archive_case, budget):
    archive, _, _, real_store, _, read = _saved(tmp_path, archive_case)
    store = ObservedStore(real_store)
    with pytest.raises(ValueError, match="caller byte budget"):
        archive.read_ml_random_forest_archive(read, artifact_store=store, max_archive_bytes=budget)
    assert store.calls == []


def test_read_size_budget_precedes_json_parser(tmp_path, archive_case, monkeypatch):
    archive, _, _, store, _, read = _saved(tmp_path, archive_case)
    receipt = store.read(read)

    def never(*args, **kwargs):
        raise AssertionError("JSON parser must not run")

    # A pre-observed receipt avoids also intercepting the core manifest parser.
    probe = ObservedStore(store, transform=lambda _: receipt)
    monkeypatch.setattr(probe, "read", lambda request: receipt)
    monkeypatch.setattr(archive.json, "loads", never)
    with pytest.raises(ValueError, match="caller byte budget"):
        archive.read_ml_random_forest_archive(read, artifact_store=probe, max_archive_bytes=1)


@pytest.mark.parametrize("part", ["content", "manifest"])
def test_underlying_file_tampering_is_not_hidden(tmp_path, archive_case, part):
    archive, _, _, store, receipt, read = _saved(tmp_path, archive_case)
    uri = receipt.object_uri if part == "content" else receipt.manifest_uri
    Path(uri.removeprefix("file://")).write_bytes(b"corrupt")
    with pytest.raises(ArtifactStoreIntegrityError, match="hash mismatch"):
        archive.read_ml_random_forest_archive(
            read, artifact_store=store, max_archive_bytes=1_000_000
        )


@pytest.mark.parametrize("missing", [False, True])
def test_restore_rechecks_original_source_and_can_resume_after_repair(
    tmp_path, archive_case, missing
):
    archive, document, _, store, _, read = _saved(tmp_path, archive_case)
    source = tmp_path / "daily.csv"
    before = source.read_bytes()
    if missing:
        source.unlink()
    else:
        source.write_bytes(b"changed")
    with pytest.raises((ValueError, OSError)):
        archive.read_ml_random_forest_archive(
            read, artifact_store=store, max_archive_bytes=1_000_000
        )
    source.write_bytes(before)
    assert (
        archive.read_ml_random_forest_archive(
            read, artifact_store=store, max_archive_bytes=1_000_000
        ).document
        == document
    )


@pytest.mark.parametrize("operation", ["read", "write"])
def test_port_failure_is_not_retried(tmp_path, archive_case, operation):
    archive, _, request, real_store, _, read = _saved(tmp_path, archive_case)
    store = ObservedStore(real_store, failure=OSError("synthetic port failure"))
    with pytest.raises(OSError, match="synthetic port"):
        if operation == "write":
            archive.write_ml_random_forest_archive(request, artifact_store=store)
        else:
            archive.read_ml_random_forest_archive(
                read, artifact_store=store, max_archive_bytes=1_000_000
            )
    assert store.calls == [operation]


def test_new_source_process_recovers_without_optional_model_libraries(tmp_path, archive_case):
    _, document, _, _, _, read = _saved(tmp_path, archive_case)
    request_file = tmp_path / "read.json"
    request_file.write_text(read.model_dump_json())
    script = tmp_path / "recover.py"
    script.write_text("""
import importlib.abc, json, sys
from pathlib import Path
class RejectModelLibraries(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sklearn', 'skops'}:
            raise AssertionError('recovery must not import optional model libraries')
sys.meta_path.insert(0, RejectModelLibraries())
from chem_compute_core import ObjectStoreReadRequest
from chem_compute_ops import LocalArtifactStoreAdapter
from chem_compute_ml import read_ml_random_forest_archive
request = ObjectStoreReadRequest.model_validate_json(Path(sys.argv[1]).read_bytes())
result = read_ml_random_forest_archive(request, artifact_store=LocalArtifactStoreAdapter(request.profile), max_archive_bytes=1000000)
assert not hasattr(result, 'estimator')
assert result.model_bytes == b'synthetic serialized forest; never deserialize'
assert result.document.model_execution_verified is False
assert result.data.group_columns == ('structure_group', 'reaction_group')
print(json.dumps(result.document.model_dump(mode='json'), sort_keys=True))
""")
    completed = subprocess.run(
        [sys.executable, str(script), str(request_file)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout) == document.model_dump(mode="json")


@pytest.mark.parametrize("operation", ["read", "write"])
def test_wrong_store_profile_precedes_io(tmp_path, archive_case, operation):
    archive, _, request, real_store, _, read = _saved(tmp_path, archive_case)
    store = ObservedStore(real_store)
    store.profile_id = "other"
    with pytest.raises(ArtifactStoreIntegrityError, match="profile"):
        if operation == "write":
            archive.write_ml_random_forest_archive(request, artifact_store=store)
        else:
            archive.read_ml_random_forest_archive(
                read, artifact_store=store, max_archive_bytes=1_000_000
            )
    assert store.calls == []


def test_wrong_read_key_precedes_io(tmp_path, archive_case):
    archive, _, _, real_store, _, read = _saved(tmp_path, archive_case)
    store = ObservedStore(real_store)
    with pytest.raises(ArtifactStoreIntegrityError, match="key mismatch"):
        archive.read_ml_random_forest_archive(
            read.model_copy(update={"object_key": "ml/training-archives/other.json"}),
            artifact_store=store,
            max_archive_bytes=1_000_000,
        )
    assert store.calls == []


def test_exact_model_and_caller_budget_accepts_boundary(tmp_path, archive_case):
    archive, result, spec, _ = archive_case
    spec = spec.model_copy(
        update={"max_model_bytes": len(b"synthetic serialized forest; never deserialize")}
    )
    document = archive.compile_ml_random_forest_archive(result, spec)
    content = archive.canonical_ml_random_forest_archive_bytes(document)
    request = _write_request(tmp_path, content)
    store = LocalArtifactStoreAdapter(request.profile)
    written = archive.write_ml_random_forest_archive(request, artifact_store=store)
    read = ObjectStoreReadRequest(
        profile=request.profile,
        namespace_policy=request.namespace_policy,
        object_key=request.object_key,
        expected_sha256=written.content_sha256,
        expected_manifest_sha256=written.manifest_sha256,
    )
    restored = archive.read_ml_random_forest_archive(
        read, artifact_store=store, max_archive_bytes=len(content)
    )
    assert restored.document == document
    with pytest.raises(ValueError, match="caller byte budget"):
        archive.read_ml_random_forest_archive(
            read, artifact_store=store, max_archive_bytes=len(content) - 1
        )


def test_invalid_canonical_document_is_also_rejected_after_core_read(tmp_path, archive_case):
    archive, result, spec, _ = archive_case
    content = (
        archive.canonical_ml_random_forest_archive_bytes(
            archive.compile_ml_random_forest_archive(result, spec)
        )
        + b"\n"
    )
    request = _write_request(tmp_path, content)
    store = LocalArtifactStoreAdapter(request.profile)
    # The generic core store accepts opaque bytes. The domain reader must still
    # validate its own archive even when core hash verification passes.
    written = store.write(request)
    read = ObjectStoreReadRequest(
        profile=request.profile,
        namespace_policy=request.namespace_policy,
        object_key=request.object_key,
        expected_sha256=written.content_sha256,
        expected_manifest_sha256=written.manifest_sha256,
    )
    with pytest.raises(ValueError, match="canonical content"):
        archive.read_ml_random_forest_archive(
            read, artifact_store=store, max_archive_bytes=1_000_000
        )


def test_electrochemical_label_sources_and_member_groups_survive_archive(tmp_path, archive_case):
    archive, _, spec, calls = archive_case
    helpers = runpy.run_path(str(Path(__file__).with_name("test_electrochemical_group_members.py")))
    rows = [
        helpers["_row_members"](f"edge.{i}", (f"structure.{i}.a", f"structure.{i}.b"), split)
        for i, split in enumerate(["train", "validation", "test"])
    ]
    snapshot = ml.freeze_dataset_snapshot(helpers["_grouped_request"](tmp_path, rows))
    preview = ml.prepare_ml_input_object_preview(
        ml.MlInputObjectPreviewRequest.model_validate_json(
            json.dumps(helpers["_input_request"](snapshot))
        )
    )
    prep = HELPERS["HELPERS"]["training_payload"](preview)
    prep.pop("metric_results")
    prep["model_output_contract"]["target_column"] = "reaction_free_energy_ev"
    prep["model_output_contract"]["feature_columns"] = ["potential_v", "ph"]
    prep["model_output_contract"]["serialization_format"] = "skops"
    raw = spec.training_request.manifest.request.model_dump(mode="json")
    raw["training_preparation"] = prep
    raw["data_limits"]["max_cells"] = 12
    manifest = ml.compile_ml_training_manifest(
        ml.MlTrainingManifestRequest.model_validate_json(json.dumps(raw))
    )
    training = spec.training_request.model_copy(update={"manifest": manifest})
    result = ml.fit_ml_random_forest(training)
    spec = spec.model_copy(update={"training_request": training})
    document = archive.compile_ml_random_forest_archive(result, spec)
    content = archive.canonical_ml_random_forest_archive_bytes(document)
    request = _write_request(tmp_path, content)
    store = LocalArtifactStoreAdapter(request.profile)
    written = archive.write_ml_random_forest_archive(request, artifact_store=store)
    read = ObjectStoreReadRequest(
        profile=request.profile,
        namespace_policy=request.namespace_policy,
        object_key=request.object_key,
        expected_sha256=written.content_sha256,
        expected_manifest_sha256=written.manifest_sha256,
    )
    restored = archive.read_ml_random_forest_archive(
        read, artifact_store=store, max_archive_bytes=1_000_000
    )
    recovered_snapshot = restored.document.spec.training_request.manifest.request.training_preparation.input_preview.dataset_snapshot
    assert recovered_snapshot == snapshot
    assert len(recovered_snapshot.label_provenance) == 3
    assert restored.data.group_columns == ("reaction_edge_ref", "structure_identity_refs")
    assert restored.data == result.data
    assert [call[0] for call in calls] == ["fit", "predict", "fit", "predict", "serialize"]
