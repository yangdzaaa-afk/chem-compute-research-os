"""Generated displacements are checked independently before candidate issuance."""

from unittest.mock import Mock

import numpy as np
import pytest
from ase.calculators.emt import EMT
from chem_compute_vasp.modeling import neb, phonon
from chem_compute_vasp.modeling.common import LocalModelCandidate, dependency_version
from chem_compute_vasp.modeling.optimization import (
    CalculatorSpec,
    GeometryOptimizationRequest,
    optimize_geometry_candidate,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot

CELL = ((4.0, 0.0, 0.0), (1.1, 4.5, 0.0), (0.4, 0.6, 5.0))
IDENTITY = ((1, 0, 0), (0, 1, 0), (0, 0, 1))
NONDIAGONAL = ((2, 1, 0), (0, 1, 0), (0, 0, 1))


def _source(**updates):
    values = {
        "structure_id": "geometry-source",
        "species": ("Si", "Ge"),
        "lattice_angstrom": CELL,
        "fractional_coordinates": ((0.1, 0.15, 0.2), (0.45, 0.5, 0.65)),
    }
    return LocalStructureSnapshot.from_payload(**(values | updates))


def _phonon_request(**updates):
    values = {
        "request_id": "checked-phonon",
        "source_structure": _source(),
        "supercell_matrix": NONDIAGONAL,
        "displacement_distance_angstrom": 0.02,
    }
    return phonon.PhononDisplacementRequest(**(values | updates))


def _neb_request(**updates):
    initial = _source(pbc=(True, False, True))
    final = _source(
        structure_id="geometry-final",
        fractional_coordinates=((0.8, 0.35, 0.3), (0.45, 0.5, 0.65)),
        pbc=initial.pbc,
    )
    values = {
        "request_id": "checked-neb",
        "initial_structure": initial,
        "final_structure": final,
        "intermediate_image_count": 3,
    }
    return neb.NebInterpolationRequest(**(values | updates))


def _issue_spy(monkeypatch):
    spy = Mock(wraps=LocalModelCandidate.issue)
    monkeypatch.setattr(LocalModelCandidate, "issue", spy)
    return spy


@pytest.mark.parametrize(
    "fault",
    [
        "direction",
        "distance",
        "huge-distance",
        "wrong-atom",
        "extra-atom",
        "whole-cell",
        "cell",
        "order",
        "nan",
    ],
)
def test_phonon_generator_errors_are_rejected_before_issuance(monkeypatch, fault):
    request = _phonon_request()
    prepare = phonon._prepare_phonopy

    def faulty_prepare(value):
        original, count, atom_count = prepare(value)
        images = list(original.supercells_with_displacements)
        image = images[0].copy()
        record = original.dataset["first_atoms"][0]
        atom = int(record["number"])
        other = (atom + 1) % len(image)
        displacement = np.asarray(record["displacement"], dtype=float)
        positions = np.array(image.positions, copy=True)
        if fault in {"direction", "distance", "huge-distance", "wrong-atom"}:
            positions = np.array(original.supercell.positions, copy=True)
            if fault == "direction":
                positions[atom] -= displacement
            elif fault == "distance":
                positions[atom] += 2 * displacement
            elif fault == "huge-distance":
                positions[atom] += 15.0 * displacement / np.linalg.norm(displacement)
            else:
                positions[other] += displacement
        elif fault == "extra-atom":
            positions[other, 0] += 0.03
        elif fault == "whole-cell":
            positions[atom] += np.asarray(image.cell)[0]
        elif fault == "cell":
            cell = np.array(image.cell, copy=True)
            cell[0, 0] += 0.2
            image.cell = cell
        elif fault == "order":
            from phonopy.structure.atoms import PhonopyAtoms

            symbols = list(image.symbols)
            first = next(i for i, symbol in enumerate(symbols) if symbol != symbols[0])
            symbols[0], symbols[first] = symbols[first], symbols[0]
            image = PhonopyAtoms(symbols=symbols, cell=image.cell, positions=positions)
        else:
            positions[atom, 0] = np.nan
        image.positions = positions
        images[0] = image

        class FaultyPhonopy:
            supercells_with_displacements = images

            def __getattr__(self, name):
                return getattr(original, name)

        return FaultyPhonopy(), count, atom_count

    monkeypatch.setattr(phonon, "_prepare_phonopy", faulty_prepare)
    spy = _issue_spy(monkeypatch)

    with pytest.raises((ValueError, RuntimeError)) as error:
        phonon.build_phonon_displacements(request)
    spy.assert_not_called()
    if fault == "huge-distance":
        assert all(word in str(error.value).lower() for word in ("atom", "expected", "actual"))


@pytest.mark.parametrize(
    "fault", ["common-translation", "duplicate-source-site", "duplicate-replica"]
)
def test_phonon_reference_and_images_cannot_share_a_source_mapping_error(monkeypatch, fault):
    from phonopy.structure.atoms import PhonopyAtoms

    request = _phonon_request(source_structure=_source(species=("Si", "Si")))
    prepare = phonon._prepare_phonopy

    def faulty_prepare(value):
        original, count, atom_count = prepare(value)
        reference = original.supercell
        positions = np.array(reference.positions, copy=True)
        source_positions = np.asarray(value.source_structure.fractional_coordinates)
        source_cell = np.asarray(value.source_structure.lattice_angstrom)
        fractional = positions @ np.linalg.inv(source_cell)
        folded = fractional % 1.0
        source_indices = [
            int(np.argmin(np.linalg.norm((folded_site - source_positions) @ source_cell, axis=1)))
            for folded_site in folded
        ]
        if fault == "common-translation":
            positions[:, 0] += 0.2
        elif fault == "duplicate-source-site":
            shift = (source_positions[0] - source_positions[1]) @ source_cell
            positions[np.asarray(source_indices) == 1] += shift
        else:
            matching = [i for i, site in enumerate(source_indices) if site == 0]
            assert len(matching) > 1
            positions[matching[1]] = positions[matching[0]]
        broken_reference = PhonopyAtoms(
            symbols=reference.symbols, cell=reference.cell, positions=positions
        )
        images = []
        for record in original.dataset["first_atoms"]:
            displaced = positions.copy()
            displaced[int(record["number"])] += np.asarray(record["displacement"])
            images.append(
                PhonopyAtoms(symbols=reference.symbols, cell=reference.cell, positions=displaced)
            )

        class FaultyPhonopy:
            supercell = broken_reference
            supercells_with_displacements = images

            def __getattr__(self, name):
                return getattr(original, name)

        return FaultyPhonopy(), count, atom_count

    monkeypatch.setattr(phonon, "_prepare_phonopy", faulty_prepare)
    spy = _issue_spy(monkeypatch)

    with pytest.raises((ValueError, RuntimeError)):
        phonon.build_phonon_displacements(request)
    spy.assert_not_called()


@pytest.mark.parametrize(
    "fault", ["direction", "distance", "static-atom", "whole-cell", "cell", "order", "pbc", "nan"]
)
def test_neb_interpolation_errors_are_rejected_before_issuance(monkeypatch, fault):
    import ase.mep

    request = _neb_request()
    interpolate = ase.mep.interpolate

    def faulty_interpolate(images, **kwargs):
        interpolate(images, **kwargs)
        image = images[1]
        if fault in {"direction", "distance"}:
            start = images[0].get_positions()
            delta = image.get_positions() - start
            image.set_positions(start + (-1 if fault == "direction" else 2) * delta)
        elif fault == "static-atom":
            image.positions[1, 0] += 0.03
        elif fault == "whole-cell":
            image.positions[0] += np.asarray(image.cell)[0]
        elif fault == "cell":
            image.cell[0, 0] += 0.2
        elif fault == "order":
            image.set_chemical_symbols(list(reversed(image.get_chemical_symbols())))
        elif fault == "pbc":
            image.pbc = (False, False, False)
        else:
            image.positions[0, 0] = np.nan

    monkeypatch.setattr(ase.mep, "interpolate", faulty_interpolate)
    spy = _issue_spy(monkeypatch)

    with pytest.raises((ValueError, RuntimeError)):
        neb.interpolate_neb_candidates(request)
    spy.assert_not_called()


def test_neb_same_species_position_swap_is_rejected_before_issuance(monkeypatch):
    import ase.mep

    initial = _source(species=("Si", "Si"))
    final = _source(
        species=initial.species,
        structure_id="same-species-final",
        fractional_coordinates=((0.8, 0.35, 0.3), (0.45, 0.5, 0.65)),
    )
    request = _neb_request(initial_structure=initial, final_structure=final)
    interpolate = ase.mep.interpolate

    def faulty_interpolate(images, **kwargs):
        interpolate(images, **kwargs)
        positions = images[1].positions.copy()
        positions[[0, 1]] = positions[[1, 0]]
        images[1].positions = positions

    monkeypatch.setattr(ase.mep, "interpolate", faulty_interpolate)
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError):
        neb.interpolate_neb_candidates(request)
    spy.assert_not_called()


