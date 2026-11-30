from __future__ import annotations

from pathlib import Path

import pytest
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_cases import write_router_authorization_ticket
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result
from _mcp_test_helpers import write_completed_vasp_task


def test_compute_router_real_run_collect_schema_describes_explicit_execution() -> None:
    mcp_server = load_chem_mcp_server()
    specs = mcp_server.build_tools("compute")
    spec = next(tool for tool in specs.values() if tool.name == "chem_compute_real_run_collect")

    assert spec.annotations is not None
    assert spec.annotations["readOnlyHint"] is False
    assert spec.annotations["openWorldHint"] is True
    assert "execute=true" in spec.description


def test_compute_router_real_run_collect_failed_target_does_not_mark_transfer(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    original_call_tool = mcp_server.chem_compute_call_tool
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent))
    monkeypatch.setenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", str(tmp_path))
    ticket_path = write_router_authorization_ticket(
        tmp_path / "vasp-collect-auth.yaml",
        authorization_id="auth.router-collect-failure",
        allowed_command="vasp_collect_outputs",
        remote_scope="/home/gengzi/yzw/vasp/run-1",
    )

    def fail_vasp_collect(arguments):
        if arguments.get("tool") == "remote_collect_vasp_artifacts":
            return router_stub_result(
                mcp_server,
                arguments,
                {
                    "status": "ERROR",
                    "blockers": ["transfer_failed"],
                    "remote_artifact_transfer_executed": False,
                    "artifact_promotion_performed": False,
                    "publication_ready": False,
                    "can_promote_to_success": False,
                },
            )
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fail_vasp_collect)

    collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(tmp_path / "vasp_failed_collect"),
            "dry_run": False,
            "authorization_ticket_path": str(ticket_path),
            "execute": True,
        }
    )

    assert collect["status"] == "BLOCK"
    assert collect["target_result_status"] == "ERROR"
    assert collect["remote_artifact_transfer_executed"] is False
    assert collect["artifact_promotion_performed"] is False
    assert collect["side_effects_executed"] is False
    assert collect["can_promote_to_success"] is False


