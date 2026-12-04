"""Router tool declarations with explicit callable bindings from the host."""
from __future__ import annotations

from typing import Any

from canonical_parsing import canonical_parser_schema
from chem_compute_core.execution_lifecycle import ExecutionActionKind
from chem_compute_core.execution_mode import (
    ExecutionMode,
    active_execution_mode,
    configured_execution_mode,
)
from chem_compute_md.msd_profile import GromacsMsdParameters
from chem_compute_md.rdf_profile import GromacsRdfParameters
from chem_mcp_shared import JsonDict, ToolSpec
from cluster_jobsub import JOBSUB_SCHEMA
from mcp_profiles import MCP_DISCOVERY_DETAILS as MCP_DISCOVERY_DETAILS
from mcp_profiles import MCP_DISCOVERY_STAGE_TOOLS as MCP_DISCOVERY_STAGE_TOOLS
from mcp_profiles import REGISTERED_RECIPE_IDS as REGISTERED_RECIPE_IDS
from mcp_schemas import mcp_discovery_output_schema as mcp_discovery_output_schema
from mcp_schemas import mcp_invocation_output_schema as mcp_invocation_output_schema
from mcp_schemas import object_schema as object_schema
from mcp_schemas import passthrough_object_schema as passthrough_object_schema
from mcp_schemas import project_facade_output_schema as project_facade_output_schema
from mcp_schemas import (
    remote_collection_source_attestation_schema as remote_collection_source_attestation_schema,
)
from project_background import background_monitor_tools, submission_monitor_options_schema
from project_tasks import TASK_INTENT_SCHEMA
from servers.adsorption_policy_schema import adsorption_policy_schema_properties
from servers.authorization import execution_source_schema


def materials_project_router_tools(_handlers: dict[str, Any]) -> list[ToolSpec]:
    def delegate(structure_tool: str):
        def call(arguments: JsonDict) -> JsonDict:
            mode = active_execution_mode() or configured_execution_mode()
            result = _handlers['chem_compute_call_tool'](
                {
                    "server": "structure",
                    "tool": structure_tool,
                    "arguments": dict(arguments),
                    "execution_mode": mode.value,
                }
            )
            if result.get("call_status") != "ok":
                error = result.get("error")
                error = error if isinstance(error, dict) else {}
                return {
                    "status": result.get("result_status") or "failed",
                    "blockers": [error.get("code") or "materials_project_tool_call_failed"],
                    "details": error.get("details") or {},
                }
            payload = result.get("result")
            return payload if isinstance(payload, dict) else {"status": "unknown"}

        return call

    common_annotations = {
        "readOnlyHint": True,
        "destructiveHint": False,
        "idempotentHint": True,
        "openWorldHint": True,
    }
    return [
        ToolSpec(
            name="chem_compute_mp_status",
            description=(
                "Check MP SDK, API key, network, and live authentication independently "
                "through the internal structure tools."
            ),
            input_schema=object_schema({}),
            handler=delegate("mp_status"),
            annotations={"title": "Check Materials Project access", **common_annotations},
        ),
        ToolSpec(
            name="chem_compute_mp_search",
            description=(
                "Search Materials Project by formula, chemical system, or comma-delimited "
                "Robocrystallographer keywords."
            ),
            input_schema=object_schema(
                {"query": {"type": "string", "minLength": 1}}, required=["query"]
            ),
            handler=delegate("mp_search"),
            annotations={"title": "Search Materials Project", **common_annotations},
        ),
        ToolSpec(
            name="chem_compute_mp_fetch",
            description="Fetch one Materials Project entry by ID, formula, or chemical system.",
            input_schema=object_schema(
                {"idx": {"type": "string", "minLength": 1}}, required=["idx"]
            ),
            handler=delegate("mp_fetch"),
            annotations={"title": "Fetch a Materials Project entry", **common_annotations},
        ),
        ToolSpec(
            name="chem_compute_mp_fetch_many",
            description=(
                "Fetch up to 100 Materials Project entries by comma-separated IDs, formulas, "
                "or chemical systems."
            ),
            input_schema=object_schema(
                {
                    "str_idxs": {"type": "string", "minLength": 1},
                    "limit_one_per_chemsys": {"type": "boolean", "default": False},
                },
                required=["str_idxs"],
            ),
            handler=delegate("mp_fetch_many"),
            annotations={"title": "Fetch Materials Project entries", **common_annotations},
        ),
        ToolSpec(
            name="chem_compute_mp_fetch_all",
            description=(
                "Fetch all Materials Project summary entries with the official MCP metadata "
                "fields. The result may be very large."
            ),
            input_schema=object_schema({}),
            handler=delegate("mp_fetch_all"),
            annotations={"title": "Fetch all Materials Project summaries", **common_annotations},
        ),
        ToolSpec(
            name="chem_compute_mp_get_phase_diagram_from_elements",
            description="Get an MP phase diagram for a chemical system.",
            input_schema=object_schema(
                {
                    "elements": {"type": "string", "minLength": 1},
                    "thermo_type": {
                        "type": "string",
                        "enum": ["GGA_GGA+U", "GGA_GGA+U_R2SCAN", "R2SCAN"],
                        "default": "GGA_GGA+U_R2SCAN",
                    },
                },
                required=["elements"],
            ),
            handler=delegate("mp_get_phase_diagram_from_elements"),
            annotations={"title": "Get Materials Project phase diagram", **common_annotations},
        ),
    ]


def compute_router_tools(_handlers: dict[str, Any]) -> list[ToolSpec]:
    from chem_compute_vasp.modeling import StructureScreeningWorkflowRequest
    from servers.vasp_submission_outputs import SubmissionOutputsRequest

    native_output_schema = SubmissionOutputsRequest.model_json_schema()
    native_output_definitions = native_output_schema.pop("$defs", {})
    project_source_attestation_schema = remote_collection_source_attestation_schema()
    project_source_attestation_definitions = project_source_attestation_schema.pop("$defs", {})
    source_attestation_schema = remote_collection_source_attestation_schema()
    source_attestation_definitions = source_attestation_schema.pop("$defs", {})
    return [
        *router_discovery_tools(_handlers),
        *project_prepare_tools(_handlers, StructureScreeningWorkflowRequest),
        *project_action_tools(_handlers, native_output_definitions, native_output_schema, project_source_attestation_definitions, project_source_attestation_schema),
        *real_run_tools(_handlers, native_output_definitions, native_output_schema, source_attestation_definitions, source_attestation_schema),
        *campaign_tools(_handlers),
        *research_tools(_handlers),
        *advice_tools(_handlers),
    ]


