from __future__ import annotations

import importlib
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ClaimEligibility,
    DomainRef,
    GateResult,
    GateStatus,
    Severity,
)
from chem_compute_core.structure_review import (
    StructureReviewOutcome,
    canonical_model_sha256,
)
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportObservationReceipt,
    TransportOperation,
    TransportPathDomain,
    TransportReceiptStatus,
)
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
    VaspNebImageObservation,
    VaspNebObservation,
    VaspNebObservationOperation,
    VaspNebObservationStatus,
    VaspStructureFingerprint,
)
from chem_compute_vasp.neb_structure_review import (
    VaspNebAdjacentStepMetric,
    VaspNebImageMetric,
    VaspNebPathEvidence,
)
from chem_compute_vasp.scientific_gates import (
    VaspMethodProfileBinding,
    VaspPathQualityGateInput,
    evaluate_path_quality_gate,
)
from pydantic import ValidationError

import chem_compute_vasp as vasp

EVALUATED_AT = datetime(2026, 7, 27, 1, 0, tzinfo=UTC)
REMOTE_ROOT = "/home/gengzi/yzw/vasp/projects/neb-qualification"
IMAGE_IDS = ("00", "01", "02")
SEQUENCE_SHA256 = "a" * 64
METHOD_PROFILE = VaspMethodProfileBinding(
    profile_id="vasp.h.diffusion.ci-neb",
    profile_version="1",
    profile_sha256="1" * 64,
)
BACKEND_ID = "pymatgen.analysis.transition_state.NEBAnalysis"


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _gate(gate_id: str, status: GateStatus = GateStatus.PASS) -> GateResult:
    blockers = [] if status is GateStatus.PASS else [f"{gate_id}_blocked"]
    return GateResult(
        gate_id=gate_id,
        status=status,
        severity=Severity.INFO if not blockers else Severity.HIGH,
        message="passed" if not blockers else "blocked",
        evidence_refs=[f"evidence.{gate_id}"],
        blockers=blockers,
    )


def _transport() -> TransportObservationReceipt:
    return TransportObservationReceipt(
        operation=TransportOperation.SNAPSHOT,
        execution_location=TransportExecutionLocation.FIXTURE,
        transport=TransportKind.FIXTURE,
        target="yzw-cluster",
        client_workdir=None,
        observed_at=EVALUATED_AT,
        status=TransportReceiptStatus.COMPLETED,
    )


def _fingerprint(image_id: str) -> VaspStructureFingerprint:
    digit = str(int(image_id) + 2)
    return VaspStructureFingerprint(
        source_file="POSCAR" if image_id in {"00", "02"} else "CONTCAR",
        atom_count=2,
        species=("H",),
        counts=(2,),
        coordinate_mode="direct",
        selective_dynamics=False,
        cell_representation_sha256=digit * 64,
        species_order_sha256="e" * 64,
        structure_representation_sha256=(str(int(image_id) + 5) * 64)[:64],
    )


def _observation(
    *,
    energies: tuple[float | None, ...] = (-10.0, -9.2, -9.8),
    internal_force: float | None = 0.03,
    required_accuracy: str = "reached",
    fatal: bool = False,
    status: VaspNebObservationStatus = VaspNebObservationStatus.COMPLETED,
    parser_blockers: tuple[str, ...] = (),
) -> VaspNebObservation:
    roles = ("initial", "internal", "final")
    images = tuple(
        VaspNebImageObservation(
            image_id=image_id,
            role=role,
            requested_workdir=f"{REMOTE_ROOT}/{image_id}",
            resolved_workdir=f"{REMOTE_ROOT}/{image_id}",
            ionic_step=4,
            final_energy_ev=energy,
            max_force_ev_per_ang=(internal_force if role == "internal" else 0.0),
            required_accuracy=required_accuracy,
            runtime_fatal_markers=(
                ("ZBRENT: fatal error",) if fatal and role == "internal" else ()
            ),
            runtime_fatal_status=("observed" if fatal and role == "internal" else "none_observed"),
            structure=_fingerprint(image_id),
            local_moments=(),
            local_moments_status="missing",
            parser_blockers=(),
        )
        for image_id, role, energy in zip(IMAGE_IDS, roles, energies, strict=True)
    )
    return VaspNebObservation(
        request_id="neb-observation:qualification",
        operation=VaspNebObservationOperation.CHECK,
        source_snapshot_id="monitor-snapshot:qualification",
        observed_at=EVALUATED_AT,
        target="yzw-cluster",
        requested_workdir=REMOTE_ROOT,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        transport_receipt=_transport(),
        status=status,
        images=images,
        snapshot_runtime_fatal_markers=(),
        snapshot_runtime_fatal_status="none_observed",
        parser_blockers=parser_blockers,
    )


