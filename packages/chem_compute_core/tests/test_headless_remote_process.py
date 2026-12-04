from __future__ import annotations

import subprocess
import sys
import time

from chem_compute_core import runtime_support


def test_remote_process_disables_inherited_x11_and_terminal(monkeypatch):
    captured = {}

    def run_process(**kwargs):
        captured.update(kwargs)
        return {"status": "completed", "exit_code": 0, "stdout": "done", "workdir": kwargs["workdir"]}

    monkeypatch.setattr(runtime_support, "run_process", run_process)
    result = runtime_support.run_remote_process(
        target="fixture", remote_command="sacct -j 123 -P", timeout_seconds=5,
        tool_id="scheduler", side_effect_level="P3_remote_read",
    )
    assert captured["command"][1:] == ["-x", "-T", "fixture", "sacct -j 123 -P"]
    assert result["status"] == "completed"
    assert result["transport_receipt"]["target"] == "fixture"


def test_snapshot_process_disables_inherited_x11_and_terminal(monkeypatch):
    captured = {}
    popen = subprocess.Popen

    def launch(command, **kwargs):
        captured["command"] = command
        return popen([sys.executable, "-c", "print('scheduler result')"], **kwargs)

    monkeypatch.setattr(runtime_support.subprocess, "Popen", launch)
    result = runtime_support.run_remote_snapshot_process(
        target="fixture", remote_command="scontrol show job 123 -o", timeout_seconds=5,
        tool_id="scheduler", side_effect_level="P3_remote_read",
    )
    assert captured["command"][1:] == ["-x", "-T", "fixture", "scontrol show job 123 -o"]
    assert result["status"] == "completed"
    assert result["stdout"].strip() == "scheduler result"


def test_snapshot_timeout_preserves_received_bytes_with_bounded_cleanup(monkeypatch):
    popen = subprocess.Popen
    children = []

    def launch(command, **kwargs):
        child = popen([sys.executable, "-c", "import time; print('received', flush=True); time.sleep(10)"], **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(runtime_support.subprocess, "Popen", launch)
    started = time.monotonic()
    result = runtime_support.run_remote_snapshot_process(
        target="fixture", remote_command="ignored", timeout_seconds=0.2,
        tool_id="deadline", side_effect_level="P3_remote_read",
    )
    assert time.monotonic() - started < 1.8
    assert result["failure_class"] == "timeout"
    assert result["stdout"].strip() == "received"
    assert children[0].poll() is not None
