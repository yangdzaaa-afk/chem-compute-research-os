import json
import subprocess
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from pathlib import Path, PurePosixPath

import pytest
from chem_compute_core.artifact_provenance import (
    EvidencePackageAssemblyRequest,
    assemble_evidence_package,
    query_evidence_lineage,
)
from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    ArtifactRole,
    ClaimEligibility,
    CollectionPackage,
    ComputeAuthorization,
    DomainRef,
    EvidenceLevel,
    ExecutionPackage,
    GateStatus,
    MaterializedInputBundle,
    RemoteExecutionBindingV1,
    RunnerArtifactCollectionRequest,
    RunnerCancelRequest,
    RunnerFailureKind,
    RunnerLogStreamKind,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerPort,
    RunnerQueueState,
    RunnerSubmitRequest,
)
from chem_compute_core.lifecycle_events import (
    LifecycleEventEnvelopeCreate,
    LifecycleEventEnvelopeModel,
    LifecycleEventState,
    LifecycleEventStream,
    LifecycleEventTopic,
    LifecycleObjectKind,
    build_lifecycle_event_envelope,
)
from chem_compute_ops.ssh_slurm_runner import (
    OpenSshRemoteCommandExecutor,
    RemoteCommandResult,
    SshSlurmRunner,
    SshSlurmTransportProfile,
)

import chem_compute_ops as ops


@dataclass
class RecordingRemoteExecutor:
    responses: list[RemoteCommandResult]
    transport_profile: SshSlurmTransportProfile = field(
        default_factory=lambda: _transport_profile()
    )
    calls: list[tuple[str, str, list[str], int]] = field(default_factory=list)

    def run(
        self,
        *,
        target: str,
        workdir: str,
        command: list[str],
        timeout_seconds: int,
    ) -> RemoteCommandResult:
        self.calls.append((target, workdir, command, timeout_seconds))
        return self.responses.pop(0)


def _transport_profile(**updates: object) -> SshSlurmTransportProfile:
    data: dict[str, object] = {
        "profile_id": "yzw-cluster.slurm",
        "ssh_target": "yzw-cluster",
        "remote_root": "/home/gengzi/yzw",
        "ssh_executable": r"C:\Windows\System32\OpenSSH\ssh.exe",
        "allowed_commands": [
            "sbatch",
            "squeue",
            "sacct",
            "tail",
            "sha256sum",
            "python3",
            "scancel",
        ],
        "connect_timeout_seconds": 15,
        "command_timeout_seconds": 120,
        "source_profile_ref": "mcp.remote_cluster_profile:yzw-cluster",
    }
    data.update(updates)
    return SshSlurmTransportProfile.model_validate(data)


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _authorization(
    *,
    expires_at: datetime | None = None,
    runner_profile: str = "yzw-cluster.slurm",
) -> ComputeAuthorization:
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="ticket.ssh-slurm-001",
            approval_decision_ref="approval.ssh-slurm-001",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=[
                "run.submit",
                "run.observe",
                "run.logs",
                "run.collect",
                "run.cancel",
            ],
            runner_profile_refs=[runner_profile],
            allowed_commands=[
                "sbatch *",
                "squeue *",
                "sacct *",
                "tail *",
                "sha256sum *",
                "python3 -c *",
                "scancel *",
            ],
            resource_limits={
                "plugins": ["ops.ssh_slurm"],
                "max_walltime_minutes": 10,
                "max_nodes": 1,
                "max_cpus": 1,
                "max_gpus": 0,
                "max_storage_gb": 1.0,
            },
            target_environment="cluster:yzw-cluster",
            stop_conditions=["stop on scheduler rejection or timeout"],
            expires_at=expires_at or datetime.now(UTC) + timedelta(hours=1),
        )
    )
    return build_compute_authorization_from_ticket(
        ticket,
        operator="assistant.fixture",
        purpose="Exercise an authorized SSH/Slurm runner contract only.",
    )


def _raw_authorization(
    *,
    expires_at: datetime | None = None,
    runner_profile: str = "yzw-cluster.slurm",
) -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.ssh-slurm-001",
        operator="assistant.fixture",
        purpose="Exercise an authorized SSH/Slurm runner contract only.",
        allowed_plugins=["ops.ssh_slurm"],
        allowed_runner_profiles=[runner_profile],
        max_walltime_minutes=10,
        max_nodes=1,
        max_cpus=1,
        expires_at=expires_at or datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["sbatch *", "squeue *", "sacct *", "tail *", "sha256sum *", "scancel *"],
        stop_conditions=["stop on scheduler rejection or timeout"],
    )


