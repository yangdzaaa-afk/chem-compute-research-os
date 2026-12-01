from __future__ import annotations

import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import write_completed_vasp_task
from chem_compute_core.execution_mode import execution_mode_scope
from jsonschema import Draft202012Validator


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
        "remote_workdir": "/scratch/project/calculations/Cu111_static_01",
        "task_family": "static",
        "input_file": "input.gjf",
        "resources": {"nodes": 1, "ntasks": 2, "walltime": "00:02:00", "partition": "compute"},
    }
    return server, args, evidence


@pytest.mark.parametrize(("backend", "expected"), [(None, "remote"), ("local", "local")])
def test_vasp_prepare_infers_remote_path_domain_only_when_backend_omitted(project, monkeypatch, backend, expected):
    server, args, _ = project
    args.pop("backend")
    if backend is not None:
        args["backend"] = backend
    workdir = args["remote_root"] + "/calculations/Cu111_static_01"
    args["remote_workdir"] = workdir

    def prepare(values, **kwargs):
        assert kwargs["backend"] == "remote"
        assert values["remote_workdir"] == workdir
        return {"status": "planned"}, {}, None

    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "_project_facade_vasp_prepare", prepare)
    response = server.chem_compute_project_prepare(args)
    assert response["backend"] == expected
    if backend is None:
        assert response["status"] == "planned", response
    else:
        assert response["blockers"] == ["remote_workdir_outside_project"]


def test_assist_vasp_mcp_receipt_preserves_decision_fields_and_hashes(project):
    server, _, _ = project
    identity = {"POSCAR": {"sha256": "c" * 64}}
    preflight = {
        "status": "planned", "resources": {"nodes": 1, "ntasks": 2},
        "input_identity": identity, "slurm_script": "scheduler script",
        "authorization": {"lease_id": "demo", "status": "authorized", "ticket": "internal"},
        "input_set": {"structure": {"atom_count": 64, "coordinates": [[0, 0, 0]]}},
    }
    payload = {
        "contract_version": server.PROJECT_FACADE_CONTRACT_VERSION,
        "action": "prepare", "engine": "vasp", "execution_mode": "assist",
        "input_identity": identity, "prepare_stages": {
            "submission_preflight": preflight, "remote_potcar_source": "vaspkit_default",
        },
    }
    result = server.mcp_success_call_result(payload)
    summary = result.structuredContent["prepare_stages"]
    assert result.structuredContent["input_identity"] == identity
    assert summary["remote_potcar_source"] == "vaspkit_default"
    assert summary["submission_preflight"]["resources"] == preflight["resources"]
    assert summary["submission_preflight"]["structure"] == {"atom_count": 64}
    assert summary["submission_preflight"]["authorization"] == {"lease_id": "demo", "status": "authorized"}
    assert "coordinates" not in result.content[0].text
    assert server.mcp_success_call_result(payload, full_receipt=True).structuredContent == payload

    scheduler = {"status": "running", "source_observations": [{"source": "squeue"}]}
    status_payload = {
        **payload, "action": "status", "details": {
            "scheduler_observation": scheduler, "monitor_snapshot": {"nodes": ["node-a"]},
            "progress": {"result": {"tasks": [{"workdir": "/scratch/task", "outcar_tail": "raw"}]}},
        },
    }
    status = server.mcp_success_call_result(status_payload).structuredContent
    assert status["details"]["scheduler_observation"] == scheduler
    assert status["details"]["progress"]["tasks"] == [{"workdir": "/scratch/task"}]
    assert "monitor_snapshot" not in status["details"]


@pytest.mark.parametrize("engine", ["vasp", "gaussian", "md", "ml"])
@pytest.mark.parametrize("mode", ["assist", "reproducible"])
@pytest.mark.parametrize("status", ["submitted", "already_running", "completed"])
def test_daily_submit_mcp_receipt_only_exposes_job_and_monitor(project, engine, mode, status):
    server, _, _ = project
    payload = {
        "contract_version": server.PROJECT_FACADE_CONTRACT_VERSION,
        "action": "submit", "engine": engine, "execution_mode": mode,
        "status": status, "task_id": "daily-1", "job_id": "123",
        "run_id": "test-run", "execution_allowed": True, "execute_requested": True,
        "can_promote_to_success": False,
        "submission_reused": status != "submitted",
        "details": {"submission": {"slurm_script": "scheduler script"}},
        "background_monitor": {
            "status": "registered", "monitor_id": "monitor.1", "thread_id": "internal",
        },
    }
    result = server.mcp_success_call_result(payload)
    submit_tool = server.build_tools("compute")["chem_compute_project_submit"]
    schema = server.mcp_sdk_tool("compute", submit_tool).outputSchema
    validator = Draft202012Validator(schema)
    validator.validate(result.structuredContent)
    assert result.structuredContent == json.loads(result.content[0].text) == {
        "status": status, "task_id": "daily-1", "job_id": "123",
        "background_monitor": {"status": "registered", "monitor_id": "monitor.1"},
        **({"submission_reused": True} if status == "completed" else {}),
    }
    full = server.mcp_success_call_result(payload, full_receipt=True).structuredContent
    validator.validate(full)
    assert full == payload


