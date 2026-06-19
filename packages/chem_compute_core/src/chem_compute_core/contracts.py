from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field


class EngineFamily(StrEnum):
    VASP = "vasp"
    GAUSSIAN = "gaussian"
    MD = "md"
    ML = "ml"
    LITERATURE = "literature"
    KNOWLEDGE = "knowledge"
    OTHER = "other"


class GateStatus(StrEnum):
    PASS = "pass"
    WARN = "warn"
    FAIL = "fail"
    BLOCKED = "blocked"
    NOT_APPLICABLE = "not_applicable"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class GateResult(BaseModel):
    gate_id: str
    status: GateStatus
    severity: Severity = Severity.INFO
    message: str
    evidence_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)


class CalculationTask(BaseModel):
    task_id: str
    engine_family: EngineFamily
    method_profile_id: str
    input_refs: list[str] = Field(default_factory=list)
    requested_properties: list[str] = Field(default_factory=list)
    campaign_id: str | None = None
    hypothesis_refs: list[str] = Field(default_factory=list)


class RuntimeContext(BaseModel):
    workspace: Path
    environment: str = "development"
    metadata: dict[str, Any] = Field(default_factory=dict)


class ProbeResult(BaseModel):
    plugin_id: str
    ok: bool
    message: str
    capabilities: list[str] = Field(default_factory=list)


class MaterializedInputBundle(BaseModel):
    task_id: str
    workdir: Path
    artifact_refs: list[str] = Field(default_factory=list)
    command_preview: list[str] = Field(default_factory=list)


class ComputeAuthorization(BaseModel):
    authorization_id: str
    operator: str
    purpose: str
    allowed_plugins: list[str]
    allowed_runner_profiles: list[str]
    max_walltime_minutes: int
    expires_at: str
    allowed_commands: list[str] = Field(default_factory=list)
    stop_conditions: list[str] = Field(default_factory=list)


class RunHandle(BaseModel):
    run_id: str
    task_id: str
    runner_profile_id: str
    external_id: str | None = None


class RunObservation(BaseModel):
    run_id: str
    status: str
    observed_at: datetime = Field(default_factory=datetime.utcnow)
    message: str = ""


class ArtifactReceipt(BaseModel):
    artifact_id: str
    uri: str
    sha256: str
    byte_size: int
    media_type: str
    role: str
    producing_run_id: str | None = None


class ArtifactBundle(BaseModel):
    run_id: str
    artifacts: list[ArtifactReceipt] = Field(default_factory=list)


class ParsedResult(BaseModel):
    task_id: str
    parser_id: str
    data: dict[str, Any]
    artifact_refs: list[str] = Field(default_factory=list)


class AnalysisResult(BaseModel):
    task_id: str
    analyzer_id: str
    summary: dict[str, Any]
    gate_results: list[GateResult] = Field(default_factory=list)


class FailureRecord(BaseModel):
    run_id: str
    failure_type: str
    message: str
    evidence_refs: list[str] = Field(default_factory=list)


class RecoveryPlan(BaseModel):
    recoverable: bool
    strategy: str
    actions: list[str] = Field(default_factory=list)
    gate_result: GateResult | None = None


@runtime_checkable
class Runner(Protocol):
    profile_id: str

    def submit(
        self,
        bundle: MaterializedInputBundle,
        authorization: ComputeAuthorization,
    ) -> RunHandle: ...

    def observe(self, handle: RunHandle) -> RunObservation: ...


@runtime_checkable
class ArtifactStore(Protocol):
    def register_file(
        self, path: Path, role: str, producing_run_id: str | None = None
    ) -> ArtifactReceipt: ...


@runtime_checkable
class CalculationEngine(Protocol):
    engine_id: str
    engine_family: EngineFamily

    def probe(self, context: RuntimeContext) -> ProbeResult: ...

    def validate_task(self, task: CalculationTask) -> GateResult: ...

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle: ...

    def submit(
        self,
        bundle: MaterializedInputBundle,
        runner: Runner,
        authorization: ComputeAuthorization,
    ) -> RunHandle: ...

    def observe(self, handle: RunHandle) -> RunObservation: ...

    def collect(self, handle: RunHandle, artifact_store: ArtifactStore) -> ArtifactBundle: ...

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult: ...

    def analyze(self, parsed: ParsedResult) -> AnalysisResult: ...

    def recover(self, failure: FailureRecord) -> RecoveryPlan: ...
