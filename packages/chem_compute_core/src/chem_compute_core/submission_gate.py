"""Atomic pre-submit admission gate.

One decision binds resources, duplicates, parent, structure/restart hashes,
authorization, script/input hashes, and budget. Passing this gate does not
submit a scheduler job, qualify science, release claims, or promote capability.
"""

from __future__ import annotations

import json
from datetime import datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import PurePosixPath, PureWindowsPath
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.contracts import DomainRef
from chem_compute_core.final_input_approval import FinalInputApprovalV2
from chem_compute_core.production_isolation import (
    ProductionIsolationBindingV1,
    ProductionIsolationRequirementV1,
    ProductionIsolationVerificationStatus,
    ProductionIsolationVerificationV1,
)

SUBMISSION_GATE_CONTRACT_VERSION = "chem_compute_core.submission_gate.v2"
SUBMISSION_GATE_V3_CONTRACT_VERSION = "chem_compute_core.submission_gate.v3"
SUBMISSION_APPROVAL_BINDING_CONTRACT_VERSION = "chem_compute_core.submission_approval_binding.v1"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class SubmissionGateStatus(StrEnum):
    ADMITTED = "admitted"
    BLOCKED = "blocked"


class SubmissionGateBlockerCode(StrEnum):
    MISSING_AUTHORIZATION = "missing_authorization"
    AUTHORIZATION_PROFILE_MISMATCH = "authorization_profile_mismatch"
    DUPLICATE_ACTIVE_TASK = "duplicate_active_task"
    PARENT_NOT_READY = "parent_not_ready"
    RESOURCE_BUDGET_EXCEEDED = "resource_budget_exceeded"
    MISSING_STRUCTURE_HASH = "missing_structure_hash"
    RESTART_HASH_MISMATCH = "restart_hash_mismatch"
    SCRIPT_HASH_MISMATCH = "script_hash_mismatch"
    INPUT_HASH_MISMATCH = "input_hash_mismatch"
    FENCING_TOKEN_STALE = "fencing_token_stale"
    MISSING_FENCING_TOKEN = "missing_fencing_token"
    FINAL_INPUT_APPROVAL_NOT_APPROVED = "final_input_approval_v2_not_approved"
    FINAL_INPUT_APPROVAL_CANDIDATE_MISMATCH = "final_input_approval_candidate_mismatch"
    STRUCTURE_HASH_MISMATCH = "structure_hash_mismatch"
    LOCAL_MANIFEST_MISMATCH = "local_materialized_manifest_mismatch"
    STAGED_MANIFEST_MISMATCH = "staged_manifest_mismatch"
    STAGING_READBACK_UNTRUSTED = "staging_readback_untrusted"
    STAGING_AUTHORIZATION_MISMATCH = "staging_authorization_mismatch"
    STAGING_PROFILE_MISMATCH = "staging_profile_mismatch"
    STAGING_IDENTITY_COLLISION = "staging_identity_collision"
    PRODUCTION_ISOLATION_UNVERIFIED = "production_isolation_unverified"
    READBACK_ORDER_INVALID = "readback_order_invalid"
    AUTHORITY_STALE = "authority_stale"
    RUNTIME_STALE = "runtime_stale"
    PROFILE_STALE = "profile_stale"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class SubmissionHashBinding(_FrozenModel):
    label: str = Field(min_length=1)
    sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("label")
    @classmethod
    def validate_label(cls, value: str) -> str:
        path = PurePosixPath(value)
        if (
            not value.strip()
            or "\\" in value
            or any(character in value for character in "\r\n\0")
            or path.is_absolute()
            or PureWindowsPath(value).drive
            or path.as_posix() != value
            or any(part in {"", ".", ".."} for part in path.parts)
        ):
            raise ValueError("submission hash label must be a bounded relative POSIX path")
        return value

    @field_validator("sha256")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        return value.lower()


