from __future__ import annotations

import importlib.util

import pytest
from chem_compute_core.contracts import (
    EngineFamily,
    MethodProfile,
    ScientificDecisionBinding,
    ScientificDecisionConsumption,
    ScientificDecisionContext,
    scientific_decision_content_sha256,
)
from chem_compute_vasp.modeling import (
    AdsorbateModelingRequest,
    CalculatorRegistry,
    CalculatorSpec,
    CandidateRankingRequest,
    CrystalSearchRequest,
    DefectFormationEnergyRequest,
    DefectModelingRequest,
    ElasticAnalysisRequest,
    ElasticStrainRequest,
    GeneticSearchRequest,
    GeometryOptimizationRequest,
    LocalASEPreoptimizationBackend,
    LocalModelCandidate,
    LocalStructureSnapshot,
    NebInterpolationRequest,
    NebOptimizationRequest,
    PhononAnalysisRequest,
    PhononDisplacementRequest,
    PreoptimizationRequest,
    SlabModelingRequest,
    SupercellModelingRequest,
    analyze_elastic_stress_strain,
    analyze_phonon_force_set,
    build_elastic_strain_candidates,
    build_phonon_displacements,
    build_slab_candidate,
    build_supercell_candidate,
    build_vasp_reevaluation_handoff,
    build_vasp_reevaluation_rendering_request,
    calculate_defect_formation_energy,
    deserialize_genetic_search_session,
    enumerate_adsorbate_candidates,
    enumerate_adsorption_sites,
    enumerate_defect_candidates,
    enumerate_slab_candidates,
    generate_crystal_candidates,
    interpolate_neb_candidates,
    optimize_geometry_candidate,
    optimize_neb_path,
    place_adsorbate_candidate,
    preoptimize_candidates,
    rank_candidates,
    run_genetic_search,
    serialize_genetic_search_session,
    snapshot_to_vasp_structure_inputs,
)

from chem_compute_vasp import VaspKpointsSpec, VaspPotcarPolicyManifest, render_vasp_input_bundle


def _binding(kind: str, ref: str, payload: dict) -> ScientificDecisionBinding:
    return ScientificDecisionBinding(
        decision_kind=kind,
        decision_ref=ref,
        version=1,
        content_sha256=scientific_decision_content_sha256(kind, ref, 1, payload),
        payload=payload,
    )


def _context(
    *,
    method_profile_ref: str = "pbe",
    modeling_structure_refs: list[str] | None = None,
    parameter_domain: str = "structure",
    parameter_values: dict[str, object] | None = None,
) -> ScientificDecisionContext:
    workflow = "workflow-1"
    method = _binding(
        "method_decision",
        "method-1",
        {
            "method_decision_id": "method-1",
            "selected_workflow_ref": workflow,
            "method_profile_ref": method_profile_ref,
        },
    )
    modeling = _binding(
        "modeling_decision",
        "modeling-1",
        {
            "modeling_decision_id": "modeling-1",
            "selected_workflow_ref": workflow,
            **({"structure_refs": modeling_structure_refs} if modeling_structure_refs else {}),
        },
    )
    parameter = _binding(
        "parameter_decision_set",
        "parameter-1",
        {
            "parameter_decision_set_id": "parameter-1",
            "selected_workflow_ref": workflow,
            "domain": parameter_domain,
            "parameter_values": parameter_values or {"surface_model": "candidate"},
        },
    )
    research = _binding(
        "research_decision_package",
        "rdp-1",
        {
            "research_decision_package_id": "rdp-1",
            "method_decision_ref": method.decision_ref,
            "modeling_decision_ref": modeling.decision_ref,
            "parameter_decision_set_refs": [parameter.decision_ref],
        },
    )
    consumption = ScientificDecisionConsumption.issue(
        research_decision_package=research,
        method_decision=method,
        modeling_decision=modeling,
        parameter_decision_sets=[parameter],
    )
    return ScientificDecisionContext(
        research_decision_package_ref=research.decision_ref,
        method_decision_ref=method.decision_ref,
        modeling_decision_ref=modeling.decision_ref,
        parameter_decision_set_refs=(parameter.decision_ref,),
        research_decision_package_version=research.version,
        research_decision_package_sha256=research.content_sha256,
        method_decision_version=method.version,
        method_decision_sha256=method.content_sha256,
        modeling_decision_version=modeling.version,
        modeling_decision_sha256=modeling.content_sha256,
        parameter_decision_set_versions=(parameter.version,),
        parameter_decision_set_sha256=(parameter.content_sha256,),
        task_graph_ref="graph-1",
        task_center_admission_ref="admission-1",
        state_center_snapshot_ref="state-1",
        state_center_snapshot_sha256="a" * 64,
        decision_consumption=consumption,
    )


