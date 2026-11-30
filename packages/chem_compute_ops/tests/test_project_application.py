from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from chem_compute_campaign.project_workbench import build_project_engines
from chem_compute_core.stage_response import stage_response_from_payload
from chem_compute_ops.project_application import ProjectApplication
from chem_compute_ops.project_authorization import authorization_create_project_lease
from chem_compute_ops.project_execution import (
    ProjectExecutionRuntime,
    file_identity,
    project_files_lock,
)
from chem_compute_ops.project_task_store import latest_task
from chem_compute_ops.task_record_storage import task_event


@pytest.fixture
def application(tmp_path, monkeypatch):
    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    sources = root / "inputs"
    sources.mkdir()
    (sources / "water.gjf").write_text(
        "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nwater\n\n0 1\n"
        "O 0.0 0.0 0.0\nH 0.0 0.0 0.95\nH 0.9 0.0 -0.3\n\n"
    )
    config = {"backend": "remote", "target": "fixture", "remote_root": "/fixture/project",
              "resources": {"nodes": 1, "ntasks": 1, "mem": "1GB", "partition": "test", "walltime": "00:01:00"}}
    runtime = ProjectExecutionRuntime()
    app = ProjectApplication(root, configuration=config, engines=build_project_engines(runtime))
    return app, runtime, root, evidence


def prepare_gaussian(app, **overrides):
    return app.call("prepare", {"task_id": "water", "engine": "gaussian", "input_file": "inputs/water.gjf",
        "display_name": "水分子_单点", "remote_name": "water_sp", "execute": True, **overrides})


def test_native_prepare_snapshot_history_and_stale_check(application):
    app, _runtime, root, _ = application
    result = prepare_gaussian(app)
    assert result["status"] == "prepared", result
    stage = stage_response_from_payload(result)
    assert stage["source_mode"] == "real.remote"
    assert stage["files_written"] and not stage["scheduler_accepted"]
    assert result["can_submit"] is True
    record = app.task("water")
    bundle = Path(record["preparation_plan"]["local_bundle_dir"])
    assert bundle.parent.name == "03_计算"
    assert (bundle / "water.gjf").read_bytes() == (root / "inputs/water.gjf").read_bytes()
    assert record["input_identity"]["water.gjf"]["sha256"] == file_identity(bundle / "water.gjf")["sha256"]
    assert app.is_protected(str(bundle.relative_to(root)))
    assert not app.is_protected("inputs/water.gjf")
    listing = app.call("tasks", {"view": "full"})
    assert listing["tasks"][0]["can_submit"] is True, listing
    history = app.call("history", {"task_id": "water"})
    assert history["events"] and history["total"] == 1
    (root / "inputs/water.gjf").write_text((root / "inputs/water.gjf").read_text().replace("0.95", "0.96"))
    listing = app.call("tasks", {"view": "full"})
    assert listing["tasks"][0]["check_stale"] is True
    rejected = app.call("submit", {"task_id": "water", "execute": True})
    assert "source_inputs_changed_check_stale" in rejected["blockers"], rejected
    assert not app.task("water").get("submission_uncertain")


def test_protection_snapshot_replays_history_once_and_retains_old_input_paths(application, monkeypatch):
    import chem_compute_ops.project_application as module

    app, _, root, _ = application
    old = {
        "task_id": "water", "event_id": "a" * 32, "recorded_at_ns": 1,
        "action": "prepare", "status": "prepared",
        "input_identity": {"water.gjf": {"sha256": "a" * 64}},
        "context": {"local_bundle_dir": str(root / "03_计算/old")},
    }
    current = {**old, "event_id": "b" * 32, "recorded_at_ns": 2,
        "context": {"local_bundle_dir": str(root / "03_计算/current")}}
    entries = [{"payload": {"task_id": "water", "record": current}}]
    events = [SimpleNamespace(payload=task_event(old, {})),
              SimpleNamespace(payload=task_event(current, old))]
    history_reads = []

    def history(key):
        history_reads.append(key)
        return events

    def forbidden(*args, **kwargs):
        pytest.fail("native history must be replayed once, not fetched again for each event")

    monkeypatch.setattr(module, "read_task_authority_scope", lambda *args, **kwargs: entries)
    monkeypatch.setattr(module, "read_task_record", forbidden)
    monkeypatch.setattr(module, "latest_task", forbidden)
    monkeypatch.setattr(app.durable_store, "read_history", history)
    snapshot = app.protection_snapshot()
    assert len(history_reads) == 1
    for path in ("", "03_计算", "03_计算/old/water.gjf", "03_计算/current"):
        assert snapshot(path), path
    assert not snapshot("inputs/water.gjf")
    assert not snapshot("new.txt")
    assert snapshot("../outside")
    assert len(history_reads) == 1

    entries[0]["payload"]["record"] = {
        **current, "context": {"local_bundle_dir": str(root / "03_计算/new")}}
    assert not snapshot("03_计算/new")
    assert app.is_protected("03_计算/new")
    assert len(history_reads) == 2


