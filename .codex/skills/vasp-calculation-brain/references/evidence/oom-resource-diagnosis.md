---
title: OOM and resource diagnosis for large VASP calculations
source_type: reviewed_guideline
status: conditional
workflow: convergence memory phonon charged_system
applicability: distinguish algorithmic memory peaks from generic ENCUT or scheduler assumptions
url: https://vasp.at/forum/viewtopic.php?t=20158
---

# OOM and resource diagnosis for large VASP calculations

An out-of-memory event is an execution/resource observation, not evidence that
`ENCUT` alone is the cause. Record the exact VASP version and executable,
build/backend, cell size and number of bands, k-point/spin/SOC settings, node
memory, MPI/OpenMP layout, and the last completed observable in `OUTCAR` or
the scheduler log. Distinguish an OOM in the SCF loop from a late peak during a
correction, force, stress, vdW, or response stage.

Test one controlled change at a time and preserve the scientific observable:
compare a reference run, a higher-memory or different parallel layout, and a
scoped algorithm/correction change. A forum case reported a 1536-atom phonon
force calculation that completed the main loop but exhausted memory while
computing vdW contributions; reducing `ENCUT` did not remove that late peak,
whereas disabling vdW or using a newer `libMBD` path changed the resource
behavior. This is an author-reported case, not a universal causal rule.

Minimum returned evidence: system size, exact build/backend, resource limit and
parallel layout, last successful stage, memory observation, tested change, and
whether the scientific quantity remains comparable after the change.
