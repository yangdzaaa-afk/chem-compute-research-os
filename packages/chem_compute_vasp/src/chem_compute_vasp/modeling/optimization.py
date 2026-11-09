from __future__ import annotations

from collections.abc import Callable
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_vasp.modeling.adapters import snapshot_from_ase, snapshot_to_ase
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class CalculatorSpec(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    calculator_ref: str = Field(min_length=1)
    distribution: str = Field(min_length=1)
    version: str = Field(min_length=1)
    model_revision: str | None = None
    weights_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    device: str = Field(default="cpu", min_length=1)
    precision: str = Field(default="float64", min_length=1)
    deterministic_seed: int | None = None


class CalculatorRegistry:
    """Process-local registry that fails closed on unregistered calculator specs."""

    def __init__(self) -> None:
        self._entries: dict[str, tuple[CalculatorSpec, Callable[[], Any]]] = {}

    def register(self, spec: CalculatorSpec, factory: Callable[[], Any]) -> None:
        if spec.calculator_ref in self._entries:
            raise ValueError(f"calculator is already registered: {spec.calculator_ref}")
        self._entries[spec.calculator_ref] = (spec, factory)

    def resolve(self, spec: CalculatorSpec) -> Any:
        try:
            registered_spec, factory = self._entries[spec.calculator_ref]
        except KeyError as exc:
            raise ValueError(f"calculator is not registered: {spec.calculator_ref}") from exc
        if registered_spec != spec:
            raise ValueError("calculator spec does not match the registered identity")
        if dependency_version(spec.distribution) != spec.version:
            raise ValueError("calculator distribution version does not match the registered spec")
        return factory()


class GeometryOptimizationRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    calculator_spec: CalculatorSpec
    optimizer_id: Literal["BFGS", "LBFGS", "FIRE"] = "BFGS"
    fmax_ev_per_angstrom: float = Field(default=0.05, gt=0, le=1)
    max_steps: int = Field(default=200, ge=1, le=10000)


def optimize_geometry_candidate(
    request: GeometryOptimizationRequest,
    *,
    calculator: Any,
) -> LocalModelCandidate:
    """Run an injected ASE calculator locally; no calculator resolution is implicit."""
    # Exploration may use an unbound engineering preconditioner.  The
    # controlled MCP route enforces the durable decision context before this
    # handler is reached; the local adapter must still be useful in assist
    # mode.
    request.validate_decisions()
    if calculator is None:
        raise ValueError("an explicit calculator instance is required")
    from ase.optimize import BFGS, FIRE, LBFGS

    optimizer_types = {"BFGS": BFGS, "LBFGS": LBFGS, "FIRE": FIRE}
    atoms = snapshot_to_ase(request.source_structure)
    atoms.calc = calculator
    optimizer = optimizer_types[request.optimizer_id](atoms, logfile=None)
    converged = bool(
        optimizer.run(
            fmax=request.fmax_ev_per_angstrom,
            steps=request.max_steps,
        )
    )
    snapshot = snapshot_from_ase(
        atoms,
        structure_id=f"{request.request_id}.optimized",
        constraints=request.source_structure.constraints,
    )
    return LocalModelCandidate.issue(
        candidate_id=f"{request.request_id}.optimized.candidate",
        operation="geometry_preoptimization",
        source_structure_ref=request.source_structure.structure_id,
        structure=snapshot,
        decision_context=request.decision_context,
        algorithm_id=f"ase.optimize.{request.optimizer_id}",
        algorithm_version=dependency_version("ase"),
        input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
        warnings=(
            "local_calculator_optimization_is_a_candidate_preconditioner_and_not_vasp_evidence",
        ),
        metadata={
            "calculator_ref": request.calculator_spec.calculator_ref,
            "calculator_distribution": request.calculator_spec.distribution,
            "calculator_version": request.calculator_spec.version,
            "calculator_model_revision": request.calculator_spec.model_revision,
            "calculator_weights_sha256": request.calculator_spec.weights_sha256,
            "calculator_device": request.calculator_spec.device,
            "calculator_precision": request.calculator_spec.precision,
            "calculator_deterministic_seed": request.calculator_spec.deterministic_seed,
            "optimizer_id": request.optimizer_id,
            "converged": converged,
            "steps": int(getattr(optimizer, "nsteps", 0)),
        },
    )


class CandidateRankingRequest(ModelingRequestBase):
    candidate_scores_ev: dict[str, float] = Field(min_length=1)
    ranking_policy_ref: str = Field(min_length=1)


def rank_candidates(request: CandidateRankingRequest) -> tuple[tuple[str, float], ...]:
    """Return a deterministic score ordering; scores remain screening evidence only."""
    request.validate_decisions()
    return tuple(
        sorted(
            (
                (str(candidate), float(score))
                for candidate, score in request.candidate_scores_ev.items()
            ),
            key=lambda item: (item[1], item[0]),
        )
    )
