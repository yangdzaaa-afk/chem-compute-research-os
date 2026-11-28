from __future__ import annotations

import subprocess
import sys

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
