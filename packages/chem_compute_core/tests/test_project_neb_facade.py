"""NEB facade integration; source fixtures are parser evidence, never a real run."""

from __future__ import annotations

import errno
import hashlib
import json
from pathlib import Path, PurePosixPath
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_chem_mcp_server, load_mcp_module
from chem_compute_vasp.modeling import (
    LocalStructureSnapshot,
    NebInterpolationRequest,
    build_neb_candidate_path,
    interpolate_neb_candidates,
    review_neb_candidate_path,
)


@pytest.fixture
def neb_facade(monkeypatch, tmp_path):
    server = load_chem_mcp_server()
    project = tmp_path / "project"
    project.mkdir()
    potcar = project / "POTCAR.fixture"
    potcar.write_text("TITEL = PAW_PBE H 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n")
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(project))
    monkeypatch.setenv("CHEM_COMPUTE_EVIDENCE_ROOT", str(evidence))
    monkeypatch.setenv("CHEM_COMPUTE_EXECUTION_MODE", "assist")
    monkeypatch.delenv("CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT", raising=False)
    initial = LocalStructureSnapshot.from_payload(
        structure_id="facade.initial",
        species=("H",),
        lattice_angstrom=((10, 0, 0), (0, 10, 0), (0, 0, 10)),
        fractional_coordinates=((0.1, 0.1, 0.1),),
    )
    final = initial.model_copy(
        update={
            "structure_id": "facade.final",
            "fractional_coordinates": ((0.15, 0.1, 0.1),),
        }
    )
    request = NebInterpolationRequest(
        request_id="facade-neb",
        initial_structure=initial,
        final_structure=final,
        intermediate_image_count=1,
    )
    path = build_neb_candidate_path(request, interpolate_neb_candidates(request))
    bundle = project / "03_计算" / "Cu111_反应路径_01"
    bundle.parent.mkdir()
    arguments = {
        "project_root": str(project),
        "task_id": "facade-neb",
        "engine": "vasp",
        "task_family": "neb",
        "backend": "local",
        "workdir": str(bundle),
        "local_bundle_dir": str(bundle),
        "neb_path": path.model_dump(mode="json"),
        "execute": False,
        "input_bundle_arguments": {
            "potcar_path": str(potcar), "defer_potcar": True, "prefer_vaspkit": False,
        },
    }
    monkeypatch.setattr(
        load_mcp_module('mcp_project_preparation'),
        "chem_compute_real_run_preflight",
        lambda _: {"status": "planned", "blockers": [], "side_effects_executed": False},
    )
    return SimpleNamespace(
        server=server,
        project=project,
        bundle=bundle,
        arguments=arguments,
        path=path,
        review=review_neb_candidate_path(path),
    )


def test_neb_prepare_preview_runs_real_compiler_and_review_without_input_writes(neb_facade, monkeypatch):
    case = neb_facade
    generated_incar = []
    delegate = case.server.lifecycle_delegate_tool

    def capture_compiler(**kwargs):
        result = delegate(**kwargs)
        if kwargs["tool"] == "vasp_input_bundle_compile":
            assert not result["result"].get("blockers"), result["result"].get("blockers")
            generated_incar.append(result["result"]["files"]["INCAR"]["content"])
        return result

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", capture_compiler)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", capture_compiler)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", capture_compiler)
    result = case.server.chem_compute_project_prepare(case.arguments)
    assert result["status"] == "planned", result
    assert result["execution_performed"] is False
    assert not case.bundle.exists()
    stages = result["prepare_stages"]
    assert stages["neb_review"]["status"] == "ok"
    assert stages["neb_review"]["path_sha256"] == case.path.content_sha256
    assert stages["local_generation"]["profile"] == "neb"
    assert stages["local_generation"]["files"]["INCAR"]["written"] is False
    assert "IMAGES = 1" in generated_incar[0]
    assert "content" not in stages["local_generation"]["files"]["INCAR"]
    assert "IMAGES" not in stages["local_generation"]["missing_incar_parameter_reasons"]
    assert "ENCUT" in stages["local_generation"]["missing_incar_parameter_reasons"]


def test_neb_prepare_public_schema_accepts_project_lease_fields(neb_facade):
    case = neb_facade
    tool = next(
        item for item in case.server.compute_router_tools()
        if item.name == "chem_compute_project_prepare"
    )
    errors = case.server.validate_mcp_arguments(
        tool.input_schema,
        {
            "task_id": "neb-authorized-prepare",
            "engine": "vasp",
            "project_lease_path": str(case.project / "lease.yaml"),
            "lease_id": "neb-prepare",
        },
    )
    assert errors == []


