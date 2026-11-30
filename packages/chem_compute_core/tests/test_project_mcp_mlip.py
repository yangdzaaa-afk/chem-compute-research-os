from __future__ import annotations

import json
import sys
from typing import Any

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
)


def test_project_local_submit_uses_single_structure_tool_without_remote_manifest(monkeypatch):
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))

    calls = []
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", lambda **kwargs: calls.append(kwargs) or {"status": "ok"})
    result = load_mcp_module('mcp_project_adapters')._project_facade_engine_call(engine="ml", action="submit", arguments={
        "engine": "ml", "backend": "local", "project_root": "/fixture/project", "execute": True,
        "parameters": {"operation": "relax_short", "structure": "/fixture/project/input.xyz",
                       "output": "/fixture/project/optimized.extxyz", "charge": 0,
                       "multiplicity": 1, "weight_ref": "aimnet2-0", "steps": 3},
    })
    assert result["status"] == "ok"
    assert calls[0]["tool"] == "mlip_relax_short"
    assert calls[0]["arguments"]["execution_site"] == "local"
    assert calls[0]["arguments"]["dry_run"] is False
    assert calls[0]["arguments"]["charge"] == 0


def test_local_project_projection_reports_execution_and_completed_task_stage(tmp_path):
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from chem_compute_ops.project_task_store import _observed_task_stage

    local = {"status": "ok", "execution_site": "local", "source_mode": "real.local",
             "execution_performed": True, "process_started": True, "execution_completed": True,
             "output_parsed": True, "integrity_passed": True, "input_sha256": "a" * 64}
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="submit", project_root=tmp_path, task_id="local", engine="ml", workdir=tmp_path,
        backend="local", delegated={"status": "ok", "result": local},
        execution_allowed=True, execute_requested=True,
    )
    assert result["execution_performed"] is True
    assert result["execution_completed"] is True
    assert result["source_mode"] == "real.local"
    assert _observed_task_stage({"context": {"engine": "ml"}, "action": "submit", "status": "ok"}, result) == "completed"
    local.update(execution_performed=False, execution_completed=False, source_mode="preview")
    preview = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="submit", project_root=tmp_path, task_id="local", engine="ml", workdir=tmp_path,
        backend="local", delegated={"status": "preview", "result": local},
        execution_allowed=True, execute_requested=False,
    )
    assert preview["execution_performed"] is False


def test_mlip_selects_ready_default_weights_and_blocks_missing_public_refs() -> None:
    process = start_mcp_server("mlip")
    try:
        initialize_mcp(process)
        profile = call_mcp_tool(process, "mlip_runtime_profile", {}, 1)
        assert profile["defaults"]["chgnet"] == "chgnet-r2scan"
        assert profile["defaults"]["sevennet"] == "7net-omni-i12"
        assert profile["defaults"]["mattersim"] == "mattersim-v1.0.0-5M"

        selected = call_mcp_tool(
            process,
            "mlip_select_model_weight",
            {"task": "generic universal prescreen", "preference": "best"},
            2,
        )
        assert selected["status"] == "ok"
        assert selected["model"] == "sevennet"
        assert selected["weight_ref"] == "7net-omni-i12"
        assert selected["can_promote_to_success"] is False

        blocked_response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {
                    "name": "mlip_select_model_weight",
                    "arguments": {
                        "model": "mattersim",
                        "weight_ref": "mattersim-v1.0.0-35M",
                    },
                },
            },
        )
        assert blocked_response["result"]["isError"] is False
        blocked = blocked_response["result"]["structuredContent"]
        assert blocked["status"] == "blocked"
        assert blocked["failure_class"] == "weight_not_ready"
        assert blocked["weight_status"] == "not_public_or_not_supported"
    finally:
        process.kill()


def test_mlip_exposes_new_runtime_root_and_reports_verified_mace_matgl() -> None:
    process = start_mcp_server("mlip")
    try:
        initialize_mcp(process)
        profile = call_mcp_tool(process, "mlip_runtime_profile", {}, 1)
        assert profile["runtime_root"] == "/home/gengzi/apps/mlip_runtime"
        assert profile["python_runtimes"]["mace"].endswith("/envs/mace/bin/python")
        assert profile["python_runtimes"]["matgl"].endswith("/envs/matgl/bin/python")

        mace = call_mcp_tool(
            process,
            "mlip_select_model_weight",
            {"model": "mace", "weight_ref": "mace-mp-0"},
            2,
        )
        assert mace["status"] == "ok"
        assert mace["weight_record"]["status"] == "ready"

        m3gnet = call_mcp_tool(
            process,
            "mlip_select_model_weight",
            {"model": "m3gnet"},
            3,
        )
        assert m3gnet["status"] == "ok"
        assert m3gnet["model"] == "matgl"
        assert m3gnet["weight_ref"] == "m3gnet-mp-2021.2.8-pes"
    finally:
        process.kill()