def _remote_binding(
    authorization: ComputeAuthorization,
    *,
    remote_workdir: str = "/home/gengzi/yzw/chem_compute_runner_tests",
    transport_target: str = "yzw-cluster",
) -> RemoteExecutionBindingV1:
    remote_path = PurePosixPath(remote_workdir)
    return RemoteExecutionBindingV1.issue(
        runner_profile_ref="yzw-cluster.slurm",
        transport_target=transport_target,
        namespace=remote_path.name,
        remote_workdir=remote_path.as_posix(),
        staged_ref=_ref("immutable-staging.ssh-slurm-001", "immutable_vasp_staging"),
        staged_manifest_sha256="a" * 64,
        staged_readback_receipt_id="readback.ssh-slurm-001",
        authorization_ref=authorization.authorization_id,
        service_identity="vasp-staging-service",
        scheduler_identity="slurm-runner",
        job_start_verifier_ref=_ref(
            "job-start-verifier.ssh-slurm-001",
            "job_start_manifest_verifier",
        ),
    )


def _request(
    tmp_path,
    authorization: ComputeAuthorization,
    *,
    remote_workdir: str = "/home/gengzi/yzw/chem_compute_runner_tests",
    transport_target: str = "yzw-cluster",
) -> RunnerSubmitRequest:
    binding = _remote_binding(
        authorization,
        remote_workdir=remote_workdir,
        transport_target=transport_target,
    )
    return RunnerSubmitRequest(
        request_id="ssh-slurm-submit-001",
        execution_package=ExecutionPackage(
            execution_package_id="execution-package.ssh-slurm-001",
            mission_ref=_ref("mission-001", "mission"),
            task_graph_ref=_ref("task-graph-001", "task_graph"),
            node_ref=_ref("task-001", "task_node"),
            capability_ref=_ref("capability.runner-port", "capability"),
            engine_or_provider_ref=_ref("engine.vasp.default", "engine"),
            authorization_ticket_ref=_ref("ticket.ssh-slurm-001", "authorization_ticket"),
            materialized_input_refs=[binding.staged_ref],
            runner_profile_ref="yzw-cluster.slurm",
            command_or_submission_descriptor="sbatch remote submit.sh",
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect declared remote log artifacts only",
            failure_policy="classify remote runner failures without scientific qualification",
        ),
        input_bundle=MaterializedInputBundle(
            task_id="task-001",
            workdir=tmp_path,
            command_preview=[
                "sbatch",
                f"--chdir={remote_workdir}",
                "submit.sh",
            ],
        ),
        authorization=authorization,
        runner_profile_id="yzw-cluster.slurm",
        remote_execution_binding=binding,
    )


def _runner(executor: RecordingRemoteExecutor) -> SshSlurmRunner:
    return SshSlurmRunner(
        transport_profile=executor.transport_profile,
        executor=executor,
    )


def _collection_request(
    run_handle, authorization: ComputeAuthorization
) -> RunnerArtifactCollectionRequest:
    return RunnerArtifactCollectionRequest(
        request_id="ssh-slurm-collect-001",
        run_handle=run_handle,
        authorization=authorization,
        collection_package=CollectionPackage(
            collection_package_id="collection.ssh-slurm-001",
            execution_attempt_ref=_ref(run_handle.run_id, "run"),
            source_locations=["ssh://yzw-cluster/home/gengzi/yzw/chem_compute_runner_tests"],
            artifact_role_plan={"slurm-123.out": ArtifactRole.LOG},
            sensitive_scan_required=True,
            max_transfer_bytes=4096,
            expected_required_files=["slurm-123.out"],
            missing_file_policy="block collection",
        ),
    )


