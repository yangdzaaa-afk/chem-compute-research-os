import shlex
import subprocess

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _md_runtime_helpers import gromacs_request, load_md_engine, manifest
from chem_compute_campaign.autonomous_orchestration import (
    AutonomousResearchRequest,
    build_autonomous_research_plan,
)
from chem_compute_core.execution_mode import execution_mode_scope


def msd_request(**overrides):
    return gromacs_request(
        **{
            "operation": "analyze",
            "analysis_kind": "msd",
            "analysis_source_path": "short.xtc",
            "analysis_output_name": "msd.xvg",
            "analysis_selection": "System",
            "analysis_start_ps": 0.0,
            "analysis_end_ps": 0.1,
            "msd_restart_ps": 0.01,
            "msd_max_lag_ps": 0.06,
            "msd_fit_start_ps": 0.01,
            "msd_fit_end_ps": 0.05,
            **overrides,
        }
    )


@pytest.mark.parametrize("goal", ["Analyze trajectory MSD", "分析已有轨迹的均方位移"])
def test_default_msd_plan_schema_and_project_handoff(goal):
    scope = msd_request()
    scope.pop("operation")
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(research_question=goal, available_resources=scope)
    )
    assert plan.planning_status == "ready", plan.needs_information
    (step,) = plan.steps
    assert step.tool_name == "chem_compute_project_analyze"
    assert step.arguments["msd_fit_end_ps"] == 0.05
    assert [c.workflow_type for c in plan.route_candidates if c.execution_available] == [
        "gromacs_msd_analysis"
    ]
    server = load_chem_mcp_server()
    schema = server.build_tools("compute")[step.tool_name].input_schema
    assert not server.validate_mcp_arguments(schema, step.arguments)
    forwarded = load_mcp_module('mcp_project_md')._project_facade_md_gromacs_arguments(step.arguments, operation="analyze")
    assert forwarded["msd_max_lag_ps"] == 0.06
    assert forwarded["msd_fit_start_ps"] == 0.01


def test_msd_command_pins_scientific_flags_and_method():
    module = load_md_engine()
    result = module.md_engine_gromacs_run(msd_request())
    assert result["status"] == "planned", result
    command = shlex.split(module._gromacs_analysis_command(result["plan"]))[2]
    subprocess.run(["bash", "-n"], input=command, text=True, check=True)
    for flag in (
        "-sel",
        "-selrpos atom -seltype atom",
        "-pbc -rmpbc",
        "-tu ps",
        "-b 0.0",
        "-e 0.1",
        "-trestart 0.01",
        "-maxtau 0.06",
        "-beginfit 0.01",
        "-endfit 0.05",
    ):
        assert flag in command
    assert "| gmx" not in command
    assert result["plan"]["msd_parameters"]["profile_id"] == "gromacs.msd.atom-3d.v1"


@pytest.mark.parametrize(
    "overrides",
    [{"msd_fit_end_ps": None}, {"msd_fit_end_ps": 10.0}, {"analysis_source_path": "short.dcd"}],
)
def test_invalid_method_or_unsupported_format_never_contacts_remote(monkeypatch, overrides):
    module = load_md_engine()
    monkeypatch.setattr(module, "run_remote_process", lambda **_: pytest.fail("remote called"))
    result = module.md_engine_gromacs_run(msd_request(execute=True, **overrides))
    assert result["status"] == "BLOCK"


@pytest.mark.parametrize("version", ["2025.3", "2025.4-conda_forge"])
def test_actual_method_parameters_bound_to_analysis_and_input_identity(monkeypatch, version):
    module = load_md_engine()
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": f"CHEM_MD_MSD_VERSION {version}\n"
            + manifest("source", "tpr")
            + f"{'a' * 64} msd.xvg\n",
        },
    )
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(msd_request(execute=True))
    assert result["status"] == "ok", result
    data = result["analysis_result"]
    assert data["parser_parameters"]["msd_parameters"] == data["msd_parameters"]
    assert data["msd_parameters"]["fit_time_origin"] == "lag_from_reference"
    assert set(data["analysis_input_identity"]) == {"source", "tpr"}


