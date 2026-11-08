---
title: Reviewed VASP molecular-dynamics setup and validation
source_type: official
status: official_guideline
workflow: aimd
versions: verify installed VASP version and thermostat build support
applicability: AIMD, NVT/NVE/NpT/NpH, trajectory continuation
url: https://vasp.at/wiki/Molecular-dynamics_calculations
---

The official VASP MD guidance requires a stable and sufficiently large starting cell, an explicit ensemble and cell-dynamics choice, a timestep that resolves the fastest motion, and a short test trajectory before a long run. For ordinary thermal MD, symmetry is generally disabled with `ISYM=0`; randomized initial velocities should use `RANDOM_SEED` when reproducibility matters. Check temperature, energy, forces, stress, SCF convergence, and geometry in bounded output summaries. Equilibration and production are separate stages, and a short trajectory is not thermodynamic sampling evidence.

When continuing a trajectory, preserve positions and velocities from the restart and record the thermostat, `MDALGO`, `ISIF`, `POTIM`, `NSW`, temperature schedule, output stride, and VASP build features. The ensemble determines which cell degrees of freedom can fluctuate; a fixed-cell ensemble cannot repair an incorrect density or volume.

Source: https://vasp.at/wiki/Molecular-dynamics_calculations
