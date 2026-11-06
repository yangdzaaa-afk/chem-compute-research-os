"""Check explicit physical coverage before adding energy corrections.

Component refs must come from the caller's reviewed method vocabulary. Names,
numeric equality and correction_kind strings cannot establish physical identity.
"""

from __future__ import annotations

from collections import Counter
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.contracts import GateResult, GateStatus


class _CoverageModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("*")
    @classmethod
    def require_nonblank_refs(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            raise ValueError("energy coverage references cannot be blank")
        return value


class EnergyComponentKey(_CoverageModel):
    subject_ref: str = Field(min_length=1)
    component_ref: str = Field(min_length=1)

    def key(self) -> tuple[str, str]:
        return self.subject_ref, self.component_ref


class EnergyContributionInput(_CoverageModel):
    input_kind: Literal["state_energy", "state_correction", "edge_correction"]
    subject_ref: str = Field(min_length=1)
    term_index: int | None = Field(default=None, ge=0, strict=True)
    evidence_ref: str = Field(min_length=1)

    @model_validator(mode="after")
    def require_index_for_corrections(self) -> EnergyContributionInput:
        if (self.term_index is None) != (self.input_kind == "state_energy"):
            raise ValueError("only corrections require a term_index")
        return self

    def key(self) -> tuple[str, str, int | None]:
        return self.input_kind, self.subject_ref, self.term_index


class EnergyContributionCoverage(EnergyContributionInput):
    review_ref: str = Field(min_length=1)
    component_keys: tuple[EnergyComponentKey, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def require_unique_components(self) -> EnergyContributionCoverage:
        keys = [key.key() for key in self.component_keys]
        if len(keys) != len(set(keys)):
            raise ValueError("a contribution cannot repeat a component key")
        return self


class EnergyCorrectionAccountingPolicy(_CoverageModel):
    contract_version: Literal["chem_compute.energy_correction_accounting.v1"] = (
        "chem_compute.energy_correction_accounting.v1"
    )
    method_profile_ref: str = Field(min_length=1)


class EnergyCorrectionAccountingSpec(EnergyCorrectionAccountingPolicy):
    bindings: tuple[EnergyContributionCoverage, ...] = Field(min_length=1)


class EnergyCorrectionAccountingResult(_CoverageModel):
    contract_version: Literal["chem_compute.energy_correction_accounting_result.v1"] = (
        "chem_compute.energy_correction_accounting_result.v1"
    )
    accounted_input_count: int
    component_keys: tuple[EnergyComponentKey, ...]
    conflicting_component_keys: tuple[EnergyComponentKey, ...]
    gate: GateResult


def evaluate_energy_correction_accounting(
    spec: EnergyCorrectionAccountingSpec,
    *,
    inputs: tuple[EnergyContributionInput, ...],
    reaction_ref: str,
    automatic_components: tuple[EnergyComponentKey, ...] = (),
    automatic_evidence_refs: tuple[str, ...] = (),
) -> EnergyCorrectionAccountingResult:
    """Check complete source-bound coverage and reject physical double counting.

    A state contribution can cover only its own state. An edge contribution
    may cover a state differential or a reaction-level component. Trusted
    adapters supply automatic components, which cannot also be manual terms.
    No term is dropped, rounded, deduplicated or reinterpreted.
    """
    spec = EnergyCorrectionAccountingSpec.model_validate(spec.model_dump(mode="python"))
    inputs = tuple(EnergyContributionInput.model_validate(item.model_dump()) for item in inputs)
    automatic_components = tuple(
        EnergyComponentKey.model_validate(item.model_dump()) for item in automatic_components
    )
    actual = {item.key(): item for item in inputs}
    bindings = {item.key(): item for item in spec.bindings}
    if len(actual) != len(inputs) or len(bindings) != len(spec.bindings):
        raise ValueError("energy coverage input slots must be unique")
    if set(actual) != set(bindings):
        raise ValueError("energy coverage must bind exactly every state energy and correction")
    state_refs = {item.subject_ref for item in inputs if item.input_kind != "edge_correction"}
    if not reaction_ref.strip() or reaction_ref in state_refs:
        raise ValueError("reaction and state coverage subjects must be distinct non-empty refs")
    allowed_subjects = {*state_refs, reaction_ref}
    automatic_refs = {item.component_ref for item in automatic_components}
    keys = [item.key() for item in automatic_components]
    evidence = {spec.method_profile_ref, *automatic_evidence_refs}
    for key, binding in bindings.items():
        if binding.evidence_ref != actual[key].evidence_ref:
            raise ValueError("energy coverage source differs from actual contribution")
        if binding.input_kind == "edge_correction" and binding.subject_ref != reaction_ref:
            raise ValueError("edge correction coverage must bind the reaction ref")
        for component in binding.component_keys:
            if component.subject_ref not in allowed_subjects or (
                binding.input_kind != "edge_correction"
                and component.subject_ref != binding.subject_ref
            ):
                raise ValueError("energy component coverage has an invalid physical subject")
            if component.component_ref in automatic_refs:
                raise ValueError("automatic energy component cannot also be a manual contribution")
            keys.append(component.key())
        evidence.update((binding.evidence_ref, binding.review_ref))
    counts = Counter(keys)
    conflicts = sorted(key for key, count in counts.items() if count > 1)

    def as_model(key: tuple[str, str]) -> EnergyComponentKey:
        return EnergyComponentKey(subject_ref=key[0], component_ref=key[1])

    return EnergyCorrectionAccountingResult(
        accounted_input_count=len(inputs),
        component_keys=tuple(as_model(key) for key in sorted(counts)),
        conflicting_component_keys=tuple(as_model(key) for key in conflicts),
        gate=GateResult(
            gate_id="gate.energy_correction_accounting.v1",
            status=GateStatus.FAIL if conflicts else GateStatus.PASS,
            message="Explicit physical coverage checked; component semantics remain reviewed declarations.",
            evidence_refs=sorted(evidence),
            blockers=["energy_component_counted_more_than_once"] if conflicts else [],
        ),
    )
