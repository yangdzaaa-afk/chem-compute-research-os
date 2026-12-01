from __future__ import annotations

import hashlib
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools" / "mcp"))

import project_background as background
import test_project_background as background_fixtures
from test_project_background import monitor_state, snapshot, start_arguments

monitor_context = background_fixtures.monitor_context


def quiet_state(**options):
    state = monitor_state(stall_after=3)
    state["settings"].update(
        __import__("monitor_notifications").notification_settings({"notification_profile": "quiet_science", **options})
    )
    state["codex_wakeup"] = {
        "enabled": True, "thread_id": "thread.test", "cli_path": "/usr/bin/codex",
    }
    state["project_root"] = "/tmp/Cu111项目"
    return state


@pytest.fixture
def queue_calls(monkeypatch):
    calls = []

    def queue(command, **_kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=0, stdout="queued", stderr="")

    monkeypatch.setattr(__import__('subprocess'), "run", queue)
    return calls


def test_twenty_healthy_checkpoints_never_wake(tmp_path, queue_calls):
    state = quiet_state()
    for index in range(21):
        observed = snapshot()
        observed["jobs"]["lookup_by_job"]["41544"].update(
            WorkDir=state["settings"]["workdirs"][0], allocation_epoch="allocation.1",
        )
        observed["progress"][0].update(
            resolved_workdir=state["settings"]["workdirs"][0],
            files={"CONTCAR": {"size": 100, "mtime_epoch_seconds": index + 1}},
            oszicar_tail=f"{index + 1} F= -10.0",
        )
        background.monitor_tick(tmp_path, state, lambda _args, observed=observed: observed)
    assert queue_calls == []
    assert state["sampled_count"] == 21
    assert state["suppressed_event_count"] == 20
    assert state["wake_count"] == 0


def test_transient_fatal_marker_is_silent_and_persistent_marker_wakes_once(tmp_path, queue_calls):
    state = quiet_state()
    def abnormal(_args):
        value = snapshot(fatal_markers=[{"marker": "BRMIX", "source_refs": ["progress:run:OUTCAR"]}])
        value["progress"] = []
        return value
    for _ in range(2):
        background.monitor_tick(tmp_path, state, abnormal)
    assert queue_calls == []
    background.monitor_tick(tmp_path, state, lambda _args: snapshot())
    for _ in range(3):
        background.monitor_tick(tmp_path, state, abnormal)
    assert len(queue_calls) == 1
    for _ in range(3):
        background.monitor_tick(tmp_path, state, abnormal)
    background.monitor_tick(tmp_path, state, lambda _args: snapshot())
    assert len(queue_calls) == 1


def test_terminal_message_explains_unknown_convergence_in_chinese(tmp_path, queue_calls):
    state = quiet_state(display_name="Cu111四层模型结构优化")
    background.monitor_tick(tmp_path, state, lambda _args: snapshot(job_state="COMPLETED"))
    assert len(queue_calls) == 1
    message = queue_calls[0][5]
    assert message.startswith("Cu111四层模型结构优化")
    assert "计算已结束" in message
    assert "收敛尚未确认" in message
    assert "下一步" in message
    assert "技术引用" in message
    assert "请调用后台监视工具" not in message


def test_partial_convergence_failure_keeps_readable_per_job_status(tmp_path, queue_calls):
    state = quiet_state()
    state["settings"]["job_ids"].append("41545")
    observed = snapshot()
    observed["status"] = "partial"
    observed["jobs"]["lookup_by_job"]["41545"] = {"JobId": "41545", "JobState": "COMPLETED"}
    observed["sources"] = [{
        "source_id": "convergence:" + state["settings"]["workdirs"][0],
        "status": "failed", "required": False,
        "error": {"failure_class": "convergence_evidence_unavailable"},
    }]
    for _ in range(3):
        background.monitor_tick(tmp_path, state, lambda _args: observed)
    messages = "\n".join(command[5] for command in queue_calls)
    assert "41544：正在运行" in messages  # noqa: RUF001 - Chinese notification punctuation
    assert "41545：计算已结束" in messages  # noqa: RUF001
    assert "收敛证据" in messages
    assert "调度状态仍可读取" in messages
    assert "暂无有效采样" not in messages
    assert state["last_status_sampled_at"]