def _cu_bulk() -> LocalStructureSnapshot:
    return LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0, 0, 0]],
    )


def test_slab_adsorption_and_supercell_are_hashed_candidates() -> None:
    context = _context()
    slab = build_slab_candidate(
        SlabModelingRequest(
            request_id="slab-1",
            decision_context=context,
            source_structure=_cu_bulk(),
            miller_index=(1, 1, 1),
            min_slab_size_angstrom=4,
            min_vacuum_size_angstrom=12,
        )
    )
    assert slab.qualification_ceiling == "engineering_validation"
    assert (
        slab.structure.content_sha256
        == slab.structure.model_validate(slab.structure.model_dump()).content_sha256
    )
    assert slab.structure.lattice_angstrom[2][2] >= 12

    adsorbate = LocalStructureSnapshot.from_payload(
        structure_id="h-atom",
        species=["H"],
        lattice_angstrom=[[10, 0, 0], [0, 10, 0], [0, 0, 10]],
        fractional_coordinates=[[0.5, 0.5, 0.5]],
        pbc=(False, False, False),
    )
    request = AdsorbateModelingRequest(
        request_id="ads-1",
        decision_context=context,
        slab=slab.structure,
        adsorbate=adsorbate,
        distance_angstrom=2,
    )
    sites = enumerate_adsorption_sites(request)
    assert sites.sites
    placed = place_adsorbate_candidate(request, sites.sites[0])
    assert len(placed.structure.species) == len(slab.structure.species) + 1
    assert placed.metadata["surface_area_angstrom2"] > 0
    assert placed.metadata["adsorbates_per_nm2"] > 0
    with pytest.raises(ValueError, match="minimum interatomic distance"):
        place_adsorbate_candidate(
            request.model_copy(update={"min_interatomic_distance_angstrom": 3.0}),
            sites.sites[0],
        )

    supercell = build_supercell_candidate(
        SupercellModelingRequest(
            request_id="sc-1",
            decision_context=context,
            source_structure=slab.structure,
            scaling_matrix=((2, 0, 0), (0, 2, 0), (0, 0, 1)),
        )
    )
    assert len(supercell.structure.species) == len(slab.structure.species) * 4


