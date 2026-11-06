from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, cast

REQUIRED_VIEW_IDS = ("TOP", "SIDE-U", "SIDE-V", "OBLIQUE")
DEPTH_CLIPPING_MARGIN_FRACTION = 0.08
_PROFILE_FIELDS = {
    "backend_id",
    "backend_version",
    "profile_id",
    "profile_version",
    "parser_path_id",
    "parser_version",
    "renderer_id",
    "renderer_version",
    "image_width",
    "image_height",
    "color_mode",
    "background_rgba",
    "projection",
    "crop",
    "framing_padding_fraction",
    "depth_clipping_margin_fraction",
    "atom_radius_angstrom",
    "cell_color_rgba",
    "cell_line_width",
    "required_view_ids",
    "system_kind",
    "surface_normal",
}
_REQUEST_FIELDS = {
    "raw_source_locator",
    "raw_input_sha256",
    "profile",
    "output_directory",
}
_SHA256_HEX_LENGTH = 64
_SUPPORTED_SYSTEM_KINDS = {"adsorption", "defect", "generic", "neb", "slab"}
_SYSTEM_KIND_ALIASES = {"bulk": "generic"}
_GENERIC_SYSTEM_KINDS = {"defect", "generic"}
_SLAB_SYSTEM_KINDS = {"adsorption", "slab"}


class RenderIntegrityError(ValueError):
    """Raised when a render request, manifest, or image fails closed."""


class RenderBackendFailure(RuntimeError):
    """Raised when a render backend process cannot produce validated output."""


def _canonical_system_kind(value: str) -> str:
    canonical = _SYSTEM_KIND_ALIASES.get(value, value)
    if canonical not in _SUPPORTED_SYSTEM_KINDS:
        raise RenderIntegrityError(f"unsupported_system_kind:{value}")
    return canonical


def canonical_json_bytes(value: object) -> bytes:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")


def canonical_json_sha256(value: object) -> str:
    return hashlib.sha256(canonical_json_bytes(value)).hexdigest()


def raw_vasp_source_manifest(
    raw_source_locator: str,
    raw_input_sha256: str,
) -> dict[str, object]:
    _validate_sha256(raw_input_sha256, "raw_input_sha256")
    if not Path(raw_source_locator).is_absolute():
        raise RenderIntegrityError("raw_source_locator_must_be_absolute")
    return {
        "schema_version": "chem_compute_vasp.raw_source_manifest.v1",
        "raw_source_locator": raw_source_locator,
        "raw_input_sha256": raw_input_sha256,
    }


def raw_vasp_source_manifest_sha256(
    raw_source_locator: str,
    raw_input_sha256: str,
) -> str:
    return canonical_json_sha256(raw_vasp_source_manifest(raw_source_locator, raw_input_sha256))


def write_content_addressed_json(
    output_directory: Path,
    prefix: str,
    payload: Mapping[str, object],
) -> tuple[str, str]:
    data = canonical_json_bytes(payload)
    digest = hashlib.sha256(data).hexdigest()
    file_name = f"{prefix}.{digest}.json"
    (output_directory / file_name).write_bytes(data)
    return file_name, digest


def raw_snapshot_path(output_directory: Path, raw_input_sha256: str) -> Path:
    _validate_sha256(raw_input_sha256, "raw_input_sha256")
    return output_directory / f"raw-input.{raw_input_sha256}.vasp"


def snapshot_raw_vasp_source(
    raw_path: Path,
    *,
    expected_sha256: str,
    output_directory: Path,
) -> Path:
    _validate_sha256(expected_sha256, "raw_input_sha256")
    raw_bytes = raw_path.read_bytes()
    if hashlib.sha256(raw_bytes).hexdigest() != expected_sha256:
        raise RenderIntegrityError("raw_input_sha256_mismatch")
    snapshot = raw_snapshot_path(output_directory, expected_sha256)
    if snapshot.exists() and snapshot.read_bytes() != raw_bytes:
        raise RenderIntegrityError("raw_snapshot_collision")
    snapshot.write_bytes(raw_bytes)
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != expected_sha256:
        raise RenderIntegrityError("raw_snapshot_sha256_mismatch")
    return snapshot