def router_discovery_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_list_servers",
            description=(
                "List all Chem Compute MCP domain servers available through the lightweight "
                "compute router."
            ),
            input_schema=object_schema({}),
            handler=_handlers['chem_compute_list_servers'],
        ),
        ToolSpec(
            name="chem_compute_authority_status",
            description=(
                "Read the current project authorization setup. This is read-only and reports "
                "the safe project/evidence/database paths and a next-step diagnosis when "
                "persistent authority is unavailable."
            ),
            input_schema=object_schema({}),
            handler=_handlers['chem_compute_authority_status'],
            annotations={
                "title": "Check project authorization setup",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="chem_compute_list_tools",
            description=(
                "Discover a workflow stage or one named tool on a Chem Compute server. "
                "Use server=chem-compute for directly exposed project tools. For engine tools, "
                "use the engine server name and the stage to get a compact index, then request "
                "detail=full for a chosen tool. Reuse its schema during the workflow."
            ),
            input_schema=object_schema(
                {
                    "server": {"type": "string"},
                    "tool": {
                        "type": "string",
                        "description": (
                            "Optional canonical tool name. Supplying it limits discovery to "
                            "one tool and is recommended before requesting detail=full."
                        ),
                    },
                    "detail": {
                        "type": "string",
                        "enum": list(MCP_DISCOVERY_DETAILS),
                        "description": (
                            "Use index for tool names and short descriptions (the stage default), "
                            "summary for field names (the daily profile default), or full for schemas."
                        ),
                    },
                    "stage": {"type": "string", "enum": list(MCP_DISCOVERY_STAGE_TOOLS)},
                    "if_schema_version": {
                        "type": "string",
                        "description": "Reuse the cached response for this exact query if its version matches.",
                    },
                    "refresh": {
                        "type": "boolean",
                        "default": False,
                        "description": "Refresh discovery after a tool list or schema change.",
                    },
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["server"],
            ),
            handler=_handlers['chem_compute_list_tools'],
            output_schema=mcp_discovery_output_schema(),
            annotations={
                "title": "List Chem Compute MCP tools",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
            examples=({"server": "remote-cluster"},),
        ),
        ToolSpec(
            name="chem_compute_call_tool",
            description=(
                "Call one tool on any Chem Compute MCP domain server through a stable router. "
                "The target tool keeps its original side-effect and authorization behavior. "
                "This router is for domain-server tools. For project tools, call the exposed "
                "chem_compute_project_* tool directly; for dedicated remote-cluster operations, "
                "call that exposed remote tool directly rather than routing it here. If a response "
                "contains dedicated_remote_tool_required, rediscover the remote-cluster tools and "
                "invoke the named capability directly; it is a routing restriction, not a missing "
                "remote capability. Supply the task's explicit remote_root when a target path is used. "
                "Use for remote_slurm_queue, remote_node_status, remote_vasp_progress, "
                "classify_vasp_campaign, vasp_validate_input_set, "
                "preflight_vasp_submission_strategy, remote_submit_canonical_vasp_task, "
                "remote_submit_gaussian_slurm, remote_job_detail, "
                "gaussian_audit_modredundant, gaussian_parse_log_summary, mp_status, "
                "mp_search, mp_fetch, mp_fetch_many, mp_fetch_all, "
                "mp_get_phase_diagram_from_elements, and related Chem Compute tools."
            ),
            input_schema=object_schema(
                {
                    "server": {"type": "string"},
                    "tool": {"type": "string"},
                    "arguments": {"type": "object"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                    "decision_context": {"type": "object"},
                    "execution_binding": {
                        "type": "object",
                        "properties": {
                            "attempt_ref": {"type": "string"},
                            "action_id": {"type": "string"},
                            "action_kind": {
                                "type": "string",
                                "enum": [item.value for item in ExecutionActionKind],
                            },
                            "attempt_number": {"type": "integer", "minimum": 1},
                            "authorization_ref": {
                                "type": "object",
                                "properties": {
                                    "ref_id": {"type": "string"},
                                    "ref_type": {"type": "string"},
                                },
                                "required": ["ref_id", "ref_type"],
                                "additionalProperties": False,
                            },
                            "input_refs": {
                                "type": "array",
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "ref_id": {"type": "string"},
                                        "ref_type": {"type": "string"},
                                    },
                                    "required": ["ref_id", "ref_type"],
                                    "additionalProperties": False,
                                },
                                "minItems": 1,
                            },
                            "input_sha256": {"type": "string", "pattern": "^[0-9a-fA-F]{64}$"},
                            "idempotency_key": {"type": "string"},
                            "run_ref": {"type": "object"},
                            "scheduler_job_ref": {"type": "object"},
                            "artifact_refs": {"type": "array"},
                            "parser_receipt_ref": {"type": "object"},
                            "qualification_result_ref": {"type": "object"},
                            "failure_ref": {"type": "object"},
                            "failure_reason": {"type": "string"},
                        },
                        "required": [
                            "attempt_ref",
                            "action_kind",
                            "authorization_ref",
                            "input_refs",
                            "input_sha256",
                        ],
                        "additionalProperties": False,
                    },
                },
                required=["server", "tool"],
            ),
            handler=_handlers['chem_compute_call_tool'],
            output_schema=mcp_invocation_output_schema(),
            examples=(
                {
                    "server": "remote-cluster",
                    "tool": "remote_targets",
                    "arguments": {},
                },
            ),
        ),
        *materials_project_router_tools(_handlers),
        *_handlers["project_task_tools"](
            _handlers['run_remote_process'],
            facade={
                "prepare": _handlers['chem_compute_project_prepare'],
                "submit": _handlers['chem_compute_project_submit'],
                "collect": _handlers['chem_compute_project_collect'],
            },
        ),
        *background_monitor_tools(),
    ]


def project_prepare_tools(_handlers, StructureScreeningWorkflowRequest) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_project_prepare",
            description=(
                "Prepare one task inside an explicitly named project. Pass project_root and task_id. "
                "For remote work, also pass the exact target and authorized remote_root/workdir; "
                "the MCP will not guess a cluster path. This is a compact "
                "user-facing facade over the existing engine preflight handlers; it does not "
                "submit jobs and does not accept internal execution-binding fields. Local VASP "
                "preparation prefers installed VASPKIT for compatible meshes and the configured PBE library. For daily "
                "remote VASP, local_bundle_dir/input_bundle_arguments use the daily staging adapter; "
                "when POSCAR, INCAR and KPOINTS are project-local but POTCAR is absent, that adapter "
                "can generate and verify POTCAR remotely with the configured VASPKIT profile. "
                "source_directory selects the native workbench path, which requires a complete local "
                "POSCAR/INCAR/KPOINTS/POTCAR bundle. Only redacted POTCAR integrity metadata is returned. "
                "Controlled execution remains blocked until its bundle gate can bind that remote POTCAR."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "receipt_detail": {"type": "string", "enum": ["summary", "full"]},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "minLength": 1},
                    "task_intent": TASK_INTENT_SCHEMA,
                    **{key: {"type": "string", "minLength": 1, "maxLength": 128}
                       for key in ("objective_ref", "research_question_ref", "branch_ref")},
                    "display_name": {"type": "string", "description": "Stable human-readable system and calculation purpose; sequence is allocated automatically."},
                    "remote_name": {"type": "string", "description": "English counterpart bound once to display_name."},
                    "input_revision_reason": {"type": "string", "maxLength": 160},
                    "input_path": {"type": "string", "description": "Project-relative native source file for the shared local workbench application."},
                    "source_directory": {"type": "string", "description": "Project-relative directory of complete native input files; preparation snapshots these into a new run."},
                    "input_paths": {"type": "array", "items": {"type": "string"}},
                    "jobsub": JOBSUB_SCHEMA,
                    **adsorption_policy_schema_properties(),
                    "task_family": {"type": "string"},
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "structure_path": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string", "description": "Absolute task input directory on the selected remote target; pass the exact path for existing project tasks."},
                    "remote_root": {"type": "string", "description": "Absolute authorized project root on the selected remote target. Pass it explicitly for remote work; the MCP does not guess a project root."},
                    "input_file": {"type": "string"},
                    "mpi_library": {"type": "string"},
                    "mpi_type": {"type": "string"},
                    "launcher": {"type": "string", "enum": ["srun", "mpirun"]},
                    "authorized_nodes": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "Optional VASP node allowlist to carry from prepare into submit.",
                    },
                    "remote_input_sources": {"type": "object"},
                    "scientific_spec": {
                        "type": "object",
                        "description": "Gaussian molecular preparation requires explicit route or method+basis, integer charge/multiplicity; freq/opt_freq also explicit temperature (K) and pressure (atm), or declared in route. Optional extra_route/title/checkpoint. No scientific settings are inferred.",
                    },
                    "tpr_path": {"type": "string"},
                    "deffnm": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "campaign_root": {"type": "string"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object", "description": "Explicit scheduler resources. Supply nodes, ntasks, partition, walltime, and memory when the selected daily adapter requires them; site defaults are not inferred."},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "input_bundle_arguments": {
                        "type": "object",
                        "description": "For daily remote Gaussian: exactly one molecular source, smiles or a readable structure_path (plain XYZ in Angstrom, single 3D MOL/SDF); the source may be outside project_root and is read-only, while generated inputs stay in the project. Renders and stages a new input before preflight; existing remote gjf/com remains supported when absent. For VASP: input bundle compiler options. Set parameter_reasons to record why chosen INCAR values apply and vasp_version when the target executable version is known. For native KPOINTS set vaspkit_kspacing (2*pi/Angstrom) and kpoints_strategy, omitting a fixed kpoints mesh. A named vaspkit_incar_template selects native INCAR. selective_dynamics_policy assigns every zero-based POSCAR atom index to one role group and selects fixed, mobile, bottom_layers, or z_range constraints; bottom_layers uses only the selected group, so fixed catalyst particles and mobile adsorbates are handled independently. Resulting POSCAR T/F markers are audited against the exact policy. Local preparation can use PBE_PATH in ~/.vaspkit to generate missing POTCAR with VASPKIT. Remote preparation can defer POTCAR to cluster VASPKIT. POTCAR receipts contain redacted metadata.",
                    },
                    "candidate_source": {
                        "type": "object",
                        "description": "Hash-bound source identity for an explicitly selected VASP candidate; retained locally with the task and verified against POSCAR, never uploaded as a runtime file.",
                    },
                    "neb_path": {
                        "type": "object",
                        "description": "Complete hash-bound NEB path returned by the modeling interpolation/optimization entry. Preserves endpoints and every ordered image; prepare checks the existing NEB review before writing inputs and never submits.",
                    },
                    "materialize_arguments": {"type": "object"},
                    "system_asset_ref": {"type": "string"},
                    "topology_ref": {"type": "string"},
                    "coordinate_ref": {"type": "string"},
                    "force_field_ref": {"type": "string"},
                    "box_ref": {"type": "string"},
                    "backend_profile_ref": {"type": "string"},
                    "trajectory_ref": {"type": "string"},
                    "structure": {"type": "string"},
                    "model": {"type": "string"},
                    "weight_ref": {"type": "string"},
                    "live_probe": {"type": "boolean"},
                    "preflight_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id", "engine"],
            ),
            handler=_handlers['chem_compute_project_prepare'],
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Prepare a project task",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_structure_screen",
            description=(
                "Run the local ASE EMT or explicitly selected local MLIP candidate prescreen from "
                "either a checked structure manifest or an explicit adsorbate modeling request "
                "that generates its manifest through the existing VASP candidate tool. MLIP "
                "requests bind a local weight path and SHA-256, device, and optional bounded "
                "optimizer settings. Return stable Top-K, force/model provenance, and an in-memory "
                "VASP prepare preview. Manifest issuer authenticity is not verified. "
                "This operation never writes files, uploads inputs, submits jobs, materializes "
                "POTCAR, or establishes scientific qualification."
            ),
            input_schema=StructureScreeningWorkflowRequest.model_json_schema(),
            handler=_handlers['chem_compute_project_structure_screen'],
            annotations={
                "title": "Screen structure candidates",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": False,
            },
        ),
    ]


