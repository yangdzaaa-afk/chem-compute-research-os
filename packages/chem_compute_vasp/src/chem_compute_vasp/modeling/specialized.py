"""Finite static-displacement/strain/neutral-defect handoffs for existing analyzers.

This module adds no scientific solver. Candidate geometry and analysis remain
owned by the existing modeling APIs; pymatgen reads VASP's final ionic step.
"""

from __future__ import annotations

from collections import Counter
from io import StringIO
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import numpy as np

from chem_compute_vasp.modeling.adapters import snapshot_to_ase
from chem_compute_vasp.modeling.defects import DefectModelingRequest, enumerate_defect_candidates
from chem_compute_vasp.modeling.elastic import ElasticStrainRequest, build_elastic_strain_candidates
from chem_compute_vasp.modeling.phonon import PhononDisplacementRequest, build_phonon_displacements
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot

SPECIALIZED_POLICY = "static-specialized-series.v1"


def build_specialized_series(kind: str, request: dict[str, Any], parameters: dict[str, Any]) -> list[dict[str, Any]]:
    """Derive a bounded, ordered series. Inputs cannot supply their own task graph."""
    if parameters.get("policy") != SPECIALIZED_POLICY:
        raise ValueError("specialized_policy_must_be_explicit_static-specialized-series.v1")
    allowed = {
        "phonon": {"policy", "mesh", "temperatures_k", "cutoff_frequency_cm1", "pretend_real",
                   "force_constant_calculator", "imaginary_frequency_tolerance_cm1"},
        "elastic": {"policy"},
        "defect": {"policy", "chemical_potentials_ev", "chemical_potential_set_ref", "reference_structures"},
    }[kind]
    if set(parameters) - allowed:
        raise ValueError("specialized_analysis_parameters_unsupported_or_supplied_results")
    models: dict[str, Any] = {"phonon": PhononDisplacementRequest, "elastic": ElasticStrainRequest,
              "defect": DefectModelingRequest}
    model = models[kind].model_validate(request)
    source = model.source_structure
    if source.pbc != (True, True, True) or not source.species:
        raise ValueError("specialized_series_requires_nonempty_periodic_source")
    if kind == "phonon":
        candidates = build_phonon_displacements(model)
    elif kind == "elastic":
        # The existing generator left-multiplies row lattice vectors. Limit
        # this first connection to an aligned cubic cell so the supplied
        # symmetric deformation has the same Cartesian components.
        cell = np.asarray(source.lattice_angstrom)
        if not np.allclose(cell, np.eye(3) * cell[0, 0], atol=1e-8) or cell[0, 0] <= 0:
            raise ValueError("elastic_series_v1_requires_axis_aligned_cubic_source_cell")
        if len(model.strain_matrices) < 6:
            raise ValueError("elastic_series_requires_six_independent_strain_directions")
        strains = []
        for deformation in model.strain_matrices:
            array = np.asarray(deformation)
            strain = array - np.eye(3)
            if not np.allclose(array, array.T, atol=1e-10) or np.max(np.abs(strain)) > 0.02:
                raise ValueError("elastic_series_v1_requires_symmetric_small_deformations_le_0.02")
            strains.append([strain[0, 0], strain[1, 1], strain[2, 2],
                            strain[1, 2], strain[0, 2], strain[0, 1]])
        if np.linalg.matrix_rank(strains) < 6:
            raise ValueError("elastic_series_requires_six_independent_strain_directions")
        candidates = build_elastic_strain_candidates(model)
    else:
        if model.charge_states != (0,):
            raise ValueError("defect_series_v1_supports_neutral_defects_only")
        for name in ("chemical_potentials_ev", "chemical_potential_set_ref", "reference_structures"):
            if not parameters.get(name):
                raise ValueError("defect_series_requires_explicit_" + name)
        candidates = enumerate_defect_candidates(model)
    if not candidates:
        raise ValueError("specialized_series_has_no_candidates")
    series = []
    if kind in {"elastic", "defect"}:
        series.append(_entry("host", source, {"role": "host"}))
    for index, candidate in enumerate(candidates):
        snapshot = candidate.structure
        if not snapshot.species:
            raise ValueError("specialized_series_empty_defect_structure")
        metadata: dict[str, Any] = {"role": "candidate", "index": index,
                    "candidate_id": candidate.candidate_id, "candidate": candidate.model_dump(mode="json")}
        if kind == "defect":
            site = candidate.metadata.get("site_index")
            if not isinstance(site, int) or not 0 <= site < len(source.species):
                raise ValueError("defect_series_requires_explicit_valid_source_site_index")
            species = list(source.species)
            positions = list(source.fractional_coordinates)
            if species[site] != model.target_species:
                raise ValueError("defect_target_source_site_species_mismatch")
            if model.defect_kind == "vacancy":
                del species[site]
                del positions[site]
            else:
                species[site] = model.substitute_species
            if (list(snapshot.species) != species
                or not np.allclose(snapshot.lattice_angstrom, source.lattice_angstrom, atol=1e-8)
                or not np.allclose(snapshot.fractional_coordinates, positions, atol=1e-8)):
                raise ValueError("defect_generated_geometry_source_site_or_order_mismatch")
            delta = Counter(snapshot.species)
            delta.subtract(Counter(source.species))
            metadata["atom_count_deltas"] = {s: n for s, n in delta.items() if n}
            if set(metadata["atom_count_deltas"]) != set(parameters["chemical_potentials_ev"]):
                raise ValueError("defect_chemical_potential_species_mismatch")
        series.append(_entry(f"candidate-{index:03d}", snapshot, metadata))
    if kind == "defect":
        references = parameters["reference_structures"]
        if set(references) != set(parameters["chemical_potentials_ev"]):
            raise ValueError("defect_reference_species_mismatch")
        for index, (species, raw) in enumerate(sorted(references.items())):
            reference = LocalStructureSnapshot.model_validate(raw)
            if not reference.species or set(reference.species) != {species}:
                raise ValueError("defect_reference_v1_requires_matching_elemental_structure")
            if not np.isfinite(parameters["chemical_potentials_ev"][species]):
                raise ValueError("defect_chemical_potential_must_be_finite")
            series.append(_entry(f"reference-{index:03d}", reference,
                                 {"role": "reference", "species": species}))
    if len(series) > 32:
        raise ValueError("specialized_series_v1_maximum_32_calculations")
    return series


