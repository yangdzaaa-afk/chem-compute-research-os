"""VASP engine plugin package."""

from importlib import import_module

from chem_compute_vasp.analyze import (
    analyze_vasp_parsed_result,
    build_vasp_adsorption_energy_fixture_analysis,
)
from chem_compute_vasp.execution_preview import (
    VaspExecutionPreview,
    build_vasp_execution_preview,
)
from chem_compute_vasp.final_input_approval import (
    validate_vasp_final_input_approval,
    validate_vasp_submission_approval_v2,
)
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
    IMMUTABLE_VASP_STAGING_CONTRACT_VERSION,
    VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION,
    ImmutableVaspStagingReceipt,
    ImmutableVaspStagingService,
    VaspFinalInputMaterializationAdmission,
    VaspFinalInputMaterializationReceipt,
    VaspFinalInputMaterializationRequest,
    VaspMaterializedInputFile,
    build_vasp_final_input_materialization_admission,
    materialize_vasp_final_inputs,
)
from chem_compute_vasp.neb_observation import (
    NEB_OBSERVATION_CONTRACT_VERSION,
    VaspLocalMoment,
    VaspNebImageInput,
    VaspNebImageObservation,
    VaspNebObservation,
    VaspNebObservationOperation,
    VaspNebObservationRequest,
    VaspNebObservationStatus,
    VaspNebParserFile,
    VaspStructureFingerprint,
    parse_vasp_neb_observation,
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
from chem_compute_vasp.scientific_gates import (
    VASP_SCIENTIFIC_GATES_CONTRACT_VERSION,
    VaspMagnetismGateInput,
    VaspMethodProfileBinding,
    VaspPathQualityGateInput,
    VaspQualificationCeiling,
    VaspScientificGateAssessment,
    VaspScientificGateBundle,
    VaspScientificGateFamily,
    VaspStaticSettingsGateInput,
    VaspSystemQualityGateInput,
    VaspTopologyGateInput,
    assemble_scientific_gate_bundle,
    evaluate_magnetism_gate,
    evaluate_path_quality_gate,
    evaluate_static_settings_gate,
    evaluate_system_quality_gate,
    evaluate_topology_gate,
)
from chem_compute_vasp.structure_ops import (
    VaspStructurePreview,
    VaspStructurePreviewRequest,
    build_vasp_structure_preview,
)
from chem_compute_vasp.structure_review_profiles import (
    OVITO_RENDER_PROFILE,
    PYVISTA_RENDER_PROFILE,
    REQUIRED_VIEW_IDS,
    RawVaspRenderRequest,
    RenderBackendFailure,
    RenderBackendProfile,
    RenderIntegrityError,
    build_camera_manifest,
    validate_camera_manifest,
)
from chem_compute_vasp.submission_service import (
    VASP_SUBMISSION_SERVICE_CONTRACT_VERSION,
    VaspResolvedSubmission,
    VaspStagingResult,
    VaspSubmissionEvidence,
    VaspSubmissionEvidencePort,
    VaspSubmissionLocatorRequest,
    VaspSubmissionResolverPort,
    VaspSubmissionResult,
    VaspSubmissionService,
    VaspSubmissionStagingPort,
    VaspSubmissionStatus,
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
    "IMMUTABLE_VASP_STAGING_CONTRACT_VERSION",
    "NEB_OBSERVATION_CONTRACT_VERSION",
    "OVITO_RENDER_PROFILE",
    "PYVISTA_RENDER_PROFILE",
    "REQUIRED_VIEW_IDS",
    "VASP_DRY_RUN_METHOD_PROFILE",
    "VASP_FINAL_INPUT_MATERIALIZATION_CONTRACT_VERSION",
    "VASP_NEB_STRUCTURE_REVIEW_PROFILE",
    "VASP_PRODUCT_EVIDENCE_CONTRACT_VERSION",
    "VASP_SCIENTIFIC_GATES_CONTRACT_VERSION",
    "VASP_SUBMISSION_SERVICE_CONTRACT_VERSION",
    "ForbiddenSideEffectError",
    "ImageIntegrity",
    "ImmutableVaspStagingReceipt",
    "ImmutableVaspStagingService",
    "ProductionVaspStructureReviewRequestResolver",
    "QualificationBoundaryError",
    "RawVaspRenderRequest",
    "RenderBackendFailure",
    "RenderBackendProfile",
    "RenderIntegrityError",
    "SemanticComparison",
    "SemanticComparisonError",
    "StructureReviewEvidenceWriter",
    "StructureReviewService",
    "StructureReviewServiceError",
    "StructureSemanticRecord",
    "VaspDualRenderBackend",
    "VaspDualRenderBackendError",
    "VaspDurableArtifactEvidence",
    "VaspEngine",
    "VaspEvidenceArtifactKind",
    "VaspExecutionPreview",
    "VaspFinalInputMaterializationAdmission",
    "VaspFinalInputMaterializationPreflight",
    "VaspFinalInputMaterializationReceipt",
    "VaspFinalInputMaterializationRequest",
    "VaspGeometryReviewProfile",
    "VaspInputMaterializationAuthorizationPreview",
    "VaspInputMaterializationReadiness",
    "VaspInputPreviewReceipt",
    "VaspInputPreviewRequest",
    "VaspInputRenderingReceipt",
    "VaspInputRenderingRequest",
    "VaspInputTextPreview",
    "VaspKpointsSpec",
    "VaspLocalMoment",
    "VaspLocalPreflightPackage",
    "VaspMagnetismGateInput",
    "VaspMaterializedInputFile",
    "VaspMethodProfileBinding",
    "VaspNebAdjacentStepMetric",
    "VaspNebImageInput",
    "VaspNebImageMetric",
    "VaspNebImageObservation",
    "VaspNebObservation",
    "VaspNebObservationOperation",
    "VaspNebObservationRequest",
    "VaspNebObservationStatus",
    "VaspNebParserFile",
    "VaspNebPathEvidence",
    "VaspNebStructureReviewProfile",
    "VaspOutputFixtureBundleRequest",
    "VaspParsedOutputPackage",
    "VaspPathQualityGateInput",
    "VaspPotcarPolicyManifest",
    "VaspProductEvidencePackage",
    "VaspProductEvidenceRequest",
    "VaspProductionAudit",
    "VaspProductionAuditEntry",
    "VaspQualificationCeiling",
    "VaspRenderedInputFile",
    "VaspResolvedSubmission",
    "VaspResourceEnvelope",
    "VaspRunnerSubmitPackage",
    "VaspRunnerSubmitPreflightRequest",
    "VaspScientificGateAssessment",
    "VaspScientificGateBundle",
    "VaspScientificGateFamily",
    "VaspStagingResult",
    "VaspStaticSettingsGateInput",
    "VaspStructureFingerprint",
    "VaspStructurePreview",
    "VaspStructurePreviewRequest",
    "VaspStructureReviewBackendPort",
    "VaspStructureReviewBackendResult",
    "VaspStructureReviewCandidateCoordinator",
    "VaspStructureReviewDecision",
    "VaspStructureReviewLifecycleBinding",
    "VaspStructureReviewLifecycleBlock",
    "VaspStructureReviewLifecycleCompletion",
    "VaspStructureReviewLifecyclePreparation",
    "VaspStructureReviewLifecycleService",
    "VaspStructureReviewLifecycleState",
    "VaspStructureReviewPacket",
    "VaspStructureReviewRequestResolver",
    "VaspStructureReviewTaskContext",
    "VaspSubmissionEvidence",
    "VaspSubmissionEvidencePort",
    "VaspSubmissionLocatorRequest",
    "VaspSubmissionResolverPort",
    "VaspSubmissionResult",
    "VaspSubmissionService",
    "VaspSubmissionStagingPort",
    "VaspSubmissionStatus",
    "VaspSystemQualityGateInput",
    "VaspTaskFamily",
    "VaspTaskFamilyDecision",
    "VaspTaskFamilyIntakeRequest",
    "VaspTopologyGateInput",
    "__version__",
    "analyze_vasp_neb_image_sequence",
    "analyze_vasp_parsed_result",
    "assemble_scientific_gate_bundle",
    "assemble_vasp_product_evidence",
    "audit_vasp_production_readiness",
    "build_camera_manifest",
    "build_vasp_adsorption_energy_fixture_analysis",
    "build_vasp_execution_preview",
    "build_vasp_final_input_materialization_admission",
    "build_vasp_final_input_materialization_preflight",
    "build_vasp_preview_materialized_input_bundle",
    "build_vasp_runner_submit_package",
    "build_vasp_structure_preview",
    "classify_vasp_failure",
    "classify_vasp_task_family",
    "compare_three_parser_semantics",
    "compile_vasp_input_preview",
    "content_addressed_vasp_candidate_ref",
    "create_vasp_engine",
    "derive_vasp_structure_review_decision",
    "evaluate_magnetism_gate",
    "evaluate_path_quality_gate",
    "evaluate_static_settings_gate",
    "evaluate_system_quality_gate",
    "evaluate_topology_gate",
    "evaluate_vasp_input_materialization_readiness",
    "evaluate_vasp_local_preflight",
    "finalize_vasp_product_evidence_document",
    "inspect_rgba_panel",
    "load_backend_semantic",
    "materialize_vasp_final_inputs",
    "parse_ase_vasp_semantic",
    "parse_pymatgen_vasp_semantic",
    "parse_vasp_neb_observation",
    "parse_vasp_oszicar_fixture",
    "parse_vasp_output_fixture_bundle",
    "preview_vasp_input_materialization_authorization",
    "render_ovito_raw_vasp",
    "render_pyvista_raw_vasp",
    "render_vasp_input_bundle",
    "validate_camera_manifest",
    "validate_dual_render_consensus",
    "validate_render_output",
    "validate_rgba_panel",
    "validate_vasp_final_input_approval",
    "validate_vasp_submission_approval_v2",
]
__version__ = "0.1.0"

_LAZY_STRUCTURE_REVIEW_EXPORTS = {
    "ImageIntegrity": ("chem_compute_vasp.structure_review_rules", "ImageIntegrity"),
    "ProductionVaspStructureReviewRequestResolver": (
        "chem_compute_vasp.production_structure_review",
        "ProductionVaspStructureReviewRequestResolver",
    ),
    "SemanticComparison": (
        "chem_compute_vasp.structure_review_rules",
        "SemanticComparison",
    ),
    "SemanticComparisonError": (
        "chem_compute_vasp.structure_review_rules",
        "SemanticComparisonError",
    ),
    "StructureSemanticRecord": (
        "chem_compute_vasp.structure_review_rules",
        "StructureSemanticRecord",
    ),
    "StructureReviewEvidenceWriter": (
        "chem_compute_vasp.structure_review_service",
        "StructureReviewEvidenceWriter",
    ),
    "StructureReviewService": (
        "chem_compute_vasp.structure_review_service",
        "StructureReviewService",
    ),
    "StructureReviewServiceError": (
        "chem_compute_vasp.structure_review_service",
        "StructureReviewServiceError",
    ),
    "VASP_NEB_STRUCTURE_REVIEW_PROFILE": (
        "chem_compute_vasp.neb_structure_review",
        "VASP_NEB_STRUCTURE_REVIEW_PROFILE",
    ),
    "VaspGeometryReviewProfile": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspGeometryReviewProfile",
    ),
    "VaspNebAdjacentStepMetric": (
        "chem_compute_vasp.neb_structure_review",
        "VaspNebAdjacentStepMetric",
    ),
    "VaspNebImageMetric": (
        "chem_compute_vasp.neb_structure_review",
        "VaspNebImageMetric",
    ),
    "VaspNebPathEvidence": (
        "chem_compute_vasp.neb_structure_review",
        "VaspNebPathEvidence",
    ),
    "VaspNebStructureReviewProfile": (
        "chem_compute_vasp.neb_structure_review",
        "VaspNebStructureReviewProfile",
    ),
    "VaspStructureReviewBackendPort": (
        "chem_compute_vasp.structure_review_service",
        "VaspStructureReviewBackendPort",
    ),
    "VaspStructureReviewDecision": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewDecision",
    ),
    "VaspStructureReviewCandidateCoordinator": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewCandidateCoordinator",
    ),
    "VaspStructureReviewLifecycleBlock": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewLifecycleBlock",
    ),
    "VaspStructureReviewLifecycleBinding": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewLifecycleBinding",
    ),
    "VaspStructureReviewLifecycleCompletion": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewLifecycleCompletion",
    ),
    "VaspStructureReviewLifecyclePreparation": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewLifecyclePreparation",
    ),
    "VaspStructureReviewLifecycleService": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewLifecycleService",
    ),
    "VaspStructureReviewLifecycleState": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewLifecycleState",
    ),
    "VaspStructureReviewTaskContext": (
        "chem_compute_vasp.structure_review_lifecycle",
        "VaspStructureReviewTaskContext",
    ),
    "VaspDualRenderBackend": (
        "chem_compute_vasp.production_structure_review",
        "VaspDualRenderBackend",
    ),
    "VaspDualRenderBackendError": (
        "chem_compute_vasp.production_structure_review",
        "VaspDualRenderBackendError",
    ),
    "VaspStructureReviewBackendResult": (
        "chem_compute_vasp.structure_review_service",
        "VaspStructureReviewBackendResult",
    ),
    "VaspStructureReviewPacket": (
        "chem_compute_vasp.structure_review_service",
        "VaspStructureReviewPacket",
    ),
    "VaspStructureReviewRequestResolver": (
        "chem_compute_vasp.structure_review_service",
        "VaspStructureReviewRequestResolver",
    ),
    "compare_three_parser_semantics": (
        "chem_compute_vasp.structure_review_rules",
        "compare_three_parser_semantics",
    ),
    "analyze_vasp_neb_image_sequence": (
        "chem_compute_vasp.neb_structure_review",
        "analyze_vasp_neb_image_sequence",
    ),
    "content_addressed_vasp_candidate_ref": (
        "chem_compute_vasp.structure_review_lifecycle",
        "content_addressed_vasp_candidate_ref",
    ),
    "derive_vasp_structure_review_decision": (
        "chem_compute_vasp.structure_review_lifecycle",
        "derive_vasp_structure_review_decision",
    ),
    "inspect_rgba_panel": ("chem_compute_vasp.structure_review_rules", "inspect_rgba_panel"),
    "load_backend_semantic": (
        "chem_compute_vasp.structure_review_rules",
        "load_backend_semantic",
    ),
    "parse_ase_vasp_semantic": (
        "chem_compute_vasp.structure_review_rules",
        "parse_ase_vasp_semantic",
    ),
    "parse_pymatgen_vasp_semantic": (
        "chem_compute_vasp.structure_review_rules",
        "parse_pymatgen_vasp_semantic",
    ),
    "render_ovito_raw_vasp": (
        "chem_compute_vasp.render_ovito",
        "render_ovito_raw_vasp",
    ),
    "render_pyvista_raw_vasp": (
        "chem_compute_vasp.render_pyvista",
        "render_pyvista_raw_vasp",
    ),
    "validate_dual_render_consensus": (
        "chem_compute_vasp.structure_review_orchestration",
        "validate_dual_render_consensus",
    ),
    "validate_render_output": (
        "chem_compute_vasp.structure_review_rules",
        "validate_render_output",
    ),
    "validate_rgba_panel": ("chem_compute_vasp.structure_review_rules", "validate_rgba_panel"),
}


def __getattr__(name: str) -> object:
    try:
        module_name, attribute_name = _LAZY_STRUCTURE_REVIEW_EXPORTS[name]
    except KeyError as exc:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}") from exc
    value = getattr(import_module(module_name), attribute_name)
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY_STRUCTURE_REVIEW_EXPORTS))
