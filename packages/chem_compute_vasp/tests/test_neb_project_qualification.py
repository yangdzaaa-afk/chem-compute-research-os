from __future__ import annotations

import importlib
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from importlib.metadata import version as distribution_version
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_core.contracts import DomainRef, GateResult, GateStatus, Severity
from chem_compute_core.structure_review import (
    StructureReviewOutcome,
    StructureReviewPathEvidenceBinding,
    StructureReviewReceipt,
    canonical_model_sha256,
)
from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebBarrierQualificationProfile,
    VaspNebStructureReviewQualificationBinding,
)
from chem_compute_vasp.neb_project_qualification import (
    PymatgenNebAnalysisAdapter,
    SignedStoreVaspNebQualificationAuthority,
    VaspNebExpectedProjectFile,
    VaspNebFullArtifactAnalysis,
    VaspNebProjectQualificationError,
    VaspNebProjectQualificationResult,
    VaspNebProjectQualificationService,
    VaspNebQualificationAuthorityBinding,
    VaspNebQualificationTaskContext,
)
from chem_compute_vasp.neb_structure_review import (
    VaspNebAdjacentStepMetric,
    VaspNebImageMetric,
    VaspNebPathEvidence,
)
from chem_compute_vasp.scientific_gates import VaspMethodProfileBinding
from chem_compute_vasp.structure_review_lifecycle import VaspStructureReviewLifecycleState
from pydantic import BaseModel

_NOW = datetime(2026, 7, 27, 3, 0, tzinfo=UTC)
_PYMATGEN_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "chem_compute_vasp"
    / "reference_fixtures"
    / "neb_project_qualification"
)
_TASK_REF = DomainRef(ref_id="task.vasp.neb.project-fixture", ref_type="calculation_task")
_CANDIDATE_REF = DomainRef(
    ref_id="vasp-neb-candidate.project-fixture",
    ref_type="vasp_input_candidate",
)
_METHOD_PROFILE = VaspMethodProfileBinding(
    profile_id="vasp.neb.fixture",
    profile_version="1",
    profile_sha256="1" * 64,
)
_INCAR = """SYSTEM = NEB fixture
IMAGES = 1
ISIF = 2
IBRION = 3
IOPT = 3
LCLIMB = .TRUE.
SPRING = -5
POTIM = 0
LWAVE = .FALSE.
LCHARG = .FALSE.
"""
_POSCAR = """H diffusion image
1.0
4.0 0.0 0.0
0.0 4.0 0.0
0.0 0.0 4.0
H
1
Direct
0.25 0.25 0.25
"""


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _gate(gate_id: str) -> GateResult:
    return GateResult(
        gate_id=gate_id,
        status=GateStatus.PASS,
        severity=Severity.INFO,
        message="passed",
        evidence_refs=[f"evidence.{gate_id}"],
        blockers=[],
    )


def _oszicar(energy: float) -> str:
    return f"   7 F= {energy: .8E} E0= {energy: .8E}  d E =-.10E-02\n"


def _outcar(energy: float, force: float) -> str:
    return f"""vasp.6.4.3
 POSITION                                       TOTAL-FORCE (eV/Angst)
 -----------------------------------------------------------------------------------
 0.0 0.0 0.0 {force:.6f} 0.0 0.0
 total drift: 0.0 0.0 0.0
 free  energy   TOTEN  =       {energy:.8f} eV
 reached required accuracy - stopping structural energy minimisation
"""


def _write_project(project_root: Path) -> Path:
    neb_root = project_root / "calculations" / "neb-001"
    neb_root.mkdir(parents=True)
    (neb_root / "INCAR").write_text(_INCAR, encoding="utf-8")
    for image_id, energy, force in (
        ("00", -10.0, 0.0),
        ("01", -9.2, 0.03),
        ("02", -9.8, 0.0),
    ):
        image_root = neb_root / image_id
        image_root.mkdir()
        (image_root / "POSCAR").write_text(_POSCAR, encoding="utf-8")
        if image_id == "01":
            (image_root / "CONTCAR").write_text(_POSCAR, encoding="utf-8")
        (image_root / "OSZICAR").write_text(_oszicar(energy), encoding="utf-8")
        (image_root / "OUTCAR").write_text(_outcar(energy, force), encoding="utf-8")
    return neb_root


