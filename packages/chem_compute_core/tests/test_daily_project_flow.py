from __future__ import annotations

import json
from pathlib import Path

import pytest
from _mcp_test_helpers import write_completed_vasp_task
from test_project_mcp_router import load_chem_mcp_server


@pytest.fixture
def project(monkeypatch, tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    server = load_chem_mcp_server()
    args = {
        "project_root": str(root),
        "task_id": "daily-1",
        "engine": "vasp",
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": "/scratch/project",
        "remote_workdir": "/scratch/project/daily-1",
        "task_family": "static",
        "input_file": "input.gjf",
        "resources": {"nodes": 1, "ntasks": 2, "walltime": "00:02:00", "partition": "compute"},
    }
    return server, args, evidence


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_daily_analysis_public_dispatch_accepts_minimal_real_outputs(project, engine):
    server, args, _ = project
    root = Path(args["project_root"])
    if engine == "vasp":
        output = root / "completed"
        write_completed_vasp_task(output, task_family="static", logical_task_id="static-clean")
        inputs = {"vasp_output_dir": str(output)}
    else:
        output = root / "completed.log"
        output.write_text(
            "SCF Done: E(RHF) = -1.117 A.U.\nNormal termination of Gaussian 16\n",
            encoding="utf-8",
        )
        inputs = {"log_path": str(output)}
    outcome = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_analyze",
        server.build_tools("compute"),
        {
            "project_root": str(root),
            "task_id": "completed",
            "engine": engine,
            "backend": "local",
            "execute": True,
            **inputs,
        },
        execution_mode="assist",
    )
    assert outcome["call_status"] == "ok", outcome
    assert outcome["payload"]["status"] == "ok", outcome
    assert not outcome["payload"]["blockers"], outcome


@pytest.mark.parametrize(
    "engine,action",
    [("vasp", "submit_canonical_vasp_task"), ("gaussian", "submit_canonical_slurm")],
)
def test_daily_submit_uses_real_scoped_ticket_and_automatic_records(
    project, monkeypatch, engine, action
):
    server, args, evidence = project
    from servers import authorization, gaussian_daily, vasp_daily

    args["engine"] = engine
    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
            "engines": [engine],
            "allowed_operations": ["submit"],
        }
    )
    assert lease["status"] == "ok"
    calls = []

    def submit(values):
        checked = authorization.validate_authorization_ticket_scope(
            ticket_path=values["authorization_ticket_path"],
            command_candidates=[action],
            target=values["target"],
            remote_paths=[values["workdir"]],
            resources=values["resources"],
            expected_artifacts=["OUTCAR"] if engine == "vasp" else ["input.log"],
        )
        assert checked["status"] == "authorized", checked
        assert values["dry_run"] is False
        assert "decision_context" not in values
        calls.append(values)
        return {
            "status": "submitted",
            "job_id": "123",
            "can_submit": True,
            "submission_attempted": True,
            "submission_performed": True,
        }

    monkeypatch.setattr(
        vasp_daily if engine == "vasp" else gaussian_daily, "daily_" + engine + "_submit", submit
    )
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == "submitted", result
    assert result["job_id"] == "123"
    assert result["execution_performed"] is True
    assert result["mutating_side_effects_executed"] is True
    assert len(calls) == 1
    records = [
        json.loads(line)
        for path in evidence.rglob("*.jsonl")
        for line in path.read_text().splitlines()
    ]
    assert {row["status"] for row in records} >= {"started", "submitted"}
    assert len({row["run_id"] for row in records}) == 1


def test_daily_submit_missing_lease_never_calls_engine(project, monkeypatch):
    server, args, _ = project
    from servers import vasp_daily

    monkeypatch.setattr(
        vasp_daily, "daily_vasp_submit", lambda _: pytest.fail("submission without lease")
    )
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == "blocked"
    assert result["execution_performed"] is False


