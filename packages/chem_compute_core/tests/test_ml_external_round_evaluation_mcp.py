"""Fixed next rounds read external opaque artifacts under current caller scope."""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_ml_artifact_uri_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_external_queue_mcp import _files
from test_ml_round_evaluation_mcp import TOOL, _arguments, _rewrite
from test_ml_round_preparation_mcp import round_preparation_case


@pytest.fixture
def external_round(tmp_path, monkeypatch, request):
    mode, spelling = getattr(request, "param", ("assist", "path"))
    project = tmp_path / "project"
    project.mkdir()
    prepared = round_preparation_case.__wrapped__(project)
    prepared["training_spec"].update(
        metrics=["mae", "rmse"],
        metric_directions={"mae": "lower_is_better"},
        benchmark_metric_targets={"mae": 0.25},
    )
    arguments, prediction, preparation = _arguments(project, prepared, mode)
    local = copy.deepcopy(arguments)
    evidence = tmp_path / "evidence"
    root = evidence / "attempt" / "artifact dir"
    root.mkdir(parents=True)
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    for name in ("model_artifact", "prediction_artifact"):
        artifact = arguments["prediction_spec"][name]
        source = Path(artifact["uri"])
        target = root / source.name
        target.write_bytes(source.read_bytes())
        artifact["uri"] = target.as_uri() if spelling == "uri" else str(target)
    arguments["artifact_read_root"] = str(root)
    return SimpleNamespace(
        project=project,
        root=root,
        evidence=evidence,
        base=tmp_path,
        mode=mode,
        arguments=arguments,
        local=local,
        prediction=prediction,
        preparation=preparation,
    )


def _evaluate(case, arguments=None):
    return _call(case.project, TOOL, case.arguments if arguments is None else arguments, case.mode)


def _no_domain_reads(monkeypatch):
    from servers import (
        ml_collected_feedback,
        ml_feedback,
        ml_round_evaluation,
        ml_round_preparation,
    )

    def fail(*a, **kw):
        pytest.fail("domain or queue content read before every path was admitted")

    monkeypatch.setattr(ml_collected_feedback, "validate_ml_dataset_update_receipt", fail)
    monkeypatch.setattr(ml_collected_feedback, "_validate_collected_reactions", fail)
    monkeypatch.setattr(ml_feedback, "read_sqlite_queue_tasks", fail)
    monkeypatch.setattr(ml_round_preparation, "prepare_ml_input_object_preview", fail)
    monkeypatch.setattr(ml_round_evaluation, "evaluate_ml_prediction_artifact", fail)


@pytest.mark.parametrize(
    "external_round",
    [(mode, spelling) for mode in ("assist", "reproducible") for spelling in ("path", "uri")],
    indirect=True,
)
def test_external_next_round_evaluates_ranks_and_restores(external_round, monkeypatch):
    import test_ml_round_evaluation_mcp as original
    from test_ml_round_evaluation_mcp import _rank

    case = external_round
    before = _files(case.base)
    result = _evaluate(case)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert value["artifact_read_root"] == str(case.root)
    assert value["round_preparation"] == case.preparation
    assert value["receipt"]["metric_results"]["mae"] == pytest.approx(0.1)
    snapshot = value["receipt"]["request"]["dataset_snapshot"]
    assert snapshot["group_columns"]
    assert value["preview"]["group_columns"] == snapshot["group_columns"]
    assert value["evaluation_sha256"] == sha(
        {
            key: value[key]
            for key in (
                "artifact_read_root",
                "round_preparation",
                "receipt",
                "evaluation_request",
                "preview",
            )
        }
    )
    assert _evaluate(case, value["replay_request"])["result"] == value
    direct = _call(
        case.project,
        "ml_train_evaluate_predictions",
        {"request": value["receipt"]["request"], "artifact_read_root": str(case.root)},
        case.mode,
    )
    assert direct["result"]["receipt"] == value["receipt"]
    assert not value["model_execution_verified"] and not value["training_executed"]
    assert not value["queue_mutation_performed"] and not value["runner_dispatch_permitted"]
    assert before == _files(case.base)

    # The original downstream scenario still creates its synthetic candidate
    # fixture; only the three existing read-only calls receive caller scope.
    def scoped(project, tool, arguments, mode="assist"):
        return _call(project, tool, {**arguments, "artifact_read_root": str(case.root)}, mode)

    monkeypatch.setattr(original, "_call", scoped)
    _rank(case.project, value, case.mode)


def test_project_missing_and_null_preserve_complete_original_result(external_round):
    case = external_round
    first = _evaluate(case, case.local)
    second = _evaluate(case, {**case.local, "artifact_read_root": None})
    assert first["result_status"] == "ok", first
    assert second["result"] == first["result"]
    assert "artifact_read_root" not in first["result"]
    assert "artifact_read_root" not in first["result"]["replay_request"]


