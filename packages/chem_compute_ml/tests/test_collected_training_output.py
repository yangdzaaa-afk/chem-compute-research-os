"""Collected fake training output uses the original engine; no model execution."""

from __future__ import annotations

import json
import os
import runpy
import subprocess
import sys
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import (
    ArtifactBundle,
    RunnerArtifactCollectionResult,
    RunnerQueueState,
    RunnerQueueStatus,
)
from chem_compute_ml.plugin import MlEngine

import chem_compute_ml as ml

HELPERS = runpy.run_path(str(Path(__file__).with_name("test_random_forest_validation.py")))


@pytest.fixture
def collected_case(tmp_path, monkeypatch, request):
    return HELPERS["validation_case"].__wrapped__(tmp_path, monkeypatch, request)


def _bundle(case):
    archive, _, _, store, _, spec = case
    return ArtifactBundle(
        run_id=spec.training_run_id, artifacts=[store.read(archive).artifact_receipt]
    )


@pytest.mark.parametrize("collected_case", [None, "electrochemical"], indirect=True)
def test_engine_collect_parse_analyze_recomputes_archived_validation(collected_case):
    case = collected_case
    calls = list(case[4])
    bundle = _bundle(case)
    engine = MlEngine()
    # The original collection delegation, with a recording port and no runner.
    seen = []
    collected = RunnerArtifactCollectionResult(
        request_id="synthetic.collect",
        artifact_bundle=bundle,
        queue_status=RunnerQueueStatus(run_id=bundle.run_id, state=RunnerQueueState.COMPLETED),
    )
    runner = SimpleNamespace(collect_artifacts=lambda request: (seen.append(request), collected)[1])
    marker = object()
    assert engine.collect(marker, runner) is collected
    assert seen == [marker]
    parsed = engine.parse(collected.artifact_bundle)
    assert parsed.parser_id == "ml.collected_training.v1"
    assert parsed.task_id == case[5].producer_ref
    assert parsed.artifact_refs == [bundle.artifacts[0].artifact_id]
    summary = parsed.data["training_archives"][0]
    assert summary["metrics"]["mae"] == summary["metrics"]["rmse"]
    preparation = case[5].training_request.manifest.request.training_preparation
    snapshot = preparation.input_preview.dataset_snapshot
    evaluation = ml.evaluate_ml_random_forest_validation(
        HELPERS["_evaluation_request"](case), artifact_store=case[3]
    ).evaluation
    assert summary["metrics"] == evaluation.metric_results
    assert summary["dataset_ref"] == snapshot.dataset_id
    assert summary["group_columns"] == list(snapshot.group_columns)
    assert summary["source_refs"] == list(
        dict.fromkeys((*snapshot.source_refs, bundle.artifacts[0].artifact_id))
    )
    assert summary["planned_model_ref"] == preparation.model_output_contract.model_artifact_ref
    assert summary["planned_model_ref"] != evaluation.request.model_artifact.artifact_id
    assert summary["metric_origin"] == "recomputed_archived_validation_predictions"
    assert summary["split_name"] == "validation"
    analysis = engine.analyze(parsed)
    assert analysis.summary["training_archives"] == [summary]
    assert analysis.summary["analysis_scope"] == "collected_training_validation"
    assert analysis.summary["independent_evaluation_verified"] is False
    assert analysis.summary["scientifically_qualified"] is False
    restored = type(bundle).model_validate_json(bundle.model_dump_json())
    assert engine.parse(restored) == parsed
    assert case[4] == calls
    json.dumps(analysis.model_dump(mode="json"), allow_nan=False)


def _replacement(tmp_path, artifact, raw, name="replacement.json"):
    path = tmp_path / name
    path.write_bytes(raw)
    return artifact.model_copy(
        update={"uri": path.as_uri(), "sha256": sha256(raw).hexdigest(), "byte_size": len(raw)}
    )


def _bytes(artifact):
    from chem_compute_core.local_engine_files import local_reference_path

    return local_reference_path(artifact.uri).read_bytes()


@pytest.mark.parametrize(
    "field,value",
    [
        ("role", "raw_output"),
        ("media_type", "application/json"),
        ("producing_run_id", None),
        ("producing_run_id", "run.other"),
        ("producer_ref", None),
        ("producer_ref", "task.other"),
        ("producer_ref", " "),
        ("artifact_id", " "),
    ],
)
def test_collection_metadata_cannot_rebind_original_archive(collected_case, field, value):
    bundle = _bundle(collected_case)
    bundle.artifacts[0] = bundle.artifacts[0].model_copy(update={field: value})
    with pytest.raises(ValueError):
        MlEngine().parse(bundle)