def test_ssh_slurm_runner_blocks_unauthorized_submit_before_remote_execution(tmp_path) -> None:
    executor = RecordingRemoteExecutor(responses=[])
    runner = _runner(executor)
    authorization = _authorization(runner_profile="other.profile")

    submitted = runner.submit(_request(tmp_path, authorization))

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert submitted.authorization_receipt_ref is not None
    refused_receipt = runner.get_authorization_receipt(submitted.authorization_receipt_ref)
    assert refused_receipt.authorization_status == "refused"
    assert refused_receipt.receipt_kind.value == "wrong_scope"
    assert refused_receipt.denied_reason == "runner_profile_not_authorized"
    assert executor.calls == []


def test_ssh_slurm_runner_blocks_expired_authorization_before_remote_execution(tmp_path) -> None:
    executor = RecordingRemoteExecutor(responses=[])
    runner = _runner(executor)
    authorization = _authorization(expires_at=datetime.now(UTC) - timedelta(seconds=1))

    submitted = runner.submit(_request(tmp_path, authorization))

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_EXPIRED
    assert submitted.authorization_receipt_ref is not None
    refused_receipt = runner.get_authorization_receipt(submitted.authorization_receipt_ref)
    assert refused_receipt.receipt_kind.value == "expired"
    assert refused_receipt.denied_reason == "compute_authorization_expired"
    assert executor.calls == []


def test_ssh_slurm_runner_classifies_naive_expiration_before_remote_execution(
    tmp_path,
) -> None:
    executor = RecordingRemoteExecutor(responses=[])
    runner = _runner(executor)
    authorization = _authorization(expires_at=datetime(2020, 1, 1))

    submitted = runner.submit(_request(tmp_path, authorization))

    assert submitted.run_handle is None
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_EXPIRED
    assert submitted.authorization_receipt_ref is not None
    assert executor.calls == []


def test_ssh_slurm_runner_blocks_non_ticketed_authorization_before_remote_execution(
    tmp_path,
) -> None:
    executor = RecordingRemoteExecutor(responses=[])
    runner = _runner(executor)
    authorization = _raw_authorization()

    submitted = runner.submit(_request(tmp_path, authorization))

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert "ticket-backed" in submitted.failure.message
    assert executor.calls == []


def test_ssh_slurm_runner_uses_each_request_bound_remote_workdir(tmp_path) -> None:
    executor = RecordingRemoteExecutor(
        responses=[
            RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n"),
            RemoteCommandResult(return_code=0, stdout="Submitted batch job 124\n"),
        ]
    )
    runner = _runner(executor)
    authorization = _authorization()
    second_workdir = "/home/gengzi/yzw/chem_compute_runner_tests_second"

    first = runner.submit(_request(tmp_path, authorization))
    second = runner.submit(_request(tmp_path, authorization, remote_workdir=second_workdir))

    assert first.run_handle is not None
    assert second.run_handle is not None
    assert [call[1] for call in executor.calls] == [
        "/home/gengzi/yzw/chem_compute_runner_tests",
        second_workdir,
    ]
    assert first.run_handle.remote_execution_binding is not None
    assert second.run_handle.remote_execution_binding is not None
    assert first.run_handle.remote_execution_binding.remote_workdir != (
        second.run_handle.remote_execution_binding.remote_workdir
    )


