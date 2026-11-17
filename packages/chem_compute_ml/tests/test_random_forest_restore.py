"""Restricted restoration exercised with synthetic containers and fake loaders."""

from __future__ import annotations

import importlib
import io
import json
import os
import runpy
import subprocess
import sys
import warnings
from contextlib import nullcontext
from hashlib import sha256
from pathlib import Path
from types import ModuleType, SimpleNamespace
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile

import pytest

import chem_compute_ml as ml
from chem_compute_core import ArtifactStoreIntegrityError
from chem_compute_ops import LocalArtifactStoreAdapter


def test_explicit_random_forest_restoration_is_available():
    assert callable(getattr(ml, "restore_ml_random_forest", None)), (
        "archive bytes cannot yet be restored as a bound model object"
    )


HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_handoff.py")))


def _container(*, schema=None, schema_bytes=None, members=None, compression=ZIP_STORED):
    data = io.BytesIO()
    with ZipFile(data, "w", compression=compression) as archive:
        archive.writestr(
            "schema.json",
            schema_bytes
            if schema_bytes is not None
            else json.dumps(
                {"_skops_version": "0.16.0", "protocol": 2} if schema is None else schema
            ),
        )
        for name, content in (
            [("fixture.npy", b"synthetic opaque tree; not real numpy")]
            if members is None
            else members
        ):
            archive.writestr(name, content)
    return data.getvalue()


def fake_backend(parameters, feature_count):
    """Loaded object and original library seam; never a real serialized estimator."""
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")
    calls = []

    class TreeState:
        n_features = feature_count
        n_outputs = 1
        node_count = 1

    class Tree:
        def __init__(self):
            self.n_features_in_ = feature_count
            self.n_outputs_ = 1
            self.tree_ = TreeState()

    class Forest:
        def __init__(self):
            self.parameters = dict(parameters)
            self.n_features_in_ = feature_count
            self.n_outputs_ = 1
            self.estimators_ = [Tree() for _ in range(parameters["n_estimators"])]

        def get_params(self, *, deep):
            assert deep is False
            return dict(self.parameters)

        def fit(self, *args, **kwargs):
            raise AssertionError("restoration must not train")

        def predict(self, *args, **kwargs):
            raise AssertionError("restoration must not predict")

    state = SimpleNamespace(calls=calls, unknown=[], transform=lambda model: model)

    def audit(*, data):
        calls.append(("audit", data))
        return state.unknown

    def loads(data, *, trusted):
        assert trusted == []
        calls.append(("loads", data, trusted))
        return state.transform(Forest())

    backend = adapter._RestoreBackend(Forest, Tree, TreeState, audit, loads)

    def load_backend(spec):
        calls.append(("backend", spec.expected_skops_version))
        return backend

    state.load_backend = load_backend
    state.backend = backend
    return state


@pytest.fixture
def restoration_case(tmp_path, monkeypatch, request):
    archive_helpers = HELPERS["HELPERS"]["HELPERS"]
    original = archive_helpers["archive_case"].__wrapped__

    def zipped_archive_case(path, patch):
        archive, result, spec, calls = original(path, patch)

        def serialize(estimator, spec):
            calls.append(("serialize", estimator, spec.expected_skops_version))
            parameter = getattr(request, "param", None)
            return parameter["content"] if isinstance(parameter, dict) else _container()

        patch.setattr(archive, "_serialize_model", serialize)
        return archive, result, spec, calls

    monkeypatch.setitem(
        archive_helpers, "archive_case", SimpleNamespace(__wrapped__=zipped_archive_case)
    )
    handoff_request, case = HELPERS["handoff_case"].__wrapped__(tmp_path, monkeypatch, request)
    handoff = ml.compile_ml_random_forest_handoff(handoff_request, artifact_store=case[3])
    parameters = case[5].training_request.manifest.request.parameters
    features = handoff.registry_package.feature_schema.feature_columns
    fake = fake_backend(parameters, len(features))
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")
    monkeypatch.setattr(adapter, "_load_restore_backend", fake.load_backend)
    restore_request = ml.MlRandomForestRestorationRequest(
        contract_version="chem_compute_ml.random_forest_restoration.v1",
        request_id="restore.synthetic",
        handoff_receipt=handoff,
        trust_policy="skops_defaults_only",
        max_model_members=10,
        max_model_payload_bytes=100_000,
        max_schema_bytes=10_000,
        max_schema_depth=10,
        max_schema_nodes=100,
    )
    return restore_request, case, fake


