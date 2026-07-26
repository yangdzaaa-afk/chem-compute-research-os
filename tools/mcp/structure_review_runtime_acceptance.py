from __future__ import annotations

import argparse
import json
import re
from hashlib import sha256
from pathlib import Path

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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, required=True)
    parser.add_argument("--task-id", type=_task_id, required=True)
    parser.add_argument(
        "--scenario",
        choices=("single_structure", "ordered_neb"),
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
        VaspTaskFamily.NEB if arguments.scenario == "ordered_neb" else VaspTaskFamily.STATIC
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
    if arguments.scenario == "ordered_neb":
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
    outputs = tuple(
        CodexHostStructureReviewOutput(
            reviewer_role=role,
            outcome="block",
            findings=(),
            limitations=("installed automatic lifecycle acceptance only; no scientific decision",),
        )
        for role in _REVIEWER_ROLES
    )
    finalized = runtime.finalize(prepared.state.preparation_ref, outputs)
    receipt = finalized.review_receipt
    if receipt.outcome.value != "fail" or any(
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
