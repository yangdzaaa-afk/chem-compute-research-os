"""Source artifact publication, structure conversion and domain readiness."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
from pathlib import Path

from chem_compute_core.file_output import write_new_text
from chem_mcp_shared import JsonDict

from servers.structure_sources import SOURCE_METADATA_EVIDENCE_CEILING
from servers.structure_values import _optional_string


def build_source_artifact_snapshot(
    arguments: JsonDict,
    *,
    provider: JsonDict,
    source_record: JsonDict,
    raw_content: str | None,
    raw_hash: str | None,
    content_format: str | None,
) -> JsonDict:
    source_artifact_ref = build_source_artifact_ref(source_record)
    artifact = {
        "status": "not_written",
        "source_artifact_ref": source_artifact_ref,
        "provider_id": provider["provider_id"],
        "record_id": source_record.get("record_id"),
        "snapshot_path": None,
        "content_hash": raw_hash,
        "content_format": content_format,
        "byte_size": len(raw_content.encode("utf-8")) if raw_content is not None else None,
        "media_type": source_artifact_media_type(content_format),
        "side_effect_level": "P0_readonly",
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "qualification_boundary": (
            "Source artifact snapshots are local MCP handoff files only; they are not "
            "registered product artifacts, canonical structures, final inputs, or claim evidence"
        ),
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
        "provenance_path": None,
    }
    if not arguments.get("write_source_artifact"):
        return artifact
    if raw_content is None:
        artifact["status"] = "blocked_no_raw_content"
        artifact["blockers"] = ["source_artifact_content_unavailable"]
        return artifact
    artifact_dir_arg = _optional_string(arguments.get("source_artifact_dir"))
    project_root = _optional_string(arguments.get("project_root")) or _optional_string(
        os.environ.get("CHEM_COMPUTE_PROJECT_ROOT")
    )
    artifact_dir = (
        Path(artifact_dir_arg).resolve()
        if artifact_dir_arg
        else (Path(project_root).resolve() / "structures" / "sources")
        if project_root
        else Path(tempfile.mkdtemp(prefix="chem_structure_source_artifacts_")).resolve()
    )
    artifact_dir.mkdir(parents=True, exist_ok=True)
    suffix = source_artifact_suffix(content_format)
    safe_record = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(source_record.get("record_id") or "record"))
    snapshot_path = (
        artifact_dir
        / f"{source_artifact_ref.removeprefix('source-artifact:')}_{safe_record}{suffix}"
    )
    snapshot_reused = write_text_lf_or_reuse(snapshot_path, raw_content)
    content_hash = file_sha256_ref(snapshot_path)
    provenance_path = snapshot_path.with_name(snapshot_path.name + ".source.json")
    provenance = {
        "provider_id": provider["provider_id"],
        "record_id": source_record.get("record_id"),
        "source_url": source_record.get("source_url"),
        "retrieval_status": source_record.get("retrieval_status"),
        "content_format": content_format,
        "content_hash": content_hash,
        "snapshot_path": str(snapshot_path),
        "secret_values_exposed": False,
    }
    provenance_reused = write_new_text_or_reuse(
        provenance_path,
        json.dumps(provenance, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
    )
    artifact.update(
        {
            "status": "reused" if snapshot_reused and provenance_reused else "written",
            "snapshot_path": str(snapshot_path),
            "provenance_path": str(provenance_path),
            "content_hash": content_hash,
            "byte_size": snapshot_path.stat().st_size,
            "side_effect_level": "P2_local_file_write",
            "reused_existing": snapshot_reused and provenance_reused,
        }
    )
    return artifact


def source_artifact_media_type(content_format: str | None) -> str:
    normalized = (content_format or "").strip().lower()
    if normalized in {"poscar", "vasp", "contcar"}:
        return "text/plain; format=vasp-poscar"
    if normalized == "cif":
        return "chemical/x-cif"
    if normalized == "xyz":
        return "chemical/x-xyz"
    return "application/octet-stream" if not normalized else f"text/plain; format={normalized}"


def source_artifact_suffix(content_format: str | None) -> str:
    normalized = (content_format or "").strip().lower()
    if normalized in {"poscar", "vasp"}:
        return ".vasp"
    if normalized == "contcar":
        return ".CONTCAR"
    if normalized in {"cif", "xyz", "json"}:
        return f".{normalized}"
    return ".source"


def write_text_lf(path: Path, text: str) -> None:
    write_new_text(path, text.replace("\r\n", "\n").replace("\r", "\n"), encoding="utf-8")


def write_text_lf_or_reuse(path: Path, text: str) -> bool:
    """Create a text snapshot, or reuse it when the exact bytes already exist."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return write_new_text_or_reuse(path, normalized)