def _entry(key: Any, snapshot: Any, metadata: Any) -> Any:
    from ase.io.vasp import write_vasp

    output = StringIO()
    # Keep the exact generated atom order, including repeated element blocks.
    write_vasp(output, snapshot_to_ase(snapshot), direct=True, sort=False)
    return {"key": key, "structure": snapshot.model_dump(mode="json"),
            "poscar": output.getvalue(), "metadata": metadata}


def read_specialized_observation(directory: str, entry: dict[str, Any]) -> dict[str, Any]:
    """Read complete final-step data, never borrow a prior step's missing array.

    VASP XML forces are eV/Angstrom; XML stress is compressive kbar. The existing
    elastic analyzer consumes tensile GPa, hence the explicit -0.1 conversion.
    All v1 calculations are static and must retain their prescribed geometry.
    """
    from pymatgen.io.vasp.inputs import Poscar
    from pymatgen.io.vasp.outputs import Vasprun

    root = Path(directory)
    expected = LocalStructureSnapshot.model_validate(entry["structure"])
    from chem_compute_vasp.parse import _parse_outcar_text

    outcar = _parse_outcar_text((root / "OUTCAR").read_text())
    if not outcar["completed"] or outcar.get("run_header_count", 1) != 1:
        raise ValueError("specialized_outcar_incomplete_or_multiple_runs")
    xml = ElementTree.parse(root / "vasprun.xml").getroot()
    calculations = xml.findall("./calculation")
    if not calculations:
        raise ValueError("specialized_final_calculation_missing")
    for name, unit in (("forces", "eV/angstrom"), ("stress", "kbar")):
        arrays = calculations[-1].findall(f"varray[@name='{name}']")
        if len(arrays) != 1 or arrays[0].get("unit", unit) != unit:
            raise ValueError("specialized_final_" + name + "_array_or_unit_invalid")
    if len(calculations[-1].findall("energy")) != 1 or len(calculations[-1].findall("structure")) != 1:
        raise ValueError("specialized_final_energy_or_structure_ambiguous")
    energies = calculations[-1].findall("energy/i[@name='e_0_energy']")
    if len(energies) != 1 or energies[0].get("unit", "eV") != "eV":
        raise ValueError("specialized_final_energy_value_or_unit_invalid")
    poscar = Poscar.from_file(root / "POSCAR", check_for_potcar=False).structure
    run = Vasprun(root / "vasprun.xml", parse_dos=False, parse_eigen=False,
                  parse_projected_eigen=False, parse_potcar_file=False,
                  exception_on_bad_xml=True)
    if not run.ionic_steps or not run.ionic_steps[-1].get("electronic_steps") or not run.converged_electronic:
        raise ValueError("specialized_final_electronic_step_missing_or_unconverged")
    if int(run.parameters.get("NSW", -1)) != 0 or int(run.parameters.get("IBRION", 0)) != -1:
        raise ValueError("specialized_v1_requires_static_NSW0_IBRIONminus1")
    last = run.ionic_steps[-1]
    contcar = Poscar.from_file(root / "CONTCAR", check_for_potcar=False).structure
    for structure in (poscar, contcar, run.initial_structure, last.get("structure"), run.final_structure):
        if structure is None or [str(site.specie) for site in structure] != list(expected.species):
            raise ValueError("specialized_output_atom_order_mismatch")
        if not np.allclose(structure.lattice.matrix, expected.lattice_angstrom, atol=2e-6, rtol=0):
            raise ValueError("specialized_output_cell_mismatch")
        delta = structure.frac_coords - np.asarray(expected.fractional_coordinates)
        if not np.allclose((delta - np.rint(delta)) @ structure.lattice.matrix, 0, atol=2e-6):
            raise ValueError("specialized_output_prescribed_geometry_mismatch")
    forces = np.asarray(last.get("forces"), dtype=float)
    stress = np.asarray(last.get("stress"), dtype=float)
    energy = last.get("e_0_energy")
    if forces.shape != (len(expected.species), 3) or not np.isfinite(forces).all():
        raise ValueError("specialized_final_forces_missing_or_invalid")
    if stress.shape != (3, 3) or not np.isfinite(stress).all():
        raise ValueError("specialized_final_stress_missing_or_invalid")
    if energy is None or not np.isfinite(energy):
        raise ValueError("specialized_final_sigma0_energy_missing_or_invalid")
    return {"key": entry["key"], "structure_sha256": expected.content_sha256,
            "metadata": entry["metadata"], "final_step_index": len(run.ionic_steps) - 1,
            "forces": forces.tolist(), "force_unit": "eV/angstrom",
            "stress": (-0.1 * stress).tolist(), "stress_unit": "GPa",
            "stress_conversion": "vasp_compressive_kbar_to_tensile_GPa:-0.1.v1",
            "energy_ev": float(energy), "energy_kind": "e_0_energy", "energy_unit": "eV"}


