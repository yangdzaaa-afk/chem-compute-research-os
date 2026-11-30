from __future__ import annotations

from pathlib import Path

import pytest
from _mcp_router_cases import router_project_identity as router_project_identity
from _mcp_test_helpers import call_mcp_tool, initialize_mcp, mcp_request, start_mcp_server
from chem_compute_core.recovery_receipts import build_completion_output_receipt


def test_compute_router_exposes_generic_campaign_tools() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        names = {
            tool["name"]
            for tool in mcp_request(
                process,
                {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}},
            )["result"]["tools"]
        }
    finally:
        process.kill()

    assert "chem_compute_campaign_validate_ledger" in names
    assert "chem_compute_campaign_evaluate_resource_policy" in names
    assert "chem_compute_campaign_idempotency_check" in names
    assert "chem_compute_campaign_discover_artifacts" in names
    assert "chem_compute_campaign_plan_followups" in names
    assert "chem_compute_campaign_record_recovery_lineage" in names
    assert "chem_compute_campaign_plan_dag" in names
    assert "chem_compute_campaign_evaluate_triggers" in names
    assert "chem_compute_campaign_evidence_matrix" in names
    assert "chem_compute_campaign_hash_manifest" in names
    assert "chem_compute_campaign_plan_candidate_structures" in names
    assert "chem_compute_text_input_hygiene" in names
    assert "chem_compute_side_effect_policy" in names


def test_compute_campaign_validate_ledger_finds_ready_and_blocked_tasks() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "generic-campaign",
                    "tasks": [
                        {
                            "task_id": "parent",
                            "engine": "gaussian",
                            "workdir": "/remote/parent",
                            "job_id": "41001",
                            "run_id": "run-parent",
                            "attempt_id": "attempt-parent",
                            "state": "COMPLETED",
                            "gate": {"status": "PASS"},
                            "evidence": [{"kind": "log", "path": "/remote/parent/a.log"}],
                            "completion_receipt": build_completion_output_receipt(
                                task_id="parent",
                                run_id="run-parent",
                                attempt_id="attempt-parent",
                                output_refs=["/remote/parent/a.log"],
                            ).model_dump(mode="json"),
                        },
                        {
                            "task_id": "child",
                            "engine": "vasp",
                            "deps": ["parent"],
                            "workdir": "/remote/child",
                            "state": "STAGED",
                            "gate": {"status": "PENDING"},
                        },
                        {
                            "task_id": "blocked",
                            "engine": "gaussian",
                            "deps": ["missing"],
                            "workdir": "/remote/blocked",
                            "state": "STAGED",
                        },
                    ],
                }
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["ready_task_ids"] == ["child"]
    assert payload["blocked_tasks"][0]["task_id"] == "blocked"
    assert payload["blocked_tasks"][0]["missing_deps"] == ["missing"]
    assert payload["schema"]["required_task_fields"] == [
        "task_id",
        "engine",
        "workdir",
        "state",
    ]


def test_compute_campaign_validate_ledger_reports_unknown_task_state() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "unknown-state-campaign",
                    "tasks": [
                        {
                            "task_id": "typo-task",
                            "engine": "vasp",
                            "workdir": "/remote/typo-task",
                            "state": "RREAY",
                        }
                    ],
                }
            },
            1,
        )
    finally:
        process.kill()

    assert payload["ready_task_ids"] == []
    assert payload["blocked_tasks"] == [
        {
            "task_id": "typo-task",
            "state": "RREAY",
            "blockers": ["task_state_unrecognized"],
        }
    ]