class SubmissionApprovalBindingV1(_FrozenModel):
    contract_version: str = SUBMISSION_APPROVAL_BINDING_CONTRACT_VERSION
    approval_ref: DomainRef
    approved: bool
    expected_input_hashes: tuple[SubmissionHashBinding, ...] = Field(min_length=1)
    structure_sha256: str = Field(pattern=_SHA256_PATTERN)
    evidence_refs: tuple[DomainRef, ...] = ()

    @field_validator("structure_sha256")
    @classmethod
    def normalize_structure_sha(cls, value: str) -> str:
        return value.lower()

    @model_validator(mode="after")
    def validate_binding(self) -> Self:
        if self.contract_version != SUBMISSION_APPROVAL_BINDING_CONTRACT_VERSION:
            raise ValueError("submission approval binding contract version mismatch")
        labels = [item.label for item in self.expected_input_hashes]
        if len(labels) != len(set(labels)):
            raise ValueError("submission approval input labels must be unique")
        return self


class SubmissionInputManifest(_FrozenModel):
    manifest_id: str
    content_sha256: str = Field(pattern=_SHA256_PATTERN)
    namespace: str = Field(min_length=1)
    files: tuple[SubmissionHashBinding, ...] = Field(min_length=1)
    structure_sha256: str = Field(pattern=_SHA256_PATTERN)
    script_sha256: str = Field(pattern=_SHA256_PATTERN)
    restart_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)

    @classmethod
    def issue(
        cls,
        *,
        namespace: str,
        files: tuple[SubmissionHashBinding, ...],
        structure_sha256: str,
        script_sha256: str,
        restart_sha256: str | None = None,
    ) -> SubmissionInputManifest:
        values = {
            "namespace": namespace,
            "files": tuple(
                SubmissionHashBinding.model_validate(item.model_dump(mode="python"))
                for item in files
            ),
            "structure_sha256": structure_sha256.lower(),
            "script_sha256": script_sha256.lower(),
            "restart_sha256": (None if restart_sha256 is None else restart_sha256.lower()),
        }
        digest = _sha256_json(_json_payload(values))
        return cls(
            manifest_id=f"submission-input-manifest.{digest}",
            content_sha256=digest,
            **values,
        )

    @field_validator("content_sha256", "structure_sha256", "script_sha256", "restart_sha256")
    @classmethod
    def normalize_manifest_sha(cls, value: str | None) -> str | None:
        return None if value is None else value.lower()

    @model_validator(mode="after")
    def validate_manifest(self) -> Self:
        labels = [item.label for item in self.files]
        if len(labels) != len(set(labels)):
            raise ValueError("submission manifest labels must be unique")
        normalized_namespace = self.namespace.replace("\\", "/")
        namespace_parts = normalized_namespace.split("/")
        if (
            not self.namespace.strip()
            or normalized_namespace.startswith("/")
            or PureWindowsPath(self.namespace).drive
            or any(part in {"", ".", ".."} for part in namespace_parts)
        ):
            raise ValueError("submission manifest namespace must be relative and bounded")
        file_hashes = {item.sha256 for item in self.files}
        if self.structure_sha256 not in file_hashes:
            raise ValueError("submission manifest structure hash must bind a file")
        if self.script_sha256 not in file_hashes:
            raise ValueError("submission manifest script hash must bind a file")
        if self.restart_sha256 is not None and self.restart_sha256 not in file_hashes:
            raise ValueError("submission manifest restart hash must bind a file")
        values = self.model_dump(mode="python", exclude={"manifest_id", "content_sha256"})
        expected = _sha256_json(_json_payload(values))
        if self.content_sha256 != expected:
            raise ValueError("submission manifest content hash mismatch")
        if self.manifest_id != f"submission-input-manifest.{expected}":
            raise ValueError("submission manifest id mismatch")
        return self


