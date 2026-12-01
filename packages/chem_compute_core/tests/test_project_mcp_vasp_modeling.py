from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
from chem_compute_core.contracts import (
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)


def _binding(kind: str, ref: str, payload: dict[str, object]) -> ScientificDecisionBinding:
    return ScientificDecisionBinding(
        decision_kind=kind,
        decision_ref=ref,
        version=1,
        content_sha256=scientific_decision_content_sha256(kind, ref, 1, payload),
        payload=payload,
    )


def _bound_context() -> ScientificDecisionContext:
    workflow = "workflow-1"
    method = _binding(
        "method_decision",
        "method-1",
        {
            "method_decision_id": "method-1",
            "selected_workflow_ref": workflow,
            "method_profile_ref": "pbe",
        },
    )
    modeling = _binding(
        "modeling_decision",
        "modeling-1",
        {"modeling_decision_id": "modeling-1", "selected_workflow_ref": workflow},
    )
    parameter = _binding(
        "parameter_decision_set",
        "parameter-1",
        {
            "parameter_decision_set_id": "parameter-1",
            "selected_workflow_ref": workflow,
            "domain": "structure",
            "parameter_values": {"surface_model": "candidate"},
        },
    )
    research = _binding(
        "research_decision_package",
        "rdp-1",
        {
            "research_decision_package_id": "rdp-1",
            "method_decision_ref": method.decision_ref,
            "modeling_decision_ref": modeling.decision_ref,
            "parameter_decision_set_refs": [parameter.decision_ref],
        },
    )
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=research,
        method_decision=method,
        modeling_decision=modeling,
        parameter_decision_sets=[parameter],
    )
    return ScientificDecisionContext(
        research_decision_package_ref=research.decision_ref,
        method_decision_ref=method.decision_ref,
        modeling_decision_ref=modeling.decision_ref,
        parameter_decision_set_refs=(parameter.decision_ref,),
        research_decision_package_version=research.version,
        research_decision_package_sha256=research.content_sha256,
        method_decision_version=method.version,
        method_decision_sha256=method.content_sha256,
        modeling_decision_version=modeling.version,
        modeling_decision_sha256=modeling.content_sha256,
        parameter_decision_set_versions=(parameter.version,),
        parameter_decision_set_sha256=(parameter.content_sha256,),
        task_graph_ref="graph-1",
        task_node_ref="node-1",
        task_center_admission_ref="admission-1",
        state_center_snapshot_ref="snapshot-1",
        state_center_snapshot_sha256="e" * 64,
        decision_consumption=consumption,
    )


def _vasp_module():
    tools_root = Path(__file__).resolve().parents[3] / "tools" / "mcp"
    if str(tools_root) not in sys.path:
        sys.path.insert(0, str(tools_root))
    return importlib.import_module("servers.vasp")


def test_existing_chem_vasp_server_publishes_local_modeling_tools() -> None:
    vasp = _vasp_module()
    tools = {tool.name: tool for tool in vasp.tools()}
    expected = {
        "vasp_modeling_profile",
        "vasp_modeling_slab_candidates",
        "vasp_modeling_adsorption_sites",
        "vasp_modeling_adsorbate_candidates",
        "vasp_modeling_supercell",
        "vasp_modeling_defect_candidates",
        "vasp_modeling_neb_interpolate",
        "vasp_modeling_geometry_preoptimize",
        "vasp_modeling_neb_optimize",
        "vasp_modeling_phonon_displacements",
        "vasp_modeling_phonon_analyze",
        "vasp_modeling_elastic_strains",
        "vasp_modeling_elastic_analyze",
        "vasp_modeling_defect_formation_energy",
        "vasp_modeling_pyxtal_candidates",
        "vasp_modeling_genetic_search",
        "vasp_modeling_preoptimize_candidates",
        "vasp_modeling_structure_screen_preview",
        "vasp_modeling_rank_candidates",
        "vasp_modeling_reevaluation_render",
    }
    assert expected <= set(tools)


