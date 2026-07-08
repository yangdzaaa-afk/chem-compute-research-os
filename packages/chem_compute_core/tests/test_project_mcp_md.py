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


def test_md_analysis_tools_block_missing_topology_force_field_profile_sampling_refs(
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
            {"time": [0, 1, 2], "msd": [0, 2, 4], "dimensions": 3},
            3,
        )
    finally:
        process.kill()

    for payload in [energy, rdf, diffusion]:
        assert payload["status"] == "BLOCK"
        assert "md_analysis_readiness_refs_missing" in payload["blockers"]
        assert {
            "topology_ref",
            "force_field_ref",
            "method_profile_ref",
            "sampling_ref",
        }.issubset(set(payload["missing_refs"]))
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