@pytest.mark.parametrize("restoration_case", [None, "electrochemical"], indirect=True)
def test_original_handoff_to_restored_object_and_json_replay(restoration_case, tmp_path):
    request, case, fake = restoration_case
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    calls_before = len(case[4])
    probe = HELPERS["HELPERS"]["ReadProbe"](case[3])
    result = ml.restore_ml_random_forest(request, artifact_store=probe)
    assert len(probe.calls) == 3
    assert type(result.estimator) is fake.backend.forest_type
    assert [call[0] for call in fake.calls] == ["backend", "audit", "loads"]
    assert fake.calls[-1][2] == []
    receipt = result.receipt
    assert (
        receipt.model_artifact_ref
        == request.handoff_receipt.model_binding.actual_model_artifact_ref
    )
    assert (
        receipt.model_sha256 == request.handoff_receipt.registry_package.model_artifact.content_hash
    )
    assert (
        receipt.tree_count
        == request.handoff_receipt.registry_package.training_config.hyperparameters["n_estimators"]
    )
    assert receipt.feature_count == len(
        request.handoff_receipt.registry_package.feature_schema.feature_columns
    )
    assert receipt.model_execution_verified is False
    assert receipt.qualification_ceiling == "engineering_validation_only"
    # Downstream consumers receive an actual object with the original parameters,
    # rather than an opaque byte array or a claim that inference already ran.
    assert (
        result.estimator.get_params(deep=False)
        == case[5].training_request.manifest.request.parameters
    )
    restored_receipt = ml.MlRandomForestRestorationReceipt.model_validate_json(
        receipt.model_dump_json()
    )
    again = ml.replay_ml_random_forest_restoration(
        restored_receipt, artifact_store=LocalArtifactStoreAdapter(case[3].profile)
    )
    assert again.receipt == receipt
    assert again.estimator is not result.estimator
    assert case[4][calls_before:] == []
    assert before == {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    }


@pytest.mark.parametrize("unknown", [["custom.Untrusted"], ["builtins.eval"], (), None, True])
def test_discovered_unknown_types_are_never_automatically_trusted(restoration_case, unknown):
    request, case, fake = restoration_case
    fake.unknown = unknown
    with pytest.raises(ValueError, match="non-default trusted types"):
        ml.restore_ml_random_forest(request, artifact_store=case[3])
    assert [call[0] for call in fake.calls] == ["backend", "audit"]


@pytest.mark.parametrize("policy,unknown,allowed", [
    ("skops_defaults_only", ["sklearn.tree._tree.Tree"], False),
    ("skops_trusted_local_random_forest_v1", ["sklearn.tree._tree.Tree"], True),
    ("skops_trusted_local_random_forest_v1", [], True),
    ("skops_trusted_local_random_forest_v1", ["sklearn.tree._tree.Tree", "custom.Untrusted"], False),
])
def test_local_forest_policy_trusts_only_explicit_builtin_tree(
    restoration_case, monkeypatch, policy, unknown, allowed
):
    request, case, fake = restoration_case
    request = request.model_copy(update={"trust_policy": policy})
    fake.unknown = unknown
    observed = []
    original_loads = fake.backend.loads

    def loads(data, *, trusted):
        observed.append(trusted)
        return original_loads(data, trusted=[])

    from dataclasses import replace

    backend = replace(fake.backend, loads=loads)
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")
    monkeypatch.setattr(adapter, "_load_restore_backend", lambda spec: backend)
    if allowed:
        result = ml.restore_ml_random_forest(request, artifact_store=case[3])
        assert observed == [["sklearn.tree._tree.Tree"]]
        assert result.receipt.request.trust_policy == policy
        assert result.receipt.model_execution_verified is False
    else:
        with pytest.raises(ValueError, match="non-default trusted types"):
            ml.restore_ml_random_forest(request, artifact_store=case[3])
        assert not observed


