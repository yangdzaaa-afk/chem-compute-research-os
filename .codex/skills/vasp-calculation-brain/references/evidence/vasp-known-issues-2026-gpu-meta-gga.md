---
title: VASP 2026 Known Issues: GPU, meta-GGA, MLFF and stress
source_type: official_guideline
status: version_specific_official_issue_digest
workflow: gpu meta_gga mlff hybrid bse relaxation elastic
versions: VASP 6.x; exact issue ranges listed below
applicability: OpenACC, OpenMP target, Nvidia/AMD GPU, GRACE, meta-GGA forces, vdW stress
source_id: vasp-known-issues-2026-gpu-meta-gga
url: https://vasp.at/wiki/Known_issues
---

## Evidence and gates

- **KnownIssue103 (Issue 103) (open, first noticed 6.4.3):** `LNOAUGXC=.TRUE.` with `ISPIN=2` and uneven FFT-grid division can give wrong potentials, energies and forces. Compare an even-grid or `LNOAUGXC=.FALSE.` calculation.
- **KnownIssue102 (Issue 102) (open, first noticed 6.6.1):** mixed-stochastic deterministic compression can fail in Cholesky orthonormalization because the compression matrix is passed with the wrong stride. Retain an uncompressed cross-check for `MSDGW_F/MSDGW_NXI` runs.
- **KnownIssue99 (Issue 99) (open, first noticed 6.6.0):** hybrid `ALGO=Normal/DAV` can randomly crash on Nvidia GPUs; the listed workarounds are `ALGO=Damped` or disabling asynchronous execution.
- **KnownIssue97 (Issue 97) (open, first noticed 6.6.0):** GPU BSE/TDHF excitonic wavefunction calculation can hit an OpenACC fatal error.
- **KnownIssue96 (Issue 96) (open, first noticed 6.6.0):** AMD GPU OpenMP-target with Cray and `LUSE_VDW=.TRUE.` can produce wrong stress; compare `OMP_TARGET_OFFLOAD=DISABLED` or CPU.
- **KnownIssue95 (Issue 95) (fixed in 6.6.1):** GRACE models made with `tensorpotential>=0.5.8` are incompatible with VASP 6.6.0 VASPml.
- **KnownIssue94 (Issue 94) (fixed in 6.6.1):** spin-polarized meta-GGA forces are wrong in 6.6.0.
- **KnownIssue93 (Issue 93) (fixed in 6.6.1):** GPU/OpenACC `LCALCEPS` Born charges are wrong in older releases; `LEPSILON` and the dielectric tensor are outside this specific issue.

## Required evidence

Return executable flavor, compiler/offload backend, GPU model, asynchronous settings, `ISPIN`, meta-GGA/VDW/MLFF tags, tensorpotential model version, and a CPU or alternate-backend comparison for every affected observable. A successful GPU exit is not evidence that the stress, force, Born charge, or excitonic wavefunction is correct.

Source: https://vasp.at/wiki/Known_issues ; https://vasp.at/wiki/Changelog
