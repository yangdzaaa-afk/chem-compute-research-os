from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pytest
from _mcp_test_helpers import (
    call_mcp_tool,
    import_structure_server,
    import_vasp_server,
    initialize_mcp,
    mcp_request,
    parameter_decision_refs,
    start_mcp_server,
    vasp_parameter_reasons_for,
    vasp_submit_input_bundle_refs,
    vasp_submit_structure_package_refs,
    write_adsorption_vasp_input_set,
    write_completed_vasp_task,
    write_minimal_vasp_input_set,
)


def test_vasp_parameter_reason_coverage_blocks_missing_encut_reason() -> None:
    vasp = import_vasp_server()

    payload = vasp.vasp_parameter_reason_coverage(
        {
            "task_family": "static",
            "incar": {"ENCUT": 520, "ISMEAR": 0, "SIGMA": 0.05},
            "parameter_reasons": {
                "ISMEAR": "Semiconductor static calculation uses non-metal smearing.",
                "SIGMA": "Small width keeps electronic occupation stable.",
            },
            "decision_refs": parameter_decision_refs("static"),
        }
    )

    assert payload["gate_status"] == "BLOCK"
    assert "critical_parameter_reasons_missing" in payload["blockers"]
    assert payload["missing_parameters"] == ["ENCUT"]
    assert payload["can_promote_to_success"] is False
    assert payload["publication_ready"] is False


def test_vasp_parameter_reason_coverage_accepts_decision_backed_reasons() -> None:
    vasp = import_vasp_server()

    payload = vasp.vasp_parameter_reason_coverage(
        {
            "task_family": "static",
            "incar": {"ENCUT": 520, "ISMEAR": 0, "SIGMA": 0.05, "EDIFF": "1E-6"},
            "parameter_reasons": {
                "ENCUT": "Chosen from the parameter decision set with a convergence margin.",
                "ISMEAR": "Static semiconductor calculation uses non-metal smearing policy.",
                "SIGMA": "Small smearing width matches the static profile.",
                "EDIFF": "Electronic tolerance follows the selected method profile.",
            },
            "decision_refs": parameter_decision_refs("static"),
        }
    )

    assert payload["gate_status"] == "PASS"
    assert payload["blockers"] == []
    assert payload["missing_parameters"] == []
    assert {item["name"] for item in payload["covered_parameters"]} == {
        "ENCUT",
        "EDIFF",
        "ISMEAR",
        "SIGMA",
    }
    assert payload["decision_source_gate"]["status"] == "PASS"


def test_vasp_submit_schema_keeps_scientific_admission_authority_side() -> None:
    vasp = import_vasp_server()

    tool = next(spec for spec in vasp.tools() if spec.name == "submit_canonical_vasp_task")
    properties = tool.input_schema["properties"]

    caller_controlled_scientific_fields = {
        "adsorbate_indices",
        "slab_indices",
        "fixed_layer_indices",
        "require_selective_dynamics",
        "min_adsorbate_height",
        "min_adsorbate_slab_distance",
        "min_lateral_image_distance",
        "min_vacuum_thickness",
        "parameter_reasons",
    }
    assert set(properties) == {"request_id", "submission_locator", "submission_ref"}
    assert caller_controlled_scientific_fields.isdisjoint(properties)
    assert tool.input_schema["additionalProperties"] is False


def test_vasp_submit_preflight_blocks_missing_parameter_reasons(tmp_path: Path) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "campaign" / "si_relax"
    write_completed_vasp_task(workdir, task_family="relax", logical_task_id="si_relax")
    arguments = {
        "backend": "local",
        "workdir": str(workdir),
        "campaign_root": str(workdir.parent),
        "logical_task_id": "si_relax",
        "task_family": "relax",
        **parameter_decision_refs("si-relax"),
        **vasp_submit_structure_package_refs("si-relax", task_family="relax", workdir=workdir),
        **vasp_submit_input_bundle_refs("si-relax", workdir=workdir, task_family="relax"),
    }

    preflight = vasp.build_vasp_submit_preflight(
        arguments,
        backend="local",
        workdir=str(workdir),
        local_workdir=workdir,
        family="relax",
        logical_task_id="si_relax",
    )

    assert preflight["status"] == "BLOCK"
    assert "parameter_reason_coverage_failed" in preflight["blockers"]
    reason_gate = preflight["parameter_reason_coverage"]
    assert reason_gate["gate_status"] == "BLOCK"
    assert "critical_parameter_reasons_missing" in reason_gate["blockers"]
    assert {"ENCUT", "EDIFF", "ISMEAR", "NSW", "SIGMA"}.issubset(reason_gate["missing_parameters"])


def test_vasp_adsorption_submit_preflight_requires_explicit_constraint_contract(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "campaign" / "adsorption"
    write_adsorption_vasp_input_set(workdir)

    gate = vasp.build_vasp_submit_structure_preflight_gate(
        {"adsorbate_indices": [2]},
        family="adsorption",
        family_workdir=workdir,
    )

    assert gate["status"] == "BLOCK"
    assert {
        "slab_indices_required",
        "fixed_layer_indices_required",
        "selective_dynamics_requirement_missing",
        "min_adsorbate_height_required",
        "min_adsorbate_slab_distance_required",
        "min_lateral_image_distance_required",
        "min_vacuum_thickness_required",
    }.issubset(gate["problems"])


def test_vasp_adsorption_submit_preflight_accepts_exact_explicit_constraint_contract(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "campaign" / "adsorption"
    write_adsorption_vasp_input_set(workdir)
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "adsorption submit constraint fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 F F F",
                "2 0 0 T T T",
                "1 1 2.4 T T T",
            ]
        ),
        encoding="utf-8",
    )

    gate = vasp.build_vasp_submit_structure_preflight_gate(
        {
            "adsorbate_indices": [2],
            "slab_indices": [0, 1],
            "fixed_layer_indices": [0],
            "require_selective_dynamics": True,
            "min_adsorbate_height": 1.0,
            "min_adsorbate_slab_distance": 1.0,
            "min_lateral_image_distance": 6.0,
            "min_vacuum_thickness": 12.0,
            "adsorbate_bond_pairs": [],
        },
        family="adsorption",
        family_workdir=workdir,
    )

    assert gate["status"] == "PASS"
    selective = gate["preflight"]["selective_dynamics"]
    assert selective["actual_fixed_indices"] == [0]
    assert selective["exact_fixed_mask"] is True


