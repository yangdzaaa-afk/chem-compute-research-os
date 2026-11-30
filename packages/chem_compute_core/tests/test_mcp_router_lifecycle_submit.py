from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

import pytest
from _mcp_router_cases import create_router_project_lease, write_router_authorization_ticket
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result
from _mcp_test_helpers import write_adsorption_vasp_input_set


def test_compute_router_real_run_preflight_and_submit_facades_preserve_boundaries(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    preflight_plan = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(vasp_workdir),
            "task_family": "static",
            "execute": False,
        }
    )
    assert preflight_plan["status"] == "planned"
    assert preflight_plan["target_tool"]["server"] == "vasp"
    assert preflight_plan["target_tool"]["tool"] == "preflight_vasp_submission_strategy"
    assert preflight_plan["submit_target_tool"]["tool"] == "submit_canonical_vasp_task"
    assert preflight_plan["side_effects_executed"] is False
    assert preflight_plan["can_promote_to_success"] is False

    preflight = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(vasp_workdir),
            "campaign_root": str(vasp_workdir.parent),
            "logical_task_id": "vasp_static",
            "task_family": "static",
            "authorized_nodes": ["cn7"],
            "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
            "execute": True,
        }
    )
    assert preflight["status"] == "ok"
    assert preflight["target_result_status"] == "ok"
    assert preflight["preflight_is_submit_authorization"] is False
    assert preflight["mutating_side_effects_executed"] is False

    submission_ref = {
        "ref_id": "sha256:" + "a" * 64,
        "ref_type": "vasp_submission_request",
    }
    submit_plan = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-plan-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": submission_ref,
            "execute": False,
        }
    )
    assert submit_plan["status"] == "planned"
    assert submit_plan["target_tool"]["server"] == "vasp"
    assert submit_plan["target_tool"]["tool"] == "submit_canonical_vasp_task"
    assert submit_plan["submit_execution_required"] is True
    assert submit_plan["authorization_required"] is True
    assert submit_plan["side_effects_executed"] is False

    submit_without_service = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-execute-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": submission_ref,
            "execute": True,
        }
    )
    assert submit_without_service["status"] == "BLOCK"
    assert submit_without_service["target_result_status"] == "BLOCK"
    assert submit_without_service["result"]["blockers"] == [
        "vasp_submission_configuration_identity_unavailable"
    ]
    assert submit_without_service["side_effects_executed"] is False
    assert submit_without_service["scheduler_submit_executed"] is False
    assert submit_without_service["can_promote_to_success"] is False

    gaussian_plan = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "manifest_path": str(tmp_path / "gaussian_manifest.json"),
            "execute": False,
        }
    )
    assert gaussian_plan["status"] == "planned"
    assert gaussian_plan["target_tool"]["server"] == "gaussian"
    assert gaussian_plan["target_tool"]["tool"] == "gaussian_submit_ready_task"
    assert gaussian_plan["target_tool"]["arguments"]["dry_run"] is True

    gaussian_workdir = tmp_path / "gaussian_task"
    gaussian_workdir.mkdir()
    gaussian_submit_without_auth = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "backend": "local",
            "workdir": str(gaussian_workdir),
            "execute": True,
        }
    )
    assert gaussian_submit_without_auth["status"] == "BLOCK"
    assert gaussian_submit_without_auth["target_tool"]["server"] == "remote-cluster"
    assert (
        gaussian_submit_without_auth["target_tool"]["tool"]
        == "remote_submit_canonical_gaussian_task"
    )
    assert gaussian_submit_without_auth["side_effects_executed"] is False
    assert gaussian_submit_without_auth["scheduler_submit_executed"] is False
    assert gaussian_submit_without_auth["can_promote_to_success"] is False

    gaussian_submit_missing_ticket_path = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "backend": "local",
            "workdir": str(gaussian_workdir),
            "authorization_ticket_path": str(tmp_path / "missing-gaussian-submit-auth.yaml"),
            "execute": True,
        }
    )
    assert gaussian_submit_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in gaussian_submit_missing_ticket_path["blockers"]
    assert gaussian_submit_missing_ticket_path["side_effects_executed"] is False
    assert gaussian_submit_missing_ticket_path["mutating_side_effects_executed"] is False
    assert gaussian_submit_missing_ticket_path["scheduler_submit_executed"] is False
    assert gaussian_submit_missing_ticket_path["can_promote_to_success"] is False


