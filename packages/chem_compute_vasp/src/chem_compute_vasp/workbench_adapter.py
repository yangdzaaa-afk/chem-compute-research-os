"""Loss-preserving project edits around ASE POSCAR and pymatgen INCAR IO."""

from __future__ import annotations

import io
import json
import math
import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any, cast

from chem_compute_core.project_cif_io import read_cif_structure
from chem_compute_core.project_constraints import apply_geometry_constraints, constraints_from_ase
from chem_compute_core.project_scientific import (
    ScientificEditError,
    checked_geometry,
    require_fixed_sites,
    same_geometry,
    source_site_ids,
    structure_capabilities,
    structure_dto,
)

_VERSION = "vasp-workbench-v1"
_UNITS = {"ENCUT": "eV", "SIGMA": "eV", "EDIFF": "eV"}
_TAG = re.compile(r"^[A-Za-z][A-Za-z0-9_]*$")
_ASSIGNMENT = re.compile(r"(?:^|;)[ \t]*([A-Za-z][A-Za-z0-9_]*)[ \t]*=[ \t]*([^;#!\r\n]*)")


class VaspWorkbenchAdapter:
    engine = "vasp"

    def supports_structure(self, path: str, content: bytes) -> bool:
        name = PurePosixPath(path).name.upper()
        return (
            name in {"POSCAR", "CONTCAR"}
            or name.startswith(("POSCAR.", "CONTCAR."))
            or PurePosixPath(path).suffix.lower() in {".vasp", ".poscar"}
            or PurePosixPath(path).suffix.lower() == ".cif"
        )

    def read_structure(self, path: str, content: bytes) -> dict[str, Any]:
        if PurePosixPath(path).suffix.lower() == ".cif":
            return read_cif_structure(self.engine, path, content)
        atoms, lines, layout = _read_poscar(content)
        tail = "".join(lines[layout["start"] + len(atoms) :])
        extra, blockers = _extra_metadata(atoms, tail)
        identifiers = source_site_ids(content, len(atoms))
        constraints = constraints_from_ase(atoms, identifiers)
        for item in constraints:
            item["basis"] = "fractional"
        return structure_dto(
            engine=self.engine,
            path=path,
            content=content,
            format="vasp",
            symbols=atoms.get_chemical_symbols(),
            positions=atoms.positions.tolist(),
            cell=atoms.cell.array.tolist(),
            pbc=atoms.pbc.tolist(),
            blockers=blockers,
            constraints=constraints,
            capabilities=structure_capabilities(
                {
                    "coordinates": True,
                    "cell": "poscar_cell_change_with_extra_blocks_requires_explicit_mapping"
                    if tail.strip()
                    else True,
                    "elements": "species_and_potential_mapping_requires_new_candidate",
                    "atom_count": "per_atom_parameters_require_new_candidate",
                    "constraints": True,
                },
                blockers=blockers,
                precision={"coordinates": 1e-9, "cell": 1e-9},
                requires_regeneration={
                    "coordinates": ["input_bundle_check"],
                    "cell": ["input_bundle_check", "kpoints", "restart_files"],
                    "constraints": ["constraint_dependent_checks"],
                },
                save_formats=("vasp", "cif", "extxyz", "xyz"),
                conversion_blockers=[],
            ),
            metadata={
                "adapter_version": _VERSION,
                "source_coordinates": layout["coordinates"],
                "source_scale": layout["scale"],
                "constraints": _plain([constraint.todict() for constraint in atoms.constraints]),
                "selective_dynamics": layout["selective_dynamics"],
                "site_suffixes": [
                    _suffix(line, 3)
                    for line in lines[layout["start"] : layout["start"] + len(atoms)]
                ],
                "extra_blocks_bytes": len(tail.encode("utf-8")),
                "extra_blocks_sha256": sha256(tail.encode("utf-8")).hexdigest(),
                "site_mapping_policy": "fixed_order_and_elements",
                **extra,
            },
        )

    def write_structure(self, path: str, content: bytes, geometry: Mapping[str, Any]) -> bytes:
        if PurePosixPath(path).suffix.lower() == ".cif":
            original = self.read_structure(path, content)
            proposed = checked_geometry(geometry)
            require_fixed_sites(original, proposed)
            if same_geometry(original, proposed):
                return content
            raise ScientificEditError(
                "cif_original_container_requires_explicit_candidate_conversion"
            )
        import numpy as np
        from ase.io.vasp import write_vasp

        proposed = checked_geometry(geometry)
        original = self.read_structure(path, content)
        proposed.setdefault("constraints", original["constraints"])
        require_fixed_sites(original, proposed)
        if same_geometry(original, proposed):
            return content
        if original["blockers"]:
            raise ScientificEditError("poscar_geometry_edit_blocked", blockers=original["blockers"])
        if proposed["pbc"] != [True, True, True]:
            raise ScientificEditError("poscar_requires_three_periodic_directions")
        if abs(float(np.linalg.det(proposed["cell"]))) < 1e-12:
            raise ScientificEditError("poscar_cell_is_singular")
        atoms, lines, layout = _read_poscar(content)
        if any(
            item["basis"] != "fractional" and not all(item["mask"])
            for item in proposed["constraints"]
        ):
            raise ScientificEditError("poscar_constraints_require_fractional_components")
        apply_geometry_constraints(atoms, proposed["constraints"], proposed["site_ids"])
        cell_changed = not np.allclose(atoms.cell.array, proposed["cell"], atol=1e-12, rtol=0)
        tail = "".join(lines[layout["start"] + len(atoms) :])
        if cell_changed and tail.strip():
            raise ScientificEditError(
                "poscar_cell_change_with_extra_blocks_requires_explicit_mapping"
            )
        atoms.set_cell(proposed["cell"], scale_atoms=False)
        atoms.set_positions(proposed["positions"], apply_constraint=False)
        buffer = io.StringIO()
        try:
            write_vasp(buffer, atoms, direct=True, sort=False, vasp5=True)
        except (TypeError, ValueError, RuntimeError) as exc:
            raise ScientificEditError("poscar_geometry_cannot_be_written_losslessly") from exc
        generated = buffer.getvalue().splitlines(keepends=True)
        generated_layout = _layout(generated)
        constraints_changed = proposed["constraints"] != original["constraints"]
        if cell_changed:
            lines[1] = _replace_tokens(lines[1], ["1.0"], len(layout["scale"]))
            for index in range(2, 5):
                lines[index] = _replace_tokens(lines[index], generated[index].split()[:3], 3)
        lines[layout["mode"]] = _replace_tokens(lines[layout["mode"]], ["Direct"], 1)
        for index in range(len(atoms)):
            coordinate_line = generated[generated_layout["start"] + index]
            original_index = layout["start"] + index
            lines[original_index] = _replace_tokens(
                lines[original_index], coordinate_line.split()[:3], 3
            )
            if constraints_changed:
                tokens = list(re.finditer(r"\S+", lines[original_index]))
                flags = (
                    generated[generated_layout["start"] + index].split()[3:6]
                    if proposed["constraints"]
                    else ["T", "T", "T"]
                )
                if layout["selective_dynamics"]:
                    lines[original_index] = (
                        lines[original_index][: tokens[3].start()]
                        + " ".join(flags)
                        + lines[original_index][tokens[5].end() :]
                    )
                else:
                    lines[original_index] = (
                        lines[original_index][: tokens[2].end()]
                        + " "
                        + " ".join(flags)
                        + lines[original_index][tokens[2].end() :]
                    )
        if constraints_changed and not layout["selective_dynamics"]:
            newline = "\r\n" if "\r\n" in content.decode() else "\n"
            lines.insert(layout["mode"], "Selective dynamics" + newline)
        output = "".join(lines).encode("utf-8")
        reread = self.read_structure(path, output)
        reread_for_comparison = {
            **reread,
            "constraints": [
                {**item, "site_id": proposed["site_ids"][reread["site_ids"].index(item["site_id"])]}
                for item in reread["constraints"]
            ],
        }
        if not same_geometry(reread_for_comparison, proposed, atol=1e-9):
            raise ScientificEditError("poscar_geometry_round_trip_mismatch")
        for field in (
            "extra_blocks_sha256",
            "velocities_angstrom_per_fs",
        ):
            if reread["metadata"][field] != original["metadata"][field]:
                raise ScientificEditError("poscar_metadata_round_trip_mismatch")
        if not constraints_changed and any(
            reread["metadata"][field] != original["metadata"][field]
            for field in ("constraints", "selective_dynamics", "site_suffixes")
        ):
            raise ScientificEditError("poscar_metadata_round_trip_mismatch")
        return output

    def supports_parameters(self, path: str, content: bytes) -> bool:
        name = PurePosixPath(path).name.upper()
        return name == "INCAR" or name.startswith("INCAR.") or name.endswith(".INCAR")

    def read_parameters(self, path: str, content: bytes) -> dict[str, Any]:
        raw = _text(content)
        settings = _incar(raw)
        return {
            "engine": self.engine,
            "path": path,
            "source_sha256": sha256(content).hexdigest(),
            "raw_text": raw,
            "fields": [
                {
                    "key": key,
                    "value": value,
                    "editable": True,
                    **_parameter_unit(key, settings),
                }
                for key, value in settings.items()
            ],
            "blockers": [],
            "metadata": {"adapter_version": _VERSION, "defaults_applied": False},
        }

    def write_parameters(self, path: str, content: bytes, request: Mapping[str, Any]) -> bytes:
        from pymatgen.io.vasp.inputs import Incar

        if "raw_text" in request and "updates" in request:
            raise ScientificEditError("choose_raw_text_or_parameter_updates")
        if "raw_text" in request:
            if not isinstance(request["raw_text"], str):
                raise ScientificEditError("parameter_raw_text_invalid")
            _incar(request["raw_text"])
            return request["raw_text"].encode("utf-8")
        updates = request.get("updates")
        if not isinstance(updates, Mapping):
            raise ScientificEditError("parameter_updates_required")
        text = _text(content)
        original = _incar(text)
        replacements = []
        appended = []
        expected = dict(original)
        for key, value in updates.items():
            if not isinstance(key, str) or not _TAG.fullmatch(key):
                raise ScientificEditError("incar_parameter_key_invalid")
            key = key.upper()
            try:
                encoded = Incar({key: value}).get_str().strip().split("=", 1)[1].strip()
                expected[key] = _incar(f"{key} = {encoded}")[key]
            except (TypeError, ValueError, IndexError, KeyError) as exc:
                raise ScientificEditError("incar_parameter_value_invalid") from exc
            spans = [span for span in _assignment_spans(text) if span[0] == key]
            if len(spans) > 1:
                raise ScientificEditError("duplicate_incar_parameter_requires_raw_edit")
            if spans:
                _, start, end = spans[0]
                replacements.append((start, end, encoded))
            else:
                appended.append(f"{key} = {encoded}")
        for start, end, replacement in sorted(replacements, reverse=True):
            text = text[:start] + replacement + text[end:]
        if appended:
            newline = "\r\n" if "\r\n" in text else "\n"
            text += (
                ("" if not text or text.endswith("\n") else newline)
                + newline.join(appended)
                + newline
            )
        if _incar(text) != expected:
            raise ScientificEditError("incar_parameters_round_trip_mismatch")
        return text.encode("utf-8")


