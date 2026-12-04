"""Queued fixed states publish exact inputs locally, without claiming or running."""

from __future__ import annotations

import copy
import hashlib
import json
import os
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.durable_state import durable_state_payload_sha256 as sha
from test_daily_vasp_publication_mcp import publication_case as publication_case
from test_ml_candidate_predictions_mcp import _call
from test_ml_collected_feedback_mcp import _mutate_task
from test_ml_state_plan_mcp import state_plan_request
from test_ml_vasp_preparation_mcp import preparation_case as preparation_case

from chem_compute_core import read_sqlite_queue_tasks


@pytest.fixture
def queued_publication(tmp_path, preparation_case, publication_case):
    mode = preparation_case["snapshot"]["request"]["training_preview"]["execution_mode"]
    for value in preparation_case["structure_requests"].values():
        for field in ["potcar_policy", "potcar_content_sha256", "potcar_byte_length"]:
            value[field] = copy.deepcopy(publication_case["receipt"]["request"][field])
    planned = _call(
        tmp_path,
        "ml_train_plan_vasp_states",
        state_plan_request(tmp_path, preparation_case, mode),
        mode,
    )
    assert planned["result_status"] == "ok", planned
    admission = {
        "plan_request": {
            k: v for k, v in planned["result"]["replay_request"].items() if k != "project_root"
        }
    }
    queued = _call(tmp_path, "ml_train_enqueue_vasp_states", admission, mode)
    assert queued["result_status"] == "ok", queued
    spec = queued["result"]["tasks"][0]["spec"]
    return {
        "admission_request": admission,
        "task_id": spec["task_id"],
        "task_spec_sha256": sha(spec),
        "workdir": str(tmp_path / "published-state"),
        "potcar_component_paths": publication_case["potcar_component_paths"],
    }


def _queue(arguments):
    return arguments["admission_request"]["plan_request"]["preparation_request"][
        "queue_database_path"
    ]


def _records(arguments):
    ids = [
        s["task_id"]
        for s in arguments["admission_request"]["plan_request"]["expected_plan"]["task_specs"]
    ]
    return [
        r.model_dump(mode="json")
        for r in read_sqlite_queue_tasks(database_path=_queue(arguments), task_ids=ids)
    ]


@pytest.mark.parametrize("preparation_case", ["assist", "reproducible"], indirect=True)
def test_queued_state_publishes_its_own_fixed_inputs(tmp_path, queued_publication):
    mode = queued_publication["admission_request"]["plan_request"]["preparation_request"][
        "snapshot"
    ]["request"]["training_preview"]["execution_mode"]
    before = _records(queued_publication)
    response = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication, mode)
    assert response["result_status"] == "ok", response
    result = response["result"]
    assert result["filesystem_materialized"] and result["queue_binding_verified"]
    assert not result["queue_mutation_performed"] and not result["runner_dispatch_permitted"]
    assert not result["execution_permitted"]
    binding = result["binding"]
    spec = next(r["spec"] for r in before if r["spec"]["task_id"] == queued_publication["task_id"])
    assert binding["task_spec"] == spec
    assert binding["task_spec_sha256"] == sha(spec)
    receipt = spec["task_payload"]["prepared_input"]["render_receipt"]
    assert binding["publication_request"]["receipt"] == receipt
    target = Path(queued_publication["workdir"])
    for item in receipt["rendered_files"]:
        assert (target / item["relative_path"]).read_bytes() == item["content"].encode()
    potcar = b"".join(Path(p).read_bytes() for p in queued_publication["potcar_component_paths"])
    assert (target / "POTCAR").read_bytes() == potcar
    assert potcar.decode() not in json.dumps(result)
    assert json.loads(Path(result["binding_path"]).read_text()) == binding
    assert (
        hashlib.sha256(Path(result["binding_path"]).read_bytes()).hexdigest()
        == result["binding_sha256"]
    )
    assert _records(queued_publication) == before
    facts = {
        p.name: (p.read_bytes(), p.stat().st_ino, p.stat().st_mtime_ns) for p in target.iterdir()
    }
    replay = _call(tmp_path, "ml_train_publish_vasp_state", result["replay_request"], mode)
    assert replay["result_status"] == "ok", replay
    assert replay["result"]["binding"] == binding
    assert not replay["result"]["side_effects_executed"]
    assert facts == {
        p.name: (p.read_bytes(), p.stat().st_ino, p.stat().st_mtime_ns) for p in target.iterdir()
    }
    assert _records(queued_publication) == before


