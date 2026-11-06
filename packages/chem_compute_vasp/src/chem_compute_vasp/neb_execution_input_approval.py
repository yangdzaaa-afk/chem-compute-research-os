from __future__ import annotations

from datetime import UTC, datetime
from typing import Literal, Self

from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, Severity
from chem_compute_core.evidence_resolution import canonical_model_sha256
from chem_compute_core.structure_review import StructureReviewOutcome
from chem_compute_core.submission_gate import SubmissionInputManifest
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebInputQualificationEvidence,
    VaspNebStructureReviewQualificationBinding,
)

VASP_NEB_EXECUTION_INPUT_APPROVAL_VERSION = "chem_compute_vasp.neb_execution_input_approval.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"
_ROOT_FILE_SET = frozenset(
    {
        "INCAR",
        "KPOINTS",
        "POTCAR",
        "POTCAR.manifest.json",
        "NEB_IMAGES.manifest.json",
        "submit.sh",
    }
)


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class _VaspNebExecutionInputApprovalPayload(_FrozenModel):
    contract_version: str = VASP_NEB_EXECUTION_INPUT_APPROVAL_VERSION
    task_ref: DomainRef
    expected_manifest: SubmissionInputManifest
    input_evidence: VaspNebInputQualificationEvidence
    structure_review: VaspNebStructureReviewQualificationBinding
    image_ids: tuple[str, ...] = Field(min_length=3, max_length=32)
    image_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    potcar_policy_ref: DomainRef
    potcar_sha256: str = Field(pattern=_SHA256_PATTERN)
    potcar_size_bytes: int = Field(gt=0)
    approved_at: datetime
    valid_until: datetime
    can_submit: bool
    potcar_content_exposed: Literal[False] = False
    scientific_success: Literal[False] = False
    claim_release_performed: Literal[False] = False
    capability_promotion_performed: Literal[False] = False

    @field_validator("approved_at", "valid_until")
    @classmethod
    def normalize_timestamp(cls, value: datetime) -> datetime:
        return _utc(value)

    @model_validator(mode="after")
    def validate_payload(self) -> Self:
        if self.contract_version != VASP_NEB_EXECUTION_INPUT_APPROVAL_VERSION:
            raise ValueError("NEB execution input approval contract version mismatch")
        if self.task_ref.ref_type != "calculation_task":
            raise ValueError("NEB execution task ref type mismatch")
        if self.input_evidence.input_set_ref.ref_type != "materialized_input_bundle":
            raise ValueError("NEB execution input-set ref type mismatch")
        if self.potcar_policy_ref.ref_type != "potcar_policy":
            raise ValueError("NEB execution POTCAR policy ref type mismatch")
        if self.valid_until <= self.approved_at:
            raise ValueError("NEB execution input approval validity window is invalid")
        if self.image_ids != self.input_evidence.image_ids:
            raise ValueError("NEB execution image IDs do not match input evidence")
        if self.image_ids != self.structure_review.image_ids:
            raise ValueError("NEB execution image IDs do not match structure review")
        if self.input_evidence.neb_images != len(self.image_ids) - 2:
            raise ValueError("NEB execution IMAGES count mismatch")
        if self.input_evidence.input_set_sha256 != self.expected_manifest.content_sha256:
            raise ValueError("NEB execution input evidence manifest mismatch")
        files = _manifest_files(self.expected_manifest)
        if files.get("INCAR") != self.input_evidence.incar_sha256:
            raise ValueError("NEB execution INCAR evidence mismatch")
        if files.get("POTCAR") != self.potcar_sha256:
            raise ValueError("NEB execution POTCAR evidence mismatch")
        if files.get("NEB_IMAGES.manifest.json") != self.image_manifest_sha256:
            raise ValueError("NEB execution image manifest evidence mismatch")
        if self.expected_manifest.structure_sha256 != self.image_manifest_sha256:
            raise ValueError("NEB execution structure manifest binding mismatch")
        if files.get("submit.sh") != self.expected_manifest.script_sha256:
            raise ValueError("NEB execution submission script binding mismatch")
        _validate_file_set(files, self.image_ids)
        expected_can_submit = _upstreams_pass(
            self.input_evidence,
            self.structure_review,
            evaluated_at=self.approved_at,
        )
        if self.can_submit != expected_can_submit:
            raise ValueError("NEB execution input approval status mismatch")
        return self


