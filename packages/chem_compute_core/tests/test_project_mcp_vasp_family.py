from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path
from typing import Any

from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    mcp_request,
    start_mcp_server,
    vasp_submit_input_bundle_refs,
    vasp_submit_structure_package_refs,
    write_adsorption_vasp_input_set,
    write_completed_vasp_task,
    write_minimal_vasp_input_set,
)


def vasp_result_qualification_refs(ref: str = "fixture") -> dict[str, object]:
    structure_summary = vasp_submit_structure_package_refs(ref)["structure_package_summary"]
    input_summary = vasp_submit_input_bundle_refs(ref)["input_bundle_summary"]
    return {
        "structure_package_ref": f"structure-package:{ref}",
        "input_bundle_ref": f"input-bundle:{ref}",
        "method_profile_ref": f"method-profile:{ref}",
        "reference_state_ref": f"reference-state:{ref}",
        "convergence_gate_ref": f"convergence-gate:{ref}",
        "convergence_gate_status": "PASS",
        "evidence_packet_ref": f"evidence-packet:{ref}",
        "structure_package_summary": structure_summary,
        "input_bundle_summary": input_summary,
    }


def vasp_structure_package_summary(ref: str = "fixture") -> dict[str, object]:
    return {
        "structure_package_ref": f"structure-package:{ref}",
        "source_artifact_ref": f"source-artifact:{ref}",
        "canonical_object_ref": f"canonical-structure:{ref}",
        "conversion_receipt_ref": f"conversion-receipt:{ref}",
        "lineage_ref": f"structure-lineage:{ref}",
        "task_family_structure_gate_ref": f"structure-gate:{ref}",
        "task_family_structure_gate_status": "PASS",
    }


def vasp_input_bundle_summary(ref: str = "fixture") -> dict[str, object]:
    return {
        "input_bundle_ref": f"input-bundle:{ref}",
        "input_bundle_manifest_ref": f"input-bundle-manifest:{ref}",
        "input_bundle_gate_ref": f"input-bundle-gate:{ref}",
        "input_bundle_gate_status": "PASS",
        "final_input_materialization_preflight_ref": f"vasp-final-input-preflight:{ref}",
        "materialization_authorization_preview_ref": (
            f"vasp-materialization-authorization-preview:{ref}"
        ),
    }


