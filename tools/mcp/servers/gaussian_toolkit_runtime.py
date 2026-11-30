"""Load the existing Gaussian product and share literal-path and utility boundaries."""

from __future__ import annotations

import os
import posixpath
import sys
from pathlib import Path

from chem_mcp_shared import REMOTE_PROJECT_ROOT, JsonDict, optional_string

PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[3]
).resolve()


GAUSSIAN_SRC = PROJECT_ROOT / "packages" / "chem_compute_gaussian" / "src"


def load_gaussian_toolkit():
    if str(GAUSSIAN_SRC) not in sys.path:
        sys.path.insert(0, str(GAUSSIAN_SRC))
    from chem_compute_gaussian import toolkit as gaussian_toolkit

    return gaussian_toolkit


toolkit = load_gaussian_toolkit()


def load_gaussian_product():
    if str(GAUSSIAN_SRC) not in sys.path:
        sys.path.insert(0, str(GAUSSIAN_SRC))
    import chem_compute_gaussian as gaussian_product

    return gaussian_product


gaussian_product = load_gaussian_product()


def _gaussian_remote_path_blocker(path: str | None) -> str | None:
    """Require an absolute task directory below the configured remote root."""
    raw = optional_string(path)
    root = optional_string(os.environ.get("CHEM_REMOTE_PROJECT_ROOT")) or REMOTE_PROJECT_ROOT
    if not raw:
        return "remote_workdir_required"
    if "\x00" in raw or "\\" in raw or "$" in raw or "~" in raw:
        return "remote_path_must_be_literal_posix"
    if not raw.startswith("/") or not root.startswith("/"):
        return "remote_path_outside_configured_root"
    normalized_root = posixpath.normpath(root).rstrip("/") or "/"
    normalized = posixpath.normpath(raw)
    if normalized != normalized_root and not normalized.startswith(normalized_root + "/"):
        return "remote_path_outside_configured_root"
    if any(part in {".", ".."} for part in raw.split("/")):
        return "remote_path_traversal_forbidden"
    return None


def _input_exists(path: str, backend: str) -> bool:
    if backend in {"remote", "ssh"}:
        return True
    return Path(path).resolve().exists()


def _command_found(command: str) -> bool:
    from shutil import which

    return which(command) is not None


def _developer_utility_boundary(utility: str) -> JsonDict:
    return {
        "execution_surface": "developer_utility_only",
        "utility": utility,
        "formal_capability_ref": "capability.gaussian.checkpoint_postprocess",
        "formal_product_node_created": False,
        "qualification_ceiling": "developer_tool_execution_only",
    }


def _block(reason: str, payload: JsonDict | None = None) -> JsonDict:
    return toolkit.boundary_payload(
        {**(payload or {}), "blockers": [reason]},
        status="BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )
