---
title: VASP 2026 Known Issues: restarts, parallel boundaries and truncated kernels
source_type: official_guideline
status: version_specific_official_issue_digest
workflow: convergence parallel kernel_truncation charged_system surface neb libmbd restart
versions: VASP 6.x; exact issue ranges listed below
applicability: ALGO restarts, KPAR deadlocks, libMBD, KERNEL_TRUNCATION stress and geometry
source_id: vasp-known-issues-2026-boundaries
url: https://vasp.at/wiki/Known_issues
---

## Evidence and gates

- **KnownIssue111 (Issue 111) (open, first noticed 6.1.0):** random-wavefunction `ALGO=All` can fail at the first conjugate-gradient step with `rot.F`/`EDWAV` orthogonality errors. The official workaround is Normal ground-state convergence followed by an `ALGO=All` restart from WAVECAR.
- **KnownIssue66 (Issue 66) (partially fixed in 6.6.0):** `KPAR>1` can rarely make inconsistent SCF break decisions and deadlock. Keep a KPAR=1 reproduction for unexplained hangs.
- **KnownIssue74 (Issue 74) (open, first noticed 6.4.3):** NEB with libMBD compiled with ScaLAPACK/MPI does not run properly and can produce wrong results.
- **KnownIssue91 (Issue 91) (open, first noticed 6.4.3):** libMBD can receive the default KSPACING=0.5 mesh instead of the requested mesh.
- **KnownIssue40 (Issue 40) (open):** truncated-kernel stress is not implemented; do not drive cell relaxation from it without an exact official update.
- **KnownIssue32 (Issue 32) (scope limit):** 2D Coulomb truncation requires the normal lattice vector to be at least twice the material thickness.

## Required evidence

Return exact release, restart provenance, `ALGO`, `ISTART`, `WAVECAR`, `KPAR`, libMBD build/linkage, effective k mesh, `KERNEL_TRUNCATION`, `LTRUNCATE`, `IDIMENSIONALITY`, cell thickness and normal lattice vector. Separate process failure, parallel deadlock, and physical invalidity in the diagnosis.

Source: https://vasp.at/wiki/Known_issues
