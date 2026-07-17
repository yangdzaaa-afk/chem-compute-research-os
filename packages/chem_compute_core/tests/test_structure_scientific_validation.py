from __future__ import annotations

from chem_compute_core.contracts import (
    CanonicalMolecule,
    CoordinateSet,
    DomainRef,
    EngineFamily,
    GateStatus,
    MethodProfile,
    Quantity,
    QuantityKind,
    ReferenceState,
    StructureConditionSet,
    StructureUnitConversion,
    TopologyDescriptor,
    TopologyReviewPacket,
)
from chem_compute_core.structure_validation import (
    STRUCTURE_SCIENTIFIC_VALIDATION_CONTRACT_VERSION,
    method_profile_sha256,
    validate_coordinate_unit_consistency,
    validate_method_profile_integrity,
    validate_reference_state_completeness,
    validate_structure_scientific_inputs,
    validate_topology_consistency,
)

import chem_compute_core as core


def _ref(ref_id: str, ref_type: str) -> DomainRef:
    return DomainRef(ref_id=ref_id, ref_type=ref_type)


def _method_profile() -> MethodProfile:
    return MethodProfile(
        profile_id="gaussian.sp.b3lyp.v1",
        version="1.0.0",
        engine_family=EngineFamily.GAUSSIAN,
        software_versions=["Gaussian 16.A03"],
        parameters={"functional": "B3LYP", "basis": "6-31G(d)"},
        convergence={"scf_energy_hartree": 1.0e-8},
        validator_gate_ids=[
            "core.structure.topology.v1",
            "core.structure.units.v1",
            "core.structure.reference_state.v1",
        ],
        citation_refs=["doi:10.1063/1.464913"],
        known_limitations=["Fixture-only profile for gate tests."],
    )


def _structure_bundle() -> tuple[
    CanonicalMolecule,
    CoordinateSet,
    TopologyDescriptor,
    TopologyReviewPacket,
]:
    structure_ref = _ref("canonical.molecule.water.001", "canonical_molecule")
    coordinate_ref = _ref("coordinates.water.001", "coordinate_set")
    topology_ref = _ref("topology.water.001", "topology_descriptor")
    coordinates = CoordinateSet(
        coordinate_set_id=coordinate_ref.ref_id,
        coordinate_system="cartesian",
        unit="angstrom",
        atom_labels=["O", "H", "H"],
        coordinates=[
            (0.0, 0.0, 0.0),
            (0.9572, 0.0, 0.0),
            (-0.2390, 0.9270, 0.0),
        ],
        source_ref=_ref("artifact.water.xyz", "artifact"),
    )
    topology = TopologyDescriptor(
        topology_descriptor_id=topology_ref.ref_id,
        system_ref=structure_ref,
        atom_count=3,
        bond_count=2,
        source_ref=_ref("artifact.water.sdf", "artifact"),
        bond_refs=[
            _ref("bond.water.oh.1", "bond"),
            _ref("bond.water.oh.2", "bond"),
        ],
    )
    review = TopologyReviewPacket(
        topology_review_packet_id="topology.review.water.001",
        system_ref=structure_ref,
        charge_balance_status=GateStatus.PASS,
        parameterization_status=GateStatus.PASS,
        human_review_required=False,
    )
    structure = CanonicalMolecule(
        canonical_object_id=structure_ref.ref_id,
        source_artifact_ref=_ref("artifact.water.sdf", "artifact"),
        representation_kind="molecule",
        element_symbols=["O", "H", "H"],
        coordinate_ref=coordinate_ref,
        coordinate_units="nm",
        charge=0,
        spin_multiplicity=1,
        provenance_refs=[_ref("provenance.water.import", "provenance_event")],
        topology_ref=topology_ref,
        condition_set_ref=_ref("condition.water.001", "condition_set"),
    )
    return structure, coordinates, topology, review


def _unit_conversion() -> StructureUnitConversion:
    return StructureUnitConversion(
        unit_conversion_id="unit.water.angstrom-to-nm",
        quantity_kind=QuantityKind.LENGTH,
        input_unit="angstrom",
        output_unit="nm",
        scale_factor=0.1,
        source_ref=_ref("source.pint.0.25.3", "software_dependency"),
    )


