"""Gaussian engine plugin package."""

from chem_compute_gaussian.execution_preview import (
    GaussianExecutionPreview,
    build_gaussian_execution_preview,
)
from chem_compute_gaussian.final_input_approval import (
    validate_gaussian_final_input_approval,
)
from chem_compute_gaussian.input_preview import (
    GaussianGjfRenderingReceipt,
    GaussianGjfRenderingRequest,
    GaussianInputPreviewPackage,
    GaussianResourceDirective,
    build_gaussian_input_preview,
    render_gaussian_gjf_preview,
)
from chem_compute_gaussian.molecule_ops import (
    GaussianBoundaryError,
    GaussianForbiddenSideEffectError,
    GaussianMoleculePreview,
    GaussianMoleculePreviewRequest,
    GaussianQualificationBoundaryError,
    build_gaussian_molecule_preview,
)
from chem_compute_gaussian.parse import (
    GaussianParsedOutputPackage,
    parse_gaussian_log_fixture,
)
from chem_compute_gaussian.postprocess import (
    GAUSSIAN_CHECKPOINT_POSTPROCESS_CAPABILITY_ID,
    GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION,
    GaussianCubeProperty,
    GaussianPostprocessArtifactBinding,
    GaussianPostprocessCheckpointBinding,
    GaussianPostprocessCommandManifest,
    GaussianPostprocessNodePlan,
    GaussianPostprocessNodeRequest,
    GaussianPostprocessOperation,
    GaussianPostprocessResourceBinding,
    GaussianPostprocessRunnerPackage,
    GaussianPostprocessRunnerPackageRequest,
    build_gaussian_postprocess_node,
    build_gaussian_postprocess_runner_package,
    dispatch_gaussian_postprocess_node,
)
from chem_compute_gaussian.preflight import (
    GaussianLocalPreflightPackage,
    GaussianResourceEnvelope,
    GaussianRunnerSubmitPackage,
    GaussianRunnerSubmitPreflightRequest,
    build_gaussian_runner_submit_package,
    evaluate_gaussian_local_preflight,
)
from chem_compute_gaussian.production_audit import (
    GaussianProductionAudit,
    GaussianProductionAuditEntry,
    audit_gaussian_production_readiness,
)
from chem_compute_gaussian.recovery import classify_gaussian_failure
from chem_compute_gaussian.route_compile import (
    GaussianJobType,
    GaussianRoutePreview,
    GaussianRoutePreviewRequest,
    compile_gaussian_route_preview,
)
from chem_compute_gaussian.thermochemistry import analyze_gaussian_thermochemistry
from chem_compute_gaussian.thermochemistry_evidence import (
    GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION,
    GaussianDurableArtifactEvidence,
    GaussianEvidenceArtifactKind,
    GaussianThermochemistryEvidencePackage,
    GaussianThermochemistryEvidenceRequest,
    assemble_gaussian_thermochemistry_evidence,
    finalize_gaussian_thermochemistry_evidence_document,
)

__all__ = [
    "GAUSSIAN_CHECKPOINT_POSTPROCESS_CAPABILITY_ID",
    "GAUSSIAN_CHECKPOINT_POSTPROCESS_CONTRACT_VERSION",
    "GAUSSIAN_THERMOCHEMISTRY_EVIDENCE_CONTRACT_VERSION",
    "GaussianBoundaryError",
    "GaussianCubeProperty",
    "GaussianDurableArtifactEvidence",
    "GaussianEvidenceArtifactKind",
    "GaussianExecutionPreview",
    "GaussianForbiddenSideEffectError",
    "GaussianGjfRenderingReceipt",
    "GaussianGjfRenderingRequest",
    "GaussianInputPreviewPackage",
    "GaussianJobType",
    "GaussianLocalPreflightPackage",
    "GaussianMoleculePreview",
    "GaussianMoleculePreviewRequest",
    "GaussianParsedOutputPackage",
    "GaussianPostprocessArtifactBinding",
    "GaussianPostprocessCheckpointBinding",
    "GaussianPostprocessCommandManifest",
    "GaussianPostprocessNodePlan",
    "GaussianPostprocessNodeRequest",
    "GaussianPostprocessOperation",
    "GaussianPostprocessResourceBinding",
    "GaussianPostprocessRunnerPackage",
    "GaussianPostprocessRunnerPackageRequest",
    "GaussianProductionAudit",
    "GaussianProductionAuditEntry",
    "GaussianQualificationBoundaryError",
    "GaussianResourceDirective",
    "GaussianResourceEnvelope",
    "GaussianRoutePreview",
    "GaussianRoutePreviewRequest",
    "GaussianRunnerSubmitPackage",
    "GaussianRunnerSubmitPreflightRequest",
    "GaussianThermochemistryEvidencePackage",
    "GaussianThermochemistryEvidenceRequest",
    "__version__",
    "analyze_gaussian_thermochemistry",
    "assemble_gaussian_thermochemistry_evidence",
    "audit_gaussian_production_readiness",
    "build_gaussian_execution_preview",
    "build_gaussian_input_preview",
    "build_gaussian_molecule_preview",
    "build_gaussian_postprocess_node",
    "build_gaussian_postprocess_runner_package",
    "build_gaussian_runner_submit_package",
    "classify_gaussian_failure",
    "compile_gaussian_route_preview",
    "dispatch_gaussian_postprocess_node",
    "evaluate_gaussian_local_preflight",
    "finalize_gaussian_thermochemistry_evidence_document",
    "parse_gaussian_log_fixture",
    "render_gaussian_gjf_preview",
    "validate_gaussian_final_input_approval",
]
__version__ = "0.1.0"
