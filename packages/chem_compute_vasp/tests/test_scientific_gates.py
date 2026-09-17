from __future__ import annotations

import pytest
from chem_compute_core.contracts import ClaimEligibility, GateStatus
from chem_compute_vasp.scientific_gates import (
    VaspMagnetismGateInput,
    VaspMethodProfileBinding,
    VaspPathQualityGateInput,
    VaspQualificationCeiling,
    VaspScientificGateBundle,
    VaspStaticSettingsGateInput,
    VaspSystemQualityGateInput,
    VaspTopologyGateInput,
    assemble_scientific_gate_bundle,
    evaluate_magnetism_gate,
    evaluate_path_quality_gate,
    evaluate_static_settings_gate,
    evaluate_system_quality_gate,
    evaluate_topology_gate,
)

PROFILE = VaspMethodProfileBinding(
    profile_id="vasp.neb.scientific.v1",
    profile_version="1",
    profile_sha256="d" * 64,
)


def test_magnetism_and_topology_gates_block_incomplete_evidence() -> None:
    blocked = evaluate_magnetism_gate(
        VaspMagnetismGateInput(
            method_profile=PROFILE,
            intended_magnetic_state="FM",
            observed_magnetic_state="AFM",
            local_moments_complete=False,
            local_moments_finite=True,
            spin_polarized=True,
            ispin=1,
            magmom_declared=False,
            evidence_refs=("parser.local_moments",),
        )
    )
    assert blocked.gate.status is GateStatus.BLOCKED
    assert "local_moments_incomplete" in blocked.gate.blockers
    assert "observed_magnetic_state_mismatch" in blocked.gate.blockers
    assert blocked.scientific_success is False

    topology = evaluate_topology_gate(
        VaspTopologyGateInput(
            method_profile=PROFILE,
            coordination_deviations=2,
            bond_length_outliers=1,
            topology_review_required=True,
            evidence_refs=("topology.review",),
        )
    )
    assert topology.qualification_ceiling is VaspQualificationCeiling.BLOCKED


def test_path_static_system_gates_and_bundle_ceiling() -> None:
    path = evaluate_path_quality_gate(
        VaspPathQualityGateInput(
            method_profile=PROFILE,
            image_count=5,
            rmsd_max=0.1,
            rmsd_limit=0.2,
            spacing_cv=0.05,
            spacing_cv_limit=0.1,
            force_path_max=0.02,
            force_path_limit=0.05,
            evidence_refs=("neb.path",),
        )
    )
    assert path.gate.status is GateStatus.PASS

    static = evaluate_static_settings_gate(
        VaspStaticSettingsGateInput(
            method_profile=PROFILE,
            prec="Accurate",
            expected_prec="Accurate",
            ismear=0,
            expected_ismear=0,
            sigma=0.05,
            expected_sigma=0.05,
            lreal="False",
            expected_lreal="False",
            ldipol=True,
            expected_ldipol=True,
            evidence_refs=("incar.static",),
        )
    )
    assert static.gate.status is GateStatus.PASS

    system = evaluate_system_quality_gate(
        VaspSystemQualityGateInput(
            method_profile=PROFILE,
            system_kind="surface",
            vacuum_angstrom=15.0,
            vacuum_minimum=12.0,
            coverage_known=True,
            kpoint_density_ok=True,
            reference_state_bound=True,
            evidence_refs=("system.slab",),
        )
    )
    assert system.gate.status is GateStatus.PASS

    magnetism = evaluate_magnetism_gate(
        VaspMagnetismGateInput(
            method_profile=PROFILE,
            intended_magnetic_state="NM",
            local_moments_complete=True,
            local_moments_finite=True,
            spin_polarized=False,
            ispin=1,
            magmom_declared=False,
            evidence_refs=("magnetism.state",),
        )
    )
    topology = evaluate_topology_gate(
        VaspTopologyGateInput(
            method_profile=PROFILE,
            coordination_deviations=0,
            bond_length_outliers=0,
            topology_review_required=False,
            evidence_refs=("topology.review",),
        )
    )

    bundle = assemble_scientific_gate_bundle((magnetism, topology, path, static, system))
    assert bundle.overall_ceiling is VaspQualificationCeiling.INTERNAL_REVIEW
    assert bundle.overall_claim_eligibility is ClaimEligibility.INTERNAL_REVIEW
    assert bundle.scientific_success is False
    assert bundle.claim_release_allowed is False

    blocked_bundle = assemble_scientific_gate_bundle(
        (
            magnetism,
            topology,
            path,
            static,
            evaluate_system_quality_gate(
                VaspSystemQualityGateInput(
                    method_profile=PROFILE,
                    system_kind="surface",
                    vacuum_angstrom=8.0,
                    vacuum_minimum=12.0,
                    coverage_known=False,
                    kpoint_density_ok=False,
                    reference_state_bound=False,
                )
            ),
        )
    )
    assert blocked_bundle.overall_ceiling is VaspQualificationCeiling.BLOCKED
    assert any("surface_vacuum_below_minimum" in item for item in blocked_bundle.blockers)


def test_scientific_gate_bundle_rejects_incomplete_duplicate_and_mixed_profiles() -> None:
    path = evaluate_path_quality_gate(
        VaspPathQualityGateInput(
            method_profile=PROFILE,
            image_count=5,
            rmsd_max=0.1,
            rmsd_limit=0.2,
            spacing_cv=0.05,
            spacing_cv_limit=0.1,
            force_path_max=0.02,
            force_path_limit=0.05,
            evidence_refs=("neb.path",),
        )
    )

    with pytest.raises(ValueError, match="exactly one assessment"):
        assemble_scientific_gate_bundle((path,))
    with pytest.raises(ValueError, match="exactly one assessment"):
        assemble_scientific_gate_bundle((path, path, path, path, path))

    other_profile = PROFILE.model_copy(update={"profile_version": "2"})
    mixed = evaluate_system_quality_gate(
        VaspSystemQualityGateInput(
            method_profile=other_profile,
            system_kind="bulk",
            coverage_known=True,
            kpoint_density_ok=True,
            reference_state_bound=True,
            evidence_refs=("system.bulk",),
        )
    )
    magnetism = evaluate_magnetism_gate(
        VaspMagnetismGateInput(
            method_profile=PROFILE,
            intended_magnetic_state="NM",
            local_moments_complete=True,
            local_moments_finite=True,
            spin_polarized=False,
            ispin=1,
            magmom_declared=False,
            evidence_refs=("magnetism.state",),
        )
    )
    topology = evaluate_topology_gate(
        VaspTopologyGateInput(
            method_profile=PROFILE,
            coordination_deviations=0,
            bond_length_outliers=0,
            topology_review_required=False,
            evidence_refs=("topology.review",),
        )
    )
    static = evaluate_static_settings_gate(
        VaspStaticSettingsGateInput(
            method_profile=PROFILE,
            prec="Accurate",
            expected_prec="Accurate",
            ismear=0,
            expected_ismear=0,
            sigma=0.05,
            expected_sigma=0.05,
            lreal="False",
            expected_lreal="False",
            ldipol=True,
            expected_ldipol=True,
            evidence_refs=("incar.static",),
        )
    )
    with pytest.raises(ValueError, match="one method profile"):
        assemble_scientific_gate_bundle((magnetism, topology, path, static, mixed))

    with pytest.raises(ValueError, match="exactly one assessment"):
        VaspScientificGateBundle(
            assessments=(path,),
            overall_ceiling=VaspQualificationCeiling.INTERNAL_REVIEW,
            overall_claim_eligibility=ClaimEligibility.INTERNAL_REVIEW,
        )