def test_public_neb_interpolation_returns_hash_bound_full_path_handoff() -> None:
    _vasp_module()
    import chem_mcp_server
    from chem_compute_vasp.modeling import (
        LocalStructureSnapshot,
        NebCandidatePath,
        review_neb_candidate_path,
    )

    initial = LocalStructureSnapshot.from_payload(
        structure_id="neb-initial",
        species=("Cu",),
        lattice_angstrom=((8, 0, 0), (0, 8, 0), (0, 0, 8)),
        fractional_coordinates=((0.1, 0.1, 0.1),),
    )
    final = initial.model_copy(
        update={
            "structure_id": "neb-final",
            "fractional_coordinates": ((0.2, 0.1, 0.1),),
        }
    )
    response = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_modeling_neb_interpolate",
            "execution_mode": "assist",
            "arguments": {
                "request_id": "public-neb-path",
                "initial_structure": initial.model_dump(mode="json"),
                "final_structure": final.model_dump(mode="json"),
                "intermediate_image_count": 2,
            },
        }
    )
    assert response["call_status"] == "ok"
    result = response["result"]
    path = NebCandidatePath.model_validate(result["neb_path"])
    assert len(result["candidates"]) == 2
    assert path.initial_structure == initial
    assert path.final_structure == final
    review = review_neb_candidate_path(path)
    assert review["status"] == "ok"
    assert len(review["images"]) == 4
    assert review["publication_ready"] is False


def test_modeling_tools_use_the_existing_authority_schema() -> None:
    _vasp_module()
    import chem_mcp_server
    from execution_authority import execution_authority_required

    tools = chem_mcp_server.build_tools("vasp")
    for name, tool in tools.items():
        if not name.startswith("vasp_modeling_") or name == "vasp_modeling_profile":
            continue
        assert execution_authority_required(server="vasp", tool=name, mode="controlled")
        schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="controlled")
        assert "decision_context" in schema["required"]
        assert (
            "research_decision_package_ref" in schema["properties"]["decision_context"]["required"]
        )


def test_local_structure_candidates_allow_assist_without_decision_context() -> None:
    _vasp_module()
    import chem_mcp_server
    from chem_compute_vasp.modeling import LocalStructureSnapshot
    from execution_authority import execution_authority_required

    tool = chem_mcp_server.build_tools("vasp")["vasp_modeling_slab_candidates"]
    assert not execution_authority_required(server="vasp", tool=tool.name, mode="assist")
    assist_schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="assist")
    assert "decision_context" not in assist_schema.get("required", [])
    controlled_schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="controlled")
    assert "decision_context" in controlled_schema["required"]

    source_structure = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    result = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "execution_mode": "assist",
            "arguments": {
                "request_id": "assist-slab",
                "source_structure": source_structure.model_dump(mode="json"),
                "miller_index": [1, 1, 1],
                "min_slab_size_angstrom": 4,
                "min_vacuum_size_angstrom": 12,
            },
        }
    )
    assert result["status"] == "ok", result
    payload = result["result"]
    assert payload["qualification_ceiling"] == "engineering_validation"
    assert "exploratory_structure_output_has_engineering_validation_ceiling" in payload["warnings"]
    assert payload["candidates"][0]["decision_context"] is None