def test_surface_terminations_coverage_and_defects_are_bounded_candidates() -> None:
    context = _context()
    bulk = _cu_bulk()
    terminations = enumerate_slab_candidates(
        SlabModelingRequest(
            request_id="terminations-1",
            decision_context=context,
            source_structure=bulk,
            miller_index=(1, 1, 1),
            min_slab_size_angstrom=4,
            min_vacuum_size_angstrom=12,
        )
    )
    assert terminations
    assert all("termination_index" in candidate.metadata for candidate in terminations)

    adsorbate = LocalStructureSnapshot.from_payload(
        structure_id="h-atom",
        species=["H"],
        lattice_angstrom=[[10, 0, 0], [0, 10, 0], [0, 0, 10]],
        fractional_coordinates=[[0.5, 0.5, 0.5]],
        pbc=(False, False, False),
    )
    coverage_request = AdsorbateModelingRequest(
        request_id="coverage-1",
        decision_context=context,
        slab=terminations[0].structure,
        adsorbate=adsorbate,
        distance_angstrom=2,
        site_kinds=("ontop",),
        surface_supercell=(2, 1, 1),
        coverage_fractions=(0.5,),
        max_configurations=2,
    )
    coverage_candidates = enumerate_adsorbate_candidates(coverage_request)
    assert coverage_candidates
    assert all(candidate.metadata["coverage_fraction"] == 0.5 for candidate in coverage_candidates)
    assert all(
        candidate.metadata["surface_area_angstrom2"] > 0 for candidate in coverage_candidates
    )
    assert all(candidate.metadata["adsorbates_per_nm2"] >= 0 for candidate in coverage_candidates)

    defects = enumerate_defect_candidates(
        DefectModelingRequest(
            request_id="defect-1",
            decision_context=context,
            source_structure=bulk,
            defect_kind="substitution",
            target_species="Cu",
            substitute_species="Ag",
        )
    )
    assert len(defects) == 1
    assert defects[0].structure.species == ("Ag",)
    charged_defects = enumerate_defect_candidates(
        DefectModelingRequest(
            request_id="defect-charge-1",
            decision_context=context,
            source_structure=bulk,
            defect_kind="substitution",
            target_species="Cu",
            substitute_species="Ag",
            charge_states=(-1, 0, 1),
        )
    )
    assert [candidate.metadata["charge_state"] for candidate in charged_defects] == [-1, 0, 1]
    assert charged_defects[0].structure.structure_id.endswith("q-1")
    with pytest.raises(ValueError, match="duplicates"):
        DefectModelingRequest(
            request_id="defect-charge-duplicate",
            decision_context=context,
            source_structure=bulk,
            defect_kind="vacancy",
            target_species="Cu",
            charge_states=(0, 0),
        )


def test_neb_interpolation_preserves_endpoints_and_image_count() -> None:
    initial = _cu_bulk()
    final = LocalStructureSnapshot.from_payload(
        structure_id="cu-final",
        species=["Cu"],
        lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
        fractional_coordinates=[[0.1, 0, 0]],
    )
    images = interpolate_neb_candidates(
        NebInterpolationRequest(
            request_id="neb-1",
            initial_structure=initial,
            final_structure=final,
            intermediate_image_count=3,
        )
    )
    assert len(images) == 3
    assert all(item.structure.species == ("Cu",) for item in images)
    assert images[0].decision_context is None
    assert (
        "exploratory_structure_result_not_bound_to_scientific_decision_context"
        in images[0].warnings
    )
    assert images[0].structure.fractional_coordinates[0][0] == pytest.approx(0.025)


def test_neb_local_optimization_requires_explicit_calculator() -> None:
    from ase.calculators.emt import EMT

    context = _context()
    spec = CalculatorSpec(calculator_ref="ase.EMT", distribution="ase", version="3.29.0")
    result = optimize_neb_path(
        NebOptimizationRequest(
            request_id="neb-opt-1",
            decision_context=context,
            initial_structure=_cu_bulk(),
            final_structure=LocalStructureSnapshot.from_payload(
                structure_id="cu-neb-final",
                species=["Cu"],
                lattice_angstrom=[[3.61, 0, 0], [0, 3.61, 0], [0, 0, 3.61]],
                fractional_coordinates=[[0.1, 0, 0]],
            ),
            intermediate_image_count=1,
            calculator_spec=spec,
            max_steps=1,
        ),
        calculator=EMT(),
    )
    assert len(result) == 1
    assert result[0].metadata["calculator_ref"] == "ase.EMT"