class TrustedSubmissionReadback(_FrozenModel):
    receipt_id: str
    content_sha256: str = Field(pattern=_SHA256_PATTERN)
    manifest: SubmissionInputManifest
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    service_identity: str = Field(min_length=1)
    caller_identity: str = Field(min_length=1)
    scheduler_identity: str = Field(min_length=1)
    isolation_authority_ref: DomainRef
    read_at: datetime
    content_addressed: bool
    immutable: bool
    path_safety_verified: bool
    overwrite_allowed: bool
    production_isolation_verified: bool

    @classmethod
    def issue(cls, **values: object) -> TrustedSubmissionReadback:
        manifest = values.get("manifest")
        if not isinstance(manifest, SubmissionInputManifest):
            raise TypeError("trusted submission readback requires a typed manifest")
        checked_manifest = SubmissionInputManifest.model_validate(
            manifest.model_dump(mode="python")
        )
        checked_values = {**values, "manifest": checked_manifest}
        digest = _sha256_json(_json_payload(checked_values))
        return cls(
            receipt_id=f"trusted-submission-readback.{digest}",
            content_sha256=digest,
            **checked_values,
        )

    @model_validator(mode="after")
    def validate_readback(self) -> Self:
        if self.isolation_authority_ref.ref_type != "staging_isolation_authority":
            raise ValueError("staging isolation authority ref type mismatch")
        values = self.model_dump(mode="python", exclude={"receipt_id", "content_sha256"})
        expected = _sha256_json(_json_payload(values))
        if self.content_sha256 != expected:
            raise ValueError("trusted submission readback content hash mismatch")
        if self.receipt_id != f"trusted-submission-readback.{expected}":
            raise ValueError("trusted submission readback id mismatch")
        return self


