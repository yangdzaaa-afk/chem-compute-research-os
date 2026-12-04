"""Preview and explicitly save scientific drafts through the existing file store."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from typing import Any

from chem_compute_core.project_scientific import (
    ScientificEditError,
    checked_geometry,
    same_geometry,
)


def read_source(files: Any, path: str, request: Mapping[str, Any], engine: str | None) -> Any:
    files._assert_readable_content(path)
    content, _ = files._read(path)
    files._expect(path, content, request.get("base_sha256"))
    adapter = files.registry.resolve(path, content, kind="structure", engine=engine)
    return content, adapter.read_structure(path, content)


def preview_operation(files: Any, path: str, request: Mapping[str, Any], engine: str | None) -> Any:
    from chem_compute_core.project_structure_candidates import preview_structure_candidate

    _, source = read_source(files, path, request, engine)
    return preview_structure_candidate(
        source,
        request.get("geometry"),
        str(request.get("operation") or ""),
        request.get("parameters") or {},
    )


def conversion(files: Any, path: str, request: Mapping[str, Any], engine: str | None, *, preview: bool) -> Any:
    from chem_compute_core.project_structure_candidates import serialize_structure_candidate

    content, source = read_source(files, path, request, engine)
    adapter = files.registry.resolve(path, content, kind="structure", engine=engine)
    geometry, lineage = candidate_geometry(source, request)
    result = serialize_structure_candidate(
        source,
        geometry,
        str(request.get("target_format") or ""),
        acknowledged_losses=request.get("acknowledged_losses") or (),
        source_content=content,
        engine=engine,
        adapter=adapter,
        require_ack=not preview,
    )
    result["lineage"] = lineage or {
        "source_sha256": source["source_sha256"],
        "source_path": path,
        "operation": "convert",
        "target_format": request.get("target_format"),
    }
    if lineage:
        result["requires_regeneration"] = sorted(set(
            result.get("requires_regeneration", []) + lineage.get("requires_regeneration", [])
        ))
        result["warnings"] = sorted(set(result.get("warnings", []) + lineage.get("warnings", [])))
    if preview:
        result = {key: value for key, value in result.items() if key != "content"}
    return result


def candidate_geometry(source: Mapping[str, Any], request: Mapping[str, Any]) -> Any:
    """Recompute construction provenance; browser-supplied mappings are not authority."""
    from chem_compute_core.project_structure_candidates import (
        geometry_from_source,
        preview_structure_candidate,
    )

    supplied = request.get("geometry") or source
    candidate = request.get("candidate")
    if candidate is None:
        return supplied, None
    if not isinstance(candidate, Mapping):
        raise ScientificEditError("structure_candidate_object_required")
    steps = candidate.get("steps")
    if not isinstance(steps, list) or not steps or len(steps) > 64:
        raise ScientificEditError("structure_candidate_steps_invalid")
    current = candidate.get("initial_geometry") or source
    if current.get("site_ids") != source["site_ids"] or current.get("symbols") != source["symbols"]:
        raise ScientificEditError("structure_candidate_initial_sites_must_match_source")
    original = geometry_from_source(source)
    for key in ("constraints", "site_properties"):
        if current.get(key, original.get(key)) != original.get(key):
            raise ScientificEditError("structure_candidate_initial_properties_require_explicit_step")
    lineage = []
    warnings: list[str] = []
    regeneration: list[str] = []
    for step in steps:
        if not isinstance(step, Mapping):
            raise ScientificEditError("structure_candidate_step_invalid")
        if step.get("operation") == "coordinate_cell_edit":
            edited = checked_geometry((step.get("parameters") or {}).get("geometry", {}))
            _require_same_candidate_sites(current, edited)
            _add_cell_regeneration(source, current, edited, regeneration)
            lineage.append({
                "operation": "explicit_coordinate_cell_edit",
                "before_sha256": _geometry_hash(current), "after_sha256": _geometry_hash(edited),
                "coordinates": "cartesian", "length_unit": "angstrom",
            })
            current = edited
            continue
        preview = preview_structure_candidate(
            source, current, str(step.get("operation") or ""), step.get("parameters") or {}
        )
        current = preview["geometry"]
        lineage.append(preview["lineage"])
        warnings.extend(preview.get("warnings") or [])
        regeneration.extend(preview.get("requires_regeneration") or [])
    _require_same_candidate_sites(current, supplied)
    final_edit = None
    if not same_geometry(current, supplied, atol=1e-9):
        if candidate.get("final_edit") is not True:
            raise ScientificEditError("structure_candidate_preview_changed_recompute_required")
        edited = checked_geometry(supplied)
        edited.setdefault("site_properties", current.get("site_properties", {}))
        # This is the same explicit coordinate/cell edit as a normal save,
        # applied to the recomputed candidate's fixed sites. Target writers
        # still validate cell, constraints, precision and roundtrip semantics.
        final_edit = {
            "operation": "explicit_coordinate_cell_edit",
            "coordinates": "cartesian", "length_unit": "angstrom",
            "before_sha256": _geometry_hash(current), "after_sha256": _geometry_hash(edited),
        }
        _add_cell_regeneration(source, current, edited, regeneration)
        current = edited
    return current, {
        "source_path": source["path"],
        "source_sha256": source["source_sha256"],
        "steps": lineage,
        "warnings": sorted(set(warnings)),
        "requires_regeneration": sorted(set(regeneration)),
        **({"final_edit": final_edit} if final_edit else {}),
    }


def _geometry_hash(geometry: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _require_same_candidate_sites(original: Mapping[str, Any], edited: Mapping[str, Any]) -> None:
    if any(original.get(key) != edited.get(key) for key in ("symbols", "site_ids", "constraints")) or (
        (original.get("site_properties") or {}) != (edited.get("site_properties") or {})
    ):
        raise ScientificEditError("structure_candidate_preview_changed_recompute_required")


def _add_cell_regeneration(source: Any, original: Any, edited: Any, regeneration: Any) -> None:
    if edited["cell"] != original["cell"] or edited["pbc"] != original["pbc"]:
        regeneration.extend(["cell_dependent_parameters", "restart_files"])
        if source.get("engine") == "vasp":
            regeneration.append("kpoints")
