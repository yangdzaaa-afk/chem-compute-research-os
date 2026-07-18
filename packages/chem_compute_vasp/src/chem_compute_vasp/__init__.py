"""VASP engine plugin package."""

from chem_compute_vasp.analyze import (
    analyze_vasp_parsed_result,
    build_vasp_adsorption_energy_fixture_analysis,
)
from chem_compute_vasp.execution_preview import (
    VaspExecutionPreview,
    build_vasp_execution_preview,
)
from chem_compute_vasp.final_input_approval import validate_vasp_final_input_approval
from chem_compute_vasp.input_compile import (
    VaspFinalInputMaterializationPreflight,
    VaspInputMaterializationAuthorizationPreview,
    VaspInputMaterializationReadiness,
    VaspInputPreviewReceipt,
    VaspInputPreviewRequest,
    VaspInputRenderingReceipt,
    VaspInputRenderingRequest,
    VaspInputTextPreview,
    VaspKpointsSpec,
    VaspPotcarPolicyManifest,
    VaspRenderedInputFile,
    build_vasp_final_input_materialization_preflight,
    build_vasp_preview_materialized_input_bundle,
    compile_vasp_input_preview,
    evaluate_vasp_input_materialization_readiness,
    preview_vasp_input_materialization_authorization,
    render_vasp_input_bundle,
)
from chem_compute_vasp.materialization import (
    VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION,
    VaspFinalInputMaterializationAdmission,
    VaspFinalInputMaterializationReceipt,
    VaspFinalInputMaterializationRequest,
    VaspMaterializedInputFile,
    build_vasp_final_input_materialization_admission,
    materialize_vasp_final_inputs,
)
from chem_compute_vasp.parse import (
    VaspOutputFixtureBundleRequest,
    VaspParsedOutputPackage,
    parse_vasp_oszicar_fixture,
    parse_vasp_output_fixture_bundle,
)
from chem_compute_vasp.plugin import VASP_DRY_RUN_METHOD_PROFILE, VaspEngine, create_vasp_engine
from chem_compute_vasp.preflight import (
    VaspLocalPreflightPackage,
    VaspResourceEnvelope,
    VaspRunnerSubmitPackage,
    VaspRunnerSubmitPreflightRequest,
    build_vasp_runner_submit_package,
    evaluate_vasp_local_preflight,
)
from chem_compute_vasp.product_evidence import (
    VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION,
    VaspDurableArtifactEvidence,
    VaspEvidenceArtifactKind,
    VaspProductEvidencePackage,
    VaspProductEvidenceRequest,
    assemble_vasp_product_evidence,
    finalize_vasp_product_evidence_document,
)
from chem_compute_vasp.production_audit import (
    VaspProductionAudit,
    VaspProductionAuditEntry,
    audit_vasp_production_readiness,
)
from chem_compute_vasp.recovery import classify_vasp_failure
from chem_compute_vasp.structure_ops import (
    VaspStructurePreview,
    VaspStructurePreviewRequest,
    build_vasp_structure_preview,
)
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
    "VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION",
    "VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION",
    "ForbiddenSideEffectError",
    "QualificationBoundaryError",
    "VaspDurableArtifactEvidence",
    "VaspEngine",
    "VaspEvidenceArtifactKind",
    "VaspExecutionPreview",
    "VaspFinalInputMaterializationAdmission",
    "VaspFinalInputMaterializationPreflight",
    "VaspFinalInputMaterializationReceipt",
    "VaspFinalInputMaterializationRequest",
    "VaspInputMaterializationAuthorizationPreview",
    "VaspInputMaterializationReadiness",
    "VaspInputPreviewReceipt",
    "VaspInputPreviewRequest",
    "VaspInputRenderingReceipt",
    "VaspInputRenderingRequest",
    "VaspInputTextPreview",
    "VaspKpointsSpec",
    "VaspLocalPreflightPackage",
    "VaspMaterializedInputFile",
    "VaspOutputFixtureBundleRequest",
    "VaspParsedOutputPackage",
    "VaspPotcarPolicyManifest",
    "VaspProductEvidencePackage",
    "VaspProductEvidenceRequest",
    "VaspProductionAudit",
    "VaspProductionAuditEntry",
    "VaspRenderedInputFile",
    "VaspResourceEnvelope",
    "VaspRunnerSubmitPackage",
    "VaspRunnerSubmitPreflightRequest",
    "VaspStructurePreview",
    "VaspStructurePreviewRequest",
    "VaspTaskFamily",
    "VaspTaskFamilyDecision",
    "VaspTaskFamilyIntakeRequest",
    "__version__",
    "analyze_vasp_parsed_result",
    "assemble_vasp_product_evidence",
    "audit_vasp_production_readiness",
    "build_vasp_adsorption_energy_fixture_analysis",
    "build_vasp_execution_preview",
    "build_vasp_final_input_materialization_admission",
    "build_vasp_final_input_materialization_preflight",
    "build_vasp_preview_materialized_input_bundle",
    "build_vasp_runner_submit_package",
    "build_vasp_structure_preview",
    "classify_vasp_failure",
    "classify_vasp_task_family",
    "compile_vasp_input_preview",
    "create_vasp_engine",
    "evaluate_vasp_input_materialization_readiness",
    "evaluate_vasp_local_preflight",
    "finalize_vasp_product_evidence_document",
    "materialize_vasp_final_inputs",
    "parse_vasp_oszicar_fixture",
    "parse_vasp_output_fixture_bundle",
    "preview_vasp_input_materialization_authorization",
    "render_vasp_input_bundle",
    "validate_vasp_final_input_approval",
]
__version__ = "0.1.0"