class SubmissionGateRequest(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    requested_at: datetime
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    ticket_runner_profile_ref: str = Field(min_length=1)
    fencing_token: int | None = Field(default=None, ge=1)
    highest_fencing_token: int | None = Field(default=None, ge=1)
    parent_ready: bool
    active_duplicate: bool
    requested_cpus: int = Field(ge=1)
    budget_cpus: int = Field(ge=1)
    structure_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    restart_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    expected_restart_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    script_hash: str = Field(pattern=_SHA256_PATTERN)
    expected_script_hash: str = Field(pattern=_SHA256_PATTERN)
    input_hashes: tuple[SubmissionHashBinding, ...] = ()
    expected_input_hashes: tuple[SubmissionHashBinding, ...] = ()
    purpose: str = Field(min_length=1)

    @field_validator(
        "structure_hash",
        "restart_hash",
        "expected_restart_hash",
        "script_hash",
        "expected_script_hash",
    )
    @classmethod
    def normalize_optional_sha(cls, value: str | None) -> str | None:
        return None if value is None else value.lower()

    @model_validator(mode="after")
    def validate_input_hash_labels(self) -> Self:
        labels = [item.label for item in self.input_hashes]
        if len(labels) != len(set(labels)):
            raise ValueError("input hash labels must be unique")
        expected_labels = [item.label for item in self.expected_input_hashes]
        if len(expected_labels) != len(set(expected_labels)):
            raise ValueError("expected input hash labels must be unique")
        return self


class SubmissionGateDecision(_FrozenModel):
    contract_version: str = SUBMISSION_GATE_CONTRACT_VERSION
    status: SubmissionGateStatus
    campaign_id: str
    task_key: str
    decision_sha256: str = Field(pattern=_SHA256_PATTERN)
    blockers: tuple[SubmissionGateBlockerCode, ...] = ()
    admitted_at: datetime | None = None
    authorization_ref: str
    runner_profile_ref: str
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    can_submit: bool = False
    can_promote_to_success: bool = False
    can_release_claim: bool = False

    @model_validator(mode="after")
    def validate_status_consistency(self) -> Self:
        if self.status is SubmissionGateStatus.ADMITTED:
            if self.blockers or not self.can_submit or self.admitted_at is None:
                raise ValueError("admitted decisions require empty blockers and admitted_at")
        else:
            if not self.blockers or self.can_submit or self.admitted_at is not None:
                raise ValueError("blocked decisions require blockers and no admission")
        if self.can_promote_to_success or self.can_release_claim:
            raise ValueError("submission gate cannot promote science or release claims")
        return self


class SubmissionGateV3Request(_FrozenModel):
    campaign_id: str = Field(min_length=1)
    task_key: str = Field(min_length=1)
    requested_at: datetime
    authorization_ref: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    ticket_runner_profile_ref: str = Field(min_length=1)
    fencing_token: int | None = Field(default=None, ge=1)
    highest_fencing_token: int | None = Field(default=None, ge=1)
    parent_ready: bool
    active_duplicate: bool
    requested_cpus: int = Field(ge=1)
    budget_cpus: int = Field(ge=1)
    expected_restart_hash: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    expected_script_hash: str = Field(pattern=_SHA256_PATTERN)
    expected_input_hashes: tuple[SubmissionHashBinding, ...] = ()
    purpose: str = Field(min_length=1)
    final_input_approval: FinalInputApprovalV2 | None = None
    submission_approval: SubmissionApprovalBindingV1 | None = None
    expected_local_manifest: SubmissionInputManifest
    local_readback: TrustedSubmissionReadback
    expected_staged_manifest: SubmissionInputManifest
    expected_staged_ref: DomainRef
    staged_readback: TrustedSubmissionReadback
    production_isolation_requirement: ProductionIsolationRequirementV1 | None = None
    production_isolation_verification: ProductionIsolationVerificationV1 | None = None
    authority_fresh: bool
    runtime_fresh: bool
    profile_fresh: bool

    @field_validator("expected_restart_hash", "expected_script_hash")
    @classmethod
    def normalize_expected_sha(cls, value: str | None) -> str | None:
        return None if value is None else value.lower()

    @model_validator(mode="after")
    def validate_expected_hash_labels(self) -> Self:
        labels = [item.label for item in self.expected_input_hashes]
        if len(labels) != len(set(labels)):
            raise ValueError("expected input hash labels must be unique")
        if (self.final_input_approval is None) == (self.submission_approval is None):
            raise ValueError("submission gate v3 requires exactly one approval authority")
        return self


class SubmissionGateV3(_FrozenModel):
    contract_version: str = SUBMISSION_GATE_V3_CONTRACT_VERSION
    request: SubmissionGateV3Request
    status: SubmissionGateStatus
    decision_sha256: str = Field(pattern=_SHA256_PATTERN)
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    blockers: tuple[SubmissionGateBlockerCode, ...] = ()
    admitted_at: datetime | None = None
    authorization_ref: str
    runner_profile_ref: str
    final_input_approval_ref: DomainRef
    local_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    staged_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    staged_readback_receipt_ref: DomainRef
    production_isolation_verification_ref: DomainRef | None = None
    can_submit: bool = False
    can_promote_to_success: bool = False
    can_release_claim: bool = False

    @model_validator(mode="after")
    def validate_v3_decision(self) -> Self:
        request = SubmissionGateV3Request.model_validate(self.request.model_dump(mode="python"))
        blockers = _submission_gate_v3_blockers(request)
        request_sha = submission_gate_v3_request_sha256(request)
        status = SubmissionGateStatus.ADMITTED if not blockers else SubmissionGateStatus.BLOCKED
        expected_decision_sha = _submission_gate_v3_decision_sha256(
            request, request_sha, blockers, status
        )
        if self.contract_version != SUBMISSION_GATE_V3_CONTRACT_VERSION:
            raise ValueError("submission gate v3 contract version mismatch")
        if self.request_sha256 != request_sha:
            raise ValueError("submission gate v3 request hash mismatch")
        if self.decision_sha256 != expected_decision_sha:
            raise ValueError("submission gate v3 decision hash mismatch")
        if self.blockers != blockers or self.status is not status:
            raise ValueError("submission gate v3 decision does not match request")
        if self.authorization_ref != request.authorization_ref:
            raise ValueError("submission gate v3 authorization binding mismatch")
        if self.runner_profile_ref != request.runner_profile_ref:
            raise ValueError("submission gate v3 runner profile binding mismatch")
        expected_approval_ref = _submission_approval_binding(request).approval_ref
        if self.final_input_approval_ref != expected_approval_ref:
            raise ValueError("submission gate v3 final approval binding mismatch")
        if self.local_manifest_sha256 != request.local_readback.manifest.content_sha256:
            raise ValueError("submission gate v3 local manifest binding mismatch")
        if self.staged_manifest_sha256 != request.staged_readback.manifest.content_sha256:
            raise ValueError("submission gate v3 staged manifest binding mismatch")
        expected_readback_ref = DomainRef(
            ref_id=request.staged_readback.receipt_id,
            ref_type="trusted_submission_readback",
        )
        if self.staged_readback_receipt_ref != expected_readback_ref:
            raise ValueError("submission gate v3 staged readback binding mismatch")
        expected_verification_ref = (
            None
            if request.production_isolation_verification is None
            else request.production_isolation_verification.ref()
        )
        if self.production_isolation_verification_ref != expected_verification_ref:
            raise ValueError("submission gate v3 production-isolation binding mismatch")
        if status is SubmissionGateStatus.ADMITTED:
            if not self.can_submit or self.admitted_at != request.requested_at:
                raise ValueError("admitted submission gate v3 decision is inconsistent")
        elif self.can_submit or self.admitted_at is not None:
            raise ValueError("blocked submission gate v3 decision is inconsistent")
        if self.can_promote_to_success or self.can_release_claim:
            raise ValueError("submission gate v3 cannot promote science or release claims")
        return self


def submission_gate_request_sha256(request: SubmissionGateRequest) -> str:
    payload = request.model_dump(mode="json")
    return sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode(
            "utf-8"
        )
    ).hexdigest()


