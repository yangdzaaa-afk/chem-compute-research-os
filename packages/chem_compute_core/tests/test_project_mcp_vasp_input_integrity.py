from __future__ import annotations

import base64
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from _mcp_test_helpers import import_vasp_server, write_minimal_vasp_input_set


def _write_two_species_inputs(workdir: Path) -> tuple[Path, Path]:
    workdir.mkdir(parents=True, exist_ok=True)
    poscar = workdir / "POSCAR"
    potcar = workdir / "POTCAR"
    poscar.write_text(
        "\n".join(
            [
                "two species input fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Fe O",
                "1 1",
                "Cartesian",
                "0 0 0",
                "1 1 1",
            ]
        ),
        encoding="utf-8",
    )
    potcar.write_bytes(
        b"TITEL = PAW_PBE Fe 01Jan2000\nVRHFIN =Fe: d6\nEnd of Dataset\n"
        b"TITEL = PAW_PBE O 01Jan2000\nVRHFIN =O: p4\nEnd of Dataset\n"
    )
    return poscar, potcar


def _verify_compiled_summary(
    vasp: Any, compiled: dict[str, Any], workdir: Path, *, task_family: str = "neb"
) -> dict[str, Any]:
    handoff = compiled["submit_handoff"]
    refs = {
        name: handoff[name]
        for name in (
            "input_bundle_ref",
            "input_bundle_manifest_ref",
            "input_bundle_gate_ref",
            "final_input_materialization_preflight_ref",
            "materialization_authorization_preview_ref",
        )
    }
    return vasp.verify_vasp_input_bundle_summary(
        handoff["input_bundle_summary"],
        refs=refs,
        gate_status=handoff["input_bundle_gate_status"],
        workdir=str(workdir),
        task_family=task_family,
    )


@pytest.mark.parametrize(
    "mesh",
    ([0, 1, 1], [-1, 1, 1], [1, 2], [1.5, 1, 1], [True, 1, 1]),
)
def test_vasp_kpoints_plan_blocks_invalid_mesh_without_content(mesh: object) -> None:
    vasp = import_vasp_server()

    result = vasp.vasp_kpoints_plan({"strategy": "monkhorst", "mesh": mesh})

    assert result["status"] == "invalid"
    assert result["blockers"] == ["invalid_kpoints"]
    assert result["content"] is None
    assert result["can_promote_to_success"] is False