@pytest.mark.parametrize(
    "change",
    [
        "task",
        "digest",
        "queued_input",
        "queued_authority",
        "later_spec",
        "missing",
        "plan",
        "source",
        "injected",
    ],
)
def test_state_or_source_mismatch_cannot_publish(tmp_path, queued_publication, change):
    arguments = copy.deepcopy(queued_publication)
    task_id = arguments["task_id"]
    if change == "task":
        arguments["task_id"] = _records(arguments)[1]["spec"]["task_id"]
    elif change == "digest":
        arguments["task_spec_sha256"] = "0" * 64
    elif change in {"queued_input", "queued_authority", "later_spec"}:
        if change == "later_spec":
            task_id = _records(arguments)[1]["spec"]["task_id"]

        def mutate(record):
            if change == "queued_input":
                record["spec"]["task_payload"]["prepared_input"]["receipt_sha256"] = "0" * 64
            elif change == "queued_authority":
                record["spec"]["authorization_ref"]["ref_id"] = "auth.forged"
            else:
                record["spec"]["resource_hints"]["max_cpus"] += 1

        _mutate_task(_queue(arguments), task_id, mutate)
        selected = next(
            r["spec"] for r in _records(arguments) if r["spec"]["task_id"] == arguments["task_id"]
        )
        arguments["task_spec_sha256"] = sha(selected)
    elif change == "missing":
        with sqlite3.connect(_queue(arguments)) as connection:
            connection.execute(
                "DELETE FROM queue_tasks WHERE task_id=?",
                (_records(arguments)[1]["spec"]["task_id"],),
            )
    elif change == "plan":
        plan = arguments["admission_request"]["plan_request"]
        plan["expected_plan"]["task_specs"][0]["task_payload"]["state_ref"] += ".changed"
        plan["expected_plan_sha256"] = sha(plan["expected_plan"])
    elif change == "source":
        pool = arguments["admission_request"]["plan_request"]["preparation_request"]["snapshot"][
            "request"
        ]["candidate_predictions"]["request"]["pool_artifact"]["uri"]
        Path(pool).write_text("changed original source")
    else:
        arguments["receipt"] = {}
    response = _call(tmp_path, "ml_train_publish_vasp_state", arguments)
    assert response["result_status"] != "ok", response
    assert not Path(arguments["workdir"]).exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("state", "cancelled"),
        ("run_id", "run.unexpected"),
        ("dispatch_claim_id", "claim.unexpected"),
    ],
)
def test_progressed_state_cannot_publish(tmp_path, queued_publication, field, value):
    def progressed(row):
        row[field] = value
        if field == "state":
            row["completed_at"] = row["spec"]["enqueued_at"]
        elif field == "dispatch_claim_id":
            row["dispatch_claimed_at"] = row["spec"]["enqueued_at"]
            row["dispatch_claim_contract_version"] = "chem_compute_core.queue_dispatch_claim.v1"

    _mutate_task(_queue(queued_publication), queued_publication["task_id"], progressed)
    before = _records(queued_publication)
    result = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert result["result_status"] != "ok", result
    assert not Path(queued_publication["workdir"]).exists()
    assert _records(queued_publication) == before


@pytest.mark.parametrize(
    "name", ["candidate-state-inputs.json", "daily-input-publication.json", "POSCAR", "POTCAR"]
)
@pytest.mark.parametrize("kind", ["conflict", "symlink"])
def test_known_conflict_never_publishes_or_overwrites(tmp_path, queued_publication, name, kind):
    directory = Path(queued_publication["workdir"])
    directory.mkdir()
    target = directory / name
    sentinel = tmp_path / "sentinel"
    sentinel.write_bytes(b"preserve unrelated data")
    if kind == "symlink":
        target.symlink_to(sentinel)
    else:
        target.write_bytes(sentinel.read_bytes())
    before = target.lstat()
    result = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert result["result_status"] != "ok", result
    assert {p.name for p in directory.iterdir()} == {name}
    assert target.lstat().st_ino == before.st_ino
    assert target.read_bytes() == sentinel.read_bytes()


