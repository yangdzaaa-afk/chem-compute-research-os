"""Running observations update the view without ending the scheduler wait."""

import inspect
import subprocess
from pathlib import Path

import pytest
from test_project_mcp_router import load_chem_mcp_server

pytest_plugins = ["test_daily_project_flow"]


def status_call(server, root, **extra):
    return inspect.unwrap(server.chem_compute_project_status)(
        {
            "project_root": str(root),
            "task_id": "water",
            "engine": "gaussian",
            "backend": "remote",
            "target": "fixture",
            "remote_workdir": "/project/water",
            "job_ids": ["123"],
            "execute": True,
            "execution_mode": "assist",
            **extra,
        }
    )


@pytest.fixture
def running(tmp_path, monkeypatch):
    server = load_chem_mcp_server()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    monkeypatch.setattr(
        server,
        "chem_compute_real_run_status",
        lambda _: {
            "status": "observed",
            "scheduler_terminal_confirmed": False,
            "scheduler_observation": {"status": "running", "terminal_confirmed": False},
        },
    )
    seen = []

    def analyze(arguments, **kwargs):
        seen.append(arguments)
        return {
            "status": "ok",
            "analysis_result": {"last_scf_energy_hartree": -75.0},
            "output_identity": {"input.log": {"sha256": "a" * 64, "bytes": 100}},
            "output_origin": "collected",
            "parser_contract": "test.parser.v1",
        }

    monkeypatch.setattr(server, "_project_facade_gaussian_analyze", analyze)
    return server, tmp_path, seen


def test_running_query_parses_once_without_changing_lifecycle(running):
    server, root, seen = running
    result = status_call(server, root)
    assert result["status"] == "running"
    assert result["scheduler_terminal_confirmed"] is False
    assert result["intermediate_observation"] is True
    assert result["analysis_result"]["last_scf_energy_hartree"] == -75.0
    assert result["can_promote_to_success"] is False
    assert len(seen) == 1
    assert seen[0]["gaussian_log_name"] == "input.log"
    assert seen[0]["timeout_seconds"] <= 15
    assert seen[0]["_observation_max_bytes"] == 8_000_000
    assert Path(seen[0]["local_dir"]).is_relative_to(root)
    status_call(server, root)
    assert seen[0]["local_dir"] != seen[1]["local_dir"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"include_intermediate": False},
        {"include_progress": False},
        {"execute": False},
        {"dry_run": True},
        {"execution_mode": "controlled"},
        {"job_ids": ["123", "124"]},
        {"job_ids": []},
    ],
)
def test_disabled_or_ambiguous_queries_do_not_collect(running, overrides):
    server, root, seen = running
    status_call(server, root, **overrides)
    assert seen == []


@pytest.mark.parametrize("state", ["queued", "completed", "failed", "unknown", "blocked"])
def test_nonrunning_queries_do_not_collect(running, monkeypatch, state):
    server, root, seen = running
    monkeypatch.setattr(
        server,
        "chem_compute_real_run_status",
        lambda _: {"scheduler_observation": {"status": state, "terminal_confirmed": False}},
    )
    assert status_call(server, root)["status"] == state
    assert seen == []


@pytest.mark.parametrize("failure", ["missing", "exception", "unbound"])
def test_interim_read_failure_keeps_running_state(running, monkeypatch, failure):
    server, root, _ = running

    def fail(*args, **kwargs):
        if failure == "exception":
            raise OSError("transport unavailable")
        if failure == "unbound":
            return {"status": "ok", "analysis_result": {"energy_ev": -9}}
        return {"status": "blocked", "blockers": ["output_changed_during_capture"]}

    monkeypatch.setattr(server, "_project_facade_gaussian_analyze", fail)
    result = status_call(server, root)
    assert result["status"] == "running"
    assert result["blockers"] == []
    assert result["intermediate_observation_status"] == "unavailable"
    assert "analysis_result" not in result