@pytest.mark.parametrize("change", ["run", "empty_run", "duplicate", "different_archive"])
def test_collection_bundle_identity_is_unambiguous(collected_case, change):
    bundle = _bundle(collected_case)
    if change == "run":
        bundle.run_id = "run.other"
    elif change == "empty_run":
        bundle.run_id = " "
    elif change == "duplicate":
        bundle.artifacts.append(bundle.artifacts[0])
    else:
        bundle.artifacts.append(
            bundle.artifacts[0].model_copy(update={"artifact_id": "archive.other"})
        )
    with pytest.raises(ValueError):
        MlEngine().parse(bundle)


@pytest.mark.parametrize(
    "change",
    [
        "model_hash",
        "row_hash",
        "row_count",
        "version",
        "attestation",
        "extra_metrics",
        "matrix_hash",
        "group_columns",
        "byte_limit",
        "row_limit",
        "nonfinite",
        "duplicate_json",
        "noncanonical",
        "unknown_metric",
    ],
)
def test_rehashed_archive_changes_still_fail_source_or_contract_checks(
    collected_case, tmp_path, change
):
    bundle = _bundle(collected_case)
    original = _bytes(bundle.artifacts[0])
    payload = json.loads(original)
    manifest = payload["spec"]["training_request"]["manifest"]
    if change == "model_hash":
        payload["model_sha256"] = "0" * 64
    elif change == "row_hash":
        payload["validation_rows"][0]["row_sha256"] = "0" * 64
    elif change == "row_count":
        payload["validation_rows"] *= 2
    elif change == "version":
        payload["contract_version"] = "other.v1"
    elif change == "attestation":
        payload["model_execution_verified"] = True
    elif change == "extra_metrics":
        payload["metrics"] = {"mae": 0.0}
    elif change == "matrix_hash":
        manifest["training_data_sha256"] = "0" * 64
    elif change == "group_columns":
        manifest["request"]["training_preparation"]["input_preview"]["dataset_snapshot"][
            "group_columns"
        ] = []
    elif change == "byte_limit":
        payload["spec"]["max_archive_bytes"] = 1
    elif change == "row_limit":
        manifest["request"]["data_limits"]["max_rows"] = 1
    elif change == "nonfinite":
        payload["validation_rows"][0]["prediction"] = float("nan")
    elif change == "unknown_metric":
        manifest["request"]["training_preparation"]["metrics"] = ["accuracy"]
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    if change == "duplicate_json":
        raw = b'{"model_execution_verified":false,' + original[1:]
    if change == "noncanonical":
        raw = original + b"\n"
    bundle.artifacts[0] = _replacement(tmp_path, bundle.artifacts[0], raw)
    with pytest.raises(ValueError):
        MlEngine().parse(bundle)


@pytest.mark.parametrize("change", ["bytes", "dataset", "missing_dataset", "missing_archive"])
def test_saved_bundle_rereads_actual_archive_and_frozen_sources(collected_case, change):
    from chem_compute_core.local_engine_files import local_reference_path

    bundle = _bundle(collected_case)
    parsed = MlEngine().parse(bundle)
    restored = ArtifactBundle.model_validate_json(bundle.model_dump_json())
    path = local_reference_path(bundle.artifacts[0].uri)
    if change in {"dataset", "missing_dataset"}:
        snapshot = collected_case[
            5
        ].training_request.manifest.request.training_preparation.input_preview.dataset_snapshot
        path = Path(snapshot.source_hashes[0].source_path)
    if change.startswith("missing"):
        path.unlink()
    else:
        path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises((ValueError, OSError)):
        MlEngine().parse(restored)
    assert parsed.data["training_archives"][0]["model_execution_verified"] is False


def test_archive_budget_is_checked_before_hash_read(collected_case, monkeypatch):
    import chem_compute_ml.collected_training as adapter

    bundle = _bundle(collected_case)
    bundle.artifacts[0] = bundle.artifacts[0].model_copy(update={"byte_size": 64_000_001})

    def fail(*args):
        raise AssertionError("oversize file must not be read")

    monkeypatch.setattr(adapter, "verify_artifact_file", fail)
    with pytest.raises(ValueError, match="byte_budget"):
        MlEngine().parse(bundle)


