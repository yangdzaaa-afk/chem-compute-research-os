from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ComputeAuthorization,
    DomainRef,
    EngineFamily,
    MaterializedInputBundle,
    MaterializedInputFile,
    RemoteExecutionBindingV1,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from chem_compute_core.submission_gate import (
    SubmissionHashBinding,
    SubmissionInputManifest,
    TrustedSubmissionReadback,
)
from pydantic import ValidationError

import chem_compute_core as core
import chem_compute_gaussian as gaussian
from chem_compute_gaussian import postprocess as gaussian_postprocess

ROOT = Path(__file__).resolve().parents[3]
CASES_PATH = ROOT / "fixtures" / "gaussian" / "postprocess" / ("authorized_four_node_requests.json")
FINAL_APPROVAL_PATH = ROOT / "fixtures" / "core" / ("final_input_approval_complete_request.json")
CAPABILITY_ID = "capability.gaussian.checkpoint_postprocess"


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _approval() -> core.FinalInputApprovalDecision:
    payload = json.loads(FINAL_APPROVAL_PATH.read_text(encoding="utf-8"))
    return core.evaluate_final_input_approval(
        core.FinalInputApprovalRequest.model_validate(payload)
    )


def _vasp_approval() -> core.FinalInputApprovalDecision:
    request = _approval().request
    method_profile_ref = _ref(
        "vasp.fixture.pbe-static.v1@1.0.0",
        "method_profile",
    )
    method_gate = request.structure_gates[-1].model_copy(
        update={
            "evidence_refs": [
                f"method_profile:{method_profile_ref.ref_id}",
                "method_profile_engine_family:vasp",
                f"method_profile_sha256:{request.method_profile_sha256}",
            ]
        }
    )
    vasp_request = request.model_copy(
        update={
            "request_id": "final-input-approval-request.vasp.fixture",
            "engine_family": EngineFamily.VASP,
            "input_candidate_ref": _ref(
                "input.vasp.fixture",
                "vasp_rendered_input",
            ),
            "method_profile_ref": method_profile_ref,
            "method_profile_engine_family": EngineFamily.VASP,
            "structure_gates": [*request.structure_gates[:-1], method_gate],
        }
    )
    return core.evaluate_final_input_approval(vasp_request)


def _case(operation: str) -> dict[str, str]:
    payload = json.loads(CASES_PATH.read_text(encoding="utf-8"))
    return next(case for case in payload["cases"] if case["operation"] == operation)


def _node_request(operation: str) -> gaussian.GaussianPostprocessNodeRequest:
    case = _case(operation)
    source_calculation_node_ref = _ref(
        "node.gaussian.water.opt-freq.fixture",
        "task_node",
    )
    checkpoint_policy_ref = _ref(
        "checkpoint-policy.gaussian.water.fixture",
        "checkpoint_policy",
    )
    resource_envelope_ref = _ref(
        "resource-envelope.gaussian.postprocess.fixture",
        "resource_envelope",
    )
    resource_envelope = gaussian.GaussianResourceEnvelope(
        runner_profile_ref="yzw-cluster.slurm",
        node_count=1,
        cpu_count=1,
        walltime_minutes=5,
        stop_conditions=["stop_on_nonzero_exit", "stop_on_missing_output"],
    )
    input_artifact = gaussian.GaussianPostprocessArtifactBinding(
        artifact_ref=_ref(
            f"artifact.gaussian.{case['input_relative_path']}.fixture",
            "artifact",
        ),
        role=case["input_role"],
        relative_path=case["input_relative_path"],
        sha256="a" * 64,
        byte_size=2048,
    )
    return gaussian.GaussianPostprocessNodeRequest(
        request_id=f"water-{operation}",
        mission_ref=_ref("mission.gaussian.water.fixture", "mission"),
        task_graph_ref=_ref("task-graph.gaussian.water.fixture", "task_graph"),
        source_calculation_node_ref=source_calculation_node_ref,
        final_input_approval=_approval(),
        approved_route_ref=_ref("input.gaussian.fixture", "gaussian_input_preview"),
        checkpoint_policy_ref=checkpoint_policy_ref,
        checkpoint_binding=gaussian.GaussianPostprocessCheckpointBinding.issue(
            checkpoint_policy_ref=checkpoint_policy_ref,
            source_calculation_node_ref=source_calculation_node_ref,
            input_artifact_ref=input_artifact.artifact_ref,
            input_artifact_sha256=input_artifact.sha256,
            allowed_operations=(gaussian.GaussianPostprocessOperation(operation),),
        ),
        resource_envelope_ref=resource_envelope_ref,
        resource_envelope=resource_envelope,
        resource_binding=gaussian.GaussianPostprocessResourceBinding.issue(
            resource_envelope_ref=resource_envelope_ref,
            resource_envelope=resource_envelope,
            max_output_storage_gb=1.0,
        ),
        authorization_ticket_ref=_ref(
            "authorization.gaussian.postprocess.fixture",
            "compute_authorization",
        ),
        operation=operation,
        input_artifact=input_artifact,
        output_relative_path=case["output_relative_path"],
        cube_property=case.get("cube_property"),
    )


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="authorization.gaussian.postprocess.fixture",
        operator="codex.fixture",
        purpose="Exercise Gaussian postprocess product contracts without execution.",
        allowed_plugins=["gaussian.default", "ops.ssh_slurm"],
        allowed_runner_profiles=["yzw-cluster.slurm"],
        max_walltime_minutes=5,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=[
            "chkchk",
            "formchk",
            "newzmat",
            "cubegen",
            "sbatch --parsable gaussian-postprocess-*.sbatch",
        ],
        allowed_actions=["run.submit", "gaussian.checkpoint_postprocess"],
        max_nodes=1,
        max_cpus=1,
        max_gpus=0,
        max_storage_gb=1.0,
        stop_conditions=["stop_on_nonzero_exit", "stop_on_missing_output"],
        side_effect_level="P5",
        target_environment="cluster:yzw-cluster",
        authorization_ticket_ref="ticket.gaussian.postprocess.fixture",
    )


