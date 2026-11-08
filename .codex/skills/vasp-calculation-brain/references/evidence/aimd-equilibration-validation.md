---
title: AIMD equilibration, timestep, and short-NVE validation
source_type: official_guideline
status: official_guideline
workflow: aimd advanced_md
versions: VASP 6.x; verify tags against the installed version
applicability: finite-temperature molecular dynamics and trajectory sampling
source_id: vasp-aimd-equilibration
url: https://vasp.at/wiki/Molecular-dynamics_calculations
---

The VASP MD guidance treats ensemble selection, equilibration, timestep, and sampling as separate scientific decisions. A trajectory that reaches the requested `NSW` is not automatically equilibrated or statistically useful. Inspect temperature, energy, volume/pressure where relevant, structural observables, and conserved quantities appropriate to the ensemble; discard or label the equilibration segment before estimating averages.

Use a short NVE segment after equilibration to test whether the timestep and force accuracy are adequate. If energy drift is material, reduce `POTIM`, tighten the electronic/force settings, or revisit the ensemble and thermostat choices before collecting production data. For diffusion, phase transitions, or spectra, check cell size, trajectory length, independent segments, and autocorrelation rather than reporting a single snapshot.

For MLFF or external force fields, validate held-out forces/energies and the sampled configuration domain before treating the long trajectory as equivalent to direct DFT MD. Keep the DFT reference settings, temperature protocol, restart provenance, and analysis window with the result.

Source: https://vasp.at/wiki/Molecular-dynamics_calculations ; https://vasp.at/wiki/MD_runs

Boundary: analysis and planning only; the external executor owns trajectory generation.
