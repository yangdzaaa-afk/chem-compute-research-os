"""Stable MCP startup and explicit compatibility exports. Business owners live below.

Public exports retain their original import path and refer to the defining object.
Private implementation details are tested through their own dependency ports.
"""
# These imports preserve explicit public Python compatibility paths.
# ruff: noqa: F401, I001
from __future__ import annotations

import argparse
import importlib
import os
from pathlib import Path

import anyio
from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    ToolSpec,
)
from mcp_gaussian_staging import (
    _build_gaussian_stage_directory_command,
    _parse_gaussian_stage_readback,
)
from execution_authority import (
    configure_decision_authority_resolver,
    configure_task_authority_resolver,
    configured_decision_authority_resolver,
    configured_task_authority_resolver,
)
from mcp_archive_collection import (
    gaussian_artifact_role,
    safe_extract_tar,
)
from mcp_artifact_collection import (
    GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS,
    collect_named_or_glob_artifacts,
    remote_collect_gaussian_outputs,
    transfer_collect_task_artifacts_with_hash,
)
from mcp_authority_runtime import (
    _configure_persistent_authority_from_environment,
    authority_configuration_status,
    chem_compute_authority_status,
)
from mcp_campaign_tools import (
    artifact_confidence,
    build_candidate_structure_rows,
    campaign_job_matches_task,
    candidate_workdir,
    chem_compute_campaign_discover_artifacts,
    chem_compute_campaign_evaluate_resource_policy,
    chem_compute_campaign_evaluate_triggers,
    chem_compute_campaign_evidence_matrix,
    chem_compute_campaign_hash_manifest,
    chem_compute_campaign_idempotency_check,
    chem_compute_campaign_plan_candidate_structures,
    chem_compute_campaign_plan_dag,
    chem_compute_campaign_plan_followups,
    chem_compute_campaign_record_recovery_lineage,
    chem_compute_campaign_validate_ledger,
    compare_trigger,
    missing_core_artifact_roles,
    nodes_with_matching_jobs,
    normalize_candidate_token,
    normalize_string_list,
)
from mcp_design_knowledge import (
    DEFAULT_DESIGN_DB,
    DEFAULT_MODEL,
    DEFAULT_PROVIDER,
    design_kb_query,
    design_kb_read_doc,
    design_kb_refresh,
    design_kb_refresh_doc_index,
    design_kb_slice_gate,
    design_kb_tools,
    design_kb_verify,
    load_design_kb_module,
)
from mcp_discovery import (
    chem_compute_list_servers,
    compute_domain_servers,
    normalize_compute_server_name,
    raw_compute_server_name,
    suggest_compute_server,
)
from mcp_engine_recommendation import (
    build_engine_recommendation_search_plan,
    chem_compute_recommend_engine_settings,
    engine_recommendation_boundary,
    vasp_recommendation_delegate_arguments,
)
from mcp_execution_ports import (
    remote_scheduler,
    remote_tail_file,
    resolve_remote_shell_path,
    run_remote_process,
)
from mcp_gaussian_contracts import (
    REMOTE_SUBMIT_BACKEND_ALIASES,
    compact_gaussian_submit_payload,
    gaussian_log_name,
    gaussian_remote_boundary,
    normalize_gaussian_task_family,
    normalize_remote_submit_backend,
    parse_scheduler_submit_job_id,
    validate_gaussian_authorization,
)
from mcp_gaussian_input_preflight import (
    build_gaussian_submit_preflight,
    discover_local_gaussian_input,
    first_gaussian_input_from_stdout,
    gaussian_canonical_directory_check,
    gaussian_canonical_name,
    gaussian_link0_resource_check,
    gaussian_module_preflight_check,
    gaussian_site_executable_candidates,
    gaussian_site_module_candidates,
    infer_gaussian_naming_policy,
    parse_gaussian_link0_directives,
    read_gaussian_input_head,
)
from mcp_gaussian_observation import (
    gaussian_job_detail_snapshot,
    gaussian_post_submit_verification,
    parse_rehome_scontrol_jobs,
    remote_cancel_own_gaussian_job,
    remote_gaussian_cleanup_scratch,
    remote_gaussian_module_probe,
    remote_gaussian_scratch_check,
    remote_gaussian_status,
    remote_gaussian_tail_log,
    remote_rehome_own_pending_gaussian_job,
    slurm_num_nodes_matches,
)
from mcp_gaussian_parse import (
    gaussian_parse_tool_selection,
)
from mcp_gaussian_recovery import (
    build_gaussian_submit_provenance,
    gaussian_recovery_action_admission,
    gaussian_recovery_attempt_receipt,
    gaussian_recovery_ledger_destination,
    gaussian_recovery_ledger_preflight,
    gaussian_recovery_ledger_remote_operation,
    remote_gaussian_adapt_node_resume_package,
    write_gaussian_recovery_lineage,
    write_remote_gaussian_provenance_job_id,
)
from mcp_gaussian_resources import (
    adapt_gaussian_resource_payload,
    adapt_gaussian_resource_text,
    collect_gaussian_scheduler_snapshot,
    gaussian_active_workdir_conflict,
    gaussian_node_resource_catalog,
    gaussian_submit_resource_policy,
    inject_gaussian_resource_provenance,
    normalize_gaussian_resource_block,
    parse_memory_to_mb,
    select_gaussian_partition,
    select_gaussian_submit_node,
    validate_gaussian_resource_contract,
)
from mcp_gaussian_scripts import (
    build_gaussian_sbatch_command,
    build_gaussian_submit_runtime,
    gaussian_scheduler_script,
    gaussian_scratch_root_shell_expr,
    render_gaussian_slurm_script,
)
from mcp_gaussian_staging import (
    gaussian_bundle_stage_files,
    remote_stage_gaussian_bundle,
)
from mcp_gaussian_submission import (
    remote_submit_canonical_gaussian_task,
    remote_submit_gaussian_job,
    remote_submit_gaussian_pbs,
    remote_submit_gaussian_slurm,
)
from mcp_identity import (
    runtime_server_version,
)
from mcp_invocation import (
    invoke_mcp_tool,
)
from mcp_legacy_reuse import (
    DEFAULT_LEGACY_ROOT,
    legacy_anchor_lookup,
    legacy_list_roots,
    legacy_read_file,
    legacy_reuse_tools,
    legacy_roots,
    legacy_search,
)
from mcp_lifecycle_collect import (
    chem_compute_real_run_collect,
)
from mcp_lifecycle_parse import (
    chem_compute_real_run_parse,
    chem_compute_real_run_qualify,
    gaussian_gate_tool_for_family,
    lifecycle_parse_missing_input_response,
    parser_backend_receipt,
    vasp_parse_tool_name,
)
from mcp_lifecycle_plan import (
    chem_compute_real_run_plan,
)
from mcp_lifecycle_preflight import (
    chem_compute_real_run_preflight,
    gaussian_lifecycle_probe_is_valid,
    gaussian_remote_environment_target_arguments,
    lifecycle_gaussian_remote_environment,
    lifecycle_preflight_authorization_block,
    lifecycle_preflight_requires_remote_authorization,
    real_run_preflight_target,
    real_run_submit_target,
)
from mcp_lifecycle_record import (
    chem_compute_real_run_cancel,
    chem_compute_real_run_record,
)
from mcp_lifecycle_status import (
    chem_compute_real_run_preview,
    chem_compute_real_run_status,
    lifecycle_monitoring_evidence_summary,
    lifecycle_status_authorization_block,
    lifecycle_status_call_failure_blockers,
    lifecycle_status_call_has_evidence,
    lifecycle_status_call_requires_remote_authorization,
    lifecycle_vasp_progress_projection,
    lifecycle_vasp_scheduler_projection,
    lifecycle_vasp_snapshot_projection_call,
)
from mcp_lifecycle_submit import (
    chem_compute_real_run_submit,
)
from mcp_lifecycle_values import (
    has_any_lifecycle_evidence,
    lifecycle_boundary_fields,
    lifecycle_filtered_target_arguments,
    lifecycle_mcp_acceptance_gap,
    lifecycle_planned_response,
    lifecycle_qualification_missing_input_response,
    lifecycle_qualification_response,
    lifecycle_required_fields_missing,
    lifecycle_result_response,
    lifecycle_skip,
    lifecycle_target_result_is_blocking,
    lifecycle_target_tool,
    merge_lifecycle_arguments,
)
from mcp_loader import (
    VASP_REMOTE_CLUSTER_PROXY_TOOLS,
    first_existing_path,
    get_remote_cluster_handlers,
    invalidate_domain_module_cache,
    load_server_module,
    load_server_module_tools,
    remote_cluster_tool_handler,
    vasp_remote_cluster_proxy_tools,
)
from mcp_local_runtime import (
    local_get_tool,
    local_list_tools,
    local_run_python_env,
    local_run_tool,
    local_runtime_tools,
)
from mcp_operation_values import (
    classify_tool_side_effect,
    compact_text,
    execution_status_ok,
    file_sha256,
    invalid_remote_artifact_pattern,
    local_checksum,
    local_command_path,
    normalize_remote_path_text,
    normalize_remote_target,
    optional_string,
    parse_float_values,
    parse_marker,
    path_basename,
    positive_int,
    quote_linux,
    quote_linux_args,
    remote_path_under,
)
from mcp_paths import (
    PROJECT_ROOT,
    RUNTIME_ROOT,
)
from mcp_process import (
    run_process,
)
from mcp_profiles import (
    DAILY_COMPUTE_TOOL_NAMES,
    MCP_DISCOVERY_DETAILS,
    MCP_DISCOVERY_STAGE_TOOLS,
    MCP_DISCOVERY_SUMMARY_MAX_ENUM_VALUES,
    MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES,
    MCP_PROTOCOL_VERSION,
    PROJECT_FACADE_CONTRACT_VERSION,
    REGISTERED_RECIPE_IDS,
    SERVER_CHOICES,
    SERVER_MODULES,
    compute_tool_profile,
)
from mcp_project_analysis_ports import (
    parse_local_vaspkit_band_gap_summary,
)
from mcp_project_context import (
    normalize_engine_name,
)
from mcp_project_observation import (
    chem_compute_project_status,
)
from mcp_project_preparation import (
    chem_compute_project_prepare,
    chem_compute_project_structure_screen,
)
from mcp_project_results import (
    chem_compute_project_analyze,
    chem_compute_project_collect,
)
from mcp_project_submission import (
    chem_compute_project_submit,
)
from mcp_recommendation_evidence import (
    build_recommendation_evidence_fusion,
    evaluate_external_recommendation_evidence,
    fallback_source_quality_gate,
    normalize_evidence_role,
    normalize_external_evidence_results,
    normalize_source_type,
)
from mcp_remote_admission import (
    ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS,
    REMOTE_GENERIC_NO_ARGUMENT_PROBES,
    SHORT_SMOKE_PROBE_ARGV,
    admit_remote_mutation,
    build_bounded_remote_probe_command,
    build_guarded_remote_probe_command,
    canonical_remote_mutation_command,
    classify_remote_shell_side_effect,
    engine_specific_submit_required,
    exact_remote_command_authorization_block,
    generic_scheduler_submit_block,
    remote_action_requires_namespace,
    remote_authorization_block,
    remote_generic_probe_admission_block,
    remote_generic_probe_argv,
    remote_generic_probe_argv_allowed,
    remote_generic_probe_policy_denial,
    remote_policy_block,
    seconds_to_walltime,
    shell_requests_scheduler_submit,
    validate_remote_authorization,
)
from mcp_remote_layout import (
    build_remote_task_layout_plan,
    local_layout_inventory,
    normalize_layout_slug,
    normalize_task_layout_engine,
    remote_task_engine_profiles,
    remote_task_layout_profile,
    remote_task_path_plan,
    shared_remote_task_layout,
)
from mcp_remote_operations import (
    REMOTE_BACKEND_SELECTOR_TOOLS,
    remote_cluster_backend_contract,
    remote_cluster_tools,
    remote_layout_inventory,
    remote_run_command,
    remote_run_shell,
    remote_run_with_modules,
    remote_submit_short_smoke_job,
    remote_tail_scheduler_logs,
    remote_task_materialize_dirs,
    remote_task_path_audit,
)
from mcp_remote_profile import (
    remote_cluster_profile,
    remote_transfer_profile,
)
from mcp_research_tools import (
    chem_compute_research_continue,
    chem_compute_research_list_plans,
    chem_compute_research_orchestrate,
    chem_compute_research_replan,
)
from mcp_results import (
    canonical_mcp_error,
    mcp_business_result_status,
    mcp_error_call_result,
    mcp_invocation_envelope,
    mcp_success_call_result,
    stage_response_projection,
)
from mcp_router_call import (
    chem_compute_call_tool,
    lifecycle_delegate_tool,
)
from mcp_router_catalog import (
    chem_compute_list_tools,
    compute_router_tools,
    materials_project_router_tools,
)
from mcp_runtime_inventory import (
    DEFAULT_AUDIT_ROOT,
    DEFAULT_DESIGN_ROOT,
    infer_env_for_wrapper,
    local_tool_registry,
    python_env_registry,
    read_audit_text,
)
from mcp_schemas import (
    gaussian_submit_resources_schema,
    json_schema_defaults,
    mcp_discovery_output_schema,
    mcp_dispatch_schema,
    mcp_expected_fields,
    mcp_invocation_output_schema,
    mcp_sdk_tool,
    mcp_tool_compatibility_aliases,
    mcp_tool_compatibility_prefixes,
    mcp_tool_discovery_row,
    mcp_tool_examples,
    mcp_tool_input_schema,
    minimal_json_schema_value,
    normalize_tool_call_name,
    object_schema,
    passthrough_object_schema,
    project_facade_output_schema,
    remote_collection_source_attestation_schema,
    validate_mcp_arguments,
)
from mcp_sdk_requests import (
    run_sdk_mcp_server,
)
from mcp_side_effect_policy import (
    chem_compute_side_effect_policy,
)
from mcp_text_files import (
    SKIP_DIR_NAMES,
    TEXT_SUFFIXES,
    bounded_path,
    flatten_yaml_items,
    iter_text_files,
    read_text_window,
    resolve_under_any_root,
)
from mcp_text_input_hygiene import (
    build_remote_text_input_hygiene_command,
    chem_compute_remote_text_input_hygiene,
    chem_compute_text_input_hygiene,
    relative_path_or_name,
    remote_text_input_hygiene_python_script,
    sha256_file,
)
from mcp_tool_registry import (
    build_tools,
)
from mcp_transfer_catalog import (
    remote_transfer_tools,
)
from mcp_transfer_paths import (
    build_guarded_remote_transfer_destination_command,
    build_guarded_remote_transfer_source_command,
    msys_path_if_windows,
    remote_transfer_reference_path,
    remote_transfer_reference_paths,
    rsync_remote_shell_args,
    rsync_remote_target,
    sftp_batch_path,
    sftp_batch_remote_paths,
    ssh_config_for_target,
)
from mcp_transfer_ports import (
    remote_checksum,
    remote_gaussian_hash_check,
    remote_pack,
    remote_rclone,
    remote_rsync,
    remote_sftp_batch,
    remote_transfer_get,
    remote_transfer_put,
    resolve_remote_transfer_destination,
    resolve_remote_transfer_source,
)
from mcp_vasp_archive_collection import (
    VASP_COLLECT_DEFAULT_ARTIFACTS,
    remote_collect_vasp_artifacts,
)
from mcp_vasp_materialization import (
    materialize_vasp_input_bundle,
    remote_stage_vasp_input_bundle,
)
from mcp_vasp_prepare import (
    VASP_INPUT_BUNDLE_FILES,
)
from mcp_vaspkit_analysis import (
    local_vaspkit_spin_output_names,
    validate_local_vaspkit_artifacts,
)
from mcp_vaspkit_backend import (
    is_dangerous_remote_command,
    run_backend_command_with_input,
)
from mcp_vaspkit_parsing import (
    parse_max_force_from_text,
    parse_vaspkit_doscar,
    parse_vaspkit_eigenval,
    parse_vtst_neb,
)
from mcp_vaspkit_profile import (
    local_vaspkit_default_outputs,
    probe_local_vaspkit_menu_catalog,
    vaspkit_vtst_profile,
)
from mcp_vaspkit_tools import (
    vaspkit_band_postprocess,
    vaspkit_dos_postprocess,
    vaspkit_generate_kpoints,
    vaspkit_neb_postprocess,
    vaspkit_run_command,
    vaspkit_run_task,
    vaspkit_vtst_tools,
    verify_local_vaspkit_potcar,
    verify_local_vaspkit_preparation,
    vtst_neb_check,
    vtst_neb_summarize,
    vtst_run_script,
)
from mcp_wsl_runtime import (
    wsl_command_line,
    wsl_command_registry,
    wsl_executable,
    wsl_list_commands,
    wsl_run_command,
    wsl_run_python,
    wsl_run_registered_tool,
    wsl_run_shell,
    wsl_runtime_tools,
)
from servers.authorization import (
    issue_project_operation_ticket,
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Chem Compute project MCP servers.")
    parser.add_argument(
        "--server",
        required=True,
        choices=SERVER_CHOICES,
        help="Which project MCP server to expose over stdio.",
    )
    args = parser.parse_args(argv)
    _configure_persistent_authority_from_environment()
    _preload_configured_structure_review_runtime(args.server)
    anyio.run(run_sdk_mcp_server, args.server)
    return 0


def _preload_configured_structure_review_runtime(server: str) -> None:
    if server not in {"compute", "structure"}:
        return
    installation_root = os.environ.get("CHEM_COMPUTE_INSTALL_ROOT")
    if not installation_root:
        return
    config_path = Path(installation_root).resolve() / "config" / "structure-review-runtime.json"
    if not config_path.is_file():
        return
    importlib.import_module("pymatgen.io.vasp")


if __name__ == "__main__":
    raise SystemExit(main())
