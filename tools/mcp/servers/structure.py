from __future__ import annotations

from chem_mcp_shared import (
    JsonDict,
    ToolSpec,
    run_process,
)

from servers.structure_adsorption_checks import (
    adsorption_batch_consistency_summary as adsorption_batch_consistency_summary,
)
from servers.structure_adsorption_checks import (
    explicit_adsorption_atom_sets as explicit_adsorption_atom_sets,
)
from servers.structure_adsorption_checks import join_remote_path as join_remote_path
from servers.structure_adsorption_checks import (
    normalize_structure_model_type as normalize_structure_model_type,
)
from servers.structure_adsorption_checks import safe_snapshot_name as safe_snapshot_name
from servers.structure_adsorption_checks import (
    snapshot_structure_remote_workdir as snapshot_structure_remote_workdir,
)
from servers.structure_adsorption_checks import (
    structure_adsorption_batch_preflight as structure_adsorption_batch_preflight,
)
from servers.structure_adsorption_checks import (
    structure_adsorption_preflight as structure_adsorption_preflight,
)
from servers.structure_adsorption_checks import (
    structure_remote_adsorption_batch_preflight as structure_remote_adsorption_batch_preflight,
)
from servers.structure_adsorption_checks import unique_lists as unique_lists
from servers.structure_builders import (
    structure_batch_generate_candidates as implementation_structure_batch_generate_candidates,
)
from servers.structure_builders import structure_build_defect as structure_build_defect
from servers.structure_builders import structure_build_dopant as structure_build_dopant
from servers.structure_builders import structure_build_interface as structure_build_interface
from servers.structure_builders import (
    structure_build_vacancy_interstitial as structure_build_vacancy_interstitial,
)
from servers.structure_builders import (
    structure_scientific_preflight_by_task_family as structure_scientific_preflight_by_task_family,
)
from servers.structure_candidate_identity import (
    structure_builder_candidate_payload as structure_builder_candidate_payload,
)
from servers.structure_candidate_identity import (
    structure_candidate_fingerprint as structure_candidate_fingerprint,
)
from servers.structure_candidate_identity import (
    structure_candidate_selection_policy as structure_candidate_selection_policy,
)
from servers.structure_catalog import (
    _structure_review_request_input_schema as catalog__structure_review_request_input_schema,
)
from servers.structure_catalog import tools as catalog_tools
from servers.structure_geometry import _adsorption_geometry_digest as _adsorption_geometry_digest
from servers.structure_geometry import adsorption_height_summary as adsorption_height_summary
from servers.structure_geometry import adsorption_key_bond_lengths as adsorption_key_bond_lengths
from servers.structure_geometry import (
    adsorption_periodic_representation as adsorption_periodic_representation,
)
from servers.structure_geometry import adsorption_vertical_layout as adsorption_vertical_layout
from servers.structure_geometry import min_lateral_image_distance as min_lateral_image_distance
from servers.structure_geometry import (
    minimum_in_plane_image_distance as minimum_in_plane_image_distance,
)
from servers.structure_geometry import (
    nearest_adsorbate_slab_distance as nearest_adsorbate_slab_distance,
)
from servers.structure_geometry import selective_dynamics_summary as selective_dynamics_summary
from servers.structure_geometry import slab_vacuum_thickness as slab_vacuum_thickness
from servers.structure_io import _ASE_EXCLUSIVE_WRITE as _ASE_EXCLUSIVE_WRITE
from servers.structure_io import MAIN_PYTHON as MAIN_PYTHON
from servers.structure_io import PYTHON_SNIPPET as PYTHON_SNIPPET
from servers.structure_io import packmol_binary_path as packmol_binary_path
from servers.structure_io import (
    structure_build_bulk_with_ase as implementation_structure_build_bulk_with_ase,
)
from servers.structure_io import (
    structure_convert_with_ase as implementation_structure_convert_with_ase,
)
from servers.structure_io import structure_python_probe as implementation_structure_python_probe
from servers.structure_io import structure_run_atomsk as implementation_structure_run_atomsk
from servers.structure_io import structure_run_packmol as implementation_structure_run_packmol
from servers.structure_materials_project import (
    _materials_project_mcp_call as _materials_project_mcp_call,
)
from servers.structure_materials_project import (
    _materials_project_sdk_installed as _materials_project_sdk_installed,
)
from servers.structure_materials_project import (
    _probe_materials_project_authentication as _probe_materials_project_authentication,
)
from servers.structure_materials_project import (
    _probe_materials_project_network as _probe_materials_project_network,
)
from servers.structure_materials_project import (
    _serialize_materials_project_result as _serialize_materials_project_result,
)
from servers.structure_materials_project import mp_fetch as mp_fetch
from servers.structure_materials_project import mp_fetch_all as mp_fetch_all
from servers.structure_materials_project import mp_fetch_many as mp_fetch_many
from servers.structure_materials_project import (
    mp_get_phase_diagram_from_elements as mp_get_phase_diagram_from_elements,
)
from servers.structure_materials_project import mp_search as mp_search
from servers.structure_materials_project import mp_status as mp_status
from servers.structure_molecules import run_rdkit_bridge as implementation_run_rdkit_bridge
from servers.structure_molecules import (
    structure_align_atom_order as implementation_structure_align_atom_order,
)
from servers.structure_molecules import (
    structure_align_qst_endpoints as implementation_structure_align_qst_endpoints,
)
from servers.structure_molecules import (
    structure_build_reaction_complex as structure_build_reaction_complex,
)
from servers.structure_molecules import (
    structure_build_surface_adsorbate as structure_build_surface_adsorbate,
)
from servers.structure_molecules import (
    structure_check_bond_lengths as implementation_structure_check_bond_lengths,
)
from servers.structure_molecules import (
    structure_check_clashes as implementation_structure_check_clashes,
)
from servers.structure_molecules import (
    structure_check_connectivity as implementation_structure_check_connectivity,
)
from servers.structure_molecules import (
    structure_conformer_search as implementation_structure_conformer_search,
)
from servers.structure_molecules import (
    structure_displace_along_imaginary_mode as structure_displace_along_imaginary_mode,
)
from servers.structure_molecules import (
    structure_extract_scan_endpoint as structure_extract_scan_endpoint,
)
from servers.structure_molecules import (
    structure_from_pubchem as implementation_structure_from_pubchem,
)
from servers.structure_molecules import (
    structure_from_smiles as implementation_structure_from_smiles,
)
from servers.structure_molecules import (
    structure_mmff_optimize as implementation_structure_mmff_optimize,
)
from servers.structure_poscar import _parse_poscar_bytes as _parse_poscar_bytes
from servers.structure_poscar import add_cartesian_atom as add_cartesian_atom
from servers.structure_poscar import cart_to_frac as cart_to_frac
from servers.structure_poscar import clone_structure as clone_structure
from servers.structure_poscar import frac_to_cart as frac_to_cart
from servers.structure_poscar import invert_3x3 as invert_3x3
from servers.structure_poscar import normalize_structure_order as normalize_structure_order
from servers.structure_poscar import parse_poscar as parse_poscar
from servers.structure_poscar import parse_potcar_symbols as parse_potcar_symbols
from servers.structure_poscar import remove_atom as remove_atom
from servers.structure_poscar import replace_atom as replace_atom
from servers.structure_poscar import stretch_c_to_vacuum as stretch_c_to_vacuum
from servers.structure_poscar import write_poscar as write_poscar
from servers.structure_review import (
    STRUCTURE_REVIEW_SERVICE_FACTORY_ENV as STRUCTURE_REVIEW_SERVICE_FACTORY_ENV,
)
from servers.structure_review import (
    _blocked_structure_review_finalize_payload as _blocked_structure_review_finalize_payload,
)
from servers.structure_review import (
    _blocked_structure_review_payload as _blocked_structure_review_payload,
)
from servers.structure_review import (
    _controlled_structure_review_path as _controlled_structure_review_path,
)
from servers.structure_review import (
    _controlled_structure_review_path_value as _controlled_structure_review_path_value,
)
from servers.structure_review import _optional_domain_ref as _optional_domain_ref
from servers.structure_review import _required_string as _required_string
from servers.structure_review import _string_list as _string_list
from servers.structure_review import _string_pairs as _string_pairs
from servers.structure_review import (
    _structure_review_factory_from_environment as _structure_review_factory_from_environment,
)
from servers.structure_review import (
    _structure_review_prepared_payload as _structure_review_prepared_payload,
)
from servers.structure_review import (
    _structure_review_project_root as _structure_review_project_root,
)
from servers.structure_review import _structure_review_request as _structure_review_request
from servers.structure_review import (
    _structure_review_result_payload as _structure_review_result_payload,
)
from servers.structure_review import (
    _structure_review_service_factory as _structure_review_service_factory,
)
from servers.structure_review import (
    configure_structure_review_service_factory as configure_structure_review_service_factory,
)
from servers.structure_review import (
    structure_review_finalize_vasp as structure_review_finalize_vasp,
)
from servers.structure_review import structure_review_prepare_vasp as structure_review_prepare_vasp
from servers.structure_review import structure_review_vasp as structure_review_vasp
from servers.structure_selective import (
    audit_selective_dynamics_policy as audit_selective_dynamics_policy,
)
from servers.structure_selective import (
    normalize_selective_dynamics_policy as normalize_selective_dynamics_policy,
)
from servers.structure_selective import (
    resolve_selective_dynamics_policy as resolve_selective_dynamics_policy,
)
from servers.structure_source_artifacts import (
    build_source_artifact_ref as build_source_artifact_ref,
)
from servers.structure_source_artifacts import (
    build_source_artifact_snapshot as build_source_artifact_snapshot,
)
from servers.structure_source_artifacts import (
    build_structure_domain_readiness as build_structure_domain_readiness,
)
from servers.structure_source_artifacts import (
    canonicalize_cif_source_artifact as canonicalize_cif_source_artifact,
)
from servers.structure_source_artifacts import file_sha256_ref as file_sha256_ref
from servers.structure_source_artifacts import (
    normalize_source_structure_format as normalize_source_structure_format,
)
from servers.structure_source_artifacts import (
    prepare_structure_for_canonical_package as prepare_structure_for_canonical_package,
)
from servers.structure_source_artifacts import (
    source_artifact_media_type as source_artifact_media_type,
)
from servers.structure_source_artifacts import source_artifact_suffix as source_artifact_suffix
from servers.structure_source_artifacts import source_structure_path as source_structure_path
from servers.structure_source_artifacts import stable_json_hash as stable_json_hash
from servers.structure_source_artifacts import (
    structure_handoff_gate_status as structure_handoff_gate_status,
)
from servers.structure_source_artifacts import write_new_text_or_reuse as write_new_text_or_reuse
from servers.structure_source_artifacts import write_text_lf as write_text_lf
from servers.structure_source_artifacts import write_text_lf_or_reuse as write_text_lf_or_reuse
from servers.structure_source_packages import _source_record_next_steps as _source_record_next_steps
from servers.structure_source_packages import (
    structure_prepare_canonical_package as structure_prepare_canonical_package,
)
from servers.structure_source_packages import (
    structure_resolve_source_record as structure_resolve_source_record,
)
from servers.structure_sources import LIVE_SOURCE_MAX_BYTES as LIVE_SOURCE_MAX_BYTES
from servers.structure_sources import LIVE_SOURCE_USER_AGENT as LIVE_SOURCE_USER_AGENT
from servers.structure_sources import (
    SOURCE_METADATA_EVIDENCE_CEILING as SOURCE_METADATA_EVIDENCE_CEILING,
)
from servers.structure_sources import STRUCTURE_PROVIDER_CATALOG as STRUCTURE_PROVIDER_CATALOG
from servers.structure_sources import _bounded_timeout as _bounded_timeout
from servers.structure_sources import _coalesce_record_id as _coalesce_record_id
from servers.structure_sources import _default_record_id as _default_record_id
from servers.structure_sources import _empty_live_request as _empty_live_request
from servers.structure_sources import _fetch_live_source as _fetch_live_source
from servers.structure_sources import _fixture_hash as _fixture_hash
from servers.structure_sources import _jarvis_cif_url as _jarvis_cif_url
from servers.structure_sources import _jarvis_record_id as _jarvis_record_id
from servers.structure_sources import _live_fetch_hash as _live_fetch_hash
from servers.structure_sources import _live_headers as _live_headers
from servers.structure_sources import _live_result_from_fetch as _live_result_from_fetch
from servers.structure_sources import _live_structure_content as _live_structure_content
from servers.structure_sources import _live_url as _live_url
from servers.structure_sources import _materials_project_rest_url as _materials_project_rest_url
from servers.structure_sources import (
    _materials_project_structure_data as _materials_project_structure_data,
)
from servers.structure_sources import _provider_catalog_public_row as _provider_catalog_public_row
from servers.structure_sources import _provider_for_id as _provider_for_id
from servers.structure_sources import _provider_secret_status as _provider_secret_status
from servers.structure_sources import _record_slug as _record_slug
from servers.structure_sources import _redact_configured_secrets as _redact_configured_secrets
from servers.structure_sources import _required_secret_env_vars as _required_secret_env_vars
from servers.structure_sources import _resolve_jarvis_live as _resolve_jarvis_live
from servers.structure_sources import _resolve_live_source_record as _resolve_live_source_record
from servers.structure_sources import (
    _resolve_materials_project_live as _resolve_materials_project_live,
)
from servers.structure_sources import _source_quality_boundary as _source_quality_boundary
from servers.structure_sources import _source_url as _source_url
from servers.structure_sources import _ssl_context as _ssl_context
from servers.structure_sources import infer_source_content_format as infer_source_content_format
from servers.structure_sources import pubchem_json_to_xyz as pubchem_json_to_xyz
from servers.structure_sources import structure_profile as structure_profile
from servers.structure_sources import structure_provider_catalog as structure_provider_catalog
from servers.structure_sources import structure_to_cif as structure_to_cif
from servers.structure_surface_builders import adsorption_site_anchor as adsorption_site_anchor
from servers.structure_surface_builders import read_adsorbate_atoms as read_adsorbate_atoms
from servers.structure_surface_builders import (
    structure_build_adsorption_sites as structure_build_adsorption_sites,
)
from servers.structure_surface_builders import (
    structure_build_slab as implementation_structure_build_slab,
)
from servers.structure_surface_identity import (
    adsorption_poscar_identity_map as adsorption_poscar_identity_map,
)
from servers.structure_surface_identity import infer_slab_layers as infer_slab_layers
from servers.structure_surface_identity import (
    normalize_adsorption_freeze_policy as normalize_adsorption_freeze_policy,
)
from servers.structure_surface_identity import (
    read_poscar_selective_flag_tokens as read_poscar_selective_flag_tokens,
)
from servers.structure_surface_identity import (
    verify_adsorption_poscar_roundtrip as verify_adsorption_poscar_roundtrip,
)
from servers.structure_values import _optional_string as _optional_string
from servers.structure_values import read_xyz_frames as read_xyz_frames
from servers.structure_values import safe_name as safe_name
from servers.structure_values import structure_boundary as structure_boundary
from servers.structure_values import write_xyz_frame as write_xyz_frame


