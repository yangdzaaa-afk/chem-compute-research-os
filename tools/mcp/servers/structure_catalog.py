"""Structure tool declarations; handlers are supplied by the existing service aggregator."""

from __future__ import annotations

from typing import Any

from chem_mcp_shared import JsonDict, ToolSpec, object_schema

from servers.adsorption_policy_schema import adsorption_policy_schema_properties


def _structure_review_request_input_schema(_handlers: dict[str, Any]) -> JsonDict:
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


def tools(_handlers: dict[str, Any]) -> list[ToolSpec]:
    return [
        *source_tools(_handlers),
        *geometry_tools(_handlers),
        *molecule_tools(_handlers),
    ]


def source_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="structure_profile",
            description="Return available structure preparation commands and Python libraries.",
            input_schema=object_schema({}),
            handler=_handlers["structure_profile"],
        ),
        ToolSpec(
            name="structure_python_probe",
            description="Probe pymatgen and ASE import availability in the audited main Python environment.",
            input_schema=object_schema(
                {"timeout_seconds": {"type": "integer", "minimum": 1, "maximum": 300}}
            ),
            handler=_handlers["structure_python_probe"],
        ),
        ToolSpec(
            name="structure_provider_catalog",
            description="List governed structure and molecule source providers with auth refs and evidence ceilings.",
            input_schema=object_schema({}),
            handler=_handlers["structure_provider_catalog"],
        ),
        ToolSpec(
            name="mp_status",
            description=(
                "Check Materials Project SDK, API key, network reachability, and live "
                "authentication independently."
            ),
            input_schema=object_schema({}),
            handler=_handlers["mp_status"],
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
            handler=_handlers["mp_search"],
        ),
        ToolSpec(
            name="mp_fetch",
            description=(
                "Fetch one Materials Project material by MP ID, formula, or chemical system."
            ),
            input_schema=object_schema(
                {"idx": {"type": "string", "minLength": 1}}, required=["idx"]
            ),
            handler=_handlers["mp_fetch"],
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
            handler=_handlers["mp_fetch_many"],
        ),
        ToolSpec(
            name="mp_fetch_all",
            description=(
                "Fetch the Materials Project summary collection with the official MP MCP "
                "metadata fields. This can return a very large result."
            ),
            input_schema=object_schema({}),
            handler=_handlers["mp_fetch_all"],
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
            handler=_handlers["mp_get_phase_diagram_from_elements"],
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
            handler=_handlers["structure_resolve_source_record"],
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
            handler=_handlers["structure_prepare_canonical_package"],
        ),
        ToolSpec(
            name="structure_review_vasp",
            description="Run the one-step authority-backed VASP dual-render review when the configured provider performs its own model calls.",
            input_schema=_structure_review_request_input_schema(_handlers),
            handler=_handlers["structure_review_vasp"],
        ),
        ToolSpec(
            name="structure_review_prepare_vasp",
            description="Render and persist one project-bound VASP structure review packet, then return the exact three Codex reviewer prompts, strict output schema, evidence bindings, and PNG images. After independently completing all three reviews, call structure_review_finalize_vasp.",
            input_schema=_structure_review_request_input_schema(_handlers),
            handler=_handlers["structure_review_prepare_vasp"],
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
            handler=_handlers["structure_review_finalize_vasp"],
        ),
    ]


def geometry_tools(_handlers) -> list[ToolSpec]:
    return [
        ToolSpec(
            name="structure_convert_with_ase",
            description="Convert structures, select one frame, or concatenate trajectories using ASE.",
            input_schema=object_schema(
                {
                    "input_path": {"type": "string"},
                    "append_input_paths": {
                        "type": "array",
                        "items": {"type": "string"},
                        "minItems": 1,
                        "maxItems": 16,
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
            handler=_handlers["structure_convert_with_ase"],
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
            handler=_handlers["structure_build_bulk_with_ase"],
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
            handler=_handlers["structure_run_atomsk"],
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
            handler=_handlers["structure_run_packmol"],
        ),
        ToolSpec(
            name="structure_adsorption_preflight",
            description="Strictly validate an adsorption POSCAR and report explicit-index geometry, periodic-boundary, layout, fixed-mask, and key-bond diagnostics without modifying the structure.",
            input_schema=object_schema(
                {
                    **adsorption_policy_schema_properties(),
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
            handler=_handlers["structure_adsorption_preflight"],
        ),
        ToolSpec(
            name="structure_adsorption_batch_preflight",
            description="Run adsorption preflight over multiple POSCAR/CONTCAR structures with shared constraints.",
            input_schema=object_schema(
                {
                    **adsorption_policy_schema_properties(),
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
            handler=_handlers["structure_adsorption_batch_preflight"],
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
            handler=_handlers["structure_remote_adsorption_batch_preflight"],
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
            handler=_handlers["structure_build_slab"],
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
            handler=_handlers["structure_build_adsorption_sites"],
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
            handler=_handlers["structure_build_interface"],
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
            handler=_handlers["structure_build_defect"],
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
            handler=_handlers["structure_build_dopant"],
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
            handler=_handlers["structure_build_vacancy_interstitial"],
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
            handler=_handlers["structure_batch_generate_candidates"],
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
            handler=_handlers["structure_scientific_preflight_by_task_family"],
        ),
    ]


def molecule_tools(_handlers) -> list[ToolSpec]:
    return [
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
            handler=_handlers["structure_from_smiles"],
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
            handler=_handlers["structure_from_pubchem"],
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
            handler=_handlers["structure_conformer_search"],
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
            handler=_handlers["structure_mmff_optimize"],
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
            handler=_handlers["structure_check_bond_lengths"],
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
            handler=_handlers["structure_check_clashes"],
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
            handler=_handlers["structure_check_connectivity"],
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
            handler=_handlers["structure_align_atom_order"],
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
            handler=_handlers["structure_align_qst_endpoints"],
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
            handler=_handlers["structure_extract_scan_endpoint"],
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
            handler=_handlers["structure_displace_along_imaginary_mode"],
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
            handler=_handlers["structure_build_reaction_complex"],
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
            handler=_handlers["structure_build_surface_adsorbate"],
        ),
    ]