def project_action_tools(_handlers, native_output_definitions, native_output_schema, project_source_attestation_definitions, project_source_attestation_schema) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_project_status",
            description=(
                "Observe one task's live scheduler state with a lightweight read-only query. "
                "Use execute=false for a preview. Set include_progress=true for bounded "
                "VASP/Gaussian engine progress and failure diagnostics, or "
                "include_intermediate=true for a provisional result from one running job."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "receipt_detail": {"type": "string", "enum": ["summary", "full"]},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    **{key: {"type": "string", "minLength": 1, "maxLength": 128}
                       for key in ("objective_ref", "research_question_ref", "branch_ref")},
                    "engine": {"type": "string", "minLength": 1},
                    "workdir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "tpr_path": {"type": "string"},
                    "deffnm": {"type": "string"},
                    "job_name": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "include_scheduler": {"type": "boolean"},
                    "include_progress": {"type": "boolean", "default": False},
                    "include_intermediate": {"type": "boolean", "default": False},
                    "require_authenticated_source": {"type": "boolean"},
                    "manifest_path": {"type": "string"},
                    "execute": {"type": "boolean", "default": True},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id"],
            ),
            handler=_handlers['chem_compute_project_status'],
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Read project task status",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_submit",
            description=(
                "Submit one project task through the engine-specific runner. Always pass project_root, "
                "task_id and engine. For remote work pass the exact target, authorized remote_root and "
                "task workdir. The user supplies "
                "project/task/engine inputs; internal authorization and lifecycle fields are generated "
                "by the router, while remote submission remains explicitly opt-in. Daily remote "
                "VASP can prepare, stage and submit complete local inputs in one call. Daily remote "
                "Gaussian can generate, stage and submit a molecular input when its source and "
                "scientific settings are complete. For remote calls, supply the explicit project_root, "
                "remote_root and task workdir; resources such as walltime and memory are never guessed. "
                "If passing reviewed_slurm_script, also pass its exact SHA-256 and resources that "
                "match its scheduler directives. Use prepare first when the task input identity has "
                "not yet been registered; execute will fail closed rather than submit unpinned inputs."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "receipt_detail": {"type": "string", "enum": ["summary", "full"]},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "minLength": 1},
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "task_family": {"type": "string"},
                    "request_id": {"type": "string"},
                    "submission_locator": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string", "description": "Absolute authorized root on the selected remote target. Pass it explicitly; the MCP does not guess cluster project paths."},
                    "local_bundle_dir": {
                        "type": "string",
                        "description": "Daily remote VASP input bundle directory inside the project.",
                    },
                    "input_bundle_arguments": {
                        "type": "object",
                        "description": "Daily remote VASP bundle compiler options, including poscar_content or poscar_path and explicit INCAR, k-point and potential choices. For daily remote Gaussian, supply exactly one smiles or structure_path molecular source with explicit scientific_spec settings.",
                    },
                    "expected_input_identity": {
                        "type": "object",
                        "description": "Prepared VASP/Gaussian/GROMACS input hashes used to stop submission if remote files changed after preparation.",
                    },
                    "task_intent": TASK_INTENT_SCHEMA,
                    **{key: {"type": "string", "minLength": 1, "maxLength": 128}
                       for key in ("objective_ref", "research_question_ref", "branch_ref")},
                    "display_name": {"type": "string"},
                    "remote_name": {"type": "string"},
                    "reviewed_slurm_script": {
                        "type": "string",
                        "description": "Exact reviewed UTF-8 Slurm script for an individual daily VASP submit. Supply its SHA-256 and matching explicit scheduler resources. The validator accepts supported long options and common aliases (-n/-N/-p/-J/-t/-c/-w/-o/-e/-x/-D); --chdir must equal remote_workdir. The script remains byte-identical and owns its startup checks. Run prepare first when this task has no saved verified input identity.",
                    },
                    "jobsub": JOBSUB_SCHEMA,
                    "reviewed_slurm_script_sha256": {
                        "type": "string",
                        "pattern": "^[a-fA-F0-9]{64}$",
                    },
                    "input_file": {"type": "string"},
                    "mpi_library": {"type": "string"},
                    "mpi_type": {"type": "string"},
                    "launcher": {"type": "string", "enum": ["srun", "mpirun"]},
                    "scheduler_dependency": {"type": "string"},
                    "authorized_nodes": {"type": "array", "items": {"type": "string"}},
                    "scientific_spec": {"type": "object"},
                    "tpr_path": {"type": "string"},
                    "deffnm": {"type": "string"},
                    "job_name": {
                        "type": "string",
                        "description": "Slurm job name. For daily VASP, defaults to the logical task ID.",
                    },
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "project_lease_path": {"type": "string", "description": "Existing project lease whose target, operation, paths and explicit resource scope authorize this request."},
                    "lease_id": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "structures": {
                        "type": "array",
                        "minItems": 1,
                        "items": {"type": "string"},
                        "description": "New MLIP batch structure references. manifest_path selects the new manifest output; no separate prepare call is needed.",
                    },
                    "logical_task_id": {"type": "string"},
                    "parameters": {"type": "object"},
                    "resources": {"type": "object", "description": "Explicit Slurm resources. Daily VASP submit requires nodes, ntasks (or whole-node max_ntasks), partition, walltime and memory when enforced by its adapter, plus authorized_nodes when pinning hosts. Values must match reviewed Slurm directives. The MCP does not assume UNLIMITED walltime or a memory default. For one heterogeneous whole node use nodes=1, whole_node=true, max_ntasks=<CPU ceiling>, partition=<comma-separated allowed partitions>, and optional exclude_nodes=[...], omitting ntasks. MPI ranks come from SLURM_CPUS_ON_NODE at runtime."},
                    "submit_arguments": {"type": "object"},
                    **adsorption_policy_schema_properties(),
                    "execute": {"type": "boolean"},
                    "background_monitor": {
                        "type": "boolean",
                        "description": "Enable or disable background Slurm terminal follow-up. When omitted, it starts automatically when this calling Codex session can be bound.",
                    },
                    "codex_thread_id": {
                        "type": "string",
                        "description": "Target Codex thread for background follow-up. SDK calls bind this to host-provided request metadata. Slurm monitoring never infers a chat from shared process environment; only legacy direct VASP calls may use the validated CODEX_THREAD_ID compatibility source. If no binding is available, submission is preserved and monitor registration reports failure.",
                    },
                    "monitor_max_seconds": {
                        "type": "integer",
                        "minimum": 60,
                        "maximum": 604800,
                        "default": 86400,
                        "description": "Maximum lifetime of the detached background monitor.",
                    },
                    "monitor_poll_seconds": {
                        "type": "integer",
                        "minimum": 15,
                        "maximum": 3600,
                        "default": 180,
                        "description": "Seconds between read-only Slurm observations.",
                    },
                    "monitor_options": submission_monitor_options_schema(),
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id", "engine"],
            ),
            handler=_handlers['chem_compute_project_submit'],
            output_schema=project_facade_output_schema(compact_submit=True),
            annotations={
                "title": "Submit a project task",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_collect",
            description=(
                "Collect outputs for one project task through the engine-specific transfer boundary. "
                "Use execute=true to collect, or omit it to preview. Add parse=true to collect "
                "remote VASP outputs or one Gaussian log and parse them in the same call."
            ),
            input_schema={
                **object_schema(
                    {
                        "run_id": {"type": "string"},
                        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                        "project_root": {"type": "string", "minLength": 1},
                        "task_id": {"type": "string", "minLength": 1},
                        **{key: {"type": "string", "minLength": 1, "maxLength": 128}
                           for key in ("objective_ref", "research_question_ref", "branch_ref")},
                        "engine": {"type": "string", "minLength": 1},
                        "task_family": {"type": "string"},
                        "workdir": {"type": "string"},
                        "remote_workdir": {"type": "string"},
                        "remote_root": {
                            "type": "string",
                            "description": "Remote project root for read-only artifact collection.",
                        },
                        "tpr_path": {"type": "string"},
                        "deffnm": {"type": "string"},
                        "job_name": {"type": "string"},
                        "module": {"type": "string"},
                        "executable": {"type": "string"},
                        "local_dir": {"type": "string"},
                        "backend": {"type": "string"},
                        "target": {"type": "string"},
                        "artifact_names": {"type": "array", "items": {"type": "string"}},
                        "parse": {"type": "boolean", "default": False},
                        "analysis_kind": {
                            "type": "string",
                            "enum": ["output", "convergence", "dos", "neb", "log"],
                            "description": "Parser choice with parse=true. Defaults to VASP output or Gaussian log.",
                        },
                        "gaussian_log_name": {
                            "type": "string",
                            "description": "Gaussian log to collect and parse. A single artifact_names entry also selects the log.",
                        },
                        "receipt_detail": {"type": "string", "enum": ["summary", "full"]},
                        "project_lease_path": {"type": "string"},
                        "lease_id": {"type": "string"},
                        "manifest_path": {"type": "string"},
                        "logical_task_id": {"type": "string"},
                        "parameters": {"type": "object"},
                        "resources": {"type": "object"},
                        "collect_arguments": {"type": "object"},
                        "require_authenticated_source": {"type": "boolean"},
                        "collector": {"type": "string", "enum": ["vasp_submission"]},
                        "submission_output": native_output_schema,
                        "source_attestation": project_source_attestation_schema,
                        "dry_run": {"type": "boolean"},
                        "execute": {"type": "boolean"},
                        "execution_mode": {
                            "type": "string",
                            "enum": [item.value for item in ExecutionMode],
                            "default": ExecutionMode.ASSIST.value,
                        },
                    },
                    required=["task_id"],
                ),
                "$defs": {**native_output_definitions, **project_source_attestation_definitions},
            },
            handler=_handlers['chem_compute_project_collect'],
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Collect project task outputs",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_project_analyze",
            description=(
                "Run one bounded MD energy/MSD/RDF analysis with cluster GROMACS, parse a Gaussian "
                "log, or inspect collected VASP outputs/DOS from the project/cluster, then return "
                "non-promoting observations plus scientific warnings."
            ),
            input_schema=object_schema(
                {
                    "run_id": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "project_root": {"type": "string", "minLength": 1},
                    "task_id": {"type": "string", "minLength": 1},
                    "engine": {"type": "string", "enum": ["md", "gaussian", "vasp"]},
                    **{key: {"type": "string", "minLength": 1, "maxLength": 128}
                       for key in ("objective_ref", "research_question_ref", "branch_ref")},
                    "workdir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {
                        "type": "string",
                        "description": "Remote project root for read-only artifact collection.",
                    },
                    "tpr_path": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "runtime_prefix": {"type": "string", "minLength": 1},
                    "analysis_kind": {
                        "type": "string",
                        "enum": ["energy", "msd", "rdf", "log", "output", "convergence", "dos", "neb", "band", "band_gap"],
                    },
                    "analysis_name": {"type": "string", "description": "Analysis object and purpose; versions are siblings."},
                    **GromacsRdfParameters.model_json_schema()["properties"],
                    **GromacsMsdParameters.model_json_schema()["properties"],
                    "dos_projection": {"type": "string", "enum": ["total", "spd", "element_spd"]},
                    "dos_elements": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                    "analysis_source_path": {"type": "string"},
                    "analysis_output_name": {"type": "string"},
                    "analysis_selection": {"type": "string"},
                    "analysis_index_path": {"type": "string"},
                    "log_path": {"type": "string"},
                    "gaussian_log_name": {"type": "string"},
                    "vasp_output_dir": {"type": "string"},
                    "artifact_names": {"type": "array", "items": {"type": "string"}},
                    "task_family": {"type": "string"},
                    "parser": {
                        "type": "string",
                        "description": "VASPKIT supports total DOS, element-resolved DOS, bands (task_family=hybrid for task 252), and band_gap. Remote execution uses the job directory and returns derived artifact metadata and summaries.",
                    },
                    "local_dir": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "resources": {"type": "object"},
                    "analyze_arguments": {"type": "object"},
                    "authorization_ticket_path": {"type": "string"},
                    "require_authenticated_source": {"type": "boolean"},
                    "execute": {"type": "boolean"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                        "default": ExecutionMode.ASSIST.value,
                    },
                },
                required=["task_id"],
            ),
            handler=_handlers['chem_compute_project_analyze'],
            output_schema=project_facade_output_schema(),
            annotations={
                "title": "Analyze a project computation result",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
    ]


