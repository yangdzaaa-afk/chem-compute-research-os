from __future__ import annotations

import base64
import hashlib
import importlib
import importlib.metadata
import importlib.util
import json
import math
import os
import re
import ssl
import tempfile
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from itertools import pairwise
from pathlib import Path

from chem_compute_core.file_output import write_new_bytes, write_new_text
from chem_mcp_shared import (
    B_DRIVE_MAIN_PYTHON,
    JsonDict,
    ToolSpec,
    fetch_remote_file_snapshot,
    is_remote_sensitive_content_name,
    is_safe_remote_snapshot_basename,
    local_command_path,
    normalize_remote_target,
    object_schema,
    run_process,
)

MAIN_PYTHON = str(B_DRIVE_MAIN_PYTHON)
PYTHON_SNIPPET = """
import importlib
mods = {}
for name in ["ase", "pymatgen"]:
    try:
        mod = importlib.import_module(name)
        mods[name] = {"available": True, "version": getattr(mod, "__version__", "unknown")}
    except Exception as exc:
        mods[name] = {"available": False, "error": type(exc).__name__ + ": " + str(exc)}
print(__import__("json").dumps(mods, ensure_ascii=False))
"""

SOURCE_METADATA_EVIDENCE_CEILING = "source_metadata_only"
LIVE_SOURCE_MAX_BYTES = 2_000_000
LIVE_SOURCE_USER_AGENT = "ChemCompute-MCP-live-provider/0.1"
STRUCTURE_REVIEW_SERVICE_FACTORY_ENV = "CHEM_COMPUTE_STRUCTURE_REVIEW_SERVICE_FACTORY"

_structure_review_service_factory: Callable[[Path], object] | None = None

STRUCTURE_PROVIDER_CATALOG: list[JsonDict] = [
    {
        "provider_id": "provider.materials-project",
        "name": "Materials Project",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval"],
        "official_reference": "https://docs.materialsproject.org/",
        "auth_requirement": {
            "scheme": "api_key",
            "required": True,
            "secret_env_vars": ["CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY"],
        },
        "source_url_template": "https://materialsproject.org/materials/{record_id}/",
        "live_url_template": "mp_api://materials/summary/{record_id}",
        "license_note": "Check Materials Project API terms before production use.",
        "adapter_status": "live_sdk_requires_secret",
    },
    {
        "provider_id": "provider.optimade-index",
        "name": "OPTIMADE Provider Index",
        "kind": "provider_directory",
        "capabilities": ["structure_provider_discovery"],
        "official_reference": "https://www.optimade.org/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://providers.optimade.org/providers.json",
        "live_url_template": "https://providers.optimade.org/v1/links",
        "license_note": "Check OPTIMADE provider index terms and cache policy.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.cod",
        "name": "Crystallography Open Database",
        "kind": "structure_database",
        "capabilities": ["crystal_structure_search", "cif_retrieval"],
        "official_reference": "https://www.crystallography.net/cod/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://www.crystallography.net/cod/{record_slug}.cif",
        "live_url_template": "https://www.crystallography.net/cod/{record_slug}.cif",
        "license_note": "Check COD license, citation, and redistribution terms.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.oqmd",
        "name": "Open Quantum Materials Database",
        "kind": "structure_database",
        "capabilities": ["structure_search", "phase_reference_metadata"],
        "official_reference": "https://oqmd.org/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://oqmd.org/materials/entry/{record_id}",
        "live_url_template": "https://oqmd.org/oqmdapi/formationenergy?limit=1",
        "license_note": "Check OQMD terms and citation requirements.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.jarvis",
        "name": "JARVIS-DFT",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval", "cif_retrieval"],
        "official_reference": "https://jarvis.nist.gov/",
        "auth_requirement": {
            "scheme": "none",
            "required": False,
            "secret_env_vars": [],
        },
        # The record page and its public CIF route are stable for the
        # JVASP identifiers used by JARVIS.  The OPTIMADE collection endpoint
        # does not provide a reliable single-record response for these IDs.
        "source_url_template": "https://www.ctcms.nist.gov/~knc6/jsmol/{record_id}.html",
        "live_url_template": (
            "https://www.ctcms.nist.gov/~knc6/jsmol/VASP-FIGS/{record_id}/{record_id}_prem.cif"
        ),
        "license_note": "Check JARVIS/NIST terms and polite usage guidance.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.nomad",
        "name": "NOMAD",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval"],
        "official_reference": "https://nomad-lab.eu/prod/v1/docs/",
        "auth_requirement": {
            "scheme": "optional_bearer_token",
            "required": False,
            "secret_env_vars": ["CHEM_COMPUTE_NOMAD_ACCESS_TOKEN"],
        },
        "source_url_template": "https://nomad-lab.eu/prod/v1/gui/search/entries/entry/id/{record_id}",
        # NOMAD's systems endpoint returns a structure file only when the
        # requested format is explicit.  Keep the URL record-specific so the
        # saved artifact can be handed directly to the local structure tools.
        "live_url_template": "https://nomad-lab.eu/prod/v1/api/v1/systems/{record_id}?format=cif",
        "license_note": "Public entries may need no token; private access needs authorization.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.aflow",
        "name": "AFLOW",
        "kind": "structure_database",
        "capabilities": ["materials_search", "property_reference_metadata"],
        "official_reference": "https://aflowlib.org/API/aflux/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://aflowlib.org/material/?id={record_id}",
        "live_url_template": "https://aflow.org/API/aflux/?paging(1)",
        "license_note": "Check AFLOW API, citation, and redistribution terms.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.c2db",
        "name": "Computational 2D Materials Database",
        "kind": "structure_database",
        "capabilities": ["two_dimensional_materials_search"],
        "official_reference": "https://cmr.fysik.dtu.dk/c2db/c2db.html",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://cmr.fysik.dtu.dk/c2db/row/{record_id}",
        "live_url_template": "https://cmr.fysik.dtu.dk/c2db/c2db.html",
        "license_note": "Check C2DB download terms before production ingestion.",
        "adapter_status": "metadata_only",
    },
    {
        "provider_id": "provider.pubchem",
        "name": "PubChem",
        "kind": "molecule_database",
        "capabilities": ["molecule_search", "structure_retrieval"],
        "official_reference": "https://pubchem.ncbi.nlm.nih.gov/docs/pug-rest",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://pubchem.ncbi.nlm.nih.gov/compound/{record_id}",
        "live_url_template": "https://pubchem.ncbi.nlm.nih.gov/rest/pug/compound/cid/{record_id}/record/JSON?record_type=3d",
        "license_note": "Check NCBI/PubChem usage policy before production ingestion.",
        "adapter_status": "live_http_available",
    },
    {
        "provider_id": "provider.rcsb-pdb",
        "name": "RCSB PDB",
        "kind": "structure_database",
        "capabilities": ["structure_search", "structure_retrieval"],
        "official_reference": "https://data.rcsb.org/",
        "auth_requirement": {"scheme": "none", "required": False, "secret_env_vars": []},
        "source_url_template": "https://www.rcsb.org/structure/{record_id}",
        "live_url_template": "https://data.rcsb.org/rest/v1/core/entry/{record_id}",
        "license_note": "Check RCSB PDB usage and citation policy before production ingestion.",
        "adapter_status": "metadata_only",
    },
]


def _structure_review_request_input_schema() -> JsonDict:
    return object_schema(
        {
            "request_id": {"type": "string"},
            "invocation_kind": {"type": "string", "enum": ["manual", "pre_submit"]},
            "project_root": {"type": "string"},
            "review_subject_locator": {"type": "string"},
            "review_subject_ref": {
                "type": "object",
                "properties": {
                    "ref_id": {"type": "string"},
                    "ref_type": {"type": "string"},
                },
                "required": ["ref_id", "ref_type"],
                "additionalProperties": False,
            },
            "input_candidate_locator": {"type": "string"},
            "input_candidate_ref": {
                "type": "object",
                "properties": {
                    "ref_id": {"type": "string"},
                    "ref_type": {"type": "string"},
                },
                "required": ["ref_id", "ref_type"],
                "additionalProperties": False,
            },
            "raw_source_locators": {"type": "array", "items": {"type": "string"}},
            "caller_claims": {
                "type": "object",
                "additionalProperties": {"type": "string"},
            },
            "expected_hashes": {
                "type": "object",
                "additionalProperties": {"type": "string"},
            },
        },
        required=["request_id", "invocation_kind", "project_root"],
    )


def tools() -> list[ToolSpec]:
    return [
        ToolSpec(
            name="structure_profile",
            description="Return available structure preparation commands and Python libraries.",
            input_schema=object_schema({}),
            handler=structure_profile,
        ),
        ToolSpec(
            name="structure_python_probe",
            description="Probe pymatgen and ASE import availability in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=structure_python_probe,
        ),
        ToolSpec(
            name="structure_provider_catalog",
            description="List governed structure and molecule source providers with auth refs and evidence ceilings.",
            input_schema=object_schema({}),
            handler=structure_provider_catalog,
        ),
        ToolSpec(
            name="mp_status",
            description=(
                "Check Materials Project SDK, API key, network reachability, and live "
                "authentication independently."
            ),
            input_schema=object_schema({}),
            handler=mp_status,
        ),
        ToolSpec(
            name="mp_search",
            description=(
                "Search Materials Project by a chemical formula, chemical system, or "
                "comma-delimited Robocrystallographer keywords."
            ),
            input_schema=object_schema(
                {"query": {"type": "string", "minLength": 1}}, required=["query"]
            ),
            handler=mp_search,
        ),
        ToolSpec(
            name="mp_fetch",
            description=(
                "Fetch one Materials Project material by MP ID, formula, or chemical system."
            ),
            input_schema=object_schema(
                {"idx": {"type": "string", "minLength": 1}}, required=["idx"]
            ),
            handler=mp_fetch,
        ),
        ToolSpec(
            name="mp_fetch_many",
            description=(
                "Fetch up to 100 Materials Project materials by comma-separated IDs, "
                "formulas, or chemical systems."
            ),
            input_schema=object_schema(
                {
                    "str_idxs": {"type": "string", "minLength": 1},
                    "limit_one_per_chemsys": {"type": "boolean", "default": False},
                },
                required=["str_idxs"],
            ),
            handler=mp_fetch_many,
        ),
        ToolSpec(
            name="mp_fetch_all",
            description=(
                "Fetch the Materials Project summary collection with the official MP MCP "
                "metadata fields. This can return a very large result."
            ),
            input_schema=object_schema({}),
            handler=mp_fetch_all,
        ),
        ToolSpec(
            name="mp_get_phase_diagram_from_elements",
            description=(
                "Get a Materials Project phase diagram for comma-separated elements, "
                "using one of the supported MP thermodynamic schemes."
            ),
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
            handler=mp_get_phase_diagram_from_elements,
        ),
        ToolSpec(
            name="structure_resolve_source_record",
            description="Resolve one provider/record request and optionally save its structure file and provenance for local modeling handoff.",
            input_schema=object_schema(
                {
                    "provider_id": {"type": "string"},
                    "record_id": {"type": "string"},
                    "fixture": {"type": "object"},
                    "mode": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 120},
                    "write_source_artifact": {"type": "boolean"},
                    "source_artifact_dir": {"type": "string"},
                    "project_root": {"type": "string"},
                },
                required=["provider_id"],
            ),
            handler=structure_resolve_source_record,
        ),
        ToolSpec(
            name="structure_prepare_canonical_package",
            description="Build a bounded MCP structure handoff package with source artifact, canonical object, conversion receipt, lineage, and task-family gate refs.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "source_record": {"type": "object"},
                    "task_family": {"type": "string"},
                    "coordinate_basis": {"type": "string"},
                    "charge": {"type": "integer"},
                    "spin_multiplicity": {"type": "integer"},
                },
                required=["source_record", "task_family"],
            ),
            handler=structure_prepare_canonical_package,
        ),
        ToolSpec(
            name="structure_review_vasp",
            description="Run the one-step authority-backed VASP dual-render review when the configured provider performs its own model calls.",
            input_schema=_structure_review_request_input_schema(),
            handler=structure_review_vasp,
        ),
        ToolSpec(
            name="structure_review_prepare_vasp",
            description="Render and persist one project-bound VASP structure review packet, then return the exact three Codex reviewer prompts, strict output schema, evidence bindings, and PNG images. After independently completing all three reviews, call structure_review_finalize_vasp.",
            input_schema=_structure_review_request_input_schema(),
            handler=structure_review_prepare_vasp,
        ),
        ToolSpec(
            name="structure_review_finalize_vasp",
            description="Validate three Codex reviewer outputs against a project-bound prepared VASP review packet, persist signed authority evidence, and return the final fail-closed review receipt. This never authorizes execution or submission.",
            input_schema=object_schema(
                {
                    "project_root": {"type": "string"},
                    "preparation_ref": {
                        "type": "object",
                        "properties": {
                            "ref_id": {"type": "string"},
                            "ref_type": {"type": "string"},
                        },
                        "required": ["ref_id", "ref_type"],
                        "additionalProperties": False,
                    },
                    "reviewer_outputs": {
                        "type": "array",
                        "minItems": 3,
                        "maxItems": 3,
                        "items": {"type": "object"},
                    },
                },
                required=["project_root", "preparation_ref", "reviewer_outputs"],
            ),
            handler=structure_review_finalize_vasp,
        ),
        ToolSpec(
            name="structure_convert_with_ase",
            description="Convert structures, select one frame, or concatenate trajectories using ASE.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "append_input_paths": {
                        "type": "array", "items": {"type": "string"}, "minItems": 1, "maxItems": 16,
                        "description": "Additional trajectories of the same format to concatenate in the supplied order. Selects all frames.",
                    },
                    "output_path": {"type": "string"},
                    "input_format": {"type": "string"},
                    "output_format": {"type": "string"},
                    "frame": {
                        "type": "integer",
                        "description": "Zero-based frame index. Negative indices count from the end. Default is the last frame.",
                    },
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["input_path", "output_path"],
            ),
            handler=structure_convert_with_ase,
        ),
        ToolSpec(
            name="structure_build_bulk_with_ase",
            description="Create a small bulk crystal file using ASE.",
            input_schema=object_schema(
                {
                    "symbol": {"type": "string"},
                    "crystalstructure": {"type": "string"},
                    "a": {"type": "number"},
                    "output_path": {"type": "string"},
                    "output_format": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["symbol", "output_path"],
            ),
            handler=structure_build_bulk_with_ase,
        ),
        ToolSpec(
            name="structure_run_atomsk",
            description="Run the audited atomsk wrapper with explicit arguments.",
            input_schema=object_schema(
                {
                    "args": {"type": "array", "items": {"type": "string"}},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                }
            ),
            handler=structure_run_atomsk,
        ),
        ToolSpec(
            name="structure_run_packmol",
            description="Run the audited packmol wrapper with optional stdin.",
            input_schema=object_schema(
                {
                    "args": {"type": "array", "items": {"type": "string"}},
                    "stdin_text": {"type": "string"},
                    "workdir": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                    "expected_outputs": {"type": "array", "items": {"type": "string"}},
                }
            ),
            handler=structure_run_packmol,
        ),
        ToolSpec(
            name="structure_adsorption_preflight",
            description="Strictly validate an adsorption POSCAR and report explicit-index geometry, periodic-boundary, layout, fixed-mask, and key-bond diagnostics without modifying the structure.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "potcar_path": {"type": "string"},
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
                required=["structure_path", "adsorbate_indices"],
            ),
            handler=structure_adsorption_preflight,
        ),
        ToolSpec(
            name="structure_adsorption_batch_preflight",
            description="Run adsorption preflight over multiple POSCAR/CONTCAR structures with shared constraints.",
            input_schema=object_schema(
                {
                    "structure_paths": {"type": "array", "items": {"type": "string"}},
                    "potcar_path": {"type": "string"},
                    "adsorbate_indices": {"type": "array", "items": {"type": "integer"}},
                    "slab_indices": {"type": "array", "items": {"type": "integer"}},
                    "min_adsorbate_height": {"type": "number"},
                    "min_adsorbate_slab_distance": {"type": "number"},
                    "min_lateral_image_distance": {"type": "number"},
                    "min_vacuum_thickness": {"type": "number"},
                    "require_selective_dynamics": {"type": "boolean"},
                    "fixed_layer_indices": {"type": "array", "items": {"type": "integer"}},
                    "selective_dynamics_policy": {"type": "object"},
                    "adsorbate_bond_pairs": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "integer"},
                            "minItems": 2,
                            "maxItems": 2,
                        },
                    },
                },
                required=["structure_paths", "adsorbate_indices"],
            ),
            handler=structure_adsorption_batch_preflight,
        ),
        ToolSpec(
            name="structure_remote_adsorption_batch_preflight",
            description="Snapshot remote POSCAR/CONTCAR/POTCAR files and run adsorption preflight using explicitly supplied atom indices; unresolved groups remain review items.",
            input_schema=object_schema(
                {
                    "target": {"type": "string"},
                    "workdirs": {"type": "array", "items": {"type": "string"}},
                    "structure_filename": {"type": "string"},
                    "remote_fixture_mode": {"type": "string"},
                    "remote_max_file_bytes": {"type": "integer", "minimum": 1024},
                    "task_family": {"type": "string"},
                    "model_type": {"type": "string"},
                    "adsorbate_indices": {"type": "array", "items": {"type": "integer"}},
                    "slab_indices": {"type": "array", "items": {"type": "integer"}},
                    "min_adsorbate_height": {"type": "number"},
                    "min_adsorbate_slab_distance": {"type": "number"},
                    "min_lateral_image_distance": {"type": "number"},
                    "min_vacuum_thickness": {"type": "number"},
                    "require_selective_dynamics": {"type": "boolean"},
                    "fixed_layer_indices": {"type": "array", "items": {"type": "integer"}},
                    "selective_dynamics_policy": {"type": "object"},
                    "adsorbate_bond_pairs": {
                        "type": "array",
                        "items": {
                            "type": "array",
                            "items": {"type": "integer"},
                            "minItems": 2,
                            "maxItems": 2,
                        },
                    },
                },
                required=["workdirs"],
            ),
            handler=structure_remote_adsorption_batch_preflight,
        ),
        ToolSpec(
            name="structure_build_slab",
            description="Build a slab-oriented POSCAR from a local structure using ASE when available, with deterministic POSCAR fallback.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "miller_index": {"type": "array", "items": {"type": "integer"}},
                    "layers": {"type": "integer"},
                    "vacuum": {"type": "number"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["input_path", "output_path"],
            ),
            handler=structure_build_slab,
        ),
        ToolSpec(
            name="structure_build_adsorption_sites",
            description=(
                "Generate adsorption-site candidate POSCAR files from a slab POSCAR and an adsorbate "
                "xyz/POSCAR. An explicit bottom_layers freeze_policy identifies slab layers along "
                "the periodic surface normal, writes Selective Dynamics, and verifies the final POSCAR."
            ),
            input_schema=object_schema(
                {
                    "slab_path": {"type": "string"},
                    "adsorbate_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "site_types": {"type": "array", "items": {"type": "string"}},
                    "height": {"type": "number"},
                    "freeze_policy": {
                        "type": "object",
                        "oneOf": [
                            {
                                "properties": {"mode": {"const": "preserve"}},
                                "required": ["mode"],
                                "additionalProperties": False,
                            },
                            {
                                "properties": {
                                    "mode": {"const": "bottom_layers"},
                                    "layer_count": {"type": "integer", "minimum": 1},
                                    "layer_tolerance_angstrom": {
                                        "type": "number",
                                        "exclusiveMinimum": 0,
                                    },
                                },
                                "required": ["mode", "layer_count"],
                                "additionalProperties": False,
                            },
                        ],
                    },
                },
                required=["slab_path", "adsorbate_path", "output_dir"],
            ),
            handler=structure_build_adsorption_sites,
        ),
        ToolSpec(
            name="structure_build_interface",
            description="Stack film and substrate POSCAR files with a configurable gap into one interface candidate POSCAR.",
            input_schema=object_schema(
                {
                    "film_path": {"type": "string"},
                    "substrate_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "gap": {"type": "number"},
                },
                required=["film_path", "substrate_path", "output_path"],
            ),
            handler=structure_build_interface,
        ),
        ToolSpec(
            name="structure_build_defect",
            description="Build a vacancy, substitution, or interstitial defect POSCAR from a parent POSCAR.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "defect_type": {"type": "string"},
                    "site_index": {"type": "integer"},
                    "dopant_symbol": {"type": "string"},
                    "interstitial_symbol": {"type": "string"},
                    "interstitial_frac": {"type": "array", "items": {"type": "number"}},
                },
                required=["structure_path", "output_path", "defect_type"],
            ),
            handler=structure_build_defect,
        ),
        ToolSpec(
            name="structure_build_dopant",
            description="Build a substitutional dopant POSCAR at a selected atom index.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "site_index": {"type": "integer"},
                    "dopant_symbol": {"type": "string"},
                },
                required=["structure_path", "output_path", "site_index", "dopant_symbol"],
            ),
            handler=structure_build_dopant,
        ),
        ToolSpec(
            name="structure_build_vacancy_interstitial",
            description="Build paired vacancy and interstitial POSCAR candidates from a parent POSCAR.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "vacancy_indices": {"type": "array", "items": {"type": "integer"}},
                    "interstitial_symbol": {"type": "string"},
                    "interstitial_frac": {"type": "array", "items": {"type": "number"}},
                },
                required=["structure_path", "output_dir"],
            ),
            handler=structure_build_vacancy_interstitial,
        ),
        ToolSpec(
            name="structure_batch_generate_candidates",
            description="Generate a batch of task-family-specific structure candidates and manifest.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "adsorbate_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "task_family": {"type": "string"},
                },
                required=["structure_path", "output_dir", "task_family"],
            ),
            handler=structure_batch_generate_candidates,
        ),
        ToolSpec(
            name="structure_scientific_preflight_by_task_family",
            description="Dispatch task-family structure checks; adsorption geometry requires explicit atom indices and reports review when groups or key bond pairs are missing.",
            input_schema=object_schema(
                {
                    "task_family": {"type": "string"},
                    "structure_path": {"type": "string"},
                    "potcar_path": {"type": "string"},
                    "adsorbate_indices": {"type": "array", "items": {"type": "integer"}},
                    "slab_indices": {"type": "array", "items": {"type": "integer"}},
                    "fixed_layer_indices": {"type": "array", "items": {"type": "integer"}},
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
                    "parameters": {"type": "object"},
                    "resources": {"type": "object"},
                    "task_id": {"type": "string"},
                },
                required=["task_family", "structure_path"],
            ),
            handler=structure_scientific_preflight_by_task_family,
        ),
        ToolSpec(
            name="structure_from_smiles",
            description="Build an initial molecule from SMILES with RDKit. Writes XYZ/MOL/SDF; embed_3d=false produces a 2D layout, not an optimized 3D geometry.",
            input_schema=object_schema(
                {
                    "smiles": {"type": "string"},
                    "output_path": {"type": "string"},
                    "output_format": {"type": "string"},
                    "embed_3d": {"type": "boolean"},
                    "optimize": {"type": "boolean"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["smiles", "output_path"],
            ),
            handler=structure_from_smiles,
        ),
        ToolSpec(
            name="structure_from_pubchem",
            description="Fetch a PubChem compound record and build coordinates with RDKit/PubChemPy.",
            input_schema=object_schema(
                {
                    "query": {"type": "string"},
                    "output_path": {"type": "string"},
                    "output_format": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["query", "output_path"],
            ),
            handler=structure_from_pubchem,
        ),
        ToolSpec(
            name="structure_conformer_search",
            description="Generate conformers from SMILES or one MOL/SDF molecule; write the lowest converged conformer under a single complete MMFF94/UFF force field. XYZ requires matching explicit-hydrogen SMILES atom order.",
            input_schema=object_schema(
                {
                    "smiles": {"type": "string"},
                    "input_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "num_conformers": {"type": "integer", "minimum": 1, "maximum": 200},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 1200},
                },
                required=["output_path"],
            ),
            handler=structure_conformer_search,
        ),
        ToolSpec(
            name="structure_mmff_optimize",
            description="Optimize existing MOL/SDF coordinates without re-embedding, or build from SMILES, using MMFF94/UFF. XYZ input also requires SMILES in matching explicit-hydrogen atom order. Never overwrites an existing output.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "smiles": {"type": "string"},
                    "output_path": {"type": "string"},
                    "timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 600},
                },
                required=["output_path"],
            ),
            handler=structure_mmff_optimize,
        ),
        ToolSpec(
            name="structure_check_bond_lengths",
            description="Check molecule bond lengths from coordinates and RDKit connectivity.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "input_format": {"type": "string"},
                    "min_bond_length": {"type": "number"},
                    "max_bond_length": {"type": "number"},
                },
                required=["structure_path"],
            ),
            handler=structure_check_bond_lengths,
        ),
        ToolSpec(
            name="structure_check_clashes",
            description="Check short nonbonded interatomic distances in a molecule structure.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "input_format": {"type": "string"},
                    "min_distance": {"type": "number"},
                },
                required=["structure_path"],
            ),
            handler=structure_check_clashes,
        ),
        ToolSpec(
            name="structure_check_connectivity",
            description=(
                "For XYZ and POSCAR/CONTCAR, return distance-derived connectivity candidates "
                "and connected components. "
                "This does not establish chemical identity, charge, spin, tautomer, or a name."
            ),
            input_schema=object_schema(
                {"structure_path": {"type": "string"}, "input_format": {"type": "string"}},
                required=["structure_path"],
            ),
            handler=structure_check_connectivity,
        ),
        ToolSpec(
            name="structure_align_atom_order",
            description=(
                "Align atom order only when element labels determine a unique mapping, or "
                "when an explicit 0-based target atom_mapping is supplied."
            ),
            input_schema=object_schema(
                {
                    "reference_path": {"type": "string"},
                    "target_path": {"type": "string"},
                    "output_path": {"type": "string"},
                    "input_format": {"type": "string"},
                    "atom_mapping": {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 0},
                        "description": (
                            "Optional explicit 0-based target source index for each reference "
                            "atom, in reference atom order."
                        ),
                    },
                },
                required=["reference_path", "target_path", "output_path"],
            ),
            handler=structure_align_atom_order,
        ),
        ToolSpec(
            name="structure_align_qst_endpoints",
            description=(
                "Align QST2/QST3 endpoint order. Repeated elements require an explicit "
                "0-based mapping for each endpoint."
            ),
            input_schema=object_schema(
                {
                    "reactant_path": {"type": "string"},
                    "product_path": {"type": "string"},
                    "ts_guess_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "product_atom_mapping": {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 0},
                        "description": (
                            "Optional 0-based product source indices in reactant atom order."
                        ),
                    },
                    "ts_guess_atom_mapping": {
                        "type": "array",
                        "items": {"type": "integer", "minimum": 0},
                        "description": (
                            "Optional 0-based TS guess source indices in reactant atom order."
                        ),
                    },
                },
                required=["reactant_path", "product_path", "output_dir"],
            ),
            handler=structure_align_qst_endpoints,
        ),
        ToolSpec(
            name="structure_extract_scan_endpoint",
            description="Extract one endpoint frame from a scan-like XYZ trajectory.",
            input_schema=object_schema(
                {
                    "trajectory_path": {"type": "string"},
                    "frame_index": {"type": "integer"},
                    "output_path": {"type": "string"},
                },
                required=["trajectory_path", "output_path"],
            ),
            handler=structure_extract_scan_endpoint,
        ),
        ToolSpec(
            name="structure_displace_along_imaginary_mode",
            description="Displace an XYZ geometry along a supplied imaginary-mode vector.",
            input_schema=object_schema(
                {
                    "structure_path": {"type": "string"},
                    "mode_vectors": {
                        "type": "array",
                        "items": {"type": "array", "items": {"type": "number"}},
                    },
                    "amplitude": {"type": "number"},
                    "output_path": {"type": "string"},
                },
                required=["structure_path", "mode_vectors", "output_path"],
            ),
            handler=structure_displace_along_imaginary_mode,
        ),
        ToolSpec(
            name="structure_build_reaction_complex",
            description="Build a simple two-fragment reaction complex by translating fragments.",
            input_schema=object_schema(
                {
                    "fragment_paths": {"type": "array", "items": {"type": "string"}},
                    "separation": {"type": "number"},
                    "output_path": {"type": "string"},
                },
                required=["fragment_paths", "output_path"],
            ),
            handler=structure_build_reaction_complex,
        ),
        ToolSpec(
            name="structure_build_surface_adsorbate",
            description="Build a surface adsorbate candidate using existing adsorption-site builder.",
            input_schema=object_schema(
                {
                    "slab_path": {"type": "string"},
                    "adsorbate_path": {"type": "string"},
                    "output_dir": {"type": "string"},
                    "site_types": {"type": "array", "items": {"type": "string"}},
                    "height": {"type": "number"},
                },
                required=["slab_path", "adsorbate_path", "output_dir"],
            ),
            handler=structure_build_surface_adsorbate,
        ),
    ]


