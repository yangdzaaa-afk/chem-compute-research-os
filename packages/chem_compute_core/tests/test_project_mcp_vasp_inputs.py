from __future__ import annotations

import json
from pathlib import Path

from _mcp_test_helpers import (
    call_mcp_tool,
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


def write_vasp_submit_scope_ticket(path: Path, *, workdir_scope: str) -> Path:
    path.write_text(
        "\n".join(
            [
                "authorization_id: auth.test-vasp-submit-scope",
                "purpose: fixture-only VASP submit semantic scope test",
                "operator: assistant",
                "target: yzw-cluster",
                "resource_budget: max_nodes=1 max_ntasks=52 max_walltime=00:10:00 authorized nodes cn7",
                "walltime_budget: max_walltime=00:10:00",
                "allowed_commands:",
                f"- submit_canonical_vasp_task workdir={workdir_scope}*",
                f"- remote_submit_canonical_vasp_task workdir={workdir_scope}*",
                "- remote_scheduler:sbatch",
                "- sbatch",
                "expected_artifacts:",
                "- OUTCAR",
                "- OSZICAR",
                "- CONTCAR",
                "- vasprun.xml",
                f"stop_condition: stop if path outside {workdir_scope} or resources exceed max_nodes=1 max_ntasks=52 max_walltime=00:10:00",
                "created_at: '2026-07-09T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    return path


def write_vasp_submit_ticket_for(workdir: Path) -> Path:
    return write_vasp_submit_scope_ticket(
        workdir / "authorization.submit.yaml",
        workdir_scope=workdir.as_posix(),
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


def test_vasp_submit_schema_exposes_scientific_admission_fields() -> None:
    vasp = import_vasp_server()

    tool = next(spec for spec in vasp.tools() if spec.name == "submit_canonical_vasp_task")
    properties = tool.input_schema["properties"]

    assert {
        "adsorbate_indices",
        "slab_indices",
        "fixed_layer_indices",
        "require_selective_dynamics",
        "min_adsorbate_height",
        "min_adsorbate_slab_distance",
        "min_lateral_image_distance",
        "min_vacuum_thickness",
        "parameter_reasons",
    }.issubset(properties)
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
        **vasp_submit_input_bundle_refs("si-relax", workdir=workdir),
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


def test_relax_submit_allows_optional_structure_preflight_review_without_problems(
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

    payload = vasp.submit_canonical_vasp_task(
        {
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
            **vasp_submit_structure_package_refs(
                "relax-smoke", task_family="relax", workdir=workdir
            ),
            **vasp_submit_input_bundle_refs("relax-smoke", workdir=workdir),
            "authorized_nodes": ["cn5"],
            "fixture_sinfo_stdout": "cn5|idle|64|0/64/0/64|\n",
        }
    )

    assert payload["status"] == "BLOCK"
    assert payload["blockers"] == ["authorization_ticket_required"]
    preflight = payload["preflight"]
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


def test_submit_canonical_vasp_task_requires_authorization_ticket(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                "parameter_reasons": vasp_parameter_reasons_for(static),
                **vasp_submit_structure_package_refs(
                    "ads-static", task_family="static", workdir=static
                ),
                **vasp_submit_input_bundle_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|alloc|64|64/0/0/64|\n",
            },
        )
        assert payload["status"] == "BLOCK"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["preflight"]["status"] == "PASS"
        assert payload["side_effect_level"] == "P5_remote_scheduler_write"
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_resources_outside_ticket_scope(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "si_relax"
    write_completed_vasp_task(workdir, task_family="relax", logical_task_id="si_relax")
    ticket_path = write_vasp_submit_scope_ticket(
        tmp_path / "auth-vasp-submit-scope.yaml",
        workdir_scope=str(workdir).replace("\\", "/"),
    )
    vasp = import_vasp_server()

    payload = vasp.submit_canonical_vasp_task(
        {
            "backend": "local",
            "target": "default",
            "workdir": str(workdir),
            "campaign_root": str(workdir.parent),
            "logical_task_id": "si_relax",
            "task_family": "relax",
            "authorization_ticket_path": str(ticket_path),
            **parameter_decision_refs("si-relax"),
            "parameter_reasons": vasp_parameter_reasons_for(workdir),
            **vasp_submit_structure_package_refs("si-relax", task_family="relax", workdir=workdir),
            **vasp_submit_input_bundle_refs("si-relax", workdir=workdir),
            "authorized_nodes": ["cn7"],
            "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            "fixture_sbatch_stdout": "Submitted batch job SHOULD-NOT-SUBMIT\n",
            "resources": {"nodes": 2, "ntasks": 104, "walltime": "02:00:00"},
        }
    )

    assert payload["status"] == "BLOCK"
    assert "authorization_resource_budget_exceeded" in payload["blockers"]
    assert "authorization_walltime_budget_exceeded" in payload["blockers"]
    assert payload["authorization"]["status"] == "denied"
    assert payload["job_id"] is None
    assert payload["can_promote_to_success"] is False


def test_submit_canonical_vasp_task_accepts_ticket_scope_with_windows_space_path(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign with space" / "si_relax"
    write_completed_vasp_task(workdir, task_family="relax", logical_task_id="si_relax")
    ticket_path = write_vasp_submit_scope_ticket(
        tmp_path / "auth-vasp-submit-space-scope.yaml",
        workdir_scope=str(workdir).replace("\\", "/"),
    )
    vasp = import_vasp_server()

    payload = vasp.submit_canonical_vasp_task(
        {
            "backend": "local",
            "target": "default",
            "workdir": str(workdir),
            "campaign_root": str(workdir.parent),
            "logical_task_id": "si_relax",
            "task_family": "relax",
            "authorization_ticket_path": str(ticket_path),
            **parameter_decision_refs("si-relax"),
            "parameter_reasons": vasp_parameter_reasons_for(workdir),
            **vasp_submit_structure_package_refs("si-relax", task_family="relax", workdir=workdir),
            **vasp_submit_input_bundle_refs("si-relax", workdir=workdir),
            "authorized_nodes": ["cn7"],
            "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            "fixture_sbatch_stdout": "Submitted batch job 987654\n",
            "resources": {"nodes": 1, "ntasks": 52, "walltime": "00:10:00"},
        }
    )

    assert payload["status"] == "submitted"
    assert payload["authorization"]["status"] == "authorized"
    assert payload["job_id"] == "987654"
    assert payload["can_promote_to_success"] is False


def test_submit_canonical_vasp_task_blocks_missing_structure_package_for_adsorption(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "adsorption"
    write_adsorption_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "adsorption",
                "task_family": "adsorption",
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(workdir)),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
        )

        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "structure_package_missing" in payload["preflight"]["blockers"]
        structure_gate = payload["preflight"]["structure_package"]
        assert structure_gate["status"] == "BLOCK"
        assert "source_artifact_ref" in structure_gate["missing_refs"]
        assert "conversion_receipt_ref" in structure_gate["missing_refs"]
        assert structure_gate["required_for_task_family"] is True
        assert structure_gate["can_promote_to_success"] is False
    finally:
        process.kill()


def test_submit_canonical_vasp_task_forces_structure_preflight_for_adsorption(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "adsorption"
    write_adsorption_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nEDIFFG=-0.03\nNSW=80\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "adsorption",
                "task_family": "adsorption",
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(workdir)),
                "research_decision_package_ref": "research-decision-package:adsorption",
                "method_decision_ref": "method-decision:adsorption",
                "modeling_decision_ref": "modeling-decision:adsorption",
                "parameter_decision_set_ref": "parameter-decision-set:adsorption",
                **vasp_submit_structure_package_refs(
                    "adsorption", task_family="adsorption", workdir=workdir
                ),
                **vasp_submit_input_bundle_refs("adsorption", workdir=workdir),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40901\n",
            },
        )

        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "structure_preflight_failed" in payload["preflight"]["blockers"]
        structure_preflight = payload["preflight"]["structure_preflight"]
        assert structure_preflight["status"] == "BLOCK"
        assert structure_preflight["required_for_task_family"] is True
        assert "adsorbate_indices_required" in structure_preflight["problems"]
        assert payload["job_id"] is None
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
        **vasp_submit_input_bundle_refs("adsorption", workdir=workdir),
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


def test_submit_canonical_vasp_task_blocks_unverified_structure_package_refs(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                "structure_package_ref": "structure-package:test-ads-static",
                "source_artifact_ref": "source-artifact:test-ads-static",
                "canonical_object_ref": "canonical-structure:test-ads-static",
                "conversion_receipt_ref": "conversion-receipt:test-ads-static",
                "lineage_ref": "structure-lineage:test-ads-static",
                "task_family_structure_gate_ref": "structure-gate:test-ads-static",
                "task_family_structure_gate_status": "PASS",
                **vasp_submit_input_bundle_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40813\n",
            },
        )

        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "structure_package_missing" in payload["preflight"]["blockers"]
        structure_gate = payload["preflight"]["structure_package"]
        assert structure_gate["status"] == "BLOCK"
        assert "structure_package_summary_missing" in structure_gate["blockers"]
        assert structure_gate["summary_verified"] is False
        assert structure_gate["can_promote_to_success"] is False
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_missing_decision_source_gate(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                **vasp_submit_structure_package_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
        )

        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "decision_source_missing" in payload["preflight"]["blockers"]
        decision_gate = payload["preflight"]["decision_source"]
        assert decision_gate["status"] == "BLOCK"
        assert decision_gate["mode"] == "missing"
        assert "research_decision_package_ref" in decision_gate["missing_refs"]
        assert "parameter_decision_set_ref" in decision_gate["missing_refs"]
        assert decision_gate["can_promote_to_success"] is False
    finally:
        process.kill()


def test_submit_canonical_vasp_task_accepts_complete_c2_decision_refs(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                "parameter_reasons": vasp_parameter_reasons_for(static),
                **vasp_submit_structure_package_refs("ads-static", workdir=static),
                **vasp_submit_input_bundle_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40810\n",
            },
        )

        assert payload["status"] == "submitted"
        assert payload["preflight"]["decision_source"]["status"] == "PASS"
        assert payload["preflight"]["decision_source"]["mode"] == "research_decision_package"
        assert payload["preflight"]["decision_source"]["parameter_decision_set_ref"] == (
            "parameter-decision-set:ads-static"
        )
        assert payload["preflight"]["input_bundle"]["status"] == "PASS"
        assert payload["preflight"]["input_bundle"]["input_bundle_ref"] == (
            "input-bundle:ads-static"
        )
        assert payload["job_id"] == "40810"
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_missing_input_bundle_gate(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                **vasp_submit_structure_package_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40812\n",
            },
        )

        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "input_bundle_gate_missing" in payload["preflight"]["blockers"]
        input_gate = payload["preflight"]["input_bundle"]
        assert input_gate["status"] == "BLOCK"
        assert "input_bundle_ref" in input_gate["missing_refs"]
        assert "final_input_materialization_preflight_ref" in input_gate["missing_refs"]
        assert input_gate["can_promote_to_success"] is False
        assert input_gate["publication_ready"] is False
    finally:
        process.kill()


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
                "workdir": str(workdir),
                "task_family": "static",
                "poscar_path": str(source / "POSCAR"),
                "potcar_path": str(source / "POTCAR"),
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


def test_submit_canonical_vasp_task_accepts_compiled_input_bundle_handoff(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        compiled = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "workdir": str(static),
                "task_family": "static",
                "poscar_path": str(static / "POSCAR"),
                "potcar_path": str(static / "POTCAR"),
                "write": False,
            },
        )
        handoff = compiled["submit_handoff"]
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                "parameter_reasons": vasp_parameter_reasons_for(static),
                **vasp_submit_structure_package_refs("test-ads-static", workdir=static),
                **handoff,
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40816\n",
            },
        )

        assert payload["status"] == "submitted"
        input_gate = payload["preflight"]["input_bundle"]
        assert input_gate["status"] == "PASS"
        assert input_gate["summary_verified"] is True
        assert input_gate["potcar_summary"]["content_redacted"] is True
        assert input_gate["potcar_summary"]["poscar_symbols"] == ["H"]
        assert payload["job_id"] == "40816"
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_unverified_input_bundle_refs(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    bundle_refs = dict(vasp_submit_input_bundle_refs("ads-static", workdir=static))
    bundle_refs.pop("input_bundle_summary")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                **vasp_submit_structure_package_refs("test-ads-static", workdir=static),
                **bundle_refs,
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40814\n",
            },
        )

        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "input_bundle_gate_missing" in payload["preflight"]["blockers"]
        input_gate = payload["preflight"]["input_bundle"]
        assert input_gate["status"] == "BLOCK"
        assert input_gate["summary_verified"] is False
        assert "input_bundle_summary_missing" in input_gate["blockers"]
        assert input_gate["final_input_approved"] is False
        assert input_gate["materialization_permitted"] is False
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_potcar_content_in_input_bundle_summary(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    bundle_refs = dict(vasp_submit_input_bundle_refs("ads-static", workdir=static))
    summary = dict(bundle_refs["input_bundle_summary"])
    summary["potcar_summary"] = {
        **summary["potcar_summary"],
        "content_preview": "VRHFIN =Pt: d9s1\nVRHFIN =H: s1\n",
    }
    bundle_refs["input_bundle_summary"] = summary
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                **vasp_submit_structure_package_refs("test-ads-static", workdir=static),
                **bundle_refs,
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40815\n",
            },
        )

        assert payload["status"] == "BLOCK"
        input_gate = payload["preflight"]["input_bundle"]
        assert input_gate["status"] == "BLOCK"
        assert "potcar_content_not_redacted" in input_gate["blockers"]
        assert input_gate["potcar_summary"]["content_redacted"] is False
    finally:
        process.kill()