def test_vasp_adsorption_submit_preflight_blocks_incomplete_atom_partition(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "campaign" / "adsorption"
    write_adsorption_vasp_input_set(workdir)
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "adsorption incomplete atom partition fixture",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Selective dynamics",
                "Cartesian",
                "0 0 0 F F F",
                "2 0 0 T T T",
                "1 1 2.4 T T T",
            ]
        ),
        encoding="utf-8",
    )

    gate = vasp.build_vasp_submit_structure_preflight_gate(
        {
            "adsorbate_indices": [2],
            "slab_indices": [0],
            "fixed_layer_indices": [0],
            "require_selective_dynamics": True,
            "min_adsorbate_height": 1.0,
            "min_adsorbate_slab_distance": 1.0,
            "min_lateral_image_distance": 6.0,
            "min_vacuum_thickness": 12.0,
        },
        family="adsorption",
        family_workdir=workdir,
    )

    assert gate["status"] == "BLOCK"
    assert "atom_group_partition_incomplete" in gate["problems"]
    assert gate["preflight"]["unassigned_indices"] == [1]


def test_vasp_parameter_reason_coverage_reports_invalid_manual_contract_shape() -> None:
    vasp = import_vasp_server()

    payload = vasp.vasp_parameter_reason_coverage(
        {
            "task_family": "relax",
            "incar": {"ENCUT": 400, "EDIFF": "1E-5", "NSW": 400},
            "manual_reproduction_contract": (
                "Operator-approved lightweight VASP relax settings for this campaign."
            ),
        }
    )

    assert payload["gate_status"] == "BLOCK"
    assert payload["decision_source_gate"]["status"] == "BLOCK"
    assert (
        "manual_reproduction_contract_invalid_type" in payload["decision_source_gate"]["blockers"]
    )
    assert payload["decision_source_gate"]["manual_reproduction_contract"] is None


def test_vasp_neb_reason_coverage_requires_images_and_climb_reasons() -> None:
    vasp = import_vasp_server()

    payload = vasp.vasp_parameter_reason_coverage(
        {
            "task_family": "neb",
            "incar": {"IMAGES": 5, "LCLIMB": ".TRUE.", "SPRING": -5, "ENCUT": 520},
            "parameter_reasons": {
                "ENCUT": "Reuse converged endpoint cutoff.",
                "SPRING": "Negative spring follows VTST NEB convention for this path.",
            },
            "decision_refs": parameter_decision_refs("neb"),
        }
    )

    assert payload["gate_status"] == "BLOCK"
    assert "critical_parameter_reasons_missing" in payload["blockers"]
    assert payload["missing_parameters"] == ["IMAGES", "LCLIMB"]


def test_vasp_chain_consistency_accepts_independent_generated_refs() -> None:
    vasp = import_vasp_server()

    payload = vasp.build_vasp_chain_consistency_gate(
        structure_package_ref="structure-package:06205236714accf8",
        input_bundle_ref="input-bundle:690dff144ea44096",
        method_profile_ref="method-decision:task-0142-si-smoke",
        structure_package_summary={
            "structure_package_ref": "structure-package:06205236714accf8",
        },
        input_bundle_summary={
            "input_bundle_ref": "input-bundle:690dff144ea44096",
        },
        mismatch_prefix="submit_chain",
    )

    assert payload["status"] == "PASS"
    assert payload["blockers"] == []
    assert payload["chain_keys"]["structure"] != payload["chain_keys"]["input"]
    assert payload["cross_artifact_suffix_matching_required"] is False


def test_vasp_submit_chain_blocks_structure_and_poscar_hash_mismatch() -> None:
    vasp = import_vasp_server()

    payload = vasp.build_vasp_submit_chain_consistency_gate(
        structure_package={
            "structure_package_ref": "structure-package:fixture",
            "structure_package_summary": {
                "structure_package_ref": "structure-package:fixture",
                "canonical_structure_hash": "sha256:old-structure",
            },
        },
        input_bundle={
            "input_bundle_ref": "input-bundle:fixture",
            "input_bundle_summary": {
                "input_bundle_ref": "input-bundle:fixture",
                "poscar_content_hash": "sha256:actual-poscar",
            },
        },
        decision_source={
            "mode": "research_decision_package",
            "method_decision_ref": "method-decision:fixture",
        },
    )

    assert payload["status"] == "BLOCK"
    assert "structure_input_poscar_hash_mismatch" in payload["blockers"]
    assert payload["canonical_structure_hash"] == "sha256:old-structure"
    assert payload["poscar_content_hash"] == "sha256:actual-poscar"


def test_vasp_remote_input_bundle_gate_does_not_treat_remote_workdir_as_local() -> None:
    vasp = import_vasp_server()

    payload = vasp.build_vasp_submit_input_bundle_gate(
        {
            "backend": "remote",
            "workdir": "/home/gengzi/yzw/vasp/projects/task_0142/si_static_smoke",
            **vasp_submit_input_bundle_refs("remote-smoke"),
        }
    )

    assert payload["status"] == "PASS"
    assert payload["summary_verified"] is True
    assert payload["summary_blockers"] == []


def test_relax_preflight_allows_optional_structure_review_without_problems(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "campaign" / "si_relax_smoke"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "\n".join(
            [
                "ENCUT=400",
                "EDIFF=1E-5",
                "EDIFFG=-0.03",
                "IBRION=2",
                "ISIF=2",
                "ISMEAR=0",
                "SIGMA=0.05",
                "NSW=1",
            ]
        ),
        encoding="utf-8",
    )

    arguments = {
        "workdir": str(workdir),
        "task_family": "relax",
        "logical_task_id": "si_relax_smoke",
        "manual_reproduction_mode": True,
        "manual_parameter_source_ref": "manual-source:relax-smoke",
        "manual_user_parameter_ref": "manual-parameter-set:relax-smoke",
        "manual_reproduction_qualification_ceiling": "operator_smoke_only",
        "manual_reproduction_forbid_auto_upgrade": True,
        "manual_reproduction_contract": {
            "source_ref": "manual-source:relax-smoke",
            "operator": "fixture-operator",
            "reason": "Reproduce the operator-provided relax settings.",
            "qualification_ceiling": "operator_smoke_only",
            "forbid_claim_evidence": True,
        },
        "parameter_reasons": vasp_parameter_reasons_for(workdir),
        **vasp_submit_structure_package_refs("relax-smoke", task_family="relax", workdir=workdir),
        **vasp_submit_input_bundle_refs("relax-smoke", workdir=workdir, task_family="relax"),
    }
    preflight = vasp.build_vasp_submit_preflight(
        arguments,
        backend="local",
        workdir=str(workdir),
        local_workdir=workdir,
        family="relax",
        logical_task_id="si_relax_smoke",
    )

    assert preflight["status"] == "PASS"
    assert "structure_preflight_failed" not in preflight["blockers"]
    assert preflight["structure_preflight"]["status"] == "REVIEW"
    assert preflight["structure_preflight"]["required_for_task_family"] is False
    assert preflight["structure_preflight"]["problems"] == []


