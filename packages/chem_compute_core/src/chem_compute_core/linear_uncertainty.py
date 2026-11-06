"""Source-bound first-order standard uncertainty with explicit shared factors.

An input perturbation is sum(loading[source] * z[source]). The caller explicitly
declares the z basis uncorrelated with unit variance. Signed shared loadings
encode covariance without accepting an unchecked covariance matrix.
"""

from __future__ import annotations

import math
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from chem_compute_core.contracts import GateResult, GateStatus


class _UncertaintyModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    @field_validator("*")
    @classmethod
    def require_nonblank_refs(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            raise ValueError("uncertainty references and units cannot be blank")
        return value


class UncertaintyQuantityKey(_UncertaintyModel):
    quantity_kind: str = Field(min_length=1)
    subject_ref: str = Field(min_length=1)
    term_index: int | None = Field(default=None, ge=0, strict=True)

    def identity(self) -> tuple[str, str, int]:
        return (
            self.quantity_kind,
            self.subject_ref,
            -1 if self.term_index is None else self.term_index,
        )


class LinearUncertaintyInput(_UncertaintyModel):
    key: UncertaintyQuantityKey
    unit: str = Field(min_length=1)
    evidence_ref: str = Field(min_length=1)
    sensitivity: float = Field(strict=True, allow_inf_nan=False)


class UncertaintySource(_UncertaintyModel):
    source_ref: str = Field(min_length=1)
    evidence_ref: str = Field(min_length=1)
    review_ref: str = Field(min_length=1)


class LinearUncertaintyBinding(_UncertaintyModel):
    key: UncertaintyQuantityKey
    unit: str = Field(min_length=1)
    evidence_ref: str = Field(min_length=1)
    review_ref: str = Field(min_length=1)
    status: Literal["estimated", "exact", "unknown"]
    source_loadings: dict[str, float] = Field(default_factory=dict, max_length=512)

    @model_validator(mode="after")
    def require_explicit_estimates(self) -> LinearUncertaintyBinding:
        if self.status == "estimated":
            if not self.source_loadings or not any(self.source_loadings.values()):
                raise ValueError("estimated uncertainty requires a nonzero source loading")
        elif self.source_loadings:
            raise ValueError("exact/unknown inputs cannot carry source loadings")
        for ref, value in self.source_loadings.items():
            if not ref.strip() or not math.isfinite(value):
                raise ValueError(
                    "uncertainty source loadings require nonblank refs and finite values"
                )
        return self

    @field_validator("source_loadings", mode="before")
    @classmethod
    def require_numeric_loadings(cls, value: object) -> object:
        if isinstance(value, dict) and any(
            isinstance(item, bool) or not isinstance(item, (int, float)) for item in value.values()
        ):
            raise ValueError("uncertainty loadings require finite numeric values")
        return value


class LinearUncertaintyPolicy(_UncertaintyModel):
    contract_version: Literal["chem_compute.linear_uncertainty.v1"] = (
        "chem_compute.linear_uncertainty.v1"
    )
    method_profile_ref: str = Field(min_length=1)
    basis_assumption: Literal["uncorrelated_unit_variance_sources"]


class LinearUncertaintySpec(LinearUncertaintyPolicy):
    sources: tuple[UncertaintySource, ...] = Field(max_length=512)
    bindings: tuple[LinearUncertaintyBinding, ...] = Field(min_length=1, max_length=512)


class LinearUncertaintyResult(_UncertaintyModel):
    contract_version: Literal["chem_compute.linear_uncertainty_result.v1"] = (
        "chem_compute.linear_uncertainty_result.v1"
    )
    output_unit: str
    accounted_input_count: int
    source_responses: dict[str, float]
    unknown_quantities: tuple[UncertaintyQuantityKey, ...]
    standard_uncertainty: float | None
    variance: float | None
    approximation: Literal["first_order"] = "first_order"
    scientifically_calibrated: Literal[False] = False
    gate: GateResult


def evaluate_linear_uncertainty(
    spec: LinearUncertaintySpec,
    *,
    inputs: tuple[LinearUncertaintyInput, ...],
    output_unit: str,
) -> LinearUncertaintyResult:
    """Propagate complete declarations using trusted sensitivities, not a fit."""
    spec = LinearUncertaintySpec.model_validate(spec.model_dump(mode="python"))
    inputs = tuple(LinearUncertaintyInput.model_validate(item.model_dump()) for item in inputs)
    if not output_unit.strip() or len(inputs) > 512:
        raise ValueError("uncertainty requires a nonblank output unit and at most 512 inputs")
    actual = {item.key.identity(): item for item in inputs}
    bindings = {item.key.identity(): item for item in spec.bindings}
    if len(actual) != len(inputs) or len(bindings) != len(spec.bindings):
        raise ValueError("uncertainty quantity bindings must be unique")
    if set(actual) != set(bindings):
        raise ValueError("uncertainty must bind exactly every quantity")
    sources = {item.source_ref: item for item in spec.sources}
    used = {ref for item in spec.bindings for ref in item.source_loadings}
    if len(sources) != len(spec.sources) or set(sources) != used:
        raise ValueError("uncertainty sources must be unique and match all used source loadings")
    responses: dict[str, list[float]] = {ref: [] for ref in sorted(sources)}
    evidence = {spec.method_profile_ref}
    for source in spec.sources:
        evidence.update((source.evidence_ref, source.review_ref))
    unknown = []
    for key in sorted(actual):
        item, binding = actual[key], bindings[key]
        if item.unit != binding.unit or item.evidence_ref != binding.evidence_ref:
            raise ValueError("uncertainty quantity unit/source differs from actual input")
        evidence.update((binding.evidence_ref, binding.review_ref))
        if binding.status == "unknown":
            unknown.append(item.key)
        for ref, loading in binding.source_loadings.items():
            responses[ref].append(item.sensitivity * loading)
    try:
        combined = {ref: math.fsum(values) for ref, values in responses.items()}
        standard = math.hypot(*combined.values())
        variance = standard * standard
    except (OverflowError, ValueError) as exc:
        raise ValueError("propagated uncertainty must remain finite") from exc
    if not all(math.isfinite(value) for value in (*combined.values(), standard, variance)):
        raise ValueError("propagated uncertainty must remain finite")
    return LinearUncertaintyResult(
        output_unit=output_unit,
        accounted_input_count=len(inputs),
        source_responses=combined,
        unknown_quantities=tuple(unknown),
        standard_uncertainty=None if unknown else standard,
        variance=None if unknown else variance,
        gate=GateResult(
            gate_id="gate.linear_uncertainty.v1",
            status=GateStatus.BLOCKED if unknown else GateStatus.PASS,
            message="First-order declared-source propagation; no calibrated interval or source authentication.",
            evidence_refs=sorted(evidence),
            blockers=["uncertainty_input_unknown"] if unknown else [],
        ),
    )
