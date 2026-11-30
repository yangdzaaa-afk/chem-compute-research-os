"""Existing Gaussian tool schemas and purpose-specific catalog aggregation."""

from __future__ import annotations

from chem_mcp_shared import JsonDict, ToolSpec, object_schema

from servers.gaussian_batch_tools import (
    gaussian_prepare_and_submit_missing_tasks,
    gaussian_submit_ready_task,
    remote_rehome_own_pending_gaussian_job,
    remote_submit_gaussian_batch_from_manifest,
)
from servers.gaussian_checkpoint_tools import (
    _checkpoint_render,
    cube_handler,
    gaussian_check_chk,
    gaussian_extract_geometry_from_chk,
    gaussian_formchk,
    gaussian_restart_from_chk,
    gaussian_unfchk,
)
from servers.gaussian_input_tools import (
    audit_handler,
    gate_handler,
    gaussian_build_postprocess_node,
    gaussian_classify_error,
    gaussian_parameter_reason_coverage,
    gaussian_route_check,
    parse_handler,
    render_handler,
)
from servers.gaussian_link0_tools import gaussian_rewrite_link0_resources
from servers.gaussian_progress_tools import gaussian_index_workfiles, remote_gaussian_progress
from servers.gaussian_remote_authorization import remote_validate_compute_authorization
from servers.gaussian_smoke_tools import (
    gaussian_profile,
    gaussian_remote_slurm_smoke,
    gaussian_remote_version_smoke,
)
from servers.gaussian_toolkit_runtime import gaussian_product, toolkit

RENDER_TOOLS = {
    "gaussian_render_input": "input",
    "gaussian_render_link1": "link1",
    "gaussian_render_sp": "sp",
    "gaussian_render_opt": "opt",
    "gaussian_render_freq": "freq",
    "gaussian_render_opt_freq": "opt_freq",
    "gaussian_render_ts": "ts",
    "gaussian_render_qst2": "qst2",
    "gaussian_render_qst3": "qst3",
    "gaussian_render_irc": "irc",
    "gaussian_render_scan_modredundant": "scan_modredundant",
    "gaussian_render_td_dft": "td_dft",
    "gaussian_render_nmr": "nmr",
    "gaussian_render_epr": "epr",
    "gaussian_render_counterpoise": "counterpoise",
    "gaussian_render_oniom": "oniom",
    "gaussian_render_genecp": "genecp",
    "gaussian_render_nbo": "nbo",
    "gaussian_render_stability": "stability",
}


AUDIT_TOOLS = {
    "gaussian_audit_input": "input",
    "gaussian_audit_route": "route",
    "gaussian_audit_link1": "link1",
    "gaussian_audit_charge_multiplicity": "charge_multiplicity",
    "gaussian_audit_basis_ecp": "basis_ecp",
    "gaussian_audit_qst_atom_order": "qst_atom_order",
    "gaussian_audit_modredundant": "modredundant",
    "gaussian_audit_oniom": "oniom",
    "gaussian_audit_counterpoise": "counterpoise",
    "gaussian_audit_resource_policy": "resource_policy",
}


PARSE_TOOLS = {
    "gaussian_parse_with_cclib": "generic",
    "gaussian_parse_sp": "sp",
    "gaussian_parse_opt": "opt",
    "gaussian_parse_freq": "freq",
    "gaussian_parse_opt_freq": "opt_freq",
    "gaussian_parse_ts": "ts",
    "gaussian_parse_qst": "qst",
    "gaussian_parse_irc": "irc",
    "gaussian_parse_scan": "scan",
    "gaussian_parse_tddft": "tddft",
    "gaussian_parse_nmr": "nmr",
    "gaussian_parse_population": "population",
    "gaussian_parse_nbo": "nbo",
    "gaussian_parse_oniom": "oniom",
    "gaussian_parse_counterpoise": "counterpoise",
}


GATE_TOOLS = {
    "gaussian_gate_single_point": "single_point",
    "gaussian_gate_minimum": "minimum",
    "gaussian_gate_transition_state": "transition_state",
    "gaussian_gate_qst": "qst",
    "gaussian_gate_irc": "irc",
    "gaussian_gate_scan": "scan",
    "gaussian_gate_open_shell": "open_shell",
    "gaussian_gate_tddft": "tddft",
    "gaussian_gate_nmr": "nmr",
    "gaussian_gate_counterpoise": "counterpoise",
    "gaussian_gate_oniom": "oniom",
    "gaussian_gate_thermochemistry": "thermochemistry",
}