def test_protection_snapshot_imports_hash_checked_legacy_event_from_task_directory(application, monkeypatch):
    from copy import deepcopy
    from types import SimpleNamespace

    import chem_compute_ops.project_application as app_module
    import chem_compute_ops.project_task_store as task_store
    import chem_compute_ops.task_record_migration as migration
    from chem_compute_ops.project_task_store import (
        _task_authority_key,
        latest_task,
        save_task_event,
    )

    app, _runtime, root, _evidence = application
    bundle = root / "03_计算" / "legacy-bundle"
    bundle.mkdir(parents=True)
    (bundle / "INCAR").write_text("ENCUT = 400\n")
    arguments = {**app.configuration, "task_id": "legacy-event", "local_bundle_dir": str(bundle)}
    save_task_event(
        arguments,
        action="prepare",
        result={
            "status": "prepared",
            "input_identity": {"INCAR": {"sha256": "a" * 64, "bytes": 12}},
        },
    )
    current = latest_task(arguments)
    assert current is not None
    legacy = deepcopy(current)
    legacy["event_id"] = "c" * 32
    legacy["recorded_at_ns"] -= 1
    legacy["context"] = {**legacy["context"], "local_bundle_dir": str(bundle)}
    task_directory = Path(app.authority_context["evidence_root"]) / "daily-tasks" / "legacy-event"
    task_directory.mkdir(parents=True, exist_ok=True)
    legacy_path = task_directory / f"{legacy['recorded_at_ns']:020d}-{legacy['event_id']}.json"
    legacy_path.write_text(json.dumps(legacy), encoding="utf-8")

    compact_event = task_event(current, legacy)
    calls = 0

    def history(_key):
        nonlocal calls
        calls += 1
        return [SimpleNamespace(payload=compact_event)] if calls == 1 else []

    migration_calls = []
    import_task_events = migration.import_task_events
    def migration_spy(*args, **kwargs):
        try:
            result = import_task_events(*args, **kwargs)
        except Exception as exc:
            migration_calls.append(type(exc).__name__ + ":" + str(exc))
            raise
        migration_calls.append(result)
        return result
    monkeypatch.setattr(migration, "import_task_events", migration_spy)
    monkeypatch.setattr(app.durable_store, "read_history", history)
    monkeypatch.setattr(app_module, "_task_authority_store", lambda *_args, **_kwargs: app.durable_store)
    monkeypatch.setattr(task_store, "_task_authority_store", lambda *_args, **_kwargs: app.durable_store)
    monkeypatch.setattr(
        app_module,
        "read_task_authority_scope",
        lambda *_args, **_kwargs: [{"payload": {"task_id": "legacy-event", "record": {**current, "input_identity": {}}}}],
    )

    snapshot = app.protection_snapshot()

    assert migration_calls, (calls, legacy_path, app.authority_context)
    assert snapshot("03_计算/legacy-bundle")
    assert snapshot("03_计算/legacy-bundle/INCAR")
    assert calls >= 2
    assert legacy_path.is_file()
    from chem_compute_core.durable_state import DurableStateKey
    authority_key = _task_authority_key(arguments)
    imported = app.durable_store.read(
        DurableStateKey(scope="daily_task_legacy_event", entity_id=authority_key.entity_id + ":" + legacy["event_id"])
    )
    assert imported is not None
    from chem_compute_ops.project_task_store import read_task_record

    reference = f"chem-task://{legacy['project_root_sha256']}/legacy-event/{legacy['event_id']}"
    assert read_task_record(reference, arguments)["event_id"] == legacy["event_id"]


def test_missing_legacy_event_keeps_listing_readable_and_reports_exact_task_event(application, monkeypatch):
    from copy import deepcopy
    from types import SimpleNamespace

    import chem_compute_ops.project_application as app_module
    from chem_compute_ops.project_task_store import latest_task, save_task_event

    app, _runtime, root, _evidence = application
    bundle = root / "03_计算" / "uncertain-bundle"
    bundle.mkdir(parents=True)
    arguments = {**app.configuration, "task_id": "missing-event", "local_bundle_dir": str(bundle)}
    save_task_event(
        arguments,
        action="prepare",
        result={"status": "prepared", "input_identity": {"INCAR": {"sha256": "a" * 64, "bytes": 1}}},
    )
    current = latest_task(arguments)
    assert current is not None
    missing_id = "d" * 32
    previous = deepcopy(current)
    previous["event_id"] = missing_id
    previous["recorded_at_ns"] -= 1
    event = task_event(current, previous)
    calls = 0

    def history(_key):
        nonlocal calls
        calls += 1
        return [SimpleNamespace(payload=event)] if calls == 1 else []

    monkeypatch.setattr(app.durable_store, "read_history", history)
    monkeypatch.setattr(
        app_module,
        "read_task_authority_scope",
        lambda *_args, **_kwargs: [{"payload": {"task_id": "missing-event", "record": {**current, "input_identity": {}}}}],
    )
    snapshot = app.protection_snapshot()
    assert snapshot("") is True
    assert snapshot("03_计算/uncertain-bundle") is True
    assert snapshot.protection_warnings == [
        {"code": "task_record_missing", "task_id": "missing-event", "event_id": missing_id}
    ]
    calls = 0
    from chem_compute_ops.project_file_store import ProjectFileStore

    files = ProjectFileStore(
        root,
        Path(app.authority_context["evidence_root"]),
        durable_store=app.durable_store,
        is_protected=app.is_protected,
        protection_snapshot=app.protection_snapshot,
    )
    listing = files.get("")
    assert listing["writable"] is False
    assert listing["protection_warnings"] == snapshot.protection_warnings


def test_native_workbench_never_runs_controlled_without_its_existing_gates(application):
    app, _, root, _ = application
    result = prepare_gaussian(app, execution_mode="controlled")
    assert result["status"] == "blocked"
    assert result["blockers"] == ["native_project_workbench_requires_daily_mode"]
    assert not (root / "03_计算").exists()


def test_mcp_uses_same_native_service_and_history(application):
    app, _, root, _ = application
    repo = Path(__file__).resolve().parents[3]
    sys.path.insert(0, str(repo / "tools" / "mcp"))
    import chem_mcp_server
    import project_tasks

    assert project_tasks.latest_task is latest_task
    result = chem_mcp_server.chem_compute_project_prepare({**app.configuration,
        "task_id": "water", "engine": "gaussian", "input_path": "inputs/water.gjf",
        "input_file": "inputs/water.gjf", "display_name": "水分子_单点", "remote_name": "water_sp", "execute": True})
    assert result["status"] == "prepared", result
    assert app.task("water")["event_id"] == result["event_id"]
    history = app.call("history", {"task_id": "water"})
    assert history["total"] == 1
    status = chem_mcp_server.chem_compute_project_status({"project_root": str(root), "task_id": "water", "execute": False})
    assert "indexed_scheduler_job_required" in status["blockers"]


