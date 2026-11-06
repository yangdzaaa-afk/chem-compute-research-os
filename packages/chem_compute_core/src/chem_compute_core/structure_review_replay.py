from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.contracts import DomainRef
from chem_compute_core.evidence_resolution import ResolvedEvidenceEnvelope
from chem_compute_core.structure_review import (
    AgentReviewReceipt,
    RenderBackendReceipt,
    ResolvedStructureReviewRequest,
    ReviewerAuthorityResolutionReceipt,
    StructureReviewAuthorityResolutionReceipt,
    StructureReviewAuthoritySnapshot,
    StructureReviewConsumptionStatus,
    StructureReviewFinding,
    StructureReviewOutcome,
    StructureReviewPathEvidenceBinding,
    StructureReviewReductionRequest,
    reduce_structure_review,
)
from chem_compute_core.structure_review_consumption import (
    StructureReviewConsumptionRequest,
    StructureReviewCurrentEvidence,
    validate_structure_review_receipt,
)

STRUCTURE_REVIEW_REPLAY_SCHEMA_VERSION = "chem_compute_core.structure_review_replay.v1"


class _ReplayModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class StructureReviewReplayReducerInput(_ReplayModel):
    deterministic_findings: tuple[StructureReviewFinding, ...] = ()
    issued_at: datetime
    valid_until: datetime | None = None


class StructureReviewReplayExpected(_ReplayModel):
    outcome: StructureReviewOutcome
    blockers: tuple[str, ...] = ()
    consumption_status: StructureReviewConsumptionStatus