def test_msd_request_without_fit_choices_has_no_executable_steps():
    scope = msd_request()
    scope.pop("msd_fit_end_ps")
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Analyze trajectory MSD", available_resources=scope
        )
    )
    assert plan.planning_status == "needs_information"
    assert "gromacs_msd_fit_end_ps_required" in plan.needs_information
    assert plan.steps == []


@pytest.mark.parametrize(
    "goal",
    [
        "Run GROMACS and analyze MSD",
        "运行 GROMACS 模拟并分析均方位移",
    ],
)
def test_new_simulation_then_msd_keeps_the_simulation(goal):
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(research_question=goal, available_resources=msd_request())
    )
    assert plan.planning_status == "ready", plan.needs_information
    assert [s.stage_kind for s in plan.steps] == [
        "prepare",
        "submit",
        "monitor",
        "collect",
        "analyze",
    ]
    assert plan.steps[-1].arguments["msd_fit_end_ps"] == 0.05


def test_rdf_and_msd_request_does_not_silently_drop_an_observable():
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Analyze trajectory RDF and MSD", available_resources=msd_request()
        )
    )
    assert plan.planning_status == "needs_information"
    assert "multiple_md_analysis_routes_required" in plan.needs_information
    assert plan.steps == []


def test_msd_goal_does_not_run_a_different_declared_observable():
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Analyze trajectory MSD",
            available_resources=msd_request(analysis_kind="rdf"),
        )
    )
    assert plan.steps == []
    assert "md_requested_observable_conflicts_with_analysis_kind" in plan.needs_information
    assert not any(c.execution_available for c in plan.route_candidates)


def test_verified_msd_plot_preserves_points_and_method_versions(tmp_path):
    import hashlib
    import json

    from chem_compute_md.msd_profile import GromacsMsdParameters
    from chem_compute_ops.workbench_projection import record_project_operation_result

    xvg = b'@ title "Mean Squared Displacement"\n@ xaxis label "Time (ps)"\n@ yaxis label "MSD (nm^2)"\n@ s0 legend "System"\n0 0\n0.01 0.0012\n0.02 0.0047\n'
    path = tmp_path / "msd.xvg"
    path.write_bytes(xvg)
    digest = hashlib.sha256(xvg).hexdigest()
    collection = {
        "collection_status": "completed",
        "artifacts": [
            {
                "name": path.name,
                "local_path": str(path),
                "remote_sha256": digest,
                "local_sha256": digest,
                "bytes": len(xvg),
            }
        ],
    }
    params = msd_request()
    msd = GromacsMsdParameters.model_validate(
        {k: params[k] for k in GromacsMsdParameters.model_fields}
    ).observation()
    previous_id = None
    for end in (0.05, 0.04):
        data = load_mcp_module('mcp_project_analysis')._project_facade_gromacs_plot_result(
            {
                "analysis_kind": "msd",
                "selection": "System",
                "msd_parameters": {**msd, "msd_fit_end_ps": end},
            },
            collection=collection,
        )
        assert "sampling_diagnostics" not in data
        assert data["plot_data"]["x_axis_label"] == "时间间隔 (ps)"
        assert data["plot_data"]["y_axis_label"] == "MSD (nm²)"
        dest = record_project_operation_result(
            project_root=tmp_path,
            task_id="msd",
            engine="md",
            action="analyze",
            result={"status": "ok", "analysis_result": data},
        )
        view = json.loads(dest.read_text())
        figure = view["figures"][-1]
        assert [[p["x"], p["y"]] for p in figure["series"][0]["points"]] == [
            [0, 0],
            [0.01, 0.0012],
            [0.02, 0.0047],
        ]
        assert figure["source_ref"]["ref_id"] == "sha256:" + digest
        findings = " ".join(view["tasks"][0]["stages"][-1]["result_note"]["findings"])
        assert "三维静态原子组" in findings and "System" in findings
        assert "参考起点间隔 0.01 ps" in findings
        assert f"拟合时间间隔 0.01 至 {end} ps" in findings
        assert "两半拟合差不是置信区间" in findings
        if previous_id:
            assert previous_id != figure["figure_id"]
            assert len(view["figures"]) == 2
        previous_id = figure["figure_id"]
    path.write_bytes(xvg + b"0.03 9\n")
    corrupt = load_mcp_module('mcp_project_analysis')._project_facade_gromacs_plot_result(
        {"analysis_kind": "msd", "msd_parameters": msd}, collection=collection
    )
    assert "plot_data" not in corrupt
    assert corrupt["output_binding_error"]


