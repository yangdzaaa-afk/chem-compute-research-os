from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

import chem_compute_core as core
import chem_compute_gaussian as gaussian

from ._mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

ROOT = Path(__file__).resolve().parents[3]
FINAL_APPROVAL_PATH = ROOT / "fixtures" / "core" / ("final_input_approval_complete_request.json")


def _ref(ref_id: str, ref_type: str) -> core.DomainRef:
    return core.DomainRef(ref_id=ref_id, ref_type=ref_type)


def _request() -> gaussian.GaussianPostprocessNodeRequest:
    approval_payload = json.loads(FINAL_APPROVAL_PATH.read_text(encoding="utf-8"))
    approval = core.evaluate_final_input_approval(
        core.FinalInputApprovalRequest.model_validate(approval_payload)
    )
    source_calculation_node_ref = _ref(
        "node.gaussian.water.opt-freq.fixture",
        "task_node",
    )
    checkpoint_policy_ref = _ref(
        "checkpoint-policy.gaussian.water.fixture",
        "checkpoint_policy",
    )
    resource_envelope_ref = _ref(
        "resource-envelope.gaussian.postprocess.fixture",
        "resource_envelope",
    )
    resource_envelope = gaussian.GaussianResourceEnvelope(
        runner_profile_ref="yzw-cluster.slurm",
        node_count=1,
        cpu_count=1,
        walltime_minutes=5,
        stop_conditions=["stop_on_nonzero_exit", "stop_on_missing_output"],
    )
    input_artifact = gaussian.GaussianPostprocessArtifactBinding(
        artifact_ref=_ref("artifact.gaussian.water.chk.fixture", "artifact"),
        role="checkpoint",
        relative_path="water.chk",
        sha256="a" * 64,
        byte_size=2048,
    )
    return gaussian.GaussianPostprocessNodeRequest(
        request_id="water-formatted-checkpoint",
        mission_ref=_ref("mission.gaussian.water.fixture", "mission"),
        task_graph_ref=_ref("task-graph.gaussian.water.fixture", "task_graph"),
        source_calculation_node_ref=source_calculation_node_ref,
        final_input_approval=approval,
        approved_route_ref=_ref("input.gaussian.fixture", "gaussian_input_preview"),
        checkpoint_policy_ref=checkpoint_policy_ref,
        checkpoint_binding=gaussian.GaussianPostprocessCheckpointBinding.issue(
            checkpoint_policy_ref=checkpoint_policy_ref,
            source_calculation_node_ref=source_calculation_node_ref,
            input_artifact_ref=input_artifact.artifact_ref,
            input_artifact_sha256=input_artifact.sha256,
            allowed_operations=(gaussian.GaussianPostprocessOperation.FORMATTED_CHECKPOINT,),
        ),
        resource_envelope_ref=resource_envelope_ref,
        resource_envelope=resource_envelope,
        resource_binding=gaussian.GaussianPostprocessResourceBinding.issue(
            resource_envelope_ref=resource_envelope_ref,
            resource_envelope=resource_envelope,
            max_output_storage_gb=1.0,
        ),
        authorization_ticket_ref=_ref(
            "authorization.gaussian.postprocess.fixture",
            "compute_authorization",
        ),
        operation="formatted_checkpoint",
        input_artifact=input_artifact,
        output_relative_path="water.fchk",
    )


def _import_gaussian_server():
    mcp_path = str(ROOT / "tools" / "mcp")
    if mcp_path not in sys.path:
        sys.path.insert(0, mcp_path)
    return __import__("tools.mcp.servers.gaussian", fromlist=["gaussian"])


def test_gaussian_postprocess_mcp_projection_builds_no_side_effect_node() -> None:
    server = _import_gaussian_server()

    payload = server.gaussian_build_postprocess_node(
        {"request": _request().model_dump(mode="json")}
    )

    assert payload["status"] == "ok"
    assert payload["capability_ref"] == "capability.gaussian.checkpoint_postprocess"
    assert payload["node_plan"]["task_node"]["node_type"] == (
        "gaussian.postprocess.formatted_checkpoint"
    )
    assert payload["node_plan"]["output_role"] == "formatted_checkpoint"
    assert payload["formal_execution_path"] == "RunnerPort.submit"
    assert payload["direct_utility_execution_performed"] is False
    assert payload["runner_dispatch_performed"] is False


def test_gaussian_postprocess_mcp_publishes_strict_product_request_schema() -> None:
    server = _import_gaussian_server()

    spec = next(item for item in server.tools() if item.name == "gaussian_build_postprocess_node")
    schema = spec.input_schema
    request_schema = schema["properties"]["request"]

    assert schema["additionalProperties"] is False
    assert request_schema["additionalProperties"] is False
    assert "checkpoint_binding" in request_schema["properties"]
    assert "resource_binding" in request_schema["properties"]
    assert "$defs" in schema


@pytest.mark.parametrize("tool_name", ["gaussian_formchk", "gaussian_check_chk"])
def test_gaussian_direct_utility_block_retains_developer_only_boundary(
    tmp_path: Path,
    tool_name: str,
) -> None:
    server = _import_gaussian_server()
    arguments = {"chk_path": str(tmp_path / "missing.chk")}
    if tool_name == "gaussian_formchk":
        arguments["fchk_path"] = str(tmp_path / "missing.fchk")

    payload = getattr(server, tool_name)(arguments)

    assert payload["status"] == "BLOCK"
    assert payload["execution_surface"] == "developer_utility_only"
    assert payload["formal_capability_ref"] == "capability.gaussian.checkpoint_postprocess"
    assert payload["formal_product_node_created"] is False


def test_gaussian_postprocess_mcp_projection_blocks_route_drift() -> None:
    server = _import_gaussian_server()
    request = _request().model_copy(
        update={
            "approved_route_ref": _ref(
                "input.gaussian.unapproved",
                "gaussian_input_preview",
            )
        }
    )

    payload = server.gaussian_build_postprocess_node({"request": request.model_dump(mode="json")})

    assert payload["status"] == "BLOCK"
    assert "gaussian_postprocess_route_approval_mismatch" in payload["blockers"]
    assert payload["direct_utility_execution_performed"] is False


def test_gaussian_postprocess_mcp_protocol_exposes_formal_node_builder() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_build_postprocess_node",
            {"request": _request().model_dump(mode="json")},
            1,
        )
    finally:
        process.terminate()
        process.wait(timeout=10)

    assert payload["status"] == "ok"
    assert payload["node_plan"]["ready_for_materialization"] is True
    assert payload["runner_dispatch_performed"] is False
