from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from jsonschema import Draft202012Validator

TOOLS_MCP = Path(__file__).resolve().parents[3] / "tools" / "mcp"
if str(TOOLS_MCP) not in sys.path:
    sys.path.insert(0, str(TOOLS_MCP))

import project_background as background  # noqa: E402
from chem_compute_vasp.scientific_monitor import IntactAdsorbateMonitorProfile  # noqa: E402


@pytest.fixture
def monitor_context(monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    project_root = tmp_path / "project"
    evidence_root = tmp_path / "evidence"
    project_root.mkdir()
    evidence_root.mkdir()
    monkeypatch.setattr(
        __import__('project_monitor_config'),
        "configured_authorization_context",
        lambda _arguments: {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
        },
    )
    monkeypatch.setattr(
        __import__('project_monitor_registration'),
        "configured_authorization_context",
        lambda _arguments: {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
        },
    )
    monkeypatch.setattr(__import__('project_monitor_config'), "assert_no_reparse_path", lambda *_args: None)
    monkeypatch.setattr("chem_mcp_shared.normalize_remote_target", lambda _target: "yzw-cluster")
    return project_root, evidence_root


def start_arguments(project_root: Path, **overrides):
    return {
        "action": "start",
        "project_root": str(project_root),
        "target": "yzw-cluster",
        "remote_root": "/home/gengzi/yzw/zzh",
        "job_ids": ["41544"],
        "workdirs": ["/home/gengzi/yzw/zzh/relax"],
        "poll_seconds": 15,
        "max_seconds": 60,
        "stall_after": 3,
        **overrides,
    }


def monitor_state(*, stall_after: int = 3):
    return {
        "schema_version": background.MONITOR_SCHEMA,
        "monitor_id": "monitor.test",
        "status": "monitoring",
        "deadline": time.time() + 3600,
        "settings": {
            "job_ids": ["41544"],
            "workdirs": ["/home/gengzi/yzw/zzh/relax"],
            "poll_seconds": 60,
            "stall_after": stall_after,
        },
        "poll_count": 0,
        "consecutive_observation_failures": 0,
    }


def test_controls_keep_already_running_legacy_worker_signals(monitor_context, monkeypatch):
    project, evidence = monitor_context
    directory = evidence / "background-monitors" / "monitor.test"
    directory.mkdir(parents=True)
    state = monitor_state()
    (directory / "state.json").write_text(json.dumps(state))
    event = {"event_id": "legacy-event", "observed_at": "2026-11-26", "handled": False}
    (directory / "events.jsonl").write_text(json.dumps(event) + "\n")
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _: True)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _: True)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _: True)
    base = {"project_root": str(project), "monitor_id": "monitor.test"}
    background.background_monitor_control({
        **base, "action": "acknowledge", "event_ids": ["legacy-event"],
    })
    assert json.loads((directory / "handled.jsonl").read_text())["event_id"] == "legacy-event"
    background.background_monitor_control({**base, "action": "stop"})
    assert (directory / "stop").exists()
    # The old worker can still publish its final receipt without a stale DB shadow.
    state["status"] = "stopped"
    (directory / "state.json").write_text(json.dumps(state))
    assert background._read_state(directory)["status"] == "stopped"


def snapshot(*, job_state="RUNNING", fatal_markers=None, observed_at=None, status="completed"):
    return {
        "status": status,
        "snapshot_id": "snapshot.fixture",
        "observed_at": observed_at or datetime.now(UTC).isoformat(),
        "target": "yzw-cluster",
        "queue": {"jobs": [], "query": {"raw_match_count": 0, "parsed_job_count": 0}},
        "jobs": {
            "lookup_by_job": {
                "41544": {
                    "JobId": "41544",
                    "JobState": job_state,
                    "WorkDir": "/home/gengzi/yzw/zzh/relax",
                }
            },
            "errors_by_job": {},
            "accounting_by_job": {},
        },
        "progress": [
            {
                "workdir": "/home/gengzi/yzw/zzh/relax",
                "path_status": "observed",
                "files": {"OUTCAR": {"size": 1024}, "OSZICAR": {"size": 128}},
                "outcar_tail": "DAV: 1",
                "oszicar_tail": "1 F= -10.0",
                "vasp_err_tail": "",
            }
        ],
        "fatal_markers": fatal_markers or [],
        "warning_classes": [],
        "sources": [],
        "transport_receipt": {"status": "completed"},
    }


