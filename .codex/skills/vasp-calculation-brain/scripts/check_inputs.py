#!/usr/bin/env python3
"""Conservative VASP input metadata and compatibility checks."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

if str(Path(__file__).resolve().parents[1] / "src") not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vasp_brain.checks import check_input_directory

PACKAGE_ROOT = Path(__file__).resolve().parents[1] / "src"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--vasp-version")
    args = parser.parse_args()
    print(json.dumps(check_input_directory(args.directory, vasp_version=args.vasp_version), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
