"""Current-source MCP fixed states feed the existing queue/runner/collection chain.

This uses the concrete application materializer with a synthetic lower runner.
It is not an enabled MCP execution endpoint or a remote-input verification claim.
"""

import copy

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from packages.chem_compute_campaign.tests.test_dispatch_claim_recovery import _ticket
from packages.chem_compute_campaign.tests.test_runner_adapter_restart import _durable
from packages.chem_compute_campaign.tests.test_ssh_slurm_runner_adapter import (
    _authorization,
)
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_candidate_predictions_mcp import _call
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case
from test_published_vasp_state_materializer import BoundRecordingRunner, configuration

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    InMemoryRunnerDispatcher,
    RunnerQueueState,
    SqliteQueueConsumer,
)


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_mcp_fixed_state_runs_and_collects_without_changing_queue_spec(
    tmp_path, queued_publication
):
    request = copy.deepcopy(queued_publication)
    preparation = request["admission_request"]["plan_request"]["preparation_request"]
    mode = preparation["snapshot"]["request"]["training_preview"]["execution_mode"]
    database = preparation["queue_database_path"]
    profile = request["admission_request"]["plan_request"]["expected_plan"]["task_specs"][0][
        "runner_profile_ref"
    ]
    # Fixture current authority is distinct from the original enqueue-only
    # receipt; no product authority is issued from saved history.
    ticket = _ticket(authorization_ticket_id="unused", runner_profile_refs=[profile])
    queue = SqliteQueueConsumer(
        database_path=database,
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
    )
    state = queue.get_task(request["task_id"])
    ticket = ticket.model_copy(
        update={
            "authorization_ticket_id": state.spec.authorization_ref.ref_id,
            "resource_limits": state.spec.resource_hints,
        }
    )
    selected = queue.get_ready_tasks(limit=1)[0]
    spec = selected.spec
    ticket = ticket.model_copy(update={"authorization_ticket_id": spec.authorization_ref.ref_id})
    request.update(task_id=spec.task_id, task_spec_sha256=sha(spec.model_dump(mode="json")))
    published = _call(tmp_path, "ml_train_publish_vasp_state", request, mode)
    assert published["result_status"] == "ok", published
    frozen = spec.model_dump(mode="json")
    auth = _authorization().model_copy(
        update={
            "authorization_id": spec.authorization_ref.ref_id,
            "authorization_ticket_ref": spec.authorization_ref.ref_id,
            "allowed_runner_profiles": [profile],
            "allowed_plugins": ["vasp.default", "ops.ssh_slurm"],
            "max_storage_gb": 1.0,
            "target_environment": "cluster:synthetic.invalid",
            "stop_conditions": ["stop on synthetic rejection"],
        }
    )
    runner = BoundRecordingRunner()
    calls = []

    from servers.ml_state_dispatch import PublishedVaspStateMaterializer

    config = configuration(tmp_path, request, mode, spec.task_id, auth)
    materializer = PublishedVaspStateMaterializer(
        configurations={spec.task_id: config},
        authorization_resolver=lambda ref: calls.append(ref) or auth,
    )

    adapter = _durable(
        tmp_path,
        runner,
        auth,
        supported_profiles=(profile,),
        dispatch_materializer=materializer,
    )
    dispatcher = InMemoryRunnerDispatcher(
        skip_authorization=False,
        authorization_ticket_resolver=lambda ref: ticket,
        state_store=SqliteDurableStateStore(database_path=tmp_path / "dispatch.sqlite3"),
        state_namespace="test.fixed.state",
    )
    dispatcher.register_runner("vasp", adapter)
    orchestrator = CampaignQueueOrchestrator(queue_consumer=queue, runner_dispatcher=dispatcher)
    (receipt,) = orchestrator.dispatch_ready_tasks(campaign_id=spec.campaign_id, limit=1)
    assert receipt.run_id == "run.cluster.adapter.001"
    assert queue.get_task(spec.task_id).spec.model_dump(mode="json") == frozen
    assert calls[0].ref_id == auth.authorization_id
    assert set(runner.submit_requests[0].input_bundle.artifact_refs) >= {
        config.staged_manifest.manifest_id
    }
    restored = _durable(tmp_path, runner, auth, supported_profiles=(profile,))
    dispatcher.register_runner("vasp", restored)
    runner.poll_states = [RunnerQueueState.COMPLETED, RunnerQueueState.COMPLETED]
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
    assert len(queue.get_task(spec.task_id).produced_evidence_refs) == 7
    assert (
        runner.collection_requests[0].collection_package.execution_attempt_ref.ref_id
        == receipt.run_id
    )
    assert len(calls) == len(runner.submit_requests) == 1
    assert queue.get_task(spec.task_id).spec.model_dump(mode="json") == frozen