class VaspNebExecutionInputApprovalV1(_VaspNebExecutionInputApprovalPayload):
    approval_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(
        cls,
        *,
        task_ref: DomainRef,
        expected_manifest: SubmissionInputManifest,
        input_evidence: VaspNebInputQualificationEvidence,
        structure_review: VaspNebStructureReviewQualificationBinding,
        image_manifest_sha256: str,
        potcar_policy_ref: DomainRef,
        potcar_sha256: str,
        potcar_size_bytes: int,
        approved_at: datetime,
        valid_until: datetime,
    ) -> VaspNebExecutionInputApprovalV1:
        checked_input = VaspNebInputQualificationEvidence.model_validate(
            input_evidence.model_dump(mode="python")
        )
        checked_review = VaspNebStructureReviewQualificationBinding.model_validate(
            structure_review.model_dump(mode="python")
        )
        normalized_approved_at = _utc(approved_at)
        payload = _VaspNebExecutionInputApprovalPayload(
            task_ref=task_ref,
            expected_manifest=expected_manifest,
            input_evidence=checked_input,
            structure_review=checked_review,
            image_ids=checked_input.image_ids,
            image_manifest_sha256=image_manifest_sha256.lower(),
            potcar_policy_ref=potcar_policy_ref,
            potcar_sha256=potcar_sha256.lower(),
            potcar_size_bytes=potcar_size_bytes,
            approved_at=normalized_approved_at,
            valid_until=_utc(valid_until),
            can_submit=_upstreams_pass(
                checked_input,
                checked_review,
                evaluated_at=normalized_approved_at,
            ),
        )
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            approval_id=f"vasp-neb-execution-input-approval.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebExecutionInputApprovalPayload.model_validate(
            self.model_dump(mode="python", exclude={"approval_id", "content_sha256"})
        )
        digest = canonical_model_sha256(payload)
        if self.content_sha256 != digest:
            raise ValueError("NEB execution input approval hash mismatch")
        if self.approval_id != f"vasp-neb-execution-input-approval.{digest}":
            raise ValueError("NEB execution input approval ID mismatch")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.approval_id,
            ref_type="vasp_neb_execution_input_approval",
        )


