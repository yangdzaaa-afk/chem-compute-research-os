"""Version-scoped guidance loaded from the local VASP version matrix."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any


def matrix_path(root: str | Path | None = None) -> Path:
    if root is None:
        root = Path(__file__).resolve().parents[2]
    return Path(root) / "references" / "vasp-version-matrix.json"


def load_version_matrix(root: str | Path | None = None) -> dict[str, Any]:
    return json.loads(matrix_path(root).read_text(encoding="utf-8"))


def version_notes(version: str, *, topic: str | None = None, root: str | Path | None = None) -> list[dict[str, Any]]:
    """Return applicable records; unknown versions return verification gates."""

    data = load_version_matrix(root)
    records = data.get("records", [])
    if not version or version == "unknown":
        return [record for record in records if record.get("status") == "verification_required"]
    result: list[dict[str, Any]] = []
    for record in records:
        scopes = record.get("versions", [])
        topic_match = not topic or topic in record.get("topics", []) or "all" in record.get("topics", [])
        version_match = any(_matches_scope(version, scope) for scope in scopes)
        if topic_match and version_match:
            result.append(record)
    return result


def validate_build_identity(identity: Any, *, declared_version: str | None = None) -> dict[str, Any]:
    """Check whether a supplied record identifies one traceable VASP executable.

    A release number alone is insufficient for version-sensitive behavior. The
    caller must bind the executable flavor, backend, build identifier, evidence,
    and provenance to the calculation or the actual executable.
    """
    errors: list[str] = []
    if not isinstance(identity, dict):
        return {
            "valid": False,
            "status": "incomplete_declaration",
            "errors": ["no structured VASP build identity was supplied"],
            "required_fields": ["version", "executable_flavor", "backend", "build_id", "evidence_ids", "provenance"],
            "verification_scope": "structural completeness only; supplied provenance is not independently authenticated by this skill",
        }

    required_values = ("version", "executable_flavor", "backend", "build_id")
    for field in required_values:
        value = identity.get(field)
        if not isinstance(value, str) or not value.strip() or value.strip().casefold() in {"unknown", "n/a", "na", "tbd"}:
            errors.append(f"missing or unknown {field}")
    evidence_ids = identity.get("evidence_ids")
    if not isinstance(evidence_ids, list) or not any(isinstance(value, str) and value.strip() for value in evidence_ids):
        errors.append("evidence_ids must contain at least one traceable record")

    provenance = identity.get("provenance")
    if not isinstance(provenance, dict) or not provenance:
        errors.append("provenance must identify where the build identity was observed")
    else:
        binary_hash = str(provenance.get("binary_sha256", "")).strip().casefold()
        site_build_id = str(provenance.get("site_build_id", "")).strip()
        valid_hash = bool(re.fullmatch(r"[0-9a-f]{64}", binary_hash))
        if not valid_hash and not site_build_id:
            errors.append("provenance needs a binary_sha256 or an explicit site_build_id")
        if not str(provenance.get("source", "")).strip():
            errors.append("provenance.source must identify the observation source")

    supplied_version = str(identity.get("version", "")).strip()
    if declared_version and declared_version != "unknown" and supplied_version and supplied_version != declared_version:
        errors.append(f"build identity version {supplied_version} does not match requested VASP version {declared_version}")

    return {
        "valid": not errors,
        "status": "complete_declaration_unverified" if not errors else "incomplete_declaration",
        "errors": errors,
        "required_fields": ["version", "executable_flavor", "backend", "build_id", "evidence_ids", "provenance"],
        "identity": identity if not errors else None,
        "verification_scope": "structural completeness only; supplied provenance is not independently authenticated by this skill",
    }


def _matches_lower_bound(version: str, scope: str) -> bool:
    """Compare numeric dotted versions for a scope such as ``6.0+``."""

    def parts(value: str) -> tuple[int, ...]:
        match = re.match(r"(\d+(?:\.\d+)*)", value)
        return tuple(int(item) for item in match.group(1).split(".")) if match else ()

    actual, lower = parts(version), parts(scope.rstrip("+"))
    width = max(len(actual), len(lower))
    return (actual + (0,) * (width - len(actual))) >= (lower + (0,) * (width - len(lower)))


def _matches_scope(version: str, scope: str) -> bool:
    """Match ``all``, a lower bound (``6.5.0+``), or an inclusive range."""

    scope = str(scope).strip()
    if scope.casefold() in {"all", "*"}:
        return True
    if scope.endswith("+"):
        return _matches_lower_bound(version, scope)
    if ".." in scope:
        lower, upper = (part.strip() for part in scope.split("..", 1))
        return _matches_lower_bound(version, lower + "+") and _version_at_most(version, upper)
    return version == scope


def _version_at_most(version: str, upper: str) -> bool:
    def parts(value: str) -> tuple[int, ...]:
        match = re.match(r"(\d+(?:\.\d+)*)", value)
        return tuple(int(item) for item in match.group(1).split(".")) if match else ()

    actual, limit = parts(version), parts(upper)
    width = max(len(actual), len(limit))
    return (actual + (0,) * (width - len(actual))) <= (limit + (0,) * (width - len(limit)))
