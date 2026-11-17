"""Regressions for the three reported daily VASP MCP submission failures."""

from __future__ import annotations

import inspect
import json
import shlex
from pathlib import Path

import pytest
from test_project_mcp_router import load_chem_mcp_server


@pytest.fixture
def case(monkeypatch, tmp_path):
    project = tmp_path / "project"
    project.mkdir()
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.delenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", raising=False)
    server = load_chem_mcp_server()
    arguments = {
        "project_root": str(project),
        "task_id": "daily-regression",
        "engine": "vasp",
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": "/scratch/test",
        "remote_workdir": "/scratch/test/daily-regression",
        "task_family": "static",
        "resources": {"nodes": 1, "ntasks": 1, "walltime": "00:01:00", "partition": "test"},
    }
    return server, arguments, project, evidence


def bundle_at(project):
    bundle = project / "bundle"
    bundle.mkdir()
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (bundle / name).write_text(f"{name} transfer-test bytes; not scientific input\n")
    return bundle


def test_prepare_passes_explicit_root_through_materialization(case, monkeypatch):
    server, args, project, _ = case
    bundle = bundle_at(project)
    staged = []

    def delegate(*, server, tool, arguments):
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        assert tool == "vasp_materialize_input_bundle"
        staged.append(arguments)
        return {"call_status": "ok", "result": {"status": "ok", "readback_verified": True}}

    from servers import vasp_daily

    monkeypatch.setattr(server, "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(server, "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", lambda a: {"status": "planned"})
    result = server.chem_compute_project_prepare(
        {**args, "local_bundle_dir": str(bundle), "execute": True}
    )
    assert staged[0]["remote_root"] == args["remote_root"]
    assert result["prepare_stages"]["readback_verified"] is True


@pytest.mark.parametrize("use_request_root", [True, False])
def test_stage_guard_uses_request_or_validated_lease_root(case, monkeypatch, use_request_root):
    server, args, project, _ = case
    archive = project / "bundle.tgz"
    archive.write_bytes(b"fixture")
    monkeypatch.setattr(server, "REMOTE_PROJECT_ROOT", "")
    calls = []

    def remote(**values):
        argv = shlex.split(values["remote_command"])
        assert argv[-2] == args["remote_root"]
        calls.append(values)
        return {"status": "completed", "stdout": argv[-1] + "\n", "exit_code": 0}

    monkeypatch.setattr(server, "run_remote_process", remote)
    inputs = args if use_request_root else {k: v for k, v in args.items() if k != "remote_root"}
    block, receipt = server._prepare_authorized_stage_transfer(
        inputs,
        local_path=archive,
        archive_name="bundle.tgz",
        authorization={
            "status": "authorized",
            "mode": "project_lease",
            "remote_root": args["remote_root"],
        },
    )
    assert block is None, block
    assert receipt.resolved_workdir == args["remote_workdir"]
    assert len(calls) == 2


def test_destination_guard_default_resolves_current_configuration(case, monkeypatch):
    server, args, _, _ = case
    monkeypatch.setattr(server, "REMOTE_PROJECT_ROOT", args["remote_root"])
    command = server.build_guarded_remote_transfer_destination_command(args["remote_workdir"])
    assert shlex.split(command)[-2:] == [args["remote_root"], args["remote_workdir"]]
    assert "destination_outside_configured_root" in command


def test_materialization_optional_manifest_matches_public_schema(case):
    server, _args, project, _ = case
    bundle = bundle_at(project)
    result = server.invoke_mcp_tool(
        "vasp",
        "vasp_materialize_input_bundle",
        server.build_tools("vasp"),
        {
            "backend": "local",
            "local_bundle_dir": str(bundle),
            "remote_workdir": str(project / "staged"),
        },
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    payload = result["payload"]
    assert payload["status"] == "ok", payload
    assert payload["manifest_path"] == str(bundle / "vasp_stage_manifest.json")
    manifest = json.loads(Path(payload["manifest_path"]).read_text())
    assert manifest["readback_verified"] is True
    assert all(item["sha256"] == item["expected_sha256"] for item in manifest["files"])


def test_remote_materialization_accepts_validated_project_lease(case, monkeypatch):
    server, args, project, _ = case
    import chem_mcp_server as materializer
    from servers import authorization

    bundle = bundle_at(project)
    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=1",
            "walltime_budget": "00:01:00",
            "ttl_seconds": 600,
            "engines": ["vasp"],
            "allowed_operations": ["prepare"],
        }
    )
    monkeypatch.setattr(materializer, "REMOTE_PROJECT_ROOT", "")
    calls = []
    remote_signature = inspect.signature(materializer.run_remote_process)

    def remote(**values):
        remote_signature.bind(**values)
        calls.append(values["tool_id"])
        stdout = ""
        if values["tool_id"] == "remote-transfer-destination-guard":
            argv = shlex.split(values["remote_command"])
            assert argv[-2] == args["remote_root"]
            stdout = argv[-1] + "\n"
        elif values["tool_id"] == "remote-vasp-materialization-readback":
            stdout = "".join(
                f"{name}\t{(bundle / name).stat().st_size}\t{server.file_sha256(bundle / name)}\n"
                for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR")
            )
        return {"status": "completed", "stdout": stdout, "stderr": "", "exit_code": 0}

    monkeypatch.setattr(materializer, "run_remote_process", remote)
    monkeypatch.setattr(
        materializer,
        "_execute_remote_transfer_put",
        lambda receipt: {"status": "completed", "exit_code": 0},
    )
    result = server.invoke_mcp_tool(
        "vasp",
        "vasp_materialize_input_bundle",
        server.build_tools("vasp"),
        {
            **{
                key: value
                for key, value in args.items()
                if key not in {"task_id", "engine", "task_family"}
            },
            "local_bundle_dir": str(bundle),
            "project_lease_path": lease["lease_path"],
        },
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    assert result["payload"].get("readback_verified") is True, json.dumps(result, indent=2)
    assert calls.count("remote-transfer-destination-guard") == 2


def test_stage_guard_rechecks_canonical_destination_against_lease(case, monkeypatch):
    server, args, project, _ = case
    archive = project / "bundle.tgz"
    archive.write_bytes(b"fixture")
    monkeypatch.setattr(
        server,
        "resolve_remote_transfer_destination",
        lambda target, path, **kwargs: {
            "status": "completed",
            "path": path.replace("/scratch/test", "/scratch/other"),
        },
    )
    block, receipt = server._prepare_authorized_stage_transfer(
        args,
        local_path=archive,
        archive_name="bundle.tgz",
        authorization={
            "status": "authorized",
            "mode": "project_lease",
            "remote_root": args["remote_root"],
        },
    )
    assert receipt is None
    assert "authorization_remote_path_out_of_scope" in block["blockers"]


def test_transfer_put_passes_request_root_to_lexical_and_canonical_checks(case, monkeypatch):
    server, args, project, _ = case
    source = project / "transfer.txt"
    source.write_text("isolated transfer fixture\n")
    monkeypatch.setattr(server, "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(
        server, "admit_remote_mutation", lambda *a, **kw: (None, {"status": "authorized"})
    )
    roots = []

    def resolve(target, path, **kwargs):
        roots.append(kwargs["remote_root"])
        return {"status": "completed", "path": path}

    monkeypatch.setattr(server, "resolve_remote_transfer_destination", resolve)
    monkeypatch.setattr(
        server, "_execute_remote_transfer_put", lambda receipt: {"status": "completed"}
    )
    result = server.remote_transfer_put(
        {**args, "local_path": str(source), "remote_path": args["remote_workdir"] + "/transfer.txt"}
    )
    assert result["status"] == "completed", result
    assert roots == [args["remote_root"]]


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_submit_preview_does_not_connect_to_durable_authority(case, monkeypatch, mode):
    server, args, _, evidence = case
    import project_tasks
    from servers import vasp_daily

    monkeypatch.setenv("CHEM_COMPUTE_TASK_AUTHORITY_DSN", "postgresql://example.invalid/daily")
    monkeypatch.setattr(
        project_tasks, "hydrate_task", lambda a: pytest.fail("preview read authority")
    )
    calls = []

    def preview(values):
        calls.append(values)
        assert values["dry_run"] is True
        return {"status": "planned", "can_submit": False, "submission_attempted": False}

    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", preview)
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_submit",
        server.build_tools("compute"),
        {**args, "execute": False},
        execution_mode=mode,
    )
    assert result["call_status"] == "ok", result
    payload = result["payload"]
    assert payload["status"] == "planned", payload
    assert payload["contract_version"] == "chem.mcp.project-facade.v1"
    assert payload["action"] == "submit"
    assert payload["execution_performed"] is False
    assert payload["run_id"]
    assert len(calls) == 1
    assert not list(evidence.rglob("submit-reservation"))