def validate_raw_vasp_snapshot(output_directory: Path, expected_sha256: str) -> Path:
    snapshot = raw_snapshot_path(output_directory, expected_sha256)
    if not snapshot.is_file():
        raise RenderIntegrityError("raw_snapshot_missing")
    if hashlib.sha256(snapshot.read_bytes()).hexdigest() != expected_sha256:
        raise RenderIntegrityError("raw_snapshot_sha256_mismatch")
    return snapshot


@dataclass(frozen=True, slots=True)
class RenderBackendProfile:
    backend_id: str
    backend_version: str
    profile_id: str
    profile_version: str
    parser_path_id: str
    parser_version: str
    renderer_id: str
    renderer_version: str
    image_width: int = 1024
    image_height: int = 1024
    color_mode: str = "RGBA"
    background_rgba: tuple[int, int, int, int] = (255, 255, 255, 255)
    projection: str = "orthographic"
    crop: bool = False
    framing_padding_fraction: float = 0.12
    atom_radius_angstrom: float = 0.45
    cell_color_rgba: tuple[int, int, int, int] = (32, 32, 32, 255)
    cell_line_width: int = 3
    required_view_ids: tuple[str, ...] = REQUIRED_VIEW_IDS
    system_kind: str = "slab"
    surface_normal: tuple[float, float, float] | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "system_kind", _canonical_system_kind(self.system_kind))
        if (self.image_width, self.image_height) != (1024, 1024):
            raise RenderIntegrityError("panel_size_must_be_1024")
        if self.color_mode != "RGBA":
            raise RenderIntegrityError("color_mode_must_be_rgba")
        if self.background_rgba != (255, 255, 255, 255):
            raise RenderIntegrityError("background_must_be_white")
        if self.projection != "orthographic":
            raise RenderIntegrityError("projection_must_be_orthographic")
        if self.crop:
            raise RenderIntegrityError("crop_must_be_false")
        if self.framing_padding_fraction != 0.12:
            raise RenderIntegrityError("framing_padding_must_be_12_percent")
        if self.required_view_ids != REQUIRED_VIEW_IDS:
            raise RenderIntegrityError("required_view_ids_mismatch")
        if self.surface_normal is not None:
            _normalize(self.surface_normal)
        for value in (
            self.backend_id,
            self.backend_version,
            self.profile_id,
            self.profile_version,
            self.parser_path_id,
            self.parser_version,
            self.renderer_id,
            self.renderer_version,
        ):
            if not value:
                raise RenderIntegrityError("profile_identity_field_empty")

    def for_system_kind(
        self,
        system_kind: str,
        *,
        surface_normal: Sequence[float] | None = None,
    ) -> RenderBackendProfile:
        normal = None if surface_normal is None else _vec3(float(value) for value in surface_normal)
        return replace(self, system_kind=system_kind, surface_normal=normal)

    def to_dict(self) -> dict[str, object]:
        return {
            "backend_id": self.backend_id,
            "backend_version": self.backend_version,
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "parser_path_id": self.parser_path_id,
            "parser_version": self.parser_version,
            "renderer_id": self.renderer_id,
            "renderer_version": self.renderer_version,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "color_mode": self.color_mode,
            "background_rgba": list(self.background_rgba),
            "projection": self.projection,
            "crop": self.crop,
            "framing_padding_fraction": self.framing_padding_fraction,
            "depth_clipping_margin_fraction": DEPTH_CLIPPING_MARGIN_FRACTION,
            "atom_radius_angstrom": self.atom_radius_angstrom,
            "cell_color_rgba": list(self.cell_color_rgba),
            "cell_line_width": self.cell_line_width,
            "required_view_ids": list(self.required_view_ids),
            "system_kind": self.system_kind,
            "surface_normal": None if self.surface_normal is None else list(self.surface_normal),
        }

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> RenderBackendProfile:
        if set(payload) != _PROFILE_FIELDS:
            raise RenderIntegrityError("profile_fields_mismatch")
        if (
            _float(
                payload["depth_clipping_margin_fraction"],
                "depth_clipping_margin_fraction",
            )
            != DEPTH_CLIPPING_MARGIN_FRACTION
        ):
            raise RenderIntegrityError("depth_clipping_margin_fraction_mismatch")
        surface_normal = payload["surface_normal"]
        return cls(
            backend_id=_string(payload["backend_id"], "backend_id"),
            backend_version=_string(payload["backend_version"], "backend_version"),
            profile_id=_string(payload["profile_id"], "profile_id"),
            profile_version=_string(payload["profile_version"], "profile_version"),
            parser_path_id=_string(payload["parser_path_id"], "parser_path_id"),
            parser_version=_string(payload["parser_version"], "parser_version"),
            renderer_id=_string(payload["renderer_id"], "renderer_id"),
            renderer_version=_string(payload["renderer_version"], "renderer_version"),
            image_width=_integer(payload["image_width"], "image_width"),
            image_height=_integer(payload["image_height"], "image_height"),
            color_mode=_string(payload["color_mode"], "color_mode"),
            background_rgba=_rgba(payload["background_rgba"], "background_rgba"),
            projection=_string(payload["projection"], "projection"),
            crop=_boolean(payload["crop"], "crop"),
            framing_padding_fraction=_float(
                payload["framing_padding_fraction"],
                "framing_padding_fraction",
            ),
            atom_radius_angstrom=_float(
                payload["atom_radius_angstrom"],
                "atom_radius_angstrom",
            ),
            cell_color_rgba=_rgba(payload["cell_color_rgba"], "cell_color_rgba"),
            cell_line_width=_integer(payload["cell_line_width"], "cell_line_width"),
            required_view_ids=tuple(
                _string(value, "required_view_id")
                for value in _sequence(payload["required_view_ids"], "required_view_ids")
            ),
            system_kind=_string(payload["system_kind"], "system_kind"),
            surface_normal=(
                None if surface_normal is None else _vector(surface_normal, "surface_normal")
            ),
        )

    def render_config(self) -> dict[str, object]:
        return {
            "schema_version": "chem_compute_vasp.render_config.v1",
            "profile_id": self.profile_id,
            "profile_version": self.profile_version,
            "backend_id": self.backend_id,
            "image_width": self.image_width,
            "image_height": self.image_height,
            "color_mode": self.color_mode,
            "background_rgba": list(self.background_rgba),
            "projection": self.projection,
            "crop": self.crop,
            "framing_padding_fraction": self.framing_padding_fraction,
            "atom_radius_angstrom": self.atom_radius_angstrom,
            "cell_color_rgba": list(self.cell_color_rgba),
            "cell_line_width": self.cell_line_width,
            "required_view_ids": list(self.required_view_ids),
            "shadows": False,
            "depth_of_field": False,
            "random_sampling": False,
            "color_space": "sRGB",
        }