def test_start_binds_calling_thread_for_event_driven_wakeup(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, evidence_root = monitor_context
    child = SimpleNamespace(pid=4242)
    monkeypatch.setattr(__import__('subprocess'), "Popen", lambda *args, **kwargs: child)
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")

    result = background.background_monitor_control(
        start_arguments(
            project_root,
            walltime_minimum_loops=4,
            codex_thread_id="thread.test",
        )
    )

    assert result["status"] == "started"
    assert result["pid"] == 4242
    assert result["side_effects"].startswith("bounded read-only")
    assert result["codex_wakeup"]["enabled"] is True
    assert result["codex_wakeup"]["mode"] == "event_driven"
    assert result["codex_wakeup"]["thread_id"] == "thread.test"
    assert result["codex_wakeup"]["sampling_is_silent"] is True
    assert "prompt" not in result["codex_wakeup"]
    monitor_dir = evidence_root / "background-monitors" / result["monitor_id"]
    state = background._read_state(monitor_dir)
    assert state["settings"]["target"] == "yzw-cluster"
    assert state["settings"]["walltime_minimum_loops"] == 4
    assert state["settings"]["wake_on"] == sorted(background.DEFAULT_WAKEUP_EVENT_TYPES)
    assert state["codex_wakeup"]["thread_id"] == "thread.test"
    assert state["codex_wakeup"]["wake_on"] == sorted(background.DEFAULT_WAKEUP_EVENT_TYPES)
    assert state["source_sha256"] == background._source_fingerprint()


def test_sampling_is_silent_and_terminal_event_queues_once(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    state["project_root"] = "/tmp/project"
    calls = []

    def queue(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0, stdout="queued", stderr="")

    monkeypatch.setattr(__import__('subprocess'), "run", queue)

    running = snapshot(job_state="RUNNING")
    background.monitor_tick(directory, state, lambda _arguments: running)
    assert calls == []
    assert not (directory / "wakeup_receipts.jsonl").exists()

    terminal = snapshot(job_state="COMPLETED")
    state = background.monitor_tick(directory, state, lambda _arguments: terminal)
    events = background._load_events(directory)
    assert len(events) == 1
    assert events[0]["event_type"] == "terminal"
    assert state["last_wakeup"]["status"] == "queued"
    assert len(calls) == 1
    command, options = calls[0]
    assert command[:4] == ["/usr/bin/codex", "queue", "--thread", "thread.test"]
    assert command[-1] == "--resume"
    assert events[0]["event_id"] in command[5]
    assert options["timeout"] == background.WAKEUP_TIMEOUT_SECONDS

    assert background._dispatch_pending_wakeups(directory, state) is None
    assert len(calls) == 1


def test_failed_queue_delivery_retries_but_uncertain_delivery_does_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    state["project_root"] = "/tmp/project"
    event = {
        "event_id": "event.test",
        "monitor_id": state["monitor_id"],
        "event_type": "abnormal",
        "severity": "error",
        "observed_at": datetime.now(UTC).isoformat(),
        "dedupe_key": hashlib.sha256(b"event").hexdigest(),
        "snapshot_sha256": None,
        "snapshot_path": "latest_snapshot.json",
        "details": {},
        "handled": False,
    }
    assert background._append_event(directory, event)
    responses = iter(
        [
            SimpleNamespace(returncode=1, stdout="", stderr="failed"),
            SimpleNamespace(returncode=0, stdout="queued", stderr=""),
        ]
    )
    calls = []

    def queue(arguments, **kwargs):
        calls.append(arguments)
        return next(responses)

    monkeypatch.setattr(__import__('subprocess'), "run", queue)

    assert background._dispatch_pending_wakeups(directory, state)["status"] == "failed"
    assert background._dispatch_pending_wakeups(directory, state)["status"] == "queued"
    assert background._dispatch_pending_wakeups(directory, state) is None
    assert len(calls) == 2
    receipts = background._load_wakeup_receipts(directory)
    assert [row["status"] for row in receipts if row.get("finished_at")] == [
        "failed",
        "queued",
    ]


def test_terminal_delivery_counts_three_failures_and_stops_remote_observation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state.update(status="delivery_pending", delivery_deadline=time.time() + 60)
    state["settings"].update(monitor_kind="slurm", wake_on=["terminal"])
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    state["project_root"] = "/tmp/project"
    event = {
        "event_id": "event.terminal",
        "monitor_id": state["monitor_id"],
        "event_type": "terminal",
        "severity": "info",
        "observed_at": datetime.now(UTC).isoformat(),
        "dedupe_key": hashlib.sha256(b"terminal").hexdigest(),
        "snapshot_sha256": None,
        "snapshot_path": "latest_snapshot.json",
        "details": {"job_id": "41544", "scheduler_state": "COMPLETED"},
        "handled": False,
    }
    assert background._append_event(directory, event)
    calls = []

    def queue(command, **_kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=1, stdout="", stderr="queue failed")

    monkeypatch.setattr(__import__('subprocess'), "run", queue)

    for attempt in (1, 2, 3):
        state = background.monitor_tick(
            directory,
            state,
            lambda _arguments: pytest.fail("terminal delivery must not query Slurm"),
        )
        assert state["status"] == (
            "delivery_failed" if attempt == 3 else "delivery_pending"
        )

    receipts = [
        row
        for row in background._load_wakeup_receipts(directory)
        if row.get("finished_at")
    ]
    assert len(calls) == 3
    assert [row["status"] for row in receipts] == ["failed", "failed", "failed"]
    assert [row["attempt_numbers"]["event.terminal"] for row in receipts] == [1, 2, 3]


def test_wake_on_filters_events_without_disabling_event_recording(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"]["wake_on"] = ["terminal"]
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    state["project_root"] = "/tmp/project"
    calls = []
    monkeypatch.setattr(
        __import__('subprocess'),
        "run",
        lambda command, **_kwargs: calls.append(command)
        or SimpleNamespace(returncode=0, stdout="queued", stderr=""),
    )

    abnormal = {
        "event_id": "event.abnormal",
        "monitor_id": state["monitor_id"],
        "event_type": "abnormal",
        "severity": "error",
        "observed_at": datetime.now(UTC).isoformat(),
        "dedupe_key": hashlib.sha256(b"abnormal").hexdigest(),
        "snapshot_sha256": None,
        "snapshot_path": "latest_snapshot.json",
        "details": {},
        "handled": False,
    }
    assert background._append_event(directory, abnormal)
    assert background._dispatch_pending_wakeups(directory, state) is None
    assert calls == []

    terminal = {**abnormal, "event_id": "event.terminal", "event_type": "terminal", "dedupe_key": hashlib.sha256(b"terminal").hexdigest()}
    assert background._append_event(directory, terminal)
    assert background._dispatch_pending_wakeups(directory, state)["status"] == "queued"
    assert len(calls) == 1
    assert "event.terminal" in calls[0][5]
    assert "event.abnormal" not in calls[0][5]


def test_empty_wake_on_records_event_without_automatic_wakeup(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"]["wake_on"] = []
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    calls = []
    monkeypatch.setattr(__import__('subprocess'), "run", lambda *args, **kwargs: calls.append(args))

    terminal = {
        "event_id": "event.terminal",
        "monitor_id": state["monitor_id"],
        "event_type": "terminal",
        "severity": "info",
        "observed_at": datetime.now(UTC).isoformat(),
        "dedupe_key": hashlib.sha256(b"terminal").hexdigest(),
        "snapshot_sha256": None,
        "snapshot_path": "latest_snapshot.json",
        "details": {},
        "handled": False,
    }
    assert background._append_event(directory, terminal)
    assert background._dispatch_pending_wakeups(directory, state) is None
    assert calls == []
    assert background._load_events(directory)[0]["event_id"] == "event.terminal"


def test_start_rejects_unknown_wakeup_event(monitor_context):
    project_root, _ = monitor_context
    result = background._guarded(
        start_arguments(project_root, wake_on=["periodic_status"])
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["monitor_wake_on_invalid"]


def test_start_rejects_unbounded_walltime_loop_count(monitor_context):
    project_root, _ = monitor_context
    result = background._guarded(
        start_arguments(project_root, walltime_minimum_loops=101)
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["walltime_minimum_loops_out_of_range"]


def test_intact_adsorbate_profile_requires_explicit_task_and_evidence(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    monkeypatch.setattr(__import__('subprocess'), "Popen", lambda *args, **kwargs: SimpleNamespace(pid=1234))
    profile = {
        "profile_id": "vasp.intact-adsorbate-identity",
        "profile_version": "1.0.0",
        "task_intent": "Keep this selected free-energy node as the intact adsorbate.",
        "workdir": "/home/gengzi/yzw/zzh/adsorption/relax",
        "adsorbate_atoms": [
            {"index": 0, "element": "C"},
            {"index": 1, "element": "O"},
        ],
        "required_bonds": [
            {
                "atom_i": 0,
                "atom_j": 1,
                "max_distance_angstrom": 1.8,
                "evidence_ref": "target-molecule",
            }
        ],
        "evidence_refs": [
            {
                "evidence_id": "target-molecule",
                "evidence_kind": "user_intent",
                "citation": "Caller-declared adsorbate target identity.",
                "scope": "This selected free-energy node.",
                "version_or_date": "2026-11-08",
            }
        ],
    }
    result = background._guarded(
        start_arguments(
            project_root,
            workdirs=[profile["workdir"]],
            scientific_profile=profile,
            codex_thread_id="",
        )
    )
    assert result["status"] == "started"
    assert result["codex_wakeup"]["enabled"] is False

    profile["evidence_refs"] = []
    blocked = background._guarded(
        start_arguments(
            project_root,
            workdirs=[profile["workdir"]],
            scientific_profile=profile,
            codex_thread_id="",
        )
    )
    assert blocked["status"] == "blocked"


def test_background_monitor_publishes_resolvable_science_profile_schema():
    schema = background.background_monitor_tools()[0].input_schema
    profile = {
        "profile_id": "vasp.intact-adsorbate-identity",
        "profile_version": "1.0.0",
        "task_intent": "Keep the selected free-energy node as the intact adsorbate.",
        "workdir": "/home/gengzi/yzw/zzh/adsorption/relax",
        "adsorbate_atoms": [{"index": 0, "element": "C"}, {"index": 1, "element": "O"}],
        "required_bonds": [
            {"atom_i": 0, "atom_j": 1, "max_distance_angstrom": 1.8, "evidence_ref": "target"}
        ],
        "evidence_refs": [
            {
                "evidence_id": "target",
                "evidence_kind": "user_intent",
                "citation": "Caller-declared adsorbate target identity.",
                "scope": "One selected free-energy node.",
                "version_or_date": "2026-11-08",
            }
        ],
    }
    arguments = {
        "action": "start",
        "project_root": "/tmp/project",
        "target": "yzw-cluster",
        "remote_root": "/home/gengzi/yzw/zzh",
        "job_ids": ["41544"],
        "workdirs": [profile["workdir"]],
        "scientific_profile": profile,
    }
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(arguments)
    assert "scientific_identity_violation_persistent" in schema["properties"]["wake_on"]["items"]["enum"]
    assert "default" not in schema["properties"]["wake_on"]


def test_slurm_monitor_schema_and_runtime_select_slurm_defaults(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    schema = background.background_monitor_tools()[0].input_schema
    arguments = {
        "action": "start",
        "monitor_kind": "slurm",
        "project_root": str(project_root),
        "target": "yzw-cluster",
        "job_ids": ["41544"],
    }
    Draft202012Validator(schema).validate(arguments)
    assert "default" not in schema["properties"]["stall_after"]
    assert "default" not in schema["properties"]["walltime_minimum_loops"]
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    arguments["codex_thread_id"] = "thread.test"

    settings = background._validated_start(arguments)

    assert settings["wake_on"] == sorted(background.DEFAULT_SLURM_WAKEUP_EVENT_TYPES)


def test_slurm_monitor_does_not_treat_unverified_session_id_as_thread(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    arguments = {
        "action": "start",
        "monitor_kind": "slurm",
        "project_root": str(project_root),
        "target": "yzw-cluster",
        "job_ids": ["41544"],
    }
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    monkeypatch.setenv("CODEX_SESSION_ID", "session.unverified")
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")

    with pytest.raises(ValueError, match="monitor_current_codex_thread_required"):
        background._validated_start(arguments)


def test_slurm_monitor_ignores_shared_process_thread_environment(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    arguments = {
        "action": "start",
        "monitor_kind": "slurm",
        "project_root": str(project_root),
        "target": "yzw-cluster",
        "job_ids": ["41544"],
    }
    monkeypatch.setenv("CODEX_THREAD_ID", "current-chat-from-parent-process")
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")

    with pytest.raises(ValueError, match="monitor_current_codex_thread_required"):
        background._validated_start(arguments)


def test_unbound_slurm_submission_never_starts_worker_from_process_environment(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, evidence_root = monitor_context
    monkeypatch.setenv("CODEX_THREAD_ID", "thread.shared-process")
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda *_: pytest.fail("unbound monitor spawned"))
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda *_: pytest.fail("unbound monitor spawned"))

    result = background.register_submission_monitor(
        {
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "execute": True,
            "background_monitor": True,
        },
        {
            "status": "submitted",
            "scheduler": "slurm",
            "job_id": "123",
            "submission_performed": True,
        },
    )

    assert result["status"] == "failed"
    assert result["reason"] == "monitor_current_codex_thread_required"
    assert result["submission_preserved"] is True
    assert not list((evidence_root / "background-monitors").glob("*/state.json"))


def test_vasp_submission_registers_scientific_monitor_at_bound_workdir(monitor_context, monkeypatch):
    project_root, evidence_root = monitor_context
    calls = []
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda directory: calls.append(directory) or 42)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda directory: calls.append(directory) or 42)
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    remote_root = "/scratch/project"
    arguments = {
        "project_root": str(project_root), "target": "yzw-cluster", "execute": True,
        "engine": "vasp", "remote_root": remote_root, "remote_workdir": remote_root + "/relax",
        "codex_thread_id": "thread.bound",
    }
    submitted = {"status": "submitted", "scheduler": "slurm", "job_id": "123"}
    registration = background.register_submission_monitor(arguments, submitted)
    assert registration["status"] == "registered"
    state_path = evidence_root / "background-monitors" / registration["monitor_id"] / "state.json"
    monitor = background._read_state(state_path.parent)
    assert monitor["settings"]["monitor_kind"] == "vasp"
    assert monitor["settings"]["workdirs"] == [arguments["remote_workdir"]]
    assert monitor["settings"]["effective_notification_profile"] == "quiet_science"
    assert "scientific_converged" in monitor["settings"]["wake_on"]
    assert "scientific_progress_needs_diagnosis" not in monitor["settings"]["wake_on"]
    assert registration["next_wait_point"] == "background_monitor_events"
    assert background.register_submission_monitor(arguments, submitted)["registration_reused"]
    assert len(calls) == 1


def test_running_vasp_monitor_reports_scf_diagnosis_without_qualifying(tmp_path):
    state = monitor_state()
    workdir = state["settings"]["workdirs"][0]
    started = datetime.now(UTC)
    for index in range(3):
        observed = snapshot(observed_at=(started + timedelta(minutes=index)).isoformat())
        observed["jobs"]["lookup_by_job"]["41544"].update(
            WorkDir=workdir, RunTime="00:10:00", TimeLimit="01:00:00",
        )
        observed["progress"][0].update(
            resolved_workdir=workdir,
            outcar_tail=f"NELM = 60\nIteration 1({57 + index})\nLOOP: cpu time 10: real time 15\n",
            oszicar_tail=f"DAV: {57 + index} -4.000000E+02\n",
            files={
                "OUTCAR": {"size": 1024 + index, "mtime_epoch_seconds": 100 + index},
                "CONTCAR": {"exists": False, "size": None},
            },
        )
        state = background.monitor_tick(tmp_path, state, lambda _arguments, observed=observed: observed)

    progress = state["last_summary"]["scientific_progress"][0]
    assert progress["electronic_step"] == 59
    assert progress["ionic_steps_completed"] == 0
    assert progress["scf_cap_reached"] is False
    assert progress["last_output_mtime_epoch_seconds"] == 102
    assert progress["checkpoint_mtime_epoch_seconds"] is None
    assert progress["remaining_walltime_seconds"] == 3000
    assert state["last_summary"]["can_promote_to_success"] is False
    events = background._load_events(tmp_path)
    assert [event["event_type"] for event in events] == ["scientific_progress_needs_diagnosis"]


def test_vasp_monitor_reports_scheduler_change_and_new_checkpoint_once(tmp_path):
    state = monitor_state()
    workdir = state["settings"]["workdirs"][0]

    def observe(scheduler_state, *, checkpoint_time=None):
        observed = snapshot(job_state=scheduler_state)
        observed["jobs"]["lookup_by_job"]["41544"].update(WorkDir=workdir, StartTime="now")
        observed["progress"][0].update(resolved_workdir=workdir)
        if checkpoint_time is not None:
            observed["progress"][0]["files"]["CONTCAR"] = {
                "exists": True, "size": 64, "mtime_epoch_seconds": checkpoint_time,
            }
            observed["progress"][0]["outcar_tail"] = "FORCES max atom 0.041\n"
        return background.monitor_tick(tmp_path, state, lambda _arguments: observed)

    observe("PENDING")
    observe("RUNNING", checkpoint_time=123)
    observe("RUNNING", checkpoint_time=124)
    observe("RUNNING", checkpoint_time=124)
    assert [event["event_type"] for event in background._load_events(tmp_path)] == [
        "scheduler_state_changed", "checkpoint_updated",
    ]
    assert state["last_summary"]["scientific_progress"][0]["max_force_ev_per_ang"] == 0.041
    assert state["last_summary"]["can_promote_to_success"] is False


def test_slurm_monitor_preserves_all_task_refs_for_array_wakeup(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    arguments = {
        "action": "start",
        "monitor_kind": "slurm",
        "project_root": str(project_root),
        "target": "yzw-cluster",
        "job_ids": ["41544", "41545"],
        "codex_thread_id": "thread.array",
        "task_refs": ["/project/tasks/array-0.json", "/project/tasks/array-1.json"],
    }

    with background.sdk_monitor_thread_binding("thread.array"):
        settings = background._validated_start(arguments)

    assert settings["task_ref"] == "/project/tasks/array-0.json"
    assert settings["task_refs"] == [
        "/project/tasks/array-0.json",
        "/project/tasks/array-1.json",
    ]
    message = background._codex_wakeup_message(
        "slurm.array",
        str(project_root),
        "/evidence/monitor",
        ["event.array"],
        ["terminal"],
        state={"settings": settings},
    )
    assert "task_ref=/project/tasks/array-0.json;/project/tasks/array-1.json" in message


def test_array_submission_registration_passes_all_task_record_paths(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    starts = []

    def fake_start(arguments):
        starts.append(dict(arguments))
        return {"status": "started", "monitor_id": "slurm.array"}

    monkeypatch.setattr(__import__('project_monitor_control'), "_start", fake_start)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_start", fake_start)
    task_refs = ["/project/tasks/array-0.json", "/project/tasks/array-1.json"]
    result = background.register_submission_monitor(
        {
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "execute": True,
            "codex_thread_id": "thread.array",
        },
        {
            "status": "submitted",
            "scheduler": "slurm",
            "job_ids": ["41544_0", "41544_1"],
            "task_record_path": task_refs[0],
            "task_record_paths": task_refs,
            "submission_performed": True,
        },
    )

    assert result["status"] == "registered"
    assert starts[0]["job_ids"] == ["41544_0", "41544_1"]
    assert starts[0]["task_refs"] == task_refs


def test_slurm_monitor_rejects_duplicate_or_oversized_task_refs(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    base = {
        "action": "start",
        "monitor_kind": "slurm",
        "project_root": str(project_root),
        "target": "yzw-cluster",
        "job_ids": ["41544", "41545"],
        "codex_thread_id": "thread.array",
    }

    with background.sdk_monitor_thread_binding("thread.array"):
        with pytest.raises(ValueError, match="monitor_task_refs_invalid"):
            background._validated_start(
                {**base, "task_refs": ["/project/tasks/a.json", "/project/tasks/a.json"]}
            )
        with pytest.raises(ValueError, match="monitor_task_ref_invalid"):
            background._validated_start(
                {**base, "task_refs": ["x" * 4097]}
            )


def test_slurm_monitor_accepts_full_native_array_child_id_bound(
    monitor_context, monkeypatch: pytest.MonkeyPatch
):
    project_root, _evidence_root = monitor_context
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/usr/bin/codex")
    settings = background._validated_start(
        {
            "action": "start",
            "monitor_kind": "slurm",
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "job_ids": [str(index) for index in range(100)],
            "codex_thread_id": "thread.array",
        }
    )

    assert len(settings["job_ids"]) == 100


def test_intact_adsorbate_monitor_preserves_evidence_and_wakes_after_confirmation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    workdir = "/home/gengzi/yzw/zzh/adsorption/relax"
    profile = IntactAdsorbateMonitorProfile.model_validate(
        {
            "profile_id": "vasp.intact-adsorbate-identity",
            "profile_version": "1.0.0",
            "task_intent": "Keep this selected free-energy node as the intact adsorbate.",
            "workdir": workdir,
            "adsorbate_atoms": [
                {"index": 0, "element": "C"},
                {"index": 1, "element": "O"},
                {"index": 2, "element": "H"},
            ],
            "required_bonds": [
                {"atom_i": 0, "atom_j": 1, "max_distance_angstrom": 1.8, "evidence_ref": "target"},
                {"atom_i": 1, "atom_j": 2, "max_distance_angstrom": 1.2, "evidence_ref": "target"},
            ],
            "confirm_observations": 2,
            "evidence_refs": [
                {
                    "evidence_id": "target",
                    "evidence_kind": "user_intent",
                    "citation": "Caller-declared target and initial structure.",
                    "scope": "One selected adsorption free-energy node.",
                    "version_or_date": "2026-11-08",
                }
            ],
        }
    )
    poscar = """intact adsorbate fixture
1.0
10 0 0
0 10 0
0 0 10
C O H
1 1 1
Direct
0.98 0 0
0.10 0 0
0.18 0 0
"""
    damaged_one = poscar.replace("0.10 0 0", "0.20 0 0").replace("0.18 0 0", "0.28 0 0")
    damaged_two = poscar.replace("0.10 0 0", "0.21 0 0").replace("0.18 0 0", "0.29 0 0")

    def parser_log(name: str, text: str):
        path = f"{workdir}/{name}"
        return {
            "logical_name": name,
            "source_ref": f"parser_file:{path}",
            "tail": text,
            "truncated": False,
            "path_observation": {
                "logical_name": name,
                "path_domain": "remote_posix",
                "requested_path": path,
                "resolved_path": path,
                "missing_policy": "required",
                "status": "observed",
                "exists": True,
                "byte_size": len(text.encode()),
            },
        }

    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"]["workdirs"] = [workdir]
    state["settings"]["scientific_profile"] = profile.model_dump(mode="json")
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    state["project_root"] = "/tmp/project"
    queued = []
    monkeypatch.setattr(
        __import__('subprocess'),
        "run",
        lambda command, **_kwargs: queued.append(command)
        or SimpleNamespace(returncode=0, stdout="queued", stderr=""),
    )

    first = snapshot(job_state="RUNNING")
    first["logs"] = [parser_log("POSCAR", poscar), parser_log("CONTCAR", damaged_one)]
    first["observed_at"] = "2026-11-08T01:00:00+00:00"
    background.monitor_tick(directory, state, lambda _arguments: first)
    first_events = background._load_events(directory)
    assert [event["event_type"] for event in first_events] == ["scientific_identity_suspect"]
    assert first_events[0]["details"]["automatic_remote_action"] == "none"

    second = snapshot(job_state="RUNNING")
    second["logs"] = [parser_log("POSCAR", poscar), parser_log("CONTCAR", damaged_two)]
    second["observed_at"] = "2026-11-08T01:01:00+00:00"
    state = background.monitor_tick(directory, state, lambda _arguments: second)
    events = background._load_events(directory)
    assert [event["event_type"] for event in events] == [
        "scientific_identity_suspect",
        "scientific_identity_violation_persistent",
    ]
    assert events[1]["details"]["confirmation_observations"] == 2
    assert sum(command[1:2] == ["queue"] for command in queued) == 2
    assert not (directory / "stop").exists()
    for event in events:
        stored = background._stored_json(directory / f"snapshot-{event['snapshot_sha256']}.json")
        assert hashlib.sha256(background._json_bytes(stored)).hexdigest() == event["snapshot_sha256"]
        assert stored["scientific_classification"]["contcar_sha256"]


def test_unbound_monitor_records_events_without_queueing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    calls = []
    monkeypatch.setattr(__import__('subprocess'), "run", lambda *a, **k: calls.append(a))

    background.monitor_tick(directory, state, lambda _arguments: snapshot(job_state="COMPLETED"))

    assert len(background._load_events(directory)) == 1
    assert calls == []
    assert not (directory / "wakeup_receipts.jsonl").exists()


def test_explicit_empty_thread_id_disables_automatic_binding(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("CODEX_THREAD_ID", "thread.inherited")
    assert background._codex_thread_id({"codex_thread_id": ""}) is None


def test_start_rejects_workdir_outside_declared_project(monitor_context):
    project_root, _ = monitor_context
    result = background._guarded(
        start_arguments(project_root, workdirs=["/home/gengzi/yzw/other/run"])
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["monitor_workdir_outside_remote_root"]


def test_isolated_worker_bootstrap_runs_from_installed_script_path(tmp_path: Path):
    directory = tmp_path / "monitor"
    directory.mkdir()
    (directory / "stop").touch()
    background._atomic_json(
        directory / "state.json",
        {
            "schema_version": background.MONITOR_SCHEMA,
            "monitor_id": "monitor.bootstrap",
            "status": "starting",
            "deadline": time.time() + 60,
            "source_sha256": background._source_fingerprint(),
        },
    )

    result = subprocess.run(
        [sys.executable, "-I", str(Path(background.__file__).resolve()), str(directory)],
        capture_output=True,
        check=False,
        timeout=15,
        env={**__import__("os").environ, "PYTHONDONTWRITEBYTECODE": "1"},
    )

    assert result.returncode == 0, result.stderr.decode("utf-8", errors="replace")
    state = background._read_state(directory)
    assert state["status"] == "stopped"


def test_status_marks_exited_worker_failed_and_emits_event(monitor_context, monkeypatch):
    project_root, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.exited"
    directory.mkdir(parents=True)
    background._atomic_json(
        directory / "state.json",
        {**monitor_state(), "monitor_id": "monitor.exited", "status": "starting"},
    )
    background._atomic_json(directory / "process.json", {"pid": 4242})

    def exited(_pid, _signal):
        raise ProcessLookupError

    monkeypatch.setattr(__import__('os'), "kill", exited)
    result = background.background_monitor_control(
        {
            "action": "status",
            "project_root": str(project_root),
            "monitor_id": "monitor.exited",
        }
    )

    assert result["monitor"]["status"] == "failed"
    assert result["monitor"]["error"] == "worker_exited_without_terminal_receipt"
    assert result["recent_events"][0]["event_type"] == "worker_failed"


def test_status_marks_exited_running_worker_failed(monitor_context, monkeypatch):
    project_root, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.running-exited"
    directory.mkdir(parents=True)
    background._atomic_json(
        directory / "state.json",
        {**monitor_state(), "monitor_id": "monitor.running-exited", "status": "running"},
    )
    background._atomic_json(directory / "process.json", {"pid": 4242})
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _directory: False)

    result = background.background_monitor_control(
        {
            "action": "status",
            "project_root": str(project_root),
            "monitor_id": "monitor.running-exited",
        }
    )

    assert result["monitor"]["status"] == "failed"
    assert result["monitor"]["error"] == "worker_exited_without_terminal_receipt"
    assert result["recent_events"][0]["event_type"] == "worker_failed"


def test_startup_recovery_restarts_dead_active_worker(monitor_context, monkeypatch):
    _project_root, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.recover"
    directory.mkdir(parents=True)
    state = {
        **monitor_state(),
        "monitor_id": "monitor.recover",
        "status": "monitoring",
        "settings": {**monitor_state()["settings"], "monitor_kind": "slurm"},
    }
    background._atomic_json(directory / "state.json", state)
    background._atomic_json(directory / "process.json", {"pid": 4242})
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _directory: 5151)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _directory: 5151)

    result = background.recover_background_monitors(evidence_root)

    assert result["status"] == "ok"
    assert result["scanned"] == 1
    assert result["restarted"] == 1
    recovered = background._read_state(directory)
    assert recovered["status"] == "starting"
    assert recovered["recovery_count"] == 1
    assert directory in __import__("monitor_storage").registered_directories(evidence_root)


def test_startup_recovery_restarts_active_state_without_process_receipt(
    monitor_context, monkeypatch
):
    _project_root, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.missing-process"
    directory.mkdir(parents=True)
    state = {
        **monitor_state(),
        "monitor_id": "monitor.missing-process",
        "status": "starting",
        "settings": {**monitor_state()["settings"], "monitor_kind": "slurm"},
    }
    background._atomic_json(directory / "state.json", state)
    spawned = []
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda path: spawned.append(path) or 5151)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda path: spawned.append(path) or 5151)

    result = background.recover_background_monitors(evidence_root)

    assert result["status"] == "ok"
    assert result["restarted"] == 1
    assert spawned == [directory]
    recovered = background._read_state(directory)
    assert recovered["status"] == "starting"
    assert recovered["recovery_count"] == 1


@pytest.mark.parametrize("monitor_kind", ["vasp", "slurm"])
def test_host_bound_monitor_resumes_with_compatible_updated_source(
    monitor_context, monkeypatch, monitor_kind,
):
    project_root, _ = monitor_context
    thread_id = "01234567-89ab-cdef-abcd-0123456789ab"
    monkeypatch.setattr(__import__('project_monitor_config'), "_codex_cli_path", lambda: "/test/codex")
    monkeypatch.setattr(__import__('project_monitor_registration'), "_source_fingerprint", lambda: "old-source")
    monkeypatch.setattr(__import__('project_monitor_worker'), "_source_fingerprint", lambda: "old-source")
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _directory: 5151)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _directory: 5151)
    arguments = start_arguments(project_root)
    if monitor_kind == "slurm":
        arguments.pop("workdirs")
        arguments.pop("stall_after")
    with background.sdk_monitor_thread_binding(thread_id):
        receipt = background.background_monitor_control({
            **arguments,
            "monitor_kind": monitor_kind,
            "codex_thread_id": thread_id,
        })
    directory = Path(receipt["monitor_dir"])
    previous = background._read_state(directory)
    previous.update(status="delivery_pending", poll_count=4, last_event_id="old-event")
    background._atomic_json(directory / "state.json", previous)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_source_fingerprint", lambda: "new-source")
    monkeypatch.setattr(__import__('project_monitor_worker'), "_source_fingerprint", lambda: "new-source")
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _directory: False)

    def finish(_directory, state, _provider):
        assert state["status"] == "delivery_pending"
        assert state["poll_count"] == 4
        assert state["deadline"] == previous["deadline"]
        assert state["last_event_id"] == "old-event"
        assert state["codex_wakeup"]["thread_id"] == thread_id
        return {**state, "status": "completed"}

    monkeypatch.setattr(__import__('project_monitor_worker'), "monitor_tick", finish)
    result = background.background_monitor_control({
        "action": "recover",
        "project_root": str(project_root),
        "monitor_id": receipt["monitor_id"],
    })
    assert result["status"] == "recovered"
    background.run_worker(directory)
    current = background._read_state(directory)
    assert current["source_sha256"] == "new-source"
    assert current["status"] == "completed"
    assert background._load_events(directory) == []


def test_startup_recovery_preserves_terminal_state_written_during_pid_probe(
    monitor_context, monkeypatch,
):
    _, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.terminal-race"
    directory.mkdir(parents=True)
    state = monitor_state()
    background._atomic_json(directory / "state.json", state)

    def worker_just_finished(path):
        background._atomic_json(path / "state.json", {**state, "status": "completed"})
        return False

    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", worker_just_finished)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", worker_just_finished)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", worker_just_finished)
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _: pytest.fail("restarted completed worker"))
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _: pytest.fail("restarted completed worker"))

    assert background.recover_background_monitors(evidence_root)["restarted"] == 0
    assert background._read_state(directory)["status"] == "completed"


@pytest.mark.parametrize("binding_kind", ["legacy", "wrong_thread", "incompatible_version"])
def test_changed_worker_blocks_incompatible_or_untrusted_records(tmp_path, monkeypatch, binding_kind):
    thread_id = "01234567-89ab-cdef-abcd-0123456789ab"
    state = monitor_state()
    state.update(source_sha256="old-source", codex_wakeup={"enabled": True, "thread_id": thread_id})
    state["settings"].update(monitor_kind="vasp", codex_thread_id=thread_id)
    if binding_kind != "legacy":
        state["sdk_resume_binding"] = {
            "version": "incompatible" if binding_kind == "incompatible_version" else background.MONITOR_RESUME_VERSION,
            "thread_id": "not-the-same-thread" if binding_kind == "wrong_thread" else thread_id,
        }
    background._atomic_json(tmp_path / "state.json", state)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_source_fingerprint", lambda: "new-source")
    monkeypatch.setattr(__import__('project_monitor_worker'), "_source_fingerprint", lambda: "new-source")
    deliveries = []
    monkeypatch.setattr(__import__('project_monitor_process'), "_dispatch_pending_wakeups", lambda *_args: deliveries.append(True))
    monkeypatch.setattr(__import__('project_monitor_worker'), "_dispatch_pending_wakeups", lambda *_args: deliveries.append(True))
    monkeypatch.setattr(__import__('project_monitor_worker'), "monitor_tick", lambda *_args: pytest.fail("monitor resumed"))

    background.run_worker(tmp_path)

    assert background._read_state(tmp_path)["status"] == "blocked"
    assert background._load_events(tmp_path)[0]["details"]["failure_class"] == "worker_source_changed"
    assert deliveries == []


def test_startup_recovery_scans_project_scoped_monitor_roots(monitor_context, monkeypatch):
    _project_root, evidence_root = monitor_context
    directory = evidence_root / "projects" / "project-hash" / "background-monitors" / "monitor.nested"
    directory.mkdir(parents=True)
    state = {
        **monitor_state(),
        "monitor_id": "monitor.nested",
        "status": "monitoring",
        "settings": {**monitor_state()["settings"], "monitor_kind": "slurm"},
    }
    background._atomic_json(directory / "state.json", state)
    background._atomic_json(directory / "process.json", {"pid": 4242})
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _directory: 5151)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _directory: 5151)

    result = background.recover_background_monitors(evidence_root)

    assert result["scanned"] == 1
    assert result["restarted"] == 1
    recovered = background._read_state(directory)
    assert recovered["status"] == "starting"


