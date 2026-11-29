"""Remote shell and probe execution with explicit executor ports."""

from __future__ import annotations

import json
from pathlib import Path

from chem_mcp_shared import REMOTE_PROJECT_ROOT, JsonDict, remote_project_root_for_target
from mcp_operation_values import (
    classify_tool_side_effect,
    normalize_remote_target,
    optional_string,
    quote_linux,
    quote_linux_args,
)
from mcp_remote_admission import (
    SHORT_SMOKE_PROBE_ARGV,
    admit_remote_mutation,
    build_bounded_remote_probe_command,
    build_guarded_remote_probe_command,
    canonical_remote_mutation_command,
    classify_remote_shell_side_effect,
    engine_specific_submit_required,
    exact_remote_command_authorization_block,
    remote_generic_probe_admission_block,
    remote_generic_probe_policy_denial,
    remote_policy_block,
    shell_requests_scheduler_submit,
)


def remote_run_command(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    executable = str(arguments["executable"])
    args = [str(arg) for arg in arguments.get("args") or []]
    argv = [executable, *args]
    workdir = optional_string(arguments.get("workdir"))
    if arguments.get("expected_outputs"):
        return remote_generic_probe_policy_denial("remote_probe_outputs_not_supported")
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    requested_target = optional_string(arguments.get("target"))
    if requested_target and (
        requested_target.startswith("-")
        or any(character.isspace() or ord(character) < 32 for character in requested_target)
    ):
        return {
            "status": "BLOCK",
            "failure_class": "remote_target_invalid",
            "blockers": ["remote_target_must_be_a_single_ssh_destination"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    try:
        target = normalize_remote_target(requested_target)
    except ValueError:
        return {
            "status": "BLOCK",
            "failure_class": "remote_target_not_configured",
            "blockers": ["remote_target_not_configured"],
            "required_configuration": [
                "Set CHEM_REMOTE_SSH_TARGET or pass a target listed by remote_targets"
            ],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    if target.startswith("-") or any(
        character.isspace() or ord(character) < 32 for character in target
    ):
        return {
            "status": "BLOCK",
            "failure_class": "remote_target_invalid",
            "blockers": ["remote_target_must_be_a_single_ssh_destination"],
            "side_effects_executed": False,
            "can_promote_to_success": False,
        }
    configured_root, root_error = remote_project_root_for_target(
        target,
        fallback_root=REMOTE_PROJECT_ROOT,
    )
    remote_root = optional_string(arguments.get("remote_root")) or configured_root
    if workdir and not remote_root:
        return remote_generic_probe_policy_denial(root_error or "remote_root_not_configured")
    policy_block = remote_generic_probe_admission_block(
        workdir=workdir,
        argv=argv,
        remote_root=remote_root,
    )
    if policy_block:
        return policy_block
    side_effect_level = "P3_remote_probe"
    remote_command = (
        build_guarded_remote_probe_command(
            workdir=workdir, argv=argv, remote_root=remote_root or REMOTE_PROJECT_ROOT
        )
        if workdir
        else build_bounded_remote_probe_command(argv)
    )
    return remote_executor(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id=Path(executable).name,
        side_effect_level=side_effect_level,
    )


def remote_run_shell(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    command = str(arguments["command"])
    if shell_requests_scheduler_submit(command):
        return engine_specific_submit_required(
            entrypoint="remote_run_shell",
            requested_command=command,
        )
    workdir = optional_string(arguments.get("workdir"))
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    expected_outputs = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    side_effect_level = classify_remote_shell_side_effect(command)
    if not workdir:
        return remote_policy_block(
            failure_class="remote_path_policy",
            blocker="remote_workdir_required",
        )
    candidate = canonical_remote_mutation_command(
        "remote_run_shell",
        command=command,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_outputs,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_run_shell",
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_outputs,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    return remote_executor(
        target=target,
        remote_command=command,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id="remote-shell",
        side_effect_level=side_effect_level,
    )


def remote_run_with_modules(arguments: JsonDict, *, process_executor, remote_executor) -> JsonDict:
    modules = [str(module) for module in arguments.get("modules") or []]
    executable = str(arguments["executable"])
    args = [str(arg) for arg in arguments.get("args") or []]
    if shell_requests_scheduler_submit(" ".join([executable, *args])):
        return engine_specific_submit_required(
            entrypoint="remote_run_with_modules",
            requested_command=executable,
        )
    workdir = str(arguments["workdir"])
    timeout_seconds = int(arguments.get("timeout_seconds") or 120)
    expected_outputs = [str(path) for path in arguments.get("expected_outputs") or []]
    resources = dict(arguments.get("resources") or {})
    target = normalize_remote_target(optional_string(arguments.get("target")))
    side_effect_level = classify_tool_side_effect(executable)
    candidate = canonical_remote_mutation_command(
        "remote_run_with_modules",
        modules=modules,
        executable=executable,
        args=args,
        workdir=workdir,
        timeout_seconds=timeout_seconds,
        resources=resources,
        expected_artifacts=expected_outputs,
    )
    block, _authorization = admit_remote_mutation(
        arguments,
        action="remote_run_with_modules",
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        expected_artifacts=expected_outputs,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    lines = ["set -e"]
    lines.append(f"cd {quote_linux(workdir)}")
    for module in modules:
        lines.append(f"module load {quote_linux(module)}")
    lines.append(quote_linux_args([executable, *args]))
    remote_command = "bash -lc " + quote_linux("\n".join(lines))
    return remote_executor(
        target=target,
        remote_command=remote_command,
        timeout_seconds=timeout_seconds,
        expected_outputs=expected_outputs,
        tool_id=Path(executable).name,
        side_effect_level=side_effect_level,
    )


def remote_submit_short_smoke_job(
    arguments: JsonDict, *, process_executor, remote_executor
) -> JsonDict:
    backend = str(arguments.get("backend") or "remote").lower()
    workdir = str(arguments["workdir"])
    command = str(arguments.get("command") or "hostname")
    probe_argv = SHORT_SMOKE_PROBE_ARGV.get(command)
    if probe_argv is None:
        return remote_generic_probe_policy_denial("short_smoke_probe_not_allowed")
    if backend == "local":
        return process_executor(
            command=list(probe_argv),
            workdir=workdir,
            timeout_seconds=int(arguments.get("timeout_seconds") or 60),
            expected_outputs=[],
            tool_id="local-short-smoke",
            env_id="local",
            side_effect_level="P2_local_process",
            qualification_boundary="short smoke command result only",
        )
    timeout_seconds = int(arguments.get("timeout_seconds") or 60)
    target = normalize_remote_target(optional_string(arguments.get("target")))
    configured_root, root_error = remote_project_root_for_target(
        target,
        fallback_root=REMOTE_PROJECT_ROOT,
    )
    remote_root = optional_string(arguments.get("remote_root")) or configured_root
    if not remote_root:
        return remote_generic_probe_policy_denial(root_error or "remote_root_not_configured")
    policy_block = remote_generic_probe_admission_block(
        workdir=workdir,
        argv=list(probe_argv),
        remote_root=remote_root,
    )
    if policy_block:
        return policy_block
    side_effect_level = "P3_remote_probe"
    candidate = (
        "remote_submit_short_smoke_job backend=remote "
        f"command={json.dumps(command, separators=(',', ':'))} "
        f"workdir={workdir} side_effect={side_effect_level}"
    )
    block = exact_remote_command_authorization_block(
        arguments,
        command_candidate=candidate,
        target=target,
        remote_paths=[workdir],
        timeout_seconds=timeout_seconds,
        side_effect_level=side_effect_level,
    )
    if block:
        return block
    return remote_executor(
        target=target,
        remote_command=build_guarded_remote_probe_command(
            workdir=workdir,
            argv=list(probe_argv),
            remote_root=remote_root,
        ),
        timeout_seconds=timeout_seconds,
        expected_outputs=[],
        tool_id="remote-short-smoke",
        side_effect_level="P3_remote_probe",
    )