def test_compute_router_lifecycle_nested_context_cannot_override_top_level_context(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    workdir = tmp_path / "authoritative-workdir"
    wrong_workdir = tmp_path / "nested-workdir"

    preflight = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(workdir),
            "backend": "local",
            "target": "authoritative-target",
            "task_family": "static",
            "logical_task_id": "authoritative-logical-task",
            "campaign_root": "/authoritative/campaign",
            "preflight_arguments": {
                "workdir": str(wrong_workdir),
                "backend": "remote",
                "target": "nested-target",
                "task_family": "nested-family",
                "logical_task_id": "nested-logical-task",
                "campaign_root": "/nested/campaign",
                "resources": {"nodes": 1},
            },
            "execute": False,
        }
    )

    assert preflight["status"] == "planned"
    preflight_arguments = preflight["target_tool"]["arguments"]
    assert preflight_arguments["workdir"] == str(workdir)
    assert preflight_arguments["backend"] == "local"
    assert preflight_arguments["target"] == "authoritative-target"
    assert preflight_arguments["task_family"] == "static"
    assert preflight_arguments["logical_task_id"] == "authoritative-logical-task"
    assert preflight_arguments["campaign_root"] == "/authoritative/campaign"
    assert preflight_arguments["resources"] == {"nodes": 1}

    submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "workdir": str(workdir),
            "backend": "local",
            "target": "authoritative-target",
            "task_family": "default",
            "logical_task_id": "authoritative-logical-task",
            "input_file": "authoritative.gjf",
            "submit_arguments": {
                "workdir": str(wrong_workdir),
                "backend": "remote",
                "target": "nested-target",
                "task_family": "nested-family",
                "logical_task_id": "nested-logical-task",
                "input_file": "nested.gjf",
                "resources": {"nodes": 2},
            },
            "execute": False,
        }
    )

    assert submit["status"] == "planned"
    submit_arguments = submit["target_tool"]["arguments"]
    assert submit_arguments["workdir"] == str(workdir)
    assert submit_arguments["backend"] == "local"
    assert submit_arguments["target"] == "authoritative-target"
    assert submit_arguments["task_family"] == "default"
    assert submit_arguments["logical_task_id"] == "authoritative-logical-task"
    assert submit_arguments["input_file"] == "authoritative.gjf"
    assert submit_arguments["resources"] == {"nodes": 2}


def test_compute_router_vasp_submit_exposes_and_delegates_locator_ref_only(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    submit_spec = next(
        spec
        for spec in mcp_server.compute_router_tools()
        if spec.name == "chem_compute_real_run_submit"
    )
    expected_fields = {"request_id", "submission_locator", "submission_ref"}
    assert expected_fields.issubset(submit_spec.input_schema["properties"])

    delegated: list[dict[str, object]] = []

    def fake_submit(arguments):
        delegated.append(arguments)
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "evidence_recorded",
                "submission_attempted": True,
                "submission_performed": True,
                "resubmission_permitted": False,
                "can_promote_to_success": False,
                "can_release_claim": False,
            },
        )

    monkeypatch.setattr(load_mcp_module('mcp_engine_recommendation'), "chem_compute_call_tool", fake_submit)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "chem_compute_call_tool", fake_submit)
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fake_submit)
    monkeypatch.setattr(load_mcp_module('mcp_router_catalog'), "chem_compute_call_tool", fake_submit)
    submission_ref = {
        "ref_id": "sha256:" + "a" * 64,
        "ref_type": "vasp_submission_request",
    }
    result = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-request-router-193",
            "submission_locator": "C:/sealed/vasp/request-193",
            "submission_ref": submission_ref,
            "workdir": "C:/legacy-mutable-inputs",
            "authorization_ticket_path": "C:/legacy-ticket.yaml",
            "execute": True,
        }
    )

    assert len(delegated) == 1
    assert delegated[0]["server"] == "vasp"
    assert delegated[0]["tool"] == "submit_canonical_vasp_task"
    assert delegated[0]["arguments"] == {
        "request_id": "submit-request-router-193",
        "submission_locator": "C:/sealed/vasp/request-193",
        "submission_ref": submission_ref,
    }
    assert result["status"] == "submitted"
    assert result["scheduler_submit_executed"] is True
    assert result["side_effects_executed"] is True
    assert result["can_promote_to_success"] is False


