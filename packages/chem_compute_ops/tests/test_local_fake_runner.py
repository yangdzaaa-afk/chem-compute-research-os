from datetime import UTC, datetime, timedelta
from hashlib import sha256

from chem_compute_core.authorization import (
    AuthorizationTicketIssueRequest,
    SideEffectLevel,
    build_compute_authorization_from_ticket,
    issue_authorization_ticket_from_decision,
)
from chem_compute_core.contracts import (
    ArtifactRole,
    CanonicalExecutionContext,
    CollectionPackage,
    ComputeAuthorization,
    DomainRef,
    ExecutionPackage,
    MaterializedInputBundle,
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
from chem_compute_ops.local_fake_runner import LocalFakeRunner

import chem_compute_ops as ops


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _authorization(
    *,
    runner_profile: str = "local.fake",
    allowed_commands: list[str] | None = None,
) -> ComputeAuthorization:
    ticket = issue_authorization_ticket_from_decision(
        AuthorizationTicketIssueRequest(
            authorization_ticket_id="ticket.local-fake-001",
            approval_decision_ref="approval.local-fake-001",
            side_effect_level=SideEffectLevel.P4,
            allowed_actions=[
                "run.submit",
                "run.observe",
                "run.logs",
                "run.collect",
                "run.cancel",
            ],
            runner_profile_refs=[runner_profile],
            allowed_commands=allowed_commands or ["fake-run"],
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
    return build_compute_authorization_from_ticket(
        ticket,
        operator="assistant.fixture",
        purpose="Exercise the deterministic local fake runner only.",
    )


def _raw_authorization(*, runner_profile: str = "local.fake") -> ComputeAuthorization:
    return ComputeAuthorization(
        authorization_id="auth.local-fake-001",
        operator="assistant.fixture",
        purpose="Exercise the deterministic local fake runner only.",
        allowed_plugins=["vasp.default"],
        allowed_runner_profiles=[runner_profile],
        max_walltime_minutes=5,
        expires_at=datetime.now(UTC) + timedelta(hours=1),
        allowed_commands=["fake-run"],
    )


def _request(
    tmp_path,
    *,
    authorization: ComputeAuthorization | None = None,
    runner_profile: str = "local.fake",
    command_preview: list[str] | None = None,
    canonical_execution_context: CanonicalExecutionContext | None = None,
) -> RunnerSubmitRequest:
    return RunnerSubmitRequest(
        request_id="fake-runner-submit-001",
        execution_package=ExecutionPackage(
            execution_package_id="execution-package.fake-runner-001",
            mission_ref=_ref("mission-001", "mission"),
            task_graph_ref=_ref("task-graph-001", "task_graph"),
            node_ref=_ref("task-001", "task_node"),
            capability_ref=_ref("capability.runner-port", "capability"),
            engine_or_provider_ref=_ref("engine.vasp.default", "engine"),
            authorization_ticket_ref=_ref("ticket.runner-001", "authorization_ticket"),
            materialized_input_refs=[_ref("artifact.input-001", "artifact")],
            runner_profile_ref=runner_profile,
            command_or_submission_descriptor="fake-run",
            expected_artifact_roles=[ArtifactRole.LOG],
            collect_policy="collect declared log artifacts only",
            failure_policy="classify runner failures without scientific qualification",
        ),
        input_bundle=MaterializedInputBundle(
            task_id="task-001",
            workdir=tmp_path,
            command_preview=command_preview or ["fake-run"],
        ),
        authorization=authorization or _authorization(),
        runner_profile_id=runner_profile,
        canonical_execution_context=canonical_execution_context,
    )


def _collection_request(
    run_handle, authorization: ComputeAuthorization
) -> RunnerArtifactCollectionRequest:
    return RunnerArtifactCollectionRequest(
        request_id="fake-runner-collect-001",
        run_handle=run_handle,
        authorization=authorization,
        collection_package=CollectionPackage(
            collection_package_id="collection.fake-runner-001",
            execution_attempt_ref=_ref(run_handle.run_id, "run"),
            source_locations=["memory://local.fake/stdout"],
            artifact_role_plan={"stdout": ArtifactRole.LOG},
            sensitive_scan_required=True,
            max_transfer_bytes=4096,
            expected_required_files=["stdout"],
            missing_file_policy="block collection",
        ),
    )


def test_local_fake_runner_replays_queue_logs_and_artifacts_without_writes(tmp_path) -> None:
    runner = LocalFakeRunner()
    request = _request(tmp_path)

    assert isinstance(runner, RunnerPort)

    submitted = runner.submit(request)
    assert submitted.run_handle is not None
    assert submitted.queue_status.state == RunnerQueueState.SUBMITTED
    assert submitted.authorization_receipt_ref is not None
    approved_receipt = runner.get_authorization_receipt(submitted.authorization_receipt_ref)
    assert approved_receipt.authorization_status == "approved"
    assert approved_receipt.receipt_kind.value == "approval"
    assert approved_receipt.authorization_ticket_ref == "ticket.local-fake-001"

    statuses = [
        runner.poll(
            RunnerPollRequest(
                run_handle=submitted.run_handle,
                authorization=request.authorization,
            )
        )
        for _ in range(3)
    ]
    assert [status.state for status in statuses] == [
        RunnerQueueState.QUEUED,
        RunnerQueueState.RUNNING,
        RunnerQueueState.COMPLETED,
    ]
    assert all(status.authorization_receipt_ref is not None for status in statuses)

    chunks = runner.stream_logs(
        RunnerLogStreamRequest(
            run_handle=submitted.run_handle,
            authorization=request.authorization,
            stream=RunnerLogStreamKind.STDOUT,
            cursor="1",
        )
    )
    assert chunks[0].content == "queued\nrunning\ncompleted\n"
    assert chunks[0].cursor == "4"
    assert chunks[0].end_of_stream is True
    assert chunks[0].authorization_receipt_ref is not None

    collection = runner.collect_artifacts(
        _collection_request(submitted.run_handle, request.authorization)
    )
    artifact = collection.artifact_bundle.artifacts[0]
    assert collection.authorization_receipt_ref is not None
    assert artifact.role == ArtifactRole.LOG
    assert artifact.sha256 == sha256(b"submitted\nqueued\nrunning\ncompleted\n").hexdigest()
    assert list(tmp_path.iterdir()) == []


def test_local_fake_runner_binds_canonical_execution_context_to_run_handle(tmp_path) -> None:
    context = CanonicalExecutionContext.issue(
        research_decision_package_ref=_ref("rdp.fake-runner", "research_decision_package"),
        task_graph_ref=_ref("task-graph-001", "task_graph"),
        task_ref=_ref("task-001", "calculation_task"),
        submission_request_ref=_ref("fake-runner-submit-001", "submission_request"),
    )
    request = _request(tmp_path, canonical_execution_context=context)
    submitted = LocalFakeRunner().submit(request)

    assert submitted.run_handle is not None
    chain = submitted.run_handle.canonical_execution_chain
    assert chain is not None
    assert chain.research_decision_package_ref == context.research_decision_package_ref
    assert chain.task_graph_ref == context.task_graph_ref
    assert chain.submission_request_ref == context.submission_request_ref
    assert chain.run_ref.ref_id == submitted.run_handle.run_id


def test_local_fake_runner_cancellation_is_terminal_and_memory_only(tmp_path) -> None:
    runner = LocalFakeRunner()
    request = _request(tmp_path)
    submitted = runner.submit(request)
    assert submitted.run_handle is not None

    cancelled = runner.cancel(
        RunnerCancelRequest(
            request_id="fake-runner-cancel-001",
            run_handle=submitted.run_handle,
            authorization=request.authorization,
            reason="fixture cancellation",
        )
    )

    assert cancelled.cancellation_accepted is True
    assert cancelled.queue_status.state == RunnerQueueState.CANCELLED
    assert cancelled.authorization_receipt_ref is not None
    assert (
        runner.poll(
            RunnerPollRequest(
                run_handle=submitted.run_handle,
                authorization=request.authorization,
            )
        ).state
        == RunnerQueueState.CANCELLED
    )
    assert list(tmp_path.iterdir()) == []


def test_local_fake_runner_blocks_non_ticketed_authorization_before_handle(tmp_path) -> None:
    runner = LocalFakeRunner()
    submitted = runner.submit(_request(tmp_path, authorization=_raw_authorization()))

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert "ticket-backed" in submitted.failure.message
    assert submitted.authorization_receipt_ref is not None
    refused_receipt = runner.get_authorization_receipt(submitted.authorization_receipt_ref)
    assert refused_receipt.authorization_status == "refused"
    assert refused_receipt.receipt_kind.value == "refusal"
    assert refused_receipt.denied_reason == "missing_authorization_ticket"
    assert list(tmp_path.iterdir()) == []


def test_local_fake_runner_classifies_naive_expiration_as_refusal(tmp_path) -> None:
    runner = LocalFakeRunner()
    authorization = _authorization().model_copy(update={"expires_at": datetime(2020, 1, 1)})

    submitted = runner.submit(_request(tmp_path, authorization=authorization))

    assert submitted.run_handle is None
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_EXPIRED
    assert submitted.authorization_receipt_ref is not None
    assert (
        runner.get_authorization_receipt(submitted.authorization_receipt_ref).receipt_kind.value
        == "expired"
    )


def test_local_fake_runner_blocks_an_unauthorized_profile_without_a_handle(tmp_path) -> None:
    runner = LocalFakeRunner()
    submitted = runner.submit(
        _request(tmp_path, authorization=_authorization(runner_profile="other"))
    )

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert submitted.authorization_receipt_ref is not None
    refused_receipt = runner.get_authorization_receipt(submitted.authorization_receipt_ref)
    assert refused_receipt.receipt_kind.value == "wrong_scope"
    assert refused_receipt.denied_reason == "runner_profile_not_authorized"
    assert list(tmp_path.iterdir()) == []


def test_local_fake_runner_matches_the_complete_command_allowlist_entry(tmp_path) -> None:
    runner = LocalFakeRunner()
    submitted = runner.submit(
        _request(
            tmp_path,
            authorization=_authorization(allowed_commands=["fake-run", "--safe"]),
            command_preview=["--safe", "fake-run"],
        )
    )

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.AUTHORIZATION_DENIED
    assert list(tmp_path.iterdir()) == []


def test_local_fake_runner_rejects_a_request_for_another_profile(tmp_path) -> None:
    runner = LocalFakeRunner()
    submitted = runner.submit(
        _request(
            tmp_path,
            authorization=_authorization(),
            runner_profile="other.fake",
        )
    )

    assert submitted.run_handle is None
    assert submitted.queue_status.state == RunnerQueueState.BLOCKED
    assert submitted.failure is not None
    assert submitted.failure.kind == RunnerFailureKind.SUBMISSION_REJECTED
    assert list(tmp_path.iterdir()) == []


def test_local_fake_runner_is_exported_from_ops() -> None:
    assert ops.LocalFakeRunner is LocalFakeRunner
