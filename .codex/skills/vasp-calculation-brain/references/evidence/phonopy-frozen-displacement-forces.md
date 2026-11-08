---
title: Phonopy finite-displacement static-force contract
source_type: maintainer_project
status: reported_guideline
workflow: phonon convergence
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: phonopy-static-force-contract
url: https://phonopy.github.io/phonopy/vasp.html
---

Source statements: Phonopy creates displaced supercells from the input crystal and explicitly warns not to relax these displaced structures. The VASP examples use static force calculations; optional non-analytical corrections require Born effective charges and a dielectric tensor. The documentation also calls for convergence of the phonon integration mesh.

Derived review checks: distinguish equilibrium-structure relaxation from force evaluation of frozen displacements. Preserve the displacement-to-output mapping, atomic order, cell, supercell transformation and force count. Verify SCF convergence and background residual forces before fitting force constants. Reject force data from a displaced structure that was re-relaxed. Numeric example cutoffs, smearing, and tolerances are examples for that system, not universal presets.

Boundary: Phonopy and VASP execution remain external.