def test_unreadable_scheduler_does_not_refresh_last_valid_status_sample(tmp_path, queue_calls):
    state = quiet_state()
    background.monitor_tick(tmp_path, state, lambda _args: snapshot())
    timestamp = state["last_status_sampled_at"]
    observed = snapshot()
    observed.update(status="failed", observed_at="2026-12-01T08:00:00Z", jobs={})
    observed["transport_receipt"] = {"status": "failed"}
    background.monitor_tick(tmp_path, state, lambda _args: observed)
    assert state["last_status_sampled_at"] == timestamp


@pytest.mark.parametrize(("kind", "intent", "expected"), [
    ("vasp", "routine", "quiet_science"), ("slurm", "routine", "quiet_end"),
    ("vasp", "short", "quiet_end"), ("vasp", "at_risk", "balanced"),
    ("vasp", "diagnostic", "debug"), ("vasp", "milestones", "milestones"),
    ("slurm", "queue", "queue_watch"),
])
def test_agent_auto_selection_is_explicit_and_persistable(kind, intent, expected):
    settings = __import__("monitor_notifications").notification_settings({"monitoring_intent": intent}, monitor_kind=kind)
    assert settings["notification_profile"] == "auto"
    assert settings["effective_notification_profile"] == expected
    assert settings["notification_reason"]


def test_three_configured_stalled_observations_wake_once(tmp_path, queue_calls):
    state = quiet_state(stalled_min_consecutive=3)
    for _ in range(5):
        background.monitor_tick(tmp_path, state, lambda _args: snapshot())
    assert len(queue_calls) == 1
    background.monitor_tick(tmp_path, state, lambda _args: snapshot(job_state="COMPLETED"))
    assert len(queue_calls) == 2
    assert state["wake_count"] == 2


def test_pending_output_does_not_count_as_stall_then_running_stall_wakes(
    tmp_path, queue_calls
):
    state = quiet_state(stalled_min_consecutive=3)
    for _ in range(5):
        background.monitor_tick(
            tmp_path, state, lambda _args: background_fixtures.snapshot(job_state="PENDING")
        )
    assert queue_calls == []
    assert state.get("trend_history") == {}

    for _ in range(2):
        background.monitor_tick(tmp_path, state, lambda _args: background_fixtures.snapshot())
    assert queue_calls == []
    background.monitor_tick(tmp_path, state, lambda _args: background_fixtures.snapshot())
    assert len(queue_calls) == 1
    assert any(
        event["event_type"] == "stalled"
        for event in background._load_events(tmp_path)
    )


def test_threshold_notification_snapshot_is_the_confirming_observation(
    monitor_context, queue_calls
):
    project, evidence = monitor_context
    state = quiet_state(abnormal_min_consecutive=3)
    state["project_root"] = str(project)
    state["monitor_id"] = "monitor.qualifying-snapshot"
    directory = evidence / "background-monitors" / state["monitor_id"]
    directory.mkdir(parents=True)
    background._atomic_json(directory / "state.json", state)
    first_digest = None
    last_digest = None
    for sample_number in range(1, 4):
        state["sampled_count"] = sample_number
        observed = snapshot(fatal_markers=[{"marker": "BRMIX", "source_refs": ["progress:run:OUTCAR"]}])
        observed["progress"] = []
        observed["observation_number"] = sample_number
        digest = hashlib.sha256(background._json_bytes(observed)).hexdigest()
        first_digest = first_digest or digest
        last_digest = digest
        event = {
            "event_id": f"abnormal-{sample_number}", "monitor_id": state["monitor_id"],
            "event_type": "abnormal", "severity": "error", "observed_at": str(sample_number),
            "dedupe_key": "same-abnormal-episode", "snapshot_sha256": digest,
            "details": {"marker": "BRMIX", "source_ref": "progress:run:OUTCAR"}, "handled": False,
        }
        __import__("monitor_notifications").apply_notification_policy(state, [event], now=float(sample_number))
        background._append_event(directory, event, observed)

    events = background._load_events(directory)
    assert len(events) == 1
    assert events[0]["notification"]["eligible"] is True
    assert events[0]["notification"]["consecutive_observations"] == 3
    assert events[0]["first_snapshot_sha256"] == first_digest
    assert events[0]["snapshot_sha256"] == last_digest
    result = background.background_monitor_control({
        "action": "snapshot", "project_root": str(project),
        "monitor_id": state["monitor_id"], "event_id": events[0]["event_id"],
    })
    assert result["snapshot"]["observation_number"] == 3