def _reference_state(
    profile: MethodProfile,
) -> tuple[ReferenceState, StructureConditionSet]:
    condition = StructureConditionSet(
        condition_set_id="condition.water.001",
        temperature=Quantity(kind=QuantityKind.TEMPERATURE, value=298.15, unit="K"),
        pressure=Quantity(kind=QuantityKind.PRESSURE, value=1.0, unit="bar"),
        standard_state="gas",
        solvent_model="vacuum",
        electrochemical_context={"applicable": False},
    )
    reference = ReferenceState(
        reference_state_id="reference.water.energy.001",
        rule_kernel_ref=_ref("rule-kernel.reference-state.v1", "scientific_rule_kernel"),
        evidence_ledger_ref=_ref("ledger.reference.water.001", "evidence_ledger"),
        claim_release_policy_ref=_ref("policy.no-release.fixture", "claim_release_policy"),
        method_profile_refs=[profile.ref()],
        source_object_ref=_ref("result.water.reference.001", "analysis_result"),
        reference_value=Quantity(kind=QuantityKind.ENERGY, value=-76.4, unit="eV"),
        unit_system="eV",
        condition_refs=[condition.ref()],
        condition_summary={
            "temperature": "298.15 K",
            "pressure": "1 bar",
            "standard_state": "gas",
            "solvent_model": "vacuum",
            "electrochemical_context": {"applicable": False},
        },
        consistency_policy_ref=_ref(
            "policy.reference-state-consistency.v1",
            "consistency_policy",
        ),
    )
    return reference, condition


def test_structure_scientific_validation_api_is_versioned_and_exported() -> None:
    assert (
        STRUCTURE_SCIENTIFIC_VALIDATION_CONTRACT_VERSION
        == "chem_compute_core.structure_scientific_validation.v1"
    )
    assert (
        core.STRUCTURE_SCIENTIFIC_VALIDATION_CONTRACT_VERSION
        == STRUCTURE_SCIENTIFIC_VALIDATION_CONTRACT_VERSION
    )
    assert core.validate_structure_scientific_inputs is validate_structure_scientific_inputs


def test_complete_explicit_structure_inputs_pass_all_scientific_gates() -> None:
    structure, coordinates, topology, review = _structure_bundle()
    profile = _method_profile()
    reference, condition = _reference_state(profile)

    gates = validate_structure_scientific_inputs(
        structure=structure,
        coordinates=coordinates,
        topology=topology,
        topology_review=review,
        unit_conversions=[_unit_conversion()],
        reference_state=reference,
        condition_set=condition,
        method_profile=profile,
        previous_method_profile=profile.model_copy(deep=True),
    )

    assert [gate.gate_id for gate in gates] == [
        "core.structure.topology.v1",
        "core.structure.units.v1",
        "core.structure.reference_state.v1",
        "core.structure.method_profile.v1",
    ]
    assert all(gate.status == GateStatus.PASS for gate in gates)
    assert all("final_input" not in gate.message.lower() for gate in gates)


def test_topology_gate_rejects_atom_count_and_structure_ref_mismatch() -> None:
    structure, coordinates, topology, review = _structure_bundle()
    invalid_topology = topology.model_copy(
        update={
            "atom_count": 2,
            "system_ref": _ref("canonical.molecule.other", "canonical_molecule"),
        }
    )

    gate = validate_topology_consistency(
        structure=structure,
        coordinates=coordinates,
        topology=invalid_topology,
        topology_review=review,
    )

    assert gate.status == GateStatus.FAIL
    assert "topology_atom_count_mismatch" in gate.blockers
    assert "topology_system_ref_mismatch" in gate.blockers


def test_topology_gate_blocks_unresolved_review_and_missing_bonds() -> None:
    structure, coordinates, topology, review = _structure_bundle()
    unresolved_review = review.model_copy(
        update={
            "missing_bonds": ["O-H bond order"],
            "parameterization_status": GateStatus.BLOCKED,
            "human_review_required": True,
            "blockers": ["bond order requires review"],
        }
    )

    gate = validate_topology_consistency(
        structure=structure,
        coordinates=coordinates,
        topology=topology,
        topology_review=unresolved_review,
    )

    assert gate.status == GateStatus.BLOCKED
    assert "topology_review_has_missing_bonds" in gate.blockers
    assert "topology_parameterization_not_pass" in gate.blockers
    assert "topology_human_review_required" in gate.blockers


def test_unit_gate_rejects_missing_or_incorrect_conversion() -> None:
    structure, coordinates, _, _ = _structure_bundle()

    missing = validate_coordinate_unit_consistency(
        structure=structure,
        coordinates=coordinates,
        unit_conversions=[],
    )
    wrong_scale = validate_coordinate_unit_consistency(
        structure=structure,
        coordinates=coordinates,
        unit_conversions=[_unit_conversion().model_copy(update={"scale_factor": 1.0})],
    )

    assert missing.status == GateStatus.BLOCKED
    assert "missing_coordinate_unit_conversion" in missing.blockers
    assert wrong_scale.status == GateStatus.FAIL
    assert "unit_conversion_scale_mismatch" in wrong_scale.blockers


