from __future__ import annotations

import hashlib
import importlib
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
from _mcp_router_helpers import load_chem_mcp_server


@pytest.fixture
def setup(monkeypatch, tmp_path):
    server = load_chem_mcp_server()
    root = tmp_path / "project"
    root.mkdir()
    remote = tmp_path / "remote"
    remote.mkdir()
    (remote / "calculations").mkdir()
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
        "remote_workdir": str(remote / "calculations" / "water_sp_01"),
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
    monkeypatch.setattr("mcp_project_adapters.run_remote_process", lambda **k: pytest.fail("remote"))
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


@pytest.mark.parametrize("case", ["smiles", "structure", "named", "preview", "missing_basis"])
def test_project_submit_can_prepare_and_stage_molecular_input(
    setup, monkeypatch, linux_executor, case
):
    from servers import authorization, gaussian_daily

    server, args = setup
    if case != "named":
        args.pop("input_file")
    name = args.get("input_file", "input.gjf")
    executing_cases = {"smiles", "structure", "named"}
    args["background_monitor"] = False
    if case == "structure":
        source = Path(args["project_root"]) / "water.xyz"
        source.write_text("3\nWater\nO 0 0 0\nH 0.96 0 0\nH -0.24 0.93 0\n")
        args["input_bundle_arguments"] = {"structure_path": source.name}
    if case == "preview":
        args["execute"] = False
    if case == "missing_basis":
        args["scientific_spec"].pop("basis")
    lease = authorization.authorization_create_project_lease(
        {
            **args,
            "resource_budget": "nodes<=1; ntasks<=1; mem<=1G",
            "walltime_budget": "00:01:00",
            "ttl_seconds": 600,
            "engines": ["gaussian"],
            "allowed_operations": ["prepare", "submit"],
        }
    )
    assert lease["status"] == "ok", lease
    args["project_lease_path"] = lease["lease_path"]
    calls = []

    def run_daily(values):
        assert case in executing_cases, "preflight requires staged inputs"
        assert values["input_file"] == name
        contents = (Path(values["workdir"]) / name).read_bytes()
        identity = {name: {"sha256": hashlib.sha256(contents).hexdigest()}}
        if values["dry_run"]:
            calls.append("preflight")
            return {"status": "planned", "can_submit": True, "input_identity": identity}
        calls.append("submit")
        assert values["expected_input_identity"][name]["sha256"] == identity[name]["sha256"]
        return {"status": "submitted", "job_id": "job-123", "submission_performed": True}

    def execute(**kwargs):
        assert case in executing_cases, "remote contact requires complete executing inputs"
        return linux_executor(**kwargs)

    monkeypatch.setattr("mcp_project_adapters.run_remote_process", execute)
    monkeypatch.setattr(gaussian_daily, "daily_gaussian_submit", run_daily)
    outcome = server.invoke_mcp_tool(
        "compute", "chem_compute_project_submit", server.build_tools("compute"), args
    )
    assert outcome["call_status"] == "ok", outcome
    result = outcome["payload"]
    if case in executing_cases:
        assert result["status"] == "submitted", result.get("blockers")
        assert result["job_id"] == "job-123"
        assert result["details"]["preparation"]["readback_verified"]
        assert result["input_identity"][name]["sha256"]
        assert calls == ["preflight", "submit"]
        from project_tasks import latest_task

        record = latest_task(args)
        assert record["context"]["input_file"] == name
        assert record["context"]["scientific_spec"] == args["scientific_spec"]
        bundle = Path(result["details"]["preparation"]["input_path"]).parent
        assert result["prepare_stages"]["local_bundle_dir"] == str(bundle)
        assert record["input_identity"][name]["sha256"] == hashlib.sha256((bundle / name).read_bytes()).hexdigest()
        assert record["submission_prepare_request_sha256"]
        reused = server.chem_compute_project_submit(args)
        assert reused["status"] == "already_running", reused
        assert calls == ["preflight", "submit"]
        (bundle / name).write_bytes((bundle / name).read_bytes() + b"changed\n")
        changed = server.chem_compute_project_submit(args)
        assert changed["status"] == "blocked", changed
        assert changed["blockers"] == ["task_submission_requires_reconciliation"]
        assert calls == ["preflight", "submit"]

        def observe(values):
            assert values["input_file"] == name
            assert values["job_ids"] == ["job-123"]
            return {"status": "ok", "scheduler_observation": {"status": "running"}}

        def collect(**values):
            restored = values["arguments"]
            assert restored["input_file"] == name
            assert restored["scientific_spec"] == args["scientific_spec"]
            assert values["expected_artifacts"] == [Path(name).stem + ".log"]
            local = values["local_dir"]
            local.mkdir(parents=True, exist_ok=True)
            output = local / (Path(name).stem + ".log")
            output.write_text("Normal termination of Gaussian 16\n")
            digest = hashlib.sha256(output.read_bytes()).hexdigest()
            return {
                "status": "collected", "collection_performed": True,
                "artifacts": [{
                    "name": output.name, "path": str(output), "local_sha256": digest,
                    "remote_sha256": digest, "size": output.stat().st_size,
                }],
            }

        monkeypatch.setattr("mcp_project_observation.chem_compute_real_run_status", observe)
        monkeypatch.setattr("mcp_project_collection._project_facade_collect_vasp_read_only_outputs", collect)
        restored = {"project_root": args["project_root"], "task_id": args["task_id"]}
        status = server.chem_compute_project_status(restored)
        assert status["status"] == "running", status
        collected = server.chem_compute_project_collect({
            **restored, "execute": True, "artifact_names": [Path(name).stem + ".log"],
        })
        assert collected["status"] == "collected", collected
    else:
        assert calls == []
        assert not list(Path(args["project_root"]).rglob("*.gjf"))
        if case == "preview":
            assert result["status"] == "planned", result
        else:
            assert result["status"] == "blocked", result
            assert result["blockers"] == ["explicit_gaussian_method_and_basis_or_route_required"]


