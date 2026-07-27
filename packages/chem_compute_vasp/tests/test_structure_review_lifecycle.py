from __future__ import annotations

import importlib
import importlib.util
from hashlib import sha256
from pathlib import Path
from typing import Any

import pytest

import chem_compute_core as core
from chem_compute_core import DomainRef
from chem_compute_vasp import VaspTaskFamily, VaspTaskFamilyDecision

_POSCAR = b"Si\n1.0\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n"
_TASK_REF = DomainRef(
    ref_id="task.vasp.structure-review.fixture",
    ref_type="calculation_task",
)
_TASK_CONTEXT_REF = DomainRef(
    ref_id="structure-review-task-context.fixture",
    ref_type="vasp_structure_review_task_context",
)


class _AuthorityContextWriter:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []

    def write(self, **kwargs: Any) -> DomainRef:
        self.calls.append(kwargs)
        digest = sha256(kwargs["content"].model_dump_json().encode("utf-8")).hexdigest()
        return DomainRef(
            ref_id=f"authority-context.{digest}",
            ref_type="structure_review_authority_context",
        )


class _ReviewPreparer:
    def __init__(self) -> None:
        self.calls: list[Any] = []

    def prepare(self, request: Any) -> Any:
        self.calls.append(request)
        return type(
            "PreparedReview",
            (),
            {
                "preparation_ref": DomainRef(
                    ref_id=f"prepared.{request.request_id}",
                    ref_type="vasp_structure_review_preparation",
                )
            },
        )()


