# GW, BSE, NMR, and XAS

These methods amplify ground-state and convergence assumptions. Treat each setting as a staged workflow rather than a single tag recipe.

## GW and hybrid bands

- Establish a compatible ground-state functional, spin/SOC setup, k mesh, and wavefunction/charge provenance first.
- Converge empty states, response cutoffs, frequency treatment, k sampling, and any screening truncation against the target quasiparticle quantity.
- Ordinary-DFT fixed-density `ICHARG=11` recipes do not transfer to hybrid band structures. Follow the current official hybrid workflow and record why a restart is compatible.

## BSE and dielectric response

- Declare the GW starting point, valence/conduction windows, screening and kernel settings, polarization/q-point choices, and broadening.
- Separate a tutorial/example setting from a validated spectrum. Return the input provenance and convergence of the reported peak or onset.

## NMR and XAS

- Define the experimental observable and reference convention (chemical shielding, shift, edge, polarization, core level, or spectrum).
- Record PAW/core treatment, SOC, spin, k points, empty states, broadening, and any alignment or correction. Check the relevant official page and paper for version-specific tags.
- Do not infer an experimental assignment from a visually similar spectrum without uncertainty and reference evidence.

## Evidence rule

For response calculations, cite the exact official tag pages and the method paper or validated case. Report unresolved convergence axes explicitly; a visually complete output is not a converged observable.