def test_status_latest_snapshot_ref_can_be_read_directly(monitor_context):
    project, evidence = monitor_context
    monitor_id = "monitor.latest-snapshot"
    directory = evidence / "background-monitors" / monitor_id
    directory.mkdir(parents=True)
    state = monitor_state()
    state.update(monitor_id=monitor_id, status="completed", project_root=str(project))
    observed = {"status": "completed", "sample": "latest", "can_promote_to_success": False}
    digest = hashlib.sha256(background._json_bytes(observed)).hexdigest()
    state["last_snapshot_sha256"] = digest
    background._atomic_json(directory / "state.json", state)
    background._atomic_json(directory / "latest_snapshot.json", observed)

    status = background.background_monitor_control({
        "action": "status", "project_root": str(project), "monitor_id": monitor_id,
    })
    result = background.background_monitor_control({
        "action": "snapshot", "project_root": str(project), "monitor_id": monitor_id,
        "snapshot_ref": status["latest_snapshot_ref"],
    })

    assert result["status"] == "ok"
    assert result["snapshot_sha256"] == digest
    assert result["snapshot"] == observed


def test_suppressed_event_count_includes_acknowledged_events(monitor_context):
    project, evidence = monitor_context
    state = quiet_state(notification_profile="custom", wake_on=[])
    state["project_root"] = str(project)
    state["monitor_id"] = "monitor.suppressed-count"
    directory = evidence / "background-monitors" / state["monitor_id"]
    directory.mkdir(parents=True)
    background._atomic_json(directory / "state.json", state)
    observed = snapshot(fatal_markers=[{"marker": "BRMIX", "source_refs": ["progress:run:OUTCAR"]}])
    observed["progress"] = []
    background.monitor_tick(directory, state, lambda _args: observed)
    event_id = background._load_events(directory)[0]["event_id"]
    request = {"project_root": str(project), "monitor_id": state["monitor_id"]}
    before = background.background_monitor_control({**request, "action": "status"})["monitor"]
    assert before["suppressed_event_count"] == 1
    background.background_monitor_control({
        **request, "action": "acknowledge", "event_ids": [event_id],
    })
    after = background.background_monitor_control({**request, "action": "status"})["monitor"]
    assert after["suppressed_event_count"] == 1


def test_update_keeps_identity_deadline_snapshot_and_delivery_state(monitor_context, monkeypatch):
    project, evidence = monitor_context
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _: 99999)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _: 99999)
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    started = background.background_monitor_control(start_arguments(project, codex_thread_id="thread.test"))
    directory = evidence / "background-monitors" / started["monitor_id"]
    original = background._read_state(directory)
    original.update(last_snapshot_sha256="original-snapshot", sampled_count=12, poll_count=12)
    original["notification_state"] = {"conditions": {"abnormal|monitor": {"count": 2}}}
    background._atomic_json(directory / "state.json", original)
    result = background.background_monitor_control({
        "action": "update", "project_root": str(project), "monitor_id": started["monitor_id"],
        "notification_profile": "balanced", "poll_seconds": 180, "cooldown_seconds": 100,
    })
    updated = background._read_state(directory)
    assert result["status"] == "updated"
    assert updated["monitor_id"] == original["monitor_id"]
    assert updated["deadline"] == original["deadline"]
    assert updated["last_snapshot_sha256"] == original["last_snapshot_sha256"]
    assert updated["notification_state"] == original["notification_state"]
    assert updated["settings"]["job_ids"] == original["settings"]["job_ids"]
    assert updated["settings"]["codex_thread_id"] == original["settings"]["codex_thread_id"]
    assert updated["settings"]["effective_notification_profile"] == "balanced"
    # A worker that was sampling with the old state cannot overwrite the update.
    original["sampled_count"] += 1
    background._save_worker_state(directory, original)
    persisted = background._read_state(directory)
    assert persisted["settings"]["poll_seconds"] == 180
    assert persisted["settings"]["cooldown_seconds"] == 100
    assert persisted["sampled_count"] == 13
    assert [path.name for path in evidence.joinpath("background-monitors").iterdir() if path.is_dir()] == [started["monitor_id"]]