def test_structure_screen_tool_publishes_schema_and_runs_fixture_preview() -> None:
    _vasp_module()
    import chem_mcp_server
    from chem_compute_vasp.modeling import (
        CandidateManifestEntry,
        CandidateStructureManifest,
        LocalStructureSnapshot,
    )
    from execution_authority import execution_authority_required

    tool = chem_mcp_server.build_tools("vasp")["vasp_modeling_structure_screen_preview"]
    assert not execution_authority_required(
        server="vasp", tool=tool.name, mode="assist"
    )
    assist_schema = chem_mcp_server.mcp_tool_input_schema("vasp", tool, mode="assist")
    assert {"manifest", "mode", "backend", "metric", "unit", "top_k"} <= set(
        assist_schema["properties"]
    )
    controlled_schema = chem_mcp_server.mcp_tool_input_schema(
        "vasp", tool, mode="controlled"
    )
    assert "decision_context" in controlled_schema["required"]

    project_tool = chem_mcp_server.build_tools("compute")[
        "chem_compute_project_structure_screen"
    ]
    assert not execution_authority_required(
        server="compute", tool=project_tool.name, mode="assist"
    )
    assert execution_authority_required(
        server="compute", tool=project_tool.name, mode="controlled"
    )
    project_schema = chem_mcp_server.mcp_tool_input_schema(
        "compute", project_tool, mode="assist"
    )
    assert {"manifest", "mode", "backend", "metric", "unit", "top_k"} <= set(
        project_schema["properties"]
    )
    local_mlip_schema = project_schema["properties"]["local_mlip"]
    assert local_mlip_schema["anyOf"][0]["$ref"].endswith("LocalMLIPScreeningSpec")
    local_mlip_spec_schema = project_schema["$defs"]["LocalMLIPScreeningSpec"]
    assert {"model_id", "weights_path", "weights_sha256", "device"} <= set(
        local_mlip_spec_schema["required"]
    )
    assert local_mlip_spec_schema["properties"]["model_id"]["enum"] == [
        "chgnet",
        "sevennet",
        "mattersim",
        "mace",
        "matgl",
        "orb",
        "upet",
    ]
    controlled_project_schema = chem_mcp_server.mcp_tool_input_schema(
        "compute", project_tool, mode="controlled"
    )
    assert "decision_context" in controlled_project_schema["required"]

    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="fixture-copper",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="mcp-screen-fixture",
        source_kind="fixture",
        source_ref="fixture:mcp-screen",
        candidates=(
            CandidateManifestEntry(
                candidate_id="cu-one",
                source_ref="fixture:mcp-screen/candidate:cu-one",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    result = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": tool.name,
            "execution_mode": "assist",
            "arguments": {
                "manifest": manifest.model_dump(mode="json"),
                "mode": "preview",
                "backend": "ase_emt",
                "metric": "potential_energy",
                "unit": "eV",
                "top_k": 1,
                "tie_break": "score_ascending_candidate_id",
                "failure_policy": "fail_all",
                "receipt_ttl_seconds": 600,
            },
        }
    )
    assert result["status"] == "ok", result
    assert result["result"]["status"] == "planned"
    assert result["result"]["local_backend_executed"] is False

    project_result = project_tool.handler(
        {
            "manifest": manifest.model_dump(mode="json"),
            "mode": "preview",
            "backend": "ase_emt",
            "metric": "potential_energy",
            "unit": "eV",
            "top_k": 1,
            "tie_break": "score_ascending_candidate_id",
            "failure_policy": "fail_all",
            "receipt_ttl_seconds": 600,
        }
    )
    assert project_result["status"] == "planned", project_result
    assert project_result["local_backend_executed"] is False


def test_local_mlip_weight_directory_hash_is_deterministic_and_checked(tmp_path: Path) -> None:
    _vasp_module()
    from chem_compute_vasp.modeling import LocalMLIPScreeningSpec
    from servers.vasp_modeling_tools import _verified_local_mlip_path

    weights = tmp_path / "matgl-model"
    weights.mkdir()
    (weights / "state.pt").write_bytes(b"state")
    (weights / "model.json").write_bytes(b"metadata")
    expected = hashlib.sha256(
        b"model.json\0metadata" + b"state.pt\0state"
    ).hexdigest()
    spec = LocalMLIPScreeningSpec(
        model_id="matgl",
        weights_path=str(weights),
        weights_sha256=expected,
        device="cpu",
    )

    resolved, actual = _verified_local_mlip_path(spec)

    assert resolved == weights.resolve()
    assert actual == expected
    with pytest.raises(ValueError, match="local_mlip_weights_sha256_mismatch"):
        _verified_local_mlip_path(spec.model_copy(update={"weights_sha256": "0" * 64}))


