---
title: vaspup convergence-script path collision and observable scope
source_type: maintainer_project
source_id: vaspup-path-collision
status: reported_pitfall
workflow: convergence response bands
versions: vaspup2.0 snapshot f488ba1; shell environment and VASP build specific
retrieved_at: 2026-10-25
url: https://github.com/kavanase/vaspup2.0
applicability: convergence script selection, energy/force/DFPT/optical/DOS tests and generated folders
license: MIT
---

The vaspup2.0 README documents a practical failure mode: if the older `vaspup` and `vaspup2.0` commands coexist on `PATH`, the newer `CONFIG` can be passed to the old script and produce an `integer expression expected` syntax error. This is an environment/provenance failure, not a VASP convergence failure.

The same project separates convergence targets: total energy, forces, ionic and optical dielectric response, DOS and absorption can require different cutoffs, k meshes or band counts. Its examples explicitly warn that DOS/absorption may need a denser mesh than total energy and that `NBANDS` can be affected by parallel layout. Keep the script revision, resolved executable path, generated input folders and target observable in the convergence ledger.

A successful helper script or a smooth convergence plot does not prove that the intended VASP inputs were used. Check the generated files and the interpreted settings before accepting a point.

Source: https://github.com/kavanase/vaspup2.0/tree/f488ba167ec5e58d72b200aca1d32ad675f7efc6

Boundary: command names, shell path behavior and example thresholds are project-scoped. Do not treat `vaspup2.0` as a required runtime dependency or as a universal convergence recipe.
