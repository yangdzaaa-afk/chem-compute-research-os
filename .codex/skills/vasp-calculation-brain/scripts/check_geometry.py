#!/usr/bin/env python3
"""Pre-submit periodic geometry gate: parent displacement, bond identity, close contacts, duplicates.

Declare the substrate whenever a slab or support is present (--substrate-atoms by
index is safest; --substrate by element is a shortcut when no adsorbate shares
that element), or --no-substrate for a cell with no support.

Examples:
  # generated child (soft-mode / finite displacement): declare the intent
  check_geometry.py child/POSCAR --parent parent/CONTCAR --expected-max-displacement 0.08 --substrate-atoms 1-157
  # stage boundary (relax output -> next stage parent): identity only
  check_geometry.py relax/CONTCAR --parent relax/POSCAR --identity-only --substrate Cu
  # adsorption candidates: contacts + periodic duplicates
  check_geometry.py cand04/POSCAR --siblings cand05/POSCAR cand06/POSCAR --substrate Cu

Exit status: 0 passed, 1 review required, 2 blocked, 3 the gate itself failed (unreadable input or wrong arguments).
Exit 1 is not a pass: record the review before submitting.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.geometry import parse_index_ranges, presubmit_geometry_gate, read_structure

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"


class GateArgumentParser(argparse.ArgumentParser):
    """Usage errors exit 3 ("tool failed"), never 2, which means blocked/insufficient."""

    def error(self, message: str) -> None:  # type: ignore[override]
        self.print_usage(sys.stderr)
        print(json.dumps({"status": "error", "error": f"usage: {message}"}, ensure_ascii=False, indent=2))
        sys.exit(3)


def main() -> None:
    parser = GateArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("structure", type=Path, help="exact POSCAR to be submitted (or output geometry to review)")
    parser.add_argument("--parent", type=Path, help="accepted parent / stage input geometry with the same atom order")
    parser.add_argument("--expected-max-displacement", type=float, help="declared maximum intended per-atom displacement in Angstrom (required for generated children)")
    parser.add_argument("--expected-min-displacement", type=float, help="smallest acceptable largest displacement (default 0.5 x max)")
    parser.add_argument("--allow-cell-change", action="store_true", help="declared variable-cell parent (e.g. ISIF=3)")
    parser.add_argument("--allow-flag-change", action="store_true", help="declared selective-dynamics change between stages (e.g. relax -> frequency)")
    parser.add_argument("--identity", action="store_true", help="also compare the bond graph against --parent")
    parser.add_argument("--identity-only", action="store_true", help="stage boundary: only the bond-identity check against --parent")
    parser.add_argument("--substrate", nargs="*", default=[], help="substrate element symbols, e.g. Cu Ag")
    parser.add_argument("--substrate-atoms", help="1-based substrate atom indices, e.g. 1-60 or 1-96,101")
    parser.add_argument("--no-substrate", action="store_true", help="the cell has no slab/support (molecule or molecular crystal)")
    parser.add_argument("--anchor-species", nargs="*", default=["N", "O", "S", "P"], help="adsorbate elements expected to bind the surface")
    parser.add_argument("--siblings", nargs="*", type=Path, default=[], help="other candidate POSCARs to test for periodic equivalence")
    parser.add_argument("--dedup-tolerance", type=float, default=0.05, help="max per-atom deviation in A for duplicates")
    parser.add_argument("--in-plane-only", action="store_true", help="for slabs: consider only operations that keep the surface normal")
    args = parser.parse_args()
    if (args.identity or args.identity_only) and not args.parent:
        parser.error("--identity/--identity-only requires --parent")
    try:
        child = read_structure(args.structure)
        parent = read_structure(args.parent) if args.parent else None
        siblings = {str(p): read_structure(p) for p in args.siblings}
        substrate_atoms = parse_index_ranges(args.substrate_atoms) if args.substrate_atoms else None
        report = presubmit_geometry_gate(
            child, parent=parent, siblings=siblings or None, substrate_species=args.substrate, substrate_atoms=substrate_atoms,
            no_substrate=args.no_substrate, anchor_species=args.anchor_species,
            expected_max_displacement=args.expected_max_displacement, expected_min_displacement=args.expected_min_displacement,
            allow_cell_change=args.allow_cell_change, allow_flag_change=args.allow_flag_change,
            check_identity=args.identity, identity_only=args.identity_only,
            dedup_tolerance=args.dedup_tolerance, in_plane_only=args.in_plane_only)
    except (OSError, ValueError, IndexError) as exc:
        print(json.dumps({"status": "error", "error": f"{type(exc).__name__}: {exc}", "structure": str(args.structure)}, ensure_ascii=False, indent=2))
        sys.exit(3)
    report["structure"] = str(args.structure)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    sys.exit({"blocked": 2, "requires_review": 1}.get(report["status"], 0))


if __name__ == "__main__":
    main()