def configure_structure_review_service_factory(
    factory: Callable[[Path], object],
) -> None:
    if not callable(factory):
        raise TypeError("structure review service factory must be callable")
    global _structure_review_service_factory
    _structure_review_service_factory = factory


def structure_review_vasp(arguments: JsonDict) -> JsonDict:
    project_root = _structure_review_project_root(arguments)
    request = _structure_review_request(arguments)
    try:
        factory = _structure_review_service_factory or _structure_review_factory_from_environment()
        service = factory(project_root)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_service_bootstrap_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))
    review = getattr(service, "review", None)
    if not callable(review):
        return _blocked_structure_review_payload(
            request.request_id,
            "structure_review_requires_prepare_finalize",
        )
    try:
        raw_result = review(request)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_execution_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))
    if not hasattr(raw_result, "model_dump"):
        raise TypeError("structure review service returned an untyped result")
    return _structure_review_result_payload(raw_result, request_id=request.request_id)


def structure_review_prepare_vasp(arguments: JsonDict) -> JsonDict:
    project_root = _structure_review_project_root(arguments)
    request = _structure_review_request(arguments)
    try:
        factory = _structure_review_service_factory or _structure_review_factory_from_environment()
        service = factory(project_root)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_service_bootstrap_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))
    prepare = getattr(service, "prepare", None)
    if not callable(prepare):
        return _blocked_structure_review_payload(
            request.request_id,
            "structure_review_prepare_not_supported",
        )
    try:
        raw_prepared = prepare(request)
        return _structure_review_prepared_payload(
            raw_prepared,
            request_id=request.request_id,
        )
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_prepare_failed")
        return _blocked_structure_review_payload(request.request_id, str(blocker))