def _read_poscar(content: bytes) -> tuple[Any, list[str], dict[str, Any]]:
    from ase.io.vasp import read_vasp_configuration

    text = _text(content)
    lines = text.splitlines(keepends=True)
    try:
        layout = _layout(lines)
        atoms = cast(Any, read_vasp_configuration)(io.StringIO(text))
        if not len(atoms) or len(lines) < layout["start"] + len(atoms):
            raise ValueError("incomplete POSCAR")
        if not all(math.isfinite(float(value)) for value in atoms.positions.flat) or not all(
            math.isfinite(float(value)) for value in atoms.cell.array.flat
        ):
            raise ValueError("non-finite POSCAR")
        if layout["selective_dynamics"]:
            for line in lines[layout["start"] : layout["start"] + len(atoms)]:
                if len(line.split()) < 6 or any(
                    flag not in {"T", "F"} for flag in line.split()[3:6]
                ):
                    raise ScientificEditError("poscar_selective_dynamics_flags_not_supported")
    except ScientificEditError:
        raise
    except (IndexError, TypeError, ValueError, AttributeError, OSError, RuntimeError) as exc:
        raise ScientificEditError("poscar_structure_parse_failed") from exc
    return atoms, lines, layout


def _layout(lines: list[str]) -> dict[str, Any]:
    from ase.io.vasp import parse_poscar_scaling_factor

    count_index = 5
    try:
        int(lines[count_index].split()[0])
    except ValueError:
        count_index += 1
    mode = count_index + 1
    selective = lines[mode].lstrip().lower().startswith("s")
    if selective:
        mode += 1
    return {
        "start": mode + 1,
        "mode": mode,
        "coordinates": "cartesian" if lines[mode].lstrip()[0].lower() in {"c", "k"} else "direct",
        "selective_dynamics": selective,
        "scale": parse_poscar_scaling_factor(lines[1]).tolist(),
    }


