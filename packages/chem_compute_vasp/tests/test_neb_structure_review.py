from __future__ import annotations

import importlib
import importlib.util

from chem_compute_core import (
    ArtifactDigestBinding,
    DomainRef,
    ResolvedStructureReviewImage,
    StructureSemantic,
    canonical_structure_semantic_sha256,
)


def _semantic(
    coordinates: tuple[tuple[float, float, float], ...],
    *,
    atom_order: tuple[str, ...] = ("H", "H"),
    lattice_a: float = 10.0,
    constraints: tuple[tuple[str, tuple[int, ...]], ...] = (),
) -> StructureSemantic:
    return StructureSemantic(
        periodic=True,
        pbc=(True, True, True),
        lattice=((lattice_a, 0.0, 0.0), (0.0, 10.0, 0.0), (0.0, 0.0, 10.0)),
        atom_order=atom_order,
        fractional_coordinates=coordinates,
        constraints=constraints,
    )


def _image(
    image_id: str,
    role: str,
    semantic: StructureSemantic,
) -> ResolvedStructureReviewImage:
    digest = (str(int(image_id) + 1) * 64)[:64]
    return ResolvedStructureReviewImage(
        image_id=image_id,
        role=role,
        source_ref=DomainRef(
            ref_id=f"structure-review-image.{image_id}",
            ref_type="structure_review_input",
        ),
        raw_source_binding=ArtifactDigestBinding(
            role=f"neb_image:{image_id}:{role}",
            logical_path=f"{image_id}/POSCAR",
            media_type="text/x-vasp-poscar",
            byte_size=128,
            sha256=digest,
        ),
        semantic=semantic,
        semantic_sha256=canonical_structure_semantic_sha256(semantic),
    )


def _module():
    module_name = "chem_compute_vasp.neb_structure_review"
    assert importlib.util.find_spec(module_name) is not None
    return importlib.import_module(module_name)


def test_neb_path_analysis_records_healthy_adjacent_and_distance_metrics() -> None:
    module = _module()
    images = (
        _image("00", "initial", _semantic(((0.10, 0.0, 0.0), (0.40, 0.0, 0.0)))),
        _image("01", "internal", _semantic(((0.12, 0.0, 0.0), (0.42, 0.0, 0.0)))),
        _image("02", "final", _semantic(((0.14, 0.0, 0.0), (0.44, 0.0, 0.0)))),
    )

    evidence, findings = module.analyze_vasp_neb_image_sequence(images)

    assert evidence.profile_ref.ref_id == "vasp.neb.structure-review.v1"
    assert evidence.image_ids == ("00", "01", "02")
    assert evidence.rule_flags == ()
    assert evidence.risk_image_ids == ()
    assert tuple(item.to_image_id for item in evidence.adjacent_steps) == ("01", "02")
    assert max(item.max_mic_displacement_angstrom for item in evidence.adjacent_steps) == 0.2
    assert min(item.minimum_distance_angstrom for item in evidence.image_metrics) == 3.0
    assert findings == ()


def test_neb_path_analysis_fails_closed_on_structure_identity_and_cell_drift() -> None:
    module = _module()
    images = (
        _image(
            "00",
            "initial",
            _semantic(
                ((0.10, 0.0, 0.0), (0.40, 0.0, 0.0)),
                constraints=(("fixed", (0,)),),
            ),
        ),
        _image(
            "01",
            "internal",
            _semantic(
                ((0.12, 0.0, 0.0), (0.42, 0.0, 0.0)),
                atom_order=("H", "He"),
                lattice_a=11.0,
            ),
        ),
        _image("02", "final", _semantic(((0.14, 0.0, 0.0), (0.44, 0.0, 0.0)))),
    )

    evidence, findings = module.analyze_vasp_neb_image_sequence(images)

    rule_ids = {finding.rule_id for finding in findings}
    assert {
        "vasp.neb.species_order_consistency",
        "vasp.neb.lattice_consistency",
        "vasp.neb.constraint_consistency",
    } <= rule_ids
    assert "01" in evidence.risk_image_ids
    assert all(finding.affected_image_ids for finding in findings)


def test_neb_path_analysis_detects_duplicate_jump_and_same_species_identity_exchange() -> None:
    module = _module()
    start = _semantic(((0.10, 0.0, 0.0), (0.40, 0.0, 0.0)))
    images = (
        _image("00", "initial", start),
        _image("01", "internal", start),
        _image("02", "final", _semantic(((0.40, 0.0, 0.0), (0.10, 0.0, 0.0)))),
    )

    evidence, findings = module.analyze_vasp_neb_image_sequence(images)

    rule_ids = {finding.rule_id for finding in findings}
    assert "vasp.neb.duplicate_image" in rule_ids
    assert "vasp.neb.adjacent_displacement" in rule_ids
    assert "vasp.neb.atom_identity_exchange" in rule_ids
    assert evidence.risk_image_ids == ("00", "01", "02")
