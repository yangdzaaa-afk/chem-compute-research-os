"""Gaussian submission over existing execution ports."""
from __future__ import annotations

import json
import re
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from chem_compute_core.recovery_receipts import RecoveryActionDecision, RecoveryProposalReceipt
from chem_compute_core.text_hygiene import write_text_lf
from chem_mcp_shared import JsonDict
from mcp_execution_ports import resolve_remote_shell_path, run_remote_process
from mcp_gaussian_contracts import (
    compact_gaussian_submit_payload,
    gaussian_log_name,
    gaussian_remote_boundary,
    normalize_gaussian_task_family,
    normalize_remote_submit_backend,
    parse_scheduler_submit_job_id,
    validate_gaussian_authorization,
)
from mcp_gaussian_input_preflight import (
    build_gaussian_submit_preflight,
    gaussian_link0_resource_check,
    gaussian_module_preflight_check,
)
from mcp_gaussian_observation import gaussian_post_submit_verification
from mcp_gaussian_recovery import (
    build_gaussian_submit_provenance,
    gaussian_recovery_action_admission,
    gaussian_recovery_attempt_receipt,
    gaussian_recovery_ledger_preflight,
    write_gaussian_recovery_lineage,
    write_remote_gaussian_provenance_job_id,
)
from mcp_gaussian_resources import (
    gaussian_active_workdir_conflict,
    select_gaussian_submit_node,
    validate_gaussian_resource_contract,
)
from mcp_gaussian_scripts import (
    build_gaussian_sbatch_command,
    build_gaussian_submit_runtime,
    gaussian_scheduler_script,
    render_gaussian_slurm_script,
)
from mcp_operation_values import normalize_remote_target as normalize_remote_target
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import path_basename as path_basename
from mcp_operation_values import quote_linux as quote_linux
from mcp_process import run_process
from servers.authorization import record_project_execution


def remote_submit_gaussian_slurm(arguments: JsonDict) -> JsonDict:
    return remote_submit_gaussian_job(arguments, scheduler="slurm")


def remote_submit_gaussian_pbs(arguments: JsonDict) -> JsonDict:
    return remote_submit_gaussian_job(arguments, scheduler="pbs")


