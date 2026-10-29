"""Original tool states use independent current authority through the real adapters.

Only synthetic tickets, pinned fixture files, external SQLite and a fake runner.
"""

import copy
import json
import os
import subprocess
import sys
from datetime import UTC, datetime, timedelta

import pytest
from chem_compute_core.authorization import (
    AuthorizationTicketModel,
    build_compute_authorization_from_ticket,
)
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_core.queue_operation_authority import QueueTaskAuthorizationBinding
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from packages.chem_compute_campaign.tests.test_runner_adapter_restart import _durable
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_candidate_predictions_mcp import _call
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_published_vasp_state_materializer import BoundRecordingRunner, configuration

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import InMemoryRunnerDispatcher, RunnerQueueState, SqliteQueueConsumer


@pytest.fixture
def bound_case(tmp_path, queued_publication):
    request = copy.deepcopy(queued_publication)
    prep = request["admission_request"]["plan_request"]["preparation_request"]
    mode = prep["snapshot"]["request"]["training_preview"]["execution_mode"]
    database = prep["queue_database_path"]
    original = SqliteQueueConsumer(database_path=database)
    spec = original.get_task(request["task_id"]).spec
    request.update(task_id=spec.task_id, task_spec_sha256=sha(spec.model_dump(mode="json")))
    published = _call(tmp_path, "ml_train_publish_vasp_state", request, mode)
    assert published["result_status"] == "ok", json.dumps(published, ensure_ascii=False)
    ticket = AuthorizationTicketModel(
        authorization_ticket_id="synthetic.current.execution",
        approval_decision_ref="synthetic.current.project-scope",
        side_effect_level="P2",
        allowed_actions=[
            "queue.dispatch",
            "runner.dispatch",
            "run.submit",
            "run.observe",
            "run.collect",
        ],
        runner_profile_refs=[spec.runner_profile_ref],
        allowed_commands=["sbatch *"],
        resource_limits={**spec.resource_hints, "plugins": ["vasp.default", "ops.ssh_slurm"]},
        target_environment="cluster:synthetic.invalid",
        stop_conditions=["stop at synthetic fixture failure"],
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
    )
    bound = QueueTaskAuthorizationBinding(task_specs=(spec,), ticket=ticket)
    auth = build_compute_authorization_from_ticket(ticket, operator="synthetic", purpose="fixture")
    config = configuration(tmp_path, request, mode, spec.task_id, auth)
    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    current = {"binding": bound}
    calls = []

    def resolve(ref):
        calls.append(ref.model_copy(deep=True))
        return current["binding"]

    queue = SqliteQueueConsumer(
        database_path=database,
        skip_authorization=False,
        authorization_ticket_resolver=resolve,
        target_environment=ticket.target_environment,
    )
    runner = BoundRecordingRunner()
    provider = PublishedVaspStateMaterializer(
        configurations={spec.task_id: config}, authorization_resolver=resolve
    )
    adapter = _durable(
        tmp_path,
        runner,
        auth,
        supported_profiles=(spec.runner_profile_ref,),
        dispatch_materializer=provider,
    )
    store = SqliteDurableStateStore(database_path=tmp_path / "bound-dispatch.sqlite3")

    def dispatcher(active_adapter):
        result = InMemoryRunnerDispatcher(
            skip_authorization=False,
            authorization_ticket_resolver=resolve,
            target_environment=ticket.target_environment,
            state_store=store,
            state_namespace="synthetic.bound.fixed.state",
        )
        result.register_runner("vasp", active_adapter)
        return result

    return dict(
        request=request,
        spec=spec,
        bound=bound,
        auth=auth,
        config=config,
        mode=mode,
        queue=queue,
        runner=runner,
        provider=provider,
        adapter=adapter,
        dispatcher=dispatcher,
        current=current,
        calls=calls,
    )


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_current_distinct_authority_dispatches_fixed_source_and_restores_collection(
    tmp_path, bound_case
):
    c = bound_case
    spec = c["spec"]
    original = spec.model_dump(mode="json")
    assert c["bound"].ticket.authorization_ticket_id != spec.authorization_ref.ref_id
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    (receipt,) = orchestrator.dispatch_ready_tasks(campaign_id=spec.campaign_id, limit=1)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert (
        c["runner"].submit_requests[0].authorization.authorization_id
        == "synthetic.current.execution"
    )
    assert (
        c["runner"].submit_requests[0].execution_package.authorization_ticket_ref.ref_id
        == "synthetic.current.execution"
    )
    assert c["queue"].get_task(spec.task_id).spec.model_dump(mode="json") == original
    restored = _durable(
        tmp_path, c["runner"], c["auth"], supported_profiles=(spec.runner_profile_ref,)
    )
    # Restart restores the exact saved binding without invoking the materializer.
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](restored)
    )
    c["runner"].poll_states = [RunnerQueueState.COMPLETED, RunnerQueueState.COMPLETED]
    node = CampaignDagNodeSpec(
        node_id=spec.node_id,
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="compute_task",
        task_ref_id=spec.task_id,
        task_ref_type="local_test_task",
    )
    (report,) = orchestrator.reconcile_active_tasks(
        campaign_id=spec.campaign_id, graph_id=spec.graph_id, nodes=(node,)
    )
    assert report.disposition == "reconciled_completed"
    assert len(c["runner"].submit_requests) == len(c["runner"].collection_requests) == 1
    assert len(c["queue"].get_task(spec.task_id).produced_evidence_refs) == 7
    assert c["queue"].get_task(spec.task_id).spec.model_dump(mode="json") == original
    assert spec.authorization_ref in c["calls"]
    assert all(ref.ref_id != "synthetic.current.execution" for ref in c["calls"])


