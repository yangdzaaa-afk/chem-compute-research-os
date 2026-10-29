"""Reviewed collected states drive updates before writing any new dataset."""

import copy
import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from test_collected_input_binding_mcp import bound_feedback as bound_feedback
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_collected_feedback_mcp import collected_feedback_case as collected_feedback_case
from test_ml_feedback_mcp import _files
from test_ml_label_update_mcp import _call
from test_ml_training_preview_mcp import _evaluation_request
from test_prepared_state_feedback_mcp import prepared_feedback as prepared_feedback
from test_project_mcp_router import load_chem_mcp_server

from chem_compute_ml import DatasetSnapshot

PREPARE = "ml_data_prepare_collected_label_update"
APPLY = "ml_data_materialize_collected_label_update"


@pytest.fixture
def collected_update(tmp_path, prepared_feedback):
    arguments, _, _ = prepared_feedback
    reactions = arguments["collected_reactions"]
    request = {
        **{
            key: arguments[key]
            for key in ("queue_database_path", "round_id", "campaign_id", "graph_id")
        },
        "base_snapshot": arguments["dataset_update"]["base_snapshot"],
        "dataset_id": "dataset.collected.direct",
        "destination": str(tmp_path / "direct" / "labels.csv"),
        "collected_reactions": reactions,
        "reaction_task_bindings": {
            r["request"]["request_id"]: next(iter(arguments["label_task_bindings"]))
            for r in reactions
        },
        "label_splits": {r["request"]["request_id"]: "train" for r in reactions},
    }
    return {"request": request}