def test_modeling_allows_unbound_local_exploration() -> None:
    request = SlabModelingRequest(
        request_id="missing-context",
        source_structure=_cu_bulk(),
        miller_index=(1, 0, 0),
        min_slab_size_angstrom=4,
        min_vacuum_size_angstrom=10,
    )
    result = build_slab_candidate(request)
    assert result.decision_context is None
    assert (
        "exploratory_structure_result_not_bound_to_scientific_decision_context" in result.warnings
    )


def test_elastic_strain_candidates_and_phonon_dependency_gate() -> None:
    context = _context()
    strained = build_elastic_strain_candidates(
        ElasticStrainRequest(
            request_id="elastic-1",
            decision_context=context,
            source_structure=_cu_bulk(),
            strain_matrices=(
                ((1.01, 0, 0), (0, 1, 0), (0, 0, 1)),
                ((1, 0, 0), (0, 0.99, 0), (0, 0, 1)),
            ),
        )
    )
    assert len(strained) == 2
    assert strained[0].warnings

    request = PhononDisplacementRequest(
        request_id="phonon-1",
        decision_context=context,
        source_structure=_cu_bulk(),
        supercell_matrix=((1, 0, 0), (0, 1, 0), (0, 0, 1)),
    )
    if importlib.util.find_spec("phonopy") is None:
        with pytest.raises(RuntimeError, match="phonopy"):
            build_phonon_displacements(request)
    else:
        assert build_phonon_displacements(request)


def test_phonon_force_set_analysis_is_shape_checked_and_hash_bound() -> None:
    context = _context()
    request = PhononAnalysisRequest(
        request_id="phonon-analysis-1",
        decision_context=context,
        source_structure=_cu_bulk(),
        supercell_matrix=((1, 0, 0), (0, 1, 0), (0, 0, 1)),
        forces=(((0.0, 0.0, 0.0),),),
        mesh=(2, 2, 2),
        temperatures_k=(300.0,),
    )
    if importlib.util.find_spec("phonopy") is None:
        with pytest.raises(RuntimeError, match="phonopy"):
            analyze_phonon_force_set(request)
    else:
        result = analyze_phonon_force_set(request)
        assert result.frequencies_cm1
        assert result.qpoints
        assert result.weights
        assert len(result.thermal_temperatures_k) == 1
        assert len(result.input_sha256) == 64
        assert result.qualification_ceiling == "engineering_validation"
        with pytest.raises(ValueError, match=r"force.*image"):
            analyze_phonon_force_set(
                request.model_copy(update={"forces": (((0.0, 0.0, 0.0), (0.0, 0.0, 0.0)),)})
            )


def test_defect_formation_energy_requires_reference_and_charge_evidence() -> None:
    context = _context()
    result = calculate_defect_formation_energy(
        DefectFormationEnergyRequest(
            request_id="formation-1",
            decision_context=context,
            defect_candidate_ref="defect-1",
            defect_total_energy_ev=-9.2,
            pristine_total_energy_ev=-10.0,
            atom_count_deltas={"Cu": -1},
            chemical_potentials_ev={"Cu": -3.0},
            chemical_potential_set_ref="mu-1",
            reference_state_refs=("bulk-cu-1",),
        )
    )
    assert result.formation_energy_ev == pytest.approx(-2.2)
    with pytest.raises(ValueError, match="charged defect"):
        DefectFormationEnergyRequest(
            request_id="formation-charged",
            decision_context=context,
            defect_candidate_ref="defect-1",
            defect_total_energy_ev=-9.2,
            pristine_total_energy_ev=-10.0,
            atom_count_deltas={"Cu": -1},
            chemical_potentials_ev={"Cu": -3.0},
            chemical_potential_set_ref="mu-1",
            reference_state_refs=("bulk-cu-1",),
            charge_state=1,
        )


