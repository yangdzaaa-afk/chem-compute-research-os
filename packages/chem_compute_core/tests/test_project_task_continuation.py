from __future__ import annotations

import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

pytest_plugins = ["test_daily_project_flow"]


def task_tool(server, name, executor):
    from project_tasks import project_task_tools

    return next(
        tool.handler
        for tool in project_task_tools(executor)
        if tool.name == "chem_compute_project_" + name
    )


def seed(args, *, job=True):
    from project_tasks import save_task_event

    workdir = Path(args["project_root"]) / args["task_id"]
    workdir.mkdir(exist_ok=True)
    (workdir / "INCAR").write_text("NSW = 0\nEDIFF = 1E-6\n")
    (workdir / "POSCAR").write_text("original geometry")
    args = {**args, "workdir": str(workdir)}
    save_task_event(
        args,
        action="submit_intent",
        result={"status": "submitted", "job_id": "123"}
        if job
        else {"status": "started", "submission_uncertain": True},
    )
    return args


def test_calculation_identity_survives_operations_and_changes_with_recorded_inputs(project):
    _, args, _ = project
    from project_tasks import latest_task, read_task_authority, save_task_event

    args = seed(args)
    first = latest_task(args)["calculation_id"]
    save_task_event(args, action="status", result={"status": "running", "run_id": "query.2"})
    assert latest_task(args)["calculation_id"] == first
    assert read_task_authority(args)["payload"]["calculation_id"] == first
    save_task_event(args, action="analyze", result={"status": "ok", "job_id": "124"})
    second = latest_task(args)["calculation_id"]
    assert second != first
    save_task_event(
        args,
        action="prepare",
        result={"status": "ok", "input_identity": {"INCAR": {"sha256": "b" * 64, "bytes": 1}}},
    )
    third = latest_task(args)["calculation_id"]
    assert third not in {first, second}
    save_task_event(
        {**args, "parameters": {"ENCUT": 520}}, action="prepare", result={"status": "ok"}
    )
    assert latest_task(args)["calculation_id"] != third


def test_projection_binds_exact_saved_event_even_if_a_later_call_finishes(project, monkeypatch):
    _, args, _ = project
    import project_tasks

    args = seed(args)
    original = project_tasks.save_task_event
    saved = []

    def interleaved(values, *, action, result, **kwargs):
        path = original(values, action=action, result=result, **kwargs)
        saved.append(json.loads(Path(path).read_text())["calculation_id"])
        original(values, action="status", result={"status": "running", "job_id": "999"})
        return path

    monkeypatch.setattr(project_tasks, "save_task_event", interleaved)

    @project_tasks.project_task_call
    def fake_project_analyze(values):
        return {"status": "ok", "run_id": "analysis.1"}

    result = fake_project_analyze({**args, "execute": True})
    assert result["calculation_id"] == saved[0]
    assert result["calculation_id"] != project_tasks.latest_task(args)["calculation_id"]
    projection = json.loads(
        (Path(args["project_root"]) / ".chem-compute/workbench/projection.json").read_text()
    )
    assert (
        projection["tasks"][0]["current_calculation_id"]
        == project_tasks.latest_task(args)["calculation_id"]
    )
    row = next(row for row in projection["raw_results"] if row["type"] == "operation_status")
    assert row["calculation_id"] == saved[0]


def test_inflight_analysis_cannot_inherit_a_concurrent_new_job(project):
    _, args, _ = project
    from project_tasks import latest_task, project_task_call, save_task_event

    args = seed(args)

    @project_task_call
    def fake_project_analyze(values):
        save_task_event(values, action="submit", result={"status": "submitted", "job_id": "999"})
        return {"status": "ok", "analysis_result": {"energy_ev": -10}}

    result = fake_project_analyze({**args, "execute": True})
    assert result["recording_error"] == "task_context_changed_during_operation"
    assert result["workbench_projection_error"] == "task_record_not_committed"
    assert "calculation_id" not in result
    assert latest_task(args)["job_ids"] == ["999"]