def test_compute_router_real_run_preview_failed_target_does_not_mark_preview(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    original_call_tool = mcp_server.chem_compute_call_tool

    def fail_gaussian_preview(arguments):
        if arguments.get("tool") == "remote_gaussian_tail_log":
            return router_stub_result(
                mcp_server,
                arguments,
                {
                    "status": "ERROR",
                    "blockers": ["preview_failed"],
                    "publication_ready": False,
                    "can_promote_to_success": False,
                },
            )
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", fail_gaussian_preview)

    log_path = tmp_path / "gaussian.log"
    log_path.write_text("partial gaussian log\n", encoding="utf-8")
    preview = mcp_server.chem_compute_real_run_preview(
        {
            "engine": "gaussian",
            "path": str(log_path),
            "authorization_ticket": "auth-preview-smoke",
            "execute": True,
        }
    )

    assert preview["status"] == "BLOCK"
    assert preview["target_result_status"] == "ERROR"
    assert preview["read_only_preview_executed"] is False
    assert preview["content_is_claim_evidence"] is False
    assert preview["can_promote_to_success"] is False


def test_compute_router_real_run_preview_without_ticket_delegates_read_only_log_tail(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []

    def track_preview_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        assert arguments.get("tool") == "remote_gaussian_tail_log"
        return router_stub_result(
            mcp_server,
            arguments,
            {"status": "ok", "lines": ["SCF Done: fixture"]},
        )

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", track_preview_delegation)

    preview = mcp_server.chem_compute_real_run_preview(
        {"engine": "gaussian", "path": "/scratch/gaussian/run-1/job.log", "execute": True}
    )

    assert preview["status"] == "ok"
    assert preview["side_effects_executed"] is False
    assert preview["mutating_side_effects_executed"] is False
    assert preview["read_only_preview_executed"] is True
    assert preview["remote_read_executed"] is True
    assert preview["can_promote_to_success"] is False
    assert delegated_tools == ["remote_gaussian_tail_log"]


def test_compute_router_real_run_cancel_without_ticket_does_not_delegate(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def track_cancel_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", track_cancel_delegation)

    cancel = mcp_server.chem_compute_real_run_cancel(
        {"engine": "gaussian", "job_id": "12345", "execute": True}
    )

    assert cancel["status"] == "BLOCK"
    assert "authorization_ticket_required" in cancel["blockers"]
    assert cancel["side_effects_executed"] is False
    assert cancel["mutating_side_effects_executed"] is False
    assert cancel["remote_scheduler_mutation_executed"] is False
    assert cancel["can_promote_to_success"] is False
    assert delegated_tools == []


def test_compute_router_real_run_qualify_without_result_evidence_does_not_delegate(
    monkeypatch,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_tools = []
    original_call_tool = mcp_server.chem_compute_call_tool

    def track_qualify_delegation(arguments):
        delegated_tools.append(arguments.get("tool"))
        return original_call_tool(arguments)

    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "chem_compute_call_tool", track_qualify_delegation)

    qualify = mcp_server.chem_compute_real_run_qualify(
        {"engine": "gaussian", "task_family": "opt", "execute": True}
    )

    assert qualify["status"] == "BLOCK"
    assert "qualification_required_input_missing" in qualify["blockers"]
    assert set(qualify["missing_input_options"]) == {
        "path",
        "log_text",
        "parsed_result_ref",
        "collected_manifest_ref",
        "gate_arguments",
    }
    assert qualify["qualification_input_evidence_required"] is True
    assert qualify["result_qualification_is_scientific_success"] is False
    assert qualify["claim_release_performed"] is False
    assert qualify["can_promote_to_success"] is False
    assert delegated_tools == []


def test_compute_router_lifecycle_facades_route_without_promotion(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    log_path = tmp_path / "gaussian.log"
    log_path.write_text("SCF Done: E(RB3LYP) = -40.0 A.U.\nNormal termination\n", encoding="utf-8")
    collect_dir = tmp_path / "collected"

    preview = mcp_server.chem_compute_real_run_preview(
        {
            "engine": "gaussian",
            "path": str(log_path),
            "lines": 10,
            "execute": False,
        }
    )
    assert preview["status"] == "planned"
    assert preview["target_tool"]["server"] == "remote-cluster"
    assert preview["target_tool"]["tool"] == "remote_gaussian_tail_log"
    assert preview["content_is_claim_evidence"] is False

    collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(collect_dir),
            "dry_run": True,
        }
    )
    assert collect["status"] == "planned"
    assert collect["target_tool"]["server"] == "remote-transfer"
    assert collect["target_tool"]["tool"] == "remote_collect_vasp_artifacts"
    assert collect["dry_run"] is True
    assert collect["remote_artifact_transfer_executed"] is False
    assert collect["can_promote_to_success"] is False

    vasp_remote_without_auth = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(tmp_path / "vasp_remote"),
            "dry_run": False,
            "execute": True,
        }
    )
    assert vasp_remote_without_auth["status"] == "BLOCK"
    assert "authorization_ticket_required" in vasp_remote_without_auth["blockers"]
    assert vasp_remote_without_auth["remote_artifact_transfer_executed"] is False
    assert vasp_remote_without_auth["can_promote_to_success"] is False

    vasp_remote_missing_ticket_path = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "remote_workdir": "/home/gengzi/yzw/vasp/run-1",
            "local_dir": str(tmp_path / "vasp_remote_missing_ticket"),
            "dry_run": False,
            "authorization_ticket_path": str(tmp_path / "missing-vasp-collect-auth.yaml"),
            "execute": True,
        }
    )
    assert vasp_remote_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in vasp_remote_missing_ticket_path["blockers"]
    assert vasp_remote_missing_ticket_path["remote_artifact_transfer_executed"] is False
    assert vasp_remote_missing_ticket_path["artifact_promotion_performed"] is False
    assert vasp_remote_missing_ticket_path["can_promote_to_success"] is False

    parse = mcp_server.chem_compute_real_run_parse(
        {
            "engine": "gaussian",
            "log_text": "SCF Done: E(RB3LYP) = -40.0 A.U.\nNormal termination\n",
        }
    )
    assert parse["status"] == "ok"
    assert parse["target_tool"]["server"] == "gaussian"
    assert parse["target_tool"]["tool"] == "gaussian_parse_log_summary"
    assert parse["parser_success_is_scientific_success"] is False
    assert parse["parser_backend_receipt"]["backend"] == "text_summary"
    assert parse["parser_backend_receipt"]["parser_success_is_scientific_success"] is False

    gaussian_cclib_plan = mcp_server.chem_compute_real_run_parse(
        {
            "engine": "gaussian",
            "parser": "cclib_fchk",
            "path": str(log_path),
            "execute": False,
        }
    )
    assert gaussian_cclib_plan["status"] == "planned"
    assert gaussian_cclib_plan["target_tool"]["tool"] == "gaussian_parse_fchk_with_cclib"
    assert gaussian_cclib_plan["parser_backend_receipt"]["backend"] == "cclib"
    assert gaussian_cclib_plan["parser_backend_receipt"]["publication_ready"] is False

    gaussian_unknown_parser = mcp_server.chem_compute_real_run_parse(
        {"engine": "gaussian", "parser": "spreadsheet"}
    )
    assert gaussian_unknown_parser["status"] == "BLOCK"
    assert "unsupported_gaussian_parser" in gaussian_unknown_parser["blockers"]
    assert gaussian_unknown_parser["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert gaussian_unknown_parser["can_promote_to_success"] is False

    gaussian_missing_parse_input = mcp_server.chem_compute_real_run_parse({"engine": "gaussian"})
    assert gaussian_missing_parse_input["status"] == "BLOCK"
    assert "parse_required_input_missing" in gaussian_missing_parse_input["blockers"]
    assert set(gaussian_missing_parse_input["missing_input_options"]) == {"path", "log_text"}
    assert gaussian_missing_parse_input["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert gaussian_missing_parse_input["parser_success_is_scientific_success"] is False
    assert gaussian_missing_parse_input["can_promote_to_success"] is False

    vasp_missing_parse_input = mcp_server.chem_compute_real_run_parse(
        {"engine": "vasp", "parser": "vasprun"}
    )
    assert vasp_missing_parse_input["status"] == "BLOCK"
    assert "parse_required_input_missing" in vasp_missing_parse_input["blockers"]
    assert vasp_missing_parse_input["missing_input_options"] == ["path"]
    assert vasp_missing_parse_input["gap"]["gap_type"] == "mcp_acceptance_gap"
    assert vasp_missing_parse_input["parser_success_is_scientific_success"] is False
    assert vasp_missing_parse_input["can_promote_to_success"] is False

    vasp_missing_parse_file = mcp_server.chem_compute_real_run_parse(
        {"engine": "vasp", "parser": "vasprun", "path": str(tmp_path / "missing.xml")}
    )
    assert vasp_missing_parse_file["status"] == "BLOCK"
    assert vasp_missing_parse_file["target_call_status"] == "error"
    assert vasp_missing_parse_file["target_result_status"] == "failed"
    assert vasp_missing_parse_file["target_error"]["code"] == "handler_exception"
    assert (
        vasp_missing_parse_file["target_error"]["details"]["exception_type"] == "FileNotFoundError"
    )
    assert vasp_missing_parse_file["result"] is None
    assert vasp_missing_parse_file["parser_success_is_scientific_success"] is False
    assert vasp_missing_parse_file["can_promote_to_success"] is False

    qualify = mcp_server.chem_compute_real_run_qualify(
        {
            "engine": "vasp",
            "workdir": str(tmp_path),
            "task_family": "static",
            "execute": False,
        }
    )
    assert qualify["status"] == "planned"
    assert qualify["target_tool"]["server"] == "vasp"
    assert qualify["target_tool"]["tool"] == "vasp_acceptance_by_family"
    assert qualify["result_qualification_is_scientific_success"] is False

    rejected_vasp = tmp_path / "rejected_vasp"
    write_completed_vasp_task(rejected_vasp, task_family="static", logical_task_id="static-clean")
    rejected_qualify = mcp_server.chem_compute_real_run_qualify(
        {
            "engine": "vasp",
            "workdir": str(rejected_vasp),
            "task_family": "static",
            "execute": True,
        }
    )
    assert rejected_qualify["status"] == "BLOCK"
    assert rejected_qualify["target_call_status"] == "ok"
    assert rejected_qualify["target_result_status"] == "rejected"
    assert rejected_qualify["qualification_status"] == "rejected"
    assert "result_qualification_refs_missing" in rejected_qualify["qualification_blockers"]
    assert rejected_qualify["result_qualification_is_scientific_success"] is False
    assert rejected_qualify["publication_ready"] is False
    assert rejected_qualify["can_promote_to_success"] is False

    gaussian_collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "remote_workdir": "/scratch/gaussian/run-1",
            "local_dir": str(tmp_path / "gaussian_collected"),
        }
    )
    assert gaussian_collect["status"] == "planned"
    assert gaussian_collect["target_tool"]["server"] == "remote-transfer"
    assert gaussian_collect["target_tool"]["tool"] == "remote_collect_gaussian_outputs"
    assert gaussian_collect["side_effects_executed"] is False

    gaussian_source = tmp_path / "gaussian_source"
    gaussian_source.mkdir()
    (gaussian_source / "job.log").write_text(
        "SCF Done: E(RB3LYP) = -40.0 A.U.\nNormal termination\n",
        encoding="utf-8",
    )
    (gaussian_source / "job.chk").write_bytes(b"checkpoint")
    gaussian_collected = tmp_path / "gaussian_collected_local"
    gaussian_local_collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(gaussian_source),
            "local_dir": str(gaussian_collected),
            "execute": True,
        }
    )
    assert gaussian_local_collect["status"] == "ok"
    assert gaussian_local_collect["target_tool"]["tool"] == "remote_collect_gaussian_outputs"
    assert gaussian_local_collect["result"]["status"] == "ok"
    assert Path(gaussian_local_collect["result"]["manifest_path"]).exists()
    assert gaussian_local_collect["remote_artifact_transfer_executed"] is False
    assert gaussian_local_collect["artifact_promotion_performed"] is False
    assert gaussian_local_collect["can_promote_to_success"] is False

    gaussian_missing_local_collect = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(tmp_path / "missing_gaussian_source"),
            "local_dir": str(tmp_path / "gaussian_missing_collect"),
            "execute": True,
        }
    )
    assert gaussian_missing_local_collect["status"] == "BLOCK"
    assert gaussian_missing_local_collect["target_call_status"] == "ok"
    assert gaussian_missing_local_collect["target_result_status"] == "BLOCK"
    assert "source_dir_missing" in gaussian_missing_local_collect["result"]["blockers"]
    assert gaussian_missing_local_collect["remote_artifact_transfer_executed"] is False
    assert gaussian_missing_local_collect["artifact_promotion_performed"] is False
    assert gaussian_missing_local_collect["can_promote_to_success"] is False

    gaussian_remote_without_auth = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "remote_workdir": "/scratch/gaussian/run-1",
            "local_dir": str(tmp_path / "gaussian_remote"),
            "execute": True,
        }
    )
    assert gaussian_remote_without_auth["status"] == "BLOCK"
    assert "authorization_ticket_required" in gaussian_remote_without_auth["blockers"]
    assert gaussian_remote_without_auth["remote_artifact_transfer_executed"] is False
    assert gaussian_remote_without_auth["can_promote_to_success"] is False

    gaussian_remote_missing_ticket_path = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "remote_workdir": "/scratch/gaussian/run-1",
            "local_dir": str(tmp_path / "gaussian_remote_missing_ticket"),
            "authorization_ticket_path": str(tmp_path / "missing-gaussian-collect-auth.yaml"),
            "execute": True,
        }
    )
    assert gaussian_remote_missing_ticket_path["status"] == "BLOCK"
    assert "authorization_ticket_path_missing" in gaussian_remote_missing_ticket_path["blockers"]
    assert gaussian_remote_missing_ticket_path["remote_artifact_transfer_executed"] is False
    assert gaussian_remote_missing_ticket_path["artifact_promotion_performed"] is False
    assert gaussian_remote_missing_ticket_path["can_promote_to_success"] is False