@pytest.mark.parametrize("identity", ["same", "run", "producer", "duplicate"])
def test_reported_metrics_stay_separate_and_cannot_replace_recomputed_values(
    collected_case, tmp_path, identity
):
    bundle = _bundle(collected_case)
    artifact = _replacement(tmp_path, bundle.artifacts[0], b'{"metrics":{"mae":999.0}}')
    artifact = artifact.model_copy(
        update={"artifact_id": "reported", "role": "raw_output", "media_type": "application/json"}
    )
    if identity == "run":
        artifact = artifact.model_copy(update={"producing_run_id": "run.other"})
    if identity == "producer":
        artifact = artifact.model_copy(update={"producer_ref": "task.other"})
    if identity == "duplicate":
        artifact = artifact.model_copy(update={"artifact_id": bundle.artifacts[0].artifact_id})
    bundle.artifacts.append(artifact)
    if identity != "same":
        with pytest.raises(ValueError):
            MlEngine().parse(bundle)
        return
    parsed = MlEngine().parse(bundle)
    assert parsed.data["files"][0]["metrics"] == {"mae": 999.0}
    assert parsed.data["training_archives"][0]["metrics"] == {"mae": 0.25, "rmse": 0.25}
    assert parsed.artifact_refs == [bundle.artifacts[0].artifact_id, "reported"]


def test_role_and_media_recognize_archive_with_non_json_filename_without_writes(
    collected_case, tmp_path
):
    bundle = _bundle(collected_case)
    bundle.artifacts[0] = _replacement(
        tmp_path, bundle.artifacts[0], _bytes(bundle.artifacts[0]), "中文 # %23.archive"
    )
    before = {p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()}
    assert MlEngine().parse(bundle).data["training_archives"][0]["metrics"]["mae"] == 0.25
    assert {
        p: (p.read_bytes(), p.stat().st_mtime_ns) for p in tmp_path.rglob("*") if p.is_file()
    } == before


@pytest.mark.parametrize("collected_case", [None, "electrochemical"], indirect=True)
def test_new_source_process_recovers_bundle_without_model_dependencies(collected_case, tmp_path):
    bundle = _bundle(collected_case)
    expected = MlEngine().parse(bundle).model_dump(mode="json")
    path = tmp_path / "bundle.json"
    path.write_text(bundle.model_dump_json())
    script = tmp_path / "read_collected.py"
    script.write_text("""
import importlib.abc, json, sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'sklearn', 'skops'}: raise AssertionError('model dependency forbidden')
sys.meta_path.insert(0, NoModels())
from chem_compute_core.contracts import ArtifactBundle
from chem_compute_ml.plugin import MlEngine
bundle = ArtifactBundle.model_validate_json(Path(sys.argv[1]).read_bytes())
parsed = MlEngine().parse(bundle)
assert MlEngine().analyze(parsed).summary['scientifically_qualified'] is False
print(json.dumps(parsed.model_dump(mode='json'), sort_keys=True))
""")
    result = subprocess.run(
        [sys.executable, str(script), str(path)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == expected


def test_collection_count_budget_precedes_archive_read(collected_case, monkeypatch):
    import chem_compute_ml.collected_training as adapter

    bundle = _bundle(collected_case)
    bundle.artifacts *= 129

    def fail(*args):
        raise AssertionError("over budget must not be read")

    monkeypatch.setattr(adapter, "verify_artifact_file", fail)
    with pytest.raises(ValueError, match="artifact_count_exceeds_128"):
        MlEngine().parse(bundle)


def test_archive_change_between_verification_and_parse_is_rejected(collected_case, monkeypatch):
    import chem_compute_ml.collected_training as adapter

    bundle = _bundle(collected_case)
    original = _bytes(bundle.artifacts[0])
    monkeypatch.setattr(adapter, "_bounded_read", lambda *args: original + b" ")
    with pytest.raises(ValueError, match="changed_before_parsing"):
        MlEngine().parse(bundle)


def test_opaque_collected_model_is_verified_without_loading(collected_case):
    from chem_compute_core.local_engine_files import local_reference_path

    bundle = _bundle(collected_case)
    model = collected_case[3].read(collected_case[1]).artifact_receipt
    bundle.artifacts.append(model)
    parsed = MlEngine().parse(bundle)
    assert parsed.artifact_refs == [bundle.artifacts[0].artifact_id]
    assert parsed.data["files"] == []
    local_reference_path(model.uri).write_bytes(b"changed synthetic model")
    with pytest.raises(ValueError, match="artifact_"):
        MlEngine().parse(bundle)
