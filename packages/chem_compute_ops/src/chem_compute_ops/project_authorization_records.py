"""Execution-record publication using the existing project lease and ticket formats."""
from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
import stat
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

import yaml
from chem_compute_core.runtime_support import JsonDict, optional_string


def record_project_execution(arguments: JsonDict) -> JsonDict:
    from chem_compute_ops.project_authorization import (
        AuthorizationTicketRootPolicyError,
        _resolve_project_lease,
        assert_confined_ticket_path,
        safe_filename,
        validate_project_lease_scope,
    )

    """Validate a project lease and append one immutable execution-log event."""
    event = optional_string(arguments.get("event"))
    if event not in {"started", "completed", "failed"}:
        return {"status": "denied", "blockers": ["project_execution_event_invalid"]}
    required = ("run_id", "operation", "engine", "target")
    if any(not optional_string(arguments.get(name)) for name in required):
        return {"status": "denied", "blockers": ["project_execution_identity_required"]}
    resources = arguments.get("resources")
    if resources is not None and not isinstance(resources, dict):
        return {"status": "denied", "blockers": ["authorization_resource_scope_invalid"]}
    remote_paths = arguments.get("remote_paths") or []
    if not isinstance(remote_paths, list) or any(not optional_string(path) for path in remote_paths):
        return {"status": "denied", "blockers": ["project_execution_remote_paths_invalid"]}
    if event == "started":
        checked = validate_project_lease_scope(
            arguments,
            target=str(arguments["target"]),
            engine=str(arguments["engine"]),
            operation=str(arguments["operation"]),
            remote_paths=[str(path) for path in remote_paths],
            resources=resources,
            expected_artifacts=arguments.get("expected_artifacts"),
        )
        if checked.get("status") != "authorized":
            return {**checked, "status": "denied"}
    else:
        try:
            lease_path_value, ticket_root, _policy_id, lease = _resolve_project_lease(arguments)
        except (AuthorizationTicketRootPolicyError, FileNotFoundError) as error:
            code = error.code if isinstance(error, AuthorizationTicketRootPolicyError) else "project_lease_path_missing"
            return {"status": "denied", "blockers": [code]}
        requested_lease_id = optional_string(arguments.get("lease_id"))
        if requested_lease_id and requested_lease_id != lease.get("authorization_id"):
            return {"status": "denied", "blockers": ["project_lease_identity_mismatch"]}
        checked = {
            "status": "authorized",
            "lease_id": lease.get("authorization_id"),
            "lease_path": str(lease_path_value),
            "ticket_root": str(ticket_root),
            "target": lease.get("target"),
            "project_root": lease.get("project_root"),
        }
    lease_id = str(checked.get("lease_id") or "")
    lease_path = Path(str(checked.get("lease_path") or ""))
    ticket_root = Path(str(checked.get("ticket_root") or ""))
    if not lease_id or not lease_path.is_file() or not ticket_root.is_dir():
        return {"status": "denied", "blockers": ["project_lease_path_missing"]}
    record_path = assert_confined_ticket_path(
        lease_path.parent / f"{safe_filename(lease_id)}.project-execution.jsonl",
        approved_root=ticket_root,
    )
    record = {
        "lease_id": lease_id,
        "run_id": str(arguments["run_id"]),
        "event": event,
        "status": optional_string(arguments.get("status")) or event,
        "operation": str(arguments["operation"]),
        "action": optional_string(arguments.get("action")),
        "engine": str(arguments["engine"]),
        "target": str(arguments["target"]),
        "task_path": optional_string(arguments.get("task_path")),
        "remote_paths": list(dict.fromkeys(str(path) for path in remote_paths)),
        "resources": dict(resources or {}),
        "job_id": optional_string(arguments.get("job_id")),
        "job_ids": [str(item) for item in arguments.get("job_ids") or []],
        "result_summary": optional_string(arguments.get("result_summary")),
        "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        "execution_source": "mcp",
    }
    try:
        serialized_record_line = json.dumps(record, ensure_ascii=False, allow_nan=False) + "\n"
    except (TypeError, ValueError):
        return {"status": "denied", "blockers": ["project_execution_record_invalid"]}
    try:
        from chem_compute_ops._file_lock import project_file_lock

        with project_file_lock(record_path):
            if record_path.is_symlink():
                return {"status": "denied", "blockers": ["project_execution_log_symlink"]}
            if event != "started":
                if not record_path.exists() or not record_path.is_file():
                    return {"status": "denied", "blockers": ["project_execution_started_event_required"]}
                started_record = None
                terminal_found = False
                with record_path.open(encoding="utf-8") as handle:
                    for existing_line in handle:
                        try:
                            existing = json.loads(existing_line)
                        except json.JSONDecodeError:
                            return {"status": "denied", "blockers": ["project_execution_log_invalid"]}
                        if not isinstance(existing, dict) or existing.get("run_id") != record["run_id"]:
                            continue
                        if existing.get("event") == "started":
                            started_record = existing
                        if existing.get("event") in {"completed", "failed"}:
                            terminal_found = True
                if started_record is None:
                    return {"status": "denied", "blockers": ["project_execution_started_event_required"]}
                if terminal_found:
                    return {"status": "denied", "blockers": ["project_execution_terminal_event_exists"]}
                identity_fields = (
                    "lease_id",
                    "run_id",
                    "operation",
                    "engine",
                    "target",
                    "task_path",
                    "remote_paths",
                    "resources",
                )
                if any(started_record.get(name) != record.get(name) for name in identity_fields):
                    return {"status": "denied", "blockers": ["project_execution_identity_mismatch"]}
            flags = os.O_CREAT | os.O_APPEND | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
            descriptor = os.open(record_path, flags, 0o600)
            try:
                if not stat.S_ISREG(os.fstat(descriptor).st_mode):
                    return {"status": "denied", "blockers": ["project_execution_log_not_regular"]}
                with os.fdopen(descriptor, "a", encoding="utf-8") as handle:
                    descriptor = -1
                    handle.write(serialized_record_line)
                    handle.flush()
            finally:
                if descriptor >= 0:
                    os.close(descriptor)
    except (OSError, ValueError) as error:
        return {
            "status": "denied",
            "blockers": ["project_execution_log_write_failed"],
            "error_type": type(error).__name__,
        }
    return {
        "status": "ok",
        "lease_id": lease_id,
        "record_path": str(record_path),
        "record": record,
        "authorization": checked,
    }



