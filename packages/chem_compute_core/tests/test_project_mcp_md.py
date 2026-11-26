from __future__ import annotations

from pathlib import Path

from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server


def md_analysis_refs(ref: str = "fixture") -> dict[str, str]:
    return {
        "topology_ref": f"topology:{ref}",
        "force_field_ref": f"force-field:{ref}",
        "method_profile_ref": f"method-profile:{ref}",
        "sampling_ref": f"sampling:{ref}",
    }


def test_md_analysis_tools_allow_daily_statistics_without_research_refs(
    tmp_path: Path,
) -> None:
    table = tmp_path / "energy.dat"
    table.write_text("step potential\n0 -1.0\n1 -1.1\n", encoding="utf-8")
    process = start_mcp_server("md-analysis")
    try:
        initialize_mcp(process)
        energy = call_mcp_tool(
            process,
            "md_analysis_energy_table",
            {"path": str(table), "column": "potential"},
            1,
        )
        rdf = call_mcp_tool(
            process,
            "md_analysis_rdf_from_distances",
            {"distances": [1.0, 1.2, 2.0], "bin_width": 0.5, "r_max": 3.0},
            2,
        )
        diffusion = call_mcp_tool(
            process,
            "md_analysis_diffusion_from_msd",
            {
                "time": [0, 1, 2],
                "msd": [0, 2, 4],
                "dimensions": 3,
                "time_unit": "ps",
                "msd_unit": "nm^2",
                "fit_start": 0,
                "fit_end": 2,
            },
            3,
        )
    finally:
        process.kill()

    for payload in [energy, rdf, diffusion]:
        assert payload["status"] == "ok"
        assert payload["readiness"]["references_validated"] is False
        assert {
            "topology_ref",
            "force_field_ref",
            "method_profile_ref",
            "sampling_ref",
        }.issubset(set(payload["readiness"]["missing_refs"]))
        assert payload["can_promote_to_success"] is False
        assert payload["can_promote_to_claim_evidence"] is False
        assert payload["publication_ready"] is False


def test_md_analysis_tools_expose_final_mcp_boundary_fields(tmp_path: Path) -> None:
    table = tmp_path / "energy.dat"
    table.write_text("step potential\n0 -1.0\n1 -1.1\n", encoding="utf-8")
    process = start_mcp_server("md-analysis")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "md_analysis_energy_table",
            {"path": str(table), "column": "potential", **md_analysis_refs("energy")},
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["readiness"]["status"] == "PASS"
    assert payload["evidence_ceiling"] == "developer_tool_md_analysis_only"
    assert payload["can_promote_to_success"] is False
    assert payload["can_promote_to_claim_evidence"] is False
    assert payload["publication_ready"] is False


def test_md_engine_probe_tools_expose_non_promotable_boundary_fields() -> None:
    process = start_mcp_server("md-engine")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(process, "md_engine_profile", {}, 1)
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["evidence_ceiling"] == "developer_tool_md_engine_probe_only"
    assert payload["can_promote_to_success"] is False
    assert payload["can_promote_to_claim_evidence"] is False
    assert payload["publication_ready"] is False


def test_md_system_preflight_blocks_missing_system_topology_force_field_box_refs() -> None:
    process = start_mcp_server("md-engine")
    try:
        initialize_mcp(process)
        missing = call_mcp_tool(process, "md_system_preflight", {}, 1)
        passing = call_mcp_tool(
            process,
            "md_system_preflight",
            {
                "system_asset_ref": "md-system:nacl-water",
                "topology_ref": "topology:nacl-water",
                "coordinate_ref": "coordinates:nacl-water",
                "force_field_ref": "force-field:opls-aa",
                "box_ref": "box:periodic",
                "backend_profile_ref": "md-backend:gromacs",
            },
            2,
        )
    finally:
        process.kill()

    assert missing["status"] == "BLOCK"
    assert "md_system_readiness_refs_missing" in missing["blockers"]
    assert {
        "system_asset_ref",
        "topology_ref",
        "coordinate_ref",
        "force_field_ref",
        "box_ref",
        "backend_profile_ref",
    }.issubset(set(missing["missing_refs"]))
    assert missing["can_promote_to_success"] is False
    assert missing["can_promote_to_claim_evidence"] is False
    assert missing["publication_ready"] is False

    assert passing["status"] == "PASS"
    assert passing["references_declared"] is True
    assert passing["references_validated"] is False
    assert passing["runnable_system_verified"] is False
    assert passing["trajectory_readiness"]["status"] == "BLOCK"
    assert "trajectory_not_produced" in passing["trajectory_readiness"]["blockers"]
    assert passing["evidence_ceiling"] == "developer_tool_md_system_readiness_only"
