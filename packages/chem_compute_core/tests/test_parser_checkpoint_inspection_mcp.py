"""MCP inspection remains a strict, pure-memory parser-checkpoint operation."""

from __future__ import annotations

import importlib
from copy import deepcopy
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from jsonschema import Draft202012Validator
from test_ml_vasp_parser_checkpoint import _result as ml_result
from test_vasp_submission_parser_checkpoint import _result as vasp_result

CASES = (
    (
        "ml-train",
        "ml_train_inspect_vasp_parser_checkpoint",
        "chem.compute.ml.vasp-parser-checkpoint.v1",
        "servers.ml_vasp_parser_checkpoint",
        "issue_ml_vasp_parser_checkpoint",
        ml_result,
    ),
    (
        "vasp",
        "vasp_submission_inspect_parser_checkpoint",
        "chem.compute.vasp-submission-parser-checkpoint.v2",
        "servers.vasp_submission_parser_checkpoint",
        "issue_vasp_parser_checkpoint",
        vasp_result,
    ),
)
CASE_FIELDS = "server_name,tool_name,schema_version,module_name,issue_name,factory"


def checkpoint_payload(module_name, issue_name, factory):
    load_chem_mcp_server()
    module = importlib.import_module(module_name)
    return getattr(module, issue_name)(factory()).model_dump(mode="json")


def call(server, server_name, tool_name, arguments, mode="assist"):
    return server.chem_compute_call_tool(
        {
            "server": server_name,
            "tool": tool_name,
            "execution_mode": mode,
            "arguments": arguments,
        }
    )


def assert_inspected(result, checkpoint, schema_version):
    assert result["call_status"] == "ok", result
    assert result["result_status"] == "ok", result
    assert result["handler_executed"] is True
    payload = result["result"]
    assert payload == {
        "status": "inspected",
        "schema_version": schema_version,
        "checkpoint_sha256": checkpoint["checkpoint_sha256"],
        "parser_checkpoint": checkpoint,
        "side_effects_executed": False,
        "source_issuance_authenticated": False,
        "qualification_ceiling": "engineering_validation_only",
    }
    assert "execution_lifecycle" not in payload
    assert result["can_promote_to_success"] is False


@pytest.mark.parametrize(CASE_FIELDS, CASES)
def test_checkpoint_inspect_publishes_strict_resolvable_schema(
    server_name, tool_name, schema_version, module_name, issue_name, factory
):
    server = load_chem_mcp_server()
    tool = server.build_tools(server_name)[tool_name]
    checkpoint = checkpoint_payload(module_name, issue_name, factory)
    schema = tool.input_schema
    Draft202012Validator.check_schema(schema)
    validator = Draft202012Validator(schema)
    assert validator.is_valid({"checkpoint": checkpoint})
    assert schema["additionalProperties"] is False
    assert schema["required"] == ["checkpoint"]
    assert set(schema["properties"]) == {"checkpoint"}
    inner = schema["properties"]["checkpoint"]
    assert inner["additionalProperties"] is False
    assert inner["properties"]["schema_version"]["const"] == schema_version
    assert "$defs" in schema and "$defs" not in inner
    assert "checkpoint_sha256" in inner["required"]
    assert not validator.is_valid({"checkpoint": {}})
    assert not validator.is_valid({"checkpoint": {**checkpoint, "unexpected": "caller"}})
    assert not validator.is_valid({"checkpoint": checkpoint, "project_root": "/caller"})
    assert tool.output_schema["properties"]["status"] == {"const": "inspected"}
    assert tool.annotations == {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": False,
    }
    output = tool.handler({"checkpoint": checkpoint})
    Draft202012Validator.check_schema(tool.output_schema)
    Draft202012Validator(tool.output_schema).validate(output)


@pytest.mark.parametrize(CASE_FIELDS, CASES)
def test_checkpoint_tool_schemas_do_not_share_mutable_objects(
    server_name, tool_name, schema_version, module_name, issue_name, factory
):
    server = load_chem_mcp_server()
    tool = server.build_tools(server_name)[tool_name]
    original_input = deepcopy(tool.input_schema)
    original_output = deepcopy(tool.output_schema)
    tool.input_schema["properties"]["checkpoint"]["properties"]["schema_version"]["const"] = (
        "caller"
    )
    assert tool.output_schema == original_output
    tool.input_schema["$defs"][next(iter(tool.input_schema["$defs"]))]["caller"] = True
    assert tool.output_schema == original_output
    tool.output_schema["properties"]["parser_checkpoint"]["required"].append("caller")
    rebuilt = server.build_tools(server_name)[tool_name]
    assert rebuilt.input_schema == original_input
    assert rebuilt.output_schema == original_output


@pytest.mark.parametrize(CASE_FIELDS, CASES)
@pytest.mark.parametrize("fault", ["missing", "extra", "renamed"])
def test_checkpoint_schema_rejects_fixed_filename_map_drift_without_handler(
    server_name, tool_name, schema_version, module_name, issue_name, factory, fault
):
    checkpoint = checkpoint_payload(module_name, issue_name, factory)
    validator = Draft202012Validator(
        load_chem_mcp_server().build_tools(server_name)[tool_name].input_schema
    )
    maps = (
        ("materialization_receipt_ids", "materialization_facts")
        if server_name == "ml-train"
        else ("materialization_refs",)
    )
    for field in maps:
        altered = deepcopy(checkpoint)
        files = altered[field]
        name = next(iter(files))
        if fault == "missing":
            files.pop(name)
        elif fault == "extra":
            files["unexpected-file"] = files[name]
        else:
            files["renamed-file"] = files.pop(name)
        assert not validator.is_valid({"checkpoint": altered}), (field, fault)


