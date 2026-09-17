"""Versioned VASP scientific qualification gates.

Each gate binds a method-profile version, explicit evidence, and blockers.
Passing a gate never releases a scientific claim or promotes capability.
"""

from __future__ import annotations

from enum import StrEnum
from hashlib import sha256
from typing import Self

from chem_compute_core.contracts import (
    ClaimEligibility,
    GateResult,
    GateStatus,
    Severity,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

VASP_SCIENTIFIC_GATES_CONTRACT_VERSION = "chem_compute_vasp.scientific_gates.v2"
_SHA256_PATTERN = "^[0-9a-f]{64}$"


class VaspScientificGateFamily(StrEnum):
    MAGNETISM = "magnetism"
    TOPOLOGY = "topology"
    PATH_QUALITY = "path_quality"
    STATIC_SETTINGS = "static_settings"
    SYSTEM_QUALITY = "system_quality"


class VaspQualificationCeiling(StrEnum):
    ENGINEERING_ONLY = "engineering_only"
    INTERNAL_REVIEW = "internal_review"
    BLOCKED = "blocked"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class VaspMethodProfileBinding(_FrozenModel):
    profile_id: str = Field(min_length=1)
    profile_version: str = Field(min_length=1)
    profile_sha256: str = Field(pattern=_SHA256_PATTERN)

    @field_validator("profile_sha256")
    @classmethod
    def normalize_sha(cls, value: str) -> str:
        return value.lower()


class VaspMagnetismGateInput(_FrozenModel):
    method_profile: VaspMethodProfileBinding
    intended_magnetic_state: str = Field(min_length=1)
    observed_magnetic_state: str | None = None
    local_moments_complete: bool
    local_moments_finite: bool
    spin_polarized: bool
    ispin: int | None = None
    magmom_declared: bool
    evidence_refs: tuple[str, ...] = ()


class VaspTopologyGateInput(_FrozenModel):
    method_profile: VaspMethodProfileBinding
    coordination_deviations: int = Field(ge=0)
    bond_length_outliers: int = Field(ge=0)
    topology_review_required: bool
    evidence_refs: tuple[str, ...] = ()


class VaspPathQualityGateInput(_FrozenModel):
    method_profile: VaspMethodProfileBinding
    image_count: int = Field(ge=1)
    rmsd_max: float | None = None
    rmsd_limit: float | None = None
    spacing_cv: float | None = None
    spacing_cv_limit: float | None = None
    force_path_max: float | None = None
    force_path_limit: float | None = None
    evidence_refs: tuple[str, ...] = ()


class VaspStaticSettingsGateInput(_FrozenModel):
    method_profile: VaspMethodProfileBinding
    prec: str | None = None
    expected_prec: str
    ismear: int | None = None
    expected_ismear: int
    sigma: float | None = None
    expected_sigma: float | None = None
    lreal: str | None = None
    expected_lreal: str
    ldipol: bool | None = None
    expected_ldipol: bool | None = None
    evidence_refs: tuple[str, ...] = ()


class VaspSystemQualityGateInput(_FrozenModel):
    method_profile: VaspMethodProfileBinding
    system_kind: str = Field(min_length=1)
    vacuum_angstrom: float | None = None
    vacuum_minimum: float | None = None
    coverage_known: bool
    kpoint_density_ok: bool
    reference_state_bound: bool
    evidence_refs: tuple[str, ...] = ()


class VaspScientificGateAssessment(_FrozenModel):
    contract_version: str = VASP_SCIENTIFIC_GATES_CONTRACT_VERSION
    family: VaspScientificGateFamily
    method_profile: VaspMethodProfileBinding
    gate: GateResult
    qualification_ceiling: VaspQualificationCeiling
    claim_eligibility: ClaimEligibility
    scientific_success: bool = False
    claim_release_allowed: bool = False

    @model_validator(mode="after")
    def forbid_claim_promotion(self) -> Self:
        if self.scientific_success or self.claim_release_allowed:
            raise ValueError("scientific gates cannot claim success or release claims")
        if self.claim_eligibility not in {
            ClaimEligibility.ENGINEERING_VALIDATION,
            ClaimEligibility.INTERNAL_REVIEW,
            ClaimEligibility.BACKGROUND_ONLY,
        }:
            raise ValueError("scientific gates cannot grant accepted or external claims")
        return self


class VaspScientificGateBundle(_FrozenModel):
    contract_version: str = VASP_SCIENTIFIC_GATES_CONTRACT_VERSION
    assessments: tuple[VaspScientificGateAssessment, ...]
    overall_ceiling: VaspQualificationCeiling
    overall_claim_eligibility: ClaimEligibility
    blockers: tuple[str, ...] = ()
    scientific_success: bool = False
    claim_release_allowed: bool = False

    @model_validator(mode="after")
    def validate_bundle(self) -> Self:
        _validate_bundle_structure(self.assessments)
        if self.scientific_success or self.claim_release_allowed:
            raise ValueError("scientific gate bundle cannot claim success or release claims")
        blockers = _bundle_blockers(self.assessments)
        expected_ceiling = (
            VaspQualificationCeiling.BLOCKED
            if blockers
            else VaspQualificationCeiling.INTERNAL_REVIEW
        )
        expected_eligibility = (
            ClaimEligibility.ENGINEERING_VALIDATION
            if blockers
            else ClaimEligibility.INTERNAL_REVIEW
        )
        if self.blockers != blockers:
            raise ValueError("scientific gate bundle blockers must be derived from assessments")
        if self.overall_ceiling is not expected_ceiling:
            raise ValueError("scientific gate bundle ceiling must be derived from assessments")
        if self.overall_claim_eligibility is not expected_eligibility:
            raise ValueError("scientific gate bundle eligibility must be derived from assessments")
        return self


def _gate(
    *,
    family: VaspScientificGateFamily,
    profile: VaspMethodProfileBinding,
    blockers: list[str],
    message: str,
    evidence_refs: tuple[str, ...],
) -> GateResult:
    status = GateStatus.PASS if not blockers else GateStatus.BLOCKED
    severity = Severity.INFO if not blockers else Severity.HIGH
    digest = sha256(
        f"{family.value}:{profile.profile_id}:{profile.profile_version}:{','.join(blockers)}".encode()
    ).hexdigest()[:16]
    return GateResult(
        gate_id=f"vasp.scientific.{family.value}.{profile.profile_id}@{profile.profile_version}.{digest}",
        status=status,
        severity=severity,
        message=message,
        evidence_refs=list(evidence_refs),
        blockers=list(blockers),
        recommendations=(
            []
            if not blockers
            else ["resolve every listed scientific blocker before qualification review"]
        ),
    )


def _assessment(
    *,
    family: VaspScientificGateFamily,
    profile: VaspMethodProfileBinding,
    gate: GateResult,
) -> VaspScientificGateAssessment:
    if gate.status == GateStatus.PASS:
        ceiling = VaspQualificationCeiling.INTERNAL_REVIEW
        eligibility = ClaimEligibility.INTERNAL_REVIEW
    else:
        ceiling = VaspQualificationCeiling.BLOCKED
        eligibility = ClaimEligibility.ENGINEERING_VALIDATION
    return VaspScientificGateAssessment(
        family=family,
        method_profile=profile,
        gate=gate,
        qualification_ceiling=ceiling,
        claim_eligibility=eligibility,
        scientific_success=False,
        claim_release_allowed=False,
    )


def evaluate_magnetism_gate(request: VaspMagnetismGateInput) -> VaspScientificGateAssessment:
    request = VaspMagnetismGateInput.model_validate(request.model_dump(mode="json"))
    blockers: list[str] = []
    if not request.local_moments_complete:
        blockers.append("local_moments_incomplete")
    if not request.local_moments_finite:
        blockers.append("local_moments_non_finite")
    if request.spin_polarized and request.ispin != 2:
        blockers.append("spin_polarized_requires_ispin_2")
    if request.spin_polarized and not request.magmom_declared:
        blockers.append("spin_polarized_requires_magmom")
    if (
        request.observed_magnetic_state is not None
        and request.observed_magnetic_state != request.intended_magnetic_state
    ):
        blockers.append("observed_magnetic_state_mismatch")
    gate = _gate(
        family=VaspScientificGateFamily.MAGNETISM,
        profile=request.method_profile,
        blockers=blockers,
        message=(
            "magnetism gate passed with complete finite moments"
            if not blockers
            else "magnetism gate blocked by incomplete or inconsistent magnetic evidence"
        ),
        evidence_refs=request.evidence_refs,
    )
    return _assessment(
        family=VaspScientificGateFamily.MAGNETISM,
        profile=request.method_profile,
        gate=gate,
    )


def evaluate_topology_gate(request: VaspTopologyGateInput) -> VaspScientificGateAssessment:
    request = VaspTopologyGateInput.model_validate(request.model_dump(mode="json"))
    blockers: list[str] = []
    if request.coordination_deviations > 0:
        blockers.append("coordination_deviations_present")
    if request.bond_length_outliers > 0:
        blockers.append("bond_length_outliers_present")
    if request.topology_review_required:
        blockers.append("topology_review_required")
    gate = _gate(
        family=VaspScientificGateFamily.TOPOLOGY,
        profile=request.method_profile,
        blockers=blockers,
        message=(
            "topology gate passed without coordination or bond outliers"
            if not blockers
            else "topology gate blocked by structural deviations requiring review"
        ),
        evidence_refs=request.evidence_refs,
    )
    return _assessment(
        family=VaspScientificGateFamily.TOPOLOGY,
        profile=request.method_profile,
        gate=gate,
    )


def evaluate_path_quality_gate(request: VaspPathQualityGateInput) -> VaspScientificGateAssessment:
    request = VaspPathQualityGateInput.model_validate(request.model_dump(mode="json"))
    blockers: list[str] = []
    if request.image_count < 3:
        blockers.append("insufficient_neb_images")
    if (
        request.rmsd_max is not None
        and request.rmsd_limit is not None
        and request.rmsd_max > request.rmsd_limit
    ):
        blockers.append("rmsd_exceeds_limit")
    if (
        request.spacing_cv is not None
        and request.spacing_cv_limit is not None
        and request.spacing_cv > request.spacing_cv_limit
    ):
        blockers.append("spacing_variation_exceeds_limit")
    if (
        request.force_path_max is not None
        and request.force_path_limit is not None
        and request.force_path_max > request.force_path_limit
    ):
        blockers.append("path_force_exceeds_limit")
    gate = _gate(
        family=VaspScientificGateFamily.PATH_QUALITY,
        profile=request.method_profile,
        blockers=blockers,
        message=(
            "path-quality gate passed within profile limits"
            if not blockers
            else "path-quality gate blocked by RMSD, spacing, force, or image-count limits"
        ),
        evidence_refs=request.evidence_refs,
    )
    return _assessment(
        family=VaspScientificGateFamily.PATH_QUALITY,
        profile=request.method_profile,
        gate=gate,
    )


def evaluate_static_settings_gate(
    request: VaspStaticSettingsGateInput,
) -> VaspScientificGateAssessment:
    request = VaspStaticSettingsGateInput.model_validate(request.model_dump(mode="json"))
    blockers: list[str] = []
    if request.prec != request.expected_prec:
        blockers.append("prec_mismatch")
    if request.ismear != request.expected_ismear:
        blockers.append("ismear_mismatch")
    if request.expected_sigma is not None and request.sigma != request.expected_sigma:
        blockers.append("sigma_mismatch")
    if request.lreal != request.expected_lreal:
        blockers.append("lreal_mismatch")
    if request.expected_ldipol is not None and request.ldipol != request.expected_ldipol:
        blockers.append("ldipol_mismatch")
    gate = _gate(
        family=VaspScientificGateFamily.STATIC_SETTINGS,
        profile=request.method_profile,
        blockers=blockers,
        message=(
            "static-settings gate matched the versioned method profile"
            if not blockers
            else "static-settings gate blocked by profile-parameter mismatches"
        ),
        evidence_refs=request.evidence_refs,
    )
    return _assessment(
        family=VaspScientificGateFamily.STATIC_SETTINGS,
        profile=request.method_profile,
        gate=gate,
    )


def evaluate_system_quality_gate(
    request: VaspSystemQualityGateInput,
) -> VaspScientificGateAssessment:
    request = VaspSystemQualityGateInput.model_validate(request.model_dump(mode="json"))
    blockers: list[str] = []
    if request.system_kind in {"surface", "slab"}:
        if request.vacuum_angstrom is None or request.vacuum_minimum is None:
            blockers.append("surface_vacuum_evidence_missing")
        elif request.vacuum_angstrom < request.vacuum_minimum:
            blockers.append("surface_vacuum_below_minimum")
        if not request.coverage_known:
            blockers.append("surface_coverage_unknown")
    if not request.kpoint_density_ok:
        blockers.append("kpoint_density_insufficient")
    if not request.reference_state_bound:
        blockers.append("reference_state_unbound")
    gate = _gate(
        family=VaspScientificGateFamily.SYSTEM_QUALITY,
        profile=request.method_profile,
        blockers=blockers,
        message=(
            "system-quality gate passed with bound vacuum/coverage/k-point/reference evidence"
            if not blockers
            else "system-quality gate blocked by incomplete system-quality evidence"
        ),
        evidence_refs=request.evidence_refs,
    )
    return _assessment(
        family=VaspScientificGateFamily.SYSTEM_QUALITY,
        profile=request.method_profile,
        gate=gate,
    )


def assemble_scientific_gate_bundle(
    assessments: tuple[VaspScientificGateAssessment, ...],
) -> VaspScientificGateBundle:
    _validate_bundle_structure(assessments)
    blockers = _bundle_blockers(assessments)
    if blockers:
        ceiling = VaspQualificationCeiling.BLOCKED
        eligibility = ClaimEligibility.ENGINEERING_VALIDATION
    else:
        ceiling = VaspQualificationCeiling.INTERNAL_REVIEW
        eligibility = ClaimEligibility.INTERNAL_REVIEW
    return VaspScientificGateBundle(
        assessments=assessments,
        overall_ceiling=ceiling,
        overall_claim_eligibility=eligibility,
        blockers=blockers,
        scientific_success=False,
        claim_release_allowed=False,
    )


def _validate_bundle_structure(
    assessments: tuple[VaspScientificGateAssessment, ...],
) -> None:
    expected_families = set(VaspScientificGateFamily)
    observed_families = [item.family for item in assessments]
    if (
        len(observed_families) != len(expected_families)
        or set(observed_families) != expected_families
    ):
        raise ValueError("scientific gate bundle requires exactly one assessment per family")
    profiles = {
        (
            item.method_profile.profile_id,
            item.method_profile.profile_version,
            item.method_profile.profile_sha256,
        )
        for item in assessments
    }
    if len(profiles) != 1:
        raise ValueError("scientific gate bundle assessments must bind one method profile")


def _bundle_blockers(
    assessments: tuple[VaspScientificGateAssessment, ...],
) -> tuple[str, ...]:
    blockers: list[str] = []
    for item in assessments:
        prefix = item.family.value
        blockers.extend(f"{prefix}:{blocker}" for blocker in item.gate.blockers)
        if item.gate.status is not GateStatus.PASS and not item.gate.blockers:
            blockers.append(f"{prefix}:gate_status_{item.gate.status.value}")
        if not item.gate.evidence_refs:
            blockers.append(f"{prefix}:missing_evidence_refs")
        if item.gate.status is GateStatus.PASS and (
            item.qualification_ceiling is not VaspQualificationCeiling.INTERNAL_REVIEW
            or item.claim_eligibility is not ClaimEligibility.INTERNAL_REVIEW
        ):
            blockers.append(f"{prefix}:assessment_ceiling_inconsistent")
    return tuple(blockers)
