from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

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

if TYPE_CHECKING:
    from chem_compute_core.engine_worker import (
        EngineWorkerServices,
        PreparedEngineWorkload,
        WorkerExecutionRequest,
    )


class MlEngine:
    engine_id = "ml.default"
    engine_family = EngineFamily("ml")

    def probe(self, context: RuntimeContext) -> ProbeResult:
        return ProbeResult(
            plugin_id=self.engine_id,
            ok=True,
            message="ML manifest/metric adapters available; trainer and model support are runner-specific.",
            capabilities=[
                "render:explicit_training_manifest",
                "worker:explicit_random_forest_training_archive",
                "worker:explicit_random_forest_candidate_inference",
                "parse:verified_finite_metrics_json",
                "parse:verified_random_forest_archive_validation",
                "analyze:reported_metrics_only",
                "analyze:recomputed_archive_validation",
                "submit:authorized_runner",
            ],
        )

    def validate_task(self, task: CalculationTask) -> GateResult:
        from chem_compute_core.local_engine_files import local_reference_path, validate_task_files

        from chem_compute_ml.local_output import validate_training_manifest

        gate = validate_task_files(task, family=self.engine_family)
        if gate.status != GateStatus.PASS:
            return gate
        try:
            if len(task.input_refs) != 1:
                raise ValueError("one_training_manifest_required")
            validate_training_manifest(local_reference_path(task.input_refs[0]))
        except (ValueError, KeyError, OSError) as exc:
            return gate.model_copy(update={"status": GateStatus.BLOCKED, "blockers": [str(exc)]})
        return gate

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle:
        from chem_compute_core.local_engine_files import materialize_task_files

        return materialize_task_files(task, workdir, gate=self.validate_task(task))

    def submit(self, request: RunnerSubmitRequest, runner: RunnerPort) -> RunnerSubmitResult:
        return runner.submit(request)

    def prepare_worker_workload(
        self, request: WorkerExecutionRequest, *, services: EngineWorkerServices | None = None
    ) -> PreparedEngineWorkload:
        if request.workload_kind == "random_forest_candidate_inference.v1":
            from chem_compute_ml.candidate_worker import prepare_candidate_inference_worker

            return prepare_candidate_inference_worker(request, services=services)
        from chem_compute_ml.training_worker import prepare_training_worker

        return prepare_training_worker(request)

    def observe(self, request: RunnerPollRequest, runner: RunnerPort) -> RunnerQueueStatus:
        return runner.poll(request)

    def collect(
        self,
        request: RunnerArtifactCollectionRequest,
        runner: RunnerPort,
    ) -> RunnerArtifactCollectionResult:
        return runner.collect_artifacts(request)

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult:
        from chem_compute_ml.collected_training import parse_collected_ml_artifacts

        return parse_collected_ml_artifacts(artifacts)

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        archives = parsed.data.get("training_archives")
        return AnalysisResult(
            task_id=parsed.task_id,
            analyzer_id="ml.collected_training.v1" if archives else "ml.reported_metrics.v1",
            summary={
                "files": parsed.data["files"],
                "analysis_scope": (
                    "collected_training_validation" if archives else "reported_numeric_metrics_only"
                ),
                **({"training_archives": archives} if archives else {}),
                "independent_evaluation_verified": False,
                "scientifically_qualified": False,
            },
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        return RecoveryPlan(
            recoverable=False,
            strategy="Preserve checkpoint/data split/seed identity and create a new task; no automatic training replay or model promotion.",
        )