def test_compute_router_real_run_submit_registers_exact_job_and_task_record(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    task_record = project_root / "task-record.json"
    monitor_calls: list[tuple[dict[str, object], dict[str, object]]] = []

    def fake_submit(arguments):
        return router_stub_result(
            mcp_server,
            arguments,
            {
                "status": "evidence_recorded",
                "submission_attempted": True,
                "submission_performed": True,
                "job_id": "7312",
                "job_ids": ["7312"],
                "task_record_path": str(task_record),
                "resubmission_permitted": False,
            },
        )

    def fake_register(arguments, result):
        monitor_calls.append((dict(arguments), dict(result)))
        return {"status": "registered", "monitor_id": "monitor.real-submit"}

    import project_background

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fake_submit)
    monkeypatch.setattr(project_background, "register_submission_monitor", fake_register)
    result = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "submit-request-router-monitor",
            "submission_locator": str(project_root),
            "submission_ref": {
                "ref_id": "sha256:" + "b" * 64,
                "ref_type": "vasp_submission_request",
            },
            "project_root": str(project_root),
            "target": "yzw-cluster",
            "background_monitor": True,
            "execute": True,
        }
    )

    assert result["status"] == "submitted"
    assert result["background_monitor"]["monitor_id"] == "monitor.real-submit"
    assert len(monitor_calls) == 1
    monitor_arguments, monitor_result = monitor_calls[0]
    assert monitor_arguments["target"] == "yzw-cluster"
    assert monitor_arguments["job_ids"] == ["7312"]
    assert monitor_arguments["task_record_ref"] == str(task_record)
    assert monitor_result["job_ids"] == ["7312"]
    assert monitor_result["task_record_ref"] == str(task_record)


