"""Gaussian container-preserving Cartesian edits and explicit parameters.

Only the first, unambiguous Cartesian geometry is editable.  ASE reads/writes
the coordinates; Link0, the complete route, title, charge/spin, connectivity,
basis/ECP data and later Link1 segments retain their original bytes.
"""

from __future__ import annotations

import io
import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any, cast

from chem_compute_core.project_scientific import (
    ScientificEditError,
    checked_geometry,
    require_fixed_sites,
    same_geometry,
    structure_capabilities,
    structure_dto,
)
from chem_compute_core.project_structure_io import read_xyz_structure, write_xyz_structure

_VERSION = "gaussian-workbench-v1"
_NUMBER = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[EeDd][-+]?\d+)?"
_ATOM = re.compile(rf"^\s*([A-Za-z]{{1,2}}|\d+)\s+({_NUMBER})\s+({_NUMBER})\s+({_NUMBER})\s*$")
_CHARGE = re.compile(r"^\s*(-?\d+)\s+([1-9]\d*)\s*$")


class GaussianWorkbenchAdapter:
    engine = "gaussian"

    def supports_structure(self, path: str, content: bytes) -> bool:
        return PurePosixPath(path).suffix.lower() in {".gjf", ".com", ".xyz", ".extxyz"}

    def read_structure(self, path: str, content: bytes) -> dict[str, Any]:
        if PurePosixPath(path).suffix.lower() in {".xyz", ".extxyz"}:
            return read_xyz_structure(self.engine, path, content)
        text = _text(content)
        container = _container(text)
        blockers = container["blockers"]
        atoms = _atoms(container) if not blockers else None
        charge = container.get("charge")
        start, end = container.get("geometry", (0, 0))
        metadata = {
            "adapter_version": _VERSION,
            "route": container["route"],
            "charge": charge[0] if charge else None,
            "multiplicity": charge[1] if charge else None,
            "source_length_unit": container["unit"],
            "length_unit_semantics": "Gaussian Cartesian Units keyword; absent means angstrom",
            "geometry_segment_index": 0,
            "link1_count": container["link1_count"],
            "extra_sections_sha256": sha256("".join(container["lines"][end:]).encode()).hexdigest(),
            "container_prefix_sha256": sha256(
                "".join(container["lines"][:start]).encode()
            ).hexdigest(),
            "site_mapping_policy": "fixed_order_and_elements",
        }
        return structure_dto(
            engine=self.engine,
            path=path,
            content=content,
            format="gaussian-input",
            symbols=atoms.get_chemical_symbols() if atoms is not None else [],
            positions=atoms.positions.tolist() if atoms is not None else [],
            cell=[[0.0, 0.0, 0.0] for _ in range(3)],
            pbc=[False, False, False],
            blockers=blockers,
            capabilities=structure_capabilities(
                {
                    "coordinates": True,
                    "cell": "gaussian_molecular_input_has_no_periodic_cell",
                    "elements": "gaussian_connectivity_basis_charge_spin_require_new_candidate",
                    "atom_count": "gaussian_connectivity_basis_charge_spin_require_new_candidate",
                    "constraints": "gaussian_freeze_modredundant_mapping_not_supported",
                },
                blockers=blockers,
                precision={"coordinates": 1e-10},
                requires_regeneration={"coordinates": ["input_bundle_check"]},
                save_formats=("xyz", "extxyz"),
            ),
            metadata=metadata,
        )

    def write_structure(self, path: str, content: bytes, geometry: Mapping[str, Any]) -> bytes:
        if PurePosixPath(path).suffix.lower() in {".xyz", ".extxyz"}:
            return write_xyz_structure(self.engine, path, content, geometry)
        from ase.io.xyz import write_xyz

        original = self.read_structure(path, content)
        if original["blockers"]:
            raise ScientificEditError(
                "gaussian_geometry_edit_blocked", blockers=original["blockers"]
            )
        proposed = checked_geometry(geometry)
        if proposed.get("constraints"):
            raise ScientificEditError("gaussian_freeze_modredundant_mapping_not_supported")
        require_fixed_sites(original, proposed)
        if same_geometry(original, proposed):
            return content
        if proposed["pbc"] != [False, False, False] or any(
            value != 0 for row in proposed["cell"] for value in row
        ):
            raise ScientificEditError("gaussian_molecular_input_has_no_periodic_cell")
        container = _container(_text(content))
        atoms = _atoms(container)
        atoms.set_positions(proposed["positions"], apply_constraint=False)
        atoms.positions /= container["unit_factor"]
        buffer = io.StringIO()
        cast(Any, write_xyz)(buffer, [atoms], fmt="%22.15f")
        generated = buffer.getvalue().splitlines()[2:]
        lines = container["lines"].copy()
        start, end = container["geometry"]
        for index, line_index in enumerate(range(start, end)):
            tokens = list(re.finditer(r"\S+", lines[line_index]))
            values = generated[index].split()[1:4]
            lines[line_index] = (
                lines[line_index][: tokens[1].start()]
                + "  ".join(values)
                + lines[line_index][tokens[3].end() :]
            )
        output = "".join(lines).encode("utf-8")
        reread = self.read_structure(path, output)
        if not same_geometry(reread, proposed, atol=1e-10):
            raise ScientificEditError("gaussian_geometry_round_trip_mismatch")
        for field in (
            "route",
            "charge",
            "multiplicity",
            "source_length_unit",
            "extra_sections_sha256",
            "container_prefix_sha256",
        ):
            if reread["metadata"][field] != original["metadata"][field]:
                raise ScientificEditError("gaussian_container_round_trip_mismatch")
        return output

    def supports_parameters(self, path: str, content: bytes) -> bool:
        return PurePosixPath(path).suffix.lower() in {".gjf", ".com"}

    def read_parameters(self, path: str, content: bytes) -> dict[str, Any]:
        raw = _text(content)
        container = _container(raw)
        fields = [{"key": "route", "value": container["route"], "editable": True}]
        for line in container["lines"][: container["route_start"]]:
            match = re.match(r"\s*%([^=\s]+)\s*=\s*(.*?)\s*$", line)
            if match:
                fields.append(
                    {"key": "%" + match.group(1), "value": match.group(2), "editable": True}
                )
        if container.get("charge"):
            fields.extend(
                [
                    {"key": "charge", "value": container["charge"][0], "editable": True},
                    {"key": "multiplicity", "value": container["charge"][1], "editable": True},
                ]
            )
        return {
            "engine": self.engine,
            "path": path,
            "source_sha256": sha256(content).hexdigest(),
            "raw_text": raw,
            "fields": fields,
            "blockers": [],
            "metadata": {
                "adapter_version": _VERSION,
                "defaults_applied": False,
                "structure_edit_blockers": container["blockers"],
            },
        }

    def write_parameters(self, path: str, content: bytes, request: Mapping[str, Any]) -> bytes:
        if "raw_text" in request and "updates" in request:
            raise ScientificEditError("choose_raw_text_or_parameter_updates")
        if "raw_text" in request:
            if not isinstance(request["raw_text"], str):
                raise ScientificEditError("parameter_raw_text_invalid")
            _container(request["raw_text"])
            return request["raw_text"].encode()
        updates = request.get("updates")
        if not isinstance(updates, Mapping):
            raise ScientificEditError("parameter_updates_required")
        text = _text(content)
        original = _container(text)
        lines = original["lines"].copy()
        newline = "\r\n" if "\r\n" in text else "\n"
        replacements: list[tuple[int, int, list[str]]] = []
        for key, value in updates.items():
            if key == "route":
                if (
                    not isinstance(value, str)
                    or not value.lstrip().startswith("#")
                    or not all(line.strip() for line in value.splitlines())
                ):
                    raise ScientificEditError("gaussian_route_parameter_invalid")
                replacements.append(
                    (
                        original["route_start"],
                        original["route_end"],
                        [line + newline for line in value.splitlines()],
                    )
                )
            elif key in {"charge", "multiplicity"}:
                continue
            elif isinstance(key, str) and re.fullmatch(r"%[A-Za-z][A-Za-z0-9_]*", key):
                if not isinstance(value, (str, int, float)) or any(
                    char in str(value) for char in "\r\n\0"
                ):
                    raise ScientificEditError("gaussian_link0_parameter_invalid")
                matches = [
                    index
                    for index, line in enumerate(lines[: original["route_start"]])
                    if re.match(r"\s*" + re.escape(key) + r"\s*=", line, re.IGNORECASE)
                ]
                if len(matches) > 1:
                    raise ScientificEditError("duplicate_gaussian_link0_requires_raw_edit")
                rendered = f"{key}={value}{newline}"
                replacements.append(
                    (matches[0], matches[0] + 1, [rendered])
                    if matches
                    else (original["route_start"], original["route_start"], [rendered])
                )
            else:
                raise ScientificEditError("gaussian_parameter_key_not_supported")
        if "charge" in updates or "multiplicity" in updates:
            if not original.get("charge"):
                raise ScientificEditError("gaussian_charge_multiplicity_not_explicit")
            charge = updates.get("charge", original["charge"][0])
            multiplicity = updates.get("multiplicity", original["charge"][1])
            if type(charge) is not int or type(multiplicity) is not int or multiplicity < 1:
                raise ScientificEditError("gaussian_charge_multiplicity_invalid")
            index = original["charge_index"]
            replacements.append((index, index + 1, [f"{charge} {multiplicity}{newline}"]))
        for start, end, replacement in sorted(
            replacements, key=lambda item: (item[0], item[1]), reverse=True
        ):
            lines[start:end] = replacement
        output = "".join(lines).encode()
        self.read_parameters(path, output)
        return output


