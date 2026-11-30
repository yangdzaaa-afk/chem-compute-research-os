from __future__ import annotations

import json
import os
import uuid
from copy import deepcopy
from pathlib import Path

import pytest
from test_project_task_continuation import task_tool

pytest_plugins = ["test_daily_project_flow"]


@pytest.fixture(params=["sqlite", "postgresql"])
def database_project(project, request, monkeypatch):
    server, arguments, evidence = project
    dsn = os.environ.get("CHEM_COMPUTE_TEST_DURABLE_STATE_DSN")
    if request.param == "postgresql":
        if not dsn:
            pytest.skip("PostgreSQL test DSN not configured")
        schema = "test_task_records_" + uuid.uuid4().hex[:12]
        monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", dsn)
        monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_SCHEMA", schema)
    else:
        monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    yield server, arguments, evidence
    if request.param == "postgresql":
        import psycopg

        with psycopg.connect(dsn) as connection:
            connection.execute(f"drop schema if exists {schema} cascade")


def history(arguments):
    import project_tasks as tasks

    return tasks._task_authority_store(arguments, read_only=True).read_history(
        tasks._task_authority_key(arguments)
    )


def test_database_restores_context_and_receipts_without_event_files(database_project):
    _, arguments, evidence = database_project
    import project_tasks as tasks

    arguments = {**arguments, "parameters": {"ENCUT": 520}, "resources": {"ntasks": 4}}
    plan = {"script_sha256": "a" * 64, "script": "#!/bin/bash\n", "input_files": ["INCAR"]}
    prepared = tasks.save_task_event(
        arguments,
        action="prepare",
        result={
            "status": "prepared",
            "preparation_plan": plan,
        },
    )
    tasks.save_task_event(
        arguments,
        action="submit",
        result={
            "status": "submitted",
            "job_id": "123",
            "submit_executed": True,
            "submission_receipt": {"stdout": "Submitted batch job 123"},
        },
    )
    restored, record = tasks.hydrate_task(
        {
            "project_root": arguments["project_root"],
            "task_id": arguments["task_id"],
        }
    )
    assert restored["parameters"] == {"ENCUT": 520}
    assert restored["resources"] == {"ntasks": 4}
    assert restored["_project_preparation_plan"] == plan
    assert record["operation_results"]["submit"]["submission_receipt"]["stdout"].endswith("123")
    assert tasks.read_task_record(prepared, arguments)["status"] == "prepared"
    assert not list(evidence.rglob("*.json"))


def test_unchanged_queries_and_repeated_blocks_do_not_append_events(database_project):
    _, arguments, evidence = database_project
    import project_tasks as tasks

    tasks.save_task_event(arguments, action="status", result={"status": "running", "job_id": "123"})
    for index in range(12):
        tasks.save_task_event(
            arguments,
            action="status",
            result={
                "status": "running",
                "job_id": "123",
                "observed_at": index,
            },
        )
    assert len(history(arguments)) == 1
    assert tasks.latest_task(arguments)["last_observation"]["observed_at"] == 11
    blocked = {"status": "blocked", "blockers": ["missing_input"]}
    for _ in range(5):
        tasks.save_task_event(arguments, action="prepare", result=blocked)
    assert len(history(arguments)) == 2
    assert tasks.latest_task(arguments)["repeat_count"] == 5
    assert not list(evidence.rglob("*.json"))


def test_changes_and_actual_attempts_remain_distinct_and_compact(database_project):
    _, arguments, _ = database_project
    import project_tasks as tasks

    identity = {"INCAR": {"sha256": "a" * 64, "text": "x" * 10000}}
    tasks.save_task_event(
        arguments, action="prepare", result={"status": "prepared", "input_identity": identity}
    )
    tasks.save_task_event(
        {**arguments, "resources": {"ntasks": 8}}, action="prepare", result={"status": "prepared"}
    )
    for _ in range(2):
        tasks.save_task_event(
            arguments,
            action="submit",
            result={
                "status": "failed",
                "submission_attempted": True,
                "blockers": ["same_failure"],
            },
        )
    events = history(arguments)
    assert len(events) == 4
    assert "x" * 10000 not in json.dumps(events[-1].payload)
    assert events[-1].payload["event_id"] != events[-2].payload["event_id"]


