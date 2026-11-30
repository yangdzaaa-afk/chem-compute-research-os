from __future__ import annotations

import base64
import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module
from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
    write_minimal_design_kb_db,
)


def test_compute_router_discovers_facade_and_reuses_phase_schema(tmp_path: Path) -> None:
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_TOOL_PROFILE": "daily",
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        registered = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )["result"]["tools"]
        specs = {item["name"]: item for item in registered}
        assert list(specs) == sorted(specs)

        facade = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            {"server": "chem-compute", "tool": "chem_compute_project_prepare", "detail": "full"},
            3,
        )
        assert facade["status"] == "ok"
        assert facade["server"] == "compute"
        assert facade["call_with"] == "direct"
        assert (
            facade["tools"][0]["inputSchema"]
            == specs["chem_compute_project_prepare"]["inputSchema"]
        )
        assert facade["available_tool_count"] == len(specs)

        for request_id, alias in enumerate(("chem_compute", "chem_compute_mcp"), start=8):
            alias_result = call_mcp_tool(
                process,
                "chem_compute_list_tools",
                {
                    "server": alias,
                    "tool": "chem_compute_project_prepare",
                    "detail": "full",
                    "if_schema_version": facade["schema_version"],
                },
                request_id,
            )
            assert alias_result["status"] == "ok"
            assert alias_result["server"] == "compute"
            assert alias_result["requested_server"] == alias.replace("_", "-")
            assert alias_result["server_alias_used"] == alias_result["requested_server"]
            assert alias_result["not_modified"] is True

        args = {"server": "vasp", "stage": "prepare"}
        phase_index = call_mcp_tool(process, "chem_compute_list_tools", args, 4)
        names = [item["name"] for item in phase_index["tools"]]
        assert phase_index["detail"] == "index"
        assert phase_index["call_with"] == "chem_compute_call_tool"
        assert names == sorted(names)
        assert "vasp_input_bundle_compile" in names
        assert "vasp_parse_outcar_summary" not in names
        assert all(set(item) == {"name", "description"} for item in phase_index["tools"])
        summary = call_mcp_tool(
            process, "chem_compute_list_tools", {"server": "vasp", "detail": "summary"}, 5
        )
        assert len(json.dumps(phase_index)) < len(json.dumps(summary)) / 8

        unchanged = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            args | {"if_schema_version": phase_index["schema_version"]},
            6,
        )
        assert unchanged["not_modified"] is True
        assert unchanged["tools"] == []
        assert unchanged["schema_version"] == phase_index["schema_version"]
        controlled = call_mcp_tool(
            process,
            "chem_compute_list_tools",
            args
            | {"if_schema_version": phase_index["schema_version"], "execution_mode": "controlled"},
            7,
        )
        assert controlled["not_modified"] is False
        assert controlled["schema_version"] != phase_index["schema_version"]
        assert controlled["execution_mode"] == "controlled"
    finally:
        process.kill()
        process.wait()


def test_vasp_potcar_generation_accepts_project_lease_binding_fields() -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "generate_potcar_default",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "remote_root": "/home/gengzi/yzw/vasp",
                "workdir": "/home/gengzi/yzw/vasp/codex_remote_command_tests/schema-smoke",
                "write": False,
                "project_root": "/tmp/chem-compute-schema-smoke",
                "project_lease_path": "/tmp/chem-compute-schema-smoke/lease.yaml",
                "lease_id": "lease.schema-smoke",
                "project_operation": "prepare",
                "resources": {"nodes": 1, "ntasks": 1, "walltime": "00:01:00"},
            },
        )
        assert payload["status"] == "preview", payload
    finally:
        process.kill()
        process.wait()


