from __future__ import annotations

import hashlib
import shlex
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_router_cases import expected_router_run_directory
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from _mcp_test_helpers import write_adsorption_vasp_input_set


def test_compute_router_project_facades_hide_internal_binding_and_do_not_submit(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    prepare = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "task_family": "relax",
        }
    )
    assert prepare["contract_version"] == "chem.mcp.project-facade.v1"
    assert prepare["status"] == "planned"
    assert prepare["action"] == "prepare"
    assert prepare["execution_allowed"] is True
    assert prepare["execute_requested"] is False
    assert prepare["side_effects_executed"] is False
    assert prepare["mutating_side_effects_executed"] is False
    assert "execution_binding" not in prepare
    assert "authorization_ref" not in prepare

    status = mcp_server.chem_compute_project_status(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "execute": False,
        }
    )
    assert status["contract_version"] == "chem.mcp.project-facade.v1"
    assert status["status"] == "planned"
    assert status["action"] == "status"
    assert status["execution_allowed"] is False
    assert status["execute_requested"] is False
    assert status["side_effects_executed"] is False
    assert status["mutating_side_effects_executed"] is False


def test_compute_router_project_facade_blocks_workdir_outside_project(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside = tmp_path / "outside"

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-relax-01",
            "engine": "vasp",
            "workdir": str(outside),
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["workdir_outside_project"]


def test_compute_router_project_facade_overrides_nested_context_and_normalizes_paths(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "ok", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-context-01",
            "engine": "vasp",
            "backend": "local",
            "workdir": "tasks/vasp-context-01",
            "parameters": {"encut": 400},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "parameters": {"encut": 200},
            },
        }
    )

    assert result["status"] == "ok"
    assert delegated[0]["project_root"] == str(project_root.resolve())
    assert delegated[0]["workdir"] == str((project_root / "tasks" / "vasp-context-01").resolve())
    assert delegated[0]["backend"] == "local"
    assert delegated[0]["parameters"] == {"encut": 200}
    assert delegated[0]["resources"] == {"nodes": 1}
    nested = delegated[0]["preflight_arguments"]
    assert nested["project_root"] == str(project_root.resolve())
    assert nested["workdir"] == str((project_root / "tasks" / "vasp-context-01").resolve())
    assert nested["backend"] == "local"
    assert nested["parameters"] == {"encut": 200}


def test_compute_router_project_gaussian_prepare_overrides_nested_context(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-context-01",
            "engine": "gaussian",
            "backend": "local",
            "task_family": "opt_freq",
            "parameters": {"method": "wb97xd"},
            "resources": {"cpus_per_task": 4},
            "preflight_arguments": {
                "project_root": str(tmp_path / "wrong-project"),
                "workdir": str(tmp_path / "wrong-workdir"),
                "backend": "remote",
                "task_family": "nested-family-must-not-win",
                "logical_task_id": "nested-logical-task-must-not-win",
                "parameters": {"basis": "def2-svp"},
                "resources": {"cpus_per_task": 2},
                "task_id": "nested-task-must-not-win",
            },
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["project_root"] == str(project_root.resolve())
    assert delegated[0]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="gaussian-context-01",
            engine="gaussian",
            task_family="opt_freq",
        )
    )
    assert delegated[0]["backend"] == "local"
    assert delegated[0]["task_family"] == "opt_freq"
    assert delegated[0]["logical_task_id"] == "gaussian-context-01"
    assert delegated[0]["parameters"] == {"basis": "def2-svp"}
    assert delegated[0]["resources"] == {"cpus_per_task": 2}
    assert delegated[0]["task_id"] == "gaussian-context-01"
    assert delegated[0]["preflight_arguments"]["project_root"] == str(project_root.resolve())
    assert delegated[0]["preflight_arguments"]["workdir"] == str(
        expected_router_run_directory(
            project_root,
            task_id="gaussian-context-01",
            engine="gaussian",
            task_family="opt_freq",
        )
    )
    assert delegated[0]["preflight_arguments"]["backend"] == "local"
    assert delegated[0]["preflight_arguments"]["task_family"] == "opt_freq"
    assert delegated[0]["preflight_arguments"]["logical_task_id"] == "gaussian-context-01"
    assert delegated[0]["preflight_arguments"]["task_id"] == "gaussian-context-01"


