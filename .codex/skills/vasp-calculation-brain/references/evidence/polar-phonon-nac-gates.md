---
title: Polar phonon LO-TO NAC Born charges and dielectric tensor gates
source_type: maintainer_project
status: conditional
workflow: phonon response
url: https://phonopy.github.io/phonopy/formulation.html#non-analytical-term-correction
source_id: polar-phonon-nac-gates
applicability: bulk insulating polar crystals near q approaching zero
---

The non-analytical term accounts for the macroscopic electric field generated
by collective ionic displacements near Gamma. Phonopy's formulation uses Born
effective charge tensors Z*, the electronic high-frequency dielectric tensor
epsilon_infinity, primitive-cell volume, masses and the direction of q -> 0.
The denominator is q . epsilon_infinity . q. Do not substitute a dielectric
tensor that already includes ionic response: that double counts the response
being described. LO-TO limits can depend on the approach direction.

Require exact structure/primitive-cell mapping, atom order, units and tensor
coordinate convention; force constants and their convergence; Born tensors;
electronic dielectric tensor; q-limit direction; and Phonopy/VASP versions and
NAC implementation. Check that response calculations share the electronic
model and structure of the force constants. Validate charge neutrality and
acoustic behavior without using sum rules to conceal unconverged forces.

Request dispersions with and without NAC and directional limits. At exact
Gamma, a frequency list without the q-direction and correction settings does
not demonstrate a unique LO-TO splitting. This bulk 3D treatment is conditional
for slabs/2D systems, metals, non-insulating states and special long-range
electrostatics; obtain the applicable primary method before proposing tags.

Source retrieved and formula inspected 2026-10-16: Phonopy formulation,
Non-analytical term correction, including epsilon_infinity in the displayed
equation. This card does not certify every VASP functional/backend's DFPT support.
