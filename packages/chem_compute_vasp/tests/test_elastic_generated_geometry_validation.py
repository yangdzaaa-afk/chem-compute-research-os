"""Elastic generation checks prescribed affine results before issuing candidates."""

from copy import deepcopy
from unittest.mock import Mock

import numpy as np
import pytest
from chem_compute_vasp.modeling import elastic
from chem_compute_vasp.modeling.common import LocalModelCandidate
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot
from pydantic import BaseModel

CELL = ((4.0, 0.0, 0.0), (1.0, 5.0, 0.0), (0.5, 1.0, 6.0))
SHEAR = ((1.0, 0.2, 0.0), (0.0, 1.0, 0.1), (0.0, 0.0, 1.0))
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))


def _source(**updates):
    values = {
        "structure_id": "elastic-source",
        "species": ("Si", "Si", "Ge"),
        "lattice_angstrom": CELL,
        "fractional_coordinates": ((0, 0, 0), (0.25, 0.3, 0.4), (0.7, 0.2, 0.1)),
        "pbc": (True, False, True),
    }
    return LocalStructureSnapshot.from_payload(**(values | updates))


def _request(**updates):
    values = {
        "request_id": "elastic-checked",
        "source_structure": _source(),
        "strain_matrices": (SHEAR,),
    }
    return elastic.ElasticStrainRequest(**(values | updates))


def _issue_spy(monkeypatch):
    spy = Mock(wraps=LocalModelCandidate.issue)
    monkeypatch.setattr(LocalModelCandidate, "issue", spy)
    return spy


def _corrupt_snapshot(snapshot, **updates):
    # Intentionally bypass snapshot validation/hash rebuilding: a faulty
    # converter must return its malformed result to the generation boundary.
    # Calling the snapshot override would re-enter the patched from_payload.
    return BaseModel.model_copy(snapshot, update=updates)


@pytest.mark.parametrize(
    ("fault", "error"),
    [
        pytest.param("right-multiply", "cell changed", id="right-multiply"),
        pytest.param("transpose", "cell changed", id="transpose"),
        pytest.param("fractional-drift", "Cartesian displacement mismatch", id="fractional-drift"),
        pytest.param("stationary-atom", "stationary atom moved", id="stationary-atom"),
        pytest.param("whole-cell", "Cartesian displacement mismatch", id="whole-cell"),
        pytest.param("same-species-swap", "Cartesian displacement mismatch", id="same-species-swap"),
        pytest.param("pbc", "periodic-boundary flags changed", id="pbc"),
        pytest.param("order", "atom count or species ordering changed", id="order"),
        pytest.param("count", "atom count or species ordering changed", id="count"),
        pytest.param("nan-cell", "non-finite cell or atom coordinates", id="nan-cell"),
        pytest.param("nan-coordinates", "non-finite cell or atom coordinates", id="nan-coordinates"),
        pytest.param("constraints", "unexpected constraints", id="constraints"),
    ],
)
def test_bad_elastic_snapshot_is_rejected_before_issuance(monkeypatch, fault, error):
    request = _request()
    convert = Mock(wraps=LocalStructureSnapshot.from_payload)
    boundary = Mock(wraps=elastic._validate_generated_geometry)
    monkeypatch.setattr(elastic, "_validate_generated_geometry", boundary)

    def faulty_convert(cls, **kwargs):
        snapshot = convert(**kwargs)
        if fault in {"right-multiply", "transpose"}:
            base = np.asarray(CELL)
            deformation = np.asarray(SHEAR)
            cell = base @ deformation if fault == "right-multiply" else deformation.T @ base
            return _corrupt_snapshot(snapshot, lattice_angstrom=tuple(map(tuple, cell)))
        if fault == "pbc":
            return _corrupt_snapshot(snapshot, pbc=(False, False, False))
        if fault == "order":
            return _corrupt_snapshot(snapshot, species=("Ge", "Si", "Si"))
        if fault == "count":
            return _corrupt_snapshot(
                snapshot,
                species=snapshot.species[:-1],
                fractional_coordinates=snapshot.fractional_coordinates[:-1],
            )
        if fault == "constraints":
            return _corrupt_snapshot(snapshot, constraints=((0,),))
        if fault == "nan-cell":
            cell = np.array(snapshot.lattice_angstrom, copy=True)
            cell[0, 0] = np.nan
            return _corrupt_snapshot(snapshot, lattice_angstrom=tuple(map(tuple, cell)))
        coordinates = np.array(snapshot.fractional_coordinates, copy=True)
        if fault == "same-species-swap":
            coordinates[[0, 1]] = coordinates[[1, 0]]
        elif fault == "nan-coordinates":
            coordinates[1, 0] = np.nan
        else:
            index = 0 if fault == "stationary-atom" else 1
            coordinates[index, 0] += 1 if fault == "whole-cell" else 0.03
        return _corrupt_snapshot(
            snapshot, fractional_coordinates=tuple(map(tuple, coordinates))
        )

    monkeypatch.setattr(LocalStructureSnapshot, "from_payload", classmethod(faulty_convert))
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError, match=f"elastic strain image 0: .*{error}"):
        elastic.build_elastic_strain_candidates(request)
    convert.assert_called_once()
    boundary.assert_called_once()
    spy.assert_not_called()