def test_vasp_checkpoint_schema_rejects_submission_locator_in_replay_request():
    server_name, tool_name, _, module_name, issue_name, factory = CASES[1]
    checkpoint = checkpoint_payload(module_name, issue_name, factory)
    checkpoint["replay_request"]["submission"] = {"path": "/caller/submission.json"}
    schema = load_chem_mcp_server().build_tools(server_name)[tool_name].input_schema
    assert not Draft202012Validator(schema).is_valid({"checkpoint": checkpoint})


@pytest.mark.parametrize(CASE_FIELDS, CASES)
@pytest.mark.parametrize("mode", ["assist", "reproducible", "controlled"])
def test_checkpoint_inspection_all_modes_needs_no_research_or_lifecycle(
    server_name, tool_name, schema_version, module_name, issue_name, factory, mode, monkeypatch
):
    checkpoint = checkpoint_payload(module_name, issue_name, factory)
    server = load_chem_mcp_server()

    def forbidden(*args, **kwargs):
        raise AssertionError("checkpoint inspect attempted authority or lifecycle access")

    for module_name, names in (
        ("mcp_router_call", ("readback_decision_authority", "_ensure_controlled_authority")),
        (
            "mcp_invocation",
            (
                "readback_decision_authority",
                "_execution_lifecycle_authority",
                "_ensure_controlled_authority",
                "_prepare_execution_lifecycle",
            ),
        ),
    ):
        module = load_mcp_module(module_name)
        for name in names:
            monkeypatch.setattr(module, name, forbidden)
    result = call(server, server_name, tool_name, {"checkpoint": checkpoint}, mode)
    assert result["execution_mode"] == mode
    assert_inspected(result, checkpoint, schema_version)


@pytest.mark.parametrize(CASE_FIELDS, CASES)
@pytest.mark.parametrize(
    "fault",
    ["wrong_type", "wrong_schema", "unknown_field", "source_locator", "tampered"],
)
def test_checkpoint_inspection_rejects_invalid_input(
    server_name, tool_name, schema_version, module_name, issue_name, factory, fault
):
    checkpoint = checkpoint_payload(module_name, issue_name, factory)
    arguments = {"checkpoint": deepcopy(checkpoint)}
    if fault == "wrong_type":
        arguments["checkpoint"] = []
    elif fault == "wrong_schema":
        # Includes explicit rejection of the previous VASP v1 envelope.
        arguments["checkpoint"]["schema_version"] = (
            "chem.compute.vasp-submission-parser-checkpoint.v1"
        )
    elif fault == "unknown_field":
        arguments["checkpoint"]["unexpected"] = "caller"
    elif fault == "source_locator":
        arguments["state_database"] = "/caller/state.sqlite3"
    else:
        altered = arguments["checkpoint"]
        altered["parser_package"]["parsed_result"]["data"]["value"] = 2
        altered["checkpoint_sha256"] = digest(
            {key: value for key, value in altered.items() if key != "checkpoint_sha256"}
        )
    server = load_chem_mcp_server()
    with pytest.raises((TypeError, ValueError)):
        server.build_tools(server_name)[tool_name].handler(arguments)
    rejected = call(server, server_name, tool_name, arguments)
    assert rejected["call_status"] == "error", rejected
    assert rejected["result_status"] == "failed", rejected
    assert rejected["result"] is None


@pytest.mark.parametrize(CASE_FIELDS, CASES)
def test_checkpoint_handler_is_pure_memory_after_tool_construction(
    server_name, tool_name, schema_version, module_name, issue_name, factory, monkeypatch
):
    checkpoint = checkpoint_payload(module_name, issue_name, factory)
    handler = load_chem_mcp_server().build_tools(server_name)[tool_name].handler

    def forbidden(*args, **kwargs):
        raise AssertionError("checkpoint inspect attempted file I/O")

    monkeypatch.setattr("builtins.open", forbidden)
    monkeypatch.setattr(Path, "open", forbidden)
    monkeypatch.setattr("sqlite3.connect", forbidden)
    result = handler({"checkpoint": checkpoint})
    assert result["status"] == "inspected"
    assert result["parser_checkpoint"] == checkpoint
    assert result["side_effects_executed"] is False


def test_source_compute_stdio_discovers_and_inspects_both_checkpoint_tools(tmp_path):
    from _mcp_test_helpers import (
        call_mcp_tool,
        initialize_mcp,
        mcp_request,
        start_mcp_server,
    )

    checkpoints = [checkpoint_payload(case[3], case[4], case[5]) for case in CASES]
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    try:
        initialize_mcp(process)
        listed = mcp_request(process, {"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert "error" not in listed, listed
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert {"chem_compute_list_tools", "chem_compute_call_tool"} <= names
        for index, (case, checkpoint) in enumerate(zip(CASES, checkpoints, strict=True)):
            server_name, tool_name, schema_version, *_ = case
            listing = call_mcp_tool(
                process, "chem_compute_list_tools", {"server": server_name}, 3 + 2 * index
            )
            tool = next(tool for tool in listing["tools"] if tool["name"] == tool_name)
            assert tool["annotations"]["readOnlyHint"] is True
            recovered = call_mcp_tool(
                process,
                "chem_compute_call_tool",
                {
                    "server": server_name,
                    "tool": tool_name,
                    "execution_mode": "controlled",
                    "arguments": {"checkpoint": checkpoint},
                },
                4 + 2 * index,
            )
            assert_inspected(recovered, checkpoint, schema_version)
    finally:
        process.terminate()
        process.wait(timeout=15)
