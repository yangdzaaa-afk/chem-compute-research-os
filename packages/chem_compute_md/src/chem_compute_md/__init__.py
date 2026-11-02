"""Molecular dynamics engine package."""

from chem_compute_md.analyze import analyze_md_diffusion_metrics
from chem_compute_md.backend_select import (
    MdBackendPreview,
    MdBackendPreviewRequest,
    preview_md_backend,
)
from chem_compute_md.execution_preview import (
    MdExecutionPreview,
    build_md_execution_preview,
)
from chem_compute_md.final_input_approval import validate_md_final_input_approval
from chem_compute_md.preflight import (
    MdLocalPreflightPackage,
    evaluate_md_local_preflight,
)
from chem_compute_md.production_audit import (
    MdProductionAudit,
    MdProductionAuditEntry,
    audit_md_production_readiness,
)
from chem_compute_md.protocol_compile import (
    MdBackendRunnerPackage,
    MdProtocolPreviewPackage,
    MdProtocolPreviewRequest,
    MdResourceEnvelope,
    MdTrajectoryExpectation,
    compile_md_protocol_preview,
    compiled_md_protocol_bytes,
    decision_bound_manifest_for_protocol,
)
from chem_compute_md.protocol_materialize import (
    MD_PROTOCOL_MATERIALIZATION_CONTRACT_VERSION,
    MaterializedMdProtocolPackage,
    MaterializeMdProtocolRequest,
    MdProtocolByteMaterializationReceipt,
    MdProtocolByteMaterializationRequest,
    MdProtocolMaterializationAdmission,
    build_md_protocol_byte_materialization_admission,
    materialize_md_protocol,
    materialize_md_protocol_bytes,
)
from chem_compute_md.recovery import classify_md_failure
from chem_compute_md.system_prepare import (
    MdSystemPreparationPreview,
    MdSystemPreparationRequest,
    prepare_md_system_preview,
)
from chem_compute_md.task_families import (
    MdBoundaryError,
    MdForbiddenSideEffectError,
    MdQualificationBoundaryError,
    MdTaskFamily,
)
from chem_compute_md.trajectory_index import (
    MdTrajectoryIndexPackage,
    index_md_trajectory_fixture,
)

__all__ = [
    "MD_PROTOCOL_MATERIALIZATION_CONTRACT_VERSION",
    "MaterializeMdProtocolRequest",
    "MaterializedMdProtocolPackage",
    "MdBackendPreview",
    "MdBackendPreviewRequest",
    "MdBackendRunnerPackage",
    "MdBoundaryError",
    "MdExecutionPreview",
    "MdForbiddenSideEffectError",
    "MdLocalPreflightPackage",
    "MdProductionAudit",
    "MdProductionAuditEntry",
    "MdProtocolByteMaterializationReceipt",
    "MdProtocolByteMaterializationRequest",
    "MdProtocolMaterializationAdmission",
    "MdProtocolPreviewPackage",
    "MdProtocolPreviewRequest",
    "MdQualificationBoundaryError",
    "MdResourceEnvelope",
    "MdSystemPreparationPreview",
    "MdSystemPreparationRequest",
    "MdTaskFamily",
    "MdTrajectoryExpectation",
    "MdTrajectoryIndexPackage",
    "__version__",
    "analyze_md_diffusion_metrics",
    "audit_md_production_readiness",
    "build_md_execution_preview",
    "build_md_protocol_byte_materialization_admission",
    "classify_md_failure",
    "compile_md_protocol_preview",
    "compiled_md_protocol_bytes",
    "decision_bound_manifest_for_protocol",
    "evaluate_md_local_preflight",
    "index_md_trajectory_fixture",
    "materialize_md_protocol",
    "materialize_md_protocol_bytes",
    "prepare_md_system_preview",
    "preview_md_backend",
    "validate_md_final_input_approval",
]
__version__ = "0.1.0"
