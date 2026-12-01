"""Existing scoped authorization and probe rules for remote operations."""

from __future__ import annotations

import json
import re
import shlex

from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    remote_project_root_for_target,
    remote_read_path_blocker,
)
from mcp_operation_values import (
    normalize_remote_target,
    optional_string,
    quote_linux,
    quote_linux_args,
)
from servers.authorization import validate_authorization_ticket_scope, validate_project_lease_scope

ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS = {"sbatch", "qsub"}


SHORT_SMOKE_PROBE_ARGV = {
    "hostname": ("hostname",),
    "whoami": ("whoami",),
}


def engine_specific_submit_required(*, entrypoint: str, requested_command: str) -> JsonDict:
    payload: JsonDict = {
        "status": "BLOCK",
        "failure_class": "engine_specific_submit_required",
        "blockers": ["engine_specific_submit_required"],
        "entrypoint": entrypoint,
        "requested_command": requested_command,
        "submission_performed": False,
        "resubmission_permitted": True,
        "can_promote_to_success": False,
        "side_effect_level": "P0_readonly",
    }
    normalized_command = requested_command.strip().lower()
    if normalized_command in ENGINE_SPECIFIC_SCHEDULER_SUBMIT_COMMANDS:
        payload["scheduler_command"] = normalized_command
    return payload


def shell_requests_scheduler_submit(command: str) -> bool:
    scheduler_literal = re.search(
        r"(^|[;&|()\s'\"`])(?:[^\s;&|()'\"`]+/)?(?:sbatch|qsub)(?=$|[;&|()\s'\"`])",
        command,
        flags=re.IGNORECASE,
    )
    dynamic_dispatch = re.search(
        r"(?:\$|`|(^|[;&|()\s])(?:[A-Za-z_][A-Za-z0-9_]*\s*=|eval\b|source\b|alias\b|function\b|(?:ba|da|k|z)?sh\b|csh\b|tcsh\b|\.\.?/[^\s;&|()]+\.(?:sh|bash|pbs|sbatch)\b))",
        command,
        flags=re.IGNORECASE,
    )
    return scheduler_literal is not None or dynamic_dispatch is not None


def generic_scheduler_submit_block(command_text: str, *, entrypoint: str) -> JsonDict | None:
    if not shell_requests_scheduler_submit(command_text):
        return None
    match = re.search(
        r"(^|[;&|()\s'\"`])(?:[^\s;&|()'\"`]+/)?(?P<command>sbatch|qsub)(?=$|[;&|()\s'\"`])",
        command_text,
        flags=re.IGNORECASE,
    )
    payload = engine_specific_submit_required(
        entrypoint=entrypoint,
        requested_command=command_text,
    )
    payload.update(
        {
            "scheduler_command": match.group("command").lower() if match else "dynamic",
            "remote_scheduler_mutation_executed": False,
            "command_preview": command_text,
        }
    )
    return payload


def classify_remote_shell_side_effect(command: str) -> str:
    lowered = command.lower()
    if re.search(r"(^|[;&|()\s])(?:sbatch|scancel|qsub|qdel)\b", lowered):
        return "P5_remote_scheduler_write"
    if re.search(r"(^|[;&|()\s])scontrol\s+update\b", lowered):
        return "P5_remote_scheduler_write"
    if re.search(r"(^|[;&|()\s])(?:rm|mv|cp|rsync|scp|mkdir|touch|cat\s*>)\b", lowered):
        return "P4_remote_file_write"
    return "P3_remote_shell"


def canonical_remote_mutation_command(action: str, **bindings: object) -> str:
    encoded = [
        f"{name}={json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(',', ':'))}"
        for name, value in bindings.items()
    ]
    return " ".join([action, *encoded])


