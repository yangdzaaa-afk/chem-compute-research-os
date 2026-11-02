"""Portable, read-only checkpoint for the seven-file ML VASP parser."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from typing import Any, Literal

from chem_compute_core.contracts import ParserReceipt
from chem_compute_core.durable_state import durable_state_payload_sha256 as digest
from pydantic import BaseModel, ConfigDict, Field, model_validator

_FILES = ("POSCAR", "INCAR", "KPOINTS", "POTCAR", "OUTCAR", "vasprun.xml", "CONTCAR")
_VERSION = "chem.compute.ml.vasp-parser-checkpoint.v1"
_HEX = r"^[0-9a-f]{64}$"
_RECEIPT_ID = r"^artifact\.materialization\.[0-9a-f]{64}$"


class MlMaterializationFact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    checkpoint_sha256: str = Field(pattern=_HEX)
    receipt_sha256: str = Field(pattern=_HEX)


class MlVaspParserCheckpoint(BaseModel):
    """Hash-pinned parser output with no filesystem locator or replay path."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    schema_version: Literal[_VERSION] = _VERSION
    task_id: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    execution_evidence_ref: str = Field(min_length=1)
    source_identity_sha256: str = Field(pattern=_HEX)
    collection_sha256: str = Field(pattern=_HEX)
    recovery_identity_sha256: str = Field(pattern=_HEX)
    materialization_receipt_ids: dict[str, str] = Field(
        json_schema_extra={"required": list(_FILES), "propertyNames": {"enum": list(_FILES)}}
    )
    materialization_facts: dict[str, MlMaterializationFact] = Field(
        json_schema_extra={"required": list(_FILES), "propertyNames": {"enum": list(_FILES)}}
    )
    parser_package: dict[str, Any]
    parser_package_sha256: str = Field(pattern=_HEX)
    parser_receipt: dict[str, Any]
    parser_receipt_ref: dict[str, Any]
    parse_sha256: str = Field(pattern=_HEX)
    stable_parse_identity_sha256: str = Field(pattern=_HEX)
    checkpoint_sha256: str = Field(pattern=_HEX)

    @model_validator(mode="after")
    def validate_checkpoint(self) -> MlVaspParserCheckpoint:
        if set(self.materialization_receipt_ids) != set(_FILES):
            raise ValueError("ML VASP parser checkpoint requires seven receipt IDs")
        if set(self.materialization_facts) != set(_FILES):
            raise ValueError("ML VASP parser checkpoint requires seven materialization facts")
        for name in _FILES:
            receipt_id = self.materialization_receipt_ids[name]
            if not isinstance(receipt_id, str) or re.fullmatch(_RECEIPT_ID, receipt_id) is None:
                raise ValueError("ML VASP parser checkpoint materialization receipt ID invalid")
        if "output_directory" in self.parser_package:
            raise ValueError("ML VASP parser checkpoint cannot retain output_directory")
        _reject_path_keys(self.parser_package)
        receipt = ParserReceipt.model_validate_json(
            json.dumps(self.parser_receipt, ensure_ascii=True), strict=True
        )
        if receipt.model_dump(mode="json") != self.parser_package.get("parser_receipt"):
            raise ValueError("ML VASP parser checkpoint receipt does not match package")
        if self.parser_receipt_ref != receipt.ref().model_dump(mode="json"):
            raise ValueError("ML VASP parser checkpoint receipt reference mismatch")
        if digest(self.parser_package) != self.parser_package_sha256:
            raise ValueError("ML VASP parser checkpoint parser package hash mismatch")
        stable_identity = stable_parse_identity(
            task_id=self.task_id,
            run_id=self.run_id,
            execution_evidence_ref=self.execution_evidence_ref,
            collection_sha256=self.collection_sha256,
            materialization_receipt_ids=self.materialization_receipt_ids,
            materialization_facts={
                name: value.model_dump(mode="json")
                for name, value in self.materialization_facts.items()
            },
            parser_package=self.parser_package,
            parser_receipt=self.parser_receipt,
            parser_receipt_ref=self.parser_receipt_ref,
            parse_sha256=self.parse_sha256,
        )
        if stable_identity != self.stable_parse_identity_sha256:
            raise ValueError("ML VASP parser checkpoint stable parse identity mismatch")
        source_identity = _source_identity(
            task_id=self.task_id,
            run_id=self.run_id,
            execution_evidence_ref=self.execution_evidence_ref,
            collection_sha256=self.collection_sha256,
            materialization_receipt_ids=self.materialization_receipt_ids,
            materialization_facts={
                name: value.model_dump(mode="json")
                for name, value in self.materialization_facts.items()
            },
        )
        if source_identity != self.source_identity_sha256:
            raise ValueError("ML VASP parser checkpoint source identity mismatch")
        recovery_identity = digest(
            {
                "version": _VERSION,
                "source_identity_sha256": self.source_identity_sha256,
                "collection_sha256": self.collection_sha256,
                "materialization_receipt_ids": self.materialization_receipt_ids,
                "materialization_facts": {
                    name: value.model_dump(mode="json")
                    for name, value in self.materialization_facts.items()
                },
            }
        )
        if recovery_identity != self.recovery_identity_sha256:
            raise ValueError("ML VASP parser checkpoint recovery identity mismatch")
        identity = self.model_dump(mode="json", exclude={"checkpoint_sha256"})
        if digest(identity) != self.checkpoint_sha256:
            raise ValueError("ML VASP parser checkpoint content hash mismatch")
        return self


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
                raise ValueError("ML VASP parser checkpoint cannot contain path locators")
            _reject_path_keys(child)
    elif isinstance(value, (list, tuple)):
        for child in value:
            _reject_path_keys(child)