class _ProjectReviewState:
    def __init__(self, *, task_context: Any, task_context_ref: DomainRef) -> None:
        self.task_context = task_context
        self.task_context_ref = task_context_ref
        self.current_state: tuple[DomainRef, Any] | None = None
        self.write_calls: list[dict[str, Any]] = []

    def resolve_task_context(self, task_ref: DomainRef) -> tuple[DomainRef, Any]:
        assert task_ref == self.task_context.task_ref
        return self.task_context_ref, self.task_context

    def read_lifecycle_state(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> tuple[DomainRef, Any] | None:
        assert task_ref == self.task_context.task_ref
        assert task_context_ref == self.task_context_ref
        return self.current_state

    def write_lifecycle_state(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
        state: Any,
        expected_state_ref: DomainRef | None,
    ) -> DomainRef:
        assert task_ref == self.task_context.task_ref
        assert task_context_ref == self.task_context_ref
        current_ref = self.current_state[0] if self.current_state is not None else None
        assert current_ref == expected_state_ref
        state_ref = DomainRef(
            ref_id=f"vasp-structure-review-state.{sha256(state.model_dump_json().encode()).hexdigest()}",
            ref_type="vasp_structure_review_lifecycle_state",
        )
        self.current_state = (state_ref, state)
        self.write_calls.append(
            {
                "task_ref": task_ref,
                "task_context_ref": task_context_ref,
                "state": state,
                "expected_state_ref": expected_state_ref,
            }
        )
        return state_ref

    def resolve_lifecycle_state_by_preparation_ref(
        self,
        preparation_ref: DomainRef,
    ) -> Any | None:
        if self.current_state is None:
            return None
        state_ref, state = self.current_state
        if state.preparation_ref != preparation_ref:
            return None
        return {
            "task_ref": state.task_ref,
            "task_context_ref": state.task_context_ref,
            "lifecycle_state_ref": state_ref,
            "state": state,
        }


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _task_family_decision(task_family: VaspTaskFamily) -> VaspTaskFamilyDecision:
    return VaspTaskFamilyDecision(
        decision_id=f"vasp-task-family.{task_family.value}.v1",
        request_id="vasp-task-family.request.v1",
        task_family=task_family,
        candidate_families=[task_family],
        required_inputs=["task_family", "periodic_structure", "method_profile"],
    )


def test_structure_review_lifecycle_contracts_are_public_vasp_exports() -> None:
    vasp = importlib.import_module("chem_compute_vasp")

    for name in (
        "VaspGeometryReviewProfile",
        "VaspStructureReviewDecision",
        "VaspStructureReviewLifecycleBlock",
        "VaspStructureReviewLifecyclePreparation",
        "VaspStructureReviewLifecycleService",
        "VaspStructureReviewLifecycleState",
        "VaspStructureReviewCandidateCoordinator",
        "VaspStructureReviewTaskContext",
        "content_addressed_vasp_candidate_ref",
        "derive_vasp_structure_review_decision",
    ):
        assert name in vasp.__all__
        assert getattr(vasp, name) is not None


def test_candidate_coordinator_resolves_context_and_previous_state_internally(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    task_ref = _ref("task.vasp.adsorption.fixture", "calculation_task")
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.adsorption.v1", "task_graph"),
        modeling_decision_ref=_ref(
            "modeling-decision.adsorption.v1",
            "modeling_decision",
        ),
        task_family_decision=_task_family_decision(VaspTaskFamily.ADSORPTION),
        system_model_type="slab",
        task_intent="review the approved adsorption candidate",
    )
    task_context = lifecycle.VaspStructureReviewTaskContext.issue(
        task_ref=task_ref,
        task_center_readiness_ref=_ref(
            "task-center-readiness.adsorption.v1",
            "task_center_readiness",
        ),
        task_center_readiness_sha256="a" * 64,
        decision=decision,
    )
    task_context_ref = _ref(
        "structure-review-task-context.adsorption.v1",
        "vasp_structure_review_task_context",
    )
    project_state = _ProjectReviewState(
        task_context=task_context,
        task_context_ref=task_context_ref,
    )
    preparer = _ReviewPreparer()
    coordinator = lifecycle.VaspStructureReviewCandidateCoordinator(
        project_state=project_state,
        lifecycle_service=lifecycle.VaspStructureReviewLifecycleService(
            authority_context_writer=_AuthorityContextWriter(),
            review_preparer=preparer,
        ),
    )

    first = coordinator.candidate_ready(
        task_ref=task_ref,
        candidate_locator=poscar,
    )
    replay = coordinator.candidate_ready(
        task_ref=task_ref,
        candidate_locator=poscar,
    )

    assert project_state.current_state is not None
    assert first.lifecycle_state_ref == project_state.current_state[0]
    assert first.state.task_ref == task_ref
    assert first.state.task_context_ref == task_context_ref
    assert first.state.preparation_ref == first.preparation.preparation_ref
    assert first.authority_context.review_profile == "adsorption"
    assert replay.idempotent_replay is True
    assert replay.lifecycle_state_ref == first.lifecycle_state_ref
    assert len(preparer.calls) == 1
    assert len(project_state.write_calls) == 1


def test_relaxation_slab_derives_slab_review_profile_not_runtime_generic() -> None:
    module_name = "chem_compute_vasp.structure_review_lifecycle"
    assert importlib.util.find_spec(module_name) is not None, (
        "VASP candidate structure-review lifecycle module is required"
    )
    lifecycle = importlib.import_module(module_name)

    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.relax-slab.v1", "task_graph"),
        modeling_decision_ref=_ref("modeling-decision.relax-slab.v1", "modeling_decision"),
        task_family_decision=_task_family_decision(VaspTaskFamily.RELAXATION),
        system_model_type="slab",
        task_intent="relax the approved surface slab geometry",
        parent_structure_ref=_ref("structure.bulk-parent.v1", "canonical_structure"),
    )

    assert decision.computational_task_family == VaspTaskFamily.RELAXATION
    assert decision.geometry_review_profile.value == "slab"