def _container(text: str) -> dict[str, Any]:
    from ase.units import Bohr

    lines = text.splitlines(keepends=True)
    first_link = next(
        (index for index, line in enumerate(lines) if line.strip().lower() == "--link1--"),
        len(lines),
    )
    route_start = next(
        (index for index, line in enumerate(lines[:first_link]) if line.lstrip().startswith("#")),
        None,
    )
    if route_start is None:
        raise ScientificEditError("gaussian_route_section_not_found")
    route_end = route_start
    while route_end < first_link and lines[route_end].strip():
        route_end += 1
    route = "".join(lines[route_start:route_end]).rstrip("\r\n")
    unit_match = re.search(r"\bunits\s*=\s*(?:\(([^)]*)\)|([a-z]+))", route, re.IGNORECASE)
    unit, factor = "angstrom", 1.0
    blockers = []
    if unit_match:
        setting = (unit_match.group(1) or unit_match.group(2)).lower()
        if re.search(r"\b(?:au|bohr)\b", setting):
            unit, factor = "bohr", Bohr
        elif not re.search(r"\bangstroms?\b", setting):
            blockers.append("gaussian_coordinate_units_not_supported")
    result: dict[str, Any] = {
        "lines": lines,
        "route_start": route_start,
        "route_end": route_end,
        "route": route,
        "unit": unit,
        "unit_factor": factor,
        "link1_count": sum(line.strip().lower() == "--link1--" for line in lines),
        "blockers": blockers,
    }
    if re.search(
        r"\bgeom\s*=\s*(?:\([^)]*\b(?:allcheck|check)\b|(?:allcheck|check)\b)", route, re.IGNORECASE
    ):
        blockers.append("gaussian_checkpoint_geometry_has_no_editable_cartesian_block")
        return result
    cursor = route_end + 1
    while cursor < first_link and not lines[cursor].strip():
        cursor += 1
    while cursor < first_link and lines[cursor].strip():
        cursor += 1
    while cursor < first_link and not lines[cursor].strip():
        cursor += 1
    charge = _CHARGE.fullmatch(lines[cursor].rstrip("\r\n")) if cursor < first_link else None
    if charge is None:
        blockers.append("gaussian_charge_multiplicity_block_not_recognized")
        return result
    result.update({"charge": (int(charge.group(1)), int(charge.group(2))), "charge_index": cursor})
    start = cursor + 1
    end = start
    while end < first_link and lines[end].strip():
        end += 1
    result["geometry"] = (start, end)
    if start == end or any(not _ATOM.fullmatch(line.rstrip("\r\n")) for line in lines[start:end]):
        blockers.append("gaussian_geometry_requires_plain_cartesian_atom_rows")
    return result


