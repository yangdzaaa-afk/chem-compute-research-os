from __future__ import annotations

import json
from datetime import UTC, datetime
from enum import StrEnum
from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core.recovery_receipts import RecoveryProposalReceipt


class EngineFamily(StrEnum):
    VASP = "vasp"
    GAUSSIAN = "gaussian"
    MD = "md"
    ML = "ml"
    LITERATURE = "literature"
    KNOWLEDGE = "knowledge"
    OTHER = "other"


class GateStatus(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    BLOCKED = "blocked"
    NOT_APPLICABLE = "not_applicable"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class SystemKind(StrEnum):
    MOLECULE = "molecule"
    PERIODIC_STRUCTURE = "periodic_structure"
    SURFACE = "surface"
    TRAJECTORY = "trajectory"
    DATASET = "dataset"
    OTHER = "other"


class QuantityKind(StrEnum):
    ENERGY = "energy"
    FORCE = "force"
    STRESS = "stress"
    LENGTH = "length"
    ANGLE = "angle"
    TEMPERATURE = "temperature"
    PRESSURE = "pressure"
    CHARGE = "charge"
    FREQUENCY = "frequency"
    DIMENSIONLESS = "dimensionless"
    OTHER = "other"


class ArtifactRole(StrEnum):
    INPUT = "input"
    RENDERED_INPUT = "rendered_input"
    RAW_OUTPUT = "raw_output"
    PARSED_RESULT = "parsed_result"
    ANALYSIS_RESULT = "analysis_result"
    LOG = "log"
    REPORT = "report"
    EVIDENCE_PACKET = "evidence_packet"
    MODEL = "model"
    OTHER = "other"


class RunStatus(StrEnum):
    PLANNED = "planned"
    AUTHORIZED = "authorized"
    SUBMITTED = "submitted"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


class ProvenanceEventKind(StrEnum):
    TASK_DEFINED = "task_defined"
    INPUT_RENDERED = "input_rendered"
    RUN_AUTHORIZED = "run_authorized"
    RUN_SUBMITTED = "run_submitted"
    RUN_OBSERVED = "run_observed"
    RUN_COMPLETED = "run_completed"
    ARTIFACT_REGISTERED = "artifact_registered"
    RESULT_PARSED = "result_parsed"
    ANALYSIS_COMPLETED = "analysis_completed"
    GATE_EVALUATED = "gate_evaluated"
    CLAIM_RELEASED = "claim_released"
    RUN_FAILED = "run_failed"
    REPAIR_ATTEMPTED = "repair_attempted"
    CAPABILITY_PROMOTED = "capability_promoted"


class EvidenceLevel(StrEnum):
    LITERATURE_BACKGROUND = "literature_background"
    FIXTURE = "fixture"
    DRY_RUN = "dry_run"
    PARSER_REPLAY = "parser_replay"
    REMOTE_RECEIPT = "remote_receipt"
    MODEL_PREDICTION = "model_prediction"
    PRIMARY_LITERATURE = "primary_literature"
    CURATED_DATASET = "curated_dataset"
    AUTHORIZED_REAL_COMPUTE = "authorized_real_compute"
    REPRODUCED_REAL_COMPUTE = "reproduced_real_compute"


class ClaimEligibility(StrEnum):
    BACKGROUND_ONLY = "background_only"
    ENGINEERING_VALIDATION = "engineering_validation"
    INTERNAL_REVIEW = "internal_review"
    ACCEPTED_CLAIM = "accepted_claim"
    EXTERNAL_RELEASE = "external_release"


class ClaimReleaseState(StrEnum):
    DRAFT = "draft"
    INTERNAL_REVIEW = "internal_review"
    ACCEPTED = "accepted"
    EXTERNAL_RELEASE = "external_release"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"
    NEEDS_MORE_EVIDENCE = "needs_more_evidence"


class ValidationLevel(StrEnum):
    NONE = "none"
    CONTRACT = "contract"
    UNIT = "unit"
    FIXTURE_REPLAY = "fixture_replay"
    INTEGRATION = "integration"
    AUTHORIZED_REAL_COMPUTE = "authorized_real_compute"


class RepairAttemptStatus(StrEnum):
    PROPOSED = "proposed"
    APPLIED = "applied"
    VERIFIED = "verified"
    FAILED = "failed"
    ROLLED_BACK = "rolled_back"
    ABANDONED = "abandoned"


class CapabilityPromotionLevel(StrEnum):
    EXPERIMENTAL = "experimental"
    CANDIDATE = "candidate"
    INTERNAL = "internal"
    PRODUCTION = "production"


class SecretScope(StrEnum):
    LOCAL_DEV = "local_dev"
    CI = "ci"
    STAGING = "staging"
    PRODUCTION = "production"
    HPC = "hpc"


class AuthScheme(StrEnum):
    NONE = "none"
    OPTIONAL_API_KEY = "optional_api_key"
    API_KEY = "api_key"
    BEARER_TOKEN = "bearer_token"
    BASIC = "basic"
    OAUTH2 = "oauth2"
    SSH_KEY = "ssh_key"
    CUSTOM = "custom"


class ProviderSourceKind(StrEnum):
    LITERATURE_METADATA = "literature_metadata"
    LITERATURE_FULLTEXT = "literature_fulltext"
    STRUCTURE_DATABASE = "structure_database"
    MOLECULE_DATABASE = "molecule_database"
    MATERIALS_DATABASE = "materials_database"
    DATASET_REGISTRY = "dataset_registry"
    COMPUTE_SERVICE = "compute_service"
    MODEL_REGISTRY = "model_registry"
    OTHER = "other"


class ProviderCapabilityKind(StrEnum):
    LITERATURE_SEARCH = "literature_search"
    LITERATURE_FETCH = "literature_fetch"
    CITATION_METADATA = "citation_metadata"
    STRUCTURE_SEARCH = "structure_search"
    STRUCTURE_RETRIEVAL = "structure_retrieval"
    MOLECULE_SEARCH = "molecule_search"
    DATASET_FETCH = "dataset_fetch"
    MODEL_FETCH = "model_fetch"
    COMPUTE_SUBMISSION = "compute_submission"
    OTHER = "other"


class HandoffKind(StrEnum):
    OPERATOR = "operator_handoff"
    REPAIR = "repair_handoff"
    CROSS_PROGRAM = "cross_program_handoff"


class ReviewKind(StrEnum):
    CLAIM = "claim"
    METHOD = "method"
    REPAIR = "repair"
    RELEASE = "release"


class NegativeResultKind(StrEnum):
    NONCONVERGED = "nonconverged"
    CONTRADICTORY = "contradictory"
    INCONCLUSIVE = "inconclusive"
    INSUFFICIENT_EVIDENCE = "insufficient_evidence"


class ReportLevel(StrEnum):
    BLOCKED = "blocked"
    DRY_RUN = "dry_run"
    INTERNAL = "internal"
    EXTERNAL = "external"


ELIGIBILITY_RANK: dict[ClaimEligibility, int] = {
    ClaimEligibility.BACKGROUND_ONLY: 0,
    ClaimEligibility.ENGINEERING_VALIDATION: 1,
    ClaimEligibility.INTERNAL_REVIEW: 2,
    ClaimEligibility.ACCEPTED_CLAIM: 3,
    ClaimEligibility.EXTERNAL_RELEASE: 4,
}

VALIDATION_LEVEL_RANK: dict[ValidationLevel, int] = {
    ValidationLevel.NONE: 0,
    ValidationLevel.CONTRACT: 1,
    ValidationLevel.UNIT: 2,
    ValidationLevel.FIXTURE_REPLAY: 3,
    ValidationLevel.INTEGRATION: 4,
    ValidationLevel.AUTHORIZED_REAL_COMPUTE: 5,
}

CAPABILITY_PROMOTION_RANK: dict[CapabilityPromotionLevel, int] = {
    CapabilityPromotionLevel.EXPERIMENTAL: 0,
    CapabilityPromotionLevel.CANDIDATE: 1,
    CapabilityPromotionLevel.INTERNAL: 2,
    CapabilityPromotionLevel.PRODUCTION: 3,
}

EVIDENCE_LEVEL_CEILING: dict[EvidenceLevel, ClaimEligibility] = {
    EvidenceLevel.LITERATURE_BACKGROUND: ClaimEligibility.BACKGROUND_ONLY,
    EvidenceLevel.FIXTURE: ClaimEligibility.ENGINEERING_VALIDATION,
    EvidenceLevel.DRY_RUN: ClaimEligibility.ENGINEERING_VALIDATION,
    EvidenceLevel.PARSER_REPLAY: ClaimEligibility.ENGINEERING_VALIDATION,
    EvidenceLevel.REMOTE_RECEIPT: ClaimEligibility.ENGINEERING_VALIDATION,
    EvidenceLevel.MODEL_PREDICTION: ClaimEligibility.INTERNAL_REVIEW,
    EvidenceLevel.PRIMARY_LITERATURE: ClaimEligibility.EXTERNAL_RELEASE,
    EvidenceLevel.CURATED_DATASET: ClaimEligibility.EXTERNAL_RELEASE,
    EvidenceLevel.AUTHORIZED_REAL_COMPUTE: ClaimEligibility.EXTERNAL_RELEASE,
    EvidenceLevel.REPRODUCED_REAL_COMPUTE: ClaimEligibility.EXTERNAL_RELEASE,
}


class DomainRef(BaseModel):
    ref_id: str
    ref_type: str


class ScientificDecisionBinding(BaseModel):
    """Authority-resolved immutable payload for one scientific decision."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    decision_kind: Literal[
        "research_decision_package",
        "method_decision",
        "modeling_decision",
        "parameter_decision_set",
    ]
    decision_ref: str = Field(min_length=1)
    version: int = Field(ge=1)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    payload: dict[str, Any] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_identity(self) -> ScientificDecisionBinding:
        identity_fields = {
            "research_decision_package": "research_decision_package_id",
            "method_decision": "method_decision_id",
            "modeling_decision": "modeling_decision_id",
            "parameter_decision_set": "parameter_decision_set_id",
        }
        if self.payload.get(identity_fields[self.decision_kind]) != self.decision_ref:
            raise ValueError("scientific decision payload identity mismatch")
        if self.content_sha256 != scientific_decision_content_sha256(
            self.decision_kind,
            self.decision_ref,
            self.version,
            self.payload,
        ):
            raise ValueError("scientific decision content hash mismatch")
        return self


def scientific_decision_content_sha256(
    decision_kind: Literal[
        "research_decision_package",
        "method_decision",
        "modeling_decision",
        "parameter_decision_set",
    ],
    decision_ref: str,
    version: int,
    payload: dict[str, Any],
) -> str:
    """Return the canonical content digest shared by decision stores and consumers."""
    return _canonical_payload_sha256(
        {
            "decision_kind": decision_kind,
            "decision_ref": decision_ref,
            "version": version,
            "payload": payload,
        }
    )


class ScientificDecisionConsumption(BaseModel):
    """The three decision inputs consumed by an engine, bound to its RDP."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_core.scientific_decision_consumption.v1"] = (
        "chem_compute_core.scientific_decision_consumption.v1"
    )
    research_decision_package: ScientificDecisionBinding
    method_decision: ScientificDecisionBinding
    modeling_decision: ScientificDecisionBinding
    parameter_decision_sets: tuple[ScientificDecisionBinding, ...] = Field(min_length=1)
    consumption_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def issue(
        cls,
        *,
        research_decision_package: ScientificDecisionBinding,
        method_decision: ScientificDecisionBinding,
        modeling_decision: ScientificDecisionBinding,
        parameter_decision_sets: list[ScientificDecisionBinding]
        | tuple[ScientificDecisionBinding, ...],
    ) -> ScientificDecisionConsumption:
        payload: dict[str, Any] = {
            "contract_version": "chem_compute_core.scientific_decision_consumption.v1",
            "research_decision_package": research_decision_package.model_dump(mode="json"),
            "method_decision": method_decision.model_dump(mode="json"),
            "modeling_decision": modeling_decision.model_dump(mode="json"),
            "parameter_decision_sets": [
                item.model_dump(mode="json") for item in parameter_decision_sets
            ],
        }
        return cls(**payload, consumption_sha256=_canonical_payload_sha256(payload))

    @model_validator(mode="after")
    def validate_cross_references(self) -> ScientificDecisionConsumption:
        if self.research_decision_package.decision_kind != "research_decision_package":
            raise ValueError("research_decision_package binding has the wrong kind")
        if self.method_decision.decision_kind != "method_decision":
            raise ValueError("method_decision binding has the wrong kind")
        if self.modeling_decision.decision_kind != "modeling_decision":
            raise ValueError("modeling_decision binding has the wrong kind")
        if any(
            item.decision_kind != "parameter_decision_set" for item in self.parameter_decision_sets
        ):
            raise ValueError("parameter decision binding has the wrong kind")
        package = self.research_decision_package.payload
        if package.get("method_decision_ref") != self.method_decision.decision_ref:
            raise ValueError("RDP method decision ref does not match consumption")
        if package.get("modeling_decision_ref") != self.modeling_decision.decision_ref:
            raise ValueError("RDP modeling decision ref does not match consumption")
        if package.get("parameter_decision_set_refs") != [
            item.decision_ref for item in self.parameter_decision_sets
        ]:
            raise ValueError("RDP parameter decision refs do not match consumption")
        workflow_refs = {
            item.payload.get("selected_workflow_ref")
            for item in (
                self.method_decision,
                self.modeling_decision,
                *self.parameter_decision_sets,
            )
        }
        if len(workflow_refs) != 1 or None in workflow_refs:
            raise ValueError("method, modeling, and parameter decisions must share a workflow")
        expected = _canonical_payload_sha256(
            self.model_dump(mode="json", exclude={"consumption_sha256"})
        )
        if self.consumption_sha256 != expected:
            raise ValueError("scientific decision consumption hash mismatch")
        return self

    def _revalidate_integrity(self) -> None:
        type(self).model_validate(self.model_dump(mode="python"))

    def validate_context(self, context: ScientificDecisionContext) -> None:
        self._revalidate_integrity()
        expected = {
            "research_decision_package": context.research_decision_package_ref,
            "method_decision": context.method_decision_ref,
            "modeling_decision": context.modeling_decision_ref,
        }
        for field_name, decision_ref in expected.items():
            binding = getattr(self, field_name)
            if binding.decision_ref != decision_ref:
                raise ValueError(f"decision consumption {field_name} ref mismatch")
            context_version = getattr(context, f"{field_name}_version")
            context_hash = getattr(context, f"{field_name}_sha256")
            if binding.version != context_version or binding.content_sha256 != context_hash:
                raise ValueError(f"decision consumption {field_name} version/hash mismatch")
        if [item.decision_ref for item in self.parameter_decision_sets] != list(
            context.parameter_decision_set_refs
        ):
            raise ValueError("decision consumption parameter refs mismatch")
        if [item.version for item in self.parameter_decision_sets] != list(
            context.parameter_decision_set_versions
        ) or [item.content_sha256 for item in self.parameter_decision_sets] != list(
            context.parameter_decision_set_sha256
        ):
            raise ValueError("decision consumption parameter versions/hashes mismatch")

    def validate_for_engine(self, engine_family: EngineFamily) -> None:
        self._revalidate_integrity()
        if engine_family.value not in {"vasp", "gaussian", "md", "ml"}:
            raise ValueError("scientific decision consumption is unsupported for this engine")
        method_profile_ref = self.method_decision.payload.get("method_profile_ref")
        if not isinstance(method_profile_ref, str) or not method_profile_ref.strip():
            raise ValueError("method decision must provide method_profile_ref")
        applicable = [
            item
            for item in self.parameter_decision_sets
            if item.payload.get("domain") in {engine_family.value, "structure"}
        ]
        if not applicable:
            raise ValueError(f"no parameter decision set applies to {engine_family.value}")

    def parameter_values_for_engine(self, engine_family: EngineFamily) -> dict[str, object]:
        """Return the authoritative parameter values for one engine.

        Duplicate keys are rejected when two parameter sets disagree.  The
        returned mapping is a copy and cannot mutate the authority payload.
        """
        self.validate_for_engine(engine_family)
        values: dict[str, object] = {}
        for binding in self.parameter_decision_sets:
            if binding.payload.get("domain") not in {engine_family.value, "structure"}:
                continue
            payload_values = binding.payload.get("parameter_values", {})
            if not isinstance(payload_values, dict):
                raise ValueError("parameter decision values must be a mapping")
            for key, value in payload_values.items():
                if key in values and values[key] != value:
                    raise ValueError(f"conflicting authoritative parameter value: {key}")
                values[str(key)] = value
        return dict(values)


