"""Configuration-driven electrochemical reaction-energy labels.

This module consumes already parsed and explicitly qualified state energies. It
does not decide whether a calculation is scientifically converged; callers must
bind the relevant gate and source references before requesting a label.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path
from typing import Any, Literal, cast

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
    EnergyCorrectionAccountingResult,
    EnergyCorrectionAccountingSpec,
)
from chem_compute_core.linear_uncertainty import LinearUncertaintyResult, LinearUncertaintySpec
from chem_compute_core.reaction_bookkeeping import ReactionBookkeepingResult
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    field_validator,
    model_serializer,
    model_validator,
)

from chem_compute_vasp.modeling.common import ModelingRequestBase


def fixed_charge_work_function_series(
    sources: list[tuple[float, Path, Path | None]], *, vacuum_side: str, reference_ev: float,
    locpot_windows: dict[str, list[float]] | None = None,
) -> dict[str, Any]:
    """Read explicit vacuum levels and fit the charge series used in const_pot.py."""
    import numpy as np

    if not math.isfinite(reference_ev):
        raise ValueError("finite_potential_reference_required")
    number = r"([+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?)"
    fermi_record = re.compile(rf"E-fermi\s*:\s*{number}", re.I)
    vacuum_record = re.compile(
        rf"vacuum level on the upper side and lower side of the slab\s*[:=]?\s*{number}\s+{number}",
        re.I,
    )
    rows = []
    windows = locpot_windows or {}
    for start, stop in windows.values():
        if not 0 <= start < stop <= 1:
            raise ValueError("invalid_locpot_fractional_window")
    for charge, path, locpot in sources:
        if not math.isfinite(charge):
            raise ValueError("finite_charge_required")
        fermi = upper = lower = None
        with path.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if match := fermi_record.search(line):
                    fermi = float(match[1])
                if match := vacuum_record.search(line):
                    upper, lower = float(match[1]), float(match[2])
        vacuum_source = "OUTCAR"
        if (upper is None or lower is None) and locpot is not None:
            from pymatgen.io.vasp.outputs import Locpot

            profile = Locpot.from_file(locpot).get_average_along_axis(2)
            fractional = np.arange(len(profile)) / len(profile)
            side_values = {}
            for side, (start, stop) in windows.items():
                selected = profile[(start <= fractional) & (fractional < stop)]
                if not selected.size or not np.isfinite(selected).all():
                    raise ValueError(f"empty_or_nonfinite_locpot_vacuum_window:{side}")
                side_values[side] = float(selected.mean())
            upper, lower = side_values.get("upper"), side_values.get("lower")
            vacuum_source = str(locpot)
        needed_sides = {"upper": (upper,), "lower": (lower,), "mean": (upper, lower)}[vacuum_side]
        if any(value is None or not math.isfinite(value) for value in (fermi, *needed_sides)):
            raise ValueError(f"outcar_fermi_and_vacuum_levels_required:{path}")
        vacuum = sum(cast(tuple[float, ...], needed_sides)) / len(needed_sides)
        work_function = vacuum - cast(float, fermi)
        rows.append({
            "charge_e": charge, "source_outcar": str(path), "fermi_energy_ev": fermi,
            "upper_vacuum_ev": upper, "lower_vacuum_ev": lower,
            "vacuum_source": vacuum_source,
            "work_function_ev": work_function, "potential_v": work_function - reference_ev,
        })
    charges = np.asarray([row["charge_e"] for row in rows])
    potentials = np.asarray([row["potential_v"] for row in rows])
    if len(set(charges)) < 2 or not np.isfinite(potentials).all() or np.ptp(potentials) < 1e-10:
        raise ValueError("distinct_fixed_charge_and_potential_points_required")
    slope, intercept = np.polyfit(potentials, charges, 1)
    residual = np.sum((charges - (slope * potentials + intercept)) ** 2)
    total = np.sum((charges - charges.mean()) ** 2)
    return {
        "status": "review", "method": "const_pot.fixed_charge_work_function_series.v1",
        "vacuum_side": vacuum_side, "reference_energy_ev": reference_ev, "points": rows,
        "locpot_fractional_c_windows": windows,
        "fit": {
            "slope_e_per_v": float(slope), "intercept_e": float(intercept),
            "zero_charge_potential_v": float(-intercept / slope) if abs(slope) >= 1e-12 else None,
            "r_squared": float(1 - residual / total),
        },
    }


class ElectrochemicalCorrection(BaseModel):
    """One explicitly named correction applied to a state or reaction edge."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    correction_kind: str = Field(min_length=1)
    energy_ev: float
    evidence_ref: str = Field(min_length=1)

    @field_validator("energy_ev")
    @classmethod
    def require_finite_energy(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("correction energy must be finite")
        return value


class QualifiedEnergyState(BaseModel):
    """A parsed energy state with the identity and evidence needed for mixing."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    state_ref: str = Field(min_length=1)
    total_energy_ev: float
    structure_identity_ref: str = Field(min_length=1)
    energy_source_ref: str = Field(min_length=1)
    method_profile_ref: str = Field(min_length=1)
    convergence_gate_ref: str = Field(min_length=1)
    convergence_gate_status: Literal["pass", "fail", "blocked"]
    structure_identity_gate_ref: str = Field(min_length=1)
    structure_identity_gate_status: Literal["pass", "fail", "blocked"]
    reference_state_refs: tuple[str, ...] = Field(min_length=1)
    correction_terms: tuple[ElectrochemicalCorrection, ...] = ()

    @field_validator("total_energy_ev")
    @classmethod
    def require_finite_total_energy(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("state energy must be finite")
        return value

    @field_validator("reference_state_refs")
    @classmethod
    def require_unique_reference_states(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item for item in value):
            raise ValueError("reference_state_refs must contain non-empty refs")
        if len(set(value)) != len(value):
            raise ValueError("reference_state_refs must be unique")
        return value


class ElectrochemicalReactionRequest(ModelingRequestBase):
    """Inputs for a configurable reaction-edge free-energy derivation.

    ``protons_consumed`` and ``electrons_consumed`` are positive counts for
    particles consumed by the reaction. The v2 reservoir convention uses
    ``+n_e delta_U_SHE`` and ``+n_H kT ln(10) delta_pH``. A missing convention
    identifies historical v1 inputs, which require explicit legacy replay.
    Selecting reaction_bookkeeping explicitly adds baseline reservoirs and
    conservation checks under v3; v2 retains its baseline-inclusive convention.
    Selecting correction_accounting additionally checks physical coverage in v4.
    Selecting uncertainty requires that coverage and propagates declarations in v5.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    edge_ref: str = Field(min_length=1)
    stoichiometry: dict[str, float] = Field(min_length=2)
    states: tuple[QualifiedEnergyState, ...] = Field(min_length=2)
    method_profile_ref: str = Field(min_length=1)
    reference_state_refs: tuple[str, ...] = Field(min_length=1)
    protons_consumed: float = Field(default=0.0, ge=0)
    electrons_consumed: float = Field(default=0.0, ge=0)
    potential_v: float = 0.0
    potential_reference_v: float = 0.0
    potential_reference_ref: str = Field(min_length=1)
    potential_evidence_ref: str | None = None
    potential_reference_evidence_ref: str | None = None
    ph: float = 0.0
    ph_reference: float = 0.0
    ph_reference_ref: str = Field(min_length=1)
    ph_evidence_ref: str | None = None
    ph_reference_evidence_ref: str | None = None
    temperature_k: float = Field(default=298.15, gt=0)
    temperature_evidence_ref: str | None = None
    correction_terms: tuple[ElectrochemicalCorrection, ...] = ()
    reservoir_convention: ElectrochemicalReservoirConvention | None = None
    reaction_bookkeeping: ElectrochemicalBookkeepingSpec | None = None
    correction_accounting: EnergyCorrectionAccountingSpec | None = None
    uncertainty: LinearUncertaintySpec | None = None

    @field_validator("stoichiometry")
    @classmethod
    def validate_stoichiometry(cls, value: dict[str, float]) -> dict[str, float]:
        if any(not key for key in value):
            raise ValueError("stoichiometry state refs must be non-empty")
        if any(not math.isfinite(coefficient) for coefficient in value.values()):
            raise ValueError("stoichiometry coefficients must be finite")
        if any(coefficient == 0 for coefficient in value.values()):
            raise ValueError("stoichiometry coefficients must be non-zero")
        if not any(coefficient > 0 for coefficient in value.values()):
            raise ValueError("stoichiometry must contain a product coefficient")
        if not any(coefficient < 0 for coefficient in value.values()):
            raise ValueError("stoichiometry must contain a reactant coefficient")
        return value

    @field_validator(
        "potential_v",
        "potential_reference_v",
        "ph",
        "ph_reference",
        "temperature_k",
        "protons_consumed",
        "electrons_consumed",
    )
    @classmethod
    def require_finite_conditions(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("electrochemical conditions must be finite")
        return value

    @field_validator("reference_state_refs")
    @classmethod
    def require_unique_edge_references(cls, value: tuple[str, ...]) -> tuple[str, ...]:
        if any(not item for item in value):
            raise ValueError("reference_state_refs must contain non-empty refs")
        if len(set(value)) != len(value):
            raise ValueError("reference_state_refs must be unique")
        return value

    @model_validator(mode="after")
    def validate_state_bindings(self) -> ElectrochemicalReactionRequest:
        state_refs = [state.state_ref for state in self.states]
        if len(set(state_refs)) != len(state_refs):
            raise ValueError("reaction states must have unique state_ref values")
        if set(self.stoichiometry) != set(state_refs):
            raise ValueError("stoichiometry must bind exactly the supplied reaction states")
        if any(state.method_profile_ref != self.method_profile_ref for state in self.states):
            raise ValueError("all reaction states must use the declared method profile")
        if any(
            state.convergence_gate_status != "pass"
            or state.structure_identity_gate_status != "pass"
            for state in self.states
        ):
            raise ValueError(
                "reaction labels require passing convergence and structure identity gates"
            )
        edge_refs = set(self.reference_state_refs)
        if any(not set(state.reference_state_refs).issubset(edge_refs) for state in self.states):
            raise ValueError("reaction edge reference_state_refs do not cover state references")
        condition_refs = (
            self.potential_evidence_ref,
            self.potential_reference_evidence_ref,
            self.ph_evidence_ref,
            self.ph_reference_evidence_ref,
            self.temperature_evidence_ref,
        )
        if self.uncertainty is not None and any(not ref for ref in condition_refs):
            raise ValueError("v5 uncertainty requires source evidence for all reaction conditions")
        if self.uncertainty is None and any(ref is not None for ref in condition_refs):
            raise ValueError("condition evidence refs require explicit uncertainty input")
        return self


_ReactionLabelVersion = Literal[
    "chem_compute_vasp.electrochemical_reaction_label.v1",
    "chem_compute_vasp.electrochemical_reaction_label.v2",
    "chem_compute_vasp.electrochemical_reaction_label.v3",
    "chem_compute_vasp.electrochemical_reaction_label.v4",
    "chem_compute_vasp.electrochemical_reaction_label.v5",
]


class ElectrochemicalReactionLabel(BaseModel):
    """Deterministic, provenance-bound label suitable for a downstream dataset row."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal[
        "chem_compute_vasp.electrochemical_reaction_label.v1",
        "chem_compute_vasp.electrochemical_reaction_label.v2",
        "chem_compute_vasp.electrochemical_reaction_label.v3",
        "chem_compute_vasp.electrochemical_reaction_label.v4",
        "chem_compute_vasp.electrochemical_reaction_label.v5",
    ] = "chem_compute_vasp.electrochemical_reaction_label.v1"
    edge_ref: str
    method_profile_ref: str
    state_refs: tuple[str, ...]
    reference_state_refs: tuple[str, ...]
    evidence_refs: tuple[str, ...]
    stoichiometry: dict[str, float]
    potential_v: float
    potential_reference_v: float
    potential_reference_ref: str
    ph: float
    ph_reference: float
    ph_reference_ref: str
    temperature_k: float
    state_energy_sum_ev: float
    state_correction_ev: float
    edge_correction_ev: float
    potential_correction_ev: float
    ph_correction_ev: float
    reaction_free_energy_ev: float
    baseline_reservoir_energy_ev: float | None = None
    reaction_bookkeeping_result: ReactionBookkeepingResult | None = None
    correction_accounting_result: EnergyCorrectionAccountingResult | None = None
    uncertainty_result: LinearUncertaintyResult | None = None
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    derivation_inputs: dict[str, object] = Field(default_factory=dict)
    qualification_ceiling: str = "engineering_validation"
    warnings: tuple[str, ...] = (
        "electrochemical_label_requires_independent_convergence_and_reference_review",
        "label_is_not_a_scientific_claim_or_model_validation",
    )

    @model_validator(mode="after")
    def require_versioned_bookkeeping(self) -> ElectrochemicalReactionLabel:
        if self.contract_version.endswith((".v3", ".v4", ".v5")):
            if (
                self.reaction_bookkeeping_result is None
                or self.baseline_reservoir_energy_ev is None
            ):
                raise ValueError(
                    "v3/v4/v5 labels require bookkeeping result and baseline reservoir energy"
                )
        elif (
            self.reaction_bookkeeping_result is not None
            or self.baseline_reservoir_energy_ev is not None
        ):
            raise ValueError("bookkeeping fields require a v3/v4/v5 label")
        if self.contract_version.endswith((".v4", ".v5")) != (
            self.correction_accounting_result is not None
        ):
            raise ValueError("correction accounting result requires and is required by v4/v5")
        if self.contract_version.endswith(".v5") != (self.uncertainty_result is not None):
            raise ValueError("uncertainty result requires and is required by v5")
        return self

    @model_serializer(mode="wrap")
    def omit_absent_bookkeeping(self, handler: SerializerFunctionWrapHandler) -> Any:
        payload = handler(self)
        if self.reaction_bookkeeping_result is None:
            payload.pop("reaction_bookkeeping_result", None)
            payload.pop("baseline_reservoir_energy_ev", None)
        if self.correction_accounting_result is None:
            payload.pop("correction_accounting_result", None)
        if self.uncertainty_result is None:
            payload.pop("uncertainty_result", None)
        return payload

    def as_dataset_row(self) -> dict[str, object]:
        """Return scalar features/target while retaining source identity fields."""
        row = {
            "dataset_row_contract_version": self.contract_version.replace(
                "electrochemical_reaction_label", "electrochemical_dataset_row"
            ),
            "reaction_edge_ref": self.edge_ref,
            "derivation_inputs": self.derivation_inputs,
            "structure_identity_refs": sorted(
                {
                    state["structure_identity_ref"]
                    for state in cast(
                        "list[dict[str, Any]]", self.derivation_inputs.get("states", [])
                    )
                }
            ),
            "method_profile_ref": self.method_profile_ref,
            "state_refs": list(self.state_refs),
            "reference_state_refs": list(self.reference_state_refs),
            "evidence_refs": list(self.evidence_refs),
            "stoichiometry": self.stoichiometry,
            "potential_v": self.potential_v,
            "potential_reference_v": self.potential_reference_v,
            "potential_reference_ref": self.potential_reference_ref,
            "ph": self.ph,
            "ph_reference": self.ph_reference,
            "ph_reference_ref": self.ph_reference_ref,
            "temperature_k": self.temperature_k,
            "reaction_free_energy_ev": self.reaction_free_energy_ev,
            "input_sha256": self.input_sha256,
            "qualification_ceiling": self.qualification_ceiling,
        }
        if self.reaction_bookkeeping_result is not None:
            row["baseline_reservoir_energy_ev"] = self.baseline_reservoir_energy_ev
            row["reaction_bookkeeping_result"] = self.reaction_bookkeeping_result.model_dump(
                mode="json"
            )
        if self.correction_accounting_result is not None:
            row["correction_accounting_result"] = self.correction_accounting_result.model_dump(
                mode="json"
            )
        if self.uncertainty_result is not None:
            row["uncertainty_result"] = self.uncertainty_result.model_dump(mode="json")
        row["label_sha256"] = hashlib.sha256(
            json.dumps(row, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")
        ).hexdigest()
        return row


def derive_electrochemical_reaction_label(
    request: ElectrochemicalReactionRequest,
    *,
    allow_legacy_v1_replay: bool = False,
) -> ElectrochemicalReactionLabel:
    """Derive ``G`` for a reaction edge using explicit CHE and correction inputs."""

    request = ElectrochemicalReactionRequest.model_validate(request.model_dump(mode="python"))
    request.validate_decisions()
    legacy = request.reservoir_convention is None
    if legacy and not allow_legacy_v1_replay:
        raise ValueError(
            "explicit reservoir_convention required; v1 requires allow_legacy_v1_replay"
        )
    bookkeeping = None
    if request.reaction_bookkeeping is not None:
        if request.reservoir_convention is None:
            raise ValueError("reaction bookkeeping requires an explicit reservoir_convention")
        bookkeeping = evaluate_electrochemical_bookkeeping(
            request.reaction_bookkeeping,
            stoichiometry=request.stoichiometry,
            state_bindings={
                state.state_ref: (state.structure_identity_ref, state.structure_identity_gate_ref)
                for state in request.states
            },
            reference_state_refs=request.reference_state_refs,
            convention=request.reservoir_convention,
            temperature_k=request.temperature_k,
            potential_reference_v=request.potential_reference_v,
            potential_reference_ref=request.potential_reference_ref,
            ph_reference=request.ph_reference,
            ph_reference_ref=request.ph_reference_ref,
            electrons_consumed=request.electrons_consumed,
            protons_consumed=request.protons_consumed,
        )
    correction_accounting = None
    if request.correction_accounting is not None:
        if request.reaction_bookkeeping is None:
            raise ValueError("correction accounting requires explicit reaction bookkeeping")
        correction_accounting = evaluate_electrochemical_correction_accounting(
            request.correction_accounting,
            edge_ref=request.edge_ref,
            states=[state.model_dump(mode="json") for state in request.states],
            edge_corrections=[term.model_dump(mode="json") for term in request.correction_terms],
            bookkeeping=request.reaction_bookkeeping,
            potential_reference_ref=request.potential_reference_ref,
            ph_reference_ref=request.ph_reference_ref,
        )
    states = {state.state_ref: state for state in request.states}
    state_energy_sum = sum(
        request.stoichiometry[state_ref] * states[state_ref].total_energy_ev for state_ref in states
    )
    state_correction = sum(
        request.stoichiometry[state_ref]
        * sum(term.energy_ev for term in states[state_ref].correction_terms)
        for state_ref in states
    )
    edge_correction = sum(term.energy_ev for term in request.correction_terms)
    if request.reservoir_convention is None:
        potential_correction = -request.electrons_consumed * (
            request.potential_v - request.potential_reference_v
        )
        ph_correction = (
            request.protons_consumed
            * 8.617333262145e-5
            * request.temperature_k
            * math.log(10.0)
            * (request.ph - request.ph_reference)
        )
    else:
        potential_correction, ph_correction = electrochemical_reservoir_corrections(
            convention=request.reservoir_convention,
            electrons_consumed=request.electrons_consumed,
            protons_consumed=request.protons_consumed,
            potential_v=request.potential_v,
            potential_reference_v=request.potential_reference_v,
            ph=request.ph,
            ph_reference=request.ph_reference,
            temperature_k=request.temperature_k,
        )
    reaction_free_energy = (
        state_energy_sum + state_correction + edge_correction + potential_correction + ph_correction
    )
    if bookkeeping is not None:
        reaction_free_energy += bookkeeping.baseline_reservoir_energy_ev
    if not math.isfinite(reaction_free_energy):
        raise ValueError("reaction free energy must remain finite")
    payload = request.model_dump(mode="json", exclude={"decision_context"})
    uncertainty = None
    if request.uncertainty is not None:
        if correction_accounting is None:
            raise ValueError("uncertainty requires explicit correction accounting")
        uncertainty = evaluate_electrochemical_uncertainty(
            request.uncertainty, derivation_inputs=payload
        )
    else:
        payload.pop("uncertainty")
        for field in (
            "potential_evidence_ref",
            "potential_reference_evidence_ref",
            "ph_evidence_ref",
            "ph_reference_evidence_ref",
            "temperature_evidence_ref",
        ):
            payload.pop(field)
    if correction_accounting is None:
        payload.pop("correction_accounting")
    if bookkeeping is None:
        payload.pop("reaction_bookkeeping")
    if legacy:
        payload.pop("reservoir_convention")
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return ElectrochemicalReactionLabel(
        contract_version=cast(
            "_ReactionLabelVersion",
            f"chem_compute_vasp.electrochemical_reaction_label.v{5 if uncertainty else (4 if correction_accounting else (3 if bookkeeping else (1 if legacy else 2)))}",
        ),
        edge_ref=request.edge_ref,
        method_profile_ref=request.method_profile_ref,
        state_refs=tuple(sorted(states)),
        reference_state_refs=tuple(sorted(request.reference_state_refs)),
        stoichiometry=request.stoichiometry,
        potential_v=request.potential_v,
        potential_reference_v=request.potential_reference_v,
        potential_reference_ref=request.potential_reference_ref,
        ph=request.ph,
        ph_reference=request.ph_reference,
        ph_reference_ref=request.ph_reference_ref,
        temperature_k=request.temperature_k,
        evidence_refs=tuple(
            sorted(
                {
                    ref
                    for state in request.states
                    for ref in (
                        state.energy_source_ref,
                        state.convergence_gate_ref,
                        state.convergence_gate_status,
                        state.structure_identity_gate_ref,
                        state.structure_identity_gate_status,
                        state.structure_identity_ref,
                        *state.reference_state_refs,
                        *(term.evidence_ref for term in state.correction_terms),
                    )
                }
                | {term.evidence_ref for term in request.correction_terms}
                | {request.potential_reference_ref, request.ph_reference_ref}
                | (set(bookkeeping.gate.evidence_refs) if bookkeeping else set())
                | (
                    set(correction_accounting.gate.evidence_refs)
                    if correction_accounting
                    else set()
                )
                | (set(uncertainty.gate.evidence_refs) if uncertainty else set())
            )
        ),
        state_energy_sum_ev=state_energy_sum,
        state_correction_ev=state_correction,
        edge_correction_ev=edge_correction,
        potential_correction_ev=potential_correction,
        ph_correction_ev=ph_correction,
        reaction_free_energy_ev=reaction_free_energy,
        baseline_reservoir_energy_ev=(
            bookkeeping.baseline_reservoir_energy_ev if bookkeeping else None
        ),
        reaction_bookkeeping_result=bookkeeping,
        correction_accounting_result=correction_accounting,
        uncertainty_result=uncertainty,
        input_sha256=hashlib.sha256(encoded).hexdigest(),
        derivation_inputs=payload,
    )
