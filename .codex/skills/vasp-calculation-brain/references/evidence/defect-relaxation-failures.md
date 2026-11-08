---
title: Reviewed defect relaxation failure diagnostics
source_type: maintainer_project
status: reported_workaround_unconfirmed
workflow: defect convergence
versions: VASP and ShakeNBreak version/build specific
applicability: EDWAV, EDDDAV, ZPOTRF, residual-force defect relaxations
url: https://shakenbreak.readthedocs.io/en/latest/Tips.html
---

ShakeNBreak reports `EDWAV` as a common failure in some VASP defect relaxations and notes that reducing `NCORE` and/or `KPAR` can help in affected runs. It also reports force or distance failures such as `EDDDAV` and `ZPOTRF`, and distinguishes a genuinely proceeding but slow ionic relaxation from an electronic or numerical error.

Treat these as reported workarounds, not universal causes. First preserve the original output and identify the exact error. For a slow but physically progressing relaxation, test the ionic algorithm, step size, electronic minimization, and force/energy criteria one at a time; then rerun representative distorted starts. A continuation reaching an energy limit is not automatically converged.

Source: https://shakenbreak.readthedocs.io/en/latest/Tips.html
