"""Issue a locator/ref pair from an already-signed NEB continuation preparation."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path
from typing import Any, Protocol

from chem_compute_core.contracts import DomainRef, GateStatus
from chem_compute_core.submission_gate import SubmissionInputManifest
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_vasp.neb_execution_input_approval import (
    VaspNebExecutionInputApprovalV1,
    evaluate_vasp_neb_execution_input_approval,
)
from chem_compute_vasp.submission_service import VaspResolvedSubmission

_EVIDENCE_SCHEMA_VERSION = "1.0.0"


class VaspNebContinuationSubmissionError(RuntimeError):
    """Raised when signed continuation authority cannot issue a submit reference."""


class VaspNebContinuationSubmissionPreparation(BaseModel):
    """A signed, pre-submit-only record created by trusted project planning."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    approval_ref: DomainRef
    resolved_submission: VaspResolvedSubmission

    @model_validator(mode="after")
    def validate_preparation(self) -> VaspNebContinuationSubmissionPreparation:
        resolved = self.resolved_submission
        approval = resolved.neb_input_approval
        if self.approval_ref.ref_type != "vasp_neb_execution_input_approval":
            raise ValueError("continuation approval ref type mismatch")
        if resolved.task_family != "neb" or approval is None:
            raise ValueError("continuation preparation requires a NEB submission")
        if self.approval_ref != approval.ref():
            raise ValueError("continuation preparation approval binding mismatch")
        if resolved.expected_local_manifest != approval.expected_manifest:
            raise ValueError("continuation preparation manifest approval mismatch")
        return self


class VaspNebContinuationSubmissionReceipt(BaseModel):
    """The only output that may be supplied to canonical VASP submission."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    submission_locator: str = Field(min_length=1)
    submission_ref: DomainRef
    resolved_submission_ref: DomainRef
    submission_performed: bool = False
    scientific_success: bool = False

    @model_validator(mode="after")
    def validate_receipt(self) -> VaspNebContinuationSubmissionReceipt:
        if self.submission_ref.ref_type != "materialized_input_bundle":
            raise ValueError("continuation submission ref type mismatch")
        if self.resolved_submission_ref.ref_type != "vasp_resolved_submission":
            raise ValueError("continuation resolved ref type mismatch")
        if self.submission_performed or self.scientific_success:
            raise ValueError("continuation authority cannot submit or qualify science")
        return self


class VaspNebContinuationPreparationReceipt(BaseModel):
    """Evidence written before a continuation may issue a submit reference."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    preparation_ref: DomainRef
    submission_locator: str = Field(min_length=1)
    submission_ref: DomainRef
    submission_performed: bool = False
    scientific_success: bool = False

    @model_validator(mode="after")
    def validate_receipt(self) -> VaspNebContinuationPreparationReceipt:
        if self.preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
            raise ValueError("continuation preparation ref type mismatch")
        if self.submission_ref.ref_type != "materialized_input_bundle":
            raise ValueError("continuation preparation submission ref type mismatch")
        if self.submission_performed or self.scientific_success:
            raise ValueError("continuation preparation cannot submit or qualify science")
        return self


class _SignedContinuationStore(Protocol):
    def resolve(
        self,
        ref: DomainRef,
        expected_type: str,
        expected_version: str,
    ) -> Any: ...

    def write(
        self,
        *,
        content: BaseModel,
        object_type: str,
        schema_id: str,
        schema_version: str,
        revision: str,
    ) -> DomainRef: ...

    def bind_vasp_submission(
        self,
        *,
        request_locator: str,
        request_ref: DomainRef,
        resolved_submission_ref: DomainRef,
    ) -> None: ...


class VaspNebContinuationSubmissionPreparer:
    """Persist a verified continuation preparation in the signed project store."""

    def __init__(
        self,
        *,
        store: _SignedContinuationStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))

    def prepare(
        self,
        *,
        approval_ref: DomainRef,
        resolved_submission: VaspResolvedSubmission,
    ) -> VaspNebContinuationPreparationReceipt:
        try:
            resolved = VaspResolvedSubmission.model_validate(
                resolved_submission.model_dump(mode="python")
            )
        except (AttributeError, TypeError, ValueError) as exc:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_resolution_invalid"
            ) from exc
        approval = self._resolve_approval(approval_ref)
        if approval != resolved.neb_input_approval:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_approval_binding_mismatch"
            )
        gate = evaluate_vasp_neb_execution_input_approval(
            resolved.expected_local_manifest,
            approval,
            evaluated_at=_utc(self._clock()),
        )
        if gate.status is not GateStatus.PASS:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_approval_blocked:" + ",".join(gate.blockers)
            )
        source = _validate_manifest_readback(
            resolved.source_locator,
            resolved.expected_local_manifest,
        )
        if source != Path(resolved.request_locator).resolve(strict=True):
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_locator_binding_mismatch"
            )
        preparation = VaspNebContinuationSubmissionPreparation(
            approval_ref=approval_ref,
            resolved_submission=resolved,
        )
        preparation_ref = self._store.write(
            content=preparation,
            object_type="vasp_neb_continuation_submission_preparation",
            schema_id="schema.vasp_neb_continuation_submission_preparation",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        if preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_preparation_ref_invalid"
            )
        return VaspNebContinuationPreparationReceipt(
            preparation_ref=preparation_ref,
            submission_locator=str(source),
            submission_ref=resolved.request_ref,
        )

    def _resolve_approval(
        self,
        approval_ref: DomainRef,
    ) -> VaspNebExecutionInputApprovalV1:
        if approval_ref.ref_type != "vasp_neb_execution_input_approval":
            raise VaspNebContinuationSubmissionError("continuation_submission_approval_ref_invalid")
        try:
            evidence = self._store.resolve(
                approval_ref,
                "vasp_neb_execution_input_approval",
                _EVIDENCE_SCHEMA_VERSION,
            )
            return VaspNebExecutionInputApprovalV1.model_validate(
                evidence.content.model_dump(mode="python")
            )
        except VaspNebContinuationSubmissionError:
            raise
        except Exception as exc:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_approval_invalid"
            ) from exc


