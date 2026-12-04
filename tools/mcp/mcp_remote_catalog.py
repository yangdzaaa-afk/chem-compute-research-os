"""Remote command and transfer tool declarations with explicit host bindings."""
from __future__ import annotations

from typing import Any

from chem_compute_core.monitor_snapshot import MonitorSnapshotReceipt
from chem_mcp_shared import ToolSpec
from cluster_jobsub import JOBSUB_TOOL_PROPERTIES, remote_jobsub
from mcp_schemas import gaussian_submit_resources_schema as gaussian_submit_resources_schema
from mcp_schemas import object_schema as object_schema
from servers.remote_monitor_snapshot import MONITOR_MAX_JOB_IDS, MONITOR_MAX_WORKDIRS


def remote_cluster_tools(_handlers: dict[str, Any]) -> list[ToolSpec]:
    specs = [
        *cluster_and_command_tools(_handlers),
        *scheduler_observation_tools(_handlers),
        *gaussian_execution_tools(_handlers),
        *engine_collection_tools(_handlers),
    ]
    return _handlers['remote_cluster_backend_contract'](specs)


def cluster_and_command_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="remote_jobsub",
            description="Use the cluster's live jobsub command for its full software/version catalog, help, native menu batch answers, script preview, generation, and Slurm submission. Software and variant IDs are discovered at runtime. generate and submit reuse project authorization and preserve the generated .slurm, do.pbs and jobsub.log. submit requires input_hashes and returns the Slurm job ID.",
            input_schema=object_schema(JOBSUB_TOOL_PROPERTIES, required=["target", "action"]),
            handler=remote_jobsub,
        ),
        ToolSpec(
            name="remote_cluster_profile",
            description="Return the audited remote cluster profile, scheduler, modules, and science command hints.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                }
            ),
            handler=_handlers['remote_cluster_profile'],
        ),
        ToolSpec(
            name="remote_targets",
            description="Return the configured remote target and concrete SSH config aliases. Pass a listed alias as target when no default is configured.",
            input_schema=object_schema({}),
            handler=_handlers['remote_cluster_tool_handler']("remote_targets"),
        ),
        ToolSpec(
            name="remote_run_command",
            description="Run a bounded read-only probe through SSH. The built-in command allowlist does not need a ticket or project root; workdir is optional and is root-checked when supplied.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "executable": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["executable"],
            ),
            handler=_handlers['remote_run_command'],
        ),
        ToolSpec(
            name="remote_run_shell",
            description="Run a remote shell command through SSH for module, queue, and log operations.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "command": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["command", "workdir"],
            ),
            handler=_handlers['remote_run_shell'],
        ),
        ToolSpec(
            name="remote_run_with_modules",
            description="Load remote environment modules and run a command in one SSH shell.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "modules": {"type": "array", "items": {"type": "string"}},
                    "executable": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["executable", "workdir"],
            ),
            handler=_handlers['remote_run_with_modules'],
        ),
        ToolSpec(
            name="remote_scheduler",
            description="Run audited scheduler observation or cancellation commands. Read-only Slurm sstat accepts one job or step ID and returns structured resource metrics. Generic sbatch/qsub submission is blocked and must use an engine submission service.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scheduler_command": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["scheduler_command"],
            ),
            handler=_handlers['remote_scheduler'],
        ),
    ]


