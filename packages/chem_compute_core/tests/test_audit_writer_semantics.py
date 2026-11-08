from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from chem_compute_core.file_output import write_new_text
from test_project_mcp_router import load_chem_mcp_server


def test_exclusive_writer_preserves_existing_and_dangling_symlinks(tmp_path):
    path = tmp_path / "data.json"
    with ThreadPoolExecutor(max_workers=8) as executor:

        def attempt(i):
            try:
                write_new_text(path, str(i))
                return True
            except FileExistsError:
                return False

        assert sum(executor.map(attempt, range(20))) == 1
    original = path.read_bytes()
    with pytest.raises(FileExistsError):
        write_new_text(path, "replacement")
    assert path.read_bytes() == original
    link = tmp_path / "link"
    link.symlink_to(tmp_path / "missing")
    with pytest.raises(FileExistsError):
        write_new_text(link, "replacement")
    assert not (tmp_path / "missing").exists()


@pytest.mark.parametrize(
    "module,handler,args",
    [
        ("ml_train", "ml_train_create_run_manifest", {"run_name": "run"}),
        ("report_render", "report_render_bundle_manifest", {"files": []}),
        ("qc_workflow", "qc_workflow_manifest_create", {}),
    ],
)
def test_direct_manifest_writers_do_not_replace_existing(tmp_path, module, handler, args):
    load_chem_mcp_server()
    import importlib

    implementation = importlib.import_module("servers." + module)
    path = tmp_path / "manifest.json"
    path.write_text("original")
    with pytest.raises(FileExistsError):
        getattr(implementation, handler)(
            {"output_path": str(path), "manifest_path": str(path), **args}
        )
    assert path.read_text() == "original"


def test_gaussian_input_direct_write_does_not_replace_existing(tmp_path):
    from chem_compute_gaussian.toolkit import write_gaussian_input

    path = tmp_path / "input.gjf"
    path.write_text("original")
    with pytest.raises(FileExistsError):
        write_gaussian_input("sp", {"output_path": str(path), "coordinates": "H 0 0 0"})
    assert path.read_text() == "original"


@pytest.mark.parametrize(
    "record",
    [
        [],
        None,
        {"evidence_id": "", "source": {}, "result_type": False, "qualification_boundary": None},
    ],
)
def test_evidence_shape_invalid_and_never_scientifically_qualified(record):
    load_chem_mcp_server()
    from servers.knowledge_claim import knowledge_claim_validate_evidence_record

    if record is None:
        record = {"evidence_id": None}
    result = knowledge_claim_validate_evidence_record({"record": record})
    assert result["status"] == "invalid"
    assert result["scientifically_qualified"] is False
    assert result["validation_scope"] == "schema_only"


def test_advisor_states_actual_heuristic_scope_and_rejects_bad_resources():
    load_chem_mcp_server()
    from servers.method_advisor import method_advisor_recommend_basis, method_advisor_resource_risk

    result = method_advisor_recommend_basis({"elements": ["H", "Cu"]})
    assert not result["recommendations"] and not result["method_suitability_verified"]
    assert result["assessment_scope"] == "common_element_list_heuristic_only"
    assert (
        method_advisor_resource_risk({"atom_count": 3, "memory_gb": float("nan")})["status"]
        == "BLOCK"
    )
    result = method_advisor_resource_risk({"atom_count": 3})
    assert result["score_units"] == "arbitrary" and not result["runtime_estimated"]


def test_router_publishes_exclusively_when_destination_appears_during_render(tmp_path):
    load_chem_mcp_server()
    from daily_execution import call_with_output_guard

    destination = tmp_path / "plot.png"

    def renderer(arguments):
        Path(arguments["output_path"]).write_bytes(b"new-render")
        destination.write_bytes(b"concurrent-owner")
        return {"status": "completed", "output_path": arguments["output_path"]}

    result = call_with_output_guard(renderer, {"output_path": str(destination)})
    assert result["blockers"] == ["local_output_exists"]
    assert destination.read_bytes() == b"concurrent-owner"
    assert Path(result["staged_output"]).read_bytes() == b"new-render"