def test_bad_last_elastic_snapshot_prevents_issuance_of_the_whole_batch(monkeypatch):
    request = _request(strain_matrices=(IDENTITY, SHEAR))
    convert = LocalStructureSnapshot.from_payload
    conversions = []
    boundary = Mock(wraps=elastic._validate_generated_geometry)
    monkeypatch.setattr(elastic, "_validate_generated_geometry", boundary)

    def faulty_convert(cls, **kwargs):
        snapshot = convert(**kwargs)
        conversions.append(snapshot)
        if len(conversions) == 2:
            coordinates = list(snapshot.fractional_coordinates)
            coordinates[0] = (0.02, 0, 0)
            return _corrupt_snapshot(snapshot, fractional_coordinates=tuple(coordinates))
        return snapshot

    monkeypatch.setattr(LocalStructureSnapshot, "from_payload", classmethod(faulty_convert))
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError, match=r"elastic strain image 1: .*displacement mismatch"):
        elastic.build_elastic_strain_candidates(request)
    assert len(conversions) == 2
    assert boundary.call_count == 2
    assert boundary.call_args.args[0].fractional_coordinates[0] == (0.02, 0, 0)
    spy.assert_not_called()


@pytest.mark.parametrize("value", [float("nan"), float("inf"), -float("inf")])
@pytest.mark.parametrize("copied", [False, True], ids=["constructor", "model-copy"])
def test_nonfinite_strain_matrix_is_rejected_before_issuance(monkeypatch, value, copied):
    request = _request()
    matrix = [list(row) for row in SHEAR]
    matrix[0][0] = value
    matrices = (tuple(map(tuple, matrix)),)
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError):
        if copied:
            request = request.model_copy(update={"strain_matrices": matrices})
        else:
            request = _request(strain_matrices=matrices)
        elastic.build_elastic_strain_candidates(request)
    spy.assert_not_called()


@pytest.mark.parametrize("field", ["lattice_angstrom", "fractional_coordinates"])
def test_nonfinite_source_geometry_is_rejected_before_issuance(monkeypatch, field):
    request = _request()
    source = request.source_structure
    values = [list(row) for row in getattr(source, field)]
    values[0][0] = float("nan")
    source = _corrupt_snapshot(source, **{field: tuple(map(tuple, values))})
    request = request.model_copy(update={"source_structure": source})
    boundary = Mock(wraps=elastic._validate_generation_source)
    monkeypatch.setattr(elastic, "_validate_generation_source", boundary)
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError, match="elastic strain source: non-finite cell or atom coordinates"):
        elastic.build_elastic_strain_candidates(request)
    boundary.assert_called_once_with(source, label="elastic strain source")
    spy.assert_not_called()


def test_unmapped_source_constraints_are_rejected_before_issuance(monkeypatch):
    request = _request(source_structure=_source(constraints=((0,),)))
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError):
        elastic.build_elastic_strain_candidates(request)
    spy.assert_not_called()


@pytest.mark.parametrize("fault", ["determinant-overflow", "empty-copy", "invalid-last-matrix"])
def test_invalid_matrix_batch_is_rejected_before_any_issuance(monkeypatch, fault):
    request = _request()
    if fault == "determinant-overflow":
        matrices = (((1e200, 0, 0), (0, 1e200, 0), (0, 0, 1e200)),)
    elif fault == "empty-copy":
        matrices = ()
    else:
        matrices = (SHEAR, ((-1.0, 0, 0), (0, 1.0, 0), (0, 0, 1.0)))
    request = request.model_copy(update={"strain_matrices": matrices})
    spy = _issue_spy(monkeypatch)

    with pytest.raises(ValueError):
        elastic.build_elastic_strain_candidates(request)
    spy.assert_not_called()


@pytest.mark.parametrize(
    ("matrix", "expected_cell"),
    [
        (IDENTITY, CELL),
        (SHEAR, ((4.2, 1.0, 0.0), (1.05, 5.1, 0.6), (0.5, 1.0, 6.0))),
    ],
    ids=["identity", "nonsymmetric-shear-skew-cell"],
)
def test_elastic_generation_preserves_left_multiplication_and_source_input(matrix, expected_cell):
    source = _source()
    request = _request(source_structure=source, strain_matrices=(matrix,))
    before = deepcopy(request.model_dump())

    candidates = elastic.build_elastic_strain_candidates(request)

    assert len(candidates) == 1
    snapshot = candidates[0].structure
    assert np.asarray(snapshot.lattice_angstrom) == pytest.approx(np.asarray(expected_cell))
    assert snapshot.fractional_coordinates == source.fractional_coordinates
    assert snapshot.species == source.species
    assert snapshot.pbc == source.pbc
    assert snapshot.constraints == ()
    assert request.model_dump() == before
    if matrix == SHEAR:
        # Scalar sums independently verify the allowed affine displacement.
        point = source.fractional_coordinates[1]
        delta = [
            sum(point[row] * (expected_cell[row][axis] - CELL[row][axis]) for row in range(3))
            for axis in range(3)
        ]
        assert sum(value * value for value in delta) ** 0.5 > 0.1
