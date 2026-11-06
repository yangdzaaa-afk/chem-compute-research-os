from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any, Final

from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactBundle,
    CalculationTask,
    EngineFamily,
    FailureRecord,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    MaterializedInputFile,
    MethodProfile,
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

from chem_compute_vasp.task_families import ForbiddenSideEffectError

VASP_DRY_RUN_METHOD_PROFILE_ID: Final = "vasp.dry_run.skeleton.v1"

VASP_DRY_RUN_METHOD_PROFILE: Final = MethodProfile(
    profile_id=VASP_DRY_RUN_METHOD_PROFILE_ID,
    version="0.1.0",
    engine_family=EngineFamily.VASP,
    software_versions=["VASP not invoked; dry-run plugin skeleton only"],
    parameters={
        "mode": "dry_run_input_skeleton",
        "real_compute": False,
        "writes_files": False,
        "required_input_files": ["POSCAR", "INCAR", "KPOINTS"],
    },
    convergence={"not_applicable": "No VASP run or convergence decision is performed."},
    validator_gate_ids=["vasp.default.validate"],
    citation_refs=[
        "docs/06_ENGINE_PLUGIN_CONTRACT.md",
        "docs/11_SCIENTIFIC_WORKFLOW_CONTRACT.md",
    ],
    known_limitations=[
        "Engineering skeleton only; cannot support accepted or external scientific claims.",
        "No POTCAR selection, INCAR defaults, KPOINTS policy, VASP binary, or convergence gate is executed.",
    ],
)

DEFAULT_METHOD_PROFILES: Final = {
    VASP_DRY_RUN_METHOD_PROFILE.profile_id: VASP_DRY_RUN_METHOD_PROFILE
}

_DRY_RUN_INPUT_LIMITATION: Final = (
    "Preview metadata only; no final VASP input approval or filesystem write is performed."
)