def test_local_mlip_runtime_registry_selects_model_compatible_python(tmp_path: Path, monkeypatch) -> None:
    _vasp_module()
    from chem_compute_vasp.modeling import LocalMLIPScreeningSpec
    from servers.vasp_modeling_tools import (
        _local_mlip_runtime_profile,
        _resolve_local_mlip_runtime,
    )

    base_python = tmp_path / "python-base"
    base_python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    base_python.chmod(0o755)
    mace_python = tmp_path / "mace-py312" / "bin" / "python"
    mace_python.parent.mkdir(parents=True)
    mace_python.symlink_to(base_python)
    compat_python = tmp_path / "python-compat"
    compat_python.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    compat_python.chmod(0o755)
    monkeypatch.setenv(
        "CHEM_LOCAL_MLIP_PYTHONS",
        json.dumps(
            {
                "mace-py312": {"python": str(mace_python), "models": ["mace"]},
                "compat-py312": {"python": str(compat_python), "models": ["matgl"]},
            }
        ),
    )
    mace = LocalMLIPScreeningSpec(
        model_id="mace",
        weights_path="/tmp/mace.model",
        weights_sha256="a" * 64,
        device="cpu",
    )
    runtime_id, executable, error = _resolve_local_mlip_runtime(mace)
    assert (runtime_id, executable, error) == ("mace-py312", str(mace_python), None)
    profile = _local_mlip_runtime_profile()
    assert profile["status"] == "ok"
    assert profile["runtimes"]["mace-py312"]["models"] == ["mace"]

    incompatible = mace.model_copy(update={"python_environment": "compat-py312"})
    assert _resolve_local_mlip_runtime(incompatible)[2] == (
        "local_mlip_model_not_registered_in_python_environment"
    )
    missing = mace.model_copy(update={"python_environment": "not-registered"})
    assert _resolve_local_mlip_runtime(missing)[2] == "local_mlip_python_environment_not_registered"


