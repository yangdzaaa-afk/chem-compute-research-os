"""Source-backed status adaptation: query success is not job completion."""

import json
import subprocess
import sys
from pathlib import Path

import pytest
from _mcp_router_helpers import load_mcp_module

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "tools/mcp"))
from quantum_failure_diagnosis import quantum_failure_diagnosis
from quantum_job_status import scheduler_observation


def row(job="123", state="COMPLETED", exit_code="0:0", **extra):
    return {"JobId": job, "JobState": state, "ExitCode": exit_code, **extra}


def gaussian(*rows, primary="completed", fallback=None):
    evidence = {"primary": {"status": primary, "exit_code": 0 if primary == "completed" else 1}}
    if fallback:
        evidence["fallback"] = {
            "status": fallback,
            "exit_code": 0 if fallback == "completed" else 1,
        }
    return {
        "call_status": "ok",
        "result": {
            "status": "partial_ok" if fallback else "ok",
            "jobs": list(rows),
            "failed_by_job": {str(r["JobId"]): evidence for r in rows},
        },
    }


def vasp(primary, account=None):
    return {
        "call_status": "ok",
        "result": {
            "status": "ok",
            "lookup_by_job": {"123": primary},
            "accounting_by_job": {"123": account},
            "errors_by_job": {},
            "execution": {"status": "completed"},
        },
    }


@pytest.mark.parametrize(
    "state,exit_code,expected,terminal",
    [
        ("COMPLETED", "0:0", "completed", True),
        ("COMPLETED", "", "unknown", False),
        ("COMPLETED", "1:0", "unknown", False),
        ("COMPLETED", "0:9", "unknown", False),
        ("FAILED", "1:0", "failed", True),
        ("TIMEOUT", "", "failed", True),
        ("OUT_OF_MEMORY", "", "failed", True),
        ("CANCELLED by 12", "", "cancelled", True),
        ("RUNNING", "0:0", "running", False),
        ("COMPLETING", "0:0", "running", False),
        ("PENDING", "0:0", "pending", False),
        ("REQUEUED", "0:0", "pending", False),
        ("SUSPENDED", "0:0", "waiting", False),
        ("FAILED+", "1:0", "unknown", False),
    ],
)
def test_terminal_requires_exact_evidence(state, exit_code, expected, terminal):
    result = scheduler_observation(gaussian(row(state=state, exit_code=exit_code)), ["123"])
    assert result["status"] == expected
    assert result["terminal_confirmed"] is terminal
    assert result["jobs"][0]["job_id"] == "123"


@pytest.mark.parametrize("job", ["123.batch", "123.extern", "124", "123_0"])
def test_wrong_or_step_id_never_becomes_parent(job):
    result = scheduler_observation(gaussian(row(job=job)), ["123"])
    assert result["status"] == "unknown"
    assert not result["terminal_confirmed"]


def test_exact_array_element_and_duplicate_request():
    result = scheduler_observation(gaussian(row(job="123_4")), ["123_4"])
    assert result["job_id"] == "123_4" and result["terminal_confirmed"]
    assert scheduler_observation(gaussian(row()), ["123", "123"])["status"] == "unknown"
    array = row(job="999", ArrayJobId="123", ArrayTaskId="4")
    wrapper = gaussian(array)
    wrapper["result"]["failed_by_job"]["123_4"] = wrapper["result"]["failed_by_job"]["999"]
    assert scheduler_observation(wrapper, ["123_4"])["status"] == "completed"
    array["JobId"] = "999.batch"
    assert scheduler_observation(wrapper, ["123_4"])["status"] == "unknown"


def test_duplicate_or_failed_transport_text_is_not_evidence():
    for wrapper in [
        gaussian(row(), row()),
        gaussian(row(), primary="failed"),
        gaussian(row(detail_source="sacct"), primary="failed", fallback="failed"),
    ]:
        assert scheduler_observation(wrapper, ["123"])["status"] == "unknown"
    wrapper = gaussian(row())
    wrapper["call_status"] = "error"
    assert scheduler_observation(wrapper, ["123"])["status"] == "unknown"


def test_successful_accounting_fallback_survives_failed_scontrol():
    result = scheduler_observation(
        gaussian(row(detail_source="sacct"), primary="failed", fallback="completed"), ["123"]
    )
    assert result["status"] == "completed" and result["terminal_confirmed"]


