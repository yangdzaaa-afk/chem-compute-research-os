from __future__ import annotations

from chem_compute_vasp.daily_inputs import build_vasp_submit_runtime as build_vasp_submit_runtime
from chem_compute_vasp.daily_inputs import check_relax as check_relax
from chem_compute_vasp.daily_inputs import check_static as check_static
from chem_compute_vasp.daily_inputs import existing_names as existing_names
from chem_compute_vasp.daily_inputs import int_or_none as int_or_none
from chem_compute_vasp.daily_inputs import last_finite_record_float as last_finite_record_float
from chem_compute_vasp.daily_inputs import normalize_task_family as normalize_task_family
from chem_compute_vasp.daily_inputs import parse_potcar_metadata as parse_potcar_metadata
from chem_compute_vasp.daily_inputs import (
    parse_potcar_metadata_bytes as parse_potcar_metadata_bytes,
)
from chem_compute_vasp.daily_inputs import parse_toten_energy as parse_toten_energy
from chem_compute_vasp.daily_inputs import positive_int as positive_int
from chem_compute_vasp.daily_inputs import render_vasp_slurm_script as render_vasp_slurm_script
from chem_compute_vasp.daily_inputs import summarize_outcar_tail as summarize_outcar_tail
from chem_compute_vasp.daily_inputs import (
    vasp_submit_resource_policy as vasp_submit_resource_policy,
)
from chem_mcp_shared import (
    JsonDict,
    ToolSpec,
)