@pytest.mark.parametrize("version", ["", "2022.2", "2023.4", "2024.5", "2025.0-beta"])
def test_unsupported_or_unverified_runtime_cannot_bind_even_existing_output(monkeypatch, version):
    module = load_md_engine()
    marker = f"CHEM_MD_MSD_VERSION {version}\n" if version else ""
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": marker + manifest("source", "tpr") + f"{'a' * 64} msd.xvg\n",
        },
    )
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(msd_request(execute=True))
    assert result["status"] == "failed"
    assert "gromacs_msd_requires_stable_2025_or_newer" in result["blockers"]
    assert result["analysis_result"]["analysis_input_identity"] == {}
    assert result["retry_permitted"] is False


def test_failed_engine_diagnostics_survive_project_facade(monkeypatch, tmp_path):
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path.parent / (tmp_path.name + "-evidence")))
    from _mcp_router_helpers import router_stub_result

    server = load_chem_mcp_server()
    monkeypatch.setattr(load_mcp_module('mcp_gaussian_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kw: router_stub_result(
            server,
            kw,
            {
                "status": "failed",
                "analysis_performed": False,
                "blockers": ["gromacs_msd_requires_stable_2025_or_newer"],
                "analysis_result": {"analysis_kind": "msd", "gromacs_version": "2022.2"},
                "execution": {
                    "status": "failed",
                    "failure_class": "nonzero_exit",
                    "exit_code": 66,
                    "stderr": "Requires stable GROMACS 2025+",
                    "stdout": "CHEM_MD_MSD_VERSION 2022.2\n",
                },
            },
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kw: router_stub_result(
            server,
            kw,
            {
                "status": "failed",
                "analysis_performed": False,
                "blockers": ["gromacs_msd_requires_stable_2025_or_newer"],
                "analysis_result": {"analysis_kind": "msd", "gromacs_version": "2022.2"},
                "execution": {
                    "status": "failed",
                    "failure_class": "nonzero_exit",
                    "exit_code": 66,
                    "stderr": "Requires stable GROMACS 2025+",
                    "stdout": "CHEM_MD_MSD_VERSION 2022.2\n",
                },
            },
        ),
    )
    result = server.chem_compute_project_analyze(
        {
            **msd_request(),
            "project_root": str(tmp_path),
            "task_id": "unsupported-msd",
            "engine": "md",
            "backend": "remote",
            "execute": True,
        }
    )
    assert "gromacs_execution" in result, result
    assert result["gromacs_execution"]["exit_code"] == 66
    assert "2025+" in result["gromacs_execution"]["stderr"]
    assert result["analysis_result"]["gromacs_version"] == "2022.2"
    assert not result["execution_performed"]


def test_old_gromacs_is_stopped_by_generated_shell_before_analysis(tmp_path):
    module = load_md_engine()
    source = tmp_path / "short.xtc"
    tpr = tmp_path / "short.tpr"
    source.write_bytes(b"trajectory fixture")
    tpr.write_bytes(b"topology fixture")
    plan, blockers = module._gromacs_run_plan(msd_request(), run_id="version-refusal")
    assert not blockers
    plan.update(remote_workdir=str(tmp_path), analysis_source_path=str(source), tpr_path=str(tpr))
    command = shlex.split(module._gromacs_analysis_command(plan))[2]
    command = command.replace(module.REMOTE_PROJECT_ROOT, str(tmp_path))
    prefix = """module() { :; }
readlink() { printf '%s\\n' "${@: -1}"; }
gmx_mpi() {
  if [ "$1" = "--version" ]; then printf 'GROMACS version: 2022.2\\n';
  else printf 'ANALYSIS_MUST_NOT_START\\n'; exit 99; fi
}
"""
    completed = subprocess.run(["bash", "-c", prefix + command], text=True, capture_output=True)
    assert completed.returncode == 66, completed.stderr
    assert "CHEM_MD_MSD_VERSION 2022.2\n" in completed.stdout
    assert "ANALYSIS_MUST_NOT_START" not in completed.stdout
    assert "stable GROMACS 2025+" in completed.stderr
    assert not (tmp_path / "msd.xvg").exists()


@pytest.mark.parametrize("version", ["2025.3", "2025.4-conda_forge"])
def test_supported_runtime_passes_shell_version_guard_before_msd(tmp_path, version):
    module = load_md_engine()
    source = tmp_path / "short.xtc"
    tpr = tmp_path / "short.tpr"
    source.write_bytes(b"trajectory fixture")
    tpr.write_bytes(b"topology fixture")
    plan, blockers = module._gromacs_run_plan(msd_request(), run_id="supported-version")
    assert not blockers
    plan.update(remote_workdir=str(tmp_path), analysis_source_path=str(source), tpr_path=str(tpr))
    command = shlex.split(module._gromacs_analysis_command(plan))[2]
    command = command.replace(module.REMOTE_PROJECT_ROOT, str(tmp_path))
    # Test command admission without touching real data or requiring GNU stat on macOS.
    prefix = """module() { :; }
readlink() { printf '%s\\n' "${@: -1}"; }
stat() { printf '12\\n'; }
gmx_mpi() {
  if [ "$1" = "--version" ]; then printf 'GROMACS version: VERSION\\n';
  else printf 'SUPPORTED_ANALYSIS_REACHED\\n'; exit 99; fi
}
""".replace("VERSION", version)
    completed = subprocess.run(["bash", "-c", prefix + command], text=True, capture_output=True)
    assert completed.returncode == 99, completed.stderr
    assert "SUPPORTED_ANALYSIS_REACHED" in completed.stdout


def test_private_runtime_reaches_planner_schema_facade_and_engine():
    module = load_md_engine()
    prefix = module.REMOTE_PROJECT_ROOT + "/private-gromacs"
    scope = msd_request(module=None, executable="gmx", runtime_prefix=prefix)
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="分析已有轨迹的均方位移", available_resources=scope
        )
    )
    assert plan.planning_status == "ready"
    (step,) = plan.steps
    assert step.arguments["runtime_prefix"] == prefix
    server = load_chem_mcp_server()
    assert not server.validate_mcp_arguments(
        server.build_tools("compute")[step.tool_name].input_schema, step.arguments
    )
    forwarded = load_mcp_module('mcp_project_md')._project_facade_md_gromacs_arguments(step.arguments, operation="analyze")
    assert forwarded["runtime_prefix"] == prefix
    result = module.md_engine_gromacs_run(forwarded)
    assert result["status"] == "planned"
    command = shlex.split(module._gromacs_analysis_command(result["plan"]))[2]
    subprocess.run(["bash", "-n"], input=command, text=True, check=True)
    assert "module load" not in command
    assert "resolved_runtime" in command and "resolved_executable" in command
    assert '"$resolved_executable" msd' in command
    assert "CHEM_MD_MSD_VERSION" in command


