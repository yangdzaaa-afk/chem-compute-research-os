---
title: Custodian EDDDAV and small-system parallel-layout case
source_type: maintainer_project
status: reported_guideline
workflow: convergence diagnostics restart
versions: VASP 5.x/6.x; parallel implementation and hardware dependent
applicability: EDDDAV, ZHEGV, ALGO, NCORE, NPAR, small electron count
source_id: custodian-edddav-parallel-layout
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
retrieved_at: 2026-10-25
tags: EDDDAV ZHEGV ALGO NCORE NPAR parallelization small system
---

# Real case: EDDDAV can be an algorithm or load-balancing boundary

The maintainer handler treats `Error EDDDAV: Call to ZHEGV failed` as a two-layer diagnosis. It may switch away from `ALGO=Fast`, preserve the latest geometry and remove an incompatible charge restart, but it also records that small systems with fewer electrons than MPI processes can suffer load-balancing problems. The handler's practical action is to increase `NCORE` slightly and remove `NPAR` in that branch; the source explicitly notes that common rules such as `NCORE = number of cores` or `NPAR = sqrt(number of cores)` are not robust universal solutions.

Before any change, record the exact error line, `ALGO`, `NCORE`, `NPAR`, electron count, MPI ranks, node architecture, `CONTCAR`, `CHGCAR` provenance and whether the run is a restart. A minimal comparison is an algorithm-preserving run with a controlled layout change on the same input. If only a layout change removes the error, report a numerical/build sensitivity, not a new physical result. If changing `ALGO` changes the electronic state or magnetism, restart and compare state identity before reusing energy.

Evidence class: maintainer-project implementation and comments; reported guideline; `do_not_generalize=true`.