from servers.vasp_campaign_classification import build_vasp_stage_record as build_vasp_stage_record
from servers.vasp_campaign_classification import (
    canonical_main_stage_for_family as canonical_main_stage_for_family,
)
from servers.vasp_campaign_classification import classify_vasp_campaign as classify_vasp_campaign
from servers.vasp_campaign_classification import (
    classify_vasp_campaign_dag as classify_vasp_campaign_dag,
)
from servers.vasp_campaign_classification import (
    classify_vasp_campaign_local as classify_vasp_campaign_local,
)
from servers.vasp_campaign_classification import (
    classify_vasp_campaign_remote as classify_vasp_campaign_remote,
)
from servers.vasp_campaign_classification import (
    classify_vasp_campaign_remote_fast as classify_vasp_campaign_remote_fast,
)
from servers.vasp_campaign_classification import (
    classify_vasp_stage_path as classify_vasp_stage_path,
)
from servers.vasp_campaign_classification import classify_vasp_task_dir as classify_vasp_task_dir
from servers.vasp_campaign_classification import (
    classify_vasp_task_state as classify_vasp_task_state,
)
from servers.vasp_campaign_classification import (
    completed_vasp_task_is_finished as completed_vasp_task_is_finished,
)
from servers.vasp_campaign_classification import (
    empty_vasp_stage_summary as empty_vasp_stage_summary,
)
from servers.vasp_campaign_classification import (
    infer_campaign_task_family as infer_campaign_task_family,
)
from servers.vasp_campaign_classification import (
    infer_campaign_task_family_from_inputs as infer_campaign_task_family_from_inputs,
)
from servers.vasp_campaign_classification import (
    infer_campaign_task_family_from_path as infer_campaign_task_family_from_path,
)
from servers.vasp_campaign_classification import next_vasp_stage_action as next_vasp_stage_action
from servers.vasp_campaign_classification import (
    normalize_vasp_stage_rules as normalize_vasp_stage_rules,
)
from servers.vasp_campaign_classification import (
    read_campaign_family_inputs as read_campaign_family_inputs,
)
from servers.vasp_campaign_classification import (
    read_campaign_input_text as read_campaign_input_text,
)
from servers.vasp_campaign_classification import (
    vasp_snapshot_input_present as vasp_snapshot_input_present,
)
from servers.vasp_campaign_classification import vasp_stage_inputs_ready as vasp_stage_inputs_ready
from servers.vasp_campaign_monitor import (
    collect_vasp_campaign_failures as collect_vasp_campaign_failures,
)
from servers.vasp_campaign_monitor import (
    monitor_vasp_campaign_readonly as monitor_vasp_campaign_readonly,
)
from servers.vasp_campaign_monitor import monitor_vasp_warnings as monitor_vasp_warnings
from servers.vasp_campaign_monitor import (
    queue_jobs_to_vasp_task_state_summary as queue_jobs_to_vasp_task_state_summary,
)
from servers.vasp_campaign_paths import VASP_TASK_FILE_NAMES as VASP_TASK_FILE_NAMES
from servers.vasp_campaign_paths import (
    apply_scheduler_state_to_campaign_tasks as apply_scheduler_state_to_campaign_tasks,
)
from servers.vasp_campaign_paths import (
    discover_remote_vasp_task_dirs as discover_remote_vasp_task_dirs,
)
from servers.vasp_campaign_paths import join_remote_or_local_path as join_remote_or_local_path
from servers.vasp_campaign_paths import looks_like_vasp_task_dir as looks_like_vasp_task_dir
from servers.vasp_campaign_paths import (
    manifest_task_dirs_from_records as manifest_task_dirs_from_records,
)
from servers.vasp_campaign_paths import matching_scheduler_job as matching_scheduler_job
from servers.vasp_campaign_paths import (
    merge_remote_file_metadata_into_task as merge_remote_file_metadata_into_task,
)
from servers.vasp_campaign_paths import normalize_scheduler_workdir as normalize_scheduler_workdir
from servers.vasp_campaign_paths import (
    normalize_vasp_workdir_reference as normalize_vasp_workdir_reference,
)
from servers.vasp_campaign_paths import (
    read_campaign_manifest_task_dirs as read_campaign_manifest_task_dirs,
)
from servers.vasp_campaign_paths import (
    read_campaign_manifest_task_dirs_from_text as read_campaign_manifest_task_dirs_from_text,
)
from servers.vasp_campaign_paths import read_campaign_manifest_text as read_campaign_manifest_text
from servers.vasp_campaign_paths import (
    read_delimited_campaign_manifest_task_dirs as read_delimited_campaign_manifest_task_dirs,
)
from servers.vasp_campaign_paths import (
    remote_squeue_jobs_for_campaign as remote_squeue_jobs_for_campaign,
)
from servers.vasp_campaign_paths import resolve_campaign_task_dirs as resolve_campaign_task_dirs
from servers.vasp_campaign_paths import (
    resolve_remote_campaign_task_dirs as resolve_remote_campaign_task_dirs,
)
from servers.vasp_campaign_paths import (
    scheduler_job_belongs_to_campaign as scheduler_job_belongs_to_campaign,
)
from servers.vasp_campaign_paths import (
    snapshot_remote_single_vasp_workdir as snapshot_remote_single_vasp_workdir,
)
from servers.vasp_campaign_paths import (
    summarize_vasp_campaign_tasks as summarize_vasp_campaign_tasks,
)
from servers.vasp_campaign_snapshot import (
    REMOTE_CAMPAIGN_SUMMARY_BATCH_SIZE as REMOTE_CAMPAIGN_SUMMARY_BATCH_SIZE,
)
from servers.vasp_campaign_snapshot import (
    build_remote_campaign_summary_script as build_remote_campaign_summary_script,
)
from servers.vasp_campaign_snapshot import chunked as chunked
from servers.vasp_campaign_snapshot import (
    classify_remote_campaign_summary as classify_remote_campaign_summary,
)
from servers.vasp_campaign_snapshot import (
    classify_vasp_task_state_from_file_info as classify_vasp_task_state_from_file_info,
)
from servers.vasp_campaign_snapshot import count_oszicar_ionic_steps as count_oszicar_ionic_steps
from servers.vasp_campaign_snapshot import (
    fetch_remote_campaign_task_summaries as fetch_remote_campaign_task_summaries,
)
from servers.vasp_campaign_snapshot import (
    fetch_remote_campaign_task_summary_batch as fetch_remote_campaign_task_summary_batch,
)
from servers.vasp_campaign_snapshot import file_info_exists as file_info_exists
from servers.vasp_campaign_snapshot import file_info_size as file_info_size
from servers.vasp_campaign_snapshot import (
    ionic_campaign_output_is_finished as ionic_campaign_output_is_finished,
)
from servers.vasp_campaign_snapshot import (
    parse_oszicar_last_free_energy_from_text as parse_oszicar_last_free_energy_from_text,
)
from servers.vasp_campaign_snapshot import read_campaign_outcar_tail as read_campaign_outcar_tail
from servers.vasp_campaign_snapshot import (
    remote_campaign_summary_error_task as remote_campaign_summary_error_task,
)
from servers.vasp_campaign_snapshot import (
    remote_campaign_summary_row_is_valid as remote_campaign_summary_row_is_valid,
)
from servers.vasp_campaign_snapshot import (
    static_campaign_output_is_finished as static_campaign_output_is_finished,
)
from servers.vasp_campaign_snapshot import summarize_vasp_stderr_text as summarize_vasp_stderr_text
from servers.vasp_catalog import tools as catalog_tools
from servers.vasp_catalog import (
    vasp_neb_parser_schema_properties as catalog_vasp_neb_parser_schema_properties,
)
from servers.vasp_catalog import (
    vasp_submission_locator_schema_properties as catalog_vasp_submission_locator_schema_properties,
)
from servers.vasp_catalog import (
    vasp_submit_chain_schema_properties as catalog_vasp_submit_chain_schema_properties,
)
from servers.vasp_charge_post import (
    _prepare_charge_difference_fragments as _prepare_charge_difference_fragments,
)
from servers.vasp_charge_post import inspect_elf_grid as inspect_elf_grid
from servers.vasp_charge_post import prepare_charge_post_inputs as prepare_charge_post_inputs
from servers.vasp_charge_post import publish_new_vasp_bundle as publish_new_vasp_bundle
from servers.vasp_charge_post import vasp_charge_post_check as vasp_charge_post_check
from servers.vasp_charge_post import vasp_soc_magnetism_check as vasp_soc_magnetism_check
from servers.vasp_charge_post import (
    verify_charge_difference_incars as verify_charge_difference_incars,
)
from servers.vasp_compute_audit import AUDIT_RISK_PRIORITY as AUDIT_RISK_PRIORITY
from servers.vasp_compute_audit import add_audit_finding as add_audit_finding
from servers.vasp_compute_audit import build_provenance_summary as build_provenance_summary
from servers.vasp_compute_audit import (
    build_structure_preflight_section as build_structure_preflight_section,
)
from servers.vasp_compute_audit import canonical_task_name as canonical_task_name
from servers.vasp_compute_audit import (
    collect_compute_audit_findings as collect_compute_audit_findings,
)
from servers.vasp_compute_audit import collect_task_dependencies as collect_task_dependencies
from servers.vasp_compute_audit import compact_dependency as compact_dependency
from servers.vasp_compute_audit import dependency_accepted as dependency_accepted
from servers.vasp_compute_audit import dependency_status as dependency_status
from servers.vasp_compute_audit import (
    downgrade_running_compute_audit_findings as downgrade_running_compute_audit_findings,
)
from servers.vasp_compute_audit import (
    downgrade_running_readiness_findings as downgrade_running_readiness_findings,
)
from servers.vasp_compute_audit import enrich_dependency_record as enrich_dependency_record
from servers.vasp_compute_audit import family_acceptance_to_risk as family_acceptance_to_risk
from servers.vasp_compute_audit import (
    filter_preflight_acceptance_only_findings as filter_preflight_acceptance_only_findings,
)
from servers.vasp_compute_audit import (
    find_duplicate_logical_task_dirs as find_duplicate_logical_task_dirs,
)
from servers.vasp_compute_audit import find_frequency_outcar as find_frequency_outcar
from servers.vasp_compute_audit import (
    has_explicit_accepted_parent_dependency as has_explicit_accepted_parent_dependency,
)
from servers.vasp_compute_audit import highest_audit_risk as highest_audit_risk
from servers.vasp_compute_audit import is_parseable_poscar_file as is_parseable_poscar_file
from servers.vasp_compute_audit import load_vasp_audit_module as load_vasp_audit_module
from servers.vasp_compute_audit import load_vasp_audit_utils_module as load_vasp_audit_utils_module
from servers.vasp_compute_audit import (
    normalize_compute_audit_findings as normalize_compute_audit_findings,
)
from servers.vasp_compute_audit import (
    normalize_vasp_structure_model_type as normalize_vasp_structure_model_type,
)
from servers.vasp_compute_audit import observe_frequency_outcar as observe_frequency_outcar
from servers.vasp_compute_audit import (
    observed_vibration_subdirectory as observed_vibration_subdirectory,
)
from servers.vasp_compute_audit import parse_vasp_audit_kpoints as parse_vasp_audit_kpoints
from servers.vasp_compute_audit import parse_vasp_audit_poscar as parse_vasp_audit_poscar
from servers.vasp_compute_audit import postprocess_status_to_risk as postprocess_status_to_risk
from servers.vasp_compute_audit import (
    preflight_acceptance_only_finding as preflight_acceptance_only_finding,
)
from servers.vasp_compute_audit import read_vasp_metadata as read_vasp_metadata
from servers.vasp_compute_audit import readiness_section_status as readiness_section_status
from servers.vasp_compute_audit import (
    recommended_compute_audit_actions as recommended_compute_audit_actions,
)
from servers.vasp_compute_audit import resolve_naming_policy as resolve_naming_policy
from servers.vasp_compute_audit import running_readiness_blockers as running_readiness_blockers
from servers.vasp_compute_audit import (
    select_structure_preflight_path as select_structure_preflight_path,
)
from servers.vasp_compute_audit import (
    structure_preflight_audit_status as structure_preflight_audit_status,
)
from servers.vasp_compute_audit import vasp_audit_is_monitor_state as vasp_audit_is_monitor_state
from servers.vasp_compute_audit import vasp_compute_task_audit as vasp_compute_task_audit
from servers.vasp_compute_audit import (
    vasp_compute_task_audit_batch as vasp_compute_task_audit_batch,
)
from servers.vasp_compute_audit import (
    vasp_compute_task_audit_local as vasp_compute_task_audit_local,
)
from servers.vasp_compute_audit import (
    vasp_compute_task_audit_remote as vasp_compute_task_audit_remote,
)
from servers.vasp_compute_audit import (
    vasp_relax_has_incomplete_progress as vasp_relax_has_incomplete_progress,
)
from servers.vasp_compute_audit import vasp_rule_catalog as vasp_rule_catalog
from servers.vasp_compute_audit import vasp_running_family_status as vasp_running_family_status
from servers.vasp_compute_audit import vasp_task_readiness_audit as vasp_task_readiness_audit
from servers.vasp_convergence import classify_vasp_convergence as classify_vasp_convergence
from servers.vasp_convergence import frequency_science_review as frequency_science_review
from servers.vasp_convergence import vasp_diagnose_convergence as vasp_diagnose_convergence
from servers.vasp_convergence import vasp_iteration_limits as vasp_iteration_limits
from servers.vasp_convergence import vasp_parse_outcar_summary as vasp_parse_outcar_summary
from servers.vasp_convergence import vasp_parse_vasprun as vasp_parse_vasprun
from servers.vasp_failures import analyze_vasp_numeric_anomalies as analyze_vasp_numeric_anomalies
from servers.vasp_failures import diagnose_vasp_stage_failure as diagnose_vasp_stage_failure
from servers.vasp_failures import fatal_vasp_stage_failure as fatal_vasp_stage_failure
from servers.vasp_failures import has_vasp_runtime_crash_marker as has_vasp_runtime_crash_marker
from servers.vasp_failures import parse_oszicar_free_energies as parse_oszicar_free_energies
from servers.vasp_failures import read_vasp_failure_text as read_vasp_failure_text
from servers.vasp_failures import vasp_failure_evidence as vasp_failure_evidence
from servers.vasp_failures import (
    vasp_failure_is_running_monitor_state as vasp_failure_is_running_monitor_state,
)
from servers.vasp_family_checks import TASK_FAMILY_CHECKS as TASK_FAMILY_CHECKS
from servers.vasp_family_checks import check_adsorption as check_adsorption
from servers.vasp_family_checks import check_aimd as check_aimd
from servers.vasp_family_checks import check_charge_post as check_charge_post
from servers.vasp_family_checks import check_defect as check_defect
from servers.vasp_family_checks import check_dos_band as check_dos_band
from servers.vasp_family_checks import check_elastic_eos as check_elastic_eos
from servers.vasp_family_checks import check_hybrid as check_hybrid
from servers.vasp_family_checks import check_neb as check_neb
from servers.vasp_family_checks import check_phonon as check_phonon
from servers.vasp_family_checks import check_restart as check_restart
from servers.vasp_family_checks import check_slab as check_slab
from servers.vasp_family_checks import check_soc_magnetism as check_soc_magnetism
from servers.vasp_family_checks import parse_incar as parse_incar
from servers.vasp_family_checks import parse_incar_text as parse_incar_text
from servers.vasp_family_checks import vasp_acceptance_check as vasp_acceptance_check
from servers.vasp_family_checks import vasp_family_result as vasp_family_result
from servers.vasp_family_checks import vasp_task_family_check as vasp_task_family_check
from servers.vasp_incar_profiles import (
    _GROUP_RELAXATION_SCF_DEFAULTS as _GROUP_RELAXATION_SCF_DEFAULTS,
)
from servers.vasp_incar_profiles import DEFAULT_BAND_LINE_PATH as DEFAULT_BAND_LINE_PATH
from servers.vasp_incar_profiles import INCAR_PROFILE_DEFAULTS as INCAR_PROFILE_DEFAULTS
from servers.vasp_incar_profiles import INCAR_PROFILES as INCAR_PROFILES
from servers.vasp_incar_profiles import POSTPROCESS_INPUTS as POSTPROCESS_INPUTS
from servers.vasp_incar_profiles import VASP_TASK_FAMILY_MATRIX as VASP_TASK_FAMILY_MATRIX
from servers.vasp_incar_profiles import _observed_monitor_log_text as _observed_monitor_log_text
from servers.vasp_incar_profiles import _snapshot_root_parser_log as _snapshot_root_parser_log
from servers.vasp_incar_profiles import (
    apply_profile_combination_rules as apply_profile_combination_rules,
)
from servers.vasp_incar_profiles import extract_runbook_profiles as extract_runbook_profiles
from servers.vasp_incar_profiles import float_or_none as float_or_none
from servers.vasp_incar_profiles import (
    infer_profile_from_runbook_argument as infer_profile_from_runbook_argument,
)
from servers.vasp_incar_profiles import normalize_incar_value as normalize_incar_value
from servers.vasp_incar_profiles import normalize_profile as normalize_profile
from servers.vasp_incar_profiles import read_runbook_argument as read_runbook_argument
from servers.vasp_incar_profiles import validate_incar_profile_text as validate_incar_profile_text
from servers.vasp_incar_profiles import vasp_validate_incar_profile as vasp_validate_incar_profile
from servers.vasp_input_checks import normalize_potential_family as normalize_potential_family
from servers.vasp_input_checks import normalize_potential_mapping as normalize_potential_mapping
from servers.vasp_input_checks import parse_potcar_symbols as parse_potcar_symbols
from servers.vasp_input_checks import render_incar as render_incar
from servers.vasp_input_checks import validate_kpoints_line_path as validate_kpoints_line_path
from servers.vasp_input_checks import vasp_kpoints_plan as vasp_kpoints_plan
from servers.vasp_input_checks import vasp_potcar_verify_order as vasp_potcar_verify_order
from servers.vasp_input_checks import vasp_validate_input_set as vasp_validate_input_set
from servers.vasp_input_compiler import (
    VaspkitConstraintExecutionError as VaspkitConstraintExecutionError,
)
from servers.vasp_input_compiler import _annotate_vaspkit_incar as _annotate_vaspkit_incar
from servers.vasp_input_compiler import (
    _cleanup_vaspkit_constraint_outputs as _cleanup_vaspkit_constraint_outputs,
)
from servers.vasp_input_compiler import (
    _publish_vasp_compiled_inputs as _publish_vasp_compiled_inputs,
)
from servers.vasp_input_compiler import _run_vaspkit_input_tasks as _run_vaspkit_input_tasks
from servers.vasp_input_compiler import _vasp_compiled_input_exists as _vasp_compiled_input_exists
from servers.vasp_input_compiler import _vaspkit_grid_mesh as _vaspkit_grid_mesh
from servers.vasp_input_compiler import (
    apply_selective_dynamics_policy_to_poscar as apply_selective_dynamics_policy_to_poscar,
)
from servers.vasp_input_compiler import poscar_geometry_matches as poscar_geometry_matches
from servers.vasp_input_compiler import vasp_input_bundle_compile as vasp_input_bundle_compile
from servers.vasp_input_compiler import vaspkit_constraint_menu as vaspkit_constraint_menu
from servers.vasp_input_compiler import vaspkit_constraint_readback as vaspkit_constraint_readback
from servers.vasp_input_compiler import verify_kpoints_expectation as verify_kpoints_expectation
from servers.vasp_input_contracts import (
    STRUCTURE_PACKAGE_REQUIRED_FAMILIES as STRUCTURE_PACKAGE_REQUIRED_FAMILIES,
)
from servers.vasp_input_contracts import VASP_CRITICAL_INCAR_PARAMS as VASP_CRITICAL_INCAR_PARAMS
from servers.vasp_input_contracts import VASP_FAMILY_REASON_PARAMS as VASP_FAMILY_REASON_PARAMS
from servers.vasp_input_contracts import (
    build_vasp_input_bundle_submit_handoff as build_vasp_input_bundle_submit_handoff,
)
from servers.vasp_input_contracts import (
    build_vasp_input_file_manifest as build_vasp_input_file_manifest,
)
from servers.vasp_input_contracts import (
    build_vasp_input_identity_manifest as build_vasp_input_identity_manifest,
)
from servers.vasp_input_contracts import (
    build_vasp_potcar_safe_handoff_summary as build_vasp_potcar_safe_handoff_summary,
)
from servers.vasp_input_contracts import (
    critical_vasp_reason_parameters as critical_vasp_reason_parameters,
)
from servers.vasp_input_contracts import normalize_incar_mapping as normalize_incar_mapping
from servers.vasp_input_contracts import normalize_reason_mapping as normalize_reason_mapping
from servers.vasp_input_contracts import (
    parameter_reason_source_gate as parameter_reason_source_gate,
)
from servers.vasp_input_contracts import (
    validate_manual_reproduction_contract as validate_manual_reproduction_contract,
)
from servers.vasp_input_contracts import (
    validate_vasp_input_identity_manifest as validate_vasp_input_identity_manifest,
)
from servers.vasp_input_contracts import (
    vasp_materialize_input_bundle as vasp_materialize_input_bundle,
)
from servers.vasp_input_contracts import (
    vasp_parameter_reason_coverage as vasp_parameter_reason_coverage,
)
from servers.vasp_neb_observation import VASP_NEB_PARSER_FILE_LIMITS as VASP_NEB_PARSER_FILE_LIMITS
from servers.vasp_neb_observation import VaspNebParserLogicalName as VaspNebParserLogicalName
from servers.vasp_neb_observation import (
    _blocked_neb_project_qualification as _blocked_neb_project_qualification,
)
from servers.vasp_neb_observation import _local_neb_parser_file as _local_neb_parser_file
from servers.vasp_neb_observation import _local_vasp_neb_observation as _local_vasp_neb_observation
from servers.vasp_neb_observation import _local_vasp_stderr_evidence as _local_vasp_stderr_evidence
from servers.vasp_neb_observation import (
    _monitor_log_to_neb_parser_file as _monitor_log_to_neb_parser_file,
)
from servers.vasp_neb_observation import _neb_harmonic_barriers as _neb_harmonic_barriers
from servers.vasp_neb_observation import (
    _neb_project_qualification_runtime_factory as _neb_project_qualification_runtime_factory,
)
from servers.vasp_neb_observation import (
    _neb_project_runtime_factory_from_environment as _neb_project_runtime_factory_from_environment,
)
from servers.vasp_neb_observation import (
    _remote_vasp_neb_observation as _remote_vasp_neb_observation,
)
from servers.vasp_neb_observation import _remote_vasp_neb_snapshot as _remote_vasp_neb_snapshot
from servers.vasp_neb_observation import (
    _resolve_vasp_neb_parser_input as _resolve_vasp_neb_parser_input,
)
from servers.vasp_neb_observation import (
    _resolved_remote_image_workdirs as _resolved_remote_image_workdirs,
)
from servers.vasp_neb_observation import _resolved_remote_neb_root as _resolved_remote_neb_root
from servers.vasp_neb_observation import (
    _snapshot_runtime_fatal_evidence as _snapshot_runtime_fatal_evidence,
)
from servers.vasp_neb_observation import (
    _trusted_remote_vasp_workdir as _trusted_remote_vasp_workdir,
)
from servers.vasp_neb_observation import prepare_neb_ts_frequency as prepare_neb_ts_frequency
from servers.vasp_neb_observation import vasp_neb_check as vasp_neb_check
from servers.vasp_neb_observation import vasp_neb_qualify_barrier as vasp_neb_qualify_barrier
from servers.vasp_neb_observation import vasp_neb_qualify_project as vasp_neb_qualify_project
from servers.vasp_neb_observation import vasp_parse_neb as vasp_parse_neb
from servers.vasp_neb_preparation import (
    issue_vasp_neb_continuation_submission as issue_vasp_neb_continuation_submission,
)
from servers.vasp_neb_preparation import (
    prepare_vasp_neb_continuation_submission as prepare_vasp_neb_continuation_submission,
)
from servers.vasp_neb_preparation import stage_vasp_neb_continuation as stage_vasp_neb_continuation
from servers.vasp_neb_preparation import (
    vasp_neb_input_consistency_gate as vasp_neb_input_consistency_gate,
)
from servers.vasp_output_routes import build_postprocess_route as build_postprocess_route
from servers.vasp_output_routes import parse_aimd_result as parse_aimd_result
from servers.vasp_output_routes import parse_dos_band_result as parse_dos_band_result
from servers.vasp_output_routes import parse_doscar as parse_doscar
from servers.vasp_output_routes import parse_eigenval as parse_eigenval
from servers.vasp_output_routes import parse_elastic_eos_result as parse_elastic_eos_result
from servers.vasp_output_routes import parse_family_output as parse_family_output
from servers.vasp_output_routes import parse_floats as parse_floats
from servers.vasp_output_routes import parse_last_match_float as parse_last_match_float
from servers.vasp_output_routes import parse_max_force as parse_max_force
from servers.vasp_output_routes import parse_neb_dat as parse_neb_dat
from servers.vasp_output_routes import parse_neb_result as parse_neb_result
from servers.vasp_output_routes import parse_oszicar_md as parse_oszicar_md
from servers.vasp_output_routes import parse_phonon_result as parse_phonon_result
from servers.vasp_output_routes import parse_phonopy_frequencies as parse_phonopy_frequencies
from servers.vasp_output_routes import parse_poscar_atom_count as parse_poscar_atom_count
from servers.vasp_output_routes import parse_poscar_counts as parse_poscar_counts
from servers.vasp_output_routes import parse_procar_summary as parse_procar_summary
from servers.vasp_output_routes import parse_stress_kb as parse_stress_kb
from servers.vasp_output_routes import parse_vaspkit_band_centers as parse_vaspkit_band_centers
from servers.vasp_output_routes import parse_xdatcar_steps as parse_xdatcar_steps
from servers.vasp_output_routes import postprocess_tool_ready as postprocess_tool_ready
from servers.vasp_output_routes import truthy as truthy
from servers.vasp_output_routes import vasp_parse_aimd as vasp_parse_aimd
from servers.vasp_output_routes import vasp_parse_dos_band as vasp_parse_dos_band
from servers.vasp_output_routes import vasp_parse_phonon as vasp_parse_phonon
from servers.vasp_output_routes import vasp_postprocess_route as vasp_postprocess_route
from servers.vasp_parser_snapshots import _remote_parser_result as _remote_parser_result
from servers.vasp_parser_snapshots import _remote_parser_snapshot as _remote_parser_snapshot
from servers.vasp_parser_snapshots import local_vasp_parser_input as local_vasp_parser_input
from servers.vasp_parser_snapshots import (
    project_local_vasp_parser_result as project_local_vasp_parser_result,
)
from servers.vasp_parser_snapshots import vasp_parse_dos_curves as vasp_parse_dos_curves
from servers.vasp_parser_snapshots import vasp_parse_oszicar as vasp_parse_oszicar
from servers.vasp_potcar import _assemble_local_potcar as _assemble_local_potcar
from servers.vasp_potcar import generate_potcar_default as generate_potcar_default
from servers.vasp_potcar import generate_remote_potcar_default as generate_remote_potcar_default
from servers.vasp_potcar import summarize_remote_process_output as summarize_remote_process_output
from servers.vasp_qualification import (
    build_vasp_result_qualification_gate as build_vasp_result_qualification_gate,
)
from servers.vasp_qualification import vasp_acceptance_by_family as vasp_acceptance_by_family
from servers.vasp_qualification import vasp_output_present as vasp_output_present
from servers.vasp_qualification import vasp_real_adsorption_qualify as vasp_real_adsorption_qualify
from servers.vasp_recommendations import (
    _recommend_adsorbate_vibration as _recommend_adsorbate_vibration,
)
from servers.vasp_recommendations import _recommend_magnetic_order as _recommend_magnetic_order
from servers.vasp_recommendations import (
    infer_vasp_recommend_system_type as infer_vasp_recommend_system_type,
)
from servers.vasp_recommendations import (
    recommend_aimd_temperature_schedule as recommend_aimd_temperature_schedule,
)
from servers.vasp_recommendations import (
    vasp_recommend_incar_settings as vasp_recommend_incar_settings,
)
from servers.vasp_recommendations import (
    vasp_recommend_kpoints_settings as vasp_recommend_kpoints_settings,
)
from servers.vasp_recommendations import (
    vasp_recommend_selective_dynamics as vasp_recommend_selective_dynamics,
)
from servers.vasp_recommendations import (
    vasp_recommend_structure_summary as vasp_recommend_structure_summary,
)
from servers.vasp_recommendations import (
    vasp_recommend_task_settings as vasp_recommend_task_settings,
)
from servers.vasp_recommendations import (
    vasp_recommendation_evidence_refs as vasp_recommendation_evidence_refs,
)
from servers.vasp_recommendations import vasp_task_family_matrix as vasp_task_family_matrix
from servers.vasp_recovery import apply_vasp_restart_ops as apply_vasp_restart_ops
from servers.vasp_recovery import build_remote_restart_script as build_remote_restart_script
from servers.vasp_recovery import choose_restart_action as choose_restart_action
from servers.vasp_recovery import classify_restart_mode as classify_restart_mode
from servers.vasp_recovery import execute_remote_restart_plan as execute_remote_restart_plan
from servers.vasp_recovery import explicit_kpoints_mesh as explicit_kpoints_mesh
from servers.vasp_recovery import (
    has_same_workdir_restart_evidence as has_same_workdir_restart_evidence,
)
from servers.vasp_recovery import normalize_vasp_resource_hints as normalize_vasp_resource_hints
from servers.vasp_recovery import prepare_vasp_restart as prepare_vasp_restart
from servers.vasp_recovery import prepare_vasp_restart_local as prepare_vasp_restart_local
from servers.vasp_recovery import prepare_vasp_restart_remote as prepare_vasp_restart_remote
from servers.vasp_recovery import remote_incar_update_lines as remote_incar_update_lines
from servers.vasp_recovery import replace_snapshot_prefix as replace_snapshot_prefix
from servers.vasp_recovery import update_incar_settings as update_incar_settings
from servers.vasp_recovery import vasp_recovery_advice as vasp_recovery_advice
from servers.vasp_recovery import vasp_restart_observed_files as vasp_restart_observed_files
from servers.vasp_recovery import vasp_restart_plan as vasp_restart_plan
from servers.vasp_recovery import vasp_task_dependency_dag_check as vasp_task_dependency_dag_check
from servers.vasp_runtime_profile import load_main_python_packages as load_main_python_packages
from servers.vasp_runtime_profile import vasp_profile as vasp_profile
from servers.vasp_runtime_profile import vasp_remote_version_smoke as vasp_remote_version_smoke
from servers.vasp_services import (
    _blocked_vasp_submission_payload as _blocked_vasp_submission_payload,
)
from servers.vasp_services import _vasp_submission_service as _vasp_submission_service
from servers.vasp_services import (
    _vasp_submission_service_factory as _vasp_submission_service_factory,
)
from servers.vasp_services import (
    _vasp_submission_service_factory_from_environment as _vasp_submission_service_factory_from_environment,
)
from servers.vasp_services import _VaspSubmissionResultPort as _VaspSubmissionResultPort
from servers.vasp_services import _VaspSubmissionServicePort as _VaspSubmissionServicePort
from servers.vasp_services import (
    configure_vasp_submission_service as configure_vasp_submission_service,
)
from servers.vasp_services import (
    configure_vasp_submission_service_factory as configure_vasp_submission_service_factory,
)
from servers.vasp_services import submit_canonical_vasp_task as submit_canonical_vasp_task
from servers.vasp_submission_nodes import build_vasp_sbatch_command as build_vasp_sbatch_command
from servers.vasp_submission_nodes import (
    build_vasp_submit_provenance as build_vasp_submit_provenance,
)
from servers.vasp_submission_nodes import (
    collect_vasp_scheduler_snapshot as collect_vasp_scheduler_snapshot,
)
from servers.vasp_submission_nodes import parse_sbatch_job_id as parse_sbatch_job_id
from servers.vasp_submission_nodes import partition_matches_node_cpus as partition_matches_node_cpus
from servers.vasp_submission_nodes import poscar_symbols as poscar_symbols
from servers.vasp_submission_nodes import select_vasp_partition as select_vasp_partition
from servers.vasp_submission_nodes import select_vasp_submit_node as select_vasp_submit_node
from servers.vasp_submission_nodes import utc_now_iso as utc_now_iso
from servers.vasp_submission_nodes import vasp_active_submit_conflict as vasp_active_submit_conflict
from servers.vasp_submission_nodes import (
    vasp_canonical_directory_check as vasp_canonical_directory_check,
)
from servers.vasp_submission_nodes import vasp_cost_queue_strategy as vasp_cost_queue_strategy
from servers.vasp_submission_nodes import vasp_job_name as vasp_job_name
from servers.vasp_submission_nodes import vasp_submit_boundary as vasp_submit_boundary
from servers.vasp_submission_nodes import (
    write_remote_vasp_provenance as write_remote_vasp_provenance,
)
from servers.vasp_submit_authorization import (
    validate_vasp_continuation_staging_authorization as validate_vasp_continuation_staging_authorization,
)
from servers.vasp_submit_authorization import (
    validate_vasp_mutation_authorization as validate_vasp_mutation_authorization,
)
from servers.vasp_submit_input_gates import (
    adsorption_submit_contract_problems as adsorption_submit_contract_problems,
)
from servers.vasp_submit_input_gates import (
    build_vasp_chain_consistency_gate as build_vasp_chain_consistency_gate,
)
from servers.vasp_submit_input_gates import (
    build_vasp_submit_chain_consistency_gate as build_vasp_submit_chain_consistency_gate,
)
from servers.vasp_submit_input_gates import (
    build_vasp_submit_decision_source_gate as build_vasp_submit_decision_source_gate,
)
from servers.vasp_submit_input_gates import (
    build_vasp_submit_input_bundle_gate as build_vasp_submit_input_bundle_gate,
)
from servers.vasp_submit_input_gates import (
    build_vasp_submit_parameter_reason_gate as build_vasp_submit_parameter_reason_gate,
)
from servers.vasp_submit_input_gates import (
    build_vasp_submit_structure_package_gate as build_vasp_submit_structure_package_gate,
)
from servers.vasp_submit_input_gates import (
    build_vasp_submit_structure_preflight_gate as build_vasp_submit_structure_preflight_gate,
)
from servers.vasp_submit_input_gates import (
    compact_vasp_input_bundle_summary as compact_vasp_input_bundle_summary,
)
from servers.vasp_submit_input_gates import (
    compact_vasp_potcar_summary as compact_vasp_potcar_summary,
)
from servers.vasp_submit_input_gates import (
    compact_vasp_structure_package_summary as compact_vasp_structure_package_summary,
)
from servers.vasp_submit_input_gates import ref_chain_key as ref_chain_key
from servers.vasp_submit_input_gates import summary_dict as summary_dict
from servers.vasp_submit_input_gates import (
    validate_vasp_input_manifest_against_workdir as validate_vasp_input_manifest_against_workdir,
)
from servers.vasp_submit_input_gates import (
    verify_vasp_input_bundle_summary as verify_vasp_input_bundle_summary,
)
from servers.vasp_submit_input_gates import (
    verify_vasp_potcar_safe_summary as verify_vasp_potcar_safe_summary,
)
from servers.vasp_submit_input_gates import (
    verify_vasp_structure_package_summary as verify_vasp_structure_package_summary,
)
from servers.vasp_submit_preflight import (
    _preflight_vasp_submission_strategy as _preflight_vasp_submission_strategy,
)
from servers.vasp_submit_preflight import build_vasp_submit_preflight as build_vasp_submit_preflight
from servers.vasp_submit_preflight import (
    preflight_vasp_submission_strategy as preflight_vasp_submission_strategy,
)
from servers.vasp_values import WINDOWS_PATHS as WINDOWS_PATHS
from servers.vasp_values import file_sha256_ref as file_sha256_ref
from servers.vasp_values import is_absolute_remote_path as is_absolute_remote_path
from servers.vasp_values import is_remote_backend as is_remote_backend
from servers.vasp_values import join_path as join_path
from servers.vasp_values import path_display as path_display
from servers.vasp_values import path_name as path_name
from servers.vasp_values import path_parent as path_parent
from servers.vasp_values import path_redacted as path_redacted
from servers.vasp_values import resolve_vasp_backend as resolve_vasp_backend
from servers.vasp_values import slugify_logical_task_id as slugify_logical_task_id
from servers.vasp_values import stable_json_hash as stable_json_hash


