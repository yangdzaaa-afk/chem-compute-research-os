from __future__ import annotations

import os
import posixpath
import re
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

from chem_compute_core.text_hygiene import write_text_lf
from chem_mcp_shared import (
    REMOTE_PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    gaussian_module_probe_command,
    local_command_path,
    normalize_remote_target,
    object_schema,
    optional_string,
    parse_gaussian_module_probe,
    quote_linux,
    read_audit_text,
    run_process,
    run_remote_process,
)

from servers.authorization import validate_authorization_ticket_scope

PROJECT_ROOT = Path(
    os.environ.get("CHEM_COMPUTE_REPO_ROOT") or Path(__file__).resolve().parents[3]
).resolve()
GAUSSIAN_SRC = PROJECT_ROOT / "packages" / "chem_compute_gaussian" / "src"


def load_gaussian_toolkit():
    if str(GAUSSIAN_SRC) not in sys.path:
        sys.path.insert(0, str(GAUSSIAN_SRC))
    from chem_compute_gaussian import toolkit as gaussian_toolkit

    return gaussian_toolkit


toolkit = load_gaussian_toolkit()


def load_gaussian_product():
    if str(GAUSSIAN_SRC) not in sys.path:
        sys.path.insert(0, str(GAUSSIAN_SRC))
    import chem_compute_gaussian as gaussian_product

    return gaussian_product


gaussian_product = load_gaussian_product()


def _gaussian_remote_path_blocker(path: str | None) -> str | None:
    """Require an absolute task directory below the configured remote root."""
    raw = optional_string(path)
    root = optional_string(os.environ.get("CHEM_REMOTE_PROJECT_ROOT")) or REMOTE_PROJECT_ROOT
    if not raw:
        return "remote_workdir_required"
    if "\x00" in raw or "\\" in raw or "$" in raw or "~" in raw:
        return "remote_path_must_be_literal_posix"
    if not raw.startswith("/") or not root.startswith("/"):
        return "remote_path_outside_configured_root"
    normalized_root = posixpath.normpath(root).rstrip("/") or "/"
    normalized = posixpath.normpath(raw)
    if normalized != normalized_root and not normalized.startswith(normalized_root + "/"):
        return "remote_path_outside_configured_root"
    if any(part in {".", ".."} for part in raw.split("/")):
        return "remote_path_traversal_forbidden"
    return None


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

GAUSSIAN_CRITICAL_REASON_FIELDS = {
    "method",
    "basis",
    "job_type",
    "charge",
    "multiplicity",
    "nprocshared",
    "mem",
    "chk",
}

GAUSSIAN_FAMILY_REASON_FIELDS = {
    "opt": {"opt_settings", "scf_settings"},
    "freq": {"freq", "temperature", "scale_factor_policy"},
    "opt_freq": {"opt_settings", "freq", "scf_settings"},
    "td": {"td_settings", "states"},
    "irc": {"irc_direction", "stepsize", "maxpoints"},
    "scan": {"modredundant", "scan_coordinate"},
}


