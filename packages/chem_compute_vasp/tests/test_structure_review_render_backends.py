from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from PIL import Image, ImageDraw

import chem_compute_vasp as vasp

FIXTURE = Path(__file__).parent / "fixtures" / "structure_review" / "POSCAR"
NEB_PERIODIC_WRAP_FIXTURE = (
    Path(__file__).resolve().parents[1]
    / "src"
    / "chem_compute_vasp"
    / "reference_fixtures"
    / "neb_project_qualification"
    / "00"
    / "POSCAR"
)
RENDER_PYTHON = Path(
    os.environ.get(
        "CHEM_COMPUTE_RENDER_PYTHON",
        sys.executable,
    )
)


OVITO_TEST_PROFILE = (
    vasp.OVITO_INTEL_MAC_RENDER_PROFILE
    if sys.platform == "darwin" and platform.machine() == "x86_64"
    else vasp.OVITO_RENDER_PROFILE
)


def _request(tmp_path: Path, profile: Any, name: str) -> Any:
    return vasp.RawVaspRenderRequest.create(
        raw_source=FIXTURE,
        output_directory=tmp_path / name,
        profile=profile,
    )


def _projected_pixel(
    point: tuple[float, float, float],
    view: dict[str, Any],
    target: list[float],
) -> tuple[float, float]:
    look = tuple(float(value) for value in view["look_direction"])
    up = tuple(float(value) for value in view["up"])
    right = (
        look[1] * up[2] - look[2] * up[1],
        look[2] * up[0] - look[0] * up[2],
        look[0] * up[1] - look[1] * up[0],
    )
    offset = tuple(point[index] - float(target[index]) for index in range(3))
    scale = float(view["parallel_scale"])
    projected_x = sum(offset[index] * right[index] for index in range(3))
    projected_y = sum(offset[index] * up[index] for index in range(3))
    return (
        (0.5 + projected_x / (2.0 * scale)) * 1024,
        (0.5 - projected_y / (2.0 * scale)) * 1024,
    )


def test_ovito_orthographic_metrics_convert_pixel_width_to_world_units() -> None:
    module = importlib.import_module("chem_compute_vasp.render_ovito")

    fov, world_line_width = module._ovito_orthographic_metrics(
        parallel_scale=2.632,
        line_width_pixels=3,
        image_height_pixels=1024,
    )

    assert fov == pytest.approx(2.632)
    assert world_line_width == pytest.approx(0.015421875)


def test_pyvista_camera_applies_manifest_clipping_range_without_reset() -> None:
    module = importlib.import_module("chem_compute_vasp.render_pyvista")

    class Camera:
        position: tuple[float, ...] | None = None
        focal_point: tuple[float, ...] | None = None
        up: tuple[float, ...] | None = None
        parallel_scale: float | None = None
        clipping_range: tuple[float, ...] | None = None

    class Plotter:
        camera = Camera()
        parallel_projection_enabled = False
        reset_called = False

        def enable_parallel_projection(self) -> None:
            self.parallel_projection_enabled = True

        def reset_camera_clipping_range(self) -> None:
            self.reset_called = True

    plotter = Plotter()
    view = {
        "camera_position": [1.0, 2.0, 3.0],
        "up": [0.0, 1.0, 0.0],
        "parallel_scale": 2.5,
        "clipping_range": [4.0, 16.0],
    }

    module._apply_pyvista_camera(plotter, view, target=[0.0, 0.0, 0.0])

    assert plotter.parallel_projection_enabled is True
    assert plotter.camera.position == (1.0, 2.0, 3.0)
    assert plotter.camera.focal_point == (0.0, 0.0, 0.0)
    assert plotter.camera.up == (0.0, 1.0, 0.0)
    assert plotter.camera.parallel_scale == pytest.approx(2.5)
    assert plotter.camera.clipping_range == pytest.approx((4.0, 16.0))
    assert plotter.reset_called is False


def test_ovito_depth_policy_is_explicit_about_api_limit_and_validates_manifest() -> None:
    module = importlib.import_module("chem_compute_vasp.render_ovito")
    view = {
        "scene_view_depth_bounds": [5.0, 15.0],
        "clipping_range": [4.2, 15.8],
    }

    assert module.OVITO_DEPTH_CONTROL_POLICY == "fixed_camera_with_validated_scene_depth"
    assert "no_explicit_clipping_range_api" in module.OVITO_DEPTH_CONTROL_LIMITATION
    module._validate_ovito_depth_policy(view)

    view["clipping_range"] = [5.1, 15.8]
    with pytest.raises(vasp.RenderIntegrityError, match="ovito_depth_bounds_outside_clipping"):
        module._validate_ovito_depth_policy(view)


