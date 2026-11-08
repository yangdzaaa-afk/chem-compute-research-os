---
title: VASP Forum WS2 phonon supercell and non-monotonic soft-mode case
source_type: community_case
status: reported_workaround_unconfirmed
workflow: phonon convergence surface
versions: forum report used VASP tutorial-era builds; exact build must be recovered
applicability: 2D WS2, DFPT/finite displacement, Gamma soft modes, supercell, ENCUT, k mesh, mixing
source_id: forum-ws2-phonon-supercell
url: https://vasp.at/forum/viewtopic.php?t=19754
retrieved_at: 2026-10-25
tags: WS2 2D phonon imaginary Gamma supercell ENCUT k-point mixing DFPT finite displacement
---

# Real case: a larger 2D supercell did not make the Gamma mode improve monotonically

In this forum case, a monolayer 2H-WS2 phonon calculation showed different small imaginary Gamma modes for 5x5x1, 6x6x1, 8x8x1 and larger supercells. The discussion explicitly warns that quadratic soft modes near Gamma in 2D materials can behave non-monotonically with supercell size. The maintainer response recommends testing supercell size until the phonons are converged, while also matching k-point sampling, force accuracy, `ENCUT`, smearing and density mixing. It notes that Gamma-only sampling can be adequate for a large supercell only after a k-point convergence check.

A useful distinction is that `ENCUT=650` was not automatically “more accurate” than a tested 350–400 eV choice; the reported input had a much lower largest `ENMAX`, and the higher cutoff increased cost without establishing the target phonon convergence. The forum also recommends rechecking a candidate with tighter settings rather than trusting one favorable supercell.

Minimal test: keep the relaxed structure and phonon method fixed, vary one of supercell, k mesh, cutoff, smearing or mixer at a time, and compare the same mode eigenvector/frequency. Do not infer stability from one supercell or from the fact that the imaginary frequency became smaller. Evidence class: community case with maintainer guidance; workaround unconfirmed; `do_not_generalize=true`.
