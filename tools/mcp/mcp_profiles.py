"""Published MCP servers, profiles and discovery selections."""
from __future__ import annotations

import os

SERVER_CHOICES = [
    "compute",
    "design-kb",
    "legacy-reuse",
    "local-runtime",
    "wsl-runtime",
    "remote-cluster",
    "remote-transfer",
    "vaspkit-vtst",
    "authorization",
    "repair-verify",
    "vasp",
    "structure",
    "defect",
    "electronic-post",
    "visualization",
    "gaussian",
    "md-engine",
    "md-analysis",
    "ml-data",
    "mlip",
    "literature-source",
    "codex-ops",
    "services",
    "ml-train",
    "knowledge-claim",
    "report-render",
    "notebook-experiment",
    "qc-workflow",
    "reaction-profile",
    "spectroscopy",
    "method-advisor",
]


SERVER_MODULES = {
    "authorization": "authorization",
    "repair-verify": "repair_verify",
    "vasp": "vasp",
    "structure": "structure",
    "defect": "defect",
    "electronic-post": "electronic_post",
    "visualization": "visualization",
    "gaussian": "gaussian",
    "md-engine": "md_engine",
    "md-analysis": "md_analysis",
    "ml-data": "ml_data",
    "mlip": "mlip",
    "literature-source": "literature_source",
    "codex-ops": "codex_ops",
    "services": "services",
    "ml-train": "ml_train",
    "knowledge-claim": "knowledge_claim",
    "report-render": "report_render",
    "notebook-experiment": "notebook_experiment",
    "qc-workflow": "qc_workflow",
    "reaction-profile": "reaction_profile",
    "spectroscopy": "spectroscopy",
    "method-advisor": "method_advisor",
}


MCP_PROTOCOL_VERSION = "0.1.0"


REGISTERED_RECIPE_IDS = (
    "vasp.collect-analyze.v1",
    "vasp.structure-screening.v1",
    "vasp.adsorbate-structure-screening.v1",
    "vasp.candidate-lifecycle.v1",
    "vasp.neb-lifecycle.v1",
    "gaussian.lifecycle.v1",
    "md.gromacs-lifecycle.v1",
    "ml.random-forest-compute.v1",
    "vasp.phonon-lifecycle.v1",
    "vasp.elastic-lifecycle.v1",
    "vasp.defect-lifecycle.v1",
    "vasp.adsorption-screening-lifecycle.v1",
)


_REQUEST_CONTEXT_BINDING_TOOLS = frozenset(
    {
        "chem_compute_project_submit",
        "chem_compute_background_monitor",
        "chem_compute_real_run_submit",
        "chem_compute_project_batch",
        "chem_compute_project_advance",
    }
)


_DIRECT_SLURM_SUBMIT_TOOLS = frozenset(
    {
        "remote_submit_gaussian_slurm",
        "remote_submit_canonical_gaussian_task",
        "gaussian_remote_slurm_smoke",
        "remote_submit_gaussian_batch_from_manifest",
        "gaussian_submit_ready_task",
        "gaussian_submit_ready_batch",
        "gaussian_prepare_and_submit_missing_tasks",
        "submit_canonical_vasp_task",
        "remote_submit_canonical_vasp_task",
        "md_engine_gromacs_run",
        "daily_vasp_submit",
        "daily_gaussian_submit",
    }
)


MCP_DISCOVERY_DETAILS = ("summary", "full", "index")


MCP_DISCOVERY_SUMMARY_MAX_ENUM_VALUES = 12


MCP_DISCOVERY_SUMMARY_MAX_PROPERTIES = 64


