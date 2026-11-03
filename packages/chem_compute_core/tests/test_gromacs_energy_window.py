"""Energy analyses execute and retain only explicitly selected time bounds."""

import shlex
import subprocess

import pytest
from chem_compute_core.execution_mode import execution_mode_scope
from test_gromacs_analysis_identity import manifest
from test_md_engine_gromacs import gromacs_request, load_md_engine
from test_project_mcp_router import load_chem_mcp_server

pytest_plugins = ["test_daily_project_flow"]

_FIELDS = ("analysis_start_ps", "analysis_end_ps")


def _request(**overrides):
    return gromacs_request(
        **{
            "operation": "analyze",
            "analysis_kind": "energy",
            "analysis_source_path": "nvt.edr",
            "analysis_output_name": "potential.xvg",
            "analysis_selection": "Potential",
            **overrides,
        }
    )


def _remote_result():
    return {
        "status": "completed",
        "stdout": manifest("source") + f"{'a' * 64} potential.xvg\n",
    }


@pytest.mark.parametrize(
    "window",
    [
        {"analysis_start_ps": 10, "analysis_end_ps": 20.5},
        {"analysis_start_ps": 0.0},
        {"analysis_start_ps": 10.5},
        {"analysis_end_ps": 20},
    ],
)
def test_explicit_energy_window_reaches_command_plan_result_and_parser_identity(
    monkeypatch, window
):
    module = load_md_engine()
    calls = []

    def remote(**kwargs):
        calls.append(kwargs)
        return _remote_result()

    monkeypatch.setattr(module, "run_remote_process", remote)
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(_request(execute=True, **window))

    assert result["status"] == "ok", result
    command = shlex.split(calls[0]["remote_command"])[2]
    subprocess.run(["bash", "-n"], input=command, text=True, check=True)
    energy = next(line for line in command.splitlines() if " energy " in line)
    for flag, field in (("-b", "analysis_start_ps"), ("-e", "analysis_end_ps")):
        if field in window:
            assert f" {flag} {window[field]}" in energy
        else:
            assert f" {flag} " not in energy
    assert " -tu " not in energy
    for container in (
        result["plan"],
        result["analysis_result"],
        result["analysis_result"]["parser_parameters"],
    ):
        assert {field: container[field] for field in _FIELDS if field in container} == window


@pytest.mark.parametrize("field", _FIELDS)
@pytest.mark.parametrize(
    "value", [None, True, False, "10", float("nan"), float("inf"), -1, 10**400]
)
def test_invalid_explicit_energy_bound_blocks_before_remote(monkeypatch, field, value):
    module = load_md_engine()
    monkeypatch.setattr(module, "run_remote_process", lambda **_: pytest.fail("remote called"))

    result = module.md_engine_gromacs_run(_request(execute=True, **{field: value}))

    assert result["status"] == "BLOCK", result
    assert "gromacs_energy_time_window_invalid" in result["blockers"]


@pytest.mark.parametrize(
    "window",
    [
        {"analysis_end_ps": 0},
        {"analysis_start_ps": 10, "analysis_end_ps": 10},
        {"analysis_start_ps": 10, "analysis_end_ps": 9},
    ],
)
def test_empty_or_reversed_energy_window_blocks_before_remote(monkeypatch, window):
    module = load_md_engine()
    monkeypatch.setattr(module, "run_remote_process", lambda **_: pytest.fail("remote called"))

    result = module.md_engine_gromacs_run(_request(execute=True, **window))

    assert result["status"] == "BLOCK", result
    assert "gromacs_energy_time_window_invalid" in result["blockers"]


def test_energy_without_window_keeps_original_command_and_parameter_shape(monkeypatch):
    module = load_md_engine()
    monkeypatch.setattr(module, "run_remote_process", lambda **_: _remote_result())
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(_request(execute=True))

    assert result["status"] == "ok", result
    command = shlex.split(module._gromacs_analysis_command(result["plan"]))[2]
    energy = next(line for line in command.splitlines() if " energy " in line)
    assert energy == (
        r"printf '%s\n' 'Potential' | 'gmx_mpi' energy"
        " -f \"$resolved_source\" -o '/home/gengzi/yzw/md/task-1/potential.xvg' -xvg xmgrace"
    )
    for container in (
        result["plan"],
        result["analysis_result"],
        result["analysis_result"]["parser_parameters"],
    ):
        assert not set(_FIELDS).intersection(container)
    assert result["analysis_result"]["parser_parameters"] == {
        "analysis_kind": "energy",
        "selection": "Potential",
        "input_files": {"source": "nvt.edr"},
    }


@pytest.mark.parametrize("nested", [False, True])
def test_project_handoff_preserves_explicit_energy_bounds(nested):
    server = load_chem_mcp_server()
    arguments = _request(analysis_start_ps=5, analysis_end_ps=15)
    if nested:
        arguments = {"analyze_arguments": arguments}

    forwarded = server._project_facade_md_gromacs_arguments(arguments, operation="analyze")
    result = load_md_engine().md_engine_gromacs_run(forwarded)

    assert result["status"] == "planned", result
    assert result["plan"]["analysis_start_ps"] == 5
    assert result["plan"]["analysis_end_ps"] == 15


def test_same_energy_output_with_different_windows_has_different_analysis_identity(
    project, monkeypatch
):
    from project_tasks import latest_task, save_task_event

    _, args, _ = project
    module = load_md_engine()
    monkeypatch.setattr(module, "run_remote_process", lambda **_: _remote_result())
    identities = []
    for start in (0, 10):
        with execution_mode_scope("assist"):
            result = module.md_engine_gromacs_run(
                _request(execute=True, analysis_start_ps=start, analysis_end_ps=20)
            )
        assert result["status"] == "ok", result
        data = result["analysis_result"]
        save_task_event(
            args,
            action="analyze",
            result={
                "status": "ok",
                "output_identity": {"potential.xvg": {"sha256": "a" * 64, "bytes": 12}},
                "output_origin": "collected",
                "parser_contract": "chem.compute.md.xvg.v1",
                "analysis_input_identity": data["analysis_input_identity"],
                "parser_parameters": data["parser_parameters"],
            },
        )
        record = latest_task(args)
        assert record["parser_parameters"]["analysis_start_ps"] == start
        identities.append(record["analysis_id"])

    assert all(identities)
    assert identities[0] != identities[1]