def test_mlip_batch_submit_prepares_and_runs_in_one_remote_operation(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import mlip

    calls: list[dict[str, Any]] = []

    def run_batch(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "ok", "result": {"status": "completed", "completed": 2}}

    monkeypatch.setattr(mlip, "_run_mlip_remote_shell_script", run_batch)
    structures = [f"{mlip.REMOTE_MLIP_ROOT}/candidate-{index}.cif" for index in range(2)]
    manifest = f"{mlip.REMOTE_MLIP_ROOT}/batch/manifest.json"
    result = mlip.mlip_submit_batch({
        "structures": structures,
        "manifest_path": manifest,
        "model": "chgnet",
        "operation": "score",
    })

    assert len(calls) == 1
    script = calls[0]["script"]
    assert "'structures':" not in script  # input is serialized JSON, not Python repr
    assert script.index("path = pathlib.Path") < script.index("/scripts/mlip_batch.py")
    assert "open('x'" in script
    assert result["manifest_path"] == manifest
    assert result["task_count"] == 2
    assert len(result["manifest_sha256"]) == 64
    assert set(mlip._mlip_requested_paths(calls[0]["arguments"])) == {manifest, *structures}


def test_mlip_batch_submit_keeps_prepared_manifest_resume_path(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import mlip

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        mlip, "_run_mlip_remote_shell_script",
        lambda **kwargs: calls.append(kwargs) or {"status": "ok", "result": {"status": "ok"}},
    )
    result = mlip.mlip_submit_batch({"manifest_path": f"{mlip.REMOTE_MLIP_ROOT}/saved.json"})
    assert result["status"] == "ok"
    assert len(calls) == 1
    assert "path = pathlib.Path" not in calls[0]["script"]


def test_mlip_batch_submit_blocks_empty_new_batch_before_remote_execution(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import mlip

    monkeypatch.setattr(
        mlip, "_run_mlip_remote_shell_script",
        lambda **_: pytest.fail("empty batch reached remote executor"),
    )
    result = mlip.mlip_submit_batch({
        "structures": [], "manifest_path": f"{mlip.REMOTE_MLIP_ROOT}/empty.json"
    })
    assert result["status"] == "blocked"
    assert result["blockers"] == ["mlip_batch_structures_required"]


def test_mcp_runtime_schema_blocks_invalid_tool_arguments() -> None:
    process = start_mcp_server("mlip")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "mlip_select_model_weight",
                    "arguments": {"preference": "fastest"},
                },
            },
        )
        assert "error" not in response
        result = response["result"]
        assert result["isError"] is True
        payload = result["structuredContent"]
        assert payload["status"] == "error"
        assert payload["call_status"] == "error"
        assert payload["handler_executed"] is False
        assert payload["error"]["code"] == "schema_validation_failed"
        assert any("preference" in error for error in payload["error"]["details"]["schema_errors"])
    finally:
        process.kill()


