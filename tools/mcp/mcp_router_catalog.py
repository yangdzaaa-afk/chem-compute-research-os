"""Explicit compute router catalog and tool discovery composition."""
from __future__ import annotations

from chem_mcp_shared import JsonDict, ToolSpec
from mcp_authority_runtime import chem_compute_authority_status as chem_compute_authority_status
from mcp_campaign_tools import (
    chem_compute_campaign_discover_artifacts as chem_compute_campaign_discover_artifacts,
)
from mcp_campaign_tools import (
    chem_compute_campaign_evaluate_resource_policy as chem_compute_campaign_evaluate_resource_policy,
)
from mcp_campaign_tools import (
    chem_compute_campaign_evaluate_triggers as chem_compute_campaign_evaluate_triggers,
)
from mcp_campaign_tools import (
    chem_compute_campaign_evidence_matrix as chem_compute_campaign_evidence_matrix,
)
from mcp_campaign_tools import (
    chem_compute_campaign_hash_manifest as chem_compute_campaign_hash_manifest,
)
from mcp_campaign_tools import (
    chem_compute_campaign_idempotency_check as chem_compute_campaign_idempotency_check,
)
from mcp_campaign_tools import (
    chem_compute_campaign_plan_candidate_structures as chem_compute_campaign_plan_candidate_structures,
)
from mcp_campaign_tools import chem_compute_campaign_plan_dag as chem_compute_campaign_plan_dag
from mcp_campaign_tools import (
    chem_compute_campaign_plan_followups as chem_compute_campaign_plan_followups,
)
from mcp_campaign_tools import (
    chem_compute_campaign_record_recovery_lineage as chem_compute_campaign_record_recovery_lineage,
)
from mcp_campaign_tools import (
    chem_compute_campaign_validate_ledger as chem_compute_campaign_validate_ledger,
)
from mcp_catalog import compute_router_tools as catalog_compute_router_tools
from mcp_catalog import materials_project_router_tools as catalog_materials_project_router_tools
from mcp_discovery import chem_compute_list_servers as chem_compute_list_servers
from mcp_discovery import chem_compute_list_tools as discover_mcp_tools
from mcp_engine_recommendation import (
    chem_compute_recommend_engine_settings as chem_compute_recommend_engine_settings,
)
from mcp_execution_ports import run_remote_process as run_remote_process
from mcp_lifecycle_collect import chem_compute_real_run_collect as chem_compute_real_run_collect
from mcp_lifecycle_parse import chem_compute_real_run_parse as chem_compute_real_run_parse
from mcp_lifecycle_parse import chem_compute_real_run_qualify as chem_compute_real_run_qualify
from mcp_lifecycle_plan import chem_compute_real_run_plan as chem_compute_real_run_plan
from mcp_lifecycle_preflight import (
    chem_compute_real_run_preflight as chem_compute_real_run_preflight,
)
from mcp_lifecycle_record import chem_compute_real_run_cancel as chem_compute_real_run_cancel
from mcp_lifecycle_record import chem_compute_real_run_record as chem_compute_real_run_record
from mcp_lifecycle_status import chem_compute_real_run_preview as chem_compute_real_run_preview
from mcp_lifecycle_status import chem_compute_real_run_status as chem_compute_real_run_status
from mcp_lifecycle_submit import chem_compute_real_run_submit as chem_compute_real_run_submit
from mcp_project_observation import chem_compute_project_status as chem_compute_project_status
from mcp_project_preparation import chem_compute_project_prepare as chem_compute_project_prepare
from mcp_project_preparation import (
    chem_compute_project_structure_screen as chem_compute_project_structure_screen,
)
from mcp_project_results import chem_compute_project_analyze as chem_compute_project_analyze
from mcp_project_results import chem_compute_project_collect as chem_compute_project_collect
from mcp_project_submission import chem_compute_project_submit as chem_compute_project_submit
from mcp_research_tools import chem_compute_research_continue as chem_compute_research_continue
from mcp_research_tools import chem_compute_research_list_plans as chem_compute_research_list_plans
from mcp_research_tools import (
    chem_compute_research_orchestrate as chem_compute_research_orchestrate,
)
from mcp_research_tools import chem_compute_research_replan as chem_compute_research_replan
from mcp_router_call import chem_compute_call_tool as chem_compute_call_tool
from mcp_side_effect_policy import (
    chem_compute_side_effect_policy as chem_compute_side_effect_policy,
)
from mcp_text_input_hygiene import (
    chem_compute_text_input_hygiene as chem_compute_text_input_hygiene,
)
from mcp_tool_registry import build_tools
from project_host import project_task_tools