def _path_evidence(*, risky: bool = False) -> VaspNebPathEvidence:
    return VaspNebPathEvidence.issue(
        profile_ref=_ref("vasp.neb.structure-review@1", "structure_review_profile"),
        profile_version="1",
        sequence_semantic_sha256=SEQUENCE_SHA256,
        image_ids=IMAGE_IDS,
        image_metrics=tuple(
            VaspNebImageMetric(image_id=image_id, minimum_distance_angstrom=0.74)
            for image_id in IMAGE_IDS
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
        rule_flags=("vasp.neb.adjacent_displacement",) if risky else (),
        risk_image_ids=("01",) if risky else (),
    )


def _profile() -> VaspNebBarrierQualificationProfile:
    return VaspNebBarrierQualificationProfile.issue(
        profile_id="vasp.h.diffusion.neb-barrier-qualification",
        profile_version="1",
        method_profile=METHOD_PROFILE,
        minimum_total_images=3,
        maximum_tangent_force_ev_per_ang=0.05,
        maximum_observed_cartesian_force_ev_per_ang=0.05,
        maximum_adjacent_energy_jump_ev=1.0,
        require_internal_required_accuracy=True,
        require_climbing_image=True,
        require_internal_energy_peak=True,
        allow_structure_review_warnings=False,
        allowed_analysis_backends=(BACKEND_ID,),
    )


def _input_evidence(
    *,
    lclimb: bool = True,
    gate_status: GateStatus = GateStatus.PASS,
) -> VaspNebInputQualificationEvidence:
    return VaspNebInputQualificationEvidence.issue(
        input_set_ref=_ref("vasp-neb-input.fixture", "materialized_input_bundle"),
        input_set_sha256="2" * 64,
        incar_sha256="3" * 64,
        method_profile=METHOD_PROFILE,
        image_ids=IMAGE_IDS,
        neb_images=1,
        isif=2,
        ibrion=3,
        iopt=3,
        lclimb=lclimb,
        spring=-5.0,
        potim=0.0,
        lwave=False,
        lcharg=False,
        input_consistency_gate=_gate("vasp.neb.input", gate_status),
        parameter_reason_gate=_gate("vasp.neb.parameter-reasons", gate_status),
    )


def _analysis(
    observation: VaspNebObservation,
    *,
    energies: tuple[float, ...] | None = None,
    tangent_force: float = 0.02,
    full_readback: bool = True,
) -> VaspNebBackendAnalysisEvidence:
    parsed_energies = tuple(float(image.final_energy_ev) for image in observation.images)
    return VaspNebBackendAnalysisEvidence.issue(
        backend_id=BACKEND_ID,
        backend_version="2026.5.4",
        source_snapshot_id=observation.source_snapshot_id,
        observation_sha256=canonical_model_sha256(observation),
        image_ids=IMAGE_IDS,
        reaction_coordinates_angstrom=(0.0, 0.5, 1.0),
        energies_ev=energies or parsed_energies,
        tangent_forces_ev_per_ang=(0.0, tangent_force, 0.0),
        structure_artifact_refs=tuple(
            _ref(f"artifact.structure.{image_id}", "artifact") for image_id in IMAGE_IDS
        ),
        outcar_artifact_refs=tuple(
            _ref(f"artifact.outcar.{image_id}", "artifact") for image_id in IMAGE_IDS
        ),
        artifact_manifest_sha256="4" * 64,
        full_artifact_readback_verified=full_readback,
    )


def _review_binding(
    path_evidence: VaspNebPathEvidence,
    *,
    outcome: StructureReviewOutcome = StructureReviewOutcome.PASS,
    valid_until: datetime | None = None,
) -> VaspNebStructureReviewQualificationBinding:
    return VaspNebStructureReviewQualificationBinding.issue(
        receipt_ref=_ref("structure-review.fixture", "structure_review_receipt"),
        receipt_sha256="5" * 64,
        outcome=outcome,
        issued_at=EVALUATED_AT - timedelta(minutes=5),
        valid_until=valid_until or EVALUATED_AT + timedelta(days=1),
        path_evidence_ref=_ref(path_evidence.evidence_id, "vasp_neb_path_evidence"),
        path_evidence_sha256=path_evidence.content_sha256,
        image_ids=path_evidence.image_ids,
        sequence_semantic_sha256=path_evidence.sequence_semantic_sha256,
    )


def _request(
    *,
    observation: VaspNebObservation | None = None,
    path_evidence: VaspNebPathEvidence | None = None,
    input_evidence: VaspNebInputQualificationEvidence | None = None,
    analysis: VaspNebBackendAnalysisEvidence | None = None,
    review_binding: VaspNebStructureReviewQualificationBinding | None = None,
    path_gate_force: float = 0.02,
) -> VaspNebBarrierQualificationRequest:
    observation = observation or _observation()
    path_evidence = path_evidence or _path_evidence()
    input_evidence = input_evidence or _input_evidence()
    analysis = analysis or _analysis(observation)
    review_binding = review_binding or _review_binding(path_evidence)
    path_quality = evaluate_path_quality_gate(
        VaspPathQualityGateInput(
            method_profile=METHOD_PROFILE,
            image_count=3,
            rmsd_max=0.2,
            rmsd_limit=0.5,
            spacing_cv=0.1,
            spacing_cv_limit=0.25,
            force_path_max=path_gate_force,
            force_path_limit=0.05,
            evidence_refs=(path_evidence.evidence_id, analysis.analysis_id),
        )
    )
    return VaspNebBarrierQualificationRequest(
        request_id="neb-barrier-qualification:test",
        task_ref=_ref("task.neb.fixture", "task"),
        evaluated_at=EVALUATED_AT,
        profile=_profile(),
        input_evidence=input_evidence,
        observation=observation,
        analysis_evidence=analysis,
        path_evidence=path_evidence,
        structure_review=review_binding,
        path_quality_assessment=path_quality,
    )


def test_neb_barrier_qualification_passes_only_as_internal_review_candidate() -> None:
    result = qualify_vasp_neb_barrier(_request())

    assert result.gate.status is GateStatus.PASS
    assert (
        result.qualification_ceiling is VaspNebBarrierQualificationCeiling.INTERNAL_REVIEW_CANDIDATE
    )
    assert result.claim_eligibility is ClaimEligibility.INTERNAL_REVIEW
    assert result.transition_image_id == "01"
    assert result.relative_energies_ev == pytest.approx((0.0, 0.8, 0.2))
    assert result.forward_barrier_ev == pytest.approx(0.8)
    assert result.reverse_barrier_ev == pytest.approx(0.6)
    assert result.reaction_energy_ev == pytest.approx(0.2)
    assert result.maximum_tangent_force_ev_per_ang == pytest.approx(0.02)
    assert result.maximum_observed_cartesian_force_ev_per_ang == pytest.approx(0.03)
    assert result.barrier_analysis_method == "discrete_maximum_image"
    assert result.interpolated_barrier_ev is None
    assert result.scientific_success is False
    assert result.accepted_candidate is False
    assert result.publication_ready is False
    assert result.claim_release_performed is False
    assert result.capability_promotion_performed is False
    assert VaspNebBarrierQualification.model_validate(result.model_dump(mode="json")) == result


def test_neb_barrier_qualification_is_exported_from_vasp_package() -> None:
    assert vasp.qualify_vasp_neb_barrier is qualify_vasp_neb_barrier
    assert vasp.VaspNebBarrierQualification is VaspNebBarrierQualification


def test_neb_barrier_qualification_mcp_projection_preserves_ceiling(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    sys.modules.pop("servers.vasp", None)
    mcp_vasp = importlib.import_module("servers.vasp")
    request = _request()

    result = mcp_vasp.vasp_neb_qualify_barrier({"request": request.model_dump(mode="json")})
    expected = qualify_vasp_neb_barrier(request).model_dump(mode="json")

    assert result == expected
    assert result["qualification_ceiling"] == "internal_review_candidate"
    assert result["scientific_success"] is False
    spec = next(item for item in mcp_vasp.tools() if item.name == "vasp_neb_qualify_barrier")
    assert spec.input_schema["required"] == ["request"]
    assert spec.input_schema["properties"]["request"]["type"] == "object"
    with pytest.raises(ValidationError):
        mcp_vasp.vasp_neb_qualify_barrier({"request": {}})


def test_neb_barrier_qualification_source_mcp_protocol(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "packages" / "chem_compute_core" / "tests"))
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        result = call_mcp_tool(
            process,
            "vasp_neb_qualify_barrier",
            {"request": _request().model_dump(mode="json")},
        )
    finally:
        process.kill()

    assert result["gate"]["status"] == "pass"
    assert result["qualification_ceiling"] == "internal_review_candidate"
    assert result["scientific_success"] is False


def test_neb_barrier_installed_acceptance_reissues_drift_evidence(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    acceptance = importlib.import_module("neb_barrier_runtime_acceptance")
    request = _request()

    drift_request = acceptance._build_drift_request(
        request,
        VaspNebBackendAnalysisEvidence,
        VaspNebBarrierQualificationRequest,
    )
    drift = qualify_vasp_neb_barrier(drift_request)

    assert drift_request.analysis_evidence.content_sha256 != (
        request.analysis_evidence.content_sha256
    )
    assert "analysis_energy_observation_mismatch" in drift.gate.blockers
    assert drift.qualification_ceiling is VaspNebBarrierQualificationCeiling.BLOCKED


def test_neb_barrier_installed_acceptance_validates_discovery_schema(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    acceptance = importlib.import_module("neb_barrier_runtime_acceptance")

    result = acceptance._validate_discovery(
        {
            "status": "ok",
            "server": "vasp",
            "tool_count": 1,
            "tools": [
                {
                    "name": "vasp_neb_qualify_barrier",
                    "inputSchema": {
                        "type": "object",
                        "properties": {"request": {"type": "object"}},
                        "required": ["request"],
                    },
                }
            ],
        }
    )

    assert result["status"] == "pass"
    assert result["required_arguments"] == ["request"]


def test_neb_barrier_acceptance_protocol_validates_source_router(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    root = Path(__file__).resolve().parents[3]
    monkeypatch.syspath_prepend(str(root / "tools" / "mcp"))
    acceptance = importlib.import_module("neb_barrier_runtime_acceptance")
    request = _request()
    drift_request = acceptance._build_drift_request(
        request,
        VaspNebBackendAnalysisEvidence,
        VaspNebBarrierQualificationRequest,
    )
    paths = acceptance.RuntimePaths(
        source_root=root,
        installation_root=root,
        protocol_python=Path(sys.executable),
        config_path=root / "pyproject.toml",
        request_path=root / "pyproject.toml",
    )

    result = acceptance.anyio.run(
        acceptance._run_protocol_session,
        paths,
        request,
        drift_request,
    )

    assert result["discovery"]["status"] == "pass"
    assert result["candidate"]["qualification_ceiling"] == ("internal_review_candidate")
    assert result["drift"]["router_status"] == "blocked"
    assert "analysis_energy_observation_mismatch" in result["drift"]["blockers"]


def test_neb_barrier_qualification_blocks_parser_and_backend_energy_drift() -> None:
    observation = _observation(energies=(-10.0, None, -9.8), parser_blockers=("partial",))
    missing_energy = qualify_vasp_neb_barrier(
        _request(
            observation=observation,
            analysis=_analysis(
                _observation(),
                energies=(-10.0, -9.2, -9.8),
            ),
        )
    )
    assert missing_energy.gate.status is GateStatus.BLOCKED
    assert "observation_parser_blockers" in missing_energy.gate.blockers
    assert "image:01:missing_final_energy" in missing_energy.gate.blockers
    assert missing_energy.forward_barrier_ev is None

    complete = _observation()
    drifted = qualify_vasp_neb_barrier(
        _request(
            observation=complete,
            analysis=_analysis(complete, energies=(-10.0, -9.1, -9.8)),
        )
    )
    assert "analysis_energy_observation_mismatch" in drifted.gate.blockers
    assert drifted.qualification_ceiling is VaspNebBarrierQualificationCeiling.BLOCKED


@pytest.mark.parametrize(
    ("outcome", "valid_until", "expected_blocker"),
    [
        (
            StructureReviewOutcome.FAIL,
            EVALUATED_AT + timedelta(days=1),
            "structure_review_not_passing",
        ),
        (
            StructureReviewOutcome.PASS,
            EVALUATED_AT - timedelta(seconds=1),
            "structure_review_stale",
        ),
    ],
)
def test_neb_barrier_qualification_blocks_failed_or_stale_visual_review(
    outcome: StructureReviewOutcome,
    valid_until: datetime,
    expected_blocker: str,
) -> None:
    path_evidence = _path_evidence()
    result = qualify_vasp_neb_barrier(
        _request(
            path_evidence=path_evidence,
            review_binding=_review_binding(
                path_evidence,
                outcome=outcome,
                valid_until=valid_until,
            ),
        )
    )

    assert result.gate.status is GateStatus.BLOCKED
    assert expected_blocker in result.gate.blockers
    assert result.claim_eligibility is ClaimEligibility.ENGINEERING_VALIDATION


def test_neb_barrier_qualification_blocks_input_path_and_force_failures() -> None:
    observation = _observation(internal_force=0.08, required_accuracy="not_reached", fatal=True)
    path_evidence = _path_evidence(risky=True)
    result = qualify_vasp_neb_barrier(
        _request(
            observation=observation,
            path_evidence=path_evidence,
            input_evidence=_input_evidence(lclimb=False, gate_status=GateStatus.BLOCKED),
            analysis=_analysis(observation, tangent_force=0.09, full_readback=False),
            review_binding=_review_binding(path_evidence),
            path_gate_force=0.09,
        )
    )

    assert result.gate.status is GateStatus.BLOCKED
    assert {
        "input_consistency_gate_not_passing",
        "parameter_reason_gate_not_passing",
        "climbing_image_not_enabled",
        "analysis_artifact_readback_unverified",
        "path_evidence_has_risks",
        "path_quality_gate_not_passing",
        "image:01:required_accuracy_not_reached",
        "image:01:runtime_fatal_markers_observed",
        "tangent_force_exceeds_profile_limit",
        "observed_cartesian_force_exceeds_profile_limit",
    }.issubset(result.gate.blockers)
    assert result.scientific_success is False


def test_neb_barrier_qualification_rejects_tampering_and_overclaim() -> None:
    result = qualify_vasp_neb_barrier(_request())
    tampered = result.model_dump(mode="json")
    tampered["forward_barrier_ev"] = 9.9
    with pytest.raises(ValidationError, match="qualification hash mismatch"):
        VaspNebBarrierQualification.model_validate(tampered)

    overclaim = result.model_dump(mode="json")
    overclaim["scientific_success"] = True
    with pytest.raises(ValidationError):
        VaspNebBarrierQualification.model_validate(overclaim)
