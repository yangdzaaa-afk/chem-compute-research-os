---
title: Reviewed robust and reproducible point-defect simulation perspective
source_type: method_paper
status: reported_guideline
workflow: defect charged_system
versions: method and correction implementation scoped
applicability: point-defect formation energies, charge states, supercells and reporting
url: https://doi.org/10.1038/s41578-025-00879-y
---

The 2025 perspective on robust and reproducible point-defect simulations stresses accurate host structure/electronic properties, justified charge-state ranges, sufficient defect-geometry optimization, reproducible formation-energy construction, and explicit reporting of numerical parameters and correction schemes. This supports the existing multi-start and finite-size cards but does not replace system-specific convergence or correction validation.

For every defect result, retain host and defect structures, supercell, charge and spin, chemical-potential limits, functional/POTCAR/U/SOC choices, relaxation and static settings, dielectric and alignment data, finite-size correction terms, and uncertainty. A formation-energy diagram without these provenance fields is not independently reproducible.

Source: https://doi.org/10.1038/s41578-025-00879-y ; https://chemrxiv.org/doi/abs/10.26434/chemrxiv-2025-3lb5k
