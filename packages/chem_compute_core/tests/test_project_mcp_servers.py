from __future__ import annotations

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
            "remote_tail_file",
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
        },
        "vaspkit-vtst": {
            "vaspkit_vtst_profile",
            "vaspkit_run_task",
            "vaspkit_run_command",
            "vtst_run_script",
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