@pytest.mark.parametrize(
    "field",
    [
        "max_model_members",
        "max_model_payload_bytes",
        "max_schema_bytes",
        "max_schema_depth",
        "max_schema_nodes",
    ],
)
@pytest.mark.parametrize("value", [True, 0, -1, 1.5])
def test_invalid_budget_types_fail_before_port_or_loader(restoration_case, field, value):
    request, case, fake = restoration_case
    probe = HELPERS["HELPERS"]["ReadProbe"](case[3])
    with (
        pytest.warns(UserWarning, match="Pydantic serializer warnings")
        if isinstance(value, float)
        else nullcontext(),
        pytest.raises(ValueError),
    ):
        ml.restore_ml_random_forest(request.model_copy(update={field: value}), artifact_store=probe)
    assert probe.calls == []
    assert fake.calls == []


@pytest.mark.parametrize(
    "field",
    [
        "max_model_members",
        "max_model_payload_bytes",
        "max_schema_bytes",
        "max_schema_depth",
        "max_schema_nodes",
    ],
)
def test_tighter_container_budgets_prevent_backend_import(restoration_case, field):
    request, case, fake = restoration_case
    with pytest.raises(ValueError, match="budget"):
        ml.restore_ml_random_forest(request.model_copy(update={field: 1}), artifact_store=case[3])
    assert fake.calls == []


def test_exact_container_budgets_are_accepted(restoration_case):
    request, case, fake = restoration_case
    with ZipFile(io.BytesIO(_container())) as archive:
        size = sum(member.file_size for member in archive.infolist())
        schema_size = archive.getinfo("schema.json").file_size
    result = ml.restore_ml_random_forest(
        request.model_copy(
            update={
                "max_model_members": 2,
                "max_model_payload_bytes": size,
                "max_schema_bytes": schema_size,
                "max_schema_depth": 2,
                "max_schema_nodes": 3,
            }
        ),
        artifact_store=case[3],
    )
    assert type(result.estimator) is fake.backend.forest_type


@pytest.mark.parametrize(
    "restoration_case",
    [
        {"content": b"plain bytes"},
        {"content": _container(compression=ZIP_DEFLATED)},
        {"content": _container(members=[("../fixture.npy", b"x")])},
        {"content": _container(members=[("/fixture.npy", b"x")])},
        {"content": _container(members=[("folder/", b"")])},
        {"content": _container(members=[("folder\\fixture.npy", b"x")])},
        {"content": _container(schema={"_skops_version": "other"})},
        {"content": _container(schema=[])},
        {"content": _container(schema_bytes=b'{"_skops_version":"0.16.0","x":1,"x":2}')},
        {"content": _container(schema_bytes=b'{"_skops_version":"0.16.0","x":NaN}')},
        {"content": _container(schema_bytes=b'{"_skops_version":"0.16.0","x":1e999}')},
        {
            "content": _container(
                schema_bytes=b'{"_skops_version":"0.16.0","x":['
                + b"[" * 20
                + b"0"
                + b"]" * 20
                + b"]}"
            )
        },
    ],
    indirect=True,
)
def test_rehashed_invalid_original_container_never_reaches_loader(restoration_case):
    # The malformed bytes are genuinely bound by the original archive, model,
    # evaluation and handoff. Hash equality alone must not permit loading them.
    request, case, fake = restoration_case
    with pytest.raises(ValueError):
        ml.restore_ml_random_forest(request, artifact_store=case[3])
    assert fake.calls == []