@pytest.mark.parametrize(
    "request_update",
    [
        {"remote_execution_binding": None},
        {"transport_target": "other-cluster"},
        {"remote_workdir": "/home/gengzi/other-root/run"},
    ],
)
def test_ssh_slurm_runner_blocks_unbound_or_misbound_remote_workdir_before_execution(
    tmp_path,
    request_update: dict[str, object],
) -> None:
    executor = RecordingRemoteExecutor(
        responses=[RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n")]
    )
    runner = _runner(executor)
    authorization = _authorization()
    if "remote_execution_binding" in request_update:
        request = _request(tmp_path, authorization).model_copy(update=request_update)
    else:
        request = _request(tmp_path, authorization, **request_update)

    submitted = runner.submit(request)

    assert submitted.run_handle is None
    assert submitted.queue_status.state is RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind is RunnerFailureKind.AUTHORIZATION_DENIED
    assert executor.calls == []


def test_ssh_slurm_runner_blocks_command_chdir_drift_before_execution(tmp_path) -> None:
    executor = RecordingRemoteExecutor(
        responses=[RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n")]
    )
    runner = _runner(executor)
    authorization = _authorization()
    request = _request(tmp_path, authorization)
    request = request.model_copy(
        update={
            "input_bundle": request.input_bundle.model_copy(
                update={
                    "command_preview": [
                        "sbatch",
                        "--chdir=/home/gengzi/yzw/other",
                        "submit.sh",
                    ]
                }
            )
        }
    )

    submitted = runner.submit(request)

    assert submitted.run_handle is None
    assert submitted.queue_status.state is RunnerQueueState.BLOCKED
    assert executor.calls == []


def test_ssh_slurm_runner_delegates_submit_poll_logs_collect_and_cancel(tmp_path) -> None:
    checksum = sha256(b"scheduler log\n").hexdigest()
    executor = RecordingRemoteExecutor(
        responses=[
            RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n"),
            RemoteCommandResult(return_code=0, stdout="RUNNING\n"),
            RemoteCommandResult(return_code=0, stdout="scheduler log\n"),
            RemoteCommandResult(
                return_code=0,
                stdout=json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-manifest.v1",
                        "artifacts": [
                            {
                                "filename": "slurm-123.out",
                                "sha256": checksum,
                                "byte_size": len(b"scheduler log\n"),
                            }
                        ],
                    }
                ),
            ),
            RemoteCommandResult(return_code=0),
        ]
    )
    runner = _runner(executor)
    authorization = _authorization()
    request = _request(tmp_path, authorization)

    assert isinstance(runner, RunnerPort)
    submitted = runner.submit(request)
    assert submitted.run_handle is not None
    assert submitted.run_handle.external_id == "123"
    assert submitted.authorization_receipt_ref is not None
    approved_receipt = runner.get_authorization_receipt(submitted.authorization_receipt_ref)
    assert approved_receipt.authorization_status == "approved"
    assert approved_receipt.receipt_kind.value == "approval"
    assert approved_receipt.authorization_ticket_ref == "ticket.ssh-slurm-001"
    observed = runner.poll(
        RunnerPollRequest(run_handle=submitted.run_handle, authorization=authorization)
    )
    assert observed.state == RunnerQueueState.RUNNING
    assert observed.authorization_receipt_ref is not None

    chunks = runner.stream_logs(
        RunnerLogStreamRequest(
            run_handle=submitted.run_handle,
            authorization=authorization,
            stream=RunnerLogStreamKind.STDOUT,
            max_bytes=1024,
        )
    )
    assert chunks[0].content == "scheduler log\n"
    assert chunks[0].authorization_receipt_ref is not None

    collection = runner.collect_artifacts(_collection_request(submitted.run_handle, authorization))
    assert collection.failure is None
    assert collection.authorization_receipt_ref is not None
    assert collection.artifact_bundle.artifacts[0].sha256 == checksum
    assert collection.artifact_bundle.artifacts[0].byte_size == len(b"scheduler log\n")
    assert collection.artifact_bundle.artifacts[0].uri.endswith("/slurm-123.out")

    cancelled = runner.cancel(
        RunnerCancelRequest(
            request_id="ssh-slurm-cancel-001",
            run_handle=submitted.run_handle,
            authorization=authorization,
            reason="fixture cancellation",
        )
    )
    assert cancelled.cancellation_accepted is True
    assert cancelled.authorization_receipt_ref is not None
    assert [call[2][0] for call in executor.calls] == [
        "sbatch",
        "squeue",
        "tail",
        "python3",
        "scancel",
    ]
    assert {call[1] for call in executor.calls} == {"/home/gengzi/yzw/chem_compute_runner_tests"}


