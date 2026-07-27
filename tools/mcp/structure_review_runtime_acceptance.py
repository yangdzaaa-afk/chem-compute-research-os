from __future__ import annotations

import argparse
import json
import re
import shutil
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from chem_compute_core.contracts import GateResult, GateStatus, Severity
from chem_compute_ops.codex_host_structure_reviewer import (
    CodexHostStructureReviewOutput,
)
from structure_review_factory import (
    build_structure_review_service,
    build_structure_review_store,
    load_signed_runtime_config,
    resolve_structure_review_project_paths,
    validate_installed_runtime,
)

from chem_compute_core import DomainRef, StructureReviewImageSource
from chem_compute_ops import Ed25519SigningIdentity, WindowsDpapiProtector
from chem_compute_vasp import (
    PymatgenNebAnalysisAdapter,
    VaspMethodProfileBinding,
    VaspNebBarrierQualificationProfile,
    VaspNebExpectedProjectFile,
    VaspNebQualificationAuthorityBinding,
    VaspNebQualificationTaskContext,
    VaspStructureReviewLifecycleBlock,
    VaspStructureReviewTaskContext,
    VaspTaskFamily,
    VaspTaskFamilyDecision,
    derive_vasp_structure_review_decision,
)

_REVIEWER_ROLES = (
    "visual_geometry_reviewer",
    "vasp_task_family_reviewer",
    "adversarial_consistency_reviewer",
)
_POSCAR = b"Si\n1.0\n5 0 0\n0 5 0\n0 0 5\nSi\n1\nDirect\n0 0 0\n"
_NEB_IMAGES = (
    ("00", "initial", "0.00 0 0"),
    ("01", "internal", "0.10 0 0"),
    ("02", "final", "0.20 0 0"),
)
_QUALIFICATION_FILES = (
    "INCAR",
    "00/POSCAR",
    "00/OSZICAR",
    "00/OUTCAR",
    "01/POSCAR",
    "01/CONTCAR",
    "01/OSZICAR",
    "01/OUTCAR",
    "02/POSCAR",
    "02/OSZICAR",
    "02/OUTCAR",
)


def _task_id(value: str) -> str:
    if re.fullmatch(r"TASK-\d{4}", value) is None:
        raise argparse.ArgumentTypeError("task ID must match TASK-####")
    return value


def _write_acceptance_candidate(
    root: Path,
    scenario: str,
) -> Path | tuple[StructureReviewImageSource, ...]:
    root.mkdir(parents=True, exist_ok=False)
    if scenario == "single_structure":
        candidate_path = root / "POSCAR"
        with candidate_path.open("xb") as stream:
            stream.write(_POSCAR)
        return candidate_path
    if scenario == "ordered_neb_qualification":
        fixture_root = _qualification_fixture_root()
        for relative_path in _QUALIFICATION_FILES:
            source = fixture_root.joinpath(*relative_path.split("/"))
            destination = root.joinpath(*relative_path.split("/"))
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
        return tuple(
            StructureReviewImageSource(
                image_id=image_id,
                role=role,
                raw_source_locator=str(root / image_id / "POSCAR"),
            )
            for image_id, role, _coordinate in _NEB_IMAGES
        )
    images = []
    for image_id, role, coordinate in _NEB_IMAGES:
        candidate_path = root / image_id / "POSCAR"
        candidate_path.parent.mkdir()
        with candidate_path.open("xb") as stream:
            stream.write(_POSCAR.replace(b"0 0 0", coordinate.encode("ascii")))
        images.append(
            StructureReviewImageSource(
                image_id=image_id,
                role=role,
                raw_source_locator=str(candidate_path),
            )
        )
    return tuple(images)