class ScientificDecisionContext(BaseModel):
    """Immutable cross-engine binding for the four scientific decisions.

    The resolver owns dereferencing and content validation.  This contract carries
    the resulting identity bindings through input compilation and execution APIs.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    research_decision_package_ref: str = Field(min_length=1)
    method_decision_ref: str = Field(min_length=1)
    modeling_decision_ref: str = Field(min_length=1)
    parameter_decision_set_refs: tuple[str, ...] = Field(min_length=1)
    research_decision_package_version: int = Field(ge=1)
    research_decision_package_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    method_decision_version: int = Field(ge=1)
    method_decision_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    modeling_decision_version: int = Field(ge=1)
    modeling_decision_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    parameter_decision_set_versions: tuple[int, ...] = Field(min_length=1)
    parameter_decision_set_sha256: tuple[str, ...] = Field(min_length=1)
    task_graph_ref: str = Field(min_length=1)
    task_node_ref: str | None = None
    task_center_admission_ref: str = Field(min_length=1)
    state_center_snapshot_ref: str = Field(min_length=1)
    state_center_snapshot_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision_consumption: ScientificDecisionConsumption | None = None

    def validate_engine_bindings(
        self,
        *,
        research_decision_package_ref: str,
        method_decision_ref: str,
        modeling_decision_ref: str | None,
        parameter_decision_set_refs: list[str] | tuple[str, ...],
        task_graph_ref: str | None = None,
    ) -> None:
        """Validate the decision references consumed by an engine input model."""
        if self.research_decision_package_ref != research_decision_package_ref:
            raise ValueError("decision_context research package does not match request")
        if task_graph_ref is not None and self.task_graph_ref != task_graph_ref:
            raise ValueError("decision_context task graph does not match request")
        if self.method_decision_ref != method_decision_ref:
            raise ValueError("decision_context method decision does not match request")
        if self.modeling_decision_ref != modeling_decision_ref:
            raise ValueError("decision_context modeling decision does not match request")
        if tuple(self.parameter_decision_set_refs) != tuple(parameter_decision_set_refs):
            raise ValueError("decision_context parameter decisions do not match request")

    @model_validator(mode="after")
    def validate_bindings(self) -> ScientificDecisionContext:
        if len(self.parameter_decision_set_refs) != len(self.parameter_decision_set_versions):
            raise ValueError("parameter decision refs and versions must align")
        if len(self.parameter_decision_set_refs) != len(self.parameter_decision_set_sha256):
            raise ValueError("parameter decision refs and hashes must align")
        if any(not value.strip() for value in self.parameter_decision_set_sha256):
            raise ValueError("parameter_decision_set_sha256 must contain non-empty strings")
        if self.task_node_ref is not None and not self.task_node_ref.strip():
            raise ValueError("task_node_ref must be non-empty when provided")
        return self

    def require_decision_consumption(
        self, engine_family: EngineFamily
    ) -> ScientificDecisionConsumption:
        if self.decision_consumption is None:
            raise ValueError("resolved scientific decision consumption is required")
        self.decision_consumption.validate_context(self)
        self.decision_consumption.validate_for_engine(engine_family)
        return self.decision_consumption


class CompiledInputFileBinding(BaseModel):
    """Content-addressed byte identity for one compiled engine input file."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    relative_path: str = Field(min_length=1)
    role: str = Field(min_length=1)
    byte_length: int = Field(ge=0)
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DecisionBoundInputManifest(BaseModel):
    """Uniform decision-to-bytes binding consumed by final-input approval."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_core.decision_bound_input_manifest.v2"] = (
        "chem_compute_core.decision_bound_input_manifest.v2"
    )
    engine_family: EngineFamily
    candidate_ref: str = Field(min_length=1)
    decision_context: ScientificDecisionContext
    files: tuple[CompiledInputFileBinding, ...] = Field(min_length=1)
    potcar_content_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    manifest_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @classmethod
    def issue(
        cls,
        *,
        engine_family: EngineFamily,
        candidate_ref: str,
        decision_context: ScientificDecisionContext,
        files: list[CompiledInputFileBinding] | tuple[CompiledInputFileBinding, ...],
        potcar_content_sha256: str | None = None,
    ) -> DecisionBoundInputManifest:
        file_payload = [item.model_dump(mode="json") for item in files]
        candidate_payload = {
            "engine_family": engine_family.value,
            "candidate_ref": candidate_ref,
            "decision_context": decision_context.model_dump(mode="json"),
            "files": file_payload,
            "potcar_content_sha256": potcar_content_sha256,
        }
        candidate_sha256 = _canonical_payload_sha256(candidate_payload)
        payload: dict[str, Any] = {
            "contract_version": "chem_compute_core.decision_bound_input_manifest.v2",
            "engine_family": engine_family.value,
            "candidate_ref": candidate_ref,
            "decision_context": decision_context.model_dump(mode="json"),
            "files": [item.model_dump(mode="json") for item in files],
            "potcar_content_sha256": potcar_content_sha256,
            "candidate_sha256": candidate_sha256,
        }
        return cls(
            **payload,
            manifest_sha256=_canonical_payload_sha256(payload),
        )

    @model_validator(mode="after")
    def validate_manifest(self) -> DecisionBoundInputManifest:
        paths = [item.relative_path for item in self.files]
        if len(paths) != len(set(paths)):
            raise ValueError("compiled input manifest paths must be unique")
        payload = self.model_dump(mode="json", exclude={"manifest_sha256"})
        expected_candidate = _canonical_payload_sha256(
            {
                "engine_family": self.engine_family.value,
                "candidate_ref": self.candidate_ref,
                "decision_context": self.decision_context.model_dump(mode="json"),
                "files": [item.model_dump(mode="json") for item in self.files],
                "potcar_content_sha256": self.potcar_content_sha256,
            }
        )
        if self.candidate_sha256 != expected_candidate:
            raise ValueError("compiled input candidate hash mismatch")
        expected = _canonical_payload_sha256(payload)
        if self.manifest_sha256 != expected:
            raise ValueError("compiled input manifest hash mismatch")
        return self


class AuthoritativeReference(BaseModel):
    source_ref: DomainRef
    target_ref: DomainRef


_LEGAL_AUTHORITATIVE_REFERENCE_TARGETS: dict[str, set[str]] = {
    "mission": {"campaign", "resource_envelope", "decision", "approval_request"},
    "campaign": {"mission", "task_graph", "hypothesis", "reference_state"},
    "task_graph": {"campaign", "node", "task_node"},
    "node": {"task_graph", "capability", "authorization_ticket", "failure_policy"},
    "task_node": {
        "task_graph",
        "capability",
        "authorization_ticket",
        "failure_policy",
    },
    "execution_attempt": {
        "node",
        "task_node",
        "authorization_ticket",
        "artifact",
        "failure_event",
    },
    "artifact": {
        "execution_attempt",
        "node",
        "task_node",
        "run",
    },
    "evidence_record": {
        "artifact",
        "parsed_result",
        "analysis_result",
        "gate_result",
        "reference_state",
    },
    "evidence_package": {
        "artifact",
        "parsed_result",
        "analysis_result",
        "gate_result",
        "reference_state",
    },
    "claim": {"evidence_record", "evidence_package", "claim_release_policy", "review_decision"},
    "repair_attempt": {"failure_event", "capability", "reentry_decision"},
}


def _domain_ref_key(ref: DomainRef) -> tuple[str, str]:
    return (ref.ref_type, ref.ref_id)


def _format_domain_ref(ref_key: tuple[str, str]) -> str:
    ref_type, ref_id = ref_key
    return f"{ref_type}:{ref_id}"


class AuthoritativeReferenceGraph(BaseModel):
    graph_id: str = Field(min_length=1)
    object_refs: list[DomainRef] = Field(min_length=1)
    references: list[AuthoritativeReference] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_authoritative_references(self) -> AuthoritativeReferenceGraph:
        known_refs = {_domain_ref_key(ref) for ref in self.object_refs}
        if len(known_refs) != len(self.object_refs):
            raise ValueError("object_refs must be unique")

        adjacency: dict[tuple[str, str], list[tuple[str, str]]] = {
            ref_key: [] for ref_key in known_refs
        }
        for reference in self.references:
            source_key = _domain_ref_key(reference.source_ref)
            target_key = _domain_ref_key(reference.target_ref)
            if source_key not in known_refs:
                raise ValueError(f"orphan reference source: {_format_domain_ref(source_key)}")
            if target_key not in known_refs:
                raise ValueError(f"orphan reference target: {_format_domain_ref(target_key)}")

            allowed_targets = _LEGAL_AUTHORITATIVE_REFERENCE_TARGETS.get(
                reference.source_ref.ref_type
            )
            if allowed_targets is None:
                raise ValueError(
                    f"unknown authoritative source type: {reference.source_ref.ref_type}"
                )
            if reference.target_ref.ref_type not in allowed_targets:
                raise ValueError(
                    "illegal reference "
                    f"{reference.source_ref.ref_type} -> {reference.target_ref.ref_type}"
                )
            adjacency[source_key].append(target_key)

        self._reject_cycles(adjacency)
        return self

    def _reject_cycles(self, adjacency: dict[tuple[str, str], list[tuple[str, str]]]) -> None:
        visiting: set[tuple[str, str]] = set()
        visited: set[tuple[str, str]] = set()

        def visit(ref_key: tuple[str, str], trail: list[tuple[str, str]]) -> None:
            if ref_key in visited:
                return
            if ref_key in visiting:
                cycle = " -> ".join(_format_domain_ref(item) for item in [*trail, ref_key])
                raise ValueError(f"cyclic authoritative reference: {cycle}")

            visiting.add(ref_key)
            for target_key in adjacency.get(ref_key, []):
                visit(target_key, [*trail, ref_key])
            visiting.remove(ref_key)
            visited.add(ref_key)

        for ref_key in adjacency:
            visit(ref_key, [])


class Quantity(BaseModel):
    kind: QuantityKind
    value: float | int | str
    unit: str
    uncertainty: float | None = None


class CoordinateSet(BaseModel):
    coordinate_set_id: str = Field(min_length=1)
    coordinate_system: str = Field(min_length=1)
    unit: str = Field(min_length=1)
    atom_labels: list[str] = Field(min_length=1)
    coordinates: list[tuple[float, float, float]] = Field(min_length=1)
    source_ref: DomainRef
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_coordinate_shape(self) -> CoordinateSet:
        if len(self.atom_labels) != len(self.coordinates):
            raise ValueError("atom_labels must match coordinates")
        if any(not atom_label.strip() for atom_label in self.atom_labels):
            raise ValueError("atom_labels must be non-empty")
        return self

    @property
    def atom_count(self) -> int:
        return len(self.coordinates)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.coordinate_set_id, ref_type="coordinate_set")


class AtomIdentityMap(BaseModel):
    atom_identity_map_id: str = Field(min_length=1)
    source_object_ref: DomainRef
    target_object_ref: DomainRef
    atom_mappings: dict[str, str] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.atom_identity_map_id, ref_type="atom_identity_map")


class StructureUnitConversion(BaseModel):
    unit_conversion_id: str = Field(min_length=1)
    quantity_kind: QuantityKind
    input_unit: str = Field(min_length=1)
    output_unit: str = Field(min_length=1)
    scale_factor: float = Field(gt=0)
    offset: float = 0.0
    source_ref: DomainRef | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def reject_silent_same_unit_conversion(self) -> StructureUnitConversion:
        if self.input_unit == self.output_unit and (self.scale_factor != 1.0 or self.offset != 0.0):
            raise ValueError("same-unit conversion must use scale_factor=1 and offset=0")
        return self

    def convert_value(self, value: float | int) -> float:
        return float(value) * self.scale_factor + self.offset

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.unit_conversion_id, ref_type="unit_transformation")


class StructureConditionSet(BaseModel):
    condition_set_id: str = Field(min_length=1)
    temperature: Quantity | None = None
    pressure: Quantity | None = None
    standard_state: str | None = None
    solvent_model: str | None = None
    electrochemical_context: dict[str, Any] = Field(default_factory=dict)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.condition_set_id, ref_type="condition_set")


class TopologyDescriptor(BaseModel):
    topology_descriptor_id: str = Field(min_length=1)
    system_ref: DomainRef
    atom_count: int = Field(ge=1)
    bond_count: int = Field(ge=0)
    source_ref: DomainRef | None = None
    bond_refs: list[DomainRef] = Field(default_factory=list)
    missing_bond_refs: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.topology_descriptor_id, ref_type="topology_descriptor")


class SecretRef(BaseModel):
    secret_id: str
    env_var: str
    scope: SecretScope
    description: str = ""
    secret_manager_ref: DomainRef | None = None
    secret_value: str | None = None

    @model_validator(mode="after")
    def reject_inline_secret_values(self) -> SecretRef:
        if self.secret_value:
            raise ValueError("SecretRef must not store secret values")
        if not self.env_var.startswith("CHEM_COMPUTE_"):
            raise ValueError("SecretRef env_var must use CHEM_COMPUTE_ prefix")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.secret_id, ref_type="secret_ref")


class ProviderCapability(BaseModel):
    capability_id: str
    kind: ProviderCapabilityKind
    description: str = Field(min_length=1)
    input_contract_ref: DomainRef | None = None
    output_contract_ref: DomainRef | None = None
    dry_run_supported: bool = True

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.capability_id, ref_type="provider_capability")


class SourceProvider(BaseModel):
    provider_id: str
    name: str
    kind: ProviderSourceKind
    capabilities: list[ProviderCapability] = Field(min_length=1)
    auth_scheme: AuthScheme
    base_url: str | None = None
    secret_refs: list[SecretRef] = Field(default_factory=list)
    license_note: str = Field(min_length=1)
    rate_limit_note: str | None = None
    terms_url: str | None = None
    docs_url: str | None = None
    selected_option: str = Field(min_length=1)
    selection_reason: str = Field(min_length=1)
    legacy_source_refs: list[DomainRef] = Field(default_factory=list)
    oss_alternative_refs: list[DomainRef] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_auth_secret_refs(self) -> SourceProvider:
        if self.auth_scheme != AuthScheme.NONE and not self.secret_refs:
            raise ValueError("authenticated providers require secret refs")
        if self.auth_scheme == AuthScheme.NONE and self.secret_refs:
            raise ValueError("providers without auth must not declare secret refs")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.provider_id, ref_type="source_provider")


class SourceRegistry(BaseModel):
    registry_id: str
    providers: list[SourceProvider] = Field(min_length=1)
    owner: str = "architecture"
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def reject_duplicate_provider_ids(self) -> SourceRegistry:
        provider_ids = [provider.provider_id for provider in self.providers]
        if len(provider_ids) != len(set(provider_ids)):
            raise ValueError("source registry providers must have unique provider IDs")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.registry_id, ref_type="source_registry")


class MethodProfileRef(BaseModel):
    profile_id: str
    version: str


class MethodProfile(BaseModel):
    profile_id: str
    version: str
    engine_family: EngineFamily
    software_versions: list[str] = Field(min_length=1)
    parameters: dict[str, Any] = Field(min_length=1)
    convergence: dict[str, Any] = Field(min_length=1)
    validator_gate_ids: list[str] = Field(min_length=1)
    citation_refs: list[str] = Field(min_length=1)
    known_limitations: list[str] = Field(min_length=1)

    def ref(self) -> MethodProfileRef:
        return MethodProfileRef(profile_id=self.profile_id, version=self.version)


class ScientificSystem(BaseModel):
    system_id: str
    kind: SystemKind
    composition: str | None = None
    structure_ref: DomainRef | None = None
    molecule_ref: DomainRef | None = None
    trajectory_ref: DomainRef | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.system_id, ref_type="system")


class EvidenceRecord(BaseModel):
    evidence_id: str
    level: EvidenceLevel
    claim_eligibility: ClaimEligibility
    artifact_refs: list[DomainRef] = Field(min_length=1)
    artifact_roles: list[ArtifactRole] = Field(default_factory=list)
    gate_refs: list[DomainRef] = Field(default_factory=list)
    gate_statuses: list[GateStatus] = Field(default_factory=list)
    provenance_event_refs: list[DomainRef] = Field(default_factory=list)
    extraction_method: str | None = None
    confidence: str | None = None
    summary: str = Field(min_length=1)
    limitations: list[str] = Field(min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_claim_eligibility_ceiling(self) -> EvidenceRecord:
        ceiling = EVIDENCE_LEVEL_CEILING[self.level]
        if ELIGIBILITY_RANK[self.claim_eligibility] > ELIGIBILITY_RANK[ceiling]:
            raise ValueError(
                f"{self.level} evidence cannot support {self.claim_eligibility} claims"
            )
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.evidence_id, ref_type="evidence_record")


class ClaimReleasePolicy(BaseModel):
    policy_id: str
    version: str
    minimum_eligibility_by_state: dict[ClaimReleaseState, ClaimEligibility]
    background_only_levels: set[EvidenceLevel] = Field(
        default_factory=lambda: {EvidenceLevel.LITERATURE_BACKGROUND}
    )
    engineering_only_levels: set[EvidenceLevel] = Field(
        default_factory=lambda: {
            EvidenceLevel.DRY_RUN,
            EvidenceLevel.FIXTURE,
            EvidenceLevel.PARSER_REPLAY,
            EvidenceLevel.REMOTE_RECEIPT,
        }
    )

    @classmethod
    def default(cls, policy_id: str, version: str) -> ClaimReleasePolicy:
        return cls(
            policy_id=policy_id,
            version=version,
            minimum_eligibility_by_state={
                ClaimReleaseState.DRAFT: ClaimEligibility.BACKGROUND_ONLY,
                ClaimReleaseState.INTERNAL_REVIEW: ClaimEligibility.INTERNAL_REVIEW,
                ClaimReleaseState.ACCEPTED: ClaimEligibility.ACCEPTED_CLAIM,
                ClaimReleaseState.EXTERNAL_RELEASE: ClaimEligibility.EXTERNAL_RELEASE,
                ClaimReleaseState.REJECTED: ClaimEligibility.BACKGROUND_ONLY,
                ClaimReleaseState.SUPERSEDED: ClaimEligibility.BACKGROUND_ONLY,
                ClaimReleaseState.NEEDS_MORE_EVIDENCE: ClaimEligibility.BACKGROUND_ONLY,
            },
        )

    def allows_state(
        self,
        evidence_records: list[EvidenceRecord],
        target_state: ClaimReleaseState,
    ) -> bool:
        if target_state in {
            ClaimReleaseState.DRAFT,
            ClaimReleaseState.REJECTED,
            ClaimReleaseState.SUPERSEDED,
            ClaimReleaseState.NEEDS_MORE_EVIDENCE,
        }:
            return True

        required = self.minimum_eligibility_by_state[target_state]

        def effective_rank(record: EvidenceRecord) -> int:
            rank = ELIGIBILITY_RANK[record.claim_eligibility]
            if record.level in self.background_only_levels:
                rank = min(rank, ELIGIBILITY_RANK[ClaimEligibility.BACKGROUND_ONLY])
            if record.level in self.engineering_only_levels:
                rank = min(rank, ELIGIBILITY_RANK[ClaimEligibility.ENGINEERING_VALIDATION])
            return rank

        return any(
            effective_rank(record) >= ELIGIBILITY_RANK[required] for record in evidence_records
        )

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.policy_id, ref_type="claim_release_policy")


class Claim(BaseModel):
    claim_id: str
    version: str
    text: str = Field(min_length=1)
    state: ClaimReleaseState
    evidence_refs: list[DomainRef] = Field(default_factory=list)
    release_policy_ref: DomainRef
    limitations: list[str] = Field(default_factory=list)
    supersedes_claim_ref: DomainRef | None = None

    @model_validator(mode="after")
    def require_evidence_for_released_states(self) -> Claim:
        if (
            self.state in {ClaimReleaseState.ACCEPTED, ClaimReleaseState.EXTERNAL_RELEASE}
            and not self.evidence_refs
        ):
            raise ValueError("accepted and external-release claims require evidence refs")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.claim_id, ref_type="claim")


class ClaimReleaseDecision(BaseModel):
    decision_id: str
    claim_ref: DomainRef
    target_state: ClaimReleaseState
    policy: ClaimReleasePolicy
    evidence_records: list[EvidenceRecord] = Field(default_factory=list)
    decided_by: str
    decided_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    gate_refs: list[DomainRef] = Field(default_factory=list)
    rationale: str = ""

    @model_validator(mode="after")
    def enforce_release_policy(self) -> ClaimReleaseDecision:
        if not self.policy.allows_state(self.evidence_records, self.target_state):
            raise ValueError(
                f"evidence records do not satisfy release policy for {self.target_state}"
            )
        return self


class ScientificRuleKernel(BaseModel):
    kernel_id: str
    version: str
    rule_refs: list[DomainRef] = Field(min_length=1)
    gate_ids: list[str] = Field(min_length=1)
    claim_release_policy_ref: DomainRef
    method_profile_refs: list[MethodProfileRef] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.kernel_id, ref_type="scientific_rule_kernel")


class EvidenceLedger(BaseModel):
    ledger_id: str
    records: list[EvidenceRecord] = Field(min_length=1)
    rule_kernel_ref: DomainRef
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def reject_duplicate_evidence_ids(self) -> EvidenceLedger:
        evidence_ids = [record.evidence_id for record in self.records]
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("evidence ledger records must have unique evidence IDs")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.ledger_id, ref_type="evidence_ledger")


class ReferenceState(BaseModel):
    reference_state_id: str
    rule_kernel_ref: DomainRef
    evidence_ledger_ref: DomainRef
    claim_release_policy_ref: DomainRef
    method_profile_refs: list[MethodProfileRef] = Field(default_factory=list)
    source_object_ref: DomainRef | None = None
    reference_value: Quantity | None = None
    unit_system: str | None = None
    condition_refs: list[DomainRef] = Field(default_factory=list)
    condition_summary: dict[str, Any] = Field(default_factory=dict)
    consistency_policy_ref: DomainRef | None = None
    captured_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.reference_state_id, ref_type="reference_state")


class KnowledgeBindingPackage(BaseModel):
    knowledge_binding_package_id: str = Field(min_length=1)
    source_record_refs: list[DomainRef] = Field(min_length=1)
    document_artifact_refs: list[DomainRef] = Field(min_length=1)
    chunk_refs: list[DomainRef] = Field(default_factory=list)
    normalized_entity_refs: list[DomainRef] = Field(default_factory=list)
    evidence_candidate_refs: list[DomainRef] = Field(default_factory=list)
    writeback_scope: str = Field(min_length=1)
    source_type: str = Field(min_length=1)
    source_quality_gate_status: GateStatus
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility
    limitations: list[str] = Field(min_length=1)
    can_support_accepted_claim: bool = False
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_claim_boundary(self) -> KnowledgeBindingPackage:
        ceiling = EVIDENCE_LEVEL_CEILING[self.evidence_level]
        if ELIGIBILITY_RANK[self.claim_eligibility_ceiling] > ELIGIBILITY_RANK[ceiling]:
            raise ValueError(
                f"{self.evidence_level} evidence cannot support "
                f"{self.claim_eligibility_ceiling} claims"
            )
        if self.can_support_accepted_claim:
            if (
                ELIGIBILITY_RANK[self.claim_eligibility_ceiling]
                < ELIGIBILITY_RANK[ClaimEligibility.ACCEPTED_CLAIM]
            ):
                raise ValueError(
                    "can_support_accepted_claim requires accepted_claim or stronger eligibility"
                )
            if self.source_quality_gate_status != GateStatus.PASS:
                raise ValueError("can_support_accepted_claim requires a passing source gate")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.knowledge_binding_package_id,
            ref_type="knowledge_binding_package",
        )


class CanonicalStructure(BaseModel):
    canonical_object_id: str = Field(min_length=1)
    source_artifact_ref: DomainRef
    representation_kind: str = Field(min_length=1)
    element_symbols: list[str] = Field(min_length=1)
    coordinate_ref: DomainRef
    coordinate_units: str | None = None
    cell_ref: DomainRef | None = None
    charge: int
    spin_multiplicity: int = Field(ge=1)
    provenance_refs: list[DomainRef] = Field(min_length=1)
    atom_identity_map_ref: DomainRef | None = None
    topology_ref: DomainRef | None = None
    condition_set_ref: DomainRef | None = None
    periodic_boundary_flags: tuple[bool, bool, bool] | None = None
    source_metadata: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.canonical_object_id, ref_type="canonical_structure")


class CanonicalMolecule(CanonicalStructure):
    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.canonical_object_id, ref_type="canonical_molecule")


class ConversionReceipt(BaseModel):
    conversion_receipt_id: str = Field(min_length=1)
    input_object_ref: DomainRef
    output_object_ref: DomainRef
    conversion_rule_ref: DomainRef
    unit_transformation_refs: list[DomainRef] = Field(min_length=1)
    input_format: str | None = None
    output_format: str | None = None
    conversion_tool_ref: DomainRef | None = None
    conversion_profile_ref: DomainRef | None = None
    atom_identity_map_ref: DomainRef | None = None
    topology_changed: bool = False
    topology_changes: list[str] = Field(default_factory=list)
    information_loss: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    provenance_refs: list[DomainRef] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_topology_change_disclosure(self) -> ConversionReceipt:
        if self.topology_changes and not self.topology_changed:
            raise ValueError("topology_changes require topology_changed")
        if self.topology_changed and not self.topology_changes:
            raise ValueError("topology-changing conversions require topology_changes")
        if self.topology_changed and not self.warnings:
            raise ValueError("topology-changing conversions require warnings")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.conversion_receipt_id, ref_type="conversion_receipt")


class TopologyReviewPacket(BaseModel):
    topology_review_packet_id: str = Field(min_length=1)
    system_ref: DomainRef
    missing_atoms: list[str] = Field(default_factory=list)
    missing_bonds: list[str] = Field(default_factory=list)
    charge_balance_status: GateStatus
    parameterization_status: GateStatus
    human_review_required: bool
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_review_boundary(self) -> TopologyReviewPacket:
        blocked_statuses = {GateStatus.FAIL, GateStatus.BLOCKED}
        has_topology_gap = (
            bool(self.missing_atoms)
            or bool(self.missing_bonds)
            or self.charge_balance_status in blocked_statuses
            or self.parameterization_status in blocked_statuses
        )
        if has_topology_gap and not self.human_review_required:
            raise ValueError("topology gaps require human_review_required")
        if (
            self.charge_balance_status in blocked_statuses
            or self.parameterization_status in blocked_statuses
        ) and not self.blockers:
            raise ValueError("blocked topology reviews require blockers")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.topology_review_packet_id,
            ref_type="topology_review_packet",
        )


class ConsistencyCheck(BaseModel):
    consistency_check_id: str = Field(min_length=1)
    input_refs: list[DomainRef] = Field(min_length=1)
    reference_state_ref: DomainRef
    unit_conversion_refs: list[DomainRef] = Field(default_factory=list)
    input_unit: str | None = None
    reference_unit: str | None = None
    condition_signature: dict[str, Any] = Field(default_factory=dict)
    reference_condition_signature: dict[str, Any] = Field(default_factory=dict)
    status: GateStatus
    blockers: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_blocked_status_reason(self) -> ConsistencyCheck:
        if self.reference_state_ref.ref_type != "reference_state":
            raise ValueError("reference_state_ref must refer to a reference_state")
        if any(ref.ref_type != "unit_transformation" for ref in self.unit_conversion_refs):
            raise ValueError("unit_conversion_refs must refer to unit_transformation records")
        if not self.unit_conversion_refs:
            if self.input_unit and self.reference_unit and self.input_unit != self.reference_unit:
                raise ValueError("incompatible units require unit_conversion_refs")
            raise ValueError("consistency checks require unit_conversion_refs")
        if (
            self.condition_signature
            and self.reference_condition_signature
            and self.condition_signature != self.reference_condition_signature
            and (self.status not in {GateStatus.FAIL, GateStatus.BLOCKED} or not self.blockers)
        ):
            raise ValueError("mixed-condition comparisons require blocked status and blockers")
        if self.status in {GateStatus.FAIL, GateStatus.BLOCKED} and not self.blockers:
            raise ValueError("blocked consistency checks require blockers")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.consistency_check_id, ref_type="consistency_check")


class GateResult(BaseModel):
    gate_id: str
    status: GateStatus
    severity: Severity = Severity.INFO
    message: str
    evidence_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    metrics: dict[str, Quantity] = Field(default_factory=dict)


class CalculationTask(BaseModel):
    task_id: str
    engine_family: EngineFamily
    method_profile_id: str | None = None
    method_profile: MethodProfileRef | None = None
    system_ref: DomainRef | None = None
    input_refs: list[str] = Field(default_factory=list)
    requested_properties: list[str] = Field(default_factory=list)
    campaign_id: str | None = None
    hypothesis_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_method_profile_id(self) -> CalculationTask:
        if self.method_profile is not None and self.method_profile_id is None:
            self.method_profile_id = self.method_profile.profile_id
        if self.method_profile_id is None:
            raise ValueError("method_profile_id or method_profile is required")
        return self


class RuntimeContext(BaseModel):
    workspace: Path
    environment: str = "development"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProbeResult(BaseModel):
    plugin_id: str
    ok: bool
    message: str
    capabilities: list[str] = Field(default_factory=list)


class MaterializedInputFile(BaseModel):
    relative_path: str
    role: str
    description: str
    write_mode: str
    would_write: bool = False
    evidence_level: EvidenceLevel = EvidenceLevel.DRY_RUN
    limitations: list[str] = Field(default_factory=list)


class MaterializedInputBundle(BaseModel):
    task_id: str
    workdir: Path
    artifact_refs: list[str] = Field(default_factory=list)
    command_preview: list[str] = Field(default_factory=list)
    file_manifest: list[MaterializedInputFile] = Field(default_factory=list)


class ComputeAuthorization(BaseModel):
    authorization_id: str
    operator: str
    purpose: str
    allowed_plugins: list[str]
    allowed_runner_profiles: list[str]
    max_walltime_minutes: int
    expires_at: datetime
    allowed_commands: list[str] = Field(default_factory=list)
    max_nodes: int = 0
    max_cpus: int = 0
    max_gpus: int = 0
    max_storage_gb: float = 0.0
    stop_conditions: list[str] = Field(default_factory=list)
    authorization_ticket_ref: str | None = None
    approval_decision_ref: str | None = None
    side_effect_level: str | None = Field(default=None, pattern="^P[0-6]$")
    allowed_actions: list[str] = Field(default_factory=list)
    target_environment: str = "local"

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.authorization_id, ref_type="compute_authorization")


REMOTE_EXECUTION_BINDING_CONTRACT_VERSION = "chem_compute_core.remote_execution_binding.v1"
_IMMUTABLE_REMOTE_STAGING_REF_TYPES = frozenset(
    {"immutable_execution_staging", "immutable_vasp_staging"}
)


class RemoteExecutionBindingV1(BaseModel):
    model_config = ConfigDict(frozen=True)

    contract_version: str = REMOTE_EXECUTION_BINDING_CONTRACT_VERSION
    binding_id: str = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    transport_target: str = Field(min_length=1)
    namespace: str = Field(min_length=1)
    remote_workdir: str = Field(min_length=1)
    staged_ref: DomainRef
    staged_manifest_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    staged_readback_receipt_id: str = Field(min_length=1)
    authorization_ref: str = Field(min_length=1)
    service_identity: str = Field(min_length=1)
    scheduler_identity: str = Field(min_length=1)
    job_start_verifier_ref: DomainRef

    @classmethod
    def issue(
        cls,
        *,
        runner_profile_ref: str,
        transport_target: str,
        namespace: str,
        remote_workdir: str,
        staged_ref: DomainRef,
        staged_manifest_sha256: str,
        staged_readback_receipt_id: str,
        authorization_ref: str,
        service_identity: str,
        scheduler_identity: str,
        job_start_verifier_ref: DomainRef,
    ) -> RemoteExecutionBindingV1:
        payload: dict[str, Any] = {
            "authorization_ref": authorization_ref,
            "contract_version": REMOTE_EXECUTION_BINDING_CONTRACT_VERSION,
            "job_start_verifier_ref": job_start_verifier_ref.model_dump(mode="json"),
            "namespace": namespace,
            "remote_workdir": remote_workdir,
            "runner_profile_ref": runner_profile_ref,
            "scheduler_identity": scheduler_identity,
            "service_identity": service_identity,
            "staged_manifest_sha256": staged_manifest_sha256.lower(),
            "staged_readback_receipt_id": staged_readback_receipt_id,
            "staged_ref": staged_ref.model_dump(mode="json"),
            "transport_target": transport_target,
        }
        return cls(
            binding_id="remote-execution." + _canonical_payload_sha256(payload),
            **payload,
        )

    @model_validator(mode="after")
    def validate_binding(self) -> RemoteExecutionBindingV1:
        if self.contract_version != REMOTE_EXECUTION_BINDING_CONTRACT_VERSION:
            raise ValueError("remote execution binding contract version mismatch")
        text_values = (
            self.runner_profile_ref,
            self.transport_target,
            self.namespace,
            self.remote_workdir,
            self.staged_readback_receipt_id,
            self.authorization_ref,
            self.service_identity,
            self.scheduler_identity,
        )
        if any(value != value.strip() for value in text_values):
            raise ValueError("remote execution binding text must be normalized")
        if any(character in value for value in text_values for character in "\r\n\0"):
            raise ValueError("remote execution binding text contains control characters")
        namespace = PurePosixPath(self.namespace)
        remote_workdir = PurePosixPath(self.remote_workdir)
        if (
            "\\" in self.namespace
            or namespace.is_absolute()
            or namespace.as_posix() != self.namespace
            or any(part in {"", ".", ".."} for part in namespace.parts)
        ):
            raise ValueError("remote execution namespace must be a safe relative POSIX path")
        if (
            "\\" in self.remote_workdir
            or not remote_workdir.is_absolute()
            or remote_workdir.as_posix() != self.remote_workdir
            or any(part in {".", ".."} for part in remote_workdir.parts)
        ):
            raise ValueError("remote execution workdir must be an absolute normalized POSIX path")
        if remote_workdir.parts[-len(namespace.parts) :] != namespace.parts:
            raise ValueError("remote execution workdir must end with the bound namespace")
        if self.staged_ref.ref_type not in _IMMUTABLE_REMOTE_STAGING_REF_TYPES:
            raise ValueError("remote execution binding requires immutable execution staging")
        if self.job_start_verifier_ref.ref_type != "job_start_manifest_verifier":
            raise ValueError("remote execution binding requires a job-start manifest verifier")
        if self.service_identity == self.scheduler_identity:
            raise ValueError("staging service and scheduler identities must be distinct")
        payload = self.model_dump(mode="json", exclude={"binding_id"})
        expected_id = "remote-execution." + _canonical_payload_sha256(payload)
        if self.binding_id != expected_id:
            raise ValueError("remote execution binding id mismatch")
        return self


class CanonicalExecutionContext(BaseModel):
    """Immutable pre-run identity shared by submission and later run stages."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    research_decision_package_ref: DomainRef
    task_graph_ref: DomainRef
    task_ref: DomainRef
    submission_request_ref: DomainRef
    run_ref: DomainRef | None = None

    @classmethod
    def issue(
        cls,
        *,
        research_decision_package_ref: DomainRef,
        task_graph_ref: DomainRef,
        task_ref: DomainRef,
        submission_request_ref: DomainRef,
        run_ref: DomainRef | None = None,
    ) -> CanonicalExecutionContext:
        return cls(
            research_decision_package_ref=research_decision_package_ref,
            task_graph_ref=task_graph_ref,
            task_ref=task_ref,
            submission_request_ref=submission_request_ref,
            run_ref=run_ref,
        )

    @model_validator(mode="after")
    def validate_context(self) -> CanonicalExecutionContext:
        expected_types = {
            "research_decision_package_ref": {"research_decision_package", "rdp"},
            "task_graph_ref": {"task_graph"},
            "task_ref": {"calculation_task", "task", "domain_task_plan"},
            "submission_request_ref": {"submission_request", "runner_submit_request"},
        }
        for field_name, allowed_types in expected_types.items():
            ref = getattr(self, field_name)
            if ref.ref_type not in allowed_types:
                raise ValueError(
                    f"{field_name} must use one of {sorted(allowed_types)}, got {ref.ref_type}"
                )
        if self.run_ref is not None and self.run_ref.ref_type not in {"run", "run_handle"}:
            raise ValueError("run_ref must refer to a run handle")
        return self

    def with_run(self, run_ref: DomainRef) -> CanonicalExecutionContext:
        return self.model_copy(update={"run_ref": run_ref})

    def bind_run(self, run_ref: DomainRef) -> CanonicalExecutionChain:
        if run_ref.ref_type not in {"run", "run_handle"}:
            raise ValueError("run_ref must refer to a run handle")
        return CanonicalExecutionChain.issue(
            research_decision_package_ref=self.research_decision_package_ref,
            task_graph_ref=self.task_graph_ref,
            task_ref=self.task_ref,
            submission_request_ref=self.submission_request_ref,
            run_ref=run_ref,
        )