@pytest.mark.parametrize("workflow", ["phonon", "neb"])
@pytest.mark.parametrize("fault", ["position", "pbc"])
def test_snapshot_conversion_errors_are_rejected_before_issuance(monkeypatch, workflow, fault):
    request = _phonon_request() if workflow == "phonon" else _neb_request()

    def corrupt(snapshot):
        if fault == "pbc":
            return snapshot.model_copy(update={"pbc": (False, False, False)})
        coordinates = np.array(snapshot.fractional_coordinates, copy=True)
        coordinates[0, 0] += 0.04
        return snapshot.model_copy(
            update={"fractional_coordinates": tuple(map(tuple, coordinates))}
        )

    if workflow == "phonon":
        convert = LocalStructureSnapshot.from_payload

        def faulty_convert(cls, **kwargs):
            return corrupt(convert(**kwargs))

        monkeypatch.setattr(LocalStructureSnapshot, "from_payload", classmethod(faulty_convert))
        operation = phonon.build_phonon_displacements
    else:
        convert = neb.snapshot_from_ase

        def faulty_convert(*args, **kwargs):
            return corrupt(convert(*args, **kwargs))

        monkeypatch.setattr(neb, "snapshot_from_ase", faulty_convert)
        operation = neb.interpolate_neb_candidates
    spy = _issue_spy(monkeypatch)

    with pytest.raises((ValueError, RuntimeError)):
        operation(request)
    spy.assert_not_called()


