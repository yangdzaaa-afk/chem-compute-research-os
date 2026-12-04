from __future__ import annotations

import hashlib
import json
import shlex
import shutil
import subprocess
import tarfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from _mcp_router_helpers import load_mcp_module
from test_daily_project_flow import project as project

POSCAR = "H\n1\n4 0 0\n0 4 0\n0 0 4\nH\n1\nDirect\n0 0 0\n"


@pytest.fixture
def candidate_project(project, monkeypatch):
    server, args, _ = project
    from servers import authorization, vasp, vasp_daily

    lease = authorization.authorization_create_project_lease({
        **args,
        "resource_budget": "nodes<=1; ntasks<=2",
        "walltime_budget": "00:02:00",
        "ttl_seconds": 600,
        "engines": ["vasp"],
        "allowed_operations": ["prepare"],
    })
    assert lease["status"] == "ok", lease
    bundle = Path(args["project_root"]) / "03_计算" / "候选准备_01"
    bundle.mkdir(parents=True)
    for name, content in {
        "INCAR": "ENCUT = 400\n", "KPOINTS": "Mesh\n0\nGamma\n1 1 1\n0 0 0\n",
        "POTCAR": "POTCAR fixture\n",
    }.items():
        (bundle / name).write_text(content)
    args.update({
        "local_bundle_dir": "03_计算/候选准备_01",
        "execute": True,
        "candidate_source": {
            "schema_version": "chem.compute.vasp.candidate-source.v1",
            "candidate_id": "candidate-1",
            "candidate_rank": 1,
            "engineering_score": 1.0,
            "score_unit": "eV",
            "structure_sha256": "a" * 64,
            "manifest_sha256": "b" * 64,
            "screening_receipt_sha256": "c" * 64,
            "screening_output_ref": {"sha256": "c" * 64, "ref_id": "receipt-1"},
            "candidate_preview_sha256": "d" * 64,
            "poscar_sha256": hashlib.sha256(POSCAR.encode()).hexdigest(),
        },
    })
    calls = []
    materialize = server.materialize_vasp_input_bundle

    def delegate(*, server, tool, arguments):
        calls.append(tool)
        if tool == "vasp_input_bundle_compile":
            text = arguments.get("poscar_content")
            if text is None:
                text = Path(arguments["poscar_path"]).read_text()
            if arguments["write"]:
                (bundle / "POSCAR").write_text(text)
            return {"call_status": "ok", "result": {"status": "compiled"}}
        if tool == "vasp_validate_input_set":
            return {"call_status": "ok", "result": {"status": "ok"}}
        assert tool == "vasp_materialize_input_bundle"
        assert not (bundle / "candidate-source.json").exists()
        return {
            "call_status": "ok",
            "result": materialize({
                **arguments, "backend": "local", "remote_workdir": str(bundle.parent / "staged"),
            }),
        }

    def daily(values, *, plan_only=False, expected_plan=None):
        return {"status": "planned", "can_submit": True, "resources": values["resources"]}

    monkeypatch.setattr(load_mcp_module("mcp_project_preparation"), "lifecycle_delegate_tool", delegate)
    monkeypatch.setattr(vasp_daily, "daily_vasp_submit", daily)
    monkeypatch.setattr(vasp, "vasp_potcar_verify_order", lambda _: {
        "status": "ok", "potcar_sha256": "e" * 64, "potcar_byte_size": 16,
        "potential_family": "PBE", "potential_mapping": {"H": "H"},
    })
    return server, args, bundle, calls


@pytest.mark.parametrize("source", ["bundle", "path", "external_path", "preflight_path", "inline"])
def test_selected_candidate_prepares_from_hash_bound_poscar(candidate_project, source):
    server, args, bundle, calls = candidate_project
    # Candidate identity uses normalized POSCAR text across inline and file sources.
    content = POSCAR.rstrip("\n").replace("\n", "\r\n")
    if source == "bundle":
        (bundle / "POSCAR").write_bytes(content.encode())
    elif source in {"path", "external_path", "preflight_path"}:
        selected = (
            bundle.parent.parent.parent / "selected.vasp"
            if source == "external_path" else Path(args["project_root"]) / "selected.vasp"
        )
        selected.write_bytes(content.encode())
        if source == "preflight_path":
            args["input_bundle_arguments"] = {"incar_overrides": {"ENCUT": 400}}
            args["preflight_arguments"] = {"poscar_path": str(selected)}
        else:
            args["input_bundle_arguments"] = {
                "poscar_path": str(selected) if source == "external_path" else "selected.vasp"
            }
    else:
        args["input_bundle_arguments"] = {"poscar_content": content}

    result = server.chem_compute_project_prepare(args)

    assert result["status"] == "planned", result
    assert result["prepare_stages"]["readback_verified"] is True
    sidecar = bundle / "candidate-source.json"
    assert not sidecar.exists()
    assert result["prepare_stages"]["candidate_source"]["sha256"] == hashlib.sha256(
        load_mcp_module('mcp_vasp_input_intent')._project_facade_candidate_source_bytes(args["candidate_source"])
    ).hexdigest()
    assert "candidate-source.json" not in result["prepare_stages"]["input_identity"]
    assert not (bundle.parent / "staged" / sidecar.name).exists()
    assert calls[-1] == "vasp_materialize_input_bundle"