def test_submit_canonical_vasp_task_accepts_manual_reproduction_contract(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "manual_relax"
    static = tmp_path / "campaign" / "manual_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="manual_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="manual_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "manual_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "manual_reproduction_mode": True,
                "manual_parameter_source_ref": "manual-source:lab-notebook-42",
                "manual_user_parameter_ref": "manual-parameter-set:vasp-static-42",
                "manual_reproduction_qualification_ceiling": "manual_reproduction_only",
                "manual_reproduction_forbid_auto_upgrade": True,
                "manual_reproduction_contract": {
                    "source_ref": "manual-source:lab-notebook-42",
                    "operator": "fixture-operator",
                    "reason": "Reproduce the operator-provided static settings.",
                    "qualification_ceiling": "manual_reproduction_only",
                    "forbid_claim_evidence": True,
                },
                "parameter_reasons": vasp_parameter_reasons_for(static),
                **vasp_submit_structure_package_refs("manual-static", workdir=static),
                **vasp_submit_input_bundle_refs("manual-static", workdir=static),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40811\n",
            },
        )

        assert payload["status"] == "submitted"
        decision_gate = payload["preflight"]["decision_source"]
        assert decision_gate["status"] == "PASS"
        assert decision_gate["mode"] == "manual_reproduction"
        assert decision_gate["manual_parameter_source_ref"] == "manual-source:lab-notebook-42"
        assert decision_gate["manual_user_parameter_ref"] == "manual-parameter-set:vasp-static-42"
        assert decision_gate["forbid_auto_upgrade"] is True
        assert decision_gate["can_promote_to_success"] is False
        assert payload["preflight"]["input_bundle"]["status"] == "PASS"
    finally:
        process.kill()


