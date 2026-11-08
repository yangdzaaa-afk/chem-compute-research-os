---
title: Custodian DENTET metallic smearing and Fermi-level case
source_type: maintainer_project
status: reported_guideline
workflow: electronic_settings convergence diagnostics
versions: VASP 5.x/6.x; metallicity and k mesh dependent
applicability: DENTET, Fermi-level resolution, k-point density, smearing and energy comparison
source_id: custodian-dentet-smearing-case
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
retrieved_at: 2026-10-25
tags: DENTET smearing ISMEAR SIGMA Fermi level k-points metal
---

# Real case: DENTET is a resolution warning, not a universal smearing recipe

The `custodian` handler recognizes `DENTET` as a warning that the Fermi level cannot be determined accurately. Its source contains branches that may increase k-point density or switch to Gaussian smearing in particular circumstances. These are triage actions, not a license to change `ISMEAR`/`SIGMA` blindly.

Record whether the system is metallic, semiconducting or near a gap; the k mesh, smearing, `SIGMA`, DOS/Fermi-level evidence and target observable. Test a denser mesh and a controlled smearing branch while preserving the comparison convention. For final energies, distinguish `TOTEN`, entropy, and extrapolated zero-smearing quantities. A run without a fatal error can still have a poorly resolved Fermi level and an invalid comparison.

Evidence class: maintainer-project implementation; reported guideline; `do_not_generalize=true`.