def test_independent_scheduler_resources_and_unknown_identity(application, monkeypatch):
    app, runtime, _, _ = application
    prepare = prepare_gaussian(app)
    assert prepare["status"] == "prepared", prepare
    from chem_compute_ops.project_task_store import save_task_event

    args = {**app.configuration, "task_id": "water"}
    hydrated, _ = app.hydrate(args)
    save_task_event(hydrated, action="submit", result={"status": "submitted", "job_id": "123",
        "scheduler_identity": {"owner": "fixture", "workdir": hydrated["remote_workdir"],
                               "submit_time": "2026-11-27T12:00:00"}})
    workdir = hydrated["remote_workdir"]

    def executor(**values):
        if values["tool_id"].startswith("slurm-scontrol:"):
            return {"status": "completed", "exit_code": 0, "stdout": f"JobId=123 JobState=RUNNING UserId=fixture(1000) WorkDir={workdir} NumCPUs=2 NumNodes=1 RunTime=00:00:04 TimeLimit=00:01:00 Partition=test SubmitTime=2026-11-27T12:00:00"}
        return {"status": "completed", "exit_code": 0, "stdout":
            "JobID|JobIDRaw|State|WorkDir|User|ReqCPUS|AllocCPUS|ReqMem|Partition|Elapsed|Timelimit|Submit|\n"
            f"123|123|RUNNING|{workdir}|fixture|1|2|1Gn|test|00:00:04|00:01:00|2026-11-27T12:00:00|\n"}

    runtime.executor = executor
    observed = app.call("status", {"task_id": "water"})
    assert observed["status"] == "running", observed
    allocated = observed["scheduler_resources"]["123"]["allocated"]
    assert allocated["cpus"] == "2"
    assert observed["scheduler_resources"]["123"]["observed_usage"]["max_rss"] == "Not provided"
    task = app.call("tasks", {"view": "full"})["tasks"][0]
    assert task["scheduler"]["state"] == "RUNNING"
    assert task["scheduler"]["allocated"]["cpus"] == "2"
    runtime.executor = lambda **values: {"status": "failed", "exit_code": 255, "stdout": ""}
    failed = app.call("status", {"task_id": "water"})
    assert failed["status"] == "unknown"
    assert not failed["scheduler_terminal_confirmed"]
    failed_task = app.call("tasks", {"view": "full"})["tasks"][0]
    assert failed_task["scheduler"]["query_status"] == "failed"
    assert failed_task["scheduler"]["diagnostics"]
    assert failed_task["action_reasons"]["submit"]


def test_historical_unbound_job_keeps_observed_facts_without_mutation_actions(application):
    app, runtime, _, _ = application
    prepare_gaussian(app)
    from chem_compute_ops.project_task_store import save_task_event

    hydrated, _ = app.hydrate({**app.configuration, "task_id": "water"})
    save_task_event(hydrated, action="submit", result={"status": "submitted", "job_id": "123"})
    workdir = hydrated["remote_workdir"]

    def executor(**values):
        if values["tool_id"].startswith("slurm-scontrol:"):
            return {"status": "failed", "exit_code": 1, "stdout": "", "stderr": "Invalid job id specified"}
        return {"status": "completed", "exit_code": 0, "stdout":
            "JobID|JobIDRaw|JobName|State|ExitCode|WorkDir|User|AllocCPUS|Elapsed|Submit|End|\n"
            f"123|123|water|OUT_OF_MEMORY|0:125|{workdir}|fixture|52|00:02:06|2026-11-25T14:32:43|2026-11-25T14:34:49|\n"}

    runtime.executor = executor
    observed = app.call("status", {"task_id": "water"})
    assert observed["status"] == "unknown"
    assert observed["scheduler_identity_verified"] is False
    assert observed["scheduler_terminal_confirmed"] is False
    task = app.call("tasks", {"view": "full"})["tasks"][0]
    assert task["scheduler"]["state"] == "OUT_OF_MEMORY"
    assert task["scheduler"]["query_status"] == "unverified"
    assert task["scheduler"]["identity_verified"] is False
    assert task["scheduler"]["allocated"]["cpus"] == "52"
    assert task["scheduler"]["elapsed"] == "00:02:06"
    assert task["scheduler"]["exit_code"] == "0:125"
    assert not set(task["available_actions"]) & {"cancel", "collect", "recover"}
    for action in ("cancel", "collect", "recover"):
        assert "历史记录" in task["action_reasons"][action]


def test_task_listing_formats_native_log_array_for_the_log_view(application):
    app, _, _, _ = application
    prepare_gaussian(app)
    from chem_compute_ops.project_task_store import save_task_event

    hydrated, _ = app.hydrate({**app.configuration, "task_id": "water"})
    files = [{"name": "gaussian.log", "status": "observed", "text": "SCF Done: -75.0\n", "truncated": True},
             {"name": "stderr.log", "status": "missing"}]
    save_task_event(hydrated, action="status", result={"status": "running", "logs": files,
                    "observed_at": "2026-11-28T01:00:00+00:00"})
    logs = app.call("tasks", {"view": "full"})["tasks"][0]["logs"]
    assert "SCF Done: -75.0" in logs["text"]
    assert "stderr.log" in logs["text"] and "文件不存在" in logs["text"]
    assert logs["truncated"] is True
    assert logs["files"] == files
    assert logs["observed_at"] == "2026-11-28T01:00:00+00:00"