def materials_project_router_tools() -> list[ToolSpec]:
    return catalog_materials_project_router_tools({
        'chem_compute_call_tool': chem_compute_call_tool,
    })


def compute_router_tools() -> list[ToolSpec]:
    return catalog_compute_router_tools({
        'chem_compute_authority_status': chem_compute_authority_status,
        'chem_compute_call_tool': chem_compute_call_tool,
        'chem_compute_campaign_discover_artifacts': chem_compute_campaign_discover_artifacts,
        'chem_compute_campaign_evaluate_resource_policy': chem_compute_campaign_evaluate_resource_policy,
        'chem_compute_campaign_evaluate_triggers': chem_compute_campaign_evaluate_triggers,
        'chem_compute_campaign_evidence_matrix': chem_compute_campaign_evidence_matrix,
        'chem_compute_campaign_hash_manifest': chem_compute_campaign_hash_manifest,
        'chem_compute_campaign_idempotency_check': chem_compute_campaign_idempotency_check,
        'chem_compute_campaign_plan_candidate_structures': chem_compute_campaign_plan_candidate_structures,
        'chem_compute_campaign_plan_dag': chem_compute_campaign_plan_dag,
        'chem_compute_campaign_plan_followups': chem_compute_campaign_plan_followups,
        'chem_compute_campaign_record_recovery_lineage': chem_compute_campaign_record_recovery_lineage,
        'chem_compute_campaign_validate_ledger': chem_compute_campaign_validate_ledger,
        'chem_compute_list_servers': chem_compute_list_servers,
        'chem_compute_list_tools': chem_compute_list_tools,
        'chem_compute_project_analyze': chem_compute_project_analyze,
        'chem_compute_project_collect': chem_compute_project_collect,
        'chem_compute_project_prepare': chem_compute_project_prepare,
        'chem_compute_project_status': chem_compute_project_status,
        'chem_compute_project_structure_screen': chem_compute_project_structure_screen,
        'chem_compute_project_submit': chem_compute_project_submit,
        'chem_compute_real_run_cancel': chem_compute_real_run_cancel,
        'chem_compute_real_run_collect': chem_compute_real_run_collect,
        'chem_compute_real_run_parse': chem_compute_real_run_parse,
        'chem_compute_real_run_plan': chem_compute_real_run_plan,
        'chem_compute_real_run_preflight': chem_compute_real_run_preflight,
        'chem_compute_real_run_preview': chem_compute_real_run_preview,
        'chem_compute_real_run_qualify': chem_compute_real_run_qualify,
        'chem_compute_real_run_record': chem_compute_real_run_record,
        'chem_compute_real_run_status': chem_compute_real_run_status,
        'chem_compute_real_run_submit': chem_compute_real_run_submit,
        'chem_compute_recommend_engine_settings': chem_compute_recommend_engine_settings,
        'chem_compute_research_continue': chem_compute_research_continue,
        'chem_compute_research_list_plans': chem_compute_research_list_plans,
        'chem_compute_research_orchestrate': chem_compute_research_orchestrate,
        'chem_compute_research_replan': chem_compute_research_replan,
        'chem_compute_side_effect_policy': chem_compute_side_effect_policy,
        'chem_compute_text_input_hygiene': chem_compute_text_input_hygiene,
        'project_task_tools': project_task_tools,
        'run_remote_process': run_remote_process,
    })


def chem_compute_list_tools(arguments: JsonDict) -> JsonDict:
    return discover_mcp_tools(arguments, catalog=build_tools)
