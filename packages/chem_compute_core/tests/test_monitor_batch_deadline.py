from __future__ import annotations

import importlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools" / "mcp"))

from test_project_mcp_remote import monitor_snapshot_frame  # noqa: E402


def test_monitor_batches_share_deadline_and_keep_completed_evidence(monkeypatch):
    monitor = importlib.import_module("servers.remote_monitor_snapshot")
    cluster = importlib.import_module("servers.remote_cluster")
    now = [0.0]
    calls = []
    workdirs = [f"/test/run-{index}" for index in range(3)]
    monkeypatch.setattr(monitor.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(monitor, "_monitor_request_batches", lambda *a, **kw: [([], [p]) for p in workdirs])

    def run(**kwargs):
        calls.append(kwargs)
        now[0] += 6
        return {"status": "completed", "stdout": monitor_snapshot_frame(
            source="queue", payload="1|cpu|vasp|user|RUNNING|00:01|1|node|/test/run-0"
        )}

    monkeypatch.setattr(cluster, "run_remote_snapshot_process", run)
    result = cluster.remote_vasp_monitor_snapshot({
        "target": "default", "remote_root": "/test", "workdirs": workdirs, "timeout_seconds": 10,
    })
    assert [call["timeout_seconds"] for call in calls] == [10, 4]
    assert result["deadline_exceeded"] is True
    assert result["status"] == "partial"
    assert result["queue"]["jobs"][0]["job_id"] == "1"
    assert result["tasks"][-1]["status"] == "timeout"
    assert "squeue -h" in calls[0]["remote_command"]
    assert "squeue -h" not in calls[1]["remote_command"]


def test_monitor_script_bounds_sources_and_reads_structures_before_accounting():
    monitor = importlib.import_module("servers.remote_monitor_snapshot")
    script = monitor.build_remote_vasp_monitor_snapshot_script(
        ["123"], ["/test/run"], 8, include_structure_files=True,
    )
    assert "timeout --kill-after=1s 5.000s" in script
    assert "monitor_source_timeout" in script
    assert script.index("POSCAR") < script.index("sacct -j")


def test_queue_truncated_at_valid_row_reports_partial(monkeypatch):
    cluster = importlib.import_module("servers.remote_cluster")
    monkeypatch.setattr(cluster, "remote_text_or_fixture", lambda *a, **kw: (
        "1|cpu|vasp|user|PENDING|00:00|1|Priority|/test/run\n",
        {"status": "completed", "stdout_truncated": True},
    ))
    result = cluster.remote_slurm_queue({})
    assert result["status"] == "partial"
    assert result["completeness"] == "partial"
    assert result["jobs"][0]["job_id"] == "1"


def test_snapshot_malformed_queue_rows_cannot_claim_completed():
    cluster = importlib.import_module("servers.remote_cluster")
    result = cluster.remote_vasp_monitor_snapshot({"fixture_stdout": monitor_snapshot_frame(
        source="queue", payload="1|cpu|vasp|user|RUNNING|00:01|1|node|/test/run\ntruncated"
    )})
    assert result["status"] == "partial"
    assert result["queue"]["completeness"] == "partial"
    assert result["queue"]["jobs"][0]["job_id"] == "1"


def test_scheduler_sources_share_one_deadline(monkeypatch):
    from chem_compute_ops import remote_slurm_monitor as monitor

    now = [0.0]
    calls = []
    monkeypatch.setattr(monitor.time, "monotonic", lambda: now[0])

    def run(arguments, command, **kwargs):
        calls.append(arguments["timeout_seconds"])
        now[0] += 6
        return "", {"status": "completed", "exit_code": 0}

    monkeypatch.setattr(monitor.remote_cluster, "remote_text_or_fixture", run)
    result = monitor.remote_slurm_monitor_snapshot({
        "target": "default", "job_ids": ["1", "2"], "timeout_seconds": 10,
    })
    assert calls == [10, 4]
    assert result["status"] == "partial"
    assert result["jobs"]["errors_by_job"]["2"]["failure_class"] == "monitor_deadline_exceeded"


def test_compact_queue_receipt_retains_truncation():
    from chem_compute_ops.remote_observation import compact_process_result

    receipt = compact_process_result({"status": "completed", "stdout_truncated": True})
    assert receipt["stdout_truncated"] is True


def test_truncated_scheduler_output_is_unknown(monkeypatch):
    from chem_compute_ops import remote_slurm_monitor as monitor

    monkeypatch.setattr(monitor.remote_cluster, "remote_text_or_fixture", lambda *a, **kw: (
        "JobId=1 JobState=COMPLETED", {"status": "completed", "exit_code": 0, "stdout_truncated": True},
    ))
    result = monitor.remote_slurm_monitor_snapshot({"target": "default", "job_ids": ["1"]})
    assert result["jobs"]["lookup_by_job"]["1"] is None
    assert result["jobs"]["errors_by_job"]["1"]["failure_class"] == "scheduler_output_truncated"