def test_neb_prepare_execute_writes_exact_images_when_hardlinks_are_unsupported(
    neb_facade, monkeypatch
):
    case = neb_facade
    source = case.project / "potcar-fixture"
    source.write_text("TITEL = PAW_PBE H 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n")
    import chem_compute_core.file_output

    def unsupported_hardlink(*_args, **_kwargs):
        raise OSError(errno.ENOTSUP, "hard links are unsupported by this filesystem")

    monkeypatch.setattr(chem_compute_core.file_output.os, "link", unsupported_hardlink)
    rejected = case.server.chem_compute_project_prepare(
        {
            **case.arguments,
            "execute": True,
            "input_bundle_arguments": {"potcar_path": str(source)},
        }
    )
    assert rejected["status"] == "blocked", rejected
    generation = rejected["prepare_stages"]["local_generation"]
    assert generation["blockers"] == ["missing_incar_parameter_reasons"]
    assert set(generation["missing_incar_parameter_reasons"]) == {
        "ENCUT", "EDIFF", "IBRION", "POTIM", "LCLIMB", "SPRING",
    }
    assert not case.bundle.exists()
    result = case.server.chem_compute_project_prepare(
        {
            **case.arguments,
            "execute": True,
            "input_bundle_arguments": {
                "potcar_path": str(source),
                "parameter_reasons": {
                    "ENCUT": "每张图像沿用氢原子的相同截断能以固定比较路径能量时的基组。",
                    "EDIFF": "各图像采用同一电子收敛阈值以统一电子误差控制标准。",
                    "IBRION": "用该路径测试指定的简化动力学积分器处理图像坐标。",
                    "POTIM": "用该路径测试指定的短积分步长限制每一步位移。",
                    "LCLIMB": "使路径上能量最高的中间图像向鞍点爬升。",
                    "SPRING": "通过同一弹簧参数维持两端点之间图像的间隔。",
                },
            },
        }
    )
    assert result["status"] == "planned", result
    assert result["prepare_stages"]["local_generation"]["status"] == "compiled"
    assert result["files_written"] is True
    assert result["execution_performed"] is True
    for image in case.review["images"]:
        assert (case.bundle / image["image_id"] / "POSCAR").read_bytes() == image[
            "poscar_content"
        ].encode()
    assert json.loads((case.bundle / "neb-path.json").read_text()) == case.arguments["neb_path"]
    assert (case.bundle / "POSCAR").read_bytes() == (case.bundle / "00/POSCAR").read_bytes()
    assert "IMAGES = 1" in (case.bundle / "INCAR").read_text()


@pytest.mark.parametrize("fault", ["images", "family", "sidecar", "endpoint_hash"])
def test_neb_prepare_rejects_identity_or_image_setting_before_writing(neb_facade, fault):
    case = neb_facade
    arguments = json.loads(json.dumps(case.arguments))
    arguments["execute"] = True
    if fault == "images":
        arguments["input_bundle_arguments"]["incar_overrides"] = {"IMAGES": 2}
    elif fault == "family":
        arguments["input_bundle_arguments"]["task_family"] = "static"
    elif fault == "sidecar":
        case.bundle.mkdir()
        (case.bundle / "neb-path.json").write_text("preserve conflicting file\n")
    else:
        arguments["neb_path"]["request"]["final_structure"]["content_sha256"] = "0" * 64
    result = case.server.chem_compute_project_prepare(arguments)
    assert result["status"].lower() in {"blocked", "block"}, result
    assert not (case.bundle / "INCAR").exists()
    assert not (case.bundle / "00").exists()
    if fault == "sidecar":
        assert (case.bundle / "neb-path.json").read_text() == "preserve conflicting file\n"
    else:
        assert not case.bundle.exists()