@pytest.mark.parametrize("change", ["duplicate", "missing_schema", "encrypted", "crc"])
def test_zip_invariants_precede_backend(restoration_case, change):
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")
    request, case, fake = restoration_case
    content = _container()
    if change == "duplicate":
        stream = io.BytesIO(content)
        with pytest.warns(UserWarning, match="Duplicate name"), ZipFile(stream, "a") as archive:
            archive.writestr("schema.json", "{}")
        content = stream.getvalue()
    elif change == "missing_schema":
        stream = io.BytesIO()
        with ZipFile(stream, "w") as archive:
            archive.writestr("other.json", "{}")
        content = stream.getvalue()
    elif change == "encrypted":
        raw = bytearray(content)
        offset = raw.index(b"PK\x01\x02")
        raw[offset + 8] |= 1
        content = bytes(raw)
    else:
        content = content.replace(b'"protocol": 2', b'"protocol": 3')
    with pytest.raises(ValueError):
        adapter._check_model_container(content, request, case[5])
    assert fake.calls == []


@pytest.mark.parametrize(
    "change",
    [
        "wrong_type",
        "subclass",
        "parameters",
        "bool_parameter",
        "feature_count",
        "bool_feature_count",
        "outputs",
        "trees",
        "duplicate_trees",
        "tree_type",
        "tree_state_type",
        "tree_features",
        "tree_outputs",
        "state_features",
        "state_outputs",
        "nodes",
        "bool_nodes",
    ],
)
def test_loaded_object_must_match_original_model_contract(restoration_case, change):
    request, case, fake = restoration_case

    def mutate(model):
        if change == "wrong_type":
            return object()
        if change == "subclass":
            return type("Subclass", (fake.backend.forest_type,), {})()
        if change == "parameters":
            model.parameters["random_state"] += 1
        elif change == "bool_parameter":
            model.parameters["n_estimators"] = True
        elif change == "feature_count":
            model.n_features_in_ = 100
        elif change == "bool_feature_count":
            model.n_features_in_ = True
        elif change == "outputs":
            model.n_outputs_ = 2
        elif change == "trees":
            model.estimators_ = []
        elif change == "duplicate_trees":
            model.estimators_ = [model.estimators_[0]] * len(model.estimators_)
        elif change == "tree_type":
            model.estimators_[0] = object()
        elif change == "tree_state_type":
            model.estimators_[0].tree_ = object()
        elif change == "tree_features":
            model.estimators_[0].n_features_in_ = 100
        elif change == "tree_outputs":
            model.estimators_[0].n_outputs_ = 2
        elif change == "state_features":
            model.estimators_[0].tree_.n_features = 100
        elif change == "state_outputs":
            model.estimators_[0].tree_.n_outputs = 2
        elif change == "nodes":
            model.estimators_[0].tree_.node_count = 0
        elif change == "bool_nodes":
            model.estimators_[0].tree_.node_count = True
        return model

    fake.transform = mutate
    with pytest.raises(ValueError):
        ml.restore_ml_random_forest(request, artifact_store=case[3])
    assert [call[0] for call in fake.calls] == ["backend", "audit", "loads"]


@pytest.mark.parametrize("phase", ["backend", "audit", "loads"])
def test_backend_failure_has_no_retry_or_fallback(restoration_case, monkeypatch, phase):
    request, case, fake = restoration_case
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")

    def fail(*args, **kwargs):
        fake.calls.append(("failure", phase))
        raise RuntimeError("synthetic loader failure")

    backend = fake.backend
    if phase == "backend":
        monkeypatch.setattr(adapter, "_load_restore_backend", fail)
    else:
        changed = adapter._RestoreBackend(
            backend.forest_type,
            backend.tree_type,
            backend.tree_state_type,
            fail if phase == "audit" else backend.get_untrusted_types,
            fail if phase == "loads" else backend.loads,
        )
        monkeypatch.setattr(adapter, "_load_restore_backend", lambda spec: changed)
    with pytest.raises(RuntimeError, match="synthetic loader failure"):
        ml.restore_ml_random_forest(request, artifact_store=case[3])
    assert sum(call[0] == "failure" for call in fake.calls) == 1


