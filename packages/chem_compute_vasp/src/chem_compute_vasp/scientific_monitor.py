"""Evidence-bound scientific observations for long-running VASP jobs.

This module implements an evidence-bound intact-adsorbate criterion plus an
optional conservative covalent graph observation. The graph is a candidate
connectivity signal, not a chemical name or scientific acceptance decision.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import PurePosixPath
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

PROFILE_ID = "vasp.intact-adsorbate-identity"
PROFILE_VERSION = "1.0.0"
EvidenceKind = Literal[
    "official",
    "paper",
    "project_history",
    "local_review",
    "user_intent",
    "proposed",
]


class _FrozenModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class AdsorbateAtom(_FrozenModel):
    index: int = Field(ge=0)
    element: str = Field(pattern=r"^[A-Z][a-z]?$", min_length=1, max_length=2)


class RequiredAdsorbateBond(_FrozenModel):
    atom_i: int = Field(ge=0)
    atom_j: int = Field(ge=0)
    max_distance_angstrom: float = Field(gt=0, le=10)
    evidence_ref: str = Field(min_length=1, max_length=512)

    @field_validator("max_distance_angstrom")
    @classmethod
    def distance_must_be_finite(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("max_distance_angstrom_must_be_finite")
        return value

    @model_validator(mode="after")
    def distinct_atoms(self) -> RequiredAdsorbateBond:
        if self.atom_i == self.atom_j:
            raise ValueError("required_bond_atoms_must_differ")
        return self


class ScientificEvidenceReference(_FrozenModel):
    evidence_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}$")
    evidence_kind: EvidenceKind
    citation: str = Field(min_length=1, max_length=2048)
    scope: str = Field(min_length=1, max_length=1024)
    version_or_date: str = Field(min_length=1, max_length=128)


class IntactAdsorbateMonitorProfile(_FrozenModel):
    """A task-specific, auditable criterion for retaining molecular identity."""

    profile_id: Literal["vasp.intact-adsorbate-identity"]
    profile_version: Literal["1.0.0"]
    task_intent: str = Field(min_length=1, max_length=1000)
    workdir: str = Field(min_length=1, max_length=4096)
    adsorbate_atoms: tuple[AdsorbateAtom, ...] = Field(min_length=2, max_length=512)
    required_bonds: tuple[RequiredAdsorbateBond, ...] = Field(min_length=1, max_length=1024)
    confirm_observations: int = Field(default=2, ge=1, le=8)
    evidence_refs: tuple[ScientificEvidenceReference, ...] = Field(min_length=1, max_length=32)
    auto_species_graph: bool = True
    graph_distance_scale: float = Field(default=1.25, gt=0.5, le=2.0)

    @field_validator("workdir")
    @classmethod
    def workdir_must_be_absolute_posix(cls, value: str) -> str:
        path = PurePosixPath(value)
        if not path.is_absolute() or ".." in path.parts:
            raise ValueError("science_profile_workdir_must_be_absolute_and_normalized")
        return str(path)

    @model_validator(mode="after")
    def validate_atom_map_and_connected_graph(self) -> IntactAdsorbateMonitorProfile:
        atoms = {atom.index: atom for atom in self.adsorbate_atoms}
        if len(atoms) != len(self.adsorbate_atoms):
            raise ValueError("science_profile_adsorbate_atom_indices_duplicate")
        edges: set[tuple[int, int]] = set()
        evidence_ids = {item.evidence_id for item in self.evidence_refs}
        if len(evidence_ids) != len(self.evidence_refs):
            raise ValueError("science_profile_evidence_refs_invalid")
        adjacency: dict[int, set[int]] = {index: set() for index in atoms}
        for bond in self.required_bonds:
            if bond.atom_i not in atoms or bond.atom_j not in atoms:
                raise ValueError("science_profile_bond_outside_adsorbate_atom_map")
            edge = (min(bond.atom_i, bond.atom_j), max(bond.atom_i, bond.atom_j))
            if edge in edges:
                raise ValueError("science_profile_required_bond_duplicate")
            if bond.evidence_ref not in evidence_ids:
                raise ValueError("science_profile_bond_evidence_ref_unknown")
            edges.add(edge)
            adjacency[bond.atom_i].add(bond.atom_j)
            adjacency[bond.atom_j].add(bond.atom_i)
        reached: set[int] = set()
        pending = [next(iter(atoms))]
        while pending:
            current = pending.pop()
            if current in reached:
                continue
            reached.add(current)
            pending.extend(adjacency[current] - reached)
        if reached != set(atoms):
            raise ValueError("science_profile_required_bond_graph_must_cover_connected_adsorbate")
        return self


def validate_profile(
    payload: object,
    *,
    workdirs: list[str] | tuple[str, ...],
) -> IntactAdsorbateMonitorProfile | None:
    if payload is None:
        return None
    profile = IntactAdsorbateMonitorProfile.model_validate(payload)
    if len(workdirs) != 1 or profile.workdir != workdirs[0]:
        raise ValueError("science_profile_requires_its_single_explicit_workdir")
    return profile


def _parse_poscar(text: str) -> Any:
    from io import StringIO

    from ase.io import read

    atoms: Any = read(StringIO(text), format="vasp")
    if not math.isfinite(float(atoms.cell.volume)) or float(atoms.cell.volume) <= 1e-9:
        raise ValueError("science_structure_cell_invalid")
    if not all(math.isfinite(float(value)) for row in atoms.positions for value in row):
        raise ValueError("science_structure_coordinates_nonfinite")
    return atoms, tuple(atoms.get_chemical_symbols())


def _species_components(atoms: Any, indices: tuple[int, ...], scale: float) -> list[list[int]]:
    """Return conservative covalent components for the declared adsorbate atoms.

    Only atoms in the caller's adsorbate map participate, so metal-surface
    coordination cannot silently turn the whole slab into one molecule. The
    result is deliberately a graph observation; bond order and formal charge
    are outside this geometric detector's evidence.
    """
    from ase.data import covalent_radii

    selected = sorted(set(indices))
    adjacency: dict[int, set[int]] = {index: set() for index in selected}
    for offset, atom_i in enumerate(selected):
        for atom_j in selected[offset + 1 :]:
            radius_i = float(covalent_radii[atoms[atom_i].number])
            radius_j = float(covalent_radii[atoms[atom_j].number])
            cutoff = scale * (radius_i + radius_j)
            distance = float(atoms.get_distance(atom_i, atom_j, mic=True))
            if distance > 1e-8 and distance <= cutoff:
                adjacency[atom_i].add(atom_j)
                adjacency[atom_j].add(atom_i)
    components: list[list[int]] = []
    remaining = set(selected)
    while remaining:
        root = min(remaining)
        pending = [root]
        component: list[int] = []
        while pending:
            current = pending.pop()
            if current not in remaining:
                continue
            remaining.remove(current)
            component.append(current)
            pending.extend(adjacency[current] & remaining)
        components.append(sorted(component))
    return sorted(components, key=lambda item: (item[0], len(item)))


def observe_intact_adsorbate(
    *,
    poscar_text: str | None,
    contcar_text: str | None,
    profile: IntactAdsorbateMonitorProfile,
    bound_poscar_sha256: str | None = None,
    poscar_truncated: bool = False,
    contcar_truncated: bool = False,
) -> dict[str, object]:
    """Compare declared adsorbate bonds in the input and latest complete CONTCAR.

    A result of ``criterion_violated`` means only that a caller-configured
    distance criterion was crossed. The threshold is not inferred here.
    """

    base: dict[str, object] = {
        "profile_id": profile.profile_id,
        "profile_version": profile.profile_version,
        "workdir": profile.workdir,
        "criterion": "all_declared_required_bonds_within_configured_max_distance",
        "species_graph_rule": (
            "covalent-radii candidate graph over declared adsorbate atoms"
            if profile.auto_species_graph
            else None
        ),
        "evidence_refs": [item.model_dump(mode="json") for item in profile.evidence_refs],
        "chemical_identity_status": "not_assessed",
        "chemical_name": "not_assessed",
        "protonation_state": "not_assessed",
        "tautomer": "not_assessed",
        "charge": {"value": None, "presence": "not_parsed_from_poscar"},
        "spin_multiplicity": {"value": None, "presence": "not_parsed_from_poscar"},
        "confidence": {
            "level": "low",
            "basis": "caller-declared atom map, bond criteria, and optional distance graph",
        },
        "human_review_required": True,
        "review_ceiling": "adsorbate_connectivity_candidate_only_manual_chemical_review_required",
        "can_promote_to_success": False,
    }
    if poscar_truncated or contcar_truncated:
        return {**base, "status": "unknown", "blocker": "science_structure_snapshot_truncated"}
    if not poscar_text:
        return {**base, "status": "unknown", "blocker": "science_input_poscar_missing"}
    if not contcar_text:
        return {**base, "status": "unknown", "blocker": "science_current_contcar_missing"}

    poscar_sha = hashlib.sha256(poscar_text.encode("utf-8")).hexdigest()
    contcar_sha = hashlib.sha256(contcar_text.encode("utf-8")).hexdigest()
    if bound_poscar_sha256 and poscar_sha != bound_poscar_sha256:
        return {
            **base,
            "status": "unknown",
            "blocker": "science_input_poscar_changed_during_monitoring",
            "poscar_sha256": poscar_sha,
            "expected_poscar_sha256": bound_poscar_sha256,
            "contcar_sha256": contcar_sha,
        }
    try:
        input_atoms, input_species = _parse_poscar(poscar_text)
        current_atoms, current_species = _parse_poscar(contcar_text)
    except Exception as exc:
        failure = "science_structure_parser_unavailable" if isinstance(exc, ImportError) else "science_structure_parse_failed"
        return {
            **base,
            "status": "unknown",
            "blocker": failure,
            "parser_error": type(exc).__name__,
            "poscar_sha256": poscar_sha,
            "contcar_sha256": contcar_sha,
        }

    if len(input_species) != len(current_species) or input_species != current_species:
        return {
            **base,
            "status": "unknown",
            "blocker": "science_atom_order_or_composition_changed",
            "input_atom_count": len(input_species),
            "current_atom_count": len(current_species),
            "poscar_sha256": poscar_sha,
            "contcar_sha256": contcar_sha,
        }
    for atom in profile.adsorbate_atoms:
        if atom.index >= len(input_species):
            return {
                **base,
                "status": "unknown",
                "blocker": "science_profile_atom_index_out_of_range",
                "atom_index": atom.index,
                "atom_count": len(input_species),
            }
        if input_species[atom.index] != atom.element:
            return {
                **base,
                "status": "unknown",
                "blocker": "science_profile_species_mapping_mismatch",
                "atom_index": atom.index,
                "expected_element": atom.element,
                "observed_element": input_species[atom.index],
            }

    bonds: list[dict[str, object]] = []
    violated: list[dict[str, object]] = []
    try:
        for bond in profile.required_bonds:
            initial_distance = float(
                input_atoms.get_distance(bond.atom_i, bond.atom_j, mic=True)
            )
            current_distance = float(
                current_atoms.get_distance(bond.atom_i, bond.atom_j, mic=True)
            )
            record: dict[str, object] = {
                "atom_i": bond.atom_i,
                "element_i": input_species[bond.atom_i],
                "atom_j": bond.atom_j,
                "element_j": input_species[bond.atom_j],
                "initial_distance_angstrom": round(initial_distance, 8),
                "current_distance_angstrom": round(current_distance, 8),
                "max_distance_angstrom": bond.max_distance_angstrom,
                "evidence_ref": bond.evidence_ref,
                "within_criterion": current_distance <= bond.max_distance_angstrom,
            }
            bonds.append(record)
            if current_distance > bond.max_distance_angstrom:
                violated.append(record)
            if initial_distance > bond.max_distance_angstrom:
                return {
                    **base,
                    "status": "unknown",
                    "blocker": "science_profile_threshold_excludes_input_structure",
                    "bond": record,
                    "poscar_sha256": poscar_sha,
                    "contcar_sha256": contcar_sha,
                }
    except Exception as exc:
        return {
            **base,
            "status": "unknown",
            "blocker": "science_periodic_distance_calculation_failed",
            "parser_error": type(exc).__name__,
            "poscar_sha256": poscar_sha,
            "contcar_sha256": contcar_sha,
        }

    graph_observation = None
    graph_changed = False
    if profile.auto_species_graph:
        indices = tuple(atom.index for atom in profile.adsorbate_atoms)
        initial_components = _species_components(
            input_atoms, indices, profile.graph_distance_scale
        )
        current_components = _species_components(
            current_atoms, indices, profile.graph_distance_scale
        )
        graph_changed = initial_components != current_components
        graph_observation = {
            "initial_components": initial_components,
            "current_components": current_components,
            "initial_fragment_count": len(initial_components),
            "current_fragment_count": len(current_components),
            "changed": graph_changed,
            "distance_scale": profile.graph_distance_scale,
            "indices": list(indices),
            "scope": "profile_declared_adsorbate_atom_indices_only",
            "source_atom_mapping": [
                {"source_index": index, "element": input_species[index]}
                for index in sorted(indices)
            ],
            "excluded_atom_count": len(input_species) - len(indices),
            "substrate_atoms_included": False,
            "periodic_minimum_image_used": True,
            "identity_status": "connectivity_candidate_only",
        }
    status = "criterion_violated" if violated else ("species_graph_changed" if graph_changed else "intact_observed")
    return {
        **base,
        "status": status,
        "poscar_sha256": poscar_sha,
        "contcar_sha256": contcar_sha,
        "atom_count": len(input_species),
        "adsorbate_atom_indices": [atom.index for atom in profile.adsorbate_atoms],
        "source_atom_order": "poscar_contcar_input_order_zero_based",
        "source_atom_mapping": [
            {"source_index": index, "element": symbol}
            for index, symbol in enumerate(input_species)
        ],
        "bonds": bonds,
        "violated_bonds": violated,
        "species_graph": graph_observation,
        "confidence_note": (
            "Explicit distance criterion only; requires persistence and agent review."
            if violated
            else "All declared bonds satisfy this profile in the observed geometry; this is not final acceptance."
        ),
        "can_promote_to_success": False,
    }


def monitor_profile_json_schema() -> dict[str, object]:
    return IntactAdsorbateMonitorProfile.model_json_schema()
