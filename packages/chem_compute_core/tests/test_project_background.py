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
        background,
        "configured_authorization_context",
        lambda _arguments: {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
        },
    )
    monkeypatch.setattr(background, "assert_no_reparse_path", lambda *_args: None)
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


def snapshot(*, job_state="RUNNING", fatal_markers=None, observed_at=None, status="completed"):
    return {
        "status": status,
        "snapshot_id": "snapshot.fixture",
        "observed_at": observed_at or datetime.now(UTC).isoformat(),
        "target": "yzw-cluster",
        "queue": {"jobs": [], "query": {"raw_match_count": 0, "parsed_job_count": 0}},
        "jobs": {
            "lookup_by_job": {
                "41544": {"JobId": "41544", "JobState": job_state}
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
    monkeypatch.setattr(background.subprocess, "Popen", lambda *args, **kwargs: child)
    monkeypatch.setenv("CODEX_THREAD_ID", "thread.test")
    monkeypatch.setattr(background, "_codex_cli_path", lambda: "/usr/bin/codex")

    result = background.background_monitor_control(
        start_arguments(project_root, walltime_minimum_loops=4)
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
    state = json.loads((monitor_dir / "state.json").read_text())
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

    monkeypatch.setattr(background.subprocess, "run", queue)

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

    monkeypatch.setattr(background.subprocess, "run", queue)

    assert background._dispatch_pending_wakeups(directory, state)["status"] == "failed"
    assert background._dispatch_pending_wakeups(directory, state)["status"] == "queued"
    assert background._dispatch_pending_wakeups(directory, state) is None
    assert len(calls) == 2
    receipts = background._load_wakeup_receipts(directory)
    assert [row["status"] for row in receipts if row.get("finished_at")] == [
        "failed",
        "queued",
    ]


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
        background.subprocess,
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
    monkeypatch.setattr(background.subprocess, "run", lambda *args, **kwargs: calls.append(args))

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
    monkeypatch.setattr(background.subprocess, "Popen", lambda *args, **kwargs: SimpleNamespace(pid=1234))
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
        background.subprocess,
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
        stored = json.loads((directory / event["snapshot_path"]).read_text())
        assert hashlib.sha256(background._json_bytes(stored)).hexdigest() == event["snapshot_sha256"]
        assert stored["scientific_classification"]["contcar_sha256"]


def test_unbound_monitor_records_events_without_queueing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    directory = tmp_path / "monitor"
    directory.mkdir()
    state = monitor_state()
    calls = []
    monkeypatch.setattr(background.subprocess, "run", lambda *a, **k: calls.append(a))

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
    state = json.loads((directory / "state.json").read_text())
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

    monkeypatch.setattr(background.os, "kill", exited)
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


def test_windows_worker_probe_uses_read_only_tasklist(monkeypatch):
    calls = []

    def tasklist(arguments, **kwargs):
        calls.append((arguments, kwargs))
        return SimpleNamespace(returncode=0, stdout='"python.exe","4242","Console","1","10,000 K"\r\n')

    monkeypatch.setattr(background.subprocess, "run", tasklist)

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
    assert events[0]["snapshot_path"].startswith("snapshot-")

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
        background.subprocess,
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
    assert "walltime_budget_risk" in background.WAKEUP_EVENT_TYPES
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
    assert (directory / "stop").exists()