@pytest.mark.parametrize(
    "prefix,module_name,operation,blocker",
    [
        ("relative/env", None, "analyze", "gromacs_runtime_prefix_invalid"),
        ("/etc", None, "analyze", "remote_path_outside_configured_root"),
        ("/tmp/../env", None, "analyze", "gromacs_runtime_prefix_invalid"),
        ("/tmp/env\ntrue", None, "analyze", "gromacs_runtime_prefix_invalid"),
        ("/tmp/env\n", None, "analyze", "gromacs_runtime_prefix_invalid"),
        ("", None, "analyze", "gromacs_runtime_prefix_invalid"),
        (False, None, "analyze", "gromacs_runtime_prefix_invalid"),
        ("IN_SCOPE", "GROMACS/2022", "analyze", "gromacs_runtime_module_conflict"),
        ("IN_SCOPE", None, "submit", "gromacs_runtime_prefix_analysis_only"),
    ],
)
def test_private_runtime_invalid_scope_never_contacts_remote(
    monkeypatch, prefix, module_name, operation, blocker
):
    module = load_md_engine()
    if prefix == "IN_SCOPE":
        prefix = module.REMOTE_PROJECT_ROOT + "/private-gromacs"
    monkeypatch.setattr(module, "run_remote_process", lambda **_: pytest.fail("remote called"))
    result = module.md_engine_gromacs_run(
        msd_request(runtime_prefix=prefix, module=module_name, operation=operation, execute=True)
    )
    assert result["status"] == "BLOCK", result
    assert blocker in result["blockers"]


