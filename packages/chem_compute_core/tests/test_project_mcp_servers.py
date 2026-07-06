from __future__ import annotations

import base64
import importlib
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]


def mcp_request(process: subprocess.Popen[bytes], request: dict[str, Any]) -> dict[str, Any]:
    body = json.dumps(request, ensure_ascii=False).encode("utf-8")
    assert process.stdin is not None
    process.stdin.write(body + b"\n")
    process.stdin.flush()
    assert process.stdout is not None
    line = process.stdout.readline()
    assert line
    return json.loads(line.decode("utf-8"))


def mcp_notification(process: subprocess.Popen[bytes], notification: dict[str, Any]) -> None:
    body = json.dumps(notification, ensure_ascii=False).encode("utf-8")
    assert process.stdin is not None
    process.stdin.write(body + b"\n")
    process.stdin.flush()


def initialize_mcp(process: subprocess.Popen[bytes]) -> dict[str, Any]:
    response = mcp_request(
        process,
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "chem-compute-test", "version": "0.1.0"},
            },
        },
    )
    mcp_notification(
        process,
        {"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}},
    )
    return response


def call_mcp_tool(
    process: subprocess.Popen[bytes], name: str, arguments: dict[str, Any], request_id: int = 1
) -> dict[str, Any]:
    response = mcp_request(
        process,
        {
            "jsonrpc": "2.0",
            "id": request_id,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        },
    )
    assert "error" not in response, response.get("error")
    return json.loads(response["result"]["content"][0]["text"])


def start_mcp_server(server: str) -> subprocess.Popen[bytes]:
    env = os.environ.copy()
    env.setdefault("CHEM_COMPUTE_REPO_ROOT", str(ROOT))
    return subprocess.Popen(
        [
            sys.executable,
            str(ROOT / "tools" / "mcp" / "chem_mcp_server.py"),
            "--server",
            server,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=ROOT,
        env=env,
    )


def test_compute_router_mcp_lists_and_calls_all_domain_servers() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert {
            "chem_compute_list_servers",
            "chem_compute_list_tools",
            "chem_compute_call_tool",
        }.issubset(names)

        servers = call_mcp_tool(process, "chem_compute_list_servers", {}, 2)
        assert "remote-cluster" in servers["servers"]
        assert "vasp" in servers["servers"]
        assert "gaussian" in servers["servers"]
        assert servers["server_count"] >= 28

        remote_tools = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            {"server": "remote-cluster"},
            3,
        )
        assert "remote_slurm_queue" in {tool["name"] for tool in remote_tools["tools"]}
        remote_alias_tools = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            {"server": "remote"},
            31,
        )
        assert remote_alias_tools["server"] == "remote-cluster"
        assert remote_alias_tools["server_alias_used"] == "remote"

        remote_targets = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "remote", "tool": "remote_targets", "arguments": {}},
            4,
        )
        assert remote_targets["status"] == "ok"
        assert remote_targets["server"] == "remote-cluster"
        assert remote_targets["server_alias_used"] == "remote"
        assert remote_targets["result"]["default_target"] == "yzw-cluster"

        vasp_profile = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "vasp", "tool": "vasp_profile", "arguments": {}},
            5,
        )
        assert vasp_profile["status"] == "ok"
        assert vasp_profile["result"]["status"] == "ok"
        assert vasp_profile["result"]["remote"]["target"] == "yzw-cluster"
    finally:
        process.kill()


def test_compute_router_exposes_generic_campaign_tools() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        names = {
            tool["name"]
            for tool in mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )["result"]["tools"]
        }
    finally:
        process.kill()

    assert "chem_compute_campaign_validate_ledger" in names
    assert "chem_compute_campaign_evaluate_resource_policy" in names
    assert "chem_compute_campaign_idempotency_check" in names
    assert "chem_compute_campaign_discover_artifacts" in names
    assert "chem_compute_campaign_plan_followups" in names
    assert "chem_compute_campaign_record_recovery_lineage" in names
    assert "chem_compute_campaign_plan_dag" in names
    assert "chem_compute_campaign_evaluate_triggers" in names
    assert "chem_compute_campaign_evidence_matrix" in names
    assert "chem_compute_campaign_hash_manifest" in names
    assert "chem_compute_campaign_plan_candidate_structures" in names
    assert "chem_compute_text_input_hygiene" in names
    assert "chem_compute_side_effect_policy" in names


def test_compute_campaign_validate_ledger_finds_ready_and_blocked_tasks() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "generic-campaign",
                    "tasks": [
                        {
                            "task_id": "parent",
                            "engine": "gaussian",
                            "workdir": "/remote/parent",
                            "job_id": "41001",
                            "state": "COMPLETED",
                            "gate": {"status": "PASS"},
                            "evidence": [{"kind": "log", "path": "/remote/parent/a.log"}],
                        },
                        {
                            "task_id": "child",
                            "engine": "vasp",
                            "deps": ["parent"],
                            "workdir": "/remote/child",
                            "state": "STAGED",
                            "gate": {"status": "PENDING"},
                        },
                        {
                            "task_id": "blocked",
                            "engine": "gaussian",
                            "deps": ["missing"],
                            "workdir": "/remote/blocked",
                            "state": "STAGED",
                        },
                    ],
                }
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["ready_task_ids"] == ["child"]
    assert payload["blocked_tasks"][0]["task_id"] == "blocked"
    assert payload["blocked_tasks"][0]["missing_deps"] == ["missing"]
    assert payload["schema"]["required_task_fields"] == [
        "task_id",
        "engine",
        "workdir",
        "state",
    ]


def test_compute_campaign_resource_policy_evaluator_explains_rejections() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_evaluate_resource_policy",
            {
                "nodes": [
                    {
                        "node": "cn2",
                        "state": "idle",
                        "node_class": 52,
                        "eligible_partitions": ["52cores2"],
                        "eligible_for_full_node_submit": True,
                    },
                    {
                        "node": "cn5",
                        "state": "alloc",
                        "node_class": 64,
                        "eligible_partitions": ["64cores"],
                        "eligible_for_full_node_submit": False,
                    },
                    {
                        "node": "cn10",
                        "state": "idle",
                        "node_class": 104,
                        "eligible_partitions": ["104cores"],
                        "eligible_for_full_node_submit": True,
                    },
                ],
                "active_jobs": [
                    {
                        "job_id": "40655",
                        "name": "parent_dual_relax",
                        "state": "RUNNING",
                        "reason": "cn10",
                    }
                ],
                "policy": {
                    "allowed_node_classes": [52, 104],
                    "only_idle_nodes": True,
                    "avoid_nodes_with_running_jobs": True,
                    "avoid_job_name_regex": "vasp|relax",
                },
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert [node["node"] for node in payload["eligible_nodes"]] == ["cn2"]
    rejected = {node["node"]: node["reasons"] for node in payload["rejected_nodes"]}
    assert "node_has_avoided_running_job" in rejected["cn10"]
    assert "node_class_not_allowed" in rejected["cn5"]


def test_compute_campaign_idempotency_check_detects_existing_active_job() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_idempotency_check",
            {
                "task": {
                    "task_id": "task-a",
                    "workdir": "/remote/task-a",
                    "input_hash": "abc123",
                    "job_name": "task-a",
                },
                "active_jobs": [
                    {
                        "job_id": "41002",
                        "name": "task-a",
                        "state": "RUNNING",
                        "workdir": "/remote/task-a",
                        "input_hash": "abc123",
                    }
                ],
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "existing_active_job"
    assert payload["can_submit"] is False
    assert payload["existing_job"]["job_id"] == "41002"


def test_compute_campaign_artifact_followup_recovery_and_evidence_tools(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    log = workdir / "task.log"
    chk = workdir / "task.chk"
    log.write_text(
        "Step number 1\n Error termination via Lnk1e in l9999.exe\n"
        "Normal termination of Gaussian 16\n",
        encoding="utf-8",
    )
    chk.write_bytes(b"chk")
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        artifacts = call_mcp_tool(
            process,
            "chem_compute_campaign_discover_artifacts",
            {"workdir": str(workdir), "engine": "gaussian"},
            1,
        )
        followups = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_followups",
            {
                "task": {
                    "task_id": "ts1",
                    "task_family": "ts",
                    "engine": "gaussian",
                    "gate": {"status": "PASS"},
                }
            },
            2,
        )
        lineage = call_mcp_tool(
            process,
            "chem_compute_campaign_record_recovery_lineage",
            {
                "parent_task": {"task_id": "irc1", "route": "# irc"},
                "recovery_task": {"task_id": "irc1_recovery", "route": "# irc"},
                "failure_class": "irc_stepsize",
                "changed_parameters": {"StepSize": 5},
            },
            3,
        )
        evidence = call_mcp_tool(
            process,
            "chem_compute_campaign_evidence_matrix",
            {
                "tasks": [
                    {
                        "task_id": "ts1",
                        "claim": "TS validated",
                        "gate": {"status": "PASS_WITH_CAVEAT", "warnings": ["irc_required"]},
                        "evidence": [{"kind": "log", "path": str(log)}],
                    }
                ]
            },
            4,
        )
        hashes = call_mcp_tool(
            process,
            "chem_compute_campaign_hash_manifest",
            {"paths": [str(log), str(chk)], "source_root": str(workdir)},
            5,
        )
    finally:
        process.kill()

    assert artifacts["status"] == "ok"
    assert artifacts["artifacts"]["log"]["path"].endswith("task.log")
    assert artifacts["artifacts"]["chk"]["confidence"] == "high"
    assert followups["gate_status"] == "PASS_WITH_CAVEAT"
    assert {item["type"] for item in followups["required_followups"]} == {"irc", "endpoint"}
    assert lineage["status"] == "ok"
    assert lineage["scientific_system_changed"] is False
    assert evidence["rows"][0]["gate_status"] == "PASS_WITH_CAVEAT"
    assert hashes["files"][0]["sha256"]
    assert hashes["files"][0]["relative_path"] == "task.log"


def test_compute_campaign_dag_triggers_and_side_effect_policy() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        dag = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    {"task_id": "scan", "state": "COMPLETED", "gate": {"status": "PASS"}},
                    {"task_id": "ts", "deps": ["scan"], "state": "STAGED"},
                    {"task_id": "irc", "deps": ["ts"], "state": "STAGED"},
                ]
            },
            1,
        )
        triggers = call_mcp_tool(
            process,
            "chem_compute_campaign_evaluate_triggers",
            {
                "metrics": {"barrier_ev": 0.82, "model_conflict": True},
                "triggers": [
                    {"name": "high_barrier", "metric": "barrier_ev", "op": ">=", "threshold": 0.8},
                    {
                        "name": "model_conflict",
                        "metric": "model_conflict",
                        "op": "==",
                        "value": True,
                    },
                ],
            },
            2,
        )
        policy = call_mcp_tool(process, "chem_compute_side_effect_policy", {}, 3)
    finally:
        process.kill()

    assert dag["ready_task_ids"] == ["ts"]
    assert dag["blocked_task_ids"] == ["irc"]
    assert {trigger["name"] for trigger in triggers["triggered"]} == {
        "high_barrier",
        "model_conflict",
    }
    assert policy["levels"]["P0_readonly"]["writes"] is False
    assert policy["levels"]["P5_remote_scheduler_write"]["requires_authorization"] is True


def test_compute_campaign_plan_candidate_structures_builds_engine_neutral_manifest() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_candidate_structures",
            {
                "campaign_id": "generic-candidates",
                "remote_root": "/remote/campaign",
                "seeds": [
                    {
                        "seed_id": "slab-a",
                        "engine": "vasp",
                        "task_family": "adsorption",
                        "parent_task_id": "clean-slab",
                        "structure_source": "clean_slab.vasp",
                        "adsorbates": ["CO", "benzaldehyde"],
                        "sites": ["top", "bridge"],
                        "selection_rationale": "cover symmetry-distinct sites",
                    },
                    {
                        "seed_id": "frag-a",
                        "engine": "gaussian",
                        "task_family": "fragment",
                        "fragments": ["radical_pair", "closed_shell_product"],
                    },
                    {
                        "seed_id": "scan-a",
                        "engine": "gaussian",
                        "task_family": "scan",
                        "scan_coordinate": "B",
                        "atoms": [1, 18],
                        "scan_values": [5.8, 5.7],
                    },
                ],
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["campaign_id"] == "generic-candidates"
    assert payload["candidate_count"] == 8
    assert payload["candidate_manifest"][0]["task_id"] == "slab-a__CO__top"
    assert payload["candidate_manifest"][0]["engine"] == "vasp"
    assert payload["candidate_manifest"][0]["workdir"] == "/remote/campaign/slab-a__CO__top"
    assert payload["candidate_manifest"][0]["selection_rationale"] == [
        "cover symmetry-distinct sites"
    ]
    scan_candidates = [
        item for item in payload["candidate_manifest"] if item["task_family"] == "scan"
    ]
    assert scan_candidates[0]["scan"]["coordinate"] == "B"
    assert scan_candidates[0]["scan"]["value"] == 5.8
    assert payload["can_promote_to_success"] is False


def test_compute_text_input_hygiene_scans_and_normalizes_current_workdir(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    (workdir / "INCAR").write_bytes(b"ENCUT=450\r\n")
    (workdir / "input.gjf").write_bytes(b"\xef\xbb\xbf#p wb97xd/def2svp\r\n")
    (workdir / "submit.sbatch").write_bytes(b"#!/bin/bash\r\n#SBATCH --nodes=1\r\n")
    (workdir / "WAVECAR").write_bytes(b"\x00binary\r\n")

    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        audit = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {"workdir": str(workdir), "mode": "preflight"},
            1,
        )
        fixed = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {"workdir": str(workdir), "mode": "submit"},
            2,
        )
    finally:
        process.kill()

    assert audit["status"] == "BLOCK"
    assert {finding["issue"] for finding in audit["findings"]} == {"crlf", "utf8_bom"}
    assert fixed["status"] == "ok"
    assert {record["action"] for record in fixed["provenance"]} == {
        "normalized_lf",
        "removed_utf8_bom",
    }
    assert b"\r\n" not in (workdir / "INCAR").read_bytes()
    assert not (workdir / "input.gjf").read_bytes().startswith(b"\xef\xbb\xbf")
    assert (workdir / "WAVECAR").read_bytes() == b"\x00binary\r\n"


def test_compute_text_input_hygiene_covers_generic_engine_text_roles(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    (workdir / "control").write_bytes(b"$chrg 0\r\n")
    (workdir / "input").write_bytes(b"coord=geom.xyz\r\n")
    (workdir / "structure.data").write_bytes(b"LAMMPS data file\r\n")

    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        fixed = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {
                "workdir": str(workdir),
                "mode": "submit",
                "preflight_issue_status": "WARN",
            },
            1,
        )
    finally:
        process.kill()

    assert fixed["status"] == "ok"
    assert {(record["file_name"], record["role"]) for record in fixed["provenance"]} == {
        ("control", "xtb_crest:text_input"),
        ("input", "xtb_crest:text_input"),
        ("structure.data", "lammps:data"),
    }
    assert b"\r\n" not in (workdir / "control").read_bytes()
    assert b"\r\n" not in (workdir / "input").read_bytes()
    assert b"\r\n" not in (workdir / "structure.data").read_bytes()