def test_elastic_stress_strain_analysis_requires_independent_directions() -> None:
    context = _context()
    strains = []
    stresses = []
    for index in range(6):
        strain = [[0.0, 0.0, 0.0] for _ in range(3)]
        if index < 3:
            strain[index][index] = 0.01
        else:
            first, second = ((1, 2), (0, 2), (0, 1))[index - 3]
            strain[first][second] = 0.005
            strain[second][first] = 0.005
        strains.append(tuple(tuple(row) for row in strain))
        stresses.append(tuple(tuple(2.0 * value for value in row) for row in strain))
    result = analyze_elastic_stress_strain(
        ElasticAnalysisRequest(
            request_id="elastic-analysis-1",
            decision_context=context,
            source_structure=_cu_bulk(),
            strain_matrices=tuple(strains),
            stress_tensors=tuple(stresses),
        )
    )
    assert len(result.voigt_stiffness_gpa) == 6
    assert result.young_modulus_gpa == pytest.approx(2.0)
    assert result.fit_rmse_gpa == pytest.approx(0.0)
    assert len(result.input_sha256) == 64
    with pytest.raises(ValueError, match="six independent"):
        analyze_elastic_stress_strain(
            ElasticAnalysisRequest(
                request_id="elastic-analysis-rank-fail",
                decision_context=context,
                source_structure=_cu_bulk(),
                strain_matrices=tuple([*strains[:5], strains[0]]),
                stress_tensors=tuple([*stresses[:5], stresses[0]]),
            )
        )


def test_ase_optimization_requires_explicit_calculator_and_ranks_deterministically() -> None:
    context = _context()
    from ase.calculators.emt import EMT

    calculator_spec = CalculatorSpec(
        calculator_ref="ase.EMT",
        distribution="ase",
        version="3.29.0",
    )
    registry = CalculatorRegistry()
    registry.register(calculator_spec, lambda: EMT())
    optimized = optimize_geometry_candidate(
        GeometryOptimizationRequest(
            request_id="opt-1",
            decision_context=context,
            source_structure=_cu_bulk(),
            calculator_spec=calculator_spec,
            max_steps=2,
        ),
        calculator=registry.resolve(calculator_spec),
    )
    assert optimized.metadata["calculator_ref"] == "ase.EMT"
    assert optimized.metadata["steps"] <= 2
    with pytest.raises(ValueError, match="registered identity"):
        registry.resolve(calculator_spec.model_copy(update={"version": "0.0.0"}))
    with pytest.raises(ValueError, match="calculator instance"):
        optimize_geometry_candidate(
            GeometryOptimizationRequest(
                request_id="opt-missing",
                decision_context=context,
                source_structure=_cu_bulk(),
                calculator_spec=CalculatorSpec(
                    calculator_ref="ase.EMT",
                    distribution="ase",
                    version="3.29.0",
                ),
                max_steps=1,
            ),
            calculator=None,
        )
    ranked = rank_candidates(
        CandidateRankingRequest(
            request_id="rank-1",
            decision_context=context,
            candidate_scores_ev={"b": 1.0, "a": 1.0, "c": 2.0},
            ranking_policy_ref="policy-1",
        )
    )
    assert ranked == (("a", 1.0), ("b", 1.0), ("c", 2.0))


def test_pyxtal_search_is_bounded_and_keeps_engineering_ceiling() -> None:
    candidates = generate_crystal_candidates(
        CrystalSearchRequest(
            request_id="search-1",
            decision_context=_context(),
            species=("Si",),
            atom_counts=(2,),
            space_group=1,
            candidate_count=2,
            random_seed=7,
        )
    )
    assert candidates
    assert all(item.qualification_ceiling == "engineering_validation" for item in candidates)


