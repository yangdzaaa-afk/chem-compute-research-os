"""Ops, health, deployment, runner profiles."""

from chem_compute_ops.artifact_backed_evidence_store import (
    ArtifactBackedEvidenceStore,
)
from chem_compute_ops.artifact_backed_provenance_store import (
    ArtifactBackedProvenanceStore,
)
from chem_compute_ops.decision_authority import (
    DECISION_AUTHORITY_SCHEMA,
    DecisionAuthorityError,
    DecisionAuthorityRecord,
    DecisionAuthorityResolver,
    DecisionKind,
    decision_content_sha256,
)
from chem_compute_ops.event_replay import (
    EventReplayPlanModel,
    EventReplayRequest,
    LifecycleReplayReductionModel,
    LifecycleReplayReductionRequest,
    build_event_replay_plan,
    reduce_lifecycle_event_stream,
)
from chem_compute_ops.job_start_manifest_verifier import (
    RemoteJobStartManifestVerifier,
    StagedSubmissionManifestResolverPort,
)
from chem_compute_ops.local_artifact_store import LocalArtifactStoreAdapter
from chem_compute_ops.local_fake_runner import LocalFakeRunner
from chem_compute_ops.local_metadata_store import (
    apply_local_metadata_migrations,
    read_local_metadata_record,
    rollback_local_metadata_migrations,
    write_local_metadata_records,
)
from chem_compute_ops.nats_event_bus import NatsJetStreamEventBus
from chem_compute_ops.nats_event_consumer import (
    LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION,
    LifecycleConsumerDeliveryContext,
    LifecycleConsumerEffectReceipt,
    LifecycleConsumerRollbackReceipt,
    LifecycleConsumerRollbackRequest,
    LifecycleConsumerRunReceipt,
    LifecycleConsumerRunRequest,
    NatsLifecycleConsumerProfile,
    NatsLifecycleEventConsumer,
    build_lifecycle_consumer_effect_receipt,
)
from chem_compute_ops.nats_event_replay import (
    DurableLifecycleReplayInvalidMessage,
    DurableLifecycleReplayReceipt,
    DurableLifecycleReplayRequest,
    DurableLifecycleReplayStatus,
    DurableLifecycleReplayStreamAudit,
)
from chem_compute_ops.openai_structure_reviewer import (
    OpenAIStructureReviewer,
    OpenAIStructureReviewerError,
    ResolvedReviewImage,
    build_openai_client,
    build_openai_structure_reviewers,
)
from chem_compute_ops.persistent_task_authority import (
    PersistentExecutionAuthorityModels,
    PersistentExecutionAuthorityResolver,
    PersistentTaskAuthority,
    PersistentTaskAuthorityIntegrityError,
    authority_snapshot_ref,
)
from chem_compute_ops.postgresql_campaign_ledger import (
    CampaignLedgerAppendReceipt,
    CampaignLedgerReadError,
    PostgresqlCampaignLedgerAdapter,
    build_campaign_ledger_read_command,
    build_campaign_ledger_write_command,
    campaign_ledger_postgresql_migrations,
)
from chem_compute_ops.postgresql_metadata_store import PostgresqlMetadataStoreAdapter
from chem_compute_ops.production_isolation_identity import (
    PRODUCTION_ISOLATION_IDENTITY_VERSION,
    Ed25519ProductionIsolationSigningIdentity,
)
from chem_compute_ops.production_isolation_verifier import (
    Ed25519ProductionIsolationTrustProfile,
    Ed25519ProductionIsolationVerifier,
)
from chem_compute_ops.production_submission_staging import (
    PRODUCTION_SUBMISSION_STAGING_ATTEMPT_VERSION,
    PRODUCTION_SUBMISSION_STAGING_CONTEXT_VERSION,
    PRODUCTION_SUBMISSION_STAGING_DESCRIPTOR_VERSION,
    OpenSshScpUploader,
    ProductionIsolationSigningIdentity,
    ProductionSubmissionStagingAttemptV1,
    ProductionSubmissionStagingContextV1,
    ProductionSubmissionStagingDescriptorV1,
    ProductionSubmissionStagingResultV1,
    ProductionSubmissionStagingSession,
    RemoteFileUploader,
    RetainedSubmissionObjectBindingV1,
    RetainedSubmissionObjectStorePort,
    S3RetainedSubmissionObjectStore,
)
from chem_compute_ops.projection_surface import (
    build_negative_result_surface_from_dry_run_payload,
    build_projection_gap_audit,
    build_projection_surface_from_dry_run_payload,
)
from chem_compute_ops.qdrant_vector_index import QdrantVectorIndexAdapter
from chem_compute_ops.recovery_reconstruction import (
    DurableRecoveryReconstructionModel,
    DurableRecoveryReconstructionRequest,
    reconstruct_durable_recovery_state,
)
from chem_compute_ops.repair_ops import (
    admit_repair_branch,
    plan_recovery_admission_events,
    record_reentry_decision,
    record_repair_attempt,
)
from chem_compute_ops.s3_artifact_store import S3ArtifactStoreAdapter
from chem_compute_ops.sqlite_durable_state_store import (
    DurableStateIntegrityError,
    SqliteDurableStateStore,
)
from chem_compute_ops.ssh_slurm_runner import (
    SSH_SLURM_TRANSPORT_PROFILE_VERSION,
    OpenSshRemoteCommandExecutor,
    RemoteCommandExecutor,
    RemoteCommandResult,
    SshSlurmRunner,
    SshSlurmTransportProfile,
)
from chem_compute_ops.structure_review_store import (
    Ed25519SigningIdentity,
    PersistentReviewerAuthorityResolver,
    PersistentStructureReviewRequirementResolver,
    ReviewerAuthorityPolicy,
    SignedStructureReviewObject,
    SignedStructureReviewStore,
    StructureReviewAuthorityPolicy,
    StructureReviewRetentionPolicy,
    StructureReviewStoreError,
    WindowsDpapiProtector,
)
from chem_compute_ops.task_center import (
    LocalExecutionReadinessPackageModel,
    TaskCenterAdmissionRecordModel,
    TaskCenterAdmissionRequest,
    TaskCenterAdmissionState,
    admit_task_graph_to_task_center,
    build_local_execution_readiness_package,
    explain_task_center_admission_state,
)