def test_local_mlip_registered_worker_binds_scores_forces_and_relaxed_structure(
    tmp_path: Path, monkeypatch
) -> None:
    _vasp_module()
    from chem_compute_vasp.modeling import (
        CandidateManifestEntry,
        CandidateStructureManifest,
        LocalMLIPScreeningSpec,
        LocalStructureSnapshot,
        StructureScreeningRequest,
    )
    from servers.vasp_modeling_tools import _screen_with_registered_local_mlip_runtime

    weights = tmp_path / "mace.model"
    weights.write_bytes(b"checked-local-model")
    weights_sha256 = hashlib.sha256(weights.read_bytes()).hexdigest()
    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="copper",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="mace-worker-fixture",
        source_kind="fixture",
        source_ref="fixture:mace-worker",
        candidates=(
            CandidateManifestEntry(
                candidate_id="cu-one",
                source_ref="fixture:mace-worker/candidate:cu-one",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    request = StructureScreeningRequest(
        manifest=manifest,
        mode="execute_local",
        backend="local_mlip",
        local_mlip=LocalMLIPScreeningSpec(
            model_id="mace",
            weights_path=str(weights),
            weights_sha256=weights_sha256,
            device="cpu",
            optimizer_id="FIRE",
            fmax_ev_per_angstrom=0.02,
            max_steps=3,
            python_environment="mace-py312",
        ),
        metric="potential_energy",
        unit="eV",
        top_k=1,
        tie_break="score_ascending_candidate_id",
        failure_policy="fail_all",
        receipt_ttl_seconds=600,
    )
    calls = []

    def fake_run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=json.dumps(
                {
                    "status": "ok",
                    "package_version": "0.3.16",
                    "records": [
                        {
                            "candidate_id": "cu-one",
                            "energy_ev": -1.25,
                            "forces_ev_per_angstrom": [[0.1, 0.2, 0.3]],
                            "fractional_coordinates": [[0.01, 0, 0]],
                            "optimizer_converged": False,
                            "optimizer_steps": 3,
                        }
                    ],
                }
            ),
            stderr="",
        )

    monkeypatch.setattr(subprocess, "run", fake_run)
    receipt, package_version, actual_weights = _screen_with_registered_local_mlip_runtime(
        request,
        runtime_id="mace-py312",
        python_executable="/registered/python-mace",
    )
    assert len(calls) == 1
    assert calls[0][0][1] == "-I"
    assert calls[0][0][2].endswith("tools/mcp/local_mlip_worker.py")
    assert calls[0][1]["timeout"] == 600
    score = receipt.candidate_scores[0]
    assert score.score == -1.25
    assert score.forces_ev_per_angstrom == ((0.1, 0.2, 0.3),)
    assert score.optimized_structure is not None
    assert score.optimized_structure.fractional_coordinates == ((0.01, 0.0, 0.0),)
    assert score.optimizer_converged is False
    assert package_version == "0.3.16"
    assert actual_weights == weights_sha256
    assert receipt.backend_version == "mace==0.3.16;runtime=mace-py312"


def test_structure_screen_top_k_overflow_returns_candidate_count_without_exception():
    _vasp_module()
    from servers.vasp_modeling_tools import vasp_modeling_structure_screen_preview

    result = vasp_modeling_structure_screen_preview(
        {"manifest": {"candidates": [{}, {}, {}, {}, {}]}, "top_k": 8}
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["top_k_exceeds_candidate_count"]
    assert result["candidate_count"] == 5
    assert result["requested_top_k"] == 8
    assert result["local_backend_executed"] is False


def test_project_structure_screen_top_k_overflow_returns_structured_blocker(monkeypatch):
    _vasp_module()
    import chem_mcp_server

    monkeypatch.setattr(
        chem_mcp_server,
        "chem_compute_call_tool",
        lambda _: pytest.fail("invalid top_k must be blocked before delegation"),
    )

    result = chem_mcp_server.chem_compute_project_structure_screen(
        {"manifest": {"candidates": [{}, {}, {}, {}, {}]}, "top_k": 8}
    )

    assert result["status"] == "blocked"
    assert result["blockers"] == ["top_k_exceeds_candidate_count"]
    assert result["candidate_count"] == 5
    assert result["requested_top_k"] == 8
    assert result["local_backend_executed"] is False


def test_incomplete_remote_native_vasp_bundle_selects_existing_daily_potcar_route(tmp_path):
    _vasp_module()
    import project_host
    from mcp_project_adapters import _remote_vasp_bundle_using_legacy_potcar

    project = tmp_path / "project"
    bundle = project / "03_计算" / "legacy-task"
    bundle.mkdir(parents=True)
    for name in ("POSCAR", "INCAR", "KPOINTS"):
        (bundle / name).write_text("fixture\n")
    arguments = {
        "project_root": str(project),
        "task_id": "vasp-legacy-1",
        "engine": "vasp",
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": "/scratch/project",
        "remote_workdir": "/scratch/project/tasks/vasp-legacy-1",
        "source_directory": "03_计算/legacy-task",
    }

    routed = _remote_vasp_bundle_using_legacy_potcar(arguments)

    assert routed["local_bundle_dir"] == "03_计算/legacy-task"
    assert "source_directory" not in routed
    native_arguments = {
        **arguments,
        "_project_preparation_plan": {"engine_adapter_version": "chem.compute.vasp.native.v1"},
    }
    assert _remote_vasp_bundle_using_legacy_potcar(native_arguments) == native_arguments
    assert project_host.native_application_result(
        "prepare", {**arguments, "_project_preparation_plan": {"engine_adapter_version": "daily.vasp.v1"}},
        executor=lambda **_: pytest.fail("saved legacy task must remain on its prepared adapter"),
        transfer=lambda **_: pytest.fail("saved legacy task must remain on its prepared adapter"),
    ) is None


def test_remote_vasp_potcar_fallback_keeps_complete_and_out_of_layout_bundles_unchanged(tmp_path):
    _vasp_module()
    from mcp_project_adapters import _remote_vasp_bundle_using_legacy_potcar

    project = tmp_path / "project"
    complete = project / "03_计算" / "complete-task"
    complete.mkdir(parents=True)
    for name in ("POSCAR", "INCAR", "KPOINTS", "POTCAR"):
        (complete / name).write_text("fixture\n")
    outside_layout = project / "01_原始" / "incomplete-task"
    outside_layout.mkdir(parents=True)
    for name in ("POSCAR", "INCAR", "KPOINTS"):
        (outside_layout / name).write_text("fixture\n")
    linked_potential = project / "03_计算" / "linked-potential-task"
    linked_potential.mkdir(parents=True)
    for name in ("POSCAR", "INCAR", "KPOINTS"):
        (linked_potential / name).write_text("fixture\n")
    (linked_potential / "POTCAR").symlink_to(complete / "POTCAR")

    common = {
        "project_root": str(project),
        "engine": "vasp",
        "backend": "remote",
        "target": "test-cluster",
        "remote_root": "/scratch/project",
        "remote_workdir": "/scratch/project/tasks/test",
    }
    complete_arguments = {**common, "source_directory": "03_计算/complete-task"}
    outside_arguments = {**common, "source_directory": "01_原始/incomplete-task"}
    symlink_arguments = {**common, "source_directory": "03_计算/linked-potential-task"}

    assert _remote_vasp_bundle_using_legacy_potcar(complete_arguments) == complete_arguments
    assert _remote_vasp_bundle_using_legacy_potcar(outside_arguments) == outside_arguments
    assert _remote_vasp_bundle_using_legacy_potcar(symlink_arguments) == symlink_arguments


def test_project_structure_screen_wrapper_strips_router_metadata(monkeypatch) -> None:
    _vasp_module()
    import chem_mcp_server
    import mcp_project_preparation
    from chem_compute_core.execution_mode import ExecutionMode
    from chem_compute_vasp.modeling import (
        CandidateManifestEntry,
        CandidateStructureManifest,
        LocalStructureSnapshot,
    )

    snapshot = LocalStructureSnapshot.from_payload(
        structure_id="controlled-fixture",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    manifest = CandidateStructureManifest.issue(
        manifest_id="controlled-project-screen",
        source_kind="fixture",
        source_ref="fixture:controlled-project-screen",
        candidates=(
            CandidateManifestEntry(
                candidate_id="copper",
                source_ref="fixture:controlled-project-screen/candidate:copper",
                structure_sha256=snapshot.content_sha256,
                structure=snapshot,
            ),
        ),
    )
    decision_context = {
        "research_decision_package_ref": "rdp:fixture",
        "research_decision_package_version": 1,
        "research_decision_package_sha256": "a" * 64,
        "method_decision_ref": "method:fixture",
        "method_decision_version": 1,
        "method_decision_sha256": "b" * 64,
        "modeling_decision_ref": "modeling:fixture",
        "modeling_decision_version": 1,
        "modeling_decision_sha256": "c" * 64,
        "parameter_decision_set_refs": ["parameters:fixture"],
        "parameter_decision_set_versions": [1],
        "parameter_decision_set_sha256": ["d" * 64],
        "task_graph_ref": "task-graph:fixture",
        "task_node_ref": "task-node:fixture",
        "task_center_admission_ref": "admission:fixture",
        "state_center_snapshot_ref": "snapshot:fixture",
        "state_center_snapshot_sha256": "e" * 64,
    }
    execution_binding = {"attempt_ref": "attempt:fixture"}
    delegated_calls = []
    monkeypatch.setattr(
        mcp_project_preparation, "active_execution_mode", lambda: ExecutionMode.CONTROLLED
    )
    monkeypatch.setattr(
        mcp_project_preparation,
        "chem_compute_call_tool",
        lambda arguments: delegated_calls.append(arguments)
        or {"call_status": "ok", "result": {"status": "planned"}},
    )

    result = chem_mcp_server.chem_compute_project_structure_screen(
        {
            "project_root": "/tmp/fixture",
            "manifest": manifest.model_dump(mode="json"),
            "mode": "preview",
            "backend": "ase_emt",
            "metric": "potential_energy",
            "unit": "eV",
            "top_k": 1,
            "tie_break": "score_ascending_candidate_id",
            "failure_policy": "fail_all",
            "receipt_ttl_seconds": 300,
            "decision_context": decision_context,
            "execution_mode": "controlled",
            "execution_binding": execution_binding,
        }
    )

    assert result["status"] == "planned"
    assert len(delegated_calls) == 1
    delegated = delegated_calls[0]
    assert delegated["execution_mode"] == "controlled"
    assert delegated["decision_context"] == decision_context
    assert delegated["execution_binding"] == execution_binding
    assert "project_root" not in delegated["arguments"]
    assert "decision_context" not in delegated["arguments"]
    assert "execution_binding" not in delegated["arguments"]


def test_adsorbate_recipe_runs_generator_screening_and_in_memory_vasp_preview(monkeypatch) -> None:
    _vasp_module()
    import chem_mcp_server
    import servers.vasp_modeling_tools as vasp_modeling_tools
    from chem_compute_campaign.autonomous_orchestration import (
        AutonomousResearchRequest,
        orchestrate_autonomous_research,
    )
    from chem_compute_campaign.workflow_recipe_registry import (
        VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
        default_workflow_recipe_registry,
    )
    from chem_compute_vasp.modeling import (
        AdsorbateModelingRequest,
        LocalModelCandidate,
        LocalStructureSnapshot,
    )

    slab = LocalStructureSnapshot.from_payload(
        structure_id="ag-111",
        species=["Ag"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.5, 0.5, 0.5]],
        constraints=[[0]],
    )
    adsorbate = LocalStructureSnapshot.from_payload(
        structure_id="no2",
        species=["N", "O", "O"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.5, 0.5, 0.5], [0.62, 0.5, 0.5], [0.44, 0.6, 0.5]],
        pbc=(False, False, False),
    )
    request = AdsorbateModelingRequest(
        request_id="ag-no2",
        slab=slab,
        adsorbate=adsorbate,
        distance_angstrom=2,
        site_kinds=("ontop",),
        coverage_fractions=(1.0,),
        max_configurations=2,
    )
    candidate_structure = LocalStructureSnapshot.from_payload(
        structure_id="ag-no2-candidate",
        species=["O", "Ag", "N", "O"],
        lattice_angstrom=[[8, 0, 0], [0, 8, 0], [0, 0, 8]],
        fractional_coordinates=[[0.2, 0.3, 0.4], [0.5, 0.5, 0.5], [0.25, 0.3, 0.4], [0.3, 0.3, 0.4]],
        constraints=[[1]],
        atom_identity=[
            {"source_index": 10, "parent_source_index": 0, "element": "O", "role": "adsorbate", "constraint_identity": "free"},
            {"source_index": 3, "parent_source_index": 1, "element": "Ag", "role": "substrate", "constraint_identity": "fixed:0"},
            {"source_index": 11, "parent_source_index": 2, "element": "N", "role": "adsorbate", "constraint_identity": "free"},
            {"source_index": 12, "parent_source_index": 3, "element": "O", "role": "adsorbate", "constraint_identity": "free"},
        ],
    )
    generated = LocalModelCandidate.issue(
        candidate_id="ag-no2-candidate",
        operation="adsorbate_coverage_enumeration",
        source_structure_ref=slab.structure_id,
        structure=candidate_structure,
        decision_context=None,
        algorithm_id="fixture.adsorbate-generator",
        algorithm_version="1",
        input_payload={"request_id": request.request_id},
    )
    generator_calls = []
    monkeypatch.setattr(
        vasp_modeling_tools,
        "enumerate_adsorbate_candidates",
        lambda value: generator_calls.append(value) or (generated,),
    )

    screen_payloads = []
    compute_tools = chem_mcp_server.build_tools("compute")

    def invoke_project_screen(tool_name, arguments):
        assert tool_name == "chem_compute_project_structure_screen"
        assert "manifest" not in arguments
        response = chem_mcp_server.invoke_mcp_tool(
            server="compute",
            requested_tool=tool_name,
            tools=compute_tools,
            arguments={"project_root": "/tmp/fixture", **arguments},
            execution_mode="assist",
        )
        assert response["call_status"] == "ok", response
        payload = response["payload"]
        screen_payloads.append(payload)
        return payload

    result = orchestrate_autonomous_research(
        AutonomousResearchRequest(
            research_question="Prescreen generated Ag/NO2 adsorption candidates",
            available_resources={"project_root": "/tmp/fixture"},
            execute_requested=True,
            recipe_id=VASP_ADSORBATE_STRUCTURE_SCREENING_RECIPE_ID,
            recipe_inputs={
                "adsorbate_request": request.model_dump(mode="json"),
                "mode": "execute_local",
                "backend": "ase_emt",
                "metric": "potential_energy",
                "unit": "eV",
                "top_k": 1,
                "tie_break": "score_ascending_candidate_id",
                "failure_policy": "fail_all",
                "receipt_ttl_seconds": 300,
            },
        ),
        invoke_project_screen,
        recipe_registry=default_workflow_recipe_registry(),
    )

    assert result.status == "completed", result.model_dump(mode="json")
    assert len(generator_calls) == 1
    assert len(screen_payloads) == 1
    payload = screen_payloads[0]
    generation = payload["candidate_generation"]
    prescreen = payload["prescreen_receipt"]
    preview = payload["vasp_prepare_preview"]
    assert generation["status"] == "ok"
    assert generation["manifest_sha256"] == payload["manifest_sha256"]
    assert prescreen["manifest_sha256"] == payload["manifest_sha256"]
    assert prescreen["candidate_scores"][0]["structure_sha256"] == candidate_structure.content_sha256
    assert preview["selected_candidates"][0]["candidate_id"] == generated.candidate_id
    selected = preview["selected_candidates"][0]
    assert selected["element_order"] == ["O", "Ag", "N"]
    silver = next(row for row in selected["atom_rows"] if row["element"] == "Ag")
    assert silver["source_index"] == 3
    assert silver["selective_dynamics"] == [False, False, False]
    assert payload["vasp_calculation_performed"] is False
    assert payload["would_write"] is False
    assert payload["scheduler_submit_performed"] is False
    assert payload["manifest_issuer_authenticity_verified"] is False


def test_assist_imports_project_confined_remote_mlip_relaxation(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("CHEM_COMPUTE_PROJECT_ROOT", str(tmp_path))
    _vasp_module()
    import chem_mcp_server
    from ase.io import write
    from chem_compute_vasp.modeling import LocalStructureSnapshot
    from chem_compute_vasp.modeling.adapters import snapshot_to_ase

    source = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )
    input_path = tmp_path / "input.extxyz"
    output_path = tmp_path / "relaxed.extxyz"
    write(input_path, snapshot_to_ase(source), format="extxyz")
    relaxed = snapshot_to_ase(source)
    relaxed.positions[0] += [0.01, 0.0, 0.0]
    write(output_path, relaxed, format="extxyz")
    payload = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_modeling_import_remote_mlip_relaxation",
            "execution_mode": "assist",
            "arguments": {
                "candidate_id": "candidate-remote",
                "source_structure": source.model_dump(mode="json"),
                "summary": {
                    "schema_version": "yzw_mlip_relax.v1",
                    "status": "executed",
                    "model": "mace",
                    "model_ref": "mace-mp-0",
                    "input": "/home/gengzi/apps/mlip_runtime/runs/input.extxyz",
                    "output": "/home/gengzi/apps/mlip_runtime/runs/relaxed.extxyz",
                    "atom_count": 1,
                    "energy_ev": -1.25,
                    "force_max_ev_per_ang": 0.02,
                    "converged": True,
                    "steps": 4,
                    "cpu_only": True,
                    "evidence_boundary": "MLIP prescreen only; not final DFT/scientific evidence",
                },
                "input_path": str(input_path),
                "output_path": str(output_path),
                "allowed_local_root": str(tmp_path),
                "model": "mace",
                "model_ref": "mace-mp-0",
                "model_version": "mace-torch==0.3.16",
                "model_weights_sha256": "a" * 64,
            },
        }
    )

    assert payload["status"] == "ok", payload
    assert payload["result"]["record"]["decision_context"] is None
    assert payload["result"]["qualification_ceiling"] == "engineering_validation"