def _staged_readback(
    plan: gaussian.GaussianPostprocessNodePlan,
    *,
    authorization_ref: str = "authorization.gaussian.postprocess.fixture",
) -> TrustedSubmissionReadback:
    manifest = SubmissionInputManifest.issue(
        namespace="sealed/gaussian-postprocess.fixture",
        files=(
            SubmissionHashBinding(
                label=plan.input_artifact.relative_path,
                sha256=plan.input_artifact.sha256,
            ),
            SubmissionHashBinding(
                label=plan.script_relative_path,
                sha256=plan.script_sha256,
            ),
        ),
        structure_sha256=plan.input_artifact.sha256,
        script_sha256=plan.script_sha256,
    )
    return TrustedSubmissionReadback.issue(
        manifest=manifest,
        authorization_ref=authorization_ref,
        runner_profile_ref="yzw-cluster.slurm",
        service_identity="gaussian-staging-service",
        caller_identity="gaussian-postprocess-service",
        scheduler_identity="slurm-runner",
        isolation_authority_ref=_ref(
            "isolation.gaussian-postprocess.fixture",
            "staging_isolation_authority",
        ),
        read_at=datetime(2026, 7, 29, tzinfo=UTC),
        content_addressed=True,
        immutable=True,
        path_safety_verified=True,
        overwrite_allowed=False,
        production_isolation_verified=True,
    )


def _binding(
    plan: gaussian.GaussianPostprocessNodePlan,
    *,
    authorization_ref: str = "authorization.gaussian.postprocess.fixture",
) -> RemoteExecutionBindingV1:
    readback = _staged_readback(plan, authorization_ref=authorization_ref)
    return _binding_for_readback(readback, authorization_ref=authorization_ref)


def _binding_for_readback(
    readback: TrustedSubmissionReadback,
    *,
    authorization_ref: str = "authorization.gaussian.postprocess.fixture",
) -> RemoteExecutionBindingV1:
    return RemoteExecutionBindingV1.issue(
        runner_profile_ref="yzw-cluster.slurm",
        transport_target="yzw-cluster",
        namespace="sealed/gaussian-postprocess.fixture",
        remote_workdir="/home/gengzi/yzw/jobs/sealed/gaussian-postprocess.fixture",
        staged_ref=_ref(
            "staging.gaussian-postprocess.fixture",
            "immutable_execution_staging",
        ),
        staged_manifest_sha256=readback.manifest.content_sha256,
        staged_readback_receipt_id=readback.receipt_id,
        authorization_ref=authorization_ref,
        service_identity="gaussian-staging-service",
        scheduler_identity="slurm-runner",
        job_start_verifier_ref=_ref(
            "gaussian-job-start-verifier.fixture",
            "job_start_manifest_verifier",
        ),
    )