def test_vasp_reads_only_available_outputs_with_same_size_limit(running, monkeypatch):
    server, root, seen = running
    probes = []

    def probe(target, path, **kwargs):
        probes.append((path, kwargs))
        return (
            {"status": "completed", "path": path}
            if path.endswith("OSZICAR")
            else {"status": "failed"}
        )

    def analyze(arguments, **kwargs):
        seen.append(arguments)
        return {
            "status": "review",
            "analysis_result": {"energy_ev": -10},
            "output_identity": {"OSZICAR": {"sha256": "a" * 64, "bytes": 20}},
            "parser_contract": "test.parser.v1",
        }

    monkeypatch.setattr(server, "resolve_remote_transfer_source", probe)
    monkeypatch.setattr(server, "_project_facade_vasp_analyze", analyze)
    result = status_call(server, root, engine="vasp")
    assert result["intermediate_observation"] is True
    assert result["status"] == "running"
    assert seen[0]["artifact_names"] == ["OSZICAR"]
    assert all(options["max_file_bytes"] == 8_000_000 for _, options in probes)


def test_authenticated_source_requirement_blocks_running_remote_probe(running, monkeypatch):
    server, root, _seen = running
    probes = []

    def probe(*args, **kwargs):
        probes.append((args, kwargs))
        pytest.fail("authenticated observation must stop before remote file probing")

    monkeypatch.setattr(server, "resolve_remote_transfer_source", probe)
    monkeypatch.setattr(
        server,
        "_project_facade_gaussian_analyze",
        lambda *args, **kwargs: pytest.fail(
            "authenticated observation must stop before parser delegation"
        ),
    )
    result = status_call(
        server,
        root,
        require_authenticated_source=True,
    )
    assert result["status"] == "running"
    assert result["intermediate_observation_status"] == "blocked"
    assert result["intermediate_observation_blockers"] == [
        "authenticated_source_required_for_project_observation"
    ]
    assert result["source_issuance_authenticated"] is False
    assert probes == []


def test_status_contract_exposes_optional_intermediate_read():
    server = load_chem_mcp_server()
    tool = server.build_tools("compute")["chem_compute_project_status"]
    assert tool.input_schema["properties"]["include_intermediate"]["default"] is True
    assert tool.input_schema["properties"]["require_authenticated_source"] == {"type": "boolean"}


def test_interim_binding_changes_with_bytes_and_cannot_inherit_old_parser(project):
    _, args, _ = project
    from project_tasks import latest_task, project_task_call, save_task_event

    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    output = {
        "status": "running",
        "intermediate_observation": True,
        "output_identity": {"OUTCAR": {"sha256": "a" * 64, "bytes": 100}},
        "output_origin": "collected",
        "parser_contract": "test.parser.v1",
    }

    @project_task_call
    def fake_project_status(values):
        return dict(output)

    first = fake_project_status({**args, "execute": True})
    assert first["analysis_id"].startswith("analysis.")
    output["output_identity"]["OUTCAR"]["sha256"] = "b" * 64
    second = fake_project_status({**args, "execute": True})
    assert first["analysis_id"] != second["analysis_id"]
    assert first["calculation_id"] == second["calculation_id"]
    assert latest_task(args)["status"] == "running"
    output.clear()
    output.update(status="running", intermediate_observation_status="unavailable")
    last = fake_project_status({**args, "execute": True})
    assert not last.get("analysis_id")
    assert not last.get("output_identity")


def test_size_guard_checks_file_before_transfer_and_rejects_directories(tmp_path):
    server = load_chem_mcp_server()
    source = tmp_path / "OUTCAR"
    source.write_bytes(b"12345")
    for limit, expected in [(5, 0), (4, 71)]:
        command = server.build_guarded_remote_transfer_source_command(
            str(source), remote_root=str(tmp_path), max_file_bytes=limit
        )
        result = subprocess.run(command, shell=True, capture_output=True, text=True)
        assert result.returncode == expected, result.stderr
    command = server.build_guarded_remote_transfer_source_command(
        str(tmp_path), remote_root=str(tmp_path), max_file_bytes=5
    )
    assert subprocess.run(command, shell=True, capture_output=True).returncode != 0
