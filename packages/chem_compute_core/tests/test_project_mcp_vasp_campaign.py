from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from _mcp_test_helpers import (
    ROOT,
    call_mcp_tool,
    initialize_mcp,
    start_mcp_server,
    vasp_submit_preflight_refs,
    write_completed_vasp_task,
    write_minimal_vasp_input_set,
)


def mocked_remote_snapshot_result(
    source_workdir: str, *, stdout: str = "", **extra: object
) -> dict[str, object]:
    marker = f"__CHEM_TRANSPORT_PATH_V1__|observed|{source_workdir.encode('utf-8').hex()}|\n"
    return {
        "status": "completed",
        "failure_class": None,
        "stdout": stdout,
        "stderr": marker,
        **extra,
    }


def test_vasp_campaign_classifier_summarizes_task_states(tmp_path: Path) -> None:
    finished = tmp_path / "campaign" / "ads_static_finished"
    continuable = tmp_path / "campaign" / "ads_relax_continuable"
    blocked = tmp_path / "campaign" / "ads_static_blocked"
    not_started = tmp_path / "campaign" / "ads_static_not_started"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    write_minimal_vasp_input_set(continuable)
    (continuable / "OUTCAR").write_text("running before interruption\n", encoding="utf-8")
    (continuable / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (continuable / "CONTCAR").write_text(
        (continuable / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    write_minimal_vasp_input_set(blocked)
    (blocked / "vasp.err").write_text("ZBRENT: fatal error\n", encoding="utf-8")
    write_minimal_vasp_input_set(not_started)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "project_root": str(tmp_path / "campaign"),
                "task_dirs": [
                    str(finished),
                    str(continuable),
                    str(blocked),
                    str(not_started),
                ],
            },
        )

        states = {task["name"]: task["state"] for task in payload["tasks"]}
        assert states["ads_static_finished"] == "finished"
        assert states["ads_relax_continuable"] == "continuable"
        assert states["ads_static_blocked"] == "blocked"
        assert states["ads_static_not_started"] == "not_started"
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["continuable"] == 1
        assert payload["summary"]["blocked"] == 1
        assert payload["summary"]["not_started"] == 1
        assert payload["tasks"][0]["metrics"]["energy_toten_ev"] == -1.0
    finally:
        process.kill()


def test_vasp_campaign_dag_classifies_derived_stages(tmp_path: Path) -> None:
    root = tmp_path / "campaign"
    relax_done = root / "ads_a_relax"
    static_done = relax_done / "static"
    dos_ready = relax_done / "dos"
    failed_phonon = relax_done / "phonon"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_completed_vasp_task(
        static_done,
        task_family="static",
        logical_task_id="ads_a_static",
        parent_workdir=relax_done,
    )
    write_minimal_vasp_input_set(dos_ready)
    (dos_ready / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\nICHARG=11\n", encoding="utf-8")
    write_minimal_vasp_input_set(failed_phonon)
    (failed_phonon / "vasp.err").write_text("out of memory\n", encoding="utf-8")
    manifest = root / "manifest.tsv"
    manifest.write_text(f"task_id\tworkdir\nads_a\t{relax_done}\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign_dag",
            {
                "project_root": str(root),
                "manifest_path": str(manifest),
                "stage_rules": [
                    {
                        "stage": "static",
                        "path": "static",
                        "task_family": "static",
                        "parent_stage": "relax",
                    },
                    {
                        "stage": "dos",
                        "path": "dos",
                        "task_family": "dos_band",
                        "parent_stage": "static",
                    },
                    {
                        "stage": "bader",
                        "path": "bader",
                        "task_family": "charge_post",
                        "parent_stage": "static",
                    },
                    {
                        "stage": "phonon",
                        "path": "phonon",
                        "task_family": "phonon",
                        "parent_stage": "relax",
                    },
                ],
            },
        )

        assert payload["status"] == "ok"
        main = payload["tasks"][0]
        stages = {stage["stage"]: stage for stage in main["stages"]}
        assert stages["relax"]["state"] == "finished"
        assert stages["static"]["state"] == "finished"
        assert stages["dos"]["state"] == "ready"
        assert stages["bader"]["state"] == "missing"
        assert stages["phonon"]["state"] == "blocked"
        assert stages["phonon"]["failure"]["failure_family"] == "resource_oom"
        assert stages["dos"]["next_action"] == "submit"
        assert payload["summary"]["missing"] == 1
        assert payload["summary"]["ready"] == 1
        assert payload["summary"]["blocked"] == 1
    finally:
        process.kill()


def test_diagnose_vasp_stage_failure_returns_recovery_strategy(tmp_path: Path) -> None:
    workdir = tmp_path / "campaign" / "failed_aimd"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=100\nPOTIM=1.0\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    (workdir / "vasp.err").write_text(
        "slurmstepd: error: Detected oom-kill event\n", encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "diagnose_vasp_stage_failure",
            {"workdir": str(workdir), "task_family": "aimd"},
        )

        assert payload["status"] == "ok"
        assert payload["failure_family"] == "resource_oom"
        assert payload["severity"] == "BLOCK"
        assert payload["auto_recoverable"] is True
        assert (
            payload["recommended_action"] == "increase_memory_or_reduce_parallelism_then_continue"
        )
        assert payload["required_human_review"] is False
        assert any(item["path"].endswith("vasp.err") for item in payload["evidence"])
    finally:
        process.kill()


def test_diagnose_vasp_stage_failure_flags_numeric_divergence(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "diverging_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=400\nIBRION=2\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(
        " 352 F= -.70935632E+03 E0= -.70935632E+03 d E =-.1\n"
        " 353 F= -.80997706E+03 E0= -.80997706E+03 d E =-.1\n"
        " 354 F= -.30870323E+03 E0= -.30870323E+03 d E = .4\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text(
        "FORCES max atom 254.611229\nFORCES max atom 606.522857\n",
        encoding="utf-8",
    )
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "diagnose_vasp_stage_failure",
            {"workdir": str(workdir), "task_family": "relax"},
        )

        assert payload["status"] == "ok"
        assert payload["failure_family"] == "numeric_divergence"
        assert payload["severity"] in {"REVIEW", "WARN", "BLOCK"}
        assert payload["recommended_action"] == "monitor_or_review_structure_electronic_stability"
        assert payload["numeric_anomalies"]["max_force_ev_per_ang"] == 606.522857
        assert payload["numeric_anomalies"]["max_energy_jump_ev"] > 400
        assert "large_oszicar_energy_jump" in payload["numeric_anomalies"]["warnings"]
        assert "large_force_spike" in payload["numeric_anomalies"]["warnings"]
    finally:
        process.kill()


def test_vasp_parse_max_force_uses_total_force_force_columns_only() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp, vasp_audit_utils

    outcar_text = "\n".join(
        [
            "unrelated numeric row 1.0 2.0 3.0 900.0 900.0 900.0",
            " TOTAL-FORCE (eV/Angst)",
            " -------------------------------------------------------------------",
            "   154.479000  10.000000  20.000000   0.300000  0.400000  0.500000",
            "",
            " POSITION                                       TOTAL-FORCE (eV/Angst)",
            " -------------------------------------------------------------------",
            "    13.965700   0.000000   0.000000   0.100000  0.200000  0.300000",
            "",
        ]
    )

    # The final complete ionic block is the current force, not the historic peak.
    outcar_text += "\n"
    expected = math.hypot(0.1, 0.2, 0.3)
    assert vasp.parse_max_force(outcar_text) == expected
    assert vasp_audit_utils.parse_max_force(outcar_text) == expected


def test_diagnose_vasp_stage_failure_running_without_fatal_marker_monitors(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "running_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text(
        "ENCUT=400\nEDIFF=1E-5\nNELM=120\nNSW=400\nIBRION=2\n", encoding="utf-8"
    )
    (workdir / "OSZICAR").write_text(
        " 352 F= -.70935632E+03 E0= -.70935632E+03 d E =-.1\n"
        " 353 F= -.70968542E+03 E0= -.70968542E+03 d E =-.1\n",
        encoding="utf-8",
    )
    (workdir / "OUTCAR").write_text(
        " NELM = 120 maximum number of electronic SC steps\n"
        " running on MPI ranks without any abort or crash marker\n"
        " TOTAL-FORCE (eV/Angst)\n"
        " -------------------------------------------------------------------\n"
        "     4.000000  5.000000  6.000000    0.300000  0.400000  0.500000\n"
        " -------------------------------------------------------------------\n",
        encoding="utf-8",
    )
    (workdir / "vasp.err").write_text("", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "diagnose_vasp_stage_failure",
            {
                "workdir": str(workdir),
                "task_family": "relax",
                "scheduler_state": "RUNNING",
            },
        )

        assert payload["status"] == "ok"
        assert payload["failure_family"] == "running"
        assert payload["severity"] == "RUNNING"
        assert payload["recommended_action"] == "monitor_running_job"
        assert payload["numeric_anomalies"]["has_numeric_anomaly"] is False
        assert payload["numeric_anomalies"]["max_force_ev_per_ang"] == 0.7071067811865476
    finally:
        process.kill()


def test_monitor_vasp_campaign_readonly_merges_queue_nodes_dag_and_failures(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    relax_done = root / "ads_a_relax"
    failed_static = relax_done / "static"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_minimal_vasp_input_set(failed_static)
    (failed_static / "vasp.err").write_text("ZBRENT: fatal error\n", encoding="utf-8")
    manifest = root / "manifest.tsv"
    manifest.write_text(f"task_id\tworkdir\nads_a\t{relax_done}\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "monitor_vasp_campaign_readonly",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "stage_rules": [{"stage": "static", "path": "static", "task_family": "static"}],
                "fixture_squeue_stdout": f"40777|64cores|ads_a_static|yangz|PENDING|0:00|1|Resources|{failed_static}\n",
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|alloc|64|64/0/0/64|\n",
            },
        )

        assert payload["status"] == "ok"
        assert payload["side_effect_level"] == "P3_remote_read"
        assert payload["queue"]["jobs"][0]["job_id"] == "40777"
        assert payload["idle_nodes"] == ["cn7"]
        assert payload["stage_dag"]["summary"]["blocked"] == 1
        assert payload["recent_failures"][0]["failure_family"] == "runtime_zbrent"
        assert payload["mcp_warnings"] == []
    finally:
        process.kill()


def test_monitor_vasp_campaign_readonly_defaults_to_manifest_only_without_stage_expansion(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    relax_done = root / "ads_a_relax"
    static_top = root / "benzaldehyde_gas_static"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_completed_vasp_task(
        static_top,
        task_family="static",
        logical_task_id="benzaldehyde_gas_static",
    )
    manifest = root / "manifest.tsv"
    manifest.write_text(
        f"task_id\tworkdir\nads_a\t{relax_done}\nbenzaldehyde_gas_static\t{static_top}\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "monitor_vasp_campaign_readonly",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "fixture_squeue_stdout": "",
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["stage_dag"]["summary"]["missing"] == 0
        assert len(payload["stage_dag"]["tasks"]) == 2
        static_task = next(
            task
            for task in payload["stage_dag"]["tasks"]
            if task["workdir"].endswith("benzaldehyde_gas_static")
        )
        assert static_task["stages"][0]["stage"] == "static"
        assert static_task["stages"][0]["task_family"] == "static"
        assert len(static_task["stages"]) == 1
    finally:
        process.kill()


def test_classify_vasp_campaign_scheduler_state_overrides_finished_outputs(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    finished_parent = root / "ads_a_relax"
    running_static = finished_parent / "static"
    write_completed_vasp_task(finished_parent, task_family="relax", logical_task_id="ads_a_relax")
    write_completed_vasp_task(running_static, task_family="static", logical_task_id="ads_a_static")
    manifest = root / "manifest.tsv"
    manifest.write_text(f"task_id\tworkdir\nads_a\t{finished_parent}\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    f"40758|64cores|zzh.vasp|gengzi|RUNNING|0:10|1|cn8|{running_static}\n"
                ),
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["summary"]["running"] == 1
        running = [task for task in payload["tasks"] if task["state"] == "running"]
        assert len(running) == 1
        assert running[0]["workdir"].endswith("/static") or running[0]["workdir"].endswith(
            "\\static"
        )
        assert running[0]["scheduler_job_id"] == "40758"
    finally:
        process.kill()


def test_classify_vasp_campaign_remote_relative_task_dirs_use_project_root(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    parent = root / "parent_dual_relax"
    large = root / "co111_large_benzaldehyde_cc_relax"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="parent_dual_relax")
    write_completed_vasp_task(
        large, task_family="relax", logical_task_id="co111_large_benzaldehyde_cc_relax"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "task_dirs": ["parent_dual_relax", "co111_large_benzaldehyde_cc_relax"],
                "remote_fixture_mode": "local_snapshot",
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    f"40655|104cores|parent_dual_relax|gengzi|RUNNING|4-08:35|1|cn11|{parent}\n"
                    f"40692|64cores|co111_large_benz_cc_relax|gengzi|RUNNING|3-03:20|1|cn5|{large}\n"
                ),
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["summary"]["running"] == 2
        assert payload["summary"]["not_started"] == 0
        assert {task["workdir"] for task in payload["tasks"]} == {str(parent), str(large)}
        assert all(task["scheduler_state"] == "RUNNING" for task in payload["tasks"])
        assert all(task["files"]["INCAR"]["exists"] is True for task in payload["tasks"])
        assert all(task["files"]["OUTCAR"]["exists"] is True for task in payload["tasks"])
    finally:
        process.kill()


def test_monitor_vasp_campaign_readonly_relative_task_dirs_do_not_contradict_queue(
    tmp_path: Path,
) -> None:
    root = tmp_path / "campaign"
    parent = root / "parent_dual_relax"
    large = root / "co111_large_benzaldehyde_cc_relax"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="parent_dual_relax")
    write_completed_vasp_task(
        large, task_family="relax", logical_task_id="co111_large_benzaldehyde_cc_relax"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "monitor_vasp_campaign_readonly",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(root),
                "task_dirs": ["parent_dual_relax", "co111_large_benzaldehyde_cc_relax"],
                "remote_fixture_mode": "local_snapshot",
                "include_scheduler_state": True,
                "fixture_squeue_stdout": (
                    f"40655|104cores|parent_dual_relax|gengzi|RUNNING|4-08:35|1|cn11|{parent}\n"
                    f"40692|64cores|co111_large_benz_cc_relax|gengzi|RUNNING|3-03:20|1|cn5|{large}\n"
                ),
                "fixture_sinfo_stdout": (
                    "cn5|alloc|64|64/0/0/64|64cores\n"
                    "cn11|alloc|104|104/0/0/104|104cores\n"
                    "cn8|idle|64|0/64/0/64|64cores\n"
                ),
            },
            1,
        )

        assert len(payload["queue"]["jobs"]) == 2
        assert payload["campaign_classification"]["summary"]["running"] == 2
        assert payload["campaign_classification"]["summary"]["not_started"] == 0
        assert all(
            task["stages"][0]["scheduler_state"] == "RUNNING"
            for task in payload["stage_dag"]["tasks"]
        )
        assert "cn8" in payload["idle_nodes"]
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_unifies_checks_and_node_policy(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "relax_parent"
    static_task = tmp_path / "campaign" / "static_child"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax_parent")
    write_minimal_vasp_input_set(static_task)
    (static_task / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(static_task),
                "campaign_root": str(static_task.parent),
                "logical_task_id": "static_child",
                "task_family": "static",
                **vasp_submit_preflight_refs(
                    "static-child", workdir=static_task, task_family="static"
                ),
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|mixed|64|32/0/32/64|\n",
            },
        )

        assert payload["status"] == "ok"
        assert payload["can_submit"] is True
        assert payload["blocking_reasons"] == []
        assert payload["selected_node"] == "cn7"
        assert payload["selected_partition"] == "52cores"
        assert payload["script_edits_needed"] == [
            "write_or_update_slurm_script",
            "write_provenance",
        ]
        assert payload["validation_evidence"]["family_check"]["mode"] == "preflight"
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_blocks_existing_active_same_workdir(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "parent_dual_relax"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=400\nIBRION=2\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "parent_dual_relax",
                "task_family": "relax",
                "naming_policy": "preserve",
                "authorized_nodes": ["cn10", "cn11"],
                "partition_candidates": ["104cores", "64cores"],
                "resources": {"nodes": 1},
                "fixture_sinfo_stdout": "cn10|idle|104|0/104/0/104|\ncn11|alloc|104|104/0/0/104|\n",
                "fixture_squeue_stdout": (
                    f"40655|104cores|parent_dual_relax|gengzi|RUNNING|4-12:31|1|cn11|{workdir}\n"
                ),
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["can_submit"] is False
    assert "existing_active_job_same_workdir" in payload["blocking_reasons"]
    assert payload["active_job_conflict"]["jobs"][0]["job_id"] == "40655"


def test_preflight_vasp_submission_strategy_accepts_static_subdir_canonical_layout(
    tmp_path: Path,
) -> None:
    parent = tmp_path / "campaign" / "g-NH2O"
    static_task = parent / "static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="g-NH2O")
    write_minimal_vasp_input_set(static_task)
    (static_task / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(static_task),
                "campaign_root": str(parent.parent),
                "logical_task_id": "g-NH2O-static",
                "task_family": "static",
                **vasp_submit_preflight_refs(
                    "g-nh2o-static", workdir=static_task, task_family="static"
                ),
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorized_nodes": ["cn8", "cn10"],
                "fixture_sinfo_stdout": "cn8|idle|64|0/64/0/64|\ncn10|idle|104|0/104/0/104|\n",
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["can_submit"] is True
        assert "canonical_directory_invalid" not in payload["blocking_reasons"]
        canonical = payload["validation_evidence"]["canonical_directory"]
        assert canonical["is_canonical"] is True
        assert canonical["canonical_workdir"].endswith("/g-NH2O/static") or canonical[
            "canonical_workdir"
        ].endswith("\\g-NH2O\\static")
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_supports_continuation_family(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "relax_continuable"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=60\nIBRION=2\n", encoding="utf-8")
    (workdir / "OUTCAR").write_text("partial VASP output\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(
        " 1 F= -.10000000E+01 E0= -.10000000E+01 d E =-.100000E-05\n",
        encoding="utf-8",
    )
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "relax_continuable",
                "task_family": "continuation",
                **vasp_submit_preflight_refs(
                    "relax-continuable", workdir=workdir, task_family="restart"
                ),
                "authorized_nodes": ["cn8", "cn10"],
                "fixture_sinfo_stdout": "cn8|idle|64|0/64/0/64|\ncn10|idle|104|0/104/0/104|\n",
            },
            1,
        )

        assert payload["status"] == "ok"
        assert payload["task_family"] == "restart"
        assert payload["can_submit"] is True
        assert "family_preflight_failed" not in payload["blocking_reasons"]
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_family_resource_policy_controls_node_cost(
    tmp_path: Path,
) -> None:
    cases = {
        "static": (False, "cn8", "64cores"),
        "relax": (False, "cn8", "64cores"),
        "dos_band": (False, "cn8", "64cores"),
        "charge_post": (False, "cn8", "64cores"),
        "defect": (False, "cn8", "64cores"),
        "elastic_eos": (False, "cn8", "64cores"),
        "restart": (False, "cn8", "64cores"),
        "neb": (True, "cn10", "104cores"),
        "phonon": (True, "cn10", "104cores"),
        "aimd": (True, "cn10", "104cores"),
        "soc_magnetism": (True, "cn10", "104cores"),
        "hybrid": (True, "cn10", "104cores"),
    }
    sinfo = "cn8|idle|64|0/64/0/64|\ncn10|idle|104|0/104/0/104|\n"
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        for request_id, (family, expected) in enumerate(cases.items(), start=1):
            prefer_high_cpu, expected_node, expected_partition = expected
            workdir = tmp_path / "campaign" / f"{family}_child"
            write_minimal_vasp_input_set(workdir)
            payload = call_mcp_tool(
                process,
                "preflight_vasp_submission_strategy",
                {
                    "backend": "local",
                    "workdir": str(workdir),
                    "campaign_root": str(workdir.parent),
                    "logical_task_id": f"{family}_child",
                    "task_family": family,
                    "authorized_nodes": ["cn8", "cn10"],
                    "partition_candidates": ["104cores", "64cores"],
                    "fixture_sinfo_stdout": sinfo,
                },
                request_id,
            )

            assert payload["node_strategy"]["resource_policy"]["prefer_high_cpu"] is (
                prefer_high_cpu
            )
            assert payload["selected_node"] == expected_node
            assert payload["selected_partition"] == expected_partition
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_honors_explicit_48_cpu_request(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "campaign" / "phonon_child"
    write_minimal_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "local",
                "workdir": str(workdir),
                "campaign_root": str(workdir.parent),
                "logical_task_id": "phonon_child",
                "task_family": "phonon",
                "authorized_nodes": ["cn3", "cn4"],
                "partition_candidates": ["48cores"],
                "resources": {"nodes": 1, "ntasks": 48, "walltime": "48:00:00"},
                "fixture_sinfo_stdout": "cn3|idle|48|0/48/0/48|\ncn4|idle|48|0/48/0/48|\n",
            },
        )

        strategy = payload["node_strategy"]
        assert strategy["status"] == "ok"
        assert strategy["node"] in {"cn3", "cn4"}
        assert strategy["partition"] == "48cores"
        assert strategy["resource_policy"]["recommended_min_cpus"] == 64
        assert strategy["resource_policy"]["hard_min_cpus_per_node"] == 48
        assert "no_authorized_node_satisfies_explicit_resources" not in payload["blocking_reasons"]
        assert payload["can_submit"] is False
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_allows_fresh_remote_static_child(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    parent = remote_root / "relax_parent"
    static_task = remote_root / "static_child"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="relax_parent")
    write_minimal_vasp_input_set(static_task)
    (static_task / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(static_task),
                "campaign_root": str(remote_root),
                "logical_task_id": "static_child",
                "task_family": "static",
                **vasp_submit_preflight_refs(
                    "remote-static-child", workdir=static_task, task_family="static"
                ),
                "parent_workdir": str(parent),
                "parent_accepted": True,
                "authorized_nodes": ["cn7", "cn9"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\ncn9|mixed|64|32/0/32/64|\n",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["can_submit"] is True
        assert "family_preflight_failed" not in payload["blocking_reasons"]
        assert payload["selected_node"] == "cn7"
        family_check = payload["validation_evidence"]["family_check"]
        assert family_check["mode"] == "preflight"
        assert family_check["details"]["outputs"] == []
        assert family_check["details"]["normal_termination"] is False
        assert family_check["details"]["energy_ev"] is None
    finally:
        process.kill()


def test_preflight_vasp_submission_strategy_reports_staging_before_family_checks(
    tmp_path: Path,
) -> None:
    """A remote preflight must point to input staging when the remote directory is incomplete."""
    remote_root = tmp_path / "remote_campaign"
    workdir = remote_root / "static_child"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    (workdir / "KPOINTS").unlink()
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "preflight_vasp_submission_strategy",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "campaign_root": str(remote_root),
                "logical_task_id": "static_child",
                "task_family": "static",
                "remote_fixture_mode": "local_snapshot",
                "authorized_nodes": ["cn7"],
                "fixture_sinfo_stdout": "cn7|idle|52|0/52/0/52|\n",
            },
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["can_submit"] is False
    assert "input_staging_required" in payload["blocking_reasons"]
    staging = payload["validation_evidence"]["input_staging"]
    assert staging["status"] == "required"
    assert staging["missing"] == ["KPOINTS"]
    assert staging["execution_order"][:3] == [
        "local_input_generation",
        "remote_input_staging",
        "remote_readback_verification",
    ]
    assert payload["validation_evidence"]["family_check"] is None


def test_vasp_task_family_check_remote_preflight_accepts_remote_file_metadata(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "remote_static"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    (workdir / "POSCAR").write_text(
        "Pt H\n1.0\n10 0 0\n0 10 0\n0 0 20\nPt H\n1 1\nCartesian\n0 0 0\n1 1 1\n",
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text(
        "TITEL = PAW_PBE Pt 01Jan2000\nVRHFIN =Pt: d9s1\nEnd of Dataset\n"
        + ("x" * 4096)
        + "\nTITEL = PAW_PBE H 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_task_family_check",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "static",
                "mode": "preflight",
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["mode"] == "preflight"
        assert payload["blockers"] == []
        assert payload["details"]["outputs"] == []
        assert payload["remote"]["status"] == "ok"
        assert payload["remote"]["files"]
    finally:
        process.kill()


def test_vasp_campaign_classifier_supports_remote_snapshot_manifest(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    finished = remote_root / "ads_static_finished"
    continuable = remote_root / "ads_relax_continuable"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    write_minimal_vasp_input_set(continuable)
    (continuable / "OUTCAR").write_text("running before interruption\n", encoding="utf-8")
    (continuable / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (continuable / "CONTCAR").write_text(
        (continuable / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.write_text(
        f"task_id\tworkdir\nfinished\t{finished}\ncontinuable\t{continuable}\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["backend"] == "remote"
        assert payload["target"] == "yzw-cluster"
        assert payload["source_manifest_path"] == str(manifest)
        assert all(not task["workdir"].startswith("D:\\home\\") for task in payload["tasks"])
        states = {task["name"]: task["state"] for task in payload["tasks"]}
        assert states["ads_static_finished"] == "finished"
        assert states["ads_relax_continuable"] == "continuable"
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["continuable"] == 1
    finally:
        process.kill()


def test_vasp_campaign_dag_uses_remote_snapshot_manifest_output_column(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    relax_done = remote_root / "outputs" / "ads_a_relax"
    static_ready = relax_done / "static"
    write_completed_vasp_task(relax_done, task_family="relax", logical_task_id="ads_a_relax")
    write_minimal_vasp_input_set(static_ready)
    (static_ready / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.write_text(
        "site\toutput\nsite-Cu\toutputs/ads_a_relax\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign_dag",
            {
                "backend": "remote",
                "target": "default",
                "project_root": str(remote_root),
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
                "stage_rules": [
                    {
                        "stage": "static",
                        "path": "static",
                        "task_family": "static",
                        "parent_stage": "relax",
                    }
                ],
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert len(payload["tasks"]) == 1
        stages = {stage["stage"]: stage for stage in payload["tasks"][0]["stages"]}
        assert stages["relax"]["workdir"] == str(relax_done)
        assert stages["relax"]["state"] == "finished"
        assert stages["static"]["workdir"] == str(static_ready)
        assert stages["static"]["state"] == "ready"
        assert payload["summary"]["ready"] == 1
    finally:
        process.kill()


def test_remote_stage_ready_requires_nonempty_matching_potcar_summary(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    workdir = tmp_path / "remote-ready"
    write_minimal_vasp_input_set(workdir)
    (workdir / "INCAR").write_text("ENCUT=400\nEDIFF=1E-5\nNSW=0\n", encoding="utf-8")
    (workdir / "POTCAR").unlink()

    assert not vasp.vasp_stage_inputs_ready(
        workdir,
        "static",
        remote_file_metadata={"POTCAR": {"exists": True, "size": 0}},
    )

    (workdir / "POTCAR.symbols").write_text("VRHFIN =He: s2\n", encoding="utf-8")
    metadata = {"POTCAR": {"exists": True, "size": 64}}
    assert not vasp.vasp_stage_inputs_ready(workdir, "static", remote_file_metadata=metadata)

    (workdir / "POTCAR.symbols").write_text("VRHFIN =H: s1\n", encoding="utf-8")
    assert vasp.vasp_stage_inputs_ready(workdir, "static", remote_file_metadata=metadata)


def test_vasp_campaign_classifier_uses_manifest_output_column_for_workdirs(tmp_path: Path) -> None:
    remote_root = tmp_path / "remote_campaign"
    finished = remote_root / "outputs" / "ads_static_finished"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.parent.mkdir(parents=True, exist_ok=True)
    manifest.write_text(
        "site\toutput\nsite-Cu\toutputs/ads_static_finished\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert [task["name"] for task in payload["tasks"]] == ["ads_static_finished"]
        assert payload["tasks"][0]["source_workdir"] == str(finished)
        assert payload["tasks"][0]["state"] == "finished"
    finally:
        process.kill()


def test_vasp_campaign_classifier_treats_manifest_output_poscar_as_workdir(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    task_a = remote_root / "site-Cu" / "NO3RR" / "a-NO3"
    task_b = remote_root / "site-Cu" / "NO3RR" / "b-HNO3"
    write_completed_vasp_task(task_a, task_family="static", logical_task_id="a-NO3")
    write_completed_vasp_task(task_b, task_family="static", logical_task_id="b-HNO3")
    manifest = remote_root / "modeling_manifest.tsv"
    manifest.write_text(
        "\n".join(
            [
                "site\tfamily\ttask\toutput\tsource\tads_counts\tfinal_counts\tnatoms",
                f"site-Cu\tNO3RR\tNO3RR/a-NO3\t{task_a / 'POSCAR'}\t/source/a/CONTCAR\tN:1,O:3\tCu:1,N:1,O:3\t5",
                f"site-Cu\tNO3RR\tNO3RR/b-HNO3\t{task_b / 'POSCAR'}\t/source/b/CONTCAR\tH:1,N:1,O:3\tCu:1,H:1,N:1,O:3\t6",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "manifest_path": str(manifest),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert [task["source_workdir"] for task in payload["tasks"]] == [str(task_a), str(task_b)]
        assert [task["name"] for task in payload["tasks"]] == ["a-NO3", "b-HNO3"]
        assert payload["summary"]["finished"] == 2
    finally:
        process.kill()


def test_vasp_campaign_remote_fast_summary_classifies_tail_rows() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    finished = vasp.classify_remote_campaign_summary(
        {
            "workdir": "/remote/site-Cu/NO3RR/a-NO3",
            "name": "a-NO3",
            "files": {
                "INCAR": {"exists": True, "size": 10},
                "POSCAR": {"exists": True, "size": 100},
                "POTCAR": {"exists": True, "size": 1000},
                "KPOINTS": {"exists": True, "size": 10},
                "OUTCAR": {"exists": True, "size": 5_000_000},
                "OSZICAR": {"exists": True, "size": 100},
                "CONTCAR": {"exists": True, "size": 100},
                "vasp.err": {"exists": True, "size": 0},
            },
            "outcar_tail": (
                "reached required accuracy - stopping structural energy minimisation\n"
                "General timing and accounting informations for this job:\n"
                "free  energy   TOTEN  =       -12.345 eV\n"
            ),
            "oszicar_tail": " 1 F= -12.345 E0= -12.345 d E =-.1\n",
            "stderr_tail": "",
        },
        {},
    )
    continuable = vasp.classify_remote_campaign_summary(
        {
            "workdir": "/remote/site-Cu/NO3RR/b-HNO3",
            "name": "b-HNO3",
            "files": {
                "OUTCAR": {"exists": True, "size": 5_000_000},
                "OSZICAR": {"exists": True, "size": 100},
                "CONTCAR": {"exists": True, "size": 100},
                "vasp.err": {"exists": True, "size": 0},
            },
            "outcar_tail": "partial output\n",
            "oszicar_tail": " 1 F= -1.0 E0= -1.0 d E =-.1\n",
            "stderr_tail": "",
        },
        {},
    )

    assert finished["state"] == "finished"
    assert finished["metrics"]["energy_toten_ev"] == -12.345
    assert finished["outcar_source"] == "/remote/site-Cu/NO3RR/a-NO3/OUTCAR"
    assert continuable["state"] == "continuable"


def test_vasp_campaign_remote_fast_summary_batches_remote_tasks(monkeypatch) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    batches = []

    def fake_build_remote_campaign_summary_script(batch):
        batches.append(batch)
        return "summary script"

    def fake_run_remote_process(**kwargs):
        _ = kwargs
        batch = batches[-1]
        return {
            "status": "completed",
            "stdout": "\n".join(
                json.dumps(
                    {
                        "workdir": path,
                        "name": path.rsplit("/", 1)[-1],
                        "files": {
                            "OUTCAR": {"exists": True, "size": 100},
                            "OSZICAR": {"exists": True, "size": 100},
                            "CONTCAR": {"exists": True, "size": 100},
                            "vasp.err": {"exists": True, "size": 0},
                        },
                        "outcar_summary": {
                            "completed": False,
                            "reached_required_accuracy": False,
                            "nelm_reached": False,
                            "error_markers": [],
                        },
                        "stderr_summary": {"markers": []},
                        "metrics": {"ionic_steps": 1},
                    }
                )
                for path in batch
            ),
        }

    monkeypatch.setattr(
        'servers.vasp_campaign_snapshot.build_remote_campaign_summary_script', fake_build_remote_campaign_summary_script
    )
    monkeypatch.setattr('servers.vasp_campaign_snapshot.run_remote_process', fake_run_remote_process)
    task_dirs = [f"/remote/campaign/task-{index:02d}" for index in range(30)]

    rows = vasp.fetch_remote_campaign_task_summaries("yzw-cluster", task_dirs, 20, {})

    assert len(rows) == 30
    assert len(batches) > 1
    assert all(len(batch) <= vasp.REMOTE_CAMPAIGN_SUMMARY_BATCH_SIZE for batch in batches)


def test_remote_campaign_discovery_covers_wave_nested_task_dirs(monkeypatch) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    commands: list[str] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, object]:
        commands.append(str(kwargs["remote_command"]))
        return {
            "status": "completed",
            "stdout": "/remote/project/wave1/dft_001\n/remote/project/wave2/dft_002\n",
        }

    monkeypatch.setattr('servers.vasp_campaign_paths.run_remote_process', fake_run_remote_process)

    rows = vasp.discover_remote_vasp_task_dirs({"project_root": "/remote/project"}, "yzw-cluster")

    assert rows == ["/remote/project/wave1/dft_001", "/remote/project/wave2/dft_002"]
    assert "-maxdepth 6" in commands[0]


def test_vasp_campaign_classifier_marks_active_slurm_tasks_running(tmp_path: Path) -> None:
    remote_root = tmp_path / "remote_campaign"
    task = remote_root / "ads_relax_active"
    write_minimal_vasp_input_set(task)
    (task / "OUTCAR").write_text("running before interruption\n", encoding="utf-8")
    (task / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (task / "CONTCAR").write_text((task / "POSCAR").read_text(encoding="utf-8"), encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "task_dirs": [str(task)],
                "remote_fixture_mode": "local_snapshot",
                "fixture_squeue_stdout": (
                    f"40655|compute|ads_relax_active|gengzi|RUNNING|00:10|1|node|{task}\n"
                ),
            },
        )

        assert payload["tasks"][0]["state"] == "running"
        assert payload["tasks"][0]["scheduler_state"] == "RUNNING"
        assert payload["summary"]["running"] == 1
        assert payload["summary"]["continuable"] == 0
    finally:
        process.kill()


def test_vasp_campaign_classifier_does_not_merge_static_job_into_parent_relax(
    tmp_path: Path,
) -> None:
    remote_root = tmp_path / "remote_campaign"
    parent = remote_root / "reaction" / "c"
    static_child = parent / "static"
    write_completed_vasp_task(parent, task_family="relax", logical_task_id="reaction c relax")
    write_minimal_vasp_input_set(static_child)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "backend": "remote",
                "target": "default",
                "task_dirs": [str(parent)],
                "remote_fixture_mode": "local_snapshot",
                "fixture_squeue_stdout": (
                    f"40715|64cores|static|gengzi|PENDING|00:00|1|Resources|{static_child}\n"
                ),
            },
        )

        assert payload["tasks"][0]["state"] == "finished"
        assert "scheduler_state" not in payload["tasks"][0]
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["pending"] == 0
    finally:
        process.kill()


def test_vasp_campaign_scheduler_matching_does_not_match_nested_child_workdir() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    task = {
        "name": "c",
        "workdir": "/home/gengzi/zzh/3-AgCu/site-AgNP/reaction/c",
        "source_workdir": "/home/gengzi/zzh/3-AgCu/site-AgNP/reaction/c",
    }
    jobs = [
        {
            "job_id": "40715",
            "name": "static",
            "state": "PENDING",
            "workdir": "/home/gengzi/zzh/3-AgCu/site-AgNP/reaction/c/static",
        }
    ]

    assert vasp.matching_scheduler_job(task, jobs) is None


def test_vasp_campaign_classifier_marks_static_normal_termination_finished(
    tmp_path: Path,
) -> None:
    static_task = tmp_path / "campaign" / "reaction" / "c" / "static"
    write_completed_vasp_task(
        static_task, task_family="static", logical_task_id="reaction c static"
    )
    (static_task / "OUTCAR").write_text(
        "\n".join(
            [
                "vasp.6.2.1",
                " Iteration      1(   1)",
                " aborting loop because EDIFF is reached",
                "free  energy   TOTEN  =       -2.50000000 eV",
                "General timing and accounting informations for this job:",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "classify_vasp_campaign",
            {
                "project_root": str(tmp_path / "campaign"),
                "task_dirs": [str(static_task)],
            },
        )

        assert payload["tasks"][0]["task_family"] == "static"
        assert payload["tasks"][0]["state"] == "finished"
        assert payload["summary"]["finished"] == 1
        assert payload["summary"]["continuable"] == 0
    finally:
        process.kill()


def test_vasp_validate_input_set_supports_remote_snapshot(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_inputs"
    write_minimal_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_validate_input_set",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["target"] == "yzw-cluster"
        assert payload["source_workdir"] == str(workdir)
        assert not payload["workdir"].startswith("D:\\home\\")
    finally:
        process.kill()


def test_vasp_cost_queue_strategy_supports_remote_snapshot(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_cost"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POSCAR").write_text(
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
    (workdir / "KPOINTS").write_text(
        "Monkhorst\n0\nMonkhorst-Pack\n4 4 2\n0 0 0\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {
                "backend": "ssh",
                "target": "default",
                "workdir": str(workdir),
                "task_family": "hybrid",
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["source_workdir"] == str(workdir)
        assert payload["atom_count"] == 12
        assert payload["kpoint_count"] == 32
        assert payload["missing_inputs"] == []
    finally:
        process.kill()


def test_vasp_potcar_verify_order_supports_remote_snapshot(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_potcar"
    write_minimal_vasp_input_set(workdir)
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "vasp_potcar_verify_order",
            {
                "backend": "remote",
                "target": "default",
                "poscar_path": str(workdir / "POSCAR"),
                "potcar_path": str(workdir / "POTCAR"),
                "remote_fixture_mode": "local_snapshot",
                "require_complete": True,
                "potential_family": "PBE",
                "potential_mapping": {"H": "H"},
            },
        )

        assert payload["status"] == "ok"
        assert payload["backend"] == "remote"
        assert payload["source_poscar_path"] == str(workdir / "POSCAR")
        assert payload["source_potcar_path"] == str(workdir / "POTCAR")
        assert payload["snapshot_potcar_path"].endswith("POTCAR.symbols")
        assert payload["poscar_symbols"] == ["H"]
        assert payload["potcar_sha256"] == "sha256:" + hashlib.sha256(
            (workdir / "POTCAR").read_bytes()
        ).hexdigest()
        assert payload["potcar_byte_size"] == (workdir / "POTCAR").stat().st_size
        assert payload["potcar_dataset_end_count"] == 1
        assert payload["potential_family"] == "PAW_PBE"
        assert payload["potential_mapping"] == [{"element": "H", "potential": "H"}]
        assert not (Path(payload["snapshot_potcar_path"]).parent / "POTCAR").exists()
    finally:
        process.kill()


def test_vasp_remote_snapshot_low_limit_keeps_input_summaries_parseable(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_low_limit"
    write_minimal_vasp_input_set(workdir)
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "Pt H",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    (workdir / "POTCAR").write_text(
        "   VRHFIN =Pt: d9s1\n" + ("x" * 2000) + "\n   VRHFIN =H: s1\n",
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        validated = call_mcp_tool(
            process,
            "vasp_validate_input_set",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
            1,
        )
        cost = call_mcp_tool(
            process,
            "vasp_cost_queue_strategy",
            {
                "backend": "remote",
                "target": "default",
                "workdir": str(workdir),
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
            2,
        )
        potcar = call_mcp_tool(
            process,
            "vasp_potcar_verify_order",
            {
                "backend": "remote",
                "target": "default",
                "poscar_path": str(workdir / "POSCAR"),
                "potcar_path": str(workdir / "POTCAR"),
                "remote_fixture_mode": "local_snapshot",
                "remote_max_file_bytes": 16,
            },
            3,
        )

        assert validated["status"] == "ok"
        assert cost["status"] == "ok"
        assert cost["atom_count"] == 3
        assert potcar["status"] == "ok"
        assert potcar["poscar_symbols"] == ["Pt", "H"]
        assert potcar["potcar_symbols"] == ["Pt", "H"]
    finally:
        process.kill()


def test_prepare_vasp_restart_auto_dry_run_for_contcar_continuation(tmp_path: Path) -> None:
    workdir = tmp_path / "restartable"
    write_minimal_vasp_input_set(workdir)
    (workdir / "OUTCAR").write_text("node interruption\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "prepare_vasp_restart",
            {
                "workdir": str(workdir),
                "mode": "auto",
                "dry_run": True,
                "incar_overrides": {"NSW": "80"},
            },
        )

        assert payload["status"] == "ready"
        assert payload["restart_action"] == "continue_from_contcar"
        assert payload["planned_file_ops"][0]["source"].endswith("CONTCAR")
        assert payload["planned_incar_updates"]["NSW"] == "80"
        assert payload["dry_run"] is True
        assert (workdir / "POSCAR").read_text(encoding="utf-8").startswith("H slab")
    finally:
        process.kill()


def test_prepare_vasp_restart_supports_remote_snapshot_dry_run(tmp_path: Path) -> None:
    workdir = tmp_path / "remote_restartable"
    write_minimal_vasp_input_set(workdir)
    (workdir / "OUTCAR").write_text("node interruption\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    (workdir / "CONTCAR").write_text(
        (workdir / "POSCAR").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "prepare_vasp_restart",
            {
                "backend": "ssh",
                "target": "default",
                "workdir": str(workdir),
                "mode": "auto",
                "dry_run": True,
                "remote_fixture_mode": "local_snapshot",
            },
        )

        assert payload["status"] == "ready"
        assert payload["backend"] == "remote"
        assert payload["target"] == "yzw-cluster"
        assert payload["source_workdir"] == str(workdir)
        assert payload["snapshot_workdir"] != payload["source_workdir"]
        assert payload["restart_action"] == "continue_from_contcar"
        assert payload["planned_file_ops"][0]["source"].endswith("CONTCAR")
    finally:
        process.kill()


def test_prepare_vasp_restart_remote_write_script_is_bounded() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    script = vasp.build_remote_restart_script(
        "/home/example/task",
        [
            {
                "op": "copy",
                "source": "/home/example/task/CONTCAR",
                "destination": "/home/example/task/POSCAR",
            },
            {"op": "remove", "path": "/home/example/task/vasp.err"},
        ],
        {"NSW": "80"},
    )

    assert "cd '/home/example/task'" in script
    assert "cp 'CONTCAR' 'POSCAR'" in script
    assert "rm -f 'vasp.err'" in script
    assert "NSW = 80" in script
    assert "/home/example/task/CONTCAR" not in script


def test_prepare_vasp_restart_local_write_requires_authorization(tmp_path: Path) -> None:
    workdir = tmp_path / "restartable_blocked"
    write_minimal_vasp_input_set(workdir)
    original_poscar = (workdir / "POSCAR").read_text(encoding="utf-8")
    replacement = original_poscar.replace("H slab", "replacement slab")
    (workdir / "CONTCAR").write_text(replacement, encoding="utf-8")
    (workdir / "OUTCAR").write_text("node interruption\n", encoding="utf-8")
    (workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "prepare_vasp_restart",
            {
                "workdir": str(workdir),
                "mode": "auto",
                "write": True,
                "dry_run": False,
            },
        )

        assert payload["status"] == "blocked"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["authorization"]["status"] == "missing"
        assert payload["side_effect_level"] == "P2_local_file_write"
        assert (workdir / "POSCAR").read_text(encoding="utf-8") == original_poscar
    finally:
        process.kill()


def test_prepare_vasp_restart_remote_write_requires_authorization(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    called: list[dict[str, Any]] = []

    def fake_snapshot_remote_vasp_workdir(**kwargs: Any) -> dict[str, Any]:
        local_workdir = Path(kwargs["snapshot_root"])
        write_minimal_vasp_input_set(local_workdir)
        (local_workdir / "OUTCAR").write_text("node interruption\n", encoding="utf-8")
        (local_workdir / "OSZICAR").write_text(" 1 F= -1.0 E0= -1.0 d E =-.1\n", encoding="utf-8")
        (local_workdir / "CONTCAR").write_text(
            (local_workdir / "POSCAR").read_text(encoding="utf-8"),
            encoding="utf-8",
        )
        return {"status": "completed", "local_workdir": local_workdir, "files": []}

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        called.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr(
        "servers.vasp_remote_audit.snapshot_remote_vasp_workdir",
        fake_snapshot_remote_vasp_workdir,
    )
    monkeypatch.setattr('servers.vasp_recovery.run_remote_process', fake_run_remote_process)

    payload = vasp.prepare_vasp_restart(
        {
            "backend": "ssh",
            "target": "default",
            "workdir": "/home/example/task",
            "mode": "auto",
            "write": True,
            "dry_run": False,
        }
    )

    assert payload["status"] == "blocked"
    assert "authorization_ticket_required" in payload["blockers"]
    assert payload["authorization"]["status"] == "missing"
    assert payload["side_effect_level"] == "P4_remote_write"
    assert called == []


def test_generate_potcar_default_local_write_requires_authorization(tmp_path: Path) -> None:
    workdir = tmp_path / "potcar_blocked"
    workdir.mkdir()
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "Pt H",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "1 1",
                "Cartesian",
                "0 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    potcar_root = tmp_path / "potpaw"
    (potcar_root / "Pt").mkdir(parents=True)
    (potcar_root / "H").mkdir(parents=True)
    (potcar_root / "Pt" / "POTCAR").write_text(
        "TITEL = PAW_PBE Pt 01Jan2000\nVRHFIN =Pt: d9s1\nEnd of Dataset\n", encoding="utf-8"
    )
    (potcar_root / "H" / "POTCAR").write_text(
        "TITEL = PAW_PBE H 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n", encoding="utf-8"
    )
    process = start_mcp_server("vasp")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "generate_potcar_default",
            {
                "workdir": str(workdir),
                "backend": "local",
                "potcar_root": str(potcar_root),
                "potential_family": "PBE",
                "write": True,
            },
        )

        assert payload["status"] == "blocked"
        assert "authorization_ticket_required" in payload["blockers"]
        assert payload["authorization"]["status"] == "missing"
        assert payload["side_effect_level"] == "P2_local_file_write"
        assert not (workdir / "POTCAR").exists()
    finally:
        process.kill()


def test_generate_potcar_default_remote_write_requires_authorization(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    called: list[dict[str, Any]] = []

    def fake_run_remote_process(**kwargs: Any) -> dict[str, Any]:
        called.append(kwargs)
        return {"status": "completed"}

    monkeypatch.setattr('servers.vasp_potcar.run_remote_process', fake_run_remote_process)

    payload = vasp.generate_potcar_default(
        {
            "backend": "ssh",
            "target": "default",
            "workdir": "/home/gengzi/yzw/example/task",
            "write": True,
        }
    )

    assert payload["status"] == "blocked"
    assert "authorization_ticket_required" in payload["blockers"]
    assert payload["authorization"]["status"] == "missing"
    assert payload["side_effect_level"] == "P4_remote_write"
    assert called == []


def test_generate_potcar_default_remote_write_runs_authorized_vaspkit(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    monkeypatch.setattr(
        'servers.vasp_submit_authorization.validate_vasp_mutation_authorization',
        lambda *_args, **_kwargs: {"status": "authorized", "ticket_path": "fixture"},
    )
    monkeypatch.setattr(
        'servers.vasp_potcar.run_remote_process',
        lambda **_kwargs: {
            "status": "completed",
            "stdout": "__CHEM_POTCAR_RESULT__|size=1456732|sha256=" + "a" * 64 + "\n",
            "target": "yzw-cluster",
            "tool_id": "generate-potcar-default",
        },
    )

    payload = vasp.generate_potcar_default(
        {
            "backend": "ssh",
            "target": "yzw-cluster",
            "workdir": "/home/gengzi/yzw/example/task",
            "write": True,
            "authorization_ticket_path": "/evidence/ticket.yaml",
        }
    )

    assert payload["status"] == "blocked"
    assert "remote_vaspkit_command_failed" in payload["blockers"]
    assert "remote_potcar_missing" in payload["blockers"]
    assert payload["execution_performed"] is True
    assert payload["can_promote_to_success"] is False


def test_generate_potcar_default_local_profile_writes_ordered_entries(tmp_path: Path) -> None:
    workdir = tmp_path / "potcar_task"
    workdir.mkdir()
    (workdir / "POSCAR").write_text(
        "\n".join(
            [
                "Pt H",
                "1.0",
                "10 0 0",
                "0 10 0",
                "0 0 20",
                "Pt H",
                "2 1",
                "Cartesian",
                "0 0 0",
                "2 0 0",
                "1 1 2.4",
            ]
        ),
        encoding="utf-8",
    )
    potcar_root = tmp_path / "potpaw"
    (potcar_root / "Pt").mkdir(parents=True)
    (potcar_root / "H").mkdir(parents=True)
    (potcar_root / "Pt" / "POTCAR").write_text(
        "TITEL = PAW_PBE Pt 01Jan2000\nVRHFIN =Pt: d9s1\nEnd of Dataset\n", encoding="utf-8"
    )
    (potcar_root / "H" / "POTCAR").write_text(
        "TITEL = PAW_PBE H 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n", encoding="utf-8"
    )
    evidence_root = tmp_path / "evidence"
    ticket_root = evidence_root / "authorization_tickets"
    ticket_root.mkdir(parents=True)
    ticket_path = ticket_root / "potcar-write-authorization.yaml"
    ticket_path.write_text(
        "\n".join(
            [
                "authorization_id: auth.test-potcar-write",
                f"ticket_root: {ticket_root.as_posix()}",
                "ticket_root_policy_id: authorization-ticket-root.v1:"
                + hashlib.sha256(
                    os.path.normcase(str(ticket_root.resolve())).encode("utf-8")
                ).hexdigest()[:16],
                "purpose: fixture-only local POTCAR materialization",
                "operator: assistant",
                "target: any",
                "resource_budget: local fixture write only",
                "walltime_budget: 00:01:00",
                "allowed_commands:",
                "- generate_potcar_default",
                "expected_artifacts:",
                "- POTCAR",
                f"stop_condition: stop if path outside {workdir.as_posix()}",
                "created_at: '2026-07-25T00:00:00Z'",
                "expires_at: '2099-01-01T00:00:00Z'",
                "",
            ]
        ),
        encoding="utf-8",
    )
    process = start_mcp_server(
        "vasp",
        env_overrides={
            "CHEM_COMPUTE_PROJECT_ROOT": str(tmp_path),
            "CHEM_COMPUTE_EVIDENCE_ROOT": str(evidence_root),
            "CHEM_COMPUTE_AUTHORIZATION_TICKET_ROOT": str(ticket_root),
        },
    )
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "generate_potcar_default",
            {
                "workdir": str(workdir),
                "backend": "local",
                "potcar_root": str(potcar_root),
                "potential_family": "PBE",
                "write": True,
                "authorization_ticket_path": str(ticket_path),
            },
        )
        assert payload["status"] == "written"
        assert payload["symbols"] == ["Pt", "H"]
        assert payload["verification"]["status"] == "ok"
        assert (workdir / "POTCAR").read_bytes() == (
            b"TITEL = PAW_PBE Pt 01Jan2000\nVRHFIN =Pt: d9s1\nEnd of Dataset\n"
            b"TITEL = PAW_PBE H 01Jan2000\nVRHFIN =H: s1\nEnd of Dataset\n"
        )
        assert payload["manifest"]["combined"]["byte_size"] == (workdir / "POTCAR").stat().st_size
    finally:
        process.kill()


def test_vasp_remote_snapshot_decoder_creates_destination_dir(tmp_path: Path) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    destination = tmp_path / "remote-parent"
    digest = hashlib.sha256(b"TEST").hexdigest()
    payload = (
        f"__CHEM_FILE_META__|OUTCAR|4|present|{digest}\n"
        "__CHEM_FILE__|OUTCAR|4\nVEVTVA==\n__CHEM_ENDFILE__\n"
    )

    vasp_remote_audit.decode_remote_snapshot_stdout(payload, destination)

    assert (destination / "OUTCAR").read_text(encoding="utf-8") == "TEST"


def test_remote_snapshot_transport_blocks_output_limit_and_reaps_process(
    monkeypatch: Any,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    real_popen = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def local_popen(_command: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        child = real_popen(
            [
                sys.executable,
                "-c",
                "import sys,time; sys.stdout.buffer.write(b'x'*4096); "
                "sys.stdout.flush(); time.sleep(10)",
            ],
            **kwargs,
        )
        children.append(child)
        return child

    monkeypatch.setattr(chem_mcp_shared.subprocess, "Popen", local_popen)
    monkeypatch.setattr(chem_mcp_shared, "_kill_process_tree", lambda _pid: children[-1].kill())

    result = chem_mcp_shared.run_remote_snapshot_process(
        target="default",
        remote_command="ignored",
        timeout_seconds=5,
        tool_id="bounded-snapshot",
        side_effect_level="P3_remote_read",
        stdout_limit_bytes=1024,
        stderr_limit_bytes=1024,
    )

    assert result["status"] == "BLOCK"
    assert result["failure_class"] == "snapshot_output_limit_exceeded"
    assert result["stdout_truncated"] is True
    assert result["execution_location"] == "remote_target"
    assert result["transport"] == "ssh_command"
    assert result["target"] == "yzw-cluster"
    assert result["client_workdir"] == str(ROOT)
    assert result["transport_receipt"]["status"] == "blocked"
    assert result["transport_receipt"]["stdout_truncated"] is True
    assert children[-1].poll() is not None


def test_remote_snapshot_transport_timeout_reaps_process(monkeypatch: Any) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    real_popen = subprocess.Popen
    children: list[subprocess.Popen[bytes]] = []

    def local_popen(_command: list[str], **kwargs: Any) -> subprocess.Popen[bytes]:
        child = real_popen([sys.executable, "-c", "import time; time.sleep(10)"], **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(chem_mcp_shared.subprocess, "Popen", local_popen)
    monkeypatch.setattr(chem_mcp_shared, "_kill_process_tree", lambda _pid: children[-1].kill())

    result = chem_mcp_shared.run_remote_snapshot_process(
        target="default",
        remote_command="ignored",
        timeout_seconds=1,
        tool_id="timeout-snapshot",
        side_effect_level="P3_remote_read",
        stdout_limit_bytes=1024,
        stderr_limit_bytes=1024,
    )

    assert result["status"] == "failed"
    assert result["failure_class"] == "timeout"
    assert result["execution_location"] == "remote_target"
    assert result["transport"] == "ssh_command"
    assert result["target"] == "yzw-cluster"
    assert result["transport_receipt"]["status"] == "failed"
    assert children[-1].poll() is not None


def test_remote_snapshot_decoder_blocks_invalid_meta_and_body_without_writes(
    tmp_path: Path,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared

    data = b"TEST"
    encoded = base64.b64encode(data).decode("ascii")
    digest = hashlib.sha256(data).hexdigest()
    payloads = [
        f"__CHEM_FILE_META__|OUTCAR|4|unknown|{digest}",
        "__CHEM_FILE_META__|OUTCAR|4|present|not-a-sha256",
        "\n".join(
            [
                f"__CHEM_FILE_META__|OUTCAR|5|present|{digest}",
                "__CHEM_FILE__|OUTCAR|5",
                encoded,
                "__CHEM_ENDFILE__",
            ]
        ),
        "\n".join(
            [
                f"__CHEM_FILE_META__|OUTCAR|4|present|{'0' * 64}",
                "__CHEM_FILE__|OUTCAR|4",
                encoded,
                "__CHEM_ENDFILE__",
            ]
        ),
        f"__CHEM_FILE_META__|POTCAR|4|present|{digest}",
        "\n".join(
            [
                "__CHEM_FILE__|OUTCAR|4",
                encoded,
                "__CHEM_ENDFILE__",
            ]
        ),
        "\n".join(
            [
                "__CHEM_FILE_SUMMARY__|POTCAR",
                base64.b64encode(b"VRHFIN =H: s1\n").decode("ascii"),
                "__CHEM_ENDSUMMARY__",
            ]
        ),
        "\n".join(
            [
                f"__CHEM_FILE_META__|POTCAR|4|metadata_only|{digest}",
                "__CHEM_FILE_SUMMARY__|POTCAR",
                base64.b64encode(b"VRHFIN =H: s1\n").decode("ascii"),
            ]
        ),
        f"__CHEM_FILE_META__|OUTCAR|4|present|{digest}",
        "\n".join(
            [
                f"__CHEM_FILE_META__|OUTCAR|4|present|{digest}",
                "__CHEM_FILE__|OUTCAR|4",
                encoded,
                "__CHEM_ENDFILE__",
            ]
        ),
    ]

    for index, payload in enumerate(payloads):
        destination = tmp_path / f"invalid-{index}"
        with pytest.raises(chem_mcp_shared.RemoteSnapshotDecodeError):
            chem_mcp_shared.decode_remote_snapshot_stdout(
                payload,
                destination,
                max_file_bytes=3 if index == len(payloads) - 1 else 1024,
            )
        assert not destination.exists() or not list(destination.iterdir())


def test_remote_snapshot_fetch_returns_block_for_decoder_total_limit(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    monkeypatch.setattr(
        vasp_remote_audit,
        "run_remote_snapshot_process",
        lambda **_kwargs: mocked_remote_snapshot_result(
            "/home/gengzi/yzw/remote/task", stdout="X" * 4096
        ),
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/home/gengzi/yzw/remote/task",
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
        decode_total_limit_bytes=1024,
    )

    assert result["status"] == "BLOCK"
    assert result["failure_class"] == "remote_snapshot_protocol"
    assert result["blockers"] == ["remote_snapshot_total_limit_exceeded"]
    assert not (tmp_path / "snapshot").exists()


def test_vasp_remote_snapshot_fetch_preserves_large_stdout(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    payload = "A" * 30000
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|OUTCAR|30000|present|{digest}",
            "__CHEM_FILE__|OUTCAR|30000",
            base64.b64encode(payload.encode("utf-8")).decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )

    def fake_remote_snapshot_process(**kwargs: Any) -> dict[str, Any]:
        assert kwargs["tool_id"] == "remote-vasp-audit-snapshot"
        return mocked_remote_snapshot_result(
            "/home/gengzi/yzw/remote/task", stdout=stdout, duration_seconds=0.01
        )

    monkeypatch.setattr(
        vasp_remote_audit, "run_remote_snapshot_process", fake_remote_snapshot_process
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/home/gengzi/yzw/remote/task",
        target="yzw-cluster",
        destination=tmp_path / "snapshot",
        max_file_bytes=40000,
    )

    assert result["status"] == "completed"
    assert (tmp_path / "snapshot" / "OUTCAR").read_text(encoding="utf-8") == payload


def test_vasp_campaign_classifier_uses_oversized_outcar_tail_summary(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    remote_root = tmp_path / "remote_campaign"
    finished = remote_root / "ads_static_finished"
    write_completed_vasp_task(finished, task_family="static", logical_task_id="ads static finished")
    (finished / "OUTCAR").write_text("oversized placeholder\n", encoding="utf-8")
    tail_text = (
        " Iteration      1(   1)\n"
        " aborting loop because EDIFF is reached\n"
        "reached required accuracy - stopping structural energy minimisation\n"
        "free  energy   TOTEN  =      -9.000000 eV\n"
        "General timing and accounting informations for this job:\n"
    )

    def fake_fetch_remote_vasp_files(
        *,
        source_workdir: str,
        target: str | None,
        destination: Path,
        max_file_bytes: int,
        remote_root: str | None = None,
    ) -> dict[str, Any]:
        vasp_remote_audit.copy_vasp_snapshot_tree(
            Path(source_workdir),
            destination,
            arguments={},
            read_metadata=lambda _path, _raw=None: {},
            collect_dependencies=lambda _metadata, _arguments: [],
        )
        (destination / "OUTCAR").unlink()
        (destination / "OUTCAR.tail").write_text(tail_text, encoding="utf-8")
        return {
            "status": "completed",
            "file_metadata": {
                "OUTCAR": {
                    "exists": True,
                    "size": 4_000_000,
                    "fetched": False,
                    "reason": "oversized",
                },
                "OUTCAR.tail": {
                    "exists": True,
                    "size": len(tail_text),
                    "fetched": True,
                    "reason": "tail",
                },
            },
        }

    monkeypatch.setattr(vasp_remote_audit, "fetch_remote_vasp_files", fake_fetch_remote_vasp_files)
    from servers import vasp

    payload = vasp.classify_vasp_campaign(
        {
            "backend": "remote",
            "target": "default",
            "task_dirs": [str(finished)],
            "remote_max_file_bytes": 1024,
        }
    )

    assert payload["tasks"][0]["state"] == "finished"
    assert payload["tasks"][0]["metrics"]["energy_toten_ev"] == -9.0
    assert payload["tasks"][0]["outcar_source"].endswith("OUTCAR.tail")
    assert payload["tasks"][0]["files"]["OUTCAR"]["exists"] is True
    assert payload["tasks"][0]["files"]["OUTCAR"]["remote_reason"] == "oversized"


def test_vasp_remote_snapshot_marks_oversized_files_present(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    tail = b"TEST"
    tail_digest = hashlib.sha256(tail).hexdigest()
    stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|OUTCAR|3000000|oversized|{'a' * 64}",
            f"__CHEM_FILE_META__|OUTCAR.tail|4|present|{tail_digest}",
            "__CHEM_FILE__|OUTCAR.tail|4",
            base64.b64encode(tail).decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )

    def fake_remote_snapshot_process(**_kwargs: Any) -> dict[str, Any]:
        return mocked_remote_snapshot_result(
            "/home/gengzi/yzw/remote/task", stdout=stdout, duration_seconds=0.01
        )

    monkeypatch.setattr(
        vasp_remote_audit, "run_remote_snapshot_process", fake_remote_snapshot_process
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/home/gengzi/yzw/remote/task",
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
    )

    assert result["status"] == "completed"
    assert result["file_metadata"]["OUTCAR"]["exists"] is True
    assert result["file_metadata"]["OUTCAR"]["fetched"] is False
    assert result["file_metadata"]["OUTCAR"]["reason"] == "oversized"
    assert result["file_metadata"]["OUTCAR.tail"]["fetched"] is True
    manifest = vasp_remote_audit.snapshot_file_manifest(
        tmp_path / "snapshot", result["file_metadata"]
    )
    outcar = next(row for row in manifest if row["name"] == "OUTCAR")
    assert outcar["exists"] is True
    assert outcar["fetched"] is False
    assert (tmp_path / "snapshot" / "OUTCAR.tail").read_bytes() == tail


def test_vasp_remote_snapshot_manifest_tracks_sub_vasp_submit_script(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    data = b"#!/bin/bash\n"
    digest = hashlib.sha256(data).hexdigest()
    stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|sub.vasp|12|present|{digest}",
            "__CHEM_FILE__|sub.vasp|12",
            base64.b64encode(data).decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )

    def fake_remote_snapshot_process(**_kwargs: Any) -> dict[str, Any]:
        return mocked_remote_snapshot_result(
            "/home/gengzi/yzw/remote/task", stdout=stdout, duration_seconds=0.01
        )

    monkeypatch.setattr(
        vasp_remote_audit, "run_remote_snapshot_process", fake_remote_snapshot_process
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/home/gengzi/yzw/remote/task",
        target="default",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
    )
    manifest = vasp_remote_audit.snapshot_file_manifest(
        tmp_path / "snapshot", result["file_metadata"]
    )
    sub_vasp = next(row for row in manifest if row["name"] == "sub.vasp")

    assert sub_vasp["exists"] is True
    assert sub_vasp["fetched"] is True
    assert (tmp_path / "snapshot" / "sub.vasp").exists()


def test_vasp_remote_snapshot_never_materializes_small_sensitive_files(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    potcar_summary = "VRHFIN =Si: s2p2\nTITEL  = PAW_PBE Si 05Jan2001\n"
    stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|POTCAR|64|metadata_only|{'a' * 64}",
            "__CHEM_FILE_SUMMARY__|POTCAR",
            base64.b64encode(potcar_summary.encode("utf-8")).decode("ascii"),
            "__CHEM_ENDSUMMARY__",
            f"__CHEM_FILE_META__|WAVECAR|16|metadata_only|{'b' * 64}",
            f"__CHEM_FILE_META__|CHGCAR|12|metadata_only|{'c' * 64}",
            f"__CHEM_FILE_META__|AECCAR2|8|metadata_only|{'d' * 64}",
            f"__CHEM_FILE_META__|LOCPOT|4|metadata_only|{'e' * 64}",
        ]
    )

    monkeypatch.setattr(
        vasp_remote_audit,
        "run_remote_snapshot_process",
        lambda **_kwargs: mocked_remote_snapshot_result(
            "/home/gengzi/yzw/vasp/projects/run", stdout=stdout
        ),
    )
    destination = tmp_path / "snapshot"

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/home/gengzi/yzw/vasp/projects/run",
        target="yzw-cluster",
        destination=destination,
        max_file_bytes=100,
    )

    assert result["status"] == "completed"
    metadata = result["file_metadata"]
    assert metadata["POTCAR"]["sha256"] == "a" * 64
    assert metadata["POTCAR"]["summary"] == [
        "VRHFIN =Si: s2p2",
        "TITEL  = PAW_PBE Si 05Jan2001",
    ]
    assert (destination / "POTCAR.symbols").read_text(encoding="utf-8") == potcar_summary
    for name in ["POTCAR", "WAVECAR", "CHGCAR", "AECCAR2", "LOCPOT"]:
        assert metadata[name]["exists"] is True
        assert metadata[name]["fetched"] is False
        assert not (destination / name).exists()
        assert not (destination / f"{name}.tail").exists()


def test_vasp_remote_snapshot_decoder_filters_untrusted_summary_and_file_frames(
    tmp_path: Path,
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from chem_mcp_shared import decode_remote_snapshot_stdout

    safe_summary = "raw POTCAR text\nVRHFIN =Si: s2p2\nTITEL = PAW_PBE Si\nnot metadata\n"
    excessive_summary = base64.b64encode(b"VRHFIN =X: s1\n" * 2_000).decode("ascii")
    safe_stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|POTCAR|64|metadata_only|{'a' * 64}",
            "__CHEM_FILE_SUMMARY__|POTCAR",
            base64.b64encode(safe_summary.encode("utf-8")).decode("ascii"),
            "__CHEM_ENDSUMMARY__",
        ]
    )

    destination = tmp_path / "snapshot"
    metadata = decode_remote_snapshot_stdout(safe_stdout, destination)

    assert metadata["POTCAR"]["summary"] == ["VRHFIN =Si: s2p2", "TITEL = PAW_PBE Si"]
    assert not list(destination.iterdir())

    invalid_summaries = [
        "\n".join(
            [
                "__CHEM_FILE_SUMMARY__|WAVECAR",
                base64.b64encode(b"sensitive wave bytes").decode("ascii"),
                "__CHEM_ENDSUMMARY__",
            ]
        ),
        "\n".join(
            [
                f"__CHEM_FILE_META__|POTCAR|64|metadata_only|{'a' * 64}",
                "__CHEM_FILE_SUMMARY__|potcar",
                "not-valid-base64",
                "__CHEM_ENDSUMMARY__",
            ]
        ),
        "\n".join(
            [
                f"__CHEM_FILE_META__|POTCAR|64|metadata_only|{'a' * 64}",
                "__CHEM_FILE_SUMMARY__|POTCAR",
                "not-valid-base64",
                "__CHEM_ENDSUMMARY__",
            ]
        ),
        "\n".join(
            [
                f"__CHEM_FILE_META__|POTCAR|64|metadata_only|{'a' * 64}",
                "__CHEM_FILE_SUMMARY__|POTCAR",
                excessive_summary,
                "__CHEM_ENDSUMMARY__",
            ]
        ),
    ]
    for index, invalid_summary in enumerate(invalid_summaries):
        invalid_destination = tmp_path / f"invalid-summary-{index}"
        with pytest.raises(ValueError):
            decode_remote_snapshot_stdout(invalid_summary, invalid_destination)
        assert not invalid_destination.exists()

    unsafe_stdout = "\n".join(
        [
            "__CHEM_FILE__|C:\\unsafe\\POTCAR|6",
            base64.b64encode(b"unsafe").decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )
    unsafe_destination = tmp_path / "unsafe-snapshot"
    with pytest.raises(ValueError, match="remote_snapshot_file_frame_invalid"):
        decode_remote_snapshot_stdout(unsafe_stdout, unsafe_destination)
    assert not unsafe_destination.exists()


def test_vasp_remote_snapshot_rejects_traversal_before_transport(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        vasp_remote_audit,
        "run_remote_snapshot_process",
        lambda **kwargs: calls.append(kwargs) or {"status": "completed", "stdout": ""},
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir="/home/gengzi/yzw/vasp/../../etc",
        target="yzw-cluster",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
    )

    assert result["status"] == "BLOCK"
    assert result["failure_class"] == "remote_read_policy"
    assert result["blockers"] == ["remote_path_traversal_forbidden"]
    assert calls == []


def test_snapshot_remote_vasp_workdir_binds_remote_source_to_local_materialization(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    source = "/home/gengzi/yzw/vasp/projects/run"
    data = b"ENCUT = 500\n"
    digest = hashlib.sha256(data).hexdigest()
    stdout = "\n".join(
        [
            f"__CHEM_FILE_META__|INCAR|{len(data)}|present|{digest}",
            f"__CHEM_FILE__|INCAR|{len(data)}",
            base64.b64encode(data).decode("ascii"),
            "__CHEM_ENDFILE__",
        ]
    )
    marker = f"__CHEM_TRANSPORT_PATH_V1__|observed|{source.encode('utf-8').hex()}|\n"
    monkeypatch.setattr(
        vasp_remote_audit,
        "run_remote_snapshot_process",
        lambda **_kwargs: {
            "status": "completed",
            "failure_class": None,
            "stdout": stdout,
            "stderr": marker,
            "client_workdir": str(ROOT),
        },
    )
    snapshot_root = tmp_path / "snapshot"

    result = vasp_remote_audit.snapshot_remote_vasp_workdir(
        source_workdir=source,
        snapshot_root=snapshot_root,
        target="default",
        fixture_mode=None,
        max_file_bytes=1024,
        read_metadata=lambda _path, _raw=None: {},
        collect_dependencies=lambda _metadata, _arguments: [],
        arguments={},
    )

    assert result["status"] == "ok"
    assert result["source_workdir"] == source
    assert result["local_workdir"] == snapshot_root
    assert result["local_campaign_root"] == snapshot_root.parent
    receipt = result["transport_receipt"]
    assert receipt["operation"] == "snapshot"
    assert receipt["execution_location"] == "remote_target"
    assert receipt["transport"] == "ssh_command"
    assert receipt["target"] == "yzw-cluster"
    observation = receipt["observations"][0]
    assert observation["path_domain"] == "remote_posix"
    assert observation["requested_path"] == source
    assert observation["resolved_path"] == source
    assert observation["local_materialization_path"] == str(snapshot_root.resolve())
    assert "D:\\home" not in observation["requested_path"]
    assert (snapshot_root / "INCAR").read_bytes() == data


def test_remote_vasp_audit_forwards_explicit_remote_root(monkeypatch, tmp_path):
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp_remote_audit

    captured = {}

    def fake_snapshot(**kwargs):
        captured.update(kwargs)
        local_workdir = Path(kwargs["snapshot_root"])
        local_workdir.mkdir(parents=True, exist_ok=True)
        return {
            "status": "ok",
            "source_workdir": kwargs["source_workdir"],
            "local_workdir": local_workdir,
            "local_campaign_root": local_workdir.parent,
            "files": [],
            "execution": {"status": "fixture"},
        }

    monkeypatch.setattr(vasp_remote_audit, "snapshot_remote_vasp_workdir", fake_snapshot)
    result = vasp_remote_audit.run_remote_compute_task_audit(
        {
            "backend": "remote",
            "target": "yzw-cluster",
            "workdir": "/home/gengzi/yzw/zzh/task",
            "remote_root": "/home/gengzi/yzw/zzh",
        },
        local_audit=lambda arguments: {"status": "PASS", "remote": {}, "arguments": arguments},
        read_metadata=lambda _path, _metadata=None: {},
        collect_dependencies=lambda _metadata, _arguments: [],
        slugify=lambda value: value.replace("/", "-"),
    )

    assert result["status"] == "PASS"
    assert captured["remote_root"] == "/home/gengzi/yzw/zzh"
    assert captured["source_workdir"] == "/home/gengzi/yzw/zzh/task"


def test_vasp_remote_snapshot_command_has_fixed_readlink_root_guard(
    tmp_path: Path, monkeypatch: Any
) -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    import chem_mcp_shared
    from servers import vasp_remote_audit

    configured_root = "/home/cluster-y/vasp/projects"
    source = configured_root + "/run"
    monkeypatch.setenv("CHEM_REMOTE_PROJECT_ROOTS", json.dumps({"yzw-cluster": configured_root}))
    monkeypatch.setattr(
        chem_mcp_shared,
        "REMOTE_TARGET_ALIASES",
        {"default": "zwyang", "remote-cluster": "zwyang", "zwyang": "zwyang", "yzw-cluster": "yzw-cluster"},
    )
    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(
        vasp_remote_audit,
        "run_remote_snapshot_process",
        lambda **kwargs: calls.append(kwargs) or mocked_remote_snapshot_result(source, stdout=""),
    )

    result = vasp_remote_audit.fetch_remote_vasp_files(
        source_workdir=source,
        target="yzw-cluster",
        destination=tmp_path / "snapshot",
        max_file_bytes=100,
    )

    assert result["status"] == "completed"
    command = calls[0]["remote_command"]
    assert 'readlink -f -- "$1"' in command
    assert 'readlink -f -- "$2"' in command
    assert "remote_path_root_escape" in command
    assert 'tr "[:lower:]" "[:upper:]"' in command
    assert "__CHEM_FILE_META__|$f.tail|$tail_size|present|$tail_sha256" in command
    assert f"'{configured_root}'" in command
    assert f"'{source}'" in command


def test_vasp_submit_tool_describes_unique_locator_ref_service_boundary() -> None:
    sys.path.insert(0, str(ROOT / "tools" / "mcp"))
    from servers import vasp

    tool = next(spec for spec in vasp.tools() if spec.name == "submit_canonical_vasp_task")

    assert "locator/ref-bound" in tool.description
    assert "submission" in tool.description
    assert "not atomic" not in tool.description
    assert "TASK-0163" not in tool.description