def evaluate_vasp_neb_execution_input_approval(
    expected_manifest: SubmissionInputManifest,
    approval: VaspNebExecutionInputApprovalV1 | None,
    *,
    evaluated_at: datetime,
) -> GateResult:
    blockers: list[str] = []
    try:
        manifest = SubmissionInputManifest.model_validate(
            expected_manifest.model_dump(mode="python")
        )
        if approval is None:
            raise AttributeError("NEB execution input approval missing")
        checked = VaspNebExecutionInputApprovalV1.model_validate(approval.model_dump(mode="python"))
    except (AttributeError, TypeError, ValueError):
        blockers.append("invalid_neb_execution_input_approval")
        return _gate(blockers, evidence_refs=[])

    now = _utc(evaluated_at)
    actual_files = _manifest_files(manifest)
    approved_files = _manifest_files(checked.expected_manifest)
    expected_image_paths = {f"{image_id}/POSCAR" for image_id in checked.image_ids}
    actual_image_paths = {
        path for path in actual_files if path.count("/") == 1 and path.endswith("/POSCAR")
    }
    if actual_image_paths != expected_image_paths:
        blockers.append("neb_execution_image_file_set_mismatch")
    allowed_paths = _ROOT_FILE_SET | expected_image_paths
    if set(actual_files).difference(allowed_paths):
        blockers.append("neb_execution_unapproved_file")
    if set(actual_files).intersection(_ROOT_FILE_SET) != _ROOT_FILE_SET:
        blockers.append("neb_execution_root_file_set_mismatch")
    if manifest != checked.expected_manifest or actual_files != approved_files:
        blockers.append("neb_execution_manifest_mismatch")
    if actual_files.get("POTCAR") != checked.potcar_sha256:
        blockers.append("neb_execution_potcar_hash_mismatch")
    if actual_files.get("NEB_IMAGES.manifest.json") != checked.image_manifest_sha256:
        blockers.append("neb_execution_image_manifest_hash_mismatch")
    if actual_files.get("INCAR") != checked.input_evidence.incar_sha256:
        blockers.append("neb_execution_incar_hash_mismatch")
    if manifest.content_sha256 != checked.input_evidence.input_set_sha256:
        blockers.append("neb_execution_input_set_hash_mismatch")
    if checked.input_evidence.input_consistency_gate.status is not GateStatus.PASS:
        blockers.append("neb_execution_input_consistency_not_passed")
    if checked.input_evidence.parameter_reason_gate.status is not GateStatus.PASS:
        blockers.append("neb_execution_parameter_reason_not_passed")
    if checked.structure_review.outcome is not StructureReviewOutcome.PASS:
        blockers.append("neb_execution_structure_review_not_passed")
    if now > checked.structure_review.valid_until:
        blockers.append("neb_execution_structure_review_expired")
    if now < checked.approved_at:
        blockers.append("neb_execution_approval_not_yet_valid")
    if now > checked.valid_until:
        blockers.append("neb_execution_approval_expired")
    if not checked.can_submit:
        blockers.append("neb_execution_approval_not_approved")
    return _gate(
        blockers,
        evidence_refs=[
            checked.approval_id,
            checked.input_evidence.evidence_id,
            checked.structure_review.binding_id,
            checked.potcar_policy_ref.ref_id,
        ],
    )


def _validate_file_set(files: dict[str, str], image_ids: tuple[str, ...]) -> None:
    expected = _ROOT_FILE_SET | {f"{image_id}/POSCAR" for image_id in image_ids}
    if set(files) != expected:
        raise ValueError("NEB execution input file set mismatch")


def _manifest_files(manifest: SubmissionInputManifest) -> dict[str, str]:
    return {binding.label: binding.sha256 for binding in manifest.files}


def _upstreams_pass(
    input_evidence: VaspNebInputQualificationEvidence,
    structure_review: VaspNebStructureReviewQualificationBinding,
    *,
    evaluated_at: datetime,
) -> bool:
    return (
        input_evidence.input_consistency_gate.status is GateStatus.PASS
        and input_evidence.parameter_reason_gate.status is GateStatus.PASS
        and structure_review.outcome is StructureReviewOutcome.PASS
        and _utc(evaluated_at) <= structure_review.valid_until
    )


def _gate(blockers: list[str], *, evidence_refs: list[str]) -> GateResult:
    unique = list(dict.fromkeys(blockers))
    return GateResult(
        gate_id="vasp.neb.execution_input_approval.v1",
        status=GateStatus.FAIL if unique else GateStatus.PASS,
        severity=Severity.HIGH if unique else Severity.INFO,
        message=(
            "NEB execution inputs are not fully bound to current approval evidence."
            if unique
            else "NEB execution inputs match current approval evidence."
        ),
        evidence_refs=evidence_refs,
        blockers=unique,
        recommendations=[f"Resolve blocker: {blocker}" for blocker in unique],
    )


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("NEB execution timestamps must be timezone-aware")
    return value.astimezone(UTC)


__all__ = [
    "VASP_NEB_EXECUTION_INPUT_APPROVAL_VERSION",
    "VaspNebExecutionInputApprovalV1",
    "evaluate_vasp_neb_execution_input_approval",
]
