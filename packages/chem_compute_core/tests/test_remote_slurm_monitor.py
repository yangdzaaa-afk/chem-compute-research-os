from __future__ import annotations

import sys
from pathlib import Path

import pytest

TOOLS_MCP = Path(__file__).resolve().parents[3] / "tools" / "mcp"
if str(TOOLS_MCP) not in sys.path:
    sys.path.insert(0, str(TOOLS_MCP))

from servers import remote_slurm_monitor as monitor  # noqa: E402

SACCT_HEADER = (
    "JobID|JobIDRaw|JobName|State|ExitCode|NodeList|WorkDir|Submit|Start|End"
)
NO_VALUE = "4294967294"


def scontrol_row(
    job_id: str,
    state: str,
    *,
    array_job_id: str = NO_VALUE,
    array_task_id: str = NO_VALUE,
    het_job_id: str = NO_VALUE,
    het_offset: str = NO_VALUE,
    restarts: str = "0",
    requeue: str = "1",
) -> str:
    return (
        f"JobId={job_id} JobState={state} ExitCode=0:0 "
        "SubmitTime=2026-11-17T10:00:00 StartTime=2026-11-17T10:01:00 "
        "EndTime=2026-11-17T10:02:00 "
        f"Restarts={restarts} Requeue={requeue} "
        f"ArrayJobId={array_job_id} ArrayTaskId={array_task_id} "
        f"HetJobId={het_job_id} HetJobOffset={het_offset} HetJobTask={NO_VALUE}"
    )


def sacct_row(
    job_id: str,
    state: str,
    *,
    raw_job_id: str | None = None,
    start: str = "2026-11-17T10:01:00",
) -> str:
    return "|".join(
        [
            job_id,
            raw_job_id or job_id,
            "chem-job",
            state,
            "0:0",
            "cn01",
            "/scratch/project/run",
            "2026-11-17T10:00:00",
            start,
            "2026-11-17T10:02:00",
        ]
    )


def source(stdout: str, *, status: str = "completed", exit_code: int = 0) -> tuple[str, dict]:
    return stdout, {"status": status, "exit_code": exit_code, "tool_id": "fixture"}


def job_result(
    monkeypatch: pytest.MonkeyPatch,
    job_id: str,
    *,
    controller: tuple[str, dict],
    accounting: tuple[str, dict],
):
    monkeypatch.setattr(
        monitor.remote_cluster,
        "remote_text_or_fixture",
        lambda _arguments, command, *, tool_id, side_effect_level: (
            controller if tool_id == f"slurm-scontrol:{job_id}" else accounting
        ),
    )
    return monitor.remote_slurm_monitor_snapshot({"target": "test-cluster", "job_ids": [job_id]})


def test_normal_terminal_snapshot_keeps_scheduler_identity(monkeypatch: pytest.MonkeyPatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "COMPLETED", restarts="2")),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "COMPLETED")),
    )

    row = result["jobs"]["lookup_by_job"]["123"]
    assert result["status"] == "completed"
    assert row["JobState"] == "COMPLETED"
    assert row["SubmitTime"] == "2026-11-17T10:00:00"
    assert row["StartTime"] == "2026-11-17T10:01:00"
    assert row["EndTime"] == "2026-11-17T10:02:00"
    assert row["Restarts"] == "2"
    accounting = result["jobs"]["accounting_by_job"]["123"]
    assert accounting["SubmitTime"] == "2026-11-17T10:00:00"
    assert accounting["StartTime"] == "2026-11-17T10:01:00"
    assert accounting["EndTime"] == "2026-11-17T10:02:00"
    assert accounting["JobIdRaw"] == "123"
    assert result["transport_receipt"]["status"] == "completed"
    assert result["progress"] == []
    assert result["logs"] == []
    assert row["allocation_epoch"].startswith("slurm-allocation:")
    assert accounting["allocation_epoch"] == row["allocation_epoch"]


def test_requeue_start_time_changes_allocation_epoch():
    first = monitor._allocation_epoch(
        {
            "JobId": "123",
            "SubmitTime": "2026-11-17T10:00:00",
            "StartTime": "2026-11-17T10:01:00",
            "Restarts": "0",
        }
    )
    requeued = monitor._allocation_epoch(
        {
            "JobId": "123",
            "SubmitTime": "2026-11-17T10:00:00",
            "StartTime": "2026-11-17T10:10:00",
            "Restarts": "1",
        }
    )
    assert first is not None
    assert requeued is not None
    assert requeued != first