@pytest.mark.parametrize(
    "fault", ["unbound", "enqueue_only", "expired", "budget", "scope", "source"]
)
def test_current_binding_refusal_prevents_original_fixed_state_submission(
    tmp_path, bound_case, fault
):
    c = bound_case
    bound = c["bound"]
    if fault == "unbound":
        c["current"]["binding"] = bound.ticket
    elif fault == "source":
        c["current"]["binding"] = bound.model_copy(
            update={
                "task_specs": (c["spec"].model_copy(update={"task_payload": {"changed": True}}),)
            }
        )
    else:
        changes = {
            "enqueue_only": {"allowed_actions": ["queue.enqueue"]},
            "expired": {"expires_at": datetime(2020, 1, 1, tzinfo=UTC)},
            "budget": {"resource_limits": {"max_cpus": 0}},
            "scope": {"target_environment": "other"},
        }
        c["current"]["binding"] = bound.model_copy(
            update={"ticket": bound.ticket.model_copy(update=changes[fault])}
        )
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    assert orchestrator.dispatch_ready_tasks(campaign_id=c["spec"].campaign_id, limit=1) == ()
    assert not c["runner"].submit_requests
    assert not c["queue"].get_task(c["spec"].task_id).dispatch_claim_id


def test_persisted_bound_authority_cannot_be_removed_or_retargeted_on_restart(tmp_path, bound_case):
    c = bound_case
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    orchestrator.dispatch_ready_tasks(campaign_id=c["spec"].campaign_id, limit=1)
    store = c["adapter"]._journal.store
    key = c["adapter"]._journal.key
    record = store.read(key)
    payload = copy.deepcopy(record.payload)
    entry = payload["entries"][c["spec"].task_id]
    assert (
        entry["authorization_binding"]["ticket"]["authorization_ticket_id"]
        == "synthetic.current.execution"
    )
    from chem_compute_campaign._runner_adapter_state import AdapterSnapshot

    for fault in ("remove", "source", "ticket"):
        changed = copy.deepcopy(payload)
        entry = changed["entries"][c["spec"].task_id]
        if fault == "remove":
            entry["authorization_binding"] = None
        elif fault == "source":
            entry["authorization_binding"]["task_specs"][0]["task_payload"] = {"other": True}
        else:
            entry["authorization_binding"]["ticket"]["authorization_ticket_id"] = "other"
        with pytest.raises(ValueError):
            AdapterSnapshot.model_validate(changed)
    assert len(c["runner"].submit_requests) == 1


@pytest.mark.parametrize(
    "fault", ["submit_action", "commands", "plugins", "stop", "binding", "source"]
)
def test_materializer_independently_rejects_incomplete_current_compute_authority(
    tmp_path, bound_case, fault
):
    from chem_compute_campaign.campaign_queue_orchestrator import _claimed_dispatch_request
    from chem_compute_core.runner_dispatcher import RunnerSubmissionRejectedError

    c = bound_case
    claimed = c["queue"].claim_ready_task(
        task_id=c["spec"].task_id, claim_id="synthetic.bound.claim"
    )
    request = _claimed_dispatch_request(claimed, claimed.dispatch_claim_id)
    bound = c["bound"]
    if fault == "binding":
        c["current"]["binding"] = bound.ticket  # A ticket alone cannot replace an explicit binding.
    elif fault == "source":
        c["current"]["binding"] = bound.model_copy(
            update={"task_specs": (c["spec"].model_copy(update={"graph_id": "other"}),)}
        )
    else:
        changes = {
            "submit_action": {"allowed_actions": ["queue.dispatch", "runner.dispatch"]},
            "commands": {"allowed_commands": ["other *"]},
            "plugins": {
                "resource_limits": {**bound.ticket.resource_limits, "plugins": ["ops.ssh_slurm"]}
            },
            "stop": {"stop_conditions": []},
        }
        c["current"]["binding"] = bound.model_copy(
            update={"ticket": bound.ticket.model_copy(update=changes[fault])}
        )
    with pytest.raises(RunnerSubmissionRejectedError):
        c["provider"].materialize_dispatch(request)
    assert not c["runner"].submit_requests
    assert c["queue"].get_task(c["spec"].task_id).dispatch_claim_id == claimed.dispatch_claim_id


