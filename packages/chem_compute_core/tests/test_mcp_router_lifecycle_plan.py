from __future__ import annotations

from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, mcp_request, start_mcp_server


def test_compute_router_real_run_plan_lists_required_vasp_sequence() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        listed = mcp_request(
            process,
            {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
        )
        names = {tool["name"] for tool in listed["result"]["tools"]}
        assert "chem_compute_real_run_plan" in names
        assert "chem_compute_real_run_preflight" in names
        assert "chem_compute_real_run_submit" in names
        assert "chem_compute_real_run_status" in names
        assert "chem_compute_real_run_preview" in names
        assert "chem_compute_real_run_collect" in names
        assert "chem_compute_real_run_parse" in names
        assert "chem_compute_real_run_qualify" in names
        assert "chem_compute_real_run_record" in names
        assert "chem_compute_real_run_cancel" in names
        assert "chem_compute_project_prepare" in names
        assert "chem_compute_project_status" in names
        assert "chem_compute_project_submit" in names
        assert "chem_compute_project_collect" in names
        assert "chem_compute_project_analyze" in names
        listed_by_name = {tool["name"]: tool for tool in listed["result"]["tools"]}
        for facade_name in (
            "chem_compute_project_prepare",
            "chem_compute_project_status",
            "chem_compute_project_submit",
            "chem_compute_project_collect",
            "chem_compute_project_analyze",
        ):
            output_schema = listed_by_name[facade_name]["outputSchema"]
            assert output_schema["properties"]["execute_requested"] == {"type": "boolean"}
            full_schema = (
                output_schema["anyOf"][0]
                if facade_name == "chem_compute_project_submit"
                else output_schema
            )
            assert "execute_requested" in full_schema["required"]
            assert output_schema["additionalProperties"] is True
        analyze_schema = listed_by_name["chem_compute_project_analyze"]["inputSchema"]
        assert analyze_schema["properties"]["analysis_kind"]["enum"] == [
            "energy",
            "msd",
            "rdf",
            "log",
            "output",
            "convergence",
            "dos",
            "neb",
            "band",
            "band_gap",
        ]
        assert "analysis_kind" not in analyze_schema["required"]

        payload = call_mcp_tool(
            process,
            "chem_compute_real_run_plan",
            {"engine": "vasp", "task_family": "neb", "execution_mode": "controlled"},
            2,
        )

        assert payload["status"] == "ok"
        assert payload["engine"] == "vasp"
        assert payload["task_family"] == "neb"
        step_names = [step["step"] for step in payload["steps"]]
        assert step_names[:5] == [
            "decision_source",
            "structure_package",
            "input_bundle",
            "parameter_reasons",
            "authorization",
        ]
        assert "submit" in step_names
        assert "result_qualification" in step_names
        assert "execution_record" in step_names
        assert "cancel_if_needed" in step_names
        assert payload["side_effects_executed"] is False
        assert payload["can_promote_to_success"] is False
        assert payload["publication_ready"] is False
    finally:
        process.kill()


def test_compute_router_real_run_plan_lists_required_gaussian_sequence() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_real_run_plan",
            {"engine": "gaussian", "task_family": "opt_freq", "execution_mode": "controlled"},
            1,
        )

        assert payload["status"] == "ok"
        assert payload["engine"] == "gaussian"
        step_names = [step["step"] for step in payload["steps"]]
        assert step_names[:4] == [
            "molecule_readiness",
            "route_and_parameter_reasons",
            "authorization",
            "remote_environment",
        ]
        assert "submit" in step_names
        assert "parse" in step_names
        assert "result_qualification" in step_names
        assert "execution_record" in step_names
        assert step_names.index("parse") < step_names.index("result_qualification")
        assert step_names.index("result_qualification") < step_names.index("execution_record")
        assert "cancel_if_needed" in step_names
        assert payload["side_effects_executed"] is False
        assert payload["scheduler_completed_is_scientific_success"] is False
    finally:
        process.kill()