@pytest.mark.parametrize("status,reused", [("ok", False), ("completed", False), ("completed", True)])
def test_ml_batch_mcp_receipt_without_scheduler_job(project, status, reused):
    server, _, _ = project
    summary = {"manifest_path": "outputs/manifest.json", "manifest_sha256": "a" * 64, "task_count": 3}
    receipt = {
        "status": status,
        "task_id": "daily-ml-batch",
        "result_summary": summary,
        **({"submission_reused": True} if reused else {}),
    }
    payload = {
        **receipt,
        "contract_version": server.PROJECT_FACADE_CONTRACT_VERSION,
        "action": "submit",
        "engine": "ml",
        "execution_mode": "assist",
        "run_id": "test-run",
        "execution_allowed": True,
        "execute_requested": True,
        "execution_performed": not reused,
        "can_promote_to_success": False,
        "details": {"submission": {"metadata": "full batch receipt"}},
    }

    compact = server.mcp_success_call_result(payload).structuredContent
    full = server.mcp_success_call_result(payload, full_receipt=True).structuredContent
    assert compact == receipt
    assert {key: full[key] for key in payload} == payload
    submit_tool = server.build_tools("compute")["chem_compute_project_submit"]
    validator = Draft202012Validator(server.mcp_sdk_tool("compute", submit_tool).outputSchema)
    validator.validate(compact)
    validator.validate(full)


@pytest.mark.parametrize("monitor_status", ["failed", "skipped"])
def test_daily_submit_mcp_receipt_exposes_monitor_without_id(project, monitor_status):
    server, _, _ = project
    payload = {
        "contract_version": server.PROJECT_FACADE_CONTRACT_VERSION,
        "action": "submit", "engine": "gaussian", "execution_mode": "assist",
        "status": "submitted", "task_id": "daily-1", "job_id": "job-123",
        "background_monitor": {
            "status": monitor_status, "reason": "monitor_unavailable", "error": "internal",
            "details": {"thread_id": "internal"},
        },
    }
    receipt = server.mcp_success_call_result(payload).structuredContent
    assert receipt["background_monitor"] == {"status": monitor_status, "reason": "monitor_unavailable"}
    assert server.mcp_success_call_result(payload, full_receipt=True).structuredContent == payload


@pytest.mark.parametrize("status", ["completed", "failed", "cancelled"])
def test_submit_projection_preserves_reused_terminal_status(project, status):
    _server, args, _ = project
    root = Path(args["project_root"])
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="submit", project_root=root, task_id=args["task_id"], engine="gaussian",
        workdir=root / "task", backend="remote", execution_allowed=True,
        delegated={"result": {
            "status": status, "job_id": "job-123", "scheduler_terminal_confirmed": True,
            "submission_reused": True,
        }},
    )
    assert result["status"] == status
    assert result["job_id"] == "job-123"
    assert result["submission_reused"] is True
    assert result["submit_executed"] is False


@pytest.mark.parametrize(
    ("job_id", "accepted"),
    [("job-123", True), (123, True), (True, False), ("123;exit", False), ("123 456", False)],
)
def test_submit_projection_requires_a_single_safe_job_id(project, job_id, accepted):
    _server, args, _ = project
    root = Path(args["project_root"])
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="submit", project_root=root, task_id=args["task_id"], engine="gaussian",
        workdir=root / "task", backend="remote", execution_allowed=True,
        delegated={"result": {
            "status": "submitted", "job_id": job_id, "submission_performed": True,
        }},
    )
    if accepted:
        assert result["status"] == "submitted"
        assert result["job_id"] == str(job_id)
    else:
        assert result["status"] == "uncertain"
        assert not result.get("job_id")
        assert result["next_action"] == "reconcile"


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


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_daily_analysis_infers_local_backend_for_existing_outputs(project, engine):
    """Omitting backend must not block local output analysis on remote_workdir."""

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
            "execute": True,
            **inputs,
        },
        execution_mode="assist",
    )
    assert outcome["call_status"] == "ok", outcome
    assert outcome["payload"]["status"] == "ok", outcome
    assert "remote_workdir_required" not in outcome["payload"].get("blockers", []), outcome


