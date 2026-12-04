# SPDX-License-Identifier: BSD-3-Clause
"""Small source-fused force-count check from phonopy.

Upstream: phonopy/phonopy, commit e66b62d2689b699190606c14a172ebec4dbd86b0,
path phonopy/interface/vasp.py. The original function is dependency-free; its
printing is retained for attribution while the local wrapper adds a structured
boolean result at the call site. No phonopy package is imported.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path


def check_forces(forces: Sequence[Sequence[float]], num_atom: int, filename: str | Path, verbose: bool = True) -> bool:
    """Return whether a parsed force set contains exactly ``num_atom`` rows.

    This body follows the BSD-3-Clause upstream implementation. The local
    signature removes NumPy-only type aliases because the skill must remain
    standard-library-only.
    """
    if len(forces) != num_atom:
        if verbose:
            file_ptr_name = "forces" if hasattr(filename, "read") else f'"{filename}"'
            stars = "*" * len(file_ptr_name)
            print(f"**************{stars}**************")
            print(f"***** Parsing {file_ptr_name} failed. *****")
            print(f"**************{stars}**************")
        return False
    return True
