from __future__ import annotations

from pathlib import Path

from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactBundle,
    CalculationTask,
    EngineFamily,
    FailureRecord,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    ParsedResult,
    ProbeResult,
    RecoveryPlan,
    RunnerArtifactCollectionRequest,
    RunnerArtifactCollectionResult,
    RunnerPollRequest,
    RunnerPort,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
    RuntimeContext,
    Severity,
)

from chem_compute_gaussian.postprocess import (
    GaussianPostprocessRunnerPackage,
    dispatch_gaussian_postprocess_node,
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

    def submit(self, request: RunnerSubmitRequest, runner: RunnerPort) -> RunnerSubmitResult:
        return runner.submit(request)

    def submit_postprocess(
        self,
        package: GaussianPostprocessRunnerPackage,
        runner: RunnerPort,
    ) -> RunnerSubmitResult:
        return dispatch_gaussian_postprocess_node(package, runner)

    def observe(self, request: RunnerPollRequest, runner: RunnerPort) -> RunnerQueueStatus:
        return runner.poll(request)

    def collect(
        self,
        request: RunnerArtifactCollectionRequest,
        runner: RunnerPort,
    ) -> RunnerArtifactCollectionResult:
        return runner.collect_artifacts(request)

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult:
        return ParsedResult(task_id="unknown", parser_id=f"{self.engine_id}.stub_parser", data={})

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        return AnalysisResult(
            task_id=parsed.task_id, analyzer_id=f"{self.engine_id}.stub_analyzer", summary={}
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        return RecoveryPlan(recoverable=False, strategy="no stub recovery")