def _expected_files(neb_root: Path) -> tuple[VaspNebExpectedProjectFile, ...]:
    paths = [neb_root / "INCAR"]
    for image_id in ("00", "01", "02"):
        image_root = neb_root / image_id
        paths.extend(image_root / name for name in ("POSCAR", "OSZICAR", "OUTCAR"))
        if image_id == "01":
            paths.append(image_root / "CONTCAR")
    return tuple(
        VaspNebExpectedProjectFile(
            relative_path=path.relative_to(neb_root).as_posix(),
            content_sha256=sha256(path.read_bytes()).hexdigest(),
            size_bytes=path.stat().st_size,
        )
        for path in paths
    )


def _qualification_profile() -> VaspNebBarrierQualificationProfile:
    return _qualification_profile_for_backends(("pymatgen.neb-analysis",))


def _qualification_profile_for_backends(
    allowed_analysis_backends: tuple[str, ...],
) -> VaspNebBarrierQualificationProfile:
    return VaspNebBarrierQualificationProfile.issue(
        profile_id="vasp.neb.fixture",
        profile_version="1",
        method_profile=_METHOD_PROFILE,
        minimum_total_images=3,
        maximum_tangent_force_ev_per_ang=0.05,
        maximum_observed_cartesian_force_ev_per_ang=0.05,
        maximum_adjacent_energy_jump_ev=1.0,
        require_internal_required_accuracy=True,
        require_climbing_image=True,
        require_internal_energy_peak=True,
        allow_structure_review_warnings=False,
        allowed_analysis_backends=allowed_analysis_backends,
    )


def _authority_binding(name: str, ref_type: str) -> VaspNebQualificationAuthorityBinding:
    return VaspNebQualificationAuthorityBinding(
        object_ref=_ref(f"{name}.fixture", ref_type),
        content_sha256=sha256(name.encode("ascii")).hexdigest(),
    )


def _path_evidence() -> VaspNebPathEvidence:
    image_ids = ("00", "01", "02")
    return VaspNebPathEvidence.issue(
        profile_ref=_ref("vasp.neb.structure-review@1", "structure_review_profile"),
        profile_version="1",
        sequence_semantic_sha256="2" * 64,
        image_ids=image_ids,
        image_metrics=tuple(
            VaspNebImageMetric(image_id=image_id, minimum_distance_angstrom=1.0)
            for image_id in image_ids
        ),
        adjacent_steps=(
            VaspNebAdjacentStepMetric(
                from_image_id="00",
                to_image_id="01",
                max_mic_displacement_angstrom=0.2,
                mean_mic_displacement_angstrom=0.1,
            ),
            VaspNebAdjacentStepMetric(
                from_image_id="01",
                to_image_id="02",
                max_mic_displacement_angstrom=0.2,
                mean_mic_displacement_angstrom=0.1,
            ),
        ),
    )


def _context(
    neb_root: Path,
    *,
    qualification_profile: VaspNebBarrierQualificationProfile | None = None,
    rmsd_limit_angstrom: float = 0.5,
    relative_neb_root: str = "calculations/neb-001",
) -> VaspNebQualificationTaskContext:
    return VaspNebQualificationTaskContext.issue(
        task_ref=_TASK_REF,
        research_decision_package=_authority_binding(
            "research-decision-package", "research_decision_package"
        ),
        method_decision=_authority_binding("method-decision", "method_decision"),
        modeling_decision=_authority_binding("modeling-decision", "modeling_decision"),
        parameter_decision_sets=(
            _authority_binding("parameter-decision-set", "parameter_decision_set"),
        ),
        task_graph=_authority_binding("task-graph", "task_graph"),
        structure_review_task_context_ref=_ref(
            "vasp-structure-review-context.neb.fixture",
            "vasp_structure_review_task_context",
        ),
        structure_review_candidate_ref=_CANDIDATE_REF,
        structure_review_candidate_sha256="5" * 64,
        input_set_ref=_ref("vasp-neb-input.fixture", "materialized_input_bundle"),
        input_set_sha256="4" * 64,
        method_profile=_METHOD_PROFILE,
        qualification_profile=qualification_profile or _qualification_profile(),
        neb_root=relative_neb_root,
        image_ids=("00", "01", "02"),
        expected_files=_expected_files(neb_root),
        input_consistency_gate=_gate("vasp.neb.input"),
        parameter_reason_gate=_gate("vasp.neb.parameter-reasons"),
        rmsd_limit_angstrom=rmsd_limit_angstrom,
        spacing_cv_limit=0.25,
        path_force_limit_ev_per_ang=0.05,
        maximum_file_count=16,
        maximum_total_bytes=1_000_000,
        evaluated_at=_NOW,
    )


