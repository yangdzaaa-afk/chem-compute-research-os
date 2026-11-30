"""Stable, read-only projection models for the local research workbench.

The workbench consumes this projection rather than engine-specific objects.  A
projection may be refreshed with partial results while preserving prior points,
task summaries, and source references.
"""

from __future__ import annotations

from chem_compute_ops.workbench_projection_merge import (
    _coerce_projection as _coerce_projection,
)
from chem_compute_ops.workbench_projection_merge import (
    _merge_by_id as _merge_by_id,
)
from chem_compute_ops.workbench_projection_merge import (
    _merge_energy_series as _merge_energy_series,
)
from chem_compute_ops.workbench_projection_merge import (
    _merge_figure_series as _merge_figure_series,
)
from chem_compute_ops.workbench_projection_merge import (
    _merge_figures as _merge_figures,
)
from chem_compute_ops.workbench_projection_merge import (
    _merge_raw_results as _merge_raw_results,
)
from chem_compute_ops.workbench_projection_merge import (
    _merge_versioned as _merge_versioned,
)
from chem_compute_ops.workbench_projection_merge import (
    _versioned_id as _versioned_id,
)
from chem_compute_ops.workbench_projection_merge import (
    coerce_workbench_projection as coerce_workbench_projection,
)
from chem_compute_ops.workbench_projection_merge import (
    merge_workbench_projection as merge_workbench_projection,
)
from chem_compute_ops.workbench_projection_models import (
    _IDENTITY_DRIFT_REASON as _IDENTITY_DRIFT_REASON,
)
from chem_compute_ops.workbench_projection_models import (
    _IDENTITY_DRIFT_WARNING as _IDENTITY_DRIFT_WARNING,
)
from chem_compute_ops.workbench_projection_models import (
    _MAX_LIST_ITEMS as _MAX_LIST_ITEMS,
)
from chem_compute_ops.workbench_projection_models import (
    _MAX_RAW_RESULTS as _MAX_RAW_RESULTS,
)
from chem_compute_ops.workbench_projection_models import (
    _MAX_TEXT_LENGTH as _MAX_TEXT_LENGTH,
)
from chem_compute_ops.workbench_projection_models import (
    FIGURE_CAPABILITY_REGISTRY as FIGURE_CAPABILITY_REGISTRY,
)
from chem_compute_ops.workbench_projection_models import (
    FIGURE_CAPABILITY_REGISTRY_VERSION as FIGURE_CAPABILITY_REGISTRY_VERSION,
)
from chem_compute_ops.workbench_projection_models import (
    QUALIFICATION_BASIS_SCHEMA_VERSION as QUALIFICATION_BASIS_SCHEMA_VERSION,
)
from chem_compute_ops.workbench_projection_models import (
    RESULT_EXPLANATION_SCHEMA_VERSION as RESULT_EXPLANATION_SCHEMA_VERSION,
)
from chem_compute_ops.workbench_projection_models import (
    WORKBENCH_PROJECTION_RELATIVE_PATH as WORKBENCH_PROJECTION_RELATIVE_PATH,
)
from chem_compute_ops.workbench_projection_models import (
    ResearchWorkbenchProjection as ResearchWorkbenchProjection,
)
from chem_compute_ops.workbench_projection_models import (
    ResultState as ResultState,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchEnergyPoint as WorkbenchEnergyPoint,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchEnergySeries as WorkbenchEnergySeries,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchFigure as WorkbenchFigure,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchFigurePoint as WorkbenchFigurePoint,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchFigureSeries as WorkbenchFigureSeries,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchQualificationBasis as WorkbenchQualificationBasis,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchQualificationDiagnostic as WorkbenchQualificationDiagnostic,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchReference as WorkbenchReference,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchResultExplanation as WorkbenchResultExplanation,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchStage as WorkbenchStage,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchStructure as WorkbenchStructure,
)
from chem_compute_ops.workbench_projection_models import (
    WorkbenchTask as WorkbenchTask,
)
from chem_compute_ops.workbench_projection_models import (
    figure_capability_registry as figure_capability_registry,
)
from chem_compute_ops.workbench_projection_text import (
    _analysis_warnings as _analysis_warnings,
)
from chem_compute_ops.workbench_projection_text import (
    _as_list as _as_list,
)
from chem_compute_ops.workbench_projection_text import (
    _identifier as _identifier,
)
from chem_compute_ops.workbench_projection_text import (
    _merge_action_handoffs as _merge_action_handoffs,
)
from chem_compute_ops.workbench_projection_text import (
    _merge_messages as _merge_messages,
)
from chem_compute_ops.workbench_projection_text import (
    _merge_refs as _merge_refs,
)
from chem_compute_ops.workbench_projection_text import (
    _next_actions as _next_actions,
)
from chem_compute_ops.workbench_projection_text import (
    _real_evidence_reference as _real_evidence_reference,
)
from chem_compute_ops.workbench_projection_text import (
    _replace_by_id as _replace_by_id,
)
from chem_compute_ops.workbench_projection_text import (
    _result_status as _result_status,
)
from chem_compute_ops.workbench_projection_text import (
    _safe_action_handoffs as _safe_action_handoffs,
)
from chem_compute_ops.workbench_projection_text import (
    _safe_messages as _safe_messages,
)
from chem_compute_ops.workbench_projection_text import (
    _safe_reference as _safe_reference,
)
from chem_compute_ops.workbench_projection_text import (
    _safe_text as _safe_text,
)
from chem_compute_ops.workbench_projection_text import (
    _stable_id as _stable_id,
)
from chem_compute_ops.workbench_projection_text import (
    _status_label as _status_label,
)
from chem_compute_ops.workbench_projection_text import (
    _utc_now as _utc_now,
)
from chem_compute_ops.workbench_result_figures import (
    _dos_plot_figures as _dos_plot_figures,
)
from chem_compute_ops.workbench_result_figures import (
    _gaussian_geometry_figures as _gaussian_geometry_figures,
)
from chem_compute_ops.workbench_result_figures import (
    _md_sampling_figures as _md_sampling_figures,
)
from chem_compute_ops.workbench_result_figures import (
    _numeric_figures as _numeric_figures,
)
from chem_compute_ops.workbench_result_figures import (
    _xvg_plot_figures as _xvg_plot_figures,
)
from chem_compute_ops.workbench_result_notes import WorkbenchResultNote as WorkbenchResultNote
from chem_compute_ops.workbench_result_qualification import (
    _QUALIFICATION_RANK as _QUALIFICATION_RANK,
)
from chem_compute_ops.workbench_result_qualification import (
    _RESULT_EXPLANATION_TEXT as _RESULT_EXPLANATION_TEXT,
)
from chem_compute_ops.workbench_result_qualification import (
    _build_qualification_basis as _build_qualification_basis,
)
from chem_compute_ops.workbench_result_qualification import (
    _build_result_explanation as _build_result_explanation,
)
from chem_compute_ops.workbench_result_qualification import (
    _ceiling_rank as _ceiling_rank,
)
from chem_compute_ops.workbench_result_qualification import (
    _derive_result_explanation as _derive_result_explanation,
)
from chem_compute_ops.workbench_result_qualification import (
    _derive_result_state as _derive_result_state,
)
from chem_compute_ops.workbench_result_qualification import (
    _projection_blockers as _projection_blockers,
)
from chem_compute_ops.workbench_result_qualification import (
    _projection_diagnostic_details as _projection_diagnostic_details,
)
from chem_compute_ops.workbench_result_qualification import (
    _projection_diagnostics as _projection_diagnostics,
)
from chem_compute_ops.workbench_result_qualification import (
    _projection_result_state as _projection_result_state,
)
from chem_compute_ops.workbench_result_qualification import (
    _qualification_basis_status as _qualification_basis_status,
)
from chem_compute_ops.workbench_result_qualification import (
    _qualification_basis_summary as _qualification_basis_summary,
)
from chem_compute_ops.workbench_result_qualification import (
    _qualification_ceiling as _qualification_ceiling,
)
from chem_compute_ops.workbench_result_qualification import (
    _qualification_diagnostic as _qualification_diagnostic,
)
from chem_compute_ops.workbench_result_qualification import (
    _qualification_missing_checks as _qualification_missing_checks,
)
from chem_compute_ops.workbench_result_qualification import (
    _trusted_engineering_assessment as _trusted_engineering_assessment,
)
from chem_compute_ops.workbench_result_values import (
    _action_label as _action_label,
)
from chem_compute_ops.workbench_result_values import (
    _free_energy_points as _free_energy_points,
)
from chem_compute_ops.workbench_result_values import (
    _identity_binding_drift as _identity_binding_drift,
)
from chem_compute_ops.workbench_result_values import (
    _numeric_result_rows as _numeric_result_rows,
)
from chem_compute_ops.workbench_result_values import (
    _observation_identifier as _observation_identifier,
)
from chem_compute_ops.workbench_result_values import (
    _observation_reference as _observation_reference,
)
from chem_compute_ops.workbench_result_values import (
    _operation_status as _operation_status,
)
from chem_compute_ops.workbench_result_values import (
    _operation_structures as _operation_structures,
)
from chem_compute_ops.workbench_result_values import (
    _output_binding as _output_binding,
)
from chem_compute_ops.workbench_result_values import (
    _portable_file_identity as _portable_file_identity,
)
from chem_compute_ops.workbench_result_values import (
    _project_status as _project_status,
)
from chem_compute_ops.workbench_result_values import (
    _result_scheduler_details as _result_scheduler_details,
)
from chem_compute_ops.workbench_result_values import (
    _scheduler_result_rows as _scheduler_result_rows,
)
from chem_compute_ops.workbench_result_values import (
    _source_id as _source_id,
)
from chem_compute_ops.workbench_result_values import (
    _stage_status as _stage_status,
)
from chem_compute_ops.workbench_vasp_figures import (
    _vasp_electronic_figures as _vasp_electronic_figures,
)
from chem_compute_ops.workbench_vasp_figures import (
    _vasp_force_figures as _vasp_force_figures,
)
from chem_compute_ops.workbench_vasp_figures import (
    _vasp_ionic_figures as _vasp_ionic_figures,
)
from chem_compute_ops.workbench_vasp_figures import (
    _vasp_temperature_figures as _vasp_temperature_figures,
)

__all__ = [
    "ResearchWorkbenchProjection",
    "WorkbenchEnergyPoint",
    "WorkbenchEnergySeries",
    "WorkbenchFigure",
    "WorkbenchFigurePoint",
    "WorkbenchFigureSeries",
    "WorkbenchReference",
    "WorkbenchStage",
    "WorkbenchStructure",
    "WorkbenchTask",
    "coerce_workbench_projection",
    "merge_workbench_projection",
]
