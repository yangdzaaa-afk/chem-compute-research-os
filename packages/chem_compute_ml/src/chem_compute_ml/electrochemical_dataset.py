"""Validate the electrochemical dataset export contract.

The validator keeps the ML package independent of the producing VASP package,
but it still replays the small, versioned reaction-label arithmetic at the data
boundary.  This catches a self-consistent row whose target was replaced and
whose row digest was recomputed.  It does not authenticate referenced artifacts,
re-evaluate convergence, or qualify a scientific method or reference.
"""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any, cast

from chem_compute_core.electrochemical_bookkeeping import (
    ElectrochemicalBookkeepingSpec,
    evaluate_electrochemical_bookkeeping,
    evaluate_electrochemical_correction_accounting,
)
from chem_compute_core.electrochemical_uncertainty import evaluate_electrochemical_uncertainty
from chem_compute_core.electrochemistry import (
    ElectrochemicalReservoirConvention,
    electrochemical_reservoir_corrections,
)
from chem_compute_core.energy_corrections import (
    EnergyCorrectionAccountingPolicy,
    EnergyCorrectionAccountingSpec,
)
from chem_compute_core.linear_uncertainty import LinearUncertaintyPolicy, LinearUncertaintySpec
from chem_compute_core.reaction_bookkeeping import ReactionBookkeepingPolicy
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    model_serializer,
    model_validator,
)

TARGET_COLUMN = "reaction_free_energy_ev"
_BOLTZMANN_EV_PER_K = 8.617333262145e-5
_LN_10 = 2.302585092994046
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
        "reaction_bookkeeping_result",
        "baseline_reservoir_energy_ev",
        "correction_accounting_result",
        "uncertainty_result",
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
    reservoir_convention: ElectrochemicalReservoirConvention | None = None
    allow_legacy_v1_replay: bool = False
    reaction_bookkeeping_policy: ReactionBookkeepingPolicy | None = None
    correction_accounting_policy: EnergyCorrectionAccountingPolicy | None = None
    uncertainty_policy: LinearUncertaintyPolicy | None = None

    @model_serializer(mode="wrap")
    def omit_absent_bookkeeping_policy(
        self, handler: SerializerFunctionWrapHandler
    ) -> dict[str, Any]:
        payload: dict[str, Any] = handler(self)
        if self.reaction_bookkeeping_policy is None:
            payload.pop("reaction_bookkeeping_policy", None)
        if self.correction_accounting_policy is None:
            payload.pop("correction_accounting_policy", None)
        if self.uncertainty_policy is None:
            payload.pop("uncertainty_policy", None)
        return payload

    @model_validator(mode="after")
    def validate_references(self) -> ElectrochemicalDatasetPolicy:
        if self.allow_legacy_v1_replay and self.reservoir_convention is not None:
            raise ValueError("legacy v1 replay cannot select a v2 reservoir_convention")
        if self.reaction_bookkeeping_policy is not None and (
            self.reservoir_convention is None or self.allow_legacy_v1_replay
        ):
            raise ValueError("reaction bookkeeping policy requires a reservoir_convention")
        if (
            self.correction_accounting_policy is not None
            and self.reaction_bookkeeping_policy is None
        ):
            raise ValueError("correction accounting policy requires a reaction bookkeeping policy")
        if self.uncertainty_policy is not None and self.correction_accounting_policy is None:
            raise ValueError("uncertainty policy requires a correction accounting policy")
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


def _finite_number(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"electrochemical {name} requires a finite numeric value")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"electrochemical {name} requires a finite numeric value") from exc
    if not math.isfinite(number):
        raise ValueError(f"electrochemical {name} must be finite")
    return number