def stable_parser_package(parser_package: dict[str, Any]) -> dict[str, Any]:
    """Copy parser facts while removing observation time and temporary path."""
    if not isinstance(parser_package, dict):
        raise ValueError("ML VASP parser package must be an object")
    value = deepcopy(parser_package)
    value.pop("output_directory", None)
    provenance = value.get("provenance_event")
    if isinstance(provenance, dict):
        provenance.pop("occurred_at", None)
    _reject_path_keys(value)
    return value


def _source_identity(
    *,
    task_id: str,
    run_id: str,
    execution_evidence_ref: str,
    collection_sha256: str,
    materialization_receipt_ids: dict[str, str],
    materialization_facts: dict[str, dict[str, str]],
) -> str:
    return digest(
        {
            "version": _VERSION,
            "task_id": task_id,
            "run_id": run_id,
            "execution_evidence_ref": execution_evidence_ref,
            "collection_sha256": collection_sha256,
            "materialization_receipt_ids": materialization_receipt_ids,
            "materialization_facts": materialization_facts,
        }
    )


def stable_parse_identity(
    *,
    task_id: str,
    run_id: str,
    execution_evidence_ref: str,
    collection_sha256: str,
    materialization_receipt_ids: dict[str, str],
    materialization_facts: dict[str, dict[str, str]],
    parser_package: dict[str, Any],
    parser_receipt: dict[str, Any],
    parser_receipt_ref: dict[str, Any],
    parse_sha256: str,
) -> str:
    """Compute a path-free identity for the retained parser observation."""
    return digest(
        {
            "version": _VERSION,
            "task_id": task_id,
            "run_id": run_id,
            "execution_evidence_ref": execution_evidence_ref,
            "collection_sha256": collection_sha256,
            "materialization_receipt_ids": materialization_receipt_ids,
            "materialization_facts": materialization_facts,
            "parser_package": parser_package,
            "parser_receipt": parser_receipt,
            "parser_receipt_ref": parser_receipt_ref,
            "parse_sha256": parse_sha256,
        }
    )


