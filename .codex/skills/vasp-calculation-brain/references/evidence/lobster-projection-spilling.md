---
title: LOBSTER projection and charge-spilling quality gate
source_type: research_group_note
status: reported_guideline
workflow: bands response bonding
versions: VASP plus LOBSTER/LOBSTERpy; verify compatible releases
applicability: orbital projection, bonding analysis, and DOS reconstruction
source_id: jcliu-lobster-quality
url: https://github.com/JCLiuGroup/AI-Computational-Chemist/blob/main/tools/lobster/SKILL.md
---

The JCLiuGroup workflow requires a charge-spilling check. Independently, the LOBSTERpy maintainer tutorial examines charge spilling, band-overlap/orthonormalization deviations and the selected basis, with optional DOS reconstruction and charge-classification comparisons. The transferable rule is to validate the projection basis and reconstruction quality before trusting COHP, ICOHP, projected DOS, or orbital populations.

Derived review checks: keep the VASP static reference, basis set, k mesh, smearing, spin/SOC compatibility, number of bands, and LOBSTER input together. If spilling or band overlap is poor, investigate the basis/projection setup; smoothing or plotting does not repair it. Withhold quantitative bonding claims when projection quality is not demonstrated. The example percentages and overlap threshold in the tutorial are an example, not a universal acceptance threshold.

Source: https://github.com/JCLiuGroup/AI-Computational-Chemist/blob/main/tools/lobster/SKILL.md ; https://digimatchem.github.io/LobsterPy/tutorial/tutorial.html

Boundary: no LOBSTER binary or external workflow is bundled; this is an evidence and interpretation gate.
