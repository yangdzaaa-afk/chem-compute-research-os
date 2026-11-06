from __future__ import annotations

import math
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from PIL import Image

if __package__:
    from .structure_review_profiles import (
        RenderBackendProfile,
        RenderIntegrityError,
        species_style,
    )
else:
    from structure_review_profiles import (  # type: ignore[no-redef]
        RenderBackendProfile,
        RenderIntegrityError,
        species_style,
    )

_RGBA = tuple[int, int, int, int]
_Vector3 = tuple[float, float, float]


def validate_atom_style_visibility(
    color_counts: Mapping[tuple[int, int, int, int], int],
    *,
    total_pixels: int,
    expected_atom_styles: Sequence[Mapping[str, object]],
) -> None:
    if not expected_atom_styles:
        raise RenderIntegrityError("expected_atom_styles_empty")
    minimum_pixels = max(16, math.ceil(total_pixels * 0.00001))
    seen: dict[str, tuple[int, int, int, int]] = {}
    for style in expected_atom_styles:
        if not isinstance(style, Mapping):
            raise RenderIntegrityError("expected_atom_style_invalid")
        species = style.get("species")
        color = style.get("color_rgba")
        if not isinstance(species, str) or not species:
            raise RenderIntegrityError("expected_atom_style_species_invalid")
        if isinstance(color, (str, bytes)) or not isinstance(color, Sequence) or len(color) != 4:
            raise RenderIntegrityError(f"expected_atom_style_color_invalid:{species}")
        channels = [int(channel) for channel in color]
        rgba: _RGBA = (channels[0], channels[1], channels[2], channels[3])
        if any(channel < 0 or channel > 255 for channel in rgba):
            raise RenderIntegrityError(f"expected_atom_style_color_invalid:{species}")
        if species in seen and seen[species] != rgba:
            raise RenderIntegrityError(f"expected_atom_style_conflict:{species}")
        seen[species] = rgba

    matching_counts = {species: 0 for species in seen}
    for pixel, count in color_counts.items():
        candidates = [
            species
            for species, expected_rgba in seen.items()
            if _matches_expected_atom_color(pixel, expected_rgba)
        ]
        if not candidates:
            continue
        candidates.sort(
            key=lambda species: sum(
                (pixel[channel] - seen[species][channel]) ** 2 for channel in range(3)
            )
        )
        best = candidates[0]
        if len(candidates) == 1 or (
            sum((pixel[channel] - seen[best][channel]) ** 2 for channel in range(3))
            < sum((pixel[channel] - seen[candidates[1]][channel]) ** 2 for channel in range(3))
        ):
            matching_counts[best] += count

    for species in seen:
        matching_pixels = matching_counts[species]
        if matching_pixels < minimum_pixels:
            raise RenderIntegrityError(
                f"atom_style_not_visible:{species}:{matching_pixels}<{minimum_pixels}"
            )


def _matches_expected_atom_color(
    observed: tuple[int, int, int, int],
    expected: tuple[int, int, int, int],
) -> bool:
    if observed[3] != 255:
        return False
    rgb_distance_squared = sum((observed[channel] - expected[channel]) ** 2 for channel in range(3))
    if rgb_distance_squared <= 18**2:
        return True

    observed_rgb = observed[:3]
    expected_rgb = expected[:3]
    observed_sum = sum(observed_rgb)
    expected_sum = sum(expected_rgb)
    if observed_sum == 0 or expected_sum == 0:
        return False
    brightness_ratio = observed_sum / expected_sum
    if not 0.2 <= brightness_ratio <= 1.25:
        return False
    observed_chroma = max(observed_rgb) - min(observed_rgb)
    expected_chroma = max(expected_rgb) - min(expected_rgb)
    if observed_chroma < max(8, math.ceil(expected_chroma * 0.15)):
        return False
    chromaticity_distance_squared = sum(
        (observed_rgb[channel] / observed_sum - expected_rgb[channel] / expected_sum) ** 2
        for channel in range(3)
    )
    return chromaticity_distance_squared <= 0.06**2


