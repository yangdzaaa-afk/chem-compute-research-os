"""Current-source MCP fixed states feed the existing queue/runner/collection chain.

The application materializer and lower runner here are synthetic fixtures, not
an enabled MCP execution endpoint or a remote-input verification claim.
"""

import copy
import hashlib
import json
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from packages.chem_compute_campaign.tests.test_dispatch_claim_recovery import _ticket
from packages.chem_compute_campaign.tests.test_runner_adapter_restart import _durable
from packages.chem_compute_campaign.tests.test_ssh_slurm_runner_adapter import (
    RecordingRunner,
    _authorization,
    _payload,
)
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_candidate_predictions_mcp import _call
from test_ml_state_publication_mcp import queued_publication as queued_publication
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

from chem_compute_campaign import CampaignDagNodeSpec, CampaignQueueOrchestrator
from chem_compute_core import (
    DomainRef,
    InMemoryRunnerDispatcher,
    RunnerDispatchMaterialization,
    RunnerQueueState,
    SqliteQueueConsumer,
    runner_dispatch_request_sha256,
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
    workdir = Path(request["workdir"])
    frozen = spec.model_dump(mode="json")
    auth = _authorization().model_copy(
        update={
            "authorization_id": spec.authorization_ref.ref_id,
            "authorization_ticket_ref": spec.authorization_ref.ref_id,
            "allowed_runner_profiles": [profile],
        }
    )
    runner = RecordingRunner()
    calls = []

    class ApplicationMaterializer:
        def materialize_dispatch(self, dispatch):
            assert dispatch.task_payload == frozen["task_payload"]
            assert dispatch.queue_task_spec_sha256 == sha(frozen)
            binding = json.loads((workdir / "candidate-state-inputs.json").read_text())
            assert binding["task_spec"] == frozen
            manifest = json.loads((workdir / "daily-input-publication.json").read_text())
            assert manifest["receipt"] == spec.task_payload["prepared_input"]["render_receipt"]
            for file in manifest["files"]:
                content = (workdir / file["name"]).read_bytes()
                assert len(content) == file["byte_length"]
                assert hashlib.sha256(content).hexdigest() == file["sha256"]
            calls.append(dispatch.model_copy(deep=True))
            payload = _payload(workdir, auth)
            payload["execution_package"].runner_profile_ref = profile
            payload["input_bundle"].task_id = dispatch.task_id
            payload["input_bundle"].workdir = workdir
            payload["collection_package"].execution_attempt_ref = DomainRef(
                ref_type="run", ref_id=dispatch.task_id
            )
            plain = _durable(tmp_path / "preflight", runner, auth, supported_profiles=(profile,))
            submit, collection = plain._submission_context(
                task_id=dispatch.task_id,
                runner_profile_ref=profile,
                task_payload=payload,
                authorization_ref=dispatch.authorization_ref,
            )
            return RunnerDispatchMaterialization(
                dispatch_request_sha256=runner_dispatch_request_sha256(dispatch),
                submit_request=submit,
                collection_package=collection,
            )

    adapter = _durable(
        tmp_path,
        runner,
        auth,
        supported_profiles=(profile,),
        dispatch_materializer=ApplicationMaterializer(),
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
    assert calls[0].task_payload["prepared_input"] == frozen["task_payload"]["prepared_input"]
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
    assert queue.get_task(spec.task_id).produced_evidence_refs
    assert (
        runner.collection_requests[0].collection_package.execution_attempt_ref.ref_id
        == receipt.run_id
    )
    assert len(calls) == len(runner.submit_requests) == 1
    assert queue.get_task(spec.task_id).spec.model_dump(mode="json") == frozen