def test_live_database_failure_keeps_standard_safe_facade_response(case, monkeypatch):
    server, args, _, _ = case
    import project_tasks
    from chem_compute_ops.sqlite_durable_state_store import DurableStateIntegrityError

    class FakeConnectionError(Exception):
        sqlstate = "08001"

    def hydrate(values):
        try:
            raise FakeConnectionError(
                "connection refused password=secret postgresql://user:secret@host/db"
            )
        except FakeConnectionError as exc:
            raise DurableStateIntegrityError("durable state database connect failed") from exc

    monkeypatch.setattr(project_tasks, "hydrate_task", hydrate)
    result = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_submit",
        server.build_tools("compute"),
        {**args, "execute": True},
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result
    payload = result["payload"]
    assert payload["status"] == "blocked"
    assert payload["execution_performed"] is False
    assert payload["action"] == "submit"
    assert payload["run_id"]
    diagnostic = payload["details"]["task_authority_error"]
    assert diagnostic["cause_type"] == "FakeConnectionError"
    assert diagnostic["sqlstate"] == "08001"
    assert diagnostic["reason"] == "connection_refused"
    assert diagnostic["stage"] == "connect"
    assert diagnostic["configuration_source"] == "CHEM_COMPUTE_TASK_AUTHORITY_DSN"
    assert "secret" not in json.dumps(payload)
    assert "postgresql://" not in json.dumps(payload)


def test_controlled_preview_keeps_authority_check(case, monkeypatch):
    server, args, _, _ = case
    import project_tasks

    def denied(values):
        raise ValueError("task_authority_event_integrity")

    monkeypatch.setattr(project_tasks, "hydrate_task", denied)
    with server.execution_mode_scope("controlled"):
        payload = server.chem_compute_project_submit({**args, "execute": False})
    assert payload["status"] == "blocked", payload
    assert "task_authority_event_integrity" in payload["blockers"]
