from __future__ import annotations

from copy import deepcopy

import pytest

pytest_plugins = ["test_daily_project_flow"]


def test_completed_local_mlip_records_completion_and_releases_submission_reservation(project):
    from project_host import project_task_call
    from project_tasks import latest_task, task_directory

    _, arguments, _ = project
    request = {**arguments, "engine": "ml", "backend": "local", "execute": True}
    calls = []

    @project_task_call
    def fake_project_submit(values):
        calls.append(values)
        return {"status": "ok", "source_mode": "real.local", "backend": "local",
                "execution_performed": True, "execution_completed": True,
                "result_summary": {"weight_ref": "aimnet2-0"}}

    for _ in range(2):
        result = fake_project_submit(request)
        assert result["status"] == "completed"
        assert result["task_card"]["stage"] == "completed"
        assert not latest_task(request)["submission_uncertain"]
        assert not (task_directory(request)[0] / "submit-reservation").exists()
    assert len(calls) == 2


@pytest.fixture
def completed_batch(project):
    _, args, _ = project
    request = {
        **args,
        "engine": "ml",
        "manifest_path": "/scratch/project/batch/manifest.json",
        "structures": ["/scratch/project/a.xyz", "/scratch/project/b.xyz"],
        "model": "mace",
        "weight_ref": "mace-mp-0",
        "operation": "score",
        "execute": True,
    }
    summary = {
        "manifest_path": request["manifest_path"],
        "manifest_sha256": "a" * 64,
        "task_count": 2,
        "summary_path": request["manifest_path"] + ".summary.json",
        "results_path": request["manifest_path"] + ".results.jsonl",
    }
    return request, summary


@pytest.mark.parametrize("initial_status", ["ok", "completed"])
def test_completed_mlip_batch_is_persisted_and_reused_without_dispatch(completed_batch, initial_status):
    from project_host import project_task_call
    from project_tasks import latest_task

    request, summary = completed_batch
    calls = []

    @project_task_call
    def fake_project_submit(values):
        calls.append(values)
        return {
            "status": initial_status, "execution_performed": True,
            "mlip_batch_completed": True, "result_summary": summary,
        }

    first = fake_project_submit(request)
    record = latest_task(request)
    assert first["status"] == "completed"
    assert first["task_card"]["stage"] == "completed"
    assert first["task_card"]["next_action"] == "collect"
    assert record["mlip_batch"]["result_summary"] == summary
    assert len(record["mlip_batch"]["request_sha256"]) == 64
    assert record["job_ids"] == []
    assert not record["submission_uncertain"]
    assert record["calculation_id"] is not None
    from project_tasks import task_directory
    assert not (task_directory(request)[0] / "submit-reservation").exists()

    for values in (request, {
        "project_root": request["project_root"], "task_id": request["task_id"], "execute": True,
    }):
        repeated = fake_project_submit(values)
        assert repeated["status"] == "completed"
        assert repeated["result_summary"] == summary
        assert repeated["submission_reused"] is True
        assert repeated.get("job_id") is None
        assert repeated["execution_performed"] is False
        assert latest_task(request)["event_id"] == record["event_id"]
    assert len(calls) == 1


@pytest.mark.parametrize("changed", ["structures", "model", "weight_ref", "operation", "parameters"])
def test_changed_mlip_request_does_not_reuse_completed_result(completed_batch, changed):
    from project_host import project_task_call
    from project_tasks import latest_task

    request, summary = completed_batch
    calls = []

    @project_task_call
    def fake_project_submit(values):
        calls.append(values)
        return {
            "status": "completed", "execution_performed": True,
            "mlip_batch_completed": True, "result_summary": summary,
        }

    fake_project_submit(request)
    before = latest_task(request)
    revised = deepcopy(request)
    revised[changed] = (
        ["/scratch/project/new.xyz"] if changed == "structures"
        else {"model": "different"} if changed == "parameters" else "different"
    )
    result = fake_project_submit(revised)
    assert result["status"] == "blocked"
    assert not result.get("submission_reused")
    assert latest_task(request)["event_id"] == before["event_id"]
    assert len(calls) == 1


def test_mlip_completion_survives_fresh_handler_and_later_status(completed_batch):
    from project_host import project_task_call
    from project_tasks import latest_task, save_task_event

    request, summary = completed_batch

    @project_task_call
    def fake_project_submit(values):
        return {
            "status": "completed", "execution_performed": True,
            "mlip_batch_completed": True, "result_summary": summary,
        }

    fake_project_submit(request)
    completed = latest_task(request)
    save_task_event(request, action="status", result={"status": "ok"})
    observed = latest_task(request)
    assert observed["calculation_id"] == completed["calculation_id"]
    assert observed["mlip_batch"] == completed["mlip_batch"]

    @project_task_call
    def fresh_project_submit(values):
        pytest.fail("completed batch dispatched after restart")

    repeated = fresh_project_submit(request)
    assert repeated["status"] == "completed"
    assert repeated["task_card"]["next_action"] == "collect"
    assert latest_task(request)["event_id"] == observed["event_id"]


@pytest.mark.parametrize("status,confirmed", [
    ("ok", False), ("uncertain", True), ("blocked", True), ("failed", True),
])
def test_unconfirmed_or_failed_mlip_execution_never_becomes_completed(
    completed_batch, status, confirmed,
):
    from project_host import project_task_call
    from project_tasks import latest_task

    request, summary = completed_batch

    @project_task_call
    def fake_project_submit(values):
        return {
            "status": status, "execution_performed": True,
            "mlip_batch_completed": confirmed, "result_summary": summary,
        }

    result = fake_project_submit(request)
    record = latest_task(request)
    assert not record.get("mlip_batch")
    assert result["task_card"]["stage"] != "completed"