def test_missing_accounting_does_not_override_active_controller(monkeypatch: pytest.MonkeyPatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "RUNNING")),
        accounting=source(SACCT_HEADER),
    )

    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "RUNNING"
    assert result["jobs"]["accounting_by_job"]["123"] is None
    assert "123" not in result["jobs"]["errors_by_job"]


def test_current_controller_activity_overrides_old_accounting_terminal(
    monkeypatch: pytest.MonkeyPatch,
):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "RUNNING", restarts="1")),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "PREEMPTED")),
    )

    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "RUNNING"
    assert result["jobs"]["accounting_by_job"]["123"]["JobState"] == "PREEMPTED"


def test_array_parent_metadata_is_rejected_without_querying_accounting(
    monkeypatch: pytest.MonkeyPatch,
):
    calls = []

    def remote_text_or_fixture(_arguments, command, *, tool_id, side_effect_level):
        del side_effect_level
        calls.append(tool_id)
        return scontrol_row("123", "RUNNING", array_job_id="123"), {
            "status": "completed",
            "exit_code": 0,
        }

    monkeypatch.setattr(monitor.remote_cluster, "remote_text_or_fixture", remote_text_or_fixture)
    result = monitor.remote_slurm_monitor_snapshot({"target": "test-cluster", "job_ids": ["123"]})

    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_array_parent_unsupported"
    )
    assert calls == ["slurm-scontrol:123"]


def test_array_child_is_matched_by_exact_id(monkeypatch: pytest.MonkeyPatch):
    result = job_result(
        monkeypatch,
        "123_4",
        controller=source(
            scontrol_row("127", "COMPLETED", array_job_id="123", array_task_id="4")
        ),
        accounting=source(
            SACCT_HEADER
            + "\n"
            + sacct_row("123_4", "COMPLETED", raw_job_id="127")
        ),
    )

    assert result["jobs"]["lookup_by_job"]["123_4"]["JobId"] == "123_4"
    assert result["jobs"]["lookup_by_job"]["123_4"]["JobState"] == "COMPLETED"
    assert result["jobs"]["lookup_by_job"]["123_4"]["SchedulerJobId"] == "127"
    assert result["jobs"]["lookup_by_job"]["123_4"]["allocation_epoch"] == (
        result["jobs"]["accounting_by_job"]["123_4"]["allocation_epoch"]
    )


def test_step_accounting_row_is_not_an_allocation_terminal(
    monkeypatch: pytest.MonkeyPatch,
):
    result = job_result(
        monkeypatch,
        "123",
        controller=source("", status="failed", exit_code=1),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123.batch", "COMPLETED")),
    )

    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert result["jobs"]["accounting_by_job"]["123"] is None
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_command_failed"
    )


def test_nonzero_source_exit_is_not_used_as_scheduler_evidence(
    monkeypatch: pytest.MonkeyPatch,
):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "COMPLETED"), exit_code=1),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "COMPLETED"), exit_code=2),
    )

    assert result["status"] == "failed"
    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert all(source["status"] == "failed" for source in result["sources"])


@pytest.mark.parametrize(("stderr", "account_id", "expected"), [
    ("slurm_load_jobs error: Invalid job id specified", "123", "completed"),
    ("Permission denied", "123", "partial"),
    ("slurm_load_jobs error: Invalid job id specified", "124", "partial"),
])
def test_evicted_controller_job_uses_only_exact_successful_accounting(
    monkeypatch, stderr, account_id, expected,
):
    controller = source("", status="failed", exit_code=1)
    controller[1]["stderr"] = stderr
    result = job_result(
        monkeypatch, "123", controller=controller,
        accounting=source(SACCT_HEADER + "\n" + sacct_row(account_id, "COMPLETED")),
    )
    assert result["status"] == expected
    raw_source = result["sources"][0]
    assert raw_source["status"] == "failed"
    assert bool(raw_source.get("resolved_by")) is (expected == "completed")
    if expected == "completed":
        assert raw_source["resolved_by"] == "sacct:123"
        assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "COMPLETED"
        assert result["jobs"]["errors_by_job"] == {}