def admit_remote_mutation(
    arguments: JsonDict,
    *,
    action: str,
    command_candidate: str,
    target: str,
    remote_paths: list[str],
    timeout_seconds: int,
    side_effect_level: str,
    expected_artifacts: list[str] | None = None,
) -> tuple[JsonDict | None, JsonDict]:
    namespace_paths = [str(path).strip() for path in remote_paths if str(path).strip()]
    namespace_blockers: list[str] = []
    if not namespace_paths:
        namespace_blockers.append("authorization_remote_namespace_required")
    is_remote = str(arguments.get("backend") or "remote").strip().lower() != "local"
    if is_remote:
        configured_root, root_error = remote_project_root_for_target(
            target,
            fallback_root=REMOTE_PROJECT_ROOT,
        )
        remote_root = optional_string(arguments.get("remote_root")) or configured_root
        if not remote_root:
            namespace_blockers.append(root_error or "remote_root_not_configured")
        for path in namespace_paths:
            blocker = (
                remote_read_path_blocker(path, remote_root=remote_root) if remote_root else None
            )
            if blocker:
                namespace_blockers.append(blocker)
    if namespace_blockers:
        blocked = {
            "status": "BLOCK",
            "failure_class": "remote_namespace_required",
            "blockers": sorted(set(namespace_blockers)),
            "action": action,
            "remote_paths": namespace_paths,
            "side_effect_level": side_effect_level,
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
        return blocked, {"status": "denied", "blockers": blocked["blockers"]}
    project_operation = optional_string(arguments.get("project_operation"))
    project_lease_path = optional_string(arguments.get("project_lease_path"))
    project_engine = optional_string(arguments.get("project_engine"))
    project_lease_actions = {
        "remote_pack",
        "remote_collect_vasp_artifacts",
        "remote_collect_gaussian_outputs",
        "remote_scheduler:scancel",
        "remote_scheduler:qdel",
    }
    if project_lease_path and project_operation and action in project_lease_actions:
        raw_resources = arguments.get("resources")
        resources = dict(raw_resources) if isinstance(raw_resources, dict) else {}
        authorization = validate_project_lease_scope(
            arguments,
            target=target,
            engine=project_engine
            or ("gaussian" if "gaussian" in action else "vasp" if "vasp" in action else "md"),
            operation=project_operation,
            remote_paths=remote_paths,
            resources=resources,
        )
        requested_lease_id = optional_string(arguments.get("lease_id"))
        if requested_lease_id and requested_lease_id != optional_string(
            authorization.get("lease_id")
        ):
            authorization = {
                **authorization,
                "status": "denied",
                "blockers": ["project_lease_identity_mismatch"],
            }
    else:
        token = optional_string(arguments.get("authorization_ticket"))
        ticket_path = optional_string(arguments.get("authorization_ticket_path"))
        if token:
            authorization = {
                "status": "missing",
                "mode": "inline_rejected",
                "blockers": ["authorization_ticket_path_required"],
            }
        elif not ticket_path:
            authorization = {
                "status": "missing",
                "mode": "file",
                "blockers": ["authorization_ticket_required"],
            }
        else:
            raw_resources = arguments.get("resources")
            resources = dict(raw_resources) if isinstance(raw_resources, dict) else {}
            resources["walltime"] = seconds_to_walltime(timeout_seconds)
            authorization = validate_authorization_ticket_scope(
                ticket_path=ticket_path,
                command_candidates=[command_candidate],
                target=target,
                remote_paths=remote_paths,
                resources=resources,
                expected_artifacts=expected_artifacts or [],
                require_exact_command=True,
                require_remote_namespace=True,
            )
    if authorization.get("status") == "authorized":
        return None, authorization
    return {
        "status": "BLOCK",
        "failure_class": "authorization_required",
        "blockers": list(authorization.get("blockers") or ["authorization_ticket_required"]),
        "authorization": authorization,
        "action": action,
        "command_candidate": command_candidate,
        "side_effect_level": side_effect_level,
        "can_promote_to_success": False,
    }, authorization


def exact_remote_command_authorization_block(
    arguments: JsonDict,
    *,
    command_candidate: str,
    target: str,
    remote_paths: list[str],
    timeout_seconds: int,
    side_effect_level: str,
) -> JsonDict | None:
    block, _authorization = admit_remote_mutation(
        arguments,
        action=command_candidate.split(" ", 1)[0],
        command_candidate=command_candidate,
        target=target,
        remote_paths=remote_paths,
        timeout_seconds=timeout_seconds,
        side_effect_level=side_effect_level,
    )
    return block


REMOTE_GENERIC_NO_ARGUMENT_PROBES = {
    "free",
    "hostname",
    "id",
    "pwd",
    "sacct",
    "sinfo",
    "squeue",
    "true",
    "uname",
    "uptime",
    "whoami",
}


def remote_generic_probe_admission_block(
    *, workdir: str | None, argv: list[str], remote_root: str | None = None
) -> JsonDict | None:
    if not remote_generic_probe_argv_allowed(argv):
        return remote_generic_probe_policy_denial()
    if workdir:
        path_blocker = remote_read_path_blocker(
            workdir,
            remote_root=remote_root or REMOTE_PROJECT_ROOT,
        )
        if path_blocker:
            return remote_generic_probe_policy_denial(path_blocker)
    return None


def build_bounded_remote_probe_command(argv: list[str]) -> str:
    """Build a root-independent probe that still resolves only trusted system binaries."""

    return build_guarded_remote_probe_command(workdir=None, argv=argv)


def remote_generic_probe_argv(command: str) -> list[str] | None:
    if re.search(r"[;&|()<>`$\r\n]", command):
        return None
    try:
        argv = shlex.split(command, posix=True)
    except ValueError:
        return None
    return argv or None


def remote_generic_probe_argv_allowed(argv: list[str]) -> bool:
    if not argv:
        return False
    executable = argv[0]
    if any(separator in executable for separator in ("/", "\\", ".")):
        return False
    args = argv[1:]
    if executable in {"echo", "printf"}:
        return True
    if executable == "date":
        format_count = sum(1 for arg in args if arg.startswith("+") and len(arg) > 1)
        return (
            bool(args)
            and format_count <= 1
            and all(
                arg in {"-u", "--utc", "--universal"} or (arg.startswith("+") and len(arg) > 1)
                for arg in args
            )
        )
    return executable in REMOTE_GENERIC_NO_ARGUMENT_PROBES and not args


def build_guarded_remote_probe_command(
    *, workdir: str | None, argv: list[str], remote_root: str = REMOTE_PROJECT_ROOT
) -> str:
    if not remote_generic_probe_argv_allowed(argv):
        raise ValueError("remote probe command is outside the read-only allowlist")
    argument_offset = 3 if workdir else 1
    command_args = [remote_root, workdir, *argv] if workdir else list(argv)
    script_lines = [
        "set -eu",
        "PATH=/usr/bin:/bin:/usr/sbin:/sbin",
        "export PATH",
        "probe_block() {",
        '  printf "__CHEM_REMOTE_PROBE_BLOCK__|%s\\n" "$1" >&2',
        '  exit "$2"',
        "}",
    ]
    if workdir:
        script_lines.extend(
            [
                'resolved_root=$(readlink -f -- "$1") || probe_block root_unresolved 64',
                '[ -d "$resolved_root" ] || probe_block root_not_directory 65',
                'resolved_workdir=$(readlink -f -- "$2") || probe_block workdir_unresolved 66',
                '[ -d "$resolved_workdir" ] || probe_block workdir_not_directory 67',
                'case "$resolved_workdir" in',
                '  "$resolved_root"|"$resolved_root"/*) ;;',
                "  *) probe_block workdir_outside_configured_root 68 ;;",
                "esac",
            ]
        )
    script_lines.extend(
        [
            f'requested_executable="${argument_offset}"',
            'executable_candidate=$(command -v "$requested_executable" 2>/dev/null || true)',
            'case "$executable_candidate" in',
            "  /*) ;;",
            "  *)",
            "    executable_candidate=",
            "    for trusted_dir in /usr/bin /bin /usr/sbin /sbin; do",
            '      if [ -f "$trusted_dir/$requested_executable" ] && [ -x "$trusted_dir/$requested_executable" ]; then',
            '        executable_candidate="$trusted_dir/$requested_executable"',
            "        break",
            "      fi",
            "    done",
            "    ;;",
            "esac",
            '[ -n "$executable_candidate" ] || probe_block executable_unresolved 69',
            'resolved_executable=$(readlink -f -- "$executable_candidate") || probe_block executable_unresolved 69',
            'case "$resolved_executable" in',
            "  /usr/bin/*|/bin/*|/usr/sbin/*|/sbin/*) ;;",
            "  *) probe_block executable_outside_trusted_system_path 70 ;;",
            "esac",
            'case "$resolved_executable" in',
            '  */"$requested_executable") ;;',
            "  *) probe_block executable_basename_mismatch 71 ;;",
            "esac",
            f"shift {argument_offset}",
            'case "$requested_executable" in',
            "  echo|printf) ;;",
            "  date)",
            '    [ "$#" -gt 0 ] || probe_block argument_policy_mismatch 72',
            "    date_format_count=0",
            '    for argument in "$@"; do',
            '      case "$argument" in',
            "        -u|--utc|--universal) ;;",
            "        +?*)",
            "          date_format_count=$((date_format_count + 1))",
            '          [ "$date_format_count" -le 1 ] || probe_block argument_policy_mismatch 72',
            "          ;;",
            "        *) probe_block argument_policy_mismatch 72 ;;",
            "      esac",
            "    done",
            "    ;;",
            "  free|hostname|id|pwd|sacct|sinfo|squeue|true|uname|uptime|whoami)",
            '    [ "$#" -eq 0 ] || probe_block argument_policy_mismatch 72',
            "    ;;",
            "  *) probe_block executable_policy_mismatch 72 ;;",
            "esac",
        ]
    )
    if workdir:
        script_lines.append('cd -- "$resolved_workdir" || probe_block workdir_cd_failed 73')
    script_lines.append('exec "$resolved_executable" "$@" || probe_block executable_exec_failed 74')
    script = "\n".join(script_lines)
    return "/bin/bash -lc " + quote_linux(script) + " -- " + quote_linux_args(command_args)


def remote_generic_probe_policy_denial(
    blocker: str = "dedicated_remote_tool_required",
) -> JsonDict:
    next_step = {
        "dedicated_remote_tool_required": (
            "Use chem_compute_list_tools for the remote-cluster server, then call the matching "
            "dedicated remote tool directly; do not retry this operation through chem_compute_call_tool."
        ),
        "remote_root_not_configured": (
            "Pass the exact absolute remote_root already authorized for this project and target; "
            "the MCP will not infer a cluster path."
        ),
    }.get(blocker, "Correct the reported remote path or policy input, then retry with the dedicated tool.")
    return {
        "status": "BLOCK",
        "failure_class": "remote_command_policy",
        "blockers": [blocker],
        "next_step": next_step,
        "can_promote_to_success": False,
    }


def seconds_to_walltime(seconds: int) -> str:
    hours, remainder = divmod(max(0, seconds), 3600)
    minutes, seconds_part = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d}"


