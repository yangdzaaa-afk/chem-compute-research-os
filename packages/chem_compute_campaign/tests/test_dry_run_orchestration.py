from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from chem_compute_core.contracts import (
    AnalysisResult,
    ArtifactBundle,
    CalculationTask,
    ClaimEligibility,
    ClaimReleaseState,
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    EvidenceLevel,
    FailureRecord,
    GateResult,
    GateStatus,
    MaterializedInputBundle,
    ParsedResult,
    RecoveryPlan,
    RunHandle,
    RunObservation,
    RuntimeContext,
    Severity,
)
from chem_compute_core.noop_runner import NoOpRunner
from chem_compute_core.plugin import PluginRegistry

from chem_compute_campaign import CampaignDryRunSpec, orchestrate_campaign_dry_run
from chem_compute_vasp import VASP_DRY_RUN_METHOD_PROFILE, create_vasp_engine


class RecordingEngine:
    engine_id = "campaign.fake"
    engine_family = EngineFamily.OTHER

    def __init__(self) -> None:
        self.validated_tasks: list[CalculationTask] = []
        self.rendered_tasks: list[CalculationTask] = []
        self.rendered_workdirs: list[Path] = []

    def probe(self, context: RuntimeContext):  # pragma: no cover - not used in this slice
        raise NotImplementedError

    def validate_task(self, task: CalculationTask) -> GateResult:
        self.validated_tasks.append(task)
        return GateResult(
            gate_id="campaign.fake.validate",
            status=GateStatus.PASS,
            severity=Severity.INFO,
            message="Fake engine validation passed.",
        )

    def render_inputs(self, task: CalculationTask, workdir: Path) -> MaterializedInputBundle:
        self.rendered_tasks.append(task)
        self.rendered_workdirs.append(workdir)
        return MaterializedInputBundle(
            task_id=task.task_id,
            workdir=workdir,
            command_preview=["noop:campaign-dry-run"],
        )

    def submit(
        self,
        bundle: MaterializedInputBundle,
        runner,
        authorization: ComputeAuthorization,
    ) -> RunHandle:  # pragma: no cover - campaign uses the no-op helper directly
        return runner.submit(bundle, authorization)

    def observe(self, handle: RunHandle) -> RunObservation:  # pragma: no cover
        raise NotImplementedError

    def collect(self, handle: RunHandle, artifact_store) -> ArtifactBundle:  # pragma: no cover
        raise NotImplementedError

    def parse(self, artifacts: ArtifactBundle) -> ParsedResult:  # pragma: no cover
        raise NotImplementedError

    def analyze(self, parsed: ParsedResult) -> AnalysisResult:  # pragma: no cover
        raise NotImplementedError

    def recover(self, failure: FailureRecord) -> RecoveryPlan:  # pragma: no cover
        raise NotImplementedError


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.campaign.task-0016",
        operator="assistant",
        purpose="Validate campaign dry-run orchestration without external compute.",
        allowed_plugins=["campaign.fake"],
        allowed_runner_profiles=["local.noop"],
        allowed_commands=["noop:campaign-dry-run"],
        max_walltime_minutes=5,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        stop_conditions=["any external command requested"],
    )