def issue_ml_vasp_parser_checkpoint(result: dict[str, Any]) -> MlVaspParserCheckpoint:
    """Build a checkpoint from one completed ML materialized parser result."""
    if (
        not isinstance(result, dict)
        or result.get("status") != "ok"
        or not result.get("parser_package")
    ):
        raise ValueError("ML VASP parser checkpoint requires a completed parser result")
    required = (
        "task_id",
        "run_id",
        "execution_evidence_ref",
        "materialization_receipt_ids",
        "original_collection_sha256",
        "materializations",
        "parser_package",
        "parser_receipt",
        "parser_receipt_ref",
        "parse_sha256",
    )
    if any(key not in result for key in required):
        raise ValueError("ML VASP parser checkpoint source result is incomplete")
    if set(result["materialization_receipt_ids"]) != set(_FILES) or set(
        result["materializations"]
    ) != set(_FILES):
        raise ValueError("ML VASP parser checkpoint source requires all seven files")
    facts = {}
    for name in _FILES:
        pin = result["materializations"][name]
        if not isinstance(pin, dict) or set(pin) != {
            "checkpoint_path",
            "checkpoint_sha256",
            "receipt_path",
            "receipt_sha256",
        }:
            raise ValueError("ML VASP parser checkpoint source materialization pin is invalid")
        facts[name] = MlMaterializationFact(
            checkpoint_sha256=pin["checkpoint_sha256"], receipt_sha256=pin["receipt_sha256"]
        )
    package = stable_parser_package(result["parser_package"])
    collection_sha256 = result["original_collection_sha256"]
    receipt_ids = result["materialization_receipt_ids"]
    facts_json = {name: value.model_dump(mode="json") for name, value in facts.items()}
    source_identity = _source_identity(
        task_id=result["task_id"],
        run_id=result["run_id"],
        execution_evidence_ref=result["execution_evidence_ref"],
        collection_sha256=collection_sha256,
        materialization_receipt_ids=receipt_ids,
        materialization_facts=facts_json,
    )
    recovery_identity = digest(
        {
            "version": _VERSION,
            "source_identity_sha256": source_identity,
            "collection_sha256": collection_sha256,
            "materialization_receipt_ids": receipt_ids,
            "materialization_facts": facts_json,
        }
    )
    payload = {
        "schema_version": _VERSION,
        "task_id": result["task_id"],
        "run_id": result["run_id"],
        "execution_evidence_ref": result["execution_evidence_ref"],
        "source_identity_sha256": source_identity,
        "collection_sha256": collection_sha256,
        "recovery_identity_sha256": recovery_identity,
        "materialization_receipt_ids": receipt_ids,
        "materialization_facts": facts_json,
        "parser_package": package,
        "parser_package_sha256": digest(package),
        "parser_receipt": result["parser_receipt"],
        "parser_receipt_ref": result["parser_receipt_ref"],
        "parse_sha256": result["parse_sha256"],
    }
    payload["stable_parse_identity_sha256"] = stable_parse_identity(
        task_id=payload["task_id"],
        run_id=payload["run_id"],
        execution_evidence_ref=payload["execution_evidence_ref"],
        collection_sha256=payload["collection_sha256"],
        materialization_receipt_ids=payload["materialization_receipt_ids"],
        materialization_facts=payload["materialization_facts"],
        parser_package=payload["parser_package"],
        parser_receipt=payload["parser_receipt"],
        parser_receipt_ref=payload["parser_receipt_ref"],
        parse_sha256=payload["parse_sha256"],
    )
    payload["checkpoint_sha256"] = digest(payload)
    return MlVaspParserCheckpoint.model_validate(payload, strict=True)


def inspect_ml_vasp_parser_checkpoint(value: dict[str, Any]) -> MlVaspParserCheckpoint:
    """Validate a caller-retained checkpoint without any I/O or parser call."""
    return MlVaspParserCheckpoint.model_validate(deepcopy(value), strict=True)


__all__ = [
    "MlMaterializationFact",
    "MlVaspParserCheckpoint",
    "inspect_ml_vasp_parser_checkpoint",
    "issue_ml_vasp_parser_checkpoint",
    "stable_parse_identity",
    "stable_parser_package",
]
