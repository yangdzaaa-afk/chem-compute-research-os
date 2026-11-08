---
title: Reviewed AMSET transport input and convergence evidence
source_type: maintainer_project
status: reported_guideline
workflow: transport elastic
versions: AMSET/VASP interface and executable version scoped
applicability: mobility, scattering, dense bands, deformation potentials
url: https://hackingmaterials.lbl.gov/amset/inputs/
---

Transport observables generally need a denser uniform electronic k mesh than total-energy convergence. AMSET documents tight structural relaxation, dense uniform bands, `LWAVE` for wavefunction coefficients when overlaps are needed, and independent convergence of deformation potentials, dielectric response, and polar phonon inputs. A mesh that is adequate for total energy is not evidence that mobility or scattering rates are converged.

Keep the relaxed structure, functional, band-gap treatment, k mesh, wavefunction provenance, core-level alignment, strain amplitudes, and phonon/dielectric inputs together. For deformation potentials, use both contraction and expansion around the relaxed structure and retain the alignment convention. Record the transport target and uncertainty before selecting a mesh.

Source: https://hackingmaterials.lbl.gov/amset/inputs/

Boundary: AMSET-specific input requirements are not universal VASP defaults and do not imply that AMSET or its dependencies are runtime requirements for this skill.
