from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from chem_compute_vasp.modeling.adapters import snapshot_from_pymatgen, snapshot_to_pymatgen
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
    for kind in request.site_kinds:
        for index, coordinate in enumerate(raw.get(kind, [])):
            sites.append(
                AdsorptionSite(
                    site_id=f"{kind}-{index}",
                    kind=kind,
                    fractional_coordinates=tuple(
                        float(value)
                        for value in finder.slab.lattice.get_fractional_coords(coordinate)
                    ),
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
