---
title: Reviewed elastic constants and Pulay-stress diagnostics
source_type: official
status: official_guideline
workflow: elastic phonon relaxation convergence
versions: finite-difference elastic implementation is version-scoped; verify VASP version
applicability: elastic tensors, cell relaxation, equation-of-state fits, stress response
url: https://vasp.at/wiki/Phonons_from_finite_differences
---

VASP's finite-difference phonon page documents that `IBRION=6` with `ISIF>=3` can produce elastic and internal-strain tensors, including clamped-ion and relaxed-ion contributions. The stress tensor must be converged separately from total energy: the page recommends systematic `ENCUT` tests and notes that roughly 30% above the default may be only a starting point, not a universal setting. k-point and smearing choices also affect stress and finite-difference stability.

Volume relaxation and equation-of-state fits are especially sensitive to Pulay stress and discontinuous FFT/basis changes. Use `PREC=Accurate` or a sufficiently converged cutoff, update the plane-wave basis when the volume changes (`ISTART=1` in the documented restart sequence), and inspect energy-versus-volume smoothness. `PSTRESS` is a conditional correction when a high-cutoff reference quantifies the pressure difference; it improves the structure, not the underlying total-energy convergence.

Accept elastic constants only after checking strain amplitude linearity, symmetry, stress convergence, ionic relaxation protocol, and positive/physically plausible tensor invariants. A smooth-looking EOS or one successful finite-difference run is not enough.

Source: https://vasp.at/wiki/Phonons_from_finite_differences ; https://vasp.at/wiki/Volume_relaxation

Restart distinction (reviewed 2026-10-18): ISTART=1 above applies to the documented basis-update procedure, not every exact cell-optimizer continuation. Official ISTART describes ISTART=2 for consistent constant-basis continuation. Bind whether the task continues the old trajectory or establishes a new constant-cutoff/Pulay reference. Read [restart-state-provenance.md](restart-state-provenance.md).