def test_worker_probe_rejects_reused_pid_with_wrong_command(tmp_path, monkeypatch):
    directory = tmp_path / "monitor"
    directory.mkdir()
    background._atomic_json(
        directory / "process.json",
        {
            "pid": 4242,
            "command": "/expected/project_background.py",
            "directory": str(directory),
        },
    )
    monkeypatch.setattr(__import__('os'), "kill", lambda _pid, _signal: None)
    monkeypatch.setattr(
        __import__('subprocess'),
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(
            returncode=0,
            stdout="/usr/bin/python /other/project_background.py /other/monitor\n",
            stderr="",
        ),
    )

    assert background._worker_is_alive(directory) is False


def test_recover_action_restarts_before_marking_dead_worker_failed(monitor_context, monkeypatch):
    project_root, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.recover-action"
    directory.mkdir(parents=True)
    background._atomic_json(
        directory / "state.json",
        {**monitor_state(), "monitor_id": "monitor.recover-action"},
    )
    background._atomic_json(directory / "process.json", {"pid": 4242})
    monkeypatch.setattr(__import__('project_monitor_control'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_process'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_worker_is_alive", lambda _directory: False)
    monkeypatch.setattr(__import__('project_monitor_control'), "_spawn_worker", lambda _directory: 5151)
    monkeypatch.setattr(__import__('project_monitor_registration'), "_spawn_worker", lambda _directory: 5151)

    result = background.background_monitor_control({
        "action": "recover",
        "project_root": str(project_root),
        "monitor_id": "monitor.recover-action",
    })

    assert result["status"] == "recovered"
    assert result["pid"] == 5151
    assert background._load_events(directory) == []


def test_slurm_deadline_delivery_preserves_expired_status(tmp_path: Path, monkeypatch):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    now = time.time()
    state["deadline"] = now - 1
    state["settings"].update(monitor_kind="slurm", wake_on=["monitor_completed"])
    state["project_root"] = "/tmp/project"
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    monkeypatch.setattr(
        __import__('subprocess'),
        "run",
        lambda *_args, **_kwargs: SimpleNamespace(returncode=0, stdout="queued", stderr=""),
    )

    result = background.monitor_tick(
        directory, state, lambda _arguments: pytest.fail("expired monitor must not query Slurm"), now=now
    )

    assert result["status"] == "expired"
    assert result["completion_reason"] == "deadline_reached"
    assert result["task_complete"] is False
    event = background._load_events(directory)[0]
    assert event["details"]["remaining_job_ids"] == ["41544"]
    assert event["details"]["task_complete"] is False


def test_windows_worker_probe_uses_read_only_tasklist(monkeypatch):
    calls = []

    def tasklist(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0, stdout='"python.exe","4242","Console","1","10,000 K"\r\n')

    monkeypatch.setattr(__import__('subprocess'), "run", tasklist)

    assert background._windows_pid_is_alive(4242) is True
    assert calls[0][0] == ["tasklist", "/FI", "PID eq 4242", "/FO", "CSV", "/NH"]
    assert calls[0][1]["timeout"] == 5


def test_terminal_event_keeps_immutable_snapshot_and_deduplicates(
    monitor_context,
):
    project_root, _evidence_root = monitor_context
    directory = background._monitor_directory(
        {"project_root": str(project_root)}, "monitor.test"
    )
    directory.mkdir(parents=True)
    state = monitor_state()
    observed = snapshot(job_state="COMPLETED")

    background.monitor_tick(directory, state, lambda _arguments: observed)
    events = background._load_events(directory)
    assert len(events) == 1
    assert events[0]["event_type"] == "terminal"
    assert events[0]["details"]["scientific_success"] is False
    assert events[0]["snapshot_ref"].startswith("chem-monitor://")

    changed = snapshot(job_state="RUNNING")
    background._atomic_json(directory / "latest_snapshot.json", changed)
    background._atomic_json(directory / "state.json", state)
    result = background.background_monitor_control(
        {
            "action": "snapshot",
            "project_root": str(project_root),
            "monitor_id": "monitor.test",
            "event_id": events[0]["event_id"],
        }
    )
    assert result["status"] == "ok"
    assert result["snapshot"]["jobs"]["lookup_by_job"]["41544"]["JobState"] == "COMPLETED"

    background.monitor_tick(directory, state, lambda _arguments: observed)
    assert len(background._load_events(directory)) == 1


def test_incomplete_vasp_observation_does_not_report_scheduler_mismatch():
    state = monitor_state()
    observed = snapshot(status="partial")
    observed["jobs"]["lookup_by_job"]["41544"] = None
    observed["jobs"]["errors_by_job"]["41544"] = {"failure_class": "monitor_source_missing"}

    assert background._candidate_events(state, observed, "1" * 64) == []

    observed["jobs"]["errors_by_job"]["41544"] = {"failure_class": "scheduler_job_lookup_failed"}
    observed["queue"]["jobs"] = [{"job_id": "41544", "state": "RUNNING"}]
    assert background._candidate_events(state, observed, "2" * 64) == []


def test_ended_vasp_workdir_ignores_old_fatal_and_stall_signals():
    state = monitor_state(stall_after=2)
    workdir = state["settings"]["workdirs"][0]
    running = snapshot()
    background._candidate_events(state, running, "1" * 64)
    assert workdir in state["trend_history"]
    ended = snapshot(
        job_state="FAILED",
        fatal_markers=[{"marker": "zbrent_fatal_error", "source_refs": [f"log:{workdir}/OUTCAR"]}],
    )
    job = ended["jobs"]["lookup_by_job"]["41544"]
    job.update(WorkDir=workdir)
    events = background._candidate_events(state, ended, "2" * 64)
    assert [event["event_type"] for event in events] == ["terminal"]
    assert workdir not in state["trend_history"]

    state["terminal_jobs"] = {"41544": "FAILED"}
    job["detail_source"] = "sacct"
    assert background._candidate_events(state, ended, "3" * 64) == []


def test_slurm_terminal_cache_clears_on_missing_lookup_and_requeue_epoch(
    tmp_path: Path,
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"] = {**state["settings"], "monitor_kind": "slurm"}
    state["codex_wakeup"] = {"enabled": False}

    def observed(job_state, epoch=None):
        value = snapshot(job_state=job_state)
        value["jobs"]["lookup_by_job"]["41544"]["allocation_epoch"] = epoch
        return value

    state = background.monitor_tick(directory, state, lambda _arguments: observed("COMPLETED", "epoch-1"))
    assert state["terminal_jobs"] == {"41544": "COMPLETED"}
    assert len(background._load_events(directory)) == 1

    state = background.monitor_tick(directory, state, lambda _arguments: {
        **observed("RUNNING"),
        "jobs": {"lookup_by_job": {}, "errors_by_job": {}, "accounting_by_job": {}},
    })
    assert state["terminal_jobs"] == {}

    state = background.monitor_tick(directory, state, lambda _arguments: observed("COMPLETED", "epoch-2"))
    events = background._load_events(directory)
    assert len([item for item in events if item["event_type"] == "terminal"]) == 2
    terminal_events = [item for item in events if item["event_type"] == "terminal"]
    assert terminal_events[-1]["details"]["scheduler_state"] == "COMPLETED"


def test_multiple_jobs_must_all_be_terminal_before_monitor_completes(tmp_path: Path):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"]["job_ids"] = ["41544", "41545"]

    first_done = snapshot(job_state="COMPLETED")
    first_done["jobs"]["lookup_by_job"]["41545"] = {
        "JobId": "41545",
        "JobState": "RUNNING",
    }
    result = background.monitor_tick(directory, state, lambda _arguments: first_done)

    assert result["status"] == "event_ready"
    assert result["terminal_jobs"] == {"41544": "COMPLETED"}

    all_done = snapshot(job_state="COMPLETED")
    all_done["jobs"]["lookup_by_job"]["41545"] = {
        "JobId": "41545",
        "JobState": "FAILED",
    }
    result = background.monitor_tick(directory, state, lambda _arguments: all_done)

    assert result["status"] == "completed"
    assert result["terminal_jobs"] == {
        "41544": "COMPLETED",
        "41545": "FAILED",
    }


def test_unknown_scheduler_observation_clears_cached_terminal_and_emits_event(
    tmp_path: Path,
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"].update(monitor_kind="slurm", job_ids=["41544", "41545"])
    state["terminal_jobs"] = {"41544": "COMPLETED"}
    observed = snapshot(job_state="UNKNOWN")
    observed["jobs"]["lookup_by_job"]["41545"] = {
        "JobId": "41545",
        "JobState": "COMPLETED",
    }
    observed["jobs"]["errors_by_job"]["41544"] = {
        "failure_class": "scheduler_state_unknown"
    }

    result = background.monitor_tick(directory, state, lambda _arguments: observed)

    assert result["status"] == "event_ready"
    assert result["terminal_jobs"] == {"41545": "COMPLETED"}
    events = background._load_events(directory)
    assert {event["event_type"] for event in events} == {"scheduler_mismatch", "terminal"}


def test_fatal_and_stall_events_are_visible_without_stopping_worker(tmp_path: Path):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state(stall_after=3)
    fatal = {
        "marker": "edddav_error",
        "count": 1,
        "source_refs": ["progress:/home/gengzi/yzw/zzh/relax:outcar_tail"],
        "samples": ["EDDDAV: Call to ZHEGV failed"],
        "fatal": True,
    }
    first = snapshot(
        fatal_markers=[fatal],
        observed_at=datetime.now(UTC).isoformat(),
    )
    result = background.monitor_tick(directory, state, lambda _arguments: first)
    assert result["status"] == "event_ready"
    assert {event["event_type"] for event in background._load_events(directory)} == {"abnormal"}

    state = monitor_state(stall_after=3)
    for offset in range(3):
        observed = snapshot(
            observed_at=(datetime.now(UTC) + timedelta(seconds=offset + 1)).isoformat()
        )
        background.monitor_tick(directory, state, lambda _arguments, row=observed: row)
    events = background._load_events(directory)
    assert any(event["event_type"] == "stalled" for event in events)
    assert state["status"] == "event_ready"


def test_walltime_risk_emits_actionable_event_without_stopping_worker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    state["settings"]["walltime_minimum_loops"] = 10
    state["codex_wakeup"] = {
        "enabled": True,
        "thread_id": "thread.test",
        "cli_path": "/usr/bin/codex",
    }
    calls = []
    monkeypatch.setattr(
        __import__('subprocess'),
        "run",
        lambda command, **kwargs: calls.append(command)
        or SimpleNamespace(returncode=0, stdout="queued", stderr=""),
    )
    observed = snapshot()
    observed["warning_classes"] = [
        {
            "warning_class": "WALLTIME_BUDGET_RISK",
            "count": 1,
            "samples": ["80s required for 10 loops, 60s remain"],
            "source_refs": [
                "scontrol:41544",
                "progress:/home/gengzi/yzw/zzh/relax:outcar_tail",
            ],
            "fatal": False,
        }
    ]

    result = background.monitor_tick(directory, state, lambda _arguments: observed)

    events = background._load_events(directory)
    assert [event["event_type"] for event in events] == ["walltime_budget_risk"]
    assert "walltime_budget_risk" in __import__("monitor_notifications").WAKEUP_EVENT_TYPES
    assert events[0]["details"]["rule_id"] == "vasp.loop-walltime-budget"
    assert events[0]["details"]["rule_version"] == "1.0.0"
    assert events[0]["details"]["automatic_remote_action"] == "none"
    assert result["status"] == "event_ready"
    assert len(calls) == 1
    assert calls[0][:4] == ["/usr/bin/codex", "queue", "--thread", "thread.test"]


def test_ambiguous_nested_candidate_requests_explicit_workdirs_without_stall(tmp_path: Path):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state(stall_after=3)
    requested = state["settings"]["workdirs"][0]
    observed = snapshot()
    progress = observed["progress"][0]
    progress["resolved_workdir"] = f"{requested}/frequency/b-HNO3"
    progress["outcar_tail"] = "General timing and accounting informations for this job"

    for offset in range(4):
        observed["observed_at"] = (
            datetime.now(UTC) + timedelta(seconds=offset + 1)
        ).isoformat()
        background.monitor_tick(directory, state, lambda _arguments: observed)

    events = background._load_events(directory)
    assert [event["event_type"] for event in events] == ["progress_scope_ambiguous"]
    assert events[0]["details"]["resolved_workdir"].endswith("/frequency/b-HNO3")
    assert state["status"] == "event_ready"


def test_normal_vasp_exit_marker_does_not_emit_stall(tmp_path: Path):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state(stall_after=3)
    observed = snapshot()
    observed["progress"][0][
        "outcar_tail"
    ] = "General timing and accounting informations for this job"

    for offset in range(4):
        observed["observed_at"] = (
            datetime.now(UTC) + timedelta(seconds=offset + 1)
        ).isoformat()
        background.monitor_tick(directory, state, lambda _arguments: observed)

    assert background._load_events(directory) == []
    assert state["status"] == "monitoring"


def test_repeated_transport_failures_create_one_diagnostic_event(tmp_path: Path):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    unavailable = {
        "status": "failed",
        "error": {"failure_class": "ssh_connection_timeout"},
        "transport_receipt": {"status": "failed"},
        "sources": [],
        "queue": {"jobs": [], "query": {"raw_match_count": 0, "parsed_job_count": 0}},
        "jobs": {"lookup_by_job": {"41544": None}, "errors_by_job": {}},
        "progress": [],
        "fatal_markers": [],
    }
    for _ in range(4):
        background.monitor_tick(directory, state, lambda _arguments: unavailable)
    events = background._load_events(directory)
    assert len(events) == 1
    assert events[0]["event_type"] == "remote_unreachable"


def test_acknowledge_is_idempotent_and_stop_never_touches_remote_job(
    monitor_context,
):
    project_root, evidence_root = monitor_context
    directory = evidence_root / "background-monitors" / "monitor.test"
    directory.mkdir(parents=True)
    state = monitor_state()
    background._atomic_json(directory / "state.json", state)
    event = {
        "event_id": "event.test",
        "monitor_id": "monitor.test",
        "event_type": "abnormal",
        "severity": "error",
        "observed_at": datetime.now(UTC).isoformat(),
        "dedupe_key": hashlib.sha256(b"event").hexdigest(),
        "snapshot_sha256": None,
        "snapshot_path": "latest_snapshot.json",
        "details": {},
        "handled": False,
    }
    assert background._append_event(directory, event)
    args = {
        "project_root": str(project_root),
        "monitor_id": "monitor.test",
        "event_ids": ["event.test"],
    }
    assert background.background_monitor_control({"action": "acknowledge", **args})[
        "status"
    ] == "acknowledged"
    background.background_monitor_control({"action": "acknowledge", **args})
    events = background.background_monitor_control(
        {
            "action": "events",
            "project_root": str(project_root),
            "monitor_id": "monitor.test",
        }
    )
    assert events["events"] == []

    stopped = background.background_monitor_control(
        {"action": "stop", "project_root": str(project_root), "monitor_id": "monitor.test"}
    )
    assert stopped["status"] == "stop_requested"
    assert stopped["remote_job_touched"] is False
    assert background._read_state(directory)["stop_requested"] is True
