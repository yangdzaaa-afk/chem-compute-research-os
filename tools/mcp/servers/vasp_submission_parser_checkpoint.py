"""Portable, read-only checkpoint for a completed local VASP parse.

The checkpoint is an integrity envelope around an already returned parser
package.  It is deliberately not a source locator: inspecting it does not
open a project database, read files, invoke a parser, or grant read scope.
"""

from __future__ import annotations

import json
from copy import deepcopy
from typing import Any, Literal

from chem_compute_core.contracts import ParserReceipt
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from pydantic import BaseModel, ConfigDict, Field, model_validator

_FILES = ("OUTCAR", "vasprun.xml", "CONTCAR", "POSCAR")
_VERSION = "chem.compute.vasp-submission-parser-checkpoint.v2"
_REF_FIELDS = {
    "materialization_id",
    "record_sha256",
    "archive_id",
    "archive_record_sha256",
    "archive_checkpoint_sha256",
    "directory_identity",
    "file_identity",
    "sha256",
    "byte_size",
}


class VaspMaterializationRef(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    materialization_id: str = Field(pattern=r"^artifact-materialization\.[0-9a-f]{64}$")
    record_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    archive_id: str = Field(pattern=r"^artifact-archive\.[0-9a-f]{64}$")
    archive_record_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    archive_checkpoint_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    directory_identity: list[Any] = Field(min_length=1)
    file_identity: list[Any] = Field(min_length=1)
    sha256: str = Field(pattern="^[0-9a-f]{64}$")
    byte_size: int = Field(strict=True, ge=0)


class VaspParserCheckpoint(BaseModel):
    """Hash-pinned parse output suitable for caller-retained persistence."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_VERSION] = _VERSION
    source_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    collection_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    materialized_source_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    parser_package: dict[str, Any]
    parser_receipt: dict[str, Any]
    parser_receipt_ref: dict[str, Any]
    parse_sha256: str = Field(pattern="^[0-9a-f]{64}$")
    materialization_refs: dict[str, VaspMaterializationRef] = Field(
        json_schema_extra={"required": list(_FILES), "propertyNames": {"enum": list(_FILES)}}
    )
    replay_request: dict[str, Any] = Field(
        json_schema_extra={
            "properties": {
                "parse_source": {"const": "materialized"},
                "expected_parse_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
                "materialized_source_sha256": {"type": "string", "pattern": "^[0-9a-f]{64}$"},
            },
            "required": [
                "parse_source",
                "expected_parse_sha256",
                "materialized_source_sha256",
            ],
            "additionalProperties": False,
        }
    )
    checkpoint_sha256: str = Field(pattern="^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_checkpoint(self) -> VaspParserCheckpoint:
        if set(self.materialization_refs) != set(_FILES):
            raise ValueError("VASP parser checkpoint requires exactly four materialization refs")
        for name, reference in self.materialization_refs.items():
            fields = reference.model_dump(mode="python")
            if set(fields) != _REF_FIELDS:
                raise ValueError(f"VASP parser checkpoint reference fields invalid for {name}")
            if not fields["materialization_id"].startswith("artifact-materialization."):
                raise ValueError("VASP parser checkpoint materialization ID invalid")
            if not fields["archive_id"].startswith("artifact-archive."):
                raise ValueError("VASP parser checkpoint archive ID invalid")
            for field in (
                "record_sha256",
                "archive_record_sha256",
                "archive_checkpoint_sha256",
                "sha256",
            ):
                value = fields[field]
                if len(value) != 64 or any(
                    character not in "0123456789abcdef" for character in value
                ):
                    raise ValueError("VASP parser checkpoint reference digest invalid")
            if fields["byte_size"] < 0:
                raise ValueError("VASP parser checkpoint byte size invalid")
            if (
                len(fields["directory_identity"]) != 2
                or any(type(item) is not int or item < 0 for item in fields["directory_identity"])
                or len(fields["file_identity"]) != 7
                or any(type(item) is not int or item < 0 for item in fields["file_identity"])
            ):
                raise ValueError("VASP parser checkpoint file identity invalid")
        if self.parser_package.get("output_directory") is not None:
            raise ValueError("VASP parser checkpoint cannot retain a temporary output directory")
        _reject_path_keys(self.parser_package)
        receipt = ParserReceipt.model_validate_json(
            json.dumps(self.parser_receipt, ensure_ascii=True), strict=True
        )
        if receipt.model_dump(mode="json") != self.parser_package.get("parser_receipt"):
            raise ValueError("VASP parser checkpoint receipt does not match parser package")
        if self.parser_receipt_ref != receipt.ref().model_dump(mode="json"):
            raise ValueError("VASP parser checkpoint receipt reference mismatch")
        expected_replay = {
            "parse_source": "materialized",
            "expected_parse_sha256": self.parse_sha256,
            "materialized_source_sha256": self.materialized_source_sha256,
        }
        if self.replay_request != expected_replay:
            raise ValueError("VASP parser checkpoint replay hash mismatch")
        expected_parse = parse_identity(
            source_sha256=self.source_sha256,
            collection_sha256=self.collection_sha256,
            parser_package=self.parser_package,
            materialized_source_sha256=self.materialized_source_sha256,
        )
        if expected_parse != self.parse_sha256:
            raise ValueError("VASP parser checkpoint parse identity mismatch")
        identity = self.model_dump(mode="json", exclude={"checkpoint_sha256"})
        if digest(identity) != self.checkpoint_sha256:
            raise ValueError("VASP parser checkpoint content hash mismatch")
        return self


def stable_parser_package(parser_package: dict[str, Any]) -> dict[str, Any]:
    """Remove observation time and temporary paths while retaining parser facts."""
    if not isinstance(parser_package, dict):
        raise ValueError("VASP parser checkpoint parser package must be an object")
    value = deepcopy(parser_package)
    value.pop("output_directory", None)
    provenance = value.get("provenance_event")
    if isinstance(provenance, dict):
        provenance.pop("occurred_at", None)
    _reject_path_keys(value)
    return value


def _reject_path_keys(value: Any) -> None:
    if isinstance(value, dict):
        for key, child in value.items():
            if key in {
                "output_directory",
                "project_root",
                "evidence_root",
                "state_database",
                "checkpoint_path",
                "receipt_path",
                "local_path",
            } or key.endswith(("_path", "_locator")):
                raise ValueError("VASP parser checkpoint cannot contain path locators")
            _reject_path_keys(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _reject_path_keys(child)


def stable_replay_request(
    replay_request: dict[str, Any],
    *,
    parse_sha256: str,
    materialized_source_sha256: str,
) -> dict[str, str]:
    """Reduce a full parser request to its path-free checkpoint identity."""
    if not isinstance(replay_request, dict):
        raise ValueError("VASP parser checkpoint replay request must be an object")
    if replay_request.get("parse_source") != "materialized":
        raise ValueError("VASP parser checkpoint replay must use materialized parsing")
    if replay_request.get("expected_parse_sha256") != parse_sha256:
        raise ValueError("VASP parser checkpoint replay hash mismatch")
    return {
        "parse_source": "materialized",
        "expected_parse_sha256": parse_sha256,
        "materialized_source_sha256": materialized_source_sha256,
    }


def parse_identity(
    *,
    source_sha256: str,
    collection_sha256: str,
    parser_package: dict[str, Any],
    materialized_source_sha256: str,
) -> str:
    return digest(
        {
            "version": "chem.compute.vasp-submission-parse.v1",
            "source_sha256": source_sha256,
            "collection_sha256": collection_sha256,
            "parser_package": parser_package,
            "materialized_source_sha256": materialized_source_sha256,
        }
    )


def issue_vasp_parser_checkpoint(result: dict[str, Any]) -> VaspParserCheckpoint:
    """Build a checkpoint from one completed materialized parse result."""
    required = (
        "source_sha256",
        "collection_sha256",
        "materialized_source_sha256",
        "parser_package",
        "parser_receipt",
        "parser_receipt_ref",
        "parse_sha256",
        "materialization_refs",
        "replay_request",
    )
    if not isinstance(result, dict):
        raise ValueError("VASP parser checkpoint source result must be an object")
    if result.get("status") != "parsed" or result.get("parser_input_source") != "materialized":
        raise ValueError("VASP parser checkpoint requires a completed materialized parse")
    if any(key not in result for key in required):
        raise ValueError("VASP parser checkpoint source result is incomplete")
    package = stable_parser_package(result["parser_package"])
    replay_request = stable_replay_request(
        result["replay_request"],
        parse_sha256=result["parse_sha256"],
        materialized_source_sha256=result["materialized_source_sha256"],
    )
    payload = {
        "schema_version": _VERSION,
        "source_sha256": result["source_sha256"],
        "collection_sha256": result["collection_sha256"],
        "materialized_source_sha256": result["materialized_source_sha256"],
        "parser_package": package,
        "parser_receipt": result["parser_receipt"],
        "parser_receipt_ref": result["parser_receipt_ref"],
        "parse_sha256": result["parse_sha256"],
        "materialization_refs": result["materialization_refs"],
        "replay_request": replay_request,
    }
    payload["checkpoint_sha256"] = digest(payload)
    return VaspParserCheckpoint.model_validate(payload, strict=True)


def inspect_vasp_parser_checkpoint(value: dict[str, Any]) -> VaspParserCheckpoint:
    """Validate a caller-retained checkpoint without any filesystem side effect."""
    return VaspParserCheckpoint.model_validate(deepcopy(value), strict=True)


__all__ = [
    "VaspParserCheckpoint",
    "inspect_vasp_parser_checkpoint",
    "issue_vasp_parser_checkpoint",
    "parse_identity",
    "stable_parser_package",
    "stable_replay_request",
]
