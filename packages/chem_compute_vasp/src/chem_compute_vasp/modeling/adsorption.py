from __future__ import annotations

from itertools import combinations, islice

from pydantic import BaseModel, ConfigDict, Field, field_validator

from chem_compute_vasp.modeling.adapters import (
    deduplicate_snapshots,
    snapshot_from_pymatgen,
    snapshot_to_pymatgen,
)
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import LocalStructureSnapshot


class AdsorbateModelingRequest(ModelingRequestBase):
    model_config = ConfigDict(frozen=True, extra="forbid")

    slab: LocalStructureSnapshot
    adsorbate: LocalStructureSnapshot
    distance_angstrom: float = Field(gt=0)
    symm_reduce: float = Field(default=0.01, ge=0)
    site_kinds: tuple[str, ...] = ("all",)
    surface_supercell: tuple[int, int, int] = (1, 1, 1)
    coverage_fractions: tuple[float, ...] = (1.0,)
    max_configurations: int = Field(default=128, ge=1, le=10000)

    @field_validator("coverage_fractions")
    @classmethod
    def validate_coverage(cls, value: tuple[float, ...]) -> tuple[float, ...]:
        if not value or any(item < 0 or item > 1 for item in value):
            raise ValueError("coverage_fractions must be between 0 and 1")
        return value

    @field_validator("surface_supercell")
    @classmethod
    def validate_surface_supercell(cls, value: tuple[int, int, int]) -> tuple[int, int, int]:
        if any(item < 1 for item in value):
            raise ValueError("surface_supercell entries must be positive")
        return value