def test_compute_router_project_facade_defaults_to_current_workspace(
    tmp_path: Path, monkeypatch
) -> None:
    mcp_server = load_chem_mcp_server()
    monkeypatch.delenv("CHEM_COMPUTE_PROJECT_ROOT", raising=False)
    monkeypatch.chdir(tmp_path)

    result = mcp_server.chem_compute_project_prepare(
        {
            "task_id": "vasp-relax-01",
            "engine": "vasp",
        }
    )

    assert result["project_root"] == str(tmp_path.resolve())
    assert result["workdir"] == str(
        expected_router_run_directory(
            tmp_path,
            task_id="vasp-relax-01",
            engine="vasp",
        )
    )
    assert result["side_effects_executed"] is False


def test_compute_router_project_structure_prepare_uses_real_task_family_preflight(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    structure_dir = project_root / "inputs"
    project_root.mkdir()
    write_adsorption_vasp_input_set(structure_dir)
    delegated: list[dict[str, object]] = []
    original_delegate = mcp_server.lifecycle_delegate_tool

    def capture_delegate(**kwargs):
        delegated.append(kwargs)
        return original_delegate(**kwargs)

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", capture_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", capture_delegate)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", capture_delegate)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "structure-adsorption-01",
            "engine": "structure",
            "backend": "local",
            "task_family": "adsorption",
            "structure_path": str(structure_dir / "POSCAR"),
            "parameters": {"surface": "111"},
            "resources": {"nodes": 1},
            "preflight_arguments": {
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "potcar_path": str(structure_dir / "POTCAR"),
                "parameters": {"surface": "100"},
                "resources": {"nodes": 2},
                "task_id": "nested-task-must-not-win",
                "min_adsorbate_height": 1.0,
                "min_adsorbate_slab_distance": 1.0,
                "min_lateral_image_distance": 6.0,
                "min_vacuum_thickness": 10.0,
            },
        }
    )

    assert result["status"] in {"ok", "review"}, result
    assert result["execution_allowed"] is True
    assert delegated[0]["server"] == "structure"
    assert delegated[0]["tool"] == "structure_scientific_preflight_by_task_family"
    assert delegated[0]["arguments"] == {
        "task_family": "adsorption",
        "structure_path": str((structure_dir / "POSCAR").resolve()),
        "potcar_path": str((structure_dir / "POTCAR").resolve()),
        "parameters": {"surface": "100"},
        "resources": {"nodes": 2},
        "task_id": "structure-adsorption-01",
        "adsorbate_indices": [2],
        "slab_indices": [0, 1],
        "min_adsorbate_height": 1.0,
        "min_adsorbate_slab_distance": 1.0,
        "min_lateral_image_distance": 6.0,
        "min_vacuum_thickness": 10.0,
    }


def test_compute_router_project_structure_prepare_rejects_nested_potcar_path_outside_project(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    structure_dir = project_root / "inputs"
    outside_dir = tmp_path / "outside"
    project_root.mkdir()
    write_adsorption_vasp_input_set(structure_dir)
    outside_dir.mkdir()
    outside_potcar = outside_dir / "POTCAR"
    outside_potcar.write_text("outside", encoding="utf-8")

    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_preflight'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("nested potcar path escape must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("nested potcar path escape must be rejected"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("nested potcar path escape must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "structure-potcar-boundary",
            "engine": "structure",
            "backend": "local",
            "task_family": "adsorption",
            "structure_path": str(structure_dir / "POSCAR"),
            "preflight_arguments": {
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "potcar_path": str(outside_potcar),
            },
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["potcar_path_outside_project"]


def test_compute_router_project_structure_prepare_projects_invalid_preflight_without_execution(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    structure_dir = project_root / "inputs"
    project_root.mkdir()
    write_adsorption_vasp_input_set(structure_dir)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "structure-adsorption-invalid",
            "engine": "structure",
            "backend": "local",
            "task_family": "adsorption",
            "structure_path": str(structure_dir / "POSCAR"),
            "preflight_arguments": {
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "potcar_path": str(structure_dir / "POTCAR"),
                "min_adsorbate_height": 3.0,
                "min_adsorbate_slab_distance": 3.0,
                "min_lateral_image_distance": 6.0,
                "min_vacuum_thickness": 10.0,
            },
        }
    )

    assert result["status"] == "invalid"
    assert result["execution_allowed"] is False
    assert result["execution_performed"] is False
    assert result["side_effects_executed"] is False
    assert result["mutating_side_effects_executed"] is False
    assert result["can_promote_to_success"] is False