def scheduler_observation_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="remote_slurm_queue",
            description="Return a stable parsed Slurm queue view for project/user filtering.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "project_filter": {"type": "string"},
                    "engine": {"type": "string"},
                    "job_name_prefix": {"type": "string"},
                    "workdir_prefix": {"type": "string"},
                    "user": {"type": "string"},
                    "states": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                    "scheduler_stdout": {"type": "string"},
                    "scheduler_match_count": {"type": "integer", "minimum": 0},
                },
            ),
            handler=_handlers['remote_cluster_tool_handler']("remote_slurm_queue"),
        ),
        ToolSpec(
            name="remote_node_status",
            description="Return a stable parsed Slurm node status view.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "nodes": {"type": "array", "items": {"type": "string"}},
                    "dedupe": {"type": "boolean"},
                    "full_node_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                    "fixture_partition_stdout": {"type": "string"},
                },
            ),
            handler=_handlers['remote_cluster_tool_handler']("remote_node_status"),
        ),
        ToolSpec(
            name="remote_job_detail",
            description="Return parsed scheduler job details for one or more Slurm job IDs.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_sacct": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                },
                required=["job_ids"],
            ),
            handler=_handlers['remote_cluster_tool_handler']("remote_job_detail"),
        ),
        ToolSpec(
            name="remote_project_tree",
            description="List a bounded local or remote project directory tree for task discovery.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "project_root": {"type": "string"},
                    "max_depth": {"type": "integer", "minimum": 0, "maximum": 8},
                    "max_entries": {"type": "integer", "minimum": 1, "maximum": 2000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["project_root"],
            ),
            handler=_handlers['remote_cluster_tool_handler']("remote_project_tree"),
        ),
        ToolSpec(
            name="remote_vasp_progress",
            description="Summarize bounded OUTCAR/OSZICAR/vasp.err progress for local or remote VASP workdirs.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "workdirs": {"type": "array", "items": {"type": "string"}},
                    "lines": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 500,
                        "default": 32,
                    },
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                },
                required=["workdirs"],
            ),
            handler=_handlers['remote_cluster_tool_handler']("remote_vasp_progress"),
        ),
        ToolSpec(
            name="remote_vasp_monitor_snapshot",
            description=(
                "Return one coherent bounded Slurm/VASP monitor observation with a single "
                "client timestamp and transport receipt. All batches share one deadline; "
                "completed evidence is retained with per-workdir timeout and failure results."
            ),
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "maxItems": MONITOR_MAX_JOB_IDS,
                        "uniqueItems": True,
                    },
                    "workdirs": {
                        "type": "array",
                        "items": {"type": "string", "minLength": 1},
                        "maxItems": MONITOR_MAX_WORKDIRS,
                        "uniqueItems": True,
                    },
                    "lines": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 500,
                        "default": 32,
                    },
                    "timeout_seconds": {
                        "type": "integer", "minimum": 1, "maximum": 300,
                        "description": "Total remote-read deadline shared by all batches, not a timeout per batch.",
                    },
                    "fixture_stdout": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "queue_workdir_prefix": {"type": "string"},
                    "include_parser_files": {"type": "boolean", "default": False},
                    "include_structure_files": {"type": "boolean", "default": False},
                    "include_convergence_evidence": {
                        "type": "boolean", "default": False,
                        "description": "Read compact full-cycle VASP convergence evidence only after a native convergence/end marker. Requires remote stdlib python3; missing evidence remains unknown.",
                    },
                    "walltime_minimum_loops": {
                        "type": "integer",
                        "minimum": 1,
                        "maximum": 100,
                        "default": 10,
                    },
                }
            ),
            handler=_handlers['remote_cluster_tool_handler']("remote_vasp_monitor_snapshot"),
            output_schema={
                **MonitorSnapshotReceipt.model_json_schema(),
                "properties": {
                    **MonitorSnapshotReceipt.model_json_schema()["properties"],
                    "convergence_evidence": {"type": "object", "additionalProperties": {"type": "object"}},
                },
            },
            annotations={
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": True,
            },
            examples=(
                {
                    "target": "yzw-cluster",
                    "job_ids": ["41544"],
                    "workdirs": ["/home/gengzi/yzw/vasp/projects/example/run"],
                    "lines": 32,
                },
            ),
        ),
        ToolSpec(
            name="remote_task_layout_profile",
            description="Return the shared remote task layout policy plus engine-specific file roles for VASP, Gaussian, MD, and ML.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                }
            ),
            handler=_handlers['remote_task_layout_profile'],
        ),
        ToolSpec(
            name="remote_task_path_plan",
            description="Plan canonical remote project/task/run directories from the shared yzw layout and an engine-specific profile.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "project_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                },
                required=["engine", "logical_task_id"],
            ),
            handler=_handlers['remote_task_path_plan'],
        ),
        ToolSpec(
            name="remote_task_path_audit",
            description="Audit whether a local or remote task directory follows the shared layout and engine-specific file-role policy.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "workdir": {"type": "string"},
                    "project_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "fixture_stdout": {"type": "string"},
                },
                required=["engine", "workdir"],
            ),
            handler=_handlers['remote_task_path_audit'],
        ),
        ToolSpec(
            name="remote_task_materialize_dirs",
            description="Create shallow calculations, analyses and exports directories and one named run, without a layout manifest file.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "engine": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "project_id": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "resources": {"type": "object"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["engine", "logical_task_id"],
            ),
            handler=_handlers['remote_task_materialize_dirs'],
        ),
        ToolSpec(
            name="remote_tail_file",
            description="Tail a remote text log or output file through SSH.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "missing_policy": {
                        "type": "string",
                        "enum": ["required", "report", "not_applicable"],
                        "default": "required",
                    },
                },
                required=["path"],
            ),
            handler=_handlers['remote_tail_file'],
        ),
        ToolSpec(
            name="remote_stage_vasp_input_bundle",
            description="Retired overwrite-capable VASP staging entrypoint. Always blocks and directs callers to the immutable VASP staging service.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["local_bundle_dir", "remote_workdir"],
            ),
            handler=_handlers['remote_stage_vasp_input_bundle'],
        ),
        ToolSpec(
            name="remote_submit_short_smoke_job",
            description="Run one fixed bounded hostname or whoami probe locally or remotely without scheduler submission.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "command": {
                        "type": "string",
                        "enum": ["hostname", "whoami"],
                        "default": "hostname",
                    },
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["workdir"],
            ),
            handler=_handlers['remote_submit_short_smoke_job'],
        ),
        ToolSpec(
            name="remote_tail_scheduler_logs",
            description="Tail scheduler stdout/stderr logs from remote/local workdirs.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "log_path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["log_path"],
            ),
            handler=_handlers['remote_tail_scheduler_logs'],
        ),
    ]


