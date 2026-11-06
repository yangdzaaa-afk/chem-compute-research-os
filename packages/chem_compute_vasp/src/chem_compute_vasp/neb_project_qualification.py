from __future__ import annotations

import json
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from importlib.metadata import version as distribution_version
from itertools import pairwise
from math import isfinite
from pathlib import Path, PurePosixPath
from statistics import pstdev
from typing import Literal, Protocol, Self, runtime_checkable

from chem_compute_core.contracts import DomainRef, GateResult
from chem_compute_core.evidence_resolution import canonical_model_sha256
from chem_compute_core.structure_review import (
    StructureReviewOutcome,
    StructureReviewReceipt,
)
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportObservationReceipt,
    TransportOperation,
    TransportPathDomain,
    TransportReceiptStatus,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebBackendAnalysisEvidence,
    VaspNebBarrierQualification,
    VaspNebBarrierQualificationCeiling,
    VaspNebBarrierQualificationProfile,
    VaspNebBarrierQualificationRequest,
    VaspNebInputQualificationEvidence,
    VaspNebStructureReviewQualificationBinding,
    qualify_vasp_neb_barrier,
)
from chem_compute_vasp.neb_observation import (
    VaspNebImageInput,
    VaspNebObservation,
    VaspNebObservationOperation,
    VaspNebObservationRequest,
    VaspNebParserFile,
    parse_vasp_neb_observation,
)
from chem_compute_vasp.neb_structure_review import VaspNebPathEvidence
from chem_compute_vasp.scientific_gates import (
    VaspMethodProfileBinding,
    VaspPathQualityGateInput,
    VaspScientificGateAssessment,
    evaluate_path_quality_gate,
)
from chem_compute_vasp.structure_review_lifecycle import VaspStructureReviewLifecycleState

VASP_NEB_PROJECT_QUALIFICATION_CONTEXT_VERSION = (
    "chem_compute_vasp.neb_project_qualification_context.v1"
)
VASP_NEB_PROJECT_QUALIFICATION_RESULT_VERSION = (
    "chem_compute_vasp.neb_project_qualification_result.v1"
)
_NebParserLogicalName = Literal["POSCAR", "CONTCAR", "OSZICAR", "OUTCAR"]
VASP_NEB_PARSER_FILE_LIMITS: dict[_NebParserLogicalName, int] = {
    "POSCAR": 64 * 1024,
    "CONTCAR": 64 * 1024,
    "OSZICAR": 64 * 1024,
    "OUTCAR": 256 * 1024,
}
_SHA256_PATTERN = r"^[0-9a-f]{64}$"


class _FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class VaspNebQualificationAuthorityBinding(_FrozenModel):
    object_ref: DomainRef
    content_sha256: str = Field(pattern=_SHA256_PATTERN)


class VaspNebExpectedProjectFile(_FrozenModel):
    relative_path: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)
    size_bytes: int = Field(gt=0)

    @field_validator("relative_path")
    @classmethod
    def validate_relative_path(cls, value: str) -> str:
        path = PurePosixPath(value)
        if path.is_absolute() or ".." in path.parts or "\\" in value:
            raise ValueError("NEB expected file path must be project relative")
        if path.as_posix() != value or any(part in {"", "."} for part in path.parts):
            raise ValueError("NEB expected file path must be canonical")
        return value


