"""Current-source ML dataset tools: JSON, scope and read-only protocol behavior."""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server


@pytest.fixture
def dataset_request(tmp_path: Path) -> dict[str, object]:
    source = tmp_path / "labels.csv"
    source.write_text(
        "structure_group,reaction_group,feature,target,split\n"
        "structure.1,reaction.1,1,2,train\n"
        "structure.2,reaction.2,2,3,validation\n"
        "structure.3,reaction.3,3,4,test\n",
        encoding="utf-8",
    )
    return {
        "dataset_id": "dataset.daily.fixture",
        "source_path": str(source),
        "source_refs": ["source.synthetic"],
        "split_strategy": {
            "strategy_id": "split.fixed.v1",
            "strategy": "fixed_column",
            "split_column": "split",
            "group_columns": ["structure_group", "reaction_group"],
            "method_profile_ref": "method.split.fixture",
            "source_refs": ["source.split"],
        },
        "feature_recipe": {
            "recipe_id": "recipe.scalar.v1",
            "feature_columns": ["feature"],
            "target_column": "target",
            "method_profile_ref": "method.features.fixture",
            "source_refs": ["source.features"],
        },
    }


def _call(tmp_path, tool, payload, *, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-data",
            "tool": tool,
            "execution_mode": mode,
            "arguments": {"project_root": str(tmp_path), **payload},
        }
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_freeze_and_json_snapshot_recheck_without_authority(
    tmp_path, dataset_request, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *args: pytest.fail("research gate called")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *args: pytest.fail("research gate called")
    )
    source = Path(dataset_request["source_path"])
    before = source.read_bytes()
    frozen = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request}, mode=mode)
    assert frozen["call_status"] == "ok"
    assert frozen["result_status"] == "ok"
    result = frozen["result"]
    assert result["schema_version"] == "chem.compute.ml.dataset-operation.v1"
    assert result["side_effects_executed"] is False
    assert result["qualification_ceiling"] == "fixture_validated_only"
    snapshot = json.loads(json.dumps(result["snapshot"]))
    assert snapshot["group_columns"] == ["structure_group", "reaction_group"]
    assert snapshot["row_count"] == 3
    assert snapshot["content_hash"] == hashlib.sha256(before).hexdigest()
    assert result["split_spec"]["group_columns"] == snapshot["group_columns"]
    restored = _call(tmp_path, "ml_data_validate_snapshot", {"snapshot": snapshot}, mode=mode)
    assert restored["result"]["snapshot"] == snapshot
    assert restored["result"]["snapshot_sha256"] == result["snapshot_sha256"]
    repeated = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request}, mode=mode)
    assert repeated["result"] == result
    assert list(tmp_path.iterdir()) == [source]
    assert source.read_bytes() == before


def test_discovery_publishes_nested_schema_and_read_only_annotations():
    server = load_chem_mcp_server()
    tools = server.build_tools("ml-data")
    for name, field in (
        ("ml_data_freeze_dataset", "request"),
        ("ml_data_validate_snapshot", "snapshot"),
    ):
        tool = tools[name]
        schema = tool.input_schema
        assert set(schema["required"]) == {"project_root", field}
        assert schema["properties"][field]["type"] == "object"
        assert (
            schema["$defs"]["SplitStrategySpec"]["properties"]["group_columns"]["type"] == "array"
        )
        assert "decision_context" not in schema["properties"]
        assert tool.annotations["readOnlyHint"] is True
        assert tool.annotations["idempotentHint"] is True


@pytest.mark.parametrize("column", ["structure_group", "reaction_group"])
def test_freeze_rejects_each_group_leakage(tmp_path, dataset_request, column):
    source = Path(dataset_request["source_path"])
    rows = list(csv.DictReader(source.read_text().splitlines()))
    rows[1][column] = rows[0][column]
    with source.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    result = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})
    assert result["call_status"] == "ok"
    assert result["result_status"] == "blocked"
    assert result["result"]["blockers"] == ["ml_dataset_validation_failed"]
    assert list(tmp_path.iterdir()) == [source]


def test_snapshot_recheck_refuses_file_and_group_drift(tmp_path, dataset_request):
    frozen = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})["result"]
    snapshot = frozen["snapshot"]
    snapshot["group_columns"] = []
    group_drift = _call(tmp_path, "ml_data_validate_snapshot", {"snapshot": snapshot})
    assert group_drift["result_status"] == "blocked"
    snapshot["group_columns"] = ["structure_group", "reaction_group"]
    source = Path(dataset_request["source_path"])
    source.write_text(source.read_text().replace(",1,2,train", ",1,9,train"))
    content_drift = _call(tmp_path, "ml_data_validate_snapshot", {"snapshot": snapshot})
    assert content_drift["result"]["blockers"] == ["ml_dataset_validation_failed"]


@pytest.mark.parametrize("kind", ["outside", "relative", "parent", "symlink", "missing"])
def test_freeze_scopes_source_path_before_read(tmp_path, dataset_request, kind):
    source = Path(dataset_request["source_path"])
    if kind == "outside":
        dataset_request["source_path"] = str(tmp_path.parent / "not-in-project.csv")
    elif kind == "relative":
        dataset_request["source_path"] = "labels.csv"
    elif kind == "parent":
        dataset_request["source_path"] = str(tmp_path / ".." / tmp_path.name / "labels.csv")
    elif kind == "symlink":
        link = tmp_path / "alias.csv"
        link.symlink_to(source)
        dataset_request["source_path"] = str(link)
    else:
        dataset_request["source_path"] = str(tmp_path / "missing.csv")
    result = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})
    assert result["result_status"] == "blocked"
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


