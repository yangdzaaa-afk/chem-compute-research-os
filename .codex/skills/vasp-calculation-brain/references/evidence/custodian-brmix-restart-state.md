---
title: Custodian BRMIX restart and charge-state case
source_type: maintainer_project
status: reported_guideline
workflow: convergence diagnostics restart magnetism charged_system
versions: VASP 5.x/6.x; exact restart and charge state required
applicability: BRMIX, NELECT, CHGCAR, WAVECAR, IMIX, AMIX/BMIX, charged or magnetic systems
source_id: custodian-brmix-restart-state
url: https://github.com/materialsproject/custodian/blob/312af5eb4d7bc94d76b7cd731fe6b317ff6f28e0/src/custodian/vasp/handlers.py
retrieved_at: 2026-10-25
tags: BRMIX charge mixing NELECT CHGCAR WAVECAR IMIX AMIX BMIX restart
---

# Real case: BRMIX repair can silently change the state being compared

`custodian` contains several BRMIX branches, including checks for charged calculations (`NELECT`) and staged changes to mixing parameters or restart files. The existence of these branches is evidence that BRMIX is a symptom family, not a single knob problem. A charge density from a different electron count, magnetic order, functional, geometry, or incomplete run can make a continuation numerically unstable or physically non-comparable.

The minimum audit is to compare `NELECT`, `ISPIN`, `MAGMOM`, `LDAU*`, `ICHARG`, `ISTART`, `CHGCAR`/`WAVECAR` hashes, structure lineage and the last complete SCF cycle. Test one axis at a time: a clean-start branch, a controlled mixer branch, or a state-preserving restart branch. Record which branch converges and whether the final charge, moments, occupations and target observable are unchanged. A handler that deletes restart files may rescue execution while discarding information about the original state; it cannot certify a ground state or comparable energy.

Evidence class: maintainer-project implementation; reported guideline; `do_not_generalize=true`.