CUBE_TOOLS = {
    "gaussian_cube_density": "density",
    "gaussian_cube_spin_density": "spin",
    "gaussian_cube_mo": "mo",
    "gaussian_cube_esp": "esp",
}


def tools() -> list[ToolSpec]:
    return [
        *basic_tools(),
        *remote_execution_tools(),
        *renderer_and_parser_tools(),
        *recovery_and_checkpoint_tools(),
        *cube_and_conformer_tools(),
    ]


def basic_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="gaussian_profile",
            description="Return audited Gaussian, parser, checkpoint, and cube utility availability.",
            input_schema=object_schema({}),
            handler=gaussian_profile,
        ),
        ToolSpec(
            name="gaussian_build_postprocess_node",
            description=(
                "Build a formal decision-bound Gaussian checkpoint postprocess node; "
                "does not execute local or remote utilities."
            ),
            input_schema=_gaussian_postprocess_request_schema(),
            handler=gaussian_build_postprocess_node,
        ),
        ToolSpec(
            name="gaussian_route_check",
            description="Check a Gaussian route line for method/basis/job-type risks.",
            input_schema=object_schema({"route": {"type": "string"}}, required=["route"]),
            handler=gaussian_route_check,
        ),
        ToolSpec(
            name="gaussian_parameter_reason_coverage",
            description="Check whether critical Gaussian route, Link0, charge, and multiplicity settings have explicit reasons.",
            input_schema=object_schema(
                {
                    "route": {"type": "string"},
                    "link0": {"type": "object"},
                    "charge": {"type": "integer"},
                    "multiplicity": {"type": "integer"},
                    "task_family": {"type": "string"},
                    "parameter_reasons": {"type": "object"},
                    "decision_refs": {"type": "object"},
                    "manual_reproduction_contract": {"type": "object"},
                },
                required=["route", "charge", "multiplicity"],
            ),
            handler=gaussian_parameter_reason_coverage,
        ),
        ToolSpec(
            name="gaussian_render_gjf",
            description="Backward-compatible Gaussian input renderer.",
            input_schema=render_schema(),
            handler=lambda arguments: toolkit.write_gaussian_input("input", arguments),
        ),
        ToolSpec(
            name="gaussian_parse_log_summary",
            description="Backward-compatible Gaussian log parser summary.",
            input_schema=parse_schema(),
            handler=parse_handler("summary"),
        ),
    ]