def test_controlled_remote_mlip_import_requires_decision_authority() -> None:
    _vasp_module()
    import chem_mcp_server

    payload = chem_mcp_server.chem_compute_call_tool(
        {
            "server": "vasp",
            "tool": "vasp_modeling_import_remote_mlip_relaxation",
            "execution_mode": "controlled",
            "arguments": {},
        }
    )
    assert payload["status"] == "error"
    assert payload["handler_executed"] is False
    assert payload["error"]["code"] == "decision_authority_required"


def test_controlled_local_structure_candidate_keeps_router_context() -> None:
    _vasp_module()
    from chem_compute_vasp.modeling import LocalStructureSnapshot
    from execution_authority import decision_authority_scope
    from servers.vasp_modeling_tools import vasp_modeling_slab_candidates

    context = _bound_context()
    source_structure = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    ).model_dump(mode="json")

    with decision_authority_scope(context.model_dump(mode="json")):
        result = vasp_modeling_slab_candidates(
            {
                "request_id": "controlled-slab",
                "source_structure": source_structure,
                "miller_index": [1, 1, 1],
                "min_slab_size_angstrom": 4,
                "min_vacuum_size_angstrom": 12,
            }
        )

    assert result["status"] == "ok", result
    assert result["candidates"][0]["decision_context"] is not None
    assert (
        "exploratory_structure_output_has_engineering_validation_ceiling" not in result["warnings"]
    )
