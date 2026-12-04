"""GRO metadata-preserving geometry and MDP text parameter adapters.

These edits invalidate a prepared TPR.  They do not constitute grompp or a
system builder; the existing MD preparation path must rebind compiled inputs.
"""

from __future__ import annotations

import configparser
import io
import re
from collections.abc import Mapping
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any

from chem_compute_core.project_scientific import (
    ScientificEditError,
    checked_geometry,
    require_fixed_sites,
    same_geometry,
    structure_capabilities,
    structure_dto,
)


class MdWorkbenchAdapter:
    engine = "md"

    def supports_structure(self, path: str, content: bytes) -> bool:
        return PurePosixPath(path).suffix.lower() == ".gro"

    def read_structure(self, path: str, content: bytes) -> dict[str, Any]:
        from ase.data import atomic_numbers

        atoms, lines = _gro(content)
        atomtypes = atoms.get_array("atomtypes").tolist()
        trusted_elements = all(name in atomic_numbers for name in atomtypes)
        scientific_warnings = (
            [] if trusted_elements else ["gro_element_inference_requires_explicit_topology_mapping"]
        )
        capabilities = structure_capabilities(
            {
                "coordinates": True,
                "cell": True,
                "elements": "gro_elements_require_topology_mapping_and_tpr_recompile",
                "atom_count": "gro_atom_count_requires_topology_mapping_and_tpr_recompile",
                "constraints": "gro_constraints_belong_to_topology_not_geometry",
            },
            precision={"coordinates": 0.01, "cell": 0.0001},
            requires_regeneration={"coordinates": ["tpr_recompile"], "cell": ["tpr_recompile"]},
            save_formats=("gro", "extxyz", "xyz", "vasp", "cif"),
        )
        if not trusted_elements:
            for format in capabilities["save_formats"]:
                if format["format"] != "gro":
                    format.update(
                        supported=False, reason="explicit_topology_element_mapping_required"
                    )
        result = structure_dto(
            engine=self.engine,
            path=path,
            content=content,
            format="gro",
            symbols=atoms.get_chemical_symbols(),
            positions=atoms.positions.tolist(),
            cell=atoms.cell.array.tolist(),
            pbc=atoms.pbc.tolist(),
            capabilities=capabilities,
            metadata={
                "adapter_version": "md-workbench-v1",
                "source_length_unit": "nm",
                "coordinate_resolution_angstrom": 0.01,
                "requires_tpr_recompile": True,
                "element_identity_trusted": trusted_elements,
                "element_mapping_status": "literal_element_atom_names"
                if trusted_elements
                else "unverified_atom_name_inference",
                "scientific_warnings": scientific_warnings,
                "atomtypes": atomtypes,
                "residue_names": atoms.get_array("residuenames").tolist(),
                "residue_numbers": atoms.get_array("residuenumbers").tolist(),
                "has_velocities": atoms.has("momenta"),
                "atom_prefixes": [line[:20] for line in lines[2:-1]],
                "atom_suffixes": [line[44:] for line in lines[2:-1]],
            },
        )
        result["warnings"] = scientific_warnings
        return result

    def write_structure(self, path: str, content: bytes, geometry: Mapping[str, Any]) -> bytes:
        import numpy as np
        from ase.io.gromacs import write_gromacs

        original = self.read_structure(path, content)
        proposed = checked_geometry(geometry)
        if proposed.get("constraints"):
            raise ScientificEditError("gro_constraints_belong_to_topology_not_geometry")
        require_fixed_sites(original, proposed)
        if same_geometry(original, proposed):
            return content
        if original["blockers"]:
            raise ScientificEditError("gro_geometry_edit_blocked", blockers=original["blockers"])
        if proposed["pbc"] != original["pbc"]:
            raise ScientificEditError("gro_periodicity_change_requires_explicit_system_mapping")
        if any(proposed["pbc"]) and abs(float(np.linalg.det(proposed["cell"]))) < 1e-12:
            raise ScientificEditError("gro_cell_is_singular")
        atoms, lines = _gro(content)
        atoms.set_cell(proposed["cell"], scale_atoms=False)
        atoms.set_positions(proposed["positions"], apply_constraint=False)
        buffer = io.StringIO()
        write_gromacs(buffer, atoms)
        generated = buffer.getvalue().splitlines(keepends=True)
        for index in range(len(atoms)):
            lines[index + 2] = (
                lines[index + 2][:20] + generated[index + 2][20:44] + lines[index + 2][44:]
            )
        if not np.allclose(original["cell"], proposed["cell"], atol=1e-12, rtol=0):
            lines[-1] = generated[-1]
        output = "".join(lines).encode()
        reread = self.read_structure(path, output)
        if not same_geometry(reread, proposed, atol=1e-8):
            raise ScientificEditError("gro_precision_cannot_represent_requested_geometry")
        for field in (
            "atom_prefixes",
            "atom_suffixes",
            "atomtypes",
            "residue_names",
            "residue_numbers",
        ):
            if reread["metadata"][field] != original["metadata"][field]:
                raise ScientificEditError("gro_metadata_round_trip_mismatch")
        return output

    def supports_parameters(self, path: str, content: bytes) -> bool:
        return PurePosixPath(path).suffix.lower() == ".mdp"

    def read_parameters(self, path: str, content: bytes) -> dict[str, Any]:
        raw = _text(content)
        values = _mdp(raw)
        units = {"dt": "ps", "ref-t": "K", "ref-p": "bar"}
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
                    **({"unit": units[key]} if key in units else {}),
                }
                for key, value in values.items()
            ],
            "blockers": [],
            "metadata": {
                "adapter_version": "md-workbench-v1",
                "defaults_applied": False,
                "validation_scope": "mdp_assignment_syntax",
                "requires_tpr_recompile": True,
            },
        }

    def write_parameters(self, path: str, content: bytes, request: Mapping[str, Any]) -> bytes:
        if "raw_text" in request and "updates" in request:
            raise ScientificEditError("choose_raw_text_or_parameter_updates")
        if "raw_text" in request:
            if not isinstance(request["raw_text"], str):
                raise ScientificEditError("parameter_raw_text_invalid")
            _mdp(request["raw_text"])
            return request["raw_text"].encode()
        updates = request.get("updates")
        if not isinstance(updates, Mapping):
            raise ScientificEditError("parameter_updates_required")
        text = _text(content)
        lines = text.splitlines(keepends=True)
        expected = _mdp(text)
        newline = "\r\n" if "\r\n" in text else "\n"
        for key, value in updates.items():
            if (
                not isinstance(key, str)
                or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_-]*", key)
                or not isinstance(value, (str, int, float))
                or any(character in str(value) for character in "\r\n\0;")
            ):
                raise ScientificEditError("mdp_parameter_invalid")
            normalized = key.lower()
            matches = [
                (
                    index,
                    re.match(
                        r"(\s*" + re.escape(key) + r"\s*=\s*)([^;\r\n]*)(.*)", line, re.IGNORECASE
                    ),
                )
                for index, line in enumerate(lines)
            ]
            matches = [(index, match) for index, match in matches if match]
            if len(matches) > 1:
                raise ScientificEditError("duplicate_mdp_parameter_requires_raw_edit")
            if matches:
                index, match = matches[0]
                assert match is not None
                body = match.group(2)
                lines[index] = (
                    match.group(1)
                    + str(value)
                    + body[len(body.rstrip()) :]
                    + match.group(3)
                    + (newline if lines[index].endswith("\n") else "")
                )
            else:
                if lines and not lines[-1].endswith("\n"):
                    lines[-1] += newline
                lines.append(f"{key} = {value}{newline}")
            expected[normalized] = str(value)
        output = "".join(lines)
        if _mdp(output) != expected:
            raise ScientificEditError("mdp_parameter_round_trip_mismatch")
        return output.encode()


def _gro(content: bytes) -> tuple[Any, list[str]]:
    import numpy as np
    from ase.io.gromacs import read_gromacs

    text = _text(content)
    lines = text.splitlines(keepends=True)
    try:
        count = int(lines[1])
        if len(lines) != count + 3 or count < 1:
            raise ValueError("GRO must have one complete frame")
        atoms = read_gromacs(io.StringIO(text))
        if (
            len(atoms) != count
            or not np.isfinite(atoms.positions).all()
            or not np.isfinite(atoms.cell.array).all()
        ):
            raise ValueError("invalid GRO geometry")
    except (ValueError, IndexError, TypeError, RuntimeError) as exc:
        raise ScientificEditError("gro_structure_parse_failed") from exc
    return atoms, lines


def _mdp(text: str) -> dict[str, str]:
    parser = configparser.ConfigParser(
        interpolation=None, delimiters=("=",), inline_comment_prefixes=(";",), strict=False
    )
    try:
        parser.read_string("[mdp]\n" + text)
        return dict(parser["mdp"])
    except configparser.Error as exc:
        raise ScientificEditError("mdp_parameters_parse_failed") from exc


def _text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScientificEditError("scientific_file_not_utf8") from exc
