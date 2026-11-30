"""Project-local label plans and recoverable publication through current-source MCP."""

from __future__ import annotations

import copy
import json
import runpy
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.durable_state import durable_state_payload_sha256

from chem_compute_ml import freeze_dataset_snapshot

_helpers = runpy.run_path(
    str(Path(__file__).parents[2] / "chem_compute_ml/tests/test_electrochemical_dataset.py")
)
_row, _request = _helpers["_row"], _helpers["_request"]


@pytest.fixture
def update_request(tmp_path):
    base = freeze_dataset_snapshot(_request(tmp_path, [_row()]))
    return {
        "base_snapshot": base.model_dump(mode="json"),
        "new_rows": [_row("edge.2")],
        "dataset_id": "dataset.next.fixture",
        "destination": str(tmp_path / "new" / "labels.csv"),
        "source_refs": ["artifact.edge.2.reactant", "artifact.edge.2.product"],
    }


def _call(project, tool, payload, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {
            "server": "ml-data",
            "tool": tool,
            "execution_mode": mode,
            "arguments": {"project_root": str(project), **payload},
        }
    )


def _prepare(project, update_request, mode="assist"):
    result = _call(project, "ml_data_prepare_label_update", {"request": update_request}, mode)
    assert result["result_status"] == "ok", result
    return json.loads(json.dumps(result["result"]["plan"]))


def _materialize(project, plan, mode="assist", **extra):
    return _call(
        project,
        "ml_data_materialize_label_update",
        {"plan": plan, "expected_plan_sha256": plan["plan_sha256"], **extra},
        mode,
    )


def test_discovery_exposes_full_plans_hash_and_truthful_annotations():
    tools = load_chem_mcp_server().build_tools("ml-data")
    for name, field, read_only in (
        ("ml_data_prepare_label_update", "request", True),
        ("ml_data_materialize_label_update", "plan", False),
    ):
        tool = tools[name]
        required = {"project_root", field}
        if not read_only:
            required.add("expected_plan_sha256")
        assert set(tool.input_schema["required"]) == required
        assert "DatasetSnapshot" in tool.input_schema["$defs"]
        assert tool.input_schema["additionalProperties"] is False
        assert tool.annotations == {
            "readOnlyHint": read_only,
            "destructiveHint": False,
            "idempotentHint": True,
            "openWorldHint": False,
        }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_prepare_and_materialize_json_replay_preserve_parent_and_existing_result(
    tmp_path, update_request, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate called")
    )
    source = Path(update_request["base_snapshot"]["source_hashes"][0]["source_path"])
    parent = (source.read_bytes(), source.stat().st_mtime_ns)
    original = copy.deepcopy(update_request)
    prepared = _call(tmp_path, "ml_data_prepare_label_update", {"request": update_request}, mode)[
        "result"
    ]
    assert prepared["status"] == "ok", prepared
    assert prepared["side_effects_executed"] is False
    assert prepared["materialization_attempted"] is False
    destination = Path(update_request["destination"])
    assert not destination.parent.exists()
    plan = json.loads(json.dumps(prepared["plan"]))
    assert prepared["plan_sha256"] == plan["plan_sha256"]
    assert _prepare(tmp_path, update_request, mode) == plan
    first = _materialize(tmp_path, plan, mode)
    assert first["result_status"] == "ok", first
    result = first["result"]
    assert result["dataset_update"] == plan["receipt"]
    assert result["plan_sha256"] == plan["plan_sha256"]
    assert result["publication_status"] == "complete_content_verified"
    assert result["materialization_attempted"] is True
    assert result["side_effects_executed"] is None  # New or reused is not inferred from exists().
    assert result["side_effect_level"] == "P1_local_write"
    assert result["qualification_ceiling"] == "fixture_validated_only"
    assert result["training_executed"] is False
    observed = (destination.read_bytes(), destination.stat().st_mtime_ns)
    assert _materialize(tmp_path, plan, mode)["result"] == result
    assert (destination.read_bytes(), destination.stat().st_mtime_ns) == observed
    assert (source.read_bytes(), source.stat().st_mtime_ns) == parent
    assert update_request == original


