# Charged periodic systems and electrostatic references

Use this card whenever the model contains a net charge, a repeated slab or molecule, an electrostatic correction, or an electrochemical potential reference. First identify the target observable and the physical boundary conditions; the same `NELECT` value can represent materially different problems in 3D bulk, a 2D slab, and a 0D molecule.

## Route by dimensionality and observable

| Model | Main issue | Planning guidance |
| --- | --- | --- |
| 3D bulk point defect | Periodic image interactions screened by the host | State charge state, dielectric tensor, potential alignment, chemical-potential/Fermi-level reference, supercell, and correction method. Methods such as FNV/eFNV rely on a localized defect-induced charge distribution and a consistent dielectric model. Keep raw and correction terms separate and report size dependence or uncertainty. |
| Charged bulk cell | Neutralizing-background and finite-size terms | Do not set `NELECT` casually. VASP documents a monopole-correction route for orthorhombic charged bulk cells (`LMONO`); verify the exact current tag guidance and cell restrictions before using it. |
| Charged 2D slab/surface | Interaction between repeated slabs and the compensating background | VASP documents Coulomb-kernel truncation for 2D systems from 6.5.0. Select the non-periodic direction and truncation settings from the official tag page. Check known issues for the exact VASP release; the 6.5/6.6 series had force, NaN, and noisy-potential issues, and stress contributions remain undocumented/unimplemented in the current known-issues record. |
| Charged molecule/0D system | Interaction with periodic images in all directions | Use a documented 0D kernel-truncation setup or a correction method whose assumptions match the cell. Do not reuse a 2D slab prescription. |
| Neutral asymmetric slab | Artificial dipole interaction and potential step | `IDIPOL` addresses the dipole correction; `LDIPOL` also corrects the potential/forces but can slow SCF convergence. Converge vacuum and use a consistent center/reference. This is not a general fix for net charge or solvation. |
| Charged slab with `NELECT` and a uniform background | Vacuum-dependent energy/potential | The standard background-charge treatment has serious finite-size artifacts; VASP warns that its legacy a-posteriori slab correction is not a simple converged-energy remedy. Kernel truncation is a distinct model route, and its release-specific limits must be checked. |

For point defects in a 3D host, correction formulas are not universally interchangeable. FNV and anisotropic/eFNV approaches have different electrostatic models; verify whether the charge is localized, whether the host dielectric response is appropriate, and whether the potential alignment region is bulk-like. If the added/removed charge occupies delocalized band states, or if the defect perturbation overlaps periodic images, label the correction as unreliable or unresolved rather than returning a precise formation energy.

## Dipole-corrected slab startup review

Before repeating an expensive, unvalidated startup across several asymmetric-slab candidates, review the initial density/orbitals, dipole correction and available comparable startup evidence. The official electrostatic-correction guidance supports orbital preconvergence without `LDIPOL` when the correction hampers SCF convergence. Consider a bounded fixed-geometry pilot or explain why existing comparable evidence supports direct startup; this is not a mandatory extra calculation for every slab. A pilot still needs execution/recovery authorization within the user's scope.

Record the actual `IDIPOL` direction and `DIPOL` reference, its geometric derivation and the vacuum/cut check. Official `DIPOL` guidance recommends a reference near the atomic mass center; for a slab only the component normal to the surface is relevant. A mass-center calculation alone does not establish sufficient vacuum or zero density at the cut. A different center, or a manifest mismatch, is a finding to resolve, not proof of a failure's unique cause.

If an uncorrected stage is used only to initialize orbitals, label its energy/forces diagnostic. Restore the intended correction in a new recorded stage, verify restart compatibility, and require convergence with the final settings before accepting forces or a relaxed structure. A successful recovery can support an initialization hypothesis without isolating every possible cause.

