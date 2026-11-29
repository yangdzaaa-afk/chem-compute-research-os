from __future__ import annotations

import sys
from pathlib import Path

import pytest

pytest_plugins = ["test_daily_project_flow"]


@pytest.fixture
def submit_context(project, monkeypatch):
    _, arguments, _evidence = project
    tools_mcp = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    if str(tools_mcp) not in sys.path:
        sys.path.insert(0, str(tools_mcp))

    import project_background
    import project_tasks

    calls = []
    actual_register = project_background.register_submission_monitor

    def register(monitor_arguments, result):
        calls.append((dict(monitor_arguments), dict(result)))
        return {"status": "registered", "monitor_id": "monitor.test"}

    monkeypatch.setattr(project_background, "register_submission_monitor", register)
    return project_tasks, arguments, calls, actual_register


def _submit_handler(seen, result):
    def fake_chem_compute_project_submit(arguments):
        seen.append(dict(arguments))
        return dict(result)

    return fake_chem_compute_project_submit


def test_confirmed_submit_registers_once_after_task_record_and_strips_monitor_options(
    submit_context,
):
    from project_host import project_task_call

    project_tasks, arguments, calls, _actual_register = submit_context
    seen = []
    handler = project_task_call(
        _submit_handler(
            seen,
            {
                "status": "submitted",
                "job_id": "12345",
                "scheduler": "slurm",
                "submission_performed": True,
            },
        )
    )

    result = handler(
        {
            **arguments,
            "execute": True,
            "background_monitor": True,
            "codex_thread_id": "thread.test",
            "monitor_max_seconds": 1200,
            "monitor_poll_seconds": 30,
        }
    )

    assert result["background_monitor"] == {
        "status": "registered",
        "monitor_id": "monitor.test",
    }
    assert result["task_record_ref"]
    assert result["submission_task_record_ref"]
    assert result["task_record_ref"] != result["submission_task_record_ref"]
    latest = project_tasks.latest_task(arguments)
    assert latest["action"] == "monitor_registered"
    assert latest["background_monitor"] == result["background_monitor"]
    assert project_tasks.read_task_authority(arguments)["payload"]["background_monitor"] == {
        "status": "registered",
        "monitor_id": "monitor.test",
    }
    assert len(calls) == 1
    monitor_arguments, submitted = calls[0]
    assert monitor_arguments["task_record_ref"] == result["submission_task_record_ref"]
    assert monitor_arguments["codex_thread_id"] == "thread.test"
    assert monitor_arguments["monitor_max_seconds"] == 1200
    assert monitor_arguments["monitor_poll_seconds"] == 30
    assert submitted["job_id"] == "12345"
    assert all(
        key not in seen[0]
        for key in (
            "background_monitor",
            "codex_thread_id",
            "monitor_max_seconds",
            "monitor_poll_seconds",
        )
    )


def test_preview_does_not_register_background_monitor(submit_context):
    from project_host import project_task_call

    _project_tasks, arguments, calls, _actual_register = submit_context
    seen = []
    handler = project_task_call(
        _submit_handler(seen, {"status": "planned", "scheduler": "slurm"})
    )

    result = handler({**arguments, "execute": False, "background_monitor": True})

    assert result["status"] == "planned"
    assert calls == []


def test_reused_monitor_is_saved_and_recoverable(submit_context, monkeypatch):
    from project_host import project_task_call

    project_tasks, arguments, _calls, _actual_register = submit_context
    import project_background

    monkeypatch.setattr(
        project_background,
        "register_submission_monitor",
        lambda *_: {
            "status": "already_registered",
            "monitor_id": "monitor.test",
            "thread_id": "thread.test",
        },
    )
    handler = project_task_call(
        _submit_handler(
            [],
            {
                "status": "submitted",
                "job_id": "12345",
                "scheduler": "slurm",
                "submission_performed": True,
            },
        )
    )

    result = handler({**arguments, "execute": True, "background_monitor": True})

    assert result["background_monitor"]["status"] == "already_registered"
    latest = project_tasks.latest_task(arguments)
    assert latest["background_monitor"] == {
        "status": "already_registered",
        "monitor_id": "monitor.test",
        "thread_id": "thread.test",
    }
    assert project_tasks.read_task_authority(arguments)["payload"]["background_monitor"] == {
        "status": "already_registered",
        "monitor_id": "monitor.test",
        "thread_id": "thread.test",
    }


