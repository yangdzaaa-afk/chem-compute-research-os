"""Current-source daily training manifests, without executing any model."""

from __future__ import annotations

import copy
import json
import runpy
from pathlib import Path

import pytest
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_ml import MlPreparedTrainingManifest, load_ml_training_manifest

HELPERS = runpy.run_path(
    str(
        Path(__file__).resolve().parents[2] / "chem_compute_ml/tests/test_daily_training_preview.py"
    )
)
TOOL = "ml_train_prepare_training_manifest"


@pytest.fixture
def payload(tmp_path):
    preparation = HELPERS["training_payload"](
        HELPERS["prepare_daily"](HELPERS["daily_input_payload"](tmp_path))
    )
    preparation.pop("metric_results")
    return {
        "project_root": str(tmp_path),
        "request": {
            "training_preparation": preparation,
            "parameters": {"max_depth": 3, "random_state": 17},
            "value_encoding": "finite_float64",
            "data_limits": {"max_dataset_bytes": 1_000_000, "max_rows": 4, "max_cells": 8},
        },
    }


def _call(payload, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-train",
            "tool": TOOL,
            "execution_mode": mode,
            "arguments": payload,
        }
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_tool_builds_consumable_manifest_and_replays_read_only(tmp_path, payload, mode):
    payload["request"]["training_preparation"]["input_preview"]["execution_mode"] = mode
    before = copy.deepcopy(payload)
    source = tmp_path / "daily.csv"
    raw = source.read_bytes()
    response = _call(payload, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    assert result["data_summary"]["train_rows"] == 2
    assert result["data_summary"]["validation_rows"] == 1
    assert result["data_summary"]["excluded_splits"] == {"test": 1}
    assert result["data_summary"]["group_columns"] == ["structure_group", "reaction_group"]
    assert result["manifest_sha256"] == sha(result["manifest"])
    manifest = MlPreparedTrainingManifest.model_validate_json(json.dumps(result["manifest"]))
    data = load_ml_training_manifest(manifest)
    assert data.train.targets == (2.0, 3.0)
    assert data.validation.targets == (4.0,)
    assert result["training_executed"] is False
    assert result["side_effects_executed"] is False
    assert result["runner_dispatch_permitted"] is False
    assert result["readback_performed"] is True
    restored = _call(json.loads(json.dumps(result["replay_request"])), mode)
    assert restored["result"] == result
    assert source.read_bytes() == raw
    assert list(tmp_path.iterdir()) == [source]
    assert payload == before


def test_discovery_contains_full_nested_schema_and_readonly_annotations():
    listing = load_chem_mcp_server().chem_compute_list_tools(
        {"server": "ml-train", "execution_mode": "assist"}
    )
    tool = next(t for t in listing["tools"] if t["name"] == TOOL)
    assert tool["annotations"]["readOnlyHint"] is True
    schema = tool["inputSchema"]
    assert set(schema["required"]) == {"project_root", "request"}
    assert "DatasetSnapshot" in schema["$defs"]
    assert "MlTrainingPreparationRequest" in schema["$defs"]


@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_source_paths_rejected_before_any_csv_read(tmp_path, payload, monkeypatch, kind):
    snapshot = payload["request"]["training_preparation"]["input_preview"]["dataset_snapshot"]
    bad_path = {
        "outside": tmp_path.parent / "outside.csv",
        "relative": Path("daily.csv"),
        "parent": tmp_path / ".." / tmp_path.name / "daily.csv",
        "symlink": tmp_path / "alias.csv",
        "missing": tmp_path / "missing.csv",
    }[kind]
    if kind == "symlink":
        bad_path.symlink_to(tmp_path / "daily.csv")
    for record in snapshot["source_hashes"]:
        record["source_path"] = str(bad_path)
    original = Path.read_bytes

    def guard(path):
        if path.suffix == ".csv":
            pytest.fail("dataset read before project scope check")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", guard)
    response = _call(payload)
    assert response["result_status"] == "blocked", response
    assert response["result"]["blockers"] == ["ml_dataset_source_path_invalid"]
    assert response["result"]["readback_attempted"] is False


@pytest.mark.parametrize("mutation", ["hash", "parameters", "groups", "budget", "source", "mode"])
def test_replay_rejects_drift_and_invalid_preparation(tmp_path, payload, mutation):
    response = _call(payload)
    assert response["result_status"] == "ok", response
    replay = response["result"]["replay_request"]
    if mutation == "hash":
        replay["expected_manifest_sha256"] = "0" * 64
    elif mutation == "parameters":
        replay["request"]["parameters"]["max_depth"] = 4
    elif mutation == "groups":
        replay["request"]["training_preparation"]["input_preview"]["split_spec"][
            "group_columns"
        ] = []
    elif mutation == "budget":
        replay["request"]["data_limits"]["max_cells"] = 1
    elif mutation == "source":
        (tmp_path / "daily.csv").write_text("changed")
    else:
        replay["request"]["training_preparation"]["input_preview"]["execution_mode"] = (
            "reproducible"
        )
    rejected = _call(replay)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["training_executed"] is False


def test_direct_controlled_handler_rejects_before_validation_or_read(monkeypatch):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers import ml_training_manifest

    monkeypatch.setattr(
        ml_training_manifest, "_schema", lambda: pytest.fail("parsed controlled request")
    )
    with execution_mode_scope("controlled"):
        result = ml_training_manifest.ml_train_prepare_training_manifest({})
    assert result["blockers"] == ["ml_training_manifest_daily_mode_required"]
    assert result["readback_attempted"] is False


def test_current_source_process_replays_same_training_manifest(tmp_path, payload):
    response = _call(payload)
    assert response["result_status"] == "ok", response
    saved = response["result"]
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        replay = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": TOOL,
                "arguments": saved["replay_request"],
            },
            2,
        )
        assert replay["result_status"] == "ok", replay
        assert replay["result"] == saved
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert list(tmp_path.iterdir()) == [tmp_path / "daily.csv"]
