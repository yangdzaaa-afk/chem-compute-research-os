from __future__ import annotations

import hashlib
import importlib
import json
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from test_project_mcp_router import load_chem_mcp_server


@pytest.fixture
def setup(monkeypatch, tmp_path):
    server = load_chem_mcp_server()
    root = tmp_path / "project"
    root.mkdir()
    remote = tmp_path / "remote"
    remote.mkdir()
    (tmp_path / "evidence").mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(tmp_path / "evidence"))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    args = {
        "project_root": str(root),
        "task_id": "molecule",
        "engine": "gaussian",
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": str(remote),
        "remote_workdir": str(remote / "molecule"),
        "input_file": "water.gjf",
        "task_family": "static",
        "input_bundle_arguments": {"smiles": "O"},
        "scientific_spec": {"method": "HF", "basis": "STO-3G", "charge": 0, "multiplicity": 1},
        "resources": {
            "nodes": 1,
            "ntasks": 1,
            "mem": "1G",
            "walltime": "00:01:00",
            "partition": "short",
        },
        "execute": True,
    }
    return server, args


def test_molecular_prepare_preview_does_not_write_or_contact_remote(setup, monkeypatch):
    server, args = setup
    monkeypatch.setattr(server, "run_remote_process", lambda **k: pytest.fail("remote"))
    result = server.chem_compute_project_prepare({**args, "execute": False})
    assert result["status"] == "planned", result
    assert result["details"]["preparation"]["execution_order"][0] == "molecular_geometry"
    assert not list(Path(args["project_root"]).rglob("*.gjf"))