def test_vasp_mcp_parses_oszicar(tmp_path: Path) -> None:
    oszicar = tmp_path / "OSZICAR"
    oszicar.write_text(
        " 1 F= -.12345678E+02 E0= -.12345600E+02 d E =-.100000E-03\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_oszicar", "arguments": {"path": str(oszicar)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["ionic_steps"][0]["step"] == 1
        assert payload["ionic_steps"][0]["free_energy"] == -12.345678
    finally:
        process.kill()


def test_vasp_mcp_outcar_summary_uses_explicit_error_markers(tmp_path: Path) -> None:
    outcar = tmp_path / "OUTCAR"
    outcar.write_text(
        "\n".join(
            [
                " vasp.6.2.1 test fixture",
                " this ordinary sentence mentions an error estimate and should not be fatal",
                " number of electronic steps is a parameter description, not a reached limit",
                " reached required accuracy - stopping structural energy minimisation",
                " General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_outcar_summary", "arguments": {"path": str(outcar)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["completed"] is True
        assert payload["reached_required_accuracy"] is True
        assert payload["nelm_reached"] is False
        assert payload["error_markers"] == []
    finally:
        process.kill()


def test_vasp_mcp_outcar_summary_detects_explicit_failures(tmp_path: Path) -> None:
    outcar = tmp_path / "OUTCAR"
    outcar.write_text(
        "ZBRENT: fatal error in bracketing\nWARNING: NELM reached before convergence\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_outcar_summary", "arguments": {"path": str(outcar)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["nelm_reached"] is True
        assert "zbrent_fatal_error" in payload["error_markers"]
    finally:
        process.kill()


def test_vasp_dag_canonical_and_cost_keep_remote_paths_unresolved() -> None:
    remote_workdir = "/home/gengzi/yzw/vasp/projects/con2c_h2o_ads_static"
    remote_parent = "/home/gengzi/yzw/vasp/projects/con2c_h2o_ads_relax"
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        dag = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": remote_workdir,
                "task_family": "static",
                "parent_workdir": remote_parent,
                "parent_accepted": True,
            },
            1,
        )
        assert dag["status"] == "PASS"
        assert dag["workdir"] == remote_workdir
        assert dag["dependencies"][0]["workdir"] == remote_parent

        canonical = call_mcp_tool(
            process,
            "vasp_canonical_directory_check",
            {
                "backend": "remote",
                "workdir": remote_workdir,
                "campaign_root": "/home/gengzi/yzw/vasp/projects",
                "logical_task_id": "con2c_h2o_ads_static",
                "naming_policy": "snake_case",
            },
            2,
        )
        assert canonical["status"] == "PASS"
        assert canonical["workdir"] == remote_workdir
        assert canonical["canonical_workdir"] == remote_workdir
        assert canonical["canonical_name"] == "con2c_h2o_ads_static"

        cost = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {"backend": "remote", "workdir": remote_workdir, "task_family": "static"},
            3,
        )
        assert cost["status"] == "REVIEW"
        assert cost["workdir"] == remote_workdir
        assert set(cost["missing_inputs"]) >= {"POSCAR", "KPOINTS"}
        assert cost["queue_strategy"]["requires_manual_budget_review"] is True
    finally:
        process.kill()


def test_vasp_dependency_dag_blocks_static_without_relax_parent(tmp_path: Path) -> None:
    write_completed_vasp_task(
        tmp_path,
        task_family="static",
        logical_task_id="static no parent",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {"workdir": str(tmp_path), "task_family": "static", "stage": "acceptance"},
        )

        assert payload["status"] == "BLOCK"
        assert any(
            finding["check_id"] == "dag.static_relax_parent_missing"
            for finding in payload["findings"]
        )
    finally:
        process.kill()


def test_vasp_dependency_dag_accepts_explicit_parent_acceptance() -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": "/remote/static",
                "task_family": "static",
                "parent_workdir": "/remote/relax",
                "parent_accepted": True,
            },
        )

        assert payload["status"] == "PASS"
        assert payload["parent_count"] == 1
        assert payload["dependencies"][0]["accepted"] is True
        assert payload["dependencies"][0]["workdir"] == "/remote/relax"
    finally:
        process.kill()


def test_vasp_dependency_dag_blocks_required_accepted_dependency_unknown() -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": "/remote/campaign/dual_h2o_ads_relax",
                "task_family": "relax",
                "stage": "monitor",
                "dependencies": [
                    {
                        "task_name": "parent_dual_relax",
                        "workdir": "/remote/campaign/parent_dual_relax",
                        "required_status": "accepted",
                        "status": "unknown",
                        "accepted": False,
                    }
                ],
            },
        )

        assert payload["status"] == "BLOCK"
        assert any(
            finding["check_id"] == "dag.required_parent_not_accepted"
            for finding in payload["findings"]
        )
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_estimates_from_poscar_and_kpoints(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "POSCAR").write_text(
        "\n".join(
            [
                "H slab",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 15",
                "H",
                "12",
                "Cartesian",
                *["0 0 0" for _ in range(12)],
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "KPOINTS").write_text(
        "Monkhorst\n0\nMonkhorst-Pack\n4 4 2\n0 0 0\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {"workdir": str(tmp_path), "task_family": "hybrid"},
        )

        assert payload["status"] == "ok"
        assert payload["atom_count"] == 12
        assert payload["kpoint_count"] == 32
        assert payload["cost_score"] > 0
        assert payload["queue_strategy"]["priority_class"] in {
            "standard",
            "expensive",
            "very_expensive",
        }
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_uses_explicit_mesh_aliases_and_resource_hints(
    tmp_path: Path,
) -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {
                "workdir": str(tmp_path),
                "task_family": "relax",
                "atom_count": 87,
                "kpoints_mesh": [3, 3, 1],
                "resource_hints": {"nodes": 1, "ntasks": 104, "cores_per_node": 104},
            },
        )

        assert payload["status"] == "ok"
        assert payload["missing_inputs"] == []
        assert payload["kpoints_mesh"] == [3, 3, 1]
        assert payload["kpoint_count"] == 9
        assert payload["resource_assumption"]["ntasks"] == 104
        assert payload["resource_assumption"]["cores_per_node_assumption"] == 104
        assert payload["cost_score"] is not None
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_reviews_missing_structure_inputs(tmp_path: Path) -> None:
    tmp_path.mkdir(parents=True, exist_ok=True)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {"workdir": str(tmp_path), "task_family": "static"},
        )

        assert payload["status"] == "REVIEW"
        assert payload["missing_inputs"] == ["POSCAR", "KPOINTS"]
        assert payload["queue_strategy"]["priority_class"] == "unknown"
        assert payload["queue_strategy"]["requires_manual_budget_review"] is True
    finally:
        process.kill()


def test_vasp_canonical_directory_check_detects_duplicate_logical_task(tmp_path: Path) -> None:
    canonical = tmp_path / "static-h2"
    duplicate = tmp_path / "static_h2_copy"
    write_completed_vasp_task(canonical, task_family="static", logical_task_id="static h2")
    write_completed_vasp_task(duplicate, task_family="static", logical_task_id="static h2")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_canonical_directory_check",
            {
                "workdir": str(canonical),
                "campaign_root": str(tmp_path),
                "logical_task_id": "static h2",
            },
        )

        assert payload["status"] == "BLOCK"
        assert payload["canonical_workdir"] == str(canonical.resolve())
        assert str(duplicate.resolve()) in payload["duplicate_dirs"]
    finally:
        process.kill()