def _structure_review_request_input_schema() -> JsonDict:
    return catalog__structure_review_request_input_schema({})


def tools() -> list[ToolSpec]:
    return catalog_tools(
        {
            "mp_fetch": mp_fetch,
            "mp_fetch_all": mp_fetch_all,
            "mp_fetch_many": mp_fetch_many,
            "mp_get_phase_diagram_from_elements": mp_get_phase_diagram_from_elements,
            "mp_search": mp_search,
            "mp_status": mp_status,
            "structure_adsorption_batch_preflight": structure_adsorption_batch_preflight,
            "structure_adsorption_preflight": structure_adsorption_preflight,
            "structure_align_atom_order": structure_align_atom_order,
            "structure_align_qst_endpoints": structure_align_qst_endpoints,
            "structure_batch_generate_candidates": structure_batch_generate_candidates,
            "structure_build_adsorption_sites": structure_build_adsorption_sites,
            "structure_build_bulk_with_ase": structure_build_bulk_with_ase,
            "structure_build_defect": structure_build_defect,
            "structure_build_dopant": structure_build_dopant,
            "structure_build_interface": structure_build_interface,
            "structure_build_reaction_complex": structure_build_reaction_complex,
            "structure_build_slab": structure_build_slab,
            "structure_build_surface_adsorbate": structure_build_surface_adsorbate,
            "structure_build_vacancy_interstitial": structure_build_vacancy_interstitial,
            "structure_check_bond_lengths": structure_check_bond_lengths,
            "structure_check_clashes": structure_check_clashes,
            "structure_check_connectivity": structure_check_connectivity,
            "structure_conformer_search": structure_conformer_search,
            "structure_convert_with_ase": structure_convert_with_ase,
            "structure_displace_along_imaginary_mode": structure_displace_along_imaginary_mode,
            "structure_extract_scan_endpoint": structure_extract_scan_endpoint,
            "structure_from_pubchem": structure_from_pubchem,
            "structure_from_smiles": structure_from_smiles,
            "structure_mmff_optimize": structure_mmff_optimize,
            "structure_prepare_canonical_package": structure_prepare_canonical_package,
            "structure_profile": structure_profile,
            "structure_provider_catalog": structure_provider_catalog,
            "structure_python_probe": structure_python_probe,
            "structure_remote_adsorption_batch_preflight": structure_remote_adsorption_batch_preflight,
            "structure_resolve_source_record": structure_resolve_source_record,
            "structure_review_finalize_vasp": structure_review_finalize_vasp,
            "structure_review_prepare_vasp": structure_review_prepare_vasp,
            "structure_review_vasp": structure_review_vasp,
            "structure_run_atomsk": structure_run_atomsk,
            "structure_run_packmol": structure_run_packmol,
            "structure_scientific_preflight_by_task_family": structure_scientific_preflight_by_task_family,
        }
    )


