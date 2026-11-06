from __future__ import annotations

import hashlib
import json
from typing import Any, Literal

import numpy as np
from pydantic import Field, model_validator

from chem_compute_vasp.modeling._generated_geometry import (
    _validate_generated_geometry,
    _validate_generation_source,
)
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
    require_dependency,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class ElasticStrainRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    strain_matrices: tuple[tuple[tuple[float, float, float], ...], ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_strains(self) -> ElasticStrainRequest:
        for matrix in self.strain_matrices:
            _validate_deformation(matrix)
        return self


class ElasticAnalysisRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    strain_matrices: tuple[tuple[tuple[float, float, float], ...], ...] = Field(min_length=6)
    stress_tensors: tuple[tuple[tuple[float, float, float], ...], ...] = Field(min_length=6)
    stress_unit: Literal["GPa"] = "GPa"
    symmetry_tolerance: float = Field(default=1e-6, gt=0)

    @model_validator(mode="after")
    def validate_strain_stress(self) -> ElasticAnalysisRequest:
        if len(self.strain_matrices) != len(self.stress_tensors):
            raise ValueError("strain_matrices and stress_tensors must have matching lengths")
        strain_voigt: list[tuple[float, ...]] = []
        for strain, stress in zip(self.strain_matrices, self.stress_tensors, strict=True):
            strain_array = _validate_tensor(strain, "strain")
            stress_array = _validate_tensor(stress, "stress")
            if not np.allclose(stress_array, stress_array.T, atol=self.symmetry_tolerance):
                raise ValueError("stress tensors must be symmetric within symmetry_tolerance")
            strain_voigt.append(_voigt_strain(strain_array))
        if np.linalg.matrix_rank(np.asarray(strain_voigt, dtype=float)) < 6:
            raise ValueError("strain_matrices must span six independent strain directions")
        return self


class ElasticAnalysisResult(ModelingRequestBase):
    source_structure_ref: str = Field(min_length=1)
    strain_count: int = Field(ge=6)
    stress_unit: Literal["GPa"]
    voigt_stiffness_gpa: tuple[tuple[float, ...], ...]
    bulk_modulus_gpa: float
    shear_modulus_gpa: float
    young_modulus_gpa: float
    fit_rmse_gpa: float = Field(ge=0)
    input_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    algorithm_id: str = "pymatgen.ElasticTensor.from_pseudoinverse"
    algorithm_version: str = Field(min_length=1)
    warnings: tuple[str, ...] = (
        "elastic_result_requires_strain_volume_convergence_and_independent_review",
        "elastic_moduli_are_not_a_born_stability_or_claim_release_decision",
    )
    qualification_ceiling: str = "engineering_validation"


def analyze_elastic_stress_strain(
    request: ElasticAnalysisRequest,
) -> ElasticAnalysisResult:
    """Fit an elastic tensor from supplied stress data without executing VASP."""
    request.validate_decisions()
    require_dependency("pymatgen")
    from pymatgen.core.elasticity.elastic import ElasticTensor

    strains = np.asarray(request.strain_matrices, dtype=float)
    stresses = np.asarray(request.stress_tensors, dtype=float)
    try:
        tensor: Any = ElasticTensor.from_pseudoinverse(strains, stresses)
        predicted = np.asarray([tensor.calculate_stress(strain) for strain in strains])
        fit_rmse = float(np.sqrt(np.mean(np.square(predicted - stresses))))
        voigt = np.asarray(tensor.voigt, dtype=float)
        bulk = float(tensor.k_voigt)
        shear = float(tensor.g_voigt)
        young = float(tensor.y_mod) / 1_000_000_000.0
    except (ValueError, TypeError, np.linalg.LinAlgError) as exc:
        raise ValueError(
            "pymatgen elastic tensor fitting failed for the supplied stress set"
        ) from exc
    payload = request.model_dump(mode="json", exclude={"decision_context"})
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return ElasticAnalysisResult(
        request_id=request.request_id,
        decision_context=request.decision_context,
        source_structure_ref=request.source_structure.structure_id,
        strain_count=len(strains),
        stress_unit=request.stress_unit,
        voigt_stiffness_gpa=tuple(tuple(float(value) for value in row) for row in voigt),
        bulk_modulus_gpa=bulk,
        shear_modulus_gpa=shear,
        young_modulus_gpa=young,
        fit_rmse_gpa=fit_rmse,
        input_sha256=hashlib.sha256(encoded).hexdigest(),
        algorithm_version=dependency_version("pymatgen"),
    )


def build_elastic_strain_candidates(
    request: ElasticStrainRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Generate and check structures using the existing left-multiplied cell basis.

    Each matrix multiplies the row-vector source lattice from the left; source
    fractional coordinates stay unchanged. This is generation only, not a
    constraint on subsequent ionic relaxation or an elastic-tensor analysis.
    """
    request.validate_decisions()
    source = request.source_structure
    _validate_generation_source(source, label="elastic strain source")
    if not request.strain_matrices:
        raise ValueError("elastic strain generation requires at least one deformation")
    # Check again at the operation boundary: model_copy/model_construct can
    # otherwise carry a matrix that bypassed the request's model validator.
    deformations = tuple(_validate_deformation(matrix) for matrix in request.strain_matrices)
    base = np.asarray(source.lattice_angstrom, dtype=float)
    snapshots: list[LocalStructureSnapshot] = []
    for index, deformation in enumerate(deformations):
        # Derive the prescribed cell independently of the vectorized generator,
        # so a transpose or multiplication-order mistake cannot validate itself.
        prescribed_cell = [
            [
                sum(float(deformation[row, k]) * float(base[k, axis]) for k in range(3))
                for axis in range(3)
            ]
            for row in range(3)
        ]
        with np.errstate(over="ignore", invalid="ignore"):
            lattice = (deformation @ base).tolist()
        snapshot = LocalStructureSnapshot.from_payload(
            structure_id=f"{request.request_id}.strain-{index:04d}",
            species=source.species,
            lattice_angstrom=lattice,
            fractional_coordinates=source.fractional_coordinates,
            pbc=source.pbc,
        )
        _validate_generated_geometry(
            snapshot,
            reference_species=source.species,
            reference_cell=prescribed_cell,
            reference_fractional=source.fractional_coordinates,
            expected_displacements_angstrom=np.zeros((len(source.species), 3)),
            expected_pbc=source.pbc,
            label=f"elastic strain image {index}",
        )
        snapshots.append(snapshot)
    candidates: list[LocalModelCandidate] = []
    for index, snapshot in enumerate(snapshots):
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{snapshot.structure_id}.candidate",
                operation="elastic_strain_generation",
                source_structure_ref=request.source_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="numpy.linalg.elastic_deformation",
                algorithm_version=dependency_version("numpy"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=("elastic_tensor_requires_authorized_stress_calculations_and_strain_fit",),
                metadata={"strain_index": index, "strain_matrix": deformations[index].tolist()},
            )
        )
    return tuple(candidates)


def _validate_deformation(matrix: tuple[tuple[float, float, float], ...]) -> np.ndarray:
    deformation = _validate_tensor(matrix, "strain_matrices")
    with np.errstate(over="ignore", invalid="ignore"):
        determinant = np.linalg.det(deformation)
    if not np.isfinite(determinant) or determinant <= 0:
        raise ValueError("deformation matrix must have a finite positive determinant")
    return deformation


def _validate_tensor(
    tensor: tuple[tuple[float, float, float], ...],
    label: str,
) -> np.ndarray:
    if len(tensor) != 3 or any(len(row) != 3 for row in tensor):
        raise ValueError(f"{label} tensors must be 3x3")
    array = np.asarray(tensor, dtype=float)
    if not np.isfinite(array).all():
        raise ValueError(f"{label} tensors must contain finite values")
    return array


def _voigt_strain(tensor: np.ndarray) -> tuple[float, ...]:
    return (
        float(tensor[0, 0]),
        float(tensor[1, 1]),
        float(tensor[2, 2]),
        float(tensor[1, 2]),
        float(tensor[0, 2]),
        float(tensor[0, 1]),
    )