def test_submit_canonical_vasp_task_writes_chdir_submission_and_provenance(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "stage_id": "static-001",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                "parameter_reasons": vasp_parameter_reasons_for(static),
                **vasp_submit_structure_package_refs("ads-static", workdir=static),
                **vasp_submit_input_bundle_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|mixed|64|32/0/32/64|\n",
                "fixture_squeue_stdout": "40700|64cores|other|yangz|RUNNING|1:00|1|cn9|/tmp/other\n",
                "fixture_sbatch_stdout": "Submitted batch job 40799\n",
            },
            2,
        )

        script = static / "chem_compute_vasp_submit.sbatch"
        provenance = static / "chem_compute_vasp_provenance.json"
        assert payload["status"] == "submitted"
        assert payload["job_id"] == "40799"
        assert payload["node"] == "cn7"
        assert payload["partition"]
        assert payload["preflight"]["status"] == "PASS"
        assert payload["preflight"]["structure_package"]["status"] == "PASS"
        assert payload["preflight"]["structure_package"]["structure_package_ref"] == (
            "structure-package:ads-static"
        )
        assert payload["preflight"]["input_bundle"]["status"] == "PASS"
        assert payload["preflight"]["submit_chain_consistency"]["status"] == "PASS"
        assert f"--chdir={static}" in payload["submission"]["command_preview"]
        assert "--nodelist=cn7" in payload["submission"]["command_preview"]
        script_text = script.read_text(encoding="utf-8")
        assert f"#SBATCH --chdir={static}" in script_text
        assert f"cd '{static}'" in script_text
        assert "test -s INCAR" in script_text
        assert b"\r\n" not in script.read_bytes()
        assert b"\r\n" not in provenance.read_bytes()
        provenance_payload = json.loads(provenance.read_text(encoding="utf-8"))
        assert provenance_payload["stage_id"] == "static-001"
        assert provenance_payload["logical_task_id"] == "ads_static"
        assert provenance_payload["parent_stage"] == "relax"
        assert provenance_payload["input_source"].endswith("ads_relax")
        assert provenance_payload["node"] == "cn7"
        assert provenance_payload["job_id"] == "40799"
        assert provenance_payload["runtime"]["nodes"] == 1
        assert provenance_payload["structure_preflight"]["status"] == "PASS"
        assert provenance_payload["structure_package"]["status"] == "PASS"
        assert provenance_payload["structure_package"]["structure_package_ref"] == (
            "structure-package:ads-static"
        )
        assert provenance_payload["input_bundle"]["input_bundle_ref"] == "input-bundle:ads-static"
        assert provenance_payload["input_bundle"]["final_input_approved"] is False
        assert provenance_payload["decision_source"]["mode"] == "research_decision_package"
        assert provenance_payload["decision_source"]["parameter_decision_set_ref"] == (
            "parameter-decision-set:ads-static"
        )
        chain = provenance_payload["submit_chain_consistency"]
        assert chain["status"] == "PASS"
        assert chain["structure_package_ref"] == "structure-package:ads-static"
        assert chain["input_bundle_ref"] == "input-bundle:ads-static"
        assert chain["method_profile_ref"] == "method-decision:ads-static"
        assert provenance_payload["submitted_at"]
        assert provenance_payload["completed_at"] is None
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_mismatched_submit_summary_refs(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "ads_relax"
    static = tmp_path / "campaign" / "ads_static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="ads_relax")
    write_completed_vasp_task(
        static,
        task_family="static",
        logical_task_id="ads_static",
        parent_workdir=parent,
    )
    structure_refs = vasp_submit_structure_package_refs("ads-static", workdir=static)
    structure_summary = dict(structure_refs["structure_package_summary"])
    structure_summary["structure_package_ref"] = "structure-package:other-structure"
    structure_refs["structure_package_summary"] = structure_summary
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(static),
                "campaign_root": str(static.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "parent_workdir": str(parent),
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(static)),
                "research_decision_package_ref": "research-decision-package:ads-static",
                "method_decision_ref": "method-decision:ads-static",
                "modeling_decision_ref": "modeling-decision:ads-static",
                "parameter_decision_set_ref": "parameter-decision-set:ads-static",
                **structure_refs,
                **vasp_submit_input_bundle_refs("ads-static", workdir=static),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
                "fixture_sbatch_stdout": "Submitted batch job 40818\n",
            },
            2,
        )

        assert payload["status"] == "BLOCK"
        assert payload["job_id"] is None
        assert "preflight_failed" in payload["blockers"]
        assert "submit_chain_consistency_failed" in payload["preflight"]["blockers"]
        chain = payload["preflight"]["submit_chain_consistency"]
        assert chain["status"] == "BLOCK"
        assert "structure_package_ref_mismatch" in chain["blockers"]
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_failed_preflight(tmp_path: Path) -> None:
    workdir = tmp_path / "campaign" / "ads_static"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POTCAR").unlink()
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "ads_static",
                "task_family": "static",
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(workdir)),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
        )
        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "input_set_invalid" in payload["preflight"]["blockers"]
        assert payload["job_id"] is None
    finally:
        process.kill()