@dataclass(frozen=True, slots=True)
class RawVaspRenderRequest:
    raw_source_locator: str
    raw_input_sha256: str
    profile: RenderBackendProfile
    output_directory: str

    def __post_init__(self) -> None:
        _validate_sha256(self.raw_input_sha256, "raw_input_sha256")
        if not Path(self.raw_source_locator).is_absolute():
            raise RenderIntegrityError("raw_source_locator_must_be_absolute")
        if not Path(self.output_directory).is_absolute():
            raise RenderIntegrityError("output_directory_must_be_absolute")

    @classmethod
    def create(
        cls,
        *,
        raw_source: Path,
        output_directory: Path,
        profile: RenderBackendProfile,
    ) -> RawVaspRenderRequest:
        raw_path = raw_source.resolve()
        if not raw_path.is_file():
            raise RenderIntegrityError(f"raw_source_missing:{raw_path}")
        return cls(
            raw_source_locator=str(raw_path),
            raw_input_sha256=hashlib.sha256(raw_path.read_bytes()).hexdigest(),
            profile=profile,
            output_directory=str(output_directory.resolve()),
        )

    @classmethod
    def from_dict(cls, payload: Mapping[str, object]) -> RawVaspRenderRequest:
        if set(payload) != _REQUEST_FIELDS:
            raise RenderIntegrityError("request_fields_mismatch")
        profile_payload = payload["profile"]
        if not isinstance(profile_payload, Mapping):
            raise RenderIntegrityError("profile_must_be_mapping")
        return cls(
            raw_source_locator=_string(payload["raw_source_locator"], "raw_source_locator"),
            raw_input_sha256=_string(payload["raw_input_sha256"], "raw_input_sha256"),
            profile=RenderBackendProfile.from_dict(profile_payload),
            output_directory=_string(payload["output_directory"], "output_directory"),
        )

    def to_dict(self) -> dict[str, object]:
        return {
            "raw_source_locator": self.raw_source_locator,
            "raw_input_sha256": self.raw_input_sha256,
            "profile": self.profile.to_dict(),
            "output_directory": self.output_directory,
        }

    def validate_raw_source(self) -> Path:
        raw_path = Path(self.raw_source_locator)
        if not raw_path.is_file():
            raise RenderIntegrityError("raw_source_missing")
        actual = hashlib.sha256(raw_path.read_bytes()).hexdigest()
        if actual != self.raw_input_sha256:
            raise RenderIntegrityError("raw_input_sha256_mismatch")
        return raw_path


