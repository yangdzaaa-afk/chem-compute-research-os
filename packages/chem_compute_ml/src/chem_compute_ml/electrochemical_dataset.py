"""Validate the structural export contract without importing the producing engine.

This checks provenance consistency, not electrochemical formulae, convergence
thresholds, reference calibration, or authenticity of the referenced artifacts.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

TARGET_COLUMN = "reaction_free_energy_ev"
METADATA_COLUMNS = frozenset(
    {
        "dataset_row_contract_version",
        "derivation_inputs",
        "input_sha256",
        "label_sha256",
        "state_refs",
        "structure_identity_refs",
        "evidence_refs",
        "reference_state_refs",
        "method_profile_ref",
        "stoichiometry",
        "potential_reference_ref",
        "ph_reference_ref",
        "qualification_ceiling",
    }
)
NUMERIC_COLUMNS = (
    "potential_v",
    "potential_reference_v",
    "ph",
    "ph_reference",
    "temperature_k",
    TARGET_COLUMN,
)
JSON_COLUMNS = (
    "derivation_inputs",
    "state_refs",
    "structure_identity_refs",
    "reference_state_refs",
    "evidence_refs",
    "stoichiometry",
)
STRING_COLUMNS = (
    "dataset_row_contract_version",
    "reaction_edge_ref",
    "method_profile_ref",
    "potential_reference_ref",
    "ph_reference_ref",
    "input_sha256",
    "qualification_ceiling",
)


def _ref(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} requires a non-empty reference")
    return value


def _refs(value: Any, name: str) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)) or not value:
        raise ValueError(f"{name} requires non-empty references")
    refs = tuple(_ref(item, name) for item in value)
    if len(set(refs)) != len(refs):
        raise ValueError(f"{name} contains duplicate references")
    return tuple(sorted(refs))


class ElectrochemicalDatasetPolicy(BaseModel):
    """Caller-selected method and reference authority for one compatible dataset."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    method_profile_ref: str
    reference_state_refs: tuple[str, ...] = Field(min_length=1)
    potential_reference_ref: str
    ph_reference_ref: str

    @model_validator(mode="after")
    def validate_references(self) -> ElectrochemicalDatasetPolicy:
        for name in ("method_profile_ref", "potential_reference_ref", "ph_reference_ref"):
            _ref(getattr(self, name), name)
        _refs(self.reference_state_refs, "reference_state_refs")
        return self


