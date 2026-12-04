"""Hash-bound handoff from local NEB candidates to the existing NEB review."""

from __future__ import annotations

import hashlib
from io import StringIO
from typing import Any, Literal

from chem_compute_core.structure_review import StructureReviewImageRole
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from chem_compute_core import (
    ArtifactDigestBinding,
    DomainRef,
    ResolvedStructureReviewImage,
    StructureSemantic,
    canonical_structure_semantic_sha256,
)
from chem_compute_vasp.modeling.adapters import snapshot_to_ase
from chem_compute_vasp.modeling.common import LocalModelCandidate, _hash
from chem_compute_vasp.modeling.neb import NebInterpolationRequest, NebOptimizationRequest
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot
from chem_compute_vasp.neb_structure_review import analyze_vasp_neb_image_sequence


class NebCandidatePath(BaseModel):
    """Retain both original endpoints and the ordered intermediate candidates."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    contract_version: Literal["chem_compute_vasp.neb_candidate_path.v1"] = (
        "chem_compute_vasp.neb_candidate_path.v1"
    )
    request: NebOptimizationRequest | NebInterpolationRequest
    candidates: tuple[LocalModelCandidate, ...] = Field(min_length=1, max_length=99)
    operation: Literal["neb_initial_interpolation", "neb_local_optimization"]
    content_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")

    @property
    def initial_structure(self) -> LocalStructureSnapshot:
        return self.request.initial_structure

    @property
    def final_structure(self) -> LocalStructureSnapshot:
        return self.request.final_structure

    @property
    def intermediate_image_count(self) -> int:
        return self.request.intermediate_image_count

    @model_validator(mode="after")
    def validate_path(self) -> NebCandidatePath:
        request_type = (
            NebOptimizationRequest
            if self.operation == "neb_local_optimization"
            else NebInterpolationRequest
        )
        request = request_type.model_validate(self.request.model_dump(mode="json"))
        initial, final = request.initial_structure, request.final_structure
        if len(initial.species) != len(final.species):
            raise ValueError("neb_endpoint_atom_count_mismatch")
        if initial.species != final.species:
            raise ValueError("neb_endpoint_species_order_mismatch")
        if initial.lattice_angstrom != final.lattice_angstrom or initial.pbc != final.pbc:
            raise ValueError("neb_endpoint_geometry_context_mismatch")
        if initial.constraints != final.constraints or initial.atom_identity != final.atom_identity:
            raise ValueError("neb_endpoint_atom_identity_mismatch")
        if len(self.candidates) != request.intermediate_image_count:
            raise ValueError("neb_candidate_image_count_mismatch")
        request_sha256 = _hash(request.model_dump(mode="json", exclude={"decision_context"}))
        stem = "image" if self.operation == "neb_initial_interpolation" else "optimized"
        for index, raw_candidate in enumerate(self.candidates, start=1):
            candidate = LocalModelCandidate.model_validate(raw_candidate.model_dump(mode="json"))
            snapshot = candidate.structure
            if candidate.operation != self.operation:
                raise ValueError("neb_candidate_operation_mismatch")
            expected_algorithm = (
                "ase.mep.interpolate"
                if self.operation == "neb_initial_interpolation"
                else "ase.mep.NEB+ase.optimize.BFGS"
            )
            if candidate.algorithm_id != expected_algorithm:
                raise ValueError("neb_candidate_algorithm_mismatch")
            expected_structure_id = f"{request.request_id}.{stem}-{index:02d}"
            if (
                snapshot.structure_id != expected_structure_id
                or candidate.candidate_id != f"{expected_structure_id}.candidate"
                or candidate.source_structure_ref != initial.structure_id
            ):
                raise ValueError("neb_candidate_image_lineage_mismatch")
            if candidate.input_sha256 != request_sha256:
                raise ValueError("neb_candidate_input_hash_mismatch")
            if candidate.output_sha256 != _hash(snapshot.payload()):
                raise ValueError("neb_candidate_output_hash_mismatch")
            if snapshot.species != initial.species:
                raise ValueError("neb_image_species_order_mismatch")
            if snapshot.lattice_angstrom != initial.lattice_angstrom or snapshot.pbc != initial.pbc:
                raise ValueError("neb_image_geometry_context_mismatch")
            if (
                snapshot.constraints != initial.constraints
                or snapshot.atom_identity != initial.atom_identity
            ):
                raise ValueError("neb_image_atom_identity_mismatch")
            if candidate.decision_context != request.decision_context:
                raise ValueError("neb_candidate_decision_context_mismatch")
        if self.content_sha256 != _hash(self.model_dump(mode="json", exclude={"content_sha256"})):
            raise ValueError("neb_candidate_path_hash_mismatch")
        return self


def build_neb_candidate_path(
    request: NebInterpolationRequest,
    candidates: tuple[LocalModelCandidate, ...],
) -> NebCandidatePath:
    operation = (
        "neb_local_optimization"
        if isinstance(request, NebOptimizationRequest)
        else "neb_initial_interpolation"
    )
    payload = {
        "contract_version": "chem_compute_vasp.neb_candidate_path.v1",
        "request": request.model_dump(mode="json"),
        "candidates": [candidate.model_dump(mode="json") for candidate in candidates],
        "operation": operation,
    }
    return NebCandidatePath.model_validate({**payload, "content_sha256": _hash(payload)})


def review_neb_candidate_path(path: NebCandidatePath | dict[str, Any]) -> dict[str, Any]:
    """Review exact image order and geometry without writing inputs or issuing authority."""

    try:
        checked = NebCandidatePath.model_validate(
            path.model_dump(mode="json") if isinstance(path, NebCandidatePath) else path
        )
    except (TypeError, ValueError, ValidationError) as exc:
        return {
            "status": "blocked",
            "blockers": ["neb_candidate_path_invalid"],
            "validation_error": str(exc),
            "warnings": [],
            "evidence": None,
            "images": [],
            "path_sha256": None,
            "scientific_success": False,
            "publication_ready": False,
        }
    try:
        return _review_validated_path(checked)
    except (OSError, ValueError) as exc:
        return {
            "status": "blocked",
            "blockers": ["neb_candidate_geometry_review_failed"],
            "validation_error": str(exc),
            "warnings": [],
            "evidence": None,
            "images": [],
            "path_sha256": checked.content_sha256,
            "scientific_success": False,
            "publication_ready": False,
        }


def _review_validated_path(checked: NebCandidatePath) -> dict[str, Any]:
    snapshots = (
        checked.initial_structure,
        *(candidate.structure for candidate in checked.candidates),
        checked.final_structure,
    )
    if checked.initial_structure.pbc != (True, True, True):
        return {
            "status": "blocked",
            "blockers": ["neb_vasp_images_require_fully_periodic_structure"],
            "warnings": [],
            "evidence": None,
            "images": [],
            "path_sha256": checked.content_sha256,
            "scientific_success": False,
            "publication_ready": False,
        }
    images: list[dict[str, Any]] = []
    resolved_images = []
    for index, snapshot in enumerate(snapshots):
        image_id = f"{index:02d}"
        role: Literal["initial", "final", "internal"] = (
            "initial" if index == 0 else "final" if index == len(snapshots) - 1 else "internal"
        )
        poscar = _render_poscar(snapshot)
        digest = hashlib.sha256(poscar.encode("utf-8")).hexdigest()
        semantic = StructureSemantic(
            periodic=any(snapshot.pbc),
            pbc=snapshot.pbc,
            lattice=snapshot.lattice_angstrom,
            atom_order=snapshot.species,
            fractional_coordinates=snapshot.fractional_coordinates,
            constraints=tuple(
                (f"fixed-{number}", group) for number, group in enumerate(snapshot.constraints)
            ),
        )
        resolved_images.append(
            ResolvedStructureReviewImage(
                image_id=image_id,
                role=StructureReviewImageRole(role),
                source_ref=DomainRef(
                    ref_id=snapshot.structure_id,
                    ref_type="structure_review_input",
                ),
                raw_source_binding=ArtifactDigestBinding(
                    role=f"neb_image:{image_id}:{role}",
                    logical_path=f"{image_id}/POSCAR",
                    media_type="text/x-vasp-poscar",
                    byte_size=len(poscar.encode("utf-8")),
                    sha256=digest,
                ),
                semantic=semantic,
                semantic_sha256=canonical_structure_semantic_sha256(semantic),
            )
        )
        images.append(
            {
                "image_id": image_id,
                "role": role,
                "poscar_content": poscar,
                "sha256": digest,
                "structure_sha256": snapshot.content_sha256,
                "candidate_id": checked.candidates[index - 1].candidate_id
                if role == "internal"
                else None,
            }
        )
    evidence, findings = analyze_vasp_neb_image_sequence(tuple(resolved_images))
    return {
        "status": "blocked" if findings else "ok",
        "blockers": sorted({finding.rule_id for finding in findings}),
        "warnings": sorted(
            {warning for candidate in checked.candidates for warning in candidate.warnings}
        ),
        "evidence": evidence.model_dump(mode="json"),
        "findings": [finding.model_dump(mode="json") for finding in findings],
        "images": images,
        "path_sha256": checked.content_sha256,
        "scientific_success": False,
        "publication_ready": False,
    }


def _render_poscar(snapshot: LocalStructureSnapshot) -> str:
    from ase.io.vasp import write_vasp

    if snapshot.pbc != (True, True, True):
        raise ValueError("neb_vasp_images_require_fully_periodic_structure")
    output = StringIO()
    write_vasp(output, snapshot_to_ase(snapshot), direct=True, sort=False)
    return output.getvalue()