def _staged_bundle(
    plan: gaussian.GaussianPostprocessNodePlan,
) -> MaterializedInputBundle:
    return MaterializedInputBundle(
        task_id=plan.task_node.node_id,
        workdir=Path("C:/gaussian-postprocess-fixture"),
        artifact_refs=[
            plan.input_artifact.artifact_ref.ref_id,
            "staging.gaussian-postprocess.fixture",
        ],
        command_preview=["sbatch", "--parsable", plan.script_relative_path],
        file_manifest=[
            MaterializedInputFile(
                relative_path=plan.input_artifact.relative_path,
                role=plan.input_artifact.role,
                description="Previously collected Gaussian artifact.",
                write_mode="staged_by_authorized_artifact_service",
            ),
            MaterializedInputFile(
                relative_path=plan.script_relative_path,
                role="gaussian_postprocess_script",
                description="Deterministic Gaussian postprocess Slurm script.",
                write_mode="staged_by_authorized_artifact_service",
            ),
        ],
    )


@pytest.mark.parametrize(
    "operation",
    [
        "checkpoint_validate",
        "formatted_checkpoint",
        "geometry_extract",
        "cube_generate",
    ],
)
def test_gaussian_postprocess_builds_formal_node_and_runner_request(
    operation: str,
) -> None:
    case = _case(operation)
    plan = gaussian.build_gaussian_postprocess_node(_node_request(operation))

    assert plan.contract_version == "chem_compute_gaussian.checkpoint_postprocess.v1"
    assert plan.ready_for_materialization is True
    assert plan.blockers == []
    assert plan.task_node.capability_ref == CAPABILITY_ID
    assert plan.task_node.node_type == f"gaussian.postprocess.{operation}"
    assert plan.task_node.expected_output_roles == [case["output_role"]]
    assert plan.task_node.qualification_ceiling == "engineering_validation"
    assert plan.input_artifact.sha256 == "a" * 64
    assert f"module load {plan.module}" in plan.script_text
    assert case["utility"] in plan.script_text
    assert plan.output_relative_path in plan.script_text
    assert plan.scientific_success is False
    assert plan.claim_release_performed is False
    assert plan.capability_promotion_performed is False

    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=_authorization(),
            remote_execution_binding=_binding(plan),
        )
    )

    assert package.ready_for_runner is True
    assert package.blockers == []
    assert package.execution_package is not None
    assert package.runner_submit_request is not None
    assert package.execution_package.capability_ref.ref_id == CAPABILITY_ID
    assert package.execution_package.node_ref.ref_id == plan.task_node.node_id
    assert package.execution_package.expected_artifact_roles == [case["output_role"]]
    assert package.runner_submit_request.remote_execution_binding == _binding(plan)


def test_gaussian_postprocess_rejects_missing_or_unapproved_decisions() -> None:
    request = _node_request("formatted_checkpoint")

    missing = gaussian.build_gaussian_postprocess_node(
        request.model_copy(update={"final_input_approval": None})
    )
    changed_route = gaussian.build_gaussian_postprocess_node(
        request.model_copy(
            update={
                "approved_route_ref": _ref(
                    "input.gaussian.unapproved",
                    "gaussian_input_preview",
                )
            }
        )
    )

    assert missing.ready_for_materialization is False
    assert "gaussian_postprocess_final_input_approval_required" in missing.blockers
    assert changed_route.ready_for_materialization is False
    assert "gaussian_postprocess_route_approval_mismatch" in changed_route.blockers
    assert missing.task_node.node_state.value == "blocked"


def test_gaussian_postprocess_rejects_approved_vasp_input_candidate() -> None:
    approval = _vasp_approval()
    request = _node_request("formatted_checkpoint").model_copy(
        update={
            "final_input_approval": approval,
            "approved_route_ref": approval.request.input_candidate_ref,
        }
    )

    plan = gaussian.build_gaussian_postprocess_node(request)

    assert approval.approved is True
    assert approval.blockers == []
    assert plan.ready_for_materialization is False
    assert "final_input_approval_engine_mismatch" in plan.blockers
    assert "final_input_candidate_type_mismatch" in plan.blockers
    assert "gaussian_postprocess_route_approval_mismatch" not in plan.blockers