def _structure_review_prepared_payload(
    raw_prepared: object,
    *,
    request_id: str,
) -> JsonDict:
    from structure_review_factory import CodexHostPreparedReview

    if not hasattr(raw_prepared, "model_dump"):
        raise TypeError("structure review prepare returned an untyped result")
    prepared = CodexHostPreparedReview.model_validate(raw_prepared.model_dump(mode="python"))
    bundle = prepared.review_bundle
    images_by_ref = {
        (image.artifact_ref.ref_id, image.artifact_ref.ref_type): image for image in prepared.images
    }
    if len(images_by_ref) != len(prepared.images):
        raise ValueError("prepared review contains duplicate image refs")
    image_rows: list[JsonDict] = []
    rich_content: list[JsonDict] = []
    for binding in bundle.image_bindings:
        image = images_by_ref.pop(
            (binding.artifact_ref.ref_id, binding.artifact_ref.ref_type),
            None,
        )
        if image is None:
            raise ValueError("prepared review image binding is unresolved")
        if image.content_sha256 != binding.artifact_sha256:
            raise ValueError("prepared review image hash mismatch")
        metadata = {
            "backend_id": binding.backend_id,
            "view_id": binding.view_id,
            "artifact_ref": binding.artifact_ref.model_dump(mode="json"),
            "artifact_sha256": binding.artifact_sha256,
            "media_type": image.media_type,
        }
        image_rows.append(metadata)
        rich_content.extend(
            (
                {
                    "type": "text",
                    "text": (
                        f"backend={binding.backend_id} view={binding.view_id} "
                        f"artifact_ref={binding.artifact_ref.ref_id} "
                        f"sha256={binding.artifact_sha256}"
                    ),
                    "_meta": metadata,
                },
                {
                    "type": "image",
                    "data": base64.b64encode(image.content).decode("ascii"),
                    "mimeType": image.media_type,
                    "_meta": metadata,
                },
            )
        )
    if images_by_ref:
        raise ValueError("prepared review contains unbound images")
    return {
        "status": "prepared_for_codex_review",
        "request_id": request_id,
        "preparation_ref": prepared.preparation_ref.model_dump(mode="json"),
        "review_packet_sha256": bundle.review_packet_sha256,
        "model_id": bundle.model_id,
        "provider_id": bundle.provider_id,
        "reviewer_prompts": [prompt.model_dump(mode="json") for prompt in bundle.reviewer_prompts],
        "output_schema": bundle.output_schema,
        "images": image_rows,
        "__mcp_content__": rich_content,
        "execution_authorized": False,
        "materialization_permitted": False,
        "runner_dispatch_permitted": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def structure_review_finalize_vasp(arguments: JsonDict) -> JsonDict:
    from chem_compute_ops.codex_host_structure_reviewer import (
        CodexHostStructureReviewOutput,
    )

    from chem_compute_core import DomainRef

    project_root = _structure_review_project_root(arguments)
    preparation_ref = _optional_domain_ref(
        arguments.get("preparation_ref"),
        "preparation_ref",
        DomainRef,
    )
    if preparation_ref is None:
        raise ValueError("preparation_ref is required")
    raw_outputs = arguments.get("reviewer_outputs")
    if not isinstance(raw_outputs, list) or len(raw_outputs) != 3:
        raise ValueError("reviewer_outputs must contain exactly three objects")
    reviewer_outputs = tuple(
        CodexHostStructureReviewOutput.model_validate(output) for output in raw_outputs
    )
    try:
        factory = _structure_review_service_factory or _structure_review_factory_from_environment()
        service = factory(project_root)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_service_bootstrap_failed")
        return _blocked_structure_review_finalize_payload(preparation_ref, str(blocker))
    finalize = getattr(service, "finalize", None)
    if not callable(finalize):
        return _blocked_structure_review_finalize_payload(
            preparation_ref,
            "structure_review_finalize_not_supported",
        )
    try:
        raw_result = finalize(preparation_ref, reviewer_outputs)
    except Exception as exc:
        blocker = getattr(exc, "blocker", "structure_review_finalize_failed")
        return _blocked_structure_review_finalize_payload(preparation_ref, str(blocker))
    return _structure_review_result_payload(raw_result)


def _structure_review_request(arguments: JsonDict):
    from chem_compute_core.contracts import EngineFamily

    from chem_compute_core import DomainRef, StructureReviewRequest

    return StructureReviewRequest(
        request_id=_required_string(arguments, "request_id"),
        engine_family=EngineFamily.VASP,
        invocation_kind=_required_string(arguments, "invocation_kind"),
        review_subject_locator=_controlled_structure_review_path(
            arguments,
            "review_subject_locator",
        ),
        review_subject_ref=_optional_domain_ref(
            arguments.get("review_subject_ref"),
            "review_subject_ref",
            DomainRef,
        ),
        input_candidate_locator=_controlled_structure_review_path(
            arguments,
            "input_candidate_locator",
        ),
        input_candidate_ref=_optional_domain_ref(
            arguments.get("input_candidate_ref"),
            "input_candidate_ref",
            DomainRef,
        ),
        raw_source_locators=tuple(
            _controlled_structure_review_path_value(arguments, value, "raw_source_locator")
            for value in _string_list(
                arguments.get("raw_source_locators"),
                "raw_source_locators",
            )
        ),
        caller_claims=_string_pairs(arguments.get("caller_claims"), "caller_claims"),
        expected_hashes=_string_pairs(arguments.get("expected_hashes"), "expected_hashes"),
    )


def _structure_review_result_payload(
    raw_result: object,
    *,
    request_id: str | None = None,
) -> JsonDict:
    from chem_compute_core import StructureReviewRunResult

    if not hasattr(raw_result, "model_dump"):
        raise TypeError("structure review service returned an untyped result")
    result = StructureReviewRunResult.model_validate(raw_result.model_dump(mode="python"))
    receipt = result.review_receipt
    requirements = receipt.resolved_request.resolved_requirements
    return {
        "status": "ok",
        "request_id": request_id or receipt.resolved_request.request_id,
        "outcome": receipt.outcome.value,
        "review_receipt": receipt.model_dump(mode="json"),
        "review_receipt_ref": result.review_receipt_ref.model_dump(mode="json"),
        "execution_receipt_refs": [
            item.model_dump(mode="json") for item in result.execution_receipt_refs
        ],
        "artifact_refs": [item.model_dump(mode="json") for item in result.artifact_refs],
        "findings": [item.model_dump(mode="json") for item in receipt.findings],
        "blockers": list(receipt.blockers),
        "warnings": list(receipt.warnings),
        "subject_manifest_sha256": receipt.resolved_request.subject_manifest_sha256,
        "runtime_fingerprint_sha256": receipt.resolved_request.runtime_fingerprint_sha256,
        "engine_rule_profile_ref": requirements.engine_rule_profile_ref.model_dump(mode="json"),
        "render_profile_by_backend": {
            backend_id: profile.model_dump(mode="json")
            for backend_id, profile in requirements.render_profile_by_backend
        },
        "review_policy_ref": requirements.review_policy_ref.model_dump(mode="json"),
        "qualification_ceiling": receipt.qualification_ceiling.value,
        "execution_authorized": receipt.execution_authorized,
        "materialization_permitted": receipt.materialization_permitted,
        "runner_dispatch_permitted": receipt.runner_dispatch_permitted,
        "scientific_success": receipt.scientific_success,
        "claim_release_performed": receipt.claim_release_performed,
        "capability_promotion_performed": receipt.capability_promotion_performed,
    }


def _blocked_structure_review_finalize_payload(
    preparation_ref: object,
    blocker: str,
) -> JsonDict:
    payload = _blocked_structure_review_payload("unresolved", blocker)
    payload["request_id"] = None
    payload["preparation_ref"] = preparation_ref.model_dump(mode="json")
    return payload


def _controlled_structure_review_path(arguments: JsonDict, field: str) -> str | None:
    value = arguments.get(field)
    if value is None:
        return None
    return _controlled_structure_review_path_value(arguments, value, field)


def _controlled_structure_review_path_value(
    arguments: JsonDict,
    value: object,
    field: str,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty path")
    allowed_root = _structure_review_project_root(arguments)
    requested = Path(value).expanduser()
    if not requested.is_absolute():
        requested = allowed_root / requested
    resolved = requested.resolve(strict=True)
    try:
        resolved.relative_to(allowed_root)
    except ValueError as exc:
        raise ValueError(f"{field} is outside the calculation project root") from exc
    if is_remote_sensitive_content_name(resolved.name):
        raise ValueError(f"{field} references a sensitive content path")
    return str(resolved)


def _structure_review_project_root(arguments: JsonDict) -> Path:
    root_value = arguments.get("project_root")
    if not isinstance(root_value, str) or not root_value.strip():
        raise ValueError("project_root is required for structure review")
    project_root = Path(root_value).expanduser().resolve(strict=True)
    if not project_root.is_dir():
        raise ValueError("structure review project root must be a directory")
    return project_root


def _optional_domain_ref(value: object, field: str, domain_ref_type) -> object | None:
    if value is None:
        return None
    if not isinstance(value, Mapping):
        raise ValueError(f"{field} must be an object")
    return domain_ref_type.model_validate(value)


def _required_string(arguments: JsonDict, field: str) -> str:
    value = arguments.get(field)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must be a non-empty string")
    return value.strip()


def _string_list(value: object, field: str) -> tuple[str, ...]:
    if value is None:
        return ()
    if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
        raise ValueError(f"{field} must be an array of strings")
    return tuple(value)


def _string_pairs(value: object, field: str) -> tuple[tuple[str, str], ...]:
    if value is None:
        return ()
    if not isinstance(value, Mapping) or any(
        not isinstance(key, str) or not isinstance(item, str) for key, item in value.items()
    ):
        raise ValueError(f"{field} must map strings to strings")
    return tuple(sorted(value.items()))


def _structure_review_factory_from_environment() -> Callable[[Path], object] | None:
    factory_path = os.environ.get(STRUCTURE_REVIEW_SERVICE_FACTORY_ENV, "").strip()
    if not factory_path:
        factory_path = "structure_review_factory:build_structure_review_service"
    module_name, separator, attribute_name = factory_path.partition(":")
    if not separator or not module_name or not attribute_name:
        raise RuntimeError(
            f"structure review service is not configured; set {STRUCTURE_REVIEW_SERVICE_FACTORY_ENV}="
            "<module>:<factory>"
        )
    module = importlib.import_module(module_name)
    factory = getattr(module, attribute_name, None)
    if not callable(factory):
        raise TypeError("configured structure review service factory is not callable")
    return factory


def _blocked_structure_review_payload(request_id: str, blocker: str) -> JsonDict:
    return {
        "status": "blocked",
        "request_id": request_id,
        "outcome": None,
        "review_receipt": None,
        "review_receipt_ref": None,
        "execution_receipt_refs": [],
        "artifact_refs": [],
        "findings": [],
        "blockers": [blocker],
        "warnings": [],
        "execution_authorized": False,
        "materialization_permitted": False,
        "runner_dispatch_permitted": False,
        "scientific_success": False,
        "claim_release_performed": False,
        "capability_promotion_performed": False,
    }


def structure_profile(_arguments: JsonDict) -> JsonDict:
    return {
        "status": "ok",
        "python": MAIN_PYTHON,
        "commands": {
            "atomsk": local_command_path("atomsk"),
            "packmol": local_command_path("packmol"),
            "ase": str(Path(MAIN_PYTHON).with_name("Scripts") / "ase.exe"),
        },
        "capabilities": [
            "ASE/pymatgen structure read-write",
            "ASE bulk fixture generation",
            "atomsk wrapper",
            "packmol wrapper",
            "structure provider catalog dry-run",
            "structure source record fixture replay",
            "adsorption preflight checks",
            "batch adsorption preflight checks",
        ],
    }


def structure_provider_catalog(_arguments: JsonDict) -> JsonDict:
    providers = [_provider_catalog_public_row(provider) for provider in STRUCTURE_PROVIDER_CATALOG]
    return {
        "status": "ok",
        "provider_count": len(providers),
        "providers": providers,
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
        "qualification_boundary": (
            "provider metadata supports source resolution only; ResearchDecisionPackage, "
            "canonical structure, conversion receipt, and domain gates remain required"
        ),
        "secret_values_exposed": False,
    }


def mp_status(_arguments: JsonDict) -> JsonDict:
    sdk_installed = _materials_project_sdk_installed()
    api_key = (os.environ.get("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY") or "").strip()
    api_key_configured = bool(api_key)
    network = _probe_materials_project_network()
    authenticated: bool | None = None
    authentication_status = "not_checked"
    authentication_error_type = None
    if sdk_installed and api_key_configured and network["available"]:
        authenticated, authentication_error_type = _probe_materials_project_authentication(
            api_key
        )
        authentication_status = "verified" if authenticated else "failed"
    available = bool(
        sdk_installed
        and api_key_configured
        and network["available"]
        and authenticated is True
    )
    try:
        sdk_version = importlib.metadata.version("mp-api") if sdk_installed else None
    except importlib.metadata.PackageNotFoundError:
        sdk_version = None
    return {
        "status": "ok" if available else "blocked",
        "provider": "materials_project",
        "sdk_installed": sdk_installed,
        "sdk_version": sdk_version,
        "api_key_configured": api_key_configured,
        "api_key_env_var": "CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY",
        "network_available": network["available"],
        "network_status_code": network["status_code"],
        "network_error_type": network["error_type"],
        "authenticated": authenticated,
        "authentication_status": authentication_status,
        "authentication_error_type": authentication_error_type,
        "available": available,
        "secret_values_exposed": False,
    }


def mp_search(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call("search", {"query": str(arguments["query"])})


def mp_fetch(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call("fetch", {"idx": str(arguments["idx"])})


def mp_fetch_many(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call(
        "fetch_many",
        {
            "str_idxs": str(arguments["str_idxs"]),
            "limit_one_per_chemsys": bool(arguments.get("limit_one_per_chemsys", False)),
        },
    )


def mp_fetch_all(_arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call("fetch_all", {})


def mp_get_phase_diagram_from_elements(arguments: JsonDict) -> JsonDict:
    return _materials_project_mcp_call(
        "get_phase_diagram_from_elements",
        {
            "elements": str(arguments["elements"]),
            "thermo_type": str(arguments.get("thermo_type") or "GGA_GGA+U_R2SCAN"),
        },
    )


def _materials_project_sdk_installed() -> bool:
    try:
        return importlib.util.find_spec("mp_api") is not None
    except (ImportError, ValueError):
        return False


def _probe_materials_project_network() -> JsonDict:
    request = urllib.request.Request(
        "https://api.materialsproject.org/",
        headers={"User-Agent": LIVE_SOURCE_USER_AGENT},
        method="HEAD",
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            return {
                "available": True,
                "status_code": int(response.status),
                "error_type": None,
            }
    except urllib.error.HTTPError as exc:
        # Any HTTP response confirms that the host is reachable; auth is checked separately.
        return {"available": True, "status_code": int(exc.code), "error_type": None}
    except Exception as exc:
        return {"available": False, "status_code": None, "error_type": type(exc).__name__}


def _probe_materials_project_authentication(api_key: str) -> tuple[bool, str | None]:
    try:
        from mp_api.client import MPRester

        with MPRester(api_key=api_key) as client:
            client.materials.summary.search(material_ids=["mp-149"], fields=["material_id"])
        return True, None
    except Exception as exc:
        return False, type(exc).__name__


def _materials_project_mcp_call(method: str, arguments: JsonDict) -> JsonDict:
    api_key = (os.environ.get("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY") or "").strip()
    if not api_key:
        return {
            "status": "blocked",
            "provider": "materials_project",
            "operation": method,
            "blockers": ["materials_project_api_key_missing"],
            "required_secret_env_vars": ["CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY"],
            "secret_values_exposed": False,
        }
    if not _materials_project_sdk_installed():
        return {
            "status": "blocked",
            "provider": "materials_project",
            "operation": method,
            "blockers": ["materials_project_sdk_missing"],
            "required_dependency": "mp-api>=0.47,<0.48",
            "secret_values_exposed": False,
        }
    try:
        from mp_api.mcp.tools import MPCoreMCP

        with MPCoreMCP(client_kwargs={"api_key": api_key}) as client:
            result = getattr(client, method)(**arguments)
        return {
            "status": "ok",
            "provider": "materials_project",
            "operation": method,
            "authenticated": True,
            "result": _serialize_materials_project_result(result),
            "secret_values_exposed": False,
        }
    except Exception as exc:
        return {
            "status": "failed",
            "provider": "materials_project",
            "operation": method,
            "blockers": ["materials_project_request_failed"],
            "authenticated": False,
            "error_type": type(exc).__name__,
            "secret_values_exposed": False,
        }


def _serialize_materials_project_result(value: object) -> object:
    if hasattr(value, "model_dump"):
        return _serialize_materials_project_result(value.model_dump(mode="json"))
    if hasattr(value, "to_json"):
        return json.loads(value.to_json())
    if isinstance(value, Mapping):
        return {str(key): _serialize_materials_project_result(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_serialize_materials_project_result(item) for item in value]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if hasattr(value, "as_dict"):
        return _serialize_materials_project_result(value.as_dict())
    raise TypeError(f"unsupported Materials Project result type: {type(value).__name__}")


def structure_resolve_source_record(arguments: JsonDict) -> JsonDict:
    provider = _provider_for_id(str(arguments["provider_id"]))
    fixture = arguments.get("fixture")
    record_id = _coalesce_record_id(arguments.get("record_id"), fixture)
    available, missing_required = _provider_secret_status(provider)
    mode = str(arguments.get("mode") or "dry_run")
    retrieval_status = "dry_run_no_network"
    status = "review"
    raw_hash = None
    canonical_candidate_ref = None
    live_request = _empty_live_request(provider)
    raw_content = None
    content_format = None
    if fixture:
        retrieval_status = "fixture_replay"
        status = "ok"
        raw_hash = _fixture_hash(fixture)
        if isinstance(fixture, dict):
            canonical_candidate_ref = _optional_string(fixture.get("canonical_candidate_ref"))
            record_id = _coalesce_record_id(record_id, fixture)
            raw_content = _optional_string(fixture.get("content"))
            content_format = _optional_string(fixture.get("content_format"))
    elif missing_required:
        retrieval_status = "blocked_missing_secret"
        status = "blocked"
    elif mode == "live":
        live_result = _resolve_live_source_record(
            provider,
            record_id,
            timeout_seconds=_bounded_timeout(arguments.get("timeout_seconds")),
        )
        live_request = live_result["live_request"]
        retrieval_status = str(live_result["retrieval_status"])
        status = str(live_result["status"])
        raw_hash = _optional_string(live_result.get("raw_hash"))
        canonical_candidate_ref = _optional_string(live_result.get("canonical_candidate_ref"))
        raw_content = _optional_string(live_result.get("raw_content"))
        content_format = _optional_string(live_result.get("content_format"))
    elif available:
        retrieval_status = "dry_run_secret_available"
    source_record = {
        "provider_id": provider["provider_id"],
        "record_id": record_id,
        "source_url": _source_url(provider, record_id),
        "license_note": provider["license_note"],
        "auth_requirement": provider["auth_requirement"],
        "retrieval_status": retrieval_status,
        "raw_hash": raw_hash,
        "canonical_candidate_ref": canonical_candidate_ref,
        "content_preview": None,
    }
    source_artifact = build_source_artifact_snapshot(
        arguments,
        provider=provider,
        source_record=source_record,
        raw_content=raw_content,
        raw_hash=raw_hash,
        content_format=content_format,
    )
    if source_artifact["source_artifact_ref"]:
        source_record["source_artifact_ref"] = source_artifact["source_artifact_ref"]
    if source_artifact["snapshot_path"]:
        source_record["source_artifact_snapshot_path"] = source_artifact["snapshot_path"]
    if source_artifact.get("provenance_path"):
        source_record["source_provenance_path"] = source_artifact["provenance_path"]
    if source_artifact["content_hash"]:
        source_record["raw_hash"] = source_artifact["content_hash"]
    if source_artifact["content_format"]:
        source_record["content_format"] = source_artifact["content_format"]
    return {
        "status": status,
        "provider_id": provider["provider_id"],
        "mode": mode,
        "retrieval_status": retrieval_status,
        "source_record": source_record,
        "source_artifact": source_artifact,
        "live_request": live_request,
        "required_secret_env_vars": _required_secret_env_vars(provider),
        "available_secret_env_vars": available,
        "missing_secret_env_vars": missing_required,
        "secret_values_exposed": False,
        "source_quality_boundary": _source_quality_boundary(),
        "conversion_readiness": {
            "source_artifact_ref_required": True,
            "canonical_object_required": True,
            "conversion_receipt_required": True,
            "lineage_required_before_engine_handoff": True,
            "domain_gate_required": True,
        },
        "qualification_boundary": (
            "provider response is source metadata only; it cannot become claim evidence, "
            "final input approval, or a ResearchDecisionPackage substitute"
        ),
        "next_steps": _source_record_next_steps(
            _optional_string(source_record.get("content_format"))
            or _optional_string(source_artifact.get("content_format"))
        ),
        "can_promote_to_claim_evidence": False,
    }


def _source_record_next_steps(content_format: str | None) -> list[JsonDict]:
    if content_format == "xyz":
        return [
            {
                "tool": "structure_build_adsorption_sites",
                "purpose": "将已保存的 XYZ 分子作为吸附物, 放到已有 slab POSCAR 上生成吸附候选 POSCAR",
                "required_arguments": {
                    "adsorbate_path": "source_record.source_artifact_snapshot_path",
                    "slab_path": "已有 slab POSCAR 路径",
                    "output_dir": "项目内新的候选输出目录",
                },
            },
            {
                "tool": "vasp_input_bundle_compile",
                "purpose": "为选中的吸附候选 POSCAR 生成 VASP INCAR、KPOINTS 和 runbook",
                "required_arguments": {
                    "workdir": "项目内新的 VASP 工作目录",
                    "task_family": "adsorption",
                    "poscar_path": "选中的 adsorption candidate.path",
                    "potcar_path": "用户已有的 POTCAR 路径",
                },
            },
        ]
    return [
        {
            "tool": "structure_prepare_canonical_package",
            "purpose": "读取保存的 CIF/POSCAR 并生成 canonical POSCAR、转换回执和结构门禁",
            "required_arguments": {
                "source_record": "source_record",
                "task_family": "bulk|slab|adsorption|...",
            },
        },
        {
            "tool": "structure_build_slab",
            "purpose": "从 canonical POSCAR 构建 slab; 若任务需要表面吸附, 可继续用 structure_build_adsorption_sites",
            "required_arguments": {
                "input_path": "structure_package.canonical_object.canonical_structure_path",
                "output_path": "项目内新的 slab POSCAR 路径",
            },
        },
        {
            "tool": "vasp_input_bundle_compile",
            "purpose": "使用 canonical POSCAR 和现有 POTCAR 生成 INCAR/KPOINTS/runbook",
            "required_arguments": {
                "workdir": "项目内新的 VASP 工作目录",
                "task_family": "所需 VASP 任务类型",
                "poscar_path": "structure_package.canonical_object.canonical_structure_path",
                "potcar_path": "用户已有的 POTCAR 路径",
            },
        },
    ]


def structure_prepare_canonical_package(arguments: JsonDict) -> JsonDict:
    source_record = dict(arguments.get("source_record") or {})
    structure_path = source_structure_path(arguments, source_record)
    family = str(arguments.get("task_family") or "unknown").lower().replace("-", "_")
    prepared = prepare_structure_for_canonical_package(structure_path, source_record)
    # An explicitly supplied local file is already the immutable input snapshot
    # for this handoff.  Keep the same source-artifact/readiness contract used
    # by provider downloads, while allowing users to continue from a POSCAR or
    # CIF they already saved without first fabricating a provider record.
    if not _optional_string(source_record.get("source_artifact_snapshot_path")):
        source_record["source_artifact_snapshot_path"] = str(structure_path)
        source_record["raw_hash"] = file_sha256_ref(structure_path)
        source_record["content_format"] = prepared["source_content_format"]
    canonical_structure_path = Path(str(prepared["canonical_structure_path"])).resolve()
    structure = parse_poscar(canonical_structure_path)
    structure_hash = file_sha256_ref(canonical_structure_path)
    source_artifact_ref = _optional_string(
        source_record.get("source_artifact_ref")
    ) or build_source_artifact_ref(source_record)
    source_artifact = {
        "source_artifact_ref": source_artifact_ref,
        "snapshot_path": _optional_string(source_record.get("source_artifact_snapshot_path")),
        "provenance_path": _optional_string(source_record.get("source_provenance_path")),
        "content_hash": _optional_string(source_record.get("raw_hash")) or structure_hash,
        "content_format": _optional_string(source_record.get("content_format")) or "poscar",
        "provider_id": source_record.get("provider_id"),
        "record_id": source_record.get("record_id"),
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
    }
    canonical_object_id = f"canonical-structure:{structure_hash.removeprefix('sha256:')[:16]}"
    conversion_receipt_id = f"conversion-receipt:{stable_json_hash({'input': source_artifact_ref, 'output': canonical_object_id})[:16]}"
    lineage_ref = f"structure-lineage:{stable_json_hash({'parent': source_artifact_ref, 'output': canonical_object_id, 'family': family})[:16]}"
    gate = structure_scientific_preflight_by_task_family(
        {"task_family": family, "structure_path": str(canonical_structure_path)}
    )
    gate_status = structure_handoff_gate_status(str(gate.get("status")))
    gate_ref = f"structure-gate:{stable_json_hash({'family': family, 'status': gate_status, 'object': canonical_object_id})[:16]}"
    canonical_object = {
        "canonical_object_id": canonical_object_id,
        "source_artifact_ref": source_artifact_ref,
        "representation_kind": "periodic",
        "elements": list(structure["symbols"]),
        "coordinates_ref": f"{canonical_object_id}:coordinates",
        "cell_ref": f"{canonical_object_id}:cell",
        "pbc": [True, True, True],
        "coordinate_basis": str(arguments.get("coordinate_basis") or structure["coordinate_mode"]),
        "charge": arguments.get("charge"),
        "spin_multiplicity": arguments.get("spin_multiplicity"),
        "structure_hash": structure_hash,
        "source_content_format": prepared["source_content_format"],
        "canonical_format": prepared["canonical_format"],
        "canonical_structure_path": str(canonical_structure_path),
        "provenance_summary": {
            "source_provider_id": source_record.get("provider_id"),
            "source_record_id": source_record.get("record_id"),
            "conversion_rule": prepared["conversion_rule"],
            "lineage_ref": lineage_ref,
        },
    }
    conversion_receipt = {
        "conversion_receipt_id": conversion_receipt_id,
        "input_ref": source_artifact_ref,
        "output_ref": canonical_object_id,
        "input_content_hash": source_artifact["content_hash"],
        "output_content_hash": structure_hash,
        "conversion_rule": prepared["conversion_rule"],
        "unit_transformations": [],
        "loss_of_information": False,
        "warnings": list(prepared["warnings"]) + gate.get("preflight", {}).get("warnings", []),
        "tool_backend": prepared["tool_backend"],
        "boundary": "developer-tool handoff receipt only; not a persisted product artifact",
        "canonical_structure_path": str(canonical_structure_path),
    }
    lineage = {
        "lineage_ref": lineage_ref,
        "parent_refs": [source_artifact_ref],
        "operation": prepared["operation"],
        "operation_parameters": {
            "task_family": family,
            "source_content_format": prepared["source_content_format"],
            "canonical_format": prepared["canonical_format"],
        },
        "tool_backend": prepared["tool_backend"],
        "input_hashes": [source_record.get("raw_hash"), structure_hash],
        "output_ref": canonical_object_id,
    }
    task_family_gate = {
        "gate_ref": gate_ref,
        "status": gate_status,
        "task_family": family,
        "blockers": gate.get("preflight", {}).get("problems", []),
        "warnings": gate.get("preflight", {}).get("warnings", []),
        "source_status": gate.get("status"),
        "preflight": gate.get("preflight", {}),
    }
    blockers: list[str] = []
    handoff_manifest = {
        "source_artifact": source_artifact,
        "canonical_object": {
            "canonical_object_id": canonical_object_id,
            "source_artifact_ref": source_artifact_ref,
            "structure_hash": structure_hash,
            "representation_kind": canonical_object["representation_kind"],
        },
        "conversion_receipt": {
            "conversion_receipt_id": conversion_receipt_id,
            "input_ref": source_artifact_ref,
            "output_ref": canonical_object_id,
            "input_content_hash": source_artifact["content_hash"],
            "output_content_hash": structure_hash,
        },
        "lineage": {
            "lineage_ref": lineage_ref,
            "parent_refs": [source_artifact_ref],
            "output_ref": canonical_object_id,
        },
        "task_family_structure_gate": {
            "gate_ref": gate_ref,
            "status": gate_status,
            "task_family": family,
        },
        "domain_readiness": build_structure_domain_readiness(
            source_record=source_record,
            source_artifact=source_artifact,
            prepared=prepared,
            conversion_receipt_id=conversion_receipt_id,
            lineage_ref=lineage_ref,
            gate_status=gate_status,
            gate_ref=gate_ref,
        ),
    }
    domain_readiness = handoff_manifest["domain_readiness"]
    blockers = list(domain_readiness.get("blockers", []))
    package = {
        "structure_package_ref": (
            f"structure-package:{stable_json_hash({'source': source_artifact_ref, 'canonical': canonical_object_id, 'receipt': conversion_receipt_id, 'gate': gate_ref})[:16]}"
        ),
        "source_artifact_ref": source_artifact_ref,
        "canonical_object_ref": canonical_object_id,
        "conversion_receipt_ref": conversion_receipt_id,
        "lineage_ref": lineage_ref,
        "task_family_structure_gate_ref": gate_ref,
        "task_family_structure_gate_status": gate_status,
        "source_artifact": source_artifact,
        "canonical_object": canonical_object,
        "conversion_receipt": conversion_receipt,
        "lineage": lineage,
        "task_family_structure_gate": task_family_gate,
        "domain_readiness": domain_readiness,
        "handoff_manifest_ref": f"structure-handoff-manifest:{stable_json_hash(handoff_manifest)[:16]}",
        "handoff_manifest": handoff_manifest,
        "required_handoff_refs": [
            "source_artifact_ref",
            "canonical_object_ref",
            "conversion_receipt_ref",
            "lineage_ref",
            "task_family_structure_gate_ref",
        ],
        "evidence_ceiling": "developer_tool_structure_handoff_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }
    return structure_boundary(
        {
            "blockers": blockers,
            "structure_package": package,
            "qualification_boundary": (
                "MCP structure package carries handoff refs only; it is not final input approval, "
                "claim evidence, or a persisted product artifact"
            ),
        },
        status="ok" if not blockers else "BLOCK",
        side_effect_level="P0_readonly",
    )


def _provider_for_id(provider_id: str) -> JsonDict:
    for provider in STRUCTURE_PROVIDER_CATALOG:
        if provider["provider_id"] == provider_id:
            return provider
    supported = [provider["provider_id"] for provider in STRUCTURE_PROVIDER_CATALOG]
    raise ValueError(f"unsupported structure provider {provider_id!r}; supported={supported}")


def _provider_catalog_public_row(provider: JsonDict) -> JsonDict:
    available, missing_required = _provider_secret_status(provider)
    return {
        "provider_id": provider["provider_id"],
        "name": provider["name"],
        "kind": provider["kind"],
        "capabilities": list(provider["capabilities"]),
        "official_reference": provider["official_reference"],
        "auth_requirement": provider["auth_requirement"],
        "available_secret_env_vars": available,
        "missing_required_secret_env_vars": missing_required,
        "license_note": provider["license_note"],
        "adapter_status": provider["adapter_status"],
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
        "secret_values_exposed": False,
    }


def _provider_secret_status(provider: JsonDict) -> tuple[list[str], list[str]]:
    auth = provider["auth_requirement"]
    secret_env_vars = [str(name) for name in auth.get("secret_env_vars") or []]
    available = [name for name in secret_env_vars if os.environ.get(name)]
    if auth.get("required"):
        missing_required = [name for name in secret_env_vars if name not in available]
    else:
        missing_required = []
    return available, missing_required


def _required_secret_env_vars(provider: JsonDict) -> list[str]:
    auth = provider["auth_requirement"]
    if not auth.get("required"):
        return []
    return [str(name) for name in auth.get("secret_env_vars") or []]


def _source_quality_boundary() -> JsonDict:
    return {
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "can_promote_to_claim_evidence": False,
        "cannot_replace": [
            "ResearchDecisionPackage",
            "CanonicalStructure",
            "ConversionReceipt",
            "StructureQualityGate",
            "engine_preflight",
            "claim_release_evidence",
        ],
        "allowed_use": [
            "source candidate routing",
            "fixture replay validation",
            "source artifact reference preparation",
        ],
    }


def _resolve_live_source_record(
    provider: JsonDict, record_id: str | None, *, timeout_seconds: int
) -> JsonDict:
    provider_id = str(provider["provider_id"])
    if str(provider.get("adapter_status") or "") == "metadata_only":
        return {
            "status": "blocked",
            "retrieval_status": "blocked_metadata_only_provider",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider),
        }
    if provider_id == "provider.materials-project":
        return _resolve_materials_project_live(provider, record_id, timeout_seconds=timeout_seconds)
    if provider_id == "provider.jarvis":
        return _resolve_jarvis_live(provider, record_id, timeout_seconds=timeout_seconds)
    url = _live_url(provider, record_id)
    if not url:
        return {
            "status": "blocked",
            "retrieval_status": "blocked_no_live_adapter",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider),
        }
    headers = _live_headers(provider)
    fetch = (
        _fetch_live_source(url, timeout_seconds, headers=headers)
        if headers
        else _fetch_live_source(url, timeout_seconds)
    )
    return _live_result_from_fetch(
        fetch,
        url=url,
        adapter=str(fetch.get("adapter") or "http"),
        provider=provider,
        expected_record_id=record_id,
    )


def _resolve_jarvis_live(
    provider: JsonDict, record_id: str | None, *, timeout_seconds: int
) -> JsonDict:
    normalized_record_id = _jarvis_record_id(record_id)
    if normalized_record_id is None:
        return {
            "status": "blocked",
            "retrieval_status": "blocked_invalid_record_id",
            "raw_hash": None,
            "raw_content": None,
            "content_format": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider) | {"url": None},
        }
    url = _jarvis_cif_url(normalized_record_id)
    fetch = _fetch_live_source(url, timeout_seconds)
    return _live_result_from_fetch(
        fetch,
        url=url,
        adapter="jarvis_cif",
        provider=provider,
        expected_record_id=normalized_record_id,
    )


def _resolve_materials_project_live(
    provider: JsonDict, record_id: str | None, *, timeout_seconds: int
) -> JsonDict:
    url = _live_url(provider, record_id)
    api_key = os.environ.get("CHEM_COMPUTE_MATERIALS_PROJECT_API_KEY")
    if not api_key:
        return {
            "status": "blocked",
            "retrieval_status": "blocked_missing_secret",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": _empty_live_request(provider) | {"url": url},
        }
    try:
        from mp_api.client import MPRester
    except Exception:
        rest = _fetch_live_source(
            _materials_project_rest_url(record_id),
            timeout_seconds,
            headers={"X-API-KEY": api_key},
        )
        return _live_result_from_fetch(
            rest,
            url=url,
            adapter="materials_project_rest",
            provider=provider,
            expected_record_id=record_id or "mp-149",
        )
    try:
        with MPRester(api_key=api_key) as mpr:
            docs = mpr.materials.summary.search(
                material_ids=[record_id or "mp-149"],
                fields=["material_id", "formula_pretty", "structure"],
            )
        payload = [
            {
                "material_id": str(doc.material_id),
                "formula_pretty": getattr(doc, "formula_pretty", None),
                "structure": doc.structure.as_dict() if getattr(doc, "structure", None) else None,
            }
            for doc in docs
        ]
        if not payload:
            return {
                "status": "review",
                "retrieval_status": "live_empty",
                "raw_hash": None,
                "canonical_candidate_ref": None,
                "live_request": {
                    "network_call_performed": True,
                    "url": url,
                    "response_status_code": 200,
                    "content_type": "application/json",
                    "content_length": 0,
                    "bytes_hashed": 0,
                    "adapter": "materials_project_mp_api",
                    "error_type": None,
                    "error_message": None,
                    "secret_values_exposed": False,
                },
            }
        requested_id = record_id or "mp-149"
        matching_docs = [doc for doc in docs if str(doc.material_id) == requested_id]
        if not matching_docs:
            raise ValueError(
                f"Materials Project response did not match requested record {requested_id}"
            )
        structure = next(
            (doc.structure for doc in matching_docs if getattr(doc, "structure", None)), None
        )
        if structure is None:
            raise ValueError("Materials Project response did not include a structure")
        raw_content = structure_to_cif(structure)
        raw = raw_content.encode("utf-8")
        return {
            "status": "ok",
            "retrieval_status": "live_retrieved",
            "raw_hash": "sha256:" + hashlib.sha256(raw).hexdigest(),
            "raw_content": raw_content,
            "content_format": "cif",
            "canonical_candidate_ref": None,
            "live_request": {
                "network_call_performed": True,
                "url": url,
                "response_status_code": 200,
                "content_type": "application/json",
                "content_length": len(raw),
                "bytes_hashed": len(raw),
                "adapter": "materials_project_mp_api",
                "error_type": None,
                "error_message": None,
                "secret_values_exposed": False,
            },
        }
    except Exception as exc:
        return {
            "status": "review",
            "retrieval_status": "live_failed",
            "raw_hash": None,
            "canonical_candidate_ref": None,
            "live_request": {
                "network_call_performed": True,
                "url": url,
                "response_status_code": None,
                "content_type": None,
                "content_length": None,
                "bytes_hashed": None,
                "adapter": "materials_project_mp_api",
                "error_type": type(exc).__name__,
                "error_message": _redact_configured_secrets(str(exc), provider=provider)[:240],
                "secret_values_exposed": False,
            },
        }


def _live_result_from_fetch(
    fetch: JsonDict,
    *,
    url: str | None,
    adapter: str,
    provider: JsonDict | None = None,
    expected_record_id: str | None = None,
) -> JsonDict:
    response_status = int(fetch.get("status_code") or 0)
    ok = 200 <= response_status < 300
    raw_content, content_format = _live_structure_content(
        provider, fetch, expected_record_id=expected_record_id
    )
    mp_structure_missing = bool(
        ok
        and provider
        and provider.get("provider_id") == "provider.materials-project"
        and raw_content is None
    )
    pubchem_structure_missing = bool(
        ok
        and provider
        and provider.get("provider_id") == "provider.pubchem"
        and raw_content is None
    )
    structure_missing = mp_structure_missing or pubchem_structure_missing
    content_hash = (
        "sha256:" + hashlib.sha256(raw_content.encode("utf-8")).hexdigest()
        if raw_content is not None
        else None
        if mp_structure_missing
        else _live_fetch_hash(fetch)
    )
    return {
        "status": "ok" if ok and not structure_missing else "review",
        "retrieval_status": "live_retrieved" if ok and not structure_missing else "live_failed",
        "raw_hash": content_hash,
        "raw_content": raw_content,
        "content_format": content_format,
        "canonical_candidate_ref": None,
        "live_request": {
            "network_call_performed": True,
            "url": url,
            "response_status_code": response_status,
            "content_type": fetch.get("content_type"),
            "content_length": fetch.get("content_length"),
            "bytes_hashed": fetch.get("bytes_hashed"),
            "adapter": adapter,
            "error_type": ("ValueError" if structure_missing else fetch.get("error_type")),
            "error_message": (
                "Materials Project response did not match the requested material_id "
                "or did not include its structure"
                if mp_structure_missing
                else "PubChem response did not match the requested CID or include 3D coordinates"
                if pubchem_structure_missing
                else _redact_configured_secrets(
                    str(fetch.get("error_message") or ""), provider=provider
                )
                or None
            ),
            "secret_values_exposed": False,
        },
    }


def _live_fetch_hash(fetch: JsonDict) -> str | None:
    raw_hash = _optional_string(fetch.get("raw_hash"))
    if raw_hash:
        return raw_hash
    if "content" not in fetch and "raw_content" not in fetch:
        return None
    content = fetch.get("content", fetch.get("raw_content"))
    if content is None:
        return None
    raw = content if isinstance(content, bytes) else str(content or "").encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def _live_structure_content(
    provider: JsonDict | None,
    fetch: JsonDict,
    *,
    expected_record_id: str | None = None,
) -> tuple[str | None, str | None]:
    """Return a provider response in a format the local structure handoff can read."""
    raw_content = _optional_string(fetch.get("raw_content", fetch.get("content")))
    if raw_content is None:
        return None, None
    if provider and provider.get("provider_id") == "provider.materials-project":
        try:
            payload = json.loads(raw_content)
        except json.JSONDecodeError:
            return None, None
        structure_data = _materials_project_structure_data(
            payload, expected_record_id=expected_record_id
        )
        if structure_data is None:
            return None, None
        try:
            from pymatgen.core import Structure

            return structure_to_cif(Structure.from_dict(structure_data)), "cif"
        except Exception:
            return None, None
    if provider and provider.get("provider_id") == "provider.pubchem":
        try:
            return pubchem_json_to_xyz(raw_content, expected_cid=expected_record_id), "xyz"
        except (KeyError, TypeError, ValueError, IndexError):
            return None, None
    return raw_content, infer_source_content_format(provider or {}, fetch)


def _materials_project_structure_data(
    payload: object, *, expected_record_id: str | None = None
) -> dict[str, object] | None:
    candidates: list[object] = []
    if isinstance(payload, dict):
        data = payload.get("data")
        candidates.extend(data if isinstance(data, list) else [data])
        candidates.append(payload)
    elif isinstance(payload, list):
        candidates.extend(payload)
    for item in candidates:
        if isinstance(item, dict):
            if expected_record_id and str(item.get("material_id") or "") != expected_record_id:
                continue
            structure = item.get("structure")
            if isinstance(structure, dict):
                return structure
    return None


def pubchem_json_to_xyz(raw_content: str, *, expected_cid: str | None) -> str:
    """Convert the requested PubChem 3D record conformer to an adsorbate XYZ file."""
    payload = json.loads(raw_content)
    compounds = payload.get("PC_Compounds") if isinstance(payload, dict) else None
    if not isinstance(compounds, list):
        raise ValueError("PubChem response has no compound record list")
    for compound in compounds:
        if not isinstance(compound, dict):
            continue
        cid = str(((compound.get("id") or {}).get("id") or {}).get("cid") or "")
        if expected_cid and cid != str(expected_cid):
            continue
        atomic_numbers = (compound.get("atoms") or {}).get("element")
        coordinate_sets = compound.get("coords")
        if not isinstance(atomic_numbers, list) or not isinstance(coordinate_sets, list):
            continue
        selected = next(
            (
                coords
                for coords in coordinate_sets
                if any(
                    "3d" in str(item.get("text") or "").lower()
                    for item in coords.get("type", [])
                    if isinstance(item, dict)
                )
            ),
            coordinate_sets[0] if coordinate_sets else None,
        )
        conformers = selected.get("conformers") if isinstance(selected, dict) else None
        if not isinstance(conformers, list) or not conformers:
            continue
        conformer = conformers[0]
        axes = [conformer.get(axis) for axis in ("x", "y", "z")]
        if any(not isinstance(axis, list) for axis in axes):
            continue
        if any(len(axis) != len(atomic_numbers) for axis in axes):
            continue
        from pymatgen.core import Element

        symbols = [Element.from_Z(int(number)).symbol for number in atomic_numbers]
        lines = [str(len(symbols)), f"PubChem CID {cid} 3D conformer"]
        lines.extend(
            f"{symbol} {float(x):.10f} {float(y):.10f} {float(z):.10f}"
            for symbol, x, y, z in zip(symbols, *axes, strict=True)
        )
        return "\n".join(lines) + "\n"
    raise ValueError("PubChem response did not match requested CID or include 3D coordinates")


def _redact_configured_secrets(value: str, *, provider: JsonDict | None) -> str:
    redacted = value
    if provider is None:
        return redacted
    for name in provider.get("auth_requirement", {}).get("secret_env_vars") or []:
        secret = os.environ.get(str(name))
        if secret:
            redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


def structure_to_cif(structure: object) -> str:
    try:
        from pymatgen.io.cif import CifWriter

        return str(CifWriter(structure))
    except Exception as exc:
        raise ValueError(f"failed to serialize provider structure as CIF: {exc}") from exc


def infer_source_content_format(provider: JsonDict, fetch: JsonDict) -> str | None:
    content_type = str(fetch.get("content_type") or "").lower()
    url = str(fetch.get("url") or provider.get("live_url_template") or "").lower()
    provider_id = str(provider.get("provider_id") or "")
    if "cif" in content_type or url.endswith(".cif"):
        return "cif"
    if provider_id in {"provider.cod", "provider.jarvis"}:
        return "cif"
    if provider_id == "provider.nomad":
        if "cif" in content_type:
            return "cif"
        if "xyz" in content_type:
            return "xyz"
        # NOMAD may label the streamed structure as octet-stream.  The
        # format query is still an authoritative part of this adapter's
        # request contract.
        if "format=cif" in url:
            return "cif"
        if "format=xyz" in url:
            return "xyz"
    if "json" in content_type:
        return "json"
    return None


def _fetch_live_source(
    url: str, timeout_seconds: int, headers: dict[str, str] | None = None
) -> JsonDict:
    request_headers = {"User-Agent": LIVE_SOURCE_USER_AGENT}
    request_headers.update(headers or {})
    request = urllib.request.Request(url, headers=request_headers)
    try:
        with urllib.request.urlopen(
            request, timeout=timeout_seconds, context=_ssl_context()
        ) as response:
            content = response.read(LIVE_SOURCE_MAX_BYTES + 1)
            truncated = len(content) > LIVE_SOURCE_MAX_BYTES
            if truncated:
                content = content[:LIVE_SOURCE_MAX_BYTES]
            return {
                "status_code": response.status,
                "content_type": response.headers.get("Content-Type"),
                "content_length": int(response.headers.get("Content-Length") or len(content)),
                "bytes_hashed": len(content),
                "raw_hash": "sha256:" + hashlib.sha256(content).hexdigest(),
                "raw_content": content.decode("utf-8", errors="replace"),
                "adapter": "http",
                "truncated": truncated,
                "error_type": None,
                "error_message": None,
            }
    except urllib.error.HTTPError as exc:
        body = exc.read(512) if exc.fp else b""
        return {
            "status_code": exc.code,
            "content_type": exc.headers.get("Content-Type") if exc.headers else None,
            "content_length": len(body),
            "bytes_hashed": len(body),
            "raw_hash": "sha256:" + hashlib.sha256(body).hexdigest() if body else None,
            "raw_content": body.decode("utf-8", errors="replace") if body else None,
            "adapter": "http",
            "truncated": False,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:240],
        }
    except Exception as exc:
        return {
            "status_code": None,
            "content_type": None,
            "content_length": None,
            "bytes_hashed": None,
            "raw_hash": None,
            "raw_content": None,
            "adapter": "http",
            "truncated": False,
            "error_type": type(exc).__name__,
            "error_message": str(exc)[:240],
        }


def _ssl_context() -> ssl.SSLContext:
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


def _live_headers(provider: JsonDict) -> dict[str, str]:
    provider_id = str(provider["provider_id"])
    if provider_id == "provider.nomad":
        headers = {"Accept": "chemical/x-cif"}
        token = os.environ.get("CHEM_COMPUTE_NOMAD_ACCESS_TOKEN")
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers
    return {}


def _live_url(provider: JsonDict, record_id: str | None) -> str | None:
    if str(provider.get("provider_id") or "") == "provider.jarvis":
        normalized_record_id = _jarvis_record_id(record_id)
        return _jarvis_cif_url(normalized_record_id) if normalized_record_id else None
    template = str(provider.get("live_url_template") or "")
    if not template:
        return None
    if "{record_slug}" in template:
        return template.format(record_slug=_record_slug(record_id))
    if "{record_id}" in template:
        return template.format(record_id=record_id or _default_record_id(provider))
    return template


def _jarvis_record_id(record_id: str | None) -> str | None:
    """Validate a JARVIS public record identifier before putting it in a URL."""
    value = _optional_string(record_id)
    if value is None or re.fullmatch(r"JVASP-\d+", value, flags=re.IGNORECASE) is None:
        return None
    return "JVASP-" + value.split("-", 1)[1]


def _jarvis_cif_url(record_id: str) -> str:
    return f"https://www.ctcms.nist.gov/~knc6/jsmol/VASP-FIGS/{record_id}/{record_id}_prem.cif"


def _materials_project_rest_url(record_id: str | None) -> str:
    material_id = record_id or "mp-149"
    return (
        "https://api.materialsproject.org/materials/summary/"
        f"?material_ids={material_id}&fields=material_id,formula_pretty,structure"
    )


def _default_record_id(provider: JsonDict) -> str:
    defaults = {
        "provider.materials-project": "mp-149",
        "provider.cod": "9008467",
        "provider.pubchem": "2244",
        "provider.rcsb-pdb": "1CRN",
    }
    return defaults.get(str(provider["provider_id"]), "")


def _bounded_timeout(value: object) -> int:
    try:
        timeout = int(value)
    except (TypeError, ValueError):
        timeout = 30
    return max(1, min(timeout, 120))


def _empty_live_request(provider: JsonDict) -> JsonDict:
    return {
        "network_call_performed": False,
        "url": _live_url(provider, None),
        "response_status_code": None,
        "content_type": None,
        "content_length": None,
        "bytes_hashed": None,
        "adapter": None,
        "error_type": None,
        "error_message": None,
        "secret_values_exposed": False,
    }


def _source_url(provider: JsonDict, record_id: str | None) -> str | None:
    if str(provider.get("provider_id") or "") == "provider.jarvis":
        normalized_record_id = _jarvis_record_id(record_id)
        if normalized_record_id is None:
            return None
        return f"https://www.ctcms.nist.gov/~knc6/jsmol/{normalized_record_id}.html"
    template = str(provider.get("source_url_template") or "")
    if not template:
        return None
    if "{record_slug}" in template:
        return template.format(record_slug=_record_slug(record_id))
    if "{record_id}" in template:
        return template.format(record_id=record_id or "")
    return template


def _record_slug(record_id: str | None) -> str:
    text = str(record_id or "").strip()
    if text.lower().startswith("cod-"):
        return text[4:]
    return text


def _coalesce_record_id(record_id: object, fixture: object) -> str | None:
    value = _optional_string(record_id)
    if isinstance(fixture, dict):
        value = _optional_string(fixture.get("record_id")) or value
    return value


def _optional_string(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _fixture_hash(fixture: object) -> str:
    if isinstance(fixture, dict) and "raw_hash" in fixture:
        raw_hash = _optional_string(fixture.get("raw_hash"))
        if raw_hash:
            return raw_hash
    if isinstance(fixture, dict) and "content" in fixture:
        raw = str(fixture.get("content") or "").encode("utf-8")
    else:
        raw = json.dumps(fixture, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def build_source_artifact_snapshot(
    arguments: JsonDict,
    *,
    provider: JsonDict,
    source_record: JsonDict,
    raw_content: str | None,
    raw_hash: str | None,
    content_format: str | None,
) -> JsonDict:
    source_artifact_ref = build_source_artifact_ref(source_record)
    artifact = {
        "status": "not_written",
        "source_artifact_ref": source_artifact_ref,
        "provider_id": provider["provider_id"],
        "record_id": source_record.get("record_id"),
        "snapshot_path": None,
        "content_hash": raw_hash,
        "content_format": content_format,
        "byte_size": len(raw_content.encode("utf-8")) if raw_content is not None else None,
        "media_type": source_artifact_media_type(content_format),
        "side_effect_level": "P0_readonly",
        "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        "qualification_boundary": (
            "Source artifact snapshots are local MCP handoff files only; they are not "
            "registered product artifacts, canonical structures, final inputs, or claim evidence"
        ),
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
        "provenance_path": None,
    }
    if not arguments.get("write_source_artifact"):
        return artifact
    if raw_content is None:
        artifact["status"] = "blocked_no_raw_content"
        artifact["blockers"] = ["source_artifact_content_unavailable"]
        return artifact
    artifact_dir_arg = _optional_string(arguments.get("source_artifact_dir"))
    project_root = _optional_string(arguments.get("project_root")) or _optional_string(
        os.environ.get("CHEM_COMPUTE_PROJECT_ROOT")
    )
    artifact_dir = (
        Path(artifact_dir_arg).resolve()
        if artifact_dir_arg
        else (Path(project_root).resolve() / "structures" / "sources")
        if project_root
        else Path(tempfile.mkdtemp(prefix="chem_structure_source_artifacts_")).resolve()
    )
    artifact_dir.mkdir(parents=True, exist_ok=True)
    suffix = source_artifact_suffix(content_format)
    safe_record = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(source_record.get("record_id") or "record"))
    snapshot_path = (
        artifact_dir
        / f"{source_artifact_ref.removeprefix('source-artifact:')}_{safe_record}{suffix}"
    )
    snapshot_reused = write_text_lf_or_reuse(snapshot_path, raw_content)
    content_hash = file_sha256_ref(snapshot_path)
    provenance_path = snapshot_path.with_name(snapshot_path.name + ".source.json")
    provenance = {
        "provider_id": provider["provider_id"],
        "record_id": source_record.get("record_id"),
        "source_url": source_record.get("source_url"),
        "retrieval_status": source_record.get("retrieval_status"),
        "content_format": content_format,
        "content_hash": content_hash,
        "snapshot_path": str(snapshot_path),
        "secret_values_exposed": False,
    }
    provenance_reused = write_new_text_or_reuse(
        provenance_path,
        json.dumps(provenance, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
    )
    artifact.update(
        {
            "status": "reused" if snapshot_reused and provenance_reused else "written",
            "snapshot_path": str(snapshot_path),
            "provenance_path": str(provenance_path),
            "content_hash": content_hash,
            "byte_size": snapshot_path.stat().st_size,
            "side_effect_level": "P2_local_file_write",
            "reused_existing": snapshot_reused and provenance_reused,
        }
    )
    return artifact


def source_artifact_media_type(content_format: str | None) -> str:
    normalized = (content_format or "").strip().lower()
    if normalized in {"poscar", "vasp", "contcar"}:
        return "text/plain; format=vasp-poscar"
    if normalized == "cif":
        return "chemical/x-cif"
    if normalized == "xyz":
        return "chemical/x-xyz"
    return "application/octet-stream" if not normalized else f"text/plain; format={normalized}"


def source_artifact_suffix(content_format: str | None) -> str:
    normalized = (content_format or "").strip().lower()
    if normalized in {"poscar", "vasp"}:
        return ".vasp"
    if normalized == "contcar":
        return ".CONTCAR"
    if normalized in {"cif", "xyz", "json"}:
        return f".{normalized}"
    return ".source"


def write_text_lf(path: Path, text: str) -> None:
    write_new_text(path, text.replace("\r\n", "\n").replace("\r", "\n"), encoding="utf-8")


def write_text_lf_or_reuse(path: Path, text: str) -> bool:
    """Create a text snapshot, or reuse it when the exact bytes already exist."""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    return write_new_text_or_reuse(path, normalized)


def write_new_text_or_reuse(path: Path, text: str, *, encoding: str = "utf-8") -> bool:
    if path.is_symlink():
        raise FileExistsError(f"existing structure artifact is a symlink: {path}")
    if path.exists():
        if not path.is_file() or path.read_text(encoding=encoding) != text:
            raise FileExistsError(f"existing structure artifact conflicts: {path}")
        return True
    write_new_text(path, text, encoding=encoding)
    return False


def source_structure_path(arguments: JsonDict, source_record: JsonDict) -> Path:
    explicit_path = _optional_string(arguments.get("structure_path"))
    if explicit_path:
        return Path(explicit_path).resolve()
    snapshot_path = _optional_string(source_record.get("source_artifact_snapshot_path"))
    if snapshot_path:
        return Path(snapshot_path).resolve()
    raise ValueError("structure_path or source_record.source_artifact_snapshot_path is required")


def prepare_structure_for_canonical_package(
    structure_path: Path, source_record: JsonDict
) -> JsonDict:
    source_format = normalize_source_structure_format(
        _optional_string(source_record.get("content_format")), structure_path
    )
    if not structure_path.exists():
        raise ValueError(f"structure source file does not exist: {structure_path}")
    if source_format in {"poscar", "vasp", "contcar"}:
        return {
            "canonical_structure_path": str(structure_path.resolve()),
            "source_content_format": source_format,
            "canonical_format": "poscar",
            "conversion_rule": "poscar_to_canonical_structure",
            "operation": "canonicalize_poscar_for_task_family",
            "tool_backend": "chem-structure.poscar-parser",
            "warnings": [],
            "blockers": [],
        }
    if source_format == "cif":
        return canonicalize_cif_source_artifact(structure_path)
    raise ValueError(
        "unsupported structure source format for canonical package: "
        f"{source_format}; supported formats are poscar, vasp, contcar, cif"
    )


def normalize_source_structure_format(content_format: str | None, path: Path) -> str:
    normalized = (content_format or "").strip().lower()
    if normalized in {"poscar", "vasp", "contcar", "cif"}:
        return normalized
    suffix = path.suffix.lower()
    if suffix == ".cif":
        return "cif"
    if suffix in {".vasp", ".poscar"}:
        return "poscar"
    if path.name.upper() == "CONTCAR":
        return "contcar"
    return "poscar"


def canonicalize_cif_source_artifact(cif_path: Path) -> JsonDict:
    output_path = cif_path.with_name(f"{cif_path.stem}.canonical.vasp")
    if output_path.exists() and output_path.stat().st_mtime_ns >= cif_path.stat().st_mtime_ns:
        return {
            "canonical_structure_path": str(output_path.resolve()),
            "source_content_format": "cif",
            "canonical_format": "poscar",
            "conversion_rule": "cif_to_canonical_structure",
            "operation": "canonicalize_cif_for_task_family",
            "tool_backend": "pymatgen",
            "warnings": ["reused_existing_canonical_poscar_handoff"],
            "blockers": [],
        }
    try:
        from pymatgen.core import Structure
        from pymatgen.io.vasp import Poscar
    except Exception as exc:  # pragma: no cover - depends on optional runtime.
        raise ValueError("pymatgen is required to canonicalize CIF source artifacts") from exc
    try:
        pmg_structure = Structure.from_file(str(cif_path))
    except Exception as exc:
        raise ValueError(f"failed to parse CIF source artifact: {exc}") from exc
    try:
        Poscar(pmg_structure, sort_structure=False).write_file(str(output_path))
    except Exception as exc:
        raise ValueError(f"failed to write canonical POSCAR from CIF: {exc}") from exc
    return {
        "canonical_structure_path": str(output_path.resolve()),
        "source_content_format": "cif",
        "canonical_format": "poscar",
        "conversion_rule": "cif_to_canonical_structure",
        "operation": "canonicalize_cif_for_task_family",
        "tool_backend": "pymatgen",
        "warnings": [],
        "blockers": [],
    }


def build_structure_domain_readiness(
    *,
    source_record: JsonDict,
    source_artifact: JsonDict,
    prepared: JsonDict,
    conversion_receipt_id: str,
    lineage_ref: str,
    gate_status: str,
    gate_ref: str,
) -> JsonDict:
    blockers: list[str] = []
    source_artifact_ref = _optional_string(source_artifact.get("source_artifact_ref"))
    if not source_artifact_ref:
        blockers.append("missing_source_artifact_ref")
    if not _optional_string(source_artifact.get("content_hash")):
        blockers.append("missing_source_content_hash")
    if not _optional_string(source_artifact.get("content_format")):
        blockers.append("missing_source_content_format")
    if _optional_string(source_artifact.get("snapshot_path")) is None:
        blockers.append("missing_source_artifact_snapshot_path")
    if not _optional_string(prepared.get("canonical_structure_path")):
        blockers.append("missing_canonical_structure_path")
    if not _optional_string(prepared.get("conversion_rule")):
        blockers.append("missing_conversion_rule")
    if not conversion_receipt_id:
        blockers.append("missing_conversion_receipt_ref")
    if not lineage_ref:
        blockers.append("missing_lineage_ref")
    if gate_status != "PASS":
        blockers.append("task_family_structure_gate_failed")
    status = "PASS" if not blockers else "BLOCK"
    return {
        "status": status,
        "blockers": blockers,
        "source_quality": {
            "status": (
                "PASS"
                if source_artifact_ref and not source_record.get("secret_values_exposed")
                else "BLOCK"
            ),
            "source_artifact_ref": source_artifact_ref,
            "content_hash": source_artifact.get("content_hash"),
            "content_format": source_artifact.get("content_format"),
            "evidence_ceiling": SOURCE_METADATA_EVIDENCE_CEILING,
        },
        "canonicalization": {
            "status": (
                "PASS" if _optional_string(prepared.get("canonical_structure_path")) else "BLOCK"
            ),
            "canonical_structure_path": prepared.get("canonical_structure_path"),
            "source_content_format": prepared.get("source_content_format"),
            "canonical_format": prepared.get("canonical_format"),
            "tool_backend": prepared.get("tool_backend"),
        },
        "conversion_receipt": {
            "status": (
                "PASS"
                if conversion_receipt_id and _optional_string(prepared.get("conversion_rule"))
                else "BLOCK"
            ),
            "conversion_receipt_id": conversion_receipt_id,
            "conversion_rule": prepared.get("conversion_rule"),
        },
        "lineage": {
            "status": "PASS" if lineage_ref and source_artifact_ref else "BLOCK",
            "lineage_ref": lineage_ref,
            "parent_ref": source_artifact_ref,
        },
        "task_family_structure_gate": {
            "status": gate_status,
            "gate_ref": gate_ref,
        },
        "evidence_ceiling": "developer_tool_structure_readiness_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def stable_json_hash(payload: object) -> str:
    raw = json.dumps(payload, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def file_sha256_ref(path: Path) -> str:
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def build_source_artifact_ref(source_record: JsonDict) -> str:
    raw_hash = _optional_string(source_record.get("raw_hash"))
    if raw_hash and raw_hash.startswith("sha256:"):
        return f"source-artifact:{raw_hash.removeprefix('sha256:')[:16]}"
    return f"source-artifact:{stable_json_hash(source_record)[:16]}"


def structure_handoff_gate_status(status: str) -> str:
    normalized = status.strip().lower()
    if normalized == "ok":
        return "PASS"
    if normalized in {"review", "warn", "warning"}:
        return "REVIEW"
    return "BLOCK"


def structure_python_probe(arguments: JsonDict) -> JsonDict:
    result = run_process(
        command=[MAIN_PYTHON, "-c", PYTHON_SNIPPET],
        workdir=tempfile.gettempdir(),
        timeout_seconds=int(arguments.get("timeout_seconds") or 60),
        tool_id="python-structure-probe",
        env_id="main-python",
        side_effect_level="P1_local_process",
        qualification_boundary="structure library import probe only",
    )
    if result["status"] == "completed":
        result["libraries"] = json.loads(result["stdout"])
    return result


_ASE_EXCLUSIVE_WRITE = """
import os, tempfile
from pathlib import Path
from ase.io import write as _ase_write
def write(filename, atoms, **kwargs):
    destination = Path(filename).absolute()
    if destination.exists() or destination.is_symlink():
        raise FileExistsError(str(destination))
    with tempfile.TemporaryDirectory(prefix=".ase-new-", dir=destination.parent) as staging:
        staged = Path(staging) / destination.name
        _ase_write(str(staged), atoms, **kwargs)
        os.link(staged, destination)
"""


def structure_convert_with_ase(arguments: JsonDict) -> JsonDict:
    if arguments.get("append_input_paths") and "frame" in arguments:
        raise ValueError("trajectory_append_and_single_frame_are_mutually_exclusive")
    code = (
        _ASE_EXCLUSIVE_WRITE
        + """
from ase.io import iread, read
import sys
input_path, output_path, input_format, output_format, frame = sys.argv[1:6]
append_paths = sys.argv[6:]
if append_paths:
    atoms = []
    identity = None
    for source in [input_path, *append_paths]:
        for snapshot in iread(source, index=":", format=input_format or None):
            signature = (tuple(snapshot.numbers), tuple(snapshot.pbc))
            if identity is not None and identity != signature:
                raise ValueError("trajectory_atoms_or_periodicity_changed")
            identity = signature
            atoms.append(snapshot)
            if len(atoms) > 10000:
                raise ValueError("trajectory_frame_limit_exceeded")
    if not atoms:
        raise ValueError("trajectory_has_no_frames")
else:
    atoms = read(input_path, format=input_format or None, index=int(frame) if frame else None)
write(output_path, atoms, format=output_format or None)
print(f"converted {len(atoms)} frames" if append_paths else f"converted {len(atoms)} atoms")
"""
    )
    input_format = str(arguments.get("input_format") or "")
    output_format = str(arguments.get("output_format") or "")
    workdir = str(Path(str(arguments["output_path"])).absolute().parent)
    return run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(arguments["input_path"]),
            str(arguments["output_path"]),
            input_format,
            output_format,
            str(arguments["frame"]) if "frame" in arguments else "",
            *arguments.get("append_input_paths", []),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        workdir=workdir,
        tool_id="ase-convert",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="ASE conversion result only",
    )


def structure_build_bulk_with_ase(arguments: JsonDict) -> JsonDict:
    code = (
        _ASE_EXCLUSIVE_WRITE
        + """
from ase.build import bulk
import sys
symbol, crystalstructure, a_text, output_path, output_format = sys.argv[1:6]
atoms = bulk(symbol, crystalstructure or "fcc", a=float(a_text) if a_text else None)
write(output_path, atoms, format=output_format or None)
print(f"built {symbol} {crystalstructure or 'fcc'} atoms={len(atoms)}")
"""
    )
    workdir = str(Path(str(arguments["output_path"])).absolute().parent)
    return run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(arguments["symbol"]),
            str(arguments.get("crystalstructure") or "fcc"),
            str(arguments.get("a") or ""),
            str(arguments["output_path"]),
            str(arguments.get("output_format") or ""),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])],
        workdir=workdir,
        tool_id="ase-build-bulk",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="ASE structure generation result only",
    )


def structure_run_atomsk(arguments: JsonDict) -> JsonDict:
    return run_process(
        command=[
            local_command_path("atomsk"),
            *[str(arg) for arg in arguments.get("args") or ["--help"]],
        ],
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="atomsk",
        env_id="windows-wrapper",
        side_effect_level="P2_local_science_tool",
        qualification_boundary="atomsk command result only",
    )


def structure_run_packmol(arguments: JsonDict) -> JsonDict:
    args = [str(arg) for arg in arguments.get("args") or []]
    stdin_path = None
    if len(args) == 2 and args[0] in {"-i", "--input"}:
        stdin_path = args[1]
        args = []
    return run_process(
        command=[packmol_binary_path(), *args],
        workdir=arguments.get("workdir"),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(path) for path in arguments.get("expected_outputs") or []],
        tool_id="packmol",
        env_id="windows-wrapper",
        side_effect_level="P2_local_science_tool",
        stdin_text=arguments.get("stdin_text"),
        stdin_path=stdin_path,
        qualification_boundary="packmol command result only",
    )


def packmol_binary_path() -> str:
    try:
        from packmol.cli import get_binary_path

        return str(get_binary_path())
    except (ImportError, FileNotFoundError):
        return local_command_path("packmol")


def structure_adsorption_preflight(arguments: JsonDict) -> JsonDict:
    structure_path = Path(str(arguments["structure_path"])).resolve()
    source = None
    try:
        source = structure_path.read_bytes()
        structure = _parse_poscar_bytes(source)
    except (OSError, ValueError) as exc:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "source_poscar_sha256": hashlib.sha256(source).hexdigest() if source is not None else None,
            "problems": [str(exc)],
            "warnings": [],
            "can_promote_to_success": False,
        }
    atom_count = len(structure["cartesian"])
    selective_policy = arguments.get("selective_dynamics_policy")
    normalized_policy = None
    if selective_policy is not None:
        normalized_policy, _policy_errors = normalize_selective_dynamics_policy(
            selective_policy, atom_count
        )
    policy_groups = (normalized_policy or {}).get("groups") or []
    policy_adsorbate_indices = [
        index
        for group in policy_groups
        if group["role"] == "adsorbate"
        for index in group["indices"]
    ]
    policy_slab_indices = [
        index
        for group in policy_groups
        if group["role"] != "adsorbate"
        for index in group["indices"]
    ]
    adsorbate_indices = [
        int(index)
        for index in (arguments.get("adsorbate_indices") or policy_adsorbate_indices)
    ]
    slab_indices = [
        int(index)
        for index in (arguments.get("slab_indices") or policy_slab_indices)
    ]
    min_height = float(arguments.get("min_adsorbate_height") or 0.8)
    min_adsorbate_slab = float(arguments.get("min_adsorbate_slab_distance") or 0.8)
    min_lateral = float(arguments.get("min_lateral_image_distance") or 6.0)
    min_vacuum = float(arguments.get("min_vacuum_thickness") or 12.0)
    require_selective = bool(arguments.get("require_selective_dynamics") or False)
    fixed_layer_indices = [int(index) for index in arguments.get("fixed_layer_indices") or []]
    problems: list[str] = []
    warnings: list[str] = []
    review_reasons: list[str] = []
    if len(adsorbate_indices) != len(set(adsorbate_indices)):
        problems.append("adsorbate_indices_duplicate")
    if len(slab_indices) != len(set(slab_indices)):
        problems.append("slab_indices_duplicate")
    if len(fixed_layer_indices) != len(set(fixed_layer_indices)):
        problems.append("fixed_layer_indices_duplicate")
    bad_indices = [
        index
        for index in adsorbate_indices + slab_indices + fixed_layer_indices
        if index < 0 or index >= atom_count
    ]
    if bad_indices:
        problems.append("atom_index_out_of_range")
    adsorbate_set = set(adsorbate_indices)
    slab_set = set(slab_indices)
    if adsorbate_set & slab_set:
        problems.append("adsorbate_slab_index_overlap")
    if not adsorbate_indices:
        review_reasons.append("adsorbate_indices_required_for_geometry_diagnostics")
    if not slab_indices:
        review_reasons.append("slab_indices_required_for_geometry_diagnostics")
    if problems:
        return {
            "status": "invalid",
            "structure_path": str(structure_path),
            "source_poscar_sha256": structure["source_poscar_sha256"],
            "problems": problems,
            "warnings": warnings,
            "atom_count": atom_count,
        }
    groups_available = bool(adsorbate_indices and slab_indices)
    unassigned_indices = (
        sorted(set(range(atom_count)) - adsorbate_set - slab_set) if groups_available else []
    )
    if groups_available and unassigned_indices:
        problems.append("atom_group_partition_incomplete")
    fixed_layer_set = set(fixed_layer_indices)
    if fixed_layer_set and groups_available and not fixed_layer_set.issubset(slab_set):
        problems.append("fixed_layer_indices_outside_slab")
    height_summary = (
        adsorption_height_summary(structure, adsorbate_indices, slab_indices)
        if groups_available
        else {"min_height_above_slab": None, "max_slab_z": None, "min_adsorbate_z": None}
    )
    if (
        height_summary["min_height_above_slab"] is not None
        and height_summary["min_height_above_slab"] < min_height
    ):
        problems.append("adsorbate_too_close_to_slab")
    nearest_distance = (
        nearest_adsorbate_slab_distance(structure, adsorbate_indices, slab_indices)
        if groups_available
        else None
    )
    if nearest_distance is not None and nearest_distance < min_adsorbate_slab:
        problems.append("adsorbate_slab_distance_too_short")
    lateral_distance = (
        min_lateral_image_distance(structure, adsorbate_indices) if adsorbate_indices else None
    )
    if lateral_distance is not None and lateral_distance < min_lateral:
        problems.append("adsorbate_periodic_image_too_close")
    vacuum = slab_vacuum_thickness(structure) if groups_available else None
    if vacuum is not None and vacuum < min_vacuum:
        problems.append("slab_vacuum_too_thin")
    selective_summary = selective_dynamics_summary(structure, fixed_layer_indices)
    constraint_policy = arguments.get("selective_dynamics_policy")
    constraint_audit = None
    if constraint_policy is not None:
        constraint_audit = audit_selective_dynamics_policy(structure, constraint_policy)
        if constraint_audit["status"] != "PASS":
            problems.extend(constraint_audit["blockers"])
        selective_summary["constraint_policy"] = constraint_audit
    if require_selective and not selective_summary["selective_dynamics"]:
        problems.append("selective_dynamics_missing")
    if fixed_layer_indices and selective_summary["unfixed_requested_indices"]:
        problems.append("fixed_layer_indices_not_fixed")
    if fixed_layer_indices and not selective_summary["exact_fixed_mask"] and constraint_audit is None:
        problems.append("fixed_layer_mask_mismatch")
    periodic_representation = (
        adsorption_periodic_representation(structure, adsorbate_indices)
        if adsorbate_indices
        else {"status": "unavailable", "reason": "explicit_adsorbate_indices_required"}
    )
    if periodic_representation.get("status") == "review":
        review_reasons.append("adsorbate_xy_coordinates_cross_periodic_boundary")
    layout = (
        adsorption_vertical_layout(structure, adsorbate_indices, slab_indices)
        if groups_available
        else {"status": "unavailable", "reason": "explicit_adsorbate_and_slab_indices_required"}
    )
    if layout.get("status") == "review":
        review_reasons.extend(str(item) for item in layout.get("review_reasons") or [])
    key_bond_lengths, bond_problems = adsorption_key_bond_lengths(
        structure,
        adsorbate_indices,
        arguments.get("adsorbate_bond_pairs"),
    )
    problems.extend(bond_problems)
    if adsorbate_indices and arguments.get("adsorbate_bond_pairs") is None:
        review_reasons.append("adsorbate_bond_pairs_not_provided")
    potcar_summary = None
    if arguments.get("potcar_path"):
        potcar_path = Path(str(arguments["potcar_path"])).resolve()
        potcar_summary = parse_potcar_symbols(potcar_path)
        if potcar_summary["symbols"] != structure["symbols"]:
            problems.append("potcar_symbol_order_mismatch")
    return {
        "status": "invalid" if problems else "review" if review_reasons else "ok",
        "structure_path": str(structure_path),
        "source_poscar_sha256": structure["source_poscar_sha256"],
        "atom_count": atom_count,
        "symbols": structure["symbols"],
        "counts": structure["counts"],
        "adsorbate_indices": adsorbate_indices,
        "slab_indices": slab_indices,
        "unassigned_indices": unassigned_indices,
        "height_summary": height_summary,
        "nearest_adsorbate_slab_distance": nearest_distance,
        "min_lateral_image_distance": lateral_distance,
        "vacuum_thickness": vacuum,
        "periodic_representation": periodic_representation,
        "vertical_layout": layout,
        "key_bond_lengths": key_bond_lengths,
        "selective_dynamics": selective_summary,
        "constraint_policy_audit": constraint_audit,
        "potcar_summary": potcar_summary,
        "problems": problems,
        "warnings": warnings,
        "review_reasons": list(dict.fromkeys(review_reasons)),
    }


def resolve_selective_dynamics_policy(
    structure: JsonDict, raw_policy: object
) -> JsonDict:
    """Resolve role-grouped atom constraints without inferring roles from height."""
    policy, errors = normalize_selective_dynamics_policy(raw_policy, len(structure["atom_symbols"]))
    if errors:
        return {"status": "BLOCK", "blockers": errors}

    atom_count = len(structure["atom_symbols"])
    flags = [[True, True, True] for _ in range(atom_count)]
    group_summaries = []
    group_fixed_indices = {}
    for group in policy["groups"]:
        indices = group["indices"]
        constraint = group["constraint"]
        fixed_indices = set(indices)
        detected_layer_count = None
        if constraint == "bottom_layers":
            try:
                surface = infer_slab_layers(
                    structure,
                    indices,
                    tolerance_angstrom=policy["layer_tolerance_angstrom"],
                )
            except ValueError as exc:
                return {
                    "status": "BLOCK",
                    "blockers": ["selective_dynamics_layer_detection_failed"],
                    "details": {"group": group["name"], "reason": str(exc)},
                }
            layers = surface["layers"]
            detected_layer_count = len(layers)
            requested_layers = group["layer_count"]
            if requested_layers > detected_layer_count:
                return {
                    "status": "BLOCK",
                    "blockers": ["selective_dynamics_layer_count_exceeds_detected"],
                    "details": {
                        "group": group["name"],
                        "requested_layer_count": requested_layers,
                        "detected_layer_count": detected_layer_count,
                    },
                }
            fixed_indices = {
                atom_index
                for layer in layers[:requested_layers]
                for atom_index in layer["source_atom_indices"]
            }
        elif constraint == "z_range":
            lower = group["z_min"]
            upper = group["z_max"]
            selected = {
                index
                for index, coordinate in enumerate(structure["cartesian"])
                if lower <= coordinate[2] <= upper
            }
            if not selected or not selected.issubset(set(indices)):
                return {
                    "status": "BLOCK",
                    "blockers": ["selective_dynamics_z_range_group_mismatch"],
                    "details": {"group": group["name"]},
                }
            fixed_indices = selected
        elif constraint == "mobile":
            fixed_indices = set()
        for atom_index in fixed_indices:
            flags[atom_index] = [False, False, False]
        group_fixed_indices[group["name"]] = sorted(fixed_indices)
        group_summaries.append(
            {
                "name": group["name"],
                "role": group["role"],
                "constraint": constraint,
                "vaspkit_task_code": {
                    "bottom_layers": "402",
                    "z_range": "402",
                    "fixed": "402",
                }.get(constraint),
                "vaspkit_mode": {
                    "fixed": "1",
                    "bottom_layers": "2",
                    "z_range": "3",
                }.get(constraint),
                "atom_count": len(indices),
                "fixed_atom_count": len(fixed_indices),
                "mobile_atom_count": len(indices) - len(fixed_indices),
                **(
                    {"z_min": group["z_min"], "z_max": group["z_max"]}
                    if constraint == "z_range"
                    else {}
                ),
                **(
                    {
                        "requested_layer_count": group["layer_count"],
                        "detected_layer_count": detected_layer_count,
                    }
                    if constraint == "bottom_layers"
                    else {}
                ),
            }
        )
    fixed_indices = [index for index, row in enumerate(flags) if not any(row)]
    fixed_index_set = set(fixed_indices)
    return {
        "status": "PASS",
        "expected_flags": flags,
        "expected_fixed_indices": fixed_indices,
        "group_fixed_indices": group_fixed_indices,
        "summary": {
            "policy_version": "chem.vasp.selective_dynamics_policy.v1",
            "atom_count": atom_count,
            "fixed_atom_count": len(fixed_indices),
            "mobile_atom_count": atom_count - len(fixed_indices),
            "adsorbate_atom_count": sum(
                len(group["indices"])
                for group in policy["groups"]
                if group["role"] == "adsorbate"
            ),
            "adsorbate_fixed_atom_count": sum(
                len(set(group["indices"]) & fixed_index_set)
                for group in policy["groups"]
                if group["role"] == "adsorbate"
            ),
            "groups": group_summaries,
            "layer_tolerance_angstrom": policy["layer_tolerance_angstrom"],
            "c_lattice_length_angstrom": math.sqrt(sum(value * value for value in structure["lattice"][2])),
        },
        "blockers": [],
    }


def audit_selective_dynamics_policy(structure: JsonDict, raw_policy: object) -> JsonDict:
    resolved = resolve_selective_dynamics_policy(structure, raw_policy)
    if resolved["status"] != "PASS":
        return resolved
    expected = resolved["expected_flags"]
    actual = structure.get("selective_flags") or []
    if not structure.get("selective_dynamics"):
        actual = [[True, True, True] for _ in expected]
    mixed_indices = [
        index
        for index, row in enumerate(actual)
        if len(row) != 3 or len(set(row)) > 1
    ]
    mismatches = [
        index
        for index, (expected_row, actual_row) in enumerate(zip(expected, actual, strict=False))
        if expected_row != actual_row
    ]
    if len(actual) != len(expected):
        mismatches.extend(range(min(len(actual), len(expected)), max(len(actual), len(expected))))
    actual_fixed_count = sum(1 for row in actual if len(row) == 3 and not any(row))
    blockers = []
    if mixed_indices:
        blockers.append("selective_dynamics_policy_partial_atom_constraints")
    if mismatches:
        blockers.append("selective_dynamics_policy_mask_mismatch")
    summary = {
        **resolved["summary"],
        "actual_fixed_atom_count": actual_fixed_count,
        "mismatch_atom_count": len(set(mismatches)),
        "partial_constraint_atom_count": len(mixed_indices),
        "mismatch_indices_preview": sorted(set(mismatches))[:16],
        "mismatch_indices_truncated": len(set(mismatches)) > 16,
        "match": not blockers,
    }
    return {
        "status": "PASS" if not blockers else "BLOCK",
        "summary": summary,
        "blockers": blockers,
    }


def normalize_selective_dynamics_policy(
    raw_policy: object, atom_count: int
) -> tuple[JsonDict, list[str]]:
    if not isinstance(raw_policy, dict) or set(raw_policy) - {
        "groups",
        "layer_tolerance_angstrom",
    }:
        return {}, ["selective_dynamics_policy_invalid"]
    raw_groups = raw_policy.get("groups")
    if not isinstance(raw_groups, list) or not raw_groups:
        return {}, ["selective_dynamics_policy_groups_required"]
    try:
        tolerance = float(raw_policy.get("layer_tolerance_angstrom", 0.35))
    except (TypeError, ValueError):
        return {}, ["selective_dynamics_policy_layer_tolerance_invalid"]
    if not math.isfinite(tolerance) or tolerance <= 0:
        return {}, ["selective_dynamics_policy_layer_tolerance_invalid"]
    groups = []
    seen_names = set()
    assigned_indices = set()
    for raw_group in raw_groups:
        if not isinstance(raw_group, dict) or set(raw_group) - {
            "name",
            "role",
            "indices",
            "constraint",
            "layer_count",
            "z_min",
            "z_max",
        }:
            return {}, ["selective_dynamics_policy_group_invalid"]
        name = raw_group.get("name")
        role = raw_group.get("role")
        indices = raw_group.get("indices")
        constraint = raw_group.get("constraint")
        if (
            not isinstance(name, str)
            or not re.fullmatch(r"[A-Za-z][A-Za-z0-9_.-]{0,63}", name)
            or name in seen_names
            or not isinstance(indices, list)
            or not indices
            or any(type(index) is not int or not 0 <= index < atom_count for index in indices)
            or len(indices) != len(set(indices))
            or not isinstance(role, str)
            or role not in {"support", "catalyst_particle", "active_site", "adsorbate", "other"}
            or not isinstance(constraint, str)
            or constraint not in {"fixed", "mobile", "bottom_layers", "z_range"}
        ):
            return {}, ["selective_dynamics_policy_group_invalid"]
        if assigned_indices.intersection(indices):
            return {}, ["selective_dynamics_policy_group_overlap"]
        layer_count = raw_group.get("layer_count")
        if constraint == "bottom_layers":
            if type(layer_count) is not int or layer_count < 1:
                return {}, ["selective_dynamics_policy_layer_count_invalid"]
        elif layer_count is not None:
            return {}, ["selective_dynamics_policy_unexpected_layer_count"]
        z_min = raw_group.get("z_min")
        z_max = raw_group.get("z_max")
        if constraint == "z_range":
            if (
                isinstance(z_min, bool)
                or not isinstance(z_min, (int, float))
                or not math.isfinite(z_min)
                or isinstance(z_max, bool)
                or not isinstance(z_max, (int, float))
                or not math.isfinite(z_max)
                or z_min >= z_max
            ):
                return {}, ["selective_dynamics_policy_z_range_invalid"]
        elif z_min is not None or z_max is not None:
            return {}, ["selective_dynamics_policy_unexpected_z_range"]
        seen_names.add(name)
        assigned_indices.update(indices)
        groups.append(
            {
                "name": name,
                "role": role,
                "indices": list(indices),
                "constraint": constraint,
                **({"layer_count": layer_count} if layer_count is not None else {}),
                **(
                    {"z_min": float(z_min), "z_max": float(z_max)}
                    if constraint == "z_range"
                    else {}
                ),
            }
        )
    if assigned_indices != set(range(atom_count)):
        return {}, ["selective_dynamics_policy_atom_partition_incomplete"]
    return {"groups": groups, "layer_tolerance_angstrom": tolerance}, []


def structure_adsorption_batch_preflight(arguments: JsonDict) -> JsonDict:
    results = []
    for raw_path in arguments["structure_paths"]:
        item_args = dict(arguments)
        item_args["structure_path"] = str(raw_path)
        item_args.pop("structure_paths", None)
        results.append(structure_adsorption_preflight(item_args))
    consistency_summary = adsorption_batch_consistency_summary(results)
    return {
        "status": (
            "invalid"
            if any(result["status"] == "invalid" for result in results)
            else "review"
            if any(result["status"] == "review" for result in results)
            else "ok"
        ),
        "count": len(results),
        "invalid_paths": [
            result["structure_path"] for result in results if result["status"] == "invalid"
        ],
        "review_paths": [
            result["structure_path"] for result in results if result["status"] == "review"
        ],
        "consistency_summary": consistency_summary,
        "results": results,
    }


def structure_remote_adsorption_batch_preflight(arguments: JsonDict) -> JsonDict:
    target = normalize_remote_target(str(arguments.get("target") or "default"))
    structure_filename = str(arguments.get("structure_filename") or "CONTCAR")
    workdirs = [str(workdir) for workdir in arguments.get("workdirs") or []]
    if not workdirs:
        raise ValueError("workdirs cannot be empty")
    max_file_bytes = int(arguments.get("remote_max_file_bytes") or 2_000_000)
    results: list[JsonDict] = []
    snapshot_root = Path(tempfile.mkdtemp(prefix="chem_compute_structure_remote_"))
    for index, remote_workdir in enumerate(workdirs):
        snapshot_dir = snapshot_root / f"{index:04d}_{safe_snapshot_name(remote_workdir)}"
        execution = snapshot_structure_remote_workdir(
            remote_workdir=remote_workdir,
            target=target,
            destination=snapshot_dir,
            filenames=[structure_filename, "POSCAR", "CONTCAR", "POTCAR"],
            max_file_bytes=max_file_bytes,
            fixture_mode=str(arguments.get("remote_fixture_mode") or ""),
        )
        structure_path = snapshot_dir / structure_filename
        if not structure_path.exists():
            structure_path = snapshot_dir / "CONTCAR"
        if not structure_path.exists():
            structure_path = snapshot_dir / "POSCAR"
        if not structure_path.exists():
            results.append(
                {
                    "status": "invalid",
                    "remote_workdir": remote_workdir,
                    "snapshot_workdir": str(snapshot_dir),
                    "execution": execution,
                    "problems": ["structure_file_missing"],
                    "evidence_paths": {
                        "remote_structure_path": join_remote_path(
                            remote_workdir, structure_filename
                        ),
                        "snapshot_structure_path": str(structure_path),
                    },
                }
            )
            continue
        model_type = normalize_structure_model_type(arguments, structure_path)
        if model_type in {"parent", "interface", "bulk"}:
            structure = parse_poscar(structure_path)
            potcar_path = snapshot_dir / "POTCAR"
            results.append(
                {
                    "status": "review",
                    "backend": "remote",
                    "target": target,
                    "model_type": model_type,
                    "adsorption_rules_applied": False,
                    "remote_workdir": remote_workdir,
                    "snapshot_workdir": str(snapshot_dir),
                    "execution": execution,
                    "structure_path": str(structure_path),
                    "source_poscar_sha256": structure["source_poscar_sha256"],
                    "atom_count": len(structure["cartesian"]),
                    "symbols": structure["symbols"],
                    "counts": structure["counts"],
                    "adsorbate_indices": [],
                    "slab_indices": [],
                    "problems": [],
                    "warnings": [
                        "adsorption_rules_skipped_for_non_adsorption_model",
                    ],
                    "evidence_paths": {
                        "remote_structure_path": join_remote_path(
                            remote_workdir, structure_path.name
                        ),
                        "snapshot_structure_path": str(structure_path),
                        "remote_potcar_path": join_remote_path(remote_workdir, "POTCAR"),
                        "snapshot_potcar_path": str(potcar_path) if potcar_path.exists() else None,
                    },
                }
            )
            continue
        atom_sets = explicit_adsorption_atom_sets(arguments)
        item_args = dict(arguments)
        item_args["structure_path"] = str(structure_path)
        item_args["adsorbate_indices"] = atom_sets["adsorbate_indices"]
        item_args["slab_indices"] = atom_sets["slab_indices"]
        item_args.pop("workdirs", None)
        item_args.pop("target", None)
        item_args.pop("remote_fixture_mode", None)
        item_args.pop("remote_max_file_bytes", None)
        item_args.pop("structure_filename", None)
        potcar_path = snapshot_dir / "POTCAR"
        if potcar_path.exists():
            item_args["potcar_path"] = str(potcar_path)
        preflight = structure_adsorption_preflight(item_args)
        preflight["backend"] = "remote"
        preflight["target"] = target
        preflight["model_type"] = model_type
        preflight["adsorption_rules_applied"] = True
        preflight["remote_workdir"] = remote_workdir
        preflight["snapshot_workdir"] = str(snapshot_dir)
        preflight["execution"] = execution
        preflight["adsorbate_indices"] = atom_sets["adsorbate_indices"]
        preflight["slab_indices"] = atom_sets["slab_indices"]
        preflight["evidence_paths"] = {
            "remote_structure_path": join_remote_path(remote_workdir, structure_path.name),
            "snapshot_structure_path": str(structure_path),
            "remote_potcar_path": join_remote_path(remote_workdir, "POTCAR"),
            "snapshot_potcar_path": str(potcar_path) if potcar_path.exists() else None,
        }
        results.append(preflight)
    consistency_summary = adsorption_batch_consistency_summary(results)
    return {
        "status": "ok"
        if all(result["status"] in {"ok", "review"} for result in results)
        else "invalid",
        "backend": "remote",
        "target": target,
        "count": len(results),
        "invalid_workdirs": [
            result["remote_workdir"]
            for result in results
            if result["status"] != "ok" and result["status"] != "review"
        ],
        "consistency_summary": consistency_summary,
        "results": results,
    }


def snapshot_structure_remote_workdir(
    *,
    remote_workdir: str,
    target: str,
    destination: Path,
    filenames: list[str],
    max_file_bytes: int,
    fixture_mode: str,
) -> JsonDict:
    # The preferred name can also be a fallback; snapshot each file only once.
    filenames = list(dict.fromkeys(filenames))
    if fixture_mode == "local_snapshot":
        source = Path(remote_workdir).resolve()
        destination.mkdir(parents=True, exist_ok=True)
        copied = []
        for name in filenames:
            src = source / name
            if not is_safe_remote_snapshot_basename(name) or is_remote_sensitive_content_name(name):
                continue
            if src.exists() and src.is_file():
                write_new_bytes(destination / name, src.read_bytes())
                copied.append(name)
        return {"status": "fixture", "mode": fixture_mode, "copied_files": copied}
    return fetch_remote_file_snapshot(
        source_workdir=remote_workdir,
        filenames=filenames,
        target=target,
        destination=destination,
        max_file_bytes=max_file_bytes,
        timeout_seconds=120,
        tool_id="remote-structure-snapshot",
    )


def normalize_structure_model_type(arguments: JsonDict, structure_path: Path) -> str:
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
    path_text = str(structure_path).lower()
    if any(token in path_text for token in ["ads", "adsorption", "slab"]):
        return "adsorption"
    if any(token in path_text for token in ["parent", "bulk", "interface"]):
        return "parent"
    return "unknown"


def explicit_adsorption_atom_sets(arguments: JsonDict) -> JsonDict:
    adsorbate_indices = [int(index) for index in arguments.get("adsorbate_indices") or []]
    slab_indices = [int(index) for index in arguments.get("slab_indices") or []]
    return {"adsorbate_indices": adsorbate_indices, "slab_indices": slab_indices}


def safe_snapshot_name(remote_workdir: str) -> str:
    name = re.split(r"[\\/]", remote_workdir.rstrip("/\\"))[-1]
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", name) or "task"


def join_remote_path(remote_workdir: str, filename: str) -> str:
    return remote_workdir.rstrip("/\\") + "/" + filename


def structure_build_slab(arguments: JsonDict) -> JsonDict:
    input_path = Path(str(arguments["input_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    miller = [int(value) for value in arguments.get("miller_index") or [1, 1, 1]]
    layers = int(arguments.get("layers") or 3)
    vacuum = float(arguments.get("vacuum") or 15.0)
    code = (
        _ASE_EXCLUSIVE_WRITE
        + """
from ase.io import read
from ase.build import surface
import sys
inp, out, miller_text, layers_text, vacuum_text = sys.argv[1:6]
miller = tuple(int(part) for part in miller_text.split(","))
atoms = read(inp)
slab = surface(atoms, miller, int(layers_text), vacuum=float(vacuum_text))
write(out, slab, format="vasp", direct=True, sort=False)
print(f"slab atoms={len(slab)} miller={miller}")
"""
    )
    result = run_process(
        command=[
            MAIN_PYTHON,
            "-c",
            code,
            str(input_path),
            str(output_path),
            ",".join(str(v) for v in miller),
            str(layers),
            str(vacuum),
        ],
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(output_path)],
        workdir=str(output_path.parent),
        tool_id="ase-surface",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="slab candidate generation result only",
    )
    if result["status"] == "completed":
        result.update(
            {
                "output_path": str(output_path),
                "miller_index": miller,
                "layers": layers,
                "vacuum": vacuum,
            }
        )
        return result
    return {
        "status": "BLOCK",
        "output_path": str(output_path),
        "miller_index": miller,
        "layers": layers,
        "vacuum": vacuum,
        "blockers": ["slab_generation_failed", "fallback_slab_disabled"],
        "output_written": False,
        "failure_reason": result.get("stderr") or result.get("failure_class"),
        "next_actions": [
            "retry with a verified pymatgen SlabGenerator or ASE surface configuration",
            "review Miller index, termination, layer count, and input cell before engine handoff",
        ],
        "qualification_boundary": "slab construction failed closed; no fallback slab candidate was written",
        "can_promote_to_success": False,
    }


def structure_build_adsorption_sites(arguments: JsonDict) -> JsonDict:
    slab_path = Path(str(arguments["slab_path"])).resolve()
    adsorbate_path = Path(str(arguments["adsorbate_path"])).resolve()
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    slab = parse_poscar(slab_path)
    adsorbates = read_adsorbate_atoms(adsorbate_path)
    if not adsorbates:
        raise ValueError("adsorbate input must contain at least one atom")
    freeze_policy = normalize_adsorption_freeze_policy(arguments.get("freeze_policy"))
    slab_source_ref = file_sha256_ref(slab_path)
    adsorbate_source_ref = file_sha256_ref(adsorbate_path)
    site_types = [str(site) for site in arguments.get("site_types") or ["top", "bridge", "hollow"]]
    height = float(arguments.get("height") or 1.8)
    slab_source_indices = list(range(len(slab["atom_symbols"])))
    surface = None
    fixed_source_indices: set[int] = set()
    if freeze_policy["mode"] == "bottom_layers":
        surface = infer_slab_layers(
            slab,
            slab_source_indices,
            tolerance_angstrom=float(freeze_policy["layer_tolerance_angstrom"]),
        )
        layer_count = int(freeze_policy["layer_count"])
        if layer_count > len(surface["layers"]):
            raise ValueError(
                f"freeze_policy.layer_count={layer_count} exceeds detected slab layers "
                f"({len(surface['layers'])})"
            )
        fixed_source_indices = {
            atom_index
            for layer in surface["layers"][:layer_count]
            for atom_index in layer["source_atom_indices"]
        }
    candidates = []
    for index, site in enumerate(site_types):
        candidate = clone_structure(slab)
        candidate["atom_identity"] = [
            {
                "role": "substrate",
                "source_name": "slab",
                "source_sha256": slab_source_ref,
                "source_atom_index": source_index,
                "source_atom_count": len(slab_source_indices),
                "source_element": slab["atom_symbols"][source_index],
            }
            for source_index in slab_source_indices
        ]
        if surface is not None:
            for identity in candidate["atom_identity"]:
                source_index = int(identity["source_atom_index"])
                layer_id = surface["layer_by_source_index"][source_index]
                identity["layer_id"] = layer_id
                if source_index in fixed_source_indices:
                    identity["freeze_policy_layer"] = layer_id
        if surface is None:
            anchor = adsorption_site_anchor(candidate, site)
            z = max(coord[2] for coord in candidate["cartesian"]) + height
            shifted_adsorbates = [
                [anchor[0] + coord[0], anchor[1] + coord[1], z + coord[2]]
                for _symbol, coord in adsorbates
            ]
        else:
            top_indices = surface["layers"][-1]["source_atom_indices"]
            normal = surface["surface_normal"]
            anchor = adsorption_site_anchor(
                candidate,
                site,
                top_indices=top_indices,
                surface_normal=normal,
            )
            projection_origin = float(surface["slab_projection_origin_angstrom"])
            top_projection = projection_origin + max(surface["projection_by_source_index"].values())
            anchor_projection = projection_origin + sum(
                surface["projection_by_source_index"][atom_index] for atom_index in top_indices
            ) / len(top_indices)
            anchor_branch_shift = anchor_projection - sum(
                anchor[axis] * normal[axis] for axis in range(3)
            )
            unwrapped_anchor = [
                anchor[axis] + anchor_branch_shift * normal[axis] for axis in range(3)
            ]
            unshifted = [
                [unwrapped_anchor[axis] + coord[axis] for axis in range(3)]
                for _symbol, coord in adsorbates
            ]
            lowest_adsorbate_projection = min(
                sum(coord[axis] * normal[axis] for axis in range(3)) for coord in unshifted
            )
            normal_shift = top_projection + height - lowest_adsorbate_projection
            shifted_adsorbates = [
                [coord[axis] + normal_shift * normal[axis] for axis in range(3)]
                for coord in unshifted
            ]
        for adsorbate_index, ((symbol, _coord), shifted) in enumerate(
            zip(adsorbates, shifted_adsorbates, strict=True)
        ):
            add_cartesian_atom(candidate, symbol, shifted)
            candidate["atom_identity"].append(
                {
                    "role": "adsorbate",
                    "source_name": "adsorbate",
                    "source_sha256": adsorbate_source_ref,
                    "source_atom_index": adsorbate_index,
                    "source_atom_count": len(adsorbates),
                    "source_element": symbol,
                }
            )
        if surface is not None:
            candidate["selective_dynamics"] = True
            existing_flags = candidate.get("selective_flags") or []
            if existing_flags and len(existing_flags) != len(slab_source_indices) + len(adsorbates):
                raise ValueError(
                    "selective dynamics flags must match substrate and adsorbate atom count"
                )
            existing_flags = (
                [list(flags) for flags in existing_flags[: len(slab_source_indices)]]
                if existing_flags
                else [[True, True, True] for _ in slab_source_indices]
            )
            candidate["selective_flags"] = [list(flags) for flags in existing_flags]
            candidate["selective_flags"].extend([[True, True, True] for _ in adsorbates])
            for source_index in fixed_source_indices:
                candidate["selective_flags"][source_index] = [False, False, False]
        path = output_dir / f"POSCAR.ads_{index:02d}_{safe_name(site)}"
        path_preexisted = path.exists() or path.is_symlink()
        write_poscar(path, candidate, f"adsorption candidate {site}")
        normalized = normalize_structure_order(candidate)
        parsed_output = parse_poscar(path)
        identity_map, output_adsorbate_indices, output_fixed_indices = (
            adsorption_poscar_identity_map(normalized)
        )
        verification = verify_adsorption_poscar_roundtrip(
            normalized=normalized,
            parsed=parsed_output,
            poscar_path=path,
            identity_map=identity_map,
            freeze_policy=freeze_policy,
            fixed_source_indices=fixed_source_indices,
            layer_by_source_index=(surface["layer_by_source_index"] if surface else {}),
        )
        if verification["status"] != "verified":
            if not path_preexisted and not path.is_symlink():
                path.unlink(missing_ok=True)
            raise ValueError(
                "generated adsorption POSCAR failed identity/constraint verification: "
                + ", ".join(verification["blockers"])
            )
        identity_map_sha256 = stable_json_hash(
            {"poscar_sha256": file_sha256_ref(path), "atom_identity_map": identity_map}
        )
        surface_summary = (
            {
                key: value
                for key, value in surface.items()
                if key not in {"projection_by_source_index", "layer_by_source_index"}
            }
            if surface
            else None
        )
        selection_policy = structure_candidate_selection_policy(
            policy="enumerate_requested_adsorption_sites",
            candidate_rank=index,
            candidate_path=path,
        )
        candidates.append(
            structure_builder_candidate_payload(
                output_path=path,
                output_structure=candidate,
                operation="build_adsorption_candidate",
                parent_paths=[slab_path, adsorbate_path],
                parameters={
                    "site_type": site,
                    "height": height,
                    "freeze_policy": freeze_policy,
                },
                selection_policy=selection_policy,
                extra={
                    "site_type": site,
                    "path": str(path),
                    "adsorbate_indices": output_adsorbate_indices,
                    "adsorbate_indices_index_base": 0,
                    "substrate_indices": [
                        entry["poscar_index"]
                        for entry in identity_map
                        if entry["role"] == "substrate"
                    ],
                    "substrate_indices_index_base": 0,
                    "fixed_atom_indices": output_fixed_indices,
                    "fixed_atom_indices_index_base": 0,
                    "freeze_policy": freeze_policy,
                    "surface_layer_analysis": surface_summary,
                    "atom_identity_map": identity_map,
                    "atom_identity_map_sha256": identity_map_sha256,
                    "constraint_verification": {
                        **verification,
                        "poscar_sha256": file_sha256_ref(path),
                        "atom_identity_map_sha256": identity_map_sha256,
                    },
                },
            )
        )
    manifest = output_dir / "adsorption_candidates.json"
    write_new_text(
        manifest,
        json.dumps(
            {
                "selection_policy": {
                    "policy": "enumerate_requested_adsorption_sites",
                    "dedupe_policy": "content_hash_and_operation_parameters",
                },
                "identity_schema": "chem_compute.atom_identity_map.v1",
                "candidates": candidates,
            },
            indent=2,
        ),
        encoding="utf-8",
    )
    return {
        "status": "ok",
        "slab_path": str(slab_path),
        "adsorbate_path": str(adsorbate_path),
        "output_dir": str(output_dir),
        "candidates": candidates,
        "manifest_path": str(manifest),
        "selection_policy": {
            "policy": "enumerate_requested_adsorption_sites",
            "dedupe_policy": "content_hash_and_operation_parameters",
            "candidate_count": len(candidates),
        },
        "identity_schema": "chem_compute.atom_identity_map.v1",
        "freeze_policy": freeze_policy,
        "evidence_ceiling": "developer_tool_structure_builder_candidate_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }


def normalize_adsorption_freeze_policy(raw_policy: object) -> JsonDict:
    if raw_policy is None:
        return {"mode": "preserve"}
    if not isinstance(raw_policy, dict):
        raise ValueError("freeze_policy must be an object")
    unknown = set(raw_policy) - {"mode", "layer_count", "layer_tolerance_angstrom"}
    if unknown:
        raise ValueError(f"unsupported freeze_policy fields: {', '.join(sorted(unknown))}")
    mode = raw_policy.get("mode")
    if mode not in {"preserve", "bottom_layers"}:
        raise ValueError("freeze_policy.mode must be 'preserve' or 'bottom_layers'")
    if mode == "preserve":
        if "layer_count" in raw_policy or "layer_tolerance_angstrom" in raw_policy:
            raise ValueError("preserve freeze_policy does not accept layer settings")
        return {"mode": "preserve"}
    layer_count = raw_policy.get("layer_count")
    if type(layer_count) is not int or layer_count < 1:
        raise ValueError("bottom_layers freeze_policy requires integer layer_count >= 1")
    raw_tolerance = raw_policy.get("layer_tolerance_angstrom", 0.35)
    try:
        tolerance = float(raw_tolerance)
    except (TypeError, ValueError) as exc:
        raise ValueError("layer_tolerance_angstrom must be a positive finite number") from exc
    if not math.isfinite(tolerance) or tolerance <= 0:
        raise ValueError("layer_tolerance_angstrom must be a positive finite number")
    return {
        "mode": "bottom_layers",
        "layer_count": layer_count,
        "layer_tolerance_angstrom": tolerance,
    }


def infer_slab_layers(
    structure: JsonDict,
    substrate_indices: list[int],
    *,
    tolerance_angstrom: float,
) -> JsonDict:
    """Group substrate atoms into layers along the POSCAR's periodic surface normal."""
    lattice = structure["lattice"]
    a, b, c = lattice
    cross = [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]
    norm = math.sqrt(sum(value * value for value in cross))
    if not math.isfinite(norm) or norm <= 1e-10:
        raise ValueError("cannot determine slab surface normal from POSCAR lattice vectors a and b")
    normal = [value / norm for value in cross]
    c_projection = sum(c[axis] * normal[axis] for axis in range(3))
    if not math.isfinite(c_projection) or abs(c_projection) <= 1e-8:
        raise ValueError("POSCAR c vector has no periodic component along the slab surface normal")
    if c_projection < 0:
        normal = [-value for value in normal]
        c_projection = -c_projection
    period = c_projection
    if not substrate_indices:
        raise ValueError("cannot identify slab layers without substrate atoms")
    atom_count = len(structure["cartesian"])
    if len(set(substrate_indices)) != len(substrate_indices) or any(
        index < 0 or index >= atom_count for index in substrate_indices
    ):
        raise ValueError("substrate indices must be unique and within the POSCAR atom range")

    wrapped = sorted(
        (
            sum(structure["cartesian"][index][axis] * normal[axis] for axis in range(3)) % period,
            index,
        )
        for index in substrate_indices
    )
    gaps = [
        (wrapped[index + 1][0] - wrapped[index][0])
        if index + 1 < len(wrapped)
        else (wrapped[0][0] + period - wrapped[index][0])
        for index in range(len(wrapped))
    ]
    largest_gap_index = max(range(len(gaps)), key=gaps.__getitem__)
    vacuum_gap = gaps[largest_gap_index]
    if len(gaps) > 1:
        second_largest_gap = max(
            gap for index, gap in enumerate(gaps) if index != largest_gap_index
        )
        if vacuum_gap - second_largest_gap <= tolerance_angstrom:
            raise ValueError(
                "slab vacuum gap is ambiguous; provide a slab with one clearly identifiable "
                "periodic vacuum region"
            )
    if vacuum_gap <= tolerance_angstrom:
        raise ValueError("could not identify a slab vacuum gap along the surface normal")

    origin = wrapped[(largest_gap_index + 1) % len(wrapped)][0]
    projection_by_source_index = {
        atom_index: (projection - origin) % period for projection, atom_index in wrapped
    }
    ordered = sorted(projection_by_source_index.items(), key=lambda item: item[1])
    layers: list[JsonDict] = []
    layer_by_source_index: dict[int, int] = {}
    for atom_index, projection in ordered:
        if (
            not layers
            or projection - float(layers[-1]["projection_min_angstrom"]) > tolerance_angstrom
        ):
            layer_id = len(layers)
            layers.append(
                {
                    "layer_id": layer_id,
                    "source_atom_indices": [atom_index],
                    "projection_min_angstrom": projection,
                    "projection_max_angstrom": projection,
                    "projection_center_angstrom": projection,
                }
            )
        else:
            layer = layers[-1]
            indices = layer["source_atom_indices"]
            indices.append(atom_index)
            layer["projection_min_angstrom"] = min(
                float(layer["projection_min_angstrom"]), projection
            )
            layer["projection_max_angstrom"] = max(
                float(layer["projection_max_angstrom"]), projection
            )
            layer["projection_center_angstrom"] = sum(
                projection_by_source_index[index] for index in indices
            ) / len(indices)
            layer_id = int(layer["layer_id"])
        layer_by_source_index[atom_index] = layer_id
    return {
        "surface_normal": normal,
        "normal_direction": "POSCAR c-positive",
        "periodic_normal_length_angstrom": period,
        "vacuum_gap_angstrom": vacuum_gap,
        "layer_tolerance_angstrom": tolerance_angstrom,
        "bottom_side": "first substrate layer after the largest periodic vacuum gap",
        "slab_projection_origin_angstrom": origin,
        "layers": layers,
        "layer_by_source_index": layer_by_source_index,
        "projection_by_source_index": projection_by_source_index,
    }


def adsorption_poscar_identity_map(
    normalized: JsonDict,
) -> tuple[list[JsonDict], list[int], list[int]]:
    identities = normalized.get("atom_identity") or []
    atom_symbols = normalized["atom_symbols"]
    if len(identities) != len(atom_symbols):
        raise ValueError("atom identity records must match the normalized POSCAR atom count")
    flags = normalized.get("selective_flags") or [[True, True, True] for _ in atom_symbols]
    if len(flags) != len(atom_symbols):
        raise ValueError("selective dynamics flags must match the normalized POSCAR atom count")
    identity_map = []
    adsorbate_indices = []
    fixed_indices = []
    for poscar_index, (identity, symbol, atom_flags) in enumerate(
        zip(identities, atom_symbols, flags, strict=True)
    ):
        role = identity.get("role")
        if role not in {"substrate", "adsorbate"}:
            raise ValueError(f"unsupported atom role in identity map: {role}")
        row = {
            "poscar_index": poscar_index,
            "role": role,
            "source_name": identity["source_name"],
            "source_sha256": identity["source_sha256"],
            "source_atom_index": int(identity["source_atom_index"]),
            "source_atom_count": int(identity["source_atom_count"]),
            "source_element": str(identity["source_element"]),
            "element": symbol,
            "selective_dynamics": ["T" if bool(value) else "F" for value in atom_flags],
        }
        if identity.get("layer_id") is not None:
            row["layer_id"] = int(identity["layer_id"])
        reasons = []
        if role == "substrate" and identity.get("freeze_policy_layer") is not None:
            reasons.append("bottom_layers_policy")
        if any(not bool(value) for value in atom_flags) and not reasons:
            reasons.append("source_selective_dynamics")
        if reasons:
            row["constraint_reasons"] = reasons
        identity_map.append(row)
        if role == "adsorbate":
            adsorbate_indices.append(poscar_index)
        if any(not bool(value) for value in atom_flags):
            fixed_indices.append(poscar_index)
    return identity_map, adsorbate_indices, fixed_indices


def read_poscar_selective_flag_tokens(path: Path, atom_count: int) -> tuple[bool, list[list[str]]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    if len(lines) < 8:
        raise ValueError("POSCAR/CONTCAR has fewer than 8 lines")
    cursor = 7
    if not lines[cursor].strip().lower().startswith("s"):
        return False, []
    cursor += 2
    flag_tokens = []
    for index in range(atom_count):
        line_index = cursor + index
        if line_index >= len(lines):
            flag_tokens.append([])
            continue
        parts = lines[line_index].split()
        flag_tokens.append([token.upper() for token in parts[3:6]])
    return True, flag_tokens


def verify_adsorption_poscar_roundtrip(
    *,
    normalized: JsonDict,
    parsed: JsonDict,
    poscar_path: Path,
    identity_map: list[JsonDict],
    freeze_policy: JsonDict,
    fixed_source_indices: set[int],
    layer_by_source_index: dict[int, int],
) -> JsonDict:
    blockers = []
    expected_symbols = normalized["atom_symbols"]
    actual_symbols = parsed["atom_symbols"]
    atom_count = len(expected_symbols)
    expected_identities = normalized.get("atom_identity") or []
    expected_flags = normalized.get("selective_flags") or [
        [True, True, True] for _ in range(atom_count)
    ]
    if len(expected_flags) != atom_count or any(len(flags) != 3 for flags in expected_flags):
        blockers.append("expected_selective_dynamics_shape_mismatch")
    if len(identity_map) != atom_count or [row["poscar_index"] for row in identity_map] != list(
        range(atom_count)
    ):
        blockers.append("atom_identity_map_index_mismatch")
    if len(expected_identities) != atom_count:
        blockers.append("atom_identity_source_map_mismatch")
    source_groups: dict[tuple[str, str], list[JsonDict]] = {}
    for row in identity_map:
        key = (str(row["source_name"]), str(row["source_sha256"]))
        source_groups.setdefault(key, []).append(row)
        poscar_index = int(row["poscar_index"])
        if (
            row["source_element"] != row["element"]
            or poscar_index < 0
            or poscar_index >= atom_count
            or (0 <= poscar_index < atom_count and row["element"] != expected_symbols[poscar_index])
            or row["selective_dynamics"]
            != (
                ["T" if value else "F" for value in expected_flags[poscar_index]]
                if 0 <= poscar_index < len(expected_flags)
                else []
            )
        ):
            blockers.append("atom_identity_source_element_mismatch")
        if poscar_index < len(expected_identities):
            expected_identity = expected_identities[poscar_index]
            if any(
                row[field] != expected_identity[identity_field]
                for field, identity_field in (
                    ("role", "role"),
                    ("source_name", "source_name"),
                    ("source_sha256", "source_sha256"),
                    ("source_atom_index", "source_atom_index"),
                    ("source_atom_count", "source_atom_count"),
                    ("source_element", "source_element"),
                )
            ):
                blockers.append("atom_identity_source_map_mismatch")
            expected_layer = expected_identity.get("layer_id")
            if expected_layer is not None and row.get("layer_id") != expected_layer:
                blockers.append("atom_identity_source_map_mismatch")
    for rows in source_groups.values():
        source_count = int(rows[0]["source_atom_count"])
        source_indices = sorted(int(row["source_atom_index"]) for row in rows)
        if any(
            int(row["source_atom_count"]) != source_count for row in rows
        ) or source_indices != list(range(source_count)):
            blockers.append("atom_identity_source_index_mismatch")
    if actual_symbols != expected_symbols or len(parsed["cartesian"]) != atom_count:
        blockers.append("poscar_atom_order_mismatch")
    max_coordinate_error = 0.0
    if len(parsed["cartesian"]) == atom_count:
        max_coordinate_error = max(
            (
                abs(float(expected) - float(actual))
                for expected_row, actual_row in zip(
                    normalized["cartesian"], parsed["cartesian"], strict=True
                )
                for expected, actual in zip(expected_row, actual_row, strict=True)
            ),
            default=0.0,
        )
        if max_coordinate_error > 1e-7:
            blockers.append("poscar_coordinate_roundtrip_mismatch")
    actual_flags = parsed.get("selective_flags") or [[True, True, True] for _ in range(atom_count)]
    selective_present, raw_flag_tokens = read_poscar_selective_flag_tokens(poscar_path, atom_count)
    expected_selective = bool(normalized.get("selective_dynamics"))
    if freeze_policy["mode"] == "bottom_layers":
        expected_selective = True
    raw_flags_valid = (
        len(raw_flag_tokens) == atom_count
        and all(
            len(tokens) == 3 and all(token in {"T", "F"} for token in tokens)
            for tokens in raw_flag_tokens
        )
        if selective_present
        else not expected_selective and not raw_flag_tokens
    )
    raw_flags = (
        [[token == "T" for token in tokens] for tokens in raw_flag_tokens]
        if selective_present
        else [[True, True, True] for _ in range(atom_count)]
    )
    if (
        selective_present != expected_selective
        or not raw_flags_valid
        or len(actual_flags) != atom_count
        or actual_flags != expected_flags
        or raw_flags != expected_flags
    ):
        blockers.append("poscar_selective_dynamics_roundtrip_mismatch")

    substrate_indices = {
        int(row["poscar_index"]) for row in identity_map if row["role"] == "substrate"
    }
    adsorbate_indices = {
        int(row["poscar_index"]) for row in identity_map if row["role"] == "adsorbate"
    }
    if substrate_indices & adsorbate_indices or substrate_indices | adsorbate_indices != set(
        range(atom_count)
    ):
        blockers.append("atom_roles_do_not_partition_poscar")
    actual_fixed_indices = {
        index for index, flags in enumerate(actual_flags) if any(not bool(value) for value in flags)
    }
    if actual_fixed_indices - substrate_indices:
        blockers.append("non_substrate_atom_is_constrained")
    if freeze_policy["mode"] == "bottom_layers":
        expected_policy_fixed = {
            int(row["poscar_index"])
            for row in identity_map
            if row["role"] == "substrate" and int(row["source_atom_index"]) in fixed_source_indices
        }
        for poscar_index in expected_policy_fixed:
            if actual_flags[poscar_index] != [False, False, False]:
                blockers.append("selected_bottom_layer_atom_not_fully_fixed")
                break
        if actual_fixed_indices & adsorbate_indices:
            blockers.append("adsorbate_atom_is_constrained")
        for row in identity_map:
            if row["role"] == "substrate":
                expected_layer = layer_by_source_index.get(int(row["source_atom_index"]))
                if row.get("layer_id") != expected_layer:
                    blockers.append("substrate_layer_identity_mismatch")
                    break
    checks = {
        "identity_map_is_complete_and_ordered": "pass"
        if not any(issue.startswith("atom_identity_") for issue in blockers)
        else "fail",
        "elements_and_atom_order_roundtrip": "pass"
        if "poscar_atom_order_mismatch" not in blockers
        else "fail",
        "coordinates_roundtrip": "pass"
        if "poscar_coordinate_roundtrip_mismatch" not in blockers
        else "fail",
        "selective_dynamics_marker_roundtrip": "pass"
        if selective_present == expected_selective
        else "fail",
        "selective_dynamics_tokens_are_T_or_F": "pass" if raw_flags_valid else "fail",
        "selective_dynamics_roundtrip": "pass"
        if "poscar_selective_dynamics_roundtrip_mismatch" not in blockers
        else "fail",
        "all_constrained_atoms_are_substrate": "pass"
        if "non_substrate_atom_is_constrained" not in blockers
        else "fail",
    }
    if freeze_policy["mode"] == "bottom_layers":
        checks["bottom_layers_are_fully_fixed"] = (
            "pass"
            if not any(
                issue in blockers
                for issue in (
                    "selected_bottom_layer_atom_not_fully_fixed",
                    "substrate_layer_identity_mismatch",
                )
            )
            else "fail"
        )
        checks["adsorbate_remains_mobile"] = (
            "pass" if "adsorbate_atom_is_constrained" not in blockers else "fail"
        )
    return {
        "status": "verified" if not blockers else "blocked",
        "checks": checks,
        "blockers": sorted(set(blockers)),
        "atom_count": atom_count,
        "max_coordinate_error_angstrom": max_coordinate_error,
        "fixed_atom_indices": sorted(actual_fixed_indices),
    }


def structure_build_interface(arguments: JsonDict) -> JsonDict:
    film = parse_poscar(Path(str(arguments["film_path"])).resolve())
    substrate = parse_poscar(Path(str(arguments["substrate_path"])).resolve())
    output_path = Path(str(arguments["output_path"])).absolute()
    gap = float(arguments.get("gap") or 2.5)
    interface = clone_structure(substrate)
    top_z = max(coord[2] for coord in interface["cartesian"])
    film_min_z = min(coord[2] for coord in film["cartesian"])
    for symbol, coord in zip(film["atom_symbols"], film["cartesian"], strict=True):
        shifted = [coord[0], coord[1], coord[2] - film_min_z + top_z + gap]
        add_cartesian_atom(interface, symbol, shifted)
    interface["lattice"][2][2] = max(
        interface["lattice"][2][2], max(coord[2] for coord in interface["cartesian"]) + gap
    )
    write_poscar(output_path, interface, "interface candidate")
    boundary = structure_builder_candidate_payload(
        output_path=output_path,
        output_structure=interface,
        operation="build_interface_candidate",
        parent_paths=[
            Path(str(arguments["film_path"])).resolve(),
            Path(str(arguments["substrate_path"])).resolve(),
        ],
        parameters={"gap": gap},
        selection_policy=structure_candidate_selection_policy(
            policy="single_interface_candidate_requires_review",
            candidate_rank=0,
            candidate_path=output_path,
        ),
    )
    return {
        "status": "ok",
        "output_path": str(output_path),
        "film_atoms": len(film["cartesian"]),
        "substrate_atoms": len(substrate["cartesian"]),
        "gap": gap,
        "symbols": interface["symbols"],
        **boundary,
    }


def structure_build_defect(arguments: JsonDict) -> JsonDict:
    structure = parse_poscar(Path(str(arguments["structure_path"])).resolve())
    output_path = Path(str(arguments["output_path"])).absolute()
    defect_type = str(arguments["defect_type"]).lower().replace("-", "_")
    if defect_type == "vacancy":
        site_index = int(arguments.get("site_index") or 0)
        remove_atom(structure, site_index)
    elif defect_type in {"dopant", "substitution", "substitutional"}:
        site_index = int(arguments.get("site_index") or 0)
        replace_atom(structure, site_index, str(arguments["dopant_symbol"]))
    elif defect_type == "interstitial":
        symbol = str(arguments.get("interstitial_symbol") or "H")
        frac = [float(value) for value in arguments.get("interstitial_frac") or [0.5, 0.5, 0.5]]
        add_cartesian_atom(structure, symbol, frac_to_cart(frac, structure["lattice"]))
    else:
        raise ValueError(f"unsupported defect_type: {defect_type}")
    write_poscar(output_path, structure, f"{defect_type} defect candidate")
    boundary = structure_builder_candidate_payload(
        output_path=output_path,
        output_structure=structure,
        operation="build_defect_candidate",
        parent_paths=[Path(str(arguments["structure_path"])).resolve()],
        parameters={
            "defect_type": defect_type,
            "site_index": arguments.get("site_index"),
            "dopant_symbol": arguments.get("dopant_symbol"),
            "interstitial_symbol": arguments.get("interstitial_symbol"),
            "interstitial_frac": arguments.get("interstitial_frac"),
        },
        selection_policy=structure_candidate_selection_policy(
            policy="single_defect_candidate_requires_review",
            candidate_rank=0,
            candidate_path=output_path,
        ),
    )
    return {
        "status": "ok",
        "output_path": str(output_path),
        "symbols": structure["symbols"],
        "counts": structure["counts"],
        "defect": {"type": defect_type, "site_index": arguments.get("site_index")},
        **boundary,
    }


def structure_build_dopant(arguments: JsonDict) -> JsonDict:
    return structure_build_defect(
        {
            "structure_path": arguments["structure_path"],
            "output_path": arguments["output_path"],
            "defect_type": "dopant",
            "site_index": arguments["site_index"],
            "dopant_symbol": arguments["dopant_symbol"],
        }
    )


def structure_build_vacancy_interstitial(arguments: JsonDict) -> JsonDict:
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    vacancy_indices = [int(index) for index in arguments.get("vacancy_indices") or [0]]
    vacancy_path = output_dir / "POSCAR.vacancy"
    interstitial_path = output_dir / "POSCAR.interstitial"
    vacancy = parse_poscar(Path(str(arguments["structure_path"])).resolve())
    for index in sorted(vacancy_indices, reverse=True):
        remove_atom(vacancy, index)
    write_poscar(vacancy_path, vacancy, "vacancy candidate")
    interstitial = parse_poscar(Path(str(arguments["structure_path"])).resolve())
    symbol = str(arguments.get("interstitial_symbol") or "H")
    frac = [float(value) for value in arguments.get("interstitial_frac") or [0.5, 0.5, 0.5]]
    add_cartesian_atom(interstitial, symbol, frac_to_cart(frac, interstitial["lattice"]))
    write_poscar(interstitial_path, interstitial, "interstitial candidate")
    return {
        "status": "ok",
        "output_dir": str(output_dir),
        "vacancy_path": str(vacancy_path),
        "interstitial_path": str(interstitial_path),
        "vacancy_indices": vacancy_indices,
        "interstitial_symbol": symbol,
    }


def structure_batch_generate_candidates(arguments: JsonDict) -> JsonDict:
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    family = str(arguments["task_family"]).lower().replace("-", "_")
    candidates: list[JsonDict] = []
    if family == "adsorption":
        if not arguments.get("adsorbate_path"):
            raise ValueError("adsorbate_path is required for adsorption candidate generation")
        sites = structure_build_adsorption_sites(
            {
                "slab_path": arguments["structure_path"],
                "adsorbate_path": arguments["adsorbate_path"],
                "output_dir": str(output_dir),
                "site_types": ["top", "bridge", "hollow"],
                "height": 1.8,
            }
        )
        candidates.extend(sites["candidates"])
    elif family in {"defect", "vacancy"}:
        result = structure_build_defect(
            {
                "structure_path": arguments["structure_path"],
                "output_path": str(output_dir / "POSCAR.vacancy_0"),
                "defect_type": "vacancy",
                "site_index": 0,
            }
        )
        candidates.append({"path": result["output_path"], "candidate_type": "vacancy"})
    elif family == "slab":
        result = structure_build_slab(
            {
                "input_path": arguments["structure_path"],
                "output_path": str(output_dir / "POSCAR.slab"),
            }
        )
        candidates.append({"path": result["output_path"], "candidate_type": "slab"})
    else:
        source = Path(str(arguments["structure_path"])).resolve()
        target = output_dir / source.name
        write_new_text(
            target, source.read_text(encoding="utf-8", errors="replace"), encoding="utf-8"
        )
        candidates.append({"path": str(target), "candidate_type": family})
    manifest = output_dir / "structure_candidate_manifest.json"
    write_new_text(
        manifest,
        json.dumps({"task_family": family, "candidates": candidates}, indent=2),
        encoding="utf-8",
    )
    return {
        "status": "ok",
        "task_family": family,
        "output_dir": str(output_dir),
        "candidates": candidates,
        "manifest_path": str(manifest),
    }


def structure_scientific_preflight_by_task_family(arguments: JsonDict) -> JsonDict:
    family = str(arguments["task_family"]).lower().replace("-", "_")
    structure_path = Path(str(arguments["structure_path"])).resolve()
    if family == "adsorption":
        preflight_args = {
            "structure_path": str(structure_path),
            "potcar_path": arguments.get("potcar_path"),
            "adsorbate_indices": arguments.get("adsorbate_indices") or [],
            "slab_indices": arguments.get("slab_indices") or [],
            "fixed_layer_indices": arguments.get("fixed_layer_indices") or [],
        "selective_dynamics_policy": arguments.get("selective_dynamics_policy"),
            "require_selective_dynamics": arguments.get("require_selective_dynamics"),
            "adsorbate_bond_pairs": arguments.get("adsorbate_bond_pairs"),
            "min_adsorbate_height": arguments.get("min_adsorbate_height") or 0.8,
            "min_adsorbate_slab_distance": arguments.get("min_adsorbate_slab_distance") or 0.8,
            "min_lateral_image_distance": arguments.get("min_lateral_image_distance") or 6.0,
            "min_vacuum_thickness": arguments.get("min_vacuum_thickness") or 10.0,
        }
        preflight = structure_adsorption_preflight(preflight_args)
    else:
        structure = parse_poscar(structure_path)
        problems = []
        if sum(structure["counts"]) != len(structure["cartesian"]):
            problems.append("atom_count_mismatch")
        if slab_vacuum_thickness(structure) is not None and family in {"slab", "interface"}:
            pass
        preflight = {
            "status": "ok" if not problems else "invalid",
            "structure_path": str(structure_path),
            "atom_count": len(structure["cartesian"]),
            "symbols": structure["symbols"],
            "counts": structure["counts"],
            "vacuum_thickness": slab_vacuum_thickness(structure),
            "problems": problems,
        }
    return {"status": preflight["status"], "task_family": family, "preflight": preflight}


def adsorption_batch_consistency_summary(results: list[JsonDict]) -> JsonDict:
    valid = [result for result in results if result["status"] == "ok"]
    review = [result for result in results if result["status"] == "review"]
    invalid = [result for result in results if result["status"] == "invalid"]
    element_orders = unique_lists(result["symbols"] for result in results)
    potcar_orders = unique_lists(
        result["potcar_summary"]["symbols"] for result in results if result.get("potcar_summary")
    )
    atom_counts = sorted({int(result["atom_count"]) for result in results})
    adsorbate_index_sets = unique_lists(result["adsorbate_indices"] for result in results)
    slab_index_sets = unique_lists(result["slab_indices"] for result in results)
    problem_counts: dict[str, int] = {}
    for result in results:
        for problem in result["problems"]:
            problem_counts[problem] = problem_counts.get(problem, 0) + 1
    return {
        "valid_count": len(valid),
        "review_count": len(review),
        "invalid_count": len(invalid),
        "element_orders": element_orders,
        "potcar_orders": potcar_orders,
        "atom_counts": atom_counts,
        "adsorbate_index_sets": adsorbate_index_sets,
        "slab_index_sets": slab_index_sets,
        "problem_counts": dict(sorted(problem_counts.items())),
        "consistent_element_order": len(element_orders) <= 1,
        "consistent_potcar_order": len(potcar_orders) <= 1,
        "consistent_atom_count": len(atom_counts) <= 1,
    }


def unique_lists(values: object) -> list[list[object]]:
    unique = []
    seen = set()
    for value in values:
        item = list(value)
        key = tuple(item)
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def parse_poscar(path: Path) -> JsonDict:
    return _parse_poscar_bytes(path.read_bytes())


def _parse_poscar_bytes(source: bytes) -> JsonDict:
    lines = source.decode("utf-8", errors="replace").splitlines()
    if len(lines) < 8:
        raise ValueError("poscar_too_short")
    scale_fields = lines[1].split()
    if len(scale_fields) not in {1, 3}:
        raise ValueError("poscar_scale_invalid")
    scale_factors = [float(value) for value in scale_fields]
    if any(not math.isfinite(value) or value == 0 for value in scale_factors):
        raise ValueError("poscar_scale_invalid")
    if len(scale_factors) == 3 and any(value < 0 for value in scale_factors):
        raise ValueError("poscar_scale_invalid")
    raw_lattice = [[float(value) for value in lines[index].split()[:3]] for index in range(2, 5)]
    if any(len(row) != 3 or not all(math.isfinite(value) for value in row) for row in raw_lattice):
        raise ValueError("poscar_lattice_invalid")
    if len(scale_factors) == 1 and scale_factors[0] < 0:
        raw_volume = abs(
            raw_lattice[0][0]
            * (raw_lattice[1][1] * raw_lattice[2][2] - raw_lattice[1][2] * raw_lattice[2][1])
            - raw_lattice[0][1]
            * (raw_lattice[1][0] * raw_lattice[2][2] - raw_lattice[1][2] * raw_lattice[2][0])
            + raw_lattice[0][2]
            * (raw_lattice[1][0] * raw_lattice[2][1] - raw_lattice[1][1] * raw_lattice[2][0])
        )
        if not math.isfinite(raw_volume) or raw_volume <= 1e-12:
            raise ValueError("cannot apply negative POSCAR scale to a singular lattice")
        scale_factors = [(abs(scale_factors[0]) / raw_volume) ** (1.0 / 3.0)]
    scale_xyz = scale_factors * 3 if len(scale_factors) == 1 else scale_factors
    lattice = [[value * scale_xyz[axis] for axis, value in enumerate(row)] for row in raw_lattice]
    determinant = (
        lattice[0][0] * (lattice[1][1] * lattice[2][2] - lattice[1][2] * lattice[2][1])
        - lattice[0][1] * (lattice[1][0] * lattice[2][2] - lattice[1][2] * lattice[2][0])
        + lattice[0][2] * (lattice[1][0] * lattice[2][1] - lattice[1][1] * lattice[2][0])
    )
    if not math.isfinite(determinant) or abs(determinant) <= 1e-12:
        raise ValueError("poscar_lattice_singular")
    symbols = lines[5].split()
    if not symbols or any(not re.fullmatch(r"[A-Z][a-z]?", symbol) for symbol in symbols):
        raise ValueError("poscar_element_symbols_invalid")
    counts_fields = lines[6].split()
    if not counts_fields or any(not re.fullmatch(r"\d+", value) for value in counts_fields):
        raise ValueError("poscar_atom_counts_invalid")
    counts = [int(value) for value in counts_fields]
    if len(symbols) != len(counts) or any(count < 0 for count in counts) or sum(counts) < 1:
        raise ValueError("poscar_symbol_count_mismatch")
    cursor = 7
    selective = lines[cursor].strip().lower().startswith("s")
    if selective:
        cursor += 1
    mode_fields = lines[cursor].strip().lower().split()
    coordinate_mode = mode_fields[0] if mode_fields else ""
    if coordinate_mode not in {"d", "direct", "c", "cartesian", "k"}:
        raise ValueError("poscar_coordinate_mode_invalid")
    cursor += 1
    atom_count = sum(counts)
    if len(lines) < cursor + atom_count:
        raise ValueError("poscar_coordinate_count_mismatch")
    atom_symbols = [
        symbol for symbol, count in zip(symbols, counts) for _ in range(count)  # noqa: B905
    ]
    coordinates: list[list[float]] = []
    selective_flags = []
    for index in range(atom_count):
        parts = lines[cursor + index].split()
        if len(parts) < 3:
            raise ValueError("poscar_coordinate_invalid")
        try:
            coordinate = [float(value) for value in parts[:3]]
        except ValueError as exc:
            raise ValueError("poscar_coordinate_invalid") from exc
        if not all(math.isfinite(value) for value in coordinate):
            raise ValueError("poscar_nonfinite_coordinate")
        coordinates.append(coordinate)
        if selective:
            flags = parts[3:6]
            if len(flags) != 3 or any(flag.upper() not in {"T", "F"} for flag in flags):
                raise ValueError("poscar_selective_flags_invalid")
            selective_flags.append([flag.upper() == "T" for flag in flags])
    if any(line.strip() for line in lines[cursor + atom_count :]):
        raise ValueError("poscar_nonempty_trailing_content")
    if coordinate_mode in {"d", "direct"}:
        cartesian = [frac_to_cart(coord, lattice) for coord in coordinates]
        fractional = coordinates
    else:
        cartesian = [
            [value * scale_xyz[axis] for axis, value in enumerate(coord)] for coord in coordinates
        ]
        fractional = [cart_to_frac(coord, lattice) for coord in cartesian]
    return {
        "source_poscar_sha256": hashlib.sha256(source).hexdigest(),
        "symbols": symbols,
        "counts": counts,
        "atom_symbols": atom_symbols,
        "lattice": lattice,
        "cartesian": cartesian,
        "fractional": fractional,
        "coordinate_mode": coordinate_mode,
        "selective_dynamics": selective,
        "selective_flags": selective_flags,
    }


def frac_to_cart(frac: list[float], lattice: list[list[float]]) -> list[float]:
    return [
        frac[0] * lattice[0][axis] + frac[1] * lattice[1][axis] + frac[2] * lattice[2][axis]
        for axis in range(3)
    ]


def cart_to_frac(cart: list[float], lattice: list[list[float]]) -> list[float]:
    determinant = (
        lattice[0][0] * (lattice[1][1] * lattice[2][2] - lattice[1][2] * lattice[2][1])
        - lattice[0][1] * (lattice[1][0] * lattice[2][2] - lattice[1][2] * lattice[2][0])
        + lattice[0][2] * (lattice[1][0] * lattice[2][1] - lattice[1][1] * lattice[2][0])
    )
    if abs(determinant) < 1e-12:
        raise ValueError("lattice matrix is singular")
    inverse = invert_3x3(lattice, determinant)
    return [
        cart[0] * inverse[0][axis] + cart[1] * inverse[1][axis] + cart[2] * inverse[2][axis]
        for axis in range(3)
    ]


def invert_3x3(matrix: list[list[float]], determinant: float) -> list[list[float]]:
    a = matrix
    return [
        [
            (a[1][1] * a[2][2] - a[1][2] * a[2][1]) / determinant,
            (a[0][2] * a[2][1] - a[0][1] * a[2][2]) / determinant,
            (a[0][1] * a[1][2] - a[0][2] * a[1][1]) / determinant,
        ],
        [
            (a[1][2] * a[2][0] - a[1][0] * a[2][2]) / determinant,
            (a[0][0] * a[2][2] - a[0][2] * a[2][0]) / determinant,
            (a[0][2] * a[1][0] - a[0][0] * a[1][2]) / determinant,
        ],
        [
            (a[1][0] * a[2][1] - a[1][1] * a[2][0]) / determinant,
            (a[0][1] * a[2][0] - a[0][0] * a[2][1]) / determinant,
            (a[0][0] * a[1][1] - a[0][1] * a[1][0]) / determinant,
        ],
    ]


def _adsorption_geometry_digest(structure: JsonDict, fractional: list[list[float]]) -> str:
    # Use the same precision for a preview and a recentered POSCAR read-back.
    identity = {
        "ordered_elements": structure["atom_symbols"],
        "lattice_angstrom": [[round(value, 12) or 0.0 for value in row] for row in structure["lattice"]],
        "fractional": [[round(value, 12) or 0.0 for value in row] for row in fractional],
        "selective_flags": structure["selective_flags"],
    }
    serialized = json.dumps(identity, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def adsorption_periodic_representation(
    structure: JsonDict, adsorbate_indices: list[int]
) -> JsonDict:
    fractional = structure["fractional"]
    axis_summaries = {}
    shifts = [0.0, 0.0, 0.0]
    for axis, name in ((0, "x"), (1, "y")):
        values = [float(fractional[index][axis]) for index in adsorbate_indices]
        wrapped = sorted(value % 1.0 for value in values)
        gaps = [second - first for first, second in pairwise(wrapped)]
        gaps.append(1.0 + wrapped[0] - wrapped[-1])
        largest_gap_index = max(range(len(gaps)), key=gaps.__getitem__)
        arc_start = wrapped[(largest_gap_index + 1) % len(wrapped)]
        arc_width = max(0.0, 1.0 - gaps[largest_gap_index])
        center = (arc_start + arc_width / 2.0) % 1.0
        raw_span = max(values) - min(values)
        wrapped_span = wrapped[-1] - wrapped[0]
        display_span = max(raw_span, wrapped_span)
        crosses_boundary = display_span > 0.5 and arc_width + 1e-8 < display_span
        shift = (0.5 - center) % 1.0 if crosses_boundary else 0.0
        if shift > 0.5:
            shift -= 1.0
        shifts[axis] = shift
        axis_summaries[name] = {
            "raw_fractional_span": raw_span,
            "wrapped_fractional_span": wrapped_span,
            "minimum_periodic_span": arc_width,
            "crosses_cell_boundary": crosses_boundary,
            "whole_system_translation_fractional": shift,
            "center_after_translation_fractional": (center + shift) % 1.0,
            "continuous_inside_cell_after_translation": arc_width < 1.0 - 1e-8,
        }
    translated_preview = [
        [
            (coordinate[0] + shifts[0]) % 1.0,
            (coordinate[1] + shifts[1]) % 1.0,
            coordinate[2],
        ]
        for coordinate in fractional
    ]
    needs_review = any(item["crosses_cell_boundary"] for item in axis_summaries.values())
    return {
        "status": "review" if needs_review else "ok",
        "in_plane_axes": axis_summaries,
        "whole_system_translation_fractional": shifts,
        "whole_system_fractional_preview": translated_preview,
        "transform_review": {
            "schema_version": "chem.compute.vasp.adsorption-periodic-review.v1",
            "source_poscar_sha256": structure["source_poscar_sha256"],
            "source_geometry_sha256": _adsorption_geometry_digest(structure, fractional),
            "preview_geometry_sha256": _adsorption_geometry_digest(structure, translated_preview),
            "translation_cartesian_angstrom": frac_to_cart(shifts, structure["lattice"]),
        },
        "preserves_relative_geometry": True,
        "z_coordinates_unchanged": True,
        "writes_structure": False,
    }


def adsorption_vertical_layout(
    structure: JsonDict, adsorbate_indices: list[int], slab_indices: list[int]
) -> JsonDict:
    fractional = structure["fractional"]
    lattice = structure["lattice"]
    slab_z = [fractional[index][2] for index in slab_indices]
    adsorbate_z = [fractional[index][2] for index in adsorbate_indices]
    a, b, c = lattice
    cross_ab = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
    area_ab = math.sqrt(sum(value * value for value in cross_ab))
    cell_volume = abs(
        a[0] * (b[1] * c[2] - b[2] * c[1])
        - a[1] * (b[0] * c[2] - b[2] * c[0])
        + a[2] * (b[0] * c[1] - b[1] * c[0])
    )
    c_height = cell_volume / area_ab if area_ab > 1e-12 else None
    highest_z = max(fractional[index][2] for index in range(len(fractional)))
    vacuum_above = (1.0 - highest_z) * c_height if c_height is not None else None
    above = min(adsorbate_z) > max(slab_z)
    reasons = []
    if not above:
        reasons.append("adsorbate_not_above_substrate_z")
    if highest_z > 1.0 + 1e-8 or highest_z < -1e-8:
        reasons.append("highest_atom_outside_cell_z_range")
    return {
        "status": "review" if reasons else "ok",
        "slab_fractional_z_range": [min(slab_z), max(slab_z)],
        "adsorbate_fractional_z_range": [min(adsorbate_z), max(adsorbate_z)],
        "adsorbate_above_substrate_z": above,
        "highest_atom_fractional_z": highest_z,
        "cell_c_height_angstrom": c_height,
        "vacuum_above_highest_atom_angstrom": vacuum_above,
        "review_reasons": reasons,
        "z_geometry_modified": False,
    }


def adsorption_key_bond_lengths(
    structure: JsonDict, adsorbate_indices: list[int], raw_pairs: object
) -> tuple[list[JsonDict] | None, list[str]]:
    if raw_pairs is None:
        return None, []
    if not isinstance(raw_pairs, list):
        return None, ["adsorbate_bond_pairs_invalid"]
    adsorbate_set = set(adsorbate_indices)
    lengths = []
    problems = []
    seen: set[tuple[int, int]] = set()
    for pair in raw_pairs:
        if (
            not isinstance(pair, (list, tuple))
            or len(pair) != 2
            or any(type(index) is not int for index in pair)
        ):
            problems.append("adsorbate_bond_pairs_invalid")
            continue
        first, second = pair
        normalized = tuple(sorted((first, second)))
        if first == second or not set(normalized).issubset(adsorbate_set):
            problems.append("adsorbate_bond_pair_outside_adsorbate_indices")
            continue
        if normalized in seen:
            problems.append("adsorbate_bond_pairs_duplicate")
            continue
        seen.add(normalized)
        lengths.append(
            {
                "indices": [first, second],
                "elements": [structure["atom_symbols"][first], structure["atom_symbols"][second]],
                "distance_angstrom": minimum_in_plane_image_distance(structure, first, second),
            }
        )
    return lengths, list(dict.fromkeys(problems))


def minimum_in_plane_image_distance(
    structure: JsonDict, first_index: int, second_index: int
) -> float:
    first = structure["fractional"][first_index]
    second = structure["fractional"][second_index]
    fractional_delta = [second[axis] - first[axis] for axis in range(3)]
    lattice = structure["lattice"]
    base_shift_a = -round(fractional_delta[0])
    base_shift_b = -round(fractional_delta[1])
    return min(
        math.sqrt(
            sum(
                (
                    (fractional_delta[0] + shift_a) * lattice[0][axis]
                    + (fractional_delta[1] + shift_b) * lattice[1][axis]
                    + fractional_delta[2] * lattice[2][axis]
                )
                ** 2
                for axis in range(3)
            )
        )
        for shift_a in (base_shift_a - 1, base_shift_a, base_shift_a + 1)
        for shift_b in (base_shift_b - 1, base_shift_b, base_shift_b + 1)
    )


def adsorption_height_summary(
    structure: JsonDict, adsorbate_indices: list[int], slab_indices: list[int]
) -> JsonDict:
    cartesian = structure["cartesian"]
    if not adsorbate_indices or not slab_indices:
        return {"min_height_above_slab": None, "max_slab_z": None, "min_adsorbate_z": None}
    max_slab_z = max(cartesian[index][2] for index in slab_indices)
    min_adsorbate_z = min(cartesian[index][2] for index in adsorbate_indices)
    return {
        "max_slab_z": max_slab_z,
        "min_adsorbate_z": min_adsorbate_z,
        "min_height_above_slab": min_adsorbate_z - max_slab_z,
    }


def nearest_adsorbate_slab_distance(
    structure: JsonDict, adsorbate_indices: list[int], slab_indices: list[int]
) -> float | None:
    if not adsorbate_indices or not slab_indices:
        return None
    nearest = None
    for ads_index in adsorbate_indices:
        for slab_index in slab_indices:
            distance = minimum_in_plane_image_distance(structure, ads_index, slab_index)
            nearest = distance if nearest is None else min(nearest, distance)
    return nearest


def slab_vacuum_thickness(structure: JsonDict) -> float | None:
    cartesian = structure["cartesian"]
    if not cartesian:
        return None
    c_length = math.sqrt(sum(value * value for value in structure["lattice"][2]))
    z_values = [coord[2] for coord in cartesian]
    return c_length - (max(z_values) - min(z_values))


def selective_dynamics_summary(structure: JsonDict, fixed_layer_indices: list[int]) -> JsonDict:
    flags = structure.get("selective_flags") or []
    unfixed = []
    for index in fixed_layer_indices:
        if index < 0 or index >= len(flags) or any(flags[index]):
            unfixed.append(index)
    actual_fixed = (
        [index for index, atom_flags in enumerate(flags) if not any(atom_flags)]
        if structure.get("selective_dynamics")
        else []
    )
    expected_fixed = sorted(set(fixed_layer_indices))
    unexpected_fixed = sorted(set(actual_fixed) - set(expected_fixed))
    return {
        "selective_dynamics": bool(structure.get("selective_dynamics")),
        "fixed_layer_indices": fixed_layer_indices,
        "actual_fixed_indices": actual_fixed,
        "unfixed_requested_indices": unfixed,
        "unexpected_fixed_indices": unexpected_fixed,
        "exact_fixed_mask": actual_fixed == expected_fixed,
    }


def min_lateral_image_distance(structure: JsonDict, adsorbate_indices: list[int]) -> float | None:
    if not adsorbate_indices:
        return None
    fractional = structure["fractional"]
    lattice = structure["lattice"]
    min_distance: float | None = None
    for index in adsorbate_indices:
        frac = fractional[index]
        for shift_a, shift_b in [
            (-1, 0),
            (1, 0),
            (0, -1),
            (0, 1),
            (-1, -1),
            (1, 1),
            (-1, 1),
            (1, -1),
        ]:
            shifted = [frac[0] + shift_a, frac[1] + shift_b, frac[2]]
            delta = [
                (shifted[0] - frac[0]) * lattice[0][axis] + shift_b * lattice[1][axis]
                for axis in range(3)
            ]
            distance = math.sqrt(sum(value * value for value in delta))
            min_distance = distance if min_distance is None else min(min_distance, distance)
    return min_distance


def parse_potcar_symbols(path: Path) -> JsonDict:
    text = path.read_text(encoding="utf-8", errors="replace")
    symbols = []
    for match in re.finditer(r"VRHFIN\s*=\s*([A-Za-z][A-Za-z]?)\s*:", text):
        symbols.append(match.group(1))
    if not symbols:
        for match in re.finditer(r"TITEL\s*=\s*PAW(?:_[A-Z]+)?\s+([A-Za-z][A-Za-z]?)\b", text):
            symbols.append(match.group(1))
    return {"path": str(path), "symbols": symbols, "entry_count": len(symbols)}


def clone_structure(structure: JsonDict) -> JsonDict:
    selective_dynamics = bool(structure.get("selective_dynamics"))
    selective_flags = [list(flags) for flags in structure.get("selective_flags") or []]
    if selective_dynamics and len(selective_flags) != len(structure["atom_symbols"]):
        raise ValueError("selective dynamics flags must match atom count")
    cloned = {
        "symbols": list(structure["symbols"]),
        "counts": list(structure["counts"]),
        "atom_symbols": list(structure["atom_symbols"]),
        "lattice": [list(row) for row in structure["lattice"]],
        "cartesian": [list(row) for row in structure["cartesian"]],
        "fractional": [list(row) for row in structure["fractional"]],
        "coordinate_mode": "cartesian",
        "selective_dynamics": selective_dynamics,
        "selective_flags": selective_flags,
    }
    if structure.get("atom_identity") is not None:
        cloned["atom_identity"] = [dict(item) for item in structure["atom_identity"]]
    return cloned


def stretch_c_to_vacuum(structure: JsonDict, vacuum: float) -> None:
    z_values = [coord[2] for coord in structure["cartesian"]]
    thickness = max(z_values) - min(z_values) if z_values else 0.0
    structure["lattice"][2] = [0.0, 0.0, max(structure["lattice"][2][2], thickness + vacuum)]
    structure["fractional"] = [
        cart_to_frac(coord, structure["lattice"]) for coord in structure["cartesian"]
    ]


def write_poscar(path: Path, structure: JsonDict, title: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if structure.get("selective_dynamics") and len(structure.get("selective_flags") or []) != len(
        structure["atom_symbols"]
    ):
        raise ValueError("selective dynamics flags must match atom count")
    normalized = normalize_structure_order(structure)
    lines = [title, "1.0"]
    lines.extend(" ".join(f"{value:.10g}" for value in row) for row in normalized["lattice"])
    lines.append(" ".join(normalized["symbols"]))
    lines.append(" ".join(str(count) for count in normalized["counts"]))
    if normalized["selective_dynamics"]:
        lines.append("Selective dynamics")
    lines.append("Cartesian")
    if normalized["selective_dynamics"]:
        for coord, flags in zip(
            normalized["cartesian"], normalized["selective_flags"], strict=True
        ):
            line = " ".join(f"{value:.10g}" for value in coord)
            line += " " + " ".join("T" if flag else "F" for flag in flags)
            lines.append(line)
    else:
        lines.extend(
            " ".join(f"{value:.10g}" for value in coord) for coord in normalized["cartesian"]
        )
    write_new_text(path, "\n".join(lines) + "\n", encoding="utf-8")


def structure_builder_candidate_payload(
    *,
    output_path: Path,
    output_structure: JsonDict,
    operation: str,
    parent_paths: list[Path],
    parameters: JsonDict,
    selection_policy: JsonDict,
    extra: JsonDict | None = None,
) -> JsonDict:
    output_hash = file_sha256_ref(output_path)
    parent_refs = [file_sha256_ref(path) for path in parent_paths if path.exists()]
    normalized_parameters = {key: value for key, value in parameters.items() if value is not None}
    fingerprint = structure_candidate_fingerprint(
        output_structure=output_structure,
        output_hash=output_hash,
        operation=operation,
        parameters=normalized_parameters,
    )
    receipt_id = (
        "structure-builder-receipt:"
        + stable_json_hash(
            {
                "operation": operation,
                "parents": parent_refs,
                "output": output_hash,
                "parameters": normalized_parameters,
            }
        )[:16]
    )
    lineage_ref = (
        "structure-builder-lineage:"
        + stable_json_hash(
            {
                "operation": operation,
                "parents": parent_refs,
                "output": output_hash,
            }
        )[:16]
    )
    payload = {
        "builder_receipt": {
            "builder_receipt_id": receipt_id,
            "operation": operation,
            "parent_refs": parent_refs,
            "output_ref": f"structure-candidate:{output_hash.removeprefix('sha256:')[:16]}",
            "output_path": str(output_path),
            "output_hash": output_hash,
            "operation_parameters": normalized_parameters,
            "tool_backend": "chem-structure.local-builder",
            "boundary": "developer-tool builder receipt only; candidate still requires canonical package and task-family gate before engine handoff",
        },
        "lineage": {
            "lineage_ref": lineage_ref,
            "parent_refs": parent_refs,
            "operation": operation,
            "operation_parameters": normalized_parameters,
            "output_ref": f"structure-candidate:{output_hash.removeprefix('sha256:')[:16]}",
            "output_hash": output_hash,
        },
        "fingerprint": fingerprint,
        "selection_policy": {
            **selection_policy,
            "dedupe_key": fingerprint["dedupe_key"],
        },
        "evidence_ceiling": "developer_tool_structure_builder_candidate_only",
        "can_promote_to_success": False,
        "can_promote_to_claim_evidence": False,
        "publication_ready": False,
    }
    if extra:
        payload.update(extra)
    return payload


def structure_candidate_selection_policy(
    *, policy: str, candidate_rank: int, candidate_path: Path
) -> JsonDict:
    return {
        "policy": policy,
        "candidate_rank": candidate_rank,
        "candidate_path": str(candidate_path),
        "dedupe_policy": "content_hash_and_operation_parameters",
        "review_required_before_engine_handoff": True,
    }


def structure_candidate_fingerprint(
    *,
    output_structure: JsonDict,
    output_hash: str,
    operation: str,
    parameters: JsonDict,
) -> JsonDict:
    composition = {
        symbol: int(count)
        for symbol, count in zip(
            output_structure["symbols"], output_structure["counts"], strict=True
        )
    }
    dedupe_key = stable_json_hash(
        {
            "composition": composition,
            "content_hash": output_hash,
            "operation": operation,
            "parameters": parameters,
        }
    )
    return {
        "content_hash": output_hash,
        "composition": composition,
        "atom_count": len(output_structure["cartesian"]),
        "symbols": list(output_structure["symbols"]),
        "counts": list(output_structure["counts"]),
        "operation": operation,
        "dedupe_key": dedupe_key,
    }


def normalize_structure_order(structure: JsonDict) -> JsonDict:
    symbols: list[str] = []
    grouped: dict[str, list[tuple[int, list[float]]]] = {}
    for source_index, (symbol, coord) in enumerate(
        zip(structure["atom_symbols"], structure["cartesian"], strict=True)
    ):
        if symbol not in grouped:
            grouped[symbol] = []
            symbols.append(symbol)
        grouped[symbol].append((source_index, coord))
    source_indices = [source_index for symbol in symbols for source_index, _ in grouped[symbol]]
    cartesian = [coord for symbol in symbols for _, coord in grouped[symbol]]
    selective_dynamics = bool(structure.get("selective_dynamics"))
    source_flags = structure.get("selective_flags") or []
    if selective_dynamics and len(source_flags) != len(structure["atom_symbols"]):
        raise ValueError("selective dynamics flags must match atom count")
    selective_flags = (
        [list(source_flags[index]) for index in source_indices] if selective_dynamics else []
    )
    normalized = {
        "symbols": symbols,
        "counts": [len(grouped[symbol]) for symbol in symbols],
        "atom_symbols": [symbol for symbol in symbols for _ in grouped[symbol]],
        "lattice": structure["lattice"],
        "cartesian": cartesian,
        "source_indices": source_indices,
        "selective_dynamics": selective_dynamics,
        "selective_flags": selective_flags,
    }
    if structure.get("atom_identity") is not None:
        atom_identity = structure["atom_identity"]
        if len(atom_identity) != len(structure["atom_symbols"]):
            raise ValueError("atom identity records must match structure atom count")
        normalized["atom_identity"] = [dict(atom_identity[index]) for index in source_indices]
    return normalized


def add_cartesian_atom(structure: JsonDict, symbol: str, coord: list[float]) -> None:
    structure["atom_symbols"].append(symbol)
    structure["cartesian"].append(coord)
    structure["fractional"].append(cart_to_frac(coord, structure["lattice"]))
    if structure.get("selective_dynamics"):
        structure.setdefault("selective_flags", []).append([True, True, True])
    if symbol not in structure["symbols"]:
        structure["symbols"].append(symbol)
        structure["counts"].append(0)
    structure["counts"][structure["symbols"].index(symbol)] += 1


def remove_atom(structure: JsonDict, site_index: int) -> None:
    if site_index < 0 or site_index >= len(structure["atom_symbols"]):
        raise ValueError(f"site_index out of range: {site_index}")
    symbol = structure["atom_symbols"].pop(site_index)
    structure["cartesian"].pop(site_index)
    structure["fractional"].pop(site_index)
    if structure.get("selective_dynamics"):
        structure["selective_flags"].pop(site_index)
    if structure.get("atom_identity") is not None:
        structure["atom_identity"].pop(site_index)
    symbol_index = structure["symbols"].index(symbol)
    structure["counts"][symbol_index] -= 1
    if structure["counts"][symbol_index] == 0:
        structure["symbols"].pop(symbol_index)
        structure["counts"].pop(symbol_index)


def replace_atom(structure: JsonDict, site_index: int, symbol: str) -> None:
    if site_index < 0 or site_index >= len(structure["atom_symbols"]):
        raise ValueError(f"site_index out of range: {site_index}")
    old_symbol = structure["atom_symbols"][site_index]
    structure["atom_symbols"][site_index] = symbol
    old_index = structure["symbols"].index(old_symbol)
    structure["counts"][old_index] -= 1
    if structure["counts"][old_index] == 0:
        structure["symbols"].pop(old_index)
        structure["counts"].pop(old_index)
    if symbol not in structure["symbols"]:
        structure["symbols"].append(symbol)
        structure["counts"].append(0)
    structure["counts"][structure["symbols"].index(symbol)] += 1


def read_adsorbate_atoms(path: Path) -> list[tuple[str, list[float]]]:
    if path.suffix.lower() == ".xyz":
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        atoms = []
        for line in lines[2:]:
            parts = line.split()
            if len(parts) >= 4:
                atoms.append((parts[0], [float(parts[1]), float(parts[2]), float(parts[3])]))
        if atoms:
            return atoms
    structure = parse_poscar(path)
    return list(zip(structure["atom_symbols"], structure["cartesian"], strict=True))


def adsorption_site_anchor(
    structure: JsonDict,
    site: str,
    *,
    top_indices: list[int] | None = None,
    surface_normal: list[float] | None = None,
) -> list[float]:
    cartesian = structure["cartesian"]
    site = site.lower()
    if not cartesian:
        return [0.0, 0.0, 0.0]
    if top_indices:
        normal = surface_normal or [0.0, 0.0, 1.0]
        top_atoms = sorted(
            (cartesian[index] for index in top_indices),
            key=lambda coord: sum(coord[axis] * normal[axis] for axis in range(3)),
            reverse=True,
        )
        if site == "top":
            return list(top_atoms[0])
        if site == "bridge" and len(top_atoms) >= 2:
            return [(top_atoms[0][axis] + top_atoms[1][axis]) / 2 for axis in range(3)]
        return [sum(coord[axis] for coord in top_atoms) / len(top_atoms) for axis in range(3)]
    top_atom = max(cartesian, key=lambda coord: coord[2])
    if site == "top":
        return [top_atom[0], top_atom[1], 0.0]
    if site == "bridge" and len(cartesian) >= 2:
        second = sorted(cartesian, key=lambda coord: coord[2], reverse=True)[1]
        return [(top_atom[0] + second[0]) / 2, (top_atom[1] + second[1]) / 2, 0.0]
    x_center = sum(coord[0] for coord in cartesian) / len(cartesian)
    y_center = sum(coord[1] for coord in cartesian) / len(cartesian)
    return [x_center, y_center, 0.0]


def safe_name(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "_", value).strip("_") or "candidate"


def structure_from_smiles(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("from_smiles", arguments)


def structure_from_pubchem(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("from_pubchem", arguments)


def structure_conformer_search(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("conformer_search", arguments)


def structure_mmff_optimize(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("mmff_optimize", arguments)


def structure_check_bond_lengths(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("check_bond_lengths", arguments)


def structure_check_clashes(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("check_clashes", arguments)


def structure_check_connectivity(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("check_connectivity", arguments)


def structure_align_atom_order(arguments: JsonDict) -> JsonDict:
    return run_rdkit_bridge("align_atom_order", arguments)


def structure_align_qst_endpoints(arguments: JsonDict) -> JsonDict:
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    outputs = []
    for key, name, mapping_key in [
        ("reactant_path", "reactant.xyz", None),
        ("product_path", "product.xyz", "product_atom_mapping"),
        ("ts_guess_path", "ts_guess.xyz", "ts_guess_atom_mapping"),
    ]:
        if arguments.get(key):
            target = output_dir / name
            bridge_arguments = {
                "reference_path": arguments["reactant_path"],
                "target_path": arguments[key],
                "output_path": str(target),
            }
            if key == "reactant_path":
                bridge_arguments["atom_mapping"] = list(
                    range(len(read_xyz_frames(Path(arguments[key]))[0]))
                )
            elif mapping_key and arguments.get(mapping_key) is not None:
                bridge_arguments["atom_mapping"] = arguments[mapping_key]
            payload = run_rdkit_bridge(
                "align_atom_order",
                bridge_arguments,
            )
            if key == "reactant_path":
                payload["mapping_basis"] = "same_reference_source_identity"
            outputs.append(payload)
    blockers = [item for item in outputs if item.get("status") == "BLOCK"]
    return structure_boundary(
        {"output_dir": str(output_dir), "outputs": outputs},
        status="BLOCK" if blockers else "ok",
        side_effect_level="P2_local_file_write",
    )


def structure_extract_scan_endpoint(arguments: JsonDict) -> JsonDict:
    trajectory = Path(str(arguments["trajectory_path"])).resolve()
    output = Path(str(arguments["output_path"])).absolute()
    frames = read_xyz_frames(trajectory)
    frame_index = int(arguments.get("frame_index") or -1)
    frame = frames[frame_index]
    write_xyz_frame(output, frame)
    return structure_boundary(
        {
            "trajectory_path": str(trajectory),
            "output_path": str(output),
            "frame_index": frame_index,
        },
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def structure_displace_along_imaginary_mode(arguments: JsonDict) -> JsonDict:
    structure_path = Path(str(arguments["structure_path"])).resolve()
    output_path = Path(str(arguments["output_path"])).absolute()
    frames = read_xyz_frames(structure_path)
    atoms = frames[0]
    vectors = arguments.get("mode_vectors") or []
    amplitude = float(arguments.get("amplitude") or 0.1)
    if len(vectors) != len(atoms):
        return structure_boundary(
            {
                "blockers": ["mode_vector_count_mismatch"],
                "atom_count": len(atoms),
                "vector_count": len(vectors),
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    displaced = []
    for (symbol, coord), vector in zip(atoms, vectors, strict=True):
        displaced.append(
            (
                symbol,
                [
                    coord[0] + amplitude * float(vector[0]),
                    coord[1] + amplitude * float(vector[1]),
                    coord[2] + amplitude * float(vector[2]),
                ],
            )
        )
    write_xyz_frame(output_path, displaced)
    return structure_boundary(
        {"output_path": str(output_path), "atom_count": len(displaced)},
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def structure_build_reaction_complex(arguments: JsonDict) -> JsonDict:
    fragments = [Path(str(path)).resolve() for path in arguments.get("fragment_paths") or []]
    if len(fragments) < 2:
        return structure_boundary(
            {"blockers": ["at_least_two_fragments_required"]},
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    separation = float(arguments.get("separation") or 3.0)
    output_path = Path(str(arguments["output_path"])).absolute()
    combined = []
    offset = 0.0
    for fragment in fragments:
        atoms = read_xyz_frames(fragment)[0]
        for symbol, coord in atoms:
            combined.append((symbol, [coord[0] + offset, coord[1], coord[2]]))
        offset += separation
    write_xyz_frame(output_path, combined)
    return structure_boundary(
        {
            "output_path": str(output_path),
            "atom_count": len(combined),
            "fragment_count": len(fragments),
        },
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def structure_build_surface_adsorbate(arguments: JsonDict) -> JsonDict:
    slab_path = Path(str(arguments["slab_path"])).resolve()
    adsorbate_path = Path(str(arguments["adsorbate_path"])).resolve()
    output_dir = Path(str(arguments["output_dir"])).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    if slab_path.suffix.lower() != ".xyz":
        return structure_build_adsorption_sites(arguments)

    slab_atoms = read_xyz_frames(slab_path)[0]
    adsorbate_atoms = read_adsorbate_atoms(adsorbate_path)
    site_types = [str(site) for site in arguments.get("site_types") or ["top"]]
    height = float(arguments.get("height") or 1.8)
    top_z = max((coord[2] for _symbol, coord in slab_atoms), default=0.0)
    anchors = {
        "top": slab_atoms[0][1] if slab_atoms else [0.0, 0.0, 0.0],
        "ontop": slab_atoms[0][1] if slab_atoms else [0.0, 0.0, 0.0],
        "bridge": [
            sum(coord[0] for _symbol, coord in slab_atoms[:2]) / max(1, min(2, len(slab_atoms))),
            sum(coord[1] for _symbol, coord in slab_atoms[:2]) / max(1, min(2, len(slab_atoms))),
            top_z,
        ],
        "hollow": [
            sum(coord[0] for _symbol, coord in slab_atoms[:3]) / max(1, min(3, len(slab_atoms))),
            sum(coord[1] for _symbol, coord in slab_atoms[:3]) / max(1, min(3, len(slab_atoms))),
            top_z,
        ],
    }
    candidates = []
    for index, site in enumerate(site_types):
        anchor = anchors.get(site.lower(), anchors["top"])
        combined = [(symbol, list(coord)) for symbol, coord in slab_atoms]
        for symbol, coord in adsorbate_atoms:
            combined.append(
                (symbol, [anchor[0] + coord[0], anchor[1] + coord[1], top_z + height + coord[2]])
            )
        path = output_dir / f"surface_adsorbate_{index:02d}_{safe_name(site)}.xyz"
        write_xyz_frame(path, combined)
        candidates.append(
            {
                "site_type": site,
                "path": str(path),
                "format": "xyz",
                "adsorbate_indices": list(range(len(slab_atoms), len(combined))),
            }
        )
    manifest = output_dir / "surface_adsorbate_candidates.json"
    write_new_text(manifest, json.dumps({"candidates": candidates}, indent=2), encoding="utf-8")
    return structure_boundary(
        {
            "slab_path": str(slab_path),
            "adsorbate_path": str(adsorbate_path),
            "output_dir": str(output_dir),
            "candidates": candidates,
            "manifest_path": str(manifest),
            "output_refs": [str(manifest), *[item["path"] for item in candidates]],
        },
        status="ok",
        side_effect_level="P2_local_file_write",
    )


def run_rdkit_bridge(action: str, arguments: JsonDict) -> JsonDict:
    payload = json.dumps({"action": action, "arguments": arguments}, ensure_ascii=False)
    code = r"""
import json
import math
import sys
from pathlib import Path

def boundary(payload, status="ok", side_effect_level="P2_local_file_write"):
    return {
        "status": status,
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "side_effect_level": side_effect_level,
        "publication_ready": False,
        "can_promote_to_success": False,
        "provenance": {"engine": "rdkit", "boundary": "structure helper result only"},
        **payload,
    }

def write_xyz(path, atoms):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [str(len(atoms)), "generated by Chem Compute RDKit bridge"]
    for symbol, coord in atoms:
        lines.append(f"{symbol} {coord[0]:.10f} {coord[1]:.10f} {coord[2]:.10f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

def read_xyz(path):
    lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    count = int(lines[0].strip())
    atoms = []
    for line in lines[2:2 + count]:
        parts = line.split()
        atoms.append((parts[0], [float(parts[1]), float(parts[2]), float(parts[3])]))
    if len(atoms) != count:
        raise ValueError("xyz_atom_count_mismatch")
    return atoms, {"input_format": "xyz", "periodic": False, "lattice": None}

def read_poscar(path):
    lines = [line.strip() for line in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()]
    if len(lines) < 8:
        raise ValueError("poscar_too_short")
    scale = float(lines[1].split()[0])
    lattice = [[float(value) * scale for value in lines[index].split()[:3]] for index in range(2, 5)]
    symbols = lines[5].split()
    counts_line = lines[6].split()
    try:
        counts = [int(float(value)) for value in counts_line]
    except ValueError as exc:
        raise ValueError("poscar_symbol_count_line_invalid") from exc
    if len(symbols) != len(counts) or not symbols or sum(counts) < 1:
        raise ValueError("poscar_symbol_count_mismatch")
    cursor = 7
    if lines[cursor].lower().startswith("s"):
        cursor += 1
    coordinate_mode = lines[cursor].lower()
    cursor += 1
    atom_count = sum(counts)
    if len(lines) < cursor + atom_count:
        raise ValueError("poscar_coordinates_missing")
    fractional = []
    for index in range(atom_count):
        parts = lines[cursor + index].split()
        if len(parts) < 3:
            raise ValueError("poscar_coordinate_invalid")
        fractional.append([float(value) for value in parts[:3]])
    if coordinate_mode.startswith("d"):
        cartesian = [
            [
                frac[0] * lattice[0][axis]
                + frac[1] * lattice[1][axis]
                + frac[2] * lattice[2][axis]
                for axis in range(3)
            ]
            for frac in fractional
        ]
    elif coordinate_mode.startswith(("c", "k")):
        cartesian = [[value * scale for value in coord] for coord in fractional]
    else:
        raise ValueError("poscar_coordinate_mode_invalid")
    atom_symbols = [symbol for symbol, count in zip(symbols, counts) for _ in range(count)]
    return list(zip(atom_symbols, cartesian)), {
        "input_format": "poscar",
        "periodic": True,
        "lattice": lattice,
    }

def read_structure(path, input_format=None):
    requested = str(input_format or "").strip().lower()
    name = Path(path).name.lower()
    if requested and requested not in {"xyz", "poscar", "vasp", "contcar"}:
        raise ValueError(f"unsupported_structure_format:{requested}")
    if requested == "xyz":
        return read_xyz(path)
    if requested in {"poscar", "vasp", "contcar"} or (
        not requested and name in {"poscar", "contcar"}
    ):
        return read_poscar(path)
    return read_xyz(path)

request = json.loads(sys.argv[1])
action = request["action"]
args = request["arguments"]
try:
    from rdkit import Chem
    if action in {"check_bond_lengths", "check_clashes", "check_connectivity"}:
        atoms, structure_info = read_structure(
            args["structure_path"], args.get("input_format")
        )
        periodic_atoms = None
        if structure_info["periodic"]:
            from ase import Atoms as ASEAtoms

            periodic_atoms = ASEAtoms(
                symbols=[symbol for symbol, _coord in atoms],
                positions=[coord for _symbol, coord in atoms],
                cell=structure_info["lattice"],
                pbc=True,
            )
        distances = []
        for i, (_si, ci) in enumerate(atoms):
            for j, (_sj, cj) in enumerate(atoms):
                if j <= i:
                    continue
                d = (
                    float(periodic_atoms.get_distance(i, j, mic=True))
                    if periodic_atoms is not None
                    else math.dist(ci, cj)
                )
                distances.append((i, j, d))
        min_distance = min((d for _i, _j, d in distances), default=None)
        max_distance = max((d for _i, _j, d in distances), default=None)
        periodic_table = Chem.GetPeriodicTable()
        covalent_radii = []
        for symbol, _coord in atoms:
            atomic_number = periodic_table.GetAtomicNumber(symbol)
            if not atomic_number:
                raise ValueError(f"unknown_element:{symbol}")
            radius = float(periodic_table.GetRcovalent(atomic_number))
            covalent_radii.append(radius if radius > 0 else 0.8)
        bond_pairs = [
            (i, j, d)
            for i, j, d in distances
            if d <= covalent_radii[i] + covalent_radii[j] + 0.45
        ]
        adjacency = {index: set() for index in range(len(atoms))}
        for i, j, _d in bond_pairs:
            adjacency[i].add(j)
            adjacency[j].add(i)
        component_indices = []
        unseen = set(adjacency)
        while unseen:
            root = min(unseen)
            pending = [root]
            component = []
            unseen.remove(root)
            while pending:
                current = pending.pop()
                component.append(current)
                for neighbor in adjacency[current] & unseen:
                    unseen.remove(neighbor)
                    pending.append(neighbor)
            component_indices.append(sorted(component))
        component_indices.sort(key=lambda item: (item[0], len(item)))
        component_by_index = {
            source_index: component_id
            for component_id, indices in enumerate(component_indices)
            for source_index in indices
        }
        component_records = []
        for component_id, indices in enumerate(component_indices):
            element_counts = {}
            for source_index in indices:
                symbol = atoms[source_index][0]
                element_counts[symbol] = element_counts.get(symbol, 0) + 1
            component_records.append(
                {
                    "component_id": component_id,
                    "source_indices": indices,
                    "element_counts": dict(sorted(element_counts.items())),
                }
            )
        source_atom_mapping = [
            {
                "source_index": source_index,
                "element": symbol,
                "coordinates_angstrom": coord,
                "component_id": component_by_index[source_index],
            }
            for source_index, (symbol, coord) in enumerate(atoms)
        ]
        blockers = []
        warnings = []
        if structure_info["periodic"]:
            warnings.extend(
                [
                    "periodic_minimum_image_used",
                    "periodic_cell_slab_or_bulk_morphology_not_inferred",
                ]
            )
        if action == "check_clashes":
            threshold = float(args.get("min_distance") or 0.55)
            if min_distance is not None and min_distance < threshold:
                blockers.append("short_contact_clash")
        if action == "check_bond_lengths":
            low = float(args.get("min_bond_length") or 0.5)
            high = float(args.get("max_bond_length") or 2.5)
            if any(d < low or d > high for _i, _j, d in bond_pairs):
                blockers.append("bond_length_outlier")
        print(json.dumps(boundary({
            "structure_path": args["structure_path"],
            "input_format": structure_info["input_format"],
            "periodic": structure_info["periodic"],
            "input_refs": [args["structure_path"]],
            "atom_count": len(atoms),
            "pair_count": len(distances),
            "bond_count": len(bond_pairs),
            "min_distance": min_distance,
            "max_distance": max_distance,
            "component_count": len(component_indices),
            "identity_record": {
                "record_version": "chem.structure.connectivity_identity.v1",
                "scope": "all_input_atoms_distance_derived_connectivity_only",
                "structure_kind": (
                    "unclassified_periodic_cell"
                    if structure_info["periodic"]
                    else "finite_coordinate_structure"
                ),
                "chemical_identity_status": (
                    "not_assessed_for_periodic_cell"
                    if structure_info["periodic"]
                    else "connectivity_candidate_only"
                ),
                "source_atom_order": "input_record_order_zero_based",
                "source_atom_mapping": source_atom_mapping,
                "components": component_records,
                "adsorbate_scope": {
                    "status": "not_separated",
                    "reason": "this_tool_has_no_explicit_adsorbate_atom_map",
                },
                "candidate_bonds": [
                    {
                        "source_index_i": i,
                        "source_index_j": j,
                        "distance_angstrom": round(distance, 8),
                    }
                    for i, j, distance in bond_pairs
                ],
                "periodic_boundary": {
                    "periodic": structure_info["periodic"],
                    "minimum_image_applied": structure_info["periodic"],
                    "cell_angstrom": structure_info.get("lattice"),
                },
                "charge": {"value": None, "presence": "not_parsed_by_this_path"},
                "spin_multiplicity": {
                    "value": None,
                    "presence": "not_parsed_by_this_path",
                },
                "chemical_name": "not_assessed",
                "protonation_state": "not_assessed",
                "tautomer": "not_assessed",
                "confidence": {
                    "level": "low",
                    "basis": "element labels and distance-derived covalent-radius graph",
                },
                "human_review_required": True,
                "review_ceiling": "connectivity_candidate_only_manual_chemical_review_required",
            },
            "warnings": warnings,
            "blockers": blockers,
        }, status="ok" if not blockers else "REVIEW", side_effect_level="P0_readonly")))
        sys.exit(0)
    if action == "align_atom_order":
        reference, _reference_info = read_structure(
            args["reference_path"], args.get("input_format")
        )
        target, _target_info = read_structure(args["target_path"], args.get("input_format"))
        ref_symbols = [symbol for symbol, _coord in reference]
        if len(target) != len(reference):
            print(json.dumps(boundary({"blockers": ["atom_count_mismatch"]}, status="BLOCK", side_effect_level="P0_readonly")))
            sys.exit(0)
        explicit_mapping = args.get("atom_mapping")
        if explicit_mapping is None:
            target_indices_by_element = {}
            for source_index, (symbol, _coord) in enumerate(target):
                target_indices_by_element.setdefault(symbol, []).append(source_index)
            if any(len(indices) != 1 for indices in target_indices_by_element.values()):
                print(json.dumps(boundary({"blockers": ["same_element_mapping_ambiguous_requires_explicit_atom_mapping"], "mapping_status": "unresolved"}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            if set(ref_symbols) != set(target_indices_by_element):
                print(json.dumps(boundary({"blockers": ["element_sequence_mismatch"]}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            mapping = [target_indices_by_element[symbol][0] for symbol in ref_symbols]
            mapping_basis = "unique_element_labels"
        else:
            if (
                not isinstance(explicit_mapping, list)
                or len(explicit_mapping) != len(reference)
                or any(type(index) is not int for index in explicit_mapping)
                or sorted(explicit_mapping) != list(range(len(target)))
            ):
                print(json.dumps(boundary({"blockers": ["explicit_atom_mapping_invalid"]}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            mapping = explicit_mapping
            if any(
                target[target_index][0] != ref_symbols[reference_index]
                for reference_index, target_index in enumerate(mapping)
            ):
                print(json.dumps(boundary({"blockers": ["explicit_atom_mapping_element_mismatch"]}, status="BLOCK", side_effect_level="P0_readonly")))
                sys.exit(0)
            mapping_basis = "caller_supplied_zero_based_atom_mapping"
        aligned = [target[target_index] for target_index in mapping]
        write_xyz(args["output_path"], aligned)
        print(json.dumps(boundary({
            "output_path": args["output_path"],
            "atom_count": len(aligned),
            "output_refs": [args["output_path"]],
            "mapping_status": "mapped_for_ordering_only",
            "mapping_basis": mapping_basis,
            "atom_mapping": [
                {
                    "reference_index": reference_index,
                    "source_index": target_index,
                    "element": ref_symbols[reference_index],
                }
                for reference_index, target_index in enumerate(mapping)
            ],
            "identity_confidence": "low_requires_human_review",
            "review_ceiling": "atom_ordering_only_no_chemical_identity_claim",
        })))
        sys.exit(0)
    print(json.dumps(boundary({"blockers": ["unsupported_action"], "action": action}, status="BLOCK", side_effect_level="P0_readonly")))
except Exception as exc:
    print(json.dumps(boundary({"blockers": ["rdkit_bridge_exception"], "error": type(exc).__name__ + ": " + str(exc)}, status="BLOCK", side_effect_level="P0_readonly")))
"""
    molecular_actions = {
        "from_smiles",
        "from_pubchem",
        "conformer_search",
        "mmff_optimize",
        "inspect_xyz",
    }
    command = (
        [MAIN_PYTHON, str(Path(__file__).with_name("rdkit_molecules.py")), payload]
        if action in molecular_actions
        else [MAIN_PYTHON, "-c", code, payload]
    )
    result = run_process(
        command=command,
        workdir=str(
            Path(
                str(
                    arguments.get("output_path")
                    or arguments.get("target_path")
                    or arguments.get("input_path")
                    or tempfile.gettempdir()
                )
            )
            .resolve()
            .parent
        ),
        timeout_seconds=int(arguments.get("timeout_seconds") or 120),
        expected_outputs=[str(arguments["output_path"])] if arguments.get("output_path") else [],
        tool_id=f"rdkit-{action}",
        env_id="main-python",
        side_effect_level="P2_local_file_write",
        qualification_boundary="RDKit structure helper result only",
    )
    stdout = str(result.get("stdout") or "").strip()
    try:
        payload_out = json.loads(stdout.splitlines()[-1]) if stdout else {}
    except json.JSONDecodeError:
        payload_out = {
            "status": "BLOCK",
            "blockers": ["rdkit_bridge_invalid_json"],
            "stdout": stdout,
        }
    if result.get("status") != "completed" or not payload_out:
        payload_out = structure_boundary(
            {
                "blockers": ["rdkit_bridge_process_failed"],
                "failure_class": result.get("failure_class"),
            },
            status="BLOCK",
            side_effect_level="P0_readonly",
        )
    payload_out["execution"] = result
    return payload_out


def structure_boundary(payload: JsonDict, *, status: str, side_effect_level: str) -> JsonDict:
    return {
        "status": status,
        "warnings": payload.pop("warnings", []),
        "blockers": payload.pop("blockers", []),
        "input_refs": payload.pop("input_refs", []),
        "output_refs": payload.pop("output_refs", []),
        "side_effect_level": side_effect_level,
        "publication_ready": False,
        "can_promote_to_success": False,
        "provenance": {"engine": "chem-structure", "boundary": "structure helper result only"},
        **payload,
    }


def read_xyz_frames(path: Path) -> list[list[tuple[str, list[float]]]]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    frames = []
    index = 0
    while index < len(lines):
        if not lines[index].strip():
            index += 1
            continue
        count = int(lines[index].strip())
        atoms = []
        for line in lines[index + 2 : index + 2 + count]:
            parts = line.split()
            atoms.append((parts[0], [float(parts[1]), float(parts[2]), float(parts[3])]))
        frames.append(atoms)
        index += count + 2
    if not frames:
        raise ValueError(f"no XYZ frames found in {path}")
    return frames


def write_xyz_frame(path: Path, atoms: list[tuple[str, list[float]]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [str(len(atoms)), "generated by Chem Compute structure helper"]
    for symbol, coord in atoms:
        lines.append(f"{symbol} {coord[0]:.10f} {coord[1]:.10f} {coord[2]:.10f}")
    write_new_text(path, "\n".join(lines) + "\n", encoding="utf-8")