@pytest.mark.parametrize("position", range(7))
@pytest.mark.parametrize("after", [False, True])
def test_every_partial_publication_resumes_without_rewriting(
    tmp_path, queued_publication, monkeypatch, position, after
):
    from servers import vasp_input_compiler as vasp

    original = vasp.publish_new_bytes
    count = 0

    def interrupted(path, raw):
        nonlocal count
        selected = count == position
        count += 1
        if selected and not after:
            raise OSError("synthetic interruption before exclusive link")
        result = original(path, raw)
        if selected:
            raise OSError("synthetic interruption after exclusive link")
        return result

    with monkeypatch.context() as context:
        context.setattr(vasp, "publish_new_bytes", interrupted)
        result = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert result["result_status"] != "ok", result
    assert result["result"]["side_effects_may_have_occurred"]
    assert not result["result"]["filesystem_materialized"]
    target = Path(queued_publication["workdir"])
    facts = (
        {p.name: (p.read_bytes(), p.stat().st_ino, p.stat().st_mtime_ns) for p in target.iterdir()}
        if target.exists()
        else {}
    )
    assert len(facts) == position + int(after)
    replay = _call(tmp_path, "ml_train_publish_vasp_state", result["result"]["replay_request"])
    assert replay["result_status"] == "ok", replay
    assert len(list(target.iterdir())) == 7
    for name, value in facts.items():
        path = target / name
        assert (path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns) == value


def test_same_request_concurrency_reuses_the_same_binding(tmp_path, queued_publication):
    with ThreadPoolExecutor(max_workers=3) as pool:
        results = list(
            pool.map(
                lambda _: _call(tmp_path, "ml_train_publish_vasp_state", queued_publication),
                range(3),
            )
        )
    assert all(r["result_status"] == "ok" for r in results), results
    assert len({r["result"]["binding_sha256"] for r in results}) == 1
    assert len(list(Path(queued_publication["workdir"]).iterdir())) == 7


@pytest.mark.parametrize(
    "kind", ["workdir", "binding_hash", "potcar", "component_path", "queue_path"]
)
def test_scope_and_original_sources_are_rechecked(tmp_path, queued_publication, kind):
    arguments = copy.deepcopy(queued_publication)
    if kind == "workdir":
        arguments["workdir"] = str(tmp_path.parent / "outside")
    elif kind == "binding_hash":
        arguments["expected_binding_sha256"] = "0" * 64
    elif kind == "potcar":
        Path(arguments["potcar_component_paths"][0]).write_bytes(b"changed potential")
    elif kind == "component_path":
        arguments["potcar_component_paths"][0] = str(tmp_path.parent / "outside-potential")
    else:
        path = tmp_path / "alias.sqlite"
        path.symlink_to(_queue(arguments))
        arguments["admission_request"]["plan_request"]["preparation_request"][
            "queue_database_path"
        ] = str(path)
    result = _call(tmp_path, "ml_train_publish_vasp_state", arguments)
    assert result["result_status"] != "ok", result
    assert not Path(queued_publication["workdir"]).exists()


def test_task_changing_during_publication_leaves_files_and_explicit_failure(
    tmp_path, queued_publication, monkeypatch
):
    from servers import ml_state_publication as module

    original = module.vasp_input_publish_daily

    def changed(arguments):
        result = original(arguments)
        assert result["status"] == "ok", result
        _mutate_task(
            _queue(queued_publication),
            queued_publication["task_id"],
            lambda row: row.update(state="cancelled"),
        )
        return result

    monkeypatch.setattr(module, "vasp_input_publish_daily", changed)
    result = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert result["result_status"] != "ok", result
    assert result["result"]["side_effects_may_have_occurred"]
    assert not result["result"]["queue_binding_verified"]
    assert len(list(Path(queued_publication["workdir"]).iterdir())) == 6