def remote_execution_tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="gaussian_remote_version_smoke",
            description="Run a short remote Gaussian executable availability smoke.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=gaussian_remote_version_smoke,
        ),
        ToolSpec(
            name="gaussian_remote_slurm_smoke",
            description="Submit a minimal Gaussian smoke through Slurm on an explicit compute node; never runs g16 on the login node.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "partition": {"type": "string"},
                    "node": {"type": "string"},
                    "workdir": {"type": "string"},
                    "job_name": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "poll_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                },
                required=["node"],
            ),
            handler=gaussian_remote_slurm_smoke,
        ),
        ToolSpec(
            name="remote_validate_compute_authorization",
            description="Validate a compute authorization ticket for Gaussian submission and related actions.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "intended_actions": {"type": "array", "items": {"type": "string"}},
                    "intended_nodes": {"type": "array", "items": {"type": "string"}},
                    "intended_task_prefix": {"type": "string"},
                }
            ),
            handler=remote_validate_compute_authorization,
        ),
        ToolSpec(
            name="gaussian_rewrite_link0_resources",
            description="Rewrite Gaussian Link0 %nprocshared/%mem resources while preserving route and molecular sections.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "input_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "nprocshared": {"type": "integer", "minimum": 1},
                    "mem": {"type": "string"},
                    "apply_to_all_link1_sections": {"type": "boolean"},
                    "preserve_route_geometry_charge_spin": {"type": "boolean"},
                    "validate_after_write": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["input_path", "output_path"],
            ),
            handler=gaussian_rewrite_link0_resources,
        ),
        ToolSpec(
            name="remote_gaussian_progress",
            description="Summarize remote Gaussian scheduler/log progress for one or more jobs.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_scheduler": {"type": "boolean"},
                    "include_log_stage": {"type": "boolean"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "fixture_log_text_by_job_id": {"type": "object"},
                    "fixture_stderr_by_job_id": {"type": "object"},
                    "log_paths_by_job_id": {"type": "object"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["job_ids"],
            ),
            handler=remote_gaussian_progress,
        ),
        ToolSpec(
            name="remote_submit_gaussian_batch_from_manifest",
            description="Dry-run or submit Gaussian tasks described by a staged manifest.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "max_submissions": {"type": "integer", "minimum": 1, "maximum": 1000},
                    "canonical_molecule_ref": {"type": "string"},
                    "charge_spin_readiness_ref": {"type": "string"},
                    "charge_spin_readiness_status": {"type": "string"},
                },
                required=["manifest_path"],
            ),
            handler=remote_submit_gaussian_batch_from_manifest,
        ),
        ToolSpec(
            name="gaussian_submit_ready_task",
            description="Plan or submit the first ready Gaussian task from a manifest.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "only_idle_nodes": {"type": "boolean"},
                    "avoid_nodes_with_running_jobs": {"type": "boolean"},
                    "avoid_job_name_regex": {"type": "string"},
                    "scratch_root": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "canonical_molecule_ref": {"type": "string"},
                    "charge_spin_readiness_ref": {"type": "string"},
                    "charge_spin_readiness_status": {"type": "string"},
                },
                required=["manifest_path"],
            ),
            handler=gaussian_submit_ready_task,
        ),
        ToolSpec(
            name="gaussian_submit_ready_batch",
            description="Agent-facing alias for remote_submit_gaussian_batch_from_manifest.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "only_idle_nodes": {"type": "boolean"},
                    "avoid_nodes_with_running_jobs": {"type": "boolean"},
                    "avoid_job_name_regex": {"type": "string"},
                    "scratch_root": {"type": "string"},
                    "max_submissions": {"type": "integer", "minimum": 1},
                    "dry_run": {"type": "boolean"},
                    "canonical_molecule_ref": {"type": "string"},
                    "charge_spin_readiness_ref": {"type": "string"},
                    "charge_spin_readiness_status": {"type": "string"},
                },
                required=["manifest_path"],
            ),
            handler=remote_submit_gaussian_batch_from_manifest,
        ),
        ToolSpec(
            name="gaussian_prepare_and_submit_missing_tasks",
            description="Prepare and dry-run submit missing Gaussian tasks from a manifest or workfile index.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "work_root": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "only_idle_nodes": {"type": "boolean"},
                    "avoid_nodes_with_running_jobs": {"type": "boolean"},
                    "avoid_job_name_regex": {"type": "string"},
                    "scratch_root": {"type": "string"},
                    "max_submissions": {"type": "integer", "minimum": 1},
                    "dry_run": {"type": "boolean"},
                    "canonical_molecule_ref": {"type": "string"},
                    "charge_spin_readiness_ref": {"type": "string"},
                    "charge_spin_readiness_status": {"type": "string"},
                },
            ),
            handler=gaussian_prepare_and_submit_missing_tasks,
        ),
        ToolSpec(
            name="gaussian_index_workfiles",
            description="Index Gaussian workfiles and derive readiness from staged inputs and evidence.",
            input_schema=object_schema(
                {
                    "work_root": {"type": "string"},
                    "campaign_id": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "target": {"type": "string"},
                    "include_scheduler_state": {"type": "boolean"},
                    "fixture_squeue_stdout": {"type": "string"},
                },
                required=["work_root"],
            ),
            handler=gaussian_index_workfiles,
        ),
        ToolSpec(
            name="remote_rehome_own_pending_gaussian_job",
            description="Plan safe replacement of an own pending Gaussian Slurm job onto a target node/partition.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "job_id": {"type": "string"},
                    "target_node": {"type": "string"},
                    "target_partition": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "fixture_job_detail_stdout": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["job_id", "target_node", "target_partition"],
            ),
            handler=remote_rehome_own_pending_gaussian_job,
        ),
    ]


