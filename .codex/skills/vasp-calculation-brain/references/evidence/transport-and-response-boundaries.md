---
title: Reviewed response and transport convergence boundary
source_type: maintainer_project
status: reported_guideline
workflow: transport response phonon
versions: version and build scoped
applicability: response functions, transport, dielectric and phonon inputs
url: https://hackingmaterials.lbl.gov/amset/inputs/
---

Response quantities have observable-specific convergence axes. Total energy, forces, band gaps, dielectric tensors, optical peaks, and transport coefficients can require different k meshes, empty-state counts, broadening, supercells, or force tolerances. Do not reuse a converged setting from one observable as a universal setting for another. The returned evidence must identify the target observable and show a sensitivity table or justified stopping criterion.