class _VaspNebQualificationTaskContextPayload(_FrozenModel):
    contract_version: str = VASP_NEB_PROJECT_QUALIFICATION_CONTEXT_VERSION
    task_ref: DomainRef
    research_decision_package: VaspNebQualificationAuthorityBinding
    method_decision: VaspNebQualificationAuthorityBinding
    modeling_decision: VaspNebQualificationAuthorityBinding
    parameter_decision_sets: tuple[VaspNebQualificationAuthorityBinding, ...] = Field(min_length=1)
    task_graph: VaspNebQualificationAuthorityBinding
    structure_review_task_context_ref: DomainRef
    structure_review_candidate_ref: DomainRef
    structure_review_candidate_sha256: str = Field(pattern=_SHA256_PATTERN)
    input_set_ref: DomainRef
    input_set_sha256: str = Field(pattern=_SHA256_PATTERN)
    method_profile: VaspMethodProfileBinding
    qualification_profile: VaspNebBarrierQualificationProfile
    neb_root: str = Field(min_length=1)
    image_ids: tuple[str, ...] = Field(min_length=3, max_length=32)
    expected_files: tuple[VaspNebExpectedProjectFile, ...] = Field(min_length=11)
    input_consistency_gate: GateResult
    parameter_reason_gate: GateResult
    rmsd_limit_angstrom: float = Field(gt=0.0, allow_inf_nan=False)
    spacing_cv_limit: float = Field(gt=0.0, allow_inf_nan=False)
    path_force_limit_ev_per_ang: float = Field(gt=0.0, allow_inf_nan=False)
    maximum_file_count: int = Field(ge=11)
    maximum_total_bytes: int = Field(gt=0)
    evaluated_at: datetime

    @model_validator(mode="after")
    def validate_context(self) -> Self:
        if self.task_ref.ref_type != "calculation_task":
            raise ValueError("NEB qualification task ref type mismatch")
        if self.structure_review_task_context_ref.ref_type != (
            "vasp_structure_review_task_context"
        ):
            raise ValueError("NEB structure-review task context ref type mismatch")
        if self.structure_review_candidate_ref.ref_type != "vasp_input_candidate":
            raise ValueError("NEB structure-review candidate ref type mismatch")
        if self.input_set_ref.ref_type != "materialized_input_bundle":
            raise ValueError("NEB input set ref type mismatch")
        if self.qualification_profile.method_profile != self.method_profile:
            raise ValueError("NEB qualification method profile mismatch")
        root = PurePosixPath(self.neb_root)
        if (
            root.is_absolute()
            or ".." in root.parts
            or "\\" in self.neb_root
            or root.as_posix() != self.neb_root
        ):
            raise ValueError("NEB root must be a canonical project-relative path")
        if any(not image_id.isdigit() for image_id in self.image_ids):
            raise ValueError("NEB image IDs must be numeric")
        numeric_ids = tuple(int(image_id) for image_id in self.image_ids)
        if len(set(numeric_ids)) != len(numeric_ids):
            raise ValueError("NEB image IDs must be numerically unique")
        if numeric_ids != tuple(range(numeric_ids[0], numeric_ids[0] + len(numeric_ids))):
            raise ValueError("NEB image IDs must be ordered and contiguous")
        paths = tuple(item.relative_path for item in self.expected_files)
        if len(set(paths)) != len(paths):
            raise ValueError("NEB expected file paths must be unique")
        required_paths = {"INCAR"}
        for index, image_id in enumerate(self.image_ids):
            required_paths.update(
                {
                    f"{image_id}/POSCAR",
                    f"{image_id}/OSZICAR",
                    f"{image_id}/OUTCAR",
                }
            )
            if index not in {0, len(self.image_ids) - 1}:
                required_paths.add(f"{image_id}/CONTCAR")
        if set(paths) != required_paths:
            raise ValueError("NEB expected files do not match the complete image layout")
        if len(paths) > self.maximum_file_count:
            raise ValueError("NEB expected files exceed the context file limit")
        if sum(item.size_bytes for item in self.expected_files) > self.maximum_total_bytes:
            raise ValueError("NEB expected files exceed the context byte limit")
        refs = [item.object_ref for item in self.parameter_decision_sets]
        if len({(ref.ref_type, ref.ref_id) for ref in refs}) != len(refs):
            raise ValueError("NEB parameter decision bindings must be unique")
        _utc(self.evaluated_at)
        return self


class VaspNebQualificationTaskContext(_VaspNebQualificationTaskContextPayload):
    context_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebQualificationTaskContext:
        payload = _VaspNebQualificationTaskContextPayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            context_id=f"vasp-neb-qualification-context.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebQualificationTaskContextPayload.model_validate(
            self.model_dump(mode="python", exclude={"context_id", "content_sha256"})
        )
        digest = canonical_model_sha256(payload)
        if self.content_sha256 != digest:
            raise ValueError("NEB qualification context hash mismatch")
        if self.context_id != f"vasp-neb-qualification-context.{digest}":
            raise ValueError("NEB qualification context ID mismatch")
        return self


class VaspNebFullArtifactAnalysis(_FrozenModel):
    backend_id: str = Field(min_length=1)
    backend_version: str = Field(min_length=1)
    reaction_coordinates_angstrom: tuple[float, ...] = Field(min_length=3)
    energies_ev: tuple[float, ...] = Field(min_length=3)
    tangent_forces_ev_per_ang: tuple[float, ...] = Field(min_length=3)

    @model_validator(mode="after")
    def validate_analysis(self) -> Self:
        lengths = {
            len(self.reaction_coordinates_angstrom),
            len(self.energies_ev),
            len(self.tangent_forces_ev_per_ang),
        }
        if len(lengths) != 1:
            raise ValueError("NEB full-artifact analysis arrays must align")
        values = (
            *self.reaction_coordinates_angstrom,
            *self.energies_ev,
            *self.tangent_forces_ev_per_ang,
        )
        if not all(isfinite(value) for value in values):
            raise ValueError("NEB full-artifact analysis values must be finite")
        if self.reaction_coordinates_angstrom[0] != 0.0:
            raise ValueError("NEB reaction coordinate must start at zero")
        if any(
            current <= previous
            for previous, current in pairwise(self.reaction_coordinates_angstrom)
        ):
            raise ValueError("NEB reaction coordinate must be strictly increasing")
        return self


class _VaspNebProjectQualificationResultPayload(_FrozenModel):
    contract_version: str = VASP_NEB_PROJECT_QUALIFICATION_RESULT_VERSION
    task_ref: DomainRef
    qualification_context_ref: DomainRef
    qualification_context_sha256: str = Field(pattern=_SHA256_PATTERN)
    status: Literal["internal_review_candidate", "blocked"]
    evaluated_at: datetime
    source_snapshot_id: str | None = None
    artifact_manifest_sha256: str | None = Field(default=None, pattern=_SHA256_PATTERN)
    artifact_refs: tuple[DomainRef, ...] = ()
    evidence_refs: tuple[DomainRef, ...] = ()
    request_ref: DomainRef | None = None
    qualification_ref: DomainRef | None = None
    qualification: VaspNebBarrierQualification | None = None
    blockers: tuple[str, ...] = ()
    full_artifact_readback_verified: bool = False
    scientific_success: Literal[False] = False
    claim_release_performed: Literal[False] = False
    capability_promotion_performed: Literal[False] = False

    @model_validator(mode="after")
    def validate_result(self) -> Self:
        _utc(self.evaluated_at)
        if self.status == "internal_review_candidate":
            if (
                self.qualification is None
                or self.request_ref is None
                or self.qualification_ref is None
                or not self.full_artifact_readback_verified
                or self.blockers
            ):
                raise ValueError("NEB candidate result is missing passing evidence")
            if self.qualification.qualification_ceiling is not (
                VaspNebBarrierQualificationCeiling.INTERNAL_REVIEW_CANDIDATE
            ):
                raise ValueError("NEB project result exceeded or missed its candidate ceiling")
        elif not self.blockers:
            raise ValueError("blocked NEB project result requires blockers")
        return self