def gaussian_execution_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="remote_submit_gaussian_slurm",
            description="Submit a Gaussian job through Slurm after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "input_file": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "script_path": {"type": "string"},
                    "resources": gaussian_submit_resources_schema(),
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "render_only": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["workdir", "input_file"],
            ),
            handler=_handlers['remote_submit_gaussian_slurm'],
        ),
        ToolSpec(
            name="remote_submit_gaussian_pbs",
            description="Submit a Gaussian job through PBS after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "input_file": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "script_path": {"type": "string"},
                    "resources": gaussian_submit_resources_schema(),
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["workdir", "input_file"],
            ),
            handler=_handlers['remote_submit_gaussian_pbs'],
        ),
        ToolSpec(
            name="remote_submit_canonical_gaussian_task",
            description="Preflight one canonical Gaussian task, select an authorized Slurm node, write provenance, and submit it.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "input_file": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "stage_id": {"type": "string"},
                    "run_id": {"type": "string"},
                    "task_family": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "project_root": {"type": "string"},
                    "authorized_nodes": {"type": "array", "items": {"type": "string"}},
                    "partition_candidates": {"type": "array", "items": {"type": "string"}},
                    "resources": gaussian_submit_resources_schema(),
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "script_name": {"type": "string"},
                    "provenance_name": {"type": "string"},
                    "scratch_root": {"type": "string"},
                    "queue_allowed": {"type": "boolean"},
                    "allow_pending": {"type": "boolean"},
                    "dry_run": {"type": "boolean"},
                    "render_only": {"type": "boolean"},
                    "supersedes_job_ids": {"type": "array", "items": {"type": "string"}},
                    "recovery_reason": {"type": "string"},
                    "recovery_proposal": {"type": "object"},
                    "recovery_parent_task_id": {"type": "string"},
                    "recovery_parent_run_id": {"type": "string"},
                    "recovery_parent_attempt_id": {"type": "string"},
                    "recovery_parent_state": {"type": "string"},
                    "recovery_dependency_states": {"type": "array", "items": {"type": "string"}},
                    "recovery_isolated_scope": {"type": "string"},
                    "recovery_authorization_ref": {"type": "string"},
                    "recovery_snapshot_id": {"type": "string"},
                    "recovery_snapshot_sha256": {
                        "type": "string",
                        "pattern": "^[0-9a-f]{64}$",
                    },
                    "recovery_snapshot_fresh": {"type": "boolean"},
                    "recovery_new_attempt_id": {"type": "string"},
                    "recovery_prior_attempt_ids": {"type": "array", "items": {"type": "string"}},
                    "recovery_attempts_used": {"type": "integer", "minimum": 0},
                    "recovery_corrections_used": {"type": "integer", "minimum": 0},
                    "fixture_recovery_input_sha256": {
                        "type": "string",
                        "pattern": "^[0-9a-f]{64}$",
                    },
                    "local_or_remote_ledger_path": {"type": "string"},
                    "ledger_backend": {
                        "type": "string",
                        "enum": ["local", "remote"],
                        "description": "Ledger location, independent of compute backend. Defaults to compute backend; legacy Windows paths remain local. Use local explicitly for a Mac/Linux client path.",
                    },
                    "verbose": {"type": "boolean"},
                    "include_script_preview": {"type": "boolean"},
                    "include_provenance": {"type": "boolean"},
                    "include_execution": {"type": "boolean"},
                    "fixture_sinfo_stdout": {"type": "string"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "fixture_preflight_stdout": {"type": "string"},
                    "fixture_link0_text": {"type": "string"},
                    "fixture_module_probe_stdout": {"type": "string"},
                    "fixture_module_probe_stderr": {"type": "string"},
                    "fixture_module_probe_exit_code": {"type": "integer"},
                    "fixture_sbatch_stdout": {"type": "string"},
                    "fixture_scontrol_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["workdir"],
            ),
            handler=_handlers['remote_submit_canonical_gaussian_task'],
        ),
        ToolSpec(
            name="remote_gaussian_adapt_node_resume_package",
            description="Rewrite Gaussian node-resume submission packages for 48/52/64/104 node classes while preserving provenance.",
            input_schema=object_schema(
                {
                    "package_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "node_classes": {"type": "array", "items": {"type": "string"}},
                    "resources_by_class": {"type": "object"},
                    "manifest_glob": {"type": "string"},
                    "overwrite": {"type": "boolean"},
                },
                required=["package_path"],
            ),
            handler=_handlers['remote_gaussian_adapt_node_resume_package'],
        ),
        ToolSpec(
            name="remote_gaussian_status",
            description="Return scheduler status for Gaussian job IDs or job names.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_sacct": {"type": "boolean"},
                    "job_name": {"type": "string"},
                    "fixture_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=_handlers['remote_gaussian_status'],
        ),
        ToolSpec(
            name="remote_gaussian_tail_log",
            description="Tail a Gaussian log file locally or remotely.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "log_path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["log_path"],
            ),
            handler=_handlers['remote_gaussian_tail_log'],
        ),
        ToolSpec(
            name="remote_cancel_own_gaussian_job",
            description="Cancel an owned Gaussian scheduler job after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scheduler": {"type": "string"},
                    "job_id": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "resources": {"type": "object"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["job_id"],
            ),
            handler=_handlers['remote_cancel_own_gaussian_job'],
        ),
        ToolSpec(
            name="remote_gaussian_cleanup_scratch",
            description="Clean authorized Gaussian scratch paths after authorization ticket validation.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scratch_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["scratch_path"],
            ),
            handler=_handlers['remote_gaussian_cleanup_scratch'],
        ),
        ToolSpec(
            name="remote_gaussian_module_probe",
            description="Probe remote Gaussian module and utility availability without submitting a job.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "utilities": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=_handlers['remote_gaussian_module_probe'],
        ),
        ToolSpec(
            name="remote_gaussian_scratch_check",
            description="Check remote Gaussian scratch directory availability and free-space summary.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "scratch_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=_handlers['remote_gaussian_scratch_check'],
        ),
        ToolSpec(
            name="remote_rehome_own_pending_gaussian_job",
            description="Dry-run plan for safely replacing an own pending Gaussian job on another node/partition.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_id": {"type": "string"},
                    "target_node": {"type": "string"},
                    "target_partition": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "fixture_job_detail_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["job_id", "target_node", "target_partition"],
            ),
            handler=_handlers['remote_rehome_own_pending_gaussian_job'],
        ),
    ]