def structure_python_probe(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_python_probe(arguments, process_executor=run_process)


def structure_convert_with_ase(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_convert_with_ase(arguments, process_executor=run_process)


def structure_build_bulk_with_ase(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_build_bulk_with_ase(arguments, process_executor=run_process)


def structure_run_atomsk(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_run_atomsk(arguments, process_executor=run_process)


def structure_run_packmol(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_run_packmol(arguments, process_executor=run_process)


def structure_build_slab(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_build_slab(arguments, process_executor=run_process)


def structure_batch_generate_candidates(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_batch_generate_candidates(
        arguments, process_executor=run_process
    )


def structure_from_smiles(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_from_smiles(arguments, process_executor=run_process)


def structure_from_pubchem(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_from_pubchem(arguments, process_executor=run_process)


def structure_conformer_search(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_conformer_search(arguments, process_executor=run_process)


def structure_mmff_optimize(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_mmff_optimize(arguments, process_executor=run_process)


def structure_check_bond_lengths(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_check_bond_lengths(arguments, process_executor=run_process)


def structure_check_clashes(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_check_clashes(arguments, process_executor=run_process)


def structure_check_connectivity(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_check_connectivity(arguments, process_executor=run_process)


def structure_align_atom_order(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_align_atom_order(arguments, process_executor=run_process)


def structure_align_qst_endpoints(arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_structure_align_qst_endpoints(arguments, process_executor=run_process)


def run_rdkit_bridge(action: str, arguments: JsonDict) -> JsonDict:
    # Compatibility port binding until the public host exports are assembled in R12.
    return implementation_run_rdkit_bridge(action, arguments, process_executor=run_process)
