from __future__ import annotations

import hashlib
import json
from importlib.metadata import PackageNotFoundError, version
from typing import Any

from chem_compute_core.contracts import EngineFamily, ScientificDecisionContext
from pydantic import BaseModel, ConfigDict, Field

from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class ModelingRequestBase(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    request_id: str = Field(min_length=1)
    # Local candidate generation and analysis can be exploratory.  The MCP
    # controlled route still requires this context at the router boundary.
    decision_context: ScientificDecisionContext | None = None

    def validate_decisions(self, *, require_context: bool = False) -> None:
        if self.decision_context is None:
            if require_context:
                raise ValueError(
                    "decision_context is required for this controlled modeling operation"
                )
            return
        self.decision_context.validate_engine_bindings(
            research_decision_package_ref=self.decision_context.research_decision_package_ref,
            method_decision_ref=self.decision_context.method_decision_ref,
            modeling_decision_ref=self.decision_context.modeling_decision_ref,
            parameter_decision_set_refs=self.decision_context.parameter_decision_set_refs,
        )
        self.decision_context.require_decision_consumption(EngineFamily.VASP)


class LocalModelCandidate(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    candidate_id: str = Field(min_length=1)
    operation: str = Field(min_length=1)
    source_structure_ref: str = Field(min_length=1)
    structure: LocalStructureSnapshot
    decision_context: ScientificDecisionContext | None = None
    algorithm_id: str = Field(min_length=1)
    algorithm_version: str = Field(min_length=1)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    output_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] = Field(default_factory=dict)
    qualification_ceiling: str = "engineering_validation"

    @classmethod
    def issue(
        cls,
        *,
        candidate_id: str,
        operation: str,
        source_structure_ref: str,
        structure: LocalStructureSnapshot,
        decision_context: ScientificDecisionContext | None,
        algorithm_id: str,
        algorithm_version: str,
        input_payload: dict[str, Any],
        warnings: tuple[str, ...] = (),
        metadata: dict[str, Any] | None = None,
    ) -> LocalModelCandidate:
        input_sha256 = _hash(input_payload)
        output_sha256 = _hash(structure.payload())
        warning_items = list(warnings)
        if decision_context is None:
            warning_items.append(
                "exploratory_structure_result_not_bound_to_scientific_decision_context"
            )
        return cls(
            candidate_id=candidate_id,
            operation=operation,
            source_structure_ref=source_structure_ref,
            structure=structure,
            decision_context=decision_context,
            algorithm_id=algorithm_id,
            algorithm_version=algorithm_version,
            input_sha256=input_sha256,
            output_sha256=output_sha256,
            warnings=tuple(dict.fromkeys(warning_items)),
            metadata={} if metadata is None else metadata,
        )


def _hash(payload: Any) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def require_dependency(name: str, import_name: str | None = None) -> Any:
    try:
        module = __import__(import_name or name)
    except ImportError as exc:
        raise RuntimeError(
            f"{name} is required for this modeling operation; install the VASP modeling extra"
        ) from exc
    return module


def dependency_version(distribution: str) -> str:
    try:
        return version(distribution)
    except PackageNotFoundError as exc:
        raise RuntimeError(f"{distribution} installation metadata is unavailable") from exc
