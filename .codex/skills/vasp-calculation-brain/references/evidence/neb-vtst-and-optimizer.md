---
title: Reviewed VTST NEB and force-based optimizer evidence
source_type: maintainer_project
status: conditional
workflow: neb dimer
versions: VTST patched-build scoped; verify exact VASP build
applicability: NEB, climbing image, projected-force optimization
url: https://henkelmangroup.github.io/vtsttools/neb.html
---

VTST documents a climbing-image NEB and tangent treatment that differ from the historical native VASP implementation. The climbing image removes spring force at the highest-energy image and inverts the tangent force. The documentation recommends preliminary regular-NEB minimization so the maximum image is near the saddle before enabling `LCLIMB=.TRUE.`; enabling it from the first step can create poor image spacing.

NEB optimizes projected forces, so the optimizer must be appropriate for force-based updates. Record whether native VASP or a VTST-patched build is used, the image count, endpoint provenance, interpolation, optimizer, `SPRING`, `LCLIMB`, and all-image force/energy evidence. Do not transfer VTST tags to an unpatched executable.

Source: https://henkelmangroup.github.io/vtsttools/neb.html ; https://henkelmangroup.github.io/vtsttools/optimizers.html

Boundary: method guidance only; no VTST source or VASP patch is bundled into the skill.

## Endpoint and slow-convergence case (reviewed 2026-10-18)

In the 2015 UT forum thread, maintainer graeme distinguishes a slowly converging NEB from a broken setup. For that vacancy/slab case, he recommends using the same frozen bottom-layer coordinates at both endpoints, inspecting interpolation collisions, and diagnosing from actual image outputs. The eventual user report required many more iterations; this does not prescribe that count for other systems.

Transferable review: matching constraint flags are insufficient if frozen coordinates differ; intermediate images need a collision/path check. Unrestricted independent relaxation of every image can erase the intended path. Do not use this case to forbid all constrained preconditioning, prescribe a universal optimizer, immediately enable climbing for an arbitrary path, or simply increase NSW without checking projected-force evolution. Preserve native-versus-patched build boundaries and the preliminary-path guidance above.

Source: https://theory.cm.utexas.edu/forum/viewtopic.php?t=2218 (maintainer reply plus user follow-up; community case, not a universal algorithm).
