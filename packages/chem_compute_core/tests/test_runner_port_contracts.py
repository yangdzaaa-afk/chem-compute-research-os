from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
    CanonicalExecutionContext,
    CollectionPackage,
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    MaterializedInputBundle,
    RunHandle,
    RunnerArtifactCollectionRequest,
    RunnerArtifactCollectionResult,
    RunnerCancelRequest,
    RunnerCancelResult,
    RunnerFailure,
    RunnerFailureKind,
    RunnerLogChunk,
    RunnerLogStreamKind,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerPort,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from pydantic import ValidationError

import chem_compute_core as core


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.runner.contract-001",
        operator="assistant.fixture",
        purpose="Exercise the runner-port contract without any external execution.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=["local.fake"],
        max_walltime_minutes=5,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["fake-run"],
    )


def _execution_package() -> ExecutionPackage:
    return ExecutionPackage(
        execution_package_id="execution-package.runner-contract-001",
        mission_ref=_ref("mission-001", "mission"),
        task_graph_ref=_ref("task-graph-001", "task_graph"),
        node_ref=_ref("task-001", "task_node"),
        capability_ref=_ref("capability.runner-port", "capability"),
        engine_or_provider_ref=_ref("engine.vasp.default", "engine"),
        authorization_ticket_ref=_ref("ticket.runner-001", "authorization_ticket"),
        materialized_input_refs=[_ref("artifact.input-001", "artifact")],
        runner_profile_ref="local.fake",
        command_or_submission_descriptor="fake-run",
        expected_artifact_roles=[ArtifactRole.LOG],
        collect_policy="collect declared log artifacts only",
        failure_policy="classify runner failures without scientific qualification",
    )


def _submit_request() -> RunnerSubmitRequest:
    return RunnerSubmitRequest(
        request_id="runner-submit-request-001",
        execution_package=_execution_package(),
        input_bundle=MaterializedInputBundle(
            task_id="task-001",
            workdir="C:/runner-contract-fixture",
            command_preview=["fake-run"],
        ),
        authorization=_authorization(),
        runner_profile_id="local.fake",
    )


def _bound_submit_request() -> RunnerSubmitRequest:
    request = _submit_request()
    return request.model_copy(
        update={
            "canonical_execution_context": CanonicalExecutionContext.issue(
                research_decision_package_ref=_ref(
                    "rdp.runner-contract-001", "research_decision_package"
                ),
                task_graph_ref=_ref("task-graph-001", "task_graph"),
                task_ref=_ref("task-001", "calculation_task"),
                submission_request_ref=_ref(
                    "runner-submit-request-001", "submission_request"
                ),
            )
        }
    )


def _handle() -> RunHandle:
    return RunHandle(
        run_id="run.runner-contract-001",
        task_id="task-001",
        runner_profile_id="local.fake",
        external_id="fake-queue-001",
    )


class _ContractRunner:
    profile_id = "local.fake"

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        return RunnerSubmitResult(
            request_id=request.request_id,
            run_handle=_handle(),
            queue_status=RunnerQueueStatus(
                run_id="run.runner-contract-001",
                state=RunnerQueueState.SUBMITTED,
                scheduler_state="submitted",
            ),
        )

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus:
        return RunnerQueueStatus(
            run_id=request.run_handle.run_id,
            state=RunnerQueueState.QUEUED,
            queue_position=2,
            scheduler_state="PENDING",
        )

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]:
        return [
            RunnerLogChunk(
                run_id=request.run_handle.run_id,
                stream=request.stream,
                content="queued\n",
                cursor="1",
                end_of_stream=False,
            )
        ]

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult:
        receipt = ArtifactReceipt(
            artifact_id="artifact.runner-contract-stdout",
            uri="memory://runner-contract/stdout",
            sha256="0" * 64,
            byte_size=7,
            media_type="text/plain",
            role=ArtifactRole.LOG,
            producing_run_id=request.run_handle.run_id,
        )
        return RunnerArtifactCollectionResult(
            request_id=request.request_id,
            artifact_bundle=ArtifactBundle(
                run_id=request.run_handle.run_id,
                artifacts=[receipt],
            ),
            queue_status=RunnerQueueStatus(
                run_id=request.run_handle.run_id,
                state=RunnerQueueState.COLLECTING,
            ),
        )

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult:
        return RunnerCancelResult(
            request_id=request.request_id,
            run_handle=request.run_handle,
            queue_status=RunnerQueueStatus(
                run_id=request.run_handle.run_id,
                state=RunnerQueueState.CANCELLED,
            ),
            cancellation_accepted=True,
        )