@pytest.mark.parametrize(
    ("field_name", "blocker"),
    [
        ("checkpoint_policy_ref", "gaussian_postprocess_checkpoint_policy_ref_required"),
        ("checkpoint_binding", "gaussian_postprocess_checkpoint_binding_required"),
        ("resource_envelope_ref", "gaussian_postprocess_resource_envelope_ref_required"),
        ("resource_binding", "gaussian_postprocess_resource_binding_required"),
        (
            "authorization_ticket_ref",
            "gaussian_postprocess_authorization_ticket_ref_required",
        ),
    ],
)
def test_gaussian_postprocess_blocks_missing_policy_and_resource_refs(
    field_name: str,
    blocker: str,
) -> None:
    request = _node_request("formatted_checkpoint")

    plan = gaussian.build_gaussian_postprocess_node(request.model_copy(update={field_name: None}))

    assert plan.ready_for_materialization is False
    assert blocker in plan.blockers
    assert plan.task_node.node_state.value == "blocked"


def test_gaussian_postprocess_blocks_checkpoint_and_resource_binding_drift() -> None:
    request = _node_request("formatted_checkpoint")
    checkpoint_binding = gaussian.GaussianPostprocessCheckpointBinding.issue(
        checkpoint_policy_ref=request.checkpoint_policy_ref,
        source_calculation_node_ref=request.source_calculation_node_ref,
        input_artifact_ref=_ref("artifact.gaussian.other.chk.fixture", "artifact"),
        input_artifact_sha256="b" * 64,
        allowed_operations=(gaussian.GaussianPostprocessOperation.FORMATTED_CHECKPOINT,),
    )
    changed_envelope = request.resource_envelope.model_copy(update={"cpu_count": 2})
    resource_binding = gaussian.GaussianPostprocessResourceBinding.issue(
        resource_envelope_ref=request.resource_envelope_ref,
        resource_envelope=changed_envelope,
        max_output_storage_gb=1.0,
    )

    plan = gaussian.build_gaussian_postprocess_node(
        request.model_copy(
            update={
                "checkpoint_binding": checkpoint_binding,
                "resource_binding": resource_binding,
            }
        )
    )

    assert plan.ready_for_materialization is False
    assert "gaussian_postprocess_checkpoint_artifact_binding_mismatch" in plan.blockers
    assert "gaussian_postprocess_checkpoint_digest_binding_mismatch" in plan.blockers
    assert "gaussian_postprocess_resource_digest_binding_mismatch" in plan.blockers


def test_gaussian_postprocess_rejects_non_finite_output_storage_budget() -> None:
    request = _node_request("cube_generate")

    with pytest.raises(ValidationError, match="finite number"):
        gaussian.GaussianPostprocessResourceBinding.issue(
            resource_envelope_ref=request.resource_envelope_ref,
            resource_envelope=request.resource_envelope,
            max_output_storage_gb=float("inf"),
        )


@pytest.mark.parametrize(
    ("field_name", "value", "message"),
    [
        ("relative_path", "../water.chk", "safe relative file name"),
        ("relative_path", "nested/water.chk", "safe relative file name"),
        ("sha256", "not-a-digest", "sha256"),
    ],
)
def test_gaussian_postprocess_rejects_unsafe_artifact_binding(
    field_name: str,
    value: str,
    message: str,
) -> None:
    request = _node_request("checkpoint_validate")
    artifact = request.input_artifact.model_dump(mode="python")
    artifact[field_name] = value

    with pytest.raises(ValidationError, match=message):
        gaussian.GaussianPostprocessArtifactBinding.model_validate(artifact)


def test_gaussian_postprocess_rejects_operation_artifact_and_cube_mismatch() -> None:
    formchk = _node_request("formatted_checkpoint")
    wrong_role = formchk.input_artifact.model_copy(update={"role": "formatted_checkpoint"})
    blocked = gaussian.build_gaussian_postprocess_node(
        formchk.model_copy(update={"input_artifact": wrong_role})
    )

    assert blocked.ready_for_materialization is False
    assert "gaussian_postprocess_input_role_mismatch" in blocked.blockers

    with pytest.raises(ValidationError, match="cube_property"):
        gaussian.GaussianPostprocessNodeRequest.model_validate(
            formchk.model_dump(mode="python") | {"cube_property": "density"}
        )

    cube = _node_request("cube_generate")
    with pytest.raises(ValidationError, match="molecular_orbital is valid only"):
        gaussian.GaussianPostprocessNodeRequest.model_validate(
            cube.model_dump(mode="python") | {"molecular_orbital": 1}
        )


