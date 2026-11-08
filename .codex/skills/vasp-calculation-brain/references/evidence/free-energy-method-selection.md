---
title: Free-energy method selection and acceptance gates
source_type: official_guideline_plus_maintainer_documentation
status: conditional
workflow: free_energy thermochemistry qha phonon aimd advanced_md adsorption defect
versions: VASP 6.x; Phonopy current documentation
applicability: harmonic vibrational corrections, QHA, thermodynamic integration, MD and reaction free energies
source_id: vasp-free-energy-method-selection
url: https://vasp.at/wiki/Thermodynamic_integration_calculations
tags: free energy Helmholtz Gibbs vibrational entropy zero point QHA thermodynamic integration TI AIMD smearing electronic free energy
---

## Select the potential before selecting tags

State whether the target is an electronic total-energy difference, Helmholtz
free energy `F(T,V)`, Gibbs free energy `G(T,p)`, a chemical potential, a
reaction/adsorption free-energy difference, or a free-energy profile. A relaxed
0 K `TOTEN`/`energy(sigma->0)` comparison is not a finite-temperature free
energy. Keep electronic, vibrational, configurational, solvation, field, and
standard-state terms separate so that a correction is not counted twice.

## Method matrix

| Target | Defensible first route | Required evidence | Main failure boundary |
|---|---|---|---|
| Harmonic ZPE or vibrational `F_vib(T)` | phonons/force constants + harmonic thermodynamics | stable modes, q sampling, force convergence, mode count, units | unresolved imaginary modes, anharmonicity, poor acoustic treatment |
| Thermal expansion or phase stability | QHA over several volumes | fixed-volume structures, same electronic settings, volume grid, phonons, EOS/free-energy fit residuals | phase transitions, strong anharmonicity, unstable volumes, too-narrow grid |
| Anharmonic solid/liquid or adsorption correction | AIMD/TI or another explicit anharmonic method | ensemble, equilibration, production blocks, coupling path, autocorrelation and uncertainty | irreversible path, insufficient sampling, inconsistent reference Hamiltonian |
| Free-energy difference between two Hamiltonians | thermodynamic integration | reference free energy, `lambda` grid, reversible path, ensemble averages, forward/backward or overlap check | path hysteresis and hidden phase transitions |
| Surface/reaction free energy | explicit thermodynamic cycle | matched reference states, ZPE/entropy/solvation/field/standard-state terms | mixing gas/solution/vacuum conventions or double counting |

## Harmonic and QHA gates

For a harmonic crystal, the vibrational term is assembled from the phonon
frequencies, including zero-point and thermal occupation terms. Use a full q
mesh or a validated force-constant interpolation for a solid; Gamma-only modes
are not a bulk thermodynamic density of states. For molecules, handle the
translational/rotational zero modes with the chosen standard-state convention.

QHA uses a consistent set of electronic energies and phonons at several
volumes, commonly fitting `E_static(V) + F_phonon(V,T) + pV` and minimizing over
volume at each temperature. Re-relax internal coordinates at fixed volume when
the material requires it. Hold functional, PAW family/order, `ENCUT`, k mesh,
smearing policy, magnetic state, U/J, SOC, supercell, displacement and force
criteria fixed unless the change is documented. Do not silently fit through a
volume with a genuine unstable mode; either restrict the model domain or use a
separate anharmonic/phase-treatment route.

## Thermodynamic integration gates

For a coupling path `H_lambda = (1-lambda) H_0 + lambda H_1`, the free-energy
difference is the integral of `<partial H_lambda/partial lambda>_lambda` along a
reversible path. With unchanged kinetic/constraint measure and linear potential
mixing this is `<U_1-U_0>_lambda`; force differences are not the scalar integrand.
Read [reference and endpoint audit](hamiltonian-ti-reference-and-endpoints.md)
for Cartesian/internal-coordinate references, near-zero modes and estimator-specific
data requirements. VASP documents `VCAIMAGES`, `SCALEE`, and `TILAMBDA` routes;
the exact tags, reference files, and available implementation must be checked
against the installed VASP release. Define the reference Hamiltonian, lambda
windows, ensemble and thermostat, equilibration/production lengths, block
statistics, autocorrelation, integration quadrature, and uncertainty. One
short trajectory or a smooth curve is not evidence of converged free energy.

## Electronic free energy and smearing

For metals, distinguish the finite-smearing free energy from the extrapolated
zero-smearing energy and the energy without entropy in `OUTCAR`. Select
`ISMEAR`/`SIGMA` for the target observable and compare the relevant energy
column consistently across all states. Report `T*S` and the smearing convention;
do not combine a metallic `TOTEN` from one sigma with a phonon or reaction
correction computed under another convention.

## Acceptance evidence

Return the target potential, temperature/pressure and standard state, reference
states, all additive terms, VASP/Phonopy versions, electronic settings,
frequency/mode stability, volume or lambda grid, sampling diagnostics,
fit/integration residuals, uncertainty, and a conditional status whenever
anharmonicity, unstable modes, phase changes, or sampling adequacy remain
unresolved.

## Sources

- VASP Wiki: [Thermodynamic integration calculations](https://vasp.at/wiki/Thermodynamic_integration_calculations)
- VASP Wiki: [Thermodynamic integration](https://vasp.at/wiki/Thermodynamic_integration)
- VASP Wiki: [Molecular-dynamics calculations](https://vasp.at/wiki/Molecular-dynamics_calculations)
- VASP Wiki: [Smearing technique](https://vasp.at/wiki/Smearing_technique)
- Phonopy: [Quasi-harmonic approximation](https://phonopy.github.io/phonopy/qha.html)
- VASP tutorial: [Static approaches and vibrational free energy](https://vasp.at/tutorials/latest/transition_states/part2/)