class _Authority:
    def __init__(
        self,
        context: VaspNebQualificationTaskContext,
        path_evidence: VaspNebPathEvidence,
    ) -> None:
        self.context = context
        self.context_ref = _ref(context.context_id, "vasp_neb_qualification_task_context")
        self.path_evidence = path_evidence
        self.review_binding = VaspNebStructureReviewQualificationBinding.issue(
            receipt_ref=_ref("structure-review.neb.fixture", "structure_review_receipt"),
            receipt_sha256="3" * 64,
            outcome="pass",
            issued_at=_NOW - timedelta(minutes=5),
            valid_until=_NOW + timedelta(days=1),
            path_evidence_ref=_ref(path_evidence.evidence_id, "vasp_neb_path_evidence"),
            path_evidence_sha256=path_evidence.content_sha256,
            image_ids=path_evidence.image_ids,
            sequence_semantic_sha256=path_evidence.sequence_semantic_sha256,
        )
        self.artifacts: dict[tuple[str, str], bytes] = {}
        self.evidence: dict[tuple[str, str], BaseModel] = {}
        self.latest_result_ref: DomainRef | None = None

    def resolve_neb_qualification_context(
        self,
        task_ref: DomainRef,
    ) -> tuple[DomainRef, VaspNebQualificationTaskContext]:
        assert task_ref == self.context.task_ref
        return self.context_ref, self.context

    def resolve_current_neb_structure_review(
        self,
        *,
        task_ref: DomainRef,
        structure_review_task_context_ref: DomainRef,
        structure_review_candidate_ref: DomainRef,
        structure_review_candidate_sha256: str,
    ) -> tuple[VaspNebPathEvidence, VaspNebStructureReviewQualificationBinding]:
        assert task_ref == self.context.task_ref
        assert structure_review_task_context_ref == self.context.structure_review_task_context_ref
        assert structure_review_candidate_ref == self.context.structure_review_candidate_ref
        assert structure_review_candidate_sha256 == self.context.structure_review_candidate_sha256
        return self.path_evidence, self.review_binding

    def write_neb_artifact(
        self,
        *,
        content: bytes,
        object_type: str,
        media_type: str,
        producer_ref: str,
    ) -> DomainRef:
        del media_type, producer_ref
        digest = sha256(content).hexdigest()
        ref = _ref(f"neb-artifact.{object_type}.{digest}", object_type)
        self.artifacts.setdefault((ref.ref_type, ref.ref_id), content)
        return ref

    def read_neb_artifact_bytes(self, artifact_ref: DomainRef) -> bytes:
        return self.artifacts[(artifact_ref.ref_type, artifact_ref.ref_id)]

    def write_neb_evidence(
        self,
        *,
        content: BaseModel,
        object_type: str,
    ) -> DomainRef:
        digest = canonical_model_sha256(content)
        ref = _ref(f"neb-evidence.{object_type}.{digest}", object_type)
        self.evidence.setdefault((ref.ref_type, ref.ref_id), content)
        return ref

    def resolve_neb_evidence(
        self,
        ref: DomainRef,
        model_type: type[BaseModel],
    ) -> BaseModel:
        stored = self.evidence[(ref.ref_type, ref.ref_id)]
        return model_type.model_validate(stored.model_dump(mode="python"))

    def read_latest_neb_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> DomainRef | None:
        assert task_ref == self.context.task_ref
        assert qualification_context_ref == self.context_ref
        return self.latest_result_ref

    def compare_and_set_latest_neb_result_ref(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
        expected_result_ref: DomainRef | None,
        new_result_ref: DomainRef,
    ) -> None:
        assert task_ref == self.context.task_ref
        assert qualification_context_ref == self.context_ref
        assert self.latest_result_ref == expected_result_ref
        self.latest_result_ref = new_result_ref


