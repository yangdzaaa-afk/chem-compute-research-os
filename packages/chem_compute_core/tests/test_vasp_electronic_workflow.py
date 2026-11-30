"""Real parsers/authority/projection; scheduler and transport are explicit local test doubles."""

import json
from pathlib import Path

from _mcp_router_helpers import load_mcp_module
from chem_compute_ops.workbench_projection import workbench_projection_path

pytest_plugins = ["test_daily_project_flow"]
HEADER = " N E dE d eps ncg rms rms(c)\n"


def test_observation_before_first_ionic_step_is_running_and_replaced_with_new_bytes(
    project, monkeypatch
):
    server, args, _ = project
    from project_tasks import latest_task, save_task_event

    root = Path(args["project_root"])
    source = root / "observed"
    source.mkdir()
    log = source / "OSZICAR"
    log.write_text(HEADER + "DAV: 1 -12.1 -1.2 -0.3 16 0.2\n")
    save_task_event(args, action="submit", result={"status": "submitted", "job_id": "123"})
    monkeypatch.setattr(
        load_mcp_module('mcp_project_observation'),
        "chem_compute_real_run_status",
        lambda _: {
            "status": "observed",
            "scheduler_terminal_confirmed": False,
            "scheduler_observation": {"status": "running", "terminal_confirmed": False},
        },
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis_ports'),
        "resolve_remote_transfer_source",
        lambda target, path, **kw: (
            {"status": "completed", "path": path}
            if path.endswith("OSZICAR")
            else {"status": "failed"}
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_observation'),
        "resolve_remote_transfer_source",
        lambda target, path, **kw: (
            {"status": "completed", "path": path}
            if path.endswith("OSZICAR")
            else {"status": "failed"}
        ),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_transfer'),
        "resolve_remote_transfer_source",
        lambda target, path, **kw: (
            {"status": "completed", "path": path}
            if path.endswith("OSZICAR")
            else {"status": "failed"}
        ),
    )
    original = load_mcp_module('mcp_project_analysis_ports')._project_facade_vasp_analyze

    def local_snapshot(options, **kwargs):
        local_options = dict(options)
        # Transport is substituted locally; do not pass the remote destination
        # through the local project-scope validator.
        local_options.pop("remote_workdir", None)
        local_options.pop("remote_root", None)
        return original(
            {**local_options, "vasp_output_dir": str(source), "backend": "local"},
            **{**kwargs, "backend": "local"},
        )

    monkeypatch.setattr(load_mcp_module('mcp_project_observation'), "_project_facade_vasp_analyze", local_snapshot)
    values = {
        **args,
        "engine": "vasp",
        "backend": "remote",
        "job_ids": ["123"],
        "execute": True,
        "include_intermediate": True,
        "execution_mode": "assist",
    }
    first = server.chem_compute_project_status(values)
    assert first["status"] == "running" and first.get("intermediate_observation") is True, (
        json.dumps(first, ensure_ascii=False)
    )
    assert first["scheduler_terminal_confirmed"] is False
    assert first["parser_contract"] == "chem.compute.vasp.output.v2"
    assert first["parser_parameters"]["electronic_history_parser"]["upstream_versions"][
        "pymatgen-core"
    ]
    assert first["analysis_result"]["oszicar_summary"]["ionic_steps"] == []
    view = json.loads(workbench_projection_path(root).read_text())
    energy = next(f for f in view["figures"] if "电子自洽电子能量" in f["title"])
    assert energy["series"][0]["points"][0]["y"] == -12.1
    log.write_text(log.read_text() + "DAV: 2 -12.15 -0.05 -0.02 8 0.01 0.001\n")
    second = server.chem_compute_project_status(values)
    assert second["analysis_id"] != first["analysis_id"]
    assert second["calculation_id"] == first["calculation_id"]
    assert latest_task(args)["status"] == "running"
    assert second["can_promote_to_success"] is False
    view = json.loads(workbench_projection_path(root).read_text())
    current = next(
        f
        for f in view["figures"]
        if f["figure_id"] == energy["figure_id"] and f["analysis_id"] == second["analysis_id"]
    )
    assert [p["y"] for p in current["series"][0]["points"]] == [-12.1, -12.15]


def test_optional_history_failure_does_not_break_existing_ionic_parser(project, monkeypatch):
    from _mcp_test_helpers import import_vasp_server

    vasp = import_vasp_server()
    path = Path(project[1]["project_root"]) / "OSZICAR"
    path.write_text(" 1 F= -12.3 E0= -12.2 d E = -0.1\n")
    result = vasp.vasp_parse_oszicar({"path": str(path)})
    assert result["status"] == "ok" and result["ionic_steps"][0]["free_energy"] == -12.3
    assert result["electronic_history"]["status"] == "unavailable"
    assert result["electronic_history"]["reason"].startswith("vasp_electronic_")
    assert "modeling_dependency" not in result["electronic_history"]["reason"]
