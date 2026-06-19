from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Final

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
    MethodProfile,
    ParsedResult,
    ProbeResult,
    RecoveryPlan,
    RunHandle,
    Runner,
    RunObservation,
    RuntimeContext,
    Severity,
)

from chem_compute_vasp.fixture_replay import OSZICAR_FIXTURE_REPLAY_PARSER_ID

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


class VaspEngine:
    engine_id = "vasp.default"
    engine_family = EngineFamily.VASP

    def __init__(self, method_profiles: Mapping[str, MethodProfile] | None = None) -> None:
        self._method_profiles = dict(method_profiles or DEFAULT_METHOD_PROFILES)

    def probe(self, context: RuntimeContext) -> ProbeResult:
        return ProbeResult(
            plugin_id=self.engine_id,
            ok=True,
            message="VASP no-real-compute plugin skeleton available",
            capabilities=[
                f"method_profile:{VASP_DRY_RUN_METHOD_PROFILE.profile_id}",
                "render_inputs:dry_run_no_write",
                "submit:runner_port_only",
                "parse:oszicar_fixture_replay",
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

        profile = self._method_profiles[str(task.method_profile_id)]
        required_inputs = [str(item) for item in profile.parameters["required_input_files"]]
        return MaterializedInputBundle(
            task_id=task.task_id,
            workdir=workdir,
            command_preview=[
                f"dry-run: render VASP input skeleton for profile {profile.profile_id}",
                *[f"required-input: {name}" for name in required_inputs],
                "no-real-compute: VASP execution is delegated to an authorized Runner",
            ],
        )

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
        return ParsedResult(
            task_id="unknown",
            parser_id=OSZICAR_FIXTURE_REPLAY_PARSER_ID,
            data={
                "parser_mode": "fixture_replay_entrypoint",
                "artifact_count": len(artifacts.artifacts),
            },
            artifact_refs=[artifact.artifact_id for artifact in artifacts.artifacts],
        )

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:
        return AnalysisResult(
            task_id=parsed.task_id, analyzer_id=f"{self.engine_id}.stub_analyzer", summary={}
        )

    def recover(self, failure: FailureRecord) -> RecoveryPlan:
        return RecoveryPlan(recoverable=False, strategy="no stub recovery")


def create_vasp_engine() -> VaspEngine:
    return VaspEngine()