@pytest.fixture
def neb_collection(neb_facade, monkeypatch):
    case = neb_facade
    fixture = (
        Path(__file__).resolve().parents[2]
        / "chem_compute_vasp/src/chem_compute_vasp/reference_fixtures/neb_project_qualification"
    )
    names = ["INCAR"]
    for image_id in ("00", "01", "02"):
        names.extend(f"{image_id}/{name}" for name in ("POSCAR", "OSZICAR", "OUTCAR"))
    names.append("01/CONTCAR")
    contents = {name: (fixture / name).read_bytes() for name in names}
    arguments = {
        "project_root": str(case.project),
        "task_id": "fixture-neb-collection",
        "engine": "vasp",
        "task_family": "neb",
        "backend": "remote",
        "target": "cluster.fixture",
        "remote_root": "/validation",
        "remote_workdir": "/validation/fixture-neb-collection",
        "artifact_names": names,
        "local_dir": "03_计算/fixture_neb_01",
        "analysis_kind": "neb",
        "execute": True,
    }
    import project_tasks

    project_tasks.save_task_event(
        arguments, action="submit", result={"status": "submitted", "job_id": "123"}
    )
    calls = []

    def relative(remote_path):
        return str(PurePosixPath(remote_path).relative_to(arguments["remote_workdir"]))

    def resolve(target, path, **kwargs):
        calls.append("resolve")
        return {"status": "completed", "path": path}

    def checksum(arguments):
        calls.append("checksum")
        data = contents[relative(arguments["path"])]
        digest = hashlib.sha256(data).hexdigest()
        return {"status": "completed", "stdout": f"{digest}  {arguments['path']}\n"}

    def transfer(arguments):
        calls.append("transfer")
        destination = Path(arguments["local_path"])
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(contents[relative(arguments["remote_path"])])
        return {
            "status": "completed",
            "local_path": str(destination),
            "resolved_remote_path": arguments["remote_path"],
        }

    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "resolve_remote_transfer_source", resolve)
    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "remote_checksum", checksum)
    monkeypatch.setattr(load_mcp_module("mcp_project_results"), "remote_transfer_get", transfer)
    case.collection_arguments = arguments
    case.contents = contents
    case.calls = calls
    case.output = case.project / arguments["local_dir"]
    return case


def test_neb_nested_collection_reaches_actual_parser_and_reuses_retained_bytes(neb_collection):
    case = neb_collection
    collected = case.server.chem_compute_project_collect(case.collection_arguments)
    assert collected["status"] in {"ok", "collected"}, collected
    assert collected["vasp_collection"]["collection_status"] == "completed"
    for artifact in collected["vasp_collection"]["artifacts"]:
        assert (
            artifact["local_sha256"] == hashlib.sha256(case.contents[artifact["name"]]).hexdigest()
        )
    calls = list(case.calls)
    for _ in range(2):
        result = case.server.chem_compute_project_analyze(case.collection_arguments)
        assert result["status"] == "ok", result
        assert result["output_origin"] == "collected"
        assert result["parser_contract"] == "chem_compute_vasp.neb_observation.v1"
        assert result["analysis_result"]["status"] == "completed"
        assert len(result["analysis_result"]["images"]) == 3
        assert set(result["output_identity"]) == set(case.contents)
        assert result["scientific_qualification_passed"] is False
        assert result["publication_ready"] is False
    assert case.calls == calls


def test_neb_local_import_reaches_actual_parser_with_optional_missing_root_files(neb_collection):
    case = neb_collection
    imported = case.project / "imported-neb-fixture"
    for name, data in case.contents.items():
        destination = imported / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
    result = case.server.chem_compute_project_analyze(
        {
            "project_root": str(case.project),
            "task_id": "imported-neb-fixture",
            "engine": "vasp",
            "task_family": "neb",
            "backend": "local",
            "analysis_kind": "neb",
            "vasp_output_dir": str(imported),
            "execute": True,
        }
    )
    assert result["status"] == "ok", result
    assert result["output_origin"] == "local_import"
    assert result["analysis_result"]["status"] == "completed"
    assert len(result["analysis_result"]["images"]) == 3
    assert result["scientific_qualification_passed"] is False
    assert not case.calls


def test_neb_retained_image_hash_drift_blocks_before_parser_or_download(
    neb_collection, monkeypatch
):
    case = neb_collection
    collected = case.server.chem_compute_project_collect(case.collection_arguments)
    assert collected["status"] in {"ok", "collected"}, collected
    image = case.output / "01/OUTCAR"
    image.write_bytes(image.read_bytes() + b"changed after collection\n")
    calls = list(case.calls)
    monkeypatch.setattr(
        load_mcp_module('mcp_lifecycle_collect'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash drift must block before parser"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_adapters'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash drift must block before parser"),
    )
    monkeypatch.setattr(
        load_mcp_module('mcp_project_results'),
        "lifecycle_delegate_tool",
        lambda **kwargs: pytest.fail("hash drift must block before parser"),
    )
    result = case.server.chem_compute_project_analyze(case.collection_arguments)
    assert result["status"].lower() in {"blocked", "block"}, result
    assert not result.get("analysis_id")
    assert not result.get("output_identity")
    assert case.calls == calls