def test_accounting_only_special_terminal_state_remains_unknown(
    monkeypatch: pytest.MonkeyPatch,
):
    result = job_result(
        monkeypatch,
        "123",
        controller=source("", status="failed", exit_code=1),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "PREEMPTED")),
    )

    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "UNKNOWN"
    assert result["jobs"]["lookup_by_job"]["123"]["ObservedJobState"] == "PREEMPTED"
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_terminal_state_unconfirmed"
    )


def test_heterogeneous_job_metadata_is_rejected(monkeypatch: pytest.MonkeyPatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "RUNNING", het_job_id="123", het_offset="0")),
        accounting=source(SACCT_HEADER),
    )

    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_heterogeneous_job_unsupported"
    )


def test_unknown_or_truncated_state_is_not_terminal(monkeypatch: pytest.MonkeyPatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "COMPLET")),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "COMPLET")),
    )

    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "UNKNOWN"
    assert result["jobs"]["lookup_by_job"]["123"]["ObservedJobState"] == "COMPLET"
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_state_unknown"
    )


def test_queries_only_requested_job_with_wide_accounting_fields(
    monkeypatch: pytest.MonkeyPatch,
):
    calls = []

    def remote_text_or_fixture(_arguments, command, *, tool_id, side_effect_level):
        del side_effect_level
        calls.append((tool_id, command))
        stdout = (
            scontrol_row("123", "RUNNING")
            if tool_id == "slurm-scontrol:123"
            else SACCT_HEADER + "\n" + sacct_row("123", "RUNNING")
        )
        return stdout, {"status": "completed", "exit_code": 0}

    monkeypatch.setattr(monitor.remote_cluster, "remote_text_or_fixture", remote_text_or_fixture)
    result = monitor.remote_slurm_monitor_snapshot(
        {"target": "test-cluster", "job_ids": ["123"], "timeout_seconds": 999}
    )

    assert result["status"] == "completed"
    assert [item[0] for item in calls] == ["slurm-scontrol:123", "slurm-sacct:123"]
    assert calls[0][1] == "'scontrol' 'show' 'job' '123' '-o'"
    assert "JobID%64" in calls[1][1]
    assert "State%64" in calls[1][1]
    assert "JobIDRaw%64" in calls[1][1]
    assert all(
        name not in calls[1][1]
        for name in ("ArrayJobID", "ArrayTaskID", "HetJobID", "HetJobOffset", "HetJobTask", "Restarts")
    )
    assert "find " not in " ".join(command for _tool, command in calls)


def test_multiple_jobs_keep_independent_lookup_and_allocation_epochs(
    monkeypatch: pytest.MonkeyPatch,
):
    rows = {
        "123": (scontrol_row("123", "COMPLETED", restarts="0"), sacct_row("123", "COMPLETED")),
        "124": ("", sacct_row("124", "FAILED", start="2026-11-17T10:10:00")),
    }

    def remote_text_or_fixture(_arguments, _command, *, tool_id, side_effect_level):
        del side_effect_level
        job_id = tool_id.rsplit(":", 1)[-1]
        controller, accounting = rows[job_id]
        if tool_id.startswith("slurm-scontrol:"):
            return controller, {"status": "completed", "exit_code": 0}
        return SACCT_HEADER + "\n" + accounting, {"status": "completed", "exit_code": 0}

    monkeypatch.setattr(monitor.remote_cluster, "remote_text_or_fixture", remote_text_or_fixture)
    result = monitor.remote_slurm_monitor_snapshot(
        {"target": "test-cluster", "job_ids": ["123", "124"]}
    )

    first = result["jobs"]["lookup_by_job"]["123"]
    second = result["jobs"]["lookup_by_job"]["124"]
    assert result["status"] == "completed"
    assert first["JobState"] == "COMPLETED"
    assert second["JobState"] == "FAILED"
    assert first["allocation_epoch"] != second["allocation_epoch"]
    assert result["jobs"]["errors_by_job"] == {}