def test_vasp_kpoints_plan_validates_line_path_and_preserves_supported_modes(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()

    invalid = vasp.vasp_kpoints_plan(
        {
            "strategy": "line",
            "line_path": ["G 0 0 0", "X nope 0 0"],
            "points_per_segment": 0,
        }
    )
    assert invalid["status"] == "invalid"
    assert invalid["content"] is None
    assert set(invalid["blockers"]) == {"invalid_kpoints"}
    assert {
        "line_path_coordinates_must_be_numeric",
        "points_per_segment_must_be_positive_integer",
    }.issubset(invalid["problems"])

    gamma = vasp.vasp_kpoints_plan({"strategy": "gamma"})
    monkhorst = vasp.vasp_kpoints_plan({"strategy": "monkhorst", "mesh": [2, 3, 4]})
    slab = vasp.vasp_kpoints_plan({"strategy": "slab-2d", "mesh": [4, 4, 9]})
    line = vasp.vasp_kpoints_plan({"strategy": "line", "line_path": ["G 0 0 0", "X 0.5 0 0"]})
    assert gamma["mode"] == "Gamma"
    assert "2 3 4" in monkhorst["content"]
    assert "4 4 1" in slab["content"]
    assert line["mode"] == "Line-mode"
    assert line["content"].endswith("G 0 0 0\nX 0.5 0 0\n")

    compiled = vasp.vasp_input_bundle_compile(
        {
            "workdir": str(tmp_path / "invalid-kpoints"),
            "task_family": "static",
            "kpoints": [0, 1, 1],
            "write": True,
        }
    )
    assert compiled["status"] == "BLOCK"
    assert compiled["blockers"] == ["invalid_kpoints"]
    assert compiled["files"] == {}
    assert not (tmp_path / "invalid-kpoints" / "KPOINTS").exists()


def test_generate_potcar_default_preserves_component_bytes_and_rejects_conflict(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "task"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POTCAR").unlink()
    potcar_root = tmp_path / "potentials"
    component = b"TITEL = PAW_PBE H_pv 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n\xff\xfe\x00"
    component_path = potcar_root / "H_pv" / "POTCAR"
    component_path.parent.mkdir(parents=True)
    component_path.write_bytes(component)
    monkeypatch.setattr(
        vasp,
        "validate_vasp_mutation_authorization",
        lambda *_args, **_kwargs: {"status": "authorized", "authorization_id": "fixture"},
    )
    arguments = {
        "workdir": str(workdir),
        "potcar_root": str(potcar_root),
        "potential_family": "PBE",
        "potential_mapping": {"H": "H_pv"},
    }

    preview = vasp.generate_potcar_default(arguments)
    assert preview["status"] == "preview"
    assert preview["files_written"] is False
    assert preview["potcar_written"] is False
    assert not (workdir / "POTCAR").exists()
    assert preview["manifest"]["components"][0]["byte_size"] == len(component)
    assert preview["manifest"]["components"][0]["sha256"] == (
        "sha256:" + hashlib.sha256(component).hexdigest()
    )
    assert preview["manifest"]["combined"]["sha256"] == (
        "sha256:" + hashlib.sha256(component).hexdigest()
    )
    assert component not in json.dumps(preview, ensure_ascii=False).encode("utf-8")

    written = vasp.generate_potcar_default({**arguments, "write": True})
    assert written["status"] == "written"
    assert written["verification"]["status"] == "ok"
    assert (workdir / "POTCAR").read_bytes() == component

    (workdir / "POTCAR").write_bytes(b"preserve existing bytes")
    conflict = vasp.generate_potcar_default({**arguments, "write": True})
    assert conflict["status"] == "blocked"
    assert "potcar_destination_conflict" in conflict["blockers"]
    assert conflict["existing_destination_preserved"] is True
    assert (workdir / "POTCAR").read_bytes() == b"preserve existing bytes"


def test_vasp_input_bundle_manifest_binds_files_identity_family_and_task_family(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    poscar, potcar = _write_two_species_inputs(tmp_path / "source")
    workdir = tmp_path / "compiled"
    compiled = vasp.vasp_input_bundle_compile(
        {
            "workdir": str(workdir),
            "task_family": "neb",
            "poscar_path": str(poscar),
            "potcar_path": str(potcar),
            "potential_family": "PBE",
            "potential_mapping": {"Fe": "Fe", "O": "O"},
            "incar_overrides": {
                "ISPIN": 2,
                "MAGMOM": "1 0",
                "LDAU": ".TRUE.",
                "LDAUU": "4 0",
                "LDAUL": "2 -1",
                "LDAUJ": "0 0",
            },
            "write": True,
        }
    )

    assert compiled["status"] == "compiled"
    assert compiled["submit_handoff"]["input_bundle_gate_status"] == "PASS"
    summary = compiled["submit_handoff"]["input_bundle_summary"]
    manifest = summary["input_identity_manifest"]
    assert manifest["schema"] == "chem.vasp.input-manifest.v1"
    assert manifest["task_family"] == "neb"
    assert manifest["species_order"] == ["Fe", "O"]
    assert manifest["potential_family"] == "PAW_PBE"
    assert manifest["potential_mapping"] == [
        {"element": "Fe", "potential": "Fe"},
        {"element": "O", "potential": "O"},
    ]
    assert set(manifest["file_hashes"]) == {"POSCAR", "POTCAR", "INCAR", "KPOINTS"}
    assert _verify_compiled_summary(vasp, compiled, workdir)["status"] == "PASS"

    task_family_mismatch = _verify_compiled_summary(vasp, compiled, workdir, task_family="static")
    assert "task_family_mismatch" in task_family_mismatch["blockers"]

    original_kpoints = (workdir / "KPOINTS").read_bytes()
    (workdir / "KPOINTS").write_bytes(original_kpoints + b"# drift\n")
    hash_mismatch = _verify_compiled_summary(vasp, compiled, workdir)
    assert "kpoints_hash_mismatch" in hash_mismatch["blockers"]
    (workdir / "KPOINTS").write_bytes(original_kpoints)

    original_poscar = (workdir / "POSCAR").read_text(encoding="utf-8")
    reordered_poscar = original_poscar.replace("Fe O\n1 1\n", "O Fe\n1 1\n")
    (workdir / "POSCAR").write_text(reordered_poscar, encoding="utf-8")
    order_mismatch = _verify_compiled_summary(vasp, compiled, workdir)
    assert {
        "poscar_hash_mismatch",
        "structure_identity_mismatch",
        "species_order_mismatch",
        "potcar_symbol_order_mismatch",
    }.issubset(order_mismatch["blockers"])
    (workdir / "POSCAR").write_text(original_poscar, encoding="utf-8")

    original_potcar = (workdir / "POTCAR").read_bytes()
    (workdir / "POTCAR").write_bytes(original_potcar.replace(b"PAW_PBE", b"PAW_LDA"))
    family_mismatch = _verify_compiled_summary(vasp, compiled, workdir)
    assert "potential_family_mismatch" in family_mismatch["blockers"]
    (workdir / "POTCAR").write_bytes(original_potcar.replace(b"Fe 01Jan2000", b"Fe_pv 01Jan2000"))
    mapping_mismatch = _verify_compiled_summary(vasp, compiled, workdir)
    assert "potential_mapping_mismatch" in mapping_mismatch["blockers"]


def test_vasp_input_bundle_can_defer_licensed_potcar_to_remote_generation(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    poscar, _ = _write_two_species_inputs(tmp_path / "source")
    workdir = tmp_path / "compiled"
    unavailable_local_potcar = tmp_path / "licensed-data-not-installed" / "POTCAR"

    compiled = vasp.vasp_input_bundle_compile(
        {
            "workdir": str(workdir),
            "task_family": "static",
            "poscar_path": str(poscar),
            "potcar_path": str(unavailable_local_potcar),
            "defer_potcar": True,
            "potential_family": "PBE",
            "potential_mapping": {"Fe": "Fe", "O": "O"},
            "write": True,
        }
    )

    assert compiled["status"] == "partial"
    assert compiled["deferred_inputs"] == ["POTCAR"]
    assert compiled["local_potcar_read"] is False
    assert compiled["source_files"]["POTCAR"] is None
    assert compiled["submit_handoff"] is None
    assert not unavailable_local_potcar.exists()
    assert not (workdir / "POTCAR").exists()
    assert (workdir / "POSCAR").is_file()
    assert (workdir / "INCAR").is_file()
    assert (workdir / "KPOINTS").is_file()


def test_vasp_validate_input_set_uses_actual_potcar_order_family_and_mapping(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "validator"
    write_minimal_vasp_input_set(workdir)
    poscar, potcar = _write_two_species_inputs(tmp_path / "source")
    (workdir / "POSCAR").write_bytes(poscar.read_bytes())
    (workdir / "POTCAR").write_bytes(potcar.read_bytes())

    declared_mismatch = vasp.vasp_validate_input_set(
        {
            "workdir": str(workdir),
            "potential_family": "LDA",
            "potential_mapping": {"Fe": "Fe_pv", "O": "O"},
        }
    )
    assert declared_mismatch["status"] == "invalid"
    assert "potential_family_mismatch" in declared_mismatch["problems"]
    assert "potential_mapping_mismatch" in declared_mismatch["problems"]

    (workdir / "POTCAR").write_bytes(
        b"TITEL = PAW_PBE O 01Jan2000\nVRHFIN =O: p4\nEnd of Dataset\n"
        b"TITEL = PAW_PBE Fe 01Jan2000\nVRHFIN =Fe: d6\nEnd of Dataset\n"
    )
    order_mismatch = vasp.vasp_validate_input_set({"workdir": str(workdir)})
    assert order_mismatch["status"] == "invalid"
    assert "potcar_symbol_order_mismatch" in order_mismatch["problems"]


def test_vasp_input_bundle_verification_requires_identity_manifest(tmp_path: Path) -> None:
    vasp = import_vasp_server()
    poscar, potcar = _write_two_species_inputs(tmp_path / "source")
    workdir = tmp_path / "compiled"
    compiled = vasp.vasp_input_bundle_compile(
        {
            "workdir": str(workdir),
            "task_family": "static",
            "poscar_path": str(poscar),
            "potcar_path": str(potcar),
            "write": True,
        }
    )
    handoff = compiled["submit_handoff"]
    summary = dict(handoff["input_bundle_summary"])
    summary.pop("input_identity_manifest")
    refs = {
        name: handoff[name]
        for name in (
            "input_bundle_ref",
            "input_bundle_manifest_ref",
            "input_bundle_gate_ref",
            "final_input_materialization_preflight_ref",
            "materialization_authorization_preview_ref",
        )
    }

    checked = vasp.verify_vasp_input_bundle_summary(
        summary,
        refs=refs,
        gate_status=handoff["input_bundle_gate_status"],
        workdir=str(workdir),
        task_family="static",
    )

    assert checked["status"] == "BLOCK"
    assert "input_identity_manifest_missing" in checked["blockers"]


def test_vasp_task_family_check_does_not_claim_scientific_qualification(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    poscar, potcar = _write_two_species_inputs(tmp_path / "source")
    workdir = tmp_path / "soc"
    compiled = vasp.vasp_input_bundle_compile(
        {
            "workdir": str(workdir),
            "task_family": "soc",
            "poscar_path": str(poscar),
            "potcar_path": str(potcar),
            "potential_family": "PBE",
            "potential_mapping": {"Fe": "Fe", "O": "O"},
            "incar_overrides": {
                "ISPIN": 2,
                "MAGMOM": "1 0",
                "LDAU": ".TRUE.",
                "LDAUU": "4 0",
                "LDAUL": "2 -1",
                "LDAUJ": "0 0",
                "LSORBIT": ".TRUE.",
            },
            "write": True,
        }
    )
    assert compiled["status"] == "compiled"
    incar = (workdir / "INCAR").read_text(encoding="utf-8")
    for setting in ("ISPIN = 2", "MAGMOM = 1 0", "LDAUU = 4 0", "LSORBIT = .TRUE."):
        assert setting in incar

    checked = vasp.vasp_task_family_check(
        {"workdir": str(workdir), "task_family": "soc", "mode": "preflight"}
    )
    assert checked["input_check_status"] in {"passed", "blocked"}
    assert checked["scientific_qualification_status"] == "not_evaluated"
    assert "scientific_qualification_passed" not in checked


def test_generate_remote_potcar_preview_is_explicit_and_write_receipt_is_fixture_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vasp = import_vasp_server()
    monkeypatch.setattr(vasp, "REMOTE_PROJECT_ROOT", "/review/root")
    monkeypatch.setattr(
        vasp,
        "run_remote_process",
        lambda **_kwargs: pytest.fail("preview must not execute remote commands"),
    )
    preview = vasp.generate_remote_potcar_default(
        {"workdir": "/review/root/task", "target": "review-cluster"}
    )
    assert preview["status"] == "preview"
    assert preview["execution_performed"] is False
    assert preview["files_written"] is False
    assert preview["potcar_written"] is False
    assert preview["target"] == preview["profile_target"]
    assert "vaspkit -task 103" in preview["command"]
    assert "module load VASPKIT/1.4.0" not in preview["command"]
    assert preview["profile_receipt"] == {
        "name": "vaspkit_default",
        "target": "review-cluster",
        "module": None,
        "executable": "vaspkit",
        "resolution": "remote_login_path",
    }

    content_hash = hashlib.sha256(b"verified fixture POTCAR").hexdigest()
    calls: dict[str, Any] = {}

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        calls.update(kwargs)
        return {
            "status": "completed",
            "exit_code": 0,
            "target": kwargs["target"],
            "stdout": (
                "__CHEM_POTCAR_RESULT__|exists=1|non_empty=1|size=23|"
                f"sha256={content_hash}|task_exit=0\n"
            ),
            "stderr": "fixture diagnostic",
        }

    monkeypatch.setattr(
        vasp, "validate_vasp_mutation_authorization", lambda *_a, **_k: {"status": "authorized"}
    )
    monkeypatch.setattr(vasp, "run_remote_process", fake_run_remote_process)
    monkeypatch.setattr(
        vasp,
        "vasp_potcar_verify_order",
        lambda args: {
            "status": "ok",
            "species_order": ["Fe"],
            "poscar_symbols": ["Fe"],
            "potcar_symbols": ["Fe"],
            "potential_family": "PAW_PBE",
            "potential_mapping": [{"element": "Fe", "potential": "Fe"}],
            "potcar_sha256": "sha256:" + content_hash,
            "problems": [],
        },
    )
    receipt = vasp.generate_remote_potcar_default(
        {
            "workdir": "/review/root/task",
            "target": "review-cluster",
            "write": True,
            "authorization_ticket": "fixture-only",
            "potential_family": "PBE",
            "potential_mapping": {"Fe": "Fe"},
        }
    )
    assert receipt["status"] == "written"
    assert receipt["target"] == calls["target"] == receipt["profile_target"]
    assert receipt["command"] == calls["remote_command"]
    assert "module load VASPKIT/1.4.0" not in calls["remote_command"]
    assert receipt["profile_receipt"]["resolution"] == "remote_login_path"
    assert receipt["profile_receipt"]["module"] is None
    assert receipt["exit_code"] == 0
    assert receipt["stdout_summary"]["non_empty"] is True
    assert receipt["stderr_summary"]["non_empty"] is True
    assert receipt["output"]["exists"] is True
    assert receipt["output"]["non_empty"] is True
    assert receipt["output"]["sha256"] == "sha256:" + content_hash
    assert receipt["verification"]["species_order"] == ["Fe"]
    assert receipt["files_written"] is True
    assert receipt["can_promote_to_success"] is False


def test_generate_remote_potcar_blocks_failed_empty_and_truncated_receipts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vasp = import_vasp_server()
    monkeypatch.setattr(vasp, "REMOTE_PROJECT_ROOT", "/review/root")
    monkeypatch.setattr(
        vasp, "validate_vasp_mutation_authorization", lambda *_a, **_k: {"status": "authorized"}
    )
    monkeypatch.setattr(
        vasp,
        "vasp_potcar_verify_order",
        lambda _args: pytest.fail("invalid command output must not reach POTCAR verification"),
    )
    monkeypatch.setattr(
        vasp,
        "run_remote_process",
        lambda **kwargs: {
            "status": "completed",
            "exit_code": 0,
            "target": kwargs["target"],
            "stdout": "__CHEM_POTCAR_RESULT__|exists=0|non_empty=0|size=0|sha256=|task_exit=0\n",
            "stderr": "no POTCAR output",
        },
    )
    empty = vasp.generate_remote_potcar_default(
        {
            "workdir": "/review/root/task",
            "target": "review-cluster",
            "write": True,
            "authorization_ticket": "fixture-only",
        }
    )
    assert empty["status"] == "blocked"
    assert "remote_potcar_missing" in empty["blockers"]
    assert "remote_potcar_empty" in empty["blockers"]
    assert empty["potcar_written"] is False

    content_hash = hashlib.sha256(b"partial").hexdigest()
    monkeypatch.setattr(
        vasp,
        "run_remote_process",
        lambda **kwargs: {
            "status": "completed",
            "exit_code": 0,
            "target": kwargs["target"],
            "stdout": (
                "__CHEM_POTCAR_RESULT__|exists=1|non_empty=1|size=7|"
                f"sha256={content_hash}|task_exit=0\n"
            ),
            "stderr": "",
        },
    )
    monkeypatch.setattr(
        vasp,
        "vasp_potcar_verify_order",
        lambda _args: {
            "status": "invalid",
            "problems": ["potcar_dataset_terminator_mismatch"],
            "potcar_sha256": "sha256:" + content_hash,
        },
    )
    truncated = vasp.generate_remote_potcar_default(
        {
            "workdir": "/review/root/task",
            "target": "review-cluster",
            "write": True,
            "authorization_ticket": "fixture-only",
        }
    )
    assert truncated["status"] == "blocked"
    assert "potcar_dataset_terminator_mismatch" in truncated["blockers"]
    assert truncated["potcar_written"] is True
    assert truncated["can_promote_to_success"] is False


def test_generate_remote_potcar_blocks_execution_target_mismatch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    vasp = import_vasp_server()
    monkeypatch.setattr(vasp, "REMOTE_PROJECT_ROOT", "/review/root")
    monkeypatch.setattr(
        vasp, "validate_vasp_mutation_authorization", lambda *_a, **_k: {"status": "authorized"}
    )
    monkeypatch.setattr(
        vasp,
        "run_remote_process",
        lambda **_kwargs: {
            "status": "completed",
            "exit_code": 0,
            "target": "other-cluster",
            "stdout": "__CHEM_POTCAR_RESULT__|exists=1|non_empty=1|size=1|sha256="
            + hashlib.sha256(b"x").hexdigest()
            + "|task_exit=0\n",
            "stderr": "",
        },
    )
    monkeypatch.setattr(
        vasp,
        "vasp_potcar_verify_order",
        lambda _args: pytest.fail("mismatched target must be blocked before snapshot verification"),
    )

    receipt = vasp.generate_remote_potcar_default(
        {
            "workdir": "/review/root/task",
            "target": "review-cluster",
            "write": True,
            "authorization_ticket": "fixture-only",
        }
    )

    assert receipt["status"] == "blocked"
    assert "remote_execution_target_mismatch" in receipt["blockers"]
    assert receipt["files_written"] is True
    assert receipt["can_promote_to_success"] is False


@pytest.mark.parametrize(
    ("dataset_end_count", "expected_status", "expected_problem"),
    [
        (2, "ok", None),
        (1, "invalid", "potcar_dataset_terminator_mismatch"),
    ],
)
def test_remote_potcar_order_uses_snapshot_integrity_metadata_and_safe_proxy(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    dataset_end_count: int,
    expected_status: str,
    expected_problem: str | None,
) -> None:
    vasp = import_vasp_server()

    poscar_path, potcar_path = _write_two_species_inputs(tmp_path / "remote")
    source_potcar = potcar_path.read_bytes()
    snapshot_dir = tmp_path / "snapshot"
    snapshot_dir.mkdir()
    (snapshot_dir / "POSCAR").write_bytes(poscar_path.read_bytes())
    proxy_path = snapshot_dir / "POTCAR.symbols"
    proxy_path.write_text(
        "TITEL = PAW_PBE Fe 01Jan2000\nVRHFIN =Fe: d6\n"
        "TITEL = PAW_PBE O 01Jan2000\nVRHFIN =O: p4\n",
        encoding="utf-8",
    )
    original_sha256 = hashlib.sha256(source_potcar).hexdigest()
    monkeypatch.setattr(
        vasp,
        "snapshot_remote_single_vasp_workdir",
        lambda **_kwargs: {
            "status": "ok",
            "local_workdir": snapshot_dir,
            "files": [
                {
                    "name": "POSCAR",
                    "exists": True,
                    "size": poscar_path.stat().st_size,
                    "sha256": hashlib.sha256(poscar_path.read_bytes()).hexdigest(),
                },
                {
                    "name": "POTCAR",
                    "exists": True,
                    "size": len(source_potcar),
                    "sha256": original_sha256,
                    "dataset_end_count": dataset_end_count,
                },
            ],
            "execution": {},
        },
    )

    result = vasp.vasp_potcar_verify_order(
        {
            "backend": "remote",
            "target": "review-cluster",
            "poscar_path": str(poscar_path),
            "potcar_path": str(potcar_path),
            "require_complete": True,
        }
    )

    assert result["status"] == expected_status, result
    assert result["potcar_sha256"] == "sha256:" + original_sha256
    assert (
        result["potcar_sha256"] != "sha256:" + hashlib.sha256(proxy_path.read_bytes()).hexdigest()
    )
    assert result["potcar_byte_size"] == len(source_potcar)
    assert result["potcar_dataset_end_count"] == dataset_end_count
    assert result["snapshot_potcar_path"].endswith("POTCAR.symbols")
    assert not (snapshot_dir / "POTCAR").exists()
    if expected_problem:
        assert expected_problem in result["problems"]
    else:
        assert result["problems"] == []


@pytest.mark.parametrize("explicit_root", [True, False])
def test_generated_remote_potcar_verification_keeps_the_effective_root(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, explicit_root: bool
) -> None:
    vasp = import_vasp_server()
    root = "/review/request" if explicit_root else "/review/configured"
    monkeypatch.setattr(vasp, "REMOTE_PROJECT_ROOT", "" if explicit_root else root)
    poscar, potcar = _write_two_species_inputs(tmp_path / "snapshot")
    original_hash = hashlib.sha256(potcar.read_bytes()).hexdigest()
    original_size = potcar.stat().st_size
    potcar.rename(potcar.with_name("POTCAR.symbols"))

    def snapshot(**kwargs):
        assert kwargs.get("remote_root") == root
        return {
            "status": "ok",
            "local_workdir": poscar.parent,
            "files": [{"name": "POTCAR", "sha256": original_hash,
                       "size": original_size, "dataset_end_count": 2}],
            "execution": {},
        }

    monkeypatch.setattr(vasp, "snapshot_remote_single_vasp_workdir", snapshot)
    monkeypatch.setattr(
        vasp, "validate_vasp_mutation_authorization", lambda *_a, **_k: {"status": "authorized"}
    )
    monkeypatch.setattr(
        vasp, "run_remote_process", lambda **kwargs: {
            "status": "completed", "exit_code": 0, "target": kwargs["target"],
            "stdout": "__CHEM_POTCAR_RESULT__|exists=1|non_empty=1|"
                      f"size={original_size}|sha256={original_hash}|task_exit=0\n",
        }
    )
    result = vasp.generate_remote_potcar_default({
        "target": "review-cluster", "workdir": root + "/task", "write": True,
        **({"remote_root": root} if explicit_root else {}),
    })
    assert result["status"] == "written", result
    assert result["verification"]["species_order"] == ["Fe", "O"]
    assert result["verification"]["potcar_sha256"] == "sha256:" + original_hash
    assert not (poscar.parent / "POTCAR").exists()


def test_remote_snapshot_decoder_preserves_potcar_integrity_metadata_without_materializing(
    tmp_path: Path,
) -> None:
    import_vasp_server()
    from chem_mcp_shared import decode_remote_snapshot_stdout

    raw = b"licensed POTCAR payload"
    digest = hashlib.sha256(raw).hexdigest()
    summary = b"TITEL = PAW_PBE Fe 01Jan2000\nVRHFIN =Fe: d6\n"
    stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|POTCAR|{len(raw)}|metadata_only|{digest}",
            "__CHEM_POTCAR_META__|dataset_end_count|1",
            "__CHEM_FILE_SUMMARY__|POTCAR",
            base64.b64encode(summary).decode("ascii"),
            "__CHEM_ENDSUMMARY__",
        ]
    )
    destination = tmp_path / "snapshot"

    metadata = decode_remote_snapshot_stdout(stdout, destination)

    assert metadata["POTCAR"]["sha256"] == digest
    assert metadata["POTCAR"]["size"] == len(raw)
    assert metadata["POTCAR"]["dataset_end_count"] == 1
    assert (destination / "POTCAR").exists() is False