@pytest.mark.parametrize(
    ("field_name", "ref_type", "message"),
    [
        ("mission_ref", "task_graph", "mission ref type"),
        ("task_graph_ref", "mission", "task_graph ref type"),
    ],
)
def test_gaussian_postprocess_rejects_mission_and_task_graph_ref_type_drift(
    field_name: str,
    ref_type: str,
    message: str,
) -> None:
    request = _node_request("formatted_checkpoint")

    with pytest.raises(ValidationError, match=message):
        gaussian.GaussianPostprocessNodeRequest.model_validate(
            request.model_dump(mode="python")
            | {field_name: _ref(f"wrong.{field_name}.fixture", ref_type)}
        )


@pytest.mark.parametrize(
    ("mutation", "blocker"),
    [
        ("authorization", "gaussian_postprocess_authorization_command_not_allowed"),
        ("resource", "gaussian_postprocess_authorization_cpu_budget_exceeded"),
        ("storage", "gaussian_postprocess_authorization_storage_budget_exceeded"),
        ("unbounded_storage", "gaussian_postprocess_authorization_storage_budget_exceeded"),
        ("binding", "gaussian_postprocess_remote_binding_required"),
        ("staging", "gaussian_postprocess_staged_command_mismatch"),
        (
            "scheduler_authorization",
            "gaussian_postprocess_authorization_submit_command_not_allowed",
        ),
        ("readback", "gaussian_postprocess_staged_readback_required"),
    ],
)
def test_gaussian_postprocess_blocks_runner_request_binding_gaps(
    mutation: str,
    blocker: str,
) -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("formatted_checkpoint"))
    authorization = _authorization()
    binding = _binding(plan)
    readback = _staged_readback(plan)
    staged = _staged_bundle(plan)
    if mutation == "authorization":
        authorization = authorization.model_copy(update={"allowed_commands": ["g16"]})
    elif mutation == "resource":
        authorization = authorization.model_copy(update={"max_cpus": 0})
    elif mutation == "storage":
        authorization = authorization.model_copy(update={"max_storage_gb": 0.5})
    elif mutation == "unbounded_storage":
        authorization = authorization.model_copy(update={"max_storage_gb": float("inf")})
    elif mutation == "binding":
        binding = None
    elif mutation == "staging":
        staged = staged.model_copy(update={"command_preview": ["formchk", "water.chk"]})
    elif mutation == "scheduler_authorization":
        authorization = authorization.model_copy(
            update={"allowed_commands": ["chkchk", "formchk", "newzmat", "cubegen"]}
        )
    elif mutation == "readback":
        readback = None

    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=staged,
            staged_readback=readback,
            authorization=authorization,
            remote_execution_binding=binding,
        )
    )

    assert package.ready_for_runner is False
    assert package.execution_package is None
    assert package.runner_submit_request is None
    assert blocker in package.blockers


def test_gaussian_postprocess_blocks_staged_script_digest_drift() -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("formatted_checkpoint"))
    trusted = _staged_readback(plan)
    drifted_manifest = SubmissionInputManifest.issue(
        namespace=trusted.manifest.namespace,
        files=(
            SubmissionHashBinding(
                label=plan.input_artifact.relative_path,
                sha256=plan.input_artifact.sha256,
            ),
            SubmissionHashBinding(label=plan.script_relative_path, sha256="f" * 64),
        ),
        structure_sha256=plan.input_artifact.sha256,
        script_sha256="f" * 64,
    )
    drifted_readback = TrustedSubmissionReadback.issue(
        **(trusted.model_dump(mode="python", exclude={"receipt_id", "content_sha256", "manifest"})),
        manifest=drifted_manifest,
    )

    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=drifted_readback,
            authorization=_authorization(),
            remote_execution_binding=_binding_for_readback(drifted_readback),
        )
    )

    assert package.ready_for_runner is False
    assert "gaussian_postprocess_staged_script_digest_mismatch" in package.blockers
    assert "gaussian_postprocess_staged_manifest_script_mismatch" in package.blockers
    assert package.runner_submit_request is None