def engine_collection_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="remote_collect_vasp_artifacts",
            description=(
                "Compatibility entry exposed by chem-remote-cluster for VASP artifact "
                "collection; delegates to the shared remote-transfer collector."
            ),
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "project_root": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["remote_workdir", "local_dir"],
            ),
            handler=_handlers['remote_collect_vasp_artifacts'],
        ),
        *_handlers['vasp_remote_cluster_proxy_tools'](),
    ]


def remote_transfer_tools(_handlers: dict[str, Any]) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="remote_transfer_profile",
            description="Return available local transfer commands and the default remote target.",
            input_schema=object_schema({}),
            handler=lambda _arguments: _handlers['remote_transfer_profile'](),
        ),
        ToolSpec(
            name="remote_transfer_get",
            description="Fetch a remote file or directory to the local machine using scp, sftp, rsync, or rclone.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "remote_path": {"type": "string"},
                    "local_path": {"type": "string"},
                    "method": {"type": "string"},
                    "create_parents": {"type": "boolean"},
                    "allowed_local_root": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                },
                required=["remote_path", "local_path", "allowed_local_root"],
            ),
            handler=_handlers['remote_transfer_get'],
        ),
        ToolSpec(
            name="remote_transfer_put",
            description="Send a local file or directory to the remote machine using scp, sftp, rsync, or rclone.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "local_path": {"type": "string"},
                    "remote_path": {"type": "string"},
                    "method": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["local_path", "remote_path"],
            ),
            handler=_handlers['remote_transfer_put'],
        ),
        ToolSpec(
            name="remote_rsync",
            description="Run a direct rsync transfer with explicit source, destination, and options.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["source", "destination"],
            ),
            handler=_handlers['remote_rsync'],
        ),
        ToolSpec(
            name="remote_sftp_batch",
            description="Run explicit SFTP batch lines against the remote target.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "batch_lines": {"type": "array", "items": {"type": "string"}},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["batch_lines"],
            ),
            handler=_handlers['remote_sftp_batch'],
        ),
        ToolSpec(
            name="remote_rclone",
            description="Run a direct rclone copy/sync/move/check/list operation with explicit paths and options.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "subcommand": {"type": "string"},
                    "source": {"type": "string"},
                    "destination": {"type": "string"},
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["subcommand"],
            ),
            handler=_handlers['remote_rclone'],
        ),
        ToolSpec(
            name="remote_checksum",
            description="Compute a local or remote checksum for transfer verification.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "location": {"type": "string"},
                    "path": {"type": "string"},
                    "algorithm": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["location", "path"],
            ),
            handler=_handlers['remote_checksum'],
        ),
        ToolSpec(
            name="remote_pack",
            description="Create a tar archive on the remote machine for artifact collection.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "archive_path": {"type": "string"},
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["archive_path", "paths"],
            ),
            handler=_handlers['remote_pack'],
        ),
        ToolSpec(
            name="remote_collect_vasp_artifacts",
            description="Collect selected VASP artifacts from remote/local workdir to local directory.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "dry_run": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "project_root": {"type": "string"},
                    "resources": {"type": "object"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["remote_workdir", "local_dir"],
            ),
            handler=_handlers['remote_collect_vasp_artifacts'],
        ),
        ToolSpec(
            name="transfer_collect_task_artifacts_with_hash",
            description="Collect task artifacts and write a SHA-256 manifest.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "source_dir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "manifest_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=["source_dir", "local_dir"],
            ),
            handler=_handlers['transfer_collect_task_artifacts_with_hash'],
        ),
        ToolSpec(
            name="remote_stage_gaussian_bundle",
            description="Stage a Gaussian input bundle to a local or remote workdir and write a manifest.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "recursive": {"type": "boolean"},
                    "runtime_files": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Additional required runtime dependencies, relative to local_bundle_dir. Defaults to Gaussian inputs and their referenced local checkpoints.",
                    },
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["local_bundle_dir", "remote_workdir"],
            ),
            handler=_handlers['remote_stage_gaussian_bundle'],
        ),
        ToolSpec(
            name="remote_collect_gaussian_outputs",
            description="Collect Gaussian log/checkpoint/fchk/cube outputs to a local directory.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "local_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "recursive": {"type": "boolean"},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "project_root": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["remote_workdir", "local_dir"],
            ),
            handler=_handlers['remote_collect_gaussian_outputs'],
        ),
        ToolSpec(
            name="remote_gaussian_hash_check",
            description="Compute local or remote Gaussian artifact hashes for transfer verification.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "path": {"type": "string"},
                    "algorithm": {"type": "string"},
                    "resources": {"type": "object"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                },
                required=["path"],
            ),
            handler=_handlers['remote_gaussian_hash_check'],
        ),
    ]
