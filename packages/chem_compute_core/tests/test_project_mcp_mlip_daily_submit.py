from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

from _mcp_test_helpers import ROOT
from chem_compute_core.execution_mode import execution_mode_scope

_CHEM_MCP_SERVER = None


def _load_chem_mcp_server():
    global _CHEM_MCP_SERVER
    if _CHEM_MCP_SERVER is not None:
        return _CHEM_MCP_SERVER
    tools_mcp_root = ROOT / "tools" / "mcp"
    sys.path.insert(0, str(tools_mcp_root))
    spec = importlib.util.spec_from_file_location(
        "test_chem_mcp_server_mlip_daily_submit", tools_mcp_root / "chem_mcp_server.py"
    )
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _CHEM_MCP_SERVER = module
    return module


def _configure_mlip_project(monkeypatch: Any, tmp_path: Path, *, create_lease: bool = True):
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import authorization, mlip

    mcp_server = _load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    target = "yzw-cluster"
    remote_runtime_root = "/remote/mlip/runtime"
    remote_mlip_root = "/remote/mlip/project"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.setattr(mlip, "REMOTE_RUNTIME_ROOT", remote_runtime_root)
    monkeypatch.setattr(mlip, "REMOTE_MLIP_ROOT", remote_mlip_root)
    monkeypatch.setattr(mlip, "REMOTE_DEFAULT_TARGET", target)
    monkeypatch.setattr(mcp_server, "load_server_module", lambda _server: mlip)
    lease = (
        authorization.authorization_create_project_lease(
            {
                "project_root": str(project_root),
                "evidence_root": str(evidence_root),
                "target": target,
                "remote_root": remote_mlip_root,
                "engines": ["ml"],
                "allowed_operations": ["submit", "collect"],
                "resource_budget": "max_nodes=1 max_ntasks=1 max_gpus=0",
                "walltime_budget": "max_walltime=00:10:00",
                "ttl_seconds": 3600,
            }
        )
        if create_lease
        else None
    )
    return mcp_server, mlip, project_root, lease, target, remote_mlip_root


def _submit_arguments(
    *, project_root: Path, lease_path: str, target: str, manifest_path: str, task_id: str
) -> dict[str, Any]:
    return {
        "project_root": str(project_root),
        "task_id": task_id,
        "engine": "ml",
        "backend": "remote",
        "target": target,
        "project_lease_path": lease_path,
        "manifest_path": manifest_path,
        "structures": [
            "/remote/mlip/project/structures/candidate-a.cif",
            "/remote/mlip/project/structures/candidate-b.cif",
        ],
        "parameters": {
            "model": "chgnet",
            "operation": "score",
            "weight_ref": "chgnet-r2scan",
            "steps": 5,
            "fmax": 0.1,
            "task": "daily-prescreen",
        },
        "resources": {
            "nodes": 1,
            "ntasks": 1,
            "gpus": 0,
            "walltime": "00:05:00",
        },
        "execution_mode": "assist",
    }


