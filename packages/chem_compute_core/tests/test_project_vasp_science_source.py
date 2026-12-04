"""Public scientific assessment and continuation use retained collected outputs."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_daily_project_flow as project_cases
from _mcp_router_helpers import load_mcp_module
from test_daily_usability import STATIC_PARAMETER_REASONS, scientific_source

project = project_cases.project


def test_successful_prepare_without_model_identity_clears_previous_binding(project):
    from project_tasks import latest_task, save_task_event

    _, arguments, _ = project
    bound_identity = {
        "schema_version": "chem.compute.vasp-model-identity.v1",
        "model_sha256": "a" * 64,
    }
    save_task_event(
        arguments,
        action="prepare",
        result={"status": "prepared", "model_identity": bound_identity},
    )
    assert latest_task(arguments)["model_identity"] == bound_identity

    save_task_event(arguments, action="prepare", result={"status": "prepared"})

    assert "model_identity" not in latest_task(arguments)


@pytest.mark.parametrize("override", ["omitted", "same", "none", "empty", "changed", "deleted"])
def test_saved_remote_hashes_survive_hydration_and_reject_caller_override(project, override):
    from project_tasks import hydrate_task, latest_task, save_task_event

    _, arguments, _ = project
    expected = {"POTCAR": "a" * 64, "CHGCAR": "b" * 64}
    save_task_event(
        {**arguments, "expected_remote_hashes": expected},
        action="prepare",
        result={"status": "prepared"},
    )
    request = {key: arguments[key] for key in ("project_root", "task_id")}
    overrides = {
        "same": dict(expected),
        "none": None,
        "empty": {},
        "changed": {**expected, "POTCAR": "c" * 64},
        "deleted": {"POTCAR": expected["POTCAR"]},
    }
    if override != "omitted":
        request["expected_remote_hashes"] = overrides[override]
    if override in {"omitted", "same"}:
        hydrated, _ = hydrate_task(request)
        assert hydrated["expected_remote_hashes"] == expected
    else:
        with pytest.raises(ValueError, match=r"^task_context_conflict:expected_remote_hashes$"):
            hydrate_task(request)
    assert latest_task(arguments)["context"]["expected_remote_hashes"] == expected


@pytest.fixture(
    params=[
        pytest.param(("assist", "full"), id="assist-full"),
        pytest.param(("assist", "outputs"), id="assist-outputs"),
        pytest.param(("reproducible", "full"), id="reproducible-full"),
        pytest.param(("reproducible", "outputs"), id="reproducible-outputs"),
    ]
)
def science_source_case(request, project, monkeypatch):
    server, arguments, _ = project
    mode, layout = request.param
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", mode)
    run_directory = Path(arguments["project_root"]) / "03_计算" / "Cu111_纯Cu_结构优化_01"
    arguments.update(
        task_family="relax",
        display_name="Cu111_纯Cu_结构优化",
        remote_name="Cu111_clean_relax",
        remote_workdir="/scratch/project/calculations/Cu111_clean_relax_01",
    )
    arguments, original = scientific_source(arguments, workdir=run_directory)
    original_geometry = (original / "POSCAR").read_bytes()
    final_geometry = original_geometry.replace(b"0 0 0 T T T", b"0.1 0 0 T T T")
    assert final_geometry != original_geometry
    payloads = {
        "OUTCAR": (original / "OUTCAR")
        .read_bytes()
        .replace(b"TOTAL-FORCE", b"energy(sigma->0) = -10.5\nTOTAL-FORCE"),
        "CONTCAR": final_geometry,
    }
    if layout == "full":
        payloads.update(
            {name: (original / name).read_bytes() for name in ("INCAR", "POSCAR", "KPOINTS")}
        )
    (original / "OUTCAR").unlink()
    (original / "CONTCAR").unlink()
    collected_directory = original
    calls = []

    def resolve(target, path, **kwargs):
        calls.append(("resolve", path))
        return {"status": "completed", "path": path}

    def transfer(values):
        name = Path(values["local_path"]).name
        calls.append(("transfer", name))
        destination = Path(values["local_path"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(payloads[name])
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": values["remote_path"],
        }

    def checksum(values):
        name = Path(values["path"]).name
        calls.append(("checksum", name))
        digest = hashlib.sha256(payloads[name]).hexdigest()
        return {"status": "completed", "stdout": f"{digest}  {values['path']}\n"}

    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "resolve_remote_transfer_source", resolve)
    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "remote_transfer_get", transfer)
    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "remote_checksum", checksum)
    return SimpleNamespace(
        server=server,
        arguments=arguments,
        mode=mode,
        layout=layout,
        original=original,
        original_geometry=original_geometry,
        final_geometry=final_geometry,
        payloads=payloads,
        collected_directory=collected_directory,
        calls=calls,
    )


def _public(case, name, arguments):
    response = case.server.invoke_mcp_tool(
        "compute",
        "chem_compute_project_" + name,
        case.server.build_tools("compute"),
        arguments,
        execution_mode=case.mode,
    )
    assert response["call_status"] == "ok", json.dumps(response)
    return response["payload"]


def _collect(case, monkeypatch):
    result = _public(
        case,
        "collect",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "artifact_names": list(case.payloads),
            "local_dir": str(case.collected_directory),
            "execute": True,
        },
    )
    assert result["status"] in {"ok", "collected"}, result
    import project_tasks

    record = project_tasks.latest_task(case.arguments)
    assert record["retained_vasp_collection"]["calculation_id"] == record["calculation_id"]
    assert all((case.collected_directory / name).read_bytes() == content for name, content in case.payloads.items())

    def forbidden(*args, **kwargs):
        pytest.fail("scientific assessment or continuation attempted remote access")

    for name in ("resolve_remote_transfer_source", "remote_transfer_get", "remote_checksum"):
        monkeypatch.setattr(load_mcp_module("mcp_project_results"), name, forbidden)


def test_public_assessment_revalidates_declared_model_in_prepared_task(project):
    from chem_compute_vasp.model_identity import bind_model_identity
    from project_tasks import latest_task, save_task_event

    server, arguments, _ = project
    arguments, source = scientific_source(arguments)
    scientific_spec = {**arguments["scientific_spec"], "model_identity": {
        "adsorbate_name": "H",
        "coverage_monolayers": 0.25,
        "slab_layers": 1,
        "fixed_bottom_layers": 0,
        "lattice_angstrom": [[10, 0, 0], [0, 10, 0], [0, 0, 10]],
        "vacuum_angstrom": 10,
    }}
    case = SimpleNamespace(server=server, mode="assist")
    request = {key: arguments[key] for key in ("project_root", "task_id")}
    unbound = _public(case, "vasp_assess", {**request, "scientific_spec": scientific_spec})
    assert unbound["blockers"] == ["vasp_model_identity_not_prepared"]

    input_identity = latest_task(arguments)["input_identity"]
    bound = bind_model_identity(scientific_spec, input_identity)
    save_task_event(
        {**arguments, "scientific_spec": scientific_spec},
        action="prepare",
        result={"status": "prepared", "input_identity": input_identity, "model_identity": bound},
    )
    assessed = _public(case, "vasp_assess", request)
    assert assessed["status"] == "accepted", assessed
    assert assessed["model_identity"]["model_sha256"] == bound["model_sha256"]

    different_model = {**scientific_spec, "method_version": "2"}
    rejected = _public(case, "vasp_assess", {**request, "scientific_spec": different_model})
    assert rejected["blockers"] == ["vasp_model_identity_changed"]
    (source / "KPOINTS").write_text("different sampling\n")
    changed_input = _public(case, "vasp_assess", request)
    assert changed_input["blockers"] == ["assessed_scientific_input_changed"]


def test_public_collected_source_reaches_actual_assessment_and_continuation(
    science_source_case, monkeypatch
):
    case = science_source_case
    _collect(case, monkeypatch)
    minimal = {"project_root": case.arguments["project_root"], "task_id": case.arguments["task_id"]}
    assessment = _public(case, "vasp_assess", minimal | {"execute": True})
    assert assessment["status"] == "accepted", assessment
    assert assessment["stage"] == "relax", assessment
    assert assessment["geometry"]["blockers"] == [], assessment
    assert assessment["scientific_qualification_passed"] is True
    assert assessment["qualification_ceiling"] == "engineering_validation"
    assert assessment["publication_ready"] is False
    assert "chem.compute.retained-vasp-collection.v1" not in json.dumps(assessment)
    from project_tasks import latest_task, save_task_event, task_recovery_card

    record = latest_task(minimal)
    assert record["action"] == "assess"
    assert record["lifecycle_stage"] == "scientifically_qualified"
    assert record["qualification_ceiling"] == "engineering_validation"
    assert assessment["task_card"]["next_action"] == "done"
    save_task_event(minimal, action="status", result={"status": "completed"})
    assert task_recovery_card(latest_task(minimal))["next_action"] == "done"
    continuation = minimal | {
        "new_task_id": "retained-static-next",
        "new_remote_workdir": "/scratch/project/calculations/Cu111_clean_static_01",
        "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
        "parameter_reasons": STATIC_PARAMETER_REASONS,
        "vasp_version": "6.6.1",
    }
    preview = _public(case, "advance", continuation)
    assert preview["status"] == "planned", preview
    assert "chem.compute.retained-vasp-collection.v1" not in json.dumps(preview)
    destination = Path(preview["next_task"]["workdir"])
    assert destination.relative_to(case.arguments["project_root"]).parts == (
        "03_计算", "Cu111_纯Cu_静态计算_01"
    )
    assert not destination.exists()
    missing = _public(
        case, "advance", continuation | {"execute": True, "parameter_reasons": {}}
    )
    assert missing["blockers"] == ["missing_incar_parameter_reasons"]
    assert set(missing["missing_incar_parameter_reasons"]) == set(STATIC_PARAMETER_REASONS)
    assert not destination.exists()
    prepared = _public(case, "advance", continuation | {"execute": True, "submit_next": False})
    assert prepared["status"] == "stage_inputs_prepared", prepared
    assert not prepared["submission_performed"]
    assert (destination / "POSCAR").read_bytes() == case.final_geometry
    assert (case.original / "POSCAR").read_bytes() == case.original_geometry
    assert (destination / "KPOINTS").read_bytes() == (case.original / "KPOINTS").read_bytes()
    incar = (destination / "INCAR").read_text(encoding="utf-8")
    assert incar == preview["incar_preview"]
    assert any(
        line.startswith("IBRION = -1") and "在已优化结构上只计算静态电子能量。" in line
        for line in incar.splitlines()
    )
    if case.layout == "full":
        assert prepared["next_task"]["remote_input_sources"] == {
            "POTCAR": case.arguments["remote_workdir"] + "/POTCAR"
        }
        assert prepared["next_task"]["expected_remote_hashes"] == {
            "POTCAR": hashlib.sha256((case.original / "POTCAR").read_bytes()).hexdigest()
        }


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_assess_rejects_stage_label_conflicting_with_trusted_incar(
    science_source_case, monkeypatch
):
    case = science_source_case
    _collect(case, monkeypatch)
    result = _public(
        case,
        "vasp_assess",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "stage": "static",
        },
    )
    assert result["status"] == "blocked", result
    assert "scientific_stage_identity_conflict" in json.dumps(result)


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_advance_rejects_conflicting_stage_before_creating_destination(
    science_source_case, monkeypatch
):
    case = science_source_case
    _collect(case, monkeypatch)
    destination = Path(case.arguments["project_root"]) / "03_计算" / "Cu111_纯Cu_静态计算_01"
    result = _public(
        case,
        "advance",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "stage": "static",
            "new_task_id": destination.name,
            "new_remote_workdir": "/scratch/project/calculations/Cu111_clean_static_01",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
            "execute": True,
            "submit_next": False,
        },
    )
    assert result["status"] == "blocked", result
    assert "scientific_stage_identity_conflict" in json.dumps(result)
    assert not destination.exists()


@pytest.mark.parametrize(
    "science_source_case,fault",
    [
        (("assist", "full"), "input"),
        (("assist", "full"), "output"),
        (("assist", "outputs"), "input"),
        (("assist", "outputs"), "output"),
    ],
    indirect=["science_source_case"],
)
def test_retained_science_revalidates_bound_run_inputs_and_outputs(
    science_source_case, monkeypatch, fault
):
    case = science_source_case
    _collect(case, monkeypatch)
    path = case.original / ("POSCAR" if fault == "input" else "OUTCAR")
    path.write_bytes(path.read_bytes() + b"\nchanged after original binding\n")
    result = _public(
        case,
        "vasp_assess",
        {"project_root": case.arguments["project_root"], "task_id": case.arguments["task_id"]},
    )
    assert result["status"] == "blocked", result


@pytest.mark.parametrize("science_source_case", [("assist", "full")], indirect=True)
def test_retained_science_rejects_collected_input_not_matching_original(
    science_source_case, monkeypatch
):
    case = science_source_case
    case.payloads["INCAR"] += b"# different collected input bytes\n"
    result = _public(case, "collect", {
        "project_root": case.arguments["project_root"],
        "task_id": case.arguments["task_id"],
        "artifact_names": list(case.payloads),
        "local_dir": str(case.collected_directory),
        "execute": True,
    })
    assert result["status"] == "blocked", result
    assert "collection_existing_content_conflict:INCAR" in json.dumps(result)
    assert (case.original / "INCAR").read_bytes() != case.payloads["INCAR"]


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_incomplete_retained_outputs_never_fall_back_to_original_workdir(
    science_source_case, monkeypatch
):
    case = science_source_case
    original_contcar = case.payloads.pop("CONTCAR")
    _collect(case, monkeypatch)
    (case.original / "OUTCAR").write_bytes(case.payloads["OUTCAR"])
    (case.original / "CONTCAR").write_bytes(original_contcar)
    minimal = {"project_root": case.arguments["project_root"], "task_id": case.arguments["task_id"]}
    assessment = _public(case, "vasp_assess", minimal)
    assert assessment["status"] == "blocked", assessment
    assert "retained_scientific_outputs_incomplete" in json.dumps(assessment)
    continuation = _public(
        case,
        "advance",
        minimal
        | {
            "new_task_id": "incomplete-source-next",
            "new_remote_workdir": "/scratch/project/calculations/Cu111_clean_static_01",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
            "execute": True,
            "submit_next": False,
        },
    )
    assert continuation["status"] == "blocked", continuation
    assert "retained_scientific_outputs_incomplete" in json.dumps(continuation)
    assert not (
        Path(case.arguments["project_root"]) / "03_计算" / "Cu111_纯Cu_静态计算_01"
    ).exists()


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_retained_science_ignores_caller_substituted_input_workdir(
    science_source_case, monkeypatch
):
    case = science_source_case
    _collect(case, monkeypatch)
    replacement = case.original.with_name("caller-inputs")
    replacement.mkdir()
    for name in ("INCAR", "POSCAR", "KPOINTS"):
        (replacement / name).write_bytes((case.original / name).read_bytes())
    (replacement / "INCAR").write_bytes(b"# caller replacement\nNSW=1\nIBRION=0\n")
    result = _public(
        case,
        "vasp_assess",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "workdir": str(replacement),
        },
    )
    assert result["status"] == "accepted", result
    assert Path(result["input_dir"]) == case.original
    prepared = _public(
        case,
        "advance",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "workdir": str(replacement),
            "new_task_id": "trusted-input-next",
            "new_remote_workdir": "/scratch/project/calculations/Cu111_clean_static_01",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
            "parameter_reasons": STATIC_PARAMETER_REASONS,
            "execute": True,
        },
    )
    assert prepared["status"] == "stage_inputs_prepared", prepared
    destination = Path(prepared["next_task"]["workdir"])
    assert (destination / "POSCAR").read_bytes() == case.final_geometry
    assert b"caller replacement" not in (destination / "INCAR").read_bytes()


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_advance_revalidates_collected_source_after_assessment_before_creating_directory(
    science_source_case, monkeypatch
):
    import project_vasp

    case = science_source_case
    _collect(case, monkeypatch)
    scoped = project_vasp.scoped_paths
    changes = []

    def change_after_assessment(*args, **kwargs):
        result = scoped(*args, **kwargs)
        output = case.collected_directory / "OUTCAR"
        output.write_bytes(output.read_bytes() + b"changed before next directory\n")
        changes.append(True)
        return result

    monkeypatch.setattr(project_vasp, "scoped_paths", change_after_assessment)
    result = _public(
        case,
        "advance",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "new_task_id": "changed-source-next",
            "new_remote_workdir": "/scratch/project/calculations/Cu111_clean_static_01",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
            "parameter_reasons": STATIC_PARAMETER_REASONS,
            "execute": True,
        },
    )
    assert changes, result
    assert result["status"] == "blocked", result
    assert not (
        Path(case.arguments["project_root"]) / "03_计算" / "Cu111_纯Cu_静态计算_01"
    ).exists()


@pytest.mark.parametrize("science_source_case", [("assist", "full")], indirect=True)
def test_static_to_frequency_uses_original_static_poscar_and_retains_remote_potcar_hash(
    science_source_case, monkeypatch
):
    import project_tasks

    case = science_source_case
    incar = b"IBRION=-1\nNSW=0\nISTART=0\nICHARG=2\n"
    (case.original / "INCAR").write_bytes(incar)
    case.payloads["INCAR"] = incar
    potcar_digest = hashlib.sha256((case.original / "POTCAR").read_bytes()).hexdigest()
    (case.original / "POTCAR").unlink()
    project_tasks.save_task_event(
        case.arguments, action="submit_intent", result={"status": "submitted", "job_id": "123"}
    )
    _collect(case, monkeypatch)
    result = _public(
        case,
        "advance",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "stage": "static",
            "new_task_id": "frequency-next",
            "new_remote_workdir": "/scratch/project/calculations/Cu111_clean_phonon_01",
            "stage_incar_overrides": {
                "IBRION": 5,
                "NFREE": 2,
                "NSW": 7,
                "POTIM": 0.015,
                "ISTART": 0,
                "ICHARG": 2,
            },
            "parameter_reasons": {
                "IBRION": "用该已收集静态结构的有限差分计算振动频率。",
                "NFREE": "使用正负两个位移计算中心差分。",
                "NSW": "按当前活动自由度设置足够的离子步上限。",
                "POTIM": "采用该频率测试指定的位移步长。",
                "ISTART": "父静态输入对应的波函数文件未被保留。本阶段重新初始化。",
                "ICHARG": "父静态计算未提供核对过的 CHGCAR。本阶段从原子电荷叠加开始。",
            },
            "execute": True,
        },
    )
    assert result["status"] == "stage_inputs_prepared", result
    next_task = result["next_task"]
    assert not result["submission_performed"]
    assert (Path(next_task["workdir"]) / "POSCAR").read_bytes() == case.original_geometry
    assert (Path(next_task["workdir"]) / "POSCAR").read_bytes() != case.final_geometry
    assert next_task["expected_remote_hashes"]["POTCAR"] == potcar_digest
    hydrated, _ = project_tasks.hydrate_task(
        {"project_root": case.arguments["project_root"], "task_id": "frequency-next"}
    )
    assert hydrated["expected_remote_hashes"]["POTCAR"] == potcar_digest
    assert (
        hydrated["remote_input_sources"]["POTCAR"] == case.arguments["remote_workdir"] + "/POTCAR"
    )


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_explicit_unbound_local_scientific_directory_remains_supported(science_source_case):
    case = science_source_case
    directory = case.original.with_name("explicit-local-result")
    directory.mkdir()
    for name in ("INCAR", "POSCAR", "KPOINTS"):
        (directory / name).write_bytes((case.original / name).read_bytes())
    for name, content in case.payloads.items():
        (directory / name).write_bytes(content)
    result = _public(
        case,
        "vasp_assess",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "source_dir": str(directory),
        },
    )
    assert result["status"] == "accepted", result


@pytest.mark.parametrize("science_source_case", [("assist", "outputs")], indirect=True)
def test_explicit_unbound_local_scientific_directory_cannot_advance(
    science_source_case, monkeypatch
):
    case = science_source_case
    directory = case.original.with_name("explicit-local-result-for-advance")
    directory.mkdir()
    for name in ("INCAR", "POSCAR", "KPOINTS"):
        (directory / name).write_bytes((case.original / name).read_bytes())
    for name, content in case.payloads.items():
        (directory / name).write_bytes(content)
    destination = Path(case.arguments["project_root"]) / "unbound-next"
    result = _public(
        case,
        "advance",
        {
            "project_root": case.arguments["project_root"],
            "task_id": case.arguments["task_id"],
            "source_dir": str(directory),
            "new_task_id": destination.name,
            "new_remote_workdir": "/scratch/project/calculations/unbound_next_01",
            "stage_incar_overrides": {"IBRION": -1, "NSW": 0, "ISTART": 0, "ICHARG": 2},
            "execute": True,
            "submit_next": False,
        },
    )
    assert result["status"] == "blocked", result
    assert "scientific_source_binding_required_for_advance" in json.dumps(result)
    assert not destination.exists()
