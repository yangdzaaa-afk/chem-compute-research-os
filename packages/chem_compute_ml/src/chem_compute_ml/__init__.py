"""Machine-learning engine package."""

from chem_compute_ml.active_learning import (
    MlActiveLearningBridge,
    MlActiveLearningBridgeRequest,
    MlActiveLearningSelectionCriterion,
    MlCampaignTaskProposal,
    MlModelRegistryCandidate,
    build_ml_active_learning_bridge,
)
from chem_compute_ml.model_registry import (
    DatasetReferenceRecord,
    FeatureSchemaRecord,
    MetricReferenceRecord,
    ModelArtifactRecord,
    ModelRegistryPackage,
    StorageReferenceRecord,
    TrainingConfigRecord,
    create_model_registry_package,
)
from chem_compute_ml.analyze import (
    analyze_ml_benchmark_preview,
    analyze_ml_training_evaluation_package,
)
from chem_compute_ml.dataset_ops import (
    DatasetFreezeRequest,
    DatasetSnapshot,
    FeatureRecipeSpec,
    LeakageCheckRecord,
    ReproducibilityMetadata,
    SourceHashRecord,
    SplitReference,
    SplitStrategySpec,
    freeze_dataset_snapshot,
)
from chem_compute_ml.final_input_approval import validate_ml_final_input_approval
from chem_compute_ml.external_evaluation import (
    MlExternalEvaluationParsedPackage,
    parse_external_evaluation_package,
)
from chem_compute_ml.input_objects import (
    MlInputObjectPreview,
    MlInputObjectPreviewRequest,
    prepare_ml_input_object_preview,
)
from chem_compute_ml.production_audit import (
    MlProductionAudit,
    MlProductionAuditEntry,
    audit_ml_production_readiness,
)
from chem_compute_ml.recovery import classify_ml_failure
from chem_compute_ml.task_families import (
    MlBoundaryError,
    MlForbiddenSideEffectError,
    MlQualificationBoundaryError,
    MlTaskFamily,
)
from chem_compute_ml.training_preview import (
    MlMetricEvidence,
    MlModelOutputContract,
    MlTrainingEvaluationPreview,
    MlTrainingEvaluationPreviewRequest,
    MlTrainingResourceProfile,
    MlTrainingStopCondition,
    compile_ml_training_evaluation_preview,
)

__all__ = [
    "DatasetFreezeRequest",
    "DatasetReferenceRecord",
    "DatasetSnapshot",
    "FeatureRecipeSpec",
    "FeatureSchemaRecord",
    "LeakageCheckRecord",
    "MetricReferenceRecord",
    "MlActiveLearningBridge",
    "MlActiveLearningBridgeRequest",
    "MlActiveLearningSelectionCriterion",
    "MlBoundaryError",
    "MlCampaignTaskProposal",
    "MlForbiddenSideEffectError",
    "MlInputObjectPreview",
    "MlInputObjectPreviewRequest",
    "MlExternalEvaluationParsedPackage",
    "MlMetricEvidence",
    "MlModelOutputContract",
    "MlModelRegistryCandidate",
    "MlProductionAudit",
    "MlProductionAuditEntry",
    "MlQualificationBoundaryError",
    "MlTaskFamily",
    "MlTrainingEvaluationPreview",
    "MlTrainingEvaluationPreviewRequest",
    "MlTrainingResourceProfile",
    "MlTrainingStopCondition",
    "ModelArtifactRecord",
    "ModelRegistryPackage",
    "ReproducibilityMetadata",
    "SourceHashRecord",
    "SplitReference",
    "SplitStrategySpec",
    "StorageReferenceRecord",
    "TrainingConfigRecord",
    "__version__",
    "analyze_ml_benchmark_preview",
    "analyze_ml_training_evaluation_package",
    "audit_ml_production_readiness",
    "build_ml_active_learning_bridge",
    "classify_ml_failure",
    "compile_ml_training_evaluation_preview",
    "create_model_registry_package",
    "freeze_dataset_snapshot",
    "prepare_ml_input_object_preview",
    "parse_external_evaluation_package",
    "validate_ml_final_input_approval",
]
__version__ = "0.1.0"
