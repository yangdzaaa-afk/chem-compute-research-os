"""Dependency-free periodic geometry gates for generated VASP structures.

These checks exist because real sessions lost days of node time to errors that
an atom-by-atom comparison would have caught before submission:

* a hand-written inverse matrix silently set active-atom z fractions to 0;
* a selected intermediate broke an intramolecular bond between stages;
* three "distinct" adsorption arrangements were one periodic configuration;
* adsorbates were built with tight intermolecular/surface contacts.

Every function reports measured evidence and findings.  Thresholds are review
triggers, not universal chemistry rules; the calling model still judges the
structure.  Nothing here edits files.
"""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .structure import parse_poscar_text

# Cordero et al. covalent radii (Angstrom); used only to build a bond graph.
COVALENT_RADII = {
    "H": 0.31, "He": 0.28, "Li": 1.28, "Be": 0.96, "B": 0.84, "C": 0.76, "N": 0.71, "O": 0.66,
    "F": 0.57, "Ne": 0.58, "Na": 1.66, "Mg": 1.41, "Al": 1.21, "Si": 1.11, "P": 1.07, "S": 1.05,
    "Cl": 1.02, "Ar": 1.06, "K": 2.03, "Ca": 1.76, "Sc": 1.70, "Ti": 1.60, "V": 1.53, "Cr": 1.39,
    "Mn": 1.39, "Fe": 1.32, "Co": 1.26, "Ni": 1.24, "Cu": 1.32, "Zn": 1.22, "Ga": 1.22, "Ge": 1.20,
    "As": 1.19, "Se": 1.20, "Br": 1.20, "Kr": 1.16, "Rb": 2.20, "Sr": 1.95, "Y": 1.90, "Zr": 1.75,
    "Nb": 1.64, "Mo": 1.54, "Tc": 1.47, "Ru": 1.46, "Rh": 1.42, "Pd": 1.39, "Ag": 1.45, "Cd": 1.44,
    "In": 1.42, "Sn": 1.39, "Sb": 1.39, "Te": 1.38, "I": 1.39, "Xe": 1.40, "Cs": 2.44, "Ba": 2.15,
    "La": 2.07, "Ce": 2.04, "Hf": 1.75, "Ta": 1.70, "W": 1.62, "Re": 1.51, "Os": 1.44, "Ir": 1.41,
    "Pt": 1.36, "Au": 1.36, "Hg": 1.32, "Tl": 1.45, "Pb": 1.46, "Bi": 1.48,
}
# Bondi / Alvarez-style van der Waals radii (Angstrom); contact screening only.
VDW_RADII = {
    "H": 1.20, "He": 1.40, "Li": 1.82, "B": 1.92, "C": 1.70, "N": 1.55, "O": 1.52, "F": 1.47,
    "Ne": 1.54, "Na": 2.27, "Mg": 1.73, "Al": 1.84, "Si": 2.10, "P": 1.80, "S": 1.80, "Cl": 1.75,
    "Ar": 1.88, "K": 2.75, "Ca": 2.31, "Ti": 2.11, "Fe": 2.04, "Co": 2.00, "Ni": 1.63, "Cu": 1.40,
    "Zn": 1.39, "Ga": 1.87, "Ge": 2.11, "As": 1.85, "Se": 1.90, "Br": 1.85, "Kr": 2.02, "Pd": 1.63,
    "Ag": 1.72, "Cd": 1.58, "In": 1.93, "Sn": 2.17, "Sb": 2.06, "Te": 2.06, "I": 1.98, "Xe": 2.16,
    "Pt": 1.75, "Au": 1.66, "Hg": 1.55, "Pb": 2.02, "Bi": 2.07,
}
DEFAULT_COVALENT = 1.50
DEFAULT_VDW = 2.00
SHIFTS = tuple(itertools.product((-1, 0, 1), repeat=3))
METALS = {
    "Li", "Be", "Na", "Mg", "Al", "K", "Ca", "Sc", "Ti", "V", "Cr", "Mn", "Fe", "Co", "Ni", "Cu", "Zn", "Ga",
    "Rb", "Sr", "Y", "Zr", "Nb", "Mo", "Tc", "Ru", "Rh", "Pd", "Ag", "Cd", "In", "Sn", "Cs", "Ba", "La", "Ce",
    "Hf", "Ta", "W", "Re", "Os", "Ir", "Pt", "Au", "Hg", "Tl", "Pb", "Bi",
}
BOND_HYSTERESIS_A = 0.10   # identity changes only when a distance crosses cutoff -/+ this band
HH_INTERMOLECULAR_WARN_A = 2.2


def element_of(label: str) -> str:
    """'Cu', 'Cu_pv', 'Cu/1a2b' -> 'Cu' (POTCAR suffixes in CONTCAR species lines)."""
    match = re.match(r"[A-Z][a-z]?", label.strip())
    return match.group(0) if match else label.strip()


def _bond_limit(si: str, sj: str, factor: float) -> float:
    total = _radius(COVALENT_RADII, si, DEFAULT_COVALENT) + _radius(COVALENT_RADII, sj, DEFAULT_COVALENT)
    # Absolute floor keeps short bonds (H2 0.75 A) bonded under a pure 1.2x factor.
    return max(factor * total, total + 0.25)