@pytest.mark.parametrize(
    ("task_family", "system_model_type", "expected_profile"),
    [
        (VaspTaskFamily.ADSORPTION, "slab", "adsorption"),
        (VaspTaskFamily.DEFECT, "defect", "defect"),
        (VaspTaskFamily.NEB, "periodic", "neb"),
    ],
)
def test_specialized_task_family_selects_specialized_geometry_review_profile(
    task_family: VaspTaskFamily,
    system_model_type: str,
    expected_profile: str,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")

    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref(f"task-graph.{task_family.value}.v1", "task_graph"),
        modeling_decision_ref=_ref(
            f"modeling-decision.{task_family.value}.v1", "modeling_decision"
        ),
        task_family_decision=_task_family_decision(task_family),
        system_model_type=system_model_type,
        task_intent=f"review the {task_family.value} candidate",
    )

    assert decision.computational_task_family == task_family
    assert decision.geometry_review_profile.value == expected_profile


def test_candidate_creation_automatically_prepares_authority_bound_review(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    assert hasattr(lifecycle, "VaspStructureReviewLifecycleService")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.auto-review.v1", "task_graph"),
        modeling_decision_ref=_ref("modeling-decision.auto-review.v1", "modeling_decision"),
        task_family_decision=_task_family_decision(VaspTaskFamily.RELAXATION),
        system_model_type="slab",
        task_intent="relax the approved surface slab geometry",
        parent_structure_ref=_ref("structure.bulk-parent.v1", "canonical_structure"),
    )
    writer = _AuthorityContextWriter()
    preparer = _ReviewPreparer()
    service = lifecycle.VaspStructureReviewLifecycleService(
        authority_context_writer=writer,
        review_preparer=preparer,
    )

    result = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
    )

    expected_sha256 = sha256(_POSCAR).hexdigest()
    assert result.blockers == ()
    assert result.state.candidate_sha256 == expected_sha256
    assert result.authority_context.input_candidate_sha256 == expected_sha256
    assert result.authority_context.review_profile == "slab"
    assert result.request.invocation_kind.value == "pre_submit"
    assert result.request.authority_context_ref == result.authority_context_ref
    assert result.request.review_subject_locator == str(poscar.resolve())
    assert result.request.input_candidate_locator == str(poscar.resolve())
    assert dict(result.request.caller_claims) == {
        "review_profile": "slab",
        "task_family": "relaxation",
    }
    assert writer.calls[0]["object_type"] == "structure_review_authority_context"
    assert preparer.calls == [result.request]
    assert result.preparation.preparation_ref == result.state.preparation_ref


def test_content_addressed_candidate_ref_is_derived_from_candidate_bytes(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.content-address.v1", "task_graph"),
        modeling_decision_ref=_ref(
            "modeling-decision.content-address.v1",
            "modeling_decision",
        ),
        task_family_decision=_task_family_decision(VaspTaskFamily.STATIC),
        system_model_type="periodic",
        task_intent="review the approved periodic candidate",
    )
    service = lifecycle.VaspStructureReviewLifecycleService(
        authority_context_writer=_AuthorityContextWriter(),
        review_preparer=_ReviewPreparer(),
    )

    result = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
    )

    assert result.state.candidate_ref == lifecycle.content_addressed_vasp_candidate_ref(
        sha256(_POSCAR).hexdigest()
    )


def test_candidate_byte_change_requeues_review_and_supersedes_old_receipt(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.requeue.v1", "task_graph"),
        modeling_decision_ref=_ref("modeling-decision.requeue.v1", "modeling_decision"),
        task_family_decision=_task_family_decision(VaspTaskFamily.STATIC),
        system_model_type="periodic",
        task_intent="run a static calculation for the periodic structure",
    )
    writer = _AuthorityContextWriter()
    preparer = _ReviewPreparer()
    service = lifecycle.VaspStructureReviewLifecycleService(
        authority_context_writer=writer,
        review_preparer=preparer,
    )
    first = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
    )
    old_receipt_ref = _ref("structure-review.receipt.old", "structure_review_receipt")
    previous_state = first.state.model_copy(update={"review_receipt_refs": (old_receipt_ref,)})

    changed_poscar = _POSCAR.replace(b"5 0 0", b"6 0 0", 1)
    poscar.write_bytes(changed_poscar)
    second = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
        previous_state=previous_state,
    )

    assert second.state.candidate_sha256 == sha256(changed_poscar).hexdigest()
    assert second.state.candidate_sha256 != previous_state.candidate_sha256
    assert second.request.request_id != first.request.request_id
    assert second.superseded_review_receipt_refs == (old_receipt_ref,)
    assert len(preparer.calls) == 2
    assert previous_state.review_receipt_refs == (old_receipt_ref,)


