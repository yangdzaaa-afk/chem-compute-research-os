from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any, SupportsFloat, SupportsIndex, SupportsInt, cast

from PIL import Image

if __package__:
    from .structure_review_coverage import _matches_expected_atom_color
    from .structure_review_profiles import (
        OVITO_INTEL_MAC_RENDER_PROFILE,
        OVITO_RENDER_PROFILE,
        RawVaspRenderRequest,
        RenderBackendFailure,
        RenderBackendProfile,
        RenderIntegrityError,
        build_camera_manifest,
        canonical_json_bytes,
        snapshot_raw_vasp_source,
        species_style,
        validate_raw_vasp_snapshot,
        write_content_addressed_json,
    )
    from .structure_review_rules import (
        StructureSemanticRecord,
        finalize_backend_result,
        validate_raw_vasp_source,
        validate_render_output,
        write_backend_manifests,
    )
    from .structure_review_runtime import (
        _probe_package_versions,
        build_runtime_process_manifest,
        runtime_source_files_for_process,
    )
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from structure_review_coverage import _matches_expected_atom_color  # type: ignore[no-redef]
    from structure_review_profiles import (  # type: ignore[no-redef]
        OVITO_INTEL_MAC_RENDER_PROFILE,
        OVITO_RENDER_PROFILE,
        RawVaspRenderRequest,
        RenderBackendFailure,
        RenderBackendProfile,
        RenderIntegrityError,
        build_camera_manifest,
        canonical_json_bytes,
        snapshot_raw_vasp_source,
        species_style,
        validate_raw_vasp_snapshot,
        write_content_addressed_json,
    )
    from structure_review_rules import (  # type: ignore[no-redef]
        StructureSemanticRecord,
        finalize_backend_result,
        validate_raw_vasp_source,
        validate_render_output,
        write_backend_manifests,
    )
    from structure_review_runtime import (  # type: ignore[no-redef]
        _probe_package_versions,
        build_runtime_process_manifest,
        runtime_source_files_for_process,
    )

OVITO_DEPTH_CONTROL_POLICY = "fixed_camera_with_validated_scene_depth"
OVITO_DEPTH_CONTROL_LIMITATION = (
    "ovito_3.15.5_no_explicit_clipping_range_api;fixed_camera_and_manifest_depth_bounds_only"
)
_NUMERIC_THREAD_ENV = {
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}


def _single_thread_subprocess_env() -> dict[str, str]:
    return {**os.environ, **_NUMERIC_THREAD_ENV}


def probe_ovito_render_profile(python_executable: Path) -> RenderBackendProfile:
    """Select an exact supported profile using the configured interpreter."""
    installed = _probe_package_versions(python_executable, ("ovito",))["ovito"]
    for profile in (OVITO_RENDER_PROFILE, OVITO_INTEL_MAC_RENDER_PROFILE):
        if installed == profile.parser_version:
            return profile
    raise RenderBackendFailure(f"unsupported_ovito_runtime_version:{installed}")