OVITO_RENDER_PROFILE = RenderBackendProfile(
    backend_id="ovito-tachyon",
    backend_version="1.0.0",
    profile_id="vasp.structure-review.ovito-tachyon.v1",
    profile_version="1",
    parser_path_id="ovito.vasp.raw",
    parser_version="3.15.5",
    renderer_id="ovito.tachyon",
    renderer_version="3.15.5",
)

OVITO_INTEL_MAC_RENDER_PROFILE = replace(
    OVITO_RENDER_PROFILE,
    profile_id="vasp.structure-review.ovito-tachyon.intel-mac.v1",
    parser_version="3.11.3",
    renderer_version="3.11.3",
)

PYVISTA_RENDER_PROFILE = RenderBackendProfile(
    backend_id="ase-pyvista-vtk",
    backend_version="1.0.0",
    profile_id="vasp.structure-review.ase-pyvista-vtk.v1",
    profile_version="1",
    parser_path_id="ase.vasp.raw",
    parser_version="3.29.0",
    renderer_id="pyvista.vtk.offscreen",
    renderer_version="pyvista-0.48.4+vtk-9.6.2",
)


def species_style(symbol: str, profile: RenderBackendProfile) -> dict[str, object]:
    digest = hashlib.sha256(symbol.encode("ascii", errors="strict")).digest()
    red, green, blue = (48 + (value % 160) for value in digest[:3])
    color = (red, green, blue, 255)
    if color[:3] == profile.cell_color_rgba[:3]:
        color = (64, 128, 192, 255)
    return {"color_rgba": list(color), "radius_angstrom": profile.atom_radius_angstrom}


