---
title: VTST projected-force optimizer and dimer boundary
source_type: maintainer_project
status: conditional
workflow: neb dimer convergence
versions: check source snapshot and exact installed VASP/tool build
applicability: conditional guidance for the named workflow
source_id: vtst-force-optimizer-boundary
url: https://henkelmangroup.github.io/vtsttools/optimizers.html
---

Source statements: VTST NEB and min-mode following modify forces by projection, so the energy is not consistent with the optimized projected force. Its documentation therefore requires a force-based optimizer and distinguishes VTST force-based CG from native energy-line-search CG. In the VTST optimizer route IBRION=3 and POTIM=0 disable native ionic motion, then IOPT selects a supported optimizer. These are patched-build-specific requirements.

VTST dimer documentation uses MODECAR for the starting direction and DIMCAR for quantities including curvature, force, and torque. An unknown reaction mechanism may require several starting directions. Native improved dimer (IBRION=44) is a separate implementation and must not inherit VTST IOPT/MODECAR requirements without its own documentation.

Derived review checks: specify the implementation first; retain the initial direction, final curvature and residual force/torque. Verify a first-order saddle and its connectivity to the intended basins. A negative curvature estimate or a small projected force alone does not establish the desired transition state.

Sources: https://henkelmangroup.github.io/vtsttools/optimizers.html ; https://henkelmangroup.github.io/vtsttools/dimer.html