@pytest.mark.parametrize(
    ("module_name", "profile"),
    (
        ("chem_compute_vasp.render_ovito", OVITO_TEST_PROFILE),
        ("chem_compute_vasp.render_pyvista", vasp.PYVISTA_RENDER_PROFILE),
    ),
)
def test_backend_request_preparation_creates_content_addressed_raw_snapshot(
    tmp_path: Path,
    module_name: str,
    profile: Any,
) -> None:
    raw = tmp_path / f"{profile.backend_id}.POSCAR"
    original = FIXTURE.read_bytes()
    raw.write_bytes(original)
    output = tmp_path / f"{profile.backend_id}-output"
    request = vasp.RawVaspRenderRequest.create(
        raw_source=raw,
        output_directory=output,
        profile=profile,
    )
    module = importlib.import_module(module_name)

    module._prepare_request(request)

    snapshot = output / f"raw-input.{request.raw_input_sha256}.vasp"
    assert snapshot.read_bytes() == original
    raw.write_bytes(original.replace(b"Si O", b"C  Cl", 1))
    assert snapshot.read_bytes() == original


def test_ovito_real_render_wraps_near_boundary_periodic_coordinates(
    tmp_path: Path,
) -> None:
    assert RENDER_PYTHON.is_file(), f"render Python is missing: {RENDER_PYTHON}"
    request = vasp.RawVaspRenderRequest.create(
        raw_source=NEB_PERIODIC_WRAP_FIXTURE,
        output_directory=tmp_path / "ovito-neb-periodic-wrap",
        profile=OVITO_TEST_PROFILE.for_system_kind("neb"),
    )

    receipt = vasp.render_ovito_raw_vasp(
        request,
        python_executable=RENDER_PYTHON,
        timeout_seconds=180,
    )

    assert tuple(view.view_id for view in receipt.produced_views) == vasp.REQUIRED_VIEW_IDS


@pytest.fixture(scope="module")
def repeated_backend_runs(
    tmp_path_factory: pytest.TempPathFactory,
) -> dict[str, list[tuple[Any, Any]]]:
    assert RENDER_PYTHON.is_file(), f"render Python is missing: {RENDER_PYTHON}"
    root = tmp_path_factory.mktemp("structure-review-real-renders")
    runs: dict[str, list[tuple[Any, Any]]] = {"ovito": [], "pyvista": []}
    for run_number in (1, 2):
        ovito_request = _request(
            root,
            OVITO_TEST_PROFILE.for_system_kind("slab"),
            f"ovito-{run_number}",
        )
        ovito_receipt = vasp.render_ovito_raw_vasp(
            ovito_request,
            python_executable=RENDER_PYTHON,
            timeout_seconds=180,
        )
        runs["ovito"].append((ovito_request, ovito_receipt))

        pyvista_request = _request(
            root,
            vasp.PYVISTA_RENDER_PROFILE.for_system_kind("slab"),
            f"pyvista-{run_number}",
        )
        pyvista_receipt = vasp.render_pyvista_raw_vasp(
            pyvista_request,
            main_python_executable=Path(sys.executable),
            render_python_executable=RENDER_PYTHON,
            timeout_seconds=180,
        )
        runs["pyvista"].append((pyvista_request, pyvista_receipt))
    return runs