def test_daily_mcp_catalog_exposes_historical_job_recovery(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_TOOL_PROFILE": "daily",
            "CHEM_COMPUTE_PROJECT_ROOT": str(project_root),
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(tmp_path / "evidence"),
        },
    )
    try:
        initialize_mcp(process)
        registered = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )["result"]["tools"]
        expected = {
            "chem_compute_project_adopt",
            "chem_compute_project_recover",
            "chem_compute_project_reconcile",
        }
        assert expected <= {tool["name"] for tool in registered}

        index = call_mcp_tool(
            process, "chem_compute_list_tools", {"server": "chem-compute", "stage": "monitor"}, 3
        )
        assert index["call_with"] == "direct"
        assert expected <= {row["name"] for row in index["tools"]}

        prepare_index = call_mcp_tool(
            process, "chem_compute_list_tools", {"server": "chem-compute", "stage": "prepare"}, 4
        )
        assert "chem_compute_project_recover" in {row["name"] for row in prepare_index["tools"]}

        arguments = {
            "project_root": str(project_root),
            "task_id": "historical",
            "job_id": "123",
            "target": "fixture-cluster",
            "remote_root": "/fixture/project",
            "remote_workdir": "/fixture/project/historical",
        }
        reconcile = call_mcp_tool(process, "chem_compute_project_reconcile", arguments, 5)
        assert reconcile["blockers"] == ["task_record_missing"]
        assert reconcile["resume_tool"] == "chem_compute_project_reconcile"
        next_action = reconcile["next_action"]
        assert next_action["tool"] == "chem_compute_project_adopt"
        adopt = call_mcp_tool(
            process, next_action["tool"], {**next_action["arguments"], "execute": False}, 6
        )
        assert adopt["status"] == "planned"
        assert "--jobs=123" in adopt["remote_command"]
    finally:
        process.kill()
        process.wait()


def test_daily_mcp_catalog_indexes_existing_gromacs_operations(tmp_path: Path) -> None:
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_TOOL_PROFILE": "daily",
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        for request_id, stage in enumerate(("prepare", "submit", "monitor", "collect", "analyze"), 2):
            index = call_mcp_tool(
                process,
                "chem_compute_list_tools",
                {"server": "md-engine", "stage": stage},
                request_id,
            )
            assert index["detail"] == "index"
            assert index["call_with"] == "chem_compute_call_tool"
            assert "md_engine_gromacs_run" in {row["name"] for row in index["tools"]}

        index = call_mcp_tool(
            process, "chem_compute_list_tools", {"server": "md-analysis", "stage": "analyze"}, 7
        )
        assert {row["name"] for row in index["tools"]} == {
            "md_analysis_diffusion_from_msd",
            "md_analysis_energy_table",
            "md_analysis_rdf_from_distances",
        }
    finally:
        process.kill()
        process.wait()


def test_compute_discovery_refresh_invalidates_cached_tool_schema(monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "mcp"))
    from tools.mcp import chem_mcp_server as server

    properties = {"first": {"type": "string"}}
    calls = []

    def build_tools(name):
        calls.append(name)
        spec = server.ToolSpec(
            name="fixture_tool",
            description="Fixture tool",
            input_schema=server.object_schema(properties),
            handler=lambda arguments: arguments,
        )
        return {spec.name: spec}

    monkeypatch.setattr(load_mcp_module('mcp_router_catalog'), "build_tools", build_tools)
    args = {"server": "vasp", "tool": "fixture_tool", "detail": "full", "refresh": True}
    first = server.chem_compute_list_tools(args)
    version = first["schema_version"]
    first["tools"][0]["inputSchema"]["properties"].clear()
    cached = server.chem_compute_list_tools(args | {"refresh": False})
    assert cached["tools"][0]["inputSchema"]["properties"] == {"first": {"type": "string"}}
    hit = server.chem_compute_list_tools(args | {"refresh": False, "if_schema_version": version})
    assert hit["not_modified"] is True
    assert calls == ["vasp"]

    properties["second"] = {"type": "integer"}
    refreshed = server.chem_compute_list_tools(args | {"if_schema_version": version})
    assert refreshed["not_modified"] is False
    assert refreshed["schema_version"] != version
    assert "second" in refreshed["tools"][0]["inputSchema"]["properties"]
    assert calls == ["vasp", "vasp"]
    load_mcp_module('mcp_discovery')._mcp_discovery_view.cache_clear()