def remote_submit_gaussian_job(arguments: JsonDict, *, scheduler: str) -> JsonDict:
    ticket = validate_gaussian_authorization(arguments, action=f"submit_{scheduler}")
    if ticket.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "blockers": ["authorization_ticket_required"],
                "authorization": ticket,
                "scheduler": scheduler,
                "side_effect_level": "P5_remote_scheduler_write",
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    backend = str(arguments.get("backend") or "remote").lower()
    workdir = str(arguments["workdir"])
    input_file = str(arguments["input_file"])
    job_name = str(arguments.get("job_name") or Path(input_file).stem)
    module = str(arguments.get("module") or "Gaussian/16.A03")
    executable = str(arguments.get("executable") or "g16")
    scratch_root = str(arguments.get("scratch_root") or "$HOME/gaussian_scratch")
    script_path = str(
        arguments.get("script_path")
        or ("gaussian.sbatch" if scheduler == "slurm" else "gaussian.pbs")
    )
    resource_contract = validate_gaussian_resource_contract(arguments.get("resources"))
    if resource_contract["status"] != "PASS":
        return gaussian_remote_boundary(
            {
                "blockers": ["resource_contract_failed", *resource_contract.get("blockers", [])],
                "resource_contract": resource_contract,
                "authorization": ticket,
                "scheduler": scheduler,
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    runtime = build_gaussian_submit_runtime(
        arguments,
        {"candidates": [{"cpus": dict(arguments.get("resources") or {}).get("cpus_per_task", 1)}]},
        family=normalize_gaussian_task_family(str(arguments.get("task_family") or "sp")),
    )
    normalized_resources = dict(resource_contract.get("resources") or {})
    partition = str(
        normalized_resources.get("partition") or arguments.get("partition") or "compute"
    )
    node = str(
        arguments.get("node")
        or arguments.get("nodelist")
        or normalized_resources.get("nodelist")
        or ""
    )
    dry_run = bool(arguments.get("dry_run") or arguments.get("render_only"))
    if backend == "local":
        work = Path(workdir).resolve()
        if not (work / input_file).exists():
            return gaussian_remote_boundary(
                {"blockers": ["missing_input"], "input_file": str(work / input_file)},
                status="BLOCK",
                side_effect_level="P5_remote_scheduler_write",
            )
        script_text = gaussian_scheduler_script(
            scheduler=scheduler,
            job_name=job_name,
            module=module,
            input_file=input_file,
            runtime=runtime,
            partition=partition,
            node=node,
            executable=executable,
            scratch_root=scratch_root,
        )
        command_preview = (
            build_gaussian_sbatch_command(
                workdir=str(work),
                script_path=str(work / script_path),
                node=node,
                partition=partition,
                runtime=runtime,
                job_name=job_name,
            )
            if scheduler == "slurm"
            else f"qsub {work / script_path}"
        )
        if dry_run:
            return gaussian_remote_boundary(
                {
                    "scheduler": scheduler,
                    "backend": backend,
                    "workdir": str(work),
                    "script_path": str(work / script_path),
                    "resource_contract": resource_contract,
                    "runtime": runtime,
                    "submission": {
                        "command_preview": command_preview,
                        "script_path": str(work / script_path),
                        "script_text": script_text,
                    },
                    "authorization": ticket,
                    "dry_run": True,
                },
                status="dry_run",
                scheduler_completed=False,
                side_effect_level="P0_readonly",
            )
        script = work / script_path
        write_text_lf(script, script_text)
        result = run_process(
            command=[
                "powershell",
                "-NoProfile",
                "-Command",
                "Write-Output 'Submitted batch job LOCAL-GAUSSIAN-SMOKE'",
            ],
            workdir=str(work),
            timeout_seconds=int(arguments.get("timeout_seconds") or 60),
            expected_outputs=[str(script)],
            tool_id=f"local-gaussian-{scheduler}-submit",
            env_id="local",
            side_effect_level="P5_remote_scheduler_write",
            qualification_boundary="authorized local Gaussian scheduler fixture submission",
        )
        return gaussian_remote_boundary(
            {
                "scheduler": scheduler,
                "backend": backend,
                "workdir": str(work),
                "script_path": str(script),
                "resource_contract": resource_contract,
                "runtime": runtime,
                "execution": result,
                "authorization": ticket,
            },
            status="submitted" if result.get("status") == "completed" else "BLOCK",
            scheduler_completed=False,
            side_effect_level="P5_remote_scheduler_write",
        )
    resolve_result = resolve_remote_shell_path(
        optional_string(arguments.get("target")),
        workdir,
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
    )
    if resolve_result.get("status") != "completed" or not resolve_result.get("path"):
        return gaussian_remote_boundary(
            {
                "blockers": ["remote_workdir_resolution_failed"],
                "workdir": workdir,
                "resolve_result": resolve_result,
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    resolved_workdir = str(resolve_result["path"])
    remote_script = f"{resolved_workdir.rstrip('/')}/{script_path}"
    submit_command = "sbatch" if scheduler == "slurm" else "qsub"
    body = gaussian_scheduler_script(
        scheduler=scheduler,
        job_name=job_name,
        module=module,
        input_file=input_file,
        runtime=runtime,
        partition=partition,
        node=node,
        executable=executable,
        scratch_root=scratch_root,
    )
    submit_line = (
        build_gaussian_sbatch_command(
            workdir=resolved_workdir,
            script_path=remote_script,
            node=node,
            partition=partition,
            runtime=runtime,
            job_name=job_name,
        )
        if scheduler == "slurm" and node
        else f"{submit_command} {quote_linux(remote_script)}"
    )
    if dry_run:
        return gaussian_remote_boundary(
            {
                "scheduler": scheduler,
                "backend": backend,
                "workdir": resolved_workdir,
                "requested_workdir": workdir,
                "script_path": remote_script,
                "resource_contract": resource_contract,
                "runtime": runtime,
                "submission": {
                    "command_preview": submit_line,
                    "script_path": remote_script,
                    "script_text": body,
                },
                "authorization": ticket,
                "dry_run": True,
            },
            status="dry_run",
            scheduler_completed=False,
            side_effect_level="P0_readonly",
        )
    command = "\n".join(
        [
            "set -e",
            f"cd {quote_linux(resolved_workdir)}",
            f"cat > {quote_linux(remote_script)} <<'EOF'",
            body,
            "EOF",
            submit_line,
        ]
    )
    result = run_remote_process(
        target=optional_string(arguments.get("target")),
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[],
        tool_id=f"remote-gaussian-{scheduler}-submit",
        side_effect_level="P5_remote_scheduler_write",
    )
    job_id_match = re.search(r"(?:Submitted batch job|^|\s)(\d+)", str(result.get("stdout") or ""))
    return gaussian_remote_boundary(
        {
            "scheduler": scheduler,
            "backend": backend,
            "workdir": resolved_workdir,
            "requested_workdir": workdir,
            "script_path": remote_script,
            "job_id": job_id_match.group(1) if job_id_match else None,
            "resource_contract": resource_contract,
            "runtime": runtime,
            "submission": {"command_preview": submit_line, "script_path": remote_script},
            "execution": result,
            "authorization": ticket,
        },
        status="submitted" if result.get("status") == "completed" else "BLOCK",
        scheduler_completed=False,
        side_effect_level="P5_remote_scheduler_write",
    )


@dataclass(frozen=True)
class _GaussianSubmitAdmission:
    backend: str
    target: str
    raw_workdir: str
    logical_task_id: str
    family: str
    script_name: str
    provenance_name: str
    authorization: JsonDict
    recovery_proposal: RecoveryProposalReceipt | None
    recovery_action: RecoveryActionDecision | None
    lineage_preflight: JsonDict


@dataclass(frozen=True)
class _GaussianSubmitChecks:
    preflight: JsonDict
    node_strategy: JsonDict
    resource_contract: JsonDict
    active_conflict: JsonDict
    runtime: JsonDict
    link0_check: JsonDict
    module: str
    executable: str
    module_preflight: JsonDict


@dataclass(frozen=True)
class _GaussianSubmitPackage:
    input_file: str
    script_text: str
    provenance: JsonDict


def remote_submit_canonical_gaussian_task(arguments: JsonDict) -> JsonDict:
    admission = _admit_canonical_gaussian_submit(arguments)
    if isinstance(admission, dict):
        return admission
    checks = _check_canonical_gaussian_submit(arguments, admission)
    if isinstance(checks, dict):
        return checks
    package = _render_canonical_gaussian_submit(arguments, admission, checks)
    if arguments.get("dry_run") or arguments.get("render_only"):
        return _preview_canonical_gaussian_submit(arguments, admission, checks, package)
    if admission.backend == "local":
        return _submit_local_canonical_gaussian(arguments, admission, checks, package)
    return _submit_remote_canonical_gaussian(arguments, admission, checks, package)


def _admit_canonical_gaussian_submit(arguments: JsonDict):
    raw_backend = arguments.get("backend", "remote")
    backend = normalize_remote_submit_backend(raw_backend)
    if backend is None:
        return gaussian_remote_boundary(
            {
                "failure_class": "backend_invalid",
                "backend": raw_backend if isinstance(raw_backend, str) else None,
                "blockers": ["backend_must_be_local_remote_or_supported_alias"],
                "remote_preflight_performed": False,
                "remote_mutation_performed": False,
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    raw_workdir = str(arguments["workdir"])
    logical_task_id = optional_string(arguments.get("logical_task_id")) or path_basename(
        raw_workdir
    )
    family = normalize_gaussian_task_family(optional_string(arguments.get("task_family")) or "sp")
    script_name = optional_string(arguments.get("script_name")) or "chem_compute_gaussian_submit.sbatch"
    provenance_name = optional_string(arguments.get("provenance_name")) or "chem_compute_gaussian_provenance.json"
    authorization = validate_gaussian_authorization(arguments, action="submit_canonical_slurm")
    if backend != "local" and authorization.get("status") != "authorized":
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "logical_task_id": logical_task_id,
                "task_family": family,
                "preflight": {
                    "status": "BLOCK",
                    "backend": backend,
                    "target": target,
                    "workdir": raw_workdir,
                    "reason": "authorization_required_before_remote_preflight",
                    "blockers": ["authorization_ticket_required"],
                },
                "node_strategy": {
                    "status": "blocked",
                    "reason": "authorization_required_before_node_selection",
                    "blockers": ["authorization_ticket_required"],
                },
                "authorization": authorization,
                "resource_contract": validate_gaussian_resource_contract(
                    arguments.get("resources")
                ),
                "active_conflict": {
                    "status": "SKIP",
                    "reason": "authorization_required_before_remote_queue_inspection",
                    "blockers": [],
                },
                "link0_check": {
                    "status": "SKIP",
                    "reason": "authorization_required_before_input_inspection",
                    "blockers": [],
                },
                "module_preflight": {
                    "status": "SKIP",
                    "reason": "authorization_required_before_remote_module_probe",
                    "blockers": [],
                },
                "job_id": None,
                "remote_mutation_performed": False,
                "blockers": ["authorization_ticket_required"],
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    recovery_proposal, recovery_action, recovery_blockers = gaussian_recovery_action_admission(
        arguments,
        authorization=authorization,
        workdir=raw_workdir,
    )
    if recovery_blockers:
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "logical_task_id": logical_task_id,
                "authorization": authorization,
                "recovery_action": (
                    recovery_action.model_dump(mode="json") if recovery_action else None
                ),
                "recovery_proposal_id": (
                    recovery_proposal.proposal_id if recovery_proposal else None
                ),
                "remote_preflight_performed": False,
                "remote_mutation_performed": False,
                "blockers": list(recovery_blockers),
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    lineage_preflight = gaussian_recovery_ledger_preflight(
        arguments, backend=backend, target=target, authorization=authorization
    )
    if lineage_preflight.get("status") == "BLOCK":
        return gaussian_remote_boundary(
            {
                "backend": backend,
                "target": target,
                "workdir": raw_workdir,
                "job_id": None,
                "remote_mutation_performed": False,
                "recovery_lineage": lineage_preflight,
                "blockers": ["recovery_ledger_preflight_failed"],
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    return _GaussianSubmitAdmission(
        backend=backend,
        target=target,
        raw_workdir=raw_workdir,
        logical_task_id=logical_task_id,
        family=family,
        script_name=script_name,
        provenance_name=provenance_name,
        authorization=authorization,
        recovery_proposal=recovery_proposal,
        recovery_action=recovery_action,
        lineage_preflight=lineage_preflight,
    )


def _check_canonical_gaussian_submit(arguments, admission):
    try:
        preflight = build_gaussian_submit_preflight(
            arguments,
            backend=admission.backend,
            target=admission.target,
            workdir=admission.raw_workdir,
            logical_task_id=admission.logical_task_id,
            family=admission.family,
            require_input_sha256=admission.recovery_action is not None,
        )
    except Exception as exc:
        preflight = {
            "status": "BLOCK",
            "backend": admission.backend,
            "target": admission.target,
            "workdir": admission.raw_workdir,
            "blockers": ["preflight_exception"],
            "failure_class": type(exc).__name__,
            "error": str(exc),
        }
    try:
        node_strategy = select_gaussian_submit_node(
            arguments, backend=admission.backend, target=admission.target, family=admission.family
        )
    except Exception as exc:
        node_strategy = {
            "status": "blocked",
            "blockers": ["node_selection_exception"],
            "failure_class": type(exc).__name__,
            "error": str(exc),
        }
    blockers: list[str] = []
    if preflight["status"] != "PASS":
        blockers.append("preflight_failed")
    if node_strategy["status"] != "ok":
        blockers.append("node_selection_failed")
    if admission.authorization.get("status") != "authorized":
        blockers.append("authorization_ticket_required")
    resource_contract = validate_gaussian_resource_contract(arguments.get("resources"))
    if resource_contract["status"] != "PASS":
        blockers.append("resource_contract_failed")
    active_conflict = gaussian_active_workdir_conflict(
        arguments,
        backend=admission.backend,
        target=admission.target,
        resolved_workdir=str(preflight.get("resolved_workdir") or admission.raw_workdir),
    )
    if active_conflict["status"] != "PASS":
        blockers.append("active_workdir_conflict")
    runtime = (
        build_gaussian_submit_runtime(arguments, node_strategy, family=admission.family)
        if node_strategy.get("status") == "ok"
        else {}
    )
    link0_check = (
        gaussian_link0_resource_check(
            arguments,
            backend=admission.backend,
            target=admission.target,
            workdir=str(preflight.get("resolved_workdir") or admission.raw_workdir),
            input_file=optional_string(preflight.get("input_file")),
            runtime=runtime,
        )
        if preflight.get("status") == "PASS" and runtime
        else {
            "status": "SKIP",
            "reason": "preflight_or_runtime_unavailable",
            "blockers": [],
        }
    )
    if link0_check["status"] != "PASS":
        blockers.append("link0_resource_mismatch")
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    module_preflight = gaussian_module_preflight_check(
        arguments,
        backend=admission.backend,
        target=admission.target,
        module=module,
        executable=executable,
    )
    if module_preflight["status"] == "BLOCK":
        blockers.append("module_preflight_failed")
    if blockers:
        return gaussian_remote_boundary(
            {
                "backend": admission.backend,
                "target": admission.target,
                "workdir": admission.raw_workdir,
                "logical_task_id": admission.logical_task_id,
                "task_family": admission.family,
                "preflight": preflight,
                "node_strategy": node_strategy,
                "authorization": admission.authorization,
                "resource_contract": resource_contract,
                "active_conflict": active_conflict,
                "link0_check": link0_check,
                "module_preflight": module_preflight,
                "job_id": None,
                "blockers": blockers,
            },
            status="BLOCK",
            side_effect_level="P5_remote_scheduler_write",
        )
    return _GaussianSubmitChecks(
        preflight=preflight,
        node_strategy=node_strategy,
        resource_contract=resource_contract,
        active_conflict=active_conflict,
        runtime=runtime,
        link0_check=link0_check,
        module=module,
        executable=executable,
        module_preflight=module_preflight,
    )


def _render_canonical_gaussian_submit(arguments, admission, checks):
    input_file = str(checks.preflight["input_file"])
    log_file = gaussian_log_name(input_file)
    script_text = render_gaussian_slurm_script(
        workdir=checks.preflight["resolved_workdir"],
        input_file=input_file,
        log_file=log_file,
        job_name=admission.logical_task_id,
        partition=str(checks.node_strategy["partition"]),
        node=str(checks.node_strategy["node"]),
        runtime=checks.runtime,
        module=checks.module,
        executable=checks.executable,
        scratch_root=optional_string(arguments.get("scratch_root")) or "$HOME/gaussian_scratch",
        checkpoint_output_dir=None,
    )
    submitted_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    provenance = build_gaussian_submit_provenance(
        arguments,
        logical_task_id=admission.logical_task_id,
        family=admission.family,
        input_file=input_file,
        runtime=checks.runtime,
        node=str(checks.node_strategy["node"]),
        partition=str(checks.node_strategy["partition"]),
        submitted_at=submitted_at,
        job_id=None,
    )
    return _GaussianSubmitPackage(input_file, script_text, provenance)


def _preview_canonical_gaussian_submit(arguments, admission, checks, package):
    preview_workdir = (
        str(Path(admission.raw_workdir).resolve())
        if admission.backend == "local"
        else str(checks.preflight["resolved_workdir"])
    )
    preview_script_path = (
        str(Path(preview_workdir) / admission.script_name)
        if admission.backend == "local"
        else f"{preview_workdir.rstrip('/')}/{admission.script_name}"
    )
    preview_provenance_path = (
        str(Path(preview_workdir) / admission.provenance_name)
        if admission.backend == "local"
        else f"{preview_workdir.rstrip('/')}/{admission.provenance_name}"
    )
    response_payload = compact_gaussian_submit_payload(
        arguments,
        {
            "backend": admission.backend,
            "target": admission.target,
            "workdir": preview_workdir,
            "requested_workdir": admission.raw_workdir,
            "logical_task_id": admission.logical_task_id,
            "task_family": admission.family,
            "input_file": package.input_file,
            "job_id": None,
            "node": checks.node_strategy["node"],
            "partition": checks.node_strategy["partition"],
            "runtime": checks.runtime,
            "preflight": checks.preflight,
            "node_strategy": checks.node_strategy,
            "authorization": admission.authorization,
            "resource_contract": checks.resource_contract,
            "active_conflict": checks.active_conflict,
            "link0_check": checks.link0_check,
            "module_preflight": checks.module_preflight,
            "submission": {
                "script_path": preview_script_path,
                "command_preview": build_gaussian_sbatch_command(
                    workdir=preview_workdir,
                    script_path=preview_script_path,
                    node=str(checks.node_strategy["node"]),
                    partition=str(checks.node_strategy["partition"]),
                    runtime=checks.runtime,
                    job_name=admission.logical_task_id,
                ),
                "script_text": package.script_text,
            },
            "provenance": package.provenance,
            "provenance_path": preview_provenance_path,
            "recovery_action": (
                admission.recovery_action.model_dump(mode="json") if admission.recovery_action else None
            ),
            "recovery_proposal_id": (
                admission.recovery_proposal.proposal_id if admission.recovery_proposal else None
            ),
            "remote_mutation_performed": False,
            "blockers": [],
        },
    )
    return gaussian_remote_boundary(
        response_payload,
        status="dry_run",
        scheduler_completed=False,
        side_effect_level="P0_readonly",
    )


def _submit_local_canonical_gaussian(arguments, admission, checks, package):
    workdir = Path(admission.raw_workdir).resolve()
    script_path = workdir / admission.script_name
    provenance_path = workdir / admission.provenance_name
    script_path.parent.mkdir(parents=True, exist_ok=True)
    provenance_path.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(script_path, package.script_text)
    stdout = str(
        arguments.get("fixture_sbatch_stdout") or "Submitted batch job LOCAL-G16-SMOKE"
    )
    job_id = parse_scheduler_submit_job_id(stdout) or "LOCAL-G16-SMOKE"
    package.provenance["job_id"] = job_id
    write_text_lf(provenance_path, json.dumps(package.provenance, indent=2))
    lineage_execution = write_gaussian_recovery_lineage(
        arguments,
        backend=admission.backend,
        target=admission.target,
        replacement_job_id=job_id,
        provenance=package.provenance,
        ledger_preflight=admission.lineage_preflight,
    )
    recovery_attempt = None
    if admission.recovery_proposal and admission.recovery_action:
        recovery_attempt = gaussian_recovery_attempt_receipt(
            proposal=admission.recovery_proposal,
            decision=admission.recovery_action,
            logical_task_id=admission.logical_task_id,
            input_sha256=str(checks.preflight["input_sha256"]),
            input_hash_source=str(checks.preflight["input_hash_source"]),
            argv=build_gaussian_sbatch_command(
                workdir=str(workdir),
                script_path=str(script_path),
                node=str(checks.node_strategy["node"]),
                partition=str(checks.node_strategy["partition"]),
                runtime=checks.runtime,
                job_name=admission.logical_task_id,
            ),
            paths={
                "workdir": str(workdir),
                "input": str(workdir / package.input_file),
                "script": str(script_path),
                "provenance": str(provenance_path),
            },
            scheduler_job_id=job_id,
            stdout=stdout,
            stderr="",
            exit_code=0,
        )
    post_submit = (
        gaussian_post_submit_verification(
            arguments,
            target=admission.target,
            job_id=job_id,
            workdir=str(workdir),
            script_path=str(script_path),
            node=str(checks.node_strategy["node"]),
            partition=str(checks.node_strategy["partition"]),
            runtime=checks.runtime,
        )
        if arguments.get("fixture_scontrol_stdout") is not None
        else {"status": "SKIP", "reason": "local_fixture_without_scontrol", "blockers": []}
    )
    submit_blockers = []
    if post_submit.get("status") not in {"PASS", "SKIP"}:
        submit_blockers = ["post_submit_verification_failed", *post_submit.get("blockers", [])]
    if lineage_execution.get("status") not in {"ok", "SKIP"}:
        submit_blockers.append("recovery_lineage_write_failed")
    status = "REVIEW" if submit_blockers else "submitted"
    response_payload = compact_gaussian_submit_payload(
        arguments,
        {
            "backend": admission.backend,
            "target": admission.target,
            "workdir": str(workdir),
            "logical_task_id": admission.logical_task_id,
            "task_family": admission.family,
            "input_file": package.input_file,
            "job_id": job_id,
            "node": checks.node_strategy["node"],
            "partition": checks.node_strategy["partition"],
            "runtime": checks.runtime,
            "preflight": checks.preflight,
            "node_strategy": checks.node_strategy,
            "authorization": admission.authorization,
            "resource_contract": checks.resource_contract,
            "active_conflict": checks.active_conflict,
            "link0_check": checks.link0_check,
            "module_preflight": checks.module_preflight,
            "submission": {
                "script_path": str(script_path),
                "command_preview": build_gaussian_sbatch_command(
                    workdir=str(workdir),
                    script_path=str(script_path),
                    node=str(checks.node_strategy["node"]),
                    partition=str(checks.node_strategy["partition"]),
                    runtime=checks.runtime,
                    job_name=admission.logical_task_id,
                ),
                "execution": {
                    "status": "completed",
                    "stdout": stdout,
                    "stderr": "",
                    "tool_id": "local-gaussian-canonical-submit-fixture",
                    "side_effect_level": "P5_remote_scheduler_write",
                },
            },
            "provenance": package.provenance,
            "provenance_path": str(provenance_path),
            "recovery_lineage": lineage_execution,
            "recovery_action": (
                admission.recovery_action.model_dump(mode="json") if admission.recovery_action else None
            ),
            "recovery_attempt_receipt": (
                recovery_attempt.model_dump(mode="json") if recovery_attempt else None
            ),
            "post_submit_verification": post_submit,
            "blockers": submit_blockers,
        },
    )
    return gaussian_remote_boundary(
        response_payload,
        status=status,
        scheduler_completed=False,
        side_effect_level="P5_remote_scheduler_write",
    )
def _submit_remote_canonical_gaussian(arguments, admission, checks, package):
    remote_script_path = f"{checks.preflight['resolved_workdir'].rstrip('/')}/{admission.script_name}"
    remote_provenance_path = f"{checks.preflight['resolved_workdir'].rstrip('/')}/{admission.provenance_name}"
    project_execution_record: JsonDict | None = None
    if arguments.get("project_lease_path") and arguments.get("project_operation"):
        project_execution_record = {
            "project_lease_path": arguments["project_lease_path"],
            "lease_id": arguments.get("lease_id"),
            "project_root": arguments.get("project_root"),
            "run_id": str(arguments.get("run_id") or f"gaussian.submit.{uuid.uuid4().hex}"),
            "operation": str(arguments["project_operation"]),
            "action": "submit_canonical_gaussian_task",
            "engine": "gaussian",
            "target": admission.target,
            "task_path": str(checks.preflight["resolved_workdir"]),
            "remote_paths": [str(checks.preflight["resolved_workdir"])],
            "resources": dict(arguments.get("resources") or {}),
        }
        started = record_project_execution(
            {**project_execution_record, "event": "started", "status": "started"}
        )
        if started.get("status") != "ok":
            return gaussian_remote_boundary(
                {
                    "authorization": started,
                    "blockers": started.get("blockers") or ["execution_record_not_saved"],
                    "remote_mutation_performed": False,
                },
                status="BLOCK",
                side_effect_level="P5_remote_scheduler_write",
            )
    submit_command = build_gaussian_sbatch_command(
        workdir=str(checks.preflight["resolved_workdir"]),
        script_path=remote_script_path,
        node=str(checks.node_strategy["node"]),
        partition=str(checks.node_strategy["partition"]),
        runtime=checks.runtime,
        job_name=admission.logical_task_id,
    )
    command = "\n".join(
        [
            "set -euo pipefail",
            f"cd {quote_linux(str(checks.preflight['resolved_workdir']))}",
            f"cat > {quote_linux(remote_script_path)} <<'SBATCH'",
            package.script_text,
            "SBATCH",
            f"cat > {quote_linux(remote_provenance_path)} <<'JSON'",
            json.dumps(package.provenance, indent=2),
            "JSON",
            submit_command,
        ]
    )
    if arguments.get("fixture_sbatch_stdout") is not None:
        result = {
            "status": "completed",
            "stdout": str(arguments.get("fixture_sbatch_stdout") or ""),
            "stderr": "",
            "tool_id": "remote-gaussian-canonical-submit-fixture",
            "side_effect_level": "P5_remote_scheduler_write",
            "command_preview": "bash -lc " + quote_linux(command),
        }
    else:
        result = run_remote_process(
            target=admission.target,
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="remote-gaussian-canonical-submit",
            side_effect_level="P5_remote_scheduler_write",
        )
    job_id = parse_scheduler_submit_job_id(str(result.get("stdout") or ""))
    return _complete_remote_canonical_gaussian(
        arguments, admission, checks, package, remote_script_path=remote_script_path,
        remote_provenance_path=remote_provenance_path, submit_command=submit_command,
        project_execution_record=project_execution_record, result=result, job_id=job_id,
    )


def _complete_remote_canonical_gaussian(arguments, admission, checks, package, *, remote_script_path,
    remote_provenance_path, submit_command, project_execution_record, result, job_id):
    if job_id:
        if arguments.get("fixture_sbatch_stdout") is not None:
            update_result = {
                "status": "completed",
                "tool_id": "remote-gaussian-provenance-update-fixture",
            }
        else:
            update_result = write_remote_gaussian_provenance_job_id(
                target=admission.target,
                provenance_path=remote_provenance_path,
                job_id=job_id,
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            )
        post_submit = gaussian_post_submit_verification(
            arguments,
            target=admission.target,
            job_id=job_id,
            workdir=str(checks.preflight["resolved_workdir"]),
            script_path=remote_script_path,
            node=str(checks.node_strategy["node"]),
            partition=str(checks.node_strategy["partition"]),
            runtime=checks.runtime,
        )
    else:
        update_result = {"status": "skipped", "reason": "job_id_missing"}
        post_submit = {"status": "SKIP", "reason": "job_id_missing", "blockers": []}
    lineage_execution = (
        write_gaussian_recovery_lineage(
            arguments,
            backend=admission.backend,
            target=admission.target,
            replacement_job_id=job_id,
            provenance=package.provenance | {"job_id": job_id},
            ledger_preflight=admission.lineage_preflight,
        )
        if job_id
        else {"status": "SKIP", "reason": "job_id_missing"}
    )
    recovery_attempt = None
    if admission.recovery_proposal and admission.recovery_action and job_id:
        recovery_attempt = gaussian_recovery_attempt_receipt(
            proposal=admission.recovery_proposal,
            decision=admission.recovery_action,
            logical_task_id=admission.logical_task_id,
            input_sha256=str(checks.preflight["input_sha256"]),
            input_hash_source=str(checks.preflight["input_hash_source"]),
            argv=submit_command,
            paths={
                "workdir": str(checks.preflight["resolved_workdir"]),
                "input": f"{checks.preflight['resolved_workdir'].rstrip('/')}/{package.input_file}",
                "script": remote_script_path,
                "provenance": remote_provenance_path,
            },
            scheduler_job_id=job_id,
            stdout=str(result.get("stdout") or ""),
            stderr=str(result.get("stderr") or ""),
            exit_code=0 if result.get("status") == "completed" else None,
        )
    status = "submitted" if result.get("status") == "completed" and job_id else "BLOCK"
    post_submit_blockers = list(post_submit.get("blockers") or [])
    if status == "submitted" and post_submit.get("status") != "PASS":
        status = "REVIEW"
    if job_id and lineage_execution.get("status") not in {"ok", "SKIP"}:
        status = "REVIEW"
        post_submit_blockers.append("recovery_lineage_write_failed")
    if project_execution_record is not None:
        execution_record = record_project_execution(
            {
                **project_execution_record,
                "event": "completed" if status in {"submitted", "REVIEW"} else "failed",
                "status": status,
                "job_id": job_id,
                "result_summary": status,
            }
        )
    else:
        execution_record = None
    response_payload = compact_gaussian_submit_payload(
        arguments,
        {
            "backend": admission.backend,
            "target": admission.target,
            "workdir": str(checks.preflight["resolved_workdir"]),
            "requested_workdir": admission.raw_workdir,
            "logical_task_id": admission.logical_task_id,
            "task_family": admission.family,
            "input_file": package.input_file,
            "job_id": job_id,
            "node": checks.node_strategy["node"],
            "partition": checks.node_strategy["partition"],
            "runtime": checks.runtime,
            "preflight": checks.preflight,
            "node_strategy": checks.node_strategy,
            "authorization": admission.authorization,
            "resource_contract": checks.resource_contract,
            "active_conflict": checks.active_conflict,
            "link0_check": checks.link0_check,
            "module_preflight": checks.module_preflight,
            "submission": {
                "script_path": remote_script_path,
                "command_preview": submit_command,
                "execution": result,
            },
            "provenance": package.provenance | {"job_id": job_id},
            "provenance_path": remote_provenance_path,
            "provenance_execution": update_result,
            "recovery_lineage": lineage_execution,
            "recovery_action": (
                admission.recovery_action.model_dump(mode="json") if admission.recovery_action else None
            ),
            "recovery_attempt_receipt": (
                recovery_attempt.model_dump(mode="json") if recovery_attempt else None
            ),
            "post_submit_verification": post_submit,
            "blockers": []
            if status == "submitted"
            else (
                [
                    *(
                        ["post_submit_verification_failed"]
                        if post_submit.get("status") != "PASS"
                        else []
                    ),
                    *post_submit_blockers,
                ]
                if job_id
                else ["scheduler_submit_failed"]
            ),
            **({"execution_record": execution_record} if execution_record else {}),
        },
    )
    return gaussian_remote_boundary(
        response_payload,
        status=status,
        scheduler_completed=False,
        side_effect_level="P5_remote_scheduler_write",
    )