def test_unit_gate_rejects_missing_units_and_incompatible_dimensions() -> None:
    structure, coordinates, _, _ = _structure_bundle()

    missing_units = validate_coordinate_unit_consistency(
        structure=structure.model_copy(update={"coordinate_units": None}),
        coordinates=coordinates,
        unit_conversions=[_unit_conversion()],
    )
    incompatible = validate_coordinate_unit_consistency(
        structure=structure,
        coordinates=coordinates.model_copy(update={"unit": "second"}),
        unit_conversions=[
            _unit_conversion().model_copy(update={"input_unit": "second"})
        ],
    )

    assert missing_units.status == GateStatus.BLOCKED
    assert "missing_structure_coordinate_units" in missing_units.blockers
    assert incompatible.status == GateStatus.FAIL
    assert "incompatible_coordinate_units" in incompatible.blockers


def test_reference_state_gate_blocks_missing_reference_state() -> None:
    structure, _, _, _ = _structure_bundle()
    profile = _method_profile()

    gate = validate_reference_state_completeness(
        structure=structure,
        reference_state=None,
        condition_set=None,
        method_profile=profile,
    )

    assert gate.status == GateStatus.BLOCKED
    assert gate.blockers == ["missing_reference_state"]


def test_reference_state_gate_rejects_incomplete_conditions_and_method_binding() -> None:
    structure, _, _, _ = _structure_bundle()
    profile = _method_profile()
    reference, condition = _reference_state(profile)
    incomplete_reference = reference.model_copy(
        update={
            "method_profile_refs": [],
            "source_object_ref": None,
            "reference_value": None,
            "unit_system": None,
            "condition_refs": [],
            "condition_summary": {},
            "consistency_policy_ref": None,
        }
    )
    incomplete_condition = condition.model_copy(
        update={
            "temperature": None,
            "pressure": None,
            "standard_state": None,
            "solvent_model": None,
            "electrochemical_context": {},
        }
    )

    gate = validate_reference_state_completeness(
        structure=structure,
        reference_state=incomplete_reference,
        condition_set=incomplete_condition,
        method_profile=profile,
    )

    assert gate.status == GateStatus.FAIL
    assert set(gate.blockers) >= {
        "missing_reference_source_object",
        "missing_reference_value",
        "missing_reference_unit_system",
        "missing_reference_condition_ref",
        "missing_reference_condition_summary",
        "missing_reference_consistency_policy",
        "reference_method_profile_mismatch",
        "missing_reference_temperature",
        "missing_reference_pressure",
        "missing_reference_standard_state",
        "missing_reference_solvent_model",
        "missing_reference_electrochemical_context",
    }


def test_method_profile_gate_rejects_implicit_defaults_and_unversioned_drift() -> None:
    previous = _method_profile()
    changed = previous.model_copy(
        update={"parameters": {"functional": "B3LYP", "basis": "auto"}}
    )

    gate = validate_method_profile_integrity(
        method_profile=changed,
        previous_method_profile=previous,
    )

    assert gate.status == GateStatus.FAIL
    assert "method_profile_contains_implicit_default:parameters.basis" in gate.blockers
    assert "method_profile_changed_without_version_bump" in gate.blockers
    assert len(
        [ref for ref in gate.evidence_refs if ref.startswith("method_profile_sha256:")]
    ) == 2
    assert "method_profile_engine_family:gaussian" in gate.evidence_refs
    assert method_profile_sha256(previous) != method_profile_sha256(changed)


def test_method_profile_gate_accepts_explicit_version_bump() -> None:
    previous = _method_profile()
    changed = previous.model_copy(
        update={
            "version": "1.0.1",
            "parameters": {"functional": "B3LYP", "basis": "def2-SVP"},
        }
    )

    gate = validate_method_profile_integrity(
        method_profile=changed,
        previous_method_profile=previous,
    )

    assert gate.status == GateStatus.PASS
    assert gate.blockers == []


def test_structure_gates_revalidate_copied_pydantic_inputs() -> None:
    structure, coordinates, topology, review = _structure_bundle()
    invalid_structure = structure.model_copy(update={"spin_multiplicity": 0})
    invalid_profile = _method_profile().model_copy(update={"software_versions": []})

    topology_gate = validate_topology_consistency(
        structure=invalid_structure,
        coordinates=coordinates,
        topology=topology,
        topology_review=review,
    )
    profile_gate = validate_method_profile_integrity(method_profile=invalid_profile)

    assert topology_gate.status == GateStatus.FAIL
    assert topology_gate.blockers == ["invalid_canonical_structure_contract"]
    assert profile_gate.status == GateStatus.FAIL
    assert profile_gate.blockers == ["invalid_method_profile_contract"]