def _next_round(project, result, mode):
    from test_ml_round_preparation_mcp import _call as prepare_round

    snapshot = DatasetSnapshot.model_validate_json(
        json.dumps(result["dataset_update"]["updated_snapshot"])
    )
    recipe = snapshot.feature_recipe
    training = _evaluation_request({})
    for key in ("input_preview", "metric_results"):
        training.pop(key)
    training["resource_profile"]["max_train_rows"] = 3
    training["model_output_contract"].update(
        target_column=recipe.target_column, feature_columns=list(recipe.feature_columns)
    )
    return prepare_round(
        project,
        {
            "feedback_request": result["feedback_request"],
            "plan": result["plan"],
            "plan_sha256": result["plan_sha256"],
            "input_request": {
                "request_id": "inputs.direct.next",
                "task_family_decision": "active_learning",
                "method_profile_ref": "method.ml.fixture",
                "method_profile_sha256": "a" * 64,
                "target_spec": {"column": recipe.target_column},
                "feature_spec": {"columns": list(recipe.feature_columns)},
                "split_spec": snapshot.split_spec,
                "benchmark_suite_ref": "benchmark.fixture",
                "source_refs": ["source.synthetic"],
            },
            "training_spec": training,
        },
        mode,
    )


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_reviewed_sources_drive_csv_feedback_and_next_inputs(tmp_path, collected_update, mode):
    destination = Path(collected_update["request"]["destination"])
    before = _files(tmp_path)
    response = _call(tmp_path, PREPARE, collected_update, mode)
    assert response["result_status"] == "ok", response
    prepared = response["result"]
    assert not prepared["dataset_materialized"] and not prepared["materialization_attempted"]
    assert not destination.exists() and _files(tmp_path) == before
    response = _call(tmp_path, APPLY, prepared["replay_request"], mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    assert result["dataset_materialized"] and result["collected_reactions_revalidated"]
    assert result["feedback_verified"]
    assert result["plan"] == prepared["preparation"]["prospective_next_round_plan"]
    assert result["dataset_update"] == prepared["preparation"]["dataset_update_plan"]["receipt"]
    assert not result["queue_mutation_performed"] and not result["runner_dispatch_permitted"]
    facts = (destination.read_bytes(), destination.stat().st_mtime_ns, destination.stat().st_ino)
    replay = _call(tmp_path, APPLY, result["replay_request"], mode)
    assert replay["result_status"] == "ok", replay
    assert facts == (
        destination.read_bytes(),
        destination.stat().st_mtime_ns,
        destination.stat().st_ino,
    )
    next_round = _next_round(tmp_path, result, mode)
    assert next_round["result_status"] == "ok", next_round
    assert not next_round["result"]["training_executed"]


def _prepared(project, arguments):
    result = _call(project, PREPARE, arguments)
    assert result["result_status"] == "ok", result
    return result["result"]["replay_request"]


@pytest.mark.parametrize(
    "change",
    [
        "output",
        "receipt",
        "input",
        "task_state",
        "task_run",
        "queued_input",
        "artifact",
        "parent",
        "wrong_candidate",
        "split_coverage",
        "task_coverage",
        "duplicate_reaction",
        "scientific_review",
        "new_rows",
    ],
)
def test_bad_sources_or_bindings_cannot_create_a_dataset(tmp_path, collected_update, change):
    arguments = copy.deepcopy(collected_update)
    request = arguments["request"]
    reaction = request["collected_reactions"][0]
    source = reaction["energy_receipts"][0]
    selected = next(iter(request["reaction_task_bindings"].values()))
    if change == "output":
        (Path(source["request"]["output_directory"]) / "OUTCAR").write_bytes(b"changed energy")
    elif change == "receipt":
        source["state"]["total_energy_ev"] += 1
    elif change == "input":
        (Path(source["request"]["output_directory"]) / "INCAR").write_bytes(b"changed input")
    elif change in {"task_state", "task_run", "artifact", "queued_input"}:

        def mutate(row):
            if change == "task_state":
                row["state"] = "failed"
            elif change == "task_run":
                row["run_id"] = "other.run"
            elif change == "queued_input":
                row["spec"]["task_payload"]["prepared_input"]["receipt_sha256"] = "0" * 64
            else:
                row["produced_evidence_refs"].pop()

        _mutate_task(request["queue_database_path"], selected, mutate)
    elif change == "parent":
        Path(request["base_snapshot"]["source_hashes"][0]["source_path"]).write_bytes(
            b"changed frozen parent"
        )
    elif change == "wrong_candidate":
        request["reaction_task_bindings"][reaction["request"]["request_id"]] = "task.unknown"
    elif change == "split_coverage":
        request["label_splits"] = {"unknown.reaction": "train"}
    elif change == "task_coverage":
        request["reaction_task_bindings"] = {"unknown.reaction": selected}
    elif change == "duplicate_reaction":
        request["collected_reactions"].append(copy.deepcopy(reaction))
    elif change == "scientific_review":
        source["request"]["convergence_gate"]["status"] = "block"
    else:
        request["new_rows"] = []
    before = _files(tmp_path)
    result = _call(tmp_path, PREPARE, arguments)
    assert result["result_status"] != "ok", result
    assert _files(tmp_path) == before
    assert not Path(request["destination"]).parent.exists()


@pytest.mark.parametrize(
    "change", ["output", "queue", "expected_hash", "plan", "split", "path", "missing_preparation"]
)
def test_saved_preparation_is_revalidated_before_publication(tmp_path, collected_update, change):
    replay = _prepared(tmp_path, collected_update)
    request = replay["request"]
    if change == "output":
        source = request["collected_reactions"][0]["energy_receipts"][0]["request"]
        (Path(source["output_directory"]) / "OUTCAR").write_bytes(b"source drift after prepare")
    elif change == "queue":
        selected = next(iter(request["reaction_task_bindings"].values()))
        _mutate_task(
            request["queue_database_path"], selected, lambda r: r.update(run_id="other.run")
        )
    elif change == "expected_hash":
        replay["expected_preparation_sha256"] = "0" * 64
    elif change == "plan":
        from chem_compute_core.durable_state import durable_state_payload_sha256 as sha

        replay["expected_preparation"]["prospective_next_round_plan"]["round_id"] += ".forged"
        replay["expected_preparation_sha256"] = sha(replay["expected_preparation"])
    elif change == "split":
        rid = next(iter(request["label_splits"]))
        request["label_splits"][rid] = "test"
    elif change == "path":
        request["destination"] = str(tmp_path / "other" / "labels.csv")
    else:
        replay.pop("expected_preparation")
        replay.pop("expected_preparation_sha256")
    before = _files(tmp_path)
    response = _call(tmp_path, APPLY, replay)
    assert response["result_status"] != "ok", response
    assert _files(tmp_path) == before
    assert not Path(collected_update["request"]["destination"]).parent.exists()
    if response["result"] is not None:
        assert not response["result"]["materialization_attempted"]


@pytest.mark.parametrize(
    "kind", ["parent_link", "queue_sidecar", "output_link", "destination_link", "outside"]
)
def test_every_path_is_admitted_before_domain_reads(tmp_path, collected_update, monkeypatch, kind):
    load_chem_mcp_server()
    from servers import ml_collected_label_update as module

    arguments = copy.deepcopy(collected_update)
    request = arguments["request"]
    if kind == "parent_link":
        path = Path(request["base_snapshot"]["source_hashes"][0]["source_path"])
    elif kind == "queue_sidecar":
        path = Path(request["queue_database_path"] + "-wal")
    elif kind == "output_link":
        path = (
            Path(
                request["collected_reactions"][0]["energy_receipts"][0]["request"][
                    "output_directory"
                ]
            )
            / "OUTCAR"
        )
    elif kind == "destination_link":
        path = Path(request["destination"])
        path.parent.mkdir()
    else:
        request["destination"] = str(tmp_path.parent / "outside.csv")
        path = None
    if path is not None:
        sentinel = tmp_path / "sentinel"
        sentinel.write_bytes(path.read_bytes() if path.exists() else b"preserve")
        if path.exists():
            path.unlink()
        path.symlink_to(sentinel)
    monkeypatch.setattr(
        module,
        "_derive_collected_reactions",
        lambda *a: pytest.fail("source read before path admission"),
    )
    result = _call(tmp_path, PREPARE, arguments)
    assert result["result_status"] != "ok", result


@pytest.mark.parametrize("kind", ["conflict", "directory", "symlink"])
def test_destination_conflicts_never_overwrite(tmp_path, collected_update, kind):
    replay = _prepared(tmp_path, collected_update)
    target = Path(replay["request"]["destination"])
    target.parent.mkdir()
    if kind == "directory":
        target.mkdir()
    elif kind == "symlink":
        sentinel = tmp_path / "sentinel"
        sentinel.write_bytes(b"preserve target")
        target.symlink_to(sentinel)
    else:
        target.write_bytes(b"preserve target")
    before = _files(tmp_path)
    result = _call(tmp_path, APPLY, replay)
    assert result["result_status"] != "ok", result
    assert _files(tmp_path) == before


@pytest.mark.parametrize("after", [False, True])
def test_publication_interruption_resumes_same_plan(tmp_path, collected_update, monkeypatch, after):
    import chem_compute_ml.dataset_update as domain

    replay = _prepared(tmp_path, collected_update)
    target = Path(replay["request"]["destination"])
    original = domain.publish_new_bytes

    def interrupted(path, raw):
        if after:
            original(path, raw)
        raise OSError("synthetic interruption around exclusive publication")

    with monkeypatch.context() as context:
        context.setattr(domain, "publish_new_bytes", interrupted)
        failed = _call(tmp_path, APPLY, replay)
    assert failed["result_status"] != "ok", failed
    assert failed["result"]["side_effects_may_have_occurred"]
    assert target.exists() is after
    facts = (
        (target.read_bytes(), target.stat().st_ino, target.stat().st_mtime_ns) if after else None
    )
    restored = _call(tmp_path, APPLY, failed["result"]["replay_request"])
    assert restored["result_status"] == "ok", restored
    if after:
        assert facts == (target.read_bytes(), target.stat().st_ino, target.stat().st_mtime_ns)


def test_queue_drift_after_publication_retains_csv_but_not_success(
    tmp_path, collected_update, monkeypatch
):
    load_chem_mcp_server()
    from servers import ml_collected_label_update as module

    replay = _prepared(tmp_path, collected_update)
    original = module.ml_data_materialize_label_update
    selected = next(iter(replay["request"]["reaction_task_bindings"].values()))

    def changed(arguments):
        result = original(arguments)
        assert result["status"] == "ok"
        _mutate_task(
            replay["request"]["queue_database_path"],
            selected,
            lambda row: row.update(state="failed"),
        )
        return result

    monkeypatch.setattr(module, "ml_data_materialize_label_update", changed)
    result = _call(tmp_path, APPLY, replay)
    assert result["result_status"] != "ok", result
    assert result["result"]["materialization_attempted"]
    assert result["result"]["side_effects_may_have_occurred"]
    assert result["result"]["dataset_materialized"]
    assert not result["result"]["feedback_verified"]
    assert Path(replay["request"]["destination"]).is_file()


def test_simultaneous_same_request_reuses_exclusive_dataset(tmp_path, collected_update):
    replay = _prepared(tmp_path, collected_update)
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(lambda _: _call(tmp_path, APPLY, replay), range(3)))
    assert all(r["result_status"] == "ok" for r in results), results
    assert len({r["result"]["dataset_update"]["update_sha256"] for r in results}) == 1


