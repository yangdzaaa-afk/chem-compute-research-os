from __future__ import annotations

import hashlib
import importlib
import json
import math
import subprocess
import sys
from dataclasses import replace
from importlib.metadata import version
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, PngImagePlugin

import chem_compute_vasp as vasp

FIXTURE = Path(__file__).parent / "fixtures" / "structure_review" / "POSCAR"
OVITO_V1_NEAR_BLACK = (
    Path(__file__).parent / "fixtures" / "structure_review" / "ovito-v1-near-black-TOP.png"
)
RAW_SHA256 = hashlib.sha256(FIXTURE.read_bytes()).hexdigest()


def _valid_panel(path: Path) -> None:
    image = Image.new("RGBA", (1024, 1024), (255, 255, 255, 255))
    draw = ImageDraw.Draw(image)
    cell = (32, 32, 32, 255)
    draw.rectangle((100, 120, 920, 900), outline=cell, width=4)
    draw.line((100, 120, 260, 40), fill=cell, width=4)
    draw.line((920, 120, 980, 40), fill=cell, width=4)
    draw.line((100, 900, 260, 820), fill=cell, width=4)
    draw.line((920, 900, 980, 820), fill=cell, width=4)
    draw.rectangle((260, 40, 980, 820), outline=cell, width=4)
    draw.ellipse((420, 420, 560, 560), fill=(66, 133, 201, 255))
    draw.ellipse((600, 520, 710, 630), fill=(196, 72, 78, 255))
    image.save(path, format="PNG", compress_level=9, optimize=False)


def _expected_atom_styles() -> tuple[dict[str, object], ...]:
    profiles = importlib.import_module("chem_compute_vasp.structure_review_profiles")
    return tuple(
        {"species": species, **profiles.species_style(species, vasp.OVITO_RENDER_PROFILE)}
        for species in ("Si", "O")
    )


def _styled_panel(path: Path, colors: tuple[tuple[int, int, int, int], ...]) -> None:
    image = Image.new("RGBA", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 120, 920, 900), outline=(32, 32, 32, 255), width=4)
    for index, color in enumerate(colors):
        left = 300 + index * 260
        draw.ellipse((left, 420, left + 140, 560), fill=color)
    image.save(path, format="PNG", compress_level=9, optimize=False)


def _matching_three_parser_semantics() -> tuple[object, object, object]:
    ase_semantic = vasp.parse_ase_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    pymatgen_semantic = vasp.parse_pymatgen_vasp_semantic(
        FIXTURE,
        expected_sha256=RAW_SHA256,
    )
    ovito_semantic = replace(
        ase_semantic,
        parser_path_id="ovito.vasp.raw",
        parser_version="3.15.5",
        selective_dynamics_fixed=None,
    )
    return ovito_semantic, ase_semantic, pymatgen_semantic


def test_stage4_public_api_is_exported() -> None:
    expected = {
        "OVITO_RENDER_PROFILE",
        "PYVISTA_RENDER_PROFILE",
        "REQUIRED_VIEW_IDS",
        "RawVaspRenderRequest",
        "RenderBackendFailure",
        "RenderIntegrityError",
        "SemanticComparisonError",
        "StructureSemanticRecord",
        "build_camera_manifest",
        "compare_three_parser_semantics",
        "inspect_rgba_panel",
        "parse_ase_vasp_semantic",
        "parse_pymatgen_vasp_semantic",
        "validate_camera_manifest",
        "validate_dual_render_consensus",
        "validate_rgba_panel",
    }
    assert expected <= set(dir(vasp))


