from __future__ import annotations

from itertools import combinations, islice
from typing import Any

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, field_validator

from chem_compute_vasp.modeling.adapters import (
    deduplicate_snapshots,
    snapshot_from_pymatgen,
    snapshot_from_pymatgen_supercell,
    snapshot_to_pymatgen,
)
from chem_compute_vasp.modeling.common import (
    LocalModelCandidate,
    ModelingRequestBase,
    dependency_version,
)
from chem_compute_vasp.modeling.structures import AtomIdentity, LocalStructureSnapshot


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
    min_interatomic_distance_angstrom: float = Field(default=0.7, gt=0, le=3)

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

    finder: Any = AdsorbateSiteFinder(snapshot_to_pymatgen(request.slab))
    raw = finder.find_adsorption_sites(
        distance=request.distance_angstrom,
        symm_reduce=request.symm_reduce,
    )
    sites = []
    kinds = ("all",) if "all" in request.site_kinds else request.site_kinds
    seen: set[tuple[str, tuple[float, float, float]]] = set()
    for kind in kinds:
        for index, coordinate in enumerate(raw.get(kind, [])):
            coords = finder.slab.lattice.get_fractional_coords(coordinate)
            fractional = (
                round(float(coords[0]), 8),
                round(float(coords[1]), 8),
                round(float(coords[2]), 8),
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
    from pymatgen.core.structure import Molecule

    adsorbate_structure = snapshot_to_pymatgen(request.adsorbate)
    adsorbate = Molecule(
        [str(site.specie) for site in adsorbate_structure.sites],
        adsorbate_structure.cart_coords,
    )
    finder = AdsorbateSiteFinder(slab)
    coordinate = slab.lattice.get_cartesian_coords(site.fractional_coordinates)
    placed = finder.add_adsorbate(adsorbate, coordinate)
    _validate_adsorbate_collisions(
        placed,
        base_atom_count=len(slab),
        minimum_distance=request.min_interatomic_distance_angstrom,
    )
    snapshot = _snapshot_after_adsorbate_addition(
        placed,
        base_snapshot=request.slab,
        adsorbate_snapshot=request.adsorbate,
        structure_id=f"{request.request_id}.{site.site_id}",
    )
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
        warnings=("adsorbate_orientation_and_relaxation_review_required",),
        metadata={
            "coverage_fraction": coverage_fraction,
            "coverage_site_count": 1,
            "surface_area_angstrom2": _surface_area_angstrom2(slab),
            "adsorbates_per_nm2": 100.0 / _surface_area_angstrom2(slab),
            "minimum_interatomic_distance_angstrom": request.min_interatomic_distance_angstrom,
        },
    )


