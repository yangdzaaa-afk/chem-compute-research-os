from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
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
from chem_compute_ops.task_center import (
    LocalExecutionReadinessPackageModel,
    TaskCenterAdmissionState,
)

from chem_compute_campaign import CampaignDryRunSpec, orchestrate_campaign_dry_run
from chem_compute_vasp import (
    VASP_DRY_RUN_METHOD_PROFILE,
    VaspInputPreviewRequest,
    build_vasp_preview_materialized_input_bundle,
    compile_vasp_input_preview,
    create_vasp_engine,
    evaluate_vasp_input_materialization_readiness,
    preview_vasp_input_materialization_authorization,
)

VASP_INPUT_PREVIEW_FIXTURE_PATH = (
    Path(__file__).resolve().parents[3]
    / "fixtures"
    / "vasp"
    / "adsorption_minimal_request.json"
)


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
    return build_compute_authorization_from_ticket(
        _authorization_ticket(),
        operator="assistant",
        purpose="Validate campaign dry-run orchestration without external compute.",
    )


def _authorization_ticket():
    return issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="auth.ticket.campaign.task-0016",
            approval_decision_ref="approval.decision.campaign.task-0016",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=["noop_runner_admission"],
            runner_profile_refs=["local.noop"],
            allowed_commands=["noop:campaign-dry-run"],
            resource_limits={
                "plugins": ["campaign.fake"],
                "max_walltime_minutes": 5,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0,
            },
            target_environment="local",
            stop_conditions=["any external command requested"],
            expires_at=datetime.now(UTC) + timedelta(days=1),
        )
    )


def _task_center_readiness(campaign_id: str) -> LocalExecutionReadinessPackageModel:
    return LocalExecutionReadinessPackageModel(
        readiness_package_id="local.execution_readiness.taskcenter.admission.adsorption.001",
        admission_state=TaskCenterAdmissionState.ADMITTED,
        research_decision_package_ref="research-decision.rq.mission.adsorption.co2.ni111",
        campaign_ref=campaign_id,
        task_graph_ref="task-graph.research-decision.rq.mission.adsorption.co2.ni111",
        task_graph_contract_version="chem_compute_campaign.research_decision_task_graph.v2",
        source_package_sha256="a" * 64,
        task_graph_sha256="b" * 64,
        task_node_refs=["domain_task_plan"],
        task_center_admission_ref="taskcenter.admission.adsorption.001",
        task_center_state_ref="taskcenter.state.taskcenter.admission.adsorption.001",
        state_explanation_ref="state.explanation.taskcenter.admission.adsorption.001",
        state_explanation_current_state="ready_to_dispatch",
        node_readiness={"domain_task_plan": "admitted"},
        next_actions=["await_taskcenter_persistence_slice"],
        authorization_ticket_refs=["authorization.ticket.vasp-preview.001"],
        artifact_expectation_refs=[
            "artifact.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        provenance_expectation_refs=[
            "provenance.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        evidence_expectation_refs=[
            "evidence.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        requested_side_effect_level="P0",
        qualification_ceiling="engineering_validation_only",
        operator="assistant.fixture",
    )


def _vasp_input_preview():
    payload = json.loads(VASP_INPUT_PREVIEW_FIXTURE_PATH.read_text(encoding="utf-8"))
    request = VaspInputPreviewRequest.model_validate(payload)
    return compile_vasp_input_preview(request)


def _vasp_materialization_authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.vasp.materialization.preview",
        operator="assistant",
        purpose="Preview VASP input materialization authorization boundary.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.noop"],
        allowed_commands=["vasp.input.materialize"],
        max_walltime_minutes=5,
        expires_at=datetime.now(UTC) + timedelta(days=1),
        stop_conditions=["stop before filesystem materialization"],
    )