def test_ase_genetic_search_is_seeded_resumable_and_model_provenance_bound() -> None:
    first = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk-1",
        species=["Cu", "O"],
        lattice_angstrom=[[3.8, 0, 0], [0, 3.8, 0], [0, 0, 3.8]],
        fractional_coordinates=[[0, 0, 0], [0.5, 0.5, 0.5]],
    )
    second = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk-2",
        species=["Cu", "O"],
        lattice_angstrom=[[3.8, 0, 0], [0, 3.8, 0], [0, 0, 3.8]],
        fractional_coordinates=[[0.1, 0.1, 0.1], [0.6, 0.6, 0.6]],
    )
    request = GeneticSearchRequest(
        request_id="ga-1",
        decision_context=_context(),
        initial_structures=(first, second),
        population_size=2,
        generations=1,
        random_seed=11,
        fitness_calculator_ref="mace-mpa-0",
        fitness_calculator_version="0.3.16",
        fitness_model_ref="MACE-MPA-0",
        fitness_model_version="2024.01",
        fitness_model_sha256="a" * 64,
    )

    def score(snapshot: LocalStructureSnapshot) -> float:
        return float(snapshot.fractional_coordinates[0][0])

    session = run_genetic_search(request, fitness=score)
    restored = deserialize_genetic_search_session(serialize_genetic_search_session(session))
    assert restored.checkpoint_sha256 == session.checkpoint_sha256
    assert restored.model_provenance["weights_sha256"] == "a" * 64
    assert any(item.generation == 1 for item in restored.candidates)
    assert all(item.parent_candidate_ids for item in restored.candidates if item.generation == 1)
    assert restored.qualification_ceiling == "engineering_validation"

    extended = request.model_copy(update={"generations": 2})
    resumed = run_genetic_search(extended, fitness=score, resume_from=restored)
    assert resumed.current_generation == 2
    assert any(item.generation == 2 for item in resumed.candidates)


def test_ase_genetic_search_rejects_tampered_checkpoint() -> None:
    first = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk-1",
        species=["Cu", "O"],
        lattice_angstrom=[[3.8, 0, 0], [0, 3.8, 0], [0, 0, 3.8]],
        fractional_coordinates=[[0, 0, 0], [0.5, 0.5, 0.5]],
    )
    second = LocalStructureSnapshot.from_payload(
        structure_id="cu-bulk-2",
        species=["Cu", "O"],
        lattice_angstrom=[list(row) for row in first.lattice_angstrom],
        fractional_coordinates=[[0.2, 0.2, 0.2], [0.7, 0.7, 0.7]],
    )
    request = GeneticSearchRequest(
        request_id="ga-2",
        decision_context=_context(),
        initial_structures=(first, second),
        population_size=2,
        generations=1,
        fitness_calculator_ref="mace-mpa-0",
        fitness_calculator_version="0.3.16",
        fitness_model_ref="MACE-MPA-0",
        fitness_model_version="2024.01",
        fitness_model_sha256="b" * 64,
    )
    import json

    payload = json.loads(
        serialize_genetic_search_session(run_genetic_search(request, fitness=lambda _: 0.0))
    )
    payload["model_provenance"]["model_ref"] = "tampered"
    with pytest.raises(ValueError, match="checkpoint hash mismatch"):
        deserialize_genetic_search_session(json.dumps(payload).encode("utf-8"))


