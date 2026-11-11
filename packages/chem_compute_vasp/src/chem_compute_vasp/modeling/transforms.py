from __future__ import annotations

from pydantic import Field

from chem_compute_vasp.modeling.adapters import (
    snapshot_from_pymatgen_supercell,
    snapshot_to_pymatgen,
)
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class SupercellModelingRequest(ModelingRequestBase):
    source_structure: LocalStructureSnapshot
    scaling_matrix: tuple[tuple[int, int, int], ...] = Field(min_length=3, max_length=3)


def build_supercell_candidate(request: SupercellModelingRequest) -> LocalModelCandidate:
    request.validate_decisions()
    structure = snapshot_to_pymatgen(request.source_structure)
    structure.make_supercell([list(row) for row in request.scaling_matrix])
    snapshot = snapshot_from_pymatgen_supercell(
        structure,
        source_snapshot=request.source_structure,
        scaling_matrix=request.scaling_matrix,
        structure_id=f"{request.request_id}.supercell",
    )
    return LocalModelCandidate.issue(
        candidate_id=f"{request.request_id}.candidate",
        operation="supercell_transform",
        source_structure_ref=request.source_structure.structure_id,
        structure=snapshot,
        decision_context=request.decision_context,
        algorithm_id="pymatgen.Structure.make_supercell",
        algorithm_version=dependency_version("pymatgen"),
        input_payload=request.model_dump(mode="json", exclude={"decision_context"}),
        warnings=("defect_and_substitution enumeration remains a separate scientific policy",),
    )
