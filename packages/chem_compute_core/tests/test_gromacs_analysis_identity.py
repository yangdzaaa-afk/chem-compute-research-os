import pytest
from chem_compute_core.execution_mode import execution_mode_scope
from test_gromacs_rdf import rdf_request
from test_md_engine_gromacs import load_md_engine


def manifest(*roles):
    return "".join(
        f"CHEM_MD_INPUT {phase} {role} {'b' * 64} 12\n"
        for phase in ("before", "after")
        for role in roles
    )


@pytest.mark.parametrize("bad", ["", "missing", "changed", "duplicate", "size", "unknown"])
def test_output_without_complete_stable_inputs_is_not_success(monkeypatch, bad):
    module = load_md_engine()
    text = manifest("source", "tpr")
    if bad == "":
        text = ""
    elif bad == "missing":
        text = manifest("source")
    elif bad == "changed":
        text = text.replace(f"after source {'b' * 64}", f"after source {'c' * 64}")
    elif bad == "duplicate":
        text += text.splitlines()[0] + "\n"
    elif bad == "size":
        text = text.replace("after tpr " + "b" * 64 + " 12", "after tpr " + "b" * 64 + " -1")
    else:
        text += manifest("other")
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {"status": "completed", "stdout": text + f"{'a' * 64} oxygen-rdf.xvg\n"},
    )
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(rdf_request(execute=True))
    assert result["status"] == "failed"
    assert "gromacs_analysis_input_identity_unverified" in result["blockers"]
    assert not result["analysis_performed"] and result["retry_permitted"] is False


def test_stable_inputs_bind_roles_and_actual_method(monkeypatch):
    module = load_md_engine()
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "completed",
            "stdout": manifest("source", "tpr", "index") + f"{'a' * 64} oxygen-rdf.xvg\n",
        },
    )
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(
            rdf_request(execute=True, analysis_index_path="groups.ndx")
        )
    assert result["status"] == "ok"
    assert set(result["analysis_result"]["analysis_input_identity"]) == {"source", "tpr", "index"}
    assert result["analysis_result"]["parser_parameters"]["input_files"] == {
        "source": "nvt.xtc",
        "tpr": "md.tpr",
        "index": "groups.ndx",
    }
    assert (
        result["analysis_result"]["parser_parameters"]["rdf_parameters"]["rdf_use_exclusions"]
        is True
    )


def test_failed_process_cannot_bind_complete_input_manifest(monkeypatch):
    module = load_md_engine()
    monkeypatch.setattr(
        module,
        "run_remote_process",
        lambda **_: {
            "status": "failed",
            "stdout": manifest("source", "tpr") + f"{'a' * 64} oxygen-rdf.xvg\n",
        },
    )
    with execution_mode_scope("assist"):
        result = module.md_engine_gromacs_run(rdf_request(execute=True))
    assert result["status"] == "failed"
    assert result["analysis_result"]["analysis_input_identity"] == {}
    assert result["retry_permitted"] is False


pytest_plugins = ["test_daily_project_flow"]


def test_energy_analysis_does_not_silently_accept_unused_index(monkeypatch):
    from test_md_engine_gromacs import gromacs_request

    module = load_md_engine()
    monkeypatch.setattr(module, "run_remote_process", lambda **_: pytest.fail("remote called"))
    result = module.md_engine_gromacs_run(
        gromacs_request(
            operation="analyze",
            analysis_kind="energy",
            analysis_source_path="data.edr",
            analysis_output_name="out.xvg",
            analysis_selection="Potential",
            analysis_index_path="groups.ndx",
            execute=True,
        )
    )
    assert "gromacs_energy_index_not_supported" in result["blockers"]


def test_analysis_identity_includes_inputs_and_options_without_changing_calculation(project):
    _, args, _ = project
    from project_tasks import latest_task, read_task_authority, save_task_event

    base = {
        "status": "ok",
        "output_identity": {"result.xvg": {"sha256": "a" * 64, "bytes": 12}},
        "output_origin": "collected",
        "parser_contract": "chem.compute.md.xvg.v1",
    }
    ids = []
    for digest, selection in (("b", "Water"), ("c", "Water"), ("c", "Oxygen")):
        data = {
            **base,
            "analysis_input_identity": {"source": {"sha256": digest * 64, "bytes": 12}},
            "parser_parameters": {"selection": selection},
        }
        save_task_event(args, action="analyze", result=data)
        record = latest_task(args)
        ids.append(record["analysis_id"])
        assert (
            record["calculation_id"] is None
        )  # Imported analysis cannot invent a simulation identity.
        assert (
            read_task_authority(args)["payload"]["analysis_input_identity"]
            == data["analysis_input_identity"]
        )
        assert record["parser_parameters"] == data["parser_parameters"]
    assert len(set(ids)) == 3
    save_task_event(args, action="analyze", result={**base, "output_identity": {}})
    assert latest_task(args)["analysis_input_identity"] == {}
    assert latest_task(args)["analysis_id"] is None