def test_update_reconciles_job_membership_in_place_and_keeps_binding(monitor_context, monkeypatch):
    project, evidence = monitor_context
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _: 99999)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _: 99999)
    started = background.background_monitor_control(start_arguments(project))
    directory = evidence / "background-monitors" / started["monitor_id"]
    original = background._read_state(directory)
    original["terminal_jobs"] = {"41544": "COMPLETED"}
    background._atomic_json(directory / "state.json", original)

    result = background.background_monitor_control({
        "action": "update",
        "project_root": str(project),
        "monitor_id": started["monitor_id"],
        "job_ids": ["41544", "41545", "41545"],
        "workdirs": ["/home/gengzi/yzw/zzh/relax", "/home/gengzi/yzw/zzh/relax-2"],
    })
    updated = background._read_state(directory)
    assert result["status"] == "updated"
    assert updated["monitor_id"] == original["monitor_id"]
    assert updated["deadline"] == original["deadline"]
    assert updated["settings"]["job_ids"] == ["41544", "41545"]
    assert updated["settings"]["workdirs"] == [
        "/home/gengzi/yzw/zzh/relax", "/home/gengzi/yzw/zzh/relax-2"
    ]
    assert updated["terminal_jobs"] == {"41544": "COMPLETED"}
    assert [path.name for path in evidence.joinpath("background-monitors").iterdir() if path.is_dir()] == [started["monitor_id"]]


def test_mode_update_does_not_extend_deadline(monitor_context, monkeypatch):
    project, evidence = monitor_context
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _: 99999)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _: 99999)
    started = background.background_monitor_control(start_arguments(project))
    directory = evidence / "background-monitors" / started["monitor_id"]
    deadline = background._read_state(directory)["deadline"]
    with pytest.raises(ValueError, match="immutable_fields"):
        background.background_monitor_control({
            "action": "update", "project_root": str(project), "monitor_id": started["monitor_id"],
            "max_seconds": 1000,
        })
    assert background._read_state(directory)["deadline"] == deadline


def convergence_snapshot(tmp_path, state, *, job_state="RUNNING"):
    from chem_compute_vasp.monitor_convergence import EVIDENCE_SCHEMA

    workdir = state["settings"]["workdirs"][0]
    observed = snapshot(job_state=job_state)
    observed["jobs"]["lookup_by_job"]["41544"].update(
        WorkDir=workdir, StartTime="2026-11-01T00:00:00Z", allocation_epoch="allocation.1",
    )
    observed["progress"] = []
    observed["convergence_evidence"] = {workdir: {
        "schema": EVIDENCE_SCHEMA, "workdir": workdir, "status": "observed",
        "outcar_mtime": time.time(), "outcar_sha256": "a" * 64,
        "input_texts": {"INCAR": "EDIFF=1e-5\nIBRION=-1\nNSW=0"},
        "electronic": {"cycles": 1, "all_cycles_converged": True, "last_cycle_converged": True},
        "normal_termination": True, "error_markers": [],
    }}
    return observed


@pytest.mark.parametrize("ending", ["COMPLETED", "FAILED", "TIMEOUT"])
def test_convergence_then_terminal_coalesces_only_success(tmp_path, queue_calls, ending):
    state = quiet_state()
    for _ in range(2):
        background.monitor_tick(tmp_path, state, lambda _args: convergence_snapshot(tmp_path, state))
    assert len(queue_calls) == 1
    background.monitor_tick(tmp_path, state, lambda _args: convergence_snapshot(tmp_path, state, job_state=ending))
    assert len(queue_calls) == (1 if ending == "COMPLETED" else 2)
    assert {e["event_type"] for e in background._load_events(tmp_path)} == {"scientific_converged", "terminal"}


