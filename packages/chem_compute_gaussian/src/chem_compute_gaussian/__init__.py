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

__all__ = [
    "GaussianBoundaryError",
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
    "GaussianProductionAudit",
    "GaussianProductionAuditEntry",
    "GaussianQualificationBoundaryError",
    "GaussianResourceDirective",
    "GaussianResourceEnvelope",
    "GaussianRoutePreview",
    "GaussianRoutePreviewRequest",
    "GaussianRunnerSubmitPackage",
    "GaussianRunnerSubmitPreflightRequest",
    "__version__",
    "analyze_gaussian_thermochemistry",
    "audit_gaussian_production_readiness",
    "build_gaussian_execution_preview",
    "build_gaussian_input_preview",
    "build_gaussian_molecule_preview",
    "build_gaussian_runner_submit_package",
    "classify_gaussian_failure",
    "compile_gaussian_route_preview",
    "evaluate_gaussian_local_preflight",
    "parse_gaussian_log_fixture",
    "render_gaussian_gjf_preview",
    "validate_gaussian_final_input_approval",
]
__version__ = "0.1.0"