def _qualification_fixture_root() -> Path:
    import chem_compute_vasp.neb_project_qualification as project_qualification

    root = (
        Path(project_qualification.__file__).resolve().parent
        / "reference_fixtures"
        / "neb_project_qualification"
    )
    missing = [
        relative_path
        for relative_path in _QUALIFICATION_FILES
        if not root.joinpath(*relative_path.split("/")).is_file()
    ]
    if missing:
        raise RuntimeError(f"installed NEB qualification fixture is incomplete: {missing}")
    return root


def _build_neb_qualification_context(
    *,
    task_id: str,
    task_ref: DomainRef,
    task_context_ref: DomainRef,
    candidate_ref: DomainRef,
    candidate_sha256: str,
    project_root: Path,
    neb_root: Path,
    evaluated_at: datetime,
) -> VaspNebQualificationTaskContext:
    expected_files = tuple(
        VaspNebExpectedProjectFile(
            relative_path=relative_path,
            content_sha256=sha256(
                neb_root.joinpath(*relative_path.split("/")).read_bytes()
            ).hexdigest(),
            size_bytes=neb_root.joinpath(*relative_path.split("/")).stat().st_size,
        )
        for relative_path in _QUALIFICATION_FILES
    )
    manifest_sha256 = sha256(
        "\n".join(
            f"{item.relative_path}:{item.content_sha256}:{item.size_bytes}"
            for item in expected_files
        ).encode("ascii")
    ).hexdigest()
    task_slug = task_id.lower()
    method_profile = VaspMethodProfileBinding(
        profile_id="vasp.neb.installed-qualification-acceptance",
        profile_version="1",
        profile_sha256=sha256(b"vasp.neb.installed-qualification-acceptance.v1").hexdigest(),
    )
    qualification_profile = VaspNebBarrierQualificationProfile.issue(
        profile_id="vasp.neb.installed-qualification-acceptance",
        profile_version="1",
        method_profile=method_profile,
        minimum_total_images=3,
        maximum_tangent_force_ev_per_ang=0.05,
        maximum_observed_cartesian_force_ev_per_ang=0.05,
        maximum_adjacent_energy_jump_ev=1.0,
        require_internal_required_accuracy=True,
        require_climbing_image=True,
        require_internal_energy_peak=True,
        allow_structure_review_warnings=False,
        allowed_analysis_backends=(PymatgenNebAnalysisAdapter.backend_id,),
    )

    def binding(name: str, ref_type: str) -> VaspNebQualificationAuthorityBinding:
        return VaspNebQualificationAuthorityBinding(
            object_ref=DomainRef(ref_id=f"{name}.{task_slug}.v1", ref_type=ref_type),
            content_sha256=sha256(f"{name}:{task_slug}:v1".encode("ascii")).hexdigest(),
        )

    def passing_gate(name: str) -> GateResult:
        return GateResult(
            gate_id=f"{name}.{task_slug}.v1",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="installed qualification acceptance binding passed",
            evidence_refs=[f"evidence.{name}.{task_slug}.v1"],
            blockers=[],
        )

    return VaspNebQualificationTaskContext.issue(
        task_ref=task_ref,
        research_decision_package=binding("research-decision-package", "research_decision_package"),
        method_decision=binding("method-decision", "method_decision"),
        modeling_decision=binding("modeling-decision", "modeling_decision"),
        parameter_decision_sets=(binding("parameter-decision-set", "parameter_decision_set"),),
        task_graph=binding("task-graph", "task_graph"),
        structure_review_task_context_ref=task_context_ref,
        structure_review_candidate_ref=candidate_ref,
        structure_review_candidate_sha256=candidate_sha256,
        input_set_ref=DomainRef(
            ref_id=f"vasp-neb-input.{task_slug}.{manifest_sha256}",
            ref_type="materialized_input_bundle",
        ),
        input_set_sha256=manifest_sha256,
        method_profile=method_profile,
        qualification_profile=qualification_profile,
        neb_root=neb_root.relative_to(project_root).as_posix(),
        image_ids=("00", "01", "02"),
        expected_files=expected_files,
        input_consistency_gate=passing_gate("vasp-neb-input-consistency"),
        parameter_reason_gate=passing_gate("vasp-neb-parameter-reasons"),
        rmsd_limit_angstrom=2.0,
        spacing_cv_limit=0.25,
        path_force_limit_ev_per_ang=0.05,
        maximum_file_count=len(expected_files),
        maximum_total_bytes=sum(item.size_bytes for item in expected_files),
        evaluated_at=evaluated_at,
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--task-id", type=_task_id, required=True)
    parser.add_argument(
        "--scenario",
        choices=("single_structure", "ordered_neb", "ordered_neb_qualification"),
        default="single_structure",
    )
    arguments = parser.parse_args()
    task_slug = arguments.task_id.lower()

    identity = Ed25519SigningIdentity.load(
        arguments.identity,
        protector=WindowsDpapiProtector(),
    )
    document = load_signed_runtime_config(arguments.config, identity)
    settings = document.settings
    validate_installed_runtime(settings)
    project_paths = resolve_structure_review_project_paths(arguments.project_root)
    store = build_structure_review_store(
        settings,
        identity,
        project_root=project_paths.project_root,
    )
    store.initialize()
    marker_content = (
        f"{arguments.task_id} installed structure-review store acceptance\n"
        f"authorization_id={settings.authorization_ticket.authorization_ticket_id}\n"
        f"runtime_fingerprint_sha256={settings.runtime_fingerprint_sha256}\n"
        f"acceptance_scenario={arguments.scenario}\n"
    ).encode("ascii")
    marker_ref = store.write_artifact(
        content=marker_content,
        object_type="runtime_acceptance_marker",
        media_type="text/plain",
        retention_class="permanent",
        producer_ref=f"{task_slug}-installed-runtime-acceptance",
    )
    signed = store.inspect(marker_ref)

    lifecycle_root = project_paths.project_root / "tasks" / "installed-automatic-lifecycle"
    candidate_locator = _write_acceptance_candidate(lifecycle_root, arguments.scenario)
    task_ref = DomainRef(
        ref_id=f"{task_slug}-installed-automatic-lifecycle",
        ref_type="calculation_task",
    )
    task_family = (
        VaspTaskFamily.NEB
        if arguments.scenario in {"ordered_neb", "ordered_neb_qualification"}
        else VaspTaskFamily.STATIC
    )
    task_family_decision = VaspTaskFamilyDecision(
        decision_id=f"vasp-task-family.{task_family.value}.{task_slug}.installed-acceptance.v1",
        request_id=f"vasp-task-family.request.{task_slug}.installed-acceptance.v1",
        task_family=task_family,
        candidate_families=[task_family],
        required_inputs=["task_family", "periodic_structure", "method_profile"],
    )
    decision = derive_vasp_structure_review_decision(
        task_graph_ref=DomainRef(
            ref_id=f"task-graph.{task_slug}.installed-automatic-lifecycle.v1",
            ref_type="task_graph",
        ),
        modeling_decision_ref=DomainRef(
            ref_id=f"modeling-decision.{task_slug}.installed-automatic-lifecycle.v1",
            ref_type="modeling_decision",
        ),
        task_family_decision=task_family_decision,
        system_model_type="periodic",
        task_intent=f"installed {arguments.scenario} automatic lifecycle acceptance",
    )
    task_context = VaspStructureReviewTaskContext.issue(
        task_ref=task_ref,
        task_center_readiness_ref=DomainRef(
            ref_id=f"task-center-readiness.{task_slug}.installed-automatic-lifecycle.v1",
            ref_type="task_center_readiness",
        ),
        task_center_readiness_sha256=sha256(
            f"{arguments.task_id} installed automatic lifecycle readiness".encode("ascii")
        ).hexdigest(),
        decision=decision,
    )
    runtime = build_structure_review_service(project_paths.project_root)
    task_context_ref = runtime.register_task_context(task_context)
    prepared = runtime.candidate_ready(
        task_ref=task_ref,
        candidate_locator=candidate_locator,
    )
    if isinstance(prepared, VaspStructureReviewLifecycleBlock):
        raise RuntimeError("installed automatic lifecycle unexpectedly blocked")
    if prepared.preparation is None:
        raise RuntimeError("installed automatic lifecycle returned no preparation evidence")
    packet = prepared.preparation.preparation.packet
    neb_evidence: dict[str, object] = {}
    if arguments.scenario in {"ordered_neb", "ordered_neb_qualification"}:
        image_ids = tuple(image.image_id for image in packet.resolved_request.image_sequence)
        image_roles = tuple(image.role.value for image in packet.resolved_request.image_sequence)
        path_evidence = packet.neb_path_evidence
        if (
            image_ids != ("00", "01", "02")
            or image_roles != ("initial", "internal", "final")
            or len(packet.render_backend_evidence) != 2
            or len(packet.image_render_backend_evidence) != 6
            or len(prepared.preparation.preparation.artifact_refs) != 40
            or len(packet.path_evidence_bindings) != 1
            or path_evidence is None
            or path_evidence.barrier_qualification_performed
            or path_evidence.scientific_success
        ):
            raise RuntimeError("installed ordered NEB preparation evidence mismatch")
        neb_evidence = {
            "image_count": len(image_ids),
            "image_ids": image_ids,
            "image_roles": image_roles,
            "path_render_receipt_count": len(packet.render_backend_evidence),
            "image_render_receipt_count": len(packet.image_render_backend_evidence),
            "artifact_ref_count": len(prepared.preparation.preparation.artifact_refs),
            "path_evidence_binding_count": len(packet.path_evidence_bindings),
            "path_evidence_ref": packet.path_evidence_bindings[0].object_ref.model_dump(
                mode="json"
            ),
            "barrier_qualification_performed": (path_evidence.barrier_qualification_performed),
        }
    qualification_scenario = arguments.scenario == "ordered_neb_qualification"
    outputs = tuple(
        CodexHostStructureReviewOutput(
            reviewer_role=role,
            outcome="pass" if qualification_scenario else "block",
            findings=(),
            limitations=(
                "installed automatic lifecycle and qualification acceptance only; "
                "no execution or scientific decision",
            ),
        )
        for role in _REVIEWER_ROLES
    )
    finalized = runtime.finalize(prepared.state.preparation_ref, outputs)
    receipt = finalized.review_receipt
    expected_outcome = "pass" if qualification_scenario else "fail"
    if receipt.outcome.value != expected_outcome or any(
        (
            receipt.execution_authorized,
            receipt.materialization_permitted,
            receipt.runner_dispatch_permitted,
            receipt.scientific_success,
            receipt.claim_release_performed,
            receipt.capability_promotion_performed,
        )
    ):
        raise RuntimeError("installed automatic lifecycle crossed an authority boundary")

    qualification_evidence: dict[str, object] = {}
    if qualification_scenario:
        evaluated_at = datetime.now(UTC)
        qualification_context = _build_neb_qualification_context(
            task_id=arguments.task_id,
            task_ref=task_ref,
            task_context_ref=task_context_ref,
            candidate_ref=prepared.state.candidate_ref,
            candidate_sha256=prepared.state.candidate_sha256,
            project_root=project_paths.project_root,
            neb_root=lifecycle_root,
            evaluated_at=evaluated_at,
        )
        qualification_context_ref = runtime.register_neb_qualification_context(
            qualification_context
        )
        qualification_result = runtime.qualify_neb_project(task_ref)
        if (
            qualification_result.status != "internal_review_candidate"
            or qualification_result.qualification is None
            or qualification_result.scientific_success
            or not qualification_result.full_artifact_readback_verified
        ):
            raise RuntimeError("installed NEB project qualification did not reach candidate")
        qualification_evidence = {
            "qualification_performed": True,
            "qualification_context_ref": qualification_context_ref.model_dump(mode="json"),
            "qualification_result_id": qualification_result.result_id,
            "qualification_result_sha256": qualification_result.content_sha256,
            "qualification_status": qualification_result.status,
            "forward_barrier_ev": qualification_result.qualification.forward_barrier_ev,
            "full_artifact_readback_verified": (
                qualification_result.full_artifact_readback_verified
            ),
            "qualification_artifact_ref_count": len(qualification_result.artifact_refs),
        }

    reconstructed_runtime = build_structure_review_service(project_paths.project_root)
    reconstructed = reconstructed_runtime.candidate_ready(
        task_ref=task_ref,
        candidate_locator=candidate_locator,
    )
    if isinstance(reconstructed, VaspStructureReviewLifecycleBlock):
        raise RuntimeError("installed automatic lifecycle reconstruction blocked")
    if (
        not reconstructed.idempotent_replay
        or reconstructed.state.review_receipt_refs != (finalized.review_receipt_ref,)
        or reconstructed.preparation is not None
    ):
        raise RuntimeError("installed automatic lifecycle reconstruction mismatch")
    if qualification_scenario:
        replay = reconstructed_runtime.qualify_neb_project(task_ref)
        if (
            replay.result_id != qualification_evidence["qualification_result_id"]
            or replay.content_sha256 != qualification_evidence["qualification_result_sha256"]
        ):
            raise RuntimeError("installed NEB project qualification replay mismatch")
        qualification_evidence["qualification_replay_identical"] = True

    payload = {
        "status": "pass",
        "task_id": arguments.task_id,
        "acceptance_scenario": arguments.scenario,
        "authorization_id": settings.authorization_ticket.authorization_ticket_id,
        "config_id": settings.config_id,
        "identity_key_id": identity.key_id,
        "identity_record_sha256": identity.identity_record_sha256,
        "install_manifest_sha256": settings.install_manifest_sha256,
        "marker_ref": marker_ref.model_dump(mode="json"),
        "marker_content_sha256": sha256(marker_content).hexdigest(),
        "marker_signature_id": signed.signature_id,
        "marker_retention_class": signed.retention_class,
        "project_root": str(project_paths.project_root),
        "metadata_database_path": str(project_paths.metadata_database_path),
        "object_store_root": str(project_paths.object_store_root),
        "model_id": settings.model_id,
        "raw_and_image_retention_days": settings.retention_days,
        "review_receipt_and_hash_retention": "permanent",
        "automatic_lifecycle": {
            "status": "pass",
            "acceptance_scenario": arguments.scenario,
            "task_ref": task_ref.model_dump(mode="json"),
            "task_context_ref": task_context_ref.model_dump(mode="json"),
            "candidate_sha256": prepared.state.candidate_sha256,
            "preparation_ref": prepared.state.preparation_ref.model_dump(mode="json"),
            "initial_lifecycle_state_ref": prepared.lifecycle_state_ref.model_dump(mode="json"),
            "reconstructed_lifecycle_state_ref": (
                reconstructed.lifecycle_state_ref.model_dump(mode="json")
            ),
            "review_receipt_ref": finalized.review_receipt_ref.model_dump(mode="json"),
            "review_receipt_count": len(reconstructed.state.review_receipt_refs),
            "final_outcome": receipt.outcome.value,
            "reconstructed_from_project_store": True,
            "idempotent_replay": reconstructed.idempotent_replay,
            "model_api_requests": 0,
            "execution_authorized": receipt.execution_authorized,
            "scientific_success": receipt.scientific_success,
            "capability_promotion_performed": receipt.capability_promotion_performed,
            **neb_evidence,
            **qualification_evidence,
        },
    }
    print(
        json.dumps(
            payload,
            ensure_ascii=True,
            separators=(",", ":"),
            sort_keys=True,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