def test_notes_and_explicit_export_share_the_task(database_project, tmp_path):
    server, arguments, _ = database_project
    import project_tasks as tasks

    tasks.save_task_event(arguments, action="status", result={"status": "running"})
    listing = task_tool(server, "tasks", lambda **_: pytest.fail("no remote call"))
    note = listing(
        {
            **arguments,
            "view": "annotate",
            "note": "geometry checked",
            "evidence_refs": ["artifact:abc"],
        }
    )
    assert note["task_record_ref"].startswith("chem-task://")
    assert "task_record_path" not in note
    assert (
        next(iter(tasks.latest_task(arguments)["supplements"].values()))["note"]
        == "geometry checked"
    )
    destination = tmp_path / "requested-export.json"
    exported = listing({**arguments, "view": "export", "export_path": str(destination)})
    assert Path(exported["task_record_path"]).is_file()
    assert json.loads(destination.read_text())["task_id"] == arguments["task_id"]


def test_monitor_polling_restart_acknowledgement_and_snapshot(database_project, monkeypatch):
    _, arguments, _ = database_project
    import project_background as background
    from servers.authorization import configured_authorization_context
    from test_project_background import monitor_state, snapshot

    context = configured_authorization_context(arguments)
    directory = Path(context["evidence_root"]) / "background-monitors" / "monitor.test"
    directory.mkdir(parents=True)
    state = monitor_state(stall_after=1000)
    state["project_root"] = arguments["project_root"]
    background._atomic_json(directory / "state.json", state)
    for _ in range(6):
        state = background.monitor_tick(directory, state, lambda _: snapshot())
        background._atomic_json(directory / "state.json", state)
        background._write_heartbeat(directory, state)
    assert not list(directory.glob("*.json"))
    events_before = background._load_events(directory)
    assert len(events_before) <= 1
    observed = snapshot(job_state="COMPLETED")
    state = background.monitor_tick(directory, state, lambda _: observed)
    background._atomic_json(directory / "state.json", state)
    event = next(
        item for item in background._load_events(directory) if item["event_type"] == "terminal"
    )
    import monitor_storage
    import project_monitor_control
    import project_monitor_process
    import project_monitor_registration

    for consumer in (project_monitor_control, project_monitor_process, project_monitor_registration):
        monkeypatch.setattr(consumer, "_worker_is_alive", lambda _: True)
    base = {"project_root": arguments["project_root"], "monitor_id": "monitor.test"}
    evidence = background.background_monitor_control(
        {**base, "action": "snapshot", "event_id": event["event_id"]}
    )
    assert evidence["snapshot"] == observed
    background.background_monitor_control(
        {**base, "action": "acknowledge", "event_ids": [event["event_id"]]}
    )
    # Re-open the database and reload state as a fresh process would.
    assert background._read_state(directory)["poll_count"] == 7
    restored = background._load_events(directory)
    assert next(item for item in restored if item["event_id"] == event["event_id"])["handled"]
    assert not list(directory.glob("*.json*"))
    key = monitor_storage.prefix(directory)
    from chem_compute_core.durable_state import DurableStateKey

    backend = monitor_storage.store(directory)
    assert (
        backend.read_history(
            DurableStateKey(scope=monitor_storage.SCOPE, entity_id=key + "state.json")
        )
        == []
    )