@pytest.mark.parametrize("source", ["bundle", "path", "inline"])
def test_selected_candidate_blocks_poscar_hash_drift(candidate_project, source):
    server, args, bundle, calls = candidate_project
    if source == "bundle":
        (bundle / "POSCAR").write_text(POSCAR)
    elif source == "path":
        (Path(args["project_root"]) / "selected.vasp").write_text(POSCAR)
        args["input_bundle_arguments"] = {"poscar_path": "selected.vasp"}
    else:
        args["input_bundle_arguments"] = {"poscar_content": POSCAR}
    args["candidate_source"]["poscar_sha256"] = "f" * 64

    result = server.chem_compute_project_prepare(args)

    assert result["status"] == "blocked", result
    assert "candidate_source_poscar_hash_mismatch" in result["blockers"]
    assert calls == []
    assert not (bundle / "candidate-source.json").exists()


@pytest.mark.parametrize("damage", ["missing", "changed"])
def test_selected_candidate_requires_matching_poscar_readback(candidate_project, monkeypatch, damage):
    server, args, bundle, _ = candidate_project
    (bundle / "POSCAR").write_text(POSCAR)
    delegate = load_mcp_module("mcp_project_preparation").lifecycle_delegate_tool

    def damaged_materialization(**request):
        result = delegate(**request)
        if request["tool"] == "vasp_materialize_input_bundle":
            files = result["result"]["files"]
            if damage == "missing":
                result["result"]["files"] = [
                    row for row in files if row["name"] != "POSCAR"
                ]
            else:
                for row in files:
                    if row["name"] == "POSCAR":
                        row["sha256"] = "f" * 64
        return result

    monkeypatch.setattr(load_mcp_module('mcp_lifecycle_preflight'), "lifecycle_delegate_tool", damaged_materialization)
    monkeypatch.setattr(load_mcp_module('mcp_project_adapters'), "lifecycle_delegate_tool", damaged_materialization)
    monkeypatch.setattr(load_mcp_module('mcp_project_preparation'), "lifecycle_delegate_tool", damaged_materialization)

    result = server.chem_compute_project_prepare(args)

    assert result["status"] == "blocked", result
    assert "candidate_poscar_readback_mismatch" in result["blockers"]
    assert result["prepare_stages"]["readback_verified"] is False


