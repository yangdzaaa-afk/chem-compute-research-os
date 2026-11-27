"""Shared ASE-backed XYZ container IO for injected engine adapters."""

from __future__ import annotations

import io
import json
from collections.abc import Mapping
from typing import Any

from chem_compute_core.project_scientific import (
    ScientificEditError,
    checked_geometry,
    require_fixed_sites,
    same_geometry,
    structure_dto,
)


def read_xyz_structure(engine: str, path: str, content: bytes) -> dict[str, Any]:
    atoms, frames, plain = _read(content)
    blockers = []
    if frames != 1:
        blockers.append("multiple_structure_frames_require_explicit_frame_selection")
    if getattr(atoms.calc, "results", {}):
        blockers.append("labelled_structure_geometry_requires_explicit_label_removal")
    return structure_dto(
        engine=engine,
        path=path,
        content=content,
        format="xyz" if plain else "extxyz",
        symbols=atoms.get_chemical_symbols(),
        positions=atoms.positions.tolist(),
        cell=atoms.cell.array.tolist(),
        pbc=atoms.pbc.tolist(),
        blockers=blockers,
        metadata={
            "adapter_version": "ase-xyz-workbench-v1",
            "frames": frames,
            "info": _plain(atoms.info),
            "site_properties": _plain(
                {
                    key: value
                    for key, value in atoms.arrays.items()
                    if key not in {"numbers", "positions"}
                }
            ),
            "constraints": _plain([constraint.todict() for constraint in atoms.constraints]),
            "has_calculation_labels": bool(getattr(atoms.calc, "results", {})),
        },
    )


def write_xyz_structure(
    engine: str, path: str, content: bytes, geometry: Mapping[str, Any]
) -> bytes:
    import numpy as np
    from ase import Atoms
    from ase.io import write

    proposed = checked_geometry(geometry)
    original = read_xyz_structure(engine, path, content)
    if same_geometry(original, proposed):
        return content
    if original["blockers"]:
        raise ScientificEditError("xyz_geometry_edit_blocked", blockers=original["blockers"])
    atoms, _, plain = _read(content)
    fixed = bool(
        original["metadata"]["site_properties"] or atoms.constraints or (not plain and atoms.info)
    )
    if fixed:
        require_fixed_sites(original, proposed)
        edited = atoms.copy()
        edited.set_cell(proposed["cell"], scale_atoms=False)
        edited.set_pbc(proposed["pbc"])
        edited.set_positions(proposed["positions"], apply_constraint=False)
    else:
        allowed = set(original["site_ids"])
        if any(
            identifier not in allowed and not identifier.startswith("new:")
            for identifier in proposed["site_ids"]
        ):
            raise ScientificEditError("xyz_site_id_not_bound_to_source")
        try:
            edited = Atoms(
                proposed["symbols"],
                positions=proposed["positions"],
                cell=proposed["cell"],
                pbc=proposed["pbc"],
            )
        except (ValueError, KeyError) as exc:
            raise ScientificEditError("xyz_elements_invalid") from exc
        edited.info = atoms.info.copy()
    if plain and (proposed["pbc"] != [False, False, False] or np.any(proposed["cell"])):
        raise ScientificEditError("plain_xyz_cannot_represent_periodic_cell")
    buffer = io.StringIO()
    try:
        write(buffer, edited, format="xyz" if plain else "extxyz")
        output = buffer.getvalue()
        if plain:
            lines = output.splitlines(keepends=True)
            lines[1] = content.decode("utf-8").splitlines(keepends=True)[1]
            output = "".join(lines)
        encoded = output.encode("utf-8")
        reread = read_xyz_structure(engine, path, encoded)
    except (TypeError, ValueError, KeyError, RuntimeError) as exc:
        raise ScientificEditError("xyz_metadata_cannot_be_written_losslessly") from exc
    if not same_geometry(reread, proposed, atol=1e-8):
        raise ScientificEditError("xyz_geometry_round_trip_mismatch")
    for field in ("info", "site_properties", "constraints"):
        if original["metadata"][field] != reread["metadata"][field]:
            raise ScientificEditError("xyz_metadata_round_trip_mismatch")
    return encoded


def _read(content: bytes) -> tuple[Any, int, bool]:
    import numpy as np
    from ase.io import read

    try:
        text = content.decode("utf-8")
        frames = read(io.StringIO(text), index=":", format="extxyz")
        if (
            not frames
            or not len(frames[0])
            or not np.isfinite(frames[0].positions).all()
            or not np.isfinite(frames[0].cell.array).all()
        ):
            raise ValueError("empty or non-finite structure")
        first_lines = text.splitlines()
        plain = not any(
            key in first_lines[1] for key in ("Properties=", "Lattice=", "pbc=")
        ) and all(len(line.split()) == 4 for line in first_lines[2 : 2 + len(frames[0])])
    except (
        ValueError,
        IndexError,
        TypeError,
        KeyError,
        UnicodeDecodeError,
        RuntimeError,
        OSError,
    ) as exc:
        raise ScientificEditError("xyz_structure_parse_failed") from exc
    return frames[0], len(frames), plain


def _plain(value: Any) -> Any:
    return json.loads(
        json.dumps(
            value,
            default=lambda item: item.tolist() if hasattr(item, "tolist") else item.item(),
            allow_nan=False,
        )
    )