@pytest.mark.parametrize("operation", ["prepare", "materialize"])
@pytest.mark.parametrize("target", ["source", "destination"])
@pytest.mark.parametrize(
    "kind", ["outside", "relative", "parent", "symlink", "parent_symlink", "directory"]
)
def test_all_raw_paths_are_admitted_before_domain_reads(
    tmp_path, update_request, monkeypatch, operation, target, kind
):
    plan = _prepare(tmp_path, update_request)
    load_chem_mcp_server()
    from servers import ml_label_update

    bad = {
        "outside": tmp_path.parent / "outside.csv",
        "relative": Path("labels.csv"),
        "parent": tmp_path / ".." / tmp_path.name / "labels.csv",
        "symlink": tmp_path / "alias.csv",
        "parent_symlink": tmp_path / "alias" / "labels.csv",
        "directory": tmp_path,
    }[kind]
    source = Path(update_request["base_snapshot"]["source_hashes"][0]["source_path"])
    if kind == "symlink":
        bad.symlink_to(source)
    elif kind == "parent_symlink":
        bad.parent.symlink_to(tmp_path, target_is_directory=True)
    request = plan["request"] if operation == "materialize" else update_request
    if target == "source":
        request["base_snapshot"]["source_hashes"][0]["source_path"] = str(bad)
    else:
        request["destination"] = str(bad)
    monkeypatch.setattr(
        ml_label_update, "prepare_ml_dataset_update", lambda *a: pytest.fail("early CSV read")
    )
    monkeypatch.setattr(
        ml_label_update,
        "materialize_ml_dataset_update",
        lambda *a, **kw: pytest.fail("early materialization"),
    )
    if operation == "prepare":
        response = _call(tmp_path, "ml_data_prepare_label_update", {"request": request})
    else:
        response = _materialize(tmp_path, plan)
    assert response["result_status"] == "blocked", response
    assert response["result"]["side_effects_executed"] is False
    assert response["result"]["materialization_attempted"] is False


@pytest.mark.parametrize("snapshot", ["base_snapshot", "updated_snapshot"])
def test_receipt_paths_checked_before_any_csv_read(tmp_path, update_request, monkeypatch, snapshot):
    plan = _prepare(tmp_path, update_request)
    from servers import ml_label_update

    plan["receipt"][snapshot]["source_hashes"][0]["source_path"] = str(
        tmp_path.parent / "outside.csv"
    )
    monkeypatch.setattr(
        ml_label_update,
        "materialize_ml_dataset_update",
        lambda *a, **kw: pytest.fail("early materialization"),
    )
    response = _materialize(tmp_path, plan)
    assert response["result_status"] == "blocked", response
    assert response["result"]["materialization_attempted"] is False


def test_expected_hash_checked_before_domain_read(tmp_path, update_request, monkeypatch):
    plan = _prepare(tmp_path, update_request)
    from servers import ml_label_update

    monkeypatch.setattr(
        ml_label_update,
        "materialize_ml_dataset_update",
        lambda *a, **kw: pytest.fail("read before expected hash match"),
    )
    response = _materialize(tmp_path, plan, expected_plan_sha256="0" * 64)
    assert response["result_status"] == "blocked", response
    assert response["result"]["materialization_attempted"] is False


