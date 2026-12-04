"""Gaussian cube scalar fields without allocating the source volume.

ASE owns the atomic structure and Bohr conversion. The stream adapter handles
bounded voxel sampling, orbital labels, axis order, and the signed unit flag.
Cube scalar units are not encoded unambiguously and are never inferred.
"""

from __future__ import annotations

import io
import re
from pathlib import PurePosixPath
from typing import Any, cast

from chem_compute_core.project_field import (
    MAX_HEADER_BYTES,
    MAX_STRUCTURE_ATOMS,
    ProjectFieldError,
    bounded_line,
    checked_dimensions,
    field_grid_payload,
    field_sampling,
    numeric_line,
    read_scalar_block,
)


class GaussianCubeFieldReader:
    engine = "gaussian"

    def supports(self, path: str) -> bool:
        return PurePosixPath(path).suffix.lower() in {".cube", ".cub"}

    def read_field(self, path: Any, stream: Any, *, component: Any, max_points: Any, resolution: Any) -> Any:
        import numpy as np
        from ase.io.cube import read_cube
        from ase.units import Bohr

        comments = [bounded_line(stream), bounded_line(stream)]
        if not all(comments) or b"castep2cube" in b"".join(comments).lower():
            raise ProjectFieldError("gaussian_cube_header_not_supported")
        atom_header = _tokens(stream, expected=(4, 5))
        try:
            signed_atoms = int(atom_header[0])
            declared_values = int(atom_header[4]) if len(atom_header) == 5 else 1
        except ValueError as exc:
            raise ProjectFieldError("gaussian_cube_invalid_atom_or_component_count") from exc
        atom_count = abs(signed_atoms)
        if atom_count > MAX_STRUCTURE_ATOMS or not 1 <= declared_values <= 256:
            raise ProjectFieldError("gaussian_cube_atom_or_component_limit_exceeded")
        raw_origin = numeric_line(b" ".join(atom_header[1:4]))
        signed_dimensions, vectors = [], []
        for _ in range(3):
            tokens = _tokens(stream, expected=(4,))
            try:
                signed_dimensions.append(int(tokens[0]))
            except ValueError as exc:
                raise ProjectFieldError("field_invalid_grid_dimensions") from exc
            vectors.append(numeric_line(b" ".join(tokens[1:4])))
        if not (all(value > 0 for value in signed_dimensions) or all(value < 0 for value in signed_dimensions)):
            raise ProjectFieldError("gaussian_cube_mixed_or_zero_axis_unit_flags")
        dimensions = checked_dimensions([abs(value) for value in signed_dimensions])
        factor = Bohr if signed_dimensions[0] > 0 else 1.0
        source_length_unit = "bohr" if signed_dimensions[0] > 0 else "angstrom"
        steps = np.asarray(vectors) * factor
        origin = raw_origin * factor
        cell = steps * np.asarray(dimensions)[:, None]
        atoms, charges = [], []
        for _ in range(atom_count):
            tokens = _tokens(stream, expected=(5,))
            try:
                number = int(tokens[0])
            except ValueError as exc:
                raise ProjectFieldError("gaussian_cube_invalid_atomic_number") from exc
            if not 0 <= number <= 118:
                raise ProjectFieldError("gaussian_cube_invalid_atomic_number")
            numbers = numeric_line(b" ".join(tokens[1:]))
            charges.append(float(numbers[0]))
            atoms.append((number, numbers[1:] * factor))
            if stream.tell() > MAX_HEADER_BYTES:
                raise ProjectFieldError("field_structure_header_byte_limit_exceeded")
        # Read geometry through ASE's cube header implementation. Negative
        # counts mean angstrom, so normalize just the bounded header to Bohr;
        # the source file and scalar values are never rewritten.
        normalized = ["Cube atomic geometry\n", "OUTER LOOP: X, MIDDLE LOOP: Y, INNER LOOP: Z\n",
                      f"{atom_count} " + " ".join(map(str, origin / Bohr)) + "\n"]
        normalized.extend(f"{count} " + " ".join(map(str, vector / Bohr)) + "\n"
                          for count, vector in zip(dimensions, steps, strict=True))
        normalized.extend(f"{number} 0 " + " ".join(map(str, position / Bohr)) + "\n"
                          for number, position in atoms)
        try:
            structure = cast(Any, read_cube)(io.StringIO("".join(normalized)), read_data=False)["atoms"]
        except (ValueError, IndexError, KeyError) as exc:
            raise ProjectFieldError("gaussian_cube_invalid_atomic_geometry") from exc
        structure.pbc = False  # The cube format does not encode periodicity.
        labels: list[int] = []
        if signed_atoms < 0:
            tokens = _tokens(stream)
            try:
                count = int(tokens[0])
                if not 1 <= count <= 256:
                    raise ValueError("orbital count")
                labels.extend(map(int, tokens[1:]))
                while len(labels) < count:
                    labels.extend(map(int, _tokens(stream)))
            except ValueError as exc:
                raise ProjectFieldError("gaussian_cube_invalid_orbital_labels") from exc
            if len(labels) != count or len(set(labels)) != count or declared_values not in {1, count}:
                raise ProjectFieldError("gaussian_cube_orbital_component_count_mismatch")
            nvalues = count
        else:
            nvalues = declared_values
        available = ([f"orbital:{label}" for label in labels] if labels else
                     ["scalar"] if nvalues == 1 else [f"component:{index}" for index in range(nvalues)])
        selected = component or available[0]
        if selected not in available:
            raise ProjectFieldError("field_component_not_available", available_components=available)
        axes = _axes(comments[1])
        sampling = field_sampling(dimensions, max_points=max_points, resolution=resolution)
        values = read_scalar_block(stream, dimensions, sampling=sampling, file_axes=axes,
            values_per_voxel=nvalues, component_index=available.index(selected))
        while raw := bounded_line(stream):
            if raw.strip():
                raise ProjectFieldError("gaussian_cube_trailing_data")
        return field_grid_payload(sampling=sampling, values=values, origin=origin, cell=cell.tolist(),
            component=selected, available_components=available, unit="Not provided",
            structure={"symbols": structure.get_chemical_symbols(), "positions": structure.positions.tolist(),
                "cell": cell.tolist(), "pbc": [False, False, False]}, format="gaussian_cube",
            unit_status="unknown", source_length_unit=source_length_unit,
            value_conversion={"operation": "identity", "factor": 1.0, "scalar_unit_encoded": False},
            component_semantics={"quantity": "orbital scalar" if labels else "unspecified scalar",
                "source_orbital_labels": labels, "nuclear_charges": charges, "sign_preserved": True},
            source_file_axes=["xyz"[axis] for axis in axes], parser_version="gaussian-cube-workbench-fields.v1")


def _tokens(stream: Any, *, expected: Any=()) -> Any:
    raw = bounded_line(stream)
    tokens = raw.split()
    if not tokens or (expected and len(tokens) not in expected):
        raise ProjectFieldError("gaussian_cube_invalid_or_truncated_header")
    return tokens


def _axes(comment: Any) -> Any:
    upper = comment.upper()
    if b"OUTER LOOP" not in upper:
        return [0, 1, 2]
    match = re.search(rb"OUTER\s+LOOP:\s*([XYZ])\s*,\s*MIDDLE\s+LOOP:\s*([XYZ])\s*,\s*INNER\s+LOOP:\s*([XYZ])", upper)
    if match is None or len(set(match.groups())) != 3:
        raise ProjectFieldError("gaussian_cube_axis_order_not_supported")
    return [b"XYZ".index(axis) for axis in match.groups()]