@pytest.mark.parametrize("requeue", ["1", "Unknown", ""])
def test_preempted_controller_requires_explicit_no_requeue(monkeypatch, requeue):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "PREEMPTED", requeue=requeue)),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "PREEMPTED")),
    )
    row = result["jobs"]["lookup_by_job"]["123"]
    assert row["JobState"] == "UNKNOWN"
    assert row["ObservedJobState"] == "PREEMPTED"
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_terminal_state_unconfirmed"
    )


def test_non_requeueable_preempted_controller_is_confirmed_terminal(monkeypatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "PREEMPTED", requeue="0")),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "PREEMPTED")),
    )
    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "PREEMPTED"
    assert result["jobs"]["errors_by_job"] == {}


@pytest.mark.parametrize("state", ["SPECIAL_EXIT", "STOPPED", "REQUEUE_HOLD", "REQUEUED"])
def test_current_held_or_requeued_controller_overrides_old_terminal(monkeypatch, state):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", state)),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "COMPLETED")),
    )
    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == state
    assert result["jobs"]["errors_by_job"] == {}


def test_revoked_controller_does_not_claim_federated_job_ended(monkeypatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "REVOKED", requeue="0")),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123", "COMPLETED")),
    )
    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "UNKNOWN"
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_terminal_state_unconfirmed"
    )


def test_live_numeric_array_allocation_beats_stale_accounting(monkeypatch):
    result = job_result(
        monkeypatch,
        "123_4",
        controller=source(
            scontrol_row("127", "RUNNING", array_job_id="123", array_task_id="4")
        ),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123_4", "COMPLETED", raw_job_id="127")),
    )
    row = result["jobs"]["lookup_by_job"]["123_4"]
    assert row["JobState"] == "RUNNING"
    assert row["JobId"] == "123_4"
    assert row["SchedulerJobId"] == "127"


def test_array_member_accounting_matches_numeric_allocation_id(monkeypatch):
    result = job_result(
        monkeypatch,
        "127",
        controller=source("", exit_code=1),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123_4", "FAILED", raw_job_id="127")),
    )
    row = result["jobs"]["lookup_by_job"]["127"]
    assert row["JobId"] == "127"
    assert row["ArrayJobId"] == "123"
    assert row["ArrayTaskId"] == "4"
    assert row["JobState"] == "FAILED"


def test_accounting_array_parent_is_rejected_from_encoded_child_ids(monkeypatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source("", exit_code=1),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123_4", "COMPLETED", raw_job_id="127")),
    )
    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_array_parent_unsupported"
    )


def test_accounting_heterogeneous_identity_is_derived_from_job_id(monkeypatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source("", exit_code=1),
        accounting=source(SACCT_HEADER + "\n" + sacct_row("123+0", "COMPLETED", raw_job_id="123")),
    )
    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_heterogeneous_job_unsupported"
    )


def test_observer_accepts_native_array_member_bound():
    job_ids = [f"123_{index}" for index in range(100)]
    assert monitor._valid_job_ids(job_ids) == job_ids


def test_active_controller_overrides_ambiguous_accounting_history(monkeypatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(scontrol_row("123", "RUNNING", restarts="1")),
        accounting=source(
            SACCT_HEADER + "\n" + sacct_row("123", "PREEMPTED")
            + "\n" + sacct_row("123", "COMPLETED")
        ),
    )
    assert result["jobs"]["lookup_by_job"]["123"]["JobState"] == "RUNNING"
    assert result["jobs"]["errors_by_job"] == {}


def test_bare_array_id_cannot_misidentify_placeholder_as_whole_array(monkeypatch):
    result = job_result(
        monkeypatch,
        "123",
        controller=source(
            scontrol_row("123", "COMPLETED", array_job_id="123", array_task_id="4")
        ),
        accounting=source(SACCT_HEADER),
    )
    assert result["jobs"]["lookup_by_job"]["123"] is None
    assert result["jobs"]["errors_by_job"]["123"]["failure_class"] == (
        "scheduler_array_parent_unsupported"
    )


def test_incomplete_identity_does_not_invent_allocation_epoch():
    assert monitor._allocation_epoch({"JobId": "123"}) is None
    assert monitor._allocation_epoch({
        "JobId": "123", "SubmitTime": "Unknown", "StartTime": "Unknown",
    }) is None