def test_submit_canonical_vasp_task_blocks_family_preflight_failure(tmp_path: Path) -> None:
    parent = tmp_path / "campaign" / "aimd_parent_relax"
    workdir = tmp_path / "campaign" / "aimd_task"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="aimd_parent_relax")
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=100\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "submit_canonical_vasp_task",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "aimd_task",
                "task_family": "aimd",
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorization_ticket_path": str(write_vasp_submit_ticket_for(workdir)),
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
        )
        assert payload["status"] == "BLOCK"
        assert "preflight_failed" in payload["blockers"]
        assert "family_preflight_failed" in payload["preflight"]["blockers"]
        assert payload["preflight"]["family_check"]["mode"] == "preflight"
        assert "aimd_missing_potim" in payload["preflight"]["family_check"]["blockers"]
        assert (
            "missing_aimd_trajectory_or_energy_output"
            not in payload["preflight"]["family_check"]["blockers"]
        )
    finally:
        process.kill()


def test_submit_canonical_vasp_task_has_family_preflight_and_resource_policy(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "accepted_static_parent"
    endpoint_b = tmp_path / "campaign" / "accepted_endpoint_b"
    write_completed_vasp_task(
        parent, task_family="static", logical_task_id="accepted_static_parent"
    )
    write_completed_vasp_task(
        endpoint_b, task_family="static", logical_task_id="accepted_endpoint_b"
    )
    fixtures = {
        "neb": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nIMAGES=1\nIBRION=3\nPOTIM=0.1\n",
            "dependencies": [
                {"task_id": "endpoint-a", "task_family": "relax", "accepted": True},
                {"task_id": "endpoint-b", "task_family": "relax", "accepted": True},
            ],
            "extra": "neb_images",
            "priority": "very_expensive",
        },
        "dos_band": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=0\nICHARG=11\nLORBIT=11\n",
            "dependencies": [
                {"task_id": "static-parent", "task_family": "static", "accepted": True}
            ],
            "priority": "standard",
        },
        "phonon": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nIBRION=6\nNFREE=2\n",
            "dependencies": [{"task_id": "relax-parent", "task_family": "relax", "accepted": True}],
            "priority": "expensive",
        },
        "aimd": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=100\nPOTIM=1.0\nTEBEG=300\n",
            "dependencies": [{"task_id": "relax-parent", "task_family": "relax", "accepted": True}],
            "priority": "very_expensive",
        },
        "soc_magnetism": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=0\nLSORBIT=.TRUE.\nSAXIS=0 0 1\n",
            "dependencies": [
                {"task_id": "static-parent", "task_family": "static", "accepted": True}
            ],
            "priority": "expensive",
        },
        "defect": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=60\nNELECT=10\n",
            "dependencies": [{"task_id": "bulk-parent", "task_family": "relax", "accepted": True}],
            "extra": "defect_metadata",
            "priority": "expensive",
        },
        "hybrid": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=0\nLHFCALC=.TRUE.\nHFSCREEN=0.2\n",
            "dependencies": [
                {"task_id": "static-parent", "task_family": "static", "accepted": True}
            ],
            "priority": "very_expensive",
        },
        "elastic_eos": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=80\nISIF=3\n",
            "dependencies": [{"task_id": "relax-parent", "task_family": "relax", "accepted": True}],
            "priority": "expensive",
        },
        "restart": {
            "incar": "ENCUT=400\nEDIFF=1E-5\nNSW=80\n",
            "dependencies": [{"task_id": "previous-run", "task_family": "relax", "accepted": True}],
            "extra": "contcar",
            "priority": "standard",
        },
    }
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        for family, spec in fixtures.items():
            workdir = tmp_path / "campaign" / f"{family}_task"
            write_minimal_vasp_input_set(workdir)
            (workdir / "INCAR").write_text(str(spec["incar"]), encoding="utf-8")
            if spec.get("extra") == "neb_images":
                for image in ["00", "01", "02"]:
                    image_dir = workdir / image
                    image_dir.mkdir()
                    (image_dir / "POSCAR").write_text(
                        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
                    )
            if spec.get("extra") == "defect_metadata":
                (workdir / "defect.json").write_text('{"defect": "vacancy"}\n', encoding="utf-8")
            if spec.get("extra") == "contcar":
                (workdir / "CONTCAR").write_text(
                    (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
                )
            payload = call_mcp_tool(
                process,
                "submit_canonical_vasp_task",
                {
                    "backend": "local",
                    "workdir": str(workdir),
                    "campaign_root": str(workdir.parent),
                    "logical_task_id": f"{family}_task",
                    "task_family": family,
                    "dependencies": spec["dependencies"],
                    "research_decision_package_ref": f"research-decision-package:{family}",
                    "method_decision_ref": f"method-decision:{family}",
                    "modeling_decision_ref": f"modeling-decision:{family}",
                    "parameter_decision_set_ref": f"parameter-decision-set:{family}",
                    "parameter_reasons": vasp_parameter_reasons_for(workdir),
                    **vasp_submit_structure_package_refs(
                        family, task_family=family, workdir=workdir
                    ),
                    **vasp_submit_input_bundle_refs(family, workdir=workdir),
                    "authorized_nodes": ["cn7", "cn9"],
                    "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|idle|64|0/64/0/64|\n",
                },
                request_id=100 + len(family),
            )
            assert payload["status"] == "BLOCK"
            assert payload["blockers"] == ["authorization_ticket_required"]
            assert payload["preflight"]["status"] == "PASS"
            assert payload["preflight"]["family_check"]["status"] == "ok"
            assert payload["preflight"]["family_check"]["mode"] == "preflight"
            policy = payload["node_strategy"]["resource_policy"]
            assert policy["family"] == family
            assert policy["priority_class"] == spec["priority"]
            assert policy["default_walltime"]
    finally:
        process.kill()