def test_vasp_canonical_directory_check_accepts_snake_case_policy(tmp_path: Path) -> None:
    workdir = tmp_path / "con2c_h2o_ads_static"
    write_completed_vasp_task(workdir, task_family="static", logical_task_id="con2c_h2o_ads_static")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_canonical_directory_check",
            {
                "workdir": str(workdir),
                "campaign_root": str(tmp_path),
                "logical_task_id": "con2c_h2o_ads_static",
                "naming_policy": "snake_case",
            },
        )

        assert payload["status"] == "PASS"
        assert payload["canonical_name"] == "con2c_h2o_ads_static"
        assert payload["is_canonical"] is True
    finally:
        process.kill()


def test_vasp_compute_task_audit_merges_cross_mcp_sections(tmp_path: Path) -> None:
    parent = tmp_path / "relax-parent"
    current = tmp_path / "static-h2"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax parent")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="static h2",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(current),
                "task_family": "static",
                "stage": "acceptance",
                "campaign_root": str(tmp_path),
                "logical_task_id": "static h2",
            },
        )

        assert payload["status"] in {"PASS", "WARN", "REVIEW", "BLOCK", "FAIL"}
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["canonical_directory"]["status"] == "PASS"
        assert payload["cost_queue"]["status"] == "ok"
        assert {
            "structure",
            "vasp",
            "remote",
            "postprocess",
            "provenance",
            "dependency_dag",
            "cost_queue",
            "canonical_directory",
        }.issubset(payload["sections"])
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_vasp_compute_task_audit_preflight_does_not_require_acceptance_outputs(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "dual_h_oh_dissociated_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nEDIFFG=-0.03\nIBRION=2\nISIF=2\nNSW=400\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "campaign_root": str(tmp_path),
                "task_family": "relax",
                "stage": "preflight",
                "mode": "preflight",
            },
        )

        assert payload["stage"] == "preflight"
        assert payload["vasp"]["mode"] == "preflight"
        assert payload["sections"]["vasp"]["status"] != "BLOCK"
        assert "missing_contcar" not in payload["vasp"]["blockers"]
        assert "missing_oszicar" not in payload["vasp"]["blockers"]
        assert "missing_expected_output_outcar" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_accepts_profile_and_structure_preflight(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "con2c_h2o_ads_relax"
    current = tmp_path / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
        parent_workdir=parent,
    )
    write_adsorption_vasp_input_set(current, title="con2c h2o adsorption static")
    (current / "CONTCAR").write_text(
        (current / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(current),
                "task_family": "static",
                "profile": "group_lightweight_final",
                "structure_preflight": True,
                "adsorbate_indices": [2],
                "slab_indices": [0, 1],
                "naming_policy": "snake_case",
                "campaign_root": str(tmp_path),
                "logical_task_id": "con2c_h2o_ads_static",
            },
        )

        assert payload["canonical_directory"]["status"] == "PASS"
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["structure"]["preflight"]["status"] == "ok"
        assert payload["sections"]["structure_preflight"]["status"] == "PASS"
        assert "runbook_missing_method_profile" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_does_not_require_adsorption_indices_for_static(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "static-h2"
    write_completed_vasp_task(workdir, task_family="static", logical_task_id="static h2")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "static",
                "stage": "acceptance",
                "structure_preflight": True,
            },
        )

        assert payload["sections"]["structure_preflight"]["status"] == "PASS"
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "structure_preflight.adsorbate_indices_required" not in check_ids
        assert all(
            not action.startswith("structure_preflight.adsorbate_indices_required:")
            for action in payload["recommended_actions"]
        )
    finally:
        process.kill()


def test_vasp_compute_task_audit_forces_structure_preflight_for_structure_sensitive_family(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "adsorption"
    write_adsorption_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "adsorption",
                "stage": "acceptance",
            },
        )

        assert payload["sections"]["structure_preflight"]["status"] == "BLOCK"
        assert payload["structure"]["preflight"]["status"] == "invalid"
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "structure_preflight.adsorbate_indices_required" in check_ids
    finally:
        process.kill()


