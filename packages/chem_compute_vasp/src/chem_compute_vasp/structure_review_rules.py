from __future__ import annotations

import hashlib
import io
import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from importlib.metadata import version
from pathlib import Path
from typing import Any, SupportsFloat, SupportsIndex, SupportsInt, TypeVar, cast

from PIL import Image

if __package__:
    from .structure_review_coverage import validate_atom_style_visibility
    from .structure_review_profiles import (
        REQUIRED_VIEW_IDS,
        RawVaspRenderRequest,
        RenderBackendProfile,
        RenderIntegrityError,
        canonical_json_bytes,
        canonical_json_sha256,
        raw_vasp_source_manifest,
        species_style,
        validate_camera_manifest,
        validate_raw_vasp_snapshot,
        write_content_addressed_json,
    )
    from .structure_review_runtime import (
        validate_runtime_audit,
        write_validated_runtime_audit,
    )
else:
    from structure_review_coverage import (  # type: ignore[no-redef]
        validate_atom_style_visibility,
    )
    from structure_review_profiles import (  # type: ignore[no-redef]
        REQUIRED_VIEW_IDS,
        RawVaspRenderRequest,
        RenderBackendProfile,
        RenderIntegrityError,
        canonical_json_bytes,
        canonical_json_sha256,
        raw_vasp_source_manifest,
        species_style,
        validate_camera_manifest,
        validate_raw_vasp_snapshot,
        write_content_addressed_json,
    )
    from structure_review_runtime import (  # type: ignore[no-redef]
        validate_runtime_audit,
        write_validated_runtime_audit,
    )


_T = TypeVar("_T")
_QUANTIZATION = Decimal("10000000000")
_SEMANTIC_FIELDS = {
    "schema_version",
    "parser_path_id",
    "parser_version",
    "raw_input_sha256",
    "atom_count",
    "species",
    "pbc",
    "quantization_scale",
    "lattice_q1e10",
    "wrapped_fractional_q1e10",
    "selective_dynamics_fixed",
}


class SemanticComparisonError(ValueError):
    """Raised when independent VASP parser semantics disagree."""