def _ssh_submit_command_blockers(command: Any, *, target: Any, workdir: Any, resources: Any, dry_run: Any) -> Any:
    from chem_compute_ops.project_authorization import (
        parse_resource_memory_mb,
        parse_walltime_seconds,
        path_in_scope,
    )

    """Recognize a bounded sbatch receipt descriptor or a simple SSH/cd wrapper."""
    try:
        words = shlex.split(command)
        if words[:1] != ["ssh"]:
            return ["authorization_command_not_allowed"]
        if len(words) != 3 or words[1] != target:
            return ["authorization_target_mismatch"]
        command = words[2]
        lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|<>()")
        lexer.whitespace_split = True
        lexer.commenters = ""
        words = list(lexer)
    except ValueError:
        return ["ssh_fallback_command_invalid"]
    if any(char in command for char in "\x00\r\n`$"):
        return ["ssh_fallback_command_invalid"]
    if words[:1] == ["cd"]:
        if len(words) < 4 or words[1] != workdir or words[2] != "&&":
            return ["authorization_remote_path_out_of_scope"]
        words = words[3:]
    if words[:1] != ["sbatch"]:
        return ["authorization_command_not_allowed"]
    options = {
        "--nodes": "nodes", "-N": "nodes", "--ntasks": "ntasks", "-n": "ntasks",
        "--time": "walltime", "-t": "walltime", "--mem": "mem",
        "--partition": "partition", "-p": "partition",
        "--chdir": "workdir", "-D": "workdir", "--exclude": "exclude_nodes",
    }
    index, scripts, seen_options = 1, 0, set()
    working_dir_bound = command.lstrip().startswith("cd ")
    test_only = False
    while index < len(words):
        word = words[index]
        index += 1
        if word == "--parsable":
            continue
        if word == "--exclusive":
            if resources.get("whole_node") is not True:
                return ["ssh_fallback_command_resource_mismatch"]
            seen_options.add("whole_node")
            continue
        if word == "--test-only":
            test_only = True
            continue
        name, equal, value = word.partition("=")
        if name in options:
            if name in seen_options:
                return ["ssh_fallback_command_invalid"]
            seen_options.add(name)
            if not equal:
                if index >= len(words):
                    return ["ssh_fallback_command_invalid"]
                value, index = words[index], index + 1
            field = options[name]
            if field in seen_options:
                return ["ssh_fallback_command_invalid"]
            seen_options.add(field)
            if field == "workdir":
                working_dir_bound = True
            expected = workdir if field == "workdir" else resources.get(field)
            if field == "walltime":
                matches = parse_walltime_seconds(value) == parse_walltime_seconds(expected)
            elif field == "mem":
                matches = parse_resource_memory_mb(value) == parse_resource_memory_mb(expected)
            elif field == "exclude_nodes":
                matches = sorted(value.split(",")) == sorted(expected or [])
            else:
                matches = value == str(expected)
            if not matches:
                return ["authorization_remote_path_out_of_scope" if field == "workdir"
                        else "ssh_fallback_command_resource_mismatch"]
        elif word.startswith("-") or word in {";", "&&", "||", "|", ">", "<", "(", ")", "&"}:
            return ["authorization_command_not_allowed"]
        else:
            path = PurePosixPath(word)
            if (
                ".." in path.parts
                or (path.is_absolute() and not path_in_scope(word, workdir))
                or (not path.is_absolute() and len(path.parts) != 1)
                or path.name in {"", "."}
            ):
                return ["authorization_remote_path_out_of_scope"]
            scripts += 1
            if scripts > 1:
                return ["ssh_fallback_command_invalid"]
    required_fields = {"nodes", "ntasks", "walltime"}
    required_fields.update(name for name in ("mem", "partition", "exclude_nodes") if resources.get(name))
    if resources.get("whole_node") is True:
        required_fields.add("whole_node")
    if scripts != 1 or not working_dir_bound or not required_fields.issubset(seen_options):
        return ["ssh_fallback_command_invalid"]
    if test_only is not dry_run:
        return ["ssh_fallback_dry_run_mismatch"]
    return []