def test_vasp_compute_task_audit_supports_remote_backend_snapshot(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "relax-parent"
    current = tmp_path / "campaign" / "static-h2"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax parent")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="static h2",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(current),
                "task_family": "static",
                "stage": "acceptance",
                "campaign_root": str(tmp_path / "campaign"),
                "logical_task_id": "static h2",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["backend"] == "remote"
        assert payload["remote"]["status"] == "ok"
        assert payload["remote"]["source_workdir"] == str(current)
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["canonical_directory"]["status"] == "PASS"
    finally:
        process.kill()


def test_vasp_compute_task_audit_supports_ssh_backend_snapshot(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "con2c_h2o_ads_relax"
    current = tmp_path / "campaign" / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "ssh",
                "target": "default",
                "workdir": str(current),
                "task_family": "static",
                "stage": "acceptance",
                "campaign_root": str(current.parent),
                "logical_task_id": "con2c_h2o_ads_static",
                "naming_policy": "snake_case",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["backend"] == "remote"
        assert payload["source_workdir"] == str(current)
        assert payload["remote"]["target"] == "yzw-cluster"
        assert payload["remote"]["source_workdir"] == str(current)
        assert payload["remote"]["status"] == "ok"
        assert payload["workdir"] == payload["snapshot_workdir"]
        assert payload["dependency_dag"]["status"] == "PASS"
        assert payload["canonical_directory"]["status"] == "PASS"
    finally:
        process.kill()


def test_vasp_compute_task_audit_runbook_standard_alias_sets_profile(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "con2c_h2o_ads_relax"
    current = tmp_path / "campaign" / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
        parent_workdir=parent,
    )
    write_adsorption_vasp_input_set(current, title="con2c h2o adsorption static")
    (current / "CONTCAR").write_text(
        (current / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(current),
                "task_family": "static",
                "runbook": "group_lightweight_final_standard",
                "naming_policy": "snake_case",
                "campaign_root": str(current.parent),
                "logical_task_id": "con2c_h2o_ads_static",
            },
        )

        assert payload["profile"] == "group_lightweight_final"
        assert "runbook_missing_method_profile" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_running_empty_contcar_uses_poscar_for_structure_preflight(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "running_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nEDIFFG=-0.03\nIBRION=2\nNSW=80\nISIF=2\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text("running\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "relax",
                "stage": "running",
                "structure_preflight": True,
                "adsorbate_indices": [0],
                "slab_indices": [],
            },
        )

        assert payload["structure"]["preflight"]["status"] == "review"
        assert payload["structure"]["preflight"]["structure_source"] == "POSCAR"
        assert (
            "contcar_unusable_fell_back_to_poscar" in payload["structure"]["preflight"]["warnings"]
        )
        assert payload["status"] in {"PASS", "WARN", "RUNNING", "PENDING", "REVIEW"}
    finally:
        process.kill()


def test_vasp_compute_task_audit_remote_fetches_parent_argument_snapshot(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "remote_campaign" / "con2c_h2o_ads_relax"
    current = tmp_path / "remote_campaign" / "con2c_h2o_ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="con2c_h2o_ads_relax")
    write_completed_vasp_task(
        current,
        task_family="static",
        logical_task_id="con2c_h2o_ads_static",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(current),
                "task_family": "static",
                "parent_workdir": str(parent),
                "naming_policy": "snake_case",
                "campaign_root": str(current.parent),
                "logical_task_id": "con2c_h2o_ads_static",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["dependency_dag"]["status"] == "PASS"
        dependency_fetches = payload["remote"]["execution"].get("dependency_fetches", [])
        assert any(fetch["source_workdir"] == str(parent) for fetch in dependency_fetches)
        assert payload["dependency_dag"]["dependencies"][0]["workdir"].endswith(
            "con2c_h2o_ads_relax"
        )
    finally:
        process.kill()


def test_vasp_task_readiness_audit_remote_backend_preserves_source_path(
    tmp_path: Path,
) -> None:
    remote_task = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(remote_task)
    (remote_task / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(remote_task),
                "stage": "relax",
                "task_family": "relax",
                "remote_fixture_mode": "local_snapshot",
            },
            1,
        )

        assert payload["backend"] == "remote"
        assert payload["workdir"] == str(remote_task)
        assert payload["source_workdir"] == str(remote_task)
        assert payload["snapshot_workdir"] != payload["source_workdir"]
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "directory.missing_input.INCAR" not in check_ids
        assert "directory.missing_input.POSCAR" not in check_ids
        assert "directory.missing_input.POTCAR" not in check_ids
        assert "directory.missing_input.KPOINTS" not in check_ids
    finally:
        process.kill()


def test_vasp_compute_task_audit_remote_oversized_outcar_tail_not_missing_output(
    tmp_path: Path,
) -> None:
    remote_task = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(remote_task)
    (remote_task / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8"
    )
    (remote_task / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (remote_task / "OUTCAR").write_text(
        "header\n"
        + ("large progress line\n" * 500)
        + "free  energy   TOTEN  =       -1.00000000 eV\n",
        encoding="utf-8",
    )
    (remote_task / "CONTCAR").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(remote_task),
                "task_family": "relax",
                "stage": "running",
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 1024,
            },
            1,
        )

        assert payload["backend"] == "remote"
        outcar_remote = next(
            item for item in payload["remote"]["files"] if item["name"] == "OUTCAR"
        )
        assert outcar_remote["exists"] is True
        assert outcar_remote["fetched"] is False
        assert outcar_remote["remote_reason"] == "oversized"
        assert "missing_expected_output_outcar" not in payload["vasp"]["blockers"]
        assert payload["status"] in {"PASS", "WARN", "RUNNING", "PENDING", "REVIEW"}
    finally:
        process.kill()


def test_vasp_compute_task_audit_running_relax_without_accuracy_is_monitor_state(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "running_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text("running without final accuracy yet\n", encoding="utf-8")
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "workdir": str(workdir),
                "task_family": "relax",
                "stage": "running",
            },
            1,
        )

        assert payload["vasp"]["status"] == "running"
        assert payload["sections"]["vasp"]["status"] == "RUNNING"
        assert (
            payload["vasp"]["task_readiness_audit"]["sections"]["relax_acceptance"]["status"]
            != "PASS"
        )
        assert payload["risk_level"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["recommended_actions"] == ["monitor"]
        assert "relax.outcar_not_completed" not in payload["vasp"]["blockers"]
        assert "relax.required_accuracy_missing" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_remote_stage_relax_running_evidence_is_monitor_state(
    tmp_path: Path,
) -> None:
    remote_task = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(remote_task)
    (remote_task / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8"
    )
    (remote_task / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (remote_task / "OUTCAR").write_text(
        "header\n"
        + ("large progress line\n" * 500)
        + "free  energy   TOTEN  =       -1.00000000 eV\n",
        encoding="utf-8",
    )
    (remote_task / "CONTCAR").write_text("", encoding="utf-8")
    (remote_task / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "yzw-cluster",
                "workdir": str(remote_task),
                "task_family": "relax",
                "stage": "relax",
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 1024,
                "scheduler_state": "RUNNING",
            },
            1,
        )

        assert payload["backend"] == "remote"
        assert payload["stage"] == "relax"
        assert payload["status"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["risk_level"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["vasp"]["status"] == "running"
        assert payload["sections"]["vasp"]["status"] == "RUNNING"
        assert (
            payload["vasp"]["task_readiness_audit"]["sections"]["relax_acceptance"]["status"]
            != "PASS"
        )
        assert payload["recommended_actions"] == ["monitor"]
        assert "task_readiness_audit_blocked" not in payload["vasp"]["blockers"]
        assert "relax.outcar_not_completed" not in payload["vasp"]["blockers"]
        assert "relax.required_accuracy_missing" not in payload["vasp"]["blockers"]
    finally:
        process.kill()


def test_vasp_compute_task_audit_parent_interface_missing_adsorbate_indices_is_review(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8")
    (workdir / "OUTCAR").write_text("running without final accuracy yet\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_compute_task_audit",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "relax",
                "stage": "relax",
                "model_type": "interface_parent",
                "structure_preflight": True,
                "remote_fixture_mode": "local_snapshot",
                "scheduler_state": "RUNNING",
            },
            1,
        )

        assert payload["status"] in {"RUNNING", "REVIEW", "WARN", "PENDING"}
        assert payload["sections"]["structure_preflight"]["status"] == "REVIEW"
        assert payload["structure"]["preflight"]["status"] == "review"
        assert payload["structure"]["preflight"]["adsorption_rules_applied"] is False
        assert (
            "adsorbate_indices_required"
            not in payload["sections"]["structure_preflight"]["problems"]
        )
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "structure_preflight.adsorbate_indices_required" not in check_ids
    finally:
        process.kill()


def test_vasp_dependency_dag_skips_ghost_parent_when_accepted_dependency_exists() -> None:
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_dependency_dag_check",
            {
                "backend": "remote",
                "workdir": "/remote/campaign/con2c_h2o_ads_static",
                "task_family": "static",
                "stage": "static",
                "parent_workdir": "/remote/campaign/con2c_h2o_ads_relax",
                "dependencies": [
                    {
                        "task_id": "con2c_h2o_ads_relax",
                        "task_family": "relax",
                        "stage": "relax",
                        "accepted": True,
                        "status": "accepted",
                    }
                ],
            },
        )

        assert payload["status"] == "PASS"
        assert payload["parent_count"] == 1
        assert [dependency["task_id"] for dependency in payload["dependencies"]] == [
            "con2c_h2o_ads_relax"
        ]
    finally:
        process.kill()


def test_vasp_submit_preflight_forces_structure_preflight_for_adsorption(
    tmp_path: Path,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "campaign" / "adsorption"
    write_adsorption_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nEDIFFG=-0.03\nNSW=80\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    arguments = {
        "backend": "local",
        "workdir": str(workdir),
        "campaign_root": str(workdir.parent),
        "logical_task_id": "adsorption",
        "task_family": "adsorption",
        "research_decision_package_ref": "research-decision-package:adsorption",
        "method_decision_ref": "method-decision:adsorption",
        "modeling_decision_ref": "modeling-decision:adsorption",
        "parameter_decision_set_ref": "parameter-decision-set:adsorption",
        **vasp_submit_structure_package_refs(
            "adsorption", task_family="adsorption", workdir=workdir
        ),
        **vasp_submit_input_bundle_refs("adsorption", workdir=workdir, task_family="adsorption"),
    }

    preflight = vasp.build_vasp_submit_preflight(
        arguments,
        backend="local",
        workdir=str(workdir),
        local_workdir=workdir,
        family="adsorption",
        logical_task_id="adsorption",
    )

    assert preflight["status"] == "BLOCK"
    assert "structure_preflight_failed" in preflight["blockers"]
    assert preflight["structure_preflight"]["status"] == "BLOCK"
    assert preflight["structure_preflight"]["required_for_task_family"] is True
    assert "adsorbate_indices_required" in preflight["structure_preflight"]["problems"]


def test_vasp_input_bundle_compile_emits_submit_handoff_summary(tmp_path: Path) -> None:
    workdir = tmp_path / "compile" / "ads_static"
    source = tmp_path / "source"
    write_adsorption_vasp_input_set(source)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "project_root": str(tmp_path),
                "workdir": str(workdir),
                "task_family": "static",
                "poscar_path": str(source / "POSCAR"),
                "potcar_path": str(source / "POTCAR"),
                "parameter_reasons": {
                    name: f"输入编译烟测固定 {name} 为静态模板值, 检查交接摘要与输入绑定。"
                    for name in import_vasp_server().INCAR_PROFILE_DEFAULTS["static"]
                },
                "write": True,
            },
        )

        assert payload["status"] == "compiled"
        handoff = payload["submit_handoff"]
        assert handoff["input_bundle_ref"].startswith("input-bundle:")
        assert handoff["input_bundle_gate_status"] == "PASS"
        summary = handoff["input_bundle_summary"]
        assert summary["file_manifest"]["POTCAR"]["content_redacted"] is True
        assert summary["potcar_summary"]["content_preview"] is None
        assert summary["potcar_summary"]["content_redacted"] is True
        assert summary["potcar_summary"]["poscar_symbols"] == ["Pt", "H"]
        assert summary["potcar_summary"]["potcar_symbols"] == ["Pt", "H"]
        assert summary["materialization_preflight"]["final_input_approved"] is False
        assert summary["materialization_preflight"]["materialization_permitted"] is False
    finally:
        process.kill()


@pytest.mark.parametrize("family", ["relax", "slab", "adsorption", "static"])
def test_vasp_bundle_preview_uses_teacher_incar_template(tmp_path: Path, family: str) -> None:
    from chem_compute_vasp.daily_science import incar_values

    source = tmp_path / "source"
    write_adsorption_vasp_input_set(source)
    destination = tmp_path / "task"
    arguments = {
        "workdir": str(destination),
        "task_family": family,
        "poscar_path": str(source / "POSCAR"),
        "defer_potcar": True,
        "write": False,
    }
    server = import_vasp_server()
    preview = server.vasp_input_bundle_compile(arguments)
    assert preview["status"] == "preview", preview
    text = preview["files"]["INCAR"]["content"]
    assert preview["incar_template_version"] == "teacher-al2o3-v1"
    values = incar_values(text)
    assert "##### initial parameters I/O #####" in text
    assert "#### Electronic Relaxation ####" in text
    assert "#### Magnetic parameters ####" in text
    assert "#### Geometry opt parameters ####" in text
    assert "#### DFT +U ####" in text
    assert "#IVDW = 11" in text
    assert "# MAXMIX| = 40" in text
    if family == "static":
        assert values["NSW"] == "0"
        assert "NELM" not in values
        assert "#NELM = 200 # maximum number of electronic SC (selfconsistency) steps" in text
        assert not destination.exists()
        return

    assert values["NELMIN"] == "5"
    assert values["NELM"] == "200"
    assert {"POTIM", "MAGMOM", "IVDW", "NCORE", "LDAU"}.isdisjoint(values)
    assert "#POTIM = 0.2 # POTIM sets the time step (MD) or step width scaling (ionic relaxations)." in text
    headings = (
        "##### initial parameters I/O #####", "#### Electronic Relaxation ####",
        "#### Magnetic parameters ####", "#### Geometry opt parameters ####",
        "#### DFT +U ####", "IVDW = 11",
    )
    positions = [text.index(heading) for heading in headings]
    assert positions == sorted(positions)
    for tag in ("ISIF", "EDIFF", "NELMIN", "NELM"):
        assert sum(line.startswith(f"{tag} =") for line in text.splitlines()) == 1

    overridden = server.vasp_input_bundle_compile({
        **arguments,
        "incar_overrides": {"nelm": 120, "POTIM": 0.2},
        "parameter_reasons": {"NELM": "该测试沿用此前已验证的电子步数上限。"},
    })
    changed = overridden["files"]["INCAR"]["content"]
    assert incar_values(changed) == {**values, "NELM": "120", "POTIM": "0.2"}
    assert "NELM = 120 # maximum number of electronic SC (selfconsistency) steps" in changed
    assert "该测试沿用此前已验证的电子步数上限。" not in changed
    assert not destination.exists()


def test_vasp_input_bundle_compile_accepts_inline_poscar_without_preview_writes(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "inline" / "ads_static"
    poscar = """candidate source
1.0
3.0 0.0 0.0
0.0 3.0 0.0
0.0 0.0 12.0
Cu
1
Selective dynamics
Direct
0.0 0.0 0.5 F F F
"""
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        preview = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "project_root": str(tmp_path),
                "workdir": str(workdir),
                "task_family": "static",
                "poscar_content": poscar,
                "defer_potcar": True,
                "write": False,
            },
        )
        assert preview["status"] == "preview"
        assert all(item["would_write"] for item in preview["files"].values())
        assert not (workdir / "POSCAR").exists()

        written = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "project_root": str(tmp_path),
                "workdir": str(workdir),
                "task_family": "static",
                "poscar_content": poscar,
                "parameter_reasons": {
                    name: f"输入编译烟测固定 {name} 为静态模板值, 检查原位结构与部分输入落盘。"
                    for name in import_vasp_server().INCAR_PROFILE_DEFAULTS["static"]
                },
                "defer_potcar": True,
                "write": True,
            },
        )
        assert written["status"] == "partial"
        assert (workdir / "POSCAR").read_text() == poscar

        conflict = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "project_root": str(tmp_path),
                "workdir": str(workdir),
                "task_family": "static",
                "poscar_content": poscar.replace("0.0 0.0 0.5", "0.1 0.0 0.5"),
                "defer_potcar": True,
                "write": True,
            },
        )
        assert conflict["status"] == "BLOCK"
        assert (workdir / "POSCAR").read_text() == poscar
    finally:
        process.kill()


