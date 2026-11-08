---
title: Custodian ZPOTRF close-contact and small-system case
source_type: maintainer_project
status: reported_guideline
workflow: convergence relax_static structure_geometry diagnostics
versions: VASP 5.x/6.x; exact build and parallel layout required
applicability: ZPOTRF, short bonds, first ionic step, POTIM, ISIF, ISYM, NCORE/NPAR
source_id: custodian-zpotrf-close-contact
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
retrieved_at: 2026-10-25
tags: ZPOTRF close contact short bond POTIM ISIF ISYM NCORE NPAR restart
---

# Real case: ZPOTRF can mean geometry, step size, symmetry, or parallel layout

## Reported context

The `custodian` handler does not assign a single cause to `LAPACK: Routine ZPOTRF failed`. It checks whether the first ionic step contains unphysically short contacts, whether the cell is allowed to expand, whether a later ionic step used an overly large `POTIM`, whether symmetry is active, and whether a very small system is over-parallelized with `NCORE` or `NPAR`.

## Minimal discriminating checks

1. Inspect the minimum-image interatomic distances and atom identity before changing electronic parameters.
2. Determine whether the failure occurs on the first ionic step or after several valid steps.
3. Record `ISIF`, `POTIM`, `ISYM`, `NCORE`, `NPAR`, atom count, executable flavor and core layout.
4. If the structure is intentionally fixed-volume (for example a slab), do not expand the cell as an automatic repair; fix the geometry or branch the input explicitly.
5. Repeat a small matched test with reduced parallelism only when the failure correlates with a tiny system and aggressive layout.

## Reported workaround and boundary

The handler may disable symmetry, reduce `POTIM`, reduce parallel decomposition, or scale a cell only when its own geometry and `ISIF` conditions permit. These actions change the problem in different ways. Deleting `CHGCAR/WAVECAR` after a structural change is a provenance decision, not proof of a physical fix.

Evidence class: maintainer-project implementation; reported guideline; `do_not_generalize=true`.
