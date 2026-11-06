from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from typing import Any, SupportsFloat, SupportsIndex, cast

if __package__:
    from .structure_review_profiles import (
        PYVISTA_RENDER_PROFILE,
        RawVaspRenderRequest,
        RenderBackendFailure,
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
        parse_ase_vasp_semantic,
        validate_render_output,
        write_backend_manifests,
    )
    from .structure_review_runtime import (
        build_runtime_process_manifest,
        runtime_source_files_for_process,
    )
else:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from structure_review_profiles import (  # type: ignore[no-redef]
        PYVISTA_RENDER_PROFILE,
        RawVaspRenderRequest,
        RenderBackendFailure,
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
        parse_ase_vasp_semantic,
        validate_render_output,
        write_backend_manifests,
    )
    from structure_review_runtime import (  # type: ignore[no-redef]
        build_runtime_process_manifest,
        runtime_source_files_for_process,
    )


_NUMERIC_THREAD_ENV = {
    "OPENBLAS_NUM_THREADS": "1",
    "OMP_NUM_THREADS": "1",
    "MKL_NUM_THREADS": "1",
    "NUMEXPR_NUM_THREADS": "1",
}


def _single_thread_subprocess_env() -> dict[str, str]:
    return {**os.environ, **_NUMERIC_THREAD_ENV}