def test_ssh_slurm_runner_lifecycle_results_bind_event_artifact_and_evidence_refs(
    tmp_path: Path,
) -> None:
    checksum = sha256(b"scheduler log\n").hexdigest()
    executor = RecordingRemoteExecutor(
        responses=[
            RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n"),
            RemoteCommandResult(return_code=0, stdout="RUNNING\n"),
            RemoteCommandResult(return_code=0, stdout="scheduler log\n"),
            RemoteCommandResult(
                return_code=0,
                stdout=json.dumps(
                    {
                        "schema_version": "chem.compute.remote-artifact-manifest.v1",
                        "artifacts": [
                            {
                                "filename": "slurm-123.out",
                                "sha256": checksum,
                                "byte_size": len(b"scheduler log\n"),
                            }
                        ],
                    }
                ),
            ),
            RemoteCommandResult(return_code=0),
        ]
    )
    runner = _runner(executor)
    authorization = _authorization()
    request = _request(tmp_path, authorization)

    submitted = runner.submit(request)
    assert submitted.run_handle is not None
    observed = runner.poll(
        RunnerPollRequest(run_handle=submitted.run_handle, authorization=authorization)
    )
    log_chunk = runner.stream_logs(
        RunnerLogStreamRequest(
            run_handle=submitted.run_handle,
            authorization=authorization,
            stream=RunnerLogStreamKind.STDOUT,
            max_bytes=1024,
        )
    )[0]
    collection_request = _collection_request(submitted.run_handle, authorization)
    collection = runner.collect_artifacts(collection_request)
    cancelled = runner.cancel(
        RunnerCancelRequest(
            request_id="ssh-slurm-cancel-evidence-001",
            run_handle=submitted.run_handle,
            authorization=authorization,
            reason="fixture evidence closeout",
        )
    )

    assert submitted.queue_status.state == RunnerQueueState.SUBMITTED
    assert observed.state == RunnerQueueState.RUNNING
    assert collection.queue_status.state == RunnerQueueState.RUNNING
    assert cancelled.queue_status.state == RunnerQueueState.CANCELLED
    assert {
        submitted.queue_status.run_id,
        observed.run_id,
        log_chunk.run_id,
        collection.artifact_bundle.run_id,
        cancelled.run_handle.run_id,
    } == {submitted.run_handle.run_id}
    assert log_chunk.content == "scheduler log\n"
    assert log_chunk.cursor == str(len(b"scheduler log\n"))

    result_receipt_refs = [
        submitted.authorization_receipt_ref,
        observed.authorization_receipt_ref,
        log_chunk.authorization_receipt_ref,
        collection.authorization_receipt_ref,
        cancelled.authorization_receipt_ref,
    ]
    assert all(ref is not None for ref in result_receipt_refs)
    receipt_refs = [ref for ref in result_receipt_refs if ref is not None]
    assert submitted.queue_status.authorization_receipt_ref == receipt_refs[0]
    assert collection.queue_status.authorization_receipt_ref == receipt_refs[3]
    assert cancelled.queue_status.authorization_receipt_ref == receipt_refs[4]
    receipts = [runner.get_authorization_receipt(ref) for ref in receipt_refs]
    assert [receipt.action for receipt in receipts] == [
        "run.submit",
        "run.observe",
        "run.logs",
        "run.collect",
        "run.cancel",
    ]
    assert len({receipt.receipt_id for receipt in receipts}) == len(receipts)
    assert all(receipt.authorization_status == "approved" for receipt in receipts)
    assert all(receipt.gate_status == GateStatus.PASS for receipt in receipts)
    assert all(
        receipt.evidence_refs == [authorization.authorization_ticket_ref] for receipt in receipts
    )

    artifact = collection.artifact_bundle.artifacts[0]
    assert artifact.sha256 == checksum
    assert artifact.producing_run_id == submitted.run_handle.run_id
    artifact_ref = DomainRef(ref_id=artifact.artifact_id, ref_type="artifact")

    event_specs = [
        (
            "event.runner.submitted.001",
            LifecycleEventTopic.NODE_SUBMITTED,
            LifecycleEventState.SUBMITTED,
            [
                request.execution_package.execution_package_id,
                submitted.run_handle.run_id,
                receipt_refs[0].ref_id,
            ],
            [],
        ),
        (
            "event.runner.running.002",
            LifecycleEventTopic.NODE_RUNNING,
            LifecycleEventState.RUNNING,
            [submitted.run_handle.run_id, receipt_refs[1].ref_id],
            [],
        ),
        (
            "event.runner.collected.003",
            LifecycleEventTopic.NODE_COLLECTED,
            LifecycleEventState.COLLECTED,
            [
                submitted.run_handle.run_id,
                collection_request.collection_package.collection_package_id,
                receipt_refs[3].ref_id,
            ],
            [artifact.artifact_id],
        ),
    ]
    events: list[LifecycleEventEnvelopeModel] = []
    for sequence_number, (
        event_id,
        topic,
        state,
        authoritative_refs,
        artifact_receipt_refs,
    ) in enumerate(event_specs, start=1):
        events.append(
            build_lifecycle_event_envelope(
                LifecycleEventEnvelopeCreate(
                    event_id=event_id,
                    stream=LifecycleEventStream.EXECUTION,
                    topic=topic,
                    object_kind=LifecycleObjectKind.NODE_EXECUTION,
                    object_ref=request.execution_package.node_ref.ref_id,
                    lifecycle_state=state,
                    ordering_key=submitted.run_handle.run_id,
                    sequence_number=sequence_number,
                    idempotency_key=f"{submitted.run_handle.run_id}:{state.value}",
                    authoritative_refs=authoritative_refs,
                    artifact_receipt_refs=artifact_receipt_refs,
                    replay_metadata={"source": "PROM-T0022"},
                ),
                prior_envelopes=events,
            )
        )
    assert all(event.side_effects_replayable is False for event in events)
    assert events[-1].artifact_receipt_refs == [artifact.artifact_id]

    event_refs = [DomainRef(ref_id=event.event_id, ref_type="lifecycle_event") for event in events]
    evidence = assemble_evidence_package(
        EvidencePackageAssemblyRequest(
            evidence_package_id="evidence.package.runner.integration.001",
            input_refs=[request.execution_package.ref(), *event_refs],
            output_artifact_refs=[artifact_ref],
            gate_refs=[DomainRef(ref_id=receipts[3].gate_id, ref_type="gate_result")],
            gate_statuses=[receipts[3].gate_status],
            authorization_receipt_refs=receipt_refs,
            evidence_level=EvidenceLevel.FIXTURE,
            claim_eligibility_ceiling=ClaimEligibility.ENGINEERING_VALIDATION,
            limitations=[
                "local simulated scheduler integration only",
                "no SSH, scheduler, remote write, or scientific result",
            ],
        )
    )
    lineage = query_evidence_lineage(evidence)

    assert evidence.evidence_package.artifact_refs == [artifact_ref]
    assert evidence.authorization_receipt_refs == receipt_refs
    for event_ref in event_refs:
        assert (
            event_ref.ref_id,
            evidence.evidence_package.evidence_package_id,
            "input",
        ) in lineage.edges
    for receipt_ref in receipt_refs:
        assert (
            receipt_ref.ref_id,
            evidence.evidence_package.evidence_package_id,
            "authorization_receipt",
        ) in lineage.edges
    assert (
        artifact.artifact_id,
        evidence.evidence_package.evidence_package_id,
        "output_artifact",
    ) in lineage.edges
    assert lineage.warnings == (
        "missing_reference_state_ref",
        "missing_source_quality_refs",
    )
    assert lineage.read_only is True
    assert lineage.side_effects == ()