def validate_remote_authorization(arguments: JsonDict, *, action: str) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "action": action,
            "blockers": ["authorization_ticket_path_required"],
        }
    if ticket_path:
        remote_workdir = optional_string(arguments.get("remote_workdir"))
        remote_path = optional_string(arguments.get("remote_path"))
        workdir = optional_string(arguments.get("workdir"))
        command_candidates = [action]
        if remote_workdir:
            command_candidates.append(f"{action} remote_workdir={remote_workdir}")
        if remote_path:
            command_candidates.append(f"{action} remote_path={remote_path}")
        if workdir:
            command_candidates.append(f"{action} workdir={workdir}")
        artifact_names = [str(name) for name in arguments.get("artifact_names") or []]
        if action == "collect_vasp_artifacts" and artifact_names:
            command_candidates.append(
                f"{action} remote_workdir={remote_workdir} artifacts={','.join(artifact_names)}"
            )
        if action == "stage_vasp_input_bundle":
            artifact_names = artifact_names or ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
        authorization = validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=command_candidates,
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_paths=[
                path_value
                for path_value in [
                    remote_workdir,
                    remote_path,
                    workdir,
                    optional_string(arguments.get("remote_temp_dir")),
                ]
                if path_value
            ],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=artifact_names,
            require_remote_namespace=remote_action_requires_namespace(action),
        )
        return {**authorization, "action": action}
    return {"status": "missing", "action": action}


def remote_action_requires_namespace(action: str) -> bool:
    lowered = action.lower()
    return any(
        marker in lowered
        for marker in (
            "submit",
            "stage",
            "cancel",
            "cleanup",
            "collect",
            "rerun",
            "rehome",
            "materialize",
            "transfer",
            "resume",
        )
    )


def remote_authorization_block(
    arguments: JsonDict, *, action: str, side_effect_level: str
) -> JsonDict | None:
    if not side_effect_level.startswith(("P4", "P5")):
        return None
    authorization = validate_remote_authorization(arguments, action=action)
    if authorization.get("status") == "authorized":
        return None
    blockers = list(authorization.get("blockers") or [])
    if not blockers:
        blockers.append("authorization_ticket_required")
    return {
        "status": "BLOCK",
        "failure_class": "authorization_required",
        "blockers": blockers,
        "authorization": authorization,
        "action": action,
        "side_effect_level": side_effect_level,
        "can_promote_to_success": False,
    }


def remote_policy_block(*, failure_class: str, blocker: str, **details: object) -> JsonDict:
    return {
        "status": "BLOCK",
        "failure_class": failure_class,
        "blockers": [blocker],
        **details,
        "can_promote_to_success": False,
    }
