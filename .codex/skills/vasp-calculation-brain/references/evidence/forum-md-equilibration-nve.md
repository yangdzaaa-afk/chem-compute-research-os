---
title: VASP Forum AIMD equilibration and NVT to NVE case
source_type: community_case
status: maintainer_confirmed_scope
workflow: aimd advanced_md
versions: VASP tutorial-era MD example; exact build still required for tag behavior
applicability: MDALGO, NVT/NVE, TEBEG/TEND, POTIM, equilibration, temperature and statistics
source_id: forum-md-equilibration-nve
url: https://vasp.at/forum/viewtopic.php?t=18455
retrieved_at: 2026-10-25
tags: AIMD NVT NVE MDALGO TEBEG TEND POTIM equilibration temperature sampling ensemble
---

# Real case: the NVE continuation is not a single-point calculation

A forum user followed a VASP tutorial that equilibrated silicon with an NVT thermostat and then continued with an NVE segment. The maintainer clarified that the NVE stage continues molecular dynamics without a thermostat; it is not analogous to a static single-point energy. The tutorial parameters were deliberately demonstrative and too short to establish converged sampling. The reported mean temperature can differ from the NVT target because temperature is not conserved in NVE and because equilibration may be incomplete.

For a research claim, separate equilibration from production. Inspect temperature, total-energy drift, structural observables, autocorrelation and block statistics; choose the ensemble from the target observable. A short trajectory that “runs” or reaches the nominal `NSW` is not evidence of equilibrium or a converged diffusion coefficient. The exact `POTIM`, thermostat, `MDALGO`, constraints, cell and temperature protocol must be retained with the trajectory.

Evidence class: community case with maintainer-confirmed scope; `do_not_generalize=true` for the tutorial's numerical lengths.