def renderer_and_parser_tools() -> list[ToolSpec]:
    specs: list[ToolSpec] = []
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Render Gaussian {kind} input through the shared Gaussian renderer.",
            input_schema=render_schema(),
            handler=render_handler(kind),
        )
        for name, kind in RENDER_TOOLS.items()
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Audit Gaussian {kind} input semantics.",
            input_schema=audit_schema(),
            handler=audit_handler(kind),
        )
        for name, kind in AUDIT_TOOLS.items()
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Parse Gaussian {kind} output using cclib when available plus text gates.",
            input_schema=parse_schema(),
            handler=parse_handler(kind),
        )
        for name, kind in PARSE_TOOLS.items()
    )
    specs.append(
        ToolSpec(
            name="gaussian_parse_link1_sections",
            description="Split a Gaussian multi-step Link1 input or log into bounded sections.",
            input_schema=audit_schema(),
            handler=toolkit.split_link1_sections,
        )
    )
    specs.append(
        ToolSpec(
            name="gaussian_parse_failure",
            description="Parse Gaussian failure markers from a log file or text.",
            input_schema=audit_schema(),
            handler=gaussian_classify_error,
        )
    )
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Apply Gaussian scientific gate for {kind}.",
            input_schema=parse_schema(),
            handler=gate_handler(kind),
        )
        for name, kind in GATE_TOOLS.items()
    )
    return specs


def recovery_and_checkpoint_tools() -> list[ToolSpec]:
    specs: list[ToolSpec] = []
    specs.extend(
        [
            ToolSpec(
                name="gaussian_diagnose_failure",
                description="Diagnose Gaussian failure markers and likely causes.",
                input_schema=audit_schema(),
                handler=toolkit.diagnose_failure,
            ),
            ToolSpec(
                name="gaussian_classify_error",
                description="Classify Gaussian error text or log file.",
                input_schema=audit_schema(),
                handler=gaussian_classify_error,
            ),
            ToolSpec(
                name="gaussian_recovery_plan",
                description="Generate ranked Gaussian recovery options from a failure class or log.",
                input_schema=audit_schema(
                    {"failure_class": {"type": "string"}, "path": {"type": "string"}}
                ),
                handler=toolkit.recovery_plan,
            ),
            ToolSpec(
                name="gaussian_render_recovery_input",
                description="Render a real Gaussian recovery input file from a recovery plan.",
                input_schema=render_schema({"failure_class": {"type": "string"}}),
                handler=toolkit.render_recovery_input,
            ),
            ToolSpec(
                name="gaussian_rank_recovery_options",
                description="Rank Gaussian recovery options for a failure class or log.",
                input_schema=audit_schema({"failure_class": {"type": "string"}}),
                handler=toolkit.recovery_plan,
            ),
            ToolSpec(
                name="gaussian_check_chk",
                description="Developer utility: inspect a checkpoint locally or run remote chkchk outside the formal product-node path.",
                input_schema=checkpoint_schema(
                    {
                        "chk_path": {"type": "string"},
                        "fchk_path": {"type": "string"},
                        "log_path": {"type": "string"},
                    },
                    ["chk_path"],
                ),
                handler=gaussian_check_chk,
            ),
            ToolSpec(
                name="gaussian_formchk",
                description="Developer utility: run formchk locally or remotely outside the formal product-node path.",
                input_schema=checkpoint_schema(
                    {"chk_path": {"type": "string"}, "fchk_path": {"type": "string"}},
                    ["chk_path", "fchk_path"],
                ),
                handler=gaussian_formchk,
            ),
            ToolSpec(
                name="gaussian_unfchk",
                description="Run unfchk locally or remotely to recreate chk from fchk where available.",
                input_schema=checkpoint_schema(
                    {"fchk_path": {"type": "string"}, "chk_path": {"type": "string"}},
                    ["fchk_path", "chk_path"],
                ),
                handler=gaussian_unfchk,
            ),
            ToolSpec(
                name="gaussian_parse_fchk_with_cclib",
                description="Parse fchk with cclib bridge when supported by the installed cclib.",
                input_schema=parse_schema(),
                handler=lambda arguments: toolkit.parse_gaussian_file(arguments, kind="fchk"),
            ),
            ToolSpec(
                name="gaussian_extract_geometry_from_chk",
                description="Developer utility: run newzmat geometry extraction outside the formal product-node path.",
                input_schema=checkpoint_schema({"chk_path": {"type": "string"}}, ["chk_path"]),
                handler=gaussian_extract_geometry_from_chk,
            ),
            ToolSpec(
                name="gaussian_restart_from_chk",
                description="Render Gaussian restart input using geom=check and guess=read.",
                input_schema=render_schema({"checkpoint": {"type": "string"}}),
                handler=gaussian_restart_from_chk,
            ),
            ToolSpec(
                name="gaussian_freq_from_chk",
                description="Render frequency-from-checkpoint Gaussian input.",
                input_schema=render_schema({"checkpoint": {"type": "string"}}),
                handler=lambda arguments: _checkpoint_render(arguments, "freq"),
            ),
            ToolSpec(
                name="gaussian_pop_from_chk",
                description="Render population-analysis-from-checkpoint Gaussian input.",
                input_schema=render_schema({"checkpoint": {"type": "string"}}),
                handler=lambda arguments: _checkpoint_render(arguments, "pop=full"),
            ),
        ]
    )
    return specs