def test_runner_port_supports_submit_poll_logs_collect_and_cancel() -> None:
    runner = _ContractRunner()
    submit_request = _submit_request()

    assert isinstance(runner, RunnerPort)

    submit_result = runner.submit(submit_request)
    assert submit_result.queue_status.state == RunnerQueueState.SUBMITTED
    assert submit_result.run_handle == _handle()

    queue_status = runner.poll(
        RunnerPollRequest(
            run_handle=submit_result.run_handle,
            authorization=_authorization(),
        )
    )
    assert queue_status.state == RunnerQueueState.QUEUED
    assert queue_status.queue_position == 2

    chunks = runner.stream_logs(
        RunnerLogStreamRequest(
            run_handle=submit_result.run_handle,
            authorization=_authorization(),
            stream=RunnerLogStreamKind.STDOUT,
        )
    )
    assert chunks[0].content == "queued\n"
    assert chunks[0].end_of_stream is False

    collection = runner.collect_artifacts(
        RunnerArtifactCollectionRequest(
            request_id="runner-collect-request-001",
            run_handle=submit_result.run_handle,
            authorization=_authorization(),
            collection_package=CollectionPackage(
                collection_package_id="collection.runner-contract-001",
                execution_attempt_ref=_ref("run.runner-contract-001", "run"),
                source_locations=["memory://runner-contract/stdout"],
                artifact_role_plan={"stdout": ArtifactRole.LOG},
                sensitive_scan_required=True,
                max_transfer_bytes=1024,
                expected_required_files=["stdout"],
                missing_file_policy="block collection",
            ),
        )
    )
    assert collection.artifact_bundle.artifacts[0].role == ArtifactRole.LOG
    assert collection.queue_status.state == RunnerQueueState.COLLECTING

    cancellation = runner.cancel(
        RunnerCancelRequest(
            request_id="runner-cancel-request-001",
            run_handle=submit_result.run_handle,
            authorization=_authorization(),
            reason="fixture cancellation",
        )
    )
    assert cancellation.cancellation_accepted is True
    assert cancellation.queue_status.state == RunnerQueueState.CANCELLED


def test_runner_submit_request_rejects_profile_mismatch() -> None:
    payload = _submit_request().model_dump()
    payload["runner_profile_id"] = "cluster.slurm"

    with pytest.raises(ValidationError, match="runner_profile_id"):
        RunnerSubmitRequest(**payload)


def test_runner_submit_request_exact_binds_remote_execution_namespace() -> None:
    binding_type = getattr(core, "RemoteExecutionBindingV1", None)
    assert binding_type is not None
    staged_ref = _ref("immutable-vasp-staging.fixture", "immutable_vasp_staging")
    binding = binding_type.issue(
        runner_profile_ref="yzw-cluster.slurm",
        transport_target="yzw-cluster",
        namespace="sealed/vasp.fixture",
        remote_workdir="/home/gengzi/yzw/jobs/sealed/vasp.fixture",
        staged_ref=staged_ref,
        staged_manifest_sha256="a" * 64,
        staged_readback_receipt_id="readback.vasp.fixture",
        authorization_ref="ticket.remote.fixture",
        service_identity="vasp-staging-service",
        scheduler_identity="slurm-runner",
        job_start_verifier_ref=_ref(
            "vasp-job-start-verifier.fixture",
            "job_start_manifest_verifier",
        ),
    )
    authorization = _authorization().model_copy(
        update={
            "authorization_id": "ticket.remote.fixture",
            "allowed_runner_profiles": ["yzw-cluster.slurm"],
        }
    )
    execution_package = _execution_package().model_copy(
        update={
            "authorization_ticket_ref": authorization.ref(),
            "materialized_input_refs": [staged_ref],
            "runner_profile_ref": "yzw-cluster.slurm",
        }
    )

    request = RunnerSubmitRequest(
        request_id="runner-submit-request.remote.fixture",
        execution_package=execution_package,
        input_bundle=_submit_request().input_bundle,
        authorization=authorization,
        runner_profile_id="yzw-cluster.slurm",
        remote_execution_binding=binding,
    )

    assert request.remote_execution_binding == binding
    assert binding.remote_workdir == "/home/gengzi/yzw/jobs/sealed/vasp.fixture"
    assert binding.namespace == "sealed/vasp.fixture"
    assert binding.binding_id.startswith("remote-execution.")

    with pytest.raises(ValidationError, match="frozen"):
        binding.remote_workdir = "/home/gengzi/yzw/jobs/sealed/vasp.other"

    with pytest.raises(ValidationError, match="authorization"):
        RunnerSubmitRequest.model_validate(
            request.model_dump(mode="python")
            | {
                "authorization": authorization.model_copy(
                    update={"authorization_id": "ticket.remote.other"}
                )
            }
        )