def test_project_facade_mlip_batch_preview_uses_valid_lease_without_remote_execution(
    monkeypatch: Any, tmp_path: Path
) -> None:
    mcp_server, mlip, project_root, lease, target, remote_root = _configure_mlip_project(
        monkeypatch, tmp_path
    )
    remote_calls: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        return {"status": "completed", "stdout": "{}"}

    def capture_call_tool(arguments: dict[str, Any]) -> dict[str, Any]:
        tool_calls.append(arguments)
        return original_call_tool(arguments)

    monkeypatch.setattr(mlip, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", capture_call_tool)
    manifest_path = f"{remote_root}/batches/preview/manifest.json"
    arguments = _submit_arguments(
        project_root=project_root,
        lease_path=str(lease["lease_path"]),
        target=target,
        manifest_path=manifest_path,
        task_id="mlip-preview",
    )
    arguments["execute"] = False

    with mcp_server.execution_mode_scope("assist"):
        result = mcp_server.chem_compute_project_submit(arguments)

    assert result["status"] == "dry_run", result
    assert result["execution_performed"] is False
    assert result["details"]["submission"]["status"] == "dry_run"
    assert result["details"]["submission"]["command_preview"]
    assert remote_calls == []
    assert len(tool_calls) == 1
    call = tool_calls[0]
    assert call["tool"] == "mlip_submit_batch"
    assert call["execution_mode"] == "assist"
    assert call["arguments"]["dry_run"] is True
    assert call["arguments"]["project_operation"] == "submit"
    assert call["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert call["arguments"]["manifest_path"] == manifest_path
    assert call["arguments"]["structures"] == arguments["structures"]


def test_project_facade_mlip_batch_executes_once_and_resumes_by_manifest_path(
    monkeypatch: Any, tmp_path: Path
) -> None:
    mcp_server, mlip, project_root, lease, target, remote_root = _configure_mlip_project(
        monkeypatch, tmp_path
    )
    remote_calls: list[dict[str, Any]] = []
    tool_calls: list[dict[str, Any]] = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        tool_id = kwargs["tool_id"]
        payload = {
            "status": "completed",
            "completed": 2,
            "failed": 0,
            "unknown": 0,
            "errors": 0,
            "blockers": [],
            "status_counts": {"completed": 2},
            "model": "chgnet",
            "operation": "score",
        }
        if tool_id == "mlip_batch_status":
            payload = {"status": "completed", "completed": 2, "failed": 0, "unknown": 0}
        elif tool_id == "mlip_collect_batch_results":
            payload = {"status": "collected", "completed": 2, "failed": 0, "unknown": 0}
        return {"status": "completed", "stdout": json.dumps(payload)}

    def capture_call_tool(arguments: dict[str, Any]) -> dict[str, Any]:
        tool_calls.append(arguments)
        return original_call_tool(arguments)

    monkeypatch.setattr(mlip, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(mcp_server, "chem_compute_call_tool", capture_call_tool)
    manifest_path = f"{remote_root}/batches/daily/manifest.json"
    arguments = _submit_arguments(
        project_root=project_root,
        lease_path=str(lease["lease_path"]),
        target=target,
        manifest_path=manifest_path,
        task_id="mlip-daily-submit",
    )
    arguments["execute"] = True

    with mcp_server.execution_mode_scope("assist"):
        submitted = mcp_server.chem_compute_project_submit(arguments)
        reused = mcp_server.chem_compute_project_submit(arguments)
        status = mcp_server.chem_compute_project_status(
            {
                "project_root": str(project_root),
                "task_id": "mlip-daily-submit",
                "engine": "ml",
                "backend": "remote",
                "target": target,
                "manifest_path": manifest_path,
                "execute": True,
                "execution_mode": "assist",
            }
        )
        collected = mcp_server.chem_compute_project_collect(
            {
                "project_root": str(project_root),
                "task_id": "mlip-daily-submit",
                "engine": "ml",
                "backend": "remote",
                "target": target,
                "project_lease_path": str(lease["lease_path"]),
                "manifest_path": manifest_path,
                "execute": True,
                "execution_mode": "assist",
            }
        )

    assert submitted["status"] == "completed", submitted
    assert submitted["mlip_batch_completed"] is True
    assert submitted["execution_performed"] is True
    assert "job_id" not in submitted and "job_ids" not in submitted
    assert reused["status"] == "completed", reused
    assert reused["submission_reused"] is True
    assert reused["task_card"]["stage"] == "completed"
    assert status["status"] == "ok", status
    assert collected["status"] == "ok", collected
    assert collected["execution_performed"] is True
    assert [call["tool"] for call in tool_calls] == [
        "mlip_submit_batch",
        "mlip_batch_status",
        "mlip_collect_batch_results",
    ]
    assert tool_calls[0]["arguments"]["structures"] == arguments["structures"]
    assert tool_calls[0]["arguments"]["manifest_path"] == manifest_path
    assert {
        key: tool_calls[0]["arguments"][key]
        for key in ("model", "operation", "weight_ref", "steps", "fmax", "task")
    } == arguments["parameters"]
    assert all(call["arguments"]["manifest_path"] == manifest_path for call in tool_calls[1:])
    assert len(remote_calls) == 3
    assert "manifest.json" in remote_calls[0]["remote_command"]
    assert "manifest.json" in remote_calls[1]["remote_command"]
    assert "manifest.json" in remote_calls[2]["remote_command"]


def test_mlip_assist_batch_without_valid_project_lease_does_not_execute(
    monkeypatch: Any, tmp_path: Path
) -> None:
    mcp_server, mlip, project_root, _lease, target, remote_root = _configure_mlip_project(
        monkeypatch, tmp_path, create_lease=False
    )
    remote_calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        remote_calls.append(kwargs)
        return {"status": "completed", "stdout": "{}"}

    monkeypatch.setattr(mlip, "run_remote_process", fake_run_remote_process)

    with mcp_server.execution_mode_scope("assist"):
        facade_result = mcp_server.chem_compute_project_submit(
            {
                "project_root": str(project_root),
                "task_id": "mlip-unleased-submit",
                "engine": "ml",
                "backend": "remote",
                "target": target,
                "manifest_path": f"{remote_root}/batches/unleased/manifest.json",
                "structures": [f"{remote_root}/structures/candidate.cif"],
                "execute": True,
            }
        )

    assert facade_result["status"] == "blocked", facade_result
    assert remote_calls == []

    with execution_mode_scope("assist"):
        result = mlip.mlip_submit_batch(
            {
                "target": target,
                "manifest_path": f"{remote_root}/batches/unleased/manifest.json",
                "structures": [f"{remote_root}/structures/candidate.cif"],
                "model": "chgnet",
                "operation": "score",
            }
        )

    assert result["status"] == "BLOCK", result
    assert result["failure_class"] == "controlled_mode_required"
    assert remote_calls == []