def test_vasp_local_parser_inputs_emit_transport_receipts(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    vasp = importlib.import_module("servers.vasp")

    outcar = tmp_path / "OUTCAR"
    outcar.write_text(
        "vasp.6.4.0\nreached required accuracy\n"
        "General timing and accounting informations for this job:\n",
        encoding="utf-8",
    )
    vasprun = tmp_path / "vasprun.xml"
    vasprun.write_text(
        '<modeling><generator><i name="version">6.4.0</i></generator>'
        "<calculation></calculation></modeling>",
        encoding="utf-8",
    )
    oszicar = tmp_path / "OSZICAR"
    oszicar.write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")

    outcar_payload = vasp.vasp_parse_outcar_summary({"path": str(outcar)})
    vasprun_payload = vasp.vasp_parse_vasprun({"path": str(vasprun)})
    oszicar_payload = vasp.vasp_parse_oszicar({"path": str(oszicar)})

    for payload, path, logical_name in [
        (outcar_payload, outcar, "OUTCAR"),
        (vasprun_payload, vasprun, "vasprun.xml"),
        (oszicar_payload, oszicar, "OSZICAR"),
    ]:
        assert payload["status"] == "ok"
        assert payload["execution_location"] == "local_process"
        assert payload["transport"] == "local_filesystem"
        receipt = payload["transport_receipt"]
        assert receipt["operation"] == "parser_input"
        assert receipt["status"] == "completed"
        observation = receipt["observations"][0]
        assert observation["logical_name"] == logical_name
        assert observation["path_domain"] == "local_filesystem"
        assert observation["requested_path"] == str(path)
        assert observation["resolved_path"] == str(path.resolve())
        assert observation["exists"] is True


def test_vasp_local_parsers_refuse_remote_posix_paths_before_windows_localization(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    vasp = importlib.import_module("servers.vasp")

    path_calls: list[str] = []
    read_calls: list[str] = []

    def forbidden_path(value: object) -> Path:
        path_calls.append(str(value))
        raise AssertionError("Path must not receive a remote POSIX parser input on Windows")

    def forbidden_read(*_args: object, **_kwargs: object) -> str:
        read_calls.append("called")
        raise AssertionError("remote POSIX parser input must not be read locally")

    monkeypatch.setattr(vasp, "WINDOWS_PATHS", True, raising=False)
    monkeypatch.setattr(vasp, "Path", forbidden_path)
    monkeypatch.setattr(vasp, "read_bounded", forbidden_read)
    remote_path = "/home/gengzi/yzw/vasp/projects/run/OUTCAR"

    for parser in (
        vasp.vasp_parse_outcar_summary,
        vasp.vasp_parse_vasprun,
        vasp.vasp_parse_oszicar,
    ):
        payload = parser({"path": remote_path})
        assert payload["status"] == "BLOCK"
        assert payload["failure_class"] == "remote_path_requires_snapshot"
        assert payload["blockers"] == ["remote_path_requires_snapshot"]
        assert payload["path"] == remote_path
        assert "D:\\home" not in payload["path"]
        observation = payload["transport_receipt"]["observations"][0]
        assert observation["path_domain"] == "remote_posix"
        assert observation["requested_path"] == remote_path
        assert observation["resolved_path"] is None
        assert observation["status"] == "failed"
    assert path_calls == []
    assert read_calls == []


def write_neb_poscar(path: Path, symbols: list[str], counts: list[int]) -> None:
    coordinates = []
    atom_count = sum(counts)
    for index in range(atom_count):
        coordinates.append(f"{index * 0.1:.6f} 0.000000 0.000000")
    path.write_text(
        "\n".join(
            [
                "NEB endpoint",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 10",
                " ".join(symbols),
                " ".join(str(item) for item in counts),
                "Cartesian",
                *coordinates,
                "",
            ]
        ),
        encoding="utf-8",
    )


def test_neb_input_gate_blocks_endpoint_atom_count_mismatch(tmp_path: Path) -> None:
    initial = tmp_path / "POSCAR.initial"
    final = tmp_path / "POSCAR.final"
    write_neb_poscar(initial, ["Li", "O"], [1, 1])
    write_neb_poscar(final, ["Li", "O"], [1, 2])
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_neb_input_consistency_gate",
            {
                "initial_poscar": str(initial),
                "final_poscar": str(final),
                "incar": {"IMAGES": 5},
                "neb_images": 5,
            },
        )

        assert payload["gate_status"] == "BLOCK"
        assert "neb_endpoint_atom_count_mismatch" in payload["blockers"]
        assert payload["can_promote_to_success"] is False
    finally:
        process.kill()


def test_neb_input_gate_blocks_species_order_mismatch(tmp_path: Path) -> None:
    initial = tmp_path / "POSCAR.initial"
    final = tmp_path / "POSCAR.final"
    write_neb_poscar(initial, ["Li", "O"], [1, 1])
    write_neb_poscar(final, ["O", "Li"], [1, 1])
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_neb_input_consistency_gate",
            {
                "initial_poscar": str(initial),
                "final_poscar": str(final),
                "incar": {"IMAGES": 5},
                "neb_images": 5,
            },
        )

        assert payload["gate_status"] == "BLOCK"
        assert "neb_endpoint_species_order_mismatch" in payload["blockers"]
    finally:
        process.kill()


def test_neb_input_gate_warns_ibrion_3_without_iopt(tmp_path: Path) -> None:
    initial = tmp_path / "POSCAR.initial"
    final = tmp_path / "POSCAR.final"
    write_neb_poscar(initial, ["Li", "O"], [1, 1])
    write_neb_poscar(final, ["Li", "O"], [1, 1])
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_neb_input_consistency_gate",
            {
                "initial_poscar": str(initial),
                "final_poscar": str(final),
                "incar": {"IMAGES": 5, "IBRION": 3},
                "neb_images": 5,
            },
        )

        assert payload["gate_status"] == "PASS"
        assert "neb_ibrion_3_without_vtst_iopt" in payload["warnings"]
        assert "neb_missing_lclimb" in payload["warnings"]
        assert payload["publication_ready"] is False
    finally:
        process.kill()


def test_vasp_readiness_detects_generic_vasp_submit_script(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "project.vasp").write_text(
        "#!/bin/bash\n#SBATCH -N 1\n#SBATCH -n 32\nmodule load VASP\nvasp_std\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "static", "stage": "preflight"},
        )

        scheduler = payload["parsed"]["scheduler"]
        assert scheduler["exists"] is True
        assert scheduler["path"].endswith("project.vasp")
        assert scheduler["script_kind"] == "vasp_submit"
        assert "directory.missing_submit_script" not in {
            finding["check_id"] for finding in payload["findings"]
        }
    finally:
        process.kill()


