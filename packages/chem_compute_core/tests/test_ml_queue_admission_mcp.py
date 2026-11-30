"""Current-source daily queue admission; all data and authority are synthetic."""

import copy
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
from chem_compute_core.authorization import AuthorizationTicketModel
from test_ml_ranking_mcp import _call, ranking_arguments  # noqa: F401
from test_ml_training_preview_mcp import input_request  # noqa: F401

from chem_compute_core import SqliteQueueConsumer, read_sqlite_queue_tasks


@pytest.fixture
def admission_arguments(tmp_path, ranking_arguments, monkeypatch):  # noqa: F811
    evidence = tmp_path.parent / f"{tmp_path.name}-evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_arguments)
    assert ranked["result_status"] == "ok", ranked
    result = ranked["result"]
    return {
        "ranking_request": ranking_arguments,
        "snapshot_sha256": result["snapshot_sha256"],
        "proposal_id": result["snapshot"]["bridge"]["campaign_task_proposals"][0]["proposal_id"],
        "queue_database_path": str(tmp_path / "queue.sqlite3"),
        "campaign_id": "campaign.synthetic",
        "graph_id": "graph.synthetic",
        "engine_family": "vasp",
        "runner_profile_ref": "runner.synthetic",
        "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
    }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_daily_admission_persists_candidate_with_enqueue_only_authority(
    tmp_path, admission_arguments, monkeypatch, mode
):
    monkeypatch.setattr(
        load_mcp_module('mcp_router_call'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_invocation'), "_ensure_controlled_authority", lambda *a: pytest.fail("research gate")
    )
    admission_arguments["ranking_request"]["evaluation_request"]["input_preview"][
        "execution_mode"
    ] = mode
    ranking = _call(
        tmp_path, "ml_train_rank_candidates", admission_arguments["ranking_request"], mode=mode
    )
    admission_arguments["snapshot_sha256"] = ranking["result"]["snapshot_sha256"]
    returned = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments, mode=mode)
    assert returned["result_status"] == "ok", json.dumps(returned)
    result = returned["result"]
    task = result["task"]
    assert task["spec"]["task_payload"]["candidate_ref"] == "candidate.b"
    assert task["spec"]["decision_package_ref"]["ref_type"] == "operation_request"
    assert result["runner_dispatch_permitted"] is False
    assert result["training_executed"] is False
    assert result["queue_record_verified"] is True
    assert (
        read_sqlite_queue_tasks(
            database_path=admission_arguments["queue_database_path"],
            task_ids=[task["spec"]["task_id"]],
        )[0].model_dump(mode="json")
        == task
    )
    authorized = json.loads(Path(result["authorization_record_path"]).read_text())
    assert authorized["ticket"]["allowed_actions"] == ["queue.enqueue"]
    assert authorized["evaluation"]["gate"]["status"] == "pass"
    ticket = AuthorizationTicketModel.model_validate(authorized["ticket"])
    strict_reader = SqliteQueueConsumer(
        database_path=admission_arguments["queue_database_path"],
        skip_authorization=False,
        target_environment="local",
        authorization_ticket_resolver=lambda ref: ticket,
    )
    assert strict_reader.get_ready_tasks() == ()
    with pytest.raises(ValueError, match="action_not_authorized"):
        strict_reader.claim_ready_task(task_id=task["spec"]["task_id"], claim_id="claim.forbidden")
    repeated = _call(tmp_path, "ml_train_enqueue_candidate", result["replay_request"], mode=mode)
    assert repeated["result_status"] == "ok", repeated
    assert repeated["result"]["task"] == task
    assert repeated["result"]["operation_id"] == result["operation_id"]


def _evidence_files():
    return {
        p: p.read_bytes()
        for p in Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]).rglob("*")
        if p.is_file()
    }