def test_daily_unknown_submission_explains_retry_risk(project, monkeypatch):
    server, args, _ = project
    from servers import vasp_daily

    monkeypatch.setattr(
        vasp_daily,
        "daily_vasp_submit",
        lambda _: {
            "status": "BLOCK",
            "submission_attempted": True,
            "submission_performed": False,
            "blockers": ["submission_not_confirmed_check_remote_lock_before_retry"],
        },
    )
    result = server.chem_compute_project_submit(args)
    assert result["status"] == "blocked"
    assert result["execution_performed"] is True
    assert "不要重复提交" in result["next_step"]


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_unimplemented_local_engines_never_return_fake_jobs(project, engine):
    server, args, _ = project
    args.pop("remote_workdir")
    result = server.chem_compute_project_submit(
        {**args, "engine": engine, "backend": "local", "execute": True}
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["local_engine_execution_not_implemented"]
    assert not result["execution_performed"]


def test_project_authority_context_is_isolated(project, tmp_path):
    _, args, _ = project
    from servers.authorization import project_authorization_scope, resolve_project_root

    other = tmp_path / "other"
    other.mkdir()
    with project_authorization_scope(args["project_root"]):
        assert resolve_project_root() == Path(args["project_root"])
        with project_authorization_scope(str(other)):
            assert resolve_project_root() == other
        assert resolve_project_root() == Path(args["project_root"])


def test_standard_project_walltime_is_enforced(project):
    from servers.authorization import evaluate_resource_scope

    ticket = {"resource_budget": "nodes<=1; ntasks<=2", "walltime_budget": "00:02:00"}
    assert not evaluate_resource_scope(ticket, {"nodes": 1, "ntasks": 2, "walltime": "00:02:00"})[
        "blockers"
    ]
    assert evaluate_resource_scope(ticket, {"nodes": 1, "ntasks": 2, "walltime": "00:03:00"})[
        "blockers"
    ] == ["authorization_walltime_budget_exceeded"]


@pytest.mark.parametrize(
    "memory,blockers",
    [
        ("2GB", []),
        ("512G", ["authorization_memory_budget_exceeded"]),
        (None, ["authorization_memory_scope_invalid"]),
    ],
)
def test_declared_memory_budget_is_enforced(project, memory, blockers):
    from servers.authorization import evaluate_resource_scope

    checked = evaluate_resource_scope({"resource_budget": "max_mem=2G"}, {"mem": memory})
    assert checked["blockers"] == blockers


@pytest.mark.parametrize(
    "engine,names", [("vasp", ["OUTCAR", "OSZICAR"]), ("gaussian", ["input.log"])]
)
def test_daily_collection_reuses_read_only_transfers_without_tickets(
    project, monkeypatch, engine, names
):
    server, args, _ = project
    calls = []

    def collect(**values):
        calls.append(values)
        return {
            "status": "ok",
            "result": {
                "status": "collected",
                "collection_performed": True,
                "artifacts": [{"name": name} for name in names],
            },
        }

    monkeypatch.setattr(server, "_project_facade_collect_vasp_read_only_outputs", collect)
    monkeypatch.setattr(
        server,
        "issue_project_operation_ticket",
        lambda *a, **k: pytest.fail("read-only transfer ticket"),
    )
    result = server.chem_compute_project_collect(
        {**args, "engine": engine, "execute": True, "artifact_names": names}
    )
    assert result["status"] == "collected", result
    assert result["collect_executed"] is True
    assert calls[0]["expected_artifacts"] == names
    assert result["details"]["collection"]["artifacts"]


@pytest.mark.parametrize(
    "engine,names",
    [("vasp", []), ("vasp", ["../other/OUTCAR"]), ("vasp", ["POTCAR"]), ("gaussian", ["old.chk"])],
)
def test_daily_collection_rejects_missing_unsafe_or_unsupported_files(
    project, monkeypatch, engine, names
):
    server, args, _ = project
    monkeypatch.setattr(
        server,
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **k: pytest.fail("unsafe read"),
    )
    result = server.chem_compute_project_collect(
        {**args, "engine": engine, "execute": True, "artifact_names": names}
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["explicit_safe_artifact_names_required"]


def test_daily_status_includes_observed_job_progress(project, monkeypatch):
    server, args, _ = project
    monkeypatch.setattr(
        server,
        "chem_compute_real_run_status",
        lambda _: {
            "status": "ok",
            "scheduler": {"job_id": "123", "state": "RUNNING"},
            "progress": {"electronic_steps": 7},
        },
    )
    result = server.chem_compute_project_status({**args, "execute": True, "job_ids": ["123"]})
    assert result["details"]["scheduler"]["state"] == "RUNNING"
    assert result["details"]["progress"]["electronic_steps"] == 7


def test_daily_submit_exception_is_recorded_and_cannot_be_blindly_retried(project, monkeypatch):
    server, args, evidence = project
    from servers import authorization, vasp_daily

    authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
        }
    )

    def uncertain(_):
        raise TimeoutError("no response")

    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", uncertain)
    result = server.chem_compute_project_submit({**args, "execute": True})
    assert result["status"] == "blocked"
    assert result["execution_performed"] is True
    assert "不要重复提交" in result["next_step"]
    assert result["details"]["submission"]["retry_permitted"] is False
    records = [
        json.loads(line)
        for path in evidence.rglob("*.jsonl")
        for line in path.read_text().splitlines()
    ]
    assert {row["status"] for row in records} == {"started", "BLOCK"}
