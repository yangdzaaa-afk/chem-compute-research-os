from __future__ import annotations

import argparse
import json
from hashlib import sha256
from pathlib import Path

from structure_review_factory import (
    build_structure_review_store,
    load_signed_runtime_config,
    resolve_structure_review_project_paths,
    validate_installed_runtime,
)

from chem_compute_ops import Ed25519SigningIdentity, WindowsDpapiProtector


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