@pytest.mark.parametrize(
    "corruption",
    [
        "hash",
        "proposal",
        "source",
        "scope",
        "mode",
        "float_cpu",
        "bool_cpu",
        "negative",
        "missing_budget",
        "injected_skip",
        "injected_ticket",
    ],
)
def test_invalid_request_blocks_before_persistent_writes(tmp_path, admission_arguments, corruption):
    args = copy.deepcopy(admission_arguments)
    if corruption == "hash":
        args["snapshot_sha256"] = "0" * 64
    elif corruption == "proposal":
        args["proposal_id"] = "unranked.proposal"
    elif corruption == "source":
        source = tmp_path / "labels.csv"
        source.write_text(source.read_text().replace("s1,r1,1,2", "s1,r1,1,9"))
    elif corruption == "scope":
        args["ranking_request"]["evaluation_request"]["input_preview"]["dataset_snapshot"][
            "source_hashes"
        ][0]["source_path"] = str(tmp_path.parent / "outside.csv")
    elif corruption == "mode":
        args["ranking_request"]["evaluation_request"]["input_preview"]["execution_mode"] = (
            "controlled"
        )
    elif corruption == "float_cpu":
        args["resource_hints"]["max_cpus"] = 1.0
    elif corruption == "bool_cpu":
        args["resource_hints"]["max_cpus"] = True
    elif corruption == "negative":
        args["resource_hints"]["max_walltime_minutes"] = -1
    elif corruption == "missing_budget":
        args["resource_hints"].pop("max_cpus")
    elif corruption == "injected_skip":
        args["skip_authorization"] = True
    else:
        args["authorization_ticket"] = {"allowed_actions": ["queue.dispatch"]}
    result = _call(tmp_path, "ml_train_enqueue_candidate", args)
    assert result["result_status"] in {"blocked", "failed"}, result
    assert not Path(args["queue_database_path"]).exists()
    assert _evidence_files() == {}


@pytest.mark.parametrize(
    "kind",
    [
        "outside",
        "relative",
        "traversal",
        "extension",
        "parent_link",
        "database_link",
        "wal_link",
        "shm_link",
        "journal_link",
    ],
)
def test_queue_paths_and_sqlite_sidecars_are_checked_before_write(
    tmp_path, admission_arguments, kind
):
    args = copy.deepcopy(admission_arguments)
    database = Path(args["queue_database_path"])
    if kind == "outside":
        args["queue_database_path"] = str(tmp_path.parent / "outside.sqlite3")
    elif kind == "relative":
        args["queue_database_path"] = "relative.sqlite3"
    elif kind == "traversal":
        args["queue_database_path"] = str(tmp_path / "child" / ".." / "queue.sqlite3")
    elif kind == "extension":
        args["queue_database_path"] = str(tmp_path / "labels.csv")
    elif kind == "parent_link":
        (tmp_path / "linked").symlink_to(tmp_path.parent, target_is_directory=True)
        args["queue_database_path"] = str(tmp_path / "linked" / "queue.sqlite3")
    else:
        suffix = {
            "database_link": "",
            "wal_link": "-wal",
            "shm_link": "-shm",
            "journal_link": "-journal",
        }[kind]
        Path(str(database) + suffix).symlink_to(tmp_path / "labels.csv")
    before = (tmp_path / "labels.csv").read_bytes()
    returned = _call(tmp_path, "ml_train_enqueue_candidate", args)
    assert returned["result_status"] == "blocked", returned
    assert (tmp_path / "labels.csv").read_bytes() == before
    assert _evidence_files() == {}


@pytest.mark.parametrize("kind", ["text", "unrelated_sqlite"])
def test_existing_unrelated_files_are_never_initialized_as_queues(
    tmp_path, admission_arguments, kind
):
    database = Path(admission_arguments["queue_database_path"])
    if kind == "text":
        database.write_bytes(b"unrelated user data")
    else:
        with sqlite3.connect(database) as conn:
            conn.execute("CREATE TABLE user_data (value text)")
            conn.execute("INSERT INTO user_data VALUES ('preserve')")
    before = database.read_bytes()
    returned = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert returned["result_status"] == "blocked", returned
    assert database.read_bytes() == before
    assert _evidence_files() == {}