def test_neb_single_structure_fails_closed_before_review_preparation(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.neb.v1", "task_graph"),
        modeling_decision_ref=_ref("modeling-decision.neb.v1", "modeling_decision"),
        task_family_decision=_task_family_decision(VaspTaskFamily.NEB),
        system_model_type="periodic",
        task_intent="review the ordered NEB image path",
    )
    writer = _AuthorityContextWriter()
    preparer = _ReviewPreparer()
    service = lifecycle.VaspStructureReviewLifecycleService(
        authority_context_writer=writer,
        review_preparer=preparer,
    )

    result = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
    )

    assert isinstance(result, lifecycle.VaspStructureReviewLifecycleBlock)
    assert result.blockers == ("multi_structure_review_required",)
    assert result.candidate_sha256 == sha256(_POSCAR).hexdigest()
    assert writer.calls == []
    assert preparer.calls == []


def test_neb_ordered_image_sequence_automatically_prepares_one_authority_bound_review(
    tmp_path: Path,
) -> None:
    assert hasattr(core, "StructureReviewImageSource")
    structure_review_image_source = core.StructureReviewImageSource
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    images = []
    for image_id, role, coordinate in (
        ("00", "initial", "0.00 0 0"),
        ("01", "internal", "0.10 0 0"),
        ("02", "final", "0.20 0 0"),
    ):
        path = tmp_path / image_id / "POSCAR"
        path.parent.mkdir()
        path.write_bytes(_POSCAR.replace(b"0 0 0", coordinate.encode("ascii")))
        images.append(
            structure_review_image_source(
                image_id=image_id,
                role=role,
                raw_source_locator=str(path),
            )
        )
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.neb-sequence.v1", "task_graph"),
        modeling_decision_ref=_ref(
            "modeling-decision.neb-sequence.v1",
            "modeling_decision",
        ),
        task_family_decision=_task_family_decision(VaspTaskFamily.NEB),
        system_model_type="periodic",
        task_intent="review the ordered NEB image path",
    )
    writer = _AuthorityContextWriter()
    preparer = _ReviewPreparer()
    service = lifecycle.VaspStructureReviewLifecycleService(
        authority_context_writer=writer,
        review_preparer=preparer,
    )

    result = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=tuple(images),
        decision=decision,
    )

    expected_sources = tuple(
        item.model_copy(
            update={
                "raw_source_locator": str(Path(item.raw_source_locator).resolve()),
                "expected_sha256": sha256(Path(item.raw_source_locator).read_bytes()).hexdigest(),
            }
        )
        for item in images
    )
    assert not isinstance(result, lifecycle.VaspStructureReviewLifecycleBlock)
    assert result.blockers == ()
    assert result.authority_context.review_profile == "neb"
    assert result.request.review_subject_locator is None
    assert result.request.input_candidate_locator is None
    assert result.request.image_sources == expected_sources
    assert result.request.raw_source_locators == tuple(
        item.raw_source_locator for item in expected_sources
    )
    assert result.authority_context.review_subject_sha256 == result.state.candidate_sha256
    assert result.authority_context.input_candidate_sha256 == result.state.candidate_sha256
    assert preparer.calls == [result.request]
    assert len(writer.calls) == 1


