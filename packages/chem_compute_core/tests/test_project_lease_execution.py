from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path


def _project_lease(
    tmp_path: Path,
    monkeypatch,
    *,
    gpu_limit: int | None = 1,
    max_cpus: int = 8,
    max_walltime_minutes: int = 60,
    gpu_limit_text: bool = False,
):
    from tools.mcp.servers import authorization

    project_root = tmp_path / "project"
    evidence_root = tmp_path / "evidence"
    project_root.mkdir()
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project_root))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    lease = authorization.authorization_create_project_lease(
        {
            "project_root": str(project_root),
            "evidence_root": str(evidence_root),
            "target": "test-cluster",
            "remote_root": "/scratch/project",
            "engines": ["vasp"],
            "allowed_operations": ["submit", "cancel"],
            "expected_artifacts": ["OUTCAR"],
            "resource_budget": (
                f"max_nodes=1 max_ntasks={max_cpus} gpus<={gpu_limit} max_mem=8G"
                if gpu_limit_text
                else "max_mem=8G"
                if gpu_limit is not None
                else "max_nodes=1 max_ntasks=64 max_mem=8G"
            ),
            "walltime_budget": f"max_walltime={max_walltime_minutes // 60:02}:00:00",
            **(
                {
                    "resource_limits": {
                        "max_nodes": 1,
                        "max_cpus": max_cpus,
                        "max_gpus": gpu_limit,
                        "max_walltime_minutes": max_walltime_minutes,
                        "max_storage_gb": 0,
                    }
                }
                if gpu_limit is not None and not gpu_limit_text
                else {}
            ),
            "ttl_seconds": 600,
        }
    )
    context = {
        "project_root": str(project_root),
        "evidence_root": str(evidence_root),
        "project_lease_path": lease["lease_path"],
    }
    return authorization, lease, context


def test_project_lease_checks_resources_and_remote_paths_before_append(tmp_path, monkeypatch):
    authorization, lease, context = _project_lease(tmp_path, monkeypatch)
    base = {
        **context,
        "target": "test-cluster",
        "engine": "vasp",
        "operation": "submit",
        "remote_paths": ["/scratch/project/task-1"],
    }
    allowed = authorization.validate_project_lease_scope(
        {**base, "resources": {"nodes": 1, "ntasks": 8, "gpus": 1, "walltime": "00:30:00", "mem": "8G"}},
        target=base["target"],
        engine=base["engine"],
        operation=base["operation"],
        remote_paths=base["remote_paths"],
    )
    assert allowed["status"] == "authorized", allowed
    assert allowed["resource_scope"]["limits"]["gpus"] == 1

    permitted_artifact = authorization.validate_project_lease_scope(
        base,
        target=base["target"],
        engine=base["engine"],
        operation=base["operation"],
        remote_paths=base["remote_paths"],
        expected_artifacts=["OUTCAR"],
    )
    assert permitted_artifact["status"] == "authorized", permitted_artifact
    denied_artifact = authorization.validate_project_lease_scope(
        base,
        target=base["target"],
        engine=base["engine"],
        operation=base["operation"],
        remote_paths=base["remote_paths"],
        expected_artifacts=["DOSCAR"],
    )
    assert denied_artifact["status"] == "denied"
    assert "authorization_artifact_scope_exceeded" in denied_artifact["blockers"]

    too_many_gpus = authorization.validate_project_lease_scope(
        base,
        target=base["target"],
        engine=base["engine"],
        operation=base["operation"],
        remote_paths=base["remote_paths"],
        resources={"nodes": 1, "ntasks": 8, "gpus": 2, "walltime": "00:30:00", "mem": "8G"},
    )
    assert too_many_gpus["status"] == "denied"
    assert "authorization_gpu_budget_exceeded" in too_many_gpus["blockers"]

    out_of_scope = authorization.validate_project_lease_scope(
        base,
        target=base["target"],
        engine=base["engine"],
        operation=base["operation"],
        remote_paths=["/scratch/project/../outside"],
        resources={"nodes": 1, "ntasks": 8, "walltime": "00:30:00", "mem": "8G"},
    )
    assert out_of_scope["status"] == "denied"
    assert "project_lease_remote_path_invalid" in out_of_scope["blockers"]
    assert not Path(lease["lease_path"]).with_name(
        f"{lease['lease_id']}.project-execution.jsonl"
    ).exists()


def test_project_lease_allows_zero_gpu_without_positive_gpu_scope(tmp_path, monkeypatch):
    authorization, _, context = _project_lease(
        tmp_path, monkeypatch, gpu_limit=None, max_cpus=64, max_walltime_minutes=1440
    )
    resources = {
        "nodes": 1,
        "ntasks": 64,
        "gpus": 0,
        "partition": "Samsung256",
        "walltime": "24:00:00",
    }
    checked = authorization.validate_project_lease_scope(
        context,
        target="test-cluster",
        engine="vasp",
        operation="submit",
        remote_paths=["/scratch/project/task-1"],
        resources=resources,
    )
    assert checked["status"] == "authorized", checked
    assert checked["resource_scope"]["request"]["gpus"] == 0
    assert checked["resource_scope"]["limits"]["gpus"] is None

    positive_gpu = authorization.validate_project_lease_scope(
        context,
        target="test-cluster",
        engine="vasp",
        operation="submit",
        remote_paths=["/scratch/project/task-1"],
        resources={**resources, "gpus": 1},
    )
    assert positive_gpu["status"] == "denied"
    assert "authorization_gpu_scope_missing" in positive_gpu["blockers"]


