from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from chem_compute_campaign.ssh_slurm_runner_adapter import (
    SshSlurmEngineRunnerAdapter,
)
from chem_compute_core.contracts import (
    ArtifactBundle,
    ArtifactReceipt,
    ArtifactRole,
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
    RunnerLogChunk,
    RunnerLogStreamRequest,
    RunnerPollRequest,
    RunnerQueueState,
    RunnerQueueStatus,
    RunnerSubmitRequest,
    RunnerSubmitResult,
)
from chem_compute_core.runner_dispatcher import RunnerCapabilities


class RecordingRunner:
    profile_id = "cluster.vasp"

    def __init__(self) -> None:
        self.submit_requests: list[RunnerSubmitRequest] = []
        self.poll_requests: list[RunnerPollRequest] = []
        self.cancel_requests: list[RunnerCancelRequest] = []
        self.collection_requests: list[RunnerArtifactCollectionRequest] = []
        self.log_requests: list[RunnerLogStreamRequest] = []
        self.poll_states = [RunnerQueueState.RUNNING, RunnerQueueState.COMPLETED]

    def submit(self, request: RunnerSubmitRequest) -> RunnerSubmitResult:
        self.submit_requests.append(request)
        handle = RunHandle(
            run_id="run.cluster.adapter.001",
            task_id=request.input_bundle.task_id,
            runner_profile_id=request.runner_profile_id,
            external_id="98765",
        )
        return RunnerSubmitResult(
            request_id=request.request_id,
            run_handle=handle,
            queue_status=RunnerQueueStatus(
                run_id=handle.run_id,
                state=RunnerQueueState.SUBMITTED,
            ),
        )

    def poll(self, request: RunnerPollRequest) -> RunnerQueueStatus:
        self.poll_requests.append(request)
        return RunnerQueueStatus(
            run_id=request.run_handle.run_id,
            state=self.poll_states.pop(0),
        )

    def stream_logs(self, request: RunnerLogStreamRequest) -> list[RunnerLogChunk]:
        self.log_requests.append(request)
        return [
            RunnerLogChunk(
                run_id=request.run_handle.run_id,
                stream=request.stream,
                content="remote log",
                end_of_stream=False,
            )
        ]

    def collect_artifacts(
        self,
        request: RunnerArtifactCollectionRequest,
    ) -> RunnerArtifactCollectionResult:
        self.collection_requests.append(request)
        artifact = ArtifactReceipt(
            artifact_id="artifact.remote.real.outcar",
            uri="ssh://cluster/run/OUTCAR",
            sha256="a" * 64,
            byte_size=12,
            media_type="text/plain",
            role=ArtifactRole.RAW_OUTPUT,
            producing_run_id=request.run_handle.run_id,
        )
        return RunnerArtifactCollectionResult(
            request_id=request.request_id,
            artifact_bundle=ArtifactBundle(
                run_id=request.run_handle.run_id,
                artifacts=[artifact],
            ),
            queue_status=RunnerQueueStatus(
                run_id=request.run_handle.run_id,
                state=RunnerQueueState.COMPLETED,
            ),
        )

    def cancel(self, request: RunnerCancelRequest) -> RunnerCancelResult:
        self.cancel_requests.append(request)
        return RunnerCancelResult(
            request_id=request.request_id,
            run_handle=request.run_handle,
            queue_status=RunnerQueueStatus(
                run_id=request.run_handle.run_id,
                state=RunnerQueueState.CANCELLED,
            ),
            cancellation_accepted=True,
        )

    def get_capabilities(self) -> RunnerCapabilities:
        return RunnerCapabilities(
            engine_family="vasp",
            supported_profiles=(self.profile_id,),
            max_concurrent_runs=2,
            current_load=0,
            available_capacity=2,
        )


def _authorization() -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="ticket.adapter.001",
        operator="test.operator",
        purpose="adapter contract test",
        allowed_plugins=["ops.ssh_slurm"],
        allowed_runner_profiles=["cluster.vasp"],
        max_walltime_minutes=10,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["sbatch *"],
        max_nodes=1,
        max_cpus=1,
        authorization_ticket_ref="ticket.adapter.001",
        allowed_actions=["run.submit", "run.observe", "run.logs", "run.collect", "run.cancel"],
        target_environment="cluster:test",
    )