def test_composite_catalyst_constraint_policy_keeps_adsorbate_mobile(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    structure = import_structure_server()
    vasp = import_vasp_server()
    workdir = tmp_path / "composite"
    workdir.mkdir()
    poscar = "\n".join(
        [
            "Interleaved composite catalyst fixture",
            "1.0",
            "10 0 0",
            "0 10 0",
            "0 0 20",
            "Cu",
            "8",
            "Cartesian",
            "0 0 4",
            "2 2 10",
            "0 0 6",
            "2 2 12",
            "1 1 4",
            "3 3 10",
            "3 3 15",
            "1 1 6",
        ]
    ) + "\n"
    policy = {
        "layer_tolerance_angstrom": 0.35,
        "groups": [
            {
                "name": "tio2_support",
                "role": "support",
                "indices": [0, 2, 4, 7],
                "constraint": "bottom_layers",
                "layer_count": 1,
            },
            {
                "name": "silver_nanoparticle",
                "role": "catalyst_particle",
                "indices": [1, 3],
                "constraint": "fixed",
            },
            {
                "name": "cu_active_site",
                "role": "active_site",
                "indices": [5],
                "constraint": "mobile",
            },
            {
                "name": "adsorbate",
                "role": "adsorbate",
                "indices": [6],
                "constraint": "mobile",
            },
        ],
    }
    source = workdir / "POSCAR.source"
    source.write_text(poscar, encoding="utf-8")
    parsed = structure.parse_poscar(source)

    resolved = structure.resolve_selective_dynamics_policy(parsed, policy)

    assert resolved["status"] == "PASS", resolved
    assert resolved["expected_fixed_indices"] == [0, 1, 3, 4]
    assert resolved["summary"]["adsorbate_fixed_atom_count"] == 0
    assert resolved["summary"]["groups"][0]["detected_layer_count"] == 2
    preview, summary = vasp.apply_selective_dynamics_policy_to_poscar(
        poscar.encode("utf-8"), policy
    )
    assert preview == poscar.encode("utf-8")
    assert summary["vaspkit_runs"] == []
    assert summary["planned_menu"] == ["04", "402", "1", "1", "1 2 4 5", "all"]

    def native_output(*, workdir, stdin_text, expected_outputs, **kwargs):
        assert stdin_text.splitlines() == summary["planned_menu"]
        assert expected_outputs == ["POSCAR_FIX.vasp"]
        fixture = Path(workdir) / "POSCAR"
        assert fixture.read_text() == poscar
        rows = poscar.splitlines()
        rows.insert(7, "Selective dynamics")
        for index, line in enumerate(rows[9:]):
            rows[9 + index] = line + (" F F F" if index in {0, 1, 3, 4} else " T T T")
        (fixture.parent / "POSCAR_FIX.vasp").write_text("\n".join(rows) + "\n")
        return {"status": "completed", "version": "1.5.0", "interactive_transport": "local_pty"}

    monkeypatch.setattr('servers.vasp_input_compiler.run_local_vaspkit', native_output)
    constrained, summary = vasp.apply_selective_dynamics_policy_to_poscar(
        poscar.encode("utf-8"), policy, execute_vaspkit=True,
    )
    generated = workdir / "POSCAR"
    generated.write_bytes(constrained)
    audited = structure.audit_selective_dynamics_policy(
        structure.parse_poscar(generated), policy
    )
    assert audited["status"] == "PASS", audited
    assert audited["summary"]["actual_fixed_atom_count"] == 4
    assert audited["summary"]["adsorbate_fixed_atom_count"] == 0
    assert summary["vaspkit_runs"][0]["status"] == "verified"
    assert summary["vaspkit_runs"][0]["interactive_transport"] == "local_pty"

    rows = constrained.decode("utf-8").splitlines()
    coordinate_start = 9
    rows[coordinate_start + 6] = "3 3 15 F F F"
    generated.write_text("\n".join(rows) + "\n", encoding="utf-8")
    mismatch = structure.audit_selective_dynamics_policy(
        structure.parse_poscar(generated), policy
    )
    assert mismatch["status"] == "BLOCK"
    assert "selective_dynamics_policy_mask_mismatch" in mismatch["blockers"]
    assert mismatch["summary"]["adsorbate_fixed_atom_count"] == 0

    def unchanged_output(*, workdir, **kwargs):
        source = Path(workdir) / "POSCAR"
        (source.parent / "POSCAR_FIX.vasp").write_bytes(source.read_bytes())
        return {"status": "completed", "exit_code": 0, "interactive_transport": "local_pty"}

    monkeypatch.setattr('servers.vasp_input_compiler.run_local_vaspkit', unchanged_output)
    with pytest.raises(vasp.VaspkitConstraintExecutionError, match="vaspkit_constraint_mask_mismatch"):
        vasp.apply_selective_dynamics_policy_to_poscar(poscar.encode(), policy, execute_vaspkit=True)


def test_local_vaspkit_constraint_runs_in_existing_poscar_directory_and_cleans_sidecars(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    vasp = import_vasp_server()
    workdir = tmp_path / "existing-poscar-folder"
    workdir.mkdir()
    poscar = (
        "Local VASPKIT directory fixture\n1.0\n10 0 0\n0 10 0\n0 0 10\nSi\n2\n"
        "Direct\n0 0 0\n0.5 0.5 0.5\n"
    )
    source = workdir / "POSCAR"
    source.write_text(poscar, encoding="utf-8")
    policy = {
        "groups": [
            {"name": "support", "role": "support", "indices": [0], "constraint": "fixed"},
            {"name": "adsorbate", "role": "adsorbate", "indices": [1], "constraint": "mobile"},
        ]
    }
    observed: dict[str, object] = {}

    def native_output(*, workdir, stdin_text, expected_outputs, **kwargs):
        observed.update(
            workdir=workdir,
            stdin_text=stdin_text,
            expected_outputs=expected_outputs,
            original_poscar=Path(workdir, "POSCAR").read_text(encoding="utf-8"),
        )
        output = (
            "Local VASPKIT directory fixture\n1.0\n10 0 0\n0 10 0\n0 0 10\nSi\n2\n"
            "Selective dynamics\nDirect\n0 0 0 F F F\n0.5 0.5 0.5 T T T\n"
        )
        Path(workdir, "POSCAR_FIX.vasp").write_text(output, encoding="utf-8")
        Path(workdir, "SELECTED_ATOMS_LIST").write_text("1\n", encoding="utf-8")
        return {"status": "completed", "version": "1.5.0", "interactive_transport": "local_pty"}

    monkeypatch.setattr('servers.vasp_input_compiler.run_local_vaspkit', native_output)
    generated, summary = vasp.apply_selective_dynamics_policy_to_poscar(
        poscar.encode("utf-8"),
        policy,
        execute_vaspkit=True,
        working_directory=str(workdir),
    )

    assert observed["workdir"] == str(workdir)
    assert observed["expected_outputs"] == ["POSCAR_FIX.vasp"]
    assert observed["stdin_text"] == "04\n402\n1\n1\n1\nall\n"
    assert observed["original_poscar"] == poscar
    assert generated.decode("utf-8").count("F F F") == 1
    assert not (workdir / "POSCAR_FIX.vasp").exists()
    assert not (workdir / "SELECTED_ATOMS_LIST").exists()
    assert source.read_text(encoding="utf-8") == poscar
    assert summary["generation_source"] == "vaspkit_402_verified"


def test_selective_dynamics_policy_supports_vaspkit_z_range_and_mobile_active_site() -> None:
    structure = import_structure_server()
    poscar = "\n".join(
        [
            "Z range fixture",
            "1.0",
            "10 0 0",
            "0 10 0",
            "0 0 20",
            "Cu",
            "8",
            "Cartesian",
            "0 0 4",
            "2 2 10",
            "0 0 6",
            "2 2 12",
            "1 1 4",
            "3 3 8",
            "3 3 15",
            "1 1 6",
        ]
    ) + "\n"
    with tempfile.TemporaryDirectory(prefix="chem-constraint-test-") as temporary:
        source = Path(temporary) / "POSCAR"
        source.write_text(poscar, encoding="utf-8")
        parsed = structure.parse_poscar(source)
        policy = {
            "groups": [
                {
                    "name": "support",
                    "role": "support",
                    "indices": [0, 2, 4, 7],
                    "constraint": "mobile",
                },
                {
                    "name": "particle-height-window",
                    "role": "catalyst_particle",
                    "indices": [1, 3],
                    "constraint": "z_range",
                    "z_min": 9.0,
                    "z_max": 13.0,
                },
                {
                    "name": "active-site",
                    "role": "active_site",
                    "indices": [5],
                    "constraint": "mobile",
                },
                {
                    "name": "adsorbate",
                    "role": "adsorbate",
                    "indices": [6],
                    "constraint": "mobile",
                },
            ]
        }
        resolved = structure.resolve_selective_dynamics_policy(parsed, policy)
        assert resolved["status"] == "PASS", resolved
        assert resolved["expected_fixed_indices"] == [1, 3]
        assert next(
            group for group in resolved["summary"]["groups"] if group["name"] == "adsorbate"
        )["fixed_atom_count"] == 0