def test_compute_campaign_resource_policy_evaluator_explains_rejections() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_evaluate_resource_policy",
            {
                "nodes": [
                    {
                        "node": "cn2",
                        "state": "idle",
                        "node_class": 52,
                        "eligible_partitions": ["52cores2"],
                        "eligible_for_full_node_submit": True,
                    },
                    {
                        "node": "cn5",
                        "state": "alloc",
                        "node_class": 64,
                        "eligible_partitions": ["64cores"],
                        "eligible_for_full_node_submit": False,
                    },
                    {
                        "node": "cn10",
                        "state": "idle",
                        "node_class": 104,
                        "eligible_partitions": ["104cores"],
                        "eligible_for_full_node_submit": True,
                    },
                ],
                "active_jobs": [
                    {
                        "job_id": "40655",
                        "name": "parent_dual_relax",
                        "state": "RUNNING",
                        "reason": "cn10",
                    }
                ],
                "policy": {
                    "allowed_node_classes": [52, 104],
                    "only_idle_nodes": True,
                    "avoid_nodes_with_running_jobs": True,
                    "avoid_job_name_regex": "vasp|relax",
                },
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert [node["node"] for node in payload["eligible_nodes"]] == ["cn2"]
    rejected = {node["node"]: node["reasons"] for node in payload["rejected_nodes"]}
    assert "node_has_avoided_running_job" in rejected["cn10"]
    assert "node_class_not_allowed" in rejected["cn5"]


def test_compute_campaign_idempotency_check_detects_existing_active_job() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_idempotency_check",
            {
                "task": {
                    "task_id": "task-a",
                    "workdir": "/remote/task-a",
                    "input_hash": "abc123",
                    "job_name": "task-a",
                },
                "active_jobs": [
                    {
                        "job_id": "41002",
                        "name": "task-a",
                        "state": "RUNNING",
                        "workdir": "/remote/task-a",
                        "input_hash": "abc123",
                    }
                ],
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "existing_active_job"
    assert payload["can_submit"] is False
    assert payload["existing_job"]["job_id"] == "41002"


def test_compute_campaign_artifact_followup_recovery_and_evidence_tools(
    tmp_path: Path,
) -> None:
    workdir = tmp_path / "task"
    workdir.mkdir()
    log = workdir / "task.log"
    chk = workdir / "task.chk"
    log.write_text(
        "Step number 1\n Error termination via Lnk1e in l9999.exe\n"
        "Normal termination of Gaussian 16\n",
        encoding="utf-8",
    )
    chk.write_bytes(b"chk")
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        artifacts = call_mcp_tool(
            process,
            "chem_compute_campaign_discover_artifacts",
            {"workdir": str(workdir), "engine": "gaussian"},
            1,
        )
        followups = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_followups",
            {
                "task": {
                    "task_id": "ts1",
                    "task_family": "ts",
                    "engine": "gaussian",
                    "gate": {"status": "PASS"},
                }
            },
            2,
        )
        lineage = call_mcp_tool(
            process,
            "chem_compute_campaign_record_recovery_lineage",
            {
                "parent_task": {"task_id": "irc1", "route": "# irc"},
                "recovery_task": {"task_id": "irc1_recovery", "route": "# irc"},
                "failure_class": "irc_stepsize",
                "changed_parameters": {"StepSize": 5},
            },
            3,
        )
        evidence = call_mcp_tool(
            process,
            "chem_compute_campaign_evidence_matrix",
            {
                "tasks": [
                    {
                        "task_id": "ts1",
                        "claim": "TS validated",
                        "gate": {"status": "PASS_WITH_CAVEAT", "warnings": ["irc_required"]},
                        "evidence": [{"kind": "log", "path": str(log)}],
                    }
                ]
            },
            4,
        )
        hashes = call_mcp_tool(
            process,
            "chem_compute_campaign_hash_manifest",
            {"paths": [str(log), str(chk)], "source_root": str(workdir)},
            5,
        )
    finally:
        process.kill()

    assert artifacts["status"] == "ok"
    assert artifacts["artifacts"]["log"]["path"].endswith("task.log")
    assert artifacts["artifacts"]["chk"]["confidence"] == "high"
    assert followups["gate_status"] == "PASS_WITH_CAVEAT"
    assert {item["type"] for item in followups["required_followups"]} == {"irc", "endpoint"}
    assert lineage["status"] == "ok"
    assert lineage["scientific_system_changed"] is False
    assert evidence["rows"][0]["gate_status"] == "PASS_WITH_CAVEAT"
    assert hashes["files"][0]["sha256"]
    assert hashes["files"][0]["relative_path"] == "task.log"


def test_compute_campaign_dag_triggers_and_side_effect_policy() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        dag = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    {
                        "task_id": "scan",
                        "run_id": "run-scan",
                        "attempt_id": "attempt-scan",
                        "state": "COMPLETED",
                        "gate": {"status": "PASS"},
                        "completion_receipt": build_completion_output_receipt(
                            task_id="scan",
                            run_id="run-scan",
                            attempt_id="attempt-scan",
                            output_refs=["scan.out"],
                        ).model_dump(mode="json"),
                    },
                    {"task_id": "ts", "deps": ["scan"], "state": "STAGED"},
                    {"task_id": "irc", "deps": ["ts"], "state": "STAGED"},
                ]
            },
            1,
        )
        triggers = call_mcp_tool(
            process,
            "chem_compute_campaign_evaluate_triggers",
            {
                "metrics": {"barrier_ev": 0.82, "model_conflict": True},
                "triggers": [
                    {"name": "high_barrier", "metric": "barrier_ev", "op": ">=", "threshold": 0.8},
                    {
                        "name": "model_conflict",
                        "metric": "model_conflict",
                        "op": "==",
                        "value": True,
                    },
                ],
            },
            2,
        )
        policy = call_mcp_tool(process, "chem_compute_side_effect_policy", {}, 3)
    finally:
        process.kill()

    assert dag["ready_task_ids"] == ["ts"]
    assert dag["blocked_task_ids"] == ["irc"]
    assert {trigger["name"] for trigger in triggers["triggered"]} == {
        "high_barrier",
        "model_conflict",
    }
    assert policy["levels"]["P0_readonly"]["writes"] is False
    assert policy["levels"]["P5_remote_scheduler_write"]["requires_authorization"] is True


