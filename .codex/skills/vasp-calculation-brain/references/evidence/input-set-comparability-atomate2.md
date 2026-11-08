---
title: VASP input-set comparability and provenance
source_type: maintainer_project
status: reported_guideline
workflow: relax_static convergence
versions: atomate2 documentation current at retrieval; verify current release
applicability: comparisons across Materials Project, atomate2, and local workflows
source_id: atomate2-vasp-input-sets
url: https://materialsproject.github.io/atomate2/user/codes/vasp.html
---

The atomate2 VASP documentation warns that its default input sets differ from atomate1 and Materials Project, including exchange-correlation functional and pseudopotential family. Total energies from those sets must not be compared as if they came from one protocol. This is a provenance gate for any database-to-local comparison.

Before comparing energies, formation energies, phase stability, or relaxed geometries, record the functional, PAW/POTCAR family and revision, `ENCUT`, k-point policy, smearing, U/J, spin/SOC, relaxation criteria, and version of the workflow package. If the target is Materials Project compatibility, explicitly select and document the matching settings; otherwise label the comparison as cross-protocol.

Source: https://materialsproject.github.io/atomate2/user/codes/vasp.html

Boundary: this card is a comparability warning, not permission to obtain or distribute POTCAR data.
