#!/usr/bin/env python3
"""Stream bounded OUTCAR/OSZICAR observations without loading full output files."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.observe import observe_calculation

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outcar", type=Path)
    parser.add_argument("--oszicar", type=Path)
    parser.add_argument("--vasprun", type=Path)
    parser.add_argument("--keep", type=int, default=12)
    parser.add_argument("--force-context", type=Path, help="JSON with verified Cartesian active mask, geometry_binding and evidence_ids; see reaction-state-audit.md")
    args = parser.parse_args()
    if not args.outcar and not args.oszicar and not args.vasprun:
        parser.error("provide --outcar, --oszicar, and/or --vasprun")
    context = json.loads(args.force_context.read_text()) if args.force_context else None
    print(json.dumps(observe_calculation(args.outcar, args.oszicar, args.vasprun, keep=max(1, min(args.keep, 50)), force_context=context), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
