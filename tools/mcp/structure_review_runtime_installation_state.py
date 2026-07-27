from __future__ import annotations

import json
from hashlib import sha256
from pathlib import Path
from typing import Protocol

if __package__:
    from .structure_review_runtime_deployment_contracts import _require_sha256
else:
    from structure_review_runtime_deployment_contracts import _require_sha256


class InstallationStateError(RuntimeError):
    pass


class IndependentInstallationPlan(Protocol):
    installation_root: Path
    existing_install_manifest_sha256: str | None
    existing_identity_record_sha256: str | None
    existing_runtime_config_sha256: str | None
    existing_runtime_manifest_binding_sha256: str | None
    allow_runtime_manifest_rebinding: bool


def inspect_independent_installation(root: Path) -> dict[str, str] | None:
    manifest_path = root / "install-manifest.json"
    identity_path = root / "identity" / "structure-review-ed25519.json"
    runtime_config_path = root / "config" / "structure-review-runtime.json"
    required_directories = (root / "packages", root / "tools")
    required_files = (manifest_path, identity_path, runtime_config_path)
    if not all(path.is_dir() for path in required_directories) or not all(
        path.is_file() for path in required_files
    ):
        return None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        runtime_config = json.loads(runtime_config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(manifest, dict) or manifest.get("schema_version") != (
        "chem_compute_mcp.independent_install_manifest.v1"
    ):
        return None
    if not isinstance(runtime_config, dict):
        return None
    runtime_settings = runtime_config.get("settings")
    if not isinstance(runtime_settings, dict):
        return None
    runtime_manifest_binding = runtime_settings.get("install_manifest_sha256")
    if not isinstance(runtime_manifest_binding, str):
        return None
    try:
        runtime_manifest_binding_sha256 = _require_sha256(runtime_manifest_binding)
    except ValueError:
        return None
    return {
        "install_manifest_sha256": sha256(manifest_path.read_bytes()).hexdigest(),
        "identity_record_sha256": sha256(identity_path.read_bytes()).hexdigest(),
        "runtime_config_sha256": sha256(runtime_config_path.read_bytes()).hexdigest(),
        "runtime_manifest_binding_sha256": runtime_manifest_binding_sha256,
    }


def verify_independent_installation_bindings(
    plan: IndependentInstallationPlan,
) -> dict[str, str]:
    observation = inspect_independent_installation(plan.installation_root)
    if observation is None:
        raise InstallationStateError("independent installation is invalid")
    bindings = (
        (
            observation["install_manifest_sha256"],
            plan.existing_install_manifest_sha256,
            "install manifest",
        ),
        (
            observation["identity_record_sha256"],
            plan.existing_identity_record_sha256,
            "identity record",
        ),
        (
            observation["runtime_config_sha256"],
            plan.existing_runtime_config_sha256,
            "runtime config",
        ),
    )
    for actual, expected, label in bindings:
        if actual != expected:
            raise InstallationStateError(f"existing {label} hash mismatch")
    actual_manifest_sha256 = observation["install_manifest_sha256"]
    runtime_manifest_binding_sha256 = observation["runtime_manifest_binding_sha256"]
    if runtime_manifest_binding_sha256 != actual_manifest_sha256:
        if not plan.allow_runtime_manifest_rebinding:
            raise InstallationStateError("existing runtime manifest binding mismatch")
        if runtime_manifest_binding_sha256 != (plan.existing_runtime_manifest_binding_sha256):
            raise InstallationStateError("existing runtime manifest binding hash mismatch")
    elif plan.allow_runtime_manifest_rebinding:
        raise InstallationStateError("runtime manifest rebinding is not required")
    return observation


def is_legacy_bridge_installation(installation_root: Path) -> bool:
    if not installation_root.is_dir():
        return False
    required_legacy_paths = (
        installation_root / "chem_mcp_server.py",
        installation_root / "chem_mcp_shared.py",
        installation_root / "servers",
    )
    independent_or_persistent_paths = (
        installation_root / "install-manifest.json",
        installation_root / "packages",
        installation_root / "tools",
        installation_root / "identity" / "structure-review-ed25519.json",
        installation_root / "config" / "structure-review-runtime.json",
    )
    return all(path.exists() for path in required_legacy_paths) and not any(
        path.exists() for path in independent_or_persistent_paths
    )


__all__ = [
    "InstallationStateError",
    "inspect_independent_installation",
    "is_legacy_bridge_installation",
    "verify_independent_installation_bindings",
]