def test_legacy_import_is_idempotent_and_restores_without_originals(database_project, tmp_path):
    server, arguments, _ = database_project
    import hashlib

    import project_tasks as tasks
    from task_record_migration import import_document, import_task_events, read_imported_document

    paths = []
    for index, status in enumerate(("submitted", "running"), 1):
        record = {
            "project_root": arguments["project_root"],
            "task_id": arguments["task_id"],
            "project_root_sha256": hashlib.sha256(arguments["project_root"].encode()).hexdigest(),
            "event_id": str(index) * 32,
            "recorded_at_ns": index,
            "action": "status",
            "status": status,
            "context": {
                "engine": "vasp",
                "target": arguments["target"],
                "parameters": {"ENCUT": 520},
            },
            "job_ids": ["123"],
            "preparation_plan": {"script_sha256": "a" * 64},
        }
        path = tmp_path / f"{index:020d}-{record['event_id']}.json"
        path.write_text(json.dumps(record))
        paths.append(path)
    first = import_task_events(arguments, paths)
    assert first["imported"] == 2
    assert import_task_events(arguments, paths)["imported"] == 0
    receipt = import_document(arguments, paths[0], task_ids=[arguments["task_id"]])
    key = tasks._task_authority_key(arguments)
    backend = tasks._task_authority_store(arguments)
    authority = backend.read(key)
    compact_payload = deepcopy(authority.payload)
    compact_payload.pop("record")
    from chem_compute_core.durable_state import DurableStateWriteRequest

    backend.compare_and_set(
        DurableStateWriteRequest(
            key=key,
            schema_ref=authority.schema_ref,
            expected_revision=authority.revision,
            payload=compact_payload,
            recorded_at=authority.recorded_at,
        ),
        retain_history=False,
    )
    raw = paths[0].read_bytes()
    for path in paths:
        path.unlink()
    restored, current = tasks.hydrate_task(arguments)
    assert restored["parameters"]["ENCUT"] == 520
    assert current["job_ids"] == ["123"]
    assert current["status"] == "running"
    assert read_imported_document(arguments, receipt["record_ref"]) == raw
    old = tasks.read_task_record(
        "chem-task://"
        + current["project_root_sha256"]
        + "/"
        + arguments["task_id"]
        + "/"
        + "1" * 32,
        arguments,
    )
    assert old["status"] == "submitted"
    assert tasks.read_task_record(str(paths[0]), arguments)["event_id"] == "1" * 32
    listing = task_tool(server, "tasks", lambda **_: pytest.fail("no remote call"))
    full = listing({**arguments, "view": "full"})
    assert receipt["record_ref"] in {row["record_ref"] for row in full["related_records"]}
    document = listing({**arguments, "record_ref": receipt["record_ref"]})
    assert document["record"]["event_id"] == "1" * 32
    changed = tasks.save_task_event(
        arguments, action="status", result={"status": "completed", "job_id": "123"}
    )
    tasks.save_task_event(
        arguments, action="supplement", result={"status": "completed", "note": "checked"}
    )
    recovered_event = tasks.read_task_record(changed, arguments)
    assert recovered_event["status"] == "completed"
    assert recovered_event["context"]["parameters"]["ENCUT"] == 520
    assert recovered_event["preparation_plan"]["script_sha256"] == "a" * 64


def test_migrated_event_normalizes_same_directory_project_alias(database_project, tmp_path):
    _, arguments, _ = database_project
    import hashlib

    import project_tasks as tasks
    from task_record_migration import import_task_events

    project = Path(arguments["project_root"])
    alias = project.with_name(project.name + "-alias")
    alias.symlink_to(project, target_is_directory=True)
    paths = []
    for index in (1, 2):
        record = {
            "project_root": str(alias),
            "project_root_sha256": hashlib.sha256(str(alias).encode()).hexdigest(),
            "task_id": arguments["task_id"],
            "event_id": str(index) * 32,
            "recorded_at_ns": index,
            "action": "status",
            "status": "running",
            "context": {"engine": "vasp"},
            "job_ids": ["123"],
        }
        path = tmp_path / f"{index:020d}-{record['event_id']}.json"
        path.write_text(json.dumps(record))
        paths.append(path)
    import_task_events(arguments, paths)
    for path in paths:
        path.unlink()
    root_sha256 = hashlib.sha256(str(project).encode()).hexdigest()
    reference = f"chem-task://{root_sha256}/{arguments['task_id']}/{'1' * 32}"
    for source in (reference, str(paths[0])):
        restored = tasks.read_task_record(source, arguments)
        assert restored["project_root"] == str(project)
        assert restored["project_root_sha256"] == root_sha256