def test_compute_router_real_run_preflight_and_submit_block_failed_target_results(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    original_call_tool = mcp_server.chem_compute_call_tool
    ticket_path = tmp_path / "vasp-submit-auth.yaml"
    workdir_scope = vasp_workdir.as_posix()
    ticket_path.write_text(
        "\n".join(
            [
                "authorization_id: auth.router-failed-submit",
                "purpose: fixture-only router submit failure projection",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00 authorized nodes cn7",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                "- vasp_submit",
                "- vasp_preflight_read",
                "- remote_scheduler:sbatch",
                "- sbatch",
                "expected_artifacts:",
                "- OUTCAR",
                "- OSZICAR",
                f"stop_condition: stop if path outside {workdir_scope}",
                "created_at: '2026-07-20T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )

    def fail_preflight_and_submit(arguments):
        tool = arguments.get("tool")
        if tool in {"preflight_vasp_submission_strategy", "submit_canonical_vasp_task"}:
            return router_stub_result(
                mcp_server,
                arguments,
                {
                    "status": "ERROR",
                    "blockers": [f"{tool}_failed"],
                    "publication_ready": False,
                    "can_promote_to_success": False,
                },
            )
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fail_preflight_and_submit)

    preflight_arguments = {
        "engine": "vasp",
        "workdir": str(vasp_workdir),
        "campaign_root": str(vasp_workdir.parent),
        "logical_task_id": "vasp_static",
        "task_family": "static",
        "authorized_nodes": ["cn7"],
        "fixture_sinfo_stdout": "cn7|idle|52|0/0/52/52|\n",
        "authorization_ticket_path": str(ticket_path),
        "execute": True,
    }
    preflight = mcp_server.chem_compute_real_run_preflight(preflight_arguments)
    assert preflight["status"] == "BLOCK"
    assert preflight["target_result_status"] == "ERROR"
    assert preflight["side_effects_executed"] is False
    assert preflight["mutating_side_effects_executed"] is False
    assert preflight["preflight_is_submit_authorization"] is False
    assert preflight["can_promote_to_success"] is False

    submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "failed-submit-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": {
                "ref_id": "sha256:" + "b" * 64,
                "ref_type": "vasp_submission_request",
            },
            "execute": True,
        }
    )
    assert submit["status"] == "BLOCK"
    assert "target_result_status" in submit, json.dumps(submit, sort_keys=True)
    assert submit["target_result_status"] == "ERROR"
    assert submit["side_effects_executed"] is False
    assert submit["scheduler_submit_executed"] is False
    assert submit["can_promote_to_success"] is False


def test_compute_router_real_run_preflight_without_ticket_delegates_read_only_probe(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def track_preflight_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        assert arguments.get("tool") == "preflight_vasp_submission_strategy"
        return router_stub_result(
            mcp_server,
            arguments,
            {"status": "ok", "can_submit": False, "blocking_reasons": ["fixture"]},
        )

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", track_preflight_delegation)

    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    preflight = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "vasp",
            "workdir": str(vasp_workdir),
            "campaign_root": str(vasp_workdir.parent),
            "logical_task_id": "vasp_static",
            "task_family": "static",
            "authorized_nodes": ["cn7"],
            "execute": True,
        }
    )

    assert preflight["status"] == "ok"
    assert preflight["target_result_status"] == "ok"
    assert preflight["side_effects_executed"] is False
    assert preflight["mutating_side_effects_executed"] is False
    assert preflight["can_promote_to_success"] is False
    assert delegated_tools == ["preflight_vasp_submission_strategy"]


