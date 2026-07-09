from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import yaml
from chem_mcp_shared import (
    PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    object_schema,
    optional_string,
)

DEFAULT_TICKET_ROOT = PROJECT_ROOT / "examples" / "compute_authorizations"
COMPUTE_RUN_REGISTRY = PROJECT_ROOT / "docs" / "execution" / "COMPUTE_RUN_REGISTRY.md"


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="authorization_profile",
            description="Return authorization ticket locations and policy defaults.",
            input_schema=object_schema({}),
            handler=authorization_profile,
        ),
        ToolSpec(
            name="authorization_create_ticket",
            description="Create a compute authorization ticket YAML file.",
            input_schema=object_schema(
                {
                    "ticket_id": {"type": "string"},
                    "ticket_root": {"type": "string"},
                    "purpose": {"type": "string"},
                    "operator": {"type": "string"},
                    "target": {"type": "string"},
                    "resource_budget": {"type": "string"},
                    "walltime_budget": {"type": "string"},
                    "allowed_commands": {"type": "array", "items": {"type": "string"}},
                    "expected_artifacts": {"type": "array", "items": {"type": "string"}},
                    "stop_condition": {"type": "string"},
                    "ttl_seconds": {"type": "integer", "minimum": 1, "maximum": 604800},
                },
                required=[
                    "purpose",
                    "operator",
                    "target",
                    "resource_budget",
                    "walltime_budget",
                    "allowed_commands",
                    "stop_condition",
                ],
            ),
            handler=authorization_create_ticket,
        ),
        ToolSpec(
            name="authorization_check_ticket",
            description="Check whether a command is allowed by an authorization ticket.",
            input_schema=object_schema(
                {
                    "ticket_path": {"type": "string"},
                    "ticket_id": {"type": "string"},
                    "ticket_root": {"type": "string"},
                    "command": {"type": "string"},
                    "target": {"type": "string"},
                }
            ),
            handler=authorization_check_ticket,
        ),
        ToolSpec(
            name="authorization_side_effect_preview",
            description="Classify command side-effect level before execution.",
            input_schema=object_schema(
                {
                    "command": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                },
                required=["command"],
            ),
            handler=authorization_side_effect_preview,
        ),
        ToolSpec(
            name="authorization_record_execution",
            description="Append an execution result record next to the ticket and optionally to the run registry.",
            input_schema=object_schema(
                {
                    "ticket_path": {"type": "string"},
                    "run_id": {"type": "string"},
                    "command": {"type": "string"},
                    "status": {"type": "string"},
                    "job_id": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "return_code": {"type": "integer"},
                    "stdout_summary": {"type": "string"},
                    "stderr_summary": {"type": "string"},
                    "artifact_ids": {"type": "array", "items": {"type": "string"}},
                    "outcome_summary": {"type": "string"},
                    "resource_usage_summary": {"type": "string"},
                    "qualification_status": {"type": "string"},
                    "append_registry": {"type": "boolean"},
                },
                required=["ticket_path", "run_id", "command", "status"],
            ),
            handler=authorization_record_execution,
        ),
    ]


def authorization_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "ticket_root": str(DEFAULT_TICKET_ROOT),
        "ticket_root_exists": DEFAULT_TICKET_ROOT.exists(),
        "compute_run_registry": str(COMPUTE_RUN_REGISTRY),
        "compute_run_registry_exists": COMPUTE_RUN_REGISTRY.exists(),
        "required_fields": [
            "purpose",
            "operator",
            "target",
            "resource_budget",
            "walltime_budget",
            "allowed_commands",
            "expected_artifacts",
            "stop_condition",
            "created_at",
            "expires_at",
        ],
    }