Sources: VASP Wiki [LDIPOL](https://vasp.at/wiki/index.php?title=LDIPOL&oldid=37672), [Electrostatic corrections](https://vasp.at/wiki/index.php?title=Electrostatic_corrections&oldid=37670), and [DIPOL](https://vasp.at/wiki/index.php?title=DIPOL&oldid=32772), reviewed 2026-11-03. These are official guidance snapshots, not evidence that a particular installed build or candidate has passed.

## Charge and reference bookkeeping

- VASP obtains the neutral electron count from `POTCAR` valence charges and the atom counts in `POSCAR`. Set `NELECT` only when the desired charge state is explicit; a compensating homogeneous background is then assumed in ordinary periodic calculations.
- Report the sign convention for charge, electron count, spin/magnetic state, reference bulk, chemical potentials, Fermi-level interval, dielectric tensor, alignment procedure, and every correction term.
- Compare total energies only within a defined thermodynamic cycle. Keep functional, PAW family, cell geometry, charge model, potential reference, and numerical settings consistent across the cycle.
- Do not infer an electrode potential from a raw Fermi energy. State the reference scale and conversion assumptions. VASP's `WRT_POTENTIAL` is available from 6.4.3; the local vacuum-reference procedure has its own model and convergence assumptions.
- `LDIPOL` is a dipole/potential correction, not an implicit solvent, counter-electrode, charged-defect finite-size correction, or universal charged-slab correction.

## Implicit solvent is a separate model/build

Do not assume stock VASP contains a requested continuum-solvent or constant-potential model. VASPsol and VASPsol++ are external projects that modify VASP source using version-specific patches. The VASPsol++ repository describes nonlinear/nonlocal electrolyte and constant-potential capabilities, but its README snapshot lists patch files for VASP 5.4.4 and 6.3.2 and says additional patch files are obtained from the maintainers. Treat compatibility with any other local version as unknown until the user or cluster owner confirms the actual patched build and model parameters. The calculation brain may help choose and document the physical model; it does not install patches, alter licensed VASP source, or run the modified executable.

For solvent/electrochemistry, distinguish explicit solvent, linear continuum solvent, nonlinear/nonlocal electrolyte, and constant-potential/grand-canonical methods. Record the dielectric/cavity/electrolyte parameters, charge or electron-number control, potential convention, and matched thermodynamic reference. These models are not interchangeable, and vacuum and solvated total energies require a justified thermodynamic cycle.

## Mandatory version and acceptance checks

1. Obtain the exact VASP version/build and identify whether GPU, noncollinear, or patched interfaces are involved.
2. Query the packaged version matrix and the official `Known issues`/`Changelog` page for the relevant tag family. A fix recorded for one release does not establish correctness of an unlisted build or downstream patch.
3. For `KERNEL_TRUNCATION`, check `LTRUNCATE`, `IDIMENSIONALITY`, `ISURFACE`, `IPAD`, `LCOARSEN`, and `FACTOR` against the chosen geometry; keep atoms away from the padded cell boundaries and verify the resulting potential and forces.
4. Do not use a truncated-Coulomb stress tensor for cell optimization unless official documentation for the exact version confirms it is implemented. The known-issues page still lists the stress contribution as missing.
5. Return raw and corrected energies, potential alignment, dielectric/solvent assumptions, vacuum/supercell tests, warnings, and uncertainties. A converged SCF does not validate the electrostatic model.

## Sources

- VASP, [Charged systems with density functional theory](https://vasp.at/wiki/Charged_systems_with_density_functional_theory), [NELECT](https://vasp.at/wiki/NELECT), [Electrostatic corrections](https://vasp.at/wiki/Electrostatic_corrections), [Dipole corrections for defects in solids](https://vasp.at/wiki/Dipole_corrections_for_defects_in_solids), [KERNEL\_TRUNCATION/LTRUNCATE](https://vasp.at/wiki/KERNEL_TRUNCATION/LTRUNCATE), [Vacuum reference](https://vasp.at/wiki/Vacuum_reference), and [Known issues](https://vasp.at/wiki/Known_issues); checked 2026-10-14.
- S. Vijay et al., “Efficient periodic density functional theory calculations of charged molecules and surfaces using Coulomb kernel truncation,” *Phys. Rev. B* 112, 045409 (2025), [DOI: 10.1103/cd6s-cdkf](https://doi.org/10.1103/cd6s-cdkf).
- C. Freysoldt, B. Neugebauer, and C. G. Van de Walle, “Electrostatic interactions between charged defects in supercells,” *Phys. Rev. Lett.* 102, 016402 (2009), [DOI: 10.1103/PhysRevLett.102.016402](https://doi.org/10.1103/PhysRevLett.102.016402).
- Y. Kumagai and F. Oba, “Electrostatics-based finite-size corrections for first-principles point defect calculations,” *Phys. Rev. B* 89, 195205 (2014), [DOI: 10.1103/PhysRevB.89.195205](https://doi.org/10.1103/PhysRevB.89.195205).
- [VASPsol++ source repository](https://github.com/VASPsol/VASPsol) and its linked paper, “An implicit electrolyte model for plane-wave density functional theory,” *J. Chem. Phys.* 159, 234117 (2023), [DOI: 10.1063/5.0178655](https://doi.org/10.1063/5.0178655). The repository README describes a patched VASP-source integration, not a stock VASP feature.
