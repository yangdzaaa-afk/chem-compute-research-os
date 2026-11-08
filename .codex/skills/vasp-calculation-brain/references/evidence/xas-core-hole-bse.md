---
title: Reviewed VASP XAS core-hole and BSE route selection
source_type: official
status: official_guideline
workflow: xas bse response
versions: verify exact VASP XAS/BSE implementation and tag support
applicability: X-ray absorption near-edge spectra, core-level excitations, site-specific XAS
url: https://vasp.at/wiki/XAS_-_Tutorial
---

VASP documents two conceptually different XAS routes: a supercell core-hole calculation and a Bethe-Salpeter treatment of core excitations. They have different approximations and convergence requirements, so the method choice must be part of the scientific objective rather than copied from a generic spectrum recipe.

For a supercell core-hole calculation, identify the absorbing site, core-hole occupation convention, supercell size, charge compensation, relaxation policy, and final-state broadening. `ICORELEVEL=2` and related tags are version- and method-specific; verify the interpreted settings in `OUTCAR`. For core BSE, retain the ground-state/core reference, electron-hole basis windows, screening/kernel choices, polarization, and broadening.

Converge the edge position and near-edge features against supercell size, k sampling, empty states, broadening, and the chosen core-hole/BSE approximation. Compare equivalent absorbing sites and preserve atom labels. A visually similar spectrum does not validate the absolute energy alignment or site assignment.

Source: https://vasp.at/wiki/XAS_-_Tutorial ; https://vasp.at/wiki/Bethe-Salpeter_equation_for_core_excitations ; https://vasp.at/wiki/Supercell_core-hole_theory

Boundary: no core-hole potential, PAW/POTCAR, or spectrum-generation executable is distributed by this skill.

For L-edge or strongly correlated multiplet questions, require the edge and
initial/final core angular-momentum states, SOC treatment in both sectors,
electron-hole/multiplet approximations and a primary reference for the chosen
implementation. Ground-state SOC alone is not proof that a core-hole or BSE
spectrum captures the required multiplet physics. If this evidence is missing,
return a method-selection boundary and request expert/primary-source review;
do not claim an off-the-shelf spectrum recipe is quantitatively predictive.
