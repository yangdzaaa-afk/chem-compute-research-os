"""A trusted materializer freezes runnable context for an unchanged queued source."""

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from threading import Barrier

import pytest
from chem_compute_core.runner_dispatcher import (
    RunnerDispatchMaterialization,
    RunnerSubmissionRejectedError,
    runner_dispatch_request_sha256,
)
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore

from chem_compute_core import DomainRef, RunnerDispatchRequest

from .test_dispatch_acceptance_reconciliation import (
    InterruptedAcceptanceStore,
    _dispatcher,
    _edit_store,
    _saved,
)
from .test_dispatch_claim_recovery import _ticket
from .test_runner_adapter_restart import _durable
from .test_ssh_slurm_runner_adapter import RecordingRunner, _authorization, _payload


def _request(auth):
    return RunnerDispatchRequest(
        task_id="task.adapter.001",
        campaign_id="campaign",
        engine_family="vasp",
        runner_profile_ref="cluster.vasp",
        task_payload={"task_kind": "prepared_candidate_state", "fixed_input_ref": "input.fixed"},
        authorization_ref=DomainRef(ref_type="authorization", ref_id=auth.authorization_id),
        decision_package_ref=DomainRef(ref_type="operation_request", ref_id="test.operation"),
        resource_hints={"max_cpus": 1, "max_walltime_minutes": 5},
        dispatch_claim_id="original.claim",
        queue_task_spec_sha256="1" * 64,
    )


class Materializer:
    def __init__(self, tmp_path, runner, auth):
        self.tmp_path, self.runner, self.auth = tmp_path, runner, auth
        self.calls = []

    def materialize_dispatch(self, request):
        self.calls.append(request.model_copy(deep=True))
        plain = _durable(self.tmp_path / "preflight", self.runner, self.auth)
        submit, collection = plain._submission_context(
            task_id=request.task_id,
            runner_profile_ref=request.runner_profile_ref,
            task_payload=_payload(self.tmp_path, self.auth),
            authorization_ref=request.authorization_ref,
        )
        return RunnerDispatchMaterialization(
            dispatch_request_sha256=runner_dispatch_request_sha256(request),
            submit_request=submit,
            collection_package=collection,
        )


def _case(tmp_path, *, materializer=None):
    auth = _authorization()
    runner = RecordingRunner()
    source = _request(auth)
    provider = materializer or Materializer(tmp_path, runner, auth)
    adapter = _durable(tmp_path, runner, auth, dispatch_materializer=provider)
    return source, runner, auth, provider, adapter


def test_immutable_queue_source_materializes_and_restarts_without_callback(tmp_path):
    from chem_compute_core.runner_dispatcher import (
        RunnerDispatchMaterialization,
        runner_dispatch_request_sha256,
    )

    auth = _authorization()
    calls = []
    source = _request(auth)
    runner = RecordingRunner()
    plain = _durable(tmp_path / "preflight", runner, auth)

    class Materializer:
        def materialize_dispatch(self, request):
            calls.append(request.model_copy(deep=True))
            submit, collection = plain._submission_context(
                task_id=request.task_id,
                runner_profile_ref=request.runner_profile_ref,
                task_payload=_payload(tmp_path, auth),
                authorization_ref=request.authorization_ref,
            )
            return RunnerDispatchMaterialization(
                dispatch_request_sha256=runner_dispatch_request_sha256(request),
                submit_request=submit,
                collection_package=collection,
            )

    adapter = _durable(tmp_path, runner, auth, dispatch_materializer=Materializer())
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_id, runner_profile_refs=["cluster.vasp"]
    )
    dispatcher = _dispatcher(tmp_path, adapter, ticket)
    receipt = dispatcher.dispatch_task(source)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert calls == [source]
    assert source.task_payload == _request(auth).task_payload
    restored = _durable(tmp_path, runner, auth)
    replay = source.model_copy(update={"requested_at": datetime.now(UTC)})
    assert restored.recover_accepted_submission(replay).run_id == receipt.run_id
    assert restored.submit_dispatch(replay) == receipt.run_id
    assert len(calls) == len(runner.submit_requests) == 1


@pytest.mark.parametrize(
    "fault",
    [
        "dict",
        "digest",
        "task",
        "request_id",
        "profile",
        "authorization",
        "execution_auth",
        "collection",
    ],
)
def test_invalid_materialization_is_rejected_before_any_intent_or_submit(tmp_path, fault):
    source, runner, _, provider, adapter = _case(tmp_path)
    original = provider.materialize_dispatch

    def invalid(request):
        value = original(request)
        if fault == "dict":
            return value.model_dump()
        if fault == "digest":
            return value.model_copy(update={"dispatch_request_sha256": "0" * 64})
        submit = value.submit_request
        if fault == "task":
            submit.input_bundle.task_id = "other"
        if fault == "request_id":
            submit.request_id = "other"
        if fault == "profile":
            submit.runner_profile_id = "other"
        if fault == "authorization":
            submit.authorization.authorization_id = "other"
        if fault == "execution_auth":
            submit.execution_package.authorization_ticket_ref = DomainRef(
                ref_type="authorization", ref_id="other"
            )
        if fault == "collection":
            value.collection_package.execution_attempt_ref = DomainRef(
                ref_type="run", ref_id="other"
            )
        return value

    provider.materialize_dispatch = invalid
    with pytest.raises(RunnerSubmissionRejectedError):
        adapter.submit_dispatch(source)
    assert not runner.submit_requests
    assert _saved(tmp_path, adapter=True) is None


