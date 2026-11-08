---
title: VASP 2026 Known Issues: Wannier and response workflows
source_type: official_guideline
status: version_specific_official_issue_digest
workflow: wannier_crpa response bse tddft optics
versions: VASP 6.x; exact issue ranges listed below
applicability: Wannier interpolation, SCDM, BSE/TDHF GPU, TDDFT Gamma, meta-GGA optics
source_id: vasp-known-issues-2026-wannier-response
url: https://vasp.at/wiki/Known_issues
---

## Evidence and gates

- **KnownIssue106 (Issue 106) (open, first noticed 6.5.0):** `LSCDM=True` with the in-VASP `CUTOFF_TYPE` route applies the energy window twice. Treat the effective window as version-sensitive and compare selected subspaces against the intended window.
- **KnownIssue105 (Issue 105) (open, first noticed 6.2.0):** `KPOINTS_WAN` interpolation can be wrong for highly symmetric lattices because equally short lattice vectors are not all averaged. Compare interpolated bands with explicit ab-initio points and increase the path sampling before interpretation.
- **KnownIssue107 (Issue 107) (open, first noticed 6.2.0):** `LWRITE_WANPROJ=True` may abort parallel runs when all MPI ranks recreate `WANPROJ`; `LH5=True` is not affected by this specific I/O problem.
- **KnownIssue101 (Issue 101) (open, first noticed 5.4.4):** Gamma `ALGO=TIMEEV` truncates complex transition coefficients to the real part. Use a non-gammareal build for TDDFT propagation unless the exact release records a fix.
- **KnownIssue100 (Issue 100) (open, first noticed 6.6.0):** meta-GGA `LOPTICS` with noncollinear/SOC uses wrong optical matrix elements; `LPEAD=.TRUE.` avoids the affected path. Collinear calculations are outside this issue.
- **KnownIssue97 (Issue 97) (open, first noticed 6.6.0):** BSE/TDHF excitonic-wavefunction calculations may crash on GPU with an OpenACC fatal error. Validate on CPU or a fixed build before interpreting missing wavefunctions.

## Required evidence

Return the exact VASP version/build, executable flavor, `LSCDM`, `CUTOFF_TYPE`, `KPOINTS_WAN`, `LWRITE_WANPROJ`, `LH5`, `ALGO`, `LOPTICS`, `LPEAD`, `METAGGA`, SOC/noncollinear flags, and CPU/GPU backend. Keep an explicit ab-initio cross-check for interpolated bands and a CPU or alternate-build cross-check for response calculations.

## Boundary

These are official issue reports and workarounds, not universal causes. Do not silently replace a failed workflow with a workaround; report which issue matches, whether the release lists a fix, and what independent check was run.

Source: https://vasp.at/wiki/Known_issues
