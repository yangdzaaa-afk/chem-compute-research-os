"""Streaming CHGCAR/ELFCAR/LOCPOT fields with pymatgen structure semantics."""

from __future__ import annotations

from pathlib import PurePosixPath
from typing import Any

from chem_compute_core.project_field import (
    MAX_HEADER_BYTES,
    MAX_STRUCTURE_ATOMS,
    ProjectFieldError,
    bounded_line,
    checked_dimensions,
    field_grid_payload,
    field_sampling,
    read_scalar_block,
)

_KINDS = ("CHGCAR", "ELFCAR", "LOCPOT", "CHGDIFF", "CHG")


def _kind(path: str) -> str | None:
    name = PurePosixPath(path).name.upper()
    if name.endswith((".GZ", ".BZ2", ".XZ", ".ZIP")):
        return None
    return next((kind for kind in _KINDS if name == kind or name.startswith((kind + ".", kind + "_"))), None)


class VaspFieldReader:
    engine = "vasp"

    def supports(self, path: str) -> bool:
        return _kind(path) is not None

    def read_field(self, path: Any, stream: Any, *, component: Any, max_points: Any, resolution: Any) -> Any:
        import numpy as np
        from pymatgen.io.vasp.inputs import Poscar

        kind = _kind(path)
        if kind is None:
            raise ProjectFieldError("vasp_field_format_not_supported")
        header: list[bytes] = []
        header_size = 0
        while True:
            raw = bounded_line(stream)
            if not raw:
                raise ProjectFieldError("vasp_field_structure_header_missing")
            header_size += len(raw)
            if header_size > MAX_HEADER_BYTES:
                raise ProjectFieldError("field_structure_header_byte_limit_exceeded")
            if raw.strip() or not header:
                header.append(raw.rstrip(b"\r\n"))
            else:
                break
        try:
            poscar = Poscar.from_str(b"\n".join(header).decode("utf-8"))
        except (ValueError, IndexError, KeyError, UnicodeDecodeError) as exc:
            raise ProjectFieldError("vasp_field_invalid_structure_header") from exc
        if not poscar.true_names:
            raise ProjectFieldError("vasp_field_explicit_element_names_required")
        structure = poscar.structure
        if not 0 < len(structure) <= MAX_STRUCTURE_ATOMS:
            raise ProjectFieldError("field_structure_atom_limit_exceeded", limit=MAX_STRUCTURE_ATOMS)
        if not np.isfinite(structure.volume) or structure.volume <= 0 or not np.isfinite(structure.cart_coords).all():
            raise ProjectFieldError("field_invalid_grid_cell_or_origin")
        dimensions = None
        blocks: list[int] = []
        while raw := bounded_line(stream):
            tokens = raw.split()
            if not tokens:
                continue
            if raw.lstrip().startswith(b"augmentation occupancies"):
                if not blocks:
                    raise ProjectFieldError("vasp_field_augmentation_without_grid")
                try:
                    occupancy_count = int(tokens[-1])
                except ValueError as exc:
                    raise ProjectFieldError("vasp_field_invalid_augmentation_count") from exc
                if occupancy_count < 0:
                    raise ProjectFieldError("vasp_field_invalid_augmentation_count")
                if occupancy_count:
                    read_scalar_block(stream, [occupancy_count, 1, 1])
                continue
            try:
                shape = checked_dimensions([int(token) for token in tokens])
            except ValueError as exc:
                raise ProjectFieldError("vasp_field_expected_grid_dimensions") from exc
            if dimensions is not None and shape != dimensions:
                raise ProjectFieldError("field_component_grid_shape_mismatch")
            dimensions = shape
            if len(blocks) >= 4:
                raise ProjectFieldError("vasp_field_component_count_not_supported")
            blocks.append(stream.tell())
            read_scalar_block(stream, dimensions)
        if dimensions is None:
            raise ProjectFieldError("vasp_field_component_count_not_supported", observed_components=0)
        available = _components(kind, len(blocks))
        selected = component or available[0]
        if selected not in available:
            raise ProjectFieldError("field_component_not_available", available_components=available)
        sampling = field_sampling(dimensions, max_points=max_points, resolution=resolution)
        stream.seek(blocks[available.index(selected)])
        # VASP writes x fastest. The common reader returns z fastest for WEAS.
        values = read_scalar_block(stream, dimensions, sampling=sampling, file_axes=(2, 1, 0))
        charge = kind in {"CHGCAR", "CHG", "CHGDIFF"}
        if charge:
            values /= structure.volume
        unit = "1/angstrom^3" if charge else "eV" if kind == "LOCPOT" else "dimensionless"
        return field_grid_payload(sampling=sampling, values=values, origin=[0, 0, 0],
            cell=structure.lattice.matrix.tolist(), component=selected, available_components=available, unit=unit,
            structure={"symbols": [site.specie.symbol for site in structure],
                "positions": structure.cart_coords.tolist(), "cell": structure.lattice.matrix.tolist(),
                "pbc": [True, True, True]}, format=kind.lower(), unit_status="known",
            value_conversion={"operation": "divide_by_cell_volume" if charge else "identity",
                "factor": 1 / structure.volume if charge else 1.0,
                "source_unit": "electron_number" if charge else unit,
                "source_representation": "number_density * cell_volume" if charge else "native scalar"},
            component_semantics=_semantics(kind, selected, len(blocks)),
            source_format_reference="https://www.vasp.at/wiki/index.php/" + ("CHGCAR" if charge else kind),
            parser_version="vasp-workbench-fields.v1", physical_metadata_in_file={
                "vasp_version": "Not provided", "saxis": "Not provided", "potential_definition": "Not provided"})


def _components(kind: Any, count: Any) -> Any:
    if count == 1:
        return ["total"]
    if count == 2:
        return ["total", "diff"] if kind in {"CHGCAR", "CHG", "CHGDIFF"} else ["spin_up", "spin_down"]
    if count == 4 and kind in {"CHGCAR", "CHG", "CHGDIFF", "LOCPOT"}:
        return ["total", "b1", "b2", "b3"] if kind == "LOCPOT" else ["total", "diff_x", "diff_y", "diff_z"]
    raise ProjectFieldError("vasp_field_component_count_not_supported", observed_components=count)


def _semantics(kind: Any, component: Any, count: Any) -> Any:
    if count == 4:
        return {"basis": "on-disk spinor basis; SAXIS not present in this file",
                "quantity": "scalar potential" if kind == "LOCPOT" and component == "total" else
                "B-field-like potential" if kind == "LOCPOT" else
                "electron number density" if component == "total" else "magnetization number density",
                "version_dependent_layout": kind == "LOCPOT",
                "component_axes_are_cartesian": False}
    return {"basis": "collinear" if count == 2 else "scalar",
            "quantity": "spin up minus spin down magnetization number density" if component == "diff" else
            "electron localization function" if kind == "ELFCAR" else
            "local potential" if kind == "LOCPOT" else "electron number density",
            "sign_preserved": True}