class _Analyzer:
    backend_id = "pymatgen.neb-analysis"
    backend_version = "2026.5.4"

    def __init__(self) -> None:
        self.calls: list[tuple[Path, tuple[str, ...]]] = []

    def analyze(
        self,
        neb_root: Path,
        image_ids: tuple[str, ...],
    ) -> VaspNebFullArtifactAnalysis:
        self.calls.append((neb_root, image_ids))
        return VaspNebFullArtifactAnalysis(
            backend_id=self.backend_id,
            backend_version=self.backend_version,
            reaction_coordinates_angstrom=(0.0, 0.5, 1.0),
            energies_ev=(-10.0, -9.2, -9.8),
            tangent_forces_ev_per_ang=(0.0, 0.02, 0.0),
        )


class _MutatingAnalyzer(_Analyzer):
    def __init__(self, path: Path) -> None:
        super().__init__()
        self._path = path

    def analyze(
        self,
        neb_root: Path,
        image_ids: tuple[str, ...],
    ) -> VaspNebFullArtifactAnalysis:
        result = super().analyze(neb_root, image_ids)
        self._path.write_bytes(self._path.read_bytes() + b"changed")
        return result


class _CorruptReadbackAuthority(_Authority):
    def read_neb_artifact_bytes(self, artifact_ref: DomainRef) -> bytes:
        return super().read_neb_artifact_bytes(artifact_ref) + b"corrupt"


class _BrokenReviewAuthority(_Authority):
    def resolve_current_neb_structure_review(
        self,
        *,
        task_ref: DomainRef,
        structure_review_task_context_ref: DomainRef,
        structure_review_candidate_ref: DomainRef,
        structure_review_candidate_sha256: str,
    ) -> tuple[VaspNebPathEvidence, VaspNebStructureReviewQualificationBinding]:
        del (
            task_ref,
            structure_review_task_context_ref,
            structure_review_candidate_ref,
            structure_review_candidate_sha256,
        )
        raise RuntimeError("authority unavailable")


