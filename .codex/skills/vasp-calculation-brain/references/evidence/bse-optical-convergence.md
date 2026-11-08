---
title: BSE optical convergence gate
source_type: official_guideline
status: official_guideline
workflow: response gw bse optics
versions: VASP 6.x
applicability: excitonic absorption and dielectric spectra
source_id: bse-optical-convergence
url: https://vasp.at/tutorials/latest/bse/part1/
tags: BSE GW NBANDS k-points frequency grid dielectric optical absorption exciton
---

## Transferable decision rules

- Treat BSE as a response workflow, not a band-gap post-processing shortcut.
  Establish a converged ground state and the preceding quasiparticle or model
  dielectric stage before interpreting an excitonic spectrum.
- Converge the observable itself with respect to k-point sampling, the number
  of valence/conduction states, frequency grid, broadening, and the chosen
  local-field treatment. The tutorial explicitly warns that states, k points,
  and frequency points require thorough checks.
- Preserve the polarization direction, q vector, spin/SOC choices, and the
  exact input/output provenance. A visually smooth spectrum can still be
  under-converged near an exciton peak.
- Separate independent-particle, RPA, GW, model-BSE, and full BSE claims. A
  converged DFT gap does not establish a converged optical onset.

## Required returned evidence

Return the VASP version, ground-state and quasiparticle provenance, k mesh,
valence/conduction band counts, frequency grid, broadening, q/polarization,
peak/onset changes across tests, and a stated spectral tolerance.

## Sources

- VASP Wiki: https://vasp.at/wiki/Bethe-Salpeter-equations_calculations
- VASP tutorial: https://vasp.at/tutorials/latest/bse/part1/
- VASP Wiki: https://vasp.at/wiki/Improving_the_dielectric_function