def tools() -> list[ToolSpec]:
    specs: list[ToolSpec] = [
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


def gaussian_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    package_text = read_audit_text("python-packages-main-python.json", max_chars=120000)
    delta_text = read_audit_text("MCP_DEPENDENCY_DELTA_2026-06-27.md", max_chars=120000)
    return toolkit.boundary_payload(
        {
            "remote": {
                "target": "yzw-cluster",
                "module_hints": [
                    item for item in ["Gaussian/16.A03"] if item in audit_text + delta_text
                ],
                "executables_seen": [
                    item
                    for item in ["g16", "formchk", "cubegen", "chkchk", "newzmat"]
                    if re.search(rf"\b{item}\b", audit_text + delta_text)
                ],
            },
            "local": {
                "main_python": toolkit.DEFAULT_MAIN_PYTHON,
                "cclib_seen": "cclib" in package_text + delta_text,
                "rdkit_seen": "rdkit" in package_text.lower(),
            },
            "reuse_mode": "chem_compute_gaussian.toolkit plus audited main-python cclib bridge and remote Gaussian/16.A03 utilities",
        },
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def gaussian_build_postprocess_node(arguments: JsonDict) -> JsonDict:
    try:
        request = gaussian_product.GaussianPostprocessNodeRequest.model_validate(
            arguments["request"]
        )
        plan = gaussian_product.build_gaussian_postprocess_node(request)
    except (KeyError, TypeError, ValueError):
        return {
            "contract_version": "chem_compute_gaussian.checkpoint_postprocess.v1",
            "status": "BLOCK",
            "capability_ref": "capability.gaussian.checkpoint_postprocess",
            "blockers": ["gaussian_postprocess_request_invalid"],
            "formal_execution_path": "RunnerPort.submit",
            "direct_utility_execution_performed": False,
            "runner_dispatch_performed": False,
            "scientific_success": False,
            "claim_release_performed": False,
            "capability_promotion_performed": False,
        }
    return {
        "contract_version": plan.contract_version,
        "status": "ok" if plan.ready_for_materialization else "BLOCK",
        "capability_ref": plan.task_node.capability_ref,
        "node_plan": plan.model_dump(mode="json"),
        "blockers": plan.blockers,
        "formal_execution_path": "RunnerPort.submit",
        "direct_utility_execution_performed": False,
        "runner_dispatch_performed": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def gaussian_route_check(arguments: JsonDict) -> JsonDict:
    return toolkit.audit_route(arguments)


def normalize_gaussian_reason_mapping(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key).strip().lower(): str(raw).strip() for key, raw in value.items() if str(key).strip()
    }


def normalize_gaussian_task_family(value: object) -> str:
    text = str(value or "sp").strip().lower().replace("-", "_")
    aliases = {
        "single_point": "sp",
        "singlepoint": "sp",
        "optimization": "opt",
        "optfreq": "opt_freq",
        "opt_freq": "opt_freq",
        "td_dft": "td",
        "tddft": "td",
    }
    return aliases.get(text, text or "sp")


def parse_gaussian_route_for_reason_fields(route: str) -> JsonDict:
    cleaned = route.strip()
    cleaned = re.sub(r"^#\s*[a-z]*\s*", "", cleaned, flags=re.I)
    tokens = [token.strip() for token in cleaned.split() if token.strip()]
    method = None
    basis = None
    job_tokens = []
    scf_settings = None
    for token in tokens:
        lower = token.lower()
        if "/" in token and method is None:
            method, basis = token.split("/", 1)
            continue
        if lower.startswith("opt"):
            job_tokens.append("opt")
        elif lower.startswith("freq"):
            job_tokens.append("freq")
        elif lower.startswith("td"):
            job_tokens.append("td")
        elif lower.startswith("irc"):
            job_tokens.append("irc")
        elif lower.startswith("scan") or "modredundant" in lower:
            job_tokens.append("scan")
        if lower.startswith("scf"):
            scf_settings = token
    job_type = "_".join(dict.fromkeys(job_tokens)) if job_tokens else "sp"
    return {
        "method": method,
        "basis": basis,
        "job_type": job_type,
        "opt_settings": "opt" if "opt" in job_tokens else None,
        "freq": "freq" if "freq" in job_tokens else None,
        "scf_settings": scf_settings,
        "td_settings": "td" if "td" in job_tokens else None,
        "irc_direction": "irc" if "irc" in job_tokens else None,
        "modredundant": "scan" if "scan" in job_tokens else None,
    }


def gaussian_reason_source_gate(decision_refs: object, manual: object) -> JsonDict:
    refs = decision_refs if isinstance(decision_refs, dict) else {}
    required_refs = [
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_ref",
    ]
    missing_refs = [name for name in required_refs if not optional_string(refs.get(name))]
    if not missing_refs:
        return {"status": "PASS", "mode": "research_decision_package", "missing_refs": []}
    manual_gate = validate_manual_molecule_source_contract(manual)
    if manual_gate["status"] == "PASS":
        return {
            "status": "PASS",
            "mode": "manual_reproduction",
            "missing_refs": [],
            "manual_reproduction_contract": manual_gate["contract"],
        }
    return {
        "status": "BLOCK",
        "mode": "missing",
        "missing_refs": missing_refs,
        "blockers": [
            "gaussian_parameter_reason_decision_refs_missing",
            *manual_gate.get("blockers", []),
        ],
    }


def gaussian_parameter_reason_coverage(arguments: JsonDict) -> JsonDict:
    route = str(arguments.get("route") or "")
    link0 = arguments.get("link0") if isinstance(arguments.get("link0"), dict) else {}
    family = normalize_gaussian_task_family(arguments.get("task_family"))
    reasons = normalize_gaussian_reason_mapping(arguments.get("parameter_reasons") or {})
    route_parts = parse_gaussian_route_for_reason_fields(route)
    values = {
        "method": route_parts.get("method"),
        "basis": route_parts.get("basis"),
        "job_type": route_parts.get("job_type"),
        "charge": arguments.get("charge"),
        "multiplicity": arguments.get("multiplicity"),
        "nprocshared": link0.get("nprocshared") or link0.get("%nprocshared"),
        "mem": link0.get("mem") or link0.get("%mem"),
        "chk": link0.get("chk") or link0.get("%chk"),
        "opt_settings": route_parts.get("opt_settings"),
        "freq": route_parts.get("freq"),
        "scf_settings": route_parts.get("scf_settings"),
        "td_settings": route_parts.get("td_settings"),
        "irc_direction": route_parts.get("irc_direction"),
        "modredundant": route_parts.get("modredundant"),
    }
    fields = set(GAUSSIAN_CRITICAL_REASON_FIELDS)
    fields.update(GAUSSIAN_FAMILY_REASON_FIELDS.get(family, set()))
    missing = []
    covered = []
    for field in sorted(fields):
        value = values.get(field)
        if value in (None, ""):
            continue
        reason = reasons.get(field)
        if not reason:
            missing.append(field)
            continue
        covered.append(
            {
                "name": field,
                "value": str(value),
                "reason": reason,
                "coverage_status": "covered",
            }
        )
    source_gate = gaussian_reason_source_gate(
        arguments.get("decision_refs"),
        arguments.get("manual_reproduction_contract"),
    )
    blockers = []
    if source_gate["status"] != "PASS":
        blockers.append("gaussian_parameter_reason_source_missing")
    if missing:
        blockers.append("gaussian_critical_parameter_reasons_missing")
    return {
        "schema_version": "chem_compute_gaussian_parameter_reason_coverage.v1",
        "engine": "gaussian",
        "task_family": family,
        "route_fields": route_parts,
        "covered_parameters": covered,
        "missing_parameters": missing,
        "decision_source_gate": source_gate,
        "gate_status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "gaussian_normal_termination": None,
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def render_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        return toolkit.write_gaussian_input(kind, arguments)

    return _handler


def audit_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        if kind == "route":
            return toolkit.audit_route(arguments)
        if kind == "charge_multiplicity":
            return toolkit.audit_charge_multiplicity(arguments)
        if kind == "modredundant":
            text = str(
                arguments.get("text")
                or arguments.get("modredundant")
                or (
                    Path(str(arguments["path"])).read_text(encoding="utf-8", errors="replace")
                    if arguments.get("path")
                    else ""
                )
            )
            findings = toolkit.audit_modredundant_scan_lines(text)
            return toolkit.boundary_payload(
                {
                    "warnings": [],
                    "blockers": ["modredundant_scan_initial_value_missing"] if findings else [],
                    "modredundant_findings": findings,
                    "audit_kind": kind,
                    "input_refs": [str(arguments["path"])] if arguments.get("path") else [],
                },
                status="ok" if not findings else "BLOCK",
                scientific_gate_status="not_evaluated",
                side_effect_level="P0_readonly",
            )
        payload = toolkit.audit_input_text(arguments)
        payload["audit_kind"] = kind
        if kind == "resource_policy":
            warnings = payload.setdefault("warnings", [])
            max_mem = arguments.get("max_memory_gb")
            max_nproc = arguments.get("max_nprocshared")
            text = str(arguments.get("text") or "")
            if (
                max_mem is not None
                and (match := re.search(r"%mem=(\d+)\s*gb", text, re.I))
                and int(match.group(1)) > float(max_mem)
            ):
                payload.setdefault("blockers", []).append("memory_exceeds_policy")
            if (
                max_nproc is not None
                and (match := re.search(r"%nprocshared=(\d+)", text, re.I))
                and int(match.group(1)) > int(max_nproc)
            ):
                payload.setdefault("blockers", []).append("nprocshared_exceeds_policy")
            if not warnings and not payload.get("blockers"):
                payload["status"] = "PASS"
        return payload

    return _handler


def parse_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        args = dict(arguments)
        if kind != "generic" and "use_cclib" not in args:
            args["use_cclib"] = False
        if arguments.get("log_text") and not arguments.get("path"):
            parsed = toolkit.parse_gaussian_text(str(arguments["log_text"]))
            return toolkit.boundary_payload(
                {"kind": kind, "parsed": parsed},
                status="ok",
                gaussian_normal_termination=bool(parsed["normal_termination"]),
                scientific_gate_status="not_evaluated",
                side_effect_level="P0_readonly",
            )
        return toolkit.parse_gaussian_file(args, kind=kind)

    return _handler


def gate_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        return toolkit.gate_gaussian_result(kind, arguments)

    return _handler


def gaussian_classify_error(arguments: JsonDict) -> JsonDict:
    text = str(arguments.get("log_text") or arguments.get("text") or "")
    if not text and arguments.get("path"):
        text = Path(str(arguments["path"])).resolve().read_text(encoding="utf-8", errors="replace")
    classified = toolkit.classify_error_text(text)
    return toolkit.boundary_payload(
        classified,
        status="ok",
        gaussian_normal_termination="normal termination of gaussian" in text.lower(),
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def gaussian_remote_version_smoke(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    command = gaussian_module_probe_command(module=module, utilities=[executable])
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )
    probe = parse_gaussian_module_probe(result, utilities=[executable])
    return toolkit.boundary_payload(
        {
            **{key: value for key, value in result.items() if key != "status"},
            "module": module,
            "executable": executable,
            **probe,
            "execution": result,
            "claim_release_performed": False,
        },
        status="ok" if probe["probe_status"] == "probe_ok" else "BLOCK",
        scheduler_completed=None,
        scientific_gate_status="not_evaluated",
        side_effect_level="P3_remote_probe",
    )


def gaussian_remote_slurm_smoke(arguments: JsonDict) -> JsonDict:
    authorization = validate_gaussian_smoke_authorization(arguments)
    if authorization.get("status") != "authorized":
        return toolkit.boundary_payload(
            {
                "blockers": ["authorization_ticket_required"],
                "authorization": authorization,
                "policy": "Gaussian execution smoke must run through Slurm on an explicit compute node.",
            },
            status="BLOCK",
            scheduler_completed=False,
            scientific_gate_status="not_evaluated",
            side_effect_level="P5_remote_scheduler_write",
        )
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
    executable = optional_string(arguments.get("executable")) or "g16"
    node = str(arguments["node"]).strip()
    partition = optional_string(arguments.get("partition")) or "compute"
    job_name = optional_string(arguments.get("job_name")) or "g16_mcp_smoke"
    timeout_seconds = int(arguments.get("timeout_seconds") or 180)
    poll_seconds = int(arguments.get("poll_seconds") or min(120, timeout_seconds))
    workdir = optional_string(arguments.get("workdir"))
    workdir_blocker = _gaussian_remote_path_blocker(workdir)
    if workdir_blocker:
        return toolkit.boundary_payload(
            {
                "blockers": [
                    workdir_blocker,
                    "legacy_gaussian_smoke_requires_canonical_task_layout",
                ],
                "policy": "Gaussian smoke requires an explicit task workdir below CHEM_REMOTE_PROJECT_ROOT.",
            },
            status="BLOCK",
            scheduler_completed=False,
            scientific_gate_status="not_evaluated",
            side_effect_level="P5_remote_scheduler_write",
        )
    script = "\n".join(
        [
            "set -euo pipefail",
            f"workdir={quote_linux(workdir)}",
            'workdir="${workdir/#\\$HOME/$HOME}"',
            'workdir="${workdir/#\\~/$HOME}"',
            'workdir="${workdir//\\$USER/$USER}"',
            'mkdir -p "$workdir"',
            'cd "$workdir"',
            "cat > smoke.gjf <<'GJF'",
            "%chk=smoke.chk",
            "#p hf/sto-3g sp",
            "",
            "Chem Compute Gaussian Slurm smoke",
            "",
            "0 1",
            "H 0.0 0.0 0.0",
            "H 0.0 0.0 0.74",
            "",
            "GJF",
            "cat > gaussian_mcp_smoke.sbatch <<'SBATCH'",
            "#!/usr/bin/env bash",
            f"#SBATCH -J {job_name}",
            f"#SBATCH -p {partition}",
            f"#SBATCH -w {node}",
            "#SBATCH -N 1",
            "#SBATCH -n 1",
            "#SBATCH -t 00:03:00",
            "#SBATCH -o smoke.%j.out",
            "#SBATCH -e smoke.%j.err",
            "set -euo pipefail",
            "hostname",
            f"module load {module} >/dev/null 2>&1 || true",
            "echo GAUSS_EXEDIR=$GAUSS_EXEDIR",
            "echo g16root=$g16root",
            "test -w /tmp && echo TMP_WRITE=ok || echo TMP_WRITE=fail",
            f"{executable} < smoke.gjf > smoke.log",
            "SBATCH",
            'jid=$(sbatch --parsable --chdir="$workdir" gaussian_mcp_smoke.sbatch)',
            'echo "JOB_ID=$jid"',
            f"deadline=$((SECONDS + {poll_seconds}))",
            'while [ "$SECONDS" -lt "$deadline" ]; do',
            '  state=$(squeue -h -j "$jid" -o "%T" || true)',
            '  [ -z "$state" ] && break',
            '  echo "STATE=$state"',
            "  sleep 2",
            "done",
            'sacct -j "$jid" --format=JobID,JobName,State,ExitCode,NodeList -P 2>/dev/null || true',
            'echo "WORKDIR=$workdir"',
            "tail -80 smoke.log 2>/dev/null || true",
        ]
    )
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        tool_id="gaussian-slurm-smoke",
        side_effect_level="P5_remote_scheduler_write",
    )
    stdout = str(result.get("stdout") or "")
    normal = "normal termination of gaussian" in stdout.lower()
    job_id_match = re.search(r"JOB_ID=(\d+)", stdout)
    workdir_match = re.search(r"WORKDIR=(.+)", stdout)
    status = "ok" if result.get("status") == "completed" and normal else "BLOCK"
    blockers = [] if status == "ok" else ["gaussian_slurm_smoke_failed"]
    return toolkit.boundary_payload(
        {
            "target": target,
            "node": node,
            "partition": partition,
            "job_id": job_id_match.group(1) if job_id_match else None,
            "workdir": workdir_match.group(1).strip() if workdir_match else workdir,
            "execution": result,
            "authorization": authorization,
            "blockers": blockers,
            "policy": "Gaussian execution was submitted through Slurm to a compute node.",
        },
        status=status,
        scheduler_completed=normal,
        gaussian_normal_termination=normal,
        scientific_gate_status="not_evaluated",
        side_effect_level="P5_remote_scheduler_write",
    )


def remote_validate_compute_authorization(arguments: JsonDict) -> JsonDict:
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    ticket = optional_string(arguments.get("authorization_ticket"))
    if ticket and not ticket_path:
        return toolkit.boundary_payload(
            {
                "authorized": False,
                "mode": "inline_rejected",
                "blockers": ["authorization_ticket_path_required"],
                "allowed_commands": [],
                "allowed_nodes": [],
                "allowed_actions": [],
            },
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    if not ticket_path and not ticket:
        return toolkit.boundary_payload(
            {
                "authorized": False,
                "blockers": ["authorization_ticket_required"],
                "allowed_commands": [],
                "allowed_nodes": [],
                "allowed_actions": [],
            },
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    path = Path(ticket_path).resolve() if ticket_path else None
    if path is not None and not path.exists():
        return toolkit.boundary_payload(
            {
                "authorized": False,
                "blockers": ["authorization_ticket_missing"],
                "ticket_path": str(path),
                "allowed_commands": [],
                "allowed_nodes": [],
                "allowed_actions": [],
            },
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    import yaml

    ticket_data: JsonDict = {}
    if path is not None:
        ticket_data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    allowed_commands = [str(item) for item in ticket_data.get("allowed_commands") or []]
    allowed_actions = [str(item) for item in ticket_data.get("allowed_actions") or []]
    intended_actions = [str(item) for item in arguments.get("intended_actions") or []]
    intended_nodes = [str(item) for item in arguments.get("intended_nodes") or []]
    allowed_nodes = [str(item) for item in (ticket_data.get("allowed_nodes") or intended_nodes)]
    requested_target = optional_string(arguments.get("target")) or str(
        ticket_data.get("target") or ""
    )
    target = normalize_remote_target(requested_target) if requested_target else ""
    ticket_target = (
        normalize_remote_target(str(ticket_data.get("target") or ""))
        if ticket_data.get("target")
        else ""
    )
    blockers: list[str] = []
    if target and ticket_target not in {target, "any", "*"}:
        blockers.append("target_not_allowed")
    missing_actions = [
        action
        for action in intended_actions
        if not compute_action_allowed(
            action, allowed_actions=allowed_actions, allowed_commands=allowed_commands
        )
    ]
    if missing_actions:
        blockers.append("command_not_allowed")
    missing_nodes = [node for node in intended_nodes if allowed_nodes and node not in allowed_nodes]
    if missing_nodes:
        blockers.append("node_not_allowed")
    expires_at = optional_string(ticket_data.get("expires_at"))
    if expires_at and parse_ticket_datetime(expires_at) <= datetime.now(UTC):
        blockers.append("authorization_expired")
    authorized = not blockers
    return toolkit.boundary_payload(
        {
            "authorized": authorized,
            "authorization_id": ticket_data.get("authorization_id"),
            "expires_at": expires_at,
            "ticket_path": str(path) if path is not None else None,
            "target": requested_target,
            "resolved_target": target,
            "ticket_target": ticket_data.get("target"),
            "resolved_ticket_target": ticket_target,
            "allowed_commands": allowed_commands,
            "allowed_nodes": allowed_nodes,
            "allowed_actions": allowed_actions,
            "intended_task_prefix": optional_string(arguments.get("intended_task_prefix")),
            "missing_actions": missing_actions,
            "missing_nodes": missing_nodes,
            "blockers": blockers,
        },
        status="ok" if authorized else "BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def compute_action_allowed(
    action: str, *, allowed_actions: list[str], allowed_commands: list[str]
) -> bool:
    if action in allowed_actions or action in allowed_commands:
        return True
    aliases = {
        "submit_gaussian": {
            "submit_gaussian",
            "submit_gaussian_slurm",
            "submit_canonical_gaussian_task",
            "submit_canonical_slurm",
            "sbatch",
        },
        "monitor_gaussian_job": {"monitor_gaussian_job", "squeue", "scontrol show job", "sacct"},
        "collect_gaussian_outputs": {"collect_gaussian_outputs", "scp", "rsync", "tar"},
    }
    accepted = aliases.get(action, set())
    granted = set(allowed_actions) | set(allowed_commands)
    return bool(accepted & granted)


def gaussian_rewrite_link0_resources(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "local").lower()
    input_path = str(arguments["input_path"])
    output_path = str(arguments["output_path"])
    nprocshared = positive_int(arguments.get("nprocshared"), default=0)
    mem = optional_string(arguments.get("mem"))
    if nprocshared <= 0 and not mem:
        return toolkit.boundary_payload(
            {"blockers": ["nprocshared_or_mem_required"]},
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    if backend == "remote":
        script = gaussian_rewrite_link0_remote_script()
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="python3 -c "
            + quote_linux(script)
            + " "
            + quote_linux(input_path)
            + " "
            + quote_linux(output_path)
            + " "
            + quote_linux(str(nprocshared))
            + " "
            + quote_linux(mem or ""),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            expected_outputs=[],
            tool_id="gaussian-rewrite-link0",
            side_effect_level="P3_remote_file_write",
        )
        if result.get("status") != "completed":
            return toolkit.boundary_payload(
                {"blockers": ["remote_rewrite_failed"], "execution": result},
                status="BLOCK",
                scientific_gate_status="not_evaluated",
                side_effect_level="P3_remote_file_write",
            )
        return toolkit.boundary_payload(
            {
                "backend": "remote",
                "input_path": input_path,
                "output_path": output_path,
                "execution": result,
                "changes": [],
                "section_count": None,
            },
            status="ok",
            scientific_gate_status="not_evaluated",
            side_effect_level="P3_remote_file_write",
        )
    source = Path(input_path).resolve()
    output = Path(output_path).resolve()
    if not source.exists():
        return toolkit.boundary_payload(
            {"blockers": ["input_path_missing"], "input_path": str(source)},
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    original = source.read_text(encoding="utf-8", errors="replace")
    rewritten, changes = rewrite_gaussian_link0_text(
        original,
        nprocshared=nprocshared if nprocshared > 0 else None,
        mem=mem,
        apply_to_all=bool(arguments.get("apply_to_all_link1_sections", True)),
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    write_text_lf(output, rewritten)
    validation = None
    if arguments.get("validate_after_write"):
        validation = toolkit.audit_input_text({"text": rewritten})
    return toolkit.boundary_payload(
        {
            "backend": "local",
            "input_path": str(source),
            "output_path": str(output),
            "section_count": len(split_gaussian_link1_sections(original)),
            "changes": changes,
            "validation": validation,
            "preserved_route_geometry_charge_spin": bool(
                arguments.get("preserve_route_geometry_charge_spin", True)
            ),
            "blockers": [],
        },
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P2_local_file_write",
    )


def split_gaussian_link1_sections(text: str) -> list[str]:
    return re.split(r"(?im)^--Link1--\s*$", text)


def rewrite_gaussian_link0_text(
    text: str, *, nprocshared: int | None, mem: str | None, apply_to_all: bool
) -> tuple[str, list[JsonDict]]:
    sections = split_gaussian_link1_sections(text)
    rewritten_sections = []
    changes: list[JsonDict] = []
    for index, section in enumerate(sections):
        if index > 0 and not apply_to_all:
            rewritten_sections.append(section)
            continue
        rewritten, change = rewrite_gaussian_link0_section(
            section, section_index=index, nprocshared=nprocshared, mem=mem
        )
        rewritten_sections.append(rewritten)
        if change:
            changes.append(change)
    return "\n--Link1--\n".join(rewritten_sections), changes


def rewrite_gaussian_link0_section(
    section: str, *, section_index: int, nprocshared: int | None, mem: str | None
) -> tuple[str, JsonDict | None]:
    lines = section.splitlines()
    old: JsonDict = {}
    new: JsonDict = {}
    route_index = next(
        (idx for idx, line in enumerate(lines) if line.lstrip().startswith("#")), len(lines)
    )
    for idx, line in enumerate(lines[:route_index]):
        key_match = re.match(r"\s*%\s*([A-Za-z0-9_]+)\s*=\s*(.*?)\s*$", line)
        if not key_match:
            continue
        key = key_match.group(1).lower()
        if key in {"nprocshared", "nprocs", "nproc"} and nprocshared is not None:
            old["nprocshared"] = key_match.group(2)
            lines[idx] = f"%nprocshared={nprocshared}"
            new["nprocshared"] = str(nprocshared)
        if key == "mem" and mem is not None:
            old["mem"] = key_match.group(2)
            lines[idx] = f"%mem={mem}"
            new["mem"] = mem
    if nprocshared is not None and "nprocshared" not in new:
        insert_at = route_index
        lines.insert(insert_at, f"%nprocshared={nprocshared}")
        new["nprocshared"] = str(nprocshared)
    if mem is not None and "mem" not in new:
        insert_at = route_index + (1 if nprocshared is not None and "nprocshared" not in old else 0)
        lines.insert(insert_at, f"%mem={mem}")
        new["mem"] = mem
    change = {"section_index": section_index, "old": old, "new": new} if new else None
    trailing = "\n" if section.endswith("\n") else ""
    return "\n".join(lines) + trailing, change


def gaussian_rewrite_link0_remote_script() -> str:
    return (
        "import pathlib, re, sys\n"
        "inp, outp, nproc, mem = sys.argv[1:5]\n"
        "text = pathlib.Path(inp).read_text(encoding='utf-8', errors='replace')\n"
        "sections = re.split(r'(?im)^--Link1--\\s*$', text)\n"
        "def rewrite(sec):\n"
        "    lines = sec.splitlines()\n"
        "    route = next((i for i,l in enumerate(lines) if l.lstrip().startswith('#')), len(lines))\n"
        "    seen_np = seen_mem = False\n"
        "    for i,line in enumerate(lines[:route]):\n"
        "        m = re.match(r'\\s*%\\s*([A-Za-z0-9_]+)\\s*=\\s*(.*?)\\s*$', line)\n"
        "        if not m: continue\n"
        "        key = m.group(1).lower()\n"
        "        if key in {'nprocshared','nprocs','nproc'} and nproc != '0':\n"
        "            lines[i] = f'%nprocshared={nproc}'; seen_np = True\n"
        "        if key == 'mem' and mem:\n"
        "            lines[i] = f'%mem={mem}'; seen_mem = True\n"
        "    if nproc != '0' and not seen_np: lines.insert(route, f'%nprocshared={nproc}')\n"
        "    if mem and not seen_mem: lines.insert(route, f'%mem={mem}')\n"
        "    return '\\n'.join(lines) + ('\\n' if sec.endswith('\\n') else '')\n"
        "pathlib.Path(outp).parent.mkdir(parents=True, exist_ok=True)\n"
        "pathlib.Path(outp).write_text('\\n--Link1--\\n'.join(rewrite(s) for s in sections), encoding='utf-8')\n"
    )


def remote_gaussian_progress(arguments: JsonDict) -> JsonDict:
    job_ids = [str(job_id) for job_id in arguments.get("job_ids") or []]
    from servers import remote_cluster

    scheduler_jobs = []
    if arguments.get("include_scheduler", True):
        if arguments.get("fixture_squeue_stdout") is not None:
            scheduler_jobs = remote_cluster.parse_squeue_rows(
                str(arguments.get("fixture_squeue_stdout") or "")
            )
        else:
            queue = remote_cluster.remote_slurm_queue({"target": arguments.get("target")})
            scheduler_jobs = list(queue.get("jobs") or [])
    fixture_logs = dict(arguments.get("fixture_log_text_by_job_id") or {})
    fixture_stderr = dict(arguments.get("fixture_stderr_by_job_id") or {})
    jobs = []
    for job_id in job_ids:
        scheduler = next((job for job in scheduler_jobs if str(job.get("job_id")) == job_id), {})
        log_text = str(fixture_logs.get(job_id) or "")
        stderr_text = str(fixture_stderr.get(job_id) or "")
        workdir = optional_string(scheduler.get("workdir"))
        log_path = optional_string(dict(arguments.get("log_paths_by_job_id") or {}).get(job_id))
        stderr_path = None
        if not log_text and log_path:
            path = Path(log_path)
            if path.exists():
                log_text = path.read_text(encoding="utf-8", errors="replace")[-200_000:]
        if (not log_text or job_id not in fixture_stderr) and workdir:
            discovered = read_gaussian_progress_artifacts(
                target=optional_string(arguments.get("target")),
                workdir=workdir,
                job_id=job_id,
                timeout_seconds=int(arguments.get("timeout_seconds") or 60),
            )
            if not log_text:
                log_text = str(discovered.get("log_text") or "")
                log_path = optional_string(discovered.get("log_path")) or log_path
            if job_id not in fixture_stderr:
                stderr_text = str(discovered.get("stderr_text") or "")
                stderr_path = optional_string(discovered.get("stderr_path"))
        jobs.append(
            {
                "job_id": job_id,
                "scheduler_state": scheduler.get("state"),
                "scheduler": scheduler,
                "workdir": workdir,
                "log_path": log_path,
                "stderr_path": stderr_path,
                "log_stage": parse_gaussian_progress_log_stage(log_text)
                if arguments.get("include_log_stage", True)
                else {},
                "stderr_empty": stderr_text.strip() == "",
                "stderr_tail": stderr_text,
            }
        )
    return toolkit.boundary_payload(
        {"target": arguments.get("target"), "jobs": jobs, "blockers": []},
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P3_remote_read",
    )


def read_gaussian_progress_artifacts(
    *, target: str | None, workdir: str, job_id: str, timeout_seconds: int
) -> JsonDict:
    local = Path(workdir)
    if local.exists():
        log_path = latest_file(local.glob("*.log"))
        stderr_path = latest_file(local.glob(f"*.{job_id}.err")) or latest_file(local.glob("*.err"))
        return {
            "log_path": str(log_path) if log_path else None,
            "log_text": read_tail_text(log_path, max_chars=200_000) if log_path else "",
            "stderr_path": str(stderr_path) if stderr_path else None,
            "stderr_text": read_tail_text(stderr_path, max_chars=20_000) if stderr_path else "",
        }
    if workdir.startswith("/"):
        safe_job_id = re.sub(r"[^0-9A-Za-z_.-]", "", job_id)
        script = "\n".join(
            [
                f"cd {quote_linux(workdir)} || exit 0",
                "log=$(ls -1t *.log 2>/dev/null | head -1 || true)",
                f"err=$(ls -1t *.{safe_job_id}.err *.err 2>/dev/null | head -1 || true)",
                'echo "__CHEM_LOG_PATH__=${log}"',
                'if [ -n "$log" ]; then tail -c 200000 "$log"; fi',
                'echo "__CHEM_STDERR_PATH__=${err}"',
                'if [ -n "$err" ]; then tail -c 20000 "$err"; fi',
            ]
        )
        result = run_remote_process(
            target=normalize_remote_target(target or "default"),
            remote_command="bash -lc " + quote_linux(script),
            timeout_seconds=timeout_seconds,
            tool_id="remote-gaussian-progress-artifacts",
            side_effect_level="P3_remote_read",
        )
        stdout = str(result.get("stdout") or "")
        log_match = re.search(r"__CHEM_LOG_PATH__=(.*)", stdout)
        stderr_match = re.search(r"__CHEM_STDERR_PATH__=(.*)", stdout)
        log_text = stdout
        stderr_text = ""
        if stderr_match:
            log_text = stdout[: stderr_match.start()]
            stderr_text = stdout[stderr_match.end() :]
        if log_match:
            log_text = log_text[log_match.end() :]
        return {
            "log_path": f"{workdir.rstrip('/')}/{log_match.group(1).strip()}"
            if log_match and log_match.group(1).strip()
            else None,
            "log_text": log_text,
            "stderr_path": f"{workdir.rstrip('/')}/{stderr_match.group(1).strip()}"
            if stderr_match and stderr_match.group(1).strip()
            else None,
            "stderr_text": stderr_text,
            "execution": result,
        }
    return {"log_text": "", "stderr_text": ""}


def latest_file(paths: object) -> Path | None:
    candidates = [path for path in paths if isinstance(path, Path) and path.exists()]
    if not candidates:
        return None
    return max(candidates, key=lambda path: path.stat().st_mtime)


def read_tail_text(path: Path | None, *, max_chars: int) -> str:
    if path is None:
        return ""
    return path.read_text(encoding="utf-8", errors="replace")[-max_chars:]


def parse_gaussian_progress_log_stage(text: str) -> JsonDict:
    from chem_compute_gaussian.log_segments import current_gaussian_segment_text

    text = current_gaussian_segment_text(text)
    link_matches = re.findall(r"Entering Link\s+\d+\s*=\s*([A-Za-z0-9_.-]+)", text)
    scf_matches = re.findall(r"\bCycle\s+(\d+)\b", text, flags=re.I)
    opt_matches = re.findall(r"\bStep number\s+(\d+)\b", text, flags=re.I)
    lower = text.lower()
    markers = []
    for marker in [
        "error termination",
        "wanted a floating point number",
        "requested invalid number of cpus",
    ]:
        if marker in lower:
            markers.append(marker)
    return {
        "current_link": link_matches[-1] if link_matches else None,
        "scf_cycle": int(scf_matches[-1]) if scf_matches else None,
        "opt_step": int(opt_matches[-1]) if opt_matches else None,
        "in_frequency": "freq" in lower or "frequencies --" in lower,
        "error_markers": markers,
    }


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


def gaussian_index_workfiles(arguments: JsonDict) -> JsonDict:
    work_root = Path(str(arguments["work_root"])).resolve()
    if not work_root.exists():
        return toolkit.boundary_payload(
            {"blockers": ["missing_work_root"], "work_root": str(work_root)},
            status="BLOCK",
            scientific_gate_status="not_evaluated",
            side_effect_level="P0_readonly",
        )
    campaign_id = optional_string(arguments.get("campaign_id"))
    remote_root = optional_string(arguments.get("remote_root"))
    scheduler_by_workdir: dict[str, list[JsonDict]] = {}
    if arguments.get("include_scheduler_state"):
        from servers import remote_cluster

        if arguments.get("fixture_squeue_stdout") is not None:
            scheduler_jobs = remote_cluster.parse_squeue_rows(
                str(arguments.get("fixture_squeue_stdout") or "")
            )
        else:
            queue = remote_cluster.remote_slurm_queue({"target": arguments.get("target")})
            scheduler_jobs = list(queue.get("jobs") or [])
        for job in scheduler_jobs:
            workdir = optional_string(job.get("workdir"))
            if workdir:
                scheduler_by_workdir.setdefault(workdir.rstrip("/"), []).append(job)
    tasks: list[JsonDict] = []
    for gjf in sorted(work_root.rglob("*.gjf")):
        task_dir = gjf.parent
        rel_task = task_dir.relative_to(work_root).as_posix()
        review_candidates = list(task_dir.glob("*review*.json"))
        evidence_candidates = [
            *task_dir.glob("*parent*evidence*.json"),
            *task_dir.glob("*evidence*.json"),
        ]
        logs = sorted(task_dir.glob("*.log"))
        outs = sorted(task_dir.glob("*.out"))
        errs = sorted(task_dir.glob("*.err"))
        remote_dir = (
            f"{remote_root.rstrip('/')}/{rel_task}" if remote_root and rel_task else remote_root
        )
        scheduler_jobs_for_task = scheduler_by_workdir.get(str(remote_dir or "").rstrip("/"), [])
        submitted_job_ids = sorted(
            set(re.findall(r"\b\d{4,}\b", rel_task))
            | {str(job.get("job_id")) for job in scheduler_jobs_for_task if job.get("job_id")}
        )
        latest_state = infer_gaussian_index_state(logs=logs, outs=outs, errs=errs)
        active_states = {
            str(job.get("state") or "").upper()
            for job in scheduler_jobs_for_task
            if str(job.get("state") or "").upper() in {"RUNNING", "PENDING", "CONFIGURING"}
        }
        if "RUNNING" in active_states:
            latest_state = "RUNNING"
        elif active_states:
            latest_state = "PENDING"
        blockers = []
        if not review_candidates:
            blockers.append("missing_review")
        if active_states and "missing_review" in blockers:
            blockers.remove("missing_review")
        ready_to_submit = latest_state not in {"COMPLETED", "RUNNING", "PENDING"} and not blockers
        tasks.append(
            {
                "task_name": task_dir.name,
                "relative_task_dir": rel_task,
                "local_input": str(gjf),
                "pre_submit_review": str(review_candidates[0]) if review_candidates else None,
                "parent_evidence": str(evidence_candidates[0]) if evidence_candidates else None,
                "remote_dir": remote_dir,
                "submitted_job_ids": submitted_job_ids,
                "scheduler_jobs": scheduler_jobs_for_task,
                "latest_state": latest_state,
                "ready_to_submit": ready_to_submit,
                "blockers": blockers,
                "has_review": bool(review_candidates),
                "logs": [str(path) for path in logs],
                "scheduler_outputs": [str(path) for path in [*outs, *errs]],
            }
        )
    return toolkit.boundary_payload(
        {
            "campaign_id": campaign_id,
            "work_root": str(work_root),
            "remote_root": remote_root,
            "tasks": tasks,
        },
        status="ok",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )


def infer_gaussian_index_state(*, logs: list[Path], outs: list[Path], errs: list[Path]) -> str:
    for log in reversed(logs):
        text = log.read_text(encoding="utf-8", errors="replace")[-20_000:].lower()
        if "normal termination of gaussian" in text:
            return "COMPLETED"
        if "error termination" in text:
            return "FAILED"
    for err in errs:
        if err.exists() and err.stat().st_size > 0:
            return "REVIEW"
    if outs or logs:
        return "SUBMITTED"
    return "STAGED"


def parse_ticket_datetime(value: str) -> datetime:
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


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


def render_gaussian_batch_sbatch(
    *,
    task_name: str,
    input_file: str,
    partition: str | None,
    node: str | None,
    cpus: int,
    mem: str,
    scratch_root: str,
) -> str:
    lines = [
        "#!/bin/bash",
        f"#SBATCH --job-name={task_name}",
        f"#SBATCH --partition={partition}" if partition else None,
        "#SBATCH --nodes=1",
        "#SBATCH --ntasks=1",
        f"#SBATCH --cpus-per-task={cpus}",
        f"#SBATCH --mem={mem}" if mem and mem != "0" else None,
        "#SBATCH --exclusive",
        f"#SBATCH --nodelist={node}" if node else None,
        f"#SBATCH --output={task_name}.%j.out",
        f"#SBATCH --error={task_name}.%j.err",
        "",
        "set -euo pipefail",
        f"export GAUSS_SCRDIR={quote_linux(scratch_root)}/$SLURM_JOB_ID",
        'mkdir -p "$GAUSS_SCRDIR"',
        f"g16 < {quote_linux(input_file)} > {quote_linux(Path(input_file).stem + '.log')}",
    ]
    return "\n".join(line for line in lines if line is not None) + "\n"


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


def validate_gaussian_smoke_authorization(arguments: JsonDict) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    if token:
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "blockers": ["authorization_ticket_path_required"],
        }
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if ticket_path:
        return validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=["gaussian_remote_slurm_smoke", "submit_gaussian", "sbatch"],
            target=normalize_remote_target(optional_string(arguments.get("target"))),
            remote_paths=[str(arguments["workdir"])] if arguments.get("workdir") else [],
            resources=dict(arguments.get("resources") or {}),
            require_remote_namespace=True,
        )
    return {"status": "missing"}


def gaussian_check_chk(arguments: JsonDict) -> JsonDict:
    backend = optional_string(arguments.get("backend")) or "local"
    chk_path = str(arguments["chk_path"])
    if backend in {"remote", "ssh"}:
        module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
        command = "\n".join(
            [
                f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
                f"test -f {quote_linux(chk_path)}",
                f"chkchk {quote_linux(chk_path)} >/dev/null",
            ]
        )
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
            tool_id="chkchk",
            side_effect_level="P3_remote_read",
        )
        return toolkit.boundary_payload(
            {**result, **_developer_utility_boundary("chkchk")},
            status="ok" if result.get("status") == "completed" else "BLOCK",
            side_effect_level="P3_remote_read",
        )
    path = Path(chk_path).resolve()
    if not path.exists():
        return _block(
            "missing_input",
            {
                "path": str(path),
                "tool": "chkchk",
                **_developer_utility_boundary("chkchk"),
            },
        )
    fchk_path = Path(str(arguments["fchk_path"])).resolve() if arguments.get("fchk_path") else None
    log_path = Path(str(arguments["log_path"])).resolve() if arguments.get("log_path") else None
    fchk = checkpoint_sidecar_summary(fchk_path)
    log = gaussian_log_sidecar_summary(log_path)
    final_geometry = (
        parse_fchk_final_geometry(fchk_path) if fchk_path and fchk_path.exists() else {}
    )
    return toolkit.boundary_payload(
        {
            "path": str(path),
            "size": path.stat().st_size,
            "chk": {"path": str(path), "exists": True, "size": path.stat().st_size},
            "fchk": fchk,
            "log": log,
            "consistency": {
                "normal_termination": log.get("normal_termination"),
                "fchk_available": fchk.get("exists"),
                "chk_available": True,
            },
            "final_geometry": final_geometry,
            **_developer_utility_boundary("checkpoint_summary"),
        },
        status="ok",
        side_effect_level="P0_readonly",
    )


def gaussian_formchk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="formchk",
        inputs=[str(arguments["chk_path"])],
        outputs=[str(arguments["fchk_path"])],
        remote_args=[str(arguments["chk_path"]), str(arguments["fchk_path"])],
        local_args=[str(arguments["chk_path"]), str(arguments["fchk_path"])],
    )


def gaussian_unfchk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="unfchk",
        inputs=[str(arguments["fchk_path"])],
        outputs=[str(arguments["chk_path"])],
        remote_args=[str(arguments["fchk_path"]), str(arguments["chk_path"])],
        local_args=[str(arguments["fchk_path"]), str(arguments["chk_path"])],
    )


def gaussian_extract_geometry_from_chk(arguments: JsonDict) -> JsonDict:
    return _gaussian_file_utility(
        arguments,
        utility="newzmat",
        inputs=[str(arguments["chk_path"])],
        outputs=[],
        remote_args=["-ichk", str(arguments["chk_path"]), "-oxyz", "-"],
        local_args=["-ichk", str(arguments["chk_path"]), "-oxyz", "-"],
    )


def checkpoint_sidecar_summary(path: Path | None) -> JsonDict:
    if path is None:
        return {"exists": False, "path": None}
    return {
        "exists": path.exists(),
        "path": str(path),
        "size": path.stat().st_size if path.exists() and path.is_file() else None,
    }


def gaussian_log_sidecar_summary(path: Path | None) -> JsonDict:
    if path is None:
        return {"exists": False, "path": None, "normal_termination": None}
    if not path.exists():
        return {"exists": False, "path": str(path), "normal_termination": None}
    text = path.read_text(encoding="utf-8", errors="replace")
    return {
        "exists": True,
        "path": str(path),
        "size": path.stat().st_size,
        "normal_termination": "normal termination of gaussian" in text.lower(),
    }


def parse_fchk_final_geometry(path: Path) -> JsonDict:
    text = path.read_text(encoding="utf-8", errors="replace")
    atom_match = re.search(r"Number of atoms\s+I\s+(\d+)", text)
    coord_match = re.search(r"Current cartesian coordinates\s+R\s+N=\s*(\d+)", text)
    atom_count = int(atom_match.group(1)) if atom_match else None
    coord_count = int(coord_match.group(1)) if coord_match else None
    return {
        "source": str(path),
        "atom_count": atom_count,
        "coordinate_count": coord_count,
        "coordinate_triplets": coord_count // 3 if coord_count else None,
        "coordinate_count_matches_atoms": bool(
            atom_count is not None and coord_count is not None and coord_count == atom_count * 3
        ),
    }


def cube_handler(kind: str):
    def _handler(arguments: JsonDict) -> JsonDict:
        cube_arg = {
            "density": "density=scf",
            "spin": "spin=scf",
            "esp": "potential=scf",
            "mo": f"mo={int(arguments.get('mo') or 1)}",
        }[kind]
        return _gaussian_file_utility(
            arguments,
            utility="cubegen",
            inputs=[str(arguments["fchk_path"])],
            outputs=[str(arguments["cube_path"])],
            remote_args=[
                "0",
                cube_arg,
                str(arguments["fchk_path"]),
                str(arguments["cube_path"]),
                optional_string(arguments.get("grid")) or "0",
                "h",
            ],
            local_args=[
                "0",
                cube_arg,
                str(arguments["fchk_path"]),
                str(arguments["cube_path"]),
                optional_string(arguments.get("grid")) or "0",
                "h",
            ],
        )

    return _handler


def gaussian_restart_from_chk(arguments: JsonDict) -> JsonDict:
    args = dict(arguments)
    args["route"] = optional_string(args.get("route")) or "# opt restart geom=check guess=read"
    args["raw_text"] = "\n".join(
        [
            str(args["route"]),
            "",
            optional_string(args.get("title")) or "Chem Compute Gaussian restart from checkpoint",
            "",
            "",
        ]
    )
    return toolkit.write_gaussian_input("input", args)


def _checkpoint_render(arguments: JsonDict, job_keyword: str) -> JsonDict:
    args = dict(arguments)
    method = optional_string(args.get("method")) or "B3LYP"
    basis = optional_string(args.get("basis")) or "6-31G(d)"
    args["route"] = (
        optional_string(args.get("route"))
        or f"# {job_keyword} {method}/{basis} geom=check guess=read"
    )
    args["raw_text"] = "\n".join(
        [
            str(args["route"]),
            "",
            optional_string(args.get("title"))
            or f"Chem Compute Gaussian {job_keyword} from checkpoint",
            "",
            "",
        ]
    )
    return toolkit.write_gaussian_input("input", args)


def _gaussian_file_utility(
    arguments: JsonDict,
    *,
    utility: str,
    inputs: list[str],
    outputs: list[str],
    remote_args: list[str],
    local_args: list[str],
) -> JsonDict:
    backend = optional_string(arguments.get("backend")) or "local"
    missing = [path for path in inputs if not _input_exists(path, backend)]
    if missing:
        return _block(
            "missing_input",
            {
                "missing_inputs": missing,
                "tool": utility,
                **_developer_utility_boundary(utility),
            },
        )
    if backend in {"remote", "ssh"}:
        side_effect_level = "P4_remote_file_write" if outputs else "P3_remote_read"
        if outputs:
            authorization = remote_validate_compute_authorization(
                {
                    "target": arguments.get("target"),
                    "authorization_ticket": arguments.get("authorization_ticket"),
                    "authorization_ticket_path": arguments.get("authorization_ticket_path"),
                    "intended_actions": [utility],
                }
            )
            if not authorization.get("authorized"):
                return toolkit.boundary_payload(
                    {
                        "status": "BLOCK",
                        "tool": utility,
                        "authorization": authorization,
                        "blockers": authorization.get("blockers")
                        or ["authorization_ticket_required"],
                        **_developer_utility_boundary(utility),
                    },
                    status="BLOCK",
                    scientific_gate_status="not_evaluated",
                    side_effect_level=side_effect_level,
                )
        module = optional_string(arguments.get("module")) or "Gaussian/16.A03"
        workdir = optional_string(arguments.get("workdir"))
        cd = f"cd {quote_linux(workdir)}" if workdir else ":"
        command = "\n".join(
            [
                f"module load {quote_linux(module)} >/dev/null 2>&1 || true",
                cd,
                "command -v " + quote_linux(utility),
                f"{quote_linux(utility)} " + " ".join(quote_linux(arg) for arg in remote_args),
            ]
        )
        result = run_remote_process(
            target=optional_string(arguments.get("target")),
            remote_command="bash -lc " + quote_linux(command),
            timeout_seconds=int(arguments.get("timeout_seconds") or 300),
            tool_id=utility,
            side_effect_level=side_effect_level,
        )
        return toolkit.boundary_payload(
            {**result, **_developer_utility_boundary(utility)},
            status="ok" if result.get("status") == "completed" else "BLOCK",
            scheduler_completed=None,
            side_effect_level=side_effect_level,
        )
    executable = local_command_path(utility)
    if executable == utility and not _command_found(utility):
        return _block(
            "missing_command",
            {"tool": utility, **_developer_utility_boundary(utility)},
        )
    result = run_process(
        command=[executable, *local_args],
        workdir=optional_string(arguments.get("workdir")) or tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 300),
        expected_outputs=outputs,
        tool_id=utility,
        env_id="local",
        side_effect_level="P2_local_file_write" if outputs else "P0_readonly",
        qualification_boundary="Gaussian utility execution only",
    )
    return toolkit.boundary_payload(
        {**result, **_developer_utility_boundary(utility)},
        status="ok" if result.get("status") == "completed" else "BLOCK",
        side_effect_level="P2_local_file_write" if outputs else "P0_readonly",
    )


def _input_exists(path: str, backend: str) -> bool:
    if backend in {"remote", "ssh"}:
        return True
    return Path(path).resolve().exists()


def _command_found(command: str) -> bool:
    from shutil import which

    return which(command) is not None


def _developer_utility_boundary(utility: str) -> JsonDict:
    return {
        "execution_surface": "developer_utility_only",
        "utility": utility,
        "formal_capability_ref": "capability.gaussian.checkpoint_postprocess",
        "formal_product_node_created": False,
        "qualification_ceiling": "developer_tool_execution_only",
    }


def _block(reason: str, payload: JsonDict | None = None) -> JsonDict:
    return toolkit.boundary_payload(
        {**(payload or {}), "blockers": [reason]},
        status="BLOCK",
        scientific_gate_status="not_evaluated",
        side_effect_level="P0_readonly",
    )