def test_generic_remote_mutations_require_authorization(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": "should-not-run"}

    monkeypatch.setattr(load_mcp_module('mcp_execution_ports'), "run_process", fake_run_process)
    monkeypatch.setattr(load_mcp_module('mcp_remote_operations'), "run_process", fake_run_process)

    shell_payload = chem_mcp_server.remote_run_shell(
        {
            "target": "default",
            "workdir": "/home/gengzi/yzw/vasp/projects/authorization-smoke",
            "command": "rm -rf /tmp/chem-compute-test",
        }
    )
    assert shell_payload["status"] == "BLOCK"
    assert shell_payload["failure_class"] == "authorization_required"
    assert shell_payload["side_effect_level"] == "P4_remote_file_write"

    scheduler_payload = chem_mcp_server.remote_scheduler(
        {"target": "default", "scheduler_command": "scancel", "args": ["12345"]}
    )
    assert scheduler_payload["status"] == "BLOCK"
    assert scheduler_payload["failure_class"] == "remote_namespace_required"
    assert "authorization_remote_namespace_required" in scheduler_payload["blockers"]
    assert scheduler_payload["side_effect_level"] == "P4_scheduler_mutation"
    assert calls == []


def test_inline_authorization_tokens_are_rejected_across_mutating_mcp_domains() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server
    from servers import gaussian as gaussian_server
    from servers import vasp as vasp_server

    token = "SECRET-INLINE-TICKET"
    monolith_auth = chem_mcp_server.validate_gaussian_authorization(
        {"authorization_ticket": token}, action="submit_gaussian"
    )
    remote_auth = chem_mcp_server.validate_remote_authorization(
        {"authorization_ticket": token}, action="remote_scheduler:sbatch"
    )
    gaussian_auth = gaussian_server.validate_gaussian_smoke_authorization(
        {"authorization_ticket": token}
    )
    vasp_auth = vasp_server.validate_vasp_mutation_authorization(
        {"authorization_ticket": token},
        action="prepare_vasp_restart",
        expected_artifacts=["POSCAR", "INCAR"],
    )

    for auth in [monolith_auth, remote_auth, gaussian_auth, vasp_auth]:
        assert auth["status"] == "missing"
        assert auth["mode"] == "inline_rejected"
        assert auth["blockers"] == ["authorization_ticket_path_required"]
        assert token not in json.dumps(auth)


def test_mlip_remote_operations_require_authorization_and_preview(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import mlip

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": '{"status":"ok"}\n'}

    monkeypatch.setattr(mlip, "run_remote_process", fake_run_remote_process)

    blocked = mlip.mlip_score_structure({"structure": "/remote/input.cif"})
    assert blocked["status"] == "BLOCK"
    assert blocked["failure_class"] == "remote_path_out_of_scope"

    missing_ticket = mlip.mlip_score_structure(
        {"structure": "/home/gengzi/apps/mlip_runtime/runs/input.cif"}
    )
    assert missing_ticket["status"] == "BLOCK"
    assert missing_ticket["failure_class"] == "authorization_required"
    assert missing_ticket["side_effect_level"] == "P3_remote_read"

    preview = mlip.mlip_score_structure(
        {"structure": "/home/gengzi/apps/mlip_runtime/runs/input.cif", "dry_run": True}
    )
    assert preview["status"] == "dry_run"
    assert preview["remote_execution"] is None
    assert preview["selection"]["status"] == "ok"
    assert calls == []


def test_mlip_router_assist_allows_bounded_score_without_ticket(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server
    from servers import mlip

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {"status": "completed", "stdout": '{"energy": -1.0}\n'}

    monkeypatch.setattr(mlip, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(load_mcp_module('mcp_loader'), "load_server_module", lambda _server: mlip)

    payload = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "mlip",
            "tool": "mlip_score_structure",
            "arguments": {
                "structure": "/home/gengzi/apps/mlip_runtime/runs/input.cif",
                "timeout_seconds": 30,
            },
            "execution_mode": "assist",
        }
    )

    assert payload["status"] == "ok", payload
    assert payload["execution_mode"] == "assist"
    assert payload["result"]["status"] == "ok"
    assert calls and calls[0]["side_effect_level"] == "P3_remote_read"


def test_mlip_router_assist_allows_bounded_short_relax_without_ticket(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server
    from servers import mlip

    calls: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "stdout": '{"status":"ok","output":"/home/gengzi/apps/mlip_runtime/runs/relaxed.cif"}\n',
        }

    monkeypatch.setattr(mlip, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(load_mcp_module('mcp_loader'), "load_server_module", lambda _server: mlip)

    payload = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "mlip",
            "tool": "mlip_relax_short",
            "arguments": {
                "structure": "/home/gengzi/apps/mlip_runtime/runs/input.cif",
                "output": "/home/gengzi/apps/mlip_runtime/runs/relaxed.cif",
                "model": "mace",
                "weight_ref": "mace-mp-0",
                "steps": 20,
                "timeout_seconds": 600,
            },
            "execution_mode": "assist",
        }
    )

    assert payload["status"] == "ok", payload
    assert payload["execution_mode"] == "assist"
    assert payload["result"]["status"] == "ok"
    assert calls and calls[0]["side_effect_level"] == "P4_remote_file_write"
    assert "test ! -e" in calls[0]["remote_command"]


def test_mlip_router_controlled_short_relax_still_requires_authority() -> None:
    import chem_mcp_server

    payload = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "mlip",
            "tool": "mlip_relax_short",
            "arguments": {
                "structure": "/home/gengzi/apps/mlip_runtime/runs/input.cif",
                "output": "/home/gengzi/apps/mlip_runtime/runs/relaxed.cif",
            },
            "execution_mode": "controlled",
        }
    )

    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_required"


def test_mlip_router_assist_rejects_unapproved_remote_target(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    payload = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "mlip",
            "tool": "mlip_score_structure",
            "arguments": {
                "structure": "/home/gengzi/apps/mlip_runtime/runs/input.cif",
                "target": "untrusted-host",
            },
            "execution_mode": "assist",
        }
    )

    assert payload["status"] == "blocked", payload
    assert payload["result"]["status"] == "BLOCK"
    assert payload["result"]["failure_class"] == "remote_target_not_allowed_for_assist"
