---
title: Custodian EDWAV gradient-not-orthogonal build boundary case
source_type: maintainer_project
status: reported_guideline
workflow: convergence diagnostics restart meta_gga
versions: VASP 5.x/6.x; exact build and CPU backend required
applicability: EDWAV internal gradient not orthogonal, ALGO, AMD CPU, meta-GGA restart
source_id: custodian-edwav-build-boundary
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
retrieved_at: 2026-10-25
tags: EDWAV gradient not orthogonal ALGO NBANDS Intel AMD GNU AOCC TAUCAR meta-GGA
---

# Real case: EDWAV is not one universal INCAR problem

## Reported context

The Materials Project `custodian` VASP handler treats `EDWAV: internal error, the gradient is not orthogonal` as a diagnostic branch. Its source comments cite two distinct observations: VASP staff associated one branch with an Intel-compiled executable running on AMD CPUs, while a separate meta-GGA restart branch can involve restarting from `CHGCAR` without a compatible `TAUCAR` or with too few bands. This is maintainer code and linked forum guidance, not a proof that either cause applies to every EDWAV event.

## Observable and competing hypotheses

- `H1`: executable/CPU backend interaction; the same input behaves differently with a GNU or AOCC build on the same hardware.
- `H2`: meta-GGA restart provenance is incomplete, especially a `CHGCAR` restart without the required kinetic-energy-density information.
- `H3`: subspace dimension is marginal; increasing `NBANDS` changes the failure boundary.
- `H4`: a different electronic algorithm (`ALGO`) changes the numerical path but does not identify the physical cause.

## Minimal discriminating checks

1. Preserve the original `INCAR`, `OUTCAR`, `CHGCAR`, `TAUCAR`, `WAVECAR`, executable flavor, compiler, CPU model, and exact VASP revision.
2. Check whether the error is simultaneous with an `algo_tet` warning; the handler uses a different branch in that case.
3. For meta-GGA, verify that the restart artifacts match the functional and that the effective `NBANDS` is recorded.
4. If possible, repeat a short matched test with the same files on a known-compatible build/backend. This is a build comparison, not a license or scheduler action.
5. Only after provenance is complete, test one controlled `ALGO` or `NBANDS` change.

## Reported workaround and boundary

The handler first leaves `ALGO=All/Damped`, then may try a one-time increase in `NBANDS`; its source warning also records the Intel-on-AMD and missing-`TAUCAR` observations. Treat these as scoped reported workarounds. A successful continuation does not prove the original build or restart was scientifically equivalent. Do not delete restart files or silently change the functional and then compare energies.

## Evidence class

`maintainer_project` plus linked maintainer/forum observations; `reported_guideline`; `do_not_generalize=true`. The skill must request exact build and restart metadata before selecting a repair path.