class DatasetLabelProvenance(BaseModel):
    """Row content and upstream input binding retained in the frozen snapshot."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    reaction_edge_ref: str
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    row_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    structure_identity_refs: tuple[str, ...]
    energy_source_refs: tuple[str, ...]
    evidence_refs: tuple[str, ...]


def _hash(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
    ).hexdigest()


def _json(row: dict[str, str], name: str) -> Any:
    try:
        return json.loads(row[name])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"electrochemical {name} requires valid JSON") from exc


def validate_electrochemical_rows(
    rows: list[dict[str, str]],
    *,
    policy: ElectrochemicalDatasetPolicy,
    source_refs: tuple[str, ...],
    group_columns: tuple[str, ...],
    feature_columns: tuple[str, ...],
) -> tuple[DatasetLabelProvenance, ...]:
    if "reaction_edge_ref" not in group_columns:
        raise ValueError("electrochemical dataset requires reaction_edge_ref in group_columns")
    if METADATA_COLUMNS.intersection(feature_columns):
        raise ValueError("electrochemical provenance metadata cannot be features")
    # Reconstruct copied models at the trust boundary.
    policy = ElectrochemicalDatasetPolicy.model_validate(policy.model_dump())
    return tuple(_validate_row(row, policy, source_refs) for row in rows)


def _validate_row(
    row: dict[str, str],
    policy: ElectrochemicalDatasetPolicy,
    source_refs: tuple[str, ...],
) -> DatasetLabelProvenance:
    if (
        row.get("dataset_row_contract_version")
        != "chem_compute_vasp.electrochemical_dataset_row.v1"
    ):
        raise ValueError("electrochemical dataset row contract version mismatch")
    inputs = _json(row, "derivation_inputs")
    if not isinstance(inputs, dict):
        raise ValueError("electrochemical derivation_inputs must be an object")
    if _hash(inputs) != row.get("input_sha256"):
        raise ValueError("electrochemical input_sha256 mismatch")
    if row.get("qualification_ceiling") != "engineering_validation":
        raise ValueError(
            "electrochemical label qualification_ceiling must remain engineering_validation"
        )
    if _ref(row.get("reaction_edge_ref"), "reaction_edge_ref") != inputs.get("edge_ref"):
        raise ValueError("reaction_edge_ref differs from derivation inputs")
    for name in ("method_profile_ref", "potential_reference_ref", "ph_reference_ref"):
        if row.get(name) != getattr(policy, name) or inputs.get(name) != getattr(policy, name):
            raise ValueError(f"electrochemical {name} differs from policy or derivation inputs")
    references = _refs(_json(row, "reference_state_refs"), "reference_state_refs")
    if references != tuple(sorted(policy.reference_state_refs)) or references != _refs(
        inputs.get("reference_state_refs"), "reference_state_refs"
    ):
        raise ValueError("electrochemical reference_state_refs mismatch")
    for name in NUMERIC_COLUMNS:
        try:
            value = float(row[name])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"electrochemical {name} requires a finite numeric value") from exc
        if not math.isfinite(value):
            raise ValueError(f"electrochemical {name} must be finite")
        if name != TARGET_COLUMN and value != inputs.get(name):
            raise ValueError(f"electrochemical {name} differs from derivation inputs")
    evidence = set(_refs(_json(row, "evidence_refs"), "evidence_refs"))
    states = inputs.get("states")
    if (
        not isinstance(states, list)
        or len(states) < 2
        or any(not isinstance(s, dict) for s in states)
    ):
        raise ValueError("electrochemical state provenance requires at least two states")
    state_refs = _refs([s.get("state_ref") for s in states], "state_refs")
    if state_refs != _refs(_json(row, "state_refs"), "state_refs"):
        raise ValueError("electrochemical state_refs mismatch")
    stoichiometry = _json(row, "stoichiometry")
    if (
        not isinstance(stoichiometry, dict)
        or stoichiometry != inputs.get("stoichiometry")
        or set(stoichiometry) != set(state_refs)
    ):
        raise ValueError("electrochemical stoichiometry state binding mismatch")
    structures: set[str] = set()
    sources: set[str] = set()
    required_evidence = {policy.potential_reference_ref, policy.ph_reference_ref, *references}
    for state in states:
        if any(
            state.get(name) != "pass"
            for name in ("convergence_gate_status", "structure_identity_gate_status")
        ):
            raise ValueError("electrochemical labels require passing state gates")
        if state.get("method_profile_ref") != policy.method_profile_ref:
            raise ValueError("state method_profile_ref differs from policy")
        if not set(_refs(state.get("reference_state_refs"), "state reference_state_refs")).issubset(
            references
        ):
            raise ValueError("state reference_state_refs differ from policy")
        structures.add(_ref(state.get("structure_identity_ref"), "structure_identity_ref"))
        sources.add(_ref(state.get("energy_source_ref"), "energy_source_ref"))
        for name in (
            "structure_identity_ref",
            "energy_source_ref",
            "convergence_gate_ref",
            "structure_identity_gate_ref",
        ):
            required_evidence.add(_ref(state.get(name), name))
        for term in state.get("correction_terms", []):
            required_evidence.add(_ref(term.get("evidence_ref"), "correction evidence_ref"))
    for term in inputs.get("correction_terms", []):
        required_evidence.add(_ref(term.get("evidence_ref"), "correction evidence_ref"))
    if not sources.issubset(source_refs):
        raise ValueError("electrochemical energy source refs are not bound by dataset source_refs")
    if tuple(sorted(structures)) != _refs(
        _json(row, "structure_identity_refs"), "structure_identity_refs"
    ):
        raise ValueError("electrochemical structure identity mismatch")
    if not required_evidence.issubset(evidence):
        raise ValueError(
            "electrochemical evidence_refs do not cover state/correction/reference provenance"
        )
    label_content = {name: _json(row, name) for name in JSON_COLUMNS}
    label_content.update({name: float(row[name]) for name in NUMERIC_COLUMNS})
    label_content.update({name: row[name] for name in STRING_COLUMNS})
    if _hash(label_content) != row.get("label_sha256"):
        raise ValueError("electrochemical label_sha256 mismatch: label content changed")
    return DatasetLabelProvenance(
        reaction_edge_ref=row["reaction_edge_ref"],
        input_sha256=row["input_sha256"],
        row_sha256=_hash(row),
        structure_identity_refs=tuple(sorted(structures)),
        energy_source_refs=tuple(sorted(sources)),
        evidence_refs=tuple(sorted(evidence)),
    )