def test_large_native_log_frame_uses_bounded_snapshot_without_display_truncation(tmp_path, monkeypatch):
    import shlex
    import subprocess

    from chem_compute_ops.remote_log_tail import build_remote_log_tail_command

    from chem_compute_core import runtime_support
    from chem_compute_ops import project_execution

    root = tmp_path / "run"
    root.mkdir()
    (root / "OUTCAR").write_text("readable output line\n" * 4000)
    names = ["OSZICAR", "OUTCAR", "vasp.out", "vasp.err"]
    command = build_remote_log_tail_command(workdir=str(root), names=names, remote_root=str(tmp_path))
    frame = subprocess.run(shlex.split(command), capture_output=True, text=True, check=True).stdout
    assert len(frame) > 20000
    calls = []

    def snapshot(**kwargs):
        calls.append(kwargs)
        return {"status": "completed", "exit_code": 0, "stdout": frame, "stderr": ""}

    def display_runner(**kwargs):
        return {"status": "completed", "exit_code": 0, "stdout": frame[-20000:],
                "stderr": "", "workdir": str(root)}

    monkeypatch.setattr(runtime_support, "run_process", display_runner)
    monkeypatch.setattr(project_execution, "run_remote_snapshot_process", snapshot)
    monkeypatch.setattr(project_execution, "remote_slurm_monitor_snapshot", lambda args: {
        "jobs": {"lookup_by_job": {}, "errors_by_job": {}, "accounting_by_job": {}}})
    monkeypatch.setattr(project_execution, "latest_task", lambda args: {})
    runtime = ProjectExecutionRuntime()
    result = runtime.observe({"target": "fixture", "job_ids": ["123"], "execute": True,
        "include_logs": True, "remote_workdir": str(root), "remote_root": str(tmp_path)}, names)
    assert len(calls) == 1 and calls[0]["tool_id"] == "project-log-tail"
    outcar = result["logs"][1]
    assert outcar["status"] == "observed" and outcar["truncated"] is True
    assert len(outcar["text"].encode()) == 32768
    assert "readable output line" in outcar["text"]
    assert result["logs"][0]["status"] == "missing"


def test_vasp_logs_survive_empty_progress_and_reach_authority_and_listing(application):
    from chem_compute_ops.project_task_store import save_task_event
    from chem_compute_vasp.project_engine import VaspProjectEngine

    app, runtime, root, evidence = application
    args = {**app.configuration, "engine": "vasp", "task_id": "vasp-log",
            "remote_workdir": "/fixture/project/vasp-log", "workdir": str(root / "03_计算/vasp-log")}
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    text = "OUTCAR real diagnostic line\n" * 1500
    logs = [{"name": "OSZICAR", "status": "observed", "text": "", "truncated": False},
            {"name": "OUTCAR", "status": "observed", "text": text, "truncated": True},
            {"name": "vasp.out", "status": "missing"}, {"name": "vasp.err", "status": "missing"}]
    runtime.observe = lambda arguments, names: {
        "status": "unknown", "scheduler_terminal_confirmed": False,
        "blockers": ["scheduler_submission_identity_not_bound"], "logs": logs,
        "observed_at": "2026-11-28T02:00:00+00:00"}
    app.engines["vasp"] = VaspProjectEngine(runtime)
    result = app.call("logs", {"task_id": "vasp-log"})
    assert result["status"] == "unknown" and result["event_id"]
    assert result["progress"]["electronic_history"] == {
        "status": "unavailable", "reason": "oszicar_empty"}
    task = next(task for task in app.call("tasks", {"view": "full"})["tasks"]
                if task["task_id"] == "vasp-log")
    assert len(task["logs"]["text"]) > 1000
    assert text in task["logs"]["text"]
    assert task["logs"]["source"] == "remote_file_tail"
    assert task["logs"]["files"] == logs
    assert not list(evidence.glob("vasp-log-observation-*"))


def test_submit_uses_existing_stage_and_daily_reservation_once(application):
    app, runtime, _root, _ = application
    lease = authorization_create_project_lease({**app.configuration, "lease_id": "lease.test.native",
        "ttl_seconds": 3600, "resource_budget": "nodes<=1; ntasks<=1; memory<=1GB", "walltime_budget": "00:01:00"})
    app.configuration["project_lease_path"] = lease["lease_path"]
    result = prepare_gaussian(app)
    assert result["status"] == "prepared", result
    record = app.task("water")
    identity = record["input_identity"]
    calls = []

    def executor(**values):
        calls.append(values["tool_id"])
        if values["tool_id"] == "project-owner":
            stdout = "fixture\n"
        elif values["tool_id"] == "sbatch":
            stdout = "123\n"
        else:
            stdout = "\n".join(f"__CHEM_INPUT__\t{name}\t{item['bytes']}\t{item['sha256']}" for name, item in identity.items())
        return {"status": "completed", "exit_code": 0, "stdout": stdout, "stderr": ""}

    runtime.executor = executor
    first = app.call("submit", {"task_id": "water", "execute": True})
    assert first["status"] == "submitted", json.dumps(first, ensure_ascii=False, indent=2)
    assert first["job_id"] == "123"
    stage = stage_response_from_payload(first)
    assert stage["source_mode"] == "real.remote" and stage["scheduler_accepted"]
    assert not stage["execution_completed"] and not stage["scientific_qualification_passed"]
    second = app.call("submit", {"task_id": "water", "execute": True})
    assert second["submission_reused"] is True, second
    assert calls.count("sbatch") == 1
    assert app.task("water")["scheduler_identity"]["owner"] == "fixture"


def test_snapshot_lock_is_same_as_file_store(application):
    app, _, root, _ = application
    expected = Path(app.authority_context["evidence_root"]) / "project-file-revisions" / hashlib.sha256(str(root).encode()).hexdigest() / "project-files"
    assert project_files_lock(app.configuration) == expected