def authorization_create_ticket(arguments: JsonDict) -> JsonDict:
    root = Path(str(arguments.get("ticket_root") or DEFAULT_TICKET_ROOT)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    ticket_id = optional_string(arguments.get("ticket_id")) or "auth." + datetime.now(UTC).strftime(
        "%Y%m%d%H%M%S"
    )
    created_at = datetime.now(UTC)
    expires_at = created_at + timedelta(seconds=int(arguments.get("ttl_seconds") or 3600))
    ticket = {
        "authorization_id": ticket_id,
        "purpose": str(arguments["purpose"]),
        "operator": str(arguments["operator"]),
        "target": str(arguments["target"]),
        "resource_budget": str(arguments["resource_budget"]),
        "walltime_budget": str(arguments["walltime_budget"]),
        "allowed_commands": [str(command) for command in arguments["allowed_commands"]],
        "expected_artifacts": [str(item) for item in arguments.get("expected_artifacts") or []],
        "stop_condition": str(arguments["stop_condition"]),
        "created_at": created_at.isoformat().replace("+00:00", "Z"),
        "expires_at": expires_at.isoformat().replace("+00:00", "Z"),
    }
    path = root / f"{safe_filename(ticket_id)}.yaml"
    path.write_text(yaml.safe_dump(ticket, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return {"status": "ok", "ticket_id": ticket_id, "ticket_path": str(path), "ticket": ticket}


def authorization_check_ticket(arguments: JsonDict) -> JsonDict:
    path = resolve_ticket(arguments)
    ticket = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    now = datetime.now(UTC)
    expires_at = parse_timestamp(str(ticket.get("expires_at", "")))
    command = str(arguments.get("command") or "")
    target = optional_string(arguments.get("target"))
    allowed_commands = [str(item) for item in ticket.get("allowed_commands") or []]
    allowed = command_allowed(command, allowed_commands) if command else True
    target_allowed = not target or str(ticket.get("target")) in {target, "any", "*"}
    expired = expires_at is not None and now > expires_at
    status = "authorized" if allowed and target_allowed and not expired else "denied"
    return {
        "status": status,
        "ticket_path": str(path),
        "authorization_id": ticket.get("authorization_id"),
        "command": command,
        "command_allowed": allowed,
        "target_allowed": target_allowed,
        "expired": expired,
        "side_effect": classify_side_effect(command),
    }


def authorization_side_effect_preview(arguments: JsonDict) -> JsonDict:
    command = str(arguments["command"])
    return {
        "status": "ok",
        "command": command,
        "target": optional_string(arguments.get("target")),
        "backend": optional_string(arguments.get("backend")),
        "side_effect_level": classify_side_effect(command),
    }


def authorization_record_execution(arguments: JsonDict) -> JsonDict:
    ticket_path = Path(str(arguments["ticket_path"])).resolve()
    if not ticket_path.exists():
        raise FileNotFoundError(str(ticket_path))
    record = {
        "run_id": str(arguments["run_id"]),
        "ticket_path": str(ticket_path),
        "command": str(arguments["command"]),
        "status": str(arguments["status"]),
        "job_id": optional_string(arguments.get("job_id")),
        "job_ids": [str(item) for item in arguments.get("job_ids") or []],
        "return_code": arguments.get("return_code"),
        "stdout_summary": optional_string(arguments.get("stdout_summary")),
        "stderr_summary": optional_string(arguments.get("stderr_summary")),
        "artifact_ids": [str(item) for item in arguments.get("artifact_ids") or []],
        "outcome_summary": optional_string(arguments.get("outcome_summary")),
        "resource_usage_summary": optional_string(arguments.get("resource_usage_summary")),
        "qualification_status": optional_string(arguments.get("qualification_status")),
        "recorded_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
    }
    record_path = ticket_path.with_suffix(".execution.jsonl")
    with record_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    if bool(arguments.get("append_registry")):
        append_compute_registry(record)
    return {"status": "ok", "record_path": str(record_path), "record": record}


def resolve_ticket(arguments: JsonDict) -> Path:
    if path := optional_string(arguments.get("ticket_path")):
        candidate = Path(path).resolve()
    else:
        root = Path(str(arguments.get("ticket_root") or DEFAULT_TICKET_ROOT)).resolve()
        ticket_id = str(arguments["ticket_id"])
        candidate = root / f"{safe_filename(ticket_id)}.yaml"
    if not candidate.exists():
        raise FileNotFoundError(str(candidate))
    return candidate


def command_allowed(command: str, allowed_commands: list[str]) -> bool:
    normalized = " ".join(command.split())
    for allowed in allowed_commands:
        allowed_normalized = " ".join(allowed.split())
        if allowed_normalized == "*" or normalized == allowed_normalized:
            return True
        if allowed_normalized.endswith("*") and normalized.startswith(
            allowed_normalized[:-1].rstrip()
        ):
            return True
    return False


def classify_side_effect(command: str) -> str:
    lower = command.lower()
    if any(word in lower for word in ["rm -rf", "drop table", "scancel", "qdel"]):
        return "P5_dangerous_requires_explicit_text"
    if any(word in lower for word in ["sbatch", "qsub", "vasp_std", "g16", "gmx", "lmp"]):
        return "P4_real_compute_or_scheduler_submit"
    if any(word in lower for word in ["ssh", "scp", "sftp", "rsync", "squeue", "sinfo", "module "]):
        return "P3_remote_or_transfer"
    if any(word in lower for word in ["pytest", "ruff", "compileall", "python", "git"]):
        return "P1_local_process"
    return "P2_local_or_unknown"


def parse_timestamp(text: str) -> datetime | None:
    if not text:
        return None
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


def safe_filename(value: str) -> str:
    return "".join(char if char.isalnum() or char in "._-" else "_" for char in value)


def append_compute_registry(record: JsonDict) -> None:
    line = (
        f"| {record['run_id']} | {Path(record['ticket_path']).stem} | mcp.authorization | "
        f"| {record['command']} | {record['recorded_at']} | {record['recorded_at']} | "
        f"{record['status']} | {','.join(record['artifact_ids'])} | MCP recorded execution |\n"
    )
    with COMPUTE_RUN_REGISTRY.open("a", encoding="utf-8") as handle:
        handle.write(line)
