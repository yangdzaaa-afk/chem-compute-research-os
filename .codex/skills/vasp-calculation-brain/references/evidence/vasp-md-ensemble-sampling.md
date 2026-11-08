---
title: VASP MD ensemble and sampling audit
source_type: official_guideline
status: official_guideline
workflow: aimd advanced_md mlff phonon
versions: VASP 6.x
applicability: NVE, NVT, NpT/NpH, restart, and finite-temperature sampling
source_id: vasp-md-ensemble-sampling
url: https://vasp.at/wiki/Molecular-dynamics_calculations
tags: AIMD MDALGO POTIM NSW TEBEG TEEND ISIF ISYM equilibration NVE NVT NpT restart
---

## Transferable decision rules

- Select the ensemble from the observable. Fixed-cell NVT is a reasonable
  equilibration start; NVE is the validation route for energy drift and
  dynamical observables; NpT/NpH is only appropriate when cell fluctuations
  are part of the physical question.
- `IBRION=0`, `POTIM`, `NSW`, `MDALGO`, `TEBEG/TEEND`, `ISIF`, and `ISYM` are a
  coupled set. A thermostat label alone does not identify the sampled ensemble.
- Choose `POTIM` from the fastest motion and retest if SCF behavior, energy
  drift, or geometry becomes erratic. For a restart, copy `CONTCAR` to
  `POSCAR` and preserve velocities or record the random seed.
- Separate equilibration from production. A trajectory that reaches the target
  temperature is not automatically statistically independent; report block
  lengths, autocorrelation or effective sample size when estimating averages.
- Variable-cell runs require monitoring of volume, shape, stress, and Pulay
  effects. Constrain the cell when the physical model requires it; a collapsing
  box is a model failure, not a thermostat success.

## Required returned evidence

Return ensemble and thermostat, cell degrees of freedom, timestep, target and
observed temperature, equilibration/production windows, SCF failures, energy
drift where meaningful, trajectory completeness, and the sampling uncertainty.

## Source

- VASP Wiki: https://vasp.at/wiki/Molecular-dynamics_calculations