@pytest.mark.parametrize("kind", ["unset", "source_root", "missing", "relative", "link"])
def test_external_evidence_root_is_required_before_queue_write(
    tmp_path, admission_arguments, monkeypatch, kind
):
    if kind == "unset":
        monkeypatch.delenv("CHEM_COMPUTE_EVIDENCE_ROOT")
    else:
        from _mcp_test_helpers import ROOT

        value = {
            "source_root": str(ROOT),
            "missing": str(tmp_path / "missing-evidence"),
            "relative": "relative-evidence",
        }.get(kind)
        if kind == "link":
            linked = tmp_path / "linked-evidence"
            linked.symlink_to(
                Path(os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"]), target_is_directory=True
            )
            value = str(linked)
        monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", value)
    returned = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert returned["result_status"] == "blocked", returned
    assert returned["result"]["queue_write_attempted"] is False
    assert not Path(admission_arguments["queue_database_path"]).exists()


@pytest.mark.parametrize("drift", ["runner_profile_ref", "resource_hints", "graph_id"])
def test_saved_task_identity_drift_is_rejected_without_more_evidence(
    tmp_path, admission_arguments, drift
):
    first = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert first["result_status"] == "ok", first
    before = _evidence_files()
    changed = copy.deepcopy(admission_arguments)
    changed[drift] = (
        {"max_cpus": 2, "max_walltime_minutes": 5} if drift == "resource_hints" else "other"
    )
    rejected = _call(tmp_path, "ml_train_enqueue_candidate", changed)
    assert rejected["result_status"] == "blocked", rejected
    assert rejected["result"]["persistence_attempted"] is False
    assert _evidence_files() == before
    task = read_sqlite_queue_tasks(
        database_path=changed["queue_database_path"],
        task_ids=[first["result"]["task"]["spec"]["task_id"]],
    )[0]
    assert task.model_dump(mode="json") == first["result"]["task"]


@pytest.mark.parametrize(
    "failure", ["intent", "authorized", "enqueue_after_write", "outcome", "outcome_after_write"]
)
def test_retry_recovers_after_failure_at_each_publication_boundary(
    tmp_path, admission_arguments, monkeypatch, failure
):
    load_chem_mcp_server()
    from servers import ml_queue_admission as adapter

    original_publish = adapter._publish
    original_enqueue = SqliteQueueConsumer.enqueue_task
    fired = False

    def fail_publish(root, path, payload):
        nonlocal fired
        matching = (
            (failure == "intent" and path.name == "intent.json")
            or (failure == "authorized" and path.name.endswith(".authorized.json"))
            or (failure.startswith("outcome") and path.name.endswith(".outcome.json"))
        )
        if matching and not fired:
            fired = True
            if failure == "outcome_after_write":
                original_publish(root, path, payload)
            raise OSError("synthetic publication interruption")
        original_publish(root, path, payload)

    def fail_enqueue(self, spec):
        nonlocal fired
        task = original_enqueue(self, spec)
        if failure == "enqueue_after_write" and not fired:
            fired = True
            raise OSError("synthetic interruption after queue commit")
        return task

    monkeypatch.setattr(adapter, "_publish", fail_publish)
    monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", fail_enqueue)
    failed = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert failed["result_status"] == "blocked", failed
    assert failed["result"]["persistence_attempted"] is True
    assert failed["result"]["side_effects_executed"] is None
    assert fired
    monkeypatch.setattr(adapter, "_publish", original_publish)
    monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", original_enqueue)
    recovered = _call(tmp_path, "ml_train_enqueue_candidate", failed["result"]["replay_request"])
    assert recovered["result_status"] == "ok", recovered
    assert recovered["result"]["operation_id"] == failed["result"]["operation_id"]
    tasks = read_sqlite_queue_tasks(
        database_path=admission_arguments["queue_database_path"],
        task_ids=[recovered["result"]["task"]["spec"]["task_id"]],
    )
    assert len(tasks) == 1


def test_authorized_evidence_is_complete_before_queue_insert(
    tmp_path, admission_arguments, monkeypatch
):
    original = SqliteQueueConsumer.enqueue_task

    def inspect_enqueue(self, spec):
        assert self._authorization._skip is False
        files = _evidence_files()
        authorized = [
            json.loads(raw) for path, raw in files.items() if path.name.endswith(".authorized.json")
        ]
        assert len(authorized) == 1
        assert authorized[0]["ticket"]["authorization_ticket_id"] == spec.authorization_ref.ref_id
        assert authorized[0]["evaluation"]["receipt"]["authorization_status"] == "approved"
        return original(self, spec)

    monkeypatch.setattr(SqliteQueueConsumer, "enqueue_task", inspect_enqueue)
    result = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert result["result_status"] == "ok", result


def test_two_concurrent_daily_calls_share_one_task(tmp_path, admission_arguments):
    # Load/validate schemas before the test threads enter the already initialized router.
    load_chem_mcp_server().build_tools("ml-train")
    with ThreadPoolExecutor(max_workers=2) as pool:
        returned = list(
            pool.map(
                lambda _: _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments),
                range(2),
            )
        )
    assert all(r["result_status"] == "ok" for r in returned), json.dumps(returned)
    assert returned[0]["result"]["task"] == returned[1]["result"]["task"]
    assert returned[0]["result"]["operation_id"] == returned[1]["result"]["operation_id"]


