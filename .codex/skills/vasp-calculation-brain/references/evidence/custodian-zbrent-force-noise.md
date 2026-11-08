---
title: Custodian ZBRENT force-noise near a relaxation minimum
source_type: maintainer_project
status: reported_guideline
workflow: convergence relax_static diagnostics
versions: VASP 5.x/6.x; optimizer and build dependent
applicability: ZBRENT, IBRION=1/2, EDIFF, NELMIN, CONTCAR restart, flexible surfaces and frameworks
source_id: custodian-zbrent-force-noise
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
retrieved_at: 2026-10-25
tags: ZBRENT force noise relaxation IBRION POTIM EDIFF NELMIN CONTCAR FIRE VTST
---

# Real case: ZBRENT is a force-quality and optimizer-path diagnosis

## Reported context

The `custodian` handler describes ZBRENT as numerical force noise that often appears near a potential-energy-surface minimum, especially in large flexible structures, zeolites, MOFs, and adsorbate surfaces. The handler's order matters: it preserves the current `CONTCAR`, tightens `EDIFF`, raises `NELMIN` when needed, and only then considers changing the ionic optimizer. This is a practical recovery ladder, not a universal prescription.

## Distinguishing observations

- A late ZBRENT with small but noisy forces is different from a first-step explosion caused by a bad geometry.
- A force trace that improves after tighter electronic convergence supports an electronic-force-noise hypothesis, but does not prove it.
- Changing `IBRION` can alter the search path and may land in a different minimum; it is not an innocuous numerical switch.

## Minimal discriminating test

1. Compare the last valid `CONTCAR` to the current `POSCAR` and retain the full `OSZICAR`/force history.
2. Repeat from the last valid geometry with a tighter `EDIFF` and explicit `NELMIN`; keep functional, k mesh, smearing, cell and constraints fixed.
3. If the same geometry still fails, compare `IBRION=2` with a documented alternative such as `IBRION=1` or a VTST FIRE branch, recording the branch identity.
4. Require force, electronic and chemical-identity checks before accepting either branch.

## Reported workaround and boundary

The handler uses `CONTCAR -> POSCAR`, tighter `EDIFF`, `NELMIN=8`, and then a conditional optimizer change. Do not treat automatic `custodian` continuation as evidence that the minimum is converged. A changed optimizer or restart state requires a fresh convergence and comparability review.

Evidence class: maintainer-project implementation and comments; reported guideline; `do_not_generalize=true`.