def test_scope_is_canonical_and_bound_to_evaluation_replay(external_round):
    case = external_round
    first = _evaluate(case)
    assert first["result_status"] == "ok", first
    value = first["result"]
    replay = copy.deepcopy(value["replay_request"])
    replay["artifact_read_root"] += "/."
    assert _evaluate(case, replay)["result"] == value
    replay["artifact_read_root"] = str(case.root.parent)
    rejected = _evaluate(case, replay)
    assert rejected["result_status"] == "blocked", rejected
    replay.pop("expected_evaluation_sha256")
    changed = _evaluate(case, replay)
    assert changed["result_status"] == "ok", changed
    assert changed["result"]["receipt"] == value["receipt"]
    assert changed["result"]["evaluation_sha256"] != value["evaluation_sha256"]


@pytest.mark.parametrize(
    "change",
    [
        "missing",
        "null",
        "relative",
        "parent",
        "symlink",
        "file",
        "source_tree",
        "outside_evidence",
        "missing_environment",
    ],
)
def test_current_scope_required_before_domain_reads(external_round, monkeypatch, change):
    case = external_round
    raw = copy.deepcopy(case.arguments)
    if change == "missing":
        raw.pop("artifact_read_root")
    elif change == "null":
        raw["artifact_read_root"] = None
    elif change == "relative":
        raw["artifact_read_root"] = "relative"
    elif change == "parent":
        raw["artifact_read_root"] += "/../artifact dir"
    elif change == "source_tree":
        raw["artifact_read_root"] = str(Path(__file__).resolve().parents[3])
    elif change == "missing_environment":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    else:
        path = case.evidence / "invalid"
        if change == "symlink":
            path.symlink_to(case.root, target_is_directory=True)
        elif change == "file":
            path.write_bytes(b"scope is not a file")
        else:
            path = case.base / "outside"
            path.mkdir()
        raw["artifact_read_root"] = str(path)
    _no_domain_reads(monkeypatch)
    before = _files(case.base)
    rejected = _evaluate(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["readback_attempted"] is False
    assert "receipt" not in rejected["result"] and before == _files(case.base)


@pytest.mark.parametrize(
    "target",
    [
        "model",
        "prediction",
        "base",
        "updated",
        "state",
        "queue",
        "sidecar",
        "model_symlink",
        "prediction_query",
        "prediction_fragment",
        "prediction_parent",
    ],
)
def test_external_scope_does_not_admit_other_sources(external_round, monkeypatch, target):
    case = external_round
    raw = copy.deepcopy(case.arguments)
    feedback = raw["preparation_request"]["feedback_request"]
    outside = case.evidence / "outside"
    outside.write_bytes(b"not admitted")
    if target in {"model", "prediction"}:
        raw["prediction_spec"][target + "_artifact"]["uri"] = str(outside)
    elif target in {"base", "updated"}:
        feedback["dataset_update"][target + "_snapshot"]["source_hashes"][0]["source_path"] = str(
            case.root / "dataset.csv"
        )
    elif target == "state":
        feedback["collected_reactions"][0]["energy_receipts"][0]["request"]["output_directory"] = (
            str(case.root)
        )
    elif target == "queue":
        feedback["queue_database_path"] = str(case.root / "queue.db")
    elif target == "sidecar":
        Path(feedback["queue_database_path"] + "-wal").symlink_to(outside)
    elif target == "model_symlink":
        link = case.root / "alias"
        link.symlink_to(Path(raw["prediction_spec"]["model_artifact"]["uri"]))
        raw["prediction_spec"]["model_artifact"]["uri"] = str(link)
    else:
        artifact = raw["prediction_spec"]["prediction_artifact"]
        path = Path(artifact["uri"])
        artifact["uri"] = (
            str(path.parent / ".." / path.parent.name / path.name)
            if target == "prediction_parent"
            else path.as_uri() + ("?scope=x" if target == "prediction_query" else "#fragment")
        )
    _no_domain_reads(monkeypatch)
    before = _files(case.base)
    rejected = _evaluate(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["readback_attempted"] is False
    assert before == _files(case.base)


@pytest.mark.parametrize(
    "change",
    [
        "model_bytes",
        "prediction_bytes",
        "source_output",
        "queue_state",
        "groups",
        "budget",
        "source_ref",
        "hash",
        "recipe",
        "training_run",
        "model_contract",
    ],
)
def test_external_replay_revalidates_original_sources_and_context(external_round, change):
    case = external_round
    first = _evaluate(case)
    assert first["result_status"] == "ok", first
    raw = copy.deepcopy(first["result"]["replay_request"])
    preparation = raw["preparation_request"]
    feedback = preparation["feedback_request"]
    if change in {"model_bytes", "prediction_bytes"}:
        field = "model_artifact" if change == "model_bytes" else "prediction_artifact"
        Path(raw["prediction_spec"][field]["uri"]).write_bytes(b"changed")
    elif change == "source_output":
        source = feedback["collected_reactions"][0]["energy_receipts"][0]["request"]
        (Path(source["output_directory"]) / "OUTCAR").write_bytes(b"changed")
    elif change == "queue_state":
        _mutate_task(
            feedback["queue_database_path"],
            next(iter(feedback["label_task_bindings"])),
            lambda row: row.update(state="failed"),
        )
    elif change == "groups":
        preparation["input_request"]["split_spec"]["group_columns"] = []
    elif change == "budget":
        preparation["training_spec"]["resource_profile"]["cpu_cores"] = 2
    elif change == "source_ref":
        raw["prediction_spec"]["source_refs"].append("changed.source")
    elif change == "hash":
        raw["expected_evaluation_sha256"] = "0" * 64
    elif change == "model_contract":
        preparation["training_spec"]["model_output_contract"]["model_artifact_ref"] = "different"
    else:
        payload = copy.deepcopy(case.prediction)
        payload["feature_recipe_sha256" if change == "recipe" else "training_run_id"] = "changed"
        _rewrite(raw, payload)
    before = _files(case.base)
    rejected = _evaluate(case, raw)
    assert rejected["result_status"] == "blocked", rejected
    assert "receipt" not in rejected["result"] and before == _files(case.base)


def test_external_interval_metrics_reuse_original_evaluator(external_round):
    case = external_round
    raw = copy.deepcopy(case.arguments)
    payload = copy.deepcopy(case.prediction)
    interval = {
        "nominal_coverage": 0.9,
        "max_absolute_coverage_error": 0.15,
        "method_profile_ref": "method.synthetic-interval.v1",
        "uncertainty_profile_ref": "uncertainty.synthetic-interval.v1",
        "target_unit": "eV",
        "source_refs": ["source.synthetic-interval"],
    }
    raw["prediction_spec"]["interval_spec"] = interval
    payload.update(contract_version="chem_compute_ml.row_predictions.v2", interval_spec=interval)
    for row in payload["predictions"]:
        row.update(lower_bound=row["prediction"] - 0.2, upper_bound=row["prediction"] + 0.2)
    _rewrite(raw, payload)
    result = _evaluate(case, raw)
    assert result["result_status"] == "ok", result
    value = result["result"]
    assert value["receipt"]["interval_coverage"]["empirical_coverage"] == 1.0
    assert not value["uncertainty_calibrated"]
    direct = _call(
        case.project,
        "ml_train_evaluate_predictions",
        {"request": value["receipt"]["request"], "artifact_read_root": str(case.root)},
        case.mode,
    )
    assert direct["result"]["receipt"] == value["receipt"]
    assert (
        direct["result"]["interval_calibration_evidence"] == value["interval_calibration_evidence"]
    )
    assert _evaluate(case, value["replay_request"])["result"] == value


def test_new_source_process_recovers_without_model_libraries_or_mutations(external_round):
    case = external_round
    first = _evaluate(case)
    assert first["result_status"] == "ok", first
    saved = case.base / "evaluation.json"
    saved.write_text(json.dumps(first["result"]))
    script = case.base / "recover.py"
    script.write_text("""import importlib.abc,json,sys
from pathlib import Path
class NoModels(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.split(".")[0] in {"sklearn","skops"}: raise AssertionError("model import")
sys.meta_path.insert(0,NoModels())
sys.path.insert(0,sys.argv[2])
from chem_compute_core import SqliteQueueConsumer
def fail(*a,**kw): raise AssertionError("write or runner")
SqliteQueueConsumer.__init__=fail
from chem_compute_ops import LocalArtifactStoreAdapter
LocalArtifactStoreAdapter.write=fail
from test_project_mcp_router import load_chem_mcp_server
server=load_chem_mcp_server()
import chem_mcp_shared
chem_mcp_shared.run_process=fail
old=json.loads(Path(sys.argv[1]).read_bytes())
response=server.chem_compute_call_tool({"server":"ml-train","tool":"ml_train_evaluate_collected_next_round","execution_mode":"assist","arguments":old["replay_request"]})
assert response["result_status"]=="ok",response
assert response["result"]==old
print(json.dumps(response["result"]))
""")
    before = _files(case.base)
    process = subprocess.run(
        [sys.executable, str(script), str(saved), str(Path(__file__).parent)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert process.returncode == 0, process.stderr
    assert json.loads(process.stdout) == first["result"]
    assert before == _files(case.base)


def test_scope_opt_in_keeps_preparation_and_shared_defaults(external_round):
    from servers import ml_round_evaluation, ml_round_preparation, ml_train

    tool = ml_round_evaluation.tools()[0]
    assert "artifact_read_root" in tool.input_schema["properties"]
    assert "artifact_read_root" not in tool.input_schema["required"]
    assert "artifact_read_root" not in ml_round_preparation._schema()["properties"]
    assert "artifact_read_root" not in ml_train._ranking_schema(restore=False)["properties"]
    assert tool.annotations["readOnlyHint"] and not tool.annotations["destructiveHint"]
