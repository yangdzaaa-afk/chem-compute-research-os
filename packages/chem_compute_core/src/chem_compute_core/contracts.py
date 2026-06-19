from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field, model_validator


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


class SystemKind(StrEnum):
    MOLECULE = "molecule"
    PERIODIC_STRUCTURE = "periodic_structure"
    SURFACE = "surface"
    TRAJECTORY = "trajectory"
    DATASET = "dataset"
    OTHER = "other"


class QuantityKind(StrEnum):
    ENERGY = "energy"
    FORCE = "force"
    STRESS = "stress"
    LENGTH = "length"
    ANGLE = "angle"
    TEMPERATURE = "temperature"
    PRESSURE = "pressure"
    CHARGE = "charge"
    FREQUENCY = "frequency"
    DIMENSIONLESS = "dimensionless"
    OTHER = "other"


class ArtifactRole(StrEnum):
    INPUT = "input"
    RENDERED_INPUT = "rendered_input"
    RAW_OUTPUT = "raw_output"
    PARSED_RESULT = "parsed_result"
    ANALYSIS_RESULT = "analysis_result"
    LOG = "log"
    REPORT = "report"
    EVIDENCE_PACKET = "evidence_packet"
    MODEL = "model"
    OTHER = "other"


class RunStatus(StrEnum):
    PLANNED = "planned"
    AUTHORIZED = "authorized"
    SUBMITTED = "submitted"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    BLOCKED = "blocked"
    UNKNOWN = "unknown"


class ProvenanceEventKind(StrEnum):
    TASK_DEFINED = "task_defined"
    INPUT_RENDERED = "input_rendered"
    RUN_AUTHORIZED = "run_authorized"
    RUN_SUBMITTED = "run_submitted"
    RUN_OBSERVED = "run_observed"
    RUN_COMPLETED = "run_completed"
    ARTIFACT_REGISTERED = "artifact_registered"
    RESULT_PARSED = "result_parsed"
    ANALYSIS_COMPLETED = "analysis_completed"
    GATE_EVALUATED = "gate_evaluated"
    CLAIM_RELEASED = "claim_released"
    RUN_FAILED = "run_failed"


class DomainRef(BaseModel):
    ref_id: str
    ref_type: str


class Quantity(BaseModel):
    kind: QuantityKind
    value: float | int | str
    unit: str
    uncertainty: float | None = None


class MethodProfileRef(BaseModel):
    profile_id: str
    version: str


class MethodProfile(BaseModel):
    profile_id: str
    version: str
    engine_family: EngineFamily
    software_versions: list[str] = Field(min_length=1)
    parameters: dict[str, Any] = Field(min_length=1)
    convergence: dict[str, Any] = Field(min_length=1)
    validator_gate_ids: list[str] = Field(min_length=1)
    citation_refs: list[str] = Field(min_length=1)
    known_limitations: list[str] = Field(min_length=1)

    def ref(self) -> MethodProfileRef:
        return MethodProfileRef(profile_id=self.profile_id, version=self.version)


class ScientificSystem(BaseModel):
    system_id: str
    kind: SystemKind
    composition: str | None = None
    structure_ref: DomainRef | None = None
    molecule_ref: DomainRef | None = None
    trajectory_ref: DomainRef | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.system_id, ref_type="system")


class GateResult(BaseModel):
    gate_id: str
    status: GateStatus
    severity: Severity = Severity.INFO
    message: str
    evidence_refs: list[str] = Field(default_factory=list)
    blockers: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    metrics: dict[str, Quantity] = Field(default_factory=dict)


class CalculationTask(BaseModel):
    task_id: str
    engine_family: EngineFamily
    method_profile_id: str | None = None
    method_profile: MethodProfileRef | None = None
    system_ref: DomainRef | None = None
    input_refs: list[str] = Field(default_factory=list)
    requested_properties: list[str] = Field(default_factory=list)
    campaign_id: str | None = None
    hypothesis_refs: list[str] = Field(default_factory=list)

    @model_validator(mode="after")
    def sync_method_profile_id(self) -> CalculationTask:
        if self.method_profile is not None and self.method_profile_id is None:
            self.method_profile_id = self.method_profile.profile_id
        if self.method_profile_id is None:
            raise ValueError("method_profile_id or method_profile is required")
        return self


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
    expires_at: datetime
    allowed_commands: list[str] = Field(default_factory=list)
    stop_conditions: list[str] = Field(default_factory=list)

    def ref(self) -> DomainRef:
        return DomainRef(ref_id=self.authorization_id, ref_type="compute_authorization")


class RunHandle(BaseModel):
    run_id: str
    task_id: str
    runner_profile_id: str
    external_id: str | None = None


class RunObservation(BaseModel):
    run_id: str
    status: RunStatus | str
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    message: str = ""


class ArtifactReceipt(BaseModel):
    artifact_id: str
    uri: str
    sha256: str
    byte_size: int
    media_type: str
    role: ArtifactRole | str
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


class WorkflowNode(BaseModel):
    node_id: str
    task_ref: DomainRef
    depends_on: list[str] = Field(default_factory=list)


class WorkflowEdge(BaseModel):
    source_node_id: str
    target_node_id: str
    relation: str = "depends_on"


class WorkflowGraph(BaseModel):
    graph_id: str
    nodes: list[WorkflowNode] = Field(min_length=1)
    edges: list[WorkflowEdge] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_edges_reference_known_nodes(self) -> WorkflowGraph:
        node_ids = {node.node_id for node in self.nodes}
        for edge in self.edges:
            if edge.source_node_id not in node_ids or edge.target_node_id not in node_ids:
                raise ValueError("workflow edges must reference known node ids")
        return self


class ProvenanceEvent(BaseModel):
    event_id: str
    kind: ProvenanceEventKind
    occurred_at: datetime = Field(default_factory=lambda: datetime.now(UTC))
    task_ref: DomainRef | None = None
    run_ref: DomainRef | None = None
    authorization_ref: DomainRef | None = None
    artifact_refs: list[DomainRef] = Field(default_factory=list)
    gate_refs: list[DomainRef] = Field(default_factory=list)
    parent_event_refs: list[DomainRef] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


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
