"""Gaussian recovery over existing execution ports."""
from __future__ import annotations

import json
import os
import posixpath
import re
import shlex
import shutil
import time
from collections.abc import Mapping
from pathlib import Path

from chem_compute_core.recovery_receipts import (
    RecoveryActionDecision,
    RecoveryAttemptReceipt,
    RecoveryProposalReceipt,
    evaluate_recovery_action,
)
from chem_compute_core.text_hygiene import write_text_lf
from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    remote_project_root_for_target,
    remote_read_path_blocker,
)
from gaussian_recovery_ledger import recovery_ledger_operation, remote_ledger_script
from mcp_execution_ports import run_remote_process
from mcp_gaussian_contracts import gaussian_remote_boundary, validate_gaussian_authorization
from mcp_gaussian_resources import (
    adapt_gaussian_resource_payload,
    gaussian_node_resource_catalog,
    inject_gaussian_resource_provenance,
)
from mcp_operation_values import optional_string as optional_string
from mcp_operation_values import quote_linux as quote_linux
from mcp_operation_values import remote_path_under as remote_path_under
from mcp_paths import PROJECT_ROOT as PROJECT_ROOT
from servers.authorization import assert_no_reparse_path, path_in_scope, resolve_project_root


def gaussian_recovery_action_admission(
    arguments: JsonDict,
    *,
    authorization: JsonDict,
    workdir: str,
) -> tuple[RecoveryProposalReceipt | None, RecoveryActionDecision | None, tuple[str, ...]]:
    raw_proposal = arguments.get("recovery_proposal")
    marked_recovery = bool(
        raw_proposal
        or arguments.get("supersedes_job_ids")
        or optional_string(arguments.get("recovery_reason"))
    )
    if not marked_recovery:
        return None, None, ()

    blockers: list[str] = []
    try:
        proposal = RecoveryProposalReceipt.model_validate(raw_proposal)
    except (TypeError, ValueError):
        return None, None, ("recovery_proposal_required_or_invalid",)

    authorization_ref = optional_string(arguments.get("recovery_authorization_ref"))
    if authorization.get("status") != "authorized" or authorization_ref != authorization.get(
        "ticket_path"
    ):
        blockers.append("recovery_authorization_must_match_submit_ticket")
    isolated_scope = optional_string(arguments.get("recovery_isolated_scope"))
    new_attempt_id = optional_string(arguments.get("recovery_new_attempt_id"))
    prior_attempt_ids = tuple(
        str(attempt_id) for attempt_id in arguments.get("recovery_prior_attempt_ids") or ()
    )
    if isolated_scope != workdir:
        blockers.append("recovery_scope_must_match_workdir")
    if not new_attempt_id or posixpath.basename(workdir.rstrip("/")) != new_attempt_id:
        blockers.append("recovery_workdir_must_be_new_attempt_scope")
    if not prior_attempt_ids or proposal.parent_attempt_id not in prior_attempt_ids:
        blockers.append("recovery_prior_attempt_lineage_required")
    for name in ("recovery_attempts_used", "recovery_corrections_used"):
        if type(arguments.get(name)) is not int:
            blockers.append(f"{name}_required")

    decision = evaluate_recovery_action(
        proposal,
        authorization_ref=authorization_ref,
        isolated_scope=isolated_scope,
        parent_state=str(arguments.get("recovery_parent_state") or "unknown"),
        dependency_states=tuple(
            str(state) for state in arguments.get("recovery_dependency_states") or ()
        ),
        failure_snapshot_id=optional_string(arguments.get("recovery_snapshot_id")),
        failure_snapshot_sha256=optional_string(arguments.get("recovery_snapshot_sha256")),
        snapshot_fresh=arguments.get("recovery_snapshot_fresh") is True,
        attempts_used=(
            arguments["recovery_attempts_used"]
            if type(arguments.get("recovery_attempts_used")) is int
            else proposal.attempts_used
        ),
        corrections_used=(
            arguments["recovery_corrections_used"]
            if type(arguments.get("recovery_corrections_used")) is int
            else proposal.corrections_used
        ),
        new_attempt_id=new_attempt_id,
        prior_attempt_ids=prior_attempt_ids,
        parent_task_id=optional_string(arguments.get("recovery_parent_task_id")),
        parent_run_id=optional_string(arguments.get("recovery_parent_run_id")),
        parent_attempt_id=optional_string(arguments.get("recovery_parent_attempt_id")),
    )
    blockers.extend(decision.blockers)
    return proposal, decision, tuple(dict.fromkeys(blockers))


