import json

import pytest
from chem_compute_ops.workbench_projection import record_project_operation_result


@pytest.mark.parametrize("state", ["failed", "cancelled", "running", "pending", "completed"])
def test_scheduler_state_not_query_success(tmp_path, state):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="md-1",
        engine="md",
        action="status",
        result={
            "status": "ok",
            "job_id": "123",
            "scheduler_terminal_confirmed": state in {"failed", "cancelled", "completed"},
            "details": {
                "scheduler": {"job_id": "123", "status": state, "raw_state": state.upper()}
            },
        },
    )
    task = json.loads(path.read_text())["tasks"][0]
    assert task["status"] == state
    if state in {"failed", "cancelled"}:
        assert task["needs_attention"] is True
        note = task["stages"][0]["result_note"]
        assert note["state"] == "review"
        assert note["source_id"] == "123"
        assert note["next_actions"]


def test_unconfirmed_or_mismatched_terminal_not_completed(tmp_path):
    for confirmed, job in [(False, "123"), (True, "456")]:
        path = record_project_operation_result(
            project_root=tmp_path,
            task_id="md-1",
            engine="md",
            action="status",
            result={
                "status": "ok",
                "job_id": "123",
                "scheduler_terminal_confirmed": confirmed,
                "details": {"scheduler": {"job_id": job, "status": "completed"}},
            },
        )
        assert json.loads(path.read_text())["tasks"][0]["status"] == "unknown"


def test_failure_note_binds_diagnosis_and_does_not_copy_untrusted_text(tmp_path):
    result = {
        "status": "ok",
        "run_id": "run-old",
        "job_id": "123",
        "scheduler_terminal_confirmed": True,
        "details": {
            "scheduler": {"job_id": "123", "status": "failed"},
            "failure_diagnosis": {
                "schema_version": "chem.compute.md.failure-diagnosis.v1",
                "job_id": "123",
                "observations": [{"code": "gromacs_segmentation_fault", "message": "token=secret"}],
                "logs": [{"status": "observed", "truncated": True}],
            },
        },
    }
    kwargs = {"project_root": tmp_path, "task_id": "md-1", "engine": "md"}
    path = record_project_operation_result(**kwargs, action="status", result=result)
    payload = json.loads(path.read_text())
    note = payload["tasks"][0]["stages"][0]["result_note"]
    assert "段错误" in str(note) and "根因" in str(note)
    assert "末尾" in str(note) and "部分诊断" in str(note)
    assert "secret" not in path.read_text()
    record_project_operation_result(
        **kwargs,
        action="submit",
        result={"status": "submitted", "run_id": "run-new", "job_id": "456"},
    )
    task = json.loads(path.read_text())["tasks"][0]
    assert task["current_run_id"] == "run-new"
    assert task["needs_attention"] is False
    assert task["stages"][0]["result_note"]["source_id"] == "run-old"
    result["details"]["failure_diagnosis"]["job_id"] = "unrelated-job"
    record_project_operation_result(**kwargs, action="status", result=result)
    note = json.loads(path.read_text())["tasks"][0]["stages"][0]["result_note"]
    assert "段错误" not in str(note)


def test_failed_query_does_not_claim_job_failed(tmp_path):
    path = record_project_operation_result(
        project_root=tmp_path,
        task_id="md-1",
        engine="md",
        action="status",
        result={"status": "failed", "run_id": "query-1"},
    )
    note = json.loads(path.read_text())["tasks"][0]["stages"][0]["result_note"]
    assert "尚未确认" in note["summary"]
    assert "查询失败不代表" in str(note["findings"])


def test_quantum_mixed_jobs_show_individual_states_without_early_completion(tmp_path):
    result = {
        "status": "running",
        "job_ids": ["123", "124"],
        "scheduler_terminal_confirmed": False,
        "details": {
            "scheduler_observation": {
                "schema_version": "chem.compute.scheduler-observation.v1",
                "job_ids": ["123", "124"],
                "status": "running",
                "terminal_confirmed": False,
                "jobs": [
                    {"job_id": "123", "status": "failed", "terminal_confirmed": True},
                    {"job_id": "124", "status": "running", "terminal_confirmed": False},
                ],
            }
        },
    }
    path = record_project_operation_result(
        project_root=tmp_path, task_id="batch", engine="vasp", action="status", result=result
    )
    data = json.loads(path.read_text())
    assert data["tasks"][0]["status"] == "running"
    assert data["tasks"][0]["needs_attention"] is True
    rows = [r for r in data["raw_results"] if r["type"] == "scheduler_job_status"]
    assert [(r["source"], r["value"]) for r in rows] == [("123", "失败"), ("124", "进行中")]
    result["details"]["scheduler_observation"]["job_ids"] = ["999"]
    record_project_operation_result(
        project_root=tmp_path, task_id="batch", engine="vasp", action="status", result=result
    )
    assert json.loads(path.read_text())["tasks"][0]["status"] == "unknown"


@pytest.mark.parametrize(
    "engine,code", [("vasp", "vasp_brmix_serious"), ("gaussian", "gaussian_scf_convergence")]
)
def test_quantum_failure_note_uses_fixed_wording(tmp_path, engine, code):
    result = {
        "status": "failed",
        "job_id": "123",
        "scheduler_terminal_confirmed": True,
        "details": {
            "failure_diagnosis": {
                "schema_version": f"chem.compute.{engine}.failure-diagnosis.v1",
                "job_id": "123",
                "observations": [{"code": code, "message": "untrusted token=secret"}],
                "logs": [],
                "expected_log_count": 3,
            }
        },
    }
    path = record_project_operation_result(
        project_root=tmp_path, task_id="one", engine=engine, action="status", result=result
    )
    text = path.read_text()
    assert "secret" not in text
    note = json.loads(text)["tasks"][0]["stages"][0]["result_note"]
    assert code in [d["code"] for d in note["diagnostics"]]
    assert "根因" in str(note) and "部分诊断日志" in str(note)