@pytest.mark.parametrize("kind", ["sp", "freq", "partial"])
def test_gaussian_daily_observations_are_hash_bound_and_task_appropriate(project, kind):
    server, args, _ = project
    root = Path(args["project_root"])
    output = root / "observed.log"
    if kind == "freq":
        fixture = (
            Path(__file__).parents[2]
            / "chem_compute_gaussian/tests/fixtures/gaussian_opt_freq_thermo_realistic.txt"
        )
        text = fixture.read_text()
    else:
        text = (
            f"#p HF/STO-3G {'SP' if kind == 'sp' else 'Freq'}\n-----\n"
            "Charge = 0 Multiplicity = 1\nSCF Done: E(RHF) = -1.117 A.U.\n"
            + (
                "Zero-point correction= 0.012\nError termination\n"
                if kind == "partial"
                else "Normal termination of Gaussian 16\n"
            )
        )
    output.write_text(text)
    outcome = server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_analyze",
        server.build_tools("compute"),
        {
            "project_root": str(root),
            "task_id": "observed",
            "engine": "gaussian",
            "backend": "local",
            "execute": True,
            "log_path": str(output),
        },
        execution_mode="assist",
    )
    payload = outcome["payload"]
    assert payload["status"] == "ok", outcome
    analysis = payload["analysis_result"]
    assert payload["output_identity"]["observed.log"]["sha256"]
    assert "gaussian_route_metadata_missing" not in payload["scientific_warnings"]
    assert "gaussian_thermochemistry_unavailable" not in payload["scientific_warnings"]
    if kind == "freq":
        assert analysis["route_metadata"]["method"] == "B3LYP"
        assert analysis["thermochemistry"]["sum_electronic_thermal_gibbs_hartree"] == -76.396544
    elif kind == "partial":
        assert "gaussian_error_termination" in payload["scientific_warnings"]
        assert "gaussian_thermochemistry_incomplete" in payload["scientific_warnings"]
    assert payload["analysis_feedback"]["publication_ready"] is False


@pytest.mark.parametrize(
    "engine,action",
    [("vasp", "submit_canonical_vasp_task"), ("gaussian", "submit_canonical_slurm")],
)
def test_daily_submit_reuses_project_lease_and_records_execution(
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
        checked = authorization.validate_project_lease_scope(
            values,
            target=values["target"],
            engine=engine,
            operation="submit",
            remote_paths=[values["workdir"]],
            resources=values["resources"],
        )
        assert checked["status"] == "authorized", checked
        assert values["project_lease_path"] == lease["lease_path"]
        assert "authorization_ticket_path" not in values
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
    result = server.chem_compute_project_submit(
        {**args, "execute": True, "background_monitor": False}
    )
    assert result["status"] == "submitted", result
    assert result["job_id"] == "123"
    assert result["execution_performed"] is True
    assert result["mutating_side_effects_executed"] is True
    assert result["source_mode"] == "real.remote"
    stage = server.stage_response_projection(result)
    assert stage["scheduler_accepted"] is True
    assert "unknown_source_mode" not in stage["blockers"]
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


def test_vasp_daily_submit_keeps_unlimited_walltime_when_nested_resources_are_partial(
    project, monkeypatch
):
    server, args, _ = project
    from servers import authorization, vasp_daily

    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "UNLIMITED",
            "ttl_seconds": 600,
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
        }
    )
    captured = []

    def submit(values):
        captured.append(values)
        return {
            "status": "submitted",
            "job_id": "123",
            "can_submit": True,
            "submission_attempted": True,
            "submission_performed": True,
        }

    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", submit)
    result = server.chem_compute_project_submit(
        {
            **args,
            "resources": {
                **args["resources"],
                "walltime": "UNLIMITED",
            },
            "submit_arguments": {
                "resources": {
                    "nodes": 1,
                    "ntasks": 2,
                    "partition": "compute",
                }
            },
            "project_lease_path": lease["lease_path"],
            "execute": True,
            "background_monitor": False,
        }
    )

    assert result["status"] == "submitted", result
    assert captured[0]["resources"]["walltime"] == "UNLIMITED"