class VaspNebProjectQualificationResult(_VaspNebProjectQualificationResultPayload):
    result_id: str = Field(min_length=1)
    content_sha256: str = Field(pattern=_SHA256_PATTERN)

    @classmethod
    def issue(cls, **values: object) -> VaspNebProjectQualificationResult:
        payload = _VaspNebProjectQualificationResultPayload.model_validate(values)
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            result_id=f"vasp-neb-project-qualification.{digest}",
            content_sha256=digest,
        )

    @model_validator(mode="after")
    def validate_identity(self) -> Self:
        payload = _VaspNebProjectQualificationResultPayload.model_validate(
            self.model_dump(mode="python", exclude={"result_id", "content_sha256"})
        )
        digest = canonical_model_sha256(payload)
        if self.content_sha256 != digest:
            raise ValueError("NEB project qualification result hash mismatch")
        if self.result_id != f"vasp-neb-project-qualification.{digest}":
            raise ValueError("NEB project qualification result ID mismatch")
        return self


@runtime_checkable
class VaspNebQualificationAuthority(Protocol):
    def resolve_neb_qualification_context(
        self, task_ref: DomainRef
    ) -> tuple[DomainRef, VaspNebQualificationTaskContext]: ...

    def resolve_current_neb_structure_review(
        self,
        *,
        task_ref: DomainRef,
        structure_review_task_context_ref: DomainRef,
        structure_review_candidate_ref: DomainRef,
        structure_review_candidate_sha256: str,
    ) -> tuple[VaspNebPathEvidence, VaspNebStructureReviewQualificationBinding]: ...

    def write_neb_artifact(
        self,
        *,
        content: bytes,
        object_type: str,
        media_type: str,
        producer_ref: str,
    ) -> DomainRef: ...

    def read_neb_artifact_bytes(self, artifact_ref: DomainRef) -> bytes: ...

    def write_neb_evidence(
        self,
        *,
        content: BaseModel,
        object_type: str,
    ) -> DomainRef: ...

    def read_latest_neb_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> DomainRef | None: ...

    def compare_and_set_latest_neb_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
        expected_result_ref: DomainRef | None,
        new_result_ref: DomainRef,
    ) -> None: ...


@runtime_checkable
class VaspNebAnalysisBackend(Protocol):
    def analyze(
        self,
        neb_root: Path,
        image_ids: tuple[str, ...],
    ) -> VaspNebFullArtifactAnalysis: ...


class VaspNebProjectQualificationError(RuntimeError):
    def __init__(self, blocker: str) -> None:
        super().__init__(blocker)
        self.blocker = blocker


class PymatgenNebAnalysisAdapter:
    backend_id = "pymatgen.analysis.transition_state.NEBAnalysis"

    def analyze(
        self,
        neb_root: Path,
        image_ids: tuple[str, ...],
    ) -> VaspNebFullArtifactAnalysis:
        actual_image_ids = tuple(
            path.name
            for path in sorted(
                (child for child in neb_root.iterdir() if child.is_dir() and child.name.isdigit()),
                key=lambda path: int(path.name),
            )
        )
        if actual_image_ids != image_ids:
            raise ValueError("pymatgen NEB image order differs from trusted context")
        from pymatgen.analysis.transition_state import NEBAnalysis

        analysis = NEBAnalysis.from_dir(neb_root)
        return VaspNebFullArtifactAnalysis(
            backend_id=self.backend_id,
            backend_version=distribution_version("pymatgen"),
            reaction_coordinates_angstrom=tuple(float(value) for value in analysis.r),
            energies_ev=tuple(float(value) for value in analysis.energies),
            tangent_forces_ev_per_ang=tuple(float(value) for value in analysis.forces),
        )


class _ResolvedEvidence(Protocol):
    @property
    def content(self) -> BaseModel: ...

    @property
    def content_sha256(self) -> str: ...