class CanonicalExecutionChain(BaseModel):
    """Stable identity binding shared by submission, run, parser and qualification.

    Engine-specific receipts may carry richer payloads, but this small core DTO is
    the authoritative cross-stage identity.  It is intentionally independent of
    scheduler IDs and artifact locations, which can change during recovery.
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    chain_id: str = Field(min_length=1)
    research_decision_package_ref: DomainRef
    task_graph_ref: DomainRef
    task_ref: DomainRef
    submission_request_ref: DomainRef
    run_ref: DomainRef
    parser_receipt_ref: DomainRef | None = None
    qualification_result_ref: DomainRef | None = None

    @classmethod
    def issue(
        cls,
        *,
        research_decision_package_ref: DomainRef,
        task_graph_ref: DomainRef,
        task_ref: DomainRef,
        submission_request_ref: DomainRef,
        run_ref: DomainRef,
        parser_receipt_ref: DomainRef | None = None,
        qualification_result_ref: DomainRef | None = None,
    ) -> CanonicalExecutionChain:
        payload: dict[str, Any] = {
            "research_decision_package_ref": research_decision_package_ref.model_dump(mode="json"),
            "task_graph_ref": task_graph_ref.model_dump(mode="json"),
            "task_ref": task_ref.model_dump(mode="json"),
            "submission_request_ref": submission_request_ref.model_dump(mode="json"),
            "run_ref": run_ref.model_dump(mode="json"),
            "parser_receipt_ref": (
                None if parser_receipt_ref is None else parser_receipt_ref.model_dump(mode="json")
            ),
            "qualification_result_ref": (
                None
                if qualification_result_ref is None
                else qualification_result_ref.model_dump(mode="json")
            ),
        }
        return cls(chain_id="execution-chain." + _canonical_payload_sha256(payload), **payload)

    @model_validator(mode="after")
    def validate_chain(self) -> CanonicalExecutionChain:
        expected_types = {
            "research_decision_package_ref": {"research_decision_package", "rdp"},
            "task_graph_ref": {"task_graph"},
            "task_ref": {"calculation_task", "task", "domain_task_plan"},
            "submission_request_ref": {"submission_request", "runner_submit_request"},
            "run_ref": {"run", "run_handle"},
        }
        for field_name, allowed_types in expected_types.items():
            ref = getattr(self, field_name)
            if ref.ref_type not in allowed_types:
                raise ValueError(
                    f"{field_name} must use one of {sorted(allowed_types)}, got {ref.ref_type}"
                )
        for field_name in ("parser_receipt_ref", "qualification_result_ref"):
            ref = getattr(self, field_name)
            if ref is not None and ref.ref_type not in {
                "parser_receipt",
                "qualification_result",
            }:
                raise ValueError(f"{field_name} has an invalid ref type: {ref.ref_type}")
        if self.qualification_result_ref is not None and self.parser_receipt_ref is None:
            raise ValueError("qualification_result_ref requires parser_receipt_ref")
        payload = self.model_dump(mode="json", exclude={"chain_id"})
        expected_id = "execution-chain." + _canonical_payload_sha256(payload)
        if self.chain_id != expected_id:
            raise ValueError("canonical execution chain id mismatch")
        return self

    def with_stage(
        self,
        *,
        parser_receipt_ref: DomainRef | None = None,
        qualification_result_ref: DomainRef | None = None,
    ) -> CanonicalExecutionChain:
        """Return a new chain after appending immutable downstream stage refs."""
        if (
            parser_receipt_ref is not None
            and self.parser_receipt_ref is not None
            and parser_receipt_ref != self.parser_receipt_ref
        ):
            raise ValueError("parser_receipt_ref is already bound to this chain")
        if (
            qualification_result_ref is not None
            and self.qualification_result_ref is not None
            and qualification_result_ref != self.qualification_result_ref
        ):
            raise ValueError("qualification_result_ref is already bound to this chain")
        return self.issue(
            research_decision_package_ref=self.research_decision_package_ref,
            task_graph_ref=self.task_graph_ref,
            task_ref=self.task_ref,
            submission_request_ref=self.submission_request_ref,
            run_ref=self.run_ref,
            parser_receipt_ref=parser_receipt_ref or self.parser_receipt_ref,
            qualification_result_ref=qualification_result_ref or self.qualification_result_ref,
        )

    def bind_parser_receipt(self, receipt: ParserReceipt) -> CanonicalExecutionChain:
        if receipt.task_ref != self.task_ref:
            raise ValueError("parser receipt task does not match canonical execution chain")
        context = receipt.canonical_execution_context
        if context is None or (
            context.research_decision_package_ref != self.research_decision_package_ref
            or context.task_graph_ref != self.task_graph_ref
            or context.task_ref != self.task_ref
            or context.submission_request_ref != self.submission_request_ref
            or context.run_ref != self.run_ref
        ):
            raise ValueError("parser receipt canonical execution context does not match chain")
        return self.with_stage(parser_receipt_ref=receipt.ref())

    def bind_qualification_result(
        self,
        result: QualificationResult,
    ) -> CanonicalExecutionChain:
        if result.task_ref != self.task_ref:
            raise ValueError("qualification task does not match canonical execution chain")
        if self.parser_receipt_ref != result.parser_receipt_ref:
            raise ValueError(
                "qualification parser receipt does not match canonical execution chain"
            )
        if result.canonical_execution_context is None or (
            result.canonical_execution_context.research_decision_package_ref
            != self.research_decision_package_ref
            or result.canonical_execution_context.task_graph_ref != self.task_graph_ref
            or result.canonical_execution_context.task_ref != self.task_ref
            or result.canonical_execution_context.submission_request_ref
            != self.submission_request_ref
            or result.canonical_execution_context.run_ref != self.run_ref
        ):
            raise ValueError("qualification canonical execution context does not match chain")
        return self.with_stage(qualification_result_ref=result.ref())


class RunHandle(BaseModel):
    run_id: str
    task_id: str
    runner_profile_id: str
    external_id: str | None = None
    remote_execution_binding: RemoteExecutionBindingV1 | None = None
    canonical_execution_context: CanonicalExecutionContext | None = None
    canonical_execution_chain: CanonicalExecutionChain | None = None

    @model_validator(mode="after")
    def validate_canonical_chain(self) -> RunHandle:
        chain = self.canonical_execution_chain
        context = self.canonical_execution_context
        if context is not None:
            if context.run_ref is None or context.run_ref.ref_id != self.run_id:
                raise ValueError("run handle run_id must match canonical execution context")
            if context.task_ref.ref_id != self.task_id:
                raise ValueError("run handle task_id must match canonical execution context")
        if chain is not None:
            if chain.task_ref.ref_id != self.task_id:
                raise ValueError("run handle task_id must match canonical execution chain")
            if chain.run_ref.ref_id != self.run_id:
                raise ValueError("run handle run_id must match canonical execution chain")
            if context is not None and (
                context.research_decision_package_ref != chain.research_decision_package_ref
                or context.task_graph_ref != chain.task_graph_ref
                or context.task_ref != chain.task_ref
                or context.submission_request_ref != chain.submission_request_ref
                or context.run_ref != chain.run_ref
            ):
                raise ValueError("run handle canonical context and chain do not match")
        return self


def resolve_parser_execution_context(
    *,
    task_id: str,
    run_handle: RunHandle | None = None,
    canonical_execution_context: CanonicalExecutionContext | None = None,
) -> CanonicalExecutionContext | None:
    """Resolve parser identity while preserving fixture-replay compatibility."""

    if not task_id.strip():
        raise ValueError("parser execution chain mismatch: task_id is required")

    def _validate_context(context: CanonicalExecutionContext) -> None:
        if context.run_ref is None or context.task_ref.ref_id != task_id:
            raise ValueError("parser execution chain mismatch")

    resolved = canonical_execution_context
    if resolved is not None:
        _validate_context(resolved)
    if run_handle is None:
        return resolved
    if run_handle.task_id != task_id:
        raise ValueError("parser execution chain mismatch")
    handle_context = run_handle.canonical_execution_context
    chain = run_handle.canonical_execution_chain
    if handle_context is None and chain is None:
        raise ValueError("parser execution chain mismatch")
    if handle_context is None and chain is not None:
        handle_context = CanonicalExecutionContext.issue(
            research_decision_package_ref=chain.research_decision_package_ref,
            task_graph_ref=chain.task_graph_ref,
            task_ref=chain.task_ref,
            submission_request_ref=chain.submission_request_ref,
            run_ref=chain.run_ref,
        )
    assert handle_context is not None
    _validate_context(handle_context)
    if chain is not None and (
        chain.research_decision_package_ref != handle_context.research_decision_package_ref
        or chain.task_graph_ref != handle_context.task_graph_ref
        or chain.task_ref != handle_context.task_ref
        or chain.submission_request_ref != handle_context.submission_request_ref
        or chain.run_ref != handle_context.run_ref
    ):
        raise ValueError("parser execution chain mismatch")
    if resolved is not None and resolved != handle_context:
        raise ValueError("parser execution chain mismatch")
    return handle_context


def bind_parser_execution_chain(
    *,
    task_id: str,
    parser_receipt: ParserReceipt | None,
    qualification_result: QualificationResult | None = None,
    run_handle: RunHandle | None = None,
    canonical_execution_context: CanonicalExecutionContext | None = None,
) -> CanonicalExecutionChain | None:
    """Append parser and optional qualification refs to the execution identity.

    Fixture replay without a canonical context remains supported. When identity
    is available, all stage refs are validated against the same task, run and
    context before a new immutable chain is returned.
    """
    if not task_id.strip():
        raise ValueError("parser execution chain mismatch")
    if parser_receipt is None and qualification_result is not None:
        raise ValueError("qualification result requires a parser receipt")
    if parser_receipt is not None and parser_receipt.task_ref.ref_id != task_id:
        raise ValueError("parser execution chain mismatch")

    resolved = resolve_parser_execution_context(
        task_id=task_id,
        run_handle=run_handle,
        canonical_execution_context=(
            canonical_execution_context
            or (parser_receipt.canonical_execution_context if parser_receipt is not None else None)
        ),
    )
    if parser_receipt is not None and parser_receipt.canonical_execution_context != resolved:
        raise ValueError(
            "parser receipt canonical execution context does not match resolved context"
        )

    if (
        qualification_result is not None
        and parser_receipt is not None
        and (
            qualification_result.task_ref != parser_receipt.task_ref
            or qualification_result.parser_receipt_ref != parser_receipt.ref()
            or qualification_result.engine != parser_receipt.engine
            or qualification_result.canonical_execution_context
            != parser_receipt.canonical_execution_context
        )
    ):
        raise ValueError("qualification result does not match parser receipt")

    chain = None
    if run_handle is not None:
        chain = run_handle.canonical_execution_chain
        if chain is None:
            if resolved is None or resolved.run_ref is None:
                raise ValueError("parser execution chain mismatch")
            chain = resolved.bind_run(resolved.run_ref)
    elif resolved is not None:
        if resolved.run_ref is None:
            raise ValueError("parser execution chain mismatch")
        chain = resolved.bind_run(resolved.run_ref)

    if chain is None:
        return None

    if parser_receipt is None:
        return chain

    chain = chain.bind_parser_receipt(parser_receipt)
    if qualification_result is not None:
        chain = chain.bind_qualification_result(qualification_result)
    return chain


class RunObservation(BaseModel):
    run_id: str
    status: RunStatus | str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    message: str = ""


class ArtifactReceipt(BaseModel):
    artifact_id: str
    uri: str
    sha256: str
    byte_size: int
    media_type: str
    role: ArtifactRole | str
    producer_ref: str | None = None
    producing_run_id: str | None = None


class ArtifactBundle(BaseModel):
    run_id: str
    artifacts: list[ArtifactReceipt] = Field(default_factory=list)


class ExecutionPackage(BaseModel):
    execution_package_id: str = Field(min_length=1)
    mission_ref: DomainRef
    task_graph_ref: DomainRef
    node_ref: DomainRef
    capability_ref: DomainRef
    engine_or_provider_ref: DomainRef
    authorization_ticket_ref: DomainRef
    materialized_input_refs: list[DomainRef] = Field(min_length=1)
    runner_profile_ref: str = Field(min_length=1)
    command_or_submission_descriptor: str = Field(min_length=1)
    expected_artifact_roles: list[ArtifactRole | str] = Field(min_length=1)
    collect_policy: str = Field(min_length=1)
    failure_policy: str = Field(min_length=1)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.execution_package_id, ref_type="execution_package")


class CollectionPackage(BaseModel):
    collection_package_id: str = Field(min_length=1)
    execution_attempt_ref: DomainRef
    source_locations: list[str] = Field(min_length=1)
    artifact_role_plan: dict[str, ArtifactRole | str] = Field(min_length=1)
    sensitive_scan_required: bool
    max_transfer_bytes: int = Field(ge=0)
    expected_required_files: list[str] = Field(min_length=1)
    missing_file_policy: str = Field(min_length=1)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.collection_package_id, ref_type="collection_package")


class RunnerQueueState(StrEnum):
    PREPARED = "prepared"
    SUBMITTED = "submitted"
    QUEUED = "queued"
    RUNNING = "running"
    OBSERVED = "observed"
    COLLECTING = "collecting"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"


class RunnerFailureKind(StrEnum):
    AUTHORIZATION_EXPIRED = "authorization_expired"
    AUTHORIZATION_DENIED = "authorization_denied"
    SUBMISSION_REJECTED = "submission_rejected"
    RUNNER_UNAVAILABLE = "runner_unavailable"
    SCHEDULER_UNREACHABLE = "scheduler_unreachable"
    TIMEOUT = "timeout"
    COLLECTION_FAILED = "collection_failed"
    CANCELLATION_FAILED = "cancellation_failed"
    UNKNOWN = "unknown"


class RunnerFailure(BaseModel):
    failure_id: str = Field(min_length=1)
    kind: RunnerFailureKind
    message: str = Field(min_length=1)
    retryable: bool
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    details: dict[str, Any] = Field(default_factory=dict)


class RunnerQueueStatus(BaseModel):
    run_id: str = Field(min_length=1)
    state: RunnerQueueState
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    queue_position: int | None = Field(default=None, ge=0)
    scheduler_state: str | None = None
    failure: RunnerFailure | None = None
    authorization_receipt_ref: DomainRef | None = None

    @property
    def is_terminal(self) -> bool:
        return self.state in {
            RunnerQueueState.COMPLETED,
            RunnerQueueState.FAILED,
            RunnerQueueState.CANCELLED,
        }

    @property
    def is_scientific_result(self) -> bool:
        return False


class RunnerSubmitRequest(BaseModel):
    request_id: str = Field(min_length=1)
    execution_package: ExecutionPackage
    input_bundle: MaterializedInputBundle
    authorization: ComputeAuthorization
    runner_profile_id: str = Field(min_length=1)
    remote_execution_binding: RemoteExecutionBindingV1 | None = None
    canonical_execution_context: CanonicalExecutionContext | None = None
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @model_validator(mode="after")
    def validate_runner_profile(self) -> RunnerSubmitRequest:
        if self.runner_profile_id != self.execution_package.runner_profile_ref:
            raise ValueError("runner_profile_id must match execution_package.runner_profile_ref")
        context = self.canonical_execution_context
        if context is not None:
            if context.run_ref is not None:
                raise ValueError("runner submission context cannot already contain a run_ref")
            if context.task_ref.ref_id != self.input_bundle.task_id:
                raise ValueError("canonical execution context task must match input bundle")
            if context.submission_request_ref.ref_id != self.request_id:
                raise ValueError("canonical execution context submission must match request")
            if context.task_graph_ref.ref_id != self.execution_package.task_graph_ref.ref_id:
                raise ValueError("canonical execution context graph must match execution package")
        binding = self.remote_execution_binding
        if binding is not None:
            if binding.runner_profile_ref != self.runner_profile_id:
                raise ValueError("remote execution binding runner profile mismatch")
            if binding.authorization_ref != self.authorization.authorization_id:
                raise ValueError("remote execution binding authorization mismatch")
            if binding.staged_ref not in self.execution_package.materialized_input_refs:
                raise ValueError("remote execution binding staged ref mismatch")
        return self


def _canonical_payload_sha256(payload: object) -> str:
    return sha256(
        json.dumps(
            payload,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=True,
        ).encode("utf-8")
    ).hexdigest()


class RunnerSubmitResult(BaseModel):
    request_id: str = Field(min_length=1)
    queue_status: RunnerQueueStatus
    run_handle: RunHandle | None = None
    failure: RunnerFailure | None = None
    authorization_receipt_ref: DomainRef | None = None
    canonical_execution_context: CanonicalExecutionContext | None = None
    canonical_execution_chain: CanonicalExecutionChain | None = None

    @model_validator(mode="after")
    def validate_run_identity(self) -> RunnerSubmitResult:
        if self.run_handle is not None and self.queue_status.run_id != self.run_handle.run_id:
            raise ValueError("queue_status.run_id must match run_handle.run_id")
        context = self.canonical_execution_context
        chain = self.canonical_execution_chain
        if context is not None:
            if context.submission_request_ref.ref_id != self.request_id:
                raise ValueError("runner submit result context submission must match request_id")
            if context.run_ref is None:
                raise ValueError("runner submit result context must bind a run_ref")
            if context.run_ref.ref_id != self.queue_status.run_id:
                raise ValueError("runner submit result context run must match queue_status.run_id")
        if chain is not None:
            if chain.submission_request_ref.ref_id != self.request_id:
                raise ValueError("runner submit result chain submission must match request_id")
            if chain.run_ref.ref_id != self.queue_status.run_id:
                raise ValueError("runner submit result chain run must match queue_status.run_id")
            if context is not None and (
                context.research_decision_package_ref != chain.research_decision_package_ref
                or context.task_graph_ref != chain.task_graph_ref
                or context.task_ref != chain.task_ref
                or context.submission_request_ref != chain.submission_request_ref
                or context.run_ref != chain.run_ref
            ):
                raise ValueError("runner submit result context and chain do not match")
            if self.run_handle is not None and (self.run_handle.canonical_execution_chain != chain):
                raise ValueError("runner submit result chain must match run_handle")
        return self


class RunnerPollRequest(BaseModel):
    run_handle: RunHandle
    authorization: ComputeAuthorization
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RunnerLogStreamKind(StrEnum):
    STDOUT = "stdout"
    STDERR = "stderr"
    COMBINED = "combined"


class RunnerLogStreamRequest(BaseModel):
    run_handle: RunHandle
    authorization: ComputeAuthorization
    stream: RunnerLogStreamKind
    cursor: str | None = None
    max_bytes: int = Field(default=65536, ge=1)


class RunnerLogChunk(BaseModel):
    run_id: str = Field(min_length=1)
    stream: RunnerLogStreamKind
    content: str
    cursor: str | None = None
    end_of_stream: bool = False
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    authorization_receipt_ref: DomainRef | None = None


class RunnerArtifactCollectionRequest(BaseModel):
    request_id: str = Field(min_length=1)
    run_handle: RunHandle
    authorization: ComputeAuthorization
    collection_package: CollectionPackage

    @model_validator(mode="after")
    def validate_execution_attempt_ref(self) -> RunnerArtifactCollectionRequest:
        if self.collection_package.execution_attempt_ref.ref_id != self.run_handle.run_id:
            raise ValueError("collection_package must reference the requested run_handle")
        return self


class RunnerArtifactCollectionResult(BaseModel):
    request_id: str = Field(min_length=1)
    artifact_bundle: ArtifactBundle
    queue_status: RunnerQueueStatus
    failure: RunnerFailure | None = None
    authorization_receipt_ref: DomainRef | None = None

    @model_validator(mode="after")
    def validate_artifact_run_identity(self) -> RunnerArtifactCollectionResult:
        if self.artifact_bundle.run_id != self.queue_status.run_id:
            raise ValueError("artifact_bundle.run_id must match queue_status.run_id")
        return self


class RunnerCancelRequest(BaseModel):
    request_id: str = Field(min_length=1)
    run_handle: RunHandle
    authorization: ComputeAuthorization
    reason: str = Field(min_length=1)
    requested_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


class RunnerCancelResult(BaseModel):
    request_id: str = Field(min_length=1)
    run_handle: RunHandle
    queue_status: RunnerQueueStatus
    cancellation_accepted: bool
    failure: RunnerFailure | None = None
    authorization_receipt_ref: DomainRef | None = None

    @model_validator(mode="after")
    def validate_cancel_run_identity(self) -> RunnerCancelResult:
        if self.queue_status.run_id != self.run_handle.run_id:
            raise ValueError("queue_status.run_id must match run_handle.run_id")
        return self


class EvidencePackage(BaseModel):
    evidence_package_id: str = Field(min_length=1)
    artifact_refs: list[DomainRef] = Field(min_length=1)
    parsed_result_refs: list[DomainRef] = Field(default_factory=list)
    analysis_result_refs: list[DomainRef] = Field(default_factory=list)
    gate_refs: list[DomainRef] = Field(default_factory=list)
    reference_state_ref: DomainRef | None = None
    source_quality_refs: list[DomainRef] = Field(default_factory=list)
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def enforce_claim_eligibility_ceiling(self) -> EvidencePackage:
        ceiling = EVIDENCE_LEVEL_CEILING[self.evidence_level]
        if ELIGIBILITY_RANK[self.claim_eligibility_ceiling] > ELIGIBILITY_RANK[ceiling]:
            raise ValueError(
                f"{self.evidence_level} evidence cannot support "
                f"{self.claim_eligibility_ceiling} claims"
            )
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.evidence_package_id, ref_type="evidence_package")


class ResultPackage(BaseModel):
    result_package_id: str = Field(min_length=1)
    result_state: str = Field(min_length=1)
    evidence_refs: list[DomainRef] = Field(min_length=1)
    claim_refs: list[DomainRef] = Field(default_factory=list)
    limitations: list[str] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_result_references(self) -> ResultPackage:
        if any(
            ref.ref_type not in {"evidence_package", "evidence_record"}
            for ref in self.evidence_refs
        ):
            raise ValueError("result package evidence refs must reference evidence")
        if any(ref.ref_type != "claim" for ref in self.claim_refs):
            raise ValueError("result package claim refs must reference claims")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.result_package_id, ref_type="result_package")


class ReportPackage(BaseModel):
    report_package_id: str = Field(min_length=1)
    mission_ref: DomainRef
    report_level: ReportLevel
    evidence_package_refs: list[DomainRef] = Field(min_length=1)
    claim_refs: list[DomainRef] = Field(default_factory=list)
    qualification_summary: str = Field(min_length=1)
    blocked_reasons: list[str] = Field(default_factory=list)
    next_actions: list[str] = Field(default_factory=list)
    optional_participant_status: dict[str, str] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.report_package_id, ref_type="report_package")


class HandoffPackage(BaseModel):
    handoff_package_id: str = Field(min_length=1)
    handoff_kind: HandoffKind
    source_object_ref: DomainRef
    target_context_ref: DomainRef
    state_snapshot_ref: DomainRef
    artifact_refs: list[DomainRef] = Field(default_factory=list)
    evidence_refs: list[DomainRef] = Field(default_factory=list)
    limitations: list[str] = Field(min_length=1)
    required_next_actions: list[str] = Field(min_length=1)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.handoff_package_id, ref_type="handoff_package")


class ReviewPackage(BaseModel):
    review_package_id: str = Field(min_length=1)
    review_kind: ReviewKind
    subject_ref: DomainRef
    evidence_refs: list[DomainRef] = Field(min_length=1)
    gate_refs: list[DomainRef] = Field(default_factory=list)
    reference_state_ref: DomainRef | None = None
    open_questions: list[str] = Field(default_factory=list)
    allowed_decisions: list[str] = Field(min_length=1)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.review_package_id, ref_type="review_package")


class NegativeResultPackage(BaseModel):
    negative_result_package_id: str = Field(min_length=1)
    trigger_ref: DomainRef
    negative_result_kind: NegativeResultKind
    artifact_refs: list[DomainRef] = Field(default_factory=list)
    failure_refs: list[DomainRef] = Field(default_factory=list)
    recovery_proposal_refs: list[DomainRef] = Field(default_factory=list)
    what_is_still_usable: list[str] = Field(default_factory=list)
    what_is_forbidden_to_claim: list[str] = Field(min_length=1)

    def ref(self) -> DomainRef:
        return DomainRef(
            ref_id=self.negative_result_package_id,
            ref_type="negative_result_package",
        )


class SchemaCompatibility(StrEnum):
    CURRENT = "current"
    COMPATIBLE = "compatible"
    MIGRATION_REQUIRED = "migration_required"
    UNSUPPORTED = "unsupported"


class SchemaVersionRegistration(BaseModel):
    schema_id: str = Field(min_length=1)
    model_name: str = Field(min_length=1)
    current_version: str = Field(min_length=1)
    supported_versions: tuple[str, ...] = Field(min_length=1)
    compatibility: dict[str, SchemaCompatibility] = Field(default_factory=dict)
    migration_placeholders: dict[str, str] = Field(default_factory=dict)
    notes: str = ""

    @model_validator(mode="after")
    def require_current_version_metadata(self) -> SchemaVersionRegistration:
        if self.current_version not in self.supported_versions:
            raise ValueError("current_version must be listed in supported_versions")
        missing_compatibility = [
            version for version in self.supported_versions if version not in self.compatibility
        ]
        if missing_compatibility:
            raise ValueError("supported_versions require compatibility metadata")
        if self.compatibility[self.current_version] != SchemaCompatibility.CURRENT:
            raise ValueError("current_version compatibility must be current")
        return self


def _shared_dto_schema(model_name: str) -> SchemaVersionRegistration:
    schema_id = f"chem_compute_core.contracts.{model_name}"
    return SchemaVersionRegistration(
        schema_id=schema_id,
        model_name=model_name,
        current_version="v1",
        supported_versions=("v1",),
        compatibility={"v1": SchemaCompatibility.CURRENT},
        migration_placeholders={
            "v0": f"Reserved placeholder for future {model_name} v0 to v1 migration.",
        },
        notes=(
            "Initial Chem Compute shared DTO schema. Unknown versions are rejected "
            "until an explicit migration is implemented."
        ),
    )


_SCHEMA_VERSION_REGISTRY: dict[str, SchemaVersionRegistration] = {
    registration.schema_id: registration
    for registration in (
        _shared_dto_schema("ExecutionPackage"),
        _shared_dto_schema("CollectionPackage"),
        _shared_dto_schema("EvidencePackage"),
        _shared_dto_schema("ResultPackage"),
        _shared_dto_schema("ReportPackage"),
        _shared_dto_schema("HandoffPackage"),
        _shared_dto_schema("ReviewPackage"),
        _shared_dto_schema("NegativeResultPackage"),
    )
}


def registered_schema_versions() -> dict[str, SchemaVersionRegistration]:
    return {
        schema_id: registration.model_copy(deep=True)
        for schema_id, registration in _SCHEMA_VERSION_REGISTRY.items()
    }


def validate_registered_schema_version(
    schema_id: str,
    version: str,
) -> SchemaVersionRegistration:
    registration = _SCHEMA_VERSION_REGISTRY.get(schema_id)
    if registration is None:
        raise ValueError(f"unknown schema id: {schema_id}")
    if version not in registration.supported_versions:
        raise ValueError(f"unsupported schema version for {schema_id}: {version}")
    return registration.model_copy(deep=True)


PROJECTION_SAFE_PAYLOAD_SCHEMA_VERSION = "chem_compute_core.projection_safe_payload.v1"


def projection_safe_dump(
    model: BaseModel,
    *,
    schema_id: str,
    schema_version: str = "v1",
    hidden_fields: set[str] | None = None,
) -> dict[str, Any]:
    registration = validate_registered_schema_version(schema_id, schema_version)
    if model.__class__.__name__ != registration.model_name:
        raise ValueError(
            "projection model does not match schema id: "
            f"{model.__class__.__name__} != {registration.model_name}"
        )
    payload = model.model_dump(mode="json", exclude=hidden_fields or set())
    return {
        "schema_version": PROJECTION_SAFE_PAYLOAD_SCHEMA_VERSION,
        "contract_schema_id": registration.schema_id,
        "contract_schema_version": registration.current_version,
        "payload": payload,
    }


class ParsedResult(BaseModel):
    task_id: str
    parser_id: str
    data: dict[str, Any]
    artifact_refs: list[str] = Field(default_factory=list)


class ParserReceipt(BaseModel):
    """Evidence-bounded receipt for one parsed result."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    receipt_id: str = Field(min_length=1)
    engine: EngineFamily
    task_ref: DomainRef
    canonical_execution_context: CanonicalExecutionContext | None = None
    parsed_result_ref: DomainRef
    artifact_refs: tuple[DomainRef, ...] = Field(min_length=1)
    evidence_ref: DomainRef
    gate_ref: DomainRef
    provenance_ref: DomainRef
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility
    status: GateStatus
    limitations: tuple[str, ...] = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        engine: EngineFamily,
        task_ref: DomainRef,
        canonical_execution_context: CanonicalExecutionContext | None = None,
        parsed_result_ref: DomainRef,
        artifact_refs: list[DomainRef] | tuple[DomainRef, ...],
        evidence_ref: DomainRef,
        gate_ref: DomainRef,
        provenance_ref: DomainRef,
        evidence_level: EvidenceLevel,
        claim_eligibility_ceiling: ClaimEligibility,
        status: GateStatus,
        limitations: list[str] | tuple[str, ...],
    ) -> ParserReceipt:
        payload: dict[str, Any] = {
            "engine": engine,
            "task_ref": task_ref.model_dump(mode="json"),
            "canonical_execution_context": (
                None
                if canonical_execution_context is None
                else canonical_execution_context.model_dump(mode="json")
            ),
            "parsed_result_ref": parsed_result_ref.model_dump(mode="json"),
            "artifact_refs": [item.model_dump(mode="json") for item in artifact_refs],
            "evidence_ref": evidence_ref.model_dump(mode="json"),
            "gate_ref": gate_ref.model_dump(mode="json"),
            "provenance_ref": provenance_ref.model_dump(mode="json"),
            "evidence_level": evidence_level,
            "claim_eligibility_ceiling": claim_eligibility_ceiling,
            "status": status,
            "limitations": list(limitations),
        }
        return cls(receipt_id="parser-receipt." + _canonical_payload_sha256(payload), **payload)

    @model_validator(mode="after")
    def validate_receipt(self) -> ParserReceipt:
        if self.task_ref.ref_type not in {"calculation_task", "task", "domain_task_plan"}:
            raise ValueError("parser receipt task_ref must refer to a calculation task")
        if self.canonical_execution_context is not None:
            if self.canonical_execution_context.run_ref is None:
                raise ValueError("parser receipt canonical context must bind a run_ref")
            if self.canonical_execution_context.task_ref != self.task_ref:
                raise ValueError("parser receipt task must match canonical execution context")
        if self.parsed_result_ref.ref_type != "parsed_result":
            raise ValueError("parser receipt parsed_result_ref must refer to a parsed result")
        if any(ref.ref_type != "artifact" for ref in self.artifact_refs):
            raise ValueError("parser receipt artifact refs must refer to artifacts")
        if self.evidence_ref.ref_type not in {"evidence_record", "evidence_package"}:
            raise ValueError("parser receipt evidence_ref must refer to evidence")
        if self.gate_ref.ref_type != "gate_result":
            raise ValueError("parser receipt gate_ref must refer to a gate result")
        if self.provenance_ref.ref_type != "provenance_event":
            raise ValueError("parser receipt provenance_ref must refer to a provenance event")
        evidence_ceiling = EVIDENCE_LEVEL_CEILING[self.evidence_level]
        if ELIGIBILITY_RANK[self.claim_eligibility_ceiling] > ELIGIBILITY_RANK[evidence_ceiling]:
            raise ValueError("parser receipt claim ceiling exceeds evidence level")
        payload = self.model_dump(mode="json", exclude={"receipt_id"})
        expected_id = "parser-receipt." + _canonical_payload_sha256(payload)
        if self.receipt_id != expected_id:
            raise ValueError("parser receipt id mismatch")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.receipt_id, ref_type="parser_receipt")

    @classmethod
    def from_parsed_result(
        cls,
        *,
        engine: EngineFamily,
        parsed_result: ParsedResult,
        canonical_execution_context: CanonicalExecutionContext | None = None,
        artifact_refs: list[DomainRef] | tuple[DomainRef, ...],
        source_artifacts: list[ArtifactReceipt] | tuple[ArtifactReceipt, ...] | None = None,
        evidence_ref: DomainRef,
        gate_ref: DomainRef,
        provenance_ref: DomainRef,
        evidence_level: EvidenceLevel,
        claim_eligibility_ceiling: ClaimEligibility,
        status: GateStatus,
        limitations: list[str] | tuple[str, ...],
    ) -> ParserReceipt:
        result_payload = parsed_result.model_dump(mode="json")
        if source_artifacts is not None:
            if not isinstance(source_artifacts, (list, tuple)):
                raise ValueError("parser source artifacts must be receipt sequences")
            source_facts: list[dict[str, Any]] = []
            for artifact in source_artifacts:
                if (
                    not isinstance(artifact, ArtifactReceipt)
                    or not isinstance(artifact.artifact_id, str)
                    or not artifact.artifact_id.strip()
                ):
                    raise ValueError("parser source artifacts require valid receipt IDs")
                if (
                    not isinstance(artifact.sha256, str)
                    or len(artifact.sha256) != 64
                    or any(
                        character not in "0123456789abcdefABCDEF" for character in artifact.sha256
                    )
                ):
                    raise ValueError("parser source artifact SHA-256 must be 64 hexadecimal digits")
                if type(artifact.byte_size) is not int or artifact.byte_size < 0:
                    raise ValueError(
                        "parser source artifact byte size must be a nonnegative integer"
                    )
                source_facts.append(
                    {
                        "artifact_id": artifact.artifact_id,
                        "sha256": artifact.sha256.lower(),
                        "byte_size": artifact.byte_size,
                    }
                )
            source_ids = [fact["artifact_id"] for fact in source_facts]
            if not source_ids or len(source_ids) != len(set(source_ids)):
                raise ValueError("parser source artifact IDs must be nonempty and unique")
            if any(
                not isinstance(ref, DomainRef)
                or ref.ref_type != "artifact"
                or not isinstance(ref.ref_id, str)
                for ref in artifact_refs
            ) or any(not isinstance(ref, str) for ref in parsed_result.artifact_refs):
                raise ValueError("parser source artifact references must identify artifacts")
            if sorted(ref.ref_id for ref in artifact_refs) != sorted(source_ids) or sorted(
                parsed_result.artifact_refs
            ) != sorted(source_ids):
                raise ValueError(
                    "parser source artifact IDs must match both artifact reference lists"
                )
            result_payload["source_artifacts"] = sorted(
                source_facts, key=lambda fact: fact["artifact_id"]
            )
        task_ref = DomainRef(ref_id=parsed_result.task_id, ref_type="calculation_task")
        if canonical_execution_context is not None:
            if canonical_execution_context.task_ref.ref_id != parsed_result.task_id:
                raise ValueError("parser receipt task must match canonical execution context")
            task_ref = canonical_execution_context.task_ref
        return cls.issue(
            engine=engine,
            task_ref=task_ref,
            canonical_execution_context=canonical_execution_context,
            parsed_result_ref=DomainRef(
                ref_id="parsed-result." + _canonical_payload_sha256(result_payload),
                ref_type="parsed_result",
            ),
            artifact_refs=artifact_refs,
            evidence_ref=evidence_ref,
            gate_ref=gate_ref,
            provenance_ref=provenance_ref,
            evidence_level=evidence_level,
            claim_eligibility_ceiling=claim_eligibility_ceiling,
            status=status,
            limitations=limitations,
        )