__all__ = [
    "DECISION_AUTHORITY_SCHEMA",
    "LIFECYCLE_EVENT_CONSUMER_CONTRACT_VERSION",
    "PRODUCTION_ISOLATION_IDENTITY_VERSION",
    "PRODUCTION_SUBMISSION_STAGING_ATTEMPT_VERSION",
    "PRODUCTION_SUBMISSION_STAGING_CONTEXT_VERSION",
    "PRODUCTION_SUBMISSION_STAGING_DESCRIPTOR_VERSION",
    "SSH_SLURM_TRANSPORT_PROFILE_VERSION",
    "ArtifactBackedEvidenceStore",
    "ArtifactBackedProvenanceStore",
    "CampaignLedgerAppendReceipt",
    "CampaignLedgerReadError",
    "DecisionAuthorityError",
    "DecisionAuthorityRecord",
    "DecisionAuthorityResolver",
    "DecisionKind",
    "DurableLifecycleReplayInvalidMessage",
    "DurableLifecycleReplayReceipt",
    "DurableLifecycleReplayRequest",
    "DurableLifecycleReplayStatus",
    "DurableLifecycleReplayStreamAudit",
    "DurableRecoveryReconstructionModel",
    "DurableRecoveryReconstructionRequest",
    "DurableStateIntegrityError",
    "Ed25519ProductionIsolationSigningIdentity",
    "Ed25519ProductionIsolationTrustProfile",
    "Ed25519ProductionIsolationVerifier",
    "Ed25519SigningIdentity",
    "EventReplayPlanModel",
    "EventReplayRequest",
    "LifecycleConsumerDeliveryContext",
    "LifecycleConsumerEffectReceipt",
    "LifecycleConsumerRollbackReceipt",
    "LifecycleConsumerRollbackRequest",
    "LifecycleConsumerRunReceipt",
    "LifecycleConsumerRunRequest",
    "LifecycleReplayReductionModel",
    "LifecycleReplayReductionRequest",
    "LocalArtifactStoreAdapter",
    "LocalExecutionReadinessPackageModel",
    "LocalFakeRunner",
    "NatsJetStreamEventBus",
    "NatsLifecycleConsumerProfile",
    "NatsLifecycleEventConsumer",
    "OpenAIStructureReviewer",
    "OpenAIStructureReviewerError",
    "OpenSshRemoteCommandExecutor",
    "OpenSshScpUploader",
    "PersistentExecutionAuthorityModels",
    "PersistentExecutionAuthorityResolver",
    "PersistentReviewerAuthorityResolver",
    "PersistentStructureReviewRequirementResolver",
    "PersistentTaskAuthority",
    "PersistentTaskAuthorityIntegrityError",
    "PostgresqlCampaignLedgerAdapter",
    "PostgresqlMetadataStoreAdapter",
    "ProductionIsolationSigningIdentity",
    "ProductionSubmissionStagingAttemptV1",
    "ProductionSubmissionStagingContextV1",
    "ProductionSubmissionStagingDescriptorV1",
    "ProductionSubmissionStagingResultV1",
    "ProductionSubmissionStagingSession",
    "QdrantVectorIndexAdapter",
    "RemoteCommandExecutor",
    "RemoteCommandResult",
    "RemoteFileUploader",
    "RemoteJobStartManifestVerifier",
    "ResolvedReviewImage",
    "RetainedSubmissionObjectBindingV1",
    "RetainedSubmissionObjectStorePort",
    "ReviewerAuthorityPolicy",
    "S3ArtifactStoreAdapter",
    "S3RetainedSubmissionObjectStore",
    "SignedStructureReviewObject",
    "SignedStructureReviewStore",
    "SqliteDurableStateStore",
    "SshSlurmRunner",
    "SshSlurmTransportProfile",
    "StagedSubmissionManifestResolverPort",
    "StructureReviewAuthorityPolicy",
    "StructureReviewRetentionPolicy",
    "StructureReviewStoreError",
    "TaskCenterAdmissionRecordModel",
    "TaskCenterAdmissionRequest",
    "TaskCenterAdmissionState",
    "WindowsDpapiProtector",
    "__version__",
    "admit_repair_branch",
    "admit_task_graph_to_task_center",
    "apply_local_metadata_migrations",
    "authority_snapshot_ref",
    "build_campaign_ledger_read_command",
    "build_campaign_ledger_write_command",
    "build_event_replay_plan",
    "build_lifecycle_consumer_effect_receipt",
    "build_local_execution_readiness_package",
    "build_negative_result_surface_from_dry_run_payload",
    "build_openai_client",
    "build_openai_structure_reviewers",
    "build_projection_gap_audit",
    "build_projection_surface_from_dry_run_payload",
    "campaign_ledger_postgresql_migrations",
    "decision_content_sha256",
    "explain_task_center_admission_state",
    "plan_recovery_admission_events",
    "read_local_metadata_record",
    "reconstruct_durable_recovery_state",
    "record_reentry_decision",
    "record_repair_attempt",
    "reduce_lifecycle_event_stream",
    "rollback_local_metadata_migrations",
    "write_local_metadata_records",
]
__version__ = "0.1.0"