def test_callback_cannot_mutate_original_dispatch_or_retained_materialization(tmp_path):
    source, runner, auth, provider, adapter = _case(tmp_path)
    original = provider.materialize_dispatch
    retained = []

    def resolve(request):
        value = original(request)
        retained.append(value)
        request.task_payload["injected"] = True
        return value

    provider.materialize_dispatch = resolve
    run_id = adapter.submit_dispatch(source)
    assert "injected" not in source.task_payload
    retained[0].submit_request.input_bundle.artifact_refs.append("injected")
    retained[0].collection_package.expected_required_files.append("injected")
    saved = _saved(tmp_path, adapter=True)
    entry = saved.payload["entries"][source.task_id]
    assert entry["dispatch_request"] == source.model_dump(mode="json")
    assert entry["materialized_dispatch_sha256"] == runner_dispatch_request_sha256(source)
    assert "injected" not in entry["request"]["input_bundle"]["artifact_refs"]
    assert "injected" not in entry["collection_package"]["expected_required_files"]
    assert _durable(tmp_path, runner, auth).recover_accepted_submission(source).run_id == run_id


@pytest.mark.parametrize("accepted", [False, True])
def test_submitted_or_uncertain_dispatch_never_rematerializes(tmp_path, accepted):
    source, runner, auth, provider, adapter = _case(tmp_path)
    original_submit = runner.submit

    def submit(request):
        pending = _saved(tmp_path, adapter=True).payload["entries"][source.task_id]
        assert pending["result"] is None
        assert pending["dispatch_request"] == source.model_dump(mode="json")
        assert pending["request"] == request.model_dump(mode="json")
        assert pending["materialized_dispatch_sha256"] == runner_dispatch_request_sha256(source)
        if not accepted:
            raise OSError("Synthetic uncertain submission")
        return original_submit(request)

    runner.submit = submit
    if accepted:
        adapter.submit_dispatch(source)
    else:
        with pytest.raises(OSError):
            adapter.submit_dispatch(source)

    def forbidden(*args):
        pytest.fail("No rematerialization or submission from original saved context")

    provider.materialize_dispatch = runner.submit = forbidden
    for current in (adapter, _durable(tmp_path, runner, auth, dispatch_materializer=provider)):
        if accepted:
            assert current.submit_dispatch(source) == "run.cluster.adapter.001"
        else:
            with pytest.raises(RuntimeError, match="pending"):
                current.submit_dispatch(source)
        assert (current.recover_accepted_submission(source) is not None) == accepted


@pytest.mark.parametrize(
    "field",
    [
        "campaign_id",
        "task_payload",
        "resource_hints",
        "evidence_refs",
        "dispatch_claim_id",
        "queue_task_spec_sha256",
    ],
)
def test_replay_and_lookup_reject_another_source_without_callback(tmp_path, field):
    source, runner, auth, provider, adapter = _case(tmp_path)
    adapter.submit_dispatch(source)
    changed = source.model_copy(
        update={
            field: {"other": True}
            if field in {"task_payload", "resource_hints"}
            else ("other",)
            if field == "evidence_refs"
            else "0" * 64
            if field == "queue_task_spec_sha256"
            else "other"
        }
    )
    for current in (adapter, _durable(tmp_path, runner, auth, dispatch_materializer=provider)):
        with pytest.raises(ValueError):
            current.submit_dispatch(changed)
        with pytest.raises(ValueError):
            current.recover_accepted_submission(changed)
    assert len(provider.calls) == len(runner.submit_requests) == 1


@pytest.mark.parametrize("fault", ["digest", "missing_dispatch", "collection", "legacy_marker"])
def test_damaged_materialization_context_cannot_recover(tmp_path, fault):
    source, runner, auth, _, adapter = _case(tmp_path)
    adapter.submit_dispatch(source)

    def mutate(payload):
        entry = payload["entries"][source.task_id]
        if fault == "digest":
            entry["materialized_dispatch_sha256"] = "0" * 64
        elif fault == "missing_dispatch":
            entry["dispatch_request"] = None
        elif fault == "collection":
            entry["collection_package"]["execution_attempt_ref"]["ref_id"] = "other"
        else:
            entry.pop("materialized_dispatch_sha256")

    _edit_store(tmp_path, mutate, adapter=True)
    with pytest.raises(ValueError):
        _durable(tmp_path, runner, auth).recover_accepted_submission(source)
    assert len(runner.submit_requests) == 1


