---
title: Imaginary phonon diagnosis and stabilization workflow
source_type: official_guideline_plus_reviewed_cases
status: conditional
workflow: phonon convergence surfaces defects neb free_energy
versions: VASP 5.x+
applicability: finite-difference or DFPT phonons, Gamma and supercell modes, soft-mode follow-up
source_id: vasp-imaginary-phonon-diagnosis
url: https://vasp.at/wiki/How_to_handle_imaginary_phonon_modes
tags: imaginary phonon soft mode f/i eigenvector OUTCAR IBRION NFREE POTIM acoustic sum rule supercell q-point
---

## What an imaginary mode means

`f/i=` in `OUTCAR` denotes an imaginary (soft) harmonic mode. For a fully
relaxed structure, a chemically meaningful mode indicates negative curvature of
the potential-energy surface at the sampled q point. It is not automatically a
proof of a phase transition: residual forces, Pulay stress, insufficient
electronic convergence, finite supercell/range, interpolation, symmetry, or
smearing can create or exaggerate small negative frequencies.

The three acoustic translations near zero are expected numerical modes. Do not
delete all small negative values by threshold alone. Record the q point, mode
index, frequency, eigenvector, force residual, and cell/supercell before
classifying the mode. The VASP page gives illustrative energy scales for
acoustic noise versus larger soft modes; those scales are diagnostic hints, not
universal material-independent cutoffs.

## Decision sequence

1. **Check the structure and forces.** Confirm the relaxation stopped by the
   requested force criterion rather than `NSW`, inspect the final forces and
   stress, and confirm the cell constraints. Re-relax with tighter electronic
   and ionic tolerances before changing the phonon model.
2. **Check the phonon calculation itself.** Record `IBRION`, `NFREE`, `POTIM`,
   `PREC`, `EDIFF`, k mesh, smearing, symmetry, supercell, and force-constant
   construction. For finite differences, central differences (`NFREE=2`) and a
   displacement amplitude that is converged for the observable are required.
   The electronic k density must be scaled consistently when the cell is
   enlarged.
3. **Separate direct and interpolated evidence.** A mode present at a directly
   computed commensurate q point is different from a mode introduced only by
   Fourier interpolation. For the latter, audit supercell range, atom-pair
   vectors, `IFC_ASR`, and the exact VASP release; elongated/low-symmetry
   supercells have a documented interpolation issue in some releases.
4. **Inspect the eigenvector.** Translational/rotational motion, surface/slab
   drift, a localized defect distortion, and a collective zone-boundary pattern
   imply different follow-up calculations. Save the eigenvector from `OUTCAR`
   or py4vasp rather than describing only its frequency.
5. **Test numerical stability.** Repeat the mode with tighter `EDIFF`, higher
   `PREC`/`ENCUT`, denser k points, a second displacement amplitude, and a
   larger or symmetry-disabled calculation when the hypothesis requires it.
   Change one controlling variable at a time and compare the mode frequency and
   eigenvector overlap.
6. **Follow a genuine instability.** Displace along ± the mass-weighted soft
   eigenvector and run static single points or an IRC/relaxation. For a
   zone-boundary mode, use the smallest supercell that folds its q vector to
   Gamma and apply the correct phase/sign pattern across images. Relax both
   signs when symmetry permits, then recompute phonons on the relaxed minimum.
7. **Handle special physical cases.** One imaginary mode can be expected for a
   transition state; it must match the reaction coordinate and be accompanied
   by endpoint/IRC or equivalent saddle evidence. A harmonic free-energy or
   QHA contribution is not well-defined for an unresolved significant
   instability; use an explicit anharmonic/MD/TI treatment or state the result
   as conditional.

## Acceptance evidence

Return the exact VASP version/build, structure and relaxation provenance,
frequency table, q point, mode eigenvector, force/stress residuals, supercell
and k mesh, `EDIFF`/`PREC`/`ENCUT`/`POTIM` tests, symmetry policy, and the final
recomputed phonons. A statement such as “the imaginary frequency was removed
by applying ASR” is insufficient without the before/after mode evidence.

## Scope and sources

This card is a planning and interpretation aid. It does not choose a universal
frequency threshold or imply that a workaround proves a physical cause.

- VASP Wiki: [How to handle imaginary phonon modes](https://vasp.at/wiki/How_to_handle_imaginary_phonon_modes)
- VASP Wiki: [Phonons from finite differences](https://vasp.at/wiki/Phonons_from_finite_differences)
- VASP Wiki: [Phonons from density-functional perturbation theory](https://vasp.at/wiki/Phonons_from_density-functional_perturbation_theory)
- VASP Wiki: [IFC_ASR](https://vasp.at/wiki/IFC_ASR)
- VASP Wiki: [Computing the phonon dispersion and DOS](https://vasp.at/wiki/Computing_the_phonon_dispersion_and_DOS)
- Reviewed cases: [Wolverton frozen-phonon verification](wolverton-imaginary-mode-verification.md), [defect relaxation failures](defect-relaxation-failures.md)