def gaussian_recovery_attempt_receipt(
    *,
    proposal: RecoveryProposalReceipt,
    decision: RecoveryActionDecision,
    logical_task_id: str,
    input_sha256: str,
    input_hash_source: str,
    argv: str,
    paths: Mapping[str, str],
    scheduler_job_id: str | None,
    stdout: str,
    stderr: str,
    exit_code: int | None,
) -> RecoveryAttemptReceipt:
    return RecoveryAttemptReceipt(
        attempt_id=str(decision.new_attempt_id),
        parent_task_id=str(proposal.parent_task_id),
        parent_run_id=str(proposal.parent_run_id),
        previous_attempt_id=str(proposal.parent_attempt_id),
        task_id=logical_task_id,
        input_sha256=input_sha256,
        input_hash_source=input_hash_source,  # type: ignore[arg-type]
        argv=tuple(shlex.split(argv)),
        paths=dict(paths),
        scheduler_job_id=scheduler_job_id,
        stdout=stdout,
        stderr=stderr,
        exit_code=exit_code,
        cleanup_status="not_requested",
        authorization_ref=str(decision.authorization_ref),
        isolated_scope=str(decision.isolated_scope),
        output_hash_status="pending",
    )


def remote_gaussian_adapt_node_resume_package(arguments: JsonDict) -> JsonDict:
    package_path = Path(str(arguments["package_path"])).resolve()
    if not package_path.is_file():
        return gaussian_remote_boundary(
            {"blockers": ["package_path_missing"], "package_path": str(package_path)},
            status="BLOCK",
            side_effect_level="P2_local_file_write",
        )
    source_root = package_path.parent
    output_dir = Path(
        str(arguments.get("output_dir") or source_root / "node_class_variants")
    ).resolve()
    overwrite = bool(arguments.get("overwrite"))
    manifest_glob = str(arguments.get("manifest_glob") or "manifests/*.dry_run_manifest.json")
    node_classes = [
        str(item) for item in arguments.get("node_classes") or ["48", "52", "64", "104"]
    ]
    resources_by_class = gaussian_node_resource_catalog(arguments.get("resources_by_class"))
    try:
        package_payload = json.loads(package_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        return gaussian_remote_boundary(
            {
                "blockers": ["package_json_invalid"],
                "package_path": str(package_path),
                "error": str(exc),
            },
            status="BLOCK",
            side_effect_level="P2_local_file_write",
        )
    manifest_paths = sorted(source_root.glob(manifest_glob))
    outputs = []
    for node_class in node_classes:
        if node_class not in resources_by_class:
            outputs.append(
                {
                    "node_class": node_class,
                    "status": "BLOCK",
                    "blockers": ["unknown_node_class"],
                }
            )
            continue
        resources = resources_by_class[node_class]
        variant_dir = output_dir / f"{node_class}core"
        if variant_dir.exists() and any(variant_dir.iterdir()) and not overwrite:
            outputs.append(
                {
                    "node_class": node_class,
                    "status": "BLOCK",
                    "blockers": ["variant_exists"],
                    "variant_dir": str(variant_dir),
                }
            )
            continue
        variant_dir.mkdir(parents=True, exist_ok=True)
        adapted_package = adapt_gaussian_resource_payload(package_payload, resources)
        adapted_package = inject_gaussian_resource_provenance(
            adapted_package,
            node_class=node_class,
            resources=resources,
            source_path=package_path,
        )
        variant_package_path = variant_dir / package_path.name
        write_text_lf(variant_package_path, json.dumps(adapted_package, indent=2))
        adapted_manifests = []
        for manifest_path in manifest_paths:
            relative = manifest_path.relative_to(source_root)
            target_path = variant_dir / relative
            target_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                manifest_payload = json.loads(manifest_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                shutil.copy2(manifest_path, target_path)
                adapted_manifests.append(
                    {
                        "source": str(manifest_path),
                        "path": str(target_path),
                        "status": "copied_unparsed",
                    }
                )
                continue
            adapted_manifest = adapt_gaussian_resource_payload(manifest_payload, resources)
            adapted_manifest = inject_gaussian_resource_provenance(
                adapted_manifest,
                node_class=node_class,
                resources=resources,
                source_path=manifest_path,
            )
            write_text_lf(target_path, json.dumps(adapted_manifest, indent=2))
            adapted_manifests.append(
                {"source": str(manifest_path), "path": str(target_path), "status": "adapted"}
            )
        provenance_path = variant_dir / "gaussian_node_resource_adaptation_provenance.json"
        provenance = {
            "schema_version": "chem_compute_gaussian_node_resource_adaptation.v1",
            "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "node_class": node_class,
            "resources": resources,
            "source_package": str(package_path),
            "variant_package": str(variant_package_path),
            "manifest_glob": manifest_glob,
            "adapted_manifests": adapted_manifests,
            "scheduler_completed": False,
            "gaussian_normal_termination": None,
            "scientific_gate_status": "unknown",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
        write_text_lf(provenance_path, json.dumps(provenance, indent=2))
        outputs.append(
            {
                "node_class": node_class,
                "status": "ok",
                "resources": resources,
                "variant_dir": str(variant_dir),
                "package_path": str(variant_package_path),
                "manifest_count": len(adapted_manifests),
                "provenance_path": str(provenance_path),
            }
        )
    overall_status = (
        "ok" if outputs and all(item["status"] == "ok" for item in outputs) else "BLOCK"
    )
    return gaussian_remote_boundary(
        {
            "package_path": str(package_path),
            "output_dir": str(output_dir),
            "node_classes": node_classes,
            "outputs": outputs,
            "blockers": [] if overall_status == "ok" else ["one_or_more_variants_failed"],
        },
        status=overall_status,
        scheduler_completed=False,
        side_effect_level="P2_local_file_write",
    )


def build_gaussian_submit_provenance(
    arguments: JsonDict,
    *,
    logical_task_id: str,
    family: str,
    input_file: str,
    runtime: JsonDict,
    node: str,
    partition: str,
    submitted_at: str,
    job_id: str | None,
) -> JsonDict:
    supersedes_job_ids = [str(job_id) for job_id in arguments.get("supersedes_job_ids") or []]
    recovery_reason = optional_string(arguments.get("recovery_reason"))
    return {
        "engine": "gaussian",
        "scheduler": "slurm",
        "logical_task_id": logical_task_id,
        "task_family": family,
        "input_file": input_file,
        "workdir": str(arguments["workdir"]),
        "node": node,
        "partition": partition,
        "runtime": runtime,
        "job_id": job_id,
        "submitted_at": submitted_at,
        "completed_at": None,
        "scheduler_completed": False,
        "gaussian_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "supersedes_job_ids": supersedes_job_ids,
        "recovery_reason": recovery_reason,
        "recovery_proposal_id": optional_string(
            dict(arguments.get("recovery_proposal") or {}).get("proposal_id")
        ),
        "parent_task_id": optional_string(arguments.get("recovery_parent_task_id")),
        "parent_run_id": optional_string(arguments.get("recovery_parent_run_id")),
        "parent_attempt_id": optional_string(arguments.get("recovery_parent_attempt_id")),
        "attempt_id": optional_string(arguments.get("recovery_new_attempt_id")),
    }


def gaussian_recovery_ledger_destination(arguments: JsonDict, *, backend: str) -> JsonDict:
    ledger_path = optional_string(arguments.get("local_or_remote_ledger_path"))
    location = optional_string(arguments.get("ledger_backend"))
    if location is not None and location not in {"local", "remote"}:
        raise ValueError("recovery_ledger_backend_invalid")
    if not ledger_path:
        if location:
            raise ValueError("recovery_ledger_path_required")
        return {"status": "SKIP", "reason": "lineage_ledger_not_requested"}
    windows_path = bool(re.match(r"^[A-Za-z]:[\\/]", ledger_path) or "\\" in ledger_path)
    location = location or ("local" if windows_path else backend)
    if location == "local":
        if windows_path and os.name != "nt":
            raise ValueError("recovery_ledger_windows_path_on_posix")
        project = resolve_project_root()
        candidate = Path(ledger_path).expanduser()
        if not candidate.is_absolute():
            candidate = project / candidate
        if ".." in candidate.parts:
            raise ValueError("recovery_ledger_parent_traversal_forbidden")
        roots = [project]
        if evidence_value := optional_string(os.environ.get("CHEM_COMPUTE_EVIDENCE_ROOT")):
            evidence = Path(evidence_value)
            if evidence.is_absolute() and ".." not in evidence.parts and evidence.is_dir():
                assert_no_reparse_path(evidence, evidence)
                roots.append(evidence.resolve())
        for root in sorted(roots, key=lambda value: len(value.parts), reverse=True):
            if candidate.is_relative_to(root):
                assert_no_reparse_path(root, candidate)
                resolved = candidate.resolve()
                forbidden = [PROJECT_ROOT, Path(__file__).resolve().parents[2]]
                if install_root := os.environ.get("CHEM_COMPUTE_INSTALL_ROOT"):
                    forbidden.append(Path(install_root).resolve())
                if any(resolved.is_relative_to(item) for item in forbidden):
                    raise ValueError("recovery_ledger_inside_source_or_installation")
                return {
                    "status": "PASS",
                    "backend": location,
                    "ledger_path": str(candidate),
                    "scope_root": str(root),
                }
        raise ValueError("recovery_ledger_outside_project_or_evidence")
    if any(character in ledger_path for character in ("\\", "$", "~", "\n", "\r", "\x00")):
        raise ValueError("recovery_ledger_literal_posix_path_required")
    configured_root, root_error = remote_project_root_for_target(
        arguments.get("target"),
        fallback_root=REMOTE_PROJECT_ROOT,
    )
    if not configured_root:
        raise ValueError(root_error or "remote_root_not_configured")
    if blocker := remote_read_path_blocker(ledger_path, remote_root=configured_root):
        raise ValueError(blocker)
    return {
        "status": "PASS",
        "backend": location,
        "ledger_path": ledger_path,
        "remote_root": configured_root,
    }


def gaussian_recovery_ledger_remote_operation(
    destination: JsonDict, *, target: str, timeout_seconds: int, entry: JsonDict | None = None
) -> JsonDict:
    result = run_remote_process(
        target=target,
        remote_command="python3 -c "
        + quote_linux(remote_ledger_script())
        + " "
        + quote_linux(json.dumps([destination["ledger_path"], destination["scope_root"], entry])),
        timeout_seconds=min(timeout_seconds, 15),
        expected_outputs=[],
        tool_id="remote-gaussian-recovery-lineage"
        if entry
        else "remote-gaussian-recovery-lineage-preflight",
        side_effect_level="P3_remote_file_write" if entry else "P0_readonly",
    )
    if result.get("status") != "completed":
        return {
            "status": "BLOCK",
            "failure_class": "recovery_ledger_transport_failed",
            "execution": result,
        }
    try:
        payload = json.loads(str(result.get("stdout") or ""))
        expected_status = "ok" if entry else "PASS"
        if not isinstance(payload, dict) or payload.get("status") != expected_status:
            return {"status": "BLOCK", "observation": payload}
        if payload.get("ledger_path") != destination["ledger_path"]:
            raise ValueError("recovery_ledger_response_path_mismatch")
        if entry and any(
            payload.get("entry", {}).get(key) != entry.get(key)
            for key in (
                "replacement_job_id",
                "workdir",
                "supersedes_job_ids",
                "recovery_reason",
                "logical_task_id",
                "recovery_proposal_id",
                "parent_task_id",
                "parent_run_id",
                "parent_attempt_id",
                "attempt_id",
            )
        ):
            raise ValueError("recovery_ledger_response_entry_mismatch")
        return payload
    except (ValueError, TypeError, AttributeError) as exc:
        return {
            "status": "BLOCK",
            "failure_class": "recovery_ledger_protocol_error",
            "error": str(exc),
        }


def gaussian_recovery_ledger_preflight(
    arguments: JsonDict, *, backend: str, target: str, authorization: JsonDict
) -> JsonDict:
    try:
        destination = gaussian_recovery_ledger_destination(arguments, backend=backend)
        if destination["status"] == "SKIP":
            return destination
        if destination["backend"] == "local":
            check = recovery_ledger_operation(destination["ledger_path"], destination["scope_root"])
        else:
            ledger_path = destination["ledger_path"]
            scopes = [str(scope) for scope in authorization.get("path_scopes") or []]
            matching = [scope for scope in scopes if path_in_scope(ledger_path, scope)]
            if authorization.get("status") != "authorized" or not matching:
                raise ValueError("recovery_ledger_outside_authorized_remote_scope")
            scope = max(matching, key=len)
            configured_root = optional_string(destination.get("remote_root"))
            if not configured_root:
                raise ValueError("remote_root_not_configured")
            destination["scope_root"] = (
                scope if remote_path_under(scope, configured_root) else configured_root
            )
            check = gaussian_recovery_ledger_remote_operation(
                destination,
                target=target,
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            )
        return {**destination, **check}
    except Exception as exc:
        return {"status": "BLOCK", "failure_class": type(exc).__name__, "error": str(exc)}


def write_gaussian_recovery_lineage(
    arguments: JsonDict,
    *,
    backend: str,
    target: str,
    replacement_job_id: str | None,
    provenance: JsonDict,
    ledger_preflight: JsonDict | None = None,
) -> JsonDict:
    entry = {
        "replacement_job_id": replacement_job_id,
        "supersedes_job_ids": [str(job_id) for job_id in arguments.get("supersedes_job_ids") or []],
        "recovery_reason": optional_string(arguments.get("recovery_reason")),
        "logical_task_id": provenance.get("logical_task_id"),
        "workdir": provenance.get("workdir"),
        "submitted_at": provenance.get("submitted_at"),
        "target": target,
        "recovery_proposal_id": provenance.get("recovery_proposal_id"),
        "parent_task_id": provenance.get("parent_task_id"),
        "parent_run_id": provenance.get("parent_run_id"),
        "parent_attempt_id": provenance.get("parent_attempt_id"),
        "attempt_id": provenance.get("attempt_id"),
    }
    destination = ledger_preflight
    try:
        if destination is None:
            destination = gaussian_recovery_ledger_preflight(
                arguments,
                backend=backend,
                target=target,
                authorization=validate_gaussian_authorization(
                    arguments, action="submit_canonical_slurm"
                ),
            )
        if destination.get("status") == "SKIP":
            return destination
        if destination.get("status") != "PASS":
            raise ValueError("recovery_ledger_preflight_failed")
        if destination["backend"] == "local":
            result = recovery_ledger_operation(
                destination["ledger_path"], destination["scope_root"], entry
            )
        else:
            result = gaussian_recovery_ledger_remote_operation(
                destination,
                target=target,
                timeout_seconds=int(arguments.get("timeout_seconds") or 120),
                entry=entry,
            )
        if result.get("status") == "ok":
            return {**result, "backend": destination["backend"]}
        failure = result
    except Exception as exc:
        failure = {"status": "BLOCK", "failure_class": type(exc).__name__, "error": str(exc)}
    return {
        "status": "failed",
        "failure": failure,
        "backend": (destination or {}).get("backend"),
        "ledger_path": (destination or {}).get("ledger_path"),
        "entry": entry,
        "replacement_job_id": replacement_job_id,
        "retry_submission_allowed": False,
        "next_action": "Preserve the submitted job ID. Repair or append only this ledger entry; do not resubmit the calculation.",
    }


def write_remote_gaussian_provenance_job_id(
    *, target: str, provenance_path: str, job_id: str, timeout_seconds: int
) -> JsonDict:
    script = "\n".join(
        [
            f"path={quote_linux(provenance_path)}",
            f"job_id={quote_linux(job_id)}",
            'python3 - "$path" "$job_id" <<\'PY\'',
            "import json, sys",
            "path, job_id = sys.argv[1], sys.argv[2]",
            "with open(path, encoding='utf-8') as handle:",
            "    payload = json.load(handle)",
            "payload['job_id'] = job_id",
            "with open(path, 'w', encoding='utf-8') as handle:",
            "    json.dump(payload, handle, indent=2)",
            "PY",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-gaussian-provenance-update",
        side_effect_level="P3_remote_file_write",
    )