def _ssh_fallback_receipt_fields(arguments: JsonDict) -> tuple[JsonDict, list[str]]:
    from chem_compute_ops.project_authorization import (
        normalize_path_text,
        parse_walltime_seconds,
        positive_int,
    )

    target = optional_string(arguments.get("target"))
    workdir = optional_string(arguments.get("remote_workdir"))
    resources = arguments.get("resources")
    command_hash = optional_string(arguments.get("command_sha256"))
    dry_run = arguments.get("dry_run")
    blockers: list[str] = []
    if not target:
        blockers.append("authorization_target_mismatch")
    if not workdir or not workdir.startswith("/") or ".." in PurePosixPath(workdir).parts:
        blockers.append("authorization_remote_namespace_required")
    normalized_workdir = normalize_path_text(workdir)
    if not isinstance(resources, dict):
        blockers.append("authorization_resource_scope_missing")
        resources = {}
    if (
        positive_int(resources.get("nodes")) is None
        or positive_int(resources.get("ntasks")) is None
        or not isinstance(resources.get("walltime"), str)
        or not parse_walltime_seconds(resources.get("walltime"))
    ):
        blockers.append("authorization_resource_scope_missing")
    if not command_hash or not re.fullmatch(r"[a-f0-9]{64}", command_hash):
        blockers.append("ssh_fallback_command_sha256_required")
    elif command_hash != hashlib.sha256(str(arguments["command"]).encode("utf-8")).hexdigest():
        blockers.append("ssh_fallback_command_sha256_mismatch")
    if type(dry_run) is not bool:
        blockers.append("ssh_fallback_dry_run_required")
    blockers.extend(_ssh_submit_command_blockers(
        str(arguments["command"]), target=target, workdir=normalized_workdir,
        resources=resources, dry_run=dry_run,
    ))

    receipt = arguments.get("job_receipt")
    receipt = receipt if isinstance(receipt, dict) else {}
    if (
        type(receipt.get("return_code")) is not int
        or not optional_string(receipt.get("status"))
        or str(receipt.get("status")) != str(arguments.get("status"))
    ):
        blockers.append("ssh_fallback_job_receipt_required")
    elif (arguments.get("status") == "completed") != (receipt.get("return_code") == 0):
        blockers.append("ssh_fallback_job_receipt_mismatch")
    if arguments.get("return_code") is not None and arguments["return_code"] != receipt.get("return_code"):
        blockers.append("ssh_fallback_job_receipt_mismatch")
    if receipt.get("resources") is not None and receipt["resources"] != resources:
        blockers.append("ssh_fallback_job_receipt_mismatch")
    job_ids = [str(item) for item in arguments.get("job_ids") or []]
    if optional_string(arguments.get("job_id")):
        job_ids.append(str(arguments["job_id"]))
    receipt_ids = [str(item) for item in receipt.get("job_ids") or []]
    if optional_string(receipt.get("job_id")):
        receipt_ids.append(str(receipt["job_id"]))
    if receipt_ids and job_ids and set(receipt_ids) != set(job_ids):
        blockers.append("ssh_fallback_job_receipt_mismatch")
    ids = job_ids or receipt_ids
    if any(not re.fullmatch(r"[0-9]+(?:_[0-9]+)?", value) for value in ids):
        blockers.append("ssh_fallback_job_id_invalid")
    if dry_run is True and ids:
        blockers.append("ssh_fallback_dry_run_has_job_id")
    if dry_run is False and arguments.get("status") == "completed" and not ids:
        blockers.append("ssh_fallback_job_receipt_required")
    if receipt.get("target") and receipt.get("target") != target:
        blockers.append("ssh_fallback_job_receipt_mismatch")
    if receipt.get("workdir") and normalize_path_text(receipt.get("workdir")) != normalized_workdir:
        blockers.append("ssh_fallback_job_receipt_mismatch")
    return {
        "execution_source": "ssh_fallback",
        "target": target,
        "job_id": ids[0] if len(ids) == 1 else None,
        "job_ids": list(dict.fromkeys(ids)),
        "command_sha256": command_hash,
        "remote_workdir": normalized_workdir,
        "resources": dict(resources),
        "dry_run": dry_run,
        "job_receipt": {
            key: value
            for key, value in receipt.items()
            if key in {"status", "job_id", "job_ids", "return_code", "target", "workdir", "resources", "stdout_summary", "stderr_summary"}
        },
    }, blockers