def _atoms(container: Mapping[str, Any]) -> Any:
    import numpy as np
    from ase.data import atomic_numbers, chemical_symbols
    from ase.io.xyz import read_xyz

    start, end = container["geometry"]
    rows = []
    try:
        for line in container["lines"][start:end]:
            matched = _ATOM.fullmatch(line.rstrip("\r\n"))
            if matched is None:
                raise ValueError("unsupported atom row")
            label = matched.group(1)
            symbol = chemical_symbols[int(label)] if label.isdigit() else label
            if symbol not in atomic_numbers:
                raise ValueError("unknown atom")
            rows.append(
                symbol
                + " "
                + " ".join(
                    matched.group(index).replace("D", "E").replace("d", "e") for index in (2, 3, 4)
                )
            )
        atoms = next(
            cast(Any, read_xyz)(io.StringIO(f"{len(rows)}\n\n" + "\n".join(rows) + "\n"), index=slice(None))
        )
        atoms.positions *= container["unit_factor"]
        if not np.isfinite(atoms.positions).all():
            raise ValueError("non-finite geometry")
    except (ValueError, IndexError, KeyError, TypeError, StopIteration) as exc:
        raise ScientificEditError("gaussian_cartesian_geometry_parse_failed") from exc
    return atoms


def _text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScientificEditError("scientific_file_not_utf8") from exc