def test_compute_router_real_run_gaussian_preflight_requires_authorized_remote_environment(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    probe_is_complete = {"value": True}
    successful_probe = {
        "status": "ok",
        "probe_status": "probe_ok",
        "module_load_status": "loaded",
        "utilities": ["g16", "formchk", "cubegen", "chkchk", "newzmat"],
        "available_utilities": {
            name: f"/opt/gaussian/bin/{name}"
            for name in ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
        },
        "missing_utilities": [],
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }

    def fake_gaussian_preflight(arguments):
        tool = arguments.get("tool")
        delegated_tools.append(tool)
        if tool == "gaussian_submit_ready_task":
            return router_stub_result(
                mcp_server,
                arguments,
                {"status": "ok", "publication_ready": False},
            )
        if tool in {"remote_gaussian_module_probe", "remote_gaussian_scratch_check"}:
            result = {"status": "ok", "execution": {"status": "completed"}}
            if tool == "remote_gaussian_module_probe":
                result.update(successful_probe)
                if not probe_is_complete["value"]:
                    result.pop("probe_status")
            return router_stub_result(
                mcp_server,
                arguments,
                result,
            )
        raise AssertionError(f"unexpected delegated tool: {tool}")

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fake_gaussian_preflight)

    without_ticket = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "backend": "remote",
            "manifest_path": "gaussian-manifest.json",
            "execute": True,
        }
    )

    assert without_ticket["status"] == "ok"
    assert without_ticket["remote_environment_status"] == "PASS"
    assert without_ticket["remote_preflight_read_executed"] is True
    assert without_ticket["side_effects_executed"] is False
    assert delegated_tools == [
        "gaussian_submit_ready_task",
        "remote_gaussian_module_probe",
        "remote_gaussian_scratch_check",
    ]

    ticket_path = tmp_path / "gaussian-preflight-auth.yaml"
    ticket_root = tmp_path.resolve()
    ticket_policy_id = (
        "authorization-ticket-root.v1:"
        + hashlib.sha256(os.path.normcase(str(ticket_root)).encode("utf-8")).hexdigest()[:16]
    )
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(ticket_root.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    ticket_path.write_text(
        "\n".join(
            [
                "authorization_id: auth.gaussian-preflight",
                f"ticket_root: {ticket_root}",
                f"ticket_root_policy_id: {ticket_policy_id}",
                "purpose: fixture-only Gaussian preflight",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=1 max_walltime=00:10:00",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                "- gaussian_preflight_read",
                "expected_artifacts: []",
                "stop_condition: stop if path outside /scratch/yangz/gaussian",
                "created_at: '2026-07-20T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    with_ticket = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "backend": "remote",
            "manifest_path": "gaussian-manifest.json",
            "target": "yzw-cluster",
            "scratch_path": "/scratch/yangz/gaussian",
            "authorization_ticket_path": str(ticket_path),
            "execute": True,
        }
    )

    assert with_ticket["status"] == "ok"
    assert delegated_tools == [
        "gaussian_submit_ready_task",
        "remote_gaussian_module_probe",
        "remote_gaussian_scratch_check",
        "gaussian_submit_ready_task",
        "remote_gaussian_module_probe",
        "remote_gaussian_scratch_check",
    ]
    assert with_ticket["remote_environment_status"] == "PASS"
    assert with_ticket["remote_preflight_read_executed"] is True
    assert with_ticket["side_effects_executed"] is False
    assert with_ticket["mutating_side_effects_executed"] is False
    assert with_ticket["preflight_is_submit_authorization"] is False
    assert with_ticket["can_promote_to_success"] is False

    probe_is_complete["value"] = False
    incomplete_probe = mcp_server.chem_compute_real_run_preflight(
        {
            "engine": "gaussian",
            "backend": "remote",
            "manifest_path": "gaussian-manifest.json",
            "execute": True,
        }
    )
    assert incomplete_probe["status"] == "BLOCK"
    assert incomplete_probe["remote_environment_status"] == "BLOCK"
    assert "gaussian_module_probe_failed" in incomplete_probe["remote_environment_blockers"]
    assert incomplete_probe["scientific_gate_status"] == "unknown"
    assert incomplete_probe["publication_ready"] is False
    assert incomplete_probe["can_promote_to_success"] is False
    assert incomplete_probe["can_promote_to_claim_evidence"] is False


def test_compute_router_vasp_submit_delegates_to_service_without_outer_ticket(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def track_submit_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", track_submit_delegation)

    vasp_workdir = tmp_path / "vasp_static"
    write_adsorption_vasp_input_set(vasp_workdir)
    (vasp_workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")

    vasp_submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "vasp",
            "request_id": "unconfigured-submit-router-193",
            "submission_locator": str(vasp_workdir),
            "submission_ref": {
                "ref_id": "sha256:" + "c" * 64,
                "ref_type": "vasp_submission_request",
            },
            "execute": True,
        }
    )

    gaussian_submit = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "backend": "local",
            "workdir": str(tmp_path / "gaussian_task"),
            "execute": True,
        }
    )

    assert vasp_submit["status"] == "BLOCK"
    assert vasp_submit["result"]["blockers"] == [
        "vasp_submission_configuration_identity_unavailable"
    ], vasp_submit["result"]
    assert vasp_submit["side_effects_executed"] is False
    assert vasp_submit["scheduler_submit_executed"] is False

    assert gaussian_submit["status"] == "BLOCK"
    assert "authorization_ticket_required" in gaussian_submit["blockers"]
    assert gaussian_submit["side_effects_executed"] is False
    assert gaussian_submit["mutating_side_effects_executed"] is False
    assert gaussian_submit["scheduler_submit_executed"] is False
    assert gaussian_submit["can_promote_to_success"] is False
    assert delegated_tools == ["submit_canonical_vasp_task"]