def validate_projected_render_coverage(
    panel_path: Path,
    *,
    view: Mapping[str, object],
    target: object,
    semantic: Any,
    profile: RenderBackendProfile,
) -> None:
    """Validate atom projections, safe framing, and visible cell edges."""

    if not panel_path.is_file():
        raise RenderIntegrityError(f"{_label(profile)}_output_panel_missing")
    width = int(profile.image_width)
    height = int(profile.image_height)
    target_vector = _vector(target, "output_target_invalid")
    look = _vector(view.get("look_direction"), "output_projection_invalid")
    up = _vector(view.get("up"), "output_projection_invalid")
    parallel_scale = _finite_float(view.get("parallel_scale"), "output_projection_invalid")
    if width <= 0 or height <= 0 or parallel_scale <= 0:
        raise RenderIntegrityError(f"{_label(profile)}_output_projection_invalid")

    right: _Vector3 = (
        look[1] * up[2] - look[2] * up[1],
        look[2] * up[0] - look[0] * up[2],
        look[0] * up[1] - look[1] * up[0],
    )
    right_norm = math.sqrt(sum(value * value for value in right))
    if right_norm <= 1e-12:
        raise RenderIntegrityError(f"{_label(profile)}_output_projection_basis_invalid")
    right = (right[0] / right_norm, right[1] / right_norm, right[2] / right_norm)

    def pixel(point: Sequence[float]) -> tuple[float, float]:
        offset = tuple(float(point[index]) - target_vector[index] for index in range(3))
        projected_x = sum(offset[index] * right[index] for index in range(3))
        projected_y = sum(offset[index] * up[index] for index in range(3))
        return (
            (0.5 + projected_x / (2.0 * parallel_scale)) * width,
            (0.5 - projected_y / (2.0 * parallel_scale)) * height,
        )

    lattice: tuple[_Vector3, ...] = tuple(
        _vector(vector, "output_lattice_invalid") for vector in semantic.lattice_angstrom
    )

    def cartesian(fractional: Sequence[float]) -> _Vector3:
        values = [
            sum(float(fractional[row]) * lattice[row][axis] for row in range(3))
            for axis in range(3)
        ]
        return (values[0], values[1], values[2])

    with Image.open(panel_path) as source:
        if source.size != (width, height):
            raise RenderIntegrityError(f"{_label(profile)}_output_panel_shape_invalid")
        pixels: list[_RGBA] = list(
            source.convert("RGBA").get_flattened_data()  # type: ignore[arg-type]
        )

    background = tuple(int(value) for value in profile.background_rgba)
    frame_margin = max(2, math.ceil(float(profile.cell_line_width)))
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
            raise RenderIntegrityError(f"{_label(profile)}_safe_frame_violated:{x, y}")

    atom_radius_pixels = float(profile.atom_radius_angstrom) * height / (2.0 * parallel_scale)
    search_radius = max(3, math.ceil(atom_radius_pixels * 0.72))
    minimum_matches = max(8, math.ceil(math.pi * search_radius * search_radius * 0.01))
    for atom_index, (symbol, fractional) in enumerate(
        zip(semantic.species, semantic.wrapped_fractional_coordinates, strict=True)
    ):
        center_x, center_y = pixel(cartesian(fractional))
        if not all(math.isfinite(value) for value in (center_x, center_y)):
            raise RenderIntegrityError(f"{_label(profile)}_atom_projection_invalid:{atom_index}")
        if (
            center_x - search_radius < frame_margin
            or center_x + search_radius >= width - frame_margin
            or center_y - search_radius < frame_margin
            or center_y + search_radius >= height - frame_margin
        ):
            raise RenderIntegrityError(f"{_label(profile)}_safe_frame_violated:atom_{atom_index}")
        expected_color = _rgba(species_style(symbol, profile)["color_rgba"])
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
                if _matches_atom_color(pixels[y * width + x], expected_color):
                    matches += 1
        if matches < minimum_matches:
            raise RenderIntegrityError(
                f"{_label(profile)}_atom_coverage_missing:{atom_index}:{matches}<{minimum_matches}"
            )

    _validate_cell_edges(
        pixels,
        width=width,
        height=height,
        pixel=pixel,
        lattice=lattice,
        target=target_vector,
        profile=profile,
    )