class _SignedStoreFixture:
    def __init__(
        self,
        context: VaspNebQualificationTaskContext,
        path_evidence: VaspNebPathEvidence,
    ) -> None:
        self.objects: dict[tuple[str, str], BaseModel] = {}
        self.task_context_ref = _ref(
            context.structure_review_task_context_ref.ref_id,
            "vasp_structure_review_task_context",
        )
        self.qualification_context_ref: DomainRef | None = None
        self.path_content_sha256_override: str | None = None
        self.path_ref = _ref(
            "structure-review-evidence.vasp_neb_path_evidence."
            f"{canonical_model_sha256(path_evidence)}",
            "vasp_neb_path_evidence",
        )
        self.receipt_ref = _ref("structure-review.neb.current", "structure_review_receipt")
        self.state_ref = _ref(
            "vasp-structure-review-state.neb.current",
            "vasp_structure_review_lifecycle_state",
        )
        path_binding = StructureReviewPathEvidenceBinding.model_construct(
            evidence_envelope_ref=_ref("resolved-evidence.fixture", "resolved_evidence"),
            evidence_envelope_sha256="6" * 64,
            object_ref=self.path_ref,
            object_type="vasp_neb_path_evidence",
            schema_id="schema.vasp_neb_path_evidence",
            schema_version="1.0.0",
            content_sha256=canonical_model_sha256(path_evidence),
            image_ids=path_evidence.image_ids,
            sequence_semantic_sha256=path_evidence.sequence_semantic_sha256,
            fresh_until=_NOW + timedelta(days=1),
        )
        receipt = StructureReviewReceipt.model_construct(
            receipt_id=self.receipt_ref.ref_id,
            content_sha256="7" * 64,
            resolved_request=SimpleNamespace(
                input_candidate_ref=context.structure_review_candidate_ref,
                input_candidate_sha256=context.structure_review_candidate_sha256,
            ),
            path_evidence_bindings=(path_binding,),
            outcome=StructureReviewOutcome.PASS,
            issued_at=_NOW - timedelta(minutes=5),
            valid_until=_NOW + timedelta(days=1),
        )
        state = VaspStructureReviewLifecycleState(
            task_ref=context.task_ref,
            task_context_ref=self.task_context_ref,
            candidate_ref=context.structure_review_candidate_ref,
            candidate_sha256=context.structure_review_candidate_sha256,
            request_id="structure-review-request.neb.current",
            authority_context_ref=_ref(
                "structure-review-authority.neb.current",
                "structure_review_authority_context",
            ),
            preparation_ref=_ref(
                "vasp-structure-review-preparation.neb.current",
                "vasp_structure_review_preparation",
            ),
            review_receipt_refs=(self.receipt_ref,),
        )
        self.objects[(self.path_ref.ref_type, self.path_ref.ref_id)] = path_evidence
        self.objects[(self.receipt_ref.ref_type, self.receipt_ref.ref_id)] = receipt
        self.objects[(self.state_ref.ref_type, self.state_ref.ref_id)] = state

    def write(self, *, content: BaseModel, object_type: str, **_: object) -> DomainRef:
        digest = canonical_model_sha256(content)
        ref = _ref(f"signed-store.{object_type}.{digest}", object_type)
        self.objects[(ref.ref_type, ref.ref_id)] = content
        return ref

    def bind_neb_qualification_context(
        self,
        *,
        task_ref: DomainRef,
        qualification_context_ref: DomainRef,
    ) -> None:
        assert task_ref == _TASK_REF
        self.qualification_context_ref = qualification_context_ref

    def resolve_neb_qualification_context_ref(self, task_ref: DomainRef) -> DomainRef:
        assert task_ref == _TASK_REF
        assert self.qualification_context_ref is not None
        return self.qualification_context_ref

    def resolve(self, ref: DomainRef, expected_type: str, _: str):
        assert ref.ref_type == expected_type
        content = self.objects[(ref.ref_type, ref.ref_id)]
        return SimpleNamespace(
            content=content,
            content_sha256=(
                self.path_content_sha256_override or canonical_model_sha256(content)
                if isinstance(content, VaspNebPathEvidence)
                else "0" * 64
            ),
        )

    def resolve_task_context_ref(self, task_ref: DomainRef) -> DomainRef:
        assert task_ref == _TASK_REF
        return self.task_context_ref

    def read_lifecycle_state_ref(
        self,
        *,
        task_ref: DomainRef,
        task_context_ref: DomainRef,
    ) -> DomainRef:
        assert task_ref == _TASK_REF
        assert task_context_ref == self.task_context_ref
        return self.state_ref


def test_signed_store_authority_resolves_current_review_and_path_evidence(
    tmp_path: Path,
) -> None:
    neb_root = _write_project(tmp_path / "calculation-project")
    context = _context(neb_root)
    path_evidence = _path_evidence()
    store = _SignedStoreFixture(context, path_evidence)
    authority = SignedStoreVaspNebQualificationAuthority(store)

    context_ref = authority.register_neb_qualification_context(context)
    resolved_ref, resolved_context = authority.resolve_neb_qualification_context(_TASK_REF)
    resolved_path, review_binding = authority.resolve_current_neb_structure_review(
        task_ref=_TASK_REF,
        structure_review_task_context_ref=context.structure_review_task_context_ref,
        structure_review_candidate_ref=context.structure_review_candidate_ref,
        structure_review_candidate_sha256=context.structure_review_candidate_sha256,
    )

    assert resolved_ref == context_ref
    assert resolved_context == context
    assert resolved_path == path_evidence
    assert review_binding.receipt_ref == store.receipt_ref
    assert review_binding.path_evidence_ref == _ref(
        path_evidence.evidence_id,
        "vasp_neb_path_evidence",
    )
    assert review_binding.path_evidence_sha256 == path_evidence.content_sha256


