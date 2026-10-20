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
)


class MdEngine:
    engine_id = "md.default"
    engine_family = EngineFamily("md")

    def probe(self, context: RuntimeContext) -> ProbeResult:
        return ProbeResult(
            plugin_id=self.engine_id,
            ok=True,
            message="MD prepared-input and XVG/log adapters available; GROMACS executable is runner-specific.",
            capabilities=[
                "render:explicit_local_tpr",
                "parse:verified_xvg_or_mdrun_log",
                "analyze:time_series_summary_only",
                "submit:authorized_runner",
            ],
        )

    def validate_task(self, task: CalculationTask) -> GateResult:
        from chem_compute_core.local_engine_files import local_reference_path, validate_task_files

        gate = validate_task_files(task, family=self.engine_family)
        if gate.status == GateStatus.PASS and not any(
            local_reference_path(ref).suffix.lower() == ".tpr" for ref in task.input_refs
        ):
            return gate.model_copy(
                update={"status": GateStatus.BLOCKED, "blockers": ["prepared_tpr_required"]}
            )
        return gate

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle:
        from chem_compute_core.local_engine_files import materialize_task_files

        return materialize_task_files(task, workdir, gate=self.validate_task(task))

    def submit(self, request: RunnerSubmitRequest, runner: RunnerPort) -> RunnerSubmitResult:
        return runner.submit(request)

    def observe(self, request: RunnerPollRequest, runner: RunnerPort) -> RunnerQueueStatus:
        return runner.poll(request)

    def collect(
        self,
        request: RunnerArtifactCollectionRequest,
        runner: RunnerPort,
    ) -> RunnerArtifactCollectionResult:
        return runner.collect_artifacts(request)

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult:
        from chem_compute_md.local_output import parse_md_artifacts

        return parse_md_artifacts(artifacts)

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        return AnalysisResult(
            task_id=parsed.task_id,
            analyzer_id="md.collected_series_summary.v1",
            summary={
                "files": parsed.data["files"],
                "analysis_scope": "raw_series_and_log_summary_only",
                "rdf_normalized": False,
                "diffusion_qualified": False,
                "scientifically_qualified": False,
            },
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        from chem_compute_md.recovery import classify_md_failure

        return classify_md_failure(failure)