@pytest.mark.parametrize(
    ("requested_at", "expires_at"),
    [
        (datetime(2030, 1, 1), datetime(2029, 1, 1)),
        (datetime(2030, 1, 1), datetime(2029, 1, 1, tzinfo=UTC)),
        (datetime(2030, 1, 1, tzinfo=UTC), datetime(2029, 1, 1)),
        (
            datetime(2030, 1, 1, tzinfo=UTC),
            datetime(2029, 1, 1, tzinfo=UTC),
        ),
    ],
)
def test_gaussian_postprocess_treats_naive_authorization_times_as_utc(
    requested_at: datetime,
    expires_at: datetime,
) -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("formatted_checkpoint"))
    authorization = _authorization().model_copy(update={"expires_at": expires_at})

    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=authorization,
            remote_execution_binding=_binding(plan),
            requested_at=requested_at,
        )
    )

    assert package.ready_for_runner is False
    assert "gaussian_postprocess_authorization_expired" in package.blockers
    assert package.execution_package is None
    assert package.runner_submit_request is None


class _RecordingRunner:
    profile_id = "yzw-cluster.slurm"

    def __init__(self) -> None:
        self.requests: list[RunnerSubmitRequest] = []

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        self.requests.append(request)
        return RunnerSubmitResult(
            request_id=request.request_id,
            queue_status=RunnerQueueStatus(
                run_id="run.gaussian-postprocess.fixture",
                state=RunnerQueueState.SUBMITTED,
                scheduler_state="SUBMITTED",
            ),
        )


def test_gaussian_postprocess_dispatch_delegates_once_to_shared_runner(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=_authorization(),
            remote_execution_binding=_binding(plan),
        )
    )
    runner = _RecordingRunner()

    monkeypatch.setattr(
        gaussian_postprocess, "_utc_now", lambda: package.source_request.requested_at
    )

    result = gaussian.dispatch_gaussian_postprocess_node(package, runner)

    assert result.queue_status.state == RunnerQueueState.SUBMITTED
    assert runner.requests == [package.runner_submit_request]


def test_gaussian_postprocess_dispatch_rechecks_expiry_at_trusted_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    requested_at = datetime(2026, 7, 30, 0, 30, tzinfo=UTC)
    authorization = _authorization().model_copy(
        update={"expires_at": datetime(2026, 7, 30, 1, 0, tzinfo=UTC)}
    )
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=authorization,
            remote_execution_binding=_binding(plan),
            requested_at=requested_at,
        )
    )
    runner = _RecordingRunner()
    monkeypatch.setattr(
        gaussian_postprocess,
        "_utc_now",
        lambda: datetime(2026, 7, 30, 2, 0, tzinfo=UTC),
    )

    assert package.ready_for_runner is True
    with pytest.raises(ValueError, match="not ready for runner dispatch"):
        gaussian.dispatch_gaussian_postprocess_node(package, runner)

    assert runner.requests == []


def test_gaussian_postprocess_dispatch_reissues_attempt_at_trusted_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    backfilled_at = datetime(2026, 7, 30, 0, 30, tzinfo=UTC)
    dispatch_at = datetime(2026, 7, 30, 2, 0, tzinfo=UTC)
    authorization = _authorization().model_copy(
        update={"expires_at": datetime(2026, 7, 30, 3, 0, tzinfo=UTC)}
    )
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=authorization,
            remote_execution_binding=_binding(plan),
            requested_at=backfilled_at,
        )
    )
    runner = _RecordingRunner()
    monkeypatch.setattr(gaussian_postprocess, "_utc_now", lambda: dispatch_at)

    gaussian.dispatch_gaussian_postprocess_node(package, runner)

    assert len(runner.requests) == 1
    assert runner.requests[0].requested_at == dispatch_at
    assert runner.requests[0].request_id != package.runner_submit_request.request_id
    assert (
        runner.requests[0].execution_package.execution_package_id
        != package.execution_package.execution_package_id
    )


def test_gaussian_postprocess_dispatch_rejects_readback_after_trusted_clock(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    authorization = _authorization().model_copy(
        update={"expires_at": datetime(2026, 7, 30, 3, 0, tzinfo=UTC)}
    )
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=authorization,
            remote_execution_binding=_binding(plan),
            requested_at=datetime(2026, 7, 30, 1, 0, tzinfo=UTC),
        )
    )
    runner = _RecordingRunner()
    monkeypatch.setattr(
        gaussian_postprocess,
        "_utc_now",
        lambda: datetime(2026, 7, 28, 23, 59, tzinfo=UTC),
    )

    with pytest.raises(ValueError, match="not ready for runner dispatch"):
        gaussian.dispatch_gaussian_postprocess_node(package, runner)

    assert runner.requests == []