def build_camera_manifest(semantic: Any, profile: RenderBackendProfile) -> dict[str, object]:
    lattice = tuple(
        _vec3(float(value) / 10**10 for value in vector) for vector in semantic.lattice_q1e10
    )
    fractional = tuple(
        tuple(float(value) / 10**10 for value in vector)
        for vector in semantic.wrapped_fractional_q1e10
    )
    positions = tuple(_fractional_to_cartesian(vector, lattice) for vector in fractional)
    target = tuple(sum(lattice[row][column] for row in range(3)) / 2.0 for column in range(3))
    cell_corners = _cell_corners(lattice)
    atom_radius = profile.atom_radius_angstrom

    if profile.system_kind in _SLAB_SYSTEM_KINDS:
        basis, directions = _slab_view_vectors(lattice, profile.surface_normal)
    elif profile.system_kind == "neb":
        basis, directions = _neb_view_vectors(lattice)
    else:
        basis, directions = _generic_view_vectors(lattice)

    scene_radius = max(
        (_norm(_subtract(point, target)) for point in (*cell_corners, *positions)),
        default=1.0,
    )
    camera_distance = max(10.0, scene_radius * 4.0)
    views: list[dict[str, object]] = []
    for view_id in REQUIRED_VIEW_IDS:
        look_direction, up_hint = directions[view_id]
        look = _normalize(look_direction)
        up = _projected_up(up_hint, look)
        right = _normalize(_cross(look, up))
        projected_up = _normalize(_cross(right, look))
        camera_position = _subtract(target, _scale(look, camera_distance))
        cell_xy = tuple(
            _project_point(point, target, right, projected_up) for point in cell_corners
        )
        atom_xy = tuple(_project_point(point, target, right, projected_up) for point in positions)
        extent = max(
            [abs(value) for point in cell_xy for value in point]
            + [abs(value) + atom_radius for point in atom_xy for value in point]
            + [1e-6]
        )
        parallel_scale = extent * (1.0 + profile.framing_padding_fraction)
        cell_bounds = _ndc_bounds(cell_xy, parallel_scale, radius=0.0)
        atom_bounds = _ndc_bounds(atom_xy, parallel_scale, radius=atom_radius)
        cell_depth_bounds = _view_depth_bounds(
            cell_corners,
            camera_position,
            look,
            radius=0.0,
        )
        atom_depth_bounds = _view_depth_bounds(
            positions,
            camera_position,
            look,
            radius=atom_radius,
        )
        scene_depth_bounds = (
            min(cell_depth_bounds[0], atom_depth_bounds[0]),
            max(cell_depth_bounds[1], atom_depth_bounds[1]),
        )
        depth_span = scene_depth_bounds[1] - scene_depth_bounds[0]
        clipping_margin = depth_span * DEPTH_CLIPPING_MARGIN_FRACTION
        clipping_range = (
            scene_depth_bounds[0] - clipping_margin,
            scene_depth_bounds[1] + clipping_margin,
        )
        views.append(
            {
                "view_id": view_id,
                "look_direction": _clean_vector(look),
                "up": _clean_vector(projected_up),
                "camera_position": _clean_vector(camera_position),
                "parallel_scale": _clean_float(parallel_scale),
                "cell_ndc_bounds": list(cell_bounds),
                "atom_sphere_ndc_bounds": list(atom_bounds),
                "cell_view_depth_bounds": list(_clean_vector2(cell_depth_bounds)),
                "atom_sphere_view_depth_bounds": list(_clean_vector2(atom_depth_bounds)),
                "scene_view_depth_bounds": list(_clean_vector2(scene_depth_bounds)),
                "clipping_range": list(_clean_vector2(clipping_range)),
            }
        )

    manifest = {
        "schema_version": "chem_compute_vasp.camera_manifest.v2",
        "backend_id": profile.backend_id,
        "profile_id": profile.profile_id,
        "profile_version": profile.profile_version,
        "system_kind": profile.system_kind,
        "projection": profile.projection,
        "crop": profile.crop,
        "framing_padding_fraction": profile.framing_padding_fraction,
        "target": _clean_vector(target),
        "basis": basis,
        "views": views,
    }
    _validate_projected_bounds(manifest)
    _validate_depth_clipping(manifest)
    return manifest


def validate_camera_manifest(
    manifest: Mapping[str, object],
    semantic: Any,
    profile: RenderBackendProfile,
) -> None:
    _validate_projected_bounds(manifest)
    _validate_depth_clipping(manifest)
    expected = build_camera_manifest(semantic, profile)
    if canonical_json_bytes(manifest) != canonical_json_bytes(expected):
        raise RenderIntegrityError("camera_manifest_mismatch")