def vasp_submit_chain_schema_properties() -> JsonDict:
    return catalog_vasp_submit_chain_schema_properties({})


def vasp_submission_locator_schema_properties() -> JsonDict:
    return catalog_vasp_submission_locator_schema_properties({})


def vasp_neb_parser_schema_properties() -> JsonDict:
    return catalog_vasp_neb_parser_schema_properties({})


def tools() -> list[ToolSpec]:
    return catalog_tools(
        {
            "classify_vasp_campaign": classify_vasp_campaign,
            "classify_vasp_campaign_dag": classify_vasp_campaign_dag,
            "diagnose_vasp_stage_failure": diagnose_vasp_stage_failure,
            "generate_potcar_default": generate_potcar_default,
            "issue_vasp_neb_continuation_submission": issue_vasp_neb_continuation_submission,
            "monitor_vasp_campaign_readonly": monitor_vasp_campaign_readonly,
            "parse_elastic_eos_result": parse_elastic_eos_result,
            "preflight_vasp_submission_strategy": preflight_vasp_submission_strategy,
            "prepare_vasp_neb_continuation_submission": prepare_vasp_neb_continuation_submission,
            "prepare_vasp_restart": prepare_vasp_restart,
            "stage_vasp_neb_continuation": stage_vasp_neb_continuation,
            "submit_canonical_vasp_task": submit_canonical_vasp_task,
            "vasp_acceptance_by_family": vasp_acceptance_by_family,
            "vasp_acceptance_check": vasp_acceptance_check,
            "vasp_canonical_directory_check": vasp_canonical_directory_check,
            "vasp_charge_post_check": vasp_charge_post_check,
            "vasp_compute_task_audit": vasp_compute_task_audit,
            "vasp_cost_queue_strategy": vasp_cost_queue_strategy,
            "vasp_diagnose_convergence": vasp_diagnose_convergence,
            "vasp_family_result": vasp_family_result,
            "vasp_input_bundle_compile": vasp_input_bundle_compile,
            "vasp_kpoints_plan": vasp_kpoints_plan,
            "vasp_materialize_input_bundle": vasp_materialize_input_bundle,
            "vasp_neb_check": vasp_neb_check,
            "vasp_neb_input_consistency_gate": vasp_neb_input_consistency_gate,
            "vasp_neb_qualify_barrier": vasp_neb_qualify_barrier,
            "vasp_neb_qualify_project": vasp_neb_qualify_project,
            "vasp_parameter_reason_coverage": vasp_parameter_reason_coverage,
            "vasp_parse_aimd": vasp_parse_aimd,
            "vasp_parse_dos_band": vasp_parse_dos_band,
            "vasp_parse_dos_curves": vasp_parse_dos_curves,
            "vasp_parse_neb": vasp_parse_neb,
            "vasp_parse_oszicar": vasp_parse_oszicar,
            "vasp_parse_outcar_summary": vasp_parse_outcar_summary,
            "vasp_parse_phonon": vasp_parse_phonon,
            "vasp_parse_vasprun": vasp_parse_vasprun,
            "vasp_postprocess_route": vasp_postprocess_route,
            "vasp_potcar_verify_order": vasp_potcar_verify_order,
            "vasp_profile": vasp_profile,
            "vasp_real_adsorption_qualify": vasp_real_adsorption_qualify,
            "vasp_recommend_task_settings": vasp_recommend_task_settings,
            "vasp_recovery_advice": vasp_recovery_advice,
            "vasp_remote_version_smoke": vasp_remote_version_smoke,
            "vasp_restart_plan": vasp_restart_plan,
            "vasp_rule_catalog": vasp_rule_catalog,
            "vasp_soc_magnetism_check": vasp_soc_magnetism_check,
            "vasp_task_dependency_dag_check": vasp_task_dependency_dag_check,
            "vasp_task_family_check": vasp_task_family_check,
            "vasp_task_family_matrix": vasp_task_family_matrix,
            "vasp_task_readiness_audit": vasp_task_readiness_audit,
            "vasp_validate_incar_profile": vasp_validate_incar_profile,
            "vasp_validate_input_set": vasp_validate_input_set,
        }
    )
