from __future__ import annotations

from pydantic import Field

from chem_compute_vasp.modeling.adapters import snapshot_from_ase, snapshot_to_ase
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class NebInterpolationRequest(ModelingRequestBase):
    initial_structure: LocalStructureSnapshot
    final_structure: LocalStructureSnapshot
    intermediate_image_count: int = Field(ge=1, le=99)
    mic: bool = False


def interpolate_neb_candidates(request: NebInterpolationRequest) -> tuple[LocalModelCandidate, ...]:
    request.validate_decisions()
    if request.initial_structure.species != request.final_structure.species:
        raise ValueError("NEB endpoints must have identical species ordering")
    if request.initial_structure.lattice_angstrom != request.final_structure.lattice_angstrom:
        raise ValueError("NEB endpoints must have identical cells")
    from ase.mep import interpolate

    images = [snapshot_to_ase(request.initial_structure)]
    images.extend(
        snapshot_to_ase(request.initial_structure) for _ in range(request.intermediate_image_count)
    )
    images.append(snapshot_to_ase(request.final_structure))
    interpolate(images, mic=request.mic, use_scaled_coord=True)
    candidates: list[LocalModelCandidate] = []
    for index, image in enumerate(images[1:-1], start=1):
        snapshot = snapshot_from_ase(image, structure_id=f"{request.request_id}.image-{index:02d}")
        candidates.append(
            LocalModelCandidate.issue(
                candidate_id=f"{request.request_id}.image-{index:02d}.candidate",
                operation="neb_initial_interpolation",
                source_structure_ref=request.initial_structure.structure_id,
                structure=snapshot,
                decision_context=request.decision_context,
                algorithm_id="ase.mep.interpolate",
                algorithm_version=dependency_version("ase"),
                input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
                warnings=("interpolation_is_not_path_optimization_or_transition_state_evidence",),
            )
        )
    return tuple(candidates)
