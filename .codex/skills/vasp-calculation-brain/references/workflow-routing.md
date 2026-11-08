# Workflow routing

Use this card to choose the smallest defensible workflow. A workflow name is not evidence that its prerequisites were met.

## TaskSpec questions

Ask only questions that can change the method or acceptance test:

- What observable is needed: geometry, relative energy, band gap, DOS, magnetic moment, barrier, frequency, finite-temperature behavior, response function, or a trained potential?
- What is the comparison set and what must remain invariant?
- What are composition, structure source, dimensionality, charge, cell constraints, defects/adsorbates, and expected spin states?
- Which VASP version, PAW family, `ENMAX`, functional, dispersion, U/J, SOC, and restart files are available?
- What accuracy target, uncertainty tolerance, and external execution budget apply?

Represent an unknown that can change the decision as `blocking_unknown`, not as a guessed default.

## Routing table

| Observable | Primary route | Required prerequisites |
|---|---|---|
| relaxed structure and energy | relax -> independent static | validated structure, species/POTCAR metadata, constraints, convergence targets |
| numerical sensitivity | one-variable-at-a-time or declared factorial test | fixed comparison invariants, target quantity and tolerance |
| bands/DOS | SCF -> non-SCF path/DOS | converged charge density, k path/mesh, smearing and spin/U/SOC provenance |
| magnetic ground state | multi-start spin/U/SOC comparison | oxidation guesses, magnetic order hypotheses, same structural and numerical settings |
| surface/adsorption | slab convergence -> relax -> static -> reference energies | slab/vacuum/fixed-layer choices, dipole direction, matched references |
| point defect | bulk reference -> supercell and charge states -> structural search -> corrections | chemical potentials, charge/magnetic states, finite-size correction plan |
| transition state | endpoint relax -> path generation -> NEB -> saddle verification | stable endpoints, atom mapping, fixed cell policy, image evidence |
| phonons | tight relaxation -> DFPT or finite displacement | force convergence, supercell/k mesh/displacement, symmetry policy |
| AIMD | equilibrate -> production -> trajectory checks | ensemble, temperature, `POTIM`, `NSW`, sampling question and drift criteria |
| GW/BSE/NMR/XAS | converged ground state -> response-specific stages | response target, empty-state/cutoff/k-point tests, restart provenance |
| MLFF | reference dataset design -> training -> holdout validation | configuration diversity, labels, split policy, extrapolation guard |
| transport/mobility | transport | tight relax -> dense uniform bands -> response inputs -> transport convergence | target-specific k mesh, wavefunction/deformation/dielectric provenance |
| excited defect state | excited_state_defect | ground state -> multiple state starts -> Delta-SCF/constrained stage -> state verification | occupation, spin, charge, state identity, version/build |
| DFT+U localized-state search | occupation_matrix_control | unconstrained reference -> multiple occupation/magnetic starts -> matched comparison | final occupations, local moments, metastability, patch boundary |

## Workflow DAG requirements

Each plan names ordered steps and dependencies. For every step include input files, proposed parameters, external execution request, returned evidence, acceptance rules, and stop conditions. Do not collapse a prerequisite into an unverified phrase such as “run a standard relaxation.”

## Comparison invariants

Unless the scientific question explicitly changes them, hold constant:

`POTCAR` family and order, functional, dispersion, `ENCUT`, k-point generation, smearing, `EDIFF`, charge, spin treatment, U/J, SOC, cell convention, and reference energies. If an invariant must change, say why and mark the comparison as conditional.

## Evidence budget

At runtime retrieve the exact tag/error first, then one workflow card, then at most the few case records needed for a decision. Keep returned evidence bounded and cite the source record rather than pasting full pages.