@pytest.mark.parametrize(
    ("state", "extra", "expected_blocker"),
    [
        ("FAILED", {}, "dependency_parent_failed"),
        ("CANCELLED", {}, "dependency_parent_cancelled"),
        ("UNKNOWN", {}, "dependency_parent_unknown"),
        ("COMPLETED", {}, "dependency_completion_receipt_missing"),
        (
            "COMPLETED",
            {"monitor_snapshot": {"freshness_status": "stale"}},
            "dependency_snapshot_stale",
        ),
        (
            "COMPLETED",
            {"receipt_task_id": "other-parent"},
            "dependency_completion_task_mismatch",
        ),
        (
            "COMPLETED",
            {"receipt_run_id": "other-run"},
            "dependency_completion_run_mismatch",
        ),
        (
            "COMPLETED",
            {"receipt_attempt_id": "other-attempt"},
            "dependency_completion_attempt_mismatch",
        ),
        (
            "COMPLETED",
            {"completion_receipt": {"receipt_id": "malformed"}},
            "dependency_completion_receipt_invalid",
        ),
    ],
)
def test_compute_campaign_dependency_gate_blocks_without_fresh_completion_receipt(
    state: str,
    extra: dict[str, object],
    expected_blocker: str,
) -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        parent = {
            "task_id": "parent",
            "engine": "gaussian",
            "workdir": "/remote/parent",
            "run_id": "run-parent",
            "attempt_id": "attempt-parent",
            "state": state,
        }
        if (
            state == "COMPLETED"
            and expected_blocker != "dependency_completion_receipt_missing"
            and "completion_receipt" not in extra
        ):
            parent["completion_receipt"] = build_completion_output_receipt(
                task_id=str(extra.get("receipt_task_id") or "parent"),
                run_id=str(extra.get("receipt_run_id") or "run-parent"),
                attempt_id=str(extra.get("receipt_attempt_id") or "attempt-parent"),
                output_refs=["/remote/parent/out.log"],
            ).model_dump(mode="json")
        parent.update(extra)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_validate_ledger",
            {
                "ledger": {
                    "campaign_id": "dependency-gate-campaign",
                    "tasks": [
                        parent,
                        {
                            "task_id": "child",
                            "engine": "vasp",
                            "workdir": "/remote/child",
                            "state": "STAGED",
                            "deps": ["parent"],
                        },
                    ],
                }
            },
            1,
        )
        dag_payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    parent,
                    {"task_id": "child", "state": "STAGED", "deps": ["parent"]},
                ]
            },
            2,
        )
    finally:
        process.kill()

    assert payload["ready_task_ids"] == []
    blocked = next(item for item in payload["blocked_tasks"] if item["task_id"] == "child")
    assert expected_blocker in blocked["dependency_blockers"]["parent"]
    assert "child" in dag_payload["blocked_task_ids"]
    assert expected_blocker in dag_payload["dependency_blockers"]["child"]["parent"]