def test_calculator_preoptimization_records_model_provenance_and_vasp_handoff_gate() -> None:
    source = _cu_bulk()
    candidate = LocalModelCandidate.issue(
        candidate_id="candidate-1",
        operation="ga",
        source_structure_ref="ga-1",
        structure=source,
        decision_context=_context(),
        algorithm_id="test",
        algorithm_version="1",
        input_payload={"source": source.payload()},
    )
    request = PreoptimizationRequest(
        request_id="preopt-1",
        decision_context=_context(),
        candidates=(candidate,),
        calculator_spec=CalculatorSpec(
            calculator_ref="ase.EMT", distribution="ase", version="3.29.0"
        ),
        model_ref="ase-emt-test",
        model_version="3.29.0",
        model_weights_sha256="c" * 64,
        max_steps=2,
    )
    from ase.calculators.emt import EMT

    records = preoptimize_candidates(
        request,
        backend=LocalASEPreoptimizationBackend(EMT),
    )
    assert records[0].model_weights_sha256 == "c" * 64
    assert records[0].qualification_ceiling == "engineering_validation"
    assert records[0].decision_context == request.decision_context
    blocked = build_vasp_reevaluation_handoff(
        record=records[0],
        vasp_render_id="render-1",
        task_graph_ref="graph-1",
        research_decision_package_ref="rdp-1",
        method_decision_ref="method-1",
        modeling_decision_ref="modeling-1",
        parameter_decision_set_refs=("parameter-1",),
    )
    assert blocked.admission_status == "blocked"
    assert "vasp_final_input_preflight_required" in blocked.blockers
    ready = build_vasp_reevaluation_handoff(
        record=records[0],
        vasp_render_id="render-1",
        task_graph_ref="graph-1",
        research_decision_package_ref="rdp-1",
        method_decision_ref="method-1",
        modeling_decision_ref="modeling-1",
        parameter_decision_set_refs=("parameter-1",),
        final_input_approval_ref="approval-1",
        submission_locator="/controlled/task-1",
        submission_ref="submission-1",
        preflight_passed=True,
    )
    assert ready.admission_status == "ready_for_submission_service"


def test_vasp_reevaluation_rendering_binds_preoptimized_bytes_and_decisions() -> None:
    source = _cu_bulk()
    candidate = LocalModelCandidate.issue(
        candidate_id="candidate-reeval",
        operation="ga",
        source_structure_ref="ga-reeval",
        structure=source,
        decision_context=_context(),
        algorithm_id="test",
        algorithm_version="1",
        input_payload={"source": source.payload()},
    )
    preopt_request = PreoptimizationRequest(
        request_id="preopt-reeval",
        decision_context=_context(),
        candidates=(candidate,),
        calculator_spec=CalculatorSpec(
            calculator_ref="ase.EMT", distribution="ase", version="3.29.0"
        ),
        model_ref="ase-emt-test",
        model_version="3.29.0",
        model_weights_sha256="d" * 64,
        max_steps=1,
    )
    from ase.calculators.emt import EMT

    record = preoptimize_candidates(
        preopt_request,
        backend=LocalASEPreoptimizationBackend(EMT),
    )[0]
    canonical_id = f"canonical.vasp.{record.optimized_structure.content_sha256}"
    decision_context = _context(
        method_profile_ref="vasp.test@1.0.0",
        modeling_structure_refs=[canonical_id],
        parameter_domain="vasp",
        parameter_values={
            "incar.ENCUT": 400,
            "parameter.vasp.kpoints": {
                "mode": "gamma",
                "mesh": [1, 1, 1],
                "shift": [0.0, 0.0, 0.0],
            },
        },
    )
    record = record.model_copy(update={"decision_context": decision_context})
    method_profile = MethodProfile(
        profile_id="vasp.test",
        version="1.0.0",
        engine_family=EngineFamily.VASP,
        software_versions=["fixture"],
        parameters={"functional": "PBE"},
        convergence={"energy": "fixture"},
        validator_gate_ids=["fixture"],
        citation_refs=["fixture"],
        known_limitations=["fixture"],
    )
    request = build_vasp_reevaluation_rendering_request(
        record=record,
        render_id="vasp-reeval.render-1",
        method_profile=method_profile,
        potcar_policy=VaspPotcarPolicyManifest(
            policy_ref="potcar.fixture",
            element_order=["Cu"],
            potential_refs=["Cu.fixture"],
            content_hashes=["sha256:" + "e" * 64],
        ),
        potcar_content_sha256="f" * 64,
        potcar_byte_length=1,
        incar_tags={},
        kpoints=VaspKpointsSpec(mode="gamma", mesh=(1, 1, 1), shift=(0.0, 0.0, 0.0)),
        canonical_object_id=canonical_id,
    )
    receipt = render_vasp_input_bundle(request)

    assert request.decision_context == decision_context
    assert receipt.decision_bound_input_manifest is not None
    bindings = {item.relative_path: item for item in receipt.decision_bound_input_manifest.files}
    for rendered in receipt.rendered_files:
        binding = bindings[rendered.relative_path]
        assert binding.content_sha256 == rendered.content_sha256
        assert binding.byte_length == len(rendered.content.encode("utf-8"))
    assert bindings["POSCAR"].content_sha256 == next(
        item.content_sha256 for item in receipt.rendered_files if item.relative_path == "POSCAR"
    )
    assert bindings["POTCAR"].content_sha256 == "f" * 64
    assert bindings["POTCAR"].byte_length == 1

    tampered = request.model_copy(
        update={"potcar_content_sha256": "0" * 64, "potcar_byte_length": 2}
    )
    tampered_receipt = render_vasp_input_bundle(tampered)
    assert tampered_receipt.decision_bound_input_manifest is not None
    assert (
        tampered_receipt.decision_bound_input_manifest.candidate_sha256
        != receipt.decision_bound_input_manifest.candidate_sha256
    )