def test_vasp_acceptance_by_family_blocks_missing_result_qualification_refs(
    tmp_path: Path,
) -> None:
    write_completed_vasp_task(tmp_path, task_family="static", logical_task_id="static-clean")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_acceptance_by_family",
            {"workdir": str(tmp_path), "task_family": "static", "profile": "static"},
        )

        assert payload["status"] == "rejected"
        assert "result_qualification_refs_missing" in payload["blockers"]
        gate = payload["result_qualification"]
        assert gate["status"] == "BLOCK"
        assert gate["can_promote_to_success"] is False
        assert gate["can_promote_to_claim_evidence"] is False
        assert gate["publication_ready"] is False
        assert {
            "structure_package_ref",
            "input_bundle_ref",
            "reference_state_ref",
            "evidence_packet_ref",
        }.issubset(set(gate["missing_refs"]))
    finally:
        process.kill()


def test_vasp_acceptance_by_family_blocks_mismatched_result_chain_refs(
    tmp_path: Path,
) -> None:
    write_completed_vasp_task(tmp_path, task_family="static", logical_task_id="static-clean")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_acceptance_by_family",
            {
                "workdir": str(tmp_path),
                "task_family": "static",
                "profile": "static",
                **vasp_result_qualification_refs("wrong-chain"),
                "structure_package_summary": vasp_structure_package_summary("static-clean"),
                "input_bundle_summary": vasp_input_bundle_summary("static-clean"),
                "method_profile_ref": "method-profile:static-clean",
            },
        )

        assert payload["status"] == "rejected"
        assert "result_qualification_chain_mismatch" in payload["blockers"]
        gate = payload["result_qualification"]
        assert gate["status"] == "BLOCK"
        assert "structure_package_ref_mismatch" in gate["blockers"]
        assert "input_bundle_ref_mismatch" in gate["blockers"]
        assert gate["chain_consistency"]["status"] == "BLOCK"
    finally:
        process.kill()


def test_vasp_acceptance_check_accepts_complete_clean_fixture(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: static\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "free  energy   TOTEN  =       -1.00000000 eV",
                "reached required accuracy - stopping structural energy minimisation",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_acceptance_check",
                    "arguments": {"workdir": str(tmp_path), "task_type": "static"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "accepted"
        assert payload["failure_class"] == "converged"
        assert payload["blockers"] == []
        assert payload["profile_summary"]["status"] == "ok"

        family_payload = call_mcp_tool(
            process,
            "vasp_acceptance_by_family",
            {
                "workdir": str(tmp_path),
                "task_family": "static",
                "profile": "static",
                **vasp_result_qualification_refs("static-clean"),
                "structure_package_summary": vasp_structure_package_summary("static-clean"),
                "input_bundle_summary": vasp_input_bundle_summary("static-clean"),
            },
        )
        assert family_payload["status"] == "accepted"
        assert family_payload["result_qualification"]["status"] == "PASS"
        assert family_payload["can_promote_to_success"] is False
        assert family_payload["can_promote_to_claim_evidence"] is False
        assert family_payload["publication_ready"] is False
    finally:
        process.kill()


def test_vasp_acceptance_check_remote_snapshot_uses_remote_backend(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "reached required accuracy - stopping structural energy minimisation",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: static\n", encoding="utf-8")
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_acceptance_check",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(tmp_path),
                "task_type": "static",
                "remote_fixture_mode": "local_snapshot",
            },
        )
        assert payload["status"] == "accepted"
        assert payload["backend"] == "remote"
        assert payload["source_workdir"] == str(tmp_path)
        assert payload["workdir"] == str(tmp_path)
        assert payload["failure_class"] == "converged"
        assert payload["missing_outputs"] == []
        assert "D:\\home" not in payload["snapshot_workdir"]
    finally:
        process.kill()


def test_vasp_acceptance_check_auto_remote_for_posix_workdir(
    monkeypatch: Any,
) -> None:
    tools_mcp = str(ROOT / "tools" / "mcp")
    if tools_mcp not in sys.path:
        sys.path.insert(0, tools_mcp)
    vasp_module = importlib.import_module("servers.vasp")
    calls: list[dict[str, Any]] = []

    def fake_snapshot_remote_single_vasp_workdir(**kwargs: Any) -> dict[str, Any]:
        calls.append(dict(kwargs))
        return {"status": "failed", "files": [], "execution": {"status": "fixture"}}

    monkeypatch.setattr(
        vasp_module,
        "snapshot_remote_single_vasp_workdir",
        fake_snapshot_remote_single_vasp_workdir,
    )

    payload = vasp_module.vasp_acceptance_check({"workdir": "/home/gengzi/yzw/vasp/projects/task"})

    assert calls
    assert calls[0]["source_workdir"] == "/home/gengzi/yzw/vasp/projects/task"
    assert calls[0]["target"] == "yzw-cluster"
    assert payload["backend"] == "remote"
    assert payload["workdir"] == "/home/gengzi/yzw/vasp/projects/task"
    assert payload["failure_class"] == "remote_snapshot_failed"


def test_vasp_acceptance_check_rejects_stderr_and_nelm(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "OSZICAR").write_text(" RMM: 1 -1.0E+00\n", encoding="utf-8")
    (tmp_path / "OUTCAR").write_text("WARNING: NELM reached before convergence\n", encoding="utf-8")
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "vasp.err").write_text("MPI_Abort called by rank 0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_acceptance_check",
                    "arguments": {"workdir": str(tmp_path)},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "rejected"
        assert payload["failure_class"] == "stderr_runtime_error"
        assert "stderr_clean" in payload["blockers"]
        assert "no_nelm_reached" in payload["blockers"]
    finally:
        process.kill()


def test_vasp_task_family_check_accepts_adsorption_relax_alias(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nNSW=80\nLDIPOL=.TRUE.\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "mode": "preflight",
            },
        )
        assert payload["status"] == "ok"
        assert payload["task_family"] == "adsorption"
        assert payload["profile"] == "adsorption"
        assert payload["blockers"] == []
    finally:
        process.kill()