class StructureReviewReplayDocument(_ReplayModel):
    """Self-contained, typed replay input for the structure-review reducer."""

    schema_version: str = STRUCTURE_REVIEW_REPLAY_SCHEMA_VERSION
    authority_snapshot_evidence: ResolvedEvidenceEnvelope[StructureReviewAuthoritySnapshot]
    authority_resolution_evidence: ResolvedEvidenceEnvelope[
        StructureReviewAuthorityResolutionReceipt
    ]
    resolved_request: ResolvedStructureReviewRequest
    render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = Field(
        min_length=1
    )
    image_render_backend_evidence: tuple[ResolvedEvidenceEnvelope[RenderBackendReceipt], ...] = (
        Field(default=(), exclude_if=lambda value: not value)
    )
    path_evidence_bindings: tuple[StructureReviewPathEvidenceBinding, ...] = Field(
        default=(),
        exclude_if=lambda value: not value,
    )
    agent_review_evidence: tuple[ResolvedEvidenceEnvelope[AgentReviewReceipt], ...] = Field(
        min_length=1
    )
    reviewer_authority_evidence: tuple[
        ResolvedEvidenceEnvelope[ReviewerAuthorityResolutionReceipt], ...
    ] = Field(min_length=1)
    reducer_input: StructureReviewReplayReducerInput
    consumer_current_evidence: ResolvedEvidenceEnvelope[StructureReviewCurrentEvidence]
    consumption_request: StructureReviewConsumptionRequest
    expected: StructureReviewReplayExpected

    # Scenario labels keep fixture discovery readable without replacing typed inputs.
    scenario: str = Field(min_length=1)
    task_family: str | None = None
    task_intent: str | None = None
    required_backend_ids: tuple[str, ...] | None = None
    required_view_ids: tuple[str, ...] | None = None
    required_reviewer_roster: tuple[str, ...] | None = None
    raw_source_sha256: str | None = None
    subject_manifest_sha256: str | None = None
    provided_backend_ids: tuple[str, ...] | None = None
    expected_blocker: str | None = None
    finding: StructureReviewFinding | None = None
    majority_pass_count: int | None = None
    changed_field: str | None = None
    replacement_sha256: str | None = None
    expected_outcome: StructureReviewOutcome | None = None
    expected_consumption_status: StructureReviewConsumptionStatus | None = None

    @model_validator(mode="after")
    def validate_replay_bindings(self) -> StructureReviewReplayDocument:
        if self.schema_version != STRUCTURE_REVIEW_REPLAY_SCHEMA_VERSION:
            raise ValueError("structure review replay schema version mismatch")

        snapshot = self.authority_snapshot_evidence
        authority = self.authority_resolution_evidence
        if snapshot.object_type != "structure_review_authority_snapshot":
            raise ValueError("replay authority snapshot evidence type mismatch")
        if authority.object_type != "structure_review_authority_resolution_receipt":
            raise ValueError("replay authority resolution evidence type mismatch")
        if self.resolved_request.authority_snapshot_evidence != snapshot:
            raise ValueError("replay authority snapshot binding mismatch")
        if self.resolved_request.authority_resolution_evidence != authority:
            raise ValueError("replay authority resolution binding mismatch")

        current = self.consumer_current_evidence
        if current.object_type != "structure_review_current_evidence":
            raise ValueError("replay current evidence type mismatch")
        if current.object_ref != self.consumption_request.current_evidence_ref:
            raise ValueError("replay consumption reference mismatch")
        if current.content.authority_snapshot_evidence != snapshot:
            raise ValueError("replay current authority snapshot binding mismatch")
        if current.content.authority_resolution_evidence != authority:
            raise ValueError("replay current authority resolution binding mismatch")
        if current.content.image_render_backend_evidence != self.image_render_backend_evidence:
            raise ValueError("replay current image render evidence binding mismatch")
        if current.content.path_evidence_bindings != self.path_evidence_bindings:
            raise ValueError("replay current path evidence binding mismatch")

        requirements = self.resolved_request.resolved_requirements
        metadata_bindings = (
            ("task_family", self.task_family, requirements.task_family),
            ("task_intent", self.task_intent, requirements.task_intent),
            ("required_backend_ids", self.required_backend_ids, requirements.required_backend_ids),
            ("required_view_ids", self.required_view_ids, requirements.required_view_ids),
            (
                "required_reviewer_roster",
                self.required_reviewer_roster,
                requirements.required_reviewer_roster,
            ),
        )
        for label, actual, expected in metadata_bindings:
            if actual is not None and actual != expected:
                raise ValueError(f"replay {label} metadata mismatch")

        if self.expected_outcome is not None and self.expected_outcome != self.expected.outcome:
            raise ValueError("replay expected outcome metadata mismatch")
        if (
            self.expected_consumption_status is not None
            and self.expected_consumption_status != self.expected.consumption_status
        ):
            raise ValueError("replay expected consumption metadata mismatch")
        if self.provided_backend_ids is not None:
            actual_backend_ids = tuple(
                evidence.content.backend_id for evidence in self.render_backend_evidence
            )
            if actual_backend_ids != self.provided_backend_ids:
                raise ValueError("replay provided backend metadata mismatch")

        raw_hashes = {binding.sha256 for binding in self.resolved_request.raw_source_bindings}
        if self.raw_source_sha256 is not None and self.raw_source_sha256 not in raw_hashes:
            raise ValueError("replay raw source metadata mismatch")
        if (
            self.subject_manifest_sha256 is not None
            and self.subject_manifest_sha256 != self.resolved_request.subject_manifest_sha256
        ):
            raise ValueError("replay subject manifest metadata mismatch")
        if (
            self.expected_blocker is not None
            and self.expected_blocker not in self.expected.blockers
        ):
            raise ValueError("replay expected blocker metadata mismatch")
        if self.finding is not None:
            finding_ids = {
                finding.finding_id
                for finding in (
                    *self.reducer_input.deterministic_findings,
                    *(
                        finding
                        for evidence in self.agent_review_evidence
                        for finding in evidence.content.findings
                    ),
                )
            }
            if self.finding.finding_id not in finding_ids:
                raise ValueError("replay finding metadata mismatch")
        if self.majority_pass_count is not None:
            pass_count = sum(
                evidence.content.outcome == "pass" for evidence in self.agent_review_evidence
            )
            if self.majority_pass_count != pass_count:
                raise ValueError("replay majority pass metadata mismatch")
        if (self.changed_field is None) != (self.replacement_sha256 is None):
            raise ValueError("replay changed field metadata is incomplete")
        if self.changed_field is not None:
            if not hasattr(current.content, self.changed_field):
                raise ValueError("replay changed field metadata is unknown")
            if getattr(current.content, self.changed_field) != self.replacement_sha256:
                raise ValueError("replay changed field metadata mismatch")

        receipt = reduce_structure_review(self.reduction_request())
        if receipt.outcome != self.expected.outcome:
            raise ValueError("replay expected outcome mismatch")
        if receipt.blockers != self.expected.blockers:
            raise ValueError("replay expected blockers mismatch")

        class ReplayResolver:
            def resolve(
                self, ref: DomainRef, expected_type: str, expected_version: str
            ) -> ResolvedEvidenceEnvelope[StructureReviewCurrentEvidence]:
                if ref != current.object_ref:
                    raise ValueError("replay resolver reference mismatch")
                if expected_type != "structure_review_current_evidence":
                    raise ValueError("replay resolver type mismatch")
                if expected_version != "1.0.0":
                    raise ValueError("replay resolver version mismatch")
                return current

        consumption = validate_structure_review_receipt(
            receipt,
            self.consumption_request,
            ReplayResolver(),
        )
        if consumption.status != self.expected.consumption_status:
            raise ValueError("replay expected consumption status mismatch")
        return self

    def reduction_request(self) -> StructureReviewReductionRequest:
        return StructureReviewReductionRequest(
            resolved_request=self.resolved_request,
            render_backend_evidence=self.render_backend_evidence,
            image_render_backend_evidence=self.image_render_backend_evidence,
            path_evidence_bindings=self.path_evidence_bindings,
            deterministic_findings=self.reducer_input.deterministic_findings,
            agent_review_evidence=self.agent_review_evidence,
            reviewer_authority_evidence=self.reviewer_authority_evidence,
            issued_at=self.reducer_input.issued_at,
            valid_until=self.reducer_input.valid_until,
        )


__all__ = [
    "STRUCTURE_REVIEW_REPLAY_SCHEMA_VERSION",
    "StructureReviewReplayDocument",
    "StructureReviewReplayExpected",
    "StructureReviewReplayReducerInput",
]
