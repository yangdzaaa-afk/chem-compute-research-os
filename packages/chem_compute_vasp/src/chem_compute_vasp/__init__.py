"""VASP engine plugin package."""

from chem_compute_vasp.input_compile import (
    VaspInputPreviewReceipt,
    VaspInputPreviewRequest,
    VaspInputTextPreview,
    compile_vasp_input_preview,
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
    "VaspInputPreviewReceipt",
    "VaspInputPreviewRequest",
    "VaspInputTextPreview",
    "VaspTaskFamily",
    "VaspTaskFamilyDecision",
    "VaspTaskFamilyIntakeRequest",
    "__version__",
    "classify_vasp_task_family",
    "compile_vasp_input_preview",
    "create_vasp_engine",
]
__version__ = "0.1.0"