def test_unknown_bound_submission_keeps_original_claim_and_never_retries(tmp_path, bound_case):
    c = bound_case

    def uncertain(request):
        c["runner"].submit_requests.append(request)
        raise OSError("synthetic lost confirmation")

    c["runner"].submit = uncertain
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    orchestrator.dispatch_ready_tasks(campaign_id=c["spec"].campaign_id, limit=1)
    claimed = c["queue"].get_task(c["spec"].task_id)
    assert claimed.dispatch_claim_id
    restored = _durable(
        tmp_path, c["runner"], c["auth"], supported_profiles=(c["spec"].runner_profile_ref,)
    )
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](restored)
    )
    (failure,) = orchestrator.dispatch_ready_tasks(campaign_id=c["spec"].campaign_id, limit=1)
    assert "already claimed" in failure.failure_message
    assert c["queue"].get_task(c["spec"].task_id) == claimed
    assert len(c["runner"].submit_requests) == 1


def test_accepted_binding_recovery_requires_current_authority_and_does_not_resubmit(
    tmp_path, bound_case
):
    c = bound_case
    spec = c["spec"]
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    original = c["queue"].mark_dispatched

    def interrupt(**kwargs):
        raise OSError("synthetic interruption before queue binding")

    c["queue"].mark_dispatched = interrupt
    with pytest.raises(OSError):
        orchestrator.dispatch_ready_tasks(campaign_id=spec.campaign_id, limit=1)
    c["queue"].mark_dispatched = original
    claimed = c["queue"].get_task(spec.task_id)
    restored = _durable(
        tmp_path, c["runner"], c["auth"], supported_profiles=(spec.runner_profile_ref,)
    )
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](restored)
    )
    node = CampaignDagNodeSpec(
        node_id=spec.node_id,
        engine_family="vasp",
        owner_package="chem_compute_vasp",
        node_type="compute_task",
        task_ref_id=spec.task_id,
        task_ref_type="local_test_task",
    )
    c["current"]["binding"] = c["bound"].model_copy(
        update={"ticket": c["bound"].ticket.model_copy(update={"allowed_actions": []})}
    )
    (denied,) = orchestrator.reconcile_active_tasks(
        campaign_id=spec.campaign_id, graph_id=spec.graph_id, nodes=(node,)
    )
    assert denied.disposition == "needs_attention"
    assert c["queue"].get_task(spec.task_id) == claimed
    assert not c["runner"].collection_requests
    c["current"]["binding"] = c["bound"]
    c["runner"].poll_states = [RunnerQueueState.COMPLETED, RunnerQueueState.COMPLETED]
    (completed,) = orchestrator.reconcile_active_tasks(
        campaign_id=spec.campaign_id, graph_id=spec.graph_id, nodes=(node,)
    )
    assert completed.disposition == "reconciled_completed"
    assert len(c["runner"].submit_requests) == 1
    assert len(c["queue"].get_task(spec.task_id).produced_evidence_refs) == 7


def test_new_source_process_reads_bound_history_without_runtime_or_authority_calls(
    tmp_path, bound_case
):
    c = bound_case
    orchestrator = CampaignQueueOrchestrator(
        queue_consumer=c["queue"], runner_dispatcher=c["dispatcher"](c["adapter"])
    )
    orchestrator.dispatch_ready_tasks(campaign_id=c["spec"].campaign_id, limit=1)
    raw = c["adapter"]._journal.store.read(c["adapter"]._journal.key)
    path = tmp_path / "saved-bound-snapshot.json"
    path.write_text(json.dumps(raw.payload), encoding="utf-8")
    child = tmp_path / "read-bound-history.py"
    child.write_text(
        "import sys\nfrom pathlib import Path\n"
        "from chem_compute_campaign._runner_adapter_state import AdapterSnapshot\n"
        "snapshot = AdapterSnapshot.model_validate_json(Path(sys.argv[1]).read_text())\n"
        "entry = next(iter(snapshot.entries.values()))\n"
        "assert entry.authorization_binding is not None\n"
        "assert entry.authorization_binding.ticket.authorization_ticket_id == entry.request.authorization.authorization_id\n"
        "assert entry.dispatch_request.authorization_ref.ref_id != entry.request.authorization.authorization_id\n"
        "assert entry.result.run_handle.run_id == 'run.cluster.adapter.001'\n"
        "print('bound history restored; no runtime or authority callback')\n",
        encoding="utf-8",
    )
    result = subprocess.run(
        [sys.executable, str(child), str(path)],
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert "bound history restored" in result.stdout
    assert len(c["runner"].submit_requests) == 1
