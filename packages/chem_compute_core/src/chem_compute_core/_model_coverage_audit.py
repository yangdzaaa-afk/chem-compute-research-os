from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ModelCoverageStatus(StrEnum):
    IMPLEMENTED = "implemented"
    PARTIAL = "partial"
    MISSING = "missing"


@dataclass(frozen=True)
class ModelCoverageFinding:
    design_object: str
    status: ModelCoverageStatus
    required_fields: tuple[str, ...]
    current_models: tuple[str, ...]
    implemented_fields: tuple[str, ...]
    partial_fields: tuple[str, ...] = ()
    missing_fields: tuple[str, ...] = ()
    allowed_reference_targets: tuple[str, ...] = ()
    source_anchors: tuple[str, ...] = ()
    notes: tuple[str, ...] = ()


FIELD_DICTIONARY_ANCHOR = "01_总系统/04_核心对象字段字典.md:14"
REFERENCE_MATRIX_ANCHOR = "01_总系统/06_核心对象合法引用关系矩阵.md:13"
MINIMUM_TEMPLATE_ANCHOR = "07_附录/16_核心对象最小字段模板.md:3"


CORE_MODEL_COVERAGE_AUDIT: tuple[ModelCoverageFinding, ...] = (
    ModelCoverageFinding(
        design_object="Mission",
        status=ModelCoverageStatus.IMPLEMENTED,
        required_fields=(
            "mission_id",
            "user_goal_text",
            "normalized_goal_summary",
            "mission_state",
            "created_at",
            "updated_at",
            "current_campaign_ref",
            "selected_program_refs",
            "source_need_refs",
            "resource_envelope_ref",
            "qualification_ceiling",
            "blocked_reason_refs",
        ),
        current_models=("models_state.MissionModel",),
        implemented_fields=(
            "mission_id",
            "user_goal_text",
            "normalized_goal_summary",
            "mission_state",
            "created_at",
            "updated_at",
            "current_campaign_ref",
            "selected_program_refs",
            "source_need_refs",
            "resource_envelope_ref",
            "qualification_ceiling",
            "blocked_reason_refs",
        ),
        allowed_reference_targets=(
            "Campaign",
            "ResourceEnvelope",
            "Decision",
            "ApprovalRequest",
        ),
        source_anchors=(
            FIELD_DICTIONARY_ANCHOR,
            REFERENCE_MATRIX_ANCHOR,
            MINIMUM_TEMPLATE_ANCHOR,
        ),
    ),
    ModelCoverageFinding(
        design_object="Campaign",
        status=ModelCoverageStatus.IMPLEMENTED,
        required_fields=(
            "campaign_id",
            "mission_ref",
            "campaign_state",
            "task_graph_ref",
            "route_policy_ref",
            "hypothesis_refs",
            "reference_state_ref",
        ),
        current_models=("models_state.CampaignModel",),
        implemented_fields=(
            "campaign_id",
            "mission_ref",
            "campaign_state",
            "task_graph_ref",
            "route_policy_ref",
            "hypothesis_refs",
            "reference_state_ref",
        ),
        allowed_reference_targets=(
            "Mission",
            "TaskGraph",
            "Hypothesis",
            "ReferenceState",
        ),
        source_anchors=(FIELD_DICTIONARY_ANCHOR, REFERENCE_MATRIX_ANCHOR),
    ),
    ModelCoverageFinding(
        design_object="TaskGraph",
        status=ModelCoverageStatus.IMPLEMENTED,
        required_fields=(
            "task_graph_id",
            "campaign_ref",
            "graph_state",
            "node_refs",
            "edge_refs",
            "replan_count",
            "authorization_summary",
        ),
        current_models=("models_state.TaskGraphModel",),
        implemented_fields=(
            "task_graph_id",
            "campaign_ref",
            "graph_state",
            "node_refs",
            "edge_refs",
            "replan_count",
            "authorization_summary",
        ),
        allowed_reference_targets=("Campaign", "Node"),
        source_anchors=(FIELD_DICTIONARY_ANCHOR, REFERENCE_MATRIX_ANCHOR),
    ),
    ModelCoverageFinding(
        design_object="TaskNode",
        status=ModelCoverageStatus.PARTIAL,
        required_fields=(
            "node_id",
            "task_graph_ref",
            "node_type",
            "owner_package",
            "capability_ref",
            "node_state",
            "input_refs",
            "output_role_plan",
            "authorization_ticket_ref",
            "failure_policy_ref",
            "result_ceiling",
        ),
        current_models=("models_state.TaskNodeModel",),
        implemented_fields=(
            "node_id",
            "task_graph_ref",
            "node_type",
            "owner_package",
            "capability_ref",
            "node_state",
            "input_refs",
            "authorization_ticket_ref",
            "failure_policy_ref",
        ),
        partial_fields=("output_role_plan",),
        missing_fields=("result_ceiling",),
        allowed_reference_targets=(
            "TaskGraph",
            "Capability",
            "AuthorizationTicket",
            "FailurePolicy",
        ),
        source_anchors=(
            FIELD_DICTIONARY_ANCHOR,
            REFERENCE_MATRIX_ANCHOR,
            MINIMUM_TEMPLATE_ANCHOR,
        ),
        notes=(
            "TaskNodeModel uses output_role_plan as a dict and keeps "
            "qualification_ceiling rather than the design result_ceiling field.",
        ),
    ),
    ModelCoverageFinding(
        design_object="ExecutionAttempt",
        status=ModelCoverageStatus.PARTIAL,
        required_fields=(
            "execution_attempt_id",
            "node_ref",
            "run_handle_ref",
            "runner_profile_ref",
            "authorization_ticket_ref",
            "status",
            "command_or_submission_descriptor",
            "started_at",
            "finished_at",
            "raw_artifact_refs",
            "failure_event_ref",
        ),
        current_models=(
            "contracts.ExecutionPackage",
            "contracts.RunObservation",
            "contracts.ArtifactBundle",
        ),
        implemented_fields=(
            "node_ref",
            "runner_profile_ref",
            "authorization_ticket_ref",
            "command_or_submission_descriptor",
        ),
        partial_fields=(
            "execution_attempt_id",
            "run_handle_ref",
            "failure_event_ref",
        ),
        missing_fields=(
            "status",
            "started_at",
            "finished_at",
            "raw_artifact_refs",
        ),
        allowed_reference_targets=(
            "Node",
            "AuthorizationTicket",
            "Artifact",
            "FailureEvent",
        ),
        source_anchors=(FIELD_DICTIONARY_ANCHOR, REFERENCE_MATRIX_ANCHOR),
        notes=(
            "ExecutionPackage describes submission input, but no authoritative "
            "ExecutionAttempt lifecycle model exists yet.",
        ),
    ),
    ModelCoverageFinding(
        design_object="Artifact",
        status=ModelCoverageStatus.PARTIAL,
        required_fields=(
            "artifact_id",
            "uri",
            "sha256",
            "media_type",
            "artifact_role",
            "producer_ref",
            "created_at",
            "sensitive_scan_status",
        ),
        current_models=("contracts.ArtifactReceipt",),
        implemented_fields=("artifact_id", "uri", "sha256", "media_type"),
        partial_fields=("artifact_role", "producer_ref"),
        missing_fields=("created_at", "sensitive_scan_status"),
        allowed_reference_targets=("Producer object only",),
        source_anchors=(FIELD_DICTIONARY_ANCHOR, REFERENCE_MATRIX_ANCHOR),
        notes=(
            "ArtifactReceipt uses role and producing_run_id, which do not fully "
            "cover the authoritative artifact_role and producer_ref fields.",
        ),
    ),
    ModelCoverageFinding(
        design_object="EvidencePackage",
        status=ModelCoverageStatus.IMPLEMENTED,
        required_fields=(
            "evidence_package_id",
            "artifact_refs",
            "parsed_result_refs",
            "analysis_result_refs",
            "gate_refs",
            "reference_state_ref",
            "evidence_level",
            "claim_eligibility_ceiling",
            "limitations",
            "source_quality_refs",
        ),
        current_models=("contracts.EvidencePackage", "contracts.EvidenceRecord"),
        implemented_fields=(
            "evidence_package_id",
            "artifact_refs",
            "parsed_result_refs",
            "analysis_result_refs",
            "gate_refs",
            "reference_state_ref",
            "evidence_level",
            "claim_eligibility_ceiling",
            "limitations",
            "source_quality_refs",
        ),
        allowed_reference_targets=(
            "Artifact",
            "ParsedResult",
            "AnalysisResult",
            "GateResult",
            "ReferenceState",
        ),
        source_anchors=(
            FIELD_DICTIONARY_ANCHOR,
            REFERENCE_MATRIX_ANCHOR,
            MINIMUM_TEMPLATE_ANCHOR,
        ),
    ),
    ModelCoverageFinding(
        design_object="ResultPackage",
        status=ModelCoverageStatus.IMPLEMENTED,
        required_fields=(
            "result_package_id",
            "result_state",
            "evidence_refs",
            "claim_refs",
            "limitations",
        ),
        current_models=("contracts.ResultPackage",),
        implemented_fields=(
            "result_package_id",
            "result_state",
            "evidence_refs",
            "claim_refs",
            "limitations",
        ),
        missing_fields=(),
        source_anchors=(FIELD_DICTIONARY_ANCHOR,),
        notes=(
            "The authoritative ResultPackage is reconstructed from validated "
            "persisted provenance refs without performing claim release.",
        ),
    ),
)


def audit_core_model_coverage() -> tuple[ModelCoverageFinding, ...]:
    return CORE_MODEL_COVERAGE_AUDIT