def test_remote_execution_binding_accepts_engine_neutral_immutable_staging() -> None:
    binding = core.RemoteExecutionBindingV1.issue(
        runner_profile_ref="yzw-cluster.slurm",
        transport_target="yzw-cluster",
        namespace="sealed/gaussian.fixture",
        remote_workdir="/home/gengzi/yzw/jobs/sealed/gaussian.fixture",
        staged_ref=_ref(
            "immutable-gaussian-staging.fixture",
            "immutable_execution_staging",
        ),
        staged_manifest_sha256="b" * 64,
        staged_readback_receipt_id="readback.gaussian.fixture",
        authorization_ref="ticket.gaussian.fixture",
        service_identity="gaussian-staging-service",
        scheduler_identity="slurm-runner",
        job_start_verifier_ref=_ref(
            "gaussian-job-start-verifier.fixture",
            "job_start_manifest_verifier",
        ),
    )

    assert binding.staged_ref.ref_type == "immutable_execution_staging"

    with pytest.raises(ValidationError, match="immutable execution staging"):
        core.RemoteExecutionBindingV1.issue(
            runner_profile_ref=binding.runner_profile_ref,
            transport_target=binding.transport_target,
            namespace=binding.namespace,
            remote_workdir=binding.remote_workdir,
            staged_ref=_ref("artifact.gaussian.fixture", "artifact"),
            staged_manifest_sha256=binding.staged_manifest_sha256,
            staged_readback_receipt_id=binding.staged_readback_receipt_id,
            authorization_ref=binding.authorization_ref,
            service_identity=binding.service_identity,
            scheduler_identity=binding.scheduler_identity,
            job_start_verifier_ref=binding.job_start_verifier_ref,
        )


@pytest.mark.parametrize(
    ("field_name", "control_character"),
    [
        ("namespace", "\r"),
        ("namespace", "\n"),
        ("namespace", "\0"),
        ("remote_workdir", "\r"),
        ("remote_workdir", "\n"),
        ("remote_workdir", "\0"),
    ],
)
def test_remote_execution_binding_rejects_embedded_control_characters(
    field_name: str,
    control_character: str,
) -> None:
    values = {
        "runner_profile_ref": "yzw-cluster.slurm",
        "transport_target": "yzw-cluster",
        "namespace": "sealed/vasp.fixture",
        "remote_workdir": "/home/gengzi/yzw/jobs/sealed/vasp.fixture",
        "staged_ref": _ref(
            "immutable-vasp-staging.fixture",
            "immutable_vasp_staging",
        ),
        "staged_manifest_sha256": "a" * 64,
        "staged_readback_receipt_id": "readback.vasp.fixture",
        "authorization_ref": "ticket.remote.fixture",
        "service_identity": "vasp-staging-service",
        "scheduler_identity": "slurm-runner",
        "job_start_verifier_ref": _ref(
            "vasp-job-start-verifier.fixture",
            "job_start_manifest_verifier",
        ),
    }
    values[field_name] = str(values[field_name]).replace(
        "vasp.fixture",
        f"vasp{control_character}fixture",
    )

    with pytest.raises(ValidationError, match="control characters"):
        core.RemoteExecutionBindingV1.issue(**values)


def test_runner_observation_and_collection_requests_require_authorization() -> None:
    with pytest.raises(ValidationError, match="authorization"):
        RunnerPollRequest(run_handle=_handle())

    with pytest.raises(ValidationError, match="authorization"):
        RunnerLogStreamRequest(
            run_handle=_handle(),
            stream=RunnerLogStreamKind.STDOUT,
        )

    with pytest.raises(ValidationError, match="authorization"):
        RunnerArtifactCollectionRequest(
            request_id="runner-collect-request-002",
            run_handle=_handle(),
            collection_package=CollectionPackage(
                collection_package_id="collection.runner-contract-002",
                execution_attempt_ref=_ref("run.runner-contract-001", "run"),
                source_locations=["memory://runner-contract/stdout"],
                artifact_role_plan={"stdout": ArtifactRole.LOG},
                sensitive_scan_required=True,
                max_transfer_bytes=1024,
                expected_required_files=["stdout"],
                missing_file_policy="block collection",
            ),
        )


def test_runner_timeout_and_failure_classification_remain_operational_only() -> None:
    timeout = RunnerFailure(
        failure_id="runner-failure-timeout-001",
        kind=RunnerFailureKind.TIMEOUT,
        message="The runner exceeded its authorized walltime.",
        retryable=False,
    )
    status = RunnerQueueStatus(
        run_id="run.runner-contract-001",
        state=RunnerQueueState.FAILED,
        failure=timeout,
    )

    assert status.failure is not None
    assert status.failure.kind == RunnerFailureKind.TIMEOUT
    assert status.is_terminal is True
    assert status.is_scientific_result is False


def test_runner_contracts_are_exported_from_the_core_package() -> None:
    assert core.RunnerPort is RunnerPort
    assert core.RunnerSubmitRequest is RunnerSubmitRequest
    assert core.RunnerQueueStatus is RunnerQueueStatus
    assert core.RunnerArtifactCollectionResult is RunnerArtifactCollectionResult
    assert core.RunnerFailureKind is RunnerFailureKind
