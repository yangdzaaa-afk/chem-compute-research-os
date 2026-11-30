"""Existing engine advice and source search plan construction."""
from __future__ import annotations

from chem_mcp_shared import JsonDict
from mcp_operation_values import optional_string as optional_string
from mcp_project_context import normalize_engine_name as normalize_engine_name
from mcp_recommendation_evidence import (
    build_recommendation_evidence_fusion,
    evaluate_external_recommendation_evidence,
)
from mcp_router_call import chem_compute_call_tool as chem_compute_call_tool


def chem_compute_recommend_engine_settings(arguments: JsonDict) -> JsonDict:
    engine = normalize_engine_name(arguments.get("engine"))
    workdir = str(arguments.get("workdir") or "")
    task_family = optional_string(arguments.get("task_family")) or "general"
    system_type = optional_string(arguments.get("system_type")) or "unspecified_system"
    method_profile = optional_string(arguments.get("method_profile"))
    search_plan = build_engine_recommendation_search_plan(
        engine=engine,
        task_family=task_family,
        system_type=system_type,
        method_profile=method_profile,
        evidence_mode=optional_string(arguments.get("evidence_mode")),
    )
    source_quality = evaluate_external_recommendation_evidence(
        engine=engine,
        task_family=task_family,
        external_results=arguments.get("external_evidence_results") or [],
    )
    boundary = engine_recommendation_boundary()
    base: JsonDict = {
        "tool": "chem_compute_recommend_engine_settings",
        "engine": engine,
        "workdir": workdir,
        "task_family": task_family,
        "system_type": system_type,
        "method_profile": method_profile,
        "evidence_mode": optional_string(arguments.get("evidence_mode"))
        or "search_plan_plus_caller_supplied_evidence",
        "evidence_search_plan": search_plan,
        "source_quality": source_quality,
        "evidence_fusion": build_recommendation_evidence_fusion(source_quality),
        "boundary": boundary,
        "side_effect_level": "P0_readonly",
        "can_apply_automatically": False,
        "can_promote_to_success": False,
        "warnings": [],
        "blockers": [],
    }
    if engine != "vasp":
        blocker = f"unsupported_engine_recommendation:{engine}"
        return {
            **base,
            "status": "BLOCK",
            "delegate_server": None,
            "delegate_tool": None,
            "recommendation_result": None,
            "blockers": [blocker],
            "warnings": [
                "evidence_search_plan_returned_without_engine_setting_recommendation",
            ],
        }

    delegated = chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_recommend_task_settings",
            "arguments": vasp_recommendation_delegate_arguments(arguments),
        }
    )
    recommendation_result = dict(delegated.get("result") or {})
    delegate_status = str(
        recommendation_result.get("status")
        or delegated.get("result_status")
        or delegated.get("status")
        or "failed"
    )
    blockers = list(recommendation_result.get("blockers") or [])
    warnings = list(recommendation_result.get("warnings") or [])
    if delegated.get("call_status") != "ok":
        blockers.append("delegate_tool_invocation_failed")
    if source_quality.get("status") == "WARN":
        warnings.append("external_evidence_contains_rejected_parameter_sources")
    if source_quality.get("status") == "BLOCK":
        blockers.append("external_parameter_evidence_unavailable")
    status = (
        "BLOCK"
        if blockers or delegate_status.lower() in {"block", "blocked", "error", "failed"}
        else "REVIEW"
    )
    return {
        **base,
        "status": status,
        "delegate_server": "vasp",
        "delegate_tool": "vasp_recommend_task_settings",
        "router_delegate": {
            "status": delegated.get("status"),
            "call_status": delegated.get("call_status"),
            "result_status": delegated.get("result_status"),
            "server": delegated.get("server"),
            "requested_tool": delegated.get("requested_tool"),
            "canonical_tool": delegated.get("canonical_tool"),
            "error": delegated.get("error"),
        },
        "recommendation_result": recommendation_result,
        "warnings": sorted(set(warnings)),
        "blockers": sorted(set(blockers)),
    }