def test_compute_router_gaussian_submit_derives_internal_ticket_from_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    lease = create_router_project_lease(project_root, remote_root="/scratch/project")
    ticket_root = Path(str(lease["ticket_root"]))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path(str(lease["ticket_root"])).parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    delegated_arguments = []
    delegated_authorizations = []

    def fake_submit(arguments):
        delegated_arguments.append(arguments)
        delegated_authorizations.append(
            mcp_server.validate_gaussian_authorization(
                arguments["arguments"], action="submit_canonical_slurm"
            )
        )
        return router_stub_result(mcp_server, arguments, {"status": "submitted"})

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fake_submit)

    payload = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "project_root": str(project_root),
            "project_lease_path": str(lease["lease_path"]),
            "target": "yzw-cluster",
            "execute": True,
            "submit_arguments": {"workdir": "/scratch/project/gaussian-task"},
        }
    )

    assert payload["status"] == "REVIEW", (
        payload.get("blockers"),
        payload.get("authorization"),
        payload.get("internal_authorization"),
    )
    assert payload["project_authorization"]["status"] == "authorized"
    assert payload["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated_arguments[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated_arguments[0]["arguments"]
    assert delegated_authorizations[0]["status"] == "authorized"
    assert delegated_authorizations[0]["lease_path"] == str(lease["lease_path"])
    assert delegated_authorizations[0]["remote_paths"] == ["/scratch/project/gaussian-task"]


@pytest.mark.parametrize(
    ("allowed_command", "remote_scope"),
    [
        ("not_a_gaussian_submit", "/scratch/project"),
        ("submit_canonical_slurm", "/scratch/another-project"),
    ],
)
def test_compute_router_gaussian_submit_rejects_existing_ticket_outside_scope(
    monkeypatch,
    tmp_path: Path,
    allowed_command: str,
    remote_scope: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    ticket_path = tmp_path / "existing-ticket.yaml"
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    write_router_authorization_ticket(
        ticket_path,
        authorization_id="existing.gaussian.ticket",
        allowed_command=allowed_command,
        remote_scope=remote_scope,
    )
    delegated_arguments = []

    def delegate_without_side_effects(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "blocked", "blockers": ["fixture_boundary"]},
        )

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_submit'), "lifecycle_delegate_tool", delegate_without_side_effects)

    result = mcp_server.chem_compute_real_run_submit(
        {
            "engine": "gaussian",
            "target": "yzw-cluster",
            "execute": True,
            "authorization_ticket_path": str(ticket_path),
            "submit_arguments": {"workdir": "/scratch/project/gaussian-task"},
        }
    )

    assert result["status"] == "BLOCK"
    assert delegated_arguments == []
    assert result["scheduler_submit_executed"] is False


def test_compute_router_gaussian_collect_validates_project_lease(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    remote_root = "/home/gengzi/yzw/scratch/project"
    remote_workdir = remote_root + "/gaussian-task"
    lease = create_router_project_lease(project_root, remote_root=remote_root)
    ticket_root = Path(str(lease["ticket_root"]))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path(str(lease["ticket_root"])).parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(ticket_root))
    validated = []
    delegated_arguments = []
    lower_authorizations = []
    original_validate = mcp_server.validate_remote_authorization

    def validate(arguments, *, action):
        result = original_validate(arguments, action=action)
        validated.append((arguments, action, result))
        return result

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        target_arguments = kwargs["arguments"]
        artifact_names = target_arguments.get("artifact_names") or list(
            mcp_server.GAUSSIAN_COLLECT_DEFAULT_ARTIFACTS
        )
        timeout_seconds = int(target_arguments.get("timeout_seconds") or 600)
        resources = dict(target_arguments.get("resources") or {})
        target = mcp_server.normalize_remote_target(target_arguments.get("target"))
        command_candidate = mcp_server.canonical_remote_mutation_command(
            "remote_collect_gaussian_outputs",
            backend="remote",
            target=target,
            remote_workdir=target_arguments["remote_workdir"],
            local_dir=str(Path(target_arguments["local_dir"]).resolve()),
            artifact_names=artifact_names,
            recursive=bool(target_arguments.get("recursive")),
            timeout_seconds=timeout_seconds,
            resources=resources,
            expected_artifacts=artifact_names,
        )
        _block, authorization = mcp_server.admit_remote_mutation(
            target_arguments,
            action="remote_collect_gaussian_outputs",
            command_candidate=command_candidate,
            target=target,
            remote_paths=[str(target_arguments["remote_workdir"])],
            timeout_seconds=timeout_seconds,
            side_effect_level="P4_remote_file_write",
            expected_artifacts=artifact_names,
        )
        lower_authorizations.append(authorization)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "blocked", "blockers": ["fixture_boundary"]},
        )

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "validate_remote_authorization", validate)
    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", collect_target)

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "project_root": str(project_root),
            "project_lease_path": str(lease["lease_path"]),
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "local_dir": str(tmp_path / "collected"),
            "recursive": True,
            "timeout_seconds": 300,
            "resources": {"nodes": 1, "ntasks": 1},
            "execute": True,
        }
    )

    assert "project_authorization" in result, (
        result.get("blockers"),
        result.get("authorization"),
        result.get("project_authorization"),
    )
    assert result["project_authorization"]["status"] == "authorized"
    assert result["project_authorization"]["lease_path"] == str(lease["lease_path"])
    assert delegated_arguments[0]["arguments"]["project_lease_path"] == str(lease["lease_path"])
    assert "authorization_ticket_path" not in delegated_arguments[0]["arguments"]
    assert validated == []
    assert lower_authorizations[0]["status"] == "authorized", {
        "blockers": lower_authorizations[0].get("blockers"),
        "command_candidates": lower_authorizations[0].get("command_candidates"),
        "allowed_commands": lower_authorizations[0].get("allowed_commands"),
        "artifact_request": lower_authorizations[0].get("artifact_request"),
        "artifact_allowed": lower_authorizations[0].get("artifact_allowed"),
        "resource_request": lower_authorizations[0].get("resource_request"),
        "resource_limits": lower_authorizations[0].get("resource_limits"),
    }
    assert delegated_arguments
    delegated = delegated_arguments[0]["arguments"]
    assert delegated["recursive"] is True
    assert delegated["timeout_seconds"] == 300
    assert delegated["resources"] == {"nodes": 1, "ntasks": 1}
    assert lower_authorizations[0]["mode"] == "project_lease"
    assert lower_authorizations[0]["lease_path"] == str(lease["lease_path"])
    assert lower_authorizations[0]["operation_allowed"] is True
    assert lower_authorizations[0]["remote_path_allowed"] is True
    assert result["remote_artifact_transfer_executed"] is False


def test_compute_router_gaussian_collect_blocks_lease_outside_remote_root(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    lease = create_router_project_lease(project_root, remote_root="/scratch/project")
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(Path(str(lease["ticket_root"])).parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(lease["ticket_root"]))
    delegated_arguments = []

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "ok"},
        )

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", collect_target)

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "project_root": str(project_root),
            "project_lease_path": str(lease["lease_path"]),
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/another-project/gaussian-task",
            "local_dir": str(tmp_path / "collected"),
            "execute": True,
        }
    )

    assert result["status"] == "BLOCK"
    assert "project_lease_remote_path_out_of_scope" in result["blockers"]
    assert result["remote_artifact_transfer_executed"] is False
    assert delegated_arguments == []