def evaluate_submission_gate(request: SubmissionGateRequest) -> SubmissionGateDecision:
    request = SubmissionGateRequest.model_validate(request.model_dump(mode="json"))
    blockers: list[SubmissionGateBlockerCode] = []

    if not request.authorization_ref.strip():
        blockers.append(SubmissionGateBlockerCode.MISSING_AUTHORIZATION)
    if request.runner_profile_ref != request.ticket_runner_profile_ref:
        blockers.append(SubmissionGateBlockerCode.AUTHORIZATION_PROFILE_MISMATCH)
    if request.active_duplicate:
        blockers.append(SubmissionGateBlockerCode.DUPLICATE_ACTIVE_TASK)
    if not request.parent_ready:
        blockers.append(SubmissionGateBlockerCode.PARENT_NOT_READY)
    if request.requested_cpus > request.budget_cpus:
        blockers.append(SubmissionGateBlockerCode.RESOURCE_BUDGET_EXCEEDED)
    if not request.structure_hash:
        blockers.append(SubmissionGateBlockerCode.MISSING_STRUCTURE_HASH)
    if request.expected_restart_hash is not None and (
        request.restart_hash is None or request.restart_hash != request.expected_restart_hash
    ):
        blockers.append(SubmissionGateBlockerCode.RESTART_HASH_MISMATCH)
    if request.script_hash != request.expected_script_hash:
        blockers.append(SubmissionGateBlockerCode.SCRIPT_HASH_MISMATCH)

    expected_by_label = {item.label: item.sha256 for item in request.expected_input_hashes}
    actual_by_label = {item.label: item.sha256 for item in request.input_hashes}
    if expected_by_label != actual_by_label:
        blockers.append(SubmissionGateBlockerCode.INPUT_HASH_MISMATCH)

    if request.fencing_token is None or request.highest_fencing_token is None:
        blockers.append(SubmissionGateBlockerCode.MISSING_FENCING_TOKEN)
    elif request.fencing_token != request.highest_fencing_token:
        blockers.append(SubmissionGateBlockerCode.FENCING_TOKEN_STALE)

    request_sha = submission_gate_request_sha256(request)
    status = SubmissionGateStatus.ADMITTED if not blockers else SubmissionGateStatus.BLOCKED
    decision_payload = {
        "blockers": [code.value for code in blockers],
        "campaign_id": request.campaign_id,
        "contract_version": SUBMISSION_GATE_CONTRACT_VERSION,
        "request_sha256": request_sha,
        "status": status.value,
        "task_key": request.task_key,
    }
    decision_sha = sha256(
        json.dumps(
            decision_payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True
        ).encode("utf-8")
    ).hexdigest()
    return SubmissionGateDecision(
        status=status,
        campaign_id=request.campaign_id,
        task_key=request.task_key,
        decision_sha256=decision_sha,
        blockers=tuple(blockers),
        admitted_at=request.requested_at if status is SubmissionGateStatus.ADMITTED else None,
        authorization_ref=request.authorization_ref,
        runner_profile_ref=request.runner_profile_ref,
        request_sha256=request_sha,
        can_submit=status is SubmissionGateStatus.ADMITTED,
        can_promote_to_success=False,
        can_release_claim=False,
    )