def test_transport_profile_and_runner_reject_unbound_configuration() -> None:
    profile = _transport_profile()
    assert isinstance(profile.allowed_commands, tuple)
    default_runner = SshSlurmRunner(
        transport_profile=profile,
    )
    assert isinstance(default_runner.executor, OpenSshRemoteCommandExecutor)
    with pytest.raises(ValueError, match="required lifecycle commands"):
        _transport_profile(allowed_commands=["sbatch", "squeue"])
    with pytest.raises(ValueError, match="safe SSH target"):
        _transport_profile(ssh_target="-oProxyCommand=unsafe")
    with pytest.raises(ValueError, match="OpenSSH executable"):
        _transport_profile(ssh_executable="powershell.exe")
    with pytest.raises(ValueError, match="remote root"):
        _transport_profile(remote_root="/")
    copied_invalid_profile = profile.model_copy(update={"ssh_target": "-oProxyCommand=unsafe"})
    with pytest.raises(ValueError, match="safe SSH target"):
        SshSlurmRunner(
            transport_profile=copied_invalid_profile,
        )

    mismatched_executor = RecordingRemoteExecutor(
        responses=[],
        transport_profile=_transport_profile(ssh_target="other-cluster"),
    )
    with pytest.raises(ValueError, match="executor transport profile"):
        SshSlurmRunner(
            transport_profile=profile,
            executor=mismatched_executor,
        )