@pytest.mark.parametrize("explicit_name", [True, False])
def test_smiles_prepares_real_geometry_and_verified_gaussian_input(
    setup, monkeypatch, linux_executor, explicit_name
):
    server, args = setup
    args["project_lease_path"] = "fixture"
    name = args["input_file"] if explicit_name else "input.gjf"
    if not explicit_name:
        args.pop("input_file")
    from servers import gaussian_daily

    stage = importlib.import_module("project_remote_inputs")
    execution_events = []
    monkeypatch.setattr(
        stage,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "/fixture/lease.yaml",
        },
    )
    monkeypatch.setattr(
        stage,
        "record_project_execution",
        lambda values: execution_events.append(dict(values)) or {"status": "ok"},
    )

    monkeypatch.setattr("mcp_project_adapters.run_remote_process", linux_executor)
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
    local = Path(info["input_path"])
    before = local.read_bytes()
    local_stat = local.stat()
    remote_input = Path(args["remote_workdir"]) / name
    remote_stat = remote_input.stat()
    retry = server.chem_compute_project_prepare(args)
    assert not retry["blockers"], retry
    assert local.read_bytes() == before
    assert local.stat().st_ino == local_stat.st_ino
    assert local.stat().st_mtime_ns == local_stat.st_mtime_ns
    assert remote_input.stat().st_ino == remote_stat.st_ino
    assert remote_input.stat().st_mtime_ns == remote_stat.st_mtime_ns
    assert retry["details"]["preparation"]["local_input_bundle_reused"]
    assert [entry["event"] for entry in execution_events] == [
        "started",
        "completed",
        "started",
        "completed",
    ]
    assert len({entry["run_id"] for entry in execution_events}) == 2
    assert {entry["lease_id"] for entry in execution_events} == {"lease-test"}
    structures = result["visualization_structures"]
    assert structures[0]["role"] == "initial"
    assert structures[0]["source_name"] == name
    assert structures[0]["data"].splitlines()[0] == "3"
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
    assert result["input_identity"][name]["sha256"] == hashlib.sha256(
        local.read_bytes()
    ).hexdigest()


@pytest.mark.parametrize("field", ["charge", "multiplicity", "method", "basis"])
def test_molecular_prepare_requires_explicit_scientific_settings(setup, field, monkeypatch):
    server, args = setup
    args["scientific_spec"].pop(field)
    monkeypatch.setattr("mcp_project_adapters.run_remote_process", lambda **k: pytest.fail("remote"))
    result = server.chem_compute_project_prepare(args)
    assert result["blockers"], result
    assert not list(Path(args["project_root"]).rglob("*.gjf"))