def cube_and_conformer_tools() -> list[ToolSpec]:
    specs: list[ToolSpec] = []
    specs.extend(
        ToolSpec(
            name=name,
            description=f"Developer utility: run cubegen for Gaussian {cube_kind} outside the formal product-node path.",
            input_schema=checkpoint_schema(
                {
                    "fchk_path": {"type": "string"},
                    "cube_path": {"type": "string"},
                    "grid": {"type": "string"},
                    "mo": {"type": "integer"},
                },
                ["fchk_path", "cube_path"],
            ),
            handler=cube_handler(cube_kind),
        )
        for name, cube_kind in CUBE_TOOLS.items()
    )
    from chem_compute_gaussian.conformers import tools as conformer_tools

    specs.extend(conformer_tools())
    return specs


def _gaussian_postprocess_request_schema() -> JsonDict:
    request_schema = gaussian_product.GaussianPostprocessNodeRequest.model_json_schema()
    definitions = request_schema.pop("$defs", {})
    schema = object_schema({"request": request_schema}, required=["request"])
    if definitions:
        schema["$defs"] = definitions
    return schema


def render_schema(extra: JsonDict | None = None) -> JsonDict:
    properties: JsonDict = {
        "output_path": {"type": "string"},
        "route": {"type": "string"},
        "method": {"type": "string"},
        "basis": {"type": "string"},
        "basis_suffix": {"type": "string"},
        "extra_route": {"type": "string"},
        "title": {"type": "string"},
        "charge": {"type": "integer"},
        "multiplicity": {"type": "integer"},
        "coordinates": {"type": "string"},
        "sections": {"type": "array", "items": {"type": "string"}},
        "raw_text": {"type": "string"},
        "checkpoint": {"type": "string"},
        "memory": {"type": "string"},
        "nprocshared": {"type": "integer", "minimum": 1, "maximum": 256},
        "modredundant": {"type": "string"},
        "basis_block": {"type": "string"},
        "ecp_block": {"type": "string"},
        "oniom_layers": {
            "oneOf": [
                {"type": "string"},
                {"type": "array", "items": {"type": ["string", "object"]}},
            ]
        },
        "nbo_block": {"type": "string"},
        "failure_class": {"type": "string"},
    }
    properties.update(extra or {})
    return object_schema(properties, required=["output_path"])


def audit_schema(extra: JsonDict | None = None) -> JsonDict:
    properties: JsonDict = {
        "path": {"type": "string"},
        "text": {"type": "string"},
        "log_text": {"type": "string"},
        "route": {"type": "string"},
        "charge": {"type": "integer"},
        "multiplicity": {"type": "integer"},
        "electron_count": {"type": "integer"},
        "basis": {"type": "string"},
        "ecp_elements": {"type": "array", "items": {"type": "string"}},
        "max_memory_gb": {"type": "number"},
        "max_nprocshared": {"type": "integer"},
    }
    properties.update(extra or {})
    return object_schema(properties)


def parse_schema() -> JsonDict:
    return object_schema(
        {
            "path": {"type": "string"},
            "log_text": {"type": "string"},
            "parsed": {"type": "object"},
            "spin_tolerance": {"type": "number", "minimum": 0},
            "irc_directions": {
                "type": "array",
                "items": {"enum": ["forward", "reverse"]},
                "minItems": 1,
                "uniqueItems": True,
            },
            "max_bytes": {"type": "integer"},
            "use_cclib": {"type": "boolean"},
            "python": {"type": "string"},
            "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
        }
    )


def checkpoint_schema(extra: JsonDict, required: list[str]) -> JsonDict:
    properties: JsonDict = {
        "backend": {"type": "string"},
        "target": {"type": "string"},
        "module": {"type": "string"},
        "workdir": {"type": "string"},
        "authorization_ticket": {"type": "string"},
        "authorization_ticket_path": {"type": "string"},
        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 1800},
    }
    properties.update(extra)
    return object_schema(properties, required=required)
