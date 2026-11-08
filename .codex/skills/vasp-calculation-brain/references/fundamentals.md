# VASP fundamentals and baseline calculation contracts

This reference is the default entry point for ordinary VASP questions. It
prevents advanced workflow cards from swallowing basic input, convergence, and
result-assessment tasks.

## Input audit before any run

Check the four executable inputs as one contract:

| File | Minimum audit |
|---|---|
| `POSCAR` | species order, counts, cell volume, coordinate mode, selective dynamics, charge/geometry assumptions |
| `POTCAR` | local `TITEL`, species order, `ENMAX`/`ENMIN`, PAW family and functional metadata; never copy its content into the skill |
| `INCAR` | tags that define functional, spin, U/J, SOC, smearing, cutoff, relaxation/MD/response mode, and restart behavior |
| `KPOINTS` | mesh versus band path, shifts, density, dimensionality, and whether it is used for integration or plotting |

Record file hashes and the exact VASP version. A clean syntax check is not a
physical validation. `CONTCAR`, `CHGCAR`, and `WAVECAR` are conditional inputs;
check their provenance before reuse.

## Baseline route selection

- **Structure and energy:** validate inputs → relax with declared cell/atom
  constraints → independent static calculation when a comparable energy is
  needed.
- **Electronic convergence:** identify the target quantity → test `EDIFF`,
  mixing, `NELM`, smearing, cutoff, and k points while holding the model fixed.
- **Static energy:** define whether the reported value is `TOTEN`, energy
  without entropy, or extrapolated zero-smearing energy; use the same convention
  for every state in a comparison.
- **Bands/DOS:** converge the self-consistent density first, then use the
  appropriate non-self-consistent path or mesh. A band path is not a k mesh for
  Brillouin-zone integration.
- **Hybrid bands:** follow the hybrid-specific restart and path workflow. Do not
  transfer an ordinary-DFT `ICHARG=11` recipe to HSE/PBE0 without version and
  provenance checks.

## Electronic settings and smearing

`ISMEAR` and `SIGMA` are coupled to metallicity, forces, phonons, DOS, and the
reported energy definition. For a metal, keep `TOTEN`, entropy `T*S`, and the
energy without entropy visible in the evidence. For an insulator, compare the
chosen smearing against a small-smearing or tetrahedron reference where the
observable requires it. Do not call a smearing choice converged merely because
SCF iterations finish.

For force or phonon work, the electronic residual must be tighter than the
force/frequency resolution being claimed. For a free-energy comparison, report
the smearing convention separately from vibrational, configurational, solvation,
or standard-state terms.

## Relaxation and static acceptance

State `IBRION`, `ISIF`, `NSW`, `EDIFFG`, cell constraints, and whether the final
structure is an endpoint, saddle, or metastable state. `EDIFFG < 0` is a force
criterion; `EDIFFG > 0` is an energy-change criterion. Reaching `NSW` or writing
`CONTCAR` is not proof of relaxation.

For a static energy, return the parent structure hash, electronic convergence,
effective settings from `OUTCAR`, energy columns, smearing/entropy terms, and
all comparison invariants. A relaxed energy and a static energy are different
observables when the relaxation and static settings differ.

## Minimum result contract

Every calculation assessment must separate:

1. **Execution:** process/file completeness and external execution report.
2. **Numerical:** electronic/ionic convergence and target-quantity stability.
3. **Physical:** model adequacy, phase/magnetic basin, finite-size or boundary
   effects, and whether the observable is justified.

The minimum handoff includes VASP version/build, input hashes, interpreted
settings, target observable and tolerance, raw values, warnings, convergence
markers, and unresolved unknowns. A final number without this provenance is
`conditional`, not validated.

## Official references

- [POSCAR](https://vasp.at/wiki/POSCAR), [INCAR](https://vasp.at/wiki/INCAR),
  [KPOINTS](https://vasp.at/wiki/KPOINTS), [POTCAR](https://vasp.at/wiki/POTCAR)
- [ENCUT](https://vasp.at/wiki/ENCUT), [EDIFF](https://vasp.at/wiki/EDIFF),
  [EDIFFG](https://vasp.at/wiki/EDIFFG), [ISMEAR](https://vasp.at/wiki/ISMEAR)
- [Electronic minimization](https://vasp.at/wiki/Electronic_minimization),
  [Troubleshooting electronic convergence](https://vasp.at/wiki/Troubleshooting_electronic_convergence),
  [Structure optimization](https://vasp.at/wiki/Structure_optimization)