class _SignedNebQualificationStore(Protocol):
    """Structural view of the signed structure-review store used by this authority."""

    def write(
        self,
        *,
        content: BaseModel,
        object_type: str,
        schema_id: str,
        schema_version: str,
        revision: str,
    ) -> DomainRef: ...

    def write_artifact(
        self,
        *,
        content: bytes,
        object_type: str,
        media_type: str,
        retention_class: str,
        producer_ref: str,
    ) -> DomainRef: ...

    def read_artifact_bytes(self, artifact_ref: DomainRef) -> bytes: ...

    def resolve(
        self,
        ref: DomainRef,
        expected_type: str,
        expected_version: str,
    ) -> _ResolvedEvidence: ...

    def bind_neb_qualification_context(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> None: ...

    def resolve_neb_qualification_context_ref(self, task_ref: DomainRef) -> DomainRef: ...

    def resolve_task_context_ref(self, task_ref: DomainRef) -> DomainRef: ...

    def read_lifecycle_state_ref(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> DomainRef | None: ...

    def read_neb_qualification_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> DomainRef | None: ...

    def compare_and_set_neb_qualification_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
        expected_result_ref: DomainRef | None,
        new_result_ref: DomainRef,
    ) -> None: ...


class SignedStoreVaspNebQualificationAuthority:
    def __init__(self, store: _SignedNebQualificationStore) -> None:
        self._store = store

    def register_neb_qualification_context(
        self,
        context: VaspNebQualificationTaskContext,
    ) -> DomainRef:
        checked = VaspNebQualificationTaskContext.model_validate(context.model_dump(mode="python"))
        context_ref = self._store.write(
            content=checked,
            object_type="vasp_neb_qualification_task_context",
            schema_id="schema.vasp_neb_qualification_task_context",
            schema_version="1.0.0",
            revision="1",
        )
        self._store.bind_neb_qualification_context(
            task_ref=checked.task_ref,
            qualification_context_ref=context_ref,
        )
        return context_ref

    def resolve_neb_qualification_context(
        self,
        task_ref: DomainRef,
    ) -> tuple[DomainRef, VaspNebQualificationTaskContext]:
        context_ref = self._store.resolve_neb_qualification_context_ref(task_ref)
        evidence = self._store.resolve(
            context_ref,
            "vasp_neb_qualification_task_context",
            "1.0.0",
        )
        content = evidence.content
        if not isinstance(content, VaspNebQualificationTaskContext):
            raise VaspNebProjectQualificationError("neb_qualification_context_type_mismatch")
        if content.task_ref != task_ref:
            raise VaspNebProjectQualificationError("neb_qualification_context_task_mismatch")
        return context_ref, content

    def resolve_current_neb_structure_review(
        self,
        *,
        task_ref: DomainRef,
        structure_review_task_context_ref: DomainRef,
        structure_review_candidate_ref: DomainRef,
        structure_review_candidate_sha256: str,
    ) -> tuple[VaspNebPathEvidence, VaspNebStructureReviewQualificationBinding]:
        current_context_ref = self._store.resolve_task_context_ref(task_ref)
        if current_context_ref != structure_review_task_context_ref:
            raise VaspNebProjectQualificationError("neb_structure_review_context_changed")
        state_ref = self._store.read_lifecycle_state_ref(
            task_ref=task_ref,
            task_context_ref=current_context_ref,
        )
        if state_ref is None:
            raise VaspNebProjectQualificationError("neb_structure_review_state_missing")
        state_evidence = self._store.resolve(
            state_ref,
            "vasp_structure_review_lifecycle_state",
            "1.0.0",
        )
        state = state_evidence.content
        if not isinstance(state, VaspStructureReviewLifecycleState):
            raise VaspNebProjectQualificationError("neb_structure_review_state_type_mismatch")
        if (
            state.candidate_ref != structure_review_candidate_ref
            or state.candidate_sha256 != structure_review_candidate_sha256
        ):
            raise VaspNebProjectQualificationError("neb_structure_review_candidate_changed")
        if not state.review_receipt_refs:
            raise VaspNebProjectQualificationError("neb_structure_review_receipt_missing")
        receipt_ref = state.review_receipt_refs[-1]
        receipt_evidence = self._store.resolve(
            receipt_ref,
            "structure_review_receipt",
            "1.0.0",
        )
        receipt = receipt_evidence.content
        if not isinstance(receipt, StructureReviewReceipt):
            raise VaspNebProjectQualificationError("neb_structure_review_receipt_type_mismatch")
        resolved_request = receipt.resolved_request
        if (
            resolved_request.input_candidate_ref != structure_review_candidate_ref
            or resolved_request.input_candidate_sha256 != structure_review_candidate_sha256
        ):
            raise VaspNebProjectQualificationError(
                "neb_structure_review_receipt_candidate_mismatch"
            )
        path_bindings = tuple(
            binding
            for binding in receipt.path_evidence_bindings
            if binding.object_type == "vasp_neb_path_evidence"
        )
        if len(path_bindings) != 1:
            raise VaspNebProjectQualificationError("neb_structure_review_path_binding_invalid")
        path_binding = path_bindings[0]
        path_evidence_envelope = self._store.resolve(
            path_binding.object_ref,
            "vasp_neb_path_evidence",
            "1.0.0",
        )
        path_evidence = path_evidence_envelope.content
        if not isinstance(path_evidence, VaspNebPathEvidence):
            raise VaspNebProjectQualificationError("neb_path_evidence_type_mismatch")
        if (
            path_evidence_envelope.content_sha256 != path_binding.content_sha256
            or path_evidence.image_ids != path_binding.image_ids
            or path_evidence.sequence_semantic_sha256 != path_binding.sequence_semantic_sha256
        ):
            raise VaspNebProjectQualificationError("neb_path_evidence_binding_mismatch")
        if receipt.valid_until is None:
            raise VaspNebProjectQualificationError("neb_structure_review_validity_missing")
        review_binding = VaspNebStructureReviewQualificationBinding.issue(
            receipt_ref=receipt_ref,
            receipt_sha256=receipt.content_sha256,
            outcome=StructureReviewOutcome(receipt.outcome),
            issued_at=receipt.issued_at,
            valid_until=receipt.valid_until,
            path_evidence_ref=DomainRef(
                ref_id=path_evidence.evidence_id,
                ref_type="vasp_neb_path_evidence",
            ),
            path_evidence_sha256=path_evidence.content_sha256,
            image_ids=path_binding.image_ids,
            sequence_semantic_sha256=path_binding.sequence_semantic_sha256,
        )
        return path_evidence, review_binding

    def write_neb_artifact(
        self,
        *,
        content: bytes,
        object_type: str,
        media_type: str,
        producer_ref: str,
    ) -> DomainRef:
        return self._store.write_artifact(
            content=content,
            object_type=object_type,
            media_type=media_type,
            retention_class="one_year",
            producer_ref=producer_ref,
        )

    def read_neb_artifact_bytes(self, artifact_ref: DomainRef) -> bytes:
        return self._store.read_artifact_bytes(artifact_ref)

    def write_neb_evidence(
        self,
        *,
        content: BaseModel,
        object_type: str,
    ) -> DomainRef:
        return self._store.write(
            content=content,
            object_type=object_type,
            schema_id=f"schema.{object_type}",
            schema_version="1.0.0",
            revision="1",
        )

    def read_latest_neb_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> DomainRef | None:
        return self._store.read_neb_qualification_result_ref(
            task_ref=task_ref,
            qualification_context_ref=qualification_context_ref,
        )

    def compare_and_set_latest_neb_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
        expected_result_ref: DomainRef | None,
        new_result_ref: DomainRef,
    ) -> None:
        self._store.compare_and_set_neb_qualification_result_ref(
            task_ref=task_ref,
            qualification_context_ref=qualification_context_ref,
            expected_result_ref=expected_result_ref,
            new_result_ref=new_result_ref,
        )


