from __future__ import annotations

import importlib
import sys
from pathlib import Path

from chem_compute_core.contracts import (
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)


def _binding(kind: str, ref: str, payload: dict[str, object]) -> ScientificDecisionBinding:
    return ScientificDecisionBinding(
        decision_kind=kind,
        decision_ref=ref,
        version=1,
        content_sha256=scientific_decision_content_sha256(kind, ref, 1, payload),
        payload=payload,
    )


def _bound_context() -> ScientificDecisionContext:
    workflow = "workflow-1"
    method = _binding(
        "method_decision",
        "method-1",
        {
            "method_decision_id": "method-1",
            "selected_workflow_ref": workflow,
            "method_profile_ref": "pbe",
        },
    )
    modeling = _binding(
        "modeling_decision",
        "modeling-1",
        {"modeling_decision_id": "modeling-1", "selected_workflow_ref": workflow},
    )
    parameter = _binding(
        "parameter_decision_set",
        "parameter-1",
        {
            "parameter_decision_set_id": "parameter-1",
            "selected_workflow_ref": workflow,
            "domain": "structure",
            "parameter_values": {"surface_model": "candidate"},
        },
    )
    research = _binding(
        "research_decision_package",
        "rdp-1",
        {
            "research_decision_package_id": "rdp-1",
            "method_decision_ref": method.decision_ref,
            "modeling_decision_ref": modeling.decision_ref,
            "parameter_decision_set_refs": [parameter.decision_ref],
        },
    )
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=research,
        method_decision=method,
        modeling_decision=modeling,
        parameter_decision_sets=[parameter],
    )
    return ScientificDecisionContext(
        research_decision_package_ref=research.decision_ref,
        method_decision_ref=method.decision_ref,
        modeling_decision_ref=modeling.decision_ref,
        parameter_decision_set_refs=(parameter.decision_ref,),
        research_decision_package_version=research.version,
        research_decision_package_sha256=research.content_sha256,
        method_decision_version=method.version,
        method_decision_sha256=method.content_sha256,
        modeling_decision_version=modeling.version,
        modeling_decision_sha256=modeling.content_sha256,
        parameter_decision_set_versions=(parameter.version,),
        parameter_decision_set_sha256=(parameter.content_sha256,),
        task_graph_ref="graph-1",
        task_node_ref="node-1",
        task_center_admission_ref="admission-1",
        state_center_snapshot_ref="snapshot-1",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
    )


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
        assert execution_authority_required(server="vasp", tool=name, mode="controlled")
        schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="controlled")
        assert "decision_context" in schema["required"]
        assert (
            "research_decision_package_ref" in schema["properties"]["decision_context"]["required"]
        )


def test_local_structure_candidates_allow_assist_without_decision_context() -> None:
    _vasp_module()
    import chem_mcp_server
    from chem_compute_vasp.modeling import LocalStructureSnapshot
    from execution_authority import execution_authority_required

    tool = chem_mcp_server.build_tools("vasp")["vasp_modeling_slab_candidates"]
    assert not execution_authority_required(server="vasp", tool=tool.name, mode="assist")
    assist_schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="assist")
    assert "decision_context" not in assist_schema.get("required", [])
    controlled_schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="controlled")
    assert "decision_context" in controlled_schema["required"]

    source_structure = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    result = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "execution_mode": "assist",
            "arguments": {
                "request_id": "assist-slab",
                "source_structure": source_structure.model_dump(mode="json"),
                "miller_index": [1, 1, 1],
                "min_slab_size_angstrom": 4,
                "min_vacuum_size_angstrom": 12,
            },
        }
    )
    assert result["status"] == "ok", result
    payload = result["result"]
    assert payload["qualification_ceiling"] == "engineering_validation"
    assert "exploratory_structure_output_has_engineering_validation_ceiling" in payload["warnings"]
    assert payload["candidates"][0]["decision_context"] is None


def test_controlled_local_structure_candidate_keeps_router_context() -> None:
    _vasp_module()
    from chem_compute_vasp.modeling import LocalStructureSnapshot
    from execution_authority import decision_authority_scope
    from servers.vasp_modeling_tools import vasp_modeling_slab_candidates

    context = _bound_context()
    source_structure = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    ).model_dump(mode="json")

    with decision_authority_scope(context.model_dump(mode="json")):
        result = vasp_modeling_slab_candidates(
            {
                "request_id": "controlled-slab",
                "source_structure": source_structure,
                "miller_index": [1, 1, 1],
                "min_slab_size_angstrom": 4,
                "min_vacuum_size_angstrom": 12,
            }
        )

    assert result["status"] == "ok", result
    assert result["candidates"][0]["decision_context"] is not None
    assert (
        "exploratory_structure_output_has_engineering_validation_ceiling" not in result["warnings"]
    )