@pytest.mark.parametrize("parent_change", ["revoke", "delete", "narrow"])
def test_derived_ticket_rechecks_parent_for_low_level_calls(project, parent_change, monkeypatch):
    _, args, _ = project
    from servers import authorization

    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", args["project_root"])

    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
            "ttl_seconds": 600,
            "engines": ["vasp"],
            "allowed_operations": ["submit"],
        }
    )
    ticket = authorization.issue_project_operation_ticket(
        {**args, "project_lease_path": lease["lease_path"]},
        action="submit",
        engine="vasp",
        operation="submit",
        target=args["target"],
        remote_paths=[args["remote_workdir"]],
        command_candidates=["sbatch"],
    )
    query = {
        "ticket_path": ticket["ticket_path"],
        "command_candidates": ["sbatch"],
        "target": args["target"],
    }
    checked = authorization.validate_authorization_ticket_scope(**query)
    assert checked["status"] == "authorized", checked
    path = Path(lease["lease_path"])
    if parent_change == "delete":
        path.unlink()
    elif parent_change == "revoke":
        authorization.authorization_revoke_project_lease(
            {**args, "lease_path": str(path), "reason": "test revocation"}
        )
    else:
        path.write_text(path.read_text().replace("ntasks<=2", "ntasks<=1"))
    assert authorization.validate_authorization_ticket_scope(**query)["status"] == "denied"


def test_daily_claim_output_cannot_replace_existing_file(project, monkeypatch):
    server, args, _ = project
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", args["project_root"])
    path = Path(args["project_root"]) / "claim.json"
    path.write_text("original")
    result = server.invoke_mcp_tool(
        "knowledge-claim",
        "knowledge_claim_create_claim_candidate",
        server.build_tools("knowledge-claim"),
        {
            "output_path": str(path),
            "claim": "candidate",
            "evidence_ids": ["e1"],
            "boundary": "exploratory",
        },
        execution_mode="assist",
    )
    assert path.read_text() == "original"
    assert result["payload"] is not None, result
    assert result["payload"]["status"] == "BLOCK"


def test_download_collision_stops_before_remote_probe(project, monkeypatch):
    server, args, _ = project
    root = Path(args["project_root"])
    destination = root / "saved.out"
    destination.write_text("original")
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda *a, **k: pytest.fail("remote probe before collision check"),
    )
    result = server.remote_transfer_get(
        {
            "target": "test-cluster",
            "remote_path": load_mcp_module('chem_mcp_shared').REMOTE_PROJECT_ROOT + "/task/OUTCAR",
            "local_path": str(destination),
            "allowed_local_root": str(root),
        }
    )
    assert result["blockers"] == ["local_destination_exists"]
    assert destination.read_text() == "original"


@pytest.mark.parametrize("collision", [False, True])
def test_download_publishes_exclusively_after_transfer(project, monkeypatch, collision):
    server, args, _ = project
    root = Path(args["project_root"])
    destination = root / "downloaded.out"
    remote = load_mcp_module('chem_mcp_shared').REMOTE_PROJECT_ROOT + "/task/OUTCAR"
    monkeypatch.setattr(
        __import__("mcp_transfer"),
        "resolve_remote_transfer_source",
        lambda *a, **k: {"status": "completed", "path": remote},
    )

    def transfer(**values):
        Path(values["expected_outputs"][0]).write_text("downloaded content")
        if collision:
            destination.write_text("created during transfer")
        return {"status": "completed"}

    monkeypatch.setattr(__import__("mcp_transfer_ports"), "run_process", transfer)
    result = server.remote_transfer_get(
        {
            "target": "test-cluster",
            "remote_path": remote,
            "local_path": str(destination),
            "allowed_local_root": str(root),
        }
    )
    assert result["status"] == ("BLOCK" if collision else "completed")
    assert destination.read_text() == (
        "created during transfer" if collision else "downloaded content"
    )


def test_controlled_md_submission_without_lease_never_calls_engine(project, monkeypatch):
    server, args, _ = project
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'), "_project_facade_engine_call", lambda **k: pytest.fail("MD without lease")
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'), "_project_facade_engine_call", lambda **k: pytest.fail("MD without lease")
    )
    result = server.chem_compute_project_submit(
        {
            **args,
            "engine": "md",
            "execute": True,
            "tpr_path": "md.tpr",
            "execution_mode": "controlled",
        }
    )
    assert result["status"] == "blocked"