def _vasp_materialization_authorization_preview(tmp_path: Path):
    preview = _vasp_input_preview()
    bundle = build_vasp_preview_materialized_input_bundle(
        preview,
        tmp_path / "vasp_input_preview_bundle",
    )
    readiness = evaluate_vasp_input_materialization_readiness(bundle)
    authorization = _vasp_materialization_authorization()
    return preview_vasp_input_materialization_authorization(
        readiness,
        authorization,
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


def test_campaign_dry_run_admits_noop_runner_from_authorization_ticket(tmp_path) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.ticket.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.ticket.alpha",
        requested_properties=["energy"],
    )

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.ticket.alpha",
            hypothesis_id="hypothesis.ticket.alpha",
            hypothesis_text="Issued authorization ticket should admit local dry-run.",
            task=task,
            engine_id="campaign.fake",
            claim_text="Ticket-backed campaign dry-run admission is wired.",
            runner_authorization_ticket=_authorization_ticket(),
            runner_authorization_operator="assistant.fixture",
            runner_authorization_purpose="Admit local campaign dry-run through issued ticket.",
        ),
        plugin_registry=registry,
        runner=runner,
        workdir=tmp_path,
    )

    assert receipt.run_receipt.authorization_gate.status == GateStatus.PASS
    assert receipt.run_receipt.registry_entry.authorization_id == (
        "auth.ticket.campaign.task-0016"
    )
    assert all(
        event.authorization_ref.ref_id == "auth.ticket.campaign.task-0016"
        for event in receipt.run_receipt.provenance_events
    )
    assert receipt.input_bundle.command_preview == ["noop:campaign-dry-run"]
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_binds_task_center_readiness_metadata(tmp_path) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.ready.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.ready.alpha",
        requested_properties=["energy"],
    )
    readiness = _task_center_readiness("campaign.ready.alpha")

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.ready.alpha",
            hypothesis_id="hypothesis.ready.alpha",
            hypothesis_text="TaskCenter readiness should be visible in dry-run evidence.",
            task=task,
            engine_id="campaign.fake",
            claim_text="Readiness metadata is inspectable before dispatch approval.",
            task_center_readiness=readiness,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    assert receipt.task_center_readiness == readiness
    assert receipt.evidence_record.metadata["task_center_readiness"] == {
        "readiness_package_id": "local.execution_readiness.taskcenter.admission.adsorption.001",
        "closure_level": "L3_fixture_local_execution_readiness",
        "admission_state": "admitted",
        "dispatch_approval_state": "not_dispatch_approved",
        "research_decision_package_ref": "research-decision.rq.mission.adsorption.co2.ni111",
        "campaign_ref": "campaign.ready.alpha",
        "task_graph_ref": "task-graph.research-decision.rq.mission.adsorption.co2.ni111",
        "task_graph_contract_version": "chem_compute_campaign.research_decision_task_graph.v2",
        "source_package_sha256": "a" * 64,
        "task_graph_sha256": "b" * 64,
        "task_center_admission_ref": "taskcenter.admission.adsorption.001",
        "task_center_state_ref": "taskcenter.state.taskcenter.admission.adsorption.001",
        "state_explanation_ref": "state.explanation.taskcenter.admission.adsorption.001",
        "state_explanation_current_state": "ready_to_dispatch",
        "node_readiness": {"domain_task_plan": "admitted"},
        "blockers": [],
        "warnings": [],
        "next_actions": ["await_taskcenter_persistence_slice"],
        "authorization_ticket_refs": ["authorization.ticket.vasp-preview.001"],
        "artifact_expectation_refs": [
            "artifact.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        "provenance_expectation_refs": [
            "provenance.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        "evidence_expectation_refs": [
            "evidence.expectation.research-decision.rq.mission.adsorption.co2.ni111"
        ],
        "requested_side_effect_level": "P0",
        "qualification_ceiling": "engineering_validation_only",
        "operator": "assistant.fixture",
    }
    assert "run_handle" not in receipt.evidence_record.metadata["task_center_readiness"]
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_binds_vasp_input_preview_metadata(tmp_path) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.preview.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.preview.alpha",
        requested_properties=["energy"],
    )
    preview = _vasp_input_preview()

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.vasp.preview.alpha",
            hypothesis_id="hypothesis.vasp.preview.alpha",
            hypothesis_text="VASP input preview should be visible in dry-run evidence.",
            task=task,
            engine_id="campaign.fake",
            claim_text="Preview metadata is inspectable before final input compilation.",
            vasp_input_preview=preview,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    assert receipt.vasp_input_preview == preview
    assert receipt.input_bundle.task_id == task.task_id
    assert receipt.input_bundle.command_preview == ["noop:campaign-dry-run"]
    assert receipt.vasp_input_bundle_preview is not None
    assert receipt.vasp_input_bundle_preview.task_id == preview.request_id
    assert receipt.vasp_input_bundle_preview.workdir == (
        tmp_path / "vasp_input_preview_bundle"
    )
    assert receipt.vasp_input_bundle_preview.command_preview[0] == (
        "preview-only: build VASP MaterializedInputBundle from receipt "
        "vasp-input-preview.adsorption.fixture.receipt"
    )
    assert [
        file.relative_path for file in receipt.vasp_input_bundle_preview.file_manifest
    ] == ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    assert all(
        not file.would_write
        for file in receipt.vasp_input_bundle_preview.file_manifest
    )
    assert receipt.evidence_record.metadata["vasp_input_preview"] == {
        "preview_receipt_id": "vasp-input-preview.adsorption.fixture.receipt",
        "request_id": "vasp-input-preview.adsorption.fixture",
        "task_family": "adsorption",
        "task_family_decision_ref": "vasp-task-family.adsorption.fixture.decision",
        "research_decision_package_ref": "rdp.adsorption.fixture",
        "task_graph_ref": "task-graph.adsorption.fixture",
        "method_decision_ref": "method-decision.vasp.adsorption.fixture",
        "modeling_decision_ref": "modeling-decision.slab-adsorbate.fixture",
        "parameter_decision_set_refs": [
            "parameter-decision-set.vasp.adsorption.fixture"
        ],
        "authorization_ticket_ref": "authorization-ticket.preview-p0.fixture",
        "periodic_structure_ref": "structure.pt111-co.fixture",
        "method_profile_ref": "vasp.method.adsorption.fixture",
        "input_roles": [
            {
                "relative_path": "INCAR",
                "role": "parameter_input",
                "write_mode": "dry_run_preview",
                "would_write": False,
            },
            {
                "relative_path": "KPOINTS",
                "role": "kpoint_input",
                "write_mode": "dry_run_preview",
                "would_write": False,
            },
            {
                "relative_path": "POSCAR",
                "role": "structure_input",
                "write_mode": "dry_run_preview",
                "would_write": False,
            },
            {
                "relative_path": "POTCAR",
                "role": "pseudopotential_input",
                "write_mode": "selection_required",
                "would_write": False,
            },
        ],
        "blockers": [
            "potcar_selection_required_before_final_input",
            "final_input_compilation_not_approved_by_preview",
        ],
        "next_actions": [
            "review_preview_against_method_modeling_parameter_decisions",
            "route_to_final_input_compile_only_after_authorized_method_gate",
        ],
        "writes_files": False,
        "creates_run_directory": False,
        "final_input_approved": False,
        "rejected_remote_execution": True,
        "qualification_ceiling": "fixture_validated_only",
        "side_effect_level": "P0",
        "evidence_level": "dry_run",
    }
    bundle_metadata = receipt.evidence_record.metadata["vasp_input_bundle_preview"]
    assert bundle_metadata["task_id"] == "vasp-input-preview.adsorption.fixture"
    assert bundle_metadata["workdir"] == str(tmp_path / "vasp_input_preview_bundle")
    assert bundle_metadata["artifact_count"] == 0
    assert bundle_metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert bundle_metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert bundle_metadata["boundary_flags"] == {
        "writes_files": False,
        "creates_run_directory": False,
        "filesystem_materialized": False,
        "final_input_status": "not_approved",
        "potcar_content_rendered": False,
        "runner_dispatch_permitted": False,
    }
    assert "preview_text" not in bundle_metadata
    assert "run_directory" not in bundle_metadata
    assert "final_input_approved" not in bundle_metadata
    assert (
        receipt.local_evidence_package.context_metadata["vasp_input_bundle_preview"]
        == bundle_metadata
    )
    assert "run_handle" not in receipt.evidence_record.metadata["vasp_input_preview"]
    assert "run_directory" not in receipt.evidence_record.metadata["vasp_input_preview"]
    assert "workdir" not in receipt.evidence_record.metadata["vasp_input_preview"]
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_binds_vasp_materialization_authorization_preview(
    tmp_path,
) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.materialization.auth.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.materialization.auth.alpha",
        requested_properties=["energy"],
    )
    preview = _vasp_input_preview()
    materialization_preview = _vasp_materialization_authorization_preview(tmp_path)

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.vasp.materialization.auth.alpha",
            hypothesis_id="hypothesis.vasp.materialization.auth.alpha",
            hypothesis_text=(
                "VASP materialization authorization preview should be visible "
                "before final input writes."
            ),
            task=task,
            engine_id="campaign.fake",
            claim_text="Materialization authorization metadata remains preview-only.",
            vasp_input_preview=preview,
            vasp_materialization_authorization_preview=materialization_preview,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    assert receipt.vasp_materialization_authorization_preview == materialization_preview
    metadata = receipt.evidence_record.metadata[
        "vasp_materialization_authorization_preview"
    ]
    assert metadata["authorization_preview_id"] == (
        "vasp-input-materialization-authorization."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["readiness_id"] == (
        "vasp-input-materialization-readiness."
        "vasp-input-preview.adsorption.fixture"
    )
    assert metadata["authorization_id"] == "auth.vasp.materialization.preview"
    assert metadata["required_authorization_command"] == "vasp.input.materialize"
    assert metadata["filesystem_authorized"] is True
    assert metadata["materialization_permitted"] is False
    assert metadata["filesystem_materialized"] is False
    assert metadata["writes_files"] is False
    assert metadata["creates_run_directory"] is False
    assert metadata["final_input_approved"] is False
    assert metadata["potcar_content_rendered"] is False
    assert metadata["runner_dispatch_permitted"] is False
    assert metadata["final_input_gate"]["status"] == "blocked"
    assert metadata["potcar_policy_gate"]["status"] == "blocked"
    assert metadata["filesystem_authorization_gate"]["status"] == "pass"
    assert metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert metadata["file_manifest"][3]["would_write"] is False
    assert (
        "final_input_approval_required_before_materialization"
        in metadata["blockers"]
    )
    assert (
        receipt.local_evidence_package.context_metadata[
            "vasp_materialization_authorization_preview"
        ]
        == metadata
    )
    assert {
        ref.ref_type for ref in receipt.local_evidence_package.context_refs
    } >= {"vasp_materialization_authorization_preview"}
    assert "run_directory" not in metadata
    assert "run_handle" not in metadata
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_derives_vasp_materialization_authorization_preview(
    tmp_path,
) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.materialization.auth.derived.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.materialization.auth.derived",
        requested_properties=["energy"],
    )
    preview = _vasp_input_preview()
    materialization_authorization = _vasp_materialization_authorization()

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.vasp.materialization.auth.derived",
            hypothesis_id="hypothesis.vasp.materialization.auth.derived",
            hypothesis_text=(
                "VASP materialization authorization preview should be derived "
                "inside campaign dry-run."
            ),
            task=task,
            engine_id="campaign.fake",
            claim_text="Derived materialization authorization remains preview-only.",
            vasp_input_preview=preview,
            vasp_materialization_authorization=materialization_authorization,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    derived_preview = receipt.vasp_materialization_authorization_preview
    assert derived_preview is not None
    assert derived_preview.authorization_id == "auth.vasp.materialization.preview"
    assert derived_preview.task_id == "vasp-input-preview.adsorption.fixture"
    assert derived_preview.filesystem_authorized is True
    assert derived_preview.materialization_permitted is False
    assert derived_preview.final_input_gate.status == GateStatus.BLOCKED
    assert derived_preview.potcar_policy_gate.status == GateStatus.BLOCKED
    metadata = receipt.evidence_record.metadata[
        "vasp_materialization_authorization_preview"
    ]
    assert metadata["authorization_id"] == "auth.vasp.materialization.preview"
    assert metadata["required_authorization_command"] == "vasp.input.materialize"
    assert metadata["filesystem_authorization_gate"]["status"] == "pass"
    assert metadata["final_input_gate"]["status"] == "blocked"
    assert metadata["potcar_policy_gate"]["status"] == "blocked"
    assert metadata["materialization_permitted"] is False
    assert metadata["writes_files"] is False
    assert metadata["creates_run_directory"] is False
    assert metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert (
        receipt.local_evidence_package.context_metadata[
            "vasp_materialization_authorization_preview"
        ]
        == metadata
    )
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_derives_vasp_final_input_materialization_preflight(
    tmp_path,
) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.final.preflight.derived.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.final.preflight.derived",
        requested_properties=["energy"],
    )
    preview = _vasp_input_preview()
    materialization_authorization = _vasp_materialization_authorization()

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.vasp.final.preflight.derived",
            hypothesis_id="hypothesis.vasp.final.preflight.derived",
            hypothesis_text=(
                "VASP final input materialization preflight should be derived "
                "inside campaign dry-run."
            ),
            task=task,
            engine_id="campaign.fake",
            claim_text="Derived VASP preflight remains preview-only.",
            vasp_input_preview=preview,
            vasp_materialization_authorization=materialization_authorization,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    preflight = receipt.vasp_final_input_materialization_preflight
    assert preflight is not None
    assert preflight.preflight_id == (
        "vasp-final-input-materialization-preflight."
        "vasp-input-preview.adsorption.fixture"
    )
    assert preflight.preview_receipt_id == preview.preview_receipt_id
    assert preflight.task_id == "vasp-input-preview.adsorption.fixture"
    assert preflight.input_bundle_preview == receipt.vasp_input_bundle_preview
    assert (
        preflight.materialization_authorization_preview
        == receipt.vasp_materialization_authorization_preview
    )
    assert preflight.filesystem_authorized is True
    assert preflight.final_input_compiler_permitted is False
    assert preflight.materialization_permitted is False
    assert preflight.writes_files is False
    assert preflight.creates_run_directory is False
    assert preflight.final_input_gate.status == GateStatus.BLOCKED
    assert preflight.potcar_policy_gate.status == GateStatus.BLOCKED
    metadata = receipt.evidence_record.metadata[
        "vasp_final_input_materialization_preflight"
    ]
    assert metadata["preflight_id"] == preflight.preflight_id
    assert metadata["preview_receipt_id"] == preview.preview_receipt_id
    assert metadata["authorization_ticket_ref"] == preview.authorization_ticket_ref
    assert metadata["final_input_compiler_permitted"] is False
    assert metadata["materialization_permitted"] is False
    assert metadata["writes_files"] is False
    assert metadata["creates_run_directory"] is False
    assert metadata["final_input_gate"]["status"] == "blocked"
    assert metadata["potcar_policy_gate"]["status"] == "blocked"
    assert metadata["filesystem_authorization_gate"]["status"] == "pass"
    assert metadata["file_manifest"][3]["relative_path"] == "POTCAR"
    assert metadata["file_manifest"][3]["write_mode"] == "selection_required"
    assert (
        metadata["materialization_authorization_preview"]
        == receipt.evidence_record.metadata[
            "vasp_materialization_authorization_preview"
        ]
    )
    assert (
        receipt.local_evidence_package.context_metadata[
            "vasp_final_input_materialization_preflight"
        ]
        == metadata
    )
    assert {
        ref.ref_type for ref in receipt.local_evidence_package.context_refs
    } >= {"vasp_final_input_materialization_preflight"}
    assert "run_directory" not in metadata
    assert "run_handle" not in metadata
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_blocks_preflight_runner_task_mismatch(tmp_path) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.final.preflight.mismatch.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.final.preflight.mismatch",
        requested_properties=["energy"],
    )
    preview = _vasp_input_preview()
    materialization_authorization = _vasp_materialization_authorization()

    receipt = orchestrate_campaign_dry_run(
        CampaignDryRunSpec(
            campaign_id="campaign.vasp.final.preflight.mismatch",
            hypothesis_id="hypothesis.vasp.final.preflight.mismatch",
            hypothesis_text=(
                "VASP final input preflight must be checked against the "
                "runner admission task."
            ),
            task=task,
            engine_id="campaign.fake",
            claim_text="Mismatched VASP preflight must stay blocked.",
            vasp_input_preview=preview,
            vasp_materialization_authorization=materialization_authorization,
        ),
        plugin_registry=registry,
        runner=runner,
        authorization=_authorization(),
        workdir=tmp_path,
    )

    gate = receipt.evidence_record.metadata[
        "vasp_preflight_runner_admission_gate"
    ]
    assert gate["status"] == "blocked"
    assert gate["severity"] == "high"
    assert gate["preflight_task_id"] == "vasp-input-preview.adsorption.fixture"
    assert gate["runner_admission_task_id"] == task.task_id
    assert gate["runner_dispatch_permitted"] is False
    assert gate["final_input_compiler_permitted"] is False
    assert gate["materialization_permitted"] is False
    assert gate["blockers"] == ["preflight_task_mismatch"]
    assert gate["forbidden_outputs"] == [
        "final_domain_input",
        "runner_dispatch",
        "filesystem_materialization",
        "accepted_claim",
        "scientific_conclusion",
        "capability_promoted",
    ]
    assert GateStatus.BLOCKED in receipt.evidence_record.gate_statuses
    assert {
        ref.ref_type for ref in receipt.local_evidence_package.context_refs
    } >= {"vasp_preflight_runner_admission_gate"}
    assert (
        receipt.local_evidence_package.context_metadata[
            "vasp_preflight_runner_admission_gate"
        ]
        == gate
    )
    assert list(tmp_path.iterdir()) == []