@pytest.mark.parametrize("target", ["source", "model", "prediction"])
def test_source_and_artifact_drift_prevent_any_loader_call(restoration_case, target):
    request, case, fake = restoration_case
    evaluation = request.handoff_receipt.request.validation_receipt.evaluation
    if target == "source":
        path = Path(evaluation.request.dataset_snapshot.source_hashes[0].source_path)
    else:
        artifact = (
            evaluation.request.model_artifact
            if target == "model"
            else evaluation.request.prediction_artifact
        )
        path = Path(artifact.uri.removeprefix("file://"))
    before = path.read_bytes()
    path.write_bytes(b"synthetic drift")
    try:
        with pytest.raises((ValueError, OSError, ArtifactStoreIntegrityError)):
            ml.restore_ml_random_forest(request, artifact_store=case[3])
    finally:
        path.write_bytes(before)
    assert fake.calls == []
    assert (
        ml.restore_ml_random_forest(
            request, artifact_store=case[3]
        ).receipt.model_execution_verified
        is False
    )


@pytest.mark.parametrize(
    "path,value",
    [
        (("model_sha256",), "0" * 64),
        (("model_artifact_ref",), "other"),
        (("tree_count",), 100),
        (("feature_count",), 100),
        (("sklearn_version",), "other"),
        (("skops_version",), "other"),
        (("model_execution_verified",), True),
        (("qualification_ceiling",), "production"),
        (("request", "handoff_receipt", "model_binding", "actual_model_artifact_ref"), "other"),
        (
            (
                "request",
                "handoff_receipt",
                "registry_package",
                "metric_references",
                0,
                "observed_value",
            ),
            True,
        ),
    ],
)
def test_rehashed_restoration_receipt_cannot_substitute_another_result(
    restoration_case, path, value
):
    request, case, _ = restoration_case
    receipt = ml.restore_ml_random_forest(request, artifact_store=case[3]).receipt
    receipt = HELPERS["_edit"](receipt, path, value)
    payload = receipt.model_dump(mode="json", exclude={"receipt_sha256"})
    digest = sha256(
        json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False
        ).encode("ascii")
    ).hexdigest()
    with pytest.raises(ValueError):
        ml.replay_ml_random_forest_restoration(
            receipt.model_copy(update={"receipt_sha256": digest}), artifact_store=case[3]
        )


def test_original_readonly_handoff_does_not_restore_a_model(restoration_case, monkeypatch):
    request, case, _ = restoration_case
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")
    monkeypatch.setattr(
        adapter, "_load_restore_backend", lambda spec: pytest.fail("readonly call loaded a model")
    )
    assert (
        ml.validate_ml_random_forest_handoff_receipt(
            request.handoff_receipt, artifact_store=case[3]
        )
        == request.handoff_receipt
    )


def test_lazy_backend_uses_exact_pinned_versions_and_official_calls(restoration_case, monkeypatch):
    _, case, fake = restoration_case
    adapter = importlib.import_module("chem_compute_ml.random_forest_restore")
    # Exercise the actual lazy adapter function with fake modules only.
    original = runpy.run_path(str(Path(adapter.__file__)))["_load_restore_backend"]
    expected_version = case[5].training_request.expected_sklearn_version
    original.__globals__["version"] = lambda package: "0.16.0"
    original.__globals__["_load_random_forest"] = lambda version: (
        fake.backend.forest_type
        if version == expected_version
        else pytest.fail("sklearn version drift")
    )
    modules = {
        name: ModuleType(name)
        for name in ["sklearn", "sklearn.tree", "sklearn.tree._tree", "skops", "skops.io"]
    }
    modules["sklearn.tree"].DecisionTreeRegressor = fake.backend.tree_type
    modules["sklearn.tree._tree"].Tree = fake.backend.tree_state_type
    modules["skops.io"].get_untrusted_types = fake.backend.get_untrusted_types
    modules["skops.io"].loads = fake.backend.loads
    for name, module in modules.items():
        monkeypatch.setitem(sys.modules, name, module)
    loaded = original(case[5])
    assert all(
        getattr(loaded, name) is getattr(fake.backend, name)
        for name in fake.backend.__dataclass_fields__
    )
    assert fake.calls == []
    original.__globals__["version"] = lambda package: "0.16.1"
    with pytest.raises(ValueError, match="skops version mismatch"):
        original(case[5])