def test_project_lease_with_zero_gpu_limit_allows_cpu_only_and_denies_gpu(tmp_path, monkeypatch):
    authorization, _, context = _project_lease(
        tmp_path,
        monkeypatch,
        gpu_limit=0,
        max_cpus=64,
        max_walltime_minutes=1440,
        gpu_limit_text=True,
    )
    resources = {
        "nodes": 1,
        "ntasks": 64,
        "gpus": 0,
        "partition": "Samsung256",
        "walltime": "24:00:00",
    }
    cpu_only = authorization.validate_project_lease_scope(
        context,
        target="test-cluster",
        engine="vasp",
        operation="submit",
        remote_paths=["/scratch/project/task-1"],
        resources=resources,
    )
    assert cpu_only["status"] == "authorized", cpu_only
    assert cpu_only["resource_scope"]["request"]["gpus"] == 0

    positive_gpu = authorization.validate_project_lease_scope(
        context,
        target="test-cluster",
        engine="vasp",
        operation="submit",
        remote_paths=["/scratch/project/task-1"],
        resources={**resources, "gpus": 1},
    )
    assert positive_gpu["status"] == "denied"
    assert "authorization_gpu_budget_exceeded" in positive_gpu["blockers"]


def test_project_execution_log_is_lease_bound_and_concurrent_append_is_lossless(
    tmp_path, monkeypatch
):
    authorization, lease, context = _project_lease(tmp_path, monkeypatch)
    lease_path = Path(lease["lease_path"])
    original_lease = lease_path.read_bytes()

    def record(index: int):
        return authorization.record_project_execution(
            {
                **context,
                "run_id": f"run-{index}",
                "event": "started",
                "status": "started",
                "operation": "submit",
                "action": "submit_vasp_task",
                "engine": "vasp",
                "target": "test-cluster",
                "task_path": f"/scratch/project/task-{index}",
                "remote_paths": [f"/scratch/project/task-{index}"],
                "resources": {"nodes": 1, "ntasks": 4, "walltime": "00:30:00", "mem": "8G"},
                "job_id": str(index),
                "result_summary": "submitted",
            }
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(record, range(24)))

    assert all(result["status"] == "ok" for result in results), results
    log_path = Path(results[0]["record_path"])
    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert len(records) == 24
    assert {item["run_id"] for item in records} == {f"run-{index}" for index in range(24)}
    assert all(item["lease_id"] == lease["lease_id"] for item in records)
    assert all(item["execution_source"] == "mcp" for item in records)
    assert lease_path.read_bytes() == original_lease


def test_project_lease_revocation_preserves_lease_bytes_and_denies_new_execution(
    tmp_path, monkeypatch
):
    authorization, lease, context = _project_lease(tmp_path, monkeypatch)
    lease_path = Path(lease["lease_path"])
    original_lease = lease_path.read_bytes()
    revoked = authorization.authorization_revoke_project_lease(
        {**context, "lease_path": str(lease_path), "reason": "test revocation"}
    )
    assert revoked["status"] == "ok"
    assert lease_path.read_bytes() == original_lease
    denied = authorization.validate_project_lease_scope(
        context,
        target="test-cluster",
        engine="vasp",
        operation="submit",
        remote_paths=["/scratch/project/task"],
        resources={"nodes": 1, "ntasks": 1, "walltime": "00:10:00", "mem": "8G"},
    )
    assert denied["status"] == "denied"
    assert "project_lease_revoked" in denied["blockers"]


def test_started_project_execution_can_be_closed_after_lease_revocation(tmp_path, monkeypatch):
    authorization, lease, context = _project_lease(tmp_path, monkeypatch)
    lease_path = Path(lease["lease_path"])
    record_arguments = {
        **context,
        "run_id": "running-before-revocation",
        "operation": "submit",
        "action": "submit_vasp_task",
        "engine": "vasp",
        "target": "test-cluster",
        "task_path": "/scratch/project/task",
        "remote_paths": ["/scratch/project/task"],
        "resources": {"nodes": 1, "ntasks": 4, "walltime": "00:30:00", "mem": "8G"},
    }
    started = authorization.record_project_execution(record_arguments | {"event": "started"})
    assert started["status"] == "ok", started
    authorization.authorization_revoke_project_lease(
        {**context, "lease_path": str(lease_path), "reason": "revoked during execution"}
    )
    completed = authorization.record_project_execution(
        record_arguments | {"event": "failed", "status": "failed", "result_summary": "submit_failed"}
    )
    assert completed["status"] == "ok", completed
    rows = [
        json.loads(line)
        for line in Path(started["record_path"]).read_text(encoding="utf-8").splitlines()
    ]
    assert [row["event"] for row in rows] == ["started", "failed"]
