from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    ArtifactRole,
    CalculationTask,
    CollectionPackage,
    DomainRef,
    EngineFamily,
    ExecutionPackage,
    GateStatus,
    RunnerArtifactCollectionRequest,
    RunnerPollRequest,
    RunnerQueueState,
    RunnerSubmitRequest,
    RuntimeContext,
)
from chem_compute_core.plugin import PluginRegistry
from chem_compute_ops.local_fake_runner import LocalFakeRunner
from chem_compute_vasp.task_families import ForbiddenSideEffectError

from chem_compute_vasp import VASP_DRY_RUN_METHOD_PROFILE, VaspEngine, create_vasp_engine


def test_vasp_engine_registers_and_advertises_no_compute_capabilities(tmp_path) -> None:
    engine = create_vasp_engine()
    registry = PluginRegistry()

    registry.register(engine)
    probe = engine.probe(RuntimeContext(workspace=tmp_path))

    assert isinstance(engine, VaspEngine)
    assert registry.get("vasp.default") is engine
    assert probe.ok is True
    assert probe.plugin_id == "vasp.default"
    assert "method_profile:vasp.dry_run.skeleton.v1" in probe.capabilities
    assert "render_inputs:explicit_input_files_or_dry_run_preview" in probe.capabilities
    assert "submit:VaspSubmissionService_only" in probe.capabilities
    assert "parse:verified_outcar_xml_oszicar" in probe.capabilities


def test_vasp_engine_validates_supported_profile_and_renders_dry_run_bundle(tmp_path) -> None:
    engine = VaspEngine()
    task = CalculationTask(
        task_id="task.vasp.dry_run",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
        requested_properties=["energy"],
    )

    gate = engine.validate_task(task)
    bundle = engine.render_inputs(task, tmp_path)

    assert gate.status == GateStatus.PASS
    assert gate.gate_id == "vasp.default.validate"
    assert gate.evidence_refs == [VASP_DRY_RUN_METHOD_PROFILE.profile_id]
    assert bundle.task_id == "task.vasp.dry_run"
    assert bundle.workdir == tmp_path
    assert bundle.artifact_refs == []
    assert bundle.command_preview == [
        "dry-run: render VASP input skeleton for profile vasp.dry_run.skeleton.v1",
        "required-input: POSCAR",
        "required-input: INCAR",
        "required-input: KPOINTS",
        "no-real-compute: VASP execution is delegated to an authorized RunnerPort",
    ]
    assert [entry.relative_path for entry in bundle.file_manifest] == [
        "POSCAR",
        "INCAR",
        "KPOINTS",
        "POTCAR",
    ]
    assert [entry.role for entry in bundle.file_manifest] == [
        "structure_input",
        "parameter_input",
        "kpoint_input",
        "pseudopotential_input",
    ]
    assert [entry.write_mode for entry in bundle.file_manifest] == [
        "dry_run_preview",
        "dry_run_preview",
        "dry_run_preview",
        "selection_required",
    ]
    assert all(entry.would_write is False for entry in bundle.file_manifest)
    assert all(entry.evidence_level == "dry_run" for entry in bundle.file_manifest)
    assert bundle.file_manifest[-1].limitations == [
        "POTCAR is listed as a required VASP input role, but no pseudopotential is selected or rendered in this dry-run fixture."
    ]
    assert bundle.model_dump(mode="json")["file_manifest"][0] == {
        "relative_path": "POSCAR",
        "role": "structure_input",
        "description": "VASP structure input placeholder; no coordinates are rendered in this fixture.",
        "write_mode": "dry_run_preview",
        "would_write": False,
        "evidence_level": "dry_run",
        "limitations": [
            "Preview metadata only; no final VASP input approval or filesystem write is performed."
        ],
    }
    assert list(tmp_path.iterdir()) == []


def test_vasp_engine_rejects_non_vasp_and_unsupported_profiles() -> None:
    engine = VaspEngine()
    wrong_family = CalculationTask(
        task_id="task.gaussian",
        engine_family=EngineFamily.GAUSSIAN,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
    )
    unsupported_profile = CalculationTask(
        task_id="task.vasp.unknown",
        engine_family=EngineFamily.VASP,
        method_profile_id="vasp.unknown.profile.v1",
    )

    family_gate = engine.validate_task(wrong_family)
    profile_gate = engine.validate_task(unsupported_profile)

    assert family_gate.status == GateStatus.FAIL
    assert family_gate.blockers == ["engine_family_mismatch"]
    assert profile_gate.status == GateStatus.FAIL
    assert profile_gate.blockers == ["unsupported_method_profile"]


