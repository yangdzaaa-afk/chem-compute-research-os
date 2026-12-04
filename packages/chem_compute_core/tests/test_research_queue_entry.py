from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_campaign.workflow_recipe_registry import (
    VASP_STRUCTURE_SCREENING_RECIPE_ID,
    RecipeParameterSource,
    WorkflowRecipe,
    WorkflowRecipeRegistry,
    WorkflowRecipeStage,
    WorkflowStepAdapter,
)
from chem_compute_core.durable_state import DurableStateKey
from chem_compute_core.sqlite_queue_consumer import read_sqlite_queue_tasks
from chem_compute_core.workflow_envelope import (
    NextStageHandoff,
    OutputRef,
    StageReceipt,
    output_refs_sha256,
)
from chem_compute_ops.research_plan_store import ResearchPlanStore
from chem_compute_ops.sqlite_durable_state_store import SqliteDurableStateStore
from chem_compute_vasp.modeling import (
    CandidateManifestEntry,
    CandidateStructureManifest,
    LocalStructureSnapshot,
)


def _fresh_server(monkeypatch):

    return load_chem_mcp_server()


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(root))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    return root


@pytest.fixture
def screening_arguments(project):
    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="cu-queue",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="manifest-queue",
        source_kind="fixture",
        source_ref="fixture:queue-screening",
        candidates=(
            CandidateManifestEntry(
                candidate_id="cu-a",
                source_ref="fixture:queue-screening/candidate:cu-a",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    return {
        "project_root": str(project),
        "research_question": "Screen the Cu candidates with the local ASE EMT backend",
        "available_resources": {"project_root": str(project)},
        "recipe_id": VASP_STRUCTURE_SCREENING_RECIPE_ID,
        "recipe_inputs": {
            "manifest": manifest.model_dump(mode="json"),
            "mode": "execute_local",
            "backend": "ase_emt",
            "metric": "potential_energy",
            "unit": "eV",
            "top_k": 1,
            "tie_break": "score_ascending_candidate_id",
            "failure_policy": "fail_all",
            "receipt_ttl_seconds": 300,
        },
        "execution_backend": "queue",
    }


def _continue(server, project, first, *, execute):
    return server.chem_compute_research_continue(
        {
            "project_root": str(project),
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
            "execute": execute,
        }
    )


def _observe_tool_calls(server, monkeypatch, calls):
    invoke = server.invoke_mcp_tool

    def observed(server, requested_tool, tools, arguments, **kwargs):
        result = invoke(server, requested_tool, tools, arguments, **kwargs)
        if requested_tool == "chem_compute_project_structure_screen":
            calls.append((requested_tool, dict(arguments), result))
        return result

    monkeypatch.setattr(load_mcp_module('mcp_research_execution'), "invoke_mcp_tool", observed)


def test_queue_recipe_preview_does_not_create_queue_or_dispatch_adapters(
    project, screening_arguments, monkeypatch
):
    server = _fresh_server(monkeypatch)
    adapters = []
    resolve_adapter = WorkflowRecipeRegistry.adapter

    def observed_adapter(self, stage, *, mode):
        adapters.append(stage.stage_id)
        return resolve_adapter(self, stage, mode=mode)

    monkeypatch.setattr(WorkflowRecipeRegistry, "adapter", observed_adapter)
    calls = []
    _observe_tool_calls(server, monkeypatch, calls)

    result = server.chem_compute_research_orchestrate(
        {**screening_arguments, "execute": False}
    )

    assert result["status"] == "planned"
    assert result["plan"]["execution_backend"] == "queue"
    assert result["workflow_plan"]["preview"] is True
    assert [item["stage_id"] for item in result["stage_receipts"]] == [
        "validate-manifest", "screen-and-prepare-preview"
    ]
    assert all(item["preview"] for item in result["stage_receipts"])
    assert adapters == calls == []
    assert not list((project / ".chem-compute").rglob("*.sqlite3"))


def test_enqueued_plan_resumes_in_worker_and_pause_retains_completed_screening_stage(
    project, screening_arguments, monkeypatch
):
    import json

    server = _fresh_server(monkeypatch)
    from project_worker import tick_research, workflow_control, workflow_directory

    calls = []
    _observe_tool_calls(server, monkeypatch, calls)
    queued = server.chem_compute_research_orchestrate({
        **screening_arguments, "execute": True, "dispatch_limit": 0,
    })
    assert queued["status"] == "waiting", queued
    assert queued["dispatch_results"] == []
    assert queued["stage_receipts"] == []
    assert calls == []
    args = {
        "project_root": str(project), "workflow_id": "screening-batch",
        "plan_ids": [queued["plan_id"]], "max_concurrent_plans": 6,
        "max_seconds": 60, "poll_seconds": 1, "action": "create", "execute": True,
    }
    assert workflow_control(args)["status"] == "created"
    directory = workflow_directory(args)
    state = json.loads((directory / "state.json").read_text())
    first = tick_research(directory, state)
    assert first["status"] == "running"
    assert first["branches"][0]["status"] == "waiting"
    saved = ResearchPlanStore(project).read(queued["plan_id"])["latest_receipt"]
    assert [receipt["stage_id"] for receipt in saved["stage_receipts"]] == ["validate-manifest"]
    assert calls == []
    paused = workflow_control({**args, "action": "pause_local"})
    assert paused["active_operations_interrupted"] is False
    assert paused["plan_ids"] == [queued["plan_id"]]
    checkpoint = json.loads((directory / "state.json").read_text())
    second = tick_research(directory, checkpoint)
    assert second["branches"][0]["wait_reason"] == "local_operations_paused"
    assert calls == []
    (directory / "pause-local").unlink()
    third = tick_research(directory, second)
    assert third["status"] == "completed", third
    assert len(calls) == 1
    restarted = json.loads((directory / "state.json").read_text())
    assert tick_research(directory, restarted)["status"] == "completed"
    assert len(calls) == 1


def test_detached_worker_continues_real_enqueued_recipe_after_call_returns(
    project, screening_arguments, monkeypatch
):
    import time

    server = _fresh_server(monkeypatch)
    from project_worker import workflow_control

    queued = server.chem_compute_research_orchestrate({
        **screening_arguments, "execute": True, "dispatch_limit": 0,
    })
    args = {
        "project_root": str(project), "workflow_id": "detached-screening",
        "plan_ids": [queued["plan_id"]], "max_concurrent_plans": 1,
        "max_seconds": 10, "poll_seconds": 1, "execute": True,
    }
    assert workflow_control({**args, "action": "create"})["status"] == "created"
    started = workflow_control({**args, "action": "start"})
    assert started["status"] == "started"
    deadline = time.monotonic() + 12
    latest = None
    while time.monotonic() < deadline:
        latest = workflow_control({**args, "action": "status"})
        if latest["workflow"]["status"] == "completed":
            break
        time.sleep(0.1)
    assert latest["workflow"]["status"] == "completed", latest
    receipt = ResearchPlanStore(project).read(queued["plan_id"])["latest_receipt"]
    assert receipt["status"] == "completed"
    assert [row["state"] for row in receipt["queue_tasks"]] == ["completed", "completed"]
    assert receipt["stage_receipts"][-1]["execution_performed"] is True
    assert latest["service_heartbeat"]["pid"] == started["pid"]
    assert latest["last_progress_at"] > 0


def test_recipe_batch_initializes_native_plans_and_recovers_without_replaying_stage(
    project, screening_arguments, monkeypatch
):
    import json

    _fresh_server(monkeypatch)
    from project_worker import tick_research, workflow_control, workflow_directory

    args = {
        "project_root": str(project), "workflow_id": "recipe-batch",
        "recipe_batch": {
            "recipe_id": screening_arguments["recipe_id"],
            "shared_inputs": screening_arguments["recipe_inputs"], "items": [{}],
        },
        "max_seconds": 60, "poll_seconds": 1, "action": "create", "execute": True,
    }
    assert workflow_control(args)["status"] == "created"
    directory = workflow_directory(args)
    state = json.loads((directory / "state.json").read_text())
    assert "plan_id" not in state["branches"][0]
    initialized = tick_research(directory, state)
    plan_id = initialized["branches"][0]["plan_id"]
    assert ResearchPlanStore(project).read(plan_id)["latest_receipt"]["dispatch_results"] == []
    restored = json.loads((directory / "state.json").read_text())
    assert tick_research(directory, restored)["branches"][0]["plan_id"] == plan_id
    completed = tick_research(directory, restored)
    assert completed["status"] == "completed"
    before = ResearchPlanStore(project).read(plan_id)["latest_receipt"]
    tick_research(directory, completed)
    assert ResearchPlanStore(project).read(plan_id)["latest_receipt"] == before


def test_queue_screening_runs_real_ase_once_and_continues_in_fresh_server(
    project, screening_arguments, monkeypatch
):
    server = _fresh_server(monkeypatch)
    calls = []
    _observe_tool_calls(server, monkeypatch, calls)
    first = server.chem_compute_research_orchestrate(
        {**screening_arguments, "execute": True}
    )

    assert first["status"] == "waiting", first
    assert first["execution_backend"] == "queue"
    assert first["needs_continuation"] is True
    assert len(first["dispatch_results"]) == 1
    assert [task["state"] for task in first["queue_tasks"]] == ["completed", "ready"]
    assert [item["stage_id"] for item in first["stage_receipts"]] == ["validate-manifest"]
    assert calls == []

    saved = ResearchPlanStore(project).read(first["plan_id"])
    assert saved["execution_backend"] == "queue"
    assert saved["latest_receipt"]["resume_token"] == first["resume_token"]
    repeated = server.chem_compute_research_orchestrate(
        {**screening_arguments, "execute": True}
    )
    assert repeated["status"] == "waiting"
    assert repeated["side_effects_executed"] is False
    assert repeated["queue_tasks"] == first["queue_tasks"]
    assert calls == []

    fresh = _fresh_server(monkeypatch)
    # The canonical host module is shared; each continuation reconstructs its
    # queue/runner from disk rather than depending on a second host namespace.
    _observe_tool_calls(fresh, monkeypatch, calls)
    observed = _continue(fresh, project, first, execute=False)
    assert observed["status"] == "waiting"
    assert observed["side_effects_executed"] is False
    assert observed["queue_tasks"] == first["queue_tasks"]
    assert calls == []

    final = _continue(fresh, project, first, execute=True)

    assert len(calls) == 1
    assert calls[0][2]["call_status"] == "ok", calls[0][2].get("error")
    assert calls[0][2]["payload"].get("local_backend_executed") is True, calls[0][2]
    assert final["status"] == "completed", final
    assert [task["state"] for task in final["queue_tasks"]] == ["completed", "completed"]
    assert final["queue_tasks"][0]["run_id"] == first["queue_tasks"][0]["run_id"]
    assert len(final["dispatch_results"]) == 1
    assert len(calls) == 1
    tool, arguments, result = calls[0]
    assert tool == "chem_compute_project_structure_screen"
    assert arguments["mode"] == "execute_local"
    assert result["call_status"] == "ok", result
    assert result["payload"]["local_backend_executed"] is True
    assert result["payload"]["manifest_sha256"] == screening_arguments[
        "recipe_inputs"
    ]["manifest"]["content_sha256"]

    producer, consumer = [StageReceipt.model_validate(item) for item in final["stage_receipts"]]
    handoff = NextStageHandoff.model_validate(final["next_stage_handoffs"][0])
    assert producer.stage_id == "validate-manifest"
    assert consumer.stage_id == "screen-and-prepare-preview"
    assert consumer.execution_performed is True
    assert consumer.input_refs == producer.output_refs == handoff.input_refs
    assert consumer.input_hash == output_refs_sha256(producer.output_refs)
    assert consumer.predecessor_refs == (producer.receipt_ref,)
    assert consumer.workflow_id == producer.workflow_id == first["plan_id"]
    assert consumer.output_refs
    assert result["payload"]["ranking"][0]["score"] == pytest.approx(2.554760005591958)
    for task, receipt, binding in zip(
        final["queue_tasks"], (producer, consumer), final["stage_bindings"], strict=True
    ):
        assert binding["task_id"] == task["spec"]["task_id"]
        assert binding["run_id"] == task["run_id"]
        assert binding["queue_attempt_id"] == task["attempt_id"]
        assert binding["stage_attempt_id"] == receipt.attempt_id
        assert binding["stage_receipt_ref"] == receipt.receipt_ref
        assert binding["completion_receipt"] == task["completion_receipt"]
    assert final["qualification_ceiling"] == "not_qualified"
    assert final["publication_ready"] is False

    for repeated in (
        fresh.chem_compute_research_orchestrate({**screening_arguments, "execute": True}),
        _continue(fresh, project, first, execute=True),
    ):
        assert repeated["status"] == "completed"
        assert repeated["side_effects_executed"] is False
        assert repeated["queue_tasks"] == final["queue_tasks"]
    assert len(calls) == 1


@pytest.mark.parametrize(
    ("overrides", "blocker"),
    [
        ({"execution_backend": "unregistered"}, "workflow_execution_backend_not_supported"),
        ({"recipe_id": "vasp.unregistered.v1"}, "workflow_recipe_not_registered"),
        ({"recipe_id": "fixture.unregistered.v1"}, "workflow_queue_requires_registered_recipe"),
    ],
)
def test_queue_entry_blocks_unknown_backend_or_recipe_before_dispatch(
    project, screening_arguments, monkeypatch, overrides, blocker
):
    server = _fresh_server(monkeypatch)
    calls = []
    _observe_tool_calls(server, monkeypatch, calls)

    result = server.chem_compute_research_orchestrate(
        {**screening_arguments, **overrides, "execute": True}
    )

    assert result["status"] == "blocked"
    assert blocker in result["blockers"]
    assert calls == []
    assert not list(project.rglob("*.sqlite3"))


def _install_single_stage_fixture(monkeypatch, *, stage_kind, handler, input_names=()):
    import chem_compute_campaign.workflow_recipe_registry as registry_module

    tool = "chem_compute_project_status" if stage_kind == "monitor" else "chem_compute_project_submit"
    recipe = WorkflowRecipe(
        recipe_id=f"vasp.queue-{stage_kind}-fixture.v1",
        input_names=input_names,
        stages=(
            WorkflowRecipeStage(
                stage_id=stage_kind,
                stage_kind=stage_kind,
                tool_name=tool,
                backend="fixture.queue.v1",
                side_effect_level="read_only" if stage_kind == "monitor" else "remote_write",
                argument_sources={
                    name: RecipeParameterSource(source="recipe_input", input_name=name)
                    for name in input_names
                },
            ),
        ),
    )
    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(WorkflowStepAdapter(tool, "fixture.queue.v1", handler),),
    )
    monkeypatch.setattr(registry_module, "get_default_workflow_recipe_registry", lambda: registry)
    return recipe.recipe_id


def _fixture_arguments(project, recipe_id):
    return {
        "project_root": str(project),
        "research_question": "Observe the queue continuation fixture",
        "available_resources": {"project_root": str(project)},
        "recipe_id": recipe_id,
        "recipe_inputs": {},
        "execution_backend": "queue",
        "execute": True,
    }


def test_waiting_monitor_keeps_task_run_attempt_and_continuation_identity(project, monkeypatch):
    """Exercise durable control flow with fixture adapters; perform no remote work."""
    calls = []

    def monitor(invocation, _invoke_tool):
        calls.append(invocation)
        waiting = len(calls) == 1
        return StageReceipt(
            workflow_id=invocation.workflow_id,
            recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id,
            attempt_id=invocation.attempt_id,
            state="waiting" if waiting else "completed",
            output_refs=() if waiting else (
                OutputRef(
                    workflow_id=invocation.workflow_id,
                    recipe_id=invocation.recipe_id,
                    stage_id=invocation.stage.stage_id,
                    attempt_id=invocation.attempt_id,
                    ref_id="fixture:monitor-observation",
                    sha256="a" * 64,
                    media_type="application/vnd.chem-compute.scheduler-observation+json",
                ),
            ),
            continuation_token="fixture.monitor.1" if waiting else None,
            side_effect_level=invocation.stage.side_effect_level,
        )

    recipe_id = _install_single_stage_fixture(
        monkeypatch, stage_kind="monitor", handler=monitor, input_names=("remote_workdir",)
    )
    server = _fresh_server(monkeypatch)
    arguments = {
        **_fixture_arguments(project, recipe_id),
        "recipe_inputs": {"remote_workdir": "/isolated/fixture/queue-monitor"},
    }
    first = server.chem_compute_research_orchestrate(arguments)
    assert first["status"] == "waiting", first
    assert len(calls) == 1
    task = first["queue_tasks"][0]
    attempt = first["stage_receipts"][0]["attempt_id"]
    saved = ResearchPlanStore(project).read(first["plan_id"])
    assert saved["recipe_inputs"]["remote_workdir"] == "[redacted]"

    fresh = _fresh_server(monkeypatch)
    assert _continue(fresh, project, first, execute=False)["status"] == "waiting"
    assert len(calls) == 1
    final = _continue(fresh, project, first, execute=True)

    assert final["status"] == "completed", final
    assert len(calls) == 2
    assert calls[0].attempt_id == calls[1].attempt_id == attempt
    assert calls[1].stage_continuation_token == "fixture.monitor.1"
    assert calls[0].arguments["remote_workdir"] == calls[1].arguments["remote_workdir"] == (
        "/isolated/fixture/queue-monitor"
    )
    assert final["queue_tasks"][0]["spec"]["task_id"] == task["spec"]["task_id"]
    assert final["queue_tasks"][0]["run_id"] == task["run_id"]
    assert final["queue_tasks"][0]["attempt_id"] == task["attempt_id"]
    assert final["stage_receipts"][0]["attempt_id"] == attempt
    assert final["dispatch_results"] == []
    assert _continue(fresh, project, first, execute=True)["status"] == "completed"
    assert len(calls) == 2


def test_interrupted_submit_stays_unknown_and_is_never_resubmitted(project, monkeypatch):
    calls = []

    def interrupted_submit(invocation, _invoke_tool):
        calls.append(invocation)
        raise RuntimeError("fixture interrupted after crossing the submit boundary")

    recipe_id = _install_single_stage_fixture(
        monkeypatch, stage_kind="submit", handler=interrupted_submit
    )
    arguments = _fixture_arguments(project, recipe_id)
    server = _fresh_server(monkeypatch)
    first = server.chem_compute_research_orchestrate(arguments)

    assert first["status"] == "blocked", first
    assert first["needs_user_intervention"] is True
    assert len(calls) == 1
    task = first["queue_tasks"][0]
    state = SqliteDurableStateStore(
        database_path=project / ".chem-compute" / "workbench" / "research-dispatch.sqlite3"
    )
    key = DurableStateKey(scope="campaign.recipe_stage", entity_id=task["run_id"])
    unknown = state.read(key)
    assert unknown.payload["state"] == "unknown"
    assert unknown.payload["request"]["task_id"] == task["spec"]["task_id"]

    fresh = _fresh_server(monkeypatch)
    repeated = fresh.chem_compute_research_orchestrate(arguments)
    assert repeated["status"] == "blocked"
    continued = fresh.chem_compute_research_continue(
        {
            "project_root": str(project),
            "plan_id": first["plan_id"],
            "resume_token": first["resume_token"],
            "execute": True,
        }
    )

    assert continued["status"] == "blocked", continued
    assert "research_resume_token_invalid" in continued["blockers"]
    current = read_sqlite_queue_tasks(
        database_path=project / ".chem-compute" / "workbench" / "research-queue.sqlite3",
        task_ids=[task["spec"]["task_id"]],
    )[0]
    assert current.run_id == task["run_id"]
    assert current.attempt_id == task["attempt_id"]
    assert len(calls) == 1
    assert state.read(key) == unknown


def test_same_continue_token_advances_waiting_monitor_once_even_with_concurrent_calls(
    project, monkeypatch
):
    calls = []

    def monitor(invocation, _invoke_tool):
        calls.append(invocation)
        return StageReceipt(
            workflow_id=invocation.workflow_id,
            recipe_id=invocation.recipe_id,
            stage_id=invocation.stage.stage_id,
            attempt_id=invocation.attempt_id,
            state="waiting",
            continuation_token="fixture.still-running",
            side_effect_level=invocation.stage.side_effect_level,
        )

    recipe_id = _install_single_stage_fixture(monkeypatch, stage_kind="monitor", handler=monitor)
    server = _fresh_server(monkeypatch)
    first = server.chem_compute_research_orchestrate(_fixture_arguments(project, recipe_id))
    assert first["status"] == "waiting"
    assert len(calls) == 1

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [
            executor.submit(_continue, server, project, first, execute=True)
            for _ in range(2)
        ]
        results = [future.result(timeout=10) for future in futures]

    assert [result["status"] for result in results] == ["waiting", "waiting"]
    assert len(calls) == 2
    assert results[0]["resume_token"] == results[1]["resume_token"] != first["resume_token"]
    assert results[0]["queue_tasks"] == results[1]["queue_tasks"]
    assert results[0]["queue_tasks"][0]["run_id"] == first["queue_tasks"][0]["run_id"]
    assert calls[0].attempt_id == calls[1].attempt_id
    repeated = _continue(server, project, first, execute=True)
    assert repeated["status"] == "waiting"
    assert repeated["side_effects_executed"] is False
    assert len(calls) == 2
    advanced = _continue(server, project, results[0], execute=True)
    assert advanced["status"] == "waiting"
    assert len(calls) == 3
    assert advanced["resume_token"] != results[0]["resume_token"]


def test_queue_receipt_write_failure_preserves_real_completion_and_does_not_repeat_ase(
    project, screening_arguments, monkeypatch
):
    server = _fresh_server(monkeypatch)
    calls = []
    _observe_tool_calls(server, monkeypatch, calls)
    first = server.chem_compute_research_orchestrate({**screening_arguments, "execute": True})
    assert first["status"] == "waiting"

    def fail_write(_store, _plan_id, _receipt):
        raise OSError("fixture receipt write interruption")

    with monkeypatch.context() as failing:
        failing.setattr(ResearchPlanStore, "write_receipt", fail_write)
        failed = _continue(server, project, first, execute=True)

    assert failed["status"] == "blocked", failed
    assert failed["execution_outcome"] == "completed"
    assert failed["side_effects_executed"] is True
    assert "research_receipt_persistence_failed" in failed["blockers"]
    assert [task["state"] for task in failed["queue_tasks"]] == ["completed", "completed"]
    assert len(failed["stage_receipts"]) == 2
    assert len(calls) == 1
    assert calls[0][2]["payload"]["local_backend_executed"] is True

    fresh = _fresh_server(monkeypatch)
    _observe_tool_calls(fresh, monkeypatch, calls)
    recovered = _continue(fresh, project, first, execute=True)
    assert recovered["status"] == "completed", recovered
    assert recovered["queue_tasks"] == failed["queue_tasks"]
    assert recovered["side_effects_executed"] is False
    assert len(calls) == 1


def _install_chain_fixture(monkeypatch, *, stage_names, handler):
    import chem_compute_campaign.workflow_recipe_registry as registry_module

    recipe = WorkflowRecipe(
        recipe_id="vasp.queue-chain-fixture.v1",
        stages=tuple(
            WorkflowRecipeStage(
                stage_id=name,
                tool_name="chem_compute_project_prepare",
                backend="fixture.queue-chain.v1",
                depends_on=(stage_names[index - 1],) if index else (),
            )
            for index, name in enumerate(stage_names)
        ),
    )
    registry = WorkflowRecipeRegistry(
        recipes=(recipe,),
        adapters=(
            WorkflowStepAdapter(
                "chem_compute_project_prepare", "fixture.queue-chain.v1", handler
            ),
        ),
    )
    monkeypatch.setattr(registry_module, "get_default_workflow_recipe_registry", lambda: registry)
    return recipe.recipe_id


def _chain_fixture_receipt(invocation, *, state="completed"):
    inputs = tuple(ref for handoff in invocation.handoffs for ref in handoff.input_refs)
    predecessors = tuple(
        dict.fromkeys(ref for handoff in invocation.handoffs for ref in handoff.predecessor_refs)
    )
    return StageReceipt(
        workflow_id=invocation.workflow_id,
        recipe_id=invocation.recipe_id,
        stage_id=invocation.stage.stage_id,
        attempt_id=invocation.attempt_id,
        state=state,
        input_refs=inputs,
        predecessor_refs=predecessors,
        input_hash=output_refs_sha256(inputs) if inputs else None,
        output_refs=(
            OutputRef(
                workflow_id=invocation.workflow_id,
                recipe_id=invocation.recipe_id,
                stage_id=invocation.stage.stage_id,
                attempt_id=invocation.attempt_id,
                ref_id=f"fixture:chain/{invocation.stage.stage_id}",
                sha256="b" * 64,
            ),
        ) if state == "completed" else (),
        output_collected=state == "completed",
        side_effect_level=invocation.stage.side_effect_level,
    )


@pytest.mark.parametrize("interruption", [OSError, SystemExit], ids=["write-error", "process-exit"])
def test_advance_outcome_interruption_reconciles_same_token_without_dispatching_next_stage(
    project, monkeypatch, interruption
):
    """A lost advance outcome must not turn retry into permission for another stage."""
    calls = []

    def adapter(invocation, _invoke_tool):
        calls.append(invocation.stage.stage_id)
        return _chain_fixture_receipt(invocation)

    recipe_id = _install_chain_fixture(
        monkeypatch, stage_names=("one", "two", "three"), handler=adapter
    )
    arguments = _fixture_arguments(project, recipe_id)
    server = _fresh_server(monkeypatch)
    first = server.chem_compute_research_orchestrate(arguments)
    assert first["status"] == "waiting"
    assert calls == ["one"]
    write = SqliteDurableStateStore.compare_and_set
    interrupted_writes = []

    def interrupt_outcome(state_store, request):
        if request.key.scope == "campaign.recipe_advance" and "outcome" in request.payload:
            interrupted_writes.append(request.key)
            raise interruption("fixture advance outcome interruption")
        return write(state_store, request)

    with monkeypatch.context() as failing:
        failing.setattr(SqliteDurableStateStore, "compare_and_set", interrupt_outcome)
        if interruption is SystemExit:
            with pytest.raises(SystemExit, match="fixture advance outcome interruption"):
                _continue(server, project, first, execute=True)
        else:
            failed = _continue(server, project, first, execute=True)
            assert failed["status"] == "blocked"
            assert failed["execution_outcome"] == "waiting"
            assert "research_receipt_persistence_failed" in failed["blockers"]
    assert calls == ["one", "two"]
    assert len(interrupted_writes) == 1
    state = SqliteDurableStateStore(
        database_path=project / ".chem-compute" / "workbench" / "research-dispatch.sqlite3"
    )
    assert state.read(interrupted_writes[0]).payload == {"status": "advancing"}

    fresh = _fresh_server(monkeypatch)
    recovered = _continue(fresh, project, first, execute=True)

    assert recovered["status"] == "waiting", recovered
    assert recovered["dispatch_results"] == []
    assert recovered["side_effects_executed"] is False
    assert [task["state"] for task in recovered["queue_tasks"]] == [
        "completed", "completed", "ready"
    ]
    assert recovered["queue_tasks"][2]["run_id"] is None
    assert calls == ["one", "two"]
    for replay in (
        _continue(fresh, project, first, execute=True),
        fresh.chem_compute_research_orchestrate(arguments),
    ):
        assert replay["status"] == "waiting"
        assert replay["side_effects_executed"] is False
        assert replay["queue_tasks"] == recovered["queue_tasks"]
    assert calls == ["one", "two"]


@pytest.mark.parametrize("parent_state", ["failed", "blocked", "cancelled"])
def test_terminal_unsuccessful_parent_never_dispatches_child(project, monkeypatch, parent_state):
    calls = []

    def adapter(invocation, _invoke_tool):
        calls.append(invocation.stage.stage_id)
        return _chain_fixture_receipt(
            invocation, state=parent_state if invocation.stage.stage_id == "parent" else "completed"
        )

    recipe_id = _install_chain_fixture(
        monkeypatch, stage_names=("parent", "child"), handler=adapter
    )
    arguments = {**_fixture_arguments(project, recipe_id), "dispatch_limit": 20}
    server = _fresh_server(monkeypatch)
    first = server.chem_compute_research_orchestrate(arguments)

    assert first["status"] == "blocked", first
    assert first["needs_user_intervention"] is True
    assert first["needs_continuation"] is False
    assert first["stage_receipts"][0]["state"] == parent_state
    parent, child = first["queue_tasks"]
    assert parent["state"] == ("cancelled" if parent_state == "cancelled" else "failed")
    assert child["run_id"] is None
    assert child["state"] in {"pending", "blocked"}
    assert child["spec"]["depends_on_task_ids"] == [parent["spec"]["task_id"]]
    assert calls == ["parent"]

    fresh = _fresh_server(monkeypatch)
    assert fresh.chem_compute_research_orchestrate(arguments)["status"] == "blocked"
    assert _continue(fresh, project, first, execute=True)["status"] == "blocked"
    stored_child = read_sqlite_queue_tasks(
        database_path=project / ".chem-compute" / "workbench" / "research-queue.sqlite3",
        task_ids=[child["spec"]["task_id"]],
    )[0]
    assert stored_child.run_id is None
    assert calls == ["parent"]