def test_compute_router_vasp_collect_execute_defaults_to_transfer(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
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
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(tmp_path / "vasp_source"),
            "local_dir": str(tmp_path / "vasp_collected"),
            "execute": True,
        }
    )

    assert result["status"] == "ok"
    assert delegated_arguments
    assert delegated_arguments[0]["arguments"]["dry_run"] is False


def test_compute_router_real_run_collect_explicit_preview_skips_target_and_execute_collects(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    delegated_arguments: list[dict[str, object]] = []

    def collect_target(**kwargs):
        delegated_arguments.append(kwargs)
        return router_stub_result(
            mcp_server,
            {"server": kwargs["server"], "tool": kwargs["tool"]},
            {"status": "ok"},
        )

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_collect'), "lifecycle_delegate_tool", collect_target)
    remote_workdir = "/scratch/project/collect-target"
    local_dir = tmp_path / "collected"

    preview = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": remote_workdir,
            "local_dir": str(local_dir),
            "execute": False,
        }
    )
    assert preview["status"] == "planned"
    assert preview["side_effects_executed"] is False
    assert delegated_arguments == []

    executed = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "vasp",
            "backend": "local",
            "remote_workdir": str(tmp_path / "source"),
            "local_dir": str(local_dir),
            "artifact_names": ["OUTCAR"],
            "execute": True,
        }
    )
    assert executed["status"] == "ok"
    assert len(delegated_arguments) == 1
    delegated = delegated_arguments[0]
    assert delegated["server"] == "remote-transfer"
    assert delegated["tool"] == "remote_collect_vasp_artifacts"
    assert delegated["arguments"]["dry_run"] is False
    assert delegated["arguments"]["remote_workdir"] == str(tmp_path / "source")
    assert delegated["arguments"]["artifact_names"] == ["OUTCAR"]