def test_vasp_recommend_task_settings_returns_evidence_backed_selective_dynamics(
    tmp_path: Path,
) -> None:
    write_adsorption_vasp_input_set(tmp_path)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_recommend_task_settings",
            {
                "workdir": str(tmp_path),
                "task_family": "adsorption_relax",
                "system_type": "slab_adsorbate",
                "structure_path": str(tmp_path / "POSCAR"),
                "surface_axis": "z",
                "adsorbate_indices": [3],
                "method_profile": "pbe_d3_relax",
            },
        )

        assert payload["status"] == "REVIEW"
        assert payload["tool"] == "vasp_recommend_task_settings"
        assert payload["side_effect_level"] == "P0_readonly"
        assert payload["can_apply_automatically"] is False
        selective = payload["recommendation"]["selective_dynamics"]
        assert selective["strategy"] == "fix_bottom_slab_layers"
        assert selective["fixed_atom_indices"] == [1, 2]
        assert selective["mobile_atom_indices"] == [3]
        assert selective["requires_user_review"] is True
        assert payload["recommendation"]["incar"]["NSW"]["recommended"] == "80"
        assert payload["recommendation"]["kpoints"]["mesh"][2] == 1
        assert any(
            ref["source_type"] == "official_documentation" for ref in payload["evidence_refs"]
        )
        assert "structure_axis_inferred_from_poscar" in payload["assumptions"]
        assert payload["application_plan"]["writes_files"] is False
    finally:
        process.kill()