@pytest.mark.parametrize("drift", ["request", "receipt", "row", "parent"])
def test_rehashed_plan_cannot_bypass_full_rederivation(tmp_path, update_request, drift):
    plan = _prepare(tmp_path, update_request)
    if drift == "request":
        plan["request"]["dataset_id"] = "forged.dataset"
    elif drift == "row":
        plan["request"]["new_rows"][0]["evidence_refs"] = []
    elif drift == "receipt":
        receipt = plan["receipt"]
        receipt["updated_snapshot"]["split_refs"][0]["row_count"] = 99
        receipt["update_sha256"] = durable_state_payload_sha256(
            {k: v for k, v in receipt.items() if k != "update_sha256"}
        )
    else:
        source = Path(update_request["base_snapshot"]["source_hashes"][0]["source_path"])
        source.write_bytes(source.read_bytes() + b"\n")
    plan["plan_sha256"] = durable_state_payload_sha256(
        {k: v for k, v in plan.items() if k != "plan_sha256"}
    )
    response = _materialize(tmp_path, plan)
    assert response["result_status"] == "blocked", response
    assert not Path(update_request["destination"]).exists()


@pytest.mark.parametrize("kind", ["partial", "different"])
def test_different_existing_target_is_preserved(tmp_path, update_request, kind):
    plan = _prepare(tmp_path, update_request)
    target = Path(update_request["destination"])
    target.parent.mkdir()
    target.write_bytes(b"partial" if kind == "partial" else b"other complete content\n")
    before = (target.read_bytes(), target.stat().st_mtime_ns)
    response = _materialize(tmp_path, plan)
    assert response["result_status"] == "blocked", response
    assert response["result"]["publication_status"] == "not_verified"
    assert response["result"]["side_effects_executed"] is None
    assert (target.read_bytes(), target.stat().st_mtime_ns) == before


@pytest.mark.parametrize("after_publish", [False, True])
def test_publication_error_is_truthful_and_same_plan_can_recover(
    tmp_path, update_request, monkeypatch, after_publish
):
    from chem_compute_ml import dataset_update

    plan = _prepare(tmp_path, update_request)
    publish = dataset_update.publish_new_bytes

    def failing_publish(path, data):
        if after_publish:
            publish(path, data)
        raise OSError("injected publication error")

    with monkeypatch.context() as scoped:
        scoped.setattr(dataset_update, "publish_new_bytes", failing_publish)
        response = _materialize(tmp_path, plan)
    assert response["result_status"] == "blocked", response
    assert response["result"]["materialization_attempted"] is True
    assert response["result"]["side_effects_executed"] is None
    assert response["result"]["publication_status"] == "not_verified"
    target = Path(update_request["destination"])
    assert target.exists() is after_publish
    assert _materialize(tmp_path, plan)["result_status"] == "ok"


@pytest.mark.parametrize("field", ["expected_plan_sha256", "project_root", "plan"])
def test_required_materialization_arguments_not_inferred(tmp_path, update_request, field):
    plan = _prepare(tmp_path, update_request)
    arguments = {
        "project_root": str(tmp_path),
        "plan": plan,
        "expected_plan_sha256": plan["plan_sha256"],
    }
    arguments.pop(field)
    response = load_chem_mcp_server().chem_compute_call_tool(
        {"server": "ml-data", "tool": "ml_data_materialize_label_update", "arguments": arguments}
    )
    assert response["handler_executed"] is False
    assert response["error"]["code"] == "schema_validation_failed"
    assert not Path(update_request["destination"]).exists()


def test_direct_controlled_mode_stops_before_project_handling(monkeypatch):
    load_chem_mcp_server()
    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import ml_label_update

    monkeypatch.setattr(
        ml_label_update, "resolve_project_root", lambda *a: pytest.fail("project accessed")
    )
    with execution_mode_scope("controlled"):
        for handler in (
            ml_label_update.ml_data_prepare_label_update,
            ml_label_update.ml_data_materialize_label_update,
        ):
            result = handler({})
            assert result["status"] == "BLOCK"
            assert result["materialization_attempted"] is False


@pytest.mark.parametrize("root", ["", None, str(Path(__file__).parents[3])])
def test_direct_entrypoint_requires_explicit_external_project(monkeypatch, root):
    load_chem_mcp_server()
    from servers import ml_label_update

    monkeypatch.setattr(
        ml_label_update, "_check_paths", lambda *a, **kw: pytest.fail("unscoped paths accessed")
    )
    result = ml_label_update.ml_data_prepare_label_update({"project_root": root})
    assert result["status"] == "BLOCK"
    assert result["materialization_attempted"] is False


