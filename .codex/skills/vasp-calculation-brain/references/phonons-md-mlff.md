# Phonons, AIMD, and MLFF

## Phonons

- For local/adsorbate-only frequencies read [evidence/partial-hessian-and-displacement-restart.md](evidence/partial-hessian-and-displacement-restart.md): partial-Hessian Cartesian masks and full-system mode counts differ; version-specific displacement checkpointing is distinct from WAVECAR reuse.

- For an explicit soft-mode decision tree, read [evidence/imaginary-phonon-diagnosis.md](evidence/imaginary-phonon-diagnosis.md). Do not reduce an imaginary-frequency report to “increase convergence” without checking the q point, eigenvector, force residual, direct/interpolated origin, and a recomputed post-relaxation spectrum.
- Tighten electronic and force convergence before interpreting frequencies. Declare DFPT versus finite displacement, supercell, displacement amplitude, k mesh, acoustic sum-rule policy, and symmetry handling.
- Return force snapshots, supercell and k-point provenance, frequencies/eigenvectors, and the size and character of every imaginary mode.
- Classify an imaginary mode: numerical noise, translational/rotational artifact, structural saddle, genuine soft mode, or unresolved. Do not delete it or call a structure stable from one run.
- Treat the acoustic sum rule as a physical constraint on force constants, not a repair for inaccurate forces, a bad structure, or a wrong supercell. For phonon dispersions, verify that the supercell samples the required interaction range and inspect current VASP known issues: low-symmetry or elongated supercells can yield incorrect Fourier interpolation away from commensurate q-points.
- Before diagnosing an apparent instability, record whether it occurs at a directly computed commensurate q-point or only after interpolation. A discrepancy between those points is a reason to audit supercell geometry and version-specific interpolation behavior, not to accept a smoothing or sum-rule correction as proof of stability.
- A harmonic phonon calculation cannot establish finite-temperature stability by itself. Forum/developer discussions and MD evidence are scope limits, not substitutes for a converged calculation.

## AIMD

- State ensemble, thermostat/barostat, target temperature, `POTIM`, `NSW`, initial equilibration, production length, and the sampling question.
- Check actual time step, temperature distribution, total-energy drift where meaningful, SCF failures, trajectory completeness, and whether the run reaches the intended sampling regime.
- `IBRION=0` and `POTIM` are scientific settings. Scheduler wall time is an external execution concern.

## Electron-phonon coupling

- Separate stochastic displacement sampling from perturbative ELPH. The former
  can estimate static band-gap renormalization and can combine with higher-level
  electronic methods, but it does not provide dynamical transport lifetimes.
  Perturbative ELPH is the route for transport coefficients and self-energies,
  with build/output support and HDF5 requirements that must be checked against
  the installed version.
- For Monte-Carlo sampling, `PHON_LMC`, `PHON_NSTRUCT`, `PHON_TLIST`, and
  `TEBEG` define the generated structures and temperatures. Converge the
  supercell and number of structures; a one-shot ZG configuration is a cheaper
  approximation, not an automatic replacement for sampling convergence.
- For perturbative calculations, converge the phonon q mesh, electronic k mesh,
  bands and self-energy settings. Magnetic and polar systems require additional
  version and long-range-coupling checks; do not reuse an affected `ISPIN=2`
  result without checking the exact Known issues record.

## MLFF

- Define the configuration domain, labels and reference method, train/validation/test split, uncertainty or extrapolation indicator, and failure response before training.
- Sample diverse structures, defects, volumes, strains, temperatures, and magnetic states when they can occur in deployment. Do not equate low training loss with transferability.
- Return held-out force/energy/stress metrics and examples of extrapolation. The skill may design a dataset and assessment; it does not run a training service or hide out-of-domain predictions.
- For GRACE models, verify that the installed executable is a VASPml build with GRACE support and record the model-generation package version. The official version matrix records a tensorpotential compatibility issue in VASP 6.6.0 and a fix in 6.6.1; do not infer compatibility from the VASP version string alone.