def test_convergence_and_end_in_one_sample_produce_one_message(tmp_path, queue_calls):
    state = quiet_state()
    background.monitor_tick(tmp_path, state, lambda _args: convergence_snapshot(tmp_path, state, job_state="COMPLETED"))
    assert len(queue_calls) == 1
    assert "本阶段收敛已确认" in queue_calls[0][5]


def test_completed_scheduler_alone_and_stale_allocation_cannot_prove_convergence(tmp_path, queue_calls):
    state = quiet_state()
    value = convergence_snapshot(tmp_path, state, job_state="COMPLETED")
    value["convergence_evidence"][state["settings"]["workdirs"][0]]["outcar_mtime"] = 1
    background.monitor_tick(tmp_path, state, lambda _args: value)
    assert state["scientific_convergence"]["41544"]["status"] == "unknown"
    assert all(e["event_type"] != "scientific_converged" for e in background._load_events(tmp_path))


def test_failed_delivery_remains_retryable_under_notification_policy(tmp_path, monkeypatch):
    state = quiet_state(abnormal_min_consecutive=1)
    codes = iter([1, 0])
    monkeypatch.setattr(__import__('subprocess'), "run", lambda *args, **kwargs: SimpleNamespace(returncode=next(codes), stdout="", stderr=""))
    value = snapshot(fatal_markers=[{"marker": "BRMIX"}])
    background.monitor_tick(tmp_path, state, lambda _args: value)
    assert state["wake_count"] == 0
    background._dispatch_pending_wakeups(tmp_path, state)
    assert state["wake_count"] == 1
    assert background._dispatch_pending_wakeups(tmp_path, state) is None


def test_debug_can_wake_for_each_distinct_checkpoint(tmp_path, queue_calls):
    state = quiet_state(notification_profile="debug")
    for index in range(4):
        value = snapshot()
        workdir = state["settings"]["workdirs"][0]
        value["jobs"]["lookup_by_job"]["41544"].update(WorkDir=workdir, allocation_epoch="one")
        value["progress"][0].update(resolved_workdir=workdir, files={"CONTCAR": {"size": 10, "mtime_epoch_seconds": index}}, oszicar_tail=f"{index + 1} F= -10")
        background.monitor_tick(tmp_path, state, lambda _args, value=value: value)
    assert len(queue_calls) == 3


@pytest.mark.parametrize("notify_recovery", [False, True])
def test_recovery_message_is_opt_in_and_abnormal_recurrence_is_cooled(tmp_path, queue_calls, notify_recovery):
    state = quiet_state(abnormal_min_consecutive=1, recovery_notifications=notify_recovery)

    def abnormal(_args):
        value = snapshot(fatal_markers=[{"marker": "BRMIX"}])
        value["progress"] = []
        return value

    background.monitor_tick(tmp_path, state, abnormal)
    background.monitor_tick(tmp_path, state, lambda _args: snapshot())
    background.monitor_tick(tmp_path, state, abnormal)
    assert len(queue_calls) == (2 if notify_recovery else 1)
    # Read back from the DB as after restart; successful deliveries still block duplicates.
    background._atomic_json(tmp_path / "state.json", state)
    restored = background._read_state(tmp_path)
    background.monitor_tick(tmp_path, restored, abnormal)
    assert restored["wake_count"] == len(queue_calls)


def test_suppressed_terminal_after_convergence_settles_delivery_window(tmp_path, queue_calls):
    state = quiet_state()
    state["settings"].update(submission_followup=True, codex_thread_id="thread.test")
    background.monitor_tick(tmp_path, state, lambda _args: convergence_snapshot(tmp_path, state))
    background.monitor_tick(tmp_path, state, lambda _args: convergence_snapshot(tmp_path, state, job_state="COMPLETED"))
    assert state["status"] == "completed"
    assert len(queue_calls) == 1


def test_convergence_transport_batches_remain_bounded():
    from servers import remote_monitor_snapshot as remote

    workdirs = [f"/scratch/project/calculations/model_relax_{index:02}" for index in range(8)]
    batches = remote._monitor_request_batches(
        ["123"], workdirs, 32, include_parser_files=False, include_convergence_evidence=True,
    )
    assert [path for _, paths in batches for path in paths] == workdirs
    for jobs, paths in batches:
        command = remote.build_remote_vasp_monitor_snapshot_script(jobs, paths, 32, include_convergence_evidence=True)
        assert len(command) + 128 <= remote.MONITOR_REMOTE_COMMAND_MAX_CHARS


