---
title: Finite-temperature phonon spectra from MD
source_type: official_guideline
status: official_guideline
workflow: aimd phonon response
versions: VASP 6.x; verify vaspout.h5/py4vasp support
applicability: anharmonic and temperature-dependent phonon density of states
source_id: vasp-md-phonon-spectrum
url: https://vasp.at/wiki/Sampling_phonon_spectra_from_molecular-dynamics_simulations
---

The official workflow obtains a phonon spectrum from the power spectrum of the normalized velocity-autocorrelation function. This differs from harmonic force-constant interpolation: it can include anharmonic and temperature-dependent contributions, but its quality depends on equilibration, sampling interval, trajectory length, cell size, and frequency resolution.

The documented protocol first thermalizes in NVT, selects configurations spaced by their self-correlation time, and then samples velocities in separate NVE trajectories. A thermostat can distort the spectrum (the guide specifically discusses white noise from Langevin dynamics); do not equate any thermostatted trajectory with this protocol. Convergence must be demonstrated for the normalized velocity-autocorrelation function and for the resulting DOS, not only for the MD energy.

Derived review checks: record the ensemble, temperature schedule, discarded equilibration steps, time step, velocity output cadence, number of independent blocks, and frequency window. Peaks that move with trajectory length or block choice require a sampling-convergence investigation.

Source: https://vasp.at/wiki/Sampling_phonon_spectra_from_molecular-dynamics_simulations

Boundary: this card guides evidence requests and interpretation; it does not run MD or post-processing tools.