def test_source_drift_after_publication_cannot_report_verified_feedback(
    tmp_path, collected_update, monkeypatch
):
    from servers import ml_collected_label_update as module

    replay = _prepared(tmp_path, collected_update)
    original = module.ml_data_materialize_label_update
    source = replay["request"]["collected_reactions"][0]["energy_receipts"][0]["request"]

    def changed(arguments):
        result = original(arguments)
        assert result["status"] == "ok"
        (Path(source["output_directory"]) / "OUTCAR").write_bytes(b"changed during publication")
        return result

    monkeypatch.setattr(module, "ml_data_materialize_label_update", changed)
    result = _call(tmp_path, APPLY, replay)
    assert result["result_status"] != "ok", result
    assert result["result"]["side_effects_may_have_occurred"]
    assert result["result"]["dataset_materialized"]
    assert not result["result"]["feedback_verified"]
    assert Path(replay["request"]["destination"]).is_file()


def test_no_training_queue_mutation_or_automatic_reviews(tmp_path, collected_update, monkeypatch):
    import subprocess

    from chem_compute_core.execution_mode import execution_mode_scope
    from servers import ml_collected_label_update as module

    from chem_compute_core import SqliteQueueConsumer

    def forbidden(*args, **kwargs):
        raise AssertionError("execution and queue mutations are forbidden")

    for name in ["enqueue_task", "claim_ready_task", "mark_dispatched", "mark_completed"]:
        monkeypatch.setattr(SqliteQueueConsumer, name, forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    replay = _prepared(tmp_path, collected_update)
    result = _call(tmp_path, APPLY, replay)
    assert result["result_status"] == "ok", result
    assert not result["result"]["review_gates_created"]
    monkeypatch.setattr(module, "resolve_project_root", forbidden)
    with execution_mode_scope("controlled"):
        assert module.ml_data_materialize_collected_label_update({})["status"] == "BLOCK"


@pytest.mark.parametrize("partial", [False, True])
def test_new_source_process_recovers_verified_update(
    tmp_path, collected_update, monkeypatch, partial
):
    import chem_compute_ml.dataset_update as domain
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

    replay = _prepared(tmp_path, collected_update)
    if partial:
        original = domain.publish_new_bytes

        def interrupted(path, raw):
            original(path, raw)
            raise OSError("synthetic interruption after writing CSV")

        with monkeypatch.context() as context:
            context.setattr(domain, "publish_new_bytes", interrupted)
            first = _call(tmp_path, APPLY, replay)
        assert first["result_status"] != "ok", first
    else:
        first = _call(tmp_path, APPLY, replay)
        assert first["result_status"] == "ok", first
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "TMPDIR": str(tmp_path),
            "PYTHONDONTWRITEBYTECODE": "1",
            "CHEM_COMPUTE_EVIDENCE_ROOT": os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT", ""),
        },
    )
    try:
        initialize_mcp(process)
        result = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "ml-data", "tool": APPLY, "arguments": replay},
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert result["result_status"] == "ok", result
    assert result["result"]["plan"] == replay["expected_preparation"]["prospective_next_round_plan"]


def test_collected_label_update_exposes_prepare_and_materialize():
    load_chem_mcp_server()
    from servers.ml_data import tools

    selected = {t.name: t for t in tools()}
    assert "ml_data_prepare_collected_label_update" in selected
    assert selected["ml_data_prepare_collected_label_update"].annotations["readOnlyHint"]
    assert not selected["ml_data_materialize_collected_label_update"].annotations["readOnlyHint"]
