---
title: Free-energy and thermochemistry route audit
source_type: official_guideline
status: conditional
workflow: free_energy phonon elastic aimd advanced_md
versions: VASP 6.x; Phonopy current documentation
applicability: harmonic, quasi-harmonic, and thermodynamic-integration comparisons
source_id: free-energy-thermochemistry
url: https://vasp.at/wiki/Thermodynamic_integration_calculations
tags: free energy thermochemistry QHA entropy zero point thermodynamic integration
---

## Evidence status

This card combines the VASP thermodynamic-integration guidance with the Phonopy
quasi-harmonic multi-volume workflow. It is a planning aid, not a replacement
for the exact VASP and Phonopy version documentation.

For method selection, electronic smearing conventions, reaction free-energy
cycles, and sampling acceptance gates, also read
[free-energy-method-selection.md](free-energy-method-selection.md).

## Transferable decision rules

- Choose the method from the observable. A 0 K total-energy difference is not a
  Helmholtz or Gibbs free-energy difference. Vibrational free energy requires a
  force-constant model; thermal expansion requires multiple volumes and a
  consistent equation-of-state/free-energy fit.
- For QHA, use the same functional, PAW family, cutoff, k mesh, and force
  tolerance at every volume. Record the volume grid, supercell/displacement,
  imaginary-mode handling, and fitting range. Do not fit through a volume where
  the phonon calculation is physically unstable without an explicit model.
- For thermodynamic integration, define the reference Hamiltonian, coupling
  coordinate, integration direction, temperature, equilibration, production
  blocks, and statistical uncertainty. Reversibility or forward/backward
  agreement is evidence for path quality; one short trajectory is not.
- Keep zero-point, vibrational entropy, configurational entropy, and electronic
  free-energy terms separate. Do not add an entropy correction to an energy from
  a different reference geometry or smearing convention.

## Required returned evidence

Return the target potential (E, F, or G), temperature/pressure convention,
volume or coupling grid, force and SCF provenance, phonon stability, block
statistics/autocorrelation, fit residuals, and uncertainty. Mark the result
`conditional` when anharmonicity, phase changes, or inadequate volume coverage
are unresolved.

## Sources

- VASP Wiki: https://vasp.at/wiki/Thermodynamic_integration_calculations
- VASP Wiki: https://vasp.at/wiki/Thermodynamic_integration
- Phonopy QHA: https://phonopy.github.io/phonopy/qha.html