def test_mcp_rich_success_result_delivers_image_pixels_outside_structured_content(
    monkeypatch,
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "mcp"))
    from tools.mcp.chem_mcp_server import mcp_success_call_result

    result = mcp_success_call_result(
        {
            "status": "prepared_for_codex_review",
            "review_packet_sha256": "a" * 64,
            "__mcp_content__": [
                {"type": "text", "text": "backend=ovito-tachyon view=TOP"},
                {
                    "type": "image",
                    "data": base64.b64encode(b"\x89PNG\r\n\x1a\nfixture").decode("ascii"),
                    "mimeType": "image/png",
                    "_meta": {"backend_id": "ovito-tachyon", "view_id": "TOP"},
                },
            ],
        }
    )

    assert result.isError is False
    assert result.structuredContent == {
        "status": "prepared_for_codex_review",
        "review_packet_sha256": "a" * 64,
    }
    assert [item.type for item in result.content] == ["text", "text", "image"]
    assert result.content[1].text == "backend=ovito-tachyon view=TOP"
    assert result.content[2].mimeType == "image/png"
    assert result.content[2].data
    assert "__mcp_content__" not in result.content[0].text


def test_mcp_router_promotes_nested_domain_tool_images(monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "mcp"))
    from tools.mcp.chem_mcp_server import mcp_success_call_result

    result = mcp_success_call_result(
        {
            "contract_version": "chem.mcp.invocation.v1",
            "status": "ok",
            "result": {
                "status": "prepared_for_codex_review",
                "__mcp_content__": [
                    {
                        "type": "image",
                        "data": base64.b64encode(b"\x89PNG\r\n\x1a\nrouter-fixture").decode(
                            "ascii"
                        ),
                        "mimeType": "image/png",
                    }
                ],
            },
        }
    )

    assert [item.type for item in result.content] == ["text", "image"]
    assert "__mcp_content__" not in result.structuredContent["result"]
    assert "router-fixture" not in result.content[0].text


def test_compute_mcp_preloads_structure_review_before_event_loop(monkeypatch) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "mcp"))
    from tools.mcp import chem_mcp_server

    events: list[tuple[str, str]] = []
    monkeypatch.setattr(
        chem_mcp_server,
        "_preload_configured_structure_review_runtime",
        lambda server: events.append(("preload", server)),
        raising=False,
    )
    monkeypatch.setattr(
        chem_mcp_server.anyio,
        "run",
        lambda _entrypoint, server: events.append(("event_loop", server)),
    )

    assert chem_mcp_server.main(["--server", "compute"]) == 0
    assert events == [("preload", "compute"), ("event_loop", "compute")]


def test_compute_mcp_preloads_pymatgen_when_structure_review_is_configured(
    tmp_path: Path,
    monkeypatch,
) -> None:
    monkeypatch.syspath_prepend(str(ROOT / "tools" / "mcp"))
    from tools.mcp import chem_mcp_server

    installation_root = tmp_path / "independent-mcp"
    config_path = installation_root / "config" / "structure-review-runtime.json"
    config_path.parent.mkdir(parents=True)
    config_path.write_text("{}\n", encoding="utf-8")
    imported: list[str] = []
    monkeypatch.setenv("CHEM_COMPUTE_INSTALL_ROOT", str(installation_root))
    monkeypatch.setattr(
        chem_mcp_server.importlib,
        "import_module",
        lambda module_name: imported.append(module_name),
    )

    chem_mcp_server._preload_configured_structure_review_runtime("compute")

    assert imported == ["pymatgen.io.vasp"]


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