def render_ovito_raw_vasp(
    request: RawVaspRenderRequest,
    *,
    python_executable: Path,
    timeout_seconds: int = 180,
) -> Any:
    _require_ovito_profile(request)
    request_file = _prepare_request(request)
    command = (
        str(python_executable),
        str(Path(__file__).resolve()),
        "--worker-request",
        str(request_file),
    )
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
            env=_single_thread_subprocess_env(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderBackendFailure("subprocess_timeout:ovito") from exc
    except OSError as exc:
        raise RenderBackendFailure(f"subprocess_start_failed:ovito:{exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "no worker diagnostics").strip()
        raise RenderBackendFailure(f"subprocess_failed:ovito:{detail[-1200:]}")
    try:
        return validate_render_output(
            request,
            expected_runtime_interpreters={
                "a.ovito.raw-parse-tachyon-render": python_executable,
            },
            expected_runtime_source_files={
                "a.ovito.raw-parse-tachyon-render": runtime_source_files_for_process(
                    "a.ovito.raw-parse-tachyon-render"
                ),
            },
        )
    except (RenderIntegrityError, OSError, ValueError) as exc:
        raise RenderBackendFailure(f"render_output_invalid:ovito:{exc}") from exc


def _prepare_request(request: RawVaspRenderRequest) -> Path:
    output = Path(request.output_directory)
    if output.exists() and any(output.iterdir()):
        raise RenderBackendFailure("output_directory_not_isolated")
    output.mkdir(parents=True, exist_ok=True)
    try:
        snapshot_raw_vasp_source(
            Path(request.raw_source_locator),
            expected_sha256=request.raw_input_sha256,
            output_directory=output,
        )
    except (OSError, RenderIntegrityError) as exc:
        raise RenderBackendFailure(f"request_preparation_failed:ovito:{exc}") from exc
    request_file = output / "backend-request.json"
    request_file.write_bytes(canonical_json_bytes(request.to_dict()))
    return request_file


def _require_ovito_profile(request: RawVaspRenderRequest) -> None:
    profile = request.profile
    supported = (OVITO_RENDER_PROFILE, OVITO_INTEL_MAC_RENDER_PROFILE)
    if not any(
        profile.to_dict()
        == candidate.for_system_kind(
            profile.system_kind, surface_normal=profile.surface_normal
        ).to_dict()
        for candidate in supported
    ):
        raise RenderBackendFailure("backend_profile_mismatch:ovito")


def _worker(request_file: Path) -> None:
    request_payload = _load_request_payload(request_file)
    request = RawVaspRenderRequest.from_dict(request_payload)
    _require_ovito_profile(request)
    output = Path(request.output_directory)
    if output.resolve() != request_file.resolve().parent:
        raise RenderIntegrityError("worker_output_directory_mismatch")
    raw_path = validate_raw_vasp_snapshot(output, request.raw_input_sha256)
    validate_raw_vasp_source(raw_path, request.raw_input_sha256)
    if version("ovito") != request.profile.parser_version:
        raise RenderIntegrityError("ovito_runtime_version_mismatch")
    started_at = _utc_now()

    import numpy as np
    from ovito.io import import_file
    from ovito.modifiers import PythonModifier, WrapPeriodicImagesModifier
    from ovito.vis import TachyonRenderer, Viewport

    pipeline = import_file(str(raw_path), input_format="vasp")
    data: Any = pipeline.compute()
    matrix = np.asarray(data.cell.matrix, dtype=np.float64)
    lattice = matrix[:, :3].T
    origin = matrix[:, 3]
    positions = np.asarray(data.particles["Position"], dtype=np.float64)
    fractional = np.linalg.solve(matrix[:, :3], (positions - origin).T).T
    particle_types = data.particles["Particle Type"]
    type_name_by_id = {int(item.id): str(item.name) for item in particle_types.types}
    species = tuple(type_name_by_id[int(value)] for value in np.asarray(particle_types))
    semantic = StructureSemanticRecord.from_values(
        parser_path_id="ovito.vasp.raw",
        parser_version=version("ovito"),
        species=species,
        pbc=tuple(bool(value) for value in data.cell.pbc),
        lattice=lattice.tolist(),
        fractional_coordinates=fractional.tolist(),
        selective_dynamics_fixed=None,
        raw_input_sha256=request.raw_input_sha256,
    )
    camera_manifest = build_camera_manifest(semantic, request.profile)
    scene_manifest = _ovito_scene_manifest(request, semantic)
    manifests = write_backend_manifests(
        request,
        semantic,
        camera_manifest,
        scene_manifest,
        scene_prefix="ovito-scene",
    )
    runtime_manifest = build_runtime_process_manifest(
        request,
        process_id="a.ovito.raw-parse-tachyon-render",
        chain_id="A",
        package_versions={"numpy": version("numpy"), "ovito": version("ovito")},
        loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
        source_files=runtime_source_files_for_process("a.ovito.raw-parse-tachyon-render"),
    )
    runtime_file, runtime_sha = write_content_addressed_json(
        output,
        "runtime-a-ovito",
        runtime_manifest,
    )

    def apply_fixed_style(_frame: int, mutable_data: Any) -> None:
        for particle_type in mutable_data.particles_.particle_types_.types_:
            style = species_style(str(particle_type.name), request.profile)
            color = _float_tuple(style["color_rgba"])
            particle_type.color = tuple(value / 255.0 for value in color[:3])
            particle_type.radius = _as_float(style["radius_angstrom"])
        mutable_data.cell_.vis.enabled = True
        mutable_data.cell_.vis.render_cell = True
        mutable_data.cell_.vis.rendering_color = tuple(
            value / 255.0 for value in request.profile.cell_color_rgba[:3]
        )

    pipeline.modifiers.append(WrapPeriodicImagesModifier())
    pipeline.modifiers.append(PythonModifier(function=apply_fixed_style))
    cell_visual = pipeline.compute().cell.vis

    renderer = TachyonRenderer()
    renderer.antialiasing = False
    renderer.ambient_occlusion = False
    renderer.depth_of_field = False
    renderer.shadows = False
    raw_panels: dict[str, Path] = {}
    pipeline.add_to_scene()
    try:
        for view in _camera_views(camera_manifest):
            view_id = str(view["view_id"])
            _validate_ovito_depth_policy(view)
            fov, cell_line_width_world = _ovito_orthographic_metrics(
                parallel_scale=_as_float(view["parallel_scale"]),
                line_width_pixels=request.profile.cell_line_width,
                image_height_pixels=request.profile.image_height,
            )
            cell_visual.line_width = cell_line_width_world
            viewport = Viewport(type=Viewport.Type.Ortho)
            viewport.camera_dir = _float_triple(view["look_direction"])
            viewport.camera_up = _float_triple(view["up"])
            viewport.camera_pos = _float_triple(view["camera_position"])
            viewport.fov = fov
            raw_panel = output / f".renderer-{view_id}.png"
            viewport.render_image(
                filename=str(raw_panel),
                size=(request.profile.image_width, request.profile.image_height),
                background=(1.0, 1.0, 1.0),
                alpha=False,
                renderer=renderer,
                crop=False,
                stop_on_error=True,
            )
            _validate_ovito_output_coverage(
                raw_panel,
                view=view,
                target=cast("Sequence[object]", camera_manifest["target"]),
                semantic=semantic,
                profile=request.profile,
            )
            raw_panels[view_id] = raw_panel
    finally:
        pipeline.remove_from_scene()

    finalize_backend_result(
        request,
        semantic,
        camera_manifest,
        manifests,
        raw_panels,
        runtime_manifest_refs=(
            {
                "process_id": "a.ovito.raw-parse-tachyon-render",
                "manifest_file": runtime_file,
                "manifest_sha256": runtime_sha,
            },
        ),
        started_at=started_at,
        limitations=(
            "ovito_native_parser_does_not_expose_selective_dynamics",
            OVITO_DEPTH_CONTROL_LIMITATION.replace("3.15.5", request.profile.renderer_version),
        ),
        runtime_interpreters={
            "a.ovito.raw-parse-tachyon-render": Path(sys.executable),
        },
        runtime_source_files={
            "a.ovito.raw-parse-tachyon-render": runtime_source_files_for_process(
                "a.ovito.raw-parse-tachyon-render"
            ),
        },
    )


def _ovito_orthographic_metrics(
    *,
    parallel_scale: float,
    line_width_pixels: float,
    image_height_pixels: int,
) -> tuple[float, float]:
    fov = float(parallel_scale)
    world_units_per_pixel = 2.0 * fov / image_height_pixels
    return fov, float(line_width_pixels) * world_units_per_pixel


def _validate_ovito_depth_policy(view: Mapping[str, object]) -> None:
    scene = view.get("scene_view_depth_bounds")
    clipping = view.get("clipping_range")
    if (
        isinstance(scene, (str, bytes))
        or not isinstance(scene, Sequence)
        or len(scene) != 2
        or isinstance(clipping, (str, bytes))
        or not isinstance(clipping, Sequence)
        or len(clipping) != 2
    ):
        raise RenderIntegrityError("ovito_depth_policy_manifest_invalid")
    scene_min, scene_max = (float(value) for value in scene)
    near, far = (float(value) for value in clipping)
    if near > scene_min or far < scene_max:
        raise RenderIntegrityError("ovito_depth_bounds_outside_clipping")


def _validate_ovito_output_coverage(
    panel_path: Path,
    *,
    view: Mapping[str, object],
    target: Sequence[object],
    semantic: StructureSemanticRecord,
    profile: RenderBackendProfile,
) -> None:
    if not panel_path.is_file():
        raise RenderIntegrityError("ovito_output_panel_missing")
    if len(target) != 3:
        raise RenderIntegrityError("ovito_output_target_invalid")
    try:
        width = int(profile.image_width)
        height = int(profile.image_height)
        target_vector = _float_tuple(target)
        look = _float_tuple(view["look_direction"])
        up = _float_tuple(view["up"])
        parallel_scale = _as_float(view["parallel_scale"])
    except (KeyError, TypeError, ValueError) as exc:
        raise RenderIntegrityError("ovito_output_projection_invalid") from exc
    if (
        width <= 0
        or height <= 0
        or parallel_scale <= 0
        or not all(math.isfinite(value) for value in (*target_vector, *look, *up, parallel_scale))
    ):
        raise RenderIntegrityError("ovito_output_projection_invalid")

    right = (
        look[1] * up[2] - look[2] * up[1],
        look[2] * up[0] - look[0] * up[2],
        look[0] * up[1] - look[1] * up[0],
    )
    right_norm = math.sqrt(sum(value * value for value in right))
    if right_norm <= 1e-12:
        raise RenderIntegrityError("ovito_output_projection_basis_invalid")
    right = (right[0] / right_norm, right[1] / right_norm, right[2] / right_norm)

    def cartesian(fractional: Sequence[float]) -> tuple[float, float, float]:
        lattice = semantic.lattice_angstrom
        values = [
            sum(float(fractional[row]) * float(lattice[row][axis]) for row in range(3))
            for axis in range(3)
        ]
        return (values[0], values[1], values[2])

    def pixel(point: Sequence[float]) -> tuple[float, float]:
        offset = tuple(float(point[index]) - target_vector[index] for index in range(3))
        projected_x = sum(offset[index] * right[index] for index in range(3))
        projected_y = sum(offset[index] * up[index] for index in range(3))
        return (
            (0.5 + projected_x / (2.0 * parallel_scale)) * width,
            (0.5 - projected_y / (2.0 * parallel_scale)) * height,
        )

    with Image.open(panel_path) as source:
        if source.size != (width, height) or source.mode != profile.color_mode:
            raise RenderIntegrityError("ovito_output_panel_shape_invalid")
        pixels = cast(
            "list[tuple[int, int, int, int]]",
            list(source.convert("RGBA").get_flattened_data()),
        )

    background = tuple(int(value) for value in profile.background_rgba)
    frame_margin = max(2, math.ceil(float(profile.cell_line_width)))
    edge_pixels: list[tuple[int, int]] = []
    for index, observed in enumerate(pixels):
        if observed == background:
            continue
        x = index % width
        y = index // width
        if (
            x < frame_margin
            or x >= width - frame_margin
            or y < frame_margin
            or y >= height - frame_margin
        ):
            edge_pixels.append((x, y))
    if edge_pixels:
        raise RenderIntegrityError(f"ovito_safe_frame_violated:{edge_pixels[0]}")

    atom_radius_pixels = float(profile.atom_radius_angstrom) * height / (2.0 * parallel_scale)
    search_radius = max(3, math.ceil(atom_radius_pixels * 0.72))
    minimum_matches = max(8, math.ceil(math.pi * search_radius * search_radius * 0.01))
    for atom_index, (symbol, fractional) in enumerate(
        zip(semantic.species, semantic.wrapped_fractional_coordinates, strict=True)
    ):
        center_x, center_y = pixel(cartesian(fractional))
        if not all(math.isfinite(value) for value in (center_x, center_y)):
            raise RenderIntegrityError(f"ovito_atom_projection_invalid:{atom_index}")
        if (
            center_x - search_radius < frame_margin
            or center_x + search_radius >= width - frame_margin
            or center_y - search_radius < frame_margin
            or center_y + search_radius >= height - frame_margin
        ):
            raise RenderIntegrityError(f"ovito_safe_frame_violated:atom_{atom_index}")
        expected_color = _rgba_tuple(species_style(symbol, profile)["color_rgba"])
        matches = 0
        left = max(0, math.floor(center_x - search_radius))
        right_edge = min(width, math.ceil(center_x + search_radius + 1))
        top = max(0, math.floor(center_y - search_radius))
        bottom = min(height, math.ceil(center_y + search_radius + 1))
        radius_squared = search_radius * search_radius
        for y in range(top, bottom):
            for x in range(left, right_edge):
                if (x - center_x) ** 2 + (y - center_y) ** 2 > radius_squared:
                    continue
                if _matches_expected_atom_color(pixels[y * width + x], expected_color):
                    matches += 1
        if matches < minimum_matches:
            raise RenderIntegrityError(
                f"ovito_atom_coverage_missing:{atom_index}:{matches}<{minimum_matches}"
            )


def _ovito_scene_manifest(
    request: RawVaspRenderRequest,
    semantic: StructureSemanticRecord,
) -> dict[str, object]:
    return {
        "schema_version": "chem_compute_vasp.ovito_native_scene.v1",
        "chain_id": "A",
        "created_from_parser_path_id": "ovito.vasp.raw",
        "raw_input_sha256": request.raw_input_sha256,
        "render_input": "ovito.pipeline.native",
        "atom_count": semantic.atom_count,
        "species": list(semantic.species),
        "atom_styles": [
            {"species": symbol, **species_style(symbol, request.profile)}
            for symbol in dict.fromkeys(semantic.species)
        ],
        "cell_edge_count": 12,
        "cell_color_rgba": list(request.profile.cell_color_rgba),
        "cell_line_width": request.profile.cell_line_width,
    }


def _load_request_payload(path: Path) -> Mapping[str, object]:
    data = path.read_bytes()
    try:
        payload = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RenderIntegrityError("worker_request_invalid_json") from exc
    if not isinstance(payload, Mapping):
        raise RenderIntegrityError("worker_request_must_be_mapping")
    if data != canonical_json_bytes(payload):
        raise RenderIntegrityError("worker_request_not_canonical_json")
    return payload


def _camera_views(manifest: Mapping[str, object]) -> tuple[Mapping[str, object], ...]:
    views = manifest.get("views")
    if not isinstance(views, Sequence):
        raise RenderIntegrityError("camera_views_missing")
    result = []
    for view in views:
        if not isinstance(view, Mapping):
            raise RenderIntegrityError("camera_view_invalid")
        result.append(view)
    return tuple(result)


def _as_float(value: object) -> float:
    # Manifests are JSON; malformed values still raise TypeError/ValueError at runtime.
    return float(cast("str | SupportsFloat | SupportsIndex", value))


def _float_tuple(value: object) -> tuple[float, ...]:
    return tuple(_as_float(item) for item in cast("Iterable[object]", value))


def _float_triple(value: object) -> tuple[float, float, float]:
    # Length is checked by the camera manifest validator before rendering.
    return cast("tuple[float, float, float]", _float_tuple(value))


def _rgba_tuple(value: object) -> tuple[int, int, int, int]:
    return cast(
        "tuple[int, int, int, int]",
        tuple(int(cast("str | SupportsInt", item)) for item in cast("Iterable[object]", value)),
    )


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--worker-request", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        _worker(args.worker_request)
    except Exception as exc:
        print(f"worker_error:{type(exc).__name__}:{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["probe_ovito_render_profile", "render_ovito_raw_vasp"]