def _rederive_reaction_free_energy(
    inputs: dict[str, Any],
    *,
    state_refs: tuple[str, ...],
    stoichiometry: dict[str, Any],
    baseline_reservoir_energy_ev: float | None = None,
) -> float:
    """Replay versioned label arithmetic from the serialized derivation inputs.

    This is a schema-level consistency check, rather than a second scientific
    implementation: the policy, gate, source, and reference checks remain the
    authority for what may enter the dataset.  Keep the operation order aligned
    with ``ElectrochemicalReactionLabel`` so valid exported rows round-trip
    without a producer import.
    """
    if set(stoichiometry) != set(state_refs):
        raise ValueError("electrochemical stoichiometry state binding mismatch")
    coefficients: dict[str, float] = {}
    for state_ref in state_refs:
        coefficient = _finite_number(stoichiometry[state_ref], "stoichiometry coefficient")
        if coefficient == 0:
            raise ValueError("electrochemical stoichiometry coefficients must be non-zero")
        coefficients[state_ref] = coefficient
    if not any(value > 0 for value in coefficients.values()) or not any(
        value < 0 for value in coefficients.values()
    ):
        raise ValueError("electrochemical stoichiometry requires reactants and products")

    states = inputs.get("states")
    if not isinstance(states, list) or any(not isinstance(state, dict) for state in states):
        raise ValueError("electrochemical state provenance requires state objects")
    if tuple(state.get("state_ref") for state in states) != state_refs:
        raise ValueError("electrochemical state order differs from derivation inputs")

    state_energy_sum = 0.0
    state_correction = 0.0
    for state_ref, state in zip(state_refs, states, strict=True):
        total_energy = _finite_number(state.get("total_energy_ev"), "state total_energy_ev")
        terms = state.get("correction_terms", [])
        if not isinstance(terms, list) or any(not isinstance(term, dict) for term in terms):
            raise ValueError("electrochemical state correction_terms must be a list of objects")
        correction_total = sum(
            _finite_number(term.get("energy_ev"), "state correction energy_ev") for term in terms
        )
        state_energy_sum += coefficients[state_ref] * total_energy
        state_correction += coefficients[state_ref] * correction_total

    edge_terms = inputs.get("correction_terms", [])
    if not isinstance(edge_terms, list) or any(not isinstance(term, dict) for term in edge_terms):
        raise ValueError("electrochemical correction_terms must be a list of objects")
    edge_correction = sum(
        _finite_number(term.get("energy_ev"), "edge correction energy_ev") for term in edge_terms
    )
    protons = _finite_number(inputs.get("protons_consumed"), "protons_consumed")
    electrons = _finite_number(inputs.get("electrons_consumed"), "electrons_consumed")
    if protons < 0 or electrons < 0:
        raise ValueError("electrochemical particle counts must be non-negative")
    potential = _finite_number(inputs.get("potential_v"), "potential_v")
    potential_reference = _finite_number(
        inputs.get("potential_reference_v"), "potential_reference_v"
    )
    ph = _finite_number(inputs.get("ph"), "ph")
    ph_reference = _finite_number(inputs.get("ph_reference"), "ph_reference")
    temperature = _finite_number(inputs.get("temperature_k"), "temperature_k")
    if temperature <= 0:
        raise ValueError("electrochemical temperature_k must be positive")
    if inputs.get("reservoir_convention") is None:
        potential_correction = -electrons * (potential - potential_reference)
        ph_correction = protons * _BOLTZMANN_EV_PER_K * temperature * _LN_10 * (ph - ph_reference)
    else:
        potential_correction, ph_correction = electrochemical_reservoir_corrections(
            convention=ElectrochemicalReservoirConvention.model_validate(
                inputs["reservoir_convention"]
            ),
            electrons_consumed=electrons,
            protons_consumed=protons,
            potential_v=potential,
            potential_reference_v=potential_reference,
            ph=ph,
            ph_reference=ph_reference,
            temperature_k=temperature,
        )
    total = (
        state_energy_sum + state_correction + edge_correction + potential_correction + ph_correction
    )
    if baseline_reservoir_energy_ev is not None:
        total += baseline_reservoir_energy_ev
    return total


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
    inputs = _json(row, "derivation_inputs")
    if not isinstance(inputs, dict):
        raise ValueError("electrochemical derivation_inputs must be an object")
    version = row.get("dataset_row_contract_version")
    uncertainty_version = version == "chem_compute_vasp.electrochemical_dataset_row.v5"
    if not uncertainty_version and (
        policy.uncertainty_policy is not None
        or "uncertainty" in inputs
        or row.get("uncertainty_result") not in (None, "")
    ):
        raise ValueError("electrochemical uncertainty requires v5 inputs, rows and policy")
    correction_version = version in (
        "chem_compute_vasp.electrochemical_dataset_row.v4",
        "chem_compute_vasp.electrochemical_dataset_row.v5",
    )
    if not correction_version and (
        policy.correction_accounting_policy is not None
        or "correction_accounting" in inputs
        or row.get("correction_accounting_result") not in (None, "")
    ):
        raise ValueError(
            "electrochemical correction accounting requires v4 inputs, rows and policy"
        )
    bookkeeping_version = version in (
        "chem_compute_vasp.electrochemical_dataset_row.v3",
        "chem_compute_vasp.electrochemical_dataset_row.v4",
        "chem_compute_vasp.electrochemical_dataset_row.v5",
    )
    if not bookkeeping_version and (
        policy.reaction_bookkeeping_policy is not None
        or "reaction_bookkeeping" in inputs
        or any(
            row.get(name) not in (None, "")
            for name in ("reaction_bookkeeping_result", "baseline_reservoir_energy_ev")
        )
    ):
        raise ValueError("electrochemical bookkeeping requires v3 inputs, rows and policy")
    if version == "chem_compute_vasp.electrochemical_dataset_row.v1":
        if not policy.allow_legacy_v1_replay or policy.reservoir_convention is not None:
            raise ValueError("electrochemical v1 labels require explicit legacy replay policy")
        if "reservoir_convention" in inputs:
            raise ValueError("electrochemical v1 inputs cannot contain reservoir_convention")
    elif version in (
        "chem_compute_vasp.electrochemical_dataset_row.v2",
        "chem_compute_vasp.electrochemical_dataset_row.v3",
        "chem_compute_vasp.electrochemical_dataset_row.v4",
        "chem_compute_vasp.electrochemical_dataset_row.v5",
    ):
        if policy.reservoir_convention is None or policy.allow_legacy_v1_replay:
            raise ValueError(
                "electrochemical v2 labels require explicit reservoir_convention policy"
            )
        if inputs.get("reservoir_convention") != policy.reservoir_convention.model_dump(
            mode="json"
        ):
            raise ValueError("electrochemical reservoir_convention differs from policy")
        if bookkeeping_version and policy.reaction_bookkeeping_policy is None:
            raise ValueError("electrochemical v3 labels require explicit bookkeeping policy")
        if correction_version and policy.correction_accounting_policy is None:
            raise ValueError(
                "electrochemical v4 labels require explicit correction accounting policy"
            )
        if uncertainty_version and policy.uncertainty_policy is None:
            raise ValueError("electrochemical v5 labels require explicit uncertainty policy")
    else:
        raise ValueError("electrochemical dataset row contract version mismatch")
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
    numeric_values: dict[str, float] = {}
    for name in NUMERIC_COLUMNS:
        try:
            value = float(row[name])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"electrochemical {name} requires a finite numeric value") from exc
        if not math.isfinite(value):
            raise ValueError(f"electrochemical {name} must be finite")
        numeric_values[name] = value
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
    if not isinstance(stoichiometry, dict) or stoichiometry != inputs.get("stoichiometry"):
        raise ValueError("electrochemical stoichiometry state binding mismatch")
    bookkeeping = None
    correction_accounting = None
    uncertainty = None
    reservoir_sources: set[str] = set()
    if bookkeeping_version:
        spec = ElectrochemicalBookkeepingSpec.model_validate(inputs.get("reaction_bookkeeping"))
        spec_policy = ReactionBookkeepingPolicy.model_validate(
            {name: getattr(spec, name) for name in ReactionBookkeepingPolicy.model_fields}
        )
        if spec_policy != policy.reaction_bookkeeping_policy:
            raise ValueError("electrochemical bookkeeping method/tolerance differs from policy")
        convention = policy.reservoir_convention
        if convention is None:
            # Unreachable: v3+ rows already required an explicit convention above.
            raise ValueError(
                "electrochemical v2 labels require explicit reservoir_convention policy"
            )
        # Raw derivation inputs are JSON values; the core builder validates them.
        raw_inputs: dict[str, Any] = inputs
        bookkeeping = evaluate_electrochemical_bookkeeping(
            spec,
            stoichiometry=stoichiometry,
            state_bindings={
                state.get("state_ref"): (
                    state.get("structure_identity_ref"),
                    state.get("structure_identity_gate_ref"),
                )
                for state in states
            },
            reference_state_refs=references,
            convention=convention,
            temperature_k=cast(Any, raw_inputs.get("temperature_k")),
            potential_reference_v=cast(Any, raw_inputs.get("potential_reference_v")),
            potential_reference_ref=cast(Any, raw_inputs.get("potential_reference_ref")),
            ph_reference=cast(Any, raw_inputs.get("ph_reference")),
            ph_reference_ref=cast(Any, raw_inputs.get("ph_reference_ref")),
            electrons_consumed=_finite_number(
                inputs.get("electrons_consumed"), "electrons_consumed"
            ),
            protons_consumed=_finite_number(inputs.get("protons_consumed"), "protons_consumed"),
        )
        if _json(row, "reaction_bookkeeping_result") != bookkeeping.model_dump(mode="json"):
            raise ValueError("electrochemical bookkeeping result differs from replay")
        if (
            _finite_number(row.get("baseline_reservoir_energy_ev"), "baseline reservoir energy")
            != bookkeeping.baseline_reservoir_energy_ev
        ):
            raise ValueError("electrochemical baseline reservoir energy differs from replay")
        reservoir_sources = {term.chemical_potential_source_ref for term in spec.reservoirs}
        if correction_version:
            coverage = EnergyCorrectionAccountingSpec.model_validate(
                inputs.get("correction_accounting")
            )
            if (
                EnergyCorrectionAccountingPolicy.model_validate(
                    {
                        name: getattr(coverage, name)
                        for name in EnergyCorrectionAccountingPolicy.model_fields
                    }
                )
                != policy.correction_accounting_policy
            ):
                raise ValueError("electrochemical correction accounting method differs from policy")
            edge_terms = inputs.get("correction_terms", [])
            if not isinstance(edge_terms, list) or any(
                not isinstance(term, dict) for term in edge_terms
            ):
                raise ValueError("electrochemical corrections require objects for accounting")
            correction_accounting = evaluate_electrochemical_correction_accounting(
                coverage,
                edge_ref=inputs["edge_ref"],
                states=states,
                edge_corrections=edge_terms,
                bookkeeping=spec,
                potential_reference_ref=policy.potential_reference_ref,
                ph_reference_ref=policy.ph_reference_ref,
            )
            if _json(row, "correction_accounting_result") != correction_accounting.model_dump(
                mode="json"
            ):
                raise ValueError("electrochemical correction accounting result differs from replay")
            if uncertainty_version:
                uncertainty_spec = LinearUncertaintySpec.model_validate(inputs.get("uncertainty"))
                declared_policy = LinearUncertaintyPolicy.model_validate(
                    {
                        name: getattr(uncertainty_spec, name)
                        for name in LinearUncertaintyPolicy.model_fields
                    }
                )
                if declared_policy != policy.uncertainty_policy:
                    raise ValueError("electrochemical uncertainty method differs from policy")
                uncertainty = evaluate_electrochemical_uncertainty(
                    uncertainty_spec, derivation_inputs=inputs
                )
                if uncertainty.gate.status != "pass":
                    raise ValueError(
                        "electrochemical uncertainty_input_unknown blocks frozen labels"
                    )
                if _json(row, "uncertainty_result") != uncertainty.model_dump(mode="json"):
                    raise ValueError("electrochemical uncertainty result differs from replay")
    expected_target = _rederive_reaction_free_energy(
        inputs,
        state_refs=tuple(state.get("state_ref") for state in states),
        stoichiometry=stoichiometry,
        baseline_reservoir_energy_ev=(
            bookkeeping.baseline_reservoir_energy_ev if bookkeeping else None
        ),
    )
    if not math.isclose(
        numeric_values[TARGET_COLUMN], expected_target, rel_tol=1e-12, abs_tol=1e-12
    ):
        raise ValueError("electrochemical reaction_free_energy_ev differs from derivation inputs")
    structures: set[str] = set()
    sources: set[str] = set(reservoir_sources)
    required_evidence = {policy.potential_reference_ref, policy.ph_reference_ref, *references}
    if bookkeeping:
        required_evidence.update(bookkeeping.gate.evidence_refs)
    if correction_accounting:
        required_evidence.update(correction_accounting.gate.evidence_refs)
    if uncertainty:
        required_evidence.update(uncertainty.gate.evidence_refs)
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
    if bookkeeping:
        label_content["reaction_bookkeeping_result"] = _json(row, "reaction_bookkeeping_result")
        label_content["baseline_reservoir_energy_ev"] = float(row["baseline_reservoir_energy_ev"])
    if correction_accounting:
        label_content["correction_accounting_result"] = _json(row, "correction_accounting_result")
    if uncertainty:
        label_content["uncertainty_result"] = _json(row, "uncertainty_result")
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