def test_gaussian_postprocess_attempt_ids_bind_full_runner_request() -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    requested_at = datetime(2026, 7, 30, 1, 0, tzinfo=UTC)
    authorization = _authorization().model_copy(
        update={"expires_at": datetime(2026, 7, 30, 3, 0, tzinfo=UTC)}
    )
    readback = _staged_readback(plan)

    def build_attempt(
        attempt_authorization: ComputeAuthorization,
        attempt_readback: TrustedSubmissionReadback,
    ) -> gaussian.GaussianPostprocessRunnerPackage:
        return gaussian.build_gaussian_postprocess_runner_package(
            gaussian.GaussianPostprocessRunnerPackageRequest(
                plan=plan,
                materialized_input_bundle=_staged_bundle(plan),
                staged_readback=attempt_readback,
                authorization=attempt_authorization,
                remote_execution_binding=_binding_for_readback(attempt_readback),
                requested_at=requested_at,
            )
        )

    changed_authorization = authorization.model_copy(
        update={"purpose": "A distinct authorized execution attempt."}
    )
    changed_readback = TrustedSubmissionReadback.issue(
        **readback.model_dump(
            mode="python",
            exclude={"receipt_id", "content_sha256", "manifest", "read_at"},
        ),
        manifest=readback.manifest,
        read_at=datetime(2026, 7, 30, 0, 1, tzinfo=UTC),
    )
    attempts = [
        build_attempt(authorization, readback),
        build_attempt(changed_authorization, readback),
        build_attempt(authorization, changed_readback),
    ]

    assert all(attempt.ready_for_runner for attempt in attempts)
    assert len({attempt.package_id for attempt in attempts}) == 3
    assert len({attempt.execution_package.execution_package_id for attempt in attempts}) == 3
    assert len({attempt.runner_submit_request.request_id for attempt in attempts}) == 3


def test_gaussian_postprocess_dispatch_rejects_forged_contract_version() -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=_authorization(),
            remote_execution_binding=_binding(plan),
        )
    )
    forged = package.model_copy(update={"contract_version": "forged.v0"})
    runner = _RecordingRunner()

    with pytest.raises(ValidationError, match="contract version mismatch"):
        gaussian.dispatch_gaussian_postprocess_node(forged, runner)

    assert runner.requests == []


def test_gaussian_postprocess_rejects_forged_script_with_matching_digest() -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("formatted_checkpoint"))
    forged_script = "#!/usr/bin/env bash\necho unauthorized-command\n"
    forged = plan.model_copy(
        update={
            "script_text": forged_script,
            "script_sha256": sha256(forged_script.encode("utf-8")).hexdigest(),
        }
    )

    with pytest.raises(ValidationError, match="script"):
        gaussian.build_gaussian_postprocess_runner_package(
            gaussian.GaussianPostprocessRunnerPackageRequest(
                plan=forged,
                materialized_input_bundle=_staged_bundle(plan),
                staged_readback=_staged_readback(plan),
                authorization=_authorization(),
                remote_execution_binding=_binding(plan),
            )
        )


def test_gaussian_postprocess_dispatch_rejects_forged_package_id() -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=_authorization(),
            remote_execution_binding=_binding(plan),
        )
    )
    forged = package.model_copy(update={"package_id": "forged.package"})
    runner = _RecordingRunner()

    with pytest.raises(ValidationError, match="package id mismatch"):
        gaussian.dispatch_gaussian_postprocess_node(forged, runner)

    assert runner.requests == []


def test_gaussian_postprocess_dispatch_rejects_runner_profile_mismatch() -> None:
    plan = gaussian.build_gaussian_postprocess_node(_node_request("checkpoint_validate"))
    package = gaussian.build_gaussian_postprocess_runner_package(
        gaussian.GaussianPostprocessRunnerPackageRequest(
            plan=plan,
            materialized_input_bundle=_staged_bundle(plan),
            staged_readback=_staged_readback(plan),
            authorization=_authorization(),
            remote_execution_binding=_binding(plan),
        )
    )
    runner = _RecordingRunner()
    runner.profile_id = "other.slurm"

    with pytest.raises(ValueError, match="runner profile"):
        gaussian.dispatch_gaussian_postprocess_node(package, runner)