def test_compute_router_project_remote_prepare_preserves_remote_campaign_root(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    delegated: list[dict[str, object]] = []

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        delegated.append(arguments)
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-campaign-root",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "campaign_root": "/home/gengzi/apps/vasp/projects/campaign",
            "execute": False,
        }
    )

    assert result["status"] == "planned"
    assert delegated[0]["campaign_root"] == "/home/gengzi/apps/vasp/projects/campaign"


def test_compute_router_project_remote_prepare_rejects_nested_remote_path_traversal(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "chem_compute_real_run_preflight",
        lambda arguments: pytest.fail("remote path traversal must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-campaign-traversal",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "preflight_arguments": {
                "campaign_root": "/home/gengzi/apps/vasp/../outside",
            },
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["campaign_root_parent_traversal_forbidden"]


def test_compute_router_project_remote_prepare_rejects_relative_campaign_root(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "chem_compute_real_run_preflight",
        lambda arguments: pytest.fail("relative remote campaign root must be rejected"),
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "remote-campaign-relative",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "preflight_arguments": {"campaign_root": "campaign"},
            "execute": False,
        }
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["campaign_root_absolute_required"]


def test_compute_router_project_submit_requires_real_lease_for_remote_execution(
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()

    result = mcp_server.chem_compute_project_submit(
        {
            "project_root": str(project_root),
            "task_id": "gaussian-opt-01",
            "engine": "gaussian",
            "target": "yzw-cluster",
            "backend": "remote",
            "execute": True,
            "remote_workdir": "/scratch/project/gaussian-opt-01",
        }
    )

    assert result["status"] == "blocked"
    assert "project_lease_required" in result["blockers"]
    assert result["side_effects_executed"] is False
    assert result["mutating_side_effects_executed"] is False


def test_compute_router_project_prepare_stages_vasp_before_full_preflight(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    local_bundle = expected_router_run_directory(
        project_root,
        task_id="vasp-01",
        engine="vasp",
        task_family="static",
    )
    local_bundle.mkdir(parents=True)
    local_potcar = local_bundle / "POTCAR"
    local_potcar.write_bytes(b"local POTCAR test fixture\n")
    remote_workdir = "/scratch/project/vasp-01"
    calls: list[tuple[str, str]] = []

    def delegate_tool(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append((server, tool))
        if tool == "vasp_input_bundle_compile":
            return {
                "call_status": "ok",
                "result": {
                    "status": "compiled",
                    "submit_handoff": {
                        "input_bundle_ref": "bundle:vasp-01",
                        "input_bundle_manifest_ref": "manifest:vasp-01",
                        "input_bundle_gate_ref": "gate:vasp-01",
                        "input_bundle_gate_status": "PASS",
                    },
                },
            }
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        if tool == "vasp_materialize_input_bundle":
            return {
                "call_status": "ok",
                "result": {
                    "status": "ok",
                    "readback_verified": True,
                    "materialization_performed": True,
                    "files": [
                        {"relative_path": name, "sha256": f"{name}-hash"}
                        for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
                    ],
                },
            }
        raise AssertionError(f"unexpected delegated tool: {server}/{tool}")

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        calls.append(("compute", "chem_compute_real_run_preflight"))
        assert arguments["workdir"] == remote_workdir
        assert arguments["preflight_arguments"]["workdir"] == remote_workdir
        return {
            "status": "ok",
            "side_effects_executed": False,
            "mutating_side_effects_executed": False,
            "target_result_status": "ok",
        }

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "chem_compute_real_run_preflight", fake_preflight)
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_staging"), "_project_facade_remote_lease_block", lambda *args, **kwargs: None
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-01",
            "engine": "vasp",
            "backend": "remote",
            "target": "yzw-cluster",
            "execute": True,
            "local_bundle_dir": str(local_bundle),
            "remote_workdir": remote_workdir,
            "manifest_path": str(project_root / "manifest.json"),
            "input_bundle_arguments": {
                "task_family": "static",
                "potcar_path": str(local_potcar),
                "write": True,
            },
            "preflight_arguments": {"fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\\n"},
        }
    )

    assert result["status"] == "ok", result.get("blockers", result)
    assert calls == [
        ("vasp", "vasp_input_bundle_compile"),
        ("vasp", "vasp_validate_input_set"),
        ("vasp", "vasp_materialize_input_bundle"),
        ("compute", "chem_compute_real_run_preflight"),
    ]
    assert result["prepare_stages"]["readback_verified"] is True


def test_vasp_materialization_reuses_matching_existing_bundle_without_overwrite(tmp_path: Path) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "bundle"
    destination = tmp_path / "remote-task"
    source.mkdir()
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (source / name).write_text(f"{name}\n", encoding="utf-8")
    arguments = {
        "backend": "local",
        "local_bundle_dir": str(source),
        "remote_workdir": str(destination),
        "manifest_path": str(tmp_path / "manifest.json"),
        "input_bundle_gate_status": "PASS",
    }
    first = mcp_server.materialize_vasp_input_bundle(arguments)
    assert first["status"] == "ok", first
    before = {name: (destination / name).read_bytes() for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR")}
    second = mcp_server.materialize_vasp_input_bundle(arguments)
    assert second["status"] == "ok", second
    assert second["reused_existing_inputs"] is True
    assert second["materialization_performed"] is False
    assert before == {name: (destination / name).read_bytes() for name in before}
    (destination / "OUTCAR").write_text("existing output\n", encoding="utf-8")
    conflict = mcp_server.materialize_vasp_input_bundle(arguments)
    assert conflict["status"] == "BLOCK"
    assert "vasp_materialization_existing_content_conflict" in conflict["blockers"]


@pytest.mark.parametrize("damage", [None, "changed", "extra", "symlink"])
def test_remote_materialization_directory_guard_checks_exact_input_tree(tmp_path: Path, damage) -> None:
    destination = tmp_path / "remote-task"
    expected = []
    for name, data in (("INCAR", b"ENCUT=400\n"), ("POSCAR", b"Si\n")):
        expected.append({
            "relative_path": name,
            "sha256": hashlib.sha256(data).hexdigest(),
            "byte_size": len(data),
        })
    command = load_mcp_module('mcp_vasp_materialization')._build_vasp_materialization_directory_command(str(destination), expected)
    fresh = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    assert fresh.returncode == 0
    (destination / "INCAR").write_bytes(b"ENCUT=400\n")
    (destination / "POSCAR").write_bytes(b"Si\n")
    if damage == "changed":
        (destination / "INCAR").write_bytes(b"ENCUT=401\n")
    elif damage == "extra":
        (destination / "OUTCAR").write_text("existing\n", encoding="utf-8")
    elif damage == "symlink":
        (destination / "POSCAR").unlink()
        (destination / "POSCAR").symlink_to(tmp_path / "outside-poscar")
    before = {path.name: path.read_bytes() for path in destination.iterdir() if path.is_file()}
    result = subprocess.run(["bash", "-c", command], capture_output=True, text=True)
    if damage is None:
        assert result.returncode == 0
        assert "__CHEM_VASP_MATERIALIZATION_REUSED__" in result.stdout
    else:
        assert result.returncode != 0
        assert "__CHEM_VASP_MATERIALIZATION_REUSED__" not in result.stdout
    assert before == {path.name: path.read_bytes() for path in destination.iterdir() if path.is_file()}


def test_remote_vasp_materialization_reuses_verified_task_directory(
    monkeypatch, tmp_path: Path
) -> None:
    mcp_server = load_chem_mcp_server()
    source = tmp_path / "bundle"
    destination = tmp_path / "remote-root" / "task-1"
    source.mkdir()
    for name in ("INCAR", "KPOINTS", "POSCAR", "POTCAR"):
        (source / name).write_text(f"{name}\n", encoding="utf-8")
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_materialization"), "validate_project_lease_scope",
        lambda *args, **kwargs: {"status": "authorized", "remote_root": str(destination.parent), "path_scopes": [str(destination.parent)]},
    )
    monkeypatch.setattr(
        load_mcp_module("mcp_vasp_materialization"), "_prepare_authorized_stage_transfer",
        lambda arguments, **kwargs: (
            None,
            SimpleNamespace(
                resolved_workdir=str(destination),
                transfer=SimpleNamespace(
                    resolved_remote_path=str(destination / "vasp_input_bundle.tgz"),
                    local_path=str(kwargs["local_path"]),
                ),
                authorization={"status": "authorized"},
            ),
        ),
    )
    transfer_calls = []

    def transfer(transfer_request):
        transfer_calls.append(transfer_request)
        Path(transfer_request.resolved_remote_path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(transfer_request.local_path, transfer_request.resolved_remote_path)
        return {"status": "completed"}

    monkeypatch.setattr(load_mcp_module("mcp_vasp_materialization"), "_execute_remote_transfer_put", transfer)
    remote_calls = []

    def remote(**request):
        remote_calls.append(request["tool_id"])
        script = shlex.split(request["remote_command"])[2]
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        return {
            "status": "completed" if result.returncode == 0 else "failed",
            "return_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }

    monkeypatch.setattr(load_mcp_module("mcp_vasp_materialization"), "run_remote_process", remote)
    arguments = {
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": str(destination.parent),
        "project_root": str(tmp_path),
        "local_bundle_dir": str(source),
        "remote_workdir": str(destination),
        "manifest_path": str(tmp_path / "materialization.json"),
        "input_bundle_gate_status": "PASS",
    }
    first = mcp_server.materialize_vasp_input_bundle(arguments)
    assert first["status"] == "ok", first
    before = {path.name: path.read_bytes() for path in destination.iterdir()}
    second = mcp_server.materialize_vasp_input_bundle(arguments)
    assert second["status"] == "ok", second
    assert second["readback_verified"] is True
    assert second["reused_existing_inputs"] is True
    assert second["materialization_performed"] is False
    assert len(transfer_calls) == 1
    assert remote_calls.count("remote-vasp-materialization-unpack") == 1
    assert before == {path.name: path.read_bytes() for path in destination.iterdir()}
    (destination / "OUTCAR").write_text("existing output\n", encoding="utf-8")
    conflict = mcp_server.materialize_vasp_input_bundle(arguments)
    assert conflict["status"] == "BLOCK"
    assert "vasp_materialization_existing_content_conflict" in conflict["blockers"]
    assert len(transfer_calls) == 1


def test_compute_router_project_prepare_vasp_preview_does_not_require_generated_files(
    monkeypatch,
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "controlled")
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    evidence_root = tmp_path / "evidence"
    evidence_root.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence_root))
    (project_root / "03_计算").mkdir()
    local_bundle = expected_router_run_directory(
        project_root,
        task_id="vasp-preview",
        engine="vasp",
        task_family="static",
    )
    calls: list[str] = []

    def delegate_tool(*, server: str, tool: str, arguments: dict[str, object]):
        calls.append(tool)
        if tool == "vasp_input_bundle_compile":
            return {"call_status": "ok", "result": {"status": "preview"}}
        if tool == "generate_potcar_default":
            assert arguments["write"] is False
            return {"call_status": "ok", "result": {"status": "preview"}}
        raise AssertionError(f"unexpected delegated tool: {server}/{tool}")

    def fake_preflight(arguments: dict[str, object]) -> dict[str, object]:
        calls.append("chem_compute_real_run_preflight")
        assert arguments["workdir"] == "/scratch/project/vasp-preview"
        return {"status": "planned", "side_effects_executed": False}

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "chem_compute_real_run_preflight", fake_preflight)

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-preview",
            "engine": "vasp",
            "backend": "remote",
            "remote_workdir": "/scratch/project/vasp-preview",
            "local_bundle_dir": str(local_bundle),
            "input_bundle_arguments": {"task_family": "static"},
            "execute": False,
        }
    )

    assert result["status"] == "planned", result.get("blockers", result)
    assert result["execution_allowed"] is True
    assert result["execution_performed"] is False
    assert result["prepare_stages"]["local_check"]["status"] == "deferred"
    assert result["prepare_stages"]["remote_staging"]["status"] == "planned"
    assert calls == [
        "vasp_input_bundle_compile",
        "generate_potcar_default",
        "chem_compute_real_run_preflight",
    ]
    assert not local_bundle.exists()