def test_vasp_nested_snapshot_conflict_and_missing_exit():
    assert scheduler_observation(vasp(row()), ["123"])["status"] == "completed"
    assert scheduler_observation(vasp(row(exit_code=""), row()), ["123"])["status"] == "completed"
    assert scheduler_observation(vasp(row(state="RUNNING"), row()), ["123"])["status"] == "unknown"
    assert (
        scheduler_observation(vasp(row(WorkDir="/a"), row(WorkDir="/b")), ["123"])["status"]
        == "unknown"
    )
    wrapper = vasp(row())
    wrapper["result"]["errors_by_job"]["123"] = {"failure_class": "duplicate"}
    assert scheduler_observation(wrapper, ["123"])["status"] == "unknown"


@pytest.mark.parametrize("state", ["TIMEOUT", "FAILED", "COMPLETED"])
def test_vasp_accounting_fills_missing_fields_and_preserves_source_times(state):
    wrapper = vasp(row(state="", exit_code=""), row(state=state, WorkDir="/project/task"))
    wrapper["result"].update(
        snapshot_id="monitor-snapshot:fixture",
        observed_at="2026-11-24T04:37:01Z",
        queue={"jobs": []},
        sources=[
            {"source_id": "scontrol:123", "status": "observed", "raw_completed_at": "2026-11-24T04:37:00Z"},
            {"source_id": "sacct:123", "status": "observed", "raw_completed_at": "2026-11-24T04:37:01Z"},
            {"source_id": "queue", "status": "observed", "raw_completed_at": "2026-11-24T04:36:59Z"},
        ],
    )
    result = scheduler_observation(wrapper, ["123"])
    assert result["status"] == ("completed" if state == "COMPLETED" else "failed")
    assert result["terminal_confirmed"] is True
    observed = result["jobs"][0]
    assert observed["raw_state"] == state
    assert observed["workdir"] == "/project/task"
    assert observed["exit_code"] == "0:0"
    assert observed["source_observations"] == wrapper["result"]["sources"]
    assert result["observed_at"] == "2026-11-24T04:37:01Z"


@pytest.mark.parametrize("field", ["job_id", "state", "exit_code", "workdir", "queue_state"])
def test_vasp_true_conflicts_block_terminal_and_explain_bounded_recheck(field):
    primary, account = row(WorkDir="/a"), row(WorkDir="/a")
    if field == "job_id":
        primary["JobId"] = "124"
    elif field == "state":
        primary["JobState"] = "TIMEOUT"
    elif field == "exit_code":
        account["ExitCode"] = "1:0"
    elif field == "workdir":
        account["WorkDir"] = "/b"
    wrapper = vasp(primary, account)
    wrapper["result"].update(
        observed_at="2026-11-24T04:37:01Z",
        sources=[{"source_id": "sacct:123", "raw_completed_at": "2026-11-24T04:37:01Z"}],
        queue={"jobs": [{"job_id": "123", "state": "RUNNING"}]} if field == "queue_state" else {},
    )
    result = scheduler_observation(wrapper, ["123"])
    assert result["status"] == "unknown" and not result["terminal_confirmed"]
    observed = result["jobs"][0]
    assert observed["reason"] == "scheduler_observations_conflict"
    conflict = next(item for item in observed["conflicts"] if item["field"] == field)
    assert conflict["observed_at"] == wrapper["result"]["observed_at"]
    assert "sacct:123" in conflict["sources"]
    assert conflict["source_observations"] == wrapper["result"]["sources"]
    assert observed["recommended_recheck"]["read_only"] is True
    assert observed["recommended_recheck"]["job_ids"] == ["123"]
    assert observed["recommended_recheck"]["max_attempts"] == 1


def test_vasp_terminal_is_not_confirmed_when_queue_observation_failed():
    wrapper = vasp(row(state="TIMEOUT"), row(state="TIMEOUT"))
    wrapper["result"].update(
        sources=[
            {"source_id": "sacct:123", "status": "observed"},
            {
                "source_id": "queue",
                "status": "failed",
                "raw_completed_at": "2026-11-24T04:37:01Z",
                "error": {"failure_class": "monitor_queue_command_failed"},
            },
        ],
        queue={"jobs": []},
    )
    result = scheduler_observation(wrapper, ["123"])
    assert result["status"] == "unknown"
    assert result["terminal_confirmed"] is False
    assert result["jobs"][0]["reason"] == "scheduler_queue_observation_unavailable"
    assert result["jobs"][0]["missing_observations"][0]["source_id"] == "queue"
    assert result["jobs"][0]["recommended_recheck"]["read_only"] is True


