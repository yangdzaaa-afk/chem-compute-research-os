# Diagnostics and practical pitfalls

## Three independent statuses

- `execution`: process/file state, exit code, missing files, and external tool report.
- `numerical`: electronic/ionic convergence and target-quantity stability supported by parsed evidence.
- `physical`: model adequacy, magnetic basin, structure stability, finite-size effects, and whether the target observable is justified.

Never collapse these into one “passed” flag.

## High-signal checks

- `NELM` reached, repeated `DAV/RMM` oscillation, or missing “reached required accuracy”: numerical warning. Inspect mixing, smearing, charge/spin initialization, symmetry, and model before changing unrelated tags.
- `NSW` reached: inspect forces/energy change and whether the structure is a minimum; do not call it relaxed solely from a final `CONTCAR`.
- `EDIFFG` and force units: verify the interpreted criterion in `OUTCAR`; a positive value is not a force threshold.
- `STOPCAR`, truncated `OUTCAR`, missing `OSZICAR`, or incomplete XML: execution/data warning even if a final energy is visible.
- Energy comparisons: check identical functional, POTCAR family/order, `ENCUT`, k mesh, smearing, charge, spin/U/SOC, cell and reference state.
- Imaginary phonons: preserve mode vectors and test numerical, symmetry, structural, and finite-temperature explanations.
- Restart files: compare provenance before using `WAVECAR`/`CHGCAR`; mismatched files can create a plausible but invalid continuation.

## Case evidence policy

- Kitchin-style iteration counting is a diagnostic signal: reaching a limit may mean the run is not converged.
- Rosen-group and other research-group tips are author observations. Preserve conditions such as pre-relaxation, slab cell constraints, magnetic starts, and final static energies; do not turn example values into defaults.
- A VASP forum reply can be authoritative about a developer's stated scope, but a user-reported workaround remains unconfirmed unless independently controlled.
- Defect and phonon packages provide useful methods and parsers; their presence does not prove a user's calculation is converged.

## Minimal repair policy

Propose the smallest evidence-backed change, state what variable it tests, and request a fresh bounded summary. Do not silently edit files or implement automatic retries outside an authorized bounded recovery scope (see execution-authorization.md).

## Live SCF review before an ionic step exists

At each monitoring checkpoint, review a bounded sequence from the current SCF: electronic iteration count, energy changes, orbital residual and charge residual when available, together with elapsed time, warnings and prior observations. `observe_vasp.py --outcar ... --oszicar ...` exposes numeric OSZICAR electronic records even before the first ionic summary. Its `current_cycle_recent` separates the last observed cycle; missing residuals and unparsed electronic lines remain explicit. This is evidence extraction, not an automatic stability classifier. Final-cycle convergence still requires the actual OUTCAR stopping evidence.

Random-start energies can change greatly at first. Persistent growth or repeated large oscillations in energy/residuals, exploding correction terms, or repeated failure to reduce them requires diagnosis; do not label it routine solely because it is the first SCF. Judge trends with the model size, initialization, algorithm and prior behavior; no universal energy or residual cutoff is imposed here. If the available tail cannot distinguish transient startup from sustained instability, retain that uncertainty and inspect a longer bounded history.

A meaningful numerical concern warrants a user update even while Slurm says `RUNNING` and a quiet heartbeat is active. Record the evidence, hypothesis and next diagnostic step. Notification does not itself authorize cancellation, input changes or another attempt; apply the existing stop/recovery scope. An input discrepancy or a reported workaround is not a demonstrated root cause.

# Expanded evidence boundaries (2026-10-14)

- `EDWAV`, `EDDDAV`, and `ZPOTRF` reports from ShakeNBreak are conditional
  diagnostics. Preserve the original output, identify whether the failure is
  electronic, geometric, or ionic, and test one changed variable at a time.
- In a defect relaxation that is progressing but slow, an ionic-step or energy
  stopping rule is not equivalent to force convergence. Require force and state
  evidence before accepting the structure.
- For Bader analysis, inspect the density grid and valence/all-electron
  reference before interpreting atomic charges. Grid sensitivity or missing
  core charge can dominate apparent chemical trends.
- For transport, a dense mesh and wavefunction output are observable-specific
  requirements. Total-energy convergence is not a transport-convergence test.
- For Delta-SCF and DFT+U occupation searches, verify the electronic state by
  occupations, moments, and spin density; final energy alone is insufficient.


## Ionic force-history and wall-time gates

At each check after the first ionic step, pass the active max-force history to `scripts/review_runtime.py forces --target <EDIFFG magnitude>`. `pause_and_diagnose` (large-swing up/down reversals without net progress, or a spike that persists two or more steps) is reported immediately: identify the max-force atom per step, recheck starting contacts with `scripts/check_geometry.py`, and review `IBRION`/`POTIM` before buying more time. `FORCE_FAR_FROM_TARGET` usually points to the starting geometry, not the wall time.

When a numerically healthy run is only short of time, size the continuation with `scripts/review_runtime.py walltime --continuing <previous OUTCAR> --expected-ionic-steps <TOTAL>` and propose one bounded continuation at no less than the recommended limit, or submit it when an existing bounded recovery authorization covers the attempt and resources. Count physical cores, not SMT logical CPUs. Pausing silently is not the default response to a timeout; exceeding the user's resource limits needs their decision.
