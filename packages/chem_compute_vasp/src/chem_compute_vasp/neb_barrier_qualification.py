"""Fail-closed, evidence-bound VASP NEB barrier qualification."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from itertools import pairwise
from math import isfinite
from typing import Literal, Self

from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.evidence_resolution import canonical_model_sha256
from chem_compute_core.structure_review import StructureReviewOutcome
from chem_compute_core.transport_observation import TransportReceiptStatus
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .neb_observation import (
    VaspNebObservation,
    VaspNebObservationOperation,
    VaspNebObservationStatus,
)
from .neb_structure_review import VaspNebPathEvidence
from .scientific_gates import (
    VaspMethodProfileBinding,
    VaspQualificationCeiling,
    VaspScientificGateAssessment,
    VaspScientificGateFamily,
)

VASP_NEB_BARRIER_QUALIFICATION_CONTRACT_VERSION = "chem_compute_vasp.neb_barrier_qualification.v1"
VASP_NEB_INPUT_QUALIFICATION_EVIDENCE_VERSION = (
    "chem_compute_vasp.neb_input_qualification_evidence.v1"
)
VASP_NEB_BACKEND_ANALYSIS_EVIDENCE_VERSION = "chem_compute_vasp.neb_backend_analysis_evidence.v1"
VASP_NEB_STRUCTURE_REVIEW_BINDING_VERSION = (
    "chem_compute_vasp.neb_structure_review_qualification_binding.v1"
)
_SHA256_PATTERN = r"^[0-9a-f]{64}$"


class VaspNebBarrierQualificationCeiling(StrEnum):
    BLOCKED = "blocked"
    ENGINEERING_ONLY = "engineering_only"
    INTERNAL_REVIEW_CANDIDATE = "internal_review_candidate"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class _VaspNebBarrierQualificationProfilePayload(_FrozenModel):
    contract_version: str = VASP_NEB_BARRIER_QUALIFICATION_CONTRACT_VERSION
    profile_id: str = Field(min_length=1)
    profile_version: str = Field(min_length=1)
    method_profile: VaspMethodProfileBinding
    minimum_total_images: int = Field(ge=3)
    maximum_tangent_force_ev_per_ang: float = Field(gt=0.0, allow_inf_nan=False)
    maximum_observed_cartesian_force_ev_per_ang: float = Field(
        gt=0.0,
        allow_inf_nan=False,
    )
    maximum_adjacent_energy_jump_ev: float = Field(gt=0.0, allow_inf_nan=False)
    require_internal_required_accuracy: bool
    require_climbing_image: bool
    require_internal_energy_peak: bool
    allow_structure_review_warnings: bool
    allowed_analysis_backends: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_profile(self) -> Self:
        if len(set(self.allowed_analysis_backends)) != len(self.allowed_analysis_backends):
            raise ValueError("NEB qualification backends must be unique")
        if any(not backend.strip() for backend in self.allowed_analysis_backends):
            raise ValueError("NEB qualification backend IDs must be non-empty")
        return self


class VaspNebBarrierQualificationProfile(_VaspNebBarrierQualificationProfilePayload):
    profile_ref: DomainRef
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebBarrierQualificationProfile:
        payload = _VaspNebBarrierQualificationProfilePayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            profile_ref=DomainRef(
                ref_id=f"vasp-neb-barrier-profile.{digest}",
                ref_type="neb_barrier_qualification_profile",
            ),
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebBarrierQualificationProfilePayload.model_validate(
            self.model_dump(mode="python", exclude={"profile_ref", "content_sha256"})
        )
        expected = canonical_model_sha256(payload)
        if self.content_sha256 != expected:
            raise ValueError("NEB qualification profile hash mismatch")
        if self.profile_ref != DomainRef(
            ref_id=f"vasp-neb-barrier-profile.{expected}",
            ref_type="neb_barrier_qualification_profile",
        ):
            raise ValueError("NEB qualification profile ref mismatch")
        return self


class _VaspNebInputQualificationEvidencePayload(_FrozenModel):
    contract_version: str = VASP_NEB_INPUT_QUALIFICATION_EVIDENCE_VERSION
    input_set_ref: DomainRef
    input_set_sha256: str = Field(pattern=_SHA256_PATTERN)
    incar_sha256: str = Field(pattern=_SHA256_PATTERN)
    method_profile: VaspMethodProfileBinding
    image_ids: tuple[str, ...] = Field(min_length=3)
    neb_images: int = Field(ge=1)
    isif: int
    ibrion: int
    iopt: int | None
    lclimb: bool
    spring: float = Field(allow_inf_nan=False)
    potim: float = Field(ge=0.0, allow_inf_nan=False)
    lwave: bool
    lcharg: bool
    input_consistency_gate: GateResult
    parameter_reason_gate: GateResult

    @model_validator(mode="after")
    def validate_image_identity(self) -> Self:
        if len(set(self.image_ids)) != len(self.image_ids):
            raise ValueError("NEB input image IDs must be unique")
        return self


class VaspNebInputQualificationEvidence(_VaspNebInputQualificationEvidencePayload):
    evidence_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebInputQualificationEvidence:
        payload = _VaspNebInputQualificationEvidencePayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            evidence_id=f"vasp-neb-input-evidence.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebInputQualificationEvidencePayload.model_validate(
            self.model_dump(mode="python", exclude={"evidence_id", "content_sha256"})
        )
        expected = canonical_model_sha256(payload)
        if self.content_sha256 != expected:
            raise ValueError("NEB input evidence hash mismatch")
        if self.evidence_id != f"vasp-neb-input-evidence.{expected}":
            raise ValueError("NEB input evidence ID mismatch")
        return self


class _VaspNebBackendAnalysisEvidencePayload(_FrozenModel):
    contract_version: str = VASP_NEB_BACKEND_ANALYSIS_EVIDENCE_VERSION
    backend_id: str = Field(min_length=1)
    backend_version: str = Field(min_length=1)
    source_snapshot_id: str = Field(min_length=1)
    observation_sha256: str = Field(pattern=_SHA256_PATTERN)
    image_ids: tuple[str, ...] = Field(min_length=3)
    reaction_coordinates_angstrom: tuple[float, ...] = Field(min_length=3)
    energies_ev: tuple[float, ...] = Field(min_length=3)
    tangent_forces_ev_per_ang: tuple[float, ...] = Field(min_length=3)
    structure_artifact_refs: tuple[DomainRef, ...] = Field(min_length=3)
    outcar_artifact_refs: tuple[DomainRef, ...] = Field(min_length=3)
    artifact_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    full_artifact_readback_verified: bool

    @model_validator(mode="after")
    def validate_analysis_shape(self) -> Self:
        count = len(self.image_ids)
        if len(set(self.image_ids)) != count:
            raise ValueError("NEB analysis image IDs must be unique")
        lengths = {
            len(self.reaction_coordinates_angstrom),
            len(self.energies_ev),
            len(self.tangent_forces_ev_per_ang),
            len(self.structure_artifact_refs),
            len(self.outcar_artifact_refs),
        }
        if lengths != {count}:
            raise ValueError("NEB analysis arrays and artifact refs must align")
        numeric_values = (
            *self.reaction_coordinates_angstrom,
            *self.energies_ev,
            *self.tangent_forces_ev_per_ang,
        )
        if not all(isfinite(value) for value in numeric_values):
            raise ValueError("NEB analysis values must be finite")
        if self.reaction_coordinates_angstrom[0] != 0.0:
            raise ValueError("NEB reaction coordinate must start at zero")
        if any(
            current <= previous
            for previous, current in pairwise(self.reaction_coordinates_angstrom)
        ):
            raise ValueError("NEB reaction coordinate must be strictly increasing")
        return self


class VaspNebBackendAnalysisEvidence(_VaspNebBackendAnalysisEvidencePayload):
    analysis_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebBackendAnalysisEvidence:
        payload = _VaspNebBackendAnalysisEvidencePayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            analysis_id=f"vasp-neb-backend-analysis.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebBackendAnalysisEvidencePayload.model_validate(
            self.model_dump(mode="python", exclude={"analysis_id", "content_sha256"})
        )
        expected = canonical_model_sha256(payload)
        if self.content_sha256 != expected:
            raise ValueError("NEB backend analysis hash mismatch")
        if self.analysis_id != f"vasp-neb-backend-analysis.{expected}":
            raise ValueError("NEB backend analysis ID mismatch")
        return self


class _VaspNebStructureReviewQualificationBindingPayload(_FrozenModel):
    contract_version: str = VASP_NEB_STRUCTURE_REVIEW_BINDING_VERSION
    receipt_ref: DomainRef
    receipt_sha256: str = Field(pattern=_SHA256_PATTERN)
    outcome: StructureReviewOutcome
    issued_at: datetime
    valid_until: datetime
    path_evidence_ref: DomainRef
    path_evidence_sha256: str = Field(pattern=_SHA256_PATTERN)
    image_ids: tuple[str, ...] = Field(min_length=3)
    sequence_semantic_sha256: str = Field(pattern=_SHA256_PATTERN)

    @model_validator(mode="after")
    def validate_review_window(self) -> Self:
        issued_at = _utc(self.issued_at)
        valid_until = _utc(self.valid_until)
        if issued_at > valid_until:
            raise ValueError("NEB structure review validity window is invalid")
        if len(set(self.image_ids)) != len(self.image_ids):
            raise ValueError("NEB structure review image IDs must be unique")
        return self


class VaspNebStructureReviewQualificationBinding(
    _VaspNebStructureReviewQualificationBindingPayload
):
    binding_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebStructureReviewQualificationBinding:
        payload = _VaspNebStructureReviewQualificationBindingPayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            binding_id=f"vasp-neb-structure-review-binding.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebStructureReviewQualificationBindingPayload.model_validate(
            self.model_dump(mode="python", exclude={"binding_id", "content_sha256"})
        )
        expected = canonical_model_sha256(payload)
        if self.content_sha256 != expected:
            raise ValueError("NEB structure review binding hash mismatch")
        if self.binding_id != f"vasp-neb-structure-review-binding.{expected}":
            raise ValueError("NEB structure review binding ID mismatch")
        return self


class VaspNebBarrierQualificationRequest(_FrozenModel):
    request_id: str = Field(min_length=1)
    task_ref: DomainRef
    evaluated_at: datetime
    profile: VaspNebBarrierQualificationProfile
    input_evidence: VaspNebInputQualificationEvidence
    observation: VaspNebObservation
    analysis_evidence: VaspNebBackendAnalysisEvidence
    path_evidence: VaspNebPathEvidence
    structure_review: VaspNebStructureReviewQualificationBinding
    path_quality_assessment: VaspScientificGateAssessment

    @field_validator("evaluated_at")
    @classmethod
    def validate_evaluated_at(cls, value: datetime) -> datetime:
        return _utc(value)


class _VaspNebBarrierQualificationPayload(_FrozenModel):
    contract_version: str = VASP_NEB_BARRIER_QUALIFICATION_CONTRACT_VERSION
    request_id: str = Field(min_length=1)
    request_sha256: str = Field(pattern=_SHA256_PATTERN)
    task_ref: DomainRef
    evaluated_at: datetime
    profile_ref: DomainRef
    profile_sha256: str = Field(pattern=_SHA256_PATTERN)
    method_profile: VaspMethodProfileBinding
    input_evidence_id: str = Field(min_length=1)
    input_evidence_sha256: str = Field(pattern=_SHA256_PATTERN)
    observation_sha256: str = Field(pattern=_SHA256_PATTERN)
    source_snapshot_id: str = Field(min_length=1)
    analysis_id: str = Field(min_length=1)
    analysis_sha256: str = Field(pattern=_SHA256_PATTERN)
    path_evidence_id: str = Field(min_length=1)
    path_evidence_sha256: str = Field(pattern=_SHA256_PATTERN)
    structure_review_binding_id: str = Field(min_length=1)
    structure_review_binding_sha256: str = Field(pattern=_SHA256_PATTERN)
    path_quality_assessment_sha256: str = Field(pattern=_SHA256_PATTERN)
    image_ids: tuple[str, ...]
    absolute_energies_ev: tuple[float, ...] = ()
    relative_energies_ev: tuple[float, ...] = ()
    reaction_coordinates_angstrom: tuple[float, ...] = ()
    transition_image_id: str | None = None
    forward_barrier_ev: float | None = Field(default=None, allow_inf_nan=False)
    reverse_barrier_ev: float | None = Field(default=None, allow_inf_nan=False)
    reaction_energy_ev: float | None = Field(default=None, allow_inf_nan=False)
    maximum_tangent_force_ev_per_ang: float | None = Field(
        default=None,
        allow_inf_nan=False,
    )
    maximum_observed_cartesian_force_ev_per_ang: float | None = Field(
        default=None,
        allow_inf_nan=False,
    )
    maximum_adjacent_energy_jump_ev: float | None = Field(
        default=None,
        allow_inf_nan=False,
    )
    barrier_analysis_method: Literal["discrete_maximum_image"] = "discrete_maximum_image"
    interpolated_barrier_ev: None = None
    gate: GateResult
    qualification_ceiling: VaspNebBarrierQualificationCeiling
    claim_eligibility: ClaimEligibility
    limitations: tuple[str, ...]
    barrier_qualification_performed: Literal[True] = True
    scientific_success: Literal[False] = False
    accepted_candidate: Literal[False] = False
    publication_ready: Literal[False] = False
    claim_release_performed: Literal[False] = False
    capability_promotion_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_ceiling(self) -> Self:
        passing = self.gate.status is GateStatus.PASS
        expected_ceiling = (
            VaspNebBarrierQualificationCeiling.INTERNAL_REVIEW_CANDIDATE
            if passing
            else VaspNebBarrierQualificationCeiling.BLOCKED
        )
        expected_claim = (
            ClaimEligibility.INTERNAL_REVIEW if passing else ClaimEligibility.ENGINEERING_VALIDATION
        )
        if self.qualification_ceiling is not expected_ceiling:
            raise ValueError("NEB barrier qualification ceiling mismatch")
        if self.claim_eligibility is not expected_claim:
            raise ValueError("NEB barrier claim eligibility mismatch")
        if passing:
            if self.gate.blockers:
                raise ValueError("passing NEB barrier gate cannot contain blockers")
            if any(
                value is None
                for value in (
                    self.transition_image_id,
                    self.forward_barrier_ev,
                    self.reverse_barrier_ev,
                    self.reaction_energy_ev,
                    self.maximum_tangent_force_ev_per_ang,
                    self.maximum_observed_cartesian_force_ev_per_ang,
                    self.maximum_adjacent_energy_jump_ev,
                )
            ):
                raise ValueError("passing NEB barrier qualification requires complete metrics")
        elif self.gate.status is not GateStatus.BLOCKED or not self.gate.blockers:
            raise ValueError("non-passing NEB barrier qualification must be blocked")
        return self


class VaspNebBarrierQualification(_VaspNebBarrierQualificationPayload):
    qualification_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebBarrierQualification:
        payload = _VaspNebBarrierQualificationPayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            qualification_id=f"vasp-neb-barrier-qualification.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebBarrierQualificationPayload.model_validate(
            self.model_dump(mode="python", exclude={"qualification_id", "content_sha256"})
        )
        expected = canonical_model_sha256(payload)
        if self.content_sha256 != expected:
            raise ValueError("NEB barrier qualification hash mismatch")
        if self.qualification_id != f"vasp-neb-barrier-qualification.{expected}":
            raise ValueError("NEB barrier qualification ID mismatch")
        return self


def qualify_vasp_neb_barrier(
    request: VaspNebBarrierQualificationRequest,
) -> VaspNebBarrierQualification:
    checked = VaspNebBarrierQualificationRequest.model_validate(request.model_dump(mode="python"))
    blockers: list[str] = []

    observation = checked.observation
    profile = checked.profile
    input_evidence = checked.input_evidence
    analysis = checked.analysis_evidence
    path_evidence = checked.path_evidence
    review = checked.structure_review
    path_quality = checked.path_quality_assessment

    observation_sha256 = canonical_model_sha256(observation)
    observation_ids = tuple(image.image_id for image in observation.images)
    expected_roles = tuple(
        "initial" if index == 0 else "final" if index == len(observation_ids) - 1 else "internal"
        for index in range(len(observation_ids))
    )
    observation_roles = tuple(image.role for image in observation.images)

    if observation.operation is not VaspNebObservationOperation.CHECK:
        _append(blockers, "observation_not_check_operation")
    if observation.status is not VaspNebObservationStatus.COMPLETED:
        _append(blockers, "observation_not_completed")
    if observation.parser_blockers:
        _append(blockers, "observation_parser_blockers")
    if observation.transport_receipt.status is not TransportReceiptStatus.COMPLETED:
        _append(blockers, "observation_transport_not_completed")
    if len(observation_ids) < profile.minimum_total_images:
        _append(blockers, "insufficient_total_images")
    if observation_roles != expected_roles:
        _append(blockers, "observation_image_roles_invalid")

    for label, image_ids in (
        ("input", input_evidence.image_ids),
        ("analysis", analysis.image_ids),
        ("path", path_evidence.image_ids),
        ("review", review.image_ids),
    ):
        if image_ids != observation_ids:
            _append(blockers, f"{label}_image_order_mismatch")

    if input_evidence.method_profile != profile.method_profile:
        _append(blockers, "input_method_profile_mismatch")
    if path_quality.method_profile != profile.method_profile:
        _append(blockers, "path_quality_method_profile_mismatch")
    if input_evidence.neb_images != max(len(observation_ids) - 2, 0):
        _append(blockers, "input_neb_images_mismatch")
    if input_evidence.isif != 2:
        _append(blockers, "input_cell_relaxation_not_fixed")
    if input_evidence.ibrion == 3 and input_evidence.iopt is None:
        _append(blockers, "input_vtst_optimizer_missing")
    if profile.require_climbing_image and not input_evidence.lclimb:
        _append(blockers, "climbing_image_not_enabled")
    if input_evidence.input_consistency_gate.status is not GateStatus.PASS:
        _append(blockers, "input_consistency_gate_not_passing")
    if input_evidence.parameter_reason_gate.status is not GateStatus.PASS:
        _append(blockers, "parameter_reason_gate_not_passing")

    if path_evidence.rule_flags or path_evidence.risk_image_ids:
        _append(blockers, "path_evidence_has_risks")
    if review.path_evidence_ref != DomainRef(
        ref_id=path_evidence.evidence_id,
        ref_type="vasp_neb_path_evidence",
    ):
        _append(blockers, "structure_review_path_evidence_ref_mismatch")
    if review.path_evidence_sha256 != path_evidence.content_sha256:
        _append(blockers, "structure_review_path_evidence_hash_mismatch")
    if review.sequence_semantic_sha256 != path_evidence.sequence_semantic_sha256:
        _append(blockers, "structure_review_sequence_mismatch")
    if _utc(checked.evaluated_at) > _utc(review.valid_until):
        _append(blockers, "structure_review_stale")
    if review.outcome is StructureReviewOutcome.PASS_WITH_WARNINGS:
        if not profile.allow_structure_review_warnings:
            _append(blockers, "structure_review_warnings_not_allowed")
    elif review.outcome is not StructureReviewOutcome.PASS:
        _append(blockers, "structure_review_not_passing")

    if path_quality.family is not VaspScientificGateFamily.PATH_QUALITY:
        _append(blockers, "path_quality_gate_family_mismatch")
    if path_quality.gate.status is not GateStatus.PASS:
        _append(blockers, "path_quality_gate_not_passing")
    if path_quality.qualification_ceiling is not VaspQualificationCeiling.INTERNAL_REVIEW:
        _append(blockers, "path_quality_gate_ceiling_not_internal_review")
    required_path_refs = {path_evidence.evidence_id, analysis.analysis_id}
    if not required_path_refs.issubset(set(path_quality.gate.evidence_refs)):
        _append(blockers, "path_quality_evidence_refs_incomplete")

    if analysis.backend_id not in profile.allowed_analysis_backends:
        _append(blockers, "analysis_backend_not_allowed")
    if analysis.source_snapshot_id != observation.source_snapshot_id:
        _append(blockers, "analysis_source_snapshot_mismatch")
    if analysis.observation_sha256 != observation_sha256:
        _append(blockers, "analysis_observation_hash_mismatch")
    if not analysis.full_artifact_readback_verified:
        _append(blockers, "analysis_artifact_readback_unverified")

    observed_energies: list[float] = []
    observed_internal_forces: list[float] = []
    for image in observation.images:
        if image.final_energy_ev is None or not isfinite(image.final_energy_ev):
            _append(blockers, f"image:{image.image_id}:missing_final_energy")
        else:
            observed_energies.append(image.final_energy_ev)
        if image.structure is None:
            _append(blockers, f"image:{image.image_id}:missing_structure_fingerprint")
        if image.runtime_fatal_status == "observed" or image.runtime_fatal_markers:
            _append(blockers, f"image:{image.image_id}:runtime_fatal_markers_observed")
        elif image.runtime_fatal_status != "none_observed":
            _append(blockers, f"image:{image.image_id}:runtime_fatal_status_unknown")
        for parser_blocker in image.parser_blockers:
            _append(blockers, f"image:{image.image_id}:parser:{parser_blocker}")
        if image.role == "internal":
            if profile.require_internal_required_accuracy and image.required_accuracy != "reached":
                _append(blockers, f"image:{image.image_id}:required_accuracy_not_reached")
            if image.max_force_ev_per_ang is None or not isfinite(image.max_force_ev_per_ang):
                _append(blockers, f"image:{image.image_id}:missing_cartesian_force")
            else:
                observed_internal_forces.append(abs(image.max_force_ev_per_ang))

    energy_tuple = (
        tuple(observed_energies) if len(observed_energies) == len(observation.images) else ()
    )
    if energy_tuple and analysis.energies_ev != energy_tuple:
        _append(blockers, "analysis_energy_observation_mismatch")

    internal_indices = tuple(range(1, max(len(observation_ids) - 1, 1)))
    tangent_forces = tuple(
        abs(analysis.tangent_forces_ev_per_ang[index]) for index in internal_indices
    )
    maximum_tangent_force = max(tangent_forces, default=None)
    maximum_observed_force = max(observed_internal_forces, default=None)
    if (
        maximum_tangent_force is not None
        and maximum_tangent_force > profile.maximum_tangent_force_ev_per_ang
    ):
        _append(blockers, "tangent_force_exceeds_profile_limit")
    if (
        maximum_observed_force is not None
        and maximum_observed_force > profile.maximum_observed_cartesian_force_ev_per_ang
    ):
        _append(blockers, "observed_cartesian_force_exceeds_profile_limit")

    relative_energies: tuple[float, ...] = ()
    transition_image_id: str | None = None
    forward_barrier: float | None = None
    reverse_barrier: float | None = None
    reaction_energy: float | None = None
    maximum_energy_jump: float | None = None
    if energy_tuple:
        relative_energies = tuple(value - energy_tuple[0] for value in energy_tuple)
        transition_index = max(range(len(energy_tuple)), key=energy_tuple.__getitem__)
        transition_image_id = observation_ids[transition_index]
        peak_energy = energy_tuple[transition_index]
        forward_barrier = peak_energy - energy_tuple[0]
        reverse_barrier = peak_energy - energy_tuple[-1]
        reaction_energy = energy_tuple[-1] - energy_tuple[0]
        maximum_energy_jump = max(
            (abs(current - previous) for previous, current in pairwise(energy_tuple)),
            default=0.0,
        )
        if profile.require_internal_energy_peak and transition_index in {
            0,
            len(energy_tuple) - 1,
        }:
            _append(blockers, "barrier_peak_not_internal")
        if maximum_energy_jump > profile.maximum_adjacent_energy_jump_ev:
            _append(blockers, "adjacent_energy_jump_exceeds_profile_limit")

    gate_status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    gate = GateResult(
        gate_id=f"vasp.neb.barrier.{checked.request_id}",
        status=gate_status,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message=(
            "NEB discrete barrier evidence passed for internal review"
            if not blockers
            else "NEB barrier qualification blocked by incomplete or inconsistent evidence"
        ),
        evidence_refs=[
            input_evidence.evidence_id,
            analysis.analysis_id,
            path_evidence.evidence_id,
            review.binding_id,
            *path_quality.gate.evidence_refs,
        ],
        blockers=blockers,
        recommendations=(
            []
            if not blockers
            else ["repair the named evidence gates and issue a new qualification request"]
        ),
    )
    return VaspNebBarrierQualification.issue(
        request_id=checked.request_id,
        request_sha256=canonical_model_sha256(checked),
        task_ref=checked.task_ref,
        evaluated_at=checked.evaluated_at,
        profile_ref=profile.profile_ref,
        profile_sha256=profile.content_sha256,
        method_profile=profile.method_profile,
        input_evidence_id=input_evidence.evidence_id,
        input_evidence_sha256=input_evidence.content_sha256,
        observation_sha256=observation_sha256,
        source_snapshot_id=observation.source_snapshot_id,
        analysis_id=analysis.analysis_id,
        analysis_sha256=analysis.content_sha256,
        path_evidence_id=path_evidence.evidence_id,
        path_evidence_sha256=path_evidence.content_sha256,
        structure_review_binding_id=review.binding_id,
        structure_review_binding_sha256=review.content_sha256,
        path_quality_assessment_sha256=canonical_model_sha256(path_quality),
        image_ids=observation_ids,
        absolute_energies_ev=energy_tuple,
        relative_energies_ev=relative_energies,
        reaction_coordinates_angstrom=(
            analysis.reaction_coordinates_angstrom if energy_tuple else ()
        ),
        transition_image_id=transition_image_id,
        forward_barrier_ev=forward_barrier,
        reverse_barrier_ev=reverse_barrier,
        reaction_energy_ev=reaction_energy,
        maximum_tangent_force_ev_per_ang=maximum_tangent_force,
        maximum_observed_cartesian_force_ev_per_ang=maximum_observed_force,
        maximum_adjacent_energy_jump_ev=maximum_energy_jump,
        gate=gate,
        qualification_ceiling=(
            VaspNebBarrierQualificationCeiling.INTERNAL_REVIEW_CANDIDATE
            if not blockers
            else VaspNebBarrierQualificationCeiling.BLOCKED
        ),
        claim_eligibility=(
            ClaimEligibility.INTERNAL_REVIEW
            if not blockers
            else ClaimEligibility.ENGINEERING_VALIDATION
        ),
        limitations=(
            "discrete_maximum_image_is_not_an_interpolated_saddle_estimate",
            "backend_tangent_force_evidence_requires_full_artifact_readback",
            "internal_review_candidate_is_not_scientific_success_or_claim_release",
            "real_neb_repeatability_and_production_operation_remain_separate_gates",
        ),
    )


def _append(blockers: list[str], blocker: str) -> None:
    if blocker not in blockers:
        blockers.append(blocker)


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("NEB qualification timestamps must be timezone-aware")
    return value.astimezone(UTC)


__all__ = [
    "VASP_NEB_BACKEND_ANALYSIS_EVIDENCE_VERSION",
    "VASP_NEB_BARRIER_QUALIFICATION_CONTRACT_VERSION",
    "VASP_NEB_INPUT_QUALIFICATION_EVIDENCE_VERSION",
    "VASP_NEB_STRUCTURE_REVIEW_BINDING_VERSION",
    "VaspNebBackendAnalysisEvidence",
    "VaspNebBarrierQualification",
    "VaspNebBarrierQualificationCeiling",
    "VaspNebBarrierQualificationProfile",
    "VaspNebBarrierQualificationRequest",
    "VaspNebInputQualificationEvidence",
    "VaspNebStructureReviewQualificationBinding",
    "qualify_vasp_neb_barrier",
]