def test_campaign_dry_run_rejects_ambiguous_vasp_materialization_authorization(
    tmp_path,
) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.materialization.auth.ambiguous.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.materialization.auth.ambiguous",
        requested_properties=["energy"],
    )

    with pytest.raises(
        ValueError,
        match="vasp_materialization_authorization_preview must not be supplied",
    ):
        orchestrate_campaign_dry_run(
            CampaignDryRunSpec(
                campaign_id="campaign.vasp.materialization.auth.ambiguous",
                hypothesis_id="hypothesis.vasp.materialization.auth.ambiguous",
                hypothesis_text="Ambiguous materialization authorization must be rejected.",
                task=task,
                engine_id="campaign.fake",
                claim_text="Ambiguous materialization authorization should not run.",
                vasp_input_preview=_vasp_input_preview(),
                vasp_materialization_authorization_preview=(
                    _vasp_materialization_authorization_preview(tmp_path)
                ),
                vasp_materialization_authorization=(
                    _vasp_materialization_authorization()
                ),
            ),
            plugin_registry=registry,
            runner=runner,
            authorization=_authorization(),
            workdir=tmp_path,
        )


def test_campaign_dry_run_requires_vasp_preview_for_materialization_authorization(
    tmp_path,
) -> None:
    engine = RecordingEngine()
    registry = PluginRegistry()
    registry.register(engine)
    runner = NoOpRunner(profile_id="local.noop", plugin_id="campaign.fake")
    task = CalculationTask(
        task_id="task.campaign.vasp.materialization.auth.missing-preview.fake",
        engine_family=EngineFamily.OTHER,
        method_profile_id="fake.method.v1",
        campaign_id="campaign.vasp.materialization.auth.missing-preview",
        requested_properties=["energy"],
    )

    with pytest.raises(
        ValueError,
        match="vasp_input_preview or vasp_preview_readiness_gate is required",
    ):
        orchestrate_campaign_dry_run(
            CampaignDryRunSpec(
                campaign_id="campaign.vasp.materialization.auth.missing-preview",
                hypothesis_id="hypothesis.vasp.materialization.auth.missing-preview",
                hypothesis_text="Materialization authorization needs a VASP preview.",
                task=task,
                engine_id="campaign.fake",
                claim_text="Missing VASP preview should block derivation.",
                vasp_materialization_authorization=(
                    _vasp_materialization_authorization()
                ),
            ),
            plugin_registry=registry,
            runner=runner,
            authorization=_authorization(),
            workdir=tmp_path,
        )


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
        authorization=build_compute_authorization_from_ticket(
            issue_authorization_ticket_from_decision(
                AuthorizationTicketIssueRequest(
                    authorization_ticket_id="auth.ticket.campaign.vasp.parser-replay",
                    approval_decision_ref="approval.decision.campaign.vasp.parser-replay",
                    side_effect_level=SideEffectLevel.P4,
                    allowed_actions=["noop_runner_admission"],
                    runner_profile_refs=["local.noop"],
                    allowed_commands=[
                        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
                        "required-input: POSCAR",
                        "required-input: INCAR",
                        "required-input: KPOINTS",
                        "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
                    ],
                    resource_limits={
                        "plugins": ["vasp.default"],
                        "max_walltime_minutes": 5,
                        "max_nodes": 0,
                        "max_cpus": 0,
                        "max_gpus": 0,
                        "max_storage_gb": 0,
                    },
                    target_environment="local",
                    stop_conditions=["any external command requested"],
                    expires_at=datetime.now(UTC) + timedelta(days=1),
                )
            ),
            operator="assistant",
            purpose="Validate campaign dry-run parser replay evidence without external compute.",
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