@dataclass(frozen=True, slots=True)
class StructureSemanticRecord:
    parser_path_id: str
    parser_version: str
    species: tuple[str, ...]
    pbc: tuple[bool, bool, bool]
    lattice_q1e10: tuple[tuple[int, int, int], ...]
    wrapped_fractional_q1e10: tuple[tuple[int, int, int], ...]
    selective_dynamics_fixed: tuple[tuple[bool, bool, bool], ...] | None
    raw_input_sha256: str | None = None

    def __post_init__(self) -> None:
        if not self.parser_path_id or not self.parser_version:
            raise SemanticComparisonError("parser_identity_missing")
        if not self.species or len(self.species) != len(self.wrapped_fractional_q1e10):
            raise SemanticComparisonError("semantic_atom_count_mismatch")
        if len(self.lattice_q1e10) != 3 or any(len(vector) != 3 for vector in self.lattice_q1e10):
            raise SemanticComparisonError("semantic_lattice_shape_invalid")
        if any(len(vector) != 3 for vector in self.wrapped_fractional_q1e10):
            raise SemanticComparisonError("semantic_coordinate_shape_invalid")
        if len(self.pbc) != 3:
            raise SemanticComparisonError("semantic_pbc_shape_invalid")
        if self.selective_dynamics_fixed is not None and (
            len(self.selective_dynamics_fixed) != self.atom_count
            or any(len(vector) != 3 for vector in self.selective_dynamics_fixed)
        ):
            raise SemanticComparisonError("semantic_selective_dynamics_shape_invalid")
        if self.raw_input_sha256 is not None:
            _require_sha256(self.raw_input_sha256, "raw_input_sha256")

    @property
    def atom_count(self) -> int:
        return len(self.species)

    @property
    def volume_angstrom3(self) -> float:
        lattice = self.lattice_angstrom
        return abs(_determinant(lattice))

    @property
    def lattice_angstrom(self) -> tuple[tuple[float, float, float], ...]:
        return tuple(_dequantized_vector(vector) for vector in self.lattice_q1e10)

    @property
    def wrapped_fractional_coordinates(self) -> tuple[tuple[float, float, float], ...]:
        return tuple(_dequantized_vector(vector) for vector in self.wrapped_fractional_q1e10)

    @classmethod
    def from_values(
        cls,
        *,
        parser_path_id: str,
        parser_version: str,
        species: Sequence[str],
        pbc: Sequence[bool],
        lattice: Sequence[Sequence[float]],
        fractional_coordinates: Sequence[Sequence[float]],
        selective_dynamics_fixed: Sequence[Sequence[bool]] | None,
        raw_input_sha256: str | None = None,
    ) -> StructureSemanticRecord:
        return cls(
            parser_path_id=parser_path_id,
            parser_version=parser_version,
            species=tuple(str(symbol) for symbol in species),
            pbc=_unchecked_triple(bool(value) for value in pbc),
            lattice_q1e10=tuple(
                _unchecked_triple(_quantized(value, wrap=False) for value in vector)
                for vector in lattice
            ),
            wrapped_fractional_q1e10=tuple(
                _unchecked_triple(_quantized(value, wrap=True) for value in vector)
                for vector in fractional_coordinates
            ),
            selective_dynamics_fixed=(
                None
                if selective_dynamics_fixed is None
                else tuple(
                    _unchecked_triple(bool(value) for value in vector)
                    for vector in selective_dynamics_fixed
                )
            ),
            raw_input_sha256=raw_input_sha256,
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> StructureSemanticRecord:
        if set(payload) != _SEMANTIC_FIELDS:
            raise SemanticComparisonError("semantic_fields_mismatch")
        if payload["schema_version"] != "chem_compute_vasp.structure_semantic.v1":
            raise SemanticComparisonError("semantic_schema_version_mismatch")
        if payload["quantization_scale"] != 10**10:
            raise SemanticComparisonError("semantic_quantization_scale_mismatch")
        selective = payload["selective_dynamics_fixed"]
        record = cls(
            parser_path_id=_semantic_string(payload["parser_path_id"], "parser_path_id"),
            parser_version=_semantic_string(payload["parser_version"], "parser_version"),
            species=tuple(
                _semantic_string(value, "species")
                for value in _semantic_sequence(payload["species"], "species")
            ),
            pbc=_unchecked_triple(
                _semantic_bool(value, "pbc") for value in _semantic_sequence(payload["pbc"], "pbc")
            ),
            lattice_q1e10=_integer_matrix(payload["lattice_q1e10"], "lattice_q1e10"),
            wrapped_fractional_q1e10=_integer_matrix(
                payload["wrapped_fractional_q1e10"],
                "wrapped_fractional_q1e10",
            ),
            selective_dynamics_fixed=(
                None
                if selective is None
                else _boolean_matrix(selective, "selective_dynamics_fixed")
            ),
            raw_input_sha256=(
                None
                if payload["raw_input_sha256"] is None
                else _semantic_string(payload["raw_input_sha256"], "raw_input_sha256")
            ),
        )
        if payload["atom_count"] != record.atom_count:
            raise SemanticComparisonError("semantic_atom_count_field_mismatch")
        return record

    def to_dict(self) -> dict[str, object]:
        return {
            "schema_version": "chem_compute_vasp.structure_semantic.v1",
            "parser_path_id": self.parser_path_id,
            "parser_version": self.parser_version,
            "raw_input_sha256": self.raw_input_sha256,
            "atom_count": self.atom_count,
            "species": list(self.species),
            "pbc": list(self.pbc),
            "quantization_scale": 10**10,
            "lattice_q1e10": [list(vector) for vector in self.lattice_q1e10],
            "wrapped_fractional_q1e10": [list(vector) for vector in self.wrapped_fractional_q1e10],
            "selective_dynamics_fixed": (
                None
                if self.selective_dynamics_fixed is None
                else [list(vector) for vector in self.selective_dynamics_fixed]
            ),
        }

    def content_sha256(self) -> str:
        return canonical_json_sha256(self.to_dict())

    def core_semantic_sha256(self) -> str:
        from chem_compute_core import StructureSemantic, canonical_structure_semantic_sha256

        constraints: list[tuple[str, tuple[int, ...]]] = []
        if self.selective_dynamics_fixed is not None:
            for axis, axis_name in enumerate(("x", "y", "z")):
                indices = tuple(
                    index
                    for index, fixed in enumerate(self.selective_dynamics_fixed)
                    if fixed[axis]
                )
                if indices:
                    constraints.append((f"selective_fixed_{axis_name}", indices))
        semantic = StructureSemantic(
            periodic=any(self.pbc),
            pbc=self.pbc,
            lattice=self.lattice_angstrom,
            atom_order=self.species,
            fractional_coordinates=self.wrapped_fractional_coordinates,
            constraints=tuple(constraints),
        )
        return canonical_structure_semantic_sha256(semantic)


@dataclass(frozen=True, slots=True)
class SemanticComparison:
    atom_count: int
    species: tuple[str, ...]
    pbc: tuple[bool, bool, bool]
    max_lattice_delta_angstrom: float
    max_mic_cartesian_delta_angstrom: float
    max_relative_volume_delta: float
    canonical_semantic_sha256: str


@dataclass(frozen=True, slots=True)
class ImageIntegrity:
    artifact_sha256: str
    canonical_png_sha256: str
    pixel_sha256: str
    width: int
    height: int
    color_mode: str
    non_background_pixels: int
    non_background_fraction: float
    cell_line_pixels: int

    def to_dict(self) -> dict[str, object]:
        return {
            "artifact_sha256": self.artifact_sha256,
            "canonical_png_sha256": self.canonical_png_sha256,
            "pixel_sha256": self.pixel_sha256,
            "width": self.width,
            "height": self.height,
            "color_mode": self.color_mode,
            "non_background_pixels": self.non_background_pixels,
            "non_background_fraction": self.non_background_fraction,
            "cell_line_pixels": self.cell_line_pixels,
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> ImageIntegrity:
        try:
            result = cls(
                artifact_sha256=str(payload["artifact_sha256"]),
                canonical_png_sha256=str(payload["canonical_png_sha256"]),
                pixel_sha256=str(payload["pixel_sha256"]),
                width=_coerce_int(payload["width"]),
                height=_coerce_int(payload["height"]),
                color_mode=str(payload["color_mode"]),
                non_background_pixels=_coerce_int(payload["non_background_pixels"]),
                non_background_fraction=_coerce_float(payload["non_background_fraction"]),
                cell_line_pixels=_coerce_int(payload["cell_line_pixels"]),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise RenderIntegrityError("image_integrity_manifest_invalid") from exc
        for field in ("artifact_sha256", "canonical_png_sha256", "pixel_sha256"):
            _require_sha256(getattr(result, field), field)
        return result


@dataclass(frozen=True, slots=True)
class BackendManifestFiles:
    source_manifest_file: str
    source_manifest_sha256: str
    semantic_file: str
    semantic_content_sha256: str
    render_config_file: str
    render_config_sha256: str
    camera_manifest_file: str
    camera_manifest_sha256: str
    scene_manifest_file: str
    scene_manifest_sha256: str


def parse_ase_vasp_semantic(
    raw_path: Path,
    *,
    expected_sha256: str,
) -> StructureSemanticRecord:
    raw_bytes = _validated_raw_vasp(raw_path, expected_sha256)
    selective_present = _has_selective_dynamics(raw_bytes)
    from ase.constraints import FixAtoms, FixScaled
    from ase.io import read

    try:
        atoms = read(io.StringIO(raw_bytes.decode("utf-8")), format="vasp")
    except UnicodeDecodeError as exc:
        raise SemanticComparisonError("raw_vasp_not_utf8") from exc
    if isinstance(atoms, list):
        raise SemanticComparisonError("raw_vasp_multiple_images")
    fixed = [[False, False, False] for _ in range(len(atoms))]
    for constraint in atoms.constraints:
        if isinstance(constraint, FixScaled):
            for index in constraint.get_indices():  # type: ignore[no-untyped-call]
                fixed[int(index)] = [bool(value) for value in constraint.mask]
        elif isinstance(constraint, FixAtoms):
            for index in constraint.get_indices():  # type: ignore[no-untyped-call]
                fixed[int(index)] = [True, True, True]
        else:
            raise SemanticComparisonError(f"unsupported_ase_constraint:{type(constraint).__name__}")
    return StructureSemanticRecord.from_values(
        parser_path_id="ase.vasp.raw",
        parser_version=version("ase"),
        species=atoms.get_chemical_symbols(),  # type: ignore[no-untyped-call]
        pbc=tuple(bool(value) for value in atoms.pbc),
        lattice=atoms.cell.array.tolist(),
        fractional_coordinates=atoms.get_scaled_positions(  # type: ignore[no-untyped-call]
            wrap=True
        ).tolist(),
        selective_dynamics_fixed=fixed if selective_present else None,
        raw_input_sha256=expected_sha256,
    )


def parse_pymatgen_vasp_semantic(
    raw_path: Path,
    *,
    expected_sha256: str,
) -> StructureSemanticRecord:
    raw_bytes = _validated_raw_vasp(raw_path, expected_sha256)
    import numpy as np
    from pymatgen.io.vasp.inputs import Poscar

    try:
        text = raw_bytes.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SemanticComparisonError("raw_vasp_not_utf8") from exc
    poscar = Poscar.from_str(text)
    selective = poscar.selective_dynamics
    fixed = (
        None
        if selective is None
        else tuple(
            tuple(not bool(value) for value in vector) for vector in np.asarray(selective).tolist()
        )
    )
    return StructureSemanticRecord.from_values(
        parser_path_id="pymatgen.vasp.raw",
        parser_version=version("pymatgen"),
        species=tuple(str(site.specie.symbol) for site in poscar.structure),
        pbc=(True, True, True),
        lattice=poscar.structure.lattice.matrix.tolist(),
        fractional_coordinates=poscar.structure.frac_coords.tolist(),
        selective_dynamics_fixed=fixed,
        raw_input_sha256=expected_sha256,
    )


def compare_three_parser_semantics(
    ovito: StructureSemanticRecord,
    ase: StructureSemanticRecord,
    pymatgen: StructureSemanticRecord,
) -> SemanticComparison:
    if ovito.parser_path_id != "ovito.vasp.raw":
        raise SemanticComparisonError("ovito_parser_path_mismatch")
    if ase.parser_path_id != "ase.vasp.raw":
        raise SemanticComparisonError("ase_parser_path_mismatch")
    if pymatgen.parser_path_id != "pymatgen.vasp.raw":
        raise SemanticComparisonError("pymatgen_parser_path_mismatch")
    records = (ovito, ase, pymatgen)
    identities = {(record.atom_count, record.species, record.pbc) for record in records}
    if len(identities) != 1:
        raise SemanticComparisonError("atom_identity_mismatch")
    raw_hashes = tuple(record.raw_input_sha256 for record in records)
    if any(raw_hash is None for raw_hash in raw_hashes):
        raise SemanticComparisonError("raw_input_sha256_missing")
    if len(set(raw_hashes)) != 1:
        raise SemanticComparisonError("raw_input_sha256_mismatch")
    if ase.selective_dynamics_fixed != pymatgen.selective_dynamics_fixed:
        raise SemanticComparisonError("selective_dynamics_mismatch")

    pairs = ((ovito, ase), (ovito, pymatgen), (ase, pymatgen))
    lattice_delta = max(_lattice_delta(first, second) for first, second in pairs)
    if lattice_delta > 1e-8:
        raise SemanticComparisonError(f"lattice_delta_exceeded:{lattice_delta:.12g}")

    mic_delta = max(_mic_cartesian_delta(first, second) for first, second in pairs)
    if mic_delta > 1e-7:
        raise SemanticComparisonError(f"mic_cartesian_delta_exceeded:{mic_delta:.12g}")

    volume_delta = max(_relative_volume_delta(first, second) for first, second in pairs)
    if volume_delta > 1e-10:
        raise SemanticComparisonError(f"relative_volume_delta_exceeded:{volume_delta:.12g}")

    return SemanticComparison(
        atom_count=ovito.atom_count,
        species=ovito.species,
        pbc=ovito.pbc,
        max_lattice_delta_angstrom=lattice_delta,
        max_mic_cartesian_delta_angstrom=mic_delta,
        max_relative_volume_delta=volume_delta,
        canonical_semantic_sha256=pymatgen.core_semantic_sha256(),
    )


def inspect_rgba_panel(
    path: Path,
    *,
    expected_atom_styles: Sequence[Mapping[str, object]] | None = None,
) -> ImageIntegrity:
    return _inspect_rgba_image(
        path,
        expected_size=(1024, 1024),
        require_gate=True,
        expected_atom_styles=expected_atom_styles,
    )


def _inspect_rgba_image(
    path: Path,
    *,
    expected_size: tuple[int, int],
    require_gate: bool,
    expected_atom_styles: Sequence[Mapping[str, object]] | None = None,
) -> ImageIntegrity:
    artifact_bytes = path.read_bytes()
    with Image.open(io.BytesIO(artifact_bytes)) as image:
        if image.size != expected_size:
            raise RenderIntegrityError(f"panel_size_mismatch:{image.size}")
        if image.mode != "RGBA":
            raise RenderIntegrityError(f"panel_mode_mismatch:{image.mode}")
        rgba = image.copy()
    pixels = cast("list[tuple[int, int, int, int]]", list(rgba.get_flattened_data()))
    total = len(pixels)
    background = (255, 255, 255, 255)
    color_counts = Counter(pixels)
    foreground_counts = {
        pixel: count for pixel, count in color_counts.items() if pixel != background
    }
    foreground_count = sum(foreground_counts.values())
    if require_gate and foreground_count < max(64, math.ceil(0.0005 * total)):
        raise RenderIntegrityError(f"blank_image:{foreground_count}")
    foreground_fraction = foreground_count / total
    if require_gate and foreground_fraction > 0.95:
        raise RenderIntegrityError(f"foreground_fraction_exceeded:{foreground_fraction:.8f}")
    if require_gate and len(foreground_counts) < 2:
        raise RenderIntegrityError("monochrome_anomaly")
    if require_gate and expected_atom_styles is not None:
        validate_atom_style_visibility(
            foreground_counts,
            total_pixels=total,
            expected_atom_styles=expected_atom_styles,
        )
    dark_neutral_pixels = sum(
        count
        for pixel, count in foreground_counts.items()
        if max(pixel[:3]) <= 80 and max(pixel[:3]) - min(pixel[:3]) <= 12
    )
    if require_gate and dark_neutral_pixels / foreground_count >= 0.98:
        raise RenderIntegrityError("dark_neutral_dominance")
    cell_line_pixels = sum(
        count
        for pixel, count in foreground_counts.items()
        if pixel[3] == 255
        and min(pixel[:3]) >= 8
        and max(pixel[:3]) <= 32
        and max(pixel[:3]) - min(pixel[:3]) <= 1
    )
    if require_gate and cell_line_pixels < 16:
        raise RenderIntegrityError(f"missing_cell_lines:{cell_line_pixels}")

    canonical_bytes = _canonical_png_bytes(rgba)
    pixel_encoding = (
        rgba.width.to_bytes(4, "big") + rgba.height.to_bytes(4, "big") + b"RGBA" + rgba.tobytes()
    )
    return ImageIntegrity(
        artifact_sha256=hashlib.sha256(artifact_bytes).hexdigest(),
        canonical_png_sha256=hashlib.sha256(canonical_bytes).hexdigest(),
        pixel_sha256=hashlib.sha256(pixel_encoding).hexdigest(),
        width=rgba.width,
        height=rgba.height,
        color_mode="RGBA",
        non_background_pixels=foreground_count,
        non_background_fraction=foreground_fraction,
        cell_line_pixels=cell_line_pixels,
    )


def validate_rgba_panel(
    path: Path,
    expected: ImageIntegrity,
    *,
    verify_artifact: bool = True,
    expected_atom_styles: Sequence[Mapping[str, object]] | None = None,
) -> None:
    actual = inspect_rgba_panel(path, expected_atom_styles=expected_atom_styles)
    if verify_artifact and actual.artifact_sha256 != expected.artifact_sha256:
        raise RenderIntegrityError("artifact_sha256_mismatch")
    if actual.pixel_sha256 != expected.pixel_sha256:
        raise RenderIntegrityError("pixel_sha256_mismatch")
    if actual.canonical_png_sha256 != expected.canonical_png_sha256:
        raise RenderIntegrityError("canonical_png_sha256_mismatch")
    if (
        actual.width,
        actual.height,
        actual.color_mode,
        actual.non_background_pixels,
        actual.cell_line_pixels,
    ) != (
        expected.width,
        expected.height,
        expected.color_mode,
        expected.non_background_pixels,
        expected.cell_line_pixels,
    ):
        raise RenderIntegrityError("image_integrity_manifest_mismatch")


def canonicalize_rgba_png(
    source: Path,
    target: Path,
    *,
    expected_atom_styles: Sequence[Mapping[str, object]] | None = None,
) -> ImageIntegrity:
    with Image.open(source) as image:
        rgba = image.convert("RGBA")
    target.write_bytes(_canonical_png_bytes(rgba))
    return inspect_rgba_panel(target, expected_atom_styles=expected_atom_styles)


def build_contact_sheet(
    panel_paths: Sequence[Path],
    target: Path,
    *,
    expected_atom_styles: Sequence[Mapping[str, object]] | None = None,
) -> ImageIntegrity:
    if len(panel_paths) != 4:
        raise RenderIntegrityError("contact_sheet_requires_four_panels")
    contact = Image.new("RGBA", (2048, 2048), (255, 255, 255, 255))
    for path, origin in zip(panel_paths, ((0, 0), (1024, 0), (0, 1024), (1024, 1024)), strict=True):
        with Image.open(path) as image:
            if image.size != (1024, 1024) or image.mode != "RGBA":
                raise RenderIntegrityError("contact_sheet_panel_invalid")
            contact.paste(image, origin)
    target.write_bytes(_canonical_png_bytes(contact))
    return _inspect_rgba_image(
        target,
        expected_size=(2048, 2048),
        require_gate=True,
        expected_atom_styles=expected_atom_styles,
    )


def validate_raw_vasp_source(raw_path: Path, expected_sha256: str) -> bytes:
    """Validate a raw VASP source without consulting POTCAR or adjacent files."""

    return _validated_raw_vasp(raw_path, expected_sha256)


def write_backend_manifests(
    request: RawVaspRenderRequest,
    semantic: StructureSemanticRecord,
    camera_manifest: Mapping[str, object],
    scene_manifest: Mapping[str, object],
    *,
    scene_prefix: str,
) -> BackendManifestFiles:
    output = Path(request.output_directory)
    source_manifest = raw_vasp_source_manifest(
        request.raw_source_locator,
        request.raw_input_sha256,
    )
    source_file, source_sha = write_content_addressed_json(
        output,
        "source-manifest",
        source_manifest,
    )
    semantic_file, semantic_sha = write_content_addressed_json(
        output,
        "semantic",
        semantic.to_dict(),
    )
    render_config_file, render_config_sha = write_content_addressed_json(
        output,
        "render-config",
        request.profile.render_config(),
    )
    camera_file, camera_sha = write_content_addressed_json(
        output,
        "camera-manifest",
        camera_manifest,
    )
    scene_file, scene_sha = write_content_addressed_json(
        output,
        scene_prefix,
        scene_manifest,
    )
    return BackendManifestFiles(
        source_manifest_file=source_file,
        source_manifest_sha256=source_sha,
        semantic_file=semantic_file,
        semantic_content_sha256=semantic_sha,
        render_config_file=render_config_file,
        render_config_sha256=render_config_sha,
        camera_manifest_file=camera_file,
        camera_manifest_sha256=camera_sha,
        scene_manifest_file=scene_file,
        scene_manifest_sha256=scene_sha,
    )


def finalize_backend_result(
    request: RawVaspRenderRequest,
    semantic: StructureSemanticRecord,
    camera_manifest: Mapping[str, object],
    manifests: BackendManifestFiles,
    raw_panel_paths: Mapping[str, Path],
    *,
    runtime_manifest_refs: Sequence[Mapping[str, object]],
    started_at: str,
    limitations: Sequence[str] = (),
    runtime_interpreters: Mapping[str, Path] | None = None,
    runtime_source_files: Mapping[str, Sequence[Path]] | None = None,
) -> dict[str, object]:
    output = Path(request.output_directory)
    scene_manifest = _load_content_addressed_json(
        output,
        manifests.scene_manifest_file,
        manifests.scene_manifest_sha256,
        "scene",
    )
    _validate_scene_manifest(scene_manifest, semantic, request.profile)
    expected_atom_styles = _scene_expected_atom_styles(scene_manifest)
    runtime_audit_file, runtime_audit_sha = write_validated_runtime_audit(
        request,
        runtime_manifest_refs,
        scene_sha256=manifests.scene_manifest_sha256,
        camera_sha256=manifests.camera_manifest_sha256,
        render_config_sha256=manifests.render_config_sha256,
        load_manifest=lambda file_name, digest, label: _load_content_addressed_json(
            output, file_name, digest, label
        ),
        write_manifest=lambda prefix, payload: write_content_addressed_json(
            output, prefix, payload
        ),
        expected_interpreters=runtime_interpreters,
        source_files_by_process=runtime_source_files,
    )
    camera_by_id = {
        str(view["view_id"]): view
        for view in _mapping_sequence(camera_manifest.get("views"), "camera_views")
    }
    views: list[dict[str, object]] = []
    final_panel_paths: list[Path] = []
    for view_id in REQUIRED_VIEW_IDS:
        try:
            raw_panel = raw_panel_paths[view_id]
            camera_view = camera_by_id[view_id]
        except KeyError as exc:
            raise RenderIntegrityError(f"missing_view:{view_id}") from exc
        panel_path = output / f"{view_id}.png"
        renderer_artifact_sha256 = hashlib.sha256(raw_panel.read_bytes()).hexdigest()
        integrity = canonicalize_rgba_png(
            raw_panel,
            panel_path,
            expected_atom_styles=expected_atom_styles,
        )
        if __package__:
            from .structure_review_coverage import validate_projected_render_coverage
        else:
            from structure_review_coverage import (  # type: ignore[no-redef]
                validate_projected_render_coverage,
            )

        validate_projected_render_coverage(
            raw_panel,
            view=camera_view,
            target=camera_manifest["target"],
            semantic=semantic,
            profile=request.profile,
        )
        raw_panel.unlink(missing_ok=True)
        view_manifest = {
            "schema_version": "chem_compute_vasp.rendered_view_manifest.v1",
            "backend_id": request.profile.backend_id,
            "view_id": view_id,
            "camera_view_sha256": canonical_json_sha256(camera_view),
            "runtime_audit_manifest_sha256": runtime_audit_sha,
            "renderer_artifact_sha256": renderer_artifact_sha256,
            "artifact_file": panel_path.name,
            **integrity.to_dict(),
        }
        view_manifest_file, view_manifest_sha = write_content_addressed_json(
            output,
            f"view-{view_id}",
            view_manifest,
        )
        views.append(
            {
                "view_id": view_id,
                "artifact_file": panel_path.name,
                "view_manifest_file": view_manifest_file,
                "view_manifest_sha256": view_manifest_sha,
                "renderer_artifact_sha256": renderer_artifact_sha256,
                **integrity.to_dict(),
            }
        )
        final_panel_paths.append(panel_path)

    contact_path = output / "contact-sheet.png"
    contact_integrity = build_contact_sheet(
        final_panel_paths,
        contact_path,
        expected_atom_styles=expected_atom_styles,
    )
    contact_manifest = {
        "schema_version": "chem_compute_vasp.contact_sheet_manifest.v1",
        "layout": [["TOP", "SIDE-U"], ["SIDE-V", "OBLIQUE"]],
        "runtime_audit_manifest_sha256": runtime_audit_sha,
        "artifact_file": contact_path.name,
        **contact_integrity.to_dict(),
    }
    contact_manifest_file, contact_manifest_sha = write_content_addressed_json(
        output,
        "contact-sheet-manifest",
        contact_manifest,
    )
    result: dict[str, object] = {
        "schema_version": "chem_compute_vasp.render_backend_result.v1",
        "backend_id": request.profile.backend_id,
        "backend_version": request.profile.backend_version,
        "parser_path_id": request.profile.parser_path_id,
        "parser_version": request.profile.parser_version,
        "renderer_id": request.profile.renderer_id,
        "renderer_version": request.profile.renderer_version,
        "raw_input_sha256": request.raw_input_sha256,
        "source_manifest_file": manifests.source_manifest_file,
        "source_manifest_sha256": manifests.source_manifest_sha256,
        "semantic_file": manifests.semantic_file,
        "semantic_content_sha256": manifests.semantic_content_sha256,
        "render_config_file": manifests.render_config_file,
        "render_config_sha256": manifests.render_config_sha256,
        "camera_manifest_file": manifests.camera_manifest_file,
        "camera_manifest_sha256": manifests.camera_manifest_sha256,
        "scene_manifest_file": manifests.scene_manifest_file,
        "scene_manifest_sha256": manifests.scene_manifest_sha256,
        "runtime_audit_manifest_file": runtime_audit_file,
        "runtime_audit_manifest_sha256": runtime_audit_sha,
        "required_view_ids": list(REQUIRED_VIEW_IDS),
        "views": views,
        "contact_sheet": {
            "artifact_file": contact_path.name,
            "manifest_file": contact_manifest_file,
            "manifest_sha256": contact_manifest_sha,
            **contact_integrity.to_dict(),
        },
        "started_at": started_at,
        "completed_at": _utc_now(),
        "exit_status": "completed",
        "warnings": [],
        "limitations": list(limitations),
    }
    (output / "backend-result.json").write_bytes(canonical_json_bytes(result))
    return result


def load_backend_semantic(output_directory: Path) -> StructureSemanticRecord:
    result = _load_backend_result(output_directory)
    payload = _load_content_addressed_json(
        output_directory,
        _result_string(result, "semantic_file"),
        _result_string(result, "semantic_content_sha256"),
        "semantic",
    )
    return StructureSemanticRecord.from_dict(payload)


def validate_render_output(
    request: RawVaspRenderRequest,
    *,
    expected_runtime_interpreters: Mapping[str, Path] | None = None,
    expected_runtime_source_files: Mapping[str, Sequence[Path]] | None = None,
) -> Any:
    from chem_compute_core import DomainRef, RenderBackendReceipt, RenderedViewArtifact

    output = Path(request.output_directory)
    raw_snapshot = validate_raw_vasp_snapshot(output, request.raw_input_sha256)
    request_path = output / "backend-request.json"
    request_bytes = request_path.read_bytes()
    if request_bytes != canonical_json_bytes(request.to_dict()):
        raise RenderIntegrityError("backend_request_manifest_mismatch")

    result = _load_backend_result(output)
    profile = request.profile
    expected_identity = {
        "backend_id": profile.backend_id,
        "backend_version": profile.backend_version,
        "parser_path_id": profile.parser_path_id,
        "parser_version": profile.parser_version,
        "renderer_id": profile.renderer_id,
        "renderer_version": profile.renderer_version,
        "raw_input_sha256": request.raw_input_sha256,
        "exit_status": "completed",
    }
    for field, expected in expected_identity.items():
        if result.get(field) != expected:
            raise RenderIntegrityError(f"backend_result_identity_mismatch:{field}")
    if tuple(cast("Iterable[object]", result.get("required_view_ids", ()))) != REQUIRED_VIEW_IDS:
        raise RenderIntegrityError("backend_required_view_ids_mismatch")

    source_manifest = _load_content_addressed_json(
        output,
        _result_string(result, "source_manifest_file"),
        _result_string(result, "source_manifest_sha256"),
        "source-manifest",
    )
    expected_source = {
        "schema_version": "chem_compute_vasp.raw_source_manifest.v1",
        "raw_source_locator": request.raw_source_locator,
        "raw_input_sha256": request.raw_input_sha256,
    }
    if source_manifest != expected_source:
        raise RenderIntegrityError("source_manifest_mismatch")

    semantic_payload = _load_content_addressed_json(
        output,
        _result_string(result, "semantic_file"),
        _result_string(result, "semantic_content_sha256"),
        "semantic",
    )
    semantic = StructureSemanticRecord.from_dict(semantic_payload)
    if semantic.parser_path_id != profile.parser_path_id:
        raise RenderIntegrityError("semantic_parser_path_mismatch")
    if semantic.parser_version != profile.parser_version:
        raise RenderIntegrityError("semantic_parser_version_mismatch")
    if semantic.raw_input_sha256 != request.raw_input_sha256:
        raise RenderIntegrityError("semantic_raw_input_mismatch")

    render_config = _load_content_addressed_json(
        output,
        _result_string(result, "render_config_file"),
        _result_string(result, "render_config_sha256"),
        "render-config",
    )
    if render_config != profile.render_config():
        raise RenderIntegrityError("render_config_mismatch")

    camera_manifest = _load_content_addressed_json(
        output,
        _result_string(result, "camera_manifest_file"),
        _result_string(result, "camera_manifest_sha256"),
        "camera_manifest",
    )
    validate_camera_manifest(camera_manifest, semantic, profile)

    scene_manifest = _load_content_addressed_json(
        output,
        _result_string(result, "scene_manifest_file"),
        _result_string(result, "scene_manifest_sha256"),
        "scene",
    )
    _validate_scene_manifest(scene_manifest, semantic, profile)
    expected_atom_styles = _scene_expected_atom_styles(scene_manifest)
    runtime_audit_sha = _result_string(result, "runtime_audit_manifest_sha256")
    runtime_audit = _load_content_addressed_json(
        output,
        _result_string(result, "runtime_audit_manifest_file"),
        runtime_audit_sha,
        "runtime_audit",
    )
    validate_runtime_audit(
        request,
        runtime_audit,
        scene_sha256=_result_string(result, "scene_manifest_sha256"),
        camera_sha256=_result_string(result, "camera_manifest_sha256"),
        render_config_sha256=_result_string(result, "render_config_sha256"),
        load_manifest=lambda file_name, digest, label: _load_content_addressed_json(
            output, file_name, digest, label
        ),
        expected_interpreters=expected_runtime_interpreters,
        source_files_by_process=expected_runtime_source_files,
    )

    camera_by_id = {
        str(view["view_id"]): view
        for view in _mapping_sequence(camera_manifest.get("views"), "camera_views")
    }
    produced_views = []
    result_views = _mapping_sequence(result.get("views"), "result_views")
    if tuple(str(view.get("view_id")) for view in result_views) != REQUIRED_VIEW_IDS:
        raise RenderIntegrityError("produced_view_ids_mismatch")
    for view in result_views:
        view_id = _result_string(view, "view_id")
        artifact_file = _result_string(view, "artifact_file")
        if artifact_file != f"{view_id}.png":
            raise RenderIntegrityError(f"view_artifact_name_mismatch:{view_id}")
        renderer_artifact_sha256 = _result_string(view, "renderer_artifact_sha256")
        _require_render_sha256(renderer_artifact_sha256, "renderer_artifact_sha256")
        integrity = ImageIntegrity.from_dict(view)
        panel_path = _safe_output_file(output, artifact_file)
        validate_rgba_panel(
            panel_path,
            integrity,
            expected_atom_styles=expected_atom_styles,
        )
        if __package__:
            from .structure_review_coverage import validate_projected_render_coverage
        else:
            from structure_review_coverage import (  # type: ignore[no-redef]
                validate_projected_render_coverage,
            )

        validate_projected_render_coverage(
            panel_path,
            view=camera_by_id[view_id],
            target=camera_manifest["target"],
            semantic=semantic,
            profile=profile,
        )
        view_manifest_sha = _result_string(view, "view_manifest_sha256")
        view_manifest = _load_content_addressed_json(
            output,
            _result_string(view, "view_manifest_file"),
            view_manifest_sha,
            f"view-{view_id}",
        )
        expected_view_manifest = {
            "schema_version": "chem_compute_vasp.rendered_view_manifest.v1",
            "backend_id": profile.backend_id,
            "view_id": view_id,
            "camera_view_sha256": canonical_json_sha256(camera_by_id[view_id]),
            "runtime_audit_manifest_sha256": runtime_audit_sha,
            "renderer_artifact_sha256": renderer_artifact_sha256,
            "artifact_file": artifact_file,
            **integrity.to_dict(),
        }
        if view_manifest != expected_view_manifest:
            raise RenderIntegrityError(f"view_manifest_mismatch:{view_id}")
        produced_views.append(
            RenderedViewArtifact(
                view_id=view_id,
                artifact_ref=DomainRef(
                    ref_id=f"rendered-view.{view_manifest_sha}",
                    ref_type="rendered_view_manifest",
                ),
                artifact_sha256=integrity.artifact_sha256,
                canonical_png_sha256=integrity.canonical_png_sha256,
                pixel_sha256=integrity.pixel_sha256,
                width=integrity.width,
                height=integrity.height,
                color_mode=integrity.color_mode,
                non_background_fraction=integrity.non_background_fraction,
            )
        )

    _validate_contact_sheet(
        output,
        result.get("contact_sheet"),
        expected_atom_styles=expected_atom_styles,
        runtime_audit_sha256=runtime_audit_sha,
    )
    pymatgen_semantic = parse_pymatgen_vasp_semantic(
        raw_snapshot,
        expected_sha256=request.raw_input_sha256,
    )
    _compare_backend_to_pymatgen(semantic, pymatgen_semantic)

    return RenderBackendReceipt.issue(
        backend_id=profile.backend_id,
        backend_version=profile.backend_version,
        parser_path_id=profile.parser_path_id,
        parser_version=profile.parser_version,
        renderer_id=profile.renderer_id,
        renderer_version=profile.renderer_version,
        raw_input_sha256=request.raw_input_sha256,
        source_manifest_sha256=_result_string(result, "source_manifest_sha256"),
        semantic_sha256=pymatgen_semantic.core_semantic_sha256(),
        render_profile_ref=DomainRef(ref_id=profile.profile_id, ref_type="render_profile"),
        render_config_sha256=_result_string(result, "render_config_sha256"),
        camera_manifest_sha256=_result_string(result, "camera_manifest_sha256"),
        scene_manifest_sha256=_result_string(result, "scene_manifest_sha256"),
        required_view_ids=REQUIRED_VIEW_IDS,
        produced_views=tuple(produced_views),
        started_at=_parse_utc(_result_string(result, "started_at")),
        completed_at=_parse_utc(_result_string(result, "completed_at")),
        exit_status="completed",
        warnings=tuple(_string_sequence(result.get("warnings"), "warnings")),
        limitations=tuple(_string_sequence(result.get("limitations"), "limitations")),
    )


def _load_backend_result(output_directory: Path) -> dict[str, object]:
    result_path = output_directory / "backend-result.json"
    if not result_path.is_file():
        raise RenderIntegrityError("backend_result_missing")
    data = result_path.read_bytes()
    try:
        payload = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RenderIntegrityError("backend_result_invalid_json") from exc
    if not isinstance(payload, dict):
        raise RenderIntegrityError("backend_result_must_be_mapping")
    if data != canonical_json_bytes(payload):
        raise RenderIntegrityError("backend_result_not_canonical_json")
    return payload


def _load_content_addressed_json(
    output_directory: Path,
    file_name: str,
    expected_sha256: str,
    label: str,
) -> dict[str, object]:
    _require_render_sha256(expected_sha256, f"{label}_sha256")
    path = _safe_output_file(output_directory, file_name)
    if not path.is_file():
        raise RenderIntegrityError(f"{label}_missing")
    data = path.read_bytes()
    actual_sha256 = hashlib.sha256(data).hexdigest()
    if actual_sha256 != expected_sha256:
        raise RenderIntegrityError(f"{label}_sha256_mismatch")
    if f".{expected_sha256}.json" not in file_name:
        raise RenderIntegrityError(f"{label}_content_address_name_mismatch")
    try:
        payload = json.loads(data)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RenderIntegrityError(f"{label}_invalid_json") from exc
    if not isinstance(payload, dict):
        raise RenderIntegrityError(f"{label}_must_be_mapping")
    if data != canonical_json_bytes(payload):
        raise RenderIntegrityError(f"{label}_not_canonical_json")
    return payload


def _safe_output_file(output_directory: Path, file_name: str) -> Path:
    if Path(file_name).name != file_name or file_name in {"", ".", ".."}:
        raise RenderIntegrityError("output_file_name_unsafe")
    path = (output_directory / file_name).resolve()
    if path.parent != output_directory.resolve():
        raise RenderIntegrityError("output_file_outside_directory")
    return path


def _validate_scene_manifest(
    scene: Mapping[str, object],
    semantic: StructureSemanticRecord,
    profile: RenderBackendProfile,
) -> None:
    if scene.get("raw_input_sha256") != semantic.raw_input_sha256:
        raise RenderIntegrityError("scene_raw_input_mismatch")
    if scene.get("created_from_parser_path_id") != semantic.parser_path_id:
        raise RenderIntegrityError("scene_parser_path_mismatch")
    if scene.get("cell_color_rgba") != list(profile.cell_color_rgba):
        raise RenderIntegrityError("scene_cell_color_mismatch")
    if scene.get("cell_line_width") != profile.cell_line_width:
        raise RenderIntegrityError("scene_cell_line_width_mismatch")
    if scene.get("chain_id") == "A":
        if scene.get("schema_version") != "chem_compute_vasp.ovito_native_scene.v1":
            raise RenderIntegrityError("ovito_scene_schema_mismatch")
        if scene.get("render_input") != "ovito.pipeline.native":
            raise RenderIntegrityError("ovito_scene_not_native")
        if scene.get("atom_count") != semantic.atom_count:
            raise RenderIntegrityError("ovito_scene_atom_count_mismatch")
        if scene.get("species") != list(semantic.species):
            raise RenderIntegrityError("ovito_scene_species_mismatch")
        if scene.get("cell_edge_count") != 12:
            raise RenderIntegrityError("scene_missing_cell")
        expected_styles = [
            {"species": symbol, **species_style(symbol, profile)}
            for symbol in dict.fromkeys(semantic.species)
        ]
        if scene.get("atom_styles") != expected_styles:
            raise RenderIntegrityError("ovito_scene_style_mismatch")
        return
    if scene.get("chain_id") != "B":
        raise RenderIntegrityError("scene_chain_id_mismatch")
    if scene.get("schema_version") != "chem_compute_vasp.b_chain_scene.v1":
        raise RenderIntegrityError("b_scene_schema_mismatch")
    atoms = _mapping_sequence(scene.get("atoms"), "scene_atoms")
    if len(atoms) != semantic.atom_count:
        raise RenderIntegrityError("b_scene_atom_count_mismatch")
    expected_positions = _semantic_cartesian_positions(semantic)
    for index, (atom, species, position) in enumerate(
        zip(atoms, semantic.species, expected_positions, strict=True)
    ):
        expected_atom = {
            "index": index,
            "species": species,
            "position_angstrom": [_clean_manifest_float(value) for value in position],
            **species_style(species, profile),
        }
        if dict(atom) != expected_atom:
            raise RenderIntegrityError(f"b_scene_atom_mismatch:{index}")
    edges = _mapping_sequence(scene.get("cell_edges"), "scene_cell_edges")
    if len(edges) != 12:
        raise RenderIntegrityError("scene_missing_cell")


def _scene_expected_atom_styles(
    scene: Mapping[str, object],
) -> tuple[Mapping[str, object], ...]:
    field = "atom_styles" if scene.get("chain_id") == "A" else "atoms"
    styles: dict[str, Mapping[str, object]] = {}
    for item in _mapping_sequence(scene.get(field), f"scene_{field}"):
        species = _result_string(item, "species")
        candidate = {
            "species": species,
            "color_rgba": item.get("color_rgba"),
        }
        previous = styles.get(species)
        if previous is not None and previous != candidate:
            raise RenderIntegrityError(f"scene_atom_style_conflict:{species}")
        styles[species] = candidate
    if not styles:
        raise RenderIntegrityError("scene_atom_styles_empty")
    return tuple(styles.values())


def _validate_contact_sheet(
    output: Path,
    payload: object,
    *,
    expected_atom_styles: Sequence[Mapping[str, object]],
    runtime_audit_sha256: str,
) -> None:
    if not isinstance(payload, Mapping):
        raise RenderIntegrityError("contact_sheet_manifest_invalid")
    artifact_file = _result_string(payload, "artifact_file")
    if artifact_file != "contact-sheet.png":
        raise RenderIntegrityError("contact_sheet_name_mismatch")
    artifact_path = _safe_output_file(output, artifact_file)
    if not artifact_path.is_file():
        raise RenderIntegrityError("contact_sheet_missing")
    expected = ImageIntegrity.from_dict(payload)
    actual = _inspect_rgba_image(
        artifact_path,
        expected_size=(2048, 2048),
        require_gate=True,
        expected_atom_styles=expected_atom_styles,
    )
    for field in (
        "artifact_sha256",
        "canonical_png_sha256",
        "pixel_sha256",
        "width",
        "height",
        "color_mode",
        "non_background_pixels",
        "cell_line_pixels",
    ):
        if getattr(actual, field) != getattr(expected, field):
            raise RenderIntegrityError(f"contact_sheet_{field}_mismatch")
    manifest = _load_content_addressed_json(
        output,
        _result_string(payload, "manifest_file"),
        _result_string(payload, "manifest_sha256"),
        "contact-sheet-manifest",
    )
    expected_manifest = {
        "schema_version": "chem_compute_vasp.contact_sheet_manifest.v1",
        "layout": [["TOP", "SIDE-U"], ["SIDE-V", "OBLIQUE"]],
        "runtime_audit_manifest_sha256": runtime_audit_sha256,
        "artifact_file": artifact_file,
        **expected.to_dict(),
    }
    if manifest != expected_manifest:
        raise RenderIntegrityError("contact_sheet_manifest_mismatch")


def _compare_backend_to_pymatgen(
    backend: StructureSemanticRecord,
    pymatgen: StructureSemanticRecord,
) -> None:
    if (backend.atom_count, backend.species, backend.pbc) != (
        pymatgen.atom_count,
        pymatgen.species,
        pymatgen.pbc,
    ):
        raise RenderIntegrityError("backend_pymatgen_atom_identity_mismatch")
    lattice_delta = _lattice_delta(backend, pymatgen)
    if lattice_delta > 1e-8:
        raise RenderIntegrityError("backend_pymatgen_lattice_delta_exceeded")
    mic_delta = _mic_cartesian_delta(backend, pymatgen)
    if mic_delta > 1e-7:
        raise RenderIntegrityError("backend_pymatgen_mic_delta_exceeded")
    volume_delta = _relative_volume_delta(backend, pymatgen)
    if volume_delta > 1e-10:
        raise RenderIntegrityError("backend_pymatgen_volume_delta_exceeded")
    if (
        backend.parser_path_id == "ase.vasp.raw"
        and backend.selective_dynamics_fixed != pymatgen.selective_dynamics_fixed
    ):
        raise RenderIntegrityError("backend_pymatgen_selective_dynamics_mismatch")


def _semantic_cartesian_positions(
    semantic: StructureSemanticRecord,
) -> tuple[tuple[float, float, float], ...]:
    lattice = semantic.lattice_angstrom
    return tuple(
        _unchecked_triple(
            float(sum(fractional[row] * lattice[row][column] for row in range(3)))
            for column in range(3)
        )
        for fractional in semantic.wrapped_fractional_coordinates
    )


def _mapping_sequence(value: object, field: str) -> tuple[Mapping[str, object], ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise RenderIntegrityError(f"{field}_must_be_sequence")
    result = []
    for item in value:
        if not isinstance(item, Mapping):
            raise RenderIntegrityError(f"{field}_item_must_be_mapping")
        result.append(item)
    return tuple(result)


def _string_sequence(value: object, field: str) -> tuple[str, ...]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise RenderIntegrityError(f"{field}_must_be_sequence")
    result = tuple(str(item) for item in value)
    if any(not item for item in result):
        raise RenderIntegrityError(f"{field}_item_empty")
    return result


def _result_string(payload: Mapping[str, object], field: str) -> str:
    value = payload.get(field)
    if not isinstance(value, str) or not value:
        raise RenderIntegrityError(f"backend_result_field_invalid:{field}")
    return value


def _require_render_sha256(value: str, field: str) -> None:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise RenderIntegrityError(f"{field}_must_be_sha256")


def _parse_utc(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RenderIntegrityError("backend_timestamp_invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() != UTC.utcoffset(parsed):
        raise RenderIntegrityError("backend_timestamp_not_utc")
    return parsed


def _utc_now() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def _clean_manifest_float(value: float) -> float:
    rounded = round(float(value), 12)
    return 0.0 if rounded == 0.0 else rounded


def _validated_raw_vasp(raw_path: Path, expected_sha256: str) -> bytes:
    _require_sha256(expected_sha256, "raw_input_sha256")
    raw_bytes = raw_path.read_bytes()
    if hashlib.sha256(raw_bytes).hexdigest() != expected_sha256:
        raise SemanticComparisonError("raw_input_sha256_mismatch")
    lines = raw_bytes.splitlines()
    if len(lines) < 8:
        raise SemanticComparisonError("raw_vasp_too_short")
    species_line = lines[5].decode("ascii", errors="ignore").split()
    if not species_line or _is_integer(species_line[0]):
        raise SemanticComparisonError("vasp4_species_evidence_required")
    return raw_bytes


def _has_selective_dynamics(raw_bytes: bytes) -> bool:
    lines = raw_bytes.decode("utf-8").splitlines()
    return len(lines) > 7 and lines[7].strip().lower().startswith("s")


def _is_integer(value: str) -> bool:
    try:
        int(value)
    except ValueError:
        return False
    return True


def _unchecked_triple(values: Iterable[_T]) -> tuple[_T, _T, _T]:
    # Shape is validated by StructureSemanticRecord.__post_init__, which must still see
    # wrong-length input to raise its specific semantic error.
    return cast("tuple[_T, _T, _T]", tuple(values))


def _coerce_int(value: object) -> int:
    # Malformed values still raise TypeError/ValueError at runtime for the caller to map.
    return int(cast("str | SupportsInt | SupportsIndex", value))


def _coerce_float(value: object) -> float:
    return float(cast("str | SupportsFloat | SupportsIndex", value))


def _dequantized_vector(vector: tuple[int, int, int]) -> tuple[float, float, float]:
    return (vector[0] / 10**10, vector[1] / 10**10, vector[2] / 10**10)


def _quantized(value: float, *, wrap: bool) -> int:
    if not math.isfinite(float(value)):
        raise SemanticComparisonError("semantic_value_not_finite")
    decimal_value = Decimal(str(float(value)))
    if wrap:
        decimal_value %= Decimal(1)
        if decimal_value < 0:
            decimal_value += Decimal(1)
    quantized = int((decimal_value * _QUANTIZATION).to_integral_value(rounding=ROUND_HALF_EVEN))
    return quantized % int(_QUANTIZATION) if wrap else quantized


def _lattice_delta(first: StructureSemanticRecord, second: StructureSemanticRecord) -> float:
    return max(
        abs(a - b) / 10**10
        for first_vector, second_vector in zip(
            first.lattice_q1e10,
            second.lattice_q1e10,
            strict=True,
        )
        for a, b in zip(first_vector, second_vector, strict=True)
    )


def _mic_cartesian_delta(first: StructureSemanticRecord, second: StructureSemanticRecord) -> float:
    lattice = first.lattice_angstrom
    maximum = 0.0
    for first_coordinate, second_coordinate in zip(
        first.wrapped_fractional_coordinates,
        second.wrapped_fractional_coordinates,
        strict=True,
    ):
        fractional_delta = []
        for axis, (first_value, second_value) in enumerate(
            zip(first_coordinate, second_coordinate, strict=True)
        ):
            delta = first_value - second_value
            if first.pbc[axis]:
                delta -= round(delta)
            fractional_delta.append(delta)
        cartesian = tuple(
            sum(fractional_delta[row] * lattice[row][column] for row in range(3))
            for column in range(3)
        )
        maximum = max(maximum, math.sqrt(sum(value * value for value in cartesian)))
    return maximum


def _relative_volume_delta(
    first: StructureSemanticRecord, second: StructureSemanticRecord
) -> float:
    denominator = max(first.volume_angstrom3, second.volume_angstrom3)
    if denominator <= 0.0:
        raise SemanticComparisonError("nonpositive_lattice_volume")
    return abs(first.volume_angstrom3 - second.volume_angstrom3) / denominator


def _determinant(matrix: Sequence[Sequence[float]]) -> float:
    a, b, c = matrix
    return (
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )


def _canonical_png_bytes(image: Image.Image) -> bytes:
    buffer = io.BytesIO()
    image.save(
        buffer,
        format="PNG",
        compress_level=9,
        optimize=False,
        pnginfo=None,
        icc_profile=None,
        exif=b"",
    )
    return buffer.getvalue()


def _require_sha256(value: str, field: str) -> None:
    if len(value) != 64 or any(character not in "0123456789abcdef" for character in value):
        raise SemanticComparisonError(f"{field}_must_be_sha256")


def _semantic_string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise SemanticComparisonError(f"{field}_must_be_nonempty_string")
    return value


def _semantic_sequence(value: object, field: str) -> Sequence[object]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise SemanticComparisonError(f"{field}_must_be_sequence")
    return value


def _semantic_bool(value: object, field: str) -> bool:
    if not isinstance(value, bool):
        raise SemanticComparisonError(f"{field}_must_be_boolean")
    return value


def _integer_matrix(value: object, field: str) -> tuple[tuple[int, int, int], ...]:
    rows: list[tuple[int, int, int]] = []
    for row in _semantic_sequence(value, field):
        values = tuple(_semantic_sequence(row, field))
        integers = [item for item in values if isinstance(item, int) and not isinstance(item, bool)]
        if len(values) != 3 or len(integers) != 3:
            raise SemanticComparisonError(f"{field}_must_be_integer_matrix")
        rows.append((integers[0], integers[1], integers[2]))
    return tuple(rows)


def _boolean_matrix(value: object, field: str) -> tuple[tuple[bool, bool, bool], ...]:
    rows: list[tuple[bool, bool, bool]] = []
    for row in _semantic_sequence(value, field):
        values = tuple(_semantic_sequence(row, field))
        booleans = [item for item in values if isinstance(item, bool)]
        if len(values) != 3 or len(booleans) != 3:
            raise SemanticComparisonError(f"{field}_must_be_boolean_matrix")
        rows.append((booleans[0], booleans[1], booleans[2]))
    return tuple(rows)


__all__ = [
    "BackendManifestFiles",
    "ImageIntegrity",
    "SemanticComparison",
    "SemanticComparisonError",
    "StructureSemanticRecord",
    "build_contact_sheet",
    "canonicalize_rgba_png",
    "compare_three_parser_semantics",
    "finalize_backend_result",
    "inspect_rgba_panel",
    "load_backend_semantic",
    "parse_ase_vasp_semantic",
    "parse_pymatgen_vasp_semantic",
    "validate_raw_vasp_source",
    "validate_render_output",
    "validate_rgba_panel",
    "write_backend_manifests",
]