def _validate_ssh_fallback_record(
    arguments: JsonDict,
    *,
    ticket_path: Path,
    ticket_root: Path,
    ticket_root_policy_id: str,
    ticket: JsonDict,
) -> tuple[JsonDict | None, JsonDict | None]:
    from chem_compute_ops.project_authorization import (
        evaluate_authorization_ticket,
        evaluate_resource_scope,
        normalize_path_text,
        parse_timestamp,
        path_in_scope,
    )

    """Validate an explicitly identified SSH submit receipt against its bound ticket."""
    fields, blockers = _ssh_fallback_receipt_fields(arguments)
    target = fields["target"]
    workdir = fields["remote_workdir"]
    resources = fields["resources"]
    if ticket.get("operation") != "submit" or not ticket.get("project_lease_path"):
        blockers.append("ssh_fallback_requires_project_submit_lease")
    if target != str(ticket.get("target") or ""):
        blockers.append("authorization_target_mismatch")
    remote_paths = [normalize_path_text(item) for item in ticket.get("remote_paths") or []]
    if workdir and workdir not in remote_paths:
        blockers.append("authorization_remote_path_out_of_scope")
    resource_result: JsonDict = {"request": {}, "limits": {}, "blockers": []}

    lease_path = Path(str(ticket.get("project_lease_path") or ""))
    try:
        lease_bytes = lease_path.read_bytes()
        lease = yaml.safe_load(lease_bytes) or {}
    except (OSError, yaml.YAMLError):
        lease_bytes, lease = b"", {}
    if (
        not isinstance(lease, dict)
        or hashlib.sha256(lease_bytes).hexdigest() != ticket.get("project_lease_sha256")
        or lease.get("authorization_id") != ticket.get("project_lease_id")
    ):
        blockers.append("project_lease_binding_invalid")
    else:
        expires_at = parse_timestamp(str(lease.get("expires_at") or "")) if isinstance(lease, dict) else None
        if expires_at is None or expires_at.tzinfo is None or datetime.now(UTC) > expires_at:
            blockers.append("project_lease_expired")
        if lease.get("revoked_at"):
            blockers.append("project_lease_revoked")
        if "submit" not in (lease.get("allowed_operations") or []):
            blockers.append("project_lease_operation_not_allowed")
        if target != str(lease.get("target") or ""):
            blockers.append("authorization_target_mismatch")
        remote_root = normalize_path_text(lease.get("remote_root"))
        if workdir and remote_root and not path_in_scope(workdir, remote_root):
            blockers.append("authorization_remote_path_out_of_scope")
        if resources:
            lease_ticket = {
                **ticket,
                "resource_budget": lease.get("resource_budget"),
                "resource_limits": lease.get("resource_limits") or {},
                "max_concurrent_nodes": lease.get("max_concurrent_nodes"),
                "walltime_budget": lease.get("walltime_budget"),
                "stop_condition": lease.get("stop_condition"),
            }
            resource_result = evaluate_resource_scope(lease_ticket, resources)
            blockers.extend(resource_result["blockers"])
    if not isinstance(lease, dict) or not lease:
        resource_result = evaluate_resource_scope(ticket, resources)
        blockers.extend(resource_result["blockers"])

    authorization = evaluate_authorization_ticket(
        path=ticket_path,
        root=ticket_root,
        ticket_root_policy_id=ticket_root_policy_id,
        ticket=ticket,
        command="sbatch",
        target=target,
    )
    if authorization.get("status") != "authorized":
        if authorization.get("expired"):
            blockers.append("authorization_ticket_expired")
        if not authorization.get("command_allowed"):
            blockers.append("authorization_command_not_allowed")
        if not authorization.get("target_allowed"):
            blockers.append("authorization_target_mismatch")
        blockers.extend(authorization.get("blockers") or [])

    if blockers:
        return None, {"status": "denied", "blockers": sorted(set(blockers)), "authorization": authorization}
    return {
        "authorization": {**authorization, "resource_scope": resource_result},
        **fields,
    }, None