@pytest.mark.parametrize("workflow", ["phonon", "neb"])
def test_bad_final_image_blocks_the_whole_batch_before_any_issuance(monkeypatch, workflow):
    if workflow == "phonon":
        request = _phonon_request()
        prepare = phonon._prepare_phonopy

        def faulty_prepare(value):
            original, count, atom_count = prepare(value)
            images = list(original.supercells_with_displacements)
            assert len(images) > 1
            image = images[-1].copy()
            positions = np.array(image.positions, copy=True)
            positions[0, 0] += 0.1
            image.positions = positions
            images[-1] = image

            class FaultyPhonopy:
                supercells_with_displacements = images

                def __getattr__(self, name):
                    return getattr(original, name)

            return FaultyPhonopy(), count, atom_count

        monkeypatch.setattr(phonon, "_prepare_phonopy", faulty_prepare)
        operation = phonon.build_phonon_displacements
    else:
        import ase.mep

        request = _neb_request()
        interpolate = ase.mep.interpolate

        def faulty_interpolate(images, **kwargs):
            interpolate(images, **kwargs)
            images[-2].positions[0, 0] += 0.1

        monkeypatch.setattr(ase.mep, "interpolate", faulty_interpolate)
        operation = neb.interpolate_neb_candidates
    spy = _issue_spy(monkeypatch)

    with pytest.raises((ValueError, RuntimeError)):
        operation(request)
    spy.assert_not_called()


def _neb_optimization_request(monkeypatch):
    # Isolate geometry ordering; durable decision admission has its own tests.
    monkeypatch.setattr(neb.NebOptimizationRequest, "validate_decisions", lambda *a, **kw: None)
    return neb.NebOptimizationRequest(
        **_neb_request().model_dump(),
        calculator_spec=CalculatorSpec(
            calculator_ref="ase.EMT", distribution="ase", version=dependency_version("ase")
        ),
    )


def test_neb_optimization_checks_initial_images_before_calculators_or_optimizer(monkeypatch):
    import ase.mep
    import ase.optimize

    request = _neb_optimization_request(monkeypatch)
    interpolate = ase.mep.interpolate

    def faulty_interpolate(images, **kwargs):
        interpolate(images, **kwargs)
        images[-2].positions[1, 0] += 0.1

    monkeypatch.setattr(ase.mep, "interpolate", faulty_interpolate)
    factory = Mock(side_effect=AssertionError("calculator started before geometry validation"))
    optimizer = Mock(side_effect=AssertionError("optimizer started before geometry validation"))
    monkeypatch.setattr(ase.optimize, "BFGS", optimizer)
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError):
        neb.optimize_neb_path(request, calculator=EMT(), calculator_factory=factory)
    factory.assert_not_called()
    optimizer.assert_not_called()
    spy.assert_not_called()


def test_neb_optimization_updates_are_not_restricted_to_initial_interpolation(monkeypatch):
    import ase.optimize

    request = _neb_optimization_request(monkeypatch)

    class MovingOptimizer:
        nsteps = 1

        def __init__(self, band, **kwargs):
            self.band = band

        def run(self, **kwargs):
            for image in self.band.images[1:-1]:
                image.positions[0, 0] += 0.25
            return True

    monkeypatch.setattr(ase.optimize, "BFGS", MovingOptimizer)

    candidates = neb.optimize_neb_path(request, calculator=EMT())

    assert len(candidates) == 3
    expected_fractional = np.array(request.initial_structure.fractional_coordinates)
    expected_fractional += 0.25 * (
        np.array(request.final_structure.fractional_coordinates) - expected_fractional
    )
    actual = np.array(candidates[0].structure.fractional_coordinates) @ np.asarray(CELL)
    difference = actual - expected_fractional @ np.asarray(CELL)
    assert difference[0] == pytest.approx((0.25, 0, 0), abs=1e-8)
    assert candidates[0].metadata["converged"] is True