def test_compute_router_project_prepare_allows_external_poscar_source_but_not_potcar(
    monkeypatch,
    tmp_path: Path,
) -> None:
    mcp_server = load_chem_mcp_server()
    project_root = tmp_path / "project"
    project_root.mkdir()
    outside_root = tmp_path / "outside"
    outside_root.mkdir()
    outside_poscar = outside_root / "POSCAR"
    outside_poscar.write_text("outside", encoding="utf-8")
    local_potcar = project_root / "POTCAR.fixture"
    local_potcar.write_bytes(b"synthetic potential path fixture\n")
    delegated: list[tuple[str, str, dict[str, object]]] = []

    def delegate_tool(*, server: str, tool: str, arguments: dict[str, object]):
        delegated.append((server, tool, arguments))
        if tool == "vasp_input_bundle_compile":
            return {"call_status": "ok", "result": {"status": "compiled"}}
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        raise AssertionError(f"unexpected delegated tool: {server}/{tool}")

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", delegate_tool)
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "chem_compute_real_run_preflight",
        lambda _arguments: {"status": "planned", "blockers": []},
    )

    result = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-nested-path",
            "engine": "vasp",
            "backend": "local",
            "execute": False,
            "input_bundle_arguments": {
                "poscar_path": str(outside_poscar),
                "potcar_path": str(local_potcar),
            },
        }
    )

    assert result["status"] == "planned", result
    compile_call = next(call for call in delegated if call[1] == "vasp_input_bundle_compile")
    assert compile_call[2]["poscar_path"] == str(outside_poscar.resolve())
    assert Path(compile_call[2]["workdir"]).is_relative_to(project_root)

    rejected = mcp_server.chem_compute_project_prepare(
        {
            "project_root": str(project_root),
            "task_id": "vasp-outside-potcar",
            "engine": "vasp",
            "backend": "local",
            "execute": False,
            "input_bundle_arguments": {"potcar_path": str(outside_root / "POTCAR")},
        }
    )
    assert rejected["status"] == "blocked", rejected
    assert rejected["blockers"] == ["potcar_path_outside_project"]