@dataclass
class Structure:
    lattice: list[list[float]]
    species: list[str]
    frac: list[list[float]]
    flags: list[tuple[bool, bool, bool]] | None = None
    comment: str = ""
    issues: list[str] = field(default_factory=list)

    @property
    def natoms(self) -> int:
        return len(self.species)

    def cart(self, index: int) -> list[float]:
        return frac_to_cart(self.frac[index], self.lattice)


# ---------------------------------------------------------------- linear algebra

def _det(m: Sequence[Sequence[float]]) -> float:
    return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1])
            - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
            + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))


def inverse3(m: Sequence[Sequence[float]]) -> list[list[float]]:
    """Adjugate inverse, verified by multiplication (a wrong hand inverse caused a real outage)."""
    det = _det(m)
    if det == 0 or not math.isfinite(det):
        raise ValueError("singular lattice")
    inv = [
        [(m[1][1] * m[2][2] - m[1][2] * m[2][1]) / det, (m[0][2] * m[2][1] - m[0][1] * m[2][2]) / det, (m[0][1] * m[1][2] - m[0][2] * m[1][1]) / det],
        [(m[1][2] * m[2][0] - m[1][0] * m[2][2]) / det, (m[0][0] * m[2][2] - m[0][2] * m[2][0]) / det, (m[0][2] * m[1][0] - m[0][0] * m[1][2]) / det],
        [(m[1][0] * m[2][1] - m[1][1] * m[2][0]) / det, (m[0][1] * m[2][0] - m[0][0] * m[2][1]) / det, (m[0][0] * m[1][1] - m[0][1] * m[1][0]) / det],
    ]
    for i in range(3):
        for j in range(3):
            value = sum(m[i][k] * inv[k][j] for k in range(3))
            if abs(value - (1.0 if i == j else 0.0)) > 1e-8:
                raise ValueError("inverse verification failed")
    return inv


def frac_to_cart(frac: Sequence[float], lattice: Sequence[Sequence[float]]) -> list[float]:
    """Row-vector convention: r = f0*a + f1*b + f2*c."""
    return [sum(frac[k] * lattice[k][j] for k in range(3)) for j in range(3)]


def cart_to_frac(cart: Sequence[float], lattice: Sequence[Sequence[float]]) -> list[float]:
    inv = inverse3(lattice)
    return [sum(cart[k] * inv[k][j] for k in range(3)) for j in range(3)]


def _norm(v: Sequence[float]) -> float:
    return math.sqrt(sum(x * x for x in v))


def min_image_vector(df: Sequence[float], lattice: Sequence[Sequence[float]]) -> list[float]:
    """Shortest Cartesian vector for a fractional difference, searching neighbor images.

    Independent rounding of each fractional component is not always the nearest
    image in skewed cells, so the wrapped vector is refined over the 27 shifts.
    """
    wrapped = [x - round(x) for x in df]
    best = None
    best_len = math.inf
    for shift in SHIFTS:
        vec = frac_to_cart([wrapped[i] + shift[i] for i in range(3)], lattice)
        length = _norm(vec)
        if length < best_len:
            best, best_len = vec, length
    return best  # type: ignore[return-value]


def min_image_distance(fa: Sequence[float], fb: Sequence[float], lattice: Sequence[Sequence[float]]) -> float:
    return _norm(min_image_vector([fb[i] - fa[i] for i in range(3)], lattice))


# ---------------------------------------------------------------- parsing

def _floats(tokens: Iterable[str]) -> list[float]:
    return [float(t.replace("D", "E").replace("d", "e")) for t in tokens]


def parse_structure_text(text: str) -> Structure:
    meta = parse_poscar_text(text)
    if not meta.valid:
        raise ValueError("invalid POSCAR: " + "; ".join(meta.issues))
    if not meta.species:
        raise ValueError("POSCAR lacks species labels (VASP4 format); add the species line before geometry checks")
    lines = [line.strip() for line in text.splitlines()]
    scale = meta.scale
    lattice = [list(row) for row in meta.lattice]
    if isinstance(scale, list):
        lattice = [[lattice[i][j] * scale[j] for j in range(3)] for i in range(3)]
        cart_scale = scale
    else:
        factor = float(scale)
        if factor < 0:
            factor = (abs(factor) / abs(_det(lattice))) ** (1.0 / 3.0)
        lattice = [[x * factor for x in row] for row in lattice]
        cart_scale = [factor] * 3
    cursor = 7  # comment, scale, 3 lattice, species, counts
    if lines[cursor].lower().startswith("s"):
        cursor += 1
    cartesian = lines[cursor].lower().startswith(("c", "k"))
    cursor += 1
    species = [element_of(s) for s, n in zip(meta.species, meta.counts, strict=True) for _ in range(n)]
    frac: list[list[float]] = []
    flags: list[tuple[bool, bool, bool]] | None = [] if meta.selective_dynamics else None
    for row in lines[cursor:cursor + meta.atom_count]:
        tokens = row.split()
        coords = _floats(tokens[:3])
        if cartesian:
            coords = cart_to_frac([coords[i] * cart_scale[i] for i in range(3)], lattice)
        frac.append(coords)
        if flags is not None:
            flags.append(tuple(t.upper() == "T" for t in tokens[3:6]))  # type: ignore[arg-type]
    return Structure(lattice=lattice, species=species, frac=frac, flags=flags, comment=meta.comment)