@pytest.mark.parametrize("escape", ["prefix", "bin", "binary"])
def test_private_runtime_symlink_escape_stops_before_executable(tmp_path, monkeypatch, escape):
    module = load_md_engine()
    root = tmp_path / "project"
    workdir = root / "run"
    workdir.mkdir(parents=True)
    outside = tmp_path / "outside"
    (outside / "bin").mkdir(parents=True)
    sentinel = tmp_path / "executed"
    binary = outside / "bin/gmx"
    binary.write_text(f"#!/bin/sh\ntouch {shlex.quote(str(sentinel))}\n")
    binary.chmod(0o700)
    prefix = root / "runtime"
    if escape == "prefix":
        prefix.symlink_to(outside, target_is_directory=True)
    elif escape == "bin":
        prefix.mkdir()
        (prefix / "bin").symlink_to(outside / "bin", target_is_directory=True)
    else:
        (prefix / "bin").mkdir(parents=True)
        (prefix / "bin/gmx").symlink_to(binary)
    (workdir / "short.xtc").write_bytes(b"fixture")
    monkeypatch.setattr("chem_compute_md.gromacs_request_plan.REMOTE_PROJECT_ROOT", str(root))
    from chem_mcp_shared import remote_read_path_blocker

    monkeypatch.setattr(
        "chem_compute_md.gromacs_request_plan.remote_read_path_blocker",
        lambda path, **_: remote_read_path_blocker(path, remote_root=str(root)),
    )
    result = module.md_engine_gromacs_run(
        msd_request(
            remote_workdir=str(workdir), runtime_prefix=str(prefix), module=None, executable="gmx"
        )
    )
    assert result["status"] == "planned", result
    command = shlex.split(module._gromacs_analysis_command(result["plan"]))[2]
    completed = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    assert completed.returncode == 64, completed.stderr
    assert not sentinel.exists()
    assert not (workdir / "msd.xvg").exists()


def test_private_runtime_path_is_quoted_and_old_version_is_still_rejected(tmp_path, monkeypatch):
    module = load_md_engine()
    root = tmp_path / "project"
    workdir = root / "run"
    workdir.mkdir(parents=True)
    # The shell-looking directory name must remain literal data.
    prefix = root / "runtime $(touch INJECTED) 'env'"
    (prefix / "bin").mkdir(parents=True)
    binary = prefix / "bin/gmx"
    binary.write_text("#!/bin/sh\nprintf 'GROMACS version: 2022.2\\n'\n")
    binary.chmod(0o700)
    (workdir / "short.xtc").write_bytes(b"fixture")
    from chem_mcp_shared import remote_read_path_blocker

    monkeypatch.setattr("chem_compute_md.gromacs_request_plan.REMOTE_PROJECT_ROOT", str(root))
    monkeypatch.setattr(
        "chem_compute_md.gromacs_request_plan.remote_read_path_blocker",
        lambda path, **_: remote_read_path_blocker(path, remote_root=str(root)),
    )
    result = module.md_engine_gromacs_run(
        msd_request(remote_workdir=str(workdir), runtime_prefix=str(prefix), module=None)
    )
    assert result["status"] == "planned", result
    assert result["plan"]["executable"] == "gmx"
    command = shlex.split(module._gromacs_analysis_command(result["plan"]))[2]
    completed = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    assert completed.returncode == 66, completed.stderr
    assert "CHEM_MD_MSD_VERSION 2022.2" in completed.stdout
    assert not (workdir / "INJECTED").exists()
    assert not (workdir / "msd.xvg").exists()