def test_snapshot_source_path_is_scoped_before_recheck(tmp_path, dataset_request):
    snapshot = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})["result"][
        "snapshot"
    ]
    snapshot["source_hashes"][0]["source_path"] = str(tmp_path.parent / "other.csv")
    result = _call(tmp_path, "ml_data_validate_snapshot", {"snapshot": snapshot})
    assert result["result"]["blockers"] == ["ml_dataset_source_path_invalid"]


def test_unknown_fields_and_missing_project_rejected_by_published_schema(tmp_path, dataset_request):
    dataset_request["split_strategy"]["group_columnz"] = ["wrong"]
    result = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})
    assert result["handler_executed"] is False
    assert result["error"]["code"] == "schema_validation_failed"
    missing = load_chem_mcp_server().chem_compute_call_tool(
        {"server": "ml-data", "tool": "ml_data_freeze_dataset", "arguments": {"request": {}}}
    )
    assert missing["handler_executed"] is False
    assert "arguments.project_root is required" in missing["error"]["details"]["schema_errors"]


def test_electrochemical_target_without_policy_is_rejected(tmp_path, dataset_request):
    dataset_request["feature_recipe"]["target_column"] = "reaction_free_energy_ev"
    source = Path(dataset_request["source_path"])
    source.write_text(source.read_text().replace(",target,", ",reaction_free_energy_ev,"))
    result = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})
    assert result["result_status"] == "blocked"
    assert result["result"]["blockers"] == ["ml_dataset_validation_failed"]


@pytest.mark.parametrize("tampered", [False, True])
def test_electrochemical_export_provenance_survives_json_tool_boundary(
    tmp_path, dataset_request, tampered
):
    from chem_compute_vasp.modeling import (
        ElectrochemicalReactionRequest,
        QualifiedEnergyState,
        derive_electrochemical_reaction_label,
    )

    states = tuple(
        QualifiedEnergyState(
            state_ref=f"state.{index}",
            total_energy_ev=energy,
            structure_identity_ref=f"structure.{index}",
            energy_source_ref=f"artifact.{index}",
            method_profile_ref="method.surface.fixture",
            convergence_gate_ref=f"gate.convergence.{index}",
            convergence_gate_status="pass",
            structure_identity_gate_ref=f"gate.identity.{index}",
            structure_identity_gate_status="pass",
            reference_state_refs=("reference.che.fixture",),
        )
        for index, energy in enumerate((-10.0, -8.0))
    )
    row = derive_electrochemical_reaction_label(
        ElectrochemicalReactionRequest(
            reservoir_convention={"potential_scale": "RHE", "potential_reference_scale": "RHE"},
            request_id="label.fixture",
            edge_ref="reaction.fixture",
            stoichiometry={"state.0": -1.0, "state.1": 1.0},
            states=states,
            method_profile_ref="method.surface.fixture",
            reference_state_refs=("reference.che.fixture",),
            potential_reference_ref="reference.rhe.fixture",
            ph_reference_ref="reference.ph.fixture",
        )
    ).as_dataset_row()
    if tampered:
        row["reaction_free_energy_ev"] += 1
    row["split"] = "train"
    with Path(dataset_request["source_path"]).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(row))
        writer.writeheader()
        writer.writerow(
            {
                key: json.dumps(value) if isinstance(value, (dict, list)) else value
                for key, value in row.items()
            }
        )
    dataset_request["source_refs"] = ["artifact.0", "artifact.1"]
    dataset_request["split_strategy"]["group_columns"] = ["reaction_edge_ref"]
    dataset_request["feature_recipe"].update(
        {
            "feature_columns": ["potential_v", "ph"],
            "target_column": "reaction_free_energy_ev",
        }
    )
    dataset_request["electrochemical_policy"] = {
        "reservoir_convention": {
            "version": "chem_compute.electrochemical_reservoir.v2",
            "potential_scale": "RHE",
            "potential_reference_scale": "RHE",
        },
        "allow_legacy_v1_replay": False,
        "method_profile_ref": "method.surface.fixture",
        "reference_state_refs": ["reference.che.fixture"],
        "potential_reference_ref": "reference.rhe.fixture",
        "ph_reference_ref": "reference.ph.fixture",
    }
    result = _call(tmp_path, "ml_data_freeze_dataset", {"request": dataset_request})
    if tampered:
        assert result["result_status"] == "blocked"
        assert result["result"]["blockers"] == ["ml_dataset_validation_failed"]
    else:
        snapshot = result["result"]["snapshot"]
        assert snapshot["label_provenance"][0]["input_sha256"] == row["input_sha256"]
        assert snapshot["electrochemical_policy"] == dataset_request["electrochemical_policy"]
        checked = _call(tmp_path, "ml_data_validate_snapshot", {"snapshot": snapshot})
        assert checked["result_status"] == "ok"


def test_current_source_stdio_discovers_freezes_and_rechecks(tmp_path, dataset_request):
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
        listing = call_mcp_tool(process, "chem_compute_list_tools", {"server": "ml-data"}, 2)
        assert "ml_data_freeze_dataset" in {tool["name"] for tool in listing["tools"]}
        frozen = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-data",
                "tool": "ml_data_freeze_dataset",
                "arguments": {
                    "project_root": str(tmp_path),
                    "request": dataset_request,
                },
            },
            3,
        )
        assert frozen["result_status"] == "ok"
        checked = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-data",
                "tool": "ml_data_validate_snapshot",
                "arguments": {
                    "project_root": str(tmp_path),
                    "snapshot": frozen["result"]["snapshot"],
                },
            },
            4,
        )
        assert checked["result"]["snapshot_sha256"] == frozen["result"]["snapshot_sha256"]
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["labels.csv"]