def test_backend_compatibility_warning_is_not_accepted(restoration_case):
    request, case, fake = restoration_case

    def warn(model):
        warnings.warn("synthetic incompatible estimator version", UserWarning, stacklevel=2)
        return model

    fake.transform = warn
    with pytest.raises(UserWarning, match="incompatible estimator version"):
        ml.restore_ml_random_forest(request, artifact_store=case[3])


@pytest.mark.parametrize(
    "update",
    [
        {"trust_policy": "trust_discovered_types"},
        {"request_id": ""},
        {"request_id": " untrimmed"},
        {"max_model_members": 100_001},
        {"max_model_payload_bytes": 32_000_001},
        {"max_schema_bytes": 8_000_001},
        {"max_schema_depth": 129},
        {"max_schema_nodes": 1_000_001},
    ],
)
def test_request_policy_and_upper_limits_precede_reads(restoration_case, update):
    request, case, fake = restoration_case
    probe = HELPERS["HELPERS"]["ReadProbe"](case[3])
    with pytest.raises(ValueError):
        ml.restore_ml_random_forest(request.model_copy(update=update), artifact_store=probe)
    assert fake.calls == probe.calls == []


@pytest.mark.parametrize("role", ["ml_training_archive", "model", "raw_output"])
def test_failed_original_read_does_not_call_backend_or_retry(restoration_case, role):
    request, case, fake = restoration_case
    probe = HELPERS["HELPERS"]["ReadProbe"](
        case[3], role=role, failure=OSError("fixture read failed")
    )
    with pytest.raises(OSError, match="fixture read failed"):
        ml.restore_ml_random_forest(request, artifact_store=probe)
    assert len(probe.calls) == {"ml_training_archive": 1, "model": 2, "raw_output": 3}[role]
    assert fake.calls == []


def test_new_process_explicitly_restores_with_fake_backend_only(restoration_case, tmp_path):
    request, case, _ = restoration_case
    result = ml.restore_ml_random_forest(request, artifact_store=case[3])
    path = tmp_path / "restore.json"
    path.write_text(result.receipt.model_dump_json())
    script = tmp_path / "restore_replay.py"
    script.write_text("""
import importlib, importlib.abc, runpy, sys
from pathlib import Path
class RejectModelImports(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'skops', 'sklearn'}: raise AssertionError('real model library forbidden')
sys.meta_path.insert(0, RejectModelImports())
import chem_compute_ml as ml
from chem_compute_ops import LocalArtifactStoreAdapter
helpers = runpy.run_path(sys.argv[2])
receipt = ml.MlRandomForestRestorationReceipt.model_validate_json(Path(sys.argv[1]).read_bytes())
package = receipt.request.handoff_receipt.registry_package
fake = helpers['fake_backend'](package.training_config.hyperparameters, receipt.feature_count)
adapter = importlib.import_module('chem_compute_ml.random_forest_restore')
adapter._load_restore_backend = fake.load_backend
profile = receipt.request.handoff_receipt.request.validation_receipt.request.archive_request.profile
result = ml.replay_ml_random_forest_restoration(receipt, artifact_store=LocalArtifactStoreAdapter(profile))
assert result.receipt == receipt
assert type(result.estimator) is fake.backend.forest_type
assert [c[0] for c in fake.calls] == ['backend', 'audit', 'loads']
print(result.receipt.receipt_sha256)
""")
    result_process = subprocess.run(
        [sys.executable, str(script), str(path), str(Path(__file__).resolve())],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result_process.returncode == 0, result_process.stderr
    assert result_process.stdout.strip() == result.receipt.receipt_sha256
