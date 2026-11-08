---
title: Charged periodic systems and Coulomb-kernel truncation
source_type: official_guideline
status: official_guideline
workflow: charged_system defect surface solvation response
versions: VASP 6.5+ for the documented KERNEL_TRUNCATION route; verify exact release and known issues
applicability: charged bulk cells, slabs, 2D materials, and charged molecules
source_id: vasp-charged-coulomb-truncation
url: https://vasp.at/wiki/Charged_systems_with_density_functional_theory
tags: NELECT compensating background LMONO KERNEL_TRUNCATION LTRUNCATE IDIMENSIONALITY ISURFACE charged slab charged molecule finite-size electrostatics
---

## Physical model

Periodic DFT requires a treatment of the reciprocal-space `G=0` divergence. A net charge is therefore accompanied by an effective compensating background unless a dimensionality-specific correction is used. In vacuum-containing systems the background can create large, geometry-dependent artifacts because screening is weak.

Use the correction that matches the cell dimensionality. The official route describes analytical monopole corrections for appropriate orthorhombic bulk cells and Coulomb-kernel truncation for two-dimensional surfaces or zero-dimensional molecules. `KERNEL_TRUNCATION`/`LTRUNCATE` and related dimensionality tags are release-sensitive and must be paired with the exact VASP build.

## Acceptance checks

- Declare whether the target is a neutral bulk, charged bulk, slab/2D, or molecule/0D calculation. A large vacuum layer does not by itself make a charged slab energy converged.
- Return `NELECT`, cell vectors, vacuum thickness, dimensionality, truncation radius/settings, dipole treatment, and the exact VASP release/build. Keep the charge convention explicit.
- Compare the target observable against a controlled cell-size/vacuum or truncation-sensitivity study. For charged defects, combine this with the defect correction and potential-alignment model; do not transfer a 3D bulk FNV/eFNV correction to a charged slab or molecule without justification.
- Audit energy, force, and stress separately. A corrected total energy does not prove that forces, stress, work functions, or response tensors are free of the same finite-size error.
- Check current Known Issues for the release: documented kernel-truncation defects have affected energies, forces, and stress in older VASP 6.5 releases.

## Boundary

This card is a model-selection and evidence gate. It does not provide a universal correction value or guarantee that a charged calculation represents a constant-potential electrode.

Sources: https://vasp.at/wiki/Charged_systems_with_density_functional_theory ; https://vasp.at/wiki/KERNEL_TRUNCATION/LTRUNCATE ; https://vasp.at/wiki/LMONO