def _replace_tokens(line: str, values: list[str], count: int) -> str:
    tokens = list(re.finditer(r"\S+", line))
    if len(tokens) < count:
        raise ScientificEditError("poscar_container_tokens_invalid")
    return line[: tokens[0].start()] + "  ".join(values) + line[tokens[count - 1].end() :]


def _suffix(line: str, count: int) -> str:
    tokens = list(re.finditer(r"\S+", line))
    return line[tokens[count - 1].end() :] if len(tokens) >= count else ""


def _text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScientificEditError("scientific_file_not_utf8") from exc


def _incar(raw: str) -> dict[str, Any]:
    from pymatgen.io.vasp.inputs import Incar

    try:
        return dict(Incar.from_str(raw))
    except (TypeError, ValueError, IndexError) as exc:
        raise ScientificEditError("incar_parameters_parse_failed") from exc


def _assignment_spans(text: str) -> list[tuple[str, int, int]]:
    spans = []
    offset = 0
    for line in text.splitlines(keepends=True):
        body = re.split(r"[#!]", line, maxsplit=1)[0]
        for match in _ASSIGNMENT.finditer(body):
            value = match.group(2)
            spans.append(
                (
                    match.group(1).upper(),
                    offset + match.start(2),
                    offset + match.start(2) + len(value.rstrip()),
                )
            )
        offset += len(line)
    return spans