def test_scheduler_job_reuse_is_not_a_completion(application):
    app, runtime, _, _ = application
    prepare_gaussian(app)
    from chem_compute_ops.project_task_store import save_task_event

    args, _ = app.hydrate({"task_id": "water"})
    workdir = args["remote_workdir"]
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123",
        "scheduler_identity": {"owner": "fixture", "workdir": workdir, "target": "fixture",
                               "submit_time": "2026-11-27T12:00:00"}})
    runtime.executor = lambda **values: {"status": "completed", "exit_code": 0, "stderr": "", "stdout": (
        f"JobId=123 JobState=COMPLETED UserId=fixture(1000) WorkDir={workdir} SubmitTime=2026-11-27T13:00:00"
        if values["tool_id"].startswith("slurm-scontrol:") else
        f"JobID|State|WorkDir|User|Submit|\n123|COMPLETED|{workdir}|fixture|2026-11-27T13:00:00|\n")}
    status = app.call("status", {"task_id": "water"})
    assert status["status"] == "unknown"
    assert not status["scheduler_terminal_confirmed"]
    assert status["scheduler"]["jobs"]["errors_by_job"]["123"]["failure_class"] == "scheduler_job_identity_mismatch"


def test_prepare_without_resources_is_saved_but_not_submit_ready(application):
    app, _, _, _ = application
    app.configuration.pop("resources")
    prepared = prepare_gaussian(app)
    assert prepared["status"] == "prepared" and prepared["can_submit"] is False
    task = app.call("tasks", {"view": "full"})["tasks"][0]
    assert task["engine"] == "gaussian" and task["title"] == "水分子_单点"
    assert task["check_status"] == "configuration_required"
    assert task["task_card"]["next_action"] == "configure"
    assert "submit" not in task["available_actions"]


def test_mcp_native_submit_reuses_service_without_creating_codex_worker(application, monkeypatch):
    app, _, root, _ = application
    lease = authorization_create_project_lease({**app.configuration, "lease_id": "lease.test.mcp-native",
        "ttl_seconds": 3600, "resource_budget": "nodes<=1; ntasks<=1; memory<=1GB", "walltime_budget": "00:01:00"})
    app.configuration["project_lease_path"] = lease["lease_path"]
    prepared = prepare_gaussian(app)
    assert prepared["status"] == "prepared"
    import chem_mcp_server

    record = app.task("water")
    identity = record["input_identity"]

    def executor(*, target, remote_command, timeout_seconds, expected_outputs, tool_id, side_effect_level, **kwargs):
        if tool_id == "project-owner":
            stdout = "fixture\n"
        elif tool_id == "sbatch":
            stdout = "123\n"
        elif tool_id.startswith("slurm-"):
            stdout = ""
        else:
            stdout = "\n".join(f"__CHEM_INPUT__\t{name}\t{item['bytes']}\t{item['sha256']}" for name, item in identity.items())
        return {"status": "completed", "exit_code": 0, "stdout": stdout, "stderr": ""}

    import mcp_project_adapters

    monkeypatch.setattr(mcp_project_adapters, "run_remote_process", executor)
    monkeypatch.setattr(__import__("project_background"), "register_submission_monitor",
        lambda *args, **kwargs: pytest.fail("native workbench task must not create a Codex worker"))
    submitted = chem_mcp_server.chem_compute_project_submit({"project_root": str(root), "task_id": "water", "execute": True})
    assert submitted["status"] == "submitted", submitted
    assert submitted["background_monitor"]["reason"] == "independent_service_owns_monitoring"
    assert app.task("water")["job_ids"] == ["123"]


def test_large_stage_script_uses_stdin_and_same_lease_receipt(application):
    app, _, _, _ = application
    from chem_compute_ops.project_remote_inputs import mutation

    lease = authorization_create_project_lease({**app.configuration, "lease_id": "lease.test.streaming",
        "ttl_seconds": 3600, "resource_budget": "nodes<=1; ntasks<=1; memory<=1GB", "walltime_budget": "00:01:00"})
    values = {**app.configuration, "project_lease_path": lease["lease_path"],
              "remote_workdir": "/fixture/project/calculations/native_01"}
    calls = []
    result = mutation(values, lambda **kwargs: calls.append(kwargs) or {
        "status": "completed", "exit_code": 0, "stdout": ""}, "#" + "x" * 70_000,
        paths=[values["remote_workdir"]], engine="gaussian")
    assert result["execution_record"]["status"] == "ok"
    assert calls[0]["remote_command"] == "bash -s"
    assert len(calls[0]["stdin_text"]) > 64 * 1024