def _payload(tmp_path: Path, authorization: ComputeAuthorization) -> dict[str, object]:
    return {
        "authorization": authorization.model_dump(mode="json"),
        "execution_package": ExecutionPackage(
            execution_package_id="execution-package.adapter.001",
            mission_ref=DomainRef(ref_id="mission.adapter.001", ref_type="mission"),
            task_graph_ref=DomainRef(ref_id="graph.adapter.001", ref_type="task_graph"),
            node_ref=DomainRef(ref_id="node.adapter.001", ref_type="task_node"),
            capability_ref=DomainRef(ref_id="capability.adapter.001", ref_type="capability"),
            engine_or_provider_ref=DomainRef(ref_id="engine.vasp", ref_type="engine"),
            authorization_ticket_ref=DomainRef(
                ref_id=authorization.authorization_id,
                ref_type="authorization_ticket",
            ),
            materialized_input_refs=[
                DomainRef(ref_id="input.adapter.001", ref_type="materialized_input")
            ],
            runner_profile_ref="cluster.vasp",
            command_or_submission_descriptor="sbatch submit.sh",
            expected_artifact_roles=[ArtifactRole.RAW_OUTPUT],
            collect_policy="collect declared outputs",
            failure_policy="classify runner failure",
        ),
        "input_bundle": MaterializedInputBundle(
            task_id="task.adapter.001",
            workdir=tmp_path,
            artifact_refs=["input.adapter.001"],
            command_preview=["sbatch", "submit.sh"],
        ),
        "collection_package": CollectionPackage(
            collection_package_id="collection.adapter.001",
            execution_attempt_ref=DomainRef(ref_id="task.adapter.001", ref_type="run"),
            source_locations=["ssh://cluster/run"],
            artifact_role_plan={"OUTCAR": ArtifactRole.RAW_OUTPUT},
            sensitive_scan_required=True,
            max_transfer_bytes=1024,
            expected_required_files=["OUTCAR"],
            missing_file_policy="block collection",
        ),
    }


def _adapter(runner: RecordingRunner) -> SshSlurmEngineRunnerAdapter:
    return SshSlurmEngineRunnerAdapter(
        ssh_slurm_runner=runner,
        engine_family="vasp",
        supported_profiles=("cluster.vasp",),
        max_concurrent=2,
    )


def test_adapter_requires_resolved_authorization_before_real_submit(tmp_path: Path) -> None:
    runner = RecordingRunner()
    adapter = _adapter(runner)
    payload = _payload(tmp_path, _authorization())
    payload.pop("authorization")

    with pytest.raises(ValueError, match="authority-resolved"):
        adapter.submit_task(
            task_id="task.adapter.001",
            runner_profile_ref="cluster.vasp",
            task_payload=payload,
            authorization_ref=DomainRef(
                ref_id="ticket.adapter.001",
                ref_type="authorization",
            ),
            resource_hints={},
        )

    assert runner.submit_requests == []


def test_adapter_delegates_lifecycle_and_returns_real_artifact_ids(tmp_path: Path) -> None:
    runner = RecordingRunner()
    adapter = _adapter(runner)
    authorization = _authorization()
    run_id = adapter.submit_task(
        task_id="task.adapter.001",
        runner_profile_ref="cluster.vasp",
        task_payload=_payload(tmp_path, authorization),
        authorization_ref=DomainRef(
            ref_id=authorization.authorization_id,
            ref_type="authorization",
        ),
        resource_hints={},
    )

    assert run_id == "run.cluster.adapter.001"
    assert runner.submit_requests[0].authorization.authorization_ticket_ref == (
        authorization.authorization_id
    )
    assert adapter.get_status(run_id).state == RunnerQueueState.RUNNING
    assert adapter.stream_logs(run_id)[0].content == "remote log"
    assert adapter.cancel(run_id).state == RunnerQueueState.CANCELLED
    assert adapter.collect_artifacts(run_id) == ("artifact.remote.real.outcar",)
    assert len(runner.poll_requests) == 2
    assert len(runner.cancel_requests) == 1
    assert len(runner.collection_requests) == 1
    assert runner.collection_requests[0].collection_package.execution_attempt_ref.ref_id == run_id