@dataclass(frozen=True)
class _CapturedFile:
    binding: VaspNebExpectedProjectFile
    path: Path
    content: bytes
    stat_signature: tuple[int, int, int, int]


class VaspNebProjectQualificationService:
    def __init__(
        self,
        *,
        project_root: str | Path,
        authority: VaspNebQualificationAuthority,
        analyzer: VaspNebAnalysisBackend,
    ) -> None:
        root = Path(project_root)
        if root.is_symlink() or not root.is_dir():
            raise ValueError("NEB qualification project root must be a real directory")
        self._project_root = root.resolve(strict=True)
        self._authority = authority
        self._analyzer = analyzer

    def qualify(self, task_ref: DomainRef) -> VaspNebProjectQualificationResult:
        context_ref, raw_context = self._authority.resolve_neb_qualification_context(task_ref)
        context = VaspNebQualificationTaskContext.model_validate(
            raw_context.model_dump(mode="python")
        )
        if context.task_ref != task_ref:
            raise ValueError("resolved NEB qualification task context mismatch")
        if context_ref.ref_type != "vasp_neb_qualification_task_context":
            raise ValueError("resolved NEB qualification context ref type mismatch")
        try:
            return self._qualify(task_ref, context_ref, context)
        except VaspNebProjectQualificationError as exc:
            blocker = exc.blocker
        except Exception as exc:
            blocker = f"neb_project_qualification_failed:{type(exc).__name__}"
        return self._persist_result(
            VaspNebProjectQualificationResult.issue(
                task_ref=task_ref,
                qualification_context_ref=context_ref,
                qualification_context_sha256=context.content_sha256,
                status="blocked",
                evaluated_at=context.evaluated_at,
                blockers=(blocker,),
            ),
            task_ref=task_ref,
            context_ref=context_ref,
        )

    def _qualify(
        self,
        task_ref: DomainRef,
        context_ref: DomainRef,
        context: VaspNebQualificationTaskContext,
    ) -> VaspNebProjectQualificationResult:
        neb_root, captured = self._capture_project(context)
        try:
            backend = self._analyzer.analyze(neb_root, context.image_ids)
        except Exception as exc:
            raise VaspNebProjectQualificationError(
                f"neb_backend_analysis_failed:{type(exc).__name__}"
            ) from exc
        if len(backend.energies_ev) != len(context.image_ids):
            raise VaspNebProjectQualificationError("neb_backend_analysis_image_count_mismatch")
        self._verify_stable(captured)

        artifact_by_path: dict[str, DomainRef] = {}
        for item in captured:
            object_type = f"vasp_neb_{item.path.name.lower()}"
            media_type = (
                "text/x-vasp-poscar" if item.path.name in {"POSCAR", "CONTCAR"} else "text/plain"
            )
            artifact_ref = self._authority.write_neb_artifact(
                content=item.content,
                object_type=object_type,
                media_type=media_type,
                producer_ref=task_ref.ref_id,
            )
            if self._authority.read_neb_artifact_bytes(artifact_ref) != item.content:
                raise VaspNebProjectQualificationError("neb_artifact_readback_mismatch")
            artifact_by_path[item.binding.relative_path] = artifact_ref

        manifest_rows = tuple(
            {
                "relative_path": item.binding.relative_path,
                "content_sha256": item.binding.content_sha256,
                "artifact_ref": artifact_by_path[item.binding.relative_path].model_dump(
                    mode="json"
                ),
            }
            for item in captured
        )
        artifact_manifest_sha256 = _json_sha256(manifest_rows)
        source_snapshot_id = f"vasp-neb-project-snapshot.{artifact_manifest_sha256}"
        observation = self._build_observation(
            context,
            neb_root,
            captured,
            source_snapshot_id=source_snapshot_id,
        )
        input_evidence = self._build_input_evidence(context, captured)
        analysis_evidence = self._build_analysis_evidence(
            context,
            backend,
            observation_sha256=canonical_model_sha256(observation),
            source_snapshot_id=source_snapshot_id,
            artifact_manifest_sha256=artifact_manifest_sha256,
            artifact_by_path=artifact_by_path,
        )
        path_evidence, review_binding = self._authority.resolve_current_neb_structure_review(
            task_ref=task_ref,
            structure_review_task_context_ref=(context.structure_review_task_context_ref),
            structure_review_candidate_ref=context.structure_review_candidate_ref,
            structure_review_candidate_sha256=(context.structure_review_candidate_sha256),
        )
        path_quality = self._build_path_quality(
            context,
            backend,
            path_evidence,
            analysis_evidence,
        )
        request_id = "vasp-neb-project-qualification." + _json_sha256(
            {
                "task_ref": task_ref.model_dump(mode="json"),
                "context_sha256": context.content_sha256,
                "source_snapshot_id": source_snapshot_id,
            }
        )
        request = VaspNebBarrierQualificationRequest(
            request_id=request_id,
            task_ref=task_ref,
            evaluated_at=context.evaluated_at,
            profile=context.qualification_profile,
            input_evidence=input_evidence,
            observation=observation,
            analysis_evidence=analysis_evidence,
            path_evidence=path_evidence,
            structure_review=review_binding,
            path_quality_assessment=path_quality,
        )
        qualification = qualify_vasp_neb_barrier(request)

        evidence_models: Sequence[tuple[str, BaseModel]] = (
            ("vasp_neb_input_qualification_evidence", input_evidence),
            ("vasp_neb_observation", observation),
            ("vasp_neb_backend_analysis_evidence", analysis_evidence),
            ("vasp_neb_structure_review_binding", review_binding),
            ("vasp_neb_path_quality_assessment", path_quality),
        )
        evidence_refs = tuple(
            self._authority.write_neb_evidence(content=model, object_type=object_type)
            for object_type, model in evidence_models
        )
        request_ref = self._authority.write_neb_evidence(
            content=request,
            object_type="vasp_neb_barrier_qualification_request",
        )
        qualification_ref = self._authority.write_neb_evidence(
            content=qualification,
            object_type="vasp_neb_barrier_qualification",
        )
        blockers = tuple(qualification.gate.blockers)
        status: Literal["internal_review_candidate", "blocked"] = (
            "internal_review_candidate"
            if qualification.qualification_ceiling
            is VaspNebBarrierQualificationCeiling.INTERNAL_REVIEW_CANDIDATE
            else "blocked"
        )
        result = VaspNebProjectQualificationResult.issue(
            task_ref=task_ref,
            qualification_context_ref=context_ref,
            qualification_context_sha256=context.content_sha256,
            status=status,
            evaluated_at=context.evaluated_at,
            source_snapshot_id=source_snapshot_id,
            artifact_manifest_sha256=artifact_manifest_sha256,
            artifact_refs=tuple(artifact_by_path.values()),
            evidence_refs=(
                *evidence_refs,
                path_evidence_ref(path_evidence),
                review_binding.receipt_ref,
            ),
            request_ref=request_ref,
            qualification_ref=qualification_ref,
            qualification=qualification,
            blockers=blockers,
            full_artifact_readback_verified=True,
        )
        return self._persist_result(result, task_ref=task_ref, context_ref=context_ref)

    def _persist_result(
        self,
        result: VaspNebProjectQualificationResult,
        *,
        task_ref: DomainRef,
        context_ref: DomainRef,
    ) -> VaspNebProjectQualificationResult:
        result_ref = self._authority.write_neb_evidence(
            content=result,
            object_type="vasp_neb_project_qualification_result",
        )
        current_ref = self._authority.read_latest_neb_result_ref(
            task_ref=task_ref,
            qualification_context_ref=context_ref,
        )
        if current_ref != result_ref:
            self._authority.compare_and_set_latest_neb_result_ref(
                task_ref=task_ref,
                qualification_context_ref=context_ref,
                expected_result_ref=current_ref,
                new_result_ref=result_ref,
            )
        return result

    def _capture_project(
        self,
        context: VaspNebQualificationTaskContext,
    ) -> tuple[Path, tuple[_CapturedFile, ...]]:
        neb_root = self._project_root.joinpath(*PurePosixPath(context.neb_root).parts)
        self._require_confined(neb_root, require_directory=True)
        image_dirs = tuple(
            sorted(
                (child for child in neb_root.iterdir() if child.is_dir() and child.name.isdigit()),
                key=lambda path: int(path.name),
            )
        )
        actual_image_ids = tuple(path.name for path in image_dirs)
        if actual_image_ids != context.image_ids:
            raise VaspNebProjectQualificationError("neb_image_directory_set_mismatch")
        for image_dir in image_dirs:
            self._require_confined(image_dir, require_directory=True)

        captured: list[_CapturedFile] = []
        total_bytes = 0
        for binding in context.expected_files:
            path = neb_root.joinpath(*PurePosixPath(binding.relative_path).parts)
            self._require_confined(path, require_directory=False)
            before = path.stat()
            content = path.read_bytes()
            after = path.stat()
            before_signature = _stat_signature(before)
            if before_signature != _stat_signature(after):
                raise VaspNebProjectQualificationError("neb_file_changed_during_read")
            if len(content) != binding.size_bytes:
                raise VaspNebProjectQualificationError("neb_file_size_mismatch")
            if sha256(content).hexdigest() != binding.content_sha256:
                raise VaspNebProjectQualificationError("neb_file_hash_mismatch")
            total_bytes += len(content)
            if total_bytes > context.maximum_total_bytes:
                raise VaspNebProjectQualificationError("neb_project_byte_limit_exceeded")
            captured.append(
                _CapturedFile(
                    binding=binding,
                    path=path,
                    content=content,
                    stat_signature=before_signature,
                )
            )
        return neb_root, tuple(captured)

    def _require_confined(self, path: Path, *, require_directory: bool) -> None:
        current = self._project_root
        try:
            relative = path.relative_to(self._project_root)
        except ValueError as exc:
            raise VaspNebProjectQualificationError("neb_path_escape") from exc
        for part in relative.parts:
            current = current / part
            if current.is_symlink():
                raise VaspNebProjectQualificationError("neb_symlink_rejected")
        if require_directory:
            if not path.is_dir():
                raise VaspNebProjectQualificationError("neb_directory_missing")
        elif not path.is_file():
            raise VaspNebProjectQualificationError("neb_required_file_missing")
        resolved = path.resolve(strict=True)
        try:
            resolved.relative_to(self._project_root)
        except ValueError as exc:
            raise VaspNebProjectQualificationError("neb_path_escape") from exc

    @staticmethod
    def _verify_stable(captured: tuple[_CapturedFile, ...]) -> None:
        for item in captured:
            if _stat_signature(item.path.stat()) != item.stat_signature:
                raise VaspNebProjectQualificationError("neb_file_changed_during_analysis")
            if sha256(item.path.read_bytes()).hexdigest() != item.binding.content_sha256:
                raise VaspNebProjectQualificationError("neb_file_hash_changed_during_analysis")

    def _build_observation(
        self,
        context: VaspNebQualificationTaskContext,
        neb_root: Path,
        captured: tuple[_CapturedFile, ...],
        *,
        source_snapshot_id: str,
    ) -> VaspNebObservation:
        by_path = {item.binding.relative_path: item for item in captured}
        images: list[VaspNebImageInput] = []
        for index, image_id in enumerate(context.image_ids):
            files: list[VaspNebParserFile] = []
            for logical_name in VASP_NEB_PARSER_FILE_LIMITS:
                relative_path = f"{image_id}/{logical_name}"
                item = by_path.get(relative_path)
                if item is None:
                    continue
                limit = VASP_NEB_PARSER_FILE_LIMITS[logical_name]
                raw = item.content[-limit:]
                text = raw.decode("utf-8", errors="ignore")
                observed_bytes = len(text.encode("utf-8"))
                files.append(
                    VaspNebParserFile(
                        logical_name=logical_name,
                        source_ref=f"project_snapshot:{source_snapshot_id}:{relative_path}",
                        requested_path=relative_path,
                        resolved_path=str(item.path.resolve(strict=True)),
                        exists=True,
                        full_size_bytes=len(item.content),
                        truncated=len(item.content) > observed_bytes,
                        text=text,
                    )
                )
            image_root = neb_root / image_id
            images.append(
                VaspNebImageInput(
                    image_id=image_id,
                    role=(
                        "initial"
                        if index == 0
                        else "final"
                        if index == len(context.image_ids) - 1
                        else "internal"
                    ),
                    requested_workdir=f"{context.neb_root}/{image_id}",
                    resolved_workdir=str(image_root.resolve(strict=True)),
                    files=tuple(files),
                )
            )
        receipt = TransportObservationReceipt(
            operation=TransportOperation.PARSER_INPUT,
            execution_location=TransportExecutionLocation.LOCAL_PROCESS,
            transport=TransportKind.LOCAL_FILESYSTEM,
            target=None,
            client_workdir=str(self._project_root),
            observed_at=context.evaluated_at,
            status=TransportReceiptStatus.COMPLETED,
            limitations=("project_local_complete_artifact_snapshot",),
        )
        return parse_vasp_neb_observation(
            VaspNebObservationRequest(
                request_id=f"neb-observation:{source_snapshot_id}",
                operation=VaspNebObservationOperation.CHECK,
                source_snapshot_id=source_snapshot_id,
                observed_at=context.evaluated_at,
                target=None,
                requested_workdir=context.neb_root,
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                transport_receipt=receipt,
                images=tuple(images),
                snapshot_runtime_fatal_status="none_observed",
                limitations=("complete_bytes_persisted_separately",),
            )
        )

    @staticmethod
    def _build_input_evidence(
        context: VaspNebQualificationTaskContext,
        captured: tuple[_CapturedFile, ...],
    ) -> VaspNebInputQualificationEvidence:
        incar_file = next(item for item in captured if item.binding.relative_path == "INCAR")
        try:
            from pymatgen.io.vasp.inputs import Incar

            incar = Incar.from_str(incar_file.content.decode("utf-8"))
        except Exception as exc:
            raise VaspNebProjectQualificationError(
                f"neb_incar_parse_failed:{type(exc).__name__}"
            ) from exc
        return VaspNebInputQualificationEvidence.issue(
            input_set_ref=context.input_set_ref,
            input_set_sha256=context.input_set_sha256,
            incar_sha256=incar_file.binding.content_sha256,
            method_profile=context.method_profile,
            image_ids=context.image_ids,
            neb_images=int(incar.get("IMAGES", -1)),
            isif=int(incar.get("ISIF", -1)),
            ibrion=int(incar.get("IBRION", -1)),
            iopt=(int(incar["IOPT"]) if "IOPT" in incar else None),
            lclimb=bool(incar.get("LCLIMB", False)),
            spring=float(incar.get("SPRING", 0.0)),
            potim=float(incar.get("POTIM", 0.0)),
            lwave=bool(incar.get("LWAVE", True)),
            lcharg=bool(incar.get("LCHARG", True)),
            input_consistency_gate=context.input_consistency_gate,
            parameter_reason_gate=context.parameter_reason_gate,
        )

    @staticmethod
    def _build_analysis_evidence(
        context: VaspNebQualificationTaskContext,
        backend: VaspNebFullArtifactAnalysis,
        *,
        observation_sha256: str,
        source_snapshot_id: str,
        artifact_manifest_sha256: str,
        artifact_by_path: dict[str, DomainRef],
    ) -> VaspNebBackendAnalysisEvidence:
        structure_refs = tuple(
            artifact_by_path[
                f"{image_id}/"
                + ("POSCAR" if index in {0, len(context.image_ids) - 1} else "CONTCAR")
            ]
            for index, image_id in enumerate(context.image_ids)
        )
        outcar_refs = tuple(
            artifact_by_path[f"{image_id}/OUTCAR"] for image_id in context.image_ids
        )
        return VaspNebBackendAnalysisEvidence.issue(
            backend_id=backend.backend_id,
            backend_version=backend.backend_version,
            source_snapshot_id=source_snapshot_id,
            observation_sha256=observation_sha256,
            image_ids=context.image_ids,
            reaction_coordinates_angstrom=backend.reaction_coordinates_angstrom,
            energies_ev=backend.energies_ev,
            tangent_forces_ev_per_ang=backend.tangent_forces_ev_per_ang,
            structure_artifact_refs=structure_refs,
            outcar_artifact_refs=outcar_refs,
            artifact_manifest_sha256=artifact_manifest_sha256,
            full_artifact_readback_verified=True,
        )

    @staticmethod
    def _build_path_quality(
        context: VaspNebQualificationTaskContext,
        backend: VaspNebFullArtifactAnalysis,
        path_evidence: VaspNebPathEvidence,
        analysis_evidence: VaspNebBackendAnalysisEvidence,
    ) -> VaspScientificGateAssessment:
        steps = tuple(
            current - previous
            for previous, current in pairwise(backend.reaction_coordinates_angstrom)
        )
        mean_step = sum(steps) / len(steps)
        spacing_cv = pstdev(steps) / mean_step
        return evaluate_path_quality_gate(
            VaspPathQualityGateInput(
                method_profile=context.method_profile,
                image_count=len(context.image_ids),
                rmsd_max=max(steps),
                rmsd_limit=context.rmsd_limit_angstrom,
                spacing_cv=spacing_cv,
                spacing_cv_limit=context.spacing_cv_limit,
                force_path_max=max(abs(value) for value in backend.tangent_forces_ev_per_ang),
                force_path_limit=context.path_force_limit_ev_per_ang,
                evidence_refs=(path_evidence.evidence_id, analysis_evidence.analysis_id),
            )
        )