def _slab_view_vectors(
    lattice: tuple[tuple[float, float, float], ...],
    provided_normal: tuple[float, float, float] | None,
) -> tuple[dict[str, object], dict[str, tuple[tuple[float, ...], tuple[float, ...]]]]:
    a, b, c = lattice
    u = _normalize(a)
    n = _normalize(provided_normal if provided_normal is not None else _cross(a, b))
    if _dot(n, c) < 0.0:
        n = _scale(n, -1.0)
    v = _normalize(_cross(n, u))
    oblique = _normalize(_scale(_add(_add(u, v), n), -1.0))
    basis: dict[str, object] = {
        "mode": "slab",
        "u": _clean_vector(u),
        "v": _clean_vector(v),
        "n": _clean_vector(n),
    }
    directions: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
        "TOP": (_scale(n, -1.0), v),
        "SIDE-U": (_scale(v, -1.0), n),
        "SIDE-V": (_scale(u, -1.0), n),
        "OBLIQUE": (oblique, n),
    }
    return basis, directions


def _generic_view_vectors(
    lattice: tuple[tuple[float, float, float], ...],
) -> tuple[dict[str, object], dict[str, tuple[tuple[float, ...], tuple[float, ...]]]]:
    a, b, c = lattice
    ab = _oriented_normal(a, b, c)
    bc = _oriented_normal(b, c, a)
    ca = _oriented_normal(c, a, b)
    oblique = _normalize(_scale(_add(_add(ab, bc), ca), -1.0))
    basis: dict[str, object] = {
        "mode": "generic_cell_planes",
        "ab_normal": _clean_vector(ab),
        "bc_normal": _clean_vector(bc),
        "ca_normal": _clean_vector(ca),
    }
    directions: dict[str, tuple[tuple[float, ...], tuple[float, ...]]] = {
        "TOP": (_scale(ab, -1.0), b),
        "SIDE-U": (_scale(bc, -1.0), ab),
        "SIDE-V": (_scale(ca, -1.0), ab),
        "OBLIQUE": (oblique, ab),
    }
    return basis, directions


def _neb_view_vectors(
    lattice: tuple[tuple[float, float, float], ...],
) -> tuple[dict[str, object], dict[str, tuple[tuple[float, ...], tuple[float, ...]]]]:
    basis, directions = _generic_view_vectors(lattice)
    return {
        **basis,
        "mode": "neb_single_structure_cell_planes",
        "scope": "single_structure_only",
    }, directions


def _oriented_normal(
    first: Sequence[float],
    second: Sequence[float],
    positive_axis: Sequence[float],
) -> tuple[float, float, float]:
    normal = _normalize(_cross(first, second))
    return _scale(normal, -1.0) if _dot(normal, positive_axis) < 0.0 else normal


def _projected_up(
    up_hint: Sequence[float],
    look_direction: Sequence[float],
) -> tuple[float, float, float]:
    projected = _subtract(up_hint, _scale(look_direction, _dot(up_hint, look_direction)))
    if _norm(projected) <= 1e-12:
        axis = min(
            ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)),
            key=lambda candidate: abs(_dot(candidate, look_direction)),
        )
        projected = _subtract(axis, _scale(look_direction, _dot(axis, look_direction)))
    return _normalize(projected)


def _cell_corners(
    lattice: tuple[tuple[float, float, float], ...],
) -> tuple[tuple[float, float, float], ...]:
    a, b, c = lattice
    return tuple(
        _add(_add(_scale(a, i), _scale(b, j)), _scale(c, k))
        for i in (0.0, 1.0)
        for j in (0.0, 1.0)
        for k in (0.0, 1.0)
    )


def _fractional_to_cartesian(
    fractional: Sequence[float],
    lattice: tuple[tuple[float, float, float], ...],
) -> tuple[float, float, float]:
    return _vec3(
        sum(fractional[row] * lattice[row][column] for row in range(3)) for column in range(3)
    )


def _project_point(
    point: Sequence[float],
    target: Sequence[float],
    right: Sequence[float],
    up: Sequence[float],
) -> tuple[float, float]:
    offset = _subtract(point, target)
    return _dot(offset, right), _dot(offset, up)


