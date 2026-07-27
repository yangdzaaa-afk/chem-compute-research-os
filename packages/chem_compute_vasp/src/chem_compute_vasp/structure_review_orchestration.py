from __future__ import annotations

import json
from collections.abc import Mapping
from pathlib import Path

if __package__:
    from .structure_review_profiles import (
        RawVaspRenderRequest,
        RenderIntegrityError,
        canonical_json_bytes,
        validate_raw_vasp_snapshot,
    )
    from .structure_review_rules import (
        SemanticComparison,
        compare_three_parser_semantics,
        load_backend_semantic,
        parse_pymatgen_vasp_semantic,
        validate_render_output,
    )
else:
    from structure_review_profiles import (  # type: ignore[no-redef]
        RawVaspRenderRequest,
        RenderIntegrityError,
        canonical_json_bytes,
        validate_raw_vasp_snapshot,
    )
    from structure_review_rules import (  # type: ignore[no-redef]
        SemanticComparison,
        compare_three_parser_semantics,
        load_backend_semantic,
        parse_pymatgen_vasp_semantic,
        validate_render_output,
    )


def validate_dual_render_consensus(
    ovito_output_directory: Path,
    pyvista_output_directory: Path,
) -> SemanticComparison:
    """Validate both backend receipts and require the full parser consensus."""

    ovito_request = _load_request(ovito_output_directory)
    pyvista_request = _load_request(pyvista_output_directory)
    if ovito_request.profile.backend_id != "ovito-tachyon":
        raise RenderIntegrityError("dual_render_ovito_profile_mismatch")
    if pyvista_request.profile.backend_id != "ase-pyvista-vtk":
        raise RenderIntegrityError("dual_render_pyvista_profile_mismatch")
    if ovito_request.raw_input_sha256 != pyvista_request.raw_input_sha256:
        raise RenderIntegrityError("dual_render_raw_input_mismatch")

    validate_render_output(ovito_request)
    validate_render_output(pyvista_request)
    ovito_semantic = load_backend_semantic(ovito_output_directory)
    ase_semantic = load_backend_semantic(pyvista_output_directory)
    ovito_snapshot = validate_raw_vasp_snapshot(
        ovito_output_directory,
        ovito_request.raw_input_sha256,
    )
    pyvista_snapshot = validate_raw_vasp_snapshot(
        pyvista_output_directory,
        pyvista_request.raw_input_sha256,
    )
    if ovito_snapshot.read_bytes() != pyvista_snapshot.read_bytes():
        raise RenderIntegrityError("dual_render_raw_snapshot_mismatch")
    pymatgen_semantic = parse_pymatgen_vasp_semantic(
        ovito_snapshot,
        expected_sha256=ovito_request.raw_input_sha256,
    )
    return compare_three_parser_semantics(
        ovito_semantic,
        ase_semantic,
        pymatgen_semantic,
    )


def _load_request(output_directory: Path) -> RawVaspRenderRequest:
    path = output_directory / "backend-request.json"
    if not path.is_file():
        raise RenderIntegrityError("backend_request_missing")
    data = path.read_bytes()
    try:
        payload = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RenderIntegrityError("backend_request_invalid_json") from exc
    if not isinstance(payload, Mapping) or data != canonical_json_bytes(payload):
        raise RenderIntegrityError("backend_request_not_canonical_json")
    return RawVaspRenderRequest.from_dict(payload)


__all__ = ["validate_dual_render_consensus"]