@pytest.mark.parametrize("engine", ["vasp", "gaussian"])
def test_compute_router_real_run_collect_explicit_dry_run_skips_remote_authorization(
    monkeypatch,
    tmp_path: Path,
    engine: str,
) -> None:
    mcp_server = load_chem_mcp_server()

    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "validate_remote_authorization",
        lambda arguments, *, action: {
            "status": "BLOCK",
            "blockers": ["authorization_ticket_required"],
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("explicit dry-run must not delegate a transfer"),
    )

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": engine,
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/dry-run",
            "local_dir": str(tmp_path / "collected"),
            "dry_run": True,
            "execute": True,
        }
    )

    assert result["status"] == "planned"
    assert result["side_effects_executed"] is False
    assert result["mutating_side_effects_executed"] is False
    assert result["remote_artifact_transfer_executed"] is False


def test_compute_router_real_run_collect_local_dry_run_does_not_write_destination(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "gaussian-source"
    source.mkdir()
    (source / "job.log").write_text("Normal termination\n", encoding="utf-8")
    destination = tmp_path / "gaussian-collected"

    result = mcp_server.chem_compute_real_run_collect(
        {
            "engine": "gaussian",
            "backend": "local",
            "remote_workdir": str(source),
            "local_dir": str(destination),
            "dry_run": True,
            "execute": True,
        }
    )

    assert result["status"] == "planned"
    assert result["side_effects_executed"] is False
    assert not destination.exists()


@pytest.mark.parametrize("mode", ["assist", "controlled"])
def test_compute_router_project_collect_explicit_dry_run_skips_project_lease(
    monkeypatch,
    tmp_path: Path,
    mode: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_collect(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "chem_compute_real_run_collect", fake_collect)

    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "dry-run-collect",
            "execution_mode": mode,
            "engine": "gaussian",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/dry-run",
            "dry_run": True,
            "execute": True,
        }
    )

    assert result["status"] == "planned"
    if mode == "controlled":
        assert result["execution_allowed"] is True
        assert delegated[0]["dry_run"] is True
        assert delegated[0]["execute"] is True
    else:
        assert result["execution_allowed"] is False
        assert result["execution_performed"] is False
        assert delegated == []


@pytest.mark.parametrize("backend", ["remote", "local"])
def test_compute_router_project_collect_authenticated_source_requirement_blocks_facade(
    monkeypatch,
    tmp_path: Path,
    backend: str,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "chem_compute_real_run_collect",
        lambda arguments: pytest.fail("authenticated project collection must stop before delegate"),
    )
    result = mcp_server.chem_compute_project_collect(
        {
            "project_root": str(project_root),
            "task_id": "authenticated-project-collect",
            "engine": "vasp",
            "backend": backend,
            "target": "yzw-cluster",
            "remote_workdir": "/scratch/project/outputs"
            if backend == "remote"
            else str(project_root),
            "local_dir": str(project_root / "04_分析" / "collected"),
            "artifact_names": ["OUTCAR"],
            "require_authenticated_source": True,
            "execute": True,
        }
    )
    assert result["status"] == "blocked"
    assert "authenticated_source_required_for_project_collection" in result["blockers"]
    assert result["details"]["collection"]["collection_origin"] == (
        "local_import" if backend == "local" else "generic_remote_transfer"
    )
    assert result["details"]["collection"]["source_issuance_authenticated"] is False