def read_structure(path: str | Path) -> Structure:
    return parse_structure_text(Path(path).read_text(encoding="utf-8", errors="replace"))


def _finding(code: str, severity: str, message: str, **details: Any) -> dict[str, Any]:
    return {"code": code, "severity": severity, "message": message, **details}


def _status(findings: list[dict[str, Any]]) -> str:
    if any(f["severity"] == "error" for f in findings):
        return "blocked"
    if any(f["severity"] == "warning" for f in findings):
        return "requires_review"
    return "passed_geometry_checks"


def _atom_label(structure: Structure, index: int) -> str:
    return f"{structure.species[index]}{index + 1}"


# ---------------------------------------------------------------- substrate selection

def resolve_substrate(structure: Structure, substrate_species: Iterable[str] = (), substrate_atoms: Iterable[int] | None = None) -> set[int]:
    """0-based substrate atom indices.

    Prefer explicit atom indices (1-based in ``substrate_atoms``): an adsorbate
    can contain the substrate element (HNO3* on an oxide), and classifying by
    element would then call a broken N-O bond a surface-anchor change.
    """
    if substrate_atoms is not None:
        return {i - 1 for i in substrate_atoms if 1 <= i <= structure.natoms}
    elements = {element_of(s) for s in substrate_species}
    return {i for i, s in enumerate(structure.species) if s in elements}


def parse_index_ranges(text: str) -> list[int]:
    """'1-60,63' -> [1..60, 63] (1-based, as in POSCAR order)."""
    out: list[int] = []
    for part in text.replace(" ", "").split(","):
        if not part:
            continue
        if "-" in part:
            a, b = part.split("-", 1)
            out.extend(range(int(a), int(b) + 1))
        else:
            out.append(int(part))
    return out


