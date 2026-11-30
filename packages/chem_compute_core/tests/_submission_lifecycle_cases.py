"""Project original typed submission identities into durable execution history."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_core.execution_lifecycle import (
    ExecutionActionKind,
    ExecutionAttemptRecord,
    ExecutionLifecycleStage,
)
from chem_compute_core.execution_mode import execution_mode_scope
from chem_compute_ops.ssh_slurm_runner import RemoteCommandResult, SshSlurmRunner
from packages.chem_compute_ops.tests.test_ssh_slurm_runner import (
    RecordingRemoteExecutor,
    _transport_profile,
)
from packages.chem_compute_vasp.tests._submission_service_helpers import (
    _EvidenceWriter,
    _request,
    _resolved,
    _service,
    _Staging,
)
from test_canonical_parser_mcp import _persist_case

from chem_compute_core import DomainRef
from chem_compute_ops import SqliteDurableStateStore


@pytest.fixture
def submission_case(monkeypatch, tmp_path):
    seed = _persist_case(tmp_path / "authority", "vasp", canonical_identity=False)
    fields = (
        "attempt_number",
        "task_graph_ref",
        "task_node_ref",
        "task_ref",
        "decision_package_ref",
        "authority_snapshot_ref",
        "authority_snapshot_sha256",
        "authorization_ref",
        "input_refs",
        "input_sha256",
    )
    attempt = ExecutionAttemptRecord.issue(
        **{name: getattr(seed.attempt, name) for name in fields},
        attempt_ref=DomainRef(ref_id="attempt.typed-submission", ref_type="execution_attempt"),
        idempotency_key="attempt.typed-submission",
        action_id="fixture:prepare-typed-submission",
        action_kind=ExecutionActionKind.PREPARE,
        action_name="fixture:prepare-typed-submission",
        stage=ExecutionLifecycleStage.PREPARED,
    )
    seed.authority.write_execution_attempt(attempt, expected_revision=0)
    assert attempt.run_ref is None
    assert attempt.canonical_execution_context is None
    assert attempt.canonical_execution_chain is None
    server = load_chem_mcp_server()
    prior_decision = server.configured_decision_authority_resolver()
    prior_task = server.configured_task_authority_resolver()
    monkeypatch.setattr(
        __import__("mcp_authority_runtime"), "_PERSISTENT_AUTHORITY_STATUS",
        dict(load_mcp_module('mcp_authority_runtime')._PERSISTENT_AUTHORITY_STATUS),
    )
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORITY_DB", str(seed.database))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(seed.directory))
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(seed.directory))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    server.configure_decision_authority_resolver(None)
    server.configure_task_authority_resolver(None)
    load_mcp_module('mcp_authority_runtime')._configure_persistent_authority_from_environment()

    source = tmp_path / "materialized-input"
    source.mkdir()
    resolved = _resolved(source)
    resolved = resolved.model_copy(
        update={
            "authorization": resolved.authorization.model_copy(
                update={
                    "allowed_plugins": ["vasp.default", "ops.ssh_slurm"],
                    "target_environment": "cluster:cluster.fixture",
                    "expires_at": datetime.now(UTC) + timedelta(hours=1),
                }
            ),
            "input_bundle": resolved.input_bundle.model_copy(
                update={"command_preview": ["sbatch", "submit.sh"]}
            ),
        }
    )
    profile = _transport_profile(
        profile_id="runner.vasp.fixture",
        ssh_target="cluster.fixture",
        remote_root="/remote/vasp",
    )
    executor = RecordingRemoteExecutor(
        [RemoteCommandResult(0, "Submitted batch job 123\n")], profile
    )
    store = SqliteDurableStateStore(database_path=seed.database)
    runner = SshSlurmRunner(
        transport_profile=profile,
        executor=executor,
        state_store=store,
        state_namespace="typed_submission",
    )
    order = []
    service = _service(
        source,
        staging=_Staging(order),
        runner=runner,
        evidence_writer=_EvidenceWriter(order),
        state_store=store,
        resolved=resolved,
    )
    # Keep one source-backed domain module so reloads do not erase the injected port.
    load_server_module = server.load_server_module
    vasp = load_server_module("vasp")
    monkeypatch.setattr(
        load_mcp_module('mcp_loader'),
        "load_server_module",
        lambda name: vasp if name == "vasp" else load_server_module(name),
    )
    vasp.configure_vasp_submission_service(service)
    delegated_results = []
    delegate = load_mcp_module("mcp_lifecycle_submit").lifecycle_delegate_tool

    def record_delegation(**kwargs):
        result = delegate(**kwargs)
        delegated_results.append(result)
        return result

    monkeypatch.setattr(load_mcp_module("mcp_lifecycle_submit"), "lifecycle_delegate_tool", record_delegation)
    case = SimpleNamespace(
        server=server,
        authority=seed.authority,
        database=seed.database,
        context=seed.context,
        attempt=attempt,
        binding=seed.binding | {"attempt_ref": attempt.attempt_ref.model_dump(mode="json")},
        request=_request(source),
        executor=executor,
        runner=runner,
        service=service,
        vasp=vasp,
        delegated_results=delegated_results,
    )
    try:
        yield case
    finally:
        vasp.configure_vasp_submission_service(None)
        server.configure_decision_authority_resolver(prior_decision)
        server.configure_task_authority_resolver(prior_task)


def _invoke(case, *, binding=None):
    return case.server.invoke_mcp_tool(
        server="compute",
        requested_tool="chem_compute_real_run_submit",
        tools={item.name: item for item in case.server.compute_router_tools()},
        arguments={
            "engine": "vasp",
            "execute": True,
            "submit_arguments": case.request.model_dump(mode="json"),
            "decision_context": case.context,
        },
        execution_mode="controlled",
        execution_binding=(case.binding if binding is None else binding)
        | {"action_kind": "submit"},
    )


def _handler_submit(case):
    with execution_mode_scope("assist"):
        return case.server.chem_compute_real_run_submit(
            {
                "engine": "vasp",
                "execute": True,
                "submit_arguments": case.request.model_dump(mode="json"),
            }
        )


def _lifecycle_state(case, *, binding=None):
    current = case.authority.read_execution_attempt(case.attempt.attempt_ref.ref_id)
    fields = (
        "attempt_ref",
        "attempt_number",
        "task_graph_ref",
        "task_node_ref",
        "task_ref",
        "decision_package_ref",
        "authority_snapshot_ref",
        "authority_snapshot_sha256",
        "authorization_ref",
        "input_refs",
        "input_sha256",
        "idempotency_key",
    )
    return {
        "current": current,
        "base": {name: getattr(current, name) for name in fields}
        | {"action_id": "typed-submission:submit"},
        "binding": case.binding if binding is None else binding,
        "history_revision": len(
            case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
        ),
        "action_kind": ExecutionActionKind.SUBMIT,
        "canonical_tool": "chem_compute_real_run_submit",
        "task_authority": case.authority,
    }


def _assert_rejected_without_history_write(case, payload, *, binding=None):
    before = case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id)
    with pytest.raises(ValueError):
        load_mcp_module('mcp_lifecycle_binding')._record_execution_lifecycle(
            _lifecycle_state(case, binding=binding), payload=payload
        )
    assert case.authority.read_execution_attempt_history(case.attempt.attempt_ref.ref_id) == before
    assert len(case.executor.calls) == 1