@pytest.mark.parametrize(
    ("drift", "expected_blocker"),
    (
        ("task_context", "neb_structure_review_context_changed"),
        ("candidate", "neb_structure_review_candidate_changed"),
        ("path_evidence", "neb_path_evidence_binding_mismatch"),
    ),
)
def test_signed_store_authority_rejects_current_review_drift(
    tmp_path: Path,
    drift: str,
    expected_blocker: str,
) -> None:
    neb_root = _write_project(tmp_path / "calculation-project")
    context = _context(neb_root)
    path_evidence = _path_evidence()
    store = _SignedStoreFixture(context, path_evidence)
    authority = SignedStoreVaspNebQualificationAuthority(store)
    if drift == "task_context":
        store.task_context_ref = _ref(
            "vasp-structure-review-context.neb.changed",
            "vasp_structure_review_task_context",
        )
    elif drift == "candidate":
        state = store.objects[(store.state_ref.ref_type, store.state_ref.ref_id)]
        store.objects[(store.state_ref.ref_type, store.state_ref.ref_id)] = state.model_copy(
            update={"candidate_sha256": "8" * 64}
        )
    else:
        store.path_content_sha256_override = "9" * 64

    with pytest.raises(VaspNebProjectQualificationError) as exc_info:
        authority.resolve_current_neb_structure_review(
            task_ref=_TASK_REF,
            structure_review_task_context_ref=context.structure_review_task_context_ref,
            structure_review_candidate_ref=context.structure_review_candidate_ref,
            structure_review_candidate_sha256=context.structure_review_candidate_sha256,
        )

    assert exc_info.value.blocker == expected_blocker


def test_pymatgen_adapter_replays_traceable_official_neb_fixture() -> None:
    analysis = PymatgenNebAnalysisAdapter().analyze(
        _PYMATGEN_FIXTURE,
        ("00", "01", "02"),
    )

    assert analysis.backend_id == "pymatgen.analysis.transition_state.NEBAnalysis"
    assert analysis.backend_version == distribution_version("pymatgen")
    assert analysis.reaction_coordinates_angstrom == pytest.approx(
        (0.0, 1.3957038208243058, 2.792027063255357)
    )
    assert analysis.energies_ev == pytest.approx((-255.97992669, -255.65472488, -255.98097765))
    assert analysis.tangent_forces_ev_per_ang == pytest.approx((0.0, 0.007216, 0.0))


def test_project_service_qualifies_from_task_ref_and_persists_replay(
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    path_evidence = _path_evidence()
    authority = _Authority(context, path_evidence)
    analyzer = _Analyzer()
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=analyzer,
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "internal_review_candidate", result.blockers
    assert result.qualification is not None
    assert result.qualification.forward_barrier_ev == pytest.approx(0.8)
    assert result.qualification.scientific_success is False
    assert result.request_ref is not None
    assert result.qualification_ref is not None
    assert result.full_artifact_readback_verified is True
    assert analyzer.calls == [(neb_root, ("00", "01", "02"))]
    assert authority.latest_result_ref is not None
    persisted = authority.resolve_neb_evidence(
        authority.latest_result_ref,
        VaspNebProjectQualificationResult,
    )
    assert persisted == result

    replay = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_Analyzer(),
    ).qualify(_TASK_REF)

    assert replay == result
    assert authority.latest_result_ref is not None