def render_pyvista_raw_vasp(
    request: RawVaspRenderRequest,
    *,
    main_python_executable: Path,
    render_python_executable: Path,
    timeout_seconds: int = 180,
) -> Any:
    _require_pyvista_profile(request)
    request_file = _prepare_request(request)
    command = (
        str(main_python_executable),
        str(Path(__file__).resolve()),
        "ase-worker",
        "--request",
        str(request_file),
        "--render-python",
        str(render_python_executable),
        "--nested-timeout",
        str(timeout_seconds),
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
        raise RenderBackendFailure("subprocess_timeout:ase-pyvista") from exc
    except OSError as exc:
        raise RenderBackendFailure(f"subprocess_start_failed:ase-pyvista:{exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "no worker diagnostics").strip()
        raise RenderBackendFailure(f"subprocess_failed:ase-pyvista:{detail[-1200:]}")
    try:
        return validate_render_output(
            request,
            expected_runtime_interpreters={
                "b.ase.raw-parse": main_python_executable,
                "b.pyvista-vtk.dto-render": render_python_executable,
            },
            expected_runtime_source_files={
                "b.ase.raw-parse": runtime_source_files_for_process("b.ase.raw-parse"),
                "b.pyvista-vtk.dto-render": runtime_source_files_for_process(
                    "b.pyvista-vtk.dto-render"
                ),
            },
        )
    except (RenderIntegrityError, OSError, ValueError) as exc:
        raise RenderBackendFailure(f"render_output_invalid:ase-pyvista:{exc}") from exc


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
        raise RenderBackendFailure(f"request_preparation_failed:ase-pyvista:{exc}") from exc
    request_file = output / "backend-request.json"
    request_file.write_bytes(canonical_json_bytes(request.to_dict()))
    return request_file


def _require_pyvista_profile(request: RawVaspRenderRequest) -> None:
    profile = request.profile
    expected = PYVISTA_RENDER_PROFILE.for_system_kind(
        profile.system_kind,
        surface_normal=profile.surface_normal,
    )
    if profile.to_dict() != expected.to_dict():
        raise RenderBackendFailure("backend_profile_mismatch:ase-pyvista")


def _ase_worker(
    request_file: Path,
    render_python: Path,
    nested_timeout: int,
) -> None:
    request = RawVaspRenderRequest.from_dict(_load_canonical_mapping(request_file, "request"))
    _require_pyvista_profile(request)
    output = Path(request.output_directory)
    if output.resolve() != request_file.resolve().parent:
        raise RenderIntegrityError("worker_output_directory_mismatch")
    raw_path = validate_raw_vasp_snapshot(output, request.raw_input_sha256)
    if version("ase") != request.profile.parser_version:
        raise RenderIntegrityError("ase_runtime_version_mismatch")
    started_at = _utc_now()
    semantic = parse_ase_vasp_semantic(
        raw_path,
        expected_sha256=request.raw_input_sha256,
    )
    camera_manifest = build_camera_manifest(semantic, request.profile)
    scene_dto = _build_b_scene_dto(request, semantic)
    manifests = write_backend_manifests(
        request,
        semantic,
        camera_manifest,
        scene_dto,
        scene_prefix="b-chain-scene",
    )
    ase_runtime = build_runtime_process_manifest(
        request,
        process_id="b.ase.raw-parse",
        chain_id="B",
        package_versions={"ase": version("ase")},
        loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
        source_files=runtime_source_files_for_process("b.ase.raw-parse"),
    )
    ase_runtime_file, ase_runtime_sha = write_content_addressed_json(
        output,
        "runtime-b-ase",
        ase_runtime,
    )
    command = (
        str(render_python),
        str(Path(__file__).resolve()),
        "pyvista-worker",
        "--request",
        str(request_file),
        "--scene",
        str(output / manifests.scene_manifest_file),
        "--scene-sha256",
        manifests.scene_manifest_sha256,
        "--camera",
        str(output / manifests.camera_manifest_file),
        "--camera-sha256",
        manifests.camera_manifest_sha256,
        "--render-config",
        str(output / manifests.render_config_file),
        "--render-config-sha256",
        manifests.render_config_sha256,
    )
    try:
        completed = subprocess.run(
            command,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=nested_timeout,
            check=False,
            env=_single_thread_subprocess_env(),
        )
    except subprocess.TimeoutExpired as exc:
        raise RenderIntegrityError("pyvista_subprocess_timeout") from exc
    except OSError as exc:
        raise RenderIntegrityError(f"pyvista_subprocess_start_failed:{exc}") from exc
    if completed.returncode != 0:
        detail = (completed.stderr or completed.stdout or "no renderer diagnostics").strip()
        raise RenderIntegrityError(f"pyvista_subprocess_failed:{detail[-1000:]}")
    pyvista_runtime_file, pyvista_runtime_sha = _runtime_manifest_ref(
        output,
        prefix="runtime-b-pyvista-vtk",
    )
    raw_panels = {
        view_id: output / f".renderer-{view_id}.png"
        for view_id in request.profile.required_view_ids
    }
    finalize_backend_result(
        request,
        semantic,
        camera_manifest,
        manifests,
        raw_panels,
        runtime_manifest_refs=(
            {
                "process_id": "b.ase.raw-parse",
                "manifest_file": ase_runtime_file,
                "manifest_sha256": ase_runtime_sha,
            },
            {
                "process_id": "b.pyvista-vtk.dto-render",
                "manifest_file": pyvista_runtime_file,
                "manifest_sha256": pyvista_runtime_sha,
            },
        ),
        started_at=started_at,
        runtime_interpreters={
            "b.ase.raw-parse": Path(sys.executable),
            "b.pyvista-vtk.dto-render": render_python,
        },
        runtime_source_files={
            "b.ase.raw-parse": runtime_source_files_for_process("b.ase.raw-parse"),
            "b.pyvista-vtk.dto-render": runtime_source_files_for_process(
                "b.pyvista-vtk.dto-render"
            ),
        },
    )


def _pyvista_worker(
    request_file: Path,
    scene_path: Path,
    scene_sha256: str,
    camera_path: Path,
    camera_sha256: str,
    render_config_path: Path,
    render_config_sha256: str,
) -> None:
    request = RawVaspRenderRequest.from_dict(_load_canonical_mapping(request_file, "request"))
    _require_pyvista_profile(request)
    scene = _load_hashed_mapping(scene_path, scene_sha256, "scene")
    camera_manifest = _load_hashed_mapping(camera_path, camera_sha256, "camera")
    render_config = _load_hashed_mapping(
        render_config_path,
        render_config_sha256,
        "render_config",
    )
    if scene.get("chain_id") != "B" or scene.get("created_from_parser_path_id") != "ase.vasp.raw":
        raise RenderIntegrityError("pyvista_scene_not_b_chain")
    if render_config != request.profile.render_config():
        raise RenderIntegrityError("pyvista_render_config_mismatch")
    if version("pyvista") != "0.48.4" or version("vtk") != "9.6.2":
        raise RenderIntegrityError("pyvista_runtime_version_mismatch")

    os.environ.setdefault("PYVISTA_OFF_SCREEN", "true")
    import numpy as np
    import pyvista as pv

    output = Path(request.output_directory)
    runtime_manifest = build_runtime_process_manifest(
        request,
        process_id="b.pyvista-vtk.dto-render",
        chain_id="B",
        package_versions={
            "numpy": version("numpy"),
            "pyvista": version("pyvista"),
            "vtk": version("vtk"),
        },
        loaded_inputs={
            "request_raw_input_sha256": request.raw_input_sha256,
            "scene_manifest_sha256": scene_sha256,
            "camera_manifest_sha256": camera_sha256,
            "render_config_sha256": render_config_sha256,
        },
        source_files=runtime_source_files_for_process("b.pyvista-vtk.dto-render"),
    )
    write_content_addressed_json(
        output,
        "runtime-b-pyvista-vtk",
        runtime_manifest,
    )
    for view in _camera_views(camera_manifest):
        plotter: Any = pv.Plotter(
            off_screen=True,
            window_size=[request.profile.image_width, request.profile.image_height],
        )
        try:
            plotter.ren_win.SetMultiSamples(0)
            plotter.set_background("white")
            for atom in _mapping_sequence(scene.get("atoms"), "scene_atoms"):
                color = _rgba_to_hex(atom.get("color_rgba"))
                sphere = pv.Sphere(
                    radius=_as_float(atom["radius_angstrom"]),
                    center=_float_tuple(atom["position_angstrom"]),
                    theta_resolution=32,
                    phi_resolution=32,
                )
                plotter.add_mesh(
                    sphere,
                    color=color,
                    lighting=False,
                    smooth_shading=False,
                )
            _add_cell_lines(plotter, scene, np, pv)
            _apply_pyvista_camera(plotter, view, target=camera_manifest["target"])
            plotter.render()
            raw_panel = output / f".renderer-{view['view_id']}.png"
            plotter.screenshot(
                filename=str(raw_panel),
                transparent_background=False,
                return_img=False,
            )
        finally:
            plotter.close()


def _apply_pyvista_camera(
    plotter: Any,
    view: Mapping[str, object],
    *,
    target: object,
) -> None:
    plotter.enable_parallel_projection()
    plotter.camera.position = _float_tuple(view["camera_position"])
    plotter.camera.focal_point = _float_tuple(target)
    plotter.camera.up = _float_tuple(view["up"])
    plotter.camera.parallel_scale = _as_float(view["parallel_scale"])
    plotter.camera.clipping_range = _float_tuple(view["clipping_range"])


def _build_b_scene_dto(
    request: RawVaspRenderRequest,
    semantic: StructureSemanticRecord,
) -> dict[str, object]:
    lattice = semantic.lattice_angstrom
    positions = _cartesian_positions(semantic)
    corners: dict[tuple[int, int, int], tuple[float, ...]] = {
        (i, j, k): tuple(
            i * lattice[0][axis] + j * lattice[1][axis] + k * lattice[2][axis] for axis in range(3)
        )
        for i in (0, 1)
        for j in (0, 1)
        for k in (0, 1)
    }
    edges = []
    for corner, start in corners.items():
        for axis in range(3):
            if corner[axis] != 0:
                continue
            endpoint = list(corner)
            endpoint[axis] = 1
            edges.append(
                {
                    "start": [_clean_float(value) for value in start],
                    "end": [
                        _clean_float(value)
                        for value in corners[(endpoint[0], endpoint[1], endpoint[2])]
                    ],
                }
            )
    return {
        "schema_version": "chem_compute_vasp.b_chain_scene.v1",
        "chain_id": "B",
        "created_from_parser_path_id": "ase.vasp.raw",
        "raw_input_sha256": request.raw_input_sha256,
        "atoms": [
            {
                "index": index,
                "species": species,
                "position_angstrom": [_clean_float(value) for value in position],
                **species_style(species, request.profile),
            }
            for index, (species, position) in enumerate(
                zip(semantic.species, positions, strict=True)
            )
        ],
        "cell_edges": edges,
        "cell_color_rgba": list(request.profile.cell_color_rgba),
        "cell_line_width": request.profile.cell_line_width,
    }


def _add_cell_lines(plotter: Any, scene: Mapping[str, object], np: Any, pv: Any) -> None:
    points: list[object] = []
    connectivity: list[int] = []
    for edge in _mapping_sequence(scene.get("cell_edges"), "scene_cell_edges"):
        offset = len(points)
        points.extend((edge["start"], edge["end"]))
        connectivity.extend((2, offset, offset + 1))
    mesh = pv.PolyData(np.asarray(points, dtype=float))
    mesh.lines = np.asarray(connectivity, dtype=np.int64)
    plotter.add_mesh(
        mesh,
        color=_rgba_to_hex(scene.get("cell_color_rgba")),
        line_width=_as_float(scene["cell_line_width"]),
        lighting=False,
    )


def _cartesian_positions(
    semantic: StructureSemanticRecord,
) -> tuple[tuple[float, float, float], ...]:
    lattice = semantic.lattice_angstrom
    return tuple(
        (
            sum(fractional[row] * lattice[row][0] for row in range(3)),
            sum(fractional[row] * lattice[row][1] for row in range(3)),
            sum(fractional[row] * lattice[row][2] for row in range(3)),
        )
        for fractional in semantic.wrapped_fractional_coordinates
    )


def _runtime_manifest_ref(output: Path, *, prefix: str) -> tuple[str, str]:
    matches = tuple(output.glob(f"{prefix}.*.json"))
    if len(matches) != 1:
        raise RenderIntegrityError(f"runtime_manifest_count_mismatch:{prefix}")
    path = matches[0]
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if path.name != f"{prefix}.{digest}.json":
        raise RenderIntegrityError(f"runtime_manifest_content_address_mismatch:{prefix}")
    return path.name, digest


def _load_canonical_mapping(path: Path, label: str) -> Mapping[str, object]:
    data = path.read_bytes()
    try:
        payload = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RenderIntegrityError(f"{label}_invalid_json") from exc
    if not isinstance(payload, Mapping):
        raise RenderIntegrityError(f"{label}_must_be_mapping")
    if data != canonical_json_bytes(payload):
        raise RenderIntegrityError(f"{label}_not_canonical_json")
    return payload


def _load_hashed_mapping(path: Path, expected_sha256: str, label: str) -> Mapping[str, object]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_sha256:
        raise RenderIntegrityError(f"{label}_sha256_mismatch")
    return _load_canonical_mapping(path, label)


def _mapping_sequence(value: object, field: str) -> tuple[Mapping[str, object], ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise RenderIntegrityError(f"{field}_must_be_sequence")
    result = []
    for item in value:
        if not isinstance(item, Mapping):
            raise RenderIntegrityError(f"{field}_item_must_be_mapping")
        result.append(item)
    return tuple(result)


def _camera_views(manifest: Mapping[str, object]) -> tuple[Mapping[str, object], ...]:
    return _mapping_sequence(manifest.get("views"), "camera_views")


def _rgba_to_hex(value: object) -> str:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != 4:
        raise RenderIntegrityError("rgba_color_invalid")
    channels = tuple(int(channel) for channel in value)
    if any(channel < 0 or channel > 255 for channel in channels):
        raise RenderIntegrityError("rgba_color_invalid")
    return "#" + "".join(f"{channel:02x}" for channel in channels[:3])


def _as_float(value: object) -> float:
    # Scene/camera manifests are JSON; malformed values still raise TypeError/ValueError.
    return float(cast("str | SupportsFloat | SupportsIndex", value))


def _float_tuple(value: object) -> tuple[float, ...]:
    return tuple(_as_float(item) for item in cast("Iterable[object]", value))


def _clean_float(value: float) -> float:
    rounded = round(float(value), 12)
    return 0.0 if rounded == 0.0 else rounded


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="mode", required=True)
    ase_parser = subparsers.add_parser("ase-worker")
    ase_parser.add_argument("--request", type=Path, required=True)
    ase_parser.add_argument("--render-python", type=Path, required=True)
    ase_parser.add_argument("--nested-timeout", type=int, required=True)
    pyvista_parser = subparsers.add_parser("pyvista-worker")
    pyvista_parser.add_argument("--request", type=Path, required=True)
    pyvista_parser.add_argument("--scene", type=Path, required=True)
    pyvista_parser.add_argument("--scene-sha256", required=True)
    pyvista_parser.add_argument("--camera", type=Path, required=True)
    pyvista_parser.add_argument("--camera-sha256", required=True)
    pyvista_parser.add_argument("--render-config", type=Path, required=True)
    pyvista_parser.add_argument("--render-config-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.mode == "ase-worker":
            _ase_worker(args.request, args.render_python, args.nested_timeout)
        else:
            _pyvista_worker(
                args.request,
                args.scene,
                args.scene_sha256,
                args.camera,
                args.camera_sha256,
                args.render_config,
                args.render_config_sha256,
            )
    except Exception as exc:
        print(f"worker_error:{type(exc).__name__}:{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["render_pyvista_raw_vasp"]
