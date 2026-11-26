from __future__ import annotations

import errno
import hashlib
import importlib
import importlib.util
import json
import math
import os
import re
import shutil
import stat
from collections.abc import Callable
from contextlib import nullcontext
from datetime import UTC, datetime
from itertools import pairwise
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from types import ModuleType
from typing import Literal, Protocol

from chem_compute_core.contracts import ArtifactReceipt
from chem_compute_core.file_output import publish_new_bytes, write_new_bytes
from chem_compute_core.monitor_snapshot import MonitorLogObservation, MonitorSnapshotReceipt
from chem_compute_core.text_hygiene import write_text_lf
from chem_compute_core.transport_observation import (
    TransportExecutionLocation,
    TransportKind,
    TransportMissingPolicy,
    TransportObservationError,
    TransportOperation,
    TransportPathDomain,
    TransportPathObservation,
    TransportPathStatus,
    TransportReceiptStatus,
)
from chem_compute_vasp.analyze import (
    VaspRealAdsorptionAnalysisRequest,
    analyze_vasp_real_adsorption_outputs,
)
from chem_compute_vasp.charge_difference import (
    charge_difference_fragment_inputs,
    charge_difference_fragment_plan,
    charge_difference_nbands_review,
    planar_charge_difference,
)
from chem_compute_vasp.daily_science import (
    incar_values,
    outcar_harmonic_thermochemistry,
    parse_slow_growth_report,
)
from chem_compute_vasp.diagnostic_trends import analyze_md_temperature, summarize_output_trends
from chem_compute_vasp.dos import parse_vasp_dos, render_vaspkit_pdos_png, vaspkit_projected_dos_sum
from chem_compute_vasp.force_metrics import parse_force_metrics
from chem_compute_vasp.incar_annotations import (
    TEACHER_INCAR_TEMPLATE_VERSION,
    missing_task_parameter_reasons,
    render_annotated_incar,
)
from chem_compute_vasp.incar_catalog import DEFAULT_VASP_VERSION, TAG_CATALOG_SOURCE
from chem_compute_vasp.magnetic_seeds import (
    element_table_magmom,
    inherit_collinear_moments,
    propagate_bulk_afm_candidate,
    read_collinear_site_moments,
    wyckoff_magnetic_candidates,
)
from chem_compute_vasp.modeling.adsorbate_vibration import adsorbate_vibration_policy
from chem_compute_vasp.modeling.electrochemistry import fixed_charge_work_function_series
from chem_compute_vasp.neb_barrier_qualification import (
    VaspNebBarrierQualificationRequest,
    qualify_vasp_neb_barrier,
)
from chem_compute_vasp.neb_observation import (
    RuntimeFatalState,
    VaspNebImageInput,
    VaspNebObservation,
    VaspNebObservationOperation,
    VaspNebObservationRequest,
    VaspNebObservationStatus,
    VaspNebParserFile,
    parse_neb_structure_fingerprint,
    parse_vasp_neb_observation,
)
from chem_compute_vasp.oszicar_electronic import (
    OSZICAR_ELECTRONIC_CONTRACT,
    parse_oszicar_electronic_history,
)
from chem_compute_vasp.parse import (
    VaspRealOutputDirectoryRequest,
    parse_vasp_real_output_directory,
)
from chem_compute_vasp.submission_service import VaspSubmissionLocatorRequest
from chem_compute_vasp.text_output import (
    NELM_REACHED_PATTERNS,
    OUTCAR_ERROR_PATTERNS,
    ElectronicCycleTracker,
    collect_outcar_error_markers,
    detect_nelm_reached,
    parse_poscar_summary,
    parse_poscar_summary_text,
    parse_runbook_summary,
    parse_vasp_stderr,
    read_bounded,
    stream_outcar_summary,
    stream_vasprun_summary,
)
from chem_mcp_shared import (
    DEFAULT_AUDIT_ROOT,
    LOCAL_VASPKIT_FIXED_STRUCTURE,
    MAX_REMOTE_SNAPSHOT_FILE_BYTES,
    PROJECT_ROOT,
    REMOTE_DEFAULT_TARGET,
    REMOTE_PROJECT_ROOT,
    JsonDict,
    ToolSpec,
    local_command_path,
    local_vaspkit_pbe_library,
    normalize_remote_target,
    object_schema,
    optional_string,
    project_transport_receipt,
    quote_linux,
    quote_linux_args,
    read_audit_text,
    remote_python_functions,
    run_local_vaspkit,
    run_remote_process,
)
from pydantic import ValidationError

from chem_compute_core import DomainRef
from servers import vasp_remote_audit
from servers.authorization import (
    AuthorizationTicketRootPolicyError,
    assert_no_reparse_path,
    resolve_bound_ticket,
    validate_authorization_ticket_scope,
    validate_project_lease_scope,
)
from servers.parser_checkpoint_inspection import parser_checkpoint_inspection_tool
from servers.vasp_daily_publication import tools as vasp_daily_publication_tools
from servers.vasp_electrochemistry_tools import tools as vasp_electrochemistry_tools
from servers.vasp_modeling_tools import vasp_modeling_tools
from servers.vasp_remote_audit import remote_path_name, safe_snapshot_dir_name
from servers.vasp_submission_archive import tools as vasp_submission_archive_tools
from servers.vasp_submission_materialization import tools as vasp_submission_materialization_tools
from servers.vasp_submission_outputs import tools as vasp_submission_output_tools

WINDOWS_PATHS = os.name == "nt"


class _VaspSubmissionResultPort(Protocol):
    def model_dump(self, *, mode: str) -> JsonDict: ...


class _VaspSubmissionServicePort(Protocol):
    def submit(
        self,
        request: VaspSubmissionLocatorRequest,
    ) -> _VaspSubmissionResultPort: ...


_vasp_submission_service: _VaspSubmissionServicePort | None = None
_vasp_submission_service_factory: (
    Callable[[VaspSubmissionLocatorRequest], _VaspSubmissionServicePort] | None
) = None
_neb_project_qualification_runtime_factory: Callable[[Path], object] | None = None

VaspNebParserLogicalName = Literal["POSCAR", "CONTCAR", "OSZICAR", "OUTCAR"]

VASP_NEB_PARSER_FILE_LIMITS: dict[VaspNebParserLogicalName, int] = {
    "POSCAR": 64 * 1024,
    "CONTCAR": 64 * 1024,
    "OSZICAR": 64 * 1024,
    "OUTCAR": 256 * 1024,
}

STRUCTURE_PACKAGE_REQUIRED_FAMILIES = {
    "adsorption",
    "slab",
    "surface",
    "interface",
    "defect",
    "neb",
    "aimd",
}

VASP_CRITICAL_INCAR_PARAMS = {
    "ENCUT",
    "ISPIN",
    "ISMEAR",
    "SIGMA",
    "EDIFF",
    "EDIFFG",
    "ISIF",
    "IBRION",
    "NSW",
    "MAGMOM",
    "LDAU",
    "LDAUU",
    "LDAUL",
    "LDAUJ",
}

VASP_FAMILY_REASON_PARAMS = {
    "neb": {"IMAGES", "LCLIMB", "SPRING", "IOPT", "POTIM", "LWAVE", "LCHARG"},
    "band": {"ICHARG", "LWAVE", "LORBIT"},
    "dos": {"NEDOS", "LORBIT", "ISMEAR", "SIGMA"},
    "phonon": {"IBRION", "POTIM", "NFREE"},
    "aimd": {"MDALGO", "TEBEG", "TEEND", "POTIM", "NSW", "SMASS"},
    "soc": {"LSORBIT", "SAXIS", "MAGMOM", "GGA_COMPAT"},
    "hybrid": {"LHFCALC", "HFSCREEN", "AEXX", "ALGO", "TIME"},
}


def vasp_submit_chain_schema_properties() -> JsonDict:
    return {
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


def vasp_submission_locator_schema_properties() -> JsonDict:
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


def configure_vasp_submission_service(
    service: _VaspSubmissionServicePort | None,
) -> None:
    if service is not None and not callable(getattr(service, "submit", None)):
        raise TypeError("VASP submission service must expose submit()")
    global _vasp_submission_service
    _vasp_submission_service = service


def configure_vasp_submission_service_factory(
    factory: Callable[[VaspSubmissionLocatorRequest], _VaspSubmissionServicePort] | None,
) -> None:
    if factory is not None and not callable(factory):
        raise TypeError("VASP submission service factory must be callable")
    global _vasp_submission_service_factory
    _vasp_submission_service_factory = factory


def vasp_neb_parser_schema_properties() -> JsonDict:
    return {
        "workdir": {"type": "string"},
        "remote_workdir": {"type": "string"},
        "backend": {"type": "string", "enum": ["local", "remote"]},
        "target": {"type": "string"},
        "fixture_stdout": {"type": "string"},
        "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300},
    }


def tools() -> list[ToolSpec]:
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
        ToolSpec(
            name="vasp_profile",
            description="Return audited VASP, parser, and helper-tool availability.",
            input_schema=object_schema({}),
            handler=vasp_profile,
        ),
        ToolSpec(
            name="vasp_rule_catalog",
            description="Return the 26-section VASP task-readiness and acceptance rule catalog.",
            input_schema=object_schema({}),
            handler=vasp_rule_catalog,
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
            handler=vasp_task_readiness_audit,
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
            handler=vasp_validate_input_set,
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
            handler=vasp_parse_oszicar,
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
            handler=vasp_parse_outcar_summary,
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
            handler=vasp_parse_vasprun,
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
            handler=vasp_diagnose_convergence,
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
            handler=vasp_acceptance_check,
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
            handler=vasp_task_family_check,
        ),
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
            handler=vasp_neb_input_consistency_gate,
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
            handler=stage_vasp_neb_continuation,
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
            handler=prepare_vasp_neb_continuation_submission,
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
            handler=issue_vasp_neb_continuation_submission,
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
            input_schema=object_schema(vasp_neb_parser_schema_properties()),
            handler=vasp_neb_check,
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
                            "output_directory": {"type": "string", "description": "New local directory under neb_workdir."},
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
                            "temperature_k", "expected_mode_count",
                            "initial_outcar", "transition_outcar", "final_outcar",
                        ],
                        "additionalProperties": False,
                    },
                },
                required=["request"],
            ),
            handler=vasp_neb_qualify_barrier,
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
            handler=vasp_neb_qualify_project,
        ),
        ToolSpec(
            name="vasp_dos_band_check",
            description="Check DOS/band prerequisites and output artifacts such as DOSCAR, EIGENVAL, PROCAR, and vasprun.xml.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
                Path(str(arguments["workdir"])).resolve(), "dos_band", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_phonon_check",
            description="Check phonon/DFPT/frozen-phonon input and force-constant artifact readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
                Path(str(arguments["workdir"])).resolve(), "phonon", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_aimd_check",
            description="Check AIMD trajectory, ensemble, step-count, and drift-readiness artifacts.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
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
            handler=vasp_soc_magnetism_check,
        ),
        ToolSpec(
            name="vasp_charge_post_check",
            description="Prepare or analyze charge-difference, ELF and LOBSTER inputs and results, or fit a fixed-charge work-function series.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "inspect_elf": {"type": "boolean", "description": "Inspect a local ELFCAR grid and spin-channel ranges."},
                    "fixed_charge_series": {
                        "type": "object",
                        "properties": {
                            "vacuum_side": {"type": "string", "enum": ["upper", "lower", "mean"]},
                            "reference_energy_ev": {"type": "number"},
                            "locpot_windows": {
                                "type": "object",
                                "additionalProperties": False,
                                "properties": {
                                    side: {"type": "array", "items": {"type": "number", "minimum": 0, "maximum": 1},
                                           "minItems": 2, "maxItems": 2}
                                    for side in ("upper", "lower")
                                },
                                "description": "Explicit vacuum windows along the fractional c axis for a supplied LOCPOT fallback.",
                            },
                            "points": {
                                "type": "array", "minItems": 2, "maxItems": 24,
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
                            "structure": {"type": "string", "description": "Final structure file under workdir."},
                            "output_directory": {"type": "string", "description": "New directory under workdir."},
                        },
                        "required": ["structure", "output_directory"],
                        "additionalProperties": False,
                    },
                    "prepare_lobster_reference": {
                        "type": "object",
                        "properties": {
                            "structure": {"type": "string"},
                            "output_directory": {"type": "string"},
                            "lobsterin": {"type": "string", "description": "Reviewed LOBSTER input file under workdir."},
                            "nbands": {"type": "integer", "minimum": 1, "description": "Explicit NBANDS for the chosen LOBSTER basis."},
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
                                "type": "array", "items": {"type": "integer", "minimum": 1},
                                "minItems": 3, "maxItems": 3,
                            },
                            "adsorbate_indices": {
                                "type": "array", "items": {"type": "integer", "minimum": 0},
                                "minItems": 1, "uniqueItems": True,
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
                        "oneOf": [{"required": ["system"]}, {"required": ["system_structure", "fft_grid"]}],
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
            handler=vasp_charge_post_check,
        ),
        ToolSpec(
            name="vasp_defect_check",
            description="Check charged-defect VASP artifacts, charge state hints, corrections, and potential alignment inputs.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
                Path(str(arguments["workdir"])).resolve(), "defect", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_hybrid_check",
            description="Check HSE/hybrid/GW/RPA prerequisites and expensive-run restart artifacts.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
                Path(str(arguments["workdir"])).resolve(), "hybrid", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_elastic_eos_check",
            description="Check elastic/stress/EOS series directories and stress/volume output readiness.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
                Path(str(arguments["workdir"])).resolve(), "elastic_eos", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_restart_check",
            description="Check restart/recovery readiness from STOPCAR/WAVECAR/CHGCAR/CONTCAR and prior stderr.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: vasp_family_result(
                Path(str(arguments["workdir"])).resolve(), "restart", "acceptance"
            ),
        ),
        ToolSpec(
            name="vasp_parse_neb",
            description="Parse bounded local or remote NEB image observations; barrier, MEP, TS, and scientific success are not qualified.",
            input_schema=object_schema(vasp_neb_parser_schema_properties()),
            handler=vasp_parse_neb,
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
            handler=vasp_parse_dos_curves,
        ),
        ToolSpec(
            name="vasp_parse_dos_band",
            description="Summarize DOSCAR, EIGENVAL, PROCAR and BAND_CENTER, or sum selected orbitals in VASPKIT PDOS tables.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "occupancy_cutoff": {
                        "type": "number", "minimum": 0, "maximum": 2,
                        "description": "Optional EIGENVAL minimum occupied population. Zero uses strictly positive occupancy.",
                    },
                    "projected_dos": {
                        "type": "object",
                        "properties": {
                            "file": {"type": "string", "description": "Unpolarized or spin-up DAT file under workdir."},
                            "spin_down_file": {"type": "string", "description": "Optional matching spin-down DAT file."},
                            "output_dat": {
                                "type": "string",
                                "description": "Optional new DAT table under workdir. Spin densities retain their stored signs.",
                            },
                            "output_png": {
                                "type": "string",
                                "description": "Optional PNG under workdir. Draw spin-down on the negative half-axis.",
                            },
                            "orbitals": {
                                "type": "array", "items": {"type": "string"},
                                "minItems": 1, "maxItems": 16, "uniqueItems": True,
                            },
                        },
                        "required": ["file", "orbitals"],
                        "additionalProperties": False,
                    },
                },
                required=["workdir"],
            ),
            handler=vasp_parse_dos_band,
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
            handler=vasp_parse_aimd,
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
                        "type": "array", "items": {"type": "string"},
                        "minItems": 1, "maxItems": 32, "uniqueItems": True,
                        "description": "Additional frequency OUTCAR files under workdir to summarize individually.",
                    },
                },
                required=["workdir"],
            ),
            handler=vasp_parse_phonon,
        ),
        ToolSpec(
            name="vasp_parse_elastic_eos",
            description="Parse elastic/EOS directory series for volume, energy, stress hints, and fitting input rows.",
            input_schema=object_schema({"workdir": {"type": "string"}}, required=["workdir"]),
            handler=lambda arguments: parse_elastic_eos_result(
                Path(str(arguments["workdir"])).resolve()
            ),
        ),
        ToolSpec(
            name="vasp_validate_incar_profile",
            description="Validate INCAR settings against method profiles: static, relax, slab, adsorption, neb, dos, band, aimd, soc, or hse.",
            input_schema=object_schema(
                {
                    **vasp_neb_parser_schema_properties(),
                    "profile": {"type": "string"},
                    "runbook": {"type": "string"},
                    "require_runbook_profile": {"type": "boolean"},
                },
                required=["profile"],
            ),
            handler=vasp_validate_incar_profile,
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
            handler=lambda arguments: vasp_recovery_advice(
                Path(str(arguments["workdir"])).resolve()
            ),
        ),
        ToolSpec(
            name="vasp_task_family_matrix",
            description="Return the VASP task-family matrix: inputs, outputs, parser, acceptance, restart, and postprocess routes.",
            input_schema=object_schema({"task_family": {"type": "string"}}),
            handler=vasp_task_family_matrix,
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
                            "mode": {"type": "string", "enum": ["wyckoff", "inherit_bulk", "distance_afm"]},
                            "group_moments": {
                                "type": "object",
                                "additionalProperties": {"type": "number", "exclusiveMinimum": 0},
                            },
                            "symprec_angstrom": {"type": "number", "exclusiveMinimum": 0},
                            "bulk_workdir": {"type": "string", "description": "Local bulk calculation or collected copy."},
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
                                "type": "object", "additionalProperties": {"type": "number"},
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
                        "required": ["mode", "initial_k", "steps", "time_step_fs", "output_interval"],
                        "additionalProperties": False,
                    },
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer"},
                },
                required=["workdir"],
            ),
            handler=vasp_recommend_task_settings,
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
            handler=vasp_parameter_reason_coverage,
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
            handler=lambda values: vasp_input_bundle_compile(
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
                    "record_manifest": {"type": "boolean", "description": "Write a separate local manifest; the project facade stores receipts in its task database instead."},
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
            handler=vasp_materialize_input_bundle,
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
            handler=vasp_kpoints_plan,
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
            handler=vasp_potcar_verify_order,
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
            handler=vasp_acceptance_by_family,
        ),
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
            handler=vasp_real_adsorption_qualify,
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
            handler=vasp_postprocess_route,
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
            handler=vasp_restart_plan,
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
            handler=vasp_task_dependency_dag_check,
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
            handler=vasp_cost_queue_strategy,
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
            handler=vasp_canonical_directory_check,
        ),
        ToolSpec(
            name="vasp_compute_task_audit",
            description="Merge structure, VASP, remote, postprocess, provenance, dependency DAG, cost, and canonical directory checks into one JSON risk report.",
            input_schema=object_schema(
                {
                    "workdir": {"type": "string"},
                    "task_directories": {
                        "type": "array", "items": {"type": "string"},
                        "minItems": 1, "maxItems": 32, "uniqueItems": True,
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
            handler=vasp_compute_task_audit,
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
            handler=classify_vasp_campaign,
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
            handler=classify_vasp_campaign_dag,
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
            handler=diagnose_vasp_stage_failure,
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
            handler=monitor_vasp_campaign_readonly,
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
                    **vasp_submit_chain_schema_properties(),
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
            handler=preflight_vasp_submission_strategy,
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
            handler=prepare_vasp_restart,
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
            handler=generate_potcar_default,
        ),
        ToolSpec(
            name="submit_canonical_vasp_task",
            description="Delegate one locator/ref-bound VASP submission request to an injected test service or the signed default production factory.",
            input_schema=object_schema(
                vasp_submission_locator_schema_properties(),
                required=["request_id", "submission_locator", "submission_ref"],
            ),
            handler=submit_canonical_vasp_task,
        ),
        ToolSpec(
            name="remote_submit_canonical_vasp_task",
            description="Compatibility alias for the locator/ref-only VASP engine submission-service adapter.",
            input_schema=object_schema(
                vasp_submission_locator_schema_properties(),
                required=["request_id", "submission_locator", "submission_ref"],
            ),
            handler=submit_canonical_vasp_task,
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
            handler=vasp_remote_version_smoke,
        ),
    ]


def load_vasp_audit_module() -> ModuleType:
    module_path = Path(__file__).with_name("vasp_audit.py")
    spec = importlib.util.spec_from_file_location("chem_compute_mcp_vasp_audit", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load VASP audit module from {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def vasp_rule_catalog(arguments: JsonDict) -> JsonDict:
    return load_vasp_audit_module().rule_catalog(arguments)


def vasp_task_readiness_audit(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    if not is_remote_backend(backend):
        return load_vasp_audit_module().build_task_readiness_audit(arguments)
    target = normalize_remote_target(optional_string(arguments.get("target")))
    source_workdir = str(arguments["workdir"])
    snapshot = snapshot_remote_single_vasp_workdir(
        source_workdir=source_workdir,
        target=target,
        fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
        max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
        prefix="chem_compute_vasp_readiness_",
        remote_root=optional_string(arguments.get("remote_root")),
    )
    if snapshot.get("status") != "ok":
        return {
            "status": "BLOCK",
            "risk_level": "BLOCK",
            "backend": "remote",
            "target": target,
            "workdir": source_workdir,
            "source_workdir": source_workdir,
            "snapshot_workdir": str(snapshot.get("local_workdir") or ""),
            "findings": [
                {
                    "section": "directory_integrity",
                    "check_id": "remote.snapshot_failed",
                    "risk": "BLOCK",
                    "evidence_file": source_workdir,
                    "actual_value": snapshot.get("status"),
                    "expected_rule": "remote snapshot readable",
                    "impact": "Readiness audit cannot inspect remote task evidence.",
                }
            ],
            "remote": {
                "status": snapshot.get("status"),
                "files": snapshot.get("files", []),
                "execution": snapshot.get("execution", {}),
            },
            "can_promote_to_success": False,
        }
    local_arguments = dict(arguments)
    local_arguments["backend"] = "local"
    local_arguments["workdir"] = str(snapshot["local_workdir"])
    result = load_vasp_audit_module().build_task_readiness_audit(local_arguments)
    result["backend"] = "remote"
    result["target"] = target
    result["workdir"] = source_workdir
    result["source_workdir"] = source_workdir
    result["snapshot_workdir"] = str(snapshot["local_workdir"])
    result["remote"] = {
        "status": snapshot.get("status"),
        "files": snapshot.get("files", []),
        "execution": snapshot.get("execution", {}),
    }
    return result


def vasp_profile(_arguments: JsonDict) -> JsonDict:
    audit_text = read_audit_text("cluster-yzw-audit.txt")
    packages = load_main_python_packages()
    return {
        "status": "ok",
        "audit_root": str(DEFAULT_AUDIT_ROOT),
        "remote": {
            "target": "yzw-cluster",
            "module_hints": [
                module
                for module in ["VASP/6.2.1", "VASP/5.4.4-jcpack", "VASPKIT/1.4.0"]
                if module in audit_text
            ],
            "executables_seen": [
                exe for exe in ["vasp_std", "vasp_gam", "vasp_ncl", "vaspkit"] if exe in audit_text
            ],
        },
        "python_packages": {
            "pymatgen": packages.get("pymatgen"),
            "cclib": packages.get("cclib"),
            "custodian": packages.get("custodian"),
        },
        "reuse_mode": "wrap audited tools and use lightweight fixture parsers; no new dependency installed",
    }


def vasp_validate_input_set(arguments: JsonDict) -> JsonDict:
    if is_remote_backend(arguments.get("backend")):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_workdir = str(arguments["workdir"])
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_validate_",
            remote_root=optional_string(arguments.get("remote_root")),
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if item.get("name")
        }
        result = vasp_validate_input_set(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot["status"],
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        for file_info in result.get("files", {}).values():
            if file_info.get("path"):
                file_info["snapshot_path"] = file_info["path"]
                file_info["path"] = replace_snapshot_prefix(
                    str(file_info["path"]), str(snapshot["local_workdir"]), source_workdir
                )
        structure_summary = result.get("structure")
        if isinstance(structure_summary, dict) and structure_summary.get("path"):
            structure_summary["snapshot_path"] = structure_summary["path"]
            structure_summary["path"] = replace_snapshot_prefix(
                str(structure_summary["path"]), str(snapshot["local_workdir"]), source_workdir
            )
        remote_exists = {
            str(item.get("name")): bool(item.get("exists")) for item in snapshot.get("files", [])
        }
        missing_after_metadata = []
        for name, file_info in result.get("files", {}).items():
            if remote_exists.get(str(name)):
                file_info["exists"] = True
            elif not file_info.get("exists"):
                missing_after_metadata.append(str(name))
        result["problems"] = [
            problem for problem in result.get("problems", []) if problem != "missing_required_files"
        ]
        if missing_after_metadata:
            result["problems"].append("missing_required_files")
        result["status"] = "ok" if not result["problems"] else "invalid"
        result["workdir"] = source_workdir
        return result
    workdir = Path(str(arguments["workdir"])).resolve()
    required = ["INCAR", "POSCAR", "KPOINTS", "POTCAR"]
    files = {name: workdir / name for name in required}
    missing = [name for name, path in files.items() if not path.exists()]
    problems: list[str] = []
    warnings: list[str] = []
    if files["POTCAR"].exists():
        potcar_size = files["POTCAR"].stat().st_size
        if potcar_size <= 0:
            problems.append("empty_potcar")
        warnings.append("POTCAR is licensed material; verify provenance and do not commit it")
    if files["INCAR"].exists():
        incar = incar_values(files["INCAR"].read_text(encoding="utf-8", errors="replace"))
        if "ENCUT" not in incar:
            warnings.append("INCAR missing explicit ENCUT")
        if "EDIFF" not in incar:
            warnings.append("INCAR missing explicit EDIFF")
    if files["KPOINTS"].exists():
        kpoints = files["KPOINTS"].read_text(encoding="utf-8", errors="replace").strip()
        if not kpoints:
            problems.append("empty_kpoints")
    structure_summary = None
    if files["POSCAR"].exists():
        structure_summary = parse_vasp_audit_poscar(files["POSCAR"])
        problems.extend(str(problem) for problem in structure_summary.get("problems") or [])
        selective_policy = arguments.get("selective_dynamics_policy")
        if selective_policy is not None:
            try:
                structure_module = importlib.import_module("servers.structure")
                parsed_structure = structure_module.parse_poscar(files["POSCAR"])
                policy_audit = structure_module.audit_selective_dynamics_policy(
                    parsed_structure, selective_policy
                )
                if policy_audit.get("status") == "PASS":
                    structure_summary["selective_dynamics_policy"] = policy_audit["summary"]
                problems.extend(policy_audit.get("blockers") or [])
            except (OSError, TypeError, ValueError):
                problems.append("selective_dynamics_policy_poscar_invalid")
    remote_file_metadata = arguments.get("remote_file_metadata")
    if missing and isinstance(remote_file_metadata, dict):
        missing = [
            name
            for name in missing
            if not bool(
                (remote_file_metadata.get(name) or {}).get("exists")
                or (remote_file_metadata.get(name) or {}).get("fetched")
            )
        ]
        if not missing:
            problems = [problem for problem in problems if problem != "missing_required_files"]
    if missing:
        problems.append("missing_required_files")
    current_manifest = build_vasp_input_identity_manifest(
        file_manifest=build_vasp_input_file_manifest(
            workdir, remote_file_metadata=remote_file_metadata
        ),
        task_family=optional_string(arguments.get("task_family")) or "unspecified",
        poscar_path=files["POSCAR"],
        potcar_path=files["POTCAR"],
        potential_family=optional_string(arguments.get("potential_family")),
        potential_mapping=arguments.get("potential_mapping"),
    )
    problems.extend(str(item) for item in current_manifest.get("blockers") or [])
    potcar_validation_path = files["POTCAR"]
    if not potcar_validation_path.is_file() and (workdir / "POTCAR.symbols").is_file():
        potcar_validation_path = workdir / "POTCAR.symbols"
    if files["POSCAR"].is_file() and potcar_validation_path.is_file():
        potcar_order = vasp_potcar_verify_order(
            {
                "poscar_path": str(files["POSCAR"]),
                "potcar_path": str(potcar_validation_path),
                "potential_family": arguments.get("potential_family"),
                "potential_mapping": arguments.get("potential_mapping"),
            }
        )
        if potcar_order.get("status") != "ok":
            problems.extend(str(item) for item in potcar_order.get("problems") or [])
    expected_manifest = arguments.get("expected_manifest")
    identity_check = {"status": "not_requested", "blockers": []}
    if isinstance(expected_manifest, dict):
        identity_check = validate_vasp_input_identity_manifest(
            expected_manifest=expected_manifest,
            actual_manifest=current_manifest,
            workdir=workdir,
            task_family=optional_string(arguments.get("task_family")),
        )
        problems.extend(identity_check["blockers"])
    return {
        "status": "ok" if not problems else "invalid",
        "backend": "local",
        "workdir": str(workdir),
        "files": {
            name: {"path": str(path), "exists": path.exists()} for name, path in files.items()
        },
        "structure": structure_summary,
        "problems": problems,
        "warnings": warnings,
        "input_manifest": current_manifest,
        "input_manifest_check": identity_check,
    }


def vasp_task_family_matrix(arguments: JsonDict) -> JsonDict:
    requested = optional_string(arguments.get("task_family"))
    if requested:
        family = normalize_task_family(requested)
        if family not in VASP_TASK_FAMILY_MATRIX:
            raise ValueError(f"unsupported VASP task family: {family}")
        families = {family: VASP_TASK_FAMILY_MATRIX[family]}
    else:
        families = VASP_TASK_FAMILY_MATRIX
    return {
        "status": "ok",
        "family_count": len(families),
        "families": families,
    }


def vasp_recommend_task_settings(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    source_workdir = str(arguments["workdir"])
    if is_remote_backend(backend):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_recommend_",
        )
        if snapshot.get("status") != "ok" or not snapshot.get("local_workdir"):
            return {
                "status": "BLOCK",
                "tool": "vasp_recommend_task_settings",
                "backend": "remote",
                "target": target,
                "workdir": source_workdir,
                "source_workdir": source_workdir,
                "blockers": ["remote_snapshot_failed"],
                "warnings": [],
                "side_effect_level": "P0_readonly",
                "can_apply_automatically": False,
                "can_promote_to_success": False,
                "remote": {
                    "status": snapshot.get("status"),
                    "files": snapshot.get("files", []),
                    "execution": snapshot.get("execution", {}),
                },
            }
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments.pop("structure_path", None)
        bare_snapshot = None
        if (
            normalize_task_family(str(arguments.get("task_family") or "relax")) == "phonon"
            and (bare_workdir := optional_string(arguments.get("bare_slab_workdir")))
        ):
            bare_snapshot = snapshot_remote_single_vasp_workdir(
                source_workdir=bare_workdir,
                target=target,
                fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
                max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
                prefix="chem_compute_vasp_bare_slab_",
            )
            local_arguments["bare_slab_workdir"] = (
                bare_snapshot.get("local_workdir") if bare_snapshot.get("status") == "ok" else None
            )
        result = vasp_recommend_task_settings(local_arguments)
        if bare_snapshot is not None and not local_arguments["bare_slab_workdir"]:
            result.setdefault("recommendation", {})["adsorbate_vibration"] = {
                "status": "unavailable",
                "reason": "remote_bare_slab_snapshot_failed",
            }
        result["backend"] = "remote"
        result["target"] = target
        result["workdir"] = source_workdir
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result

    workdir = Path(source_workdir).resolve()
    family = normalize_task_family(str(arguments.get("task_family") or "relax"))
    if family not in VASP_TASK_FAMILY_MATRIX:
        return {
            "status": "BLOCK",
            "tool": "vasp_recommend_task_settings",
            "backend": "local",
            "workdir": str(workdir),
            "blockers": [f"unsupported_task_family:{family}"],
            "warnings": [],
            "side_effect_level": "P0_readonly",
            "can_apply_automatically": False,
            "can_promote_to_success": False,
        }
    structure_path = Path(str(arguments.get("structure_path") or workdir / "POSCAR")).resolve()
    poscar = parse_vasp_audit_poscar(structure_path)
    blockers: list[str] = []
    warnings: list[str] = []
    assumptions = ["recommendation_is_review_only_not_input_generation"]
    if not poscar.get("parseable"):
        blockers.append("structure_not_parseable")
    surface_axis = (optional_string(arguments.get("surface_axis")) or "z").lower()
    if surface_axis not in {"x", "y", "z"}:
        warnings.append(f"unsupported_surface_axis:{surface_axis}")
        surface_axis = "z"
    assumptions.append("structure_axis_inferred_from_poscar")
    system_type = optional_string(arguments.get("system_type")) or infer_vasp_recommend_system_type(
        family
    )
    method_profile = optional_string(arguments.get("method_profile")) or normalize_profile(family)
    structure_summary = vasp_recommend_structure_summary(poscar, surface_axis)
    atom_indices_index_base = arguments.get("atom_indices_index_base")
    selective = vasp_recommend_selective_dynamics(
        poscar,
        family=family,
        system_type=system_type,
        surface_axis=surface_axis,
        adsorbate_indices=[int(value) for value in arguments.get("adsorbate_indices") or []],
        slab_indices=[int(value) for value in arguments.get("slab_indices") or []],
        atom_indices_index_base=(
            1 if atom_indices_index_base is None else int(atom_indices_index_base)
        ),
        fixed_layer_count=int(arguments.get("fixed_layer_count") or 1),
    )
    warnings.extend(selective["warnings"])
    assumptions.extend(selective["assumptions"])
    recommendation = {
        "selective_dynamics": selective["recommendation"],
        "incar": vasp_recommend_incar_settings(family, method_profile, system_type),
        "kpoints": vasp_recommend_kpoints_settings(family, system_type),
    }
    if arguments.get("include_element_magmom") is True and poscar.get("parseable"):
        seed = element_table_magmom(structure_summary["symbols"], structure_summary["counts"])
        if seed["status"] == "candidate" and family != "soc_magnetism":
            recommendation["incar"]["MAGMOM"] = seed
        else:
            if family == "soc_magnetism" and seed["status"] == "candidate":
                seed = {**seed, "status": "collinear_candidate_only"}
            recommendation["element_magmom"] = seed
    if isinstance(magnetic_order := arguments.get("magnetic_order"), dict):
        recommendation["magnetic_order"] = _recommend_magnetic_order(structure_path, magnetic_order)
    if schedule := arguments.get("aimd_temperature_schedule"):
        if family != "aimd":
            raise ValueError("aimd_temperature_schedule_requires_aimd_task_family")
        recommendation["aimd_temperature_schedule"] = recommend_aimd_temperature_schedule(schedule)
    if family == "phonon" and (bare_workdir := optional_string(arguments.get("bare_slab_workdir"))):
        recommendation["adsorbate_vibration"] = _recommend_adsorbate_vibration(
            structure_path,
            Path(bare_workdir).resolve() / "POSCAR",
            max_distance=float(arguments.get("slab_match_distance_angstrom") or 0.5),
        )
    status = "BLOCK" if blockers else "REVIEW"
    return {
        "status": status,
        "tool": "vasp_recommend_task_settings",
        "backend": "local",
        "workdir": str(workdir),
        "task_family": family,
        "system_type": system_type,
        "method_profile": method_profile,
        "structure_path": str(structure_path),
        "structure_summary": structure_summary,
        "recommendation": recommendation,
        "evidence_mode": optional_string(arguments.get("evidence_mode"))
        or "official_docs_and_internal_profiles",
        "evidence_refs": vasp_recommendation_evidence_refs(family, system_type),
        "assumptions": sorted(set(assumptions)),
        "warnings": sorted(set(warnings)),
        "blockers": blockers,
        "application_plan": {
            "writes_files": False,
            "apply_tool": "future_vasp_apply_recommended_settings",
            "requires_explicit_user_confirmation": True,
            "provenance_required": True,
        },
        "side_effect_level": "P0_readonly",
        "requires_user_review": True,
        "can_apply_automatically": False,
        "can_promote_to_success": False,
    }


def recommend_aimd_temperature_schedule(settings: JsonDict) -> JsonDict:
    """Translate the pure-DFT branches of the site's AIMD-calculation menu."""
    mode = settings["mode"]
    first = settings["initial_k"]
    last = settings.get("final_k", first if mode == "equilibrium" else None)
    if last is None or (mode == "equilibrium" and last != first):
        raise ValueError("annealing_needs_final_temperature_and_equilibrium_needs_equal_temperatures")
    values = (first, last, settings["time_step_fs"])
    if not all(math.isfinite(value) and value > 0 for value in values):
        raise ValueError("positive_finite_aimd_temperatures_and_step_required")
    overrides = {
        "IBRION": 0, "ISYM": 0, "NSW": settings["steps"], "POTIM": settings["time_step_fs"],
        "NBLOCK": settings["output_interval"], "TEBEG": first, "TEEND": last,
        "ML_LMLFF": ".FALSE.", "SMASS": -1 if mode == "annealing" else 0,
        "MDALGO": 0 if mode == "annealing" else 2,
    }
    return {
        "status": "candidate", "method": f"AIMD-calculation.pure_dft.{mode}.v1",
        "incar_overrides": overrides, "requires_review": True,
    }


def _recommend_magnetic_order(structure_path: Path, settings: JsonDict) -> JsonDict:
    try:
        if settings["mode"] == "wyckoff":
            return wyckoff_magnetic_candidates(
                structure_path,
                settings.get("group_moments", {}),
                symprec=settings.get("symprec_angstrom", 0.01),
            )
        if settings["mode"] == "inherit_bulk":
            return inherit_collinear_moments(
                structure_path,
                Path(settings["bulk_workdir"]).resolve(),
                settings["bulk_site_map"],
                scale=settings.get("scale", 1.2),
                unmapped_moments=settings.get("unmapped_moments"),
            )
        if settings["mode"] == "distance_afm":
            return propagate_bulk_afm_candidate(
                structure_path,
                Path(settings["bulk_workdir"]).resolve(),
                settings["anchors"],
                tolerance=settings.get("pair_tolerance_angstrom", 0.25),
                scale=settings.get("scale", 1.2),
                excluded_indices=settings.get("excluded_indices", ()),
            )
        raise ValueError("unsupported_magnetic_order_mode")
    except (ImportError, OSError, TypeError, ValueError, KeyError) as exc:
        return {"status": "unavailable", "reason": str(exc)}


def _recommend_adsorbate_vibration(
    structure_path: Path, bare_path: Path, *, max_distance: float
) -> JsonDict:
    from servers.structure import parse_poscar

    try:
        return adsorbate_vibration_policy(
            parse_poscar(bare_path), parse_poscar(structure_path),
            max_match_distance_angstrom=max_distance,
        )
    except ImportError:
        return {"status": "unavailable", "reason": "ase_distance_backend_unavailable"}
    except (OSError, ValueError, IndexError) as exc:
        return {"status": "unavailable", "reason": str(exc)}


def infer_vasp_recommend_system_type(family: str) -> str:
    if family in {"slab", "adsorption"}:
        return "slab_adsorbate" if family == "adsorption" else "slab"
    return "bulk_or_molecule"


def vasp_recommend_structure_summary(poscar: JsonDict, surface_axis: str) -> JsonDict:
    coordinates = poscar.get("cartesian") if isinstance(poscar.get("cartesian"), list) else []
    axis_index = {"x": 0, "y": 1, "z": 2}[surface_axis]
    axis_values = [
        float(coord[axis_index])
        for coord in coordinates
        if isinstance(coord, list) and len(coord) >= 3
    ]
    return {
        "parseable": bool(poscar.get("parseable")),
        "atom_count": poscar.get("atom_count"),
        "symbols": poscar.get("symbols") or [],
        "counts": poscar.get("counts") or [],
        "coordinate_mode": poscar.get("coordinate_mode"),
        "selective_dynamics_present": bool(poscar.get("selective_dynamics")),
        "surface_axis": surface_axis,
        "axis_min": min(axis_values) if axis_values else None,
        "axis_max": max(axis_values) if axis_values else None,
        "axis_span": (max(axis_values) - min(axis_values)) if axis_values else None,
        "vacuum_thickness": poscar.get("vacuum_thickness"),
    }


def vasp_recommend_selective_dynamics(
    poscar: JsonDict,
    *,
    family: str,
    system_type: str,
    surface_axis: str,
    adsorbate_indices: list[int],
    slab_indices: list[int],
    atom_indices_index_base: int,
    fixed_layer_count: int,
) -> JsonDict:
    warnings: list[str] = []
    assumptions: list[str] = []
    atom_count = int(poscar.get("atom_count") or 0)
    all_indices = list(range(1, atom_count + 1))
    coordinates = poscar.get("cartesian") if isinstance(poscar.get("cartesian"), list) else []
    axis_index = {"x": 0, "y": 1, "z": 2}[surface_axis]
    if family not in {"relax", "slab", "adsorption"}:
        return {
            "recommendation": {
                "strategy": "not_applicable",
                "fixed_atom_indices": [],
                "mobile_atom_indices": all_indices,
                "requires_user_review": True,
                "confidence": "low",
                "reason": f"Selective dynamics generation is not recommended for {family}.",
            },
            "warnings": [f"selective_dynamics_not_recommended_for:{family}"],
            "assumptions": [],
        }
    if not atom_count or not coordinates:
        return {
            "recommendation": {
                "strategy": "review_required",
                "fixed_atom_indices": [],
                "mobile_atom_indices": [],
                "requires_user_review": True,
                "confidence": "low",
                "reason": "POSCAR coordinates are not parseable.",
            },
            "warnings": ["cannot_recommend_selective_dynamics_without_parseable_structure"],
            "assumptions": [],
        }
    if atom_indices_index_base not in {0, 1}:
        return {
            "recommendation": {
                "strategy": "review_required",
                "fixed_atom_indices": [],
                "mobile_atom_indices": all_indices,
                "requires_user_review": True,
                "confidence": "low",
                "reason": "Atom index base must be explicitly 0 or 1.",
            },
            "warnings": ["atom_indices_index_base_invalid"],
            "assumptions": [],
        }

    def normalize_indices(values: list[int]) -> list[int]:
        return [value + 1 for value in values] if atom_indices_index_base == 0 else list(values)

    normalized_adsorbate_indices = normalize_indices(adsorbate_indices)
    normalized_slab_indices = normalize_indices(slab_indices)
    valid_adsorbate = sorted(
        {idx for idx in normalized_adsorbate_indices if 1 <= idx <= atom_count}
    )
    if normalized_adsorbate_indices and len(valid_adsorbate) != len(
        set(normalized_adsorbate_indices)
    ):
        warnings.append("adsorbate_indices_out_of_range_ignored")
    if not valid_adsorbate and system_type == "slab_adsorbate":
        warnings.append("adsorbate_indices_missing_selective_dynamics_requires_review")
        assumptions.append("adsorbate_identity_not_inferred")
    slab_candidates = sorted(
        {
            idx
            for idx in (normalized_slab_indices or all_indices)
            if 1 <= idx <= atom_count and idx not in set(valid_adsorbate)
        }
    )
    axis_rows = []
    for idx in slab_candidates:
        coord = coordinates[idx - 1]
        if isinstance(coord, list) and len(coord) >= 3:
            axis_rows.append((idx, float(coord[axis_index])))
    axis_rows.sort(key=lambda item: item[1])
    unique_levels: list[float] = []
    for _idx, value in axis_rows:
        if not unique_levels or abs(value - unique_levels[-1]) > 0.35:
            unique_levels.append(value)
        if len(unique_levels) >= fixed_layer_count:
            break
    if not unique_levels and axis_rows:
        unique_levels = [axis_rows[0][1]]
    fixed = [
        idx
        for idx, value in axis_rows
        if any(abs(value - level) <= 0.35 for level in unique_levels)
    ]
    if not fixed and slab_candidates:
        fixed = [slab_candidates[0]]
        warnings.append("fixed_layer_fallback_used")
    mobile = [idx for idx in all_indices if idx not in set(fixed)]
    assumptions.extend(
        [
            "bottom_slab_layer_selected_by_lowest_surface_axis_coordinate",
            (
                "input_atom_indices_are_zero_based_and_converted_to_one_based"
                if atom_indices_index_base == 0
                else "input_atom_indices_are_one_based"
            ),
        ]
    )
    confidence = "medium" if fixed and valid_adsorbate else "low"
    return {
        "recommendation": {
            "strategy": "fix_bottom_slab_layers",
            "surface_axis": surface_axis,
            "fixed_layer_count": fixed_layer_count,
            "fixed_atom_indices": fixed,
            "mobile_atom_indices": mobile,
            "adsorbate_indices": valid_adsorbate,
            "input_atom_indices_index_base": atom_indices_index_base,
            "slab_indices_considered": slab_candidates,
            "selective_flags_preview": {
                str(idx): ("F F F" if idx in set(fixed) else "T T T") for idx in all_indices
            },
            "requires_user_review": True,
            "confidence": confidence,
            "reason": "For slab/adsorbate relaxations, keep the bottom slab layer fixed and relax adsorbate plus exposed slab atoms.",
        },
        "warnings": warnings,
        "assumptions": assumptions,
    }


def vasp_recommend_incar_settings(family: str, method_profile: str, system_type: str) -> JsonDict:
    profile = "relax" if "relax" in method_profile.lower() else normalize_profile(family)
    defaults = dict(INCAR_PROFILE_DEFAULTS.get(profile, INCAR_PROFILE_DEFAULTS["relax"]))
    if family in {"slab", "adsorption"} or system_type.startswith("slab"):
        defaults.setdefault("LDIPOL", ".TRUE.")
        defaults.setdefault("IDIPOL", "3")
        defaults.setdefault("ISIF", "2")
    ordered_keys = [
        "ENCUT",
        "EDIFF",
        "EDIFFG",
        "IBRION",
        "NSW",
        "ISIF",
        "ISMEAR",
        "SIGMA",
        "LDIPOL",
        "IDIPOL",
    ]
    return {
        key: {
            "recommended": defaults[key],
            "source": "method_profile_defaults",
            "requires_review": True,
        }
        for key in ordered_keys
        if key in defaults
    }


def vasp_recommend_kpoints_settings(family: str, system_type: str) -> JsonDict:
    matrix = VASP_TASK_FAMILY_MATRIX.get(family, {})
    mesh = list(matrix.get("default_kpoints") or [1, 1, 1])
    strategy = str(matrix.get("kpoints_strategy") or "gamma")
    if family in {"slab", "adsorption"} or system_type.startswith("slab"):
        strategy = "slab-2d"
        if len(mesh) >= 3:
            mesh[2] = 1
    return {
        "strategy": strategy,
        "mesh": mesh,
        "reason": "Use one k-point along the slab/vacuum direction for 2D slab models.",
        "requires_review": True,
    }


def vasp_recommendation_evidence_refs(family: str, system_type: str) -> list[JsonDict]:
    refs: list[JsonDict] = [
        {
            "id": "vasp-wiki-poscar-selective-dynamics",
            "source_type": "official_documentation",
            "title": "VASP Wiki POSCAR",
            "url": "https://www.vasp.at/wiki/index.php/POSCAR",
            "supports": ["selective_dynamics_flags", "coordinate_interpretation"],
        },
        {
            "id": "vasp-wiki-structure-optimization",
            "source_type": "official_documentation",
            "title": "VASP Wiki structure optimization / INCAR relaxation tags",
            "url": "https://www.vasp.at/wiki/index.php/Structure_optimization",
            "supports": ["NSW", "IBRION", "EDIFFG", "ISIF"],
        },
        {
            "id": "vasp-wiki-kpoints",
            "source_type": "official_documentation",
            "title": "VASP Wiki KPOINTS",
            "url": "https://www.vasp.at/wiki/index.php/KPOINTS",
            "supports": ["kpoint_mesh_strategy"],
        },
        {
            "id": "chem-compute-internal-vasp-task-family-matrix",
            "source_type": "internal_method_profile",
            "title": "Chem Compute VASP task-family matrix and INCAR defaults",
            "url": "repo://tools/mcp/servers/vasp.py",
            "supports": [family, system_type],
        },
    ]
    if system_type.startswith("slab"):
        refs.append(
            {
                "id": "vasp-wiki-low-dimensional-systems",
                "source_type": "official_documentation",
                "title": "VASP Wiki low-dimensional systems and slab/vacuum modeling",
                "url": "https://www.vasp.at/wiki/index.php/Category:Low-dimensional_systems",
                "supports": ["slab_vacuum_axis", "two_dimensional_kpoints"],
            }
        )
    return refs


def _run_vaspkit_input_tasks(
    tasks: dict[str, tuple[list[str], list[str]]], inputs: dict[str, bytes]
) -> tuple[dict[str, bytes], JsonDict]:
    """Run only the selected input tasks in scratch and take their exact output bytes."""
    generated: dict[str, bytes] = {}
    executions: JsonDict = {}
    with TemporaryDirectory(prefix="chem-vaspkit-inputs-") as temporary:
        root = Path(temporary).resolve()
        for name, (cli, menu) in tasks.items():
            scratch = root / name
            scratch.mkdir()
            (scratch / "POSCAR").write_bytes(inputs["POSCAR"])
            if name != "POTCAR":
                potcar = generated.get("POTCAR", inputs.get("POTCAR"))
                if potcar is not None:
                    (scratch / "POTCAR").write_bytes(potcar)
            path = scratch / name
            execution = run_local_vaspkit(
                args=cli,
                workdir=str(scratch),
                stdin_text="\n".join(menu) + "\n" if menu else None,
                timeout_seconds=60,
                expected_outputs=[name],
            )
            execution["stdin_lines"] = menu
            executions[name] = execution
            if (
                execution["status"] != "completed"
                or not path.is_file()
                or path.is_symlink()
                or not path.stat().st_size
            ):
                break
            raw = path.read_bytes()
            generated[name] = raw
            execution["output_sha256"] = hashlib.sha256(raw).hexdigest()
    return generated, executions


def _vaspkit_grid_mesh(raw: bytes, scheme: str) -> list[int]:
    try:
        _, count, centering, divisions, shift, *_ = raw.decode("utf-8").splitlines()
        mesh = [int(value) for value in divisions.split()]
        offsets = [float(value) for value in shift.split()]
    except ValueError:
        return []
    if (
        count.strip() != "0"
        or not centering.strip().lower().startswith(scheme[0].lower())
        or offsets != [0.0, 0.0, 0.0]
    ):
        return []
    return mesh if len(mesh) == 3 and all(n > 0 for n in mesh) else []


def verify_kpoints_expectation(content: str, expected: JsonDict, *, provider: str) -> JsonDict:
    """Compare generated mesh, centering and shift, independently of process exit status."""
    from pymatgen.io.vasp.inputs import Kpoints

    mesh = expected.get("mesh") if isinstance(expected, dict) else None
    shift = expected.get("shift", [0, 0, 0]) if isinstance(expected, dict) else None
    center = str(expected.get("centering", "Gamma")).lower() if isinstance(expected, dict) else ""
    centers = {
        "gamma": "Gamma",
        "g": "Gamma",
        "monkhorst-pack": "Monkhorst",
        "monkhorst": "Monkhorst",
        "mp": "Monkhorst",
    }
    if (
        not isinstance(mesh, list)
        or len(mesh) != 3
        or any(type(value) is not int or value <= 0 for value in mesh)
        or center not in centers
        or not isinstance(shift, list)
        or len(shift) != 3
        or any(type(value) not in {int, float} or not math.isfinite(value) for value in shift)
    ):
        raise ValueError("expected_kpoints_invalid")
    actual = None
    try:
        parsed = Kpoints.from_str(content)
        actual = {
            "mesh": list(parsed.kpts[0]),
            "centering": parsed.style.name,
            "shift": list(parsed.kpts_shift),
        }
        matches = parsed.num_kpts == 0 and actual == {
            "mesh": mesh,
            "centering": centers[center],
            "shift": shift,
        }
    except (ValueError, IndexError, TypeError):
        matches = False
    return {
        "status": "ok" if matches else "failed",
        "provider": provider,
        "expected": {"mesh": mesh, "centering": centers[center], "shift": shift},
        "actual": actual,
        "blockers": [] if matches else ["kpoints_expectation_mismatch"],
    }


def _annotate_vaspkit_incar(
    raw: bytes,
    *,
    task_family: str,
    parameter_reasons: JsonDict | None,
    vasp_version: str | None,
) -> str | None:
    """Add comments to simple native assignments while retaining their spelling."""
    try:
        original_lines = raw.decode("utf-8").splitlines()
    except UnicodeDecodeError:
        return None
    settings = {}
    assignment_lines = {}
    assignment = re.compile(
        r"""\s*([A-Za-z][A-Za-z0-9_]*)\s*=\s*([^;#!"'\\=()]+?)"""
        r"(?:[ \t]+\([^;=()\n]*\))?\s*"
    )
    for index, line in enumerate(original_lines):
        setting = re.split(r"[#!]", line, maxsplit=1)[0]
        if not setting.strip() or re.fullmatch(r"[A-Za-z][A-Za-z0-9 _/-]*", setting.strip()):
            continue
        match = assignment.fullmatch(setting)
        if match is None or not match[2].strip():
            return None
        tag = match[1].upper()
        if tag in settings:
            return None
        settings[tag] = match[2].strip()
        assignment_lines[tag] = index
    if not settings:
        return None

    rendered = render_annotated_incar(
        settings,
        task_family=task_family,
        parameter_reasons=parameter_reasons,
        source="vaspkit",
        vasp_version=vasp_version,
    )
    kept_assignments: set[str] = set()
    lines = []
    for line in rendered.splitlines():
        setting, marker, annotation = line.partition("#")
        if not setting.strip():
            lines.append(line)
            continue
        tag = setting.partition("=")[0].strip()
        if not marker or tag not in assignment_lines:
            return None
        kept_assignments.add(tag)
        original = original_lines[assignment_lines[tag]].rstrip()
        separator = " | " if "#" in original or "!" in original else "  # "
        lines.append(original + separator + annotation.strip())
    if kept_assignments != settings.keys():
        return None
    return "\n".join(lines) + "\n"


def vasp_input_bundle_compile(arguments: JsonDict) -> JsonDict:
    # Keep the lexical path until link checks; resolve() would hide aliases.
    workdir_path = Path(str(arguments["workdir"])).absolute()
    workdir = workdir_path.resolve()
    family = normalize_task_family(str(arguments["task_family"]))
    if family not in VASP_TASK_FAMILY_MATRIX:
        raise ValueError(f"unsupported VASP task family: {family}")
    profile = normalize_profile(family)
    matrix = VASP_TASK_FAMILY_MATRIX[family]
    defaults = dict(INCAR_PROFILE_DEFAULTS.get(profile, {}))
    overrides = {
        str(key).upper(): str(value)
        for key, value in (arguments.get("incar_overrides") or {}).items()
    }
    defaults.update(overrides)
    parameter_reasons = arguments.get("parameter_reasons")
    vasp_version = optional_string(arguments.get("vasp_version"))
    kpoints_strategy = optional_string(arguments.get("kpoints_strategy")) or str(
        matrix["kpoints_strategy"]
    )
    strategy_id = kpoints_strategy.strip().lower().replace("_", "-")
    gamma_strategies = {"gamma", "gamma-only"}
    mp_strategies = {"monkhorst", "monkhorst-pack", "mp"}
    kspacing = arguments.get("vaspkit_kspacing")
    incar_template = optional_string(arguments.get("vaspkit_incar_template"))
    use_teacher_template = not incar_template
    incar_template_metadata = (
        {"incar_template_version": TEACHER_INCAR_TEMPLATE_VERSION}
        if use_teacher_template else {}
    )
    prefer_vaspkit = arguments.get("prefer_vaspkit") is True
    vaspkit_found = False
    if prefer_vaspkit or kspacing is not None or incar_template:
        try:
            vaspkit_found = shutil.which(local_command_path("vaspkit")) is not None
        except ValueError:
            return {"status": "BLOCK", "blockers": ["configured_vaspkit_not_found"]}
    if (
        kspacing is None
        and prefer_vaspkit
        and vaspkit_found
        and strategy_id in gamma_strategies
        and "kpoints" not in arguments
    ):
        # Preserve the default Gamma-only mesh. VASPKIT documents 0 as one point.
        kspacing = 0
    native_tasks: dict[str, tuple[list[str], list[str]]] = {}
    if kspacing is not None:
        if (
            isinstance(kspacing, bool)
            or not isinstance(kspacing, (float, int))
            or not math.isfinite(kspacing)
            or kspacing < 0
            or strategy_id not in gamma_strategies | mp_strategies
            or (strategy_id == "gamma-only" and kspacing != 0)
            or "kpoints" in arguments
        ):
            return {"status": "BLOCK", "blockers": ["vaspkit_kspacing_or_strategy_invalid"]}
        scheme = "Gamma" if strategy_id in gamma_strategies else "Monkhorst-Pack"
        native_tasks["KPOINTS"] = ([], ["102", "2" if scheme == "Gamma" else "1", str(kspacing)])
        kpoints_plan = {
            "status": "planned",
            "provider": "vaspkit",
            "strategy": strategy_id,
            "mode": scheme,
            "kspacing": kspacing,
            "kspacing_unit": "2pi/angstrom",
            "mesh": None,
            "content": None,
        }
    else:
        kpoints_plan = vasp_kpoints_plan(
            {
                "strategy": kpoints_strategy,
                "mesh": arguments.get("kpoints", matrix.get("default_kpoints") or [1, 1, 1]),
                "line_path": arguments.get("line_path", DEFAULT_BAND_LINE_PATH),
                "points_per_segment": arguments.get("points_per_segment", 20),
            }
        )
        if kpoints_plan["status"] != "ok":
            return {
                "status": "BLOCK",
                "workdir": str(workdir),
                "task_family": family,
                "blockers": list(kpoints_plan.get("blockers") or ["invalid_kpoints"]),
                "kpoints_plan": kpoints_plan,
                "files": {},
                "files_written": False,
                "can_promote_to_success": False,
            }
        kpoints_plan["provider"] = "builtin"
        if arguments.get("expected_kpoints") is not None:
            verification = verify_kpoints_expectation(
                kpoints_plan["content"], arguments["expected_kpoints"], provider="builtin"
            )
            kpoints_plan["verification"] = verification
            if verification["status"] != "ok":
                return {
                    "status": "BLOCK",
                    "blockers": verification["blockers"],
                    "kpoints_plan": kpoints_plan,
                    "files_written": False,
                }
    if incar_template:
        if not re.fullmatch(r"[A-Z]{2,24}", incar_template) or arguments.get("incar_overrides"):
            return {"status": "BLOCK", "blockers": ["vaspkit_incar_template_or_overrides_invalid"]}
        native_tasks["INCAR"] = (["-task", "101", "-inp", incar_template], [])
    if native_tasks and not vaspkit_found:
        return {"status": "BLOCK", "blockers": ["local_vaspkit_not_found"]}
    poscar_path = Path(str(arguments.get("poscar_path") or workdir / "POSCAR")).resolve()
    potcar_path = Path(str(arguments.get("potcar_path") or workdir / "POTCAR")).resolve()
    potcar_root_value = optional_string(arguments.get("potcar_root"))
    potential_family = optional_string(arguments.get("potential_family"))
    defer_potcar = arguments.get("defer_potcar") is True
    if potcar_root_value and (defer_potcar or arguments.get("potcar_path")):
        return {
            "status": "BLOCK",
            "blockers": ["potcar_source_conflict"],
            "files_written": False,
        }
    native_potcar = False
    if (
        prefer_vaspkit
        and not defer_potcar
        and not potcar_root_value
        and not arguments.get("potcar_path")
        and not potcar_path.exists()
    ):
        library = local_vaspkit_pbe_library()
        family_name = normalize_potential_family(potential_family)
        if library["available"] and (
            family_name == "PBE" or (family_name is None and library["selected"])
        ):
            potential_family = potential_family or "PBE"
            if not vaspkit_found:
                return {"status": "BLOCK", "blockers": ["local_vaspkit_not_found"]}
            native_potcar = True
    inline_poscar = arguments.get("poscar_content")
    runbook_text = (
        "\n".join(
            [
                f"method_profile: {profile}",
                f"task_family: {family}",
                "acceptance_tool: vasp_acceptance_by_family",
                "postprocess_route_tool: vasp_postprocess_route",
            ]
        )
        + "\n"
    )
    files = {
        "INCAR": (
            None
            if incar_template
            else render_annotated_incar(
                defaults,
                task_family=family,
                parameter_reasons=parameter_reasons,
                source="template",
                parameter_sources={key: "explicit" for key in overrides},
                vasp_version=vasp_version,
                use_teacher_template=use_teacher_template,
            )
        ),
        "KPOINTS": kpoints_plan["content"],
        "runbook.md": runbook_text,
    }
    incar_annotations = "planned" if incar_template else "rendered"
    copied_files = []
    planned = {}
    for name, content in files.items():
        if content is None:
            continue
        normalized = content.replace("\r\n", "\n").replace("\r", "\n")
        if not normalized.endswith("\n"):
            normalized += "\n"
        planned[name] = normalized.encode("utf-8")
    if inline_poscar is not None:
        if not isinstance(inline_poscar, str) or len(inline_poscar.encode("utf-8")) > 8_000_000:
            return {
                "status": "BLOCK",
                "workdir": str(workdir),
                "task_family": family,
                "blockers": ["inline_poscar_content_invalid"],
                "files": {},
                "files_written": False,
                "can_promote_to_success": False,
            }
        if arguments.get("poscar_path"):
            return {
                "status": "BLOCK",
                "workdir": str(workdir),
                "task_family": family,
                "blockers": ["inline_poscar_source_conflict"],
                "files": {},
                "files_written": False,
                "can_promote_to_success": False,
            }
        if not (
            defer_potcar
            or potcar_root_value
            or native_potcar
            or native_tasks
            or arguments.get("write")
        ):
            return {
                "status": "BLOCK",
                "workdir": str(workdir),
                "task_family": family,
                "blockers": ["inline_poscar_preview_requires_deferred_potcar"],
                "files": {},
                "files_written": False,
                "can_promote_to_success": False,
            }
        poscar_text = inline_poscar.replace("\r\n", "\n").replace("\r", "\n")
        if not poscar_text.endswith("\n"):
            poscar_text += "\n"
        summary = parse_poscar_summary_text(poscar_text)
        if (
            summary is None
            or not summary.get("symbols")
            or not summary.get("counts")
            or any(type(count) is not int or count < 1 for count in summary["counts"])
            or summary["atom_count"] < 1
        ):
            return {
                "status": "BLOCK",
                "workdir": str(workdir),
                "task_family": family,
                "blockers": ["inline_poscar_unparseable"],
                "files": {},
                "files_written": False,
                "can_promote_to_success": False,
            }
        planned["POSCAR"] = poscar_text.encode("utf-8")
    for field, name in (("poscar_path", "POSCAR"), ("potcar_path", "POTCAR")):
        if name == "POSCAR" and inline_poscar is not None:
            continue
        if name == "POTCAR" and (defer_potcar or potcar_root_value or native_potcar):
            continue
        source_path = Path(str(arguments.get(field) or workdir / name)).absolute()
        try:
            assert_no_reparse_path(Path(source_path.anchor), source_path)
        except AuthorizationTicketRootPolicyError as exc:
            return {
                "status": "BLOCK",
                "workdir": str(workdir),
                "task_family": family,
                "blockers": [exc.code],
                "files": {},
                "files_written": False,
                "can_promote_to_success": False,
            }
        if arguments.get(field) and not source_path.exists():
            raise FileNotFoundError(f"VASP input source missing: {source_path}")
        if source_path.exists():
            if not source_path.is_file():
                return {
                    "status": "BLOCK",
                    "workdir": str(workdir),
                    "task_family": family,
                    "blockers": [f"{name.lower()}_source_not_regular_file"],
                    "files": {},
                    "files_written": False,
                    "can_promote_to_success": False,
                }
            planned[name] = source_path.read_bytes()
            copied_files.append(name)
    potcar_assembly = None
    if potcar_root_value:
        structure = parse_poscar_summary_text(planned.get("POSCAR", b"").decode("utf-8", "replace"))
        combined, potcar_assembly = _assemble_local_potcar(
            symbols=(structure or {}).get("symbols") or [],
            potcar_root=Path(potcar_root_value).expanduser().resolve(),
            potential_family=potential_family,
            potential_mapping=arguments.get("potential_mapping"),
        )
        if combined is None:
            return {
                "status": "BLOCK",
                "blockers": potcar_assembly["blockers"],
                "potcar_assembly": potcar_assembly,
                "files_written": False,
            }
        planned["POTCAR"] = combined
    write = bool(arguments.get("write"))
    selective_policy_summary = None
    if arguments.get("selective_dynamics_policy") is not None:
        try:
            constrained_poscar, selective_policy_summary = apply_selective_dynamics_policy_to_poscar(
                planned.get("POSCAR"),
                arguments["selective_dynamics_policy"],
                execute_vaspkit=write,
                working_directory=(
                    str(poscar_path.parent)
                    if write
                    and poscar_path.name == "POSCAR"
                    and poscar_path.is_file()
                    and poscar_path.read_bytes() == planned.get("POSCAR")
                    else None
                ),
            )
        except (OSError, TypeError, ValueError) as exc:
            return {
                "status": "BLOCK",
                "blockers": [str(exc) or "selective_dynamics_policy_invalid"],
                "files_written": False,
                **(
                    {"vaspkit_executions": {"POSCAR_constraint_402": exc.execution}}
                    if isinstance(exc, VaspkitConstraintExecutionError)
                    else {}
                ),
            }
        planned["POSCAR"] = constrained_poscar
    vaspkit_executions: JsonDict = {}
    if native_tasks or native_potcar:
        structure = parse_poscar_summary_text(planned.get("POSCAR", b"").decode("utf-8", "replace"))
        if not structure:
            return {"status": "BLOCK", "blockers": ["vaspkit_poscar_required"]}
        if native_potcar:
            symbols = structure["symbols"]
            declared = arguments.get("potential_mapping")
            mapping = (
                normalize_potential_mapping(declared)
                if declared is not None
                else {symbol: symbol for symbol in symbols}
            )
            if (
                not mapping
                or set(mapping) != set(symbols)
                or any(
                    not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", name) for name in mapping.values()
                )
            ):
                return {"status": "BLOCK", "blockers": ["vaspkit_potential_mapping_invalid"]}
            native_tasks = {
                "POTCAR": ([], ["104", *(mapping[symbol] for symbol in symbols)]),
                **native_tasks,
            }
        if write:
            generated, vaspkit_executions = _run_vaspkit_input_tasks(native_tasks, planned)
            if generated.keys() != native_tasks.keys():
                return {
                    "status": "BLOCK",
                    "blockers": ["vaspkit_input_generation_failed"],
                    "vaspkit_executions": vaspkit_executions,
                    "files_written": False,
                }
            if native_potcar:
                metadata = parse_potcar_metadata_bytes(generated["POTCAR"])
                expected = [{"element": symbol, "potential": mapping[symbol]} for symbol in symbols]
                if (
                    metadata["symbols"] != symbols
                    or metadata["dataset_end_count"] != len(symbols)
                    or normalize_potential_family(metadata["potential_family"]) != "PBE"
                    or metadata["potential_mapping"] != expected
                ):
                    return {
                        "status": "BLOCK",
                        "blockers": ["vaspkit_potcar_verification_failed"],
                        "vaspkit_executions": vaspkit_executions,
                        "files_written": False,
                    }
            if "KPOINTS" in generated:
                mesh = _vaspkit_grid_mesh(generated["KPOINTS"], kpoints_plan["mode"])
                if not mesh or (kspacing == 0 and mesh != [1, 1, 1]):
                    return {
                        "status": "BLOCK",
                        "blockers": ["vaspkit_kpoints_verification_failed"],
                        "vaspkit_executions": vaspkit_executions,
                        "files_written": False,
                    }
                files["KPOINTS"] = generated["KPOINTS"].decode("utf-8")
                kpoints_plan.update(status="ok", mesh=mesh, content=files["KPOINTS"])
                if arguments.get("expected_kpoints") is not None:
                    verification = verify_kpoints_expectation(
                        files["KPOINTS"], arguments["expected_kpoints"], provider="vaspkit"
                    )
                    kpoints_plan["verification"] = verification
                    if verification["status"] != "ok":
                        return {
                            "status": "BLOCK",
                            "blockers": verification["blockers"],
                            "kpoints_plan": kpoints_plan,
                            "files_written": False,
                        }
            if "INCAR" in generated:
                annotated = _annotate_vaspkit_incar(
                    generated["INCAR"],
                    task_family=family,
                    parameter_reasons=parameter_reasons,
                    vasp_version=vasp_version,
                )
                if annotated is not None:
                    generated["INCAR"] = annotated.encode("utf-8")
                    incar_annotations = "rendered"
                else:
                    incar_annotations = "native_syntax_preserved"
                files["INCAR"] = generated["INCAR"].decode("utf-8", "replace")
            planned.update(generated)
    incar_annotation_warnings = []
    if vasp_version and vasp_version != DEFAULT_VASP_VERSION:
        incar_annotation_warnings.append(
            f"目标 VASP {vasp_version}; 注释目录参考 {DEFAULT_VASP_VERSION}, 版本兼容性未核验。"
        )
    missing_incar_parameter_reasons: list[str] = []
    if incar_annotations == "native_syntax_preserved":
        incar_annotation_warnings.append(
            "原 VASPKIT INCAR 使用无法安全追加说明的语法。已保留原字节。"
        )
    elif files["INCAR"] is not None:
        missing_incar_parameter_reasons = list(
            missing_task_parameter_reasons(incar_values(files["INCAR"]), parameter_reasons)
        )
    if missing_incar_parameter_reasons:
        incar_annotation_warnings.append(
            "有活跃 INCAR 设置缺少本任务的选值依据。可通过 parameter_reasons 补充。"
        )
    if write:
        try:
            assert_no_reparse_path(Path(workdir_path.anchor), workdir_path)
            # Report an existing destination conflict before semantic write gates. This
            # keeps retries fail-closed and preserves the path-boundary contract even
            # when the planned INCAR still needs parameter reasons.
            if workdir.exists() and workdir.is_dir():
                for name, raw in planned.items():
                    _vasp_compiled_input_exists(workdir / name, raw)
        except FileExistsError:
            return {
                "status": "BLOCK",
                "blockers": ["local_output_exists"],
                "message": "输入文件内容冲突, 已有文件已保留。请使用新目录或原请求重试。",
            }
        except AuthorizationTicketRootPolicyError as exc:
            return {"status": "BLOCK", "blockers": [exc.code]}
    if (
        write
        and arguments.get("require_task_reasons") is True
        and (missing_incar_parameter_reasons or incar_annotations == "native_syntax_preserved")
    ):
        return {
            "status": "BLOCK",
            "blockers": [
                "incar_annotation_syntax_unsupported"
                if incar_annotations == "native_syntax_preserved"
                else "missing_incar_parameter_reasons",
            ],
            "workdir": str(workdir),
            "task_family": family,
            "files": {
                "INCAR": {
                    "path": str(workdir / "INCAR"),
                    "content": files["INCAR"],
                    "written": False,
                }
            },
            "files_written": False,
            "incar_annotations": incar_annotations,
            **incar_template_metadata,
            "incar_annotation_warnings": incar_annotation_warnings,
            "missing_incar_parameter_reasons": missing_incar_parameter_reasons,
        }
    publication = None
    if write:
        try:
            assert_no_reparse_path(Path(workdir_path.anchor), workdir_path)
            publication = _publish_vasp_compiled_inputs(workdir, planned)
        except FileExistsError:
            return {
                "status": "BLOCK",
                "blockers": ["local_output_exists"],
                "message": "输入文件内容冲突, 已有文件已保留。请使用新目录或原请求重试。",
            }
        except AuthorizationTicketRootPolicyError as exc:
            return {"status": "BLOCK", "blockers": [exc.code]}
    input_summary = (
        vasp_validate_input_set({"workdir": str(workdir)})
        if workdir.exists() and not defer_potcar
        else None
    )
    # Once written, the destination bytes are the input authority for this check.
    checked_poscar = workdir / "POSCAR" if write else poscar_path
    checked_potcar = workdir / "POTCAR" if write else potcar_path
    potcar_summary = (
        vasp_potcar_verify_order(
            {
                "poscar_path": str(checked_poscar),
                "potcar_path": str(checked_potcar),
                "potential_family": potential_family,
                "potential_mapping": arguments.get("potential_mapping"),
                "require_complete": native_potcar or potcar_assembly is not None,
            }
        )
        if checked_poscar.exists()
        and checked_potcar.exists()
        and not defer_potcar
        and (write or ("POSCAR" in copied_files and "POTCAR" in copied_files))
        else None
    )
    planned_input_bytes = {name: raw for name, raw in planned.items() if name != "runbook.md"}
    submit_handoff = None
    if not defer_potcar and (write or (not native_tasks and potcar_assembly is None)):
        submit_handoff = build_vasp_input_bundle_submit_handoff(
            workdir=workdir,
            family=family,
            input_summary=input_summary,
            potcar_summary=potcar_summary,
            planned_input_bytes=planned_input_bytes,
            poscar_path=checked_poscar,
            potcar_path=checked_potcar,
            potential_family=potential_family,
            potential_mapping=arguments.get("potential_mapping"),
        )
    return {
        "status": ("partial" if write else "preview")
        if defer_potcar
        else ("compiled" if write else "preview"),
        "workdir": str(workdir),
        "task_family": family,
        "profile": profile,
        "required_inputs": matrix["required_inputs"],
        "expected_outputs": matrix["expected_outputs"],
        "files": {
            name: {
                "path": str(workdir / name),
                "would_write": not write,
                "written": write and name in publication["written_files"],
                **({"reused": name in publication["reused_files"]} if write else {}),
                "content": content,
            }
            for name, content in files.items()
        },
        "copied_files": copied_files,
        "source_files": {
            "POSCAR": None if inline_poscar is not None else str(poscar_path),
            "POTCAR": None
            if defer_potcar or potcar_root_value or native_potcar
            else str(potcar_path),
        },
        "deferred_inputs": ["POTCAR"] if defer_potcar else [],
        "local_potcar_read": False if defer_potcar else None,
        "kpoints_plan": kpoints_plan,
        **(
            {"selective_dynamics_policy": selective_policy_summary}
            if selective_policy_summary is not None
            else {}
        ),
        "incar_annotations": incar_annotations,
        **incar_template_metadata,
        "incar_annotation_warnings": incar_annotation_warnings,
        "target_vasp_version": vasp_version,
        "annotation_catalog_version": DEFAULT_VASP_VERSION,
        "annotation_catalog_source": TAG_CATALOG_SOURCE,
        "missing_incar_parameter_reasons": missing_incar_parameter_reasons,
        "input_providers": {
            "POSCAR": "provided" if "POSCAR" in planned else "missing",
            "INCAR": "vaspkit" if incar_template else "builtin",
            "KPOINTS": kpoints_plan["provider"],
            "POTCAR": (
                "deferred"
                if defer_potcar
                else "vaspkit"
                if native_potcar
                else "builtin"
                if potcar_assembly
                else "provided"
                if "POTCAR" in planned
                else "missing"
            ),
        },
        "vaspkit_tasks": {
            name: {"args": cli, "stdin_lines": menu} for name, (cli, menu) in native_tasks.items()
        },
        "vaspkit_executions": vaspkit_executions,
        "potcar_order": potcar_summary,
        **({"potcar_assembly": potcar_assembly} if potcar_assembly is not None else {}),
        "input_summary": input_summary,
        "submit_handoff": submit_handoff,
        **({"publication": publication} if write else {}),
    }


def apply_selective_dynamics_policy_to_poscar(
    raw_poscar: bytes | None,
    raw_policy: object,
    *,
    execute_vaspkit: bool = False,
    working_directory: str | Path | None = None,
) -> tuple[bytes, JsonDict]:
    if not raw_poscar:
        raise ValueError("selective_dynamics_policy_poscar_required")
    structure_module = importlib.import_module("servers.structure")
    uses_input_directory = working_directory is not None
    if uses_input_directory:
        requested_directory = Path(working_directory).expanduser()
        if (
            not requested_directory.is_absolute()
            or not requested_directory.is_dir()
            or requested_directory.is_symlink()
        ):
            raise ValueError("selective_dynamics_policy_workdir_invalid")
        directory_context = nullcontext(requested_directory.resolve())
    else:
        directory_context = TemporaryDirectory(prefix="chem-vasp-selective-policy-")
    with directory_context as temporary:
        scratch = Path(temporary).resolve()
        source = scratch / "POSCAR"
        if uses_input_directory:
            if source.is_symlink() or not source.is_file():
                raise ValueError("selective_dynamics_policy_poscar_required_in_workdir")
            if source.read_bytes() != raw_poscar:
                raise ValueError("selective_dynamics_policy_poscar_changed_before_vaspkit")
            output_paths = [scratch / LOCAL_VASPKIT_FIXED_STRUCTURE, scratch / "SELECTED_ATOMS_LIST"]
            if any(path.exists() or path.is_symlink() for path in output_paths):
                raise ValueError("vaspkit_constraint_output_exists")
        else:
            source.write_bytes(raw_poscar)
        try:
            structure = structure_module.parse_poscar(source)
        except (OSError, ValueError) as exc:
            raise ValueError("selective_dynamics_policy_poscar_invalid") from exc
        resolved = structure_module.resolve_selective_dynamics_policy(structure, raw_policy)
        if resolved["status"] == "PASS" and structure["selective_dynamics"]:
            expected_flags = [
                [old and new for old, new in zip(old_row, new_row, strict=True)]
                for old_row, new_row in zip(
                    structure["selective_flags"], resolved["expected_flags"], strict=True
                )
            ]
            resolved = {
                **resolved,
                "expected_flags": expected_flags,
                "expected_fixed_indices": [
                    index for index, row in enumerate(expected_flags) if not any(row)
                ],
            }
        menu = vaspkit_constraint_menu(resolved, version="1.5.0")
        summary = {**resolved["summary"], "vaspkit_runs": []}
        if not execute_vaspkit:
            return raw_poscar, {
                **summary,
                "generation_source": "preview_requires_vaspkit_402" if menu else "preview",
                "planned_menu": menu,
            }
        if not menu:
            if structure["selective_dynamics"] and structure["selective_flags"] != resolved["expected_flags"]:
                raise ValueError("vaspkit_constraint_cannot_clear_all_flags")
            return raw_poscar, {**summary, "generation_source": "all_atoms_mobile"}
        execution = run_local_vaspkit(
            args=[],
            workdir=str(scratch),
            stdin_text="\n".join(menu) + "\n",
            timeout_seconds=60,
            expected_outputs=[LOCAL_VASPKIT_FIXED_STRUCTURE],
        )
        output = scratch / LOCAL_VASPKIT_FIXED_STRUCTURE
        try:
            if execution.get("status") != "completed":
                blockers = execution.get("blockers") or ["vaspkit_constraint_task_failed"]
                raise VaspkitConstraintExecutionError(",".join(blockers), execution)
            if output.is_symlink():
                raise ValueError("unsafe output")
            updated = structure_module.parse_poscar(output)
            generated = output.read_bytes()
            if blocker := vaspkit_constraint_readback(
                structure, updated, resolved["expected_flags"]
            ):
                raise VaspkitConstraintExecutionError(blocker, execution)
        except (OSError, ValueError) as exc:
            if uses_input_directory:
                _cleanup_vaspkit_constraint_outputs(scratch)
            if isinstance(exc, VaspkitConstraintExecutionError):
                raise
            raise VaspkitConstraintExecutionError(
                "vaspkit_constraint_output_invalid", execution
            ) from exc
        result = generated, {
            **summary,
            "generation_source": "vaspkit_402_verified",
            "vaspkit_runs": [{
                "task_code": "402",
                "menu_mode": menu[3],
                "vaspkit_version": execution.get("version"),
                "execution_location": execution.get("execution_location", "local_process"),
                "interactive_transport": execution.get("interactive_transport"),
                "status": "verified",
                "poscar_sha256": hashlib.sha256(generated).hexdigest(),
            }],
        }
        if uses_input_directory:
            try:
                _cleanup_vaspkit_constraint_outputs(scratch)
            except OSError as exc:
                raise VaspkitConstraintExecutionError(
                    "vaspkit_constraint_output_cleanup_failed", execution
                ) from exc
        return result


def _cleanup_vaspkit_constraint_outputs(directory: Path) -> None:
    for name in (LOCAL_VASPKIT_FIXED_STRUCTURE, "SELECTED_ATOMS_LIST"):
        path = directory / name
        if path.is_symlink() or path.is_file():
            path.unlink()
        elif path.exists():
            raise OSError("VASPKIT constraint output is not a regular file")


def vaspkit_constraint_menu(resolved: JsonDict, *, version: str) -> list[str]:
    if resolved["status"] != "PASS":
        raise ValueError(",".join(resolved["blockers"]))
    fixed = resolved["expected_fixed_indices"]
    if not fixed:
        return []
    if version == "1.5.0":
        summary = resolved["summary"]
        groups = [group for group in summary["groups"] if group["fixed_atom_count"]]
        if len(groups) == 1 and groups[0]["constraint"] == "bottom_layers" and (
            groups[0]["atom_count"] == summary["atom_count"]
        ):
            threshold = summary["layer_tolerance_angstrom"] / summary["c_lattice_length_angstrom"]
            return [
                "04", "402", "1", "2", f"{threshold:.8g}",
                (
                    "1"
                    if groups[0]["requested_layer_count"] == 1
                    else f"1-{groups[0]['requested_layer_count']}"
                ),
                "all",
            ]
        if len(groups) == 1 and groups[0]["constraint"] == "z_range":
            group = groups[0]
            return [
                "04", "402", "1", "3", f"{group['z_min']} {group['z_max']}", "2", "all"
            ]
        # The policy has already resolved layers and heights using Angstroms.
        # Pass their exact atom indices to the native menu.
        fixed_selection = " ".join(str(index + 1) for index in fixed)
        if len(fixed) > len(resolved["expected_flags"]) / 2:
            mobile_selection = " ".join(
                str(index + 1)
                for index, row in enumerate(resolved["expected_flags"])
                if all(row)
            )
            if not mobile_selection:
                fixed_selection = "all"
            elif len(mobile_selection) + len(" inverse") < len(fixed_selection):
                fixed_selection = mobile_selection + " inverse"
        return ["04", "402", "1", "1", fixed_selection, "all"]
    if version != "1.3.0":
        raise ValueError("vaspkit_constraint_version_not_verified")
    summary = resolved["summary"]
    groups = [group for group in summary["groups"] if group["fixed_atom_count"]]
    group = groups[0]
    if len(groups) == 1 and group["constraint"] == "bottom_layers" and (
        group["atom_count"] == summary["atom_count"]
    ):
        count = group["requested_layer_count"]
        answers = ["1", str(summary["layer_tolerance_angstrom"]), str(count)]
    elif len(groups) == 1 and group["constraint"] == "z_range":
        answers = ["2", f"{group['z_min']} {group['z_max']}", "2"]
    else:
        # A native layer or height selection spans the whole structure. Use a
        # single selection of explicit indices for the union of role groups.
        answers = ["3", " ".join(str(index + 1) for index in fixed)]
    return ["4", "402", "1", *answers]


def vaspkit_constraint_readback(
    source: JsonDict, output: JsonDict, expected_flags: list[list[bool]]
) -> str | None:
    if not poscar_geometry_matches(source, output):
        return "vaspkit_constraint_geometry_changed"
    if output["selective_flags"] != expected_flags:
        return "vaspkit_constraint_mask_mismatch"
    return None


class VaspkitConstraintExecutionError(ValueError):
    def __init__(self, message: str, execution: JsonDict) -> None:
        super().__init__(message)
        self.execution = execution


def poscar_geometry_matches(reference: JsonDict, candidate: JsonDict) -> bool:
    if (
        reference["symbols"] != candidate["symbols"]
        or reference["counts"] != candidate["counts"]
        or len(reference["cartesian"]) != len(candidate["cartesian"])
    ):
        return False
    return all(
        abs(reference["lattice"][row][axis] - candidate["lattice"][row][axis]) <= 1e-7
        for row in range(3)
        for axis in range(3)
    ) and all(
        abs(reference["cartesian"][index][axis] - candidate["cartesian"][index][axis]) <= 1e-6
        for index in range(len(reference["cartesian"]))
        for axis in range(3)
    )


def _vasp_compiled_input_exists(path: Path, raw: bytes) -> bool:
    assert_no_reparse_path(Path(path.anchor), path)
    if not path.exists():
        return False
    if not path.is_file() or path.read_bytes() != raw:
        # Never include the bytes of licensed potentials in an error or receipt.
        raise FileExistsError(f"VASP input destination conflict: {path.name}")
    return True


def _publish_vasp_compiled_inputs(workdir: Path, planned: dict[str, bytes]) -> JsonDict:
    # Reject all known conflicts before publishing the first file. The exclusive
    # core primitive closes the later leaf-name race without truncating its winner.
    for name, raw in planned.items():
        _vasp_compiled_input_exists(workdir / name, raw)
    written, reused = [], []
    publication_modes: set[str] = set()
    for name, raw in planned.items():
        path = workdir / name
        if _vasp_compiled_input_exists(path, raw):
            reused.append(name)
            continue
        try:
            publish_new_bytes(path, raw)
        except FileExistsError:
            if not _vasp_compiled_input_exists(path, raw):
                raise
            reused.append(name)
        except OSError as exc:
            # The workspace may live on exFAT, whose macOS driver does not
            # implement hard links.  Keep the normal hard-link publication on
            # filesystems that support it; for this local, generated input
            # bundle only, fall back to exclusive creation so the existing
            # project remains usable.  Other I/O errors still fail closed.
            unsupported_link_errors = {
                error
                for error in (errno.ENOTSUP, getattr(errno, "EOPNOTSUPP", None), errno.EXDEV)
                if error is not None
            }
            if exc.errno not in unsupported_link_errors:
                raise
            try:
                write_new_bytes(path, raw)
            except FileExistsError:
                if not _vasp_compiled_input_exists(path, raw):
                    raise
                reused.append(name)
            else:
                written.append(name)
            publication_modes.add("exclusive_create")
        else:
            written.append(name)
            publication_modes.add("hard_link")
    # No successful handoff if a file was removed or changed during publication.
    for name, raw in planned.items():
        if not _vasp_compiled_input_exists(workdir / name, raw):
            raise FileExistsError(f"VASP input destination disappeared: {name}")
    if not publication_modes:
        publication_mode = "reused"
    elif len(publication_modes) == 1:
        publication_mode = next(iter(publication_modes))
    else:
        publication_mode = "mixed"
    return {
        "written_files": written,
        "reused_files": reused,
        "multi_file_atomic": False,
        "publication_mode": publication_mode,
    }


def vasp_materialize_input_bundle(arguments: JsonDict) -> JsonDict:
    """Delegate controlled VASP input staging to the shared MCP transfer boundary."""
    from chem_mcp_server import materialize_vasp_input_bundle

    return materialize_vasp_input_bundle(arguments)


def normalize_incar_mapping(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key).strip().upper(): str(raw).strip() for key, raw in value.items() if str(key).strip()
    }


def normalize_reason_mapping(value: object) -> dict[str, str]:
    if not isinstance(value, dict):
        return {}
    return {
        str(key).strip().upper(): str(raw).strip() for key, raw in value.items() if str(key).strip()
    }


def validate_manual_reproduction_contract(value: object) -> JsonDict:
    if value is None:
        return {"status": "BLOCK", "blockers": [], "contract": None}
    if not isinstance(value, dict):
        return {
            "status": "BLOCK",
            "blockers": ["manual_reproduction_contract_invalid_type"],
            "contract": None,
            "expected_type": "object",
            "actual_type": type(value).__name__,
        }
    required_fields = ["source_ref", "operator", "reason", "qualification_ceiling"]
    contract = {field: optional_string(value.get(field)) for field in required_fields}
    missing = [field for field, item in contract.items() if not item]
    blockers = [f"manual_reproduction_{field}_missing" for field in missing]
    if value.get("forbid_claim_evidence") is not True:
        blockers.append("manual_reproduction_claim_evidence_not_forbidden")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "contract": {
            **contract,
            "forbid_claim_evidence": bool(value.get("forbid_claim_evidence")),
            "publication_ready": False,
            "can_promote_to_claim_evidence": False,
        }
        if not blockers
        else None,
    }


def parameter_reason_source_gate(decision_refs: object, manual: object) -> JsonDict:
    refs = decision_refs if isinstance(decision_refs, dict) else {}
    required_refs = [
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_ref",
    ]
    missing_refs = [name for name in required_refs if not optional_string(refs.get(name))]
    if not missing_refs:
        return {
            "status": "PASS",
            "mode": "research_decision_package",
            "missing_refs": [],
            "manual_reproduction_contract": None,
        }
    manual_gate = validate_manual_reproduction_contract(manual)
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
            "parameter_reason_decision_refs_missing",
            *manual_gate.get("blockers", []),
        ],
        "manual_reproduction_contract": None,
    }


def critical_vasp_reason_parameters(family: str, incar: dict[str, str]) -> set[str]:
    params = set(VASP_CRITICAL_INCAR_PARAMS)
    params.update(VASP_FAMILY_REASON_PARAMS.get(family, set()))
    if truthy(incar.get("LDAU")):
        params.update({"LDAUL", "LDAUU", "LDAUJ"})
    return params


def vasp_parameter_reason_coverage(arguments: JsonDict) -> JsonDict:
    incar = normalize_incar_mapping(arguments.get("incar"))
    family = normalize_task_family(str(arguments.get("task_family") or "static"))
    reasons = normalize_reason_mapping(
        arguments.get("parameter_reasons") or arguments.get("_reasons") or {}
    )
    source_gate = parameter_reason_source_gate(
        arguments.get("decision_refs"),
        arguments.get("manual_reproduction_contract"),
    )
    critical = critical_vasp_reason_parameters(family, incar)
    missing = []
    covered = []
    for name in sorted(critical):
        if name not in incar:
            continue
        reason = reasons.get(name)
        if not reason:
            missing.append(name)
            continue
        covered.append(
            {
                "name": name,
                "value": incar[name],
                "reason": reason,
                "coverage_status": "covered",
            }
        )
    blockers = []
    if source_gate["status"] != "PASS":
        blockers.append("parameter_reason_source_missing")
    if missing:
        blockers.append("critical_parameter_reasons_missing")
    return {
        "schema_version": "chem_compute_vasp_parameter_reason_coverage.v1",
        "engine": "vasp",
        "task_family": family,
        "critical_parameter_names": sorted(critical),
        "covered_parameters": covered,
        "missing_parameters": missing,
        "decision_source_gate": source_gate,
        "gate_status": "PASS" if not blockers else "BLOCK",
        "blockers": blockers,
        "qualification_ceiling": "parameter_reason_audit_only",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def vasp_neb_input_consistency_gate(arguments: JsonDict) -> JsonDict:
    initial = parse_vasp_audit_poscar(Path(str(arguments["initial_poscar"])).resolve())
    final = parse_vasp_audit_poscar(Path(str(arguments["final_poscar"])).resolve())
    incar = normalize_incar_mapping(arguments.get("incar") or {})
    blockers = []
    warnings = []
    if not initial.get("parseable"):
        blockers.append("neb_initial_endpoint_unparseable")
    if not final.get("parseable"):
        blockers.append("neb_final_endpoint_unparseable")
    if initial.get("atom_count") != final.get("atom_count"):
        blockers.append("neb_endpoint_atom_count_mismatch")
    if initial.get("symbols") != final.get("symbols"):
        blockers.append("neb_endpoint_species_order_mismatch")
    if initial.get("counts") != final.get("counts"):
        blockers.append("neb_endpoint_species_count_mismatch")
    if (
        "IMAGES" in incar
        and arguments.get("neb_images") is not None
        and str(incar["IMAGES"]) != str(arguments.get("neb_images"))
    ):
        blockers.append("neb_images_incar_mismatch")
    if incar.get("ISIF") and str(incar["ISIF"]) != "2":
        warnings.append("neb_usually_requires_fixed_cell_isif_2")
    if "LCLIMB" not in incar:
        warnings.append("neb_missing_lclimb")
    if str(incar.get("IBRION")) == "3" and "IOPT" not in incar:
        warnings.append("neb_ibrion_3_without_vtst_iopt")
    return {
        "schema_version": "chem_compute_vasp_neb_input_consistency_gate.v1",
        "gate_status": "PASS" if not blockers else "BLOCK",
        "blockers": sorted(set(blockers)),
        "warnings": sorted(set(warnings)),
        "initial_endpoint": {
            "path": initial.get("path"),
            "parseable": initial.get("parseable"),
            "symbols": initial.get("symbols"),
            "counts": initial.get("counts"),
            "atom_count": initial.get("atom_count"),
        },
        "final_endpoint": {
            "path": final.get("path"),
            "parseable": final.get("parseable"),
            "symbols": final.get("symbols"),
            "counts": final.get("counts"),
            "atom_count": final.get("atom_count"),
        },
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def stage_vasp_neb_continuation(arguments: JsonDict) -> JsonDict:
    from chem_compute_vasp.neb_continuation_staging import (
        VaspNebContinuationStagingError,
        VaspNebContinuationStagingRequest,
        VaspNebContinuationStagingService,
    )

    request = VaspNebContinuationStagingRequest(
        source_root=Path(str(arguments["source_root"])),
        staging_root=Path(str(arguments["staging_root"])),
        task_id=str(arguments["task_id"]),
        neb_images=int(arguments["neb_images"]),
        submit_script_name=str(arguments["submit_script_name"]),
    )
    service = VaspNebContinuationStagingService()
    try:
        plan = service.plan(request)
    except (OSError, ValueError, VaspNebContinuationStagingError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [str(exc)],
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
        }

    dry_run = bool(arguments.get("dry_run", not arguments.get("write")))
    write = bool(arguments.get("write")) and not dry_run
    authorization_arguments = dict(arguments)
    authorization_arguments["workdir"] = str(plan.staged_locator)
    authorization = (
        validate_vasp_continuation_staging_authorization(
            authorization_arguments,
            action="stage_vasp_neb_continuation",
            expected_artifacts=["NEB_IMAGES.manifest.json"],
        )
        if write
        else {"status": "not_required"}
    )
    if write and authorization.get("status") != "authorized":
        return {
            "status": "BLOCK",
            "blockers": ["authorization_ticket_required"],
            "staging_locator": str(plan.staged_locator),
            "input_manifest": plan.input_manifest.model_dump(mode="json"),
            "authorization": authorization,
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
        }

    try:
        receipt = service.materialize(plan) if write else None
    except (OSError, ValueError, VaspNebContinuationStagingError) as exc:
        return {
            "status": "BLOCK",
            "blockers": [str(exc)],
            "staging_locator": str(plan.staged_locator),
            "input_manifest": plan.input_manifest.model_dump(mode="json"),
            "authorization": authorization,
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P2_local_file_write" if write else "P0_readonly",
            "publication_ready": False,
        }
    return {
        "status": "staged" if receipt is not None else "ready",
        "dry_run": dry_run,
        "write": write,
        "staging_locator": str(plan.staged_locator),
        "input_manifest": plan.input_manifest.model_dump(mode="json"),
        "image_lineage": [
            {
                "image_id": item.image_id,
                "source_relative_path": item.source_relative_path,
                "target_relative_path": item.target_relative_path,
                "sha256": item.sha256,
            }
            for item in plan.image_lineage
        ],
        "lineage_manifest_sha256": (
            receipt.lineage_manifest_sha256 if receipt is not None else None
        ),
        "already_materialized": receipt.already_materialized if receipt is not None else False,
        "authorization": authorization,
        "next_gate": "signed_submission_authority_required",
        "submission_performed": False,
        "can_submit": False,
        "side_effect_level": "P2_local_file_write" if write else "P0_readonly",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def issue_vasp_neb_continuation_submission(arguments: JsonDict) -> JsonDict:
    from chem_compute_core import DomainRef

    try:
        preparation_ref = DomainRef.model_validate(arguments["preparation_ref"])
        if preparation_ref.ref_type != "vasp_neb_continuation_submission_preparation":
            raise ValueError("preparation_ref_type_invalid")
        try:
            from tools.mcp import vasp_submission_factory
        except ImportError:
            import vasp_submission_factory  # type: ignore[no-redef]

        receipt = vasp_submission_factory.issue_vasp_neb_continuation_submission(
            submission_locator=str(arguments["submission_locator"]),
            preparation_ref=preparation_ref,
        )
    except Exception as exc:
        return {
            "status": "BLOCK",
            "blockers": [getattr(exc, "blocker", str(exc))],
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    return {
        "status": "authority_issued",
        "submission_locator": receipt.submission_locator,
        "submission_ref": receipt.submission_ref.model_dump(mode="json"),
        "resolved_submission_ref": receipt.resolved_submission_ref.model_dump(mode="json"),
        "next_gate": "canonical_submission_preflight_required",
        "submission_performed": False,
        "can_submit": False,
        "side_effect_level": "P3_project_authority_write",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def prepare_vasp_neb_continuation_submission(arguments: JsonDict) -> JsonDict:
    from chem_compute_core import DomainRef

    try:
        approval_ref = DomainRef.model_validate(arguments["approval_ref"])
        if approval_ref.ref_type != "vasp_neb_execution_input_approval":
            raise ValueError("approval_ref_type_invalid")
        try:
            from tools.mcp import vasp_submission_factory
        except ImportError:
            import vasp_submission_factory  # type: ignore[no-redef]

        receipt = vasp_submission_factory.prepare_vasp_neb_continuation_submission(
            submission_locator=str(arguments["submission_locator"]),
            approval_ref=approval_ref,
            authorization_ticket_path=str(arguments["authorization_ticket_path"]),
            ticket_root=(str(arguments["ticket_root"]) if arguments.get("ticket_root") else None),
        )
    except Exception as exc:
        return {
            "status": "BLOCK",
            "blockers": [getattr(exc, "blocker", str(exc))],
            "submission_performed": False,
            "can_submit": False,
            "side_effect_level": "P0_readonly",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    return {
        "status": "prepared",
        "preparation_ref": receipt.preparation_ref.model_dump(mode="json"),
        "submission_locator": receipt.submission_locator,
        "source_input_ref": receipt.submission_ref.model_dump(mode="json"),
        "next_gate": "canonical_submission_reference_issuance_required",
        "submission_performed": False,
        "can_submit": False,
        "side_effect_level": "P3_project_authority_write",
        "publication_ready": False,
        "can_promote_to_success": False,
    }


def build_vasp_input_bundle_submit_handoff(
    *,
    workdir: Path,
    family: str,
    input_summary: JsonDict | None,
    potcar_summary: JsonDict | None,
    planned_input_bytes: dict[str, bytes] | None = None,
    poscar_path: Path | None = None,
    potcar_path: Path | None = None,
    potential_family: str | None = None,
    potential_mapping: object = None,
) -> JsonDict:
    manifest = build_vasp_input_file_manifest(workdir, planned_bytes=planned_input_bytes)
    identity_manifest = build_vasp_input_identity_manifest(
        file_manifest=manifest,
        task_family=family,
        poscar_path=poscar_path or (workdir / "POSCAR"),
        potcar_path=potcar_path or (workdir / "POTCAR"),
        potential_family=potential_family,
        potential_mapping=potential_mapping,
    )
    basis = {
        "workdir": str(workdir),
        "family": family,
        "manifest": manifest,
        "input_identity_manifest": identity_manifest,
        "input_status": (input_summary or {}).get("status"),
    }
    bundle_hash = stable_json_hash(basis)
    input_bundle_ref = f"input-bundle:{bundle_hash[:16]}"
    input_bundle_manifest_ref = f"input-bundle-manifest:{bundle_hash[16:32]}"
    input_bundle_gate_ref = f"input-bundle-gate:{bundle_hash[32:48]}"
    preflight_ref = f"vasp-final-input-preflight:{bundle_hash[48:64]}"
    authorization_preview_ref = f"vasp-materialization-authorization-preview:{bundle_hash[:12]}"
    gate_blockers = []
    if not input_summary or input_summary.get("status") != "ok":
        gate_blockers.append("input_set_invalid")
    if potcar_summary and potcar_summary.get("status") != "ok":
        gate_blockers.extend(str(item) for item in potcar_summary.get("problems") or [])
    gate_blockers.extend(str(item) for item in identity_manifest.get("blockers") or [])
    gate_status = "PASS" if not gate_blockers else "BLOCK"
    safe_potcar_summary = build_vasp_potcar_safe_handoff_summary(
        workdir=workdir,
        potcar_summary=potcar_summary,
        manifest=manifest,
        bundle_hash=bundle_hash,
    )
    return {
        "input_bundle_ref": input_bundle_ref,
        "input_bundle_manifest_ref": input_bundle_manifest_ref,
        "input_bundle_gate_ref": input_bundle_gate_ref,
        "input_bundle_gate_status": gate_status,
        "final_input_materialization_preflight_ref": preflight_ref,
        "materialization_authorization_preview_ref": authorization_preview_ref,
        "input_bundle_summary": {
            "input_bundle_ref": input_bundle_ref,
            "input_bundle_manifest_ref": input_bundle_manifest_ref,
            "input_bundle_gate_ref": input_bundle_gate_ref,
            "input_bundle_gate_status": gate_status,
            "final_input_materialization_preflight_ref": preflight_ref,
            "materialization_authorization_preview_ref": authorization_preview_ref,
            "workdir": str(workdir),
            "materialization_preflight": {
                "preflight_ref": preflight_ref,
                "status": gate_status,
                "final_input_approved": False,
                "materialization_permitted": False,
                "blockers": sorted(set(gate_blockers)),
            },
            "materialization_authorization_preview": {
                "authorization_preview_ref": authorization_preview_ref,
                "status": gate_status,
                "materialization_permitted": False,
            },
            "file_manifest": manifest,
            "input_identity_manifest": identity_manifest,
            "potcar_summary": safe_potcar_summary,
            "qualification_boundary": (
                "This handoff summary is a local MCP input-bundle check only. It does not "
                "approve final VASP input, grant materialization permission, expose POTCAR "
                "content, submit compute, or support claim evidence."
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        },
    }


def build_vasp_input_file_manifest(
    workdir: Path,
    *,
    planned_bytes: dict[str, bytes] | None = None,
    remote_file_metadata: object = None,
) -> JsonDict:
    roles = {
        "INCAR": "control",
        "KPOINTS": "kpoints",
        "POSCAR": "structure",
        "POTCAR": "licensed_potential",
    }
    manifest: JsonDict = {}
    for name, role in roles.items():
        path = workdir / name
        raw = (planned_bytes or {}).get(name)
        if raw is not None:
            entry = {
                "role": role,
                "content_hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "byte_size": len(raw),
            }
        elif path.exists() and path.is_file():
            entry = {
                "role": role,
                "content_hash": file_sha256_ref(path),
                "byte_size": path.stat().st_size,
            }
        else:
            remote_entry = (
                remote_file_metadata.get(name) if isinstance(remote_file_metadata, dict) else None
            )
            remote_hash = optional_string(
                remote_entry.get("sha256") if isinstance(remote_entry, dict) else None
            )
            remote_size = remote_entry.get("size") if isinstance(remote_entry, dict) else None
            if (
                isinstance(remote_hash, str)
                and re.fullmatch(r"[0-9a-fA-F]{64}", remote_hash)
                and type(remote_size) is int
                and remote_size > 0
                and remote_entry.get("exists") is True
            ):
                entry = {
                    "role": role,
                    "content_hash": "sha256:" + remote_hash.lower(),
                    "byte_size": remote_size,
                }
            else:
                entry = {"role": role, "content_hash": None, "byte_size": None}
        if name == "POTCAR":
            entry.update({"licensed_material": True, "content_redacted": True})
        manifest[name] = entry
    return manifest


def build_vasp_input_identity_manifest(
    *,
    file_manifest: JsonDict,
    task_family: str,
    poscar_path: Path,
    potcar_path: Path,
    potential_family: str | None = None,
    potential_mapping: object = None,
) -> JsonDict:
    structure = parse_poscar_summary(poscar_path)
    potcar_metadata_path = potcar_path
    if not potcar_metadata_path.is_file() and (potcar_path.parent / "POTCAR.symbols").is_file():
        potcar_metadata_path = potcar_path.parent / "POTCAR.symbols"
    potcar = parse_potcar_metadata(potcar_metadata_path)
    declared_mapping = normalize_potential_mapping(potential_mapping)
    actual_mapping = potcar.get("potential_mapping")
    family = optional_string(potcar.get("potential_family"))
    species_order = [str(item) for item in (structure or {}).get("symbols") or []]
    mapping = actual_mapping
    file_hashes = {
        name: optional_string(summary_dict(file_manifest.get(name)).get("content_hash"))
        for name in ("POSCAR", "POTCAR", "INCAR", "KPOINTS")
    }
    body: JsonDict = {
        "schema": "chem.vasp.input-manifest.v1",
        "task_family": task_family,
        "file_hashes": file_hashes,
        "species_order": species_order,
        "structure_identity_sha256": file_hashes["POSCAR"],
        "potential_family": family,
        "potential_family_source": potcar.get("family_source"),
        "potential_mapping": mapping,
        "potential_mapping_source": potcar.get("mapping_source"),
        "content_redacted": True,
        "blockers": [],
    }
    if not body["species_order"]:
        body["blockers"].append("poscar_identity_unavailable")
    potcar_symbols = [str(item) for item in potcar.get("symbols") or []]
    if potcar_symbols != species_order:
        body["blockers"].append("potcar_symbol_order_mismatch")
    if potential_family:
        if not family:
            body["blockers"].append("potential_family_unverified")
        elif normalize_potential_family(potential_family) != normalize_potential_family(family):
            body["blockers"].append("potential_family_mismatch")
    if potential_mapping is not None:
        if declared_mapping is None or set(declared_mapping) != set(species_order):
            body["blockers"].append("potential_mapping_species_mismatch")
        elif not isinstance(actual_mapping, list):
            body["blockers"].append("potential_mapping_unverified")
        else:
            expected_mapping = [
                {"element": symbol, "potential": declared_mapping[symbol]}
                for symbol in species_order
            ]
            if expected_mapping != actual_mapping:
                body["blockers"].append("potential_mapping_mismatch")
    body["blockers"] = sorted(set(body["blockers"]))
    body["manifest_sha256"] = "sha256:" + stable_json_hash(body)
    return body


def validate_vasp_input_identity_manifest(
    *,
    expected_manifest: JsonDict,
    actual_manifest: JsonDict,
    workdir: Path,
    task_family: str | None = None,
) -> JsonDict:
    blockers = []
    expected_digest = optional_string(expected_manifest.get("manifest_sha256"))
    digest_basis = dict(expected_manifest)
    digest_basis.pop("manifest_sha256", None)
    if not expected_digest or expected_digest != "sha256:" + stable_json_hash(digest_basis):
        blockers.append("input_manifest_digest_mismatch")
    expected_hashes = summary_dict(expected_manifest.get("file_hashes"))
    actual_hashes = summary_dict(actual_manifest.get("file_hashes"))
    for name in ("POSCAR", "POTCAR", "INCAR", "KPOINTS"):
        expected_hash = optional_string(expected_hashes.get(name))
        if expected_hash and expected_hash != optional_string(actual_hashes.get(name)):
            blockers.append(f"{name.lower()}_hash_mismatch")
    expected_structure = optional_string(expected_manifest.get("structure_identity_sha256"))
    if expected_structure and expected_structure != optional_string(
        actual_manifest.get("structure_identity_sha256")
    ):
        blockers.append("structure_identity_mismatch")
    expected_order = [str(item) for item in expected_manifest.get("species_order") or []]
    actual_order = [str(item) for item in actual_manifest.get("species_order") or []]
    if expected_order and expected_order != actual_order:
        blockers.append("species_order_mismatch")
    expected_family = optional_string(expected_manifest.get("potential_family"))
    actual_family = optional_string(actual_manifest.get("potential_family"))
    if expected_family:
        if not actual_family:
            blockers.append("potential_family_unverified")
        elif normalize_potential_family(expected_family) != normalize_potential_family(
            actual_family
        ):
            blockers.append("potential_family_mismatch")
    expected_mapping = expected_manifest.get("potential_mapping")
    actual_mapping = actual_manifest.get("potential_mapping")
    if isinstance(expected_mapping, list) and expected_mapping:
        if not isinstance(actual_mapping, list):
            blockers.append("potential_mapping_unverified")
        elif expected_mapping != actual_mapping:
            blockers.append("potential_mapping_mismatch")
    expected_family_task = optional_string(expected_manifest.get("task_family"))
    if (
        task_family
        and expected_family_task
        and normalize_task_family(task_family) != normalize_task_family(expected_family_task)
    ):
        blockers.append("task_family_mismatch")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "blockers": sorted(set(blockers)),
        "expected_manifest_sha256": expected_digest,
        "actual_manifest_sha256": optional_string(actual_manifest.get("manifest_sha256")),
        "can_promote_to_success": False,
    }


def build_vasp_potcar_safe_handoff_summary(
    *,
    workdir: Path,
    potcar_summary: JsonDict | None,
    manifest: JsonDict,
    bundle_hash: str,
) -> JsonDict:
    manifest_potcar = summary_dict(manifest.get("POTCAR"))
    order = potcar_summary or {}
    return {
        "status": order.get("status") or "missing",
        "potcar_spec_ref": f"potcar-spec:{bundle_hash[:16]}",
        "poscar_symbols": [str(item) for item in order.get("poscar_symbols") or []],
        "potcar_symbols": [str(item) for item in order.get("potcar_symbols") or []],
        "species_order": [str(item) for item in order.get("species_order") or []],
        "potential_family": optional_string(order.get("potential_family")),
        "potential_mapping": order.get("potential_mapping"),
        "entry_count": positive_int(order.get("entry_count"), default=0),
        "content_hash": optional_string(manifest_potcar.get("content_hash")),
        "byte_size": manifest_potcar.get("byte_size"),
        "licensed_material": True,
        "content_redacted": True,
        "content_preview": None,
        "problems": [str(problem) for problem in order.get("problems") or []],
        "source_path_redacted": path_redacted(workdir / "POTCAR"),
        "qualification_boundary": (
            "POTCAR is licensed material; MCP handoff exposes order/hash/size only and "
            "never returns POTCAR content."
        ),
    }


def vasp_kpoints_plan(arguments: JsonDict) -> JsonDict:
    strategy = str(arguments.get("strategy") or "").strip().lower().replace("_", "-")
    mesh_value = arguments.get("mesh", [1, 1, 1])
    shift_value = arguments.get("shift", [0, 0, 0])
    problems = []
    if (
        not isinstance(mesh_value, (list, tuple))
        or len(mesh_value) != 3
        or any(type(value) is not int or value < 1 for value in mesh_value)
    ):
        problems.append("mesh_must_contain_three_positive_integers")
        mesh = []
    else:
        mesh = list(mesh_value)
    if (
        not isinstance(shift_value, (list, tuple))
        or len(shift_value) != 3
        or any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            for value in shift_value
        )
    ):
        problems.append("shift_must_contain_three_finite_numbers")
        shift = []
    else:
        shift = [float(value) for value in shift_value]
    if strategy in {"line", "line-mode", "band"}:
        raw_line_path = arguments.get("line_path", DEFAULT_BAND_LINE_PATH)
        points = arguments.get("points_per_segment", 20)
        line_path, line_path_problems = validate_kpoints_line_path(raw_line_path)
        problems.extend(line_path_problems)
        if type(points) is not int or points < 1:
            problems.append("points_per_segment_must_be_positive_integer")
    elif strategy not in {
        "gamma",
        "gamma-only",
        "monkhorst",
        "monkhorst-pack",
        "mp",
        "slab-2d",
        "slab",
        "2d",
    }:
        problems.append("unsupported_kpoints_strategy")
    if problems:
        return {
            "status": "invalid",
            "strategy": strategy,
            "blockers": ["invalid_kpoints"],
            "problems": sorted(set(problems)),
            "content": None,
            "can_promote_to_success": False,
        }
    if strategy in {"gamma", "gamma-only"}:
        mesh = [1, 1, 1]
        shift = [0.0, 0.0, 0.0]
        content = "Gamma\n0\nGamma\n1 1 1\n0 0 0\n"
        mode = "Gamma"
    elif strategy in {"monkhorst", "monkhorst-pack", "mp"}:
        content = f"Monkhorst-Pack\n0\nMonkhorst-Pack\n{mesh[0]} {mesh[1]} {mesh[2]}\n{shift[0]:g} {shift[1]:g} {shift[2]:g}\n"
        mode = "Monkhorst-Pack"
    elif strategy in {"slab-2d", "slab", "2d"}:
        mesh[2] = 1
        shift = [0.0, 0.0, 0.0]
        content = f"Slab 2D Gamma centered\n0\nGamma\n{mesh[0]} {mesh[1]} 1\n0 0 0\n"
        mode = "Slab-2D"
    else:
        content = (
            "\n".join(["Line-mode band path", str(points), "Line-mode", "reciprocal", *line_path])
            + "\n"
        )
        mode = "Line-mode"
    return {
        "status": "ok",
        "strategy": strategy,
        "mode": mode,
        "mesh": mesh,
        "shift": shift,
        "points_per_segment": points if mode == "Line-mode" else None,
        "line_path": line_path if mode == "Line-mode" else None,
        "content": content,
        "can_promote_to_success": False,
    }


def validate_kpoints_line_path(value: object) -> tuple[list[str], list[str]]:
    if not isinstance(value, (list, tuple)):
        return [], ["line_path_must_be_a_list_of_points"]
    points: list[str] = []
    segment_lengths: list[int] = []
    current_segment = 0
    problems = []
    for item in value:
        if not isinstance(item, str):
            problems.append("line_path_point_must_be_text")
            continue
        point = item.strip()
        if not point:
            if current_segment:
                segment_lengths.append(current_segment)
                current_segment = 0
                points.append("")
            continue
        fields = point.split()
        if len(fields) != 4:
            problems.append("line_path_point_requires_label_and_three_coordinates")
            continue
        try:
            coordinates = [float(field) for field in fields[1:]]
        except ValueError:
            problems.append("line_path_coordinates_must_be_numeric")
            continue
        if not all(math.isfinite(value) for value in coordinates):
            problems.append("line_path_coordinates_must_be_finite")
            continue
        if not re.fullmatch(r"[^\s]+", fields[0]):
            problems.append("line_path_label_invalid")
            continue
        points.append(point)
        current_segment += 1
    if current_segment:
        segment_lengths.append(current_segment)
    if sum(segment_lengths) < 2:
        problems.append("line_path_requires_at_least_two_points")
    if any(length < 2 for length in segment_lengths):
        problems.append("line_path_segment_requires_at_least_two_points")
    return points, problems


def vasp_potcar_verify_order(arguments: JsonDict) -> JsonDict:
    if is_remote_backend(arguments.get("backend")):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_poscar = str(arguments["poscar_path"])
        source_potcar = str(arguments["potcar_path"])
        source_workdir = path_parent(source_poscar)
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_potcar_",
            remote_root=optional_string(arguments.get("remote_root")),
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["poscar_path"] = str(snapshot["local_workdir"] / path_name(source_poscar))
        local_potcar = snapshot["local_workdir"] / path_name(source_potcar)
        if not local_potcar.exists() and (snapshot["local_workdir"] / "POTCAR.symbols").exists():
            local_potcar = snapshot["local_workdir"] / "POTCAR.symbols"
        local_arguments["potcar_path"] = str(local_potcar)
        # The safe proxy contains only VRHFIN/TITEL lines; completeness belongs to
        # the original POTCAR metadata carried by the snapshot protocol.
        local_arguments["require_complete"] = False
        result = vasp_potcar_verify_order(local_arguments)
        remote_potcar_metadata = next(
            (
                item
                for item in snapshot.get("files", [])
                if isinstance(item, dict) and item.get("name") == "POTCAR"
            ),
            {},
        )
        remote_hash = optional_string(remote_potcar_metadata.get("sha256"))
        remote_size = remote_potcar_metadata.get("size")
        remote_dataset_end_count = remote_potcar_metadata.get("dataset_end_count")
        result["potcar_sha256"] = (
            "sha256:" + remote_hash.lower()
            if remote_hash and re.fullmatch(r"[0-9a-fA-F]{64}", remote_hash)
            else None
        )
        result["potcar_byte_size"] = (
            remote_size if type(remote_size) is int and remote_size > 0 else None
        )
        result["potcar_dataset_end_count"] = (
            remote_dataset_end_count
            if type(remote_dataset_end_count) is int and remote_dataset_end_count >= 0
            else None
        )
        if not result["potcar_sha256"] or result["potcar_byte_size"] is None:
            result.setdefault("problems", []).append("potcar_remote_integrity_metadata_unverified")
        if arguments.get("require_complete"):
            if result["potcar_dataset_end_count"] is None:
                result.setdefault("problems", []).append("potcar_dataset_terminator_unverified")
            elif result["potcar_dataset_end_count"] != len(result.get("poscar_symbols") or []):
                result.setdefault("problems", []).append("potcar_dataset_terminator_mismatch")
        result["problems"] = sorted(set(result.get("problems") or []))
        result["status"] = "ok" if not result["problems"] else "invalid"
        result["backend"] = "remote"
        result["target"] = target
        result["source_poscar_path"] = source_poscar
        result["source_potcar_path"] = source_potcar
        result["snapshot_poscar_path"] = local_arguments["poscar_path"]
        result["snapshot_potcar_path"] = local_arguments["potcar_path"]
        result["poscar_path"] = source_poscar
        result["potcar_path"] = source_potcar
        result["remote"] = {
            "status": snapshot["status"],
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result
    poscar_path = Path(str(arguments["poscar_path"])).resolve()
    potcar_path = Path(str(arguments["potcar_path"])).resolve()
    poscar_summary = parse_poscar_summary(poscar_path)
    if not poscar_summary:
        return {
            "status": "invalid",
            "problems": ["poscar_unparseable"],
            "poscar_path": str(poscar_path),
            "can_promote_to_success": False,
        }
    potcar_metadata = parse_potcar_metadata(potcar_path)
    potcar_symbols = {
        "symbols": potcar_metadata["symbols"],
        "entry_count": potcar_metadata["entry_count"],
    }
    expected = poscar_summary["symbols"]
    actual = potcar_symbols["symbols"]
    problems = []
    if actual != expected:
        problems.append("potcar_symbol_order_mismatch")
    if len(actual) != len(expected):
        problems.append("potcar_entry_count_mismatch")
    if arguments.get("require_complete") and potcar_metadata["dataset_end_count"] != len(expected):
        problems.append("potcar_dataset_terminator_mismatch")
    expected_family = optional_string(arguments.get("potential_family"))
    actual_family = optional_string(potcar_metadata.get("potential_family"))
    if expected_family:
        if not actual_family:
            problems.append("potential_family_unverified")
        elif normalize_potential_family(expected_family) != normalize_potential_family(
            actual_family
        ):
            problems.append("potential_family_mismatch")
    expected_mapping = normalize_potential_mapping(arguments.get("potential_mapping"))
    if arguments.get("potential_mapping") is not None:
        if expected_mapping is None or set(expected_mapping) != set(expected):
            problems.append("potential_mapping_species_mismatch")
        elif not potcar_metadata.get("potential_mapping"):
            problems.append("potential_mapping_unverified")
        else:
            actual_mapping = {
                str(item["element"]): str(item["potential"])
                for item in potcar_metadata["potential_mapping"]
            }
            if any(actual_mapping.get(symbol) != expected_mapping[symbol] for symbol in expected):
                problems.append("potential_mapping_mismatch")
    poscar_raw = poscar_path.read_bytes()
    potcar_raw = potcar_path.read_bytes() if potcar_path.is_file() else b""
    return {
        "status": "ok" if not problems else "invalid",
        "backend": "local",
        "poscar_path": str(poscar_path),
        "potcar_path": str(potcar_path),
        "poscar_symbols": expected,
        "potcar_symbols": actual,
        "species_order": expected,
        "potential_family": actual_family,
        "potential_mapping": potcar_metadata.get("potential_mapping"),
        "poscar_sha256": "sha256:" + hashlib.sha256(poscar_raw).hexdigest(),
        "poscar_byte_size": len(poscar_raw),
        "potcar_sha256": "sha256:" + hashlib.sha256(potcar_raw).hexdigest(),
        "potcar_byte_size": len(potcar_raw),
        "content_redacted": True,
        "content_preview": None,
        "problems": problems,
        "can_promote_to_success": False,
    }


def vasp_acceptance_by_family(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    family = normalize_task_family(str(arguments["task_family"]))
    profile = optional_string(arguments.get("profile"))
    result_qualification = build_vasp_result_qualification_gate(arguments)
    family_result = vasp_family_result(
        workdir,
        family,
        "acceptance",
        profile=profile,
        runbook=arguments.get("runbook"),
    )
    parser_result = parse_family_output(family, workdir)
    postprocess = build_postprocess_route(workdir, family)
    task_readiness_audit = vasp_task_readiness_audit(
        {
            "workdir": str(workdir),
            "task_family": family,
            "stage": "acceptance",
            "runbook": arguments.get("runbook"),
        }
    )
    blockers = list(family_result["blockers"])
    if family == "neb" and parser_result.get("status") != "ok":
        blockers.append("neb_parser_result_incomplete")
    matrix = VASP_TASK_FAMILY_MATRIX.get(family, {})
    remote_file_metadata = arguments.get("remote_file_metadata")
    for output in matrix.get("expected_outputs", []):
        if not vasp_output_present(workdir, output, remote_file_metadata):
            blockers.append(f"missing_expected_output_{output.lower().replace('.', '_')}")
    if task_readiness_audit["status"] in {"BLOCK", "FAIL"}:
        blockers.append("task_readiness_audit_blocked")
    if result_qualification["status"] != "PASS":
        blockers.extend(result_qualification.get("blockers") or [])
        blockers.append("result_qualification_refs_missing")
    status = "accepted" if not blockers else "rejected"
    return {
        "status": status,
        "workdir": str(workdir),
        "task_family": family,
        "family_check": family_result,
        "parser_result": parser_result,
        "postprocess_route": postprocess,
        "task_readiness_audit": task_readiness_audit,
        "result_qualification": result_qualification,
        "blockers": sorted(set(blockers)),
        "evidence_ceiling": "developer_tool_result_qualification_gate_only",
        "qualification_boundary": (
            "VASP acceptance remains parser/postprocess/readiness evidence only unless "
            "structure, input, method, reference-state, convergence, and evidence-packet "
            "refs are supplied by upstream systems"
        ),
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def vasp_real_adsorption_qualify(arguments: JsonDict) -> JsonDict:
    """Bridge the real-output parser and adsorption qualification into MCP."""

    try:
        clean_slab = parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest.model_validate(arguments["clean_slab"])
        )
        isolated_adsorbate = parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest.model_validate(arguments["isolated_adsorbate"])
        )
        slab_adsorbate = parse_vasp_real_output_directory(
            VaspRealOutputDirectoryRequest.model_validate(arguments["slab_adsorbate"])
        )
        request = VaspRealAdsorptionAnalysisRequest(
            task_id=str(arguments["task_id"]),
            clean_slab=clean_slab,
            isolated_adsorbate=isolated_adsorbate,
            slab_adsorbate=slab_adsorbate,
            reference_state_ref=optional_string(arguments.get("reference_state_ref")),
            method_profile_ref=optional_string(arguments.get("method_profile_ref")),
            structure_package_ref=optional_string(arguments.get("structure_package_ref")),
            vacuum_angstrom=(
                float(arguments["vacuum_angstrom"])
                if arguments.get("vacuum_angstrom") is not None
                else None
            ),
            vacuum_minimum_angstrom=(
                float(arguments["vacuum_minimum_angstrom"])
                if arguments.get("vacuum_minimum_angstrom") is not None
                else None
            ),
            coverage_known=bool(arguments.get("coverage_known", False)),
            kpoint_density_ok=bool(arguments.get("kpoint_density_ok", False)),
            force_threshold_ev_per_ang=float(arguments.get("force_threshold_ev_per_ang") or 0.05),
        )
        package = analyze_vasp_real_adsorption_outputs(request)
    except (KeyError, TypeError, ValueError, ValidationError) as error:
        return {
            "status": "BLOCK",
            "tool": "vasp_real_adsorption_qualify",
            "blockers": ["real_adsorption_request_invalid"],
            "error": str(error),
            "publication_ready": False,
            "can_promote_to_success": False,
            "can_promote_to_claim_evidence": False,
        }
    return {
        "status": package.qualification_gate.status.value.upper(),
        "tool": "vasp_real_adsorption_qualify",
        "report": package.report,
        "qualification_gate": package.qualification_gate.model_dump(mode="json"),
        "provenance_event": package.provenance_event.model_dump(mode="json"),
        "evidence_record": (
            package.evidence_record.model_dump(mode="json")
            if package.evidence_record is not None
            else None
        ),
        "publication_ready": False,
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
    }


def build_vasp_result_qualification_gate(arguments: JsonDict) -> JsonDict:
    required_ref_fields = [
        "structure_package_ref",
        "input_bundle_ref",
        "method_profile_ref",
        "reference_state_ref",
        "convergence_gate_ref",
        "evidence_packet_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    convergence_gate_status = (
        optional_string(arguments.get("convergence_gate_status")) or ""
    ).upper()
    blockers = []
    if missing:
        blockers.append("result_qualification_refs_missing")
    if convergence_gate_status not in {"PASS", "OK"}:
        blockers.append("convergence_gate_not_passed")
    chain_consistency = build_vasp_chain_consistency_gate(
        structure_package_ref=refs["structure_package_ref"],
        input_bundle_ref=refs["input_bundle_ref"],
        method_profile_ref=refs["method_profile_ref"],
        structure_package_summary=arguments.get("structure_package_summary"),
        input_bundle_summary=arguments.get("input_bundle_summary"),
        mismatch_prefix="result_qualification",
    )
    if chain_consistency["status"] != "PASS":
        blockers.append("result_qualification_chain_mismatch")
        blockers.extend(chain_consistency["blockers"])
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "structure_package_ref": refs["structure_package_ref"],
        "input_bundle_ref": refs["input_bundle_ref"],
        "method_profile_ref": refs["method_profile_ref"],
        "reference_state_ref": refs["reference_state_ref"],
        "convergence_gate_ref": refs["convergence_gate_ref"],
        "convergence_gate_status": convergence_gate_status or None,
        "evidence_packet_ref": refs["evidence_packet_ref"],
        "chain_consistency": chain_consistency,
        "result_qualification_gate_ref": optional_string(
            arguments.get("result_qualification_gate_ref")
        ),
        "missing_refs": missing,
        "blockers": blockers,
        "evidence_ceiling": "developer_tool_result_qualification_gate_only",
        "qualification_boundary": (
            "Result qualification only verifies handoff refs and convergence gate status; "
            "it does not resolve refs, compute reference states, build evidence packets, "
            "approve final scientific success, or release claims"
        ),
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def vasp_output_present(workdir: Path, output: str, remote_file_metadata: object | None) -> bool:
    if (workdir / output).exists() or (workdir / f"{output}.tail").exists():
        return True
    if isinstance(remote_file_metadata, dict):
        metadata = remote_file_metadata.get(output)
        return bool(isinstance(metadata, dict) and metadata.get("exists"))
    return False


def vasp_postprocess_route(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    family = normalize_task_family(str(arguments["task_family"]))
    return build_postprocess_route(workdir, family)


def vasp_restart_plan(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    raw_workdir = str(arguments["workdir"])
    if is_remote_backend(backend):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=raw_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_restart_",
        )
        result = vasp_restart_plan(
            {
                **arguments,
                "backend": "local",
                "workdir": str(snapshot["local_workdir"]),
                "remote_file_metadata": {
                    str(item["name"]): item for item in snapshot.get("files", [])
                },
            }
        )
        result["backend"] = "remote"
        result["target"] = target
        result["workdir"] = raw_workdir
        result["source_workdir"] = raw_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "target": target,
            "source_workdir": raw_workdir,
            "snapshot_workdir": str(snapshot["local_workdir"]),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result

    workdir = Path(raw_workdir).resolve()
    target_workdir = optional_string(arguments.get("target_workdir"))
    family = normalize_task_family(str(arguments.get("task_family") or "restart"))
    remote_file_metadata = arguments.get("remote_file_metadata")
    advice = vasp_recovery_advice(workdir, remote_file_metadata=remote_file_metadata)
    files = vasp_restart_observed_files(workdir, remote_file_metadata=remote_file_metadata)
    copy_files = [
        name
        for name in ["CONTCAR", "WAVECAR", "CHGCAR", "POTCAR", "KPOINTS", "INCAR"]
        if name in files
    ]
    incar_edits = []
    if "CHGCAR" in files:
        incar_edits.append("set ICHARG = 1 when reusing charge density")
    if "WAVECAR" in files:
        incar_edits.append("set ISTART = 1 when reusing wavefunction")
    if advice["failure_class"] == "electronic_nonconvergence":
        incar_edits.extend(["increase NELM", "review ALGO/AMIX/BMIX"])
    if "zbrent_fatal_error" in advice["markers"]:
        incar_edits.extend(["reduce POTIM", "review IBRION and starting geometry"])
    return {
        "status": "ok" if advice["restart_eligible"] else "blocked",
        "backend": "local",
        "workdir": str(workdir),
        "target_workdir": target_workdir,
        "task_family": family,
        "restart_mode": advice["restart_mode"],
        "restart_eligible": advice["restart_eligible"],
        "copy_files": copy_files,
        "missing_restart_artifacts": advice["missing_restart_artifacts"],
        "incar_edits": incar_edits,
        "recommendations": advice["recommendations"],
    }


def vasp_task_dependency_dag_check(arguments: JsonDict) -> JsonDict:
    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_workdir = str(arguments["workdir"])
    workdir = Path(raw_workdir).resolve() if not remote_backend else None
    metadata = {} if remote_backend else read_vasp_metadata(workdir, arguments.get("metadata_path"))
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "generic")
    )
    stage = str(arguments.get("stage") or metadata.get("stage") or family).lower()
    dependencies = collect_task_dependencies(arguments, metadata)
    findings: list[JsonDict] = []

    for dependency in dependencies:
        if str(
            dependency.get("required_status") or ""
        ).strip().lower() == "accepted" and not dependency_accepted(dependency):
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.required_parent_not_accepted",
                "BLOCK",
                dependency.get("workdir") or path_display(raw_workdir, workdir),
                compact_dependency(dependency),
                "dependency with required_status=accepted must be proven accepted",
                "Downstream VASP work cannot advance from an unknown or unaccepted parent.",
            )

    if family == "static":
        relax_parents = [
            dependency
            for dependency in dependencies
            if normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "")
            )
            in {"relax", "slab", "adsorption"}
        ]
        accepted_relax = [
            dependency for dependency in relax_parents if dependency_accepted(dependency)
        ]
        if not accepted_relax:
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.static_relax_parent_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                "static tasks must reference an accepted relax/slab/adsorption parent",
                "Static energy cannot be treated as downstream-ready without a relaxed source.",
            )
    if family in {"dos_band", "charge_post", "soc_magnetism", "hybrid"}:
        static_parents = [
            dependency
            for dependency in dependencies
            if normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "")
            )
            in {"static", "dos_band"}
        ]
        if not any(dependency_accepted(dependency) for dependency in static_parents):
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.postprocess_static_parent_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                "postprocess/electronic tasks must reference an accepted static parent",
                "Postprocess artifacts may be detached from the formal electronic source.",
            )
    if family in {"phonon", "aimd", "defect", "elastic_eos", "restart"}:
        source_families = {
            "phonon": {"relax", "slab", "adsorption", "static"},
            "aimd": {"relax", "slab", "adsorption", "static"},
            "defect": {"relax", "slab", "adsorption", "static"},
            "elastic_eos": {"relax", "static"},
            "restart": {"relax", "slab", "adsorption", "static", "restart"},
        }[family]
        source_parents = [
            dependency
            for dependency in dependencies
            if normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "")
            )
            in source_families
        ]
        same_workdir_restart = family == "restart" and has_same_workdir_restart_evidence(
            raw_workdir,
            workdir,
            remote_backend=remote_backend,
            arguments=arguments,
        )
        if not same_workdir_restart and not any(
            dependency_accepted(dependency) for dependency in source_parents
        ):
            add_audit_finding(
                findings,
                "dependency_dag",
                f"dag.{family}_source_parent_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                f"{family} tasks must reference an accepted source parent",
                "Submitted work would not be traceable to a validated upstream structure or run.",
            )
    if family == "neb":
        endpoint_count = len(
            [dependency for dependency in dependencies if dependency_accepted(dependency)]
        )
        if endpoint_count < 2:
            add_audit_finding(
                findings,
                "dependency_dag",
                "dag.neb_endpoints_missing",
                "BLOCK",
                path_display(raw_workdir, workdir),
                [compact_dependency(dependency) for dependency in dependencies],
                "NEB tasks must reference at least two accepted endpoint parents",
                "Reaction path endpoints are not traceable.",
            )

    child = metadata.get("task_id") or metadata.get("logical_task_id") or path_name(raw_workdir)
    edges = [
        {
            "parent": dependency.get("task_id")
            or dependency.get("logical_task_id")
            or dependency.get("workdir"),
            "child": child,
            "parent_family": normalize_task_family(
                str(dependency.get("task_family") or dependency.get("stage") or "unknown")
            ),
            "status": dependency_status(dependency),
        }
        for dependency in dependencies
    ]
    status = highest_audit_risk([finding["risk"] for finding in findings])
    return {
        "status": status,
        "workdir": path_display(raw_workdir, workdir),
        "backend": "remote" if remote_backend else "local",
        "task_family": family,
        "stage": stage,
        "dependencies": [compact_dependency(dependency) for dependency in dependencies],
        "edges": edges,
        "parent_count": len(dependencies),
        "findings": findings,
        "can_promote_to_success": False,
    }


def has_same_workdir_restart_evidence(
    raw_workdir: str,
    workdir: Path | None,
    *,
    remote_backend: bool,
    arguments: JsonDict,
) -> bool:
    if arguments.get("parent_workdir"):
        return False
    if remote_backend:
        metadata = arguments.get("remote_file_metadata")
        if isinstance(metadata, dict):
            return any(
                bool((metadata.get(name) or {}).get("exists"))
                for name in ["CONTCAR", "STOPCAR", "WAVECAR", "CHGCAR", "OUTCAR", "OSZICAR"]
            )
        return path_name(raw_workdir) not in {"", ".", "/"}
    if workdir is None:
        return False
    return any((workdir / name).exists() for name in ["CONTCAR", "OUTCAR", "OSZICAR"])


def explicit_kpoints_mesh(arguments: JsonDict) -> object:
    for key in ["kpoints", "kpoints_mesh", "kpoint_mesh"]:
        value = arguments.get(key)
        if value is not None:
            return value
    return None


def normalize_vasp_resource_hints(arguments: JsonDict) -> JsonDict:
    raw = (
        arguments.get("resources")
        or arguments.get("resource_assumption")
        or arguments.get("resource_hints")
        or {}
    )
    if not isinstance(raw, dict):
        return {}
    resources = dict(raw)
    if "cores_per_node_assumption" not in resources and "cores_per_node" in resources:
        resources["cores_per_node_assumption"] = resources["cores_per_node"]
    return resources


def vasp_cost_queue_strategy(arguments: JsonDict) -> JsonDict:
    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_workdir = str(arguments["workdir"])
    if remote_backend:
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=raw_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_cost_",
        )
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        result = vasp_cost_queue_strategy(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["workdir"] = raw_workdir
        result["source_workdir"] = raw_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot["status"],
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        return result
    workdir = Path(raw_workdir).resolve() if not remote_backend else None
    family = normalize_task_family(str(arguments.get("task_family") or "static"))
    parsed_poscar = parse_vasp_audit_poscar(workdir / "POSCAR") if workdir is not None else {}
    parsed_kpoints = parse_vasp_audit_kpoints(workdir / "KPOINTS") if workdir is not None else {}
    explicit_mesh = explicit_kpoints_mesh(arguments)
    missing_inputs = []
    if arguments.get("atom_count") is None and not parsed_poscar.get("atom_count"):
        missing_inputs.append("POSCAR")
    if explicit_mesh is None and not parsed_kpoints.get("mesh"):
        missing_inputs.append("KPOINTS")
    atom_count = int(arguments.get("atom_count") or parsed_poscar.get("atom_count") or 0)
    mesh = [int(value) for value in explicit_mesh or parsed_kpoints.get("mesh") or []]
    if missing_inputs:
        return {
            "status": "REVIEW",
            "workdir": path_display(raw_workdir, workdir),
            "backend": "remote" if remote_backend else "local",
            "task_family": family,
            "atom_count": atom_count,
            "kpoints_mesh": mesh,
            "kpoint_count": 0,
            "missing_inputs": missing_inputs,
            "family_multiplier": None,
            "resource_assumption": {},
            "cost_score": None,
            "queue_strategy": {
                "priority_class": "unknown",
                "recommendation": "provide POSCAR atom count and KPOINTS mesh before queue strategy is treated as actionable",
                "requires_manual_budget_review": True,
            },
            "can_promote_to_success": False,
        }
    kpoint_count = max(1, mesh[0] * mesh[1] * mesh[2]) if len(mesh) >= 3 else 1
    resources = normalize_vasp_resource_hints(arguments)
    family_multiplier = {
        "static": 1.0,
        "relax": 1.8,
        "slab": 2.2,
        "adsorption": 2.5,
        "dos_band": 1.6,
        "charge_post": 0.4,
        "soc_magnetism": 3.0,
        "hybrid": 8.0,
        "neb": 5.0,
        "phonon": 4.0,
        "aimd": 6.0,
        "defect": 2.8,
        "elastic_eos": 3.5,
        "restart": 1.2,
    }.get(family, 1.5)
    node_count = positive_int(resources.get("nodes"), default=1)
    ntasks = positive_int(resources.get("ntasks") or resources.get("cores"), default=0)
    task_units = max(1, atom_count) * max(1, kpoint_count) * family_multiplier
    parallel_units = max(1, ntasks or node_count * 32)
    cost_score = round(task_units / parallel_units, 3)
    if family in {"hybrid", "neb", "aimd", "phonon"} or cost_score >= 25:
        priority = "very_expensive"
        queue_hint = "use idle/long queue with explicit walltime and restart plan"
    elif cost_score >= 8 or family in {"adsorption", "slab", "elastic_eos", "soc_magnetism"}:
        priority = "expensive"
        queue_hint = "prefer normal queue after input and dependency audit pass"
    else:
        priority = "standard"
        queue_hint = "short or normal queue is appropriate after audit pass"
    return {
        "status": "ok",
        "workdir": path_display(raw_workdir, workdir),
        "backend": "remote" if remote_backend else "local",
        "task_family": family,
        "atom_count": atom_count,
        "kpoints_mesh": mesh,
        "kpoint_count": kpoint_count,
        "missing_inputs": [],
        "family_multiplier": family_multiplier,
        "resource_assumption": {
            "nodes": node_count,
            "ntasks": ntasks or None,
            "cores_per_node_assumption": positive_int(
                resources.get("cores_per_node_assumption"),
                default=32,
            )
            if resources.get("cores_per_node_assumption") is not None
            else (None if ntasks else 32),
        },
        "cost_score": cost_score,
        "queue_strategy": {
            "priority_class": priority,
            "recommendation": queue_hint,
            "requires_manual_budget_review": priority == "very_expensive",
        },
        "can_promote_to_success": False,
    }


def vasp_canonical_directory_check(arguments: JsonDict) -> JsonDict:
    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_workdir = str(arguments["workdir"])
    workdir = Path(raw_workdir).resolve() if not remote_backend else None
    metadata = {} if remote_backend else read_vasp_metadata(workdir, arguments.get("metadata_path"))
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "")
    )
    logical_task_id = (
        optional_string(arguments.get("logical_task_id"))
        or optional_string(metadata.get("logical_task_id"))
        or optional_string(metadata.get("task_id"))
        or path_name(raw_workdir)
    )
    naming_policy = resolve_naming_policy(arguments, metadata, path_name(raw_workdir))
    canonical_name = canonical_task_name(str(logical_task_id), naming_policy)
    canonical_workdir = join_path(path_parent(raw_workdir), canonical_name)
    campaign_root_raw = str(arguments.get("campaign_root") or path_parent(raw_workdir))
    campaign_root = Path(campaign_root_raw).resolve() if not remote_backend else None
    duplicate_dirs = (
        []
        if remote_backend
        else find_duplicate_logical_task_dirs(
            campaign_root=campaign_root,
            workdir=workdir,
            logical_task_id=str(logical_task_id),
            canonical_name=canonical_name,
            naming_policy=naming_policy,
        )
    )
    findings: list[JsonDict] = []
    derived_static_layout = (
        family == "static"
        and path_name(raw_workdir).lower() == "static"
        and canonical_name.endswith("-static")
    )
    is_canonical = path_name(raw_workdir) == canonical_name or derived_static_layout
    if derived_static_layout:
        canonical_workdir = raw_workdir
    if not is_canonical:
        add_audit_finding(
            findings,
            "canonical_directory",
            "canonical.noncanonical_directory_name",
            "REVIEW",
            path_display(raw_workdir, workdir),
            path_name(raw_workdir),
            canonical_name,
            "Directory name does not match the logical task canonical slug.",
        )
    if duplicate_dirs:
        add_audit_finding(
            findings,
            "canonical_directory",
            "canonical.duplicate_logical_task_dirs",
            "BLOCK",
            path_display(campaign_root_raw, campaign_root),
            duplicate_dirs,
            "one logical task maps to one canonical directory",
            "Multiple branches can split artifacts, status, and provenance.",
        )
    status = highest_audit_risk([finding["risk"] for finding in findings])
    return {
        "status": status,
        "workdir": path_display(raw_workdir, workdir),
        "backend": "remote" if remote_backend else "local",
        "campaign_root": path_display(campaign_root_raw, campaign_root),
        "logical_task_id": str(logical_task_id),
        "naming_policy": naming_policy,
        "canonical_name": canonical_name,
        "canonical_workdir": str(canonical_workdir.resolve())
        if isinstance(canonical_workdir, Path)
        else canonical_workdir,
        "is_canonical": is_canonical,
        "canonical_layout": "derived_static_subdir" if derived_static_layout else "task_slug",
        "duplicate_dirs": duplicate_dirs,
        "findings": findings,
        "can_promote_to_success": False,
    }


def vasp_compute_task_audit(arguments: JsonDict) -> JsonDict:
    if directories := arguments.get("task_directories"):
        if is_remote_backend(resolve_vasp_backend(arguments)):
            return {"status": "BLOCK", "blockers": ["batch_audit_requires_local_or_collected_directories"]}
        return vasp_compute_task_audit_batch(arguments, directories)
    if is_remote_backend(resolve_vasp_backend(arguments)):
        return vasp_compute_task_audit_remote(arguments)
    return vasp_compute_task_audit_local(arguments)


def vasp_compute_task_audit_batch(arguments: JsonDict, directories: list[str]) -> JsonDict:
    root = Path(arguments["workdir"]).resolve()
    rows = []
    for name in directories:
        try:
            directory = (root / name).resolve()
            if not directory.is_relative_to(root) or not directory.is_dir():
                raise ValueError("audit_task_directory_required_under_workdir")
            result = vasp_compute_task_audit_local({**arguments, "workdir": str(directory)})
            rows.append({
                "requested_directory": name, "workdir": str(directory), "status": result["status"],
                "task_family": result["task_family"], "findings": result["findings"],
                "vibration": result["sections"].get("vibration"),
            })
        except (OSError, ValueError) as exc:
            rows.append({"requested_directory": name, "status": "unavailable", "reason": str(exc)})
    return {"status": "observed", "workdir": str(root), "tasks": rows}


def vasp_compute_task_audit_local(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    metadata = read_vasp_metadata(workdir, arguments.get("metadata_path"))
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "static")
    )
    stage = str(arguments.get("stage") or metadata.get("stage") or "acceptance")
    preflight_mode = (
        stage.lower() == "preflight" or str(arguments.get("mode") or "").lower() == "preflight"
    )
    profile = (
        optional_string(arguments.get("profile"))
        or optional_string(metadata.get("profile") or metadata.get("method_profile"))
        or infer_profile_from_runbook_argument(arguments.get("runbook"), workdir)
    )
    monitor_state = vasp_audit_is_monitor_state(arguments, workdir, stage)
    readiness = vasp_task_readiness_audit(
        {
            "workdir": str(workdir),
            "task_family": family,
            "stage": stage,
            "runbook": arguments.get("runbook"),
            "metadata_path": arguments.get("metadata_path"),
            "site_spec": arguments.get("site_spec") or {},
        }
    )
    if preflight_mode:
        readiness = filter_preflight_acceptance_only_findings(readiness)
    if monitor_state:
        readiness = downgrade_running_readiness_findings(readiness)
        family_acceptance = vasp_running_family_status(workdir, family, readiness)
    elif preflight_mode:
        family_check = vasp_task_family_check(
            {
                "workdir": str(workdir),
                "task_family": family,
                "mode": "preflight",
                "remote_file_metadata": arguments.get("remote_file_metadata"),
            }
        )
        family_acceptance = {
            "status": family_check["status"],
            "workdir": str(workdir),
            "task_family": family,
            "mode": "preflight",
            "family_check": family_check,
            "task_readiness_audit": readiness,
            "blockers": list(family_check.get("blockers") or []),
            "warnings": list(family_check.get("warnings") or []),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
        if readiness.get("status") in {"BLOCK", "FAIL"}:
            family_acceptance["blockers"].append("task_readiness_audit_blocked")
    else:
        family_acceptance = vasp_acceptance_by_family(
            {
                "workdir": str(workdir),
                "task_family": family,
                "runbook": arguments.get("runbook"),
                "profile": profile,
                "remote_file_metadata": arguments.get("remote_file_metadata"),
            }
        )
    vibration = None if preflight_mode else observed_vibration_subdirectory(workdir)
    if not preflight_mode and vibration is None and (snapshot := arguments.get("vibration_snapshot")):
        metadata = snapshot.get("file_metadata", {})
        if any(item.get("exists") for item in metadata.values()):
            vibration = {
                "status": "REVIEW",
                "observation": "insufficient_evidence",
                "reason": "vib_outcar_not_materialized",
            }
        elif snapshot.get("status") not in {"completed", "fixture"} and (
            snapshot.get("failure_class") != "remote_required_workdir_missing"
        ):
            vibration = {
                "status": "REVIEW", "observation": "insufficient_evidence",
                "reason": snapshot.get("failure_class") or "vib_snapshot_failed",
            }
    postprocess = build_postprocess_route(workdir, family)
    dag = vasp_task_dependency_dag_check(
        {**arguments, "workdir": str(workdir), "task_family": family, "stage": stage}
    )
    cost = vasp_cost_queue_strategy(
        {
            "workdir": str(workdir),
            "task_family": family,
            "resources": normalize_vasp_resource_hints(arguments),
            "atom_count": arguments.get("atom_count"),
            "kpoints": explicit_kpoints_mesh(arguments),
        }
    )
    canonical = vasp_canonical_directory_check(
        {
            "workdir": str(workdir),
            "campaign_root": arguments.get("campaign_root") or str(workdir.parent),
            "logical_task_id": arguments.get("logical_task_id")
            or metadata.get("logical_task_id")
            or metadata.get("task_id")
            or workdir.name,
            "metadata_path": arguments.get("metadata_path"),
            "naming_policy": arguments.get("naming_policy"),
        }
    )
    structure_preflight = build_structure_preflight_section(workdir, arguments)
    provenance = build_provenance_summary(workdir, metadata, readiness)
    sections = {
        "structure": readiness_section_status(readiness, "structure_format"),
        "vasp": {
            "status": family_acceptance_to_risk(family_acceptance),
            "blockers": family_acceptance.get("blockers", []),
            "parser": family_acceptance.get("parser_result", {}).get("status"),
        },
        "remote": readiness_section_status(readiness, "slurm_submit"),
        "postprocess": {
            "status": postprocess_status_to_risk(postprocess),
            "steps": postprocess.get("steps", []),
        },
        "provenance": provenance,
        "dependency_dag": {"status": dag["status"], "findings": dag["findings"]},
        "cost_queue": {
            "status": "REVIEW"
            if cost["queue_strategy"]["requires_manual_budget_review"]
            else "PASS",
            "priority_class": cost["queue_strategy"]["priority_class"],
            "cost_score": cost["cost_score"],
        },
        "canonical_directory": {
            "status": canonical["status"],
            "findings": canonical["findings"],
        },
    }
    if structure_preflight is not None:
        structure_preflight_status = structure_preflight_audit_status(structure_preflight)
        sections["structure_preflight"] = {
            "status": structure_preflight_status,
            "problems": structure_preflight.get("problems", []),
            "warnings": structure_preflight.get("warnings", []),
        }
    if vibration is not None:
        sections["vibration"] = vibration
    findings = collect_compute_audit_findings(readiness, dag, canonical, provenance)
    if structure_preflight and structure_preflight.get("status") != "ok":
        structure_preflight_risk = structure_preflight_audit_status(structure_preflight)
        for problem in structure_preflight.get("problems", []):
            findings.append(
                {
                    "category": "structure_preflight",
                    "code": f"structure_preflight.{problem}",
                    "risk": structure_preflight_risk,
                    "actual": problem,
                    "expected": "adsorption structure passes preflight constraints",
                    "impact": "VASP task acceptance cannot rely on a failed structure preflight.",
                }
            )
    if monitor_state:
        findings = downgrade_running_compute_audit_findings(findings)
    findings = normalize_compute_audit_findings(findings)
    status = highest_audit_risk([section.get("status", "PASS") for section in sections.values()])
    return {
        "status": status,
        "risk_level": status,
        "workdir": str(workdir),
        "task_family": family,
        "stage": stage,
        "profile": profile,
        "sections": sections,
        "findings": findings,
        "structure": {
            "readiness_section": sections["structure"],
            "preflight": structure_preflight,
        },
        "vasp": family_acceptance,
        "remote": sections["remote"],
        "postprocess": postprocess,
        "provenance_summary": provenance,
        "dependency_dag": dag,
        "cost_queue": cost,
        "canonical_directory": canonical,
        "recommended_actions": recommended_compute_audit_actions(
            sections, findings, stage="running" if monitor_state else stage, family=family
        ),
        "can_promote_to_success": False,
    }


def vasp_compute_task_audit_remote(arguments: JsonDict) -> JsonDict:
    preflight = any(str(arguments.get(key) or "").lower() == "preflight" for key in ("stage", "mode"))
    return vasp_remote_audit.run_remote_compute_task_audit(
        {**arguments, "include_vibration_snapshot": not preflight},
        local_audit=vasp_compute_task_audit_local,
        read_metadata=read_vasp_metadata,
        collect_dependencies=collect_task_dependencies,
        slugify=slugify_logical_task_id,
    )


def observed_vibration_subdirectory(workdir: Path) -> JsonDict | None:
    directory = workdir / "vib"
    if not directory.is_dir() or not directory.resolve().is_relative_to(workdir):
        return None
    outcar = find_frequency_outcar(
        workdir, ("vib/OUTCAR", "vib/OUTCAR-", "vib/OUTCAR.tail", "vib/OUTCAR-.tail"),
    )
    if outcar is None:
        return {"status": "REVIEW", "observation": "insufficient_evidence", "reason": "vib_outcar_missing"}
    return observe_frequency_outcar(outcar)


def find_frequency_outcar(workdir: Path, names: tuple[str, ...]) -> Path | None:
    for name in names:
        path = (workdir / name).resolve()
        if path.is_relative_to(workdir) and path.is_file() and path.stat().st_size:
            return path
    return None


def observe_frequency_outcar(outcar: Path) -> JsonDict:
    summary = stream_outcar_summary(outcar, 2_000_000)
    count = summary.get("frequency_mode_count", 0)
    imaginary = summary.get("frequency_imaginary_mode_count", 0)
    tail_only = outcar.name.endswith(".tail")
    complete = bool(summary.get("completed") and not summary.get("truncated") and not tail_only)
    return {
        "status": "REVIEW" if imaginary or not count or not complete else "PASS",
        "observation": ("imaginary_modes_observed" if imaginary else
                        "no_imaginary_modes_observed" if count else "insufficient_evidence"),
        "source": str(outcar),
        "source_name": outcar.name.removesuffix(".tail"),
        "tail_only": tail_only,
        "observed_mode_count": count,
        "completed": complete,
        "imaginary_mode_count": imaginary,
        "imaginary_modes_cm1": summary.get("frequency_imaginary_modes_cm1", []),
    }


def vasp_audit_is_monitor_state(arguments: JsonDict, workdir: Path, stage: str) -> bool:
    scheduler_state = str(arguments.get("scheduler_state") or arguments.get("job_state") or "")
    if scheduler_state.upper() in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}:
        return True
    if stage.lower() in {"running", "pending", "monitor"}:
        return True
    if stage.lower() == "relax":
        return vasp_relax_has_incomplete_progress(workdir)
    return False


def vasp_relax_has_incomplete_progress(workdir: Path) -> bool:
    outcar_candidates = [workdir / "OUTCAR", workdir / "OUTCAR.tail"]
    oszicar_candidates = [workdir / "OSZICAR", workdir / "OSZICAR.tail"]
    has_progress = any(path.exists() and path.stat().st_size > 0 for path in oszicar_candidates)
    has_outcar = any(path.exists() and path.stat().st_size > 0 for path in outcar_candidates)
    if not has_progress and not has_outcar:
        return False
    tail_text = "\n".join(
        path.read_text(encoding="utf-8", errors="replace")
        for path in outcar_candidates
        if path.exists()
    ).lower()
    if "general timing and accounting informations for this job" in tail_text:
        return False
    if "reached required accuracy" in tail_text:
        return False
    err_path = workdir / "vasp.err"
    return not (err_path.exists() and parse_vasp_stderr(err_path).get("markers"))


def downgrade_running_readiness_findings(readiness: JsonDict) -> JsonDict:
    adjusted = dict(readiness)
    findings = []
    for finding in readiness.get("findings", []):
        row = dict(finding)
        check_id = str(row.get("check_id") or "")
        if check_id in {
            "structure.contcar.missing",
            "structure.contcar.unparseable",
            "relax.outcar_not_completed",
            "relax.required_accuracy_missing",
            "relax.contcar_unusable",
        } and row.get("risk") in {"BLOCK", "FAIL"}:
            row["risk"] = "RUNNING"
            row["finding_class"] = "running_incomplete_artifact"
            row["impact"] = (
                "Artifact is incomplete while scheduler/run evidence indicates monitoring state."
            )
        findings.append(row)
    adjusted["findings"] = findings
    sections = {}
    for section_id, section in (readiness.get("sections") or {}).items():
        section_copy = dict(section)
        section_findings = [
            finding for finding in findings if str(finding.get("section") or "") == section_id
        ]
        if section_findings:
            section_copy["status"] = highest_audit_risk(
                [str(finding.get("risk") or "PASS") for finding in section_findings]
            )
            section_copy["finding_count"] = len(section_findings)
            section_copy["check_ids"] = [
                str(finding.get("check_id") or "") for finding in section_findings
            ]
        elif (
            section_id in {"relax_acceptance", "static_acceptance"}
            and str(section_copy.get("status") or "PASS") == "PASS"
        ):
            section_copy["status"] = "RUNNING"
        sections[section_id] = section_copy
    adjusted["sections"] = sections
    adjusted["status"] = highest_audit_risk(
        [str(section.get("status") or "PASS") for section in sections.values()]
    )
    adjusted["risk_level"] = adjusted["status"]
    return adjusted


def downgrade_running_compute_audit_findings(findings: list[JsonDict]) -> list[JsonDict]:
    allowed_running_check_ids = {
        "directory.missing_input.OUTCAR",
        "directory.missing_input.OSZICAR",
        "directory.missing_input.CONTCAR",
        "structure.contcar.missing",
        "structure.contcar.unparseable",
        "relax.outcar_not_completed",
        "relax.required_accuracy_missing",
        "relax.contcar_unusable",
        "static.outcar_not_completed",
        "static.toten_missing",
        "structure.contcar_symbol_order_changed",
        "incar.relax_nsw_not_positive",
    }
    adjusted: list[JsonDict] = []
    for finding in findings:
        row = dict(finding)
        check_id = str(row.get("check_id") or row.get("code") or "")
        if row.get("risk") in {"BLOCK", "FAIL"} and check_id in allowed_running_check_ids:
            row["risk"] = "REVIEW"
            row["finding_class"] = "running_incomplete_artifact"
            row["impact"] = (
                "Artifact is incomplete while scheduler/run evidence indicates monitoring state."
            )
        adjusted.append(row)
    return adjusted


def vasp_running_family_status(workdir: Path, family: str, readiness: JsonDict) -> JsonDict:
    diagnosis = vasp_diagnose_convergence({"workdir": str(workdir)})
    blockers = running_readiness_blockers(readiness)
    status = "running"
    if diagnosis.get("failure_class") in {"stderr_runtime_error", "runtime_error_marker"}:
        status = "failed"
        blockers.append(diagnosis.get("failure_class"))
    elif blockers:
        status = "blocked"
    return {
        "status": status,
        "workdir": str(workdir),
        "task_family": family,
        "family_check": {"status": status, "blockers": blockers, "warnings": []},
        "parser_result": diagnosis,
        "postprocess_route": build_postprocess_route(workdir, family),
        "task_readiness_audit": readiness,
        "blockers": sorted(set(str(blocker) for blocker in blockers if blocker)),
    }


def running_readiness_blockers(readiness: JsonDict) -> list[str]:
    blockers: list[str] = []
    allowed_running_check_ids = {
        "directory.missing_output.OUTCAR",
        "directory.missing_output.OSZICAR",
        "directory.missing_output.CONTCAR",
        "structure.contcar.missing",
        "structure.contcar.unparseable",
        "relax.outcar_not_completed",
        "relax.required_accuracy_missing",
        "relax.contcar_unusable",
        "static.outcar_not_completed",
        "static.toten_missing",
    }
    for finding in readiness.get("findings", []):
        if finding.get("risk") not in {"BLOCK", "FAIL"}:
            continue
        check_id = str(finding.get("check_id") or "")
        if check_id in allowed_running_check_ids:
            continue
        blockers.append(check_id)
    return blockers


def build_structure_preflight_section(workdir: Path, arguments: JsonDict) -> JsonDict | None:
    family = normalize_task_family(
        str(arguments.get("task_family") or arguments.get("stage") or "")
    )
    force_structure_preflight = family in STRUCTURE_PACKAGE_REQUIRED_FAMILIES
    if not arguments.get("structure_preflight") and not force_structure_preflight:
        return None
    model_type = normalize_vasp_structure_model_type(arguments, workdir)
    structure_path, structure_source, warnings = select_structure_preflight_path(workdir)
    if structure_path is None:
        return {
            "status": "invalid",
            "structure_path": str(workdir / "CONTCAR"),
            "problems": ["structure_file_missing"],
            "warnings": warnings,
        }
    if family not in STRUCTURE_PACKAGE_REQUIRED_FAMILIES and model_type in {
        "parent",
        "interface",
        "bulk",
    }:
        return {
            "status": "review",
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "model_type": model_type,
            "adsorption_rules_applied": False,
            "problems": [],
            "warnings": [*warnings, "adsorption_preflight_skipped_for_non_adsorption_model"],
        }
    structure_module = importlib.import_module("servers.structure")
    if family != "adsorption":
        potcar_path = workdir / "POTCAR"
        task_family_args: JsonDict = {
            "task_family": family,
            "structure_path": str(structure_path),
        }
        if potcar_path.exists():
            task_family_args["potcar_path"] = str(potcar_path)
        result = structure_module.structure_scientific_preflight_by_task_family(task_family_args)
        preflight = summary_dict(result.get("preflight"))
        return {
            "status": result.get("status") or preflight.get("status") or "invalid",
            "task_family": family,
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "adsorption_rules_applied": False,
            "problems": list(preflight.get("problems") or []),
            "warnings": [*warnings, *list(preflight.get("warnings") or [])],
            "preflight": preflight,
        }
    adsorbate_indices = arguments.get("adsorbate_indices")
    if not adsorbate_indices:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "problems": ["adsorbate_indices_required"],
            "warnings": warnings,
        }
    preflight_args: JsonDict = {
        "structure_path": str(structure_path),
        "adsorbate_indices": adsorbate_indices,
        "slab_indices": arguments.get("slab_indices") or [],
        "min_adsorbate_height": arguments.get("min_adsorbate_height"),
        "min_adsorbate_slab_distance": arguments.get("min_adsorbate_slab_distance"),
        "min_lateral_image_distance": arguments.get("min_lateral_image_distance"),
        "min_vacuum_thickness": arguments.get("min_vacuum_thickness"),
        "require_selective_dynamics": arguments.get("require_selective_dynamics"),
        "fixed_layer_indices": arguments.get("fixed_layer_indices") or [],
        "adsorbate_bond_pairs": arguments.get("adsorbate_bond_pairs"),
    }
    potcar_path = workdir / "POTCAR"
    if potcar_path.exists():
        preflight_args["potcar_path"] = str(potcar_path)
    try:
        result = structure_module.structure_adsorption_preflight(preflight_args)
    except ValueError as exc:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "structure_source": structure_source,
            "problems": ["structure_parse_failed"],
            "warnings": [*warnings, str(exc)],
        }
    result["structure_source"] = structure_source
    result["warnings"] = [*warnings, *result.get("warnings", [])]
    return result


def structure_preflight_audit_status(preflight: JsonDict) -> str:
    status = str(preflight.get("status") or "").lower()
    if status == "ok":
        return "PASS"
    if status == "review":
        return "REVIEW"
    return "BLOCK"


def normalize_vasp_structure_model_type(arguments: JsonDict, workdir: Path) -> str:
    raw = str(arguments.get("model_type") or arguments.get("task_family") or "").strip().lower()
    normalized = re.sub(r"[^a-z0-9]+", "_", raw).strip("_")
    aliases = {
        "relax": "parent",
        "parent_relax": "parent",
        "interface_parent": "parent",
        "parent_interface": "parent",
        "bulk_relax": "bulk",
        "heterostructure": "interface",
        "ads": "adsorption",
    }
    if normalized:
        return aliases.get(normalized, normalized)
    path_text = str(workdir).lower()
    if any(token in path_text for token in ["ads", "adsorption", "slab"]):
        return "adsorption"
    if any(token in path_text for token in ["parent", "bulk", "interface"]):
        return "parent"
    return "unknown"


def select_structure_preflight_path(workdir: Path) -> tuple[Path | None, str | None, list[str]]:
    warnings: list[str] = []
    contcar = workdir / "CONTCAR"
    poscar = workdir / "POSCAR"
    if is_parseable_poscar_file(contcar):
        return contcar, "CONTCAR", warnings
    if contcar.exists():
        warnings.append("contcar_unusable_fell_back_to_poscar")
    if is_parseable_poscar_file(poscar):
        return poscar, "POSCAR", warnings
    return None, None, warnings


def is_parseable_poscar_file(path: Path) -> bool:
    if not path.exists() or not path.is_file() or path.stat().st_size <= 0:
        return False
    try:
        parse_poscar_summary(path)
    except (ValueError, OSError):
        return False
    return True


def classify_vasp_campaign(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    if is_remote_backend(backend):
        return classify_vasp_campaign_remote(arguments)
    return classify_vasp_campaign_local(arguments)


def classify_vasp_campaign_local(arguments: JsonDict) -> JsonDict:
    task_dirs = resolve_campaign_task_dirs(arguments)
    finish_policy = dict(arguments.get("finish_policy") or {})
    tasks = [classify_vasp_task_dir(path, finish_policy) for path in task_dirs]
    return {
        "status": "ok",
        "backend": "local",
        "project_root": optional_string(arguments.get("project_root")),
        "manifest_path": optional_string(arguments.get("manifest_path")),
        "count": len(tasks),
        "summary": summarize_vasp_campaign_tasks(tasks),
        "tasks": tasks,
        "finish_policy": finish_policy,
    }


def classify_vasp_campaign_dag(arguments: JsonDict) -> JsonDict:
    campaign = classify_vasp_campaign(arguments)
    stage_rules = normalize_vasp_stage_rules(
        arguments.get("stage_rules"),
        include_defaults=bool(arguments.get("include_default_derived_stages")),
    )
    finish_policy = dict(arguments.get("finish_policy") or {})
    backend = str(campaign.get("backend") or resolve_vasp_backend(arguments))
    target = normalize_remote_target(
        optional_string(campaign.get("target") or arguments.get("target"))
    )
    tasks = []
    summary = empty_vasp_stage_summary()
    for task in campaign.get("tasks", []):
        main_workdir = str(task.get("source_workdir") or task.get("workdir") or "")
        main_classify_workdir = str(task.get("snapshot_workdir") or task.get("workdir") or "")
        main_family = normalize_task_family(str(task.get("task_family") or "relax"))
        main_stage = build_vasp_stage_record(
            stage=canonical_main_stage_for_family(main_family),
            workdir=main_workdir,
            task_family=main_family,
            state=str(task.get("state") or "unknown"),
            parent_stage=None,
            task_payload=task,
            finish_policy=finish_policy,
        )
        stages = [main_stage]
        for rule in stage_rules:
            stage_workdir = join_remote_or_local_path(main_workdir, str(rule["path"]))
            stage_classify_workdir = join_remote_or_local_path(
                main_classify_workdir, str(rule["path"])
            )
            stage_payload = classify_vasp_stage_path(
                stage_classify_workdir,
                task_family=str(rule["task_family"]),
                finish_policy=finish_policy,
                scheduler_jobs=list(campaign.get("scheduler_jobs") or []),
                display_workdir=stage_workdir,
                backend=backend,
                target=target,
                remote_fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
                remote_max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            )
            stages.append(
                build_vasp_stage_record(
                    stage=str(rule["stage"]),
                    workdir=stage_workdir,
                    task_family=str(rule["task_family"]),
                    state=str(stage_payload["state"]),
                    parent_stage=optional_string(rule.get("parent_stage")) or "relax",
                    task_payload=stage_payload,
                    finish_policy=finish_policy,
                )
            )
        for stage in stages:
            summary[stage["state"]] = summary.get(stage["state"], 0) + 1
        tasks.append(
            {
                "name": task.get("name"),
                "workdir": main_workdir,
                "task_family": task.get("task_family"),
                "state": task.get("state"),
                "stages": stages,
            }
        )
    return {
        "status": "ok",
        "backend": campaign.get("backend", "local"),
        "target": campaign.get("target"),
        "project_root": campaign.get("project_root") or campaign.get("source_project_root"),
        "manifest_path": campaign.get("manifest_path") or campaign.get("source_manifest_path"),
        "stage_rules": stage_rules,
        "summary": summary,
        "tasks": tasks,
        "scheduler_jobs": campaign.get("scheduler_jobs", []),
        "can_promote_to_success": False,
    }


def normalize_vasp_stage_rules(
    raw_rules: object, *, include_defaults: bool = False
) -> list[JsonDict]:
    if isinstance(raw_rules, list) and raw_rules:
        rules = []
        for raw in raw_rules:
            if not isinstance(raw, dict):
                continue
            stage = str(raw.get("stage") or raw.get("name") or "").strip()
            if not stage:
                continue
            rules.append(
                {
                    "stage": stage,
                    "path": str(raw.get("path") or stage),
                    "task_family": normalize_task_family(str(raw.get("task_family") or stage)),
                    "parent_stage": optional_string(raw.get("parent_stage")),
                }
            )
        return rules
    if not include_defaults:
        return []
    return [
        {"stage": "static", "path": "static", "task_family": "static", "parent_stage": "relax"},
        {"stage": "dos", "path": "dos", "task_family": "dos_band", "parent_stage": "static"},
        {"stage": "bader", "path": "bader", "task_family": "charge_post", "parent_stage": "static"},
        {"stage": "phonon", "path": "phonon", "task_family": "phonon", "parent_stage": "relax"},
    ]


def canonical_main_stage_for_family(family: str) -> str:
    normalized = normalize_task_family(family)
    if normalized in {
        "static",
        "neb",
        "dos_band",
        "phonon",
        "aimd",
        "soc_magnetism",
        "defect",
        "hybrid",
        "elastic_eos",
        "restart",
        "charge_post",
    }:
        return normalized
    return "relax"


def empty_vasp_stage_summary() -> JsonDict:
    return {
        state: 0
        for state in [
            "missing",
            "ready",
            "running",
            "pending",
            "finished",
            "continuable",
            "failed",
            "blocked",
        ]
    }


def classify_vasp_stage_path(
    workdir: str,
    *,
    task_family: str,
    finish_policy: JsonDict,
    scheduler_jobs: list[JsonDict],
    display_workdir: str | None = None,
    backend: str = "local",
    target: str | None = None,
    remote_fixture_mode: str | None = None,
    remote_max_file_bytes: int = 2_000_000,
) -> JsonDict:
    source_workdir = display_workdir or workdir
    match = matching_scheduler_job(
        {"workdir": source_workdir, "source_workdir": source_workdir}, scheduler_jobs
    )
    scheduler_state = None
    if match:
        state = str(match.get("state") or "").upper()
        if state in {"RUNNING", "R"}:
            scheduler_state = "running"
        elif state in {"PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            scheduler_state = "pending"

    should_snapshot_remote_stage = is_remote_backend(backend) and (
        is_absolute_remote_path(source_workdir) or remote_fixture_mode == "local_snapshot"
    )
    if should_snapshot_remote_stage:
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target or normalize_remote_target(None),
            fixture_mode=remote_fixture_mode,
            max_file_bytes=remote_max_file_bytes,
            prefix="chem_compute_vasp_stage_",
        )
        if snapshot.get("status") == "ok":
            local_payload = classify_vasp_stage_path(
                str(snapshot["local_workdir"]),
                task_family=task_family,
                finish_policy=finish_policy,
                scheduler_jobs=scheduler_jobs,
                display_workdir=source_workdir,
                backend="local",
            )
            local_payload["workdir"] = source_workdir
            local_payload["source_workdir"] = source_workdir
            local_payload["snapshot_workdir"] = str(snapshot["local_workdir"])
            remote_files = list(snapshot.get("files") or [])
            remote_file_metadata = {
                str(item.get("name")): dict(item)
                for item in remote_files
                if isinstance(item, dict) and item.get("name")
            }
            local_payload["remote_files"] = remote_files
            merge_remote_file_metadata_into_task(local_payload, remote_files)
            if local_payload.get("state") == "not_started" and vasp_stage_inputs_ready(
                Path(str(snapshot["local_workdir"])),
                task_family,
                remote_file_metadata=remote_file_metadata,
            ):
                local_payload["state"] = "ready"
            local_payload["remote"] = {
                "status": snapshot.get("status"),
                "execution": snapshot.get("execution", {}),
            }
            if scheduler_state and local_payload.get("state") not in {"blocked", "failed"}:
                local_payload["state"] = scheduler_state
                local_payload["scheduler_state"] = scheduler_state
                local_payload["scheduler_job"] = match
            return local_payload
        return {
            "workdir": source_workdir,
            "source_workdir": source_workdir,
            "task_family": task_family,
            "state": scheduler_state or "missing",
            "files": {},
            "scheduler_job": match,
            "scheduler_state": scheduler_state,
            "remote": {
                "status": snapshot.get("status"),
                "execution": snapshot.get("execution", {}),
            },
        }
    path = Path(workdir)
    if not path.exists():
        return {
            "workdir": source_workdir,
            "task_family": task_family,
            "state": scheduler_state or "missing",
            "files": {},
            "scheduler_job": match,
            "scheduler_state": scheduler_state,
        }
    task = classify_vasp_task_dir(path, finish_policy)
    task["task_family"] = task_family
    fatal_failure = fatal_vasp_stage_failure(path)
    if fatal_failure["failure_family"] not in {"unknown", "none"}:
        task["state"] = "blocked" if fatal_failure["severity"] == "BLOCK" else "failed"
    elif scheduler_state:
        task["state"] = scheduler_state
    if task["state"] == "not_started" and vasp_stage_inputs_ready(path, task_family):
        task["state"] = "ready"
    task["workdir"] = source_workdir
    if source_workdir != str(path):
        task["snapshot_workdir"] = str(path)
    task["scheduler_job"] = match
    task["scheduler_state"] = scheduler_state
    return task


def vasp_stage_inputs_ready(
    workdir: Path,
    task_family: str,
    *,
    remote_file_metadata: object | None = None,
) -> bool:
    metadata = remote_file_metadata if isinstance(remote_file_metadata, dict) else {}
    if not all(
        vasp_snapshot_input_present(workdir, metadata, name)
        for name in ["INCAR", "POSCAR", "POTCAR", "KPOINTS"]
    ):
        return False
    if not (workdir / "POTCAR").exists():
        poscar_summary = parse_poscar_summary(workdir / "POSCAR")
        potcar_symbols = parse_potcar_symbols(workdir / "POTCAR.symbols")
        if not potcar_symbols["symbols"] or potcar_symbols["symbols"] != poscar_summary["symbols"]:
            return False
    return (
        vasp_family_result(
            workdir,
            task_family,
            "preflight",
            remote_file_metadata=remote_file_metadata,
        )["status"]
        == "ok"
    )


def vasp_snapshot_input_present(workdir: Path, metadata: JsonDict, name: str) -> bool:
    path = workdir / name
    if path.exists() and path.is_file() and path.stat().st_size > 0:
        return True
    item = metadata.get(name)
    return bool(
        isinstance(item, dict)
        and item.get("exists")
        and isinstance(item.get("size"), int)
        and item["size"] > 0
    )


def build_vasp_stage_record(
    *,
    stage: str,
    workdir: str,
    task_family: str,
    state: str,
    parent_stage: str | None,
    task_payload: JsonDict,
    finish_policy: JsonDict,
) -> JsonDict:
    normalized_state = "failed" if state == "failed" else state
    failure = None
    if normalized_state in {"blocked", "failed"}:
        failure = (
            fatal_vasp_stage_failure(Path(workdir))
            if not is_absolute_remote_path(workdir)
            else {"failure_family": "unknown"}
        )
    next_action = next_vasp_stage_action(normalized_state)
    return {
        "stage": stage,
        "workdir": workdir,
        "task_family": normalize_task_family(task_family),
        "state": normalized_state,
        "parent_stage": parent_stage,
        "next_action": next_action,
        "failure": failure,
        "metrics": task_payload.get("metrics", {}),
        "scheduler_state": task_payload.get("scheduler_state"),
        "finish_policy": finish_policy,
    }


def next_vasp_stage_action(state: str) -> str:
    return {
        "missing": "create_inputs",
        "ready": "submit",
        "running": "monitor",
        "pending": "monitor_queue",
        "finished": "advance_downstream",
        "continuable": "prepare_restart",
        "failed": "diagnose_failure",
        "blocked": "manual_or_recovery_review",
    }.get(state, "review")


def classify_vasp_campaign_remote(arguments: JsonDict) -> JsonDict:
    import tempfile

    target = normalize_remote_target(optional_string(arguments.get("target")))
    snapshot_parent = Path(tempfile.mkdtemp(prefix="chem_compute_vasp_campaign_")).resolve()
    remote_task_dirs = resolve_remote_campaign_task_dirs(arguments, snapshot_parent, target)
    if optional_string(arguments.get("remote_fixture_mode")) != "local_snapshot" and all(
        not Path(str(remote_workdir)).exists() for remote_workdir in remote_task_dirs
    ):
        result = classify_vasp_campaign_remote_fast(arguments, target, remote_task_dirs)
        result["snapshot_root"] = str(snapshot_parent)
        return result
    task_arguments = dict(arguments)
    task_arguments["task_dirs"] = []
    task_arguments.pop("manifest_path", None)
    task_arguments.pop("project_root", None)
    snapshots: list[JsonDict] = []
    for remote_workdir in remote_task_dirs:
        snapshot_root = snapshot_parent / safe_snapshot_dir_name(remote_path_name(remote_workdir))
        snapshot = vasp_remote_audit.snapshot_remote_vasp_workdir(
            source_workdir=remote_workdir,
            snapshot_root=snapshot_root,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            read_metadata=read_vasp_metadata,
            collect_dependencies=collect_task_dependencies,
            arguments={},
        )
        snapshots.append(snapshot)
        task_arguments["task_dirs"].append(str(snapshot["local_workdir"]))
    result = classify_vasp_campaign_local(task_arguments)
    for task, source_workdir, snapshot in zip(
        result["tasks"], remote_task_dirs, snapshots, strict=False
    ):
        task["source_workdir"] = source_workdir
        task["snapshot_workdir"] = str(snapshot["local_workdir"])
        task["workdir"] = source_workdir
        task["remote_files"] = snapshot.get("files", [])
        merge_remote_file_metadata_into_task(task, snapshot.get("files", []))
    scheduler_jobs = remote_squeue_jobs_for_campaign(arguments, target)
    if scheduler_jobs:
        apply_scheduler_state_to_campaign_tasks(
            result["tasks"],
            scheduler_jobs,
            add_scheduler_only_tasks=bool(arguments.get("include_scheduler_state")),
        )
        result["summary"] = summarize_vasp_campaign_tasks(result["tasks"])
    result["backend"] = "remote"
    result["target"] = target
    result["source_manifest_path"] = optional_string(arguments.get("manifest_path"))
    result["source_project_root"] = optional_string(arguments.get("project_root"))
    result["snapshot_root"] = str(snapshot_parent)
    result["scheduler_jobs"] = scheduler_jobs
    return result


def classify_vasp_campaign_remote_fast(
    arguments: JsonDict, target: str, remote_task_dirs: list[str]
) -> JsonDict:
    finish_policy = dict(arguments.get("finish_policy") or {})
    tasks = fetch_remote_campaign_task_summaries(
        target,
        remote_task_dirs,
        int(arguments.get("scheduler_timeout_seconds") or 30),
        finish_policy,
    )
    scheduler_jobs = remote_squeue_jobs_for_campaign(arguments, target)
    if scheduler_jobs:
        apply_scheduler_state_to_campaign_tasks(
            tasks,
            scheduler_jobs,
            add_scheduler_only_tasks=bool(arguments.get("include_scheduler_state")),
        )
    return {
        "status": "ok",
        "backend": "remote",
        "target": target,
        "source_manifest_path": optional_string(arguments.get("manifest_path")),
        "source_project_root": optional_string(arguments.get("project_root")),
        "summary": summarize_vasp_campaign_tasks(tasks),
        "tasks": tasks,
        "finish_policy": finish_policy,
        "scheduler_jobs": scheduler_jobs,
        "remote_summary_mode": "batch_tail",
    }


REMOTE_CAMPAIGN_SUMMARY_BATCH_SIZE = 8


def fetch_remote_campaign_task_summaries(
    target: str,
    remote_task_dirs: list[str],
    timeout_seconds: int,
    finish_policy: JsonDict,
) -> list[JsonDict]:
    if not remote_task_dirs:
        return []
    tasks: list[JsonDict] = []
    for batch in chunked(remote_task_dirs, REMOTE_CAMPAIGN_SUMMARY_BATCH_SIZE):
        tasks.extend(
            fetch_remote_campaign_task_summary_batch(target, batch, timeout_seconds, finish_policy)
        )
    return tasks


def fetch_remote_campaign_task_summary_batch(
    target: str,
    remote_task_dirs: list[str],
    timeout_seconds: int,
    finish_policy: JsonDict,
) -> list[JsonDict]:
    requested_dirs = list(dict.fromkeys(remote_task_dirs))
    command = build_remote_campaign_summary_script(requested_dirs)
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=max(timeout_seconds, 30),
        tool_id="remote-vasp-campaign-summary",
        side_effect_level="P3_remote_read",
    )
    if result.get("status") != "completed":
        return [
            remote_campaign_summary_error_task(
                path, result.get("stderr") or result.get("error_class")
            )
            for path in remote_task_dirs
        ]
    rows_by_path: dict[str, list[JsonDict]] = {}
    requested = set(requested_dirs)
    for line in str(result.get("stdout") or "").splitlines():
        if not line.strip().startswith("{"):
            continue
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        path = row.get("workdir") if isinstance(row, dict) else None
        if isinstance(path, str) and path in requested:
            rows_by_path.setdefault(path, []).append(row)
    tasks = []
    for path in remote_task_dirs:
        rows = rows_by_path.get(path, [])
        if not rows:
            tasks.append(remote_campaign_summary_error_task(path, "remote_summary_missing_row"))
            continue
        if len(rows) != 1:
            tasks.append(remote_campaign_summary_error_task(path, "remote_summary_duplicate_row"))
            continue
        try:
            if not remote_campaign_summary_row_is_valid(rows[0]):
                raise ValueError("remote_summary_invalid_row")
            task = classify_remote_campaign_summary(rows[0], finish_policy)
        except (AttributeError, TypeError, ValueError, OverflowError, RecursionError):
            task = remote_campaign_summary_error_task(path, "remote_summary_invalid_row")
        tasks.append(task)
    return tasks


def remote_campaign_summary_row_is_valid(row: JsonDict) -> bool:
    """Reject malformed consumed fields without coercing them into success evidence."""
    object_fields = ("files", "outcar_summary", "stderr_summary", "metrics", "family_inputs")
    if any(key in row and not isinstance(row[key], dict) for key in object_fields):
        return False
    for key in (
        "name",
        "outcar_tail",
        "oszicar_tail",
        "stderr_tail",
        "outcar_static_events",
        "outcar_tail_sha256",
        "family_error",
    ):
        if row.get(key) is not None and not isinstance(row[key], str):
            return False
    for info in row.get("files", {}).values():
        if not isinstance(info, dict):
            return False
        if "exists" in info and type(info["exists"]) is not bool:
            return False
        size = info.get("size")
        if size is not None and (type(size) is not int or size < 0):
            return False
    summary = row.get("outcar_summary", {})
    if any(
        key in summary and type(summary[key]) is not bool
        for key in ("completed", "reached_required_accuracy", "nelm_reached")
    ):
        return False
    for mapping, key in ((summary, "error_markers"), (row.get("stderr_summary", {}), "markers")):
        if key in mapping and (
            not isinstance(mapping[key], list)
            or not all(isinstance(marker, str) for marker in mapping[key])
        ):
            return False
    family_inputs = row.get("family_inputs", {})
    if "metadata" in family_inputs and not isinstance(family_inputs["metadata"], dict):
        return False
    if "incar_text" in family_inputs and not isinstance(family_inputs["incar_text"], str):
        return False
    metrics = row.get("metrics", {})
    steps = metrics.get("ionic_steps")
    if steps is not None and (type(steps) is not int or steps < 0):
        return False
    for key in (
        "energy_toten_ev",
        "oszicar_last_free_energy_ev",
        "max_force_ev_per_ang",
        "ediffg",
    ):
        value = metrics.get(key)
        if value is not None and (type(value) not in (int, float) or not math.isfinite(value)):
            return False
    return True


def chunked(values: list[str], size: int) -> list[list[str]]:
    return [values[index : index + size] for index in range(0, len(values), size)]


def build_remote_campaign_summary_script(remote_task_dirs: list[str]) -> str:
    dirs_json = json.dumps(remote_task_dirs)
    event_patterns = [
        (r"^\s*vasp\.\d[^\r\n]*", re.M),
        (r"Iteration\s+\d+\(\s*\d+\)", 0),
        (r"EDIFF is reached", 0),
        (r"reached required accuracy[^\r\n]*", re.I),
        (r"free[ \t]+energy[ \t]+TOTEN[ \t]*=[^\r\n]*", 0),
        (r"general timing and accounting informations|voluntary context switches", re.I),
        (r"electronic self-consistency was not achieved.{0,240}\bNELM\b", re.I | re.S),
        *((pattern.pattern, pattern.flags) for pattern in NELM_REACHED_PATTERNS),
        *((pattern.pattern, pattern.flags) for _, pattern in OUTCAR_ERROR_PATTERNS),
    ]
    event_patterns_json = json.dumps(event_patterns)
    summary_helpers = remote_python_functions(
        read_campaign_input_text,
        read_campaign_family_inputs,
        last_finite_record_float,
    )
    return f"""python3 - <<'PY'
import hashlib
import json
import math
import os
import re
import stat
from pathlib import Path

{summary_helpers}

task_dirs = json.loads({dirs_json!r})
event_patterns = [re.compile(pattern, flags) for pattern, flags in json.loads({event_patterns_json!r})]
file_names = ["INCAR", "POSCAR", "POTCAR", "KPOINTS", "OUTCAR", "OSZICAR", "CONTCAR", "vasp.err"]
def static_events(text):
    spans = sorted({{match.span() for pattern in event_patterns for match in pattern.finditer(text)}})
    merged = []
    for start, end in spans:
        if merged and start <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], end)
        else:
            merged.append([start, end])
    return "\\n".join(text[start:end].strip() for start, end in merged)

for raw in task_dirs:
    workdir = Path(raw)
    files = {{}}
    for name in file_names:
        path = workdir / name
        try:
            files[name] = {{"exists": path.exists(), "size": path.stat().st_size if path.exists() and path.is_file() else None}}
        except OSError:
            files[name] = {{"exists": False, "size": None}}
    def tail_text(name, max_bytes):
        path = workdir / name
        try:
            if not path.exists() or not path.is_file():
                return ""
            with path.open("rb") as handle:
                before = os.fstat(handle.fileno())
                offset = max(0, before.st_size - max_bytes)
                handle.seek(offset)
                raw = handle.read(max_bytes)
                after = os.fstat(handle.fileno())
            current = path.stat()
            identity = lambda st: (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
            if identity(before) != identity(after) or identity(before) != identity(current):
                return ""
            if offset:
                raw = raw.partition(b"\\n")[2]
            return raw.decode("utf-8", errors="replace")
        except OSError:
            return ""
    outcar_tail = tail_text("OUTCAR", 262144)
    oszicar_tail = tail_text("OSZICAR", 65536)
    stderr_tail = tail_text("vasp.err", 65536)
    outcar_lower = outcar_tail.lower()
    stderr_lower = stderr_tail.lower()
    stderr_markers = []
    for marker, needle in {{
        "zbrent_fatal_error": "zbrent",
        "walltime_stop": "walltime",
        "slurm_cancelled": "cancelled",
        "segmentation_fault": "segmentation fault",
        "out_of_memory": "out of memory",
        "mpi_error": "mpi",
    }}.items():
        if needle in stderr_lower:
            stderr_markers.append(marker)
    oszicar_steps = sum(1 for line in oszicar_tail.splitlines() if re.match(r"\\s*\\d+\\s+", line))
    try:
        family_inputs = read_campaign_family_inputs(workdir)
        family_error = None
    except ValueError as error:
        family_inputs = {{}}
        family_error = str(error)
    row = {{
        "workdir": raw,
        "name": workdir.name,
        "files": files,
        "family_inputs": family_inputs,
        "family_error": family_error,
        "outcar_static_events": static_events(outcar_tail),
        "outcar_tail_sha256": hashlib.sha256(outcar_tail.encode()).hexdigest(),
        "outcar_summary": {{
            "completed": "general timing and accounting informations" in outcar_lower or "voluntary context switches" in outcar_lower,
            "reached_required_accuracy": "reached required accuracy" in outcar_lower,
            "nelm_reached": "reached NELM" in outcar_tail or "ZHEGV" in outcar_tail,
            "error_markers": [],
        }},
        "stderr_summary": {{"markers": stderr_markers}},
        "metrics": {{
            "energy_toten_ev": last_finite_record_float(outcar_tail, r"free[ \\t]+energy[ \\t]+TOTEN[ \\t]*="),
            "oszicar_last_free_energy_ev": last_finite_record_float(oszicar_tail, r"\\bF[ \\t]*="),
            "ionic_steps": oszicar_steps,
            "max_force_ev_per_ang": None,
            "ediffg": None,
        }},
    }}
    encoded = json.dumps(row, ensure_ascii=False)
    # The shared process transport retains at most 20,000 output characters.
    # Keep every row whole; excessive evidence remains unverified, not clipped.
    if len(encoded.encode()) + 1 > 19000 // max(1, len(task_dirs)):
        row["outcar_static_events"] = ""
        encoded = json.dumps(row, ensure_ascii=False)
    if len(encoded.encode()) + 1 > 19000 // max(1, len(task_dirs)):
        continue
    print(encoded)
PY"""


def remote_campaign_summary_error_task(remote_workdir: str, error: object) -> JsonDict:
    return {
        "name": remote_path_name(remote_workdir),
        "workdir": remote_workdir,
        "source_workdir": remote_workdir,
        "state": "blocked",
        "files": {},
        "metrics": {},
        "stderr_markers": ["remote_summary_failed"],
        "outcar_completed": False,
        "reached_required_accuracy": False,
        "remote_error": str(error or "remote_summary_failed"),
    }


def classify_remote_campaign_summary(row: JsonDict, finish_policy: JsonDict) -> JsonDict:
    if row.get("family_error"):
        return remote_campaign_summary_error_task(
            str(row.get("workdir") or ""), row["family_error"]
        )
    files = dict(row.get("files") or {})
    outcar_tail = str(row.get("outcar_tail") or "")
    oszicar_tail = str(row.get("oszicar_tail") or "")
    stderr_tail = str(row.get("stderr_tail") or "")
    outcar_summary = dict(row.get("outcar_summary") or summarize_outcar_tail(outcar_tail))
    stderr = dict(row.get("stderr_summary") or summarize_vasp_stderr_text(stderr_tail))
    row_metrics = row.get("metrics") if isinstance(row.get("metrics"), dict) else {}
    metrics = {
        "energy_toten_ev": row_metrics.get("energy_toten_ev")
        if row_metrics
        else parse_toten_energy(outcar_tail),
        "oszicar_last_free_energy_ev": row_metrics.get("oszicar_last_free_energy_ev")
        if row_metrics
        else parse_oszicar_last_free_energy_from_text(oszicar_tail),
        "ionic_steps": row_metrics.get("ionic_steps")
        if row_metrics
        else count_oszicar_ionic_steps(oszicar_tail),
        "max_force_ev_per_ang": row_metrics.get("max_force_ev_per_ang")
        if row_metrics
        else (parse_max_force(outcar_tail) if outcar_tail else None),
        "ediffg": row_metrics.get("ediffg") if row_metrics else None,
    }
    workdir = str(row.get("workdir") or "")
    family_inputs = dict(row.get("family_inputs") or {})
    family = infer_campaign_task_family_from_inputs(
        workdir,
        dict(family_inputs.get("metadata") or {}),
        parse_incar_text(str(family_inputs.get("incar_text") or "")),
    )
    completion_text = (
        str(row.get("outcar_static_events") or "") if "outcar_static_events" in row else outcar_tail
    )
    if family == "static":
        outcar_summary["_static_completion_verified"] = static_campaign_output_is_finished(
            completion_text
        )
    else:
        outcar_summary["_ionic_completion_verified"] = ionic_campaign_output_is_finished(
            completion_text
        )
    state = classify_vasp_task_state_from_file_info(
        files, outcar_summary, stderr, metrics, family, finish_policy
    )
    return {
        "name": str(row.get("name") or remote_path_name(workdir)),
        "workdir": workdir,
        "source_workdir": workdir,
        "task_family": family,
        "state": state,
        "files": files,
        "metrics": metrics,
        "stderr_markers": stderr.get("markers", []),
        "outcar_completed": bool(outcar_summary.get("completed")),
        "reached_required_accuracy": bool(outcar_summary.get("reached_required_accuracy")),
        "outcar_source": str(join_path(workdir, "OUTCAR"))
        if file_info_exists(files, "OUTCAR")
        else None,
        "remote_summary_mode": "batch_tail",
    }


def summarize_outcar_tail(text: str) -> JsonDict:
    lower = text.lower()
    return {
        "completed": "general timing and accounting informations" in lower
        or "voluntary context switches" in lower,
        "reached_required_accuracy": "reached required accuracy" in lower,
        "nelm_reached": detect_nelm_reached(text),
        "error_markers": collect_outcar_error_markers(text),
    }


def static_campaign_output_is_finished(text: str) -> bool:
    """Require ordered final electronic evidence in a continuous OUTCAR tail."""
    cycles = ElectronicCycleTracker()
    energy = None
    completed = False
    headers = 0
    for line in text.splitlines():
        if re.match(r"\s*vasp\.\d", line):
            headers += 1
            cycles = ElectronicCycleTracker()
            energy, completed = None, False
        if re.search(r"Iteration\s+\d+\(\s*\d+\)", line):
            # A new electronic iteration invalidates all previous final values,
            # including unexpected iterations following an old EDIFF marker.
            cycles.converged = False
            energy, completed = None, False
        cycles.consume_line(line)
        record = re.search(r"free\s+energy\s+TOTEN\s*=\s*(\S*)", line)
        if record:
            token = record[1]
            number = (
                float(token)
                if re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?", token)
                else None
            )
            energy = (
                number
                if number is not None and math.isfinite(number) and cycles.converged
                else None
            )
            completed = False
        lower = line.lower()
        if (
            "general timing and accounting informations" in lower
            or "voluntary context switches" in lower
        ):
            completed = energy is not None and cycles.converged
    return bool(
        completed
        and headers <= 1
        and cycles.result()["cycles"] == 1
        and cycles.result()["last_cycle_converged"]
        and not detect_nelm_reached(text)
        and not collect_outcar_error_markers(text)
    )


def ionic_campaign_output_is_finished(text: str) -> bool:
    """Bind VASP's ionic stop marker to the current ordered, continuous tail."""
    headers = 0
    accuracy = False
    completed = False
    for line in text.splitlines():
        if re.match(r"\s*vasp\.\d", line):
            headers += 1
            accuracy, completed = False, False
        if re.search(r"Iteration\s+\d+\(\s*\d+\)", line):
            accuracy, completed = False, False
        lower = line.lower()
        if "reached required accuracy" in lower:
            accuracy, completed = True, False
        if (
            "general timing and accounting informations" in lower
            or "voluntary context switches" in lower
        ):
            completed = accuracy
    return bool(
        completed
        and headers <= 1
        and not detect_nelm_reached(text)
        and not collect_outcar_error_markers(text)
    )


def read_campaign_outcar_tail(path: Path, max_bytes: int = 262_144) -> str:
    """Read a stable continuous suffix, dropping an incomplete first line."""
    try:
        with path.open("rb") as handle:
            before = os.fstat(handle.fileno())
            offset = max(0, before.st_size - max_bytes)
            handle.seek(offset)
            raw = handle.read(max_bytes)
            after = os.fstat(handle.fileno())
        current = path.stat()
    except OSError:
        return ""
    identities = [
        (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns) for st in (before, after, current)
    ]
    if identities[0] != identities[1] or identities[0] != identities[2]:
        return ""
    if offset:
        raw = raw.partition(b"\n")[2]
    return raw.decode("utf-8", errors="replace")


def summarize_vasp_stderr_text(text: str) -> JsonDict:
    markers = []
    lower = text.lower()
    marker_patterns = {
        "zbrent_fatal_error": "zbrent",
        "walltime_stop": "walltime",
        "slurm_cancelled": "cancelled",
        "segmentation_fault": "segmentation fault",
        "out_of_memory": "out of memory",
        "mpi_error": "mpi",
    }
    for marker, needle in marker_patterns.items():
        if needle in lower:
            markers.append(marker)
    return {"markers": markers}


def parse_oszicar_last_free_energy_from_text(text: str) -> float | None:
    return last_finite_record_float(text, r"\bF[ \t]*=")


def count_oszicar_ionic_steps(text: str) -> int:
    return sum(1 for line in text.splitlines() if re.match(r"\s*\d+\s+", line))


def file_info_exists(files: JsonDict, name: str) -> bool:
    info = files.get(name)
    return bool(isinstance(info, dict) and info.get("exists"))


def file_info_size(files: JsonDict, name: str) -> int:
    info = files.get(name)
    if not isinstance(info, dict):
        return 0
    try:
        return int(info.get("size") or 0)
    except (TypeError, ValueError):
        return 0


def classify_vasp_task_state_from_file_info(
    files: JsonDict,
    outcar_summary: JsonDict,
    stderr: JsonDict,
    metrics: JsonDict,
    task_family: str,
    finish_policy: JsonDict,
) -> str:
    _ = finish_policy
    if stderr.get("markers"):
        return "blocked"
    if completed_vasp_task_is_finished(outcar_summary, metrics, task_family):
        return "finished"
    if (
        file_info_exists(files, "CONTCAR")
        and file_info_size(files, "CONTCAR") > 0
        and metrics.get("ionic_steps")
    ):
        return "continuable"
    if file_info_exists(files, "OUTCAR") or file_info_exists(files, "OSZICAR"):
        if file_info_exists(files, "OSZICAR") and file_info_size(files, "OSZICAR") == 0:
            return "not_started"
        return "running_pending"
    return "not_started"


def diagnose_vasp_stage_failure(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    workdir = str(arguments["workdir"])
    if is_remote_backend(backend):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
            prefix="chem_compute_vasp_failure_",
        )
        result = diagnose_vasp_stage_failure(
            {**arguments, "backend": "local", "workdir": str(snapshot["local_workdir"])}
        )
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        return result
    path = Path(workdir).resolve()
    failure = fatal_vasp_stage_failure(path)
    if vasp_failure_is_running_monitor_state(arguments, path, failure):
        failure = {
            "failure_family": "running",
            "severity": "RUNNING",
            "auto_recoverable": False,
            "recommended_action": "monitor_running_job",
            "required_human_review": False,
            "numeric_anomalies": failure.get("numeric_anomalies", {}),
        }
    advice = vasp_recovery_advice(path)
    evidence = vasp_failure_evidence(path, failure)
    return {
        "status": "ok",
        "backend": "local",
        "workdir": str(path),
        "task_family": normalize_task_family(
            str(arguments.get("task_family") or infer_campaign_task_family(path, {}))
        ),
        "failure_family": failure["failure_family"],
        "severity": failure["severity"],
        "auto_recoverable": failure["auto_recoverable"],
        "recommended_action": failure["recommended_action"],
        "required_human_review": failure["required_human_review"],
        "numeric_anomalies": failure.get("numeric_anomalies", {}),
        "evidence": evidence,
        "recovery_advice": advice,
        "can_promote_to_success": False,
    }


def fatal_vasp_stage_failure(workdir: Path) -> JsonDict:
    stderr_text = (
        read_bounded(workdir / "vasp.err", 200_000) if (workdir / "vasp.err").exists() else ""
    )
    outcar_text = read_vasp_failure_text(workdir, "OUTCAR", 400_000)
    oszicar_text = read_vasp_failure_text(workdir, "OSZICAR", 200_000)
    lower = f"{stderr_text}\n{outcar_text}".lower()
    contcar_ok = (workdir / "CONTCAR").exists() and (workdir / "CONTCAR").stat().st_size > 0
    numeric_anomalies = analyze_vasp_numeric_anomalies(
        outcar_text=outcar_text,
        oszicar_text=oszicar_text,
    )
    if "out of memory" in lower or "oom" in lower or "oom-kill" in lower:
        return {
            "failure_family": "resource_oom",
            "severity": "BLOCK",
            "auto_recoverable": contcar_ok,
            "recommended_action": "increase_memory_or_reduce_parallelism_then_continue",
            "required_human_review": not contcar_ok,
            "numeric_anomalies": numeric_anomalies,
        }
    if "zbrent" in lower:
        return {
            "failure_family": "runtime_zbrent",
            "severity": "BLOCK",
            "auto_recoverable": False,
            "recommended_action": "inspect_geometry_reduce_potim_or_change_optimizer",
            "required_human_review": True,
            "numeric_anomalies": numeric_anomalies,
        }
    if detect_nelm_reached(outcar_text):
        return {
            "failure_family": "electronic_nonconvergence",
            "severity": "REVIEW",
            "auto_recoverable": contcar_ok,
            "recommended_action": "increase_nelm_review_algo_mixing_then_continue",
            "required_human_review": False,
            "numeric_anomalies": numeric_anomalies,
        }
    if "no incar" in lower or "no poscar" in lower or "no potcar" in lower:
        return {
            "failure_family": "missing_input",
            "severity": "BLOCK",
            "auto_recoverable": False,
            "recommended_action": "restore_required_inputs_before_submit",
            "required_human_review": False,
            "numeric_anomalies": numeric_anomalies,
        }
    if has_vasp_runtime_crash_marker(lower):
        return {
            "failure_family": "runtime_mpi_or_crash",
            "severity": "BLOCK",
            "auto_recoverable": contcar_ok,
            "recommended_action": "review_parallel_layout_binary_and_restart_artifacts",
            "required_human_review": True,
            "numeric_anomalies": numeric_anomalies,
        }
    if numeric_anomalies.get("has_numeric_anomaly"):
        return {
            "failure_family": "numeric_divergence",
            "severity": "REVIEW",
            "auto_recoverable": contcar_ok,
            "recommended_action": "monitor_or_review_structure_electronic_stability",
            "required_human_review": True,
            "numeric_anomalies": numeric_anomalies,
        }
    return {
        "failure_family": "none" if not lower.strip() else "unknown",
        "severity": "PASS" if not lower.strip() else "REVIEW",
        "auto_recoverable": False,
        "recommended_action": "no_failure_detected"
        if not lower.strip()
        else "inspect_outputs_manually",
        "required_human_review": bool(lower.strip()),
        "numeric_anomalies": numeric_anomalies,
    }


def has_vasp_runtime_crash_marker(lower_text: str) -> bool:
    if "segmentation fault" in lower_text:
        return True
    explicit_markers = [
        "mpi_abort",
        "mpi abort",
        "application called mpi_abort",
        "mpirun noticed",
        "mpich abort",
        "openmpi detected",
    ]
    if any(marker in lower_text for marker in explicit_markers):
        return True
    return bool(re.search(r"\bmpi\s+(?:fatal\s+)?error\b", lower_text))


def vasp_failure_is_running_monitor_state(
    arguments: JsonDict, workdir: Path, failure: JsonDict
) -> bool:
    scheduler_state = str(arguments.get("scheduler_state") or arguments.get("job_state") or "")
    scheduler_running = scheduler_state.upper() in {
        "RUNNING",
        "PENDING",
        "CONFIGURING",
        "COMPLETING",
    }
    stage_running = str(arguments.get("stage") or "").lower() in {"running", "pending", "monitor"}
    if not (scheduler_running or stage_running or vasp_relax_has_incomplete_progress(workdir)):
        return False
    if failure.get("has_numeric_anomaly") or failure.get("numeric_anomalies", {}).get(
        "has_numeric_anomaly"
    ):
        return False
    return str(failure.get("failure_family") or "") in {"none", "unknown"}


def read_vasp_failure_text(workdir: Path, name: str, max_bytes: int) -> str:
    path = workdir / name
    if path.exists():
        return read_bounded(path, max_bytes)
    tail_path = workdir / f"{name}.tail"
    if tail_path.exists():
        return read_bounded(tail_path, max_bytes)
    return ""


def analyze_vasp_numeric_anomalies(*, outcar_text: str, oszicar_text: str) -> JsonDict:
    energies = parse_oszicar_free_energies(oszicar_text)
    jumps = [abs(current - previous) for previous, current in pairwise(energies)]
    max_jump = max(jumps) if jumps else None
    max_force = parse_max_force(outcar_text) if outcar_text else None
    warnings: list[str] = []
    if max_jump is not None and max_jump >= 50.0:
        warnings.append("large_oszicar_energy_jump")
    if max_force is not None and max_force >= 50.0:
        warnings.append("large_force_spike")
    return {
        "has_numeric_anomaly": bool(warnings),
        "warnings": warnings,
        "max_energy_jump_ev": max_jump,
        "max_force_ev_per_ang": max_force,
        "energy_samples": energies[-5:],
    }


def parse_oszicar_free_energies(text: str) -> list[float]:
    values: list[float] = []
    pattern = r"\bF=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)"
    for match in re.finditer(pattern, text):
        try:
            values.append(float(match.group(1)))
        except ValueError:
            continue
    return values


def vasp_failure_evidence(workdir: Path, failure: JsonDict) -> list[JsonDict]:
    evidence = []
    for name in ["vasp.err", "OUTCAR", "OSZICAR", "CONTCAR"]:
        path = workdir / name
        if path.exists():
            evidence.append(
                {
                    "path": str(path),
                    "exists": True,
                    "size": path.stat().st_size if path.is_file() else None,
                    "role": "primary_failure_log" if name == "vasp.err" else "supporting_artifact",
                }
            )
    if not evidence:
        evidence.append({"path": str(workdir), "exists": workdir.exists(), "role": "workdir"})
    evidence[0]["failure_family"] = failure["failure_family"]
    return evidence


def monitor_vasp_campaign_readonly(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    from servers import remote_cluster

    queue = remote_cluster.remote_slurm_queue(
        {
            "target": target,
            "fixture_stdout": arguments.get("fixture_squeue_stdout"),
            "project_filter": optional_string(arguments.get("project_root")) or "",
        }
    )
    nodes = remote_cluster.remote_node_status(
        {
            "target": target,
            "fixture_stdout": arguments.get("fixture_sinfo_stdout"),
            "dedupe": True,
            "full_node_only": False,
        }
    )
    dag = classify_vasp_campaign_dag({**arguments, "include_scheduler_state": True})
    failures = collect_vasp_campaign_failures(dag)
    idle_nodes = [
        str(node.get("node"))
        for node in nodes.get("nodes", [])
        if "idle" in str(node.get("state") or "").lower()
    ]
    queue_summary = queue_jobs_to_vasp_task_state_summary(queue.get("jobs", []))
    dag_summary = dict(dag.get("summary") or {})
    for state, count in queue_summary.items():
        dag_summary[state] = max(int(dag_summary.get(state, 0) or 0), int(count or 0))
    dag["summary"] = dag_summary
    return {
        "status": "ok",
        "backend": arguments.get("backend") or "remote",
        "target": target,
        "side_effect_level": "P3_remote_read",
        "queue": {"status": queue.get("status"), "jobs": queue.get("jobs", [])},
        "nodes": {"status": nodes.get("status"), "nodes": nodes.get("nodes", [])},
        "idle_nodes": idle_nodes,
        "campaign_classification": dag,
        "stage_dag": dag,
        "recent_failures": failures,
        "mcp_warnings": monitor_vasp_warnings(queue, nodes, dag),
        "can_promote_to_success": False,
    }


def queue_jobs_to_vasp_task_state_summary(jobs: list[JsonDict]) -> JsonDict:
    summary = {
        "finished": 0,
        "running": 0,
        "pending": 0,
        "running_pending": 0,
        "continuable": 0,
        "not_started": 0,
        "blocked": 0,
    }
    for job in jobs:
        state = str(job.get("state") or job.get("job_state") or "").upper()
        if state in {"RUNNING", "R"}:
            summary["running"] += 1
        elif state in {"PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            summary["pending"] += 1
        elif state in {"COMPLETED", "CD"}:
            summary["finished"] += 1
        elif state:
            summary["running_pending"] += 1
    return summary


def collect_vasp_campaign_failures(dag: JsonDict) -> list[JsonDict]:
    failures = []
    for task in dag.get("tasks", []):
        for stage in task.get("stages", []):
            failure = stage.get("failure")
            if not failure or failure.get("failure_family") in {None, "none", "unknown"}:
                continue
            failures.append(
                {
                    "task": task.get("name"),
                    "stage": stage.get("stage"),
                    "workdir": stage.get("workdir"),
                    **failure,
                }
            )
    return failures


def monitor_vasp_warnings(queue: JsonDict, nodes: JsonDict, dag: JsonDict) -> list[str]:
    warnings = []
    if queue.get("status") in {
        "parse_empty",
        "scheduler_mismatch",
        "remote_unreachable",
        "permission_denied",
        "failed",
    }:
        warnings.append("queue_probe_failed")
    if nodes.get("status") not in {"ok", None}:
        warnings.append("node_probe_failed")
    if not dag.get("tasks"):
        warnings.append("campaign_has_no_tasks")
    return warnings


def preflight_vasp_submission_strategy(arguments: JsonDict) -> JsonDict:
    """Return a stable preflight blocker instead of leaking handler exceptions."""
    try:
        return _preflight_vasp_submission_strategy(arguments)
    except (KeyError, OSError, TypeError, ValueError) as exc:
        message = str(exc).strip()
        lowered = message.lower()
        if "decision" in lowered or "ref" in lowered:
            blocker = "preflight_decision_refs_invalid"
            fix = "provide the current decision/reference chain required by the submission profile"
        elif "bundle" in lowered:
            blocker = "preflight_input_bundle_invalid"
            fix = "rebuild and pass the current project-local input bundle references"
        elif "canonical" in lowered or "directory" in lowered:
            blocker = "preflight_canonical_directory_invalid"
            fix = "use the project-local canonical task directory and rerun preflight"
        else:
            blocker = "preflight_input_invalid"
            fix = "inspect the reported field, correct the request, and rerun preflight"
        return {
            "status": "blocked",
            "backend": optional_string(arguments.get("backend")) or "local",
            "workdir": optional_string(arguments.get("workdir")),
            "can_submit": False,
            "blockers": [blocker],
            "blocking_reasons": [blocker],
            "suggested_fix": fix,
            "error": {
                "code": blocker,
                "exception_type": type(exc).__name__,
                "message": message or blocker,
            },
            "can_promote_to_success": False,
        }


def _preflight_vasp_submission_strategy(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    remote_backend = is_remote_backend(backend)
    workdir_raw = str(arguments["workdir"])
    local_workdir = None if remote_backend else Path(workdir_raw).resolve()
    metadata = read_vasp_metadata(local_workdir, None) if local_workdir else {}
    family = normalize_task_family(
        str(arguments.get("task_family") or metadata.get("task_family") or "relax")
    )
    logical_task_id = (
        optional_string(arguments.get("logical_task_id"))
        or optional_string(metadata.get("logical_task_id"))
        or path_name(workdir_raw)
    )
    preflight = build_vasp_submit_preflight(
        arguments,
        backend=backend,
        workdir=workdir_raw,
        local_workdir=local_workdir,
        family=family,
        logical_task_id=str(logical_task_id),
    )
    target = (
        normalize_remote_target(optional_string(arguments.get("target")))
        if remote_backend
        else None
    )
    node_strategy = select_vasp_submit_node(
        arguments, backend=backend, target=target, family=family
    )
    active_conflict = vasp_active_submit_conflict(
        arguments,
        backend=backend,
        target=target,
        workdir=workdir_raw,
        logical_task_id=str(logical_task_id),
    )
    blocking_reasons = []
    if preflight["status"] != "PASS":
        blocking_reasons.extend(preflight.get("blockers", []))
    if node_strategy["status"] != "ok":
        blocking_reasons.extend(node_strategy.get("blockers", []))
    if active_conflict["status"] != "PASS":
        blocking_reasons.extend(active_conflict.get("blockers", []))
    return {
        "status": "ok",
        "backend": backend,
        "workdir": path_display(workdir_raw, local_workdir),
        "task_family": family,
        "can_submit": not blocking_reasons,
        "blocking_reasons": blocking_reasons,
        "warnings": preflight.get("input_set", {}).get("warnings", []),
        "selected_node": node_strategy.get("node"),
        "selected_partition": node_strategy.get("partition"),
        "node_strategy": node_strategy,
        "active_job_conflict": active_conflict,
        "script_edits_needed": ["write_or_update_slurm_script", "write_provenance"],
        "validation_evidence": {
            "input_set": preflight.get("input_set"),
            "input_staging": preflight.get("input_staging"),
            "dependency_dag": preflight.get("dependency_dag"),
            "family_check": preflight.get("family_check"),
            "canonical_directory": preflight.get("canonical_directory"),
        },
        "can_promote_to_success": False,
    }


def resolve_campaign_task_dirs(arguments: JsonDict) -> list[Path]:
    task_dirs = [Path(str(path)).resolve() for path in arguments.get("task_dirs") or []]
    manifest_path = optional_string(arguments.get("manifest_path"))
    if manifest_path:
        task_dirs.extend(read_campaign_manifest_task_dirs(Path(manifest_path).resolve()))
    if not task_dirs:
        project_root = Path(str(arguments["project_root"])).resolve()
        task_dirs = [
            path
            for path in sorted(project_root.iterdir())
            if path.is_dir() and looks_like_vasp_task_dir(path)
        ]
    return list(dict.fromkeys(task_dirs))


def resolve_remote_campaign_task_dirs(
    arguments: JsonDict, snapshot_parent: Path, target: str
) -> list[str]:
    manifest_path = optional_string(arguments.get("manifest_path"))
    base = optional_string(arguments.get("project_root")) or (
        path_parent(manifest_path) if manifest_path else ""
    )
    task_dirs = [
        normalize_vasp_workdir_reference(base, str(path)) if base else str(path)
        for path in arguments.get("task_dirs") or []
    ]
    if manifest_path:
        manifest_text = read_campaign_manifest_text(arguments, snapshot_parent, target)
        task_dirs.extend(read_campaign_manifest_task_dirs_from_text(manifest_text, manifest_path))
    if not task_dirs and arguments.get("project_root"):
        task_dirs.extend(discover_remote_vasp_task_dirs(arguments, target))
    return list(dict.fromkeys(task_dirs))


def snapshot_remote_single_vasp_workdir(
    *,
    source_workdir: str,
    target: str,
    fixture_mode: str | None,
    max_file_bytes: int,
    prefix: str,
    remote_root: str | None = None,
) -> JsonDict:
    import tempfile

    # Resolve so macOS /var -> /private/var matches paths resolved elsewhere.
    snapshot_parent = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    return vasp_remote_audit.snapshot_remote_vasp_workdir(
        source_workdir=source_workdir,
        snapshot_root=snapshot_parent / safe_snapshot_dir_name(remote_path_name(source_workdir)),
        target=target,
        fixture_mode=fixture_mode,
        max_file_bytes=max_file_bytes,
        read_metadata=read_vasp_metadata,
        collect_dependencies=collect_task_dependencies,
        arguments={},
        remote_root=remote_root,
    )


def read_campaign_manifest_text(arguments: JsonDict, snapshot_parent: Path, target: str) -> str:
    manifest_path = str(arguments["manifest_path"])
    if optional_string(arguments.get("remote_fixture_mode")) == "local_snapshot":
        return Path(manifest_path).read_text(encoding="utf-8", errors="replace")
    manifest_dir = path_parent(manifest_path)
    manifest_name = path_name(manifest_path)
    from chem_mcp_shared import fetch_remote_file_snapshot

    result = fetch_remote_file_snapshot(
        source_workdir=manifest_dir,
        filenames=[manifest_name],
        target=target,
        destination=snapshot_parent / "manifest",
        max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
        timeout_seconds=60,
        tool_id="remote-vasp-campaign-manifest",
    )
    local_manifest = snapshot_parent / "manifest" / manifest_name
    if result.get("status") != "completed" or not local_manifest.exists():
        raise RuntimeError(f"cannot read remote campaign manifest: {manifest_path}")
    return local_manifest.read_text(encoding="utf-8", errors="replace")


def read_campaign_manifest_task_dirs_from_text(text: str, manifest_path: str) -> list[str]:
    stripped = text.lstrip()
    if stripped.startswith("{") or stripped.startswith("["):
        data = json.loads(text)
        raw_tasks = (
            data.get("tasks") or data.get("task_dirs") or [] if isinstance(data, dict) else data
        )
        return manifest_task_dirs_from_records(raw_tasks, path_parent(manifest_path))
    return read_delimited_campaign_manifest_task_dirs(text, path_parent(manifest_path))


def read_campaign_manifest_task_dirs(path: Path) -> list[Path]:
    task_dirs = read_campaign_manifest_task_dirs_from_text(
        path.read_text(encoding="utf-8", errors="replace"), str(path)
    )
    return [Path(task_dir).resolve() for task_dir in task_dirs]


def manifest_task_dirs_from_records(raw_tasks: object, base: str) -> list[str]:
    task_dirs = []
    if isinstance(raw_tasks, list):
        for raw in raw_tasks:
            raw_path = raw.get("workdir") if isinstance(raw, dict) else raw
            if raw_path:
                task_dirs.append(normalize_vasp_workdir_reference(base, str(raw_path)))
    return task_dirs


def read_delimited_campaign_manifest_task_dirs(text: str, base: str) -> list[str]:
    lines = [
        line.strip() for line in text.splitlines() if line.strip() and not line.startswith("#")
    ]
    if not lines:
        return []
    delimiter = "\t" if "\t" in lines[0] else ","
    headers = [part.strip() for part in lines[0].split(delimiter)]
    preferred_columns = {
        "workdir",
        "work_dir",
        "path",
        "dir",
        "directory",
        "output",
        "output_dir",
        "output_path",
        "workdir_path",
    }
    workdir_index = next(
        (index for index, header in enumerate(headers) if header.lower() in preferred_columns),
        None,
    )
    if workdir_index is None:
        return [
            normalize_vasp_workdir_reference(base, line.split(delimiter)[0].strip())
            for line in lines[1:]
        ]
    task_dirs = []
    for line in lines[1:]:
        parts = [part.strip() for part in line.split(delimiter)]
        if len(parts) > workdir_index and parts[workdir_index]:
            task_dirs.append(normalize_vasp_workdir_reference(base, parts[workdir_index]))
    return task_dirs


def summarize_vasp_campaign_tasks(tasks: list[JsonDict]) -> JsonDict:
    summary = {
        state: 0
        for state in [
            "finished",
            "running",
            "pending",
            "running_pending",
            "continuable",
            "not_started",
            "blocked",
        ]
    }
    for task in tasks:
        summary[str(task["state"])] = summary.get(str(task["state"]), 0) + 1
    return summary


def remote_squeue_jobs_for_campaign(arguments: JsonDict, target: str) -> list[JsonDict]:
    fixture_stdout = arguments.get("fixture_squeue_stdout")
    if fixture_stdout is not None:
        from servers import remote_cluster

        return remote_cluster.parse_squeue_rows(str(fixture_stdout))
    if not arguments.get("include_scheduler_state"):
        return []
    from servers import remote_cluster

    payload = remote_cluster.remote_slurm_queue(
        {
            "target": target,
            "project_filter": optional_string(arguments.get("project_root"))
            or optional_string(arguments.get("manifest_path"))
            or "",
            "timeout_seconds": int(arguments.get("scheduler_timeout_seconds") or 30),
        }
    )
    if payload.get("status") != "ok":
        return []
    return list(payload.get("jobs") or [])


def apply_scheduler_state_to_campaign_tasks(
    tasks: list[JsonDict], jobs: list[JsonDict], *, add_scheduler_only_tasks: bool = False
) -> None:
    known_workdirs = {
        normalize_scheduler_workdir(str(task.get("source_workdir") or task.get("workdir") or ""))
        for task in tasks
    }
    for task in tasks:
        match = matching_scheduler_job(task, jobs)
        if not match:
            continue
        state = str(match.get("state") or "").upper()
        task["scheduler_state"] = state
        task["scheduler_job_id"] = match.get("job_id")
        task["scheduler_job_name"] = match.get("name")
        task_workdir = normalize_scheduler_workdir(
            str(task.get("source_workdir") or task.get("workdir") or "")
        )
        if task_workdir:
            known_workdirs.add(task_workdir)
        if task.get("state") == "blocked" and (
            task.get("remote_error")
            or {"remote_summary_failed", "campaign_family_input_failed"}.intersection(
                task.get("stderr_markers") or []
            )
        ):
            continue
        if state in {"RUNNING", "R"}:
            task["state"] = "running"
        elif state in {"PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            task["state"] = "pending"
    if not add_scheduler_only_tasks:
        return
    for job in jobs:
        job_workdir = normalize_scheduler_workdir(str(job.get("workdir") or ""))
        if not job_workdir or job_workdir in known_workdirs:
            continue
        if not scheduler_job_belongs_to_campaign(job_workdir, known_workdirs):
            continue
        state = str(job.get("state") or "").upper()
        if state not in {"RUNNING", "R", "PENDING", "PD", "CONFIGURING", "COMPLETING"}:
            continue
        task_state = "running" if state in {"RUNNING", "R"} else "pending"
        task_family = infer_campaign_task_family_from_path(job_workdir)
        tasks.append(
            {
                "name": path_name(job_workdir),
                "workdir": job_workdir,
                "source_workdir": job_workdir,
                "task_family": task_family,
                "state": task_state,
                "action": next_vasp_stage_action(task_state),
                "files": {},
                "warnings": ["scheduler_only_campaign_task"],
                "scheduler_state": state,
                "scheduler_job_id": job.get("job_id"),
                "scheduler_job_name": job.get("name"),
            }
        )
        known_workdirs.add(job_workdir)


def scheduler_job_belongs_to_campaign(job_workdir: str, known_workdirs: set[str]) -> bool:
    return any(
        job_workdir == known
        or job_workdir.startswith(known.rstrip("/") + "/")
        or known.startswith(job_workdir.rstrip("/") + "/")
        for known in known_workdirs
        if known
    )


def matching_scheduler_job(task: JsonDict, jobs: list[JsonDict]) -> JsonDict | None:
    task_workdir = str(task.get("source_workdir") or task.get("workdir") or "")
    task_name = str(task.get("name") or "")
    normalized_task_workdir = normalize_scheduler_workdir(task_workdir)
    for job in jobs:
        job_workdir = normalize_scheduler_workdir(str(job.get("workdir") or ""))
        job_name = str(job.get("name") or "")
        if job_workdir:
            if normalized_task_workdir == job_workdir:
                return job
            continue
        if task_name and job_name and task_name == job_name:
            return job
    return None


def normalize_scheduler_workdir(value: str) -> str:
    return value.replace("\\", "/").rstrip("/")


def merge_remote_file_metadata_into_task(task: JsonDict, remote_files: list[JsonDict]) -> None:
    by_name = {str(item.get("name")): item for item in remote_files}
    for name, file_info in (task.get("files") or {}).items():
        metadata = by_name.get(str(name))
        if not metadata:
            continue
        if metadata.get("exists"):
            file_info["exists"] = True
            if file_info.get("size") is None:
                file_info["size"] = metadata.get("size")
            file_info["remote_reason"] = metadata.get("remote_reason")
            file_info["fetched"] = metadata.get("fetched")


def join_remote_or_local_path(base: str, raw_path: str) -> str:
    if is_absolute_remote_path(raw_path) or Path(raw_path).is_absolute():
        return raw_path
    if is_absolute_remote_path(base):
        return base.rstrip("/") + "/" + raw_path
    return str(Path(base) / raw_path)


VASP_TASK_FILE_NAMES = {
    "INCAR",
    "POSCAR",
    "POTCAR",
    "KPOINTS",
    "OUTCAR",
    "OSZICAR",
    "CONTCAR",
    "DOSCAR",
    "EIGENVAL",
    "CHGCAR",
    "WAVECAR",
    "vasp.err",
    "vasprun.xml",
}


def normalize_vasp_workdir_reference(base: str, raw_path: str) -> str:
    path = join_remote_or_local_path(base, raw_path)
    if path_name(path) in VASP_TASK_FILE_NAMES:
        return path_parent(path)
    return path


def discover_remote_vasp_task_dirs(arguments: JsonDict, target: str) -> list[str]:
    project_root = str(arguments["project_root"])
    command = (
        # Real campaigns commonly group task directories under wave/recovery
        # folders, so the task file is often five levels below project_root.
        # Keep discovery bounded while covering that layout.
        f"find {quote_linux(project_root)} -maxdepth 6 -type f "
        "\\( -name INCAR -o -name POSCAR -o -name OUTCAR -o -name OSZICAR \\) "
        "-printf '%h\\n' 2>/dev/null | sort -u | head -n 500"
    )
    if optional_string(arguments.get("remote_fixture_mode")) == "local_snapshot":
        root = Path(project_root)
        return [
            str(path)
            for path in sorted(root.iterdir())
            if path.is_dir() and looks_like_vasp_task_dir(path)
        ]
    result = run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=60,
        tool_id="remote-vasp-campaign-discover",
        side_effect_level="P3_remote_read",
    )
    if result.get("status") != "completed":
        return []
    return [line.strip() for line in str(result.get("stdout") or "").splitlines() if line.strip()]


def looks_like_vasp_task_dir(path: Path) -> bool:
    return any(
        (path / name).exists() for name in ["INCAR", "POSCAR", "POTCAR", "OUTCAR", "OSZICAR"]
    )


def classify_vasp_task_dir(workdir: Path, finish_policy: JsonDict) -> JsonDict:
    files = {
        name: workdir / name
        for name in [
            "INCAR",
            "POSCAR",
            "POTCAR",
            "KPOINTS",
            "OUTCAR",
            "OSZICAR",
            "CONTCAR",
            "vasp.err",
        ]
    }
    try:
        family_inputs = read_campaign_family_inputs(workdir)
    except ValueError:
        return {
            "name": workdir.name,
            "workdir": str(workdir),
            "task_family": "generic",
            "state": "blocked",
            "files": {},
            "metrics": {},
            "stderr_markers": ["campaign_family_input_failed"],
            "outcar_completed": False,
            "reached_required_accuracy": False,
            "outcar_source": None,
        }
    family = infer_campaign_task_family_from_inputs(
        str(workdir), family_inputs["metadata"], parse_incar_text(family_inputs["incar_text"])
    )
    outcar_source = files["OUTCAR"] if files["OUTCAR"].exists() else workdir / "OUTCAR.tail"
    outcar_text = read_bounded(outcar_source, 2_000_000) if outcar_source.exists() else ""
    oszicar = (
        vasp_parse_oszicar({"path": str(files["OSZICAR"])}) if files["OSZICAR"].exists() else {}
    )
    stderr = (
        parse_vasp_stderr(files["vasp.err"], 200_000)
        if files["vasp.err"].exists()
        else {"markers": []}
    )
    outcar_tail = read_campaign_outcar_tail(outcar_source)
    outcar_summary = summarize_outcar_tail(outcar_tail)
    if family == "static":
        outcar_summary["_static_completion_verified"] = static_campaign_output_is_finished(
            outcar_tail
        )
    else:
        outcar_summary["_ionic_completion_verified"] = ionic_campaign_output_is_finished(
            outcar_tail
        )
    metrics = {
        "energy_toten_ev": parse_toten_energy(outcar_tail),
        "oszicar_last_free_energy_ev": oszicar.get("last_free_energy"),
        "ionic_steps": oszicar.get("ionic_step_count", 0),
        "max_force_ev_per_ang": parse_max_force(outcar_text) if outcar_text else None,
        "ediffg": float_or_none(parse_incar(files["INCAR"]).get("EDIFFG"))
        if files["INCAR"].exists()
        else None,
    }
    state = classify_vasp_task_state(files, outcar_summary, stderr, metrics, family, finish_policy)
    return {
        "name": workdir.name,
        "workdir": str(workdir),
        "task_family": family,
        "state": state,
        "files": {
            name: {
                "exists": path.exists(),
                "size": path.stat().st_size if path.exists() and path.is_file() else None,
            }
            for name, path in files.items()
        },
        "metrics": metrics,
        "stderr_markers": stderr.get("markers", []),
        "outcar_completed": bool(outcar_summary.get("completed")),
        "reached_required_accuracy": bool(outcar_summary.get("reached_required_accuracy")),
        "outcar_source": str(outcar_source) if outcar_source.exists() else None,
    }


def classify_vasp_task_state(
    files: dict[str, Path],
    outcar_summary: JsonDict,
    stderr: JsonDict,
    metrics: JsonDict,
    task_family: str,
    finish_policy: JsonDict,
) -> str:
    _ = finish_policy
    if stderr.get("markers"):
        return "blocked"
    if completed_vasp_task_is_finished(outcar_summary, metrics, task_family):
        return "finished"
    if (
        files["CONTCAR"].exists()
        and files["CONTCAR"].stat().st_size > 0
        and metrics.get("ionic_steps")
    ):
        return "continuable"
    if files["OUTCAR"].exists() or files["OSZICAR"].exists():
        if files["OSZICAR"].exists() and files["OSZICAR"].stat().st_size == 0:
            return "not_started"
        return "running_pending"
    return "not_started"


def completed_vasp_task_is_finished(
    outcar_summary: JsonDict, metrics: JsonDict, task_family: str
) -> bool:
    if (
        not outcar_summary.get("completed")
        or outcar_summary.get("nelm_reached")
        or outcar_summary.get("error_markers")
        or outcar_summary.get("source_unchanged") is False
        or outcar_summary.get("truncated")
    ):
        return False
    family = normalize_task_family(str(task_family or "generic"))
    if family == "static":
        return bool(outcar_summary.get("_static_completion_verified"))
    return bool(
        outcar_summary.get("reached_required_accuracy")
        and outcar_summary.get("_ionic_completion_verified")
    )


def read_campaign_input_text(path: Path) -> str | None:
    """Read one bounded, complete regular input that is stable throughout."""
    limit = (256 if path.name == "INCAR" else 64) * 1024
    try:
        initial = path.stat()
    except FileNotFoundError:
        return None
    except OSError as error:
        raise ValueError(f"campaign_family_input_unreadable:{path.name}") from error
    try:
        if not stat.S_ISREG(initial.st_mode) or initial.st_size > limit:
            raise ValueError(f"campaign_family_input_invalid:{path.name}")
        descriptor = os.open(path, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as handle:
            before = os.fstat(handle.fileno())
            if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
                raise ValueError(f"campaign_family_input_invalid:{path.name}")
            raw = handle.read(limit)
            after = os.fstat(handle.fileno())
        current = path.stat()
    except OSError as error:
        raise ValueError(f"campaign_family_input_unreadable:{path.name}") from error
    identities = [
        (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns)
        for st in (initial, before, after, current)
    ]
    if len(raw) != before.st_size or any(identity != identities[0] for identity in identities):
        raise ValueError(f"campaign_family_input_changed:{path.name}")
    return raw.decode("utf-8", errors="replace")


def read_campaign_family_inputs(workdir: Path) -> JsonDict:
    """Project complete campaign inputs to just the declarations used for family."""
    metadata = {}
    for name in ("metadata.json", "run_metadata.json"):
        text = read_campaign_input_text(workdir / name)
        if text is None:
            continue
        try:
            data = json.loads(text)
        except (ValueError, RecursionError):
            data = None
        if isinstance(data, dict):
            metadata = {key: data[key] for key in ("task_family", "stage") if key in data}
        # The first existing candidate wins even when malformed or not an object.
        break
    text = read_campaign_input_text(workdir / "INCAR") or ""
    nsw_lines = []
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].split("!", 1)[0].strip()
        if "=" in line and line.split("=", 1)[0].strip().upper() == "NSW":
            nsw_lines.append(raw_line)
    return {"metadata": metadata, "incar_text": "\n".join(nsw_lines)}


def infer_campaign_task_family(workdir: Path, metadata: JsonDict) -> str:
    if optional_string(metadata.get("task_family") or metadata.get("stage")) or (
        infer_campaign_task_family_from_path(str(workdir)) != "generic"
    ):
        return infer_campaign_task_family_from_inputs(str(workdir), metadata, {})
    return infer_campaign_task_family_from_inputs(
        str(workdir), metadata, parse_incar(workdir / "INCAR")
    )


def infer_campaign_task_family_from_inputs(
    workdir: str, metadata: JsonDict, incar: dict[str, str]
) -> str:
    raw = optional_string(metadata.get("task_family") or metadata.get("stage"))
    if raw:
        return normalize_task_family(raw)
    family = infer_campaign_task_family_from_path(workdir)
    if family != "generic":
        return family
    nsw = optional_string(incar.get("NSW"))
    if nsw is not None and re.fullmatch(r"[+-]?0+", nsw):
        return "static"
    return "generic"


def infer_campaign_task_family_from_path(workdir: str) -> str:
    normalized = re.sub(r"[^a-z0-9]+", "_", path_name(workdir).lower()).strip("_")
    tokens = {token for token in normalized.split("_") if token}
    if normalized in {"static", "sp", "single_point"} or "static" in tokens:
        return "static"
    if normalized in {"relax", "opt", "optimization"} or "relax" in tokens:
        return "relax"
    return "generic"


def parse_toten_energy(text: str) -> float | None:
    return last_finite_record_float(text, r"free[ \t]+energy[ \t]+TOTEN[ \t]*=")


def last_finite_record_float(text: str, marker_pattern: str) -> float | None:
    """Select the last record, then validate its whole numeric token on that line."""
    token = None
    for match in re.finditer(marker_pattern + r"[ \t]*(?P<record_value>\S*)", text, re.I):
        token = match.group("record_value")
    if token is None or not re.fullmatch(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?", token):
        return None
    value = float(token)
    return value if math.isfinite(value) else None


def prepare_vasp_restart(arguments: JsonDict) -> JsonDict:
    backend = resolve_vasp_backend(arguments)
    if is_remote_backend(backend):
        return prepare_vasp_restart_remote(arguments)
    return prepare_vasp_restart_local(arguments)


def prepare_vasp_restart_local(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    mode = str(arguments.get("mode") or "auto").lower()
    dry_run = bool(arguments.get("dry_run", not arguments.get("write")))
    write = bool(arguments.get("write")) and not dry_run
    classification = classify_vasp_task_dir(workdir, {})
    restart_action, blockers = choose_restart_action(workdir, mode, classification)
    authorization = (
        validate_vasp_mutation_authorization(
            arguments,
            action="prepare_vasp_restart",
            expected_artifacts=["POSCAR", "INCAR"],
        )
        if write
        else {"status": "not_required"}
    )
    if write and authorization["status"] != "authorized":
        blockers.append("authorization_ticket_required")
    planned_file_ops: list[JsonDict] = []
    planned_incar_updates = {
        str(key).upper(): str(value)
        for key, value in (arguments.get("incar_overrides") or {}).items()
    }
    if restart_action == "continue_from_contcar":
        planned_file_ops.append(
            {
                "op": "copy",
                "source": str(workdir / "CONTCAR"),
                "destination": str(workdir / "POSCAR"),
            }
        )
    elif restart_action == "clean_failed_start":
        for name in ["OUTCAR", "OSZICAR", "vasp.err", "vasprun.xml"]:
            path = workdir / name
            if path.exists():
                planned_file_ops.append({"op": "remove", "path": str(path)})
    if write and not blockers:
        apply_vasp_restart_ops(planned_file_ops)
        if planned_incar_updates:
            update_incar_settings(workdir / "INCAR", planned_incar_updates)
    return {
        "status": "blocked" if blockers else "applied" if write else "ready",
        "workdir": str(workdir),
        "mode": mode,
        "dry_run": dry_run,
        "write": write,
        "authorization": authorization,
        "side_effect_level": "P2_local_file_write" if write else "P0_readonly",
        "restart_action": restart_action,
        "blockers": blockers,
        "classification": classification,
        "planned_file_ops": planned_file_ops,
        "planned_incar_updates": planned_incar_updates,
        "scheduler_target": optional_string(arguments.get("scheduler_target")),
    }


def prepare_vasp_restart_remote(arguments: JsonDict) -> JsonDict:
    import tempfile

    target = normalize_remote_target(optional_string(arguments.get("target")))
    source_workdir = str(arguments["workdir"])
    temp_dir = tempfile.mkdtemp(prefix="chem_compute_vasp_restart_")
    snapshot = vasp_remote_audit.snapshot_remote_vasp_workdir(
        source_workdir=source_workdir,
        snapshot_root=Path(temp_dir) / safe_snapshot_dir_name(remote_path_name(source_workdir)),
        target=target,
        fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
        max_file_bytes=int(arguments.get("remote_max_file_bytes") or 2_000_000),
        read_metadata=read_vasp_metadata,
        collect_dependencies=collect_task_dependencies,
        arguments={},
    )
    local_arguments = dict(arguments)
    local_arguments["backend"] = "local"
    local_arguments["workdir"] = str(snapshot["local_workdir"])
    local_arguments["write"] = False
    local_arguments["dry_run"] = True
    result = prepare_vasp_restart_local(local_arguments)
    result["backend"] = "remote"
    result["target"] = target
    result["source_workdir"] = source_workdir
    result["snapshot_workdir"] = str(snapshot["local_workdir"])
    result["remote"] = {
        "status": snapshot["status"],
        "files": snapshot.get("files", []),
        "execution": snapshot.get("execution", {}),
    }
    for op in result.get("planned_file_ops", []):
        if op.get("source"):
            op["source"] = replace_snapshot_prefix(
                str(op["source"]), str(snapshot["local_workdir"]), source_workdir
            )
        if op.get("destination"):
            op["destination"] = replace_snapshot_prefix(
                str(op["destination"]), str(snapshot["local_workdir"]), source_workdir
            )
        if op.get("path"):
            op["path"] = replace_snapshot_prefix(
                str(op["path"]), str(snapshot["local_workdir"]), source_workdir
            )
    result["write_supported"] = True
    if arguments.get("write") and not result.get("blockers"):
        authorization = validate_vasp_mutation_authorization(
            arguments,
            action="prepare_vasp_restart",
            expected_artifacts=["POSCAR", "INCAR"],
        )
        if authorization["status"] != "authorized":
            result["authorization"] = authorization
            result["blockers"] = sorted(
                set([*(result.get("blockers") or []), "authorization_ticket_required"])
            )
            result["side_effect_level"] = "P4_remote_write"
            result["status"] = "blocked"
            return result
        result["authorization"] = authorization
        result["side_effect_level"] = "P4_remote_write"
        execution = execute_remote_restart_plan(
            source_workdir=source_workdir,
            target=target,
            planned_file_ops=result.get("planned_file_ops", []),
            planned_incar_updates=result.get("planned_incar_updates", {}),
            timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        )
        result["execution"] = execution
        result["status"] = "applied" if execution.get("status") == "completed" else "failed"
    elif arguments.get("write"):
        result["status"] = "blocked"
    return result


def replace_snapshot_prefix(path: str, snapshot_workdir: str, source_workdir: str) -> str:
    if path.startswith(snapshot_workdir):
        return source_workdir.rstrip("/\\") + path[len(snapshot_workdir) :].replace("\\", "/")
    return path


def execute_remote_restart_plan(
    *,
    source_workdir: str,
    target: str,
    planned_file_ops: list[JsonDict],
    planned_incar_updates: JsonDict,
    timeout_seconds: int,
) -> JsonDict:
    script = build_remote_restart_script(source_workdir, planned_file_ops, planned_incar_updates)
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(script),
        timeout_seconds=timeout_seconds,
        tool_id="vasp-restart-prepare",
        side_effect_level="P4_remote_write",
    )


def build_remote_restart_script(
    source_workdir: str, planned_file_ops: list[JsonDict], planned_incar_updates: JsonDict
) -> str:
    lines = ["set -euo pipefail", f"cd {quote_linux(source_workdir)}"]
    for op in planned_file_ops:
        if op.get("op") == "copy":
            source = path_name(str(op["source"]))
            destination = path_name(str(op["destination"]))
            lines.append(f"test -s {quote_linux(source)}")
            lines.append(f"cp {quote_linux(source)} {quote_linux(destination)}")
        elif op.get("op") == "remove":
            lines.append(f"rm -f {quote_linux(path_name(str(op['path'])))}")
    if planned_incar_updates:
        lines.extend(remote_incar_update_lines(planned_incar_updates))
    return "\n".join(lines)


def remote_incar_update_lines(updates: JsonDict) -> list[str]:
    lines = ["test -f INCAR"]
    for key, value in updates.items():
        key_text = str(key).upper()
        value_text = str(value)
        lines.extend(
            [
                f"if grep -qiE '^[[:space:]]*{re.escape(key_text)}[[:space:]]*=' INCAR; then",
                "  awk "
                + quote_linux(
                    "BEGIN{IGNORECASE=1} "
                    f"$0 ~ /^[[:space:]]*{re.escape(key_text)}[[:space:]]*=/ "
                    f'{{$0="{key_text} = {value_text}"}} {{print}}'
                )
                + " INCAR > INCAR.tmp",
                "  mv INCAR.tmp INCAR",
                "else",
                f"  printf '\\n%s = %s\\n' {quote_linux(key_text)} {quote_linux(value_text)} >> INCAR",
                "fi",
            ]
        )
    return lines


def choose_restart_action(
    workdir: Path, mode: str, classification: JsonDict
) -> tuple[str, list[str]]:
    state = str(classification.get("state"))
    stderr_markers = classification.get("stderr_markers") or []
    if stderr_markers:
        return "blocked_for_stderr", ["vasp_err_has_fatal_markers"]
    if (
        mode in {"continue", "auto"}
        and (workdir / "CONTCAR").exists()
        and (workdir / "CONTCAR").stat().st_size > 0
    ):
        return "continue_from_contcar", []
    if (
        mode in {"clean_failed_start", "auto"}
        and state == "not_started"
        and (workdir / "POSCAR").exists()
        and (workdir / "POTCAR").exists()
    ):
        return "clean_failed_start", []
    return "blocked_for_manual_review", ["no_safe_restart_action"]


def apply_vasp_restart_ops(ops: list[JsonDict]) -> None:
    for op in ops:
        if op.get("op") == "copy":
            write_text_lf(
                Path(str(op["destination"])),
                Path(str(op["source"])).read_text(encoding="utf-8", errors="replace"),
            )
        elif op.get("op") == "remove":
            path = Path(str(op["path"]))
            if path.exists():
                path.unlink()


def update_incar_settings(path: Path, updates: dict[str, str]) -> None:
    existing = parse_incar(path)
    existing.update(updates)
    write_text_lf(path, render_incar(existing))


def _assemble_local_potcar(
    *,
    symbols: list[str],
    potcar_root: Path,
    potential_family: str | None,
    potential_mapping: object,
) -> tuple[bytes | None, JsonDict]:
    if not symbols:
        return None, {"blockers": ["poscar_species_order_unavailable"]}
    declared_mapping = normalize_potential_mapping(potential_mapping)
    if potential_mapping is not None and declared_mapping is None:
        return None, {"blockers": ["potential_mapping_invalid"]}
    if declared_mapping is not None and set(declared_mapping) != set(symbols):
        return None, {"blockers": ["potential_mapping_species_mismatch"]}
    mapping = declared_mapping or {symbol: symbol for symbol in symbols}
    if any(value in {".", ".."} or "/" in value or "\\" in value for value in mapping.values()):
        return None, {"blockers": ["potential_mapping_path_invalid"]}
    entries = [
        (symbol, mapping[symbol], potcar_root / mapping[symbol] / "POTCAR") for symbol in symbols
    ]
    missing = [name for _, name, path in entries if not path.is_file()]
    if missing:
        return None, {
            "missing_entries": missing,
            "blockers": ["potential_component_missing"],
        }
    components = []
    component_bytes = []
    blockers = []
    for symbol, potential_name, path in entries:
        raw = path.read_bytes()
        metadata = parse_potcar_metadata_bytes(raw)
        if metadata["symbols"] != [symbol]:
            blockers.append("potential_component_symbol_mismatch")
        if metadata["dataset_end_count"] != 1:
            blockers.append("potential_component_incomplete")
        component_family = optional_string(metadata.get("potential_family"))
        if not potential_family:
            blockers.append("potential_family_required")
        elif not component_family:
            blockers.append("potential_family_unverified")
        elif normalize_potential_family(component_family) != normalize_potential_family(
            potential_family
        ):
            blockers.append("potential_family_mismatch")
        component_mapping = metadata.get("potential_mapping") or []
        if not component_mapping:
            blockers.append("potential_mapping_unverified")
        elif component_mapping[0].get("potential") != potential_name:
            blockers.append("potential_mapping_mismatch")
        components.append(
            {
                "element": symbol,
                "potential": potential_name,
                "byte_size": len(raw),
                "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "family": component_family,
                "content_redacted": True,
                "source_ref": f"<potcar_root>/{potential_name}/POTCAR",
            }
        )
        component_bytes.append(raw)
    summary = {
        "potential_family": potential_family,
        "species_order": symbols,
        "potential_mapping": [
            {"element": symbol, "potential": mapping[symbol]} for symbol in symbols
        ],
        "components": components,
        "content_redacted": True,
        "content_preview": None,
    }
    if blockers:
        return None, {**summary, "blockers": sorted(set(blockers))}
    combined = b"".join(component_bytes)
    return combined, {
        "schema": "chem.vasp.potcar-assembly.v1",
        **summary,
        "combined": {
            "byte_size": len(combined),
            "sha256": "sha256:" + hashlib.sha256(combined).hexdigest(),
            "content_redacted": True,
        },
    }


def generate_potcar_default(arguments: JsonDict) -> JsonDict:
    backend = str(arguments.get("backend") or "local").lower()
    if is_remote_backend(backend):
        return generate_remote_potcar_default(arguments)
    workdir = Path(str(arguments["workdir"])).resolve()
    potcar_root_value = optional_string(arguments.get("potcar_root"))
    potential_family = optional_string(arguments.get("potential_family"))
    if not potcar_root_value:
        library = local_vaspkit_pbe_library()
        normalized_family = normalize_potential_family(potential_family)
        if library["available"] and (
            normalized_family == "PBE" or (normalized_family is None and library["selected"])
        ):
            potcar_root_value = library["path"]
            potential_family = potential_family or "PBE"
    if not potcar_root_value:
        return {
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "blockers": ["potcar_root_required"],
            "files_written": False,
            "can_promote_to_success": False,
        }
    symbols = poscar_symbols(workdir / "POSCAR")
    combined, manifest = _assemble_local_potcar(
        symbols=symbols,
        potcar_root=Path(potcar_root_value).expanduser().resolve(),
        potential_family=potential_family,
        potential_mapping=arguments.get("potential_mapping"),
    )
    if combined is None:
        return {
            **manifest,
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "symbols": symbols,
            "files_written": False,
            "can_promote_to_success": False,
        }
    mapping = {item["element"]: item["potential"] for item in manifest["potential_mapping"]}
    output_path = workdir / "POTCAR"
    authorization = (
        validate_vasp_mutation_authorization(
            arguments,
            action="generate_potcar_default",
            expected_artifacts=["POTCAR"],
        )
        if arguments.get("write")
        else {"status": "not_required"}
    )
    if arguments.get("write") and authorization["status"] != "authorized":
        return {
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "symbols": symbols,
            "output_path": str(output_path),
            "authorization": authorization,
            "blockers": ["authorization_ticket_required"],
            "side_effect_level": "P2_local_file_write",
            "files_written": False,
            "can_promote_to_success": False,
        }
    if arguments.get("write"):
        try:
            publication = _publish_vasp_compiled_inputs(workdir, {"POTCAR": combined})
        except FileExistsError:
            return {
                "status": "blocked",
                "backend": "local",
                "workdir": str(workdir),
                "output_path": str(output_path),
                "authorization": authorization,
                "blockers": ["potcar_destination_conflict"],
                "files_written": False,
                "existing_destination_preserved": True,
                "side_effect_level": "P2_local_file_write",
                "can_promote_to_success": False,
            }
        status = "written" if publication["written_files"] else "reused"
    else:
        status = "preview"
    verification = (
        vasp_potcar_verify_order(
            {
                "poscar_path": str(workdir / "POSCAR"),
                "potcar_path": str(output_path),
                "potential_family": potential_family,
                "potential_mapping": mapping,
                "require_complete": True,
            }
        )
        if arguments.get("write")
        else {
            "status": "ok",
            "poscar_symbols": symbols,
            "potcar_symbols": symbols,
            "species_order": symbols,
            "potential_family": potential_family,
            "potential_mapping": [
                {"element": symbol, "potential": mapping[symbol]} for symbol in symbols
            ],
            "problems": [],
            "content_redacted": True,
            "content_preview": None,
            "can_promote_to_success": False,
        }
    )
    if not arguments.get("write"):
        verification["verification_mode"] = "planned_components"
        verification["artifact_written"] = False
    elif verification.get("status") != "ok":
        return {
            "status": "blocked",
            "backend": "local",
            "workdir": str(workdir),
            "output_path": str(output_path),
            "authorization": authorization,
            "verification": verification,
            "blockers": list(verification.get("problems") or ["potcar_verification_failed"]),
            "files_written": bool(publication["written_files"]),
            "potcar_written": True,
            "side_effect_level": "P2_local_file_write",
            "can_promote_to_success": False,
        }
    return {
        "status": status,
        "backend": "local",
        "workdir": str(workdir),
        "symbols": symbols,
        "output_path": str(output_path),
        "potential_family": potential_family,
        "potential_mapping": manifest["potential_mapping"],
        "files_written": bool(arguments.get("write") and status == "written"),
        "potcar_written": bool(arguments.get("write")),
        "authorization": authorization,
        "side_effect_level": "P2_local_file_write" if arguments.get("write") else "P0_readonly",
        "verification": verification,
        "manifest": manifest,
        **({"publication": publication} if arguments.get("write") else {}),
        "can_promote_to_success": False,
    }


def generate_remote_potcar_default(arguments: JsonDict) -> JsonDict:
    workdir = str(arguments["workdir"])
    profile = optional_string(arguments.get("profile")) or "vaspkit_default"
    requested_target = optional_string(arguments.get("target"))
    target = (
        normalize_remote_target(requested_target)
        if requested_target
        else REMOTE_DEFAULT_TARGET or "default"
    )
    if profile != "vaspkit_default":
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "blockers": ["unsupported_vaspkit_profile"],
            "execution_performed": False,
            "files_written": False,
            "potcar_written": False,
            "can_promote_to_success": False,
        }
    generation = "vaspkit -task 103"
    declared_mapping = arguments.get("potential_mapping")
    if declared_mapping is not None:
        mapping = normalize_potential_mapping(declared_mapping)
        if not mapping or any(
            not re.fullmatch(r"[A-Z][a-z]?", symbol)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.]*", potential)
            for symbol, potential in mapping.items()
        ):
            return {
                "status": "blocked",
                "blockers": ["vaspkit_potential_mapping_invalid"],
                "execution_performed": False,
                "files_written": False,
            }
        # Task 104 accepts explicit PAW names. Order them from the actual remote
        # POSCAR instead of relying on mapping insertion order or site defaults.
        generation = "\n".join(
            [
                "(",
                "set -euo pipefail",
                "read -r -a species < <(sed -n '6p' POSCAR)",
                f'test "${{#species[@]}}" -eq {len(mapping)}',
                "selection=(104)",
                'for symbol in "${species[@]}"; do',
                '  case "$symbol" in',
                *[
                    f"    {symbol}) selection+=({quote_linux(potential)});;"
                    for symbol, potential in mapping.items()
                ],
                "    *) exit 65;;",
                "  esac",
                "done",
                "printf '%s\\n' \"${selection[@]}\" | vaspkit",
                ")",
            ]
        )
    remote_script = "\n".join(
        [
            "set +e",
            f"cd {quote_linux(workdir)}",
            "cd_status=$?",
            "task_exit=$cd_status",
            'if [ "$cd_status" -eq 0 ]; then',
            "  if [ ! -s POSCAR ]; then task_exit=66",
            "  else",
            generation,
            "    task_exit=$?; fi",
            "fi",
            "potcar_exists=0; potcar_non_empty=0; size=0; sha256=",
            "if [ -f POTCAR ]; then",
            "  potcar_exists=1",
            "  size=$(wc -c < POTCAR | tr -d ' ') || size=0",
            "  sha256=$(sha256sum POTCAR | awk '{print $1}') || sha256=",
            '  if [ "$size" -gt 0 ] 2>/dev/null; then potcar_non_empty=1; fi',
            "fi",
            'printf \'__CHEM_POTCAR_RESULT__|exists=%s|non_empty=%s|size=%s|sha256=%s|task_exit=%s\\n\' "$potcar_exists" "$potcar_non_empty" "$size" "$sha256" "$task_exit"',
            'exit "$task_exit"',
        ]
    )
    command = "bash -lc " + quote_linux(remote_script)
    if not arguments.get("write"):
        return {
            "status": "preview",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "profile_receipt": {
                "name": profile,
                "target": target,
                "module": None,
                "executable": "vaspkit",
                "resolution": "remote_login_path",
            },
            "workdir": workdir,
            "command": command,
            "execution_performed": False,
            "files_written": False,
            "potcar_written": False,
            "write_required_for_execution": True,
            "can_promote_to_success": False,
        }
    remote_path = PurePosixPath(workdir)
    remote_root_value = optional_string(arguments.get("remote_root")) or REMOTE_PROJECT_ROOT
    remote_root = PurePosixPath(remote_root_value)
    if (
        not remote_path.is_absolute()
        or ".." in remote_path.parts
        or not remote_path.is_relative_to(remote_root)
        or remote_path == remote_root
    ):
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "command": command,
            "blockers": ["remote_workdir_outside_project_root"],
            "side_effect_level": "P4_remote_write",
            "can_promote_to_success": False,
        }
    authorization = validate_vasp_mutation_authorization(
        arguments,
        action="generate_potcar_default",
        expected_artifacts=["POTCAR"],
    )
    if authorization.get("status") != "authorized":
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "command": command,
            "authorization": authorization,
            "blockers": ["authorization_ticket_required"],
            "side_effect_level": "P4_remote_write",
            "can_promote_to_success": False,
        }
    command = "bash -lc " + quote_linux(remote_script)
    execution = run_remote_process(
        target=target,
        remote_command=command,
        timeout_seconds=int(arguments.get("timeout_seconds") or 600),
        tool_id="generate-potcar-default",
        side_effect_level="P4_remote_write",
    )
    marker = next(
        (
            line.strip()
            for line in str(execution.get("stdout") or "").splitlines()
            if line.startswith("__CHEM_POTCAR_RESULT__|")
        ),
        None,
    )
    fields = {
        key: value
        for key, value in (
            item.split("=", 1) for item in (marker or "").split("|")[1:] if "=" in item
        )
    }
    safe_execution = {
        key: execution.get(key)
        for key in ("status", "exit_code", "duration_seconds", "target", "tool_id", "env_id")
        if key in execution
    }
    size_text = str(fields.get("size") or "")
    sha256 = str(fields.get("sha256") or "")
    try:
        exit_code = int(execution.get("exit_code"))
    except (TypeError, ValueError):
        exit_code = None
    artifact_exists = fields.get("exists") == "1"
    artifact_non_empty = fields.get("non_empty") == "1"
    initial_blockers = []
    try:
        marker_exit_code = int(fields.get("task_exit"))
    except (TypeError, ValueError):
        marker_exit_code = None
    if execution.get("status") != "completed" or exit_code != 0 or marker_exit_code != 0:
        initial_blockers.append("remote_vaspkit_command_failed")
    execution_target = optional_string(execution.get("target"))
    try:
        normalized_execution_target = (
            normalize_remote_target(execution_target) if execution_target else None
        )
    except (TypeError, ValueError):
        normalized_execution_target = None
    if normalized_execution_target != target:
        initial_blockers.append("remote_execution_target_mismatch")
    if not marker:
        initial_blockers.append("remote_vaspkit_receipt_missing")
    if not artifact_exists:
        initial_blockers.append("remote_potcar_missing")
    if not artifact_non_empty or not size_text.isdigit() or int(size_text or 0) <= 0:
        initial_blockers.append("remote_potcar_empty")
    if not re.fullmatch(r"[0-9a-fA-F]{64}", sha256):
        initial_blockers.append("remote_potcar_hash_missing")
    if execution.get("stdout_truncated") is True or execution.get("stderr_truncated") is True:
        initial_blockers.append("remote_vaspkit_receipt_truncated")
    safe_execution = {
        key: execution.get(key)
        for key in ("status", "exit_code", "duration_seconds", "target", "tool_id", "env_id")
        if key in execution
    }
    output_receipt = {
        "path": f"{workdir}/POTCAR",
        "exists": artifact_exists,
        "non_empty": artifact_non_empty,
        "byte_size": int(size_text) if size_text.isdigit() else None,
        "sha256": "sha256:" + sha256.lower() if re.fullmatch(r"[0-9a-fA-F]{64}", sha256) else None,
        "content_redacted": True,
    }
    if initial_blockers:
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "authorization": authorization,
            "execution": safe_execution,
            "command": command,
            "stdout_summary": summarize_remote_process_output(execution.get("stdout")),
            "stderr_summary": summarize_remote_process_output(execution.get("stderr")),
            "exit_code": exit_code,
            "output": output_receipt,
            "blockers": sorted(set(initial_blockers)),
            "side_effect_level": "P4_remote_write",
            "execution_performed": True,
            "files_written": artifact_exists,
            "potcar_written": artifact_exists,
            "can_promote_to_success": False,
        }
    verification = vasp_potcar_verify_order(
        {
            "poscar_path": f"{workdir}/POSCAR",
            "potcar_path": f"{workdir}/POTCAR",
            "backend": "remote",
            "target": target,
            "remote_root": remote_root_value,
            "potential_family": arguments.get("potential_family"),
            "potential_mapping": arguments.get("potential_mapping"),
            "require_complete": True,
            "remote_fixture_mode": arguments.get("remote_fixture_mode"),
            "remote_max_file_bytes": arguments.get("remote_max_file_bytes"),
        }
    )
    blockers = []
    if verification.get("status") != "ok":
        blockers.extend(str(item) for item in verification.get("problems") or [])
        if not verification.get("problems"):
            blockers.append("remote_potcar_order_verification_failed")
    if verification.get("potcar_sha256") != output_receipt["sha256"]:
        blockers.append("remote_potcar_hash_mismatch")
    if not verification.get("species_order") and not verification.get("poscar_symbols"):
        blockers.append("remote_poscar_species_order_unverified")
    if not optional_string(verification.get("potential_family")):
        blockers.append("remote_potential_family_unverified")
    if not verification.get("potential_mapping"):
        blockers.append("remote_potential_mapping_unverified")
    safe_verification = {
        "status": verification.get("status"),
        "species_order": verification.get("species_order") or verification.get("poscar_symbols"),
        "potential_family": verification.get("potential_family"),
        "potential_mapping": verification.get("potential_mapping"),
        "potcar_sha256": verification.get("potcar_sha256"),
        "problems": verification.get("problems") or [],
        "content_redacted": True,
    }
    if blockers:
        return {
            "status": "blocked",
            "backend": "remote",
            "target": target,
            "profile_target": target,
            "profile": profile,
            "workdir": workdir,
            "authorization": authorization,
            "execution": safe_execution,
            "command": command,
            "stdout_summary": summarize_remote_process_output(execution.get("stdout")),
            "stderr_summary": summarize_remote_process_output(execution.get("stderr")),
            "exit_code": exit_code,
            "output": output_receipt,
            "verification": safe_verification,
            "blockers": sorted(set(blockers)),
            "side_effect_level": "P4_remote_write",
            "execution_performed": True,
            "files_written": artifact_exists,
            "potcar_written": artifact_exists,
            "can_promote_to_success": False,
        }
    return {
        "status": "written",
        "backend": "remote",
        "target": target,
        "profile_target": target,
        "profile": profile,
        "profile_receipt": {
            "name": profile,
            "target": target,
            "module": None,
            "executable": "vaspkit",
            "resolution": "remote_login_path",
        },
        "workdir": workdir,
        "authorization": authorization,
        "execution": safe_execution,
        "command": command,
        "stdout_summary": summarize_remote_process_output(execution.get("stdout")),
        "stderr_summary": summarize_remote_process_output(execution.get("stderr")),
        "exit_code": exit_code,
        "output": output_receipt,
        "verification": safe_verification,
        "output_path": f"{workdir}/POTCAR",
        "side_effect_level": "P4_remote_write",
        "execution_performed": True,
        "files_written": True,
        "potcar_written": True,
        "can_promote_to_success": False,
    }


def summarize_remote_process_output(value: object) -> JsonDict:
    text = str(value or "")
    return {
        "byte_count": len(text.encode("utf-8", errors="replace")),
        "line_count": len(text.splitlines()),
        "non_empty": bool(text.strip()),
        "content_redacted": True,
    }


def submit_canonical_vasp_task(arguments: JsonDict) -> JsonDict:
    try:
        request = VaspSubmissionLocatorRequest(**arguments)
    except ValidationError as exc:
        return {
            "status": "BLOCK",
            "blockers": ["invalid_submission_locator_request"],
            "validation_errors": exc.errors(include_url=False),
            "submission_performed": False,
            "resubmission_permitted": True,
            "can_promote_to_success": False,
            "can_release_claim": False,
            "side_effect_level": "P0_readonly",
        }
    service = _vasp_submission_service
    if service is None:
        try:
            factory = (
                _vasp_submission_service_factory
                or _vasp_submission_service_factory_from_environment()
            )
            service = factory(request)
        except Exception as exc:
            blocker = getattr(exc, "blocker", "vasp_submission_service_bootstrap_failed")
            return _blocked_vasp_submission_payload(str(blocker))

    result = service.submit(request)
    payload = result.model_dump(mode="json")
    payload["side_effect_level"] = (
        "P5_remote_scheduler_write"
        if payload.get("submission_attempted") or payload.get("submission_performed")
        else "P0_readonly"
    )
    return payload


def _vasp_submission_service_factory_from_environment() -> Callable[
    [VaspSubmissionLocatorRequest], _VaspSubmissionServicePort
]:
    factory_path = os.environ.get(
        "CHEM_COMPUTE_VASP_SUBMISSION_SERVICE_FACTORY",
        "vasp_submission_factory:build_vasp_submission_service",
    ).strip()
    module_name, separator, attribute_name = factory_path.partition(":")
    if not separator or not module_name or not attribute_name:
        raise RuntimeError("VASP submission service factory is invalid")
    module = importlib.import_module(module_name)
    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise TypeError("VASP submission service factory is unavailable")
    return factory


def _blocked_vasp_submission_payload(blocker: str) -> JsonDict:
    return {
        "status": "BLOCK",
        "blockers": [blocker],
        "submission_performed": False,
        "resubmission_permitted": True,
        "can_promote_to_success": False,
        "can_release_claim": False,
        "side_effect_level": "P0_readonly",
    }


def build_vasp_submit_preflight(
    arguments: JsonDict,
    *,
    backend: str,
    workdir: str,
    local_workdir: Path | None,
    family: str,
    logical_task_id: str,
) -> JsonDict:
    remote_backend = is_remote_backend(backend)
    input_summary = vasp_validate_input_set(
        {
            "backend": backend,
            "target": arguments.get("target"),
            "workdir": workdir,
            "remote_fixture_mode": arguments.get("remote_fixture_mode"),
            "remote_max_file_bytes": arguments.get("remote_max_file_bytes"),
        }
    )
    required_input_names = {"INCAR", "KPOINTS", "POSCAR", "POTCAR"}
    remote_file_metadata = (input_summary.get("remote") or {}).get("files")
    missing_remote_inputs = (
        sorted(
            str(item.get("name"))
            for item in remote_file_metadata
            if isinstance(item, dict)
            and item.get("name") in required_input_names
            and not item.get("exists")
        )
        if remote_backend
        and (input_summary.get("remote") or {}).get("status") == "ok"
        and isinstance(remote_file_metadata, list)
        else []
    )
    if missing_remote_inputs:
        return {
            "status": "BLOCK",
            "backend": backend,
            "workdir": workdir,
            "blockers": ["input_staging_required"],
            "categories": {
                "missing_metadata": False,
                "missing_provenance": False,
                "scientific_blocker": False,
            },
            "input_set": {
                "status": input_summary["status"],
                "problems": input_summary.get("problems", []),
                "warnings": input_summary.get("warnings", []),
            },
            "input_staging": {
                "required": True,
                "status": "required",
                "missing": missing_remote_inputs,
                "next_step": (
                    "先把已生成的输入文件物化到该远端目录, 逐文件核对读回结果, 再重新运行本预检。"
                ),
                "execution_order": [
                    "local_input_generation",
                    "remote_input_staging",
                    "remote_readback_verification",
                    "submission_preflight",
                    "scheduler_submit",
                ],
            },
            "can_promote_to_success": False,
        }
    dag = vasp_task_dependency_dag_check(
        {
            **arguments,
            "backend": backend,
            "workdir": workdir,
            "task_family": family,
            "stage": family,
        }
    )
    canonical = vasp_canonical_directory_check(
        {
            "backend": backend,
            "workdir": workdir,
            "campaign_root": arguments.get("campaign_root") or path_parent(workdir),
            "logical_task_id": logical_task_id,
            "task_family": family,
            "naming_policy": arguments.get("naming_policy"),
        }
    )
    family_workdir = local_workdir
    if family_workdir is None and input_summary.get("snapshot_workdir"):
        family_workdir = Path(str(input_summary["snapshot_workdir"]))
    family_check_arguments = {
        "backend": "local",
        "workdir": str(family_workdir) if family_workdir is not None else workdir,
        "task_family": family,
        "mode": "preflight",
    }
    remote_files = (input_summary.get("remote") or {}).get("files")
    if isinstance(remote_files, list):
        family_check_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in remote_files
            if isinstance(item, dict) and item.get("name")
        }
    family_check = (
        vasp_task_family_check(family_check_arguments)
        if family_workdir is not None
        else {
            "status": "needs_attention",
            "mode": "preflight",
            "task_family": family,
            "blockers": ["family_preflight_snapshot_missing"],
            "warnings": [],
            "details": {},
        }
    )
    blockers: list[str] = []
    categories = {
        "missing_metadata": False,
        "missing_provenance": False,
        "scientific_blocker": False,
    }
    if input_summary["status"] != "ok":
        blockers.append("input_set_invalid")
        categories["scientific_blocker"] = True
    if dag["status"] in {"BLOCK", "FAIL"}:
        blockers.append("dependency_dag_failed")
        categories["scientific_blocker"] = True
    if canonical["status"] in {"BLOCK", "FAIL"} or not canonical.get("is_canonical", True):
        blockers.append("canonical_directory_invalid")
    if family_check["status"] != "ok":
        blockers.append("family_preflight_failed")
        categories["scientific_blocker"] = True
    structure_preflight = build_vasp_submit_structure_preflight_gate(
        arguments, family=family, family_workdir=family_workdir
    )
    if structure_preflight["status"] != "PASS":
        structure_preflight_status = str(structure_preflight.get("status") or "").upper()
        optional_warning_only = (
            structure_preflight.get("required_for_task_family") is False
            and structure_preflight_status == "REVIEW"
            and not structure_preflight.get("problems")
        )
        if not optional_warning_only:
            blockers.append("structure_preflight_failed")
            categories["scientific_blocker"] = True
    structure_package = build_vasp_submit_structure_package_gate(arguments, family=family)
    if structure_package["status"] != "PASS":
        blockers.append("structure_package_missing")
        categories["scientific_blocker"] = True
    input_bundle = build_vasp_submit_input_bundle_gate(arguments)
    if input_bundle["status"] != "PASS":
        blockers.append("input_bundle_gate_missing")
        categories["scientific_blocker"] = True
    decision_source = build_vasp_submit_decision_source_gate(arguments)
    if decision_source["status"] != "PASS":
        blockers.append("decision_source_missing")
        categories["scientific_blocker"] = True
    parameter_reason_coverage = build_vasp_submit_parameter_reason_gate(
        arguments,
        family=family,
        family_workdir=family_workdir,
    )
    if parameter_reason_coverage["gate_status"] != "PASS":
        blockers.append("parameter_reason_coverage_failed")
        categories["scientific_blocker"] = True
    submit_chain_consistency = build_vasp_submit_chain_consistency_gate(
        structure_package=structure_package,
        input_bundle=input_bundle,
        decision_source=decision_source,
    )
    if submit_chain_consistency["status"] != "PASS":
        blockers.append("submit_chain_consistency_failed")
        categories["scientific_blocker"] = True
    if not remote_backend and local_workdir is not None:
        metadata = read_vasp_metadata(local_workdir, arguments.get("metadata_path"))
        categories["missing_metadata"] = not bool(metadata)
        provenance = build_provenance_summary(local_workdir, metadata, {"findings": []})
        categories["missing_provenance"] = bool(provenance.get("missing_refs"))
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "backend": backend,
        "workdir": path_display(workdir, local_workdir),
        "blockers": blockers,
        "categories": categories,
        "input_set": {
            "status": input_summary["status"],
            "problems": input_summary.get("problems", []),
            "warnings": input_summary.get("warnings", []),
        },
        "input_staging": {
            "required": bool(missing_remote_inputs),
            "status": "required" if missing_remote_inputs else "ready",
            "missing": sorted(set(missing_remote_inputs)),
            "next_step": (
                "materialize the approved input bundle, verify remote readback, then rerun "
                "this preflight"
                if missing_remote_inputs
                else None
            ),
            "execution_order": [
                "local_input_generation",
                "remote_input_staging",
                "remote_readback_verification",
                "submission_preflight",
                "scheduler_submit",
            ],
        },
        "dependency_dag": {
            "status": dag["status"],
            "findings": dag.get("findings", []),
            "dependencies": dag.get("dependencies", []),
        },
        "family_check": {
            "status": family_check["status"],
            "mode": family_check["mode"],
            "task_family": family_check["task_family"],
            "blockers": family_check.get("blockers", []),
            "warnings": family_check.get("warnings", []),
            "details": family_check.get("details", {}),
        },
        "structure_preflight": structure_preflight,
        "structure_package": structure_package,
        "input_bundle": input_bundle,
        "decision_source": decision_source,
        "parameter_reason_coverage": parameter_reason_coverage,
        "submit_chain_consistency": submit_chain_consistency,
        "canonical_directory": {
            "status": canonical["status"],
            "is_canonical": canonical.get("is_canonical"),
            "canonical_workdir": canonical.get("canonical_workdir"),
            "duplicate_dirs": canonical.get("duplicate_dirs", []),
            "findings": canonical.get("findings", []),
        },
        "can_promote_to_success": False,
    }


def build_vasp_submit_parameter_reason_gate(
    arguments: JsonDict, *, family: str, family_workdir: Path | None
) -> JsonDict:
    if family_workdir is None or not (family_workdir / "INCAR").is_file():
        return {
            "schema_version": "chem_compute_vasp_parameter_reason_coverage.v1",
            "engine": "vasp",
            "task_family": family,
            "critical_parameter_names": [],
            "covered_parameters": [],
            "missing_parameters": [],
            "decision_source_gate": {"status": "BLOCK", "mode": "missing"},
            "gate_status": "BLOCK",
            "blockers": ["parameter_reason_incar_snapshot_missing"],
            "qualification_ceiling": "parameter_reason_audit_only",
            "publication_ready": False,
            "can_promote_to_success": False,
        }
    decision_refs = {
        name: arguments.get(name)
        for name in [
            "research_decision_package_ref",
            "method_decision_ref",
            "modeling_decision_ref",
            "parameter_decision_set_ref",
        ]
    }
    return vasp_parameter_reason_coverage(
        {
            "task_family": family,
            "incar": parse_incar(family_workdir / "INCAR"),
            "parameter_reasons": arguments.get("parameter_reasons") or {},
            "decision_refs": decision_refs,
            "manual_reproduction_contract": arguments.get("manual_reproduction_contract"),
        }
    )


def build_vasp_submit_chain_consistency_gate(
    *,
    structure_package: JsonDict,
    input_bundle: JsonDict,
    decision_source: JsonDict,
) -> JsonDict:
    method_profile_ref = optional_string(decision_source.get("method_decision_ref"))
    if decision_source.get("mode") == "manual_reproduction":
        method_profile_ref = None
    return build_vasp_chain_consistency_gate(
        structure_package_ref=optional_string(structure_package.get("structure_package_ref")),
        input_bundle_ref=optional_string(input_bundle.get("input_bundle_ref")),
        method_profile_ref=method_profile_ref,
        structure_package_summary=structure_package.get("structure_package_summary"),
        input_bundle_summary=input_bundle.get("input_bundle_summary"),
        mismatch_prefix="submit_chain",
        require_method_chain=decision_source.get("mode") != "manual_reproduction",
    )


def build_vasp_chain_consistency_gate(
    *,
    structure_package_ref: str | None,
    input_bundle_ref: str | None,
    method_profile_ref: str | None,
    structure_package_summary: object,
    input_bundle_summary: object,
    mismatch_prefix: str,
    require_method_chain: bool = True,
) -> JsonDict:
    structure_summary = summary_dict(structure_package_summary)
    input_summary = summary_dict(input_bundle_summary)
    canonical_structure_hash = optional_string(structure_summary.get("canonical_structure_hash"))
    poscar_content_hash = optional_string(input_summary.get("poscar_content_hash"))
    structure_summary_ref = optional_string(structure_summary.get("structure_package_ref"))
    input_summary_ref = optional_string(input_summary.get("input_bundle_ref"))
    blockers: list[str] = []
    missing = []
    if not structure_package_ref:
        missing.append("structure_package_ref")
    if not input_bundle_ref:
        missing.append("input_bundle_ref")
    if require_method_chain and not method_profile_ref:
        missing.append("method_profile_ref")
    if not structure_summary_ref:
        missing.append("structure_package_summary.structure_package_ref")
    if not input_summary_ref:
        missing.append("input_bundle_summary.input_bundle_ref")
    if missing:
        blockers.append(f"{mismatch_prefix}_refs_missing")
    if (
        structure_package_ref
        and structure_summary_ref
        and structure_package_ref != structure_summary_ref
    ):
        blockers.append("structure_package_ref_mismatch")
    if input_bundle_ref and input_summary_ref and input_bundle_ref != input_summary_ref:
        blockers.append("input_bundle_ref_mismatch")
    if (
        canonical_structure_hash
        and poscar_content_hash
        and canonical_structure_hash != poscar_content_hash
    ):
        blockers.append("structure_input_poscar_hash_mismatch")
    structure_key = ref_chain_key(structure_package_ref)
    input_key = ref_chain_key(input_bundle_ref)
    method_key = ref_chain_key(method_profile_ref)
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "structure_package_ref": structure_package_ref,
        "structure_package_summary_ref": structure_summary_ref,
        "input_bundle_ref": input_bundle_ref,
        "input_bundle_summary_ref": input_summary_ref,
        "canonical_structure_hash": canonical_structure_hash,
        "poscar_content_hash": poscar_content_hash,
        "method_profile_ref": method_profile_ref,
        "method_chain_required": require_method_chain,
        "chain_keys": {
            "structure": structure_key,
            "input": input_key,
            "method": method_key,
        },
        "consistency_model": "self_summary_ref_alignment",
        "cross_artifact_suffix_matching_required": False,
        "missing_refs": missing,
        "blockers": sorted(set(blockers)),
        "evidence_ceiling": "developer_tool_chain_consistency_only",
        "qualification_boundary": (
            "This gate checks bounded MCP handoff ref consistency only; it does not "
            "resolve refs, approve final inputs, submit real compute, or release claims"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def ref_chain_key(ref: str | None) -> str | None:
    if not ref:
        return None
    value = str(ref)
    if ":" in value:
        return value.rsplit(":", 1)[1]
    return value


def build_vasp_submit_structure_preflight_gate(
    arguments: JsonDict, *, family: str, family_workdir: Path | None
) -> JsonDict:
    required = family in STRUCTURE_PACKAGE_REQUIRED_FAMILIES
    if family_workdir is None:
        return {
            "status": "BLOCK" if required else "PASS",
            "task_family": family,
            "required_for_task_family": required,
            "structure_path": None,
            "structure_source": None,
            "problems": ["structure_preflight_snapshot_missing"] if required else [],
            "warnings": [],
            "preflight": None,
            "evidence_ceiling": "developer_tool_structure_preflight_only",
            "qualification_boundary": (
                "VASP safe-submit requires a task-family structure preflight for "
                "structure-sensitive families before scheduler submission; this is not "
                "final input approval or claim evidence"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    if family == "adsorption":
        contract_problems = adsorption_submit_contract_problems(arguments)
        if contract_problems:
            return {
                "status": "BLOCK",
                "task_family": family,
                "required_for_task_family": True,
                "structure_path": str(family_workdir / "POSCAR"),
                "structure_source": None,
                "problems": contract_problems,
                "warnings": [],
                "preflight": None,
                "evidence_ceiling": "developer_tool_structure_preflight_only",
                "qualification_boundary": (
                    "Adsorption safe-submit requires explicit atom groups, geometry "
                    "thresholds, selective dynamics, and an exact fixed-atom mask"
                ),
                "can_promote_to_success": False,
                "publication_ready": False,
            }
    preflight = build_structure_preflight_section(
        family_workdir,
        {
            **arguments,
            "task_family": family,
            "stage": family,
            "structure_preflight": True,
        },
    )
    if preflight is None:
        return {
            "status": "BLOCK" if required else "PASS",
            "task_family": family,
            "required_for_task_family": required,
            "structure_path": None,
            "structure_source": None,
            "problems": ["structure_preflight_missing"] if required else [],
            "warnings": [],
            "preflight": None,
            "evidence_ceiling": "developer_tool_structure_preflight_only",
            "qualification_boundary": (
                "VASP safe-submit requires a task-family structure preflight for "
                "structure-sensitive families before scheduler submission; this is not "
                "final input approval or claim evidence"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    status = structure_preflight_audit_status(preflight)
    return {
        "status": status,
        "task_family": family,
        "required_for_task_family": required,
        "structure_path": preflight.get("structure_path"),
        "structure_source": preflight.get("structure_source"),
        "problems": preflight.get("problems", []),
        "warnings": preflight.get("warnings", []),
        "preflight": preflight,
        "evidence_ceiling": "developer_tool_structure_preflight_only",
        "qualification_boundary": (
            "VASP safe-submit requires a task-family structure preflight for "
            "structure-sensitive families before scheduler submission; this is not "
            "final input approval or claim evidence"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def adsorption_submit_contract_problems(arguments: JsonDict) -> list[str]:
    problems: list[str] = []
    policy = arguments.get("selective_dynamics_policy")
    if isinstance(policy, dict):
        groups = policy.get("groups")
        roles = [
            group.get("role")
            for group in groups
            if isinstance(group, dict)
        ] if isinstance(groups, list) else []
        if roles.count("adsorbate") != 1:
            problems.append("selective_dynamics_policy_adsorbate_group_required")
    else:
        for field in ["adsorbate_indices", "slab_indices", "fixed_layer_indices"]:
            value = arguments.get(field)
            if not isinstance(value, list) or not value:
                problems.append(f"{field}_required")
    if policy is None and arguments.get("require_selective_dynamics") is not True:
        problems.append("selective_dynamics_requirement_missing")
    for field in [
        "min_adsorbate_height",
        "min_adsorbate_slab_distance",
        "min_lateral_image_distance",
        "min_vacuum_thickness",
    ]:
        value = arguments.get(field)
        if value is None:
            problems.append(f"{field}_required")
            continue
        try:
            positive = float(value) > 0
        except (TypeError, ValueError):
            positive = False
        if not positive:
            problems.append(f"{field}_invalid")
    return problems


def build_vasp_submit_input_bundle_gate(arguments: JsonDict) -> JsonDict:
    required_ref_fields = [
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "final_input_materialization_preflight_ref",
        "materialization_authorization_preview_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    gate_status = (optional_string(arguments.get("input_bundle_gate_status")) or "").upper()
    summary_workdir = None
    if not is_remote_backend(resolve_vasp_backend(arguments)):
        summary_workdir = optional_string(arguments.get("workdir"))
    summary_check = verify_vasp_input_bundle_summary(
        arguments.get("input_bundle_summary"),
        refs=refs,
        gate_status=gate_status,
        workdir=summary_workdir,
        task_family=optional_string(arguments.get("task_family")),
    )
    blockers = []
    if missing:
        blockers.append("input_bundle_refs_missing")
    if gate_status not in {"PASS", "OK"}:
        blockers.append("input_bundle_gate_not_passed")
    if summary_check["status"] != "PASS":
        blockers.append("input_bundle_summary_missing")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "input_bundle_ref": refs["input_bundle_ref"],
        "input_bundle_manifest_ref": refs["input_bundle_manifest_ref"],
        "input_bundle_gate_ref": refs["input_bundle_gate_ref"],
        "input_bundle_gate_status": gate_status or None,
        "final_input_materialization_preflight_ref": refs[
            "final_input_materialization_preflight_ref"
        ],
        "materialization_authorization_preview_ref": refs[
            "materialization_authorization_preview_ref"
        ],
        "missing_refs": missing,
        "summary_verified": summary_check["status"] == "PASS",
        "input_bundle_summary": summary_check["summary"],
        "potcar_summary": summary_check["potcar_summary"],
        "summary_blockers": summary_check["blockers"],
        "blockers": sorted(set(blockers + summary_check["blockers"])),
        "evidence_ceiling": "developer_tool_input_bundle_handoff_only",
        "qualification_boundary": (
            "VASP safe-submit requires bounded input bundle and final-input/materialization "
            "preflight refs plus a machine-checkable input/POTCAR summary before scheduler "
            "submission; these refs and summaries are not final input approval, POTCAR content "
            "approval, materialization permission, or claim evidence"
        ),
        "final_input_approved": False,
        "materialization_permitted": False,
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def verify_vasp_input_bundle_summary(
    summary: object,
    *,
    refs: dict[str, str | None],
    gate_status: str,
    workdir: str | None,
    task_family: str | None = None,
) -> JsonDict:
    if not isinstance(summary, dict):
        return {
            "status": "BLOCK",
            "summary": None,
            "potcar_summary": None,
            "blockers": ["input_bundle_summary_missing"],
        }
    blockers: list[str] = []
    for field in [
        "input_bundle_ref",
        "input_bundle_manifest_ref",
        "input_bundle_gate_ref",
        "final_input_materialization_preflight_ref",
        "materialization_authorization_preview_ref",
    ]:
        value = optional_string(summary.get(field))
        if value and refs[field] and value != refs[field]:
            blockers.append(f"{field}_summary_mismatch")
    summary_gate_status = (optional_string(summary.get("input_bundle_gate_status")) or "").upper()
    if summary_gate_status not in {"PASS", "OK"} or summary_gate_status != gate_status:
        blockers.append("input_bundle_gate_status_mismatch")
    materialization_preflight = summary_dict(summary.get("materialization_preflight"))
    if (
        optional_string(materialization_preflight.get("preflight_ref"))
        != refs["final_input_materialization_preflight_ref"]
    ):
        blockers.append("materialization_preflight_ref_mismatch")
    preflight_status = (optional_string(materialization_preflight.get("status")) or "").upper()
    if preflight_status not in {"PASS", "OK"}:
        blockers.append("materialization_preflight_not_passed")
    if materialization_preflight.get("final_input_approved") is True:
        blockers.append("final_input_approval_claimed")
    if materialization_preflight.get("materialization_permitted") is True:
        blockers.append("materialization_permission_claimed")
    authorization_preview = summary_dict(summary.get("materialization_authorization_preview"))
    if (
        optional_string(authorization_preview.get("authorization_preview_ref"))
        != refs["materialization_authorization_preview_ref"]
    ):
        blockers.append("materialization_authorization_preview_ref_mismatch")
    if authorization_preview.get("materialization_permitted") is True:
        blockers.append("authorization_preview_materialization_permission_claimed")
    file_manifest = summary_dict(summary.get("file_manifest"))
    required_files = ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]
    for name in required_files:
        if not isinstance(file_manifest.get(name), dict):
            blockers.append(f"{name.lower()}_manifest_missing")
    if workdir:
        workdir_path = Path(workdir)
        blockers.extend(validate_vasp_input_manifest_against_workdir(file_manifest, workdir_path))
        identity_manifest = summary_dict(summary.get("input_identity_manifest"))
        if not identity_manifest:
            blockers.append("input_identity_manifest_missing")
        else:
            actual_identity = build_vasp_input_identity_manifest(
                file_manifest=build_vasp_input_file_manifest(workdir_path),
                task_family=task_family
                or optional_string(identity_manifest.get("task_family"))
                or "unspecified",
                poscar_path=workdir_path / "POSCAR",
                potcar_path=workdir_path / "POTCAR",
            )
            blockers.extend(str(item) for item in actual_identity.get("blockers") or [])
            identity_check = validate_vasp_input_identity_manifest(
                expected_manifest=identity_manifest,
                actual_manifest=actual_identity,
                workdir=workdir_path,
                task_family=task_family,
            )
            blockers.extend(identity_check["blockers"])
    potcar_summary = verify_vasp_potcar_safe_summary(
        summary.get("potcar_summary"),
        file_manifest=file_manifest,
        workdir=workdir,
    )
    if potcar_summary["status"] != "PASS":
        blockers.extend(potcar_summary["blockers"])
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": compact_vasp_input_bundle_summary(summary),
        "potcar_summary": potcar_summary["summary"],
        "blockers": sorted(set(blockers)),
    }


def validate_vasp_input_manifest_against_workdir(
    file_manifest: JsonDict, workdir: Path
) -> list[str]:
    blockers: list[str] = []
    for name in ["INCAR", "KPOINTS", "POSCAR", "POTCAR"]:
        path = workdir / name
        manifest = summary_dict(file_manifest.get(name))
        if not path.exists() or not path.is_file():
            blockers.append(f"{name.lower()}_file_missing")
            continue
        expected_hash = optional_string(manifest.get("content_hash"))
        if expected_hash and expected_hash != file_sha256_ref(path):
            blockers.append(f"{name.lower()}_hash_mismatch")
        expected_size = positive_int(manifest.get("byte_size"), default=-1)
        if expected_size > 0 and expected_size != path.stat().st_size:
            blockers.append(f"{name.lower()}_byte_size_mismatch")
    return blockers


def verify_vasp_potcar_safe_summary(
    summary: object,
    *,
    file_manifest: JsonDict,
    workdir: str | None,
) -> JsonDict:
    if not isinstance(summary, dict):
        return {
            "status": "BLOCK",
            "summary": None,
            "blockers": ["potcar_summary_missing"],
        }
    blockers: list[str] = []
    content_preview = summary.get("content_preview")
    if content_preview is not None and content_preview != "":
        blockers.append("potcar_content_not_redacted")
    if summary.get("licensed_material") is not True:
        blockers.append("potcar_license_boundary_missing")
    if summary.get("content_redacted") is not True:
        blockers.append("potcar_content_not_redacted")
    potcar_manifest = summary_dict(file_manifest.get("POTCAR"))
    manifest_hash = optional_string(potcar_manifest.get("content_hash"))
    summary_hash = optional_string(summary.get("content_hash"))
    if not summary_hash:
        blockers.append("potcar_hash_missing")
    if manifest_hash and summary_hash and manifest_hash != summary_hash:
        blockers.append("potcar_manifest_hash_mismatch")
    manifest_size = positive_int(potcar_manifest.get("byte_size"), default=-1)
    summary_size = positive_int(summary.get("byte_size"), default=-1)
    if manifest_size > 0 and summary_size > 0 and manifest_size != summary_size:
        blockers.append("potcar_manifest_size_mismatch")
    problems = summary.get("problems")
    if isinstance(problems, list) and problems:
        blockers.extend(str(problem) for problem in problems)
    poscar_symbols = [str(item) for item in summary.get("poscar_symbols") or []]
    potcar_symbols = [str(item) for item in summary.get("potcar_symbols") or []]
    if not poscar_symbols:
        blockers.append("potcar_poscar_symbols_missing")
    if not potcar_symbols:
        blockers.append("potcar_symbols_missing")
    if poscar_symbols and potcar_symbols and poscar_symbols != potcar_symbols:
        blockers.append("potcar_symbol_order_mismatch")
    if workdir:
        local_order = vasp_potcar_verify_order(
            {
                "poscar_path": str(Path(workdir) / "POSCAR"),
                "potcar_path": str(Path(workdir) / "POTCAR"),
            }
        )
        if local_order["status"] != "ok":
            blockers.extend(str(problem) for problem in local_order.get("problems", []))
        if poscar_symbols and local_order.get("poscar_symbols") != poscar_symbols:
            blockers.append("potcar_poscar_symbols_workdir_mismatch")
        if potcar_symbols and local_order.get("potcar_symbols") != potcar_symbols:
            blockers.append("potcar_symbols_workdir_mismatch")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": compact_vasp_potcar_summary(summary),
        "blockers": sorted(set(blockers)),
    }


def compact_vasp_input_bundle_summary(summary: JsonDict) -> JsonDict:
    file_manifest = summary_dict(summary.get("file_manifest"))
    poscar_manifest = summary_dict(file_manifest.get("POSCAR"))
    return {
        "input_bundle_ref": optional_string(summary.get("input_bundle_ref")),
        "input_bundle_manifest_ref": optional_string(summary.get("input_bundle_manifest_ref")),
        "input_bundle_gate_ref": optional_string(summary.get("input_bundle_gate_ref")),
        "final_input_materialization_preflight_ref": optional_string(
            summary.get("final_input_materialization_preflight_ref")
        ),
        "materialization_authorization_preview_ref": optional_string(
            summary.get("materialization_authorization_preview_ref")
        ),
        "has_materialization_preflight": isinstance(summary.get("materialization_preflight"), dict),
        "has_materialization_authorization_preview": isinstance(
            summary.get("materialization_authorization_preview"), dict
        ),
        "file_manifest_names": sorted(str(name) for name in file_manifest),
        "poscar_content_hash": optional_string(poscar_manifest.get("content_hash")),
        "input_manifest_sha256": optional_string(
            summary_dict(summary.get("input_identity_manifest")).get("manifest_sha256")
        ),
        "task_family": optional_string(
            summary_dict(summary.get("input_identity_manifest")).get("task_family")
        ),
        "potential_family": optional_string(
            summary_dict(summary.get("input_identity_manifest")).get("potential_family")
        ),
        "species_order": [
            str(item)
            for item in summary_dict(summary.get("input_identity_manifest")).get("species_order")
            or []
        ],
        "has_potcar_summary": isinstance(summary.get("potcar_summary"), dict),
    }


def compact_vasp_potcar_summary(summary: JsonDict) -> JsonDict:
    return {
        "status": optional_string(summary.get("status")),
        "potcar_spec_ref": optional_string(summary.get("potcar_spec_ref")),
        "poscar_symbols": [str(item) for item in summary.get("poscar_symbols") or []],
        "potcar_symbols": [str(item) for item in summary.get("potcar_symbols") or []],
        "species_order": [str(item) for item in summary.get("species_order") or []],
        "potential_family": optional_string(summary.get("potential_family")),
        "potential_mapping": summary.get("potential_mapping"),
        "entry_count": positive_int(summary.get("entry_count"), default=0),
        "content_hash": optional_string(summary.get("content_hash")),
        "byte_size": positive_int(summary.get("byte_size"), default=0),
        "licensed_material": summary.get("licensed_material") is True,
        "content_redacted": summary.get("content_redacted") is True
        and summary.get("content_preview") in (None, ""),
    }


def build_vasp_submit_decision_source_gate(arguments: JsonDict) -> JsonDict:
    c2_ref_fields = [
        "research_decision_package_ref",
        "method_decision_ref",
        "modeling_decision_ref",
        "parameter_decision_set_ref",
    ]
    c2_refs = {field: optional_string(arguments.get(field)) for field in c2_ref_fields}
    missing_c2 = [field for field, value in c2_refs.items() if not value]
    manual_mode = arguments.get("manual_reproduction_mode") is True
    manual_ref_fields = [
        "manual_parameter_source_ref",
        "manual_user_parameter_ref",
        "manual_reproduction_qualification_ceiling",
    ]
    manual_refs = {field: optional_string(arguments.get(field)) for field in manual_ref_fields}
    missing_manual = [field for field, value in manual_refs.items() if not value]
    forbid_auto_upgrade = arguments.get("manual_reproduction_forbid_auto_upgrade") is True
    if not missing_c2 and not manual_mode:
        return {
            "status": "PASS",
            "mode": "research_decision_package",
            **c2_refs,
            "missing_refs": [],
            "blockers": [],
            "evidence_ceiling": "developer_tool_submit_gate_only",
            "qualification_boundary": (
                "C2 decision refs are carried as submit gate refs only; they are not revalidated "
                "against a persistent decision store by this MCP tool"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    if manual_mode and not missing_manual and forbid_auto_upgrade:
        return {
            "status": "PASS",
            "mode": "manual_reproduction",
            "manual_parameter_source_ref": manual_refs["manual_parameter_source_ref"],
            "manual_user_parameter_ref": manual_refs["manual_user_parameter_ref"],
            "manual_reproduction_qualification_ceiling": manual_refs[
                "manual_reproduction_qualification_ceiling"
            ],
            "forbid_auto_upgrade": True,
            "missing_refs": [],
            "blockers": [],
            "evidence_ceiling": manual_refs["manual_reproduction_qualification_ceiling"],
            "qualification_boundary": (
                "Manual reproduction mode carries user-supplied parameter/source refs only; "
                "it cannot auto-upgrade to C2 approval, final input approval, or claim evidence"
            ),
            "can_promote_to_success": False,
            "publication_ready": False,
        }
    blockers = []
    if missing_c2:
        blockers.append("c2_decision_refs_missing")
    if manual_mode and missing_manual:
        blockers.append("manual_reproduction_refs_missing")
    if manual_mode and not forbid_auto_upgrade:
        blockers.append("manual_reproduction_auto_upgrade_not_forbidden")
    if not manual_mode:
        blockers.append("manual_reproduction_mode_not_enabled")
    return {
        "status": "BLOCK",
        "mode": "manual_reproduction" if manual_mode else "missing",
        **c2_refs,
        "manual_parameter_source_ref": manual_refs["manual_parameter_source_ref"],
        "manual_user_parameter_ref": manual_refs["manual_user_parameter_ref"],
        "manual_reproduction_qualification_ceiling": manual_refs[
            "manual_reproduction_qualification_ceiling"
        ],
        "forbid_auto_upgrade": forbid_auto_upgrade,
        "missing_refs": missing_c2 if not manual_mode else missing_manual,
        "blockers": blockers,
        "evidence_ceiling": "blocked_before_submit",
        "qualification_boundary": (
            "VASP safe-submit requires complete C2 decision refs or an explicit manual "
            "reproduction contract before scheduler submission"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def build_vasp_submit_structure_package_gate(arguments: JsonDict, *, family: str) -> JsonDict:
    required = family in STRUCTURE_PACKAGE_REQUIRED_FAMILIES
    required_ref_fields = [
        "structure_package_ref",
        "source_artifact_ref",
        "canonical_object_ref",
        "conversion_receipt_ref",
        "lineage_ref",
        "task_family_structure_gate_ref",
    ]
    refs = {field: optional_string(arguments.get(field)) for field in required_ref_fields}
    missing = [field for field, value in refs.items() if not value]
    refs_supplied = any(refs.values())
    gate_status = (
        optional_string(arguments.get("task_family_structure_gate_status")) or ""
    ).upper()
    summary_check = verify_vasp_structure_package_summary(
        arguments.get("structure_package_summary"),
        refs=refs,
        family=family,
        gate_status=gate_status,
    )
    blockers = []
    if required and missing:
        blockers.append("structure_package_refs_missing")
    if required and gate_status not in {"PASS", "OK"}:
        blockers.append("task_family_structure_gate_not_passed")
    if (required or refs_supplied) and summary_check["status"] != "PASS":
        blockers.append("structure_package_summary_missing")
    status = "PASS" if not blockers else "BLOCK"
    return {
        "status": status,
        "task_family": family,
        "required_for_task_family": required,
        "structure_package_ref": refs["structure_package_ref"],
        "source_artifact_ref": refs["source_artifact_ref"],
        "canonical_object_ref": refs["canonical_object_ref"],
        "conversion_receipt_ref": refs["conversion_receipt_ref"],
        "lineage_ref": refs["lineage_ref"],
        "task_family_structure_gate_ref": refs["task_family_structure_gate_ref"],
        "task_family_structure_gate_status": gate_status or None,
        "summary_verified": summary_check["status"] == "PASS",
        "structure_package_summary": summary_check["summary"],
        "missing_refs": missing,
        "summary_blockers": summary_check["blockers"],
        "blockers": blockers + summary_check["blockers"],
        "evidence_ceiling": "developer_tool_structure_handoff_only",
        "qualification_boundary": (
            "VASP safe-submit requires MCP structure handoff refs for structure-sensitive families; "
            "these refs and summaries are not final input approval or claim evidence"
        ),
        "can_promote_to_success": False,
        "publication_ready": False,
    }


def verify_vasp_structure_package_summary(
    summary: object,
    *,
    refs: dict[str, str | None],
    family: str,
    gate_status: str,
) -> JsonDict:
    if not isinstance(summary, dict):
        return {
            "status": "BLOCK",
            "summary": None,
            "blockers": ["structure_package_summary_missing"],
        }
    blockers: list[str] = []
    package_ref = optional_string(summary.get("structure_package_ref"))
    if package_ref and package_ref != refs["structure_package_ref"]:
        blockers.append("structure_package_ref_mismatch")
    for field in [
        "source_artifact_ref",
        "canonical_object_ref",
        "conversion_receipt_ref",
        "lineage_ref",
        "task_family_structure_gate_ref",
    ]:
        value = optional_string(summary.get(field))
        if value and refs[field] and value != refs[field]:
            blockers.append(f"{field}_mismatch")
    source_artifact = summary_dict(summary.get("source_artifact"))
    canonical_object = summary_dict(summary.get("canonical_object"))
    conversion_receipt = summary_dict(summary.get("conversion_receipt"))
    lineage = summary_dict(summary.get("lineage"))
    gate = summary_dict(summary.get("task_family_structure_gate"))
    manifest = summary_dict(summary.get("handoff_manifest"))
    if source_artifact.get("source_artifact_ref") != refs["source_artifact_ref"]:
        blockers.append("source_artifact_summary_mismatch")
    if canonical_object.get("canonical_object_id") != refs["canonical_object_ref"]:
        blockers.append("canonical_object_summary_mismatch")
    if canonical_object.get("source_artifact_ref") != refs["source_artifact_ref"]:
        blockers.append("canonical_source_ref_mismatch")
    if conversion_receipt.get("conversion_receipt_id") != refs["conversion_receipt_ref"]:
        blockers.append("conversion_receipt_summary_mismatch")
    if conversion_receipt.get("input_ref") != refs["source_artifact_ref"]:
        blockers.append("conversion_receipt_input_mismatch")
    if conversion_receipt.get("output_ref") != refs["canonical_object_ref"]:
        blockers.append("conversion_receipt_output_mismatch")
    if lineage.get("lineage_ref") != refs["lineage_ref"]:
        blockers.append("lineage_summary_mismatch")
    parent_refs = lineage.get("parent_refs")
    if not isinstance(parent_refs, list) or refs["source_artifact_ref"] not in parent_refs:
        blockers.append("lineage_parent_missing_source_artifact")
    if lineage.get("output_ref") != refs["canonical_object_ref"]:
        blockers.append("lineage_output_mismatch")
    if gate.get("gate_ref") != refs["task_family_structure_gate_ref"]:
        blockers.append("task_family_gate_summary_mismatch")
    gate_summary_status = (optional_string(gate.get("status")) or "").upper()
    if gate_summary_status not in {"PASS", "OK"} or gate_summary_status != gate_status:
        blockers.append("task_family_gate_status_mismatch")
    gate_family = optional_string(gate.get("task_family"))
    if gate_family and gate_family != family:
        blockers.append("task_family_gate_family_mismatch")
    artifact_hash = optional_string(source_artifact.get("content_hash"))
    canonical_hash = optional_string(canonical_object.get("structure_hash"))
    receipt_input_hash = optional_string(conversion_receipt.get("input_content_hash"))
    receipt_output_hash = optional_string(conversion_receipt.get("output_content_hash"))
    if not artifact_hash:
        blockers.append("source_artifact_hash_missing")
    if not canonical_hash:
        blockers.append("canonical_structure_hash_missing")
    if receipt_input_hash and artifact_hash and receipt_input_hash != artifact_hash:
        blockers.append("conversion_receipt_input_hash_mismatch")
    if receipt_output_hash and canonical_hash and receipt_output_hash != canonical_hash:
        blockers.append("conversion_receipt_output_hash_mismatch")
    if manifest:
        manifest_source = summary_dict(manifest.get("source_artifact"))
        manifest_canonical = summary_dict(manifest.get("canonical_object"))
        manifest_receipt = summary_dict(manifest.get("conversion_receipt"))
        if manifest_source.get("content_hash") != artifact_hash:
            blockers.append("handoff_manifest_source_hash_mismatch")
        if manifest_canonical.get("structure_hash") != canonical_hash:
            blockers.append("handoff_manifest_canonical_hash_mismatch")
        if manifest_receipt.get("input_content_hash") != artifact_hash:
            blockers.append("handoff_manifest_receipt_hash_mismatch")
        if manifest_receipt.get("output_content_hash") not in {None, canonical_hash}:
            blockers.append("handoff_manifest_receipt_output_hash_mismatch")
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": compact_vasp_structure_package_summary(summary),
        "blockers": sorted(set(blockers)),
    }


def summary_dict(value: object) -> JsonDict:
    return dict(value) if isinstance(value, dict) else {}


def compact_vasp_structure_package_summary(summary: JsonDict) -> JsonDict:
    canonical_object = summary_dict(summary.get("canonical_object"))
    return {
        "structure_package_ref": optional_string(summary.get("structure_package_ref")),
        "source_artifact_ref": optional_string(summary.get("source_artifact_ref")),
        "canonical_object_ref": optional_string(summary.get("canonical_object_ref")),
        "conversion_receipt_ref": optional_string(summary.get("conversion_receipt_ref")),
        "lineage_ref": optional_string(summary.get("lineage_ref")),
        "task_family_structure_gate_ref": optional_string(
            summary.get("task_family_structure_gate_ref")
        ),
        "canonical_structure_hash": optional_string(canonical_object.get("structure_hash")),
        "has_source_artifact": isinstance(summary.get("source_artifact"), dict),
        "has_canonical_object": isinstance(summary.get("canonical_object"), dict),
        "has_conversion_receipt": isinstance(summary.get("conversion_receipt"), dict),
        "has_lineage": isinstance(summary.get("lineage"), dict),
        "has_task_family_structure_gate": isinstance(
            summary.get("task_family_structure_gate"), dict
        ),
        "has_handoff_manifest": isinstance(summary.get("handoff_manifest"), dict),
    }


def validate_vasp_mutation_authorization(
    arguments: JsonDict,
    *,
    action: str,
    expected_artifacts: list[str],
) -> JsonDict:
    token = optional_string(arguments.get("authorization_ticket"))
    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if token:
        return {
            "status": "missing",
            "mode": "inline_rejected",
            "blockers": ["authorization_ticket_path_required"],
        }
    project_operation = optional_string(arguments.get("project_operation"))
    project_lease_path = optional_string(arguments.get("project_lease_path"))
    if project_lease_path and project_operation:
        raw_workdir = str(arguments.get("workdir") or "")
        target = (
            normalize_remote_target(optional_string(arguments.get("target")))
            if optional_string(arguments.get("target"))
            or is_remote_backend(resolve_vasp_backend(arguments))
            else None
        )
        return validate_project_lease_scope(
            arguments,
            target=target,
            engine="vasp",
            operation=project_operation,
            remote_paths=[raw_workdir] if raw_workdir else [],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=expected_artifacts,
        )
    if ticket_path:
        raw_workdir = str(arguments.get("workdir") or "")
        workdir_candidates = [raw_workdir]
        slash_workdir = raw_workdir.replace("\\", "/")
        if slash_workdir != raw_workdir:
            workdir_candidates.append(slash_workdir)
        command_candidates = [action]
        for workdir in workdir_candidates:
            command_candidates.append(f"{action} workdir={workdir}")
        target = (
            normalize_remote_target(optional_string(arguments.get("target")))
            if optional_string(arguments.get("target"))
            or is_remote_backend(resolve_vasp_backend(arguments))
            else None
        )
        return validate_authorization_ticket_scope(
            ticket_path=ticket_path,
            command_candidates=command_candidates,
            target=target,
            remote_paths=[raw_workdir] if raw_workdir else [],
            resources=dict(arguments.get("resources") or {}),
            expected_artifacts=expected_artifacts,
            require_remote_namespace=is_remote_backend(resolve_vasp_backend(arguments)),
        )
    return {"status": "missing"}


def validate_vasp_continuation_staging_authorization(
    arguments: JsonDict,
    *,
    action: str,
    expected_artifacts: list[str],
) -> JsonDict:
    """Require the approved ticket-root binding before local staging can write."""

    ticket_path = optional_string(arguments.get("authorization_ticket_path"))
    if not ticket_path:
        return {"status": "missing", "blockers": ["authorization_ticket_path_required"]}
    ticket_arguments: JsonDict = {"ticket_path": ticket_path}
    if ticket_root := optional_string(arguments.get("ticket_root")):
        ticket_arguments["ticket_root"] = ticket_root
    try:
        resolved_ticket, root, policy_id, _ticket = resolve_bound_ticket(ticket_arguments)
    except (AuthorizationTicketRootPolicyError, FileNotFoundError, OSError, ValueError) as exc:
        return {
            "status": "denied",
            "mode": "ticket_root_bound_file",
            "blockers": [str(exc)],
        }

    scoped_arguments = dict(arguments)
    scoped_arguments["authorization_ticket_path"] = str(resolved_ticket)
    authorization = validate_vasp_mutation_authorization(
        scoped_arguments,
        action=action,
        expected_artifacts=expected_artifacts,
    )
    authorization["ticket_root"] = str(root)
    authorization["ticket_root_policy_id"] = policy_id
    return authorization


def select_vasp_submit_node(
    arguments: JsonDict, *, backend: str, target: str | None, family: str
) -> JsonDict:
    resource_policy = vasp_submit_resource_policy(family)
    resources = dict(arguments.get("resources") or {})
    requested_cpus = positive_int(resources.get("ntasks") or resources.get("cores"), default=0)
    requested_nodes = positive_int(resources.get("nodes"), default=1)
    required_cpus_per_node = (requested_cpus + requested_nodes - 1) // requested_nodes
    resource_policy["recommended_min_cpus"] = resource_policy["min_cpus"]
    resource_policy["requested_cpus"] = requested_cpus or None
    resource_policy["requested_nodes"] = requested_nodes
    resource_policy["hard_min_cpus_per_node"] = required_cpus_per_node or None
    resource_policy["hard_partition"] = optional_string(resources.get("partition"))
    authorized_nodes = [str(node) for node in arguments.get("authorized_nodes") or [] if str(node)]
    if not authorized_nodes:
        return {
            "status": "blocked",
            "blockers": ["authorized_nodes_required"],
            "reason": "submission requires an explicit authorized node whitelist",
            "resource_policy": resource_policy,
        }
    node_rows, queue_rows, execution = collect_vasp_scheduler_snapshot(arguments, backend, target)
    authorized = {node for node in authorized_nodes}
    active_by_node: dict[str, int] = {}
    for job in queue_rows:
        state = str(job.get("state") or "").upper()
        if state not in {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING"}:
            continue
        for node in authorized:
            if node in str(job.get("reason") or "") or node in str(job.get("workdir") or ""):
                active_by_node[node] = active_by_node.get(node, 0) + 1
    candidates = []
    for row in node_rows:
        node = str(row.get("node") or "")
        if node not in authorized:
            continue
        state = str(row.get("state") or "").lower()
        if any(blocked in state for blocked in ["down", "drain", "fail", "alloc"]):
            continue
        cpus = positive_int(row.get("cpus"), default=0)
        if required_cpus_per_node and cpus < required_cpus_per_node:
            continue
        requested_partition = optional_string(resources.get("partition"))
        row_partitions = {
            str(item) for item in row.get("eligible_partitions", row.get("partitions", [])) or []
        }
        if requested_partition and row_partitions and requested_partition not in row_partitions:
            continue
        state_score = 0 if "idle" in state else 1 if "mix" in state else 2
        queue_penalty = active_by_node.get(node, 0)
        cpu_shortfall = max(0, int(resource_policy["recommended_min_cpus"]) - cpus)
        if resource_policy["prefer_high_cpu"]:
            cpu_score = -cpus * 2
        else:
            cpu_score = max(0, cpus - int(resource_policy["min_cpus"]))
        candidates.append(
            {
                "node": node,
                "state": state,
                "cpus": cpus,
                "cpu_state": row.get("cpu_state"),
                "score": state_score * 10000
                + queue_penalty * 1000
                + cpu_shortfall * 500
                + cpu_score,
                "active_jobs": queue_penalty,
                "cpu_shortfall": cpu_shortfall,
                "eligible_partitions": sorted(row_partitions),
            }
        )
    if not candidates:
        return {
            "status": "blocked",
            "blockers": [
                "no_authorized_node_satisfies_explicit_resources"
                if requested_cpus or optional_string(resources.get("partition"))
                else "no_authorized_idle_or_mixed_node"
            ],
            "authorized_nodes": authorized_nodes,
            "nodes": node_rows,
            "queue": queue_rows,
            "execution": execution,
            "resource_policy": resource_policy,
        }
    selected = sorted(candidates, key=lambda row: (row["score"], str(row["node"])))[0]
    partition = select_vasp_partition(arguments, selected, family)
    if not partition:
        return {
            "status": "blocked",
            "blockers": ["no_partition_satisfies_explicit_resources"],
            "authorized_nodes": authorized_nodes,
            "candidates": candidates,
            "resource_policy": resource_policy,
            "execution": execution,
        }
    return {
        "status": "ok",
        "node": selected["node"],
        "partition": partition,
        "cpus": selected["cpus"],
        "authorized_nodes": authorized_nodes,
        "candidates": candidates,
        "resource_policy": resource_policy,
        "reason": (
            f"selected {selected['node']} because it is {selected['state']} within the "
            f"authorized whitelist with {selected['cpus']} CPUs and "
            f"{selected['active_jobs']} active queued jobs in the snapshot; "
            f"{family} policy priority is {resource_policy['priority_class']}"
        ),
        "execution": execution,
    }


def collect_vasp_scheduler_snapshot(
    arguments: JsonDict, backend: str, target: str | None
) -> tuple[list[JsonDict], list[JsonDict], JsonDict]:
    remote_cluster = importlib.import_module("servers.remote_cluster")
    if arguments.get("fixture_sinfo_stdout") is not None:
        nodes = remote_cluster.parse_sinfo_rows(str(arguments.get("fixture_sinfo_stdout") or ""))
        jobs = remote_cluster.parse_squeue_rows(str(arguments.get("fixture_squeue_stdout") or ""))
        return nodes, jobs, {"status": "fixture"}
    if not is_remote_backend(backend):
        return [], [], {"status": "missing_fixture"}
    node_payload = remote_cluster.remote_node_status({"target": target})
    queue_payload = remote_cluster.remote_slurm_queue({"target": target})
    return (
        list(node_payload.get("nodes") or []),
        list(queue_payload.get("jobs") or []),
        {"node_status": node_payload.get("execution"), "queue": queue_payload.get("execution")},
    )


def vasp_active_submit_conflict(
    arguments: JsonDict,
    *,
    backend: str,
    target: str | None,
    workdir: str,
    logical_task_id: str,
    scheduler_snapshot: tuple[list[JsonDict], list[JsonDict], JsonDict] | None = None,
) -> JsonDict:
    _nodes, jobs, execution = (
        scheduler_snapshot
        if scheduler_snapshot is not None
        else collect_vasp_scheduler_snapshot(arguments, backend, target)
    )
    if execution.get("status") == "missing_fixture":
        return {"status": "PASS", "blockers": [], "jobs": [], "execution": execution}
    active_states = {"RUNNING", "PENDING", "CONFIGURING", "COMPLETING", "R", "PD"}
    normalized_workdir = normalize_scheduler_workdir(workdir)
    conflicts = []
    for job in jobs:
        state = str(job.get("state") or "").upper()
        if state not in active_states:
            continue
        job_workdir = normalize_scheduler_workdir(str(job.get("workdir") or ""))
        job_name = str(job.get("name") or "")
        same_workdir = bool(normalized_workdir and job_workdir == normalized_workdir)
        same_logical_id = bool(logical_task_id and job_name == logical_task_id)
        if same_workdir or same_logical_id:
            conflict = dict(job)
            conflict["match_reason"] = "same_workdir" if same_workdir else "same_logical_task_id"
            conflicts.append(conflict)
    blockers = []
    if any(job.get("match_reason") == "same_workdir" for job in conflicts):
        blockers.append("existing_active_job_same_workdir")
    if any(job.get("match_reason") == "same_logical_task_id" for job in conflicts):
        blockers.append("existing_active_job_same_logical_task_id")
    return {
        "status": "PASS" if not conflicts else "BLOCK",
        "workdir": workdir,
        "logical_task_id": logical_task_id,
        "jobs": conflicts,
        "blockers": blockers,
        "execution": execution,
    }


def vasp_submit_resource_policy(family: str) -> JsonDict:
    policies: dict[str, JsonDict] = {
        "static": {
            "priority_class": "standard",
            "default_walltime": "08:00:00",
            "default_nodes": 1,
            "min_cpus": 32,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "relax": {
            "priority_class": "expensive",
            "default_walltime": "24:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "neb": {
            "priority_class": "very_expensive",
            "default_walltime": "48:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "dos_band": {
            "priority_class": "standard",
            "default_walltime": "12:00:00",
            "default_nodes": 1,
            "min_cpus": 32,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "phonon": {
            "priority_class": "expensive",
            "default_walltime": "48:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "aimd": {
            "priority_class": "very_expensive",
            "default_walltime": "72:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "soc_magnetism": {
            "priority_class": "expensive",
            "default_walltime": "24:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "charge_post": {
            "priority_class": "standard",
            "default_walltime": "04:00:00",
            "default_nodes": 1,
            "min_cpus": 32,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
        "defect": {
            "priority_class": "expensive",
            "default_walltime": "36:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores"],
        },
        "hybrid": {
            "priority_class": "very_expensive",
            "default_walltime": "72:00:00",
            "default_nodes": 1,
            "min_cpus": 64,
            "prefer_high_cpu": True,
            "partition_preferences": ["64cores", "52cores"],
        },
        "elastic_eos": {
            "priority_class": "expensive",
            "default_walltime": "48:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores"],
        },
        "restart": {
            "priority_class": "standard",
            "default_walltime": "24:00:00",
            "default_nodes": 1,
            "min_cpus": 52,
            "prefer_high_cpu": False,
            "partition_preferences": ["52cores", "64cores", "compute"],
        },
    }
    normalized = normalize_task_family(family)
    policy = dict(policies.get(normalized, policies["relax"]))
    policy["family"] = normalized
    return policy


def select_vasp_partition(arguments: JsonDict, selected: JsonDict, family: str) -> str:
    resources = dict(arguments.get("resources") or {})
    if resources.get("partition"):
        partition = str(resources["partition"])
        cpus = positive_int(selected.get("cpus"), default=0)
        return partition if partition_matches_node_cpus(partition, cpus) else ""
    candidates = [str(partition) for partition in arguments.get("partition_candidates") or []]
    if candidates:
        cpus = positive_int(selected.get("cpus"), default=0)
        for partition in candidates:
            if partition_matches_node_cpus(partition, cpus):
                return partition
        return ""
    policy = vasp_submit_resource_policy(family)
    for partition in policy["partition_preferences"]:
        if partition_matches_node_cpus(partition, positive_int(selected.get("cpus"), default=0)):
            return partition
    cpus = positive_int(selected.get("cpus"), default=0)
    if cpus >= 64:
        return "64cores"
    if cpus >= 52:
        return "52cores"
    return "compute"


def partition_matches_node_cpus(partition: str, cpus: int) -> bool:
    match = re.search(r"(\d+)\s*cores", partition, flags=re.I)
    if not match:
        return partition.lower() == "compute"
    return cpus >= int(match.group(1))


def build_vasp_submit_runtime(
    arguments: JsonDict, node_strategy: JsonDict, *, family: str
) -> JsonDict:
    resources = dict(arguments.get("resources") or {})
    policy = vasp_submit_resource_policy(family)
    cpus = positive_int(node_strategy.get("cpus"), default=32)
    return {
        "nodes": positive_int(resources.get("nodes"), default=int(policy["default_nodes"])),
        "ntasks": positive_int(resources.get("ntasks") or resources.get("cores"), default=cpus),
        "walltime": str(resources.get("walltime") or policy["default_walltime"]),
        "resource_policy": policy,
    }


def render_vasp_slurm_script(
    *,
    workdir: str,
    job_name: str,
    partition: str,
    node: str,
    runtime: JsonDict,
    module: str,
    executable: str,
) -> str:
    return "\n".join(
        [
            "#!/usr/bin/env bash",
            f"#SBATCH --job-name={job_name}",
            f"#SBATCH --partition={partition}",
            f"#SBATCH --nodes={runtime['nodes']}",
            f"#SBATCH --ntasks={runtime['ntasks']}",
            f"#SBATCH --nodelist={node}",
            f"#SBATCH --chdir={workdir}",
            f"#SBATCH --time={runtime['walltime']}",
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            "test -s INCAR",
            "test -s POSCAR",
            "test -s KPOINTS",
            "test -s POTCAR",
            f"module load {module}",
            f"srun {executable}",
            "",
        ]
    )


def build_vasp_sbatch_command(
    *,
    workdir: str,
    script_path: str,
    node: str,
    partition: str,
    runtime: JsonDict,
    job_name: str,
) -> str:
    return quote_linux_args(
        [
            "sbatch",
            f"--chdir={workdir}",
            f"--nodelist={node}",
            "-p",
            partition,
            "-N",
            str(runtime["nodes"]),
            "-n",
            str(runtime["ntasks"]),
            "-J",
            job_name,
            script_path,
        ]
    )


def build_vasp_submit_provenance(
    arguments: JsonDict,
    *,
    logical_task_id: str,
    family: str,
    preflight: JsonDict,
    runtime: JsonDict,
    node: str,
    partition: str,
    submitted_at: str,
    job_id: str | None,
) -> JsonDict:
    parent_workdir = optional_string(arguments.get("parent_workdir"))
    decision_source = dict(preflight["decision_source"])
    structure_preflight = dict(preflight["structure_preflight"])
    structure_package = dict(preflight["structure_package"])
    input_bundle = dict(preflight["input_bundle"])
    parameter_reason_coverage = dict(preflight["parameter_reason_coverage"])
    submit_chain_consistency = dict(preflight["submit_chain_consistency"])
    return {
        "stage_id": optional_string(arguments.get("stage_id")) or family,
        "logical_task_id": logical_task_id,
        "parent_stage": "relax" if family == "static" and parent_workdir else None,
        "input_source": parent_workdir or optional_string(arguments.get("input_source")),
        "structure_preflight": structure_preflight,
        "structure_package": structure_package,
        "input_bundle": input_bundle,
        "decision_source": decision_source,
        "parameter_reason_coverage": parameter_reason_coverage,
        "submit_chain_consistency": submit_chain_consistency,
        "node": node,
        "partition": partition,
        "job_id": job_id,
        "runtime": runtime,
        "submitted_at": submitted_at,
        "completed_at": None,
        "can_promote_to_success": False,
    }


def write_remote_vasp_provenance(
    arguments: JsonDict,
    *,
    target: str | None,
    workdir: str,
    provenance_name: str,
    provenance: JsonDict,
) -> JsonDict:
    remote_provenance = join_path(workdir, provenance_name)
    command = "\n".join(
        [
            "set -euo pipefail",
            f"cd {quote_linux(workdir)}",
            f"cat > {quote_linux(remote_provenance)} <<'EOF'",
            json.dumps(provenance, indent=2),
            "EOF",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        tool_id="remote-vasp-provenance-write",
        side_effect_level="P4_remote_write",
    )


def vasp_submit_boundary(payload: JsonDict, *, status: str) -> JsonDict:
    return {
        "status": status,
        "scheduler_completed": False if status == "submitted" else None,
        "vasp_normal_termination": None,
        "scientific_gate_status": "unknown",
        "publication_ready": False,
        "can_promote_to_success": False,
        "side_effect_level": "P5_remote_scheduler_write",
        **payload,
    }


def vasp_job_name(logical_task_id: str) -> str:
    name = re.sub(r"[^A-Za-z0-9_.-]+", "_", logical_task_id).strip("_.-")
    return (name or "vasp")[:120]


def parse_sbatch_job_id(stdout: str) -> str | None:
    match = re.search(r"(?:Submitted\s+batch\s+job\s+|^|\s)(\d{2,})", stdout)
    return match.group(1) if match else None


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat().replace("+00:00", "Z")


def poscar_symbols(path: Path) -> list[str]:
    summary = parse_poscar_summary(path)
    return [str(symbol) for symbol in (summary or {}).get("symbols", [])]


AUDIT_RISK_PRIORITY = {
    "PASS": 0,
    "WARN": 1,
    "RUNNING": 2,
    "PENDING": 3,
    "REVIEW": 4,
    "BLOCK": 5,
    "FAIL": 6,
}


def load_vasp_audit_utils_module() -> ModuleType:
    module_path = Path(__file__).with_name("vasp_audit_utils.py")
    spec = importlib.util.spec_from_file_location("chem_compute_mcp_vasp_audit_utils", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load VASP audit utils from {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def parse_vasp_audit_poscar(path: Path) -> JsonDict:
    return load_vasp_audit_utils_module().parse_poscar(path)


def parse_vasp_audit_kpoints(path: Path) -> JsonDict:
    return load_vasp_audit_utils_module().parse_kpoints(path)


def highest_audit_risk(risks: list[str]) -> str:
    return max(risks or ["PASS"], key=lambda risk: AUDIT_RISK_PRIORITY.get(risk, 0))


def add_audit_finding(
    findings: list[JsonDict],
    section: str,
    check_id: str,
    risk: str,
    evidence_file: object,
    actual_value: object,
    expected_rule: object,
    impact: str,
) -> None:
    findings.append(
        {
            "section": section,
            "check_id": check_id,
            "risk": risk,
            "evidence_file": str(evidence_file),
            "actual_value": actual_value,
            "expected_rule": expected_rule,
            "impact": impact,
        }
    )


def read_vasp_metadata(workdir: Path, raw_path: object | None) -> JsonDict:
    candidates: list[Path] = []
    if raw_path:
        candidate = Path(str(raw_path))
        candidates.append(candidate if candidate.is_absolute() else workdir / candidate)
    candidates.extend([workdir / "metadata.json", workdir / "run_metadata.json"])
    for path in candidates:
        if not path.exists():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="replace"))
        except json.JSONDecodeError:
            return {"_metadata_parse_error": str(path)}
        return data if isinstance(data, dict) else {"_metadata_type": type(data).__name__}
    return {}


def collect_task_dependencies(arguments: JsonDict, metadata: JsonDict) -> list[JsonDict]:
    remote_backend = is_remote_backend(arguments.get("backend"))
    raw_dependencies = arguments.get("dependencies") or metadata.get("dependencies") or []
    if isinstance(raw_dependencies, dict):
        raw_dependencies = list(raw_dependencies.values())
    dependencies: list[JsonDict] = []
    for raw_dependency in raw_dependencies:
        if isinstance(raw_dependency, dict):
            dependencies.append(
                enrich_dependency_record(dict(raw_dependency), remote_backend=remote_backend)
            )
    parent_workdir = arguments.get("parent_workdir") or metadata.get("parent_workdir")
    if (
        parent_workdir
        and not any(str(parent_workdir) == str(dep.get("workdir")) for dep in dependencies)
        and not has_explicit_accepted_parent_dependency(dependencies)
    ):
        accepted = arguments.get("parent_accepted")
        parent_record: JsonDict = {
            "task_id": metadata.get("parent_task_id") or "parent",
            "task_family": metadata.get("parent_task_family") or "relax",
            "stage": metadata.get("parent_stage") or "relax",
            "workdir": str(parent_workdir),
            "status": "accepted"
            if accepted is True
            else metadata.get("parent_status") or "unknown",
        }
        if accepted is True:
            parent_record["accepted"] = True
        dependencies.append(
            enrich_dependency_record(
                parent_record,
                remote_backend=remote_backend,
            )
        )
    parent_acceptance = arguments.get("parent_acceptance_json")
    if isinstance(parent_acceptance, dict) and dependencies:
        dependencies[0]["status"] = parent_acceptance.get("status") or dependency_status(
            dependencies[0]
        )
        dependencies[0]["accepted"] = parent_acceptance.get("status") in {
            "PASS",
            "ok",
            "accepted",
            "verified",
        }
    return dependencies


def has_explicit_accepted_parent_dependency(dependencies: list[JsonDict]) -> bool:
    for dependency in dependencies:
        family = normalize_task_family(
            str(dependency.get("task_family") or dependency.get("stage") or "")
        )
        if family in {"relax", "slab", "adsorption"} and dependency_accepted(dependency):
            return True
    return False


def enrich_dependency_record(record: JsonDict, *, remote_backend: bool = False) -> JsonDict:
    raw_workdir = record.get("workdir") or record.get("path")
    if raw_workdir:
        if remote_backend:
            record["workdir"] = str(raw_workdir)
            record["workdir_exists"] = None
            return record
        dependency_dir = Path(str(raw_workdir)).resolve()
        record["workdir"] = str(dependency_dir)
        metadata = read_vasp_metadata(dependency_dir, None)
        for key in [
            "task_id",
            "logical_task_id",
            "task_family",
            "stage",
            "status",
            "acceptance_status",
            "accepted",
        ]:
            if key not in record and key in metadata:
                record[key] = metadata[key]
        record["workdir_exists"] = dependency_dir.exists()
    return record


def dependency_status(dependency: JsonDict) -> str:
    for key in ["status", "acceptance_status"]:
        value = optional_string(dependency.get(key))
        if value:
            return value.lower()
    if dependency.get("accepted") is True:
        return "accepted"
    if dependency.get("workdir_exists") is False:
        return "missing"
    return "unknown"


def dependency_accepted(dependency: JsonDict) -> bool:
    if dependency.get("accepted") is True:
        return True
    return dependency_status(dependency) in {"accepted", "verified", "pass", "passed", "ok"}


def compact_dependency(dependency: JsonDict) -> JsonDict:
    return {
        "task_id": dependency.get("task_id"),
        "logical_task_id": dependency.get("logical_task_id"),
        "task_family": normalize_task_family(
            str(dependency.get("task_family") or dependency.get("stage") or "unknown")
        ),
        "workdir": dependency.get("workdir"),
        "status": dependency_status(dependency),
        "accepted": dependency_accepted(dependency),
    }


def positive_int(value: object, *, default: int) -> int:
    try:
        parsed = int(str(value))
    except (TypeError, ValueError):
        return default
    return parsed if parsed > 0 else default


def file_sha256_ref(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def stable_json_hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def path_redacted(path: Path) -> str:
    return f"<redacted>/{path.name}"


def slugify_logical_task_id(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return slug or "task"


def is_remote_backend(value: object) -> bool:
    return str(value or "local").strip().lower() in {"remote", "ssh"}


def resolve_vasp_backend(arguments: JsonDict) -> str:
    explicit = optional_string(arguments.get("backend"))
    if explicit:
        return explicit.strip().lower()
    for key in ["workdir", "project_root", "manifest_path"]:
        value = optional_string(arguments.get(key))
        if value and is_absolute_remote_path(value):
            return "remote"
    for value in arguments.get("task_dirs") or []:
        if is_absolute_remote_path(str(value)):
            return "remote"
    return "local"


def is_absolute_remote_path(value: str) -> bool:
    text = value.strip()
    if re.match(r"^[A-Za-z]:[\\/]", text):
        return False
    return text.startswith(("/home/", "/mnt/", "/scratch/", "/work/", "/public/"))


def path_display(raw_path: str, local_path: Path | None) -> str:
    return str(local_path) if local_path is not None else raw_path


def path_name(raw_path: str) -> str:
    normalized = raw_path.rstrip("/\\")
    return re.split(r"[\\/]", normalized)[-1] if normalized else ""


def path_parent(raw_path: str) -> str:
    normalized = raw_path.rstrip("/\\")
    parts = re.split(r"[\\/]", normalized)
    if len(parts) <= 1:
        return "."
    separator = "/" if "/" in raw_path else "\\"
    if raw_path.startswith("/") and separator == "/":
        return "/" + "/".join(parts[1:-1])
    return separator.join(parts[:-1])


def join_path(parent: str, name: str) -> str | Path:
    if parent in {"", "."}:
        return name
    separator = "/" if "/" in parent else "\\"
    return parent.rstrip("/\\") + separator + name


def resolve_naming_policy(arguments: JsonDict, metadata: JsonDict, current_name: str) -> str:
    raw = optional_string(arguments.get("naming_policy")) or optional_string(
        metadata.get("naming_policy")
    )
    policy = (raw or "auto").lower().replace("-", "_")
    if policy == "auto":
        if "_" in current_name and "-" not in current_name:
            return "snake_case"
        if "-" in current_name and "_" not in current_name:
            return "kebab_case"
        return "preserve"
    if policy not in {"snake_case", "kebab_case", "preserve"}:
        raise ValueError("naming_policy must be one of auto, snake_case, kebab_case, preserve")
    return policy


def canonical_task_name(logical_task_id: str, naming_policy: str) -> str:
    text = logical_task_id.strip().lower()
    if naming_policy == "snake_case":
        return re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "task"
    if naming_policy == "preserve":
        return logical_task_id.strip() or "task"
    return slugify_logical_task_id(logical_task_id)


def find_duplicate_logical_task_dirs(
    *,
    campaign_root: Path,
    workdir: Path,
    logical_task_id: str,
    canonical_name: str,
    naming_policy: str = "kebab_case",
) -> list[str]:
    if not campaign_root.exists():
        return []
    current = workdir.resolve()
    expected_slug = canonical_task_name(logical_task_id, naming_policy)
    duplicates: list[str] = []
    scanned = 0
    for metadata_path in campaign_root.rglob("metadata.json"):
        scanned += 1
        if scanned > 2000:
            break
        candidate_dir = metadata_path.parent.resolve()
        if candidate_dir == current:
            continue
        metadata = read_vasp_metadata(candidate_dir, metadata_path)
        candidate_logical = (
            optional_string(metadata.get("logical_task_id"))
            or optional_string(metadata.get("task_id"))
            or candidate_dir.name
        )
        candidate_slug = canonical_task_name(str(candidate_logical), naming_policy)
        if candidate_slug == expected_slug or candidate_dir.name == canonical_name:
            duplicates.append(str(candidate_dir))
    return sorted(set(duplicates))


def readiness_section_status(readiness: JsonDict, section_id: str) -> JsonDict:
    section = dict((readiness.get("sections") or {}).get(section_id) or {})
    return {
        "status": section.get("status", "PASS"),
        "finding_count": section.get("finding_count", 0),
        "check_ids": section.get("check_ids", []),
    }


def family_acceptance_to_risk(payload: JsonDict) -> str:
    status = str(payload.get("status") or "").lower()
    if status == "accepted":
        return "PASS"
    if status == "running":
        return "RUNNING"
    if status == "pending":
        return "PENDING"
    if status == "failed":
        return "FAIL"
    blockers = payload.get("blockers") or []
    return "BLOCK" if blockers else "REVIEW"


def postprocess_status_to_risk(payload: JsonDict) -> str:
    for step in payload.get("steps", []):
        if step.get("missing_inputs"):
            return "BLOCK"
    return "PASS"


def build_provenance_summary(workdir: Path, metadata: JsonDict, readiness: JsonDict) -> JsonDict:
    section = readiness_section_status(readiness, "provenance")
    required_refs = {
        "logical_task_id": bool(metadata.get("logical_task_id") or metadata.get("task_id")),
        "task_family": bool(metadata.get("task_family")),
        "stage": bool(metadata.get("stage")),
        "parent_or_dependencies": bool(
            metadata.get("parent_workdir") or metadata.get("dependencies")
        ),
        "runbook": (workdir / "runbook.md").exists(),
    }
    missing = [key for key, present in required_refs.items() if not present]
    status = highest_audit_risk([str(section["status"]), "REVIEW" if missing else "PASS"])
    return {
        "status": status,
        "metadata_keys": sorted(str(key) for key in metadata),
        "required_refs": required_refs,
        "missing_refs": missing,
        "categories": {
            "missing_metadata": not bool(metadata),
            "missing_provenance": bool(missing),
            "scientific_blocker": False,
        },
    }


def preflight_acceptance_only_finding(finding: JsonDict) -> bool:
    check_id = str(finding.get("check_id") or finding.get("code") or "")
    section = str(finding.get("section") or "")
    if check_id.startswith("directory.missing_output."):
        return True
    if section in {"relax_acceptance", "static_acceptance"}:
        return True
    return check_id.startswith(
        (
            "relax.outcar_",
            "relax.required_accuracy",
            "relax.contcar_",
            "static.outcar_",
            "static.oszicar_",
            "static.required_output",
        )
    )


def filter_preflight_acceptance_only_findings(readiness: JsonDict) -> JsonDict:
    filtered = dict(readiness)
    findings = [
        finding
        for finding in readiness.get("findings") or []
        if isinstance(finding, dict) and not preflight_acceptance_only_finding(finding)
    ]
    filtered["findings"] = findings
    filtered["status"] = highest_audit_risk(
        [str(finding.get("risk") or "PASS") for finding in findings]
    )
    filtered["risk_level"] = filtered["status"]
    sections = {
        str(key): dict(value)
        for key, value in (readiness.get("sections") or {}).items()
        if isinstance(value, dict)
    }
    for section_id in ["relax_acceptance", "static_acceptance"]:
        if section_id in sections:
            sections[section_id] = {
                **sections[section_id],
                "status": "PASS",
                "finding_count": 0,
                "check_ids": [],
            }
    filtered["sections"] = sections
    return filtered


def collect_compute_audit_findings(
    readiness: JsonDict,
    dag: JsonDict,
    canonical: JsonDict,
    provenance: JsonDict,
) -> list[JsonDict]:
    findings = list(readiness.get("findings") or [])
    findings.extend(dag.get("findings") or [])
    findings.extend(canonical.get("findings") or [])
    if provenance["missing_refs"]:
        add_audit_finding(
            findings,
            "provenance",
            "missing_provenance.audit_missing_refs",
            "REVIEW",
            "metadata.json/runbook.md",
            provenance["missing_refs"],
            "logical task, family, stage, parent/dependencies, and runbook are recorded",
            "Compute task audit cannot fully explain lineage.",
        )
    for finding in findings:
        risk = str(finding.get("risk") or "")
        check_id = str(finding.get("check_id") or finding.get("code") or "")
        if risk in {"BLOCK", "FAIL"} and not check_id.startswith("missing_provenance."):
            finding["finding_class"] = "scientific_blocker"
        elif check_id.startswith("missing_provenance.") or "metadata" in check_id:
            finding["finding_class"] = (
                "missing_metadata" if "metadata" in check_id else "missing_provenance"
            )
    return findings


def normalize_compute_audit_findings(findings: list[JsonDict]) -> list[JsonDict]:
    normalized: list[JsonDict] = []
    for index, finding in enumerate(findings, start=1):
        row = dict(finding)
        category = str(row.get("category") or "compute_audit")
        fallback_code = f"{category}.finding_{index}"
        row["check_id"] = str(row.get("check_id") or row.get("code") or fallback_code)
        row["expected_rule"] = str(
            row.get("expected_rule") or row.get("expected") or "check passes"
        )
        row["actual_value"] = row.get("actual_value", row.get("actual", row.get("status")))
        row["evidence_file"] = str(
            row.get("evidence_file") or row.get("evidence") or "compute_audit"
        )
        row["impact"] = str(row.get("impact") or "Compute task audit requires review.")
        normalized.append(row)
    return normalized


def recommended_compute_audit_actions(
    sections: dict[str, JsonDict], findings: list[JsonDict], *, stage: str, family: str
) -> list[str]:
    actions = []
    for finding in findings:
        if finding.get("risk") in {"FAIL", "BLOCK"}:
            actions.append(f"{finding['check_id']}: {finding['expected_rule']}")
    if not actions and stage == "running":
        actions.append("monitor")
    if sections["cost_queue"].get("status") == "REVIEW":
        actions.append("cost_queue: review walltime/queue budget before submission")
    if not actions:
        actions.append("no blocking action from compute task audit")
    return actions[:8]


def _remote_parser_snapshot(
    arguments: JsonDict,
    *,
    logical_name: str,
) -> tuple[Path | None, JsonDict | None, JsonDict | None]:
    """Materialize one remote parser input before invoking the local parser."""

    if not is_remote_backend(arguments.get("backend")):
        return None, None, None
    raw_path = str(arguments["path"])
    remote_path = PurePosixPath(raw_path)
    if (
        "\\" in raw_path
        or not remote_path.is_absolute()
        or ".." in remote_path.parts
        or remote_path.name != logical_name
    ):
        return (
            None,
            None,
            {
                "status": "BLOCK",
                "failure_class": "remote_path_invalid",
                "blockers": ["remote_path_invalid"],
                "path": raw_path,
                "can_promote_to_success": False,
            },
        )
    try:
        target = normalize_remote_target(optional_string(arguments.get("target")))
    except (TypeError, ValueError) as exc:
        return (
            None,
            None,
            {
                "status": "BLOCK",
                "failure_class": "remote_target_invalid",
                "blockers": ["remote_target_invalid"],
                "reason": str(exc),
                "path": raw_path,
                "can_promote_to_success": False,
            },
        )
    try:
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=str(remote_path.parent),
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            prefix="chem_compute_vasp_remote_parser_",
        )
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        return (
            None,
            None,
            {
                "status": "BLOCK",
                "failure_class": "remote_snapshot_failed",
                "blockers": ["remote_snapshot_failed"],
                "reason": str(exc),
                "path": raw_path,
                "target": target,
                "can_promote_to_success": False,
            },
        )
    snapshot_public = json.loads(json.dumps(snapshot, default=str))
    local_workdir_value = snapshot_public.get("local_workdir")
    local_workdir = Path(str(local_workdir_value)) if local_workdir_value else None
    local_path = local_workdir / logical_name if local_workdir is not None else None
    snapshot_status = str(snapshot_public.get("status") or "failed")
    files = snapshot_public.get("files") if isinstance(snapshot_public.get("files"), list) else []
    file_metadata = next(
        (item for item in files if isinstance(item, dict) and item.get("name") == logical_name),
        {},
    )
    if snapshot_status != "ok" or local_path is None or not local_path.is_file():
        failure_class = (
            "remote_snapshot_failed" if snapshot_status != "ok" else "remote_parser_file_missing"
        )
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=raw_path,
            resolved_path=None,
            local_materialization_path=None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.FAILED
            if snapshot_status != "ok"
            else TransportPathStatus.MISSING,
            exists=False if snapshot_status == "ok" else None,
            error=TransportObservationError(
                failure_class=failure_class,
                message="remote parser input was not materialized",
                retryable=failure_class == "remote_snapshot_failed",
            ),
        )
        return (
            None,
            None,
            project_transport_receipt(
                {
                    "status": "BLOCK",
                    "failure_class": failure_class,
                    "blockers": [failure_class],
                    "path": raw_path,
                    "target": target,
                    "remote": snapshot_public,
                    "can_promote_to_success": False,
                },
                operation=TransportOperation.PARSER_INPUT,
                execution_location=TransportExecutionLocation.REMOTE_TARGET,
                transport=TransportKind.SSH_COMMAND,
                target=target,
                client_workdir=str(PROJECT_ROOT),
                observations=(observation,),
                limitations=("remote_parser_input_not_materialized",),
            ),
        )
    observation = TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        requested_path=raw_path,
        resolved_path=raw_path,
        local_materialization_path=str(local_path.resolve()),
        missing_policy=TransportMissingPolicy.REQUIRED,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=local_path.stat().st_size,
        content_sha256=file_metadata.get("sha256") if isinstance(file_metadata, dict) else None,
    )
    transport_payload = project_transport_receipt(
        {
            "status": "ok",
            "path": raw_path,
            "source_path": raw_path,
            "snapshot_workdir": str(local_workdir.resolve()),
            "remote": snapshot_public,
        },
        operation=TransportOperation.PARSER_INPUT,
        execution_location=TransportExecutionLocation.LOCAL_SNAPSHOT,
        transport=TransportKind.SNAPSHOT_REPLAY,
        target=target,
        client_workdir=str(PROJECT_ROOT),
        observations=(observation,),
        limitations=("remote_path_materialized_before_parse",),
    )
    return local_path, transport_payload, None


def _remote_parser_result(
    local_payload: JsonDict,
    *,
    raw_path: str,
    transport_payload: JsonDict,
) -> JsonDict:
    result = dict(local_payload)
    result.update(
        {
            "backend": "remote",
            "path": raw_path,
            "source_path": raw_path,
            "snapshot_workdir": transport_payload.get("snapshot_workdir"),
            "remote": transport_payload.get("remote"),
            "execution_location": transport_payload.get("execution_location"),
            "transport": transport_payload.get("transport"),
            "target": transport_payload.get("target"),
            "client_workdir": transport_payload.get("client_workdir"),
            "transport_receipt": transport_payload.get("transport_receipt"),
        }
    )
    return result


def vasp_parse_oszicar(arguments: JsonDict) -> JsonDict:
    raw_path = str(arguments["path"])
    remote_path, transport_payload, remote_blocker = _remote_parser_snapshot(
        arguments, logical_name="OSZICAR"
    )
    if remote_blocker is not None:
        return remote_blocker
    if remote_path is not None and transport_payload is not None:
        local_payload = vasp_parse_oszicar({"path": str(remote_path)})
        return _remote_parser_result(
            local_payload,
            raw_path=raw_path,
            transport_payload=transport_payload,
        )
    path, blocker = local_vasp_parser_input(raw_path, logical_name="OSZICAR")
    if blocker is not None:
        return blocker
    assert path is not None
    source_bytes = path.read_bytes()
    lines = source_bytes.decode("utf-8", errors="replace").splitlines()
    steps: list[JsonDict] = []
    electronic_steps = 0
    last_electronic_step: JsonDict | None = None
    for line in lines:
        if re.match(r"^\s*\d+\s+F=", line):
            step_match = re.match(r"^\s*(\d+)", line)
            steps.append(
                {
                    "step": int(step_match.group(1)) if step_match else len(steps) + 1,
                    "free_energy": last_finite_record_float(line, r"\bF[ \t]*="),
                    "e0": last_finite_record_float(line, r"\bE0[ \t]*="),
                    "delta_e": last_finite_record_float(line, r"\bd[ \t]+E[ \t]*="),
                    "raw": line.strip(),
                }
            )
        elif re.match(r"^\s*(DAV|RMM|CG)\s*:", line):
            electronic_steps += 1
            match = re.match(
                r"^\s*(?:DAV|RMM|CG)\s*:\s*(\d+)\s+\S+\s+"
                r"([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)\s+"
                r"([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)",
                line,
            )
            if match:
                last_electronic_step = {
                    "iteration": int(match.group(1)),
                    "delta_energy_ev": float(match.group(2)),
                    "delta_eigenvalue_ev": float(match.group(3)),
                    "raw": line.strip(),
                }
    try:
        electronic_history = parse_oszicar_electronic_history(
            ArtifactReceipt(
                artifact_id="vasp.oszicar.electronic",
                uri=str(path),
                sha256=hashlib.sha256(source_bytes).hexdigest(),
                byte_size=len(source_bytes),
                media_type="text/plain",
                role="output",
            )
        )
    except (ValueError, OSError) as exc:
        electronic_history = {
            "schema_version": OSZICAR_ELECTRONIC_CONTRACT,
            "status": "unavailable",
            "reason": str(exc),
            "cycles": [],
        }
    return project_local_vasp_parser_result(
        {
            "status": "ok",
            "path": str(path),
            "electronic_history": electronic_history,
            "ionic_steps": steps,
            "ionic_step_count": len(steps),
            "electronic_step_count": electronic_steps,
            "last_electronic_step": last_electronic_step,
            "last_free_energy": steps[-1]["free_energy"] if steps else None,
        },
        raw_path=raw_path,
        path=path,
        logical_name="OSZICAR",
    )


def vasp_parse_dos_curves(arguments: JsonDict) -> JsonDict:
    raw_path = str(arguments["path"])
    path, blocked = local_vasp_parser_input(raw_path, logical_name="vasprun.xml")
    if blocked is not None:
        return blocked
    try:
        if path is None or Path(raw_path).is_symlink() or not path.is_file():
            raise ValueError("vasp_dos_xml_missing")
        artifact = ArtifactReceipt(
            artifact_id="vasp.dos.xml",
            uri=str(path),
            sha256=str(arguments["source_sha256"]),
            byte_size=path.stat().st_size,
            media_type="application/xml",
            role="output",
        )
        plot = parse_vasp_dos(
            artifact,
            projection=arguments.get("projection", "total"),
            elements=arguments.get("elements", []),
        )
    except (ValueError, OSError, TypeError) as exc:
        return {
            "status": "blocked",
            "blockers": ["vasp_dos_unavailable"],
            "reason": str(exc),
            "can_promote_to_success": False,
        }
    return project_local_vasp_parser_result(
        {"status": "ok", "plot_data": plot, "can_promote_to_success": False},
        raw_path=raw_path,
        path=path,
        logical_name="vasprun.xml",
    )


def local_vasp_parser_input(
    raw_path: str, *, logical_name: str
) -> tuple[Path | None, JsonDict | None]:
    if (
        "\\" not in raw_path
        and PurePosixPath(raw_path).is_absolute()
        and (WINDOWS_PATHS or is_absolute_remote_path(raw_path))
    ):
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            requested_path=raw_path,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class="remote_path_requires_snapshot",
                message="remote POSIX parser input requires a local snapshot",
                retryable=False,
            ),
        )
        return None, project_transport_receipt(
            {
                "status": "BLOCK",
                "failure_class": "remote_path_requires_snapshot",
                "blockers": ["remote_path_requires_snapshot"],
                "path": raw_path,
                "can_promote_to_success": False,
            },
            operation=TransportOperation.PARSER_INPUT,
            execution_location=TransportExecutionLocation.LOCAL_PROCESS,
            transport=TransportKind.LOCAL_FILESYSTEM,
            target=None,
            client_workdir=str(PROJECT_ROOT),
            observations=(observation,),
            limitations=("remote_posix_input_not_accessed",),
        )
    return Path(raw_path).resolve(), None


def project_local_vasp_parser_result(
    payload: JsonDict, *, raw_path: str, path: Path, logical_name: str
) -> JsonDict:
    observation = TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        requested_path=raw_path,
        resolved_path=str(path),
        missing_policy=TransportMissingPolicy.REQUIRED,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=path.stat().st_size,
    )
    return project_transport_receipt(
        payload,
        operation=TransportOperation.PARSER_INPUT,
        execution_location=TransportExecutionLocation.LOCAL_PROCESS,
        transport=TransportKind.LOCAL_FILESYSTEM,
        target=None,
        client_workdir=str(PROJECT_ROOT),
        observations=(observation,),
    )


def _resolve_vasp_neb_parser_input(
    arguments: JsonDict,
) -> tuple[str, Path | str, str | None]:
    local_workdir = optional_string(arguments.get("workdir"))
    remote_workdir = optional_string(arguments.get("remote_workdir"))
    if (local_workdir is None) == (remote_workdir is None):
        raise ValueError("exactly one of workdir or remote_workdir is required")
    backend = optional_string(arguments.get("backend"))
    normalized_backend = backend.strip().lower() if backend else None
    if normalized_backend not in {None, "local", "remote"}:
        raise ValueError("backend must be local or remote")
    if remote_workdir is not None:
        if normalized_backend == "local":
            raise ValueError("backend=local cannot be combined with remote_workdir")
        target = optional_string(arguments.get("target"))
        if target is None:
            raise ValueError("target is required with remote_workdir")
        remote_path = PurePosixPath(remote_workdir)
        if "\\" in remote_workdir or not remote_path.is_absolute() or ".." in remote_path.parts:
            raise ValueError("remote_workdir must be an absolute POSIX path without traversal")
        return "remote", str(remote_path), normalize_remote_target(target)
    if normalized_backend == "remote":
        raise ValueError("backend=remote requires remote_workdir")
    if optional_string(arguments.get("target")) is not None:
        raise ValueError("target is only valid with remote_workdir")
    assert local_workdir is not None
    return "local", Path(local_workdir).resolve(), None


def _remote_vasp_neb_snapshot(
    arguments: JsonDict, *, remote_workdir: str, target: str
) -> MonitorSnapshotReceipt:
    from servers import remote_cluster as cluster

    snapshot_arguments: JsonDict = {
        "target": target,
        "workdirs": [remote_workdir],
        "include_parser_files": True,
    }
    if arguments.get("fixture_stdout") is not None:
        snapshot_arguments["fixture_stdout"] = str(arguments.get("fixture_stdout") or "")
    if arguments.get("timeout_seconds") is not None:
        snapshot_arguments["timeout_seconds"] = int(arguments["timeout_seconds"])
    snapshot = MonitorSnapshotReceipt.model_validate(
        cluster.remote_vasp_monitor_snapshot(snapshot_arguments)
    )
    if snapshot.target != target:
        raise ValueError("remote NEB snapshot target does not match requested target")
    return snapshot


def _monitor_log_to_neb_parser_file(
    log: MonitorLogObservation,
    *,
    expected_workdir: str | None,
    expected_resolved_workdir: PurePosixPath | None,
) -> VaspNebParserFile:
    if not expected_workdir:
        raise ValueError("remote NEB image observation is missing its requested workdir")
    path_observation = log.path_observation
    expected_path = str(PurePosixPath(expected_workdir) / log.logical_name)
    if path_observation.requested_path != expected_path:
        raise ValueError("remote parser-file requested path does not match its NEB image")
    exists = (
        path_observation.status == TransportPathStatus.OBSERVED and path_observation.exists is True
    )
    if exists:
        assert path_observation.resolved_path is not None
        resolved_path = PurePosixPath(path_observation.resolved_path)
        if (
            not resolved_path.is_absolute()
            or resolved_path.name != log.logical_name
            or (
                expected_resolved_workdir is not None
                and resolved_path.parent != expected_resolved_workdir
            )
        ):
            raise ValueError("remote parser-file resolved path violates its NEB image binding")
    parser_file: VaspNebParserFile = VaspNebParserFile.model_validate(
        {
            "logical_name": log.logical_name,
            "source_ref": log.source_ref,
            "requested_path": path_observation.requested_path,
            "resolved_path": path_observation.resolved_path if exists else None,
            "exists": exists,
            "full_size_bytes": path_observation.byte_size if exists else None,
            "truncated": bool(log.truncated) if exists else False,
            "text": log.tail if exists else "",
        }
    )
    return parser_file


def _resolved_remote_neb_root(
    snapshot: MonitorSnapshotReceipt,
    *,
    remote_workdir: str,
) -> PurePosixPath:
    trusted_root = _trusted_remote_vasp_workdir(snapshot, remote_workdir=remote_workdir)
    root_logs = [log for log in snapshot.logs if log.source_ref.startswith("parser_file:")]
    for log in root_logs:
        expected_path = str(PurePosixPath(remote_workdir) / log.logical_name)
        if log.path_observation.requested_path != expected_path:
            raise ValueError("remote root parser-file requested path violates the NEB root binding")
        resolved_path = log.path_observation.resolved_path
        if resolved_path is not None:
            resolved = PurePosixPath(resolved_path)
            if resolved != trusted_root / log.logical_name:
                raise ValueError(
                    "remote root parser-file resolved path violates the trusted workdir"
                )
    return trusted_root


def _trusted_remote_vasp_workdir(
    snapshot: MonitorSnapshotReceipt,
    *,
    remote_workdir: str,
) -> PurePosixPath:
    matches = [
        observation
        for observation in snapshot.transport_receipt.observations
        if observation.logical_name == "vasp_workdir"
        and observation.requested_path == remote_workdir
    ]
    if len(matches) != 1:
        raise ValueError("remote snapshot must contain one trusted workdir observation")
    observation = matches[0]
    resolved_path = observation.resolved_path
    if (
        observation.status != TransportPathStatus.OBSERVED
        or resolved_path is None
        or not PurePosixPath(resolved_path).is_absolute()
    ):
        raise ValueError("remote snapshot trusted workdir observation is not observed and absolute")
    return PurePosixPath(resolved_path)


def _resolved_remote_image_workdirs(
    snapshot: MonitorSnapshotReceipt,
    *,
    remote_workdir: str,
    resolved_root: PurePosixPath,
) -> dict[str, PurePosixPath | None]:
    resolved_workdirs: dict[str, PurePosixPath | None] = {}
    for image in snapshot.images:
        expected_workdir = str(PurePosixPath(remote_workdir) / image.image_id)
        resolved_workdir: PurePosixPath | None = None
        for log in image.logs:
            expected_path = str(PurePosixPath(expected_workdir) / log.logical_name)
            if log.path_observation.requested_path != expected_path:
                raise ValueError("remote parser-file requested path does not match its NEB image")
            resolved_path = log.path_observation.resolved_path
            if resolved_path is None:
                continue
            expected_resolved_path = resolved_root / image.image_id / log.logical_name
            if PurePosixPath(resolved_path) != expected_resolved_path:
                raise ValueError("remote parser-file resolved path violates the NEB root binding")
            resolved_workdir = expected_resolved_path.parent
        resolved_workdirs[image.image_id] = resolved_workdir
    return resolved_workdirs


def _snapshot_runtime_fatal_evidence(
    snapshot: MonitorSnapshotReceipt,
) -> tuple[tuple[str, ...], RuntimeFatalState]:
    markers = tuple(
        dict.fromkeys(
            fatal.marker
            for fatal in snapshot.fatal_markers
            if any(not source_ref.startswith("image_file:") for source_ref in fatal.source_refs)
        )
    )
    if markers:
        return markers, "observed"
    stderr_logs = tuple(
        log
        for log in snapshot.logs
        if log.logical_name == "vasp.err" and log.source_ref.startswith("log:")
    )
    if any(
        log.path_observation.status == TransportPathStatus.OBSERVED and not log.truncated
        for log in stderr_logs
    ):
        return (), "none_observed"
    return (), "unknown"


def _remote_vasp_neb_observation(
    arguments: JsonDict,
    *,
    remote_workdir: str,
    target: str,
    operation: VaspNebObservationOperation,
) -> VaspNebObservation:
    snapshot = _remote_vasp_neb_snapshot(
        arguments,
        remote_workdir=remote_workdir,
        target=target,
    )
    snapshot_fatal_markers, snapshot_fatal_status = _snapshot_runtime_fatal_evidence(snapshot)
    request_id = f"vasp-neb:{operation.value}:{snapshot.snapshot_id}"
    if not snapshot.images:
        observation_status = (
            VaspNebObservationStatus.BLOCKED
            if snapshot.transport_receipt.status == TransportReceiptStatus.BLOCKED
            else VaspNebObservationStatus.FAILED
        )
        return VaspNebObservation(
            request_id=request_id,
            operation=operation,
            source_snapshot_id=snapshot.snapshot_id,
            observed_at=snapshot.observed_at,
            target=snapshot.target,
            requested_workdir=remote_workdir,
            path_domain=TransportPathDomain.REMOTE_POSIX,
            transport_receipt=snapshot.transport_receipt,
            status=observation_status,
            images=(),
            snapshot_runtime_fatal_markers=snapshot_fatal_markers,
            snapshot_runtime_fatal_status=snapshot_fatal_status,
            parser_blockers=tuple(
                [
                    f"snapshot_{snapshot.status.value}_without_images",
                    *(
                        ("snapshot_runtime_fatal_markers_observed",)
                        if snapshot_fatal_markers
                        else ()
                    ),
                ]
            ),
        )
    resolved_root = _resolved_remote_neb_root(
        snapshot,
        remote_workdir=remote_workdir,
    )
    resolved_workdirs = _resolved_remote_image_workdirs(
        snapshot,
        remote_workdir=remote_workdir,
        resolved_root=resolved_root,
    )
    image_inputs = tuple(
        VaspNebImageInput.model_validate(
            {
                "image_id": image.image_id,
                "role": image.role,
                "requested_workdir": image.workdir_observation.requested_path,
                "resolved_workdir": (
                    str(resolved_workdirs[image.image_id])
                    if resolved_workdirs[image.image_id] is not None
                    else image.workdir_observation.resolved_path
                ),
                "files": tuple(
                    _monitor_log_to_neb_parser_file(
                        log,
                        expected_workdir=image.workdir_observation.requested_path,
                        expected_resolved_workdir=resolved_workdirs[image.image_id],
                    )
                    for log in image.logs
                    if log.logical_name in VASP_NEB_PARSER_FILE_LIMITS
                ),
            }
        )
        for image in snapshot.images
    )
    request = VaspNebObservationRequest(
        request_id=request_id,
        operation=operation,
        source_snapshot_id=snapshot.snapshot_id,
        observed_at=snapshot.observed_at,
        target=snapshot.target,
        requested_workdir=remote_workdir,
        path_domain=TransportPathDomain.REMOTE_POSIX,
        transport_receipt=snapshot.transport_receipt,
        images=image_inputs,
        snapshot_runtime_fatal_markers=snapshot_fatal_markers,
        snapshot_runtime_fatal_status=snapshot_fatal_status,
    )
    return parse_vasp_neb_observation(request)


def _local_neb_parser_file(
    path: Path, logical_name: VaspNebParserLogicalName
) -> tuple[VaspNebParserFile, TransportPathObservation]:
    requested_path = str(path)
    if path.is_symlink():
        parser_file = VaspNebParserFile(
            logical_name=logical_name,
            source_ref=f"local_file:{requested_path}",
            requested_path=requested_path,
            exists=False,
        )
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=requested_path,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.FAILED,
            exists=None,
            error=TransportObservationError(
                failure_class="local_vasp_parser_file_symlink_rejected",
                message="local VASP parser files must not be symbolic links",
                retryable=False,
            ),
        )
        return parser_file, observation
    if not path.is_file():
        parser_file = VaspNebParserFile(
            logical_name=logical_name,
            source_ref=f"local_file:{requested_path}",
            requested_path=requested_path,
            exists=False,
        )
        observation = TransportPathObservation(
            logical_name=logical_name,
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=requested_path,
            resolved_path=None,
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.MISSING,
            exists=False,
        )
        return parser_file, observation
    full_size = path.stat().st_size
    limit = VASP_NEB_PARSER_FILE_LIMITS[logical_name]
    with path.open("rb") as handle:
        if full_size > limit:
            handle.seek(full_size - limit)
        raw = handle.read(limit)
    text = raw.decode("utf-8", errors="ignore")
    observed_size = len(text.encode("utf-8"))
    parser_file = VaspNebParserFile(
        logical_name=logical_name,
        source_ref=f"local_file:{requested_path}",
        requested_path=requested_path,
        resolved_path=str(path.resolve()),
        exists=True,
        full_size_bytes=full_size,
        truncated=full_size > observed_size,
        text=text,
    )
    observation = TransportPathObservation(
        logical_name=logical_name,
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        requested_path=requested_path,
        resolved_path=str(path.resolve()),
        missing_policy=TransportMissingPolicy.REPORT,
        status=TransportPathStatus.OBSERVED,
        exists=True,
        byte_size=full_size,
    )
    return parser_file, observation


def _local_vasp_stderr_evidence(
    path: Path,
) -> tuple[tuple[str, ...], RuntimeFatalState, TransportPathObservation]:
    requested_path = str(path)
    if path.is_symlink():
        return (
            (),
            "unknown",
            TransportPathObservation(
                logical_name="vasp.err",
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                requested_path=requested_path,
                resolved_path=None,
                missing_policy=TransportMissingPolicy.REPORT,
                status=TransportPathStatus.FAILED,
                exists=None,
                error=TransportObservationError(
                    failure_class="local_vasp_stderr_symlink_rejected",
                    message="local VASP stderr must not be a symbolic link",
                    retryable=False,
                ),
            ),
        )
    if not path.is_file():
        return (
            (),
            "unknown",
            TransportPathObservation(
                logical_name="vasp.err",
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                requested_path=requested_path,
                resolved_path=None,
                missing_policy=TransportMissingPolicy.REPORT,
                status=TransportPathStatus.MISSING,
                exists=False,
            ),
        )
    full_size = path.stat().st_size
    limit = 64 * 1024
    with path.open("rb") as handle:
        if full_size > limit:
            handle.seek(full_size - limit)
        raw = handle.read(limit)
    text = raw.decode("utf-8", errors="ignore")
    markers = tuple(str(marker) for marker in summarize_vasp_stderr_text(text)["markers"])
    status: RuntimeFatalState = (
        "observed" if markers else "unknown" if full_size > len(raw) else "none_observed"
    )
    return (
        markers,
        status,
        TransportPathObservation(
            logical_name="vasp.err",
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=requested_path,
            resolved_path=str(path.resolve()),
            missing_policy=TransportMissingPolicy.REPORT,
            status=TransportPathStatus.OBSERVED,
            exists=True,
            byte_size=full_size,
        ),
    )


def _local_vasp_neb_observation(
    workdir: Path, *, operation: VaspNebObservationOperation
) -> VaspNebObservation:
    observed_at = datetime.now(UTC)
    image_dirs = (
        sorted(
            (child for child in workdir.iterdir() if child.is_dir() and child.name.isdigit()),
            key=lambda child: int(child.name),
        )
        if workdir.is_dir()
        else []
    )
    if len(image_dirs) > 32:
        raise ValueError("NEB parser supports at most 32 numeric image directories")
    path_observations: list[TransportPathObservation] = [
        TransportPathObservation(
            logical_name="neb_workdir",
            path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
            requested_path=str(workdir),
            resolved_path=str(workdir) if workdir.is_dir() else None,
            missing_policy=TransportMissingPolicy.REQUIRED,
            status=(
                TransportPathStatus.OBSERVED if workdir.is_dir() else TransportPathStatus.MISSING
            ),
            exists=workdir.is_dir(),
        )
    ]
    snapshot_fatal_markers, snapshot_fatal_status, stderr_observation = _local_vasp_stderr_evidence(
        workdir / "vasp.err"
    )
    path_observations.append(stderr_observation)
    image_inputs: list[VaspNebImageInput] = []
    for index, image_dir in enumerate(image_dirs):
        path_observations.append(
            TransportPathObservation(
                logical_name="image_workdir",
                path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
                requested_path=str(image_dir),
                resolved_path=str(image_dir.resolve()),
                missing_policy=TransportMissingPolicy.REQUIRED,
                status=TransportPathStatus.OBSERVED,
                exists=True,
            )
        )
        files: list[VaspNebParserFile] = []
        for logical_name in VASP_NEB_PARSER_FILE_LIMITS:
            parser_file, path_observation = _local_neb_parser_file(
                image_dir / logical_name,
                logical_name,
            )
            files.append(parser_file)
            path_observations.append(path_observation)
        image_inputs.append(
            VaspNebImageInput.model_validate(
                {
                    "image_id": image_dir.name,
                    "role": (
                        "initial"
                        if index == 0
                        else "final"
                        if index == len(image_dirs) - 1
                        else "internal"
                    ),
                    "requested_workdir": str(image_dir),
                    "resolved_workdir": str(image_dir.resolve()),
                    "files": tuple(files),
                }
            )
        )
    receipt_status = (
        TransportReceiptStatus.COMPLETED
        if workdir.is_dir() and image_inputs
        else TransportReceiptStatus.FAILED
    )
    receipt = project_transport_receipt(
        {},
        operation=TransportOperation.PARSER_INPUT,
        execution_location=TransportExecutionLocation.LOCAL_PROCESS,
        transport=TransportKind.LOCAL_FILESYSTEM,
        target=None,
        client_workdir=str(PROJECT_ROOT),
        observations=tuple(path_observations),
        observed_at=observed_at,
        receipt_status=receipt_status,
        limitations=("bounded_local_neb_parser_files",),
    )["transport_receipt"]
    request = VaspNebObservationRequest(
        request_id=f"vasp-neb:{operation.value}:local:{observed_at.isoformat()}",
        operation=operation,
        source_snapshot_id=f"local-neb-snapshot:{observed_at.isoformat()}",
        observed_at=observed_at,
        target=None,
        requested_workdir=str(workdir),
        path_domain=TransportPathDomain.LOCAL_FILESYSTEM,
        transport_receipt=receipt,
        images=tuple(image_inputs),
        snapshot_runtime_fatal_markers=snapshot_fatal_markers,
        snapshot_runtime_fatal_status=snapshot_fatal_status,
    )
    return parse_vasp_neb_observation(request)


def vasp_parse_neb(arguments: JsonDict) -> JsonDict:
    location, workdir, target = _resolve_vasp_neb_parser_input(arguments)
    if location == "remote":
        assert isinstance(workdir, str) and target is not None
        return _remote_vasp_neb_observation(
            arguments,
            remote_workdir=workdir,
            target=target,
            operation=VaspNebObservationOperation.PARSE,
        ).model_dump(mode="json")
    assert isinstance(workdir, Path)
    observation = _local_vasp_neb_observation(
        workdir,
        operation=VaspNebObservationOperation.PARSE,
    )
    return observation.model_dump(mode="json")


def vasp_neb_check(arguments: JsonDict) -> JsonDict:
    location, workdir, target = _resolve_vasp_neb_parser_input(arguments)
    if location == "remote":
        assert isinstance(workdir, str) and target is not None
        return _remote_vasp_neb_observation(
            arguments,
            remote_workdir=workdir,
            target=target,
            operation=VaspNebObservationOperation.CHECK,
        ).model_dump(mode="json")
    assert isinstance(workdir, Path)
    observation = _local_vasp_neb_observation(
        workdir,
        operation=VaspNebObservationOperation.CHECK,
    )
    return observation.model_dump(mode="json")


def vasp_neb_qualify_barrier(arguments: JsonDict) -> JsonDict:
    request = VaspNebBarrierQualificationRequest.model_validate(arguments["request"])
    result = qualify_vasp_neb_barrier(request).model_dump(mode="json")
    if settings := arguments.get("prepare_ts_frequency"):
        try:
            result["ts_frequency_input"] = prepare_neb_ts_frequency(request, result, settings)
        except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
            result["ts_frequency_input"] = {"status": "unavailable", "reason": str(exc)}
    if corrections := arguments.get("harmonic_correction"):
        try:
            result["harmonic_barriers"] = _neb_harmonic_barriers(result, corrections)
        except (ImportError, OSError, ValueError, KeyError, TypeError) as exc:
            result["harmonic_barriers"] = {"status": "unavailable", "reason": str(exc)}
    return result


def prepare_neb_ts_frequency(
    request: VaspNebBarrierQualificationRequest, result: JsonDict, settings: JsonDict,
) -> JsonDict:
    from pymatgen.io.vasp.inputs import Incar

    if result["qualification_ceiling"] != "internal_review_candidate":
        raise ValueError("neb_barrier_review_required_before_ts_frequency")
    image_id = result["transition_image_id"]
    image = next((image for image in request.observation.images if image.image_id == image_id), None)
    if (
        image is None or image.role != "internal" or image.structure is None
        or image.structure.source_file != "CONTCAR" or not re.fullmatch(r"\d+", image_id)
    ):
        raise ValueError("qualified_internal_contcar_required")
    root = Path(settings["neb_workdir"]).resolve()
    source = (root / image_id / "CONTCAR").resolve()
    if not source.is_relative_to(root):
        raise ValueError("ts_contcar_required_under_neb_workdir")
    poscar = source.read_bytes()
    if parse_neb_structure_fingerprint(poscar.decode(), source_file="CONTCAR") != image.structure:
        raise ValueError("ts_contcar_differs_from_qualified_image")
    source_sha256 = hashlib.sha256(poscar).hexdigest()
    incar_path = (root / "INCAR").resolve()
    if not incar_path.is_relative_to(root):
        raise ValueError("neb_incar_required_under_workdir")
    incar_bytes = incar_path.read_bytes()
    if hashlib.sha256(incar_bytes).hexdigest() != request.input_evidence.incar_sha256:
        raise ValueError("neb_incar_differs_from_qualified_input")
    incar = Incar.from_str(incar_bytes.decode())
    for tag in ("IMAGES", "SPRING", "LCLIMB", "ICHAIN", "IOPT", "LNEBCELL", "EDIFFG"):
        incar.pop(tag, None)
    potim = settings["potim_angstrom"]
    if not math.isfinite(potim) or potim <= 0:
        raise ValueError("positive_finite_displacement_required")
    incar.update(IBRION=5, ISIF=2, NFREE=2, NSW=1, POTIM=potim, ISTART=0, ICHARG=2)
    if policy := settings.get("selective_dynamics_policy"):
        poscar, _ = apply_selective_dynamics_policy_to_poscar(poscar, policy)
    files = {"POSCAR": poscar, "INCAR": str(incar).encode()}
    for name in ("KPOINTS", "POTCAR"):
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError(f"ts_frequency_reference_input_outside_workdir:{name}")
        files[name] = path.read_bytes()
        if not files[name]:
            raise ValueError(f"ts_frequency_reference_input_empty:{name}")
    potcar = parse_potcar_metadata_bytes(files["POTCAR"])
    if (
        potcar["symbols"] != list(image.structure.species)
        or potcar["dataset_end_count"] != len(image.structure.species)
    ):
        raise ValueError("ts_frequency_potcar_order_mismatch")
    path = root / settings["output_directory"]
    destination = path.parent.resolve() / path.name
    if destination == root or not destination.is_relative_to(root):
        raise ValueError("ts_frequency_destination_required_under_neb_workdir")
    publish_new_vasp_bundle(destination, {".": files})
    return {
        "status": "inputs_prepared",
        "task_family": "phonon",
        "workdir": str(destination),
        "transition_image_id": image_id,
        "source_contcar": str(source),
        "source_contcar_sha256": source_sha256,
        "input_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
        "project_prepare_arguments": {"engine": "vasp", "task_family": "phonon", "workdir": str(destination)},
        "submission_performed": False,
    }


def _neb_harmonic_barriers(result: JsonDict, settings: JsonDict) -> JsonDict:
    if result["forward_barrier_ev"] is None or result["reverse_barrier_ev"] is None:
        raise ValueError("electronic_neb_barriers_required")
    paths = {state: Path(settings[f"{state}_outcar"]).resolve()
             for state in ("initial", "transition", "final")}
    if len(set(paths.values())) != len(paths):
        raise ValueError("distinct_state_frequency_outcars_required")
    states = {
        state: outcar_harmonic_thermochemistry(
            path,
            temperature=settings["temperature_k"],
            expected_mode_count=settings["expected_mode_count"],
            transition_state=(state == "transition"),
        )
        for state, path in paths.items()
    }
    barriers = {}
    for direction, endpoint in (("forward", "initial"), ("reverse", "final")):
        electronic = result[f"{direction}_barrier_ev"]
        barriers[direction] = {
            "electronic_barrier_ev": electronic,
            "zero_point_corrected_barrier_ev": (
                electronic + states["transition"]["zero_point_energy_ev"]
                - states[endpoint]["zero_point_energy_ev"]
            ),
            "harmonic_free_energy_barrier_ev": (
                electronic + states["transition"]["frequency_correction_ev"]
                - states[endpoint]["frequency_correction_ev"]
            ),
        }
    return {
        "status": "review",
        "temperature_k": settings["temperature_k"],
        "state_frequency_binding": "caller_supplied",
        "states": states,
        **barriers,
    }


def vasp_neb_qualify_project(arguments: JsonDict) -> JsonDict:
    try:
        project_root = Path(str(arguments["project_root"]))
        if project_root.is_symlink() or not project_root.is_dir():
            raise ValueError("project root is not a real directory")
        project_root = project_root.resolve(strict=True)
        task_ref = DomainRef.model_validate(arguments["task_ref"])
        if task_ref.ref_type != "calculation_task":
            raise ValueError("task ref type mismatch")
    except (OSError, ValidationError, ValueError):
        return _blocked_neb_project_qualification(
            arguments.get("task_ref"),
            "neb_project_qualification_input_invalid",
        )
    try:
        factory = (
            _neb_project_qualification_runtime_factory
            or _neb_project_runtime_factory_from_environment()
        )
        runtime = factory(project_root)
        qualify = getattr(runtime, "qualify_neb_project", None)
        if not callable(qualify):
            raise TypeError("runtime qualifier is unavailable")
        result = qualify(task_ref)
        if not hasattr(result, "model_dump"):
            raise TypeError("runtime qualifier returned an untyped result")
        return result.model_dump(mode="json")
    except Exception as exc:
        blocker = getattr(exc, "blocker", "neb_project_qualification_runtime_failed")
        return _blocked_neb_project_qualification(task_ref, str(blocker))


def _neb_project_runtime_factory_from_environment() -> Callable[[Path], object]:
    factory_path = os.environ.get(
        "CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY",
        "structure_review_factory:build_structure_review_service",
    ).strip()
    module_name, separator, attribute_name = factory_path.partition(":")
    if not separator or not module_name or not attribute_name:
        raise RuntimeError("NEB project qualification runtime factory is invalid")
    module = importlib.import_module(module_name)
    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise TypeError("NEB project qualification runtime factory is unavailable")
    return factory


def _blocked_neb_project_qualification(
    task_ref: object,
    blocker: str,
) -> JsonDict:
    return {
        "status": "blocked",
        "task_ref": (
            task_ref.model_dump(mode="json")
            if isinstance(task_ref, DomainRef)
            else task_ref
            if isinstance(task_ref, dict)
            else None
        ),
        "blockers": [blocker],
        "full_artifact_readback_verified": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def vasp_parse_outcar_summary(arguments: JsonDict) -> JsonDict:
    raw_path = str(arguments["path"])
    remote_path, transport_payload, remote_blocker = _remote_parser_snapshot(
        arguments, logical_name="OUTCAR"
    )
    if remote_blocker is not None:
        return remote_blocker
    if remote_path is not None and transport_payload is not None:
        local_payload = vasp_parse_outcar_summary(
            {"path": str(remote_path), "max_bytes": arguments.get("max_bytes")}
        )
        return _remote_parser_result(
            local_payload,
            raw_path=raw_path,
            transport_payload=transport_payload,
        )
    path, blocker = local_vasp_parser_input(raw_path, logical_name="OUTCAR")
    if blocker is not None:
        return blocker
    assert path is not None
    return project_local_vasp_parser_result(
        {
            "status": "ok",
            "path": str(path),
            **stream_outcar_summary(path, int(arguments.get("max_bytes") or 2_000_000)),
        },
        raw_path=raw_path,
        path=path,
        logical_name="OUTCAR",
    )


def vasp_parse_vasprun(arguments: JsonDict) -> JsonDict:
    raw_path = str(arguments["path"])
    remote_path, transport_payload, remote_blocker = _remote_parser_snapshot(
        arguments, logical_name="vasprun.xml"
    )
    if remote_blocker is not None:
        return remote_blocker
    if remote_path is not None and transport_payload is not None:
        local_payload = vasp_parse_vasprun(
            {"path": str(remote_path), "max_bytes": arguments.get("max_bytes")}
        )
        return _remote_parser_result(
            local_payload,
            raw_path=raw_path,
            transport_payload=transport_payload,
        )
    path, blocker = local_vasp_parser_input(raw_path, logical_name="vasprun.xml")
    if blocker is not None:
        return blocker
    assert path is not None
    return project_local_vasp_parser_result(
        {
            "path": str(path),
            **stream_vasprun_summary(path, int(arguments.get("max_bytes") or 2_000_000)),
        },
        raw_path=raw_path,
        path=path,
        logical_name="vasprun.xml",
    )


def vasp_diagnose_convergence(arguments: JsonDict) -> JsonDict:
    workdir = optional_string(arguments.get("workdir"))
    oszicar_path = Path(
        str(arguments.get("oszicar") or (Path(workdir) / "OSZICAR" if workdir else ""))
    )
    outcar_path = Path(
        str(arguments.get("outcar") or (Path(workdir) / "OUTCAR" if workdir else ""))
    )
    err_path = Path(
        str(arguments.get("vasp_err") or (Path(workdir) / "vasp.err" if workdir else ""))
    )
    contcar_path = Path(
        str(arguments.get("contcar") or (Path(workdir) / "CONTCAR" if workdir else ""))
    )
    runbook_path = Path(
        str(arguments.get("runbook") or (Path(workdir) / "runbook.md" if workdir else ""))
    )
    oszicar = vasp_parse_oszicar({"path": str(oszicar_path)}) if oszicar_path.exists() else None
    outcar = (
        vasp_parse_outcar_summary({"path": str(outcar_path), "max_bytes": 2_000_000})
        if outcar_path.exists()
        else None
    )
    stderr_summary = parse_vasp_stderr(err_path) if err_path.exists() else None
    contcar_summary = parse_poscar_summary(contcar_path) if contcar_path.exists() else None
    runbook_summary = parse_runbook_summary(runbook_path) if runbook_path.exists() else None
    incar = parse_incar(Path(workdir) / "INCAR") if workdir else {}
    if not incar and arguments.get("incar_text"):
        incar = parse_incar_text(str(arguments["incar_text"]))
    convergence = classify_vasp_convergence(
        task_type=optional_string(arguments.get("task_type")),
        incar=incar,
        oszicar_summary=oszicar or {},
        outcar_summary=outcar or {},
    )
    normalized_task_type = normalize_profile(optional_string(arguments.get("task_type")) or "")
    inferred_frequency = (
        normalize_incar_value(incar["IBRION"])
        in {
            "5",
            "6",
            "7",
            "8",
        }
        if "IBRION" in incar
        else False
    )
    frequency_review = frequency_science_review(
        arguments,
        outcar or {},
        is_frequency=normalized_task_type in {"phonon", "frequency", "freq"} or inferred_frequency,
    )
    requires_contcar = normalized_task_type not in {"phonon"} and not inferred_frequency
    failure_class = "unknown"
    action = "inspect OUTCAR/OSZICAR and rerun parser with full files"
    if stderr_summary and stderr_summary["markers"]:
        failure_class = "stderr_runtime_error"
        action = "inspect vasp.err/stdout before restarting or accepting outputs"
    elif outcar and outcar["error_markers"]:
        failure_class = "runtime_error_marker"
        action = "open repair branch and inspect OUTCAR error markers"
    elif outcar and outcar["nelm_reached"]:
        failure_class = "electronic_nonconvergence"
        action = "inspect NELM/ALGO/MIXING/EDIFF settings and restart policy"
    elif convergence["status"] == "converged" and outcar and outcar["completed"]:
        failure_class = "converged"
        action = "collect final artifacts and run acceptance check"
        if requires_contcar and not contcar_summary:
            failure_class = "converged_missing_contcar"
            action = "verify final structure artifact before accepting the run"
    elif outcar and outcar["completed"] and convergence["status"] == "not_converged":
        failure_class = "completed_without_required_accuracy"
        action = "inspect convergence criteria and final ionic/electronic state"
    elif outcar and outcar["completed"]:
        failure_class = "convergence_unknown"
        action = "collect the missing convergence evidence before qualification"
    elif oszicar and oszicar["ionic_step_count"] > 0:
        failure_class = "partial_progress"
        action = "check NELM/EDIFF/geometry settings before restart"
    elif not oszicar and not outcar:
        failure_class = "missing_outputs"
        action = "verify run directory and scheduler stdout/stderr"
    return {
        "status": "ok",
        "failure_class": failure_class,
        "convergence": convergence,
        "suggested_next_action": action,
        "oszicar_summary": oszicar,
        "outcar_summary": outcar,
        "stderr_summary": stderr_summary,
        "contcar_summary": contcar_summary,
        "runbook_summary": runbook_summary,
        "frequency_review": frequency_review,
        "output_trends": summarize_output_trends(outcar, oszicar),
        "iteration_limits": vasp_iteration_limits(incar, oszicar),
    }


def vasp_iteration_limits(incar: dict[str, str], oszicar: JsonDict | None) -> JsonDict:
    oszicar = oszicar or {}
    history = oszicar.get("electronic_history") or {}
    cycles = history.get("cycles") or []
    last_iterations = [cycle["steps"][-1]["N"] for cycle in cycles if cycle["steps"]]
    last_ionic = (oszicar.get("ionic_steps") or [])[-1:]
    nelm = int_or_none(incar.get("NELM", ""))
    return {
        "configured_nelm": nelm,
        "configured_nsw": int_or_none(incar.get("NSW", "")),
        "last_electronic_iteration": (
            last_iterations[-1] if last_iterations
            else (oszicar.get("last_electronic_step") or {}).get("iteration")
        ),
        "last_ionic_step": last_ionic[0]["step"] if last_ionic else None,
        "nelm_limit_contacts": (
            sum(iteration == nelm for iteration in last_iterations if iteration is not None)
            if nelm is not None and any(iteration is not None for iteration in last_iterations)
            else None
        ),
    }


def frequency_science_review(
    arguments: JsonDict,
    outcar_summary: JsonDict,
    *,
    is_frequency: bool,
) -> JsonDict | None:
    if not is_frequency:
        return None
    expected = int_or_none(
        str(arguments["expected_frequency_modes"])
        if arguments.get("expected_frequency_modes") is not None
        else None
    )
    allowed_imaginary = int_or_none(
        str(arguments["allowed_imaginary_mode_count"])
        if arguments.get("allowed_imaginary_mode_count") is not None
        else None
    )
    tolerance = float_or_none(
        str(arguments["imaginary_mode_tolerance_cm1"])
        if arguments.get("imaginary_mode_tolerance_cm1") is not None
        else None
    )
    if tolerance is None:
        tolerance = 1.0
    observed = int(outcar_summary.get("frequency_mode_count") or 0)
    imaginary_modes = [
        float(value)
        for value in outcar_summary.get("frequency_imaginary_modes_cm1") or []
        if isinstance(value, (int, float))
    ]
    significant_imaginary = [value for value in imaginary_modes if value < -tolerance]
    mode_count_complete = None if expected is None else observed == expected
    imaginary_within_policy = (
        None if allowed_imaginary is None else len(significant_imaginary) <= allowed_imaginary
    )
    blockers: list[str] = []
    if expected is not None and mode_count_complete is False:
        blockers.append("frequency_mode_count_mismatch")
    if allowed_imaginary is not None and imaginary_within_policy is False:
        blockers.append("frequency_imaginary_mode_limit_exceeded")
    # A frequency result is scientifically qualified only when both policy
    # dimensions are explicit: expected mode count and tolerated imaginary
    # modes. Supplying one leaves the physical acceptance decision incomplete.
    configured = expected is not None and allowed_imaginary is not None
    if not configured:
        blockers.append("frequency_acceptance_policy_missing")
    return {
        "status": "pass" if configured and not blockers else "needs_review",
        "policy_configured": configured,
        "expected_mode_count": expected,
        "observed_mode_count": observed,
        "mode_count_complete": mode_count_complete,
        "allowed_imaginary_mode_count": allowed_imaginary,
        "imaginary_mode_tolerance_cm1": tolerance,
        "imaginary_mode_count": len(significant_imaginary),
        "imaginary_modes_cm1": significant_imaginary[:20],
        "imaginary_modes_within_policy": imaginary_within_policy,
        "blockers": blockers,
    }


def classify_vasp_convergence(
    *,
    task_type: str | None,
    incar: dict[str, str],
    oszicar_summary: JsonDict,
    outcar_summary: JsonDict,
) -> JsonDict:
    """Classify electronic and ionic convergence using task-appropriate evidence."""

    normalized_task = normalize_profile(task_type) if task_type else ""
    nsw = positive_int(incar.get("NSW"), default=-1)
    is_static = normalized_task in {"static", "single_point", "singlepoint"} or nsw == 0
    ibrion = normalize_incar_value(incar["IBRION"]) if "IBRION" in incar else None
    is_frequency = normalized_task in {"phonon", "frequency", "freq"} or ibrion in {
        "5",
        "6",
        "7",
        "8",
    }
    ediff = float_or_none(incar.get("EDIFF"))
    ionic_marker = bool(outcar_summary.get("reached_required_accuracy"))
    completed = bool(outcar_summary.get("completed"))
    if outcar_summary.get("truncated"):
        return {
            "status": "unknown",
            "mode": "incomplete_log",
            "reason": "OUTCAR was sampled; full evidence is required for qualification.",
        }
    if ionic_marker and completed and not outcar_summary.get("nelm_reached"):
        return {
            "status": "converged",
            "mode": "ionic_and_electronic",
            "criterion": "OUTCAR reached required accuracy marker",
            "thresholds": {"EDIFF": ediff, "EDIFFG": float_or_none(incar.get("EDIFFG"))},
            "evidence": {"outcar_completed": True, "reached_required_accuracy": True},
            "reason": "VASP emitted its required-accuracy completion marker.",
        }
    if bool(outcar_summary.get("nelm_reached")):
        return {
            "status": "not_converged",
            "mode": "electronic",
            "criterion": "electronic iteration limit or eigensolver failure",
            "thresholds": {"EDIFF": ediff},
            "evidence": {"nelm_reached": True},
            "reason": "OUTCAR reports that electronic convergence did not finish normally.",
        }
    if is_frequency:
        if completed:
            return {
                "status": "converged",
                "mode": "frequency_output",
                "criterion": "OUTCAR completed without electronic nonconvergence",
                "thresholds": {"EDIFF": ediff, "IBRION": ibrion, "NFREE": incar.get("NFREE")},
                "evidence": {
                    "outcar_completed": True,
                    "reached_required_accuracy": ionic_marker,
                    "nelm_reached": False,
                },
                "reason": "Frequency/phonon tasks do not emit the ionic relaxation accuracy marker; completion is assessed from the raw OUTCAR and electronic error markers.",
            }
        return {
            "status": "unknown",
            "mode": "frequency_output",
            "criterion": "OUTCAR completion marker is required for frequency qualification",
            "thresholds": {"EDIFF": ediff, "IBRION": ibrion, "NFREE": incar.get("NFREE")},
            "evidence": {"outcar_completed": completed, "nelm_reached": False},
            "reason": "Frequency output is incomplete or lacks the raw OUTCAR completion marker.",
        }
    if is_static and ediff is not None and ediff > 0:
        last_step = oszicar_summary.get("last_electronic_step")
        if isinstance(last_step, dict):
            delta_energy = float_or_none(str(last_step.get("delta_energy_ev")))
            delta_eigenvalue = float_or_none(str(last_step.get("delta_eigenvalue_ev")))
            evidence = {
                "outcar_completed": completed,
                "nelm_reached": False,
                "electronic_step_count": oszicar_summary.get("electronic_step_count"),
                "last_delta_energy_ev": delta_energy,
                "last_delta_eigenvalue_ev": delta_eigenvalue,
            }
            if (
                completed
                and delta_energy is not None
                and delta_eigenvalue is not None
                and abs(delta_energy) < ediff
                and abs(delta_eigenvalue) < ediff
            ):
                return {
                    "status": "converged",
                    "mode": "electronic_only",
                    "criterion": "both final OSZICAR electronic energy changes are below EDIFF",
                    "thresholds": {"EDIFF": ediff},
                    "evidence": evidence,
                    "reason": "Static task has no ionic relaxation; both final electronic changes satisfy EDIFF.",
                }
            return {
                "status": "unknown",
                "mode": "electronic_only",
                "criterion": "both final OSZICAR electronic energy changes must be below EDIFF",
                "thresholds": {"EDIFF": ediff},
                "evidence": evidence,
                "reason": "Available output does not prove the static electronic stopping criterion.",
            }
    return {
        "status": "unknown",
        "mode": "ionic" if not is_static else "electronic_only",
        "criterion": "task-specific convergence evidence",
        "thresholds": {"EDIFF": ediff, "EDIFFG": float_or_none(incar.get("EDIFFG"))},
        "evidence": {
            "outcar_completed": completed,
            "reached_required_accuracy": ionic_marker,
            "nelm_reached": bool(outcar_summary.get("nelm_reached")),
        },
        "reason": "Required task-specific convergence evidence is incomplete.",
    }


def vasp_acceptance_check(arguments: JsonDict) -> JsonDict:
    if is_remote_backend(resolve_vasp_backend(arguments)):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_workdir = str(arguments["workdir"])
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            prefix="chem_compute_vasp_acceptance_",
        )
        if snapshot.get("status") != "ok" or not snapshot.get("local_workdir"):
            return {
                "status": "rejected",
                "backend": "remote",
                "target": target,
                "workdir": source_workdir,
                "source_workdir": source_workdir,
                "blockers": ["remote_snapshot_failed"],
                "missing_outputs": [],
                "failure_class": "remote_snapshot_failed",
                "remote": {
                    "status": snapshot.get("status"),
                    "files": snapshot.get("files", []),
                    "execution": snapshot.get("execution", {}),
                },
            }
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if item.get("name")
        }
        result = vasp_acceptance_check(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        result["workdir"] = source_workdir
        return result
    task_type = optional_string(arguments.get("task_type"))
    workdir = Path(str(arguments["workdir"])).resolve()
    normalized_task_type = normalize_profile(task_type) if task_type else ""
    require_contcar = bool(arguments.get("require_contcar", normalized_task_type not in {"phonon"}))
    input_summary = vasp_validate_input_set(
        {
            "workdir": str(workdir),
            "remote_file_metadata": arguments.get("remote_file_metadata"),
        }
    )
    diagnosis = vasp_diagnose_convergence(
        {
            "workdir": str(workdir),
            "runbook": arguments.get("runbook"),
            "task_type": task_type,
            "expected_frequency_modes": arguments.get("expected_frequency_modes"),
            "allowed_imaginary_mode_count": arguments.get("allowed_imaginary_mode_count"),
            "imaginary_mode_tolerance_cm1": arguments.get("imaginary_mode_tolerance_cm1"),
        }
    )
    profile_summary = (
        vasp_validate_incar_profile(
            {
                "workdir": str(workdir),
                "profile": task_type,
                "runbook": arguments.get("runbook"),
            }
        )
        if task_type and normalize_profile(task_type) in INCAR_PROFILES
        else None
    )
    required_outputs = ["OUTCAR", "OSZICAR"]
    if require_contcar:
        required_outputs.append("CONTCAR")
    missing_outputs = [name for name in required_outputs if not (workdir / name).exists()]
    checks = {
        "input_set_valid": input_summary["status"] == "ok",
        "required_outputs_present": not missing_outputs,
        "stderr_clean": not (diagnosis.get("stderr_summary") or {}).get("markers"),
        "outcar_completed": bool((diagnosis.get("outcar_summary") or {}).get("completed")),
        "required_accuracy": (diagnosis.get("convergence") or {}).get("status") == "converged",
        "no_outcar_errors": not (diagnosis.get("outcar_summary") or {}).get("error_markers"),
        "no_nelm_reached": not (diagnosis.get("outcar_summary") or {}).get("nelm_reached"),
        "contcar_parseable": bool(diagnosis.get("contcar_summary")) if require_contcar else True,
        "method_profile_valid": profile_summary["status"] == "ok" if profile_summary else True,
    }
    if diagnosis.get("runbook_summary"):
        runbook_text = diagnosis["runbook_summary"]["lower_text"]
        declared_task_names = {
            str(arguments["task_type"]).lower(),
            normalized_task_type,
        }
        checks["runbook_mentions_task_type"] = not arguments.get("task_type") or any(
            name in runbook_text for name in declared_task_names
        )
    blockers = [name for name, passed in checks.items() if not passed]
    frequency_review = diagnosis.get("frequency_review")
    if isinstance(frequency_review, dict):
        blockers.extend(str(item) for item in frequency_review.get("blockers") or [])
    status = (
        "accepted" if not blockers and diagnosis["failure_class"] == "converged" else "rejected"
    )
    return {
        "status": status,
        "workdir": str(workdir),
        "task_type": optional_string(arguments.get("task_type")),
        "checks": checks,
        "blockers": blockers,
        "missing_outputs": missing_outputs,
        "failure_class": diagnosis["failure_class"],
        "input_summary": input_summary,
        "profile_summary": profile_summary,
        "diagnosis": diagnosis,
        "frequency_review": frequency_review,
    }


def vasp_task_family_check(arguments: JsonDict) -> JsonDict:
    if is_remote_backend(arguments.get("backend")):
        target = normalize_remote_target(optional_string(arguments.get("target")))
        source_workdir = str(arguments["workdir"])
        snapshot = snapshot_remote_single_vasp_workdir(
            source_workdir=source_workdir,
            target=target,
            fixture_mode=optional_string(arguments.get("remote_fixture_mode")),
            max_file_bytes=int(
                arguments.get("remote_max_file_bytes") or MAX_REMOTE_SNAPSHOT_FILE_BYTES
            ),
            prefix="chem_compute_vasp_family_",
        )
        if snapshot.get("status") != "ok" or not snapshot.get("local_workdir"):
            family = str(arguments["task_family"]).strip().lower().replace("-", "_")
            mode = optional_string(arguments.get("mode")) or "acceptance"
            return {
                "status": "needs_attention",
                "backend": "remote",
                "target": target,
                "workdir": source_workdir,
                "source_workdir": source_workdir,
                "task_family": normalize_task_family(family),
                "mode": mode,
                "blockers": ["remote_snapshot_failed"],
                "warnings": [],
                "details": {},
                "input_check_status": "blocked",
                "scientific_qualification_status": "not_evaluated",
                "qualification_boundary": "Input and task-family checks do not establish scientific qualification.",
                "remote": {
                    "status": snapshot.get("status"),
                    "files": snapshot.get("files", []),
                    "execution": snapshot.get("execution", {}),
                },
            }
        local_arguments = dict(arguments)
        local_arguments["backend"] = "local"
        local_arguments["workdir"] = str(snapshot["local_workdir"])
        local_arguments["remote_file_metadata"] = {
            str(item.get("name")): dict(item)
            for item in snapshot.get("files", [])
            if item.get("name")
        }
        result = vasp_task_family_check(local_arguments)
        result["backend"] = "remote"
        result["target"] = target
        result["source_workdir"] = source_workdir
        result["snapshot_workdir"] = str(snapshot["local_workdir"])
        result["remote"] = {
            "status": snapshot.get("status"),
            "files": snapshot.get("files", []),
            "execution": snapshot.get("execution", {}),
        }
        result["workdir"] = source_workdir
        return result
    workdir = Path(str(arguments["workdir"])).resolve()
    family = str(arguments["task_family"]).strip().lower().replace("-", "_")
    mode = optional_string(arguments.get("mode")) or "acceptance"
    return vasp_family_result(
        workdir,
        family,
        mode,
        remote_file_metadata=arguments.get("remote_file_metadata"),
    )


def vasp_family_result(
    workdir: Path,
    family: str,
    mode: str,
    *,
    profile: str | None = None,
    runbook: object | None = None,
    remote_file_metadata: object | None = None,
) -> JsonDict:
    family = normalize_task_family(family)
    if family not in TASK_FAMILY_CHECKS:
        raise ValueError(f"unsupported VASP task family: {family}")
    input_arguments: JsonDict = {"workdir": str(workdir)}
    if remote_file_metadata is not None:
        input_arguments["remote_file_metadata"] = remote_file_metadata
    input_summary = vasp_validate_input_set(input_arguments)
    diagnosis = vasp_diagnose_convergence({"workdir": str(workdir)})
    incar = parse_incar(workdir / "INCAR")
    files = {path.name: path for path in workdir.iterdir()} if workdir.exists() else {}
    result = TASK_FAMILY_CHECKS[family](workdir, incar, files, diagnosis, mode)
    effective_profile = normalize_profile(profile or family)
    require_runbook_profile = False
    profile_summary = (
        vasp_validate_incar_profile(
            {
                "workdir": str(workdir),
                "profile": effective_profile,
                "runbook": runbook,
                "require_runbook_profile": require_runbook_profile,
            }
        )
        if effective_profile in INCAR_PROFILES
        else None
    )
    common_blockers = []
    if input_summary["status"] != "ok":
        common_blockers.append("input_set_invalid")
    if (diagnosis.get("stderr_summary") or {}).get("markers"):
        common_blockers.append("stderr_has_error_markers")
    if mode != "preflight" and profile_summary and profile_summary["status"] != "ok":
        common_blockers.append("method_profile_invalid")
    blockers = [*common_blockers, *result["blockers"]]
    status = "ok" if not blockers else "needs_attention"
    return {
        "status": status,
        "workdir": str(workdir),
        "task_family": family,
        "profile": effective_profile,
        "mode": mode,
        "blockers": blockers,
        "warnings": result["warnings"],
        "details": result["details"],
        "input_summary": input_summary,
        "input_check_status": "passed" if input_summary["status"] == "ok" else "blocked",
        "scientific_qualification_status": "not_evaluated",
        "qualification_boundary": (
            "This task-family result reports input and readiness checks only; it does not "
            "establish scientific qualification or change scientific thresholds."
        ),
        "profile_summary": profile_summary,
        "diagnosis_failure_class": diagnosis["failure_class"],
    }


def normalize_task_family(family: str) -> str:
    aliases = {
        "band": "dos_band",
        "dos": "dos_band",
        "dosband": "dos_band",
        "continuation": "restart",
        "continue": "restart",
        "cont": "restart",
        "recover": "restart",
        "recovery": "restart",
        "ci_neb": "neb",
        "cineb": "neb",
        "md": "aimd",
        "molecular_dynamics": "aimd",
        "soc": "soc_magnetism",
        "magnetism": "soc_magnetism",
        "charge": "charge_post",
        "bader": "charge_post",
        "elf": "charge_post",
        "locpot": "charge_post",
        "eos": "elastic_eos",
        "elastic": "elastic_eos",
        "hse": "hybrid",
        "gw": "hybrid",
        "rpa": "hybrid",
        "adsorption_relax": "adsorption",
        "adsorbate_relax": "adsorption",
        "surface_adsorption_relax": "adsorption",
    }
    return aliases.get(family, family)


def parse_incar(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return parse_incar_text(path.read_text(encoding="utf-8", errors="replace"))


def parse_incar_text(text: str) -> dict[str, str]:
    settings = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].split("!", 1)[0].strip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        settings[key.strip().upper()] = value.strip()
    return settings


def check_neb(
    workdir: Path, incar: dict[str, str], _files: dict[str, Path], _diagnosis: JsonDict, _mode: str
) -> JsonDict:
    image_dirs = sorted(
        (
            path
            for path in workdir.iterdir()
            if path.is_dir() and re.fullmatch(r"\d{2,}", path.name)
        ),
        key=lambda path: int(path.name),
    )
    blockers = []
    warnings = []
    if len(image_dirs) < 3:
        blockers.append("neb_requires_endpoint_and_image_directories")
    if "IMAGES" not in incar:
        blockers.append("incar_missing_images")
    if not any((workdir / name).exists() for name in ["neb.dat", "NEB.dat"]):
        warnings.append("neb_dat_missing")
    missing_poscar = [path.name for path in image_dirs if not (path / "POSCAR").exists()]
    if missing_poscar:
        blockers.append("neb_image_missing_poscar")
    outcar_ready = [path.name for path in image_dirs if (path / "OUTCAR").exists()]
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "image_dirs": [path.name for path in image_dirs],
            "outcar_ready_images": outcar_ready,
            "missing_poscar_images": missing_poscar,
            "ibrion": incar.get("IBRION"),
            "images": incar.get("IMAGES"),
            "lclimb": incar.get("LCLIMB"),
        },
    }


def check_dos_band(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if "KPOINTS" not in files:
        blockers.append("missing_kpoints")
    if mode != "preflight" and not any(
        name in files for name in ["DOSCAR", "EIGENVAL", "vasprun.xml"]
    ):
        blockers.append("missing_dos_band_outputs")
    if incar.get("ICHARG") not in {"11", "11 # non-self-consistent"} and "CHGCAR" not in files:
        warnings.append("static_chgcar_prerequisite_not_seen")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "outputs": existing_names(files, ["DOSCAR", "EIGENVAL", "PROCAR", "vasprun.xml"]),
            "icharg": incar.get("ICHARG"),
            "lorbit": incar.get("LORBIT"),
            "nedos": incar.get("NEDOS"),
        },
    }


def check_phonon(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    ibrion = incar.get("IBRION")
    if ibrion not in {"5", "6", "7", "8"} and "phonopy_disp.yaml" not in files:
        blockers.append("phonon_requires_dfpt_or_displacement_metadata")
    if mode != "preflight" and not any(
        name in files
        for name in ["FORCE_CONSTANTS", "force_constants.hdf5", "vasprun.xml", "OUTCAR"]
    ):
        blockers.append("missing_phonon_force_artifact")
    if "NFREE" not in incar and ibrion in {"5", "6"}:
        warnings.append("nfree_not_explicit")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "ibrion": ibrion,
            "nfree": incar.get("NFREE"),
            "artifacts": existing_names(
                files,
                ["FORCE_CONSTANTS", "force_constants.hdf5", "phonopy_disp.yaml", "vasprun.xml"],
            ),
        },
    }


def check_aimd(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if not incar.get("NSW") or int_or_none(incar.get("NSW")) in {None, 0}:
        blockers.append("aimd_requires_positive_nsw")
    if "POTIM" not in incar:
        blockers.append("aimd_missing_potim")
    if "TEBEG" not in incar:
        warnings.append("tebeg_not_explicit")
    if mode != "preflight" and not any(
        name in files for name in ["XDATCAR", "vasprun.xml", "OSZICAR"]
    ):
        blockers.append("missing_aimd_trajectory_or_energy_output")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "nsw": incar.get("NSW"),
            "potim": incar.get("POTIM"),
            "tebeg": incar.get("TEBEG"),
            "teend": incar.get("TEEND"),
            "smass": incar.get("SMASS"),
            "outputs": existing_names(files, ["XDATCAR", "OSZICAR", "vasprun.xml"]),
        },
    }


def check_soc_magnetism(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if truthy(incar.get("LSORBIT")) and "SAXIS" not in incar:
        warnings.append("soc_saxis_not_explicit")
    if truthy(incar.get("LNONCOLLINEAR")) and "MAGMOM" not in incar:
        blockers.append("noncollinear_missing_magmom")
    if (
        not truthy(incar.get("LSORBIT"))
        and not truthy(incar.get("LNONCOLLINEAR"))
        and "MAGMOM" not in incar
    ):
        blockers.append("magnetism_settings_not_detected")
    if mode != "preflight" and not any(name in files for name in ["OUTCAR", "vasprun.xml"]):
        blockers.append("missing_magnetic_output")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "lsorbit": incar.get("LSORBIT"),
            "lnoncollinear": incar.get("LNONCOLLINEAR"),
            "saxis": incar.get("SAXIS"),
            "magmom_present": "MAGMOM" in incar,
        },
    }


def vasp_soc_magnetism_check(arguments: JsonDict) -> JsonDict:
    workdir = Path(arguments["workdir"]).resolve()
    result = vasp_family_result(workdir, "soc_magnetism", "acceptance")
    if arguments.get("include_site_moments") is True:
        try:
            result["site_magnetization"] = {"status": "ok", **read_collinear_site_moments(workdir)}
        except (ImportError, OSError, ValueError, KeyError, IndexError) as exc:
            result["site_magnetization"] = {"status": "unavailable", "reason": str(exc)}
    return result


def vasp_charge_post_check(arguments: JsonDict) -> JsonDict:
    workdir = Path(str(arguments["workdir"])).resolve()
    sources = arguments.get("charge_difference")
    preparation = arguments.get("prepare_fragments")
    operations = (
        "fixed_charge_series", "prepare_elf", "prepare_lobster_reference", "inspect_elf",
        "prepare_fragments", "charge_difference",
    )
    if sum(bool(arguments.get(key)) for key in operations) > 1:
        return {"status": "BLOCK", "blockers": ["choose_one_charge_post_operation"]}
    if series := arguments.get("fixed_charge_series"):
        try:
            points = [
                (point["charge_e"], (workdir / point["outcar"]).resolve(),
                 (workdir / point["locpot"]).resolve() if point.get("locpot") else None)
                for point in series["points"]
            ]
            outcars = {outcar for _, outcar, _ in points}
            if len(outcars) != len(points) or any(
                path is not None and (not path.is_relative_to(workdir) or not path.is_file())
                for _, outcar, locpot in points for path in (outcar, locpot)
            ):
                raise ValueError("distinct_charge_series_outcars_required_under_workdir")
            if len({charge for charge, _, _ in points}) != len(points):
                raise ValueError("distinct_charge_series_charges_required")
            return fixed_charge_work_function_series(
                points, vacuum_side=series["vacuum_side"], reference_ev=series["reference_energy_ev"],
                locpot_windows=series.get("locpot_windows"),
            )
        except (ImportError, OSError, ValueError, KeyError) as exc:
            return {"status": "BLOCK", "blockers": ["fixed_charge_series_analysis_failed"], "reason": str(exc)}
    elf = arguments.get("prepare_elf")
    lobster = arguments.get("prepare_lobster_reference")
    if elf or lobster:
        try:
            return prepare_charge_post_inputs(workdir, elf or lobster, lobster=bool(lobster))
        except (OSError, ValueError, KeyError) as exc:
            return {"status": "BLOCK", "blockers": ["charge_post_input_preparation_failed"], "reason": str(exc)}
    if preparation is not None:
        if sources is not None:
            return {"status": "BLOCK", "blockers": ["choose_fragment_preparation_or_analysis"]}
        try:
            return _prepare_charge_difference_fragments(workdir, preparation)
        except (ImportError, OSError, ValueError, IndexError, KeyError) as exc:
            return {"status": "BLOCK", "blockers": ["charge_fragment_preparation_failed"], "reason": str(exc)}
    if sources is None:
        result = vasp_family_result(workdir, "charge_post", "acceptance")
        if arguments.get("inspect_elf"):
            try:
                result["elf"] = inspect_elf_grid(workdir)
            except (ImportError, OSError, ValueError, IndexError) as exc:
                result["elf"] = {"status": "unavailable", "reason": str(exc)}
        return result
    paths = [(workdir / sources[role]).resolve() for role in ("system", "slab", "adsorbate")]
    if any(not path.is_relative_to(workdir) or not path.is_file() for path in paths):
        return {"status": "BLOCK", "blockers": ["charge_grid_files_required_under_workdir"]}
    if len(set(paths)) != len(paths):
        return {"status": "BLOCK", "blockers": ["distinct_charge_grid_files_required"]}
    try:
        if sources.get("verify_reference_inputs"):
            verify_charge_difference_incars(workdir, paths)
        output = None
        if name := sources.get("volume_output"):
            path = workdir / name
            output = path.parent.resolve() / path.name
            if not output.is_relative_to(workdir) or output == workdir or not output.parent.is_dir():
                raise ValueError("volume_output_requires_existing_parent_under_workdir")
            if output.exists() or output.is_symlink():
                raise FileExistsError("charge_difference_volume_output_exists")
        return planar_charge_difference(*paths, volume_output=output)
    except ImportError:
        return {"status": "BLOCK", "blockers": ["pymatgen_charge_parser_unavailable"]}
    except (OSError, ValueError, IndexError, KeyError) as exc:
        return {"status": "BLOCK", "blockers": ["charge_grid_analysis_failed"], "reason": str(exc)}


def inspect_elf_grid(workdir: Path) -> JsonDict:
    import numpy as np
    from pymatgen.io.vasp.outputs import Elfcar

    path = (workdir / "ELFCAR").resolve()
    if not path.is_relative_to(workdir) or not path.is_file():
        raise ValueError("elfcar_required_under_workdir")
    elf = Elfcar.from_file(path)
    channels = {}
    for key, values in elf.data.items():
        if not values.size or not np.isfinite(values).all():
            raise ValueError(f"elf_grid_empty_or_nonfinite:{key}")
        channels[key] = {"minimum": float(values.min()), "maximum": float(values.max())}
    return {
        "status": "observed", "source": str(path), "grid_shape": list(elf.dim),
        "channels": channels, "atom_count": len(elf.structure),
    }


def prepare_charge_post_inputs(workdir: Path, settings: JsonDict, *, lobster: bool) -> JsonDict:
    source = (workdir / settings["structure"]).resolve()
    path = workdir / settings["output_directory"]
    destination = path.parent.resolve() / path.name
    if not source.is_relative_to(workdir) or not destination.is_relative_to(workdir) or destination == workdir:
        raise ValueError("charge_post_source_and_destination_required_under_workdir")
    paths = {name: (workdir / name).resolve() for name in ("INCAR", "KPOINTS", "POTCAR")}
    if any(not path.is_relative_to(workdir) or not path.is_file() for path in paths.values()):
        raise ValueError("charge_post_reference_inputs_required_under_workdir")
    files = {name: path.read_bytes() for name, path in paths.items()}
    files["POSCAR"] = source.read_bytes()
    fingerprint = parse_neb_structure_fingerprint(files["POSCAR"].decode(), source_file="POSCAR")
    if fingerprint is None or not all(files.values()):
        raise ValueError("charge_post_inputs_or_structure_invalid")
    potcar = parse_potcar_metadata_bytes(files["POTCAR"])
    if (
        potcar["symbols"] != list(fingerprint.species)
        or potcar["dataset_end_count"] != len(fingerprint.species)
    ):
        raise ValueError("charge_post_potcar_order_mismatch")
    incar = incar_values(files["INCAR"].decode())
    if int_or_none(incar.get("IMAGES")) or truthy(incar.get("LNONCOLLINEAR")) or truthy(incar.get("LSORBIT")):
        raise ValueError("charge_post_preparation_requires_collinear_single_structure_reference")
    incar.update(IBRION="-1", NSW="0", ISTART="0", ICHARG="2", LCHARG=".TRUE.")
    if lobster:
        lobsterin = (workdir / settings["lobsterin"]).resolve()
        if not lobsterin.is_relative_to(workdir) or not lobsterin.is_file() or not lobsterin.stat().st_size:
            raise ValueError("reviewed_lobsterin_required_under_workdir")
        incar.update(NBANDS=str(settings["nbands"]), ISYM="-1", LWAVE=".TRUE.")
        files["lobsterin"] = lobsterin.read_bytes()
    else:
        incar["LELF"] = ".TRUE."
    files["INCAR"] = render_annotated_incar(incar, task_family="charge_post", source="inherited").encode()
    publish_new_vasp_bundle(destination, {".": files})
    return {
        "status": "inputs_prepared", "task_family": "charge_post", "workdir": str(destination),
        "source_structure": str(source), "submission_performed": False,
        "mode": "lobster_reference" if lobster else "elf",
        "input_sha256": {name: hashlib.sha256(raw).hexdigest() for name, raw in files.items()},
    }


def verify_charge_difference_incars(workdir: Path, density_paths: list[Path]) -> None:
    from pymatgen.io.vasp.inputs import Incar

    settings = []
    for path in density_paths:
        incar_path = path.with_name("INCAR").resolve()
        if not incar_path.is_relative_to(workdir) or not incar_path.is_file():
            raise ValueError("charge_difference_matching_incar_required")
        incar = Incar.from_file(incar_path)
        if "ENCUT" not in incar:
            raise ValueError("charge_difference_explicit_encut_required")
        dipole = (incar.get("LDIPOL", False), incar.get("IDIPOL", 0), incar.get("DIPOL"))
        if (dipole[0] or dipole[1]) and dipole[2] is None:
            raise ValueError("charge_difference_explicit_dipole_center_required")
        settings.append((incar["ENCUT"], *dipole))
    if any(entry != settings[0] for entry in settings[1:]):
        raise ValueError("charge_difference_incar_encut_or_dipole_mismatch")


def _prepare_charge_difference_fragments(workdir: Path, settings: JsonDict) -> JsonDict:
    explicit_geometry = "system_structure" in settings
    if (explicit_geometry and "system" in settings) or (not explicit_geometry and "fft_grid" in settings):
        raise ValueError("choose_chgcar_or_structure_with_explicit_fft_grid")
    source = (workdir / settings["system_structure" if explicit_geometry else "system"]).resolve()
    if not source.is_relative_to(workdir) or not source.is_file():
        raise ValueError("charge_reference_file_required_under_workdir")
    plan = charge_difference_fragment_plan(
        source, settings["adsorbate_indices"],
        fft_grid=tuple(settings["fft_grid"]) if explicit_geometry else None,
    )
    reference_name = settings.get("reference_inputs")
    output_name = settings.get("output_directory")
    if name := settings.get("nbands_reference_outcar"):
        outcar = (workdir / name).resolve()
        reference_incar = (outcar.parent / "INCAR").resolve()
        if (
            not outcar.is_relative_to(workdir) or not outcar.is_file()
            or not reference_incar.is_relative_to(workdir) or not reference_incar.is_file()
        ):
            raise ValueError("nbands_reference_outcar_and_incar_required_under_workdir")
        plan["nbands_review"] = charge_difference_nbands_review(
            outcar, explicit_nbands="NBANDS" in parse_incar(reference_incar),
        )
    if not output_name:
        if reference_name is not None:
            raise ValueError("charge_reference_inputs_require_output_directory")
        return plan
    path = workdir / output_name
    destination = path.parent.resolve() / path.name
    if not destination.is_relative_to(workdir) or destination == workdir:
        raise ValueError("charge_fragment_destination_required_under_workdir")
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("charge_fragment_output_directory_exists")

    if reference_name is not None:
        reference = (workdir / reference_name).resolve()
        if not reference.is_relative_to(workdir) or not reference.is_dir():
            raise ValueError("charge_reference_input_directory_required_under_workdir")
        for filename in ("INCAR", "KPOINTS", "POTCAR"):
            if not (reference / filename).resolve().is_relative_to(workdir):
                raise ValueError(f"charge_reference_input_outside_workdir:{filename}")
        bundles = charge_difference_fragment_inputs(plan, reference)
        plan["reference_input_directory"] = str(reference)
    else:
        bundles = {
            role: {"POSCAR": fragment["poscar"].encode()}
            for role, fragment in plan["fragments"].items()
        }

    publish_new_vasp_bundle(destination, bundles)
    for role, files in bundles.items():
        fragment = plan["fragments"][role]
        fragment["structure_path"] = str(destination / role / "POSCAR")
        fragment["input_files"] = {name: str(destination / role / name) for name in files}
        if reference_name is not None:
            fragment["project_prepare_arguments"] = {
                "engine": "vasp", "task_family": "static", "workdir": str(destination / role),
            }
    plan["status"] = "inputs_prepared" if reference_name is not None else "prepared"
    return plan


def publish_new_vasp_bundle(destination: Path, bundles: dict[str, dict[str, bytes]]) -> None:
    with TemporaryDirectory(prefix=".chem-vasp-bundle-", dir=destination.parent) as temporary:
        staging = Path(temporary) / "inputs"
        staging.mkdir(mode=0o700)
        for role, files in bundles.items():
            output = staging / role
            output.mkdir(exist_ok=True)
            _publish_vasp_compiled_inputs(output, files)
        destination.mkdir(mode=0o700)
        try:
            staging.replace(destination)
        except OSError:
            destination.rmdir()
            raise


def check_charge_post(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if mode != "preflight" and not any(
        name in files for name in ["CHGCAR", "AECCAR0", "AECCAR2", "ELFCAR", "LOCPOT"]
    ):
        blockers.append("missing_charge_density_artifact")
    if "CHGCAR" in files and not {"AECCAR0", "AECCAR2"}.issubset(files):
        warnings.append("bader_all_electron_pair_missing")
    if not truthy(incar.get("LAECHG")) and not truthy(incar.get("LELF")) and "LVTOT" not in incar:
        warnings.append("charge_post_incar_flags_not_explicit")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "artifacts": existing_names(
                files, ["CHGCAR", "AECCAR0", "AECCAR2", "ELFCAR", "LOCPOT"]
            ),
            "laechg": incar.get("LAECHG"),
            "lelf": incar.get("LELF"),
            "lvtot": incar.get("LVTOT"),
        },
    }


def check_defect(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    metadata = existing_names(
        files, ["defect.json", "defect.yaml", "correction.json", "vasprun.xml", "LOCPOT"]
    )
    if not metadata:
        blockers.append("missing_defect_metadata_or_alignment_artifacts")
    if "NELECT" not in incar:
        warnings.append("charge_state_nelect_not_explicit")
    if mode != "preflight" and not any(
        path.name.startswith("charge_") for path in workdir.iterdir() if path.is_dir()
    ):
        warnings.append("charge_state_directory_pattern_not_seen")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {"metadata": metadata, "nelect": incar.get("NELECT")},
    }


def check_hybrid(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if not truthy(incar.get("LHFCALC")) and not any(
        key in incar for key in ["ALGO", "HFSCREEN", "AEXX"]
    ):
        blockers.append("hybrid_or_many_body_settings_not_detected")
    if mode != "preflight" and "WAVECAR" not in files and "CHGCAR" not in files:
        warnings.append("expensive_run_restart_artifacts_not_seen")
    if "KPOINTS" not in files:
        blockers.append("missing_kpoints")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "lhfcalc": incar.get("LHFCALC"),
            "hfscreen": incar.get("HFSCREEN"),
            "aexx": incar.get("AEXX"),
            "algo": incar.get("ALGO"),
            "restart_artifacts": existing_names(files, ["WAVECAR", "CHGCAR"]),
        },
    }


def check_elastic_eos(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], _diagnosis: JsonDict, mode: str
) -> JsonDict:
    series_dirs = [
        path.name
        for path in workdir.iterdir()
        if path.is_dir() and re.search(r"(strain|vol|eos|scale)", path.name, re.I)
    ]
    blockers = []
    warnings = []
    if mode != "preflight" and len(series_dirs) < 2 and "OUTCAR" not in files:
        blockers.append("elastic_eos_requires_series_or_outcar")
    if "ISIF" not in incar:
        warnings.append("isif_not_explicit")
    if mode != "preflight" and not any(
        name in files for name in ["OUTCAR", "vasprun.xml", "eos.json", "elastic.json"]
    ):
        blockers.append("missing_stress_or_fit_output")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "series_dirs": series_dirs,
            "isif": incar.get("ISIF"),
            "outputs": existing_names(files, ["OUTCAR", "vasprun.xml", "eos.json", "elastic.json"]),
        },
    }


def check_restart(
    _workdir: Path, _incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, _mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if "CONTCAR" not in files:
        blockers.append("restart_missing_contcar")
    if "WAVECAR" not in files and "CHGCAR" not in files:
        warnings.append("restart_wave_or_charge_artifacts_not_seen")
    if (diagnosis.get("stderr_summary") or {}).get("markers"):
        blockers.append("previous_run_has_stderr_errors")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "artifacts": existing_names(
                files, ["STOPCAR", "WAVECAR", "CHGCAR", "CONTCAR", "OSZICAR", "OUTCAR"]
            )
        },
    }


def check_static(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if int_or_none(incar.get("NSW")) not in {0, None}:
        blockers.append("static_requires_nsw_zero")
    if mode != "preflight" and "OSZICAR" not in files:
        blockers.append("missing_oszicar")
    if mode != "preflight" and "OUTCAR" not in files and "vasprun.xml" not in files:
        blockers.append("missing_static_output")
    outcar_text = (
        files["OUTCAR"].read_text(encoding="utf-8", errors="replace") if "OUTCAR" in files else ""
    )
    outcar_summary = summarize_outcar_tail(outcar_text) if outcar_text else {}
    energy = parse_toten_energy(outcar_text) if outcar_text else None
    if mode != "preflight" and "OUTCAR" in files and not outcar_summary.get("completed"):
        blockers.append("static_outcar_not_normally_terminated")
    if mode != "preflight" and "OUTCAR" in files and energy is None:
        blockers.append("static_energy_unparseable")
    if diagnosis.get("failure_class") not in {
        "converged",
        "not_enough_output",
        "converged_missing_contcar",
        "completed_without_required_accuracy",
    }:
        warnings.append("static_diagnosis_not_clean")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "outputs": existing_names(
                files, ["OUTCAR", "OSZICAR", "vasprun.xml", "CHGCAR", "WAVECAR"]
            ),
            "normal_termination": bool(outcar_summary.get("completed")),
            "energy_ev": energy,
        },
    }


def check_relax(
    _workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    blockers = []
    warnings = []
    if int_or_none(incar.get("NSW")) in {None, 0}:
        blockers.append("relax_requires_ionic_steps")
    if mode != "preflight" and "CONTCAR" not in files:
        blockers.append("missing_contcar")
    if mode != "preflight" and "OSZICAR" not in files:
        blockers.append("missing_oszicar")
    if diagnosis.get("failure_class") not in {"converged", "not_enough_output"}:
        warnings.append("relax_diagnosis_not_clean")
    return {
        "blockers": blockers,
        "warnings": warnings,
        "details": {
            "outputs": existing_names(files, ["CONTCAR", "OUTCAR", "OSZICAR", "vasprun.xml"])
        },
    }


def check_slab(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    result = check_relax(workdir, incar, files, diagnosis, mode)
    if "POSCAR" in files:
        summary = parse_poscar_summary(files["POSCAR"])
        if summary and summary.get("coordinate_mode") and len(summary.get("counts", [])) > 0:
            result["details"]["poscar_atom_count"] = summary["atom_count"]
    if "LDIPOL" not in incar:
        result["warnings"].append("slab_ldipol_not_explicit")
    return result


def check_adsorption(
    workdir: Path, incar: dict[str, str], files: dict[str, Path], diagnosis: JsonDict, mode: str
) -> JsonDict:
    result = check_slab(workdir, incar, files, diagnosis, mode)
    runbook = (
        parse_runbook_summary(workdir / "runbook.md") if (workdir / "runbook.md").exists() else {}
    )
    if runbook and not runbook.get("mentions_adsorption"):
        result["warnings"].append("runbook_does_not_mention_adsorption")
    return result


TASK_FAMILY_CHECKS = {
    "static": check_static,
    "relax": check_relax,
    "slab": check_slab,
    "adsorption": check_adsorption,
    "neb": check_neb,
    "dos_band": check_dos_band,
    "phonon": check_phonon,
    "aimd": check_aimd,
    "soc_magnetism": check_soc_magnetism,
    "charge_post": check_charge_post,
    "defect": check_defect,
    "hybrid": check_hybrid,
    "elastic_eos": check_elastic_eos,
    "restart": check_restart,
}


def existing_names(files: dict[str, Path], names: list[str]) -> list[str]:
    return [name for name in names if name in files]


def truthy(value: str | None) -> bool:
    if value is None:
        return False
    return value.strip().strip(".").upper() in {"T", "TRUE", "1", "YES"}


def int_or_none(value: str | None) -> int | None:
    if value is None:
        return None
    try:
        return int(float(value.split()[0]))
    except (ValueError, IndexError):
        return None


def parse_neb_result(workdir: Path) -> JsonDict:
    image_dirs = sorted(
        (
            path
            for path in workdir.iterdir()
            if path.is_dir() and re.fullmatch(r"\d{2,}", path.name)
        ),
        key=lambda path: int(path.name),
    )
    neb_dat = workdir / "neb.dat"
    if not neb_dat.exists():
        neb_dat = workdir / "NEB.dat"
    neb_points = parse_neb_dat(neb_dat) if neb_dat.exists() else []
    images = []
    broken_images = []
    image_break_reasons: dict[str, list[str]] = {}
    for image_dir in image_dirs:
        poscar_path = image_dir / "POSCAR"
        atom_count = parse_poscar_atom_count(poscar_path) if poscar_path.exists() else None
        oszicar = (
            vasp_parse_oszicar({"path": str(image_dir / "OSZICAR")})
            if (image_dir / "OSZICAR").exists()
            else None
        )
        outcar_text = (
            read_bounded(image_dir / "OUTCAR", 2_000_000) if (image_dir / "OUTCAR").exists() else ""
        )
        force_metrics = parse_force_metrics(outcar_text) if outcar_text else {}
        max_force = force_metrics.get("max_force_ev_per_ang")
        outcar_summary = (
            vasp_parse_outcar_summary({"path": str(image_dir / "OUTCAR"), "max_bytes": 2_000_000})
            if (image_dir / "OUTCAR").exists()
            else None
        )
        reasons = []
        if not poscar_path.exists():
            reasons.append("missing_poscar")
        if not oszicar:
            reasons.append("missing_oszicar")
        if not (image_dir / "OUTCAR").exists():
            reasons.append("missing_outcar")
        if not oszicar or oszicar.get("last_free_energy") is None:
            reasons.append("missing_energy")
        if max_force is None or not force_metrics.get("latest_force_block_complete"):
            reasons.append("missing_max_force")
        if atom_count is None:
            reasons.append("poscar_atom_count_unavailable")
        elif (
            force_metrics.get("latest_force_block_complete")
            and force_metrics.get("force_row_count") != atom_count
        ):
            reasons.append("force_table_atom_count_mismatch")
        if reasons:
            broken_images.append(image_dir.name)
            image_break_reasons[image_dir.name] = reasons
        images.append(
            {
                "image": image_dir.name,
                "has_poscar": (image_dir / "POSCAR").exists(),
                "has_oszicar": (image_dir / "OSZICAR").exists(),
                "has_outcar": (image_dir / "OUTCAR").exists(),
                "last_energy": oszicar["last_free_energy"] if oszicar else None,
                "max_force": max_force,
                "outcar_summary": outcar_summary,
            }
        )
    energies = [point["energy"] for point in neb_points if point.get("energy") is not None]
    parser_blockers = []
    if len(image_dirs) < 3:
        parser_blockers.append("neb_image_set_incomplete")
    image_ids = [int(path.name) for path in image_dirs]
    if image_ids != list(range(len(image_dirs))):
        parser_blockers.append("neb_image_sequence_incomplete")
    try:
        incar_images = parse_incar(workdir / "INCAR").get("IMAGES", "")
    except OSError:
        incar_images = ""
    if not re.fullmatch(r"\d{1,6}", incar_images) or int(incar_images) < 1:
        expected_image_count = None
    else:
        expected_image_count = int(incar_images) + 2
    if expected_image_count != len(image_dirs):
        parser_blockers.append("neb_image_count_mismatch")
    if len(energies) != len(image_dirs) or len(energies) < 3:
        parser_blockers.append("neb_energy_profile_incomplete")
        barrier = None
    elif neb_points[0]["reaction_coordinate"] != 0.0 or any(
        current["reaction_coordinate"] <= previous["reaction_coordinate"]
        for previous, current in pairwise(neb_points)
    ):
        parser_blockers.append("neb_reaction_coordinate_invalid")
        barrier = None
    elif expected_image_count != len(image_dirs) or image_ids != list(range(len(image_dirs))):
        barrier = None
    else:
        barrier = max(energies) - energies[0]
    if broken_images:
        parser_blockers.append("neb_image_outputs_incomplete")
    return {
        "status": "ok" if not parser_blockers else "partial",
        "workdir": str(workdir),
        "image_count": len(image_dirs),
        "images": images,
        "neb_dat": {"path": str(neb_dat), "exists": neb_dat.exists(), "points": neb_points},
        "barrier": barrier,
        "broken_images": broken_images,
        "image_break_reasons": image_break_reasons,
        "parser_blockers": parser_blockers,
    }


def parse_poscar_atom_count(path: Path) -> int | None:
    try:
        with path.open("rb") as stream:
            raw = stream.read(2_000_001)
    except OSError:
        return None
    if not raw or len(raw) > 2_000_000:
        return None
    lines = raw.decode("utf-8", errors="replace").splitlines()
    if len(lines) < 7 or any(not line for line in lines[:7]):
        return None
    scale_fields = lines[1].split()
    if len(scale_fields) not in {1, 3}:
        return None
    try:
        scale = [float(value) for value in scale_fields]
        lattice = [[float(value) for value in line.split()[:3]] for line in lines[2:5]]
    except ValueError:
        return None
    if any(not math.isfinite(value) or value == 0 for value in scale) or any(
        len(row) != 3 or not all(math.isfinite(value) for value in row) for row in lattice
    ):
        return None
    counts = parse_poscar_counts(lines[5])
    count_index = 5
    if counts is None:
        counts = parse_poscar_counts(lines[6])
        count_index = 6
    if counts is None:
        return None

    coordinate_index = count_index + 1
    if coordinate_index >= len(lines):
        return None
    if lines[coordinate_index].strip().lower().startswith("s"):
        coordinate_index += 1
    if coordinate_index >= len(lines):
        return None
    mode_fields = lines[coordinate_index].strip().lower().split()
    if not mode_fields or mode_fields[0] not in {"d", "direct", "c", "cartesian", "k"}:
        return None
    coordinate_index += 1
    atom_count = sum(counts)
    if atom_count > len(lines) or len(lines) < coordinate_index + atom_count:
        return None
    for line in lines[coordinate_index : coordinate_index + atom_count]:
        fields = line.split()
        if len(fields) < 3:
            return None
        try:
            coordinates = [float(value) for value in fields[:3]]
        except ValueError:
            return None
        if not all(math.isfinite(value) for value in coordinates):
            return None
    return atom_count


def parse_poscar_counts(line: str) -> list[int] | None:
    fields = line.split()
    if not fields or any(not re.fullmatch(r"\d+", field) for field in fields):
        return None
    counts = [int(field) for field in fields]
    return counts if sum(counts) > 0 else None


def parse_neb_dat(path: Path) -> list[JsonDict]:
    points = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        values = parse_floats(line)
        if len(values) >= 2 and math.isfinite(values[0]) and math.isfinite(values[1]):
            points.append(
                {"reaction_coordinate": values[0], "energy": values[1], "raw": line.strip()}
            )
    return points


def parse_max_force(text: str) -> float | None:
    return parse_force_metrics(text)["max_force_ev_per_ang"]


def parse_dos_band_result(workdir: Path, *, occupancy_cutoff: float | None = None) -> JsonDict:
    doscar = parse_doscar(workdir / "DOSCAR") if (workdir / "DOSCAR").exists() else None
    eigenval = None
    if (workdir / "EIGENVAL").is_file():
        eigenval = parse_eigenval(workdir / "EIGENVAL", occupancy_cutoff=occupancy_cutoff)
    procar_path = workdir / "PROCAR"
    procar = parse_procar_summary(procar_path) if procar_path.exists() else None
    band_center_path = workdir / "BAND_CENTER"
    band_center = None
    if band_center_path.is_file():
        try:
            band_center = parse_vaspkit_band_centers(band_center_path)
        except OSError as exc:
            band_center = {"status": "unavailable", "source": str(band_center_path), "reason": str(exc)}
    return {
        "status": "ok",
        "workdir": str(workdir),
        "fermi_energy": doscar.get("fermi_energy") if doscar else None,
        "dos_nonempty": bool(doscar and doscar["point_count"] > 0),
        "band_gap": eigenval.get("band_gap") if eigenval else None,
        "fundamental_band_gap": eigenval.get("fundamental_band_gap") if eigenval else None,
        "spin_band_gaps": eigenval.get("spin_band_gaps") if eigenval else None,
        **({"occupancy_analysis": {
            key: eigenval[key] for key in
            ("occupancy_cutoff", "occupancy_comparison", "band_table_complete", "observed_band_rows",
             "band_edge_kpoints")
        }} if eigenval and occupancy_cutoff is not None else {}),
        **({"band_centers": band_center} if band_center is not None else {}),
        "spin_channels": eigenval.get("spin_channels") if eigenval else None,
        "vbm": eigenval.get("vbm") if eigenval else None,
        "cbm": eigenval.get("cbm") if eigenval else None,
        "kpoint_count": eigenval.get("kpoint_count") if eigenval else None,
        "band_count": eigenval.get("band_count") if eigenval else None,
        "procar_present": procar_path.exists() and procar_path.stat().st_size > 0,
        "procar_summary": procar,
        "sources": {
            "DOSCAR": str(workdir / "DOSCAR") if (workdir / "DOSCAR").exists() else None,
            "EIGENVAL": str(workdir / "EIGENVAL") if (workdir / "EIGENVAL").exists() else None,
            "PROCAR": str(procar_path) if procar_path.exists() else None,
        },
    }


def vasp_parse_dos_band(arguments: JsonDict) -> JsonDict:
    workdir = Path(arguments["workdir"]).resolve()
    try:
        result = parse_dos_band_result(workdir, occupancy_cutoff=arguments.get("occupancy_cutoff"))
    except ValueError as exc:
        return {"status": "unavailable", "reason": str(exc)}
    if selection := arguments.get("projected_dos"):
        try:
            paths = [(workdir / selection["file"]).resolve()]
            if name := selection.get("spin_down_file"):
                paths.append((workdir / name).resolve())
            if len(set(paths)) != len(paths) or any(
                not path.is_relative_to(workdir) or not path.is_file() for path in paths
            ):
                raise ValueError("distinct_pdos_files_required_under_workdir")
            channels = [vaspkit_projected_dos_sum(path, selection["orbitals"]) for path in paths]
            if len(channels) == 2 and channels[0]["energy_ev"] != channels[1]["energy_ev"]:
                raise ValueError("vaspkit_pdos_spin_grid_mismatch")
            projection = {
                "status": "ok",
                "energy_reference": "as_stored",
                "spin_convention": "as_stored",
                "channels": dict(zip(("up", "down"), channels, strict=True))
                if len(channels) == 2 else {"input": channels[0]},
            }
            if name := selection.get("output_dat"):
                path = workdir / name
                output = path.parent.resolve() / path.name
                if not output.is_relative_to(workdir) or output == workdir or not output.parent.is_dir():
                    raise ValueError("pdos_output_requires_existing_parent_under_workdir")
                labels = tuple(projection["channels"])
                rows = zip(
                    channels[0]["energy_ev"], *(channel["density"] for channel in channels),
                    strict=True,
                )
                table = "# Energy(eV) " + " ".join(labels) + "\n"
                table += "".join(" ".join(f"{value:.12g}" for value in row) + "\n" for row in rows)
                data = table.encode()
                publication = _publish_vasp_compiled_inputs(output.parent, {output.name: data})
                projection["artifact"] = {
                    "path": str(output), "sha256": hashlib.sha256(data).hexdigest(),
                    "publication": publication,
                }
            if name := selection.get("output_png"):
                try:
                    path = workdir / name
                    output = path.parent.resolve() / path.name
                    if (
                        not output.is_relative_to(workdir) or output.suffix.lower() != ".png"
                        or not output.parent.is_dir() or output in paths
                    ):
                        raise ValueError("pdos_png_requires_new_png_under_workdir")
                    data = render_vaspkit_pdos_png(projection["channels"])
                    publication = _publish_vasp_compiled_inputs(output.parent, {output.name: data})
                    projection["plot_artifact"] = {
                        "path": str(output), "sha256": hashlib.sha256(data).hexdigest(),
                        "publication": publication, "spin_down_display": "negative_absolute",
                    }
                except (ImportError, OSError, ValueError) as exc:
                    projection["plot_artifact"] = {"status": "unavailable", "reason": str(exc)}
            result["projected_dos"] = projection
        except (ImportError, OSError, ValueError, KeyError) as exc:
            result["projected_dos"] = {"status": "unavailable", "reason": str(exc)}
    return result


def parse_vaspkit_band_centers(path: Path) -> JsonDict:
    with path.open(encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if re.match(r"^\s*#\s*Average\b", line):
                fields = next(handle, "").split()
                try:
                    values = list(map(float, fields[:3]))
                except ValueError:
                    break
                if len(values) == 3 and all(map(math.isfinite, values)):
                    return {
                        "status": "ok",
                        "source": str(path),
                        "averages_ev": dict(zip(("s", "p", "d"), values, strict=True)),
                    }
                break
    return {"status": "unavailable", "source": str(path), "reason": "band_center_average_missing_or_invalid"}


def parse_doscar(path: Path) -> JsonDict:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header_values = parse_floats(lines[5]) if len(lines) > 5 else []
    point_count = int(header_values[2]) if len(header_values) >= 3 else max(0, len(lines) - 6)
    fermi_energy = header_values[3] if len(header_values) >= 4 else None
    numeric_points = [parse_floats(line) for line in lines[6:] if len(parse_floats(line)) >= 2]
    return {
        "path": str(path),
        "point_count": min(point_count, len(numeric_points))
        if point_count
        else len(numeric_points),
        "fermi_energy": fermi_energy,
    }


def parse_eigenval(path: Path, *, occupancy_cutoff: float | None = None) -> JsonDict:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    counts = parse_floats(lines[5]) if len(lines) > 5 else []
    electron_count = int(counts[0]) if len(counts) >= 3 else None
    kpoint_count = int(counts[1]) if len(counts) >= 3 else None
    band_count = int(counts[2]) if len(counts) >= 3 else None
    band_rows: list[list[float]] = []
    row_kpoints: list[list[float] | None] = []
    valid_kpoint_headers = 0
    if kpoint_count and band_count:
        cursor = 6
        for _ in range(kpoint_count):
            kpoint = None
            while cursor < len(lines) and not parse_floats(lines[cursor]):
                cursor += 1
            if cursor < len(lines):
                coordinates = parse_floats(lines[cursor])
                if len(coordinates) == 4 and all(map(math.isfinite, coordinates)):
                    valid_kpoint_headers += 1
                    kpoint = coordinates[:3]
            cursor += 1
            for _ in range(band_count):
                if cursor >= len(lines):
                    break
                values = parse_floats(lines[cursor])
                cursor += 1
                if len(values) >= 3:
                    band_rows.append(values)
                    row_kpoints.append(kpoint)
    else:
        band_rows = [values for line in lines[6:] if len(values := parse_floats(line)) >= 3]
    spin_channels = 2 if any(len(values) >= 5 for values in band_rows) else 1
    if occupancy_cutoff is not None and (
        not math.isfinite(occupancy_cutoff) or not 0 <= occupancy_cutoff <= 2 / spin_channels
    ):
        raise ValueError("occupancy_cutoff_exceeds_spin_channel_capacity")
    band_table_complete = bool(
        kpoint_count and band_count and valid_kpoint_headers == kpoint_count
        and len(band_rows) == kpoint_count * band_count
        and all(len(values) == (5 if spin_channels == 2 else 3)
                and values[0] == index % band_count + 1
                and all(map(math.isfinite, values))
                for index, values in enumerate(band_rows))
    )
    channels = ["up", "down"] if spin_channels == 2 else ["total"]
    occupied_by_spin: dict[str, list[float]] = {channel: [] for channel in channels}
    unoccupied_by_spin: dict[str, list[float]] = {channel: [] for channel in channels}
    occupied_kpoints: dict[str, list[list[float]]] = {channel: [] for channel in channels}
    empty_kpoints: dict[str, list[list[float]]] = {channel: [] for channel in channels}
    occupied_edges = dict.fromkeys(channels, -math.inf)
    empty_edges = dict.fromkeys(channels, math.inf)
    for index, values in enumerate(band_rows):
        if spin_channels == 2 and len(values) >= 5:
            row = {"up": (values[1], values[3]), "down": (values[2], values[4])}
        elif spin_channels == 1:
            row = {"total": (values[1], values[2])}
        else:
            continue
        for channel, (energy, occupancy) in row.items():
            occupied = (
                occupancy >= occupancy_cutoff if occupancy_cutoff
                else occupancy > (0.5 if occupancy_cutoff is None else 0.0)
            )
            if occupied:
                occupied_by_spin[channel].append(energy)
            else:
                unoccupied_by_spin[channel].append(energy)
            if occupancy_cutoff is not None and band_table_complete:
                kpoint = row_kpoints[index]
                assert kpoint is not None
                edges, locations = (
                    (occupied_edges, occupied_kpoints) if occupied else (empty_edges, empty_kpoints)
                )
                if (energy > edges[channel] if occupied else energy < edges[channel]):
                    edges[channel] = energy
                    locations[channel] = [kpoint]
                elif energy == edges[channel] and kpoint not in locations[channel]:
                    locations[channel].append(kpoint)
    spin_edges = {
        channel: {
            "vbm": max(occupied) if occupied else None,
            "cbm": min(unoccupied) if unoccupied else None,
        }
        for channel in channels
        for occupied, unoccupied in [(occupied_by_spin[channel], unoccupied_by_spin[channel])]
    }
    spin_band_gaps = {
        channel: edges["cbm"] - edges["vbm"]
        for channel, edges in spin_edges.items()
        if edges["vbm"] is not None and edges["cbm"] is not None
    }
    occupied_all = [energy for values in occupied_by_spin.values() for energy in values]
    unoccupied_all = [energy for values in unoccupied_by_spin.values() for energy in values]
    vbm = max(occupied_all) if occupied_all else None
    cbm = min(unoccupied_all) if unoccupied_all else None
    fundamental_band_gap = cbm - vbm if vbm is not None and cbm is not None else None
    band_gap = min(spin_band_gaps.values()) if spin_band_gaps else fundamental_band_gap
    if occupancy_cutoff is not None and not band_table_complete:
        band_gap = fundamental_band_gap = vbm = cbm = None
        spin_edges = {}
        spin_band_gaps = {}
    return {
        "path": str(path),
        "electron_count": electron_count,
        "kpoint_count": kpoint_count,
        "band_count": band_count,
        "vbm": vbm,
        "cbm": cbm,
        "band_gap": band_gap,
        "fundamental_band_gap": fundamental_band_gap,
        "spin_channels": spin_channels,
        "spin_edges": spin_edges,
        "spin_band_gaps": spin_band_gaps,
        "occupancy_cutoff": 0.5 if occupancy_cutoff is None else occupancy_cutoff,
        "occupancy_comparison": ">=" if occupancy_cutoff else ">",
        "band_table_complete": band_table_complete,
        "observed_band_rows": len(band_rows),
        "band_edge_kpoints": {
            channel: {
                "vbm_fractional": occupied_kpoints[channel],
                "cbm_fractional": empty_kpoints[channel],
            }
            for channel in channels
        } if occupancy_cutoff is not None and band_table_complete else None,
    }


def parse_procar_summary(path: Path) -> JsonDict:
    text = read_bounded(path, 2_000_000)
    header = re.search(
        r"#\s*of\s*k-points:\s*(\d+).*?#\s*of\s*bands:\s*(\d+).*?#\s*of\s*ions:\s*(\d+)",
        text,
        flags=re.I | re.S,
    )
    projection_rows = [
        line
        for line in text.splitlines()
        if line.strip().lower().startswith("tot") and len(parse_floats(line)) >= 2
    ]
    return {
        "path": str(path),
        "size": path.stat().st_size,
        "kpoint_count": int(header.group(1)) if header else None,
        "band_count": int(header.group(2)) if header else None,
        "ion_count": int(header.group(3)) if header else None,
        "has_projection_weights": bool(projection_rows),
        "projection_row_count": len(projection_rows),
    }


def vasp_parse_aimd(arguments: JsonDict) -> JsonDict:
    workdir = Path(arguments["workdir"]).resolve()
    result = parse_aimd_result(workdir)
    if settings := arguments.get("slow_growth"):
        try:
            report = (workdir / settings.get("report", "REPORT")).resolve()
            if not report.is_relative_to(workdir) or not report.is_file():
                raise ValueError("slow_growth_report_required_under_workdir")
            result["slow_growth"] = parse_slow_growth_report(
                report, coordinate_count=settings["coordinate_count"],
                coordinate_index=settings["coordinate_index"],
            )
        except (OSError, ValueError, KeyError) as exc:
            result["slow_growth"] = {"status": "unavailable", "reason": str(exc)}
    return result


def parse_aimd_result(workdir: Path) -> JsonDict:
    xdatcar_path = workdir / "XDATCAR"
    oszicar_path = workdir / "OSZICAR"
    xdat_steps = parse_xdatcar_steps(xdatcar_path) if xdatcar_path.exists() else 0
    md_steps = parse_oszicar_md(oszicar_path) if oszicar_path.exists() else []
    temperatures = [step["temperature"] for step in md_steps if step.get("temperature") is not None]
    energies = [step["energy"] for step in md_steps if step.get("energy") is not None]
    trajectory_broken = bool(md_steps and xdat_steps and abs(len(md_steps) - xdat_steps) > 1)
    return {
        "status": "ok",
        "workdir": str(workdir),
        "xdatcar_steps": xdat_steps,
        "oszicar_steps": len(md_steps),
        "temperature_first": temperatures[0] if temperatures else None,
        "temperature_last": temperatures[-1] if temperatures else None,
        "temperature_drift": temperatures[-1] - temperatures[0] if len(temperatures) >= 2 else None,
        "temperature_trend": analyze_md_temperature(
            temperatures, tebeg=float_or_none(parse_incar(workdir / "INCAR").get("TEBEG")),
        ),
        "energy_first": energies[0] if energies else None,
        "energy_last": energies[-1] if energies else None,
        "energy_drift": energies[-1] - energies[0] if len(energies) >= 2 else None,
        "trajectory_broken": trajectory_broken,
    }


def parse_xdatcar_steps(path: Path) -> int:
    text = path.read_text(encoding="utf-8", errors="replace")
    return len(re.findall(r"Direct configuration=", text, flags=re.I))


def parse_oszicar_md(path: Path) -> list[JsonDict]:
    steps = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        if "T=" not in line and "E0=" not in line and "F=" not in line:
            continue
        step_match = re.match(r"\s*(\d+)", line)
        temp_match = re.search(r"\bT=\s*([+-]?\d+(?:\.\d+)?)", line)
        energy_match = re.search(
            r"\b(?:E0|F|E)=\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)", line
        )
        if step_match or temp_match or energy_match:
            steps.append(
                {
                    "step": int(step_match.group(1)) if step_match else len(steps) + 1,
                    "temperature": float(temp_match.group(1)) if temp_match else None,
                    "energy": float(energy_match.group(1)) if energy_match else None,
                }
            )
    return steps


def vasp_parse_phonon(arguments: JsonDict) -> JsonDict:
    workdir = Path(arguments["workdir"]).resolve()
    result = parse_phonon_result(workdir)
    if sources := arguments.get("frequency_outcars"):
        observations = []
        for name in sources:
            try:
                path = (workdir / name).resolve()
                if not path.is_relative_to(workdir) or not path.is_file() or not path.stat().st_size:
                    raise ValueError("frequency_outcar_required_under_workdir")
                observations.append({"requested_source": name, **observe_frequency_outcar(path)})
            except (OSError, ValueError) as exc:
                observations.append({"requested_source": name, "status": "unavailable", "reason": str(exc)})
        result["outcar_frequency_summaries"] = observations
    try:
        if name := arguments.get("frequency_outcar"):
            outcar = (workdir / name).resolve()
            if not outcar.is_relative_to(workdir):
                raise ValueError("frequency_outcar_required_under_workdir")
        else:
            outcar = find_frequency_outcar(
                workdir, ("vib/OUTCAR", "vib/OUTCAR-", "OUTCAR", "OUTCAR-"),
            )
        if outcar is not None:
            result["outcar_frequency_summary"] = observe_frequency_outcar(outcar)
        if "temperature_k" not in arguments:
            return result
        if outcar is None:
            raise ValueError("frequency_outcar_missing")
        result["harmonic_thermochemistry"] = outcar_harmonic_thermochemistry(
            outcar,
            temperature=arguments["temperature_k"],
            expected_mode_count=arguments["expected_mode_count"],
            transition_state=arguments.get("transition_state", False),
        )
    except (ImportError, KeyError, OSError, ValueError) as exc:
        key = "harmonic_thermochemistry" if "temperature_k" in arguments else "outcar_frequency_summary"
        result[key] = {"status": "unavailable", "reason": str(exc)}
    return result


def parse_phonon_result(workdir: Path) -> JsonDict:
    force_constants = workdir / "FORCE_CONSTANTS"
    phonopy_yaml = workdir / "phonopy.yaml"
    if not phonopy_yaml.exists():
        phonopy_yaml = workdir / "band.yaml"
    frequencies = parse_phonopy_frequencies(phonopy_yaml) if phonopy_yaml.exists() else []
    imaginary = [value for value in frequencies if value < -1e-6]
    return {
        "status": "ok",
        "workdir": str(workdir),
        "force_constants_present": force_constants.exists() and force_constants.stat().st_size > 0,
        "phonopy_yaml": str(phonopy_yaml) if phonopy_yaml.exists() else None,
        "frequency_count": len(frequencies),
        "imaginary_mode_count": len(imaginary),
        "min_frequency": min(frequencies) if frequencies else None,
        "imaginary_modes": imaginary[:20],
    }


def parse_phonopy_frequencies(path: Path) -> list[float]:
    frequencies = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        match = re.search(r"frequency:\s*([+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?)", line)
        if match:
            frequencies.append(float(match.group(1)))
    return frequencies


def parse_elastic_eos_result(workdir: Path) -> JsonDict:
    candidate_dirs = [workdir, *[path for path in workdir.iterdir() if path.is_dir()]]
    rows = []
    for directory in sorted(candidate_dirs, key=lambda path: str(path)):
        outcar = directory / "OUTCAR"
        if not outcar.exists():
            continue
        text = read_campaign_outcar_tail(outcar, 2_000_000)
        rows.append(
            {
                "label": directory.name,
                "path": str(outcar),
                "volume": last_finite_record_float(text, r"volume[ \t]+of[ \t]+cell[ \t]*:"),
                "energy": parse_toten_energy(text),
                "stress_kb": parse_stress_kb(text),
            }
        )
    return {
        "status": "ok",
        "workdir": str(workdir),
        "row_count": len(rows),
        "fit_input": [
            {"label": row["label"], "volume": row["volume"], "energy": row["energy"]}
            for row in rows
            if row["volume"] is not None and row["energy"] is not None
        ],
        "rows": rows,
    }


def parse_last_match_float(text: str, pattern: str) -> float | None:
    matches = re.findall(pattern, text, flags=re.I)
    return float(matches[-1]) if matches else None


def parse_stress_kb(text: str) -> list[float] | None:
    for line in reversed(text.splitlines()):
        if "in kB" in line:
            values = parse_floats(line)
            if len(values) >= 6:
                return values[-6:]
    return None


def parse_floats(text: str) -> list[float]:
    return [
        float(match) for match in re.findall(r"[+-]?(?:\d+\.\d+|\.\d+|\d+)(?:[Ee][+-]?\d+)?", text)
    ]


def vasp_validate_incar_profile(arguments: JsonDict) -> JsonDict:
    location, workdir, target = _resolve_vasp_neb_parser_input(arguments)
    profile = normalize_profile(str(arguments["profile"]))
    require_runbook_profile = bool(arguments.get("require_runbook_profile", True))
    if location == "remote":
        assert isinstance(workdir, str) and target is not None
        snapshot = _remote_vasp_neb_snapshot(
            arguments,
            remote_workdir=workdir,
            target=target,
        )
        trusted_root = _trusted_remote_vasp_workdir(snapshot, remote_workdir=workdir)
        incar_log = _snapshot_root_parser_log(snapshot, workdir, trusted_root, "INCAR")
        runbook_log = _snapshot_root_parser_log(snapshot, workdir, trusted_root, "runbook.md")
        incar_text = _observed_monitor_log_text(incar_log)
        if arguments.get("runbook") is not None:
            runbook_text = str(arguments.get("runbook") or "")
        else:
            runbook_text = _observed_monitor_log_text(runbook_log)
        result = validate_incar_profile_text(
            incar_text=incar_text,
            runbook_text=runbook_text,
            profile=profile,
            require_runbook_profile=require_runbook_profile,
        )
        blockers = list(result["blockers"])
        if incar_log is None or not incar_text:
            blockers.append("incar_snapshot_missing")
        elif incar_log.truncated:
            blockers.append("incar_snapshot_truncated")
        if arguments.get("runbook") is None and runbook_log is not None and runbook_log.truncated:
            blockers.append("runbook_snapshot_truncated")
        return {
            **result,
            "status": "ok" if not blockers else "invalid",
            "workdir": workdir,
            "remote_workdir": workdir,
            "target": target,
            "blockers": list(dict.fromkeys(blockers)),
            "transport_receipt": snapshot.transport_receipt.model_dump(mode="json"),
        }
    assert isinstance(workdir, Path)
    incar_path = workdir / "INCAR"
    incar_text = (
        incar_path.read_text(encoding="utf-8", errors="replace") if incar_path.exists() else ""
    )
    runbook_text = read_runbook_argument(arguments.get("runbook"), workdir)
    return {
        **validate_incar_profile_text(
            incar_text=incar_text,
            runbook_text=runbook_text,
            profile=profile,
            require_runbook_profile=require_runbook_profile,
        ),
        "workdir": str(workdir),
    }


def _snapshot_root_parser_log(
    snapshot: MonitorSnapshotReceipt,
    remote_workdir: str,
    trusted_root: PurePosixPath,
    logical_name: str,
) -> MonitorLogObservation | None:
    requested_path = str(PurePosixPath(remote_workdir) / logical_name)
    matches = [
        log
        for log in snapshot.logs
        if log.logical_name == logical_name
        and log.source_ref.startswith("parser_file:")
        and log.path_observation.requested_path == requested_path
    ]
    if len(matches) > 1:
        raise ValueError(f"duplicate remote parser-file observation: {logical_name}")
    if not matches:
        return None
    match = matches[0]
    resolved_path = match.path_observation.resolved_path
    if resolved_path is not None and PurePosixPath(resolved_path) != trusted_root / logical_name:
        raise ValueError("remote root parser-file resolved path violates the trusted workdir")
    return match


def _observed_monitor_log_text(log: MonitorLogObservation | None) -> str:
    if log is None:
        return ""
    path_observation = log.path_observation
    if (
        path_observation.status != TransportPathStatus.OBSERVED
        or path_observation.exists is not True
    ):
        return ""
    return str(log.tail)


def validate_incar_profile_text(
    *,
    incar_text: str,
    runbook_text: str,
    profile: str,
    require_runbook_profile: bool,
) -> JsonDict:
    if profile not in INCAR_PROFILES:
        raise ValueError(f"unsupported INCAR profile: {profile}")
    incar = parse_incar_text(incar_text)
    rules = INCAR_PROFILES[profile]
    blockers = []
    warnings = []
    for key in rules.get("required", []):
        if key not in incar:
            blockers.append(f"missing_required_{key.lower()}")
    for key in rules.get("recommended", []):
        if key not in incar:
            warnings.append(f"missing_recommended_{key.lower()}")
    for key, allowed in rules.get("allowed_values", {}).items():
        if key in incar and normalize_incar_value(incar[key]) not in allowed:
            blockers.append(f"{key.lower()}_value_not_allowed")
    for key, forbidden in rules.get("forbidden_values", {}).items():
        if key in incar and normalize_incar_value(incar[key]) in forbidden:
            blockers.append(f"{key.lower()}_value_forbidden")
    for key in rules.get("positive_integer", []):
        value = int_or_none(incar.get(key))
        if value is None or value <= 0:
            blockers.append(f"{key.lower()}_must_be_positive")
    for key in rules.get("nonnegative_float", []):
        value = float_or_none(incar.get(key)) if key in incar else None
        if key in incar and (value is None or value < 0):
            blockers.append(f"{key.lower()}_must_be_nonnegative")
    for key, minimum in rules.get("minimum_float", {}).items():
        value = float_or_none(incar.get(key)) if key in incar else None
        if key in incar and (value is None or value < float(minimum)):
            blockers.append(f"{key.lower()}_below_minimum")
    apply_profile_combination_rules(profile, incar, blockers, warnings)
    declared_profiles = extract_runbook_profiles(runbook_text)
    method_declared = profile in declared_profiles
    if not declared_profiles and require_runbook_profile:
        blockers.append("runbook_missing_method_profile")
    elif declared_profiles and not method_declared:
        blockers.append("runbook_method_profile_conflict")
    return {
        "status": "ok" if not blockers else "invalid",
        "profile": profile,
        "blockers": blockers,
        "warnings": warnings,
        "settings_seen": {
            key: incar.get(key)
            for key in sorted(set(rules.get("required", []) + rules.get("recommended", [])))
        },
        "method_profile_declared": method_declared,
        "declared_profiles": declared_profiles,
    }


def normalize_profile(profile: str) -> str:
    return {
        "dos_band": "dos",
        "band_structure": "band",
        "md": "aimd",
        "hse06": "hse",
        "soc_magnetism": "soc",
        "frequency": "phonon",
        "freq": "phonon",
    }.get(profile.strip().lower().replace("-", "_"), profile.strip().lower().replace("-", "_"))


def normalize_incar_value(value: str) -> str:
    return value.split()[0].strip().strip(".").upper()


def float_or_none(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        return float(value.split()[0])
    except (ValueError, IndexError):
        return None


def extract_runbook_profiles(text: str) -> list[str]:
    profiles = []
    for match in re.finditer(
        r"\b(?:method_profile|profile)\s*[:=]\s*([A-Za-z0-9_.-]+)", text, flags=re.I
    ):
        profile = normalize_profile(match.group(1))
        if profile not in profiles:
            profiles.append(profile)
    return profiles


def apply_profile_combination_rules(
    profile: str, incar: dict[str, str], blockers: list[str], warnings: list[str]
) -> None:
    nsw = int_or_none(incar.get("NSW"))
    ibrion = normalize_incar_value(incar["IBRION"]) if "IBRION" in incar else None
    isif = normalize_incar_value(incar["ISIF"]) if "ISIF" in incar else None
    if profile == "static" and nsw not in {0, None}:
        blockers.append("static_requires_nsw_zero")
    if profile in {"relax", "slab", "adsorption"} and nsw == 0:
        blockers.append(f"{profile}_requires_ionic_steps")
    if profile == "relax" and ibrion == "-1":
        blockers.append("relax_requires_ionic_optimizer")
    if profile == "slab" and isif and isif not in {"2", "4"}:
        warnings.append("slab_isif_should_not_relax_cell_by_default")
    if profile == "adsorption" and isif and isif not in {"2"}:
        warnings.append("adsorption_isif_should_keep_cell_fixed")
    if profile == "neb" and ibrion not in {"1", "2", "3"}:
        blockers.append("neb_requires_supported_optimizer_ibrion")
    if profile in {"dos", "band"} and nsw != 0:
        blockers.append(f"{profile}_requires_nsw_zero")
    if profile == "dos" and int_or_none(incar.get("NEDOS")) in {None, 0}:
        blockers.append("dos_requires_positive_nedos")
    if profile == "band" and "KPOINTS" in incar:
        warnings.append("band_kpoints_should_be_path_file_not_incar")
    if profile == "aimd":
        if nsw is None or nsw <= 0:
            blockers.append("aimd_requires_positive_nsw")
        if float_or_none(incar.get("POTIM")) in {None, 0.0}:
            blockers.append("aimd_requires_positive_potim")
    if profile == "phonon":
        if ibrion not in {"5", "6", "7", "8"}:
            blockers.append("phonon_requires_supported_ibrion")
        nfree = int_or_none(incar.get("NFREE"))
        if nfree is not None and nfree <= 0:
            blockers.append("phonon_requires_positive_nfree")
    if profile == "soc" and not truthy(incar.get("LSORBIT")):
        blockers.append("soc_requires_lsorbit_true")
    if profile == "hse" and not truthy(incar.get("LHFCALC")):
        blockers.append("hse_requires_lhfcalc_true")


def read_runbook_argument(raw: object, workdir: Path) -> str:
    if raw:
        candidate = Path(str(raw))
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="replace")
        return str(raw)
    default = workdir / "runbook.md"
    if default.exists():
        return default.read_text(encoding="utf-8", errors="replace")
    return ""


def infer_profile_from_runbook_argument(raw: object, workdir: Path) -> str | None:
    raw_text = optional_string(raw)
    if raw_text:
        candidate = normalize_profile(raw_text)
        aliases = {
            "group_lightweight_final_standard": "group_lightweight_final",
            "group_lightweight_standard": "group_lightweight_final",
        }
        candidate = aliases.get(candidate, candidate)
        if candidate in INCAR_PROFILES:
            return candidate
    declared_profiles = extract_runbook_profiles(read_runbook_argument(raw, workdir))
    return declared_profiles[0] if declared_profiles else None


INCAR_PROFILES: dict[str, JsonDict] = {
    "static": {
        "required": ["ENCUT", "EDIFF", "NSW"],
        "recommended": ["ISMEAR", "SIGMA", "LCHARG", "LWAVE"],
        "allowed_values": {"NSW": {"0"}},
        "nonnegative_float": ["SIGMA"],
    },
    "relax": {
        "required": ["ENCUT", "EDIFF", "EDIFFG", "IBRION", "NSW", "ISIF"],
        "recommended": ["ISMEAR", "SIGMA"],
        "positive_integer": ["NSW"],
        "nonnegative_float": ["SIGMA"],
        "forbidden_values": {"IBRION": {"-1"}},
    },
    "slab": {
        "required": ["ENCUT", "EDIFF", "ISMEAR", "SIGMA"],
        "recommended": ["LDIPOL", "IDIPOL", "EDIFFG"],
        "nonnegative_float": ["SIGMA"],
    },
    "adsorption": {
        "required": ["ENCUT", "EDIFF", "ISMEAR", "SIGMA", "EDIFFG"],
        "recommended": ["LDIPOL", "IDIPOL", "IBRION", "NSW"],
        "positive_integer": ["NSW"],
        "nonnegative_float": ["SIGMA"],
    },
    "neb": {
        "required": ["ENCUT", "EDIFF", "IMAGES", "IBRION", "POTIM"],
        "recommended": ["LCLIMB", "EDIFFG", "SPRING"],
        "positive_integer": ["IMAGES"],
        "minimum_float": {"POTIM": 0.0},
    },
    "dos": {
        "required": ["ENCUT", "EDIFF", "NSW", "ICHARG", "LORBIT", "NEDOS"],
        "recommended": ["ISMEAR", "SIGMA"],
        "allowed_values": {"NSW": {"0"}, "ICHARG": {"11"}},
        "positive_integer": ["NEDOS"],
        "nonnegative_float": ["SIGMA"],
    },
    "band": {
        "required": ["ENCUT", "EDIFF", "NSW", "ICHARG"],
        "recommended": ["LORBIT", "LWAVE"],
        "allowed_values": {"NSW": {"0"}, "ICHARG": {"11"}},
    },
    "aimd": {
        "required": ["ENCUT", "EDIFF", "NSW", "POTIM", "TEBEG"],
        "recommended": ["TEEND", "SMASS", "MDALGO"],
        "positive_integer": ["NSW"],
        "minimum_float": {"POTIM": 0.0},
    },
    "phonon": {
        "required": ["ENCUT", "EDIFF", "IBRION", "NFREE"],
        "recommended": ["POTIM"],
        "allowed_values": {"IBRION": {"5", "6", "7", "8"}},
        "positive_integer": ["NFREE"],
        "nonnegative_float": ["POTIM"],
    },
    "soc": {
        "required": ["ENCUT", "EDIFF", "LSORBIT", "MAGMOM"],
        "recommended": ["SAXIS", "LNONCOLLINEAR"],
        "allowed_values": {"LSORBIT": {"T", "TRUE", "1", "YES"}},
    },
    "hse": {
        "required": ["ENCUT", "EDIFF", "LHFCALC", "HFSCREEN"],
        "recommended": ["AEXX", "ALGO", "TIME", "PRECFOCK"],
        "allowed_values": {"LHFCALC": {"T", "TRUE", "1", "YES"}},
    },
    "group_lightweight_final": {
        "required": ["ENCUT", "EDIFF", "PREC"],
        "recommended": ["ISMEAR", "SIGMA"],
        "allowed_values": {"ENCUT": {"400"}, "PREC": {"NORMAL"}},
        "nonnegative_float": ["SIGMA"],
    },
}


DEFAULT_BAND_LINE_PATH = ["G 0.0 0.0 0.0", "X 0.5 0.0 0.0", "M 0.5 0.5 0.0", "G 0.0 0.0 0.0"]

_GROUP_RELAXATION_SCF_DEFAULTS = {"NELMIN": "5", "NELM": "200"}

INCAR_PROFILE_DEFAULTS: dict[str, dict[str, str]] = {
    "static": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "0",
        "ISMEAR": "0",
        "SIGMA": "0.05",
        "LCHARG": ".TRUE.",
        "LWAVE": ".TRUE.",
    },
    "relax": {
        **_GROUP_RELAXATION_SCF_DEFAULTS,
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "EDIFFG": "-0.03",
        "IBRION": "2",
        "NSW": "80",
        "ISIF": "2",
        "ISMEAR": "0",
        "SIGMA": "0.05",
    },
    "slab": {
        **_GROUP_RELAXATION_SCF_DEFAULTS,
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "EDIFFG": "-0.03",
        "IBRION": "2",
        "NSW": "80",
        "ISIF": "2",
        "ISMEAR": "0",
        "SIGMA": "0.05",
        "LDIPOL": ".TRUE.",
        "IDIPOL": "3",
    },
    "adsorption": {
        **_GROUP_RELAXATION_SCF_DEFAULTS,
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "EDIFFG": "-0.03",
        "IBRION": "2",
        "NSW": "100",
        "ISIF": "2",
        "ISMEAR": "0",
        "SIGMA": "0.05",
        "LDIPOL": ".TRUE.",
        "IDIPOL": "3",
    },
    "neb": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "IMAGES": "3",
        "IBRION": "3",
        "POTIM": "0.1",
        "LCLIMB": ".TRUE.",
        "SPRING": "-5",
    },
    "dos": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "0",
        "ICHARG": "11",
        "LORBIT": "11",
        "NEDOS": "2001",
        "ISMEAR": "0",
        "SIGMA": "0.05",
    },
    "band": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "0",
        "ICHARG": "11",
        "LORBIT": "11",
        "LWAVE": ".FALSE.",
    },
    "aimd": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "NSW": "1000",
        "POTIM": "1.0",
        "TEBEG": "300",
        "TEEND": "300",
        "SMASS": "0",
        "MDALGO": "2",
    },
    "soc": {
        "ENCUT": "400",
        "EDIFF": "1E-6",
        "LSORBIT": ".TRUE.",
        "LNONCOLLINEAR": ".TRUE.",
        "SAXIS": "0 0 1",
        "MAGMOM": "0 0 1",
    },
    "hse": {
        "ENCUT": "400",
        "EDIFF": "1E-6",
        "LHFCALC": ".TRUE.",
        "HFSCREEN": "0.2",
        "AEXX": "0.25",
        "ALGO": "Damped",
        "TIME": "0.4",
    },
    "group_lightweight_final": {
        "ENCUT": "400",
        "EDIFF": "1E-5",
        "PREC": "Normal",
        "ISMEAR": "0",
        "SIGMA": "0.05",
    },
}

POSTPROCESS_INPUTS: dict[str, list[str]] = {
    "vaspkit_dos_postprocess": ["DOSCAR"],
    "vaspkit_band_postprocess": ["EIGENVAL"],
    "vaspkit_neb_postprocess": ["neb.dat"],
    "bader_run_and_parse": ["CHGCAR"],
    "phonopy_run_and_parse": ["FORCE_CONSTANTS"],
    "lobster_run_and_parse": ["lobsterout"],
    "sumo_band_dos_render": ["vasprun.xml"],
    "pyprocar_band_dos_render": ["PROCAR"],
}

VASP_TASK_FAMILY_MATRIX: dict[str, JsonDict] = {
    "static": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["OUTCAR", "OSZICAR"],
        "parser": "vasp_acceptance_check",
        "acceptance_rule": "clean stderr, completed OUTCAR, converged OSZICAR, static INCAR profile",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": [],
    },
    "relax": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "parser": "vasp_acceptance_check",
        "acceptance_rule": "relax profile valid and CONTCAR present after clean convergence",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": [],
    },
    "slab": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "runbook.md"],
        "expected_outputs": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "parser": "vasp_acceptance_by_family",
        "acceptance_rule": "slab profile, vacuum/dipole checks, clean relaxation outputs",
        "kpoints_strategy": "slab-2d",
        "default_kpoints": [3, 3, 1],
        "postprocess_tools": [],
    },
    "adsorption": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "runbook.md"],
        "expected_outputs": ["OUTCAR", "OSZICAR", "CONTCAR"],
        "parser": "vasp_acceptance_by_family",
        "acceptance_rule": "adsorption profile, structure preflight, clean relaxation outputs",
        "kpoints_strategy": "slab-2d",
        "default_kpoints": [3, 3, 1],
        "postprocess_tools": ["bader_run_and_parse"],
    },
    "neb": {
        "required_inputs": ["INCAR", "KPOINTS", "POTCAR", "00/POSCAR", "01/POSCAR", "02/POSCAR"],
        "expected_outputs": ["neb.dat"],
        "parser": "vasp_parse_neb",
        "acceptance_rule": "all NEB image directories complete, barrier parsed, forces present",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": ["vaspkit_neb_postprocess"],
    },
    "dos_band": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "CHGCAR"],
        "expected_outputs": ["DOSCAR", "EIGENVAL"],
        "parser": "vasp_parse_dos_band",
        "acceptance_rule": "DOS/band outputs parse and static CHGCAR prerequisite is explicit",
        "kpoints_strategy": "line",
        "default_kpoints": [6, 6, 6],
        "postprocess_tools": [
            "vaspkit_dos_postprocess",
            "vaspkit_band_postprocess",
            "sumo_band_dos_render",
            "pyprocar_band_dos_render",
            "lobster_run_and_parse",
        ],
    },
    "phonon": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["FORCE_CONSTANTS"],
        "parser": "vasp_parse_phonon",
        "acceptance_rule": "force constants or phonopy metadata parse with imaginary-mode summary",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": ["phonopy_run_and_parse"],
    },
    "aimd": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["XDATCAR", "OSZICAR"],
        "parser": "vasp_parse_aimd",
        "acceptance_rule": "AIMD trajectory and temperature/energy drift parse",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": [],
    },
    "defect": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "defect metadata"],
        "expected_outputs": ["OUTCAR", "vasprun.xml", "LOCPOT"],
        "parser": "vasp_defect_check",
        "acceptance_rule": "defect metadata, charge-state hints, and alignment artifacts present",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": ["bader_run_and_parse"],
    },
    "hybrid": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["OUTCAR", "vasprun.xml"],
        "parser": "vasp_hybrid_check",
        "acceptance_rule": "hybrid/HSE flags explicit and expensive-run restart artifacts tracked",
        "kpoints_strategy": "gamma",
        "default_kpoints": [2, 2, 2],
        "postprocess_tools": ["sumo_band_dos_render", "lobster_run_and_parse"],
    },
    "soc_magnetism": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "CHGCAR"],
        "expected_outputs": ["OUTCAR", "vasprun.xml"],
        "parser": "vasp_soc_magnetism_check",
        "acceptance_rule": "SOC/noncollinear settings and magnetic output markers present",
        "kpoints_strategy": "gamma",
        "default_kpoints": [3, 3, 3],
        "postprocess_tools": ["sumo_band_dos_render"],
    },
    "charge_post": {
        "required_inputs": ["CHGCAR", "AECCAR0", "AECCAR2"],
        "expected_outputs": ["CHGCAR"],
        "parser": "vasp_charge_post_check",
        "acceptance_rule": "charge-density artifacts present for Bader/ELF/LOCPOT route",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": ["bader_run_and_parse", "critic2_run_and_parse"],
    },
    "elastic_eos": {
        "required_inputs": ["INCAR", "POSCAR", "KPOINTS", "POTCAR", "series directories"],
        "expected_outputs": ["OUTCAR"],
        "parser": "vasp_parse_elastic_eos",
        "acceptance_rule": "series volume/energy/stress rows parse for fitting",
        "kpoints_strategy": "gamma",
        "default_kpoints": [4, 4, 4],
        "postprocess_tools": [],
    },
    "restart": {
        "required_inputs": ["CONTCAR", "INCAR", "KPOINTS", "POTCAR"],
        "expected_outputs": ["CONTCAR"],
        "parser": "vasp_restart_plan",
        "acceptance_rule": "restart artifacts classified and copy/edit plan produced",
        "kpoints_strategy": "gamma",
        "default_kpoints": [1, 1, 1],
        "postprocess_tools": [],
    },
}


def render_incar(settings: dict[str, str]) -> str:
    return "".join(f"{key} = {value}\n" for key, value in sorted(settings.items()))


def parse_potcar_symbols(path: Path) -> JsonDict:
    if not path.exists():
        return {"path": str(path), "symbols": [], "entry_count": 0}
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = [
        match.group(1) for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text)
    ]
    if not symbols:
        symbols = [
            match.group(1)
            for match in re.finditer(r"TITEL\s*=\s*PAW(?:_[A-Z]+)?\s+([A-Za-z][A-Za-z]?)\b", text)
        ]
    return {"path": str(path), "symbols": symbols, "entry_count": len(symbols)}


def parse_potcar_metadata(path: Path) -> JsonDict:
    if not path.exists() or not path.is_file():
        return {
            "byte_size": None,
            "sha256": None,
            "symbols": [],
            "entry_count": 0,
            "dataset_end_count": 0,
            "potential_family": None,
            "potential_mapping": None,
            "family_source": "unknown",
            "mapping_source": "unknown",
        }
    return parse_potcar_metadata_bytes(path.read_bytes())


def parse_potcar_metadata_bytes(raw: bytes) -> JsonDict:
    text = raw.decode("latin-1")
    symbols = [
        match.group(1) for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text)
    ]
    titles = re.findall(
        r"(?m)^\s*TITEL\s*=\s*(PAW(?:_[A-Z0-9]+)*)\s+([A-Za-z][A-Za-z0-9_]*)\b",
        text,
    )
    dataset_end_count = len(re.findall(r"(?im)^\s*End of Dataset\s*$", text))
    if not symbols and titles:
        symbols = [re.match(r"[A-Za-z]+", name).group(0) for _, name in titles]
    families = sorted({family.upper() for family, _ in titles})
    family = families[0] if len(families) == 1 else None
    mapping = None
    if titles and len(titles) == len(symbols):
        mapping = [
            {"element": symbol, "potential": title[1]}
            for symbol, title in zip(symbols, titles)  # noqa: B905
        ]
    return {
        "byte_size": len(raw),
        "sha256": "sha256:" + hashlib.sha256(raw).hexdigest(),
        "symbols": symbols,
        "entry_count": len(symbols),
        "dataset_end_count": dataset_end_count,
        "potential_family": family,
        "potential_mapping": mapping,
        "family_source": "potcar_title" if family else "unknown",
        "mapping_source": "potcar_title" if mapping else "unknown",
    }


def normalize_potential_family(value: object) -> str | None:
    text = optional_string(value)
    if not text:
        return None
    normalized = text.upper().replace("-", "_")
    return normalized[4:] if normalized.startswith("PAW_") else normalized


def normalize_potential_mapping(value: object) -> dict[str, str] | None:
    if value is None:
        return None
    if not isinstance(value, dict) or any(
        not isinstance(symbol, str)
        or not symbol.strip()
        or not isinstance(potential, str)
        or not potential.strip()
        for symbol, potential in value.items()
    ):
        return None
    return {symbol.strip(): potential.strip() for symbol, potential in value.items()}


def parse_family_output(family: str, workdir: Path) -> JsonDict:
    if family == "neb":
        return parse_neb_result(workdir)
    if family == "dos_band":
        return parse_dos_band_result(workdir)
    if family == "aimd":
        return parse_aimd_result(workdir)
    if family == "phonon":
        return parse_phonon_result(workdir)
    if family == "elastic_eos":
        return parse_elastic_eos_result(workdir)
    if family == "restart":
        return vasp_restart_plan({"workdir": str(workdir)})
    return vasp_acceptance_check({"workdir": str(workdir), "task_type": normalize_profile(family)})


def build_postprocess_route(workdir: Path, family: str) -> JsonDict:
    family = normalize_task_family(family)
    matrix = VASP_TASK_FAMILY_MATRIX.get(family, {})
    tools = [str(tool) for tool in matrix.get("postprocess_tools", [])]
    steps = []
    for tool in tools:
        required_files = POSTPROCESS_INPUTS.get(tool, [])
        steps.append(
            {
                "tool": tool,
                "required_inputs": required_files,
                "ready": postprocess_tool_ready(
                    tool,
                    {path.name: path for path in workdir.iterdir()} if workdir.exists() else {},
                ),
                "missing_inputs": [
                    name for name in required_files if not (workdir / name).exists()
                ],
            }
        )
    return {
        "status": "ok",
        "workdir": str(workdir),
        "task_family": family,
        "required_tools": tools,
        "steps": steps,
    }


def postprocess_tool_ready(tool: str, files: dict[str, Path]) -> bool:
    required = POSTPROCESS_INPUTS.get(tool, [])
    if not required:
        return True
    return any(name in files for name in required)


def vasp_restart_observed_files(
    workdir: Path, *, remote_file_metadata: object | None = None
) -> dict[str, Path]:
    """Observe source availability without downloading or qualifying checkpoints."""
    files = (
        {
            path.name: path
            for path in workdir.iterdir()
            if path.is_file() and path.stat().st_size > 0
        }
        if workdir.exists()
        else {}
    )
    metadata = remote_file_metadata if isinstance(remote_file_metadata, dict) else {}
    for name in ("POTCAR", "WAVECAR", "CHGCAR"):
        if vasp_snapshot_input_present(workdir, metadata, name):
            files[name] = workdir / name
    return files


def vasp_recovery_advice(workdir: Path, *, remote_file_metadata: object | None = None) -> JsonDict:
    diagnosis = vasp_diagnose_convergence({"workdir": str(workdir)})
    files = vasp_restart_observed_files(workdir, remote_file_metadata=remote_file_metadata)
    failure_class = str(diagnosis.get("failure_class"))
    markers = set((diagnosis.get("outcar_summary") or {}).get("error_markers") or [])
    markers.update((diagnosis.get("stderr_summary") or {}).get("markers") or [])
    recommendations = []
    if failure_class == "electronic_nonconvergence" or (diagnosis.get("outcar_summary") or {}).get(
        "nelm_reached"
    ):
        recommendations.extend(
            [
                "increase NELM and verify EDIFF is not unrealistically strict",
                "try ALGO = Normal or All after Fast/RMM-DIIS instability",
                "tune AMIX/BMIX or use smaller mixing for difficult metallic/slab systems",
                "restart from CHGCAR with ICHARG = 1 when charge density is trustworthy",
            ]
        )
    if "zbrent_fatal_error" in markers:
        recommendations.extend(
            [
                "inspect geometry for close contacts or bad adsorbate placement",
                "reduce POTIM or switch optimizer IBRION",
                "relax in stages with looser EDIFFG before final optimization",
            ]
        )
    if "walltime_stop" in markers or "slurm_cancelled" in markers:
        recommendations.extend(
            [
                "check whether CONTCAR is newer than POSCAR before restart",
                "restart with WAVECAR/CHGCAR if present and compatible",
                "increase walltime or reduce KPOINTS/ENCUT only through method-profile change",
            ]
        )
    if failure_class == "converged_missing_contcar" or "CONTCAR" not in files:
        recommendations.append(
            "do not restart from final geometry until CONTCAR exists and is parseable"
        )
    if "WAVECAR" not in files and "CHGCAR" not in files:
        recommendations.append("restart will be geometry-only because WAVECAR/CHGCAR are missing")
    if "WAVECAR" in files and "CHGCAR" not in files:
        recommendations.append(
            "CHGCAR missing; wavefunction-only restart is possible but charge-density restart is not"
        )
    if "CHGCAR" in files and "WAVECAR" not in files:
        recommendations.append(
            "WAVECAR missing; charge-density restart with ICHARG = 1 may be possible"
        )
    if "WAVECAR" in files or "CHGCAR" in files:
        recommendations.append(
            "Checkpoint presence does not verify compatibility; validate checkpoint headers "
            "and the requested method before electronic restart."
        )
    restart_mode = classify_restart_mode(files)
    missing_restart_artifacts = [
        name for name in ["CONTCAR", "WAVECAR", "CHGCAR"] if name not in files
    ]
    stderr_markers = set((diagnosis.get("stderr_summary") or {}).get("markers") or [])
    restart_blocking_markers = stderr_markers - {"walltime_stop", "slurm_cancelled"}
    restart_eligible = "CONTCAR" in files and not restart_blocking_markers
    return {
        "status": "ok",
        "workdir": str(workdir),
        "failure_class": failure_class,
        "markers": sorted(markers),
        "restart_eligible": restart_eligible,
        "restart_mode": restart_mode,
        "restart_artifacts": existing_names(files, ["CONTCAR", "WAVECAR", "CHGCAR", "STOPCAR"]),
        "missing_restart_artifacts": missing_restart_artifacts,
        "recommendations": recommendations
        or ["inspect OUTCAR/OSZICAR/vasp.err manually; no specific recovery rule matched"],
        "diagnosis": diagnosis,
    }


def classify_restart_mode(files: dict[str, Path]) -> str:
    if "CONTCAR" not in files:
        return "not_restartable"
    has_wave = "WAVECAR" in files
    has_charge = "CHGCAR" in files
    if has_wave and has_charge:
        return "wavefunction_and_charge"
    if has_wave:
        return "wavefunction_only"
    if has_charge:
        return "charge_density_only"
    return "geometry_only"


def vasp_remote_version_smoke(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(optional_string(arguments.get("target")))
    module = optional_string(arguments.get("module")) or "VASP/6.2.1"
    executable = optional_string(arguments.get("executable")) or "vasp_std"
    command = "\n".join(
        [
            "set -e",
            f"module load {quote_linux(module)} >/dev/null 2>&1",
            f"command -v {quote_linux(executable)}",
        ]
    )
    return run_remote_process(
        target=target,
        remote_command="bash -lc " + quote_linux(command),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id=executable,
        side_effect_level="P3_remote_probe",
    )


def load_main_python_packages() -> dict[str, str]:
    path = DEFAULT_AUDIT_ROOT / "python-packages-main-python.json"
    if not path.exists():
        return {}
    packages = json.loads(path.read_text(encoding="utf-8"))
    return {str(row.get("name", "")).lower(): str(row.get("version", "")) for row in packages}
