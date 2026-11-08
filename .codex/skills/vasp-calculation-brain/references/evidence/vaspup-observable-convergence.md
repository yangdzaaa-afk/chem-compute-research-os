---
title: vaspup2.0 observable-specific convergence and transfer limits
source_type: maintainer_project
status: conditional
workflow: convergence response bands hybrid
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: vaspup-observable-convergence
url: https://github.com/kavanase/vaspup2.0
---

Source statements: vaspup2.0 distinguishes energy, force, ionic-dielectric, optical-dielectric and DOS/absorption convergence. Its Cs2SnI6 example needs a denser k mesh for DOS/absorption than for energy and the optical dielectric constant. It also discusses NBANDS rounding by the parallel layout and warns that semilocal/hybrid convergence behavior can differ when the qualitative metallic/insulating character changes.

Derived review checks: declare the actual property and tolerance, collect a sensitivity table, and record the effective NBANDS from OUTCAR rather than only the requested INCAR value. Converge full spectral features separately from one static dielectric number. Use inexpensive functional screening as a proposal and verify representative points at the final functional.

Do not adopt the README claim that a GGA-converged NBANDS certainly guarantees hybrid convergence, or that tetrahedron smearing is absolutely essential for every optical calculation. These require method, mesh and VASP-version checks. The example thresholds and mesh sizes are not universal. Parser syntax errors or implausible energies require inspecting returned evidence, not treating missing/failed runs as convergence points.

Pinned observed README commit: f488ba167ec5e58d72b200aca1d32ad675f7efc6. No bash job-generation, POTCAR-generation or submission scripts are bundled.