def submission_gate_v3_request_sha256(request: SubmissionGateV3Request) -> str:
    checked = SubmissionGateV3Request.model_validate(request.model_dump(mode="python"))
    return _sha256_json(checked.model_dump(mode="json"))


def evaluate_submission_gate_v3(request: SubmissionGateV3Request) -> SubmissionGateV3:
    checked = SubmissionGateV3Request.model_validate(request.model_dump(mode="python"))
    blockers = _submission_gate_v3_blockers(checked)
    request_sha = submission_gate_v3_request_sha256(checked)
    status = SubmissionGateStatus.ADMITTED if not blockers else SubmissionGateStatus.BLOCKED
    decision_sha = _submission_gate_v3_decision_sha256(checked, request_sha, blockers, status)
    approval_ref = _submission_approval_binding(checked).approval_ref
    return SubmissionGateV3(
        request=checked,
        status=status,
        decision_sha256=decision_sha,
        request_sha256=request_sha,
        blockers=blockers,
        admitted_at=checked.requested_at if status is SubmissionGateStatus.ADMITTED else None,
        authorization_ref=checked.authorization_ref,
        runner_profile_ref=checked.runner_profile_ref,
        final_input_approval_ref=approval_ref,
        local_manifest_sha256=checked.local_readback.manifest.content_sha256,
        staged_manifest_sha256=checked.staged_readback.manifest.content_sha256,
        staged_readback_receipt_ref=DomainRef(
            ref_id=checked.staged_readback.receipt_id,
            ref_type="trusted_submission_readback",
        ),
        production_isolation_verification_ref=(
            None
            if checked.production_isolation_verification is None
            else checked.production_isolation_verification.ref()
        ),
        can_submit=status is SubmissionGateStatus.ADMITTED,
        can_promote_to_success=False,
        can_release_claim=False,
    )


