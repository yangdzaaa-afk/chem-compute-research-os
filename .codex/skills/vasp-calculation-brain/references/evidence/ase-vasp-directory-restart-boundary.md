---
title: ASE VASP directory, command, and restart semantics
source_type: maintainer_project
status: maintainer_implementation_evidence
workflow: input_audit provenance output_assessment restart
versions: ASE VASP calculator snapshot 7567b5de; inspect installed ASE release
applicability: calculator-backed runs, restart directories, stdout capture, and output provenance
source_id: ase-vasp-directory-restart-boundary
url: https://github.com/ase/ase/blob/7567b5de/ase/calculators/vasp/vasp.py
---

The ASE VASP calculator treats `directory`, `label`, and `restart` as separate
pieces of state. `restart=True` loads from the calculator's working directory,
while a string restart label can point to another stored calculation. The
`command` is resolved from an explicit argument or environment variables such
as `ASE_VASP_COMMAND`/`VASP_COMMAND`, and `txt` controls where the VASP stdout
stream is written. A result parsed from one directory is therefore not
identified by a structure alone.

For an auditable stage, retain the absolute working directory, label, restart
source, resolved command string as supplied by the executor, stdout filename,
input hashes, and the exact output files read by the parser. Check that the
restart directory contains the intended `CONTCAR`, `WAVECAR`, `CHGCAR`, and
metadata before interpreting a continuation as a continuation of the intended
parent.

A common negative case is a successful run in a stale or unexpected directory:
the calculator returns an energy, but the output belongs to an older structure,
different POTCAR family, or different input set. The minimal test is a
directory-level identity check followed by POSCAR/CONTCAR and INCAR/KPOINTS
comparison; a scalar energy or Python object is insufficient.

The ASE interface documents execution and file-location semantics. It does not
establish that a chosen VASP protocol is scientifically valid, and environment
variable resolution is executor-specific.

Boundary: this card does not execute ASE or VASP, inspect a user's cluster, or
provide a VASP command, license, binary, or POTCAR.