def test_project_service_qualifies_complete_official_pymatgen_fixture() -> None:
    profile = _qualification_profile_for_backends((PymatgenNebAnalysisAdapter.backend_id,))
    context = _context(
        _PYMATGEN_FIXTURE,
        qualification_profile=profile,
        rmsd_limit_angstrom=2.0,
        relative_neb_root=_PYMATGEN_FIXTURE.name,
    )
    authority = _Authority(context, _path_evidence())
    service = VaspNebProjectQualificationService(
        project_root=_PYMATGEN_FIXTURE.parent,
        authority=authority,
        analyzer=PymatgenNebAnalysisAdapter(),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "internal_review_candidate", result.blockers
    assert result.qualification is not None
    assert result.qualification.forward_barrier_ev == pytest.approx(0.32520181)
    assert result.qualification.scientific_success is False
    assert result.full_artifact_readback_verified is True
    assert len(result.artifact_refs) == 11
    assert authority.latest_result_ref is not None


@pytest.mark.parametrize(
    ("mutation", "expected_blocker"),
    (
        ("missing_file", "neb_required_file_missing"),
        ("extra_image", "neb_image_directory_set_mismatch"),
        ("hash_drift", "neb_file_hash_mismatch"),
    ),
)
def test_project_service_persists_project_snapshot_blocks(
    tmp_path: Path,
    mutation: str,
    expected_blocker: str,
) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    if mutation == "missing_file":
        (neb_root / "01" / "OUTCAR").unlink()
    elif mutation == "extra_image":
        (neb_root / "03").mkdir()
    else:
        path = neb_root / "01" / "OSZICAR"
        content = path.read_bytes()
        path.write_bytes(content[:-1] + bytes([content[-1] ^ 1]))
    authority = _Authority(context, _path_evidence())
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_Analyzer(),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "blocked"
    assert result.blockers == (expected_blocker,)
    assert authority.latest_result_ref is not None
    assert (
        authority.resolve_neb_evidence(
            authority.latest_result_ref,
            VaspNebProjectQualificationResult,
        )
        == result
    )


def test_project_service_persists_analysis_time_file_drift(tmp_path: Path) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    authority = _Authority(context, _path_evidence())
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_MutatingAnalyzer(neb_root / "01" / "OUTCAR"),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "blocked"
    assert result.blockers == ("neb_file_changed_during_analysis",)
    assert authority.latest_result_ref is not None


def test_project_service_persists_artifact_readback_mismatch(tmp_path: Path) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    authority = _CorruptReadbackAuthority(context, _path_evidence())
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_Analyzer(),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "blocked"
    assert result.blockers == ("neb_artifact_readback_mismatch",)
    assert authority.latest_result_ref is not None


def test_project_service_persists_expired_structure_review(tmp_path: Path) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    authority = _Authority(context, _path_evidence())
    current = authority.review_binding
    authority.review_binding = VaspNebStructureReviewQualificationBinding.issue(
        receipt_ref=current.receipt_ref,
        receipt_sha256=current.receipt_sha256,
        outcome=current.outcome,
        issued_at=_NOW - timedelta(minutes=5),
        valid_until=_NOW - timedelta(seconds=1),
        path_evidence_ref=current.path_evidence_ref,
        path_evidence_sha256=current.path_evidence_sha256,
        image_ids=current.image_ids,
        sequence_semantic_sha256=current.sequence_semantic_sha256,
    )
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_Analyzer(),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "blocked"
    assert "structure_review_stale" in result.blockers
    assert authority.latest_result_ref is not None


def test_project_service_persists_unexpected_assembly_failure(tmp_path: Path) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    authority = _BrokenReviewAuthority(context, _path_evidence())
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_Analyzer(),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "blocked"
    assert result.blockers == ("neb_project_qualification_failed:RuntimeError",)
    assert authority.latest_result_ref is not None


def test_context_rejects_reordered_images_and_project_escape(tmp_path: Path) -> None:
    neb_root = _write_project(tmp_path / "calculation-project")
    context = _context(neb_root)
    values = context.model_dump(
        mode="python",
        exclude={"context_id", "content_sha256"},
    )

    with pytest.raises(ValueError, match="ordered and contiguous"):
        VaspNebQualificationTaskContext.issue(**{**values, "image_ids": ("00", "02", "01")})
    with pytest.raises(ValueError, match="canonical project-relative"):
        VaspNebQualificationTaskContext.issue(**{**values, "neb_root": "../outside"})


def test_context_rejects_signed_binding_and_method_profile_drift(
    tmp_path: Path,
) -> None:
    neb_root = _write_project(tmp_path / "calculation-project")
    context = _context(neb_root)
    tampered = context.model_dump(mode="python")
    tampered["research_decision_package"]["content_sha256"] = "0" * 64

    with pytest.raises(ValueError, match="context hash mismatch"):
        VaspNebQualificationTaskContext.model_validate(tampered)

    values = context.model_dump(
        mode="python",
        exclude={"context_id", "content_sha256"},
    )
    drifted_method = VaspMethodProfileBinding(
        profile_id="vasp.neb.drifted",
        profile_version="2",
        profile_sha256="9" * 64,
    )
    drifted_profile = VaspNebBarrierQualificationProfile.issue(
        **{
            **context.qualification_profile.model_dump(
                mode="python",
                exclude={"profile_ref", "content_sha256"},
            ),
            "method_profile": drifted_method,
        }
    )
    with pytest.raises(ValueError, match="qualification method profile mismatch"):
        VaspNebQualificationTaskContext.issue(
            **{**values, "qualification_profile": drifted_profile}
        )


def test_project_service_rejects_symlinked_required_file(tmp_path: Path) -> None:
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    path = neb_root / "01" / "OUTCAR"
    outside = tmp_path / "outside-OUTCAR"
    outside.write_bytes(path.read_bytes())
    path.unlink()
    try:
        path.symlink_to(outside)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"file symlink unavailable: {exc}")
    authority = _Authority(context, _path_evidence())
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=authority,
        analyzer=_Analyzer(),
    )

    result = service.qualify(_TASK_REF)

    assert result.status == "blocked"
    assert result.blockers == ("neb_symlink_rejected",)
    assert authority.latest_result_ref is not None


