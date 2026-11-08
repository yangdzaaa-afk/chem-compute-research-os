---
title: VASP 2026 Known Issues: constrained occupations, GW and field workflows
source_type: official_guideline
status: version_specific_official_issue_digest
workflow: constrained_occupation delta_scf gw polarization rpa
versions: VASP 5.4.1–6.6.x; exact issue ranges listed below
applicability: FERWE/FERDO state identity, GW band parallelization, RPA+U forces, EFIELD symmetry
source_id: vasp-known-issues-2026-constrained-gw
url: https://vasp.at/wiki/Known_issues
---

## Evidence and gates

- **KnownIssue60 (Issue 60) (fixed in 6.6.0):** `ISMEAR=-2` with `FERWE`/`FERDO` may not preserve state order between ionic steps even when `LDIAG=.FALSE.`. Validate state identity at every ionic step in older delta-SCF workflows.
- **KnownIssue58 (Issue 58) (fixed in 6.4.0):** VASP 6.2.1–6.3.x mishandled fixed occupations between ionic steps and MD.
- **KnownIssue59 (Issue 59) (fixed in 6.6.0):** GW does not support band parallelization through `NPAR`/`NCORE`; older single-k-point runs could continue with wrong results, crash, or hang.
- **KnownIssue67 (Issue 67) (fixed in 6.6.0):** `LDAU` plus `LRPAFORCE=.TRUE.` had RPA-force double counting in older releases.
- **KnownIssue50 (Issue 50) (fixed in 6.6.0):** older `EFIELD` routes could retain inversion symmetry and suppress the induced dipole; `ISYM=0` was the listed workaround.

## Required evidence

Record exact version, `ISMEAR`, `FERWE`, `FERDO`, `LDIAG`, ionic-step/state labels, `NPAR`, `NCORE`, k-point count, `LDAU`, `LRPAFORCE`, `EFIELD`, `IDIPOL`, and `ISYM`. Compare state occupations and target observables against a fixed release or a deliberately simplified reference before reporting a physical result.

## Boundary

A workaround that restores a run does not prove state identity or force correctness. Keep raw and corrected/alternate results together and mark older data as version-sensitive.

Source: https://vasp.at/wiki/Known_issues ; https://vasp.at/wiki/Changelog