class VaspNebContinuationSubmissionIssuer:
    """Convert one signed NEB preparation into an immutable submit reference."""

    def __init__(
        self,
        *,
        store: _SignedContinuationStore,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._store = store
        self._clock = clock or (lambda: datetime.now(UTC))

    def issue(
        self,
        preparation_ref: DomainRef,
    ) -> VaspNebContinuationSubmissionReceipt:
        preparation = self._resolve_preparation(preparation_ref)
        resolved = preparation.resolved_submission
        approval = self._resolve_approval(preparation.approval_ref)
        if approval != resolved.neb_input_approval:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_approval_binding_mismatch"
            )
        gate = evaluate_vasp_neb_execution_input_approval(
            resolved.expected_local_manifest,
            approval,
            evaluated_at=_utc(self._clock()),
        )
        if gate.status is not GateStatus.PASS:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_approval_blocked:" + ",".join(gate.blockers)
            )
        source = _validate_manifest_readback(
            resolved.source_locator,
            resolved.expected_local_manifest,
        )
        if source != Path(resolved.request_locator).resolve(strict=True):
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_locator_binding_mismatch"
            )
        resolved_ref = self._store.write(
            content=resolved,
            object_type="vasp_resolved_submission",
            schema_id="schema.vasp_resolved_submission",
            schema_version=_EVIDENCE_SCHEMA_VERSION,
            revision="1",
        )
        self._store.bind_vasp_submission(
            request_locator=str(source),
            request_ref=resolved.request_ref,
            resolved_submission_ref=resolved_ref,
        )
        return VaspNebContinuationSubmissionReceipt(
            submission_locator=str(source),
            submission_ref=resolved.request_ref,
            resolved_submission_ref=resolved_ref,
        )

    def _resolve_preparation(
        self,
        preparation_ref: DomainRef,
    ) -> VaspNebContinuationSubmissionPreparation:
        if preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_preparation_ref_invalid"
            )
        try:
            evidence = self._store.resolve(
                preparation_ref,
                "vasp_neb_continuation_submission_preparation",
                _EVIDENCE_SCHEMA_VERSION,
            )
            return VaspNebContinuationSubmissionPreparation.model_validate(
                evidence.content.model_dump(mode="python")
            )
        except VaspNebContinuationSubmissionError:
            raise
        except Exception as exc:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_preparation_invalid"
            ) from exc

    def _resolve_approval(
        self,
        approval_ref: DomainRef,
    ) -> VaspNebExecutionInputApprovalV1:
        try:
            evidence = self._store.resolve(
                approval_ref,
                "vasp_neb_execution_input_approval",
                _EVIDENCE_SCHEMA_VERSION,
            )
            return VaspNebExecutionInputApprovalV1.model_validate(
                evidence.content.model_dump(mode="python")
            )
        except Exception as exc:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_approval_invalid"
            ) from exc


def _validate_manifest_readback(
    locator: Path,
    manifest: SubmissionInputManifest,
) -> Path:
    if not locator.is_absolute() or locator.is_symlink() or not locator.is_dir():
        raise VaspNebContinuationSubmissionError("continuation_submission_locator_invalid")
    root = locator.resolve(strict=True)
    expected_hashes = {binding.label: binding.sha256 for binding in manifest.files}
    actual_paths: set[str] = set()
    for path in root.rglob("*"):
        if path.is_symlink():
            raise VaspNebContinuationSubmissionError("continuation_submission_symlink_forbidden")
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        actual_paths.add(relative)
        try:
            expected_hash = expected_hashes[relative]
        except KeyError as exc:
            raise VaspNebContinuationSubmissionError(
                "continuation_submission_file_set_mismatch"
            ) from exc
        if _sha256_file(path) != expected_hash:
            raise VaspNebContinuationSubmissionError(
                f"continuation_submission_hash_mismatch:{relative}"
            )
    if actual_paths != set(expected_hashes):
        raise VaspNebContinuationSubmissionError("continuation_submission_file_set_mismatch")
    return root


def _sha256_file(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise VaspNebContinuationSubmissionError("continuation_submission_clock_invalid")
    return value.astimezone(UTC)


__all__ = [
    "VaspNebContinuationPreparationReceipt",
    "VaspNebContinuationSubmissionError",
    "VaspNebContinuationSubmissionIssuer",
    "VaspNebContinuationSubmissionPreparation",
    "VaspNebContinuationSubmissionPreparer",
    "VaspNebContinuationSubmissionReceipt",
]