def _validate_cell_edges(
    pixels: Sequence[tuple[int, int, int, int]],
    *,
    width: int,
    height: int,
    pixel: Callable[[Sequence[float]], tuple[float, float]],
    lattice: tuple[_Vector3, ...],
    target: _Vector3,
    profile: RenderBackendProfile,
) -> None:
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
            edges.append((start, corners[(endpoint[0], endpoint[1], endpoint[2])]))

    cell_rgb = _rgba(profile.cell_color_rgba)
    sample_count = 32
    tolerance = max(2, math.ceil(float(profile.cell_line_width) / 2))
    checked_edges = 0
    for start, end in edges:
        start_pixel = pixel(start)
        end_pixel = pixel(end)
        if math.dist(start_pixel, end_pixel) < 2.0:
            continue
        checked_edges += 1
        hits = 0
        for sample_index in range(sample_count + 1):
            fraction = sample_index / sample_count
            x = start_pixel[0] + fraction * (end_pixel[0] - start_pixel[0])
            y = start_pixel[1] + fraction * (end_pixel[1] - start_pixel[1])
            if _near_cell_pixel(
                pixels,
                width=width,
                height=height,
                x=x,
                y=y,
                radius=tolerance,
                expected=cell_rgb,
            ):
                hits += 1
        if hits < max(3, math.ceil(sample_count * 0.08)):
            raise RenderIntegrityError(f"{_label(profile)}_cell_coverage_missing:{hits}")
    if checked_edges < 3:
        raise RenderIntegrityError(f"{_label(profile)}_cell_projection_invalid")


def _near_cell_pixel(
    pixels: Sequence[tuple[int, int, int, int]],
    *,
    width: int,
    height: int,
    x: float,
    y: float,
    radius: int,
    expected: tuple[int, int, int, int],
) -> bool:
    left = max(0, math.floor(x - radius))
    right = min(width, math.ceil(x + radius + 1))
    top = max(0, math.floor(y - radius))
    bottom = min(height, math.ceil(y + radius + 1))
    for row in range(top, bottom):
        for column in range(left, right):
            observed = pixels[row * width + column]
            if observed[3] != 255:
                continue
            if sum((observed[channel] - expected[channel]) ** 2 for channel in range(3)) <= 40**2:
                return True
    return False


def _matches_atom_color(
    observed: tuple[int, int, int, int],
    expected: tuple[int, int, int, int],
) -> bool:
    return _matches_expected_atom_color(observed, expected)


def _vector(value: object, error: str) -> tuple[float, float, float]:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != 3:
        raise RenderIntegrityError(error)
    result = (float(value[0]), float(value[1]), float(value[2]))
    if not all(math.isfinite(item) for item in result):
        raise RenderIntegrityError(error)
    return result


def _rgba(value: object) -> _RGBA:
    if isinstance(value, (str, bytes)) or not isinstance(value, Sequence) or len(value) != 4:
        raise RenderIntegrityError("rgba_color_invalid")
    return (int(value[0]), int(value[1]), int(value[2]), int(value[3]))


def _finite_float(value: object, error: str) -> float:
    try:
        result = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError) as exc:
        raise RenderIntegrityError(error) from exc
    if not math.isfinite(result):
        raise RenderIntegrityError(error)
    return result


def _label(profile: RenderBackendProfile) -> str:
    return "pyvista" if str(profile.backend_id).startswith("ase-") else "ovito"


__all__ = ["validate_atom_style_visibility", "validate_projected_render_coverage"]