@pytest.fixture
def linux_executor(tmp_path):
    # Exercise the shell guards locally; map only GNU-only utilities on macOS.
    shim = tmp_path / "gnu_test_shim.py"
    shim.write_text(
        "import hashlib, os, sys\n"
        "if sys.argv[1] == 'resolve':\n"
        " print(os.path.realpath(sys.argv[-1]))\n"
        "elif '--status' in sys.argv:\n"
        " for line in sys.stdin:\n"
        "  digest, name = line.rstrip().split('  ', 1)\n"
        "  assert hashlib.sha256(open(name, 'rb').read()).hexdigest() == digest\n"
        "else:\n"
        " for name in sys.argv[2:]:\n"
        "  if name != '--': print(hashlib.sha256(open(name, 'rb').read()).hexdigest() + '  ' + name)\n"
    )

    def execute(**kwargs):
        command = shlex.split(kwargs["remote_command"])[2]
        utility = shlex.quote(sys.executable) + " " + shlex.quote(str(shim))
        command = (
            command.replace("readlink -f --", utility + " resolve")
            .replace("readlink -m --", utility + " resolve")
            .replace("sha256sum", utility + " hash")
        )
        result = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
        return {
            "status": "completed" if result.returncode == 0 else "failed",
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    return execute


@pytest.mark.parametrize("explicit_name", [True, False])
def test_smiles_prepares_real_geometry_and_verified_gaussian_input(
    setup, monkeypatch, linux_executor, explicit_name
):
    server, args = setup
    name = args["input_file"] if explicit_name else "input.gjf"
    if not explicit_name:
        args.pop("input_file")
    from servers import gaussian_daily

    stage = importlib.import_module("project_remote_inputs")
    monkeypatch.setattr(
        stage,
        "issue_project_operation_ticket",
        lambda *a, **k: {"status": "authorized", "ticket_path": "fixture"},
    )
    monkeypatch.setattr(stage, "authorization_record_execution", lambda *a, **k: {"status": "ok"})

    monkeypatch.setattr(server, "run_remote_process", linux_executor)
    monkeypatch.setattr(
        gaussian_daily,
        "daily_gaussian_submit",
        lambda values: {
            "status": "planned",
            "can_submit": True,
            "blockers": [],
            "input_identity": {
                values["input_file"]: {
                    "sha256": hashlib.sha256(
                        (Path(values["workdir"]) / values["input_file"]).read_bytes()
                    ).hexdigest()
                }
            },
        },
    )
    result = server.chem_compute_project_prepare(args)
    assert not result["blockers"], result
    info = result["details"]["preparation"]
    assert info["readback_verified"]
    assert result["side_effects_executed"]
    structures = json.loads(
        (Path(args["project_root"]) / ".chem-compute/workbench/projection.json").read_text()
    )["structures"]
    assert structures[0]["geometry_role"] == "initial"
    assert structures[0]["data"].splitlines()[0] == "3"
    assert (
        structures[0]["source_ref"]["ref_id"]
        == "sha256:" + result["input_identity"][name]["sha256"]
    )
    local = Path(info["input_path"])
    assert "%mem=1024MB" in local.read_text()
    assert local.read_bytes() == (Path(args["remote_workdir"]) / name).read_bytes()
    from ase.io.gaussian import GaussianConfiguration

    with local.open() as stream:
        config = GaussianConfiguration.parse_gaussian_input(stream)
    assert config.get_atoms().get_chemical_formula() == "H2O"
    assert config.get_parameters()["charge"] == 0
    assert config.get_parameters()["mult"] == 1
    assert not result["can_promote_to_success"]
    from project_tasks import hydrate_task

    restored, record = hydrate_task(
        {"project_root": args["project_root"], "task_id": args["task_id"]}
    )
    assert restored["input_file"] == name
    assert restored["scientific_spec"] == args["scientific_spec"]
    assert (
        record["input_identity"][name]["sha256"] == hashlib.sha256(local.read_bytes()).hexdigest()
    )
    before = local.read_bytes()
    retry = server.chem_compute_project_prepare(args)
    assert retry["blockers"]
    assert local.read_bytes() == before


@pytest.mark.parametrize("field", ["charge", "multiplicity", "method", "basis"])
def test_molecular_prepare_requires_explicit_scientific_settings(setup, field, monkeypatch):
    server, args = setup
    args["scientific_spec"].pop(field)
    monkeypatch.setattr(server, "run_remote_process", lambda **k: pytest.fail("remote"))
    result = server.chem_compute_project_prepare(args)
    assert result["blockers"], result
    assert not list(Path(args["project_root"]).rglob("*.gjf"))


def test_nested_structure_source_cannot_escape_project(setup, monkeypatch):
    server, args = setup
    args["input_bundle_arguments"] = {"structure_path": "../other.xyz"}
    monkeypatch.setattr(server, "run_remote_process", lambda **k: pytest.fail("remote"))
    result = server.chem_compute_project_prepare(args)
    assert "structure_path_parent_traversal_forbidden" in result["blockers"], result


@pytest.mark.parametrize(
    "xyz",
    [
        "1\nx\nH 0.0 0.0 0.0\n",
        "1\nx\nH nan 0.0 0.0\n",
        "1\nx\nH 0.0 0.0 0.0\n1\nx\nH 1.0 0.0 0.0\n",
    ],
)
def test_invalid_geometry_or_spin_cannot_be_staged(setup, monkeypatch, xyz):
    server, args = setup
    path = Path(args["project_root"]) / "geometry.xyz"
    path.write_text(xyz)
    args["input_bundle_arguments"] = {"structure_path": str(path)}
    monkeypatch.setattr(server, "run_remote_process", lambda **k: pytest.fail("remote"))
    result = server.chem_compute_project_prepare(args)
    assert result["blockers"], result
    assert not list(Path(args["project_root"]).rglob("*.gjf"))
    assert not list(Path(args["project_root"]).rglob("input-bundle"))
    assert not list(Path(args["project_root"]).rglob(".molecular-prepare-*"))


@pytest.mark.parametrize("format", ["xyz", "mol", "sdf"])
def test_existing_geometry_is_preserved_without_force_field_reoptimization(
    setup, monkeypatch, format
):
    server, args = setup
    module = importlib.import_module("project_gaussian")
    root = Path(args["project_root"]).parent / "user-sources"
    root.mkdir()
    if format == "xyz":
        source = root / "water.xyz"
        source.write_text("3\nAngstrom\nO 0.0 0.0 0.0\nH 0.0 0.0 0.97\nH 0.94 0.0 -0.25\n")
    else:
        source = root / ("water." + format)
        from servers import structure

        built = structure.structure_from_smiles(
            {"smiles": "O", "output_path": str(source), "output_format": format}
        )
        assert built["status"] == "ok", built
    args["input_bundle_arguments"] = {"structure_path": str(source)}
    observed = []

    def capture(values, executor, files, **kwargs):
        observed.append(Path(next(iter(files.values()))).read_text())
        return {
            "status": "blocked",
            "readback_verified": False,
            "blockers": ["fixture_stop_after_render"],
        }

    monkeypatch.setattr(module, "stage_new_remote_files", capture)
    result = server.chem_compute_project_prepare(args)
    assert result["blockers"] == ["fixture_stop_after_render"], result
    assert len(observed) == 1
    from io import StringIO

    import numpy as np
    from ase.io import read

    before = read(source, format="xyz" if format == "xyz" else "mol")
    after = read(StringIO(observed[0]), format="gaussian-in")
    assert before.get_chemical_symbols() == after.get_chemical_symbols()
    assert np.allclose(before.positions, after.positions, atol=1e-9, rtol=0)
    initial = result["details"]["preparation"].get("initial_geometry")
    if initial:
        assert initial["geometry_source"] == "input_coordinates"
        assert initial["optimization_status"] == "not_requested"


@pytest.mark.parametrize("damage", ["existing", "symlink_parent", "denied", "wrong_hash"])
def test_staging_refuses_overwrite_scope_denial_and_false_readback(
    setup, monkeypatch, linux_executor, damage
):
    _, args = setup
    stage = importlib.import_module("project_remote_inputs")
    source = Path(args["project_root"]) / "water.gjf"
    source.write_text("immutable local input\n")
    remote = Path(args["remote_workdir"])
    calls = []
    if damage == "existing":
        remote.mkdir()
        (remote / "water.gjf").write_text("keep previous input\n")
    if damage == "symlink_parent":
        outside = source.parent.parent / "outside"
        outside.mkdir()
        link = remote.parent / "link"
        link.symlink_to(outside, target_is_directory=True)
        args["remote_workdir"] = str(link / "escape")
    monkeypatch.setattr(
        stage,
        "issue_project_operation_ticket",
        lambda *a, **k: (
            {"status": "denied", "blockers": ["lease_scope_denied"]}
            if damage == "denied"
            else {"status": "authorized", "ticket_path": "fixture"}
        ),
    )
    monkeypatch.setattr(stage, "authorization_record_execution", lambda *a, **k: {"status": "ok"})

    def execute(**kwargs):
        calls.append(kwargs)
        return (
            {"status": "completed", "stdout": "0" * 64 + "  water.gjf\n"}
            if damage == "wrong_hash"
            else linux_executor(**kwargs)
        )

    result = stage.stage_new_remote_files(
        args, execute, {"water.gjf": source}, engine="gaussian", action="daily_gaussian_prepare"
    )
    assert not result["readback_verified"], result
    assert not result["input_identity"]
    if damage == "denied":
        assert not calls
    if damage == "existing":
        assert (remote / "water.gjf").read_text() == "keep previous input\n"
    if damage == "symlink_parent":
        assert not (outside / "escape").exists()


@pytest.mark.parametrize(
    "changes,blocker",
    [
        ({"walltime": "bad"}, "explicit_walltime_required"),
        ({"nodes": 2}, "gaussian_requires_one_explicit_node"),
        ({"partition": "bad;command"}, "explicit_partition_required"),
    ],
)
def test_invalid_resource_contract_blocks_before_geometry(setup, monkeypatch, changes, blocker):
    server, args = setup
    args["resources"].update(changes)
    from servers import structure

    monkeypatch.setattr(structure, "run_rdkit_bridge", lambda *a, **k: pytest.fail("geometry"))
    result = server.chem_compute_project_prepare(args)
    assert blocker in result["blockers"], result


@pytest.mark.parametrize("condition", ["temperature", "pressure"])
def test_thermochemistry_requires_explicit_conditions_before_geometry(
    setup, monkeypatch, condition
):
    server, args = setup
    args["task_family"] = "thermochemistry"
    args["scientific_spec"].update(temperature=298.15, pressure=1.0)
    args["scientific_spec"].pop(condition)
    from servers import structure

    monkeypatch.setattr(structure, "run_rdkit_bridge", lambda *a, **k: pytest.fail("geometry"))
    result = server.chem_compute_project_prepare(args)
    assert "explicit_gaussian_" + condition + "_required" in result["blockers"], result


def test_explicit_route_keeps_extra_options_in_rendered_input(setup, monkeypatch):
    server, args = setup
    source = Path(args["project_root"]) / "h2.xyz"
    source.write_text("2\nAngstrom\nH 0.0 0.0 0.0\nH 0.0 0.0 0.74\n")
    args["input_bundle_arguments"] = {"structure_path": str(source)}
    args["scientific_spec"] = {
        "route": "#p HF/STO-3G sp",
        "extra_route": "scf=tight",
        "charge": 0,
        "multiplicity": 1,
    }
    module = importlib.import_module("project_gaussian")
    observed = []
    monkeypatch.setattr(
        module,
        "stage_new_remote_files",
        lambda values, executor, files, **kwargs: (
            observed.append(Path(next(iter(files.values()))).read_text())
            or {
                "status": "blocked",
                "readback_verified": False,
                "blockers": ["fixture_stop_after_render"],
            }
        ),
    )
    result = server.chem_compute_project_prepare(args)
    assert result["blockers"] == ["fixture_stop_after_render"]
    assert "#p HF/STO-3G sp scf=tight" in observed[0]