@pytest.mark.parametrize(
    "states,expected,terminal",
    [
        (["FAILED", "RUNNING"], "running", False),
        (["COMPLETED", "PENDING"], "pending", False),
        (["COMPLETED", "FAILED"], "failed", True),
        (["COMPLETED", "CANCELLED"], "cancelled", True),
        (["COMPLETED", "COMPLETED"], "completed", True),
    ],
)
def test_multiple_jobs_are_not_early_terminal(states, expected, terminal):
    result = scheduler_observation(
        gaussian(*(row(job=str(123 + i), state=s) for i, s in enumerate(states))), ["123", "124"]
    )
    assert result["status"] == expected and result["terminal_confirmed"] is terminal
    assert "job_id" not in result
    assert len(result["jobs"]) == 2


def test_missing_one_job_blocks_aggregate_terminal():
    result = scheduler_observation(gaussian(row()), ["123", "124"])
    assert result["status"] == "unknown" and not result["terminal_confirmed"]


@pytest.mark.parametrize(
    "engine,name,text,code",
    [
        ("vasp", "OUTCAR", "ZBRENT: fatal error token=secret", "vasp_zbrent_fatal_error"),
        (
            "gaussian",
            "molecule.log",
            "Convergence failure -- Error termination l502.exe token=secret",
            "gaussian_scf_convergence",
        ),
    ],
)
def test_bounded_domain_markers_never_copy_raw_logs(tmp_path, engine, name, text, code):
    directory = tmp_path / "run"
    directory.mkdir()
    (directory / name).write_text("a" * 40000 + "\n" + text)
    observation = scheduler_observation(gaussian(row(state="FAILED")), ["123"])
    calls = []

    def local_reader(**kwargs):
        calls.append(kwargs)
        result = subprocess.run(
            ["sh", "-c", kwargs["remote_command"]], capture_output=True, text=True, check=True
        )
        return {"status": "completed", "exit_code": 0, "stdout": result.stdout}

    diagnosis = quantum_failure_diagnosis(
        engine=engine,
        observation=observation,
        remote_root=str(tmp_path),
        run_remote=local_reader,
        arguments={"remote_workdir": str(directory), "input_file": "molecule.gjf"},
    )
    assert len(calls) == 1
    assert code in [r["code"] for r in diagnosis["observations"]]
    assert "secret" not in json.dumps(diagnosis)
    observed = [r for r in diagnosis["logs"] if r["status"] == "observed"]
    assert len(observed) == 1 and observed[0]["truncated"]
    assert observed[0]["captured_bytes"] == 32768
    assert diagnosis["root_cause_confirmed"] is False and diagnosis["retry_performed"] is False


def test_diagnosis_does_not_probe_conflicting_directory_or_fixture(tmp_path):
    def forbidden(**kwargs):
        pytest.fail("must not read additional logs")

    wrapper = gaussian(row(state="FAILED", WorkDir="/other/run"))
    observation = scheduler_observation(wrapper, ["123"])
    result = quantum_failure_diagnosis(
        engine="gaussian",
        observation=observation,
        remote_root=str(tmp_path),
        run_remote=forbidden,
        arguments={"remote_workdir": str(tmp_path)},
    )
    assert result["log_observation"] == "scheduler_workdir_conflict"
    assert [r["name"] for r in result["logs"]] == ["stdout", "stderr"]
    observation["jobs"][0]["source_kind"] = "fixture"
    quantum_failure_diagnosis(
        engine="vasp",
        observation=observation,
        remote_root=str(tmp_path),
        run_remote=forbidden,
        arguments={"remote_workdir": "/other/run"},
    )


def test_boot_failure_is_classified_as_scheduler_environment_failure(tmp_path):
    observation = scheduler_observation(gaussian(row(state="BOOT_FAIL")), ["123"])

    diagnosis = quantum_failure_diagnosis(
        engine="vasp",
        observation=observation,
        remote_root=str(tmp_path),
        run_remote=lambda **_: pytest.fail("boot failure must not trigger a retry"),
        arguments={},
    )

    assert diagnosis["observations"] == [
        {"code": "scheduler_boot_failure", "source": "scheduler", "certainty": "observed"}
    ]
    assert diagnosis["failure_domain"] == "cluster_environment"
    assert diagnosis["retry_performed"] is False


def test_launcher_failure_is_classified_as_cluster_environment_failure(tmp_path):
    directory = tmp_path / "run"
    directory.mkdir()
    (directory / "stderr").write_text("mpirun: command not found\n")
    observation = scheduler_observation(gaussian(row(state="FAILED")), ["123"])

    def local_reader(**kwargs):
        result = subprocess.run(
            ["sh", "-c", kwargs["remote_command"]], capture_output=True, text=True, check=True
        )
        return {"status": "completed", "exit_code": 0, "stdout": result.stdout}

    diagnosis = quantum_failure_diagnosis(
        engine="vasp",
        observation=observation,
        remote_root=str(tmp_path),
        run_remote=local_reader,
        arguments={"remote_workdir": str(directory)},
    )

    assert {item["code"] for item in diagnosis["observations"]} >= {
        "vasp_launcher_missing"
    }
    assert diagnosis["failure_domain"] == "cluster_environment"
    assert diagnosis["retry_performed"] is False


