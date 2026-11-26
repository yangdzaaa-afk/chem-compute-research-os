"""Bind the selected modeling path to existing project VASP preparation."""

from __future__ import annotations

import errno
import hashlib
import json
import os
import re
from pathlib import Path

from chem_compute_core.file_output import publish_new_bytes
from chem_compute_vasp.modeling import NebCandidatePath, review_neb_candidate_path
from servers.authorization import assert_no_reparse_path


def safe_neb_artifact_name(name: str) -> bool:
    return bool(
        re.fullmatch(
            r"(?:INCAR|KPOINTS|neb-path\.json|neb\.dat|NEB\.dat|vasp\.err|"
            r"[0-9]{2,3}/(?:POSCAR|CONTCAR|OUTCAR|OSZICAR|vasprun\.xml|vasp\.err))",
            name,
        )
    )


def neb_candidate_inputs(arguments, bundle_arguments, *, project_root: Path, directory: Path):
    """Check the complete path before the input compiler or remote writer runs."""
    path = NebCandidatePath.model_validate(arguments["neb_path"])
    review = review_neb_candidate_path(path)
    if review["status"] != "ok":
        raise ValueError("neb_candidate_review_blocked:" + ",".join(review["blockers"]))
    if arguments.get("task_family") != "neb":
        raise ValueError("neb_candidate_requires_neb_task_family")
    if bundle_arguments.get("task_family", "neb") != "neb":
        raise ValueError("neb_candidate_input_task_family_conflict")
    if arguments.get("remote_input_sources") or arguments.get("candidate_source"):
        raise ValueError("neb_candidate_input_source_conflict")
    if any(key in bundle_arguments for key in ("poscar_path", "poscar_content")):
        raise ValueError("neb_candidate_poscar_source_conflict")
    overrides = dict(bundle_arguments.get("incar_overrides") or {})
    image_setting = next((value for key, value in overrides.items() if key.upper() == "IMAGES"), None)
    if image_setting is not None and str(image_setting).strip() != str(path.intermediate_image_count):
        raise ValueError("neb_images_incar_mismatch")
    # IMAGES follows the explicitly chosen path length; every other method
    # setting retains the existing compiler's versioned behavior.
    overrides["IMAGES"] = path.intermediate_image_count
    reasons = dict(bundle_arguments.get("parameter_reasons") or {})
    if not any(name.upper() == "IMAGES" for name in reasons):
        reasons["IMAGES"] = (
            f"经核对的 NEB 路径在两个端点之间有 {path.intermediate_image_count} 张中间图像。"
            "此值用于匹配实际输入图像目录。"
        )
    bundle = {
        **bundle_arguments,
        "poscar_content": review["images"][0]["poscar_content"],
        "incar_overrides": overrides,
        "parameter_reasons": reasons,
    }
    contents = {
        "neb-path.json": json.dumps(
            path.model_dump(mode="json"), sort_keys=True, separators=(",", ":")
        ).encode("utf-8"),
        **{
            image["image_id"] + "/POSCAR": image["poscar_content"].encode("utf-8")
            for image in review["images"]
        },
    }
    for name, data in contents.items():
        destination = directory / name
        assert_no_reparse_path(project_root, destination)
        if destination.exists() and (not destination.is_file() or destination.read_bytes() != data):
            raise ValueError("neb_candidate_input_conflict:" + name)
    return path, review, bundle, contents


def write_neb_candidate_inputs(directory: Path, contents: dict[str, bytes]) -> None:
    for name, data in contents.items():
        destination = directory / name
        if not destination.exists():
            destination.parent.mkdir(parents=True, exist_ok=True)
            try:
                publish_new_bytes(destination, data)
            except OSError as exc:
                # The workspace's exFAT volume does not support hard-link
                # publication. Preserve exclusive creation and verify bytes
                # when the shared atomic publisher cannot operate there.
                if exc.errno not in {errno.EOPNOTSUPP, errno.ENOTSUP}:
                    raise
                with destination.open("xb") as handle:
                    if handle.write(data) != len(data):
                        raise OSError("neb_candidate_input_write_incomplete") from None
                    handle.flush()
                    os.fsync(handle.fileno())
                if destination.read_bytes() != data:
                    raise OSError("neb_candidate_input_readback_mismatch") from None


def neb_input_identity_matches(identity, contents):
    return all(
        isinstance(identity.get(name), dict)
        and identity[name].get("sha256") == hashlib.sha256(data).hexdigest()
        for name, data in contents.items() if name != "neb-path.json"
    )
