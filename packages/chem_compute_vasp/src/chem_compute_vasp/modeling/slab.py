from __future__ import annotations

from typing import Any

from pydantic import Field

from chem_compute_vasp.modeling.adapters import snapshot_from_pymatgen, snapshot_to_pymatgen
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class SlabModelingRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    miller_index: tuple[int, int, int]
    min_slab_size_angstrom: float = Field(gt=0)
    min_vacuum_size_angstrom: float = Field(gt=0)
    center_slab: bool = True
    primitive: bool = True


def enumerate_slab_candidates(request: SlabModelingRequest) -> tuple[LocalModelCandidate, ...]:
    request.validate_decisions()
    from pymatgen.core.surface import SlabGenerator

    slabs = SlabGenerator(
        snapshot_to_pymatgen(request.source_structure),
        request.miller_index,
        min_slab_size=request.min_slab_size_angstrom,
        min_vacuum_size=request.min_vacuum_size_angstrom,
        center_slab=request.center_slab,
        primitive=request.primitive,
    ).get_slabs(filter_out_sym_slabs=False)
    return tuple(_slab_candidate(request, slab, index) for index, slab in enumerate(slabs))


def build_slab_candidate(request: SlabModelingRequest) -> LocalModelCandidate:
    return enumerate_slab_candidates(request)[0]


def _slab_candidate(request: SlabModelingRequest, slab: Any, index: int) -> LocalModelCandidate:
    snapshot = snapshot_from_pymatgen(
        slab, structure_id=f"{request.request_id}.termination-{index}"
    )
    return LocalModelCandidate.issue(
        candidate_id=f"{request.request_id}.termination-{index}.candidate",
        operation="slab_generation",
        source_structure_ref=request.source_structure.structure_id,
        structure=snapshot,
        decision_context=request.decision_context,
        algorithm_id="pymatgen.SlabGenerator",
        algorithm_version=dependency_version("pymatgen"),
        input_payload={
            **request.model_dump(mode="json", exclude={"decision_context"}),
            "termination_index": index,
        },
        metadata={
            "termination_index": index,
            "miller_index": list(request.miller_index),
            "termination_shift": getattr(slab, "shift", None),
            "is_symmetric": bool(slab.is_symmetric()),
            "broken_bonds_metric": getattr(slab, "energy", None),
        },
        warnings=("surface_termination_is_a_candidate_and_requires_scientific_review",),
    )
