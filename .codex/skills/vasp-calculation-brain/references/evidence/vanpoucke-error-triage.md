---
title: Reviewed author-reported VASP error triage patterns
source_id: src-7a7b93cf95f70da2
source_type: author_observation
status: reported_workaround_unconfirmed
workflow: convergence diagnostics restart hybrid phonon surface
versions: mostly VASP 5.x/6.x case reports; exact build must be recovered
applicability: BRMIX, EDWAV, EDDDAV, symmetry, restart, HSE and phonon failures
url: https://dannyvanpoucke.be/vasp-errors-en/
---

Vanpoucke's error notes collect case reports rather than universal fixes. They are useful as a triage map: symmetry-related errors may motivate checking `SYMPREC`/`ISYM`; small bands-per-core can aggravate exchange-table or mixing failures; corrupt or incomplete `CHGCAR`/`WAVECAR` can make a continuation hang; and some reported HSE crashes changed behavior after switching the electronic algorithm. The note also records syntax hazards such as duplicated INCAR tags or ignored malformed lines.

Use these observations only after preserving the original inputs and outputs. First classify the symptom from `OUTCAR`/stdout, verify the exact VASP build, and change one variable at a time. Removing restart files discards state and is a diagnostic branch, not proof of a physical fix. Switching off symmetry, changing `ALGO`, or altering parallelization can change the numerical problem and must be followed by a fresh convergence and physical-comparability check.

The notes do not establish a confirmed cause for every error. Cite the specific case and label the recommendation as a reported workaround unless an official Known Issues entry or reproducible matched test confirms it.

Source: https://dannyvanpoucke.be/vasp-errors-en/

Boundary: this card does not authorize automatic handlers, retries, scheduler changes or file deletion. Any recovery follows [execution-authorization.md](../execution-authorization.md), preserves the original evidence and stays within the authorized attempt/resource limits.