def _plain(value: Any) -> Any:
    return json.loads(json.dumps(value, default=lambda item: item.tolist()))


def _parameter_unit(key: str, settings: Mapping[str, Any]) -> dict[str, str]:
    if key in _UNITS:
        return {"unit": _UNITS[key]}
    if key == "POTIM":
        ibrion = settings.get("IBRION")
        if ibrion == 0:
            return {"unit": "fs"}
        if ibrion in {5, 6}:
            return {"unit": "angstrom"}
        return {"description": "POTIM semantics depend on the explicitly selected IBRION"}
    if key == "EDIFFG" and isinstance(settings[key], (int, float)):
        return {"unit": "eV/angstrom" if settings[key] < 0 else "eV"}
    return {}


def _extra_metadata(atoms: Any, tail: str) -> tuple[dict[str, Any], list[str]]:
    from ase.io.vasp import read_velocities_if_present
    from ase.units import Ang, fs

    metadata: dict[str, Any] = {"velocities_angstrom_per_fs": None}
    if not tail.strip():
        return metadata, []
    stream = io.StringIO(tail)
    mode = stream.readline().strip().lower()
    if mode.startswith("l"):
        return metadata, ["poscar_lattice_velocity_edit_requires_explicit_state_mapping"]
    if mode and not mode.startswith(("c", "k")):
        return metadata, ["poscar_extra_block_semantics_not_supported_for_geometry_edit"]
    try:
        velocities = read_velocities_if_present(stream, len(atoms))
        if (
            velocities is None
            or stream.read().strip()
            or not all(math.isfinite(float(value)) for value in velocities.flat)
        ):
            raise ValueError("unrecognized or state-dependent POSCAR extra block")
        metadata["velocities_angstrom_per_fs"] = (velocities * (fs / Ang)).tolist()
    except (ValueError, IndexError, AssertionError, TypeError):
        return metadata, ["poscar_extra_block_semantics_not_supported_for_geometry_edit"]
    return metadata, []
