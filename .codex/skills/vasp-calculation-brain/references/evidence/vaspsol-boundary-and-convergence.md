---
title: Reviewed VASPsol and VASPsol++ model boundary and convergence evidence
source_type: maintainer_project
status: conditional
workflow: solvation electrochemistry surface charged_system
versions: patched VASPsol/VASPsol++ build; compatibility is repository and VASP-version specific
applicability: implicit solvent, electrolyte, constant-potential surfaces, solvated barriers
url: https://github.com/VASPsol/VASPsol
---

VASPsol and VASPsol++ are patched integrations into VASP, not capabilities of an unmodified stock executable. The repository and usage notes distinguish the original implicit-solvent model from newer nonlinear/implicit-electrolyte and constant-potential features. Before planning a run, identify the exact patch, VASP version, model variant, dielectric/cavity/ionic parameters, and whether the calculation is fixed-charge or constant-potential.

The VASPsol usage notes warn that the cavitation term can require a finer grid than vacuum calculations, motivating `PREC=Accurate` and an explicit cutoff/grid convergence test. Optional charge-density output can add file I/O; generate it in a separate static step when visualization is needed. For electrostatic references, the reported `FERMI_SHIFT` and the corresponding `Q V` energy correction must be handled consistently when aligning the electrolyte potential.

Treat slab separation, vacuum/electrolyte thickness, cavity parameters, surface dipole, charge, and potential as independent convergence axes. Compare vacuum and solvent reference states with matched geometry and electronic settings. Do not call a constant-potential barrier converged from a single Fermi-level or SCF tolerance.

Source: https://github.com/VASPsol/VASPsol ; https://github.com/henniggroup/VASPsol ; https://github.com/henniggroup/VASPsol/blob/master/docs/USAGE.md

Boundary: this card never bundles VASP source, patches, licenses, POTCAR data, or compilation instructions into the runtime skill.