def test_native_mlip_manifest_binds_remote_inputs_and_reuses_completed_batch(application, monkeypatch):
    app, runtime, root, _ = application
    from chem_compute_ml import mlip_runtime

    remote_manifest = "/fixture/project/calculations/ml_batch_01/batch.json"
    structure = "/fixture/project/structures/a.cif"
    weight = "/fixture/runtime/models/mock.pth"
    manifest = {"schema_version": "chem_mlip_batch_manifest.v1", "operation": "score",
        "model": "sevennet", "weight_ref": "known", "structures": [structure],
        "results_path": remote_manifest + ".results.jsonl", "summary_path": remote_manifest + ".summary.json"}
    (root / "inputs/batch.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(mlip_runtime, "REMOTE_RUNTIME_ROOT", "/fixture/runtime")
    monkeypatch.setattr(mlip_runtime, "REMOTE_MLIP_ROOT", "/fixture/project")
    monkeypatch.setattr(mlip_runtime, "REMOTE_DEFAULT_TARGET", "fixture")
    monkeypatch.setattr(mlip_runtime, "WEIGHTS", {"sevennet": {"known": {"status": "ready", "path": weight}}})
    monkeypatch.setattr(runtime, "inspect_dependencies", lambda args, paths, roots: {
        name: {"sha256": hashlib.sha256(name.encode()).hexdigest(), "bytes": 100} for name in paths})
    lease = authorization_create_project_lease({**app.configuration, "lease_id": "lease.test.mlip-native",
        "ttl_seconds": 3600, "resource_budget": "nodes<=1; ntasks<=1; memory<=1GB", "walltime_budget": "00:01:00"})
    app.configuration["project_lease_path"] = lease["lease_path"]
    prepared = app.call("prepare", {"task_id": "batch", "engine": "ml", "manifest_path": "inputs/batch.json",
        "display_name": "ML_预筛选", "remote_name": "ml_batch", "execute": True})
    assert prepared["status"] == "prepared" and prepared["can_submit"], prepared
    plan = app.task("batch")["preparation_plan"]
    assert set(plan["check"]["remote_input_identity"]) == {structure, weight}
    identity = app.task("batch")["input_identity"]
    calls = []

    def executor(**values):
        calls.append(values["tool_id"])
        stdout = (json.dumps({"status": "completed", "manifest_path": remote_manifest,
            "task_count": 1, "status_counts": {"completed": 1}, "model": "sevennet"})
            if values["tool_id"] == "mlip_submit_batch" else
            "\n".join(f"__CHEM_INPUT__\t{name}\t{item['bytes']}\t{item['sha256']}" for name, item in identity.items()))
        return {"status": "completed", "exit_code": 0, "stdout": stdout, "stderr": ""}

    runtime.executor = executor
    first = app.call("submit", {"task_id": "batch", "execute": True})
    assert first["status"] == "completed", json.dumps(first, ensure_ascii=False, indent=2)
    assert first["mlip_batch_completed"] is True
    assert first["result_summary"]["remote_manifest_path"] == remote_manifest
    second = app.call("submit", {"task_id": "batch", "execute": True})
    assert second["submission_reused"] is True, second
    assert calls.count("mlip_submit_batch") == 1


def test_prepared_tpr_uses_existing_gromacs_route_and_bound_resources(application, monkeypatch):
    app, runtime, root, _ = application
    from chem_compute_md import gromacs_request_plan

    (root / "inputs/run.tpr").write_bytes(b"prepared-tpr-fixture\0")
    monkeypatch.setattr(gromacs_request_plan, "_declared_ssh_hosts", lambda: {"fixture"})
    lease = authorization_create_project_lease({**app.configuration, "lease_id": "lease.test.native-md",
        "ttl_seconds": 3600, "resource_budget": "nodes<=1; ntasks<=1; memory<=1GB", "walltime_budget": "00:01:00"})
    app.configuration["project_lease_path"] = lease["lease_path"]
    prepared = app.call("prepare", {"task_id": "md", "engine": "md", "tpr_path": "inputs/run.tpr",
        "display_name": "MD_运行", "remote_name": "md_run", "execute": True})
    assert prepared["status"] == "prepared" and prepared["can_submit"], prepared
    identity = app.task("md")["input_identity"]
    commands = []

    def executor(**values):
        commands.append(values)
        if values["tool_id"] == "md-gromacs-submit":
            assert "#SBATCH --mem=1G" in values["remote_command"]
            assert identity["run.tpr"]["sha256"] in values["remote_command"]
            stdout = "JOB_ID=123\n"
        elif values["tool_id"] == "project-owner":
            stdout = "fixture\n"
        elif values["tool_id"].startswith("slurm-"):
            stdout = ""
        else:
            stdout = "\n".join(f"__CHEM_INPUT__\t{name}\t{item['bytes']}\t{item['sha256']}" for name, item in identity.items())
        return {"status": "completed", "exit_code": 0, "stdout": stdout, "stderr": ""}

    runtime.executor = executor
    submitted = app.call("submit", {"task_id": "md", "execute": True})
    assert submitted["status"] == "submitted", submitted
    assert submitted["job_id"] == "123"
    assert submitted["scheduler_identity"]["owner"] == "fixture"


@pytest.mark.parametrize("engine", ["gaussian", "vasp"])
@pytest.mark.parametrize("recovery_mode", ["original", "final_geometry"])
def test_native_collect_parse_and_new_run_preserve_parent(application, engine, recovery_mode):
    app, runtime, root, _ = application
    repo = Path(__file__).resolve().parents[3]
    if engine == "vasp":
        fixtures = repo / "packages/chem_compute_vasp/tests/fixtures"
        source = root / "vasp-inputs"
        source.mkdir()
        (source / "POSCAR").write_bytes((fixtures / "contcar_minimal_converged.txt").read_bytes().replace(b"0.500000 0.500000", b"0.400000 0.500000"))
        (source / "INCAR").write_text("ENCUT=400\nNSW=0\nIBRION=-1\nEDIFF=1E-6\n")
        (source / "KPOINTS").write_text("Gamma\n0\nGamma\n1 1 1\n0 0 0\n")
        (source / "POTCAR").write_text("\n".join(f"TITEL = PAW_PBE {symbol}\nVRHFIN ={symbol}:\nEnd of Dataset" for symbol in ["Pt", "C", "O"]))
        outputs = {name: (fixtures / filename).read_bytes() for name, filename in {
            "OUTCAR": "outcar_minimal_converged.txt", "vasprun.xml": "vasprun_minimal_converged.xml",
            "CONTCAR": "contcar_minimal_converged.txt"}.items()}
        prepared = app.call("prepare", {"task_id": "native", "engine": engine,
            "source_directory": "vasp-inputs", "display_name": "模拟_单点", "remote_name": "native_sp", "execute": True})
    else:
        outputs = {"water.log": b"SCF Done: E(RHF) = -75.0\nNormal termination of Gaussian\n"}
        if recovery_mode == "final_geometry":
            source = root / "inputs"
            (source / "water.gjf").write_text(
                "%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nH2 original title\n\n0 1\n"
                "H 0.0 0.0 0.0\nH 0.0 0.0 0.8\n\n"
            )
            outputs = {"water.log": (repo / "packages/chem_compute_core/tests/fixtures/reference_state_calibration/h2_thermo_41472.log").read_bytes()}
        prepared = prepare_gaussian(app, task_id="native")
    assert prepared["status"] == "prepared", prepared
    from chem_compute_ops.project_task_store import save_task_event
    args, _ = app.hydrate({"task_id": "native"})
    workdir = args["remote_workdir"]
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123",
        "scheduler_identity": {"owner": "fixture", "workdir": workdir, "target": "fixture",
                               "submit_time": "2026-11-27T12:00:00"}})

    def executor(**values):
        tool = values["tool_id"]
        if tool.startswith("slurm-scontrol:"):
            stdout = f"JobId=123 JobState=COMPLETED UserId=fixture(1000) WorkDir={workdir} SubmitTime=2026-11-27T12:00:00 ExitCode=0:0"
        elif tool.startswith("slurm-sacct:"):
            stdout = f"JobID|State|WorkDir|User|Submit|\n123|COMPLETED|{workdir}|fixture|2026-11-27T12:00:00|\n"
        elif tool == "project-artifact-list":
            stdout = "\n".join(outputs)
        elif tool == "project-artifact-manifest":
            stdout = json.dumps({"schema_version": "chem.compute.remote-artifact-manifest.v1",
                "artifacts": [{"filename": name, "sha256": hashlib.sha256(content).hexdigest(),
                               "byte_size": len(content)} for name, content in outputs.items()]})
        else:
            raise AssertionError(tool)
        return {"status": "completed", "exit_code": 0, "stdout": stdout, "stderr": ""}

    def transfer(*, expected_outputs, **values):
        assert expected_outputs == [values["command"][-1]]
        name = values["command"][-2].rsplit("/", 1)[-1]
        Path(values["command"][-1]).write_bytes(outputs[name])
        return {"status": "completed", "exit_code": 0}

    runtime.executor, runtime.transfer = executor, transfer
    collected = app.call("collect", {"task_id": "native", "execute": True})
    assert collected["status"] == "collected", collected
    stage = stage_response_from_payload(collected)
    assert stage["source_mode"] == "real.remote"
    assert stage["output_collected"] and stage["integrity_passed"]
    assert stage["files_written"] and not stage["scientific_qualification_passed"]
    assert set(collected["output_identity"]) == set(outputs)
    assert not collected["remote_collection_observation"]["source_issuance_authenticated"]
    second = app.call("collect", {"task_id": "native", "execute": True})
    assert second["status"] == "collected" and all(item["reused"] for item in second["artifacts"])
    assert not stage_response_from_payload(second)["files_written"]
    analyzed = app.call("analyze", {"task_id": "native", "execute": True})
    assert analyzed["status"] == "analyzed", analyzed
    stage = stage_response_from_payload(analyzed)
    assert stage["output_parsed"] and stage["output_collected"] and stage["integrity_passed"]
    assert not stage["scientific_qualification_passed"]
    assert analyzed["output_parsed"] is True
    assert analyzed["analysis_id"].startswith("analysis.")
    assert analyzed["scientific_qualification_passed"] is False
    assert analyzed["analysis_result"].get("energy_ev" if engine == "vasp" else "last_scf_energy_hartree") is not None
    parent = app.task("native")
    old_bundle = Path(parent["context"]["workdir"])
    before = {path.name: file_identity(path) for path in old_bundle.iterdir() if path.is_file()}
    arguments = {"task_id": "native", "new_task_id": "next", "recovery_mode": recovery_mode}
    preview = app.call("recover", {**arguments, "execute": False})
    assert preview["status"] == "planned", preview
    assert not Path(preview["new_workdir"]).exists()
    assert app.task("next") is None
    if recovery_mode == "final_geometry":
        artifact = "CONTCAR" if engine == "vasp" else "water.log"
        (old_bundle / artifact).write_bytes(outputs[artifact] + b"\ntampered\n")
        changed = app.call("recover", {**arguments, "execute": True})
        assert "recovery_output_identity_changed" in changed["blockers"], changed
        assert app.task("next") is None
        (old_bundle / artifact).write_bytes(outputs[artifact])
        sealed_input = "POSCAR" if engine == "vasp" else "water.gjf"
        original_bytes = (old_bundle / sealed_input).read_bytes()
        (old_bundle / sealed_input).write_bytes(original_bytes + b"\nparent input changed\n")
        changed = app.call("recover", {**arguments, "execute": True})
        assert "recovery_original_input_identity_changed" in changed["blockers"], changed
        (old_bundle / sealed_input).write_bytes(original_bytes)
    if engine == "gaussian" and recovery_mode == "final_geometry":
        # The MCP host uses the same native recovery port and authority, even
        # though it still retains its specialized legacy VASP recovery hook.
        sys.path.insert(0, str(repo / "tools" / "mcp"))
        from project_host import project_task_tools

        handler = next(tool.handler for tool in project_task_tools(runtime.executor)
                       if tool.name == "chem_compute_project_recover")
        recovered = handler({**arguments, "project_root": str(root), "execute": True})
    else:
        recovered = app.call("recover", {**arguments, "execute": True})
    assert recovered["status"] == ("prepared" if recovery_mode == "final_geometry" else "inputs_recovered"), recovered
    child = app.task("next")
    child_bundle = Path(child["context"]["workdir"])
    assert child_bundle != old_bundle
    assert child["lineage"]["parent_calculation_id"] == parent["calculation_id"]
    assert child["lineage"]["parent_task_id"] == "native"
    assert child["lineage"]["recovery_mode"] == recovery_mode
    name = "POSCAR" if engine == "vasp" else "water.gjf"
    child_bytes = (child_bundle / name).read_bytes()
    assert child["context"]["input_path"] == str(child_bundle / name)
    if recovery_mode == "final_geometry":
        assert child["lineage"]["source_artifact"]["sha256"] == before[artifact]["sha256"]
        assert child_bytes != (old_bundle / name).read_bytes()
        if engine == "vasp":
            assert child_bytes == outputs["CONTCAR"]
        else:
            from chem_compute_core.project_structure_io import read_xyz_structure
            from chem_compute_gaussian.workbench_adapter import GaussianWorkbenchAdapter

            geometry = analyzed["analysis_result"]["cclib"]["geometry_xyz"]
            observed = read_xyz_structure("gaussian", "observed.xyz", geometry.encode())
            result_geometry = GaussianWorkbenchAdapter().read_structure(name, child_bytes)
            assert result_geometry["symbols"] == observed["symbols"]
            assert result_geometry["positions"] == observed["positions"]
            assert b"H2 original title" in child_bytes
    else:
        assert child_bytes == (old_bundle / name).read_bytes()
    # Editing the parent draft must have no effect on a recovered child's
    # subsequent prepare/check. Its context is bound to the child's own bytes.
    draft = root / "vasp-inputs/POSCAR" if engine == "vasp" else root / "inputs/water.gjf"
    draft.write_bytes(draft.read_bytes() + b"\nparent draft changed\n")
    checked = app.call("prepare", {"task_id": "next", "execute": True})
    assert checked["status"] == "prepared", checked
    assert (child_bundle / name).read_bytes() == child_bytes
    assert set(checked["source_input_identity"]) == {
        (child_bundle / item).relative_to(root).as_posix() for item in child["input_identity"]}
    child_event_before_retry = app.task("next")["event_id"]
    duplicate = app.call("recover", {**arguments, "execute": True})
    if recovery_mode == "original":
        assert duplicate["recovery_reused"] is True, duplicate
    else:
        assert "recovery_child_task_already_exists" in duplicate["blockers"], duplicate
    assert app.task("next")["event_id"] == child_event_before_retry
    (child_bundle / name).write_bytes(child_bytes + b"\nexternally changed sealed input\n")
    blocked = app.call("check", {"task_id": "next", "execute": True})
    assert "sealed_bundle_changed_create_next_run" in blocked["blockers"], blocked
    assert before == {path.name: file_identity(path) for path in old_bundle.iterdir() if path.is_file()}
    assert app.is_protected(str(old_bundle.relative_to(root)))
    if engine == "vasp":
        # Selecting an observed CONTCAR must never silently reuse this run's
        # original POSCAR just because both files live in the same directory.
        from chem_compute_vasp.project_engine import VaspProjectEngine
        source_args = {"project_root": str(root), "input_path": str(old_bundle / "CONTCAR")}
        selected = VaspProjectEngine(runtime).sources(source_args)
        assert selected["POSCAR"] == old_bundle / "CONTCAR"


