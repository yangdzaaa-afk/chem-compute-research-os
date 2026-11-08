---
title: Adsorption Gibbs thermochemistry standard state and hindered modes
source_type: maintainer_project
status: conditional
workflow: free_energy surface solvation
url: https://ase-lib.org/ase/thermochemistry/thermochemistry.html
source_id: adsorption-thermochemistry-gates
applicability: gas and adsorbate thermochemistry with explicit reference conventions
---

## Minimum evidence and model choice

For each reactant/product, record stoichiometric coefficient, electronic energy
reference, geometry, spin, temperature, pressure/activity, standard state,
vibrational model and normalization (per molecule/site/cell/mol). Assemble
Delta G = sum(nu_i mu_i), preserving a consistent reaction direction. Electronic
TOTEN by itself is not the molecular or adsorption Gibbs free energy.

For ideal-gas molecules require linear/nonlinear geometry, masses/moments of
inertia, symmetry number and electronic spin degeneracy as well as vibrational
energies. ASE documents S_electronic = k_B ln(2S+1) under its degeneracy model.
Use physical spin S, not a raw VASP total magnetic moment substituted as S.
Report whether low electronic excitations invalidate this simple model.

Gas pressure enters mu through k_B T ln(p/p0). Distinguish 1 bar from 1 atm.
If converting an ideal-gas standard concentration to a 1 M convention, derive
the ideal standard-state shift k_B T ln(c0 R T / p0) using consistent units and
apply it per species with its stoichiometric sign. This change of convention
does not supply solvation free energy. State the reference conventions of any
tabulated solvation data before combining corrections.

For adsorbates distinguish harmonic localized vibrations, hindered translation/
rotation and mobile surface-gas models. ASE HinderedThermo needs translation
and rotation barriers, site density, equivalent minima, mass/inertia and
symmetry. Its default surface standard concentration is a specific convention,
not arbitrary experimental coverage. Do not add the same translational entropy
again or add gas 3D translations to an immobilized adsorbate. Require a coverage
model and separate lateral interactions from configurational entropy. Treat
frustrated modes using a justified model; do not replace all small frequencies
by a universal cutoff or delete imaginary modes without diagnosis.

For CHE/electrochemical cycles require the electrode/reference scale, potential
sign convention, pH/activity, electron/proton stoichiometry, solvent model and
reference chemical potentials. Until these are explicit, give a conditional
cycle and no numerical Delta G; check primary method literature for the chosen
potential and standard-state convention.

## Acceptance

For whole diagrams, selected historical states, identity/constraint mismatches or minimal recomputation, read [reaction-state-audit](../reaction-state-audit.md) and audit each included state and edge before accepting a full path. A corrected frequency term or matching static/frequency geometry does not validate chemical labels or unchanged historical states.

Return a per-species correction table, model and standard-state sensitivity,
coverage, frequency completeness, and the energy/provenance comparison checks.
No universal accuracy or coverage correction is supplied by this card.

## Evidence

Reviewed 2026-10-16 against the downloaded ASE source archive commit
7567b5def37c084544dd59aaae85e98db4fea5a7,
doc/ase/thermochemistry/thermochemistry.rst (ideal-gas and hindered sections).
The online documentation URL returned 404 during this review; the local
maintainer source was used. Standard concentration conversion is a
thermodynamic derivation, not an ASE default or a solvation calculation.
