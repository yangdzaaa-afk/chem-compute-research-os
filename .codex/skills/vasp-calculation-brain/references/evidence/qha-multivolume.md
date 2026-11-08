---
title: Reviewed Phonopy-VASP quasi-harmonic multi-volume workflow
source_id: src-ebfcc30d5caf2129
source_type: maintainer_project
status: reported_guideline
workflow: phonon elastic thermo
versions: Phonopy workflow and VASP force/energy interface; verify installed versions
applicability: thermal expansion, heat capacity, free energy versus temperature and volume
url: https://phonopy.github.io/phonopy/qha.html
---

The quasi-harmonic approximation combines phonon thermodynamic properties at several volumes with static electronic energies. A valid workflow therefore requires a consistent set of relaxed or fixed-volume structures, converged forces for each displaced supercell, compatible electronic settings, and an equation-of-state/free-energy fit over a volume range that contains the relevant minimum at each temperature.

Keep the primitive/supercell transformation, displacement amplitude, force convergence, k mesh, cutoff, volume grid, and Phonopy version in the provenance record. Check that temperature arrays are ordered and that the fit remains well-conditioned; inspect imaginary modes and mode continuity before accepting thermal expansion or heat-capacity curves.

QHA omits explicit anharmonicity and can fail near strong instabilities, phase transitions, or large thermal disorder. A smooth fitted curve is not evidence that the harmonic force constants or volume range are adequate. For finite-temperature phase stability, compare with anharmonic or MD evidence when the harmonic assumptions are questionable.

Source: https://phonopy.github.io/phonopy/qha.html ; https://phonopy.github.io/phonopy/workflow.html ; https://github.com/materialsproject/atomate2/blob/main/docs/user/codes/vasp.md

Boundary: this card supplies scientific guidance, not an execution engine or permission. Authorized tool operations follow [execution-authorization.md](../execution-authorization.md); do not assume Phonopy or atomate2 is installed.