def test_base_package_import_does_not_load_structure_review_optional_dependencies() -> None:
    script = """
import sys

class BlockPillow:
    def find_spec(self, fullname, path=None, target=None):
        if fullname == "PIL" or fullname.startswith("PIL."):
            raise ModuleNotFoundError("Pillow intentionally unavailable")
        return None

sys.meta_path.insert(0, BlockPillow())
import chem_compute_vasp

assert "chem_compute_vasp.structure_review_rules" not in sys.modules
assert "chem_compute_vasp.render_ovito" not in sys.modules
assert "chem_compute_vasp.render_pyvista" not in sys.modules
assert "RawVaspRenderRequest" in dir(chem_compute_vasp)
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
    )

    assert completed.returncode == 0, completed.stderr


def test_ase_and_pymatgen_independently_parse_exact_semantics() -> None:
    ase_semantic = vasp.parse_ase_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    pymatgen_semantic = vasp.parse_pymatgen_vasp_semantic(
        FIXTURE,
        expected_sha256=RAW_SHA256,
    )

    assert ase_semantic.parser_path_id == "ase.vasp.raw"
    assert pymatgen_semantic.parser_path_id == "pymatgen.vasp.raw"
    assert ase_semantic.species == ("Si", "O", "O")
    assert ase_semantic.pbc == (True, True, True)
    assert ase_semantic.selective_dynamics_fixed == (
        (False, False, True),
        (True, False, False),
        (False, True, False),
    )
    assert pymatgen_semantic.selective_dynamics_fixed == (
        (False, False, True),
        (True, False, False),
        (False, True, False),
    )

    ovito_semantic = replace(
        ase_semantic,
        parser_path_id="ovito.vasp.raw",
        parser_version="3.15.5",
        selective_dynamics_fixed=None,
    )
    comparison = vasp.compare_three_parser_semantics(
        ovito_semantic,
        ase_semantic,
        pymatgen_semantic,
    )
    assert comparison.atom_count == 3
    assert comparison.max_lattice_delta_angstrom == pytest.approx(0.0)
    assert comparison.max_mic_cartesian_delta_angstrom == pytest.approx(0.0)
    assert comparison.max_relative_volume_delta == pytest.approx(0.0)
    assert len(comparison.canonical_semantic_sha256) == 64


def test_semantic_comparison_fails_closed_at_each_hard_threshold() -> None:
    ase_semantic = vasp.parse_ase_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    pymatgen_semantic = vasp.parse_pymatgen_vasp_semantic(
        FIXTURE,
        expected_sha256=RAW_SHA256,
    )
    ovito_semantic = replace(
        ase_semantic,
        parser_path_id="ovito.vasp.raw",
        parser_version="3.15.5",
        selective_dynamics_fixed=None,
    )

    with pytest.raises(vasp.SemanticComparisonError, match="atom_identity_mismatch"):
        vasp.compare_three_parser_semantics(
            replace(ovito_semantic, species=("O", "Si", "O")),
            ase_semantic,
            pymatgen_semantic,
        )

    lattice = [list(vector) for vector in ovito_semantic.lattice_q1e10]
    lattice[0][0] += 101
    with pytest.raises(vasp.SemanticComparisonError, match="lattice_delta_exceeded"):
        vasp.compare_three_parser_semantics(
            replace(ovito_semantic, lattice_q1e10=tuple(tuple(v) for v in lattice)),
            ase_semantic,
            pymatgen_semantic,
        )

    coordinates = [list(vector) for vector in ovito_semantic.wrapped_fractional_q1e10]
    coordinates[0][0] += 1001
    with pytest.raises(vasp.SemanticComparisonError, match="mic_cartesian_delta_exceeded"):
        vasp.compare_three_parser_semantics(
            replace(
                ovito_semantic,
                wrapped_fractional_q1e10=tuple(tuple(v) for v in coordinates),
            ),
            ase_semantic,
            pymatgen_semantic,
        )

    scaled = [list(vector) for vector in ovito_semantic.lattice_q1e10]
    for axis in range(3):
        scaled[axis][axis] += 4
    with pytest.raises(vasp.SemanticComparisonError, match="relative_volume_delta_exceeded"):
        vasp.compare_three_parser_semantics(
            replace(ovito_semantic, lattice_q1e10=tuple(tuple(v) for v in scaled)),
            ase_semantic,
            pymatgen_semantic,
        )

    wrong_constraints = list(pymatgen_semantic.selective_dynamics_fixed or ())
    wrong_constraints[0] = (False, False, False)
    with pytest.raises(vasp.SemanticComparisonError, match="selective_dynamics_mismatch"):
        vasp.compare_three_parser_semantics(
            ovito_semantic,
            ase_semantic,
            replace(
                pymatgen_semantic,
                selective_dynamics_fixed=tuple(wrong_constraints),
            ),
        )


def test_three_parser_comparison_rejects_one_missing_raw_hash() -> None:
    ovito, ase, pymatgen = _matching_three_parser_semantics()

    with pytest.raises(vasp.SemanticComparisonError, match="raw_input_sha256_missing"):
        vasp.compare_three_parser_semantics(
            replace(ovito, raw_input_sha256=None),
            ase,
            pymatgen,
        )


def test_three_parser_comparison_rejects_all_missing_raw_hashes() -> None:
    ovito, ase, pymatgen = _matching_three_parser_semantics()

    with pytest.raises(vasp.SemanticComparisonError, match="raw_input_sha256_missing"):
        vasp.compare_three_parser_semantics(
            replace(ovito, raw_input_sha256=None),
            replace(ase, raw_input_sha256=None),
            replace(pymatgen, raw_input_sha256=None),
        )


def test_three_parser_comparison_rejects_mismatched_raw_hashes() -> None:
    ovito, ase, pymatgen = _matching_three_parser_semantics()

    with pytest.raises(vasp.SemanticComparisonError, match="raw_input_sha256_mismatch"):
        vasp.compare_three_parser_semantics(
            replace(ovito, raw_input_sha256="0" * 64),
            ase,
            pymatgen,
        )


def test_vasp4_without_explicit_species_fails_before_any_fallback(tmp_path: Path) -> None:
    raw = tmp_path / "POSCAR"
    raw.write_text(
        "ambiguous vasp4\n1.0\n3 0 0\n0 3 0\n0 0 3\n1\nDirect\n0 0 0\n",
        encoding="ascii",
        newline="\n",
    )
    digest = hashlib.sha256(raw.read_bytes()).hexdigest()

    with pytest.raises(vasp.SemanticComparisonError, match="vasp4_species_evidence_required"):
        vasp.parse_ase_vasp_semantic(raw, expected_sha256=digest)
    with pytest.raises(vasp.SemanticComparisonError, match="vasp4_species_evidence_required"):
        vasp.parse_pymatgen_vasp_semantic(raw, expected_sha256=digest)


def test_slab_camera_manifest_has_fixed_views_center_and_framing() -> None:
    semantic = vasp.parse_pymatgen_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    profile = vasp.OVITO_RENDER_PROFILE.for_system_kind("slab")
    manifest = vasp.build_camera_manifest(semantic, profile)

    assert tuple(view["view_id"] for view in manifest["views"]) == vasp.REQUIRED_VIEW_IDS
    assert manifest["projection"] == "orthographic"
    assert manifest["crop"] is False
    assert manifest["framing_padding_fraction"] == pytest.approx(0.12)

    lattice = [[value / 10**10 for value in vector] for vector in semantic.lattice_q1e10]
    expected_center = tuple(
        sum(lattice[axis][column] for axis in range(3)) / 2 for column in range(3)
    )
    assert tuple(manifest["target"]) == pytest.approx(expected_center)

    by_id = {view["view_id"]: view for view in manifest["views"]}
    normal = tuple(manifest["basis"]["n"])
    c_vector = tuple(lattice[2])
    assert sum(a * b for a, b in zip(normal, c_vector, strict=True)) >= 0.0
    assert tuple(by_id["TOP"]["look_direction"]) == pytest.approx(tuple(-x for x in normal))
    for view in manifest["views"]:
        assert max(abs(value) for value in view["cell_ndc_bounds"]) <= 0.92
        assert max(abs(value) for value in view["atom_sphere_ndc_bounds"]) <= 0.92

    vasp.validate_camera_manifest(manifest, semantic, profile)
    wrong = json.loads(json.dumps(manifest))
    wrong["views"][0]["look_direction"] = [1.0, 0.0, 0.0]
    with pytest.raises(vasp.RenderIntegrityError, match="camera_manifest_mismatch"):
        vasp.validate_camera_manifest(wrong, semantic, profile)


def test_generic_camera_manifest_uses_three_cell_plane_normals() -> None:
    semantic = vasp.parse_pymatgen_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    profile = vasp.PYVISTA_RENDER_PROFILE.for_system_kind("bulk")
    manifest = vasp.build_camera_manifest(semantic, profile)

    assert manifest["basis"]["mode"] == "generic_cell_planes"
    assert set(manifest["basis"]) >= {"ab_normal", "bc_normal", "ca_normal"}
    assert tuple(view["view_id"] for view in manifest["views"]) == vasp.REQUIRED_VIEW_IDS
    vasp.validate_camera_manifest(manifest, semantic, profile)


@pytest.mark.parametrize(
    ("claim", "expected_family"),
    [
        ("generic", "generic"),
        ("bulk", "generic"),
        ("slab", "slab"),
        ("adsorption", "adsorption"),
        ("defect", "defect"),
        ("neb", "neb"),
    ],
)
def test_render_profile_selects_all_stage4_task_families_deterministically(
    claim: str,
    expected_family: str,
) -> None:
    profile = vasp.OVITO_RENDER_PROFILE.for_system_kind(claim)

    assert profile.system_kind == expected_family


@pytest.mark.parametrize("family", ["generic", "slab", "adsorption", "defect", "neb"])
@pytest.mark.parametrize("claim_template", [" {family}", "{family} ", "{family}/neb"])
def test_render_profile_rejects_adversarial_near_match_family_claims(
    family: str,
    claim_template: str,
) -> None:
    with pytest.raises(vasp.RenderIntegrityError, match="unsupported_system_kind"):
        vasp.OVITO_RENDER_PROFILE.for_system_kind(claim_template.format(family=family))


@pytest.mark.parametrize("claim", ["", "surface", "static", "NEB", "bulk-like"])
def test_render_profile_rejects_unsupported_family_claim_boundaries(claim: str) -> None:
    with pytest.raises(vasp.RenderIntegrityError, match="unsupported_system_kind"):
        vasp.OVITO_RENDER_PROFILE.for_system_kind(claim)


def test_neb_camera_manifest_is_explicitly_single_structure_only() -> None:
    semantic = vasp.parse_pymatgen_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    profile = vasp.OVITO_RENDER_PROFILE.for_system_kind("neb")
    manifest = vasp.build_camera_manifest(semantic, profile)

    assert manifest["system_kind"] == "neb"
    assert manifest["basis"]["mode"] == "neb_single_structure_cell_planes"
    assert manifest["basis"]["scope"] == "single_structure_only"
    assert tuple(view["view_id"] for view in manifest["views"]) == vasp.REQUIRED_VIEW_IDS
    assert "images" not in manifest
    assert "path" not in manifest
    vasp.validate_camera_manifest(manifest, semantic, profile)


@pytest.mark.parametrize(
    "profile",
    [
        vasp.OVITO_RENDER_PROFILE.for_system_kind("slab"),
        vasp.PYVISTA_RENDER_PROFILE.for_system_kind("defect"),
    ],
)
def test_camera_manifest_depth_clipping_has_eight_percent_margin_and_tamper_fails(
    profile: object,
) -> None:
    semantic = vasp.parse_pymatgen_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    manifest = vasp.build_camera_manifest(semantic, profile)

    for view in manifest["views"]:
        cell_min, cell_max = view["cell_view_depth_bounds"]
        atom_min, atom_max = view["atom_sphere_view_depth_bounds"]
        scene_min, scene_max = view["scene_view_depth_bounds"]
        near, far = view["clipping_range"]
        assert scene_min == min(cell_min, atom_min)
        assert scene_max == max(cell_max, atom_max)
        scene_span = scene_max - scene_min
        assert (scene_min - near) / scene_span >= 0.08 - 1e-12
        assert (far - scene_max) / scene_span >= 0.08 - 1e-12
        assert near > 0.0
        assert far > near

    tampered = json.loads(json.dumps(manifest))
    view = tampered["views"][0]
    scene_min, scene_max = view["scene_view_depth_bounds"]
    view["clipping_range"][0] = scene_min - (scene_max - scene_min) * 0.079
    with pytest.raises(vasp.RenderIntegrityError, match="depth_clipping_margin_insufficient"):
        vasp.validate_camera_manifest(tampered, semantic, profile)


def test_image_integrity_accepts_valid_rgba_and_rejects_anomalies(tmp_path: Path) -> None:
    valid = tmp_path / "valid.png"
    _valid_panel(valid)
    integrity = vasp.inspect_rgba_panel(valid)
    assert integrity.width == 1024
    assert integrity.height == 1024
    assert integrity.color_mode == "RGBA"
    assert integrity.non_background_pixels >= 525
    assert integrity.non_background_fraction <= 0.95
    vasp.validate_rgba_panel(valid, integrity)

    shaded_cell = tmp_path / "shaded-cell.png"
    image = Image.new("RGBA", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((100, 120, 920, 900), outline=(24, 24, 24, 255), width=4)
    draw.ellipse((420, 420, 560, 560), fill=(84, 153, 127, 255))
    image.save(shaded_cell)
    shaded_integrity = vasp.inspect_rgba_panel(shaded_cell)
    assert shaded_integrity.cell_line_pixels >= 16

    blank = tmp_path / "blank.png"
    Image.new("RGBA", (1024, 1024), "white").save(blank)
    with pytest.raises(vasp.RenderIntegrityError, match="blank_image"):
        vasp.inspect_rgba_panel(blank)

    monochrome = tmp_path / "monochrome.png"
    image = Image.new("RGBA", (1024, 1024), "white")
    ImageDraw.Draw(image).rectangle((100, 100, 900, 900), fill=(32, 32, 32, 255))
    image.save(monochrome)
    with pytest.raises(vasp.RenderIntegrityError, match="monochrome_anomaly"):
        vasp.inspect_rgba_panel(monochrome)

    dark_neutral_dominance = tmp_path / "dark-neutral-dominance.png"
    image = Image.new("RGBA", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((200, 200, 800, 800), fill=(32, 32, 32, 255))
    draw.rectangle((300, 300, 700, 700), fill=(28, 28, 28, 255))
    image.save(dark_neutral_dominance)
    with pytest.raises(vasp.RenderIntegrityError, match="dark_neutral_dominance"):
        vasp.inspect_rgba_panel(dark_neutral_dominance)

    cropped = tmp_path / "cropped.png"
    image = Image.new("RGBA", (1024, 1024), (40, 80, 120, 255))
    ImageDraw.Draw(image).rectangle((0, 0, 50, 50), fill="white")
    image.save(cropped)
    with pytest.raises(vasp.RenderIntegrityError, match="foreground_fraction_exceeded"):
        vasp.inspect_rgba_panel(cropped)

    missing_cell = tmp_path / "missing-cell.png"
    image = Image.new("RGBA", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse((300, 300, 550, 550), fill=(80, 120, 180, 255))
    draw.ellipse((600, 500, 750, 650), fill=(180, 80, 120, 255))
    image.save(missing_cell)
    with pytest.raises(vasp.RenderIntegrityError, match="missing_cell_lines"):
        vasp.inspect_rgba_panel(missing_cell)


def test_atom_style_gate_rejects_multicolor_images_without_expected_atom_colors(
    tmp_path: Path,
) -> None:
    panel = tmp_path / "no-atom-colors.png"
    _styled_panel(panel, ((220, 60, 70, 255), (230, 180, 40, 255)))

    with pytest.raises(vasp.RenderIntegrityError, match="atom_style_not_visible"):
        vasp.inspect_rgba_panel(panel, expected_atom_styles=_expected_atom_styles())


def test_atom_style_gate_rejects_missing_and_wrong_species_colors(tmp_path: Path) -> None:
    styles = _expected_atom_styles()
    silicon = tuple(styles[0]["color_rgba"])
    missing_oxygen = tmp_path / "missing-oxygen.png"
    _styled_panel(missing_oxygen, (silicon,))
    with pytest.raises(vasp.RenderIntegrityError, match="atom_style_not_visible:O"):
        vasp.inspect_rgba_panel(missing_oxygen, expected_atom_styles=styles)

    wrong = tmp_path / "wrong-colors.png"
    _styled_panel(wrong, ((150, 55, 170, 255), (210, 145, 40, 255)))
    with pytest.raises(vasp.RenderIntegrityError, match="atom_style_not_visible"):
        vasp.inspect_rgba_panel(wrong, expected_atom_styles=styles)


def test_atom_style_gate_does_not_allow_one_species_color_to_satisfy_another(
    tmp_path: Path,
) -> None:
    profiles = importlib.import_module("chem_compute_vasp.structure_review_profiles")
    carbon = {"species": "C", **profiles.species_style("C", vasp.OVITO_RENDER_PROFILE)}
    chlorine = {
        "species": "Cl",
        **profiles.species_style("Cl", vasp.OVITO_RENDER_PROFILE),
    }
    assert math.dist(carbon["color_rgba"][:3], chlorine["color_rgba"][:3]) < 18
    panel = tmp_path / "carbon-only.png"
    _styled_panel(panel, (tuple(carbon["color_rgba"]),))

    with pytest.raises(vasp.RenderIntegrityError, match="atom_style_not_visible:Cl"):
        vasp.inspect_rgba_panel(panel, expected_atom_styles=(carbon, chlorine))


def test_atom_style_gate_accepts_pyvista_flat_and_ovito_tachyon_shaded_colors(
    tmp_path: Path,
) -> None:
    styles = _expected_atom_styles()
    flat = tmp_path / "pyvista-flat.png"
    _styled_panel(flat, tuple(tuple(style["color_rgba"]) for style in styles))
    vasp.inspect_rgba_panel(flat, expected_atom_styles=styles)

    shaded = tmp_path / "ovito-tachyon-shaded.png"
    shaded_colors = tuple(
        (
            *(round(int(channel) * 0.55) for channel in style["color_rgba"][:3]),
            255,
        )
        for style in styles
    )
    _styled_panel(shaded, shaded_colors)
    vasp.inspect_rgba_panel(shaded, expected_atom_styles=styles)


def test_actual_ovito_v1_near_black_panel_fails_atom_style_gate() -> None:
    assert hashlib.sha256(OVITO_V1_NEAR_BLACK.read_bytes()).hexdigest() == (
        "803eeabd02b0557d3c68c3848ef97182e3d387c8ce0fd507a2ca056fcbfd2f9d"
    )
    with pytest.raises(vasp.RenderIntegrityError, match="atom_style_not_visible"):
        vasp.inspect_rgba_panel(
            OVITO_V1_NEAR_BLACK,
            expected_atom_styles=_expected_atom_styles(),
        )


def test_backend_finalization_binds_content_addressed_scene_atom_styles(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rules = importlib.import_module("chem_compute_vasp.structure_review_rules")
    ovito = importlib.import_module("chem_compute_vasp.render_ovito")
    profiles = importlib.import_module("chem_compute_vasp.structure_review_profiles")
    runtime = importlib.import_module("chem_compute_vasp.structure_review_runtime")
    # Synthetic manifests exercise style integrity; real workers verify installed versions.
    monkeypatch.setattr(
        runtime, "_probe_package_versions", lambda _interpreter, _names: {"ovito": "3.15.5"}
    )
    output = tmp_path / "bound-style-output"
    output.mkdir()
    request = vasp.RawVaspRenderRequest.create(
        raw_source=FIXTURE,
        output_directory=output,
        profile=vasp.OVITO_RENDER_PROFILE,
    )
    parsed = vasp.parse_pymatgen_vasp_semantic(FIXTURE, expected_sha256=RAW_SHA256)
    semantic = replace(
        parsed,
        parser_path_id="ovito.vasp.raw",
        parser_version="3.15.5",
        selective_dynamics_fixed=None,
    )
    camera = vasp.build_camera_manifest(semantic, request.profile)
    scene = ovito._ovito_scene_manifest(request, semantic)
    manifests = rules.write_backend_manifests(
        request,
        semantic,
        camera,
        scene,
        scene_prefix="ovito-scene",
    )
    runtime_payload = runtime.build_runtime_process_manifest(
        request,
        process_id="a.ovito.raw-parse-tachyon-render",
        chain_id="A",
        package_versions={"ovito": "3.15.5"},
        loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
        source_files=runtime.runtime_source_files_for_process("a.ovito.raw-parse-tachyon-render"),
    )
    runtime_file, runtime_sha = profiles.write_content_addressed_json(
        output,
        "runtime-a-ovito",
        runtime_payload,
    )
    raw_panels = {}
    for view_id in vasp.REQUIRED_VIEW_IDS:
        panel = output / f"raw-{view_id}.png"
        _styled_panel(panel, ((220, 60, 70, 255), (230, 180, 40, 255)))
        raw_panels[view_id] = panel

    with pytest.raises(vasp.RenderIntegrityError, match="atom_style_not_visible"):
        rules.finalize_backend_result(
            request,
            semantic,
            camera,
            manifests,
            raw_panels,
            runtime_manifest_refs=(
                {
                    "process_id": "a.ovito.raw-parse-tachyon-render",
                    "manifest_file": runtime_file,
                    "manifest_sha256": runtime_sha,
                },
            ),
            started_at="2026-01-01T00:00:00Z",
        )


def test_runtime_process_manifest_source_identity_is_hash_stable(tmp_path: Path) -> None:
    profiles = importlib.import_module("chem_compute_vasp.structure_review_profiles")
    runtime = importlib.import_module("chem_compute_vasp.structure_review_runtime")
    request = vasp.RawVaspRenderRequest.create(
        raw_source=FIXTURE,
        output_directory=tmp_path / "runtime-stability",
        profile=vasp.OVITO_RENDER_PROFILE,
    )
    arguments = {
        "process_id": "a.ovito.raw-parse-tachyon-render",
        "chain_id": "A",
        "package_versions": {"ovito": "3.15.5"},
        "loaded_inputs": {"raw_input_sha256": request.raw_input_sha256},
        "source_files": (Path(runtime.__file__), Path(profiles.__file__)),
    }

    first = runtime.build_runtime_process_manifest(request, **arguments)
    second = runtime.build_runtime_process_manifest(request, **arguments)

    assert profiles.canonical_json_sha256(first) == profiles.canonical_json_sha256(second)
    source = first["source_identity"]
    assert len(source["git_commit"]) == 40
    assert isinstance(source["git_dirty"], bool)
    assert len(source["git_status_sha256"]) == 64
    assert source["files_sha256"]
    assert first["loaded_inputs"] == {"raw_input_sha256": RAW_SHA256}


def test_runtime_source_identity_includes_projected_coverage_gate() -> None:
    runtime = importlib.import_module("chem_compute_vasp.structure_review_runtime")

    for process_id in (
        "a.ovito.raw-parse-tachyon-render",
        "b.ase.raw-parse",
        "b.pyvista-vtk.dto-render",
    ):
        source_names = {path.name for path in runtime.runtime_source_files_for_process(process_id)}
        assert "structure_review_coverage.py" in source_names


def test_runtime_package_probe_does_not_inherit_mcp_stdin(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    runtime = importlib.import_module("chem_compute_vasp.structure_review_runtime")

    def _probe(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs.get("stdin") is subprocess.DEVNULL, "package probe inherited MCP stdin"
        return subprocess.CompletedProcess(
            args[0],
            0,
            stdout='{"pillow":"12.3.0"}',
            stderr="",
        )

    monkeypatch.setattr(runtime.subprocess, "run", _probe)

    assert runtime._probe_package_versions(Path(sys.executable), ("pillow",)) == {
        "pillow": "12.3.0"
    }


@pytest.mark.parametrize("git_name", ("git.exe", "git.cmd"))
def test_runtime_git_probe_does_not_inherit_mcp_stdin(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    git_name: str,
) -> None:
    runtime = importlib.import_module("chem_compute_vasp.structure_review_runtime")
    monkeypatch.setattr(runtime.shutil, "which", lambda _name: str(tmp_path / git_name))

    def _git(*args: object, **kwargs: object) -> subprocess.CompletedProcess[str]:
        assert kwargs.get("stdin") is subprocess.DEVNULL, "git probe inherited MCP stdin"
        return subprocess.CompletedProcess(args[0], 0, stdout="a" * 40, stderr="")

    monkeypatch.setattr(runtime.subprocess, "run", _git)

    assert runtime._git_output(tmp_path, ("rev-parse", "HEAD")) == "a" * 40


def test_runtime_process_manifest_rejects_changed_source_and_wrong_interpreter(
    tmp_path: Path,
) -> None:
    runtime = importlib.import_module("chem_compute_vasp.structure_review_runtime")
    request = vasp.RawVaspRenderRequest.create(
        raw_source=FIXTURE,
        output_directory=tmp_path / "runtime-freshness",
        profile=vasp.OVITO_RENDER_PROFILE,
    )
    source = tmp_path / "runtime-source.py"
    source.write_text("VALUE = 1\n", encoding="ascii")
    package_versions = {"pillow": version("pillow")}
    manifest = runtime.build_runtime_process_manifest(
        request,
        process_id="a.ovito.raw-parse-tachyon-render",
        chain_id="A",
        package_versions=package_versions,
        loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
        source_files=(source,),
    )

    with pytest.raises(vasp.RenderIntegrityError, match="runtime_interpreter_mismatch"):
        runtime.validate_runtime_process_manifest(
            manifest,
            request,
            process_id="a.ovito.raw-parse-tachyon-render",
            chain_id="A",
            required_packages=package_versions,
            loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
            source_files=(source,),
            expected_interpreter=tmp_path / "other-python.exe",
        )

    false_package_versions = {"pillow": "0.0.0"}
    false_package_manifest = runtime.build_runtime_process_manifest(
        request,
        process_id="a.ovito.raw-parse-tachyon-render",
        chain_id="A",
        package_versions=false_package_versions,
        loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
        source_files=(source,),
    )
    with pytest.raises(vasp.RenderIntegrityError, match="runtime_package_probe_mismatch"):
        runtime.validate_runtime_process_manifest(
            false_package_manifest,
            request,
            process_id="a.ovito.raw-parse-tachyon-render",
            chain_id="A",
            required_packages=false_package_versions,
            loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
            source_files=(source,),
            expected_interpreter=Path(sys.executable),
        )

    source.write_text("VALUE = 2\n", encoding="ascii")
    with pytest.raises(vasp.RenderIntegrityError, match="runtime_source_identity_mismatch"):
        runtime.validate_runtime_process_manifest(
            manifest,
            request,
            process_id="a.ovito.raw-parse-tachyon-render",
            chain_id="A",
            required_packages=package_versions,
            loaded_inputs={"raw_input_sha256": request.raw_input_sha256},
            source_files=(source,),
            expected_interpreter=Path(sys.executable),
        )


def test_ase_parser_uses_validated_bytes_when_source_changes_during_parse(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw = tmp_path / "POSCAR"
    original = FIXTURE.read_bytes()
    changed = original.replace(b"Si O", b"C  Cl", 1)
    assert changed != original
    raw.write_bytes(original)
    expected_sha256 = hashlib.sha256(original).hexdigest()
    original_read_bytes = Path.read_bytes
    changed_after_read = False

    def read_then_change(path: Path) -> bytes:
        nonlocal changed_after_read
        data = original_read_bytes(path)
        if path.resolve() == raw.resolve() and not changed_after_read:
            changed_after_read = True
            raw.write_bytes(changed)
        return data

    monkeypatch.setattr(Path, "read_bytes", read_then_change)

    semantic = vasp.parse_ase_vasp_semantic(raw, expected_sha256=expected_sha256)

    assert changed_after_read is True
    assert semantic.species == ("Si", "O", "O")


def test_contact_sheet_uses_panel_image_health_metrics(tmp_path: Path) -> None:
    rules = importlib.import_module("chem_compute_vasp.structure_review_rules")
    panels = []
    expected_cell_line_pixels = 0
    for index in range(4):
        panel = tmp_path / f"panel-{index}.png"
        image = Image.new("RGBA", (1024, 1024), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((100, 120, 920, 900), outline=(24, 24, 24, 255), width=4)
        draw.ellipse((420, 420, 560, 560), fill=(84, 153, 127, 255))
        image.save(panel)
        panels.append(panel)
        expected_cell_line_pixels += vasp.inspect_rgba_panel(panel).cell_line_pixels

    integrity = rules.build_contact_sheet(panels, tmp_path / "contact-sheet.png")

    assert integrity.cell_line_pixels == expected_cell_line_pixels


def test_contact_sheet_rejects_dark_neutral_dominance(tmp_path: Path) -> None:
    rules = importlib.import_module("chem_compute_vasp.structure_review_rules")
    panels = []
    for index in range(4):
        panel = tmp_path / f"dark-panel-{index}.png"
        image = Image.new("RGBA", (1024, 1024), "white")
        draw = ImageDraw.Draw(image)
        draw.rectangle((200, 200, 800, 800), fill=(32, 32, 32, 255))
        draw.rectangle((300, 300, 700, 700), fill=(28, 28, 28, 255))
        image.save(panel)
        panels.append(panel)

    with pytest.raises(vasp.RenderIntegrityError, match="dark_neutral_dominance"):
        rules.build_contact_sheet(panels, tmp_path / "dark-contact-sheet.png")


def test_pixel_artifact_and_canonical_hashes_are_independently_checked(tmp_path: Path) -> None:
    panel = tmp_path / "panel.png"
    _valid_panel(panel)
    integrity = vasp.inspect_rgba_panel(panel)

    image = Image.open(panel)
    pixels = image.convert("RGBA")
    pixels.putpixel((500, 500), (1, 2, 3, 255))
    pixels.save(panel, format="PNG", compress_level=9, optimize=False)
    with pytest.raises(vasp.RenderIntegrityError, match="artifact_sha256_mismatch"):
        vasp.validate_rgba_panel(panel, integrity)

    _valid_panel(panel)
    fresh = vasp.inspect_rgba_panel(panel)
    metadata = PngImagePlugin.PngInfo()
    metadata.add_text("tamper", "metadata-only")
    with Image.open(panel) as source:
        source.save(panel, format="PNG", pnginfo=metadata, compress_level=9, optimize=False)
    assert vasp.inspect_rgba_panel(panel).pixel_sha256 == fresh.pixel_sha256
    with pytest.raises(vasp.RenderIntegrityError, match="artifact_sha256_mismatch"):
        vasp.validate_rgba_panel(panel, fresh)

    wrong_canonical = replace(fresh, canonical_png_sha256="0" * 64)
    with pytest.raises(vasp.RenderIntegrityError, match="canonical_png_sha256_mismatch"):
        vasp.validate_rgba_panel(panel, wrong_canonical, verify_artifact=False)


def test_pixel_encoding_is_width_height_rgba_then_row_major_pixels(tmp_path: Path) -> None:
    panel = tmp_path / "panel.png"
    _valid_panel(panel)
    integrity = vasp.inspect_rgba_panel(panel)
    with Image.open(panel) as image:
        rgba = image.convert("RGBA")
        expected = hashlib.sha256(
            (1024).to_bytes(4, "big") + (1024).to_bytes(4, "big") + b"RGBA" + rgba.tobytes()
        ).hexdigest()
    assert integrity.pixel_sha256 == expected


def test_profile_rejects_crop_or_noncanonical_panel_size() -> None:
    profile = vasp.OVITO_RENDER_PROFILE.to_dict()
    profile["crop"] = True
    with pytest.raises(vasp.RenderIntegrityError, match="crop_must_be_false"):
        vasp.RenderBackendProfile.from_dict(profile)

    profile = vasp.PYVISTA_RENDER_PROFILE.to_dict()
    profile["image_width"] = 800
    with pytest.raises(vasp.RenderIntegrityError, match="panel_size_must_be_1024"):
        vasp.RenderBackendProfile.from_dict(profile)

    profile = vasp.OVITO_RENDER_PROFILE.to_dict()
    profile["depth_clipping_margin_fraction"] = 0.079
    with pytest.raises(
        vasp.RenderIntegrityError,
        match="depth_clipping_margin_fraction_mismatch",
    ):
        vasp.RenderBackendProfile.from_dict(profile)


def test_semantic_json_quantizes_and_normalizes_negative_zero() -> None:
    semantic = vasp.StructureSemanticRecord.from_values(
        parser_path_id="test.vasp.raw",
        parser_version="1",
        species=("Si",),
        pbc=(True, True, True),
        lattice=((4.0, -0.0, 0.0), (0.0, 4.0, 0.0), (0.0, 0.0, 4.0)),
        fractional_coordinates=((-1e-14, 1.0, 0.25),),
        selective_dynamics_fixed=None,
    )
    payload = semantic.to_dict()
    assert payload["lattice_q1e10"][0][1] == 0
    assert payload["wrapped_fractional_q1e10"][0] == [0, 0, 2_500_000_000]
    assert math.isfinite(semantic.volume_angstrom3)