def test_new_source_process_replays_saved_admission(tmp_path, admission_arguments):
    initial = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert initial["result_status"] == "ok", initial
    process = start_mcp_server("ml-train", env_overrides={"CHEM_COMPUTE_EXECUTION_MODE": "assist"})
    try:
        initialize_mcp(process)
        replayed = call_mcp_tool(
            process, "ml_train_enqueue_candidate", initial["result"]["replay_request"], request_id=7
        )
        assert replayed["status"] == "ok", replayed
        assert replayed["task"] == initial["result"]["task"]
        assert replayed["operation_id"] == initial["result"]["operation_id"]
    finally:
        process.terminate()
        process.wait(timeout=10)


def test_discovery_publishes_strict_local_write_contract():
    spec = load_chem_mcp_server().build_tools("ml-train")["ml_train_enqueue_candidate"]
    assert spec.annotations["readOnlyHint"] is False
    assert spec.annotations["idempotentHint"] is True
    assert spec.input_schema["additionalProperties"] is False
    assert "project_root" in spec.input_schema["required"]
    assert "resource_hints" in spec.input_schema["required"]
    assert "snapshot_sha256" in spec.input_schema["required"]
    assert "decision_context" not in spec.input_schema["properties"]
    assert "skip_authorization" not in spec.input_schema["properties"]


def test_null_scope_retains_original_project_only_operation_identity(tmp_path, admission_arguments):
    first = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert first["result_status"] == "ok", first
    null_scope = copy.deepcopy(admission_arguments)
    null_scope["ranking_request"]["artifact_read_root"] = None
    restored = _call(tmp_path, "ml_train_enqueue_candidate", null_scope)
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["operation_id"] == first["result"]["operation_id"]
    assert restored["result"]["task"] == first["result"]["task"]
    assert "artifact_read_root" not in restored["result"]["replay_request"]["ranking_request"]


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_orphan_sqlite_sidecars_are_preserved(tmp_path, admission_arguments, suffix):
    sidecar = Path(admission_arguments["queue_database_path"] + suffix)
    sidecar.write_bytes(b"orphan user file, preserve")
    rejected = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert rejected["result_status"] == "blocked", rejected
    assert sidecar.read_bytes() == b"orphan user file, preserve"
    assert not Path(admission_arguments["queue_database_path"]).exists()
    assert _evidence_files() == {}