def test_neb_project_qualification_mcp_projection_uses_task_ref_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    mcp_vasp = importlib.import_module("servers.vasp")
    project_root = tmp_path / "calculation-project"
    neb_root = _write_project(project_root)
    context = _context(neb_root)
    service = VaspNebProjectQualificationService(
        project_root=project_root,
        authority=_Authority(context, _path_evidence()),
        analyzer=_Analyzer(),
    )
    runtime = SimpleNamespace(qualify_neb_project=service.qualify)
    monkeypatch.setattr(
        importlib.import_module("servers.vasp_neb_observation"),
        "_neb_project_qualification_runtime_factory",
        lambda resolved_root: (
            runtime
            if resolved_root == project_root.resolve()
            else pytest.fail("MCP qualifier resolved the wrong project root")
        ),
    )

    result = mcp_vasp.vasp_neb_qualify_project(
        {
            "project_root": str(project_root),
            "task_ref": _TASK_REF.model_dump(mode="json"),
        }
    )

    assert result["status"] == "internal_review_candidate"
    assert result["scientific_success"] is False
    spec = next(item for item in mcp_vasp.tools() if item.name == "vasp_neb_qualify_project")
    assert spec.input_schema["required"] == ["project_root", "task_ref"]
    assert spec.input_schema["properties"]["task_ref"]["required"] == [
        "ref_id",
        "ref_type",
    ]


def test_installed_acceptance_materializes_complete_neb_context(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    acceptance = importlib.import_module("structure_review_runtime_acceptance")
    project_root = tmp_path / "calculation-project"
    neb_root = project_root / "tasks" / "installed-automatic-lifecycle"

    images = acceptance._write_acceptance_candidate(
        neb_root,
        "ordered_neb_qualification",
    )
    context = acceptance._build_neb_qualification_context(
        task_id="TASK-0203",
        task_ref=_TASK_REF,
        task_context_ref=_ref(
            "vasp-structure-review-context.installed-acceptance",
            "vasp_structure_review_task_context",
        ),
        candidate_ref=_CANDIDATE_REF,
        candidate_sha256="5" * 64,
        project_root=project_root,
        neb_root=neb_root,
        evaluated_at=_NOW,
    )
    analysis = PymatgenNebAnalysisAdapter().analyze(
        neb_root,
        context.image_ids,
    )

    assert tuple(image.image_id for image in images) == ("00", "01", "02")
    assert len(context.expected_files) == 11
    assert context.neb_root == "tasks/installed-automatic-lifecycle"
    assert analysis.energies_ev == pytest.approx((-255.97992669, -255.65472488, -255.98097765))