def _submission_gate_v3_blockers(
    request: SubmissionGateV3Request,
) -> tuple[SubmissionGateBlockerCode, ...]:
    blockers: list[SubmissionGateBlockerCode] = []
    approval = _submission_approval_binding(request)
    local_readback = TrustedSubmissionReadback.model_validate(
        request.local_readback.model_dump(mode="python")
    )
    staged_readback = TrustedSubmissionReadback.model_validate(
        request.staged_readback.model_dump(mode="python")
    )

    if not approval.approved:
        blockers.append(SubmissionGateBlockerCode.FINAL_INPUT_APPROVAL_NOT_APPROVED)
    if request.runner_profile_ref != request.ticket_runner_profile_ref:
        blockers.append(SubmissionGateBlockerCode.AUTHORIZATION_PROFILE_MISMATCH)
    if request.active_duplicate:
        blockers.append(SubmissionGateBlockerCode.DUPLICATE_ACTIVE_TASK)
    if not request.parent_ready:
        blockers.append(SubmissionGateBlockerCode.PARENT_NOT_READY)
    if request.requested_cpus > request.budget_cpus:
        blockers.append(SubmissionGateBlockerCode.RESOURCE_BUDGET_EXCEEDED)
    if request.fencing_token is None or request.highest_fencing_token is None:
        blockers.append(SubmissionGateBlockerCode.MISSING_FENCING_TOKEN)
    elif request.fencing_token != request.highest_fencing_token:
        blockers.append(SubmissionGateBlockerCode.FENCING_TOKEN_STALE)
    if not request.authority_fresh:
        blockers.append(SubmissionGateBlockerCode.AUTHORITY_STALE)
    if not request.runtime_fresh:
        blockers.append(SubmissionGateBlockerCode.RUNTIME_STALE)
    if not request.profile_fresh:
        blockers.append(SubmissionGateBlockerCode.PROFILE_STALE)

    if request.expected_local_manifest.content_sha256 != local_readback.manifest.content_sha256:
        blockers.append(SubmissionGateBlockerCode.LOCAL_MANIFEST_MISMATCH)
    if request.expected_staged_manifest.content_sha256 != staged_readback.manifest.content_sha256:
        blockers.append(SubmissionGateBlockerCode.STAGED_MANIFEST_MISMATCH)
    if not (local_readback.read_at <= staged_readback.read_at <= request.requested_at):
        blockers.append(SubmissionGateBlockerCode.READBACK_ORDER_INVALID)

    local_files = {item.label: item.sha256 for item in local_readback.manifest.files}
    staged_files = {item.label: item.sha256 for item in staged_readback.manifest.files}
    if local_files != staged_files:
        blockers.append(SubmissionGateBlockerCode.STAGED_MANIFEST_MISMATCH)
    if local_readback.manifest.structure_sha256 != staged_readback.manifest.structure_sha256:
        blockers.append(SubmissionGateBlockerCode.STRUCTURE_HASH_MISMATCH)

    approval_files = {item.label: item.sha256 for item in approval.expected_input_hashes}
    if any(staged_files.get(label) != digest for label, digest in approval_files.items()):
        blockers.append(SubmissionGateBlockerCode.FINAL_INPUT_APPROVAL_CANDIDATE_MISMATCH)
    expected_structure = approval.structure_sha256
    if staged_readback.manifest.structure_sha256 != expected_structure:
        blockers.append(SubmissionGateBlockerCode.STRUCTURE_HASH_MISMATCH)

    if request.expected_restart_hash is not None and (
        staged_readback.manifest.restart_sha256 != request.expected_restart_hash
    ):
        blockers.append(SubmissionGateBlockerCode.RESTART_HASH_MISMATCH)
    if staged_readback.manifest.script_sha256 != request.expected_script_hash:
        blockers.append(SubmissionGateBlockerCode.SCRIPT_HASH_MISMATCH)
    expected_by_label = {item.label: item.sha256 for item in request.expected_input_hashes}
    actual_by_label = {
        label: digest for label, digest in staged_files.items() if label != "submit.sh"
    }
    if expected_by_label != actual_by_label:
        blockers.append(SubmissionGateBlockerCode.INPUT_HASH_MISMATCH)

    if not local_readback.path_safety_verified:
        blockers.append(SubmissionGateBlockerCode.STAGING_READBACK_UNTRUSTED)
    if (
        not staged_readback.content_addressed
        or not staged_readback.immutable
        or not staged_readback.path_safety_verified
        or staged_readback.overwrite_allowed
    ):
        blockers.append(SubmissionGateBlockerCode.STAGING_READBACK_UNTRUSTED)

    if not _production_isolation_verified(request, staged_readback):
        blockers.append(SubmissionGateBlockerCode.PRODUCTION_ISOLATION_UNVERIFIED)

    for readback in (local_readback, staged_readback):
        if (
            len(
                {
                    readback.service_identity,
                    readback.caller_identity,
                    readback.scheduler_identity,
                }
            )
            != 3
        ):
            blockers.append(SubmissionGateBlockerCode.STAGING_IDENTITY_COLLISION)
        if readback.authorization_ref != request.authorization_ref:
            blockers.append(SubmissionGateBlockerCode.STAGING_AUTHORIZATION_MISMATCH)
        if readback.runner_profile_ref != request.runner_profile_ref:
            blockers.append(SubmissionGateBlockerCode.STAGING_PROFILE_MISMATCH)

    return tuple(dict.fromkeys(blockers))