def authorization_record_execution(arguments: JsonDict) -> JsonDict:
    from chem_compute_core.execution_authority import internal_execution_scope_active

    from chem_compute_ops.project_authorization import (
        append_compute_registry,
        assert_confined_ticket_path,
        evaluate_authorization_ticket,
        resolve_bound_ticket,
        safe_filename,
        validate_project_lease_scope,
    )

    execution_source = str(arguments.get("execution_source") or "mcp")
    if arguments.get("scp_artifacts") and (
        not internal_execution_scope_active()
        or execution_source != "ssh_fallback"
        or not optional_string(arguments.get("task_id"))
    ):
        return {"status": "denied", "blockers": ["scp_artifacts_require_project_task_binding"]}
    fallback_fields = None
    project_lease_path = optional_string(arguments.get("project_lease_path"))
    if project_lease_path:
        if execution_source != "ssh_fallback" or not optional_string(arguments.get("engine")):
            return {"status": "denied", "blockers": ["project_lease_ssh_fallback_identity_required"]}
        if optional_string(arguments.get("ticket_path")):
            return {"status": "denied", "blockers": ["execution_record_authorization_binding_ambiguous"]}
        fallback_fields, blockers = _ssh_fallback_receipt_fields(arguments)
        if blockers:
            return {"status": "denied", "blockers": sorted(set(blockers))}
        authorization = validate_project_lease_scope(
            arguments,
            target=fallback_fields["target"],
            engine=arguments["engine"],
            operation="submit",
            remote_paths=[fallback_fields["remote_workdir"]],
            resources=fallback_fields["resources"],
        )
        if authorization.get("status") != "authorized":
            return {**authorization, "status": "denied"}
        root = Path(authorization["ticket_root"])
        ticket_root_policy_id = authorization["ticket_root_policy_id"]
        lease_id = authorization["lease_id"]
        lease_path = Path(authorization["lease_path"])
        record_path = lease_path.parent / f"{safe_filename(lease_id)}.project-execution.jsonl"
        record_authority = {
            "lease_id": lease_id,
            "project_lease_path": str(lease_path),
            "engine": arguments["engine"],
            "operation": "submit",
            "event": "observed",
        }
        project_root = authorization["project_root"]
        fallback_fields["authorization"] = authorization
    else:
        if not optional_string(arguments.get("ticket_path")):
            return {"status": "denied", "blockers": ["authorization_ticket_path_required"]}
        ticket_path, root, ticket_root_policy_id, ticket = resolve_bound_ticket(
            arguments, use_ticket_context_fallback=True,
        )
        if execution_source == "ssh_fallback":
            fallback_fields, fallback_error = _validate_ssh_fallback_record(
                arguments, ticket_path=ticket_path, ticket_root=root,
                ticket_root_policy_id=ticket_root_policy_id, ticket=ticket,
            )
            if fallback_error:
                return {
                    "ticket_path": str(ticket_path),
                    "ticket_root": str(root),
                    "ticket_root_policy_id": ticket_root_policy_id,
                    **fallback_error,
                }
            assert fallback_fields is not None
            authorization = fallback_fields["authorization"]
        elif execution_source == "mcp":
            authorization = evaluate_authorization_ticket(
                path=ticket_path, root=root, ticket_root_policy_id=ticket_root_policy_id,
                ticket=ticket, command=str(arguments["command"]),
                target=optional_string(arguments.get("target")),
            )
        else:
            return {"status": "denied", "ticket_path": str(ticket_path), "blockers": ["execution_source_invalid"]}
        if authorization.get("status") != "authorized":
            blockers = []
            if authorization.get("expired"):
                blockers.append("authorization_ticket_expired")
            if not authorization.get("command_allowed"):
                blockers.append("authorization_command_not_allowed")
            if not authorization.get("target_allowed"):
                blockers.append("authorization_target_mismatch")
            return {
                "status": "denied",
                "ticket_path": str(ticket_path),
                "ticket_root": str(root),
                "ticket_root_policy_id": ticket_root_policy_id,
                "blockers": blockers,
                "authorization": authorization,
            }
        record_path = ticket_path.with_suffix(".execution.jsonl")
        record_authority = {"ticket_path": str(ticket_path)}
        project_root = ticket.get("project_root")
    record = {
        "run_id": str(arguments["run_id"]),
        **record_authority,
        "command": str(arguments["command"]),
        "status": str(arguments["status"]),
        "job_id": optional_string(arguments.get("job_id")),
        "job_ids": [str(item) for item in arguments.get("job_ids") or []],
        "return_code": arguments.get("return_code") if arguments.get("return_code") is not None
        else (fallback_fields or {}).get("job_receipt", {}).get("return_code"),
        "stdout_summary": optional_string(arguments.get("stdout_summary")),
        "stderr_summary": optional_string(arguments.get("stderr_summary")),
        "artifact_ids": [str(item) for item in arguments.get("artifact_ids") or []],
        "outcome_summary": optional_string(arguments.get("outcome_summary")),
        "resource_usage_summary": optional_string(arguments.get("resource_usage_summary")),
        "qualification_status": optional_string(arguments.get("qualification_status")),
        "execution_source": execution_source,
        **(fallback_fields or {}),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    task_id = optional_string(arguments.get("task_id"))
    if execution_source == "ssh_fallback" and task_id:
        record["task_id"] = task_id
        record["project_root"] = project_root
        record["input_hashes"] = arguments.get("input_hashes") or {}
        if arguments.get("scp_artifacts"):
            record["scp_artifacts"] = arguments["scp_artifacts"]
    record_path = assert_confined_ticket_path(record_path, approved_root=root)
    from chem_compute_ops._file_lock import project_file_lock

    reused = False
    with project_file_lock(record_path):
        if execution_source == "ssh_fallback" and (task_id or project_lease_path) and record_path.is_file():
            with record_path.open(encoding="utf-8") as handle:
                for line in handle:
                    try:
                        existing = json.loads(line)
                    except json.JSONDecodeError:
                        return {"status": "denied", "blockers": ["execution_record_invalid"]}
                    if not isinstance(existing, dict):
                        return {"status": "denied", "blockers": ["execution_record_invalid"]}
                    if existing.get("run_id") != record["run_id"]:
                        continue
                    if {**existing, "recorded_at": record["recorded_at"]} != record:
                        return {"status": "denied", "blockers": ["execution_record_run_id_conflict"]}
                    record = existing
                    reused = True
                    break
        if not reused:
            with record_path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    if not reused and bool(arguments.get("append_registry")):
        append_compute_registry(record)
    return {
        "status": "ok",
        "record_path": str(record_path),
        "ticket_root": str(root),
        "ticket_root_policy_id": ticket_root_policy_id,
        "record": record,
        **({"record_reused": reused} if task_id or project_lease_path else {}),
    }