@pytest.mark.parametrize("operation", ["prepare", "materialize"])
def test_missing_parent_refused_before_domain_call(
    tmp_path, update_request, monkeypatch, operation
):
    plan = _prepare(tmp_path, update_request)
    from servers import ml_label_update

    request = plan["request"] if operation == "materialize" else update_request
    request["base_snapshot"]["source_hashes"][0]["source_path"] = str(tmp_path / "missing.csv")
    monkeypatch.setattr(
        ml_label_update, "prepare_ml_dataset_update", lambda *a: pytest.fail("missing parent read")
    )
    monkeypatch.setattr(
        ml_label_update,
        "materialize_ml_dataset_update",
        lambda *a, **kw: pytest.fail("missing parent materialized"),
    )
    response = (
        _call(tmp_path, "ml_data_prepare_label_update", {"request": request})
        if operation == "prepare"
        else _materialize(tmp_path, plan)
    )
    assert response["result_status"] == "blocked", response
    assert response["result"]["materialization_attempted"] is False
    assert not Path(update_request["destination"]).exists()


@pytest.mark.parametrize("field", ["completed", "overwrite", "decision_context", "execution_mode"])
def test_caller_cannot_inject_update_policy(tmp_path, update_request, field):
    update_request[field] = True
    result = _call(tmp_path, "ml_data_prepare_label_update", {"request": update_request})
    assert result["handler_executed"] is False
    assert result["error"]["code"] == "schema_validation_failed"
    assert not Path(update_request["destination"]).exists()


def test_source_stdio_materializes_saved_plan_and_connects_feedback(tmp_path):
    feedback_helpers = runpy.run_path(str(Path(__file__).with_name("test_ml_feedback_mcp.py")))
    feedback = feedback_helpers["feedback_arguments"].__wrapped__(tmp_path)
    update_request = {
        "base_snapshot": feedback["dataset_update"]["base_snapshot"],
        "new_rows": [_row("edge.2")],
        "dataset_id": "dataset.next.fixture",
        "destination": str(tmp_path / "stdio" / "labels.csv"),
        "source_refs": ["artifact.edge.2.reactant", "artifact.edge.2.product"],
    }
    prepared = _prepare(tmp_path, update_request)
    saved = tmp_path / "saved-plan.json"
    saved.write_text(json.dumps(prepared), encoding="utf-8")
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
        tools = call_mcp_tool(process, "chem_compute_list_tools", {"server": "ml-data"}, 2)
        assert "ml_data_materialize_label_update" in {t["name"] for t in tools["tools"]}
        plan = json.loads(saved.read_text())
        arguments = {
            "server": "ml-data",
            "tool": "ml_data_materialize_label_update",
            "arguments": {
                "project_root": str(tmp_path),
                "plan": plan,
                "expected_plan_sha256": plan["plan_sha256"],
            },
        }
        first = call_mcp_tool(process, "chem_compute_call_tool", arguments, 3)
        assert first["result_status"] == "ok", first
        target = Path(update_request["destination"])
        observed = (target.read_bytes(), target.stat().st_mtime_ns)
        repeated = call_mcp_tool(process, "chem_compute_call_tool", arguments, 4)
        assert repeated["result"] == first["result"]
        assert (target.read_bytes(), target.stat().st_mtime_ns) == observed
        feedback["dataset_update"] = first["result"]["dataset_update"]
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_plan_next_round",
                "arguments": {"project_root": str(tmp_path), **feedback},
            },
            5,
        )
        assert response["result_status"] == "ok", response
        assert response["result"]["plan"]["dataset_ref"] == "dataset.next.fixture"
        assert response["result"]["plan"]["result_bindings"][0]["run_id"] == "run.fixture"
        assert response["result"]["plan"]["runner_dispatch_permitted"] is False
    finally:
        process.terminate()
        process.wait(timeout=15)