@pytest.mark.parametrize("matrix", [IDENTITY, NONDIAGONAL], ids=["identity", "nondiagonal"])
def test_phonon_matches_undisplaced_supercell_plus_cartesian_dataset(matrix):
    request = _phonon_request(supercell_matrix=matrix)
    reference, _, _ = phonon._prepare_phonopy(request)
    candidates = phonon.build_phonon_displacements(request)
    records = reference.dataset["first_atoms"]

    assert len(candidates) == len(records)
    for candidate, record in zip(candidates, records, strict=True):
        snapshot = candidate.structure
        cell = np.asarray(reference.supercell.cell)
        expected = np.array(reference.supercell.positions, copy=True)
        expected[int(record["number"])] += np.asarray(record["displacement"])
        actual = np.asarray(snapshot.fractional_coordinates) @ cell
        assert actual == pytest.approx(expected, abs=1e-8)
        assert np.asarray(snapshot.lattice_angstrom) == pytest.approx(cell)
        assert snapshot.species == tuple(reference.supercell.symbols)
        assert snapshot.pbc == request.source_structure.pbc


@pytest.mark.parametrize("mic", [False, True])
def test_neb_skew_cell_uses_fractional_endpoint_interpolation_and_axis_wrapping(mic):
    initial = _source(
        pbc=(True, False, True),
        fractional_coordinates=((1.2, -0.2, 0.1), (0.45, 0.5, 0.65)),
    )
    final = _source(
        structure_id="wrapped-final",
        pbc=initial.pbc,
        fractional_coordinates=((-0.2, 1.2, 1.3), (0.45, 0.5, 0.65)),
    )
    request = _neb_request(initial_structure=initial, final_structure=final, mic=mic)
    start, stop = (np.array(item.fractional_coordinates) for item in (initial, final))
    if mic:
        for axis, periodic in enumerate(initial.pbc):
            if periodic:
                start[:, axis] %= 1.0
                start[:, axis] %= 1.0
                stop[:, axis] %= 1.0
                stop[:, axis] %= 1.0
    candidates = neb.interpolate_neb_candidates(request)

    assert len(candidates) == 3
    for index, candidate in enumerate(candidates, start=1):
        snapshot = candidate.structure
        expected = start + index / 4 * (stop - start)
        actual = np.asarray(snapshot.fractional_coordinates)
        # Serialization preserves raw positions; whole-cell jumps must remain visible.
        assert actual @ np.asarray(CELL) == pytest.approx(expected @ np.asarray(CELL), abs=1e-8)
        assert snapshot.species == initial.species
        assert snapshot.pbc == initial.pbc
        assert np.asarray(snapshot.lattice_angstrom) == pytest.approx(np.asarray(CELL))


@pytest.mark.parametrize("workflow", ["phonon", "neb-initial", "neb-final"])
def test_unmapped_constraint_groups_are_rejected_before_issuance(monkeypatch, workflow):
    constrained = _source(constraints=((0,),))
    if workflow == "phonon":
        request = _phonon_request(source_structure=constrained)
        operation = phonon.build_phonon_displacements
    else:
        key = "initial_structure" if workflow == "neb-initial" else "final_structure"
        request = _neb_request(**{key: constrained})
        operation = neb.interpolate_neb_candidates
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError):
        operation(request)
    spy.assert_not_called()


def test_normal_emt_geometry_optimization_can_move_more_than_point_one_angstrom():
    source = _source(
        species=("Cu", "Cu"),
        lattice_angstrom=((12, 0, 0), (0, 12, 0), (0, 0, 12)),
        fractional_coordinates=((0.3, 0.4, 0.4), (0.55, 0.4, 0.4)),
        pbc=(False, False, False),
    )
    candidate = optimize_geometry_candidate(
        GeometryOptimizationRequest(
            request_id="ordinary-emt-optimization",
            source_structure=source,
            calculator_spec=CalculatorSpec(
                calculator_ref="ase.EMT", distribution="ase", version=dependency_version("ase")
            ),
            max_steps=100,
        ),
        calculator=EMT(),
    )
    displacement = (
        np.asarray(candidate.structure.fractional_coordinates)
        - np.asarray(source.fractional_coordinates)
    ) @ np.asarray(source.lattice_angstrom)

    assert candidate.metadata["converged"] is True
    assert np.max(np.linalg.norm(displacement, axis=1)) > 0.1
    assert candidate.structure.species == source.species
