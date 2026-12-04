"""Daily project analysis reuses only its verified original collection."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module, router_stub_result


@pytest.fixture(params=["assist", "reproducible"])
def retained_case(request, monkeypatch, tmp_path):
    server = load_chem_mcp_server()
    project = tmp_path / "project"
    project.mkdir()
    (tmp_path / "evidence").mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", request.param)
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    arguments = {
        "project_root": str(project),
        "task_id": "retained-vasp",
        "engine": "vasp",
        "backend": "remote",
        "execution_mode": request.param,
        "target": "cluster.fixture",
        "remote_root": "/validation",
        "remote_workdir": "/validation/retained-vasp",
        "artifact_names": ["OUTCAR"],
        "local_dir": "03_计算/Cu111_static_01",
        "execute": True,
    }
    import project_tasks

    project_tasks.save_task_event(
        arguments, action="submit", result={"status": "submitted", "job_id": "123"}
    )
    content = (
        Path(__file__).resolve().parents[2]
        / "chem_compute_vasp/tests/fixtures/outcar_minimal_converged.txt"
    ).read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    calls = []
    case = SimpleNamespace(
        server=server,
        project=project,
        arguments=arguments,
        calls=calls,
        tasks=project_tasks,
        file=project / "03_计算/Cu111_static_01/OUTCAR",
        parser_hook=None,
        parser_failed=False,
        real_delegate=server.lifecycle_delegate_tool,
    )

    def forbidden(*args, **kwargs):
        pytest.fail("daily collection requested a mutation authorization")

    def resolve(target, path, **kwargs):
        calls.append("resolve")
        return {"status": "completed", "path": path}

    def transfer(arguments):
        calls.append("transfer")
        destination = Path(arguments["local_path"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(content)
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    def checksum(arguments):
        calls.append("checksum")
        return {"status": "completed", "stdout": f"{digest}  {arguments['path']}\n"}

    def delegate(**kwargs):
        assert kwargs["tool"] == "vasp_diagnose_convergence"
        calls.append("parser")
        assert Path(kwargs["arguments"]["workdir"], "OUTCAR").read_bytes() == content
        if case.parser_hook:
            case.parser_hook()
        payload = (
            {"status": "blocked", "blockers": ["fixture_parser_failed"]}
            if case.parser_failed
            else {
                "status": "ok",
                "failure_class": "converged",
                "convergence": {"status": "converged", "mode": "ionic"},
                "outcar_summary": {
                    "completed": True,
                    "reached_required_accuracy": True,
                    "nelm_reached": False,
                    "error_markers": [],
                    "max_force_ev_per_ang": 0.03,
                    "total_energy_ev": -22.0,
                },
                "oszicar_summary": None,
                "contcar_summary": None,
            }
        )
        return router_stub_result(server, kwargs, payload)

    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "_project_facade_remote_lease_block", forbidden)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "issue_project_operation_ticket", forbidden)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "resolve_remote_transfer_source", resolve)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", transfer)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_checksum", checksum)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate)
    return case


def _analyze(case, **updates):
    return case.server.chem_compute_project_analyze(case.arguments | updates)


def _parsed(result):
    assert result["status"] == "ok", json.dumps(result)
    assert result["analysis_result"]["energy_ev"] == -22.0
    assert result["output_origin"] == "collected"
    assert result["output_identity"]["OUTCAR"]["bytes"] > 0
    assert result["analysis_id"].startswith("analysis.")


def test_repeated_analysis_reuses_original_collection_without_remote(retained_case):
    case = retained_case
    _parsed(_analyze(case))
    before = list(case.calls)
    _parsed(_analyze(case))
    assert case.calls[len(before) :] == ["parser"]


def test_collect_then_analyze_reuses_original_collection(retained_case):
    case = retained_case
    collected = case.server.chem_compute_project_collect(case.arguments)
    assert collected["status"] in {"ok", "collected"}, collected
    before = list(case.calls)
    _parsed(_analyze(case))
    assert case.calls[len(before) :] == ["parser"]


def test_collect_and_parse_binds_one_transfer_and_one_parse_to_task(retained_case):
    case = retained_case
    arguments = case.arguments | {"parse": True}
    outcome = case.server.invoke_mcp_tool(
        "compute", "chem_compute_project_collect", case.server.build_tools("compute"), arguments
    )
    assert outcome["call_status"] == "ok", outcome["error"]
    result = outcome["payload"]
    _parsed(result)
    assert result["action"] == "collect"
    assert result["parse_requested"] is True
    assert case.calls.count("transfer") == case.calls.count("parser") == 1
    assert case.calls.index("transfer") < case.calls.index("parser")
    record = case.tasks.latest_task(arguments)
    assert record["analysis_id"] == result["analysis_id"]
    assert record["action"] == "analyze"
    assert record["retained_vasp_collection"]
    receipt = case.server.mcp_success_call_result(result).structuredContent
    assert receipt["analysis_result"]["energy_ev"] == -22.0
    assert receipt["collection"]["status"] == "completed"
    assert receipt["collection"]["artifact_count"] == 1
    assert Path(receipt["collection"]["local_dir"]) == case.file.parent
    assert "vasp_collection" not in receipt
    assert "output_identity" not in receipt
    assert "task_record_path" not in receipt
    full_receipt = case.server.mcp_success_call_result(result, full_receipt=True)
    assert full_receipt.structuredContent["output_identity"] == result["output_identity"]


def test_collect_and_parse_preview_does_not_transfer_parse_or_record(retained_case):
    case = retained_case
    before = case.tasks.latest_task(case.arguments)
    for flags in ({"execute": False}, {"dry_run": True}, {"execute": False, "dry_run": False}):
        result = case.server.chem_compute_project_collect(case.arguments | flags | {"parse": True})
        assert result["status"] == "planned", result
        assert result["execute_requested"] is False
        assert not case.calls
        assert case.tasks.latest_task(case.arguments) == before


def test_collect_and_parse_does_not_bypass_specialized_collector(retained_case):
    case = retained_case
    result = case.server.chem_compute_project_collect(
        case.arguments | {"parse": True, "collector": "vasp_submission"}
    )
    assert result["status"] == "blocked"
    assert result["blockers"] == ["collect_parse_requires_standard_collection"]
    assert not case.calls
    assert not result.get("analysis_id")


def test_retained_collection_reaches_actual_local_parser(retained_case, monkeypatch):
    case = retained_case
    first = _analyze(case)
    _parsed(first)
    _forbid_remote(case, monkeypatch)
    monkeypatch.setattr(case.server, "lifecycle_delegate_tool", case.real_delegate)
    recovered = _analyze(case)
    assert recovered["status"] == "ok", recovered
    assert recovered["output_origin"] == "collected"
    assert recovered["output_identity"] == first["output_identity"]
    assert recovered["calculation_id"] == first["calculation_id"]
    assert isinstance(recovered["analysis_result"]["energy_ev"], float)
    assert recovered["analysis_id"].startswith("analysis.")


def _forbid_remote(case, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("retained collection attempted a remote operation")

    for name in ("remote_transfer_get", "remote_checksum", "resolve_remote_transfer_source"):
        monkeypatch.setattr(case.server, name, forbidden)


@pytest.mark.parametrize("fault", ["changed", "missing", "symlink"])
def test_retained_file_fault_blocks_before_parser_and_remote(retained_case, monkeypatch, fault):
    case = retained_case
    _parsed(_analyze(case))
    if fault == "changed":
        case.file.write_bytes(b"substituted OUTCAR")
    elif fault == "missing":
        case.file.unlink()
    else:
        original = case.file.with_name("original-bytes")
        case.file.rename(original)
        case.file.symlink_to(original)
    _forbid_remote(case, monkeypatch)
    before = list(case.calls)
    result = _analyze(case)
    assert result["status"].lower() in {"blocked", "block"}, result
    assert not result.get("analysis_id")
    assert not result.get("output_identity")
    assert case.calls == before


def test_unbound_existing_file_is_never_adopted(retained_case):
    case = retained_case
    case.file.parent.mkdir(parents=True)
    case.file.write_bytes(b"unbound file")
    result = _analyze(case)
    assert result["status"].lower() in {"blocked", "block"}, result
    assert case.file.read_bytes() == b"unbound file"
    assert "parser" not in case.calls and "transfer" not in case.calls
    assert not case.tasks.latest_task(case.arguments).get("retained_vasp_collection")


def test_same_calculation_status_and_failed_analysis_keep_source_clear_success(
    retained_case, monkeypatch
):
    case = retained_case
    first = _analyze(case)
    _parsed(first)
    binding = deepcopy(case.tasks.latest_task(case.arguments)["retained_vasp_collection"])
    case.tasks.save_task_event(
        case.arguments, action="status", result={"status": "failed", "job_id": "123"}
    )
    assert case.tasks.latest_task(case.arguments)["retained_vasp_collection"] == binding
    _forbid_remote(case, monkeypatch)
    case.parser_failed = True
    failed = _analyze(case)
    assert failed["status"].lower() in {"blocked", "block"}, failed
    latest = case.tasks.latest_task(case.arguments)
    assert latest["retained_vasp_collection"] == binding
    assert latest["calculation_id"] == first["calculation_id"]
    assert latest["analysis_id"] is None and latest["output_identity"] == {}
    case.parser_failed = False
    _parsed(_analyze(case))


def test_new_calculation_drops_retained_collection(retained_case):
    case = retained_case
    _parsed(_analyze(case))
    old = case.tasks.latest_task(case.arguments)
    case.tasks.save_task_event(
        case.arguments, action="submit", result={"status": "submitted", "job_id": "456"}
    )
    current = case.tasks.latest_task(case.arguments)
    assert current["calculation_id"] != old["calculation_id"]
    assert current.get("retained_vasp_collection") is None
    assert current["analysis_id"] is None and current["output_identity"] == {}


@pytest.mark.parametrize("change", ["file", "source", "calculation"])
def test_parser_cannot_commit_after_source_or_calculation_changes(
    retained_case, monkeypatch, change
):
    case = retained_case
    first = _analyze(case)
    _parsed(first)
    _forbid_remote(case, monkeypatch)

    def mutate():
        if change == "file":
            case.file.write_bytes(b"changed during parser")
        elif change == "calculation":
            case.tasks.save_task_event(
                case.arguments,
                action="submit",
                result={"status": "submitted", "job_id": "456"},
            )
        else:
            directory = case.project / "results/other-collection"
            directory.mkdir()
            path = directory / "OUTCAR"
            path.write_bytes(case.file.read_bytes())
            collection = deepcopy(first["vasp_collection"])
            collection["local_dir"] = str(directory)
            for artifact in collection["artifacts"]:
                artifact["local_path"] = str(path)
            case.tasks.save_task_event(
                case.arguments,
                action="collect",
                result={"status": "ok", "vasp_collection": collection},
            )

    case.parser_hook = mutate
    result = _analyze(case)
    assert result["status"].lower() in {"blocked", "block"}, result
    assert not result.get("analysis_id"), result
    assert not result.get("output_identity"), result
    assert not result.get("parser_contract"), result


def test_file_change_after_locked_pin_check_blocks_record_commit(retained_case, monkeypatch):
    case = retained_case
    _parsed(_analyze(case))
    _forbid_remote(case, monkeypatch)
    original = case.tasks._save_task_event_locked
    before = case.tasks.latest_task(case.arguments)
    calls_before = len(case.calls)
    entered = []

    def change_after_pin_check(arguments, *, action, result):
        assert action == "analyze"
        assert result.get("_retained_vasp_collection_pin")
        assert result.get("output_identity") and result.get("parser_contract")
        entered.append(action)
        case.file.write_bytes(b"output replaced after locked source pin check")
        return original(arguments, action=action, result=result)

    monkeypatch.setattr(case.tasks, "_save_task_event_locked", change_after_pin_check)
    result = _analyze(case)
    assert entered == ["analyze"]
    assert case.calls[calls_before:] == ["parser"]
    assert result["recording_error"] == "output_manifest_hash_mismatch", result
    assert result["status"] == "blocked", result
    assert not result.get("execution_allowed")
    assert not result.get("output_identity")
    assert not result.get("output_origin")
    assert not result.get("parser_contract")
    assert not result.get("analysis_id")
    assert case.tasks.latest_task(case.arguments)["event_id"] == before["event_id"]


def test_dry_run_with_retained_collection_never_reads_parses_or_records(retained_case, monkeypatch):
    case = retained_case
    _parsed(_analyze(case))
    directory, _ = case.tasks.task_directory(case.arguments)
    before = {path.name: path.read_bytes() for path in directory.glob("*.json")}
    _forbid_remote(case, monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("preview opened retained output or invoked the parser")

    import output_identity
    import vasp_retained_collection

    monkeypatch.setattr(vasp_retained_collection, "load_retained_vasp_collection", forbidden)
    monkeypatch.setattr(output_identity, "_read", forbidden)
    monkeypatch.setattr(case.server, "lifecycle_delegate_tool", forbidden)
    case.file.unlink()
    result = _analyze(case, dry_run=True)
    assert result["status"] == "planned", result
    assert not result.get("analysis_id") and not result.get("output_identity")
    assert {path.name: path.read_bytes() for path in directory.glob("*.json")} == before


def test_tampered_database_collection_without_digest_update_is_rejected(
    retained_case, monkeypatch
):
    case = retained_case
    first = _analyze(case)
    _parsed(first)
    import sqlite3
    database = case.tasks._task_authority_database(case.arguments)
    with sqlite3.connect(database) as connection:
        raw = connection.execute("select payload_json from durable_state_records where scope='daily_task'").fetchone()[0]
    document = json.loads(raw)
    document["record"]["retained_vasp_collection"]["directory_relative"] = "results/caller-replacement"
    with sqlite3.connect(database) as connection:
        connection.execute("update durable_state_records set payload_json=? where scope='daily_task'", (json.dumps(document),))
    _forbid_remote(case, monkeypatch)
    before = list(case.calls)
    result = _analyze(case)
    assert result["status"].lower() in {"blocked", "block"}, result
    assert any("integrity" in blocker for blocker in result["blockers"])
    assert case.calls == before
    assert not result.get("analysis_id") and not result.get("output_identity")


def test_caller_retained_manifest_cannot_replace_original_binding(retained_case, monkeypatch):
    case = retained_case
    first = _analyze(case)
    _parsed(first)
    original = deepcopy(case.tasks.latest_task(case.arguments)["retained_vasp_collection"])
    forged = deepcopy(original)
    forged["directory_relative"] = "results/caller-replacement"
    forged["artifacts"][0]["sha256"] = "0" * 64
    _forbid_remote(case, monkeypatch)
    result = _analyze(case, retained_vasp_collection=forged)
    _parsed(result)
    assert result["output_identity"] == first["output_identity"]
    assert case.tasks.latest_task(case.arguments)["retained_vasp_collection"] == original
    assert "retained_vasp_collection" not in result


def test_new_explicit_collection_directory_does_not_follow_old_directory_symlink(retained_case):
    case = retained_case
    _parsed(_analyze(case))
    old_directory = case.file.parent
    original_directory = old_directory.with_name("original-directory")
    old_directory.rename(original_directory)
    old_directory.symlink_to(original_directory, target_is_directory=True)
    before = list(case.calls)
    result = _analyze(case, local_dir="03_计算/Cu111_static_02")
    _parsed(result)
    subsequent = case.calls[len(before) :]
    assert subsequent.count("transfer") == 1 and subsequent.count("parser") == 1
    assert old_directory.is_symlink()
    assert (case.project / "03_计算/Cu111_static_02/OUTCAR").read_bytes() == case.file.read_bytes()
    assert (
        case.tasks.latest_task(case.arguments)["retained_vasp_collection"]["directory_relative"]
        == "03_计算/Cu111_static_02"
    )


def test_new_process_restores_only_project_and_task_without_remote(retained_case, tmp_path):
    case = retained_case
    first = _analyze(case)
    _parsed(first)
    script = tmp_path / "retained-restart.py"
    script.write_text(
        """import json,sys
