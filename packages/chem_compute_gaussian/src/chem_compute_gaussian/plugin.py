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
        return ProbeResult(
            plugin_id=self.engine_id,
            ok=True,
            message="Gaussian input/log adapters available; executable availability is runner-specific.",
            capabilities=[
                "render:explicit_local_gjf_com",
                "parse:verified_gaussian_log",
                "analyze:output_integrity_only",
                "submit:authorized_runner",
            ],
        )

    def validate_task(self, task: CalculationTask) -> GateResult:
        from chem_compute_core.local_engine_files import local_reference_path, validate_task_files

        from chem_compute_gaussian.toolkit import audit_input_text

        gate = validate_task_files(task, family=self.engine_family)
        if gate.status != GateStatus.PASS:
            return gate
        paths = [local_reference_path(ref) for ref in task.input_refs]
        if len(paths) != 1 or paths[0].suffix.lower() not in {".gjf", ".com"}:
            return gate.model_copy(
                update={
                    "status": GateStatus.BLOCKED,
                    "blockers": ["one_gaussian_input_file_required"],
                }
            )
        if paths[0].stat().st_size > 2_000_000:
            return gate.model_copy(
                update={"status": GateStatus.BLOCKED, "blockers": ["gaussian_input_size_limit"]}
            )
        audit = audit_input_text({"path": str(paths[0])})
        if audit["blockers"]:
            return gate.model_copy(
                update={"status": GateStatus.BLOCKED, "blockers": audit["blockers"]}
            )
        return gate

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle:
        from chem_compute_core.local_engine_files import materialize_task_files

        return materialize_task_files(task, workdir, gate=self.validate_task(task))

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
        from chem_compute_core.local_engine_files import verify_artifact_file

        from chem_compute_gaussian.toolkit import parse_gaussian_file

        logs = [
            artifact
            for artifact in artifacts.artifacts
            if Path(artifact.uri).suffix.lower() in {".log", ".out"}
        ]
        if len(logs) != 1:
            raise ValueError("one_gaussian_output_artifact_required")
        artifact = logs[0]
        path = verify_artifact_file(artifact)
        parsed = parse_gaussian_file({"path": str(path), "use_cclib": False})["parsed"]
        if parsed["source_sha256"] != artifact.sha256.lower():
            raise ValueError("artifact_changed_before_parsing")
        return ParsedResult(
            task_id=artifact.producer_ref or artifacts.run_id,
            parser_id="gaussian.complete_log.v1",
            data=parsed,
            artifact_refs=[artifact.artifact_id],
        )

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        from chem_compute_gaussian.toolkit import gate_gaussian_result

        result = gate_gaussian_result("single_point", {"parsed": parsed.data})
        return AnalysisResult(
            task_id=parsed.task_id,
            analyzer_id="gaussian.output_integrity.v1",
            summary={
                "status": result["status"],
                "energy_hartree": parsed.data.get("last_scf_energy_hartree"),
                "normal_termination": parsed.data.get("normal_termination"),
                "family_evidence": parsed.data.get("family_evidence", {}),
                "validation_scope": "output_integrity_only",
                "scientifically_qualified": False,
            },
            gate_results=[
                GateResult(
                    gate_id="gaussian.output_integrity.v1",
                    status=GateStatus.PASS if result["status"] == "PASS" else GateStatus.BLOCKED,
                    severity=Severity.INFO if result["status"] == "PASS" else Severity.HIGH,
                    message="Output integrity only; family/method scientific qualification remains separate.",
                    blockers=result["blockers"],
                )
            ],
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        return RecoveryPlan(
            recoverable=False,
            strategy="Inspect the recorded failure and recover verified inputs into a new project task; automatic method changes/resubmission are disabled.",
        )