def test_ovito_real_output_coverage_gate_rejects_clipping_and_frame_touch(
    tmp_path: Path,
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    module = importlib.import_module("chem_compute_vasp.render_ovito")
    request = repeated_backend_runs["ovito"][0][0]
    output = Path(request.output_directory)
    result = json.loads((output / "backend-result.json").read_text(encoding="utf-8"))
    camera = json.loads((output / result["camera_manifest_file"]).read_text(encoding="utf-8"))
    view = next(item for item in camera["views"] if item["view_id"] == "OBLIQUE")
    semantic = vasp.load_backend_semantic(output)
    panel = output / "OBLIQUE.png"

    module._validate_ovito_output_coverage(
        panel,
        view=view,
        target=camera["target"],
        semantic=semantic,
        profile=request.profile,
    )

    lattice = semantic.lattice_angstrom
    positions = tuple(
        tuple(sum(fractional[row] * lattice[row][axis] for row in range(3)) for axis in range(3))
        for fractional in semantic.wrapped_fractional_coordinates
    )
    atom_pixels = tuple(_projected_pixel(point, view, camera["target"]) for point in positions)
    duplicate_indices = tuple(
        index for index, symbol in enumerate(semantic.species) if semantic.species.count(symbol) > 1
    )
    clipped_index = max(
        duplicate_indices,
        key=lambda index: min(
            math.dist(atom_pixels[index], other)
            for other_index, other in enumerate(atom_pixels)
            if other_index != index
        ),
    )
    atom_radius_pixels = (
        request.profile.atom_radius_angstrom * 1024 / (2.0 * float(view["parallel_scale"]))
    )
    with Image.open(panel) as source:
        clipped_atom = source.convert("RGBA")
    ImageDraw.Draw(clipped_atom).ellipse(
        tuple(
            coordinate + delta * atom_radius_pixels * 1.25
            for coordinate in atom_pixels[clipped_index]
            for delta in (-1.0, 1.0)
        ),
        fill=request.profile.background_rgba,
    )
    clipped_atom_path = tmp_path / "ovito-clipped-atom.png"
    clipped_atom.save(clipped_atom_path)
    with pytest.raises(vasp.RenderIntegrityError, match="ovito_atom_coverage_missing"):
        module._validate_ovito_output_coverage(
            clipped_atom_path,
            view=view,
            target=camera["target"],
            semantic=semantic,
            profile=request.profile,
        )

    with Image.open(panel) as source:
        frame_touch = source.convert("RGBA")
    ImageDraw.Draw(frame_touch).line(
        (0, 0, 0, 32),
        fill=request.profile.cell_color_rgba,
        width=request.profile.cell_line_width,
    )
    frame_touch_path = tmp_path / "ovito-frame-touch.png"
    frame_touch.save(frame_touch_path)
    with pytest.raises(vasp.RenderIntegrityError, match="ovito_safe_frame_violated"):
        module._validate_ovito_output_coverage(
            frame_touch_path,
            view=view,
            target=camera["target"],
            semantic=semantic,
            profile=request.profile,
        )


def test_pyvista_real_output_coverage_gate_rejects_atom_frame_and_cell_loss(
    tmp_path: Path,
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    coverage = importlib.import_module("chem_compute_vasp.structure_review_coverage")
    request = repeated_backend_runs["pyvista"][0][0]
    output = Path(request.output_directory)
    result = json.loads((output / "backend-result.json").read_text(encoding="utf-8"))
    camera = json.loads((output / result["camera_manifest_file"]).read_text(encoding="utf-8"))
    view = next(item for item in camera["views"] if item["view_id"] == "OBLIQUE")
    semantic = vasp.load_backend_semantic(output)
    panel = output / "OBLIQUE.png"

    coverage.validate_projected_render_coverage(
        panel,
        view=view,
        target=camera["target"],
        semantic=semantic,
        profile=request.profile,
    )

    lattice = semantic.lattice_angstrom
    positions = tuple(
        tuple(sum(fractional[row] * lattice[row][axis] for row in range(3)) for axis in range(3))
        for fractional in semantic.wrapped_fractional_coordinates
    )
    atom_pixels = tuple(_projected_pixel(point, view, camera["target"]) for point in positions)
    duplicate_indices = tuple(
        index for index, symbol in enumerate(semantic.species) if semantic.species.count(symbol) > 1
    )
    removed_index = max(
        duplicate_indices,
        key=lambda index: min(
            math.dist(atom_pixels[index], other)
            for other_index, other in enumerate(atom_pixels)
            if other_index != index
        ),
    )
    atom_radius_pixels = (
        request.profile.atom_radius_angstrom * 1024 / (2.0 * float(view["parallel_scale"]))
    )
    with Image.open(panel) as source:
        missing_atom = source.convert("RGBA")
    ImageDraw.Draw(missing_atom).ellipse(
        tuple(
            coordinate + delta * atom_radius_pixels * 1.25
            for coordinate in atom_pixels[removed_index]
            for delta in (-1.0, 1.0)
        ),
        fill=request.profile.background_rgba,
    )
    missing_atom_path = tmp_path / "pyvista-missing-atom.png"
    missing_atom.save(missing_atom_path)
    with pytest.raises(vasp.RenderIntegrityError, match="pyvista_atom_coverage_missing"):
        coverage.validate_projected_render_coverage(
            missing_atom_path,
            view=view,
            target=camera["target"],
            semantic=semantic,
            profile=request.profile,
        )

    with Image.open(panel) as source:
        frame_touch = source.convert("RGBA")
    ImageDraw.Draw(frame_touch).line(
        (0, 0, 0, 32),
        fill=request.profile.cell_color_rgba,
        width=request.profile.cell_line_width,
    )
    frame_touch_path = tmp_path / "pyvista-frame-touch.png"
    frame_touch.save(frame_touch_path)
    with pytest.raises(vasp.RenderIntegrityError, match="pyvista_safe_frame_violated"):
        coverage.validate_projected_render_coverage(
            frame_touch_path,
            view=view,
            target=camera["target"],
            semantic=semantic,
            profile=request.profile,
        )

    with Image.open(panel) as source:
        missing_cell = source.convert("RGBA")
    missing_cell.putdata(
        [
            request.profile.background_rgba
            if max(pixel[:3]) <= 48 and max(pixel[:3]) - min(pixel[:3]) <= 8
            else pixel
            for pixel in missing_cell.get_flattened_data()
        ]
    )
    missing_cell_path = tmp_path / "pyvista-missing-cell.png"
    missing_cell.save(missing_cell_path)
    with pytest.raises(vasp.RenderIntegrityError, match="pyvista_cell_coverage_missing"):
        coverage.validate_projected_render_coverage(
            missing_cell_path,
            view=view,
            target=camera["target"],
            semantic=semantic,
            profile=request.profile,
        )


def test_raw_subprocess_request_schema_is_exact_and_poison_closed(tmp_path: Path) -> None:
    request = _request(tmp_path, OVITO_TEST_PROFILE, "request")
    payload = request.to_dict()
    assert set(payload) == {
        "raw_source_locator",
        "raw_input_sha256",
        "profile",
        "output_directory",
    }
    forbidden = {
        "lattice",
        "coordinates",
        "species",
        "atoms",
        "ase_object",
        "ovito_object",
        "scene_dto",
    }
    assert forbidden.isdisjoint(payload)

    for poison_key in forbidden:
        poisoned = {**payload, poison_key: ["poison"]}
        with pytest.raises(vasp.RenderIntegrityError, match="request_fields_mismatch"):
            vasp.RawVaspRenderRequest.from_dict(poisoned)

    assert OVITO_TEST_PROFILE.parser_path_id == "ovito.vasp.raw"
    assert vasp.PYVISTA_RENDER_PROFILE.parser_path_id == "ase.vasp.raw"


def test_each_backend_emits_four_rgba_panels_and_contact_sheet(
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    for backend, runs in repeated_backend_runs.items():
        for request, receipt in runs:
            output = Path(request.output_directory)
            assert receipt.parser_path_id == (
                "ovito.vasp.raw" if backend == "ovito" else "ase.vasp.raw"
            )
            assert receipt.required_view_ids == vasp.REQUIRED_VIEW_IDS
            assert tuple(view.view_id for view in receipt.produced_views) == vasp.REQUIRED_VIEW_IDS
            result = json.loads((output / "backend-result.json").read_text(encoding="utf-8"))
            for view_id, result_view, receipt_view in zip(
                vasp.REQUIRED_VIEW_IDS,
                result["views"],
                receipt.produced_views,
                strict=True,
            ):
                panel = output / f"{view_id}.png"
                assert panel.is_file()
                assert len(result_view["renderer_artifact_sha256"]) == 64
                assert (
                    result_view["artifact_sha256"] == hashlib.sha256(panel.read_bytes()).hexdigest()
                )
                assert result_view["artifact_sha256"] == receipt_view.artifact_sha256
                view_manifest = json.loads(
                    (output / result_view["view_manifest_file"]).read_text(encoding="utf-8")
                )
                assert (
                    view_manifest["renderer_artifact_sha256"]
                    == result_view["renderer_artifact_sha256"]
                )
                with Image.open(panel) as image:
                    assert image.size == (1024, 1024)
                    assert image.mode == "RGBA"
            contact_sheet = output / "contact-sheet.png"
            assert contact_sheet.is_file()
            with Image.open(contact_sheet) as image:
                assert image.size == (2048, 2048)
                assert image.mode == "RGBA"


def test_repeat_render_is_deterministic_within_each_backend_only(
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    for runs in repeated_backend_runs.values():
        first = runs[0][1]
        second = runs[1][1]
        assert tuple(view.pixel_sha256 for view in first.produced_views) == tuple(
            view.pixel_sha256 for view in second.produced_views
        )
        assert tuple(view.canonical_png_sha256 for view in first.produced_views) == tuple(
            view.canonical_png_sha256 for view in second.produced_views
        )
        assert first.camera_manifest_sha256 == second.camera_manifest_sha256
        assert first.scene_manifest_sha256 == second.scene_manifest_sha256
        assert first.render_config_sha256 == second.render_config_sha256


def test_runtime_audit_manifests_bind_all_three_independent_processes(
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    expected_processes = {
        "ovito": {
            "a.ovito.raw-parse-tachyon-render": (
                RENDER_PYTHON.absolute(),
                {"ovito": OVITO_TEST_PROFILE.parser_version},
            )
        },
        "pyvista": {
            "b.ase.raw-parse": (Path(sys.executable).absolute(), {"ase": "3.29.0"}),
            "b.pyvista-vtk.dto-render": (
                RENDER_PYTHON.absolute(),
                {"pyvista": "0.48.4", "vtk": "9.6.2"},
            ),
        },
    }
    for backend, runs in repeated_backend_runs.items():
        audit_hashes = []
        for request, receipt in runs:
            output = Path(request.output_directory)
            result = json.loads((output / "backend-result.json").read_text(encoding="utf-8"))
            audit_file = output / result["runtime_audit_manifest_file"]
            audit_sha256 = result["runtime_audit_manifest_sha256"]
            audit_bytes = audit_file.read_bytes()
            assert hashlib.sha256(audit_bytes).hexdigest() == audit_sha256
            assert audit_file.name == f"runtime-audit.{audit_sha256}.json"
            audit = json.loads(audit_bytes)
            assert audit["schema_version"] == "chem_compute_vasp.runtime_audit.v1"
            assert audit["backend_id"] == request.profile.backend_id
            assert audit["raw_input_sha256"] == request.raw_input_sha256
            processes = {item["process_id"]: item for item in audit["processes"]}
            assert set(processes) == set(expected_processes[backend])

            for process_id, (interpreter, versions) in expected_processes[backend].items():
                process_ref = processes[process_id]
                manifest_path = output / process_ref["manifest_file"]
                manifest_bytes = manifest_path.read_bytes()
                manifest_sha256 = process_ref["manifest_sha256"]
                assert hashlib.sha256(manifest_bytes).hexdigest() == manifest_sha256
                assert manifest_path.name.endswith(f".{manifest_sha256}.json")
                manifest = json.loads(manifest_bytes)
                assert manifest["schema_version"] == "chem_compute_vasp.runtime_process.v1"
                assert manifest["process_id"] == process_id
                assert Path(manifest["interpreter"]["path"]).absolute() == interpreter
                assert manifest["interpreter"]["python_version"]
                assert manifest["operating_system"]["system"] == platform.system()
                assert versions.items() <= manifest["package_versions"].items()
                assert manifest["backend_id"] == request.profile.backend_id
                assert manifest["parser_path_id"] == request.profile.parser_path_id
                assert request.raw_input_sha256 in manifest["loaded_inputs"].values()
                source_identity = manifest["source_identity"]
                assert len(source_identity["git_commit"]) == 40
                assert isinstance(source_identity["git_dirty"], bool)
                assert len(source_identity["git_status_sha256"]) == 64
                assert source_identity["files_sha256"]
                assert all(len(value) == 64 for value in source_identity["files_sha256"].values())

            for view, artifact in zip(result["views"], receipt.produced_views, strict=True):
                view_manifest = json.loads(
                    (output / view["view_manifest_file"]).read_text(encoding="utf-8")
                )
                assert view_manifest["runtime_audit_manifest_sha256"] == audit_sha256
                assert artifact.artifact_ref.ref_id == (
                    f"rendered-view.{view['view_manifest_sha256']}"
                )
            audit_hashes.append(audit_sha256)
        assert audit_hashes[0] == audit_hashes[1]


def test_runtime_audit_manifest_tamper_fails_closed(
    tmp_path: Path,
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    source_request = repeated_backend_runs["ovito"][0][0]
    source = Path(source_request.output_directory)
    target = tmp_path / "runtime-tampered-output"
    shutil.copytree(source, target)
    request = replace(source_request, output_directory=str(target.resolve()))
    (target / "backend-request.json").write_bytes(
        json.dumps(
            request.to_dict(),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    result = json.loads((target / "backend-result.json").read_text(encoding="utf-8"))
    audit_path = target / result["runtime_audit_manifest_file"]
    audit_path.write_bytes(audit_path.read_bytes() + b" ")

    with pytest.raises(vasp.RenderIntegrityError, match="runtime_audit_sha256_mismatch"):
        vasp.validate_render_output(request)


def test_backend_request_files_remain_raw_only_and_b_scene_is_private(
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    ovito_output = Path(repeated_backend_runs["ovito"][0][0].output_directory)
    pyvista_output = Path(repeated_backend_runs["pyvista"][0][0].output_directory)

    for output in (ovito_output, pyvista_output):
        request_payload = json.loads((output / "backend-request.json").read_text(encoding="utf-8"))
        assert set(request_payload) == {
            "raw_source_locator",
            "raw_input_sha256",
            "profile",
            "output_directory",
        }
        serialized = json.dumps(request_payload, sort_keys=True).lower()
        for poison in ("fractional_coordinates", "lattice_q1e10", "scene_dto", "ase_object"):
            assert poison not in serialized

    assert not list(ovito_output.glob("b-chain-scene.*.json"))
    scene_files = list(pyvista_output.glob("b-chain-scene.*.json"))
    assert len(scene_files) == 1
    scene_bytes = scene_files[0].read_bytes()
    scene_hash = hashlib.sha256(scene_bytes).hexdigest()
    assert scene_files[0].name == f"b-chain-scene.{scene_hash}.json"
    scene = json.loads(scene_bytes)
    assert scene["chain_id"] == "B"
    assert scene["created_from_parser_path_id"] == "ase.vasp.raw"


def test_three_real_parser_outputs_compare_semantically(
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    ovito_output = Path(repeated_backend_runs["ovito"][0][0].output_directory)
    pyvista_output = Path(repeated_backend_runs["pyvista"][0][0].output_directory)
    ovito_semantic = vasp.load_backend_semantic(ovito_output)
    ase_semantic = vasp.load_backend_semantic(pyvista_output)
    pymatgen_semantic = vasp.parse_pymatgen_vasp_semantic(
        FIXTURE,
        expected_sha256=hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
    )

    comparison = vasp.compare_three_parser_semantics(
        ovito_semantic,
        ase_semantic,
        pymatgen_semantic,
    )
    assert comparison.atom_count == 3
    assert comparison.species == ("Si", "O", "O")


def test_dual_render_outputs_must_pass_three_parser_consensus(
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    comparison = vasp.validate_dual_render_consensus(
        Path(repeated_backend_runs["ovito"][0][0].output_directory),
        Path(repeated_backend_runs["pyvista"][0][0].output_directory),
    )

    assert comparison.atom_count == 3
    assert comparison.species == ("Si", "O", "O")


def test_pixel_and_manifest_tamper_fail_closed(
    tmp_path: Path,
    repeated_backend_runs: dict[str, list[tuple[Any, Any]]],
) -> None:
    source_request = repeated_backend_runs["pyvista"][0][0]
    source = Path(source_request.output_directory)
    target = tmp_path / "tampered-output"
    shutil.copytree(source, target)
    request = replace(source_request, output_directory=str(target.resolve()))

    def rewrite_relocated_request() -> None:
        (target / "backend-request.json").write_bytes(
            json.dumps(
                request.to_dict(),
                ensure_ascii=False,
                sort_keys=True,
                separators=(",", ":"),
            ).encode("utf-8")
        )

    rewrite_relocated_request()

    with Image.open(target / "TOP.png") as image:
        changed = image.copy()
    changed.putpixel((512, 512), (1, 2, 3, 255))
    changed.save(target / "TOP.png", format="PNG", compress_level=9, optimize=False)
    with pytest.raises(vasp.RenderIntegrityError, match="artifact_sha256_mismatch"):
        vasp.validate_render_output(request)

    shutil.rmtree(target)
    shutil.copytree(source, target)
    rewrite_relocated_request()
    result = json.loads((target / "backend-result.json").read_text(encoding="utf-8"))
    camera_path = target / result["camera_manifest_file"]
    camera = json.loads(camera_path.read_text(encoding="utf-8"))
    camera["views"][0]["look_direction"] = [1.0, 0.0, 0.0]
    camera_path.write_text(json.dumps(camera, sort_keys=True), encoding="utf-8")
    with pytest.raises(vasp.RenderIntegrityError, match="camera_manifest_sha256_mismatch"):
        vasp.validate_render_output(request)

    shutil.rmtree(target)
    shutil.copytree(source, target)
    rewrite_relocated_request()
    (target / "contact-sheet.png").unlink()
    with pytest.raises(vasp.RenderIntegrityError, match="contact_sheet_missing"):
        vasp.validate_render_output(request)

    shutil.rmtree(target)
    shutil.copytree(source, target)
    rewrite_relocated_request()
    result = json.loads((target / "backend-result.json").read_text(encoding="utf-8"))
    result["views"][0]["renderer_artifact_sha256"] = "0" * 64
    (target / "backend-result.json").write_bytes(
        json.dumps(
            result,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    )
    with pytest.raises(vasp.RenderIntegrityError, match="view_manifest_mismatch:TOP"):
        vasp.validate_render_output(request)


def test_subprocess_timeout_and_process_failure_are_fail_closed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    request = _request(tmp_path, OVITO_TEST_PROFILE, "timeout")
    module = importlib.import_module("chem_compute_vasp.render_ovito")

    def _timeout(*args: object, **kwargs: object) -> None:
        raise subprocess.TimeoutExpired(cmd="render", timeout=1)

    monkeypatch.setattr(module.subprocess, "run", _timeout)
    with pytest.raises(vasp.RenderBackendFailure, match="subprocess_timeout"):
        vasp.render_ovito_raw_vasp(
            request,
            python_executable=RENDER_PYTHON,
            timeout_seconds=1,
        )


@pytest.mark.parametrize("backend", ("ovito", "pyvista"))
def test_renderer_entry_workers_do_not_inherit_mcp_stdin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    backend: str,
) -> None:
    module = importlib.import_module(f"chem_compute_vasp.render_{backend}")
    profile = OVITO_TEST_PROFILE if backend == "ovito" else vasp.PYVISTA_RENDER_PROFILE
    request = _request(tmp_path, profile, f"{backend}-stdin-isolation")

    def _failed_worker(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs.get("stdin") is subprocess.DEVNULL, "renderer worker inherited MCP stdin"
        return subprocess.CompletedProcess(args[0], 1, stdout="", stderr="sentinel failure")

    monkeypatch.setattr(module.subprocess, "run", _failed_worker)
    with pytest.raises(vasp.RenderBackendFailure, match="sentinel failure"):
        if backend == "ovito":
            module.render_ovito_raw_vasp(
                request,
                python_executable=RENDER_PYTHON,
            )
        else:
            module.render_pyvista_raw_vasp(
                request,
                main_python_executable=Path(sys.executable),
                render_python_executable=RENDER_PYTHON,
            )


def test_nested_pyvista_worker_does_not_inherit_mcp_stdin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = importlib.import_module("chem_compute_vasp.render_pyvista")
    request = _request(tmp_path, vasp.PYVISTA_RENDER_PROFILE, "pyvista-nested-stdin-isolation")
    request_file = module._prepare_request(request)
    original_run = subprocess.run

    def _failed_worker(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        command = args[0]
        if not isinstance(command, (list, tuple)) or "pyvista-worker" not in command:
            return original_run(*args, **kwargs)
        assert kwargs.get("stdin") is subprocess.DEVNULL, "renderer worker inherited MCP stdin"
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="sentinel failure")

    monkeypatch.setattr(module.subprocess, "run", _failed_worker)
    with pytest.raises(vasp.RenderIntegrityError, match="sentinel failure"):
        module._ase_worker(
            request_file,
            RENDER_PYTHON,
            nested_timeout=180,
        )


def test_ovito_worker_forces_single_thread_numeric_libraries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = importlib.import_module("chem_compute_vasp.render_ovito")
    captured_environment: dict[str, str] | None = None

    def _failed_worker(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        nonlocal captured_environment
        captured_environment = kwargs.get("env")
        return subprocess.CompletedProcess(args[0], 1, stdout="", stderr="sentinel failure")

    monkeypatch.setenv("CHEM_COMPUTE_TEST_SENTINEL", "preserved")
    monkeypatch.setattr(module.subprocess, "run", _failed_worker)
    request = _request(tmp_path, OVITO_TEST_PROFILE, "ovito-worker-budget")
    with pytest.raises(vasp.RenderBackendFailure, match="sentinel failure"):
        module.render_ovito_raw_vasp(request, python_executable=RENDER_PYTHON)

    assert captured_environment is not None
    assert captured_environment["CHEM_COMPUTE_TEST_SENTINEL"] == "preserved"
    assert captured_environment["OPENBLAS_NUM_THREADS"] == "1"
    assert captured_environment["OMP_NUM_THREADS"] == "1"
    assert captured_environment["MKL_NUM_THREADS"] == "1"
    assert captured_environment["NUMEXPR_NUM_THREADS"] == "1"


def test_pyvista_workers_force_single_thread_numeric_libraries(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = importlib.import_module("chem_compute_vasp.render_pyvista")
    captured_environments: list[dict[str, str] | None] = []
    original_run = subprocess.run

    def _failed_worker(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        command = args[0]
        if not isinstance(command, (list, tuple)) or not any(
            mode in command for mode in ("ase-worker", "pyvista-worker")
        ):
            return original_run(*args, **kwargs)
        captured_environments.append(kwargs.get("env"))
        return subprocess.CompletedProcess(command, 1, stdout="", stderr="sentinel failure")

    monkeypatch.setenv("CHEM_COMPUTE_TEST_SENTINEL", "preserved")
    monkeypatch.setattr(module.subprocess, "run", _failed_worker)
    outer_request = _request(tmp_path, vasp.PYVISTA_RENDER_PROFILE, "pyvista-outer-budget")
    with pytest.raises(vasp.RenderBackendFailure, match="sentinel failure"):
        module.render_pyvista_raw_vasp(
            outer_request,
            main_python_executable=Path(sys.executable),
            render_python_executable=RENDER_PYTHON,
        )

    nested_request = _request(tmp_path, vasp.PYVISTA_RENDER_PROFILE, "pyvista-nested-budget")
    nested_request_file = module._prepare_request(nested_request)
    with pytest.raises(vasp.RenderIntegrityError, match="sentinel failure"):
        module._ase_worker(
            nested_request_file,
            RENDER_PYTHON,
            nested_timeout=180,
        )

    assert len(captured_environments) == 2
    for environment in captured_environments:
        assert environment is not None
        assert environment["CHEM_COMPUTE_TEST_SENTINEL"] == "preserved"
        assert environment["OPENBLAS_NUM_THREADS"] == "1"
        assert environment["OMP_NUM_THREADS"] == "1"
        assert environment["MKL_NUM_THREADS"] == "1"
        assert environment["NUMEXPR_NUM_THREADS"] == "1"


def test_one_backend_failure_does_not_prevent_the_other_backend(tmp_path: Path) -> None:
    bad_ovito = _request(tmp_path, OVITO_TEST_PROFILE, "bad-ovito")
    bad_ovito = replace(bad_ovito, raw_input_sha256="0" * 64)
    with pytest.raises(vasp.RenderBackendFailure, match="raw_input_sha256_mismatch"):
        vasp.render_ovito_raw_vasp(
            bad_ovito,
            python_executable=RENDER_PYTHON,
            timeout_seconds=60,
        )

    pyvista_request = _request(tmp_path, vasp.PYVISTA_RENDER_PROFILE, "good-pyvista")
    receipt = vasp.render_pyvista_raw_vasp(
        pyvista_request,
        main_python_executable=Path(sys.executable),
        render_python_executable=RENDER_PYTHON,
        timeout_seconds=180,
    )
    assert receipt.exit_status == "completed"
    assert receipt.parser_path_id == "ase.vasp.raw"
