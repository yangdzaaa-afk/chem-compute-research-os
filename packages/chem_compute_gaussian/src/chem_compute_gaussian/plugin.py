from __future__ import annotations

from pathlib import Path

from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactBundle,
    ArtifactStore,
    CalculationTask,
    ComputeAuthorization,
    EngineFamily,
    FailureRecord,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    ParsedResult,
    ProbeResult,
    RecoveryPlan,
    RunHandle,
    Runner,
    RunObservation,
    RuntimeContext,
    Severity,
)


class GaussianEngine:
    engine_id = "gaussian.default"
    engine_family = EngineFamily("gaussian")

    def probe(self, context: RuntimeContext) -> ProbeResult:
        return ProbeResult(plugin_id=self.engine_id, ok=True, message="stub plugin available")

    def validate_task(self, task: CalculationTask) -> GateResult:
        return GateResult(
            gate_id=f"{self.engine_id}.validate",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="stub validation passed",
        )

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle:
        return MaterializedInputBundle(task_id=task.task_id, workdir=workdir)

    def submit(
        self, bundle: MaterializedInputBundle, runner: Runner, authorization: ComputeAuthorization
    ) -> RunHandle:
        return runner.submit(bundle, authorization)

    def observe(self, handle: RunHandle) -> RunObservation:
        return RunObservation(
            run_id=handle.run_id,
            status="unknown",
            message="runner-owned observation not implemented in stub",
        )

    def collect(self, handle: RunHandle, artifact_store: ArtifactStore) -> ArtifactBundle:
        return ArtifactBundle(run_id=handle.run_id)

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult:
        return ParsedResult(task_id="unknown", parser_id=f"{self.engine_id}.stub_parser", data={})

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        return AnalysisResult(
            task_id=parsed.task_id, analyzer_id=f"{self.engine_id}.stub_analyzer", summary={}
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        return RecoveryPlan(recoverable=False, strategy="no stub recovery")