def test_scoped_controlled_md_submission_cannot_be_downgraded(project, monkeypatch):
    server, args, _ = project
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "_project_facade_engine_call",
        lambda **_: pytest.fail("controlled MD without lease"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_submission'),
        "_project_facade_engine_call",
        lambda **_: pytest.fail("controlled MD without lease"),
    )
    with execution_mode_scope("controlled"):
        result = server.chem_compute_project_submit(
            {
                **args,
                "engine": "md",
                "execute": True,
                "tpr_path": "md.tpr",
                "execution_mode": "assist",
            }
        )
    assert result["status"] == "blocked"


def test_controlled_md_submission_reuses_project_lease(project, monkeypatch):
    server, args, _ = project
    from servers import authorization

    args = {
        **args,
        "engine": "md",
        "execute": True,
        "tpr_path": "md.tpr",
        "execution_mode": "controlled",
    }
    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "ttl_seconds": 600,
            "engines": ["md"],
            "resource_budget": "nodes<=1; ntasks<=2",
            "walltime_budget": "00:02:00",
        }
    )

    def submit(**values):
        query = values["arguments"]
        checked = authorization.validate_project_lease_scope(
            query,
            target=query["target"],
            engine="md",
            operation="submit",
            remote_paths=[query["remote_workdir"]],
            resources=query.get("resources"),
        )
        assert checked["status"] == "authorized", checked
        assert query["project_lease_path"] == lease["lease_path"]
        assert "authorization_ticket_path" not in query
        return {"status": "submitted", "job_id": "123"}

    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "_project_facade_engine_call", submit)
    monkeypatch.setattr(load_mcp_module('mcp_project_submission'), "_project_facade_engine_call", submit)
    result = server.chem_compute_project_submit(
        {
            **args,
            "project_lease_path": lease["lease_path"],
            "background_monitor": False,
        }
    )
    assert result["status"] == "submitted", result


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
    assert result["status"] == "uncertain"
    assert result["next_action"] == "reconcile"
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
    "engine,names",
    [
        ("vasp", ["OUTCAR", "OSZICAR"]),
        ("gaussian", ["input.log"]),
        ("gaussian", ["checkpoint.chk"]),
        ("gaussian", ["checkpoint.fchk"]),
    ],
)
def test_daily_collection_reuses_read_only_transfers_without_tickets(
    project, monkeypatch, engine, names
):
    server, args, _ = project
    calls = []

    def collect(**values):
        calls.append(values)
        import hashlib

        artifacts = []
        for name in names:
            path = values["local_dir"] / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("collected:" + name)
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            # Mirror the real read-only collector, which always reports the
            # remote checksum and byte size it verified.
            artifacts.append(
                {
                    "name": name,
                    "path": str(path),
                    "local_sha256": digest,
                    "remote_sha256": digest,
                    "size": path.stat().st_size,
                }
            )
        return {
            "status": "ok",
            "result": {
                "status": "collected",
                "collection_performed": True,
                "artifacts": artifacts,
            },
        }

    import mcp_project_collection

    monkeypatch.setattr(mcp_project_collection, "_project_facade_collect_vasp_read_only_outputs", collect)
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *a, **k: pytest.fail("read-only transfer ticket"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *a, **k: pytest.fail("read-only transfer ticket"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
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

    assert set(result["output_identity"]) == set(names)


@pytest.mark.parametrize(
    "engine,names",
    [
        ("vasp", []),
        ("vasp", ["../other/OUTCAR"]),
        ("vasp", ["POTCAR"]),
        ("gaussian", ["input.gjf"]),
    ],
)
def test_daily_collection_rejects_missing_unsafe_or_unsupported_files(
    project, monkeypatch, engine, names
):
    server, args, _ = project
    monkeypatch.setattr(
        load_mcp_module('mcp_project_collection'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **k: pytest.fail("unsafe read"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "_project_facade_collect_vasp_read_only_outputs",
        lambda **k: pytest.fail("unsafe read"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vaspkit_analysis'),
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
        load_mcp_module('mcp_project_observation'),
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
    assert result["status"] == "uncertain"
    assert result["next_action"] == "reconcile"
    assert result["execution_performed"] is True
    assert "不要重复提交" in result["next_step"]
    assert result["details"]["submission"]["retry_permitted"] is False
    records = [
        json.loads(line)
        for path in evidence.rglob("*.jsonl")
        for line in path.read_text().splitlines()
    ]
    assert {row["status"] for row in records} == {"started", "uncertain"}
