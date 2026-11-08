---
title: VASP Forum imaginary phonons versus anharmonicity and model validity
source_type: community_case
status: maintainer_confirmed_scope
workflow: phonon free_energy aimd convergence
versions: forum discussion across current VASP tutorial-era releases
applicability: harmonic DFPT phonons, soft modes, van der Waals crystals, anharmonicity, functional choice
source_id: forum-imaginary-phonon-anharmonicity
url: https://vasp.at/forum/viewtopic.php?t=20049
retrieved_at: 2026-10-25
tags: imaginary phonon soft mode anharmonicity DFPT harmonic approximation functional stability
---

# Real case: an imaginary mode is evidence requiring classification, not a disposable warning

In this forum discussion, a user used phonons as a stability test for a relaxed SrTiO3 structure. The maintainer explains that imaginary modes can reflect a real instability, insufficient numerical convergence, or a mismatch between the harmonic method and a strongly anharmonic material such as a van der Waals crystal. A change of exchange-correlation functional may change forces and frequencies, but the forum does not prescribe a universal functional rescue.

The required classification is therefore: (1) mode magnitude and eigenvector, (2) residual forces and relaxation minimum, (3) q-point and supercell/displacement convergence, (4) acoustic and translational treatment, (5) functional/dispersion model, and (6) whether finite-temperature anharmonic sampling is needed. A harmonic calculation cannot by itself establish finite-temperature stability. Following a soft eigenvector and re-relaxing is a diagnostic branch; it does not prove the original structure was wrong.

Evidence class: community case plus maintainer scope statement; `maintainer_confirmed_scope`; use with the detailed imaginary-phonon evidence card; `do_not_generalize=true` for parameter choices.