def _substrate_guard(structure: Structure, substrate: set[int], fragments_found: list[list[int]]) -> list[dict[str, Any]]:
    """Block silent passes when a metal slab was not declared as substrate."""
    if substrate:
        return []
    metal_atoms = [i for i, s in enumerate(structure.species) if s in METALS]
    biggest = max((len(g) for g in fragments_found), default=0)
    if len(metal_atoms) >= 4 or biggest > max(20, structure.natoms // 2):
        return [_finding("SUBSTRATE_UNDECLARED", "error",
                         "Metal atoms or one dominant fragment found but no substrate declared; slab and adsorbates merge into one fragment and contact/identity screening is meaningless. Pass --substrate-atoms or --substrate, or --no-substrate for a true gas-phase/bulk molecular cell.",
                         metal_atom_count=len(metal_atoms), largest_fragment=biggest)]
    return []


# ---------------------------------------------------------------- parent/child comparison

def _wrapped(x: float) -> float:
    return x - round(x)


def compare_to_parent(parent: Structure, child: Structure, *, expected_max_displacement: float | None = None,
                      expected_min_displacement: float | None = None, frozen_tolerance: float = 1e-4,
                      allow_cell_change: bool = False, allow_flag_change: bool = False,
                      undeclared_error_A: float = 2.0, top: int = 10) -> dict[str, Any]:
    """Per-atom minimum-image comparison of a generated child against its parent.

    Run this on the exact bytes to be submitted.  A matching hash, atom count or
    parser success is not evidence that a coordinate transformation was correct.
    """
    findings: list[dict[str, Any]] = []
    if parent.natoms != child.natoms or parent.species != child.species:
        findings.append(_finding("ATOM_ORDER_MISMATCH", "error", "Species sequence differs between parent and child; per-atom comparison requires an explicit atom mapping (atom-adding constructions such as slab -> adsorbate are compared on the shared prefix by the caller).",
                                 parent_count=parent.natoms, child_count=child.natoms))
        return {"status": "blocked", "findings": findings, "largest": []}
    cell_delta = max(abs(parent.lattice[i][j] - child.lattice[i][j]) for i in range(3) for j in range(3))
    if cell_delta > 1e-6 and not allow_cell_change:
        findings.append(_finding("CELL_CHANGED", "error", "Lattice vectors differ from the parent; declare the cell transformation with --allow-cell-change (variable-cell parent).", max_component_change_A=cell_delta))
    axis_len = [_norm(v) for v in parent.lattice]
    rows = []
    frozen_component_moves = []
    for i in range(parent.natoms):
        df = [child.frac[i][k] - parent.frac[i][k] for k in range(3)]
        vec = min_image_vector(df, parent.lattice)
        disp = _norm(vec)
        rows.append({"atom": _atom_label(parent, i), "index": i + 1, "displacement_A": disp,
                     "vector_A": [round(x, 6) for x in vec],
                     "fixed_in_parent": bool(parent.flags and not any(parent.flags[i]))})
        if parent.flags is not None:
            # VASP selective dynamics acts per lattice-vector (fractional) component.
            for k in range(3):
                if not parent.flags[i][k]:
                    moved = abs(_wrapped(df[k])) * axis_len[k]
                    if moved > frozen_tolerance:
                        frozen_component_moves.append({"atom": _atom_label(parent, i), "axis": "abc"[k], "moved_A": round(moved, 6)})
    if (parent.flags is None) != (child.flags is None):
        findings.append(_finding("SELECTIVE_DYNAMICS_CHANGED", "info" if allow_flag_change else "error",
                                 "Selective dynamics is present in only one of parent/child." + (" Declared stage change." if allow_flag_change else " Use --allow-flag-change for a declared stage change (e.g. relax -> frequency).")))
    elif parent.flags is not None and child.flags is not None:
        changed = [i + 1 for i in range(parent.natoms) if parent.flags[i] != child.flags[i]]
        if changed:
            findings.append(_finding("CONSTRAINT_FLAGS_CHANGED", "info" if allow_flag_change else "error",
                                     "Selective-dynamics flags changed for some atoms.", atoms=changed[:50], count=len(changed)))
    if frozen_component_moves:
        findings.append(_finding("FROZEN_COMPONENT_MOVED", "error", "Coordinates moved along lattice components that are fixed (F) in the parent.",
                                 count=len(frozen_component_moves), moves=frozen_component_moves[:20]))
    # Collapsed fractional coordinates: the signature of a wrong conversion.
    # Requires a real move along that axis, so periodic wraps (0.9999999 -> 0.0) do not fire.
    for axis, name in enumerate("abc"):
        collapsed = []
        for i in range(parent.natoms):
            c, p = child.frac[i][axis], parent.frac[i][axis]
            moved = abs(_wrapped(c - p)) * axis_len[axis]
            if abs(_wrapped(c)) < 1e-6 and abs(_wrapped(p)) > 1e-3 and moved > 0.05:
                collapsed.append(i + 1)
        if collapsed:
            findings.append(_finding("COORDINATE_COLLAPSED_TO_ZERO", "error", f"Fractional {name} became 0 for atoms that sat elsewhere in the parent; check the coordinate transformation (if intended, the displacement check still applies).",
                                     axis=name, atoms=collapsed[:50], count=len(collapsed)))
    max_disp = max((r["displacement_A"] for r in rows), default=0.0)
    if expected_max_displacement is not None:
        if max_disp > expected_max_displacement * (1 + 1e-6) + 1e-9:
            over = [r["atom"] for r in rows if r["displacement_A"] > expected_max_displacement]
            findings.append(_finding("DISPLACEMENT_EXCEEDS_INTENT", "error", "Measured per-atom displacement exceeds the declared intent.",
                                     expected_max_A=expected_max_displacement, measured_max_A=max_disp, atoms=over[:20], count=len(over)))
        floor = expected_min_displacement if expected_min_displacement is not None else 0.5 * expected_max_displacement
        if max_disp <= frozen_tolerance:
            findings.append(_finding("DISPLACEMENT_NOT_APPLIED", "error", "A displacement was declared but no atom moved; the generator did not apply it.", expected_max_A=expected_max_displacement))
        elif max_disp < floor:
            findings.append(_finding("DISPLACEMENT_BELOW_INTENT", "warning", "Largest displacement is far below the declared intent; check the step was applied fully.",
                                     expected_min_A=floor, measured_max_A=max_disp))
    elif max_disp > undeclared_error_A:
        findings.append(_finding("LARGE_DISPLACEMENT_UNDECLARED", "error", f"Atoms moved more than {undeclared_error_A} A from the parent with no declared intent; declare --expected-max-displacement or fix the transform.", measured_max_A=max_disp))
    elif max_disp > 0.5:
        findings.append(_finding("LARGE_DISPLACEMENT_UNDECLARED", "warning", "Atoms moved more than 0.5 A without a declared intended displacement; state the intent and recheck.", measured_max_A=max_disp))
    ranked = sorted(rows, key=lambda r: -r["displacement_A"])
    return {
        "status": _status(findings),
        "findings": findings,
        "max_displacement_A": max_disp,
        "moved_atom_count": sum(1 for r in rows if r["displacement_A"] > frozen_tolerance),
        "largest": [{**r, "displacement_A": round(r["displacement_A"], 6)} for r in ranked[:top]],
        "cell_max_component_change_A": cell_delta,
        "scope": "Minimum-image per-atom displacement in the parent cell. Passing means the generated bytes match the declared intent; it is not a chemistry or convergence check.",
    }


# ---------------------------------------------------------------- bonds and fragments

def _radius(table: dict[str, float], element: str, default: float) -> float:
    return table.get(element, table.get(element_of(element), default))


def bond_graph(structure: Structure, *, bond_factor: float = 1.2, substrate: set[int] | None = None,
               offset: float = 0.0) -> dict[tuple[int, int], float]:
    """Bonds (0-based pairs) with minimum-image distance < bond limit + offset.

    Substrate-substrate pairs are skipped; substrate-adsorbate pairs are kept as anchors.
    ``offset`` widens (positive) or narrows (negative) the cutoff for hysteresis.
    """
    sub = substrate or set()
    bonds: dict[tuple[int, int], float] = {}
    for i in range(structure.natoms):
        for j in range(i + 1, structure.natoms):
            if i in sub and j in sub:
                continue
            limit = _bond_limit(structure.species[i], structure.species[j], bond_factor) + offset
            df = [structure.frac[j][k] - structure.frac[i][k] for k in range(3)]
            d = _norm(min_image_vector(df, structure.lattice))
            if d < limit:
                bonds[(i, j)] = d
    return bonds


def fragments(structure: Structure, bonds: dict[tuple[int, int], float], substrate: set[int] | None = None) -> list[list[int]]:
    """Connected components of non-substrate atoms (substrate anchors do not merge molecules)."""
    sub = substrate or set()
    parent = list(range(structure.natoms))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for i, j in bonds:
        if i in sub or j in sub:
            continue
        parent[find(i)] = find(j)
    groups: dict[int, list[int]] = {}
    for i in range(structure.natoms):
        if i not in sub:
            groups.setdefault(find(i), []).append(i)
    return sorted(groups.values(), key=lambda g: g[0])


def _formula(structure: Structure, group: Sequence[int]) -> str:
    counts: dict[str, int] = {}
    for i in group:
        counts[structure.species[i]] = counts.get(structure.species[i], 0) + 1
    order = sorted(counts, key=lambda s: (s != "C", s != "H", s))
    return "".join(s + (str(counts[s]) if counts[s] > 1 else "") for s in order)


def _valence_findings(structure: Structure, bonds: dict[tuple[int, int], float], substrate: set[int]) -> list[dict[str, Any]]:
    """H bonded to two non-substrate atoms means two molecules were built into each other."""
    degree: dict[int, list[int]] = {}
    for i, j in bonds:
        if i in substrate or j in substrate:
            continue
        degree.setdefault(i, []).append(j)
        degree.setdefault(j, []).append(i)
    bad = [{"atom": _atom_label(structure, i), "bonded_to": [_atom_label(structure, j) for j in nb]}
           for i, nb in degree.items() if structure.species[i] == "H" and len(nb) > 1]
    if bad:
        return [_finding("HYDROGEN_OVERBONDED", "error", "Hydrogen within bonding distance of two adsorbate atoms; molecules overlap or a proton is misplaced.", atoms=bad[:20], count=len(bad))]
    return []


def compare_bond_identity(reference: Structure, candidate: Structure, *, bond_factor: float = 1.2,
                          substrate_species: Iterable[str] = (), substrate_atoms: Iterable[int] | None = None,
                          no_substrate: bool = False) -> dict[str, Any]:
    """Stage-boundary identity check: bonds broken/formed between two geometries of the same atoms.

    Use before a selected relax output becomes the parent of static, frequency,
    continuation or downstream structures.  A changed bond graph means the label
    must be reviewed (dissociation, proton transfer, isomerization, new anchor);
    after an explicit relabel the relabelled output is the reference for its children.
    A pair counts as broken/formed only when it crosses the cutoff by more than
    the hysteresis band, so finite-displacement steps near a cutoff do not flip.
    """
    if reference.species != candidate.species:
        return {"status": "blocked", "findings": [_finding("ATOM_ORDER_MISMATCH", "error", "Species sequence differs; supply an explicit mapping before identity comparison.")]}
    sub = resolve_substrate(reference, substrate_species, substrate_atoms)
    ref = bond_graph(reference, bond_factor=bond_factor, substrate=sub)
    cand = bond_graph(candidate, bond_factor=bond_factor, substrate=sub)
    ref_tight = bond_graph(reference, bond_factor=bond_factor, substrate=sub, offset=-BOND_HYSTERESIS_A)
    cand_tight = bond_graph(candidate, bond_factor=bond_factor, substrate=sub, offset=-BOND_HYSTERESIS_A)
    ref_loose = bond_graph(reference, bond_factor=bond_factor, substrate=sub, offset=BOND_HYSTERESIS_A)
    cand_loose = bond_graph(candidate, bond_factor=bond_factor, substrate=sub, offset=BOND_HYSTERESIS_A)
    broken = sorted(p for p in ref_tight if p not in cand_loose)
    formed = sorted(p for p in cand_tight if p not in ref_loose)
    findings: list[dict[str, Any]] = []
    if not no_substrate:
        findings.extend(_substrate_guard(reference, sub, fragments(reference, ref, sub)))

    def describe(pairs: list[tuple[int, int]]) -> list[dict[str, Any]]:
        return [{"pair": f"{_atom_label(reference, i)}-{_atom_label(reference, j)}",
                 "reference_A": round(min_image_distance(reference.frac[i], reference.frac[j], reference.lattice), 4),
                 "candidate_A": round(min_image_distance(candidate.frac[i], candidate.frac[j], candidate.lattice), 4)} for i, j in pairs]

    intra_broken = [p for p in broken if p[0] not in sub and p[1] not in sub]
    anchor_broken = [p for p in broken if p not in intra_broken]
    intra_formed = [p for p in formed if p[0] not in sub and p[1] not in sub]
    anchor_formed = [p for p in formed if p not in intra_formed]
    if intra_broken:
        findings.append(_finding("INTRAMOLECULAR_BOND_BROKEN", "error", "An adsorbate bond present in the reference is absent; the state label is no longer supported.", bonds=describe(intra_broken)))
    if intra_formed:
        findings.append(_finding("INTRAMOLECULAR_BOND_FORMED", "error", "A new adsorbate-adsorbate bond formed (possible proton transfer, coupling or isomerization).", bonds=describe(intra_formed)))
    if anchor_broken or anchor_formed:
        findings.append(_finding("SURFACE_ANCHOR_CHANGED", "warning", "Adsorbate-substrate contacts changed; review site and binding mode.",
                                 broken=describe(anchor_broken), formed=describe(anchor_formed)))
    ref_formulas = sorted(_formula(reference, g) for g in fragments(reference, ref_tight, sub))
    cand_formulas = sorted(_formula(candidate, g) for g in fragments(candidate, cand_loose, sub))
    if (intra_broken or intra_formed) and ref_formulas != cand_formulas:
        findings.append(_finding("FRAGMENT_COMPOSITION_CHANGED", "error", "Adsorbate fragment formulas differ.", reference=ref_formulas, candidate=cand_formulas))
    return {"status": _status(findings), "findings": findings,
            "reference_fragments": sorted(_formula(reference, g) for g in fragments(reference, ref, sub)),
            "candidate_fragments": sorted(_formula(candidate, g) for g in fragments(candidate, cand, sub)),
            "substrate_atom_count": len(sub),
            "bond_counts": {"reference": len(ref), "candidate": len(cand)},
            "scope": f"Bond graph from max({bond_factor} x covalent sum, sum + 0.25 A) with a +/-{BOND_HYSTERESIS_A} A hysteresis band; it triggers, not replaces, a chemical identity review (reaction-state-audit.md)."}


# ---------------------------------------------------------------- close contacts

def close_contacts(structure: Structure, *, substrate_species: Iterable[str] = (), substrate_atoms: Iterable[int] | None = None,
                   no_substrate: bool = False, anchor_species: Iterable[str] = ("N", "O", "S", "P"),
                   bond_factor: float = 1.2, warn_fraction: float = 0.85, error_fraction: float = 0.70,
                   overlap_A: float = 0.70, top: int = 10) -> dict[str, Any]:
    """Minimum-image nonbonded contacts between molecules and between molecules and the substrate.

    Contacts are reported relative to van der Waals radius sums, plus an absolute
    intermolecular H...H review threshold.  Pairs inside one bonded fragment are
    not screened except for overlaps; substrate-substrate pairs are skipped.
    Adsorbate-substrate pairs inside the bond cutoff are anchors when the
    adsorbate atom is an expected anchor element; other elements (C, H) that
    close to the surface are reported as UNDECLARED_ANCHOR.
    """
    sub = resolve_substrate(structure, substrate_species, substrate_atoms)
    anchors = {element_of(a) for a in anchor_species}
    bonds = bond_graph(structure, bond_factor=bond_factor, substrate=sub)
    groups = fragments(structure, bonds, sub)
    owner = {i: n for n, g in enumerate(groups) for i in g}
    findings: list[dict[str, Any]] = []
    if not no_substrate:
        findings.extend(_substrate_guard(structure, sub, groups))
    findings.extend(_valence_findings(structure, bonds, sub))
    contacts = []
    overlaps = []
    undeclared_anchor = []
    for i in range(structure.natoms):
        for j in range(i + 1, structure.natoms):
            if i in sub and j in sub:
                continue
            si, sj = structure.species[i], structure.species[j]
            d = min_image_distance(structure.frac[i], structure.frac[j], structure.lattice)
            label = f"{_atom_label(structure, i)}-{_atom_label(structure, j)}"
            if d < overlap_A:
                overlaps.append({"pair": label, "distance_A": round(d, 4)})
                continue
            if (i, j) in bonds:
                if (i in sub) != (j in sub):
                    ads = sj if i in sub else si
                    if ads not in anchors:
                        undeclared_anchor.append({"pair": label, "distance_A": round(d, 4)})
                continue
            if owner.get(i) is not None and owner.get(i) == owner.get(j):
                continue
            vdw = _radius(VDW_RADII, si, DEFAULT_VDW) + _radius(VDW_RADII, sj, DEFAULT_VDW)
            kind = "adsorbate-substrate" if (i in sub or j in sub) else "intermolecular"
            contacts.append({"pair": label, "kind": kind, "distance_A": round(d, 4), "vdw_sum_A": round(vdw, 3),
                             "fraction_of_vdw": round(d / vdw, 3), "hh": si == "H" and sj == "H"})
    contacts.sort(key=lambda c: c["fraction_of_vdw"])
    severe = [c for c in contacts if c["fraction_of_vdw"] < error_fraction]
    tight = [c for c in contacts if c not in severe and (c["fraction_of_vdw"] < warn_fraction
             or (c["hh"] and c["kind"] == "intermolecular" and c["distance_A"] < HH_INTERMOLECULAR_WARN_A))]
    if overlaps:
        findings.append(_finding("ATOM_OVERLAP", "error", f"Atoms closer than {overlap_A} A (duplicated or overlapping atoms); not a valid geometry.", contacts=overlaps[:top], count=len(overlaps)))
    if severe:
        findings.append(_finding("SEVERE_CLOSE_CONTACT", "error", f"Nonbonded contacts below {error_fraction} of the vdW sum; expect large initial forces and unstable relaxation.", contacts=severe[:top], count=len(severe)))
    if tight:
        findings.append(_finding("TIGHT_CONTACT", "warning", f"Nonbonded contacts below {warn_fraction} of the vdW sum (or intermolecular H...H < {HH_INTERMOLECULAR_WARN_A} A); review packing, tilt and coverage before costly runs.", contacts=tight[:top], count=len(tight)))
    if undeclared_anchor:
        findings.append(_finding("UNDECLARED_ANCHOR", "warning", f"Non-anchor adsorbate atoms ({', '.join(sorted({c['pair'] for c in undeclared_anchor})[:3])} ...) are within bonding distance of the substrate; review against the intended binding mode.",
                                 contacts=undeclared_anchor[:top], count=len(undeclared_anchor)))
    for c in contacts:
        c.pop("hh", None)
    return {"status": _status(findings), "findings": findings,
            "fragments": [{"formula": _formula(structure, g), "atoms": [i + 1 for i in g]} for g in groups],
            "substrate_atom_count": len(sub),
            "closest": contacts[:top],
            "scope": "Minimum-image screening with tabulated radii. Thresholds are review triggers; adsorbate-substrate distances inside the bond cutoff are treated as bonds and must be reviewed against the intended binding mode."}


# ---------------------------------------------------------------- periodic equivalence

def lattice_automorphisms(lattice: Sequence[Sequence[float]], *, rel_tol: float = 1e-3, in_plane_only: bool = False) -> list[tuple[tuple[float, ...], ...]]:
    """Fractional operations M (f' = f M) that preserve the metric.

    Each metric element is compared against rel_tol * sqrt(G_ii G_jj), so a long
    vacuum vector does not loosen the in-plane test.

    ``in_plane_only`` (slabs): integer operations on the a/b plane only.  The
    surface-normal height is kept, and a tilted c vector (fcc(111) stacking
    offset) is handled by a height-dependent in-plane shift, so rotations of
    the surface are found even though the 3D lattice lacks that symmetry.
    """
    g = [[sum(lattice[i][k] * lattice[j][k] for k in range(3)) for j in range(3)] for i in range(3)]

    def close(value: float, i: int, j: int, gm: Sequence[Sequence[float]]) -> bool:
        return abs(value - gm[i][j]) <= rel_tol * math.sqrt(gm[i][i] * gm[j][j]) + 1e-6

    ops: list[tuple[tuple[float, ...], ...]] = []
    if in_plane_only:
        a, b, c = lattice
        normal = [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]
        nn = _norm(normal)
        normal = [x / nn for x in normal]
        h = sum(c[k] * normal[k] for k in range(3))
        c_par = [c[k] - h * normal[k] for k in range(3)]
        # in-plane component of c in (a, b) fractions
        g2 = [[g[0][0], g[0][1]], [g[1][0], g[1][1]]]
        det2 = g2[0][0] * g2[1][1] - g2[0][1] * g2[1][0]
        ca = sum(c_par[k] * a[k] for k in range(3))
        cb = sum(c_par[k] * b[k] for k in range(3))
        s = (ca * g2[1][1] - cb * g2[0][1]) / det2
        t = (cb * g2[0][0] - ca * g2[1][0]) / det2
        for e in itertools.product((-1, 0, 1), repeat=4):
            m2 = ((e[0], e[1]), (e[2], e[3]))
            if abs(m2[0][0] * m2[1][1] - m2[0][1] * m2[1][0]) != 1:
                continue
            ok = all(close(sum(m2[i][x] * g2[x][y] * m2[j][y] for x in range(2) for y in range(2)), i, j, g2)
                     for i in range(2) for j in range(i, 2))
            if not ok:
                continue
            delta = (s * m2[0][0] + t * m2[1][0] - s, s * m2[0][1] + t * m2[1][1] - t)
            ops.append(((m2[0][0], m2[0][1], 0), (m2[1][0], m2[1][1], 0), (delta[0], delta[1], 1)))
        return ops
    for entries in itertools.product((-1, 0, 1), repeat=9):
        m = (entries[0:3], entries[3:6], entries[6:9])
        if abs(_det(m)) != 1:
            continue
        ok = True
        for i in range(3):
            for j in range(i, 3):
                value = sum(m[i][x] * g[x][y] * m[j][y] for x in range(3) for y in range(3))
                if not close(value, i, j, g):
                    ok = False
                    break
            if not ok:
                break
        if ok:
            ops.append(m)
    return ops


def _apply_op(m: Sequence[Sequence[int]], f: Sequence[float]) -> list[float]:
    return [sum(f[k] * m[k][j] for k in range(3)) for j in range(3)]


def find_equivalence(a: Structure, b: Structure, *, tolerance_A: float = 0.05, require_same_flags: bool = True,
                     in_plane_only: bool = False) -> dict[str, Any] | None:
    """Return a lattice operation + translation mapping structure a onto b, or None."""
    if a.natoms != b.natoms or sorted(a.species) != sorted(b.species):
        return None
    if require_same_flags and (a.flags is None) != (b.flags is None):
        return None
    cell_delta = max(abs(a.lattice[i][j] - b.lattice[i][j]) for i in range(3) for j in range(3))
    if cell_delta > 1e-4:
        return None
    by_species: dict[str, list[int]] = {}
    for j, s in enumerate(b.species):
        by_species.setdefault(s, []).append(j)
    anchor_species = min(by_species, key=lambda s: len(by_species[s]))
    anchor = a.species.index(anchor_species)
    lattice = a.lattice

    def dist(df: Sequence[float]) -> float:
        return _norm(min_image_vector(df, lattice))

    for op in lattice_automorphisms(lattice, in_plane_only=in_plane_only):
        rotated = [_apply_op(op, f) for f in a.frac]
        for candidate in by_species[anchor_species]:
            shift = [b.frac[candidate][k] - rotated[anchor][k] for k in range(3)]
            used: set[int] = set()
            mapping = []
            worst = 0.0
            for i in range(a.natoms):
                target = [rotated[i][k] + shift[k] for k in range(3)]
                best_j, best_d = None, tolerance_A
                for j in by_species[a.species[i]]:
                    if j in used:
                        continue
                    d = dist([b.frac[j][k] - target[k] for k in range(3)])
                    if d < best_d:
                        best_j, best_d = j, d
                if best_j is None:
                    break
                if require_same_flags and a.flags is not None and b.flags is not None and tuple(a.flags[i]) != tuple(b.flags[best_j]):
                    break
                used.add(best_j)
                mapping.append(best_j)
                worst = max(worst, best_d)
            else:
                identity = op == ((1, 0, 0), (0, 1, 0), (0, 0, 1))
                return {"operation": [list(r) for r in op], "translation_frac": [round(x - math.floor(x), 6) for x in shift],
                        "pure_translation": identity, "max_deviation_A": round(worst, 4), "mapping": [m + 1 for m in mapping]}
    return None


def deduplicate(structures: dict[str, Structure], *, tolerance_A: float = 0.05, near_tolerance_A: float = 0.3,
                **kwargs: Any) -> dict[str, Any]:
    """Group candidate structures into periodic-equivalence classes before any submission."""
    names = list(structures)
    classes: list[list[str]] = []
    matches = []
    near = []
    for name in names:
        for group in classes:
            hit = find_equivalence(structures[name], structures[group[0]], tolerance_A=tolerance_A, **kwargs)
            if hit is not None:
                group.append(name)
                matches.append({"duplicate": name, "of": group[0], **{k: v for k, v in hit.items() if k != "mapping"}})
                break
        else:
            for group in classes:
                hit = find_equivalence(structures[name], structures[group[0]], tolerance_A=near_tolerance_A, **kwargs)
                if hit is not None:
                    near.append({"candidate": name, "near": group[0], "max_deviation_A": hit["max_deviation_A"]})
            classes.append([name])
    findings = []
    if matches:
        findings.append(_finding("EQUIVALENT_CANDIDATES", "error", "Some candidates are the same periodic configuration; submit one representative per class.", matches=matches))
    if near:
        findings.append(_finding("NEAR_DUPLICATE_CANDIDATES", "warning", f"Candidates map onto each other within {near_tolerance_A} A; likely the same configuration after relaxation. Justify keeping both.", pairs=near))
    return {"status": _status(findings), "findings": findings, "unique_count": len(classes), "classes": classes,
            "tolerance_A": tolerance_A,
            "scope": "Equivalence under metric-preserving integer lattice operations, translation, same-species permutation and identical selective-dynamics flags within the tolerance. Different classes are geometrically distinct, not energetically distinct."}


# ---------------------------------------------------------------- one-call pre-submit gate

def presubmit_geometry_gate(child: Structure, *, parent: Structure | None = None, siblings: dict[str, Structure] | None = None,
                            substrate_species: Iterable[str] = (), substrate_atoms: Iterable[int] | None = None,
                            no_substrate: bool = False, anchor_species: Iterable[str] = ("N", "O", "S", "P"),
                            expected_max_displacement: float | None = None, expected_min_displacement: float | None = None,
                            allow_cell_change: bool = False, allow_flag_change: bool = False,
                            check_identity: bool = False, identity_only: bool = False,
                            dedup_tolerance: float = 0.05, in_plane_only: bool = False) -> dict[str, Any]:
    substrate_atoms = list(substrate_atoms) if substrate_atoms is not None else None
    report: dict[str, Any] = {"checks": {}, "findings": []}
    if (check_identity or identity_only) and parent is None:
        report["findings"].append(_finding("IDENTITY_NOT_RUN", "error", "Identity check requested without a parent/reference geometry."))
    if parent is not None:
        if not identity_only:
            report["checks"]["parent_displacement"] = compare_to_parent(
                parent, child, expected_max_displacement=expected_max_displacement, expected_min_displacement=expected_min_displacement,
                allow_cell_change=allow_cell_change, allow_flag_change=allow_flag_change)
        if check_identity or identity_only:
            if parent.species == child.species:
                report["checks"]["bond_identity"] = compare_bond_identity(parent, child, substrate_species=substrate_species,
                                                                          substrate_atoms=substrate_atoms, no_substrate=no_substrate)
            else:
                report["findings"].append(_finding("IDENTITY_NOT_RUN", "error", "Identity check could not run: species order differs from the reference; supply a mapping or compare the shared atoms."))
    if not identity_only:
        report["checks"]["close_contacts"] = close_contacts(child, substrate_species=substrate_species, substrate_atoms=substrate_atoms,
                                                           no_substrate=no_substrate, anchor_species=anchor_species)
    if siblings:
        report["checks"]["equivalence"] = deduplicate({"candidate": child, **siblings}, tolerance_A=dedup_tolerance, in_plane_only=in_plane_only)
    statuses = [c["status"] for c in report["checks"].values()] + [_status(report["findings"])]
    report["status"] = "blocked" if "blocked" in statuses else ("requires_review" if "requires_review" in statuses else "passed_geometry_checks")
    report["scope"] = "Geometry gate only. Method/input reconciliation, startup evidence and wall-time sizing are separate submission requirements."
    return report