def test_campaign_dry_run_orchestrates_engine_noop_run_and_draft_claim(tmp_path) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.alpha",
        requested_properties=["energy"],
    )

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.alpha",
            hypothesis_id="hypothesis.alpha",
            hypothesis_text="Candidate alpha may lower the dry-run objective.",
            task=task,
            engine_id="campaign.fake",
            claim_text="Candidate alpha dry-run orchestration is wired.",
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    assert engine.validated_tasks == [task]
    assert engine.rendered_tasks == [task]
    assert engine.rendered_workdirs == [tmp_path]
    assert receipt.campaign_id == "campaign.alpha"
    assert receipt.hypothesis_ref.ref_id == "hypothesis.alpha"
    assert receipt.hypothesis_ref.ref_type == "hypothesis"
    assert [node.node_id for node in receipt.workflow_graph.nodes] == [
        "hypothesis_refine",
        "render_engine_inputs",
        "compute_run",
        "update_knowledge",
        "claim_review",
    ]
    assert [
        (edge.source_node_id, edge.target_node_id) for edge in receipt.workflow_graph.edges
    ] == [
        ("hypothesis_refine", "render_engine_inputs"),
        ("render_engine_inputs", "compute_run"),
        ("compute_run", "update_knowledge"),
        ("update_knowledge", "claim_review"),
    ]
    assert receipt.validation_gate.status == GateStatus.PASS
    assert receipt.input_bundle.command_preview == ["noop:campaign-dry-run"]
    assert receipt.run_receipt.handle.runner_profile_id == "local.noop"
    assert receipt.evidence_record.level == EvidenceLevel.DRY_RUN
    assert receipt.evidence_record.claim_eligibility == ClaimEligibility.ENGINEERING_VALIDATION
    assert receipt.evidence_record.artifact_refs == [
        DomainRef(ref_id=receipt.run_receipt.artifact_receipts[0].artifact_id, ref_type="artifact")
    ]
    assert receipt.evidence_record.provenance_event_refs == [
        DomainRef(ref_id=event.event_id, ref_type="provenance_event")
        for event in receipt.run_receipt.provenance_events
    ]
    assert "No real compute was executed." in receipt.evidence_record.limitations
    assert receipt.draft_claim.state == ClaimReleaseState.DRAFT
    assert receipt.draft_claim.evidence_refs == [receipt.evidence_record.ref()]
    assert receipt.draft_claim.release_policy_ref.ref_type == "claim_release_policy"
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_binds_vasp_parser_replay_evidence(tmp_path) -> None:
    engine = create_vasp_engine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="vasp.default")
    task = CalculationTask(
        task_id="task.campaign.vasp.parser-replay",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        campaign_id="campaign.vasp.parser-replay",
        requested_properties=["dry_run_input_wiring"],
    )

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.vasp.parser-replay",
            hypothesis_id="hypothesis.vasp.parser-replay",
            hypothesis_text="Parser replay evidence should bind into campaign dry-run receipts.",
            task=task,
            engine_id="vasp.default",
            claim_text="Dry-run parser replay evidence is inspectable.",
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=ComputeAuthorization(
            authorization_id="auth.campaign.vasp.parser-replay",
            operator="assistant",
            purpose="Validate campaign dry-run parser replay evidence without external compute.",
            allowed_plugins=["vasp.default"],
            allowed_runner_profiles=["local.noop"],
            allowed_commands=[
                "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
                "required-input: POSCAR",
                "required-input: INCAR",
                "required-input: KPOINTS",
                "no-real-compute: VASP execution is delegated to an authorized Runner",
            ],
            max_walltime_minutes=5,
            expires_at=datetime.now(UTC) + timedelta(days=1),
            stop_conditions=["any external command requested"],
        ),
        workdir=tmp_path,
    )

    assert receipt.evidence_record.metadata["parser_replay"]["parser_id"] == (
        "vasp.oszicar.fixture_replay.v1"
    )
    assert receipt.evidence_record.metadata["parser_replay"]["artifact_id"] == (
        "artifact.fixture.oszicar.minimal"
    )
    assert receipt.evidence_record.metadata["parser_replay"]["convergence_summary"] == {
        "ionic_steps_completed": 2,
        "latest_ionic_step": 2,
        "latest_electronic_iterations": 1,
        "latest_solver": "DAV",
        "electronic_converged": True,
        "ionic_converged": False,
        "latest_delta_energy_ev": -1.0,
    }
    assert (
        DomainRef(ref_id="vasp.oszicar.fixture_replay.parser_quality", ref_type="gate_result")
        in receipt.evidence_record.gate_refs
    )
    assert (
        DomainRef(
            ref_id="prov.parser_replay.artifact.fixture.oszicar.minimal",
            ref_type="provenance_event",
        )
        in receipt.evidence_record.provenance_event_refs
    )
