from __future__ import annotations

import importlib
import sys
from pathlib import Path


def _vasp_module():
    tools_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    if str(tools_root) not in sys.path:
        sys.path.insert(0, str(tools_root))
    return importlib.import_module("servers.vasp")


def test_existing_chem_vasp_server_publishes_local_modeling_tools() -> None:
    vasp = _vasp_module()
    tools = {tool.name: tool for tool in vasp.tools()}
    expected = {
        "vasp_modeling_profile",
        "vasp_modeling_slab_candidates",
        "vasp_modeling_adsorption_sites",
        "vasp_modeling_adsorbate_candidates",
        "vasp_modeling_supercell",
        "vasp_modeling_defect_candidates",
        "vasp_modeling_neb_interpolate",
        "vasp_modeling_geometry_preoptimize",
        "vasp_modeling_neb_optimize",
        "vasp_modeling_phonon_displacements",
        "vasp_modeling_phonon_analyze",
        "vasp_modeling_elastic_strains",
        "vasp_modeling_elastic_analyze",
        "vasp_modeling_defect_formation_energy",
        "vasp_modeling_pyxtal_candidates",
        "vasp_modeling_genetic_search",
        "vasp_modeling_preoptimize_candidates",
        "vasp_modeling_rank_candidates",
        "vasp_modeling_reevaluation_render",
    }
    assert expected <= set(tools)


def test_modeling_tools_use_the_existing_authority_schema() -> None:
    _vasp_module()
    import chem_mcp_server
    from execution_authority import execution_authority_required

    tools = chem_mcp_server.build_tools("vasp")
    for name, tool in tools.items():
        if not name.startswith("vasp_modeling_") or name == "vasp_modeling_profile":
            continue
        assert execution_authority_required(server="vasp", tool=name)
        schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool)
        assert "decision_context" in schema["required"]
        assert (
            "research_decision_package_ref" in schema["properties"]["decision_context"]["required"]
        )