sys.path.insert(0,sys.argv[1])
import chem_mcp_server as server
def forbidden(*args,**kwargs):
    raise AssertionError('new process attempted remote access or authorization')
for name in ('remote_transfer_get','remote_checksum','resolve_remote_transfer_source',
             '_project_facade_remote_lease_block','issue_project_operation_ticket'):
    setattr(server,name,forbidden)
delegate=server.lifecycle_delegate_tool
def local_parser_only(**kwargs):
    assert kwargs['server']=='vasp'
    assert kwargs['tool'] in ('vasp_diagnose_convergence','vasp_parse_oszicar')
    return delegate(**kwargs)
server.lifecycle_delegate_tool=local_parser_only
print(json.dumps(server.chem_compute_project_analyze({
    'project_root':sys.argv[2],'task_id':sys.argv[3],'execute':True})))
""",
        encoding="utf-8",
    )
    result = subprocess.run(
        [
            sys.executable,
            str(script),
            str(Path(case.server.__file__).parent),
            str(case.project),
            case.arguments["task_id"],
        ],
        env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"),
        capture_output=True,
        text=True,
        timeout=45,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    recovered = json.loads(result.stdout)
    assert recovered["status"] == "ok", recovered
    assert recovered["output_origin"] == "collected"
    assert recovered["output_identity"] == first["output_identity"]
    assert recovered["calculation_id"] == first["calculation_id"]
    assert recovered["context_restored"]