def test_compute_router_project_facade_projects_scientific_risk_as_warning(
    tmp_path: Path,
) -> None:
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="prepare",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="local",
        delegated={"status": "blocked", "blockers": ["force_not_converged"]},
        execution_allowed=True,
    )

    assert result["status"] == "review"
    assert result["execution_allowed"] is True
    assert result["scientific_warnings"] == ["force_not_converged"]
    assert result["blockers"] == []
    assert result["can_promote_to_success"] is False


def test_compute_router_project_facade_keeps_security_blocker_with_scientific_text(
    tmp_path: Path,
) -> None:
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="prepare",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="local",
        delegated={
            "status": "blocked",
            "blockers": ["authorization_force_not_converged_scope"],
        },
        execution_allowed=True,
        execute_requested=False,
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["execute_requested"] is False
    assert result["blockers"] == ["authorization_force_not_converged_scope"]
    assert result["scientific_warnings"] == []


def test_compute_router_project_facade_filters_non_scientific_warnings(
    tmp_path: Path,
) -> None:
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="prepare",
        project_root=tmp_path,
        task_id="md-warning-separation",
        engine="md",
        workdir=tmp_path / "task",
        backend="local",
        delegated={
            "status": "blocked",
            "blockers": ["authorization_scope_missing"],
            "warnings": ["authorization_scope_missing", "force_not_converged", "backend offline"],
            "scientific_warnings": ["imaginary_mode"],
            "result": {
                "status": "blocked",
                "warnings": ["security_path_escape"],
                "scientific_warnings": ["mlip_extrapolation"],
            },
        },
        execution_allowed=True,
    )

    assert result["status"] == "blocked"
    assert result["execution_allowed"] is False
    assert result["blockers"] == ["authorization_scope_missing"]
    assert result["scientific_warnings"] == [
        "force_not_converged",
        "imaginary_mode",
        "mlip_extrapolation",
    ]


def test_compute_router_project_facade_planned_preview_is_allowed_when_safe(
    tmp_path: Path,
) -> None:
    result = load_mcp_module('mcp_project_context')._project_facade_projection(
        action="submit",
        project_root=tmp_path,
        task_id="vasp-01",
        engine="vasp",
        workdir=tmp_path / "task",
        backend="remote",
        delegated={"status": "planned", "blockers": []},
        execution_allowed=True,
        execute_requested=False,
    )

    assert result["status"] == "planned"
    assert result["execution_allowed"] is True
    assert result["execute_requested"] is False