def specialized_analysis_calls(kind: str, request: dict[str, Any], parameters: dict[str, Any],
                               observations: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    """Construct existing public analysis inputs in generated candidate order."""
    source = request["source_structure"]
    base = {"request_id": request["request_id"] + ".analysis", "source_structure": source}
    candidates = [item for item in observations if item["metadata"]["role"] == "candidate"]
    if kind == "phonon":
        options = {k: v for k, v in parameters.items() if k != "policy"}
        if set(options) & {"forces", "source_structure", "supercell_matrix", "request_id"}:
            raise ValueError("specialized_analysis_cannot_override_collected_data")
        return [("vasp_modeling_phonon_analyze", {
            **base, **options, "supercell_matrix": request["supercell_matrix"],
            "displacement_distance_angstrom": request.get("displacement_distance_angstrom", 0.01),
            "forces": [item["forces"] for item in candidates],
        })]
    if kind == "elastic":
        host = observations[0]
        return [("vasp_modeling_elastic_analyze", {
            **base, "strain_matrices": [(np.asarray(d) - np.eye(3)).tolist()
                                        for d in request["strain_matrices"]],
            "stress_tensors": [(np.asarray(item["stress"]) - np.asarray(host["stress"])).tolist()
                               for item in candidates], "stress_unit": "GPa",
        })]
    host = observations[0]
    references = [item for item in observations if item["metadata"]["role"] == "reference"]
    refs = [f"calculated-reference:{item['key']}:{item['structure_sha256']}:"
            f"{item['artifact_hashes']['vasprun.xml']}" for item in references]
    return [("vasp_modeling_defect_formation_energy", {
        "request_id": base["request_id"] + "." + item["key"],
        "defect_candidate_ref": item["metadata"]["candidate_id"],
        "defect_total_energy_ev": item["energy_ev"], "pristine_total_energy_ev": host["energy_ev"],
        "atom_count_deltas": item["metadata"]["atom_count_deltas"],
        "chemical_potentials_ev": parameters["chemical_potentials_ev"],
        "chemical_potential_set_ref": parameters["chemical_potential_set_ref"],
        "reference_state_refs": refs, "charge_state": 0,
        "correction_terms_ev": [], "correction_evidence_refs": [],
    }) for item in candidates]