def test_materializer_requires_explicit_durable_configuration(tmp_path):
    from chem_compute_campaign.ssh_slurm_runner_adapter import SshSlurmEngineRunnerAdapter

    with pytest.raises(ValueError, match="durable adapter"):
        SshSlurmEngineRunnerAdapter(
            ssh_slurm_runner=RecordingRunner(),
            engine_family="vasp",
            supported_profiles=("cluster.vasp",),
            dispatch_materializer=object(),
        )


def test_materialized_acceptance_repairs_dispatch_without_materializer(tmp_path):
    source, runner, auth, provider, adapter = _case(tmp_path)
    ticket = _ticket(
        authorization_ticket_id=auth.authorization_id, runner_profile_refs=["cluster.vasp"]
    )
    base = SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3")
    interrupted = _dispatcher(tmp_path, adapter, ticket, store=InterruptedAcceptanceStore(base))
    assert interrupted.dispatch_task(source).failure_kind == "submission_uncertain"
    restored = _dispatcher(tmp_path, _durable(tmp_path, runner, auth), ticket)
    assert restored.recover_dispatch(source) is None
    receipt = restored.reconcile_dispatch(source)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert receipt.runner_metadata["acceptance_observation"] == "historical"
    assert restored.recover_dispatch(source) == receipt
    assert len(provider.calls) == len(runner.submit_requests) == 1


def test_two_materializers_compete_for_one_original_submission(tmp_path):
    source, runner, auth, provider, first = _case(tmp_path)
    barrier = Barrier(2)
    original = provider.materialize_dispatch

    def resolve(request):
        result = original(request)
        barrier.wait(timeout=10)
        return result

    provider.materialize_dispatch = resolve
    second = _durable(tmp_path, runner, auth, dispatch_materializer=provider)

    def submit(adapter):
        try:
            return adapter.submit_dispatch(source)
        except RuntimeError:
            return "pending"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(submit, [first, second]))
    assert "run.cluster.adapter.001" in outcomes
    assert set(outcomes) <= {"pending", "run.cluster.adapter.001"}
    assert len(runner.submit_requests) == 1


def test_existing_embedded_context_cannot_be_replaced_by_a_new_materializer(tmp_path):
    auth = _authorization()
    source = _request(auth).model_copy(update={"task_payload": _payload(tmp_path, auth)})
    runner = RecordingRunner()
    _durable(tmp_path, runner, auth).submit_dispatch(source)
    provider = Materializer(tmp_path, runner, auth)
    with pytest.raises(ValueError, match="does not belong"):
        _durable(tmp_path, runner, auth, dispatch_materializer=provider).submit_dispatch(source)
    assert not provider.calls
    assert len(runner.submit_requests) == 1


def test_new_source_process_restores_materialized_context_without_resolution(tmp_path):
    source, _runner, auth, _, adapter = _case(tmp_path)
    adapter.submit_dispatch(source)
    before = _saved(tmp_path, adapter=True)
    (tmp_path / "source.json").write_text(source.model_dump_json())
    (tmp_path / "auth.json").write_text(auth.model_dump_json())
    child = tmp_path / "restore.py"
    child.write_text("""import json,sys,subprocess
from pathlib import Path
from chem_compute_core import RunnerDispatchRequest
from chem_compute_core.contracts import ComputeAuthorization
from chem_compute_campaign.ssh_slurm_runner_adapter import create_ssh_slurm_engine_runner
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
root=Path(sys.argv[1])
source=RunnerDispatchRequest.model_validate_json((root/'source.json').read_text())
auth=ComputeAuthorization.model_validate_json((root/'auth.json').read_text())
def forbidden(*args,**kwargs): raise AssertionError('No submit, materialize, authority lookup or real process')
class ForbiddenMaterializer:
    materialize_dispatch=staticmethod(forbidden)
class Fake:
    submit=staticmethod(forbidden)
runner=Fake()
subprocess.run=subprocess.Popen=forbidden
adapter=create_ssh_slurm_engine_runner(ssh_slurm_runner=runner,engine_family="vasp",supported_profiles=("cluster.vasp",),state_store=SqliteDurableStateStore(database_path=root/"adapter.sqlite3"),state_namespace="test.adapter",lifecycle_authorization_resolver=forbidden,dispatch_materializer=ForbiddenMaterializer())
receipt=adapter.recover_accepted_submission(source)
assert adapter.submit_dispatch(source)==receipt.run_id
print(json.dumps({'run_id':receipt.run_id,'historical':receipt.runner_metadata['acceptance_observation']}))
""")
    result = subprocess.run(
        [sys.executable, str(child), str(tmp_path)],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert json.loads(result.stdout)["historical"] == "historical"
    assert _saved(tmp_path, adapter=True) == before