@pytest.mark.parametrize("damage", [None, "changed", "missing", "without_sidecar"])
def test_real_materializer_transfers_only_runtime_inputs_and_verifies_poscar(
    project, monkeypatch, tmp_path, damage,
):
    server, _, _ = project
    source = tmp_path / "bundle"
    destination = tmp_path / "remote" / "task"
    source.mkdir()
    expected_names = {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    for name in expected_names:
        (source / name).write_text(f"{name}\n")
    sidecar = source / "candidate-source.json"
    if damage != "without_sidecar":
        sidecar.write_text('{"candidate_id":"candidate-1"}\n')
    (source / "notes.txt").write_text("unrelated local file\n")
    monkeypatch.setattr(load_mcp_module('mcp_vasp_materialization'), "validate_project_lease_scope", lambda *args, **kwargs: {
        "status": "authorized",
    })
    monkeypatch.setattr(load_mcp_module('mcp_vasp_materialization'), "_prepare_authorized_stage_transfer", lambda arguments, **kwargs: (
        None,
        SimpleNamespace(
            resolved_workdir=str(destination),
            transfer=SimpleNamespace(
                resolved_remote_path=str(destination / "vasp_input_bundle.tgz"),
                local_path=str(kwargs["local_path"]),
            ),
            authorization={"status": "authorized"},
        ),
    ))
    transfers = []

    def transfer(request):
        with tarfile.open(request.local_path) as archive:
            assert set(archive.getnames()) == expected_names
        shutil.copy2(request.local_path, request.resolved_remote_path)
        transfers.append(request.resolved_remote_path)
        return {"status": "completed"}

    def remote(**request):
        if request["tool_id"] == "remote-vasp-materialization-readback":
            staged_sidecar = destination / "POSCAR"
            if damage == "changed":
                staged_sidecar.write_text('{"candidate_id":"candidate-2"}\n')
            elif damage == "missing":
                staged_sidecar.unlink(missing_ok=True)
        script = shlex.split(request["remote_command"])[2]
        result = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
        return {
            "status": "completed" if result.returncode == 0 else "failed",
            "return_code": result.returncode, "stdout": result.stdout, "stderr": result.stderr,
        }

    monkeypatch.setattr(load_mcp_module('mcp_vasp_materialization'), "_execute_remote_transfer_put", transfer)
    monkeypatch.setattr(load_mcp_module('mcp_transfer_ports'), "run_remote_process", remote)
    monkeypatch.setattr(load_mcp_module('mcp_vasp_materialization'), "run_remote_process", remote)
    arguments = {
        "backend": "remote", "target": "test-cluster",
        "local_bundle_dir": str(source), "remote_workdir": str(destination),
        "manifest_path": str(tmp_path / "materialization.json"),
    }

    result = server.materialize_vasp_input_bundle(arguments)

    if damage in {"changed", "missing"}:
        assert result["status"] == "BLOCK", result
        assert result["readback_verified"] is False
        expected = (
            "vasp_materialization_sha256_mismatch:POSCAR"
            if damage == "changed" else "vasp_materialization_file_missing:POSCAR"
        )
        assert expected in result["blockers"], result
        return
    assert result["status"] == "ok", result
    assert result["readback_verified"] is True
    assert {path.name for path in destination.iterdir()} == expected_names
    assert {row["name"] for row in result["files"]} == expected_names
    assert not (destination / sidecar.name).exists()
    assert result["transfer_summary"]["transferred_files"] == 4
    reused = server.materialize_vasp_input_bundle(arguments)
    assert reused["readback_verified"] is True
    assert reused["reused_existing_inputs"] is True
    assert len(transfers) == 1
    assert reused["transfer_summary"]["transferred_files"] == 0
    assert reused["transfer_summary"]["reused_files"] == 4


def test_selected_candidate_blocks_conflicting_sidecar(candidate_project):
    server, args, bundle, calls = candidate_project
    (bundle / "POSCAR").write_text(POSCAR)
    sidecar = bundle / "candidate-source.json"
    sidecar.write_text('{"candidate_id":"other"}\n')

    result = server.chem_compute_project_prepare(args)

    assert result["status"] == "blocked", result
    assert "candidate_source_sidecar_conflict" in result["blockers"]
    assert json.loads(sidecar.read_text()) == {"candidate_id": "other"}
    assert calls == []


def test_selected_candidate_blocks_remote_poscar_conflict(candidate_project):
    server, args, bundle, calls = candidate_project
    (bundle / "POSCAR").write_text(POSCAR)
    args["remote_input_sources"] = {"POSCAR": "/scratch/project/other/POSCAR"}

    result = server.chem_compute_project_prepare(args)

    assert result["status"] == "blocked", result
    assert "vasp_poscar_source_conflict" in result["blockers"]
    assert calls == []


def test_selected_candidate_can_reuse_only_remote_potcar_source(candidate_project):
    _, args, bundle, _ = candidate_project
    from mcp_vasp_input_intent import _read_preparation_intent

    (bundle / "POSCAR").write_text(POSCAR)
    args = {**args, "remote_input_sources": {"POTCAR": "/scratch/project/parent/POTCAR"}}
    intent, error = _read_preparation_intent(
        args, project_root=Path(args["project_root"]), workdir=bundle, backend="remote",
    )
    assert error is None, error
    assert intent.remote_input_sources == args["remote_input_sources"]
    assert intent.candidate_source_hash


@pytest.mark.parametrize(
    ("case", "blocker"),
    [
        ("missing", "candidate_source_requires_local_poscar_bundle"),
        ("symlink", "authorization_ticket_path_reparse_forbidden"),
        ("traversal", "poscar_path_parent_traversal_forbidden"),
        ("inline_path", "inline_poscar_source_conflict"),
    ],
)
def test_selected_candidate_blocks_unusable_or_conflicting_source(candidate_project, case, blocker):
    server, args, bundle, calls = candidate_project
    if case == "symlink":
        source = bundle.parent / "selected.vasp"
        source.write_text(POSCAR)
        (bundle / "POSCAR").symlink_to(source)
    elif case == "traversal":
        args["input_bundle_arguments"] = {"poscar_path": "../selected.vasp"}
    elif case == "inline_path":
        args["input_bundle_arguments"] = {"poscar_content": POSCAR, "poscar_path": "selected.vasp"}

    result = server.chem_compute_project_prepare(args)

    assert result["status"] == "blocked", result
    assert blocker in result["blockers"]
    assert calls == []
    assert not (bundle / "candidate-source.json").exists()
