"""VASP engine plugin package."""

from chem_compute_vasp.input_compile import (
    VaspFinalInputMaterializationPreflight,
    VaspInputMaterializationAuthorizationPreview,
    VaspInputMaterializationReadiness,
    VaspInputPreviewReceipt,
    VaspInputPreviewRequest,
    VaspInputTextPreview,
    build_vasp_final_input_materialization_preflight,
    build_vasp_preview_materialized_input_bundle,
    compile_vasp_input_preview,
    evaluate_vasp_input_materialization_readiness,
    preview_vasp_input_materialization_authorization,
)
from chem_compute_vasp.plugin import VASP_DRY_RUN_METHOD_PROFILE, VaspEngine, create_vasp_engine
from chem_compute_vasp.task_families import (
    ForbiddenSideEffectError,
    QualificationBoundaryError,
    VaspTaskFamily,
    VaspTaskFamilyDecision,
    VaspTaskFamilyIntakeRequest,
    classify_vasp_task_family,
)

__all__ = [
    "VASP_DRY_RUN_METHOD_PROFILE",
    "ForbiddenSideEffectError",
    "QualificationBoundaryError",
    "VaspEngine",
    "VaspFinalInputMaterializationPreflight",
    "VaspInputMaterializationAuthorizationPreview",
    "VaspInputMaterializationReadiness",
    "VaspInputPreviewReceipt",
    "VaspInputPreviewRequest",
    "VaspInputTextPreview",
    "VaspTaskFamily",
    "VaspTaskFamilyDecision",
    "VaspTaskFamilyIntakeRequest",
    "__version__",
    "build_vasp_final_input_materialization_preflight",
    "build_vasp_preview_materialized_input_bundle",
    "classify_vasp_task_family",
    "compile_vasp_input_preview",
    "create_vasp_engine",
    "evaluate_vasp_input_materialization_readiness",
    "preview_vasp_input_materialization_authorization",
]
__version__ = "0.1.0"
