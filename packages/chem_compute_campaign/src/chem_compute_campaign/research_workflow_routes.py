"""Existing candidate workflow declarations by research purpose."""

from __future__ import annotations

import copy
from collections.abc import Mapping
from typing import Any

from chem_compute_campaign.research_decision_models import (
    CandidateWorkflowModel,
    ResearchContextPackageModel,
    ResearchQuestionModel,
)
from chem_compute_campaign.research_decision_values import _spec_str, _spec_str_list


def _route_specs_for_question(question: ResearchQuestionModel) -> list[dict[str, object]]:
    research_task_kind = question.target_system.get("research_task_kind")
    if research_task_kind == "quantum_output_analysis":
        # Untrusted JSON-shaped field; keep the original duck-typed access semantics.
        requested_engines: Any = (
            question.target_system.get("requested_quantum_output_engines") or []
        )
        engine = question.target_system.get("quantum_output_engine") or (
            requested_engines[0] if len(requested_engines) == 1 else None
        )
        if engine not in {"vasp", "gaussian"}:
            return []
        return [
            _route_spec(
                workflow_type=f"{engine}_existing_output_analysis",
                modeling_assumptions=[
                    "inspect explicitly located existing outputs; do not submit or restart a calculation",
                    "parsed energies, structures and convergence observations do not establish scientific qualification",
                ],
                method_profile_candidates=[f"method.{engine}.output_analysis.v1"],
                parameter_decision_candidates=[
                    "parameter.analysis.output_source",
                    "parameter.analysis.observable",
                ],
                required_capabilities=[f"capability.{engine}.output_parsing"],
                required_tools=[f"tool-audit:{engine}-output-parser"],
                required_authorizations=[],
                expected_artifacts=[
                    "source_bound_analysis",
                    "scientific_figures",
                    "analysis_report",
                ],
                expected_evidence_level="analysis_candidate",
            )
        ]
    if research_task_kind == "surface_adsorption":
        return [
            _route_spec(
                workflow_type="structure_preview_only",
                modeling_assumptions=[
                    "surface slab and adsorbate geometry need inspection before DFT",
                    "preview cannot establish adsorption energy",
                ],
                method_profile_candidates=["method.structure_preview.surface_adsorbate.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.slab_size",
                    "parameter.preview.adsorption_site_grid",
                ],
                required_capabilities=[
                    "capability.structure.preview",
                    "capability.research.modeling_decision",
                ],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["structure_preview_report", "candidate_site_table"],
                expected_evidence_level="engineering_preview",
            ),
            _route_spec(
                workflow_type="vasp_surface_adsorption",
                modeling_assumptions=[
                    "periodic slab represents exposed surface",
                    "adsorbate binding site alternatives must remain explicit",
                ],
                method_profile_candidates=["method.vasp.surface_adsorption.relax_static.v1"],
                parameter_decision_candidates=[
                    "parameter.vasp.exchange_correlation",
                    "parameter.vasp.kpoints",
                    "parameter.vasp.energy_cutoff",
                    "parameter.vasp.slab_vacuum",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "vasp_input_set",
                    "relaxed_structure",
                    "adsorption_energy_table",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="cross_domain_validation",
                modeling_assumptions=[
                    "independent molecular or cluster calculation can challenge site ordering",
                    "cross-domain result is validation evidence, not a replacement for slab DFT",
                ],
                method_profile_candidates=["method.gaussian.cluster_sp_opt_freq.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.cluster_model_boundary",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.output_parsing",
                    "capability.research.evidence_binding",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["gaussian_input_deck", "cluster_energy_summary"],
                expected_evidence_level="cross_check_candidate",
            ),
        ]
    if research_task_kind == "diffusion":
        return [
            _route_spec(
                workflow_type="structure_preview_only",
                modeling_assumptions=[
                    "diffusion endpoints and path topology need inspection before barrier work",
                    "preview cannot establish a migration barrier",
                ],
                method_profile_candidates=["method.structure_preview.diffusion_path.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.endpoint_selection",
                    "parameter.preview.path_images",
                ],
                required_capabilities=[
                    "capability.structure.preview",
                    "capability.research.modeling_decision",
                ],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["path_preview_report", "endpoint_structure_refs"],
                expected_evidence_level="engineering_preview",
            ),
            _route_spec(
                workflow_type="vasp_neb",
                modeling_assumptions=[
                    "migration path can be represented by discrete NEB images",
                    "solid-state cell and defect/ion positions require explicit modeling decision",
                ],
                method_profile_candidates=["method.vasp.neb.migration_barrier.v1"],
                parameter_decision_candidates=[
                    "parameter.vasp.neb_images",
                    "parameter.vasp.spring_constant",
                    "parameter.vasp.kpoints",
                    "parameter.vasp.energy_cutoff",
                ],
                required_capabilities=[
                    "capability.vasp.neb_input_rendering",
                    "capability.vasp.neb_output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:vtst", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["neb_input_set", "neb_barrier_summary"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="md_diffusion_or_stability",
                modeling_assumptions=[
                    "finite-temperature dynamics can probe mobility or stability",
                    "force field, ensemble, and sampling length require later parameter decision",
                ],
                method_profile_candidates=["method.md.diffusion_sampling.v1"],
                parameter_decision_candidates=[
                    "parameter.md.backend",
                    "parameter.md.force_field",
                    "parameter.md.temperature",
                    "parameter.md.pressure",
                    "parameter.md.timestep",
                    "parameter.md.thermostat",
                    "parameter.md.barostat",
                    "parameter.md.equilibration_length",
                    "parameter.md.production_length",
                    "parameter.md.trajectory_stride_steps",
                ],
                required_capabilities=[
                    "capability.md.protocol_compile",
                    "capability.md.trajectory_analysis",
                    "capability.authorization.compute_gate",
                ],
                required_tools=[
                    "tool-audit:openmm",
                    "tool-audit:gromacs",
                    "tool-audit:mdanalysis",
                ],
                required_authorizations=["authorization.md_compute"],
                expected_artifacts=["md_protocol_manifest", "diffusion_analysis_report"],
                expected_evidence_level="sampling_candidate",
            ),
        ]
    if research_task_kind == "single_point_energy":
        return [
            _route_spec(
                workflow_type="gaussian_single_point",
                modeling_assumptions=[
                    "a fixed molecular geometry is evaluated without optimization",
                    "functional, basis set, charge and spin need explicit decisions",
                ],
                method_profile_candidates=["method.gaussian.single_point.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.gaussian.charge_spin",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["gaussian_input_deck", "scf_energy"],
                expected_evidence_level="calculation_candidate",
            ),
        ]
    if research_task_kind == "thermochemistry":
        return [
            _route_spec(
                workflow_type="literature_only_review",
                modeling_assumptions=[
                    "published method and parameter evidence may narrow calculation options",
                    "review output cannot become an accepted claim by itself",
                ],
                method_profile_candidates=["method.literature.review.thermochemistry.v1"],
                parameter_decision_candidates=[
                    "parameter.source_scope.primary_methods",
                    "parameter.source_scope.official_docs",
                ],
                required_capabilities=[
                    "capability.lit.source_route_and_quality",
                    "capability.research.context_package",
                ],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["source_summary_table", "method_parameter_gap_report"],
                expected_evidence_level="background_or_method_reference",
            ),
            _route_spec(
                workflow_type="gaussian_sp_opt_freq",
                modeling_assumptions=[
                    "molecular stationary points can represent gas-phase thermochemistry",
                    "functional, basis set, charge, spin, and frequency treatment need explicit decisions",
                ],
                method_profile_candidates=["method.gaussian.opt_freq.thermochemistry.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.gaussian.charge_spin",
                    "parameter.gaussian.frequency_scaling",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.output_parsing",
                    "capability.authorization.compute_gate",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["gaussian_input_deck", "thermochemistry_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="cross_domain_validation",
                modeling_assumptions=[
                    "periodic or higher-level calculation can challenge molecular thermochemistry",
                    "cross-domain validation must be scored before selection",
                ],
                method_profile_candidates=[
                    "method.vasp.static_reference.v1",
                    "method.gaussian.reaction_profile.v1",
                ],
                parameter_decision_candidates=[
                    "parameter.vasp.reference_state",
                    "parameter.gaussian.reaction_coordinate",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.gaussian.reaction_profile",
                    "capability.research.evidence_binding",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:gaussian"],
                required_authorizations=[
                    "authorization.vasp_compute",
                    "authorization.gaussian_compute",
                ],
                expected_artifacts=["cross_domain_energy_comparison"],
                expected_evidence_level="cross_check_candidate",
            ),
        ]
    if research_task_kind == "defect_stability":
        return [
            _route_spec(
                workflow_type="vasp_defect_formation_energy",
                modeling_assumptions=[
                    "defect formation energy requires an explicit chemical-potential reference set",
                    "supercell size, finite-size effects, and structural relaxation must be reviewed",
                ],
                method_profile_candidates=["method.vasp.defect_formation_energy.v1"],
                parameter_decision_candidates=[
                    "parameter.vasp.supercell",
                    "parameter.vasp.chemical_potentials",
                    "parameter.vasp.charge_state",
                    "parameter.vasp.finite_size_correction",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.output_parsing",
                    "capability.research.chemical_potential_binding",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["defect_supercell_set", "formation_energy_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="defect_reference_state_review",
                modeling_assumptions=[
                    "reference phases and chemical potentials must be checked before ranking defects",
                    "a review route cannot establish a formation energy by itself",
                ],
                method_profile_candidates=["method.literature.review.defect_references.v1"],
                parameter_decision_candidates=["parameter.defect.reference_phase_set"],
                required_capabilities=["capability.lit.source_route_and_quality"],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["defect_reference_state_report"],
                expected_evidence_level="background_or_method_reference",
            ),
        ]
    if research_task_kind == "electronic_structure":
        return [
            _route_spec(
                workflow_type="vasp_electronic_structure",
                modeling_assumptions=[
                    "electronic structure requires a converged geometry and a compatible k-point path",
                    "DOS, PDOS, and band results depend on the selected reference geometry and smearing policy",
                ],
                method_profile_candidates=["method.vasp.electronic_structure.dos_pdos_band.v1"],
                parameter_decision_candidates=[
                    "parameter.vasp.kpoint_mesh",
                    "parameter.vasp.band_path",
                    "parameter.vasp.dos_projection",
                    "parameter.vasp.smearing",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.electronic_structure_parsing",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["dos_dataset", "pdos_dataset", "band_structure_dataset"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="electronic_structure_preview",
                modeling_assumptions=[
                    "preview checks geometry, reciprocal cell, and requested output channels before calculation"
                ],
                method_profile_candidates=["method.structure_preview.electronic_structure.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.band_path",
                    "parameter.preview.projection_channels",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["electronic_structure_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "phonon":
        return [
            _route_spec(
                workflow_type="vasp_phonon",
                modeling_assumptions=[
                    "phonon stability requires a converged reference structure and force-constant calculation"
                ],
                method_profile_candidates=["method.vasp.phonon.dispersion.v1"],
                parameter_decision_candidates=[
                    "parameter.phonon.supercell",
                    "parameter.phonon.q_mesh",
                    "parameter.vasp.force_convergence",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.phonon.force_constant_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:phonopy"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["force_constants", "phonon_dispersion", "phonon_dos"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="phonon_preview",
                modeling_assumptions=[
                    "preview checks cell symmetry, supercell feasibility, and expected mode outputs"
                ],
                method_profile_candidates=["method.structure_preview.phonon.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.phonon_supercell",
                    "parameter.preview.q_path",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:phonopy", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["phonon_preview_report"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "elastic":
        return [
            _route_spec(
                workflow_type="vasp_elastic",
                modeling_assumptions=[
                    "elastic constants require symmetry-aware strain states and stress convergence"
                ],
                method_profile_candidates=["method.vasp.elastic_tensor.v1"],
                parameter_decision_candidates=[
                    "parameter.elastic.strain_amplitude",
                    "parameter.vasp.stress_convergence",
                    "parameter.elastic.symmetry",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.elastic.stress_strain_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:phonopy"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "elastic_tensor",
                    "derived_moduli",
                    "mechanical_stability_report",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="elastic_preview",
                modeling_assumptions=[
                    "preview enumerates strain states and checks the crystal symmetry before stress calculations"
                ],
                method_profile_candidates=["method.structure_preview.elastic.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.strain_states",
                    "parameter.preview.symmetry",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["elastic_preview_report"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "molecular_dynamics":
        return [
            _route_spec(
                workflow_type="md_molecular_dynamics",
                modeling_assumptions=[
                    "classical dynamics requires a validated force field, topology, ensemble, and sampling protocol"
                ],
                method_profile_candidates=["method.md.molecular_dynamics.v1"],
                parameter_decision_candidates=[
                    "parameter.md.backend",
                    "parameter.md.force_field",
                    "parameter.md.ensemble",
                    "parameter.md.sampling_length",
                ],
                required_capabilities=[
                    "capability.md.protocol_compile",
                    "capability.md.trajectory_analysis",
                ],
                required_tools=["tool-audit:gromacs", "tool-audit:mdanalysis"],
                required_authorizations=["authorization.md_compute"],
                expected_artifacts=["trajectory", "sampling_diagnostics", "observable_table"],
                expected_evidence_level="sampling_candidate",
            ),
            _route_spec(
                workflow_type="md_protocol_preview",
                modeling_assumptions=[
                    "preview compares declared backend, topology, and sampling scope without choosing a force field"
                ],
                method_profile_candidates=["method.structure_preview.md_protocol.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.topology",
                    "parameter.preview.sampling_budget",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase"],
                required_authorizations=[],
                expected_artifacts=["md_protocol_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "aimd":
        return [
            _route_spec(
                workflow_type="vasp_aimd",
                modeling_assumptions=[
                    "finite-temperature behavior depends on ensemble, timestep, equilibration, and sampling length"
                ],
                method_profile_candidates=["method.vasp.aimd.finite_temperature.v1"],
                parameter_decision_candidates=[
                    "parameter.aimd.temperature",
                    "parameter.aimd.ensemble",
                    "parameter.aimd.timestep",
                    "parameter.aimd.sampling_length",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.md.trajectory_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:mdanalysis"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "trajectory",
                    "finite_temperature_observable_table",
                    "sampling_diagnostics",
                ],
                expected_evidence_level="sampling_candidate",
            ),
            _route_spec(
                workflow_type="aimd_preview",
                modeling_assumptions=[
                    "preview checks atom count, cell, target temperature, and feasible sampling budget"
                ],
                method_profile_candidates=["method.structure_preview.aimd.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.temperature",
                    "parameter.preview.sampling_budget",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:mdanalysis"],
                required_authorizations=[],
                expected_artifacts=["aimd_protocol_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "spectroscopy":
        return [
            _route_spec(
                workflow_type="gaussian_ir_raman",
                modeling_assumptions=[
                    "IR/Raman assignments require a stationary point and a frequency calculation with a declared method"
                ],
                method_profile_candidates=["method.gaussian.ir_raman.assignment.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.functional",
                    "parameter.gaussian.basis_set",
                    "parameter.spectroscopy.scaling",
                ],
                required_capabilities=[
                    "capability.gaussian.input_rendering",
                    "capability.gaussian.vibrational_analysis",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["vibrational_modes", "ir_spectrum", "raman_activity_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="spectroscopy_preview",
                modeling_assumptions=[
                    "preview maps requested spectral channels to available geometry and mode data"
                ],
                method_profile_candidates=["method.structure_preview.spectroscopy.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.spectral_window",
                    "parameter.preview.mode_selection",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:cclib"],
                required_authorizations=[],
                expected_artifacts=["spectroscopy_preview_report"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "transition_state_irc":
        return [
            _route_spec(
                workflow_type="gaussian_ts_irc",
                modeling_assumptions=[
                    "transition-state evidence requires one imaginary mode and IRC connectivity checks"
                ],
                method_profile_candidates=["method.gaussian.ts_irc.v1"],
                parameter_decision_candidates=[
                    "parameter.gaussian.ts_optimizer",
                    "parameter.gaussian.irc_steps",
                    "parameter.gaussian.charge_spin",
                ],
                required_capabilities=[
                    "capability.gaussian.ts_optimization",
                    "capability.gaussian.irc_analysis",
                ],
                required_tools=["tool-audit:gaussian", "tool-audit:cclib"],
                required_authorizations=["authorization.gaussian_compute"],
                expected_artifacts=["transition_state_geometry", "irc_paths", "reaction_profile"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="reaction_path_preview",
                modeling_assumptions=[
                    "preview checks endpoints and proposed reaction coordinate before TS work"
                ],
                method_profile_candidates=["method.structure_preview.reaction_path.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.endpoint_pair",
                    "parameter.preview.coordinate",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["reaction_path_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "surface_coverage":
        return [
            _route_spec(
                workflow_type="vasp_surface_coverage",
                modeling_assumptions=[
                    "coverage comparisons require explicit cell size, adsorbate count, and lateral interaction treatment"
                ],
                method_profile_candidates=["method.vasp.surface_coverage.series.v1"],
                parameter_decision_candidates=[
                    "parameter.surface.coverage_grid",
                    "parameter.surface.cell_size",
                    "parameter.surface.lateral_interaction",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.vasp.output_parsing",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "coverage_series",
                    "coverage_energy_table",
                    "site_occupancy_summary",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="coverage_structure_preview",
                modeling_assumptions=[
                    "preview enumerates coverage cells and candidate adsorbate arrangements"
                ],
                method_profile_candidates=["method.structure_preview.surface_coverage.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.coverage_grid",
                    "parameter.preview.adsorbate_arrangements",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
                required_authorizations=[],
                expected_artifacts=["coverage_candidate_table"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "solvent_interface":
        return [
            _route_spec(
                workflow_type="vasp_solvation_interface",
                modeling_assumptions=[
                    "environment effects require an explicit solvent/interface model and reference convention"
                ],
                method_profile_candidates=["method.vasp.solvation_interface.v1"],
                parameter_decision_candidates=[
                    "parameter.interface.environment_model",
                    "parameter.interface.cell_and_vacuum",
                    "parameter.interface.reference_state",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.interface_modeling",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=["interface_model", "environment_comparison_table"],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="explicit_solvent_interface_md",
                modeling_assumptions=[
                    "explicit solvent sampling requires validated topology, force field, and finite sampling diagnostics"
                ],
                method_profile_candidates=["method.md.explicit_interface_sampling.v1"],
                parameter_decision_candidates=[
                    "parameter.md.solvent_model",
                    "parameter.md.force_field",
                    "parameter.md.sampling_length",
                ],
                required_capabilities=[
                    "capability.md.protocol_compile",
                    "capability.md.trajectory_analysis",
                ],
                required_tools=["tool-audit:gromacs", "tool-audit:mdanalysis"],
                required_authorizations=["authorization.md_compute"],
                expected_artifacts=["interface_trajectory", "solvation_structure_report"],
                expected_evidence_level="sampling_candidate",
            ),
        ]
    if research_task_kind == "charged_defect":
        return [
            _route_spec(
                workflow_type="vasp_charged_defect",
                modeling_assumptions=[
                    "charged defect energetics require charge-state, chemical-potential, and electrostatic correction decisions"
                ],
                method_profile_candidates=["method.vasp.charged_defect.formation_energy.v1"],
                parameter_decision_candidates=[
                    "parameter.defect.charge_states",
                    "parameter.defect.chemical_potentials",
                    "parameter.defect.finite_size_correction",
                    "parameter.defect.fermi_level",
                ],
                required_capabilities=[
                    "capability.vasp.input_rendering",
                    "capability.defect.charge_correction_analysis",
                ],
                required_tools=["tool-audit:vasp", "tool-audit:pymatgen"],
                required_authorizations=["authorization.vasp_compute"],
                expected_artifacts=[
                    "charge_state_series",
                    "charged_defect_formation_energy_table",
                    "correction_report",
                ],
                expected_evidence_level="calculation_candidate",
            ),
            _route_spec(
                workflow_type="charged_defect_reference_review",
                modeling_assumptions=[
                    "reference and correction literature must be checked before any charged-defect ranking"
                ],
                method_profile_candidates=["method.literature.review.charged_defect.v1"],
                parameter_decision_candidates=["parameter.defect.correction_reference"],
                required_capabilities=["capability.lit.source_route_and_quality"],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["charged_defect_reference_report"],
                expected_evidence_level="background_or_method_reference",
            ),
        ]
    if research_task_kind == "md_trajectory_analysis":
        if question.target_system.get("md_analysis_kind") == "msd":
            return [
                _route_spec(
                    workflow_type="gromacs_msd_analysis",
                    modeling_assumptions=[
                        "existing XTC/TRR and TPR; explicit static atom group and absolute trajectory window",
                        "3D atom MSD with periodic/make-whole treatment; explicit restart/max-lag and lag-time fit interval",
                        "a curve or least-squares fit does not establish diffusive regime or statistical acceptance",
                    ],
                    method_profile_candidates=["method.md.gromacs.msd.atom-3d.v1"],
                    parameter_decision_candidates=[
                        "parameter.md.atom_groups",
                        "parameter.md.frame_window",
                        "parameter.md.msd_lag_and_fit",
                    ],
                    required_capabilities=["capability.md.gromacs_analysis"],
                    required_tools=["tool-audit:gromacs"],
                    required_authorizations=[],
                    expected_artifacts=["msd_curve", "msd_analysis_parameters"],
                    expected_evidence_level="analysis_candidate",
                )
            ]
        if question.target_system.get("md_analysis_kind") == "energy":
            return [
                _route_spec(
                    workflow_type="gromacs_energy_analysis",
                    modeling_assumptions=[
                        "existing EDR and explicit energy terms; TPR is optional for energy extraction",
                        "XVG frame statistics differ from full-precision EDR step averages; diagnostics do not qualify sampling",
                    ],
                    method_profile_candidates=["method.md.gromacs.energy.v1"],
                    parameter_decision_candidates=["parameter.md.energy_terms"],
                    required_capabilities=["capability.md.gromacs_analysis"],
                    required_tools=["tool-audit:gromacs"],
                    required_authorizations=[],
                    expected_artifacts=["energy_curve", "sampling_diagnostics"],
                    expected_evidence_level="analysis_candidate",
                )
            ]
        return [
            _route_spec(
                workflow_type="gromacs_rdf_analysis",
                modeling_assumptions=[
                    "existing TPR and trajectory; explicit static atom groups, ps window, nm bins and radius, topology exclusions",
                    "three-dimensional periodic bulk density normalization; no uncertainty or scientific acceptance implied",
                ],
                method_profile_candidates=["method.md.gromacs.rdf.atom-pair.v1"],
                parameter_decision_candidates=[
                    "parameter.md.atom_groups",
                    "parameter.md.frame_window",
                    "parameter.md.rdf_bins",
                    "parameter.md.rdf_radius",
                    "parameter.md.topology_exclusions",
                ],
                required_capabilities=["capability.md.gromacs_analysis"],
                required_tools=["tool-audit:gromacs"],
                required_authorizations=[],
                expected_artifacts=["rdf_curve", "rdf_analysis_parameters"],
                expected_evidence_level="analysis_candidate",
            ),
            _route_spec(
                workflow_type="md_trajectory_analysis",
                modeling_assumptions=[
                    "trajectory observables require a declared frame range, stride, periodic-boundary treatment, and uncertainty method"
                ],
                method_profile_candidates=["method.md.trajectory_analysis.rdf_coordination.v1"],
                parameter_decision_candidates=[
                    "parameter.md.frame_window",
                    "parameter.md.trajectory_stride",
                    "parameter.md.pbc_handling",
                    "parameter.md.block_averaging",
                ],
                required_capabilities=[
                    "capability.md.trajectory_analysis",
                    "capability.analysis.uncertainty",
                ],
                required_tools=["tool-audit:mdanalysis", "tool-audit:freud"],
                required_authorizations=[],
                expected_artifacts=[
                    "rdf_curve",
                    "coordination_number_curve",
                    "trajectory_quality_report",
                ],
                expected_evidence_level="analysis_candidate",
            ),
            _route_spec(
                workflow_type="md_trajectory_preview",
                modeling_assumptions=[
                    "preview checks trajectory format, atom selections, and available time range before analysis"
                ],
                method_profile_candidates=["method.structure_preview.trajectory_analysis.v1"],
                parameter_decision_candidates=[
                    "parameter.preview.atom_selection",
                    "parameter.preview.time_window",
                ],
                required_capabilities=["capability.structure.preview"],
                required_tools=["tool-audit:mdanalysis"],
                required_authorizations=[],
                expected_artifacts=["trajectory_analysis_preview"],
                expected_evidence_level="engineering_preview",
            ),
        ]
    if research_task_kind == "ml_screening":
        return [
            _route_spec(
                workflow_type="literature_only_review",
                modeling_assumptions=[
                    "published datasets and validation reports constrain ML screening scope",
                    "literature review cannot rank candidates as an accepted claim",
                ],
                method_profile_candidates=["method.literature.review.ml_screening.v1"],
                parameter_decision_candidates=[
                    "parameter.source_scope.primary_methods",
                    "parameter.source_scope.official_docs",
                ],
                required_capabilities=[
                    "capability.lit.source_route_and_quality",
                    "capability.research.context_package",
                ],
                required_tools=["tool-audit:crossref", "tool-audit:openalex"],
                required_authorizations=[],
                expected_artifacts=["source_summary_table", "dataset_gap_report"],
                expected_evidence_level="background_or_method_reference",
            ),
            _route_spec(
                workflow_type="ml_screening",
                modeling_assumptions=[
                    "ML surrogate can prioritize candidates only",
                    "predictions require downstream VASP/Gaussian/MD validation",
                ],
                method_profile_candidates=["method.ml.surrogate_screening.validation_queue.v1"],
                parameter_decision_candidates=[
                    "parameter.ml.dataset",
                    "parameter.ml.features",
                    "parameter.ml.split",
                    "parameter.ml.model",
                    "parameter.ml.metric",
                    "parameter.ml.uncertainty",
                    "parameter.ml.active_learning",
                ],
                required_capabilities=[
                    "capability.ml.dataset_binding",
                    "capability.ml.surrogate_training",
                    "capability.research.validation_routing",
                ],
                required_tools=[
                    "tool-audit:scikit-learn",
                    "tool-audit:mlflow",
                    "tool-audit:optuna",
                ],
                required_authorizations=[],
                expected_artifacts=[
                    "ml_candidate_ranking",
                    "downstream_validation_queue",
                ],
                expected_evidence_level="proposal_only",
            ),
        ]
    return [
        _route_spec(
            workflow_type="literature_only_review",
            modeling_assumptions=[
                "unsupported fixture kind requires additional research before route expansion"
            ],
            method_profile_candidates=["method.literature.review.unsupported_kind.v1"],
            parameter_decision_candidates=["parameter.source_scope.primary_methods"],
            required_capabilities=[
                "capability.lit.source_route_and_quality",
                "capability.research.context_package",
            ],
            required_tools=["tool-audit:crossref", "tool-audit:openalex"],
            required_authorizations=[],
            expected_artifacts=["source_summary_table"],
            expected_evidence_level="background_or_method_reference",
        ),
        _route_spec(
            workflow_type="structure_preview_only",
            modeling_assumptions=[
                "unsupported fixture kind can only receive structural preview planning"
            ],
            method_profile_candidates=["method.structure_preview.generic.v1"],
            parameter_decision_candidates=["parameter.preview.system_resolution"],
            required_capabilities=["capability.structure.preview"],
            required_tools=["tool-audit:ase", "tool-audit:pymatgen"],
            required_authorizations=[],
            expected_artifacts=["structure_preview_report"],
            expected_evidence_level="engineering_preview",
        ),
    ]


def route_specs_for_question(question: ResearchQuestionModel) -> list[dict[str, object]]:
    """Return immutable-by-convention route previews for an already classified question.

    The research-decision module remains the single route catalogue.  Callers receive
    deep copies so a planning surface cannot mutate the catalogue used by controlled
    decision workflows.
    """

    if not isinstance(question, ResearchQuestionModel):
        raise TypeError("question must be a ResearchQuestionModel")
    question = ResearchQuestionModel.model_validate(question.model_dump(mode="python"))
    if question.target_system.get("research_task_kind") == "ambiguous":
        return []
    return [copy.deepcopy(route_spec) for route_spec in _route_specs_for_question(question)]


def _route_spec(
    *,
    workflow_type: str,
    modeling_assumptions: list[str],
    method_profile_candidates: list[str],
    parameter_decision_candidates: list[str],
    required_capabilities: list[str],
    required_tools: list[str],
    required_authorizations: list[str],
    expected_artifacts: list[str],
    expected_evidence_level: str,
) -> dict[str, object]:
    return {
        "workflow_type": workflow_type,
        "modeling_assumptions": modeling_assumptions,
        "method_profile_candidates": method_profile_candidates,
        "parameter_decision_candidates": parameter_decision_candidates,
        "required_capabilities": required_capabilities,
        "required_tools": required_tools,
        "required_authorizations": required_authorizations,
        "expected_artifacts": expected_artifacts,
        "expected_evidence_level": expected_evidence_level,
    }


def _candidate_from_route_spec(
    *,
    route_spec: Mapping[str, object],
    question: ResearchQuestionModel,
    context: ResearchContextPackageModel,
    target_property: str,
    sequence: int,
) -> CandidateWorkflowModel:
    workflow_type = _spec_str(route_spec, "workflow_type")
    return CandidateWorkflowModel(
        workflow_id=(f"candidate.{question.research_question_id}.{sequence:02d}.{workflow_type}"),
        workflow_type=workflow_type,
        target_property=target_property,
        research_question_ref=question.research_question_id,
        research_context_ref=context.context_id,
        source_refs=list(context.source_records),
        operator_ref=context.operator_ref,
        method_refs=list(context.method_refs),
        evidence_refs=list(context.evidence_refs),
        modeling_assumptions=_spec_str_list(route_spec, "modeling_assumptions"),
        method_profile_candidates=_spec_str_list(route_spec, "method_profile_candidates"),
        parameter_decision_candidates=_spec_str_list(route_spec, "parameter_decision_candidates"),
        required_capabilities=_spec_str_list(route_spec, "required_capabilities"),
        required_tools=_spec_str_list(route_spec, "required_tools"),
        required_authorizations=_spec_str_list(route_spec, "required_authorizations"),
        expected_artifacts=_spec_str_list(route_spec, "expected_artifacts"),
        expected_evidence_level=_spec_str(route_spec, "expected_evidence_level"),
        score_breakdown={
            "scientific_fit": "pending_workflow_score_matrix",
            "evidence_strength": context.evidence_ceiling,
            "source_support": {
                "method_refs": len(context.method_evidence),
                "parameter_refs": len(context.parameter_evidence),
            },
        },
        rejection_or_selection_rationale="pending TASK-C2-004 scoring and selection",
        forbidden_outputs=context.forbidden_outputs,
    )
