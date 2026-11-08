---
title: Wolverton frozen-phonon imaginary-mode verification
source_type: research_group_note
status: conditional
workflow: phonon convergence
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: wolverton-phonon-instability
url: https://sites.google.com/site/wolvertonresearchgroup/resources/a-practical-guide-to-frozen-phonon-calculations
---

Source statements: The Wolverton group guide discusses residual forces caused by primitive/supercell sampling differences, finite-supercell force-constant truncation, and imaginary modes that can be physical or numerical. It proposes static energy calculations along the phonon displacement eigenvector to distinguish an energy-lowering instability from a numerical artifact.

Derived review checks: test displacements of both signs and several small amplitudes around the reference state, with matched electronic settings and a cell commensurate with the mode. Inspect energy curvature together with force noise, residual stress, supercell convergence and the eigenvector. A single displaced energy is not enough to establish curvature or finite-temperature stability.

Excluded historical recipes: the guide focuses on GoBaby, VASP 4/5 formats and some MD-based force fitting. Its IBRION=0/SMASS=-2 settings must not replace the Phonopy frozen-displacement static-force protocol. Fixed ENAUG, MAXMIX and relaxation tolerances are historical examples. Do not delete the species line of a modern POSCAR merely because an old conversion script expected VASP 4.

Sources: the group guide and https://phonopy.github.io/phonopy/vasp.html

