"""Prepare and submit existing manifest tasks with their original readiness contracts."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path

from chem_compute_core.text_hygiene import write_text_lf
from chem_compute_gaussian.daily_inputs import (
    render_gaussian_batch_sbatch as render_gaussian_batch_sbatch,
)
from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    optional_string,
    quote_linux,
    run_process,
    run_remote_process,
)

from servers.gaussian_progress_tools import gaussian_index_workfiles
from servers.gaussian_remote_authorization import remote_validate_compute_authorization
from servers.gaussian_toolkit_runtime import _gaussian_remote_path_blocker, toolkit


def remote_submit_gaussian_batch_from_manifest(arguments: JsonDict) -> JsonDict:
    manifest_path = Path(str(arguments["manifest_path"])).resolve()
    if not manifest_path.exists():
        return toolkit.boundary_payload(
            {"blockers": ["missing_manifest"], "manifest_path": str(manifest_path)},
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    import json as _json

    manifest = _json.loads(manifest_path.read_text(encoding="utf-8")) or {}
    tasks = list(manifest.get("tasks") or [])
    max_submissions = int(arguments.get("max_submissions") or len(tasks) or 0)
    dry_run = bool(arguments.get("dry_run", True))
    target = optional_string(arguments.get("target"))
    scratch_root = optional_string(arguments.get("scratch_root")) or "/tmp"
    selected_tasks = tasks[:max_submissions]
    molecule_readiness = build_gaussian_molecule_readiness_gate(arguments)
    auth = remote_validate_compute_authorization(
        {
            "target": target,
            "authorization_ticket_path": arguments.get("authorization_ticket_path"),
            "intended_actions": ["sinfo", "squeue", "mkdir", "scp", "sbatch"],
            "remote_paths": [
                str(task.get("remote_dir")) for task in selected_tasks if task.get("remote_dir")
            ],
            "intended_nodes": [
                str(task.get("node")) for task in selected_tasks if task.get("node")
            ],
        }
    )
    eligible_nodes = (
        discover_eligible_gaussian_nodes(arguments) if arguments.get("only_idle_nodes") else None
    )
    avoided_nodes = (
        discover_avoided_gaussian_nodes(arguments)
        if arguments.get("avoid_nodes_with_running_jobs")
        else set()
    )
    submissions: list[JsonDict] = []
    blockers: list[str] = []
    for task in selected_tasks:
        task_name = str(task.get("name") or task.get("id") or "task")
        review = optional_string(task.get("pre_submit_review"))
        local_dir = Path(str(task.get("local_dir") or "")).resolve()
        inputs = sorted(local_dir.glob("*.gjf")) if local_dir.exists() else []
        node = optional_string(task.get("node"))
        cpus = positive_int(
            task.get("cpus"), default=positive_int(task.get("nprocshared"), default=1)
        )
        mem = optional_string(task.get("mem")) or optional_string(task.get("memory")) or "0"
        partition = optional_string(task.get("partition"))
        remote_dir = optional_string(task.get("remote_dir"))
        task_blockers = []
        remote_path_blocker = _gaussian_remote_path_blocker(remote_dir)
        if remote_path_blocker:
            task_blockers.append(remote_path_blocker)
        if molecule_readiness["status"] != "PASS":
            task_blockers.extend(
                molecule_readiness.get("blockers") or ["molecule_readiness_refs_missing"]
            )
        if review and not Path(review).exists():
            task_blockers.append("missing_review")
        if not local_dir.exists():
            task_blockers.append("missing_local_dir")
        if not inputs:
            task_blockers.append("missing_gaussian_input")
        if not remote_dir:
            task_blockers.append("missing_remote_dir")
        if eligible_nodes is not None and node not in eligible_nodes:
            task_blockers.append("node_not_idle_full_node")
        if node in avoided_nodes:
            task_blockers.append("node_has_avoided_running_job")
        script_text = render_gaussian_batch_sbatch(
            task_name=task_name,
            input_file=inputs[0].name if inputs else "input.gjf",
            partition=partition,
            node=node,
            cpus=cpus,
            mem=mem,
            scratch_root=scratch_root,
        )
        job_id = None
        submit_execution = None
        status_value = "BLOCK" if task_blockers else "planned" if dry_run else "ready_to_submit"
        if not dry_run and not task_blockers and auth.get("authorized"):
            submit_execution = stage_and_submit_gaussian_manifest_task(
                target=target,
                task=task,
                local_dir=local_dir,
                input_file=inputs[0],
                script_text=script_text,
                timeout_seconds=int(arguments.get("timeout_seconds") or 300),
            )
            job_id = submit_execution.get("job_id")
            status_value = "submitted" if job_id else "BLOCK"
            if not job_id:
                task_blockers.append("sbatch_failed")
        submissions.append(
            {
                "task_id": task.get("id"),
                "name": task_name,
                "remote_dir": task.get("remote_dir"),
                "node": node,
                "partition": partition,
                "cpus": cpus,
                "mem": mem,
                "input_file": str(inputs[0]) if inputs else None,
                "slurm_script": script_text,
                "resource_contract": {
                    "cpus_per_task": cpus,
                    "nprocshared": cpus,
                    "mem": mem,
                    "partition": partition,
                    "exclusive": True,
                    "scratch_root": scratch_root,
                    "full_node": bool(cpus and node),
                },
                "status": status_value,
                "job_id": job_id,
                "submit_execution": submit_execution,
                "blockers": task_blockers,
                "molecule_readiness": molecule_readiness,
            }
        )
        blockers.extend(task_blockers)
    blockers.extend(auth.get("blockers", []))
    status = "ok" if not blockers and auth.get("authorized") else "BLOCK"
    return toolkit.boundary_payload(
        {
            "target": target,
            "manifest_path": str(manifest_path),
            "dry_run": dry_run,
            "authorization": auth,
            "molecule_readiness": molecule_readiness,
            "eligible_nodes": sorted(eligible_nodes) if eligible_nodes is not None else None,
            "avoided_nodes": sorted(avoided_nodes),
            "submissions": submissions,
            "blockers": sorted(set(blockers)),
        },
        status=status,
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly" if dry_run else "P4_remote_file_write",
        evidence_ceiling="developer_tool_gaussian_submit_readiness_only",
    )


def build_gaussian_molecule_readiness_gate(arguments: JsonDict) -> JsonDict:
    canonical_molecule_ref = optional_string(arguments.get("canonical_molecule_ref"))
    charge_spin_readiness_ref = optional_string(arguments.get("charge_spin_readiness_ref"))
    manual_contract = (
        validate_manual_molecule_source_contract(arguments.get("manual_molecule_source_contract"))
        if not canonical_molecule_ref
        else {"status": "BLOCK", "blockers": [], "contract": None}
    )
    missing = []
    if not canonical_molecule_ref and manual_contract["status"] != "PASS":
        missing.append("canonical_molecule_ref")
    if not charge_spin_readiness_ref:
        missing.append("charge_spin_readiness_ref")
    charge_spin_status = (
        optional_string(arguments.get("charge_spin_readiness_status")) or ""
    ).upper()
    blockers = []
    if not canonical_molecule_ref and manual_contract["status"] != "PASS":
        blockers.append("molecule_source_contract_missing")
    if charge_spin_readiness_ref is None:
        blockers.append("molecule_readiness_refs_missing")
    blockers.extend(manual_contract.get("blockers", []))
    if charge_spin_status not in {"PASS", "OK"}:
        blockers.append("charge_spin_readiness_not_passed")
    source_mode = "canonical_molecule" if canonical_molecule_ref else "manual_reproduction"
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "source_mode": source_mode if not blockers else None,
        "canonical_molecule_ref": canonical_molecule_ref,
        "manual_molecule_source_contract": (
            manual_contract["contract"] if manual_contract["status"] == "PASS" else None
        ),
        "charge_spin_readiness_ref": charge_spin_readiness_ref,
        "charge_spin_readiness_status": charge_spin_status or None,
        "missing_refs": missing,
        "blockers": sorted(set(blockers)),
        "evidence_ceiling": "developer_tool_gaussian_molecule_readiness_only",
        "qualification_boundary": (
            "Gaussian submit readiness requires either a canonical molecule ref or an "
            "explicit manual molecule source contract, plus charge/spin readiness; this "
            "MCP tool does not resolve refs, approve final science, or release claim evidence"
        ),
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def validate_manual_molecule_source_contract(value: object) -> JsonDict:
    if not isinstance(value, dict):
        return {"status": "BLOCK", "blockers": [], "contract": None}
    required_fields = [
        "source_ref",
        "operator",
        "reason",
        "qualification_ceiling",
    ]
    contract = {field: optional_string(value.get(field)) for field in required_fields}
    missing = [field for field, item in contract.items() if not item]
    blockers = [f"manual_molecule_source_{field}_missing" for field in missing]
    if value.get("forbid_claim_evidence") is not True:
        blockers.append("manual_molecule_source_claim_evidence_not_forbidden")
    normalized = {
        **contract,
        "forbid_claim_evidence": bool(value.get("forbid_claim_evidence")),
        "publication_ready": False,
        "can_promote_to_claim_evidence": False,
    }
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "contract": normalized if not blockers else None,
    }


def gaussian_submit_ready_task(arguments: JsonDict) -> JsonDict:
    batch_arguments = dict(arguments)
    batch_arguments["dry_run"] = bool(arguments.get("dry_run", True))
    batch_arguments["max_submissions"] = 1
    batch = remote_submit_gaussian_batch_from_manifest(batch_arguments)
    submissions = list(batch.get("submissions") or [])
    task_blockers = list(batch.get("blockers") or [])
    if not submissions:
        task_blockers.append("no_manifest_tasks")
    result = dict(batch)
    result["submission"] = submissions[0] if submissions else None
    result["blockers"] = sorted(set(task_blockers))
    if not submissions and result.get("status") == "ok":
        result["status"] = "BLOCK"
    return result


def gaussian_prepare_and_submit_missing_tasks(arguments: JsonDict) -> JsonDict:
    if arguments.get("manifest_path"):
        batch_arguments = dict(arguments)
        batch_arguments["dry_run"] = bool(arguments.get("dry_run", True))
        return remote_submit_gaussian_batch_from_manifest(batch_arguments)
    if arguments.get("work_root"):
        indexed = gaussian_index_workfiles(arguments)
        result = dict(indexed)
        result["dry_run"] = True
        result["submissions"] = []
        result["blockers"] = sorted(
            {
                blocker
                for task in result.get("tasks") or []
                for blocker in list(task.get("blockers") or [])
            }
        )
        return result
    return toolkit.boundary_payload(
        {"blockers": ["manifest_path_or_work_root_required"]},
        status="BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def remote_rehome_own_pending_gaussian_job(arguments: JsonDict) -> JsonDict:
    job_id = str(arguments["job_id"])
    target_node = str(arguments["target_node"])
    target_partition = str(arguments["target_partition"])
    dry_run = bool(arguments.get("dry_run", True))
    from servers import remote_cluster

    if arguments.get("fixture_job_detail_stdout") is not None:
        jobs = remote_cluster.parse_scontrol_jobs(
            str(arguments.get("fixture_job_detail_stdout") or "")
        )
    else:
        detail = remote_cluster.remote_job_detail(
            {
                "target": arguments.get("target"),
                "job_ids": [job_id],
                "timeout_seconds": arguments.get("timeout_seconds", 60),
            }
        )
        jobs = list(detail.get("jobs") or [])
    job = next(
        (item for item in jobs if str(item.get("job_id") or item.get("JobId")) == job_id), {}
    )
    state = str(job.get("state") or job.get("JobState") or "").upper()
    blockers: list[str] = []
    if state and state != "PENDING":
        blockers.append("job_not_pending")
    if not job:
        blockers.append("job_detail_missing")
    authorization = (
        remote_validate_compute_authorization(
            {
                "target": arguments.get("target"),
                "authorization_ticket": arguments.get("authorization_ticket"),
                "authorization_ticket_path": arguments.get("authorization_ticket_path"),
                "intended_actions": ["scontrol show job", "scancel", "sbatch"],
                "intended_nodes": [target_node],
            }
        )
        if not dry_run
        else toolkit.boundary_payload(
            {
                "authorized": False,
                "blockers": [],
                "allowed_commands": [],
                "allowed_nodes": [],
                "allowed_actions": [],
            },
            status="not_required",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    )
    if not dry_run and not authorization.get("authorized"):
        blockers.extend(authorization.get("blockers") or ["authorization_ticket_required"])
    plan = {
        "old_job_id": job_id,
        "target_node": target_node,
        "target_partition": target_partition,
        "supersedes_job_ids": [job_id],
        "scheduler_actions": [
            {"action": "verify_owner_and_pending", "job_id": job_id},
            {"action": "scancel", "job_id": job_id},
            {
                "action": "resubmit",
                "partition": target_partition,
                "nodelist": target_node,
                "same_workdir": job.get("workdir") or job.get("WorkDir"),
            },
        ],
        "dry_run": dry_run,
    }
    return toolkit.boundary_payload(
        {
            "job": job,
            "plan": plan,
            "authorization": authorization,
            "blockers": blockers,
            "status_detail": "planned" if not blockers else "blocked",
        },
        status="planned" if not blockers else "BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly" if dry_run else "P5_remote_scheduler_write",
    )


def positive_int(value: object, *, default: int = 0) -> int:
    try:
        match = re.match(r"(\d+)", str(value).strip())
        return int(match.group(1)) if match else default
    except (TypeError, ValueError):
        return default


def discover_eligible_gaussian_nodes(arguments: JsonDict) -> set[str]:
    from servers import remote_cluster

    payload = remote_cluster.remote_node_status(
        {
            "target": arguments.get("target"),
            "dedupe": True,
            "full_node_only": True,
            "timeout_seconds": arguments.get("timeout_seconds", 60),
            "fixture_stdout": arguments.get("fixture_node_stdout"),
        }
    )
    return {str(node.get("node")) for node in payload.get("nodes", []) if node.get("node")}


def discover_avoided_gaussian_nodes(arguments: JsonDict) -> set[str]:
    from servers import remote_cluster

    queue = remote_cluster.remote_slurm_queue(
        {
            "target": arguments.get("target"),
            "user": arguments.get("user"),
            "states": ["RUNNING"],
            "timeout_seconds": arguments.get("timeout_seconds", 60),
            "fixture_stdout": arguments.get("fixture_queue_stdout"),
        }
    )
    pattern_text = optional_string(arguments.get("avoid_job_name_regex"))
    pattern = re.compile(pattern_text) if pattern_text else None
    avoided: set[str] = set()
    for job in queue.get("jobs", []):
        name = str(job.get("name") or "")
        if pattern is not None and not pattern.search(name):
            continue
        reason = str(job.get("reason") or "")
        for node in re.findall(r"[A-Za-z]+[0-9]+|master", reason):
            avoided.add(node)
    return avoided


def stage_and_submit_gaussian_manifest_task(
    *,
    target: str | None,
    task: JsonDict,
    local_dir: Path,
    input_file: Path,
    script_text: str,
    timeout_seconds: int,
) -> JsonDict:
    remote_dir = optional_string(task.get("remote_dir"))
    path_blocker = _gaussian_remote_path_blocker(remote_dir)
    if path_blocker:
        return {"status": "failed", "failure_class": path_blocker, "job_id": None}
    remote_root = optional_string(os.environ.get("CHEM_REMOTE_PROJECT_ROOT")) or REMOTE_PROJECT_ROOT
    with tempfile.TemporaryDirectory(prefix="chem_compute_gaussian_submit_") as temp_dir:
        script_path = Path(temp_dir) / "chem_compute_gaussian_submit.sbatch"
        write_text_lf(script_path, script_text)
        guard_script = "\n".join(
            [
                "set -euo pipefail",
                f"root=$(readlink -f -- {quote_linux(remote_root)})",
                f"path=$(readlink -m -- {quote_linux(remote_dir)})",
                '[ "$path" = "$root" ] || case "$path" in "$root"/*) ;; *) echo REMOTE_PATH_OUTSIDE_ROOT >&2; exit 64;; esac',
                'mkdir -p -- "$path"',
                'resolved=$(readlink -f -- "$path")',
                '[ "$resolved" = "$root" ] || case "$resolved" in "$root"/*) ;; *) echo REMOTE_PATH_RESOLUTION_OUTSIDE_ROOT >&2; exit 64;; esac',
            ]
        )
        mkdir_result = run_remote_process(
            target=target,
            remote_command="bash -lc " + quote_linux(guard_script),
            timeout_seconds=timeout_seconds,
            tool_id="mkdir",
            side_effect_level="P4_remote_file_write",
        )
        if mkdir_result.get("status") != "completed":
            return {**mkdir_result, "job_id": None}
        scp_result = run_process(
            command=[
                "scp",
                str(input_file),
                str(script_path),
                f"{target}:{remote_dir.rstrip('/')}/",
            ],
            timeout_seconds=timeout_seconds,
            workdir=temp_dir,
            tool_id="scp",
            env_id=f"remote:{target}",
            side_effect_level="P4_remote_file_write",
            qualification_boundary="authorized Gaussian manifest staging only",
        )
        if scp_result.get("status") != "completed":
            return {**scp_result, "job_id": None}
        submit_result = run_remote_process(
            target=target,
            remote_command=(
                f"sbatch --parsable --chdir={quote_linux(remote_dir)} "
                "chem_compute_gaussian_submit.sbatch"
            ),
            timeout_seconds=timeout_seconds,
            tool_id="sbatch",
            side_effect_level="P5_remote_scheduler_write",
        )
        stdout = str(submit_result.get("stdout") or "").strip()
        match = re.search(r"(\d+)", stdout)
        submit_result["job_id"] = match.group(1) if match else None
        return submit_result