class VaspEngine:
    engine_id = "vasp.default"
    engine_family = EngineFamily.VASP

    def __init__(self, method_profiles: Mapping[str, MethodProfile] | None = None) -> None:
        self._method_profiles = dict(method_profiles or DEFAULT_METHOD_PROFILES)

    def probe(self, context: RuntimeContext) -> ProbeResult:
        return ProbeResult(
            plugin_id=self.engine_id,
            ok=True,
            message="VASP input preview and verified output parser available; submission uses VaspSubmissionService",
            capabilities=[
                f"method_profile:{VASP_DRY_RUN_METHOD_PROFILE.profile_id}",
                "render_inputs:explicit_input_files_or_dry_run_preview",
                "submit:VaspSubmissionService_only",
                "parse:verified_outcar_xml_oszicar",
            ],
        )

    def validate_task(self, task: CalculationTask) -> GateResult:
        if task.engine_family != self.engine_family:
            return GateResult(
                gate_id=f"{self.engine_id}.validate",
                status=GateStatus.FAIL,
                severity=Severity.HIGH,
                message=(
                    f"VASP engine cannot validate task for engine family "
                    f"{task.engine_family.value}."
                ),
                blockers=["engine_family_mismatch"],
                recommendations=["Route the task to a matching engine plugin."],
            )

        if task.input_refs:
            from chem_compute_core.local_engine_files import validate_task_files

            return validate_task_files(
                task,
                family=self.engine_family,
                required_names={"INCAR", "POSCAR", "KPOINTS", "POTCAR"},
            )

        profile = self._method_profiles.get(str(task.method_profile_id))
        if profile is None:
            return GateResult(
                gate_id=f"{self.engine_id}.validate",
                status=GateStatus.FAIL,
                severity=Severity.MEDIUM,
                message=f"Unsupported VASP method profile: {task.method_profile_id}.",
                blockers=["unsupported_method_profile"],
                recommendations=[
                    f"Use {VASP_DRY_RUN_METHOD_PROFILE.profile_id} for dry-run skeleton validation."
                ],
            )

        if task.method_profile is not None and task.method_profile.version != profile.version:
            return GateResult(
                gate_id=f"{self.engine_id}.validate",
                status=GateStatus.FAIL,
                severity=Severity.MEDIUM,
                message=(
                    f"VASP method profile version mismatch for {profile.profile_id}: "
                    f"task requested {task.method_profile.version}, plugin supports {profile.version}."
                ),
                blockers=["method_profile_version_mismatch"],
                recommendations=[
                    "Update the task method profile reference to the supported version."
                ],
            )

        return GateResult(
            gate_id=f"{self.engine_id}.validate",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="VASP dry-run plugin skeleton validation passed.",
            evidence_refs=[profile.profile_id],
        )

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle:
        gate = self.validate_task(task)
        if gate.status != GateStatus.PASS:
            raise ValueError(gate.message)

        if task.input_refs:
            from chem_compute_core.local_engine_files import materialize_task_files

            return materialize_task_files(task, workdir, gate=gate)

        profile = self._method_profiles[str(task.method_profile_id)]
        required_inputs = [str(item) for item in profile.parameters["required_input_files"]]
        return MaterializedInputBundle(
            task_id=task.task_id,
            workdir=workdir,
            command_preview=[
                f"dry-run: render VASP input skeleton for profile {profile.profile_id}",
                *[f"required-input: {name}" for name in required_inputs],
                "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
            ],
            file_manifest=_build_dry_run_input_manifest(),
        )

    def submit(self, request: RunnerSubmitRequest, runner: RunnerPort) -> RunnerSubmitResult:
        raise ForbiddenSideEffectError(
            "Direct VASP engine submission is disabled; use VaspSubmissionService."
        )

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
        from chem_compute_core.log_stream import scan_text_log

        from chem_compute_vasp.fixture_replay import IONIC_SUMMARY_PATTERN
        from chem_compute_vasp.text_output import stream_outcar_summary, stream_vasprun_summary

        files = {}
        refs = []
        if len(artifacts.artifacts) > 128:
            raise ValueError("artifact_count_exceeds_128")
        for artifact in artifacts.artifacts:
            path = verify_artifact_file(artifact)
            if path.name == "OUTCAR":
                value = stream_outcar_summary(path)
            elif path.name == "vasprun.xml":
                value = stream_vasprun_summary(path)
            elif path.name == "OSZICAR":
                value = {"ionic_step_count": 0, "last_energy_ev": None}

                def consume(text: str, value: Any = value) -> None:
                    matches = list(IONIC_SUMMARY_PATTERN.finditer(text))
                    value["ionic_step_count"] += len(matches)
                    if matches:
                        value["last_energy_ev"] = float(matches[-1][2])

                value.update(scan_text_log(path, consume))
            else:
                continue
            if value["source_sha256"] != artifact.sha256.lower() or value["truncated"]:
                raise ValueError("artifact_changed_during_parsing")
            files[path.name] = value
            refs.append(artifact.artifact_id)
        if not files:
            raise ValueError("supported_vasp_output_artifacts_missing")
        return ParsedResult(
            task_id=artifacts.artifacts[0].producer_ref or artifacts.run_id,
            parser_id="vasp.verified_text_outputs.v1",
            data={"files": files},
            artifact_refs=refs,
        )

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        files = parsed.data["files"]
        outcar = files.get("OUTCAR", {})
        blockers = []
        if not outcar:
            blockers.append("outcar_required_for_completion_check")
        elif (
            not outcar.get("completed") or outcar.get("nelm_reached") or outcar.get("error_markers")
        ):
            blockers.append("outcar_incomplete_or_explicit_failure")
        if files.get("vasprun.xml", {}).get("xml_well_formed") is False:
            blockers.append("malformed_vasprun_xml")
        return AnalysisResult(
            task_id=parsed.task_id,
            analyzer_id="vasp.output_integrity.v1",
            summary={
                "files": files,
                "validation_scope": "output_integrity_only",
                "scientifically_qualified": False,
            },
            gate_results=[
                GateResult(
                    gate_id="vasp.output_integrity.v1",
                    status=GateStatus.BLOCKED if blockers else GateStatus.PASS,
                    severity=Severity.HIGH if blockers else Severity.INFO,
                    message="Output integrity only; convergence thresholds, structure identity and method suitability require their task gates.",
                    blockers=blockers,
                )
            ],
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        return RecoveryPlan(
            recoverable=False,
            strategy="Inspect failure evidence and prepare verified inputs in a new task directory; no implicit parameter changes or resubmission.",
        )


def create_vasp_engine() -> VaspEngine:
    return VaspEngine()


def _build_dry_run_input_manifest() -> list[MaterializedInputFile]:
    return [
        MaterializedInputFile(
            relative_path="POSCAR",
            role="structure_input",
            description=(
                "VASP structure input placeholder; no coordinates are rendered in this fixture."
            ),
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_DRY_RUN_INPUT_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="INCAR",
            role="parameter_input",
            description="VASP parameter input placeholder; no INCAR tags are rendered.",
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_DRY_RUN_INPUT_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="KPOINTS",
            role="kpoint_input",
            description="VASP k-point input placeholder; no mesh or path is rendered.",
            write_mode="dry_run_preview",
            would_write=False,
            limitations=[_DRY_RUN_INPUT_LIMITATION],
        ),
        MaterializedInputFile(
            relative_path="POTCAR",
            role="pseudopotential_input",
            description="VASP pseudopotential input placeholder; no POTCAR is selected.",
            write_mode="selection_required",
            would_write=False,
            limitations=[
                "POTCAR is listed as a required VASP input role, but no pseudopotential "
                "is selected or rendered in this dry-run fixture."
            ],
        ),
    ]