def real_run_tools(_handlers, native_output_definitions, native_output_schema, source_attestation_definitions, source_attestation_schema) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_real_run_plan",
            description=(
                "Plan mode-appropriate Chem Compute MCP steps for a real run "
                "without executing side effects or promoting scientific success."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "task_family": {"type": "string"},
                    "execution_mode": {
                        "type": "string",
                        "enum": [item.value for item in ExecutionMode],
                    },
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_plan'],
        ),
        ToolSpec(
            name="chem_compute_real_run_preflight",
            description=(
                "Plan or delegate submit-readiness checks for a VASP or Gaussian real run "
                "through existing MCP tools without approving final inputs."
            ),
            input_schema=passthrough_object_schema(
                {
                    "engine": {"type": "string"},
                    "workdir": {"type": "string"},
                    "manifest_path": {"type": "string"},
                    "task_family": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                    "target_arguments": {"type": "object"},
                    "preflight_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_preflight'],
        ),
        ToolSpec(
            name="chem_compute_real_run_submit",
            description=(
                "Plan or delegate authorized VASP/Gaussian submission through existing MCP "
                "submit tools while preserving authorization and non-promotion boundaries."
            ),
            input_schema=passthrough_object_schema(
                {
                    "engine": {"type": "string"},
                    "request_id": {"type": "string"},
                    "submission_locator": {"type": "string"},
                    "submission_ref": {
                        "type": "object",
                        "properties": {
                            "ref_id": {"type": "string"},
                            "ref_type": {"type": "string"},
                        },
                        "required": ["ref_id", "ref_type"],
                        "additionalProperties": False,
                    },
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "target_arguments": {"type": "object"},
                    "submit_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                    "background_monitor": {"type": "boolean"},
                    "codex_thread_id": {"type": "string"},
                    "monitor_max_seconds": {"type": "integer", "minimum": 60, "maximum": 604800},
                    "monitor_poll_seconds": {"type": "integer", "minimum": 15, "maximum": 3600},
                    "monitor_options": submission_monitor_options_schema(),
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_submit'],
        ),
        ToolSpec(
            name="chem_compute_real_run_status",
            description=(
                "Read scheduler and engine progress for a VASP or Gaussian run through existing "
                "MCP tools without treating scheduler completion as scientific success."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "queue_workdir_prefix": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "workdirs": {"type": "array", "items": {"type": "string"}},
                    "include_scheduler": {"type": "boolean"},
                    "include_progress": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "execute": {"type": "boolean"},
                    "scheduler_arguments": {"type": "object"},
                    "progress_arguments": {"type": "object"},
                    "snapshot_arguments": {"type": "object"},
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_status'],
        ),
        ToolSpec(
            name="chem_compute_real_run_preview",
            description=(
                "Plan or execute a bounded read-only remote file preview through existing MCP "
                "tail/log tools without promoting preview text to evidence."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "target": {"type": "string"},
                    "backend": {"type": "string"},
                    "path": {"type": "string"},
                    "log_path": {"type": "string"},
                    "lines": {"type": "integer", "minimum": 1, "maximum": 5000},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_preview'],
        ),
        ToolSpec(
            name="chem_compute_real_run_collect",
            description=(
                "By default, return a dry-run preview for VASP or Gaussian artifact collection. "
                "Set execute=true to opt into authorized transfer; an explicit dry_run=true "
                "always remains a preview and skips authorization and transfer. "
                "Choose collector=canonical_local with canonical_input to verify and import "
                "local source bytes for four-engine parsing, without remote transfer or "
                "authenticating the original source issuer. Choose collector=vasp_submission "
                "with submission_output for original signed service/native collection and "
                "bounded byte reads; remote identity comes from original history. Set "
                "require_authenticated_source=true to fail closed unless the signed source "
                "path is selected. A generic source_attestation is accepted only as a "
                "strict envelope; collection remains blocked until a trusted verifier is configured."
            ),
            input_schema={
                **object_schema(
                    {
                        "engine": {"type": "string"},
                        "collector": {
                            "type": "string",
                            "enum": ["canonical_local", "vasp_submission"],
                        },
                        "canonical_input": canonical_parser_schema(),
                        "submission_output": native_output_schema,
                        "source_attestation": source_attestation_schema,
                        "target": {"type": "string"},
                        "backend": {"type": "string"},
                        "remote_workdir": {"type": "string"},
                        "local_dir": {"type": "string"},
                        "artifact_names": {"type": "array", "items": {"type": "string"}},
                        "dry_run": {"type": "boolean"},
                        "authorization_ticket": {"type": "string"},
                        "authorization_ticket_path": {"type": "string"},
                        "execute": {"type": "boolean"},
                        "require_authenticated_source": {"type": "boolean"},
                    },
                    required=["engine"],
                ),
                "$defs": {**native_output_definitions, **source_attestation_definitions},
                "allOf": [
                    {
                        "if": {
                            "properties": {"collector": {"const": "canonical_local"}},
                            "required": ["collector"],
                        },
                        "then": {"required": ["canonical_input"]},
                        "else": {
                            "if": {
                                "properties": {"collector": {"const": "vasp_submission"}},
                                "required": ["collector"],
                            },
                            "then": {
                                "required": ["submission_output"],
                                "properties": {"engine": {"const": "vasp"}},
                            },
                            "else": {"required": ["remote_workdir", "local_dir"]},
                        },
                    }
                ],
            },
            handler=_handlers['chem_compute_real_run_collect'],
            annotations={
                "title": "Collect real-run artifacts",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_real_run_parse",
            description=(
                "Parse outputs with existing parser tools or explicitly select canonical "
                "four-engine engineering parsing with verified local source receipts. "
                "Select parser=vasp_submission with submission_output for actual directory "
                "parsing of pinned original service outputs; select remote bytes (default) or "
                "four pinned completed local materializations. Both preview by default and "
                "require explicit execute=true and bounded byte budgets. Local source recovery "
                "uses read-only history/files without transport or current write-ticket issuance; "
                "parsing uses a private temporary external snapshot."
            ),
            input_schema={
                **object_schema(
                    {
                        "engine": {"type": "string"},
                        "parser": {"type": "string"},
                        "canonical_input": canonical_parser_schema(),
                        "submission_output": native_output_schema,
                        "path": {"type": "string"},
                        "log_text": {"type": "string"},
                        "max_bytes": {"type": "integer"},
                        "execute": {"type": "boolean"},
                        "dry_run": {"type": "boolean"},
                    },
                    required=["engine"],
                ),
                "$defs": native_output_definitions,
                "allOf": [
                    {
                        "if": {
                            "properties": {"parser": {"const": "vasp_submission"}},
                            "required": ["parser"],
                        },
                        "then": {
                            "required": ["submission_output"],
                            "properties": {
                                "engine": {"const": "vasp"},
                                "submission_output": {
                                    "properties": {"operation": {"const": "parse"}},
                                    "required": ["operation"],
                                },
                            },
                        },
                    }
                ],
            },
            handler=_handlers['chem_compute_real_run_parse'],
        ),
        ToolSpec(
            name="chem_compute_real_run_qualify",
            description=(
                "Assess results through existing gates or canonical four-engine engineering "
                "assessment bound to the persisted parser receipt; claims remain prohibited."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "parser": {"type": "string"},
                    "canonical_input": canonical_parser_schema(),
                    "task_family": {"type": "string"},
                    "workdir": {"type": "string"},
                    "gate_tool": {"type": "string"},
                    "gate_arguments": {"type": "object"},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_qualify'],
        ),
        ToolSpec(
            name="chem_compute_real_run_record",
            description=(
                "Plan or append a real-run execution record through the authorization MCP "
                "without promoting the record to scientific evidence. An explicitly identified "
                "SSH fallback requires its lease-bounded command digest, target, workdir, resources, "
                "dry-run flag, and scheduler receipt. For an actual successful SSH submit, pass "
                "execute=true, dry_run=false, job_receipt.status (for example submitted), "
                "job_receipt.return_code=0, and job_receipt.job_id or job_ids, plus run_id, command, "
                "command_sha256, target, remote_workdir, resources and the existing project_lease_path. "
                "Supply project_root and task_id to bind the verified receipt to the existing task and "
                "its retained input hashes. A preview is not a persisted execution record."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "project_root": {"type": "string"},
                    "task_id": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "ticket_path": {"type": "string"},
                    "run_id": {"type": "string", "description": "Unique identifier for the external run or submit attempt."},
                    "command": {"type": "string", "description": "Exact command that was executed; its SHA-256 must match command_sha256."},
                    "status": {"type": "string", "description": "Observed execution status; for a successful submit pair this with a successful job_receipt."},
                    "job_id": {"type": "string"},
                    "job_ids": {"type": "array", "items": {"type": "string"}},
                    "return_code": {"type": "integer"},
                    "stdout_summary": {"type": "string"},
                    "stderr_summary": {"type": "string"},
                    "artifact_ids": {"type": "array", "items": {"type": "string"}},
                    "scp_artifacts": {
                        "type": "array",
                        "minItems": 1,
                        "maxItems": 32,
                        "description": "Already retrieved SCP files to hash and record for this task and job.",
                        "items": object_schema(
                            {
                                "name": {"type": "string", "minLength": 1},
                                "local_path": {"type": "string", "minLength": 1},
                                "sha256": {"type": "string", "pattern": "^[a-fA-F0-9]{64}$"},
                            },
                            required=["name", "local_path", "sha256"],
                        ),
                    },
                    "outcome_summary": {"type": "string"},
                    "resource_usage_summary": {"type": "string"},
                    "qualification_status": {"type": "string"},
                    "append_registry": {"type": "boolean"},
                    "execute": {"type": "boolean"},
                    "target": {"type": "string"},
                    **execution_source_schema(),
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_record'],
        ),
        ToolSpec(
            name="chem_compute_real_run_cancel",
            description=(
                "Plan or delegate an authorization-gated real-run cancellation through existing "
                "remote MCP tools without bypassing scheduler authorization."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "task_id": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "target": {"type": "string"},
                    "scheduler": {"type": "string"},
                    "job_id": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "execute": {"type": "boolean"},
                },
                required=["engine"],
            ),
            handler=_handlers['chem_compute_real_run_cancel'],
        ),
    ]


def campaign_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_campaign_validate_ledger",
            description="Validate an engine-neutral campaign task ledger and classify ready/blocked tasks.",
            input_schema=object_schema({"ledger": {"type": "object"}}, required=["ledger"]),
            handler=_handlers['chem_compute_campaign_validate_ledger'],
        ),
        ToolSpec(
            name="chem_compute_campaign_evaluate_resource_policy",
            description="Evaluate generic node/resource policy constraints against normalized node and job snapshots.",
            input_schema=object_schema(
                {
                    "nodes": {"type": "array", "items": {"type": "object"}},
                    "active_jobs": {"type": "array", "items": {"type": "object"}},
                    "policy": {"type": "object"},
                },
                required=["nodes", "policy"],
            ),
            handler=_handlers['chem_compute_campaign_evaluate_resource_policy'],
        ),
        ToolSpec(
            name="chem_compute_campaign_idempotency_check",
            description="Check whether a campaign task already has an active equivalent job before submit/rehome.",
            input_schema=object_schema(
                {
                    "task": {"type": "object"},
                    "active_jobs": {"type": "array", "items": {"type": "object"}},
                    "ledger_tasks": {"type": "array", "items": {"type": "object"}},
                },
                required=["task"],
            ),
            handler=_handlers['chem_compute_campaign_idempotency_check'],
        ),
        ToolSpec(
            name="chem_compute_campaign_discover_artifacts",
            description="Discover common local campaign artifacts from a task workdir with confidence labels.",
            input_schema=object_schema(
                {"workdir": {"type": "string"}, "engine": {"type": "string"}},
                required=["workdir"],
            ),
            handler=_handlers['chem_compute_campaign_discover_artifacts'],
        ),
        ToolSpec(
            name="chem_compute_campaign_plan_followups",
            description="Normalize gate status and produce task-family-aware required follow-up actions.",
            input_schema=object_schema({"task": {"type": "object"}}, required=["task"]),
            handler=_handlers['chem_compute_campaign_plan_followups'],
        ),
        ToolSpec(
            name="chem_compute_campaign_record_recovery_lineage",
            description="Record a generic recovery lineage entry and whether the scientific system changed.",
            input_schema=object_schema(
                {
                    "parent_task": {"type": "object"},
                    "recovery_task": {"type": "object"},
                    "failure_class": {"type": "string"},
                    "changed_parameters": {"type": "object"},
                },
                required=["parent_task", "recovery_task"],
            ),
            handler=_handlers['chem_compute_campaign_record_recovery_lineage'],
        ),
        ToolSpec(
            name="chem_compute_campaign_plan_dag",
            description="Classify ready, blocked, active, and closed tasks from an engine-neutral DAG.",
            input_schema=object_schema({"tasks": {"type": "array", "items": {"type": "object"}}}),
            handler=_handlers['chem_compute_campaign_plan_dag'],
        ),
        ToolSpec(
            name="chem_compute_campaign_evaluate_triggers",
            description="Evaluate generic metric triggers for conditional campaign expansion or closure.",
            input_schema=object_schema(
                {
                    "metrics": {"type": "object"},
                    "triggers": {"type": "array", "items": {"type": "object"}},
                }
            ),
            handler=_handlers['chem_compute_campaign_evaluate_triggers'],
        ),
        ToolSpec(
            name="chem_compute_campaign_evidence_matrix",
            description="Build a conclusion/evidence matrix from task gates and evidence records.",
            input_schema=object_schema({"tasks": {"type": "array", "items": {"type": "object"}}}),
            handler=_handlers['chem_compute_campaign_evidence_matrix'],
        ),
        ToolSpec(
            name="chem_compute_campaign_hash_manifest",
            description="Write-free SHA-256 transfer/hash manifest for local campaign artifact paths.",
            input_schema=object_schema(
                {
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "source_root": {"type": "string"},
                },
                required=["paths"],
            ),
            handler=_handlers['chem_compute_campaign_hash_manifest'],
        ),
        ToolSpec(
            name="chem_compute_campaign_plan_candidate_structures",
            description=(
                "Build an engine-neutral candidate-structure manifest from slab/site, "
                "adsorption, fragment, or scan seeds without writing files or running compute."
            ),
            input_schema=object_schema(
                {
                    "campaign_id": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "seeds": {"type": "array", "items": {"type": "object"}},
                },
                required=["seeds"],
            ),
            handler=_handlers['chem_compute_campaign_plan_candidate_structures'],
        ),
    ]


def research_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_research_list_plans",
            description=(
                "Read-only discovery of project-local research plans. Returns safe plan summaries, "
                "the existing resume token only for waiting plans, and fixed skip diagnostics for "
                "corrupt records; never executes, resumes, polls, or changes a plan. "
                "Use explicit project_root and objective_ref in a new session to read the canonical "
                "goal, full plan details, branches, evidence gaps and associated tasks before observing jobs."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string", "minLength": 1},
                    "objective_ref": {"type": "string", "minLength": 1},
                    "status": {
                        "type": "string",
                        "enum": [
                            "blocked",
                            "cancelled",
                            "completed",
                            "executing",
                            "failed",
                            "needs_information",
                            "partial_failed",
                            "planned",
                            "review",
                            "waiting",
                            "unknown",
                        ],
                    },
                    "limit": {"type": "integer", "minimum": 1, "maximum": 100},
                }
            ),
            handler=_handlers['chem_compute_research_list_plans'],
            annotations={
                "title": "Discover saved research plans",
                "readOnlyHint": True,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="chem_compute_research_orchestrate",
            description=(
                "Single internal orchestration entry for Codex: turn the user's research question, "
                "characterization, materials, and allowed resources into an inspectable plan, then "
                "optionally run prepare/submit/monitor/collect/analyze through existing project tools. "
                "The registered recipes are vasp.collect-analyze.v1, "
                "vasp.structure-screening.v1, vasp.adsorbate-structure-screening.v1, "
                "vasp.candidate-lifecycle.v1, vasp.adsorption-screening-lifecycle.v1, vasp.neb-lifecycle.v1, vasp.phonon-lifecycle.v1, "
                "vasp.elastic-lifecycle.v1, vasp.defect-lifecycle.v1, gaussian.lifecycle.v1, "
                "md.gromacs-lifecycle.v1, and ml.random-forest-compute.v1. "
                "Each recipe declares its own recipe_inputs, stage dependencies, and side-effect "
                "levels; values bind through declarations and validated predecessor receipts. "
                "The collect-analyze recipe only collects explicitly named existing VASP outputs "
                "and analyzes the verified local copy; it does not submit a calculation. "
                "Users do not prepare task graphs or tool calls. Preview is the default; execute=true "
                "may submit within existing project authorization, never invents scientific parameters, "
                "and requires durable plan/receipt saves. Unsupported routes remain previews."
                " execution_backend=queue explicitly binds registered VASP recipe stages to the "
                "existing durable queue and runner; dispatch_limit bounds ready-stage dispatches "
                "per call (default 1, maximum 20); 0 saves/enqueues the plan without executing an adapter, "
                "for a bounded project workflow worker to continue. Preview never enqueues or dispatches."
            ),
            input_schema=object_schema(
                {
                    "research_question": {"type": "string", "minLength": 1},
                    "objective_ref": {"type": "string", "minLength": 1},
                    "user_goal_summary": {"type": "string", "minLength": 1, "maxLength": 1024},
                    "scope_manifest": {
                        "type": "object", "required": ["branches"],
                        "description": "Agent interpretation, maximum 131072 UTF-8 bytes. Preserve comparisons, causal relationships, depth, exclusions, uncovered_scope, blocking_unknowns; branches carry branch_ref, research_question_ref, question and required. Routing hints never define the full user scope.",
                        "properties": {"branches": {"type": "array", "items": {
                            "type": "object", "required": ["branch_ref", "research_question_ref", "question"],
                            "properties": {key: {"type": "string", "minLength": 1}
                                           for key in ("branch_ref", "research_question_ref", "question")},
                        }}},
                    },
                    "goal_revision_source": {"type": "string", "minLength": 1},
                    "branch_updates": {"type": "array", "items": {"type": "object"}},
                    "complete_objective": {"type": "boolean"},
                    "objective_update_only": {"type": "boolean", "description": "Save a user revision or branch evidence review without deriving or executing another plan."},
                    "branch_ref": {"type": "string", "minLength": 1},
                    "research_question_ref": {"type": "string", "minLength": 1},
                    "characterization": {
                        "oneOf": [
                            {"type": "string"},
                            {"type": "array", "items": {"type": "string"}},
                            {"type": "object"},
                        ]
                    },
                    "materials": {"type": "array", "items": {"type": "string"}},
                    "available_resources": {"type": "object"},
                    "project_root": {"type": "string", "minLength": 1},
                    "recipe_id": {
                        "type": "string",
                        "enum": list(REGISTERED_RECIPE_IDS),
                        "description": "One of the finite recipes exposed by the current registry.",
                    },
                    "recipe_inputs": {"type": "object"},
                    "execution_backend": {"type": "string", "enum": ["direct", "queue"]},
                    "dispatch_limit": {"type": "integer", "minimum": 0, "maximum": 20},
                    "steps": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "step_id": {"type": "string", "minLength": 1},
                                "tool_name": {"type": "string", "minLength": 1},
                                "arguments": {"type": "object"},
                                "depends_on": {"type": "array", "items": {"type": "string"}},
                                "after_terminal": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                    "description": "Wait for a submit-parent monitor's confirmed terminal job identity; no successful-data dependency.",
                                },
                                "stage_kind": {"type": "string"},
                                "resume_policy": {"type": "string"},
                                "terminal_statuses": {"type": "array", "items": {"type": "string"}},
                                "poll_after_seconds": {"type": ["integer", "null"], "minimum": 0},
                                "result_requirements": {
                                    "type": "array",
                                    "items": {"type": "string"},
                                },
                            },
                            "required": ["step_id", "tool_name"],
                            "additionalProperties": False,
                        },
                    },
                    "execute": {"type": "boolean"},
                },
                required=["research_question", "available_resources"],
            ),
            handler=_handlers['chem_compute_research_orchestrate'],
            annotations={
                "title": "Coordinate a research calculation",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_research_continue",
            description=(
                "Continue a previously waiting research plan from its project-local plan record. "
                "The current monitor stage is invoked again; completed prerequisite stages are not "
                "repeated, and collection/analysis remain blocked until a terminal observation exists."
                " Queued plans require execute=true to advance and rotate resume_token after "
                "each bounded call; repeating the same token returns the saved outcome."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string", "minLength": 1},
                    "plan_id": {"type": "string", "minLength": 1},
                    "resume_token": {"type": "string", "minLength": 1},
                    "execute": {"type": "boolean"},
                    "dispatch_limit": {"type": "integer", "minimum": 0, "maximum": 20},
                },
                required=["project_root", "plan_id", "resume_token"],
            ),
            handler=_handlers['chem_compute_research_continue'],
            annotations={
                "title": "Continue a research calculation",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": False,
                "openWorldHint": True,
            },
        ),
        ToolSpec(
            name="chem_compute_research_replan",
            description=(
                "Validate answers to a saved clarification plan and persist a new read-only "
                "plan with parent lineage. Answers are bound to request_id and answer_type; "
                "the parent is never overwritten, project tools are never called, and execute "
                "is not supported by this entry. Scientific decisions, authorization and "
                "dispatch remain separate gates."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string", "minLength": 1},
                    "parent_plan_id": {"type": "string", "minLength": 1},
                    "answers": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "request_id": {"type": "string", "minLength": 1},
                                "value": {},
                            },
                            "required": ["request_id", "value"],
                            "additionalProperties": False,
                        },
                    },
                    "execute": {"type": "boolean"},
                },
                required=["project_root", "parent_plan_id", "answers"],
            ),
            handler=_handlers['chem_compute_research_replan'],
            annotations={
                "title": "Replan from clarification answers",
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
    ]