def test_final_geometry_recovery_requires_collected_artifact_identity(application):
    app, _, _, _ = application
    prepare_gaussian(app)
    recovered = app.call("recover", {"task_id": "water", "new_task_id": "next",
        "recovery_mode": "final_geometry", "execute": True})
    assert "collected_final_geometry_identity_required:water.log" in recovered["blockers"], recovered
    assert app.task("next") is None


@pytest.mark.parametrize("geometry,blocker", [
    ("O 0 0 0\nH 0 0 0.8", "gaussian_final_geometry_site_mapping_mismatch"),
    ("H\nH 1 0.8", "gaussian_final_geometry_original_input_not_editable"),
])
def test_gaussian_final_geometry_rejects_lossy_mapping(application, geometry, blocker):
    app, _, _, _ = application
    repo = Path(__file__).resolve().parents[3]
    output = repo / "packages/chem_compute_core/tests/fixtures/reference_state_calibration/h2_thermo_41472.log"
    native = f"%nprocshared=1\n%mem=1GB\n#p hf/sto-3g sp\n\nH2\n\n0 1\n{geometry}\n\n".encode()
    with pytest.raises(ValueError, match=blocker):
        app.engines["gaussian"].final_geometry_inputs({"h2.gjf": native}, output, {"input_file": "h2.gjf"})


