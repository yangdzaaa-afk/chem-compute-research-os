---
title: VASP Forum late OOM from vdW correction during phonon supercell work
source_type: community_case
status: reported_workaround_unconfirmed
workflow: convergence memory phonon dispersion_meta_gga
versions: VASP 6.4.0 report; reproduced by maintainer on a related build
applicability: large molecular supercell, vasp_gam, IVDW=12, late memory peak, ENCUT and phonon convergence
source_id: forum-vdw-late-oom
url: https://vasp.at/forum/viewtopic.php?t=20158
retrieved_at: 2026-10-25
tags: OOM memory IVDW=12 vdW D3 phonon supercell ENCUT vasp_gam late peak
---

# Real case: reducing ENCUT did not remove a late memory peak

A forum report for a large molecular-supercell phonon calculation reached smooth SCF convergence and then failed with out-of-memory. The maintainer reproduced the event near the end of the run on a 256 GB node at both 500 and 600 eV and traced the peak to the `IVDW=12` vdW contribution, while the main SCF loop used below about 40 GB. Removing the DFT-D3 correction completed the calculation; a 512 GB node also completed it. The maintainer mentioned libMBD or another vdW model as possible alternatives, subject to exact version and model compatibility.

This case is a warning against treating OOM as an ENCUT-only problem. The user's separate observation that phonon frequencies changed with ENCUT is scientifically relevant, but it does not prove that the late memory peak is caused by the cutoff. Converge the target phonon observable and diagnose memory stage separately.

Minimum evidence: exact executable/build, correction tag, stage of failure, peak memory, node layout, supercell, ENCUT, k mesh and output truncation point. A resource change or correction change creates a new branch that needs a matched phonon and physical-comparability check. Evidence class: community case with maintainer reproduction; workaround unconfirmed; `do_not_generalize=true`.
