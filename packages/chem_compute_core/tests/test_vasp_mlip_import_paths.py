"""Read already transferred synthetic MLIP results without treating them as outputs."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, start_mcp_server

TOOL = "vasp_modeling_import_remote_mlip_relaxation"


@pytest.fixture
def arguments(tmp_path):
    from ase import Atoms
    from ase.io import write
    from chem_compute_vasp.modeling import LocalStructureSnapshot

    project = tmp_path / "project"
    project.mkdir()
    atoms = Atoms("Cu", positions=[[0, 0, 0]], cell=[3.61] * 3, pbc=True)
    write(project / "input.extxyz", atoms, format="extxyz")
    atoms.positions[0, 0] = 0.01
    write(project / "relaxed.extxyz", atoms, format="extxyz")
    source = LocalStructureSnapshot.from_payload(
        structure_id="synthetic.cu",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    return {
        "project_root": str(project),
        "allowed_local_root": str(project),
        "candidate_id": "candidate.synthetic",
        "source_structure": source.model_dump(mode="json"),
        "input_path": str(project / "input.extxyz"),
        "output_path": str(project / "relaxed.extxyz"),
        "model": "mace",
        "model_ref": "model.synthetic",
        "model_version": "synthetic-only",
        "model_weights_sha256": "a" * 64,
        "summary": {
            "schema_version": "yzw_mlip_relax.v1",
            "status": "executed",
            "model": "mace",
            "model_ref": "model.synthetic",
            "input": "/synthetic/remote/input.extxyz",
            "output": "/synthetic/remote/relaxed.extxyz",
            "atom_count": 1,
            "energy_ev": -1.25,
            "force_max_ev_per_ang": 0.02,
            "converged": True,
            "steps": 4,
            "cpu_only": True,
            "evidence_boundary": "synthetic summary; no model execution",
        },
    }


def _call(arguments, mode="assist"):
    return load_chem_mcp_server().chem_compute_call_tool(
        {"server": "vasp", "tool": TOOL, "execution_mode": mode, "arguments": arguments}
    )


def _files(root):
    return {
        str(path): (path.read_bytes(), path.stat().st_mtime_ns)
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize("mode", ["assist", "reproducible"])
def test_existing_result_is_read_without_staging_or_changes(arguments, mode):
    project = Path(arguments["project_root"])
    before = _files(project)
    original = copy.deepcopy(arguments)
    first = _call(arguments, mode)
    assert first["result_status"] == "ok", first
    assert first["result"]["record"]["energy_ev"] == -1.25
    assert first["result"]["qualification_ceiling"] == "engineering_validation"
    assert _call(arguments, mode)["result"] == first["result"]
    assert _files(project) == before
    assert arguments == original
    assert sorted(p.name for p in project.iterdir()) == ["input.extxyz", "relaxed.extxyz"]


@pytest.mark.parametrize("direct", [False, True])
@pytest.mark.parametrize(
    "boundary",
    [
        "missing_project",
        "repo_project",
        "outside_root",
        "relative_root",
        "parent_root",
        "linked_root",
        "missing_root",
        "root_file",
        "outside_input",
        "outside_output",
        "parent_input",
        "parent_output",
        "linked_input",
        "linked_output",
        "missing_input",
        "missing_output",
        "input_directory",
        "output_directory",
        "same_file",
    ],
)
def test_all_paths_checked_before_read(arguments, tmp_path, monkeypatch, boundary, direct):
    server = load_chem_mcp_server()
    from servers import vasp_modeling_tools as module

    project = Path(arguments["project_root"])
    outside = tmp_path / "outside"
    outside.mkdir()
    if boundary == "missing_project":
        arguments.pop("project_root")
        monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", "")
    elif boundary == "repo_project":
        arguments["project_root"] = str(Path(__file__).parents[3])
    elif boundary == "outside_root":
        arguments["allowed_local_root"] = str(outside)
    elif boundary == "relative_root":
        arguments["allowed_local_root"] = "."
    elif boundary == "parent_root":
        arguments["allowed_local_root"] = str(project / ".." / "project")
    elif boundary == "linked_root":
        (project / "alias").symlink_to(project, target_is_directory=True)
        arguments["allowed_local_root"] = str(project / "alias")
    elif boundary == "missing_root":
        arguments["allowed_local_root"] = str(project / "missing")
    elif boundary == "root_file":
        arguments["allowed_local_root"] = arguments["input_path"]
    elif boundary == "same_file":
        arguments["output_path"] = arguments["input_path"]
    else:
        field = (
            "input_path"
            if boundary.endswith("input") or boundary.startswith("input_")
            else "output_path"
        )
        original = Path(arguments[field])
        if boundary.startswith("outside_"):
            arguments[field] = str(outside / original.name)
        elif boundary.startswith("parent_"):
            arguments[field] = str(project / ".." / "project" / original.name)
        elif boundary.startswith("linked_"):
            link = project / ("link-" + original.name)
            link.symlink_to(original)
            arguments[field] = str(link)
        elif boundary.startswith("missing_"):
            arguments[field] = str(project / "missing.extxyz")
        else:
            arguments[field] = str(project)
    monkeypatch.setattr(
        module,
        "build_remote_mlip_preoptimization_record",
        lambda **kwargs: pytest.fail("domain read before all paths admitted"),
    )
    if direct:
        with pytest.raises((ValueError, OSError)):
            module.vasp_modeling_import_remote_mlip_relaxation(arguments)
    else:
        result = server.chem_compute_call_tool(
            {"server": "vasp", "tool": TOOL, "execution_mode": "assist", "arguments": arguments}
        )
        assert result["result_status"] != "ok", result


def test_relative_files_resolve_within_declared_root(arguments):
    arguments["input_path"] = "input.extxyz"
    arguments["output_path"] = "relaxed.extxyz"
    assert _call(arguments)["result_status"] == "ok"


@pytest.mark.parametrize("existing", [False, True])
def test_readonly_annotation_does_not_exempt_a_writer(tmp_path, monkeypatch, existing):
    server = load_chem_mcp_server()
    destination = tmp_path / "rendered.txt"
    if existing:
        destination.write_bytes(b"preserve")
    calls = []

    def writer(arguments):
        calls.append(arguments["output_path"])
        Path(arguments["output_path"]).write_bytes(b"rendered")
        return {"status": "ok", "output_path": arguments["output_path"]}

    tool = server.ToolSpec(
        name="vasp_fixture_writer",
        description="synthetic writer; annotations cannot override write protection",
        input_schema=server.object_schema(
            {"output_path": {"type": "string"}, "project_root": {"type": "string"}}
        ),
        handler=writer,
        annotations={"readOnlyHint": True},
    )
    monkeypatch.setattr(load_mcp_module('mcp_router_call'), "build_tools", lambda name: {tool.name: tool})
    result = server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "execution_mode": "assist",
            "arguments": {"project_root": str(tmp_path), "output_path": str(destination)},
        }
    )
    if existing:
        assert result["result"]["blockers"] == ["local_output_exists"]
        assert calls == []
        assert destination.read_bytes() == b"preserve"
    else:
        assert result["result_status"] == "ok", result
        assert calls != [str(destination)]  # Existing complete staging/publish path remains.
        assert len(calls) == 1
        assert result["result"]["output_path"] == str(destination)
        assert destination.read_bytes() == b"rendered"
    assert list(tmp_path.iterdir()) == [destination]


@pytest.mark.parametrize("drift", ["model", "atom_count", "structure", "hash"])
def test_import_keeps_existing_domain_identity_checks(arguments, drift):
    project = Path(arguments["project_root"])
    before = _files(project)
    if drift == "model":
        arguments["summary"]["model_ref"] = "different.model"
    elif drift == "atom_count":
        arguments["summary"]["atom_count"] = 2
    elif drift == "structure":
        from chem_compute_vasp.modeling import LocalStructureSnapshot

        source = {
            k: v for k, v in arguments["source_structure"].items()
            if k not in {"content_sha256", "atom_identity"}
        }
        arguments["source_structure"] = LocalStructureSnapshot.from_payload(
            **{**source, "species": ["Ni"]}
        ).model_dump(mode="json")
    else:
        arguments["source_structure"]["content_sha256"] = "b" * 64
    assert _call(arguments)["result_status"] != "ok"
    assert _files(project) == before


def test_source_protocol_imports_existing_files_and_preserves_them(arguments, tmp_path):
    project = Path(arguments["project_root"])
    before = _files(project)
    process = start_mcp_server(
        "compute",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(project),
            "CHEM_COMPUTE_EXECUTION_MODE": "assist",
            "CHEM_COMPUTE_AUTHORITY_DB": "",
            "CHEM_COMPUTE_EVIDENCE_ROOT": "",
            "PYTHONDONTWRITEBYTECODE": "1",
            "TMPDIR": str(tmp_path),
        },
    )
    try:
        initialize_mcp(process)
        response = call_mcp_tool(
            process,
            "chem_compute_call_tool",
            {"server": "vasp", "tool": TOOL, "arguments": json.loads(json.dumps(arguments))},
            2,
        )
        assert response["result_status"] == "ok", response
    finally:
        process.terminate()
        process.wait(timeout=15)
    assert _files(project) == before
    assert len(list(project.iterdir())) == 2