def _ndc_bounds(
    points: Sequence[tuple[float, float]],
    parallel_scale: float,
    *,
    radius: float,
) -> tuple[float, float, float, float]:
    if not points:
        return 0.0, 0.0, 0.0, 0.0
    minimum_x = min(point[0] - radius for point in points) / parallel_scale
    maximum_x = max(point[0] + radius for point in points) / parallel_scale
    minimum_y = min(point[1] - radius for point in points) / parallel_scale
    maximum_y = max(point[1] + radius for point in points) / parallel_scale
    return (
        _clean_float(minimum_x),
        _clean_float(maximum_x),
        _clean_float(minimum_y),
        _clean_float(maximum_y),
    )


def _view_depth_bounds(
    points: Sequence[Sequence[float]],
    camera_position: Sequence[float],
    look_direction: Sequence[float],
    *,
    radius: float,
) -> tuple[float, float]:
    if not points:
        raise RenderIntegrityError("view_depth_points_missing")
    depths = tuple(_dot(_subtract(point, camera_position), look_direction) for point in points)
    return min(depths) - radius, max(depths) + radius


def _validate_projected_bounds(manifest: Mapping[str, object]) -> None:
    views = manifest.get("views")
    if not isinstance(views, Sequence):
        raise RenderIntegrityError("camera_views_missing")
    for view in views:
        if not isinstance(view, Mapping):
            raise RenderIntegrityError("camera_view_invalid")
        for field in ("cell_ndc_bounds", "atom_sphere_ndc_bounds"):
            values = view.get(field)
            if not isinstance(values, Sequence) or any(
                abs(float(value)) > 0.92 for value in values
            ):
                raise RenderIntegrityError(f"projected_bounds_outside_ndc:{field}")


def _validate_depth_clipping(manifest: Mapping[str, object]) -> None:
    views = manifest.get("views")
    if not isinstance(views, Sequence):
        raise RenderIntegrityError("camera_views_missing")
    for view in views:
        if not isinstance(view, Mapping):
            raise RenderIntegrityError("camera_view_invalid")
        cell_min, cell_max = _depth_pair(view, "cell_view_depth_bounds")
        atom_min, atom_max = _depth_pair(view, "atom_sphere_view_depth_bounds")
        scene_min, scene_max = _depth_pair(view, "scene_view_depth_bounds")
        near, far = _depth_pair(view, "clipping_range")
        expected_scene = min(cell_min, atom_min), max(cell_max, atom_max)
        if any(
            abs(actual - expected) > 1e-10
            for actual, expected in zip((scene_min, scene_max), expected_scene, strict=True)
        ):
            raise RenderIntegrityError("scene_depth_bounds_mismatch")
        scene_span = scene_max - scene_min
        if scene_span <= 0.0 or near <= 0.0 or not near < scene_min <= scene_max < far:
            raise RenderIntegrityError("depth_bounds_outside_clipping")
        near_margin = (scene_min - near) / scene_span
        far_margin = (far - scene_max) / scene_span
        if min(near_margin, far_margin) < DEPTH_CLIPPING_MARGIN_FRACTION - 1e-12:
            raise RenderIntegrityError("depth_clipping_margin_insufficient")


def _depth_pair(view: Mapping[str, object], field: str) -> tuple[float, float]:
    value = view.get(field)
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != 2:
        raise RenderIntegrityError(f"depth_bounds_invalid:{field}")
    pair = (float(value[0]), float(value[1]))
    if not all(math.isfinite(item) for item in pair) or pair[0] > pair[1]:
        raise RenderIntegrityError(f"depth_bounds_invalid:{field}")
    return pair


def _string(value: object, field: str) -> str:
    if not isinstance(value, str) or not value:
        raise RenderIntegrityError(f"{field}_must_be_nonempty_string")
    return value