def enumerate_adsorbate_candidates(
    request: AdsorbateModelingRequest,
) -> tuple[LocalModelCandidate, ...]:
    """Enumerate bounded site combinations after applying a surface supercell."""
    request.validate_decisions()
    from pymatgen.analysis.adsorption import AdsorbateSiteFinder
    from pymatgen.core.structure import Molecule

    slab = snapshot_to_pymatgen(request.slab)
    slab.make_supercell(list(request.surface_supercell))
    supercell_slab = _as_substrate_snapshot(
        snapshot_from_pymatgen_supercell(
            slab,
            source_snapshot=request.slab,
            scaling_matrix=request.surface_supercell,
            structure_id=f"{request.request_id}.surface",
        )
    )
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
            current_snapshot = supercell_slab
            selected_sites = [sites[index] for index in selected_indices]
            for site in selected_sites:
                finder = AdsorbateSiteFinder(current)
                base_atom_count = len(current)
                current = finder.add_adsorbate(
                    adsorbate,
                    current.lattice.get_cartesian_coords(site.fractional_coordinates),
                )
                _validate_adsorbate_collisions(
                    current,
                    base_atom_count=base_atom_count,
                    minimum_distance=request.min_interatomic_distance_angstrom,
                )
                current_snapshot = _snapshot_after_adsorbate_addition(
                    current,
                    base_snapshot=current_snapshot,
                    adsorbate_snapshot=request.adsorbate,
                    structure_id=(
                        f"{request.request_id}.coverage-{coverage_fraction:.6f}.config-"
                        f"{configuration_index:04d}.site-{site.site_id}"
                    ),
                )
            snapshot = LocalStructureSnapshot.from_payload(
                structure_id=(
                    f"{request.request_id}.coverage-{coverage_fraction:.6f}.config-"
                    f"{configuration_index:04d}"
                ),
                species=current_snapshot.species,
                lattice_angstrom=current_snapshot.lattice_angstrom,
                fractional_coordinates=current_snapshot.fractional_coordinates,
                pbc=current_snapshot.pbc,
                constraints=current_snapshot.constraints,
                atom_identity=current_snapshot.atom_identity,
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
                        "adsorbate_orientation_and_relaxation_review_required",
                    ),
                    metadata={
                        "coverage_fraction": coverage_fraction,
                        "coverage_site_count": target,
                        "surface_area_angstrom2": _surface_area_angstrom2(slab),
                        "adsorbates_per_nm2": (target * 100.0 / _surface_area_angstrom2(slab)),
                        "site_ids": [site.site_id for site in selected_sites],
                        "surface_supercell": list(request.surface_supercell),
                        "minimum_interatomic_distance_angstrom": (
                            request.min_interatomic_distance_angstrom
                        ),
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


def _validate_adsorbate_collisions(
    placed: Any,
    *,
    base_atom_count: int,
    minimum_distance: float,
) -> None:
    distances = placed.distance_matrix[:base_atom_count, base_atom_count:]
    if distances.size and float(distances.min()) < minimum_distance:
        raise ValueError(
            "adsorbate placement violates the periodic minimum interatomic distance "
            f"({minimum_distance:.3f} angstrom)"
        )


def _surface_area_angstrom2(structure: Any) -> float:
    lattice = structure.lattice.matrix
    area = float(np.linalg.norm(np.cross(lattice[0], lattice[1])))
    if area <= 0:
        raise ValueError("surface lattice vectors must define a positive area")
    return area


def _as_substrate_snapshot(snapshot: LocalStructureSnapshot) -> LocalStructureSnapshot:
    identities = tuple(
        item.model_copy(update={"role": "substrate"})
        if item.role == "unspecified"
        else item
        for item in snapshot.atom_identity
    )
    return LocalStructureSnapshot.from_payload(
        structure_id=snapshot.structure_id,
        species=snapshot.species,
        lattice_angstrom=snapshot.lattice_angstrom,
        fractional_coordinates=snapshot.fractional_coordinates,
        pbc=snapshot.pbc,
        constraints=snapshot.constraints,
        atom_identity=identities,
    )


def _snapshot_after_adsorbate_addition(
    structure: Any,
    *,
    base_snapshot: LocalStructureSnapshot,
    adsorbate_snapshot: LocalStructureSnapshot,
    structure_id: str,
) -> LocalStructureSnapshot:
    converted = snapshot_from_pymatgen(structure, structure_id=structure_id)
    base_count = len(base_snapshot.species)
    adsorbate_count = len(adsorbate_snapshot.species)
    if converted.species[:base_count] != base_snapshot.species:
        raise ValueError("adsorbate placement changed substrate atom order")
    added_species = converted.species[base_count:]
    if len(added_species) % adsorbate_count:
        raise ValueError("adsorbate placement returned an incomplete adsorbate identity mapping")
    repeats = len(added_species) // adsorbate_count
    if added_species != adsorbate_snapshot.species * repeats:
        raise ValueError("adsorbate placement changed adsorbate atom order")
    identities = [
        item.model_copy(update={"role": "substrate"})
        if item.role == "unspecified"
        else item
        for item in base_snapshot.atom_identity
    ]
    next_source_index = max((item.source_index for item in identities), default=-1) + 1
    for _ in range(repeats):
        for item in adsorbate_snapshot.atom_identity:
            identities.append(
                AtomIdentity(
                    source_index=next_source_index,
                    parent_source_index=(
                        item.parent_source_index
                        if item.parent_source_index is not None
                        else item.source_index
                    ),
                    element=item.element,
                    role="adsorbate" if item.role == "unspecified" else item.role,
                    constraint_identity="free",
                )
            )
            next_source_index += 1
    return LocalStructureSnapshot.from_payload(
        structure_id=structure_id,
        species=converted.species,
        lattice_angstrom=converted.lattice_angstrom,
        fractional_coordinates=converted.fractional_coordinates,
        pbc=converted.pbc,
        constraints=base_snapshot.constraints,
        atom_identity=identities,
    )