def test_nested_structure_source_cannot_escape_project(setup, monkeypatch):
    server, args = setup
    args["input_bundle_arguments"] = {"structure_path": "../other.xyz"}
    monkeypatch.setattr("mcp_project_adapters.run_remote_process", lambda **k: pytest.fail("remote"))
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
    monkeypatch.setattr("mcp_project_adapters.run_remote_process", lambda **k: pytest.fail("remote"))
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
    args["project_lease_path"] = "fixture"
    module = importlib.import_module("project_gaussian")
    monkeypatch.setattr(
        module.project_remote_inputs,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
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
    args["project_lease_path"] = "fixture"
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
        link = remote.parent
        link.rmdir()
        link.symlink_to(outside, target_is_directory=True)
    monkeypatch.setattr(
        stage,
        "validate_project_lease_scope",
        lambda *a, **k: (
            {"status": "denied", "blockers": ["lease_scope_denied"]}
            if damage == "denied"
            else {"status": "authorized", "lease_id": "lease-test", "lease_path": "fixture"}
        ),
    )
    monkeypatch.setattr(stage, "record_project_execution", lambda *a, **k: {"status": "ok"})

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
        assert not (outside / remote.name).exists()


@pytest.mark.parametrize("damage", ["extra_file", "changed_file", "symlink_file"])
def test_gaussian_remote_retry_blocks_changed_tree_without_overwrite(
    setup, monkeypatch, linux_executor, damage
):
    _, args = setup
    args["project_lease_path"] = "fixture"
    stage = importlib.import_module("project_remote_inputs")
    source = Path(args["project_root"]) / "water.gjf"
    source.write_bytes(b"expected gaussian input\n")
    remote = Path(args["remote_workdir"])
    remote.mkdir()
    staged = remote / source.name
    staged.write_bytes(b"changed gaussian input\n" if damage == "changed_file" else source.read_bytes())
    if damage == "extra_file":
        (remote / "extra.log").write_text("preserve me\n")
    if damage == "symlink_file":
        staged.unlink()
        staged.symlink_to(source)
    before = {
        entry.name: (entry.is_symlink(), entry.read_bytes() if entry.is_file() and not entry.is_symlink() else None)
        for entry in remote.iterdir()
    }
    monkeypatch.setattr(
        stage,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
    monkeypatch.setattr(stage, "record_project_execution", lambda values: {"status": "ok"})
    result = stage.stage_new_remote_files(
        args,
        linux_executor,
        {source.name: source},
        engine="gaussian",
        action="daily_gaussian_prepare",
    )
    assert not result["readback_verified"], result
    assert not result["input_identity"]
    after = {
        entry.name: (entry.is_symlink(), entry.read_bytes() if entry.is_file() and not entry.is_symlink() else None)
        for entry in remote.iterdir()
    }
    assert after == before


def test_gaussian_remote_retry_reuses_exact_tree_without_rewriting(setup, monkeypatch, linux_executor):
    _, args = setup
    args["project_lease_path"] = "fixture"
    stage = importlib.import_module("project_remote_inputs")
    source = Path(args["project_root"]) / "water.gjf"
    source.write_bytes(b"expected gaussian input\n")
    remote = Path(args["remote_workdir"])
    remote.mkdir()
    staged = remote / source.name
    staged.write_bytes(source.read_bytes())
    before = (staged.stat().st_ino, staged.stat().st_mtime_ns)
    events = []
    monkeypatch.setattr(
        stage,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
    monkeypatch.setattr(
        stage,
        "record_project_execution",
        lambda values: events.append(dict(values)) or {"status": "ok"},
    )
    result = stage.stage_new_remote_files(
        args,
        linux_executor,
        {source.name: source},
        engine="gaussian",
        action="daily_gaussian_prepare",
    )
    assert result["readback_verified"], result
    assert result["input_identity"][source.name]["size"] == len(source.read_bytes())
    assert (staged.stat().st_ino, staged.stat().st_mtime_ns) == before
    assert [event["event"] for event in events] == ["started", "completed"]


def test_remote_staging_hashes_reused_local_bytes_once(setup, monkeypatch, linux_executor):
    _, args = setup
    args["project_lease_path"] = "fixture"
    stage = importlib.import_module("project_remote_inputs")
    source = Path(args["project_root"]) / "water.gjf"
    source.write_bytes(b"same staged bytes\n")
    real_sha256 = hashlib.sha256
    hashes = []

    def count_hash(data=b""):
        hashes.append(data)
        return real_sha256(data)

    monkeypatch.setattr(stage.hashlib, "sha256", count_hash)
    monkeypatch.setattr(
        stage,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
    monkeypatch.setattr(stage, "record_project_execution", lambda values: {"status": "ok"})
    result = stage.stage_new_remote_files(
        args,
        linux_executor,
        {"water.gjf": source, "water-copy.gjf": source},
        engine="gaussian",
        action="daily_gaussian_prepare",
    )
    assert result["readback_verified"], result
    assert len(hashes) == 1
    assert set(result["input_identity"]) == {"water.gjf", "water-copy.gjf"}
    assert {item["size"] for item in result["input_identity"].values()} == {len(source.read_bytes())}


def test_remote_staging_executor_exception_records_failed_event(setup, monkeypatch):
    _, args = setup
    args["project_lease_path"] = "fixture"
    stage = importlib.import_module("project_remote_inputs")
    source = Path(args["project_root"]) / "water.gjf"
    source.write_bytes(b"gaussian input\n")
    events = []
    monkeypatch.setattr(
        stage,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
    monkeypatch.setattr(
        stage,
        "record_project_execution",
        lambda values: events.append(dict(values)) or {"status": "ok"},
    )

    def fail_executor(**kwargs):
        raise OSError("fixture transport failure")

    result = stage.stage_new_remote_files(
        args,
        fail_executor,
        {source.name: source},
        engine="gaussian",
        action="daily_gaussian_prepare",
    )
    assert not result["readback_verified"], result
    assert result["execution"]["blockers"] == ["remote_execution_failed"]
    assert [event["event"] for event in events] == ["started", "failed"]
    assert events[-1]["result_summary"] == "OSError"


@pytest.mark.parametrize("damage", ["extra_file", "changed_file", "symlink_file"])
def test_local_gaussian_bundle_retry_blocks_changed_tree_before_staging(
    setup, monkeypatch, damage
):
    server, args = setup
    args["local_bundle_dir"] = str(Path(args["project_root"]) / "03_计算" / "water_单点计算_01")
    args["project_lease_path"] = "fixture"
    module = importlib.import_module("project_gaussian")
    monkeypatch.setattr(
        module.project_remote_inputs,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
    stage_calls = []

    def stop_after_bundle(*values, **kwargs):
        stage_calls.append(values)
        return {
            "status": "blocked",
            "readback_verified": False,
            "blockers": ["fixture_stop_after_bundle"],
        }

    monkeypatch.setattr(module, "stage_new_remote_files", stop_after_bundle)
    first = server.chem_compute_project_prepare(args)
    assert "fixture_stop_after_bundle" in first["blockers"], first
    local = Path(args["local_bundle_dir"])
    before_names = {entry.name for entry in local.iterdir()}
    if damage == "extra_file":
        (local / "extra.txt").write_text("preserve me\n")
    elif damage == "changed_file":
        input_file = local / args["input_file"]
        input_file.write_text(input_file.read_text() + "changed\n")
    else:
        input_file = local / args["input_file"]
        contents = input_file.read_bytes()
        target = local.parent / "outside.gjf"
        target.write_bytes(contents)
        input_file.unlink()
        input_file.symlink_to(target)
    second = server.chem_compute_project_prepare(args)
    assert second["blockers"], second
    assert len(stage_calls) == (2 if damage == "extra_file" else 1)
    if damage == "extra_file":
        assert (local / "extra.txt").read_text() == "preserve me\n"
        assert {entry.name for entry in local.iterdir()} == before_names | {"extra.txt"}


def test_gaussian_prepare_denied_lease_does_not_write_local_bundle(setup, monkeypatch):
    server, args = setup
    local = Path(args["project_root"]) / "03_计算" / "water_单点计算_01"
    args["local_bundle_dir"] = str(local)
    args["project_lease_path"] = "fixture"
    module = importlib.import_module("project_gaussian")
    monkeypatch.setattr(
        module.project_remote_inputs,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "denied",
            "blockers": ["lease_scope_denied"],
        },
    )
    monkeypatch.setattr("mcp_project_adapters.run_remote_process", lambda **kwargs: pytest.fail("remote"))
    result = server.chem_compute_project_prepare(args)
    assert "lease_scope_denied" in result["blockers"], result
    assert not local.exists()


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
    args["project_lease_path"] = "fixture"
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
    monkeypatch.setattr(
        module.project_remote_inputs,
        "validate_project_lease_scope",
        lambda *a, **k: {
            "status": "authorized",
            "lease_id": "lease-test",
            "lease_path": "fixture",
        },
    )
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