def _integer(value: object, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise RenderIntegrityError(f"{field}_must_be_integer")
    return value


def _float(value: object, field: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise RenderIntegrityError(f"{field}_must_be_number")
    result = float(value)
    if not math.isfinite(result):
        raise RenderIntegrityError(f"{field}_must_be_finite")
    return result


def _boolean(value: object, field: str) -> bool:
    if not isinstance(value, bool):
        raise RenderIntegrityError(f"{field}_must_be_boolean")
    return value


def _sequence(value: object, field: str) -> Sequence[object]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence):
        raise RenderIntegrityError(f"{field}_must_be_sequence")
    return value


def _rgba(value: object, field: str) -> tuple[int, int, int, int]:
    values = tuple(_integer(item, field) for item in _sequence(value, field))
    if len(values) != 4 or any(item < 0 or item > 255 for item in values):
        raise RenderIntegrityError(f"{field}_must_be_rgba8")
    return values


def _vector(value: object, field: str) -> tuple[float, float, float]:
    values = tuple(_float(item, field) for item in _sequence(value, field))
    if len(values) != 3:
        raise RenderIntegrityError(f"{field}_must_have_three_values")
    return values


def _validate_sha256(value: str, field: str) -> None:
    if len(value) != _SHA256_HEX_LENGTH or any(
        character not in "0123456789abcdef" for character in value
    ):
        raise RenderIntegrityError(f"{field}_must_be_sha256")


def _dot(first: Sequence[float], second: Sequence[float]) -> float:
    return sum(a * b for a, b in zip(first, second, strict=True))


def _cross(
    first: Sequence[float],
    second: Sequence[float],
) -> tuple[float, float, float]:
    return (
        first[1] * second[2] - first[2] * second[1],
        first[2] * second[0] - first[0] * second[2],
        first[0] * second[1] - first[1] * second[0],
    )


def _vec3(values: Iterable[float]) -> tuple[float, float, float]:
    # Callers validate (or zip(strict=True) enforces) the three-component shape.
    return cast("tuple[float, float, float]", tuple(values))


def _norm(vector: Sequence[float]) -> float:
    return math.sqrt(_dot(vector, vector))


def _normalize(vector: Sequence[float]) -> tuple[float, float, float]:
    if len(vector) != 3:
        raise RenderIntegrityError("camera_vector_must_have_three_values")
    magnitude = _norm(vector)
    if not math.isfinite(magnitude) or magnitude <= 1e-12:
        raise RenderIntegrityError("camera_vector_is_degenerate")
    return _vec3(float(value) / magnitude for value in vector)


def _add(first: Sequence[float], second: Sequence[float]) -> tuple[float, float, float]:
    return _vec3(a + b for a, b in zip(first, second, strict=True))


def _subtract(first: Sequence[float], second: Sequence[float]) -> tuple[float, float, float]:
    return _vec3(a - b for a, b in zip(first, second, strict=True))


def _scale(vector: Sequence[float], factor: float) -> tuple[float, float, float]:
    return _vec3(value * factor for value in vector)


def _clean_float(value: float) -> float:
    rounded = round(float(value), 12)
    return 0.0 if rounded == 0.0 else rounded


def _clean_vector(vector: Sequence[float]) -> list[float]:
    return [_clean_float(value) for value in vector]


def _clean_vector2(vector: Sequence[float]) -> tuple[float, float]:
    if len(vector) != 2:
        raise RenderIntegrityError("depth_vector_must_have_two_values")
    return _clean_float(vector[0]), _clean_float(vector[1])


__all__ = [
    "OVITO_INTEL_MAC_RENDER_PROFILE",
    "OVITO_RENDER_PROFILE",
    "PYVISTA_RENDER_PROFILE",
    "REQUIRED_VIEW_IDS",
    "RawVaspRenderRequest",
    "RenderBackendFailure",
    "RenderBackendProfile",
    "RenderIntegrityError",
    "build_camera_manifest",
    "canonical_json_bytes",
    "canonical_json_sha256",
    "raw_vasp_source_manifest",
    "raw_vasp_source_manifest_sha256",
    "species_style",
    "validate_camera_manifest",
    "write_content_addressed_json",
]
