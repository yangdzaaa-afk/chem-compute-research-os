"""Shared router loader and deterministic fixtures; importing tests is unnecessary."""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

from chem_compute_core.contracts import scientific_decision_content_sha256

_CHEM_MCP_SERVER = None


def load_chem_mcp_server():
    global _CHEM_MCP_SERVER
    if _CHEM_MCP_SERVER is not None:
        return _CHEM_MCP_SERVER
    tools_mcp_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    sys.path.insert(0, str(tools_mcp_root))
    spec = importlib.util.spec_from_file_location(
        "test_chem_mcp_server", tools_mcp_root / "chem_mcp_server.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _CHEM_MCP_SERVER = module
    return module



def router_stub_result(mcp_server, arguments, result):
    tool = str(arguments.get("tool") or "")
    server = str(arguments.get("server") or "")
    outcome = {
        "requested_tool": tool,
        "canonical_tool": tool,
        "compatibility_alias_used": False,
        "handler_executed": True,
        "call_status": "ok",
        "result_status": mcp_server.mcp_business_result_status(result),
        "payload": result,
        "error": None,
    }
    return mcp_server.mcp_invocation_envelope(
        outcome,
        server=server,
        requested_server=server,
        server_alias_used=None,
    )



def router_monitor_frame(
    *,
    source: str,
    key: str = "",
    payload: str = "",
) -> str:
    started = b"2026-07-20T06:00:00Z".hex()
    completed = b"2026-07-20T06:00:01Z".hex()
    return (
        "|".join(
            [
                "__CHEM_MONITOR_FRAME__",
                "v1",
                source,
                key.encode("utf-8").hex(),
                "observed",
                started,
                completed,
                "",
                str(len(payload.encode("utf-8"))),
            ]
        )
        + "\n"
        + payload
        + "\n"
    )



def router_vasp_snapshot_fixture(*, job_id: str, workdir: str, state: str) -> str:
    progress = "\n".join(
        [
            f"__CHEM_TASK__|{workdir}",
            f"__CHEM_FILE__|{workdir}/OUTCAR|42",
            f"__CHEM_FILE__|{workdir}/OSZICAR|12",
            "__CHEM_TAIL__|OSZICAR",
            "1 F= -.10 E0= -.10 d E =-.01",
            "__CHEM_ENDTAIL__",
        ]
    )
    return "".join(
        [
            router_monitor_frame(
                source="queue",
                payload=f"{job_id}|debug|vasp-neb|yangz|{state}|00:02|1|node001|{workdir}",
            ),
            router_monitor_frame(
                source="nodes",
                payload="node001|idle|52|0/52/0/52|debug",
            ),
            router_monitor_frame(
                source="partitions",
                payload="PartitionName=debug Nodes=node001 State=UP",
            ),
            router_monitor_frame(
                source="scontrol",
                key=job_id,
                payload=(
                    f"JobId={job_id} JobName=vasp-neb JobState={state} "
                    f"WorkDir={workdir} NodeList=node001"
                ),
            ),
            router_monitor_frame(
                source="sacct",
                key=job_id,
                payload=(
                    "JobID|JobName|State|ExitCode|NodeList|WorkDir\n"
                    f"{job_id}|vasp-neb|{state}|0:0|node001|{workdir}"
                ),
            ),
            router_monitor_frame(source="progress", key=workdir, payload=progress),
            router_monitor_frame(source="images", key=workdir, payload=""),
        ]
    )



def _persistent_router_decision_payloads() -> dict[str, dict[str, object]]:
    return {
        "research_decision_package": {
            "research_decision_package_id": "rdp-1",
            "method_decision_ref": "method-1",
            "modeling_decision_ref": "model-1",
            "parameter_decision_set_refs": ["params-1"],
        },
        "method_decision": {
            "method_decision_id": "method-1",
            "selected_workflow_ref": "workflow-1",
            "method_profile_ref": "method-profile-1",
        },
        "modeling_decision": {
            "modeling_decision_id": "model-1",
            "selected_workflow_ref": "workflow-1",
        },
        "parameter_decision_set": {
            "parameter_decision_set_id": "params-1",
            "selected_workflow_ref": "workflow-1",
            "domain": "md",
        },
    }



def _router_authority_context() -> dict[str, object]:
    payloads = _persistent_router_decision_payloads()
    return {
        "research_decision_package_ref": "rdp-1",
        "research_decision_package_version": 1,
        "research_decision_package_sha256": scientific_decision_content_sha256(
            "research_decision_package", "rdp-1", 1, payloads["research_decision_package"]
        ),
        "method_decision_ref": "method-1",
        "method_decision_version": 1,
        "method_decision_sha256": scientific_decision_content_sha256(
            "method_decision", "method-1", 1, payloads["method_decision"]
        ),
        "modeling_decision_ref": "model-1",
        "modeling_decision_version": 1,
        "modeling_decision_sha256": scientific_decision_content_sha256(
            "modeling_decision", "model-1", 1, payloads["modeling_decision"]
        ),
        "parameter_decision_set_refs": ["params-1"],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": [
            scientific_decision_content_sha256(
                "parameter_decision_set", "params-1", 1, payloads["parameter_decision_set"]
            )
        ],
        "task_graph_ref": "graph-1",
        "task_node_ref": "node-1",
        "task_center_admission_ref": "admission-1",
        "state_center_snapshot_ref": "snapshot-1",
        "state_center_snapshot_sha256": "e" * 64,
    }