class AdsorptionSite(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    site_id: str
    kind: str
    fractional_coordinates: tuple[float, float, float]


class AdsorptionEnumeration(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    sites: tuple[AdsorptionSite, ...]
    coverage_fraction: float = Field(ge=0, le=1)


def enumerate_adsorption_sites(request: AdsorbateModelingRequest) -> AdsorptionEnumeration:
    request.validate_decisions()
    from pymatgen.analysis.adsorption import AdsorbateSiteFinder

    finder = AdsorbateSiteFinder(snapshot_to_pymatgen(request.slab))
    raw = finder.find_adsorption_sites(
        distance=request.distance_angstrom,
        symm_reduce=request.symm_reduce,
    )
    sites = []
    kinds = ("all",) if "all" in request.site_kinds else request.site_kinds
    seen: set[tuple[str, tuple[float, float, float]]] = set()
    for kind in kinds:
        for index, coordinate in enumerate(raw.get(kind, [])):
            fractional = tuple(
                round(float(value), 8)
                for value in finder.slab.lattice.get_fractional_coords(coordinate)
            )
            key = (kind, fractional)
            if key in seen:
                continue
            seen.add(key)
            sites.append(
                AdsorptionSite(
                    site_id=f"{kind}-{index}",
                    kind=kind,
                    fractional_coordinates=fractional,
                )
            )
    return AdsorptionEnumeration(sites=tuple(sites), coverage_fraction=0.0)


def place_adsorbate_candidate(
    request: AdsorbateModelingRequest,
    site: AdsorptionSite,
    *,
    coverage_fraction: float = 1.0,
) -> LocalModelCandidate:
    request.validate_decisions()
    if not 0 <= coverage_fraction <= 1:
        raise ValueError("coverage_fraction must be between 0 and 1")
    from pymatgen.analysis.adsorption import AdsorbateSiteFinder

    slab = snapshot_to_pymatgen(request.slab)
    from pymatgen.core import Molecule

    adsorbate_structure = snapshot_to_pymatgen(request.adsorbate)
    adsorbate = Molecule(
        [str(site.specie) for site in adsorbate_structure.sites],
        adsorbate_structure.cart_coords,
    )
    finder = AdsorbateSiteFinder(slab)
    coordinate = slab.lattice.get_cartesian_coords(site.fractional_coordinates)
    placed = finder.add_adsorbate(adsorbate, coordinate)
    snapshot = snapshot_from_pymatgen(placed, structure_id=f"{request.request_id}.{site.site_id}")
    return LocalModelCandidate.issue(
        candidate_id=f"{request.request_id}.{site.site_id}.candidate",
        operation="adsorbate_placement",
        source_structure_ref=request.slab.structure_id,
        structure=snapshot,
        decision_context=request.decision_context,
        algorithm_id="pymatgen.AdsorbateSiteFinder.add_adsorbate",
        algorithm_version=dependency_version("pymatgen"),
        input_payload={
            **request.model_dump(mode="json", exclude={"decision_context"}),
            "site": site.model_dump(mode="json"),
            "coverage_fraction": coverage_fraction,
        },
        warnings=("coverage_is_an_enumeration_label_and_requires_supercell_normalization",),
    )


def enumerate_adsorbate_candidates(
    request: AdsorbateModelingRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Enumerate bounded site combinations after applying a surface supercell."""
    request.validate_decisions()
    from pymatgen.analysis.adsorption import AdsorbateSiteFinder
    from pymatgen.core import Molecule

    slab = snapshot_to_pymatgen(request.slab)
    slab.make_supercell(list(request.surface_supercell))
    supercell_slab = snapshot_from_pymatgen(slab, structure_id=f"{request.request_id}.surface")
    expanded = request.model_copy(update={"slab": supercell_slab})
    sites = enumerate_adsorption_sites(expanded).sites
    adsorbate_structure = snapshot_to_pymatgen(request.adsorbate)
    adsorbate = Molecule(
        [str(site.specie) for site in adsorbate_structure.sites],
        adsorbate_structure.cart_coords,
    )
    candidates: list[LocalModelCandidate] = []
    for coverage_fraction in expanded.coverage_fractions:
        target = round(coverage_fraction * len(sites))
        configurations = (
            iter(((),))
            if target == 0
            else islice(combinations(range(len(sites)), target), expanded.max_configurations)
        )
        for configuration_index, selected_indices in enumerate(configurations):
            current = slab
            selected_sites = [sites[index] for index in selected_indices]
            for site in selected_sites:
                finder = AdsorbateSiteFinder(current)
                current = finder.add_adsorbate(
                    adsorbate,
                    current.lattice.get_cartesian_coords(site.fractional_coordinates),
                )
            snapshot = snapshot_from_pymatgen(
                current,
                structure_id=(
                    f"{request.request_id}.coverage-{coverage_fraction:.6f}.config-{configuration_index:04d}"
                ),
            )
            candidates.append(
                LocalModelCandidate.issue(
                    candidate_id=f"{snapshot.structure_id}.candidate",
                    operation="adsorbate_coverage_enumeration",
                    source_structure_ref=request.slab.structure_id,
                    structure=snapshot,
                    decision_context=request.decision_context,
                    algorithm_id="pymatgen.AdsorbateSiteFinder+StructureMatcher",
                    algorithm_version=dependency_version("pymatgen"),
                    input_payload={
                        **request.model_dump(mode="json", exclude={"decision_context"}),
                        "coverage_fraction": coverage_fraction,
                        "site_ids": [site.site_id for site in selected_sites],
                    },
                    warnings=(
                        "coverage_is_bounded_site_count_and_requires_surface_area_normalization",
                        "adsorbate_collision_and_orientation_review_required",
                    ),
                    metadata={
                        "coverage_fraction": coverage_fraction,
                        "site_ids": [site.site_id for site in selected_sites],
                        "surface_supercell": list(request.surface_supercell),
                    },
                )
            )
    unique_snapshots = deduplicate_snapshots([candidate.structure for candidate in candidates])
    unique_structure_ids = {snapshot.structure_id for snapshot in unique_snapshots}
    return tuple(
        candidate
        for candidate in candidates
        if candidate.structure.structure_id in unique_structure_ids
    )
