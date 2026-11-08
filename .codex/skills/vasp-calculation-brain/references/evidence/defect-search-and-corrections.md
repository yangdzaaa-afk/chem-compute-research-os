---
title: Reviewed defect-search and finite-size correction evidence
source_type: maintainer_project
status: reported_guideline
workflow: defect charged_system
versions: version-scoped; verify installed VASP and post-processing tool
applicability: charged point defects, interstitial searches, localized states
url: https://doped.readthedocs.io/en/latest/Tips.html
---

Evidence card, reviewed 2026-10-14. `doped` and `ShakeNBreak` explicitly state that defect behavior is system-dependent and that there is no universal substitute for chemical judgment. Use multiple candidate interstitial sites, symmetry-breaking distortions, magnetic initializations, and charge states when the defect has plausible local minima. For screening, compare final structures and energies under identical settings; candidates that relax to the same minimum can be pruned only with recorded evidence.

For charged defects, periodic images and the compensating background require a finite-size correction and potential-alignment plan. The eFNV/Kumagai route requires dielectric response and site-potential or LOCPOT evidence. Inspect correction plots and retain chemical potentials, charge state, dielectric model, alignment term, correction term, and uncertainty. A correction package recommendation is not proof that its assumptions hold for a particular host.

Sources: https://doped.readthedocs.io/en/latest/Tips.html ; https://shakenbreak.readthedocs.io/en/latest/Tips.html ; https://kumagai-group.github.io/pydefect/tutorial.html ; https://spinney.readthedocs.io/en/latest/tutorial/corrschemes.html

Boundary: this card gives scientific checks only. It does not run defect generators, VASP, schedulers, or post-processing tools.
