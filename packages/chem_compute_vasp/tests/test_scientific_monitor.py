from __future__ import annotations

import pytest
from chem_compute_vasp.scientific_monitor import (
    IntactAdsorbateMonitorProfile,
    observe_intact_adsorbate,
)


def _poscar(*, oxygen=0.10, hydrogen=0.18) -> str:
    return f"""intact adsorbate fixture
1.0
10 0 0
0 10 0
0 0 10
C O H
1 1 1
Direct
0.98 0 0
{oxygen} 0 0
{hydrogen} 0 0
"""


def _profile(**overrides) -> IntactAdsorbateMonitorProfile:
    values = {
        "profile_id": "vasp.intact-adsorbate-identity",
        "profile_version": "1.0.0",
        "task_intent": "Free-energy node must retain the intact adsorbed molecule.",
        "workdir": "/home/user/project/adsorption/relax",
        "adsorbate_atoms": [
            {"index": 0, "element": "C"},
            {"index": 1, "element": "O"},
            {"index": 2, "element": "H"},
        ],
        "required_bonds": [
            {
                "atom_i": 0,
                "atom_j": 1,
                "max_distance_angstrom": 1.8,
                "evidence_ref": "target-geometry",
            },
            {
                "atom_i": 1,
                "atom_j": 2,
                "max_distance_angstrom": 1.2,
                "evidence_ref": "target-geometry",
            },
        ],
        "confirm_observations": 2,
        "evidence_refs": [
            {
                "evidence_id": "target-geometry",
                "evidence_kind": "user_intent",
                "citation": "Caller-declared target adsorbate identity and initial structure.",
                "scope": "This selected molecular free-energy node only.",
                "version_or_date": "2026-11-08",
            }
        ],
    }
    values.update(overrides)
    return IntactAdsorbateMonitorProfile.model_validate(values)


def test_intact_structure_uses_periodic_distances_and_retains_evidence():
    text = _poscar()
    result = observe_intact_adsorbate(
        poscar_text=text,
        contcar_text=text,
        profile=_profile(),
    )

    assert result["status"] == "intact_observed"
    assert [bond["current_distance_angstrom"] for bond in result["bonds"]] == [1.2, 0.8]
    assert result["evidence_refs"][0]["evidence_id"] == "target-geometry"
    assert result["can_promote_to_success"] is False


def test_adsorbate_graph_excludes_periodically_near_substrate_atoms():
    surface = """adsorbate above periodic substrate
1.0
10 0 0
0 10 0
0 0 10
Cu C O H
1 1 1 1
Direct
0.98 0 0
0.10 0 0
0.22 0 0
0.30 0 0
"""
    profile = _profile(
        adsorbate_atoms=[
            {"index": 1, "element": "C"},
            {"index": 2, "element": "O"},
            {"index": 3, "element": "H"},
        ],
        required_bonds=[
            {
                "atom_i": 1,
                "atom_j": 2,
                "max_distance_angstrom": 1.8,
                "evidence_ref": "target-geometry",
            },
            {
                "atom_i": 2,
                "atom_j": 3,
                "max_distance_angstrom": 1.2,
                "evidence_ref": "target-geometry",
            },
        ],
    )

    result = observe_intact_adsorbate(
        poscar_text=surface,
        contcar_text=surface,
        profile=profile,
    )

    graph = result["species_graph"]
    assert result["status"] == "intact_observed"
    assert graph["scope"] == "profile_declared_adsorbate_atom_indices_only"
    assert graph["substrate_atoms_included"] is False
    assert graph["excluded_atom_count"] == 1
    assert graph["periodic_minimum_image_used"] is True
    assert graph["initial_components"] == [[1, 2, 3]]
    assert [item["source_index"] for item in graph["source_atom_mapping"]] == [1, 2, 3]
    assert result["chemical_name"] == "not_assessed"
    assert result["charge"]["presence"] == "not_parsed_from_poscar"
    assert result["spin_multiplicity"]["presence"] == "not_parsed_from_poscar"
    assert result["human_review_required"] is True
    assert result["can_promote_to_success"] is False


def test_required_bond_violation_is_reported_as_criterion_only():
    result = observe_intact_adsorbate(
        poscar_text=_poscar(),
        contcar_text=_poscar(oxygen=0.20, hydrogen=0.28),
        profile=_profile(),
    )

    assert result["status"] == "criterion_violated"
    assert [(bond["atom_i"], bond["atom_j"]) for bond in result["violated_bonds"]] == [(0, 1)]
    assert "requires persistence" in result["confidence_note"]
    assert result["can_promote_to_success"] is False


@pytest.mark.parametrize(
    ("kwargs", "blocker"),
    [
        ({"contcar_text": None}, "science_current_contcar_missing"),
        ({"poscar_truncated": True}, "science_structure_snapshot_truncated"),
        ({"contcar_truncated": True}, "science_structure_snapshot_truncated"),
        ({"bound_poscar_sha256": "0" * 64}, "science_input_poscar_changed_during_monitoring"),
    ],
)
def test_missing_truncated_or_changed_input_fails_closed(kwargs, blocker):
    arguments = {
        "poscar_text": _poscar(),
        "contcar_text": _poscar(),
        "profile": _profile(),
    }
    arguments.update(kwargs)
    result = observe_intact_adsorbate(
        **arguments,
    )

    assert result["status"] == "unknown"
    assert result["blocker"] == blocker


def test_profile_rejects_disconnected_or_unmapped_bond_graph():
    profile = _profile().model_dump(mode="json")
    profile["required_bonds"] = profile["required_bonds"][:1]
    with pytest.raises(ValueError, match="bond_graph_must_cover_connected_adsorbate"):
        IntactAdsorbateMonitorProfile.model_validate(profile)

    profile = _profile().model_dump(mode="json")
    profile["required_bonds"][0]["evidence_ref"] = "unregistered"
    with pytest.raises(ValueError, match="bond_evidence_ref_unknown"):
        IntactAdsorbateMonitorProfile.model_validate(profile)