def test_identical_candidate_and_authority_reuses_existing_review_preparation(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.idempotent.v1", "task_graph"),
        modeling_decision_ref=_ref("modeling-decision.idempotent.v1", "modeling_decision"),
        task_family_decision=_task_family_decision(VaspTaskFamily.STATIC),
        system_model_type="periodic",
        task_intent="run a static calculation for the approved periodic structure",
    )
    writer = _AuthorityContextWriter()
    preparer = _ReviewPreparer()
    service = lifecycle.VaspStructureReviewLifecycleService(
        authority_context_writer=writer,
        review_preparer=preparer,
    )
    first = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
    )
    receipt_ref = _ref(
        "structure-review.receipt.idempotent",
        "structure_review_receipt",
    )
    previous_state = first.state.model_copy(update={"review_receipt_refs": (receipt_ref,)})

    replay = service.prepare_candidate(
        task_ref=_TASK_REF,
        task_context_ref=_TASK_CONTEXT_REF,
        candidate_locator=poscar,
        decision=decision,
        previous_state=previous_state,
    )

    assert replay.idempotent_replay is True
    assert replay.preparation is None
    assert replay.request.request_id == first.request.request_id
    assert replay.state == previous_state
    assert replay.superseded_review_receipt_refs == ()
    assert len(writer.calls) == 2
    assert len(preparer.calls) == 1


def test_candidate_coordinator_records_final_receipt_in_current_lifecycle_state(
    tmp_path: Path,
) -> None:
    lifecycle = importlib.import_module("chem_compute_vasp.structure_review_lifecycle")
    poscar = tmp_path / "POSCAR"
    poscar.write_bytes(_POSCAR)
    task_ref = _ref("task.vasp.receipt-writeback.fixture", "calculation_task")
    decision = lifecycle.derive_vasp_structure_review_decision(
        task_graph_ref=_ref("task-graph.receipt-writeback.v1", "task_graph"),
        modeling_decision_ref=_ref(
            "modeling-decision.receipt-writeback.v1",
            "modeling_decision",
        ),
        task_family_decision=_task_family_decision(VaspTaskFamily.STATIC),
        system_model_type="periodic",
        task_intent="review the current periodic candidate",
    )
    task_context = lifecycle.VaspStructureReviewTaskContext.issue(
        task_ref=task_ref,
        task_center_readiness_ref=_ref(
            "task-center-readiness.receipt-writeback.v1",
            "task_center_readiness",
        ),
        task_center_readiness_sha256="b" * 64,
        decision=decision,
    )
    project_state = _ProjectReviewState(
        task_context=task_context,
        task_context_ref=_ref(
            "structure-review-task-context.receipt-writeback.v1",
            "vasp_structure_review_task_context",
        ),
    )
    coordinator = lifecycle.VaspStructureReviewCandidateCoordinator(
        project_state=project_state,
        lifecycle_service=lifecycle.VaspStructureReviewLifecycleService(
            authority_context_writer=_AuthorityContextWriter(),
            review_preparer=_ReviewPreparer(),
        ),
    )
    prepared = coordinator.candidate_ready(
        task_ref=task_ref,
        candidate_locator=poscar,
    )
    receipt_ref = _ref(
        "structure-review.receipt.writeback",
        "structure_review_receipt",
    )

    completed = coordinator.record_review_receipt(
        preparation_ref=prepared.state.preparation_ref,
        review_receipt_ref=receipt_ref,
    )

    assert completed is not None
    assert completed.review_receipt_ref == receipt_ref
    assert completed.state.review_receipt_refs == (receipt_ref,)
    assert completed.lifecycle_state_ref != prepared.lifecycle_state_ref
    assert project_state.current_state == (
        completed.lifecycle_state_ref,
        completed.state,
    )

    replay = coordinator.record_review_receipt(
        preparation_ref=prepared.state.preparation_ref,
        review_receipt_ref=receipt_ref,
    )

    assert replay is not None
    assert replay.idempotent_replay is True
    assert replay.lifecycle_state_ref == completed.lifecycle_state_ref
