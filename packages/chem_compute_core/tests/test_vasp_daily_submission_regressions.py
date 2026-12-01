"""Regressions for the three reported daily VASP MCP submission failures."""

from __future__ import annotations

import hashlib
import inspect
import json
import shlex
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import write_minimal_vasp_input_set
from chem_compute_core.execution_mode import execution_mode_scope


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
        "remote_workdir": "/scratch/test/calculations/daily_regression_01",
        "task_family": "static",
        "resources": {"nodes": 1, "ntasks": 1, "walltime": "00:01:00", "partition": "test"},
    }
    return server, arguments, project, evidence


def bundle_at(project):
    bundle = project / "03_计算" / "daily_regression_01"
    bundle.mkdir(parents=True)
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (bundle / name).write_text(f"{name} transfer-test bytes; not scientific input\n")
    return bundle


def test_inline_submit_records_centered_identity_and_retains_prepared_source(case):
    _, args, project, _ = case
    from mcp_project_daily_submit import _project_facade_prepare_and_submit_vasp

    original = {name: {"sha256": "a" * 64, "bytes": 10} for name in ("INCAR", "POSCAR", "KPOINTS", "POTCAR")}
    centered = {**original, "POSCAR": {"sha256": "b" * 64, "bytes": 20}}
    normalization = {"published": True, "rechecked": True}
    prepared = {
        "status": "planned", "input_identity": original, "preparation_plan": {"input_sha256": "old"},
        "prepare_stages": {"readback_verified": True, "input_identity": original},
    }
    actual = {"input_identity": centered, "adsorption_centering": normalization}
    result = _project_facade_prepare_and_submit_vasp(
        {**args, "execute": True}, project_root=project, task_id=args["task_id"],
        workdir=project, backend="remote", prepare=lambda _: prepared,
        submit=lambda *a, **k: {"status": "submitted", "details": {"submission": actual}},
    )
    assert result["input_identity"] == centered
    assert result["source_input_identity"] == original
    assert result["adsorption_centering"] == normalization


def test_prepare_passes_explicit_root_through_materialization(case, monkeypatch):
    server, args, project, _ = case
    bundle = project / "03_计算" / "daily_regression_01"
    write_minimal_vasp_input_set(bundle)
    staged = []

    def delegate(*, server, tool, arguments):
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        assert tool == "vasp_materialize_input_bundle"
        staged.append(arguments)
        return {"call_status": "ok", "result": {"status": "ok", "readback_verified": True}}

    from servers import vasp_daily

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(__import__("mcp_vasp_staging"), "_project_facade_remote_lease_block", lambda *a, **k: None)
    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", lambda a, **opts: {"status": "planned"})
    result = server.chem_compute_project_prepare(
        {**args, "local_bundle_dir": str(bundle), "execute": True}
    )
    assert result["status"] == "planned", (result.get("blockers"), result.get("details"))
    assert staged[0]["remote_root"] == args["remote_root"]
    assert result["prepare_stages"]["readback_verified"] is True


def test_submit_reuses_authorized_nodes_from_preparation_plan(case, monkeypatch):
    _server, args, project, _ = case
    captured = {}

    def planned(arguments, *, expected_plan=None):
        captured["arguments"] = arguments
        captured["expected_plan"] = expected_plan
        return {"status": "planned", "can_submit": True, "submission_performed": False}

    import mcp_project_daily_submit
    from servers import vasp_daily

    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", planned)
    monkeypatch.setattr(
        mcp_project_daily_submit,
        "validate_project_lease_scope",
        lambda *args, **kwargs: {
            "status": "authorized",
            "lease_path": "/tmp/lease.json",
            "lease_id": "lease-test",
            "remote_root": "/scratch/test",
        },
    )
    monkeypatch.setattr(mcp_project_daily_submit, "record_project_execution", lambda *args, **kwargs: {"status": "ok"})
    prepared_plan = {
        "resources": args["resources"],
        "authorized_nodes": ["n2"],
        "launcher": "mpirun",
        "module": None,
        "executable": "vasp_std",
        "target": args["target"],
        "workdir": args["remote_workdir"],
        "script_sha256": "a" * 64,
        "resource_plan_sha256": "b" * 64,
        "input_sha256": "c" * 64,
    }
    result = load_mcp_module('mcp_project_daily_submit')._project_facade_daily_submit(
        {
            **args,
            "_project_preparation_plan": prepared_plan,
            "execute": True,
            "project_lease_path": "/tmp/lease.json",
        },
        project_root=project,
        task_id=args["task_id"],
        engine="vasp",
        workdir=project / args["task_id"],
        backend="remote",
    )

    assert result["status"] == "planned", result
    assert captured["arguments"]["authorized_nodes"] == ["n2"]
    assert captured["expected_plan"] is prepared_plan