def test_gaussian_final_geometry_requires_complete_cclib_geometry(application, tmp_path):
    app, _, root, _ = application
    output = tmp_path / "water.log"
    output.write_text("SCF Done: E(RHF) = -75.0\nNormal termination of Gaussian\n")
    with pytest.raises(ValueError, match="gaussian_complete_final_geometry_unavailable"):
        app.engines["gaussian"].final_geometry_inputs(
            {"water.gjf": (root / "inputs/water.gjf").read_bytes()}, output, {"input_file": "water.gjf"})


def test_vasp_final_geometry_preserves_constraints_and_blocks_electronic_restart(application, tmp_path):
    app, _, _, _ = application
    repo = Path(__file__).resolve().parents[3]
    geometry = (repo / "packages/chem_compute_vasp/tests/fixtures/contcar_minimal_converged.txt").read_bytes()
    output = tmp_path / "CONTCAR"
    inputs = {"POSCAR": geometry, "INCAR": b"ISTART=0\nICHARG=2\n"}
    output.write_bytes(geometry.replace(b"T T F", b"T T T"))
    with pytest.raises(ValueError, match="vasp_final_geometry_constraints_changed"):
        app.engines["vasp"].final_geometry_inputs(inputs, output, {})
    output.write_bytes(geometry)
    inputs["INCAR"] = b"ISTART=1\n"
    with pytest.raises(ValueError, match="vasp_final_geometry_electronic_restart_requires_specialized_route"):
        app.engines["vasp"].final_geometry_inputs(inputs, output, {})
