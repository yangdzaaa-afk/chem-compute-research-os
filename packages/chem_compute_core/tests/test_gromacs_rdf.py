import shlex
import subprocess

import pytest
from _mcp_router_helpers import load_mcp_module
from chem_compute_core.execution_mode import execution_mode_scope
from test_md_engine_gromacs import gromacs_request, load_md_engine


def rdf_request(**updates):
    data = gromacs_request(
        operation="analyze",
        analysis_kind="rdf",
        analysis_source_path="nvt.xtc",
        analysis_output_name="oxygen-rdf.xvg",
        analysis_selection="Water",
        analysis_reference="Oxygen",
        rdf_bin_width_nm=0.01,
        rdf_max_radius_nm=0.5,
        analysis_start_ps=0.0,
        analysis_end_ps=1.0,
        rdf_use_exclusions=True,
    )
    data.update(updates)
    return data


def test_rdf_plan_and_command_use_official_normalization_and_explicit_parameters():
    m = load_md_engine()
    plan, blockers = m._gromacs_run_plan(rdf_request(), run_id="rdf")
    assert not blockers
    command = shlex.split(m._gromacs_analysis_command(plan))[2]
    subprocess.run(["bash", "-n"], input=command, text=True, check=True)
    assert " rdf " in command and "-norm rdf" in command
    assert "-ref" in command and "Oxygen" in command and "-sel" in command
    assert "-bin 0.01" in command and "-rmax 0.5" in command
    assert "-b 0.0" in command and "-e 1.0" in command and "-tu ps" in command
    assert "-pbc" in command and "-rmpbc" in command and "-excl" in command
    assert "resolved_tpr=" in command
    assert 'cmp -s -- "$analysis_output"' in command and 'mv -n -- "$analysis_output"' in command
    assert plan["rdf_parameters"]["profile_id"] == "gromacs.rdf.atom-pair.v1"


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("analysis_reference", None),
        ("rdf_use_exclusions", None),
        ("rdf_bin_width_nm", True),
        ("rdf_max_radius_nm", float("inf")),
        ("analysis_end_ps", -1),
        ("tpr_path", None),
        ("tpr_path", "coordinates.gro"),
        ("analysis_selection", 'group "Water"; group System'),
        ("rdf_bin_width_nm", 0),
        ("analysis_reference", "$(id)"),
        ("analysis_source_path", "data.edr"),
    ],
)
def test_invalid_rdf_does_not_contact_remote(monkeypatch, field, bad):
    m = load_md_engine()
    monkeypatch.setattr(m, "run_remote_process", lambda **_: pytest.fail("remote called"))
    result = m.md_engine_gromacs_run(rdf_request(execute=True, **{field: bad}))
    assert result["status"] == "BLOCK" and result["blockers"]


def test_controlled_rdf_authorization_includes_actual_tpr(monkeypatch):
    m = load_md_engine()
    seen = {}
    monkeypatch.setattr(
        m,
        "validate_authorization_ticket_scope",
        lambda **kw: seen.update(kw) or {"status": "authorized"},
    )
    plan, blockers = m._gromacs_run_plan(rdf_request(), run_id="rdf")
    assert not blockers
    with execution_mode_scope("controlled"):
        m._gromacs_authorization(
            {"authorization_ticket_path": "ticket"}, plan=plan, operation="analyze"
        )
    assert plan["tpr_path"] in seen["remote_paths"]


def test_rdf_research_plans_analyze_existing_trajectory_and_match_public_schema(tmp_path):
    from _mcp_router_helpers import load_chem_mcp_server
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        build_autonomous_research_plan,
    )

    scope = rdf_request(project_root=str(tmp_path), run_id="rdf-existing")
    scope.pop("operation")
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Analyze trajectory RDF",
            available_resources=scope,
            execute_requested=True,
        )
    )
    assert plan.planning_status == "ready", plan.needs_information
    assert len(plan.steps) == 1
    step = plan.steps[0]
    assert step.tool_name == "chem_compute_project_analyze"
    assert step.arguments["analysis_source_path"] == "nvt.xtc"
    assert step.arguments["tpr_path"] == "md.tpr"
    assert step.arguments["rdf_use_exclusions"] is True
    assert not step.depends_on
    assert [r.workflow_type for r in plan.route_candidates if r.execution_available] == [
        "gromacs_rdf_analysis"
    ]
    server = load_chem_mcp_server()
    schema = server.build_tools("compute")[step.tool_name].input_schema
    assert not server.validate_mcp_arguments(schema, step.arguments)
    for key in (
        "analysis_reference",
        "analysis_selection",
        "analysis_end_ps",
        "rdf_use_exclusions",
        "tpr_path",
        "analysis_source_path",
    ):
        incomplete = dict(scope)
        incomplete.pop(key)
        preview = build_autonomous_research_plan(
            AutonomousResearchRequest(
                research_question="Analyze trajectory RDF",
                available_resources=incomplete,
            )
        )
        assert preview.steps == [] and preview.planning_status == "needs_information"


