"""Existing ML/MLIP input manifests and ASE-backed structure file editing."""

from __future__ import annotations

import json
from collections.abc import Mapping
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Any

from chem_compute_core.project_cif_io import read_cif_structure
from chem_compute_core.project_scientific import ScientificEditError
from chem_compute_core.project_structure_io import read_xyz_structure, write_xyz_structure


class MlWorkbenchAdapter:
    engine = "ml"

    def supports_structure(self, path: str, content: bytes) -> bool:
        return PurePosixPath(path).suffix.lower() in {".xyz", ".extxyz", ".cif"}

    def read_structure(self, path: str, content: bytes) -> dict[str, Any]:
        if PurePosixPath(path).suffix.lower() == ".cif":
            return read_cif_structure(self.engine, path, content)
        return read_xyz_structure(self.engine, path, content)

    def write_structure(self, path: str, content: bytes, geometry: Mapping[str, Any]) -> bytes:
        if PurePosixPath(path).suffix.lower() == ".cif":
            raise ScientificEditError(
                "cif_original_container_requires_explicit_candidate_conversion"
            )
        return write_xyz_structure(self.engine, path, content, geometry)

    def supports_parameters(self, path: str, content: bytes) -> bool:
        return PurePosixPath(path).suffix.lower() in {".json", ".yaml", ".yml"}

    def read_parameters(self, path: str, content: bytes) -> dict[str, Any]:
        raw = _text(content)
        data = _load(path, raw)
        is_json = PurePosixPath(path).suffix.lower() == ".json"
        return {
            "engine": self.engine,
            "path": path,
            "source_sha256": sha256(content).hexdigest(),
            "raw_text": raw,
            "fields": [
                {"key": key, "value": value, "editable": is_json} for key, value in data.items()
            ],
            "blockers": [],
            "metadata": {
                "adapter_version": "ml-manifest-workbench-v1",
                "defaults_applied": False,
                "validation_scope": "manifest_serialization_syntax",
                "training_support_inferred": False,
            },
        }

    def write_parameters(self, path: str, content: bytes, request: Mapping[str, Any]) -> bytes:
        if "raw_text" in request and "updates" in request:
            raise ScientificEditError("choose_raw_text_or_parameter_updates")
        if "raw_text" in request:
            if not isinstance(request["raw_text"], str):
                raise ScientificEditError("parameter_raw_text_invalid")
            _load(path, request["raw_text"])
            return request["raw_text"].encode()
        if PurePosixPath(path).suffix.lower() != ".json":
            raise ScientificEditError(
                "yaml_parameter_updates_require_raw_edit_to_preserve_comments"
            )
        updates = request.get("updates")
        if not isinstance(updates, Mapping) or not all(isinstance(key, str) for key in updates):
            raise ScientificEditError("parameter_updates_required")
        data = _load(path, _text(content))
        if not updates:
            return content
        data.update(updates)
        try:
            output = (
                json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"
            ).encode()
            if _load(path, output.decode()) != data:
                raise ScientificEditError("ml_manifest_round_trip_mismatch")
        except (TypeError, ValueError) as exc:
            raise ScientificEditError("ml_manifest_parameter_invalid") from exc
        return output


def _load(path: str, raw: str) -> dict[str, Any]:
    try:
        if PurePosixPath(path).suffix.lower() == ".json":
            data = json.loads(
                raw, object_pairs_hook=_unique_pairs, parse_constant=_invalid_constant
            )
        else:
            import yaml

            try:
                data = yaml.safe_load(raw)
            except yaml.YAMLError as exc:
                raise ScientificEditError("ml_manifest_parameters_parse_failed") from exc
        if not isinstance(data, dict) or not all(isinstance(key, str) for key in data):
            raise ValueError("manifest must be an object")
    except (TypeError, ValueError) as exc:
        raise ScientificEditError("ml_manifest_parameters_parse_failed") from exc
    return data


def _unique_pairs(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate manifest key")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("non-finite manifest value")


def _text(content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScientificEditError("scientific_file_not_utf8") from exc
