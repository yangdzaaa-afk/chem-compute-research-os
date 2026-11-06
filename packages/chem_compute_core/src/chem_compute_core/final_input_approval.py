from __future__ import annotations

import json
import re
from hashlib import sha256
from typing import Any, ClassVar, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chem_compute_core.contracts import (
    DecisionBoundInputManifest,
    DomainRef,
    EngineFamily,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.evidence_resolution import (
    ArtifactDigestBinding,
    EvidenceInvalidError,
    EvidenceNotFoundError,
    EvidenceUntrustedError,
)
from chem_compute_core.structure_review import (
    ReviewerAuthorityResolutionReceipt,
    StructureReviewConsumptionStatus,
    StructureReviewReceipt,
)
from chem_compute_core.structure_review_consumption import (
    StructureReviewConsumptionRequest,
    StructureReviewConsumptionResult,
    StructureReviewCurrentEvidenceResolver,
    consume_structure_review_receipt,
)

FINAL_INPUT_APPROVAL_CONTRACT_VERSION = "chem_compute_core.final_input_approval.v1"
FINAL_INPUT_APPROVAL_V2_CONTRACT_VERSION = "chem_compute_core.final_input_approval.v2"

_APPROVABLE_ENGINE_FAMILIES = {
    EngineFamily.VASP,
    EngineFamily.GAUSSIAN,
    EngineFamily.MD,
    EngineFamily.ML,
}
_INPUT_CANDIDATE_TYPES = {
    EngineFamily.VASP: "vasp_rendered_input",
    EngineFamily.GAUSSIAN: "gaussian_input_preview",
    EngineFamily.MD: "md_protocol_preview",
    EngineFamily.ML: "ml_input_object_preview",
}
_REQUIRED_STRUCTURE_GATE_IDS = (
    "core.structure.topology.v1",
    "core.structure.units.v1",
    "core.structure.reference_state.v1",
    "core.structure.method_profile.v1",
)
_SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


class FinalInputApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(min_length=1)
    engine_family: EngineFamily
    input_candidate_ref: DomainRef | None = None
    input_candidate_sha256: str | None = None
    compiled_input_manifest: DecisionBoundInputManifest | None = None
    canonical_object_ref: DomainRef | None = None
    coordinate_set_ref: DomainRef | None = None
    conversion_receipt_refs: list[DomainRef] = Field(default_factory=list)
    unit_conversion_refs: list[DomainRef] = Field(default_factory=list)
    topology_descriptor_ref: DomainRef | None = None
    topology_review_packet_ref: DomainRef | None = None
    condition_set_ref: DomainRef | None = None
    reference_state_ref: DomainRef | None = None
    consistency_check_refs: list[DomainRef] = Field(default_factory=list)
    method_profile_ref: DomainRef | None = None
    method_profile_engine_family: EngineFamily | None = None
    method_profile_sha256: str | None = None
    calibrated_reference_evidence_ref: DomainRef | None = None
    research_decision_package_ref: DomainRef | None = None
    method_decision_ref: DomainRef | None = None
    modeling_decision_ref: DomainRef | None = None
    parameter_decision_set_refs: list[DomainRef] = Field(default_factory=list)
    structure_gates: list[GateResult] = Field(default_factory=list)
    source_refs: list[str] = Field(default_factory=list)


class FinalInputApprovalDecision(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = FINAL_INPUT_APPROVAL_CONTRACT_VERSION
    approval_id: str
    request: FinalInputApprovalRequest
    approved: bool
    blockers: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    execution_authorized: bool = False
    materialization_permitted: bool = False
    runner_dispatch_permitted: bool = False
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False
    qualification_ceiling: str = "engineering_validation"
    side_effect_level: str = "P0"

    _FORBIDDEN_TRUE_FIELDS: ClassVar[tuple[str, ...]] = (
        "execution_authorized",
        "materialization_permitted",
        "runner_dispatch_permitted",
        "scientific_success",
        "claim_release_performed",
        "capability_promotion_performed",
    )

    @model_validator(mode="after")
    def enforce_decision_integrity(self) -> FinalInputApprovalDecision:
        checked_request = FinalInputApprovalRequest.model_validate(
            self.request.model_dump(mode="python")
        )
        expected_blockers = _approval_blockers(checked_request)
        if self.contract_version != FINAL_INPUT_APPROVAL_CONTRACT_VERSION:
            raise ValueError("final input approval contract version mismatch")
        if self.approval_id != _approval_id(checked_request):
            raise ValueError("final input approval id does not match request content")
        if self.blockers != expected_blockers:
            raise ValueError("final input approval blockers do not match request content")
        if self.approved != (not expected_blockers):
            raise ValueError("final input approval state does not match blockers")
        if any(getattr(self, field_name) for field_name in self._FORBIDDEN_TRUE_FIELDS):
            raise ValueError(
                "final input approval cannot authorize side effects or scientific outcomes"
            )
        if self.qualification_ceiling != "engineering_validation":
            raise ValueError("final input approval cannot exceed engineering_validation")
        if self.side_effect_level != "P0":
            raise ValueError("final input approval must remain side-effect free")
        if self.evidence_refs != _approval_evidence_refs(checked_request):
            raise ValueError("final input approval evidence refs do not match request")
        return self

    def ref(self) -> DomainRef:
        checked_decision = FinalInputApprovalDecision.model_validate(self.model_dump(mode="python"))
        if not checked_decision.approved:
            raise ValueError("Final input decision is not approved.")
        return DomainRef(
            ref_id=checked_decision.approval_id,
            ref_type="final_input_approval",
        )


def evaluate_final_input_approval(
    request: FinalInputApprovalRequest,
) -> FinalInputApprovalDecision:
    checked_request = FinalInputApprovalRequest.model_validate(request.model_dump(mode="python"))
    blockers = _approval_blockers(checked_request)
    return FinalInputApprovalDecision(
        approval_id=_approval_id(checked_request),
        request=checked_request,
        approved=not blockers,
        blockers=blockers,
        evidence_refs=_approval_evidence_refs(checked_request),
    )


class FinalInputApprovalV2Request(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    request_id: str = Field(min_length=1)
    base_approval: FinalInputApprovalDecision
    structure_review_receipt: StructureReviewReceipt
    structure_review_consumption_request: StructureReviewConsumptionRequest


class FinalInputCandidateResolver(Protocol):
    def resolve(
        self,
        ref: DomainRef,
        expected_sha256: str,
    ) -> tuple[ArtifactDigestBinding, ...]: ...


class FinalInputApprovalV2(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    contract_version: str = FINAL_INPUT_APPROVAL_V2_CONTRACT_VERSION
    approval_id: str
    request: FinalInputApprovalV2Request
    structure_review_consumption: StructureReviewConsumptionResult
    approved: bool
    blockers: tuple[str, ...] = ()
    input_candidate_ref: DomainRef | None = None
    expected_input_candidate_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    expected_input_bindings: tuple[ArtifactDigestBinding, ...]
    review_subject_ref: DomainRef
    review_subject_sha256: str = Field(pattern=_SHA256_PATTERN)
    subject_manifest_sha256: str = Field(pattern=_SHA256_PATTERN)
    task_family: str = Field(min_length=1)
    review_policy_ref: DomainRef
    structure_review_receipt_ref: DomainRef
    structure_review_receipt_sha256: str = Field(pattern=_SHA256_PATTERN)
    resolved_requirements_id: str = Field(min_length=1)
    resolved_requirements_sha256: str = Field(pattern=_SHA256_PATTERN)
    authority_resolution_receipt_ref: DomainRef
    authority_resolution_receipt_sha256: str = Field(pattern=_SHA256_PATTERN)
    reviewer_authority_receipt_refs: tuple[DomainRef, ...]
    reviewer_authority_receipt_sha256s: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    execution_authorized: bool = False
    materialization_permitted: bool = False
    runner_dispatch_permitted: bool = False
    scientific_success: bool = False
    claim_release_performed: bool = False
    capability_promotion_performed: bool = False
    qualification_ceiling: str = "engineering_validation"
    side_effect_level: str = "P0"

    _FORBIDDEN_TRUE_FIELDS: ClassVar[tuple[str, ...]] = (
        "execution_authorized",
        "materialization_permitted",
        "runner_dispatch_permitted",
        "scientific_success",
        "claim_release_performed",
        "capability_promotion_performed",
    )

    @model_validator(mode="after")
    def enforce_decision_integrity(self) -> FinalInputApprovalV2:
        checked_request = FinalInputApprovalV2Request.model_validate(
            self.request.model_dump(mode="python")
        )
        checked_consumption = StructureReviewConsumptionResult.model_validate(
            self.structure_review_consumption.model_dump(mode="python")
        )
        blockers, bindings = _final_input_approval_v2_result(
            checked_request,
            checked_consumption,
            self.expected_input_bindings,
        )
        if self.contract_version != FINAL_INPUT_APPROVAL_V2_CONTRACT_VERSION:
            raise ValueError("final input approval v2 contract version mismatch")
        if self.approval_id != _final_input_approval_v2_id(
            checked_request,
            checked_consumption,
            self.expected_input_bindings,
        ):
            raise ValueError("final input approval v2 id does not match request content")
        if self.blockers != blockers:
            raise ValueError("final input approval v2 blockers do not match request content")
        if self.approved != (not blockers):
            raise ValueError("final input approval v2 state does not match blockers")
        for field_name, expected in bindings.items():
            if getattr(self, field_name) != expected:
                raise ValueError(f"final input approval v2 {field_name} binding mismatch")
        if any(getattr(self, field_name) for field_name in self._FORBIDDEN_TRUE_FIELDS):
            raise ValueError(
                "final input approval v2 cannot authorize side effects or scientific outcomes"
            )
        if self.qualification_ceiling != "engineering_validation":
            raise ValueError("final input approval v2 cannot exceed engineering_validation")
        if self.side_effect_level != "P0":
            raise ValueError("final input approval v2 must remain side-effect free")
        return self

    def ref(self) -> DomainRef:
        if not self.approved:
            raise ValueError("Final input approval v2 is not approved.")
        return DomainRef(ref_id=self.approval_id, ref_type="final_input_approval_v2")


def evaluate_final_input_approval_v2(
    request: FinalInputApprovalV2Request,
    *,
    structure_review_resolver: StructureReviewCurrentEvidenceResolver,
    input_candidate_resolver: FinalInputCandidateResolver,
) -> FinalInputApprovalV2:
    checked_request = FinalInputApprovalV2Request.model_validate(request.model_dump(mode="python"))
    consumption = consume_structure_review_receipt(
        checked_request.structure_review_receipt,
        checked_request.structure_review_consumption_request,
        structure_review_resolver,
    )
    candidate_bindings = _resolve_input_candidate_bindings(
        checked_request,
        input_candidate_resolver,
    )
    blockers, bindings = _final_input_approval_v2_result(
        checked_request,
        consumption,
        candidate_bindings,
    )
    return FinalInputApprovalV2(
        approval_id=_final_input_approval_v2_id(
            checked_request,
            consumption,
            candidate_bindings,
        ),
        request=checked_request,
        structure_review_consumption=consumption,
        approved=not blockers,
        blockers=blockers,
        **bindings,
    )


def _final_input_approval_v2_result(
    request: FinalInputApprovalV2Request,
    consumption_result: StructureReviewConsumptionResult,
    candidate_bindings: tuple[ArtifactDigestBinding, ...],
) -> tuple[tuple[str, ...], dict[str, Any]]:
    base = FinalInputApprovalDecision.model_validate(
        request.base_approval.model_dump(mode="python")
    )
    receipt = StructureReviewReceipt.model_validate(
        request.structure_review_receipt.model_dump(mode="python")
    )
    consumption = StructureReviewConsumptionResult.model_validate(
        consumption_result.model_dump(mode="python")
    )
    checked_candidate_bindings = tuple(
        ArtifactDigestBinding.model_validate(item.model_dump(mode="python"))
        for item in candidate_bindings
    )
    resolved = receipt.resolved_request
    requirements = resolved.resolved_requirements
    authority = resolved.authority_resolution_evidence.content
    reviewer_authorities = tuple(
        ReviewerAuthorityResolutionReceipt.model_validate(
            evidence.content.model_dump(mode="python")
        )
        for evidence in receipt.reviewer_authority_evidence
    )

    blockers: list[str] = []
    if not base.approved:
        blockers.extend(("base_final_input_approval_not_approved", *base.blockers))
    if base.request.engine_family != resolved.engine_family:
        blockers.append("structure_review_engine_mismatch")
    if base.request.input_candidate_ref != resolved.input_candidate_ref:
        blockers.append("structure_review_candidate_mismatch")
    if base.request.input_candidate_sha256 != resolved.input_candidate_sha256:
        blockers.append("structure_review_candidate_content_mismatch")
    expected_receipt_ref = DomainRef(
        ref_id=receipt.receipt_id,
        ref_type="structure_review_receipt",
    )
    if consumption.receipt_ref != expected_receipt_ref:
        blockers.append("structure_review_consumption_receipt_mismatch")
    if (
        consumption.status != StructureReviewConsumptionStatus.ACCEPTED
        or consumption.gate.status != GateStatus.PASS
        or consumption.blockers
    ):
        blockers.extend(
            (
                "structure_review_not_accepted",
                *consumption.blockers,
            )
        )

    candidate_files = {item.logical_path: item.sha256 for item in checked_candidate_bindings}
    if not checked_candidate_bindings:
        blockers.append("input_candidate_bindings_missing_or_invalid")
    elif len(candidate_files) != len(checked_candidate_bindings):
        blockers.append("input_candidate_bindings_duplicate_path")
    if any(
        candidate_files.get(item.logical_path) != item.sha256
        for item in resolved.raw_source_bindings
    ):
        blockers.append("input_candidate_review_source_binding_mismatch")

    reviewer_refs = tuple(
        DomainRef(
            ref_id=authority_receipt.receipt_id,
            ref_type="reviewer_authority_resolution_receipt",
        )
        for authority_receipt in reviewer_authorities
    )
    reviewer_hashes = tuple(
        authority_receipt.content_sha256 for authority_receipt in reviewer_authorities
    )
    authority_ref = DomainRef(
        ref_id=authority.receipt_id,
        ref_type="structure_review_authority_resolution_receipt",
    )
    evidence_refs = (
        base.approval_id,
        receipt.receipt_id,
        consumption.gate.gate_id,
        requirements.requirements_id,
        authority.receipt_id,
        *(ref.ref_id for ref in reviewer_refs),
    )
    bindings: dict[str, object] = {
        "input_candidate_ref": resolved.input_candidate_ref,
        "expected_input_candidate_sha256": resolved.input_candidate_sha256,
        "expected_input_bindings": checked_candidate_bindings,
        "review_subject_ref": resolved.review_subject_ref,
        "review_subject_sha256": resolved.review_subject_sha256,
        "subject_manifest_sha256": resolved.subject_manifest_sha256,
        "task_family": requirements.task_family,
        "review_policy_ref": requirements.review_policy_ref,
        "structure_review_receipt_ref": expected_receipt_ref,
        "structure_review_receipt_sha256": receipt.content_sha256,
        "resolved_requirements_id": requirements.requirements_id,
        "resolved_requirements_sha256": requirements.content_sha256(),
        "authority_resolution_receipt_ref": authority_ref,
        "authority_resolution_receipt_sha256": authority.content_sha256,
        "reviewer_authority_receipt_refs": reviewer_refs,
        "reviewer_authority_receipt_sha256s": reviewer_hashes,
        "evidence_refs": tuple(dict.fromkeys(evidence_refs)),
    }
    return tuple(dict.fromkeys(blockers)), bindings


def _resolve_input_candidate_bindings(
    request: FinalInputApprovalV2Request,
    resolver: FinalInputCandidateResolver,
) -> tuple[ArtifactDigestBinding, ...]:
    candidate_ref = request.base_approval.request.input_candidate_ref
    candidate_sha256 = request.base_approval.request.input_candidate_sha256
    if candidate_ref is None or candidate_sha256 is None:
        return ()
    try:
        resolved = resolver.resolve(candidate_ref, candidate_sha256)
        return tuple(ArtifactDigestBinding.model_validate(item) for item in resolved)
    except (
        EvidenceInvalidError,
        EvidenceNotFoundError,
        EvidenceUntrustedError,
        ValidationError,
        AttributeError,
        TypeError,
        ValueError,
    ):
        return ()


def _final_input_approval_v2_id(
    request: FinalInputApprovalV2Request,
    consumption: StructureReviewConsumptionResult,
    candidate_bindings: tuple[ArtifactDigestBinding, ...],
) -> str:
    payload = json.dumps(
        {
            "request": request.model_dump(mode="json"),
            "structure_review_consumption": consumption.model_dump(mode="json"),
            "expected_input_bindings": [
                item.model_dump(mode="json") for item in candidate_bindings
            ],
        },
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"final-input-approval-v2.{sha256(payload).hexdigest()}"


def final_input_candidate_sha256(
    candidate: BaseModel,
    *related_candidates: BaseModel,
) -> str:
    candidates = (candidate, *related_candidates)
    content: object
    if len(candidates) == 1:
        content = candidates[0].model_dump(mode="json")
    else:
        content = [item.model_dump(mode="json") for item in candidates]
    payload = json.dumps(
        content,
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return sha256(payload).hexdigest()


def validate_final_input_approval_for_candidate(
    *,
    decision: FinalInputApprovalDecision | None,
    engine_family: EngineFamily,
    input_candidate_ref: DomainRef,
    input_candidate_sha256: str,
) -> GateResult:
    if decision is None:
        return _consumer_gate(
            status=GateStatus.BLOCKED,
            blockers=["final_input_approval_required"],
            evidence_refs=[input_candidate_ref.ref_id],
        )
    try:
        checked_decision = FinalInputApprovalDecision.model_validate(
            decision.model_dump(mode="python")
        )
        checked_candidate = DomainRef.model_validate(input_candidate_ref.model_dump(mode="python"))
    except (AttributeError, TypeError, ValidationError, ValueError):
        return _consumer_gate(
            status=GateStatus.FAIL,
            blockers=["invalid_final_input_approval_decision"],
        )

    if not checked_decision.approved:
        return _consumer_gate(
            status=GateStatus.BLOCKED,
            blockers=[
                "final_input_approval_not_approved",
                *checked_decision.blockers,
            ],
            evidence_refs=[checked_decision.approval_id],
        )

    blockers: list[str] = []
    if checked_decision.request.engine_family != engine_family:
        blockers.append("final_input_approval_engine_mismatch")
    if checked_decision.request.input_candidate_ref != checked_candidate:
        blockers.append("final_input_approval_candidate_mismatch")
    if checked_decision.request.input_candidate_sha256 != input_candidate_sha256:
        blockers.append("final_input_approval_candidate_content_mismatch")
    expected_candidate_type = _INPUT_CANDIDATE_TYPES.get(engine_family)
    if expected_candidate_type is None or checked_candidate.ref_type != expected_candidate_type:
        blockers.append("final_input_candidate_type_mismatch")
    return _consumer_gate(
        status=GateStatus.FAIL if blockers else GateStatus.PASS,
        blockers=blockers,
        evidence_refs=[
            checked_decision.approval_id,
            checked_candidate.ref_id,
        ],
    )


def _approval_blockers(request: FinalInputApprovalRequest) -> list[str]:
    blockers: list[str] = []
    if request.engine_family not in _APPROVABLE_ENGINE_FAMILIES:
        blockers.append("unsupported_final_input_engine_family")

    expected_candidate_type = _INPUT_CANDIDATE_TYPES.get(request.engine_family)
    _check_optional_ref(
        request.input_candidate_ref,
        field_name="input_candidate_ref",
        allowed_types={expected_candidate_type} if expected_candidate_type else set(),
        blockers=blockers,
    )
    if request.input_candidate_sha256 is None:
        blockers.append("missing_input_candidate_sha256")
    elif _SHA256_PATTERN.fullmatch(request.input_candidate_sha256) is None:
        blockers.append("invalid_input_candidate_sha256")
    if request.compiled_input_manifest is not None:
        manifest = request.compiled_input_manifest
        if manifest.engine_family != request.engine_family:
            blockers.append("compiled_input_manifest_engine_family_mismatch")
        if (
            request.input_candidate_ref is None
            or manifest.candidate_ref != request.input_candidate_ref.ref_id
        ):
            blockers.append("compiled_input_manifest_candidate_ref_mismatch")
        if request.input_candidate_sha256 is not None:
            manifest_candidate_sha256 = _manifest_candidate_sha256(manifest)
            if manifest_candidate_sha256 != request.input_candidate_sha256:
                blockers.append("compiled_input_manifest_candidate_sha256_mismatch")
        _validate_manifest_decision_bindings(request, manifest, blockers)
    _check_optional_ref(
        request.canonical_object_ref,
        field_name="canonical_object_ref",
        allowed_types={"canonical_structure", "canonical_molecule"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.coordinate_set_ref,
        field_name="coordinate_set_ref",
        allowed_types={"coordinate_set"},
        blockers=blockers,
    )
    _check_ref_list(
        request.conversion_receipt_refs,
        field_name="conversion_receipt_refs",
        allowed_types={"conversion_receipt"},
        blockers=blockers,
    )
    _check_ref_list(
        request.unit_conversion_refs,
        field_name="unit_conversion_refs",
        allowed_types={"unit_transformation"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.topology_descriptor_ref,
        field_name="topology_descriptor_ref",
        allowed_types={"topology_descriptor"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.topology_review_packet_ref,
        field_name="topology_review_packet_ref",
        allowed_types={"topology_review_packet"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.condition_set_ref,
        field_name="condition_set_ref",
        allowed_types={"condition_set"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.reference_state_ref,
        field_name="reference_state_ref",
        allowed_types={"reference_state"},
        blockers=blockers,
    )
    _check_ref_list(
        request.consistency_check_refs,
        field_name="consistency_check_refs",
        allowed_types={"consistency_check"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.method_profile_ref,
        field_name="method_profile_ref",
        allowed_types={"method_profile"},
        blockers=blockers,
    )
    if request.method_profile_engine_family is None:
        blockers.append("missing_method_profile_engine_family")
    elif request.method_profile_engine_family != request.engine_family:
        blockers.append("method_profile_engine_family_mismatch")
    if request.method_profile_sha256 is None:
        blockers.append("missing_method_profile_sha256")
    elif _SHA256_PATTERN.fullmatch(request.method_profile_sha256) is None:
        blockers.append("invalid_method_profile_sha256")
    _check_optional_ref(
        request.calibrated_reference_evidence_ref,
        field_name="calibrated_reference_evidence_ref",
        allowed_types={"reference_state_calibration"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.research_decision_package_ref,
        field_name="research_decision_package_ref",
        allowed_types={"research_decision_package"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.method_decision_ref,
        field_name="method_decision_ref",
        allowed_types={"method_decision"},
        blockers=blockers,
    )
    _check_optional_ref(
        request.modeling_decision_ref,
        field_name="modeling_decision_ref",
        allowed_types={"modeling_decision"},
        blockers=blockers,
    )
    _check_ref_list(
        request.parameter_decision_set_refs,
        field_name="parameter_decision_set_refs",
        allowed_types={"parameter_decision_set"},
        blockers=blockers,
    )
    if not request.source_refs:
        blockers.append("missing_source_refs")
    elif any(not source_ref.strip() for source_ref in request.source_refs):
        blockers.append("invalid_source_refs")

    gate_by_id: dict[str, GateResult] = {}
    if not request.structure_gates:
        blockers.append("missing_structure_gates")
    for gate in request.structure_gates:
        if gate.gate_id in gate_by_id:
            blockers.append(f"duplicate_structure_gate:{gate.gate_id}")
        else:
            gate_by_id[gate.gate_id] = gate
    for gate_id in _REQUIRED_STRUCTURE_GATE_IDS:
        required_gate = gate_by_id.get(gate_id)
        if required_gate is None:
            blockers.append(f"missing_structure_gate:{gate_id}")
        elif required_gate.status != GateStatus.PASS or required_gate.blockers:
            blockers.append(f"structure_gate_not_passed:{gate_id}")
    for gate_id in gate_by_id:
        if gate_id not in _REQUIRED_STRUCTURE_GATE_IDS:
            blockers.append(f"unexpected_structure_gate:{gate_id}")

    _check_gate_bindings(request, gate_by_id, blockers)
    return _unique(blockers)


def _check_gate_bindings(
    request: FinalInputApprovalRequest,
    gate_by_id: dict[str, GateResult],
    blockers: list[str],
) -> None:
    topology_gate = gate_by_id.get("core.structure.topology.v1")
    if topology_gate is not None:
        _require_gate_evidence(
            topology_gate,
            request.canonical_object_ref,
            "topology_gate_canonical_object_ref_mismatch",
            blockers,
        )
        _require_gate_evidence(
            topology_gate,
            request.coordinate_set_ref,
            "topology_gate_coordinate_set_ref_mismatch",
            blockers,
        )
        _require_gate_evidence(
            topology_gate,
            request.topology_descriptor_ref,
            "topology_gate_descriptor_ref_mismatch",
            blockers,
        )
        _require_gate_evidence(
            topology_gate,
            request.topology_review_packet_ref,
            "topology_gate_review_ref_mismatch",
            blockers,
        )

    units_gate = gate_by_id.get("core.structure.units.v1")
    if units_gate is not None:
        _require_gate_evidence(
            units_gate,
            request.canonical_object_ref,
            "units_gate_canonical_object_ref_mismatch",
            blockers,
        )
        _require_gate_evidence(
            units_gate,
            request.coordinate_set_ref,
            "units_gate_coordinate_set_ref_mismatch",
            blockers,
        )

    reference_gate = gate_by_id.get("core.structure.reference_state.v1")
    if reference_gate is not None:
        _require_gate_evidence(
            reference_gate,
            request.canonical_object_ref,
            "reference_gate_canonical_object_ref_mismatch",
            blockers,
        )
        _require_gate_evidence(
            reference_gate,
            request.reference_state_ref,
            "reference_gate_reference_state_ref_mismatch",
            blockers,
        )
        _require_gate_evidence(
            reference_gate,
            request.condition_set_ref,
            "reference_gate_condition_set_ref_mismatch",
            blockers,
        )

    method_gate = gate_by_id.get("core.structure.method_profile.v1")
    if method_gate is not None and request.method_profile_ref is not None:
        expected_profile_ref = f"method_profile:{request.method_profile_ref.ref_id}"
        if expected_profile_ref not in method_gate.evidence_refs:
            blockers.append("method_profile_gate_ref_mismatch")
    if method_gate is not None and request.method_profile_engine_family is not None:
        expected_engine_ref = (
            f"method_profile_engine_family:{request.method_profile_engine_family.value}"
        )
        if expected_engine_ref not in method_gate.evidence_refs:
            blockers.append("method_profile_gate_engine_mismatch")
    if method_gate is not None and request.method_profile_sha256 is not None:
        expected_digest_ref = f"method_profile_sha256:{request.method_profile_sha256}"
        if expected_digest_ref not in method_gate.evidence_refs:
            blockers.append("method_profile_gate_digest_mismatch")


def _check_optional_ref(
    ref: DomainRef | None,
    *,
    field_name: str,
    allowed_types: set[str],
    blockers: list[str],
) -> None:
    if ref is None:
        blockers.append(f"missing_{field_name}")
        return
    if not ref.ref_id.strip():
        blockers.append(f"invalid_{field_name}")
    if ref.ref_type not in allowed_types:
        blockers.append(f"{field_name}_type_mismatch")


def _check_ref_list(
    refs: list[DomainRef],
    *,
    field_name: str,
    allowed_types: set[str],
    blockers: list[str],
) -> None:
    if not refs:
        blockers.append(f"missing_{field_name}")
        return
    keys = [(ref.ref_id, ref.ref_type) for ref in refs]
    if len(keys) != len(set(keys)):
        blockers.append(f"duplicate_{field_name}")
    for ref in refs:
        if not ref.ref_id.strip():
            blockers.append(f"invalid_{field_name}")
        if ref.ref_type not in allowed_types:
            blockers.append(f"{field_name}_type_mismatch")


def _require_gate_evidence(
    gate: GateResult,
    ref: DomainRef | None,
    blocker: str,
    blockers: list[str],
) -> None:
    if ref is not None and ref.ref_id not in gate.evidence_refs:
        blockers.append(blocker)


def _approval_id(request: FinalInputApprovalRequest) -> str:
    payload = json.dumps(
        request.model_dump(mode="json"),
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")
    return f"final-input-approval.{sha256(payload).hexdigest()}"


def _approval_evidence_refs(request: FinalInputApprovalRequest) -> list[str]:
    refs: list[str] = []
    for field_name in (
        "input_candidate_ref",
        "canonical_object_ref",
        "coordinate_set_ref",
        "topology_descriptor_ref",
        "topology_review_packet_ref",
        "condition_set_ref",
        "reference_state_ref",
        "method_profile_ref",
        "calibrated_reference_evidence_ref",
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
    ):
        ref = getattr(request, field_name)
        if ref is not None:
            refs.append(ref.ref_id)
    for field_name in (
        "conversion_receipt_refs",
        "unit_conversion_refs",
        "consistency_check_refs",
        "parameter_decision_set_refs",
    ):
        refs.extend(ref.ref_id for ref in getattr(request, field_name))
    refs.extend(gate.gate_id for gate in request.structure_gates)
    refs.extend(request.source_refs)
    if request.input_candidate_sha256:
        refs.append(f"input_candidate_sha256:{request.input_candidate_sha256}")
    if request.method_profile_engine_family is not None:
        refs.append(f"method_profile_engine_family:{request.method_profile_engine_family.value}")
    if request.method_profile_sha256:
        refs.append(f"method_profile_sha256:{request.method_profile_sha256}")
    if request.compiled_input_manifest is not None:
        refs.append(
            f"compiled_input_manifest_sha256:{request.compiled_input_manifest.manifest_sha256}"
        )
    return _unique(refs)


def _manifest_candidate_sha256(manifest: DecisionBoundInputManifest) -> str:
    """Return the deterministic digest of the manifest's ordered file bytes."""
    return manifest.candidate_sha256


def _validate_manifest_decision_bindings(
    request: FinalInputApprovalRequest,
    manifest: DecisionBoundInputManifest,
    blockers: list[str],
) -> None:
    context = manifest.decision_context
    expected = {
        "research_decision_package_ref": request.research_decision_package_ref,
        "method_decision_ref": request.method_decision_ref,
        "modeling_decision_ref": request.modeling_decision_ref,
    }
    for field_name, ref in expected.items():
        if ref is None:
            blockers.append(f"compiled_input_manifest_{field_name}_required")
        elif getattr(context, field_name) != ref.ref_id:
            blockers.append(f"compiled_input_manifest_{field_name}_mismatch")
    parameter_refs = [item.ref_id for item in request.parameter_decision_set_refs]
    if parameter_refs and list(context.parameter_decision_set_refs) != parameter_refs:
        blockers.append("compiled_input_manifest_parameter_decision_set_refs_mismatch")


def _consumer_gate(
    *,
    status: GateStatus,
    blockers: list[str],
    evidence_refs: list[str] | None = None,
) -> GateResult:
    if status == GateStatus.PASS:
        severity = Severity.INFO
        message = "Shared final input approval is valid for this engine candidate."
    elif status == GateStatus.BLOCKED:
        severity = Severity.HIGH
        message = "Shared final input approval is required before this candidate can proceed."
    else:
        severity = Severity.HIGH
        message = "Shared final input approval does not match this engine candidate."
    unique_blockers = _unique(blockers)
    return GateResult(
        gate_id="core.final_input_approval.consume.v1",
        status=status,
        severity=severity,
        message=message,
        evidence_refs=_unique(evidence_refs or []),
        blockers=unique_blockers,
        recommendations=[f"Resolve blocker: {blocker}" for blocker in unique_blockers],
    )


def _unique(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


__all__ = [
    "FINAL_INPUT_APPROVAL_CONTRACT_VERSION",
    "FINAL_INPUT_APPROVAL_V2_CONTRACT_VERSION",
    "FinalInputApprovalDecision",
    "FinalInputApprovalRequest",
    "FinalInputApprovalV2",
    "FinalInputApprovalV2Request",
    "FinalInputCandidateResolver",
    "evaluate_final_input_approval",
    "evaluate_final_input_approval_v2",
    "final_input_candidate_sha256",
    "validate_final_input_approval_for_candidate",
]