@pytest.mark.parametrize("partial", [False, True])
def test_new_source_process_recovers_published_state(
    tmp_path, queued_publication, monkeypatch, partial
):
    from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server
    from servers import vasp_input_compiler as vasp

    if partial:
        original = vasp.publish_new_bytes

        def interrupted(path, raw):
            if path.name == "KPOINTS":
                raise OSError("synthetic partial input publication")
            return original(path, raw)

        with monkeypatch.context() as context:
            context.setattr(vasp, "publish_new_bytes", interrupted)
            first = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
        assert first["result_status"] != "ok", first
    else:
        first = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
        assert first["result_status"] == "ok", first
    directory = Path(queued_publication["workdir"])
    before = {
        p.name: (p.read_bytes(), p.stat().st_ino, p.stat().st_mtime_ns) for p in directory.iterdir()
    }
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": os.environ["CHEM_COMPUTE_EVIDENCE_ROOT"],
            "TMPDIR": str(tmp_path),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
    )
    try:
        initialize_mcp(process)
        restored = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {
                "server": "ml-train",
                "tool": "ml_train_publish_vasp_state",
                "arguments": first["result"]["replay_request"],
            },
        )
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert restored["result_status"] == "ok", restored
    assert restored["result"]["binding_sha256"] == first["result"]["binding_sha256"]
    for name, value in before.items():
        path = directory / name
        assert (path.read_bytes(), path.stat().st_ino, path.stat().st_mtime_ns) == value


def test_publication_cannot_enqueue_claim_dispatch_or_run(
    tmp_path, queued_publication, monkeypatch
):
    import subprocess

    from servers import ml_state_publication as module

    from chem_compute_core import SqliteQueueConsumer

    def forbidden(*args, **kwargs):
        raise AssertionError("execution and queue mutation are forbidden")

    for name in ["enqueue_task", "claim_ready_task", "mark_dispatched", "mark_completed"]:
        monkeypatch.setattr(SqliteQueueConsumer, name, forbidden)
    monkeypatch.setattr(subprocess, "Popen", forbidden)
    result = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert result["result_status"] == "ok", result
    monkeypatch.setattr(module, "resolve_project_root", forbidden)
    from chem_compute_core.execution_mode import execution_mode_scope

    with execution_mode_scope("controlled"):
        blocked = module.ml_train_publish_vasp_state({})
    assert blocked["status"] == "BLOCK"


def test_another_state_cannot_reuse_the_same_directory(tmp_path, queued_publication):
    first = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert first["result_status"] == "ok", first
    directory = Path(queued_publication["workdir"])
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    arguments = copy.deepcopy(queued_publication)
    other = _records(arguments)[1]["spec"]
    arguments.update(task_id=other["task_id"], task_spec_sha256=sha(other))
    rejected = _call(tmp_path, "ml_train_publish_vasp_state", arguments)
    assert rejected["result_status"] != "ok", rejected
    assert not rejected["result"]["write_attempted"]
    assert before == {p.name: p.read_bytes() for p in directory.iterdir()}


@pytest.mark.parametrize("name", ["INCAR", "POTCAR", "daily-input-publication.json"])
def test_final_input_drift_cannot_report_a_verified_binding(
    tmp_path, queued_publication, monkeypatch, name
):
    from servers import vasp_input_compiler as vasp

    original = vasp.publish_new_bytes

    def changed(path, raw):
        result = original(path, raw)
        if path.name == "candidate-state-inputs.json":
            target = path.parent / name
            target.write_bytes(b"x" * target.stat().st_size)
        return result

    monkeypatch.setattr(vasp, "publish_new_bytes", changed)
    rejected = _call(tmp_path, "ml_train_publish_vasp_state", queued_publication)
    assert rejected["result_status"] != "ok", rejected
    assert rejected["result"]["side_effects_may_have_occurred"]
    assert not rejected["result"]["queue_binding_verified"]
    assert len(list(Path(queued_publication["workdir"]).iterdir())) == 7
