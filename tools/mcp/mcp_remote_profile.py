"""Current remote transport profile and audited capabilities."""
from __future__ import annotations

from chem_compute_ops.ssh_slurm_runner import SshSlurmTransportProfile
from chem_mcp_shared import (
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROFILE_ID,
    REMOTE_PROJECT_ROOT,
    REMOTE_TARGET_ALIASES,
    JsonDict,
    remote_project_root_for_target,
)
from mcp_operation_values import local_command_path as local_command_path
from mcp_operation_values import optional_string as optional_string
from mcp_runtime_inventory import DEFAULT_AUDIT_ROOT, local_tool_registry, read_audit_text


def remote_cluster_profile(arguments: JsonDict | None = None) -> JsonDict:
    arguments = arguments or {}
    requested_target = optional_string(arguments.get("target"))
    if requested_target == "default":
        effective_target = REMOTE_DEFAULT_TARGET
    else:
        effective_target = requested_target or REMOTE_DEFAULT_TARGET
    explicit_root = optional_string(arguments.get("remote_root"))
    configured_root, root_error = remote_project_root_for_target(effective_target, fallback_root=REMOTE_PROJECT_ROOT)
    effective_root = explicit_root or configured_root or ""
    if explicit_root:
        root_error = None
    if root_error:
        effective_root = ""
    if not effective_target or not effective_root:
        return {
            "status": "needs_configuration",
            "profile_id": REMOTE_PROFILE_ID,
            "default_target": effective_target or None,
            "remote_root": effective_root or None,
            "required_configuration": [
                "CHEM_REMOTE_SSH_TARGET or target",
                "CHEM_REMOTE_PROJECT_ROOTS or CHEM_REMOTE_PROJECT_ROOT",
            ],
            "configuration_error": root_error,
            "can_promote_to_success": False,
        }
    target_aliases = dict(REMOTE_TARGET_ALIASES)
    target_aliases["default"] = effective_target
    target_aliases[REMOTE_PROFILE_ID] = effective_target
    targets = list(dict.fromkeys([REMOTE_PROFILE_ID, effective_target]))
    audit_text = read_audit_text("cluster-yzw-audit.txt", max_chars=30000)
    scheduler = [
        cmd
        for cmd in [
            "sbatch",
            "squeue",
            "sstat",
            "sinfo",
            "sacct",
            "scontrol",
            "scancel",
            "qsub",
            "qstat",
            "qdel",
            "pbsnodes",
        ]
        if cmd in audit_text
    ]
    modules = [
        module
        for module in [
            "VASP/6.2.1",
            "VASP/5.4.4-jcpack",
            "VASPKIT/1.4.0",
            "vtstscripts/1029",
            "Gaussian/16.A03",
            "GROMACS/2022",
            "LAMMPS/2Jul2021",
            "CP2K/8.2-toolchain",
        ]
        if module in audit_text
    ]
    science_commands = [
        command
        for command in [
            "vasp_std",
            "vasp_gam",
            "vasp_ncl",
            "vaspkit",
            "g16",
            "gmx_mpi",
            "lmp_mpi",
            "cp2k.psmp",
            "bader",
            "ifermi",
            "btp2",
        ]
        if command in audit_text
    ]
    runner_transport_profile = SshSlurmTransportProfile(
        profile_id=f"{REMOTE_PROFILE_ID}.slurm",
        ssh_target=effective_target,
        remote_root=effective_root,
        ssh_executable=local_command_path("ssh"),
        allowed_commands=(
            "sbatch",
            "squeue",
            "sstat",
            "sacct",
            "tail",
            "sha256sum",
            "scancel",
        ),
        connect_timeout_seconds=15,
        command_timeout_seconds=120,
        source_profile_ref=f"mcp.remote_cluster_profile:{REMOTE_PROFILE_ID}",
    )
    return {
        "status": "ok",
        "profile_id": REMOTE_PROFILE_ID,
        "default_target": effective_target,
        "remote_root": effective_root,
        "targets": targets,
        "target_aliases": target_aliases,
        "audit_path": str(DEFAULT_AUDIT_ROOT / "cluster-yzw-audit.txt"),
        "scheduler_commands": scheduler,
        "module_hints": modules,
        "science_commands": science_commands,
        "runner_transport_profile": runner_transport_profile.model_dump(mode="json"),
        "legacy_refs": [
            r"vasp_calculDFT\automation\services\remote_vaspkit_smoke_service.py",
            r"vasp_calculDFT\automation\services\remote_backend_capability_probe_service.py",
            r"cas_md_automation\src\cas_md_automation\remote\slurm.py",
        ],
        "boundary": "remote profile is an audited developer/runtime profile, not product authorization or scientific success",
    }


def remote_transfer_profile() -> JsonDict:
    registry = local_tool_registry()
    transfer_tools = {
        tool_id: entry
        for tool_id, entry in registry.items()
        if tool_id in {"ssh", "scp", "sftp", "rsync", "rclone"}
        or str(entry.get("source")) == "chem-tools-bin"
    }
    return {
        "status": "ok",
        "default_target": REMOTE_DEFAULT_TARGET,
        "transfer_tools": transfer_tools,
        "boundary": "transfer commands move files only; artifact promotion still belongs to Chem Compute evidence/artifact contracts",
    }