@pytest.mark.parametrize("execute", [False, True])
def test_prepare_rejects_invalid_resources_before_staging(case, monkeypatch, execute):
    server, args, project, _ = case
    bundle = bundle_at(project)
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", lambda **opts: pytest.fail("prepare ran before resource check")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", lambda **opts: pytest.fail("prepare ran before resource check")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", lambda **opts: pytest.fail("prepare ran before resource check")
    )

    result = server.invoke_mcp_tool(
        "compute", "chem_compute_project_prepare", server.build_tools("compute"),
        {
            **args, "execute": execute, "local_bundle_dir": str(bundle),
            "resources": {**args["resources"], "ntasks": 0},
        },
        execution_mode="assist",
    )["payload"]

    assert "explicit_ntasks_required" in result["blockers"], result
    assert result["prepare_stages"]["resource_plan"]["status"] == "BLOCK"
    assert not result["execution_performed"]


def test_prepare_preview_resolves_partition_and_script_before_any_write(case, monkeypatch):
    server, args, project, _ = case
    from servers import vasp_daily

    bundle = bundle_at(project)
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool",
        lambda **opts: {"call_status": "ok", "result": {"status": "ok"}}
        if opts["tool"] == "vasp_validate_input_set"
        else pytest.fail("preview ran a write tool"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool",
        lambda **opts: {"call_status": "ok", "result": {"status": "ok"}}
        if opts["tool"] == "vasp_validate_input_set"
        else pytest.fail("preview ran a write tool"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool",
        lambda **opts: {"call_status": "ok", "result": {"status": "ok"}}
        if opts["tool"] == "vasp_validate_input_set"
        else pytest.fail("preview ran a write tool"),
    )
    monkeypatch.setattr(
        vasp_daily.vasp, "collect_vasp_scheduler_snapshot",
        lambda *a: ([
            {"node": node, "cpus": 16, "eligible_partitions": ["test"]}
            for node in ("n1", "n2")
        ], [], {}),
    )

    result = server.invoke_mcp_tool(
        "compute", "chem_compute_project_prepare", server.build_tools("compute"),
        {
            **args, "local_bundle_dir": str(bundle), "launcher": "mpirun",
            "authorized_nodes": ["n2"],
        },
        execution_mode="assist",
    )
    assert result["call_status"] == "ok", result

    projected = server.mcp_success_call_result(result["payload"]).structuredContent
    plan = projected["prepare_stages"]["resource_plan"]
    assert projected["status"] == "planned"
    assert plan["selected_nodes"] == ["n2"]
    assert plan["authorized_nodes"] == ["n2"]
    assert plan["selected_partition"] == "test"
    assert plan["launcher"] == "mpirun"
    assert len(plan["script_sha256"]) == len(plan["resource_plan_sha256"]) == 64
    assert "slurm_script" not in plan
    assert not projected["execution_performed"]


@pytest.mark.parametrize("revise_workdir", [False, True])
def test_prepared_bundle_reuses_snapshot_and_blocks_changed_script_at_submit(
    case, monkeypatch, revise_workdir,
):
    server, args, project, _ = case
    from project_tasks import latest_task, save_task_event
    from servers import authorization, vasp_daily

    bundle = project / "03_计算" / "daily_regression_01"
    write_minimal_vasp_input_set(bundle)
    staged = []
    scheduler_calls = []
    lease = authorization.authorization_create_project_lease({
        **args, "resource_budget": "nodes<=1; ntasks<=1", "walltime_budget": "00:01:00",
        "ttl_seconds": 600, "engines": ["vasp"], "allowed_operations": ["prepare", "submit"],
    })
    assert lease["status"] == "ok", lease

    def delegate(*, server, tool, arguments):
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        assert tool == "vasp_materialize_input_bundle"
        staged.append(arguments)
        return {"call_status": "ok", "result": {
            "status": "ok", "readback_verified": True,
            "files": [
                {"name": item.name, "sha256": hashlib.sha256(item.read_bytes()).hexdigest(),
                 "byte_size": item.stat().st_size}
                for item in bundle.iterdir()
            ],
        }}

    snapshot = {
        "status": "ok", "snapshot_workdir": str(bundle),
        "remote": {"status": "ok", "files": [
            {"name": item.name, "sha256": hashlib.sha256(item.read_bytes()).hexdigest(),
             "size": item.stat().st_size}
            for item in bundle.iterdir()
        ]},
    }
    observed = {"node_status": {"status": "completed"}, "queue": {"status": "completed"}}
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(vasp_daily.vasp, "vasp_validate_input_set", lambda _: snapshot)
    monkeypatch.setattr(vasp_daily.vasp, "vasp_task_family_check", lambda _: {"status": "ok"})
    monkeypatch.setattr(
        vasp_daily.vasp, "build_vasp_submit_structure_preflight_gate", lambda *a, **k: {"status": "PASS"}
    )
    monkeypatch.setattr(
        vasp_daily.vasp, "vasp_active_submit_conflict", lambda *a, **k: {"status": "PASS", "execution": observed}
    )
    monkeypatch.setattr(
        vasp_daily.vasp, "collect_vasp_scheduler_snapshot",
        lambda *a: ([
            {"node": node, "cpus": 16, "eligible_partitions": ["test"]}
            for node in ("n1", "n2", "n3")
        ], [], observed),
    )

    def submit(**values):
        scheduler_calls.append(values)
        return {
            "status": "submitted", "job_id": str(12344 + len(scheduler_calls)),
            "submission_performed": True,
        }

    monkeypatch.setattr(vasp_daily, "submit_daily_script", submit)
    tools = server.build_tools("compute")

    def call(action, values):
        result = server.invoke_mcp_tool("compute", f"chem_compute_project_{action}", tools, values)
        assert result["call_status"] == "ok", result
        return result["payload"]

    request = {
        **args, "resources": {**args["resources"], "exclude_nodes": ["n3"]},
        "project_lease_path": lease["lease_path"], "execute": True,
    }
    prepare_args = {
        **request, "local_bundle_dir": str(bundle), "launcher": "mpirun",
        "authorized_nodes": ["n1", "n2"],
    }
    prepared = call("prepare", prepare_args)
    assert prepared["status"] == "planned", prepared.get("blockers")
    assert prepared["prepare_stages"]["resource_plan"]["selected_nodes"] == ["n1"]
    plan = prepared["preparation_plan"]
    repeated = call("prepare", {
        "project_root": request["project_root"], "task_id": request["task_id"],
        "engine": "vasp", "execute": True,
    })
    assert repeated["status"] == "planned", repeated.get("blockers")
    assert repeated["preparation_plan"] == plan
    assert repeated["prepare_stages"]["remote_staging"]["reused_existing_inputs"] is True
    assert len(staged) == 1

    changed = server.chem_compute_project_submit({**request, "launcher": "srun", "background_monitor": False})
    assert "prepared_script_sha256_changed" in changed["blockers"]
    assert scheduler_calls == []
    assert not latest_task(request)["submission_uncertain"]
    wider = server.chem_compute_project_submit({
        **request, "authorized_nodes": ["n1", "n3"], "launcher": "mpirun",
        "background_monitor": False,
    })
    assert "prepared_authorized_nodes_changed" in wider["blockers"]
    assert scheduler_calls == []

    if revise_workdir:
        original = plan
        poscar = bundle / "POSCAR"
        poscar.write_text(poscar.read_text().replace("0 0 0", "0 0 1"))
        poscar_row = next(row for row in snapshot["remote"]["files"] if row["name"] == "POSCAR")
        poscar_row["sha256"] = hashlib.sha256(poscar.read_bytes()).hexdigest()
        request["remote_workdir"] = args["remote_root"] + "/calculations/daily_revision_01"
        revised = server.chem_compute_project_prepare({
            **prepare_args,
            "remote_workdir": request["remote_workdir"],
            "input_revision_reason": "Correct the POSCAR before submission",
        })
        assert revised["status"] == "planned", revised.get("blockers")
        assert revised["task_card"]["input_revision"] == 2
        assert revised["task_card"]["next_action"] == "submit"
        plan = revised["preparation_plan"]
        assert plan["input_sha256"] != original["input_sha256"]
        assert staged[-1]["remote_workdir"] == request["remote_workdir"]

    accepted = call("submit", {**request, "background_monitor": False})
    assert accepted["job_id"] == "12345", accepted.get("blockers")
    assert hashlib.sha256(scheduler_calls[0]["script"].encode()).hexdigest() == plan["script_sha256"]
    save_task_event(request, action="status", result={
        "status": "failed", "scheduler_terminal_confirmed": True,
        "failure_diagnosis": {
            "schema_version": "chem.compute.vasp.failure-diagnosis.v1",
            "job_id": "12345",
            "observations": [{
                "code": "vasp_launcher_missing", "source": "stderr", "certainty": "symptom",
            }],
            "logs": [],
            "expected_log_count": 3,
            "failure_domain": "cluster_environment",
            "retry_performed": False,
            "root_cause_confirmed": False,
        },
    })

    retry = {"project_root": str(project), "task_id": "retry", "engine": "vasp", "execute": True}
    new_remote = args["remote_root"] + "/calculations/daily_retry_01"
    recovered = call("recover", {
        "project_root": str(project), "task_id": args["task_id"], "new_task_id": retry["task_id"],
        "new_remote_workdir": new_remote, "execute": True,
    })
    assert recovered["status"] == "inputs_recovered", recovered
    assert len(scheduler_calls) == 1
    assert latest_task(request)["failure_diagnosis"]["failure_domain"] == "cluster_environment"
    assert all(
        (Path(recovered["workdir"]) / item.name).read_bytes() == item.read_bytes()
        for item in bundle.iterdir()
    )
    retry_prepared = call("prepare", {
        **retry,
        "resources": {**args["resources"], "exclude_nodes": ["n1"]},
        "authorized_nodes": ["n1", "n2"],
        "project_lease_path": lease["lease_path"],
    })
    assert retry_prepared["status"] == "planned", retry_prepared.get("blockers")
    retry_plan = retry_prepared["preparation_plan"]
    assert retry_plan["authorized_nodes"] == ["n1", "n2"]
    assert retry_prepared["prepare_stages"]["resource_plan"]["selected_nodes"] == ["n2"]
    assert retry_plan["lease_id"] == plan["lease_id"]
    assert retry_plan["input_sha256"] == plan["input_sha256"]
    assert retry_plan["resource_plan_sha256"] != plan["resource_plan_sha256"]
    assert staged[-1]["local_bundle_dir"] == recovered["workdir"]
    assert staged[-1]["project_lease_path"] == lease["lease_path"]
    assert len(scheduler_calls) == 1
    resubmitted = call("submit", {**retry, "background_monitor": False})
    assert resubmitted["job_id"] == "12346", resubmitted.get("blockers")
    assert scheduler_calls[-1]["workdir"] == new_remote
    retry_script = scheduler_calls[-1]["script"]
    assert "#SBATCH --exclude=n1,n3\n" in retry_script
    assert hashlib.sha256(retry_script.encode()).hexdigest() == retry_plan["script_sha256"]
    assert latest_task(request)["job_ids"] == ["12345"]


@pytest.mark.parametrize("use_request_root", [True, False])
def test_stage_guard_uses_request_or_validated_lease_root(case, monkeypatch, use_request_root):
    _server, args, project, _ = case
    archive = project / "bundle.tgz"
    archive.write_bytes(b"fixture")
    monkeypatch.setattr(load_mcp_module('mcp_transfer_paths'), "REMOTE_PROJECT_ROOT", "")
    calls = []

    def remote(**values):
        argv = shlex.split(values["remote_command"])
        assert argv[-2] == args["remote_root"]
        calls.append(values)
        return {"status": "completed", "stdout": argv[-1] + "\n", "exit_code": 0}

    monkeypatch.setattr(load_mcp_module('mcp_transfer_ports'), "run_remote_process", remote)
    inputs = args if use_request_root else {k: v for k, v in args.items() if k != "remote_root"}
    block, receipt = load_mcp_module('mcp_transfer_ports')._prepare_authorized_stage_transfer(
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
    monkeypatch.setattr(__import__("mcp_transfer_paths"), "REMOTE_PROJECT_ROOT", args["remote_root"])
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
    import mcp_vasp_materialization as materializer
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
    monkeypatch.setattr(load_mcp_module("mcp_transfer"), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(load_mcp_module("mcp_transfer_paths"), "REMOTE_PROJECT_ROOT", "")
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
    monkeypatch.setattr(load_mcp_module("mcp_transfer_ports"), "run_remote_process", remote)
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
    _server, args, project, _ = case
    archive = project / "bundle.tgz"
    archive.write_bytes(b"fixture")
    monkeypatch.setattr(
        __import__("mcp_transfer_paths"),
        "resolve_remote_transfer_destination",
        lambda target, path, **kwargs: {
            "status": "completed",
            "path": path.replace("/scratch/test", "/scratch/other"),
        },
    )
    block, receipt = load_mcp_module('mcp_transfer_ports')._prepare_authorized_stage_transfer(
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
    monkeypatch.setattr(__import__("mcp_transfer"), "REMOTE_PROJECT_ROOT", "")
    monkeypatch.setattr(
        __import__("mcp_transfer"), "admit_remote_mutation", lambda *a, **kw: (None, {"status": "authorized"})
    )
    roots = []

    def resolve(target, path, **kwargs):
        roots.append(kwargs["remote_root"])
        return {"status": "completed", "path": path}

    monkeypatch.setattr(__import__("mcp_transfer"), "resolve_remote_transfer_destination", resolve)
    monkeypatch.setattr(
        __import__("mcp_transfer"), "_execute_remote_transfer_put", lambda receipt, **ports: {"status": "completed"}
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
    with execution_mode_scope("controlled"):
        payload = server.chem_compute_project_submit({**args, "execute": False})
    assert payload["status"] == "blocked", payload
    assert "task_authority_event_integrity" in payload["blockers"]