def test_new_session_status_restores_engine_target_job_and_input_context(project, monkeypatch):
    server, args, _ = project
    args = seed(args)
    seen = []
    monkeypatch.setattr(
        server,
        "chem_compute_real_run_status",
        lambda values: seen.append(values) or {"status": "ok"},
    )
    result = server.chem_compute_project_status(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert result["context_restored"]
    assert seen[0]["job_ids"] == ["123"] and seen[0]["target"] == args["target"]
    from project_tasks import latest_task

    assert latest_task(args)["input_identity"]["INCAR"]["text"].startswith("NSW = 0")
    (Path(args["workdir"]) / "INCAR").write_text("NSW=999")
    server.chem_compute_project_status(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert latest_task(args)["input_identity"]["INCAR"]["text"].startswith("NSW = 0")


def test_context_conflict_cannot_redirect_existing_task(project):
    server, args, _ = project
    seed(args)
    result = server.chem_compute_project_status(
        {**args, "target": "another-cluster", "execute": True}
    )
    assert result["blockers"] == ["task_context_conflict:target"]


def test_interrupted_submission_keeps_durable_intent_and_blocks_replay(project):
    _, args, _ = project
    from project_tasks import latest_task, project_task_call

    @project_task_call
    def fake_project_submit(arguments):
        raise RuntimeError("transport lost after submission")

    with pytest.raises(RuntimeError):
        fake_project_submit({**args, "execute": True})
    assert latest_task(args)["submission_uncertain"]
    result = fake_project_submit({**args, "execute": True})
    assert result["retry_permitted"] is False


def test_project_task_operation_updates_workbench_projection(project):
    _, args, _ = project
    from project_tasks import project_task_call

    @project_task_call
    def fake_project_analyze(arguments):
        assert arguments["project_root"] == args["project_root"]
        return {
            "status": "ok",
            "run_id": "run.project-task-test",
            "analysis_result": {"energy_ev": -4.25},
        }

    result = fake_project_analyze({**args, "execute": False})
    projection_path = Path(args["project_root"]) / ".chem-compute" / "workbench" / "projection.json"

    assert result["status"] == "ok"
    assert projection_path.is_file()
    from chem_compute_ops.workbench_projection import ResearchWorkbenchProjection

    projection = ResearchWorkbenchProjection.model_validate_json(
        projection_path.read_text(encoding="utf-8")
    )
    assert projection.tasks[0].task_id == "vasp:daily-1"
    assert projection.figures[0].series[0].points[0].y == -4.25


def test_daily_task_authority_round_trip_redacts_context_and_survives_new_store(project):
    _, args, _evidence = project
    from project_tasks import read_task_authority, save_task_event, task_directory

    save_task_event(
        args,
        action="status",
        result={
            "status": "running",
            "job_id": "123",
            "input_identity": {
                "INCAR": {
                    "sha256": "a" * 64,
                    "bytes": 18,
                    "text": "secret-like input text must not enter authority",
                }
            },
        },
    )

    authority = read_task_authority(args)
    assert authority is not None
    assert authority["revision"] >= 1
    payload = authority["payload"]
    assert payload["status"] == "running"
    assert payload["job_ids"] == ["123"]
    assert payload["input_identity"] == {"INCAR": {"sha256": "a" * 64, "bytes": 18}}
    assert "remote_workdir" not in payload
    assert "text" not in payload["input_identity"]["INCAR"]
    task_path, _ = task_directory(args)
    if not os.environ.get("CHEM_COMPUTE_TASK_AUTHORITY_DSN"):
        # SQLite is the default backend; PostgreSQL keeps no local database file.
        assert (task_path.parent / "authority.sqlite3").is_file()

    restored = read_task_authority({**args})
    assert restored == authority


def test_authority_rebuilds_a_clean_workbench_projection(project):
    _, args, _evidence = project
    from project_tasks import save_task_event

    save_task_event(
        {**args, "engine": "vasp", "task_family": "static"},
        action="status",
        result={"status": "running", "job_id": "123"},
    )
    rebuild = task_tool(_, "rebuild_projection", lambda **_kwargs: pytest.fail("no remote call"))

    result = rebuild({"project_root": args["project_root"]})

    assert result["status"] == "ok"
    assert result["projection_is_derived"] is True
    from chem_compute_ops.workbench_projection import ResearchWorkbenchProjection

    projection_path = Path(args["project_root"]) / ".chem-compute" / "workbench" / "projection.json"
    projection = ResearchWorkbenchProjection.model_validate_json(
        projection_path.read_text(encoding="utf-8")
    )
    assert projection.projection_state == "live"
    assert projection.tasks[0].task_id == "vasp:daily-1"
    assert projection.tasks[0].stages[0].status == "running"


def test_failure_explanation_survives_authority_rebuild_without_raw_diagnostics(project):
    _, args, _evidence = project
    from chem_compute_ops.workbench_projection import (
        ResearchWorkbenchProjection,
        rebuild_project_projection_from_authority,
    )
    from project_tasks import read_task_authority, save_task_event

    save_task_event(
        {**args, "engine": "md"},
        action="status",
        result={
            "status": "failed",
            "job_id": "123",
            "scheduler_terminal_confirmed": True,
            "blockers": ["scheduler_failure"],
            "warnings": ["/scratch/private output token=secret"],
            "next_actions": ["核查续算文件"],
            "qualification_ceiling": "engineering_validation",
            "details": {
                "failure_diagnosis": {
                    "schema_version": "chem.compute.md.failure-diagnosis.v1",
                    "job_id": "123",
                    "observations": [
                        {"code": "gromacs_segmentation_fault", "message": "secret raw log"}
                    ],
                    "logs": [{"status": "observed", "truncated": True}],
                    "expected_log_count": 3,
                    "log_observation": "scheduler_workdir_conflict",
                }
            },
        },
    )

    authority = read_task_authority(args)
    assert authority is not None
    payload = authority["payload"]
    assert payload["blockers"] == ["scheduler_failure"]
    assert payload["warnings"] == ["[path] output token=[redacted]"]
    assert payload["next_actions"] == ["核查续算文件"]
    assert payload["qualification_ceiling"] == "engineering_validation"
    diagnosis = payload["failure_diagnosis"]
    assert diagnosis["observations"] == [{"code": "gromacs_segmentation_fault"}]
    assert diagnosis["logs"] == [{"status": "observed", "truncated": True}]
    assert "secret" not in json.dumps(payload, ensure_ascii=False)

    path = rebuild_project_projection_from_authority(
        project_root=args["project_root"], authority_records=[authority]
    )
    projection = ResearchWorkbenchProjection.model_validate_json(path.read_text(encoding="utf-8"))
    task = projection.tasks[0]
    stage = task.stages[0]
    assert task.status == "failed"
    assert task.needs_attention is True
    assert stage.blockers == ["scheduler_failure"]
    assert stage.result_note is not None
    assert "段错误" in " ".join(stage.result_note.findings)
    assert "末尾" in " ".join(stage.result_note.findings)
    assert projection.qualification_ceiling == "engineering_validation"
    assert "secret" not in path.read_text(encoding="utf-8")


def test_stale_daily_task_event_cannot_replace_newer_authority(project):
    _, args, _ = project
    from project_tasks import _persist_task_authority, read_task_authority, save_task_event

    save_task_event(args, action="status", result={"status": "completed", "job_id": "123"})
    current = read_task_authority(args)
    assert current is not None
    stale = {
        "project_root_sha256": current["payload"]["project_root_sha256"],
        "task_id": args["task_id"],
        "event_id": "stale-event",
        "recorded_at_ns": current["payload"]["event_recorded_at_ns"] - 1,
        "action": "status",
        "status": "running",
        "context": {"engine": "vasp", "backend": "remote", "task_family": "static"},
        "job_ids": ["999"],
        "input_identity": {},
    }

    outcome = _persist_task_authority(args, stale)
    assert outcome["status"] == "superseded"
    assert read_task_authority(args)["payload"]["status"] == "completed"
    assert read_task_authority(args)["payload"]["job_ids"] == ["123"]


def test_failed_authority_commit_never_restores_uncommitted_event(project, monkeypatch):
    _, args, _ = project
    import project_tasks

    monkeypatch.setattr(
        project_tasks,
        "_persist_task_authority",
        lambda *_: (_ for _ in ()).throw(OSError("disk failure")),
    )
    with pytest.raises(OSError, match="disk failure"):
        project_tasks.save_task_event(args, action="status", result={"status": "running"})
    with pytest.raises(ValueError, match="authority_write_incomplete"):
        project_tasks.latest_task(args)


def test_failed_followup_keeps_last_committed_event(project, monkeypatch):
    _, args, _ = project
    import project_tasks

    project_tasks.save_task_event(
        args, action="status", result={"status": "running", "job_id": "123"}
    )
    committed = project_tasks.latest_task(args)

    def fail(*_):
        raise OSError("disk failure")

    monkeypatch.setattr(project_tasks, "_persist_task_authority", fail)
    with pytest.raises(OSError):
        project_tasks.save_task_event(args, action="status", result={"status": "completed"})
    assert project_tasks.latest_task(args) == committed


def test_committed_event_hash_and_missing_event_are_checked(project):
    _, args, _ = project
    from project_tasks import latest_task, save_task_event

    path = Path(save_task_event(args, action="status", result={"status": "running"}))
    original = path.read_bytes()
    path.write_bytes(original.replace(b'"running"', b'"failed"'))
    with pytest.raises(ValueError, match="authority_event_integrity"):
        latest_task(args)
    path.unlink()
    with pytest.raises(ValueError, match="authority_event_missing"):
        latest_task(args)


def test_same_named_tasks_in_two_projects_share_evidence_safely(project):
    server, args, _ = project
    from project_tasks import latest_task, save_task_event

    other = Path(args["project_root"]).with_name("another-project")
    other.mkdir()
    other_args = {**args, "project_root": str(other)}
    a = save_task_event(args, action="status", result={"status": "running", "job_id": "123"})
    b = save_task_event(
        other_args, action="status", result={"status": "completed", "job_id": "456"}
    )
    assert Path(a).parent != Path(b).parent
    assert latest_task(args)["job_ids"] == ["123"]
    assert latest_task(other_args)["job_ids"] == ["456"]
    listing = task_tool(server, "tasks", lambda **_: pytest.fail("no remote call"))
    assert [r["job_ids"] for r in listing({"project_root": args["project_root"]})["tasks"]] == [
        ["123"]
    ]


def test_concurrent_writes_and_fresh_process_readback(project, tmp_path):
    _, args, _ = project
    import project_tasks

    with ThreadPoolExecutor(max_workers=4) as pool:
        paths = list(
            pool.map(
                lambda i: project_tasks.save_task_event(
                    args, action="status", result={"status": "running", "job_id": str(i + 100)}
                ),
                range(12),
            )
        )
    records = [json.loads(Path(path).read_text()) for path in paths]
    newest = max(records, key=lambda record: record["recorded_at_ns"])
    assert project_tasks.latest_task(args) == newest
    assert len({record["recorded_at_ns"] for record in records}) == 12
    probe = tmp_path / "authority_probe.py"
    probe.write_text(
        "import json,sys\nfrom project_tasks import latest_task\nprint(json.dumps(latest_task({'project_root':sys.argv[1], 'task_id':sys.argv[2]})['job_ids']))\n"
    )
    env = dict(os.environ)
    # The child process needs the MCP tools and every workspace package source.
    repo = Path(project_tasks.__file__).resolve().parents[2]
    env["PYTHONPATH"] = os.pathsep.join(
        [
            str(Path(project_tasks.__file__).parent),
            *(str(src) for src in sorted((repo / "packages").glob("*/src"))),
            env.get("PYTHONPATH", ""),
        ]
    )
    result = subprocess.run(
        [sys.executable, str(probe), args["project_root"], args["task_id"]],
        env=env,
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=True,
    )
    assert json.loads(result.stdout) == newest["job_ids"]

    writer = tmp_path / "authority_writer.py"
    writer.write_text(
        "import sys\nfrom project_tasks import save_task_event\nfor i in range(3):\n save_task_event({'project_root':sys.argv[1], 'task_id':sys.argv[2]}, action='status', result={'status':'running','job_id':sys.argv[3]})\n"
    )
    children = [
        subprocess.Popen(
            [sys.executable, str(writer), args["project_root"], args["task_id"], str(i + 200)],
            env=env,
            cwd=tmp_path,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for i in range(2)
    ]
    for child in children:
        _, stderr = child.communicate(timeout=30)
        assert child.returncode == 0, stderr
    directory, _ = project_tasks.task_directory(args)
    events = [json.loads(path.read_text()) for path in directory.glob("*.json")]
    assert len(events) == 18
    assert project_tasks.latest_task(args) == max(events, key=lambda event: event["recorded_at_ns"])


@pytest.mark.parametrize("with_authority", [False, True])
def test_legacy_event_can_upgrade_to_hash_bound_authority(project, with_authority):
    _, args, _ = project
    from project_tasks import (
        _persist_task_authority,
        latest_task,
        read_task_authority,
        save_task_event,
        task_directory,
    )

    directory, project_root = task_directory(args)
    directory.mkdir(parents=True)
    event = {
        "task_id": args["task_id"],
        "project_root": str(project_root),
        "event_id": "a" * 32,
        "recorded_at_ns": 1,
        "context": {"engine": "vasp"},
        "action": "status",
        "status": "running",
        "job_ids": ["123"],
    }
    (directory / f"{1:020d}-{'a' * 32}.json").write_text(json.dumps(event))
    if with_authority:
        _persist_task_authority(args, event)
    assert latest_task(args)["job_ids"] == ["123"]
    save_task_event(args, action="status", result={"status": "completed"})
    assert len(read_task_authority(args)["payload"]["event_sha256"]) == 64
    assert latest_task(args)["status"] == "completed"


def test_project_task_projection_failure_does_not_change_operation_outcome(project, monkeypatch):
    _, args, _ = project
    from project_tasks import project_task_call

    from chem_compute_ops import workbench_projection

    @project_task_call
    def fake_project_status(arguments):
        return {"status": "running", "run_id": "run.status-test"}

    def fail_projection(**_kwargs):
        raise ValueError("existing_projection_invalid")

    monkeypatch.setattr(workbench_projection, "record_project_operation_result", fail_projection)
    result = fake_project_status({**args, "execute": False})

    assert result["status"] == "running"
    assert result["workbench_projection_error"] == "existing_projection_invalid"


@pytest.mark.parametrize("engine", ["vasp", "gaussian", "md", "ml"])
def test_cancel_revalidates_lease_and_binds_owner_and_exact_workdir(project, engine):
    server, args, _ = project
    args = seed({**args, "engine": engine})
    from servers.authorization import authorization_create_project_lease

    lease = authorization_create_project_lease(
        {
            **args,
            "engines": [engine],
            "allowed_operations": ["cancel"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    assert lease["status"] == "ok"
    calls = []

    def executor(**kw):
        calls.append(kw)
        return {"status": "completed", "stdout": ""}

    result = task_tool(server, "cancel", executor)(
        {"project_root": args["project_root"], "task_id": args["task_id"], "execute": True}
    )
    assert result["status"] == "cancel_requested", result
    command = calls[0]["remote_command"]
    assert "JOB_OWNER_OR_WORKDIR_MISMATCH" in command and "scancel" in command
    assert not result["scheduler_terminal_confirmed"]


def test_cancel_does_not_widen_existing_submit_only_lease(project):
    server, args, _ = project
    args = seed(args)
    from servers.authorization import authorization_create_project_lease

    authorization_create_project_lease(
        {
            **args,
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
        }
    )
    result = task_tool(server, "cancel", lambda **kw: pytest.fail("must not cancel"))(
        {**args, "execute": True}
    )
    assert result["status"] != "cancel_requested"
    assert result["blockers"]


def test_recovery_uses_new_directory_and_hash_verified_original_inputs(project):
    from project_tasks import latest_task

    server, args, _ = project
    args = seed({**args, "scheduler_workdir": args["remote_root"] + "/array-control"})
    recover = task_tool(server, "recover", lambda **kw: pytest.fail("recovery never submits"))
    result = recover(
        {
            **args,
            "new_task_id": "retry-1",
            "new_remote_workdir": "/scratch/project/retry-1",
            "execute": True,
        }
    )
    assert result["status"] == "inputs_recovered", result
    assert not result["submission_performed"]
    assert "scheduler_workdir" not in latest_task({**args, "task_id": "retry-1"})["context"]
    assert (Path(result["workdir"]) / "POSCAR").read_text() == "original geometry"
    assert (
        recover(
            {
                **args,
                "new_task_id": "retry-1",
                "new_remote_workdir": "/scratch/project/retry-1",
                "execute": True,
            }
        )["status"]
        == "blocked"
    )
    (Path(args["workdir"]) / "POSCAR").write_text("changed")
    assert recover(
        {
            **args,
            "new_task_id": "retry-2",
            "new_remote_workdir": "/scratch/project/retry-2",
            "execute": True,
        }
    )["blockers"] == ["recovery_input_identity_changed"]


def test_uncertain_reconciliation_is_read_only_and_never_enables_retry(project):
    server, args, _ = project
    seed(args, job=False)

    def executor(**kw):
        assert kw["side_effect_level"] == "P3_remote_probe"
        assert "sbatch" not in kw["remote_command"] and "scancel" not in kw["remote_command"]
        return {
            "status": "completed",
            "stdout": "WORKDIR=/scratch/project/daily-1\n123|/scratch/project/daily-1\nLOCK_JOB=123\n",
        }

    result = task_tool(server, "reconcile", executor)({**args, "execute": True})
    assert result["matching_active_job_ids"] == ["123"]
    assert not result["retry_permitted"]


def test_saved_static_input_is_used_after_local_collection(project, monkeypatch):
    server, args, _ = project
    args = seed(args)
    output = Path(args["project_root"]) / "results"
    output.mkdir()
    captured = []
    original = server.lifecycle_delegate_tool

    def delegate(**kw):
        if kw.get("tool") == "vasp_diagnose_convergence":
            captured.append(kw["arguments"])
        return original(**kw)

    monkeypatch.setattr(server, "lifecycle_delegate_tool", delegate)
    server.chem_compute_project_analyze(
        {
            "project_root": args["project_root"],
            "task_id": args["task_id"],
            "backend": "local",
            "vasp_output_dir": str(output),
            "execute": True,
        }
    )
    assert captured[0]["task_type"] == "static"
    assert captured[0]["incar_text"] == "NSW = 0\nEDIFF = 1E-6\n"