def test_openssh_executor_uses_bound_argument_list_and_blocks_scope_escape(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake_run(command: list[str], **kwargs: object) -> subprocess.CompletedProcess[str]:
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            args=command,
            returncode=0,
            stdout="Submitted batch job 123\n",
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    profile = _transport_profile()
    executor = OpenSshRemoteCommandExecutor(profile)
    result = executor.run(
        target="yzw-cluster",
        workdir="/home/gengzi/yzw/task with space",
        command=["sbatch", "submit file.sh"],
        timeout_seconds=60,
    )

    assert result.return_code == 0
    assert result.stdout == "Submitted batch job 123\n"
    command, kwargs = calls[0]
    assert command[:11] == [
        r"C:\Windows\System32\OpenSSH\ssh.exe",
        "-n",
        "-T",
        "-o",
        "BatchMode=yes",
        "-o",
        "ClearAllForwardings=yes",
        "-o",
        "PermitLocalCommand=no",
        "-o",
        "StrictHostKeyChecking=yes",
    ]
    assert command[11:13] == ["-o", "ConnectTimeout=15"]
    assert command[-2] == "yzw-cluster"
    assert command[-1] == ("cd -- '/home/gengzi/yzw/task with space' && sbatch 'submit file.sh'")
    assert kwargs["shell"] is False
    assert kwargs["stdin"] is subprocess.DEVNULL
    assert kwargs["timeout"] == 60

    with pytest.raises(ValueError, match="SSH target"):
        executor.run(
            target="other-cluster",
            workdir="/home/gengzi/yzw/task",
            command=["sbatch", "submit.sh"],
            timeout_seconds=60,
        )
    with pytest.raises(ValueError, match="remote root"):
        executor.run(
            target="yzw-cluster",
            workdir="/tmp/outside",
            command=["sbatch", "submit.sh"],
            timeout_seconds=60,
        )
    with pytest.raises(ValueError, match="allowed by the transport profile"):
        executor.run(
            target="yzw-cluster",
            workdir="/home/gengzi/yzw/task",
            command=["bash", "submit.sh"],
            timeout_seconds=60,
        )
    assert len(calls) == 1


def test_openssh_executor_normalizes_timeout_and_missing_executable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    profile = _transport_profile()
    executor = OpenSshRemoteCommandExecutor(profile)

    def raise_timeout(*_args: object, **_kwargs: object) -> None:
        raise subprocess.TimeoutExpired(
            cmd="ssh",
            timeout=60,
            output=b"partial stdout",
            stderr=b"partial stderr",
        )

    monkeypatch.setattr(subprocess, "run", raise_timeout)
    timed_out = executor.run(
        target="yzw-cluster",
        workdir="/home/gengzi/yzw/task",
        command=["squeue", "-j", "123"],
        timeout_seconds=60,
    )
    assert timed_out == RemoteCommandResult(
        return_code=124,
        stdout="partial stdout",
        stderr="partial stderr",
        timed_out=True,
    )

    def raise_missing(*_args: object, **_kwargs: object) -> None:
        raise FileNotFoundError("ssh.exe not found")

    monkeypatch.setattr(subprocess, "run", raise_missing)
    unavailable = executor.run(
        target="yzw-cluster",
        workdir="/home/gengzi/yzw/task",
        command=["squeue", "-j", "123"],
        timeout_seconds=60,
    )
    assert unavailable.return_code == 127
    assert unavailable.timed_out is False
    assert "OpenSSH transport unavailable" in unavailable.stderr


def test_submit_requires_sbatch_even_when_another_command_is_authorized(tmp_path) -> None:
    executor = RecordingRemoteExecutor(responses=[])
    runner = _runner(executor)
    request = _request(tmp_path, _authorization())
    request = request.model_copy(
        update={
            "input_bundle": request.input_bundle.model_copy(
                update={"command_preview": ["tail", "slurm-123.out"]}
            )
        }
    )

    submitted = runner.submit(request)

    assert submitted.run_handle is None
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert executor.calls == []


def test_ssh_slurm_runner_classifies_submission_timeout(tmp_path) -> None:
    executor = RecordingRemoteExecutor(
        responses=[RemoteCommandResult(return_code=1, timed_out=True)]
    )
    runner = _runner(executor)

    submitted = runner.submit(_request(tmp_path, _authorization()))

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.FAILED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.TIMEOUT
    assert len(executor.calls) == 1


def test_ssh_slurm_runner_uses_sacct_for_terminal_timeout_classification(tmp_path) -> None:
    executor = RecordingRemoteExecutor(
        responses=[
            RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n"),
            RemoteCommandResult(return_code=0),
            RemoteCommandResult(return_code=0, stdout="TIMEOUT\n"),
        ]
    )
    runner = _runner(executor)
    authorization = _authorization()
    submitted = runner.submit(_request(tmp_path, authorization))
    assert submitted.run_handle is not None

    status = runner.poll(
        RunnerPollRequest(run_handle=submitted.run_handle, authorization=authorization)
    )

    assert status.state == RunnerQueueState.FAILED
    assert status.failure is not None
    assert status.failure.kind == RunnerFailureKind.TIMEOUT
    assert [call[2][0] for call in executor.calls] == ["sbatch", "squeue", "sacct"]


@pytest.mark.parametrize(
    ("operation", "expected_kind", "expected_state", "expected_retryable"),
    [
        (
            "submit",
            RunnerFailureKind.SUBMISSION_REJECTED,
            RunnerQueueState.FAILED,
            False,
        ),
        (
            "poll",
            RunnerFailureKind.SCHEDULER_UNREACHABLE,
            RunnerQueueState.FAILED,
            True,
        ),
        (
            "collect",
            RunnerFailureKind.COLLECTION_FAILED,
            RunnerQueueState.FAILED,
            True,
        ),
        (
            "cancel",
            RunnerFailureKind.CANCELLATION_FAILED,
            RunnerQueueState.SUBMITTED,
            True,
        ),
    ],
)
def test_ssh_slurm_runner_failure_matrix_is_typed_and_receipted(
    tmp_path: Path,
    operation: str,
    expected_kind: RunnerFailureKind,
    expected_state: RunnerQueueState,
    expected_retryable: bool,
) -> None:
    if operation == "submit":
        responses = [RemoteCommandResult(return_code=2, stderr="sbatch rejected")]
    else:
        responses = [
            RemoteCommandResult(return_code=0, stdout="Submitted batch job 123\n"),
            RemoteCommandResult(return_code=2, stderr=f"{operation} unavailable"),
        ]
    executor = RecordingRemoteExecutor(responses=responses)
    runner = _runner(executor)
    authorization = _authorization()
    submitted = runner.submit(_request(tmp_path, authorization))

    if operation == "submit":
        failure = submitted.failure
        queue_status = submitted.queue_status
        collection_artifacts = None
        cancellation_accepted = None
    else:
        assert submitted.run_handle is not None
        if operation == "poll":
            polled = runner.poll(
                RunnerPollRequest(
                    run_handle=submitted.run_handle,
                    authorization=authorization,
                )
            )
            failure = polled.failure
            queue_status = polled
            collection_artifacts = None
            cancellation_accepted = None
        elif operation == "collect":
            collected = runner.collect_artifacts(
                _collection_request(submitted.run_handle, authorization)
            )
            failure = collected.failure
            queue_status = collected.queue_status
            collection_artifacts = collected.artifact_bundle.artifacts
            cancellation_accepted = None
        else:
            cancelled = runner.cancel(
                RunnerCancelRequest(
                    request_id="ssh-slurm-cancel-failure-001",
                    run_handle=submitted.run_handle,
                    authorization=authorization,
                    reason="fixture failure classification",
                )
            )
            failure = cancelled.failure
            queue_status = cancelled.queue_status
            collection_artifacts = None
            cancellation_accepted = cancelled.cancellation_accepted

    assert failure is not None
    assert failure.kind == expected_kind
    assert failure.retryable is expected_retryable
    assert queue_status.state == expected_state
    assert queue_status.failure == failure
    assert queue_status.authorization_receipt_ref is not None
    receipt = runner.get_authorization_receipt(queue_status.authorization_receipt_ref)
    assert receipt.authorization_status == "approved"
    assert receipt.gate_status == GateStatus.PASS
    if operation == "collect":
        assert collection_artifacts == []
    if operation == "cancel":
        assert cancellation_accepted is False


def test_ssh_slurm_runner_is_exported_from_ops() -> None:
    assert ops.SshSlurmRunner is SshSlurmRunner
    assert ops.SshSlurmTransportProfile is SshSlurmTransportProfile
    assert ops.OpenSshRemoteCommandExecutor is OpenSshRemoteCommandExecutor
