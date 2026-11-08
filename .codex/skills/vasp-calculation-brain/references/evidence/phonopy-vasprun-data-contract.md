---
title: Phonopy VASP parser data contract and force-set integrity
source_type: maintainer_project
status: maintainer_implementation_evidence
workflow: phonon mlff output_assessment provenance
versions: Phonopy snapshot e66b62d2; parser and VASP output schema are version-scoped
applicability: finite-displacement force sets, force constants, ML data extraction, and stress/energy interpretation
source_id: phonopy-vasprun-data-contract
url: https://github.com/phonopy/phonopy/blob/e66b62d2/phonopy/interface/vasp.py
---

The Phonopy VASP interface treats parsed data as a contract, not as a text file
that merely contains numbers. It checks that every displacement output has the
expected number of forces, rejects broken or divergent `vasprun.xml` parses,
and reports the final structure, `energy(sigma->0)`, forces, and stress with
explicit unit conversions. It also computes a force drift that may be removed
from a force set only when the workflow documents that choice.

For finite-displacement phonons, require one complete force set per intended
displacement, correct atom count and ordering, matching supercell, and the
same electronic settings. A directory containing some force files, a parser
warning, or a final energy is not a valid force-constant dataset. For MLFF
training, record whether the energy is the zero-smearing extrapolated value,
the stress unit conversion, the source file (`vasprun.xml` versus `vaspout.h5`),
and the exact parser release.

Use a missing force, malformed XML, unexpected atom count, or unexplained force
drift as a blocking data-integrity failure. Do not silently replace a missing
displacement with a relaxed structure or mix force sets from different
POTCAR/ENCUT/k-point protocols.

Source: Phonopy VASP interface at the pinned commit above.

Boundary: this is a parser/data-quality guide; it does not generate force sets,
run Phonopy or VASP, or distribute executable or pseudopotential data.