def test_compute_text_input_hygiene_remote_dry_run_is_current_workdir_scoped() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_text_input_hygiene",
            {
                "backend": "remote",
                "target": "default",
                "workdir": "/home/example/current-task",
                "mode": "submit",
                "dry_run": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "dry_run"
    assert payload["target"] == "yzw-cluster"
    assert payload["side_effect_level"] == "P4_remote_file_write"
    assert payload["command_preview"][2].count("/home/example/current-task") == 1
    assert "os.listdir(workdir)" in payload["command_preview"][2]
    assert "os.walk" not in payload["command_preview"][2]


def test_local_codex_mcp_installer_router_profile_preserves_all_wrappers(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        "\n".join(
            [
                "[mcp_servers.firecrawl]",
                'type = "stdio"',
                "command = 'node'",
                "",
                "[mcp_servers.chem-gaussian]",
                'type = "stdio"',
                "command = 'old-gaussian'",
                "",
                "[mcp_servers.chem-gaussian.env]",
                "CHEM_COMPUTE_REPO_ROOT = 'old-root'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ConfigProfile",
            "router",
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    config_text = config_path.read_text(encoding="utf-8")

    assert payload["server_count"] == 29
    assert payload["installed_wrapper_count"] == 30
    assert payload["configured_server_count"] == 1
    assert payload["config_profile"] == "router"
    assert payload["protocol_python"] == r"B:\Chem_Compute\.venv-main\Scripts\python.exe"
    assert (codex_mcp_root / "chem-compute-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-gaussian-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-vasp-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-remote-cluster-mcp.ps1").exists()
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" in config_text
    assert "chem_mcp_server.py" in config_text
    assert "startup_timeout_sec = 120" in config_text
    assert "[mcp_servers.chem-gaussian]" not in config_text
    assert "[mcp_servers.chem-vasp]" not in config_text
    assert "[mcp_servers.chem-remote-cluster]" not in config_text


def test_local_codex_mcp_installer_defaults_to_router_profile(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        "\n".join(
            [
                "[mcp_servers.firecrawl]",
                'type = "stdio"',
                "command = 'node'",
                "",
                "[mcp_servers.chem-compute]",
                'type = "stdio"',
                "command = 'old-router'",
                "",
                "[mcp_servers.chem-compute.env]",
                "CHEM_COMPUTE_REPO_ROOT = 'old-root'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    config_text = config_path.read_text(encoding="utf-8")

    assert payload["server_count"] == 29
    assert payload["installed_wrapper_count"] == 30
    assert payload["configured_server_count"] == 1
    assert payload["config_profile"] == "router"
    assert payload["protocol_python"] == r"B:\Chem_Compute\.venv-main\Scripts\python.exe"
    assert (codex_mcp_root / "chem-compute-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-gaussian-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-vasp-mcp.ps1").exists()
    assert (codex_mcp_root / "chem-remote-cluster-mcp.ps1").exists()
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" in config_text
    assert "[mcp_servers.chem-compute.env]" in config_text
    assert "[mcp_servers.chem-gaussian]" not in config_text
    assert "[mcp_servers.chem-vasp]" not in config_text
    assert "[mcp_servers.chem-remote-cluster]" not in config_text
    assert "chem_mcp_server.py" in config_text
    assert "startup_timeout_sec = 120" in config_text


def test_local_codex_mcp_installer_embeds_protocol_python_in_wrappers(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text("", encoding="utf-8")
    protocol_python = tmp_path / "B" / "Chem_Compute" / ".venv-main" / "Scripts" / "python.exe"
    protocol_python.parent.mkdir(parents=True)
    protocol_python.write_text("", encoding="utf-8")

    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ProtocolPython",
            str(protocol_python),
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    wrapper_text = (codex_mcp_root / "chem-mlip-mcp.ps1").read_text(encoding="utf-8-sig")

    assert payload["protocol_python"] == str(protocol_python)
    assert payload["wrapper_protocol_python"] == str(protocol_python)
    assert f"$ConfiguredProtocolPython = '{protocol_python}'" in wrapper_text
    assert "$env:CHEM_COMPUTE_PROTOCOL_PYTHON" in wrapper_text
    assert r"B:\Chem_Compute\.venv-main\Scripts\python.exe" in wrapper_text


def test_local_codex_mcp_installer_full_profile_requires_explicit_selection(
    tmp_path: Path,
) -> None:
    codex_mcp_root = tmp_path / "codex-mcp"
    config_path = tmp_path / "config.toml"
    config_path.write_text(
        "\n".join(
            [
                "[mcp_servers.firecrawl]",
                'type = "stdio"',
                "command = 'node'",
                "",
                "[mcp_servers.chem-compute]",
                'type = "stdio"',
                "command = 'old-router'",
                "",
                "[mcp_servers.chem-compute.env]",
                "CHEM_COMPUTE_REPO_ROOT = 'old-root'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            "powershell.exe",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            str(ROOT / "tools" / "mcp" / "install_local_codex_mcp.ps1"),
            "-CodexMcpRoot",
            str(codex_mcp_root),
            "-RepoRoot",
            str(ROOT),
            "-ConfigPath",
            str(config_path),
            "-ConfigProfile",
            "full",
            "-UpdateConfig",
        ],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    payload = json.loads(result.stdout)
    config_text = config_path.read_text(encoding="utf-8")

    assert payload["configured_server_count"] == 29
    assert payload["config_profile"] == "full"
    assert "[mcp_servers.firecrawl]" in config_text
    assert "[mcp_servers.chem-compute]" not in config_text
    assert "[mcp_servers.chem-compute.env]" not in config_text
    assert "[mcp_servers.chem-gaussian]" in config_text
    assert "[mcp_servers.chem-vasp]" in config_text
    assert "[mcp_servers.chem-remote-cluster]" in config_text


def write_minimal_design_kb_db(tmp_path: Path) -> Path:
    db_path = tmp_path / "design_kb.sqlite"
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            create table chunks (
              chunk_id text primary key,
              doc_id text not null,
              path text not null,
              title text not null,
              heading_path text not null,
              layer text not null,
              owner text not null,
              capability_refs text not null,
              slice_refs text not null,
              keywords text not null,
              chunk_priority text not null,
              update_policy text not null,
              content text not null,
              content_sha256 text not null,
              token_estimate integer not null,
              embedding text not null
            )
            """
        )
        conn.execute(
            """
            insert into chunks (
              chunk_id, doc_id, path, title, heading_path, layer, owner,
              capability_refs, slice_refs, keywords, chunk_priority, update_policy,
              content, content_sha256, token_estimate, embedding
            ) values (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                "doc.super-list::0001",
                "doc.super-list",
                "ChemCompute_全程序落地超级执行清单.md",
                "ChemCompute 全程序落地超级执行清单",
                "阶段 C2",
                "root",
                "cross_package",
                json.dumps(["capability.research_decision_package"]),
                json.dumps(["SLICE-CAMPAIGN-001"]),
                json.dumps(["ResearchDecisionPackage", "开工顺序", "C2"]),
                "P0",
                "test",
                "阶段 C2 ResearchDecisionPackage 每次任务前 执行规范 开工顺序",
                "sha256-test",
                32,
                "[]",
            ),
        )
    return db_path


def test_design_kb_mcp_lists_expected_tools() -> None:
    process = start_mcp_server("design-kb")
    try:
        response = initialize_mcp(process)
        assert response["result"]["serverInfo"]["name"] == "chem-design-kb-mcp"

        response = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        tool_names = {tool["name"] for tool in response["result"]["tools"]}

        assert {
            "design_kb_refresh_doc_index",
            "design_kb_refresh",
            "design_kb_verify",
            "design_kb_query",
            "design_kb_slice_gate",
            "design_kb_read_doc",
        }.issubset(tool_names)
    finally:
        process.kill()


def test_design_kb_mcp_supports_official_sdk_json_line_stdio_framing() -> None:
    process = start_mcp_server("design-kb")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        tool_names = {tool["name"] for tool in response["result"]["tools"]}

        assert "design_kb_query" in tool_names
    finally:
        process.kill()


def test_design_kb_mcp_query_defaults_to_fast_local_mode(tmp_path: Path) -> None:
    db_path = write_minimal_design_kb_db(tmp_path)
    process = start_mcp_server("design-kb")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "design_kb_query",
                    "arguments": {
                        "query": "ChemCompute 全程序落地超级执行清单 开工顺序 C2 ResearchDecisionPackage",
                        "top_k": 3,
                        "db": str(db_path),
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert payload["query_mode"] == "lexical"
        assert payload["results"]
    finally:
        process.kill()


def test_local_runtime_mcp_can_call_python_env() -> None:
    process = start_mcp_server("local-runtime")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "local_run_python_env",
                    "arguments": {
                        "env_id": "main-python",
                        "code": "print('chem-mcp-ok')",
                        "timeout_seconds": 30,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "completed"
        assert payload["exit_code"] == 0
        assert "chem-mcp-ok" in payload["stdout"]
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_legacy_reuse_mcp_lists_roots() -> None:
    process = start_mcp_server("legacy-reuse")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "legacy_list_roots", "arguments": {}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert any("chemistry_programs" in root["path"] for root in payload["roots"])
    finally:
        process.kill()


def test_second_wave_mcp_servers_list_expected_tools() -> None:
    expected = {
        "wsl-runtime": {
            "wsl_list_commands",
            "wsl_run_command",
            "wsl_run_shell",
            "wsl_run_python",
            "wsl_run_registered_tool",
        },
        "remote-cluster": {
            "remote_cluster_profile",
            "remote_run_command",
            "remote_run_shell",
            "remote_run_with_modules",
            "remote_scheduler",
            "remote_slurm_queue",
            "remote_node_status",
            "remote_job_detail",
            "remote_project_tree",
            "remote_vasp_progress",
            "remote_task_layout_profile",
            "remote_task_path_plan",
            "remote_task_path_audit",
            "remote_task_materialize_dirs",
            "remote_tail_file",
            "remote_stage_vasp_input_bundle",
            "remote_collect_vasp_artifacts",
            "remote_submit_short_smoke_job",
            "remote_tail_scheduler_logs",
            "remote_submit_gaussian_slurm",
            "remote_submit_gaussian_pbs",
            "remote_submit_canonical_gaussian_task",
            "remote_gaussian_adapt_node_resume_package",
            "remote_gaussian_status",
            "remote_gaussian_tail_log",
            "remote_cancel_own_gaussian_job",
            "remote_gaussian_cleanup_scratch",
            "remote_gaussian_module_probe",
            "remote_gaussian_scratch_check",
            "remote_rehome_own_pending_gaussian_job",
        },
        "remote-transfer": {
            "remote_transfer_profile",
            "remote_transfer_get",
            "remote_transfer_put",
            "remote_rsync",
            "remote_sftp_batch",
            "remote_rclone",
            "remote_checksum",
            "remote_pack",
            "remote_collect_vasp_artifacts",
            "transfer_collect_task_artifacts_with_hash",
            "remote_stage_gaussian_bundle",
            "remote_collect_gaussian_outputs",
            "remote_gaussian_hash_check",
        },
        "vaspkit-vtst": {
            "vaspkit_vtst_profile",
            "vaspkit_run_task",
            "vaspkit_run_command",
            "vtst_run_script",
            "vaspkit_generate_kpoints",
            "vaspkit_dos_postprocess",
            "vaspkit_band_postprocess",
            "vaspkit_neb_postprocess",
            "vtst_neb_check",
            "vtst_neb_summarize",
        },
    }

    for server, expected_tools in expected.items():
        process = start_mcp_server(server)
        try:
            initialize_mcp(process)
            response = mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            tool_names = {tool["name"] for tool in response["result"]["tools"]}

            assert expected_tools.issubset(tool_names)
        finally:
            process.kill()


def test_third_wave_mcp_servers_list_expected_tools() -> None:
    expected = {
        "authorization": {
            "authorization_profile",
            "authorization_create_ticket",
            "authorization_check_ticket",
            "authorization_side_effect_preview",
            "authorization_record_execution",
        },
        "repair-verify": {
            "repair_verify_profile",
            "run_ruff",
            "run_pytest",
            "run_compileall",
            "run_repo_contracts",
            "classify_failure",
            "repair_verify_bundle",
        },
        "vasp": {
            "vasp_profile",
            "vasp_validate_input_set",
            "vasp_parse_oszicar",
            "vasp_parse_outcar_summary",
            "vasp_parse_vasprun",
            "vasp_diagnose_convergence",
            "vasp_acceptance_check",
            "vasp_task_family_check",
            "vasp_neb_check",
            "vasp_dos_band_check",
            "vasp_phonon_check",
            "vasp_aimd_check",
            "vasp_soc_magnetism_check",
            "vasp_charge_post_check",
            "vasp_defect_check",
            "vasp_hybrid_check",
            "vasp_elastic_eos_check",
            "vasp_restart_check",
            "vasp_parse_neb",
            "vasp_parse_dos_band",
            "vasp_parse_aimd",
            "vasp_parse_phonon",
            "vasp_parse_elastic_eos",
            "vasp_validate_incar_profile",
            "vasp_recovery_advice",
            "vasp_task_family_matrix",
            "vasp_input_bundle_compile",
            "vasp_kpoints_plan",
            "vasp_potcar_verify_order",
            "vasp_acceptance_by_family",
            "vasp_postprocess_route",
            "vasp_restart_plan",
            "vasp_task_dependency_dag_check",
            "vasp_cost_queue_strategy",
            "vasp_canonical_directory_check",
            "vasp_compute_task_audit",
            "classify_vasp_campaign",
            "classify_vasp_campaign_dag",
            "diagnose_vasp_stage_failure",
            "monitor_vasp_campaign_readonly",
            "preflight_vasp_submission_strategy",
            "prepare_vasp_restart",
            "generate_potcar_default",
            "submit_canonical_vasp_task",
            "remote_submit_canonical_vasp_task",
            "vasp_remote_version_smoke",
        },
    }

    for server, expected_tools in expected.items():
        process = start_mcp_server(server)
        try:
            initialize_mcp(process)
            response = mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            tool_names = {tool["name"] for tool in response["result"]["tools"]}

            assert expected_tools.issubset(tool_names)
        finally:
            process.kill()


def test_fourth_wave_mcp_servers_list_expected_tools() -> None:
    expected = {
        "structure": {
            "structure_profile",
            "structure_python_probe",
            "structure_convert_with_ase",
            "structure_build_bulk_with_ase",
            "structure_run_atomsk",
            "structure_run_packmol",
            "structure_adsorption_preflight",
            "structure_adsorption_batch_preflight",
            "structure_build_slab",
            "structure_build_adsorption_sites",
            "structure_build_interface",
            "structure_build_defect",
            "structure_build_dopant",
            "structure_build_vacancy_interstitial",
            "structure_batch_generate_candidates",
            "structure_scientific_preflight_by_task_family",
            "structure_from_smiles",
            "structure_from_pubchem",
            "structure_conformer_search",
            "structure_mmff_optimize",
            "structure_check_bond_lengths",
            "structure_check_clashes",
            "structure_check_connectivity",
            "structure_align_atom_order",
            "structure_align_qst_endpoints",
            "structure_extract_scan_endpoint",
            "structure_displace_along_imaginary_mode",
            "structure_build_reaction_complex",
            "structure_build_surface_adsorbate",
        },
        "defect": {
            "defect_profile",
            "defect_python_probe",
            "defect_run_tool",
            "defect_run_sxdefectalign",
        },
        "electronic-post": {
            "electronic_post_profile",
            "electronic_post_python_probe",
            "electronic_run_tool",
            "bader_run_and_parse",
            "critic2_run_and_parse",
            "lobster_run_and_parse",
            "phonopy_run_and_parse",
            "sumo_band_dos_render",
            "pyprocar_band_dos_render",
            "wannier90_postprocess_check",
        },
        "visualization": {
            "visualization_profile",
            "visualization_render_structure_png",
            "visualization_render_xy_plot",
            "visualization_vesta_entrypoint",
        },
    }

    for server, expected_tools in expected.items():
        process = start_mcp_server(server)
        try:
            initialize_mcp(process)
            response = mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            tool_names = {tool["name"] for tool in response["result"]["tools"]}

            assert expected_tools.issubset(tool_names)
        finally:
            process.kill()


def test_fifth_wave_mcp_servers_list_expected_tools() -> None:
    expected = {
        "gaussian": {
            "gaussian_profile",
            "gaussian_route_check",
            "gaussian_render_gjf",
            "gaussian_parse_log_summary",
            "gaussian_remote_version_smoke",
            "gaussian_remote_slurm_smoke",
            "remote_validate_compute_authorization",
            "remote_submit_gaussian_batch_from_manifest",
            "gaussian_submit_ready_task",
            "gaussian_submit_ready_batch",
            "gaussian_prepare_and_submit_missing_tasks",
            "gaussian_index_workfiles",
            "gaussian_render_input",
            "gaussian_render_link1",
            "gaussian_render_sp",
            "gaussian_render_opt",
            "gaussian_render_freq",
            "gaussian_render_opt_freq",
            "gaussian_render_ts",
            "gaussian_render_qst2",
            "gaussian_render_qst3",
            "gaussian_render_irc",
            "gaussian_render_scan_modredundant",
            "gaussian_render_td_dft",
            "gaussian_render_nmr",
            "gaussian_render_epr",
            "gaussian_render_counterpoise",
            "gaussian_render_oniom",
            "gaussian_render_genecp",
            "gaussian_render_nbo",
            "gaussian_render_stability",
            "gaussian_audit_input",
            "gaussian_audit_route",
            "gaussian_audit_link1",
            "gaussian_audit_charge_multiplicity",
            "gaussian_audit_basis_ecp",
            "gaussian_audit_qst_atom_order",
            "gaussian_audit_modredundant",
            "gaussian_audit_oniom",
            "gaussian_audit_counterpoise",
            "gaussian_audit_resource_policy",
            "gaussian_parse_with_cclib",
            "gaussian_parse_sp",
            "gaussian_parse_opt",
            "gaussian_parse_freq",
            "gaussian_parse_opt_freq",
            "gaussian_parse_ts",
            "gaussian_parse_qst",
            "gaussian_parse_irc",
            "gaussian_parse_scan",
            "gaussian_parse_tddft",
            "gaussian_parse_nmr",
            "gaussian_parse_population",
            "gaussian_parse_nbo",
            "gaussian_parse_oniom",
            "gaussian_parse_counterpoise",
            "gaussian_parse_link1_sections",
            "gaussian_parse_failure",
            "gaussian_gate_single_point",
            "gaussian_gate_minimum",
            "gaussian_gate_transition_state",
            "gaussian_gate_qst",
            "gaussian_gate_irc",
            "gaussian_gate_scan",
            "gaussian_gate_open_shell",
            "gaussian_gate_tddft",
            "gaussian_gate_nmr",
            "gaussian_gate_counterpoise",
            "gaussian_gate_oniom",
            "gaussian_gate_thermochemistry",
            "gaussian_diagnose_failure",
            "gaussian_classify_error",
            "gaussian_recovery_plan",
            "gaussian_render_recovery_input",
            "gaussian_rank_recovery_options",
            "gaussian_check_chk",
            "gaussian_formchk",
            "gaussian_unfchk",
            "gaussian_parse_fchk_with_cclib",
            "gaussian_extract_geometry_from_chk",
            "gaussian_restart_from_chk",
            "gaussian_freq_from_chk",
            "gaussian_pop_from_chk",
            "gaussian_cube_density",
            "gaussian_cube_spin_density",
            "gaussian_cube_mo",
            "gaussian_cube_esp",
        },
        "md-engine": {
            "md_engine_profile",
            "md_engine_openmm_probe",
            "md_engine_gromacs_remote_smoke",
            "md_engine_lammps_remote_smoke",
            "md_engine_cp2k_remote_smoke",
        },
        "md-analysis": {
            "md_analysis_profile",
            "md_analysis_python_probe",
            "md_analysis_energy_table",
            "md_analysis_rdf_from_distances",
            "md_analysis_diffusion_from_msd",
        },
        "ml-data": {
            "ml_data_profile",
            "ml_data_dvc_version",
            "ml_data_dpdata_version",
            "ml_data_freeze_manifest",
            "ml_data_inspect_jsonl_dataset",
        },
        "mlip": {
            "mlip_runtime_profile",
            "mlip_select_model_weight",
            "mlip_score_structure",
            "mlip_relax_short",
            "mlip_prepare_batch_manifest",
            "mlip_submit_batch",
            "mlip_batch_status",
            "mlip_collect_batch_results",
            "mlip_compare_model_agreement",
        },
        "literature-source": {
            "literature_source_profile",
            "literature_crossref_work",
            "literature_openalex_work",
            "literature_arxiv_query",
            "literature_pubmed_summary",
        },
    }

    for server, expected_tools in expected.items():
        process = start_mcp_server(server)
        try:
            initialize_mcp(process)
            response = mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            tool_names = {tool["name"] for tool in response["result"]["tools"]}

            assert expected_tools.issubset(tool_names)
        finally:
            process.kill()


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

        blocked = call_mcp_tool(
            process,
            "mlip_select_model_weight",
            {"model": "mattersim", "weight_ref": "mattersim-v1.0.0-35M"},
            3,
        )
        assert blocked["status"] == "blocked"
        assert blocked["failure_class"] == "weight_not_ready"
        assert blocked["weight_status"] == "not_public_or_not_supported"
    finally:
        process.kill()


def test_mcp_runtime_schema_blocks_invalid_tool_arguments() -> None:
    process = start_mcp_server("mlip")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "mlip_select_model_weight",
            {"preference": "fastest"},
            1,
        )
        assert payload["status"] == "BLOCK"
        assert payload["failure_class"] == "schema_validation_failed"
        assert any("preference" in error for error in payload["schema_errors"])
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
        {"target": "default", "command": "rm -rf /tmp/chem-compute-test"}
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


def test_inline_authorization_tokens_are_redacted_from_mcp_payloads() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server
    from servers import gaussian as gaussian_server
    from servers import vasp as vasp_server

    token = "SECRET-INLINE-TICKET"
    monolith_auth = chem_mcp_server.validate_gaussian_authorization(
        {"authorization_ticket": token}, action="submit_gaussian"
    )
    gaussian_auth = gaussian_server.validate_gaussian_smoke_authorization(
        {"authorization_ticket": token}
    )
    vasp_auth = vasp_server.validate_vasp_submit_authorization({"authorization_ticket": token})

    for auth in [monolith_auth, gaussian_auth, vasp_auth]:
        assert auth["status"] == "authorized"
        assert auth["mode"] == "inline"
        assert "ticket" not in auth
        assert auth["ticket_ref"] == "inline:redacted"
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
    assert blocked["failure_class"] == "authorization_required"
    assert blocked["side_effect_level"] == "P3_remote_read"

    preview = mlip.mlip_score_structure({"structure": "/remote/input.cif", "dry_run": True})
    assert preview["status"] == "dry_run"
    assert preview["remote_execution"] is None
    assert preview["selection"]["status"] == "ok"
    assert calls == []


def test_gaussian_tools_report_modredundant_scan_and_spin_diagnostics(tmp_path: Path) -> None:
    gjf = tmp_path / "bad_scan.gjf"
    gjf.write_text(
        "%nprocshared=52\n"
        "%mem=120GB\n"
        "#p ub3lyp/6-31g(d) opt=modredundant\n\n"
        "scan\n\n"
        "0 2\n"
        "H 0 0 0\n"
        "H 0 0 1\n\n"
        "B 1 2 S 30 -0.100000\n",
        encoding="utf-8",
    )
    log_text = "\n".join(
        [
            " Entering Link 101",
            " B 1 2 S 30 -0.100000",
            " Wanted a floating point number as input.",
            " Found an integer as input.",
            " Error termination via Lnk1e in l101.exe",
            " S**2 before annihilation     1.0050,   after     0.7520",
        ]
    )
    log = tmp_path / "bad_scan.log"
    log.write_text(log_text, encoding="utf-8")

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        audit = call_mcp_tool(
            process,
            "gaussian_audit_modredundant",
            {"path": str(gjf), "max_nprocshared": 52, "max_memory_gb": 120},
            1,
        )
        assert audit["status"] == "BLOCK"
        assert "modredundant_scan_initial_value_missing" in audit["blockers"]
        assert audit["modredundant_findings"][0]["line_number"] == 10
        assert "B 1 2 S 30 -0.100000" in audit["modredundant_findings"][0]["line"]

        parsed = call_mcp_tool(process, "gaussian_parse_scan", {"path": str(log)}, 2)
        parsed_payload = parsed["parsed"]
        assert parsed_payload["failure_stage"] == "input_parsing"
        assert parsed_payload["failure_link"] == "l101.exe"
        assert parsed_payload["offending_token"] == "30"
        assert "modredundant" in parsed_payload["suggested_fix"].lower()

        gated = call_mcp_tool(process, "gaussian_gate_scan", {"path": str(log)}, 3)
        assert gated["status"] == "BLOCK"
        assert "scan_input_parse_error" in gated["blockers"]

        summary = call_mcp_tool(process, "gaussian_parse_log_summary", {"path": str(log)}, 4)
        spin = summary["parsed"]["spin_diagnostics"]
        assert spin["s2_before"] == 1.005
        assert spin["s2_after"] == 0.752
        assert spin["spin_contamination"] > 0.2
        assert summary["parsed"]["error_link"] == "l101.exe"

        text_summary = call_mcp_tool(
            process,
            "gaussian_parse_log_summary",
            {"log_text": log_text},
            5,
        )
        assert text_summary["status"] == "ok"
        assert text_summary["parsed"]["spin_diagnostics"]["s2_before"] == 1.005
        assert text_summary["parsed"]["failure_stage"] == "input_parsing"
    finally:
        process.kill()


def test_gaussian_route_check_accepts_guess_read_with_geom_allcheck() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_route_check",
            {
                "route": "#p uwB97XD/def2SVP Stable=Opt Guess=Read Geom=AllCheck SCRF=(SMD,Solvent=Ethanol) SCF=(XQC,NoVarAcc) NoSymm"
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "PASS"
    assert "guess_read_without_geom_check" not in payload["warnings"]


def test_gaussian_gate_ignores_nonterminal_link9999_when_normal_termination(
    tmp_path: Path,
) -> None:
    log = tmp_path / "normal_with_history.log"
    log.write_text(
        "\n".join(
            [
                " Entering Link 9999 -- final archive step",
                " SCF Done:  E(UB3LYP) =  -100.123456 A.U. after 8 cycles",
                " Frequencies --   45.0  120.0  315.0",
                " S**2 before annihilation     2.0586,   after     2.0015",
                " Normal termination of Gaussian 16 at Thu Jul  2 08:58:19 2026.",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_gate_open_shell",
            {"path": str(log), "max_bytes": 50000000},
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "PASS"
    assert "failure_marker:link9999" not in payload["warnings"]
    assert payload["parsed"]["normal_termination"] is True
    assert payload["parsed"]["error_termination"] is False
    assert payload["parsed"]["failure_class"] == "none"


def test_gaussian_check_chk_reports_fchk_geometry_consistency(tmp_path: Path) -> None:
    chk = tmp_path / "job.chk"
    fchk = tmp_path / "job.fchk"
    log = tmp_path / "job.log"
    chk.write_bytes(b"checkpoint bytes")
    fchk.write_text(
        "Number of atoms                            I                2\n"
        "Current cartesian coordinates              R   N=           6\n"
        " 0.00000000E+00 0.00000000E+00 0.00000000E+00\n"
        " 0.00000000E+00 0.00000000E+00 7.40000000E-01\n",
        encoding="utf-8",
    )
    log.write_text("Normal termination of Gaussian 16\n", encoding="utf-8")

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_check_chk",
            {"chk_path": str(chk), "fchk_path": str(fchk), "log_path": str(log)},
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["chk"]["exists"] is True
    assert payload["fchk"]["exists"] is True
    assert payload["consistency"]["normal_termination"] is True
    assert payload["final_geometry"]["atom_count"] == 2


def test_gaussian_high_level_tools_expose_authorization_manifest_and_workfiles(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-test",
                "purpose: gaussian test",
                "operator: codex",
                "target: yzw-cluster",
                "resource_budget: small",
                "walltime_budget: 00:30:00",
                "allowed_commands:",
                "  - sinfo",
                "  - squeue",
                "  - sbatch",
                "  - scontrol show job",
                "  - sacct",
                "  - mkdir",
                "  - scp",
                "  - rsync",
                "expected_artifacts:",
                "  - log",
                "stop_condition: stop",
                "created_at: 2026-07-01T00:00:00Z",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    task_dir = tmp_path / "task_1"
    task_dir.mkdir()
    (task_dir / "input.gjf").write_text("#p hf/sto-3g sp\n\n", encoding="utf-8")
    review = tmp_path / "review.json"
    review.write_text('{"status":"ok"}', encoding="utf-8")
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "id": "task-1",
                        "name": "gaussian_task_1",
                        "local_dir": str(task_dir),
                        "remote_dir": "/home/gengzi/yzw/gaussian/task_1",
                        "node": "cn8",
                        "partition": "64cores",
                        "cpus": 64,
                        "mem": "160GB",
                        "parent": "parent_1",
                        "pre_submit_review": str(review),
                    }
                ]
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    work_root = tmp_path / "workfiles"
    indexed_task = work_root / "campaign" / "task_1"
    indexed_task.mkdir(parents=True)
    (indexed_task / "input.gjf").write_text("#p hf/sto-3g sp\n\n", encoding="utf-8")

    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        auth = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(ticket),
                "intended_actions": ["sinfo", "squeue", "sbatch", "rsync"],
                "intended_nodes": ["cn8"],
                "intended_task_prefix": "gaussian_task_",
            },
            1,
        )
        assert auth["status"] == "ok"
        assert auth["authorized"] is True
        assert "sbatch" in auth["allowed_commands"]
        assert auth["blockers"] == []
        expired_ticket = tmp_path / "expired_auth.yaml"
        expired_ticket.write_text(
            ticket.read_text(encoding="utf-8").replace(
                "expires_at: 2099-01-01T00:00:00Z",
                "expires_at: 2000-01-01T00:00:00Z",
            ),
            encoding="utf-8",
        )
        expired_auth = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(expired_ticket),
                "intended_actions": ["sbatch"],
                "intended_nodes": ["cn8"],
            },
            11,
        )
        assert expired_auth["status"] == "BLOCK"
        assert "authorization_expired" in expired_auth["blockers"]

        batch = call_mcp_tool(
            process,
            "remote_submit_gaussian_batch_from_manifest",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
                "max_submissions": 1,
            },
            2,
        )
        assert batch["status"] == "ok"
        assert batch["dry_run"] is True
        assert batch["submissions"][0]["name"] == "gaussian_task_1"
        assert batch["submissions"][0]["status"] == "planned"
        assert "#SBATCH --cpus-per-task=64" in batch["submissions"][0]["slurm_script"]
        assert batch["submissions"][0]["resource_contract"]["exclusive"] is True

        ready_task = call_mcp_tool(
            process,
            "gaussian_submit_ready_task",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
            },
            21,
        )
        assert ready_task["status"] == "ok"
        assert ready_task["submission"]["name"] == "gaussian_task_1"
        assert ready_task["submission"]["status"] == "planned"

        missing_batch = call_mcp_tool(
            process,
            "gaussian_prepare_and_submit_missing_tasks",
            {
                "target": "yzw-cluster",
                "manifest_path": str(manifest),
                "authorization_ticket_path": str(ticket),
                "dry_run": True,
            },
            22,
        )
        assert missing_batch["status"] == "ok"
        assert missing_batch["submissions"][0]["name"] == "gaussian_task_1"

        index = call_mcp_tool(
            process,
            "gaussian_index_workfiles",
            {
                "work_root": str(work_root),
                "campaign_id": "campaign",
                "remote_root": "/home/gengzi/yzw/gaussian/campaign",
            },
            3,
        )
        assert index["status"] == "ok"
        assert index["tasks"][0]["task_name"] == "task_1"
        assert index["tasks"][0]["latest_state"] == "STAGED"
        assert index["tasks"][0]["submitted_job_ids"] == []
        assert index["tasks"][0]["ready_to_submit"] is False
        assert "missing_review" in index["tasks"][0]["blockers"]
        assert index["tasks"][0]["remote_dir"].endswith("/campaign/task_1")
    finally:
        process.kill()


def test_remote_validate_compute_authorization_accepts_allowed_actions(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth_actions.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-actions",
                "target: yzw-cluster",
                "allowed_actions:",
                "  - submit_gaussian",
                "allowed_nodes:",
                "  - cn7",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(ticket),
                "intended_actions": ["submit_gaussian"],
                "intended_nodes": ["cn7"],
                "intended_task_prefix": "ni_zn_",
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["authorized"] is True
    assert payload["missing_actions"] == []
    assert payload["blockers"] == []
    assert "submit_gaussian" in payload["allowed_actions"]

    alias_ticket = tmp_path / "auth_action_alias.yaml"
    alias_ticket.write_text(
        ticket.read_text(encoding="utf-8").replace(
            "  - submit_gaussian",
            "  - submit_gaussian_slurm\n  - submit_canonical_gaussian_task",
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        alias_payload = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "yzw-cluster",
                "authorization_ticket_path": str(alias_ticket),
                "intended_actions": ["submit_gaussian"],
                "intended_nodes": ["cn7"],
            },
            1,
        )
    finally:
        process.kill()

    assert alias_payload["status"] == "ok"
    assert alias_payload["missing_actions"] == []


def test_remote_validate_compute_authorization_accepts_target_alias_default(
    tmp_path: Path,
) -> None:
    ticket = tmp_path / "auth_alias.yaml"
    ticket.write_text(
        "\n".join(
            [
                "authorization_id: gaussian-target-alias",
                "target: yzw-cluster",
                "allowed_actions:",
                "  - submit_gaussian_slurm",
                "allowed_nodes:",
                "  - cn2",
                "expires_at: 2099-01-01T00:00:00Z",
                "",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_validate_compute_authorization",
            {
                "target": "default",
                "authorization_ticket_path": str(ticket),
                "intended_actions": ["submit_gaussian_slurm"],
                "intended_nodes": ["cn2"],
                "intended_task_prefix": "ni_zn_",
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["authorized"] is True
    assert payload["target"] == "default"
    assert payload["resolved_target"] == "yzw-cluster"
    assert payload["blockers"] == []


def test_gaussian_rewrite_link0_resources_updates_all_link1_sections(
    tmp_path: Path,
) -> None:
    source = tmp_path / "source.gjf"
    output = tmp_path / "fixed.gjf"
    source.write_text(
        "%chk=a.chk\n%nprocshared=104\n%mem=240GB\n#p wb97xd/def2tzvp opt\n\n"
        "title\n\n0 1\nH 0 0 0\n\n--Link1--\n"
        "%chk=a.chk\n%nprocshared=104\n%mem=240GB\n#p wb97xd/def2tzvp freq geom=check guess=read\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_rewrite_link0_resources",
            {
                "input_path": str(source),
                "output_path": str(output),
                "nprocshared": 64,
                "mem": "240GB",
                "apply_to_all_link1_sections": True,
                "validate_after_write": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["section_count"] == 2
    assert [change["old"]["nprocshared"] for change in payload["changes"]] == ["104", "104"]
    assert [change["new"]["nprocshared"] for change in payload["changes"]] == ["64", "64"]
    assert output.read_text(encoding="utf-8").count("%nprocshared=64") == 2
    assert "#p wb97xd/def2tzvp freq geom=check guess=read" in output.read_text(encoding="utf-8")


def test_remote_gaussian_progress_summarizes_scheduler_and_log_text() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_gaussian_progress",
            {
                "target": "fixture",
                "job_ids": ["40870"],
                "include_scheduler": True,
                "include_log_stage": True,
                "fixture_squeue_stdout": (
                    "40870|104cores|ni_zn_conf2|gengzi|RUNNING|10:00|1|cn10|"
                    "/home/gengzi/yzw/gaussian/task\n"
                ),
                "fixture_log_text_by_job_id": {
                    "40870": " Entering Link 1 = l502.exe\n Cycle 12  E= -123.4\n"
                    " Step number 4 out of a maximum of 50\n",
                },
                "fixture_stderr_by_job_id": {"40870": ""},
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["jobs"][0]["job_id"] == "40870"
    assert payload["jobs"][0]["scheduler_state"] == "RUNNING"
    assert payload["jobs"][0]["log_stage"]["current_link"] == "l502.exe"
    assert payload["jobs"][0]["log_stage"]["scf_cycle"] == 12
    assert payload["jobs"][0]["log_stage"]["opt_step"] == 4
    assert payload["jobs"][0]["stderr_empty"] is True


def test_remote_gaussian_progress_discovers_log_from_scheduler_workdir(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_gaussian_task"
    workdir.mkdir()
    (workdir / "task.log").write_text(
        " Entering Link 1 = l401.exe\n"
        " Cycle 11 Pass 1 IDiag 1\n"
        " SCF Done:  E(UB3LYP) = -123.456 A.U. after 11 cycles\n",
        encoding="utf-8",
    )
    (workdir / "gaussian.40944.err").write_text("", encoding="utf-8")
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_gaussian_progress",
            {
                "target": "fixture",
                "job_ids": ["40944"],
                "include_scheduler": True,
                "include_log_stage": True,
                "fixture_squeue_stdout": (
                    f"40944|52cores2|ni_zn_task|gengzi|RUNNING|10:00|1|cn2|{workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    job = payload["jobs"][0]
    assert job["workdir"] == str(workdir)
    assert job["log_path"].endswith("task.log")
    assert job["log_stage"]["current_link"] == "l401.exe"
    assert job["log_stage"]["scf_cycle"] == 11
    assert job["stderr_empty"] is True


def test_gaussian_index_workfiles_merges_scheduler_state(tmp_path: Path) -> None:
    task = tmp_path / "ni_zn_phenethyl_reduced_cbr_relaxed_scan"
    task.mkdir()
    (task / "ni_zn_phenethyl_reduced_cbr_relaxed_scan.gjf").write_text(
        "#p wb97xd/def2svp sp\n\nscan\n\n0 1\nH 0 0 0\n\n",
        encoding="utf-8",
    )
    remote_root = "/home/gengzi/yzw/gaussian/project"
    remote_dir = f"{remote_root}/ni_zn_phenethyl_reduced_cbr_relaxed_scan"
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_index_workfiles",
            {
                "work_root": str(tmp_path),
                "remote_root": remote_root,
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    "40913|52cores2|ni_zn_phenethyl_reduced_cbr_relaxed_scan|gengzi|"
                    f"RUNNING|1:00|1|cn2|{remote_dir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    indexed = payload["tasks"][0]
    assert indexed["latest_state"] == "RUNNING"
    assert indexed["submitted_job_ids"] == ["40913"]
    assert indexed["ready_to_submit"] is False
    assert "missing_review" not in indexed["blockers"]


def test_sixth_wave_mcp_servers_list_expected_tools() -> None:
    expected = {
        "codex-ops": {
            "codex_ops_profile",
            "codex_ops_list_mcp_config",
            "codex_ops_list_skills",
            "codex_ops_check_wrapper",
            "codex_ops_read_config_snippet",
        },
        "ml-train": {
            "ml_train_profile",
            "ml_train_mlflow_version",
            "ml_train_create_run_manifest",
            "ml_train_inspect_metrics",
            "ml_train_checkpoint_summary",
        },
        "knowledge-claim": {
            "knowledge_claim_profile",
            "knowledge_claim_validate_evidence_record",
            "knowledge_claim_create_claim_candidate",
            "knowledge_claim_check_claim_boundary",
            "knowledge_claim_negative_result_pack",
        },
        "report-render": {
            "report_render_profile",
            "report_render_markdown_to_html",
            "report_render_latex_smoke",
            "report_render_pdf_smoke",
            "report_render_bundle_manifest",
        },
        "notebook-experiment": {
            "notebook_experiment_profile",
            "notebook_create_minimal",
            "notebook_execute",
            "notebook_export_html",
            "notebook_clean_outputs",
        },
    }

    for server, expected_tools in expected.items():
        process = start_mcp_server(server)
        try:
            initialize_mcp(process)
            response = mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            tool_names = {tool["name"] for tool in response["result"]["tools"]}

            assert expected_tools.issubset(tool_names)
        finally:
            process.kill()


def test_gaussian_workbench_mcp_servers_list_expected_tools() -> None:
    expected = {
        "qc-workflow": {
            "qc_workflow_profile",
            "qc_workflow_manifest_create",
            "qc_workflow_manifest_validate",
            "qc_workflow_next_batch",
            "qc_workflow_lineage_export",
        },
        "reaction-profile": {
            "reaction_profile_profile",
            "reaction_profile_from_gaussian_gates",
            "reaction_profile_energy_table",
            "reaction_profile_missing_nodes",
            "reaction_profile_plot_data",
        },
        "spectroscopy": {
            "spectroscopy_profile",
            "spectroscopy_parse_gaussian_freq",
            "spectroscopy_broaden_ir",
            "spectroscopy_export_xy",
            "spectroscopy_compare_experiment",
        },
        "method-advisor": {
            "method_advisor_profile",
            "method_advisor_audit_gaussian_route",
            "method_advisor_recommend_basis",
            "method_advisor_resource_risk",
            "method_advisor_missing_evidence",
        },
    }

    for server, expected_tools in expected.items():
        process = start_mcp_server(server)
        try:
            initialize_mcp(process)
            response = mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )
            tool_names = {tool["name"] for tool in response["result"]["tools"]}

            assert expected_tools.issubset(tool_names)
        finally:
            process.kill()


def test_gaussian_expert_mcp_renders_parses_gates_and_recovers(tmp_path: Path) -> None:
    gjf = tmp_path / "water_opt_freq.gjf"
    log = tmp_path / "water_opt_freq.log"
    log.write_text(
        "\n".join(
            [
                " Entering Gaussian System",
                " SCF Done:  E(RB3LYP) =  -76.4000000000     A.U. after   10 cycles",
                " Optimization completed.",
                " Frequencies --   1600.0000  3700.0000  3800.0000",
                " Normal termination of Gaussian 16",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        rendered = call_mcp_tool(
            process,
            "gaussian_render_opt_freq",
            {
                "output_path": str(gjf),
                "method": "B3LYP",
                "basis": "6-31G(d)",
                "title": "water opt freq",
                "charge": 0,
                "multiplicity": 1,
                "coordinates": "O 0 0 0\nH 0 0 0.96\nH 0.91 0 -0.24",
                "checkpoint": "water.chk",
                "memory": "2GB",
                "nprocshared": 2,
            },
            1,
        )
        assert rendered["status"] == "ok"
        assert Path(rendered["path"]).exists()
        assert "# opt freq B3LYP/6-31G(d)" in gjf.read_text(encoding="utf-8")
        assert rendered["scheduler_completed"] is None
        assert rendered["gaussian_normal_termination"] is None
        assert rendered["publication_ready"] is False
        assert rendered["can_promote_to_success"] is False

        parsed = call_mcp_tool(process, "gaussian_parse_opt_freq", {"path": str(log)}, 2)
        assert parsed["status"] == "ok"
        assert parsed["gaussian_normal_termination"] is True
        assert parsed["parsed"]["last_scf_energy_hartree"] == -76.4
        assert parsed["parsed"]["imaginary_frequency_count"] == 0
        assert parsed["can_promote_to_success"] is False

        gate = call_mcp_tool(process, "gaussian_gate_minimum", {"path": str(log)}, 3)
        assert gate["status"] == "PASS"
        assert gate["scientific_gate_status"] == "PASS"
        assert gate["gaussian_normal_termination"] is True
        assert gate["publication_ready"] is False

        failure = call_mcp_tool(
            process,
            "gaussian_classify_error",
            {"log_text": "Error termination via Lnk1e in l9999.exe"},
            4,
        )
        assert failure["status"] == "ok"
        assert failure["failure_class"] in {"link9999", "unknown_failure"}

        recovery = call_mcp_tool(
            process,
            "gaussian_recovery_plan",
            {"failure_class": "scf_convergence", "path": str(log)},
            5,
        )
        assert recovery["status"] == "ok"
        assert recovery["options"]
        assert recovery["can_promote_to_success"] is False
    finally:
        process.kill()


def test_gaussian_checkpoint_tools_block_when_required_files_or_commands_missing(
    tmp_path: Path,
) -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_formchk",
            {
                "backend": "local",
                "chk_path": str(tmp_path / "missing.chk"),
                "fchk_path": str(tmp_path / "missing.fchk"),
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "missing_input" in payload["blockers"]
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_gaussian_input_audit_accepts_checkpoint_only_inputs() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_audit_input",
            {
                "text": "%chk=parent.chk\n#p wb97xd/def2tzvp geom=allcheck guess=read stable=opt\n\nTitle\n\n"
            },
            1,
        )
        assert payload["status"] == "ok"
        assert payload["blockers"] == []
        assert payload["checkpoint_geometry"] is True
        assert payload["checkpoint_charge_multiplicity"] is True
    finally:
        process.kill()


def test_gaussian_modredundant_scan_accepts_explicit_scan_line_without_initial_value_block() -> (
    None
):
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_audit_modredundant",
            {"text": "B 1 18 5.859779 S 15 -0.100000"},
            1,
        )
        assert payload["status"] == "ok"
        assert payload["blockers"] == []
        assert payload["modredundant_findings"] == []
    finally:
        process.kill()


def test_gaussian_log_summary_reports_wavefunction_stability() -> None:
    process = start_mcp_server("gaussian")
    text = "The wavefunction is stable under the perturbations considered.\nNormal termination of Gaussian 16\n"
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_parse_log_summary",
            {"log_text": text},
            1,
        )
        assert payload["status"] == "ok"
        assert payload["parsed"]["normal_termination"] is True
        assert payload["parsed"]["wavefunction_stability"]["checked"] is True
        assert payload["parsed"]["wavefunction_stability"]["stable"] is True
    finally:
        process.kill()


def test_remote_node_status_marks_fixture_idle_all_cpus_free_as_full_node_eligible() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn2|idle|52|0/52/0/52|none\n"
                    "cn7|idle|52|0/52/0/52|none\n"
                    "cn8|idle|64|0/64/0/64|none\n"
                    "cn9|idle|64|0/64/0/64|none\n"
                    "cn10|idle|104|0/104/0/104|none\n"
                    "master|idle|52|0/52/0/52|none\n"
                ),
                "dedupe": True,
                "full_node_only": True,
            },
            1,
        )
        assert [node["node"] for node in payload["nodes"]] == [
            "cn2",
            "cn7",
            "cn8",
            "cn9",
            "cn10",
            "master",
        ]
        assert all(node["eligible_for_full_node_submit"] is True for node in payload["nodes"])
    finally:
        process.kill()


def test_gaussian_remote_slurm_smoke_requires_authorization_ticket() -> None:
    process = start_mcp_server("gaussian")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "gaussian_remote_slurm_smoke",
            {"target": "default", "node": "cn7", "partition": "compute", "timeout_seconds": 30},
        )

        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
        assert payload["scheduler_completed"] is False
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_remote_gaussian_submit_requires_authorization_ticket(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "job.gjf").write_text(
        "# sp hf/sto-3g\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n", encoding="utf-8"
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_gaussian_slurm",
            {
                "backend": "local",
                "workdir": str(bundle),
                "input_file": "job.gjf",
                "job_name": "gaussian-test",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_remote_gaussian_submit_slurm_consumes_resource_contract(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    ticket = tmp_path / "authorization.yaml"
    ticket.write_text("purpose: gaussian fixture submit\n", encoding="utf-8")
    (bundle / "job.gjf").write_text(
        "%nprocshared=52\n%mem=120GB\n# sp hf/sto-3g\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_gaussian_slurm",
            {
                "backend": "local",
                "workdir": str(bundle),
                "input_file": "job.gjf",
                "job_name": "gaussian-test",
                "authorization_ticket_path": str(ticket),
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "partition": "52cores2",
                },
                "dry_run": True,
                "render_only": True,
            },
            1,
        )
    finally:
        process.kill()

    script = payload["submission"]["script_text"]
    assert payload["status"] == "dry_run"
    assert not (bundle / "gaussian.sbatch").exists()
    assert payload["resource_contract"]["consumed_fields"] == [
        "cpus_per_task",
        "exclusive",
        "mem",
        "nodes",
        "ntasks",
        "partition",
    ]
    assert "#SBATCH --partition=52cores2" in script
    assert "#SBATCH --nodes=1" in script
    assert "#SBATCH --ntasks=1" in script
    assert "#SBATCH --cpus-per-task=52" in script
    assert "#SBATCH --mem=120GB" in script
    assert "#SBATCH --exclusive" in script
    assert "--cpus-per-task=52" in payload["submission"]["command_preview"]
    assert "--mem=120GB" in payload["submission"]["command_preview"]
    assert "--exclusive" in payload["submission"]["command_preview"]


def test_remote_gaussian_submit_slurm_accepts_resource_nodelist(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    ticket = tmp_path / "authorization.yaml"
    ticket.write_text("purpose: gaussian fixture submit\n", encoding="utf-8")
    (bundle / "job.gjf").write_text(
        "%nprocshared=52\n%mem=120GB\n# sp hf/sto-3g\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_gaussian_slurm",
            {
                "backend": "local",
                "workdir": str(bundle),
                "input_file": "job.gjf",
                "job_name": "gaussian-test-cn2",
                "authorization_ticket_path": str(ticket),
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "partition": "52cores2",
                    "nodelist": "cn2",
                    "exclusive": True,
                },
                "dry_run": True,
                "render_only": True,
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "dry_run"
    assert "nodelist" in payload["resource_contract"]["consumed_fields"]
    assert payload["resource_contract"]["resources"]["nodelist"] == "cn2"
    assert "#SBATCH --nodelist=cn2" in payload["submission"]["script_text"]
    assert "--nodelist=cn2" in payload["submission"]["command_preview"]


def test_remote_canonical_gaussian_submit_selects_authorized_node_and_writes_provenance(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        blocked = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": "h2_sp",
                "task_family": "sp",
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|mixed|64|32/0/32/64|\n",
            },
            1,
        )
        assert blocked["status"] == "BLOCK"
        assert blocked["blockers"] == ["authorization_ticket_required"]
        assert blocked["preflight"]["status"] == "PASS"

        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "task_family": "sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7", "cn9"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|mixed|64|32/0/32/64|\n",
                "fixture_squeue_stdout": "40700|64cores|other|yangz|RUNNING|1:00|1|cn9|/tmp/other\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            2,
        )

        script = workdir / "chem_compute_gaussian_submit.sbatch"
        provenance = workdir / "chem_compute_gaussian_provenance.json"
        assert payload["status"] == "submitted"
        assert payload["job_id"] == "40801"
        assert payload["node"] == "cn7"
        assert payload["partition"]
        assert payload["preflight"]["status"] == "PASS"
        assert payload["resource_contract"]["status"] == "PASS"
        assert payload["active_conflict"]["status"] == "PASS"
        assert payload["link0_check"]["status"] == "PASS"
        assert payload["post_submit_verification"]["status"] == "SKIP"
        assert "--nodelist=cn7" in payload["submission"]["command_preview"]
        assert "--cpus-per-task=52" in payload["submission"]["command_preview"]
        assert "--mem=120GB" in payload["submission"]["command_preview"]
        assert "--exclusive" in payload["submission"]["command_preview"]
        script_text = script.read_text(encoding="utf-8")
        assert f"#SBATCH --chdir={workdir}" in script_text
        assert "#SBATCH --ntasks=1" in script_text
        assert "#SBATCH --cpus-per-task=52" in script_text
        assert "#SBATCH --mem=120GB" in script_text
        assert "#SBATCH --exclusive" in script_text
        assert "module load 'Gaussian/16.A03'" in script_text
        assert "'g16' < 'h2.gjf' > 'h2.log'" in script_text
        assert b"\r\n" not in script.read_bytes()
        assert b"\r\n" not in provenance.read_bytes()
        provenance_payload = json.loads(provenance.read_text(encoding="utf-8"))
        assert provenance_payload["engine"] == "gaussian"
        assert provenance_payload["logical_task_id"] == "h2_sp"
        assert provenance_payload["job_id"] == "40801"
        assert provenance_payload["node"] == "cn7"
        assert provenance_payload["runtime"]["cpus_per_task"] == 52
        assert provenance_payload["runtime"]["memory"] == "120GB"
        assert provenance_payload["runtime"]["exclusive"] is True
        assert provenance_payload["scheduler_completed"] is False
        assert provenance_payload["publication_ready"] is False
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_returns_structured_blockers_for_bad_state() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "target": "yzw-cluster",
                "backend": "slurm",
                "workdir": r"D:\Program Files\Yangclaw\workspace\missing_gaussian_automation",
                "logical_task_id": "probe",
                "task_family": "gaussian",
                "timeout_seconds": 1,
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "node_selection_failed" in payload["blockers"]
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["preflight"]["status"] == "BLOCK"
        assert payload["node_strategy"]["status"] == "blocked"
        assert payload["job_id"] is None
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_accepts_layout_policy_workdir(
    tmp_path: Path,
) -> None:
    logical_task_id = "ni_zn_phenethyl_neutral_adsorbed_opt_freq"
    stage_id = "attempt_0001"
    run_id = "node_resume_20260630"
    workdir = (
        tmp_path
        / "gaussian"
        / "projects"
        / "project_a"
        / "campaign_a"
        / logical_task_id
        / stage_id
        / run_id
    )
    input_dir = workdir / "input"
    input_dir.mkdir(parents=True)
    (input_dir / f"{logical_task_id}.gjf").write_text(
        "%nprocshared=52\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "stage_id": stage_id,
                "run_id": run_id,
                "naming_policy": "campaign_logical_task_stage_run",
                "input_file": f"input/{logical_task_id}.gjf",
                "task_family": "opt_freq",
                "authorized_nodes": ["cn7"],
                "resources": {"cpus_per_task": 52, "nprocshared": 52},
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["authorization_ticket_required"]
        assert payload["preflight"]["status"] == "PASS"
        canonical = payload["preflight"]["canonical_directory"]
        assert canonical["status"] == "PASS"
        assert canonical["actual_task_name"] == logical_task_id
        assert canonical["actual_stage_name"] == stage_id
        assert canonical["actual_name"] == run_id
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_auto_accepts_planned_layout_workdir(
    tmp_path: Path,
) -> None:
    logical_task_id = "ni_zn_phenethyl_neutral_adsorbed_opt_freq"
    stage_id = "attempt_0001"
    run_id = "node_resume_20260630"
    workdir = (
        tmp_path
        / "gaussian"
        / "projects"
        / "project_a"
        / "campaign_a"
        / logical_task_id
        / stage_id
        / run_id
    )
    input_dir = workdir / "input"
    input_dir.mkdir(parents=True)
    (input_dir / f"{logical_task_id}.gjf").write_text(
        "%nprocshared=52\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "logical_task_id": logical_task_id,
                "stage_id": stage_id,
                "run_id": run_id,
                "input_file": f"input/{logical_task_id}.gjf",
                "task_family": "opt_freq",
                "authorized_nodes": ["cn7"],
                "resources": {"cpus_per_task": 52, "nprocshared": 52},
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert payload["blockers"] == ["authorization_ticket_required"]
        assert payload["preflight"]["status"] == "PASS"
        canonical = payload["preflight"]["canonical_directory"]
        assert canonical["status"] == "PASS"
        assert canonical["naming_policy"] == "campaign_logical_task_stage_run"
        assert canonical["actual_task_name"] == logical_task_id
        assert canonical["actual_stage_name"] == stage_id
        assert canonical["actual_name"] == run_id
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_rejects_unknown_resource_fields(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                    "unused_scheduler_knob": "silently-dangerous",
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "resource_contract_failed" in payload["blockers"]
        assert payload["resource_contract"]["unknown_fields"] == ["unused_scheduler_knob"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_blocks_link0_nproc_mismatch(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=1\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "link0_resource_mismatch" in payload["blockers"]
        assert "link0_nprocshared_mismatch" in payload["link0_check"]["blockers"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_allows_authorized_pending_queue_with_split_resources(
    tmp_path: Path,
) -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    ledger = tmp_path / "recovery_lineage.json"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn10"],
                "partition_candidates": ["104cores"],
                "queue_allowed": True,
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "slurm_allocated_cpus": 104,
                    "gaussian_nprocshared": 64,
                    "mem": "240GB",
                    "partition": "104cores",
                    "exclusive": True,
                    "account": "yimin",
                },
                "supersedes_job_ids": ["40857"],
                "recovery_reason": "Gaussian rejected nprocshared=104; fixed Link0 to nprocshared=64",
                "local_or_remote_ledger_path": str(ledger),
                "fixture_sinfo_stdout": "cn10|alloc|104|104/0/0/104|\n",
                "fixture_squeue_stdout": "40655|104cores|vasp|gengzi|RUNNING|1:00|1|cn10|/other\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=64\n%mem=240GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40870\n",
                "fixture_scontrol_stdout": (
                    f"JobId=40870 JobName=h2_sp JobState=PENDING Partition=104cores "
                    f"NodeList=(null) ReqNodeList=cn10 NumNodes=1-1 NumCPUs=104 NumTasks=1 "
                    f"MinCPUsNode=104 OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "submitted"
    assert payload["node_strategy"]["queue_allowed"] is True
    assert payload["runtime"]["cpus_per_task"] == 104
    assert payload["runtime"]["nprocshared"] == 64
    assert payload["link0_check"]["status"] == "PASS"
    assert "--cpus-per-task=104" in payload["submission"]["command_preview"]
    assert payload["post_submit_verification"]["status"] == "PASS"
    assert ledger.exists()
    lineage = json.loads(ledger.read_text(encoding="utf-8"))
    assert lineage["entries"][0]["supersedes_job_ids"] == ["40857"]
    assert lineage["entries"][0]["replacement_job_id"] == "40870"


def test_remote_canonical_gaussian_submit_accepts_equivalent_memory_aliases() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_alias"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_alias",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "partition_candidates": ["52cores2"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "slurm_allocated_cpus": 52,
                    "gaussian_nprocshared": 52,
                    "mem": "120G",
                    "memory": "120GB",
                    "walltime": "1-00:00:00",
                    "partition": "52cores2",
                    "exclusive": True,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|52cores2\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=120GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40871\n",
                "fixture_scontrol_stdout": (
                    f"JobId=40871 JobName=h2_alias JobState=RUNNING Partition=52cores2 "
                    f"NodeList=cn7 NumNodes=1 NumCPUs=52 NumTasks=1 MinCPUsNode=52 "
                    f"OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "submitted"
    assert "conflicting_memory_aliases" not in payload["resource_contract"]["blockers"]
    assert payload["runtime"]["memory"] == "120GB"


def test_remote_canonical_gaussian_submit_suggests_site_module_on_load_failure() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_module"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_module",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "partition_candidates": ["52cores2"],
                "module": "g16",
                "executable": "g16",
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "gaussian_nprocshared": 52,
                    "mem": "120GB",
                    "partition": "52cores2",
                    "exclusive": True,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|52cores2\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=120GB\n#p hf/sto-3g sp\n",
                "fixture_module_probe_exit_code": 1,
                "fixture_module_probe_stderr": 'The following module(s) are unknown: "g16"\n',
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "BLOCK"
    assert "module_preflight_failed" in payload["blockers"]
    assert "Gaussian/16.A03" in payload["module_preflight"]["suggested_modules"]


def test_remote_canonical_gaussian_submit_defaults_to_compact_payload() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_compact"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_compact",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "partition_candidates": ["52cores2"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "gaussian_nprocshared": 52,
                    "mem": "120GB",
                    "partition": "52cores2",
                    "exclusive": True,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|52cores2\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=120GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40872\n",
                "fixture_scontrol_stdout": (
                    f"JobId=40872 JobName=h2_compact JobState=RUNNING Partition=52cores2 "
                    f"NodeList=cn7 NumNodes=1 NumCPUs=52 NumTasks=1 MinCPUsNode=52 "
                    f"OverSubscribe=NO Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "submitted"
    assert payload["payload_mode"] == "compact"
    assert payload["provenance_path"].endswith("chem_compute_gaussian_provenance.json")
    assert "logical_task_id" not in payload["provenance"]
    assert "runtime" not in payload["provenance"]
    assert "command_preview" in payload["submission"]
    assert "execution" not in payload["submission"]
    assert "cat >" not in payload["submission"]["command_preview"]


def test_remote_canonical_gaussian_submit_blocks_active_workdir_conflict(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_squeue_stdout": f"40800|52cores|h2_sp|yangz|RUNNING|0:01|1|cn7|{workdir}\n",
            },
            1,
        )
        assert payload["status"] == "BLOCK"
        assert "active_workdir_conflict" in payload["blockers"]
        assert payload["active_conflict"]["conflicts"][0]["job_id"] == "40800"
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_reviews_post_submit_cpu_mismatch(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(workdir).replace("\\", "/"),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{str(workdir).replace(chr(92), '/')}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp Partition=52cores2 NodeList=cn7 "
                    "NumNodes=1 NumCPUs=1 NumTasks=1 OverSubscribe=OK "
                    f"Command={str(workdir / 'chem_compute_gaussian_submit.sbatch').replace(chr(92), '/')} "
                    f"WorkDir={str(workdir).replace(chr(92), '/')}\n"
                ),
            },
            2,
        )
        assert payload["status"] == "REVIEW"
        assert "post_submit_verification_failed" in payload["blockers"]
        post_submit = payload["post_submit_verification"]
        assert post_submit["status"] == "BLOCK"
        assert "post_submit_num_cpus_mismatch" in post_submit["blockers"]
        assert "post_submit_exclusive_not_enforced" in post_submit["blockers"]
        assert payload["job_id"] == "40801"
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_passes_post_submit_resource_verification() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                    "account": "chem",
                    "qos": "normal",
                    "output": "slurm.%j.out",
                    "error": "slurm.%j.err",
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp Partition=52cores2 NodeList=cn7 "
                    "NumNodes=1 NumCPUs=52 NumTasks=1 OverSubscribe=NO "
                    f"Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            2,
        )
        assert payload["status"] == "submitted"
        assert payload["post_submit_verification"]["status"] == "PASS"
        command_preview = payload["submission"]["command_preview"]
        assert "--cpus-per-task=52" in command_preview
        assert "--mem=120GB" in command_preview
        assert "--exclusive" in command_preview
        assert "--account=chem" in command_preview
        assert "--qos=normal" in command_preview
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_blocks_invalid_module_before_sbatch() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "module": "gaussian",
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_module_probe_exit_code": 1,
                "fixture_module_probe_stderr": "Lmod has detected the following error: module not found\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            2,
        )

        assert payload["status"] == "BLOCK"
        assert "module_preflight_failed" in payload["blockers"]
        assert payload["module_preflight"]["status"] == "BLOCK"
        assert payload["job_id"] is None
        assert "submission" not in payload
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_expands_default_scratch_root(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "h2_sp"
    workdir.mkdir(parents=True)
    (workdir / "h2.gjf").write_text(
        "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n\nh2\n\n0 1\nH 0 0 0\nH 0 0 0.74\n\n",
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
            },
            1,
        )
        script_text = (workdir / "chem_compute_gaussian_submit.sbatch").read_text(encoding="utf-8")

        assert payload["status"] == "submitted"
        assert b"\r\n" not in (workdir / "chem_compute_gaussian_submit.sbatch").read_bytes()
        assert "GAUSS_SCRDIR='$HOME/gaussian_scratch'" not in script_text
        assert 'export GAUSS_SCRDIR="$HOME/gaussian_scratch"/$USER/$SLURM_JOB_ID' in script_text
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_accepts_pending_job_requested_node() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp JobState=PENDING Partition=52cores2 "
                    "NodeList=(null) ReqNodeList=cn7 NumNodes=1 NumCPUs=52 NumTasks=1 "
                    "MinCPUsNode=52 OverSubscribe=NO "
                    f"Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            2,
        )

        assert payload["status"] == "submitted"
        post_submit = payload["post_submit_verification"]
        assert post_submit["status"] == "PASS"
        assert post_submit["actual"]["JobState"] == "PENDING"
        assert "post_submit_node_mismatch" not in post_submit["blockers"]
    finally:
        process.kill()


def test_remote_canonical_gaussian_submit_accepts_pending_num_nodes_range() -> None:
    workdir = "/home/gengzi/yzw/gaussian/test/h2_sp"
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_submit_canonical_gaussian_task",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": workdir,
                "input_file": "h2.gjf",
                "logical_task_id": "h2_sp",
                "authorization_ticket": "TEST-GAUSSIAN-SUBMIT",
                "authorized_nodes": ["cn7"],
                "resources": {
                    "nodes": 1,
                    "ntasks": 1,
                    "cpus_per_task": 52,
                    "mem": "120GB",
                    "exclusive": True,
                    "nprocshared": 52,
                },
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
                "fixture_preflight_stdout": f"__WORKDIR__|{workdir}\nh2.gjf\n",
                "fixture_link0_text": "%nprocshared=52\n%mem=100GB\n#p hf/sto-3g sp\n",
                "fixture_sbatch_stdout": "Submitted batch job 40801\n",
                "fixture_scontrol_stdout": (
                    "JobId=40801 JobName=h2_sp JobState=PENDING Partition=52cores2 "
                    "NodeList=(null) ReqNodeList=cn7 NumNodes=1-1 NumCPUs=52 NumTasks=1 "
                    "MinCPUsNode=52 OverSubscribe=NO "
                    f"Command={workdir}/chem_compute_gaussian_submit.sbatch "
                    f"WorkDir={workdir}\n"
                ),
            },
            2,
        )

        assert payload["status"] == "submitted"
        post_submit = payload["post_submit_verification"]
        assert post_submit["status"] == "PASS"
        assert "post_submit_num_nodes_mismatch" not in post_submit["blockers"]
    finally:
        process.kill()


def test_remote_gaussian_adapt_node_resume_package_writes_resource_variants(
    tmp_path: Path,
) -> None:
    package_dir = tmp_path / "node_resume"
    manifests = package_dir / "manifests"
    manifests.mkdir(parents=True)
    package = package_dir / "node_resume_submission_package.json"
    package.write_text(
        json.dumps(
            {
                "tasks": [
                    {
                        "task_id": "a",
                        "resources": {
                            "partition": "104cores",
                            "cpus_per_task": 104,
                            "exclusive": True,
                            "memory": "240GB",
                            "nprocshared": 64,
                        },
                        "gjf_text": "%nprocshared=64\n#p b3lyp/6-31g(d) sp\n",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    (manifests / "a.dry_run_manifest.json").write_text(
        json.dumps(
            {
                "scheduler": {
                    "partition": "104cores",
                    "cpus_per_task": 104,
                    "memory": "240GB",
                },
                "input": "%nprocshared=64\n",
            }
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_gaussian_adapt_node_resume_package",
            {
                "package_path": str(package),
                "output_dir": str(tmp_path / "variants"),
                "node_classes": ["52", "64"],
            },
            1,
        )
        assert payload["status"] == "ok"
        assert len(payload["outputs"]) == 2
        variant_52 = Path(payload["outputs"][0]["package_path"])
        adapted = json.loads(variant_52.read_text(encoding="utf-8"))
        resources = adapted["tasks"][0]["resources"]
        assert resources["partition"] == "52cores"
        assert resources["cpus_per_task"] == 52
        assert resources["memory"] == "120GB"
        assert "%nprocshared=52" in adapted["tasks"][0]["gjf_text"]
        assert adapted["chem_compute_resource_adaptation"]["publication_ready"] is False
        adapted_manifest = json.loads(
            (variant_52.parent / "manifests" / "a.dry_run_manifest.json").read_text(
                encoding="utf-8"
            )
        )
        assert adapted_manifest["scheduler"]["partition"] == "52cores"
        assert adapted_manifest["scheduler"]["cpus_per_task"] == 52
        assert (variant_52.parent / "gaussian_node_resource_adaptation_provenance.json").exists()
    finally:
        process.kill()


def test_remote_task_layout_policy_keeps_shared_shape_and_engine_differences(
    tmp_path: Path,
) -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        profile = call_mcp_tool(
            process,
            "remote_task_layout_profile",
            {"remote_root": "/home/gengzi/yzw"},
            1,
        )
        assert profile["status"] == "ok"
        assert profile["shared_layout"]["observed_top_level"]["vasp"] == "/home/gengzi/yzw/vasp"
        assert "POTCAR" in profile["engine_profiles"]["vasp"]["input_roles"]
        assert "*.gjf" in profile["engine_profiles"]["gaussian"]["input_roles"]
        assert "trajectory" in profile["engine_profiles"]["md"]["output_roles"]
        assert "checkpoint" in profile["engine_profiles"]["ml"]["output_roles"]

        planned = call_mcp_tool(
            process,
            "remote_task_path_plan",
            {
                "engine": "gaussian",
                "remote_root": "/home/gengzi/yzw",
                "project_id": "benzaldehyde rxn",
                "campaign_id": "screen 01",
                "logical_task_id": "h2 opt freq",
                "stage_id": "opt freq",
                "run_id": "run 001",
            },
            2,
        )
        assert planned["status"] == "ok"
        assert planned["plan"]["workdir"] == (
            "/home/gengzi/yzw/gaussian/projects/"
            "benzaldehyde_rxn/screen_01/h2_opt_freq/opt_freq/run_001"
        )
        assert planned["plan"]["directories"]["input"].endswith("/input")

        audit = call_mcp_tool(
            process,
            "remote_task_path_audit",
            {
                "backend": "remote",
                "engine": "gaussian",
                "remote_root": "/home/gengzi/yzw",
                "project_id": "benzaldehyde rxn",
                "campaign_id": "screen 01",
                "logical_task_id": "h2 opt freq",
                "stage_id": "opt freq",
                "run_id": "run 001",
                "workdir": planned["plan"]["workdir"],
                "fixture_stdout": "input|dir|1|/x/input\nsubmit|dir|0|/x/submit\n",
            },
            3,
        )
        assert audit["status"] == "BLOCK"
        assert any(
            item["code"] == "layout.required_directory_missing" for item in audit["findings"]
        )

        local_root = tmp_path / "remote_root"
        blocked = call_mcp_tool(
            process,
            "remote_task_materialize_dirs",
            {
                "backend": "local",
                "engine": "vasp",
                "remote_root": str(local_root),
                "logical_task_id": "static h2",
            },
            4,
        )
        assert blocked["status"] == "BLOCK"
        assert blocked["blockers"] == ["authorization_ticket_required"]

        materialized = call_mcp_tool(
            process,
            "remote_task_materialize_dirs",
            {
                "backend": "local",
                "engine": "vasp",
                "remote_root": str(local_root),
                "project_id": "project a",
                "campaign_id": "campaign a",
                "logical_task_id": "static h2",
                "stage_id": "static",
                "run_id": "run 001",
                "authorization_ticket": "TEST-LAYOUT",
            },
            5,
        )
        assert materialized["status"] == "ok"
        manifest_path = Path(materialized["manifest_path"])
        assert manifest_path.exists()
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        assert manifest["engine"] == "vasp"
        assert manifest["publication_ready"] is False
        assert (Path(materialized["plan"]["plan"]["directories"]["input"])).is_dir()
    finally:
        process.kill()


def test_structure_gaussian_helpers_use_rdkit_to_write_coordinates(tmp_path: Path) -> None:
    xyz = tmp_path / "ethanol.xyz"
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_from_smiles",
            {
                "smiles": "CCO",
                "output_path": str(xyz),
                "output_format": "xyz",
                "embed_3d": True,
                "optimize": True,
            },
            1,
        )
        assert payload["status"] == "ok"
        assert payload["atom_count"] >= 3
        assert xyz.exists()
        assert payload["can_promote_to_success"] is False

        checked = call_mcp_tool(
            process,
            "structure_check_connectivity",
            {"structure_path": str(xyz), "input_format": "xyz"},
            2,
        )
        assert checked["status"] in {"ok", "WARN", "REVIEW"}
        assert checked["atom_count"] >= 3
    finally:
        process.kill()


def test_authorization_mcp_can_create_and_check_ticket(tmp_path: Path) -> None:
    process = start_mcp_server("authorization")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "authorization_create_ticket",
                    "arguments": {
                        "ticket_id": "TEST-AUTH-0001",
                        "ticket_root": str(tmp_path),
                        "purpose": "pytest smoke",
                        "operator": "pytest",
                        "target": "local",
                        "resource_budget": "no external compute",
                        "walltime_budget": "PT5M",
                        "allowed_commands": ["hostname", "whoami", "squeue -h"],
                        "expected_artifacts": [],
                        "stop_condition": "stop after smoke",
                        "ttl_seconds": 600,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        ticket_path = payload["ticket_path"]

        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "authorization_check_ticket",
                    "arguments": {"ticket_path": ticket_path, "command": "hostname"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "authorized"
    finally:
        process.kill()


def test_repair_verify_mcp_classifies_pytest_failure() -> None:
    process = start_mcp_server("repair-verify")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "classify_failure",
                    "arguments": {
                        "output": "FAILED tests/test_example.py::test_x - AssertionError"
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["failure_class"] == "pytest"
    finally:
        process.kill()


def test_vasp_mcp_parses_oszicar(tmp_path: Path) -> None:
    oszicar = tmp_path / "OSZICAR"
    oszicar.write_text(
        " 1 F= -.12345678E+02 E0= -.12345600E+02 d E =-.100000E-03\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_oszicar", "arguments": {"path": str(oszicar)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["ionic_steps"][0]["step"] == 1
        assert payload["ionic_steps"][0]["free_energy"] == -12.345678
    finally:
        process.kill()


def test_vasp_mcp_outcar_summary_uses_explicit_error_markers(tmp_path: Path) -> None:
    outcar = tmp_path / "OUTCAR"
    outcar.write_text(
        "\n".join(
            [
                " vasp.6.2.1 test fixture",
                " this ordinary sentence mentions an error estimate and should not be fatal",
                " number of electronic steps is a parameter description, not a reached limit",
                " reached required accuracy - stopping structural energy minimisation",
                " General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_outcar_summary", "arguments": {"path": str(outcar)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["completed"] is True
        assert payload["reached_required_accuracy"] is True
        assert payload["nelm_reached"] is False
        assert payload["error_markers"] == []
    finally:
        process.kill()


def test_vasp_mcp_outcar_summary_detects_explicit_failures(tmp_path: Path) -> None:
    outcar = tmp_path / "OUTCAR"
    outcar.write_text(
        "ZBRENT: fatal error in bracketing\nWARNING: NELM reached before convergence\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_outcar_summary", "arguments": {"path": str(outcar)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["nelm_reached"] is True
        assert "zbrent_fatal_error" in payload["error_markers"]
    finally:
        process.kill()


def write_minimal_vasp_input_set(workdir: Path) -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "INCAR").write_text("ENCUT = 400\nEDIFF = 1E-5\n", encoding="utf-8")
    (workdir / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "H slab",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 15",
                "H",
                "1",
                "Cartesian",
                "0 0 0",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text("VRHFIN =H: s1\n", encoding="utf-8")


def write_adsorption_vasp_input_set(workdir: Path, *, title: str = "adsorption fixture") -> None:
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nPREC=Normal\n", encoding="utf-8")
    (workdir / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n", encoding="utf-8")
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                title,
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")


def write_completed_vasp_task(
    workdir: Path,
    *,
    task_family: str,
    logical_task_id: str,
    accepted: bool = True,
    parent_workdir: Path | None = None,
) -> None:
    write_minimal_vasp_input_set(workdir)
    nsw = "40" if task_family == "relax" else "0"
    (workdir / "INCAR").write_text(
        f"ENCUT=400\nEDIFF=1E-5\nNSW={nsw}\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (workdir / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "free  energy   TOTEN  =       -1.00000000 eV",
                "reached required accuracy - stopping structural energy minimisation",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    metadata: dict[str, Any] = {
        "task_id": logical_task_id.replace(" ", "-"),
        "logical_task_id": logical_task_id,
        "task_family": task_family,
        "stage": task_family,
        "accepted": accepted,
        "acceptance_status": "accepted" if accepted else "pending",
    }
    if parent_workdir is not None:
        metadata["parent_workdir"] = str(parent_workdir)
        metadata["dependencies"] = [
            {
                "task_id": "relax-parent",
                "task_family": "relax",
                "stage": "relax",
                "workdir": str(parent_workdir),
                "status": "accepted",
            }
        ]
    (workdir / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")


def test_vasp_dag_canonical_and_cost_keep_remote_paths_unresolved() -> None:
    remote_workdir = "/home/gengzi/yzw/vasp/projects/con2c_h2o_ads_static"
    remote_parent = "/home/gengzi/yzw/vasp/projects/con2c_h2o_ads_relax"
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        dag = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": remote_workdir,
                "task_family": "static",
                "parent_workdir": remote_parent,
                "parent_accepted": True,
            },
            1,
        )
        assert dag["status"] == "PASS"
        assert dag["workdir"] == remote_workdir
        assert dag["dependencies"][0]["workdir"] == remote_parent

        canonical = call_mcp_tool(
            process,
            "vasp_canonical_directory_check",
            {
                "backend": "remote",
                "workdir": remote_workdir,
                "campaign_root": "/home/gengzi/yzw/vasp/projects",
                "logical_task_id": "con2c_h2o_ads_static",
                "naming_policy": "snake_case",
            },
            2,
        )
        assert canonical["status"] == "PASS"
        assert canonical["workdir"] == remote_workdir
        assert canonical["canonical_workdir"] == remote_workdir
        assert canonical["canonical_name"] == "con2c_h2o_ads_static"

        cost = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {"backend": "remote", "workdir": remote_workdir, "task_family": "static"},
            3,
        )
        assert cost["status"] == "REVIEW"
        assert cost["workdir"] == remote_workdir
        assert set(cost["missing_inputs"]) >= {"POSCAR", "KPOINTS"}
        assert cost["queue_strategy"]["requires_manual_budget_review"] is True
    finally:
        process.kill()


def test_vasp_dependency_dag_blocks_static_without_relax_parent(tmp_path: Path) -> None:
    write_completed_vasp_task(
        tmp_path,
        task_family="static",
        logical_task_id="static no parent",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {"workdir": str(tmp_path), "task_family": "static", "stage": "acceptance"},
        )

        assert payload["status"] == "BLOCK"
        assert any(
            finding["check_id"] == "dag.static_relax_parent_missing"
            for finding in payload["findings"]
        )
    finally:
        process.kill()


def test_vasp_dependency_dag_accepts_explicit_parent_acceptance() -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": "/remote/static",
                "task_family": "static",
                "parent_workdir": "/remote/relax",
                "parent_accepted": True,
            },
        )

        assert payload["status"] == "PASS"
        assert payload["parent_count"] == 1
        assert payload["dependencies"][0]["accepted"] is True
        assert payload["dependencies"][0]["workdir"] == "/remote/relax"
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_estimates_from_poscar_and_kpoints(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "POSCAR").write_text(
        "\n".join(
            [
                "H slab",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 15",
                "H",
                "12",
                "Cartesian",
                *["0 0 0" for _ in range(12)],
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "KPOINTS").write_text(
        "Monkhorst\n0\nMonkhorst-Pack\n4 4 2\n0 0 0\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {"workdir": str(tmp_path), "task_family": "hybrid"},
        )

        assert payload["status"] == "ok"
        assert payload["atom_count"] == 12
        assert payload["kpoint_count"] == 32
        assert payload["cost_score"] > 0
        assert payload["queue_strategy"]["priority_class"] in {
            "standard",
            "expensive",
            "very_expensive",
        }
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_reviews_missing_structure_inputs(tmp_path: Path) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {"workdir": str(tmp_path), "task_family": "static"},
        )

        assert payload["status"] == "REVIEW"
        assert payload["missing_inputs"] == ["POSCAR", "KPOINTS"]
        assert payload["queue_strategy"]["priority_class"] == "unknown"
        assert payload["queue_strategy"]["requires_manual_budget_review"] is True
    finally:
        process.kill()


def test_vasp_canonical_directory_check_detects_duplicate_logical_task(tmp_path: Path) -> None:
    canonical = tmp_path / "static-h2"
    duplicate = tmp_path / "static_h2_copy"
    write_completed_vasp_task(canonical, task_family="static", logical_task_id="static h2")
    write_completed_vasp_task(duplicate, task_family="static", logical_task_id="static h2")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_canonical_directory_check",
            {
                "workdir": str(canonical),
                "campaign_root": str(tmp_path),
                "logical_task_id": "static h2",
            },
        )

        assert payload["status"] == "BLOCK"
        assert payload["canonical_workdir"] == str(canonical.resolve())
        assert str(duplicate.resolve()) in payload["duplicate_dirs"]
    finally:
        process.kill()


def test_vasp_canonical_directory_check_accepts_snake_case_policy(tmp_path: Path) -> None:
    workdir = tmp_path / "con2c_h2o_ads_static"
    write_completed_vasp_task(workdir, task_family="static", logical_task_id="con2c_h2o_ads_static")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_canonical_directory_check",
            {
                "workdir": str(workdir),
                "campaign_root": str(tmp_path),
                "logical_task_id": "con2c_h2o_ads_static",
                "naming_policy": "snake_case",
            },
        )

        assert payload["status"] == "PASS"
        assert payload["canonical_name"] == "con2c_h2o_ads_static"
        assert payload["is_canonical"] is True
    finally:
        process.kill()


def test_vasp_compute_task_audit_merges_cross_mcp_sections(tmp_path: Path) -> None:
    parent = tmp_path / "relax-parent"
    current = tmp_path / "static-h2"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax parent")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="static h2",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(current),
                "task_family": "static",
                "stage": "acceptance",
                "campaign_root": str(tmp_path),
                "logical_task_id": "static h2",
            },
        )

        assert payload["status"] in {"PASS", "WARN", "REVIEW", "BLOCK", "FAIL"}
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["canonical_directory"]["status"] == "PASS"
        assert payload["cost_queue"]["status"] == "ok"
        assert {
            "structure",
            "vasp",
            "remote",
            "postprocess",
            "provenance",
            "dependency_dag",
            "cost_queue",
            "canonical_directory",
        }.issubset(payload["sections"])
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_vasp_compute_task_audit_accepts_profile_and_structure_preflight(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "con2c_h2o_ads_relax"
    current = tmp_path / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
        parent_workdir=parent,
    )
    write_adsorption_vasp_input_set(current, title="con2c h2o adsorption static")
    (current / "CONTCAR").write_text(
        (current / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(current),
                "task_family": "static",
                "profile": "group_lightweight_final",
                "structure_preflight": True,
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "naming_policy": "snake_case",
                "campaign_root": str(tmp_path),
                "logical_task_id": "con2c_h2o_ads_static",
            },
        )

        assert payload["canonical_directory"]["status"] == "PASS"
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["structure"]["preflight"]["status"] == "ok"
        assert payload["sections"]["structure_preflight"]["status"] == "PASS"
        assert "runbook_missing_method_profile" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_normalizes_structure_preflight_findings(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "static-h2"
    write_completed_vasp_task(workdir, task_family="static", logical_task_id="static h2")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "static",
                "stage": "acceptance",
                "structure_preflight": True,
            },
        )

        assert payload["sections"]["structure_preflight"]["status"] == "BLOCK"
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "structure_preflight.adsorbate_indices_required" in check_ids
        assert any(
            action.startswith("structure_preflight.adsorbate_indices_required:")
            for action in payload["recommended_actions"]
        )
    finally:
        process.kill()


def test_vasp_compute_task_audit_supports_remote_backend_snapshot(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "relax-parent"
    current = tmp_path / "campaign" / "static-h2"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax parent")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="static h2",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(current),
                "task_family": "static",
                "stage": "acceptance",
                "campaign_root": str(tmp_path / "campaign"),
                "logical_task_id": "static h2",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["backend"] == "remote"
        assert payload["remote"]["status"] == "ok"
        assert payload["remote"]["source_workdir"] == str(current)
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["canonical_directory"]["status"] == "PASS"
    finally:
        process.kill()


def test_vasp_compute_task_audit_supports_ssh_backend_snapshot(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "con2c_h2o_ads_relax"
    current = tmp_path / "campaign" / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "ssh",
                "target": "default",
                "workdir": str(current),
                "task_family": "static",
                "stage": "acceptance",
                "campaign_root": str(current.parent),
                "logical_task_id": "con2c_h2o_ads_static",
                "naming_policy": "snake_case",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["backend"] == "remote"
        assert payload["source_workdir"] == str(current)
        assert payload["remote"]["target"] == "yzw-cluster"
        assert payload["remote"]["source_workdir"] == str(current)
        assert payload["remote"]["status"] == "ok"
        assert payload["workdir"] == payload["snapshot_workdir"]
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["canonical_directory"]["status"] == "PASS"
    finally:
        process.kill()


def test_vasp_compute_task_audit_runbook_standard_alias_sets_profile(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "con2c_h2o_ads_relax"
    current = tmp_path / "campaign" / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
        parent_workdir=parent,
    )
    write_adsorption_vasp_input_set(current, title="con2c h2o adsorption static")
    (current / "CONTCAR").write_text(
        (current / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(current),
                "task_family": "static",
                "runbook": "group_lightweight_final_standard",
                "naming_policy": "snake_case",
                "campaign_root": str(current.parent),
                "logical_task_id": "con2c_h2o_ads_static",
            },
        )

        assert payload["profile"] == "group_lightweight_final"
        assert "runbook_missing_method_profile" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_running_empty_contcar_uses_poscar_for_structure_preflight(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "running_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nEDIFFG=-0.03\nIBRION=2\nNSW=80\nISIF=2\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text("running\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "relax",
                "stage": "running",
                "structure_preflight": True,
                "adsorbate_indices": [0],
                "slab_indices": [],
            },
        )

        assert payload["structure"]["preflight"]["status"] in {"ok", "invalid"}
        assert payload["structure"]["preflight"]["structure_source"] == "POSCAR"
        assert (
            "contcar_unusable_fell_back_to_poscar" in payload["structure"]["preflight"]["warnings"]
        )
        assert payload["status"] in {"PASS", "WARN", "RUNNING", "PENDING", "REVIEW"}
    finally:
        process.kill()


def test_vasp_compute_task_audit_remote_fetches_parent_argument_snapshot(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "remote_campaign" / "con2c_h2o_ads_relax"
    current = tmp_path / "remote_campaign" / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(current),
                "task_family": "static",
                "parent_workdir": str(parent),
                "naming_policy": "snake_case",
                "campaign_root": str(current.parent),
                "logical_task_id": "con2c_h2o_ads_static",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["dependency_dag"]["status"] == "PASS"
        dependency_fetches = payload["remote"]["execution"].get("dependency_fetches", [])
        assert any(fetch["source_workdir"] == str(parent) for fetch in dependency_fetches)
        assert payload["dependency_dag"]["dependencies"][0]["workdir"].endswith(
            "con2c_h2o_ads_relax"
        )
    finally:
        process.kill()


def test_vasp_task_readiness_audit_remote_backend_preserves_source_path(
    tmp_path: Path,
) -> None:
    remote_task = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(remote_task)
    (remote_task / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(remote_task),
                "stage": "relax",
                "task_family": "relax",
                "remote_fixture_mode": "local_snapshot",
            },
            1,
        )

        assert payload["backend"] == "remote"
        assert payload["workdir"] == str(remote_task)
        assert payload["source_workdir"] == str(remote_task)
        assert payload["snapshot_workdir"] != payload["source_workdir"]
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "directory.missing_input.INCAR" not in check_ids
        assert "directory.missing_input.POSCAR" not in check_ids
        assert "directory.missing_input.POTCAR" not in check_ids
        assert "directory.missing_input.KPOINTS" not in check_ids
    finally:
        process.kill()


def test_vasp_compute_task_audit_remote_oversized_outcar_tail_not_missing_output(
    tmp_path: Path,
) -> None:
    remote_task = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(remote_task)
    (remote_task / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8"
    )
    (remote_task / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (remote_task / "OUTCAR").write_text(
        "header\n"
        + ("large progress line\n" * 500)
        + "free  energy   TOTEN  =       -1.00000000 eV\n",
        encoding="utf-8",
    )
    (remote_task / "CONTCAR").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(remote_task),
                "task_family": "relax",
                "stage": "running",
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 1024,
            },
            1,
        )

        assert payload["backend"] == "remote"
        outcar_remote = next(
            item for item in payload["remote"]["files"] if item["name"] == "OUTCAR"
        )
        assert outcar_remote["exists"] is True
        assert outcar_remote["fetched"] is False
        assert outcar_remote["remote_reason"] == "oversized"
        assert "missing_expected_output_outcar" not in payload["vasp"]["blockers"]
        assert payload["status"] in {"PASS", "WARN", "RUNNING", "PENDING", "REVIEW"}
    finally:
        process.kill()


def test_vasp_compute_task_audit_running_relax_without_accuracy_is_monitor_state(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "running_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text("running without final accuracy yet\n", encoding="utf-8")
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "relax",
                "stage": "running",
            },
            1,
        )

        assert payload["vasp"]["status"] == "running"
        assert payload["sections"]["vasp"]["status"] == "RUNNING"
        assert (
            payload["vasp"]["task_readiness_audit"]["sections"]["relax_acceptance"]["status"]
            != "PASS"
        )
        assert payload["risk_level"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["recommended_actions"] == ["monitor"]
        assert "relax.outcar_not_completed" not in payload["vasp"]["blockers"]
        assert "relax.required_accuracy_missing" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_remote_stage_relax_running_evidence_is_monitor_state(
    tmp_path: Path,
) -> None:
    remote_task = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(remote_task)
    (remote_task / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8"
    )
    (remote_task / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (remote_task / "OUTCAR").write_text(
        "header\n"
        + ("large progress line\n" * 500)
        + "free  energy   TOTEN  =       -1.00000000 eV\n",
        encoding="utf-8",
    )
    (remote_task / "CONTCAR").write_text("", encoding="utf-8")
    (remote_task / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(remote_task),
                "task_family": "relax",
                "stage": "relax",
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 1024,
                "scheduler_state": "RUNNING",
            },
            1,
        )

        assert payload["backend"] == "remote"
        assert payload["stage"] == "relax"
        assert payload["status"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["risk_level"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["vasp"]["status"] == "running"
        assert payload["sections"]["vasp"]["status"] == "RUNNING"
        assert (
            payload["vasp"]["task_readiness_audit"]["sections"]["relax_acceptance"]["status"]
            != "PASS"
        )
        assert payload["recommended_actions"] == ["monitor"]
        assert "task_readiness_audit_blocked" not in payload["vasp"]["blockers"]
        assert "relax.outcar_not_completed" not in payload["vasp"]["blockers"]
        assert "relax.required_accuracy_missing" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_parent_interface_missing_adsorbate_indices_is_review(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8")
    (workdir / "OUTCAR").write_text("running without final accuracy yet\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "relax",
                "stage": "relax",
                "model_type": "interface_parent",
                "structure_preflight": True,
                "remote_fixture_mode": "local_snapshot",
                "scheduler_state": "RUNNING",
            },
            1,
        )

        assert payload["status"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["sections"]["structure_preflight"]["status"] == "REVIEW"
        assert payload["structure"]["preflight"]["status"] == "review"
        assert payload["structure"]["preflight"]["adsorption_rules_applied"] is False
        assert (
            "adsorbate_indices_required"
            not in payload["sections"]["structure_preflight"]["problems"]
        )
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "structure_preflight.adsorbate_indices_required" not in check_ids
    finally:
        process.kill()


def test_vasp_dependency_dag_skips_ghost_parent_when_accepted_dependency_exists() -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": "/remote/campaign/con2c_h2o_ads_static",
                "task_family": "static",
                "stage": "static",
                "parent_workdir": "/remote/campaign/con2c_h2o_ads_relax",
                "dependencies": [
                    {
                        "task_id": "con2c_h2o_ads_relax",
                        "task_family": "relax",
                        "stage": "relax",
                        "accepted": True,
                        "status": "accepted",
                    }
                ],
            },
        )

        assert payload["status"] == "PASS"
        assert payload["parent_count"] == 1
        assert [dependency["task_id"] for dependency in payload["dependencies"]] == [
            "con2c_h2o_ads_relax"
        ]
    finally:
        process.kill()


def test_submit_canonical_vasp_task_requires_authorization_ticket(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|alloc|64|64/0/0/64|\n",
            },
        )
        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["preflight"]["status"] == "PASS"
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
    finally:
        process.kill()


def test_submit_canonical_vasp_task_writes_chdir_submission_and_provenance(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "stage_id": "static-001",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket": "TEST-VASP-SUBMIT",
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|mixed|64|32/0/32/64|\n",
                "fixture_squeue_stdout": "40700|64cores|other|yangz|RUNNING|1:00|1|cn9|/tmp/other\n",
                "fixture_sbatch_stdout": "Submitted batch job 40799\n",
            },
            2,
        )

        script = static / "chem_compute_vasp_submit.sbatch"
        provenance = static / "chem_compute_vasp_provenance.json"
        assert payload["status"] == "submitted"
        assert payload["job_id"] == "40799"
        assert payload["node"] == "cn7"
        assert payload["partition"]
        assert payload["preflight"]["status"] == "PASS"
        assert f"--chdir={static}" in payload["submission"]["command_preview"]
        assert "--nodelist=cn7" in payload["submission"]["command_preview"]
        script_text = script.read_text(encoding="utf-8")
        assert f"#SBATCH --chdir={static}" in script_text
        assert f"cd '{static}'" in script_text
        assert "test -s INCAR" in script_text
        assert b"\r\n" not in script.read_bytes()
        assert b"\r\n" not in provenance.read_bytes()
        provenance_payload = json.loads(provenance.read_text(encoding="utf-8"))
        assert provenance_payload["stage_id"] == "static-001"
        assert provenance_payload["logical_task_id"] == "ads_static"
        assert provenance_payload["parent_stage"] == "relax"
        assert provenance_payload["input_source"].endswith("ads_relax")
        assert provenance_payload["node"] == "cn7"
        assert provenance_payload["job_id"] == "40799"
        assert provenance_payload["runtime"]["nodes"] == 1
        assert provenance_payload["submitted_at"]
        assert provenance_payload["completed_at"] is None
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_failed_preflight(tmp_path: Path) -> None:
    workdir = tmp_path / "campaign" / "ads_static"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POTCAR").unlink()
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "authorization_ticket": "TEST-VASP-SUBMIT",
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
        )
        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "input_set_invalid" in payload["preflight"]["blockers"]
        assert payload["job_id"] is None
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_family_preflight_failure(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "aimd_parent_relax"
    workdir = tmp_path / "campaign" / "aimd_task"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="aimd_parent_relax")
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=100\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "aimd_task",
                "task_family": "aimd",
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorization_ticket": "TEST-VASP-SUBMIT",
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
        )
        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "family_preflight_failed" in payload["preflight"]["blockers"]
        assert payload["preflight"]["family_check"]["mode"] == "preflight"
        assert "aimd_missing_potim" in payload["preflight"]["family_check"]["blockers"]
        assert (
            "missing_aimd_trajectory_or_energy_output"
            not in payload["preflight"]["family_check"]["blockers"]
        )
    finally:
        process.kill()


def test_submit_canonical_vasp_task_has_family_preflight_and_resource_policy(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "accepted_static_parent"
    endpoint_b = tmp_path / "campaign" / "accepted_endpoint_b"
    write_completed_vasp_task(
        parent, task_family="static", logical_task_id="accepted_static_parent"
    )
    write_completed_vasp_task(
        endpoint_b, task_family="static", logical_task_id="accepted_endpoint_b"
    )
    fixtures = {
        "neb": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nIMAGES=1\nIBRION=3\nPOTIM=0.1\n",
            "dependencies": [
                {"task_id": "endpoint-a", "task_family": "relax", "accepted": True},
                {"task_id": "endpoint-b", "task_family": "relax", "accepted": True},
            ],
            "extra": "neb_images",
            "priority": "very_expensive",
        },
        "dos_band": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=0\nICHARG=11\nLORBIT=11\n",
            "dependencies": [
                {"task_id": "static-parent", "task_family": "static", "accepted": True}
            ],
            "priority": "standard",
        },
        "phonon": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nIBRION=6\nNFREE=2\n",
            "dependencies": [{"task_id": "relax-parent", "task_family": "relax", "accepted": True}],
            "priority": "expensive",
        },
        "aimd": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=100\nPOTIM=1.0\nTEBEG=300\n",
            "dependencies": [{"task_id": "relax-parent", "task_family": "relax", "accepted": True}],
            "priority": "very_expensive",
        },
        "soc_magnetism": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=0\nLSORBIT=.TRUE.\nSAXIS=0 0 1\n",
            "dependencies": [
                {"task_id": "static-parent", "task_family": "static", "accepted": True}
            ],
            "priority": "expensive",
        },
        "defect": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=60\nNELECT=10\n",
            "dependencies": [{"task_id": "bulk-parent", "task_family": "relax", "accepted": True}],
            "extra": "defect_metadata",
            "priority": "expensive",
        },
        "hybrid": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=0\nLHFCALC=.TRUE.\nHFSCREEN=0.2\n",
            "dependencies": [
                {"task_id": "static-parent", "task_family": "static", "accepted": True}
            ],
            "priority": "very_expensive",
        },
        "elastic_eos": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=80\nISIF=3\n",
            "dependencies": [{"task_id": "relax-parent", "task_family": "relax", "accepted": True}],
            "priority": "expensive",
        },
        "restart": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=80\n",
            "dependencies": [{"task_id": "previous-run", "task_family": "relax", "accepted": True}],
            "extra": "contcar",
            "priority": "standard",
        },
    }
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        for family, spec in fixtures.items():
            workdir = tmp_path / "campaign" / f"{family}_task"
            write_minimal_vasp_input_set(workdir)
            (workdir / "INCAR").write_text(str(spec["incar"]), encoding="utf-8")
            if spec.get("extra") == "neb_images":
                for image in ["00", "01", "02"]:
                    image_dir = workdir / image
                    image_dir.mkdir()
                    (image_dir / "POSCAR").write_text(
                        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
                    )
            if spec.get("extra") == "defect_metadata":
                (workdir / "defect.json").write_text('{"defect": "vacancy"}\n', encoding="utf-8")
            if spec.get("extra") == "contcar":
                (workdir / "CONTCAR").write_text(
                    (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
                )
            payload = call_mcp_tool(
                process,
                "submit_canonical_vasp_task",
                {
                    "backend": "local",
                    "workdir": str(workdir),
                    "campaign_root": str(workdir.parent),
                    "logical_task_id": f"{family}_task",
                    "task_family": family,
                    "dependencies": spec["dependencies"],
                    "authorized_nodes": ["cn7", "cn9"],
                    "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|idle|64|0/0/64/64|\n",
                },
                request_id=100 + len(family),
            )
            assert payload["status"] == "BLOCK"
            assert payload["blockers"] == ["authorization_ticket_required"]
            assert payload["preflight"]["status"] == "PASS"
            assert payload["preflight"]["family_check"]["status"] == "ok"
            assert payload["preflight"]["family_check"]["mode"] == "preflight"
            policy = payload["node_strategy"]["resource_policy"]
            assert policy["family"] == family
            assert policy["priority_class"] == spec["priority"]
            assert policy["default_walltime"]
    finally:
        process.kill()


def test_vasp_campaign_classifier_summarizes_task_states(tmp_path: Path) -> None:
    finished = tmp_path / "campaign" / "ads_static_finished"
    continuable = tmp_path / "campaign" / "ads_relax_continuable"
    blocked = tmp_path / "campaign" / "ads_static_blocked"
    not_started = tmp_path / "campaign" / "ads_static_not_started"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    write_minimal_vasp_input_set(continuable)
    (continuable / "OUTCAR").write_text("running before interruption\n", encoding="utf-8")
    (continuable / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (continuable / "CONTCAR").write_text(
        (continuable / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    write_minimal_vasp_input_set(blocked)
    (blocked / "vasp.err").write_text("ZBRENT: fatal error\n", encoding="utf-8")
    write_minimal_vasp_input_set(not_started)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "project_root": str(tmp_path / "campaign"),
                "task_dirs": [
                    str(finished),
                    str(continuable),
                    str(blocked),
                    str(not_started),
                ],
            },
        )

        states = {task["name"]: task["state"] for task in payload["tasks"]}
        assert states["ads_static_finished"] == "finished"
        assert states["ads_relax_continuable"] == "continuable"
        assert states["ads_static_blocked"] == "blocked"
        assert states["ads_static_not_started"] == "not_started"
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["continuable"] == 1
        assert payload["summary"]["blocked"] == 1
        assert payload["summary"]["not_started"] == 1
        assert payload["tasks"][0]["metrics"]["energy_toten_ev"] == -1.0
    finally:
        process.kill()


def test_vasp_campaign_dag_classifies_derived_stages(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    relax_done = root / "ads_a_relax"
    static_done = relax_done / "static"
    dos_ready = relax_done / "dos"
    failed_phonon = relax_done / "phonon"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_completed_vasp_task(
        static_done,
        task_family="static",
        logical_task_id="ads_a_static",
        parent_workdir=relax_done,
    )
    write_minimal_vasp_input_set(dos_ready)
    (dos_ready / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\nICHARG=11\n", encoding="utf-8")
    write_minimal_vasp_input_set(failed_phonon)
    (failed_phonon / "vasp.err").write_text("out of memory\n", encoding="utf-8")
    manifest = root / "manifest.tsv"
    manifest.write_text(f"task_id\tworkdir\nads_a\t{relax_done}\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign_dag",
            {
                "project_root": str(root),
                "manifest_path": str(manifest),
                "stage_rules": [
                    {
                        "stage": "static",
                        "path": "static",
                        "task_family": "static",
                        "parent_stage": "relax",
                    },
                    {
                        "stage": "dos",
                        "path": "dos",
                        "task_family": "dos_band",
                        "parent_stage": "static",
                    },
                    {
                        "stage": "bader",
                        "path": "bader",
                        "task_family": "charge_post",
                        "parent_stage": "static",
                    },
                    {
                        "stage": "phonon",
                        "path": "phonon",
                        "task_family": "phonon",
                        "parent_stage": "relax",
                    },
                ],
            },
        )

        assert payload["status"] == "ok"
        main = payload["tasks"][0]
        stages = {stage["stage"]: stage for stage in main["stages"]}
        assert stages["relax"]["state"] == "finished"
        assert stages["static"]["state"] == "finished"
        assert stages["dos"]["state"] == "ready"
        assert stages["bader"]["state"] == "missing"
        assert stages["phonon"]["state"] == "blocked"
        assert stages["phonon"]["failure"]["failure_family"] == "resource_oom"
        assert stages["dos"]["next_action"] == "submit"
        assert payload["summary"]["missing"] == 1
        assert payload["summary"]["ready"] == 1
        assert payload["summary"]["blocked"] == 1
    finally:
        process.kill()


def test_diagnose_vasp_stage_failure_returns_recovery_strategy(tmp_path: Path) -> None:
    workdir = tmp_path / "campaign" / "failed_aimd"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=100\nPOTIM=1.0\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (workdir / "vasp.err").write_text(
        "slurmstepd: error: Detected oom-kill event\n", encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "diagnose_vasp_stage_failure",
            {"workdir": str(workdir), "task_family": "aimd"},
        )

        assert payload["status"] == "ok"
        assert payload["failure_family"] == "resource_oom"
        assert payload["severity"] == "BLOCK"
        assert payload["auto_recoverable"] is True
        assert (
            payload["recommended_action"] == "increase_memory_or_reduce_parallelism_then_continue"
        )
        assert payload["required_human_review"] is False
        assert any(item["path"].endswith("vasp.err") for item in payload["evidence"])
    finally:
        process.kill()


def test_diagnose_vasp_stage_failure_flags_numeric_divergence(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "diverging_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=400\nIBRION=2\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(
        " 352 F= -.70935632E+03 E0= -.70935632E+03 d E =-.1\n"
        " 353 F= -.80997706E+03 E0= -.80997706E+03 d E =-.1\n"
        " 354 F= -.30870323E+03 E0= -.30870323E+03 d E = .4\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text(
        "FORCES max atom 254.611229\nFORCES max atom 606.522857\n",
        encoding="utf-8",
    )
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "diagnose_vasp_stage_failure",
            {"workdir": str(workdir), "task_family": "relax"},
        )

        assert payload["status"] == "ok"
        assert payload["failure_family"] == "numeric_divergence"
        assert payload["severity"] in {"REVIEW", "WARN", "BLOCK"}
        assert payload["recommended_action"] == "monitor_or_review_structure_electronic_stability"
        assert payload["numeric_anomalies"]["max_force_ev_per_ang"] == 606.522857
        assert payload["numeric_anomalies"]["max_energy_jump_ev"] > 400
        assert "large_oszicar_energy_jump" in payload["numeric_anomalies"]["warnings"]
        assert "large_force_spike" in payload["numeric_anomalies"]["warnings"]
    finally:
        process.kill()


def test_vasp_parse_max_force_uses_total_force_force_columns_only() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp, vasp_audit_utils

    outcar_text = "\n".join(
        [
            "unrelated numeric row 1.0 2.0 3.0 900.0 900.0 900.0",
            " TOTAL-FORCE (eV/Angst)",
            " -------------------------------------------------------------------",
            "   154.479000  10.000000  20.000000   0.300000  0.400000  0.500000",
            "",
            " POSITION                                       TOTAL-FORCE (eV/Angst)",
            " -------------------------------------------------------------------",
            "    13.965700   0.000000   0.000000   0.100000  0.200000  0.300000",
            "",
        ]
    )

    expected = 0.7071067811865476
    assert vasp.parse_max_force(outcar_text) == expected
    assert vasp_audit_utils.parse_max_force(outcar_text) == expected


def test_diagnose_vasp_stage_failure_running_without_fatal_marker_monitors(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "running_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNELM=120\nNSW=400\nIBRION=2\n", encoding="utf-8"
    )
    (workdir / "OSZICAR").write_text(
        " 352 F= -.70935632E+03 E0= -.70935632E+03 d E =-.1\n"
        " 353 F= -.70968542E+03 E0= -.70968542E+03 d E =-.1\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text(
        " NELM = 120 maximum number of electronic SC steps\n"
        " running on MPI ranks without any abort or crash marker\n"
        " TOTAL-FORCE (eV/Angst)\n"
        " -------------------------------------------------------------------\n"
        "     4.000000  5.000000  6.000000    0.300000  0.400000  0.500000\n",
        encoding="utf-8",
    )
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "diagnose_vasp_stage_failure",
            {
                "workdir": str(workdir),
                "task_family": "relax",
                "scheduler_state": "RUNNING",
            },
        )

        assert payload["status"] == "ok"
        assert payload["failure_family"] == "running"
        assert payload["severity"] == "RUNNING"
        assert payload["recommended_action"] == "monitor_running_job"
        assert payload["numeric_anomalies"]["has_numeric_anomaly"] is False
        assert payload["numeric_anomalies"]["max_force_ev_per_ang"] == 0.7071067811865476
    finally:
        process.kill()


def test_monitor_vasp_campaign_readonly_merges_queue_nodes_dag_and_failures(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    relax_done = root / "ads_a_relax"
    failed_static = relax_done / "static"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_minimal_vasp_input_set(failed_static)
    (failed_static / "vasp.err").write_text("ZBRENT: fatal error\n", encoding="utf-8")
    manifest = root / "manifest.tsv"
    manifest.write_text(f"task_id\tworkdir\nads_a\t{relax_done}\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "monitor_vasp_campaign_readonly",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "stage_rules": [{"stage": "static", "path": "static", "task_family": "static"}],
                "fixture_squeue_stdout": f"40777|64cores|ads_a_static|yangz|PENDING|0:00|1|Resources|{failed_static}\n",
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|alloc|64|64/0/0/64|\n",
            },
        )

        assert payload["status"] == "ok"
        assert payload["side_effect_level"] == "P3_remote_read"
        assert payload["queue"]["jobs"][0]["job_id"] == "40777"
        assert payload["idle_nodes"] == ["cn7"]
        assert payload["stage_dag"]["summary"]["blocked"] == 1
        assert payload["recent_failures"][0]["failure_family"] == "runtime_zbrent"
        assert payload["mcp_warnings"] == []
    finally:
        process.kill()


def test_monitor_vasp_campaign_readonly_defaults_to_manifest_only_without_stage_expansion(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    relax_done = root / "ads_a_relax"
    static_top = root / "benzaldehyde_gas_static"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_completed_vasp_task(
        static_top,
        task_family="static",
        logical_task_id="benzaldehyde_gas_static",
    )
    manifest = root / "manifest.tsv"
    manifest.write_text(
        f"task_id\tworkdir\nads_a\t{relax_done}\nbenzaldehyde_gas_static\t{static_top}\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "monitor_vasp_campaign_readonly",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "fixture_squeue_stdout": "",
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["stage_dag"]["summary"]["missing"] == 0
        assert len(payload["stage_dag"]["tasks"]) == 2
        static_task = next(
            task
            for task in payload["stage_dag"]["tasks"]
            if task["workdir"].endswith("benzaldehyde_gas_static")
        )
        assert static_task["stages"][0]["stage"] == "static"
        assert static_task["stages"][0]["task_family"] == "static"
        assert len(static_task["stages"]) == 1
    finally:
        process.kill()


def test_classify_vasp_campaign_scheduler_state_overrides_finished_outputs(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    finished_parent = root / "ads_a_relax"
    running_static = finished_parent / "static"
    write_completed_vasp_task(finished_parent, task_family="relax", logical_task_id="ads_a_relax")
    write_completed_vasp_task(running_static, task_family="static", logical_task_id="ads_a_static")
    manifest = root / "manifest.tsv"
    manifest.write_text(f"task_id\tworkdir\nads_a\t{finished_parent}\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    f"40758|64cores|zzh.vasp|gengzi|RUNNING|0:10|1|cn8|{running_static}\n"
                ),
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["summary"]["running"] == 1
        running = [task for task in payload["tasks"] if task["state"] == "running"]
        assert len(running) == 1
        assert running[0]["workdir"].endswith("/static") or running[0]["workdir"].endswith(
            "\\static"
        )
        assert running[0]["scheduler_job_id"] == "40758"
    finally:
        process.kill()


def test_classify_vasp_campaign_remote_relative_task_dirs_use_project_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    parent = root / "parent_dual_relax"
    large = root / "co111_large_benzaldehyde_cc_relax"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="parent_dual_relax")
    write_completed_vasp_task(
        large, task_family="relax", logical_task_id="co111_large_benzaldehyde_cc_relax"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "task_dirs": ["parent_dual_relax", "co111_large_benzaldehyde_cc_relax"],
                "remote_fixture_mode": "local_snapshot",
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    f"40655|104cores|parent_dual_relax|gengzi|RUNNING|4-08:35|1|cn11|{parent}\n"
                    f"40692|64cores|co111_large_benz_cc_relax|gengzi|RUNNING|3-03:20|1|cn5|{large}\n"
                ),
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["summary"]["running"] == 2
        assert payload["summary"]["not_started"] == 0
        assert {task["workdir"] for task in payload["tasks"]} == {str(parent), str(large)}
        assert all(task["scheduler_state"] == "RUNNING" for task in payload["tasks"])
        assert all(task["files"]["INCAR"]["exists"] is True for task in payload["tasks"])
        assert all(task["files"]["OUTCAR"]["exists"] is True for task in payload["tasks"])
    finally:
        process.kill()


def test_monitor_vasp_campaign_readonly_relative_task_dirs_do_not_contradict_queue(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    parent = root / "parent_dual_relax"
    large = root / "co111_large_benzaldehyde_cc_relax"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="parent_dual_relax")
    write_completed_vasp_task(
        large, task_family="relax", logical_task_id="co111_large_benzaldehyde_cc_relax"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "monitor_vasp_campaign_readonly",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "task_dirs": ["parent_dual_relax", "co111_large_benzaldehyde_cc_relax"],
                "remote_fixture_mode": "local_snapshot",
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    f"40655|104cores|parent_dual_relax|gengzi|RUNNING|4-08:35|1|cn11|{parent}\n"
                    f"40692|64cores|co111_large_benz_cc_relax|gengzi|RUNNING|3-03:20|1|cn5|{large}\n"
                ),
                "fixture_sinfo_stdout": (
                    "cn5|alloc|64|64/0/0/64|64cores\n"
                    "cn11|alloc|104|104/0/0/104|104cores\n"
                    "cn8|idle|64|0/64/0/64|64cores\n"
                ),
            },
            1,
        )

        assert len(payload["queue"]["jobs"]) == 2
        assert payload["campaign_classification"]["summary"]["running"] == 2
        assert payload["campaign_classification"]["summary"]["not_started"] == 0
        assert all(
            task["stages"][0]["scheduler_state"] == "RUNNING"
            for task in payload["stage_dag"]["tasks"]
        )
        assert "cn8" in payload["idle_nodes"]
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_unifies_checks_and_node_policy(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "relax_parent"
    static_task = tmp_path / "campaign" / "static_child"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax_parent")
    write_minimal_vasp_input_set(static_task)
    (static_task / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(static_task),
                "campaign_root": str(static_task.parent),
                "logical_task_id": "static_child",
                "task_family": "static",
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|mixed|64|32/0/32/64|\n",
            },
        )

        assert payload["status"] == "ok"
        assert payload["can_submit"] is True
        assert payload["blocking_reasons"] == []
        assert payload["selected_node"] == "cn7"
        assert payload["selected_partition"] == "52cores"
        assert payload["script_edits_needed"] == [
            "write_or_update_slurm_script",
            "write_provenance",
        ]
        assert payload["validation_evidence"]["family_check"]["mode"] == "preflight"
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_blocks_existing_active_same_workdir(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=400\nIBRION=2\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "parent_dual_relax",
                "task_family": "relax",
                "naming_policy": "preserve",
                "authorized_nodes": ["cn10", "cn11"],
                "partition_candidates": ["104cores", "64cores"],
                "resources": {"nodes": 1},
                "fixture_sinfo_stdout": "cn10|idle|104|0/104/0/104|\ncn11|alloc|104|104/0/0/104|\n",
                "fixture_squeue_stdout": (
                    f"40655|104cores|parent_dual_relax|gengzi|RUNNING|4-12:31|1|cn11|{workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["can_submit"] is False
    assert "existing_active_job_same_workdir" in payload["blocking_reasons"]
    assert payload["active_job_conflict"]["jobs"][0]["job_id"] == "40655"


def test_preflight_vasp_submission_strategy_accepts_static_subdir_canonical_layout(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "g-NH2O"
    static_task = parent / "static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="g-NH2O")
    write_minimal_vasp_input_set(static_task)
    (static_task / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(static_task),
                "campaign_root": str(parent.parent),
                "logical_task_id": "g-NH2O-static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorized_nodes": ["cn8", "cn10"],
                "fixture_sinfo_stdout": "cn8|idle|64|0/0/64/64|\ncn10|idle|104|0/0/104/104|\n",
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["can_submit"] is True
        assert "canonical_directory_invalid" not in payload["blocking_reasons"]
        canonical = payload["validation_evidence"]["canonical_directory"]
        assert canonical["is_canonical"] is True
        assert canonical["canonical_workdir"].endswith("/g-NH2O/static") or canonical[
            "canonical_workdir"
        ].endswith("\\g-NH2O\\static")
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_supports_continuation_family(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "relax_continuable"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8")
    (workdir / "OUTCAR").write_text("partial VASP output\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "relax_continuable",
                "task_family": "continuation",
                "authorized_nodes": ["cn8", "cn10"],
                "fixture_sinfo_stdout": "cn8|idle|64|0/0/64/64|\ncn10|idle|104|0/0/104/104|\n",
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["task_family"] == "restart"
        assert payload["can_submit"] is True
        assert "family_preflight_failed" not in payload["blocking_reasons"]
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_family_resource_policy_controls_node_cost(
    tmp_path: Path,
) -> None:
    cases = {
        "static": (False, "cn8", "64cores"),
        "relax": (False, "cn8", "64cores"),
        "dos_band": (False, "cn8", "64cores"),
        "charge_post": (False, "cn8", "64cores"),
        "defect": (False, "cn8", "64cores"),
        "elastic_eos": (False, "cn8", "64cores"),
        "restart": (False, "cn8", "64cores"),
        "neb": (True, "cn10", "104cores"),
        "phonon": (True, "cn10", "104cores"),
        "aimd": (True, "cn10", "104cores"),
        "soc_magnetism": (True, "cn10", "104cores"),
        "hybrid": (True, "cn10", "104cores"),
    }
    sinfo = "cn8|idle|64|0/0/64/64|\ncn10|idle|104|0/0/104/104|\n"
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        for request_id, (family, expected) in enumerate(cases.items(), start=1):
            prefer_high_cpu, expected_node, expected_partition = expected
            workdir = tmp_path / "campaign" / f"{family}_child"
            write_minimal_vasp_input_set(workdir)
            payload = call_mcp_tool(
                process,
                "preflight_vasp_submission_strategy",
                {
                    "backend": "local",
                    "workdir": str(workdir),
                    "campaign_root": str(workdir.parent),
                    "logical_task_id": f"{family}_child",
                    "task_family": family,
                    "authorized_nodes": ["cn8", "cn10"],
                    "partition_candidates": ["104cores", "64cores"],
                    "fixture_sinfo_stdout": sinfo,
                },
                request_id,
            )

            assert payload["node_strategy"]["resource_policy"]["prefer_high_cpu"] is (
                prefer_high_cpu
            )
            assert payload["selected_node"] == expected_node
            assert payload["selected_partition"] == expected_partition
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_allows_fresh_remote_static_child(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    parent = remote_root / "relax_parent"
    static_task = remote_root / "static_child"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax_parent")
    write_minimal_vasp_input_set(static_task)
    (static_task / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(static_task),
                "campaign_root": str(remote_root),
                "logical_task_id": "static_child",
                "task_family": "static",
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\ncn9|mixed|64|32/0/32/64|\n",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["can_submit"] is True
        assert "family_preflight_failed" not in payload["blocking_reasons"]
        assert payload["selected_node"] == "cn7"
        family_check = payload["validation_evidence"]["family_check"]
        assert family_check["mode"] == "preflight"
        assert family_check["details"]["outputs"] == []
        assert family_check["details"]["normal_termination"] is False
        assert family_check["details"]["energy_ev"] is None
    finally:
        process.kill()


def test_vasp_task_family_check_remote_preflight_accepts_remote_file_metadata(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "remote_static"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    (workdir / "POTCAR").write_text(
        "VRHFIN =Pt: d9s1\n" + ("x" * 4096) + "\nVRHFIN =H: s1\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "static",
                "mode": "preflight",
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["mode"] == "preflight"
        assert payload["blockers"] == []
        assert payload["details"]["outputs"] == []
        assert payload["remote"]["status"] == "ok"
        assert payload["remote"]["files"]
    finally:
        process.kill()


def test_vasp_campaign_classifier_supports_remote_snapshot_manifest(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    finished = remote_root / "ads_static_finished"
    continuable = remote_root / "ads_relax_continuable"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    write_minimal_vasp_input_set(continuable)
    (continuable / "OUTCAR").write_text("running before interruption\n", encoding="utf-8")
    (continuable / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (continuable / "CONTCAR").write_text(
        (continuable / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.write_text(
        f"task_id\tworkdir\nfinished\t{finished}\ncontinuable\t{continuable}\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["backend"] == "remote"
        assert payload["target"] == "yzw-cluster"
        assert payload["source_manifest_path"] == str(manifest)
        assert all(not task["workdir"].startswith("D:\\home\\") for task in payload["tasks"])
        states = {task["name"]: task["state"] for task in payload["tasks"]}
        assert states["ads_static_finished"] == "finished"
        assert states["ads_relax_continuable"] == "continuable"
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["continuable"] == 1
    finally:
        process.kill()


def test_vasp_campaign_dag_uses_remote_snapshot_manifest_output_column(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    relax_done = remote_root / "outputs" / "ads_a_relax"
    static_ready = relax_done / "static"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_minimal_vasp_input_set(static_ready)
    (static_ready / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.write_text(
        "site\toutput\nsite-Cu\toutputs/ads_a_relax\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign_dag",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(remote_root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "stage_rules": [
                    {
                        "stage": "static",
                        "path": "static",
                        "task_family": "static",
                        "parent_stage": "relax",
                    }
                ],
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert len(payload["tasks"]) == 1
        stages = {stage["stage"]: stage for stage in payload["tasks"][0]["stages"]}
        assert stages["relax"]["workdir"] == str(relax_done)
        assert stages["relax"]["state"] == "finished"
        assert stages["static"]["workdir"] == str(static_ready)
        assert stages["static"]["state"] == "ready"
        assert payload["summary"]["ready"] == 1
    finally:
        process.kill()


def test_vasp_campaign_classifier_uses_manifest_output_column_for_workdirs(tmp_path: Path) -> None:
    remote_root = tmp_path / "remote_campaign"
    finished = remote_root / "outputs" / "ads_static_finished"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        "site\toutput\nsite-Cu\toutputs/ads_static_finished\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert [task["name"] for task in payload["tasks"]] == ["ads_static_finished"]
        assert payload["tasks"][0]["source_workdir"] == str(finished)
        assert payload["tasks"][0]["state"] == "finished"
    finally:
        process.kill()


def test_vasp_campaign_classifier_treats_manifest_output_poscar_as_workdir(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    task_a = remote_root / "site-Cu" / "NO3RR" / "a-NO3"
    task_b = remote_root / "site-Cu" / "NO3RR" / "b-HNO3"
    write_completed_vasp_task(task_a, task_family="static", logical_task_id="a-NO3")
    write_completed_vasp_task(task_b, task_family="static", logical_task_id="b-HNO3")
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.write_text(
        "\n".join(
            [
                "site\tfamily\ttask\toutput\tsource\tads_counts\tfinal_counts\tnatoms",
                f"site-Cu\tNO3RR\tNO3RR/a-NO3\t{task_a / 'POSCAR'}\t/source/a/CONTCAR\tN:1,O:3\tCu:1,N:1,O:3\t5",
                f"site-Cu\tNO3RR\tNO3RR/b-HNO3\t{task_b / 'POSCAR'}\t/source/b/CONTCAR\tH:1,N:1,O:3\tCu:1,H:1,N:1,O:3\t6",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert [task["source_workdir"] for task in payload["tasks"]] == [str(task_a), str(task_b)]
        assert [task["name"] for task in payload["tasks"]] == ["a-NO3", "b-HNO3"]
        assert payload["summary"]["finished"] == 2
    finally:
        process.kill()


def test_vasp_campaign_remote_fast_summary_classifies_tail_rows() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    finished = vasp.classify_remote_campaign_summary(
        {
            "workdir": "/remote/site-Cu/NO3RR/a-NO3",
            "name": "a-NO3",
            "files": {
                "INCAR": {"exists": True, "size": 10},
                "POSCAR": {"exists": True, "size": 100},
                "POTCAR": {"exists": True, "size": 1000},
                "KPOINTS": {"exists": True, "size": 10},
                "OUTCAR": {"exists": True, "size": 5_000_000},
                "OSZICAR": {"exists": True, "size": 100},
                "CONTCAR": {"exists": True, "size": 100},
                "vasp.err": {"exists": True, "size": 0},
            },
            "outcar_tail": (
                "reached required accuracy - stopping structural energy minimisation\n"
                "General timing and accounting informations for this job:\n"
                "free  energy   TOTEN  =       -12.345 eV\n"
            ),
            "oszicar_tail": " 1 F= -12.345 E0= -12.345 d E =-.1\n",
            "stderr_tail": "",
        },
        {},
    )
    continuable = vasp.classify_remote_campaign_summary(
        {
            "workdir": "/remote/site-Cu/NO3RR/b-HNO3",
            "name": "b-HNO3",
            "files": {
                "OUTCAR": {"exists": True, "size": 5_000_000},
                "OSZICAR": {"exists": True, "size": 100},
                "CONTCAR": {"exists": True, "size": 100},
                "vasp.err": {"exists": True, "size": 0},
            },
            "outcar_tail": "partial output\n",
            "oszicar_tail": " 1 F= -1.0 E0= -1.0 d E =-.1\n",
            "stderr_tail": "",
        },
        {},
    )

    assert finished["state"] == "finished"
    assert finished["metrics"]["energy_toten_ev"] == -12.345
    assert finished["outcar_source"] == "/remote/site-Cu/NO3RR/a-NO3/OUTCAR"
    assert continuable["state"] == "continuable"


def test_vasp_campaign_remote_fast_summary_batches_remote_tasks(monkeypatch) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    batches = []

    def fake_build_remote_campaign_summary_script(batch):
        batches.append(batch)
        return "summary script"

    def fake_run_remote_process(**kwargs):
        _ = kwargs
        batch = batches[-1]
        return {
            "status": "completed",
            "stdout": "\n".join(
                json.dumps(
                    {
                        "workdir": path,
                        "name": path.rsplit("/", 1)[-1],
                        "files": {
                            "OUTCAR": {"exists": True, "size": 100},
                            "OSZICAR": {"exists": True, "size": 100},
                            "CONTCAR": {"exists": True, "size": 100},
                            "vasp.err": {"exists": True, "size": 0},
                        },
                        "outcar_summary": {
                            "completed": False,
                            "reached_required_accuracy": False,
                            "nelm_reached": False,
                            "error_markers": [],
                        },
                        "stderr_summary": {"markers": []},
                        "metrics": {"ionic_steps": 1},
                    }
                )
                for path in batch
            ),
        }

    monkeypatch.setattr(
        vasp, "build_remote_campaign_summary_script", fake_build_remote_campaign_summary_script
    )
    monkeypatch.setattr(vasp, "run_remote_process", fake_run_remote_process)
    task_dirs = [f"/remote/campaign/task-{index:02d}" for index in range(30)]

    rows = vasp.fetch_remote_campaign_task_summaries("yzw-cluster", task_dirs, 20, {})

    assert len(rows) == 30
    assert len(batches) > 1
    assert all(len(batch) <= vasp.REMOTE_CAMPAIGN_SUMMARY_BATCH_SIZE for batch in batches)


def test_vasp_campaign_classifier_marks_active_slurm_tasks_running(tmp_path: Path) -> None:
    remote_root = tmp_path / "remote_campaign"
    task = remote_root / "ads_relax_active"
    write_minimal_vasp_input_set(task)
    (task / "OUTCAR").write_text("running before interruption\n", encoding="utf-8")
    (task / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (task / "CONTCAR").write_text((task / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "task_dirs": [str(task)],
                "remote_fixture_mode": "local_snapshot",
                "fixture_squeue_stdout": (
                    f"40655|compute|ads_relax_active|gengzi|RUNNING|00:10|1|node|{task}\n"
                ),
            },
        )

        assert payload["tasks"][0]["state"] == "running"
        assert payload["tasks"][0]["scheduler_state"] == "RUNNING"
        assert payload["summary"]["running"] == 1
        assert payload["summary"]["continuable"] == 0
    finally:
        process.kill()


def test_vasp_campaign_classifier_does_not_merge_static_job_into_parent_relax(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    parent = remote_root / "reaction" / "c"
    static_child = parent / "static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="reaction c relax")
    write_minimal_vasp_input_set(static_child)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "task_dirs": [str(parent)],
                "remote_fixture_mode": "local_snapshot",
                "fixture_squeue_stdout": (
                    f"40715|64cores|static|gengzi|PENDING|00:00|1|Resources|{static_child}\n"
                ),
            },
        )

        assert payload["tasks"][0]["state"] == "finished"
        assert "scheduler_state" not in payload["tasks"][0]
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["pending"] == 0
    finally:
        process.kill()


def test_vasp_campaign_scheduler_matching_does_not_match_nested_child_workdir() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    task = {
        "name": "c",
        "workdir": "/home/gengzi/zzh/3-AgCu/site-AgNP/reaction/c",
        "source_workdir": "/home/gengzi/zzh/3-AgCu/site-AgNP/reaction/c",
    }
    jobs = [
        {
            "job_id": "40715",
            "name": "static",
            "state": "PENDING",
            "workdir": "/home/gengzi/zzh/3-AgCu/site-AgNP/reaction/c/static",
        }
    ]

    assert vasp.matching_scheduler_job(task, jobs) is None


def test_vasp_campaign_classifier_marks_static_normal_termination_finished(
    tmp_path: Path,
) -> None:
    static_task = tmp_path / "campaign" / "reaction" / "c" / "static"
    write_completed_vasp_task(
        static_task, task_family="static", logical_task_id="reaction c static"
    )
    (static_task / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "free  energy   TOTEN  =       -2.50000000 eV",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "project_root": str(tmp_path / "campaign"),
                "task_dirs": [str(static_task)],
            },
        )

        assert payload["tasks"][0]["task_family"] == "static"
        assert payload["tasks"][0]["state"] == "finished"
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["continuable"] == 0
    finally:
        process.kill()


def test_vasp_validate_input_set_supports_remote_snapshot(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_inputs"
    write_minimal_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_validate_input_set",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["target"] == "yzw-cluster"
        assert payload["source_workdir"] == str(workdir)
        assert not payload["workdir"].startswith("D:\\home\\")
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_supports_remote_snapshot(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_cost"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "H slab",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 15",
                "H",
                "12",
                "Cartesian",
                *["0 0 0" for _ in range(12)],
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "KPOINTS").write_text(
        "Monkhorst\n0\nMonkhorst-Pack\n4 4 2\n0 0 0\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {
                "backend": "ssh",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "hybrid",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["source_workdir"] == str(workdir)
        assert payload["atom_count"] == 12
        assert payload["kpoint_count"] == 32
        assert payload["missing_inputs"] == []
    finally:
        process.kill()


def test_vasp_potcar_verify_order_supports_remote_snapshot(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_potcar"
    write_minimal_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_potcar_verify_order",
            {
                "backend": "remote",
                "target": "default",
                "poscar_path": str(workdir / "POSCAR"),
                "potcar_path": str(workdir / "POTCAR"),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["source_poscar_path"] == str(workdir / "POSCAR")
        assert payload["source_potcar_path"] == str(workdir / "POTCAR")
        assert payload["poscar_symbols"] == ["H"]
    finally:
        process.kill()


def test_vasp_remote_snapshot_low_limit_keeps_input_summaries_parseable(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_low_limit"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "Pt H",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text(
        "   VRHFIN =Pt: d9s1\n" + ("x" * 2000) + "\n   VRHFIN =H: s1\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        validated = call_mcp_tool(
            process,
            "vasp_validate_input_set",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
            1,
        )
        cost = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
            2,
        )
        potcar = call_mcp_tool(
            process,
            "vasp_potcar_verify_order",
            {
                "backend": "remote",
                "target": "default",
                "poscar_path": str(workdir / "POSCAR"),
                "potcar_path": str(workdir / "POTCAR"),
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
            3,
        )

        assert validated["status"] == "ok"
        assert cost["status"] == "ok"
        assert cost["atom_count"] == 3
        assert potcar["status"] == "ok"
        assert potcar["poscar_symbols"] == ["Pt", "H"]
        assert potcar["potcar_symbols"] == ["Pt", "H"]
    finally:
        process.kill()


def test_prepare_vasp_restart_auto_dry_run_for_contcar_continuation(tmp_path: Path) -> None:
    workdir = tmp_path / "restartable"
    write_minimal_vasp_input_set(workdir)
    (workdir / "OUTCAR").write_text("node interruption\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "prepare_vasp_restart",
            {
                "workdir": str(workdir),
                "mode": "auto",
                "dry_run": True,
                "incar_overrides": {"NSW": "80"},
            },
        )

        assert payload["status"] == "ready"
        assert payload["restart_action"] == "continue_from_contcar"
        assert payload["planned_file_ops"][0]["source"].endswith("CONTCAR")
        assert payload["planned_incar_updates"]["NSW"] == "80"
        assert payload["dry_run"] is True
        assert (workdir / "POSCAR").read_text(encoding="utf-8").startswith("H slab")
    finally:
        process.kill()


def test_prepare_vasp_restart_supports_remote_snapshot_dry_run(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_restartable"
    write_minimal_vasp_input_set(workdir)
    (workdir / "OUTCAR").write_text("node interruption\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "prepare_vasp_restart",
            {
                "backend": "ssh",
                "target": "default",
                "workdir": str(workdir),
                "mode": "auto",
                "dry_run": True,
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ready"
        assert payload["backend"] == "remote"
        assert payload["target"] == "yzw-cluster"
        assert payload["source_workdir"] == str(workdir)
        assert payload["snapshot_workdir"] != payload["source_workdir"]
        assert payload["restart_action"] == "continue_from_contcar"
        assert payload["planned_file_ops"][0]["source"].endswith("CONTCAR")
    finally:
        process.kill()


def test_prepare_vasp_restart_remote_write_script_is_bounded() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    script = vasp.build_remote_restart_script(
        "/home/example/task",
        [
            {
                "op": "copy",
                "source": "/home/example/task/CONTCAR",
                "destination": "/home/example/task/POSCAR",
            },
            {"op": "remove", "path": "/home/example/task/vasp.err"},
        ],
        {"NSW": "80"},
    )

    assert "cd '/home/example/task'" in script
    assert "cp 'CONTCAR' 'POSCAR'" in script
    assert "rm -f 'vasp.err'" in script
    assert "NSW = 80" in script
    assert "/home/example/task/CONTCAR" not in script


def test_generate_potcar_default_local_profile_writes_ordered_entries(tmp_path: Path) -> None:
    workdir = tmp_path / "potcar_task"
    workdir.mkdir()
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "Pt H",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    potcar_root = tmp_path / "potpaw"
    (potcar_root / "Pt").mkdir(parents=True)
    (potcar_root / "H").mkdir(parents=True)
    (potcar_root / "Pt" / "POTCAR").write_text("VRHFIN =Pt: d9s1\n", encoding="utf-8")
    (potcar_root / "H" / "POTCAR").write_text("VRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "generate_potcar_default",
            {
                "workdir": str(workdir),
                "backend": "local",
                "potcar_root": str(potcar_root),
                "write": True,
            },
        )

        assert payload["status"] == "written"
        assert payload["symbols"] == ["Pt", "H"]
        assert payload["verification"]["status"] == "ok"
        assert (workdir / "POTCAR").read_text(encoding="utf-8") == (
            "VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n"
        )
    finally:
        process.kill()


def test_vasp_remote_snapshot_decoder_creates_destination_dir(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    destination = tmp_path / "remote-parent"
    payload = "__CHEM_FILE__|OUTCAR|4\nVEVTVA==\n__CHEM_ENDFILE__\n"

    vasp_remote_audit.decode_remote_snapshot_stdout(payload, destination)

    assert (destination / "OUTCAR").read_text(encoding="utf-8") == "TEST"


def test_vasp_remote_snapshot_fetch_preserves_large_stdout(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    payload = "A" * 30000
    stdout = "\n".join(
        [
            "__CHEM_FILE__|OUTCAR|30000",
            base64.b64encode(payload.encode("utf-8")).decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )

    def fake_remote_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        assert kwargs["tool_id"] == "remote-vasp-audit-snapshot"
        return {"status": "completed", "stdout": stdout, "duration_seconds": 0.01}

    monkeypatch.setattr(
        vasp_remote_audit, "run_remote_snapshot_process", fake_remote_snapshot_process
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/remote/task",
        target="yzw-cluster",
        destination=tmp_path / "snapshot",
        max_file_bytes=40000,
    )

    assert result["status"] == "completed"
    assert (tmp_path / "snapshot" / "OUTCAR").read_text(encoding="utf-8") == payload


def test_vasp_campaign_classifier_uses_oversized_outcar_tail_summary(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    remote_root = tmp_path / "remote_campaign"
    finished = remote_root / "ads_static_finished"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    (finished / "OUTCAR").write_text("oversized placeholder\n", encoding="utf-8")
    tail_text = (
        "reached required accuracy - stopping structural energy minimisation\n"
        "free  energy   TOTEN  =      -9.000000 eV\n"
        "General timing and accounting informations for this job:\n"
    )

    def fake_fetch_remote_vasp_files(
        *,
        source_workdir: str,
        target: str | None,
        destination: Path,
        max_file_bytes: int,
    ) -> dict[str, Any]:
        vasp_remote_audit.copy_vasp_snapshot_tree(
            Path(source_workdir),
            destination,
            arguments={},
            read_metadata=lambda _path, _raw=None: {},
            collect_dependencies=lambda _metadata, _arguments: [],
        )
        (destination / "OUTCAR").unlink()
        (destination / "OUTCAR.tail").write_text(tail_text, encoding="utf-8")
        return {
            "status": "completed",
            "file_metadata": {
                "OUTCAR": {
                    "exists": True,
                    "size": 4_000_000,
                    "fetched": False,
                    "reason": "oversized",
                },
                "OUTCAR.tail": {
                    "exists": True,
                    "size": len(tail_text),
                    "fetched": True,
                    "reason": "tail",
                },
            },
        }

    monkeypatch.setattr(vasp_remote_audit, "fetch_remote_vasp_files", fake_fetch_remote_vasp_files)
    from servers import vasp

    payload = vasp.classify_vasp_campaign(
        {
            "backend": "remote",
            "target": "default",
            "task_dirs": [str(finished)],
            "remote_max_file_bytes": 1024,
        }
    )

    assert payload["tasks"][0]["state"] == "finished"
    assert payload["tasks"][0]["metrics"]["energy_toten_ev"] == -9.0
    assert payload["tasks"][0]["outcar_source"].endswith("OUTCAR.tail")
    assert payload["tasks"][0]["files"]["OUTCAR"]["exists"] is True
    assert payload["tasks"][0]["files"]["OUTCAR"]["remote_reason"] == "oversized"


def test_vasp_remote_snapshot_marks_oversized_files_present(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    stdout = "\n".join(
        [
            "__CHEM_FILE_META__|POTCAR|3000000|oversized",
            "__CHEM_FILE__|POSCAR|4",
            base64.b64encode(b"TEST").decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )

    def fake_remote_snapshot_process(**_kwargs: Any) -> dict[str, Any]:
        return {"status": "completed", "stdout": stdout, "duration_seconds": 0.01}

    monkeypatch.setattr(
        vasp_remote_audit, "run_remote_snapshot_process", fake_remote_snapshot_process
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/remote/task",
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
    )

    assert result["status"] == "completed"
    assert result["file_metadata"]["POTCAR"]["exists"] is True
    assert result["file_metadata"]["POTCAR"]["fetched"] is False
    assert result["file_metadata"]["POTCAR"]["reason"] == "oversized"
    manifest = vasp_remote_audit.snapshot_file_manifest(
        tmp_path / "snapshot", result["file_metadata"]
    )
    potcar = next(row for row in manifest if row["name"] == "POTCAR")
    assert potcar["exists"] is True
    assert potcar["fetched"] is False


def test_vasp_remote_snapshot_manifest_tracks_sub_vasp_submit_script(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    stdout = "\n".join(
        [
            "__CHEM_FILE__|sub.vasp|14",
            base64.b64encode(b"#!/bin/bash\n").decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )

    def fake_remote_snapshot_process(**_kwargs: Any) -> dict[str, Any]:
        return {"status": "completed", "stdout": stdout, "duration_seconds": 0.01}

    monkeypatch.setattr(
        vasp_remote_audit, "run_remote_snapshot_process", fake_remote_snapshot_process
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/remote/task",
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
    )
    manifest = vasp_remote_audit.snapshot_file_manifest(
        tmp_path / "snapshot", result["file_metadata"]
    )
    sub_vasp = next(row for row in manifest if row["name"] == "sub.vasp")

    assert sub_vasp["exists"] is True
    assert sub_vasp["fetched"] is True
    assert (tmp_path / "snapshot" / "sub.vasp").exists()


def test_vasp_readiness_detects_generic_vasp_submit_script(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "project.vasp").write_text(
        "#!/bin/bash\n#SBATCH -N 1\n#SBATCH -n 32\nmodule load VASP\nvasp_std\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "static", "stage": "preflight"},
        )

        scheduler = payload["parsed"]["scheduler"]
        assert scheduler["exists"] is True
        assert scheduler["path"].endswith("project.vasp")
        assert scheduler["script_kind"] == "vasp_submit"
        assert "directory.missing_submit_script" not in {
            finding["check_id"] for finding in payload["findings"]
        }
    finally:
        process.kill()


def test_vasp_acceptance_check_accepts_complete_clean_fixture(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: static\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "reached required accuracy - stopping structural energy minimisation",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_acceptance_check",
                    "arguments": {"workdir": str(tmp_path), "task_type": "static"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "accepted"
        assert payload["failure_class"] == "converged"
        assert payload["blockers"] == []
        assert payload["profile_summary"]["status"] == "ok"
    finally:
        process.kill()


def test_vasp_acceptance_check_remote_snapshot_uses_remote_backend(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "reached required accuracy - stopping structural energy minimisation",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: static\n", encoding="utf-8")
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_acceptance_check",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(tmp_path),
                "task_type": "static",
                "remote_fixture_mode": "local_snapshot",
            },
        )
        assert payload["status"] == "accepted"
        assert payload["backend"] == "remote"
        assert payload["source_workdir"] == str(tmp_path)
        assert payload["workdir"] == str(tmp_path)
        assert payload["failure_class"] == "converged"
        assert payload["missing_outputs"] == []
        assert "D:\\home" not in payload["snapshot_workdir"]
    finally:
        process.kill()


def test_vasp_acceptance_check_auto_remote_for_posix_workdir(
    monkeypatch: Any,
) -> None:
    tools_mcp = str(ROOT / "tools" / "mcp")
    if tools_mcp not in sys.path:
        sys.path.insert(0, tools_mcp)
    vasp_module = importlib.import_module("servers.vasp")
    calls: list[dict[str, Any]] = []

    def fake_snapshot_remote_single_vasp_workdir(**kwargs: Any) -> dict[str, Any]:
        calls.append(dict(kwargs))
        return {"status": "failed", "files": [], "execution": {"status": "fixture"}}

    monkeypatch.setattr(
        vasp_module,
        "snapshot_remote_single_vasp_workdir",
        fake_snapshot_remote_single_vasp_workdir,
    )

    payload = vasp_module.vasp_acceptance_check({"workdir": "/home/gengzi/yzw/vasp/projects/task"})

    assert calls
    assert calls[0]["source_workdir"] == "/home/gengzi/yzw/vasp/projects/task"
    assert calls[0]["target"] == "yzw-cluster"
    assert payload["backend"] == "remote"
    assert payload["workdir"] == "/home/gengzi/yzw/vasp/projects/task"
    assert payload["failure_class"] == "remote_snapshot_failed"


def test_vasp_acceptance_check_rejects_stderr_and_nelm(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "OSZICAR").write_text(" RMM: 1 -1.0E+00\n", encoding="utf-8")
    (tmp_path / "OUTCAR").write_text("WARNING: NELM reached before convergence\n", encoding="utf-8")
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "vasp.err").write_text("MPI_Abort called by rank 0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_acceptance_check",
                    "arguments": {"workdir": str(tmp_path)},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "rejected"
        assert payload["failure_class"] == "stderr_runtime_error"
        assert "stderr_clean" in payload["blockers"]
        assert "no_nelm_reached" in payload["blockers"]
    finally:
        process.kill()


def test_vasp_task_family_check_accepts_adsorption_relax_alias(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nNSW=80\nLDIPOL=.TRUE.\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "mode": "preflight",
            },
        )
        assert payload["status"] == "ok"
        assert payload["task_family"] == "adsorption"
        assert payload["profile"] == "adsorption"
        assert payload["blockers"] == []
    finally:
        process.kill()


def test_vasp_recommend_task_settings_returns_evidence_backed_selective_dynamics(
    tmp_path: Path,
) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_recommend_task_settings",
            {
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "system_type": "slab_adsorbate",
                "structure_path": str(tmp_path / "POSCAR"),
                "surface_axis": "z",
                "adsorbate_indices": [3],
                "method_profile": "pbe_d3_relax",
            },
        )

        assert payload["status"] == "REVIEW"
        assert payload["tool"] == "vasp_recommend_task_settings"
        assert payload["side_effect_level"] == "P0_readonly"
        assert payload["can_apply_automatically"] is False
        selective = payload["recommendation"]["selective_dynamics"]
        assert selective["strategy"] == "fix_bottom_slab_layers"
        assert selective["fixed_atom_indices"] == [1, 2]
        assert selective["mobile_atom_indices"] == [3]
        assert selective["requires_user_review"] is True
        assert payload["recommendation"]["incar"]["NSW"]["recommended"] == "80"
        assert payload["recommendation"]["kpoints"]["mesh"][2] == 1
        assert any(
            ref["source_type"] == "official_documentation" for ref in payload["evidence_refs"]
        )
        assert "structure_axis_inferred_from_poscar" in payload["assumptions"]
        assert payload["application_plan"]["writes_files"] is False
    finally:
        process.kill()


def test_compute_router_exposes_vasp_recommend_task_settings(tmp_path: Path) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        tools_payload = call_mcp_tool(process, "chem_compute_list_tools", {"server": "vasp"}, 1)
        assert "vasp_recommend_task_settings" in {tool["name"] for tool in tools_payload["tools"]}

        routed = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "vasp",
                "tool": "vasp_recommend_task_settings",
                "arguments": {
                    "workdir": str(tmp_path),
                    "task_family": "adsorption_relax",
                    "system_type": "slab_adsorbate",
                    "adsorbate_indices": [3],
                },
            },
            2,
        )
        assert routed["status"] == "ok"
        assert routed["result"]["tool"] == "vasp_recommend_task_settings"
        assert routed["result"]["recommendation"]["selective_dynamics"]["strategy"]
    finally:
        process.kill()


def test_compute_router_recommends_engine_settings_with_search_plan(
    tmp_path: Path,
) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert "chem_compute_recommend_engine_settings" in names

        payload = call_mcp_tool(
            process,
            "chem_compute_recommend_engine_settings",
            {
                "engine": "vasp",
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "system_type": "slab_adsorbate",
                "adsorbate_indices": [3],
                "evidence_mode": "hybrid_live_search_ready",
            },
            2,
        )

        assert payload["status"] == "REVIEW"
        assert payload["engine"] == "vasp"
        assert payload["tool"] == "chem_compute_recommend_engine_settings"
        assert payload["delegate_tool"] == "vasp_recommend_task_settings"
        assert payload["side_effect_level"] == "P0_readonly"
        assert payload["can_apply_automatically"] is False
        assert payload["can_promote_to_success"] is False
        providers = set(payload["evidence_search_plan"]["provider_candidates"])
        assert {
            "codex_web_search",
            "firecrawl_page_extraction",
            "crossref_metadata",
            "openalex_metadata",
            "semantic_scholar_metadata",
        }.issubset(providers)
        assert payload["evidence_search_plan"]["requires_external_evidence_results"] is True
        assert payload["recommendation_result"]["tool"] == "vasp_recommend_task_settings"
        assert payload["recommendation_result"]["recommendation"]["selective_dynamics"]["strategy"]
        assert payload["boundary"]["mcp_invokes_host_web_search"] is False
        assert "ResearchDecisionPackage" in payload["boundary"]["forbidden_outputs"]
    finally:
        process.kill()


def test_compute_router_gates_external_recommendation_evidence(tmp_path: Path) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_recommend_engine_settings",
            {
                "engine": "vasp",
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "system_type": "slab_adsorbate",
                "adsorbate_indices": [3],
                "external_evidence_results": [
                    {
                        "source_ref": "vasp-wiki-poscar",
                        "source_type": "official-documentation",
                        "title": "VASP Wiki POSCAR",
                        "url": "https://www.vasp.at/wiki/index.php/POSCAR",
                        "evidence_role": "parameter",
                        "supports": ["selective_dynamics"],
                    },
                    {
                        "source_ref": "background-review",
                        "source_type": "review",
                        "title": "Slab adsorption review",
                        "url": "https://example.invalid/review",
                        "evidence_role": "parameter",
                    },
                ],
            },
            2,
        )

        assert payload["source_quality"]["status"] == "WARN"
        assert "vasp-wiki-poscar" in payload["source_quality"]["accepted_source_refs"]
        assert "vasp-wiki-poscar" in payload["source_quality"]["parameter_evidence_source_refs"]
        assert "background-review" in payload["source_quality"]["rejected_source_refs"]
        assert "background-review" in payload["source_quality"]["background_only_source_refs"]
        assert (
            "background_only_parameter_source_rejected"
            in payload["source_quality"]["quality_flags"]
        )
        assert "parameter_evidence_available" in payload["source_quality"]["quality_flags"]
        assert payload["evidence_fusion"]["accepted_external_parameter_evidence_count"] == 1
        assert payload["evidence_fusion"]["rejected_external_evidence_count"] == 1
    finally:
        process.kill()


def test_compute_router_blocks_unsupported_engine_recommendation(tmp_path: Path) -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_recommend_engine_settings",
            {
                "engine": "orca",
                "workdir": str(tmp_path),
                "task_family": "single_point",
                "system_type": "molecule",
            },
            2,
        )

        assert payload["status"] == "BLOCK"
        assert payload["engine"] == "orca"
        assert payload["blockers"] == ["unsupported_engine_recommendation:orca"]
        assert payload["delegate_tool"] is None
        assert payload["can_apply_automatically"] is False
        assert payload["evidence_search_plan"]["query_intent"] == "parameter_and_method_evidence"
    finally:
        process.kill()


def test_vasp_task_family_check_neb_detects_ready_fixture(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nIMAGES=1\nIBRION=3\nPOTIM=0.1\nLCLIMB=.TRUE.\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: neb\n", encoding="utf-8")
    for image in ["00", "01", "02"]:
        image_dir = tmp_path / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (image_dir / "OUTCAR").write_text("force on ions\n", encoding="utf-8")
    (tmp_path / "neb.dat").write_text("0 0.0\n1 0.1\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_neb_check", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["details"]["image_dirs"] == ["00", "01", "02"]
    finally:
        process.kill()


def test_vasp_task_family_check_aimd_rejects_missing_trajectory(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=100\nPOTIM=1.0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_task_family_check",
                    "arguments": {"workdir": str(tmp_path), "task_family": "aimd"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "needs_attention"
        assert "missing_aimd_trajectory_or_energy_output" in payload["blockers"]
    finally:
        process.kill()


def test_vasp_task_family_check_static_requires_static_outputs_not_relax_rules(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(["vasp.6.2.1", "General timing and accounting informations for this job:"]),
        encoding="utf-8",
    )
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        missing_energy = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {"workdir": str(tmp_path), "task_family": "static"},
            1,
        )
        assert missing_energy["status"] == "needs_attention"
        assert "static_energy_unparseable" in missing_energy["blockers"]
        assert "relax_requires_ionic_steps" not in missing_energy["blockers"]

        (tmp_path / "OUTCAR").write_text(
            "\n".join(
                [
                    "vasp.6.2.1",
                    "free  energy   TOTEN  =       -1.00000000 eV",
                    "General timing and accounting informations for this job:",
                ]
            ),
            encoding="utf-8",
        )
        accepted = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {"workdir": str(tmp_path), "task_family": "static"},
            2,
        )
        assert accepted["status"] == "ok"
        assert accepted["details"]["normal_termination"] is True
        assert accepted["details"]["energy_ev"] == -1.0
    finally:
        process.kill()


def test_vasp_task_family_check_charge_post_accepts_bader_artifacts(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nLAECHG=.TRUE.\n", encoding="utf-8")
    for name in ["CHGCAR", "AECCAR0", "AECCAR2"]:
        (tmp_path / name).write_text("grid fixture\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_charge_post_check",
                    "arguments": {"workdir": str(tmp_path)},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["details"]["artifacts"] == ["CHGCAR", "AECCAR0", "AECCAR2"]
    finally:
        process.kill()


def test_vasp_real_family_parsers_extract_core_metrics(tmp_path: Path) -> None:
    neb = tmp_path / "neb"
    write_minimal_vasp_input_set(neb)
    for image, energy, force in [("00", 0.0, 0.01), ("01", 0.4, 0.03), ("02", 0.1, 0.02)]:
        image_dir = neb / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (neb / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (image_dir / "OSZICAR").write_text(
            f" 1 F= {energy:.6E} E0= {energy:.6E} d E =-.1E-04\n", encoding="utf-8"
        )
        (image_dir / "OUTCAR").write_text(f" 0 0 0 0 0 {force}\n", encoding="utf-8")
    (neb / "neb.dat").write_text("0.0 0.0\n0.5 0.4\n1.0 0.1\n", encoding="utf-8")

    dos = tmp_path / "dos"
    write_minimal_vasp_input_set(dos)
    (dos / "DOSCAR").write_text(
        "\n".join(["h"] * 5 + ["10 -10 3 5.5 1", "-1 0.1", "0 0.2", "1 0.3"]), encoding="utf-8"
    )
    (dos / "EIGENVAL").write_text(
        "\n".join(["h"] * 5 + ["2 1 2", "0 0 0 1", "1 4.0 1.0", "2 6.0 0.0"]),
        encoding="utf-8",
    )
    (dos / "PROCAR").write_text("procar\n", encoding="utf-8")

    aimd = tmp_path / "aimd"
    write_minimal_vasp_input_set(aimd)
    (aimd / "XDATCAR").write_text(
        "Direct configuration= 1\nDirect configuration= 2\n", encoding="utf-8"
    )
    (aimd / "OSZICAR").write_text("1 T= 300.0 E= -10.0\n2 T= 305.0 E= -9.5\n", encoding="utf-8")

    phonon = tmp_path / "phonon"
    write_minimal_vasp_input_set(phonon)
    (phonon / "FORCE_CONSTANTS").write_text("fc\n", encoding="utf-8")
    (phonon / "phonopy.yaml").write_text("frequency: -1.25\nfrequency: 2.5\n", encoding="utf-8")

    eos = tmp_path / "eos"
    write_minimal_vasp_input_set(eos)
    for label, volume, energy in [("vol_0", 10.0, -1.0), ("vol_1", 11.0, -1.1)]:
        directory = eos / label
        directory.mkdir()
        (directory / "OUTCAR").write_text(
            f"volume of cell : {volume}\nfree  energy   TOTEN  = {energy} eV\nin kB 1 2 3 4 5 6\n",
            encoding="utf-8",
        )

    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        calls = [
            ("vasp_parse_neb", {"workdir": str(neb)}),
            ("vasp_parse_dos_band", {"workdir": str(dos)}),
            ("vasp_parse_aimd", {"workdir": str(aimd)}),
            ("vasp_parse_phonon", {"workdir": str(phonon)}),
            ("vasp_parse_elastic_eos", {"workdir": str(eos)}),
        ]
        payloads = {}
        for name, args in calls:
            response = mcp_request(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": len(payloads) + 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": args},
                },
            )
            payloads[name] = json.loads(response["result"]["content"][0]["text"])
        assert payloads["vasp_parse_neb"]["barrier"] == 0.4
        assert payloads["vasp_parse_dos_band"]["fermi_energy"] == 5.5
        assert payloads["vasp_parse_dos_band"]["band_gap"] == 2.0
        assert payloads["vasp_parse_aimd"]["temperature_drift"] == 5.0
        assert payloads["vasp_parse_phonon"]["imaginary_mode_count"] == 1
        assert payloads["vasp_parse_elastic_eos"]["fit_input"][0]["volume"] == 10.0
    finally:
        process.kill()


def test_vasp_neb_parser_reports_broken_image_reasons(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    for image, energy in [("00", 0.0), ("01", 0.4), ("02", 0.1)]:
        image_dir = tmp_path / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        if image != "02":
            (image_dir / "OSZICAR").write_text(
                f" 1 F= {energy:.6E} E0= {energy:.6E} d E =-.1E-04\n",
                encoding="utf-8",
            )
        if image == "00":
            (image_dir / "OUTCAR").write_text(" 0 0 0 0.0 0.0 0.02\n", encoding="utf-8")
    (tmp_path / "neb.dat").write_text("0.0 0.0\n0.5 0.4\n1.0 0.1\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_neb", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["barrier"] == 0.4
        assert payload["broken_images"] == ["01", "02"]
        assert payload["images"][0]["outcar_summary"]["status"] == "ok"
        assert payload["image_break_reasons"]["01"] == ["missing_outcar", "missing_max_force"]
        assert payload["image_break_reasons"]["02"] == [
            "missing_oszicar",
            "missing_outcar",
            "missing_energy",
            "missing_max_force",
        ]
    finally:
        process.kill()


def test_vasp_dos_band_parser_handles_spin_eigenval_and_procar_summary(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "DOSCAR").write_text(
        "\n".join(["h"] * 5 + ["10 -10 3 5.5 1", "-1 0.1", "0 0.2", "1 0.3"]),
        encoding="utf-8",
    )
    (tmp_path / "EIGENVAL").write_text(
        "\n".join(
            [
                "h",
                "h",
                "h",
                "h",
                "h",
                "4 1 2",
                "0 0 0 1",
                "1 4.0 4.5 1.0 1.0",
                "2 6.0 6.5 0.0 0.0",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "PROCAR").write_text(
        "# of k-points:     1         # of bands:     2         # of ions:     3\n"
        "ion      s      p      d      tot\n"
        "tot    0.1    0.2    0.3    0.6\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_dos_band", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["spin_channels"] == 2
        assert payload["band_gap"] == 2.0
        assert payload["spin_band_gaps"] == {"up": 2.0, "down": 2.0}
        assert payload["procar_summary"]["kpoint_count"] == 1
        assert payload["procar_summary"]["band_count"] == 2
        assert payload["procar_summary"]["has_projection_weights"] is True
    finally:
        process.kill()


def test_vasp_profile_validation_and_recovery_advice(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\nISIF=2\nEDIFFG=-0.03\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: relax\n", encoding="utf-8")
    (tmp_path / "OUTCAR").write_text("WARNING: NELM reached before convergence\n", encoding="utf-8")
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "CHGCAR").write_text("chg\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_validate_incar_profile",
                    "arguments": {"workdir": str(tmp_path), "profile": "relax"},
                },
            },
        )
        profile_payload = json.loads(response["result"]["content"][0]["text"])
        assert profile_payload["status"] == "ok"
        assert profile_payload["method_profile_declared"] is True

        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "vasp_recovery_advice", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        recovery_payload = json.loads(response["result"]["content"][0]["text"])
        assert recovery_payload["restart_eligible"] is True
        assert any("NELM" in item for item in recovery_payload["recommendations"])
    finally:
        process.kill()


def test_vasp_profile_validation_rejects_conflicting_runbook_and_bad_combinations(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=5\nICHARG=2\nLORBIT=11\nISMEAR=0\nSIGMA=-0.1\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: relax\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_validate_incar_profile",
                    "arguments": {"workdir": str(tmp_path), "profile": "dos"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "invalid"
        assert payload["declared_profiles"] == ["relax"]
        assert "runbook_method_profile_conflict" in payload["blockers"]
        assert "nsw_value_not_allowed" in payload["blockers"]
        assert "icharg_value_not_allowed" in payload["blockers"]
        assert "sigma_must_be_nonnegative" in payload["blockers"]
    finally:
        process.kill()


def test_vasp_acceptance_check_rejects_method_profile_conflict(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: relax\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "reached required accuracy - stopping structural energy minimisation\n"
        "free  energy   TOTEN  =      -1.000000 eV\n"
        "General timing and accounting informations for this job:\n",
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_acceptance_check",
                    "arguments": {"workdir": str(tmp_path), "task_type": "static"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "rejected"
        assert "method_profile_valid" in payload["blockers"]
        assert "runbook_method_profile_conflict" in payload["profile_summary"]["blockers"]
    finally:
        process.kill()


def test_vasp_task_readiness_audit_reports_full_checklist_and_structured_risks(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=80\nIBRION=2\nISIF=2\n",
        encoding="utf-8",
    )
    (tmp_path / "KPOINTS").write_text(
        "Gamma\n0\nGamma\n3 3 2\n0 0 0\n",
        encoding="utf-8",
    )
    (tmp_path / "POSCAR").write_text(
        "\n".join(
            [
                "O on H slab",
                "1.0",
                "6 0 0",
                "0 6 0",
                "0 0 10",
                "H O",
                "1 1",
                "Cartesian",
                "0 0 0",
                "0 0 1.0",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "POTCAR").write_text(
        "VRHFIN =O: p4\nENMAX = 400; ENMIN = 300\nVRHFIN =H: s1\nENMAX = 250; ENMIN = 200\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text(
        "method_profile: adsorption\ntask_family: adsorption\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        catalog = call_mcp_tool(process, "vasp_rule_catalog", {}, 1)
        assert catalog["section_count"] == 26
        assert "directory_integrity" in catalog["section_ids"]
        assert "risk_output" in catalog["section_ids"]

        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "adsorption", "stage": "acceptance"},
            2,
        )
        assert payload["status"] in {"BLOCK", "FAIL"}
        assert payload["coverage"]["section_count"] == 26
        assert payload["risk_levels"] == [
            "PASS",
            "WARN",
            "REVIEW",
            "BLOCK",
            "FAIL",
            "RUNNING",
            "PENDING",
        ]

        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "potcar.symbol_order_mismatch" in check_ids
        assert "kpoints.slab_z_not_one" in check_ids
        assert "adsorption.missing_site_provenance" in check_ids
        assert "directory.missing_output.OUTCAR" in check_ids
        assert "provenance.missing_stage_id" in check_ids
        for finding in payload["findings"]:
            assert {"evidence_file", "actual_value", "expected_rule", "impact"}.issubset(finding)
    finally:
        process.kill()


def test_vasp_task_readiness_audit_static_acceptance_does_not_require_relax_accuracy(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nIBRION=-1\nISMEAR=0\nSIGMA=0.05\nLCHARG=.TRUE.\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "free  energy   TOTEN  =      -1.234567 eV",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.12345670E+01 E0= -.12345670E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "CHGCAR").write_text("charge grid\n", encoding="utf-8")
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    (tmp_path / "slurm.sh").write_text(
        "#!/bin/bash\n#SBATCH -N 1\n#SBATCH -n 16\n#SBATCH -t 00:10:00\n"
        "module load VASP\nsrun vasp_std\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text(
        "\n".join(
            [
                "stage_id: stage-static-001",
                "logical_item: static-energy",
                "parent_stage: stage-relax-001",
                "input_source: accepted CONTCAR",
                "job_id: 12345",
                "node: test-node",
                "submitted_at: 2026-06-27T00:00:00Z",
                "completed_at: 2026-06-27T00:05:00Z",
                "runtime: 00:05:00",
                "method_profile: static",
                "task_family: static",
                "energy_unit: eV",
                "energy_source: static",
                "clean_parent_reference: clean-parent",
                "gas_reference: gas-reference",
                "adsorption_energy_formula: E_ads = E_total - E_clean - E_gas",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "static", "stage": "acceptance"},
            1,
        )
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "static.required_accuracy_missing" not in check_ids
        assert payload["sections"]["static_acceptance"]["status"] in {"PASS", "WARN", "REVIEW"}
        assert payload["parsed"]["outcar"]["toten"] == -1.234567
    finally:
        process.kill()


def test_vasp_task_readiness_audit_band_requires_line_mode_kpoints(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "CHGCAR").write_text("charge grid\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "band", "stage": "preflight"},
            1,
        )
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert payload["requested_task_family"] == "band"
        assert payload["task_family"] == "dos_band"
        assert "kpoints.band_not_line_mode" in check_ids
        assert any(
            item["section"] == "kpoints" and item["owner_mcp"] == "chem-vaspkit-vtst"
            for item in payload["recommended_followup_tools"]
        )
    finally:
        process.kill()


def test_vasp_recovery_advice_classifies_restart_artifacts_after_walltime(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "OUTCAR").write_text("wall time exceeded\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.100000E+01 E0= -.100000E+01 d E =-.1E-04\n", encoding="utf-8"
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "WAVECAR").write_text("wave\n", encoding="utf-8")
    (tmp_path / "vasp.err").write_text("CANCELLED DUE TO TIME LIMIT\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_recovery_advice", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["restart_eligible"] is True
        assert payload["restart_mode"] == "wavefunction_only"
        assert payload["missing_restart_artifacts"] == ["CHGCAR"]
        assert any("CHGCAR missing" in item for item in payload["recommendations"])
    finally:
        process.kill()


def test_vasp_required_task_family_tools_run_on_fixture(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\nLCHARG=.TRUE.\nLWAVE=.TRUE.\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text(
        "method_profile: static\ntask_family: static\n", encoding="utf-8"
    )
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "reached required accuracy - stopping structural energy minimisation\n"
        "free  energy   TOTEN  =      -1.000000 eV\n"
        "General timing and accounting informations for this job:\n",
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "WAVECAR").write_text("wave\n", encoding="utf-8")
    (tmp_path / "CHGCAR").write_text("chg\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        matrix = call_mcp_tool(process, "vasp_task_family_matrix", {}, 1)
        assert matrix["status"] == "ok"
        assert {"static", "neb", "dos_band", "aimd", "phonon", "defect", "hybrid"}.issubset(
            matrix["families"]
        )

        gamma = call_mcp_tool(process, "vasp_kpoints_plan", {"strategy": "gamma"}, 2)
        line = call_mcp_tool(
            process,
            "vasp_kpoints_plan",
            {"strategy": "line", "line_path": ["G 0 0 0", "X 0.5 0 0"]},
            3,
        )
        slab = call_mcp_tool(
            process, "vasp_kpoints_plan", {"strategy": "slab-2d", "mesh": [4, 4, 9]}, 4
        )
        assert gamma["mode"] == "Gamma"
        assert line["mode"] == "Line-mode"
        assert "4 4 1" in slab["content"]

        potcar = call_mcp_tool(
            process,
            "vasp_potcar_verify_order",
            {"poscar_path": str(tmp_path / "POSCAR"), "potcar_path": str(tmp_path / "POTCAR")},
            5,
        )
        assert potcar["status"] == "ok"
        assert potcar["poscar_symbols"] == ["H"]

        compiled = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "workdir": str(tmp_path / "compiled"),
                "task_family": "dos",
                "poscar_path": str(tmp_path / "POSCAR"),
                "potcar_path": str(tmp_path / "POTCAR"),
                "write": True,
            },
            6,
        )
        assert compiled["status"] == "compiled"
        assert (tmp_path / "compiled" / "INCAR").exists()
        assert (tmp_path / "compiled" / "POSCAR").exists()
        assert (tmp_path / "compiled" / "POTCAR").exists()
        assert "NEDOS" in compiled["files"]["INCAR"]["content"]
        assert compiled["input_summary"]["status"] == "ok"

        accepted = call_mcp_tool(
            process,
            "vasp_acceptance_by_family",
            {"workdir": str(tmp_path), "task_family": "static"},
            7,
        )
        assert accepted["status"] == "accepted"
        assert accepted["task_readiness_audit"]["coverage"]["section_count"] == 26
        assert accepted["task_readiness_audit"]["sections"]["static_acceptance"]["status"] in {
            "PASS",
            "WARN",
            "REVIEW",
        }

        route = call_mcp_tool(
            process,
            "vasp_postprocess_route",
            {"workdir": str(tmp_path), "task_family": "dos"},
            8,
        )
        assert "vaspkit_dos_postprocess" in route["required_tools"]
        assert any(step["ready"] is False for step in route["steps"])

        restart = call_mcp_tool(
            process,
            "vasp_restart_plan",
            {
                "workdir": str(tmp_path),
                "task_family": "static",
                "target_workdir": str(tmp_path / "restart"),
            },
            9,
        )
        assert restart["status"] == "ok"
        assert restart["restart_mode"] == "wavefunction_and_charge"
        assert {"CONTCAR", "WAVECAR", "CHGCAR"}.issubset(set(restart["copy_files"]))
    finally:
        process.kill()


def test_vasp_restart_plan_remote_backend_preserves_source_path(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_completed_vasp_task(workdir, task_family="relax", logical_task_id="parent_dual_relax")
    (workdir / "WAVECAR").write_text("wavefunction\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_restart_plan",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "relax",
                "remote_fixture_mode": "local_snapshot",
            },
            1,
        )

        assert payload["backend"] == "remote"
        assert payload["workdir"] == str(workdir)
        assert payload["source_workdir"] == str(workdir)
        assert payload["snapshot_workdir"] != payload["source_workdir"]
        assert payload["status"] == "ok"
        assert "CONTCAR" in payload["copy_files"]
        assert "WAVECAR" in payload["copy_files"]
        assert "D:\\home" not in payload["workdir"]
    finally:
        process.kill()


def test_wsl_runtime_mcp_lists_audited_commands_without_running_them() -> None:
    process = start_mcp_server("wsl-runtime")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "wsl_list_commands", "arguments": {"filter": "vaspkit"}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert any(command["tool_id"] == "vaspkit" for command in payload["commands"])
        assert "not product capability promotion" in payload["boundary"]
    finally:
        process.kill()


def test_structure_mcp_runs_packmol_with_real_input_file(tmp_path: Path) -> None:
    water = tmp_path / "water.xyz"
    water.write_text(
        "3\nwater\nO 0.0 0.0 0.0\nH 0.8 0.0 0.0\nH -0.2 0.7 0.0\n",
        encoding="utf-8",
    )
    input_file = tmp_path / "packmol.inp"
    output_file = tmp_path / "packed.xyz"
    input_file.write_text(
        "\n".join(
            [
                "tolerance 2.0",
                "filetype xyz",
                "output packed.xyz",
                "",
                "structure water.xyz",
                "  number 1",
                "  inside box 0. 0. 0. 5. 5. 5.",
                "end structure",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "structure_run_packmol",
                    "arguments": {
                        "args": ["-i", str(input_file.name)],
                        "workdir": str(tmp_path),
                        "expected_outputs": [str(output_file)],
                        "timeout_seconds": 60,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "completed"
        assert payload["exit_code"] == 0
        assert output_file.exists()
    finally:
        process.kill()


def test_electronic_post_mcp_imports_pyprocar_from_dedicated_env() -> None:
    process = start_mcp_server("electronic-post")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "electronic_post_python_probe",
                    "arguments": {"timeout_seconds": 120},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "completed"
        assert payload["libraries"]["pyprocar"]["available"] is True
        assert payload["libraries"]["pyvista"]["available"] is True
        assert payload["libraries"]["vtk"]["available"] is True
    finally:
        process.kill()


def test_electronic_post_required_tools_parse_fixture_outputs(tmp_path: Path) -> None:
    (tmp_path / "ACF.dat").write_text(
        "# Bader Analysis\n    1 H 0 0 0 0.55 0 0 0\n    2 O 0 0 0 7.45 0 0 0\n",
        encoding="utf-8",
    )
    (tmp_path / "critic2.out").write_text(
        "Critical point found\nBCP 1 rho 0.123\n", encoding="utf-8"
    )
    (tmp_path / "lobsterout").write_text(
        "finished successfully\nTotal spilling: 1.5 %\n", encoding="utf-8"
    )
    (tmp_path / "phonopy.yaml").write_text("frequency: -0.2\nfrequency: 1.3\n", encoding="utf-8")
    (tmp_path / "band.dat").write_text("0 1\n1 2\n", encoding="utf-8")
    (tmp_path / "dos.dat").write_text("-1 0.1\n0 0.2\n", encoding="utf-8")
    (tmp_path / "PROCAR").write_text(
        "# of k-points: 1 # of bands: 2 # of ions: 1\n", encoding="utf-8"
    )
    (tmp_path / "wannier90.win").write_text(
        "num_wann = 4\nbegin projections\nH:s\nend projections\n", encoding="utf-8"
    )
    (tmp_path / "wannier90.wout").write_text("Total spread 10.5\n", encoding="utf-8")

    process = start_mcp_server("electronic-post")
    try:
        initialize_mcp(process)
        bader = call_mcp_tool(
            process, "bader_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 1
        )
        critic2 = call_mcp_tool(
            process, "critic2_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 2
        )
        lobster = call_mcp_tool(
            process, "lobster_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 3
        )
        phonopy = call_mcp_tool(
            process, "phonopy_run_and_parse", {"workdir": str(tmp_path), "parse_only": True}, 4
        )
        sumo = call_mcp_tool(
            process, "sumo_band_dos_render", {"workdir": str(tmp_path), "parse_only": True}, 5
        )
        pyprocar = call_mcp_tool(
            process, "pyprocar_band_dos_render", {"workdir": str(tmp_path), "parse_only": True}, 6
        )
        wannier = call_mcp_tool(
            process, "wannier90_postprocess_check", {"workdir": str(tmp_path)}, 7
        )
        assert bader["status"] == "ok"
        assert bader["summary"]["atom_count"] == 2
        assert critic2["summary"]["critical_point_count"] == 1
        assert lobster["summary"]["finished"] is True
        assert phonopy["summary"]["imaginary_mode_count"] == 1
        assert sumo["status"] == "ok"
        assert pyprocar["status"] == "ok"
        assert wannier["status"] == "ok"
        assert wannier["summary"]["num_wann"] == 4
    finally:
        process.kill()


def test_structure_adsorption_preflight_checks_height_lateral_and_potcar(tmp_path: Path) -> None:
    poscar = tmp_path / "POSCAR"
    potcar = tmp_path / "POTCAR"
    poscar.write_text(
        "\n".join(
            [
                "adsorption fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.2",
            ]
        ),
        encoding="utf-8",
    )
    potcar.write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "structure_adsorption_preflight",
                    "arguments": {
                        "structure_path": str(poscar),
                        "potcar_path": str(potcar),
                        "adsorbate_indices": [2],
                        "slab_indices": [0, 1],
                        "min_adsorbate_height": 1.0,
                        "min_lateral_image_distance": 6.0,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["height_summary"]["min_height_above_slab"] == 2.2
        assert payload["potcar_summary"]["symbols"] == ["Pt", "H"]
        assert payload["problems"] == []
    finally:
        process.kill()


def test_structure_adsorption_batch_preflight_checks_selective_dynamics_and_vacuum(
    tmp_path: Path,
) -> None:
    good_poscar = tmp_path / "POSCAR.good"
    bad_poscar = tmp_path / "POSCAR.bad"
    potcar = tmp_path / "POTCAR"
    good_poscar.write_text(
        "\n".join(
            [
                "adsorption batch fixture good",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 F F F",
                "2 0 0 F F F",
                "1 1 2.5 T T T",
            ]
        ),
        encoding="utf-8",
    )
    bad_poscar.write_text(
        "\n".join(
            [
                "adsorption batch fixture bad",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 8",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 0.3",
            ]
        ),
        encoding="utf-8",
    )
    potcar.write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "structure_adsorption_batch_preflight",
                    "arguments": {
                        "structure_paths": [str(good_poscar), str(bad_poscar)],
                        "potcar_path": str(potcar),
                        "adsorbate_indices": [2],
                        "slab_indices": [0, 1],
                        "fixed_layer_indices": [0, 1],
                        "require_selective_dynamics": True,
                        "min_adsorbate_height": 1.0,
                        "min_adsorbate_slab_distance": 1.0,
                        "min_lateral_image_distance": 6.0,
                        "min_vacuum_thickness": 12.0,
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "invalid"
        assert payload["count"] == 2
        assert payload["consistency_summary"]["valid_count"] == 1
        assert payload["consistency_summary"]["invalid_count"] == 1
        assert payload["consistency_summary"]["element_orders"] == [["Pt", "H"]]
        assert payload["invalid_paths"] == [str(bad_poscar.resolve())]
        assert payload["results"][0]["status"] == "ok"
        assert payload["results"][0]["selective_dynamics"]["unfixed_requested_indices"] == []
        assert payload["results"][0]["vacuum_thickness"] == 17.5
        assert payload["results"][1]["status"] == "invalid"
        assert "selective_dynamics_missing" in payload["results"][1]["problems"]
        assert "adsorbate_too_close_to_slab" in payload["results"][1]["problems"]
    finally:
        process.kill()


def test_structure_remote_adsorption_batch_preflight_uses_snapshot_and_infers_indices(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_structures"
    task_a = remote_root / "con2c_h2o_ads_relax"
    task_b = remote_root / "con2c_h2o_ads_static"
    write_adsorption_vasp_input_set(task_a, title="remote relax")
    write_adsorption_vasp_input_set(task_b, title="remote static")
    (task_a / "CONTCAR").write_text(
        (task_a / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (task_b / "CONTCAR").write_text(
        (task_b / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_remote_adsorption_batch_preflight",
            {
                "target": "yzw-cluster",
                "workdirs": [str(task_a), str(task_b)],
                "structure_filename": "CONTCAR",
                "remote_fixture_mode": "local_snapshot",
                "adsorbate_symbols": ["H"],
                "min_adsorbate_height": 1.0,
                "min_lateral_image_distance": 6.0,
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["count"] == 2
        assert [result["remote_workdir"] for result in payload["results"]] == [
            str(task_a),
            str(task_b),
        ]
        assert payload["results"][0]["adsorbate_indices"] == [2]
        assert payload["results"][0]["slab_indices"] == [0, 1]
        assert payload["results"][0]["evidence_paths"]["remote_structure_path"].endswith("/CONTCAR")
        assert Path(payload["results"][0]["evidence_paths"]["snapshot_structure_path"]).exists()
    finally:
        process.kill()


def test_structure_remote_adsorption_batch_preflight_parent_model_does_not_apply_adsorption_vacuum_rule(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_structures"
    parent = remote_root / "parent_dual_relax"
    write_minimal_vasp_input_set(parent)
    (parent / "CONTCAR").write_text(
        "\n".join(
            [
                "compact interface parent",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 36",
                "Co C N",
                "1 1 1",
                "Cartesian",
                "0 0 0",
                "1 1 18",
                "2 2 35.3",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_remote_adsorption_batch_preflight",
            {
                "target": "yzw-cluster",
                "workdirs": [str(parent)],
                "structure_filename": "CONTCAR",
                "remote_fixture_mode": "local_snapshot",
                "task_family": "parent",
                "min_vacuum_thickness": 12.0,
            },
            1,
        )

        assert payload["status"] == "ok"
        result = payload["results"][0]
        assert result["status"] == "review"
        assert result["model_type"] == "parent"
        assert result["adsorption_rules_applied"] is False
        assert result["problems"] == []
        assert "slab_vacuum_too_thin" not in result["problems"]
    finally:
        process.kill()


def test_structure_remote_adsorption_batch_preflight_interface_parent_skips_adsorption_rules(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_structures"
    parent = remote_root / "parent_dual_relax"
    write_minimal_vasp_input_set(parent)
    (parent / "CONTCAR").write_text(
        "\n".join(
            [
                "compact interface parent",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 36",
                "Co C N",
                "1 1 1",
                "Cartesian",
                "0 0 0",
                "1 1 18",
                "2 2 35.3",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "structure_remote_adsorption_batch_preflight",
            {
                "target": "yzw-cluster",
                "workdirs": [str(parent)],
                "structure_filename": "CONTCAR",
                "remote_fixture_mode": "local_snapshot",
                "model_type": "interface_parent",
                "task_family": "relax",
                "min_vacuum_thickness": 12.0,
            },
            1,
        )

        assert payload["status"] == "ok"
        result = payload["results"][0]
        assert result["status"] == "review"
        assert result["model_type"] == "parent"
        assert result["adsorption_rules_applied"] is False
        assert result["problems"] == []
        assert "slab_vacuum_too_thin" not in result["problems"]
    finally:
        process.kill()


def test_structure_required_high_level_builders_run_on_fixtures(tmp_path: Path) -> None:
    base = tmp_path / "POSCAR.base"
    base.write_text(
        "\n".join(
            [
                "Pt slab",
                "1.0",
                "8 0 0",
                "0 8 0",
                "0 0 16",
                "Pt",
                "2",
                "Cartesian",
                "0 0 0",
                "2 2 1.5",
            ]
        ),
        encoding="utf-8",
    )
    adsorbate = tmp_path / "H.xyz"
    adsorbate.write_text("1\nH\nH 0 0 0\n", encoding="utf-8")
    potcar = tmp_path / "POTCAR"
    potcar.write_text("VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n", encoding="utf-8")
    process = start_mcp_server("structure")
    try:
        initialize_mcp(process)
        slab = call_mcp_tool(
            process,
            "structure_build_slab",
            {
                "input_path": str(base),
                "output_path": str(tmp_path / "POSCAR.slab"),
                "miller_index": [1, 1, 1],
                "layers": 3,
                "vacuum": 18,
            },
            1,
        )
        assert slab["status"] in {"completed", "planned"}
        assert Path(slab["output_path"]).exists()

        sites = call_mcp_tool(
            process,
            "structure_build_adsorption_sites",
            {
                "slab_path": str(slab["output_path"]),
                "adsorbate_path": str(adsorbate),
                "output_dir": str(tmp_path / "ads_sites"),
                "site_types": ["top", "bridge", "hollow"],
                "height": 1.8,
            },
            2,
        )
        assert sites["status"] == "ok"
        assert len(sites["candidates"]) == 3
        assert all(Path(candidate["path"]).exists() for candidate in sites["candidates"])

        interface = call_mcp_tool(
            process,
            "structure_build_interface",
            {
                "film_path": str(base),
                "substrate_path": str(base),
                "output_path": str(tmp_path / "POSCAR.interface"),
                "gap": 2.5,
            },
            3,
        )
        assert interface["status"] == "ok"
        assert Path(interface["output_path"]).exists()

        vacancy = call_mcp_tool(
            process,
            "structure_build_defect",
            {
                "structure_path": str(base),
                "output_path": str(tmp_path / "POSCAR.vacancy"),
                "defect_type": "vacancy",
                "site_index": 0,
            },
            4,
        )
        assert vacancy["status"] == "ok"
        assert vacancy["defect"]["type"] == "vacancy"

        dopant = call_mcp_tool(
            process,
            "structure_build_dopant",
            {
                "structure_path": str(base),
                "output_path": str(tmp_path / "POSCAR.dopant"),
                "site_index": 1,
                "dopant_symbol": "Au",
            },
            5,
        )
        assert dopant["status"] == "ok"
        assert "Au" in dopant["symbols"]

        vacancy_interstitial = call_mcp_tool(
            process,
            "structure_build_vacancy_interstitial",
            {
                "structure_path": str(base),
                "output_dir": str(tmp_path / "vi"),
                "vacancy_indices": [0],
                "interstitial_symbol": "H",
                "interstitial_frac": [0.5, 0.5, 0.5],
            },
            6,
        )
        assert vacancy_interstitial["status"] == "ok"
        assert Path(vacancy_interstitial["vacancy_path"]).exists()
        assert Path(vacancy_interstitial["interstitial_path"]).exists()

        batch = call_mcp_tool(
            process,
            "structure_batch_generate_candidates",
            {
                "structure_path": str(base),
                "adsorbate_path": str(adsorbate),
                "output_dir": str(tmp_path / "batch"),
                "task_family": "adsorption",
            },
            7,
        )
        assert batch["status"] == "ok"
        assert len(batch["candidates"]) >= 3

        preflight = call_mcp_tool(
            process,
            "structure_scientific_preflight_by_task_family",
            {
                "task_family": "adsorption",
                "structure_path": sites["candidates"][0]["path"],
                "potcar_path": str(potcar),
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "min_adsorbate_height": 1.0,
            },
            8,
        )
        assert preflight["status"] == "ok"
        assert preflight["task_family"] == "adsorption"
        assert preflight["preflight"]["problems"] == []
    finally:
        process.kill()


def test_remote_cluster_mcp_returns_audited_profile_without_ssh() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "remote_cluster_profile", "arguments": {}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert payload["profile_id"] == "yzw-cluster"
        assert "sbatch" in payload["scheduler_commands"]
        assert "VASPKIT/1.4.0" in payload["module_hints"]
    finally:
        process.kill()


def test_remote_cluster_mcp_accepts_client_prefixed_profile_tool_name() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(process, "mcp__chem_remote_cluster.remote_cluster_profile", {})

        assert payload["status"] == "ok"
        assert payload["profile_id"] == "yzw-cluster"
        assert payload["default_target"] == "yzw-cluster"
        assert "yzw-cluster" in payload["targets"]
        assert payload["target_aliases"]["default"] == "yzw-cluster"

        payload = call_mcp_tool(
            process,
            "mcp__chem_remote_clusterremote_cluster_profile",
            {},
            2,
        )

        assert payload["status"] == "ok"
        assert payload["profile_id"] == "yzw-cluster"
    finally:
        process.kill()


def test_remote_cluster_exposes_vasp_safety_chain_proxy_tools(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        expected = {
            "classify_vasp_campaign",
            "classify_vasp_campaign_dag",
            "monitor_vasp_campaign_readonly",
            "preflight_vasp_submission_strategy",
            "submit_canonical_vasp_task",
            "remote_submit_canonical_vasp_task",
            "vasp_compute_task_audit",
            "vasp_task_family_check",
            "vasp_task_readiness_audit",
            "vasp_validate_input_set",
        }
        assert expected.issubset(names)

        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {
                "backend": "local",
                "workdir": str(tmp_path),
                "task_family": "static",
                "stage": "preflight",
            },
            2,
        )

        assert payload["coverage"]["section_count"] == 26
        assert payload["workdir"] == str(tmp_path)
    finally:
        process.kill()


def test_remote_cluster_job_detail_splits_multiple_job_commands() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    commands: list[str] = []

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
    ) -> tuple[str, dict[str, Any]]:
        commands.append(remote_command)
        job_id = "40655" if "40655" in remote_command else "40689"
        return (
            f"JobId={job_id} JobName=vasp JobState=RUNNING WorkDir=/remote/{job_id}\n",
            {"status": "completed", "tool_id": tool_id},
        )

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail(
            {"target": "default", "job_ids": ["40655", "40689"]}
        )
    finally:
        remote_cluster.remote_text_or_fixture = original

    assert commands == [
        "'scontrol' 'show' 'job' '40655' '-o'",
        "'scontrol' 'show' 'job' '40689' '-o'",
    ]
    assert payload["target"] == "yzw-cluster"
    assert [job["JobId"] for job in payload["jobs"]] == ["40655", "40689"]


def test_remote_run_shell_maps_default_target(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "env_id": "remote:yzw-cluster",
            "command_preview": kwargs["command"],
            "stdout": "ok\n",
            "stderr": "",
            "exit_code": 0,
        }

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)

    payload = chem_mcp_server.remote_run_shell(
        {"target": "default", "command": "hostname", "timeout_seconds": 5}
    )

    assert calls[0]["command"][1] == "yzw-cluster"
    assert payload["command_preview"][1] == "yzw-cluster"


def test_remote_run_shell_escalates_scheduler_write_side_effect(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        return {
            "status": "completed",
            "env_id": "remote:yzw-cluster",
            "command_preview": kwargs["command"],
            "stdout": "Submitted batch job 40870\n",
            "stderr": "",
            "exit_code": 0,
            "side_effect_level": kwargs["side_effect_level"],
        }

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)

    payload = chem_mcp_server.remote_run_shell(
        {
            "target": "yzw-cluster",
            "command": "sbatch --chdir=/tmp --nodelist=cn10 submit.sbatch",
            "timeout_seconds": 5,
        }
    )

    assert calls[0]["side_effect_level"] == "P5_remote_scheduler_write"
    assert payload["side_effect_level"] == "P5_remote_scheduler_write"


def test_remote_tail_file_rejects_paths_with_structured_error() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    payload = chem_mcp_server.remote_tail_file(
        {"target": "yzw-cluster", "paths": ["/tmp/a.err", "/tmp/b.err"], "lines": 10}
    )

    assert payload["status"] == "BLOCK"
    assert payload["failure_class"] == "schema_error"
    assert payload["blockers"] == ["remote_tail_file_requires_path_not_paths"]


def test_remote_cluster_stable_interfaces_parse_fixture_outputs(tmp_path: Path) -> None:
    workdir = tmp_path / "campaign" / "static-h2"
    write_completed_vasp_task(workdir, task_family="static", logical_task_id="static h2")
    sibling = tmp_path / "campaign" / "relax-h2"
    sibling.mkdir(parents=True)
    (sibling / "OUTCAR").write_text("relax fixture\n", encoding="utf-8")

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        queue = call_mcp_tool(
            process,
            "remote_slurm_queue",
            {
                "fixture_stdout": (
                    "123|debug|static-h2|yangz|RUNNING|00:02|1|node01|"
                    "/home/gengzi/yzw/projects/static-h2\n"
                    "124|debug|other|other|PENDING|00:00|1|(Priority)|/tmp/other\n"
                ),
                "project_filter": "static",
                "user": "yangz",
            },
            1,
        )
        assert queue["status"] == "ok"
        assert [job["job_id"] for job in queue["jobs"]] == ["123"]

        nodes = call_mcp_tool(
            process,
            "remote_node_status",
            {"fixture_stdout": "node01|idle|64|0/0/64|idle\nnode02|alloc|64|64/0/0|busy\n"},
            2,
        )
        assert nodes["status"] == "ok"
        assert nodes["nodes"][0]["node"] == "node01"
        assert nodes["nodes"][0]["state"] == "idle"

        detail = call_mcp_tool(
            process,
            "remote_job_detail",
            {
                "job_ids": ["123"],
                "fixture_stdout": (
                    "JobId=123 JobName=static-h2 UserId=yangz(1000) "
                    "JobState=RUNNING WorkDir=/home/gengzi/yzw/projects/static-h2\n"
                    "   RunTime=00:02:00 NumNodes=1\n"
                ),
            },
            3,
        )
        assert detail["status"] == "ok"
        assert detail["jobs"][0]["JobId"] == "123"
        assert detail["jobs"][0]["JobState"] == "RUNNING"

        tree = call_mcp_tool(
            process,
            "remote_project_tree",
            {
                "backend": "local",
                "project_root": str(tmp_path / "campaign"),
                "max_depth": 2,
                "max_entries": 20,
            },
            4,
        )
        assert tree["status"] == "ok"
        assert any(entry["path"].endswith("static-h2") for entry in tree["entries"])

        progress = call_mcp_tool(
            process,
            "remote_vasp_progress",
            {"backend": "local", "workdirs": [str(workdir)], "lines": 5},
            5,
        )
        assert progress["status"] == "ok"
        assert progress["tasks"][0]["files"]["OUTCAR"]["exists"] is True
        assert "TOTEN" in progress["tasks"][0]["outcar_tail"]

        missing = tmp_path / "campaign" / "missing-task"
        progress = call_mcp_tool(
            process,
            "remote_vasp_progress",
            {"backend": "local", "workdirs": [str(workdir), str(missing)], "lines": 5},
            6,
        )
        assert [task["workdir"] for task in progress["tasks"]] == [str(workdir), str(missing)]
        assert progress["tasks"][1]["status"] == "missing"
        assert progress["tasks"][1]["error"]["failure_class"] == "workdir_missing"
    finally:
        process.kill()


def test_remote_cluster_queue_filters_gaussian_campaign_and_nodes_are_deduped() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        queue = call_mcp_tool(
            process,
            "remote_slurm_queue",
            {
                "fixture_stdout": (
                    "40752|52cores2|ni_zn_alpha|gengzi|RUNNING|00:02|1|cn7|"
                    "/home/gengzi/yzw/gaussian/projects/ni_zn/alpha/attempt_0001/run\n"
                    "40753|64cores|vasp-job|gengzi|RUNNING|00:02|1|cn8|"
                    "/home/gengzi/zzh/3-AgCu/site/static\n"
                    "40754|52cores2|other|gengzi|PENDING|00:00|1|(Priority)|"
                    "/home/gengzi/yzw/gaussian/projects/other\n"
                ),
                "engine": "gaussian",
                "project_filter": "/home/gengzi/yzw/gaussian/projects/ni_zn",
                "job_name_prefix": "ni_zn",
                "user": "gengzi",
            },
            1,
        )

        assert [job["job_id"] for job in queue["jobs"]] == ["40752"]
        assert queue["filters"]["engine"] == "gaussian"
        assert queue["filters"]["job_name_prefix"] == "ni_zn"

        nodes = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn7|idle|52|0/0/52/52|52cores2\n"
                    "cn7|idle|52|0/0/52/52|debug\n"
                    "master|mix|104|1/0/103/104|login\n"
                    "cn10|idle|104|0/0/104/104|104cores\n"
                ),
                "dedupe": True,
                "full_node_only": True,
            },
            2,
        )

        assert [node["node"] for node in nodes["nodes"]] == ["cn7", "cn10"]
        assert nodes["nodes"][0]["partitions"] == ["52cores2", "debug"]
        assert nodes["nodes"][0]["eligible_for_full_node_submit"] is True
        assert nodes["groups"]["52"][0]["node"] == "cn7"
        assert nodes["groups"]["104"][0]["node"] == "cn10"
    finally:
        process.kill()


def test_remote_node_status_marks_slurm_idle_all_cpus_free_as_full_node_eligible() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "cn2|idle|52|0/52/0/52|none\n"
                    "cn7|idle|52|0/52/0/52|none\n"
                    "cn8|idle|64|0/64/0/64|none\n"
                    "cn9|idle|64|0/64/0/64|none\n"
                    "cn10|idle|104|0/104/0/104|none\n"
                    "cn11|alloc|104|104/0/0/104|104cores\n"
                ),
                "nodes": ["cn2", "cn7", "cn8", "cn9", "cn10", "cn11"],
                "dedupe": True,
                "full_node_only": True,
            },
            1,
        )

        assert [node["node"] for node in payload["nodes"]] == [
            "cn2",
            "cn7",
            "cn8",
            "cn9",
            "cn10",
        ]
        assert all(node["eligible_for_full_node_submit"] is True for node in payload["nodes"])
        assert all(node["eligible_reason"] == "idle_all_cpus_free" for node in payload["nodes"])
        assert payload["nodes"][0]["node_class"] == 52
        assert payload["nodes"][0]["eligible_partitions"]
        assert payload["nodes"][0]["eligible_partitions"] != ["none"]
        assert payload["nodes"][-1]["node_class"] == 104
        assert payload["nodes"][-1]["eligible_partitions"] == ["104cores"]
        assert "52" in payload["groups"]
        assert "64" in payload["groups"]
        assert "104" in payload["groups"]
    finally:
        process.kill()


def test_remote_node_status_expands_compressed_sinfo_nodelists_before_filtering() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": "cn[5-6,8-11]|idle|64|0/64/0/64|64cores\n",
                "nodes": ["cn5", "cn6", "cn8", "cn9", "cn10", "cn11"],
                "dedupe": True,
                "full_node_only": True,
            },
            1,
        )

        assert [node["node"] for node in payload["nodes"]] == [
            "cn5",
            "cn6",
            "cn8",
            "cn9",
            "cn10",
            "cn11",
        ]
        assert all(node["eligible_for_full_node_submit"] is True for node in payload["nodes"])
    finally:
        process.kill()


def test_remote_node_status_uses_partition_topology_for_eligible_partitions() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "remote_node_status",
            {
                "fixture_stdout": (
                    "master|idle|52|0/52/0/52|none\n"
                    "cn2|idle|52|0/52/0/52|none\n"
                    "cn7|idle|52|0/52/0/52|none\n"
                ),
                "fixture_partition_stdout": (
                    "PartitionName=52cores1 Nodes=master,cn1 State=UP\n"
                    "PartitionName=52cores2 Nodes=cn[2,7] State=UP\n"
                ),
                "nodes": ["master", "cn2", "cn7"],
                "dedupe": True,
            },
            1,
        )

        by_name = {node["node"]: node for node in payload["nodes"]}
        assert by_name["master"]["eligible_partitions"] == ["52cores1"]
        assert by_name["cn2"]["eligible_partitions"] == ["52cores2"]
        assert by_name["cn7"]["eligible_partitions"] == ["52cores2"]
    finally:
        process.kill()


def test_remote_job_detail_falls_back_to_sacct_and_allows_partial_success() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    commands: list[str] = []

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del arguments, side_effect_level, preserve_stdout
        commands.append(remote_command)
        if "scontrol" in remote_command and "40761" in remote_command:
            return ("", {"status": "failed", "tool_id": tool_id, "stderr": "Invalid job id"})
        if "scontrol" in remote_command:
            return (
                "JobId=40764 JobName=ni_zn JobState=RUNNING WorkDir=/remote/run "
                "StdOut=/remote/run/slurm.out StdErr=/remote/run/slurm.err\n",
                {"status": "completed", "tool_id": tool_id},
            )
        if "sacct" in remote_command:
            return (
                "JobID|JobName|State|ExitCode|NodeList|WorkDir\n"
                "40761|ni_zn_done|COMPLETED|0:0|cn7|/remote/done\n",
                {"status": "completed", "tool_id": tool_id},
            )
        raise AssertionError(remote_command)

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail(
            {"target": "default", "job_ids": ["40761", "40764"], "include_sacct": True}
        )
    finally:
        remote_cluster.remote_text_or_fixture = original

    assert payload["status"] == "partial_ok"
    assert payload["found_job_ids"] == ["40761", "40764"]
    assert payload["missing_job_ids"] == []
    assert payload["failed_by_job"]["40761"]["primary"]["status"] == "failed"
    assert payload["failed_by_job"]["40761"]["fallback"]["status"] == "completed"
    assert any("sacct" in command for command in commands)
    assert not any("SubmitLine" in command for command in commands)
    assert {job["JobId"] for job in payload["jobs"]} == {"40761", "40764"}
    completed = next(job for job in payload["jobs"] if job["JobId"] == "40761")
    assert completed["JobState"] == "COMPLETED"
    assert completed["WorkDir"] == "/remote/done"
    running = next(job for job in payload["jobs"] if job["JobId"] == "40764")
    assert running["stdout_path"] == "/remote/run/slurm.out"
    assert running["stderr_path"] == "/remote/run/slurm.err"


def test_remote_job_detail_reports_missing_jobs_without_batch_failure() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import remote_cluster

    def fake_remote_text_or_fixture(
        arguments: dict[str, Any],
        remote_command: str,
        *,
        tool_id: str,
        side_effect_level: str,
        preserve_stdout: bool = False,
    ) -> tuple[str, dict[str, Any]]:
        del arguments, remote_command, side_effect_level, preserve_stdout
        return ("", {"status": "failed", "tool_id": tool_id, "stderr": "Invalid job id"})

    original = remote_cluster.remote_text_or_fixture
    remote_cluster.remote_text_or_fixture = fake_remote_text_or_fixture
    try:
        payload = remote_cluster.remote_job_detail(
            {"target": "default", "job_ids": ["40948", "40955"], "include_sacct": False}
        )
    finally:
        remote_cluster.remote_text_or_fixture = original

    assert payload["status"] == "partial_ok"
    assert payload["jobs"] == []
    assert payload["found_job_ids"] == []
    assert payload["missing_job_ids"] == ["40948", "40955"]
    assert set(payload["failed_by_job"]) == {"40948", "40955"}
    assert payload["execution"]["status"] == "partial_ok"


def test_remote_vasp_progress_parser_treats_tail_as_opaque_text() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    remote_cluster = importlib.import_module("servers.remote_cluster")

    first = "/remote/task-a"
    second = "/remote/task-b"
    stdout = "\n".join(
        [
            f"__CHEM_TASK__|{first}",
            f"__CHEM_FILE__|{first}/OUTCAR|10",
            "__CHEM_TAIL__|OUTCAR",
            "__CHEM_TASK__|not-a-real-task-boundary",
            "__CHEM_FILE__|also tail text",
            "__CHEM_ENDTAIL__",
            f"__CHEM_TASK__|{second}",
            f"__CHEM_FILE__|{second}/OUTCAR|20",
        ]
    )

    tasks = remote_cluster.ensure_vasp_progress_task_coverage(
        [first, second],
        remote_cluster.parse_remote_vasp_progress(stdout),
    )

    assert [task["workdir"] for task in tasks] == [first, second]
    assert [task["status"] for task in tasks] == ["ok", "ok"]
    assert "__CHEM_TASK__|not-a-real-task-boundary" in tasks[0]["outcar_tail"]
    assert tasks[0]["files"]["OUTCAR"]["size"] == 10
    assert tasks[1]["files"]["OUTCAR"]["size"] == 20


def test_remote_vasp_progress_preserves_full_structured_stdout() -> None:
    workdirs = [f"/remote/task-{index}" for index in range(4)]
    chunks = []
    for index, workdir in enumerate(workdirs):
        chunks.extend(
            [
                f"__CHEM_TASK__|{workdir}",
                f"__CHEM_FILE__|{workdir}/OUTCAR|{index + 1}",
                "__CHEM_TAIL__|OUTCAR",
                "x" * 7000,
                "__CHEM_ENDTAIL__",
            ]
        )
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        progress = call_mcp_tool(
            process,
            "remote_vasp_progress",
            {
                "backend": "remote",
                "target": "default",
                "workdirs": workdirs,
                "fixture_stdout": "\n".join(chunks),
            },
            1,
        )
    finally:
        process.kill()

    assert [task["workdir"] for task in progress["tasks"]] == workdirs
    assert [task["status"] for task in progress["tasks"]] == ["ok", "ok", "ok", "ok"]
    assert progress["tasks"][0]["files"]["OUTCAR"]["size"] == 1


def test_remote_cluster_and_transfer_required_tools_run_locally(tmp_path: Path) -> None:
    input_dir = tmp_path / "input"
    write_minimal_vasp_input_set(input_dir)
    (input_dir / "runbook.md").write_text("task_family: static\n", encoding="utf-8")
    remote_dir = tmp_path / "remote"
    collect_dir = tmp_path / "collected"
    (remote_dir / "logs").mkdir(parents=True)
    (remote_dir / "logs" / "slurm.out").write_text("job done\n", encoding="utf-8")
    for name in ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml"]:
        (remote_dir / name).write_text(f"{name} fixture\n", encoding="utf-8")

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        staged = call_mcp_tool(
            process,
            "remote_stage_vasp_input_bundle",
            {
                "backend": "local",
                "local_bundle_dir": str(input_dir),
                "remote_workdir": str(remote_dir / "stage"),
                "manifest_path": str(tmp_path / "stage_manifest.json"),
            },
            1,
        )
        assert staged["status"] == "ok"
        assert Path(staged["manifest_path"]).exists()
        assert (remote_dir / "stage" / "INCAR").exists()

        smoke = call_mcp_tool(
            process,
            "remote_submit_short_smoke_job",
            {
                "backend": "local",
                "workdir": str(remote_dir),
                "command": "echo smoke",
                "timeout_seconds": 30,
            },
            2,
        )
        assert smoke["status"] == "completed"
        assert "smoke" in smoke["stdout"]

        tailed = call_mcp_tool(
            process,
            "remote_tail_scheduler_logs",
            {"backend": "local", "log_path": str(remote_dir / "logs" / "slurm.out"), "lines": 5},
            3,
        )
        assert tailed["status"] == "ok"
        assert tailed["lines"] == ["job done"]
    finally:
        process.kill()

    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        dry_run = call_mcp_tool(
            process,
            "remote_collect_vasp_artifacts",
            {
                "backend": "remote",
                "target": "default",
                "remote_workdir": "/home/gengzi/yzw/vasp/projects/task",
                "local_dir": str(collect_dir),
                "artifact_names": ["OUTCAR", "OSZICAR"],
                "dry_run": True,
            },
            1,
        )
        assert dry_run["status"] == "dry_run"
        assert dry_run["remote_archive_strategy"] == "mktemp_cleanup"
        assert dry_run["would_cleanup_remote_archive"] is True
        assert dry_run["would_write_workdir_archive"] is False
        assert dry_run["remote_archive_template"].startswith("/tmp/")
        assert (
            "/home/gengzi/yzw/vasp/projects/task/chem_compute_artifacts.tgz"
            not in dry_run["pack_command_preview"]
        )
        assert "list_result" not in dry_run
    finally:
        process.kill()

    process = start_mcp_server("remote-transfer")
    try:
        initialize_mcp(process)
        collected = call_mcp_tool(
            process,
            "remote_collect_vasp_artifacts",
            {
                "backend": "local",
                "remote_workdir": str(remote_dir),
                "local_dir": str(collect_dir),
                "artifact_names": ["OUTCAR", "OSZICAR", "CONTCAR", "vasprun.xml"],
            },
            1,
        )
        assert collected["status"] == "ok"
        assert all(item["exists"] for item in collected["artifacts"])

        hashed = call_mcp_tool(
            process,
            "transfer_collect_task_artifacts_with_hash",
            {
                "backend": "local",
                "source_dir": str(remote_dir),
                "local_dir": str(tmp_path / "hashed"),
                "artifact_names": ["OUTCAR", "OSZICAR"],
                "manifest_path": str(tmp_path / "artifact_manifest.json"),
            },
            2,
        )
        assert hashed["status"] == "ok"
        assert Path(hashed["manifest_path"]).exists()
        assert len(hashed["artifacts"]) == 2
        assert all(len(item["sha256"]) == 64 for item in hashed["artifacts"])
    finally:
        process.kill()


def test_remote_transfer_gaussian_collects_nested_attempt_outputs_and_stages_prepared_inputs(
    tmp_path: Path,
) -> None:
    campaign = tmp_path / "gaussian_campaign" / "ni_zn_task"
    nested = campaign / "attempt_0001" / "node_resume_20260630" / "input"
    nested.mkdir(parents=True)
    for name, text in {
        "ni_zn_task.log": "Normal termination of Gaussian 16\n",
        "ni_zn_task.out": "stdout\n",
        "ni_zn_task.err": "",
        "ni_zn_task.chk": "checkpoint bytes\n",
    }.items():
        (nested / name).write_text(text, encoding="utf-8")
    local_dir = tmp_path / "collected" / "deep" / "outputs"

    bundle = tmp_path / "bundle"
    prepared = bundle / "prepared_inputs"
    prepared.mkdir(parents=True)
    (prepared / "ni_zn_task.gjf").write_text(
        "#p b3lyp/6-31g(d) sp\n\nni zn\n\n0 1\nH 0 0 0\n\n",
        encoding="utf-8",
    )
    (bundle / "review.json").write_text("{}", encoding="utf-8")
    staged_dir = tmp_path / "staged" / "attempt_0001" / "run"

    process = start_mcp_server("remote-transfer")
    try:
        initialize_mcp(process)
        collected = call_mcp_tool(
            process,
            "remote_collect_gaussian_outputs",
            {
                "backend": "local",
                "remote_workdir": str(campaign),
                "local_dir": str(local_dir),
                "recursive": True,
            },
            1,
        )
        assert collected["status"] == "ok"
        assert local_dir.exists()
        assert {item["role"] for item in collected["artifacts"]} >= {
            "log",
            "stdout",
            "stderr",
            "checkpoint",
        }
        assert any(
            item["relative_source"].endswith("input/ni_zn_task.log")
            for item in collected["artifacts"]
        )
        manifest = json.loads(Path(collected["manifest_path"]).read_text(encoding="utf-8"))
        assert all(len(item["sha256"]) == 64 for item in manifest["artifacts"] if item["exists"])

        staged = call_mcp_tool(
            process,
            "remote_stage_gaussian_bundle",
            {
                "backend": "local",
                "local_bundle_dir": str(bundle),
                "remote_workdir": str(staged_dir),
                "manifest_path": str(tmp_path / "gaussian_stage_manifest.json"),
                "recursive": True,
            },
            2,
        )
        assert staged["status"] == "ok"
        assert (staged_dir / "prepared_inputs" / "ni_zn_task.gjf").exists()
        assert any(
            file["relative_path"] == "prepared_inputs/ni_zn_task.gjf" for file in staged["files"]
        )
    finally:
        process.kill()


def test_remote_collect_gaussian_outputs_expands_default_remote_globs(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import tarfile

    import chem_mcp_server

    remote_workdir = "/home/gengzi/yzw/gaussian/task"
    remote_artifacts = tmp_path / "remote_artifacts"
    remote_artifacts.mkdir()
    for name, text in {
        "job.log": "Normal termination of Gaussian 16\n",
        "job.chk": "checkpoint\n",
        "gaussian.40900.out": "",
        "gaussian.40900.err": "",
    }.items():
        (remote_artifacts / name).write_text(text, encoding="utf-8")
    list_commands: list[str] = []

    def fake_resolve_remote_shell_path(
        target: str | None, path: str, *, timeout_seconds: int
    ) -> dict[str, Any]:
        return {"status": "completed", "path": remote_workdir}

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        command = str(kwargs["remote_command"])
        list_commands.append(command)
        if "for p in " in command and "$pattern" not in command:
            stdout = ""
        else:
            stdout = "job.log\njob.chk\ngaussian.40900.out\ngaussian.40900.err\n"
        return {
            "status": "completed",
            "stdout": stdout,
            "stderr": "",
            "exit_code": 0,
            "tool_id": kwargs["tool_id"],
            "command_preview": kwargs["remote_command"],
        }

    def fake_remote_pack(arguments: dict[str, Any]) -> dict[str, Any]:
        return {"status": "ok", "paths": arguments["paths"]}

    def fake_remote_transfer_get(arguments: dict[str, Any]) -> dict[str, Any]:
        archive = Path(str(arguments["local_path"]))
        archive.parent.mkdir(parents=True, exist_ok=True)
        with tarfile.open(archive, "w:gz") as handle:
            for path in sorted(remote_artifacts.iterdir()):
                handle.add(path, arcname=path.name)
        return {"status": "completed", "local_path": str(archive)}

    monkeypatch.setattr(
        chem_mcp_server, "resolve_remote_shell_path", fake_resolve_remote_shell_path
    )
    monkeypatch.setattr(chem_mcp_server, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(chem_mcp_server, "remote_pack", fake_remote_pack)
    monkeypatch.setattr(chem_mcp_server, "remote_transfer_get", fake_remote_transfer_get)

    payload = chem_mcp_server.remote_collect_gaussian_outputs(
        {
            "target": "default",
            "remote_workdir": remote_workdir,
            "local_dir": str(tmp_path / "collected"),
            "recursive": False,
        }
    )

    assert payload["status"] == "ok"
    assert {artifact["name"] for artifact in payload["artifacts"]} >= {
        "job.log",
        "job.chk",
        "gaussian.40900.out",
        "gaussian.40900.err",
    }
    assert "for p in '*.log'" not in list_commands[0]


def test_remote_transfer_get_can_create_local_parent_directory(
    monkeypatch: Any, tmp_path: Path
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_server

    calls: list[dict[str, Any]] = []

    def fake_run_process(**kwargs: Any) -> dict[str, Any]:
        calls.append(kwargs)
        local_path = Path(kwargs["command"][-1])
        local_path.parent.mkdir(parents=True, exist_ok=True)
        local_path.write_text("downloaded\n", encoding="utf-8")
        return {
            "status": "completed",
            "stdout": "",
            "stderr": "",
            "exit_code": 0,
            "command_preview": kwargs["command"],
        }

    monkeypatch.setattr(chem_mcp_server, "run_process", fake_run_process)
    target = tmp_path / "missing" / "parents" / "artifact.log"

    payload = chem_mcp_server.remote_transfer_get(
        {
            "target": "default",
            "remote_path": "/remote/artifact.log",
            "local_path": str(target),
            "create_parents": True,
        }
    )

    assert payload["status"] == "completed"
    assert target.exists()
    assert calls[0]["command"][-1] == str(target)


def test_vaspkit_vtst_mcp_returns_profile_without_running_tools() -> None:
    process = start_mcp_server("vaspkit-vtst")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vaspkit_vtst_profile", "arguments": {}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "ok"
        assert payload["remote"]["vaspkit_seen"] is True
        assert "vtstscripts/1029" in payload["remote"]["module_hints"]
        assert "not VASP completion" in payload["boundary"]
    finally:
        process.kill()


def test_vaspkit_vtst_required_postprocess_tools_parse_fixtures(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "DOSCAR").write_text(
        "\n".join(["h"] * 5 + ["10 -10 3 5.5 1", "-1 0.1", "0 0.2", "1 0.3"]), encoding="utf-8"
    )
    (tmp_path / "EIGENVAL").write_text(
        "\n".join(["h"] * 5 + ["2 1 2", "0 0 0 1", "1 4.0 1.0", "2 6.0 0.0"]), encoding="utf-8"
    )
    for image, energy, force in [("00", 0.0, 0.01), ("01", 0.4, 0.03), ("02", 0.1, 0.02)]:
        image_dir = tmp_path / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (image_dir / "OSZICAR").write_text(
            f" 1 F= {energy:.6E} E0= {energy:.6E} d E =-.1E-04\n", encoding="utf-8"
        )
        (image_dir / "OUTCAR").write_text(f" 0 0 0 0 0 {force}\n", encoding="utf-8")
    (tmp_path / "neb.dat").write_text("0 0.0\n1 0.4\n2 0.1\n", encoding="utf-8")
    process = start_mcp_server("vaspkit-vtst")
    try:
        initialize_mcp(process)
        kpoints = call_mcp_tool(
            process,
            "vaspkit_generate_kpoints",
            {"workdir": str(tmp_path), "mode": "slab-2d", "mesh": [3, 3, 5], "write": True},
            1,
        )
        assert kpoints["status"] == "ok"
        assert "3 3 1" in (tmp_path / "KPOINTS").read_text(encoding="utf-8")

        dos = call_mcp_tool(process, "vaspkit_dos_postprocess", {"workdir": str(tmp_path)}, 2)
        band = call_mcp_tool(process, "vaspkit_band_postprocess", {"workdir": str(tmp_path)}, 3)
        neb = call_mcp_tool(process, "vaspkit_neb_postprocess", {"workdir": str(tmp_path)}, 4)
        neb_check = call_mcp_tool(process, "vtst_neb_check", {"workdir": str(tmp_path)}, 5)
        neb_summary = call_mcp_tool(process, "vtst_neb_summarize", {"workdir": str(tmp_path)}, 6)
        assert dos["status"] == "ok"
        assert band["status"] == "ok"
        assert neb["barrier"] == 0.4
        assert neb_check["status"] == "ok"
        assert neb_summary["barrier"] == 0.4
    finally:
        process.kill()