@pytest.mark.parametrize(
    "state", ["FAILED", "CANCELLED", "TIMEOUT", "COMPLETED", "RUNNING"]
)
def test_source_project_status_to_workbench_and_durable_task(monkeypatch, tmp_path, state):
    from _mcp_router_helpers import load_chem_mcp_server
    from chem_compute_ops.workbench_projection import workbench_projection_path

    server = load_chem_mcp_server()
    project = tmp_path / "project"
    project.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    (tmp_path / "evidence").mkdir()
    calls = []

    def delegate(**kwargs):
        calls.append(kwargs)
        assert kwargs["tool"] == "remote_gaussian_status"
        assert kwargs["arguments"]["include_sacct"] is True
        return gaussian(
            row(state=state, detail_source="sacct"), primary="failed", fallback="completed"
        )

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_status'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis_ports'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_status'), "run_remote_process", lambda **kwargs: {"status": "failed"})
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "run_remote_process", lambda **kwargs: {"status": "failed"})
    monkeypatch.setattr(load_mcp_module('mcp_transfer_ports'), "run_remote_process", lambda **kwargs: {"status": "failed"})
    result = server.chem_compute_project_status(
        {
            "project_root": str(project),
            "task_id": "molecule",
            "engine": "gaussian",
            "job_ids": ["123"],
            "include_progress": False,
            "execute": True,
            "remote_workdir": "/home/gengzi/yzw/.chem-compute-developer-validation/molecule",
        }
    )
    assert calls and result["job_id"] == "123", result
    expected_status = {
        "FAILED": "failed",
        "CANCELLED": "cancelled",
        "TIMEOUT": "failed",
        "COMPLETED": "completed",
        "RUNNING": "running",
    }[state]
    assert result["scheduler_terminal_confirmed"] is (state != "RUNNING")
    assert result["details"]["scheduler_observation"]["status"] == expected_status
    assert result["details"]["scheduler_observation"]["jobs"][0]["raw_state"] == state
    projection = json.loads(workbench_projection_path(project).read_text())
    assert projection["tasks"][0]["status"] == expected_status
    assert not projection["figures"]
    assert result.get("task_record_ref") and "recording_error" not in result
    assert result["task_card"]["next_action"] == (
        "review"
        if state in {"FAILED", "CANCELLED", "TIMEOUT"}
        else "collect"
        if state == "COMPLETED"
        else "monitor"
    )


def test_monitor_rejects_duplicate_rows_before_lookup_loses_them():
    from servers import remote_cluster, remote_monitor_snapshot

    frames = [
        {
            "source_id": "scontrol:123",
            "status": "observed",
            "payload": "JobId=123 JobState=COMPLETED ExitCode=0:0\nJobId=123 JobState=COMPLETED ExitCode=0:0",
        }
    ]
    result = remote_monitor_snapshot._job_observations(remote_cluster, frames, ["123"])
    assert result.lookup_by_job["123"] is None
    assert result.errors_by_job["123"].failure_class == "scheduler_job_duplicate"


def test_vasp_framed_snapshot_preserves_completed_allocation(monkeypatch):
    from _mcp_router_helpers import load_chem_mcp_server, router_vasp_snapshot_fixture

    server = load_chem_mcp_server()
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_status'),
        "run_remote_process",
        lambda **kwargs: pytest.fail("fixture must not read remote logs"),
    )
    result = server.chem_compute_real_run_status(
        {
            "engine": "vasp",
            "job_ids": ["12345"],
            "execute": True,
            "snapshot_arguments": {
                "fixture_stdout": router_vasp_snapshot_fixture(
                    job_id="12345", workdir="/home/gengzi/yzw/fixture", state="COMPLETED"
                )
            },
        }
    )
    assert result["scheduler_observation"]["status"] == "completed"
    assert result["scheduler_terminal_confirmed"] is True
    assert result["scheduler_completed_is_scientific_success"] is False
    # include_sacct must be accepted by the real delegated tool schema.
    schema = server.build_tools("remote-cluster")["remote_gaussian_status"].input_schema
    assert not server.validate_mcp_arguments(schema, {"job_ids": ["123"], "include_sacct": True})