def advice_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="chem_compute_text_input_hygiene",
            description=(
                "Scan or normalize current-workdir computational text inputs for LF, UTF-8 BOM, "
                "and binary-safe role handling across schedulers, VASP, Gaussian, ORCA, CP2K, "
                "QE, LAMMPS, GROMACS, xTB/CREST, and manifests."
            ),
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "mode": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "preflight_issue_status": {"type": "string"},
                    "treat_potcar_as_text_input": {"type": "boolean"},
                    "max_file_bytes": {"type": "integer"},
                    "timeout_seconds": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers['chem_compute_text_input_hygiene'],
        ),
        ToolSpec(
            name="chem_compute_recommend_engine_settings",
            description=(
                "Build a read-only, research-backed engine settings recommendation package. "
                "The router emits a Codex/web/literature evidence search plan, gates caller-supplied "
                "external evidence, and delegates implemented engine recommendations such as VASP."
            ),
            input_schema=object_schema(
                {
                    "engine": {"type": "string"},
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "task_family": {"type": "string"},
                    "system_type": {"type": "string"},
                    "structure_path": {"type": "string"},
                    "method_profile": {"type": "string"},
                    "surface_axis": {"type": "string"},
                    "adsorbate_indices": {"type": "array", "items": {"type": "integer"}},
                    "slab_indices": {"type": "array", "items": {"type": "integer"}},
                    "fixed_layer_count": {"type": "integer", "minimum": 1},
                    "evidence_mode": {"type": "string"},
                    "external_evidence_results": {"type": "array", "items": {"type": "object"}},
                    "include_element_magmom": {"type": "boolean"},
                    "magnetic_order": {"type": "object"},
                    "bare_slab_workdir": {"type": "string"},
                    "slab_match_distance_angstrom": {"type": "number", "exclusiveMinimum": 0},
                    "aimd_temperature_schedule": {"type": "object"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["engine", "workdir"],
            ),
            handler=_handlers['chem_compute_recommend_engine_settings'],
        ),
        ToolSpec(
            name="chem_compute_side_effect_policy",
            description="Return the shared side-effect level contract used by Chem Compute MCP tools.",
            input_schema=object_schema({}),
            handler=_handlers['chem_compute_side_effect_policy'],
        ),
    ]