def build_engine_recommendation_search_plan(
    *,
    engine: str,
    task_family: str,
    system_type: str,
    method_profile: str | None,
    evidence_mode: str | None,
) -> JsonDict:
    provider_candidates = [
        "codex_web_search",
        "firecrawl_page_extraction",
        "crossref_metadata",
        "openalex_metadata",
        "semantic_scholar_metadata",
        "official_software_documentation",
        "unpaywall_open_access_route",
    ]
    query_bits = [engine.upper(), task_family.replace("_", " "), system_type.replace("_", " ")]
    if method_profile:
        query_bits.append(method_profile.replace("_", " "))
    base_query = " ".join(bit for bit in query_bits if bit)
    if engine == "vasp":
        search_queries = [
            {
                "provider": "codex_web_search",
                "query": f"{base_query} official documentation POSCAR Selective dynamics INCAR KPOINTS",
                "purpose": "find authoritative method and parameter documentation",
            },
            {
                "provider": "firecrawl_page_extraction",
                "query": "https://www.vasp.at/wiki/index.php/POSCAR and related INCAR/KPOINTS pages",
                "purpose": "extract official VASP documentation when snippets are insufficient",
            },
            {
                "provider": "crossref_metadata",
                "query": f"{base_query} slab adsorption relaxation VASP method parameters",
                "purpose": "normalize primary or methods-paper metadata",
            },
            {
                "provider": "openalex_metadata",
                "query": f"{base_query} computational method VASP slab adsorbate",
                "purpose": "cross-check bibliographic records and source type",
            },
            {
                "provider": "semantic_scholar_metadata",
                "query": f"{base_query} VASP relaxation selective dynamics",
                "purpose": "find methods papers and citation context",
            },
        ]
    else:
        search_queries = [
            {
                "provider": "codex_web_search",
                "query": f"{base_query} official documentation method parameters",
                "purpose": "discover authoritative engine setting documentation",
            },
            {
                "provider": "crossref_metadata",
                "query": f"{base_query} method parameters computational chemistry",
                "purpose": "normalize primary or methods-paper metadata",
            },
            {
                "provider": "openalex_metadata",
                "query": f"{base_query} computational method settings",
                "purpose": "cross-check source type and bibliographic metadata",
            },
            {
                "provider": "semantic_scholar_metadata",
                "query": f"{base_query} calculation settings validation",
                "purpose": "find methods papers and related evidence",
            },
        ]
    return {
        "query_intent": "parameter_and_method_evidence",
        "evidence_mode": evidence_mode or "hybrid_external_search_ready",
        "provider_candidates": provider_candidates,
        "providers": provider_candidates,
        "search_queries": search_queries,
        "requires_external_evidence_results": True,
        "external_evidence_results_schema": {
            "required": ["source_ref", "source_type"],
            "recommended": ["title", "url", "doi", "provider", "evidence_role", "supports"],
        },
        "evidence_policy": {
            "accepted_parameter_source_types": [
                "official-documentation",
                "methods-paper",
                "journal-article",
                "dataset",
                "official-standard",
                "preprint",
            ],
            "background_only_source_types": [
                "review",
                "editorial",
                "comment",
                "news",
                "news-item",
                "news & views",
                "magazine",
            ],
            "requires_method_or_parameter_evidence": True,
            "search_hit_is_not_evidence": True,
        },
        "source_access_boundary": (
            "Codex/web/Firecrawl/scholarly-provider tools run outside this MCP process; "
            "feed verified results back through external_evidence_results."
        ),
    }


def vasp_recommendation_delegate_arguments(arguments: JsonDict) -> JsonDict:
    allowed_keys = {
        "workdir",
        "backend",
        "target",
        "task_family",
        "system_type",
        "structure_path",
        "method_profile",
        "surface_axis",
        "adsorbate_indices",
        "slab_indices",
        "fixed_layer_count",
        "evidence_mode",
        "include_element_magmom",
        "magnetic_order",
        "bare_slab_workdir",
        "slab_match_distance_angstrom",
        "aimd_temperature_schedule",
        "remote_fixture_mode",
        "remote_max_file_bytes",
    }
    return {
        key: value for key, value in arguments.items() if key in allowed_keys and value is not None
    }


def engine_recommendation_boundary() -> JsonDict:
    return {
        "mcp_invokes_host_web_search": False,
        "host_tools_must_feed_external_evidence_results": True,
        "writes_files": False,
        "submits_jobs": False,
        "final_scientific_acceptance": False,
        "forbidden_outputs": [
            "ResearchDecisionPackage",
            "MethodDecision",
            "ParameterDecisionSet",
            "final_engine_input",
            "RunHandle",
            "remote_submit_receipt",
            "accepted_claim",
            "scientific_conclusion",
            "capability_promoted",
            "final_success",
        ],
    }