def test_monitor_registration_failure_is_durable_without_repeating_submission(
    submit_context, monkeypatch
):
    from project_host import project_task_call

    project_tasks, arguments, _calls, _actual_register = submit_context
    import project_background

    monkeypatch.setattr(
        project_background,
        "register_submission_monitor",
        lambda *_: {
            "status": "failed",
            "reason": "monitor_current_codex_thread_required",
            "submission_preserved": True,
        },
    )
    submitted = []
    handler = project_task_call(
        _submit_handler(
            submitted,
            {
                "status": "submitted",
                "job_id": "12345",
                "scheduler": "slurm",
                "submission_performed": True,
                "retry_permitted": False,
            },
        )
    )

    result = handler({**arguments, "execute": True, "background_monitor": True})

    assert len(submitted) == 1
    assert result["status"] == "submitted"
    assert result["retry_permitted"] is False
    assert result["job_id"] == "12345"
    latest = project_tasks.latest_task(arguments)
    assert latest["action"] == "monitor_registration_failed"
    assert latest["status"] == "submitted"
    assert latest["background_monitor"] == {
        "status": "failed",
        "reason": "monitor_current_codex_thread_required",
    }


def test_concurrent_task_event_is_not_overwritten_by_monitor_registration(
    submit_context, monkeypatch
):
    from project_host import project_task_call

    project_tasks, arguments, _calls, _actual_register = submit_context
    original_save = project_tasks.save_task_event
    interleaved = False

    def save_with_interleaved_status(values, *, action, result, **kwargs):
        nonlocal interleaved
        if action == "monitor_registered" and not interleaved:
            interleaved = True
            original_save(
                values,
                action="status",
                result={"status": "running", "job_id": "12345"},
            )
        return original_save(values, action=action, result=result, **kwargs)

    monkeypatch.setattr(project_tasks, "save_task_event", save_with_interleaved_status)
    handler = project_task_call(
        _submit_handler(
            [],
            {
                "status": "submitted",
                "job_id": "12345",
                "scheduler": "slurm",
                "submission_performed": True,
            },
        )
    )

    result = handler({**arguments, "execute": True, "background_monitor": True})

    assert result["background_monitor_recording"]["status"] == "failed"
    assert result["task_record_ref"] == result["submission_task_record_ref"]
    latest = project_tasks.latest_task(arguments)
    assert latest["action"] == "status"
    assert latest["status"] == "running"
    assert latest.get("background_monitor") is None


def test_task_record_failure_does_not_register_or_repeat_submission(
    submit_context, monkeypatch
):
    from project_host import project_task_call

    project_tasks, arguments, calls, _actual_register = submit_context
    original_save = project_tasks.save_task_event
    submit_calls = []

    def fail_submit_record(values, *, action, result, **kwargs):
        if action == "submit":
            raise OSError("task event write failed")
        return original_save(values, action=action, result=result, **kwargs)

    monkeypatch.setattr(project_tasks, "save_task_event", fail_submit_record)
    handler = project_task_call(
        _submit_handler(
            submit_calls,
            {
                "status": "submitted",
                "job_id": "12345",
                "scheduler": "slurm",
                "submission_performed": True,
            },
        )
    )

    result = handler({**arguments, "execute": True, "background_monitor": True})

    assert len(submit_calls) == 1
    assert result["recording_error"] == "task event write failed"
    assert result["retry_permitted"] is False
    assert calls == []


def test_failed_submit_is_not_retried_or_registered(submit_context, monkeypatch):
    from project_host import project_task_call

    _project_tasks, arguments, calls, actual_register = submit_context
    import project_background

    monkeypatch.setattr(project_background, "register_submission_monitor", actual_register)
    seen = []
    handler = project_task_call(
        _submit_handler(
            seen,
            {
                "status": "blocked",
                "scheduler": "slurm",
                "submission_performed": False,
                "submission_uncertain": False,
            },
        )
    )

    result = handler({**arguments, "execute": True, "background_monitor": True})

    assert len(seen) == 1
    assert calls == []
    assert result["status"] == "blocked"
    assert result["background_monitor"]["status"] == "skipped"