def test_router_success_remaps_published_paths(tmp_path):
    load_chem_mcp_server()
    from daily_execution import call_with_output_guard

    destination = tmp_path / "report.html"

    def renderer(arguments):
        Path(arguments["output_path"]).write_text("result")
        return {
            "status": "completed",
            "output_path": arguments["output_path"],
            "output_refs": [arguments["output_path"]],
        }

    result = call_with_output_guard(renderer, {"output_path": str(destination)})
    assert result["output_path"] == str(destination)
    assert result["output_refs"] == [str(destination)]
    assert destination.read_text() == "result"
    assert result["output_receipt"]["status"] == "materialized"
    assert result["output_receipt"]["materialized_output_path"] == str(destination)
    assert result["output_receipt"]["byte_size"] == len("result")


def test_router_success_remaps_resolved_staging_aliases(tmp_path):
    load_chem_mcp_server()
    from daily_execution import call_with_output_guard

    destination = tmp_path / "claim.json"

    def renderer(arguments):
        staged = Path(arguments["output_path"])
        staged.write_text("result")
        resolved = str(staged.resolve())
        return {
            "status": "ok",
            "packet_path": resolved,
            "output_refs": [resolved],
        }

    result = call_with_output_guard(renderer, {"output_path": str(destination)})
    assert result["packet_path"] == str(destination)
    assert result["output_refs"] == [str(destination)]
    assert destination.read_text() == "result"


def test_router_falls_back_to_exclusive_copy_when_hard_links_are_unavailable(
    tmp_path, monkeypatch
):
    load_chem_mcp_server()
    from daily_execution import call_with_output_guard

    destination = tmp_path / "plot.png"
    import daily_execution

    original_link = daily_execution.os.link

    def unsupported_link(*args, **kwargs):
        raise OSError(45, "Operation not supported")

    monkeypatch.setattr(daily_execution.os, "link", unsupported_link)

    def renderer(arguments):
        Path(arguments["output_path"]).write_bytes(b"new-render")
        return {"status": "completed", "output_path": arguments["output_path"]}

    result = call_with_output_guard(renderer, {"output_path": str(destination)})
    assert result["status"] == "completed"
    assert destination.read_bytes() == b"new-render"
    assert result["output_receipt"]["publication_method"] == "exclusive_copy"
    assert not any(path.name.startswith(".chem-output-") for path in tmp_path.iterdir())
    monkeypatch.setattr(daily_execution.os, "link", original_link)


def test_direct_qc_manifest_rejects_dangling_symlink(tmp_path):
    load_chem_mcp_server()
    from servers.qc_workflow import qc_workflow_manifest_create

    link = tmp_path / "manifest.json"
    missing = tmp_path / "missing.json"
    link.symlink_to(missing)
    with pytest.raises(FileExistsError):
        qc_workflow_manifest_create({"manifest_path": str(link), "tasks": []})
    assert not missing.exists()


def test_ase_direct_writer_cannot_clobber_racing_target(tmp_path):
    load_chem_mcp_server()
    import sys
    from types import ModuleType
    from unittest.mock import patch

    from servers.structure import _ASE_EXCLUSIVE_WRITE

    destination = tmp_path / "POSCAR"

    def fake_write(staged, atoms, **kwargs):
        Path(staged).write_text("new")
        destination.write_text("concurrent-owner")

    ase = ModuleType("ase")
    io = ModuleType("ase.io")
    io.write = fake_write
    with patch.dict(sys.modules, {"ase": ase, "ase.io": io}):
        namespace = {}
        exec(_ASE_EXCLUSIVE_WRITE, namespace)
        with pytest.raises(FileExistsError):
            namespace["write"](destination, None)
    assert destination.read_text() == "concurrent-owner"