MCP_DISCOVERY_STAGE_TOOLS = {
    "modeling": frozenset({
        "chem_compute_project_structure_screen",
        "structure_build_bulk_with_ase", "structure_build_slab", "structure_build_interface",
        "structure_build_adsorption_sites", "structure_build_surface_adsorbate",
        "vasp_modeling_slab_candidates", "vasp_modeling_adsorption_sites",
        "vasp_modeling_adsorbate_candidates", "vasp_modeling_preoptimize_candidates",
        "vasp_modeling_structure_screen_preview", "vasp_modeling_supercell",
    }),
    "prepare": frozenset({
        "chem_compute_project_prepare", "chem_compute_project_advance",
        "chem_compute_project_recover",
        "chem_compute_text_input_hygiene", "structure_review_vasp",
        "structure_scientific_preflight_by_task_family", "vasp_input_bundle_compile",
        "vasp_validate_input_set", "vasp_task_family_check", "vasp_compute_task_audit",
        "vasp_task_readiness_audit", "preflight_vasp_submission_strategy", "prepare_vasp_restart",
        "remote_cluster_profile", "remote_node_status", "remote_stage_vasp_input_bundle",
        "remote_jobsub",
        "remote_stage_gaussian_bundle", "gaussian_render_input", "gaussian_audit_input",
        "gaussian_audit_modredundant", "md_system_preflight", "md_engine_gromacs_run",
        "ml_train_prepare_training_manifest",
        "ml_train_prepare_vasp_candidate", "ml_train_prepare_inputs",
    }),
    "submit": frozenset({
        "chem_compute_project_submit", "chem_compute_project_reconcile",
        "remote_jobsub",
        "remote_submit_canonical_vasp_task", "submit_canonical_vasp_task",
        "issue_vasp_neb_continuation_submission", "remote_submit_gaussian_slurm",
        "remote_submit_canonical_gaussian_task", "gaussian_submit_ready_task",
        "md_engine_gromacs_run", "ml_train_submit_vasp_state",
    }),
    "monitor": frozenset({
        "chem_compute_project_status", "chem_compute_project_tasks", "chem_compute_background_monitor",
        "chem_compute_project_adopt", "chem_compute_project_recover", "chem_compute_project_reconcile",
        "chem_compute_project_cancel",
        "chem_compute_project_adjust_queue", "remote_slurm_queue", "remote_job_detail",
        "remote_vasp_progress", "remote_vasp_monitor_snapshot", "monitor_vasp_campaign_readonly",
        "remote_gaussian_status", "remote_gaussian_progress", "md_engine_gromacs_run",
        "ml_train_inspect_metrics",
    }),
    "collect": frozenset({
        "chem_compute_project_collect", "remote_collect_vasp_artifacts",
        "remote_collect_gaussian_outputs", "transfer_collect_task_artifacts_with_hash",
        "md_engine_gromacs_run",
        "ml_train_prepare_published_state_collection", "ml_train_prepare_materialized_state_collection",
    }),
    "analyze": frozenset({
        "chem_compute_project_analyze", "chem_compute_project_vasp_assess",
        "vasp_parse_oszicar", "vasp_parse_outcar_summary", "vasp_parse_vasprun",
        "vasp_acceptance_by_family", "vasp_diagnose_convergence", "vasp_postprocess_route",
        "gaussian_parse_with_cclib", "gaussian_parse_log_summary", "gaussian_gate_minimum",
        "md_engine_gromacs_run", "md_analysis_energy_table", "md_analysis_rdf_from_distances",
        "md_analysis_diffusion_from_msd",
        "ml_train_evaluate_predictions", "ml_train_validate_ranking",
    }),
}


DAILY_COMPUTE_TOOL_NAMES = frozenset(
    {
        "chem_compute_list_servers",
        "chem_compute_list_tools",
        "chem_compute_call_tool",
        "chem_compute_mp_status",
        "chem_compute_mp_search",
        "chem_compute_mp_fetch",
        "chem_compute_mp_fetch_many",
        "chem_compute_mp_fetch_all",
        "chem_compute_mp_get_phase_diagram_from_elements",
        "chem_compute_project_prepare",
        "chem_compute_project_structure_screen",
        "chem_compute_project_submit",
        "chem_compute_project_status",
        "chem_compute_project_collect",
        "chem_compute_project_analyze",
        "chem_compute_project_adopt",
        "chem_compute_project_recover",
        "chem_compute_project_reconcile",
        "chem_compute_project_cancel",
        "chem_compute_project_adjust_queue",
        "chem_compute_project_workflow",
        "chem_compute_project_batch",
        "chem_compute_project_tasks",
        "chem_compute_project_rebuild_projection",
        "chem_compute_real_run_record",
        "chem_compute_real_run_qualify",
        "chem_compute_research_orchestrate",
        "chem_compute_research_list_plans",
        "chem_compute_research_replan",
        "chem_compute_research_continue",
        "chem_compute_background_monitor",
    }
)


def compute_tool_profile() -> str:
    profile = (os.environ.get("CHEM_COMPUTE_TOOL_PROFILE") or "full").strip().lower()
    return profile if profile in {"full", "daily"} else "full"


PROJECT_FACADE_CONTRACT_VERSION = "chem.mcp.project-facade.v1"
