from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, Protocol, cast, runtime_checkable

from chem_compute_core.contracts import EngineFamily
from pydantic import BaseModel, ConfigDict, Field, model_validator

from chem_compute_core import (
    DomainRef,
    StructureReviewAuthorityContext,
    StructureReviewImageSource,
    StructureReviewInvocationKind,
    StructureReviewRequest,
    canonical_model_sha256,
    canonical_structure_image_source_manifest_sha256,
)

from .task_families import VaspTaskFamily, VaspTaskFamilyDecision


class VaspGeometryReviewProfile(StrEnum):
    GENERIC = "generic"
    SLAB = "slab"
    ADSORPTION = "adsorption"
    DEFECT = "defect"
    NEB = "neb"


def content_addressed_vasp_candidate_ref(candidate_sha256: str) -> DomainRef:
    if (
        not isinstance(candidate_sha256, str)
        or len(candidate_sha256) != 64
        or any(character not in "0123456789abcdef" for character in candidate_sha256)
    ):
        raise ValueError("VASP candidate SHA-256 must be 64 lowercase hexadecimal characters")
    return DomainRef(
        ref_id=f"vasp-input-candidate.{candidate_sha256}",
        ref_type="vasp_input_candidate",
    )


class VaspStructureReviewDecision(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_graph_ref: DomainRef
    modeling_decision_ref: DomainRef
    task_family_decision_ref: DomainRef
    computational_task_family: VaspTaskFamily
    system_model_type: str = Field(min_length=1)
    geometry_review_profile: VaspGeometryReviewProfile
    task_intent: str = Field(min_length=1)
    parent_structure_ref: DomainRef | None = None
    atom_roles: tuple[tuple[str, tuple[int, ...]], ...] = ()


class _VaspStructureReviewTaskContextPayload(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_ref: DomainRef
    task_center_readiness_ref: DomainRef
    task_center_readiness_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    decision: VaspStructureReviewDecision


class VaspStructureReviewTaskContext(_VaspStructureReviewTaskContextPayload):
    context_id: str = Field(min_length=1)

    @classmethod
    def issue(
        cls,
        *,
        task_ref: DomainRef,
        task_center_readiness_ref: DomainRef,
        task_center_readiness_sha256: str,
        decision: VaspStructureReviewDecision,
    ) -> VaspStructureReviewTaskContext:
        payload = _VaspStructureReviewTaskContextPayload(
            task_ref=task_ref,
            task_center_readiness_ref=task_center_readiness_ref,
            task_center_readiness_sha256=task_center_readiness_sha256,
            decision=decision,
        )
        digest = canonical_model_sha256(payload)
        return cls(
            **payload.model_dump(mode="python"),
            context_id=f"vasp-structure-review-task-context.{digest}",
        )

    @model_validator(mode="after")
    def validate_context(self) -> VaspStructureReviewTaskContext:
        if self.task_ref.ref_type != "calculation_task":
            raise ValueError("VASP structure-review task ref type mismatch")
        if self.task_center_readiness_ref.ref_type != "task_center_readiness":
            raise ValueError("VASP structure-review readiness ref type mismatch")
        payload = _VaspStructureReviewTaskContextPayload.model_validate(
            self.model_dump(mode="python", exclude={"context_id"})
        )
        expected_id = f"vasp-structure-review-task-context.{canonical_model_sha256(payload)}"
        if self.context_id != expected_id:
            raise ValueError("VASP structure-review task context ID mismatch")
        return self


class VaspStructureReviewLifecycleState(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_ref: DomainRef
    task_context_ref: DomainRef
    candidate_ref: DomainRef
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    request_id: str = Field(min_length=1)
    authority_context_ref: DomainRef
    preparation_ref: DomainRef
    review_receipt_refs: tuple[DomainRef, ...] = ()

    @model_validator(mode="after")
    def validate_refs(self) -> VaspStructureReviewLifecycleState:
        if self.task_ref.ref_type != "calculation_task":
            raise ValueError("VASP structure-review lifecycle task ref type mismatch")
        if self.task_context_ref.ref_type != "vasp_structure_review_task_context":
            raise ValueError("VASP structure-review lifecycle context ref type mismatch")
        if self.candidate_ref.ref_type != "vasp_input_candidate":
            raise ValueError("VASP structure-review candidate ref type mismatch")
        if self.authority_context_ref.ref_type != "structure_review_authority_context":
            raise ValueError("VASP structure-review authority context ref type mismatch")
        if self.preparation_ref.ref_type != "vasp_structure_review_preparation":
            raise ValueError("VASP structure-review preparation ref type mismatch")
        if any(ref.ref_type != "structure_review_receipt" for ref in self.review_receipt_refs):
            raise ValueError("VASP structure-review receipt ref type mismatch")
        receipt_keys = {(ref.ref_type, ref.ref_id) for ref in self.review_receipt_refs}
        if len(receipt_keys) != len(self.review_receipt_refs):
            raise ValueError("VASP structure-review receipt refs must be unique")
        return self


class VaspStructureReviewLifecycleBinding(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_ref: DomainRef
    task_context_ref: DomainRef
    lifecycle_state_ref: DomainRef
    state: VaspStructureReviewLifecycleState

    @model_validator(mode="after")
    def validate_binding(self) -> VaspStructureReviewLifecycleBinding:
        if self.lifecycle_state_ref.ref_type != "vasp_structure_review_lifecycle_state":
            raise ValueError("VASP structure-review lifecycle state ref type mismatch")
        if self.state.task_ref != self.task_ref:
            raise ValueError("VASP structure-review lifecycle task binding mismatch")
        if self.state.task_context_ref != self.task_context_ref:
            raise ValueError("VASP structure-review lifecycle context binding mismatch")
        return self


class VaspStructureReviewLifecycleCompletion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    lifecycle_state_ref: DomainRef
    state: VaspStructureReviewLifecycleState
    review_receipt_ref: DomainRef
    idempotent_replay: bool = False


class VaspStructureReviewLifecycleBlock(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    task_ref: DomainRef
    task_context_ref: DomainRef
    candidate_ref: DomainRef
    candidate_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    task_family_decision_ref: DomainRef
    blockers: tuple[Literal["multi_structure_review_required"], ...] = (
        "multi_structure_review_required",
    )


class VaspStructureReviewLifecyclePreparation(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", arbitrary_types_allowed=True)

    authority_context: StructureReviewAuthorityContext
    authority_context_ref: DomainRef
    request: StructureReviewRequest
    state: VaspStructureReviewLifecycleState
    lifecycle_state_ref: DomainRef | None = None
    preparation: Any = None
    superseded_review_receipt_refs: tuple[DomainRef, ...] = ()
    blockers: tuple[str, ...] = ()
    idempotent_replay: bool = False


@runtime_checkable
class StructureReviewAuthorityContextWriter(Protocol):
    def write(self, **kwargs: Any) -> DomainRef: ...


@runtime_checkable
class StructureReviewPreparer(Protocol):
    def prepare(self, request: StructureReviewRequest) -> object: ...


@runtime_checkable
class VaspStructureReviewProjectState(Protocol):
    def resolve_task_context(
        self,
        task_ref: DomainRef,
    ) -> tuple[DomainRef, VaspStructureReviewTaskContext]: ...

    def read_lifecycle_state(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> tuple[DomainRef, VaspStructureReviewLifecycleState] | None: ...

    def write_lifecycle_state(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
        state: VaspStructureReviewLifecycleState,
        expected_state_ref: DomainRef | None,
    ) -> DomainRef: ...

    def resolve_lifecycle_state_by_preparation_ref(
        self,
        preparation_ref: DomainRef,
    ) -> VaspStructureReviewLifecycleBinding | None: ...


class VaspStructureReviewLifecycleService:
    def __init__(
        self,
        *,
        authority_context_writer: StructureReviewAuthorityContextWriter,
        review_preparer: StructureReviewPreparer,
    ) -> None:
        self._authority_context_writer = authority_context_writer
        self._review_preparer = review_preparer

    def prepare_candidate(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
        candidate_locator: str | Path | Sequence[StructureReviewImageSource],
        decision: VaspStructureReviewDecision,
        previous_state: VaspStructureReviewLifecycleState | None = None,
    ) -> VaspStructureReviewLifecyclePreparation | VaspStructureReviewLifecycleBlock:
        checked_decision = VaspStructureReviewDecision.model_validate(
            decision.model_dump(mode="python")
        )
        checked_previous_state = (
            VaspStructureReviewLifecycleState.model_validate(
                previous_state.model_dump(mode="python")
            )
            if previous_state is not None
            else None
        )
        image_sources: tuple[StructureReviewImageSource, ...] = ()
        path: Path | None = None
        if not isinstance(candidate_locator, (str, Path)):
            image_sources = _resolved_image_sources(candidate_locator)
            candidate_sha256 = canonical_structure_image_source_manifest_sha256(image_sources)
        else:
            path = Path(candidate_locator).expanduser().resolve(strict=True)
            if not path.is_file():
                raise ValueError("VASP structure-review candidate must resolve to a file")
            candidate_bytes = path.read_bytes()
            if not candidate_bytes:
                raise ValueError("VASP structure-review candidate is empty")
            candidate_sha256 = sha256(candidate_bytes).hexdigest()
        candidate_ref = content_addressed_vasp_candidate_ref(candidate_sha256)
        if checked_previous_state is not None and (
            checked_previous_state.task_ref != task_ref
            or checked_previous_state.task_context_ref != task_context_ref
        ):
            raise ValueError("VASP structure-review previous state authority mismatch")
        if (
            checked_decision.geometry_review_profile == VaspGeometryReviewProfile.NEB
            and not image_sources
        ):
            return VaspStructureReviewLifecycleBlock(
                task_ref=task_ref,
                task_context_ref=task_context_ref,
                candidate_ref=candidate_ref,
                candidate_sha256=candidate_sha256,
                task_family_decision_ref=checked_decision.task_family_decision_ref,
            )
        if (
            image_sources
            and checked_decision.geometry_review_profile != VaspGeometryReviewProfile.NEB
        ):
            raise ValueError("ordered VASP image candidates require the NEB review profile")
        context_digest = sha256(
            (
                f"{canonical_model_sha256(checked_decision)}:"
                f"{task_context_ref.ref_type}:{task_context_ref.ref_id}:"
                f"{candidate_ref.ref_type}:{candidate_ref.ref_id}:{candidate_sha256}"
            ).encode()
        ).hexdigest()
        authority_context = StructureReviewAuthorityContext(
            context_id=f"structure-review-context.{context_digest}",
            engine_family=EngineFamily.VASP,
            task_graph_ref=checked_decision.task_graph_ref,
            modeling_decision_ref=checked_decision.modeling_decision_ref,
            task_decision_ref=checked_decision.task_family_decision_ref,
            task_family=checked_decision.computational_task_family.value,
            review_profile=checked_decision.geometry_review_profile.value,
            task_intent=checked_decision.task_intent,
            review_subject_ref=candidate_ref,
            review_subject_sha256=candidate_sha256,
            input_candidate_ref=candidate_ref,
            input_candidate_sha256=candidate_sha256,
            parent_structure_ref=checked_decision.parent_structure_ref,
            atom_roles=checked_decision.atom_roles,
        )
        authority_context_ref = self._authority_context_writer.write(
            content=authority_context,
            object_type="structure_review_authority_context",
            schema_id="schema.structure_review_authority_context",
            schema_version="1.0.0",
            revision="1",
        )
        request = StructureReviewRequest(
            request_id=f"vasp-structure-review.{context_digest}",
            engine_family=EngineFamily.VASP,
            invocation_kind=StructureReviewInvocationKind.PRE_SUBMIT,
            authority_context_ref=authority_context_ref,
            review_subject_locator=str(path) if path is not None else None,
            review_subject_ref=candidate_ref,
            input_candidate_locator=str(path) if path is not None else None,
            input_candidate_ref=candidate_ref,
            raw_source_locators=(
                (str(path),)
                if path is not None
                else tuple(cast("str", item.raw_source_locator) for item in image_sources)
            ),
            image_sources=image_sources,
            caller_claims=(
                ("review_profile", checked_decision.geometry_review_profile.value),
                ("task_family", checked_decision.computational_task_family.value),
            ),
            expected_hashes=(
                ("input_candidate", candidate_sha256),
                ("review_subject", candidate_sha256),
            ),
        )
        if (
            checked_previous_state is not None
            and checked_previous_state.candidate_ref == candidate_ref
            and checked_previous_state.candidate_sha256 == candidate_sha256
            and checked_previous_state.request_id == request.request_id
            and checked_previous_state.authority_context_ref == authority_context_ref
        ):
            return VaspStructureReviewLifecyclePreparation(
                authority_context=authority_context,
                authority_context_ref=authority_context_ref,
                request=request,
                state=checked_previous_state,
                idempotent_replay=True,
            )
        preparation = self._review_preparer.prepare(request)
        preparation_ref = _resolved_preparation_ref(preparation)
        state = VaspStructureReviewLifecycleState(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
            candidate_ref=candidate_ref,
            candidate_sha256=candidate_sha256,
            request_id=request.request_id,
            authority_context_ref=authority_context_ref,
            preparation_ref=preparation_ref,
        )
        superseded: tuple[DomainRef, ...] = ()
        if checked_previous_state is not None:
            superseded = checked_previous_state.review_receipt_refs
        return VaspStructureReviewLifecyclePreparation(
            authority_context=authority_context,
            authority_context_ref=authority_context_ref,
            request=request,
            state=state,
            preparation=preparation,
            superseded_review_receipt_refs=superseded,
        )


class VaspStructureReviewCandidateCoordinator:
    def __init__(
        self,
        *,
        project_state: VaspStructureReviewProjectState,
        lifecycle_service: VaspStructureReviewLifecycleService,
    ) -> None:
        self._project_state = project_state
        self._lifecycle_service = lifecycle_service

    def candidate_ready(
        self,
        *,
        task_ref: DomainRef,
        candidate_locator: str | Path | Sequence[StructureReviewImageSource],
    ) -> VaspStructureReviewLifecyclePreparation | VaspStructureReviewLifecycleBlock:
        task_context_ref, raw_task_context = self._project_state.resolve_task_context(task_ref)
        task_context = VaspStructureReviewTaskContext.model_validate(
            raw_task_context.model_dump(mode="python")
        )
        if task_context.task_ref != task_ref:
            raise ValueError("resolved VASP structure-review task context mismatch")
        current = self._project_state.read_lifecycle_state(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
        )
        current_state_ref = current[0] if current is not None else None
        previous_state = current[1] if current is not None else None
        result = self._lifecycle_service.prepare_candidate(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
            candidate_locator=candidate_locator,
            decision=task_context.decision,
            previous_state=previous_state,
        )
        if isinstance(result, VaspStructureReviewLifecycleBlock):
            return result
        if result.idempotent_replay:
            if current_state_ref is None:
                raise ValueError("idempotent VASP review state has no authority ref")
            return result.model_copy(update={"lifecycle_state_ref": current_state_ref})
        state_ref = self._project_state.write_lifecycle_state(
            task_ref=task_ref,
            task_context_ref=task_context_ref,
            state=result.state,
            expected_state_ref=current_state_ref,
        )
        return result.model_copy(update={"lifecycle_state_ref": state_ref})

    def record_review_receipt(
        self,
        *,
        preparation_ref: DomainRef,
        review_receipt_ref: DomainRef,
    ) -> VaspStructureReviewLifecycleCompletion | None:
        if preparation_ref.ref_type != "vasp_structure_review_preparation":
            raise ValueError("VASP structure-review preparation ref type mismatch")
        if review_receipt_ref.ref_type != "structure_review_receipt":
            raise ValueError("VASP structure-review receipt ref type mismatch")
        raw_binding = self._project_state.resolve_lifecycle_state_by_preparation_ref(
            preparation_ref
        )
        if raw_binding is None:
            return None
        binding = VaspStructureReviewLifecycleBinding.model_validate(raw_binding)
        if binding.state.preparation_ref != preparation_ref:
            raise ValueError("VASP structure-review lifecycle preparation mismatch")
        if review_receipt_ref in binding.state.review_receipt_refs:
            return VaspStructureReviewLifecycleCompletion(
                lifecycle_state_ref=binding.lifecycle_state_ref,
                state=binding.state,
                review_receipt_ref=review_receipt_ref,
                idempotent_replay=True,
            )
        updated_state = binding.state.model_copy(
            update={
                "review_receipt_refs": (
                    *binding.state.review_receipt_refs,
                    review_receipt_ref,
                )
            }
        )
        state_ref = self._project_state.write_lifecycle_state(
            task_ref=binding.task_ref,
            task_context_ref=binding.task_context_ref,
            state=updated_state,
            expected_state_ref=binding.lifecycle_state_ref,
        )
        return VaspStructureReviewLifecycleCompletion(
            lifecycle_state_ref=state_ref,
            state=updated_state,
            review_receipt_ref=review_receipt_ref,
        )


def _resolved_preparation_ref(preparation: object) -> DomainRef:
    raw_ref = getattr(preparation, "preparation_ref", None)
    try:
        preparation_ref = DomainRef.model_validate(raw_ref)
    except (TypeError, ValueError) as exc:
        raise ValueError("VASP structure-review preparer must return a preparation ref") from exc
    if preparation_ref.ref_type != "vasp_structure_review_preparation":
        raise ValueError("VASP structure-review preparation ref type mismatch")
    return preparation_ref


def _resolved_image_sources(
    candidate_locator: Sequence[StructureReviewImageSource],
) -> tuple[StructureReviewImageSource, ...]:
    checked_sources = tuple(
        StructureReviewImageSource.model_validate(source.model_dump(mode="python"))
        for source in candidate_locator
    )
    resolved: list[StructureReviewImageSource] = []
    for source in checked_sources:
        if source.raw_source_locator is None:
            raise ValueError("VASP NEB image review requires trusted local structure locators")
        path = Path(source.raw_source_locator).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("VASP NEB image candidate must resolve to a file")
        content = path.read_bytes()
        if not content:
            raise ValueError("VASP NEB image candidate is empty")
        digest = sha256(content).hexdigest()
        if source.expected_sha256 is not None and source.expected_sha256 != digest:
            raise ValueError(f"VASP NEB image hash mismatch:{source.image_id}")
        resolved.append(
            source.model_copy(
                update={
                    "raw_source_locator": str(path),
                    "expected_sha256": digest,
                }
            )
        )
    validated = StructureReviewRequest(
        request_id="vasp-neb-candidate-sequence-validation",
        engine_family=EngineFamily.VASP,
        invocation_kind=StructureReviewInvocationKind.MANUAL,
        raw_source_locators=tuple(cast("str", source.raw_source_locator) for source in resolved),
        image_sources=tuple(resolved),
    )
    return validated.image_sources


def derive_vasp_structure_review_decision(
    *,
    task_graph_ref: DomainRef,
    modeling_decision_ref: DomainRef,
    task_family_decision: VaspTaskFamilyDecision,
    system_model_type: str,
    task_intent: str,
    parent_structure_ref: DomainRef | None = None,
    atom_roles: tuple[tuple[str, tuple[int, ...]], ...] = (),
) -> VaspStructureReviewDecision:
    checked_family = VaspTaskFamilyDecision.model_validate(
        task_family_decision.model_dump(mode="python")
    )
    return VaspStructureReviewDecision(
        task_graph_ref=task_graph_ref,
        modeling_decision_ref=modeling_decision_ref,
        task_family_decision_ref=DomainRef(
            ref_id=checked_family.decision_id,
            ref_type="vasp_task_family_decision",
        ),
        computational_task_family=checked_family.task_family,
        system_model_type=system_model_type,
        geometry_review_profile=_geometry_review_profile(
            checked_family.task_family,
            system_model_type,
        ),
        task_intent=task_intent,
        parent_structure_ref=parent_structure_ref,
        atom_roles=atom_roles,
    )


def _geometry_review_profile(
    task_family: VaspTaskFamily,
    system_model_type: str,
) -> VaspGeometryReviewProfile:
    specialized = {
        VaspTaskFamily.ADSORPTION: VaspGeometryReviewProfile.ADSORPTION,
        VaspTaskFamily.DEFECT: VaspGeometryReviewProfile.DEFECT,
        VaspTaskFamily.NEB: VaspGeometryReviewProfile.NEB,
    }
    if task_family in specialized:
        return specialized[task_family]
    if system_model_type == "slab":
        return VaspGeometryReviewProfile.SLAB
    if system_model_type == "defect":
        return VaspGeometryReviewProfile.DEFECT
    return VaspGeometryReviewProfile.GENERIC


__all__ = [
    "StructureReviewAuthorityContextWriter",
    "StructureReviewPreparer",
    "VaspGeometryReviewProfile",
    "VaspStructureReviewCandidateCoordinator",
    "VaspStructureReviewDecision",
    "VaspStructureReviewLifecycleBinding",
    "VaspStructureReviewLifecycleBlock",
    "VaspStructureReviewLifecycleCompletion",
    "VaspStructureReviewLifecyclePreparation",
    "VaspStructureReviewLifecycleService",
    "VaspStructureReviewLifecycleState",
    "VaspStructureReviewProjectState",
    "VaspStructureReviewTaskContext",
    "content_addressed_vasp_candidate_ref",
    "derive_vasp_structure_review_decision",
]
