---
title: quacc effective VASP input precedence and automatic mutation boundary
source_type: maintainer_project
status: maintainer_implementation_evidence
workflow: input_audit provenance relax_static convergence surface_adsorption
versions: quacc snapshot 5352bfe7; ASE/VASP interfaces and settings are version-scoped
applicability: generated VASP inputs, presets, k-point overrides, magnetic moments, dipole helpers, and Custodian-backed runs
source_id: quacc-effective-input-precedence
url: https://github.com/Quantum-Accelerators/quacc/blob/5352bfe7e2221c3018db4f476f4f63d3ac2331c2/src/quacc/calculators/vasp/vasp.py
---

The quacc VASP calculator is evidence that an input requested by a user is not
necessarily the input VASP receives. A preset is loaded first, user keyword
arguments are merged over it, selected k-point handling can remove preset
values, automatic dipole settings can add or replace tags, magnetic moments
can be copied from the structure, and an INCAR co-pilot can add or overwrite
flags according to its mode. If Custodian is enabled, error handlers may then
mutate the files again during recovery.

Use this as a provenance gate. For every generated stage, preserve the preset
identity and revision, user overrides, effective INCAR/KPOINTS/POSCAR after
all preprocessing, the magnetic-moment source, automatic dipole decisions,
the co-pilot mode, and the post-run Custodian action history. The requested
Python arguments alone are not sufficient evidence of the calculation
protocol.

The smallest discriminating check is to compare the final files in the actual
run directory with the intended recipe and to record a before/after diff for
each recovery attempt. Reuse of a result or comparison of energies is blocked
when a hidden preset, automatic correction, or recovery mutation changes
functional, POTCAR family, k-point policy, charge, spin, symmetry, or ionic
settings.

Do not infer that quacc's co-pilot or Custodian choices are scientifically
appropriate for every workflow. Automatic recovery can make a job finish while
changing the method, and a successful parser result does not prove that the
effective input matched the requested method.

Source: quacc VASP calculator implementation at the pinned commit above.

Boundary: this card documents input/provenance semantics only; it does not run
quacc, Custodian, ASE, VASP, or a scheduler and does not include VASP or
POTCAR files.
