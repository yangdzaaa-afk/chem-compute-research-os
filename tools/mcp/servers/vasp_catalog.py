"""VASP tool and schema declarations with explicitly supplied handlers."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from chem_mcp_shared import JsonDict, ToolSpec, object_schema

from servers.adsorption_policy_schema import adsorption_policy_schema_properties
from servers.parser_checkpoint_inspection import parser_checkpoint_inspection_tool
from servers.vasp_daily_publication import tools as vasp_daily_publication_tools
from servers.vasp_electrochemistry_tools import tools as vasp_electrochemistry_tools
from servers.vasp_modeling_tools import vasp_modeling_tools
from servers.vasp_submission_archive import tools as vasp_submission_archive_tools
from servers.vasp_submission_materialization import tools as vasp_submission_materialization_tools
from servers.vasp_submission_outputs import tools as vasp_submission_output_tools


def vasp_submit_chain_schema_properties(_handlers: dict[str, Any]) -> JsonDict:
    return {
        **adsorption_policy_schema_properties(),
        "structure_package_ref": {"type": "string"},
        "source_artifact_ref": {"type": "string"},
        "canonical_object_ref": {"type": "string"},
        "conversion_receipt_ref": {"type": "string"},
        "lineage_ref": {"type": "string"},
        "task_family_structure_gate_ref": {"type": "string"},
        "task_family_structure_gate_status": {"type": "string"},
        "structure_package_summary": {"type": "object"},
        "research_decision_package_ref": {"type": "string"},
        "method_decision_ref": {"type": "string"},
        "modeling_decision_ref": {"type": "string"},
        "parameter_decision_set_ref": {"type": "string"},
        "manual_reproduction_mode": {"type": "boolean"},
        "manual_parameter_source_ref": {"type": "string"},
        "manual_user_parameter_ref": {"type": "string"},
        "manual_reproduction_qualification_ceiling": {"type": "string"},
        "manual_reproduction_forbid_auto_upgrade": {"type": "boolean"},
        "manual_reproduction_contract": {"type": "object"},
        "parameter_reasons": {
            "type": "object",
            "additionalProperties": {"type": "string", "minLength": 1},
        },
        "adsorbate_indices": {
            "type": "array",
            "items": {"type": "integer", "minimum": 0},
            "minItems": 1,
            "uniqueItems": True,
        },
        "slab_indices": {
            "type": "array",
            "items": {"type": "integer", "minimum": 0},
            "minItems": 1,
            "uniqueItems": True,
        },
        "fixed_layer_indices": {
            "type": "array",
            "items": {"type": "integer", "minimum": 0},
            "minItems": 1,
            "uniqueItems": True,
        },
        "selective_dynamics_policy": {"type": "object"},
        "require_selective_dynamics": {"type": "boolean"},
        "min_adsorbate_height": {"type": "number", "exclusiveMinimum": 0},
        "min_adsorbate_slab_distance": {"type": "number", "exclusiveMinimum": 0},
        "min_lateral_image_distance": {"type": "number", "exclusiveMinimum": 0},
        "min_vacuum_thickness": {"type": "number", "exclusiveMinimum": 0},
        "input_bundle_ref": {"type": "string"},
        "input_bundle_manifest_ref": {"type": "string"},
        "input_bundle_gate_ref": {"type": "string"},
        "input_bundle_gate_status": {"type": "string"},
        "final_input_materialization_preflight_ref": {"type": "string"},
        "materialization_authorization_preview_ref": {"type": "string"},
        "input_bundle_summary": {"type": "object"},
    }


def vasp_submission_locator_schema_properties(_handlers: dict[str, Any]) -> JsonDict:
    return {
        "request_id": {"type": "string", "minLength": 1},
        "submission_locator": {"type": "string", "minLength": 1},
        "submission_ref": object_schema(
            {
                "ref_id": {"type": "string", "minLength": 1},
                "ref_type": {"type": "string", "minLength": 1},
            },
            required=["ref_id", "ref_type"],
        ),
    }


def vasp_neb_parser_schema_properties(_handlers: dict[str, Any]) -> JsonDict:
    return {
        "workdir": {"type": "string"},
        "remote_workdir": {"type": "string"},
        "backend": {"type": "string", "enum": ["local", "remote"]},
        "target": {"type": "string"},
        "fixture_stdout": {"type": "string"},
        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
    }


def tools(_handlers: dict[str, Any]) -> list[ToolSpec]:
    return [
        *specialized_tools(_handlers),
        *readiness_and_summary_tools(_handlers),
        *neb_tools(_handlers),
        *family_gate_tools(_handlers),
        *output_tools(_handlers),
        *settings_and_input_tools(_handlers),
        *execution_tools(_handlers),
    ]


def specialized_tools(_handlers) -> list[ToolSpec]:
    return [
        *vasp_daily_publication_tools(),
        *vasp_electrochemistry_tools(),
        *vasp_modeling_tools(),
        *vasp_submission_output_tools(),
        parser_checkpoint_inspection_tool(
            name="vasp_submission_inspect_parser_checkpoint",
            expected_schema_version="chem.compute.vasp-submission-parser-checkpoint.v2",
            description=(
                "Inspect a caller-retained VASP materialized parser checkpoint entirely in memory. "
                "Accept only the checkpoint envelope; do not provide project, path, database, "
                "evidence, submission or source locator fields. This validates integrity only "
                "and does not authenticate source issuance, reread files, reparse or qualify science."
            ),
        ),
        *vasp_submission_archive_tools(),
        *vasp_submission_materialization_tools(),
    ]


def readiness_and_summary_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_profile",
            description="Return audited VASP, parser, and helper-tool availability.",
            input_schema=object_schema({}),
            handler=_handlers["vasp_profile"],
        ),
        ToolSpec(
            name="vasp_rule_catalog",
            description="Return the 26-section VASP task-readiness and acceptance rule catalog.",
            input_schema=object_schema({}),
            handler=_handlers["vasp_rule_catalog"],
        ),
        ToolSpec(
            name="vasp_task_readiness_audit",
            description="Audit a VASP task directory against the 26-section checklist with PASS/WARN/REVIEW/BLOCK/FAIL/RUNNING/PENDING findings.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "stage": {"type": "string"},
                    "runbook": {"type": "string"},
                    "metadata_path": {"type": "string"},
                    "site_spec": {"type": "object"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer", "minimum": 1024},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_task_readiness_audit"],
        ),
        ToolSpec(
            name="vasp_validate_input_set",
            description="Validate required VASP inputs and strictly parse POSCAR atom counts, element order, coordinate mode, selective-dynamics flags, and trailing content.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "task_family": {"type": "string"},
                    "potential_family": {"type": "string"},
                    "potential_mapping": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                    "selective_dynamics_policy": {
                        "type": "object",
                        "description": "Compare POSCAR T/F markers against explicit role groups and the selected VASPKIT policy.",
                    },
                    "expected_manifest": {"type": "object"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_validate_input_set"],
        ),
        ToolSpec(
            name="vasp_parse_oszicar",
            description="Parse VASP OSZICAR ionic energy summary.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer", "minimum": 1024},
                },
                required=["path"],
            ),
            handler=_handlers["vasp_parse_oszicar"],
        ),
        ToolSpec(
            name="vasp_parse_outcar_summary",
            description="Parse a bounded VASP OUTCAR completion and error summary.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "max_bytes": {"type": "integer"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer", "minimum": 1024},
                },
                required=["path"],
            ),
            handler=_handlers["vasp_parse_outcar_summary"],
        ),
        ToolSpec(
            name="vasp_parse_vasprun",
            description="Parse a bounded vasprun.xml summary using lightweight XML inspection.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "max_bytes": {"type": "integer"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer", "minimum": 1024},
                },
                required=["path"],
            ),
            handler=_handlers["vasp_parse_vasprun"],
        ),
        ToolSpec(
            name="vasp_diagnose_convergence",
            description=(
                "Classify VASP convergence or runtime failure from output files, including "
                "force, energy, and timing trends."
            ),
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_type": {"type": "string"},
                    "incar_text": {"type": "string", "maxLength": 1000000},
                    "oszicar": {"type": "string"},
                    "outcar": {"type": "string"},
                    "vasp_err": {"type": "string"},
                    "contcar": {"type": "string"},
                    "runbook": {"type": "string"},
                }
            ),
            handler=_handlers["vasp_diagnose_convergence"],
        ),
        ToolSpec(
            name="vasp_acceptance_check",
            description="Run an end-to-end VASP task acceptance check over inputs, outputs, stderr, CONTCAR, and optional runbook text.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "task_type": {"type": "string"},
                    "runbook": {"type": "string"},
                    "require_contcar": {"type": "boolean"},
                    "max_err_bytes": {"type": "integer"},
                    "expected_frequency_modes": {"type": "integer", "minimum": 1},
                    "allowed_imaginary_mode_count": {"type": "integer", "minimum": 0},
                    "imaginary_mode_tolerance_cm1": {"type": "number", "minimum": 0},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_acceptance_check"],
        ),
        ToolSpec(
            name="vasp_task_family_check",
            description="Run task-family-specific VASP preflight/acceptance checks for NEB, DOS/band, phonon, AIMD, SOC, charge post, defect, hybrid, elastic/EOS, or restart tasks.",
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "mode": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir", "task_family"],
            ),
            handler=_handlers["vasp_task_family_check"],
        ),
    ]


def neb_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_neb_input_consistency_gate",
            description="Check NEB endpoint POSCAR consistency and key INCAR/IMAGES settings before VASP NEB submit.",
            input_schema=object_schema(
                {
                    "initial_poscar": {"type": "string"},
                    "final_poscar": {"type": "string"},
                    "incar": {"type": "object"},
                    "neb_images": {"type": "integer", "minimum": 1},
                },
                required=["initial_poscar", "final_poscar"],
            ),
            handler=_handlers["vasp_neb_input_consistency_gate"],
        ),
        ToolSpec(
            name="stage_vasp_neb_continuation",
            description=(
                "Preview or locally stage a declared CI-NEB continuation as a content-addressed "
                "NN/POSCAR input layout. It never issues submission authority or submits a job."
            ),
            input_schema=object_schema(
                {
                    "source_root": {"type": "string"},
                    "staging_root": {"type": "string"},
                    "task_id": {"type": "string"},
                    "neb_images": {"type": "integer", "minimum": 1},
                    "submit_script_name": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "write": {"type": "boolean"},
                    "authorization_ticket_path": {"type": "string"},
                },
                required=[
                    "source_root",
                    "staging_root",
                    "task_id",
                    "neb_images",
                    "submit_script_name",
                ],
            ),
            handler=_handlers["stage_vasp_neb_continuation"],
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="prepare_vasp_neb_continuation_submission",
            description=(
                "Create one signed, project-local NEB continuation preparation from a "
                "root-bound real-compute ticket and an existing signed input approval. "
                "It never stages remotely or submits a job."
            ),
            input_schema=object_schema(
                {
                    "submission_locator": {"type": "string"},
                    "approval_ref": {
                        "type": "object",
                        "properties": {
                            "ref_id": {"type": "string"},
                            "ref_type": {"type": "string"},
                        },
                        "required": ["ref_id", "ref_type"],
                        "additionalProperties": False,
                    },
                    "authorization_ticket_path": {"type": "string"},
                    "ticket_root": {"type": "string"},
                },
                required=[
                    "submission_locator",
                    "approval_ref",
                    "authorization_ticket_path",
                ],
            ),
            handler=_handlers["prepare_vasp_neb_continuation_submission"],
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="issue_vasp_neb_continuation_submission",
            description=(
                "Issue one canonical VASP submission locator/ref from a signed, "
                "project-local NEB continuation preparation. It never submits a job."
            ),
            input_schema=object_schema(
                {
                    "submission_locator": {"type": "string"},
                    "preparation_ref": {
                        "type": "object",
                        "properties": {
                            "ref_id": {"type": "string"},
                            "ref_type": {"type": "string"},
                        },
                        "required": ["ref_id", "ref_type"],
                        "additionalProperties": False,
                    },
                },
                required=["submission_locator", "preparation_ref"],
            ),
            handler=_handlers["issue_vasp_neb_continuation_submission"],
            annotations={
                "readOnlyHint": False,
                "destructiveHint": False,
                "idempotentHint": True,
                "openWorldHint": False,
            },
        ),
        ToolSpec(
            name="vasp_neb_check",
            description="Emit bounded local or remote NEB per-image completeness observations without scientific qualification.",
            input_schema=object_schema(vasp_neb_parser_schema_properties(_handlers)),
            handler=_handlers["vasp_neb_check"],
            examples=(
                {"workdir": "D:/vasp/neb"},
                {
                    "backend": "remote",
                    "target": "yzw-cluster",
                    "remote_workdir": "/home/user/vasp/neb",
                },
            ),
        ),
        ToolSpec(
            name="vasp_neb_qualify_barrier",
            description=(
                "Evaluate a preassembled evidence-bound VASP NEB barrier request; "
                "optionally prepare local frequency inputs from the reviewed transition image."
            ),
            input_schema=object_schema(
                {
                    "request": {"type": "object"},
                    "prepare_ts_frequency": {
                        "type": "object",
                        "properties": {
                            "neb_workdir": {"type": "string"},
                            "output_directory": {
                                "type": "string",
                                "description": "New local directory under neb_workdir.",
                            },
                            "potim_angstrom": {"type": "number", "exclusiveMinimum": 0},
                            "selective_dynamics_policy": {"type": "object"},
                        },
                        "required": ["neb_workdir", "output_directory", "potim_angstrom"],
                        "additionalProperties": False,
                    },
                    "harmonic_correction": {
                        "type": "object",
                        "properties": {
                            "temperature_k": {"type": "number", "exclusiveMinimum": 0},
                            "expected_mode_count": {"type": "integer", "minimum": 2},
                            "initial_outcar": {"type": "string"},
                            "transition_outcar": {"type": "string"},
                            "final_outcar": {"type": "string"},
                        },
                        "required": [
                            "temperature_k",
                            "expected_mode_count",
                            "initial_outcar",
                            "transition_outcar",
                            "final_outcar",
                        ],
                        "additionalProperties": False,
                    },
                },
                required=["request"],
            ),
            handler=_handlers["vasp_neb_qualify_barrier"],
        ),
        ToolSpec(
            name="vasp_neb_qualify_project",
            description=(
                "Resolve current signed project evidence and qualify a completed VASP NEB "
                "from project_root plus task_ref; never runs VASP."
            ),
            input_schema=object_schema(
                {
                    "project_root": {"type": "string"},
                    "task_ref": {
                        "type": "object",
                        "properties": {
                            "ref_id": {"type": "string"},
                            "ref_type": {"type": "string"},
                        },
                        "required": ["ref_id", "ref_type"],
                        "additionalProperties": False,
                    },
                },
                required=["project_root", "task_ref"],
            ),
            handler=_handlers["vasp_neb_qualify_project"],
        ),
    ]


def family_gate_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_dos_band_check",
            description="Check DOS/band prerequisites and output artifacts such as DOSCAR, EIGENVAL, PROCAR, and vasprun.xml.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "dos_band", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_phonon_check",
            description="Check phonon/DFPT/frozen-phonon input and force-constant artifact readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "phonon", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_aimd_check",
            description="Check AIMD trajectory, ensemble, step-count, and drift-readiness artifacts.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "aimd", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_soc_magnetism_check",
            description="Check magnetic settings and optionally read final collinear moments in POSCAR order.",
            input_schema=object_schema(
                {"workdir": {"type": "string"}, "include_site_moments": {"type": "boolean"}},
                required=["workdir"],
            ),
            handler=_handlers["vasp_soc_magnetism_check"],
        ),
        ToolSpec(
            name="vasp_charge_post_check",
            description="Prepare or analyze charge-difference, ELF and LOBSTER inputs and results, or fit a fixed-charge work-function series.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "inspect_elf": {
                        "type": "boolean",
                        "description": "Inspect a local ELFCAR grid and spin-channel ranges.",
                    },
                    "fixed_charge_series": {
                        "type": "object",
                        "properties": {
                            "vacuum_side": {"type": "string", "enum": ["upper", "lower", "mean"]},
                            "reference_energy_ev": {"type": "number"},
                            "locpot_windows": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    side: {
                                        "type": "array",
                                        "items": {"type": "number", "minimum": 0, "maximum": 1},
                                        "minItems": 2,
                                        "maxItems": 2,
                                    }
                                    for side in ("upper", "lower")
                                },
                                "description": "Explicit vacuum windows along the fractional c axis for a supplied LOCPOT fallback.",
                            },
                            "points": {
                                "type": "array",
                                "minItems": 2,
                                "maxItems": 24,
                                "items": {
                                    "type": "object",
                                    "properties": {
                                        "charge_e": {"type": "number"},
                                        "outcar": {"type": "string"},
                                        "locpot": {"type": "string"},
                                    },
                                    "required": ["charge_e", "outcar"],
                                    "additionalProperties": False,
                                },
                            },
                        },
                        "required": ["vacuum_side", "reference_energy_ev", "points"],
                        "additionalProperties": False,
                    },
                    "prepare_elf": {
                        "type": "object",
                        "properties": {
                            "structure": {
                                "type": "string",
                                "description": "Final structure file under workdir.",
                            },
                            "output_directory": {
                                "type": "string",
                                "description": "New directory under workdir.",
                            },
                        },
                        "required": ["structure", "output_directory"],
                        "additionalProperties": False,
                    },
                    "prepare_lobster_reference": {
                        "type": "object",
                        "properties": {
                            "structure": {"type": "string"},
                            "output_directory": {"type": "string"},
                            "lobsterin": {
                                "type": "string",
                                "description": "Reviewed LOBSTER input file under workdir.",
                            },
                            "nbands": {
                                "type": "integer",
                                "minimum": 1,
                                "description": "Explicit NBANDS for the chosen LOBSTER basis.",
                            },
                        },
                        "required": ["structure", "output_directory", "lobsterin", "nbands"],
                        "additionalProperties": False,
                    },
                    "prepare_fragments": {
                        "type": "object",
                        "properties": {
                            "system": {"type": "string"},
                            "system_structure": {
                                "type": "string",
                                "description": "Mother POSCAR/CONTCAR under workdir. With fft_grid, prepare system, slab and adsorbate together.",
                            },
                            "fft_grid": {
                                "type": "array",
                                "items": {"type": "integer", "minimum": 1},
                                "minItems": 3,
                                "maxItems": 3,
                            },
                            "adsorbate_indices": {
                                "type": "array",
                                "items": {"type": "integer", "minimum": 0},
                                "minItems": 1,
                                "uniqueItems": True,
                            },
                            "output_directory": {
                                "type": "string",
                                "description": "New directory under workdir for slab and adsorbate inputs.",
                            },
                            "reference_inputs": {
                                "type": "string",
                                "description": "Directory under workdir containing the matching INCAR, POTCAR and KPOINTS (or INCAR KSPACING). Requires output_directory.",
                            },
                            "nbands_reference_outcar": {
                                "type": "string",
                                "description": "Optional OUTCAR under workdir for a separate NBANDS recommendation. Written inputs retain the reference INCAR settings.",
                            },
                        },
                        "required": ["adsorbate_indices"],
                        "oneOf": [
                            {"required": ["system"]},
                            {"required": ["system_structure", "fft_grid"]},
                        ],
                        "additionalProperties": False,
                    },
                    "charge_difference": {
                        "type": "object",
                        "properties": {
                            "system": {"type": "string"},
                            "slab": {"type": "string"},
                            "adsorbate": {"type": "string"},
                            "verify_reference_inputs": {
                                "type": "boolean",
                                "description": "Compare explicit ENCUT and dipole settings in the INCAR beside each CHGCAR before subtraction.",
                            },
                            "volume_output": {
                                "type": "string",
                                "description": "Optional new CHGDIFF output path under workdir.",
                            },
                        },
                        "required": ["system", "slab", "adsorbate"],
                        "additionalProperties": False,
                    },
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_charge_post_check"],
        ),
        ToolSpec(
            name="vasp_defect_check",
            description="Check charged-defect VASP artifacts, charge state hints, corrections, and potential alignment inputs.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "defect", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_hybrid_check",
            description="Check HSE/hybrid/GW/RPA prerequisites and expensive-run restart artifacts.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "hybrid", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_elastic_eos_check",
            description="Check elastic/stress/EOS series directories and stress/volume output readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "elastic_eos", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_restart_check",
            description="Check restart/recovery readiness from STOPCAR/WAVECAR/CHGCAR/CONTCAR and prior stderr.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_family_result"](
                Path(str(arguments["workdir"])).resolve(), "restart", "acceptance"
            ),
        ),
    ]


def output_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_parse_neb",
            description="Parse bounded local or remote NEB image observations; barrier, MEP, TS, and scientific success are not qualified.",
            input_schema=object_schema(vasp_neb_parser_schema_properties(_handlers)),
            handler=_handlers["vasp_parse_neb"],
            examples=(
                {"workdir": "D:/vasp/neb"},
                {
                    "backend": "remote",
                    "target": "yzw-cluster",
                    "remote_workdir": "/home/user/vasp/neb",
                },
            ),
        ),
        ToolSpec(
            name="vasp_parse_dos",
            description="Read hash-bound vasprun.xml DOS/PDOS curves with explicit E-E_F, raw spin channels and states/eV/cell units; no scientific qualification.",
            input_schema=object_schema(
                {
                    "path": {"type": "string"},
                    "source_sha256": {"type": "string", "pattern": "^[a-fA-F0-9]{64}$"},
                    "projection": {"type": "string", "enum": ["total", "spd", "element_spd"]},
                    "elements": {"type": "array", "items": {"type": "string"}, "maxItems": 4},
                },
                required=["path", "source_sha256"],
            ),
            handler=_handlers["vasp_parse_dos_curves"],
        ),
        ToolSpec(
            name="vasp_parse_dos_band",
            description="Summarize DOSCAR, EIGENVAL, PROCAR and BAND_CENTER, or sum selected orbitals in VASPKIT PDOS tables.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "occupancy_cutoff": {
                        "type": "number",
                        "minimum": 0,
                        "maximum": 2,
                        "description": "Optional EIGENVAL minimum occupied population. Zero uses strictly positive occupancy.",
                    },
                    "projected_dos": {
                        "type": "object",
                        "properties": {
                            "file": {
                                "type": "string",
                                "description": "Unpolarized or spin-up DAT file under workdir.",
                            },
                            "spin_down_file": {
                                "type": "string",
                                "description": "Optional matching spin-down DAT file.",
                            },
                            "output_dat": {
                                "type": "string",
                                "description": "Optional new DAT table under workdir. Spin densities retain their stored signs.",
                            },
                            "output_png": {
                                "type": "string",
                                "description": "Optional PNG under workdir. Draw spin-down on the negative half-axis.",
                            },
                            "orbitals": {
                                "type": "array",
                                "items": {"type": "string"},
                                "minItems": 1,
                                "maxItems": 16,
                                "uniqueItems": True,
                            },
                        },
                        "required": ["file", "orbitals"],
                        "additionalProperties": False,
                    },
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_parse_dos_band"],
        ),
        ToolSpec(
            name="vasp_parse_aimd",
            description="Summarize AIMD trajectory and temperature, with optional Slow Growth REPORT integration.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "slow_growth": {
                        "type": "object",
                        "properties": {
                            "report": {"type": "string"},
                            "coordinate_count": {"type": "integer", "minimum": 1},
                            "coordinate_index": {"type": "integer", "minimum": 1},
                        },
                        "required": ["coordinate_count", "coordinate_index"],
                        "additionalProperties": False,
                    },
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_parse_aimd"],
        ),
        ToolSpec(
            name="vasp_parse_phonon",
            description="Read phonon or VASP frequency artifacts and optionally compute fixed-geometry harmonic corrections.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "temperature_k": {"type": "number", "exclusiveMinimum": 0},
                    "expected_mode_count": {"type": "integer", "minimum": 1},
                    "transition_state": {"type": "boolean"},
                    "frequency_outcar": {
                        "type": "string",
                        "description": "Frequency OUTCAR under workdir. Defaults to vib/OUTCAR or OUTCAR, with legacy names also accepted.",
                    },
                    "frequency_outcars": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 32,
                        "uniqueItems": True,
                        "description": "Additional frequency OUTCAR files under workdir to summarize individually.",
                    },
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_parse_phonon"],
        ),
        ToolSpec(
            name="vasp_parse_elastic_eos",
            description="Parse elastic/EOS directory series for volume, energy, stress hints, and fitting input rows.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["parse_elastic_eos_result"](
                Path(str(arguments["workdir"])).resolve()
            ),
        ),
    ]


def settings_and_input_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_validate_incar_profile",
            description="Validate INCAR settings against method profiles: static, relax, slab, adsorption, neb, dos, band, aimd, soc, or hse.",
            input_schema=object_schema(
                {
                    **vasp_neb_parser_schema_properties(_handlers),
                    "profile": {"type": "string"},
                    "runbook": {"type": "string"},
                    "require_runbook_profile": {"type": "boolean"},
                },
                required=["profile"],
            ),
            handler=_handlers["vasp_validate_incar_profile"],
            examples=(
                {"workdir": "D:/vasp/neb", "profile": "neb"},
                {
                    "backend": "remote",
                    "target": "yzw-cluster",
                    "remote_workdir": "/home/user/vasp/neb",
                    "profile": "neb",
                },
            ),
        ),
        ToolSpec(
            name="vasp_recovery_advice",
            description="Return concrete recovery/restart recommendations from VASP failure classification and available restart artifacts.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: _handlers["vasp_recovery_advice"](
                Path(str(arguments["workdir"])).resolve()
            ),
        ),
        ToolSpec(
            name="vasp_task_family_matrix",
            description="Return the VASP task-family matrix: inputs, outputs, parser, acceptance, restart, and postprocess routes.",
            input_schema=object_schema({"task_family": {"type": "string"}}),
            handler=_handlers["vasp_task_family_matrix"],
        ),
        ToolSpec(
            name="vasp_recommend_task_settings",
            description="Return read-only, research-backed VASP task setting recommendations with evidence, assumptions, and review boundaries.",
            input_schema=object_schema(
                {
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
                    "atom_indices_index_base": {"type": "integer", "enum": [0, 1]},
                    "fixed_layer_count": {"type": "integer", "minimum": 1},
                    "evidence_mode": {"type": "string"},
                    "include_element_magmom": {
                        "type": "boolean",
                        "description": "Include a collinear MAGMOM candidate using the element table.",
                    },
                    "magnetic_order": {
                        "type": "object",
                        "description": "Enumerate Wyckoff candidates, inherit bulk moments by site mapping, or propagate AFM from bulk pair distances.",
                        "properties": {
                            "mode": {
                                "type": "string",
                                "enum": ["wyckoff", "inherit_bulk", "distance_afm"],
                            },
                            "group_moments": {
                                "type": "object",
                                "additionalProperties": {"type": "number", "exclusiveMinimum": 0},
                            },
                            "symprec_angstrom": {"type": "number", "exclusiveMinimum": 0},
                            "bulk_workdir": {
                                "type": "string",
                                "description": "Local bulk calculation or collected copy.",
                            },
                            "bulk_site_map": {
                                "type": "array",
                                "items": {"type": ["integer", "null"], "minimum": 0},
                            },
                            "scale": {"type": "number", "exclusiveMinimum": 0},
                            "anchors": {
                                "type": "object",
                                "description": "For distance_afm, map each participating element to a positive-spin target atom index (zero-based).",
                                "additionalProperties": {"type": "integer", "minimum": 0},
                            },
                            "pair_tolerance_angstrom": {"type": "number", "exclusiveMinimum": 0},
                            "excluded_indices": {
                                "type": "array",
                                "items": {"type": "integer", "minimum": 0},
                                "uniqueItems": True,
                            },
                            "unmapped_moments": {
                                "type": "object",
                                "additionalProperties": {"type": "number"},
                            },
                        },
                        "required": ["mode"],
                        "additionalProperties": False,
                    },
                    "bare_slab_workdir": {
                        "type": "string",
                        "description": "For phonon, compare the bare slab POSCAR with the adsorbate system.",
                    },
                    "slab_match_distance_angstrom": {"type": "number", "exclusiveMinimum": 0},
                    "aimd_temperature_schedule": {
                        "type": "object",
                        "properties": {
                            "mode": {"type": "string", "enum": ["annealing", "equilibrium"]},
                            "initial_k": {"type": "number", "exclusiveMinimum": 0},
                            "final_k": {"type": "number", "exclusiveMinimum": 0},
                            "steps": {"type": "integer", "minimum": 1},
                            "time_step_fs": {"type": "number", "exclusiveMinimum": 0},
                            "output_interval": {"type": "integer", "minimum": 1},
                        },
                        "required": [
                            "mode",
                            "initial_k",
                            "steps",
                            "time_step_fs",
                            "output_interval",
                        ],
                        "additionalProperties": False,
                    },
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_recommend_task_settings"],
        ),
        ToolSpec(
            name="vasp_parameter_reason_coverage",
            description="Check whether critical VASP INCAR/task-family parameters have explicit decision-backed or manual-reproduction reasons before submit.",
            input_schema=object_schema(
                {
                    "incar": {"type": "object"},
                    "task_family": {"type": "string"},
                    "parameter_reasons": {"type": "object"},
                    "_reasons": {"type": "object"},
                    "decision_refs": {"type": "object"},
                    "manual_reproduction_contract": {"type": "object"},
                },
                required=["incar", "task_family"],
            ),
            handler=_handlers["vasp_parameter_reason_coverage"],
        ),
        ToolSpec(
            name="vasp_input_bundle_compile",
            description=(
                "Compile or preview a VASP input bundle for a task family: INCAR, KPOINTS, "
                "POSCAR, POTCAR, runbook, and checks. Writes publish complete new files "
                "An explicit role-grouped selective_dynamics_policy maps VASPKIT task 402 "
                "modes for selected atoms, layers, or heights, then verifies POSCAR flags. "
                "exclusively, reuse identical bytes on retry, and reject conflicting files. "
                "An interrupted write may leave complete files; retry the same request. "
                "defer_potcar creates an explicitly partial local bundle for a remote-only "
                "licensed POTCAR workflow; it does not return a submit handoff. This is not "
                "a multi-file transaction or execution approval."
            ),
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "poscar_path": {"type": "string"},
                    "poscar_content": {"type": "string"},
                    "potcar_path": {"type": "string"},
                    "potcar_root": {
                        "type": "string",
                        "description": "Local library of <potential>/POTCAR files. Assemble in POSCAR order using the declared potential_family and optional potential_mapping.",
                    },
                    "kpoints_strategy": {"type": "string"},
                    "kpoints": {"type": "array", "items": {"type": "integer"}},
                    "expected_kpoints": {
                        "type": "object",
                        "description": "Expected generated mesh, centering and shift; for example mesh=[5,5,1], centering=Gamma, shift=[0,0,0]. A mismatch blocks publication even when VASPKIT exits zero.",
                    },
                    "prefer_vaspkit": {
                        "type": "boolean",
                        "description": "Prefer local VASPKIT for Gamma-only meshes and the configured PBE library. Project prepare enables this for backend=local.",
                    },
                    "vaspkit_kspacing": {
                        "type": "number",
                        "minimum": 0,
                        "description": "Generate KPOINTS with local VASPKIT task 102. Units: 2*pi/Angstrom; 0 is a single point. Set kpoints_strategy to gamma or monkhorst-pack and omit kpoints.",
                    },
                    "vaspkit_incar_template": {
                        "type": "string",
                        "pattern": "^[A-Z]{2,24}$",
                        "description": "Use the named local VASPKIT task 101 template, for example ST. Omit incar_overrides to use the native template as written.",
                    },
                    "line_path": {"type": "array", "items": {"type": "string"}},
                    "points_per_segment": {"type": "integer"},
                    "potential_family": {"type": "string"},
                    "potential_mapping": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                    "incar_overrides": {"type": "object"},
                    "parameter_reasons": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                        "description": "Chinese reason for every active INCAR value, required when writing. Key by tag.",
                    },
                    "vasp_version": {
                        "type": "string",
                        "description": "Known version of the target VASP executable, if observed.",
                    },
                    "defer_potcar": {
                        "type": "boolean",
                        "description": "Leave licensed POTCAR unmaterialized locally; the resulting bundle is partial and cannot be submitted until a remote POTCAR has been generated and verified.",
                    },
                    "selective_dynamics_policy": {
                        "type": "object",
                        "description": "Explicit zero-based role groups. Each atom must occur in exactly one group. Choose fixed (VASPKIT 402 mode 1), mobile, bottom_layers with layer_count (402 mode 2), or z_range with z_min/z_max (402 mode 3). Supports composite catalyst slabs, fixed nanoparticles, a separately controlled active site, and mobile adsorbates.",
                    },
                    "write": {"type": "boolean"},
                },
                required=["workdir", "task_family"],
            ),
            handler=lambda values: _handlers["vasp_input_bundle_compile"](
                {**values, "require_task_reasons": True}
            ),
        ),
        ToolSpec(
            name="vasp_materialize_input_bundle",
            description=(
                "Materialize an approved VASP input bundle into a new exact local or "
                "remote workdir with authorization and per-file SHA-256 readback."
                " Without manifest_path, writes vasp_stage_manifest.json in local_bundle_dir."
            ),
            input_schema=object_schema(
                {
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "local_bundle_dir": {"type": "string"},
                    "remote_workdir": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "record_manifest": {
                        "type": "boolean",
                        "description": "Write a separate local manifest; the project facade stores receipts in its task database instead.",
                    },
                    "manifest_path": {
                        "type": "string",
                        "description": "Local receipt path; defaults to local_bundle_dir/vasp_stage_manifest.json.",
                    },
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_root": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 7200},
                    "resources": {"type": "object"},
                    "input_bundle_ref": {"type": "string"},
                    "input_bundle_manifest_ref": {"type": "string"},
                    "input_bundle_gate_ref": {"type": "string"},
                    "input_bundle_gate_status": {"type": "string"},
                },
                required=["local_bundle_dir", "remote_workdir"],
            ),
            handler=_handlers["vasp_materialize_input_bundle"],
        ),
        ToolSpec(
            name="vasp_kpoints_plan",
            description="Render a VASP KPOINTS plan for gamma, Monkhorst, line-mode band path, or slab 2D mesh.",
            input_schema=object_schema(
                {
                    "strategy": {"type": "string"},
                    "mesh": {"type": "array", "items": {"type": "integer"}},
                    "shift": {"type": "array", "items": {"type": "number"}},
                    "line_path": {"type": "array", "items": {"type": "string"}},
                    "points_per_segment": {"type": "integer"},
                },
                required=["strategy"],
            ),
            handler=_handlers["vasp_kpoints_plan"],
        ),
        ToolSpec(
            name="vasp_potcar_verify_order",
            description="Strictly verify POSCAR element order against POTCAR VRHFIN/TITEL entries.",
            input_schema=object_schema(
                {
                    "poscar_path": {"type": "string"},
                    "potcar_path": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "potential_family": {"type": "string"},
                    "potential_mapping": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                    "require_complete": {"type": "boolean"},
                },
                required=["poscar_path", "potcar_path"],
            ),
            handler=_handlers["vasp_potcar_verify_order"],
        ),
        ToolSpec(
            name="vasp_acceptance_by_family",
            description="Run family-specific VASP acceptance combining profile, input, output, parser, and postprocess readiness checks.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "runbook": {"type": "string"},
                    "profile": {"type": "string"},
                    "structure_package_ref": {"type": "string"},
                    "input_bundle_ref": {"type": "string"},
                    "method_profile_ref": {"type": "string"},
                    "reference_state_ref": {"type": "string"},
                    "convergence_gate_ref": {"type": "string"},
                    "convergence_gate_status": {"type": "string"},
                    "evidence_packet_ref": {"type": "string"},
                    "result_qualification_gate_ref": {"type": "string"},
                    "structure_package_summary": {"type": "object"},
                    "input_bundle_summary": {"type": "object"},
                },
                required=["workdir", "task_family"],
            ),
            handler=_handlers["vasp_acceptance_by_family"],
        ),
    ]


def execution_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="vasp_real_adsorption_qualify",
            description=(
                "Read three collected VASP output directories (clean slab, isolated adsorbate, "
                "and slab plus adsorbate), verify hashes/convergence, and calculate a bounded "
                "adsorption-energy report without releasing a scientific claim."
            ),
            input_schema=object_schema(
                {
                    "task_id": {"type": "string"},
                    "clean_slab": {"type": "object"},
                    "isolated_adsorbate": {"type": "object"},
                    "slab_adsorbate": {"type": "object"},
                    "reference_state_ref": {"type": "string"},
                    "method_profile_ref": {"type": "string"},
                    "structure_package_ref": {"type": "string"},
                    "vacuum_angstrom": {"type": "number"},
                    "vacuum_minimum_angstrom": {"type": "number"},
                    "coverage_known": {"type": "boolean"},
                    "kpoint_density_ok": {"type": "boolean"},
                    "force_threshold_ev_per_ang": {"type": "number"},
                },
                required=[
                    "task_id",
                    "clean_slab",
                    "isolated_adsorbate",
                    "slab_adsorbate",
                ],
            ),
            handler=_handlers["vasp_real_adsorption_qualify"],
        ),
        ToolSpec(
            name="vasp_postprocess_route",
            description="Return required and optional postprocess steps for a VASP task family and current artifact set.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                },
                required=["workdir", "task_family"],
            ),
            handler=_handlers["vasp_postprocess_route"],
        ),
        ToolSpec(
            name="vasp_restart_plan",
            description="Generate a concrete VASP restart plan: restart mode, files to copy, INCAR edits, and blocked/missing artifacts.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "task_family": {"type": "string"},
                    "target_workdir": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_restart_plan"],
        ),
        ToolSpec(
            name="vasp_task_dependency_dag_check",
            description="Check VASP task parent/child DAG prerequisites such as relax->static and static->postprocess lineage.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "task_family": {"type": "string"},
                    "stage": {"type": "string"},
                    "metadata_path": {"type": "string"},
                    "parent_workdir": {"type": "string"},
                    "parent_accepted": {"type": "boolean"},
                    "parent_acceptance_json": {"type": "object"},
                    "dependencies": {"type": "array", "items": {"type": "object"}},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_task_dependency_dag_check"],
        ),
        ToolSpec(
            name="vasp_cost_queue_strategy",
            description="Estimate VASP task cost and queue strategy from atom count, KPOINTS, task family, and resource hints.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "task_family": {"type": "string"},
                    "atom_count": {"type": "integer"},
                    "kpoints": {"type": "array", "items": {"type": "integer"}},
                    "kpoints_mesh": {"type": "array", "items": {"type": "integer"}},
                    "kpoint_mesh": {"type": "array", "items": {"type": "integer"}},
                    "resources": {"type": "object"},
                    "resource_assumption": {"type": "object"},
                    "resource_hints": {"type": "object"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "scheduler_state": {"type": "string"},
                    "job_state": {"type": "string"},
                    "stage": {"type": "string"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_cost_queue_strategy"],
        ),
        ToolSpec(
            name="vasp_canonical_directory_check",
            description="Check canonical VASP task directory naming and duplicate logical-task branches under a campaign root.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "campaign_root": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "metadata_path": {"type": "string"},
                    "naming_policy": {"type": "string"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_canonical_directory_check"],
        ),
        ToolSpec(
            name="vasp_compute_task_audit",
            description="Merge structure, VASP, remote, postprocess, provenance, dependency DAG, cost, and canonical directory checks into one JSON risk report.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_directories": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 32,
                        "uniqueItems": True,
                        "description": "Audit explicit local task directories under workdir and return one compact row per directory.",
                    },
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer", "minimum": 1024},
                    "task_family": {"type": "string"},
                    "stage": {"type": "string"},
                    "mode": {"type": "string"},
                    "scheduler_state": {"type": "string"},
                    "profile": {"type": "string"},
                    "runbook": {"type": "string"},
                    "metadata_path": {"type": "string"},
                    "parent_workdir": {"type": "string"},
                    "parent_accepted": {"type": "boolean"},
                    "parent_acceptance_json": {"type": "object"},
                    "dependencies": {"type": "array", "items": {"type": "object"}},
                    "campaign_root": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "naming_policy": {"type": "string"},
                    "resources": {"type": "object"},
                    "resource_assumption": {"type": "object"},
                    "resource_hints": {"type": "object"},
                    "kpoints": {"type": "array", "items": {"type": "integer"}},
                    "kpoints_mesh": {"type": "array", "items": {"type": "integer"}},
                    "kpoint_mesh": {"type": "array", "items": {"type": "integer"}},
                    "site_spec": {"type": "object"},
                    "structure_preflight": {"type": "boolean"},
                    "model_type": {"type": "string"},
                    "adsorbate_indices": {"type": "array", "items": {"type": "integer"}},
                    "slab_indices": {"type": "array", "items": {"type": "integer"}},
                    "fixed_layer_indices": {"type": "array", "items": {"type": "integer"}},
                    "selective_dynamics_policy": {"type": "object"},
                    "require_selective_dynamics": {"type": "boolean"},
                    "adsorbate_bond_pairs": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "integer"},
                            "minItems": 2,
                            "maxItems": 2,
                        },
                    },
                    "min_adsorbate_height": {"type": "number"},
                    "min_adsorbate_slab_distance": {"type": "number"},
                    "min_lateral_image_distance": {"type": "number"},
                    "min_vacuum_thickness": {"type": "number"},
                },
                required=["workdir"],
            ),
            handler=_handlers["vasp_compute_task_audit"],
        ),
        ToolSpec(
            name="classify_vasp_campaign",
            description="Classify a batch of VASP task directories as finished, running/pending, continuable, not started, or blocked with energy/step/force metrics.",
            input_schema=object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "task_dirs": {"type": "array", "items": {"type": "string"}},
                    "finish_policy": {"type": "object"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "include_scheduler_state": {"type": "boolean"},
                    "scheduler_timeout_seconds": {"type": "integer"},
                },
            ),
            handler=_handlers["classify_vasp_campaign"],
        ),
        ToolSpec(
            name="classify_vasp_campaign_dag",
            description="Classify a VASP campaign as a multi-stage workflow DAG such as relax->static->DOS/Bader/phonon/NEB.",
            input_schema=object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "task_dirs": {"type": "array", "items": {"type": "string"}},
                    "stage_rules": {"type": "array", "items": {"type": "object"}},
                    "finish_policy": {"type": "object"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "include_scheduler_state": {"type": "boolean"},
                    "scheduler_timeout_seconds": {"type": "integer"},
                },
            ),
            handler=_handlers["classify_vasp_campaign_dag"],
        ),
        ToolSpec(
            name="diagnose_vasp_stage_failure",
            description="Classify one VASP stage failure and return severity, auto-recovery eligibility, recommended action, human review flag, and evidence.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_family": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "scheduler_state": {"type": "string"},
                    "job_state": {"type": "string"},
                    "stage": {"type": "string"},
                },
                required=["workdir"],
            ),
            handler=_handlers["diagnose_vasp_stage_failure"],
        ),
        ToolSpec(
            name="monitor_vasp_campaign_readonly",
            description="Read-only VASP campaign monitor that merges queue, nodes, task classification, stage DAG, failures, and warnings.",
            input_schema=object_schema(
                {
                    "manifest_path": {"type": "string"},
                    "project_root": {"type": "string"},
                    "task_dirs": {"type": "array", "items": {"type": "string"}},
                    "stage_rules": {"type": "array", "items": {"type": "object"}},
                    "finish_policy": {"type": "object"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "fixture_sinfo_stdout": {"type": "string"},
                    "include_scheduler_state": {"type": "boolean"},
                    "scheduler_timeout_seconds": {"type": "integer"},
                },
            ),
            handler=_handlers["monitor_vasp_campaign_readonly"],
        ),
        ToolSpec(
            name="preflight_vasp_submission_strategy",
            description="Read-only submission preflight that explains can_submit, blockers, warnings, selected node/partition, script edits, and evidence.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "campaign_root": {"type": "string"},
                    "logical_task_id": {"type": "string"},
                    "task_family": {"type": "string"},
                    "parent_workdir": {"type": "string"},
                    "parent_accepted": {"type": "boolean"},
                    "dependencies": {"type": "array", "items": {"type": "object"}},
                    "naming_policy": {"type": "string"},
                    **vasp_submit_chain_schema_properties(_handlers),
                    "authorized_nodes": {"type": "array", "items": {"type": "string"}},
                    "partition_candidates": {"type": "array", "items": {"type": "string"}},
                    "resources": {"type": "object"},
                    "fixture_sinfo_stdout": {"type": "string"},
                    "fixture_squeue_stdout": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers["preflight_vasp_submission_strategy"],
        ),
        ToolSpec(
            name="prepare_vasp_restart",
            description="Prepare or dry-run a VASP continuation/restart from CONTCAR/POSCAR, stderr class, INCAR overrides, and scheduler target.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "mode": {"type": "string"},
                    "dry_run": {"type": "boolean"},
                    "write": {"type": "boolean"},
                    "incar_overrides": {"type": "object"},
                    "scheduler_target": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers["prepare_vasp_restart"],
        ),
        ToolSpec(
            name="generate_potcar_default",
            description="Generate an ordered POTCAR from POSCAR element order and a configured local POTCAR root or remote VASPKIT profile, with verification.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "backend": {"type": "string"},
                    "target": {"type": "string"},
                    "remote_root": {"type": "string"},
                    "profile": {"type": "string"},
                    "potcar_root": {"type": "string"},
                    "project_root": {"type": "string"},
                    "project_lease_path": {"type": "string"},
                    "lease_id": {"type": "string"},
                    "project_operation": {"type": "string"},
                    "resources": {"type": "object"},
                    "potential_family": {"type": "string"},
                    "potential_mapping": {
                        "type": "object",
                        "additionalProperties": {"type": "string"},
                    },
                    "write": {"type": "boolean"},
                    "authorization_ticket": {"type": "string"},
                    "authorization_ticket_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=_handlers["generate_potcar_default"],
        ),
        ToolSpec(
            name="submit_canonical_vasp_task",
            description="Delegate one locator/ref-bound VASP submission request to an injected test service or the signed default production factory.",
            input_schema=object_schema(
                vasp_submission_locator_schema_properties(_handlers),
                required=["request_id", "submission_locator", "submission_ref"],
            ),
            handler=_handlers["submit_canonical_vasp_task"],
        ),
        ToolSpec(
            name="remote_submit_canonical_vasp_task",
            description="Compatibility alias for the locator/ref-only VASP engine submission-service adapter.",
            input_schema=object_schema(
                vasp_submission_locator_schema_properties(_handlers),
                required=["request_id", "submission_locator", "submission_ref"],
            ),
            handler=_handlers["submit_canonical_vasp_task"],
        ),
        ToolSpec(
            name="vasp_remote_version_smoke",
            description="Run a short remote VASP module/executable availability smoke without submitting a job.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "module": {"type": "string"},
                    "executable": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
                }
            ),
            handler=_handlers["vasp_remote_version_smoke"],
        ),
    ]