def test_vasp_reevaluation_handoff_rejects_decision_reference_drift() -> None:
    source = _cu_bulk()
    candidate = LocalModelCandidate.issue(
        candidate_id="candidate-drift",
        operation="ga",
        source_structure_ref="ga-drift",
        structure=source,
        decision_context=_context(),
        algorithm_id="test",
        algorithm_version="1",
        input_payload={"source": source.payload()},
    )
    request = PreoptimizationRequest(
        request_id="preopt-drift",
        decision_context=_context(),
        candidates=(candidate,),
        calculator_spec=CalculatorSpec(
            calculator_ref="ase.EMT", distribution="ase", version="3.29.0"
        ),
        model_ref="ase-emt-test",
        model_version="3.29.0",
        model_weights_sha256="1" * 64,
        max_steps=1,
    )
    from ase.calculators.emt import EMT

    record = preoptimize_candidates(request, backend=LocalASEPreoptimizationBackend(EMT))[0]
    with pytest.raises(ValueError, match="decision_context research package does not match"):
        build_vasp_reevaluation_handoff(
            record=record,
            vasp_render_id="render-drift",
            task_graph_ref="graph-1",
            research_decision_package_ref="tampered-rdp",
            method_decision_ref="method-1",
            modeling_decision_ref="modeling-1",
            parameter_decision_set_refs=("parameter-1",),
        )
    with pytest.raises(ValueError, match="decision_context task graph does not match"):
        build_vasp_reevaluation_handoff(
            record=record,
            vasp_render_id="render-drift",
            task_graph_ref="tampered-graph",
            research_decision_package_ref="rdp-1",
            method_decision_ref="method-1",
            modeling_decision_ref="modeling-1",
            parameter_decision_set_refs=("parameter-1",),
        )


def test_preoptimized_snapshot_binds_to_vasp_structure_contracts() -> None:
    source = _cu_bulk()
    inputs = snapshot_to_vasp_structure_inputs(source)

    assert inputs.coordinate_mode == "direct"
    assert inputs.coordinate_set.source_ref == inputs.canonical_structure.ref()
    assert inputs.coordinate_set.coordinate_set_id == f"coordinates.vasp.{source.content_sha256}"
    assert inputs.canonical_structure.source_metadata["source_structure_sha256"] == (
        source.content_sha256
    )
    assert len(inputs.selective_dynamics_flags) == len(source.species)
    assert all(flag == (True, True, True) for flag in inputs.selective_dynamics_flags)


def test_preoptimized_snapshot_rejects_nonperiodic_vasp_re_evaluation() -> None:
    source = _cu_bulk().model_copy(update={"pbc": (True, True, False)})

    with pytest.raises(ValueError, match="fully periodic"):
        snapshot_to_vasp_structure_inputs(source)