def test_vasp_task_family_check_neb_detects_ready_fixture(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nIMAGES=1\nIBRION=3\nPOTIM=0.1\nLCLIMB=.TRUE.\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: neb\n", encoding="utf-8")
    for image in ["00", "01", "02"]:
        image_dir = tmp_path / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (image_dir / "OUTCAR").write_text("force on ions\n", encoding="utf-8")
    (tmp_path / "neb.dat").write_text("0 0.0\n1 0.1\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_neb_check", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["details"]["image_dirs"] == ["00", "01", "02"]
    finally:
        process.kill()


def test_vasp_task_family_check_aimd_rejects_missing_trajectory(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=100\nPOTIM=1.0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_task_family_check",
                    "arguments": {"workdir": str(tmp_path), "task_family": "aimd"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "needs_attention"
        assert "missing_aimd_trajectory_or_energy_output" in payload["blockers"]
    finally:
        process.kill()


def test_vasp_task_family_check_static_requires_static_outputs_not_relax_rules(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(["vasp.6.2.1", "General timing and accounting informations for this job:"]),
        encoding="utf-8",
    )
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        missing_energy = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {"workdir": str(tmp_path), "task_family": "static"},
            1,
        )
        assert missing_energy["status"] == "needs_attention"
        assert "static_energy_unparseable" in missing_energy["blockers"]
        assert "relax_requires_ionic_steps" not in missing_energy["blockers"]

        (tmp_path / "OUTCAR").write_text(
            "\n".join(
                [
                    "vasp.6.2.1",
                    "free  energy   TOTEN  =       -1.00000000 eV",
                    "General timing and accounting informations for this job:",
                ]
            ),
            encoding="utf-8",
        )
        accepted = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {"workdir": str(tmp_path), "task_family": "static"},
            2,
        )
        assert accepted["status"] == "ok"
        assert accepted["details"]["normal_termination"] is True
        assert accepted["details"]["energy_ev"] == -1.0
    finally:
        process.kill()


def test_vasp_task_family_check_charge_post_accepts_bader_artifacts(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nLAECHG=.TRUE.\n", encoding="utf-8")
    for name in ["CHGCAR", "AECCAR0", "AECCAR2"]:
        (tmp_path / name).write_text("grid fixture\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_charge_post_check",
                    "arguments": {"workdir": str(tmp_path)},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "ok"
        assert payload["details"]["artifacts"] == ["CHGCAR", "AECCAR0", "AECCAR2"]
    finally:
        process.kill()


def test_vasp_real_family_parsers_extract_core_metrics(tmp_path: Path) -> None:
    neb = tmp_path / "neb"
    write_minimal_vasp_input_set(neb)
    for image, energy, force in [("00", 0.0, 0.01), ("01", 0.4, 0.03), ("02", 0.1, 0.02)]:
        image_dir = neb / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (neb / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        (image_dir / "OSZICAR").write_text(
            f" 1 F= {energy:.6E} E0= {energy:.6E} d E =-.1E-04\n", encoding="utf-8"
        )
        (image_dir / "OUTCAR").write_text(f" 0 0 0 0 0 {force}\n", encoding="utf-8")
    (neb / "neb.dat").write_text("0.0 0.0\n0.5 0.4\n1.0 0.1\n", encoding="utf-8")

    dos = tmp_path / "dos"
    write_minimal_vasp_input_set(dos)
    (dos / "DOSCAR").write_text(
        "\n".join(["h"] * 5 + ["10 -10 3 5.5 1", "-1 0.1", "0 0.2", "1 0.3"]), encoding="utf-8"
    )
    (dos / "EIGENVAL").write_text(
        "\n".join(["h"] * 5 + ["2 1 2", "0 0 0 1", "1 4.0 1.0", "2 6.0 0.0"]),
        encoding="utf-8",
    )
    (dos / "PROCAR").write_text("procar\n", encoding="utf-8")

    aimd = tmp_path / "aimd"
    write_minimal_vasp_input_set(aimd)
    (aimd / "XDATCAR").write_text(
        "Direct configuration= 1\nDirect configuration= 2\n", encoding="utf-8"
    )
    (aimd / "OSZICAR").write_text("1 T= 300.0 E= -10.0\n2 T= 305.0 E= -9.5\n", encoding="utf-8")

    phonon = tmp_path / "phonon"
    write_minimal_vasp_input_set(phonon)
    (phonon / "FORCE_CONSTANTS").write_text("fc\n", encoding="utf-8")
    (phonon / "phonopy.yaml").write_text("frequency: -1.25\nfrequency: 2.5\n", encoding="utf-8")

    eos = tmp_path / "eos"
    write_minimal_vasp_input_set(eos)
    for label, volume, energy in [("vol_0", 10.0, -1.0), ("vol_1", 11.0, -1.1)]:
        directory = eos / label
        directory.mkdir()
        (directory / "OUTCAR").write_text(
            f"volume of cell : {volume}\nfree  energy   TOTEN  = {energy} eV\nin kB 1 2 3 4 5 6\n",
            encoding="utf-8",
        )

    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        calls = [
            ("vasp_parse_neb", {"workdir": str(neb)}),
            ("vasp_parse_dos_band", {"workdir": str(dos)}),
            ("vasp_parse_aimd", {"workdir": str(aimd)}),
            ("vasp_parse_phonon", {"workdir": str(phonon)}),
            ("vasp_parse_elastic_eos", {"workdir": str(eos)}),
        ]
        payloads = {}
        for name, args in calls:
            response = mcp_request(
                process,
                {
                    "jsonrpc": "2.0",
                    "id": len(payloads) + 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": args},
                },
            )
            payloads[name] = json.loads(response["result"]["content"][0]["text"])
        assert payloads["vasp_parse_neb"]["barrier"] == 0.4
        assert payloads["vasp_parse_dos_band"]["fermi_energy"] == 5.5
        assert payloads["vasp_parse_dos_band"]["band_gap"] == 2.0
        assert payloads["vasp_parse_aimd"]["temperature_drift"] == 5.0
        assert payloads["vasp_parse_phonon"]["imaginary_mode_count"] == 1
        assert payloads["vasp_parse_elastic_eos"]["fit_input"][0]["volume"] == 10.0
    finally:
        process.kill()


def test_vasp_neb_parser_reports_broken_image_reasons(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    for image, energy in [("00", 0.0), ("01", 0.4), ("02", 0.1)]:
        image_dir = tmp_path / image
        image_dir.mkdir()
        (image_dir / "POSCAR").write_text(
            (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
        )
        if image != "02":
            (image_dir / "OSZICAR").write_text(
                f" 1 F= {energy:.6E} E0= {energy:.6E} d E =-.1E-04\n",
                encoding="utf-8",
            )
        if image == "00":
            (image_dir / "OUTCAR").write_text(" 0 0 0 0.0 0.0 0.02\n", encoding="utf-8")
    (tmp_path / "neb.dat").write_text("0.0 0.0\n0.5 0.4\n1.0 0.1\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_parse_neb", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["barrier"] == 0.4
        assert payload["broken_images"] == ["01", "02"]
        assert payload["images"][0]["outcar_summary"]["status"] == "ok"
        assert payload["image_break_reasons"]["01"] == ["missing_outcar", "missing_max_force"]
        assert payload["image_break_reasons"]["02"] == [
            "missing_oszicar",
            "missing_outcar",
            "missing_energy",
            "missing_max_force",
        ]
    finally:
        process.kill()


def test_vasp_dos_band_parser_handles_spin_eigenval_and_procar_summary(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "DOSCAR").write_text(
        "\n".join(["h"] * 5 + ["10 -10 3 5.5 1", "-1 0.1", "0 0.2", "1 0.3"]),
        encoding="utf-8",
    )
    (tmp_path / "EIGENVAL").write_text(
        "\n".join(
            [
                "h",
                "h",
                "h",
                "h",
                "h",
                "4 1 2",
                "0 0 0 1",
                "1 4.0 4.5 1.0 1.0",
                "2 6.0 6.5 0.0 0.0",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "PROCAR").write_text(
        "# of k-points:     1         # of bands:     2         # of ions:     3\n"
        "ion      s      p      d      tot\n"
        "tot    0.1    0.2    0.3    0.6\n",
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
                "params": {"name": "vasp_parse_dos_band", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["spin_channels"] == 2
        assert payload["band_gap"] == 2.0
        assert payload["spin_band_gaps"] == {"up": 2.0, "down": 2.0}
        assert payload["procar_summary"]["kpoint_count"] == 1
        assert payload["procar_summary"]["band_count"] == 2
        assert payload["procar_summary"]["has_projection_weights"] is True
    finally:
        process.kill()


def test_vasp_profile_validation_and_recovery_advice(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\nISIF=2\nEDIFFG=-0.03\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: relax\n", encoding="utf-8")
    (tmp_path / "OUTCAR").write_text("WARNING: NELM reached before convergence\n", encoding="utf-8")
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "CHGCAR").write_text("chg\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_validate_incar_profile",
                    "arguments": {"workdir": str(tmp_path), "profile": "relax"},
                },
            },
        )
        profile_payload = json.loads(response["result"]["content"][0]["text"])
        assert profile_payload["status"] == "ok"
        assert profile_payload["method_profile_declared"] is True

        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "vasp_recovery_advice", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        recovery_payload = json.loads(response["result"]["content"][0]["text"])
        assert recovery_payload["restart_eligible"] is True
        assert any("NELM" in item for item in recovery_payload["recommendations"])
    finally:
        process.kill()


def test_vasp_profile_validation_rejects_conflicting_runbook_and_bad_combinations(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=5\nICHARG=2\nLORBIT=11\nISMEAR=0\nSIGMA=-0.1\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: relax\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "vasp_validate_incar_profile",
                    "arguments": {"workdir": str(tmp_path), "profile": "dos"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "invalid"
        assert payload["declared_profiles"] == ["relax"]
        assert "runbook_method_profile_conflict" in payload["blockers"]
        assert "nsw_value_not_allowed" in payload["blockers"]
        assert "icharg_value_not_allowed" in payload["blockers"]
        assert "sigma_must_be_nonnegative" in payload["blockers"]
    finally:
        process.kill()


def test_vasp_acceptance_check_rejects_method_profile_conflict(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text("method_profile: relax\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "reached required accuracy - stopping structural energy minimisation\n"
        "free  energy   TOTEN  =      -1.000000 eV\n"
        "General timing and accounting informations for this job:\n",
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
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
                "params": {
                    "name": "vasp_acceptance_check",
                    "arguments": {"workdir": str(tmp_path), "task_type": "static"},
                },
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["status"] == "rejected"
        assert "method_profile_valid" in payload["blockers"]
        assert "runbook_method_profile_conflict" in payload["profile_summary"]["blockers"]
    finally:
        process.kill()


def test_vasp_task_readiness_audit_reports_full_checklist_and_structured_risks(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=80\nIBRION=2\nISIF=2\n",
        encoding="utf-8",
    )
    (tmp_path / "KPOINTS").write_text(
        "Gamma\n0\nGamma\n3 3 2\n0 0 0\n",
        encoding="utf-8",
    )
    (tmp_path / "POSCAR").write_text(
        "\n".join(
            [
                "O on H slab",
                "1.0",
                "6 0 0",
                "0 6 0",
                "0 0 10",
                "H O",
                "1 1",
                "Cartesian",
                "0 0 0",
                "0 0 1.0",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "POTCAR").write_text(
        "VRHFIN =O: p4\nENMAX = 400; ENMIN = 300\nVRHFIN =H: s1\nENMAX = 250; ENMIN = 200\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text(
        "method_profile: adsorption\ntask_family: adsorption\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        catalog = call_mcp_tool(process, "vasp_rule_catalog", {}, 1)
        assert catalog["section_count"] == 26
        assert "directory_integrity" in catalog["section_ids"]
        assert "risk_output" in catalog["section_ids"]

        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "adsorption", "stage": "acceptance"},
            2,
        )
        assert payload["status"] in {"BLOCK", "FAIL"}
        assert payload["coverage"]["section_count"] == 26
        assert payload["risk_levels"] == [
            "PASS",
            "WARN",
            "REVIEW",
            "BLOCK",
            "FAIL",
            "RUNNING",
            "PENDING",
        ]

        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "potcar.symbol_order_mismatch" in check_ids
        assert "kpoints.slab_z_not_one" in check_ids
        assert "adsorption.missing_site_provenance" in check_ids
        assert "directory.missing_output.OUTCAR" in check_ids
        assert "provenance.missing_stage_id" in check_ids
        for finding in payload["findings"]:
            assert {"evidence_file", "actual_value", "expected_rule", "impact"}.issubset(finding)
    finally:
        process.kill()


def test_vasp_task_readiness_audit_static_acceptance_does_not_require_relax_accuracy(
    tmp_path: Path,
) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nIBRION=-1\nISMEAR=0\nSIGMA=0.05\nLCHARG=.TRUE.\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                "free  energy   TOTEN  =      -1.234567 eV",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.12345670E+01 E0= -.12345670E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "CHGCAR").write_text("charge grid\n", encoding="utf-8")
    (tmp_path / "vasp.err").write_text("", encoding="utf-8")
    (tmp_path / "slurm.sh").write_text(
        "#!/bin/bash\n#SBATCH -N 1\n#SBATCH -n 16\n#SBATCH -t 00:10:00\n"
        "module load VASP\nsrun vasp_std\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text(
        "\n".join(
            [
                "stage_id: stage-static-001",
                "logical_item: static-energy",
                "parent_stage: stage-relax-001",
                "input_source: accepted CONTCAR",
                "job_id: 12345",
                "node: test-node",
                "submitted_at: 2026-06-27T00:00:00Z",
                "completed_at: 2026-06-27T00:05:00Z",
                "runtime: 00:05:00",
                "method_profile: static",
                "task_family: static",
                "energy_unit: eV",
                "energy_source: static",
                "clean_parent_reference: clean-parent",
                "gas_reference: gas-reference",
                "adsorption_energy_formula: E_ads = E_total - E_clean - E_gas",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "static", "stage": "acceptance"},
            1,
        )
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert "static.required_accuracy_missing" not in check_ids
        assert payload["sections"]["static_acceptance"]["status"] in {"PASS", "WARN", "REVIEW"}
        assert payload["parsed"]["outcar"]["toten"] == -1.234567
    finally:
        process.kill()


def test_vasp_task_readiness_audit_band_requires_line_mode_kpoints(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "CHGCAR").write_text("charge grid\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_readiness_audit",
            {"workdir": str(tmp_path), "task_family": "band", "stage": "preflight"},
            1,
        )
        check_ids = {finding["check_id"] for finding in payload["findings"]}
        assert payload["requested_task_family"] == "band"
        assert payload["task_family"] == "dos_band"
        assert "kpoints.band_not_line_mode" in check_ids
        assert any(
            item["section"] == "kpoints" and item["owner_mcp"] == "chem-vaspkit-vtst"
            for item in payload["recommended_followup_tools"]
        )
    finally:
        process.kill()


def test_vasp_recovery_advice_classifies_restart_artifacts_after_walltime(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "OUTCAR").write_text("wall time exceeded\n", encoding="utf-8")
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.100000E+01 E0= -.100000E+01 d E =-.1E-04\n", encoding="utf-8"
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "WAVECAR").write_text("wave\n", encoding="utf-8")
    (tmp_path / "vasp.err").write_text("CANCELLED DUE TO TIME LIMIT\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        response = mcp_request(
            process,
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {"name": "vasp_recovery_advice", "arguments": {"workdir": str(tmp_path)}},
            },
        )
        payload = json.loads(response["result"]["content"][0]["text"])
        assert payload["restart_eligible"] is True
        assert payload["restart_mode"] == "wavefunction_only"
        assert payload["missing_restart_artifacts"] == ["CHGCAR"]
        assert any("CHGCAR missing" in item for item in payload["recommendations"])
    finally:
        process.kill()


def test_vasp_required_task_family_tools_run_on_fixture(tmp_path: Path) -> None:
    write_minimal_vasp_input_set(tmp_path)
    (tmp_path / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNSW=0\nISMEAR=0\nSIGMA=0.05\nLCHARG=.TRUE.\nLWAVE=.TRUE.\n",
        encoding="utf-8",
    )
    (tmp_path / "runbook.md").write_text(
        "method_profile: static\ntask_family: static\n", encoding="utf-8"
    )
    (tmp_path / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (tmp_path / "OUTCAR").write_text(
        "reached required accuracy - stopping structural energy minimisation\n"
        "free  energy   TOTEN  =      -1.000000 eV\n"
        "General timing and accounting informations for this job:\n",
        encoding="utf-8",
    )
    (tmp_path / "CONTCAR").write_text(
        (tmp_path / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (tmp_path / "WAVECAR").write_text("wave\n", encoding="utf-8")
    (tmp_path / "CHGCAR").write_text("chg\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        matrix = call_mcp_tool(process, "vasp_task_family_matrix", {}, 1)
        assert matrix["status"] == "ok"
        assert {"static", "neb", "dos_band", "aimd", "phonon", "defect", "hybrid"}.issubset(
            matrix["families"]
        )

        gamma = call_mcp_tool(process, "vasp_kpoints_plan", {"strategy": "gamma"}, 2)
        line = call_mcp_tool(
            process,
            "vasp_kpoints_plan",
            {"strategy": "line", "line_path": ["G 0 0 0", "X 0.5 0 0"]},
            3,
        )
        slab = call_mcp_tool(
            process, "vasp_kpoints_plan", {"strategy": "slab-2d", "mesh": [4, 4, 9]}, 4
        )
        assert gamma["mode"] == "Gamma"
        assert line["mode"] == "Line-mode"
        assert "4 4 1" in slab["content"]

        potcar = call_mcp_tool(
            process,
            "vasp_potcar_verify_order",
            {"poscar_path": str(tmp_path / "POSCAR"), "potcar_path": str(tmp_path / "POTCAR")},
            5,
        )
        assert potcar["status"] == "ok"
        assert potcar["poscar_symbols"] == ["H"]

        compiled = call_mcp_tool(
            process,
            "vasp_input_bundle_compile",
            {
                "workdir": str(tmp_path / "compiled"),
                "task_family": "dos",
                "poscar_path": str(tmp_path / "POSCAR"),
                "potcar_path": str(tmp_path / "POTCAR"),
                "write": True,
            },
            6,
        )
        assert compiled["status"] == "compiled"
        assert (tmp_path / "compiled" / "INCAR").exists()
        assert (tmp_path / "compiled" / "POSCAR").exists()
        assert (tmp_path / "compiled" / "POTCAR").exists()
        assert "NEDOS" in compiled["files"]["INCAR"]["content"]
        assert compiled["input_summary"]["status"] == "ok"

        accepted = call_mcp_tool(
            process,
            "vasp_acceptance_by_family",
            {
                "workdir": str(tmp_path),
                "task_family": "static",
                **vasp_result_qualification_refs("static-tools"),
            },
            7,
        )
        assert accepted["status"] == "accepted"
        assert accepted["result_qualification"]["status"] == "PASS"
        assert accepted["task_readiness_audit"]["coverage"]["section_count"] == 26
        assert accepted["task_readiness_audit"]["sections"]["static_acceptance"]["status"] in {
            "PASS",
            "WARN",
            "REVIEW",
        }

        route = call_mcp_tool(
            process,
            "vasp_postprocess_route",
            {"workdir": str(tmp_path), "task_family": "dos"},
            8,
        )
        assert "vaspkit_dos_postprocess" in route["required_tools"]
        assert any(step["ready"] is False for step in route["steps"])

        restart = call_mcp_tool(
            process,
            "vasp_restart_plan",
            {
                "workdir": str(tmp_path),
                "task_family": "static",
                "target_workdir": str(tmp_path / "restart"),
            },
            9,
        )
        assert restart["status"] == "ok"
        assert restart["restart_mode"] == "wavefunction_and_charge"
        assert {"CONTCAR", "WAVECAR", "CHGCAR"}.issubset(set(restart["copy_files"]))
    finally:
        process.kill()


def test_vasp_restart_plan_remote_backend_preserves_source_path(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "remote_campaign" / "parent_dual_relax"
    write_completed_vasp_task(workdir, task_family="relax", logical_task_id="parent_dual_relax")
    (workdir / "WAVECAR").write_text("wavefunction\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_restart_plan",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "relax",
                "remote_fixture_mode": "local_snapshot",
            },
            1,
        )

        assert payload["backend"] == "remote"
        assert payload["workdir"] == str(workdir)
        assert payload["source_workdir"] == str(workdir)
        assert payload["snapshot_workdir"] != payload["source_workdir"]
        assert payload["status"] == "ok"
        assert "CONTCAR" in payload["copy_files"]
        assert "WAVECAR" in payload["copy_files"]
        assert "D:\\home" not in payload["workdir"]
    finally:
        process.kill()
