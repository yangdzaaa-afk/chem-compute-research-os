from __future__ import annotations

import json
import sys
from typing import Any

from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
)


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


def test_mlip_exposes_new_runtime_root_and_blocks_unverified_mace_matgl() -> None:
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
        assert mace["status"] == "blocked"
        assert mace["failure_class"] == "weight_not_ready"
        assert mace["weight_status"] == "pending_runtime_probe"

        m3gnet = call_mcp_tool(
            process,
            "mlip_select_model_weight",
            {"model": "m3gnet"},
            3,
        )
        assert m3gnet["status"] == "blocked"
        assert m3gnet["model"] == "matgl"
        assert m3gnet["weight_ref"] == "m3gnet-mp-2021.2.8-pes"
    finally:
        process.kill()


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

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)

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
    assert scheduler_payload["failure_class"] == "authorization_required"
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

    missing_ticket = mlip.mlip_score_structure({"structure": "/home/gengzi/yzw/mlip/input.cif"})
    assert missing_ticket["status"] == "BLOCK"
    assert missing_ticket["failure_class"] == "authorization_required"
    assert missing_ticket["side_effect_level"] == "P3_remote_read"

    preview = mlip.mlip_score_structure(
        {"structure": "/home/gengzi/yzw/mlip/input.cif", "dry_run": True}
    )
    assert preview["status"] == "dry_run"
    assert preview["remote_execution"] is None
    assert preview["selection"]["status"] == "ok"
    assert calls == []