@pytest.mark.parametrize("drift", [None, "model", "predictions"])
def test_imported_prediction_lineage_is_revalidated_at_admission(tmp_path, monkeypatch, drift):
    from test_ml_candidate_predictions_mcp import FIXTURE

    evidence = tmp_path.parent / f"{tmp_path.name}-evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    request, _, daily = FIXTURE["candidate_case"](tmp_path)
    bridge, training = FIXTURE["ranking_request"](request, daily)
    bridge.pop("training_preview")
    ranking_request = {"request": bridge, "evaluation_request": training}
    ranked = _call(tmp_path, "ml_train_rank_candidates", ranking_request)
    assert ranked["result_status"] == "ok", ranked
    snapshot = ranked["result"]["snapshot"]
    proposal = snapshot["bridge"]["campaign_task_proposals"][0]
    args = {
        "ranking_request": ranking_request,
        "snapshot_sha256": ranked["result"]["snapshot_sha256"],
        "proposal_id": proposal["proposal_id"],
        "queue_database_path": str(tmp_path / "queue.sqlite3"),
        "campaign_id": "campaign.imported",
        "graph_id": "graph.imported",
        "engine_family": "vasp",
        "runner_profile_ref": "runner.synthetic",
        "resource_hints": {"max_cpus": 1, "max_walltime_minutes": 5},
    }
    from servers import ml_train

    monkeypatch.setattr(ml_train, "run_process", lambda **kwargs: pytest.fail("process launched"))
    if drift == "model":
        Path(request["evaluation_receipt"]["request"]["model_artifact"]["uri"]).write_bytes(
            b"changed opaque model"
        )
    elif drift == "predictions":
        Path(request["prediction_artifact"]["uri"]).write_text("{}")
    admitted = _call(tmp_path, "ml_train_enqueue_candidate", args)
    if drift:
        assert admitted["result_status"] == "blocked", admitted
        assert not Path(args["queue_database_path"]).exists()
        assert _evidence_files() == {}
    else:
        assert admitted["result_status"] == "ok", admitted
        payload = admitted["result"]["task"]["spec"]["task_payload"]
        assert payload["prediction_provenance"] == proposal["prediction_provenance"]
        assert payload["prediction_provenance_sha256"] == proposal["prediction_provenance_sha256"]
        assert admitted["result"]["uncertainty_calibrated"] is False
        assert admitted["result"]["model_execution_verified"] is False


def test_another_candidate_can_share_existing_valid_queue(tmp_path, admission_arguments):
    first = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert first["result_status"] == "ok", first
    ranked = _call(tmp_path, "ml_train_rank_candidates", admission_arguments["ranking_request"])
    another = copy.deepcopy(admission_arguments)
    another["proposal_id"] = ranked["result"]["snapshot"]["bridge"]["campaign_task_proposals"][1][
        "proposal_id"
    ]
    second = _call(tmp_path, "ml_train_enqueue_candidate", another)
    assert second["result_status"] == "ok", second
    ids = [first["result"]["task"]["spec"]["task_id"], second["result"]["task"]["spec"]["task_id"]]
    assert len(set(ids)) == 2
    tasks = read_sqlite_queue_tasks(database_path=another["queue_database_path"], task_ids=ids)
    assert {task.spec.task_payload["candidate_ref"] for task in tasks} == {
        "candidate.b",
        "candidate.c",
    }


def test_conflicting_intent_is_preserved_and_blocks_queue_reuse(tmp_path, admission_arguments):
    first = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert first["result_status"] == "ok", first
    intent = Path(first["result"]["intent_path"])
    intent.write_text("conflicting user content")
    before = _evidence_files()
    task = first["result"]["task"]
    repeated = _call(tmp_path, "ml_train_enqueue_candidate", admission_arguments)
    assert repeated["result_status"] == "blocked", repeated
    assert repeated["result"]["queue_write_attempted"] is False
    assert _evidence_files() == before
    assert (
        read_sqlite_queue_tasks(
            database_path=admission_arguments["queue_database_path"],
            task_ids=[task["spec"]["task_id"]],
        )[0].model_dump(mode="json")
        == task
    )


def test_controlled_mode_cannot_fall_through_to_daily_local_authority(
    tmp_path, admission_arguments
):
    from chem_compute_core.execution_mode import execution_mode_scope

    load_chem_mcp_server()
    from servers.ml_queue_admission import ml_train_enqueue_candidate

    with execution_mode_scope("controlled"):
        rejected = ml_train_enqueue_candidate(
            {"project_root": str(tmp_path), **admission_arguments}
        )
    assert rejected["status"] == "BLOCK"
    assert rejected["persistence_attempted"] is False
    assert not Path(admission_arguments["queue_database_path"]).exists()
    assert _evidence_files() == {}