def test_concurrent_updates_merge_and_keep_handled_events(monitor_context, monkeypatch, queue_calls):
    project, evidence = monitor_context
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _: 99999)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _: 99999)
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _: True)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _: True)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _: True)
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    started = background.background_monitor_control(start_arguments(project, codex_thread_id="thread.test"))
    directory = evidence / "background-monitors" / started["monitor_id"]
    state = background._read_state(directory)
    background.monitor_tick(directory, state, lambda _args: snapshot(job_state="COMPLETED"))
    background._save_worker_state(directory, state)
    event_id = background._load_events(directory)[0]["event_id"]
    common = {"project_root": str(project), "monitor_id": started["monitor_id"]}
    background.background_monitor_control({**common, "action": "acknowledge", "event_ids": [event_id]})
    original_deadline = state["deadline"]
    with ThreadPoolExecutor(max_workers=2) as workers:
        futures = [workers.submit(background.background_monitor_control, {**common, "action": "update", **change}) for change in (
            {"cooldown_seconds": 42}, {"poll_seconds": 45},
        )]
        assert all(future.result()["status"] == "updated" for future in futures)
    restored = background._read_state(directory)
    assert restored["settings"]["cooldown_seconds"] == 42
    assert restored["settings"]["poll_seconds"] == 45
    assert restored["settings_revision"] == 2
    assert restored["deadline"] == original_deadline
    assert background._load_events(directory)[0]["handled"] is True
    assert background._dispatch_pending_wakeups(directory, restored) is None
    status = background.background_monitor_control({**common, "action": "status"})["monitor"]
    assert status["sampled_count"] == 1
    assert status["wake_count"] == 1
    assert status["last_sampled_at"]
    assert status["last_notified_at"]
    assert status["effective_notification_profile"] == "quiet_science"
    assert len(queue_calls) == 1


def test_accounting_start_time_keeps_convergence_and_terminal_on_same_allocation(tmp_path, queue_calls):
    from servers.remote_cluster import parse_sacct_jobs

    state = quiet_state()
    value = convergence_snapshot(tmp_path, state)
    job = value["jobs"]["lookup_by_job"]["41544"]
    job.pop("allocation_epoch")
    background.monitor_tick(tmp_path, state, lambda _args: value)
    ended = convergence_snapshot(tmp_path, state, job_state="COMPLETED")
    workdir = state["settings"]["workdirs"][0]
    ended["jobs"]["lookup_by_job"]["41544"] = parse_sacct_jobs(
        "JobID|State|WorkDir|Start|Submit|\n41544|COMPLETED|" + workdir + "|2026-11-01T00:00:00Z|2026-10-31T23:59:00Z|"
    )[0]
    background.monitor_tick(tmp_path, state, lambda _args: ended)
    assert len(queue_calls) == 1


def test_nullable_and_nested_scientific_profile_refs_resolve():
    from jsonschema import Draft202012Validator

    control_schema = background.background_monitor_tools()[0].input_schema
    assert "snapshot_ref" in control_schema["properties"]
    Draft202012Validator(control_schema).validate({"action": "update", "scientific_profile": None})
    schema = {"type": "object", "properties": {"monitor_options": background.submission_monitor_options_schema()}}
    profile = {
        "profile_id": "vasp.intact-adsorbate-identity", "profile_version": "1.0.0",
        "task_intent": "Keep H2 intact", "workdir": "/scratch/run",
        "adsorbate_atoms": [{"index": 0, "element": "H"}, {"index": 1, "element": "H"}],
        "required_bonds": [{"atom_i": 0, "atom_j": 1, "max_distance_angstrom": 1.0, "evidence_ref": "intent"}],
        "evidence_refs": [{"evidence_id": "intent", "evidence_kind": "user_intent", "citation": "H2 input", "scope": "one run", "version_or_date": "2026-11-27"}],
    }
    Draft202012Validator(schema).validate({"monitor_options": {"scientific_profile": profile}})