def _submission_gate_v3_decision_sha256(
    request: SubmissionGateV3Request,
    request_sha256: str,
    blockers: tuple[SubmissionGateBlockerCode, ...],
    status: SubmissionGateStatus,
) -> str:
    payload = {
        "authorization_ref": request.authorization_ref,
        "blockers": [blocker.value for blocker in blockers],
        "campaign_id": request.campaign_id,
        "contract_version": SUBMISSION_GATE_V3_CONTRACT_VERSION,
        "final_input_approval_id": _submission_approval_binding(request).approval_ref.ref_id,
        "local_manifest_sha256": request.local_readback.manifest.content_sha256,
        "request_sha256": request_sha256,
        "runner_profile_ref": request.runner_profile_ref,
        "staged_manifest_sha256": request.staged_readback.manifest.content_sha256,
        "staged_readback_receipt_id": request.staged_readback.receipt_id,
        "production_isolation_verification_id": (
            None
            if request.production_isolation_verification is None
            else request.production_isolation_verification.verification_id
        ),
        "status": status.value,
        "task_key": request.task_key,
    }
    return _sha256_json(payload)


def _submission_approval_binding(
    request: SubmissionGateV3Request,
) -> SubmissionApprovalBindingV1:
    if request.submission_approval is not None:
        return SubmissionApprovalBindingV1.model_validate(
            request.submission_approval.model_dump(mode="python")
        )
    if request.final_input_approval is None:
        raise ValueError("submission approval authority is missing")
    approval = FinalInputApprovalV2.model_validate(
        request.final_input_approval.model_dump(mode="python")
    )
    hashes = tuple(
        SubmissionHashBinding(label=item.logical_path, sha256=item.sha256)
        for item in approval.expected_input_bindings
    )
    structure_sha = next(
        (item.sha256 for item in hashes if item.label == "POSCAR"),
        "0" * 64,
    )
    return SubmissionApprovalBindingV1(
        approval_ref=approval.ref(),
        approved=approval.approved,
        expected_input_hashes=hashes,
        structure_sha256=structure_sha,
        evidence_refs=(approval.ref(),),
    )


def _production_isolation_verified(
    request: SubmissionGateV3Request,
    staged_readback: TrustedSubmissionReadback,
) -> bool:
    requirement = request.production_isolation_requirement
    verification = request.production_isolation_verification
    if requirement is None or verification is None:
        return False
    expected_binding = ProductionIsolationBindingV1(
        campaign_id=request.campaign_id,
        task_key=request.task_key,
        manifest_sha256=request.expected_staged_manifest.content_sha256,
        namespace=request.expected_staged_manifest.namespace,
        staged_ref=request.expected_staged_ref,
        staged_readback_receipt_id=staged_readback.receipt_id,
        authorization_ref=request.authorization_ref,
        runner_profile_ref=request.runner_profile_ref,
        requirement=requirement,
    )
    claims = verification.request.attestation.claims
    return (
        verification.status is ProductionIsolationVerificationStatus.VERIFIED
        and verification.can_admit_submission
        and verification.verifier_ref == requirement.verifier_ref
        and verification.request.expected_binding == expected_binding
        and claims.binding == expected_binding
        and verification.request.verified_at == request.requested_at
        and claims.issued_at <= request.requested_at <= claims.expires_at
        and staged_readback.isolation_authority_ref == requirement.authority_ref
        and staged_readback.service_identity == requirement.service_identity
        and staged_readback.caller_identity == requirement.caller_identity
        and staged_readback.scheduler_identity == requirement.scheduler_identity
    )


def _json_payload(value: object) -> object:
    if isinstance(value, BaseModel):
        return value.model_dump(mode="json")
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_payload(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_payload(item) for item in value]
    return value


def _sha256_json(value: object) -> str:
    return sha256(
        json.dumps(
            _json_payload(value),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()