def test_prepared_simulation_forwards_rdf_choices_to_analysis_only():
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        build_autonomous_research_plan,
    )

    scope = rdf_request()
    scope.pop("operation")
    plan = build_autonomous_research_plan(
        AutonomousResearchRequest(
            research_question="Run classical molecular dynamics with GROMACS",
            available_resources=scope,
        )
    )
    assert plan.planning_status == "ready"
    assert len(plan.steps) == 5
    assert plan.steps[-1].arguments["analysis_reference"] == "Oxygen"
    assert plan.steps[-1].arguments["rdf_bin_width_nm"] == 0.01
    assert all("rdf_bin_width_nm" not in s.arguments for s in plan.steps[:-1])


@pytest.mark.parametrize("corrupt_transfer", [False, True])
def test_nested_rdf_facade_collects_bound_curve_and_explains_model(
    monkeypatch, tmp_path, corrupt_transfer
):
    import hashlib
    import json
    from pathlib import Path

    from _mcp_router_helpers import load_chem_mcp_server, router_stub_result
    from chem_compute_md.rdf_profile import GromacsRdfParameters

    server = load_chem_mcp_server()
    xvg = b'@ title "Radial distribution"\n@ xaxis label "r (nm)"\n@ yaxis label "g(r)"\n@ s0 legend "O-O"\n0 0\n0.01 1.25\n'
    digest = hashlib.sha256(xvg).hexdigest()
    params = rdf_request()
    rdf = GromacsRdfParameters.model_validate(
        {k: params[k] for k in GromacsRdfParameters.model_fields}
    ).observation()
    monkeypatch.setattr(load_mcp_module('mcp_gaussian_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(load_mcp_module('mcp_project_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(load_mcp_module('mcp_vaspkit_analysis'), "_project_facade_remote_lease_block", lambda *a, **kw: None)
    monkeypatch.setattr(
        load_mcp_module('mcp_gaussian_analysis'),
        "issue_project_operation_ticket",
        lambda *a, **kw: {"status": "authorized", "ticket_path": str(tmp_path / "internal.yaml")},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_analysis'),
        "issue_project_operation_ticket",
        lambda *a, **kw: {"status": "authorized", "ticket_path": str(tmp_path / "internal.yaml")},
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_vasp_analysis'),
        "issue_project_operation_ticket",
        lambda *a, **kw: {"status": "authorized", "ticket_path": str(tmp_path / "internal.yaml")},
    )
    calls = []

    def delegate(**kwargs):
        calls.append(kwargs)
        return router_stub_result(
            server,
            kwargs,
            {
                "status": "ok",
                "operation": "analyze",
                "artifact_manifest": {
                    "expected": ["oxygen-rdf.xvg"],
                    "missing": [],
                    "present": [
                        {
                            "name": "oxygen-rdf.xvg",
                            "remote_path": "/home/gengzi/yzw/md/task-1/oxygen-rdf.xvg",
                            "remote_sha256": digest,
                        }
                    ],
                },
                "analysis_result": {
                    "analysis_kind": "rdf",
                    "selection": "Water",
                    "rdf_parameters": rdf,
                    "observations": ["rdf_xvg_generated"],
                },
            },
        )

    def transfer(args):
        dest = Path(args["local_path"])
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(xvg + (b"0.02 9\n" if corrupt_transfer else b""))
        return {"status": "completed", "local_path": str(dest)}

    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_results'), "remote_transfer_get", transfer)
    nested = {k: v for k, v in params.items() if k.startswith(("analysis_", "rdf_"))}
    result = server.chem_compute_project_analyze(
        {
            "project_root": str(tmp_path),
            "task_id": "existing-rdf",
            "engine": "md",
            "backend": "remote",
            "target": "yzw-cluster",
            "remote_workdir": "/home/gengzi/yzw/md/task-1",
            "tpr_path": "md.tpr",
            "analyze_arguments": nested,
            "local_dir": "04_分析/rdf",
            "execute": True,
        }
    )
    assert calls[0]["arguments"]["analysis_reference"] == "Oxygen"
    assert calls[0]["arguments"]["rdf_use_exclusions"] is True
    view = json.loads((tmp_path / ".chem-compute/workbench/projection.json").read_text())
    if corrupt_transfer:
        assert not view["figures"]
        assert result["gromacs_analysis"]["collection_status"] != "completed"
    else:
        fig = view["figures"][0]
        assert fig["figure_type"] == "rdf"
        assert fig["x_axis_label"] == "r (nm)" and fig["y_axis_label"] == "g(r)"
        assert fig["source_ref"]["ref_id"] == "sha256:" + digest
        assert [[p["x"], p["y"]] for p in fig["series"][0]["points"]] == [[0, 0], [0.01, 1.25]]
        findings = str(view["tasks"][0]["stages"][-1]["result_note"]["findings"])
        assert "球壳" in findings and "Oxygen" in findings and "薄层" in findings
        assert result["analysis_feedback"]["publication_ready"] is False
