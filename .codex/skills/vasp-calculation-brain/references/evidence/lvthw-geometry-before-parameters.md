---
title: LVTHW initial geometry before SCF parameter tuning
source_type: author_document
status: reported_guideline
workflow: convergence relax_static structure_geometry
versions: LVTHW teaching notes; exact VASP release varies by example
applicability: initial structures, close contacts, molecular geometry, SCF and ionic convergence
source_id: lvthw-geometry-before-parameters
url: https://github.com/BigBroSci-LVTHW/LVTHW/tree/master/source/_posts
retrieved_at: 2026-10-25
tags: LVTHW initial geometry close contact reasonable structure SCF ionic convergence Ex13 Ex14
---

# Real case: LVTHW examples diagnose geometry before tuning the mixer

The LVTHW teaching notes repeatedly use small molecular examples to show that a poor initial geometry, unreasonable bond length or periodic-image contact can make the electronic and ionic problems look like an `EDIFF`, `NELM` or mixing failure. The teaching sequence checks bonding, separation, cell and atom ordering before escalating numerical parameters.

Use this as a first-pass diagnostic rule: inspect minimum-image distances, species identity, charge/spin and the intended chemical state; then determine whether the first SCF cycle is failing because the geometry is pathological or because the electronic settings are inadequate. If the initial geometry is changed, restart provenance and the comparison target change with it. A calculation that converges after a geometry repair is not a controlled test of the previous INCAR.

Evidence class: author teaching document, scoped to the examples; `do_not_generalize=true`. Cross-check current tags and thresholds against official documentation and the returned VASP build.