def test_direct_controlled_local_runtime_requires_router_authority() -> None:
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
                        "execution_mode": "controlled",
                    },
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])

        assert payload["status"] == "error"
        assert payload["handler_executed"] is False
        assert payload["error"]["code"] == "schema_validation_failed"
    finally:
        process.kill()


@pytest.mark.parametrize("root_exists", [False, True])
def test_legacy_reuse_mcp_lists_configured_roots(tmp_path: Path, root_exists: bool) -> None:
    legacy_root = tmp_path / "legacy-reference"
    if root_exists:
        legacy_root.mkdir()
    process = start_mcp_server(
        "legacy-reuse", env_overrides={"CHEM_COMPUTE_LEGACY_ROOT": str(legacy_root)}
    )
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
        assert {"path": str(legacy_root), "exists": root_exists} in payload["roots"]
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


def test_remote_generic_execution_tool_specs_expose_file_ticket_scope() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        )
        tools = {tool["name"]: tool for tool in response["result"]["tools"]}

        for name in ["remote_submit_short_smoke_job"]:
            schema = tools[name]["inputSchema"]
            assert schema["type"] == "object"
            assert schema["additionalProperties"] is False
            assert "x-chem-compute-inputSchema" not in schema
            assert tools[name]["examples"]
            assert "defaults" in tools[name]
            assert tools[name]["_meta"]["chem.compute/canonicalName"] == name
            properties = schema["properties"]
            assert {
                "resources",
                "authorization_ticket",
                "authorization_ticket_path",
            }.issubset(properties)
        run_command_schema = tools["remote_run_command"]["inputSchema"]
        assert "workdir" in run_command_schema["properties"]
        assert "workdir" not in run_command_schema["required"]
        assert not {
            "resources",
            "authorization_ticket",
            "authorization_ticket_path",
            "expected_outputs",
        }.intersection(run_command_schema["properties"])
    finally:
        process.kill()


def test_direct_mcp_schema_errors_are_structured_tool_results() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "remote_run_command", "arguments": {}},
            },
        )

        assert "error" not in response
        result = response["result"]
        assert result["isError"] is True
        payload = result["structuredContent"]
        assert payload["contract_version"] == "chem.mcp.invocation.v1"
        assert payload["status"] == "error"
        assert payload["requested_tool"] == "remote_run_command"
        assert payload["canonical_tool"] == "remote_run_command"
        assert payload["handler_executed"] is False
        assert payload["error"]["contract_version"] == "chem.mcp.error.v1"
        assert payload["error"]["code"] == "schema_validation_failed"
        assert "executable" in payload["error"]["expected_fields"]
        assert json.loads(result["content"][0]["text"]) == payload
    finally:
        process.kill()


def test_direct_mcp_unknown_tool_is_not_a_json_rpc_error() -> None:
    process = start_mcp_server("remote-cluster")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 4,
                "method": "tools/call",
                "params": {"name": "remote_missing_tool", "arguments": {}},
            },
        )

        assert "error" not in response
        result = response["result"]
        assert result["isError"] is True
        payload = result["structuredContent"]
        assert payload["status"] == "error"
        assert payload["error"]["code"] == "unknown_tool"
        assert payload["handler_executed"] is False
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
            "vasp_neb_qualify_barrier",
            "vasp_neb_qualify_project",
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
            "vasp_parse_dos",
            "vasp_parse_aimd",
            "vasp_parse_phonon",
            "vasp_parse_elastic_eos",
            "vasp_validate_incar_profile",
            "vasp_recovery_advice",
            "vasp_task_family_matrix",
            "vasp_input_bundle_compile",
            "vasp_materialize_input_bundle",
            "vasp_kpoints_plan",
            "vasp_potcar_verify_order",
            "vasp_acceptance_by_family",
            "vasp_real_adsorption_qualify",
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
            "structure_provider_catalog",
            "structure_resolve_source_record",
            "structure_prepare_canonical_package",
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
            "structure_review_vasp",
            "structure_review_prepare_vasp",
            "structure_review_finalize_vasp",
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
