from __future__ import annotations

import argparse
import json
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

from chem_compute_core import DomainRef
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


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--identity", type=Path, required=True)
    parser.add_argument("--project-root", type=Path, required=True)
    arguments = parser.parse_args()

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
        f"TASK-0196 installed structure-review store acceptance\n"
        f"authorization_id={settings.authorization_ticket.authorization_ticket_id}\n"
        f"runtime_fingerprint_sha256={settings.runtime_fingerprint_sha256}\n"
    ).encode("ascii")
    marker_ref = store.write_artifact(
        content=marker_content,
        object_type="runtime_acceptance_marker",
        media_type="text/plain",
        retention_class="permanent",
        producer_ref="task-0196-installed-runtime-acceptance",
    )
    signed = store.inspect(marker_ref)

    lifecycle_root = project_paths.project_root / "tasks" / "installed-automatic-lifecycle"
    lifecycle_root.mkdir(parents=True, exist_ok=False)
    candidate_path = lifecycle_root / "POSCAR"
    with candidate_path.open("xb") as stream:
        stream.write(_POSCAR)
    task_ref = DomainRef(
        ref_id="task-0196-installed-automatic-lifecycle",
        ref_type="calculation_task",
    )
    task_family_decision = VaspTaskFamilyDecision(
        decision_id="vasp-task-family.static.installed-acceptance.v1",
        request_id="vasp-task-family.request.installed-acceptance.v1",
        task_family=VaspTaskFamily.STATIC,
        candidate_families=[VaspTaskFamily.STATIC],
        required_inputs=["task_family", "periodic_structure", "method_profile"],
    )
    decision = derive_vasp_structure_review_decision(
        task_graph_ref=DomainRef(
            ref_id="task-graph.installed-automatic-lifecycle.v1",
            ref_type="task_graph",
        ),
        modeling_decision_ref=DomainRef(
            ref_id="modeling-decision.installed-automatic-lifecycle.v1",
            ref_type="modeling_decision",
        ),
        task_family_decision=task_family_decision,
        system_model_type="periodic",
        task_intent="installed automatic lifecycle acceptance",
    )
    task_context = VaspStructureReviewTaskContext.issue(
        task_ref=task_ref,
        task_center_readiness_ref=DomainRef(
            ref_id="task-center-readiness.installed-automatic-lifecycle.v1",
            ref_type="task_center_readiness",
        ),
        task_center_readiness_sha256=sha256(
            b"TASK-0196 installed automatic lifecycle readiness"
        ).hexdigest(),
        decision=decision,
    )
    runtime = build_structure_review_service(project_paths.project_root)
    task_context_ref = runtime.register_task_context(task_context)
    prepared = runtime.candidate_ready(
        task_ref=task_ref,
        candidate_locator=candidate_path,
    )
    if isinstance(prepared, VaspStructureReviewLifecycleBlock):
        raise RuntimeError("installed automatic lifecycle unexpectedly blocked")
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
        candidate_locator=candidate_path,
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
            "task_ref": task_ref.model_dump(mode="json"),
            "task_context_ref": task_context_ref.model_dump(mode="json"),
            "candidate_sha256": sha256(_POSCAR).hexdigest(),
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
