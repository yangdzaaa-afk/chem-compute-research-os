---
title: Smearing, SIGMA, and Fermi-level selection
source_type: official_guideline
status: official_guideline
workflow: electronic_settings relax_static bands_dos phonon transport
versions: VASP 6.x; verify exact build for EFERMI and transport tags
applicability: metallic, semiconducting, insulating, DOS, force, phonon, and transport calculations
source_id: vasp-smearing-fermi-level-selection
url: https://vasp.at/wiki/Smearing_technique
tags: ISMEAR SIGMA EFERMI MIDGAP Methfessel-Paxton Gaussian tetrahedron entropy T*S k-points DOS phonon
---

## Decision rules

- Choose `ISMEAR` and `SIGMA` for the target observable and the electronic character of the system. Do not inherit a smearing setting from a relaxation into a final energy, DOS, phonon, or transport calculation without checking the observable-specific consequences.
- If the character is unknown, the official guide gives Gaussian smearing (`ISMEAR=0`) with a small `SIGMA` as a robust starting point; for a gapped system, `EFERMI=MIDGAP` avoids the non-deterministic legacy Fermi-level placement. This is a starting point, not a convergence certificate.
- For metallic relaxations, Methfessel–Paxton can be useful when the entropy term `T*S` is negligible and the force/stress target is converged with respect to `SIGMA`. Inspect the free-energy and extrapolated-energy columns separately.
- Do not use `ISMEAR>0` blindly for semiconductors or insulators. The non-monotonic occupations can make energies, forces, and even phonon frequencies unreliable. Use Gaussian or an appropriate tetrahedron route for gapped systems.
- The Blöchl-corrected tetrahedron method (`ISMEAR=-5`) is intended for accurate bulk energies and DOS when the k mesh supports tetrahedra. It is not a universal metal-force method; tetrahedron forces/stress can be wrong for metals.
- A small `SIGMA` does not automatically improve accuracy: it increases k-point demands. Converge the target observable and report the entropy term, Fermi-level convention, k mesh, and smearing sensitivity.

## Required evidence

Return the estimated metallic/gapped character, `ISMEAR`, `SIGMA`, `EFERMI`, k mesh, free-energy/TOTEN or extrapolated-energy columns, `T*S` per atom where relevant, and a one-variable smearing/k-point sensitivity table. If the gap may close during relaxation or MD, keep the final classification conditional and recheck the production stage.

## Boundary

The numerical examples and recommended ranges on the source page are not universal presets. This card does not certify convergence from a single output line.

Source: https://vasp.at/wiki/Smearing_technique