def write_new_text_or_reuse(path: Path, text: str, *, encoding: str = "utf-8") -> bool:
    if path.is_symlink():
        raise FileExistsError(f"existing structure artifact is a symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_text(encoding=encoding) != text:
            raise FileExistsError(f"existing structure artifact conflicts: {path}")
        return True
    write_new_text(path, text, encoding=encoding)
    return False


def source_structure_path(arguments: JsonDict, source_record: JsonDict) -> Path:
    explicit_path = _optional_string(arguments.get("structure_path"))
    if explicit_path:
        return Path(explicit_path).resolve()
    snapshot_path = _optional_string(source_record.get("source_artifact_snapshot_path"))
    if snapshot_path:
        return Path(snapshot_path).resolve()
    raise ValueError("structure_path or source_record.source_artifact_snapshot_path is required")


def prepare_structure_for_canonical_package(
    structure_path: Path, source_record: JsonDict
) -> JsonDict:
    source_format = normalize_source_structure_format(
        _optional_string(source_record.get("content_format")), structure_path
    )
    if not structure_path.exists():
        raise ValueError(f"structure source file does not exist: {structure_path}")
    if source_format in {"poscar", "vasp", "contcar"}:
        return {
            "canonical_structure_path": str(structure_path.resolve()),
            "source_content_format": source_format,
            "canonical_format": "poscar",
            "conversion_rule": "poscar_to_canonical_structure",
            "operation": "canonicalize_poscar_for_task_family",
            "tool_backend": "chem-structure.poscar-parser",
            "warnings": [],
            "blockers": [],
        }
    if source_format == "cif":
        return canonicalize_cif_source_artifact(structure_path)
    raise ValueError(
        "unsupported structure source format for canonical package: "
        f"{source_format}; supported formats are poscar, vasp, contcar, cif"
    )


def normalize_source_structure_format(content_format: str | None, path: Path) -> str:
    normalized = (content_format or "").strip().lower()
    if normalized in {"poscar", "vasp", "contcar", "cif"}:
        return normalized
    suffix = path.suffix.lower()
    if suffix == ".cif":
        return "cif"
    if suffix in {".vasp", ".poscar"}:
        return "poscar"
    if path.name.upper() == "CONTCAR":
        return "contcar"
    return "poscar"


def canonicalize_cif_source_artifact(cif_path: Path) -> JsonDict:
    output_path = cif_path.with_name(f"{cif_path.stem}.canonical.vasp")
    if output_path.exists() and output_path.stat().st_mtime_ns >= cif_path.stat().st_mtime_ns:
        return {
            "canonical_structure_path": str(output_path.resolve()),
            "source_content_format": "cif",
            "canonical_format": "poscar",
            "conversion_rule": "cif_to_canonical_structure",
            "operation": "canonicalize_cif_for_task_family",
            "tool_backend": "pymatgen",
            "warnings": ["reused_existing_canonical_poscar_handoff"],
            "blockers": [],
        }
    try:
        from pymatgen.core import Structure
        from pymatgen.io.vasp import Poscar
    except Exception as exc:  # pragma: no cover - depends on optional runtime.
        raise ValueError("pymatgen is required to canonicalize CIF source artifacts") from exc
    try:
        pmg_structure = Structure.from_file(str(cif_path))
    except Exception as exc:
        raise ValueError(f"failed to parse CIF source artifact: {exc}") from exc
    try:
        Poscar(pmg_structure, sort_structure=False).write_file(str(output_path))
    except Exception as exc:
        raise ValueError(f"failed to write canonical POSCAR from CIF: {exc}") from exc
    return {
        "canonical_structure_path": str(output_path.resolve()),
        "source_content_format": "cif",
        "canonical_format": "poscar",
        "conversion_rule": "cif_to_canonical_structure",
        "operation": "canonicalize_cif_for_task_family",
        "tool_backend": "pymatgen",
        "warnings": [],
        "blockers": [],
    }


def build_structure_domain_readiness(
    *,
    source_record: JsonDict,
    source_artifact: JsonDict,
    prepared: JsonDict,
    conversion_receipt_id: str,
    lineage_ref: str,
    gate_status: str,
    gate_ref: str,
) -> JsonDict:
    blockers: list[str] = []
    source_artifact_ref = _optional_string(source_artifact.get("source_artifact_ref"))
    if not source_artifact_ref:
        blockers.append("missing_source_artifact_ref")
    if not _optional_string(source_artifact.get("content_hash")):
        blockers.append("missing_source_content_hash")
    if not _optional_string(source_artifact.get("content_format")):
        blockers.append("missing_source_content_format")
    if _optional_string(source_artifact.get("snapshot_path")) is None:
        blockers.append("missing_source_artifact_snapshot_path")
    if not _optional_string(prepared.get("canonical_structure_path")):
        blockers.append("missing_canonical_structure_path")
    if not _optional_string(prepared.get("conversion_rule")):
        blockers.append("missing_conversion_rule")
    if not conversion_receipt_id:
        blockers.append("missing_conversion_receipt_ref")
    if not lineage_ref:
        blockers.append("missing_lineage_ref")
    if gate_status != "PASS":
        blockers.append("task_family_structure_gate_failed")
    status = "PASS" if not blockers else "BLOCK"
    return {
        "status": status,
        "blockers": blockers,
        "source_quality": {
            "status": (
                "PASS"
                if source_artifact_ref and not source_record.get("secret_values_exposed")
                else "BLOCK"
            ),
            "source_artifact_ref": source_artifact_ref,
            "content_hash": source_artifact.get("content_hash"),
            "content_format": source_artifact.get("content_format"),
            "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        },
        "canonicalization": {
            "status": (
                "PASS" if _optional_string(prepared.get("canonical_structure_path")) else "BLOCK"
            ),
            "canonical_structure_path": prepared.get("canonical_structure_path"),
            "source_content_format": prepared.get("source_content_format"),
            "canonical_format": prepared.get("canonical_format"),
            "tool_backend": prepared.get("tool_backend"),
        },
        "conversion_receipt": {
            "status": (
                "PASS"
                if conversion_receipt_id and _optional_string(prepared.get("conversion_rule"))
                else "BLOCK"
            ),
            "conversion_receipt_id": conversion_receipt_id,
            "conversion_rule": prepared.get("conversion_rule"),
        },
        "lineage": {
            "status": "PASS" if lineage_ref and source_artifact_ref else "BLOCK",
            "lineage_ref": lineage_ref,
            "parent_ref": source_artifact_ref,
        },
        "task_family_structure_gate": {
            "status": gate_status,
            "gate_ref": gate_ref,
        },
        "evidence_ceiling": "developer_tool_structure_readiness_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def stable_json_hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def file_sha256_ref(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def build_source_artifact_ref(source_record: JsonDict) -> str:
    raw_hash = _optional_string(source_record.get("raw_hash"))
    if raw_hash and raw_hash.startswith("sha256:"):
        return f"source-artifact:{raw_hash.removeprefix('sha256:')[:16]}"
    return f"source-artifact:{stable_json_hash(source_record)[:16]}"


def structure_handoff_gate_status(status: str) -> str:
    normalized = status.strip().lower()
    if normalized == "ok":
        return "PASS"
    if normalized in {"review", "warn", "warning"}:
        return "REVIEW"
    return "BLOCK"
