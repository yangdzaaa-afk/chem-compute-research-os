from __future__ import annotations

import hashlib
import importlib
import json
import os
import shlex
import subprocess
import sys

import pytest
from _mcp_test_helpers import import_vasp_server, write_minimal_vasp_input_set
from chem_compute_vasp.modeling import (
    LocalStructureSnapshot,
    NebInterpolationRequest,
    build_neb_candidate_path,
    interpolate_neb_candidates,
    review_neb_candidate_path,
)


@pytest.fixture
def neb_inputs(tmp_path, monkeypatch):
    import_vasp_server()
    daily = importlib.reload(importlib.import_module("servers.vasp_daily"))
    stage = importlib.reload(importlib.import_module("project_vasp"))
    local = tmp_path / "project with spaces" / "inputs"
    write_minimal_vasp_input_set(local)
    initial = LocalStructureSnapshot.from_payload(
        structure_id="neb.initial",
        species=("Si",),
        lattice_angstrom=((10, 0, 0), (0, 10, 0), (0, 0, 10)),
        fractional_coordinates=((0.1, 0.1, 0.1),),
    )
    final = initial.model_copy(
        update={"structure_id": "neb.final", "fractional_coordinates": ((0.15, 0.1, 0.1),)}
    )
    request = NebInterpolationRequest(
        request_id="daily-neb",
        initial_structure=initial,
        final_structure=final,
        intermediate_image_count=1,
    )
    path = build_neb_candidate_path(request, interpolate_neb_candidates(request))
    review = review_neb_candidate_path(path)
    assert review["status"] == "ok"
    for image in review["images"]:
        directory = local / image["image_id"]
        directory.mkdir()
        (directory / "POSCAR").write_text(image["poscar_content"])
    (local / "POSCAR").write_text(review["images"][0]["poscar_content"])
    (local / "neb-path.json").write_text(
        json.dumps(path.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    )
    (local / "INCAR").write_text("ENCUT=400\nIMAGES=1\nIBRION=2\nNSW=2\nISIF=2\nLCLIMB=.FALSE.\n")
    names = (
        "INCAR",
        "POSCAR",
        "KPOINTS",
        "POTCAR",
        "neb-path.json",
        "00/POSCAR",
        "01/POSCAR",
        "02/POSCAR",
    )
    metadata = {
        "status": "ok",
        "snapshot_workdir": str(local),
        "remote": {
            "status": "ok",
            "files": [
                {
                    "name": name,
                    "sha256": hashlib.sha256((local / name).read_bytes()).hexdigest(),
                    "size": (local / name).stat().st_size,
                }
                for name in names
            ],
        },
    }
    monkeypatch.setattr(daily.vasp, "vasp_validate_input_set", lambda _: metadata)
    monkeypatch.setattr(
        daily.vasp, "validate_vasp_mutation_authorization", lambda *a, **k: {"status": "authorized"}
    )
    monkeypatch.setattr(
        daily.vasp, "build_vasp_submit_structure_preflight_gate", lambda *a, **k: {"status": "PASS"}
    )
    observation = {"node_status": {"status": "completed"}, "queue": {"status": "completed"}}
    monkeypatch.setattr(
        daily.vasp,
        "vasp_active_submit_conflict",
        lambda *a, **k: {"status": "PASS", "execution": observation},
    )
    monkeypatch.setattr(
        daily.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: (
            [{"node": "test-node", "cpus": 8, "state": "idle", "eligible_partitions": ["test"]}],
            [],
            observation,
        ),
    )
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    (bin_dir / "squeue").write_text("#!/bin/sh\ntest -d .chem-compute-daily-submit.lock\nexit 0\n")
    (bin_dir / "squeue").chmod(0o755)
    (bin_dir / "sbatch").write_text("#!/bin/sh\ncat > received-script\nprintf '1234\\n'\n")
    (bin_dir / "sbatch").chmod(0o755)
    # macOS readlink lacks GNU -m; preserve the production command and provide
    # its canonical-path operation in the local transport sandbox.
    (bin_dir / "readlink").write_text(
        f"#!{sys.executable}\nimport os,sys\nprint(os.path.realpath(sys.argv[-1]))\n"
    )
    (bin_dir / "readlink").chmod(0o755)
    calls = []

    def execute(**kwargs):
        calls.append(kwargs)
        script = shlex.split(kwargs["remote_command"])[2]
        completed = subprocess.run(
            ["bash", "-c", script],
            capture_output=True,
            text=True,
            env={**os.environ, "PATH": str(bin_dir) + ":" + os.environ["PATH"]},
        )
        return {
            "status": "completed" if completed.returncode == 0 else "failed",
            "exit_code": completed.returncode,
            "stdout": completed.stdout,
            "stderr": completed.stderr,
        }

    monkeypatch.setattr(daily, "run_remote_process", execute)
    monkeypatch.setattr(
        stage, "configured_authorization_context", lambda _: {"project_root": str(local.parent)}
    )
    monkeypatch.setattr(
        stage,
        "mutation",
        lambda a, e, command, **k: e(remote_command="bash -lc " + shlex.quote(command)),
    )
    arguments = {
        "target": "test-cluster",
        "remote_root": str(local.parent),
        "workdir": str(local),
        "task_family": "neb",
        "logical_task_id": "test-neb",
        "resources": {"nodes": 1, "ntasks": 2, "walltime": "00:02:00", "partition": "test"},
        "expected_input_identity": {
            row["name"]: {"sha256": row["sha256"], "bytes": row["size"]}
            for row in metadata["remote"]["files"]
        },
    }
    return daily, stage, arguments, local, metadata, execute, calls


@pytest.mark.parametrize("relative", ["calculations/new_remote_task_01", "calculations/candidate_01"])
def test_neb_staging_materializes_and_reads_back_all_candidate_bound_images(neb_inputs, relative):
    _, stage, arguments, local, _, execute, _ = neb_inputs
    remote = local.parent / relative
    result = stage.stage_remote_inputs(
        {
            **arguments,
            "project_root": str(local.parent),
            "local_bundle_dir": str(local),
            "remote_workdir": str(remote),
            "neb_image_count": 1,
            "execute": True,
        },
        execute,
    )
    assert result["status"] == "prepared", result
    assert set(result["input_identity"]) == {
        "INCAR",
        "POSCAR",
        "KPOINTS",
        "POTCAR",
        "00/POSCAR",
        "01/POSCAR",
        "02/POSCAR",
    }
    assert (remote / "01/POSCAR").read_bytes() == (local / "01/POSCAR").read_bytes()
    assert not (remote / "neb-path.json").exists()
    again = stage.stage_remote_inputs(
        {
            **arguments,
            "project_root": str(local.parent),
            "local_bundle_dir": str(local),
            "remote_workdir": str(remote),
            "neb_image_count": 1,
            "execute": True,
        },
        execute,
    )
    assert again["status"] == "prepared", again
    assert again["input_identity"] == result["input_identity"]
    assert again["reused_existing_inputs"] is True


@pytest.mark.parametrize("damage", ["hash", "extra_file", "extra_dir", "file_symlink", "image_symlink", "path_symlink"])
def test_staging_retry_preserves_existing_tree_on_conflict(neb_inputs, damage):
    _, stage, arguments, local, _, execute, _ = neb_inputs
    remote = local.parent / "calculations" / "retry_conflict_01"
    request = {
        **arguments, "project_root": str(local.parent), "local_bundle_dir": str(local),
        "remote_workdir": str(remote), "neb_image_count": 1, "execute": True,
    }
    assert stage.stage_remote_inputs(request, execute)["status"] == "prepared"
    if damage == "hash":
        (remote / "INCAR").write_text("user changes\n")
    elif damage == "extra_file":
        (remote / "OUTCAR").write_text("user output\n")
    elif damage == "extra_dir":
        (remote / "other").mkdir()
    elif damage == "file_symlink":
        (remote / "INCAR").unlink()
        (remote / "INCAR").symlink_to(local / "INCAR")
    elif damage == "image_symlink":
        (remote / "01/POSCAR").unlink()
        (remote / "01").rmdir()
        (remote / "01").symlink_to(local / "01", target_is_directory=True)
    else:
        real = remote.with_name("real-existing-tree")
        remote.rename(real)
        remote.symlink_to(real, target_is_directory=True)
    before = {str(p.relative_to(remote)): p.read_bytes() for p in remote.rglob("*") if p.is_file()}
    result = stage.stage_remote_inputs(request, execute)
    assert result["status"] == "blocked", result
    assert not result["readback_verified"]
    assert before == {str(p.relative_to(remote)): p.read_bytes() for p in remote.rglob("*") if p.is_file()}
    if damage.endswith("symlink"):
        assert (remote if damage == "path_symlink" else remote / ("01" if damage == "image_symlink" else "INCAR")).is_symlink()


def test_neb_prepare_inspection_uses_existing_shared_remote_transport(neb_inputs, monkeypatch):
    daily, _, arguments, local, _, execute, calls = neb_inputs
    import chem_mcp_shared

    # Keep the real shared SSH adapter and replace only the process boundary.
    # A permissive **kwargs remote mock hid the incompatible expected_outputs
    # argument during prepare's dry-run submission preflight.
    def process(**kwargs):
        assert kwargs["command"][:4] == [
            chem_mcp_shared.local_command_path("ssh"), "-x", "-T", arguments["target"]
        ]
        return execute(remote_command=kwargs["command"][-1])

    monkeypatch.setattr(chem_mcp_shared, "run_process", process)
    monkeypatch.setattr(daily, "run_remote_process", chem_mcp_shared.run_remote_process)
    result = daily.inspect_neb_input_tree(arguments, local)
    assert result["status"] == "ok", result
    assert not result["blockers"]
    assert "01/POSCAR" in result["input_identity"]
    assert len(calls) == 1
    assert "sbatch" not in calls[0]["remote_command"]


@pytest.mark.parametrize(
    "damage", ["image_hash", "image_count", "endpoint_order", "path_hash", "incar_count"]
)
def test_neb_submit_rechecks_actual_candidate_tree_before_scheduler(
    neb_inputs, monkeypatch, damage
):
    daily, _, arguments, local, _, _, calls = neb_inputs
    if damage == "image_hash":
        (local / "01/POSCAR").write_text((local / "01/POSCAR").read_text() + "drift\n")
    elif damage == "image_count":
        (local / "03").mkdir()
    elif damage == "endpoint_order":
        (local / "02/POSCAR").write_bytes((local / "00/POSCAR").read_bytes())
    elif damage == "path_hash":
        path = json.loads((local / "neb-path.json").read_text())
        path["content_sha256"] = "0" * 64
        (local / "neb-path.json").write_text(json.dumps(path))
    else:
        (local / "INCAR").write_text((local / "INCAR").read_text().replace("IMAGES=1", "IMAGES=2"))
    monkeypatch.setattr(
        daily.vasp,
        "collect_vasp_scheduler_snapshot",
        lambda *a, **k: pytest.fail("damaged input must block before scheduler"),
    )
    result = daily.daily_vasp_submit({**arguments, "dry_run": False})
    assert result["submission_performed"] is False
    assert result["blockers"]
    assert all(call.get("tool_id") != "sbatch" for call in calls)


def test_neb_submit_and_startup_guard_bind_image_hashes_and_preserve_outputs(neb_inputs):
    daily, _, arguments, local, _, execute, calls = neb_inputs
    result = daily.daily_vasp_submit({**arguments, "dry_run": False})
    assert result["submission_performed"] is True, result
    script = (local / "received-script").read_text()
    assert "01/POSCAR" in script
    assert "neb-path.json" in script
    assert "01/OUTCAR" in script
    # Queue-time mutation must stop the generated startup script before VASP.
    (local / "01/POSCAR").write_text((local / "01/POSCAR").read_text() + "drift\n")
    completed = execute(remote_command="bash -lc " + shlex.quote(script))
    assert completed["status"] == "failed"
    assert calls[-1].get("tool_id") is None


def test_neb_existing_image_output_blocks_atomic_submit_and_preserves_bytes(neb_inputs):
    daily, _, arguments, local, _, _, _ = neb_inputs
    output = local / "01/OUTCAR"
    output.write_text("keep existing image result\n")
    result = daily.daily_vasp_submit({**arguments, "dry_run": False})
    assert result["submission_performed"] is False
    assert output.read_text() == "keep existing image result\n"