def test_vasp_engine_rejects_direct_submit_and_keeps_observe_collect_ports(
    tmp_path,
) -> None:
    engine = VaspEngine()
    task = CalculationTask(
        task_id="task.vasp.runner-port",
        engine_family=EngineFamily.VASP,
        method_profile=VASP_DRY_RUN_METHOD_PROFILE.ref(),
    )
    bundle = engine.render_inputs(task, tmp_path)
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="ticket.vasp-runner-port-001",
            approval_decision_ref="approval.vasp-runner-port-001",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=["run.submit", "run.observe", "run.collect"],
            runner_profile_refs=["local.fake"],
            allowed_commands=[" ".join(bundle.command_preview)],
            resource_limits={
                "plugins": ["vasp.default"],
                "max_walltime_minutes": 5,
                "max_nodes": 0,
                "max_cpus": 0,
                "max_gpus": 0,
                "max_storage_gb": 0.0,
            },
            target_environment="local",
            stop_conditions=["pytest local fake runner only"],
            expires_at=datetime.now(UTC) + timedelta(hours=1),
        )
    )
    authorization = build_compute_authorization_from_ticket(
        ticket,
        operator="assistant.fixture",
        purpose="Exercise VASP runner-port delegation without external execution.",
    )
    request = RunnerSubmitRequest(
        request_id="vasp-runner-port-submit-001",
        execution_package=ExecutionPackage(
            execution_package_id="execution-package.vasp.runner-port-001",
            mission_ref=DomainRef(ref_id="mission-001", ref_type="mission"),
            task_graph_ref=DomainRef(ref_id="task-graph-001", ref_type="task_graph"),
            node_ref=DomainRef(ref_id=task.task_id, ref_type="task_node"),
            capability_ref=DomainRef(ref_id="capability.vasp", ref_type="capability"),
            engine_or_provider_ref=DomainRef(ref_id="engine.vasp.default", ref_type="engine"),
            authorization_ticket_ref=DomainRef(
                ref_id=ticket.authorization_ticket_id,
                ref_type="authorization_ticket",
            ),
            materialized_input_refs=[DomainRef(ref_id="artifact.input-001", ref_type="artifact")],
            runner_profile_ref="local.fake",
            command_or_submission_descriptor=bundle.command_preview[0],
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect declared log artifacts only",
            failure_policy="classify runner failures without scientific qualification",
        ),
        input_bundle=bundle,
        authorization=authorization,
        runner_profile_id="local.fake",
    )
    runner = LocalFakeRunner()

    with pytest.raises(ForbiddenSideEffectError, match="VaspSubmissionService"):
        engine.submit(request, runner)

    submitted = runner.submit(request)
    assert submitted.run_handle is not None
    assert submitted.queue_status.state == RunnerQueueState.SUBMITTED

    observed = engine.observe(
        RunnerPollRequest(run_handle=submitted.run_handle, authorization=authorization),
        runner,
    )
    assert observed.state == RunnerQueueState.QUEUED

    collected = engine.collect(
        RunnerArtifactCollectionRequest(
            request_id="vasp-runner-port-collect-001",
            run_handle=submitted.run_handle,
            authorization=authorization,
            collection_package=CollectionPackage(
                collection_package_id="collection.vasp.runner-port-001",
                execution_attempt_ref=DomainRef(
                    ref_id=submitted.run_handle.run_id,
                    ref_type="run",
                ),
                source_locations=["memory://local.fake/stdout"],
                artifact_role_plan={"stdout": ArtifactRole.LOG},
                sensitive_scan_required=True,
                max_transfer_bytes=4096,
                expected_required_files=["stdout"],
                missing_file_policy="block collection",
            ),
        ),
        runner,
    )
    assert collected.artifact_bundle.artifacts[0].role == ArtifactRole.LOG
    assert list(tmp_path.iterdir()) == []