class QualificationResult(BaseModel):
    """Evidence-bounded qualification result that cannot bypass parsing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    result_id: str = Field(min_length=1)
    engine: EngineFamily
    task_ref: DomainRef
    canonical_execution_context: CanonicalExecutionContext | None = None
    parser_receipt_ref: DomainRef
    qualification_gate_refs: tuple[DomainRef, ...] = Field(min_length=1)
    evidence_ref: DomainRef
    evidence_level: EvidenceLevel
    claim_eligibility_ceiling: ClaimEligibility
    status: GateStatus
    scientific_claims_permitted: Literal[False] = False
    limitations: tuple[str, ...] = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        parser_receipt: ParserReceipt,
        qualification_gate_refs: list[DomainRef] | tuple[DomainRef, ...],
        evidence_ref: DomainRef,
        evidence_level: EvidenceLevel,
        claim_eligibility_ceiling: ClaimEligibility,
        status: GateStatus,
        limitations: list[str] | tuple[str, ...],
    ) -> QualificationResult:
        if evidence_level != parser_receipt.evidence_level:
            raise ValueError("qualification evidence level must match parser receipt")
        if (
            ELIGIBILITY_RANK[claim_eligibility_ceiling]
            > ELIGIBILITY_RANK[parser_receipt.claim_eligibility_ceiling]
        ):
            raise ValueError("qualification claim ceiling exceeds parser receipt ceiling")
        payload: dict[str, Any] = {
            "engine": parser_receipt.engine,
            "task_ref": parser_receipt.task_ref.model_dump(mode="json"),
            "canonical_execution_context": (
                None
                if parser_receipt.canonical_execution_context is None
                else parser_receipt.canonical_execution_context.model_dump(mode="json")
            ),
            "parser_receipt_ref": parser_receipt.ref().model_dump(mode="json"),
            "qualification_gate_refs": [
                item.model_dump(mode="json") for item in qualification_gate_refs
            ],
            "evidence_ref": evidence_ref.model_dump(mode="json"),
            "evidence_level": evidence_level,
            "claim_eligibility_ceiling": claim_eligibility_ceiling,
            "status": status,
            "scientific_claims_permitted": False,
            "limitations": list(limitations),
        }
        return cls(
            result_id="qualification-result." + _canonical_payload_sha256(payload), **payload
        )

    @model_validator(mode="after")
    def validate_result(self) -> QualificationResult:
        if self.task_ref.ref_type not in {"calculation_task", "task", "domain_task_plan"}:
            raise ValueError("qualification task_ref must refer to a calculation task")
        if self.canonical_execution_context is not None:
            if self.canonical_execution_context.run_ref is None:
                raise ValueError("qualification canonical context must bind a run_ref")
            if self.canonical_execution_context.task_ref != self.task_ref:
                raise ValueError("qualification task must match canonical execution context")
        if self.parser_receipt_ref.ref_type != "parser_receipt":
            raise ValueError("qualification parser_receipt_ref must refer to a parser receipt")
        if any(ref.ref_type != "gate_result" for ref in self.qualification_gate_refs):
            raise ValueError("qualification gate refs must refer to gate results")
        if self.evidence_ref.ref_type not in {"evidence_record", "evidence_package"}:
            raise ValueError("qualification evidence_ref must refer to evidence")
        evidence_ceiling = EVIDENCE_LEVEL_CEILING[self.evidence_level]
        if ELIGIBILITY_RANK[self.claim_eligibility_ceiling] > ELIGIBILITY_RANK[evidence_ceiling]:
            raise ValueError("qualification claim ceiling exceeds evidence level")
        payload = self.model_dump(mode="json", exclude={"result_id"})
        expected_id = "qualification-result." + _canonical_payload_sha256(payload)
        if self.result_id != expected_id:
            raise ValueError("qualification result id mismatch")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.result_id, ref_type="qualification_result")


class AnalysisResult(BaseModel):
    task_id: str
    analyzer_id: str
    summary: dict[str, Any]
    gate_results: list[GateResult] = Field(default_factory=list)


class FailureRecord(BaseModel):
    run_id: str
    failure_type: str
    message: str
    evidence_refs: list[str] = Field(default_factory=list)
    parent_task_id: str | None = None
    attempt_id: str | None = None
    snapshot_id: str | None = None
    snapshot_sha256: str | None = None
    admitted_scopes: tuple[str, ...] = ()
    max_attempts: int | None = Field(default=None, ge=0)
    attempts_used: int = Field(default=0, ge=0)
    correction_budget: int = Field(default=0, ge=0)
    corrections_used: int = Field(default=0, ge=0)


class RecoveryPlan(BaseModel):
    recoverable: bool
    strategy: str
    actions: list[str] = Field(default_factory=list)
    gate_result: GateResult | None = None
    proposal_receipt: RecoveryProposalReceipt | None = None


class WorkflowNode(BaseModel):
    node_id: str
    task_ref: DomainRef
    depends_on: list[str] = Field(default_factory=list)


class WorkflowEdge(BaseModel):
    source_node_id: str
    target_node_id: str
    relation: str = "depends_on"


class WorkflowGraph(BaseModel):
    graph_id: str
    nodes: list[WorkflowNode] = Field(min_length=1)
    edges: list[WorkflowEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_edges_reference_known_nodes(self) -> WorkflowGraph:
        node_ids = {node.node_id for node in self.nodes}
        for edge in self.edges:
            if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
                raise ValueError("workflow edges must reference known node ids")
        return self


class ProvenanceEvent(BaseModel):
    event_id: str
    kind: ProvenanceEventKind
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    task_ref: DomainRef | None = None
    run_ref: DomainRef | None = None
    authorization_ref: DomainRef | None = None
    artifact_refs: list[DomainRef] = Field(default_factory=list)
    gate_refs: list[DomainRef] = Field(default_factory=list)
    parent_event_refs: list[DomainRef] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DiffRecord(BaseModel):
    diff_id: str
    summary: str = Field(min_length=1)
    changed_files: list[str] = Field(min_length=1)
    base_ref: DomainRef | None = None
    target_ref: DomainRef | None = None
    patch_artifact_ref: DomainRef | None = None

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.diff_id, ref_type="diff_record")


class RollbackPlan(BaseModel):
    rollback_id: str
    steps: list[str] = Field(min_length=1)
    stop_conditions: list[str] = Field(min_length=1)
    owner: str | None = None

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.rollback_id, ref_type="rollback_plan")


class CapabilityPromotion(BaseModel):
    promotion_id: str
    capability_id: str
    from_level: CapabilityPromotionLevel
    to_level: CapabilityPromotionLevel
    required_validation_level: ValidationLevel
    evidence_refs: list[DomainRef] = Field(min_length=1)
    rollback_plan_ref: DomainRef
    rationale: str = ""

    @model_validator(mode="after")
    def enforce_promotion_direction_and_validation(self) -> CapabilityPromotion:
        if CAPABILITY_PROMOTION_RANK[self.to_level] <= CAPABILITY_PROMOTION_RANK[self.from_level]:
            raise ValueError("capability promotion must move to a higher level")
        if (
            self.to_level
            in {CapabilityPromotionLevel.INTERNAL, CapabilityPromotionLevel.PRODUCTION}
            and VALIDATION_LEVEL_RANK[self.required_validation_level]
            < VALIDATION_LEVEL_RANK[ValidationLevel.FIXTURE_REPLAY]
        ):
            raise ValueError("internal or production promotion requires fixture replay or stronger")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.promotion_id, ref_type="capability_promotion")


class RepairAttempt(BaseModel):
    repair_id: str
    status: RepairAttemptStatus
    scope: str
    diff: DiffRecord | None = None
    rollback_plan: RollbackPlan | None = None
    post_repair_validation_level: ValidationLevel = ValidationLevel.NONE
    validation_commands: list[str] = Field(default_factory=list)
    validation_evidence_refs: list[DomainRef] = Field(default_factory=list)
    promotion: CapabilityPromotion | None = None
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    metadata: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def enforce_verified_repair_evidence(self) -> RepairAttempt:
        if self.status == RepairAttemptStatus.VERIFIED:
            if self.diff is None:
                raise ValueError("verified repair attempts require a diff record")
            if self.rollback_plan is None:
                raise ValueError("verified repair attempts require a rollback plan")
            if self.post_repair_validation_level == ValidationLevel.NONE:
                raise ValueError("verified repair attempts require post-repair validation")
            if not self.validation_commands:
                raise ValueError("verified repair attempts require validation commands")
            if not self.validation_evidence_refs:
                raise ValueError("verified repair attempts require validation evidence refs")

        if self.promotion is not None:
            if self.rollback_plan is None:
                raise ValueError("capability promotion requires a rollback plan")
            if (
                VALIDATION_LEVEL_RANK[self.post_repair_validation_level]
                < VALIDATION_LEVEL_RANK[self.promotion.required_validation_level]
            ):
                raise ValueError("repair validation level does not satisfy promotion requirement")
        return self

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.repair_id, ref_type="repair_attempt")


@runtime_checkable
class RunnerPort(Protocol):
    profile_id: str

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult: ...

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus: ...

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]: ...

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult: ...

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult: ...


@runtime_checkable
class CalculationEngine(Protocol):
    engine_id: str
    engine_family: EngineFamily

    def probe(self, context: RuntimeContext) -> ProbeResult: ...

    def validate_task(self, task: CalculationTask) -> GateResult: ...

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle: ...

    def submit(
        self,
        request: RunnerSubmitRequest,
        runner: RunnerPort,
    ) -> RunnerSubmitResult: ...

    def observe(self, request: RunnerPollRequest, runner: RunnerPort) -> RunnerQueueStatus: ...

    def collect(
        self,
        request: RunnerArtifactCollectionRequest,
        runner: RunnerPort,
    ) -> RunnerArtifactCollectionResult: ...

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult: ...

    def analyze(self, parsed: ParsedResult) -> AnalysisResult: ...

    def recover(self, failure: FailureRecord) -> RecoveryPlan: ...
