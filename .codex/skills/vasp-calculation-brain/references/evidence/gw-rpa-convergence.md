---
title: Reviewed VASP GW and RPA convergence and version boundaries
source_type: official
status: official_guideline
workflow: gw bse response rpa
versions: VASP 5.x and VASP 6.x tag names differ; verify exact version
applicability: quasiparticle energies, dielectric matrices, ACFDT/RPA energies
url: https://vasp.at/wiki/Practical_guide_to_GW_calculations
---

VASP's GW guide separates the modern single-step route available from VASP 6.3 from the older two-step DFT-then-GW route. A single-step run can initialize many empty states with random plane-wave coefficients and may encounter linear-dependence or `ZPOTRF` failures; the two-step route or a staged increase of `NBANDS` is the documented fallback. Older and newer `ALGO`/iteration tag names must not be mixed without checking the installed version.

For a defensible GW result, converge the target quasiparticle energies against empty-state count (`NBANDS`), frequency sampling (`NOMEGA`), response cutoff (`ENCUTGW` or related settings), k-point sampling, and the chosen self-consistency level. `NBANDSGW` selects the states for which quasiparticle energies are evaluated; it is not interchangeable with the empty-state basis count. Insulators may need `LOPTICS`/`WAVEDER` for dielectric-matrix head and wings; the guide warns against blindly retaining `WAVEDER` for metals. Inspect QP energies, renormalization factors, occupations, imaginary self-energy, and iteration-to-iteration shifts in `OUTCAR`, not only the final band gap.

For ACFDT/RPA total energies, use the dedicated RPA recipe and independently converge `NOMEGA`, basis/response cutoffs, k points, and the reference orbitals. Tight SCF convergence and a smooth energy-volume comparison are prerequisites; RPA settings are not interchangeable with ordinary PBE convergence settings.

Source: https://vasp.at/wiki/Practical_guide_to_GW_calculations ; https://vasp.at/wiki/ACFDT/RPA_calculations ; https://vasp.at/wiki/Dielectric_properties_of_SiC

Boundary: this card provides planning and evidence checks only. It does not supply empty-state files, run GW/RPA, or distribute VASP/POTCAR data.
