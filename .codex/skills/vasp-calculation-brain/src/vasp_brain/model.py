"""Small, JSON-safe handoff contracts for external VASP executors."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, is_dataclass
from typing import Any, Literal

from .errors import ContractError

Status = Literal["confirmed", "reported", "inferred", "proposed", "unknown", "superseded"]
Basis = Literal["official_default", "official_example", "paper", "case", "validated_here", "proposed"]


def _json_value(value: Any) -> Any:
    if is_dataclass(value):
        return {key: _json_value(item) for key, item in asdict(value).items()}
    if isinstance(value, dict):
        return {str(key): _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_value(item) for item in value]
    return value


@dataclass(frozen=True)
class Evidence:
    evidence_id: str
    claim: str
    source_id: str
    source_type: str
    status: Status = "unknown"
    vasp_versions: list[str] = field(default_factory=list)
    applies_to: list[str] = field(default_factory=list)
    excludes: list[str] = field(default_factory=list)
    url: str = ""
    citation: str = ""
    notes: str = ""

    def validate(self) -> list[str]:
        errors: list[str] = []
        for field_name in ("evidence_id", "claim", "source_id", "source_type"):
            if not getattr(self, field_name).strip():
                errors.append(f"{field_name} must be non-empty")
        if self.status not in {"confirmed", "reported", "inferred", "proposed", "unknown", "superseded"}:
            errors.append(f"unsupported evidence status: {self.status}")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Evidence":
        _require(data, ("evidence_id", "claim", "source_id", "source_type"), "Evidence")
        item = cls(**{key: data[key] for key in cls.__dataclass_fields__ if key in data})
        _raise_if_invalid(item.validate(), "Evidence")
        return item


@dataclass(frozen=True)
class ParameterRecommendation:
    name: str
    value: Any
    role: str
    basis: Basis = "proposed"
    conditions: list[str] = field(default_factory=list)
    vasp_versions: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.name.strip():
            errors.append("parameter name must be non-empty")
        if not self.role.strip():
            errors.append(f"parameter {self.name or '<unknown>'} needs a role")
        if self.basis not in {"official_default", "official_example", "paper", "case", "validated_here", "proposed"}:
            errors.append(f"unsupported parameter basis: {self.basis}")
        return errors

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ParameterRecommendation":
        _require(data, ("name", "value", "role"), "ParameterRecommendation")
        item = cls(**{key: data[key] for key in cls.__dataclass_fields__ if key in data})
        _raise_if_invalid(item.validate(), "ParameterRecommendation")
        return item


@dataclass(frozen=True)
class StepSpec:
    step_id: str
    depends_on: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    parameters: list[ParameterRecommendation] = field(default_factory=list)
    acceptance: list[str] = field(default_factory=list)
    stop_conditions: list[str] = field(default_factory=list)
    external_request: dict[str, Any] = field(default_factory=dict)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.step_id.strip():
            errors.append("step_id must be non-empty")
        for parameter in self.parameters:
            errors.extend(f"{self.step_id}: {error}" for error in parameter.validate())
        return errors

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "StepSpec":
        _require(data, ("step_id",), "StepSpec")
        params = [ParameterRecommendation.from_dict(item) for item in data.get("parameters", [])]
        item = cls(
            step_id=data["step_id"],
            depends_on=list(data.get("depends_on", [])),
            files=list(data.get("files", [])),
            parameters=params,
            acceptance=list(data.get("acceptance", [])),
            stop_conditions=list(data.get("stop_conditions", [])),
            external_request=dict(data.get("external_request", {})),
        )
        _raise_if_invalid(item.validate(), "StepSpec")
        return item


@dataclass(frozen=True)
class TaskSpec:
    objective: str
    observable: str = "unknown"
    system: dict[str, Any] = field(default_factory=dict)
    constraints: list[str] = field(default_factory=list)
    available_files: list[str] = field(default_factory=list)
    vasp_version: str = "unknown"
    blocking_unknowns: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        return ["objective must be non-empty"] if not self.objective.strip() else []

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TaskSpec":
        _require(data, ("objective",), "TaskSpec")
        item = cls(**{key: data[key] for key in cls.__dataclass_fields__ if key in data})
        _raise_if_invalid(item.validate(), "TaskSpec")
        return item


@dataclass(frozen=True)
class CalculationPlan:
    plan_id: str
    objective: str
    system: dict[str, Any] = field(default_factory=dict)
    vasp: dict[str, Any] = field(default_factory=dict)
    workflow: str = "unknown"
    assumptions: list[dict[str, Any]] = field(default_factory=list)
    steps: list[StepSpec] = field(default_factory=list)
    external_requests: list[dict[str, Any]] = field(default_factory=list)
    required_return: list[str] = field(default_factory=list)
    blocking_unknowns: list[str] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        errors: list[str] = []
        if not self.plan_id.strip():
            errors.append("plan_id must be non-empty")
        if not self.objective.strip():
            errors.append("objective must be non-empty")
        ids = {step.step_id for step in self.steps}
        if len(ids) != len(self.steps):
            errors.append("step IDs must be unique")
        for step in self.steps:
            errors.extend(step.validate())
            errors.extend(f"{step.step_id}: unknown dependency {dependency}" for dependency in step.depends_on if dependency not in ids)
        from .graph import dependency_layers
        _, graph_errors = dependency_layers([{"id": step.step_id, "depends_on": step.depends_on} for step in self.steps])
        errors.extend(error for error in graph_errors if error not in errors)
        return errors

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CalculationPlan":
        _require(data, ("plan_id", "objective"), "CalculationPlan")
        item = cls(
            plan_id=data["plan_id"],
            objective=data["objective"],
            system=dict(data.get("system", {})),
            vasp=dict(data.get("vasp", {})),
            workflow=data.get("workflow", "unknown"),
            assumptions=list(data.get("assumptions", [])),
            steps=[StepSpec.from_dict(step) for step in data.get("steps", [])],
            external_requests=list(data.get("external_requests", [])),
            required_return=list(data.get("required_return", [])),
            blocking_unknowns=list(data.get("blocking_unknowns", [])),
            evidence_ids=list(data.get("evidence_ids", [])),
        )
        _raise_if_invalid(item.validate(), "CalculationPlan")
        return item


@dataclass(frozen=True)
class RunFeedback:
    run_id: str
    plan_id: str = "unknown"
    execution: dict[str, Any] = field(default_factory=dict)
    inputs: dict[str, Any] = field(default_factory=dict)
    observations: dict[str, Any] = field(default_factory=dict)
    files: dict[str, Any] = field(default_factory=dict)
    diagnostics: list[dict[str, Any]] = field(default_factory=list)
    returned_by: str = "external-tool"
    evidence_ids: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        return ["run_id must be non-empty"] if not self.run_id.strip() else []

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "RunFeedback":
        _require(data, ("run_id",), "RunFeedback")
        item = cls(**{key: data[key] for key in cls.__dataclass_fields__ if key in data})
        _raise_if_invalid(item.validate(), "RunFeedback")
        return item


@dataclass(frozen=True)
class Assessment:
    run_id: str
    execution: dict[str, Any] = field(default_factory=dict)
    numerical: dict[str, Any] = field(default_factory=dict)
    physical: dict[str, Any] = field(default_factory=dict)
    findings: list[dict[str, Any]] = field(default_factory=list)
    next_actions: list[dict[str, Any]] = field(default_factory=list)
    blocking_unknowns: list[str] = field(default_factory=list)

    def validate(self) -> list[str]:
        return ["run_id must be non-empty"] if not self.run_id.strip() else []

    def to_dict(self) -> dict[str, Any]:
        return _json_value(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Assessment":
        _require(data, ("run_id",), "Assessment")
        item = cls(**{key: data[key] for key in cls.__dataclass_fields__ if key in data})
        _raise_if_invalid(item.validate(), "Assessment")
        return item


def _require(data: dict[str, Any], fields: tuple[str, ...], name: str) -> None:
    missing = [field for field in fields if field not in data]
    if missing:
        raise ContractError(f"{name} missing required fields: {', '.join(missing)}")


def _raise_if_invalid(errors: list[str], name: str) -> None:
    if errors:
        raise ContractError(f"{name} invalid: {'; '.join(errors)}")