def path_evidence_ref(evidence: VaspNebPathEvidence) -> DomainRef:
    return DomainRef(
        ref_id=evidence.evidence_id,
        ref_type="vasp_neb_path_evidence",
    )


def _stat_signature(stat_result: os.stat_result) -> tuple[int, int, int, int]:
    return (
        int(stat_result.st_dev),
        int(stat_result.st_ino),
        int(stat_result.st_size),
        int(stat_result.st_mtime_ns),
    )


def _json_sha256(payload: object) -> str:
    return sha256(
        json.dumps(
            payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()


def _utc(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("NEB qualification timestamps must be timezone aware")
    return value.astimezone(UTC)


__all__ = [
    "VASP_NEB_PARSER_FILE_LIMITS",
    "VASP_NEB_PROJECT_QUALIFICATION_CONTEXT_VERSION",
    "VASP_NEB_PROJECT_QUALIFICATION_RESULT_VERSION",
    "PymatgenNebAnalysisAdapter",
    "SignedStoreVaspNebQualificationAuthority",
    "VaspNebAnalysisBackend",
    "VaspNebExpectedProjectFile",
    "VaspNebFullArtifactAnalysis",
    "VaspNebProjectQualificationError",
    "VaspNebProjectQualificationResult",
    "VaspNebProjectQualificationService",
    "VaspNebQualificationAuthority",
    "VaspNebQualificationAuthorityBinding",
    "VaspNebQualificationTaskContext",
]