def test_compute_campaign_dependency_gate_accepts_matching_completion_receipt() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        receipt = build_completion_output_receipt(
            task_id="parent",
            run_id="run-parent",
            attempt_id="attempt-parent",
            output_refs=["/remote/parent/out.log"],
        ).model_dump(mode="json")
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_dag",
            {
                "tasks": [
                    {
                        "task_id": "parent",
                        "state": "COMPLETED",
                        "run_id": "run-parent",
                        "attempt_id": "attempt-parent",
                        "completion_receipt": receipt,
                    },
                    {"task_id": "child", "state": "STAGED", "deps": ["parent"]},
                ]
            },
            1,
        )
    finally:
        process.kill()

    assert payload["ready_task_ids"] == ["child"]
    assert payload["dependency_blockers"] == {}


def test_compute_campaign_plan_candidate_structures_builds_engine_neutral_manifest() -> None:
    process = start_mcp_server("compute")
    try:
        initialize_mcp(process)
        payload = call_mcp_tool(
            process,
            "chem_compute_campaign_plan_candidate_structures",
            {
                "campaign_id": "generic-candidates",
                "remote_root": "/remote/campaign",
                "seeds": [
                    {
                        "seed_id": "slab-a",
                        "engine": "vasp",
                        "task_family": "adsorption",
                        "parent_task_id": "clean-slab",
                        "structure_source": "clean_slab.vasp",
                        "adsorbates": ["CO", "benzaldehyde"],
                        "sites": ["top", "bridge"],
                        "selection_rationale": "cover symmetry-distinct sites",
                    },
                    {
                        "seed_id": "frag-a",
                        "engine": "gaussian",
                        "task_family": "fragment",
                        "fragments": ["radical_pair", "closed_shell_product"],
                    },
                    {
                        "seed_id": "scan-a",
                        "engine": "gaussian",
                        "task_family": "scan",
                        "scan_coordinate": "B",
                        "atoms": [1, 18],
                        "scan_values": [5.8, 5.7],
                    },
                ],
            },
            1,
        )
    finally:
        process.kill()

    assert payload["status"] == "ok"
    assert payload["campaign_id"] == "generic-candidates"
    assert payload["candidate_count"] == 8
    assert payload["candidate_manifest"][0]["task_id"] == "slab-a__CO__top"
    assert payload["candidate_manifest"][0]["engine"] == "vasp"
    assert payload["candidate_manifest"][0]["workdir"] == "/remote/campaign/slab-a__CO__top"
    assert payload["candidate_manifest"][0]["selection_rationale"] == [
        "cover symmetry-distinct sites"
    ]
    scan_candidates = [
        item for item in payload["candidate_manifest"] if item["task_family"] == "scan"
    ]
    assert scan_candidates[0]["scan"]["coordinate"] == "B"
    assert scan_candidates[0]["scan"]["value"] == 5.8
    assert payload["can_promote_to_success"] is False
